# ruff: noqa: F811 - s is a fixture of test_trade.py
"""What the Owner decided after the review of 1.1.0: RA bills are cancelled from the last one back, and e-invoice details can follow after the month is closed."""
import pytest
from test_review_money import ask
from test_trade import CUST, day, job, s, sums  # noqa: F401 - s is a fixture

from apex import db
from apex.practice import lines_of

IRN = {"irn": "A" * 64, "ack_no": "112", "ack_date": day(-1), "signed_qr": "q" * 60}


def close(s, upto):
    with db.tx(s.con):
        db.put_setting(s.con, s.who("owner"), "books", {**db.get_setting(s.con, "books"), "locked_to": upto})


def entries(s):
    return [tuple(r) for r in s.con.execute("SELECT * FROM entries ORDER BY id")]


# ------------------------------------------------------------------ RA bills
def ra(s, o, qty, dated):
    return s.issue(s.bill("ra_bill", o, {lines_of(o)[0]["line_id"]: qty}, dated, retention_pct="5"))


def test_only_the_latest_ra_bill_of_an_order_can_be_cancelled(s):
    o, other = job(s), job(s, name="Another Customer")
    a, b, c = ra(s, o, 2, day(-9)), ra(s, o, 3, day(-8)), ra(s, o, 1, day(-7))
    x = ra(s, other, 1, day(-6))
    before = entries(s)
    for who in ("owner", "accounts"):                                      # an accountant's request is refused too, not left for the approver
        for d in (a, b):
            r = ask(s, who, "cancel_bill", "ra_bill", d["id"], "Wrong rate")
            assert not r["ok"] and c["doc_no"] in r["error"], r
            assert not s.trade.store().get_doc("invoices", d["id"]).get("cancel_request")
    assert entries(s) == before
    s.bill("ra_bill", o, {lines_of(o)[0]["line_id"]: 1}, day(-5))           # a draft does not count, nor does the bill of another order
    for d in (c, b, a):
        assert s.do("owner", "cancel_bill", "ra_bill", d["id"], "Wrong rate")["status"] == "Cancelled"
    assert s.do("owner", "get_bill", "ra_bill", x["id"])["status"] == "Issued"
    sums(s)


def test_a_request_to_cancel_waits_when_a_later_ra_bill_was_issued(s):
    o = job(s)
    a = ra(s, o, 2, day(-9))
    assert ask(s, "accounts", "cancel_bill", "ra_bill", a["id"], "Wrong rate")["ok"]
    assert s.trade.store().get_doc("invoices", a["id"])["cancel_request"]["state"] == "pending"
    b = ra(s, o, 3, day(-8))
    r = ask(s, "owner", "cancel_bill", "ra_bill", a["id"], "Wrong rate")
    assert not r["ok"] and b["doc_no"] in r["error"]
    s.do("owner", "cancel_bill", "ra_bill", b["id"], "Wrong rate")
    assert s.do("owner", "cancel_bill", "ra_bill", a["id"], "Wrong rate")["status"] == "Cancelled"
    sums(s)


# ------------------------------------------------------------------ e-invoice details in a closed month
@pytest.mark.parametrize("kind", ["invoice", "ra_bill"])
def test_e_invoice_details_are_entered_after_the_month_is_closed(s, kind):
    o = job(s)
    b = s.issue(s.bill(kind, o, {lines_of(o)[0]["line_id"]: 2}, day(-9)))
    close(s, day(-2))
    before = entries(s)
    d = s.do("accounts", "update_irn", kind, b["id"], IRN)
    assert (d["irn"], d["ack_no"], d["totals"], d["date"]) == ("A" * 64, "112", b["totals"], day(-9))
    row = s.con.execute("SELECT irn, ack_no, qr, status FROM invoices WHERE ext = ?", (b["id"],)).fetchone()
    assert tuple(row) == ("a" * 64, "112", "q" * 60, "Issued") and entries(s) == before
    assert not s.con.execute("SELECT 1 FROM mirror WHERE problem <> ''").fetchone()
    assert "closed" in ask(s, "owner", "cancel_bill", kind, b["id"], "Wrong rate")["error"], "nothing else can change"
    assert "64-character" in ask(s, "accounts", "update_irn", kind, b["id"], {**IRN, "irn": "abc"})["error"]


def test_a_credit_note_of_a_closed_month_keeps_its_entry(s):
    """The receipt it was split against is cancelled later. The closed month stays as it was posted."""
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 2}, day(-9)))
    owed = float(b["totals"]["grand_total"])
    r = s.receipt(CUST, owed, day(0), "R1", o, [(b, owed, 0)])
    c = {**s.do("accounts", "credit_note_from_invoice", b["id"]), "reason": "Rate difference", "date": day(-8)}
    c = s.issue(s.agree("credit_note", s.do("accounts", "save_bill", "credit_note", c)), day(-8))
    close(s, day(-2))
    s.do("owner", "cancel_bill", "receipt", r["id"], "Cheque returned")
    before = entries(s)
    x = ask(s, "accounts", "update_irn", "credit_note", c["id"], IRN)
    assert x["ok"], x
    assert s.con.execute("SELECT irn FROM invoices WHERE ext = ?", (c["id"],)).fetchone()[0] == "a" * 64
    assert entries(s) == before and not s.con.execute("SELECT 1 FROM mirror WHERE problem <> ''").fetchone()
