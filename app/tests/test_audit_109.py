# ruff: noqa: F811 - s is a fixture of test_trade.py
"""The two independent audits of the 1.0.9 design (26 December 2026). A = the first report, F = the second. Each test names the point it is for."""
from datetime import date

import pytest
from test_review_103_money import bought, debit, taxed, vend
from test_review_money import ask
from test_trade import CUST, VEND, call, day, job, s, sign_in, sums, total  # noqa: F401 - s is a fixture

from apex import advance, books, bridge, db, plan, tax
from apex.db import Problem
from apex.practice import line, lines_of

GST = (1411, 1412, 1413)


def out(s):
    return [-total(s, a) for a in GST]


def rent(s, amount=118000, pct="100", order=None, dated=-10, kind="advance", **more):
    r = s.do("accounts", "new_bill", "receipt", "VA")
    r.update(customer=dict(CUST), amount=str(amount), date=day(dated), ref=f"UTR{amount}{dated}", so_id=order["id"] if order else "", allocations=[], **more)
    r["advance"] = {"type": kind, "service_pct": pct, "gst_pct": "18", "sac": "9954"}
    return s.do("accounts", "save_bill", "receipt", r)


# ------------------------------------------------------------------ A8, F05: GST on advances for services
def test_f05_an_advance_for_services_is_taxed_once(s):
    o = job(s)
    r = rent(s, order=o)
    assert r["rv_no"].startswith("VA/RV/") and r["doc_no"] != r["rv_no"]
    assert out(s) == [900000, 900000, 0] and total(s, advance.PAID) == 1800000 and total(s, 1401) == -11800000
    g = books.gst_report(s.con, day(-30), day(0))
    assert g["adv"] == [10000000, 900000, 900000, 0] and g["adv_back"] == [0, 0, 0, 0]
    # half of it goes on a tax invoice: the invoice carries its full GST, and the tax of the half is taken back
    cam = lines_of(o)[0]["line_id"]
    b = s.bill("invoice", o, {cam: 10}, day(-5), advance_adjustments=[{"receipt_id": r["id"], "receipt_no": r["doc_no"], "amount": "59000"}])
    tax_ = int(float(b["totals"]["total_tax"]) * 100)
    s.issue(b)
    assert total(s, advance.PAID) == 900000 and sum(out(s)) == tax_ + 900000
    sums(s)
    s.do("owner", "cancel_bill", "invoice", b["id"], "Wrong rate")
    assert total(s, advance.PAID) == 1800000 and sum(out(s)) == 1800000
    s.do("owner", "cancel_bill", "receipt", r["id"], "Entered twice")
    assert total(s, advance.PAID) == 0 and out(s) == [0, 0, 0]
    sums(s)


def test_f05_the_last_use_takes_the_last_paisa(s):
    o = job(s)
    r = rent(s, "1000.01", order=o)
    cam = lines_of(o)[0]["line_id"]
    for n, x in enumerate(("333.33", "333.34", "333.34")):
        s.issue(s.bill("invoice", o, {cam: 1}, day(-6 + n), advance_adjustments=[{"receipt_id": r["id"], "receipt_no": r["doc_no"], "amount": x}]))
    assert total(s, advance.PAID) == 0
    sums(s)


def test_f05_goods_and_the_part_for_services(s):
    o = job(s)
    g = rent(s, 50000, "0", o)
    assert not g["rv_no"] and out(s) == [0, 0, 0]
    r = rent(s, 100000, "40", o, dated=-9)
    assert r["rv_no"] and sum(out(s)) == total(s, advance.PAID) == 2 * 305085
    for bad in ("-5", "120", "x"):
        with pytest.raises(Exception, match="0 to 100"):
            rent(s, 100, bad, o)


def test_f05_a_voucher_does_not_change(s):
    o = job(s)
    r = rent(s, order=o)
    d = s.do("accounts", "get_bill", "receipt", r["id"])
    d["notes"] = "Bank advice seen"
    d = s.do("accounts", "save_bill", "receipt", d)
    for f, v in (("amount", "90000"), ("date", day(-9))):
        x = ask(s, "accounts", "save_bill", "receipt", {**d, f: v})
        assert not x["ok"] and "receipt voucher" in x["error"]
    x = ask(s, "accounts", "save_bill", "receipt", {**d, "advance": {**d["advance"], "service_pct": "10"}})
    assert not x["ok"] and "receipt voucher" in x["error"]
    p = s.do("accounts", "export_bill_pdf", "receipt", r["id"], False, True)["path"]
    from pypdf import PdfReader
    t = PdfReader(p).pages[0].extract_text()
    assert "Receipt voucher" in t and r["rv_no"] in t and "9,000.00" in t


