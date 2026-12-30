"""Layer 2f: the records in a OneDrive folder. Every PC here has its own copy of the folder, and `bring` does what OneDrive does between them:
late, in any order, or not at all."""
import contextlib
import json
import random
import shutil
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib

import pytest
from conftest import PW

from apex import access, backup, db, files, link
from apex.db import Problem
from apex.web import create_app
from apexwin import pc, shared
from apexwin.shared import CARD, Elsewhere, Shared
from apexwin.start import StartPages


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(shared, "ARRIVE", 0)
    monkeypatch.setattr(shared, "_again", lambda do, tries=8: do())
    for k in ("OneDriveCommercial", "OneDrive", "OneDriveConsumer"):
        monkeypatch.delenv(k, raising=False)


def bring(a, b, skip=lambda rel: False):
    """What OneDrive does from one PC to another: a newer file replaces an older one."""
    for f in sorted(p for p in a.rglob("*") if p.is_file()):
        rel = f.relative_to(a)
        to = b / rel
        if f.suffix != ".tmp" and not skip(rel.as_posix()) and (not to.exists() or to.stat().st_mtime_ns < f.stat().st_mtime_ns):
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, to)


class PC:
    def __init__(self, root, name):
        self.name, self.data, self.drive = name, root / name / "data", root / name / "OneDrive" / "Apex Records"
        self.drive.parent.mkdir(parents=True)
        self.conf, self.s = None, None

    def start(self):
        self.conf = shared.start(self.drive, self.data, self.name)

    def join(self):
        self.conf = shared.join(self.drive, self.data)

    def look(self):
        return Shared(self.conf, self.data, self.name).look()["state"]

    def open(self, force=False):
        s = Shared(self.conf, self.data, self.name, force)
        s.take()
        create_app(self.data)
        s.settle(self.data / "apex.db")
        self.s = s

    def close(self):
        said, self.s = self.s.close(), None
        return said

    def crash(self):
        self.s = None

    @contextlib.contextmanager
    def con(self):
        with contextlib.closing(db.connect(self.data / "apex.db")) as c:
            yield c

    def save(self, name):
        """One entry in the database and one document."""
        with self.con() as c, db.tx(c):
            if not c.execute("SELECT 1 FROM users").fetchone():
                access.add_user(c, None, "owner", "Owner", "Owner", PW, must_change=False)
            c.execute("INSERT INTO customers (name, state_code, created_at) VALUES (?, '36', ?)", (name, db.now()))
            db.log(c, None, "customer", 1, "Created", name)
        f = self.data / "business" / "1 Quotations" / "_data" / f"{name}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"doc_no": name}), encoding="utf-8")

    def paper(self, words):
        sha = files.check("a.txt", words.encode())[3]
        p = files.where(self.data, sha)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(words.encode())
        return sha

    def has(self):
        """Every entry in the records here, when both halves of it are."""
        with self.con() as c:
            names = {r[0] for r in c.execute("SELECT name FROM customers")}
        docs = {f.stem for f in (self.data / "business" / "1 Quotations" / "_data").glob("*.json")} if (self.data / "business" / "1 Quotations" / "_data").is_dir() else set()
        assert names == docs, "the database and the documents belong together"
        return names

    def aside(self):
        """What the lists in Set Aside name."""
        return "\n".join(f.read_text(encoding="utf-8") for f in (self.drive / "Set Aside").glob("*.txt"))


@pytest.fixture
def two(tmp_path):
    a, b = PC(tmp_path, "FRONT"), PC(tmp_path, "BACK")
    a.start()
    a.open()
    a.save("First")
    return a, b


def test_one_closes_and_the_other_goes_on(two):
    a, b = two
    sha = a.paper("a paper")
    pdf = a.data / "business" / "pdf" / "2026-27" / "Q1.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF-1")
    assert a.close() == ""
    bring(a.drive, b.drive)
    b.join()
    assert b.look() == "free"
    b.open()
    assert b.has() == {"First"}
    b.save("Second")
    b.s.send()
    assert files.where(b.data, sha).read_bytes() == b"a paper" and (b.data / "business" / "pdf" / "2026-27" / "Q1.pdf").read_bytes() == b"%PDF-1"
    assert b.close() == ""
    bring(b.drive, a.drive)
    a.open()
    assert a.has() == {"First", "Second"} and not a.aside() and not list(a.data.glob("backups/*before_restore*")), "nothing was lost, so nothing extra is kept"
    assert not list(a.drive.rglob("*.tmp")) and not (a.data / "sending").exists() or not any((a.data / "sending").iterdir())


def test_the_same_pc_goes_on_without_fetching(two, monkeypatch):
    a, _ = two
    a.close()
    monkeypatch.setattr(Shared, "_bring", lambda *x: pytest.fail("its own records are the latest"))
    a.open()
    assert a.s.send() is False, "nothing is new, so nothing is sent"
    a.close()


def test_after_a_power_cut_the_same_pc_has_everything(two):
    a, b = two
    a.s.send()
    a.save("Not sent")
    a.crash()
    assert a.look() == "mine"
    a.open()
    assert a.has() == {"First", "Not sent"}
    a.close()
    bring(a.drive, b.drive)
    b.join()
    b.open()
    assert b.has() == {"First", "Not sent"} and not a.aside()


def test_a_file_that_is_still_on_its_way(two):
    a, b = two
    a.close()
    bring(a.drive, b.drive, skip=lambda rel: rel.startswith("Records/"))
    b.join()
    assert b.look() == "coming"
    with pytest.raises(Elsewhere, match="FRONT.*have not arrived"):
        b.open()
    pack = next((a.drive / "Records").glob("*.zip"))
    (b.drive / "Records").mkdir(exist_ok=True)
    (b.drive / "Records" / pack.name).write_bytes(b"\0" * pack.stat().st_size)      # as a file looks that is made first and filled later
    with pytest.raises(Elsewhere):
        b.open()
    bring(a.drive, b.drive)
    shutil.copy2(pack, b.drive / "Records" / pack.name)
    b.open()
    assert b.has() == {"First"}


def test_nothing_there_yet(two):
    a, b = two
    with pytest.raises(Problem, match="wait until OneDrive"):
        b.join()
    b.drive.mkdir(exist_ok=True)
    shutil.copy2(a.drive / CARD, b.drive / CARD)
    b.join()
    with pytest.raises(Elsewhere, match="not brought the records"):
        b.look()


def test_a_turn_seen_on_the_network_is_waited_for(two):
    """B worked over the link with A. A closed, but OneDrive shows B only the turn before: that one must not be taken for the latest."""
    a, b = two
    a.close()
    bring(a.drive, b.drive)
    b.join()
    a.open()
    a.save("Second")
    s = Shared(b.conf, b.data, b.name)
    assert s.look()["state"] == "free"
    s.saw([a.s.mine["epoch"], a.s.me])
    a.close()
    assert b.look() == "coming"
    with pytest.raises(Elsewhere):
        b.open()
    bring(a.drive, b.drive)
    b.open()
    assert b.has() == {"First", "Second"}


def test_going_on_without_a_pc_that_has_them_open(two):
    a, b = two
    a.s.send()
    bring(a.drive, b.drive)
    a.save("Sent too late")
    a.s.send()                                                 # OneDrive of A has no network now
    a.save("Never sent")
    lost = a.paper("a lost paper")
    b.join()
    assert b.look() == "held"
    with pytest.raises(Elsewhere, match="open on FRONT"):
        b.open()
    b.open(force=True)
    b.save("Of B")
    b.s.send()
    bring(b.drive, a.drive)
    assert a.s.beaten()
    a.s.lost = True
    assert a.close() == ""
    listed = a.aside()
    assert "Sent too late" in listed and "Never sent" in listed and "First" not in listed and "Of B" not in listed
    whole = next((a.drive / "Set Aside").glob("*.db"))
    assert backup.check(whole) and next((a.drive / "Set Aside").glob("* files/files/*/*")).name == lost
    assert "Set Aside" in (a.data / "set-aside.txt").read_text(encoding="utf-8")
    b.close()
    bring(b.drive, a.drive)
    bring(a.drive, b.drive)
    a.open()
    assert a.has() == {"First", "Of B"} and len(list((a.drive / "Set Aside").glob("*.txt"))) == 1, "set aside once"
    assert not files.where(a.data, lost).exists()


def test_the_same_when_apex_was_not_running_there(two):
    a, b = two
    a.s.send()
    bring(a.drive, b.drive)
    a.save("Not sent")
    a.crash()
    b.join()
    b.open(force=True)
    b.save("Of B")
    b.close()
    bring(b.drive, a.drive)
    a.open()
    assert a.has() == {"First", "Of B"} and "Not sent" in a.aside() and "First" not in a.aside()
    assert list(a.data.glob("backups/*before_restore*"))


