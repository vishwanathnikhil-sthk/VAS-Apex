"""Sales, purchase and billing documents, and what they do to projects and the accounts (apex/bridge.py, apex/pages_trade.py, trade/host.py)."""
import io
import json
import os
import random
import re
import sqlite3
import threading
from datetime import date, timedelta
from decimal import Decimal

import pytest
from conftest import ROOT

from apex import access, backup, bill, books, bridge, db, plan
from apex import practice as pr
from apex.practice import Steps, line, lines_of, part
from apex.web import create_app
from trade.host import base as trade_base

PAY = (1301, 1302, 1303, 1304)
CUST = {"name": "Trial Hotels", "gstin": "", "state_code": "36", "address": "Road 9, Hyderabad"}
VEND = {"name": "Trial Cables", "gstin": "", "state_code": "36", "address": "Market"}


def day(n):
    return (date.today() + timedelta(days=n)).isoformat()


@pytest.fixture
def s(tmp_path):
    """An empty Apex with the practice people."""
    st = Steps(create_app(tmp_path / "data"))
    with db.tx(st.con):
        for u, n, r in pr.PEOPLE:
            access.add_user(st.con, None, u, n, r, pr.WORDS, must_change=False)
    st.trade.write_people()
    e = st.trade.store().read_setting("entities", [])
    e[0]["signatory"] = "A Person"
    st.do("owner", "save_entities", e)
    yield st
    st.con.close()


@pytest.fixture(scope="module")
def full(tmp_path_factory):
    d = tmp_path_factory.mktemp("practice")
    pr.build(d)
    return Steps(create_app(d))


def sums(s):
    """What must hold after any step: the books balance and agree with the documents to the paisa."""
    from core import billing, payables
    con, store = s.con, s.trade.store()
    assert not [dict(r) for r in bridge.waiting(con)]
    assert con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines").fetchone()[0] == 0 and books.broken_seal(con) is None
    assert not con.execute("PRAGMA foreign_key_check").fetchall()
    bills, rec = store.load_docs("invoices", None)[0], store.load_docs("payments", None)[0]
    led = lambda kind, ext, accts: con.execute(f"SELECT COALESCE(SUM(l.amount), 0) FROM entry_lines l WHERE l.doc_kind = ? AND l.doc_id = (SELECT id FROM {'invoices' if kind == 'invoice' else 'vbills'} WHERE ext = ?) AND l.account IN ({','.join(map(str, accts))})", (kind, ext)).fetchone()[0]  # noqa: E731
    owed = past = 0
    for x in billing.receivables(bills, rec):
        want = bridge.P(x["balance"])                          # what is credited past it comes off the retention, then becomes an advance
        past += bridge.P(x["excess"])
        assert led("invoice", x["id"], (2301,)) == want, x["doc_no"]
        owed += want
    assert con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE account = 2301").fetchone()[0] == owed, "nothing else is on the customers' account"
    adv = sum(bridge.P(billing.receipt_balance(r, [b for b in bills if b.get("status") == "Issued"])) for r in rec if r.get("status") != "Cancelled")
    mob = sum(bridge.P((b.get("abstract") or {}).get("recovery")) for b in bills if b.get("kind") == "ra_bill" and b.get("status") == "Issued")
    # refunds first use what credit notes made into an advance: that part is on no receipt
    paid_back = con.execute("SELECT COALESCE(SUM(amount), 0) FROM moneys WHERE kind = 'Payment' AND party_kind = 'customer' AND status = 'Posted'").fetchone()[0] - sum(bridge.P(billing.REFUNDED(r["id"])) for r in rec)
    kept = -con.execute("SELECT COALESCE(SUM(l.amount), 0) FROM entry_lines l JOIN entries e ON e.id = l.entry_id JOIN invoices i ON e.kind = 'invoice' AND i.id = e.ref_id WHERE i.kind = 'Credit Note' AND l.account = 2302").fetchone()[0]
    assert -con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE account = 1401").fetchone()[0] == adv - mob + past - kept - paid_back, (adv, mob, past, kept, [(r["doc_no"], r["status"], r["amount"], r["advance"]["type"], str(billing.receipt_balance(r, [b for b in bills if b.get("status") == "Issued"]))) for r in rec])
    vb, vp = store.load_docs("vendor_bills", None)[0], store.load_docs("vendor_payments", None)[0]
    dn = {}
    for d in store.load_docs("vendor_debit_notes", None)[0]:
        if d.get("status") == "Issued":
            dn[d["bill_id"]] = dn.get(d["bill_id"], Decimal(0)) + bridge.D(d["total"])
    for x in payables.payables(vb, vp, debits=dn):
        total = max(0, bridge.P(x["total"]) - bridge.P(x["paid"]) - bridge.P(x["tds"]) - bridge.P(x["debited"]) - bridge.P(x["retention"]))      # what is over is an advance with the vendor
        assert -led("vbill", x["id"], PAY) == total, x["doc_no"]
        assert -led("vretention", x["id"], (books.SUB_RETENTION,)) == bridge.P(x["retention"]), x["doc_no"]
    n = con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    assert s.app.config["BRIDGE"].all() == "" and con.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == n, "a second look posts nothing"


