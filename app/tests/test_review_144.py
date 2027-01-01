# ruff: noqa: F811 - s, w, browser and base are fixtures
"""The points of the outside review of 1.4.4 (docs/REVIEW-1.4.4.md), other than those about records in OneDrive, which are in test_shared.py."""
import base64
import io
import json
import re
import threading
import zipfile

import pytest
from test_map import base, desk  # noqa: F401 - base is a fixture
from test_print_129 import challan
from test_review_money import ask
from test_screens import browser  # noqa: F401 - a fixture
from test_trade import CUST, day, job, lines_of, s, sign_in  # noqa: F401 - s is a fixture

from apex import bill, books, db, expense
from apex.db import Problem

from core import v43  # noqa: E402, I001 - trade/ is on the path once apex is imported
from core.storage import atomic_write_json

HERE = {**CUST, "name": "Registered Hotels", "gstin": "36AABCU9603R1ZO", "state_code": "36", "address": "Road 9, Banjara Hills\nHyderabad - 500 034, Telangana"}
AWAY = {**CUST, "name": "Bengaluru Hotels", "gstin": "29AAGCB7383J1Z4", "state_code": "29", "address": "12 MG Road\nBengaluru 560 001, Karnataka"}


# ------------------------------------------------------------------ High
@pytest.mark.parametrize("cust, charge", [(HERE, "Yes"), (AWAY, "Yes"), (HERE, "No"), (AWAY, "No")])
def test_r01_the_e_invoice_file_agrees_with_itself(s, cust, charge):
    o = s.order(cust, "Cabling", "it", [{"type": "item", "desc": f"Item {n}", "hsn": "85444999", "qty": "3", "unit": "Nos", "rate": rate, "gst_pct": gst} for n, (rate, gst) in enumerate((("33.35", "18"), ("71.15", "18"), ("40", "5")))], day(-9), day(30), "PO/2")
    b = s.issue(s.bill("invoice", o, {x["line_id"]: x["qty"] for x in lines_of(o)}, day(-3), reverse_charge=charge))
    v = s.con.execute("SELECT * FROM invoices WHERE ext = ?", (b["id"],)).fetchone()
    d = bill.einvoice(s.con, v)[0]
    val, items, p = d["ValDtls"], d["ItemList"], lambda x: round(x * 100)
    assert d["TranDtls"]["RegRev"] == charge[0]
    for k in ("Igst", "Cgst", "Sgst"):
        assert sum(p(i[k + "Amt"]) for i in items) == p(val[k + "Val"]), k
        assert (val[k + "Val"] > 0) == ((k == "Igst") == (cust is AWAY)), "the tax is that of the place of supply"
    for r in (18, 5):                                             # the portal works the tax out from the value and the rate
        mine = [i for i in items if i["GstRt"] == r]
        assert abs(sum(i["IgstAmt"] + i["CgstAmt"] + i["SgstAmt"] for i in mine) - sum(i["AssAmt"] for i in mine) * r / 100) < .02
    assert p(val["TotInvVal"]) == v["grand"] == sum(p(i["TotItemVal"]) for i in items) + p(val["RndOffAmt"])
    if charge == "Yes":
        assert v["cgst"] == v["igst"] == 0 and all(i["TotItemVal"] == i["AssAmt"] for i in items), "it is not charged"


# ------------------------------------------------------------------ Medium
def test_r07_two_people_cannot_pay_the_same_bill_at_the_same_moment(s, monkeypatch):
    job(s)
    f = {"dated": day(-1), "account": "4121", "line": "it", "payee": "Raju Transport", "bill_no": "12", "amount": "2500", "note": "Tempo", "paid_by": "acct:2402", "mode": "UPI", "ref": "U1"}
    real, both, out = expense._once, threading.Barrier(2, timeout=1), []

    def once(con, v):
        real(con, v)
        try:
            both.wait()                                          # both have looked before either saves, when that is possible
        except threading.BrokenBarrierError:
            pass
    monkeypatch.setattr(expense, "_once", once)

    acc = s.who("accounts")

    def pay():
        con = db.connect(s.app.config["DB"])
        try:
            out.append(expense.pay_now(con, acc, 1, f)[0])
        except Problem as e:
            out.append(str(e))
        finally:
            con.close()
    two = [threading.Thread(target=pay) for _ in range(2)]
    for t in two:
        t.start()
    for t in two:
        t.join()
    assert sorted(type(x).__name__ for x in out) == ["int", "str"] and "already entered" in str(out)
    assert s.con.execute("SELECT COUNT(*) FROM moneys WHERE kind = 'Payment'").fetchone()[0] == 1


