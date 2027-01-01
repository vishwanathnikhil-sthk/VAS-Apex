# ruff: noqa: F811 - s is a fixture of test_trade.py
"""The points of the independent review that touch money, tried on whole documents (rows 1, 2, 6 to 9, 31 to 48, 71 to 76, 94, 95)."""
from decimal import Decimal

import pytest
from conftest import PW
from test_trade import CUST, VEND, day, job, s, sums, total  # noqa: F401 - s is a fixture

from apex import access, books, bridge, buy, db
from apex.practice import line, lines_of
from core import billing, logistics, orders, purchase

D = Decimal


def ask(s, who, name, *args):
    return s.trade.call("key-" + who, s.who(who), "PC", name, list(args))


def test_a_bill_is_issued_only_by_issuing_it(s):                                 # row 1
    o = job(s)
    b = s.do("manager", "bill_from_order", "invoice", o["id"], [{"line_id": lines_of(o)[0]["line_id"], "qty": "1"}])
    b.update(date=day(-2), status="Issued", doc_no="VA/FAKE/1", issued_by="Nobody")
    b = s.do("manager", "save_bill", "invoice", b)
    assert b["status"] == "Draft" and not b.get("doc_no") and not b.get("issued_by")
    assert not ask(s, "manager", "issue_bill", "invoice", b["id"], {"date": day(-2)})["ok"]


def test_a_cancelled_proforma_stays_cancelled(s):                                # rows 2, 95
    o = job(s)
    p = s.do("accounts", "bill_from_order", "proforma", o["id"], [{"line_id": lines_of(o)[0]["line_id"], "qty": "1"}])
    p = s.do("accounts", "save_bill", "proforma", {**p, "date": day(-2)})
    s.do("owner", "cancel_bill", "proforma", p["id"], "Not required")
    assert not ask(s, "accounts", "save_bill", "proforma", {**p, "status": "Issued"})["ok"]
    assert not ask(s, "owner", "cancel_bill", "proforma", p["id"], "Again")["ok"]
    assert s.trade.store().get_doc("proforma", p["id"])["status"] == "Cancelled"


def test_a_bill_that_disappears_leaves_the_books(s):                             # row 6
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 2}, day(-8)))
    assert total(s, 2301) > 0
    s.trade.store().delete_doc("invoices", b["id"])
    link = s.app.config["BRIDGE"]
    link.all()
    assert total(s, 2301) == 0 and total(s, 3007) == 0 and total(s, 3001) + total(s, 3002) == 0
    rows = s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    link.all(), link.all()
    assert s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == rows    # looked at again, nothing is posted twice (row 76)


def test_books_made_again_from_nothing_agree(s):                                 # row 7
    o = job(s)
    r = s.receipt(CUST, 50000, day(-18), "A1", o)
    b = s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 4}, day(-8), advance_adjustments=[{"receipt_id": r["id"], "doc_no": r["doc_no"], "amount": "20000"}])
    s.issue(b)
    sums(s)
    by = [tuple(x) for x in s.con.execute("SELECT account, line, SUM(amount) FROM entry_lines GROUP BY 1, 2 HAVING SUM(amount) <> 0 ORDER BY 1, 2")]
    folder = s.app.config["DATA"]
    s.con.close()
    from apex.practice import PEOPLE, WORDS, Steps
    from apex.web import create_app
    for f in folder.glob("apex.db*"):
        f.rename(f.with_name("old-" + f.name))
    db.upgrade(folder / "apex.db")                                               # a database that has the documents, and nothing that was made from them
    old = db.connect(folder / "old-apex.db")
    docs = old.execute("SELECT * FROM docs").fetchall()
    old.close()
    con = db.connect(folder / "apex.db")
    con.executemany("INSERT INTO docs VALUES (?,?,?,?)", [tuple(x) for x in docs])
    con.close()
    st = Steps(create_app(folder))
    with db.tx(st.con):
        for u, n, r_ in PEOPLE:
            if not st.who(u):
                access.add_user(st.con, None, u, n, r_, WORDS, must_change=False)
    st.app.config["BRIDGE"].all()
    again = [tuple(x) for x in st.con.execute("SELECT account, line, SUM(amount) FROM entry_lines GROUP BY 1, 2 HAVING SUM(amount) <> 0 ORDER BY 1, 2")]
    assert again == by
    s.con = st.con