def test_nothing_is_set_aside_when_nothing_is_lost(two):
    a, b = two
    a.s.send()
    bring(a.drive, b.drive)
    a.crash()                                                  # the PC was switched off with Apex open, after everything was sent
    b.join()
    b.open(force=True)
    b.close()
    bring(b.drive, a.drive)
    a.open()
    assert not a.aside() and not (a.data / "set-aside.txt").exists()


def test_two_open_at_the_same_moment(two):
    a, b = two
    a.close()
    bring(a.drive, b.drive)
    b.join()
    a.open(), b.open()                                         # neither knows of the other
    assert a.s.mine["epoch"] == b.s.mine["epoch"]
    a.save("Of A"), b.save("Of B")
    a.s.send(), b.s.send()
    bring(a.drive, b.drive), bring(b.drive, a.drive)
    assert sorted([a.s.beaten(), b.s.beaten()]) == [False, True], "both find the same winner"
    lose, win = (a, b) if a.s.beaten() else (b, a)
    lose.s.lost = True
    lose.close()
    assert ("Of A" if lose is a else "Of B") in lose.aside() and ("Of B" if lose is a else "Of A") not in lose.aside()
    win.close()
    bring(win.drive, lose.drive)
    lose.open()
    assert lose.has() == win.has()


def test_the_network_says_it_before_onedrive_does(two):
    a, b = two
    a.close()
    bring(a.drive, b.drive)
    b.join()
    a.open(), b.open()
    near = [{"turn": [x.s.mine["epoch"], x.s.me]} for x in (a, b)]
    assert sorted([a.s.beaten(near), b.s.beaten(near)]) == [False, True]


def test_onedrive_makes_a_second_copy_of_a_file(two):
    """It does so when it is unsure. The latest one of the PC counts, whatever its name is."""
    a, _ = two
    f = next((a.drive / "Turns").glob("*.json"))
    old = f.read_text(encoding="utf-8")
    a.s.send()
    f.with_name(f.stem + "-FRONT.json").write_text(old, encoding="utf-8")
    a.crash()
    seen = Shared(a.conf, a.data, a.name)
    assert seen.look()["state"] == "mine" and seen._current()["n"] == 1
    a.open()
    assert a.has() == {"First"}


def test_a_folder_that_cannot_be_used_for_a_while(two, monkeypatch):
    a, _ = two
    a.s.send()
    a.save("Second")
    with monkeypatch.context() as m:
        m.setattr(shared, "_put", lambda *x, **k: (_ for _ in ()).throw(OSError("The disk is full")))
        said = a.close()
    assert "open Apex on this PC again, before any other" in said
    a.open()
    a.close()
    assert "Second" in {f.stem for f in (a.data / "business" / "1 Quotations" / "_data").iterdir()} and a.look() == "mine"
    s = Shared(a.conf, a.data, a.name)
    s.look()
    assert not s._current()["open"]


def test_opened_by_nobody_with_onedrive_off(two, monkeypatch):
    a, _ = two
    a.close()
    monkeypatch.setattr(shared, "running", lambda folder: False)
    with pytest.raises(Problem, match="OneDrive is not running"):
        a.open()


def test_what_a_folder_must_be(tmp_path, monkeypatch):
    a, b = PC(tmp_path, "FRONT"), PC(tmp_path, "BACK")
    for bad in ("", "\0", "relative", str(tmp_path / "no" / "such"), "\\\\server\\x", str(a.data)):
        with pytest.raises(Problem):
            shared.start(bad, a.data, "FRONT")
    a.start()
    with pytest.raises(Problem, match="not empty"):
        shared.start(a.drive, b.data, "BACK")
    monkeypatch.setattr(shared, "TEST", True)
    with pytest.raises(Problem, match="real records"):
        shared.join(a.drive, b.data)


def test_a_new_office_opens_empty(tmp_path):
    a = PC(tmp_path, "FRONT")
    a.start()
    assert a.look() == "mine"
    a.open()
    a.save("First")
    a.close()
    a.open()
    assert a.has() == {"First"}


def test_a_pc_with_records_of_its_own_keeps_a_copy(two, tmp_path):
    a, b = two
    a.close()
    bring(a.drive, b.drive)
    create_app(b.data)
    b.save("Own records")
    b.join()
    b.open()
    assert b.has() == {"First"}
    kept = next(b.data.glob("backups/*before_restore*"))
    with contextlib.closing(db.connect(kept)) as c:
        assert c.execute("SELECT name FROM customers").fetchone()[0] == "Own records"


def test_a_removed_pc_stays_out_and_comes_back_when_allowed(two):
    a, b = two
    bring(a.drive, b.drive)
    b.join()
    key = link.pc_key(a.s.card["secret"], b.conf["pc"])

    def out(v):
        with a.con() as c, db.tx(c):
            db.put_quiet(c, "office", {**db.get_setting(c, "office"), "out": v})
    out({"1": key})
    a.close()
    bring(a.drive, b.drive)
    for _ in range(2):                                         # also after it is set up again
        with pytest.raises(Problem, match="was removed"):
            b.open()
        b.join()
    a.open()
    out({})
    a.close()
    bring(a.drive, b.drive)
    b.open()
    assert b.has() == {"First"}


def test_records_of_a_newer_apex(two, monkeypatch):
    a, b = two
    a.close()
    bring(a.drive, b.drive)
    b.join()
    monkeypatch.setattr(db, "SCHEMA_VERSION", 1)
    with pytest.raises(Problem, match="newer version of Apex"):
        b.open()


def test_the_office_goes_back_to_a_main_pc(two):
    a, b = two
    a.close()
    bring(a.drive, b.drive)
    b.join()
    a.open()
    a.s.end("FRONT is the main PC now.")
    a.close()
    bring(a.drive, b.drive)
    with pytest.raises(Problem, match="FRONT is the main PC now"):
        b.look()
    assert shared.ended(b.drive) and not shared.ended(b.data)


def test_old_files_go_and_named_ones_stay(two):
    a, b = two
    a.s.send()
    bring(a.drive, b.drive)
    b.join()
    for n in range(15):
        a.save(f"Entry {n}")
        assert a.s.send()
    left = sorted(p.name for p in (a.drive / "Records").glob("*.zip"))
    assert len(left) == shared.KEPT and left[-1] == a.s.mine["files"][0]["name"]


def test_only_real_work_is_sent(two):
    a, _ = two
    assert a.s.send() and not a.s.send()
    with a.con() as c:
        c.execute("UPDATE users SET last_seen = '2026-01-01', fails = 2")
        c.execute("INSERT INTO sessions (token, user_id, csrf, created_at, seen_at) VALUES ('x', 1, 'y', '', '')")
    assert not a.s.send()
    a.paper("new")
    assert a.s.send() and not a.s.send()


def test_a_pack_from_elsewhere_cannot_write_outside():
    for bad in ("../x", "/etc/x", "files/../../x", "C:\\x", "files\\..\\x", "apex.db", "backups/x", "business/a:b"):
        assert not shared._inside(bad), bad
    assert shared._inside("files/ab/cd") and shared._inside("business/pdf/2026-27/Q 1.pdf")


def test_the_worker_sends_yields_and_ends(two, monkeypatch):
    a, b = two
    monkeypatch.setattr(shared, "EVERY", 0)
    over, wake, used = threading.Event(), threading.Event(), [True]
    t = threading.Thread(target=a.s.work, args=(over, wake, lambda: used[0], lambda: []), daemon=True)
    t.start()

    def until(ask):
        end = time.monotonic() + 20
        while not ask() and time.monotonic() < end:
            time.sleep(.1)
        assert ask()
    until(lambda: a.s.mine["n"] == 1)
    a.save("Second")
    until(lambda: a.s.mine["n"] == 2)
    used[0] = False
    wake.set()                                                 # the window closed
    until(over.is_set)
    t.join(10)
    assert not a.s.lost and a.close() == "" and a.look() == "mine"
    a.open()
    bring(a.drive, b.drive)
    b.join()
    b.open(force=True)
    bring(b.drive, a.drive)
    over.clear()
    used[0] = True
    a.s.work(over, wake, lambda: True, lambda: [])
    assert over.is_set() and a.s.lost


