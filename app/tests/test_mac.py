"""Apex on a Mac: what is asked of macOS, and the window. The parts that need a Mac run on one, in .github/workflows/mac.yml."""
import os
import plistlib
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from conftest import ROOT

from apex import link, pages_trade
from apexwin import app as program
from apexwin import pc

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
            self.args, self.ended = args, False
            Fake.made.append(self)

        def poll(self):
            return 0 if self.ended else None

        def terminate(self):
            self.ended = True
    monkeypatch.setattr(pc.subprocess, "Popen", Fake)
    pc.awake(False)
    pc.awake(True)
    pc.awake(True)
    assert len(Fake.made) == 1 and Fake.made[0].args[-1] == str(os.getpid())
    pc.awake(False)
    assert Fake.made[0].ended and not pc._AWAKE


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


@on_mac
def test_the_window(tmp_path):
    """A page opens with the name of the Mac, an attachment is saved with the session of the page, over an older file, and a page that cannot be reached is told."""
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
        saved = out / "e.json"; saved.write_text("old")
        M.where = lambda name: seen.update(name=name) or Foundation.NSURL.fileURLWithPath_(str(saved))
        lost = threading.Event()
        def wait(f):
            end = time.monotonic() + 30
            while not f():
                if time.monotonic() > end: return False
                time.sleep(.2)
            return True
        def told(url): seen["lost"] = url; lost.set()
        def ready(own):
            try:
                seen["own"] = own; seen["page"] = wait(lambda: "ua" in seen); time.sleep(1)
                seen["h1"] = win.win.evaluate_js("document.querySelector('h1').textContent")
                win.go(root + "file"); seen["saved"] = wait(lambda: saved.exists() and "new" in saved.read_text())
                srv.shutdown(); srv.server_close(); win.go(root + "gone"); seen["told"] = lost.wait(30)
            finally:
                win.close()
        win = M.Window("Apex", root, ready, told, "Test Mac", False, [("Apex Practice", lambda: None)])
        win.run()
        (out / "seen.txt").write_text(repr(seen))
    ''')
    p = subprocess.run([sys.executable, "-c", script, str(tmp_path)], cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT)}, timeout=180, capture_output=True, text=True)
    assert (tmp_path / "seen.txt").exists(), p.stderr[-3000:]
    d = eval((tmp_path / "seen.txt").read_text())      # noqa: S307 - written by the script above
    assert d["ua"].endswith("ApexOnMac (Test Mac)") and d["h1"] == "Hello" and d["own"] is False, d
    assert d["saved"] and d["name"] == "e.json" and d["cookie"] == "apex=signed", d
    assert d["told"] and d["lost"].endswith("/gone"), d
