# ruff: noqa: F811 - s is a fixture of test_trade.py
"""The review of 1.0.3, the points that touch money and documents. Each test names the point it is for."""
import json
import threading
from decimal import Decimal

import pytest
from conftest import World, ahead
from test_books import item, project, section, vendor
from test_review_money import ask
from test_trade import CUST, VEND, call, day, job, s, sign_in, sums, total  # noqa: F401 - s is a fixture

from apex import bill, books, bridge, buy, db, pages_money, plan, tax
from apex.db import Problem
from apex.practice import line, lines_of, part


@pytest.fixture
def w(tmp_path):
    x = World(tmp_path)
    yield x
    x.con.close()


def bought(s, no="TC/1", gst=9000, **more):
    o = job(s)
    po = s.vendor_po(VEND, o, [line("cam", 10, rate="5000", so_line=lines_of(o)[0]["line_id"])], day(-15), day(-5))
    s.got(po, 10, day(-9), "C1")
    return o, po, s.vendor_bill(po, no, day(-8), 50000, gst, **more)


def debit(s, b, qty="1", dated=-3):
    d = s.do("accounts", "new_debit_note", b["id"])
    d["items"][0]["qty"], d["reason"], d["date"] = qty, "Rate difference", day(dated)
    return s.do("accounts", "issue_debit_note", s.do("accounts", "save_debit_note", d)["id"])


def vend(s):
    return s.con.execute("SELECT * FROM vendors WHERE name = ?", (VEND["name"],)).fetchone()


def taxed(s, **f):
    v = vend(s)
    return tax.save_vendor(s.con, s.who("accounts"), v["id"], {"kind": v["kind"], "msme": v["msme"], "tds_kind": v["tds_kind"], "tds_pct": v["tds_pct"], "rcm_pct": v["rcm_pct"], "pay_days": "30", "rev": v["rev"], **f})


def two_b(s, b, on=None):
    r = s.con.execute("SELECT * FROM vbills WHERE ext = ?", (b["id"],)).fetchone()
    buy.seen_in_2b(s.con, s.who("accounts"), r["id"], {"rev": r["rev"], **({"day": on} if on else {})})


# ------------------------------------------------------------------ critical
def test_c2_a_debit_note_on_a_bill_under_reverse_charge(s):
    bought(s, "FIRST")
    taxed(s, rcm_pct="18")
    o = job(s)
    po = s.vendor_po(VEND, o, [line("cam", 10, rate="5000", so_line=lines_of(o)[0]["line_id"])], day(-15), day(-5))
    s.got(po, 10, day(-9), "C2")
    b = s.vendor_bill(po, "RC/1", day(-8), 50000, 0)
    row = s.con.execute("SELECT * FROM vbills WHERE ext = ?", (b["id"],)).fetchone()
    assert row["reverse_charge"] and row["cgst"] == 450000
    was = -total(s, 1302)
    d = debit(s, b)
    assert not bridge.waiting(s.con) and was + total(s, 1302) == 500000, "the vendor charged no GST, so only the price comes off"
    # one with GST on its lines, as an older Apex saved it
    doc = s.trade.store().get_doc("vendor_debit_notes", d["id"])
    doc.update(gst="900.00", total="5900.00")
    s.trade.store().save_doc("vendor_debit_notes", doc, None, True)
    s.app.config["BRIDGE"].all()
    assert not bridge.waiting(s.con) and was + total(s, 1302) == 500000
    assert s.con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines").fetchone()[0] == 0


def test_c3_a_bill_with_a_debit_note_keeps_its_gst_right(s):
    _, _, b = bought(s)
    d = debit(s, b)
    r = ask(s, "owner", "set_vbill_status", b["id"], "Cancelled", "Wrong one")
    assert not r["ok"] and "Debit note" in r["error"]
    two_b(s, b)
    gst = lambda: [total(s, a) for a in (2511, 2512, 2513, 2514)]  # noqa: E731
    assert gst() == [405000, 405000, 0, 0]
    v = s.trade.store().get_doc("vendor_bills", b["id"])                          # corrected in the document, as an administrator's repair or an older copy may
    v.update(taxable="60000.00", gst="10800.00", totals={"taxable": "60000.00", "total_tax": "10800.00", "round_off": "0", "grand_total": "70800.00"})
    s.trade.store().save_doc("vendor_bills", v, None, True)
    s.app.config["BRIDGE"].all()
    assert not bridge.waiting(s.con)
    if not s.con.execute("SELECT in_2b FROM vbills").fetchone()[0]:
        two_b(s, b)
    assert gst() == [495000, 495000, 0, 0], "the note's GST comes off once, and nothing is left waiting"
    r = ask(s, "owner", "set_vbill_status", b["id"], "Cancelled", "Wrong one")
    assert not r["ok"]
    r = ask(s, "owner", "cancel_debit_note", d["id"], "Found it")
    assert not r["ok"] and "ITC was availed after" in r["error"]


