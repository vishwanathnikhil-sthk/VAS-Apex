# ruff: noqa: F811 - s, browser and base are fixtures of other files
"""What the review of 1.2.0 found. The numbers are those of docs/BUGS-FIXED.md."""
import io
from decimal import Decimal

import pypdf
import pytest
from test_expense import decide, put
from test_map import base, desk  # noqa: F401 - a fixture
from test_review_money import ask
from test_screens import browser  # noqa: F401 - a fixture
from test_subcon import HELD, SUBCON, ra, work
from test_trade import day, job, line, lines_of, part, s, sign_in, sums, total  # noqa: F401 - s is a fixture

from apex import bill, books, expected, expense, plan, subcon, tax
from apex.db import Problem

from core.storage import StorageError  # noqa: E402, I001 - trade/ is on the path once apex is imported


def measured(s, accepted=4, **more):
    wo = work(s, **more)
    s.got(wo, accepted, day(-8), "MB-1")
    return wo


def draft(s, wo, **more):
    b = s.do("accounts", "new_vendor_bill", wo["id"])
    b.update(inv_no="X/1", inv_date=day(-5), date=day(-5), **more)
    return s.do("accounts", "save_vendor_bill", b)


def upload(s, who, form, files=0):
    c = s.app.test_client()
    sign_in(c, who)
    return c.post("/projects/1/expenses", data={**form, "file": [(io.BytesIO(b"%PDF-1.4 " + bytes([i])), f"b{i}.pdf") for i in range(files)]}, headers={"X-CSRF": c.apex})


TEMPO = {"dated": day(-1), "account": "4121", "line": "it", "note": "Tempo", "payee": "Raju Transport", "bill_no": "12", "amount": "2500", "paid_by": "acct:2401"}


# ------------------------------------------------------------------ 1 and 2: the type of an order that was issued
def test_1_an_issued_work_order_stays_one_and_its_bills_keep_their_retention(s):
    wo = measured(s)
    b = ra(s, wo, "RA/1")
    a = {**s.do("manager", "amend_vendor_po", wo["id"]), "work_type": ""}
    r = ask(s, "manager", "save_vendor_doc", "vendor_po", a)
    assert not r["ok"] and "cannot become a purchase order" in r["error"]
    a = s.agree("vendor_po", s.do("manager", "save_vendor_doc", "vendor_po", {**a, "work_type": "Labour With Material"}))        # the type of work may change
    assert not ask(s, "manager", "save_vendor_doc", "vendor_po", {**a, "work_type": ""})["ok"], "nor from the draft of the amendment"
    d = s.do("accounts", "save_vendor_bill", {**s.do("accounts", "get_vendor_bill", b["id"]), "notes": "checked"})
    assert Decimal(d["retention"]) == 200 and total(s, HELD) == -20000
    sums(s)
    n = s.do("manager", "new_work_order", "")                               # a draft that never went out can be either
    n = s.do("manager", "save_vendor_doc", "vendor_po", {**n, "vendor": dict(SUBCON), "items": [line("fix", 1, rate="5")]})
    assert "work_type" not in s.do("manager", "save_vendor_doc", "vendor_po", {**n, "work_type": ""})


def test_2_a_purchase_order_amended_into_a_work_order_is_on_the_subcontractors_page(s):
    po = s.vendor_po(SUBCON, job(s), [line("fix", 10, rate="500")], day(-15), day(5))
    assert not subcon.work_orders(s.con)
    a = {**s.do("manager", "amend_vendor_po", po["id"]), "work_type": "Labour Only", "retention_pct": "5"}
    d = s.agree("vendor_po", s.do("manager", "save_vendor_doc", "vendor_po", a))
    s.do("manager", "set_vendor_status", "vendor_po", d["id"], "Issued", {})
    assert [r["value"] for r in subcon.work_orders(s.con)] == [500000]


