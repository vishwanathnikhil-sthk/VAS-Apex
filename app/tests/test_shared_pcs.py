"""Layer 2f, with the real programs: PCs that share a OneDrive folder, each with its own record keeper, link and window (without the window itself).
All are on this machine, so one test runs at a time: they use the ports of Apex."""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest
from conftest import PW, ROOT
from test_shared import bring

from apexwin import server


class Seat:
    def __init__(self, root, name):
        self.root, self.data, self.drive = root / name, root / name / "data", root / name / "OneDrive" / "Apex Records"
        self.drive.parent.mkdir(parents=True)
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith("OneDrive")}, "APEX_DATA": str(self.data), "APEX_LOCAL": str(self.root / "local"), "COMPUTERNAME": name}
        self.p = None

    def on(self):
        self.p = subprocess.Popen([sys.executable, str(ROOT / "tests" / "one_pc.py")], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        return self

    def __call__(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def off(self, *how):
        said = self(" ".join(("close", *how)))
        self.p.stdin.close()
        self.p.wait(30)
        self.p = None
        return said

    def until(self, seconds=45, **want):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            now = self("state")
            if all(now[k] == v for k, v in want.items()):
                return now
            time.sleep(.3)
        raise AssertionError((want, now))

    def turn(self):
        return json.loads((self.data / "turn.json").read_text(encoding="utf-8"))

    def cut_power(self):
        self.p.kill()
        d = json.loads((self.data / "running.json").read_text(encoding="utf-8"))
        os.kill(d["pid"], 9)
        self.p.wait(10)
        self.p = None


class Browser:
    """Follows Apex as the window does, with its cookies."""

    def __init__(self, url):
        import http.cookiejar
        self.url, self.o = url.rstrip("/"), urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def get(self, path, data=None):
        try:
            with self.o.open(self.url + path, data, timeout=30) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def post(self, path, page=None, **f):
        import re
        import urllib.parse
        t = re.search(r'name="csrf" value="([^"]*)"', self.get(page or path)[1])
        return self.get(path, urllib.parse.urlencode({"csrf": t[1] if t else "", **f}).encode())

    def sign_in(self):
        st, t = self.post("/sign-in", username="owner", password=PW)
        assert st == 200 and 'name="password"' not in t, t[:300]
        return self


@pytest.fixture
def seats(tmp_path):
    a, b = Seat(tmp_path, "FRONT"), Seat(tmp_path, "BACK")
    a.net = threading.Event()
    a.net.set()
    end = threading.Event()

    def onedrive():
        while not end.wait(.4):
            if a.net.is_set():
                try:
                    bring(a.drive, b.drive), bring(b.drive, a.drive)
                except OSError:                                # a file that went away in between
                    pass
    threading.Thread(target=onedrive, daemon=True).start()
    yield a.on(), b.on()
    end.set()
    for x in (a, b):
        if x.p:
            x.p.stdin.close()
            x.p.wait(20)
        server.stop(x.data)


def first(a):
    url = a(f"start {a.drive}")
    x = Browser(url)
    x.post("/setup", name="The Owner", username="owner", password=PW, again=PW, company="VijethaArc", state_code="36")
    return Browser(url).sign_in()


def joined(b):
    """OneDrive needs a moment before the folder is there."""
    end = time.monotonic() + 20
    while "error" in (said := b(f"join {b.drive}") or {}) and time.monotonic() < end:
        time.sleep(.3)
    return said


def test_a_day_in_the_office(seats):
    a, b = seats
    w = first(a)
    url = joined(b)
    assert b("state")["agent"] == "guest", "FRONT has the records open, so BACK works through it"
    g = Browser(url).sign_in()
    st, t = g.get("/pcs")
    assert st == 200 and "FRONT has them open now" in t and "BACK" in t
    assert "Last sent" in w.get("/system")[1]
    a.off("now")                                               # the first window closes. BACK is still at work, so nothing changes for it
    time.sleep(7)
    assert g.get("/pcs")[0] == 200 and b("state")["agent"] == "guest"
    server.stop(a.data)                                        # Close Apex On This PC, or the PC is switched off properly
    now = b.until(agent="main", running=True)
    assert Browser(now["url"]).sign_in().get("/pcs")[0] == 200 and "BACK has them open now" in Browser(now["url"]).sign_in().get("/pcs")[1]
    a.on()
    a("open")
    assert a("state")["agent"] == "guest", "and now it is the other way round"
    a.off("now")
    b.off()
    assert not b.turn()["open"] and server.running(b.data) is None, "the last window closed, so the records are free"
    assert not list(a.drive.glob("Set Aside/*")) and not (b.root / "local" / "said.txt").exists()


def test_a_pc_that_lost_its_power(seats):
    a, b = seats
    first(a)
    joined(b)
    a.cut_power()
    b.until(agent="guest")
    time.sleep(6)
    now = b("state")
    assert now["agent"] == "guest" and not server.running(b.data), "nobody but a person decides to go on without FRONT"
    t = b("page take")
    assert "The records are open on FRONT, which cannot be reached" in t and "Open The Records Here" in t
    url = b("take")
    assert b("state")["agent"] == "main"
    assert Browser(url).sign_in().get("/pcs")[0] == 200
    a.on()
    a("open")
    assert a("state")["agent"] == "guest"


def test_opening_again_right_after_closing(seats):
    a, _ = seats
    first(a)
    a.off("now")
    a.on()
    url = a("open")
    assert a("state")["agent"] == "main" and Browser(url).sign_in()
    a.off()
    a.on()
    assert Browser(a("open")).sign_in() and not a("state")["problem"]


def test_no_network_between_the_pcs(seats):
    """BACK is somewhere else: it cannot reach FRONT, and OneDrive shows that FRONT has the records open."""
    a, b = seats
    first(a)
    time.sleep(8)
    b.p.stdin.write(f"join {b.drive}\n")
    b.p.stdin.flush()
    b.p.stdout.readline()
    b.off("now")
    b.env["APEX_FIND"] = "1"
    b.on()
    b("open")
    now = b("state")
    assert now["held"] == "take" and "open on FRONT" in now["problem"]
    assert "Open The Records Here" in b("page wait") and 'http-equiv="refresh"' in b("page wait")
    a.off()
    assert b.until(agent="main", running=True)["ready"], "it opens by itself when FRONT has closed"
    assert Browser(b("state")["url"]).sign_in()


def test_a_backup_is_restored_for_every_pc(seats):
    a, b = seats
    first(a)
    joined(b)
    copy = next((a.data / "backups").glob("*daily.db"), None)
    if not copy:
        time.sleep(3)
        copy = next((a.data / "backups").glob("*daily.db"))
    assert "open on FRONT" in b(f"restore {copy}")
    b.off("now")
    assert a(f"restore {copy}").startswith("http"), "restored, and open again"
    a.off()
    assert not a.turn()["open"] and a.turn()["n"] >= 0


def test_back_to_one_main_pc(seats):
    a, b = seats
    first(a)
    joined(b)
    b.off("now")
    time.sleep(1)
    a("main")
    assert a("state")["agent"] == "main" and json.loads((a.root / "local" / "this-pc.json").read_text())["use"] == "main"
    time.sleep(2)
    b.on()
    b("open")
    assert "FRONT is the main PC now" in b("state")["problem"]
