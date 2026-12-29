# ruff: noqa: F811 - s is a fixture of test_trade.py
"""What the review of 1.1.0 found. The numbers are those of docs/BUGS-FIXED.md."""
import io
import re
import sqlite3
import zipfile

import openpyxl
import pypdf
import pytest
from test_map import base, desk  # noqa: F401 - a fixture
from test_review_103 import call, sign_in
from test_review_103_money import bought
from test_review_money import ask
from test_screens import browser  # noqa: F401 - a fixture
from test_trade import CUST, VEND, day, job, s, sums, total  # noqa: F401 - s is a fixture

from apex import books, db
from apex.practice import lines_of
from tools import package


@pytest.fixture(autouse=True)
def all_on():
    yield
    from core import modules
    modules.set_off(())


def stopped(s, who, *step):
    """The step is saved, and the PC stops before the accounts follow it."""
    after, s.trade.after = s.trade.after, None
    try:
        return s.do(who, *step)
    finally:
        s.trade.after = after


def due(s):
    return total(s, 2301)


# ------------------------------------------------------------------ 1: a cancellation that the accounts missed
def test_1_the_next_start_posts_a_cancellation_that_was_interrupted(s):
    b = s.issue(s.bill("invoice", job(s), {}, day(-3)))
    assert due(s) > 0
    was = s.trade.store().get_doc("invoices", b["id"])
    stopped(s, "owner", "cancel_bill", "invoice", b["id"], "Wrong customer")
    assert due(s) > 0
    assert s.app.config["BRIDGE"].all() == ""
    assert due(s) == 0
    assert s.trade.store().get_doc("invoices", b["id"])["version"] == was["version"]      # a screen that is open can still save
    n = s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    assert s.app.config["BRIDGE"].all() == "" and s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == n
    sums(s)


def test_1_one_that_was_missed_before_the_upgrade_is_posted_too(s):
    """1.1.0 left no mark on the document, and the accounts kept version and time only."""
    b = s.issue(s.bill("invoice", job(s), {}, day(-3)))
    stopped(s, "owner", "cancel_bill", "invoice", b["id"], "Wrong customer")
    store = s.trade.store()
    from core.storage import atomic_write_json
    d = store.get_doc("invoices", b["id"])
    d.pop("touched")
    atomic_write_json(store._safe_path("invoices", b["id"]), d)
    store._changed("invoices")
    with db.tx(s.con):
        s.con.execute("UPDATE mirror SET ver = ? WHERE folder = 'invoices' AND ext = ?", (f"{d['version']}{d['updated_at']}", b["id"]))
    assert s.app.config["BRIDGE"].all() == ""
    assert due(s) == 0
    sums(s)


def test_1_the_check_after_an_upgrade_changes_nothing_that_was_right(s):
    """Also when the month is closed since."""
    o = job(s, dated=-70)
    first, L = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 1}, day(-60))), lines_of(o)[0]["line_id"]
    s.issue(s.bill("invoice", o, {L: 1}, day(-59)))
    s.do("owner", "cancel_bill", "invoice", first["id"], "Wrong rate")
    s.receipt(CUST, 100, day(-58), "R1", o)
    before = [tuple(r) for r in s.con.execute("SELECT * FROM entries ORDER BY id")]
    with db.tx(s.con):
        db.put_quiet(s.con, "books", {"locked_to": day(-50)})
        for r in s.con.execute("SELECT folder, ext FROM mirror").fetchall():
            d = s.trade.store().get_doc(*r) or {}
            s.con.execute("UPDATE mirror SET ver = ? WHERE folder = ? AND ext = ?", (f"{d.get('version')}{d.get('updated_at')}", *r))      # as 1.1.0 wrote it
    assert s.app.config["BRIDGE"].all() == ""
    assert [tuple(r) for r in s.con.execute("SELECT * FROM entries ORDER BY id")] == before
    assert not s.con.execute("SELECT 1 FROM mirror WHERE problem <> ''").fetchone()


def test_1_an_irn_that_was_interrupted_reaches_the_invoice(s):
    b = s.issue(s.bill("invoice", job(s), {}, day(-3)))
    stopped(s, "accounts", "update_irn", "invoice", b["id"], {"irn": "a" * 64, "ack_no": "1", "ack_date": day(-3)})
    assert s.app.config["BRIDGE"].all() == ""
    assert s.con.execute("SELECT irn FROM invoices WHERE ext = ?", (b["id"],)).fetchone()[0] == "a" * 64