LONG = "The Greater Hyderabad Municipal Corporation Employees Housing Society "


@pytest.mark.parametrize("one, two", [(LONG + "Phase One", LONG + "Phase Two"), ("हैदराबाद होटल", "बेंगलुरु होटल")])
def test_r10_the_notes_of_two_customers_stay_apart(s, one, two):
    s.do("sales", "add_note", one, "Pays late")
    s.do("sales", "add_note", two, "Pays early")
    see = lambda c: [n["text"] for n in s.do("sales", "customer_view", c)["notes"]]  # noqa: E731
    assert see(one) == ["Pays late"] and see(two) == ["Pays early"] and see(one.upper()) == ["Pays late"]


def test_r10_the_notes_of_before_go_on(s):
    old = s.trade.store().p("v4", "notes-harbour-hotels.json")
    s.do("sales", "add_note", "Someone", "x")                     # makes the folder
    atomic_write_json(old, {"customer": "Harbour Hotels", "notes": [{"id": "a1", "text": "Old", "by": "Somebody", "at": "2026-01-01T10:00:00"}]})
    see = lambda c: [n["text"] for n in s.do("sales", "customer_view", c)["notes"]]  # noqa: E731
    assert see("HARBOUR HOTELS") == ["Old"]
    n = s.do("sales", "add_note", "Harbour Hotels", "New")
    assert see("Harbour Hotels") == ["New", "Old"]
    s.do("sales", "delete_note", "Harbour Hotels", n["id"])
    assert see("Harbour Hotels") == ["Old"]


def got(s, who, *step):
    r = ask(s, who, *step)                                        # with the rights of that person, and in one window
    assert r["ok"], r
    return r["data"]


def bring_in(s, kind, text, mapping):
    r = got(s, "sales", "master_import_read", kind, "list.csv", base64.b64encode(text.encode()).decode())
    return got(s, "sales", "master_import_apply", kind, r["header_row"], mapping)


def test_r11_an_imported_row_meets_what_a_typed_one_meets(s):
    names = "Description,Make,Model,List Rate\nCamera,Bosch,B1,1250\nSwitch,Cisco,C1,-5\nCable,Finolex,F1,90\n"
    m = ["desc", "make", "model", "list_rate"]
    r = bring_in(s, "product", names, m)
    assert (r["added"], r["updated"], r["skipped"]) == (2, 0, 1) and "Switch" in r["problems"][0] and "List rate" in r["problems"][0]
    rows = {x["desc"]: x for x in s.trade.store().load_docs("masters/products", None)[0]}
    assert "Switch" not in rows and rows["Camera"]["rate_from"] == day(0), "a list rate has the date from which it is valid"
    assert bring_in(s, "product", names, m)["updated"] == 0


def test_r11_an_earlier_name_is_not_taken_again(s):
    c = s.do("sales", "save_master", "customer", {"name": "Old Harbour", "gstin": "36AABCU9603R1ZO"})
    s.do("sales", "save_master", "customer", {**c, "name": "New Harbour"})
    r = bring_in(s, "customer", "Name,Phone\nOld Harbour,1\nNew Harbour,2\nThird,3\n", ["name", "phone"])
    assert (r["added"], r["updated"], r["skipped"]) == (1, 1, 1) and "earlier name of New Harbour" in r["problems"][0]
    rows = {x["name"]: x for x in s.trade.store().load_docs("masters/customers", None)[0]}
    assert "Old Harbour" not in rows and rows["New Harbour"]["former"] == ["Old Harbour"] and (rows["New Harbour"]["phone"], rows["New Harbour"]["state_code"]) == ("2", "36")


