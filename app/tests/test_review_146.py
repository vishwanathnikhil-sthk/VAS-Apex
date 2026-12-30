# ruff: noqa: F811 - s is a fixture
"""The outside review of 1.4.6 (docs/REVIEW-1.4.6.md): a discount in rupees when a document is made from another."""
import json
from decimal import Decimal as D

import pytest

from test_print_128 import words
from test_trade import CUST, day, line, lines_of, s  # noqa: F401 - s is a fixture

from core import billing, calc, payables  # noqa: E402, I001 - after the tests that put it on the path


def order(s, items, kind="amt", value="100", cust=CUST):
    o = s.do("sales", "new_order", "VA")
    o.update(customer=dict(cust), subject="Discounted", sline="it", items=items, date=day(-20), delivery_date=day(30), cust_po_no="PO/9", cust_po_date=day(-20), payment_terms="30 days", site_address="Hyderabad",
             overall_discount_type=kind, overall_discount_value=value)
    return s.agree("order", s.do("manager", "save_order", o))


def goods(qty="10", rate="100", gst="18", **k):
    return {**line("cam", 1), "qty": qty, "rate": rate, "gst_pct": gst, **k}


def taxable(d):
    return D(d["totals"]["taxable"])


def billed(s, o, n, dated=-5):
    return s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: n}, day(dated)))


def note(s, inv, reason="Goods returned", dated=-3, **qty):
    c = s.do("accounts", "credit_note_from_invoice", inv["id"])
    if qty:
        c["items"] = [x for x in c["items"] if x.get("type") == "section" or x["desc"] in qty or "n" in qty]
        for x in lines_of(c):
            x["qty"] = str(qty.get("n") or qty[x["desc"]])
    c = s.do("accounts", "save_bill", "credit_note", {**c, "reason": reason, "date": day(dated)})
    return s.agree("credit_note", c)


def issued(s, c):
    return s.do("accounts", "issue_bill", "credit_note", c["id"], {"date": c["date"]})


# ------------------------------------------------------------------ 1: credit notes
@pytest.mark.parametrize("kind, value", [("pct", "10"), ("amt", "33.33")])
@pytest.mark.parametrize("rounded", [True, False])
def test_1_a_full_credit_note_is_the_invoice_again(s, kind, value, rounded):
    o = order(s, [goods("3", "100.55"), goods("2", "77.10", "12")], kind, value)
    a, b = lines_of(o)
    inv = s.issue(s.bill("invoice", o, {a["line_id"]: 3, b["line_id"]: 2}, day(-5), round_off=rounded))
    c = issued(s, note(s, inv))
    assert c["totals"] == inv["totals"] and D(c["totals"]["overall_discount"]) > 0
    r = {x["kind"]: x for x in s.con.execute("SELECT * FROM invoices WHERE ext IN (?, ?)", (inv["id"], c["id"]))}
    assert [r["Invoice"][k] == r["Credit Note"][k] for k in ("taxable", "cgst", "sgst", "igst", "grand")] == [True] * 5


@pytest.mark.parametrize("rounded", [True, False])
def test_1_credit_notes_of_parts_have_the_discount_once(s, rounded):
    o = order(s, [goods("3", "100", disc_amt="10")])
    inv = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 3}, day(-5), round_off=rounded))
    assert taxable(inv) == D("190")
    got = [issued(s, note(s, inv, n=1)) for _ in range(3)]
    assert [D(c["totals"]["subtotal"]) for c in got] == [D("96.67")] * 3
    assert sum(D(c["totals"]["overall_discount"]) for c in got) == 100
    assert sum(D(c["totals"]["grand_total"]) for c in got) <= D(inv["totals"]["grand_total"])
    n = s.con.execute("SELECT grand, taxable + cgst + sgst + igst + round_off AS parts FROM invoices WHERE ext = ?", (got[-1]["id"],)).fetchone()
    assert n["grand"] == n["parts"] == int(D(got[-1]["totals"]["grand_total"]) * 100)


def test_1_an_ra_bill_has_its_discount_in_the_rates_already(s):
    o = order(s, [goods()])
    ra = s.issue(s.bill("ra_bill", o, {lines_of(o)[0]["line_id"]: 10}, day(-5)))
    c = note(s, ra)
    assert taxable(ra) == taxable(c) == 900 and c["overall_discount_type"] == "none"


# ------------------------------------------------------------------ 2: a discount in rupees on an order that is billed in parts
def test_2_the_bills_of_an_order_have_the_discount_once(s):
    o = order(s, [goods()])
    got = [taxable(billed(s, o, n)) for n in (5, 5)]
    assert got == [450, 450] and sum(got) == taxable(o)


def test_2_the_last_bill_takes_the_paisa(s):
    o = order(s, [goods("3")])
    got = [D(billed(s, o, 1)["totals"]["overall_discount"]) for _ in range(3)]
    assert got == [D("33.33"), D("33.34"), D("33.33")] and sum(got) == 100


