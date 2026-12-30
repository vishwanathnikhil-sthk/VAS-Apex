"""The record keeper: the one process that opens the records, on the main PC. It has no window and goes on when the window closes."""
import contextlib
import json
import logging
import logging.handlers
import os
import secrets
import socket
import sqlite3
import threading
import time
import urllib.request
from pathlib import Path

from . import PORTS, pc

LOG = logging.getLogger("apex.server")
HELD = 60                                                 # seconds without a sign of the window on this PC, after which it counts as closed


def log_to(path):
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)
    h = logging.handlers.RotatingFileHandler(path, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root.addHandler(h)
    root.setLevel(logging.INFO)


# straight to this PC: an office proxy set in Windows must not be asked for it
_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def answers(port, run=None):
    """The version of the Apex that answers on this port of this PC, or None. `run`: only that start of it, because after a power cut another Apex may have the port."""
    try:
        with _DIRECT.open(f"http://127.0.0.1:{int(port)}/health", timeout=3) as r:
            h = json.load(r)
        return h["version"] if h.get("app") == "apex" and (run is None or h.get("run") == run) else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _hold(data):
    """The records are opened by one process at a time, even when two are started in the same second. None when another has them."""
    f = open(Path(data) / "in-use.lock", "a+b")      # noqa: SIM115 - held until the process ends
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def _note(data):
    return Path(data) / "running.json"


def running(data):
    """{port, version, token} of the record keeper that has these records open, or None."""
    try:
        d = json.loads(_note(data).read_text(encoding="utf-8"))
        v = answers(d["port"], d.get("run"))
        return {**d, "version": v} if v else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def stop(data, wait=40):
    """Asks it to finish what it is doing and close. True when nothing is running any more."""
    d = running(data)
    if not d:
        return True
    with contextlib.suppress(OSError):
        _DIRECT.open(urllib.request.Request(f"http://127.0.0.1:{d['port']}/stop", b"", {"X-Stop": d["token"]}), timeout=5).close()
    end = time.monotonic() + (300 if d.get("shared") else wait)      # the last sending to OneDrive comes first. Without it, run() takes up to half a minute
    while time.monotonic() < end:
        if not _note(data).exists() and not running(data):
            return True
        time.sleep(.2)
    return False


def leave(data):
    """The window on this PC closes. With records in OneDrive, the turn ends at once when no other PC has Apex open."""
    d = running(data)
    if d and d.get("shared"):
        with contextlib.suppress(OSError):
            _DIRECT.open(urllib.request.Request(f"http://127.0.0.1:{d['port']}/stop", b"", {"X-Stop": d["token"], "X-Leave": "1"}), timeout=5).close()


def _free(port):
    """This port, or the next one that is free, because some other program may use it."""
    for p in [port, *range(port + 3, port + 20)]:
        with socket.socket() as s:
            if os.name != "nt":
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            with contextlib.suppress(OSError):
                s.bind(("127.0.0.1", p))
                return p
    raise OSError("No free port on this PC.")


def run(data, port=PORTS["pages"], office=True, ready=None, stop_event=None, link_port=PORTS["link"], find_port=PORTS["find"], address="", shared=None):
    """Runs until it is told to stop. office=True also lets the other PCs in over the link. shared: the OneDrive folder that has the records, when it has them."""
    from waitress import create_server

    from apex import __version__, files
    from apex.backup import daily_backup
    from apex.db import Problem
    from apex.link import Host, look_round
    from apex.web import create_app
    data = Path(data)
    data.mkdir(parents=True, exist_ok=True)
    log_to(data / "apex.log")
    held = _hold(data)
    end = time.monotonic() + (300 if shared else 0)            # the one before may still be sending its last work to OneDrive
    while not held and time.monotonic() < end and not running(data):
        time.sleep(.5)
        held = _hold(data)
    if not held:
        LOG.info("Already running")
        return 1
    try:
        if shared:
            shared.take()
        app = create_app(data)
        if shared:
            shared.settle(app.config["DB"])
    except Problem as e:                                        # made by a newer Apex, or another PC has them
        LOG.error("%s", e)
        if shared:
            shared.close(clean=False)
        (data / "cannot-start.txt").write_text(str(e), encoding="utf-8")
        held.close()
        return 1
    except Exception:                                           # a damaged file, a full disk, a folder that cannot be written
        LOG.exception("The records could not be opened")
        if shared:
            shared.close(clean=False)
        (data / "cannot-start.txt").write_text("The records on this PC could not be opened. The disk may be full, or the file damaged. Nothing was changed. "
                                               "Close Apex, open Apex Setup, and restore the latest backup.", encoding="utf-8")
        held.close()
        return 1
    (data / "cannot-start.txt").unlink(missing_ok=True)
    over = stop_event or threading.Event()
    wake, asked = threading.Event(), [time.monotonic()]

    def window(there):
        """The window on this PC has just asked for something, or closes. Returns which start of the record keeper this is."""
        asked[0] = time.monotonic() if there else -1e9
        if not there:
            wake.set()
        return app.config["RUN"]
    app.config.update(STOP_TOKEN=secrets.token_hex(24), RUN=secrets.token_hex(8), STOP=over, WINDOW=window)
    if shared:
        app.config.update(TURN=shared.status, TURN_BACKUPS=str(shared.folder / "Backups"))
    port = _free(port)
    web = create_server(app, host="127.0.0.1", port=port, threads=12, ident=None, connection_limit=400)       # never the network: that is the link's work

    def let_in():
        try:
            host = Host(app.config["DB"], port, pc.pc_name(), __version__, link_port, find_port, address, turn=[shared.mine["epoch"], shared.me] if shared else None)
            app.config.update(HOST=host, OPEN_TO_OFFICE=_remember(pc.office_open, 5))
            return host
        except OSError:
            LOG.exception("The link for other PCs could not start. It is tried again")
            return None
    host = let_in() if office else None
    threading.Thread(target=web.run, daemon=True).start()
    if shared:
        def in_use():
            return time.monotonic() - asked[0] < HELD or bool(host and host.in_use())
        sender = threading.Thread(target=shared.work, args=(over, wake, in_use, lambda: [x for x in look_round(1, find_port) if shared.proves(x)] if office else []), daemon=True)
        sender.start()
    copies = threading.Thread(target=daily_backup, args=(app, over), daemon=True)
    copies.start()
    note = _note(data)
    files.private(note, json.dumps({"port": port, "version": __version__, "token": app.config["STOP_TOKEN"], "pid": os.getpid(), "run": app.config["RUN"], "shared": bool(shared)}))
    LOG.info("Apex %s is keeping the records in %s, port %s", __version__, data, port)
    if ready:
        ready(port)
    try:
        while not over.wait(30):
            try:
                if office and not host:
                    host = let_in()
                if host:
                    pc.awake(host.in_use() if shared else _has_pcs(app.config["DB"]))
            except (sqlite3.Error, OSError):                    # busy for a moment: the pages go on, and this is asked again in half a minute
                LOG.exception("The round every half minute failed")
    except KeyboardInterrupt:
        pass
    finally:
        over.set()
        if host:
            host.close()
        web.task_dispatcher.shutdown(True, 10)                  # what is being saved is finished first
        with contextlib.suppress(OSError):
            web.trigger.pull_trigger(web.close)                 # by the thread that uses it, so the port is free again
        if shared:
            sender.join(180)
        copies.join(20)                                         # a backup that is being written is finished before anybody else opens the records
        words = shared.close() if shared else ""                # before anybody else may open the records of this PC
        with contextlib.suppress(OSError):
            note.unlink(missing_ok=True)
        held.close()
    if words:
        pc.say(words)
    LOG.info("Stopped")
    return 0


def _has_pcs(path):
    from apex import db
    with contextlib.closing(db.connect(path)) as c:
        return bool(c.execute("SELECT 1 FROM pcs WHERE removed_at IS NULL").fetchone())


def _remember(ask, seconds):
    """The last answer, asked again after some seconds, so a page does not wait for Windows each time."""
    kept = [-1e9, True]

    def f():
        if time.monotonic() - kept[0] > seconds:
            kept[:] = [time.monotonic(), ask()]
        return kept[1]
    return f


def restore(copy, data):
    from apex import backup
    if running(data):
        print("Close Apex first, then restore.")
        return 1
    Path(data).mkdir(parents=True, exist_ok=True)
    held = _hold(data)                                          # so Apex cannot start in the middle of it
    if not held:
        print("Close Apex first, then restore.")
        return 1
    try:
        kept = backup.restore(copy, Path(data) / "apex.db")
    finally:
        held.close()
    print(f"Restored. The previous data is retained as: {kept}" if kept else "Restored.")
    return 0