# ------------------------------------------------------------------ 3: measuring the installation of a product with serial numbers
def test_3_work_is_measured_without_the_serial_numbers_of_the_product(s):
    s.do("sales", "save_master", "product", {"desc": "Dome camera", "model": "DC-1", "unit": "Nos", "gst_pct": "18", "list_rate": "100", "serials": "Yes"})
    o = job(s, [part("All"), {**line("cam", 10), "desc": "Dome camera", "model": "DC-1", "inst_rate": "500"}])
    d = s.do("manager", "new_work_order", o["id"])
    d.update(vendor=dict(SUBCON), date=day(-9), delivery_date=day(9))
    lines_of(d)[0]["rate"] = "100"
    d = s.agree("vendor_po", s.do("manager", "save_vendor_doc", "vendor_po", d))
    s.do("manager", "set_vendor_status", "vendor_po", d["id"], "Issued", {})
    s.got(d, "2.5", day(-3), "MB-1")
    assert subcon.work_orders(s.con)[0]["measured"] == 25000
    po = s.vendor_po(SUBCON, o, [{**line("cam", 2, rate="90"), "desc": "Dome camera", "model": "DC-1"}], day(-5), day(5))
    with pytest.raises(StorageError, match="serial number"):
        s.got(po, 2, day(-2), "DC-1")                                       # the camera itself still needs them


# ------------------------------------------------------------------ 4 to 6: the retention percentage
@pytest.mark.parametrize("pct", ["abc", "five", "NaN", "1e1", "5 per cent"])
def test_4_retention_that_is_not_a_number_is_refused(s, pct):
    with pytest.raises(StorageError, match="must be a number"):
        work(s, pct=pct)


@pytest.mark.parametrize(("pct", "kept"), [("5%", "5"), ("7.5", "7.5"), ("", "0"), (5, "5")])
def test_4_retention_as_people_type_it(s, pct, kept):
    assert work(s, pct=pct)["retention_pct"] == kept


def test_5_less_retention_than_the_work_order_needs_approval(s):
    wo = measured(s)
    b = draft(s, wo, retention="0")
    assert b["approval"]["state"] == "pending" and "holds 5%" in b["_match"][0], b["_match"]
    with pytest.raises(StorageError, match="needs approval"):
        s.do("accounts", "set_vbill_status", b["id"], "Booked", "")
    s.agree("vendor_bill", b)
    b = s.do("accounts", "save_vendor_bill", {**s.do("accounts", "get_vendor_bill", b["id"]), "retention": "10"})
    assert b["approval"]["state"] == "pending", "another figure is approved again"
    for keep in ("200", "199.50", "300", ""):                                # the same, a rounding, more, and worked out by Apex
        b = s.do("accounts", "save_vendor_bill", {**b, "retention": keep})
        assert b["approval"]["state"] == "none" and not b["_match"], keep
    b = s.do("accounts", "set_vbill_status", b["id"], "Booked", "")
    s.do("accounts", "release_retention", b["id"], "150", day(-1), "")
    assert not s.do("accounts", "get_vendor_bill", b["id"])["_match"]
    sums(s)


def test_6_another_work_order_on_the_page_brings_its_own_retention(browser, base):
    g = desk(browser, base, "owner")
    ids = g.evaluate("""async () => { const out = []; for (const pct of ['5', '10']) {
      let d = await call('new_work_order', ''); Object.assign(d, { vendor: { name: 'Screen Fitters' }, retention_pct: pct, date: addDays(todayISO(), -9), delivery_date: addDays(todayISO(), 9),
        items: [{ type: 'item', desc: 'Work', hsn: '995461', unit: 'Sqm', qty: '10', rate: '100', gst_pct: '18' }] });
      d = await call('save_vendor_doc', 'vendor_po', d); await call('set_vendor_status', 'vendor_po', d.id, 'Issued', {});
      const m = await call('new_grn', d.id); m.items[0].qty = '10'; await call('record_grn', (await call('save_grn', m)).id); out.push(d.id); } return out; }""")
    g.evaluate("id => newVB(id)", ids[0])
    g.wait_for_timeout(700)
    g.fill('[data-vb="inv_no"]', "SCREEN/1")
    g.click('[data-vbb="save"]')
    g.wait_for_timeout(900)
    assert float(g.evaluate("AP.vb.retention")) == 50
    g.select_option('[data-vb="po_id"]', ids[1])
    g.wait_for_timeout(400)
    assert "10%" in g.inner_text("#vbRetHint") and "100.00" in g.inner_text("#vbWorkBody")
    g.click('[data-vbb="save"]')
    g.wait_for_timeout(900)
    assert (float(g.evaluate("AP.vb.retention")), g.evaluate("AP.vb._match")) == (100, [])
    assert not g.faults
    g.context.close()