def total(s, account, ln=None):
    return s.con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE account = ? AND (? IS NULL OR line = ?)", (account, ln, ln)).fetchone()[0]


def job(s, items=None, dated=-20, **more):
    return s.order({**CUST, **more}, "Test job", "it", items or [part("Goods"), line("cam", 10), part("Work"), line("fix", 1)], day(dated), day(30), "PO/1")


# ------------------------------------------------------------------ one document at a time
def test_the_practice_company_agrees(full):
    sums(full)
    con = full.con
    assert con.execute("SELECT COUNT(*) FROM projects WHERE ext <> '' AND status = 'Live'").fetchone()[0] == 3
    assert con.execute("SELECT GROUP_CONCAT(DISTINCT line) FROM order_lines l JOIN projects p ON p.id = l.project_id WHERE p.title = 'Third floor fit-out'").fetchone()[0].split(",").__len__() == 2, "a mixed job keeps both service lines"


def test_an_order_becomes_a_project_and_follows_its_amendments(s):
    o = job(s)
    p = s.project(o)
    assert (p["number"], p["status"], p["value"]) == (o["doc_no"], "Live", 895 * 100 * 100 + 185000 * 100) and s.con.execute("SELECT COUNT(*) FROM tasks WHERE project_id = ?", (p["id"],)).fetchone()[0] > 3
    a = s.do("sales", "amend_order", o["id"])
    a["items"][1]["qty"] = "14"
    a["items"] = a["items"][:2]
    s.do("sales", "save_order", a, a["version"])
    rows = s.con.execute("SELECT qty FROM order_lines WHERE project_id = ?", (p["id"],)).fetchall()
    assert [r["qty"] for r in rows] == ["14"] and s.project(o)["value"] == 14 * 895000
    s.do("sales", "set_order_status", o["id"], "Cancelled", "Customer stopped")
    assert s.project(o)["status"] == "Cancelled"


def test_an_invoice_goes_to_the_books_by_service_line(s):
    o = s.order(CUST, "Mixed", "in", [part("Fit-out", "in"), line("gyp", 100), part("Network", "it"), line("cat", 10)], day(-9), day(30), "PO/2")
    q = {x["line_id"]: x["qty"] for x in lines_of(o)}
    b = s.bill("invoice", o, q, day(-3))
    assert not b["doc_no"] and not s.con.execute("SELECT 1 FROM entries").fetchone(), "a draft has no number and no entry"
    b = s.issue(b)
    fy = b["date"][2:4] if b["date"][5:7] >= "04" else f"{int(b['date'][2:4]) - 1:02d}"
    assert re.fullmatch(rf"VA/{fy}-\d\d/0001", b["doc_no"]) and len(b["doc_no"]) <= 16
    assert (total(s, 3002, "in"), total(s, 3002, "it")) == (-14500000, -3480000) and total(s, 1411) == total(s, 1412) == -1618200
    sums(s)
    s.do("owner", "cancel_bill", "invoice", b["id"], "Wrong customer")
    assert total(s, 3002) == total(s, 2301) == 0 and s.con.execute("SELECT status FROM invoices").fetchone()[0] == "Cancelled"
    b2 = s.issue(s.bill("invoice", o, q, day(-3)))
    assert b2["doc_no"].endswith("0002"), "a cancelled number is never given again"
    sums(s)


def test_an_e_invoice_is_numbered_first_and_gets_its_irn_after(s):
    e = s.trade.store().read_setting("entities", [])
    e[0]["einvoice"] = True
    s.do("owner", "save_entities", e)
    cust = {**CUST, "name": "Registered Hotels", "gstin": "36AABCU9603R1ZO", "address": "Road 9, Banjara Hills\nHyderabad - 500 034, Telangana"}
    o = s.order(cust, "Cabling", "it", [line("cat", 10)], day(-9), day(30), "PO/2")
    b = s.issue(s.bill("invoice", o, {x["line_id"]: x["qty"] for x in lines_of(o)}, day(-3)))
    assert b["doc_no"], "the portal needs the number, so it is given before the IRN"
    c = s.app.test_client()
    sign_in(c, "accounts")
    r = call(c, "export_bill_pdf", "invoice", b["id"])
    assert not r["ok"] and "IRN" in r["error"], "a customer with a GSTIN does not get the bill without it"
    f = c.get(f"/app-einvoice/{b['id']}")
    j = json.loads(f.data)[0]
    assert j["DocDtls"]["No"] == b["doc_no"] and (j["BuyerDtls"]["Loc"], j["BuyerDtls"]["Pin"], j["BuyerDtls"]["Pos"]) == ("Hyderabad", 500034, "36") and round(j["ValDtls"]["TotInvVal"] * 100) == bridge.P(b["totals"]["grand_total"])
    answer = json.dumps([{"Irn": "ab" * 32, "AckNo": 112010036563310, "AckDt": day(0) + " 10:00:00", "SignedQRCode": "eyJ" + "x" * 400, "DocNo": b["doc_no"]}])
    send = lambda raw: c.post(f"/app-einvoice/{b['id']}", data={"file": (io.BytesIO(raw.encode()), "a.json")}, headers={"X-CSRF": c.apex})  # noqa: E731
    assert send("not a file").status_code == 400
    assert send(answer).status_code == 200, send(answer).text
    b = s.do("accounts", "get_bill", "invoice", b["id"])
    assert b["irn"] == "ab" * 32 and b["signed_qr"].startswith("eyJ") and b["tally"]["ack_date"] == day(0)
    s.do("accounts", "export_bill_pdf", "invoice", b["id"])
    assert s.con.execute("SELECT irn FROM invoices").fetchone()[0] == "ab" * 32
    sums(s)
    c = s.app.test_client()
    sign_in(c, "site")
    assert c.get(f"/app-einvoice/{b['id']}").status_code == 403


