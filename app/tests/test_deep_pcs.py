# ruff: noqa: F811 - s is a fixture of test_trade.py
"""The same step taken on several PCs at the same moment: a number, a balance or an advance is used once, and the books agree after it."""
import copy
import threading

import pytest
from test_audit_109 import rent
from test_trade import CUST, VEND, day, job, s, sums, total  # noqa: F401 - s is a fixture

from apex import bill, db
from apex.db import Problem
from apex.practice import line, lines_of


def together(s, asks):
    """asks: [(person, step, args)], each from its own window, started together."""
    gate, out = threading.Barrier(len(asks)), [None] * len(asks)

    def go(i, who, name, args):
        con = db.connect(s.app.config["DB"])
        u = con.execute("SELECT * FROM users WHERE username = ?", (who,)).fetchone()
        gate.wait()
        try:
            out[i] = s.trade.call(f"w{i}", u, f"PC-{i}", name, copy.deepcopy(args))
        except Exception as e:
            out[i] = {"ok": False, "crash": repr(e), "error": repr(e)}
        finally:
            con.close()
    t = [threading.Thread(target=go, args=(i, *a)) for i, a in enumerate(asks)]
    [x.start() for x in t]
    [x.join(60) for x in t]
    assert not [r for r in out if r is None or r.get("crash") or "An error occurred" in str(r.get("error"))], out
    return out


@pytest.mark.parametrize("turn", range(3))
def test_one_draft_issued_on_four_pcs(s, turn):
    o = job(s)
    k = lines_of(o)[0]["line_id"]
    b = s.bill("invoice", o, {k: 2}, day(-2))
    got = together(s, [("accounts", "issue_bill", ["invoice", b["id"]]) if i % 2 else ("owner", "issue_bill", ["invoice", b["id"]]) for i in range(4)])
    docs = [d for d in s.trade.store().load_docs("invoices", None)[0] if d["status"] == "Issued"]
    assert len(docs) == 1 and sum(r["ok"] for r in got) >= 1
    assert s.con.execute("SELECT COUNT(*) FROM entries WHERE kind = 'invoice'").fetchone()[0] == 1
    sums(s)


def test_drafts_issued_together_get_their_own_numbers(s):
    o = job(s)
    k = lines_of(o)[0]["line_id"]
    bs = [s.bill("invoice", o, {k: 1}, day(-2)) for _ in range(6)]
    got = together(s, [("accounts", "issue_bill", ["invoice", b["id"]]) for b in bs])
    assert all(r["ok"] for r in got), got
    nos = sorted(d["doc_no"] for d in s.trade.store().load_docs("invoices", None)[0])
    assert len(set(nos)) == 6 and [int(n[-4:]) for n in nos] == list(range(int(nos[0][-4:]), int(nos[0][-4:]) + 6))
    sums(s)


def test_one_invoice_received_in_full_on_three_pcs(s):
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 2}, day(-2)))
    g = b["totals"]["grand_total"]
    asks = []
    for i in range(3):
        r = s.do("accounts", "new_bill", "receipt", "VA")
        r.update(customer=dict(CUST), amount=g, date=day(-1), ref=f"U{i}", allocations=[{"doc_id": b["id"], "doc_no": b["doc_no"], "amount": g, "tds": "0"}])
        asks.append(("accounts", "save_bill", ["receipt", r]))
    got = together(s, asks)
    assert sum(r["ok"] for r in got) == 1, got
    assert total(s, 2301) == 0
    sums(s)


def test_one_vendor_bill_paid_on_three_pcs(s):
    o = job(s)
    po = s.vendor_po(VEND, o, [line("cam", 10, rate="100", so_line=lines_of(o)[0]["line_id"])], day(-9), day(-3))
    b = s.vendor_bill(po, "V-1", day(-5), 1000, 180)
    ps = []
    for i in range(3):
        p = s.do("accounts", "new_vendor_payment", VEND["name"], b["id"])
        p.update(amount="1180", date=day(-1), mode="NEFT / RTGS", ref=f"N{i}", allocations=[{"bill_id": b["id"], "amount": "1180", "tds": "0"}])
        ps.append(s.agree("vendor_payment", s.do("accounts", "save_vendor_payment", p)))
    got = together(s, [("accounts", "set_vpay_status", [p["id"], "Paid", ""]) for p in ps])
    assert sum(r["ok"] for r in got) == 1, got
    sums(s)


def test_an_advance_used_and_refunded_at_the_same_moment(s):
    o = job(s)
    r = rent(s, 118000, order=o)
    k = lines_of(o)[0]["line_id"]
    bs = [s.bill("invoice", o, {k: 10}, day(-2), advance_adjustments=[{"receipt_id": r["id"], "receipt_no": r["doc_no"], "amount": "100000"}])]
    pid = s.project(o)["id"]
    said = []

    def back():
        con = db.connect(s.app.config["DB"])
        try:
            said.append(bill.refund(con, con.execute("SELECT * FROM users WHERE username = 'accounts'").fetchone(), pid, {"amount": "100000", "dated": day(0), "account": "2402", "mode": "Bank transfer", "ref": "R1", "reason": "Order reduced"}))
        except Problem as e:
            said.append(e)
        finally:
            con.close()
    t = threading.Thread(target=back)
    t.start()
    got = together(s, [("accounts", "issue_bill", ["invoice", b["id"]]) for b in bs])
    t.join(60)
    paid = s.con.execute("SELECT COUNT(*) FROM moneys WHERE party_kind = 'customer' AND kind = 'Payment' AND status = 'Posted'").fetchone()[0]
    assert sum(x["ok"] for x in got) + paid == 1, (got, said)
    sums(s)