# ------------------------------------------------------------------ 7 to 10: site expenses
def test_7_too_many_files_are_refused_before_the_expense_is_saved(s):
    job(s)
    me = {**TEMPO, "paid_by": str(s.who("accounts")["id"])}
    for form in (TEMPO, me):
        r = upload(s, "accounts", form, 31)
        assert r.status_code == 400 and "30 files" in r.text
    assert [s.con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("moneys", "expenses")] == [0, 0]
    assert upload(s, "accounts", TEMPO, 30).status_code == 302
    assert s.con.execute("SELECT COUNT(*) FROM files WHERE kind = 'money'").fetchone()[0] == 30


def test_8_a_bill_is_entered_once_whoever_paid_it(s):
    job(s)
    pay = lambda **more: expense.pay_now(s.con, s.who("accounts"), 1, {**TEMPO, **more})  # noqa: E731
    mid, _ = pay()
    with pytest.raises(Problem, match="already entered"):
        pay(payee="raju transport")
    with pytest.raises(Problem, match="already entered"):
        put(s, account="4121", payee="Raju Transport", bill_no="12", amount="2500")
    pay(bill_no="13"), pay(bill_no=""), pay(bill_no=""), pay(amount="2501")
    bill.decide_money(s.con, s.who("accounts"), mid, {"to": "Reversed", "reason": "Wrong bank", "rev": s.con.execute("SELECT rev FROM moneys WHERE id = ?", (mid,)).fetchone()[0]})
    rid = put(s, account="4121", payee="Raju Transport", bill_no="12", amount="2500")
    with pytest.raises(Problem, match="already entered"):
        pay()
    decide(s, "owner", rid, "Refused")
    pay()


def test_9_nobody_approves_the_payment_of_their_own_expenses(s):
    job(s)
    rid = put(s, "admin", amount="150000")
    decide(s, "owner", rid)
    mid, wait = expense.reimburse(s.con, s.who("accounts"), {"dated": day(0), "account": "2402", "mode": "UPI", "ref": "U"}, [rid])
    assert wait
    f = {"to": "Posted", "rev": s.con.execute("SELECT rev FROM moneys WHERE id = ?", (mid,)).fetchone()[0]}
    with pytest.raises(Problem, match="your own expenses"):
        bill.decide_money(s.con, s.who("admin"), mid, f)
    assert bill.decide_money(s.con, s.who("owner"), mid, f) == "Posted" and total(s, 1435) == 0


def test_10_the_expenses_page_links_only_to_what_the_person_may_open(s):
    job(s)
    assert upload(s, "accounts", TEMPO).status_code == 302
    for who, sees in (("accounts", True), ("manager", False)):
        c = s.app.test_client()
        sign_in(c, who)
        t = c.get("/projects/1/expenses").text
        assert "Tempo" in t and ("/money/" in t) == sees, who


# ------------------------------------------------------------------ 11 and 12: what is payable to subcontractors
def test_11_payables_on_an_earlier_day_leave_out_a_later_release(s):
    b = ra(s, measured(s), "RA/1")
    s.pay(SUBCON, b, "4520", day(-4), "U1")
    s.do("accounts", "release_retention", b["id"], "150", day(-1), "")
    owed = lambda n: [Decimal(r["balance"]) for r in s.do("accounts", "run_report", "payables", {"as_on": day(n)})["rows"]]  # noqa: E731
    assert (owed(-5), owed(-4), owed(-2), owed(-1), owed(0)) == ([4520], [], [], [150], [150])


def test_12_what_is_owed_follows_the_class_of_the_vendor(s):
    po = s.vendor_po(SUBCON, job(s), [line("cam", 10, rate="500")], day(-15), day(-5))
    s.got(po, 10, day(-8), "DC-1")
    m = s.vendor_bill(po, "M/1", day(-6), "5000", "900")
    assert total(s, 1302) == -590000
    wo = measured(s)                                                         # now a subcontractor
    assert (total(s, 1302), total(s, 1304)) == (0, -590000)
    s.pay(SUBCON, m, "5900", day(-3), "U0")
    b = ra(s, wo, "RA/1")
    s.pay(SUBCON, b, "4520", day(-3), "U1")
    v = s.con.execute("SELECT * FROM vendors WHERE name = ?", (SUBCON["name"],)).fetchone()
    tax.save_vendor(s.con, s.who("accounts"), v["id"], {"kind": "Subcontractor", "msme": "Micro", "rev": v["rev"]})
    s.do("accounts", "release_retention", b["id"], "150", day(-1), "")
    assert (total(s, 1303), total(s, 1304)) == (-15000, 0)
    s.do("accounts", "cancel_retention_release", b["id"])
    assert (total(s, 1303), total(s, 1304), total(s, HELD)) == (0, 0, -20000)
    sums(s)