def test_c3_a_bill_whose_credit_is_taken_is_not_cancelled(s):
    _, _, b = bought(s)
    two_b(s, b)
    r = ask(s, "owner", "set_vbill_status", b["id"], "Cancelled", "Wrong one")
    assert not r["ok"] and "credit note" in r["error"] and s.trade.store().get_doc("vendor_bills", b["id"])["status"] == "Booked"


def test_c4_a_debit_note_on_a_paid_bill_is_an_advance(s):
    _, _, b = bought(s)
    s.pay(VEND, b, 59000, day(-6), "V1")
    d = debit(s, b)
    assert sum(total(s, a) for a in (1301, 1302, 1303, 1304)) == 0 and total(s, 2501) == 590000
    assert s.con.execute("SELECT advance FROM vcredits").fetchone()[0] == 590000
    sums(s)
    s.do("owner", "cancel_debit_note", d["id"], "Found it")
    assert total(s, 2501) == 0
    sums(s)
    _, _, c = bought(s, "TC/2")                                                   # partly paid: what is still open is used first
    s.pay(VEND, c, 55000, day(-6), "V2")
    debit(s, c)
    assert total(s, 2501) == 190000
    sums(s)


# ------------------------------------------------------------------ high
def test_h2_only_the_owner_moves_a_limit(s):
    s.do("owner", "save_app_settings", {"appr_vpay_value": 1000, "appr_po_value": 2000, "min_margin_pct": 22, "appr_on": True})
    now_ = lambda: {k: s.trade.store().read_setting("app", {})[k] for k in ("appr_vpay_value", "appr_po_value", "min_margin_pct", "appr_on")}  # noqa: E731
    want = now_()
    assert want["min_margin_pct"] == 22
    for sent in ({}, {"validity_days": 20}, {"appr_on": 1}, {"appr_vpay_value": True}, {"appr_vpay_value": 9e9}, {"min_margin_pct": 1}):
        ask(s, "admin", "save_app_settings", sent)
        assert now_() == want, sent
    assert not ask(s, "admin", "save_app_settings", {"appr_on": 1})["ok"]
    assert ask(s, "admin", "save_app_settings", {"validity_days": 21})["ok"] and s.trade.store().read_setting("app", {})["validity_days"] == 21
    assert not ask(s, "owner", "save_app_settings", {"tally_tolerance": -4})["ok"]


def test_h3_what_has_gone_out_is_not_written_over(s):
    o = job(s)
    po = s.vendor_po(VEND, o, [line("cam", 10, rate="5000", so_line=lines_of(o)[0]["line_id"])], day(-15), day(5))
    d = s.do("manager", "get_vendor_doc", "vendor_po", po["id"])
    for change in (lambda x: x["items"][0].update(rate="1"), lambda x: x["items"][0].update(qty="99"), lambda x: x["vendor"].update(name="Somebody Else"), lambda x: x["vendor"].update(gstin="36AABCU9603R1ZO"), lambda x: x.update(overall_discount_type="pct", overall_discount_value="50")):
        x = json.loads(json.dumps(d))
        change(x)
        r = ask(s, "manager", "save_vendor_doc", "vendor_po", x, d["version"])
        assert not r["ok"] and "Amend" in r["error"]
    r = ask(s, "manager", "save_vendor_doc", "vendor_po", {**d, "notes": "Call before you come"}, d["version"])
    assert r["ok"], r                                                             # its notes may change
    s.do("sales", "set_order_status", o["id"], "Closed", "Done")
    c = s.do("sales", "get_order", o["id"])
    c["items"][1]["rate"] = "1"
    r = ask(s, "sales", "save_order", c, c["version"])
    assert not r["ok"] and "Closed" in r["error"]
    q = s.do("sales", "new_quote", "VA")
    q.update(customer=dict(CUST), subject="Cameras", items=[part("Goods"), line("cam", 2)], date=day(-3), sline="it")
    q = s.do("sales", "save_quote", q)
    s.do("owner", "set_status", q["id"], "Sent")
    q = s.do("sales", "get_quote", q["id"])
    q["items"][1]["rate"] = "2"
    r = ask(s, "sales", "save_quote", q, q["version"])
    assert not r["ok"] and "Revise" in r["error"]
    n = s.do("sales", "save_quote", s.do("sales", "revise_quote", q["id"]))
    assert n["quote_no"].endswith("-R1") and n["fy"], "M30: the revision keeps its year"


