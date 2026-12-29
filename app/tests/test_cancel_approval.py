# ruff: noqa: F811 - s is a fixture of test_trade.py
"""An Accountant's cancellation of an issued tax invoice or RA bill is approved by the Owner or an Admin."""
import pytest
from test_review_money import ask
from test_trade import CUST, day, job, s, sums, total  # noqa: F401 - s is a fixture

from apex.practice import lines_of


def go(s, who, step, *args):
    """A step with the person's own rights."""
    x = ask(s, who, step, *args)
    assert x["ok"], x
    return x["data"]


def issued(s, kind="invoice", back=-3):
    o = job(s)
    return s.issue(s.bill(kind, o, {lines_of(o)[0]["line_id"]: 2}, day(back)))


@pytest.mark.parametrize("kind", ["invoice", "ra_bill"])
def test_the_request_waits_and_the_accounts_do_not_change(s, kind):
    b = issued(s, kind)
    due = total(s, 2301)
    d = go(s, "accounts", "cancel_bill", kind, b["id"], "Wrong rate")
    assert d["status"] == "Issued" and d["cancel_request"]["state"] == "pending" and total(s, 2301) == due > 0
    assert "already requested" in ask(s, "accounts", "cancel_bill", kind, b["id"], "Again")["error"]
    for who, can in (("owner", True), ("admin", True), ("accounts", False)):
        row = [r for r in go(s, who, "approvals_pending") if r["id"] == b["id"]]
        assert len(row) == 1 and row[0]["can_approve"] is can and "Wrong rate" in row[0]["reasons"][0]
    assert not [r for r in go(s, "sales", "approvals_pending") if r["id"] == b["id"]]
    assert go(s, "accounts", "list_bills", kind)["rows"][0]["approval"] == "pending"
    d = go(s, "owner", "cancel_bill", kind, b["id"], "Wrong rate")
    assert d["status"] == "Cancelled" and d["cancel_request"]["state"] == "approved" and d["cancel_request"]["by"] != d["cancelled_by"]
    assert total(s, 2301) == 0 and not go(s, "owner", "approvals_pending")
    sums(s)
    said = [r["action"] for r in go(s, "owner", "read_audit") if "cancel" in r["action"]]
    assert sorted(said) == ["cancel_bill", "request_cancel"]


def test_the_request_is_returned_or_withdrawn(s):
    b = issued(s)
    go(s, "accounts", "cancel_bill", "invoice", b["id"], "Wrong rate")
    assert not ask(s, "sales", "return_cancel", "invoice", b["id"], "No reason")["ok"]
    assert "why" in ask(s, "admin", "return_cancel", "invoice", b["id"], "")["error"]
    d = go(s, "admin", "return_cancel", "invoice", b["id"], "Issue a credit note")
    assert d["status"] == "Issued" and d["cancel_request"]["state"] == "rejected"
    assert [r["note"] for r in go(s, "accounts", "approvals_pending")] == ["Issue a credit note"]
    go(s, "accounts", "cancel_bill", "invoice", b["id"], "Wrong customer")                  # asked again
    assert not go(s, "accounts", "return_cancel", "invoice", b["id"])["cancel_request"]
    assert not go(s, "owner", "approvals_pending")
    assert not ask(s, "owner", "return_cancel", "invoice", b["id"], "Nothing here")["ok"]


def test_what_happens_between_the_request_and_the_approval_is_checked(s):
    b = issued(s)
    go(s, "accounts", "cancel_bill", "invoice", b["id"], "Wrong rate")
    r = go(s, "accounts", "new_bill", "receipt", "VA")
    g = b["totals"]["grand_total"]
    r.update(customer=dict(b["customer"]), amount=g, date=day(-1), ref="U1", allocations=[{"doc_id": b["id"], "doc_no": b["doc_no"], "amount": g, "tds": "0"}])
    go(s, "accounts", "save_bill", "receipt", r)
    assert "Payments are recorded" in ask(s, "owner", "cancel_bill", "invoice", b["id"], "Wrong rate")["error"]
    sums(s)


def test_only_a_tax_invoice_and_an_ra_bill_wait(s):
    r = go(s, "accounts", "new_bill", "receipt", "VA")
    r.update(customer=dict(CUST), amount="500", date=day(-1), ref="U1")
    r = go(s, "accounts", "save_bill", "receipt", r)
    assert go(s, "accounts", "cancel_bill", "receipt", r["id"], "Entered twice")["status"] == "Cancelled"
    b = issued(s)
    assert go(s, "admin", "cancel_bill", "invoice", b["id"], "Wrong rate")["status"] == "Cancelled"


def test_a_screen_cannot_send_its_own_request(s):
    o = job(s)
    b = s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 1}, day(-3))
    b = go(s, "accounts", "save_bill", "invoice", {**b, "cancel_request": {"state": "approved", "by": "Owner", "uid": "x"}})
    assert not b.get("cancel_request")
    ask(s, "accounts", "save_app_settings", {"appr_on": False})
    s.issue(b)
    assert go(s, "accounts", "cancel_bill", "invoice", b["id"], "Wrong rate")["status"] == "Issued"