def test_f05_a_refund_takes_its_tax_back(s):
    from apex import bill
    o = job(s)
    rent(s, 118000, order=o)
    pid = s.project(o)["id"]
    limits = db.get_setting(s.con, "limits")
    with db.tx(s.con):
        db.put_setting(s.con, s.who("owner"), "limits", {**limits, "pay_value": "99999999"})
    f = {"dated": day(-2), "account": "2402", "mode": "Bank transfer", "ref": "R1", "reason": "Order reduced"}
    bill.refund(s.con, s.who("accounts"), pid, {**f, "amount": "59000"})
    assert total(s, advance.PAID) == 900000 and out(s) == [450000, 450000, 0]
    bill.refund(s.con, s.who("accounts"), pid, {**f, "amount": "59000", "ref": "R2"})
    assert total(s, advance.PAID) == 0 and out(s) == [0, 0, 0] and total(s, 1401) == 0


def test_f05_recovery_in_an_ra_bill(s):
    o = job(s)
    rent(s, 118000, order=o, kind="mobilisation", dated=-12)
    L = lines_of(o)
    b = s.bill("ra_bill", o, {L[0]["line_id"]: 5}, day(-5), retention_pct="5", recovery_override="11800")
    b = s.issue(b)
    assert b["abstract"]["recovery"] == "11800.00"
    assert total(s, advance.PAID) == 1800000 - 180000
    assert sum(out(s)) == int(float(b["abstract"]["gst"]) * 100) + 1620000
    sums(s)


# ------------------------------------------------------------------ A2, F07, F14: TDS once
def test_a2_tds_on_an_ra_bill_is_recorded_once(s):
    o = job(s)
    b = s.issue(s.bill("ra_bill", o, {lines_of(o)[0]["line_id"]: 5}, day(-9), retention_pct="5", tds_it_pct="2", tds_gst_pct="2"))
    a = b["abstract"]
    held = total(s, 2517), total(s, 2516)
    assert held == (int(float(a["tds_it"]) * 100), int(float(a["tds_gst"]) * 100)) and all(held)
    net = float(a["net_payable"])
    r = s.do("accounts", "new_bill", "receipt", "VA")
    r.update(customer=dict(CUST), amount=str(net - 100), date=day(-3), ref="U1", allocations=[{"doc_id": b["id"], "amount": str(net - 100), "tds": "100"}])
    x = ask(s, "accounts", "save_bill", "receipt", r)
    assert not x["ok"] and "already recorded on this RA bill" in x["error"]
    s.receipt(CUST, net, day(-3), "U1", o, [(b, net, "")])
    assert (total(s, 2517), total(s, 2516)) == held and total(s, 2301) == 0
    sums(s)


def test_f14_cash_and_tds_clear_a_bill_together(s):
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 1}, day(-9)))
    g = float(b["totals"]["grand_total"])
    s.receipt(CUST, g - 100, day(-3), "U1", o, [(b, g - 100, "100")])
    assert total(s, 2301) == 0 and total(s, 2517) == 10000 and total(s, 1401) == 0