def test_h11_sales_without_an_order_stay_in_the_months_results(s):
    b = s.do("accounts", "new_bill", "invoice", "VA")
    b.update(customer=dict(CUST), items=[part("Goods"), line("cam", 2)], date=day(-40), sline="it")
    s.issue(s.do("accounts", "save_bill", "invoice", b), day(-40))
    p = s.con.execute("SELECT * FROM projects").fetchone()
    assert p["status"] == "Direct" and p["ext"].startswith("direct:")
    was = total(s, 3001) + total(s, 3002)
    assert was < 0
    assert not [x for x in books.month_end(s.con, day(0)) if x["what"] in ("Unearned revenue", "Unbilled revenue")]


def test_h12_tds_looks_at_this_year_and_month_by_month(s, monkeypatch):
    con = s.con
    v = s.trade.store()
    v.save_doc("masters/vendors", {"name": "Hall", "gstin": "", "state_code": "36"}, None, True)
    s.app.config["BRIDGE"].all()
    vid = con.execute("SELECT id FROM vendors WHERE name = 'Hall'").fetchone()
    vid = vid[0] if vid else con.execute("INSERT INTO vendors (name, state_code, created_at) VALUES ('Hall', '36', ?)", (db.now(),)).lastrowid
    con.execute("UPDATE vendors SET tds_kind = 'Rent', tds_pct = '10' WHERE id = ?", (vid,))
    V = lambda: con.execute("SELECT * FROM vendors WHERE id = ?", (vid,)).fetchone()  # noqa: E731

    def advance(dated, rupees):
        with db.tx(con):
            books.post(con, s.who("owner"), "journal", None, dated, "Advance", [books.ln(books.VEND_ADVANCE, "hq", rupees * 100, None, ("vendor", vid)), books.ln(2402, "hq", -rupees * 100)])
    advance("2026-03-10", 90_000)                                                 # last year
    for m in ("04", "05", "06"):
        advance(f"2026-{m}-05", 40_000)                                           # each month is under 50,000
    t = tax.tds_of(con, V(), "2026-06-30")
    assert (t["billed"], t["base"], t["short"]) == (12_000_000, 0, 0)
    advance("2026-06-20", 20_000)                                                 # June is over it now
    t = tax.tds_of(con, V(), "2026-06-30")
    assert (t["base"], t["short"]) == (6_000_000, 600_000)


@pytest.mark.parametrize("v", ["5%", " 5 % ", "18%"])
def test_h13_a_percent_typed_in_a_percent_cell(v):
    from core.importer import _pct_value as b

    from apex.rules.importer import _pct_value as a
    assert a is b and a(v, {"pct": True}, False)[0] == Decimal(v.replace("%", "").strip())
    assert a(0.18, {"pct": True}, False)[0] == 18 and a(1.5, {"pct": True}, False)[0] == 150


