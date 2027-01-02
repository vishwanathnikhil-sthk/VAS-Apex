"""Records in OneDrive with everyone working at once (2.0.0): apex/sync.py, apex/lockbox.py and apexwin/shared.py.
Each PC has a folder of its own, and carry() is OneDrive between them: late, in any order, and sometimes with half a file."""
import contextlib
import json
import os
import random
import shutil
import sqlite3
import types
from datetime import date

import pytest
from conftest import World

from apex import books, db, lockbox, sync
from apex.db import Problem
from apex.web import create_app
from apexwin import shared

TODAY = date.today().isoformat()
CUST = [{"name": f"Customer {k}", "gstin": "", "state_code": "36", "address": f"{k} Road, Hyderabad - 500001"} for k in range(4)]


@pytest.fixture(autouse=True)
def awake(monkeypatch):
    monkeypatch.setattr(shared, "running", lambda f: True)


class Office:
    def __init__(self, top, seed=0):
        self.top, self.r, self.pcs, self.n = top, random.Random(seed), [], 0
        World(top / "pc0").con.close()
        self.up(0, shared.start(self.drive(0), top / "pc0", "PC0"))
        self.key = shared.own(top / "pc0")["key"]

    def drive(self, i):
        d = self.top / f"od{i}"
        d.mkdir(exist_ok=True)
        return d

    def up(self, i, conf):
        s = shared.Shared(conf, self.top / f"pc{i}", f"PC{i}")
        s.take()
        app = create_app(self.top / f"pc{i}")
        s.settle(app)
        p = types.SimpleNamespace(i=i, s=s, app=app, path=app.config["DB"], trade=app.config["TRADE"], me=conf["pc"], folder=s.folder, conf=conf)
        self.pcs = [x for x in self.pcs if x.i != i] + [p]
        return p

    def add(self):
        i = len(self.pcs)
        self.pcs[0].s.round(files=True)
        self.carry(True)                                          # PCs join one after the other, as README.txt says
        shutil.copytree(self.drive(0), self.drive(i), dirs_exist_ok=True)
        return self.up(i, shared.join(self.drive(i), self.top / f"pc{i}", self.key))

    def carry(self, full=False):
        for a in self.pcs:
            for f in sorted(a.folder.rglob("*")):
                rel = f.relative_to(a.folder)
                if not f.is_file() or f.suffix == ".tmp" or rel.parts[0] == "Changes" and rel.parts[1] != a.me or rel.parts[0] in ("PCs", "Marks") and f.stem != a.me:
                    continue
                for b in [self.drive(x.i) for x in self.pcs if x is not a]:
                    t = b / rel
                    if not full and self.r.random() < .5 or t.exists() and t.stat().st_mtime >= f.stat().st_mtime:
                        continue
                    t.parent.mkdir(parents=True, exist_ok=True)
                    data = f.read_bytes()
                    if not full and self.r.random() < .1:
                        t.write_bytes(data[:len(data) // 2])
                        os.utime(t, (1, 1))
                    else:
                        t.write_bytes(data)
                        shutil.copystat(f, t)

    def meet(self, times=5):
        for _ in range(times):
            for p in self.pcs:
                p.s.round(files=True)
            self.carry(True)

    def user(self, p, name="owner"):
        with contextlib.closing(db.connect(p.path)) as c:
            return c.execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()

    def do(self, p, step, *a, who="owner"):
        return p.trade.act(self.user(p, who), step, *a)

    def docs(self, p, f):
        return sorted(p.trade.store().load_docs(f, None)[0], key=lambda d: d["id"])

    def sql(self, p, q, *a):
        with contextlib.closing(db.connect(p.path)) as c:
            return [tuple(r) for r in c.execute(q, a)]

    # ---------------- work
    def order(self, p):
        self.n += 1
        o = self.do(p, "new_order", "VA")
        o.update(customer=self.r.choice(CUST), subject=f"Job {self.n}", sline="it", cust_po_no=f"PO{self.n}", cust_po_date=TODAY, delivery_date=TODAY,
                 items=[{"type": "item", "desc": "Cable", "qty": str(self.r.randint(5, 50)), "rate": str(self.r.randint(100, 5000)), "unit": "nos.", "gst_pct": "18", "hsn": "8544", "sline": "it"}])
        return self.do(p, "save_order", o)

    def edit_order(self, p):
        o = p.trade.store().get_doc("orders", self.r.choice(self.docs(p, "orders"))["id"])
        o["subject"], o["items"][0]["qty"] = f"Edited on PC{p.i} {self.r.random():.3f}", str(self.r.randint(5, 60))
        self.do(p, "save_order", o)

    def bill(self, p, o=None):
        o = o or self.r.choice(self.docs(p, "orders"))
        line = next(x for x in o["items"] if x.get("type") != "section")
        b = self.do(p, "bill_from_order", "invoice", o["id"], [{"line_id": line["line_id"], "qty": str(self.r.randint(1, 3))}])
        b = self.do(p, "save_bill", "invoice", {**b, "date": TODAY})
        return self.do(p, "issue_bill", "invoice", b["id"], {"date": TODAY})

    def receipt(self, p, b=None):
        b = b or self.r.choice([x for x in self.docs(p, "invoices") if x.get("status") == "Issued"])
        r = self.do(p, "new_bill", "receipt", "VA")
        amt = str(b["totals"]["grand_total"])
        r.update(customer=b["customer"], amount=amt, date=TODAY, ref=f"U{self.r.random()}", so_id=b.get("so_id") or "", allocations=[{"doc_id": b["id"], "amount": amt, "tds": "0"}], advance={"type": ""})
        return self.do(p, "save_bill", "receipt", r)

    def vendor_bill(self, p):
        v = self.do(p, "new_vendor_bill", None)
        v.update(vendor={"name": f"Vendor {self.r.randint(1, 3)}", "state_code": "36", "address": "x"}, inv_no=f"B{p.i}-{self.r.random()}", inv_date=TODAY, date=TODAY, taxable="1000", gst="180", sline="it", cost_account="4001")
        v = self.do(p, "save_vendor_bill", v)
        self.do(p, "approve_doc", "vendor_bill", v["id"], "ok", who="owner2")
        self.do(p, "set_vbill_status", v["id"], "Booked", "")

    def customer(self, p):
        ms = self.docs(p, "masters/customers")
        m = p.trade.store().get_doc("masters/customers", self.r.choice(ms)["id"]) if ms and self.r.random() < .7 else dict(self.r.choice(CUST))
        m[self.r.choice(["phone", "contact", "email"])] = str(self.r.randint(1000, 9999))
        self.do(p, "save_master", "customer", m)

    def task(self, p):
        with contextlib.closing(db.connect(p.path)) as c, db.tx(c):
            r = c.execute("SELECT id FROM work ORDER BY id").fetchall()
            if r and self.r.random() < .5:
                c.execute(f"UPDATE work SET {self.r.choice(['note', 'title', 'outcome'])} = ? WHERE id = ?", (str(self.r.random()), self.r.choice(r)[0]))      # noqa: S608
            else:
                c.execute("INSERT INTO work (title, owner_id, by_id, due, first_due, status, created_at) VALUES ('T', 1, 1, ?, ?, 'Assigned', ?)", (TODAY, TODAY, db.now()))

    def journal(self, p):
        v = str(self.r.randint(1, 9999))
        with contextlib.closing(db.connect(p.path)) as c:
            books.journal(c, self.user(p), {"dated": TODAY, "note": "Transfer"}, [{"account": "2401", "dr": v, "cr": ""}, {"account": "2402", "dr": "", "cr": v}])

    # ---------------- what must be true at the end
    def all_of(self, p):
        out = {}
        with contextlib.closing(db.connect(p.path)) as c:
            for t, cols in p.s.engine.cols.items():
                if t == "set_aside":                          # which versions met on a PC depends on the order in which they came
                    continue
                names = [x for x in cols if x not in sync.QUIET.get(t, ())]
                rows = c.execute(f'SELECT {", ".join(names)} FROM "{t}"' + (" WHERE key NOT IN ('office', 'backup')" if t == "settings" else "")).fetchall()      # noqa: S608
                out[t] = sorted(str([json.dumps(json.loads(v), sort_keys=True) if t == "docs" and k == "data" else v for k, v in zip(names, r, strict=True)]) for r in rows)
            assert books.broken_seal(c) is None
            assert c.execute("SELECT COUNT(*) FROM (SELECT entry_id FROM entry_lines GROUP BY entry_id HAVING SUM(amount) <> 0)").fetchone()[0] == 0
            assert not [tuple(r) for r in c.execute("PRAGMA foreign_key_check")]
        return out

    def same(self):
        assert all(p.s.engine.seen() == self.pcs[0].s.engine.seen() and not p.s.lag for p in self.pcs)
        first = self.all_of(self.pcs[0])
        for p in self.pcs[1:]:
            other = self.all_of(p)
            for t in first:
                assert other[t] == first[t], (t, p.i, sorted(set(first[t]) ^ set(other[t]))[:2])

    BALANCE = "SELECT account, doc_kind, SUM(amount) FROM entry_lines GROUP BY 1, 2 HAVING SUM(amount) <> 0 ORDER BY 1, 2"

    def ledger_as_documents(self, p):
        """The entries that the documents make when they are posted to empty books give the same balances."""
        q = self.top / "fresh"
        q.mkdir()
        with contextlib.closing(sqlite3.connect(p.path)) as a, contextlib.closing(sqlite3.connect(q / "apex.db")) as b:
            a.backup(b)
            b.setconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_TRIGGER, False)
            b.execute("DELETE FROM entry_lines WHERE entry_id IN (SELECT id FROM entries WHERE kind <> 'journal')")
            b.execute("DELETE FROM entries WHERE kind <> 'journal'")
            for t in ("mirror", "invoice_lines", "invoices", "money_for", "moneys", "vbill_lines", "vbills", "order_lines", "projects", "quotes", "tasks", "advance_use", "advance_tax"):
                b.execute(f"DELETE FROM {t}")      # noqa: S608
            b.commit()
        app = create_app(q)
        with contextlib.closing(db.connect(app.config["DB"])) as c:
            assert [tuple(r) for r in c.execute(self.BALANCE)] == self.sql(p, self.BALANCE)


@pytest.fixture
def office(tmp_path):
    o = Office(tmp_path)
    o.add()
    yield o
    for p in o.pcs:
        p.s.engine.close()


@pytest.mark.parametrize("seed", range(4))
def test_four_pcs_end_with_the_same_records(tmp_path, seed):
    o = Office(tmp_path, seed)
    for _ in range(3):
        o.add()
    refused = done = 0
    for _ in range(130):
        p = o.r.choice(o.pcs)
        step = o.r.choice([o.order, o.edit_order, o.edit_order, o.bill, o.bill, o.receipt, o.receipt, o.vendor_bill, o.customer, o.task, o.task, o.journal])
        try:
            step(p)
            done += 1
        except IndexError:                                        # nothing there to bill or change yet
            refused += 1
        except Exception as e:  # noqa: BLE001 - what Apex refuses with words
            assert type(e).__name__ in ("StorageError", "ConflictError"), e
            refused += 1
        if o.r.random() < .4:
            o.r.choice(o.pcs).s.round(files=o.r.random() < .1)
        if o.r.random() < .3:
            o.carry()
    assert done > 60
    o.meet()
    o.same()
    o.ledger_as_documents(o.pcs[0])
    for p in o.pcs:
        p.s.engine.close()


def test_a_new_record_has_an_id_no_other_pc_can_give(office):
    a, b = office.pcs
    for p in (a, b):
        office.task(p)
    ids = [office.sql(p, "SELECT MAX(id) FROM work")[0][0] for p in (a, b)]
    assert ids[0] != ids[1] and [sync.maker(x) for x in ids] == [p.s.engine.no for p in (a, b)] and max(ids) < 10 ** 15
    assert sync.maker(7) is None


def test_two_pcs_that_took_the_same_number_part_by_themselves(office):
    """They joined at the same time, before OneDrive had told one of the other."""
    a, b = office.pcs
    b.s.engine.renumber(a.s.engine.no)
    shared._remember(b.s.data, {**shared.own(b.s.data), "no": a.s.engine.no})
    b.s._say_here()
    office.meet(2)
    nos = [p.s.engine.no for p in (a, b)]
    assert nos[0] != nos[1] and nos == [shared.own(p.s.data)["no"] for p in (a, b)]
    for p in (a, b):
        office.journal(p)
    office.meet()
    office.same()


def test_one_vendor_bill_entered_on_two_pcs_is_listed(office):
    """Both are kept and a person cancels one, so that the vendor is not paid twice."""
    a, b = office.pcs
    for p in (a, b):
        v = office.do(p, "new_vendor_bill", None)
        v.update(vendor={"name": "Vendor 1", "state_code": "36", "address": "x"}, inv_no="B7", inv_date=TODAY, date=TODAY, taxable="1000", gst="180", sline="it", cost_account="4001")
        v = office.do(p, "save_vendor_bill", v)
        office.do(p, "approve_doc", "vendor_bill", v["id"], "ok", who="owner2")
        office.do(p, "set_vbill_status", v["id"], "Booked", "")
    office.meet()
    office.same()
    with contextlib.closing(db.connect(a.path)) as c:
        assert any("B7" in words for _what, words, _t, _id in sync.issues(c)), sync.issues(c)


def test_two_people_change_different_fields_of_a_customer(office):
    a, b = office.pcs
    office.do(a, "save_master", "customer", dict(CUST[0]))
    office.meet(2)
    for p, k, v in ((a, "phone", "9000000001"), (b, "email", "a@b.in")):
        m = p.trade.store().get_doc("masters/customers", office.docs(p, "masters/customers")[0]["id"])
        office.do(p, "save_master", "customer", {**m, k: v})
    office.meet()
    for p in (a, b):
        m = office.docs(p, "masters/customers")[0]
        assert (m["phone"], m["email"]) == ("9000000001", "a@b.in")
    office.same()


def test_one_order_changed_on_two_pcs(office):
    """The later one counts, the other is kept for a person, and the accounts say what the document that counts says."""
    a, b = office.pcs
    o = office.order(a)
    office.bill(a, o)
    office.meet(2)
    for p in (a, b):
        x = p.trade.store().get_doc("orders", o["id"])
        x["subject"] = f"Changed on PC{p.i}"
        office.do(p, "save_order", x)
        p.s.round()
    office.meet()
    office.same()
    assert office.docs(a, "orders")[0]["subject"] == "Changed on PC1"
    assert "Changed on PC0" in office.sql(a, "SELECT data FROM set_aside")[0][0]
    c = a.app.test_client()
    c.post("/sign-in", data={"username": "owner", "password": "blue river seven"})
    page = c.get("/both").get_data(as_text=True)
    assert "set aside" in page and "Changed on PC0" in page


def test_one_bill_paid_on_two_pcs_is_listed(office, monkeypatch):
    a, b = office.pcs
    inv = office.bill(a, office.order(a))
    office.meet(2)
    for p in (a, b):
        office.receipt(p, inv)
    office.meet()
    office.same()
    found = [x[0] for x in sync.issues(db.connect(a.path))]
    assert "Settled twice" in found and "Number given twice" in found


def test_a_bill_waits_for_the_one_another_pc_is_issuing(office):
    a, b = office.pcs
    o = office.order(a)
    office.meet(2)
    a.app.config["SHARED"] = a.s
    a.s.reserve(["number:invoice"])
    mark = a.folder / "Marks" / f"{a.me}.apx"
    (b.folder / "Marks").mkdir(exist_ok=True)
    shutil.copy2(mark, b.folder / "Marks" / mark.name)            # the mark is there before the bill
    b.app.config["SHARED"] = b.s
    with pytest.raises(Exception, match="a moment ago"):
        office.bill(b, o)
    b.s.reserve(["settle:another bill"])
    office.bill(a, o)
    office.meet(2)
    office.bill(b, office.docs(b, "orders")[0])
    office.meet()
    assert sorted(d["doc_no"] for d in office.docs(a, "invoices")) == sorted({d["doc_no"] for d in office.docs(a, "invoices")})


def test_without_onedrive_drafts_are_saved_and_nothing_is_issued(office, monkeypatch):
    a = office.pcs[0]
    o = office.order(a)
    monkeypatch.setattr(shared, "running", lambda f: False)
    a.app.config["SHARED"] = a.s
    with pytest.raises(Exception, match="OneDrive is not running"):
        office.bill(a, o)
    assert office.docs(a, "invoices")[0]["status"] == "Draft"


def test_what_is_in_onedrive_cannot_be_read_without_the_key(office):
    a = office.pcs[0]
    office.do(a, "save_master", "customer", {**CUST[0], "name": "Secret Hospitals"})
    a.s.round(files=True)
    a.s.snapshot()
    for f in a.folder.rglob("*"):
        if f.is_file():
            data = f.read_bytes()
            assert b"Secret" not in data and b"Customer" not in data and b"SQLite" not in data, f
            assert f.suffix == ".apx" or f.name in (shared.CARD, shared.GUIDE), f
    assert office.key not in (a.folder / shared.CARD).read_text()
    box = lockbox.Box(office.key)
    blob = box.lock(b"words" * 1000)
    assert box.open(blob) == b"words" * 1000
    for bad in (blob[:-1], blob[:60], b"", blob[:30] + bytes([blob[30] ^ 1]) + blob[31:]):
        with pytest.raises(lockbox.Locked):
            box.open(bad)
    with pytest.raises(lockbox.Locked):
        lockbox.Box(lockbox.new_key()).open(blob)


def test_joining_asks_for_the_right_key(office, tmp_path):
    for key in ("", "ABCDE", lockbox.new_key()):
        with pytest.raises(Problem, match="key"):
            shared.join(office.drive(0), tmp_path / "pc9", key)
    conf = shared.join(office.drive(0), tmp_path / "pc9", office.key.lower().replace("-", " "))
    assert conf["use"] == "shared"
    assert shared.join(office.drive(0), tmp_path / "pc9", "")["pc"] == conf["pc"], "a PC that was here needs no key again"


def test_a_pc_with_records_of_its_own_keeps_them_as_a_backup(office, tmp_path):
    w = World(tmp_path / "pc2")
    w.customer("Only Here")
    w.con.close()
    p = office.add()
    assert p.i == 2 and not office.sql(p, "SELECT 1 FROM customers WHERE name = 'Only Here'")
    kept = next((tmp_path / "pc2" / "backups").glob("*before_join.db"))
    with contextlib.closing(sqlite3.connect(kept)) as c:
        assert c.execute("SELECT 1 FROM customers WHERE name = 'Only Here'").fetchone()
    office.meet()
    office.same()


def test_a_removed_pc_is_not_heard_any_more(office):
    a, b = office.pcs
    office.meet(2)
    a.s.remove(b.me)
    office.task(b)
    office.sql(b, "SELECT 1")
    n = office.sql(a, "SELECT COUNT(*) FROM work")
    b.s.round()                                                   # it has not heard of its removal yet
    office.carry(True)
    a.s.round()
    assert office.sql(a, "SELECT COUNT(*) FROM work") == n
    with pytest.raises(Problem, match="removed"):
        b.s.round()
    with pytest.raises(Problem, match="removed"):
        shared.Shared(b.conf, office.top / "pc1", "PC1").take()
    again = shared.join(office.drive(1), office.top / "pc1", office.key)
    assert again["pc"] != b.me


def test_photos_and_pdfs_reach_the_other_pc(office):
    a, b = office.pcs
    for rel in ("files/ab/abcd", "business/1 Quotations/PDF/FY 2026-27/Q1.pdf"):
        f = office.top / "pc0" / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"%PDF-1.7 one")
    office.meet(2)
    f = office.top / "pc1" / "business/1 Quotations/PDF/FY 2026-27/Q1.pdf"
    assert f.read_bytes() == b"%PDF-1.7 one" and (office.top / "pc1" / "files/ab/abcd").exists()
    f.write_bytes(b"%PDF-1.7 made again")
    office.meet(2)
    assert (office.top / "pc0" / f.relative_to(office.top / "pc1")).read_bytes() == b"%PDF-1.7 made again"
    a.s._want({"../../out.txt": ["0" * 64, 1], "business/../../x": ["0" * 64, 1], "business/a.json": ["0" * 64, 1]})
    a.s._fetch()
    assert a.s.papers == 0


