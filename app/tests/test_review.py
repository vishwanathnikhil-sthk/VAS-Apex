# ruff: noqa: F811 - s is a fixture of test_trade.py
"""One test for each kind of point in the independent review of 0.4.0 (docs/REVIEW-0.4.2.md has the list by row)."""
import contextlib
import io
import json
import re
import socket
import sqlite3
import threading
import time
import zipfile
import zlib
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import PW, ROOT, World
from test_trade import CUST, VEND, call, day, job, s, sign_in, sums  # noqa: F401 - s is a fixture

import trade.host as host
from apex import access, backup, db, desk, export, link
from apex.db import Problem
from core import analytics, approvals, atlas, billing, calc, colors, csvsafe, hsn, hsnlist, imagesafe, importer, insight, letterhtml, letters, masters, payables, pdfgen, purchase, series, storage, users, v4extra, v43, v44, v5
from core import backup as folder_backup

D = Decimal
StorageError = storage.StorageError


# ------------------------------------------------------------------ numbers
@pytest.mark.parametrize("text,want", [("Rs. 500", 500), ("Rs. 1200", 1200), ("Rs. 500/-", 500), ("Rs. 1,250.50", 1250.5), ("₹ 1,20,000.00", 120000), ("INR 75", 75), ("5,000/-", 5000)])
def test_the_dot_of_rs_is_not_a_decimal_point(text, want):                       # row 4
    from apex.rules import importer as other
    for m in (importer, other):
        assert m.clean_grid([[text]], [[{}]], [1])[0] == [[want]]


def test_the_calculation_engine():                                              # row 109
    from apex.rules import calc as other
    for c in (calc, other):
        assert c.to_dec("(-100)") == -100 and c.to_dec("(100)") == -100 and c.to_dec("-100") == -100
        assert c.line_net({"qty": 1, "rate": 100, "disc_pct": -10}) == 100 and c.line_net({"qty": 1, "rate": 100, "disc_amt": -10}) == 100
        assert c.tax_type("09AAA", "9") == "INTRA" and c.tax_type("36AAA", "9") == "INTER"
        assert c.financial_year("") == "" and c.financial_year(None) == "" and c.financial_year("2026-13-01") == "" and c.financial_year("2027-03-31") == "26-27"
        assert c.fmt_qty("x") == "0" and c.fmt_qty("2.50") == "2.5"
        r = c.compute({"items": [{"type": "item", "qty": 1, "rate": x, "gst_pct": 18} for x in ("33.33", "33.33", "33.34", "0")], "overall_discount_type": "amt", "overall_discount_value": "10", "gst_lines": True, "tax_mode": "INTRA"})
        assert all(D(x["taxable"]) >= 0 for x in r["lines"]) and sum(D(x["taxable"]) for x in r["lines"]) == D(r["taxable"]) == 90


def test_number_series_and_counters(tmp_path):                                  # rows 108, 114
    base = {"name": "S", "doc_types": ["invoice"], "entities": ["VA"], "pattern": "VA/{FY}/{SEQ}", "reset": "fy", "width": 4}
    assert not series.validate(base) and series.validate({**base, "start": 0}) and series.validate({**base, "width": "abc"})
    assert series.validate({**base, "entities": ["VIJETHA"], "pattern": "{ENT}/INV/{FY}/{SEQ}"})                 # 22 letters: too long for GST
    assert series.number_regex({**base, "doc_types": ["something new"], "pattern": "{DOC}/{SEQ}"}, "VA", "something new", "2026-12-01")
    st = storage.SharedStore(str(tmp_path / "d"), user="T")
    assert [st.allocate_number(p, "26-27") for p in ("VA/A", "VA-A", "VA/A")] == ["VA/A/26-27/001", "VA-A/26-27/001", "VA/A/26-27/002"]
    f = next(Path(st.p("counters")).glob("*.json"))
    f.write_text('{"last": "x"}')
    with pytest.raises(StorageError, match="damaged"):
        for p in ("VA/A", "VA-A"):
            st.allocate_number(p, "26-27")


# ------------------------------------------------------------------ files and folders
def test_a_folder_backup_never_replaces_good_ones_with_an_empty_one(tmp_path):   # rows 3, 50, 112
    root = tmp_path / "Documents" / "Apex Data"
    root.mkdir(parents=True)
    (root / "a.json").write_text("{}")
    with pytest.raises(ValueError, match="separate folder"):
        folder_backup.make(str(root), str(tmp_path / "Documents"), "T", "1")
    out = tmp_path / "B"
    made = [folder_backup.make(str(root), str(out), "T", "1", keep=9)["name"] for _ in range(3)]
    assert [r["name"] for r in folder_backup.listing(str(out))] == made[::-1]     # newest first, also within one second
    empty = tmp_path / "Empty"
    empty.mkdir()
    with pytest.raises(ValueError, match="No records were found"):
        folder_backup.make(str(empty), str(out), "T", "1", keep=1)
    assert len(folder_backup.listing(str(out))) == 3
    bad = out / "Apex backup 2026-01-01 000000.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("_backup_manifest.json", "{}")
        i = zipfile.ZipInfo("link")
        i.external_attr = 0o120777 << 16
        z.writestr(i, "/etc/passwd")
    with pytest.raises(ValueError, match="link to another place"):
        folder_backup.restore(str(out), bad.name)