def test_r11_what_a_colleague_saved_meanwhile_stays(s, monkeypatch):
    s.do("sales", "save_master", "customer", {"name": "Harbour", "phone": "1"})
    store = type(s.trade.store())
    real, done = store.save_doc, []

    def save(self, folder, d, version=None, force=False, *a, **k):
        if folder == "masters/customers" and not done:
            done.append(1)
            now = self.get_doc(folder, d["id"])
            real(self, folder, {**now, "phone": "9", "email": "a@b.in"}, now["version"])
        return real(self, folder, d, version, force, *a, **k)
    monkeypatch.setattr(store, "save_doc", save)
    r = bring_in(s, "customer", "Name,Phone\nHarbour,2\nThird,3\n", ["name", "phone"])
    rows = {x["name"]: x for x in s.trade.store().load_docs("masters/customers", None)[0]}
    assert (r["added"], r["skipped"]) == (1, 1) and "was changed by" in r["problems"][0]
    assert (rows["Harbour"]["phone"], rows["Harbour"]["email"], rows["Third"]["phone"]) == ("9", "a@b.in", "3")


def test_r11_the_rows_left_out_are_shown(browser, base):
    pg = desk(browser, base, "sales")
    pg.evaluate("goTab('masters:product')")
    pg.wait_for_function("DD.m === 'product'")
    pg.set_input_files("#mFile", {"name": "list.csv", "mimeType": "text/csv", "buffer": b"Description,List Rate\nZz camera,1250\nZz <b>switch</b>,-5\n"})
    pg.locator("#miTbl select").nth(1).select_option("list_rate")
    pg.get_by_role("button", name="Import", exact=True).last.click()
    pg.get_by_text("Rows Not Imported").wait_for()
    assert pg.get_by_text("Zz <b>switch</b>: List rate").count() == 1


# ------------------------------------------------------------------ Low
def test_r13_a_limit_that_is_not_known_yet_is_the_owners_too(s):
    assert not ask(s, "admin", "save_app_settings", {"appr_new_limit": 5})["ok"]
    assert ask(s, "admin", "save_app_settings", {"validity_days": 20})["ok"]
    assert ask(s, "owner", "save_app_settings", {"appr_so_value": 5})["ok"]


def test_r14_a_journal_is_not_reversed_on_a_day_to_come(w):
    acc = w.u("acc")
    eid = books.journal(w.con, acc, {"dated": day(-2), "note": "Transfer"}, [{"account": "2401", "dr": "10"}, {"account": "2402", "cr": "10"}])
    with pytest.raises(Problem, match="cannot be in the future"):
        books.reverse(w.con, acc, eid, {"reason": "Wrong", "dated": day(1)})
    assert books.reverse(w.con, acc, eid, {"reason": "Wrong", "dated": day(0)})


def test_r17_another_person_does_not_use_up_what_waits_for_the_first(s):
    a, b = s.app.test_client(), s.app.test_client()
    sign_in(a, "sales"), sign_in(b, "owner")
    carry = next(c.cell_contents for c in s.app.view_functions["more_of"].__wrapped__.__closure__ if isinstance(c.cell_contents, dict))
    token = s.con.execute("SELECT token FROM sessions WHERE user_id = ? ORDER BY rowid DESC", (s.who("sales")["id"],)).fetchone()[0]
    carry["t"] = (token, {"x": 1})
    assert b.get("/app-more/t").get_json() is None
    assert a.get("/app-more/t").get_json() == {"x": 1}
    assert a.get("/app-more/t").get_json() is None


def test_r18_a_file_that_is_too_long_is_refused_in_words(s):
    o = s.order(HERE, "Cabling", "it", [{"type": "item", "desc": "Cable", "hsn": "85444999", "qty": "3", "unit": "Nos", "rate": "100", "gst_pct": "18"}], day(-9), day(30), "PO/2")
    b = s.issue(s.bill("invoice", o, {x["line_id"]: x["qty"] for x in lines_of(o)}, day(-3)))
    c = s.app.test_client()
    sign_in(c, "accounts")
    good = json.dumps([{"Irn": "ab" * 32, "AckNo": 1, "AckDt": day(0), "SignedQRCode": "eyJ" + "x" * 400, "DocNo": b["doc_no"]}])
    send = lambda raw: c.post(f"/app-einvoice/{b['id']}", data={"file": (io.BytesIO(raw.encode()), "a.json")}, headers={"X-CSRF": c.apex})  # noqa: E731
    r = send(good + " " * 2_000_000 + "x")
    assert r.status_code == 400 and "too large" in r.get_json()["error"]
    assert send(good).status_code == 200


