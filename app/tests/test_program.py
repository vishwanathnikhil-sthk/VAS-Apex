"""Layer 2e: the Apex program round the pages: starting, stopping, taking over from an older copy, the first pages, and the menu."""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest
from conftest import ROOT
from test_access import fill_world

from apex import __version__, access, backup, menu
from apexwin import app as program
from apexwin import pc, server
from apexwin.start import StartPages


def start(tmp_path, *args):
    return subprocess.Popen([sys.executable, str(ROOT / "apex_window.py"), *args], env={**os.environ, "APEX_DATA": str(tmp_path / "data"), "APEX_LOCAL": str(tmp_path / "local")}, stdout=subprocess.DEVNULL)


def up(data, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if d := server.running(data):
            return d
        time.sleep(.1)
    raise AssertionError("The record keeper did not start")


@pytest.fixture
def here(tmp_path, monkeypatch):
    monkeypatch.setenv("APEX_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("APEX_LOCAL", str(tmp_path / "local"))
    desks, make = [], program.Desk.__init__

    def made(self, *a, **k):
        make(self, *a, **k)
        desks.append(self)
    monkeypatch.setattr(program.Desk, "__init__", made)
    yield tmp_path
    for d in desks:                                             # its watch would start the record keeper again
        d.over.set()
        d.watching.set()
    server.stop(tmp_path / "data")


def test_the_record_keeper_starts_once_and_stops(here):
    p = start(here, "--serve")
    d = up(here / "data")
    assert d["version"] == __version__
    second = start(here, "--serve")
    assert second.wait(30) == 1, "the records are opened by one process only"
    for token in ("", "wrong"):
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{d['port']}/stop", b"", {"X-Stop": token}), timeout=5)
    assert server.stop(here / "data") and p.wait(20) == 0
    assert server.running(here / "data") is None and server.stop(here / "data")


def test_a_newer_copy_takes_over(here, monkeypatch):
    start(here, "--serve")
    old = up(here / "data")
    desk = program.Desk()
    monkeypatch.setattr(program, "__version__", "99.0.0")
    monkeypatch.setattr(desk, "_begin", lambda data: {"port": 1, "gone": server.running(data)})
    assert desk._main() == "http://127.0.0.1:1/" and server.running(here / "data") is None
    assert old["version"] == __version__


def test_choosing_the_main_pc_then_closing(here):
    desk = program.Desk()
    assert not pc.load()
    url = desk.choose({"use": "main"})
    assert urllib.request.urlopen(url, timeout=10).status == 200 and pc.load() == {"use": "main"}
    assert not desk.pages.problem and desk.agent == "main"


def test_records_from_a_newer_apex_are_left_alone(here):
    data = here / "data"
    from apex.web import create_app
    create_app(data)
    import sqlite3
    c = sqlite3.connect(data / "apex.db")
    c.execute("UPDATE meta SET value = '99' WHERE key = 'schema'")
    c.commit()
    c.close()
    desk = program.Desk()
    desk.choose({"use": "main"})
    assert "newer version of Apex" in desk.pages.problem and not pc.load()


def test_a_damaged_setting_file_asks_again(here):
    f = pc.local_folder() / "this-pc.json"
    for bad in ("", "{", "[]", "{}", '{"use": "join"}', '{"use": "join", "main": {"key": "zz", "id": 1, "address": "x"}}', '{"use": "other"}', "null"):
        f.write_text(bad, encoding="utf-8")
        assert pc.load() == {}, bad
    pc.keep({"use": "main"})
    assert pc.load() == {"use": "main"} and not f.with_suffix(".part").exists()


def fetch(url, data=None):
    try:
        with urllib.request.urlopen(url, data, timeout=20) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def test_a_waiting_page_never_clears_what_was_typed(here):
    """The sign-in page clears drafts for the next person. The page shown when the main PC is away must not."""
    s = StartPages(lambda c: None, lambda f, papers: "", find_port=9)
    assert "data-signed-out" not in s.cannot("Reason") and "data-signed-out" not in fetch(s.url("lost"))[1]


def test_two_started_in_the_same_second(here):
    a, b = start(here, "--serve"), start(here, "--serve")
    up(here / "data")
    time.sleep(2)
    assert sorted([a.poll() is None, b.poll() is None]) == [False, True]


def test_an_office_proxy_is_not_asked_for_this_pc(here, monkeypatch):
    for k in ("http_proxy", "HTTP_PROXY"):
        monkeypatch.setenv(k, "http://127.0.0.1:9")
    monkeypatch.setenv("no_proxy", "")
    start(here, "--serve")
    assert up(here / "data")["version"] == __version__ and server.stop(here / "data")


def test_the_old_black_window_is_noticed(here, monkeypatch):
    desk = program.Desk()
    monkeypatch.setattr(server, "answers", lambda port: "0.2.0")
    desk.choose({"use": "main"})
    assert "command window" in desk.pages.problem


def test_first_pages(here):
    got = []
    s = StartPages(got.append, lambda f, papers: "", find_port=9)
    assert "How will this PC be used?" in fetch(s.url())[1]
    assert fetch(s.root + "/%E0%A4%85/")[0] == 404 and fetch(s.root + "/wrong/")[0] == 404 and fetch(s.root + "/")[0] == 404
    assert "Opening Apex" in fetch(s.url("main"), b"")[1]
    time.sleep(.2)
    assert got == [{"use": "main"}]
    st, t = fetch(s.url("join"), b"code=ABC&other=nowhere.invalid")
    assert st == 400 and "12 letters" in t and "nowhere.invalid" in t
    assert "could not be reached" in fetch(s.url("join"), b"code=ABCD-EFGH-JKMN&other=127.0.0.1+9")[1]
    assert "Enter the name of the main PC" in fetch(s.url("join"), b"code=ABCD-EFGH-JKMN")[1]
    s.problem = "Words"
    assert "Words" in fetch(s.url("wait"))[1]
    page = s.cannot("Reason", saving=True)
    assert "Not saved" in page and "Reason" in page and 'http-equiv="refresh"' not in page and '"/static' not in page
    assert "may or may not" in s.cannot("Reason", saving=True, sent=True) and 'http-equiv="refresh"' in s.cannot("Reason")


def test_bringing_back_a_backup(here, w):
    w.customer("From the backup")
    copy = backup.make(w.path, here / "usb")
    desk = program.Desk()
    s = desk.pages
    got = []
    s.choose = got.append
    for bad, words in (("", "not found"), (str(here / "none.db"), "not found"), (str(ROOT / "run.py"), "not a sound")):
        st, t = fetch(s.url("restore"), urllib.parse.urlencode({"other": bad}).encode())
        assert st == 400 and words in t
    st, _t = fetch(s.url("restore"), urllib.parse.urlencode({"other": f'"{copy}"'}).encode())      # as Windows copies a path
    assert st == 200 and backup.check(here / "data" / "apex.db")
    assert "From the backup" in fetch(s.url("restore"))[1] or fetch(s.url("restore"))[0] == 200


@pytest.mark.parametrize("odd", ["\0", "a" * 70, "a" * 3000, "..", "अ", "127.0.0.1 99999999", "127.0.0.1 -1", "127.0.0.1 ²", "x y z", '"', "C:\\x\0y", "/", "http://x", "127.0.0.1 0"])
def test_first_pages_take_anything_typed(here, odd):
    s = StartPages(lambda c: None, lambda f, papers: "", find_port=9, to=("127.0.0.1",))
    for page, f in (("join", {"code": "ABCD-EFGH-JKMN", "other": odd}), ("join", {"code": odd, "other": "127.0.0.1 9"}), ("join", {"code": "ABCDEFGHJKMN", "main": odd}), ("restore", {"other": odd}), ("restore", {"file": odd})):
        st, t = fetch(s.url(page), urllib.parse.urlencode(f).encode())
        assert st == 400 and 'class="note bad"' in t, (page, f)


def test_the_file_in_use_is_not_a_backup(w):
    with pytest.raises(OSError, match="in use now"):
        backup.restore(w.path, w.path)


def test_a_failed_restore_lets_the_others_go_on(here, w, monkeypatch):
    desk = program.Desk()
    desk.choose({"use": "main"})
    copy = backup.make(w.path, here / "usb")
    monkeypatch.setattr(backup, "restore", lambda *a, **k: (_ for _ in ()).throw(OSError("The disk is full")))
    st, t = fetch(desk.pages.url("restore"), urllib.parse.urlencode({"other": str(copy)}).encode())
    assert st == 400 and "The disk is full" in t and up(here / "data")
    desk.over.set()


def test_damaged_records_are_explained(here):
    (here / "data").mkdir()
    (here / "data" / "apex.db").write_bytes(b"ruined" * 4000)
    desk = program.Desk()
    t = time.monotonic()
    desk.choose({"use": "main"})
    assert "restore the latest backup" in desk.pages.problem and time.monotonic() - t < 30
    assert (here / "data" / "apex.db").read_bytes() == b"ruined" * 4000


def test_a_main_pc_that_joins_another_stops_keeping_records(here, w):
    """Its own watch must not start the record keeper again."""
    from test_link import free
    desk = program.Desk()
    desk.choose({"use": "main"})
    assert server.running(here / "data")
    main = {"id": 1, "key": "ab" * 32, "office": "x", "name": "OTHER", "address": "127.0.0.1", "port": free()}
    desk.choose({"use": "join", "main": main})
    time.sleep(13)
    assert not server.running(here / "data") and pc.load()["use"] == "join"
    desk.over.set()


def test_practice_is_kept_apart(here):
    desk = program.Desk(practice=True)
    url = desk.choose(desk.conf)
    try:
        assert "Sign in" in fetch(url)[1] and not pc.load() and not (here / "data" / "apex.db").exists()
        assert (here / "Apex Practice" / "apex.db").exists()
    finally:
        desk.over.set()


def test_the_program_checks_itself(tmp_path):
    report = tmp_path / "report.txt"
    p = start(tmp_path, "--check", str(report))
    assert p.wait(120) == 0, report.read_text(encoding="utf-8")
    assert "Everything works." in report.read_text(encoding="utf-8") and not (tmp_path / "data").exists()


# ---------------- PCs page
def test_pcs_page(w, monkeypatch):
    c = w.client("admin")
    assert "Other PCs can join only while" in c.get("/pcs").text
    assert "while the Apex program runs" in w.post(c, "/pcs/code", {}, follow_redirects=True).text

    class FakeHost:
        name, live, dropped = "MAIN-PC", {}, []

        def drop(self, n):
            self.dropped.append(n)

        def in_use_now(self):
            return set(self.live.values())
    h = FakeHost()
    w.app.config["HOST"] = h
    w.post(c, "/pcs/code", {})
    code = re.search(r'class="code">([A-Z0-9-]{14})<', c.get("/pcs").text)[1]
    assert not re.search("[01ILO]", code)
    owner = w.u("owner")["id"]
    w.con.execute("INSERT INTO pcs (name, key, added_by, created_at) VALUES ('<b>Reception</b>', 'ab', ?, '2026-12-25T10:00:00')", (owner,))
    t = c.get("/pcs").text
    assert "2 PCs open Apex" in t and "&lt;b&gt;Reception" in t and "ab" not in re.findall(r'value="(\w+)"', t)
    w.post(c, "/pcs/1/remove", {})
    w.post(c, "/pcs/1/remove", {})
    time.sleep(1.3)
    assert w.con.execute("SELECT COUNT(*) FROM history WHERE kind = 'pc' AND action = 'Removed'").fetchone()[0] == 1 and h.dropped
    assert "1 PC opens Apex" in c.get("/pcs").text
    w.app.config["OPEN_TO_OFFICE"] = lambda: False
    assert "Let Other PCs In</button>" not in c.get("/pcs").text and 'action="/pcs/code"' in c.get("/pcs").text, "another firewall may look after this PC"
    assert "Let Other PCs In</button>" in c.get("/pcs", headers={"User-Agent": "Mozilla/5.0 ApexWindow/main"}).text
    for who in ("sales", "pm", "site", "acc"):
        k = w.client(who)
        assert k.get("/pcs").status_code == 403 and w.post(k, "/pcs/code", {}).status_code == 403 and w.post(k, "/pcs/1/remove", {}).status_code == 403


# ---------------- the menu
def test_menu_shows_each_role_only_what_opens(w):
    fill_world(w)
    seen = {}
    for who in ("owner", "admin", "sales", "pm", "site", "acc"):
        c, urls = w.client(who), [p["url"] for x in menu.tree(w.u(who), "/") for s in x["subs"] for p in s["pages"]]
        assert urls and len(urls) == len(set(urls))
        for u in (x for x in urls if not x.startswith("/app/")):      # those are pages of the window
            r = c.get(u)
            assert r.status_code == 200, (who, u)
            assert r.text.count('aria-current="page"') >= 1 and 'class="crumb"' in r.text, u
        shown = re.findall(r'<div class="pages".*?</div>', c.get("/").text, re.S)
        assert sorted(re.findall(r'href="([^"]+)"', "".join(shown))) == sorted(urls)
        seen[who] = {x["name"] for x in menu.tree(w.u(who), "/")}
    assert seen["owner"] == {n for _k, n, _s in menu.MODULES} == seen["admin"]
    assert seen["site"] == {"Tasks", "Projects", "Purchase And Material", "Subcontracting", "Accounts", "Office"} and "Settings" not in seen["acc"] and "Insights" in seen["sales"]


def test_every_waiting_thing_is_counted_in_one_module(w):
    from apex import desk
    fill_world(w)
    for who in ("owner", "admin", "sales", "pm", "site", "acc"):
        c, u = w.client(who), w.u(who)
        rows, mine = desk.needs(w.con, u), {x["key"] for x in menu.tree(u, "/")}
        assert all(menu.where(r["url"].split("#")[0])[0] in mine for r in rows), who
        assert sum(int(n) for n in re.findall(r"<span>(\d+) to do", c.get("/").text)) == len(rows)


def test_menu_covers_every_page():
    """Each right that opens a list is on the menu once, and every record page belongs to a module."""
    pages = [p for _k, _n, subs in menu.MODULES for _s, ps in subs for p in ps]
    assert all(p[2] in access.RIGHTS for p in pages) and all(1 <= len(subs) for _k, _n, subs in menu.MODULES)
    for path, want in (("/accounts/ledger/2402", ("accounts", "Books", "Trial Balance")), ("/accounts", ("accounts", "Books", "Profit And Loss")), ("/accounts/entries/3", ("accounts", "Books", "Day Book")), ("/projects/1/plan", ("projects", "", "All Projects")),
                       ("/tasks/4", ("projects", "", "All Projects")), ("/workspace/7", ("tasks", "", "My Tasks")), ("/vendor-bills/1", ("accounts", "Payables", "Vendor Bills")), ("/requests/3", ("purchase", "Purchase", "Purchase Requests")), ("/", (None, None, None)), ("/help", (None, None, None))):
        assert menu.where(path) == want, path
    assert menu.where("/money/3", "receipts")[2] == "Receipts Register" and menu.where("/money/3")[2] == "Payments Register"


# ---------------- papers stay inside the window
def test_a_pdf_opens_inside_an_apex_page(w):
    fill_world(w)
    c = w.client("owner")
    q = w.con.execute("SELECT id FROM quotes ORDER BY id LIMIT 1").fetchone()[0]
    u = f"/quotes/{q}/pdf"
    raw = c.get(u)
    assert raw.data.startswith(b"%PDF") and raw.headers["Content-Security-Policy"] == "frame-ancestors 'self'"
    page = c.get(u, headers={"Sec-Fetch-Dest": "document"})
    assert page.mimetype == "text/html" and f'<iframe class="paper" src="{u}#navpanes=0"' in page.text and "Close" in page.text and "default-src 'self'" in page.headers["Content-Security-Policy"]
    assert c.get(u, headers={"Sec-Fetch-Dest": "iframe"}).data.startswith(b"%PDF")
    kept = c.get(u + "?save=1", headers={"Sec-Fetch-Dest": "document"})
    assert kept.data.startswith(b"%PDF") and kept.headers["Content-Disposition"].startswith("attachment")


def test_a_web_page_cannot_reach_apex_on_this_pc(tmp_path):
    """Not even before the first Owner exists, when nobody is signed in to protect the first page."""
    from apex.web import create_app
    c = create_app(tmp_path).test_client()
    d = {"name": "Evil", "username": "evil", "password": "one two three four", "again": "one two three four"}
    assert c.post("/setup", data=d, headers={"Origin": "https://evil.example"}).status_code == 400
    assert c.get("/setup", base_url="http://evil.example:8060").status_code == 400
    assert c.post("/setup", data=d, headers={"Origin": "http://127.0.0.1:8060"}, base_url="http://127.0.0.1:8060").status_code == 302


def test_window_buttons_only_in_the_program(w):
    c = w.app.test_client()
    assert "data-win" not in c.get("/sign-in").text
    t = c.get("/sign-in", headers={"User-Agent": "Mozilla/5.0 ApexWindow/guest"}).text
    assert t.count("data-win=") == 3 and 'class="own-bar"' in t
    assert json.dumps(server.running("/nowhere")) == "null"
