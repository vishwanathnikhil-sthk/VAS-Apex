# ruff: noqa: F811 - s is a fixture of test_trade.py
"""The follow-up review of 1.0.5. Each test names the point it is for."""
import re
import sqlite3
import threading
import time

import pytest
from conftest import ROOT, ahead
from test_books import item, project, section, vendor  # noqa: F401
from test_review_103_money import bought, debit, taxed, two_b, vend, w  # noqa: F401 - w is a fixture
from test_review_money import ask
from test_trade import CUST, VEND, call, day, job, s, sign_in, sums, total  # noqa: F401 - s is a fixture

from apex import books, bridge, db, link, tax
from apex.practice import line


def gst(s):
    return [total(s, a) for a in (2511, 2512, 2514)]


def again(s):
    """Every document is looked at once more, as after an update."""
    s.con.execute("UPDATE mirror SET ver = ''")
    s.con.commit()
    s.app.config["BRIDGE"].all()
    assert not bridge.waiting(s.con)


# ------------------------------------------------------------------ R1 and R5: ITC and a debit note
def test_r1_itc_is_reversed_once_however_often_the_note_is_posted_again(s):
    _, _, b = bought(s)
    p = s.pay(VEND, b, 59000, day(-6), "V1")
    d = debit(s, b)
    two_b(s, b)
    assert gst(s) == [405000, 405000, 0]
    s.do("owner", "set_vpay_status", p["id"], "Cancelled", "Returned by the bank")      # the note was an advance and now comes off the bill, so it is posted again
    assert s.con.execute("SELECT COUNT(*) FROM entries WHERE kind = 'vcredit' AND reverses IS NULL").fetchone()[0] == 2, "it was posted again"
    assert gst(s) == [405000, 405000, 0]
    for _ in range(3):
        again(s)
        assert gst(s) == [405000, 405000, 0]
    sums(s)
    r = ask(s, "owner", "cancel_debit_note", d["id"], "Found it")
    assert not r["ok"] and "ITC was availed after" in r["error"], "R5: still so after it was posted again"


def test_r1_a_note_after_the_itc_takes_its_share_back_and_can_be_cancelled(s):
    _, _, b = bought(s)
    p = s.pay(VEND, b, 59000, day(-6), "V1")
    two_b(s, b)
    d = debit(s, b)
    assert gst(s) == [405000, 405000, 0]
    s.do("owner", "set_vpay_status", p["id"], "Cancelled", "Returned by the bank")
    again(s)
    assert gst(s) == [405000, 405000, 0]
    s.do("owner", "cancel_debit_note", d["id"], "Found it")
    assert gst(s) == [450000, 450000, 0]
    sums(s)


def test_r1_the_update_marks_old_notes_and_corrects_what_was_reversed_twice(s):
    _, _, b = bought(s)
    p = s.pay(VEND, b, 59000, day(-6), "V1")
    debit(s, b)
    two_b(s, b)
    s.do("owner", "set_vpay_status", p["id"], "Cancelled", "Returned by the bank")
    con = s.con
    con.execute("UPDATE vcredits SET before_2b = 0")                                    # as 1.0.5 left it: the note is taken for a later one
    con.commit()
    again(s)
    assert gst(s) == [360000, 360000, 90000], "this is the fault"
    from apex.schema_v9 import V9
    con.executescript(V9[V9.index("UPDATE vcredits"):])
    assert con.execute("SELECT before_2b FROM vcredits").fetchone()[0] == 1
    s.app.config["BRIDGE"].all()
    assert gst(s) == [405000, 405000, 0]
    sums(s)