@pytest.mark.parametrize("seed", range(12))
def test_no_entry_is_ever_lost(tmp_path, seed, monkeypatch):
    """Three PCs open, save, send, close, lose power, fill their disk and go on without each other in any order, while OneDrive brings what it likes when it likes.
    In the end each entry is in the records, or named in a list in Set Aside."""
    r, n, saved = random.Random(seed), 0, set()
    keys = random.Random(seed)
    monkeypatch.setattr(shared.secrets, "token_hex", lambda k: keys.randbytes(k).hex())      # which PC wins depends on them, so a failure can be repeated
    pcs = [PC(tmp_path, x) for x in ("ONE", "TWO", "THREE")]
    pcs[0].start()
    for p in pcs[1:]:
        bring(pcs[0].drive, p.drive)
        p.join()

    def yields(p):
        if p.s and p.s.beaten():
            p.s.lost = True
            p.close()
    put, full = shared._put, [False]

    def sometimes(*a, **k):
        if full[0] and r.random() < .5:
            raise OSError("The disk is full")
        put(*a, **k)
    monkeypatch.setattr(shared, "_put", sometimes)
    for _ in range(60):
        p, full[0] = r.choice(pcs), r.random() < .2
        do = r.choice(("open", "open", "save", "save", "send", "close", "crash", "bring", "bring", "bring", "force"))
        if do == "bring":
            q = r.choice([x for x in pcs if x is not p])
            some = r.random() < .4
            bring(p.drive, q.drive, skip=lambda rel, some=some: some and r.random() < .5)
        elif do in ("open", "force"):
            if not p.s:
                with contextlib.suppress(Problem):
                    p.open(force=do == "force" and r.random() < .5)
        elif p.s:
            yields(p)
            if not p.s:
                continue
            if do == "save":
                n += 1
                p.save(f"E{n:03d}")
                saved.add(f"E{n:03d}")
            elif do == "send":
                with contextlib.suppress(OSError):
                    p.s.send()
            elif do == "close":
                assert p.close() == "" or full[0]
            elif do == "crash":
                p.crash()
    full[0] = False
    for _ in range(3):                                         # the network is good again, and every PC is opened once more
        for p in pcs:
            for q in pcs:
                if p is not q:
                    bring(p.drive, q.drive)
        for p in pcs:
            yields(p)
            if p.s:
                p.close()
    for _ in range(2):
        for p in pcs:
            for q in pcs:
                if p is not q:
                    bring(q.drive, p.drive)
            p.open(force=True)
            p.close()
            for q in pcs:
                if p is not q:
                    bring(p.drive, q.drive)
    last = pcs[-1]
    have, listed = last.has(), "\n".join(p.aside() for p in pcs)
    assert not {e for e in saved if e not in have and e not in listed}, (seed, len(saved), len(have))
    pcs[0].open()
    assert pcs[0].has() == have


def test_a_pack_holds_the_records_and_the_list(two):
    a, _ = two
    a.s.send()
    with zipfile.ZipFile(next((a.drive / "Records").glob("*.zip"))) as z:
        assert sorted(z.namelist()) == ["apex.db", "papers.json"]


def ask(url, **data):
    try:
        with urllib.request.urlopen(url, urllib.parse.urlencode(data).encode() if data else None, timeout=20) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


@pytest.fixture
def pages(tmp_path, monkeypatch):
    monkeypatch.setenv("APEX_DATA", str(tmp_path / "HERE" / "data"))
    monkeypatch.setenv("APEX_LOCAL", str(tmp_path / "HERE" / "local"))
    drive = tmp_path / "HERE" / "OneDrive"
    drive.mkdir(parents=True)
    monkeypatch.setenv("OneDrive", str(drive))
    got = []
    s = StartPages(got.append, lambda f, papers: "", find_port=9)
    s.got, s.drive = got, drive
    return s


def chosen(s):
    end = time.monotonic() + 5
    while not s.got and time.monotonic() < end:
        time.sleep(.05)
    return s.got.pop()


def test_the_pages_put_new_records_in_onedrive(pages):
    s = pages
    t = ask(s.url())[1]
    assert "Records In OneDrive" in t and "Keep The Records Here" in t
    t = ask(s.url("shared"))[1]
    assert "Start In OneDrive" in t and str(s.drive / "Apex Records") in t and "Open The Records There" not in t
    for bad in ("", "\0", "x", "\\\\pc\\share", "a" * 3000):
        st, t = ask(s.url("shared"), do="start", other=bad)
        assert st == 400 and 'class="note bad"' in t, bad
    assert ask(s.url("shared"), do="start", other=str(s.drive / "Apex Records"))[0] == 200
    conf = chosen(s)
    pc.keep(conf)
    assert pc.load() == conf and conf["use"] == "shared" and shared.found() == [str(s.drive / "Apex Records")]
    t = ask(s.url())[1]
    assert "The records are in OneDrive now" in t
    st, t = ask(s.url("shared"), do="start", other=str(s.drive / "Other"))
    assert st == 400 and "in OneDrive already" in t
    assert ask(s.url("shared"), do="open", folder=str(s.drive / "Apex Records"))[0] == 200 and chosen(s) == conf, "chosen again, it is the same PC"


def test_the_pages_open_records_that_are_there(pages, two):
    a, _ = two
    s = pages
    pc.keep({"use": "join", "main": {"id": 1, "key": "00" * 32, "office": "x", "name": "FRONT", "address": "127.0.0.1", "port": 9}})
    st, t = ask(s.url("shared"), do="start", other=str(s.drive / "New"))
    assert st == 400 and "Do this on the main PC" in t and "Move The Records" not in t
    a.s.send()
    there = s.drive / "Shared with me" / "Office"
    bring(a.drive, there)
    t = ask(s.url("shared"))[1]
    assert str(there) in t and "Open The Records There" in t
    ask(s.url("shared"), do="open", folder=str(there))
    conf = chosen(s)
    assert ask(s.url("take"))[0] == 200 and not s.got, "asked, not done"
    pc.keep(conf)
    t = ask(s.url("take"))[1]
    assert "open on FRONT" in t and "Set Aside" in t
    ask(s.url("take"), yes="1")
    assert chosen(s) == {**conf, "take": True}
    s.problem, s.held = "The records are open on FRONT.", "take"
    t = ask(s.url("wait"))[1]
    assert "Awaiting the records" in t and "Open The Records Here" in t and 'http-equiv="refresh"' in t
    assert "open the records on this PC" in s.cannot("Reason") and "open the records on this PC" not in s.cannot("Reason", saving=True)
    assert "for every PC" in ask(s.url("restore"))[1]
    shutil.rmtree(there)
    assert "is not on this PC" in ask(s.url())[1] and "cannot be read" in ask(s.url("take"))[1] or "no Apex records" in ask(s.url("take"))[1]


def test_the_folder_lets_a_pc_in_and_a_removal_keeps_it_out(w):
    from test_link import HERE, free, sorry
    secret = "ab" * 32
    with db.tx(w.con):
        db.put_quiet(w.con, "office", {**db.get_setting(w.con, "office"), "id": "o1", "secret": secret})
    h = link.Host(w.path, 9, "FRONT", "9", port=0, find_port=free(), address="127.0.0.1", turn=[4, "aa"])
    try:
        w.app.config.update(HOST=h, TURN=lambda: {"pc": "f" * 16, "saved": "", "problem": "", "waiting": 0, "folder": "X"})
        m = link.enter("127.0.0.1", h.port, secret, "0" * 16, "BACK")
        assert link.enter("127.0.0.1", h.port, secret, "0" * 16, "BACK") == m, "added once"
        g = link.Guest(m, 0, sorry, find_port=9, to=HERE)
        assert g.here() and h.in_use() and g.here(leaving=True) and not h.in_use()
        with pytest.raises(link.LinkError, match="did not answer"):
            link.enter("127.0.0.1", h.port, "cd" * 32, "0" * 16, "BACK")
        with pytest.raises(link.LinkError, match="was removed"):
            link.enter("127.0.0.1", h.port, secret, "not a key", "BACK")
        c = w.client("owner")
        assert "BACK" in c.get("/pcs").text
        w.post(c, f"/pcs/{m['id']}/remove")
        with pytest.raises(link.LinkError, match="was removed"):
            link.enter("127.0.0.1", h.port, secret, "0" * 16, "BACK")
        with pytest.raises(link.LinkError):
            g.here()
        assert "Allow again" in c.get("/pcs").text
        w.post(w.client("sales"), f"/pcs/{m['id']}/allow")
        with pytest.raises(link.LinkError, match="was removed"):
            link.enter("127.0.0.1", h.port, secret, "0" * 16, "BACK")
        w.post(c, f"/pcs/{m['id']}/allow")
        assert link.enter("127.0.0.1", h.port, secret, "0" * 16, "BACK")["id"] != m["id"]
        g.close()
        h.turn = None
        with pytest.raises(link.LinkError):                    # a main PC lets nobody in this way
            link.enter("127.0.0.1", h.port, secret, "1" * 16, "THIRD")
    finally:
        h.close()