def test_a_line_bought_in_part_still_costs_the_rest():
    from core import v4extra, v44
    o = {"id": "o", "items": [{"type": "item", "line_id": "a", "qty": "10", "rate": "150", "cost": "100"}]}
    po = lambda q, r: {"id": q, "kind": "vendor_po", "status": "Issued", "items": [{"type": "item", "so_line": "a", "qty": q, "rate": r}]}  # noqa: E731
    for pos, cost in (([], 1000), ([po("4", "90")], 960), ([po("4", "90"), po("6", "110")], 1020), ([po("12", "90")], 1080)):
        v = v44.project_view(o, {}, pos, [], [], [])
        assert (Decimal(v["forecast"]), Decimal(v["fc_margin"])) == (cost, 1500 - cost)
        r = v4extra.order_profit({"orders": [o], "linked": {"o": pos}, "vbills": []}, {})["rows"][0]
        assert Decimal(r["cost_now"]) == cost


def test_place_from_an_address():
    for a, want in (("2nd Floor, Plot no. 2A-3B, Cherlapally, Hyderabad - 501301", ("Hyderabad", "501301")), ("12 MG Road\nBengaluru 560 001\nKarnataka", ("Bengaluru", "560001")), ("Vizag, PIN: 530003", ("Vizag", "530003")),
                    ("No pin here", ("", "")), ("", ("", "")), ("Phone 9848012345, Guntur", ("", ""))):
        assert bridge.place_of(a) == want, a


def test_limits_and_company_are_kept_once(s):
    """Settings are edited on Compass's page. Projects and Accounts follow them."""
    c = s.app.test_client()
    sign_in(c, "owner")
    r = call(c, "save_app_settings", {**s.trade.store().read_setting("app", {}), "appr_vpay_value": "75000", "appr_quote_margin_pct": "12.5"})
    assert r["ok"], r
    lim = db.get_setting(s.con, "limits")
    assert Decimal(lim["pay_value"]) == 75000 and Decimal(lim["min_margin"]) == Decimal("12.5"), lim


def test_what_was_set_in_the_older_apex_goes_on(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    c = sqlite3.connect(d / "apex.db")
    c.executescript((ROOT / "tests" / "data" / "apex-0.3.0.sql").read_text(encoding="utf-8"))
    c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('limits', ?)", (json.dumps({"min_margin": "11", "quote_value": "900000", "po_value": "70000", "pay_value": "40000"}),))
    c.commit()
    c.close()
    st = Steps(create_app(d))
    a = st.trade.store().read_setting("app", {})
    assert (a["appr_quote_margin_pct"], a["appr_so_value"], a["appr_po_value"], a["appr_vpay_value"]) == (11, 900000, 70000, 40000)
    was = json.loads(st.con.execute("SELECT customer FROM invoices WHERE status = 'Issued'").fetchone()[0])
    o = st.do("owner", "get_order", st.con.execute("SELECT ext FROM projects WHERE id = 1").fetchone()[0])
    assert was["state_code"] != was["pos"] == o["customer"]["state_code"], "the next bill has the same place of supply as the last one"
    st.con.close()


def test_a_receipt_that_is_corrected_posts_the_difference(s):
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 2}, day(-8)))
    r = s.receipt(CUST, 30000, day(-5), "U1", o, against=[(b, 10000, 200)])
    sums(s)
    assert total(s, 2402) == 3000000 and total(s, 2517) == 20000 and total(s, 1401) == -2000000
    books.read_statement(s.con, s.who("accounts"), 2402, [(day(-5), "NEFT U1", "U1", 3000000)])
    r["amount"] = "20000"
    r = s.do("accounts", "save_bill", "receipt", r, r["version"])
    sums(s)
    assert total(s, 2402) == 2000000 and s.con.execute("SELECT entry_line_id FROM bank_lines").fetchone()[0] is None, "the bank line waits to be matched again"
    s.do("owner", "cancel_bill", "receipt", r["id"], "Bounced")
    sums(s)
    assert total(s, 2402) == 0