def test_2_cancelled_and_returned_bills_give_their_part_back(s):
    o = order(s, [goods()])
    x = billed(s, o, 5, -9)
    s.do("owner", "cancel_bill", "invoice", x["id"], "Wrong")
    x = s.trade.store().get_doc("invoices", x["id"])
    assert x["status"] == "Cancelled"
    y = billed(s, o, 5, -8)
    issued(s, note(s, y, dated=-8, n=2))                          # 2 came back, and are billed again
    z = billed(s, o, 7, -6)
    assert [taxable(d) for d in (y, z)] == [450, 630]


def test_2_two_drafts_are_looked_at_again_when_they_are_issued(s):
    o = order(s, [goods("3")])
    k = lines_of(o)[0]["line_id"]
    a, b, c = (s.bill("invoice", o, {k: 1}, day(-5)) for _ in range(3))
    assert sum(D(s.issue(d)["totals"]["overall_discount"]) for d in (c, a, b)) == 100


def test_2_a_bill_of_before_that_had_the_whole_discount(s):
    o = order(s, [goods()])
    b = s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 5}, day(-5))
    b.pop("overall_discount_share")                               # as 1.4.6 made it, or typed by the person
    first = s.issue(s.do("accounts", "save_bill", "invoice", b))
    assert taxable(first) == 400 and taxable(billed(s, o, 5)) == 500


def test_2_an_invoice_after_an_ra_bill(s):
    o = order(s, [goods()])
    s.issue(s.bill("ra_bill", o, {lines_of(o)[0]["line_id"]: 5}, day(-6)))
    assert taxable(billed(s, o, 5)) == 450


def test_2_by_way_of_a_proforma(s):
    o = order(s, [goods()])
    pi = s.bill("proforma", o, {lines_of(o)[0]["line_id"]: 10}, day(-9))
    for _ in range(2):
        inv = s.do("accounts", "invoice_from_proforma", pi["id"])
        lines_of(inv)[0]["qty"] = "5"
        inv = s.issue(s.do("accounts", "save_bill", "invoice", {**inv, "date": day(-5)}))
        assert taxable(inv) == 450


def test_2_the_page_and_the_papers_show_the_part(s):
    o = order(s, [goods("10", "100", disc_amt="50"), goods("5", "40", "12")])
    a, b = lines_of(o)
    d = s.bill("invoice", o, {a["line_id"]: 4, b["line_id"]: 5}, day(-5))
    lines_of(d)[0]["qty"] = "6"                                   # the line's own discount follows a change on the draft
    r = s.do("accounts", "compute", json.loads(json.dumps(d)))
    d = s.do("accounts", "save_bill", "invoice", d)
    assert lines_of(d)[0]["disc_amt"] == "30.00" and r["taxable"] == d["totals"]["taxable"] == f"{D(770) - calc.r2(D(100) * 770 / 1150)}"
    d = s.issue(d)
    assert sum(D(x["taxable"]) for x in billing.hsn_summary(d, d["tax_mode"])) == taxable(d)


# ------------------------------------------------------------------ 3: RA bills
@pytest.mark.parametrize("item, less, want", [
    (goods("1000", "1"), "1", "999"), (goods("30000", "12.5"), "77.77", "374922.23"), (goods("1000", "1", inst_rate="0.5"), "1", "1499"), (goods("7", "33.33", disc_pct="10"), "0", "209.98")])
def test_3_ra_bills_come_to_the_order(s, item, less, want):
    o = order(s, [item], value=less)
    k, half = lines_of(o)[0]["line_id"], D(item["qty"]) // 2
    assert taxable(o) == D(want)
    whole = billing.ra_lines(o, [])
    assert abs(sum(calc.r2(D(x["rate"]) * D(x["boq_qty"])) for x in whole) - D(want)) <= D("0.01") * (len(whole) - 1)
    got = [taxable(s.issue(s.bill("ra_bill", o, {k: n}, day(-5)))) for n in (half, D(item["qty"]) - half)]
    assert abs(sum(got) - D(want)) <= D("0.01") * 2 * len(whole)       # each line of each bill is rounded to the paisa


def test_3_a_rate_that_fits_keeps_two_decimals_and_a_running_order_its_rate(s):
    o = order(s, [goods()])
    assert billing.ra_lines(o, [])[0]["rate"] == "90.00"
    o = order(s, [goods("1000", "1")], value="1")
    k = lines_of(o)[0]["line_id"]
    before = [{"kind": "ra_bill", "status": "Issued", "items": [{"so_line": k, "qty": "500", "rate": "1.00"}]}]
    assert [billing.ra_lines(o, b)[0]["rate"] for b in ([], before)] == ["0.999", "1.00"]


def test_3_the_papers_show_the_rate(s):
    o = order(s, [goods("1000", "1")], value="1")
    ra = s.issue(s.bill("ra_bill", o, {lines_of(o)[0]["line_id"]: 1000}, day(-5)))
    c = issued(s, note(s, ra))
    assert taxable(c) == 999
    for kind, d in (("ra_bill", ra), ("credit_note", c)):
        t = words(s.do("accounts", "export_bill_pdf", kind, d["id"], False))
        assert "0.999" in t and "999.00" in t, kind


# ------------------------------------------------------------------ 4: dates
def test_4_a_due_date_past_the_last_one():
    assert billing.due_date("9999-12-31", "30") == payables.due_date("9999-12-31", "30") == ""
    assert billing.due_date("2026-12-31", "30") == "2027-01-30"
