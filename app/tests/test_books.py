"""Layer 3c: projects, purchase, billing and accounts. Named rules first, then random months of work, then what must always hold."""
import base64
import json
import os
import random
from datetime import date, timedelta
from decimal import Decimal

import pytest
from conftest import ahead, good_lines, item, section
from werkzeug.datastructures import MultiDict
from works import bill_done, issue, measure, order_ok, photo, po_rows, ready, works

from apex import backup, bill, books, buy, db, files, plan, sales
from apex.db import Conflict, Problem

ONE = lambda w, t, i: sales.one(w.con, t, i, "record")  # noqa: E731


def project(w, lines=None, disc="0", days=60, since=0, state="36", po="PO1", gstin=""):
    cid = sales.save_customer(w.con, w.u("sales"), {"name": f"Customer {po}", "state_code": state, "gstin": gstin, "address": "Road 1", "city": "Hyderabad", "pin": "500001"})
    q = w.quote(cid, lines or good_lines(), disc_pct=disc)
    sales.submit(w.con, w.u("sales"), q, w.q(q)["rev"])
    if w.q(q)["status"] != "Approved":
        sales.decide(w.con, w.u("owner"), q, w.q(q)["rev"], True)
    sales.send(w.con, w.u("sales"), q, w.q(q)["rev"], ahead(1))
    ready(w)
    return sales.win(w.con, w.u("sales"), q, w.q(q)["rev"], {"po_number": po, "po_date": ahead(-since), "handover": ahead(days), "manager_id": w.u("pm")["id"]}), cid


def balanced(w, upto=None):
    t = books.trial_balance(w.con, upto or ahead(0))
    assert sum(r["total"] for r in t) == 0
    a, b = books.balance_sheet(w.con, upto or ahead(0))
    assert a[2] == b[2], "the balance sheet agrees"
    assert books.broken_seal(w.con) is None
    return {r["code"]: r["total"] for r in t}


# ------------------------------------------------------------------ the plan
def test_a_new_project_has_a_plan_that_fits(w):
    for i, days in enumerate((0, 3, 10, 45, 200)):
        pid, _ = project(w, days=days, po=f"P{i}")
        p = ONE(w, "projects", pid)
        o = plan.outlook(w.con, p)
        assert len(o["tasks"]) == 17 and all(x["t"]["start"] <= x["t"]["finish"] for x in o["tasks"])
        if days >= 45:
            assert o["late"] == 0, (days, o["why"], o["finish"])
            assert any(x["critical"] for x in o["tasks"])


def test_moving_a_task_moves_what_waits_and_the_handover(w):
    pid, _ = project(w, [section(), item()], days=60)
    ts = plan.tasks_of(w.con, pid)
    t = next(x for x in ts if x["title"] == "Ceiling")
    f = {k: t[k] for k in ("title", "phase", "kind", "line", "rev", "start")} | {"finish": ahead(60), "push": "yes", "waits": t["waits"], "checklist": ""}
    _, moved = plan.save_task(w.con, w.u("pm"), pid, f, t["id"])
    assert moved == 4
    o = plan.outlook(w.con, ONE(w, "projects", pid))
    assert o["late"] > 0 and o["finish"] > date.fromisoformat(ahead(60))
    by = {x["t"]["title"]: x for x in o["tasks"]}
    assert by["Joinery and furniture"]["es"] > by["Ceiling"]["ef"], "nothing starts before what it depends on"
    assert all(x["ls"] >= x["es"] or x["critical"] for x in o["tasks"])


def test_tasks_cannot_wait_in_a_ring_or_finish_early(w):
    pid, _ = project(w, [section(), item()])
    ts = plan.tasks_of(w.con, pid)
    a, b = ts[1], ts[2]
    with pytest.raises(Problem, match="predecessors of each other"):
        plan.save_task(w.con, w.u("pm"), pid, {**{k: a[k] for k in ("title", "phase", "kind", "line", "start", "finish", "rev")}, "waits": [b["id"]]}, a["id"])
    with pytest.raises(Problem, match="checklist"):
        plan.update_task(w.con, w.u("pm"), a["id"], {"status": "Done", "rev": a["rev"], "ok": []})
    with pytest.raises(Problem, match="depends on"):
        plan.update_task(w.con, w.u("pm"), b["id"], {"status": "Done", "rev": b["rev"], "ok": ["0", "1"]})
    with pytest.raises(Problem, match="person doing"):
        plan.update_task(w.con, w.u("site"), a["id"], {"status": "In Progress", "rev": a["rev"]})
    with pytest.raises(Conflict):
        plan.update_task(w.con, w.u("pm"), a["id"], {"status": "In Progress", "rev": 99})


def test_sundays_and_holidays_are_skipped():
    off = frozenset({"2027-01-26"})
    d = date.fromisoformat
    assert plan.add_days(d("2027-01-23"), 1, off) == d("2027-01-25") and plan.add_days(d("2027-01-25"), 1, off) == d("2027-01-27")
    assert plan.length(d("2027-01-23"), d("2027-01-27"), off) == 3 and plan.add_days(d("2027-01-27"), -1, off) == d("2027-01-25")


# ------------------------------------------------------------------ measuring and variation order
def test_measuring_stays_inside_the_order(w):
    pid, _ = project(w, [section(), item(qty="10")])
    o = plan.order_lines(w.con, pid)[0]
    m = lambda q: plan.measure(w.con, w.u("site"), pid, MultiDict([("day", ahead(0)), ("order_line_id", o["id"]), ("qty", q), ("place", "")]))  # noqa: E731
    m("6")
    for bad in ("5", "-7", "x", "0"):
        with pytest.raises(Problem):
            m(bad)
    m("-1")
    m("5")
    assert plan.order_lines(w.con, pid)[0]["done"] == 10


def test_extra_work_joins_the_order_only_after_a_second_person_and_the_customer(w):
    pid, _ = project(w, [section(), item(qty="10")], days=30)
    c = plan.save_change(w.con, w.u("owner"), pid, {"title": "More", "reason": "Asked", "days": "5"}, [{"line": "it", "descr": "Point", "qty": "2", "unit": "nos.", "cost": "100", "rate": "200", "gst_pct": "18"}])
    go = lambda to, by, **k: plan.move_change(w.con, w.u(by), c, {"to": to, "rev": ONE(w, "changes", c)["rev"], **k})  # noqa: E731
    with pytest.raises(Problem):
        go("Accepted", "owner", customer_ref="x")
    go("Waiting For Approval", "owner")
    with pytest.raises(Problem, match="second person"):
        go("Approved", "owner")
    go("Approved", "owner2")
    go("With Customer", "pm")
    with pytest.raises(Problem, match="written approval"):
        go("Accepted", "pm")
    assert len(plan.order_lines(w.con, pid)) == 1
    go("Accepted", "pm", customer_ref="Email of today")
    p, ol = ONE(w, "projects", pid), plan.order_lines(w.con, pid)
    assert len(ol) == 2 and ol[1]["no"] == "X1.01" and p["extra_value"] == 40000 and p["extra_budget"] == 20000 and p["handover"] == ahead(35)


# ------------------------------------------------------------------ purchase
def vendor(w, **k):
    return buy.save_vendor(w.con, w.u("pm"), {"name": f"V{random.random()}", "kind": "Vendor", "state_code": "36", "gstin": "", "pay_days": "30", **k})


def test_order_by_date_and_status(w):
    pid, _ = project(w, [section(), item(qty="10")])
    n = buy.save_need(w.con, w.u("pm"), pid, {"descr": "Board", "unit": "nos.", "line": "in", "qty": "10", "on_site": ahead(20), "lead_days": "30"})
    x = buy.needs_of(w.con, pid)[0]
    assert x["order_by"] == ahead(-15) and x["late"] and x["status"] == "To Order"
    v = vendor(w)
    o = buy.save_po(w.con, w.u("pm"), {"kind": "Purchase", "vendor_id": v, "project_id": pid, "due": ahead(3)}, [{**po_rows([(4003, "in", "Board", "4", "10", "18")])[0], "need_id": n}])
    assert buy.needs_of(w.con, pid)[0]["status"] == "Part Ordered" and ONE(w, "pos", o)["tax"] == 0, "no GSTIN, no GST"
    order_ok(w, o)
    buy.receive(w.con, w.u("site"), o, {"day": ahead(0)}, [{"po_line_id": buy.po_lines(w.con, o)[0]["id"], "qty": "4"}])
    with pytest.raises(Problem, match="already ordered"):
        buy.drop_need(w.con, w.u("pm"), n, ONE(w, "needs", n)["rev"])


