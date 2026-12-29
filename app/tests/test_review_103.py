# ruff: noqa: F811 - fixtures of the other test files
"""The review of 1.0.3, the points about the window, the link between PCs, backups, pages and pictures. Each test names the point it is for."""
import contextlib
import hashlib
import http.server
import io
import json
import os
import re
import socket
import sqlite3
import subprocess
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import urlencode

import pytest
from conftest import PW, ROOT, World
from test_link import get, office  # noqa: F401 - a fixture
from test_program import fetch, here, up  # noqa: F401 - a fixture
from test_trade import call, s, sign_in  # noqa: F401 - a fixture

from apex import access, backup, bill, db, files, link, printing
from apexwin import app as program
from apexwin import pc, server
from apexwin.window import order


@pytest.fixture
def w(tmp_path):
    x = World(tmp_path)
    yield x
    x.con.close()


# ------------------------------------------------------------------ C1: words in a chart stay words
def test_c1_a_name_in_a_chart_is_never_read_as_html():
    t = (ROOT / "trade" / "ui" / "vz.js").read_text(encoding="utf-8")
    assert "dataset.tip" not in t and "tip.innerHTML" not in t and 'data-tip="' not in t


# ------------------------------------------------------------------ H1: who may tell the window what to do
def test_h1_only_apexs_own_page_moves_the_window():
    own = {"http://127.0.0.1:8730", "http://127.0.0.1:50123"}
    say = lambda what, arg="": json.dumps(["apex", json.dumps([what, arg]), ""])  # noqa: E731
    ok = "http://127.0.0.1:8730/app/"
    assert order(ok, say("min"), own, False) == ("min", "") and order("http://127.0.0.1:50123/k/", say("close"), own, False)
    for bad in ("https://evil.example/", "http://127.0.0.1:9/", "http://127.0.0.1:8730.evil.example/", "http://localhost:8730/", "http://a@127.0.0.1:8730/", "file:///C:/a.html", "about:blank", "", None):
        assert order(bad, say("min"), own, True) is None, bad
    assert order(ok, say("allow"), own, True) and order(ok, say("allow"), own, False) is None      # only the main PC asks Windows
    assert order(ok, say("pull", ["ne", 4, -3.5]), own, False) == ("pull", ["ne", 4, -3.5])
    for body in (say("pull", ["ne", 4]), say("pull", ["ne", "4", 1]), say("pull", 5), say("pull", ["s", 1, 1]), say("pull", ["n", 1e9, 1]), say("run", "calc.exe"), json.dumps(["apex", json.dumps(["min"]), ""]), json.dumps(["apex", json.dumps({"min": 1}), ""]), json.dumps(["apex", 5, ""]), json.dumps("apex")):
        assert order(ok, body, own, True) is None, body


# ------------------------------------------------------------------ H4 to H7: the link
def test_h4_a_link_is_ended_only_by_the_thread_that_carries_it(office, monkeypatch):
    import ssl
    who, real = [], ssl.SSLSocket.shutdown
    monkeypatch.setattr(ssl.SSLSocket, "shutdown", lambda self, how: (who.append(threading.current_thread().name), real(self, how)))
    gs = [office.guest(office.join(f"PC-{n}")) for n in range(4)]
    stop, bad = threading.Event(), []

    def busy(g):
        while not stop.is_set():
            with contextlib.suppress(Exception):
                get(g, "/sign-in")
    monkeypatch.setattr(threading, "excepthook", lambda a: bad.append(repr(a.exc_value)))
    ts = [threading.Thread(target=busy, args=(g,)) for g in gs]
    [t.start() for t in ts]
    time.sleep(.5)
    for n in range(1, 5):
        office.host.drop(n)
    time.sleep(1.6)
    stop.set()
    [t.join(20) for t in ts]
    assert not bad and not office.host.live and threading.current_thread().name not in who