def test_a_debit_note_agrees_in_the_gst_report(s):                               # row 8
    o = job(s)
    po = s.vendor_po(VEND, o, [line("cam", 10, rate="5000", so_line=lines_of(o)[0]["line_id"])], day(-15), day(-5))
    s.got(po, 10, day(-9), "C1")
    b = s.vendor_bill(po, "TC/1", day(-8), 50000, 9000)
    d = s.do("accounts", "new_debit_note", b["id"])
    d["items"][0]["qty"], d["reason"], d["date"] = "1", "Other", day(-3)
    d = s.do("accounts", "save_debit_note", d)
    assert not d.get("doc_no")                                                   # row 146: a draft has no number
    d = s.do("accounts", "issue_debit_note", d["id"])
    assert "/DN/" in d["doc_no"]
    row = lambda: s.con.execute("SELECT amount, cgst, status FROM vcredits").fetchone()  # noqa: E731
    assert tuple(row()) == (500000, 45000, "Posted")
    s.do("owner", "cancel_debit_note", d["id"], "Found it")
    assert row()["status"] != "Posted"
    sums(s)


def test_one_line_cannot_be_credited_twice(s):                                   # rows 9, 46
    order = {"items": [{"type": "item", "line_id": "a", "desc": "It", "qty": 10, "rate": 100}]}
    twice = {"kind": "invoice", "items": [{"type": "item", "so_line": "a", "desc": "It", "qty": 6, "rate": 100}] * 2}
    assert billing.over_billing(twice, order, [])
    dc = {"items": [{"type": "item", "so_line": "a", "desc": "It", "qty": 6}] * 2}
    assert any(logistics.dc_checks(dc, order, []))


def test_an_issued_po_can_be_amended_and_is_approved_again(s):                   # rows 31, 36
    o = job(s)
    a = lines_of(o)[0]
    po = s.vendor_po(VEND, o, [line("cam", 4, rate="5000", so_line=a["line_id"])], day(-15), day(-5))
    s.got(po, 2, day(-9), "C1")
    pid = s.project(o)["id"]
    assert [r["left"] for r in buy.stock(s.con, pid)] == [2]                      # what came is at site and can be used
    n = s.do("manager", "amend_vendor_po", po["id"])
    n["items"][0]["qty"] = "6"
    n = s.do("manager", "save_vendor_doc", "vendor_po", n, n.get("version"))
    assert n["doc_no"].endswith("-A1") and n["status"] == "Draft"
    s.do("manager", "set_vendor_status", "vendor_po", n["id"], "Issued", {})
    sums(s)


def test_an_advance_is_not_used_twice_or_taken_away(s):                          # row 32
    o = job(s)
    r = s.receipt(CUST, 20000, day(-18), "A1", o)
    use = [{"receipt_id": r["id"], "doc_no": r["doc_no"], "amount": "20000"}]
    a, w = lines_of(o)
    b1 = s.bill("invoice", o, {a["line_id"]: 4}, day(-8), advance_adjustments=use)
    got = ask(s, "accounts", "save_bill", "invoice", {**s.do("accounts", "bill_from_order", "invoice", o["id"], [{"line_id": w["line_id"], "qty": "1"}]), "date": day(-7), "advance_adjustments": use})
    s.issue(b1)
    if got["ok"]:
        assert not ask(s, "accounts", "issue_bill", "invoice", got["data"]["id"], {"date": day(-7)})["ok"]
    assert not ask(s, "owner", "cancel_bill", "receipt", r["id"], "x y z")["ok"]
    sums(s)