def test_orders_over_the_limit_or_the_budget_need_someone_else(w):
    pid, _ = project(w, [section(), item(qty="10")])         # budget is 1,000
    v = vendor(w)
    small = buy.save_po(w.con, w.u("pm"), {"kind": "Purchase", "vendor_id": v, "project_id": pid, "due": ahead(3)}, po_rows([(4003, "in", "Board", "1", "900", "0")]))
    assert order_ok(w, small, "Approved")["status"] == "Approved" and not ONE(w, "pos", small)["approved_by"]
    over = buy.save_po(w.con, w.u("owner"), {"kind": "Purchase", "vendor_id": v, "project_id": pid, "due": ahead(3)}, po_rows([(4003, "in", "Board", "1", "101", "0")]))
    o = order_ok(w, over, "Waiting For Approval", by="owner")
    assert "exceeds the project budget" in o["needs_ok"]
    with pytest.raises(Problem, match="second person"):
        buy.move_po(w.con, w.u("owner"), over, {"to": "Approved", "rev": o["rev"]})
    office = buy.save_po(w.con, w.u("pm"), {"kind": "Purchase", "vendor_id": v, "due": ahead(3)}, po_rows([(2002, "in", "Server", "1", "500000", "18")]))
    assert "₹5,00,000 or more" in order_ok(w, office, "Waiting For Approval")["needs_ok"]


def test_three_way_check(w):
    pid, _ = project(w)
    v = vendor(w, gstin="36AAMCV3708M1ZS")
    o = buy.save_po(w.con, w.u("pm"), {"kind": "Purchase", "vendor_id": v, "project_id": pid, "due": ahead(3)}, po_rows([(4003, "in", "Board", "10", "50", "18")]))
    x = buy.po_lines(w.con, o)[0]
    row = lambda q="1", r="50", **k: [{"account": 4003, "line": "in", "descr": "Board", "unit": "nos.", "qty": q, "rate": r, "gst_pct": "18", "po_line_id": x["id"], **k}]  # noqa: E731
    B = lambda no, rows, **k: buy.save_bill(w.con, w.u("acc"), {"vendor_id": v, "po_id": o, "bill_no": no, "bill_date": ahead(0), **k}, rows)  # noqa: E731
    with pytest.raises(Problem, match="cannot be billed yet"):
        B("1", row())
    order_ok(w, o)
    assert B("1", row())[1] == ["Billed quantity exceeds received quantity: Board"]
    buy.receive(w.con, w.u("site"), o, {"day": ahead(0)}, [{"po_line_id": x["id"], "qty": "10"}])
    assert B("2", row("9"))[1] == []
    assert B("3", row("1"))[1] == ["Billed quantity exceeds received quantity: Board"], "a bill pending approval counts too"
    assert B("4", row("0.1", "51"))[1][0:2] == ["Billed quantity exceeds received quantity: Board", "Rate higher than the order: Board"]
    with pytest.raises(Problem, match="already entered"):
        B("2", row("0.1"))
    with pytest.raises(Problem, match="the bill total is"):
        B("5", row("1"), total="70")
    b = ONE(w, "vbills", 2)
    assert (b["taxable"], b["cgst"], b["sgst"], b["total"]) == (45000, 4050, 4050, 53100)
    with pytest.raises(Problem, match="second person"):
        buy.decide_bill(w.con, w.u("owner"), 1, {"to": "Posted", "rev": 1}) if ONE(w, "vbills", 1)["entered_by"] == w.u("owner")["id"] else buy.decide_bill(w.con, {**dict(w.u("admin")), "id": w.u("acc")["id"]}, 1, {"to": "Posted", "rev": 1})
    t = balanced(w)
    assert t[4003] == 45000 and t[2514] == 8100 and t[1302] == -53100


def test_reverse_charge_and_credit_after_2b(w):
    v = vendor(w)
    b, _ = buy.save_bill(w.con, w.u("acc"), {"vendor_id": v, "bill_no": "R", "bill_date": ahead(0), "reverse_charge": "yes"}, po_rows([(4121, "in", "Truck", "1", "1000", "5")]))
    t = balanced(w)
    assert t[1302] == -100000 and t[1414] == t[1415] == -2500 and t[2523] == t[2524] == 2500 and 2511 not in t, "we owe the vendor only the price, and the credit waits for the payment of the tax"
    v = vendor(w, gstin="29AAGCB7383J1Z4", state_code="29")
    b, _ = buy.save_bill(w.con, w.u("acc"), {"vendor_id": v, "bill_no": "S", "bill_date": ahead(0)}, po_rows([(4121, "in", "Truck", "1", "1000", "18")]))
    assert ONE(w, "vbills", b)["igst"] == 18000
    buy.seen_in_2b(w.con, w.u("acc"), b, {"rev": ONE(w, "vbills", b)["rev"]})
    t = balanced(w)
    assert t[2513] == 18000 and 2514 not in t
    with pytest.raises(Problem, match="already availed"):
        buy.decide_bill(w.con, w.u("acc"), b, {"to": "Cancelled", "reason": "x", "rev": ONE(w, "vbills", b)["rev"]})


def test_site_stock_cannot_go_below_nothing(w):
    pid, _ = project(w)
    got = works(w, pid)
    s = buy.stock(w.con, pid)
    assert [(x["descr"], x["left"]) for x in s] == [("Cable", 8)], "own assets are not site stock"
    with pytest.raises(Problem, match="Only 8"):
        buy.use_stock(w.con, w.u("site"), pid, {"kind": "Used", "day": ahead(0), "po_line_id": s[0]["id"], "qty": "9"})
    assert got["bill"]


# ------------------------------------------------------------------ billing
def test_running_bills_add_up_to_the_order(w):
    pid, _ = project(w, [section(), item(qty="7", rate="33.33", cost="10"), item(qty="3", rate="99.99", cost="10"), section("it"), item(qty="9", rate="77.77", cost="10")], disc="7.5")
    rnd = random.Random(3)
    for _ in range(40):
        rows = [{"order_line_id": o["id"], "qty": str(min(Decimal(rnd.randint(0, 9)) / 10, o["qty_d"] - o["billed"])), "hsn": "9954"} for o in plan.order_lines(w.con, pid)]
        if any(Decimal(r["qty"]) for r in rows):
            issue(w, bill.save_invoice(w.con, w.u("pm"), pid, {"pos": "36", "supply": "3001"}, rows))
    for o in plan.order_lines(w.con, pid):
        if o["billed"] < o["qty_d"]:
            issue(w, bill.save_invoice(w.con, w.u("pm"), pid, {"pos": "36", "supply": "3001"}, [{"order_line_id": o["id"], "qty": f"{o['qty_d'] - o['billed']:f}", "hsn": "9954"}]))
    got = w.con.execute("SELECT SUM(taxable) FROM invoices WHERE status = 'Issued'").fetchone()[0]
    assert got == sum(o["value"] for o in plan.order_lines(w.con, pid)) and abs(got - ONE(w, "projects", pid)["value"]) <= 2
    nos = [r[0] for r in w.con.execute("SELECT number FROM invoices WHERE status = 'Issued' ORDER BY id")]
    assert [int(n.rsplit("/", 1)[1]) for n in nos] == list(range(1, len(nos) + 1)), "no gaps"
    with pytest.raises(Problem, match="already billed"):
        bill.save_invoice(w.con, w.u("pm"), pid, {"pos": "36", "supply": "3001"}, [{"order_line_id": 1, "qty": "0.1"}])
    balanced(w)


def test_an_invoice_is_checked_before_it_goes_out(w):
    pid, cid = project(w)
    measure(w, pid)
    v = bill.save_invoice(w.con, w.u("pm"), pid, {"pos": "36", "supply": "3001"}, [{"order_line_id": plan.order_lines(w.con, pid)[0]["id"], "qty": "1"}])
    with pytest.raises(Problem, match="HSN"):
        issue(w, v)
    w.con.execute("UPDATE customers SET address = '' WHERE id = ?", (cid,))
    with pytest.raises(Problem, match="address"):
        issue(w, v)
    assert ONE(w, "invoices", v)["number"] is None and not w.con.execute("SELECT COUNT(*) FROM series WHERE key LIKE 'invoice%'").fetchone()[0], "a refused invoice uses no number"


