# ruff: noqa: F811 - s and w are fixtures
"""The points of the outside review of 1.4.5 (docs/REVIEW-1.4.5.md), other than those about records in OneDrive, which are in test_shared.py."""
import json
from datetime import date, timedelta
from decimal import Decimal

import pytest
from conftest import ahead, good_lines, item, section
from test_books import ONE, project, vendor
from test_print_129 import challan
from test_project_types import start
from test_review_1210 import request
from test_subcon import ra, work
from test_trade import CUST, VEND, day, job, lines_of, s, sign_in, sums, total  # noqa: F401 - s is a fixture
from works import bill_done, issue, measure, po_rows

from apex import bill, books, buy, db, expense, plan, tax
from apex.db import Problem
from apex.rules import importer
from apex.rules.calc import compute

from core import billing, inspection, masters  # noqa: E402, I001 - trade/ is on the path once apex is imported
from core.storage import StorageError  # noqa: E402

RAMA, RIMA = "\u0c30\u0c3e\u0c2e \u0c1f\u0c4d\u0c30\u0c47\u0c21\u0c30\u0c4d\u0c38\u0c4d", "\u0c30\u0c40\u0c2e \u0c1f\u0c4d\u0c30\u0c47\u0c21\u0c30\u0c4d\u0c38\u0c4d"      # two names in Telugu that differ in a vowel sign