def test_receipts_and_payments_add_up(s):                                        # rows 33, 72
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 1}, day(-8)))
    r = {**s.do("accounts", "new_bill", "receipt", "VA"), "customer": dict(CUST), "amount": "1000", "date": day(-5), "ref": "X"}
    for al in ([{"doc_id": b["id"], "amount": "-100", "tds": "200"}], [{"doc_id": b["id"], "amount": "800", "tds": "0"}] * 2, [{"doc_id": b["id"], "amount": "5000", "tds": "0"}]):
        assert not ask(s, "accounts", "save_bill", "receipt", {**r, "allocations": al})["ok"], al
    vb = s.vendor_bill(None, "R/1", day(-3), 1000, 0, vendor={"name": "Landlord", "state_code": "36"}, cost_account="5101")
    p = s.do("accounts", "new_vendor_payment", "Landlord", vb["id"])
    p.update(amount="1600", date=day(-2), mode="NEFT / RTGS", ref="V", allocations=[{"bill_id": vb["id"], "amount": "800", "tds": "0"}] * 2)
    assert not ask(s, "accounts", "save_vendor_payment", p)["ok"]
    sums(s)


def test_a_revision_never_writes_over_a_quotation(s):                            # row 34
    q = s.do("sales", "new_quote", "VA")
    q.update(customer=dict(CUST), subject="One", sline="it", items=[line("cam", 1)], date=day(-3))
    q = s.do("sales", "save_quote", q, None, False)
    other = s.do("sales", "save_quote", {**s.do("sales", "new_quote", "VA"), "customer": dict(CUST), "subject": "Two", "sline": "it", "items": [line("cat", 5)], "date": day(-3)}, None, False)
    ask(s, "sales", "save_quote", {**q, "id": other["id"], "base_no": q["base_no"], "rev": 1}, None, True)
    now = s.trade.store().get_quote(other["id"])
    assert now["quote_no"] == other["quote_no"]


def test_a_credit_on_a_bill_with_retention(s):                                   # row 37
    o = job(s)
    a = lines_of(o)[0]
    b = s.issue(s.bill("ra_bill", o, {a["line_id"]: 5}, day(-12), retention_pct="5", mob_adv_pct="0", tds_it_pct="0"))
    s.receipt(CUST, D(b["abstract"]["net_payable"]), day(-10), "P", against=[(b, D(b["abstract"]["net_payable"]), 0)])
    c = s.do("accounts", "credit_note_from_invoice", b["id"])
    c["items"] = [{**x, "qty": "1"} for x in c["items"] if x.get("so_line") == a["line_id"]]
    c["reason"], c["date"] = "Goods returned", day(-2)
    s.issue({**s.agree("credit_note", s.do("accounts", "save_bill", "credit_note", c)), "date": day(-2)})
    assert total(s, 2301) == 0 and total(s, 2302) == 0 and total(s, 1401) < 0      # paid in full: the retention goes first, the rest is an advance
    sums(s)


def test_a_vendor_that_changes_class_is_still_settled(s):                        # row 38
    vb = s.vendor_bill(None, "R/1", day(-6), 1000, 0, vendor=dict(VEND), cost_account="5101")
    was = {a: total(s, a) for a in (1301, 1302, 1303, 1304)}
    with db.tx(s.con):
        s.con.execute("UPDATE vendors SET kind = 'Subcontractor', msme = 1")
    s.pay(VEND, vb, 1000, day(-2), "V1")
    assert sum(was.values()) == -100000 and all(total(s, a) == 0 for a in was)


def test_a_vendor_bill_that_is_corrected(s):                                     # rows 39, 75
    vb = s.vendor_bill(None, "R/1", day(-6), 1000, 180.01, vendor=dict(VEND), cost_account="5101")
    with db.tx(s.con):
        s.con.execute("UPDATE vbills SET in_2b = ''")
    b = s.con.execute("SELECT cgst, sgst, igst FROM vbills").fetchone()
    assert b["cgst"] == b["sgst"] == 9000 and b["igst"] == 0
    s.do("owner", "set_vbill_status", vb["id"], "Cancelled", "Typed wrongly")
    assert total(s, 2514) == 0 and total(s, 5101) == 0
    sums(s)


def test_an_advance_with_no_order_behind_it(s):                                  # row 41
    s.receipt(CUST, 1000, day(-5), "NO-ORDER")
    sums(s)
    assert total(s, 1401) == -100000