def _records(folder, note="one"):
    w = World(folder)
    w.con.close()
    b = Path(folder) / "business"
    (b / "orders").mkdir(parents=True, exist_ok=True)
    (b / "orders" / "x.json").write_text(json.dumps({"note": note}))
    (b / "orders" / "paper.pdf").write_text("a paper")
    return Path(folder) / "apex.db"


def test_a_restore_is_all_or_nothing(tmp_path, monkeypatch):                     # rows 24, 25, 138
    db_path = _records(tmp_path / "it's 100% #1?" / "data")
    copy = backup.make(db_path, tmp_path / "b #2%")
    assert backup.check(copy)                                                    # signs in the path
    x = db_path.parent / "business" / "orders" / "x.json"
    x.write_text(json.dumps({"note": "two"}))
    con = sqlite3.connect(copy)
    con.execute("UPDATE business_files SET data = ? WHERE path = 'orders/x.json'", (b"rubbish",))
    con.commit()
    con.close()
    before = db_path.read_bytes()
    with pytest.raises(OSError, match="damaged"):
        backup.restore(copy, db_path)
    assert json.loads(x.read_text())["note"] == "two" and db_path.read_bytes() == before
    good = backup.make(db_path, tmp_path / "b #2%")
    x.write_text(json.dumps({"note": "three"}))
    real = Path.replace

    def fails(self, to):
        if Path(to).name == "apex.db":
            raise OSError("the disk is full")
        return real(self, to)
    monkeypatch.setattr(Path, "replace", fails)
    with pytest.raises(OSError, match="full"):
        backup.restore(good, db_path)
    monkeypatch.undo()
    assert json.loads(x.read_text())["note"] == "three" and x.with_name("paper.pdf").exists()
    backup.restore(good, db_path)
    assert json.loads(x.read_text())["note"] == "two" and x.with_name("paper.pdf").exists()
    assert not list(db_path.parent.glob("business-*"))
    db_path.write_bytes(b"not a database")                                       # damaged records: what is there is kept as a folder
    x.write_text(json.dumps({"note": "four"}))
    backup.restore(good, db_path)
    kept = next(db_path.parent.glob("business-*-before-restore"))
    assert json.loads((kept / "orders" / "x.json").read_text())["note"] == "four"


def test_a_backup_cannot_fill_the_memory_or_leave_its_folder(tmp_path, monkeypatch):      # row 25
    monkeypatch.setattr(backup, "MOST", 1000)
    with pytest.raises(OSError):
        backup._open_up(zlib.compress(b"0" * 5000))
    db_path = _records(tmp_path / "data")
    for name in ("", ".", "../out.json"):
        copy = backup.make(db_path, tmp_path / "b")
        con = sqlite3.connect(copy)
        con.execute("INSERT INTO business_files VALUES (?, ?)", (name, zlib.compress(b"{}")))
        con.commit()
        con.close()
        with pytest.raises(OSError):
            backup.restore(copy, db_path)


def test_settings_and_documents_stay_in_their_folder(tmp_path):                  # rows 106, 107, 145
    a, b = (storage.SharedStore(str(tmp_path / "d"), user=u) for u in "ab")
    for name in ("../users", "a/b", "a\\b", ""):
        for f in (lambda n=name: a.read_setting(n, None), lambda n=name: a.write_setting(n, {})):
            with pytest.raises(StorageError):
                f()
    o = a.save_doc("orders", {"doc_no": "1"})
    b.notice_all()
    was = b.gen
    a.touch_doc("orders", o["id"], pdf="x.pdf")                                   # no new version, but a change all the same
    for k, v in list(b._lcache.items()):
        b._lcache[k] = (None, *v[1:])                                            # the folder is looked at again
    b.notice_all()
    assert b.gen > was
    a.delete_doc("orders", o["id"])
    with pytest.raises(storage.ConflictError, match="deleted"):
        b.save_doc("orders", o, o["version"])


def test_a_lock_that_is_in_use_here_is_never_broken(tmp_path):                   # row 108
    one, two = (storage.FileLock(str(tmp_path), "x", timeout=.3, stale_after=-1) for _ in range(2))
    with one, pytest.raises(StorageError):
        two.acquire()
    with two:
        pass


def test_people_are_not_overwritten_by_an_older_list(tmp_path):                  # row 49
    st = storage.SharedStore(str(tmp_path / "d"), user="T")
    a, b = users.UserStore(st), users.UserStore(st)
    a.load()
    a.save([{"id": "1", "active": True}])
    old = b.load()
    time.sleep(.01)
    a.load()
    a.save([{"id": "1", "active": False}])
    with pytest.raises(StorageError, match="same time"):
        b.save(old)
    assert a.load()[0]["active"] is False