def test_running_bill_retention_recovery_and_release(s):
    o = job(s)
    a, w = lines_of(o)
    s.receipt(CUST, 50000, day(-18), "M1", o, advance="mobilisation")
    b1 = s.issue(s.bill("ra_bill", o, {a["line_id"]: 5}, day(-12), retention_pct="5", mob_adv_pct="10", tds_it_pct="2"))
    assert total(s, 2302) == bridge.P(b1["abstract"]["retention"]) > 0 and total(s, 2517) == bridge.P(b1["abstract"]["tds_it"]) > 0
    sums(s)
    b2 = s.issue(s.bill("ra_bill", o, {a["line_id"]: 5, w["line_id"]: 1}, day(-4), retention_pct="0", mob_adv_pct="100", final_bill=True))
    assert total(s, 2302) == 0 and bridge.P(b2["abstract"]["retention_release"]) > 0, "the final bill asks for what was kept"
    sums(s)
    rows = {x["ext"]: x for x in plan.order_lines(s.con, s.project(o)["id"])}
    assert rows[a["line_id"]]["billed"] == 10 and rows[w["line_id"]]["billed"] == 1


def test_a_credit_note_and_what_is_paid_past_the_bill(s):
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 4}, day(-8)))
    s.receipt(CUST, 42244, day(-6), "P1", against=[(b, 42244, 0)])
    c = s.do("accounts", "credit_note_from_invoice", b["id"])
    c["items"][-1]["qty"], c["reason"], c["date"] = "1", "Goods returned", day(-2)
    c = s.agree("credit_note", s.do("accounts", "save_bill", "credit_note", c))
    c = s.issue({**c, "date": day(-2)})
    assert "/CN/" in c["doc_no"] and total(s, 3007) == 895000
    sums(s)


def test_vendor_side(s):
    o = job(s)
    a = lines_of(o)[0]
    po = s.vendor_po(VEND, o, [line("cam", 10, rate="5000", so_line=a["line_id"])], day(-15), day(-5))
    s.got(po, 10, day(-9), "C1")
    b = s.vendor_bill(po, "TC/1", day(-8), 50000, 9000)
    assert total(s, 4001, "it") == 5000000 and total(s, 2514) == 900000
    s.pay(VEND, b, 20000, day(-6), "V1", tds="500")
    d = s.do("accounts", "new_debit_note", b["id"])
    d["items"][0]["qty"], d["reason"], d["date"] = "1", "One was broken", day(-3)
    d = s.do("accounts", "issue_debit_note", s.do("accounts", "save_debit_note", d)["id"])
    sums(s)
    assert total(s, 4001) == 4500000 and total(s, 2514) == 810000 and total(s, 1421) == -50000
    cost, _ = books.project_money(s.con, s.project(o)["id"])
    assert cost == 4500000 and plan.money_of(s.con, s.project(o))["to_come"] == 0
    s.do("owner", "cancel_debit_note", d["id"], "Found it")
    sums(s)


def test_a_bill_with_no_order_goes_where_it_is_sent(s):
    c = s.app.test_client()
    sign_in(c, "accounts")
    b = call(c, "new_vendor_bill", None)["data"]
    b.update(inv_no="R/1", inv_date=day(-3), date=day(-3), taxable="10000", gst="1800", vendor={"name": "Some Landlord", "state_code": "36"})
    assert "Select the account head" in call(c, "save_vendor_bill", b)["error"]
    b = s.vendor_bill(None, "R/1", day(-3), 10000, 1800, vendor={"name": "Some Landlord", "state_code": "36"}, cost_account="5101")
    assert total(s, 5101, "hq") == 1000000
    sums(s)


def test_a_document_cannot_leave_out_its_service_line(s):
    c = s.app.test_client()
    sign_in(c, "sales")
    o = call(c, "new_order", "VA")["data"]
    o.update(customer=dict(CUST), items=[line("cam", 1)], date=day(-1))
    assert "Choose the service line" in call(c, "save_order", o)["error"]
    o["items"].insert(0, part("Cameras", "it"))
    assert call(c, "save_order", o)["ok"]


# ------------------------------------------------------------------ between the halves
def test_measured_work_is_offered_for_billing(s):
    from werkzeug.datastructures import MultiDict
    o = job(s)
    pid = s.project(o)["id"]
    c = s.app.test_client()
    sign_in(c, "manager")
    assert "no unbilled measured work" in c.get(f"/projects/{pid}/ra").text
    x = plan.order_lines(s.con, pid)[0]
    plan.measure(s.con, s.who("site"), pid, MultiDict([("day", day(0)), ("order_line_id", x["id"]), ("qty", "7"), ("place", "")]))
    s.issue(s.bill("ra_bill", o, {x["ext"]: 3}, day(0)))
    t = c.get(f"/projects/{pid}/ra", headers={"Sec-Fetch-Dest": "iframe"}).text
    assert f'data-go="ra:{o["id"]}"' in t and "&#34;: &#34;4&#34;" in t
    assert c.get(f"/projects/{pid}/ra").location.startswith("/app/#go=ra%3A")