# ------------------------------------------------------------------ 2: an RA bill printed again
def printed(s, b):
    r = ask(s, "accounts", "export_bill_pdf", "ra_bill", b["id"], False)
    assert r["ok"], r
    return "\n".join(p.extract_text() for p in pypdf.PdfReader(r["data"]["path"]).pages)


def test_2_an_issued_ra_bill_prints_as_it_was_issued(s):
    o = job(s, mob=1)
    line_id = lines_of(o)[0]["line_id"]
    s.receipt(CUST, 10000, day(-18), "M1", o, advance="mobilisation")
    bills, first = [], []
    for n, (qty, pct) in enumerate(((2, "10"), (3, "100"), (4, "10"))):
        b = s.issue(s.bill("ra_bill", o, {line_id: qty}, day(n - 9), mob_adv_pct=pct, retention_pct="5"))
        bills.append(b)
        first.append(printed(s, b))
    assert [printed(s, b) for b in bills] == first
    s.do("owner", "cancel_bill", "ra_bill", bills[2]["id"], "Wrong quantity")
    assert [printed(s, b) for b in bills[:2]] == first[:2]


# ------------------------------------------------------------------ 3: modules that are off
def test_3_search_and_home_leave_out_a_module_that_is_off(tmp_path):
    from apex.practice import build
    from apex.web import create_app
    build(tmp_path / "p")
    c = create_app(tmp_path / "p").test_client()
    sign_in(c, "owner")
    kinds = lambda: {x["id"].split("/")[1] for w in ("site", "VA", "co") for x in call(c, "search_all", w)["data"] if x["kind"] == "apex"}  # noqa: E731
    home = lambda: call(c, "desk_home", "management")["data"]  # noqa: E731
    assert "projects" in kinds() and home()["jobs"] and home()["live"]
    assert call(c, "set_modules", ["projects", "team"])["ok"]
    assert not kinds() and not home()["jobs"] and not home()["live"]
    assert call(c, "set_modules", ["team"])["ok"]
    assert "projects" in kinds() and home()["jobs"]


# ------------------------------------------------------------------ 4: dates
BAD = ("", "garbage", "2026-13-45", "0001-01-01", "2026-1-5")


@pytest.mark.parametrize("when", [*BAD, "ahead"])
def test_4_money_has_the_date_on_which_it_moved(s, when):
    when, n = day(3) if when == "ahead" else when, lambda: s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    r = {**s.do("accounts", "new_bill", "receipt", "VA"), "customer": dict(CUST), "amount": "100", "ref": "x", "date": when}
    x = ask(s, "accounts", "save_bill", "receipt", r)
    assert not x["ok"] and "date" in x["error"], x
    p = {**s.do("accounts", "new_vendor_payment", VEND["name"]), "amount": "100", "ref": "u", "date": when}
    x = ask(s, "accounts", "save_vendor_payment", p)
    if x["ok"]:                                                   # a payment is prepared for a later day, but it is Paid only on a day that has come
        x = ask(s, "accounts", "set_vpay_status", x["data"]["id"], "Paid", "")
    assert not x["ok"] and "date" in x["error"], x
    assert n() == 0


@pytest.mark.parametrize("when", [*BAD, "ahead"])
def test_4_a_vendor_bill_has_the_date_of_the_vendors_invoice(s, when):
    when = day(40) if when == "ahead" else when
    b = {**s.do("accounts", "new_vendor_bill"), "vendor": dict(VEND), "inv_no": "Z/1", "inv_date": when, "taxable": "100", "gst": "18", "sline": "it", "cost_account": "4001"}
    x = ask(s, "accounts", "save_vendor_bill", b)
    if x["ok"]:
        s.agree("vendor_bill", x["data"])
        x = ask(s, "accounts", "set_vbill_status", x["data"]["id"], "Booked", "")
    assert not x["ok"] and "date" in x["error"], x
    assert not s.con.execute("SELECT 1 FROM vbills").fetchone()