def test_an_office_without_an_owner_lets_nobody_in(tmp_path):
    from test_link import free
    create_app(tmp_path / "data")
    with contextlib.closing(db.connect(tmp_path / "data" / "apex.db")) as c, db.tx(c):
        db.put_quiet(c, "office", {**db.get_setting(c, "office"), "id": "o1", "secret": "ab" * 32})
    h = link.Host(tmp_path / "data" / "apex.db", 9, "FRONT", "9", port=0, find_port=free(), address="127.0.0.1", turn=[1, "aa"])
    try:
        with pytest.raises(link.LinkError, match="create the Owner in Apex on FRONT"):
            link.enter("127.0.0.1", h.port, "ab" * 32, "0" * 16, "BACK")
    finally:
        h.close()


def test_two_lists_in_the_same_second_are_both_kept(two, monkeypatch):
    a, b = two
    a.s.send()
    bring(a.drive, b.drive)
    b.join()
    for n in ("One", "Two"):
        a.save(n)
        a.crash()
        b.open(force=True)
        b.close()
        bring(b.drive, a.drive)
        a.open()
        bring(a.drive, b.drive)
    assert len(list((a.drive / "Set Aside").glob("*.txt"))) == 2 and "One" in a.aside() and "Two" in a.aside()


def test_a_damaged_document_is_listed_and_does_not_stop_the_list(tmp_path):
    a, b, none = (tmp_path / f"{n}.db" for n in "abc")
    for p in (a, b, none):
        with contextlib.closing(sqlite3.connect(p)) as con:
            con.execute("CREATE TABLE history (at, who, kind, action, detail)")
            if p != none:
                con.execute("CREATE TABLE business_files (path, data)")
                con.execute("INSERT INTO business_files VALUES ('same.json', ?)", (zlib.compress(b'{"doc_no": "Same"}'),))
            if p == a:
                con.execute("INSERT INTO business_files VALUES ('bad.json', x'00ff')")
                con.execute("INSERT INTO business_files VALUES ('new.json', ?)", (zlib.compress(b'{"doc_no": "New"}'),))
            con.commit()
    words = shared.only_in(a, b, none)
    assert len(words) == 2 and "bad.json" in words[0] and "Document New" in words[1]
    assert len(shared.only_in(a, none)) == 3 and shared.only_in(none, a) == []


@pytest.mark.parametrize("wrong", ["large", "not a zip", "no records", "no list"])
def test_a_file_of_records_that_cannot_be_right_is_refused(two, monkeypatch, wrong):
    a, b = two
    a.close()
    bring(a.drive, b.drive)
    b.join()
    turn = next((b.drive / "Turns").glob("*.json"))
    t = json.loads(turn.read_text(encoding="utf-8"))
    pack = b.drive / "Records" / t["files"][0]["name"]
    if wrong == "large":
        monkeypatch.setattr(backup, "ALL", 1000)
    elif wrong == "not a zip":
        pack.write_bytes(b"no zip")
    else:
        with zipfile.ZipFile(pack, "w") as z:
            z.writestr("apex.db" if wrong == "no list" else "papers.json", "[]")
    t["files"][0].update(sha=shared._sha(pack), size=pack.stat().st_size)
    turn.write_text(json.dumps(t), encoding="utf-8")
    with pytest.raises(Elsewhere):
        b.open()
    assert not list((b.data / "coming").iterdir()) and not (b.data / "apex.db").exists()


def test_a_write_protected_paper_is_sent_and_can_be_replaced(two):
    a, _ = two
    a.paper("a photo")
    f = next(p for p in (a.data / "files").rglob("*") if p.is_file())
    f.chmod(0o444)
    a.s.send()
    there = a.drive / f.relative_to(a.data)
    assert there.stat().st_mode & 0o200 and abs(there.stat().st_mtime - f.stat().st_mtime) < .01
    f.chmod(0o644)


def test_nothing_is_sent_or_fetched_after_the_end(two, monkeypatch):
    a, _ = two
    s = a.s
    a.close()
    monkeypatch.setattr(s, "_exchange", lambda papers: pytest.fail("papers were exchanged"))
    assert s.send() is False


def test_the_office_file_is_read_once_at_the_start(two, monkeypatch):
    a, b = two
    a.close()
    bring(a.drive, b.drive)
    b.join()
    card, reads = shared.card, []
    monkeypatch.setattr(shared, "card", lambda folder: reads.append(1) or card(folder))
    b.open()
    assert len(reads) == 1


def test_a_folder_with_its_own_icon_is_empty(tmp_path):
    a = PC(tmp_path, "FRONT")
    a.drive.mkdir()
    for n in ("desktop.ini", ".DS_Store", *(["Icon\r"] if sys.platform != "win32" else [])):
        (a.drive / n).write_text("")
    a.start()
    assert (a.drive / CARD).exists()


def test_a_turn_heard_on_the_network_counts_while_the_folder_cannot_be_read(two, monkeypatch):
    a, _ = two
    monkeypatch.setattr(a.s, "_turns", lambda: (_ for _ in ()).throw(OSError("no network drive")))
    assert a.s.beaten([{"turn": [a.s.mine["epoch"] + 1, "0" * 16]}])
    with pytest.raises(OSError, match="no network drive"):
        a.s.beaten([{"turn": [a.s.mine["epoch"] - 1, "0" * 16]}])


def test_a_paper_that_is_open_elsewhere_does_not_keep_the_records_closed(two, monkeypatch):
    a, b = two
    a.close()
    bring(a.drive, b.drive)
    b.join()
    b.open()
    b.close()
    a.crash()
    bring(b.drive, a.drive)
    sha = a.paper("made here and open in a reader")
    real = shared.Path.replace

    def replace(self, to):
        if self.name == sha:
            raise PermissionError(13, "in use", str(self))
        return real(self, to)
    monkeypatch.setattr(shared.Path, "replace", replace)
    a.open()
    assert a.has() == {"First"} and files.where(a.data, sha).exists()


def test_a_second_folder_after_the_main_pc_starts_afresh(two, tmp_path):
    """OneDrive, then a main PC, then OneDrive again: what a PC remembers of the first folder says nothing about the second."""
    a, b = two
    a.close()
    bring(a.drive, b.drive)
    b.join()
    b.open()
    b.s.saw([9, a.conf["pc"]])
    b.save("Of B")
    b.close()
    bring(b.drive, a.drive)
    a.open()
    a.s.end("FRONT is the main PC now.")
    a.close()
    a.drive, b.drive = (x.drive.with_name("Second") for x in two)
    a.start()
    a.open()
    a.close()
    bring(a.drive, b.drive)
    b.join()
    b.open()
    assert b.has() == {"First", "Of B"} and not b.aside() and not (b.data / "set-aside.txt").exists()


def test_unsent_work_of_the_first_folder_is_set_aside_in_the_second(two):
    a, b = two
    a.close()
    bring(a.drive, b.drive)
    b.join()
    b.open()
    b.save("Never sent")
    b.crash()
    a.open(force=True)
    a.s.end("FRONT is the main PC now.")
    a.close()
    a.drive, b.drive = (x.drive.with_name("Second") for x in two)
    a.start()
    a.open()
    a.close()
    bring(a.drive, b.drive)
    b.join()
    b.open()
    assert b.has() == {"First"} and "Never sent" in b.aside()


def test_work_saved_after_the_last_sending_is_set_aside_too(two):
    """A very slow request can still finish while Apex closes."""
    a, b = two
    a.close()
    a.save("Very late")
    bring(a.drive, b.drive)
    b.join()
    b.open()
    b.close()
    bring(b.drive, a.drive)
    a.open()
    assert a.has() == {"First"} and "Very late" in a.aside() and "First" not in a.aside()


def test_the_sending_goes_on_after_any_fault(two, monkeypatch):
    a, _ = two
    said, over, wake, real = [], threading.Event(), threading.Event(), a.s.send

    def send():
        said.append(a.s.problem)
        if len(said) == 1:
            wake.set()
            raise KeyError("name")
        real()
        over.set()
    monkeypatch.setattr(a.s, "send", send)
    times = iter(range(0, 100000, 40))
    monkeypatch.setattr(shared, "time", type("T", (), {"monotonic": staticmethod(lambda: next(times)), "sleep": staticmethod(time.sleep)}))
    t = threading.Thread(target=a.s.work, args=(over, wake, lambda: True, lambda: []), daemon=True)
    t.start()
    t.join(20)
    assert len(said) == 2 and said[1] and over.is_set() and not a.s.problem


def test_large_records_are_sent_every_quarter_of_an_hour_at_least(two):
    a, _ = two
    a.s.mine = {**a.s.mine, "files": [{"size": 80_000_000}]}
    assert a.s.every() == 900
    a.s.mine["files"][0]["size"] = 1_000_000
    assert a.s.every() == shared.EVERY