# ------------------------------------------------------------------ R2
def test_r2_every_filter_of_a_list_finds_what_it_names(w):
    from works import works
    pid, _ = project(w, [section(), item(qty="40", rate="900")])
    works(w, pid)
    c = w.client("owner")
    n = w.con.execute("SELECT COUNT(*) FROM invoices v WHERE status = 'Issued' AND (SELECT SUM(amount) FROM entry_lines WHERE doc_kind = 'invoice' AND doc_id = v.id AND account = 2301) > 0").fetchone()[0]
    rows = lambda t: len(re.findall(r'href="/invoices/\d+"', t))  # noqa: E731
    assert n and rows(c.get("/invoices").text) == n == rows(c.get("/invoices?status=Outstanding").text)
    for page in ("invoices", "vendor-bills", "orders", "quotes", "payments", "receipts", "enquiries"):      # a chip that no query knows gives nothing: every chip is in the code that answers it
        t = c.get(f"/{page}?status=All").text
        whole = len(re.findall(r'<tr class="[^"]*go', t))
        chips = {x.replace("+", " ").replace("%20", " ") for x in re.findall(r'href="\?status=([^"&]+)', t)}
        assert chips, page
        src = "".join((ROOT / "apex" / f).read_text(encoding="utf-8") for f in ("pages_money.py", "pages_work.py", "web.py", "sales.py"))
        kinds = {r[0] for tab in ("invoices", "vbills", "pos", "quotes", "moneys", "enquiries") for r in w.con.execute(f"SELECT DISTINCT status FROM {tab}")}  # noqa: S608
        for x in chips - {"All"}:
            assert x in kinds or src.count(f"'{x}'") + src.count(f'"{x}"') >= 2, (page, x)
        assert whole >= 0


# ------------------------------------------------------------------ R3
def test_r3_who_may_only_look_gets_the_file(s, monkeypatch):
    import os
    q = s.do("sales", "save_quote", {**s.do("sales", "new_quote", "VA"), "customer": dict(CUST), "sline": "it", "items": [line("cam", 1)], "date": day(-1)}, None, False)
    c = s.app.test_client()
    sign_in(c, "accounts")
    real = os.path.relpath
    monkeypatch.setattr(os.path, "relpath", lambda p, *a: (_ for _ in ()).throw(ValueError("path is on mount 'C:'")) if "preview" in str(p) else real(p, *a))      # as on Windows, from one drive to another
    r = call(c, "open_pdf", q["id"])
    assert r["ok"], r
    got = c.get(r["files"][0]["url"])
    assert got.status_code == 200 and got.data[:5] == b"%PDF-"
    assert not s.trade.store().get_quote(q["id"]).get("pdf"), "looking changes nothing"


# ------------------------------------------------------------------ R4
def test_r4_a_bill_is_not_cancelled_while_a_debit_note_goes_out(s, monkeypatch):
    from core import storage
    held, real = [], storage.SharedStore.lock
    monkeypatch.setattr(storage.SharedStore, "lock", lambda self, name, timeout=20: held.append(name) or real(self, name, timeout))
    for step in ("issue_debit_note", "cancel_debit_note"):
        held.clear()
        ask(s, "owner", step, "ab" * 16)
        assert [x for x in held if x in ("payables", "issue")] == ["payables", "issue"], step
    monkeypatch.undo()
    for n in range(4):
        _, _, b = bought(s, f"TC/{n}")
        d = s.do("accounts", "new_debit_note", b["id"])
        d["items"][0]["qty"], d["reason"], d["date"] = "1", "Rate difference", day(-3)
        d = s.do("accounts", "save_debit_note", d)
        gate, out, who = threading.Barrier(2), {}, dict(s.who("owner"))

        def go(k, name, *a, gate=gate, out=out, who=who):
            gate.wait()
            out[k] = s.app.config["TRADE"].call(k, who, "PC", name, list(a))
        ts = [threading.Thread(target=go, args=("a", "issue_debit_note", d["id"])), threading.Thread(target=go, args=("b", "set_vbill_status", b["id"], "Cancelled", "Wrong one"))]
        [t.start() for t in ts], [t.join() for t in ts]
        assert [r["ok"] for r in out.values()].count(True) == 1, out
        st = s.trade.store()
        assert not (st.get_doc("vendor_bills", b["id"])["status"] == "Cancelled" and st.get_doc("vendor_debit_notes", d["id"])["status"] == "Issued")