def test_4_today_is_a_date_that_has_come(s):
    r = s.receipt(CUST, 100, day(0), "x")
    assert r["date"] == day(0) and s.con.execute("SELECT dated FROM entries").fetchone()[0] == day(0)
    s.do("accounts", "save_bill", "receipt", {**r, "notes": "Seen"}, r["version"])


def test_4_a_receipt_from_before_with_a_later_date_can_still_get_its_notes(s):
    store, r = s.trade.store(), s.receipt(CUST, 100, day(-1), "x")
    store.save_doc("payments", {**store.get_doc("payments", r["id"]), "date": day(5)}, None, True, "receipt")
    old = store.get_doc("payments", r["id"])
    assert ask(s, "accounts", "save_bill", "receipt", {**old, "notes": "Seen"}, old["version"])["ok"]
    old = store.get_doc("payments", r["id"])
    assert "after today" in ask(s, "accounts", "save_bill", "receipt", {**old, "date": day(6)}, old["version"])["error"]


def test_4_a_debit_note_is_dated_from_the_invoice_to_today(s):
    _, _, b = bought(s)
    for when, said in ((day(3), "after today"), (day(-9), "before the vendor's invoice")):
        d = {**s.do("accounts", "new_debit_note", b["id"]), "reason": "Rate difference", "date": when}
        d["items"][0]["qty"] = "1"
        d = s.do("accounts", "save_debit_note", d)
        assert said in ask(s, "accounts", "issue_debit_note", d["id"])["error"]
    s.do("accounts", "save_debit_note", {**d, "date": day(-8)}, d["version"])
    s.do("accounts", "issue_debit_note", d["id"])


def test_4_material_is_received_and_delivered_on_a_day_that_has_come(s):
    o = job(s)
    d = s.do("sales", "new_dc", o["id"])
    d = s.do("sales", "save_dc", {**d, "date": day(-4)})
    s.do("sales", "set_dc_status", d["id"], "Issued")
    for when, said in (("garbage", "Enter the date"), (day(2), "after today"), (day(-5), "before the date of the challan")):
        assert said in ask(s, "sales", "set_dc_status", d["id"], "Delivered", {"received_by": "Ravi", "received_on": when})["error"]
    assert s.do("sales", "set_dc_status", d["id"], "Delivered", {"received_by": "Ravi", "received_on": day(-4)})["received_on"] == day(-4)


# ------------------------------------------------------------------ 5: the head of a booked vendor bill
def test_5_the_account_head_of_a_booked_bill_stays(s):
    b = s.vendor_bill(None, "B1", day(-3), 1000, 180, vendor=dict(VEND), sline="it", cost_account="4001")
    n = s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    now = s.do("accounts", "get_vendor_bill", b["id"])
    for change in ({"cost_account": "4003"}, {"sline": "re"}):
        assert "account head" in ask(s, "accounts", "save_vendor_bill", {**now, **change})["error"]
    saved = s.do("accounts", "save_vendor_bill", {**now, "notes": "Checked"}, now["version"])
    assert (saved["notes"], saved["cost_account"], saved["sline"], saved["status"]) == ("Checked", "4001", "it", "Booked")
    assert s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == n


# ------------------------------------------------------------------ 6: the details of another customer or vendor
AWAY = {"name": "Trial Foods", "state_code": "29", "contact": "Plant manager", "address": "Plot 4, Bengaluru 560001"}
ADVANCE = {"type": "advance", "service_pct": "100"}


def paid(s, name, **more):
    r = s.do("accounts", "new_bill", "receipt", "VA")
    return {**r, "customer": {"name": name}, "amount": "1180", "date": day(0), "ref": "x", "advance": ADVANCE, **more}


def test_6_an_advance_follows_the_state_of_the_customer_in_the_list(s):
    s.do("sales", "save_master", "customer", AWAY)
    r = s.do("accounts", "save_bill", "receipt", paid(s, "trial foods"))
    assert (r["tax_mode"], r["customer"]["state_code"], r["customer"]["address"]) == ("INTER", "29", AWAY["address"]) and r["rv_no"]