def test_the_person_is_told_of_work_set_aside_also_when_another_pc_has_the_records(tmp_path, monkeypatch):
    monkeypatch.setenv("APEX_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("APEX_LOCAL", str(tmp_path / "local"))
    from apexwin import app as program
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "set-aside.txt").write_text("Some work was set aside", encoding="utf-8")
    said, done = [], threading.Event()
    monkeypatch.setattr(program.pc, "say", lambda w: (said.append(w), done.set()))
    monkeypatch.setattr(program, "TICK", .01)
    desk = program.Desk()
    desk.agent, desk.guest = "guest", type("G", (), {"here": lambda self: True})()
    desk._follow({"use": "shared"})
    done.wait(5)
    desk.over.set()
    assert said == ["Some work was set aside"] and not (tmp_path / "data" / "set-aside.txt").exists()


def test_the_backup_in_onedrive_and_the_second_place_do_not_stop_each_other(two, tmp_path, monkeypatch):
    a, _ = two
    second, blocked = tmp_path / "usb", tmp_path / "file"
    second.mkdir()
    blocked.write_text("no folder")
    sha = a.paper("a photo")
    app = create_app(a.data)
    with a.con() as c, db.tx(c):
        db.put_quiet(c, "backup", {**db.get_setting(c, "backup"), "folder": str(second)})
    over = threading.Event()
    over.set()
    app.config["TURN_BACKUPS"] = str(blocked / "Backups")
    backup.daily_backup(app, over)
    assert files.where(second, sha).exists() and backup.listing(second)
    with a.con() as c, db.tx(c):
        assert c.execute("SELECT count(*) FROM errors WHERE page = 'Daily backup'").fetchone()[0] == 1
        db.put_quiet(c, "backup", {**db.get_setting(c, "backup"), "folder": str(blocked / "x")})
    app.config["TURN_BACKUPS"] = str(tmp_path / "OneDrive")
    backup.daily_backup(app, over)
    assert backup.listing(tmp_path / "OneDrive")


# ------------------------------------------------------------------ the outside review of 1.4.2 (docs/REVIEW-1.4.2.md)
def worked(s, monkeypatch, rounds=1, near=()):
    """The sender beside the server, for some rounds."""
    over, n = threading.Event(), [0]

    class Wake:
        def wait(self, _):
            n[0] += 1
            if n[0] >= rounds:
                over.set()

        def is_set(self):
            return False
    monkeypatch.setattr(shared, "EVERY", 0)
    monkeypatch.setattr(shared, "RARELY", 0)
    s.work(over, Wake(), lambda: True, lambda: near)


def test_rv01_after_a_removal_an_unknown_pc_waits_for_approval(w):
    from test_link import free
    secret = "ab" * 32
    with db.tx(w.con):
        db.put_quiet(w.con, "office", {**db.get_setting(w.con, "office"), "id": "o1", "secret": secret})
    h = link.Host(w.path, 9, "FRONT", "9", port=0, find_port=free(), address="127.0.0.1", turn=[4, "aa"])
    enter = lambda pc_, name="BACK": link.enter("127.0.0.1", h.port, secret, pc_, name)  # noqa: E731
    try:
        w.app.config.update(HOST=h, TURN=lambda: {"pc": "f" * 16, "saved": "", "problem": "", "waiting": 0, "folder": "X"})
        bad, good, c = enter("0" * 16, "STOLEN"), enter("1" * 16, "GOOD"), w.client("owner")
        assert "Waiting for approval" not in c.get("/pcs").text
        w.post(c, f"/pcs/{bad['id']}/remove")
        for _ in range(2):
            with pytest.raises(link.LinkError, match="not approved yet"):
                enter("2" * 16, "STOLEN AGAIN")                # the same PC, after its who.json was deleted
        assert enter("1" * 16, "GOOD") == good, "a PC that is known goes on"
        t = c.get("/pcs").text
        assert "Waiting for approval" in t and t.count("Approve<span") == 1 and "STOLEN AGAIN" in t
        key = link.pc_key(secret, "2" * 16)
        assert w.post(w.client("sales"), "/pcs/approve", {"key": key}).status_code == 403
        assert "approved already" in w.post(c, "/pcs/approve", {"key": "x"}, follow_redirects=True).text
        w.post(c, "/pcs/approve", {"key": key})
        assert enter("2" * 16)["key"] == key and "Waiting for approval" not in c.get("/pcs").text
        w.post(c, f"/pcs/{bad['id']}/allow")
        assert enter("0" * 16, "STOLEN")["id"] != bad["id"], "allowed again by a person, so not asked a second time"
        w.post(c, f"/pcs/{good['id']}/remove")
        for n in range(30):
            with pytest.raises(link.LinkError, match="not approved yet" if n < link.ASKING else "Too many PCs are waiting"):
                enter(f"{n + 100:016x}", f"N{n}")
        ask_ = db.get_setting(w.con, "office")["ask"]
        assert len(ask_) == link.ASKING, "a list that a stranger cannot make longer and longer"
        assert "N0" in ask_.values() and "N29" not in ask_.values(), "F-15: those that wait keep their place"
        with pytest.raises(link.LinkError, match="not approved yet"):
            enter(f"{100:016x}", "N0")
        assert w.post(w.client("sales"), "/pcs/clear").status_code == 403
        assert "The list is cleared" in w.post(c, "/pcs/clear", follow_redirects=True).text and not db.get_setting(w.con, "office")["ask"]
        with pytest.raises(link.LinkError, match="not approved yet"):
            enter(f"{129:016x}", "N29")
    finally:
        h.close()


def test_rv04_a_paper_that_was_open_is_sent_with_the_next_round(two, monkeypatch):
    a, _ = two
    sha = a.paper("a paper")
    real, held = shared._put, [True]

    def put(path, a_=None, words=None):
        if held[0] and str(path).endswith(sha):
            raise PermissionError(13, "in use")
        return real(path, a_, words)
    monkeypatch.setattr(shared, "_put", put)
    a.s.send()
    assert not files.where(a.drive, sha).exists()
    worked(a.s, monkeypatch, 2)
    held[0] = False
    worked(a.s, monkeypatch, 2)
    assert files.where(a.drive, sha).exists()
    a.s.unsent_papers = True
    a.s.send()
    assert a.s.unsent_papers is False


def test_rv04_the_worker_tries_again_without_a_new_document(two, monkeypatch):
    a, _ = two
    sha, real, n = a.paper("a paper"), shared._put, [0]

    def put(path, a_=None, words=None):
        if str(path).endswith(sha):
            n[0] += 1
            if n[0] == 1:
                raise PermissionError(13, "in use")
        return real(path, a_, words)
    monkeypatch.setattr(shared, "_put", put)
    worked(a.s, monkeypatch, 3)
    assert files.where(a.drive, sha).exists(), "nothing else was saved meanwhile"


def test_rv05_old_files_that_cannot_be_looked_at_do_not_undo_a_sending(two, monkeypatch):
    a, _ = two
    real = Shared._turns
    monkeypatch.setattr(Shared, "_turns", lambda self, *x, **k: (_ for _ in ()).throw(OSError("OneDrive")) if sys._getframe(1).f_code.co_name == "_tidy" else real(self, *x, **k))
    assert a.close() == ""
    turn = json.loads(next((a.drive / "Turns").glob("*.json")).read_text())
    assert turn["open"] is False and len(turn["files"]) == 1


@pytest.fixture
def damaged(two):
    """B had the turn last, and its file in Turns arrives damaged at A."""
    a, b = two
    a.close()
    bring(a.drive, b.drive)
    b.join()
    b.open()
    b.save("Second")
    b.close()
    bring(b.drive, a.drive)
    f = a.drive / "Turns" / f"{b.conf['pc']}.json"
    f.write_text("{", encoding="utf-8")
    return a, b, f


def test_rv06_a_damaged_turn_is_not_passed_without_a_person(damaged, monkeypatch):
    a, _, f = damaged
    monkeypatch.setattr(shared.time, "sleep", lambda _: None)
    for do in (a.look, a.open):
        with pytest.raises(Elsewhere, match=f"{f.name} in the folder Turns"):       # Elsewhere: the page offers to go on here
            do()
    assert f.exists()
    a.open(force=True)
    assert not f.exists() and f.with_name(f.name + ".damaged").exists(), "nobody is asked a second time"
    assert a.s.mine["epoch"] > 2, "later than the turn that could not be read, by the files it sent"
    assert a.has() == {"First"}
    a.close()
    assert a.look() == "mine"