def test_ticked_material_becomes_a_vendor_po_and_site_receives_it_without_prices(s):
    from apex import buy
    o = job(s)
    pid = s.project(o)["id"]
    buy.needs_from_order(s.con, s.who("manager"), pid)
    need = buy.needs_of(s.con, pid)[0]
    c = s.app.test_client()
    sign_in(c, "manager")
    t = c.get(f"/projects/{pid}/po?need={need['id']}", headers={"Sec-Fetch-Dest": "iframe"}).text
    more = json.loads(re.search(r'data-more="([^"]*)"', t)[1].replace("&#34;", '"'))
    assert more["items"][0]["so_line"] == lines_of(o)[0]["line_id"] and more["items"][0]["qty"] == "10"
    assert "Select at least one" in c.get(f"/projects/{pid}/po").text
    s.vendor_po(VEND, o, more["items"], day(-3), day(4))
    assert buy.needs_of(s.con, pid)[0]["ordered"] == 10
    k = s.app.test_client()
    sign_in(k, "site")
    page = k.get("/orders/1").text
    assert "₹" not in page and "6,850" not in page
    x = s.con.execute("SELECT id FROM po_lines").fetchone()[0]
    csrf = re.search(r'name="csrf" value="([^"]+)"', page)[1]
    r = k.post("/orders/1/receive", data={"csrf": csrf, "day": day(0), "challan": "K1", "po_line_id": x, "qty": "6", "rejected": "0"}, follow_redirects=True)
    assert "Receipt saved" in r.text and buy.needs_of(s.con, pid)[0]["got"] == 6
    r = k.post("/orders/1/receive", data={"csrf": csrf, "day": day(0), "challan": "K2", "po_line_id": x, "qty": "9", "rejected": "0"}, follow_redirects=True)
    assert "Receipt saved" not in r.text and len(s.trade.store().load_docs("grns", None)[0]) == 1, "more than was ordered is refused, and nothing is left behind"


def test_accepted_extra_work_goes_on_the_sales_order_once(s):
    o = job(s)
    pid = s.project(o)["id"]
    cid = plan.save_change(s.con, s.who("sales"), pid, {"title": "More points", "reason": "Asked", "days": "5"}, [{"line": "it", "descr": "Extra point", "hsn": "8544", "qty": "4", "unit": "nos.", "cost": "1000", "rate": "2000", "gst_pct": "18"}])
    rev = lambda: s.con.execute("SELECT rev FROM changes").fetchone()[0]  # noqa: E731
    plan.move_change(s.con, s.who("sales"), cid, {"to": "Waiting For Approval", "rev": rev()})
    plan.move_change(s.con, s.who("owner"), cid, {"to": "Approved", "rev": rev()})
    plan.move_change(s.con, s.who("sales"), cid, {"to": "With Customer", "rev": rev()})
    c = s.app.test_client()
    csrf = sign_in(c, "sales")
    assert "is needed" in c.post(f"/extra/{cid}/move", data={"csrf": csrf, "to": "Accepted", "rev": rev(), "customer_ref": ""}, follow_redirects=True).text
    r = c.post(f"/extra/{cid}/move", data={"csrf": csrf, "to": "Accepted", "rev": rev(), "customer_ref": "Mail of today"}, follow_redirects=True)
    assert "added to the order" in r.text
    d, p = s.trade.store().get_doc("orders", o["id"]), s.project(o)
    assert d["amendment"] == 1 and sum(1 for x in d["items"] if x.get("change_id") == cid) == 1 and (p["extra_value"], p["extra_budget"]) == (800000, 400000) and p["handover"] == day(35)
    assert c.post(f"/extra/{cid}/move", data={"csrf": csrf, "to": "Accepted", "rev": rev(), "customer_ref": "Again"}).status_code in (302, 400)
    assert s.trade.store().get_doc("orders", o["id"])["amendment"] == 1


def test_an_advance_paid_back_is_not_offered_again(s):
    o = job(s)
    r = s.receipt(CUST, 50000, day(-9), "A1", o)
    bill.refund(s.con, s.who("accounts"), s.project(o)["id"], {"dated": day(-2), "account": "2402", "mode": "Bank transfer", "amount": "30000", "ref": "B1", "reason": "Order made smaller"})
    s.app.config["BRIDGE"]._back = None
    b = s.do("accounts", "bill_from_order", "invoice", o["id"], [{"line_id": lines_of(o)[0]["line_id"], "qty": "5"}])
    b.update(date=day(-1), advance_adjustments=[{"receipt_id": r["id"], "receipt_no": r["doc_no"], "amount": "25000"}])
    with pytest.raises(Exception, match="only"):
        s.do("accounts", "save_bill", "invoice", b)
    b["advance_adjustments"][0]["amount"] = "20000"
    s.issue(s.do("accounts", "save_bill", "invoice", b))
    assert total(s, 1401) == 0