def test_6_a_receipt_is_not_put_on_the_order_of_another_customer(s):
    o = job(s)
    assert "not one of this customer's" in ask(s, "accounts", "save_bill", "receipt", paid(s, "Trial Foods", so_id=o["id"]))["error"]
    assert s.do("accounts", "save_bill", "receipt", paid(s, CUST["name"].upper(), so_id=o["id"]))["so_no"] == o["doc_no"]
    store, old = s.trade.store(), s.do("accounts", "save_bill", "receipt", paid(s, "Trial Foods", ref="y"))
    store.save_doc("payments", {**store.get_doc("payments", old["id"]), "so_id": o["id"]}, None, True, "receipt")                      # as 1.1.0 allowed
    old = store.get_doc("payments", old["id"])
    s.do("accounts", "save_bill", "receipt", {**old, "notes": "Seen"}, old["version"])


def test_6_a_quotation_from_a_lead_or_tender_has_the_state_of_the_customer(s):
    s.do("sales", "save_master", "customer", AWAY)
    d = s.do("sales", "save_lead", {"company": "Trial Foods", "requirement": "Racks", "stage": "New", "source": "Referral", "contact": "A Buyer"})
    t = s.do("sales", "save_tender", {"title": "T", "nit_no": "N", "organisation": "Trial Foods"})
    for step, did, contact in (("lead_to_quote", d["id"], "A Buyer"), ("tender_to_quote", t["id"], "Plant manager")):
        q = s.do("sales", "get_quote", s.do("sales", step, did, "")["quote_id"])
        assert (q["customer"]["state_code"], q["customer"]["contact"], q["tax_mode"]) == ("29", contact, "INTER"), step


def test_6_another_name_on_the_page_brings_its_own_details(browser, base):  # noqa: F811
    g = desk(browser, base, "owner")

    def name(box, n):
        g.fill(box, n)
        g.press(box, "Tab")
        g.wait_for_timeout(500)
    for start in ("newQuote()", "newBillDoc('inv')", "newBillDoc('pi')"):
        g.evaluate(start)
        g.wait_for_timeout(900)
        for n, state, tax, town in (("Trial Foods", "29", "INTER", "Bengaluru"), ("Example Hospitals", "36", "INTRA", "Hyderabad")):
            name("#c_name", n)
            c = g.evaluate("S.q.customer")
            assert (c["state_code"], g.evaluate("S.calc.tax_mode")) == (state, tax) and town in c["address"], (start, n, c)
        g.evaluate("S.q.customer.master_id = 'the one before'")
        name("#c_name", "A New Customer")
        assert not g.evaluate("S.q.customer.master_id"), start
        g.evaluate("S.dirty = false")
    g.evaluate("newRc({})")
    g.wait_for_timeout(600)
    for n, state, town in (("Trial Foods", "29", "Bengaluru"), ("Example Hospitals", "36", "Hyderabad")):
        name('[data-rc="customer.name"]', n)
        c = g.evaluate("BL.rc.customer")
        assert c["state_code"] == state and town in c["address"], (n, c)
    g.evaluate("setRcDirty(false)")
    g.evaluate("newVB(null)")
    g.wait_for_timeout(700)
    g.evaluate("AP.vendors.find(v => v.name === 'Example Solar Traders').gstin = '36AAAAA0000A1Z5'")
    for n, gstin in (("Example Solar Traders", "36AAAAA0000A1Z5"), ("Sample Security Systems", "")):
        name('[data-vb="vendor.name"]', n)
        assert g.evaluate("AP.vb.vendor") == {"name": n, "gstin": gstin}
    assert not g.faults
    g.context.close()


# ------------------------------------------------------------------ 7: totals of a calculation that was overtaken
def test_7_a_late_answer_does_not_replace_the_totals(browser, base):  # noqa: F811
    g = desk(browser, base, "owner")
    g.evaluate("newQuote()")
    g.wait_for_timeout(900)
    got = g.evaluate("""async () => {
      const real = call; let n = 0;
      call = async (f, ...a) => { if (f !== 'compute') return real(f, ...a); const mine = ++n, r = await real(f, ...a); if (mine === 1) await new Promise(ok => setTimeout(ok, 900)); return { ...r, mine }; };
      const slow = recalc(); await recalc(); await slow; const last = S.calc.mine;
      n = 0; const old = recalc(); S.q = clone(S.q); await old; call = real;                     // saved while it was calculated
      return [last, S.calc.mine]; }""")
    assert got == [2, 2]
    g.evaluate("S.dirty = false")
    assert not g.faults
    g.context.close()