def test_rv06_the_pc_that_has_the_turn_goes_on(two, monkeypatch):
    a, _ = two
    monkeypatch.setattr(shared.time, "sleep", lambda _: None)
    f = a.drive / "Turns" / f"{'e' * 16}.json"
    f.write_text("", encoding="utf-8")
    assert a.s.beaten() is False and a.s.send() is True
    assert a.close() == "" and f.exists()


def test_rv06_its_own_file_is_known_on_the_pc(two, monkeypatch):
    a, _ = two
    monkeypatch.setattr(shared.time, "sleep", lambda _: None)
    a.close()
    (a.drive / "Turns" / f"{a.conf['pc']}.json").write_text("{", encoding="utf-8")
    assert a.look() == "mine"
    a.open()
    assert a.has() == {"First"}


def test_rv07_a_pack_that_says_it_is_small_is_not_unpacked_further(two, tmp_path, monkeypatch):
    """The size in the list of a zip can be wrong. Python reads no more than it says, and then the sum does not fit."""
    a, _ = two
    a.s.send()
    f = a.s.mine["files"][0]
    p = a.drive / "Records" / f["name"]
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("apex.db", b"\0" * 5_000_000)
        z.writestr("papers.json", "[]")
    raw = p.read_bytes()
    big, small = (5_000_000).to_bytes(4, "little"), (1000).to_bytes(4, "little")
    assert raw.count(big) == 2
    p.write_bytes(raw.replace(big, small))
    copied, real = [], shutil.copyfileobj
    monkeypatch.setattr(shared.shutil, "copyfileobj", lambda x, y, *k: (real(x, y, *k), copied.append(y.tell())))
    assert a.s._unpack({**f, "sha": shared._sha(p)}) is None
    assert not copied and not (a.data / "coming" / "coming.db").exists()


def test_rv08_a_turn_lost_over_the_network_sets_aside_only_what_was_not_sent(two):
    a, b = two
    a.s.send()
    a.save("Sent")
    a.s.send()
    bring(a.drive, b.drive)
    a.save("Not sent")
    b.join()
    b.open(force=True)
    a.s.lost = a.s.beaten([{"turn": [b.s.mine["epoch"], b.s.me]}])
    assert a.s.lost and a.close() == ""
    said = a.aside()
    assert "Not sent" in said and "Created  Sent" not in said and "First" not in said
    b.save("Of B")
    b.close()
    bring(b.drive, a.drive)
    a.open()
    assert a.has() == {"First", "Sent", "Of B"} and a.aside().count("Not sent") == said.count("Not sent"), "listed once"


def test_rv08_what_was_sent_and_not_taken_over_is_set_aside_when_that_is_seen(two):
    """B went on from an older file. A hears of B only on the network, so it cannot know that yet."""
    a, b = two
    a.s.send()
    bring(a.drive, b.drive)
    a.save("Sent too late")
    a.s.send()
    b.join()
    b.open(force=True)
    a.s.lost = a.s.beaten([{"turn": [b.s.mine["epoch"], b.s.me]}])
    a.close()
    assert not a.aside()
    b.close()
    bring(b.drive, a.drive)
    a.open()
    assert a.has() == {"First"} and "Sent too late" in a.aside()


def test_rv08_nothing_of_the_other_records_stays_behind(two):
    a, b = two
    a.s.send()
    bring(a.drive, b.drive)
    a.save("Not sent")
    b.join()
    b.open(force=True)
    b.s.send()
    bring(b.drive, a.drive)
    a.s.lost = a.s.beaten()
    a.close()
    assert "Not sent" in a.aside() and not list((a.data / "coming").iterdir())


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setenv("APEX_DATA", str(tmp_path / "HERE" / "data"))
    monkeypatch.setenv("APEX_LOCAL", str(tmp_path / "HERE" / "local"))
    from apexwin import app as program
    d, did = program.Desk(), []
    monkeypatch.setattr(program.server, "stop", lambda _: True)
    monkeypatch.setattr(program.pc, "with_windows", lambda on: did.append(on))
    monkeypatch.setattr(program.pc, "desktop_icon", lambda _: False)
    d.did, d.program = did, program
    yield d
    d.over.set()


@pytest.mark.parametrize("was", ["main", "shared"])
def test_rv09_a_join_that_fails_leaves_the_pc_as_it_was(desk, monkeypatch, was):
    on = []
    pc.keep({"use": was, "folder": str(pc.data_folder().parent), "pc": "a" * 16} if was == "shared" else {"use": was})
    monkeypatch.setattr(desk, "_watch_on", lambda data: on.append("main"))
    monkeypatch.setattr(desk, "_follow", lambda conf: on.append(conf["use"]))
    monkeypatch.setattr(desk.program.server, "_free", lambda p: (_ for _ in ()).throw(OSError("no port")))
    with pytest.raises(OSError, match="no port"):
        desk.prepare({"use": "join", "main": {"id": 1}})
    assert on == [was] and desk.did == [] and pc.load()["use"] == was


def test_rv10_the_turn_ends_also_when_the_folder_cannot_be_closed(desk, two, monkeypatch):
    a, _ = two
    a.close()
    s, done = Shared(a.conf, a.data, a.name), []
    s.take()
    monkeypatch.setattr(desk, "_own_turn", lambda conf: (type("H", (), {"close": lambda self: done.append(1)})(), s))
    monkeypatch.setattr(s, "end", lambda words: (_ for _ in ()).throw(OSError("full")))
    with pytest.raises(OSError, match="full"):
        desk._end_sharing(a.conf)
    assert done and json.loads((a.drive / "Turns" / f"{s.me}.json").read_text())["open"] is False


def test_rv24_a_folder_that_cannot_be_written_leaves_the_pc_as_it_was(two, tmp_path, monkeypatch):
    a, _ = two
    a.s.send()
    a.save("Not sent")
    a.crash()
    was = {n: (a.data / n).read_bytes() for n in ("sent.db", "turn.json", "who.json")}
    real = shared._put
    monkeypatch.setattr(shared, "_put", lambda p, *x, **k: (_ for _ in ()).throw(OSError(28, "full")) if p.name == CARD else real(p, *x, **k))
    with pytest.raises(OSError, match="full"):
        shared.start(tmp_path / "Other", a.data, "FRONT")
    assert {n: (a.data / n).read_bytes() for n in was} == was


# ------------------------------------------------------------------ the review of 1.4.3 (docs/REVIEW-1.4.3.md)
def answer(s, turn, **more):
    """What a PC of the office says when it is called on the network."""
    return {"office": s.card["id"], "name": "X", "address": "127.0.0.1", "port": 9, "turn": turn, "proof": link.turn_mark(s.card["secret"], s.card["id"], turn), **more}


def test_f03_an_answer_on_the_network_must_prove_itself(two):
    a, _ = two
    turn = [a.s.mine["epoch"] + 5, "0" * 16]
    good = answer(a.s, turn)
    assert a.s.proves(good)
    for bad in ({"proof": ""}, {"proof": None}, {"proof": "é"}, {"proof": "0" * 64}, {"turn": [turn[0] + 1, turn[1]]}, {"turn": [turn[0], "1" * 16]}, {"turn": None}, {"office": "other"}):
        assert not a.s.proves({**good, **bad}), bad
    del good["proof"]
    assert not a.s.proves(good), "an Apex before 1.4.4"


def test_f03_the_pc_that_has_the_turn_answers_with_a_proof(two):
    from test_link import free
    a, _ = two
    port = free()
    h = link.Host(a.data / "apex.db", 9, "FRONT", "9", port=0, find_port=port, address="127.0.0.1", turn=[a.s.mine["epoch"], a.s.me])
    try:
        got = link.look_round(.6, port, ("127.0.0.1",))
        assert len(got) == 1 and a.s.proves(got[0]) and got[0]["turn"] == [a.s.mine["epoch"], a.s.me]
    finally:
        h.close()


def test_f03_a_stranger_does_not_stop_the_pc_that_has_the_turn(two):
    """With the real record keeper's round: the lie is heard for a while, and nothing is written down."""
    a, _ = two
    lie = {**answer(a.s, [10 ** 9, "0" * 16]), "proof": "0" * 64}
    heard = []

    def around():
        heard.append(1)
        return [x for x in [lie] if a.s.proves(x)]
    over = threading.Event()
    t = threading.Thread(target=a.s.work, args=(over, threading.Event(), lambda: True, around), daemon=True)
    t.start()
    time.sleep(.5)
    over.set()
    t.join(20)
    assert not a.s.lost and not (a.data / "seen.json").exists() and a.s.beaten([lie] if a.s.proves(lie) else []) is False


