"""The Apex program. With nothing after its name it opens the window; the other ways to start it are for Apex itself and for support."""
import argparse
import logging
import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from apex import TEST, __version__

from . import NAME, PORTS, pc, server

LOG = logging.getLogger("apex.app")
TITLE, PRACTICE_TITLE = f"{NAME} - VijethaArc Synergies", f"{NAME} Practice - VijethaArc Synergies"


def _v(text):
    return tuple(int(x) for x in str(text).split(".") if x.isdigit())


def _pc_name():
    """This PC's name in plain letters, for the history and for who has a document open."""
    return re.sub(r"[^A-Za-z0-9 _-]", "", socket.gethostname())[:40] or "PC"


class Desk:
    """One window and what it needs: the record keeper on the main PC, or the link to it on the others."""

    def __init__(self, practice=False, ask=False):
        from .start import StartPages
        self.practice, self.ask, self.window, self.guest, self.agent = practice, ask, None, None, "guest"
        self.conf, self.over = {"use": "practice"} if practice else pc.load(), threading.Event()
        self.watching = threading.Event()                      # set to end the present watch
        self.pages = StartPages(self.choose, self.bring_back, self.address)
        self.own = {self.pages.root}                           # where this window's own pages come from

    # ---------------- opening
    def open(self):
        if pc.MAC:
            return self._open_on_mac()
        from .window import Window
        store = pc.local_folder() / ("view practice" if self.practice else "view")
        self.window = Window(PRACTICE_TITLE if self.practice else TITLE, self.pages.url("wait"), self.ready, self.lost, store, lambda: self.own, lambda: self.agent == "main")
        try:
            self.window.run()
        except Exception:                                      # WebView2 or .NET is missing or damaged
            LOG.exception("The window could not open")
            self.other_window()
        self.over.set()

    def _open_on_mac(self):
        tools = () if self.practice else (("Apex Practice", lambda: pc.start_hidden("--practice")), ("Apex Setup", lambda: self.window.go(self.pages.url())), ("Close Apex On This Mac", self.close_down))
        try:
            from .macwindow import Window
            self.window = Window(PRACTICE_TITLE if self.practice else TITLE, self.pages.url("wait"), self.ready, self.lost, _pc_name(), not self.practice, tools)
            self.window.run()
        except Exception:
            LOG.exception("The window could not open")
            pc.say(f"Apex could not open its window. The details are in {pc.local_folder() / 'window.log'}.")
        self.over.set()

    def close_down(self):
        """From the Tools menu on a Mac, as Close Apex On This PC does on Windows."""
        if not self.window.ask("Close Apex on this Mac?", "It remains closed until it is opened here again, and until then other PCs cannot use it."):
            return
        self.watching.set()                                    # or it would start the record keeper again
        if stop_keeper():
            self.over.set()
            self.window.close()
        else:
            self._watch_on(pc.data_folder())

    def ready(self, own_bar):
        self.pages.own_bar = own_bar
        if self.ask or not self.conf:
            self.window.go(self.pages.url())
        else:
            self.window.go(self.pages.url("wait"))
            self.choose(self.conf)

    def choose(self, conf):
        """Runs in the background after a choice, or at once when this PC is already set up."""
        self.pages.ready_url, ready = "", False
        try:
            url = self.prepare(conf)
            self.own, ready = self.own | {url.rstrip("/")}, True
            self.pages.ready_url = url                          # the waiting page goes there by itself, also in a plain Edge window
        except Exception as e:
            LOG.exception("Apex could not open")
            self.pages.problem = str(e) if isinstance(e, Trouble) else "An error occurred. Restart this PC and try again. The details are in the Apex Window folder."
            url = self.pages.url("wait")
        if self.window:
            if self.pages.own_bar and ready:
                self.window.agent(f" ApexWindow/{self.agent} ({_pc_name()})")
            self.window.go(url)
        return url

    def prepare(self, conf):
        """Gets everything ready and returns the address to show."""
        use = conf["use"]
        self.watching.set()                                    # or it would start again what is stopped here
        if use == "practice":
            return self._practice()
        if use == "join":
            if pc.load().get("use") == "main":
                if not server.stop(pc.data_folder()):
                    self._watch_on(pc.data_folder())
                    raise Trouble("Apex on this PC did not close, so this PC is still the main PC. Restart it and try again.")
                pc.with_windows(False)
            url = self._join(conf["main"])
        else:
            self._leave()
            url = self._main()
            pc.with_windows(not TEST)
        if conf != pc.load():
            pc.keep(conf)
        self.conf = conf
        made = pc.local_folder() / "icon.txt"                  # once for each copy, so an icon the person removed stays removed
        if (made.read_text(encoding="utf-8") if made.exists() else "") != sys.executable and pc.desktop_icon(NAME):
            made.write_text(sys.executable, encoding="utf-8")
        return url

    def _main(self):
        data = pc.data_folder()
        now = server.running(data)
        if now and _v(now["version"]) < _v(__version__):       # this copy is newer: the old one finishes and this one takes over
            LOG.info("Apex %s gives way to %s", now["version"], __version__)
            if not server.stop(data):
                raise Trouble("The older Apex on this PC did not close. Restart this PC and open this one again.")
            now = None
        if not now:
            now = self._begin(data)
        self.agent = "main"
        self._watch_on(data)
        return f"http://127.0.0.1:{now['port']}/"

    def _watch_on(self, data):
        self.watching.set()                                    # never two at a time
        if not self.over.is_set():
            self.watching = threading.Event()
            threading.Thread(target=self._watch, args=(data, self.watching), daemon=True).start()

    def _begin(self, data):
        no = data / "cannot-start.txt"
        no.unlink(missing_ok=True)
        old = server.answers(PORTS["pages"])
        if old and _v(old) < (0, 3):
            raise Trouble("The older Apex is still running in its command window. Close that window, then open Apex again.")
        pc.start_hidden("--serve")
        end = time.monotonic() + 90                            # a large upgrade makes a backup first
        while time.monotonic() < end:
            if now := server.running(data):
                return now
            if no.exists():
                raise Trouble(no.read_text(encoding="utf-8"))
            time.sleep(.25)
        raise Trouble("The records did not open within a minute and a half. Restart this PC and try again.")

    def _watch(self, data, end):
        """If the record keeper is ever ended, it is started again."""
        missed = 0
        while not end.wait(5) and not self.over.is_set():
            missed = 0 if server.running(data) else missed + 1
            if missed >= 2:
                missed = 0
                try:
                    self._begin(data)
                except (OSError, Trouble):
                    LOG.exception("The record keeper could not be started again")

    def _join(self, main):
        from apex.link import Guest
        self._leave()
        port = server._free(PORTS["pages"])
        self.guest = Guest(main, port, self.pages.cannot, remember=lambda m: pc.keep({"use": "join", "main": m}))
        self.agent = "guest"
        return f"http://127.0.0.1:{port}/"

    def _leave(self):
        if self.guest:
            self.guest.close()
            self.guest = None

    def _practice(self):
        from apex import practice
        data, got = pc.practice_folder(), {}
        practice.build(data)
        up = threading.Event()

        def ready(port):
            got["port"] = port
            up.set()
        now = server.running(data)
        if not now:
            t = threading.Thread(target=server.run, args=(data,), kwargs={"port": PORTS["practice"], "office": False, "ready": ready, "stop_event": self.over}, daemon=True)
            t.start()
            end = time.monotonic() + 60
            while not up.wait(.25):
                if not t.is_alive() or time.monotonic() > end:
                    no = data / "cannot-start.txt"
                    raise Trouble(no.read_text(encoding="utf-8") if no.exists() else "The practice copy did not open. Restart this PC and try again.")
        self.agent = "practice"
        return f"http://127.0.0.1:{got.get('port') or now['port']}/"

    def bring_back(self, file, papers=False):
        """Puts a backup back. Returns words when it cannot. `papers`: also what lies beside the file, when the person said so."""
        from apex import backup
        import sqlite3
        import zlib
        data = pc.data_folder()
        self.watching.set()
        goes_on = pc.load().get("use") == "main" and (data / "apex.db").exists()
        if not server.stop(data):
            if goes_on:
                self._watch_on(data)
            return "Apex on this PC did not close. Restart this PC and try again."
        data.mkdir(parents=True, exist_ok=True)
        end, held = time.monotonic() + 10, server._hold(data)  # so that nothing opens the records in the middle of it
        while not held and time.monotonic() < end:             # the record keeper is on its way out
            time.sleep(.2)
            held = server._hold(data)
        problem = "" if held else "The records are open in another Apex on this PC. Restart this PC and try again."
        if held:
            try:
                backup.restore(file, data / "apex.db", papers=papers)
            except (OSError, ValueError, sqlite3.Error, zlib.error) as e:
                LOG.exception("Restore failed")
                problem = f"The backup could not be restored. {e}"
            finally:
                held.close()
        if problem and goes_on:
            pc.start_hidden("--serve")                         # the other PCs go on with the records as they were
            self._watch_on(data)
        return problem

    def lost(self, url):
        """A page could not be reached and the window shows an empty error page."""
        if self.window and not url.startswith(self.pages.root):
            self.pages.lost_why = "The link to the main PC was lost. It may be off, asleep, or on another network." if self.agent == "guest" else "Apex on this PC stopped answering. It is being started again."
            self.window.go(self.pages.url("lost"))

    def address(self):
        """Where Apex is now. The record keeper may have come back on another port."""
        now = server.running(pc.data_folder()) if self.agent == "main" else None
        port = now["port"] if now else self.guest.page_port if self.guest else PORTS["practice" if self.agent == "practice" else "pages"]
        self.own = self.own | {f"http://127.0.0.1:{port}"}
        return f"http://127.0.0.1:{port}/"

    def other_window(self):
        """WebView2 did not start. The same pages open in a plain Edge window without tabs or an address bar."""
        self.window = None
        url = self.pages.url() if self.ask or not self.conf else self.choose(self.conf)
        for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            if not os.environ.get(base):
                continue
            exe = Path(os.environ[base]) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if exe.is_file():
                p = subprocess.Popen([str(exe), f"--app={url}", f"--user-data-dir={pc.local_folder() / 'edge'}", "--no-first-run", "--start-maximized"])      # noqa: S603 - Windows' own Edge
                p.wait()
                return
        pc.say("Apex needs the Microsoft Edge WebView2 Runtime, which Windows normally has. Ask your IT administrator to install it from Microsoft, then open Apex again.")