def test_sign_in_parts():                                                       # rows 113, 145
    assert users.apps_of({}) == ["compass"] and users.apps_of({"apps": []}) == []
    assert users.ROLE_LABEL["admin"] and bool(users.ROLE_LABEL) and len(users.ROLE_LABEL) == len(list(users.ROLE_LABEL))
    assert not users.check_pin({"pin": {"salt": "zz", "hash": "x"}}, "1") and not users.check_pin({"pin": {"salt": "aa", "hash": "x", "iter": "many"}}, "1")
    t = users.Throttle()
    ts = [threading.Thread(target=t.bad, args=("u",)) for _ in range(20)]
    [x.start() for x in ts], [x.join() for x in ts]
    assert t.fail["u"][0] == 20 and t.wait_left("u")
    t.clear_if_before("u", 5)                                                    # the other PC's clock is far behind: the unlock counts once all the same
    assert not t.wait_left("u")
    for _ in range(5):
        t.bad("u")
    t.clear_if_before("u", 5)
    assert t.wait_left("u")


# ------------------------------------------------------------------ the link between the PCs
def _pair():
    a, b = socket.socketpair()
    return a, b


def test_the_link_brings_the_answer_after_the_window_stopped_sending():          # row 21
    near, window = _pair()
    far, office = _pair()
    t = threading.Thread(target=link._pump, args=(near, far, b"ask"))
    t.start()
    window.shutdown(socket.SHUT_WR)
    assert office.recv(10) == b"ask"
    time.sleep(.3)
    office.sendall(b"answer")
    assert window.recv(10) == b"answer"
    t.join(3)
    assert not t.is_alive()


def test_a_hung_link_ends_by_itself(monkeypatch):                                # row 21
    monkeypatch.setattr(link, "IDLE", .3)
    near, _window = _pair()
    far, _office = _pair()
    t = threading.Thread(target=link._pump, args=(near, far))
    t.start()
    t.join(3)
    assert not t.is_alive()


def test_only_the_real_main_pc_is_believed(tmp_path, monkeypatch):               # row 22
    w = World(tmp_path)
    h = link.Host(w.path, 1, "MAIN", "1", port=0, find_port=0, address="127.0.0.1")
    m = link.join("127.0.0.1", link.new_code(w.con, w.u("owner")), "PC", h.port)
    liar = socket.create_server(("127.0.0.1", 0))

    def lies():
        with contextlib.suppress(OSError):
            while True:
                liar.accept()[0].close()
    threading.Thread(target=lies, daemon=True).start()
    kept = []
    g = link.Guest({**m, "port": 1}, 0, lambda *_a, **_k: "", remember=kept.append)
    lie = {"name": "MAIN", "office": m["office"], "address": "127.0.0.1", "port": liar.getsockname()[1]}
    monkeypatch.setattr(link, "look_round", lambda *_a: [lie])
    with pytest.raises(link.LinkError):
        g.reach()
    assert not kept and g.main["port"] == 1
    monkeypatch.setattr(link, "look_round", lambda *_a: [lie, {**lie, "port": h.port}])
    g.reach().close()
    assert kept[-1]["port"] == h.port == g.main["port"]
    g.close(), h.close(), liar.close(), w.con.close()


def test_wrong_codes_bar_one_pc_and_not_the_code(tmp_path):                      # row 23
    w = World(tmp_path)
    h = link.Host(w.path, 1, "MAIN", "1", port=0, find_port=0, address="127.0.0.1")
    for _ in range(3):
        h._wrong_code("10.0.0.9")
    assert not h.wrong                                                           # no code is active, so nothing is counted
    code = link.new_code(w.con, w.u("owner"))
    for _ in range(link.WRONG_CODES):
        h._wrong_code("10.0.0.9")
    assert h._barred("10.0.0.9") and not h._barred("127.0.0.1") and link.code_now(w.con) == code
    assert link.join("127.0.0.1", code, "PC", h.port)["id"]
    h.close(), w.con.close()


