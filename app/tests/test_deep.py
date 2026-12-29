# ruff: noqa: F811 - s is a fixture of test_trade.py
"""Months of random work with every tax case at once: advances for services, reverse charge both ways, refunds, debit notes, retention claims, payments of tax. After each step the GST
figures, the ledger and the documents must agree to the paisa."""
import os
import random
from decimal import Decimal

import pytest
from test_trade import CUST, VEND, day, s, sums, total  # noqa: F401 - s is a fixture

from apex import advance, bill, books, bridge, db
from apex.db import Problem
from apex.practice import line, lines_of, part

SAY = os.environ.get("APEX_SAY")


def reports_agree(s):
    """The reports a return and a review are made from, against the ledger."""
    ask = lambda n: s.do("owner", "run_report", n, {"from": day(-400), "to": day(400)})["totals"]  # noqa: E731
    P = bridge.P
    due = [-total(s, a) for a in books.OUT]
    held = total(s, advance.PAID)
    for name in ("sales_register", "hsn_summary"):
        t = ask(name)
        assert sum(P(t[k]) for k in ("cgst", "sgst", "igst")) == sum(due) - held, (name, t, due, held)
    assert P(ask("receivables")["balance"]) == total(s, 2301)
    assert P(ask("retention").get("retention_held")) == total(s, 2302)
    b = ask("order_book")
    assert abs(P(b["taxable"]) - P(b["billed"]) - P(b["balance"])) < 100 or any(o["status"] in ("Closed", "Cancelled") for o in s.trade.store().load_docs("orders", None)[0]), b


def taxes(s):
    """GST in the ledger against the documents and the return."""
    from core import billing
    con, store = s.con, s.trade.store()
    bal = lambda accts: [total(s, a) for a in accts]  # noqa: E731
    want = [0, 0, 0]
    for b in store.load_docs("invoices", None)[0]:
        if b.get("status") == "Issued" and b.get("kind") in ("invoice", "ra_bill", "credit_note"):
            for x in b["abstract"]["tax_rows"] if b["kind"] == "ra_bill" else bridge.tax_rows(b):
                want[{"C": 0, "S": 1, "I": 2}[x["label"][0]]] += (-1 if b["kind"] == "credit_note" else 1) * bridge.P(x["amount"])
    held = total(s, advance.PAID)
    g = books.gst_report(con, day(-400), day(0))
    due = [-x for x in bal(books.OUT)]
    assert sum(due) == sum(want) + held, (due, want, held)
    assert due[0] == due[1] or want[0] != want[1], (due, want)
    assert [a + b - c for a, b, c in zip(g["out"][1:], g["adv"][1:], g["adv_back"][1:], strict=True)] == due, ("return", g["out"], g["adv"], g["adv_back"], due)
    assert g["credit"] == bal(books.IN), ("credit", g["credit"], bal(books.IN))
    assert bal(books.RCM_WAIT) == [max(0, -x) for x in bal(books.RCM)]
    # the tax held on each advance is the share of it that is still open
    recs = {r["id"]: r for r in store.load_docs("payments", None)[0]}
    issued = [b for b in store.load_docs("invoices", None)[0] if b.get("status") == "Issued"]
    near = Decimal(0)
    for m in con.execute("SELECT a.*, m.ext, m.status FROM advance_tax a JOIN moneys m ON m.id = a.money_id"):
        left = advance._open(con, m["money_id"])
        tax = m["cgst"] + m["sgst"] + m["igst"]
        assert 0 <= left <= tax, (dict(m), left, [tuple(x) for x in con.execute("SELECT e.id, e.kind, e.ref_id, e.reverses, l.amount, e.dated, e.note FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE l.account = 2519 AND l.doc_id = ?", (m["money_id"],))], [tuple(x) for x in con.execute("SELECT * FROM advance_use")])
        r = recs[m["ext"]]
        if m["status"] != "Posted" or r["status"] == "Cancelled":
            assert left == 0, dict(m)
            continue
        if not m["mobilisation"]:
            near += abs(left - Decimal(tax) * bridge.P(billing.receipt_balance(r, issued)) / m["advance"])
    return near