def test_r19_a_sent_challan_takes_no_new_particulars(s):
    dc = challan(s, job(s))
    store = s.trade.store()
    disk = store.get_doc("dcs", dc["id"])
    disk.pop("project_id", None)
    store.save_doc("dcs", disk, None, True)
    got = s.do("sales", "save_dc", {**disk, "project_id": "7", "vehicle": "TS 09"})
    assert not got.get("project_id") and got["status"] == "Issued"


def test_r20_two_pdfs_of_one_name_are_both_in_the_zip(s, tmp_path, monkeypatch):
    made = []

    def pdf(self, kind, did):
        p = tmp_path / did / "Quotation Draft.pdf"
        p.parent.mkdir()
        p.write_bytes(did.encode())
        made.append(did)
        return {}, str(p)
    from api.logistics import LogisticsMixin
    monkeypatch.setattr(LogisticsMixin, "_doc_pdf", pdf)
    r = s.do("sales", "bulk_pdfs", "quote", ["a", "b", "c"])
    with zipfile.ZipFile(r["path"]) as z:
        assert z.namelist() == ["Quotation Draft.pdf", "Quotation Draft (1).pdf", "Quotation Draft (2).pdf"] and [z.read(n) for n in z.namelist()] == [b"a", b"b", b"c"]
    assert made == ["a", "b", "c"]


def test_r21_the_list_of_reports_is_that_of_the_person(s):
    mine = {r["key"] for r in got(s, "sales", "report_list")}
    assert mine == {"order_book", "order_lines", "exceptions"} < {r["key"] for r in got(s, "accounts", "report_list")}
    assert all(ask(s, "sales", "run_report", k)["ok"] for k in mine)


def test_r23_the_same_product_at_two_costs_keeps_both(s):
    q = s.do("owner", "new_quote", "VA")
    two = [{"type": "item", "desc": "Camera", "make": "Bosch", "model": "B1", "hsn": "85258900", "qty": "1", "unit": "Nos", "rate": "200", "gst_pct": "18", "cost": c} for c in ("100", "150")]
    q.update(customer=dict(CUST), subject="Two floors", items=two)
    q = s.do("owner", "save_quote", q)
    seen = got(s, "sales", "get_quote", q["id"])
    assert all("cost" not in x for x in seen["items"]), "Sales does not see it"
    got(s, "sales", "save_quote", {**seen, "subject": "Two floors, revised"}, seen["version"])
    assert [x["cost"] for x in s.trade.store().get_quote(q["id"])["items"]] == ["100", "150"]


@pytest.mark.parametrize("wrong", [7, ["a"], {"a": 1}])
def test_r24_a_damaged_document_does_not_stop_the_list_of_copies(tmp_path, wrong):
    (tmp_path / "bad.json").write_text(json.dumps({"id": wrong}), encoding="utf-8")
    for n in ("ab.json", "ab-FRONT.json"):
        (tmp_path / n).write_text(json.dumps({"id": "ab", "version": 1}), encoding="utf-8")
    got = v43.conflict_groups(str(tmp_path))
    assert sorted((g["id"], len(g["copies"]), bool(g.get("unreadable"))) for g in got) == [("", 1, True), ("ab", 2, False)]


def test_r28_r29_a_lead_and_a_page_that_did_not_open(browser, base):
    pg = desk(browser, base, "sales")
    assert pg.evaluate("ldPri({priority: '<img src=x>'})").count("<img") == 0
    assert "ldpri-High" in pg.evaluate("ldPri({priority: 'High'})")
    # a page of the browser itself, as when Apex has stopped: the window cannot look into it
    r = pg.evaluate("""() => { S.view = 'apex'; const f = document.getElementById('apexFrame'); Object.defineProperty(f, 'contentDocument', { get: () => null, configurable: true });
        try { window.apexShown('/projects/1'); return 'ok'; } catch (e) { return String(e); } finally { delete f.contentDocument; } }""")
    assert r == "ok"