def test_a_vendor_advance_can_be_taken_back(s):                                  # rows 42, 73
    p = s.do("accounts", "new_vendor_payment", VEND["name"], None)
    p.update(vendor=dict(VEND), amount="5000", date=day(-4), mode="NEFT / RTGS", ref="ADV", allocations=[])
    p = s.agree("vendor_payment", s.do("accounts", "save_vendor_payment", p))
    s.do("accounts", "set_vpay_status", p["id"], "Paid", "")
    assert total(s, 2501) + total(s, 2502) == 500000
    s.do("owner", "set_vpay_status", p["id"], "Cancelled", "Returned")
    assert total(s, 2501) + total(s, 2502) == 0 == total(s, 2402)
    sums(s)


def test_goods_received_again(s):                                                # row 74
    o = job(s)
    po = s.vendor_po(VEND, o, [line("cam", 4, rate="5000", so_line=lines_of(o)[0]["line_id"])], day(-15), day(-5))
    g = s.got(po, 2, day(-9), "C1")
    s.do("owner", "cancel_grn", g["id"], "Wrong count")
    assert s.con.execute("SELECT COALESCE(SUM(CAST(qty AS REAL)), 0) FROM grn_lines").fetchone()[0] == 0
    s.got(po, 3, day(-8), "C2")
    assert s.con.execute("SELECT SUM(CAST(qty AS REAL)) FROM grn_lines").fetchone()[0] == 3


def test_a_document_of_a_closed_month(s):                                        # row 76
    o = job(s)
    r = s.receipt(CUST, 1000, day(-60), "A1", o)
    last = day(-40)[:8] + "01"
    from datetime import date, timedelta
    shut = (date.fromisoformat(last) - timedelta(days=1)).isoformat()
    if shut < r["date"]:
        shut = r["date"]
    with db.tx(s.con):
        db.put_setting(s.con, s.who("owner"), "books", {"locked_to": shut})
    n = s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    assert not ask(s, "accounts", "save_bill", "receipt", {**r, "amount": "900"}, r["version"])["ok"]
    s.app.config["BRIDGE"].all()
    assert s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == n and not bridge.waiting(s.con)


def test_supply_and_installation_are_counted_by_part():                          # row 43
    o = {"items": [{"type": "item", "line_id": "a", "qty": 10, "rate": 100, "inst_rate": 20}]}
    b = {"kind": "ra_bill", "status": "Issued", "items": [{"type": "item", "so_line": "a", "ra_part": "supply", "qty": 10, "rate": 100}]}
    r = orders.line_status(o, [b])["rows"][0]
    assert D(r["billed"]) < 10
    b["items"].append({"type": "item", "so_line": "a", "ra_part": "inst", "qty": 10, "rate": 20})
    assert D(orders.line_status(o, [b])["rows"][0]["billed"]) == 10


def test_tax_on_goods_sent_straight_to_the_site():                               # row 44
    po = {"vendor": {"state_code": "29"}, "deliver_state": "29"}                  # billed to us in 36: IGST, wherever it is unloaded
    assert purchase.po_tax_mode(po, "36") == "INTER"
    assert purchase.po_tax_mode({"vendor": {"state_code": "36"}, "deliver_state": "29"}, "36") == "INTRA"


def test_hsn_table_agrees_with_the_bill():                                       # row 47
    doc = {"items": [{"type": "item", "hsn": "8517", "unit": u, "qty": q, "rate": r, "gst_pct": g} for u, q, r, g in (("Nos", 3, "33.33", 40), ("Mtr", 7, "11.11", 40), ("Nos", 1, "0.55", 18))], "tax_mode": "INTRA"}
    from core import calc
    doc["totals"] = calc.compute(doc)
    rows = billing.hsn_summary(doc, "INTRA")
    assert "E+" not in str(rows)
    assert sum(D(r["taxable"]) for r in rows) == D(doc["totals"]["taxable"])
    assert sum(D(r["cgst"]) + D(r["sgst"]) + D(r["igst"]) for r in rows) == D(doc["totals"]["total_tax"])


def test_only_refunds_that_were_paid_count(s):                                   # row 71
    o = job(s)
    r = s.receipt(CUST, 5000, day(-9), "A1", o)
    pid = s.project(o)["id"]
    con = s.con
    with db.tx(con):
        cid = s.project(o)["customer_id"]
        con.execute("INSERT INTO moneys (number, kind, dated, party_kind, party_id, project_id, account, amount, mode, status, entered_by, status_at, created_at) SELECT 'PAY/X', 'Payment', ?, 'customer', ?, ?, 2402, 100000, 'Bank transfer', 'Waiting For Approval', 1, ?, ?", (day(-2), cid, pid, day(0), day(0)))
    s.app.config["BRIDGE"]._back = None
    assert not s.app.config["BRIDGE"].refunded(r["id"])