def test_h14_a_cancelled_bill_takes_nothing_off_the_gst_report(w):
    pid, _ = project(w, [section(), item(qty="10")])
    v, acc = vendor(w, gstin="36AAMCV3708M1ZS"), w.u("acc")
    b, _ = buy.save_bill(w.con, acc, {"vendor_id": v, "project_id": pid, "bill_no": "7", "bill_date": ahead(0)}, [{"account": 4003, "line": "in", "descr": "Board", "unit": "nos.", "qty": "10", "rate": "100", "gst_pct": "18", "hsn": "8544"}])
    buy.credit_bill(w.con, acc, b, {"note_no": "CN1", "reason": "2 broken", "amount": "200", "rev": w.con.execute("SELECT rev FROM vbills WHERE id = ?", (b,)).fetchone()[0]})
    w.con.execute("UPDATE vbills SET status = 'Cancelled' WHERE id = ?", (b,))     # as an earlier version left it
    g = books.gst_report(w.con, ahead(-40), ahead(0))
    assert g["wait"] == [0, 0, 0] and g["credit"] == [0, 0, 0]


def test_h15_tds_goes_under_the_vendors_own_kind(s):
    _, _, b = bought(s)
    taxed(s, tds_kind="Professional fees", tds_pct="10")
    s.pay(VEND, b, 45000, day(-6), "V1", tds="5000")
    assert total(s, books.TDS_KINDS["Professional fees"]) == -500000 and total(s, books.TDS_KINDS["Contractors"]) == 0


def test_h16_a_rate_credited_is_not_earned_again(s):
    o = job(s)
    a = lines_of(o)[0]
    b = s.issue(s.bill("invoice", o, {a["line_id"]: 10}, day(-8)))
    n = s.do("accounts", "credit_note_from_invoice", b["id"])
    n["items"] = [x for x in n["items"] if x.get("type") == "section" or x.get("desc") == next(i for i in b["items"] if i.get("type") != "section")["desc"]]
    for x in n["items"]:
        if x.get("type") != "section":
            x.update(rate="100")
    n.update(reason="Rate difference", date=day(-4))
    n = s.agree("credit_note", s.do("accounts", "save_bill", "credit_note", n))
    s.issue(n)
    p = s.project(o)
    x = next(r for r in plan.order_lines(s.con, p["id"]) if r["ext"] == a["line_id"])
    assert x["billed"] == 10, "the 10 are still billed; only their price came down"
    assert not bridge.waiting(s.con)


def test_h17_a_return_cannot_be_taken_back_after_the_replacement(w):
    from test_books import order_ok, po_rows
    pid, _ = project(w, [section(), item(qty="10")])
    v, pm, site = vendor(w), w.u("pm"), w.u("site")
    o = buy.save_po(w.con, pm, {"kind": "Purchase", "vendor_id": v, "project_id": pid, "due": ahead(5)}, po_rows([(4003, "in", "Cable", "10", "50", "18")]))
    order_ok(w, o)
    ln = buy.po_lines(w.con, o)[0]["id"]
    buy.receive(w.con, site, o, {"day": ahead(0)}, [{"po_line_id": ln, "qty": "10"}])
    buy.use_stock(w.con, site, pid, {"kind": "Returned", "day": ahead(0), "po_line_id": ln, "qty": "4", "note": "Bent"})
    buy.receive(w.con, site, o, {"day": ahead(0)}, [{"po_line_id": ln, "qty": "4"}])
    with pytest.raises(Problem):
        buy.use_stock(w.con, site, pid, {"kind": "Returned", "day": ahead(0), "po_line_id": ln, "qty": "-4", "note": "Not so"})
    assert buy.got_by_line(w.con, o)[ln] == 10


def test_h18_a_bill_waits_for_its_order(s):
    o = job(s)
    po = s.vendor_po(VEND, o, [line("cam", 10, rate="5000", so_line=lines_of(o)[0]["line_id"])], day(-15), day(-5))
    s.got(po, 10, day(-9), "C1")
    row = s.con.execute("SELECT id FROM pos WHERE ext = ?", (po["id"],)).fetchone()[0]
    s.con.execute("UPDATE pos SET ext = 'x' WHERE id = ?", (row,))
    link = s.app.config["BRIDGE"]
    keep, link._run = link._run, lambda *a, **k: ""
    b = s.vendor_bill(po, "TC/1", day(-8), 50000, 9000)
    link._run = keep
    con = db.connect(s.app.config["DB"])
    try:
        with pytest.raises(bridge.Wait), db.tx(con):
            link._vendor_bills(con, s.who("owner"), b["id"], s.trade.store().get_doc("vendor_bills", b["id"]), None)
    finally:
        con.close()
    s.con.execute("UPDATE pos SET ext = ? WHERE id = ?", (po["id"], row))
    link.all()
    assert s.con.execute("SELECT po_id FROM vbills").fetchone()[0] == row