# ------------------------------------------------------------------ not changed, and why it is right
def test_r06_r15_the_tax_on_an_advance_is_always_two_equal_halves():
    from core import billing
    for paise in (*range(1, 4000, 7), 123456789):
        g = billing.advance_gst(str(paise / 100), {"service_pct": 100, "gst_pct": 18}, "INTRA")
        assert not g or g["cgst"] == g["sgst"] and bridge_p(g["tax"]) % 2 == 0, paise


def bridge_p(x):
    from apex import bridge
    return bridge.P(x)


def test_r08_an_advance_goes_back_only_as_far_as_the_project_still_has_one(w):
    from test_books import balanced, project
    pid, _ = project(w)
    acc = w.u("acc")
    cust = w.con.execute("SELECT customer_id FROM projects WHERE id = ?", (pid,)).fetchone()[0]
    get = lambda n: bill.save_money(w.con, acc, "Receipt", {"dated": day(-2), "account": "2402", "mode": "UPI", "ref": n, "amount": "100", "party_id": cust, "advance": "100", "project_id": pid}, [])[0]  # noqa: E731
    one, two = get("A"), get("B")
    rev = lambda m: w.con.execute("SELECT rev FROM moneys WHERE id = ?", (m,)).fetchone()[0]  # noqa: E731
    half = {k: v // 2 for k, v in bill.advance_held(w.con, pid).items()}
    books.post(w.con, acc, "journal", None, day(-1), "One of them used", [*[books.ln(bill.CUST_ADVANCE, k, v, pid) for k, v in half.items()], books.ln(2402, books.HQ, -sum(half.values()))])
    bill.decide_money(w.con, acc, one, {"to": "Reversed", "reason": "Bounced", "rev": rev(one)})
    assert sum(bill.advance_held(w.con, pid).values()) == 0
    with pytest.raises(Problem, match="already adjusted"):
        bill.decide_money(w.con, acc, two, {"to": "Reversed", "reason": "Bounced", "rev": rev(two)})
    balanced(w)


def test_r09_everyone_who_sees_a_customer_also_prepares_the_customer_list(s):
    for who in ("owner", "admin", "sales", "manager", "accounts"):
        assert ask(s, who, "add_note", "Harbour Hotels", f"From {who}")["ok"], "the follow-up of a payment is written by Accounts"
    for step in (("customer_view", "Harbour Hotels"), ("add_note", "Harbour Hotels", "x")):
        assert not ask(s, "site", *step)["ok"]


def test_r12_the_gst_report_shows_no_tax_for_a_supply_under_reverse_charge(s):
    o = s.order(AWAY, "Cabling", "it", [{"type": "item", "desc": "Cable", "hsn": "85444999", "qty": "3", "unit": "Nos", "rate": "100", "gst_pct": "18"}], day(-9), day(30), "PO/2")
    s.issue(s.bill("invoice", o, {x["line_id"]: x["qty"] for x in lines_of(o)}, day(-3), reverse_charge="Yes"))
    v, _, table = books.gst_report(s.con, day(-9), day(0))["b2b"][0]
    assert [(t["rate"], t["base"], t["cgst"], t["sgst"], t["igst"]) for t in table] == [("18", 30000, 0, 0, 0)] and v["reverse_charge"]


def test_r31_nothing_typed_by_a_person_goes_into_an_attribute_unescaped():
    from conftest import ROOT
    seen = 0
    for f in (ROOT / "apex" / "templates").glob("*.html"):
        for x in re.findall(r"\bextra=('[^']*'(?: ~ [^,)]+\)?)?)", f.read_text(encoding="utf-8")):
            seen += 1
            assert re.fullmatch(r"'[^']*'( ~ today\(\).*)?", x), (f.name, x)
    assert seen > 40