# ------------------------------------------------------------------ 13 to 16: figures on the pages
def test_13_the_advance_of_a_subcontractor_is_on_the_page_of_the_project(s):
    work(s)
    s.pay(SUBCON, None, "3000", day(-1), "U-ADV")
    assert subcon.advances(s.con, 1) == 300000
    c = s.app.test_client()
    sign_in(c, "owner")
    assert "Unadjusted advances" in c.get("/projects/1/subcontractors").text


def test_14_the_forecast_has_the_opening_balances(s):
    job(s)
    work(s)
    cid, vid = (s.con.execute(f"SELECT id FROM {t} LIMIT 1").fetchone()[0] for t in ("customers", "vendors"))
    before = expected.forecast(s.con)[0][0]["by"]
    books.journal(s.con, s.who("owner"), {"dated": day(-3), "note": "From the CA", "opening": "yes"}, [
        {"account": "2301", "customer_id": str(cid), "line": "hq", "dr": "900", "cr": ""}, {"account": "1302", "vendor_id": str(vid), "line": "hq", "dr": "", "cr": "400"}, {"account": "2402", "line": "hq", "dr": "", "cr": "500"}])
    bill.save_money(s.con, s.who("accounts"), "Receipt", {"party_id": cid, "dated": day(0), "account": "2402", "mode": "UPI", "amount": "300", "ref": "1"}, [("copening", cid, "300")])
    now = expected.forecast(s.con)[0][0]["by"]
    assert (now["bills_in"] - before["bills_in"], now["bills_out"] - before["bills_out"]) == (60000, 40000)


def test_15_a_rupee_of_rounding_is_not_work_left_to_bill(s):
    wo = measured(s, "3", qty="3", rate="333.40")
    ra(s, wo, "RA/1", taxable="1000")
    assert subcon.work_orders(s.con)[0]["to_bill"] == 0
    wo = measured(s, "3", qty="3", rate="334")
    ra(s, wo, "RA/2", taxable="1000")
    assert subcon.work_orders(s.con)[0]["to_bill"] == 200


def test_15_an_expense_that_waits_is_named_before_the_project_is_closed(s):
    job(s)
    p = s.con.execute("SELECT * FROM projects").fetchone()
    assert not any("expense" in x for x in plan.before_close(s.con, p))
    rid = put(s)
    assert "1 site expense is pending approval" in plan.before_close(s.con, p)
    decide(s, "owner", rid)
    assert not any("expense" in x for x in plan.before_close(s.con, p))


def test_16_the_entries_of_a_release_and_an_expense_lead_back_to_them(s):
    b = ra(s, measured(s), "RA/1")
    s.do("accounts", "release_retention", b["id"], "150", day(-1), "")
    rid = put(s)
    decide(s, "owner", rid)
    c = s.app.test_client()
    sign_in(c, "accounts")
    one = lambda sql: s.con.execute(sql).fetchone()[0]  # noqa: E731
    vb = one("SELECT id FROM vbills")
    assert f'href="/vendor-bills/{vb}"' in c.get(f"/accounts/entries/{one('SELECT id FROM entries WHERE kind = ' + repr('vretention'))}").text
    assert f'href="/expenses/{rid}"' in c.get(f"/accounts/entries/{one('SELECT id FROM entries WHERE kind = ' + repr('expense'))}").text


def test_16_the_papers_use_the_words_of_a_work_order(s):
    wo = work(s)
    g = s.got(wo, 4, day(-8), "MB-1")
    pdf = pypdf.PdfReader(s.do("manager", "export_grn_pdf", g["id"], False)["path"])
    t = " ".join(x.extract_text() for x in pdf.pages)
    assert "GRN VA" not in t and "Work Measurement" in t and pdf.metadata.title != "Goods Received Note"
    t = " ".join(x.extract_text() for x in pypdf.PdfReader(s.do("manager", "export_vendor_po_pdf", wo["id"], False)["path"]).pages)
    assert "General notes" in t and "Terms of purchase" not in t