# ------------------------------------------------------------------ A3: credit on reverse charge
def test_a3_credit_on_reverse_charge_waits_for_the_payment(s):
    bought(s, "FIRST")
    taxed(s, rcm_pct="18")
    o = job(s)
    po = s.vendor_po(VEND, o, [line("cam", 10, rate="5000", so_line=lines_of(o)[0]["line_id"])], day(-15), day(-5))
    s.got(po, 10, day(-9), "C2")
    b = s.vendor_bill(po, "RC/1", day(-8), 50000, 0)
    rcm = lambda: ([total(s, a) for a in books.IN], [total(s, a) for a in books.RCM], [total(s, a) for a in books.RCM_WAIT])  # noqa: E731
    assert rcm() == ([0, 0, 0], [-450000, -450000, 0], [450000, 450000, 0])
    assert books.gst_report(s.con, day(-30), day(0))["credit"] == [0, 0, 0]
    debit(s, b)                                                   # a debit note takes the same share back
    assert rcm() == ([0, 0, 0], [-405000, -405000, 0], [405000, 405000, 0])
    pay = {"dated": day(-1), "note": "GST challan"}
    e = books.journal(s.con, s.who("accounts"), pay, [{"account": str(a), "line": "hq", "dr": d, "cr": c, "project_id": ""} for a, d, c in ((1414, "4050", ""), (1415, "4050", ""), (2515, "", "8100"))])
    assert rcm() == ([405000, 405000, 0], [0, 0, 0], [0, 0, 0])
    assert books.gst_report(s.con, day(-30), day(0))["credit"] == [405000, 405000, 0]
    with db.tx(s.con):
        books._undo(s.con, s.who("owner"), e, day(0), "Challan returned")
    assert rcm() == ([0, 0, 0], [-405000, -405000, 0], [405000, 405000, 0])
    assert s.con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines").fetchone()[0] == 0


# ------------------------------------------------------------------ A4: our own supply under reverse charge
def test_a4_a_supply_under_reverse_charge_charges_no_gst(s):
    from core import billing
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 2}, day(-9), reverse_charge="Yes"))
    assert b["totals"]["grand_total"] == b["totals"]["taxable"] and b["totals"]["total_tax"] in ("0", "0.00")
    assert out(s) == [0, 0, 0] and total(s, 2301) == int(float(b["totals"]["taxable"]) * 100)
    assert all(r["tax"] == "0.00" for r in billing.hsn_summary(b, "INTRA"))
    g = books.gst_report(s.con, day(-30), day(0))
    assert g["out"] == [0, 0, 0, 0] and g["by_customer"] == total(s, 2301) and not any(t["cgst"] for *_, tb in g["b2b"] for t in tb) and not any(x[1] for x in g["b2c"].values())
    cn = s.do("accounts", "credit_note_from_invoice", b["id"])
    assert cn["reverse_charge"] == "Yes"
    p = s.do("accounts", "export_bill_pdf", "invoice", b["id"], False)["path"]
    from pypdf import PdfReader
    assert "payable by the recipient" in " ".join(PdfReader(p).pages[0].extract_text().split())
    sums(s)


# ------------------------------------------------------------------ F02: the bill against the goods received
def test_f02_a_bill_is_matched_to_what_was_accepted(s):
    o = job(s)
    po = s.vendor_po(VEND, o, [line("cam", 100, rate="100", so_line="")], day(-15), day(-5))
    s.got(po, 10, day(-9), "C1")
    b = s.do("accounts", "new_vendor_bill", po["id"])
    b.update(inv_no="T1", inv_date=day(-8), date=day(-8), taxable="10000", gst="1800")
    b = s.do("accounts", "save_vendor_bill", b)
    assert b["approval"]["state"] != "approved" and "Goods accepted" in str(b["approval"])
    s.vendor_bill(po, "T2", day(-8), 1000, 180)
    b = s.do("accounts", "new_vendor_bill", po["id"])
    b.update(inv_no="T3", inv_date=day(-8), date=day(-8), taxable="1000", gst="180")
    assert "Goods accepted" in str(s.do("accounts", "save_vendor_bill", b)["approval"]), "the same receipt is not billed twice"


# ------------------------------------------------------------------ F11, F12, F13
def test_f12_a_measurement_does_not_fall_below_what_is_billed(s):
    from werkzeug.datastructures import MultiDict
    o = job(s)
    pid = s.project(o)["id"]
    L = plan.order_lines(s.con, pid)[0]
    put = lambda q: plan.measure(s.con, s.who("site"), pid, MultiDict([("day", day(-3)), ("order_line_id", str(L["id"])), ("qty", str(q)), ("place", "")]))  # noqa: E731
    put(6)
    s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 5}, day(-2)))
    with pytest.raises(Problem, match="already billed"):
        put(-2)
    put(-1)