def test_two_drafts_cannot_bill_the_same_work(w):
    pid, _ = project(w, [section(), item(qty="10")])
    measure(w, pid, 1)
    a, b = bill_done(w, pid), bill_done(w, pid)
    issue(w, a)
    with pytest.raises(Problem, match="already billed"):
        issue(w, b)


def test_issued_invoices_never_change(w):
    pid, _ = project(w)
    measure(w, pid)
    v = bill_done(w, pid)
    issue(w, v)
    for sql in ("UPDATE invoices SET grand = 1", "UPDATE invoice_lines SET amount = 1", "DELETE FROM invoice_lines", "DELETE FROM invoices", "UPDATE entries SET note = 'x'", "DELETE FROM entry_lines", "UPDATE entry_lines SET amount = 5"):
        with pytest.raises(Exception, match="cannot be|never"):
            w.con.execute(sql)
    with pytest.raises(Problem, match="Only a draft"):
        bill.save_invoice(w.con, w.u("pm"), pid, {"pos": "36", "supply": "3001", "rev": ONE(w, "invoices", v)["rev"]}, [{"order_line_id": 2, "qty": "1"}], v)


def test_advance_retention_and_receipts(w):
    pid, cid = project(w, [section(), item(qty="100", rate="1000", cost="700"), section("it"), item(qty="100", rate="1000", cost="700")])
    acc = w.u("acc")
    R = lambda docs=(), **k: bill.save_money(w.con, acc, "Receipt", {"party_id": cid, "dated": ahead(0), "account": "2402", "mode": "UPI", **k}, docs)  # noqa: E731
    R(amount="50000", ref="A1", project_id=pid)
    with pytest.raises(Problem, match="already recorded"):
        R(amount="50000", ref="A1", project_id=pid)
    measure(w, pid)
    with pytest.raises(Problem, match="exceeds the advance"):
        bill_done(w, pid, advance="50001")
    v = bill_done(w, pid, advance="20000")
    issue(w, v)
    inv = ONE(w, "invoices", v)
    assert (inv["taxable"], inv["grand"], inv["retention"], inv["advance"]) == (10000000, 11800000, 500000, 2000000)
    t = balanced(w)
    assert t[2301] == 9300000 and t[2302] == 500000 and t[1401] == -3000000
    with pytest.raises(Problem, match="Only"):
        R([("invoice", v, "93001")], amount="93001", ref="A2")
    with pytest.raises(Problem, match="not allocated to any bill"):
        R([("invoice", v, "100")], amount="200", ref="A2")
    R([("invoice", v, "93000"), ("retention", v, "1000")], amount="62000", tds="2000", advance_used="30000", ref="A2")
    t = balanced(w)
    assert 2301 not in t and 1401 not in t and t[2302] == 400000 and t[2517] == 200000 and t[2402] == 11200000
    m = w.con.execute("SELECT * FROM moneys ORDER BY id").fetchall()
    with pytest.raises(Problem, match="already adjusted"):
        bill.decide_money(w.con, acc, m[0]["id"], {"to": "Reversed", "reason": "x", "rev": m[0]["rev"]})
    bill.decide_money(w.con, acc, m[1]["id"], {"to": "Reversed", "reason": "Bounced", "rev": m[1]["rev"]})
    t = balanced(w)
    assert t[2301] == 9300000 and t[1401] == -3000000


def test_credit_notes(w):
    pid, cid = project(w, [section(), item(qty="10", rate="100.01", cost="70")])
    measure(w, pid, 1)
    v = bill_done(w, pid)
    issue(w, v)
    C = lambda **r: bill.save_credit(w.con, w.u("acc"), v, {"note": "x"}, [{"pos": "0", **r}])  # noqa: E731
    for bad in ({"qty": "11"}, {"amount": "1000.11"}, {"qty": "1", "amount": "1"}, {"qty": "0"}):
        with pytest.raises(Problem):
            C(**bad)
    a, b = C(qty="4"), C(qty="8")
    issue(w, a)
    with pytest.raises(Problem, match="exceeds the invoice balance"):
        issue(w, b)
    issue(w, C(qty="6"))
    t = balanced(w)
    assert 2301 not in t and 2302 not in t and t[3001] == -100010 and t[3007] == 100010 and t.get(1411, 0) == 0
    assert plan.order_lines(w.con, pid)[0]["billed"] == 0, "credited work can be billed again"
    issue(w, bill_done(w, pid))


def test_a_credit_note_after_payment_becomes_an_advance(w):
    pid, cid = project(w, [section(), item(qty="10", rate="100", cost="70")])
    measure(w, pid, 1)
    v = bill_done(w, pid)
    issue(w, v)
    bill.save_money(w.con, w.u("acc"), "Receipt", {"party_id": cid, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "1130", "ref": "1"}, [("invoice", v, "1130")])
    issue(w, bill.save_credit(w.con, w.u("acc"), v, {"note": "x"}, [{"pos": "0", "qty": "5"}]))
    t = balanced(w)
    assert 2301 not in t and 2302 not in t and t[1401] == -54000 and bill.advance_left(w.con, "Receipt", cid) == 54000