# ------------------------------------------------------------------ signing in, pages, exports
def test_sign_in_says_the_same_for_a_name_that_does_not_exist(tmp_path):          # row 60
    w = World(tmp_path)
    for name in ("sales", "nobody.here"):
        said = []
        for _ in range(7):
            with pytest.raises(Problem) as e:
                access.sign_in(w.con, name, "wrong")
            said.append(str(e.value))
        assert said[:5] == [access.WRONG] * 5 and said[5].startswith("Too many unsuccessful attempts"), (name, said)
    w.con.close()
    errs = []

    def guess():
        c = db.connect(w.path)
        try:
            access.sign_in(c, "pm", "wrong")
        except Problem as e:
            errs.append(str(e))
        finally:
            c.close()
    ts = [threading.Thread(target=guess) for _ in range(12)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert sum(e == access.WRONG for e in errs) == access.MAX_FAILS
    t = time.monotonic()
    c = db.connect(w.path)
    with pytest.raises(Problem):
        access.sign_in(c, "acc", "x" * 5_000_000)
    assert time.monotonic() - t < 2
    c.close()


def test_next_leads_only_to_apex(tmp_path):                                      # row 141
    w = World(tmp_path)
    for bad in ("//evil.example", "/\\evil.example", "/\t/evil.example", "https://evil.example", "/x\r\ny"):
        r = w.client().post("/sign-in", data={"username": "owner", "password": PW, "next": bad})
        assert r.status_code == 302 and r.location in ("/", "/app/"), bad
    w.con.close()


def test_excel_exports_keep_words_as_words():                                    # rows 61, 62
    from openpyxl import load_workbook
    raw = export.book([("A", ["=1+1", "x\x0by"], ["=cmd", "Item no", "Amount"], [["a", "1.10", "1.10"], ["b", "2", "₹1,20,000.50"], ["c", "3", "12,34,56,78,90,12,34,567.89"]])])
    ws = load_workbook(io.BytesIO(raw)).active
    assert ws["A1"].data_type == "s" and ws["A1"].value == "=1+1" and ws["A4"].data_type == "s"
    assert ws["B5"].value == "1.10" and ws["C5"].value == 1.1 and ws["C6"].value == 120000.5 and isinstance(ws["C7"].value, str)
    for v in ("\n=CMD|x", " =CMD|x", "\t=1", "@x", "=1"):
        assert csvsafe.csv_safe(v).startswith("'"), v                            # row 115
    assert csvsafe.csv_safe("-12.50") == "-12.50"


def test_papers_of_the_test_copy_say_so(monkeypatch):                            # row 63
    import apex
    from apex import printing
    from reportlab.pdfgen.canvas import Canvas
    said = []
    monkeypatch.setattr(apex, "TEST", True)
    monkeypatch.setattr(Canvas, "drawCentredString", lambda _c, _x, _y, t: said.append(t))
    printing.fonts()
    c = Canvas(io.BytesIO())
    d = printing._Doc(io.BytesIO(), "foot", "", 1)
    d.page = 1
    d._page(c, d)
    assert "TEST BUILD" in said


def test_home_does_not_stop_on_an_empty_date_or_reason():                        # row 64
    assert desk._age("") == 0 and desk._due(None)[2] == 0 and desk._waiting("x")[0] == "New today"


def test_only_the_owner_changes_limits(s):                                       # row 12
    con = s.con
    app = s.trade.store().read_setting("app", {})
    r = s.trade.call("k1", s.who("owner"), "PC", "save_app_settings", [{**app, "appr_vpay_value": 0}])
    assert r["ok"], r
    assert db.get_setting(con, "limits")["pay_value"] == "0"                      # nought is a limit too
    assert con.execute("SELECT u.role FROM history h JOIN users u ON u.id = h.user_id WHERE h.kind = 'setting' OR h.kind = 'settings' ORDER BY h.id DESC LIMIT 1").fetchone()[0] == "Owner"
    with db.tx(con):
        access.add_user(con, None, "adm", "Ad Min", "Admin", PW, must_change=False)
    adm = con.execute("SELECT * FROM users WHERE username = 'adm'").fetchone()
    app = s.trade.store().read_setting("app", {})
    no = s.trade.call("k2", adm, "PC", "save_app_settings", [{**app, "appr_vpay_value": 9e9}])
    assert not no["ok"] and "Only the Owner" in no["error"]
    assert s.trade.call("k2", adm, "PC", "save_app_settings", [dict(app)])["ok"]


def test_calls_are_told_apart_without_the_key(s):                                # rows 88, 91
    key = "SECRETkey0123456789"
    seen = []
    old = host.Api.status_glossary
    try:
        host.Api.status_glossary = lambda self: (seen.append(users.pc_id()), {"ok": True, "data": 1})[1]
        s.trade.call(key, s.who("owner"), "PC9", "status_glossary", [])
    finally:
        host.Api.status_glossary = old
    assert seen[0].startswith("PC9#") and "SECRET" not in seen[0]
    for name in ("open_link", "backup_now", "restore_backup", "restore_drill"):    # row 104
        assert not s.trade.call(key, s.who("owner"), "PC", name, [])["ok"]
    after, s.trade.after = s.trade.after, lambda *_a: 1 / 0
    r = s.trade.call(key, s.who("owner"), "PC", "save_master", ["customer", {"name": "New Firm"}])
    s.trade.after = after
    assert r["ok"] and "not posted to the accounts" in r["note"]
    s.trade.window("other", s.who("owner"))._used = -1e9
    s.trade.files["t"] = ("other", "x")
    s.trade.window(key, s.who("owner"))
    assert "t" not in s.trade.files


# ------------------------------------------------------------------ documents and who may do what
def test_a_save_never_moves_a_document_on(s):                                    # rows 13, 98
    o = job(s)
    po = s.do("manager", "vendor_doc_from_order", "vendor_po", o["id"], [{"line_id": x["line_id"], "qty": "1"} for x in o["items"] if x.get("line_id")])
    po.update(vendor=dict(VEND), status="Issued", doc_no="FAKE/1")
    next(x for x in po["items"] if x.get("type") != "section")["rate"] = "9000000"                                           # needs approval, so the form's own status cannot issue it
    r = s.trade.call("k", s.who("manager"), "PC", "save_vendor_doc", ["vendor_po", po])
    assert not r["ok"], r
    rows = [x for x in s.trade.store().load_docs("purchase", None)[0] if x.get("so_id") == o["id"]]
    assert rows and rows[0]["status"] == "Draft" and rows[0]["doc_no"] != "FAKE/1"
    dc = s.do("manager", "new_dc", o["id"])
    assert s.do("manager", "save_dc", {**dc, "status": "Delivered"})["status"] == "Draft"
    t = s.do("sales", "save_tender", {"title": "T", "nit_no": "N", "organisation": "O"})
    again = s.do("sales", "save_tender", {**t, "doc_no": "MINE", "quote_id": "x", "history": []}, t["version"])
    assert again["doc_no"] == t["doc_no"] and again.get("quote_id") != "x"
    q1, q2 = (s.trade.call("k", s.who("sales"), "PC", "tender_to_quote", [t["id"]]) for _ in range(2))
    assert q1["ok"] and not q2["ok"]


def test_a_sent_challan_is_cancelled_only_with_the_right_and_a_reason(s):        # row 101
    o = job(s)
    dc = s.do("manager", "save_dc", s.do("manager", "new_dc", o["id"]))
    s.do("sales", "set_dc_status", dc["id"], "Issued", None)
    no = s.trade.call("k", s.who("sales"), "PC", "set_dc_status", [dc["id"], "Cancelled", {"reason": "wrong"}])
    assert not no["ok"] and "Cancel right" in no["error"]
    assert not s.trade.call("a", s.who("owner"), "PC", "set_dc_status", [dc["id"], "Cancelled", {"reason": ""}])["ok"]
    assert s.trade.call("a", s.who("owner"), "PC", "set_dc_status", [dc["id"], "Cancelled", {"reason": "Wrong site"}])["ok"]


def test_approval_covers_what_was_approved():                                    # rows 10, 11
    q = {"items": [{"type": "item", "qty": 1, "rate": 100, "cost": 95}], "overall_discount_type": "none"}
    a = approvals.fingerprint("quote", q)
    assert a == approvals.fingerprint("quote", json.loads(json.dumps(q)))
    assert a != approvals.fingerprint("quote", {**q, "overall_discount_type": "pct", "overall_discount_value": "20"})


def test_the_read_only_switch_has_a_list_of_its_own():                           # row 55
    need = host.base.NEED
    assert not v43.READS - set(need)
    for name in ("cancel_letter", "delete_note", "add_note", "restore_drill", "save_quote", "lock_something_new", "open_everything", "init_all"):
        assert v43.is_write(name, need.get(name, "auth")), name
    for name in ("get_quote", "list_orders", "run_report", "customer_view", "reminder"):
        assert not v43.is_write(name, need[name]), name


def test_wrong_arguments_and_settings():                                         # row 105
    assert host.base._settings_shape({"appr_so_value": "NaN", "appr_po_value": "Infinity", "appr_vpay_value": float("inf")}) == {}
    assert {"delete_role", "save_letterhead", "save_backup_settings", "save_atlas_settings"} <= host.base.AUDIT


def test_who_may_see_prices_and_customers(s):                                    # rows 16, 17, 15
    assert host.base.NEED["price_history"] == ("quote", "V") and host.base.NEED["customer_view"] == ("so", "V")
    site = s.app.test_client()
    sign_in(site, "site")
    for u in ("/customers/1", "/quotes/1", "/invoices/1", "/vendor-bills/1", "/vendors/1", "/money/1", "/customers", "/quotes"):
        r = site.get(u)
        assert r.status_code == 403 and "Location" not in r.headers, u


def test_files_that_can_run_are_not_attached(s):                                 # row 92
    o = job(s)
    put = lambda name: s.trade.call("k", s.who("manager"), "PC", "attach_order_file", [o["id"], name, "aGk="])  # noqa: E731
    for name in ("a.html", "a.svg", "a.js", "a.exe", "a.pdf:x.html", "noend"):
        r = put(name)
        assert not r["ok"] and "cannot be attached" in r["error"], (name, r)
    assert put("drawing.pdf")["ok"]


# ------------------------------------------------------------------ money of customers and vendors
def _bill(i, total, **more):
    return {"id": i, "kind": "invoice", "status": "Issued", "doc_no": i, "date": "2026-10-01", "customer": {"name": "A"}, "totals": {"grand_total": str(total), "taxable": str(total)}, "pay_days": 30, **more}


def test_a_statement_counts_an_advance_once():                                   # row 5
    bills = [_bill("I1", 100000, advance_adjustments=[{"receipt_id": "R1", "amount": "50000"}])]
    rec = [{"id": "R1", "doc_no": "R1", "date": "2026-09-01", "customer": {"name": "A"}, "amount": "50000", "advance": {"type": "Advance"}, "allocations": []}]
    r = v4extra.statement("A", {"bills": bills, "receipts": rec}, until="2026-12-31")
    assert D(r["closing"]) == 50000 == D(r["overdue"])
    ra = {**_bill("RA1", 0), "kind": "ra_bill", "abstract": {"net_payable": "900", "recovery": "100"}}
    r = v4extra.statement("A", {"bills": [ra], "receipts": [{**rec[0], "amount": "100"}]}, until="2026-12-31")
    assert D(r["closing"]) == 900                                                # the recovery was paid with the advance


def test_receivables_as_they_stood():                                            # rows 110, 123
    b = _bill("I1", 1000)
    cn = {"id": "C", "kind": "credit_note", "status": "Issued", "inv_id": "I1", "date": "2026-10-05", "totals": {"grand_total": "300"}}
    assert billing.receivables([b, cn], [], "2026-10-10")[0]["pay_status"] == "Partly paid"
    from core import reports
    rec = [{"id": "R", "date": "2026-11-20", "customer": {"name": "A"}, "amount": "1000", "allocations": [{"doc_id": "I1", "amount": "1000"}]}]
    data = {"bills": [b], "receipts": rec, "bill_by_id": {"I1": b}}
    assert D(reports.receivables_report(data, {"as_on": "2026-11-15"})["totals"]["balance"]) == 1000
    assert not reports.receivables_report(data, {"as_on": "2026-11-25"})["rows"]
    assert billing.due_date("2026-10-01", 10**9)


def test_vendor_side_numbers():                                                  # rows 111, 145
    b = {"id": "B", "status": "Booked", "vendor": {"name": "ABC Pvt Ltd"}, "taxable": "100", "gst": "18", "inv_date": "2026-10-01", "due_date": "2026-10-31"}
    pay = {"id": "P", "status": "Paid", "amount": "117.70", "allocations": [{"bill_id": "B", "amount": "117.70"}], "date": "2026-10-05"}
    r = payables.payables([b], [pay], "2026-12-01")[0]
    assert r["pay_status"] == "Paid" and D(r["balance"]) == D("0.30")
    assert payables.open_bills("abc  Pvt. Ltd", [b], []) and not payables.open_bills("ABC LLP", [b], [])
    assert payables.due_date("2026-10-01", "30.0") == "2026-10-31" and payables.due_date("2026-10-01", 10**12)
    assert isinstance(payables.match(b, {"id": "O", "totals": None, "status": "Delivered"}, []), list)
    assert payables.advance_left(pay) == 0 and payables.advance_left(pay, [{**b, "status": "Cancelled"}]) == D("117.70")
    rep = payables._payables_report({"vbills": [b], "vpays": [], "vdebits": {"B": D(18)}}, {"as_on": "2026-12-01"})
    assert D(rep["totals"]["debited"]) == 18 and any(c["key"] == "debited" for c in rep["columns"])


def test_order_profit_counts_everything_bought():                                # row 56
    o = {"id": "O", "date": "2026-10-01", "items": [{"type": "item", "line_id": "a", "qty": 10, "rate": 100, "cost": 60}]}
    po = {"id": "P", "kind": "vendor_po", "status": "Issued", "overall_discount_type": "pct", "overall_discount_value": "10", "items": [{"type": "item", "so_line": "a", "qty": 5, "rate": 60}, {"type": "item", "desc": "Freight", "qty": 1, "rate": 100}]}
    vb = {"id": "V", "status": "Booked", "po_id": "P", "taxable": "360"}
    r = v4extra.order_profit({"orders": [o], "linked": {"O": [po]}, "vbills": [vb], "vdns": [{"status": "Issued", "bill_id": "V", "taxable": "30"}]}, {})["rows"][0]
    assert D(r["po_value"]) == 360 and D(r["cost_now"]) == 360 - 30 + 5 * 60 and D(r["booked"]) == 330


def test_purchase_and_orders():                                                  # rows 45, 118, 145
    a = {"items": [{"type": "item", "line_id": "x", "qty": 1, "rate": 10, "disc_pct": "5"}]}
    assert purchase._order_factor({"items": [{"type": "item", "qty": 1, "rate": 100}], "overall_discount_type": "pct", "overall_discount_value": "25"}) == D("0.75")
    order = {"items": [{"type": "section", "desc": "Main"}, {"type": "section", "desc": "Sub", "level": 2}, {"type": "item", "line_id": "x", "desc": "It", "qty": 1, "rate": 5}]}
    d = purchase.from_order({"kind": "vendor_po"}, order, [{"line_id": "x", "qty": 1}])
    assert [i["desc"] for i in d["items"]] == ["Main", "Sub", "It"]
    assert a and masters.customer_key("India Company Ltd") != masters.customer_key("The Limited")
    assert masters.rows_to_records("customer", [["Name", "State"], ["A", "9"], ["B", "9.0"], ["C", "UP"]], 0, ["name", "state_code"]) == [{"name": "A", "state_code": "09"}, {"name": "B", "state_code": "09"}, {"name": "C"}]
    by = hsn.build_history([{"items": [{"type": "item", "make": "", "model": "Standard", "hsn": "1111", "desc": "Something long"}]}])
    assert not by[0]


# ------------------------------------------------------------------ reading files
def test_an_item_is_not_lost_because_of_a_word_in_it():                          # row 120
    rows = [["Sl", "Description", "Qty", "Rate", "Amount"], ["1", "GST billing software", "2", "", ""], ["2", "Total station hire", "1", "", ""], ["3", "Cable", "10", "5", "50"], ["", "Sub Total", "", "", "50"], ["", "Total", "13", "", "50"]]
    p = importer._from_text_rows(rows)
    hr, mp = importer.detect_header(p["rows"])
    r = importer.build_items(p, hr, mp)
    assert [i["desc"] for i in r["items"]] == ["GST billing software", "Total station hire", "Cable"] and len(r["removed"]) == 2
    r = importer.build_items(p, hr, mp, {"merges": [[1, 2], [99, 100]]})
    assert r["totals_check"]["found"] == 2 and len(r["items"]) == 2
    assert importer._split_tsv('19" rack\t2\n"two\nlines, 5"" wide"\t3\n"6 pipe\t4') == [['19" rack', "2"], ['two\nlines, 5" wide', "3"], ['"6 pipe', "4"]]
    assert importer._pct_value(1.5, {"pct": True}, False)[0] == 150 and importer._pct_value(0.18, {"pct": True}, False)[0] == 18
    small = importer._from_text_rows([["Description", "Qty", "Rate", "GST %"], ["Gems", "1", "100", "0.25"]])
    assert D(str(importer.build_items(small, 0, ["desc", "qty", "rate", "gst_pct"])["items"][0]["gst_pct"])) == D("0.25")
    m = importer._from_text_rows([["Description", "Qty", "Rate", "Installation rate", "Disc %"], ["A", "2", "100", "10", "10"], ["B", "1", "50", "", ""]])
    one = importer.build_items(m, 0, ["desc", "qty", "rate", "inst_rate", "disc_pct"], {"merges": [[1, 2]]})["items"][0]
    assert calc.line_net(one) == 2 * 110 * D("0.9") + 50 and not one.get("inst_rate")


def test_a_zip_bomb_is_refused(monkeypatch):                                     # rows 54, 117
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * 310_000_000)
    for f in (lambda: importer.parse_xlsx(b.getvalue()), lambda: v43.read_table("a.xlsx", b.getvalue()), lambda: hsnlist.parse(b.getvalue(), "a.xlsx")):
        with pytest.raises(ValueError, match="too large"):
            f()
    assert hsnlist._pick_columns([[]]) == (None, None)