def test_details_of_an_e_invoice_with_nothing_kept_before(s):                    # row 94
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 1}, day(-2)))
    d = s.trade.store().get_doc("invoices", b["id"])
    d["tally"] = None
    s.trade.store().save_doc("invoices", d, None, True)
    r = ask(s, "accounts", "update_irn", "invoice", b["id"], {"irn": "a" * 64, "ack_no": "1", "ack_date": day(-1), "signed_qr": ""})
    assert r["ok"] or "went wrong" not in r["error"]


def test_books_side_points(s):                                                   # rows 77, 78, 140
    con, acc = s.con, s.who("accounts")
    s.vendor_bill(None, "R/1", day(-40), 1000, 180, vendor=dict(VEND), cost_account="5101")
    with db.tx(con):
        con.execute("UPDATE vbills SET in_2b = ?", (day(-1),))
    assert sum(books.gst_report(con, day(-45), day(-30))["wait"]) == 18000        # at that time it was still waiting
    books.read_statement(con, acc, 2402, [(day(-40), "X", "", -100)])
    b = con.execute("SELECT id FROM bank_lines").fetchone()[0]
    with db.tx(con):
        db.put_setting(con, s.who("owner"), "books", {"locked_to": day(-35)})
    with pytest.raises(db.Problem, match="closed"):
        books.match(con, acc, b, None)
    if not con.execute("SELECT 1 FROM entries WHERE dated < ?", (day(-35)[:8] + "01",)).fetchone():
        books.reopen(con, s.who("owner"), {"reason": "First month"})
        assert db.get_setting(con, "books")["locked_to"] == ""
    assert PW


# ------------------------------------------------------------------ the steps around the documents
def test_approving_only_what_waits_and_not_ones_own(s):                          # row 14
    o = s.do("sales", "new_order", "VA")
    o.update(customer=dict(CUST), subject="Big", sline="it", items=[line("cam", 1, rate="90000000")], date=day(-3), cust_po_no="P")
    o = s.do("owner", "save_order", o)
    assert o["approval"]["state"] == "pending"
    assert not ask(s, "owner", "approve_doc", "order", o["id"], "")["ok"], "the person who prepared it"
    o2 = s.do("manager", "save_order", {**s.do("sales", "new_order", "VA"), "customer": dict(CUST), "sline": "it", "items": [line("cam", 1, rate="90000000")], "date": day(-3), "cust_po_no": "P2"})
    assert ask(s, "owner", "approve_doc", "order", o2["id"], "")["ok"]
    assert not ask(s, "owner", "approve_doc", "order", o2["id"], "")["ok"] and not ask(s, "owner", "reject_doc", "order", o2["id"], "late")["ok"]


def test_the_stamp_belongs_to_one_paper(s, tmp_path):                            # rows 30, 35
    import threading

    import pypdfium2
    from core import defaults, pdfgen
    q = {"kind": "quote", "quote_no": "Q", "customer": {"name": "A"}, "items": [{"type": "item", "desc": "It", "qty": 1, "rate": 5, "gst_pct": 18}], "tax_mode": "INTRA"}
    q = {**s.do("sales", "new_quote", "VA"), **q}
    ent = defaults.ENTITIES[0]
    bad = []

    def one(i):
        f = tmp_path / f"{i}.pdf"
        pdfgen.generate_pdf(dict(q), ent, str(f), stamp="NOT APPROVED" if i % 2 else None)
        d = pypdfium2.PdfDocument(str(f))
        if ("NOT APPROVED" in d[0].get_textpage().get_text_range()) != bool(i % 2):
            bad.append(i)
    for i in range(6):
        one(i)
    assert not bad
    ts = [threading.Thread(target=lambda i=i: pdfgen.generate_pdf(dict(q), ent, str(tmp_path / f"t{i}.pdf"), stamp="NOT APPROVED" if i % 2 else None)) for i in range(6)]
    [t.start() for t in ts], [t.join() for t in ts]
    for i in range(6):
        assert ("NOT APPROVED" in pypdfium2.PdfDocument(str(tmp_path / f"t{i}.pdf"))[0].get_textpage().get_text_range()) == bool(i % 2)
    quote = s.do("sales", "save_quote", {**s.do("sales", "new_quote", "VA"), "customer": dict(CUST), "sline": "it", "items": [line("cam", 1)], "date": day(-1)}, None, False)
    r = ask(s, "accounts", "open_pdf", quote["id"])
    assert r["ok"] and r["files"], "those who may only look can open it"