def test_a_closed_month_is_closed_for_documents_too(s):
    o = job(s, dated=-70)
    a = lines_of(o)[0]
    old = s.issue(s.bill("invoice", o, {a["line_id"]: 1}, day(-62)))
    end = (date.fromisoformat(day(-62)).replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    with db.tx(s.con):
        db.put_setting(s.con, s.who("owner"), "books", {"locked_to": end.isoformat()})
    for step in (lambda: s.issue(s.bill("invoice", o, {a["line_id"]: 1}, end.isoformat())), lambda: s.do("owner", "cancel_bill", "invoice", old["id"], "x"), lambda: s.receipt(CUST, 100, end.isoformat(), "Z")):
        with pytest.raises(Exception, match="closed|close"):
            step()
    assert s.issue(s.bill("invoice", o, {a["line_id"]: 1}, day(0)))["doc_no"].endswith("0002"), "the refused one used no number"
    sums(s)
    c = s.app.test_client()
    sign_in(c, "owner")
    assert not call(c, "set_period_lock", "")["ok"], "there is one place where a month is closed"


def test_numbers_follow_dates_and_two_people_never_get_the_same_one(s):
    o = job(s, [part("G"), line("cam", 100)])
    a = lines_of(o)[0]
    drafts = [s.bill("invoice", o, {a["line_id"]: 1}, day(0), allow_excess=True) for _ in range(8)]
    got, bad = [], []

    def go(d):
        try:
            got.append(s.trade.act(who, "issue_bill", "invoice", d["id"], {"date": day(0)})["doc_no"])
        except Exception as e:  # noqa: BLE001
            bad.append(e)
    who = s.who("accounts")
    ts = [threading.Thread(target=go, args=(d,)) for d in drafts + drafts[:3]]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(int(n[-4:]) for n in got) == list(range(1, 9)) and len(bad) == 3
    with pytest.raises(Exception, match="numbers must follow the dates"):
        s.issue(s.bill("invoice", o, {a["line_id"]: 1}, day(-1)))
    with pytest.raises(Exception, match="cannot be after today"):
        s.issue(s.bill("invoice", o, {a["line_id"]: 1}, day(0)), day(1))
    sums(s)


def test_a_power_cut_between_the_document_and_the_books_heals_itself(s, monkeypatch):
    o = job(s)
    d = s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 1}, day(-1))
    monkeypatch.setattr(books, "post", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("power cut")))
    with pytest.raises(Exception, match="not posted to the accounts"):
        s.issue(d)
    assert len(bridge.waiting(s.con)) == 1
    c = s.app.test_client()
    sign_in(c, "accounts")
    assert any("not posted to the accounts" in t["title"] for t in call(c, "desk_home", "accounts")["data"]["tasks"])
    monkeypatch.undo()
    assert s.app.config["BRIDGE"].all() == "" and total(s, 2301) == 1056100
    sums(s)


def test_backup_brings_back_the_documents_and_the_books_together(s, tmp_path):
    o = job(s)
    a = lines_of(o)[0]
    s.issue(s.bill("invoice", o, {a["line_id"]: 1}, day(-2)))
    data = s.app.config["DATA"]
    copy = backup.make(s.app.config["DB"], data / "backups")
    s.issue(s.bill("invoice", o, {a["line_id"]: 2}, day(-1)))
    assert total(s, 2301) > 1056100
    s.con.close()
    backup.restore(copy, s.app.config["DB"])
    again = Steps(create_app(data))
    assert total(again, 2301) == 1056100 and len(again.trade.store().load_docs("invoices", None)[0]) == 1
    sums(again)
    n = again.issue(again.bill("invoice", o, {a["line_id"]: 2}, day(-1)))["doc_no"]
    assert n.endswith("0002")
    other = tmp_path / "new pc"
    other.mkdir()
    backup.restore(copy, other / "apex.db")
    fresh = Steps(create_app(other))
    assert total(fresh, 2301) == 1056100
    sums(fresh)
    fresh.con.close()
    s.con = again.con


# ------------------------------------------------------------------ over the window: who may do what
def sign_in(c, name):
    assert c.post("/sign-in", data={"username": name, "password": pr.WORDS}).status_code == 302
    t = re.search(r'name="apex-token" content="([^"]+)"', c.get("/app/").text)[1]
    c.apex = t
    return t


def call(c, name, *args, token=None):
    r = c.post(f"/api/{name}", json=list(args), headers={"X-CSRF": token or c.apex})
    return r.get_json() if r.is_json else {"ok": False, "error": str(r.status_code)}


def test_site_engineer_gets_no_prices_from_any_call(full):
    from api import base
    c = full.app.test_client()
    sign_in(c, "site")
    ids = [d["id"] for f in ("orders", "invoices", "purchase", "vendor_bills", "payments") for d in full.trade.store().load_docs(f, None)[0]] + [q["id"] for q in full.trade.store().load_all_quotes()[0]]
    seen = 0
    for name in sorted(base.NEED):
        for args in ([], [ids[0]], ["invoice"], ["invoice", ids[3]], ["ra_bill", ids[0]], ["vendor_po", ids[0]], ["customer"], ["receivables", {}]):
            if name in base.AUDIT or name.startswith(("save", "set", "delete", "new", "mark", "export")):
                continue
            r = call(c, name, *args)
            seen += bool(r["ok"])
            t = json.dumps(r.get("data"))
            assert "19800" not in t and "15450" not in t and "236300" not in t and "558000" not in t, (name, args)
    assert seen > 5
    d = call(c, "desk_home", "")["data"]
    assert "lines" not in d and "money" not in d