def stop_keeper():
    """Closes the record keeper until Apex is opened on this PC again. False when it goes on."""
    if not server.stop(pc.data_folder()):
        pc.say("Apex did not close. Restart this PC.")
        return False
    pc.with_windows(False)
    return True


class Trouble(Exception):
    """Words for the person at the PC."""


def main(argv=None):
    for name in ("stdout", "stderr"):                          # a program without a console has none
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))     # noqa: SIM115 - for as long as the program runs
    ap = argparse.ArgumentParser(prog="Apex")
    ap.add_argument("--serve", action="store_true", help="keep the records, without a window (started by Apex and by Windows)")
    ap.add_argument("--practice", action="store_true", help="open the practice copy")
    ap.add_argument("--setup", action="store_true", help="ask again how this PC is used")
    ap.add_argument("--quit", action="store_true", help="close the record keeper")
    ap.add_argument("--check", metavar="REPORT", help="test this copy of Apex and write what was found")
    a = ap.parse_args(argv)
    if a.check:
        from .check import check
        return check(Path(a.check))
    if a.serve:
        return server.run(pc.data_folder())
    server.log_to(pc.local_folder() / "window.log")
    if a.quit:
        if not pc.only_one(TITLE):                             # an open window would start the record keeper again
            pc.say("Close the Apex window on this PC first, then try again.")
            return 1
        if not stop_keeper():
            return 1
        pc.say("Apex is closed on this PC. It remains closed until it is opened here again, and until then other PCs cannot use it.")
        return 0
    if pc.not_installed():
        pc.say("Drag Apex to the Applications folder first. Then open it from there.")
        return 1
    if not pc.only_one(PRACTICE_TITLE if a.practice else TITLE):
        return 0
    if getattr(sys, "frozen", False):
        pc.trust_own_files(Path(sys.executable).parent)
    Desk(a.practice, a.setup).open()
    return 0