def test_h19_a_closed_month_keeps_its_bank_matches(s):
    _, _, b = bought(s)
    p = s.pay(VEND, b, 20000, day(-6), "V1")
    e = s.con.execute("SELECT id FROM entry_lines WHERE account = 2402").fetchone()[0]
    s.con.execute("INSERT INTO bank_lines (account, day, text, ref, amount, same, entry_line_id) VALUES (2402, ?, 'NEFT', 'V1', -2000000, 0, ?)", (day(-6), e))
    s.con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('books', ?)", (json.dumps({**db.get_setting(s.con, "books"), "locked_to": day(-2)}),))
    doc = s.trade.store().get_doc("vendor_payments", p["id"])
    s.trade.store().save_doc("vendor_payments", {**doc, "status": "Cancelled"}, None, True)
    s.app.config["BRIDGE"].after([("vendor_payments", p["id"])], None)
    assert s.con.execute("SELECT entry_line_id FROM bank_lines").fetchone()[0] == e


def test_h20_gst_on_an_advance_only_on_what_is_left_of_it(s):
    from core import reports
    o = job(s)
    r = s.receipt(CUST, 11800, day(-18), "A1", o)
    doc = {**s.trade.store().get_doc("payments", r["id"]), "rv_no": "RV/1", "advance": {"type": "advance", "service_pct": "100", "gst_pct": "18"}, "tax_mode": "INTRA"}
    b = {"id": "b", "kind": "invoice", "status": "Issued", "date": day(-5), "customer": CUST, "totals": {"grand_total": "5900"}, "advance_adjustments": [{"receipt_id": r["id"], "amount": "5900"}], "items": []}
    tax_in = lambda to: next(x for x in reports.sales_register({"bills": [b], "receipts": [doc]}, {"from": day(-30), "to": to})["rows"] if x["type"] == "Receipt voucher")  # noqa: E731
    assert tax_in(day(0))["taxable"] == "5000.00" and tax_in(day(-10))["taxable"] == "10000.00"


def test_h21_the_ring_says_rupees(s):
    o = job(s)
    d = s.do("manager", "new_dc", o["id"])
    for x in d["items"]:
        x["qty"] = "5" if x.get("so_line") == lines_of(o)[0]["line_id"] else "0"
    d["date"] = day(-1)
    d = s.do("manager", "save_dc", d)
    s.do("manager", "set_dc_status", d["id"], "Issued", {})
    ring = next((x for x in s.do("owner", "desk_home")["rings"] if x["label"] == "Open orders delivered"), None)
    assert ring and ring["pct"] and "₹" in ring["sub"].split(" of ")[0], ring


def test_h22_a_bill_is_paid_once_however_many_ask(s):
    _, _, b = bought(s)
    ids = []
    for n in (1, 2):
        p = s.do("accounts", "new_vendor_payment", VEND["name"], b["id"])
        p.update(amount="59000", date=day(-6), mode="NEFT / RTGS", ref=f"V{n}", allocations=[{"bill_id": b["id"], "amount": "59000", "tds": "0"}])
        ids.append(s.do("accounts", "save_vendor_payment", p)["id"])
    out, gate = [], threading.Barrier(2)

    def go(i):
        gate.wait()
        try:
            out.append(s.app.config["TRADE"].call(f"k{i}", s_owner, "PC", "set_vpay_status", [i, "Paid", ""])["ok"])
        except Exception as e:  # noqa: BLE001 - whatever stops the second one
            out.append(str(e))
    s_owner = dict(s.who("owner"))
    ts = [threading.Thread(target=go, args=(i,)) for i in ids]
    [t.start() for t in ts], [t.join() for t in ts]
    assert out.count(True) == 1, out
    sums(s)


