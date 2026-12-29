# ruff: noqa: F811 - s is a fixture of test_trade.py
"""The deep review of 1.0.10 (27 December 2026): one test for each bug it found."""
import copy

import pytest
from test_audit_109 import out, rent
from test_deep import reports_agree
from test_review_money import ask
from test_trade import CUST, VEND, day, job, s, sums, total  # noqa: F401 - s is a fixture

from apex import advance, bill, books, db
from apex.practice import line, lines_of
from apex.reading import D


def back(s, pid, amount, ref="R1"):
    return bill.refund(s.con, s.who("accounts"), pid, {"dated": day(0), "account": "2402", "mode": "Bank transfer", "ref": ref, "reason": "Order reduced", "amount": str(amount)})


def adjust(r, amount):
    return {"receipt_id": r["id"], "receipt_no": r["doc_no"], "amount": str(amount)}


# ------------------------------------------------------------------ advances and refunds
def test_a_cancelled_voucher_does_not_change_the_gst_of_its_own_month(s):
    r = rent(s, 118000, order=job(s), dated=-40)
    was = books.gst_report(s.con, day(-60), day(-30))["adv"]
    s.do("owner", "cancel_bill", "receipt", r["id"], "Entered twice")
    assert books.gst_report(s.con, day(-60), day(-30))["adv"] == was and out(s) == [0, 0, 0]


def test_a_refund_takes_the_advance_that_is_free(s):
    """The first advance is on an invoice already, so only what is left of it goes back, and the rest is of the second."""
    from core import billing
    o = job(s)
    a, b = rent(s, 59000, order=o, dated=-12), rent(s, 40000, "0", o, dated=-10)
    s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 10}, day(-5), advance_adjustments=[adjust(a, 50000)]))
    left = total(s, advance.PAID)
    back(s, s.project(o)["id"], 40000)
    assert billing.REFUNDED(b["id"]) == 31000 and billing.REFUNDED(a["id"]) == 9000
    assert total(s, advance.PAID) == 0 < left, "the GST of what was still open on the first, and none for the second"
    sums(s)
    x = ask(s, "accounts", "save_bill", "invoice", {**s.bill("invoice", o, {lines_of(o)[1]["line_id"]: 1}, day(-1)), "advance_adjustments": [adjust(b, 9500)]})      # at once, not a second later
    assert not x["ok"] and "available" in x["error"]


def test_one_advance_listed_twice_on_an_invoice(s):
    o = job(s)
    r = rent(s, 118000, order=o)
    s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 10}, day(-5), advance_adjustments=[adjust(r, 40000), adjust(r, 18000)]))
    assert total(s, 1401) == -6000000 and total(s, advance.PAID) == 915254
    sums(s)


def test_a_mobilisation_receipt_stays_once_it_is_recovered(s):
    o = job(s)
    r = rent(s, 50000, order=o, kind="mobilisation", dated=-12)
    b = s.bill("ra_bill", o, {lines_of(o)[0]["line_id"]: 5}, day(-5), mob_adv_pct="10")
    s.issue(b)
    x = ask(s, "owner", "cancel_bill", "receipt", r["id"], "Entered twice")
    assert not x["ok"] and "RA bill" in x["error"]
    sums(s)


def test_an_ra_bill_stays_once_its_retention_is_claimed(s):
    o = job(s)
    k = lines_of(o)[0]["line_id"]
    a = s.issue(s.bill("ra_bill", o, {k: 4}, day(-8), retention_pct="5"))
    f = s.issue(s.bill("ra_bill", o, {k: 1}, day(-5), retention_pct="0", final_bill=True))
    assert total(s, 2302) == 0 and D(f["abstract"]["retention_release"]) > 0
    x = ask(s, "owner", "cancel_bill", "ra_bill", a["id"], "Wrong rate")
    assert not x["ok"] and f["doc_no"] in x["error"]
    s.do("owner", "cancel_bill", "ra_bill", f["id"], "Wrong rate")
    s.do("owner", "cancel_bill", "ra_bill", a["id"], "Wrong rate")
    assert total(s, 2302) == 0
    sums(s)
    reports_agree(s)


def test_a_final_bill_does_not_claim_retention_that_was_credited(s):
    o = job(s)
    k = lines_of(o)[0]["line_id"]
    a = s.issue(s.bill("ra_bill", o, {k: 4}, day(-8), retention_pct="5"))
    c = s.do("accounts", "credit_note_from_invoice", a["id"])
    c.update(date=day(-6), reason="Goods returned", items=[{**x, "qty": "4"} for x in lines_of(c)[:1]])
    s.issue(s.agree("credit_note", s.do("accounts", "save_bill", "credit_note", c)))
    assert total(s, 2302) == 0
    f = s.bill("ra_bill", o, {k: 1}, day(-5), retention_pct="5", final_bill=True)
    assert D(f["abstract"]["retention_release"]) == 0
    s.issue(f)
    sums(s)
    reports_agree(s)


