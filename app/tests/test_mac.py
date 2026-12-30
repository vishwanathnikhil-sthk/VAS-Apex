"""Apex on a Mac: what is asked of macOS, and the window. The parts that need a Mac run on one, in .github/workflows/build.yml."""
import os
import plistlib
import shutil
import subprocess
import sys
import textwrap
import zipfile
from pathlib import Path

import pytest
from conftest import ROOT

from apex import link, pages_trade
from apexwin import app as program
from apexwin import pc
from tools import build_mac, have_libraries, package

on_mac = pytest.mark.skipif(sys.platform != "darwin", reason="needs a Mac")


@pytest.fixture
def mac(tmp_path, monkeypatch):
    for k in ("APEX_DATA", "LOCALAPPDATA"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("APEX_LOCAL", str(tmp_path / "local"))
    monkeypatch.setattr(pc, "MAC", True)
    monkeypatch.setattr(pc, "WINDOWS", False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    return tmp_path


def test_records_are_where_a_mac_keeps_them(mac):
    assert pc.data_folder() == mac / "Library" / "Application Support" / "VijethaArc" / "Apex"


def test_the_record_keeper_starts_with_the_mac(mac):
    p = mac / "Library" / "LaunchAgents" / "com.vijethaarc.apex.plist"
    pc.with_windows(True)
    d = plistlib.loads(p.read_bytes())
    assert d["ProgramArguments"] == [*pc.program(), "--serve"] and d["RunAtLoad"] is True and d["Label"] == p.stem
    pc.with_windows(False)
    pc.with_windows(False)
    assert not p.exists()


def test_the_mac_is_kept_awake_once(mac, monkeypatch):
    class Fake:
        made = []

        def __init__(self, args, **_k):
            self.args, self.ended, self.waited = args, False, False
            Fake.made.append(self)

        def poll(self):
            return 0 if self.ended else None

        def terminate(self):
            self.ended = True

        def wait(self, timeout):
            self.waited = True
    monkeypatch.setattr(pc.subprocess, "Popen", Fake)
    pc.awake(False)
    pc.awake(True)
    pc.awake(True)
    assert len(Fake.made) == 1 and Fake.made[0].args[-1] == str(os.getpid())
    pc.awake(False)
    assert Fake.made[0].ended and Fake.made[0].waited and not pc._AWAKE


@pytest.mark.skipif(os.name == "nt", reason="uses the file locks of a Mac")
def test_one_window_of_each_kind(mac, monkeypatch):
    monkeypatch.setattr(pc, "_HELD", [])
    assert pc.only_one("Apex - V") and pc.only_one("Apex Practice - V") and not pc.only_one("Apex - V")
    for f in pc._HELD:
        f.close()


def test_a_copy_in_the_disk_image_does_not_start(mac, monkeypatch):
    said = []
    monkeypatch.setattr(pc, "say", said.append)
    monkeypatch.setattr(pc, "not_installed", lambda: True)
    assert program.main([]) == 1 and "Applications" in said[0]


def test_the_main_pc_reads_the_name_of_a_mac():
    ua = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) "
    assert pages_trade.SEEN.search(ua + "ApexOnMac (Reception iMac)")[1] == "Reception iMac"
    assert pages_trade.SEEN.search("Mozilla/5.0 ApexWindow/guest (SITE PC)")[1] == "SITE PC"
    assert pages_trade.OWN_BAR not in ua + "ApexOnMac (X)", "a Mac window has its own title bar"


def test_a_mac_asks_each_network_card(monkeypatch):
    """The name of a Mac can take half a minute to look up, and the page for joining waited for it."""
    class Said:
        stdout = "en0: flags=8863\n\tinet 10.0.4.7 netmask 0xfffffc00 broadcast 10.0.7.255\nen5: x\n\tinet 192.168.1.4 netmask 0xffffff00 broadcast 192.168.1.255\n"
    monkeypatch.setattr(link.sys, "platform", "darwin")
    monkeypatch.setattr(link.subprocess, "run", lambda *a, **k: Said)
    assert link._everyone() == ["255.255.255.255", "10.0.7.255", "192.168.1.255"]


@pytest.mark.parametrize("fault", [FileNotFoundError("ifconfig"), subprocess.TimeoutExpired("ifconfig", 5)])
def test_the_main_pc_is_still_looked_for_without_the_list_of_cards(monkeypatch, fault):
    def refuse(*_a, **_k):
        raise fault
    monkeypatch.setattr(link.sys, "platform", "darwin")
    monkeypatch.setattr(link.subprocess, "run", refuse)
    assert link._everyone() == ["255.255.255.255"]


class FakeWindow:
    def __init__(self, yes):
        self.yes, self.closed = yes, False

    def ask(self, _head, _text):
        return self.yes

    def close(self):
        self.closed = True


@pytest.mark.parametrize(("yes", "stops", "closed"), [(False, True, False), (True, True, True), (True, False, False)])
def test_close_apex_on_this_mac(mac, monkeypatch, yes, stops, closed):
    said, watched = [], []
    monkeypatch.setattr(pc, "say", said.append)
    monkeypatch.setattr(program.server, "stop", lambda data: stops)
    monkeypatch.setattr(program.Desk, "_watch_on", lambda self, data: watched.append(data))
    pc.keep({"use": "main"})
    pc.with_windows(True)
    starts = mac / "Library" / "LaunchAgents" / "com.vijethaarc.apex.plist"
    desk = program.Desk()
    desk.window = FakeWindow(yes)
    desk.close_down()
    assert desk.window.closed is closed and starts.exists() is not closed and desk.over.is_set() is closed
    assert bool(watched) is bool(said) is (yes and not stops), "a record keeper that goes on is watched again"


FAKE = """#!/bin/bash
echo "$(basename "$0") $*" >> "$LOG"
case "$*" in
  "-m venv "*) mkdir -p "$3/bin"; cp "$0" "$3/bin/python" ;;
  *have_libraries.py*) exit "$LIBS" ;;
  *build_mac.py*) [ -z "$BROKEN" ] || exit 1; mkdir -p "$3"; echo image > "$3/Apex-9.9.9-Mac-Intel.dmg" ;;
  -p) exit "$TOOLS" ;;
  "-info /bin/ls") [ -z "$XCODE" ] || [ "$XCODE" = "$DEVELOPER_DIR" ] || exit 72 ;;
  "") echo Darwin ;;
  -m) echo x86_64 ;;
esac
"""


@pytest.mark.skipif(os.name == "nt", reason="needs bash")
@pytest.mark.parametrize(("lacks", "more", "says"), [
    (None, {}, "DONE"), (None, {"LIBS": "1"}, "DONE"), ("python", {}, "python.org"), (None, {"TOOLS": "2"}, "Command Line Tools"), (None, {"BROKEN": "1"}, "BUILD FAILED"), ("file", {}, "incomplete"),
    (None, {"XCODE": "/Library/Developer/CommandLineTools"}, "DONE"), (None, {"XCODE": "none"}, "do not work")])
def test_build_mac_command(tmp_path, lacks, more, says):
    """Every way through the file, with stand-ins for Python and for the tools of the Mac. The real ones run in the workflow."""
    top, tools, log = tmp_path / "Apex source", tmp_path / "tools", tmp_path / "log.txt"
    tools.mkdir()
    for f in ("apex_window.py", "requirements-mac.txt", "README-MAC.txt", "tools/build_mac.py", "tools/have_libraries.py"):
        (top / "app" / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / f, top / "app" / f)
    if lacks == "file":
        (top / "app" / "README-MAC.txt").unlink()
    for n in ("uname", "xcode-select", "lipo", "open", *(["python3.13"] if lacks != "python" else [])):
        (tools / n).write_text(FAKE)
        (tools / n).chmod(0o755)
    words = (package.PACK / "BUILD-MAC.command").read_text(encoding="utf-8")
    place = "/Library/Frameworks/Python.framework/Versions/$v/bin"
    assert words.count(place) == 1
    (top / "BUILD-MAC.command").write_text(words.replace(place, str(tools)))
    env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "HOME": str(tmp_path / "my home"), "LOG": str(log), "LIBS": "0", "TOOLS": "0", **more}
    p = subprocess.run(["bash", str(top / "BUILD-MAC.command")], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    done, did = says == "DONE", log.read_text()
    assert says in p.stdout and (p.returncode == 0) is done, (p.stdout, p.stderr)
    assert (top / "Apex-9.9.9-Mac-Intel.dmg").exists() is done and ("open -R" in did) is done
    assert ("pip install" in did) is (more.get("LIBS") == "1")
    assert not list(tmp_path.rglob("work"))


@pytest.mark.skipif(os.name == "nt", reason="Windows does not let everyone make a link")
def test_the_disk_image_is_made_in_the_folder_that_is_asked_for(tmp_path, monkeypatch):
    work, ran = tmp_path / "work", []

    def run(*args, **_more):
        ran.append(args[0])
        if "PyInstaller" in args:
            info = work / "out" / "Apex.app" / "Contents" / "Info.plist"
            info.parent.mkdir(parents=True)
            info.write_bytes(plistlib.dumps({}))
        if args[0] == "hdiutil":
            args[-1].write_text("image")
    monkeypatch.setattr(build_mac, "run", run)
    monkeypatch.setattr(build_mac, "WORK", tmp_path / "not here")
    monkeypatch.setattr(build_mac.sys, "platform", "darwin")
    monkeypatch.setattr(build_mac.sys, "argv", ["build_mac.py", "--work", str(work)])
    monkeypatch.setattr(build_mac.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(build_mac.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0))
    build_mac.main()
    assert [f.name for f in work.glob("*.dmg")] == [f"Apex-{build_mac.__version__}-Mac-Apple-Silicon.dmg"] and ran[-1] == "hdiutil"
    assert not (tmp_path / "not here").exists()


def test_the_package_can_be_built_from_on_a_mac(tmp_path):
    package.main(tmp_path)
    with zipfile.ZipFile(next(tmp_path.glob("*.zip"))) as z:
        f = next(x for x in z.infolist() if x.filename.endswith("/BUILD-MAC.command"))
        assert f.external_attr >> 16 & 0o111 == 0o111 and b"\r" not in z.read(f) and z.read(f).startswith(b"#!/bin/bash\n")


def test_a_library_for_windows_is_not_missed_on_a_mac(tmp_path, monkeypatch):
    (tmp_path / "r.txt").write_text('not-there==1.0; platform_system == "Windows"\n')
    monkeypatch.setattr(have_libraries.sys, "platform", "darwin")
    assert have_libraries.missing(str(tmp_path / "r.txt")) == []
    monkeypatch.setattr(have_libraries.sys, "platform", "win32")
    assert have_libraries.missing(str(tmp_path / "r.txt")) == ["not-there"]


@on_mac
@pytest.mark.parametrize("screen", ["on a screen", "on no screen"])
def test_the_window(tmp_path, screen):
    """A page opens with the name of the Mac, an attachment is saved with the session of the page, over an older file, and a page that cannot be reached is told.
    A place that cannot be written is told and does no harm. macOS says "no screen" for a window that is out of sight, and the menus are there all the same."""
    script = textwrap.dedent('''
        import http.server, sys, threading, time
        from pathlib import Path
        out = Path(sys.argv[1]); seen = {}
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                if self.path == "/file":
                    seen["cookie"] = self.headers.get("Cookie")
                    self.send_header("Content-Type", "application/json"); self.send_header("Content-Disposition", 'attachment; filename="e.json"')
                    body = b'{"new": 1}'
                else:
                    seen["ua"] = self.headers.get("User-Agent")
                    self.send_header("Content-Type", "text/html"); self.send_header("Set-Cookie", "apex=signed; HttpOnly; SameSite=Lax")
                    body = b"<title>t</title><h1>Hello</h1>"
                self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
            def log_message(self, *a): pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        root = f"http://127.0.0.1:{srv.server_port}/"
        import Foundation
        from apexwin import macwindow as M
        saved = out / "e.json"; saved.write_text("old"); folder = out / "taken"; folder.mkdir()
        places = [None, folder, saved]; asked = []; said = []
        def where(name):
            asked.append(name); p = places.pop(0)
            return p and Foundation.NSURL.fileURLWithPath_(str(p))
        M.where = where
        from apexwin import pc
        pc.say = said.append
        lost = threading.Event()
        def wait(f):
            end = time.monotonic() + 30
            while not f():
                if time.monotonic() > end: return False
                time.sleep(.2)
            return True
        def told(url): seen["lost"] = url; lost.set()
        def menus():                                           # the Mac wants its menus read by the main thread
            seen["menus"] = [str(m.submenu().title()) for m in M.AppKit.NSApp.mainMenu().itemArray()]
        def ready(own):
            try:
                seen["own"] = own; seen["page"] = wait(lambda: "ua" in seen); time.sleep(1)
                seen["h1"] = win.win.evaluate_js("document.querySelector('h1').textContent")
                M.AppHelper.callAfter(menus); wait(lambda: "menus" in seen)
                win.go(root + "file"); wait(lambda: len(asked) == 1); time.sleep(2); seen["said on cancel"] = list(said)
                win.go(root + "file"); wait(lambda: len(asked) == 2); wait(lambda: said); seen["said"] = list(said)
                win.go(root + "file"); seen["name"] = asked[0]; seen["saved"] = wait(lambda: saved.exists() and "new" in saved.read_text())
                srv.shutdown(); srv.server_close(); win.go(root + "gone"); seen["told"] = lost.wait(30)
            finally:
                win.close()
        class Unseen:
            def __init__(self, real): self.real = real
            def screen(self): return None
            def __getattr__(self, name): return getattr(self.real, name)
        class Win(M.Window):
            def _shown(self):
                if sys.argv[2] == "on no screen": self.win.native = Unseen(self.win.native)
                super()._shown()
        win = Win("Apex", root, ready, told, "Test Mac", False, [("Apex Practice", lambda: None)])
        win.run()
        (out / "seen.txt").write_text(repr(seen))
    ''')
    p = subprocess.run([sys.executable, "-c", script, str(tmp_path), screen], cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT)}, timeout=180, capture_output=True, text=True)
    assert (tmp_path / "seen.txt").exists(), p.stderr[-3000:]
    d = eval((tmp_path / "seen.txt").read_text())      # noqa: S307 - written by the script above
    assert "told" in d, (d, p.stderr[-2500:])
    assert d["ua"].endswith("ApexOnMac (Test Mac)") and d["h1"] == "Hello" and d["own"] is False, d
    assert "Edit" in d["menus"] and "Tools" in d["menus"], d
    assert d["said on cancel"] == [] and len(d["said"]) == 1 and "e.json" not in d["said"][0] and "taken" in d["said"][0], d
    assert d["saved"] and d["name"] == "e.json" and d["cookie"] == "apex=signed", d
    assert d["told"] and d["lost"].endswith("/gone"), d