def test_calls_are_refused_without_the_page_token_or_the_right(full):
    c, k = full.app.test_client(), full.app.test_client()
    assert c.post("/api/init", json=[]).status_code in (302, 401, 403)
    sign_in(c, "sales")
    sign_in(k, "accounts")
    assert "open too long" in call(c, "init", token="x")["error"]
    for name in ("sign_in", "set_local", "save_user", "__init__", "_store", "nothing", "browse_folder", "set_period_lock", "handoffs"):
        assert not call(c, name)["ok"], name
    inv = next(d for d in full.trade.store().load_docs("invoices", None)[0] if d["status"] == "Issued")
    assert not call(c, "issue_bill", "invoice", inv["id"], {})["ok"] and not call(c, "cancel_bill", "invoice", inv["id"], "x")["ok"]
    f = call(k, "export_bill_pdf", inv["kind"], inv["id"])["files"][0]
    r = k.get(f["url"])
    assert r.status_code == 200 and r.data[:4] == b"%PDF"
    assert c.get(f["url"]).status_code == 404, "a file is only for the window that asked"
    assert k.get("/app/../apex.db").status_code == 404 and k.get("/app/%2e%2e/host.py").status_code == 404


def test_every_role_opens_every_page_it_is_shown(full):
    for name, _n, role in pr.PEOPLE:
        c = full.app.test_client()
        sign_in(c, name)
        d = call(c, "init")
        assert d["ok"] and d["data"]["user"] and call(c, "desk_home", "")["ok"], role
        for u in d["data"]["apex"]:
            r = c.get(u, headers={"Sec-Fetch-Dest": "iframe"})
            assert r.status_code == 200 and 'class="framed"' in r.text and "An error occurred" not in r.text, (role, u)


def test_older_addresses_lead_to_the_document(full):
    c = full.app.test_client()
    sign_in(c, "owner")
    assert c.get("/").location == "/app/"
    for u, go in (("/quotes", "page%3Aregister"), ("/orders", "page%3Apos"), ("/invoices/1", "invoice%3A"), ("/orders/1", "vendor_po%3A"), ("/vendor-bills/1", "vendor_bill%3A"), ("/customers/1", "cust%3A"), ("/payments/new", "page%3Avpays"), ("/money/1", "vendor_payment%3A")):
        assert go in c.get(u).location, u
    r = c.post("/quotes/new", data={"csrf": c.apex})
    assert r.status_code == 400 and "before Apex 0.4" in r.text
    assert c.get("/payments/new?office=yes").status_code == 200