# ------------------------------------------------------------------ figures
def test_a_figure_is_read_the_same_way_in_the_accounts_as_on_the_document(s):
    assert [D(x) for x in ("\u20b9 1,20,000.50", "Rs. 500", "(100)", "18%", "NaN", "Infinity", "abc", None)] == [D("120000.50"), 500, -100, 18, 0, 0, 0, 0]
    o = job(s, [line("cam", "\u20b9 10", rate="Rs. 1,000")])
    assert s.con.execute("SELECT qty, rate FROM order_lines WHERE project_id = ?", (s.project(o)["id"],)).fetchone()[:] == ("10", "1000.000000")


def test_a_payment_is_not_allocated_above_the_balance(s):
    o = job(s)
    b = s.vendor_bill(s.vendor_po(VEND, o, [line("cam", 1, rate="100.31", so_line=lines_of(o)[0]["line_id"])], day(-9), day(-3)), "V-1", day(-5), "100.31", "18.06")
    p = s.do("accounts", "new_vendor_payment", VEND["name"], b["id"])
    due = D(b["totals"]["grand_total"])
    p.update(amount=str(due + 1), date=day(-1), mode="NEFT / RTGS", ref="N1", allocations=[{"bill_id": b["id"], "amount": str(due + D("0.4")), "tds": "0"}])
    assert "is due" in ask(s, "accounts", "save_vendor_payment", p)["error"]
    p.update(amount=str(due - D("0.3")), allocations=[{"bill_id": b["id"], "amount": str(due - D("0.3")), "tds": "0"}])
    s.do("accounts", "set_vpay_status", s.agree("vendor_payment", s.do("accounts", "save_vendor_payment", p))["id"], "Paid", "")
    r = s.do("accounts", "list_vendor_bills")["rows"][0]
    assert r["balance"] == "0.30" and r["pay_status"] == "Paid"
    sums(s)


def test_the_gst_register_of_an_ra_bill_with_a_discount_on_the_order(s):
    """The discount is in the rates of the RA bill already. The register and the HSN summary took it off again, so less GST was reported than was billed."""
    o = s.do("sales", "new_order", "VA")
    o.update(customer=dict(CUST), subject="Discounted", sline="it", items=[line("cam", 10), line("fix", 1)], date=day(-20), delivery_date=day(30), cust_po_no="PO/9", overall_discount_type="pct", overall_discount_value="10")
    o = s.agree("order", s.do("manager", "save_order", o))
    b = s.bill("ra_bill", o, {lines_of(o)[0]["line_id"]: 4}, day(-5), retention_pct="5")
    s.issue(b)
    t = s.do("accounts", "run_report", "sales_register", {"from": day(-30), "to": day(0)})["totals"]
    got = s.trade.store().load_docs("invoices", None)[0][0]
    assert t["taxable"] == got["abstract"]["value_this"] and D(t["cgst"]) + D(t["sgst"]) == D(got["abstract"]["gst"])
    k = s.do("owner", "run_report", "order_book", {"from": day(-30), "to": day(0)})["rows"][0]
    assert D(k["billed"]) == D(got["abstract"]["value_this"]) and D(k["billed"]) + D(k["balance"]) == D(k["taxable"])
    reports_agree(s)
    c = s.do("accounts", "credit_note_from_invoice", got["id"])
    c.update(date=day(-1), reason=c.get("reason") or "Sales return")
    c["items"] = [{**x, "qty": "4"} for x in lines_of(c)[:1]]
    s.issue(s.agree("credit_note", s.do("accounts", "save_bill", "credit_note", c)))
    reports_agree(s)                                              # the credit came off the retention as well


def test_nothing_is_left_to_bill_on_a_closed_or_cancelled_order(s):
    o = job(s)
    s.do("owner", "set_order_status", o["id"], "Cancelled", "Customer withdrew")
    r = s.do("owner", "run_report", "order_book", {"from": day(-30), "to": day(0)})
    assert r["rows"][0]["balance"] == "0.00" and D(r["totals"]["taxable"]) == 0