def test_payments_need_a_second_person_and_cannot_pay_twice(w):
    v = vendor(w)
    b, why = buy.save_bill(w.con, w.u("acc"), {"vendor_id": v, "bill_no": "1", "bill_date": ahead(0)}, po_rows([(5101, "hq", "Rent", "1", "150000", "0")]))
    assert why == ["No purchase order reference"]
    buy.decide_bill(w.con, w.u("owner"), b, {"to": "Posted", "rev": ONE(w, "vbills", b)["rev"]})
    P = lambda amt, by="acc", ref="r": bill.save_money(w.con, w.u(by), "Payment", {"party_id": v, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": amt, "ref": ref}, [("vbill", b, amt)])  # noqa: E731
    m, wait = P("150000", "owner")
    assert wait
    with pytest.raises(Problem, match="no outstanding balance"):
        P("10")
    with pytest.raises(Problem, match="second person"):
        bill.decide_money(w.con, w.u("owner"), m, {"to": "Posted", "rev": 1})
    with pytest.raises(Problem, match="Reverse the payment"):
        buy.decide_bill(w.con, w.u("acc"), b, {"to": "Cancelled", "reason": "x", "rev": ONE(w, "vbills", b)["rev"]})
    bill.decide_money(w.con, w.u("admin"), m, {"to": "Posted", "rev": 1})
    t = balanced(w)
    assert t == {2402: -15000000, 5101: 15000000}


def test_opening_balances_and_paying_them(w):
    cid, v = w.customer("Old Customer"), vendor(w)
    rows = [{"account": "2402", "line": "hq", "dr": "1000"}, {"account": "2301", "line": "in", "customer_id": cid, "dr": "500"}, {"account": "1302", "line": "in", "vendor_id": v, "cr": "300"}, {"account": "1001", "line": "hq", "cr": "1200"}]
    with pytest.raises(Problem, match="Only the Owner"):
        books.journal(w.con, w.u("acc"), {"dated": ahead(0), "note": "x", "opening": "yes"}, rows)
    books.journal(w.con, w.u("owner"), {"dated": ahead(0), "note": "From the CA", "opening": "yes"}, rows)
    bill.save_money(w.con, w.u("acc"), "Receipt", {"party_id": cid, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "500", "ref": "1"}, [("copening", cid, "500")])
    bill.save_money(w.con, w.u("acc"), "Payment", {"party_id": v, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "300", "ref": "2"}, [("vopening", v, "300")])
    assert balanced(w) == {1001: -120000, 2402: 120000}


def test_journals_cannot_move_money_or_touch_customers(w):
    J = lambda rows, **k: books.journal(w.con, w.u("acc"), {"dated": ahead(0), "note": "x", **k}, rows)  # noqa: E731
    for rows in ([{"account": "2402", "line": "hq", "cr": "5"}, {"account": "5101", "line": "hq", "dr": "5"}], [{"account": "2301", "line": "in", "dr": "5"}, {"account": "3001", "line": "in", "cr": "5"}], [{"account": "5101", "line": "hq", "dr": "5"}, {"account": "1437", "line": "hq", "cr": "4"}],
                 [{"account": "5101", "dr": "5", "cr": "5"}, {"account": "1437", "cr": "5"}], [{"account": "4001", "line": "hq", "dr": "5"}, {"account": "1437", "cr": "5"}], [{"account": "5101", "line": "hq", "dr": "5"}]):
        with pytest.raises(Problem):
            J(rows)
    J([{"account": "2402", "cr": "5"}, {"account": "2401", "dr": "5"}])
    e = J([{"account": "4001", "line": "in", "dr": "5"}, {"account": "1437", "cr": "5"}], reverse="yes")
    assert w.con.execute("SELECT COUNT(*) FROM entries WHERE reverses = ?", (e,)).fetchone()[0] == 1
    with pytest.raises(Problem, match="already reversed"):
        books.reverse(w.con, w.u("acc"), e, {"reason": "x", "dated": ahead(0)})
    balanced(w, ahead(40))


# ------------------------------------------------------------------ month end
def test_closing_a_month(w):
    first = date.today().replace(day=1)
    end = (first - timedelta(days=1))
    pid, _ = project(w, [section(), item(qty="10")], since=70)
    o = plan.order_lines(w.con, pid)[0]
    plan.measure(w.con, w.u("site"), pid, MultiDict([("day", end.isoformat()), ("order_line_id", o["id"]), ("qty", "4"), ("place", "")]))
    f = {"upto": end.isoformat()}
    with pytest.raises(Problem, match="month-end entry is not posted"):
        books.close(w.con, w.u("acc"), f)
    books.post_month_end(w.con, w.u("acc"), f)
    assert balanced(w, end.isoformat())[2601] == 60000 and 2601 not in balanced(w), "it restored to nothing the next day"
    assert books.post_month_end(w.con, w.u("acc"), f) is None, "a second time adds nothing"
    plan.measure(w.con, w.u("site"), pid, MultiDict([("day", end.isoformat()), ("order_line_id", o["id"]), ("qty", "1"), ("place", "found late")]))
    with pytest.raises(Problem, match="only the difference"):
        books.close(w.con, w.u("acc"), f)
    books.post_month_end(w.con, w.u("acc"), f)
    assert balanced(w, end.isoformat())[2601] == 75000 and 2601 not in balanced(w), "only the difference was added"
    books.close(w.con, w.u("acc"), f)
    with pytest.raises(Problem, match="closed up to"):
        books.journal(w.con, w.u("acc"), {"dated": end.isoformat(), "note": "late"}, [{"account": "5101", "dr": "5"}, {"account": "1437", "cr": "5"}])
    with pytest.raises(Problem, match="closed up to"):
        buy.save_bill(w.con, w.u("acc"), {"vendor_id": vendor(w), "bill_no": "1", "bill_date": end.isoformat()}, po_rows([(5101, "hq", "Rent", "1", "10", "0")]))
    with pytest.raises(Problem, match="Reason"):
        books.reopen(w.con, w.u("owner"), {})
    books.reopen(w.con, w.u("owner"), {"reason": "Missed bill"})
    assert db.get_setting(w.con, "books")["locked_to"] < end.isoformat()


def test_bank_lines_and_opening_balances_keep_customers_and_vendors_by_bill(w):
    v = vendor(w)
    acc, ow = w.u("acc"), w.u("owner")
    books.read_statement(w.con, acc, 2402, [(ahead(-1), "NEFT", "", -50000)])
    for code in (1401, 2501, 2502, 1403, 2301):
        with pytest.raises(Problem, match="Receipts or Payments"):
            books.from_statement(w.con, acc, 1, {"account": code})
    e = books.journal(w.con, ow, {"dated": ahead(-1), "note": "start", "opening": "yes"}, [{"account": "1302", "line": "hq", "vendor_id": v, "cr": "1000"}, {"account": "1061", "dr": "1000"}])
    with pytest.raises(Problem, match="Only the Owner"):
        books.reverse(w.con, acc, e, {"reason": "x"})
    m, _ = bill.save_money(w.con, acc, "Payment", {"party_id": v, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "400", "ref": "O1"}, [("vopening", v, "400")])
    with pytest.raises(Problem, match="Reverse that first"):
        books.reverse(w.con, ow, e, {"reason": "x"})
    bill.decide_money(w.con, acc, m, {"to": "Reversed", "reason": "x", "rev": ONE(w, "moneys", m)["rev"]})
    books.reverse(w.con, ow, e, {"reason": "x"})
    assert 1302 not in balanced(w)


def test_what_is_short_shows_as_still_to_order(w):
    pid, _ = project(w, [section(), item(qty="10")])
    pm, v = w.u("pm"), vendor(w)
    buy.needs_from_order(w.con, pm, pid)
    n = buy.needs_of(w.con, pid)[0]
    st = lambda: (lambda x: (x["status"], x["ordered"], x["got"]))(buy.needs_of(w.con, pid)[0])  # noqa: E731

    def order(q):
        o = buy.save_po(w.con, pm, {"kind": "Purchase", "vendor_id": v, "project_id": pid, "due": ahead(3)}, [{**po_rows([(4003, "in", "Board", q, "50", "18")])[0], "need_id": n["id"]}])
        order_ok(w, o)
        return o, buy.po_lines(w.con, o)[0]["id"]
    a, la = order("6")
    buy.receive(w.con, w.u("site"), a, {"day": ahead(0)}, [{"po_line_id": la, "qty": "2"}])
    assert st() == ("Part Ordered", 6, 2), "4 are not ordered yet, although some have come"
    b, lb = order("4")
    assert st() == ("Part Received", 10, 2)
    buy.move_po(w.con, pm, a, {"to": "Closed", "reason": "short", "rev": ONE(w, "pos", a)["rev"]})
    assert st() == ("Part Ordered", 6, 2), "the 4 that will never come are to be ordered again"


def test_a_vendor_credit_note_takes_back_cost_gst_and_what_we_owe(w):
    pid, _ = project(w, [section(), item(qty="10")])
    v, acc = vendor(w, gstin="36AAMCV3708M1ZS"), w.u("acc")
    b, _ = buy.save_bill(w.con, acc, {"vendor_id": v, "project_id": pid, "bill_no": "7", "bill_date": ahead(0)}, po_rows([(4003, "in", "Board", "10", "100", "18")]))
    R = lambda: ONE(w, "vbills", b)["rev"]  # noqa: E731
    x = buy.credit_bill(w.con, acc, b, {"note_no": "CN1", "reason": "2 broken", "amount": "200", "rev": R()})
    t = balanced(w)
    assert (t[4003], t[1302], t[2514]) == (80000, -94400, 14400)
    buy.seen_in_2b(w.con, acc, b, {"rev": R()})
    g = books.gst_report(w.con, ahead(-40), ahead(0))
    assert g["credit"] == [7200, 7200, 0] and g["wait"] == [0, 0, 0] and 2514 not in balanced(w)
    with pytest.raises(Problem, match="retained"):
        buy.cancel_credit(w.con, acc, x, {"reason": "x", "rev": 1})
    bill.save_money(w.con, acc, "Payment", {"party_id": v, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "944", "ref": "Q"}, [("vbill", b, "944")])
    with pytest.raises(Problem, match=r"balance on this bill is ₹800"):
        buy.credit_bill(w.con, acc, b, {"note_no": "CN2", "reason": "x", "amount": "801", "rev": R()})
    y = buy.credit_bill(w.con, acc, b, {"note_no": "CN2", "reason": "all", "amount": "800", "rev": R()})
    t = balanced(w)
    assert t[2501] == 94400 and 4003 not in t and 2511 not in t and 1302 not in t, "already paid, so it is kept as an advance with the vendor"
    buy.cancel_credit(w.con, acc, y, {"reason": "wrong", "rev": 1})
    assert 2501 not in balanced(w)


def test_what_is_sent_back_can_come_again_and_is_not_paid_for(w):
    pid, _ = project(w, [section(), item(qty="10")])
    pm, v = w.u("pm"), vendor(w)
    o = buy.save_po(w.con, pm, {"kind": "Purchase", "vendor_id": v, "project_id": pid, "due": ahead(3)}, po_rows([(4003, "in", "Board", "10", "50", "18")]))
    order_ok(w, o)
    ln_ = buy.po_lines(w.con, o)[0]
    buy.receive(w.con, pm, o, {"day": ahead(0)}, [{"po_line_id": ln_["id"], "qty": "10"}])
    buy.use_stock(w.con, pm, pid, {"kind": "Returned", "note": "bent", "day": ahead(0), "po_line_id": ln_["id"], "qty": "3"})
    assert ONE(w, "pos", o)["status"] == "Part Received" and buy.got_by_line(w.con, o)[ln_["id"]] == 7
    row = {**{k: ln_[k] for k in ("account", "line", "descr", "unit", "rate", "gst_pct")}, "qty": "10", "po_line_id": ln_["id"]}
    assert any("exceeds received quantity" in x for x in buy.save_bill(w.con, w.u("acc"), {"vendor_id": v, "po_id": o, "bill_no": "1", "bill_date": ahead(0)}, [row])[1])
    buy.receive(w.con, pm, o, {"day": ahead(0)}, [{"po_line_id": ln_["id"], "qty": "3"}])
    assert ONE(w, "pos", o)["status"] == "Received" and buy.stock(w.con, pid)[0]["left"] == 10
    less = lambda q, **k: buy.receive(w.con, pm, o, {"day": ahead(0), **k}, [{"po_line_id": ln_["id"], "qty": q}])  # noqa: E731
    with pytest.raises(Problem, match="Enter in the note"):
        less("-4")
    use = lambda q, kind="Used": buy.use_stock(w.con, pm, pid, {"kind": kind, "note": "wrong", "day": ahead(0), "po_line_id": ln_["id"], "qty": q})  # noqa: E731
    with pytest.raises(Problem, match="10 is already billed"):
        less("-4", note="miscounted")
    b = w.con.execute("SELECT * FROM vbills").fetchone()
    buy.decide_bill(w.con, w.u("acc"), b["id"], {"to": "Cancelled", "reason": "x", "rev": b["rev"]})
    use("8")
    with pytest.raises(Problem, match="only 2 is left at site"):
        less("-4", note="miscounted")
    with pytest.raises(Problem, match="between -8"):
        use("-9")
    use("-6")
    less("-4", note="miscounted")
    assert ONE(w, "pos", o)["status"] == "Part Received" and buy.stock(w.con, pid)[0]["left"] == 4
    use("-3", "Returned")
    assert buy.got_by_line(w.con, o)[ln_["id"]] == 9 and buy.stock(w.con, pid)[0]["left"] == 7


def test_an_unused_advance_goes_back_before_a_project_closes(w):
    pid, cid = project(w, [section(), item(qty="10")])
    acc = w.u("acc")
    bill.save_money(w.con, acc, "Receipt", {"party_id": cid, "project_id": pid, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "250000", "ref": "A"}, [])
    assert any("advance is unadjusted" in x for x in plan.before_close(w.con, ONE(w, "projects", pid)))
    f = {"dated": ahead(0), "account": "2402", "mode": "UPI", "ref": "B", "reason": "Work stopped"}
    with pytest.raises(Problem, match="exceeds the advance"):
        bill.refund(w.con, acc, pid, {**f, "amount": "250001"})
    m, wait = bill.refund(w.con, acc, pid, {**f, "amount": "250000"})
    assert wait and balanced(w)[1401] == -25000000
    with pytest.raises(Problem, match="exceeds the advance"):
        bill.refund(w.con, acc, pid, {**f, "ref": "C", "amount": "1"})
    bill.decide_money(w.con, w.u("owner"), m, {"to": "Posted", "rev": 1})
    t = balanced(w)
    assert 1401 not in t and 2402 not in t and not any("advance" in x for x in plan.before_close(w.con, ONE(w, "projects", pid)))


def test_statements_with_one_amount_column(w):
    from apex.pages_money import statement_rows
    t = "Bank of X\nDate,Particulars,Chq No,Amount,Dr / Cr,Balance\n05/12/2026,UPI A,1,\"1,200.50\",CR,1\n06/12/2026,RENT,2,80,Dr,1\n07/12/2026,ODD,3,5,,1\n"
    assert [(d, a) for d, _, _, a in statement_rows(t.encode(), "s.csv")] == [("2026-12-05", 120050), ("2026-12-06", -8000)]
    with pytest.raises(Problem, match="permitted range"):
        statement_rows(b"Date,Narration,Debit,Credit\n05/12/2026,x,999999999999,\n", "s.csv")


def test_half_characters_do_not_stop_a_save(w):
    assert sales.text("a\ud800b", "x") == "ab"


def test_money_that_is_not_from_a_customer_and_money_a_vendor_returns(w):
    acc, v = w.u("acc"), vendor(w)
    pid, _ = project(w)
    f = {"dated": ahead(0), "account": "2402", "mode": "Bank transfer"}
    m, wait = bill.save_money(w.con, acc, "Receipt", {**f, "amount": "1000000", "ref": "CAP", "note": "Share capital"}, [], [{"account": "1001", "line": "hq", "amount": "1000000"}])
    t = balanced(w)
    assert not wait and t[2402] == 100000000 and t[1001] == -100000000
    with pytest.raises(Problem, match="by name"):
        bill.save_money(w.con, acc, "Receipt", {**f, "amount": "1", "ref": "Z", "note": "x"}, [], [{"account": "2301", "line": "in", "amount": "1"}])
    bill.save_money(w.con, acc, "Payment", {**f, "party_id": v, "project_id": pid, "amount": "50000", "ref": "ADV"}, [])
    assert "Vendor Refund" in w.client("acc").get(f"/vendors/{v}").text
    with pytest.raises(Problem, match="exceeds the advance"):
        bill.vendor_refund(w.con, acc, v, {**f, "amount": "50000.01", "ref": "R", "reason": "x"})
    b = bill.vendor_refund(w.con, acc, v, {**f, "amount": "20000", "ref": "R", "reason": "Order stopped"})
    assert balanced(w)[2501] == 3000000 and w.client("acc").get(f"/money/{b}").status_code == 200
    bill.decide_money(w.con, acc, b, {"to": "Reversed", "reason": "x", "rev": ONE(w, "moneys", b)["rev"]})
    assert balanced(w)[2501] == 5000000
    c = w.client("acc")
    assert c.get("/receipts/new?office=yes").status_code == 200 and "Share capital" in c.get("/receipts").text
    bill.decide_money(w.con, acc, m, {"to": "Reversed", "reason": "x", "rev": ONE(w, "moneys", m)["rev"]})
    assert 1001 not in balanced(w)


def test_priced_papers_and_comments_stay_with_people_who_may_see_them(w):
    pid, _ = project(w)
    files.add(w.con, w.u("pm"), w.app.config["DATA"], "customer_order", pid, [("PO.pdf", b"%PDF-1.4 x")])
    fid = w.con.execute("SELECT id FROM files").fetchone()[0]
    assert w.client("site").get(f"/files/{fid}").status_code == 403 and w.client("acc").get(f"/files/{fid}").status_code == 200
    assert "PO.pdf" not in w.client("site").get(f"/projects/{pid}/order").text and "PO.pdf" in w.client("pm").get(f"/projects/{pid}/order").text
    c = w.client("pm")
    x = plan.save_change(w.con, w.u("pm"), pid, {"title": "x", "reason": "x"}, [{"line": "in", "descr": "x", "qty": "1", "unit": "nos.", "cost": "1", "rate": "2", "gst_pct": "18"}])
    assert "cannot open this page" in w.post(c, f"/comments/change/{x}", {"text": "hi", "for_id": str(w.u("site")["id"])}, follow_redirects=True).text


def test_excel_takes_any_words(w):
    import io as io_

    from openpyxl import load_workbook

    from apex import export
    odd = ["99-Abc-2026", "31-Feb-2026", "--5.0", "=1+1", "₹-5", "₹1,23,456.50", "-₹35,000", "04-Dec-2026", "a\x07b", "1,,2", "26-27", "0012", "", None, {"t": "+x"}]
    ws = load_workbook(io_.BytesIO(export.book([("A/b:*", ["t"], ["x"], [[o] for o in odd])]))).worksheets[0]
    got = [ws.cell(i, 1).value for i in range(4, 4 + len(odd))]
    assert got[3] == "=1+1" and ws.cell(7, 1).data_type == "s" and got[5] == 123456.5 and got[6] == -35000 and got[7].isoformat()[:10] == "2026-12-04" and got[11] == "0012" and got[0] == "99-Abc-2026"


def test_profit_moves_to_retained_earnings_in_a_new_year(w):
    y = date.today().year - (date.today().month < 4)
    old, new = f"{y}-03-31", f"{y}-04-01"
    books.journal(w.con, w.u("acc"), {"dated": old, "note": "x"}, [{"account": "3204", "cr": "100"}, {"account": "1437", "dr": "100"}])
    t = {r["code"]: r["total"] for r in books.trial_balance(w.con, old)}
    assert t[3204] == -10000
    t = {r["code"]: r["total"] for r in books.trial_balance(w.con, new)}
    assert 3204 not in t and t[1061] == -10000
    balanced(w)


def test_tampering_shows(w):
    works(w, project(w)[0])
    assert books.broken_seal(w.con) is None
    w.con.execute("DROP TRIGGER entry_lines_no_update")
    w.con.execute("UPDATE entry_lines SET amount = amount + 1 WHERE id = 3")
    assert books.broken_seal(w.con) == w.con.execute("SELECT number FROM entries WHERE id = (SELECT entry_id FROM entry_lines WHERE id = 3)").fetchone()[0]


# ------------------------------------------------------------------ bank, e-invoice, files
def test_bank_statement(w):
    acc = w.u("acc")
    pid, cid = project(w)
    bill.save_money(w.con, acc, "Receipt", {"party_id": cid, "project_id": pid, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "500", "ref": "UTR123456"}, [])
    rows = [(ahead(0), "NEFT UTR123456 ABC", "", 50000), (ahead(0), "Charge", "", -500), (ahead(0), "Charge", "", -500)]
    assert books.read_statement(w.con, acc, 2402, rows) == (3, 1) and books.read_statement(w.con, acc, 2402, rows) == (0, 0), "reading it twice adds nothing"
    books.from_statement(w.con, acc, 2, {"account": "6002", "line": "hq"})
    with pytest.raises(Problem, match="reconciled with the bank"):
        bill.decide_money(w.con, acc, 1, {"to": "Reversed", "reason": "x", "rev": ONE(w, "moneys", 1)["rev"]})
    books.match(w.con, acc, 1, "")
    bill.decide_money(w.con, acc, 1, {"to": "Reversed", "reason": "x", "rev": ONE(w, "moneys", 1)["rev"]})
    assert balanced(w)[6002] == 500


@pytest.mark.parametrize("head", [["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"], ["Txn Date", "Value Date", "Description", "Ref No./Cheque No.", "Debit", "Credit", "Balance"]])
def test_statement_files(head):
    from apex.pages_money import statement_rows
    r1 = {"Date": "05/12/26", "Txn Date": "5 Dec 2026", "Narration": "NEFT A", "Description": "NEFT A", "Withdrawal Amt.": "", "Debit": " ", "Deposit Amt.": "1,200.50", "Credit": "1,200.50"}
    r2 = {"Date": "06/12/26", "Txn Date": "6 Dec 2026", "Narration": "=cmd", "Description": "=cmd", "Withdrawal Amt.": "80", "Debit": "80.00", "Deposit Amt.": "", "Credit": ""}
    text = "HDFC BANK\nAccount,123\n\n" + "\n".join(",".join(f'"{c}"' for c in row) for row in (head, [r1.get(h, "") for h in head], [r2.get(h, "") for h in head], ["Total", *[""] * 6]))
    assert [(d, a) for d, _, _, a in statement_rows(text.encode(), "s.csv")] == [("2026-12-05", 120050), ("2026-12-06", -8000)]


def test_einvoice_file_and_reply(w):
    pid, _ = project(w, gstin="29AAGCB7383J1Z4", state="29")
    measure(w, pid)
    v = bill_done(w, pid, pos="29")
    issue(w, v)
    inv = ONE(w, "invoices", v)
    d = bill.einvoice(w.con, inv)[0]
    val, items = d["ValDtls"], d["ItemList"]
    assert d["DocDtls"]["No"] == inv["number"] and d["BuyerDtls"]["Pos"] == "29" and d["SellerDtls"]["Pin"] == 501301
    assert round(sum(i["AssAmt"] for i in items), 2) == val["AssVal"] and round(sum(i["IgstAmt"] for i in items), 2) == val["IgstVal"] and round(val["AssVal"] + val["IgstVal"] + val["RndOffAmt"], 2) == val["TotInvVal"]
    qr = "h." + base64.urlsafe_b64encode(json.dumps({"data": json.dumps({"DocNo": inv["number"]})}).encode()).decode().rstrip("=") + ".s"
    good = json.dumps({"Irn": "a" * 64, "AckNo": 112, "AckDt": "2026-12-25 10:00:00", "SignedQRCode": qr}).encode()
    for bad in (b"x", b"[]", b"{}", good.replace(b"a" * 64, b"short"), json.dumps([{}, {}]).encode(), good.replace(qr.encode(), b"z" * 60)):
        with pytest.raises(Problem):
            bill.read_reply(w.con, w.u("acc"), v, bad)
    bill.read_reply(w.con, w.u("acc"), v, good)
    assert ONE(w, "invoices", v)["irn"] == "a" * 64
    r = w.client("acc").get(f"/invoices/{v}/pdf")
    assert r.status_code == 200 and len(r.data) > 20000


def test_files_are_checked_kept_and_backed_up(w, tmp_path):
    pid, _ = project(w)
    data = w.app.config["DATA"]
    add = lambda *u: files.add(w.con, w.u("pm"), data, "project", pid, u)  # noqa: E731
    for bad in (("a.exe", b"MZ"), ("a.pdf", b"no"), ("a.jpg", b"no"), ("a.txt", b""), ("..\\..\\x.html", b"<script>")):
        with pytest.raises(Problem):
            add(bad)
    add(("../../etc/ok.jpg", photo()), ("b.txt", b"hi"))
    rows = files.of(w.con, "project", pid)[pid]
    assert [r["name"] for r in rows] == ["ok.jpg", "b.txt"]
    second = tmp_path / "second"
    copy = backup.daily(w.path, data / "backups", str(second))
    assert backup.copy_files(data, second) >= 2 and backup.copy_files(data, second) == 0
    backup.mark_second(second)                                    # Apex marks its own second place, and trusts only that
    fresh = tmp_path / "fresh" / "apex.db"
    fresh.parent.mkdir()
    backup.restore(second / copy.name, fresh)
    assert files.where(fresh.parent, rows[1]["sha"]).read_bytes() == b"hi", "a new PC gets the photos too"


# ------------------------------------------------------------------ random work
@pytest.mark.parametrize("seed", range(1, int(os.environ.get("APEX_SEEDS", 5)) + 1))
def test_months_of_random_work(w, seed):
    rnd, c, U = random.Random(seed), w.con, w.u
    P = [project(w, [x for k in rnd.sample(["in", "it", "re", "co"], 2) for x in [section(k)] + [item(qty=str(rnd.randint(1, 90)), cost=str(rnd.randint(50, 900)), rate=str(rnd.randint(900, 1500)) + ".37", gst=rnd.choice(["5", "18"])) for _ in range(3)]],
                 disc=rnd.choice(["0", "4"]), since=120, state=rnd.choice(["36", "29"]), po=f"R{i}") for i in range(3)]
    V = [vendor(w, name="A Traders", gstin="36AAMCV3708M1ZS"), vendor(w, name="B Works", kind="Subcontractor", tds_kind="Contractors", tds_pct="2"), vendor(w, name="C Small", msme="Micro", gstin="29AAGCB7383J1Z4", state_code="29")]
    done = refused = 0
    people = ["owner", "owner2", "admin", "acc", "pm", "site"]

    def pick(t, where="1 = 1"):
        r = c.execute(f"SELECT * FROM {t} WHERE {where} ORDER BY RANDOM() LIMIT 1").fetchone() if False else None
        rows = c.execute(f"SELECT * FROM {t} WHERE {where} ORDER BY id").fetchall()
        if not rows:
            raise Problem("none")
        return r or rnd.choice(rows)

    for back in range(100, -1, -1):
        d = ahead(-back)
        for _ in range(rnd.randint(4, 9)):
            by, (pid, cid) = U(rnd.choice(people)), rnd.choice(P)

            def do_measure(pid=pid, by=by, d=d):
                m = MultiDict([("day", d)])
                for o in plan.order_lines(c, pid):
                    m.add("order_line_id", o["id"])
                    m.add("qty", str(rnd.choice(["", "1", "2.5", "-0.5"])))
                    m.add("place", "")
                plan.measure(c, by, pid, m)

            def do_po(pid=pid, by=by, d=d):
                k = rnd.choice(["Purchase", "Work"])
                buy.save_po(c, by, {"kind": k, "vendor_id": rnd.choice(V), "project_id": rnd.choice([pid, ""]), "dated": d, "due": ahead(-back + 9), "retention_pct": rnd.choice(["0", "5"])},
                            po_rows([(rnd.choice([4001, 4101, 5101, 2002]), rnd.choice(["in", "it"]), "Thing", str(rnd.randint(1, 20)), f"{rnd.randint(1, 900)}.{rnd.randint(10, 99)}", rnd.choice(["0", "5", "18"])) for _i in range(2)]))

            def do_move(by=by):
                o = pick("pos", "status IN ('Draft', 'Waiting For Approval', 'Approved', 'Sent')")
                buy.move_po(c, by, o["id"], {"to": rnd.choice({"Draft": ["Submit"], "Waiting For Approval": ["Approved", "Draft"], "Approved": ["Sent"]}.get(o["status"], ["Cancelled", "Closed"] if rnd.random() < .1 else ["none"])), "rev": o["rev"], "reason": "x"})

            def do_receive(by=by, d=d):
                o = pick("pos", "status IN ('Sent', 'Part Received', 'Received')")
                buy.receive(c, by, o["id"], {"day": d, "note": "x"}, [{"po_line_id": x["id"], "qty": str(rnd.randint(-2 if rnd.random() < .2 else 0, int(x["qty"]))), "rejected": "0"} for x in buy.po_lines(c, o["id"])])

            def do_bill(by=by, d=d):
                o = pick("pos", "status IN ('Sent', 'Part Received', 'Received')")
                got, billed = buy.got_by_line(c, o["id"]), buy.billed_by_line(c, o["id"])
                rows = [{**{k: x[k] for k in ("account", "line", "descr", "unit", "rate", "gst_pct")}, "qty": str(got.get(x["id"], 0) - billed.get(x["id"], 0) + (rnd.random() < .1)), "po_line_id": x["id"]} for x in buy.po_lines(c, o["id"]) if got.get(x["id"], 0) - billed.get(x["id"], 0) > 0]
                sub = o["vendor_id"] == V[1]
                buy.save_bill(c, by, {"vendor_id": o["vendor_id"], "po_id": o["id"], "bill_no": str(rnd.randint(1, 400)), "bill_date": d, "tds_kind": "Contractors" if sub else "", "tds": "1" if sub else "", "retention": "0.55" if rnd.random() < .3 else "", "reverse_charge": "yes" if rnd.random() < .1 else ""}, rows)

            def do_decide(by=by):
                b = pick("vbills", "status <> 'Cancelled'")
                buy.decide_bill(c, by, b["id"], {"to": "Posted" if b["status"] != "Posted" else rnd.choice(["Cancelled", "none", "none"]), "reason": "x" if rnd.random() < .3 or b["status"] != "Posted" else "", "rev": b["rev"]})

            def do_2b(by=by, d=d):
                b = pick("vbills", "status = 'Posted' AND in_2b = ''")
                buy.seen_in_2b(c, by, b["id"], {"day": d, "rev": b["rev"]})

            def do_invoice(pid=pid, by=by, d=d):
                rows = [{"order_line_id": o["id"], "qty": f"{max(Decimal(0), o['done'] - o['billed']):f}", "hsn": "9954"} for o in plan.order_lines(c, pid)]
                held = sum(bill.advance_held(c, pid).values())
                bill.save_invoice(c, by, pid, {"dated": d, "pos": rnd.choice(["36", "29"]), "supply": rnd.choice(["3001", "3003"]), "retention_pct": rnd.choice(["0", "5", "7.5"]), "retention_due": ahead(100), "advance": f"{min(held, 5000) / 100:.2f}"}, rows)

            def do_issue(by=by):
                v = pick("invoices", "status = 'Draft'")
                bill.issue(c, by, v["id"], {"rev": v["rev"]})

            def do_credit(by=by, d=d):
                v = pick("invoices", "status = 'Issued' AND kind = 'Invoice'")
                bill.save_credit(c, by, v["id"], {"dated": d, "note": "x"}, [{"pos": str(rnd.randint(0, 5)), "qty": rnd.choice(["1", "0.5"])}])

            def do_money(cid=cid, pid=pid, by=by, d=d):
                side = rnd.choice(["Receipt", "Payment"])
                party = cid if side == "Receipt" else rnd.choice(V)
                docs = [(x["kind"], x["id"], f"{x['left'] / (100 * rnd.choice([1, 1, 2])):.2f}") for x in bill.open_docs(c, side, party) if x["left"] > 0 and rnd.random() < .6]
                total = sum(Decimal(x[2]) for x in docs)
                adv = bill.advance_left(c, side, party) if rnd.random() < .3 else 0
                use = min(Decimal(max(adv, 0)) / 100, total)
                more = 0 if use else rnd.choice([0, 0, 500])
                bill.save_money(c, by, side, {"party_id": party, "project_id": pid if more else "", "dated": d, "account": "2402", "mode": "UPI", "amount": f"{total - use + more:.2f}", "ref": str(rnd.random()), "advance_used": f"{use:.2f}" if use else ""}, docs)

            def do_money2(by=by):
                m = pick("moneys", "status <> 'Reversed'")
                bill.decide_money(c, by, m["id"], {"to": "Posted" if m["status"] != "Posted" else rnd.choice(["Reversed", "x", "x"]), "reason": "x" if rnd.random() < .4 else "", "rev": m["rev"]})

            def do_close(by=by):
                e = date.fromisoformat(d).replace(day=1) - timedelta(days=1)
                f = {"upto": e.isoformat()}
                books.post_month_end(c, by, f)
                books.close(c, by, f)

            def do_stock(pid=pid, by=by, d=d):
                s = buy.stock(c, pid)
                if not s:
                    raise Problem("none")
                buy.use_stock(c, by, pid, {"kind": rnd.choice(["Used", "Wastage", "Returned"]), "day": d, "note": "x", "po_line_id": rnd.choice(s)["id"], "qty": str(rnd.choice([1, 2, 3, 6, -1, -2]))})

            def do_vcredit(by=by, d=d):
                b = pick("vbills", "status = 'Posted'")
                left = b["taxable"] - sum(x["amount"] for x in buy.credits_of(c, b["id"]))
                buy.credit_bill(c, by, b["id"], {"note_no": str(rnd.random())[:9], "dated": d, "reason": "x", "rev": b["rev"], "amount": f"{(left if rnd.random() < .3 else rnd.randint(1, max(1, left))) / 100:.2f}"})

            def do_vcancel(by=by):
                x = pick("vcredits", "status = 'Posted'")
                buy.cancel_credit(c, by, x["id"], {"reason": "x", "rev": x["rev"]})

            def do_refund(pid=pid, by=by, d=d):
                held = sum(bill.advance_held(c, pid).values())
                bill.refund(c, by, pid, {"dated": d, "amount": f"{held * rnd.choice([.5, 1, 1.2]) / 100:.2f}", "account": "2402", "mode": "UPI", "ref": str(rnd.random()), "reason": "x"})

            def do_vrefund(by=by, d=d):
                v = rnd.choice(V)
                bill.vendor_refund(c, by, v, {"dated": d, "amount": f"{bill.advance_left(c, 'Payment', v) * rnd.choice([.5, 1, 1.1]) / 100:.2f}", "account": "2402", "mode": "UPI", "ref": str(rnd.random()), "reason": "x"})
            jobs = [do_vrefund, do_vcredit, do_vcredit, do_vcancel, do_refund, do_measure, do_measure, do_po, do_po, do_move, do_move, do_move, do_receive, do_receive, do_bill, do_bill, do_decide, do_2b, do_invoice, do_issue, do_issue, do_credit, do_money, do_money, do_money2, do_stock, do_close]
            try:
                rnd.choice(jobs)()
                done += 1
            except Problem:
                refused += 1
        if back % 25 == 0:
            balanced(w)
    assert done > 220 and refused > 40, (done, refused)
    t = balanced(w)
    n = lambda q: c.execute(f"SELECT COUNT(*) FROM {q}").fetchone()[0]  # noqa: E731
    did = {"issued": n("invoices WHERE status = 'Issued'"), "credits": n("invoices WHERE kind = 'Credit Note' AND status = 'Issued'"), "bills": n("vbills WHERE status = 'Posted'"), "receipts": n("moneys WHERE kind = 'Receipt'"), "payments": n("moneys WHERE kind = 'Payment'"), "used": n("money_for WHERE amount < 0"),
           "months": n("history WHERE kind = 'books' AND action = 'Closed'"), "reversed": n("entries WHERE reverses IS NOT NULL"), "vendor credits": n("vcredits"), "refunds": n("money_for WHERE doc_kind = 'refund'")}
    print(did)
    ids = lambda sql, *a: [r[0] for r in c.execute(sql, a)]  # noqa: E731
    for v in c.execute("SELECT * FROM invoices WHERE status = 'Issued' AND kind = 'Invoice'").fetchall():
        paid = sum(ids("SELECT x.amount FROM money_for x JOIN moneys m ON m.id = x.money_id WHERE x.doc_kind = 'invoice' AND x.doc_id = ? AND m.status = 'Posted'", v["id"]))
        ret = sum(ids("SELECT x.amount FROM money_for x JOIN moneys m ON m.id = x.money_id WHERE x.doc_kind = 'retention' AND x.doc_id = ? AND m.status = 'Posted'", v["id"]))
        cn = sum(ids("SELECT grand FROM invoices WHERE against_id = ? AND status = 'Issued'", v["id"]))
        kept = -sum(ids("SELECT l.amount FROM entry_lines l JOIN entries e ON e.id = l.entry_id JOIN invoices i ON e.kind = 'invoice' AND i.id = e.ref_id WHERE i.against_id = ? AND l.account = 1401", v["id"]))
        a, b = (list(books.owed(c, k, v["id"], (x,)).values()) for k, x in (("invoice", books.CUSTOMERS), ("retention", books.RETENTION)))
        assert sum(a) + sum(b) == v["grand"] - v["advance"] - paid - ret - cn + kept and sum(a) >= 0 and sum(b) >= 0
        rows = bill.lines_of(c, v["id"])
        assert sum(x["amount"] for x in rows) == v["taxable"] and v["taxable"] + v["cgst"] + v["sgst"] + v["igst"] + v["round_off"] == v["grand"] and v["grand"] % 100 == 0 and v["cgst"] == v["sgst"]
    for b in c.execute("SELECT * FROM vbills").fetchall():
        paid = sum(ids("SELECT x.amount FROM money_for x JOIN moneys m ON m.id = x.money_id WHERE x.doc_kind = 'vbill' AND x.doc_id = ? AND m.status = 'Posted'", b["id"]))
        left = -sum(books.owed(c, "vbill", b["id"], books.PAYABLES).values())
        less = sum(ids("SELECT total - advance FROM vcredits WHERE vbill_id = ? AND status = 'Posted'", b["id"]))
        assert sum(ids("SELECT amount FROM vcredits WHERE vbill_id = ? AND status = 'Posted'", b["id"])) <= b["taxable"]
        assert left == (b["payable"] - paid - less if b["status"] == "Posted" else 0) and left >= 0 and b["approved_by"] != b["entered_by"]
        assert not b["needs_ok"] or b["status"] != "Posted" or b["approved_by"], "nothing over a limit slipped through"
    for m in c.execute("SELECT * FROM moneys").fetchall():
        assert m["approved_by"] != m["entered_by"] and (m["amount"] < 10_000_000 or m["kind"] == "Receipt" or m["status"] != "Posted" or m["approved_by"])
    for pid, cid in P:
        for o in plan.order_lines(c, pid):
            assert 0 <= o["billed"] <= o["qty_d"] and 0 <= o["done"] <= o["qty_d"]
        assert all(s["left"] >= 0 for s in buy.stock(c, pid)) and not c.execute("SELECT line, account FROM entry_lines WHERE account IN (1401, 2501, 2502) GROUP BY account, line, project_id, party_kind, party_id, doc_id HAVING SUM(amount) * (CASE account WHEN 1401 THEN 1 ELSE -1 END) > 0").fetchall(), "no advance is below zero on any line"
        if os.environ.get("APEX_TRACE"):
            [print(tuple(r)) for r in c.execute("SELECT e.id, e.kind, e.ref_id, e.dated, e.note, l.line, l.project_id, l.amount, e.reverses FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE l.account = 1401 AND l.party_id = ? ORDER BY e.id", (cid,))]
        assert bill.advance_left(c, "Receipt", cid) >= 0
    for v in V:
        assert bill.advance_left(c, "Payment", v) >= 0
    for kind in ("Invoice", "Credit Note"):
        r = c.execute("SELECT number, dated FROM invoices WHERE kind = ? AND number IS NOT NULL ORDER BY dated, number", (kind,)).fetchall()
        assert [int(x["number"].rsplit("/", 1)[1]) for x in r] == list(range(1, len(r) + 1)), "numbers have no gaps and follow the dates"
    out = -sum(t.get(a, 0) for a in books.OUT)
    g = books.gst_report(c, "2000-01-01", ahead(0))
    assert sum(g["out"][1:]) == out, "the GST report equals the ledger"
    assert sum(g["wait"]) == t.get(2514, 0) and sum(g["credit"]) == sum(t.get(a, 0) for a in books.IN)
    assert sum(x["total"] for x in books.ages(c, "customers", ahead(0))) == t.get(2301, 0) and sum(x["total"] for x in books.ages(c, "vendors", ahead(0))) == -sum(t.get(a, 0) for a in books.PAYABLES)
    res = {r["name"]: r["total"] for r in books.results(c, books.year_start(ahead(0)), ahead(0))}
    assert res["Profit after tax"] == -sum(v for k, v in t.items() if 3000 <= k < 7000)
    lock = db.get_setting(c, "books")["locked_to"]
    assert not lock or not c.execute("SELECT 1 FROM entries e JOIN history h ON h.kind = 'books' AND h.action = 'Closed' WHERE e.dated <= ? AND e.at > h.at AND ? = '' LIMIT 1", (lock, lock)).fetchone()
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and not c.execute("PRAGMA foreign_key_check").fetchall()


def test_impossible_totals_are_stopped(w):
    pid, _ = project(w)
    with pytest.raises(Problem, match="1,000 crore"):
        buy.save_po(w.con, w.u("pm"), {"kind": "Purchase", "vendor_id": vendor(w), "project_id": pid, "due": ahead(1)}, po_rows([(4003, "in", "Board", "9999999", "999999", "0")]))
    with pytest.raises(Problem, match="1,000 crore"):
        plan.save_change(w.con, w.u("pm"), pid, {"title": "x", "reason": "x"}, [{"line": "in", "descr": "x", "qty": "9999999", "unit": "nos.", "cost": "1", "rate": "999999", "gst_pct": "18"}])


# ------------------------------------------------------------------ points of the independent review that live in these older pages
def test_work_begun_needs_only_the_days_that_are_left(w):                        # row 79
    pid, _ = project(w, [section(), item()], days=60)
    ts = plan.tasks_of(w.con, pid)
    t = next(x for x in ts if any(x["id"] in y["waits"] for y in ts) and x["waits"])
    before = t["waits"][0]
    with db.tx(w.con):
        w.con.execute("UPDATE tasks SET start = ?, finish = ?, status = 'In Progress', done_pct = 80 WHERE id = ?", (ahead(-20), ahead(5), t["id"]))
    by = {x["t"]["id"]: x for x in plan.outlook(w.con, ONE(w, "projects", pid))["tasks"]}
    n = plan.length(date.fromisoformat(ahead(-20)), date.fromisoformat(ahead(5)), plan.off_days(w.con))
    assert plan.length(by[t["id"]]["ls"], by[t["id"]]["lf"], plan.off_days(w.con)) == -(-n * 20 // 100)
    assert by[before]["lf"] >= by[before]["ef"] or by[before]["critical"]


def test_extra_work_belongs_to_its_project(w):                                   # row 80
    a, _ = project(w, [section(), item()], po="A")
    b, _ = project(w, [section(), item()], po="B")
    f, rows = {"title": "More", "reason": "Asked by mail", "days": "0"}, [{"kind": "item", "line": "in", "descr": "X", "unit": "nos.", "qty": "1", "cost": "1", "rate": "2", "gst_pct": "18"}]
    cid = plan.save_change(w.con, w.u("pm"), a, f, rows)
    rev = ONE(w, "changes", cid)["rev"]
    with pytest.raises(Problem, match="another project"):
        plan.save_change(w.con, w.u("pm"), b, {**f, "rev": rev}, rows, cid)
    assert plan.save_change(w.con, w.u("pm"), a, {**f, "rev": rev}, rows, cid) == cid