# ------------------------------------------------------------------ R6
def test_r6_a_cancelled_advance_does_not_use_up_an_older_one(w):
    con = w.con
    vid = vendor(w)

    def advance(dated, rupees):
        with db.tx(con):
            return books.post(con, w.u("owner"), "journal", None, dated, "Advance", [books.ln(books.VEND_ADVANCE, "hq", rupees * 100, None, ("vendor", vid)), books.ln(2402, "hq", -rupees * 100)])
    left = lambda upto="2026-06-30": tax._open_advances(con, vid, "2026-04-01", upto)  # noqa: E731
    advance("2025-12-01", 1000)
    e = advance("2026-05-01", 5000)
    e = e if isinstance(e, int) else con.execute("SELECT MAX(id) FROM entries").fetchone()[0]
    assert left() == [("2026-05-01", 500000)]
    with db.tx(con):
        books._undo(con, w.u("owner"), e, "2026-05-20", "Cancelled")
    assert left() == []
    assert left("2026-05-10") == [("2026-05-01", 500000)], "on that day it still stood"
    advance("2026-06-01", 3000)
    advance("2026-06-10", -1500)                                                 # a bill takes 1,500: the older 1,000 first
    assert left() == [("2026-06-01", 250000)]


# ------------------------------------------------------------------ R7 and R8: reports as on a day
def test_r7_payables_on_a_past_day_leave_out_later_debit_notes(s):
    _, _, b = bought(s)
    debit(s, b, dated=-3)
    row = lambda d: next(r for r in s.do("accounts", "run_report", "payables", {"as_on": d})["rows"] if r["id"] == b["id"])  # noqa: E731
    assert float(row(day(-5))["balance"]) == 59000 and float(row(day(-5))["debited"]) == 0
    assert float(row(day(0))["balance"]) == 53100


def test_r8_a_draft_bill_adjusts_no_advance(s):
    from core import billing, reports
    o = job(s)
    r = s.receipt(CUST, 11800, day(-18), "A1", o)
    doc = {**s.trade.store().get_doc("payments", r["id"]), "rv_no": "RV/1", "advance": {"type": "advance", "service_pct": "100", "gst_pct": "18"}, "tax_mode": "INTRA"}
    b = {"id": "b", "kind": "invoice", "date": day(-5), "customer": CUST, "totals": {"grand_total": "5900"}, "advance_adjustments": [{"receipt_id": r["id"], "amount": "5900"}], "items": []}
    taxed_ = lambda st: next(x for x in reports.sales_register({"bills": [{**b, "status": st}], "receipts": [doc]}, {"from": day(-30), "to": day(0)})["rows"] if x["type"] == "Receipt voucher")["taxable"]  # noqa: E731
    assert (taxed_("Draft"), taxed_("Cancelled"), taxed_("Issued")) == ("10000.00", "10000.00", "5000.00")
    assert str(billing.receipt_balance(doc, [{**b, "status": "Draft"}])) == "5900.00", "a draft still holds its advance, so it is not used on two bills"


def test_r8_a_refund_counts_from_its_day(s):
    from core import billing

    from apex import bill
    o = job(s)
    r = s.receipt(CUST, 11800, day(-18), "A1", o)
    pid = s.con.execute("SELECT project_id FROM moneys WHERE ext = ?", (r["id"],)).fetchone()[0]
    bill.refund(s.con, s.who("owner"), pid, {"amount": "1800", "dated": day(-4), "account": "2402", "mode": "Bank transfer", "ref": "B1", "reason": "Order reduced"})
    doc = s.trade.store().get_doc("payments", r["id"])
    assert str(billing.receipt_balance(doc, (), day(-10))) == "11800.00" and str(billing.receipt_balance(doc, (), day(0))) == "10000.00" and str(billing.receipt_balance(doc)) == "10000.00"


# ------------------------------------------------------------------ R9 to R15
@pytest.mark.parametrize("step", ["decide", "cancel", "move"])
def test_r9_a_vendor_has_no_such_step(w, step):
    v = vendor(w)
    w.app.config["OLD_WAYS"] = False
    r = w.post(w.client("owner"), f"/vendors/{v}/{step}", {"to": "Cancelled"})
    assert r.status_code < 500 and "Records created before Apex 0.4" in r.text