# ------------------------------------------------------------------ what a document may hold
def test_a_new_order_never_shares_its_lines_with_another(s):
    o = job(s)
    n = copy.deepcopy(o)
    n.update(id=None, doc_no="", version=0, cust_po_no="PO/2")
    n = s.do("manager", "save_order", n)
    assert not {x["line_id"] for x in lines_of(o)} & {x["line_id"] for x in lines_of(n)}
    sums(s)


def test_who_did_what_is_kept_by_apex_not_by_the_screen(s):
    o = job(s)
    d = {**o, "schema": 99, "created_by": "Somebody", "created_at": "2020-01-01", "status_by": "Somebody", "status_history": [{"status": "Open", "by": "Somebody"}], "approval_log": [{"action": "approved", "by": "Somebody"}]}
    s.do("manager", "save_order", d)
    got = s.trade.store().get_doc("orders", o["id"])
    assert got and got["schema"] == 1 and "Somebody" not in str(got)
    assert len(s.do("manager", "list_orders")["rows"]) == 1


def test_the_company_list_stays_usable(s):
    e = s.do("owner", "init")["entities"] if "entities" in s.do("owner", "init") else s.trade.store().read_setting("entities", [])
    job(s)
    for bad, word in (([], "at least one"), ([{**e[0], "id": None}], "own code"), ([{**e[0], "id": "XX"}], "saved documents"), ([{**e[0], "gstin": "36AAMCV3708M1ZT"}], "GSTIN"), ([{**e[0], "legal_name": " "}], "name")):
        x = ask(s, "owner", "save_entities", copy.deepcopy(bad))
        assert not x["ok"] and word in x["error"], (bad, x)
    assert ask(s, "owner", "save_entities", e)["ok"]
    assert not ask(s, "owner", "save_terms", ["x"])["ok"]


def test_a_vendor_bill_without_a_po_names_its_line_and_its_head(s):
    b = s.do("accounts", "new_vendor_bill", None)
    b.update(vendor=dict(VEND), inv_no="X1", inv_date=day(-2), date=day(-2), taxable="1000", gst="180")
    heads = {r[0]: r[1] for r in s.con.execute("SELECT split, MIN(code) FROM accounts WHERE active = 1 AND type = 'Expense' AND grp <> 'Tax' GROUP BY split")}
    assert "not in the chart" in ask(s, "accounts", "save_vendor_bill", {**b, "cost_account": "10%"})["error"]
    assert "service line" in ask(s, "accounts", "save_vendor_bill", {**b, "cost_account": str(heads["line"])})["error"]
    assert "not in the list" in ask(s, "accounts", "save_vendor_bill", {**b, "cost_account": str(heads["line"]), "sline": "zz"})["error"]
    assert ask(s, "accounts", "save_vendor_bill", {**b, "cost_account": str(heads["line"]), "sline": "in"})["ok"]


@pytest.mark.parametrize(("step", "args"), [("save_order", [None]), ("save_grn", [None]), ("save_lead", [None, 0]), ("compute", [None]), ("save_order", [{"id": [1]}]), ("save_role", [{"label": 5, "perms": [], "funcs": "x"}]),
                                            ("save_order", [{"customer": [], "items": [None, 5], "sline": []}]), ("save_vendor_bill", [{"vendor": 5, "inv_no": False, "tally": {"voucher_no": True}}]), ("import_header", [500])])
def test_a_damaged_request_gets_plain_words(s, step, args):
    x = ask(s, "owner", step, *args)
    assert x["ok"] or not any(w in x["error"] for w in ("An error occurred", "was not found. It may")), x


def test_settings_keep_their_defaults(s):
    a = s.do("owner", "init")["app"]
    s.do("owner", "save_app_settings", {**a, "validity_days": None})
    s.do("owner", "save_app_settings", {**a, "validity_days": "99999999"})
    assert s.do("sales", "new_quote", "VA")["valid_until"] > day(0)


def test_the_bar_over_a_pdf_has_its_own_style():
    from conftest import ROOT
    js, css = ((ROOT / "trade" / "ui" / f).read_text(encoding="utf-8") for f in ("apex.js", "apex.css"))
    assert 'class="axhead"><h2 id="axPaperH"' in js and "#axPaper .axhead {" in css, "axbar is the thin bar of a chart: 4 px high"


def test_the_layout_is_filled_once_after_the_upgrade(s):
    assert s.con.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()[0] == str(db.SCHEMA_VERSION)
    assert s.con.execute("SELECT value FROM meta WHERE key = 'advance_use'").fetchone() is None or not s.con.execute("SELECT 1 FROM meta WHERE value = 'to fill'").fetchone()