def test_f03_a_window_does_not_follow_a_stranger(desk, two, monkeypatch):
    a, _ = two
    a.close()
    s = Shared(a.conf, a.data, a.name)
    s.look()
    lie = {**answer(s, [10 ** 9, "0" * 16]), "proof": ""}
    tried = []

    def enter(address, port, *_a):
        tried.append(port)
        e = link.LinkError("no")
        e.refused = port == 7
        if port != 8:
            raise e
    monkeypatch.setattr(link, "enter", enter)
    monkeypatch.setattr(link, "look_round", lambda *_a: found)
    found = [{**lie, "port": n} for n in (1, 2, 3, 4, 5)]
    assert desk._near(s, a.conf) is None and len(tried) == 3, "a crowd of answers takes no more time than three"
    old = {**lie, "turn": [4, "a" * 16], "port": 8}
    found = [lie, old]
    assert desk._near(s, a.conf) == old, "an Apex before 1.4.4 proves it when it is asked"
    found = [lie, {**old, "port": 7}]
    assert desk._near(s, a.conf)["port"] == 7, "it knows the secret and does not let this PC in, and the person must hear that"
    new = answer(s, [5, "b" * 16])
    found, tried[:] = [lie, new], []
    assert desk._near(s, a.conf) == new and not tried


def test_f04_the_record_keeper_is_closed_before_its_records_are_copied(pages, monkeypatch):
    s, did = pages, []

    @contextlib.contextmanager
    def rest():
        did.append("closed")
        try:
            yield
        except BaseException:
            did.append("goes on")
            raise
    s.at_rest = rest
    real = shared.start
    monkeypatch.setattr(shared, "start", lambda *x: (did.append("start"), real(*x))[1])
    assert ask(s.url("shared"), do="start", other="x")[0] == 400 and not did, "nothing is closed for a folder that cannot be used"
    (s.drive / "Full").mkdir()
    (s.drive / "Full" / "a.txt").write_text("x")
    assert ask(s.url("shared"), do="start", other=str(s.drive / "Full"))[0] == 400 and not did
    put = shared._put
    monkeypatch.setattr(shared, "_put", lambda p, *x, **k: (_ for _ in ()).throw(OSError(28, "full")) if p.name == CARD else put(p, *x, **k))
    assert ask(s.url("shared"), do="start", other=str(s.drive / "New"))[0] == 400
    assert did == ["closed", "start", "goes on"] and not s.busy and not s.got
    monkeypatch.setattr(shared, "_put", put)
    assert ask(s.url("shared"), do="start", other=str(s.drive / "New"))[0] == 200 and chosen(s)["use"] == "shared", "the same folder can be used now"


@pytest.mark.parametrize("fails", ["card", "local"])
def test_f04_a_start_that_fails_leaves_the_folder_empty(tmp_path, monkeypatch, fails):
    data, folder = tmp_path / "data", tmp_path / "OneDrive" / "Apex Records"
    folder.parent.mkdir()
    create_app(data)
    see = lambda: db.get_setting(c, "office")  # noqa: E731
    with contextlib.closing(db.connect(data / "apex.db")) as c:
        was = see()
        real, private = shared._put, files.private
        no = lambda *_a: (_ for _ in ()).throw(OSError(28, "full"))  # noqa: E731
        if fails == "card":
            monkeypatch.setattr(shared, "_put", lambda p, *x, **k: no() if p.name == CARD else real(p, *x, **k))
        else:
            monkeypatch.setattr(files, "private", lambda p, *x: no() if p.name == "who.json" else private(p, *x))
        with pytest.raises(OSError, match="full"):
            shared.start(folder, data, "FRONT")
        assert not folder.exists() or not list(folder.rglob("*"))
        assert see() == was, "and the records are as they were"
        monkeypatch.setattr(shared, "_put", real)
        monkeypatch.setattr(files, "private", private)
        assert shared.start(folder, data, "FRONT")["use"] == "shared"


@pytest.mark.parametrize("stops", [True, False])
def test_f04_the_record_keeper_goes_on_when_the_step_fails(desk, monkeypatch, stops):
    on, asked = [], []
    pc.keep({"use": "main"})
    monkeypatch.setattr(desk, "_watch_on", lambda data: on.append("main"))
    monkeypatch.setattr(desk.program.server, "stop", lambda _: (asked.append(desk.watching.is_set()), stops)[1])
    with pytest.raises(Problem if not stops else OSError, match="did not close" if not stops else "full"), desk.at_rest():
        raise OSError("full")
    assert on == ["main"] and asked == [True], "it is not started again while it is being closed"
    monkeypatch.setattr(desk.program.server, "stop", lambda _: True)
    with desk.at_rest():
        pass
    assert on == ["main"]


def test_f11_a_damaged_turn_stays_until_this_pc_has_the_turn(damaged, monkeypatch):
    a, _, f = damaged
    monkeypatch.setattr(shared.time, "sleep", lambda _: None)
    s = Shared(a.conf, a.data, a.name, True)
    real = s._say
    monkeypatch.setattr(s, "_say", lambda: (_ for _ in ()).throw(OSError(28, "full")))
    with pytest.raises(Problem, match="cannot be used at the moment"):
        s.take()
    assert f.exists(), "the other PCs must still ask"
    monkeypatch.setattr(s, "_say", real)
    a.open(force=True)
    assert not f.exists() and f.with_name(f"{f.name}.damaged").exists()


def test_f11_papers_of_a_turn_that_lost_are_set_aside(two):
    """A sent a paper, B went on from an older file: the records do not have the paper, although A sent it."""
    a, b = two
    a.s.send()
    bring(a.drive, b.drive)
    f = a.data / "business" / "pdf" / "2026-27" / "Q9.pdf"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"%PDF-9")
    a.save("Sent too late")
    a.s.send()
    b.join()
    b.open(force=True)
    b.close()
    bring(b.drive, a.drive)
    a.s.lost = a.s.beaten()
    assert a.s.lost
    a.close()
    assert [p.read_bytes() for p in (a.drive / "Set Aside").rglob("*Q9.pdf")] == [b"%PDF-9"]


def test_f11_a_restore_that_fails_ends_the_turn(desk, two, monkeypatch):
    from apex import backup as b_
    a, _ = two
    a.close()
    s, did = Shared(a.conf, a.data, a.name), []
    s.take()
    monkeypatch.setattr(desk, "_own_turn", lambda conf: (type("H", (), {"close": lambda self: did.append("free")})(), s))
    monkeypatch.setattr(desk, "_follow", lambda conf: did.append("follow"))
    monkeypatch.setattr(b_, "restore", lambda *x, **k: (_ for _ in ()).throw(ValueError("damaged")))
    assert "could not be restored" in desk._bring_back_shared("x.zip", False, a.conf)
    assert json.loads((a.drive / "Turns" / f"{s.me}.json").read_text())["open"] is False and did == ["follow", "free"]


def test_f11_words_that_cannot_be_read_yet_do_not_stop_the_round(desk, tmp_path, monkeypatch):
    f, said = tmp_path / "set-aside.txt", []
    monkeypatch.setattr(desk.program.pc, "say", said.append)
    real, no = type(f).read_text, [1]
    monkeypatch.setattr(type(f), "read_text", lambda p, *x, **k: (_ for _ in ()).throw(PermissionError("held")) if no and p.name == f.name else real(p, *x, **k))
    f.write_text("Look at Set Aside", encoding="utf-8")
    desk._tell(tmp_path)
    assert f.exists() and not said
    no.clear()
    gone = type(f).unlink
    monkeypatch.setattr(type(f), "unlink", lambda p, *x, **k: (_ for _ in ()).throw(PermissionError("held")))
    for _ in range(3):
        desk._tell(tmp_path)
    monkeypatch.setattr(type(f), "unlink", gone)
    desk._tell(tmp_path)
    time.sleep(.2)
    assert said == ["Look at Set Aside"] and not f.exists(), "said once"
    f.write_text("Look at Set Aside", encoding="utf-8")
    desk._tell(tmp_path)
    time.sleep(.2)
    assert len(said) == 2, "the same words another day are new"


@pytest.mark.parametrize("use", ["join", "shared", "main"])
def test_f11_what_does_not_close_is_still_followed(desk, monkeypatch, use):
    on = []
    was = {"use": "shared", "folder": str(pc.data_folder().parent), "pc": "a" * 16}
    pc.data_folder().mkdir(parents=True)
    pc.keep(was)
    monkeypatch.setattr(desk, "_follow", lambda conf: on.append(conf))
    monkeypatch.setattr(desk.program.server, "stop", lambda _: False)
    monkeypatch.setattr(desk, "_own_turn", lambda conf: (_ for _ in ()).throw(desk.program.Trouble("did not close")))
    to = {"join": {"use": "join", "main": {"id": 1}}, "shared": {**was, "pc": "b" * 16}, "main": {"use": "main"}}[use]
    with pytest.raises(desk.program.Trouble, match="did not close"):
        desk.prepare(to)
    assert on == [was] and pc.load() == was