def test_h5_a_pc_removed_while_it_greets_does_not_stay(office):
    m = office.join()
    c = link._open("127.0.0.1", office.host.port, f"pc:{m['id']}", bytes.fromhex(m["key"]))
    try:
        office.w.con.execute("UPDATE pcs SET removed_at = ? WHERE id = ?", (db.now(), m["id"]))      # after its key was checked, before it asks for pages
        link._say(c, do="pages")
        c.settimeout(5)
        try:
            said = c.recv(200)
        except OSError:
            said = b""
        assert b'"ok": true' not in said and not office.host.live
    finally:
        c.close()


def test_h6_a_slow_talker_is_let_go(office, monkeypatch):
    m = office.join()
    monkeypatch.setattr(link, "HELLO", 1)
    monkeypatch.setattr(link._hear, "__defaults__", (4000, 1))
    c = link._open("127.0.0.1", office.host.port, f"pc:{m['id']}", bytes.fromhex(m["key"]))
    t, gone = time.monotonic(), False
    while time.monotonic() - t < 6 and not gone:
        try:
            c.sendall(b" ")
            time.sleep(.2)
        except OSError:
            gone = True
    c.close()
    assert gone and time.monotonic() - t < 5


def test_h6_the_code_is_looked_at_again_when_it_is_used(office):
    code = office.code()
    for change in ("UPDATE users SET active = 0 WHERE username = 'owner'", "UPDATE users SET active = 1, role = 'Sales' WHERE username = 'owner'"):      # M5
        office.w.con.execute(change)
        with pytest.raises(link.LinkError):
            link.join("127.0.0.1", code, "X", office.host.port)
    office.w.con.execute("UPDATE users SET role = 'Owner' WHERE username = 'owner'")
    assert link.join("127.0.0.1", code, "X", office.host.port)["id"]