@pytest.mark.parametrize("seed", range(1, int(os.environ.get("APEX_SEEDS", 3)) + 1))
def test_every_tax_case_at_random(s, seed):
    rnd = random.Random(seed * 7919)
    P2 = lambda a, b: f"{rnd.uniform(a, b):.2f}"  # noqa: E731
    with db.tx(s.con):
        db.put_setting(s.con, s.who("owner"), "limits", {**db.get_setting(s.con, "limits"), "pay_value": "9999999999"})
    custs = [{**CUST, "name": n, "state_code": st, "gstin": ""} for n, st in (("One Co", "36"), ("Two Co", "29"))]
    vends = [{**VEND, "name": "V Local", "gstin": "", "state_code": "36"}, {**VEND, "name": "V Away", "gstin": "", "state_code": "29"}]
    orders, bills, recs, vbs, pays, done, refused = [], [], [], [], [], {}, 0
    order_of = lambda: s.trade.store().get_doc("orders", rnd.choice(orders)["id"])  # noqa: E731

    def new_order():
        its = [part("A")]
        for _ in range(rnd.randint(1, 3)):
            its.append({**line(rnd.choice(["cam", "fix", "cat"]), P2(2, 30)), "rate": P2(100, 9000)})
        o = s.do("sales", "new_order", "VA")
        o.update(customer=dict(rnd.choice(custs)), subject="R", items=its, sline=rnd.choice(["it", "in", "co"]), date=day(-60), cust_po_no="PO/R", payment_terms="30 days")
        orders.append(s.agree("order", s.do("sales", "save_order", o)))

    def receipt():
        o = rnd.choice(orders)
        r = s.do("accounts", "new_bill", "receipt", "VA")
        amt, against = Decimal(P2(50, 200000)), []
        if rnd.random() < .5:
            for x in s.do("accounts", "open_bills", o["customer"]["name"])["bills"][:2]:
                a = min(Decimal(x["balance"]), amt - sum(Decimal(y["amount"]) for y in against)).quantize(Decimal("0.01"))
                if a > 0:
                    against.append({"doc_id": x["id"], "amount": str(a), "tds": "0"})
        r.update(customer=dict(o["customer"]), amount=str(amt), date=day(-rnd.randint(2, 40)), ref=f"R{len(recs)}", so_id=o["id"] if rnd.random() < .85 else "", allocations=against)
        r["advance"] = {"type": rnd.choice(["advance", "mobilisation"]), "service_pct": rnd.choice(["0", "33.33", "100", "100", ""]), "gst_pct": rnd.choice(["18", "5", "", "0"]), "sac": "9954"}
        recs.append(s.do("accounts", "save_bill", "receipt", r))

    def invoice():
        o = order_of()
        b = s.bill("invoice", o, {x["line_id"]: P2(.1, 6) for x in lines_of(o) if rnd.random() < .8}, day(-1), allow_excess=True, reverse_charge="Yes" if rnd.random() < .15 else "No")
        av = s.do("accounts", "get_bill", "invoice", b["id"]).get("_advances") or []
        left, adj = Decimal(b["totals"]["grand_total"]), []
        for x in rnd.sample(av, min(len(av), rnd.randint(0, 3))):
            v = (min(Decimal(x["available"]), left) * Decimal(rnd.choice(["0.31", "1", "1"]))).quantize(Decimal("0.01"))
            if v > 0:
                adj.append({"receipt_id": x["receipt_id"], "receipt_no": x["receipt_no"], "amount": str(v)})
                left -= v
        b["advance_adjustments"] = adj
        bills.append(s.issue(s.do("accounts", "save_bill", "invoice", b)))

    def ra():
        o = order_of()
        for b in s.trade.store().load_docs("invoices", None)[0]:
            if b["kind"] == "ra_bill" and b["status"] == "Draft":
                s.do("accounts", "delete_bill", "ra_bill", b["id"])
        bills.append(s.issue(s.bill("ra_bill", o, {x["line_id"]: P2(.1, 6) for x in lines_of(o) if rnd.random() < .8}, day(-1), retention_pct=rnd.choice(["0", "5"]), mob_adv_pct=rnd.choice(["0", "20", "100"]),
                                    tds_it_pct=rnd.choice(["0", "2"]), tds_gst_pct=rnd.choice(["0", "2"]), final_bill=rnd.random() < .2)))

    def credit():
        b = rnd.choice(bills)
        c = s.do("accounts", "credit_note_from_invoice", b["id"])
        x = rnd.choice([x for x in lines_of(c) if bridge.D(x.get("qty"))])
        x["qty"] = f"{bridge.D(x['qty']) * Decimal(rnd.choice(['0.5', '1'])):.2f}"
        c.update(items=[x], reason=rnd.choice(["Rate difference", "Goods returned"]), date=day(0))
        c = s.agree("credit_note", s.do("accounts", "save_bill", "credit_note", c))
        s.issue({**c, "date": day(0)})

    def refund():
        o = rnd.choice(orders)
        pid = s.project(o)["id"]
        held = sum(bill.advance_held(s.con, pid).values()) if hasattr(bill, "advance_held") else 0
        amt = Decimal(max(held, 100)) / 100 * Decimal(rnd.choice(["0.37", "1"]))
        bill.refund(s.con, s.who("accounts"), pid, {"dated": day(0), "account": "2402", "mode": "Bank transfer", "ref": f"F{rnd.random()}", "reason": "Reduced", "amount": f"{amt:.2f}"})

    def undo_refund():
        m = rnd.choice(s.con.execute("SELECT * FROM moneys WHERE ext IS NULL AND kind = 'Payment' AND status = 'Posted'").fetchall())
        bill.decide_money(s.con, s.who("owner"), m["id"], {"to": "Reversed", "rev": m["rev"], "reason": "Returned"})

    def vendor_bill():
        base = Decimal(P2(50, 60000))
        v = rnd.choice(vends)
        row = s.con.execute("SELECT * FROM vendors WHERE name = ?", (v["name"],)).fetchone()
        rc = row and row["rcm_pct"] not in ("", "0")
        gst = Decimal(0) if rc else (base * Decimal("0.18")).quantize(Decimal("0.01"))
        vbs.append(s.vendor_bill(None, f"B{len(vbs)}", day(-9), base, gst, vendor=dict(v), cost_account=rnd.choice(["5101", "4001"]), sline=rnd.choice(["re", "it"])))
        if not rc and rnd.random() < .5:
            from apex import buy
            row = s.con.execute("SELECT * FROM vbills WHERE ext = ?", (vbs[-1]["id"],)).fetchone()
            buy.seen_in_2b(s.con, s.who("accounts"), row["id"], {"rev": row["rev"], "dated": day(-1)})

    def make_rcm():
        from werkzeug.datastructures import MultiDict

        from apex import tax
        r = rnd.choice(s.con.execute("SELECT * FROM vendors").fetchall())
        tax.save_vendor(s.con, s.who("accounts"), r["id"], MultiDict({"rev": r["rev"], "kind": r["kind"], "msme": "", "tds_kind": "", "tds_pct": "0", "rcm_pct": rnd.choice(["0", "18"]), "pay_days": "30"}))

    def debit_note():
        b = rnd.choice(vbs)
        d = s.do("accounts", "new_debit_note", b["id"])
        x = d["items"][0]
        x["rate"] = b["taxable"]
        x["qty"], d["reason"], d["date"] = f"{Decimal(str(x.get('qty') or 1)) * Decimal(rnd.choice(['0.2', '1'])) or 1:.2f}", "Rate difference", day(-1)
        d = s.do("accounts", "save_debit_note", d)
        s.do("accounts", "issue_debit_note", d["id"])

    def pay():
        b = rnd.choice(vbs)
        p = s.do("accounts", "get_vendor_bill", b["id"]).get("_pay")
        if not p:
            raise IndexError("cancelled")
        bal = Decimal(p["balance"])
        pays.append(s.pay(b["vendor"], b, (bal * Decimal(rnd.choice(["0.4", "1"]))).quantize(Decimal("0.01")), day(-2), f"P{len(pays)}"))

    def pay_rcm():
        owe = {a: -total(s, a) for a in books.RCM}
        rows = [{"account": str(a), "line": "hq", "dr": f"{Decimal(v) / 100 * Decimal(rnd.choice(['0.5', '1'])):.2f}", "cr": "", "project_id": ""} for a, v in owe.items() if v > 1]
        t = sum(Decimal(x["dr"]) for x in rows)
        books.journal(s.con, s.who("accounts"), {"dated": day(0), "note": "GST challan"}, [*rows, {"account": "2515", "line": "hq", "dr": "", "cr": str(t), "project_id": ""}])

    def undo():
        k = rnd.random()
        if k < .35:
            b = rnd.choice(bills)
            if SAY:
                print("   cancel", b["kind"], b["doc_no"], b.get("advance_adjustments"))
            s.do("owner", "cancel_bill", b["kind"], b["id"], "Entered twice")
        elif k < .6:
            s.do("owner", "cancel_bill", "receipt", rnd.choice(recs)["id"], "Entered twice")
        elif k < .8:
            s.do("owner", "set_vbill_status", rnd.choice(vbs)["id"], "Cancelled", "Entered twice")
        else:
            s.do("owner", "set_vpay_status", rnd.choice(pays)["id"], "Cancelled", "Returned")
    new_order()
    new_order()
    jobs = [new_order, receipt, invoice, ra, credit, refund, undo_refund, vendor_bill, make_rcm, debit_note, pay, pay_rcm, undo]
    for n in range(int(os.environ.get("APEX_STEPS", 50))):
        f = rnd.choices(jobs, [1, 7, 6, 4, 3, 3, 1, 4, 1, 2, 2, 1, 4])[0]
        try:
            f()
            done[f.__name__] = done.get(f.__name__, 0) + 1
        except (IndexError, Problem) as e:
            refused += 1
            if SAY:
                print(n, f.__name__, type(e).__name__, str(e)[:170])
        except Exception as e:  # noqa: BLE001 - StorageError of the vendored part
            if type(e).__name__ != "StorageError":
                raise
            refused += 1
            if SAY:
                print(n, f.__name__, str(e)[:170])
            assert "not in the accounts" not in str(e) and "An error occurred" not in str(e), (f.__name__, e)
        else:
            if SAY:
                print(n, f.__name__, "ok")
        sums(s)
        near = taxes(s)
        assert near < 40 * max(1, len(recs)), near
    reports_agree(s)
    if SAY:
        print(done, refused)