def test_f13_retention_is_claimed_after_all_the_work_is_billed(s):
    o = job(s)
    L = lines_of(o)
    s.issue(s.bill("ra_bill", o, {x["line_id"]: x["qty"] for x in L}, day(-9), retention_pct="5"))
    held = total(s, 2302)
    gst = out(s)
    assert held > 0
    x = ask(s, "accounts", "bill_from_order", "ra_bill", o["id"])
    b = x["data"]
    b.update(date=day(-2))
    b = s.do("accounts", "save_bill", "ra_bill", b)
    assert not ask(s, "accounts", "issue_bill", "ra_bill", b["id"], {"date": day(-2)})["ok"], "a nil bill that claims nothing"
    b = s.do("accounts", "save_bill", "ra_bill", {**b, "final_bill": True})
    b = s.issue(b)
    assert float(b["abstract"]["net_payable"]) * 100 == held and out(s) == gst
    assert total(s, 2302) == 0
    sums(s)


# ------------------------------------------------------------------ F19, F24, GSTIN, TDS rules
def test_f19_an_eway_bill_is_needed_above_the_limit():
    from core import v43
    on = {"eway_on": True, "eway_limit": "50000"}
    assert v43.eway_block({"total_value": "50000"}, on) is None and "above" in v43.eway_block({"total_value": "50000.01"}, on)


def test_f24_an_order_in_use_is_not_cancelled(s):
    o = job(s)
    r = s.receipt(CUST, 5000, day(-9), "U9", o)
    x = ask(s, "owner", "set_order_status", o["id"], "Cancelled", "Customer withdrew")
    assert not x["ok"] and r["doc_no"] in x["error"]
    s.do("owner", "cancel_bill", "receipt", r["id"], "Returned")
    assert ask(s, "owner", "set_order_status", o["id"], "Cancelled", "Customer withdrew")["ok"]


def test_a_gstin_is_checked_on_every_document(s):
    bad = "36AAMCV3708M1ZX"
    o = s.do("sales", "new_order", "VA")
    o.update(customer={**CUST, "gstin": bad}, items=[line("cam", 1)], date=day(0), sline="it", subject="X", delivery_date=day(5))
    assert "GSTIN" in ask(s, "sales", "save_order", o)["error"]
    d = s.do("manager", "new_vendor_doc", "vendor_po", "VA")
    d.update(vendor={**VEND, "gstin": bad}, items=[line("cam", 1)])
    assert "GSTIN" in ask(s, "manager", "save_vendor_doc", "vendor_po", d)["error"]
    b = s.do("accounts", "new_vendor_bill", None)
    b.update(vendor={"name": "X", "gstin": bad}, inv_no="1", inv_date=day(0), taxable="1", gst="0", cost_account="4001", sline="it")
    assert "GSTIN" in ask(s, "accounts", "save_vendor_bill", b)["error"]


def test_a11_goods_tds_and_pan(s):
    bought(s, "BIG")
    v = vend(s)
    s.con.execute("UPDATE vbills SET taxable = 600000000")
    taxed(s, tds_kind="Goods", tds_pct="0.1")
    assert tax.tds_of(s.con, vend(s), date.today().isoformat())["due"] == 0, "only a buyer above ₹10 crore deducts on goods"
    with db.tx(s.con):
        db.put_setting(s.con, s.who("owner"), "tax", {"goods_tds": True})
    assert tax.tds_of(s.con, vend(s), date.today().isoformat())["due"] == 100000
    assert tax.pan_of(vend(s)) == v["gstin"][2:12]
    with pytest.raises(Problem, match="PAN"):
        taxed(s, pan="123")


# ------------------------------------------------------------------ rights
def test_a10_only_the_owner_makes_an_admin(s):
    c = s.app.test_client()
    sign_in(c, "admin")
    import re
    t = re.search(r'name="csrf" value="([^"]+)"', c.get("/users/new").text)[1]
    r = c.post("/users/new", data={"csrf": t, "username": "second", "name": "Second Admin", "role": "Admin", "password": "a long enough one"})
    assert r.status_code == 400 and "Only an Owner can add an Admin" in r.text
    uid = s.who("sales")["id"]
    r = c.post(f"/users/{uid}", data={"csrf": t, "do": "save", "name": "Practice Sales", "role": "Admin"})
    assert "Only an Owner can make someone an Admin" in r.text


