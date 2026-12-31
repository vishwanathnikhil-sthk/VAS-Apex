"""The Apex program. With nothing after its name it opens the window; the other ways to start it are for Apex itself and for support."""
import argparse
import contextlib
import logging
import os
import random
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from apex import TEST, __version__, link
from apex.db import Problem

from . import NAME, PORTS, pc, server, shared

LOG = logging.getLogger("apex.app")
TICK, PING = 5, 30                                        # seconds between two looks at the PC that has the records from OneDrive open, and between two signs of life to it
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
        self.pages = StartPages(self.choose, self.bring_back, self.address, at_rest=self.at_rest)
        self.look, self.opening = (PORTS["find"], None), threading.RLock()       # the second is held while the records are opened, closed or joined
        self.told = ""                                         # the last words about work that was set aside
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
        self._end()

    def _end(self):
        """The window is closed. The PC that has the records from OneDrive open sends them and lets go, unless another PC has Apex open."""
        self.over.set()
        self.watching.set()
        if self.conf.get("use") == "shared" and self.agent == "main":
            server.leave(pc.data_folder())
        elif self.guest:
            with contextlib.suppress(link.LinkError, OSError, ValueError):
                self.guest.here(leaving=True)
            self.guest.close()

    def _open_on_mac(self):
        tools = () if self.practice else (("Apex Practice", lambda: pc.start_hidden("--practice")), ("Apex Setup", lambda: self.window.go(self.pages.url())), ("Close Apex On This Mac", self.close_down))
        try:
            from .macwindow import Window
            self.window = Window(PRACTICE_TITLE if self.practice else TITLE, self.pages.url("wait"), self.ready, self.lost, _pc_name(), not self.practice, tools)
            self.window.run()
        except Exception:
            LOG.exception("The window could not open")
            pc.say(f"Apex could not open its window. The details are in {pc.local_folder() / 'window.log'}.")
        self._end()

    def close_down(self):
        """From the Tools menu on a Mac, as Close Apex On This PC does on Windows."""
        if not self.window.ask("Close Apex on this Mac?", "Another PC can open the records then." if self.conf.get("use") == "shared" else "It remains closed until it is opened here again, and until then other PCs cannot use it."):
            return
        self.watching.set()                                    # or it would start the record keeper again
        if stop_keeper():
            self.over.set()
            self.window.close()
        elif self.conf.get("use") == "shared":
            self._follow(self.conf)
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
        self.pages.ready_url, self.pages.held, ready = "", "", False
        try:
            url = self.prepare(conf)
            self.own, ready = self.own | {url.rstrip("/")}, True
            self.pages.ready_url = url                          # the waiting page goes there by itself, also in a plain Edge window
        except Exception as e:
            LOG.exception("Apex could not open")
            self.pages.problem = str(e) if isinstance(e, (Trouble, Problem, link.LinkError)) else "An error occurred. Restart this PC and try again. The details are in the Apex Window folder."
            if isinstance(e, shared.Elsewhere):
                self.pages.held = "take"                       # it opens by itself when the records are free, or here at once when the person decides so
            elif self.conf.get("use") == "shared":
                self.pages.held = "wait"
            url = self.pages.url("wait")
        if self.window:
            if ready:
                self._name_window()
            self.window.go(url)
        return url

    def _name_window(self):
        """The pages draw the title bar buttons, and know the PC that has the records, by what the window calls itself."""
        if self.window and self.pages.own_bar:
            self.window.agent(f" ApexWindow/{self.agent} ({_pc_name()})")

    def prepare(self, conf):
        """Gets everything ready and returns the address to show."""
        self.watching.set()                                    # or it would start again what is stopped here
        with self.opening:
            return self._prepare(dict(conf))

    def _goes_on(self, was):
        """A step did not succeed, so this PC stays what it was."""
        if was.get("use") == "main":
            self._watch_on(pc.data_folder())
        elif was.get("use") == "shared":
            self._follow(was)

    @contextlib.contextmanager
    def at_rest(self):
        """The record keeper of this PC is closed meanwhile. When the step fails, it goes on."""
        self.watching.set()                                    # or it would start again what is stopped here
        with self.opening:
            try:
                if not server.stop(pc.data_folder()):
                    raise Problem("Apex on this PC did not close, so nothing was changed. Restart it and try again.")
                yield
            except BaseException:
                self._goes_on(pc.load())
                raise

    def _prepare(self, conf):
        use, was = conf["use"], pc.load()
        if use == "practice":
            return self._practice()
        if use == "shared":
            take = conf.pop("take", False)
            if conf != was:                                    # kept first: also while the records are elsewhere, this PC belongs to that folder
                if not server.stop(pc.data_folder()):
                    self._goes_on(was)
                    raise Trouble("Apex on this PC did not close, so nothing was changed. Restart it and try again.")
                self._leave()
                pc.keep(conf)
            self.conf = conf
            try:
                url = self._shared(conf, take)
            finally:
                self._follow(conf)
        elif use == "join":
            if was.get("use") in ("main", "shared"):
                if not server.stop(pc.data_folder()):
                    self._goes_on(was)
                    if was["use"] == "main":
                        raise Trouble("Apex on this PC did not close, so this PC is still the main PC. Restart it and try again.")
                    raise Trouble("Apex on this PC did not close, so nothing was changed. Restart it and try again.")
            try:
                url = self._join(conf["main"])
            except BaseException:                              # it stays what it was, and goes on
                self._goes_on(was)
                raise
            pc.with_windows(False)
        else:
            if was.get("use") == "shared":
                try:
                    self._end_sharing(was)
                except BaseException:
                    self._goes_on(was)
                    raise
                pc.keep(conf)                                  # the record keeper reads it when it starts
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

    def _begin(self, data, seconds=90, *args):
        no = data / "cannot-start.txt"
        no.unlink(missing_ok=True)
        old = server.answers(PORTS["pages"])
        if old and _v(old) < (0, 3):
            raise Trouble("The older Apex is still running in its command window. Close that window, then open Apex again.")
        pc.start_hidden("--serve", *args)
        end = time.monotonic() + seconds                       # a large upgrade makes a backup first
        while time.monotonic() < end:
            if now := server.running(data):
                return now
            if no.exists():
                raise Trouble(no.read_text(encoding="utf-8"))
            time.sleep(.25)
        raise Trouble("The records did not open in time. Restart this PC and try again.")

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

    def _join(self, main, remember=True):
        self._leave()
        port = server._free(PORTS["pages"])
        self.guest = link.Guest(main, port, self.pages.cannot, remember=(lambda m: pc.keep({"use": "join", "main": m})) if remember else None, find_port=self.look[0], to=self.look[1])
        self.agent = "guest"
        if remember:                                           # with a folder, _follow does this
            self.watching.set()
            self.watching = threading.Event()
            threading.Thread(target=self._still_here, args=(self.guest, self.watching), daemon=True).start()
        return f"http://127.0.0.1:{port}/"

    def _still_here(self, guest, end):
        """A PC that has the records from OneDrive open keeps them open while this one uses them."""
        while not end.wait(PING) and not self.over.is_set():
            with contextlib.suppress(link.LinkError, OSError, ValueError):
                guest.here()

    # ---------------- records in a OneDrive folder (see shared.py)
    def _near(self, s, conf):
        """The PC of the office that has the records open and answers on this network. Anyone can answer, so it must know the secret of the folder."""
        found = [x for x in link.look_round(1.5, *self.look) if x["office"] == s.card["id"] and x.get("turn")]
        for x in sorted(found, key=lambda x: (not s.proves(x), *shared._rank(*x["turn"])))[:3]:
            if s.proves(x):
                return x
            try:                                               # an Apex before 1.4.4 proves it only when it is asked
                link.enter(x["address"], x["port"], s.card["secret"], conf["pc"], pc.pc_name())
                return x
            except link.LinkError as e:
                if e.refused:                                  # it knows the secret, and does not let this PC in
                    return x
        return None

    def _shared(self, conf, take=False, wait=180):
        """Joins the PC that has the records open, or opens them here. `take`: the person decided to go on without the other PC."""
        data = pc.data_folder()
        data.mkdir(parents=True, exist_ok=True)
        now = server.running(data)
        if now and (not now.get("shared") or _v(now["version"]) < _v(__version__)):
            if not server.stop(data):
                raise Trouble("Apex on this PC did not close. Restart this PC and open Apex again.")
            now = None
        if not now:
            s = shared.Shared(conf, data, pc.pc_name(), take)
            end = time.monotonic() + wait
            while True:
                look = s.look()
                if near := self._near(s, conf):
                    if s.proves(near):
                        s.saw(near["turn"])
                    main = link.enter(near["address"], near["port"], s.card["secret"], conf["pc"], pc.pc_name())
                    pc.with_windows(False)
                    return self._join(main, remember=False)
                if take or look["state"] in ("free", "mine"):
                    break
                if look["state"] == "held" or time.monotonic() > end or self.over.is_set():
                    raise shared.Elsewhere(s.why(look))
                self.pages.doing = "OneDrive is bringing the latest records to this PC. This can take a few minutes."
                time.sleep(2)
            self.pages.doing = ""
            self._leave()
            try:
                now = self._begin(data, 360, *(["--take"] if take else []))
            except Trouble as e:
                try:
                    first = s.look()["state"] in ("held", "coming")      # another PC was a moment earlier
                except Problem:                                # the folder cannot be read now. What went wrong here is what the person must see
                    first = False
                if first:
                    raise shared.Elsewhere(str(e)) from e
                raise
        self.agent = "main"
        pc.with_windows(False)                                 # the records are open only while somebody uses them
        return f"http://127.0.0.1:{now['port']}/"

    def _tell(self, data):
        """Work of this PC that is not in the records was set aside, and the person has not been told yet."""
        f = data / "set-aside.txt"
        try:
            words = f.read_text(encoding="utf-8")
        except FileNotFoundError:
            return
        except (OSError, ValueError):                          # held by another program: with the next round
            LOG.debug("%s cannot be read yet", f, exc_info=True)
            return
        new, self.told = words != self.told, words             # once, also when the file cannot be removed
        with contextlib.suppress(OSError):
            f.unlink()
            self.told = ""
        if new:
            threading.Thread(target=pc.say, args=(words,), daemon=True).start()

    def _follow(self, conf):
        self.watching.set()                                    # never two at a time
        if not self.over.is_set():
            self.watching = threading.Event()
            threading.Thread(target=self._follow_on, args=(conf, self.watching), daemon=True).start()

    def _follow_on(self, conf, end):
        """While the window is open: the records stay open on this PC, or this PC stays with the one that has them. When that one is done, this one goes on."""
        missed, told = 0, time.monotonic()
        while not end.wait(TICK) and not self.over.is_set():
            self._tell(pc.data_folder())                       # here, because it can be written while another PC has the records already
            if self.agent == "main":
                missed = 0 if server.running(pc.data_folder()) else missed + 1
            elif self.guest:
                if not missed and time.monotonic() - told < PING:
                    continue
                told = time.monotonic()
                try:
                    missed = 0 if self.guest.here() else missed + 1
                except (link.LinkError, OSError, ValueError):
                    missed += 1
            else:
                missed = 2                                     # the records were elsewhere when Apex opened
            if missed < 2 or end.wait(random.random() * 3):    # noqa: S311 - so that two PCs rarely try in the same second
                continue
            with self.opening:
                if end.is_set() or self.over.is_set():
                    return
                try:
                    url = self._shared(conf, wait=0)
                    self.own = self.own | {url.rstrip("/")}
                    self._name_window()
                    self.pages.problem, self.pages.held, self.pages.ready_url = "", "", url
                    missed, told = 0, time.monotonic()
                except (Trouble, Problem, link.LinkError, OSError) as e:
                    LOG.info("The records are not free yet: %s", e)
                    if self.pages.problem:
                        self.pages.problem = str(e)
        if self.over.is_set() and self.agent == "main":        # the window closed while this was opening them
            server.leave(pc.data_folder())

    def _own_turn(self, conf):
        """The records of the folder, closed, on this PC and nowhere else. Returns (lock, folder). Used before they are replaced or leave the folder."""
        data = pc.data_folder()
        s = shared.Shared(conf, data, pc.pc_name())
        s.look()
        near = self._near(s, conf)
        if near and near["turn"][1] != conf["pc"]:
            raise Trouble(f"The records are open on {near['name']}. Close Apex there first, and on every other PC.")
        if not server.stop(data):
            raise Trouble("Apex on this PC did not close. Restart this PC and try again.")
        end, held = time.monotonic() + 10, server._hold(data)
        while not held and time.monotonic() < end:
            time.sleep(.2)
            held = server._hold(data)
        if not held:
            raise Trouble("The records are open in another Apex on this PC. Restart this PC and try again.")
        try:
            s.take()
        except BaseException:
            held.close()
            raise
        return held, s

    def _end_sharing(self, conf):
        """This PC becomes the main PC with the records of the folder, and no PC opens them from the folder any more."""
        if shared.ended(conf["folder"]) or not Path(conf["folder"]).is_dir():      # a folder that is gone must not keep the office from its records. The page has said so
            return
        held, s = self._own_turn(conf)
        with contextlib.closing(held):
            try:
                s.end(f"{pc.pc_name()} is the main PC now. Join it with a join code.")
            finally:
                s.close()                                      # or the turn would stay with this PC, and no other could go on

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
        data, conf = pc.data_folder(), pc.load()
        self.watching.set()
        if conf.get("use") == "shared":
            return self._bring_back_shared(file, papers, conf)
        goes_on = conf.get("use") == "main" and (data / "apex.db").exists()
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
                problem = str(e) if isinstance(e, backup.PapersHeld) else f"The backup could not be restored. {e}"
            finally:
                held.close()
        if problem and goes_on:
            pc.start_hidden("--serve")                         # the other PCs go on with the records as they were
            self._watch_on(data)
        return problem

    def _bring_back_shared(self, file, papers, conf):
        from apex import backup
        import sqlite3
        import zlib
        with self.opening:
            try:
                held, s = self._own_turn(conf)
            except (Trouble, Problem) as e:
                self._follow(conf)
                return str(e)
            with contextlib.closing(held):
                try:
                    backup.restore(file, pc.data_folder() / "apex.db", papers=papers)
                    return ""
                except (OSError, ValueError, sqlite3.Error, zlib.error) as e:
                    LOG.exception("Restore failed")
                    more = s.close()                           # or the turn stays open when Apex is closed now, and no other PC can go on
                    self._follow(conf)
                    return f"{e if isinstance(e, backup.PapersHeld) else f'The backup could not be restored. {e}'} {more}".strip()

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
    ap.add_argument("--take", action="store_true", help="with --serve: open the records from OneDrive although another PC has them, as the person decided")
    ap.add_argument("--practice", action="store_true", help="open the practice copy")
    ap.add_argument("--setup", action="store_true", help="ask again how this PC is used")
    ap.add_argument("--quit", action="store_true", help="close the record keeper")
    ap.add_argument("--check", metavar="REPORT", help="test this copy of Apex and write what was found")
    a = ap.parse_args(argv)
    if a.check:
        from .check import check
        return check(Path(a.check))
    if a.serve:
        conf = pc.load()
        return server.run(pc.data_folder(), shared=shared.Shared(conf, pc.data_folder(), pc.pc_name(), a.take) if conf.get("use") == "shared" else None)
    server.log_to(pc.local_folder() / "window.log")
    if a.quit:
        if not pc.only_one(TITLE):                             # an open window would start the record keeper again
            pc.say("Close the Apex window on this PC first, then try again.")
            return 1
        if not stop_keeper():
            return 1
        pc.say("Apex is closed on this PC. " + ("The records are in OneDrive. Wait until OneDrive is up to date before you shut this PC down." if pc.load().get("use") == "shared" else "It remains closed until it is opened here again, and until then other PCs cannot use it."))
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