def test_r11_the_delay_is_named_and_notes_together_stay_within_the_bill(s):
    assert 'text(f.get("held"), "Details of delay"' in (ROOT / "apex" / "plan.py").read_text(encoding="utf-8")
    ui = (ROOT / "trade" / "ui" / "v44.js").read_text(encoding="utf-8")
    assert "receivable ₹" not in ui and "payable ₹ ${money(b.balance)}" in ui
    _, _, b = bought(s)
    d = debit(s, b, qty="6")
    e = debit(s, b, qty="4")
    assert not bridge.waiting(s.con)
    st = s.trade.store()
    n = st.get_doc("vendor_debit_notes", e["id"])                                       # one more than the bill has, as an older copy or a repair may leave it
    n.update(taxable="25000.00", gst="4500.00", total="29500.00")
    st.save_doc("vendor_debit_notes", n, None, True)
    s.app.config["BRIDGE"].all()
    assert "other notes on this bill" in str([tuple(x) for x in bridge.waiting(s.con)]) and d["status"] == "Issued"


def test_r12_a_tender_from_before_1_0_5_keeps_its_emd(s):
    from core import v44
    t = {"title": "Block A", "organisation": "PWD", "emd_amount": "10000", "emd_mode": "Online", "status": "Preparing", "emd_status": "To pay"}
    assert ("warn", "EMD payable") in v44.tender_flags(t) and v44.clean_tender(t)["emd_status"] == "Payable"
    d = s.do("sales", "save_tender", {**t, "emd_status": "Payable"})
    st = s.trade.store()
    st.save_doc("tenders", {**st.get_doc("tenders", d["id"]), "emd_status": "To pay"}, None, True)
    row = next(x for x in s.do("sales", "list_tenders")["rows"] if x["id"] == d["id"])
    assert row["emd_status"] == "Payable" and s.do("sales", "get_tender", d["id"])["emd_status"] == "Payable"


HEAD = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"


def test_r13_the_end_of_an_answer_is_its_last_chunk():
    body = b"5\r\nab0\r\n\r\n" + b"7\r\n0\r\n\r\nxy\r\n"                                  # the bytes of an end, inside the answer
    for cut in range(len(HEAD), len(HEAD + body) + 1):
        a = link._Answer()
        a.take((HEAD + body)[:cut])
        assert not a.whole(), cut
    whole = HEAD + body + b"0\r\n\r\n"
    for n in (1, 2, 3, 7, 1000):                                                         # however the network cuts it up
        a = link._Answer()
        for i in range(0, len(whole), n):
            assert not a.whole()
            a.take(whole[i:i + n])
        assert a.whole()
    a = link._Answer()
    a.take(HEAD + b"0\r\nX-Sum: 1\r\n")
    assert not a.whole()
    a.take(b"\r\n")
    assert a.whole()
    a = link._Answer()
    a.take(b"HTTP/1.1 200 OK\r\nContent-Length: 3\r\n\r\nab")
    assert not a.whole()
    a.take(b"c")
    assert a.whole()


def test_r13_the_earliest_end_counts(monkeypatch):
    for order in ((0, 5), (5, 0)):
        c = link._Cut()
        for g in order:
            c.now(g)
        assert c.at <= time.monotonic()
        c.close()
    monkeypatch.setattr(link.time, "monotonic", lambda: 0.0)                             # a clock that starts at nothing
    c = link._Cut()
    c.now(0)
    c.now(5)
    assert c.at == 0.0
    c.close()


def test_r10_r14_r15_small_ones(s):
    gate = (ROOT / "apex" / "static" / "gate.js").read_text(encoding="utf-8")
    assert "location.origin" in gate and 'removeItem("apex-intro")' in gate
    assert "${vzEsc(opt.foot)}" in (ROOT / "trade" / "ui" / "vz.js").read_text(encoding="utf-8")
    assert "signatories for <i>letters</i>" in (ROOT / "trade" / "ui" / "app.js").read_text(encoding="utf-8")
    assert s.do("accounts", "open_bills", " . ") == {"bills": [], "orders": [], "proformas": []}, "no name is nobody's name"


def test_the_layout_step_runs_on_records_with_no_notes():
    c = sqlite3.connect(":memory:")
    for n in db.MIGRATIONS:
        c.executescript(db.MIGRATIONS[n])
    assert "before_2b" in [r[1] for r in c.execute("PRAGMA table_info(vcredits)")] and ahead(0)