@pytest.mark.parametrize("who, open_", [("site", set()), ("sales", set()), ("manager", set()), ("accounts", {"save_app_settings"})])
def test_a10_steps_open_to_every_role_check_inside(s, who, open_):
    """The audit saw 'Signed in' beside these steps. Each one checks the role itself."""
    c = s.app.test_client()
    sign_in(c, who)
    for name, args in (("approve_doc", ("vendor_payment", "x")), ("reject_doc", ("vendor_payment", "x", "No good")), ("save_app_settings", ({"min_margin_pct": 1},)), ("save_statutory_settings", ({"eway_limit": "1"},)), ("set_period_lock", (day(0), "x"))):
        r = call(c, name, *args)
        if name in open_ or who == "accounts" and name in ("save_statutory_settings", "set_period_lock"):
            continue
        assert not r["ok"], (who, name)
    if who == "accounts":
        assert (s.trade.store().read_setting("app", {}) or {}).get("min_margin_pct") != 1


def test_other_sessions_are_signed_out(s):
    import re
    a, b = s.app.test_client(), s.app.test_client()
    sign_in(a, "owner"), sign_in(b, "owner")
    t = re.search(r'name="csrf" value="([^"]+)"', a.get("/password").text)[1]
    assert a.post("/password/others", data={"csrf": t}).status_code == 302
    assert a.get("/system").status_code == 200 and b.get("/system").status_code != 200


def test_dso_uses_gst_inclusive_billing(s):
    o = job(s)
    s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 10}, day(-9)))
    from core import insight
    rows = insight.measures({"quotes": [], "orders": [], "receipts": [], "bills": s.trade.store().load_docs("invoices", None)[0]})["rows"]
    assert next(r for r in rows if r["key"] == "dso")["median"] == 90.0, "nothing is received: 90 days of billing are outstanding"


def test_f01_posting_again_adds_nothing(s):
    o = job(s)
    rent(s, order=o)
    s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 1}, day(-5)))
    n = s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    s.con.execute("UPDATE mirror SET ver = ''")
    s.app.config["BRIDGE"].all()
    assert s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == n and not bridge.waiting(s.con)


def test_f26_self_approval_is_in_the_monthly_list():
    from core import insight
    o = {"id": "o1", "doc_no": "SO/1", "approval_log": [{"action": "self-approved", "by": "Owner", "at": "2026-12-05T10:00:00", "note": "Only approver"}]}
    rows = insight.monthly({"bills": [], "orders": [o], "pos": []}, "2026-12")
    assert [(r["what"], r["detail"]) for r in rows] == [("Approved by its own preparer", "Only approver")]


def test_f05_another_state_and_a_refund_that_is_reversed(s):
    from apex import bill
    away = {**CUST, "name": "Bengaluru Labs", "gstin": "", "state_code": "29"}
    o = job(s, **{k: away[k] for k in ("name", "gstin", "state_code")})
    r = s.do("accounts", "new_bill", "receipt", "VA")
    r.update(customer=away, amount="118000", date=day(-9), ref="U", so_id=o["id"], allocations=[], advance={"type": "advance", "service_pct": "100", "gst_pct": "18"})
    r = s.do("accounts", "save_bill", "receipt", r)
    assert out(s) == [0, 0, 1800000]
    with db.tx(s.con):
        db.put_setting(s.con, s.who("owner"), "limits", {**db.get_setting(s.con, "limits"), "pay_value": "99999999"})
    pid = s.project(o)["id"]
    mid, _ = bill.refund(s.con, s.who("accounts"), pid, {"dated": day(-2), "account": "2402", "mode": "Bank transfer", "ref": "R1", "reason": "Reduced", "amount": "35400"})
    assert out(s) == [0, 0, 1260000]
    m = s.con.execute("SELECT * FROM moneys WHERE id = ?", (mid,)).fetchone()
    bill.decide_money(s.con, s.who("owner"), mid, {"to": "Reversed", "rev": m["rev"], "reason": "Returned by bank"})
    assert out(s) == [0, 0, 1800000] and total(s, advance.PAID) == 1800000
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 10}, day(-1), advance_adjustments=[{"receipt_id": r["id"], "receipt_no": r["doc_no"], "amount": "35400"}]))
    assert out(s)[2] == int(float(b["totals"]["total_tax"]) * 100) + 1260000 and out(s)[:2] == [0, 0]
    sums(s)
