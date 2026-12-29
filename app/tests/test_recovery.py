"""Backups, restore and upgrades, practised for real (Release Gate 6 and 7: F2, G1)."""
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest
from conftest import ROOT, World, section
from test_access import fill_world

from apex import backup, db, sales


def everything(path):
    c = sqlite3.connect(path)
    try:
        return [x for x in c.iterdump() if "business_files" not in x]      # the documents travel inside the backup and come out as files
    finally:
        c.close()


def test_restore_drill(tmp_path):
    w = World(tmp_path / "a")
    fill_world(w)
    copy = backup.make(w.path, tmp_path / "a" / "backups")
    good = everything(copy)
    w.customer("Added after the backup")
    w.con.close()
    Path(w.path).write_bytes(b"ruined" * 5000)
    t = time.time()
    kept = backup.restore(copy, w.path)
    assert time.time() - t < 60 and everything(w.path) == good and kept.exists(), "even the damaged file is kept"
    again = World.__new__(World)
    from apex.web import create_app
    again.app = create_app(tmp_path / "a")
    again.app.config["OLD_WAYS"] = True
    assert "Deccan Office Parks" in World.client(again, "sales").get("/customers").text


def test_restore_from_the_command_line(tmp_path):
    w = World(tmp_path)
    w.customer("First")
    copy = backup.make(w.path, tmp_path / "backups")
    w.customer("Second")
    w.con.close()
    r = subprocess.run([sys.executable, str(ROOT / "run.py"), "--restore", str(copy), "--port", "8977"], env={"APEX_DATA": str(tmp_path), "PATH": "/usr/bin"}, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "Restored" in r.stdout, r.stderr
    c = db.connect(w.path)
    assert [x[0] for x in c.execute("SELECT name FROM customers")] == ["First"]
    c.close()
    assert len([p for p in backup.listing(tmp_path / "backups") if "before_restore" in p.name]) == 1


def test_a_bad_file_is_refused_and_nothing_is_lost(w, tmp_path):
    w.customer("Safe")
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not a database")
    empty = tmp_path / "other.db"
    sqlite3.connect(empty).execute("CREATE TABLE x (a)").connection.close()
    for f in (bad, empty, tmp_path / "missing.db"):
        with pytest.raises(OSError):
            backup.restore(f, w.path)
    assert w.con.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 1


def test_daily_copies_and_the_second_place(w, tmp_path):
    a, b = tmp_path / "one", tmp_path / "two"
    first = backup.daily(w.path, a, str(b), keep=7)
    assert backup.daily(w.path, a, str(b), keep=7) == first and len(backup.listing(a)) == len(backup.listing(b)) == 1
    for i in range(12):
        (a / f"apex-202601{i + 10}-080000-000000-daily.db").write_bytes(first.read_bytes())
    backup.make(w.path, a, "before_upgrade")
    backup.prune(a, 7)
    left = [p.name for p in backup.listing(a)]
    assert len([x for x in left if "daily" in x]) == 7 and any("before_upgrade" in x for x in left)


def test_upgrade_takes_a_backup_and_a_failed_one_changes_nothing(w, tmp_path):
    w.customer("Before the upgrade")
    made = []
    before = lambda p: made.append(backup.make(p, tmp_path / "b", "before_upgrade"))  # noqa: E731
    was = everything(w.path)
    bad = {**db.MIGRATIONS, db.SCHEMA_VERSION + 1: "ALTER TABLE customers ADD COLUMN pan TEXT NOT NULL DEFAULT '';\nCREATE TABLE customers (x);\n"}
    with pytest.raises(sqlite3.Error):
        db.upgrade(w.path, before, bad)
    assert everything(w.path) == was and len(made) == 1
    good = {**db.MIGRATIONS, db.SCHEMA_VERSION + 1: "ALTER TABLE customers ADD COLUMN pan TEXT NOT NULL DEFAULT '';\n"}
    assert db.upgrade(w.path, before, good) == db.SCHEMA_VERSION + 1 and len(made) == 2
    assert w.con.execute("SELECT name, pan FROM customers").fetchone()[1] == ""
    with pytest.raises(db.Problem, match="newer version of Apex"):
        db.upgrade(w.path)
    backup.restore(made[-1], w.path)
    assert db.upgrade(w.path) == db.SCHEMA_VERSION, "an upgrade can be undone"


def test_power_cut_while_saving(w):
    """The process is killed in the middle of a save. The quotation is as it was, and the data is sound."""
    qid = w.quote()
    before = [tuple(r) for r in w.con.execute("SELECT * FROM quote_lines WHERE quote_id = ?", (qid,))]
    code = f"""
import os, sys
sys.path.insert(0, {str(ROOT)!r})
from apex import db
con = db.connect({str(w.path)!r})
con.execute("BEGIN IMMEDIATE")
con.execute("DELETE FROM quote_lines WHERE quote_id = {qid}")
con.execute("UPDATE quotes SET taxable = 1 WHERE id = {qid}")
os._exit(9)
"""
    assert subprocess.run([sys.executable, "-c", code], timeout=60).returncode == 9
    c = db.connect(w.path)
    assert [tuple(r) for r in c.execute("SELECT * FROM quote_lines WHERE quote_id = ?", (qid,))] == before
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    c.close()
    assert sales.save_quote(w.con, w.u("sales"), qid, {"rev": w.q(qid)["rev"], "title": "t", "dated": "2026-12-24", "valid_until": "2027-12-24", "lines": [section()]})


def test_a_failed_daily_backup_is_reported(w, tmp_path):
    import threading

    from apex.backup import daily_backup
    with db.tx(w.con):
        db.put_setting(w.con, w.u("owner"), "backup", {"folder": "/proc/nowhere", "keep": 30})
    stop = threading.Event()
    stop.set()
    daily_backup(w.app, stop)
    assert w.con.execute("SELECT page FROM errors").fetchone()[0] == "Daily backup"
    assert "to do" in w.client("owner").get("/").text, "it shows on the Owner's Home"


def test_records_from_the_last_release_come_across(tmp_path):
    """A real 0.1.0 file, made by 0.1.0, opened by this release, and used."""
    from werkzeug.datastructures import MultiDict

    from apex import books, plan
    old = sqlite3.connect(tmp_path / "apex.db")
    old.executescript((Path(__file__).parent / "data" / "apex-0.1.0.sql").read_text(encoding="utf-8"))
    count = lambda c: {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("users", "customers", "enquiries", "quotes", "quote_lines", "projects", "items", "history")}  # noqa: E731
    was = count(old)
    old.close()
    from apex.web import create_app
    w = World.__new__(World)
    w.app = create_app(tmp_path)
    w.path = w.app.config["DB"]
    w.con = db.connect(w.path)
    assert db.version_of(w.con) == db.SCHEMA_VERSION and count(w.con) == was
    assert [p for p in backup.listing(tmp_path / "backups") if "before_upgrade" in p.name], "a copy is kept first"
    p = w.con.execute("SELECT * FROM projects").fetchone()
    rows = plan.order_lines(w.con, p["id"])
    assert len(rows) == 3 and not w.con.execute("PRAGMA foreign_key_check").fetchall()
    c = w.client("pm")
    for u in ("/app/", f"/projects/{p['id']}", f"/projects/{p['id']}/plan", f"/projects/{p['id']}/order", f"/projects/{p['id']}/money", "/quotes?status=All&old=1"):
        assert c.get(u).status_code == 200, u
    plan.measure(w.con, w.u("site"), p["id"], MultiDict([("day", db.today()), ("order_line_id", str(rows[0]["id"])), ("qty", "1"), ("place", "")]))
    assert w.client("owner").post(f"/projects/{p['id']}/plan/start", data={}).status_code in (302, 400, 403)
    assert books.broken_seal(w.con) is None and not w.con.execute("SELECT detail FROM errors").fetchall()
    w.con.close()


@pytest.mark.parametrize("old", ["0.2.0", "0.3.0"])
def test_upgrade_from_the_versions_people_have(tmp_path, old):
    """Older records stay as they were. Open projects get a sales order, people and companies are in the new lists, numbers go on, and a copy is kept from before."""
    path = tmp_path / "apex.db"
    c = sqlite3.connect(path)
    c.executescript((ROOT / "tests" / "data" / f"apex-{old}.sql").read_text(encoding="utf-8"))
    tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT IN ('meta', 'settings')")]
    cols = {t: ", ".join(r[1] for r in c.execute(f"PRAGMA table_info({t})")) for t in tables}
    read = lambda c: {t: [r for r in c.execute(f"SELECT {cols[t]} FROM {t} ORDER BY rowid") if t != "history" or "sales order" not in r[-1]] for t in tables}  # noqa: E731
    was = read(c)
    c.close()
    from apex.web import create_app
    app = create_app(tmp_path)
    c = sqlite3.connect(path)
    now_ = read(c)
    moved = {t for t in tables if now_[t] != was[t]}
    assert moved <= {"accounts", "customers", "vendors", "projects", "order_lines"}, moved      # the lists the documents now look after
    for t in ("projects", "order_lines"):
        keep = [i for i, n in enumerate(cols[t].split(", ")) if n not in ("pos", "no", "rate", "disc_pct", "make", "budget", "extra_budget", "rev")]
        assert [[r[i] for i in keep] for r in now_[t]] == [[r[i] for i in keep] for r in was[t]], t
    assert c.execute("SELECT COUNT(*) FROM projects WHERE ext = '' AND status = 'Live'").fetchone()[0] == 0
    assert not c.execute("SELECT * FROM mirror WHERE problem <> ''").fetchall()
    assert c.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()[0] == str(db.SCHEMA_VERSION)
    assert not c.execute("SELECT 1 FROM settings WHERE key = 'look'").fetchone() and not c.execute("SELECT 1 FROM pcs").fetchall()
    c.close()
    assert len([p for p in backup.listing(tmp_path / "backups") if "before_upgrade" in p.name]) == 1
    from apex import practice
    k = app.test_client()
    assert k.post("/sign-in", data={"username": "owner", "password": practice.WORDS}).status_code == 302
    for u in ("/app/", "/projects/1", "/projects/1/order", "/accounts/trial", "/settings", "/pcs"):
        assert k.get(u).status_code == 200, u