def test_a_number_that_was_used_before_can_still_change(s):                      # row 40
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 1}, day(-8)))
    with db.tx(s.con):
        s.con.execute("UPDATE invoices SET number = number || '*' WHERE ext = ?", (b["id"],))
    s.do("owner", "cancel_bill", "invoice", b["id"], "Wrong customer")
    assert not bridge.waiting(s.con) and total(s, 2301) == 0


def test_figures_on_the_analytics_page(s):                                       # row 53
    from core import analytics
    b = {"id": "1", "kind": "invoice", "status": "Issued", "date": "2026-10-01", "entity_id": "VA", "customer": {"name": "A"}, "totals": {"taxable": "1000", "grand_total": "1180"}}
    c = {**b, "id": "2", "kind": "credit_note", "inv_id": "1", "totals": {"taxable": "300", "grand_total": "354"}}
    data = {"quotes": [], "orders": [], "bills": [b, c], "receipts": [], "pos": [], "linked": {}, "vbills": [], "vpays": [], "vdebits": {}}
    out = analytics.build(data, "26-27", today="2026-12-01")
    assert D(next(k for k in str(out).split("'key': 'billed'")[1].split("'value': '")[1].split("'")[0:1])) == 700


def test_places_where_a_wrong_figure_stopped_a_page(s):                          # rows 81, 86, 87, 89, 121
    from apex.pages_money import STATES
    assert STATES.get("77", "77") == "77"
    o = job(s)
    po = s.vendor_po(VEND, o, [line("cam", 4, rate="5000", so_line=lines_of(o)[0]["line_id"])], day(-15), day(-5))
    q = s.do("sales", "save_quote", {**s.do("sales", "new_quote", "VA"), "customer": dict(CUST), "sline": "it", "items": [line("cam", 1)], "date": day(-1)}, None, False)
    s.trade.store().touch_quote(q["id"], items=[{"type": "item", "desc": "x", "qty": "1e999", "rate": "abc", "sline": "it"}])
    c = s.app.test_client()
    from test_trade import call, sign_in
    sign_in(c, "owner")
    assert call(c, "desk_home", "")["ok"]
    rid = s.con.execute("SELECT id FROM pos WHERE ext = ?", (po["id"],)).fetchone()[0]
    ln = s.con.execute("SELECT id FROM po_lines WHERE po_id = ?", (rid,)).fetchone()[0]
    with s.app.test_request_context():
        from flask import g
        g.user = s.who("site")
        with pytest.raises(db.Problem, match="twice"):
            s.app.config["TRADE_STEPS"]["receive"](rid, {"day": day(-1)}, [{"po_line_id": ln, "qty": "1"}, {"po_line_id": ln, "qty": "2"}])
    assert c.get("/accounts/gst").status_code == 200


def test_a_missing_bill_does_not_stop_the_page(s):                               # rows 83, 26
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 1}, day(-8)))
    n = s.con.execute("SELECT id FROM invoices WHERE ext = ?", (b["id"],)).fetchone()[0]
    c = s.app.test_client()
    from test_trade import sign_in
    sign_in(c, "accounts")
    assert "invoice" in c.get(f"/invoices/{n}").location
    from core.storage import remove_json
    remove_json(s.trade.store()._safe_path("invoices", b["id"]))
    s.trade.store()._changed("invoices")
    assert c.get(f"/invoices/{n}").status_code == 200