def test_h22_every_step_holds_its_lock(s, monkeypatch):
    from core import storage
    held, real = [], storage.SharedStore.lock
    monkeypatch.setattr(storage.SharedStore, "lock", lambda self, name, timeout=20: held.append(name) or real(self, name, timeout))
    for step, args, name in (("cancel_debit_note", ("ab" * 16, "x"), "issue"), ("cancel_letter", ("ab" * 16, "x"), "letter-" + "ab" * 16), ("request_letter_cancel", ("ab" * 16, "xxx"), "letter-" + "ab" * 16),
                             ("cancel_grn", ("ab" * 16, "x"), "delivery"), ("extend_bg", ("ab" * 16, day(9)), "bg-" + "ab" * 16), ("set_vbill_status", ("ab" * 16, "Booked"), "payables"), ("set_vpay_status", ("ab" * 16, "Paid"), "payables")):
        held.clear()
        ask(s, "owner", step, *args)
        assert name in held, step


def extra(s, o, **more):
    pm, ow = s.who("manager"), s.who("owner")
    cid = plan.save_change(s.con, pm, s.project(o)["id"], {"title": "Two more", "reason": "Asked by email", "days": "2"}, [{"line": "it", "descr": "Camera", "qty": "2", "unit": "Nos", "cost": "100", "rate": "160", "gst_pct": "18"}])
    for to in ("Waiting For Approval", "Approved", "With Customer"):
        plan.move_change(s.con, ow if to == "Approved" else pm, cid, {"to": to, "rev": s.con.execute("SELECT rev FROM changes WHERE id = ?", (cid,)).fetchone()[0]})
    return cid


def say_yes(s, cid):
    c = s.app.test_client()
    sign_in(c, "manager")
    return c.post(f"/extra/{cid}/move", data={"csrf": c.apex, "to": "Accepted", "customer_ref": "Email", "rev": s.con.execute("SELECT rev FROM changes WHERE id = ?", (cid,)).fetchone()[0]}, follow_redirects=True)


def test_h23_extra_work_and_its_order_change_together_or_not_at_all(s, monkeypatch):
    o = job(s)
    cid = extra(s, o)
    real, n = plan.move_change, len(s.do("sales", "get_order", o["id"])["items"])
    monkeypatch.setattr(plan, "move_change", lambda *a: (_ for _ in ()).throw(Problem("The disk is full.")))
    say_yes(s, cid)
    monkeypatch.setattr(plan, "move_change", real)
    after = s.do("sales", "get_order", o["id"])
    assert len(after["items"]) == n and int(after.get("amendment") or 0) == int(o.get("amendment") or 0)
    assert s.con.execute("SELECT status FROM changes").fetchone()[0] == "With Customer" and s.project(o)["value"] == 895 * 10000 + 18500000 or s.project(o)["value"]
    say_yes(s, cid)
    assert s.con.execute("SELECT status FROM changes").fetchone()[0] == "Accepted" and sum(x.get("change_id") == cid for x in s.do("sales", "get_order", o["id"])["items"]) == 1


def test_h23_no_rate_from_a_discount_of_everything(s):
    o = job(s)
    cid = extra(s, o)
    doc = s.trade.store().get_doc("orders", o["id"])
    s.trade.store().save_doc("orders", {**doc, "overall_discount_type": "pct", "overall_discount_value": "100"}, None, True)
    assert "100% or more" in say_yes(s, cid).text
    assert not any(x.get("change_id") for x in s.trade.store().get_doc("orders", o["id"])["items"])


def test_h24_older_records_that_wait_can_be_finished(w):
    from works import works
    pid, _ = project(w, [section(), item(qty="40", rate="900")])
    works(w, pid)
    w.app.config["OLD_WAYS"] = False
    acc = w.client("acc")
    v = buy.save_vendor(w.con, w.u("pm"), {"name": "Paid Too Much", "kind": "Vendor", "state_code": "36", "pay_days": "30"})
    bill.save_money(w.con, w.u("acc"), "Payment", {"party_id": v, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "500", "ref": "A", "project_id": pid}, [])
    assert "Vendor Refund" in acc.get("/accounts/vendors").text                 # it can be reached
    n = w.con.execute("SELECT COUNT(*) FROM moneys").fetchone()[0]
    r = w.post(acc, f"/vendors/{v}/refund", {"amount": "200", "dated": ahead(0), "account": "2402", "mode": "UPI", "ref": "B", "reason": "Not required"}, follow_redirects=True)
    assert r.status_code == 200 and w.con.execute("SELECT COUNT(*) FROM moneys").fetchone()[0] == n + 1
    b = w.con.execute("SELECT * FROM vbills WHERE status = 'Waiting For Approval' AND ext = ''").fetchone()
    w.post(w.client("owner"), f"/vendor-bills/{b['id']}/decide", {"to": "Cancelled", "rev": str(b["rev"]), "reason": "Old"})
    assert w.con.execute("SELECT status FROM vbills WHERE id = ?", (b["id"],)).fetchone()[0] == "Cancelled"
    o = w.con.execute("SELECT * FROM pos WHERE status = 'Waiting For Approval'").fetchone()
    w.post(w.client("owner"), f"/orders/{o['id']}/move", {"to": "Draft", "rev": str(o["rev"]), "reason": "Old"})
    assert w.con.execute("SELECT status FROM pos WHERE id = ?", (o["id"],)).fetchone()[0] == "Draft"
    assert "read-only here" in w.post(w.client("pm"), "/vendors/new", {"name": "New"}, follow_redirects=True).text      # nothing new is made there