def test_pictures_and_colours():                                                 # row 116
    with pytest.raises(StorageError):
        colors.extract_palette(b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 9 9\n")
    with pytest.raises(StorageError):
        imagesafe.open_image(b"not a picture")


def test_bank_statement_lines():                                                 # row 123
    rows = [["Date", "Narration", "Closing Balance Amount", "Debit", "Credit"], ["01/10/2026", "Opening Balance", "5000", "", "5000"], ["02/10/2026", "NEFT 1234 ABC", "4000", "1000", ""]]
    got = v43.parse_statement(rows)
    assert len(got) == 1 and got[0]["debit"] == "1000.00" and not got[0]["credit"]
    ln = {"date": "2026-10-02", "text": "UPI 1234 X", "ref": "", "credit": "10", "match": None}
    v43.match_lines([ln], [{"id": "a", "amount": "10", "date": "2026-10-02", "ref": "9999"}, {"id": "b", "amount": "10", "date": "2026-10-05", "ref": "1234"}], [])
    assert ln["match"]["id"] == "a"                                              # four digits are not a reference


# ------------------------------------------------------------------ papers
def test_signs_that_a_pdf_cannot_hold_are_left_out():                            # rows 51, 52, 142
    assert pdfgen.esc("a\x0bb\x0cc\x00d\n") == "abcd\n"
    from core import billpdf
    assert billpdf._qr("x" * 9000, 90) is not None and billpdf._qr("fine", 90) is not None
    assert pdfgen._dfmt("2026-00-10") == "2026-00-10"
    assert billpdf._gst_no({"status": "Issued", "doc_no": "VA/1"}) == "VA/1" and billpdf._gst_no({"status": "Draft", "doc_no": "VA/1"}) == ""


def test_letters():                                                              # rows 122, 143
    body = letters.body_html("Keep a gap < 5 mm\n\nand > 2 mm")
    assert "&lt; 5 mm" in body and "and" in body
    assert not letterhtml.IMG_ID.match("a" * 24 + ".jpg\n")
    with pytest.raises(ValueError):
        letters.clean_letter({"type": ["x"]})


# ------------------------------------------------------------------ smaller ones
def test_dates_and_figures_that_are_not(tmp_path):                                       # rows 123, 144
    assert analytics._mi("soon-ish", "26-27") is None and analytics._ord("x") is None
    assert v5.money_short(-250000) == "-₹2.5 L"
    assert insight and v44.clean_dn({"items": [{"desc": "Car", "qty": 1, "rate": 100, "gst_pct": 40}]})["total"] == "140.00"
    assert not atlas._num("inf") and not atlas._num("1e400") and atlas._num("5")
    end = date(2026, 12, 25)
    for n in range(0, 40):
        slow = sum((end - timedelta(days=k)).weekday() < 6 for k in range(n))
        assert atlas.working_days_since((end - timedelta(days=n)).isoformat(), end) == slow, n
    v4extra.write_eml(str(tmp_path / "x.eml"), "a@b.c\r\nBcc: d@e.f", "One\nTwo", "Body")
    assert "Bcc:" not in [ln[:4] for ln in (tmp_path / "x.eml").read_text().split("\n")]
    assert v4extra.reminder_text([], {}, "Co")["count"] == 0


def test_records_cannot_be_moved_into_a_locked_document(tmp_path):               # row 65
    w = World(tmp_path)
    assert w.con.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()[0] == str(db.SCHEMA_VERSION)
    sql = {n: q for n, q in w.con.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger'")}
    for n in ("invoice_lines_upd", "po_lines_upd", "lines_upd"):
        assert "OLD." in sql[n] and "NEW." in sql[n]
    w.con.close()


def test_the_network_rule_is_read():                                             # row 68
    from apexwin.pc import rules_open
    from apexwin import PORTS
    from apexwin.pc import RULE
    one = "v2.31|Action={}|Active={}|Dir={}|Protocol={}|{}LPort={}|RA4=LocalSubnet|Name=" + RULE + "|"
    net = "Profile=Domain|Profile=Private|"
    tcp, udp = one.format("Allow", "TRUE", "In", 6, net, PORTS["link"]), one.format("Allow", "TRUE", "In", 17, net, PORTS["find"])
    assert rules_open([tcp, udp]) and rules_open([x.replace(net, "") for x in (tcp, udp)])          # the rule of 1.0.3 was for every network
    for bad in ([], ["", "nonsense"], [tcp], [udp], [tcp.replace("TRUE", "FALSE"), udp], [tcp.replace("Dir=In", "Dir=Out"), udp], [tcp.replace(net, "Profile=Public|"), udp], [tcp.replace(str(PORTS["link"]), "1"), udp],
                [tcp.replace(RULE, "Another"), udp], [tcp, udp, tcp.replace("Allow", "Block")]):
        assert not rules_open(bad), bad


def test_start_pages(tmp_path, monkeypatch):                                     # rows 29, 66, 67
    from apexwin import start
    monkeypatch.setenv("APEX_LOCAL", str(tmp_path))
    assert start.label(Path("apex-20261220-093000-123456-daily.db")) == "20-Dec-2026, 09:30, daily"
    assert start.label(Path("apex-my copy.db")) == "apex-my copy.db" and start.label(Path("apex-20269999-0930-x.db"))
    ran, go = [], threading.Event()
    p = start.StartPages(lambda c: (ran.append(c), go.wait(5)), lambda f, papers: "", find_port=9)
    c = p.app.test_client()
    for _ in range(2):
        assert c.post(f"/{p.key}/main").status_code == 302
    time.sleep(.2)
    assert len(ran) == 1
    go.set()
    p.ready_url = "http://127.0.0.1:1/"
    assert c.get(f"/{p.key}/wait").location == "http://127.0.0.1:1/"


def test_the_bat_files():                                                        # rows 28, 70
    from tools.package import PACK
    b = (PACK / "BUILD.bat").read_text()
    assert b.index('ren "%OUT%"') < b.index("xcopy") and 'rmdir /s /q "%OUT%" >nul 2>&1\nif exist "%OUT%" goto :locked' not in b.replace("\r", "")
    assert 'set "APEX_EDITION="' in b and "have_libraries.py" in b
    labels = {m.lower() for m in re.findall(r"^:(\w+)", b, re.M)}
    assert {m.lower() for m in re.findall(r"goto :(\w+)", b)} <= labels
    r = (PACK / "RUN-PRACTICE.bat").read_text()
    assert {m.lower() for m in re.findall(r"goto :(\w+)", r)} <= {m.lower() for m in re.findall(r"^:(\w+)", r, re.M)} and "TMPB" not in r


def test_the_screens_code():                                                     # rows 18 to 20, 57 to 59, 124 to 134
    ui = ROOT / "trade" / "ui"
    t = {f.name: f.read_text(encoding="utf-8") for f in ui.glob("*.js")}
    assert "_showPreview_studio" not in t["studio.js"] and "dataset.busy" in t["v43.js"]
    assert t["apex.js"].rstrip().endswith("startWhenLoaded();") and "\nif (window.__TOKEN" not in t["auth.js"]
    assert "=== 'billing'" not in t["ux211.js"] and "t.id === 'p_status'" in t["v214.js"]
    assert "esc(t.sheet_value)" in t["app.js"] and "That address is not part of Apex" in t["apex.js"]
    assert not re.search(r"V5\.seq\b", t["v5.js"])