# ------------------------------------------------------------------ 8: long lists in Accounts
def test_8_the_bank_page_offers_every_entry_and_says_what_is_left_out(s):
    none = {"project_id": None, "party_kind": "", "party_id": None, "doc_kind": "", "doc_id": None}
    with db.tx(s.con):
        for i in range(1, 321):
            books.post(s.con, s.who("accounts"), "journal", None, day(0) if i == 320 else day(-1), "Moved", [{**none, "account": a, "amount": n * i, "line": "hq"} for a, n in ((2402, 100), (2401, -100))])
        s.con.executemany("INSERT INTO bank_lines (account, day, text, ref, amount, same) VALUES (2402, ?, ?, '', ?, 1)", [(day(-1), f"Line {i}", 32000 if i == 1 else 7) for i in range(1, 212)])
    c = s.app.test_client()
    sign_in(c, "accounts")
    page = c.get("/accounts/bank?account=2402").text
    number = s.con.execute("SELECT e.number FROM entries e JOIN entry_lines l ON l.entry_id = e.id WHERE l.account = 2402 AND l.amount = 32000").fetchone()[0]
    assert f"Match {number}<" in page
    assert "The first 200 of 211 are shown" in page and "The first 300 of 320 are shown" in page
    assert "Line 200<" in page and "Line 201<" not in page


def test_8_the_excel_of_a_long_ledger_says_that_it_is_not_all(s, monkeypatch):
    s.receipt(CUST, 100, day(0), "x")
    full = books.ledger
    monkeypatch.setattr(books, "ledger", lambda *a, **k: (0, full(*a, **k)[1][:1] * 5000))
    c = s.app.test_client()
    sign_in(c, "accounts")
    ws = openpyxl.load_workbook(io.BytesIO(c.get("/accounts/ledger/2402?as=xlsx").data)).active
    assert any("first 5,000 lines" in str(ws.cell(i, 1).value) for i in range(1, 5))


# ------------------------------------------------------------------ 9: the tools of the maker, and an upgrade on a full disk
def test_9_the_zip_of_the_source_can_be_built_from(tmp_path, monkeypatch):
    package.main(tmp_path / "out")
    with zipfile.ZipFile(next((tmp_path / "out").iterdir())) as z:
        names = {n.split("/", 1)[1] for n in z.namelist()}
        assert set(package.TOP) <= names and {"app/apex_window.py", "app/apex/db.py"} <= names
        assert not [n for n in names if re.search(r"__pycache__|_cache/|^app/(pack|dist)/", n)]
        bat = z.read(next(n for n in z.namelist() if n.endswith("/BUILD.bat")))
        assert bat.count(b"\n") == bat.count(b"\r\n") > 50
    monkeypatch.setattr(package, "PACK", tmp_path)
    with pytest.raises(SystemExit, match=r"BUILD\.bat"):
        package.main(tmp_path / "none")
    assert not (tmp_path / "none").exists()


def test_9_an_upgrade_that_the_database_undid_gives_its_own_reason(tmp_path):
    broken = "ROLLBACK;\nSELECT x FROM the_real_reason;\n"              # SQLite rolls back by itself when the disk is full
    with pytest.raises(sqlite3.OperationalError, match="the_real_reason"):
        db.upgrade(tmp_path / "x.db", migrations={**db.MIGRATIONS, db.SCHEMA_VERSION + 1: broken})


def test_9_every_earlier_layout_becomes_the_layout_of_today(tmp_path):
    def layout(p):
        with sqlite3.connect(p) as c:
            assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and not c.execute("PRAGMA foreign_key_check").fetchall()
            names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
            return {n: [r[1:] for r in c.execute(f"PRAGMA table_info({n})")] for n in names}, c.execute("SELECT * FROM accounts ORDER BY code").fetchall()
    db.upgrade(tmp_path / "new.db")
    for n in range(1, db.SCHEMA_VERSION):
        db.upgrade(tmp_path / f"{n}.db", migrations={k: v for k, v in db.MIGRATIONS.items() if k <= n})
        assert db.upgrade(tmp_path / f"{n}.db") == db.SCHEMA_VERSION
        assert layout(tmp_path / f"{n}.db") == layout(tmp_path / "new.db"), n