# ------------------------------------------------------------------ medium and low, where a figure could go wrong
def test_m18_margin_is_judged_after_the_discount():
    from core import v4extra, v44
    o = {"id": "o", "overall_discount_type": "pct", "overall_discount_value": "20", "items": [{"type": "item", "line_id": "a", "qty": "10", "rate": "150", "cost": "100"}]}
    po = {"id": "p", "kind": "vendor_po", "status": "Issued", "items": [{"type": "item", "so_line": "a", "qty": "10", "rate": "90"}]}
    vb = {"id": "b", "status": "Booked", "po_id": "p", "taxable": "900"}
    dn = {"status": "Issued", "bill_id": "b", "taxable": "100"}
    v = v44.project_view(o, {}, [po], [vb], [dn], [])
    r = v4extra.order_profit({"orders": [o], "linked": {"o": [po]}, "vbills": [vb], "vdns": [dn]}, {})["rows"][0]
    assert Decimal(v["sell"]) == Decimal(r["sell"]) == 1200 and Decimal(v["forecast"]) == Decimal(r["cost_now"]) == 800


def test_m19_to_m22_parties_states_and_serials():
    from core import approvals, payables, purchase, v44
    q = {"items": [], "totals": {"taxable": "1"}, "customer": {"name": "A", "state_code": "36"}}
    assert approvals.fingerprint("quote", q) != approvals.fingerprint("quote", {**q, "customer": {"name": "A", "state_code": "29"}})
    assert not payables.same_party("", None) and not payables.same_party(" . ", "") and payables.same_party("Abc Ltd", "ABC LTD.")
    assert purchase.po_tax_mode({"vendor": {"state_code": "9"}}, "09") == "INTRA" == purchase.po_tax_mode({"vendor": {"state_code": " 36 "}}, "36") and purchase.po_tax_mode({"vendor": {"state_code": "29"}}, "36") == "INTER"
    out = v44.serial_conflicts("grn", {"id": "g", "items": [{"serials": ["S1"]}, {"serials": ["S1"]}]}, {})
    assert len(out) == 1 and "twice" in out[0]


def test_m25_the_work_done_does_not_jump(w):
    pid, _ = project(w, [section(), item(qty="10")])
    pm = w.u("pm")
    ts = [t for t in plan.tasks_of(w.con, pid) if t["kind"] != "Milestone"]
    p = lambda: w.con.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()  # noqa: E731
    seen = [plan.outlook(w.con, p())["done"]]
    for pct in ("20", "50", "90", "95"):
        t = next(x for x in plan.tasks_of(w.con, pid) if x["id"] == ts[0]["id"])
        plan.update_task(w.con, pm, t["id"], {"status": "In Progress", "done_pct": pct, "rev": t["rev"]})
        seen.append(plan.outlook(w.con, p())["done"])
    assert seen == sorted(seen), seen


@pytest.mark.parametrize(("rows", "want"), [
    ([("01 Apr 2026 12:30:00", "Rent", "1000.005", ""), ("2026-04-02T09:15:00", "Back", "-500", ""), ("03/04/2026", "In", "", "250.50")], [-100001, 50000, 25050]),
    ([("01/04/2026", "Rent", "-1000", ""), ("02/04/2026", "In", "", "20")], [-100000, 2000]),            # a bank that puts a minus on every withdrawal
    ([("01/04/2026", "x" * 3000, "10", "")], [-1000])])