def test_an_address_with_signs_opens_in_the_viewer(s):                           # row 26
    from flask import g, make_response

    from apex import web
    with s.app.test_request_context("/files/a%23b%20100%25.pdf", headers={"Sec-Fetch-Dest": "document"}):
        g.user, g.sess = s.who("owner"), {"csrf": "x", "token": "t"}
        r = make_response(b"%PDF")
        r.mimetype = "application/pdf"
        r.headers["Content-Disposition"] = 'inline; filename="x.pdf"'
        for k in ("X-Content-Type-Options", "Referrer-Policy", "X-Frame-Options", "Cache-Control"):
            r.headers[k] = "x"
        assert "/files/a%23b%20100%25.pdf" in web._in_the_window(r).get_data(as_text=True)


def test_measured_work_is_handed_over_once(s):                                   # row 85
    c = s.app.test_client()
    from test_trade import sign_in
    o = job(s)
    sign_in(c, "manager")
    pid = s.project(o)["id"]
    from apex import plan
    x = next(r for r in plan.order_lines(s.con, pid) if r["qty"])
    assert x
    r = c.get(f"/projects/{pid}/po?need=1", headers={"Sec-Fetch-Dest": "document"})
    assert r.status_code in (302, 400)
    assert c.get("/app-more/nothing").get_json() is None


def test_same_year_and_missing_quotes(s):                                        # rows 93, 96, 99, 100, 102, 103
    assert "not available" in ask(s, "manager", "create_pos_from_award", ["0" * 32], {})["error"]
    r = ask(s, "sales", "import_paste", "Description\tQty\tRate\nCable\t2\t10")
    assert r["ok"] and not ask(s, "sales", "import_sheet", "Sheet2")["ok"]
    b = ask(s, "sales", "bulk_pdfs", "quote", [s.do("sales", "save_quote", {**s.do("sales", "new_quote", "VA"), "customer": dict(CUST), "sline": "it", "items": [line("cam", 1)], "date": day(-1)}, None, False)["id"]])
    assert b["ok"] and b["files"][0]["name"].endswith(".zip")
    assert not ask(s, "owner", "fy_archive", "2025-99")["ok"]
    one, two = job(s), job(s)
    ask(s, "manager", "attach_order_file", one["id"], "a.pdf", "aGk=")
    entry = s.trade.store().get_doc("orders", one["id"])["attachments"][0]
    name = entry["name"]
    assert ask(s, "manager", "remove_attachment", one["id"], name)["ok"]
    import os
    gone = [f for _, _, fs in os.walk(s.trade.folder) for f in fs if f.endswith("-" + name)]
    assert gone and not ask(s, "manager", "restore_attachment", two["id"], entry)["ok"] and ask(s, "manager", "restore_attachment", one["id"], entry)["ok"]


def test_papers_with_very_large_figures(tmp_path, s):                            # row 119
    from core import calc, defaults, pdfgen
    q = {**s.do("sales", "new_quote", "VA"), "quote_no": "Q", "customer": {"name": "A"}, "tax_mode": "INTRA", "overall_discount_type": "amt", "overall_discount_value": "100", "font_sizes": {"grand": 24, "totals": 20},
         "items": [{"type": "item", "desc": "It", "qty": 1000, "rate": "999999999", "gst_pct": 18}]}
    assert calc.compute(q)
    pdfgen.generate_pdf(q, defaults.ENTITIES[0], str(tmp_path / "a.pdf"))


def test_a_project_that_was_carried_over_half_way(s, monkeypatch):               # row 84
    from apex import pages_trade
    o = job(s)
    pid = s.project(o)["id"]
    with db.tx(s.con):
        s.con.execute("UPDATE projects SET ext = '' WHERE id = ?", (pid,))
        s.con.execute("UPDATE order_lines SET ext = '' WHERE project_id = ?", (pid,))
    act = s.trade.act
    monkeypatch.setattr(s.trade, "act", lambda u, n, *a: (_ for _ in ()).throw(OSError("full")) if n == "save_order" else act(u, n, *a))
    with pytest.raises(OSError):
        pages_trade.carry_projects(s.con, s.trade)
    assert s.con.execute("SELECT ext FROM projects WHERE id = ?", (pid,)).fetchone()[0] == ""
    monkeypatch.undo()
    pages_trade.carry_projects(s.con, s.trade)
    ext = s.con.execute("SELECT ext FROM projects WHERE id = ?", (pid,)).fetchone()[0]
    assert s.trade.store().get_doc("orders", ext)