def test_a_pc_that_was_away_for_long_and_many_small_files(office, monkeypatch):
    a, b = office.pcs
    monkeypatch.setattr(shared, "PACK", 5)
    monkeypatch.setattr(shared, "LEAVE", 2)
    for _ in range(18):
        office.task(a)
        a.s.round()
    a.s._together()
    names = sorted(f.stem for f in (a.folder / "Changes" / a.me).glob("*.apx"))
    assert any("-" in n for n in names) and len(names) < 12
    office.task(b)
    for f in (b.folder / "Changes").glob("*/*"):
        if f.parent.name == a.me:
            f.unlink()
    office.meet()
    office.same()


def test_a_newer_apex_is_waited_for(office):
    a, b = office.pcs
    office.task(a)
    a.s.engine.layout += 1
    a.s.round()
    office.carry(True)
    with pytest.raises(Problem, match="newer version"):
        b.s.round()
    a.s.engine.layout -= 1


def test_a_half_done_step_leaves_nothing(office):
    """A document and its entry in the accounts are saved together, or neither."""
    a = office.pcs[0]
    o = office.order(a)
    was = office.all_of(a)
    bridge = a.app.config["BRIDGE"]
    real, bridge.trade.after = bridge.trade.after, lambda *_: (_ for _ in ()).throw(RuntimeError("power cut"))
    with pytest.raises(RuntimeError):
        office.bill(a, o)
    bridge.trade.after = real
    assert office.all_of(a) == was


def test_working_alone_again_goes_on_with_the_numbers(office):
    a = office.pcs[0]
    office.journal(a)
    a.s.round()
    a.s.engine.close()
    shared.leave(office.top / "pc0")
    app = create_app(office.top / "pc0")
    assert str(app.config["DB"]) in db.IDS
    office.journal(a)
    with contextlib.closing(db.connect(a.path)) as c:
        assert books.broken_seal(c) is None
    assert office.sql(a, "SELECT COUNT(*) FROM here_changes") == [(0,)]


def test_the_documents_of_an_older_apex_are_taken_in(tmp_path):
    w = World(tmp_path)
    w.con.close()
    f = tmp_path / "business" / "7 Masters" / "Customers" / "abc.json"
    f.write_text(json.dumps({"id": "abc", "name": "From Before"}), encoding="utf-8")
    bad = f.with_name("bad.json")
    bad.write_text("{", encoding="utf-8")
    app = create_app(tmp_path)
    assert [d["name"] for d in app.config["TRADE"].store().load_docs("masters/customers", None)[0]] == ["From Before"]
    assert not f.exists() and bad.exists()
    assert (tmp_path / "business" / "_System" / "backups" / "_before 2.0" / "7 Masters" / "Customers" / "abc.json").exists()