def test_h7_a_slow_large_answer_comes_whole(office):
    """The window has finished asking, and the answer is a PDF that takes its time."""
    whole = os.urandom(300_000)

    class Slow(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(whole)))
            self.end_headers()
            for i in range(0, len(whole), 100_000):
                self.wfile.write(whole[i:i + 100_000])
                self.wfile.flush()
                time.sleep(.6)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Slow)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    g = office.guest(office.join())
    office.host.page_port = srv.server_address[1]
    with socket.create_connection(("127.0.0.1", g.page_port), 10) as c:
        c.sendall(b"GET /a.pdf HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        c.shutdown(socket.SHUT_WR)
        got = b""
        c.settimeout(15)
        while b := c.recv(65536):
            got += b
    srv.shutdown()
    assert got.partition(b"\r\n\r\n")[2] == whole


# ------------------------------------------------------------------ H8 to H10: backups
def test_h8_a_backup_brings_only_its_own_papers(w, tmp_path):
    usb = tmp_path / "usb"
    copy = backup.make(w.path, usb)
    (usb / "files" / "ab").mkdir(parents=True)
    (usb / "files" / "ab" / ("ab" + "0" * 62)).write_bytes(b"planted")
    secret = tmp_path / "secret.txt"
    secret.write_text("private")
    (usb / "files" / "ab" / ("ab" + "1" * 62)).symlink_to(secret)
    (usb / "business").mkdir()
    (usb / "business" / "x").symlink_to(tmp_path)
    for n, papers in enumerate((False, True)):
        to = tmp_path / f"to{n}" / "apex.db"
        to.parent.mkdir()
        backup.restore(copy, to, papers=papers)
        got = [p.name for p in to.parent.rglob("*") if p.is_file() and "files" in p.parts]
        assert got == (["ab" + "0" * 62] if papers else []), got
        assert not any(p.is_symlink() for p in to.parent.rglob("*")) and not list(to.parent.rglob("*.part"))


def test_h9_records_are_held_while_a_backup_comes_back(here, w, monkeypatch):
    copy = backup.make(w.path, here / "usb")
    desk = program.Desk()
    desk.choose({"use": "main"})
    old, seen = up(here / "data"), []

    def restore(file, path, papers=False):
        seen.append((server._hold(here / "data") is None, papers))
        raise OSError("The disk is full")
    monkeypatch.setattr(backup, "restore", restore)
    st, t = fetch(desk.pages.url("restore"), urlencode({"other": str(copy), "papers": "yes"}).encode())
    assert st == 400 and "The disk is full" in t and seen == [(True, True)]
    new = up(here / "data")
    assert new["token"] != old["token"] and not desk.watching.is_set(), "the watch goes on, so the records are opened again if they ever stop"
    monkeypatch.setattr(server, "stop", lambda *a: False)
    assert "did not close" in desk.bring_back(str(copy)) and not desk.watching.is_set()
    monkeypatch.undo()


def test_h9_one_restore_at_a_time(tmp_path, monkeypatch, w):
    from apexwin.start import StartPages
    monkeypatch.setenv("APEX_LOCAL", str(tmp_path / "l"))
    monkeypatch.setenv("APEX_DATA", str(tmp_path / "d"))
    copy, ran, go = backup.make(w.path, tmp_path / "usb"), [], threading.Event()
    p = StartPages(lambda c: None, lambda f, papers: (ran.append(f), go.wait(5), "No")[2], find_port=9)
    send = lambda: p.app.test_client().post(f"/{p.key}/restore", data={"other": str(copy)}).status_code  # noqa: E731
    t = threading.Thread(target=send)
    t.start()
    time.sleep(.4)
    assert send() == 302 and len(ran) == 1
    go.set()
    t.join(5)
    assert not p.busy and send() == 400


def test_h10_a_copy_opens_no_door(w, tmp_path):
    c = w.client("owner")
    with c.session_transaction() as x:
        token = x["t"]
    kept = w.con.execute("SELECT token FROM sessions").fetchall()
    assert token not in [r[0] for r in kept] and hashlib.sha256(token.encode()).hexdigest() in [r[0] for r in kept]
    code = link.new_code(w.con, w.u("owner"))
    copy = backup.make(w.path, tmp_path / "b")
    raw = copy.read_bytes()
    assert code.encode() not in raw and token.encode() not in raw
    with contextlib.closing(sqlite3.connect(copy)) as con:
        assert con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
    assert link.code_now(w.con) == code and w.client("owner").get("/help").status_code == 200      # here nothing changed


# ------------------------------------------------------------------ H25: parts that could stop
def test_h25_a_stray_mark_far_off_the_page():
    from core import pdfimport
    ch = lambda x, c, r=None: {"c": c, "l": x, "r": r or x + 5, "cy": 0, "h": 10}  # noqa: E731
    row = [ch(10, "1"), ch(100, "2"), ch(200, "3"), ch(-1e12, "4"), ch(1e12, "5", 1e12 + 9)]
    t = time.monotonic()
    pdfimport._columns([{"chars": row, "cy": 0, "h": 10, "y": n, "page": 0} for n in range(4)], 0)
    assert time.monotonic() - t < 5


def test_h25_a_letter_nested_without_end():
    from core import letterhtml
    out = letterhtml.clean("<div>" * 30_000 + "Deep words" + "</div>" * 30_000 + "<p>After</p>")
    assert "Deep words" in out and "After" in out
    assert "tail" in letterhtml.clean("<p>one<table><tr><td>x</td></tr></table>tail</p>")           # M15
    assert letterhtml.clean("<table><tr><th>a</th></tr><tr><td>b</td><td>c</td></tr></table>").count("<th>") == 2


@pytest.mark.parametrize(("v", "want"), [(None, "0.00"), ("", "0.00"), ("1,000", "1,000.00"), ("x", "0.00"), (-5, "5.00")])
def test_h25_a_draft_prints_without_figures(v, want):
    from core.pdfgen import money
    assert money(v).endswith(want)


def test_h25_a_damaged_quotation_never_restarts_the_numbers(tmp_path):
    from core import storage
    a = storage.SharedStore(str(tmp_path / "s"), user="A")
    os.makedirs(a.p("quotes"), exist_ok=True)
    Path(a.p("quotes"), "ab12.json").write_text("{ broken")
    with pytest.raises(storage.StorageError):
        storage.SharedStore(str(tmp_path / "s"), user="B").allocate_number("VA/Q", "26-27")
    os.remove(Path(a.p("quotes"), "ab12.json"))
    os.makedirs(a.p("orders"), exist_ok=True)
    Path(a.p("orders"), "cd34.json").write_text("{ broken")                         # another folder has nothing to do with it
    b = storage.SharedStore(str(tmp_path / "s"), user="B")
    b.load_docs("orders", None)
    assert b.allocate_number("VA/Q", "26-27") == "VA/Q/26-27/001"


def test_h25_a_lock_is_ours_until_its_file_is_gone(tmp_path, monkeypatch):
    from core import storage
    k = storage.FileLock(str(tmp_path), "x")
    k.acquire()
    real, tries = os.remove, []

    def busy(p):
        tries.append(k.path in storage.FileLock.HELD)
        if len(tries) < 4:
            raise PermissionError(13, "in use")
        real(p)
    monkeypatch.setattr(storage.os, "remove", busy)
    k.release()
    monkeypatch.setattr(storage.os, "remove", real)
    assert tries == [True] * 4 and not os.path.exists(k.path) and k.path not in storage.FileLock.HELD
    monkeypatch.setattr(storage.os, "write", lambda *a: (_ for _ in ()).throw(OSError(28, "No space")))
    with pytest.raises(OSError):
        storage.FileLock(str(tmp_path), "y")._try_create()
    assert not (tmp_path / "y.lock").exists()


# ------------------------------------------------------------------ medium
def test_m1_a_change_of_role_or_password_ends_the_old_window(s):
    c = s.app.test_client()
    sign_in(c, "sales")
    assert call(c, "list_quotes")["ok"]
    ow = s.app.test_client()
    sign_in(ow, "owner")
    u = s.who("sales")
    key = next(k for k, a in s.trade.open.items() if a._person["id"] == f"u-{u['id']}")
    s.trade.files["t"] = (key, "x")
    ow.post(f"/users/{u['id']}", data={"csrf": ow.apex, "do": "save", "name": u["name"], "role": "Site Engineer"})
    assert key not in s.trade.open and "t" not in s.trade.files and not call(c, "list_quotes")["ok"] and not call(c, "new_quote", "VA")["ok"]


def test_m2_m3_what_each_role_may_ask(s):
    c = s.app.test_client()
    sign_in(c, "site")
    for name, args in (("order_handoff", ["x"]), ("open_lock", ["order", "x"]), ("release_lock", ["so", "x"]), ("open_lock", ["zz", "x"])):
        assert not call(c, name, *args)["ok"], name
    assert call(c, "measures")["data"]["rows"] == [] and call(c, "product_search", "a")["data"] == []
    k = s.app.test_client()
    sign_in(k, "sales")
    assert call(k, "open_lock", "so", "a-b")["data"]["mine"]
    api = next(iter(s.trade.open.values()))
    assert api._lock_path("a-b", "c") != api._lock_path("a", "b-c")


@pytest.mark.parametrize("name", ["", ".", "..", "../x", "a/b", None, 5, "/etc/passwd"])
def test_m4_a_file_is_one_plain_name(tmp_path, name):
    from api import base
    (tmp_path / "d").mkdir()
    (tmp_path / "x").write_text("no")
    with pytest.raises(base.StorageError):
        base.file_in(str(tmp_path / "d"), name)


def test_m4_a_link_to_another_place_is_not_a_file_here(tmp_path):
    from api import base
    (tmp_path / "d").mkdir()
    (tmp_path / "x").write_text("no")
    (tmp_path / "d" / "ok.txt").write_text("yes")
    (tmp_path / "d" / "l.txt").symlink_to(tmp_path / "x")
    assert base.file_in(str(tmp_path / "d"), "ok.txt") and base.file_in(str(tmp_path / "d"), "l.txt") is None and base.file_in(str(tmp_path / "d"), "none") is None


def test_m5_a_code_ends_with_the_right_to_make_one(w):
    code = link.new_code(w.con, w.u("admin"))
    assert link.code_now(w.con) == code
    w.post(w.client("owner"), f"/users/{w.u('admin')['id']}", {"do": "switch"})
    assert link.code_now(w.con) == ""


def test_m7_where_the_second_copy_may_go(w, tmp_path):
    (tmp_path / "usb").mkdir()
    backup.fit(str(tmp_path / "usb"), w.app.config["DATA"] / "in")
    for bad in ("\\\\server\\share", "//server/share", "relative", str(tmp_path / "none"), str(w.app.config["DATA"]), str(Path(w.app.config["DATA"]) / "backups"), "/"):
        with pytest.raises(db.Problem):
            backup.fit(bad, w.app.config["DATA"])


def test_m8_a_main_pc_that_does_not_close_stays_the_main_pc(here, monkeypatch):
    desk, said = program.Desk(), []
    desk.choose({"use": "main"})
    real = server.stop
    monkeypatch.setattr(server, "stop", lambda *a: False)
    monkeypatch.setattr(pc, "with_windows", lambda on: said.append(on))
    desk.choose({"use": "join", "main": {"id": 1, "key": "ab" * 32, "office": "x", "name": "O", "address": "127.0.0.1", "port": 9}})
    assert "still the main PC" in desk.pages.problem and pc.load() == {"use": "main"} and False not in said and not desk.watching.is_set()
    monkeypatch.setattr(pc, "say", lambda *a: None)
    assert program.main(["--quit"]) == 1 and False not in said
    monkeypatch.setattr(server, "stop", real)


def test_m10_nothing_is_written_before_it_is_accepted(w, tmp_path):
    with pytest.raises(db.Problem):
        files.add(w.con, w.u("pm"), tmp_path / "x", "project", 999, [("a.txt", b"hello")])
    assert not (tmp_path / "x").exists()


def test_m11_a_team_backup_takes_no_links(tmp_path):
    from core import backup as team
    (tmp_path / "root").mkdir()
    (tmp_path / "root" / "a.json").write_text("{}")
    (tmp_path / "secret").write_text("s")
    (tmp_path / "root" / "l").symlink_to(tmp_path / "secret")
    r = team.make(str(tmp_path / "root"), str(tmp_path / "out"), "A", "1")
    names = zipfile.ZipFile(r["path"]).namelist()
    assert "a.json" in names and "l" not in names and r["skipped"]


@pytest.mark.skipif(os.name == "nt", reason="Windows gives rights by folder")
def test_m12_a_secret_is_private_from_its_first_byte(w, tmp_path, monkeypatch):
    assert (Path(w.app.config["DATA"]) / "secret.key").stat().st_mode & 0o777 == 0o600
    real, modes = os.open, []
    monkeypatch.setattr(files.os, "open", lambda p, f, m=0o777: modes.append((m, bool(f & os.O_EXCL))) or real(p, f, m))
    files.private(tmp_path / "k", "x")
    assert modes == [(0o600, True)] and (tmp_path / "k").read_text() == "x"


def test_m13_guessing_names_does_not_free_a_locked_one(w):
    c = w.client()
    for _ in range(12):
        c.post("/sign-in", data={"username": "nobody here", "password": "x"})
    was = c.post("/sign-in", data={"username": "nobody here", "password": "x"}).text
    ts = [threading.Thread(target=lambda n=n: [access._nobody(f"n{n}-{i}") for i in range(400)]) for n in range(6)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert re.search("minute|wait", was) and c.post("/sign-in", data={"username": "nobody here", "password": "x"}).status_code == 400


def test_m14_the_first_pages_answer_only_their_own_window(tmp_path, monkeypatch):
    from apexwin.start import StartPages
    monkeypatch.setenv("APEX_LOCAL", str(tmp_path))
    p = StartPages(lambda c: None, lambda f, papers: "", find_port=9)
    c = p.app.test_client()
    assert c.get(f"/{p.key}/", headers={"Host": "evil.example"}).status_code == 400
    assert c.post(f"/{p.key}/main", headers={"Origin": "https://evil.example"}).status_code == 400 and not p.busy
    r = c.get(f"/{p.key}/")
    assert r.status_code == 200 and r.headers["Cache-Control"] == "no-store" and r.headers["Referrer-Policy"] == "same-origin" and "frame-ancestors" in r.headers["Content-Security-Policy"]


@pytest.mark.parametrize("v", ["=1+1", "\u2003=1+1", "\u200b=1+1", "\x0b=1", "\t=1", "\n@x", "\ufeff+cmd", " \u00a0-x"])
def test_m16_no_cell_runs_as_a_formula(v):
    from core.csvsafe import csv_safe
    assert csv_safe(v) == "'" + v and csv_safe("-5.00") == "-5.00" and csv_safe("Plain") == "Plain"


def test_m23_damaged_versions_are_still_put_in_order():
    from core.storage import age
    assert sorted([{"version": None}, {"version": "3", "updated_at": None}, {"version": "x"}, {}, {"version": 2, "updated_at": 5}], key=age)[-1]["version"] == "3"


def test_m24_a_bomb_with_a_false_size_is_stopped(monkeypatch):
    from apex.rules import importer
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/a.xml", b"0" * 3_000_000)
    monkeypatch.setattr(importer, "MAX_UNPACKED", 1_000_000)
    raw = b.getvalue().replace((3_000_000).to_bytes(4, "little"), (10).to_bytes(4, "little"))
    with pytest.raises(ValueError, match="too large|not a readable"):
        importer.check_zip(raw)
    with pytest.raises(ValueError, match="too large"):
        importer.check_zip(b.getvalue())


def test_m28_papers_with_odd_details(w):
    assert printing.LINES.get("zz", "Company") == "Company" and bill.QR_MOST == 2953
    party = printing._party("To", {"name": "A", "address": "", "state_code": "", "gstin": ""})
    assert any("Not stated" in t for t, _ in party)


@pytest.mark.parametrize("q", ["endpoint=x", "_external=1", "_anchor=a", "_scheme=javascript", "values=1", "as=pdf&endpoint=y", "page=2&_method=x"])
def test_m29_no_word_in_the_address_stops_a_page(w, q):
    c = w.client("owner")
    for u in ("/accounts/trial", "/accounts/gst", "/accounts/entries", "/accounts/vendors"):
        assert c.get(f"{u}?{q}").status_code == 200, (u, q)
    assert w.post(c, "/accounts/vendors", {"vid": "²"}).status_code == 400


# ------------------------------------------------------------------ the desk and the way in
def test_every_room_gets_the_light():
    t = (ROOT / "apex" / "static" / "gate.js").read_text(encoding="utf-8")
    assert sorted(int(n) for n in re.search(r"ORDER = \[([\d, ]+)\]", t)[1].split(",")) == list(range(12))


def test_waiting_pages_stay_light(here):
    from apexwin.start import StartPages
    p = StartPages(lambda c: None, lambda f, papers: "", find_port=9)
    for page in ("wait", "lost"):
        assert "rooms.js" not in fetch(p.url(page))[1] and "gate.js" not in fetch(p.url(page))[1]
    assert "rooms.js" in fetch(p.url())[1]


def test_scripts_can_be_read():
    for f in [*(ROOT / "trade" / "ui").glob("*.js"), *(ROOT / "apex" / "static").glob("*.js")]:
        assert subprocess.run(["node", "--check", str(f)], capture_output=True).returncode == 0, f.name


def test_password_change_starts_a_new_session(w):
    c = w.client("sales")
    with c.session_transaction() as x:
        x["left"], was = "over", x["t"]
    w.post(c, "/password", {"old": PW, "new": "green hills nine", "again": "green hills nine"})
    with c.session_transaction() as x:
        assert "left" not in x and x["t"] != was