# ------------------------------------------------------------------ months of random work
@pytest.mark.parametrize("seed", range(1, int(os.environ.get("APEX_SEEDS", 4)) + 1))
def test_random_work_keeps_books_and_documents_equal(s, seed):
    rnd = random.Random(seed)
    P2 = lambda a, b: f"{rnd.uniform(a, b):.2f}"  # noqa: E731
    custs = [{**CUST, "name": n, "state_code": st} for n, st in (("One Co", "36"), ("Two Co", "29"))]
    orders, bills, recs, pos, vbs, pays, done, refused = [], [], [], [], [], [], 0, 0

    def new_order():
        its = []
        for sl in rnd.sample(["in", "it", "re", "co"], rnd.randint(1, 3)):
            its.append(part(sl, sl))
            for _ in range(rnd.randint(1, 3)):
                its.append({**line(rnd.choice(list(pr.ITEMS)), P2(1, 40)), "rate": P2(10, 9000), "gst_pct": rnd.choice(["5", "18", "18"]), **({"disc_pct": P2(1, 20)} if rnd.random() < .3 else {}), **({"inst_rate": P2(5, 500)} if rnd.random() < .3 else {})})
        o = s.do("sales", "new_order", "VA")
        o.update(customer=rnd.choice(custs), subject="R", items=its, sline="it", date=day(-60), cust_po_no="PO/R", payment_terms="30 days", **({"overall_discount_type": "pct", "overall_discount_value": P2(1, 9)} if rnd.random() < .3 else {}))
        orders.append(s.agree("order", s.do("sales", "save_order", o)))

    def new_bill():
        o, k = rnd.choice(orders), rnd.choice(["invoice", "ra_bill"])
        o = s.trade.store().get_doc("orders", o["id"])
        q = {x["line_id"]: P2(.1, 6) for x in lines_of(o) if rnd.random() < .7}
        more = {"allow_excess": True} if k == "invoice" else {"retention_pct": rnd.choice(["0", "5", "7.5"]), "mob_adv_pct": rnd.choice(["0", "20"]), "tds_it_pct": rnd.choice(["0", "2"]), "final_bill": rnd.random() < .15}
        b = s.bill(k, o, q, day(-1), **more)
        if k == "invoice" and rnd.random() < .5:
            av = s.do("accounts", "get_bill", k, b["id"]).get("_advances") or []
            if av:
                x = rnd.choice(av)
                b["advance_adjustments"] = [{"receipt_id": x["receipt_id"], "receipt_no": x["receipt_no"], "amount": f"{min(Decimal(x['available']), Decimal(b['totals']['grand_total'])) * Decimal(rnd.choice(['0.5', '1'])):.2f}"}]
                b = s.do("accounts", "save_bill", k, b)
        bills.append(s.issue(b))

    def new_receipt():
        c, against, left = rnd.choice(custs), [], Decimal(P2(100, 90000))
        got = Decimal(0)
        for x in s.do("accounts", "open_bills", c["name"])["bills"][:3]:
            a = min(Decimal(x["balance"]) * Decimal(rnd.choice(["0.3", "0.98", "1"])), left - got).quantize(Decimal("0.01"))
            if a > 0:
                t = min(Decimal("10.55"), Decimal(x["balance"]) - a) if rnd.random() < .5 else Decimal(0)
                against.append(({"id": x["id"]}, a, max(t, Decimal(0))))
                got += a
        mine = [o for o in orders if o["customer"]["name"] == c["name"]]
        recs.append(s.receipt(c, left, day(-1), f"R{len(recs)}", rnd.choice(mine) if mine and rnd.random() < .7 else None, against, rnd.choice(["advance", "mobilisation"])))

    def change_receipt():
        r = s.do("accounts", "get_bill", "receipt", rnd.choice(recs)["id"])
        r = {k: v for k, v in r.items() if not k.startswith("_")}
        if rnd.random() < .4:
            return s.do("owner", "cancel_bill", "receipt", r["id"], "x")
        r["amount"] = f"{Decimal(r['amount']) + Decimal(P2(1, 500))}"
        return s.do("accounts", "save_bill", "receipt", r, r["version"])

    def credit():
        b = rnd.choice(bills)
        c = s.do("accounts", "credit_note_from_invoice", b["id"])
        c["items"] = [x for x in c["items"] if x.get("type") == "section" or bridge.D(x.get("qty"))]
        x = rnd.choice(lines_of(c))
        x["qty"] = f"{bridge.D(x['qty']) * Decimal(rnd.choice(['0.5', '1'])):.2f}"
        c["items"], c["reason"], c["date"] = [x], "Rate difference", day(0)
        c = s.agree("credit_note", s.do("accounts", "save_bill", "credit_note", c))
        s.issue({**c, "date": day(0)})

    def amend():
        a = s.do("sales", "amend_order", rnd.choice(orders)["id"])
        x = rnd.choice(lines_of(a))
        x["qty"] = P2(1, 50)
        s.agree("order", s.do("sales", "save_order", a, a["version"]))

    def buy_some():
        o = rnd.choice(orders)
        x = rnd.choice(lines_of(o))
        p = s.vendor_po({**VEND, "state_code": rnd.choice(["36", "29"]), "name": rnd.choice(["V One", "V Two"])}, o, [line("cam", 20, rate=P2(10, 900), so_line=x["line_id"]), line("cat", 7, rate=P2(10, 900))], day(-30), day(5))
        s.got(p, 7, day(-10), f"D{len(pos)}")
        pos.append(p)

    def vendor_bill():
        base = Decimal(P2(50, 6000))
        p = rnd.choice(pos) if pos and rnd.random() < .7 else None
        vbs.append(s.vendor_bill(p, f"B{len(vbs)}-{seed}", day(-9), base, (base * Decimal("0.18")).quantize(Decimal("0.01")), **({} if p else {"vendor": {**VEND}, "cost_account": rnd.choice(["5101", "4121", "4001"]), "sline": "re"})))

    def pay():
        b = rnd.choice(vbs)
        bal = Decimal(s.do("accounts", "get_vendor_bill", b["id"]).get("_pay") and s.do("accounts", "get_vendor_bill", b["id"])["_pay"]["balance"] or 0)
        if not bal:
            raise IndexError("cancelled")
        pays.append(s.pay(b["vendor"], b, (bal * Decimal(rnd.choice(["0.4", "0.97"]))).quantize(Decimal("0.01")), day(-2), f"P{len(pays)}", tds="1.25"))

    def undo():
        k = rnd.random()
        if k < .4:
            b = rnd.choice(bills)
            s.do("owner", "cancel_bill", b["kind"], b["id"], "x")
        elif k < .7:
            s.do("owner", "set_vbill_status", rnd.choice(vbs)["id"], "Cancelled", "Entered twice")
        else:
            s.do("owner", "set_vpay_status", rnd.choice(pays)["id"], "Cancelled", "Returned by the bank")
    new_order()
    new_order()
    for _ in range(int(os.environ.get("APEX_STEPS", 45))):
        f = rnd.choices([new_order, new_bill, new_receipt, change_receipt, credit, amend, buy_some, vendor_bill, pay, undo], [1, 6, 5, 3, 3, 2, 2, 4, 3, 2])[0]
        try:
            f()
            done += 1
        except (IndexError, trade_base.StorageError) as e:
            refused += 1
            if os.environ.get("APEX_SAY"):
                print(f.__name__, str(e)[:150])
            assert "not in the accounts" not in str(e) and "An error occurred" not in str(e), (f.__name__, e)
        sums(s)
    assert done > 15 and len(bills) > 1 and len(vbs) > 1, (done, refused)

    from test_deep import reports_agree
    reports_agree(s)
