# ruff: noqa: F811 - s is a fixture
"""The outside review of 1.4.8 (docs/REVIEW-1.4.8.md), on the server. What is on screen is in test_window.py."""
import copy
from decimal import Decimal as D

import pytest
from test_review_146 import billed, goods, issued, lines_of, note, order
from test_review_money import ask
from test_trade import day, s  # noqa: F401 - s is a fixture

from apex import reading
from apexwin import shared

from core import billing, formchecks, purchase  # noqa: E402, I001 - after the tests that put it on the path


def ra_of(s, o, n="10", **k):
    d = s.bill("ra_bill", o, {lines_of(o)[0]["line_id"]: n}, day(-5))
    return {**d, **k}


def test_1_reverse_charge_is_the_same_in_the_abstract_and_the_hsn_summary():
    ra = {"kind": "ra_bill", "items": [goods()], "reverse_charge": "Yes"}
    a = billing.ra_abstract(ra, "INTRA")
    assert D(a["gst"]) == 0 and a["gross_rounded"] == a["value_this"] == "1000.00"
    assert all(D(r["cgst"]) == D(r["sgst"]) == 0 for r in billing.hsn_summary(ra, "INTRA"))
    assert D(billing.ra_abstract({**ra, "reverse_charge": "No"}, "INTRA")["gst"]) == 180


def test_2_an_order_is_cancelled_only_when_its_bills_are_credited_in_full(s):
    o = order(s, [goods("3", "33.33")], "none", "")
    inv = billed(s, o, 3)
    issued(s, note(s, inv, n=1))
    r = ask(s, "sales", "set_order_status", o["id"], "Cancelled", "The customer withdrew")
    assert not r["ok"] and inv["doc_no"] in r["error"]
    for _ in range(2):
        issued(s, note(s, inv, n=1))
    r = ask(s, "sales", "set_order_status", o["id"], "Cancelled", "The customer withdrew")
    assert r["ok"], r


@pytest.mark.parametrize("days, want", [("999999999", 3650), ("-20", 30), ("", 30), ("0", 30), ("45", 45), ("x", 30)])
def test_3_the_credit_period_of_a_document_is_a_number_of_days_that_can_be_used(days, want):
    assert reading.credit_days({"pay_days": days}) == want


def test_3_a_day_past_the_last_one_is_the_last_one():
    assert reading.add_days("9999-12-30", 45) == "9999-12-31" and reading.add_days("2026-12-30", 2) == "2027-01-01"


def test_3_a_wrong_credit_period_of_an_order_is_not_taken_to_its_project(s):
    o = order(s, [goods()])
    new = {**s.do("sales", "new_order", "VA"), **{k: o[k] for k in ("customer", "subject", "sline", "date", "delivery_date", "cust_po_no", "cust_po_date", "payment_terms", "site_address")}, "items": [goods()]}
    o = s.agree("order", s.do("manager", "save_order", {**new, "pay_days": "999999999"}))
    assert s.con.execute("SELECT pay_days FROM projects WHERE ext = ?", (o["id"],)).fetchone()[0] == 3650


def test_5_a_po_at_a_loss_is_a_warning_with_its_field(s):
    o = order(s, [goods()], "none", "")
    po = {"items": [{**goods("20", "150"), "so_line": lines_of(o)[0]["line_id"]}], "vendor": {"name": "V", "gstin": "36ABCDE1234F1Z1", "state_code": "36"}}
    w = [x for x in purchase.po_checks(po, o, [], 10)["warnings"] if "row" in x]
    assert [(x["level"], x["field"], x["row"]) for x in w] == [("warn", "rate", 0), ("warn", "qty", 0)] and "margin -50" in w[0]["msg"]


def test_9_of_two_copies_of_one_turn_the_closed_one_counts():
    t = {"epoch": 3, "n": 7, "at": "2026-12-30T10:00:00", "open": True}
    assert shared.Shared._later({**t, "open": False}) > shared.Shared._later(t)
    assert shared.Shared._later({**t, "at": "2026-12-30T10:00:01"}) > shared.Shared._later({**t, "open": False})


def test_16_what_is_needed_before_issue_says_where_it_is(s):
    d = s.do("accounts", "new_bill", "invoice")
    d.update(customer={"name": "A", "gstin": "36ABCDE1234F1Z9", "state_code": "", "address": ""}, sline="it",
             items=[{"type": "section", "desc": "One"}, goods(), {**goods("0"), "hsn": ""}])
    r = s.do("accounts", "document_checks", "inv", d)["warnings"]
    assert {(w["field"], w.get("row")) for w in r if w["level"] == "issue"} == {("customer.address", None), ("customer.state_code", None), ("customer.gstin", None), ("hsn", 2), ("qty", 2)}
    assert formchecks.placed("issue", "Something else.", d) == {"level": "issue", "msg": "Something else.", "field": ""}


@pytest.mark.parametrize("k", ["retention_pct", "mob_adv_pct", "tds_it_pct", "tds_gst_pct"])
def test_22_a_deduction_is_from_0_to_100_per_cent(s, k):
    o = order(s, [goods()])
    ra = ra_of(s, o)
    for bad in ("-5", "100.01"):
        assert "between 0% and 100%" in ask(s, "accounts", "save_bill", "ra_bill", {**copy.deepcopy(ra), k: bad})["error"]
        assert "between 0% and 100%" in ask(s, "manager", "save_order", {**copy.deepcopy(o), k: bad})["error"]
    assert ask(s, "accounts", "save_bill", "ra_bill", {**ra, k: "2.5"})["ok"]


def test_26_a_credit_note_that_was_refunded_can_be_cancelled_and_the_customer_owes_it_again(s):
    from apex import bill
    o = order(s, [goods("10", "1000")], "none", "")
    inv = billed(s, o, 10)
    total = inv["totals"]["grand_total"]
    s.do("accounts", "save_bill", "receipt", {"customer": o["customer"], "date": day(-4), "amount": total, "mode": "NEFT", "ref": "U1", "entity_id": o["entity_id"], "allocations": [{"doc_id": inv["id"], "amount": total, "tds": ""}]})
    c = issued(s, note(s, inv))
    pid = s.con.execute("SELECT id FROM projects WHERE ext = ?", (o["id"],)).fetchone()[0]
    s.con.commit()
    bill.refund(s.con, s.who("accounts"), pid, {"dated": day(-1), "account": "2402", "mode": "Bank transfer", "ref": "R1", "reason": "Returned", "amount": total})
    s.do("owner", "cancel_bill", "credit_note", c["id"], "Wrong")
    held = dict(tuple(x) for x in s.con.execute("SELECT account, SUM(amount) FROM entry_lines WHERE party_kind = 'customer' GROUP BY account"))
    assert held == {1401: int(D(total) * 100), 2301: 0}