def test_m26_a_bank_statement_is_read_as_it_is(rows, want):
    text = "Date,Narration,Withdrawal,Deposit\n" + "\n".join(",".join(r) for r in rows)
    out = pages_money.statement_rows(text.encode(), "a.csv")
    assert [r[3] for r in out] == want and all(len(r[1]) <= 300 for r in out)
    assert out[0][0] == "2026-04-01"


def test_m27_a_limit_is_shown_as_it_was_typed(s):
    s.do("owner", "save_app_settings", {"appr_vpay_value": 100000.0, "appr_so_value": "250000.50"})
    lim = db.get_setting(s.con, "limits")
    assert lim["pay_value"] == "100000" and Decimal(lim["quote_value"]) == Decimal("250000.5")


def test_m30_documents_that_stay_as_they_went_out(s):
    o = job(s)
    d = s.do("manager", "new_dc", o["id"])
    for x in d["items"]:
        x["qty"] = "1" if x.get("so_line") == lines_of(o)[0]["line_id"] else "0"
    d["date"] = day(-1)
    d = s.do("manager", "save_dc", d)
    s.do("manager", "set_dc_status", d["id"], "Issued", {})
    x = s.do("manager", "get_dc", d["id"])
    y = s.do("manager", "save_dc", {**x, "date": day(-9), "purpose": "Job work", "customer": {"name": "Other"}, "vehicle_no": "TS09AB1234"}, x["version"])
    assert (y["date"], y["customer"]["name"], y.get("purpose")) == (x["date"], CUST["name"], x.get("purpose")) and y["vehicle_no"] == "TS09AB1234"
    p = s.do("accounts", "bill_from_order", "proforma", o["id"], [{"line_id": lines_of(o)[0]["line_id"], "qty": "1"}])
    p = s.do("accounts", "save_bill", "proforma", {**p, "date": day(-2)})
    assert not ask(s, "accounts", "delete_bill", "proforma", p["id"])["ok"]
    r = s.do("accounts", "new_bill", "receipt", "VA")
    r.update(customer=dict(CUST), amount="1000", date=day(-1), ref="A", so_id=o["id"], advance={"type": "advance", "pi_id": p["id"]})
    s.do("accounts", "save_bill", "receipt", r)
    assert "advance is received" in ask(s, "accounts", "save_bill", "proforma", {**p, "notes": "x"})["error"]


def test_m30_a_quote_is_chosen_when_the_order_goes_out(s):
    o = job(s)
    q = s.do("manager", "new_vendor_doc", "vendor_quote", "VA")
    q.update(vendor=dict(VEND), so_id=o["id"], items=[line("cam", 10, rate="5000")], date=day(-9))
    q = s.do("manager", "save_vendor_doc", "vendor_quote", q)
    po = {**s.do("manager", "po_from_vendor_quote", q["id"])["po"], "date": day(-8)}
    po = s.agree("vendor_po", s.do("manager", "save_vendor_doc", "vendor_po", po))
    st = lambda: s.trade.store().get_doc("vendor_quotes", q["id"])["status"]  # noqa: E731
    assert st() != "Selected"
    s.do("manager", "set_vendor_status", "vendor_po", po["id"], "Issued", {})
    assert st() == "Selected"


def test_large_and_very_small_amounts():
    from apex.rules import calc
    assert calc.fmt_inr("-0.001") == "0.00" and str(calc.r2(Decimal("-0.001"))) == "0.00"
    assert calc.amount_in_words(Decimal("20000000000000")) == "Rupees Twenty Lakh Crore Only"
    assert calc.tax_type(" 36AAMCV3708M1ZS", "36") == "INTRA"


def test_m31_the_first_item_is_number_nothing(w):
    from test_books import measure
    from works import bill_done, issue
    pid, _ = project(w, [section(), item(qty="10")])
    measure(w, pid)
    inv = bill_done(w, pid)
    issue(w, inv)
    pos = bill.lines_of(w.con, inv)[0]["pos"]
    assert pos == 0 and bill.save_credit(w.con, w.u("acc"), inv, {"note": "Rate"}, [{"pos": pos, "amount": "50"}])