# ------------------------------------------------------------------ High
def paid_bill(w, amount="100000"):
    v, acc = vendor(w, gstin="36AAMCV3708M1ZS"), w.u("acc")
    w.con.execute("UPDATE vendors SET tds_kind = 'Contractors', tds_pct = '1' WHERE id = ?", (v,))
    b, _ = buy.save_bill(w.con, acc, {"vendor_id": v, "bill_no": "7", "bill_date": ahead(0)}, po_rows([(4003, "in", "Board", "1", amount, "18")]))
    if ONE(w, "vbills", b)["status"] != "Posted":
        buy.decide_bill(w.con, w.u("owner"), b, {"to": "Posted", "rev": ONE(w, "vbills", b)["rev"]})
    due = -sum(buy.owed(w.con, "vbill", b, buy.PAYABLES).values())
    m, wait = bill.save_money(w.con, acc, "Payment", {"party_id": v, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": f"{due / 100:.2f}", "ref": "Q"}, [("vbill", b, f"{due / 100:.2f}")])
    if wait:
        bill.decide_money(w.con, w.u("owner"), m, {"to": "Posted", "rev": 1})
    return v, b


def test_h1_a_credit_note_on_a_paid_bill_lowers_the_value_for_tds(w):
    v, b = paid_bill(w)
    of = lambda: tax.tds_of(w.con, ONE(w, "vendors", v), ahead(0))  # noqa: E731
    assert of()["billed"] == 10000000
    buy.credit_bill(w.con, w.u("acc"), b, {"note_no": "CN1", "reason": "short", "amount": "40000", "rev": ONE(w, "vbills", b)["rev"]})
    assert bill.advance_left(w.con, "Payment", v) == 4720000
    assert of()["billed"] == 6000000, "the note is off the bill, and is no payment in advance"
    # a true advance still counts whole, also after part of what the note left is used
    m, wait = bill.save_money(w.con, w.u("acc"), "Payment", {"party_id": v, "project_id": project(w)[0], "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "10000", "ref": "A"}, [])
    if wait:
        bill.decide_money(w.con, w.u("owner"), m, {"to": "Posted", "rev": 1})
    assert of()["billed"] == 7000000
    bill.vendor_refund(w.con, w.u("acc"), v, {"dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "47200", "ref": "R", "reason": "Returned"})
    assert of()["billed"] == 7000000, "the vendor paid back what the note left"


def test_h2_names_in_another_script_are_different_names(s):
    assert masters.customer_key("Sri Rama Traders Pvt. Ltd.") == "sri rama traders" and masters.norm("A-B/c") == masters.words("A-B/c") == "a b c"
    assert "" != masters.customer_key(RAMA) != masters.customer_key(RIMA) and masters.customer_key(RAMA) == masters.customer_key(f"  {RAMA} Pvt Ltd")
    assert masters.product_key({"desc": RAMA}) != masters.product_key({"desc": RIMA})
    assert billing.party_name_key(RAMA) != billing.party_name_key(RIMA) and billing.party_name_key("M/s. ABC & Co") == billing.party_name_key("m/s abc and co")
    a = s.order({**CUST, "name": RAMA}, "One", "it", [{"type": "item", "desc": "x", "qty": "1", "rate": "10", "gst_pct": "18", "unit": "Nos"}], day(-9), day(30), "P1")
    b = s.order({**CUST, "name": RIMA}, "Two", "it", [{"type": "item", "desc": "x", "qty": "1", "rate": "10", "gst_pct": "18", "unit": "Nos"}], day(-9), day(30), "P2")
    assert s.project(a)["customer_id"] != s.project(b)["customer_id"]
    for name in (RAMA, RIMA):
        s.do("owner", "save_master", "customer", {"name": name, "state_code": "36"})
    assert {r["name"] for r in s.con.execute("SELECT name FROM customers")} >= {RAMA, RIMA}
    one = next(r for r in s.trade.store().load_docs("masters/customers", None)[0] if r["name"] == RAMA)
    s.do("owner", "save_master", "customer", {**one, "name": "Rama Traders"})
    now = s.trade.store()
    assert now.name_now("customer", RAMA) == "Rama Traders" and now.name_now("customer", RIMA) == RIMA


def test_h2_a_customer_kept_under_the_short_key_is_still_found(s):
    o = s.order({**CUST, "name": f"{RAMA} Works"}, "One", "it", [{"type": "item", "desc": "x", "qty": "1", "rate": "10", "gst_pct": "18", "unit": "Nos"}], day(-9), day(30), "P1")
    cid = s.project(o)["customer_id"]
    s.con.execute("UPDATE customers SET ext = 'n:works' WHERE id = ?", (cid,))      # as 1.4.5 kept it
    b = s.order({**CUST, "name": f"{RAMA} Works"}, "Two", "it", [{"type": "item", "desc": "x", "qty": "1", "rate": "10", "gst_pct": "18", "unit": "Nos"}], day(-9), day(30), "P2")
    assert s.project(b)["customer_id"] == cid and s.con.execute("SELECT ext FROM customers WHERE id = ?", (cid,)).fetchone()[0] == "n:" + masters.customer_key(f"{RAMA} Works")


def test_h3_a_bill_with_released_retention_cannot_be_cancelled(s):
    """Not a fault: Purchase refuses it, and says what to do first."""
    wo = work(s)
    s.got(wo, 4, day(-8), "MB-1")
    b = ra(s, wo, "RA/1")
    s.do("accounts", "release_retention", b["id"], "150", day(-1), "First half")
    with pytest.raises(StorageError, match="Cancel the release first"):
        s.do("accounts", "set_vbill_status", b["id"], "Cancelled", "Wrong bill")
    s.do("accounts", "cancel_retention_release", b["id"])
    s.do("accounts", "set_vbill_status", b["id"], "Cancelled", "Wrong bill")
    assert total(s, 1403) == 0
    sums(s)


# ------------------------------------------------------------------ Medium
@pytest.mark.parametrize("state, rate, where", [("36", "100", "b2c"), ("29", "100", "b2c"), ("29", "20000", "large"), ("36", "20000", "b2c")])
def test_m1_a_credit_note_to_an_unregistered_customer(w, state, rate, where):
    pid, _ = project(w, [section(), item(qty="10", rate=rate, cost="70")], state=state)
    measure(w, pid, 1)
    v = bill_done(w, pid, pos=state)
    issue(w, v)
    issue(w, bill.save_credit(w.con, w.u("acc"), v, {"note": "x"}, [{"pos": "0", "qty": "4"}]))
    g, one = books.gst_report(w.con, ahead(-40), ahead(0)), int(rate) * 100
    if where == "b2c":
        assert not g["notes"] and not g["b2cl"] and [x[0] for x in g["b2c"].values()] == [6 * one]
        assert sum(sum(x[1:]) for x in g["b2c"].values()) == sum(g["out"][1:])
    else:
        assert len(g["notes"]) == len(g["b2cl"]) == 1 and not g["b2c"], "listed one by one"
    c = w.client("acc")
    page = c.get(f"/accounts/gst?from={ahead(-5)}&to={ahead(0)}").get_data(as_text=True)
    assert ("above Rs 1,00,000" in page) == (where == "large")


def test_m1_a_registered_customer_has_the_note_by_itself(w):
    pid, _ = project(w, [section(), item(qty="10", rate="100", cost="70")], gstin="36AABCU9603R1ZO")
    measure(w, pid, 1)
    v = bill_done(w, pid)
    issue(w, v)
    issue(w, bill.save_credit(w.con, w.u("acc"), v, {"note": "x"}, [{"pos": "0", "qty": "4"}]))
    g = books.gst_report(w.con, ahead(-40), ahead(0))
    assert len(g["b2b"]) == len(g["notes"]) == 1 and not g["b2c"] and not g["b2cl"]


def test_m2_an_advance_that_is_being_refunded_is_not_used_on_a_bill(w):
    pid, cid = project(w, [section(), item(qty="1000", rate="1000", cost="700")])
    acc = w.u("acc")
    bill.save_money(w.con, acc, "Receipt", {"party_id": cid, "project_id": pid, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "250000", "ref": "A"}, [])
    measure(w, pid)
    first = bill_done(w, pid, advance="100000")
    m, wait = bill.refund(w.con, acc, pid, {"dated": ahead(0), "account": "2402", "mode": "UPI", "ref": "B", "reason": "Work reduced", "amount": "250000"})
    assert wait
    with pytest.raises(Problem, match="exceeds the advance held"):
        bill_done(w, pid, advance="1")
    with pytest.raises(Problem, match="exceeds the advance held"):
        issue(w, first)
    bill.decide_money(w.con, w.u("owner"), m, {"to": "Reversed", "reason": "x", "rev": 1})
    issue(w, first)


def test_m3_the_number_of_a_bill_is_the_same_in_small_letters(w):
    """Not a fault: the column itself does not tell capitals from small letters."""
    v = vendor(w)
    rows = po_rows([(4003, "in", "Board", "1", "100", "18")])
    buy.save_bill(w.con, w.u("acc"), {"vendor_id": v, "bill_no": "INV-1a", "bill_date": ahead(0)}, rows)
    with pytest.raises(Problem, match="already"):
        buy.save_bill(w.con, w.u("acc"), {"vendor_id": v, "bill_no": "inv-1A", "bill_date": ahead(0)}, rows)


def test_m4_a_project_with_a_vendor_bill_to_approve_does_not_close(w):
    pid, _ = project(w, good_lines())
    b, why = buy.save_bill(w.con, w.u("acc"), {"vendor_id": vendor(w), "project_id": pid, "bill_no": "1", "bill_date": ahead(0)}, po_rows([(4003, "in", "Board", "1", "500000", "18")]))
    said = lambda: plan.before_close(w.con, ONE(w, "projects", pid))  # noqa: E731
    assert why and "1 vendor bill is pending approval" in said()
    buy.decide_bill(w.con, w.u("owner"), b, {"to": "Posted", "rev": ONE(w, "vbills", b)["rev"]})
    assert not any("vendor bill" in x for x in said())


@pytest.mark.parametrize("cell, rate", [("NA", "18"), ("TBD", "18"), ("-", "18"), ("Exempt", "0"), ("Nil", "0"), ("5", "5"), ("", "18")])
def test_m6_words_in_the_gst_column(cell, rate):
    r = importer.build_items(importer._from_text_rows([["Description", "Qty", "Rate", "GST %"], ["Camera", "2", "100", cell], ["Rack", "1", "50", "28"]]), 0, ["desc", "qty", "rate", "gst_pct"])
    assert Decimal(str(r["items"][0]["gst_pct"])) == Decimal(rate)
    assert any("not a rate" in f["msg"] for f in r["flags"]) == (cell not in ("5", "", "-"))
    alone = importer.build_items(importer._from_text_rows([["Description", "Amount", "GST %"], ["Camera", "100", cell]]), 0, ["desc", "amount", "gst_pct"])
    assert Decimal(str(alone["items"][0]["gst_pct"])) == Decimal(rate)


def test_m7_a_row_in_two_groups_counts_once():
    p = importer._from_text_rows([["Description", "Qty", "Rate"], ["A", "1", "100"], ["B", "1", "10"], ["C", "1", "1"], ["D", "1", "5"]])
    for groups in ([[1, 2], [2, 3]], [[1, 2], [2, 3, 4]], [[1, 2, 3], [1, 2, 3]]):
        r = importer.build_items(p, 0, ["desc", "qty", "rate"], {"merges": groups})
        assert Decimal(compute({"items": r["items"]})["subtotal"]) == 116, groups


def test_m8_a_comment_is_shown_only_to_those_who_may_open_its_page(w):
    pid, cid = project(w, good_lines())
    m, _ = bill.save_money(w.con, w.u("acc"), "Receipt", {"party_id": cid, "project_id": pid, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "100", "ref": "A"}, [])
    owner = w.u("owner")
    plan.comment(w.con, w.u("acc"), "money", m, {"text": "Bank details of the partner", "for_id": str(owner["id"])}, "books.view")
    plan.comment(w.con, w.u("acc"), "project", pid, {"text": "Look at the plan", "for_id": str(owner["id"])})
    see = lambda who: w.client(who).get(f"/workspace?who={owner['id']}").get_data(as_text=True)  # noqa: E731
    assert "Look at the plan" in see("pm") and "Bank details of the partner" not in see("pm")
    assert "Bank details of the partner" in see("owner") and "Bank details of the partner" in see("admin")


def test_m9_an_order_with_no_value_left_is_not_changed(s):
    """Not a fault: the amendment is only worked out before the check. It is saved after."""
    o = job(s)
    was = s.trade.store().get_doc("orders", o["id"])
    s.do("sales", "amend_order", o["id"])
    assert s.trade.store().get_doc("orders", o["id"]) == was


# ------------------------------------------------------------------ Low
def test_l01_one_paisa_of_gst_is_not_reverse_charge(s):
    b = s.do("accounts", "new_vendor_bill")
    b.update(vendor=dict(VEND), inv_no="P1", inv_date=day(-3), date=day(-3), taxable="0.06", gst="0.01", sline="it", cost_account="4001")
    s.con.execute("INSERT INTO vendors (name, kind, state_code, rcm_pct, ext, created_at) VALUES (?, 'Vendor', '36', '18', ?, ?)", (VEND["name"], "n:" + masters.customer_key(VEND["name"]), db.now()))
    b = s.do("accounts", "save_vendor_bill", b)
    s.agree("vendor_bill", b)
    s.do("accounts", "set_vbill_status", b["id"], "Booked", "")
    r = s.con.execute("SELECT * FROM vbills WHERE ext = ?", (b["id"],)).fetchone()
    assert r["reverse_charge"] == 0 and r["total"] == 7


def test_l02_a_customer_that_was_never_copied_and_is_gone(s):
    s.app.config["BRIDGE"].after([("masters/customers", "0" * 12)], s.who("owner")["id"])
    assert not s.con.execute("SELECT problem FROM mirror WHERE problem <> ''").fetchall()


def test_l05_an_item_without_a_result_keeps_none_from_before(s):
    dc = challan(s, job(s))
    m = request(s, dc)
    m["items"] = [{**m["items"][0], "result": "Accepted", "remarks": "old"} for _ in range(2)]
    said = inspection.apply_result(m, {"results": [{"result": "Accepted"}], "result": "Accepted", "inspected_by": "A"})
    assert m["items"][1]["result"] == m["items"][1]["remarks"] == "" and "Select the result of every item." in said


def test_l06_tax_taken_back_from_last_year_is_not_this_years(w):
    v = vendor(w)
    w.con.execute("UPDATE vendors SET tds_kind = 'Contractors', tds_pct = '1' WHERE id = ?", (v,))
    start, own = tax.year_start(ahead(0)), w.u("owner")
    old = (date.fromisoformat(start) - timedelta(days=2)).isoformat()
    party = ("vendor", v)
    with db.tx(w.con):
        e = books.post(w.con, own, "vbill", 999, old, "last year", [books.ln(4003, "in", 100000), books.ln(tax.TDS_KINDS["Contractors"], "hq", -1000, party=party), books.ln(1302, "in", -99000, party=party)])
        books._undo(w.con, own, e if isinstance(e, int) else w.con.execute("SELECT MAX(id) FROM entries").fetchone()[0], ahead(0), "cancelled")
    assert tax.tds_of(w.con, ONE(w, "vendors", v), ahead(0))["cut"] == 0
    assert tax.tds_of(w.con, ONE(w, "vendors", v), old)["cut"] == 1000


def test_l07_a_draft_follows_the_companys_own_state(w):
    pid, _ = project(w, [section(), item(qty="10", rate="100", cost="70")])
    measure(w, pid, 1)
    v = bill_done(w, pid)
    assert ONE(w, "invoices", v)["cgst"] > 0
    with db.tx(w.con):
        db.put_setting(w.con, w.u("owner"), "company", {**db.get_setting(w.con, "company"), "gstin": "29AAGCB7383J1Z4"})
    issue(w, v)
    x = ONE(w, "invoices", v)
    assert x["cgst"] == x["sgst"] == 0 and x["igst"] == 18000 and x["grand"] == 118000


def test_l08_a_project_closed_a_moment_ago_takes_no_payment(s, monkeypatch):
    job(s)
    pid, real = s.con.execute("SELECT id FROM projects").fetchone()[0], bill.save_money

    def slow(con, *a, **k):
        con.execute("UPDATE projects SET status = 'Closed' WHERE id = ?", (pid,))
        return real(con, *a, **k)
    monkeypatch.setattr(expense.bill, "save_money", slow)
    with pytest.raises(Problem, match="This project is closed"):
        expense.pay_now(s.con, s.who("accounts"), pid, {"dated": day(-1), "account": "4121", "line": "it", "amount": "900", "note": "Tempo", "paid_by": "acct:2401"})
    assert not s.con.execute("SELECT 1 FROM moneys").fetchone()


def test_l10_a_discount_on_nothing_is_nothing():
    r = compute({"items": [{"type": "item", "desc": "Free", "qty": "1", "rate": "0", "disc_amt": "50", "gst_pct": "18"}, {"type": "item", "desc": "A", "qty": "1", "rate": "100", "gst_pct": "18"}]})
    assert Decimal(r["gross"]) - Decimal(r["line_discount"]) == Decimal(r["subtotal"]) == 100


def test_l14_a_page_that_is_not_for_this_role_says_so(w):
    pid, _ = project(w, good_lines())
    measure(w, pid)
    r = w.post(w.client("sales"), f"/invoices/{bill_done(w, pid)}/edit", {})
    assert r.status_code == 403 and "not authorised" in r.get_data(as_text=True)


def test_l16_the_newest_page_to_open_is_not_lost(s):
    c = s.app.test_client()
    sign_in(c, "manager")
    pid = start(s)["id"]
    first = None
    for _ in range(202):
        r = c.get(f"/projects/{pid}/work-order")
        first = r.headers["Location"].split("&more=")[1] if _ == 150 else first
    assert json.loads(c.get(f"/app-more/{first}").get_data(as_text=True))


def test_l19_the_entry_of_a_vendors_credit_note_leads_to_its_bill(w):
    _, b = paid_bill(w, "1000")
    buy.credit_bill(w.con, w.u("acc"), b, {"note_no": "CN1", "reason": "short", "amount": "100", "rev": ONE(w, "vbills", b)["rev"]})
    e = w.con.execute("SELECT id FROM entries WHERE kind = 'vcredit'").fetchone()[0]
    assert f"/vendor-bills/{b}" in w.client("acc").get(f"/accounts/entries/{e}").get_data(as_text=True)