def test_f23_what_went_wrong_is_what_the_person_sees(desk, two, monkeypatch):
    a, _ = two
    a.close()
    Trouble, n = desk.program.Trouble, []
    monkeypatch.setattr(desk.program.pc, "data_folder", lambda: a.data)
    monkeypatch.setattr(desk.program.server, "running", lambda _: None)
    monkeypatch.setattr(desk, "_near", lambda *_a: None)
    monkeypatch.setattr(desk, "_begin", lambda *_a: (_ for _ in ()).throw(Trouble("The disk is full.")))
    real = Shared.look
    monkeypatch.setattr(Shared, "look", lambda s: real(s) if not n and not n.append(1) else (_ for _ in ()).throw(Problem("The folder cannot be read.")))
    with pytest.raises(Trouble, match="The disk is full"):
        desk._shared(a.conf)


# ------------------------------------------------------------------ the outside review of 1.4.4 (docs/REVIEW-1.4.4.md)
@pytest.mark.parametrize("wrong", [{"pc": "../../x"}, {"pc": "A" * 16}, {"pc": None}, {"files": [{"name": "../../../secret.zip"}]}, {"files": [{"name": "/etc/passwd"}]}, {"files": [{"name": "apex-000001-000001-" + "z" * 16 + ".zip"}]}, {"files": [{}]}])
def test_r02_a_turn_that_names_a_file_elsewhere_is_damaged(two, wrong):
    a, _ = two
    a.close()
    f = next((a.drive / "Turns").glob("*.json"))
    t = json.loads(f.read_text(encoding="utf-8"))
    assert Shared._turn_of(f)["pc"] == t["pc"]
    if "files" in wrong:
        wrong = {"files": [{**t["files"][0], **wrong["files"][0]}] if wrong["files"][0] else [{}]}
    f.write_text(json.dumps({**t, **wrong}), encoding="utf-8")
    with pytest.raises(OSError, match="is damaged"):
        Shared._turn_of(f)


def test_r04_a_paper_that_could_not_be_sent_is_told_at_the_end(two, monkeypatch):
    a, b = two
    sha = a.paper("a paper")
    real = shared._put

    def put(path, a_=None, words=None):
        if str(path).endswith(sha):
            raise PermissionError(13, "in use")
        return real(path, a_, words)
    with monkeypatch.context() as m:
        m.setattr(shared, "_put", put)
        words = a.close()
    assert "could not be put there" in words and "Apex on this PC again" in words
    bring(a.drive, b.drive)
    b.join()
    b.open()
    b.s.send()
    assert b.has() == {"First"} and b.s.status()["waiting"] == 1, "the other PC goes on, and knows that one is missing"
    b.close()
    bring(b.drive, a.drive)
    a.open()
    a.s.send()
    assert a.close() == "" and files.where(a.drive, sha).exists(), "it is sent when this PC is opened again"


def test_r25_only_a_file_inside_the_two_folders_is_a_paper():
    for bad in ("files", "business", "files/", "files/a\0b", ""):
        assert not shared._inside(bad), bad
    assert shared._inside("files/ab")


def test_r27_a_link_in_the_papers_goes_nowhere_else(two, tmp_path):
    a, _ = two
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"mine")
    folder = a.data / "business" / "pdf"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        (folder / "link.pdf").symlink_to(outside)
    except OSError:
        pytest.skip("this PC makes no links")
    records = a.s.db
    kept = backup.make(records, tmp_path / "copies", "manual")
    assert not any(x[0].endswith("link.pdf") for x in a.s._papers()), "it is not sent"
    a.close()
    backup.restore(kept, records)
    assert outside.read_bytes() == b"mine" and (folder / "link.pdf").is_symlink(), "the link moves, and what it names stays"


# ------------------------------------------------------------------ the outside review of 1.4.5 (docs/REVIEW-1.4.5.md)
@pytest.mark.parametrize("wrong", [{"line": [[1, 2]]}, {"line": [["x", 1, "a" * 16]]}, {"line": [1]}, {"name": KeyError}, {"files": "no size"}, {"files": "no sha"}])
def test_s2_a_turn_with_a_part_missing_is_damaged(two, wrong):
    a, _ = two
    a.close()
    f = next((a.drive / "Turns").glob("*.json"))
    t = json.loads(f.read_text(encoding="utf-8"))
    if wrong.get("name") is KeyError:
        del t["name"]
    elif isinstance(wrong.get("files"), str):
        del t["files"][0][wrong["files"].split()[1]]
    else:
        t |= wrong
    f.write_text(json.dumps(t), encoding="utf-8")
    with pytest.raises(OSError, match="damaged"):
        Shared._turn_of(f)


def test_m11_a_restore_that_fails_also_says_what_was_not_sent(desk, two, monkeypatch):
    from apex import backup as b_
    a, _ = two
    a.close()
    s = Shared(a.conf, a.data, a.name)
    s.take()
    monkeypatch.setattr(desk, "_own_turn", lambda conf: (type("H", (), {"close": lambda self: None})(), s))
    monkeypatch.setattr(desk, "_follow", lambda conf: None)
    monkeypatch.setattr(b_, "restore", lambda *x, **k: (_ for _ in ()).throw(ValueError("damaged")))
    monkeypatch.setattr(s, "send", lambda: (_ for _ in ()).throw(OSError("OneDrive is off")))
    said = desk._bring_back_shared("x.zip", False, a.conf)
    assert "could not be restored. damaged" in said and "could not be put in OneDrive" in said


def test_m11_an_older_webview2_keeps_its_other_settings(monkeypatch):
    from apexwin.window import Window
    w = Window("Apex", "", lambda _: None, lambda _: None, "")

    class Older:
        def __setattr__(self, k, v):
            if k == "IsNonClientRegionSupportEnabled":
                raise AttributeError(k)
            super().__setattr__(k, v)

    class Edge:
        def on_webview_ready(self, sender, args):
            sender.CoreWebView2.Settings.AreBrowserAcceleratorKeysEnabled = False

        on_script_notify = on_navigation_completed = lambda *_a: None
    w._patch(Edge)
    sender = type("S", (), {"CoreWebView2": type("C", (), {"Settings": Older()})()})()
    Edge().on_webview_ready(sender, type("A", (), {"IsSuccess": True})())
    assert w.browser is sender and not w.region and sender.CoreWebView2.Settings.AreBrowserAcceleratorKeysEnabled


def test_s4_the_window_is_named_when_the_records_come_later(desk, monkeypatch):
    names, done = [], threading.Event()
    desk.window = type("W", (), {"agent": lambda self, words: (names.append(words), done.set())})()
    desk.pages.own_bar = True
    monkeypatch.setattr(desk.program, "TICK", .01)
    monkeypatch.setattr(desk.program.random, "random", lambda: 0)
    monkeypatch.setattr(desk.program.server, "running", lambda _: {"port": 1})
    monkeypatch.setattr(desk.program.server, "leave", lambda _: None)

    def opened(conf, take=False, wait=180):
        desk.agent = "main"
        return "http://127.0.0.1:1/"
    monkeypatch.setattr(desk, "_shared", opened)
    desk._follow({"use": "shared"})
    done.wait(5)
    desk.over.set()
    assert names and names[0].startswith(" ApexWindow/main ")


def test_s5_windows_asks_nothing_for_a_folder_that_cannot_be_used(desk, monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(desk.program.pc, "office_open", lambda: False)
    monkeypatch.setattr(desk.program.pc, "open_office", lambda: asked.append(1))
    c = desk.pages.app.test_client()
    r = c.post(f"/{desk.pages.key}/shared", data={"do": "open", "other": str(tmp_path)})
    assert r.status_code == 400 and not asked


def test_a_forced_opening_from_an_older_file_does_not_know_the_later_one(two, monkeypatch):
    """Found with seed 9148 of test_no_entry_is_ever_lost, while 1.4.7 was made. ONE sent X, opened again and closed. TWO has the turn of ONE, but not that file, and goes on from the one before it."""
    a, b = two
    a.save("W")
    a.s.send()
    a.save("X")
    assert a.close() == ""
    a.open()
    late = a.s.mine["files"][0]["name"]
    a.crash()
    bring(a.drive, b.drive, skip=lambda rel: late in str(rel))
    b.join()
    monkeypatch.setattr(shared.time, "monotonic", iter(range(0, 10 ** 6, 30)).__next__)
    b.open(force=True)
    assert "X" not in b.has()
    assert b.close() == ""
    bring(b.drive, a.drive)
    a.open()
    assert "X" not in a.has() and "X" in a.aside()
