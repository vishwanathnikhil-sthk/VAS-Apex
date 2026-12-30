# ruff: noqa: F811 - s, w, browser and base are fixtures
"""The points of the outside review of 1.4.3 (docs/REVIEW-1.4.3.md), other than those about records in OneDrive, which are in test_shared.py."""
import base64
import re
import subprocess
import sys
import types
from decimal import Decimal

import pytest
from conftest import ROOT, ahead
from test_audit_109 import rent
from test_expense import put
from test_map import base, desk  # noqa: F401 - base is a fixture
from test_print_129 import challan
from test_review_103_money import bought, debit
from test_review_money import ask
from test_screens import browser  # noqa: F401 - a fixture
from test_trade import CUST, VEND, day, job, lines_of, s, sign_in, sums, total  # noqa: F401 - s is a fixture

from apex import advance, db, work
from apex.db import Problem

from core import approvals  # noqa: E402, I001 - trade/ is on the path once apex is imported


def later(no):
    """The number that comes after this one."""
    head, n = re.fullmatch(r"(.*?)(\d+)", no).groups()
    return f"{head}{int(n) + 1:0{len(n)}d}"


def shut(s, to):
    """The books are closed up to this day."""
    with db.tx(s.con):
        db.put_setting(s.con, s.who("owner"), "books", {"locked_to": to})


# ------------------------------------------------------------------ High
def test_f01_a_document_is_opened_and_changed_only_as_the_kind_it_is(s):
    o = job(s)
    q = {lines_of(o)[0]["line_id"]: 2}
    draft, ra = s.bill("invoice", o, q, day(-3)), s.issue(s.bill("ra_bill", o, q, day(-3)))
    note = s.do("accounts", "new_bill", "credit_note", "VA")
    note.update(customer=dict(CUST), date=day(-2), reason=note.get("reason") or "Rate difference", items=[{**lines_of(o)[1], "qty": "1"}])
    note = s.do("accounts", "save_bill", "credit_note", note)
    was = {x["id"]: s.trade.store().get_doc("invoices", x["id"]) for x in (draft, ra, note)}
    for d, wrong in ((draft, "ra_bill"), (draft, "credit_note"), (ra, "invoice"), (note, "invoice"), (note, "ra_bill")):
        for step in (("get_bill",), ("issue_bill", {"date": d["date"]}), ("update_irn", {"irn": "a" * 64, "ack_no": "1", "ack_date": day(-1)}), ("delete_bill",), ("export_bill_pdf", False)):
            r = ask(s, "accounts", step[0], wrong, d["id"], *step[1:])
            assert not r["ok"] and r["error"] == "That is another kind of document. Nothing was changed.", (step[0], wrong, r)
    assert {k: s.trade.store().get_doc("invoices", k) for k in was} == was
    assert s.do("accounts", "get_bill", "invoice", draft["id"])["id"] == draft["id"]
    s.do("accounts", "delete_bill", "invoice", draft["id"])


def test_f02_whether_tds_on_goods_applies_is_a_setting_of_the_company(w):
    acc, owner = w.client("acc"), w.client("owner")
    see = lambda: db.get_setting(w.con, "tax").get("goods_tds")  # noqa: E731
    was = see()
    assert w.post(acc, "/accounts/vendors", {"goods_form": "1", "goods_tds": "1"}).status_code == 403 and see() == was
    page = acc.get("/accounts/vendors").text
    assert 'name="goods_form"' not in page and "TDS on purchase of goods does not apply" in page
    assert 'name="goods_form"' in owner.get("/accounts/vendors").text
    assert w.post(owner, "/accounts/vendors", {"goods_form": "1", "goods_tds": "1"}).status_code == 302 and see()
    assert "TDS on purchase of goods applies" in acc.get("/accounts/vendors").text


# ------------------------------------------------------------------ Medium
def test_f06_a_site_engineer_comments_only_on_their_own_expense(s):
    job(s)
    other, own = put(s, bill_no="1"), put(s, "site", bill_no="2")
    c = s.app.test_client()
    sign_in(c, "site")
    csrf = re.search(r'name="csrf" value="([^"]+)"', c.get("/help").text)[1]
    say = lambda c, rid: c.post(f"/comments/expense/{rid}", data={"csrf": csrf, "text": "Please check"})  # noqa: E731
    assert say(c, other).status_code == 404 and not s.con.execute("SELECT 1 FROM notes").fetchone()
    assert say(c, own).status_code == 302 and s.con.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 1


def test_f07_a_bill_cancelled_in_a_later_period_lowers_what_is_adjusted(s):
    """Only a receipt is an advance received (11A). An adjustment that is taken back is less of 11B, also when that is below zero."""
    o = job(s)
    r = rent(s, 118000, order=o, dated=-40)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 10}, day(-30), advance_adjustments=[{"receipt_id": r["id"], "receipt_no": r["doc_no"], "amount": "59000"}]))
    s.do("owner", "cancel_bill", "invoice", b["id"], "Wrong rate")
    first, last = advance.of_period(s.con, day(-60), day(-1)), advance.of_period(s.con, day(0), day(0))
    assert first == ([10000000, 900000, 900000, 0], [5000000, 450000, 450000, 0])
    assert last == ([0] * 4, [-5000000, -450000, -450000, 0]), "nothing was received today"
    whole = advance.of_period(s.con, day(-60), day(0))
    assert whole[0] == [10000000, 900000, 900000, 0] and whole[1] == [0] * 4
    c = s.app.test_client()
    sign_in(c, "accounts")
    page = c.get(f"/accounts/gst?from={day(0)}&to={day(0)}")
    assert page.status_code == 200 and "Less: advances adjusted or refunded" in page.text
    sums(s)


def test_f08_a_closed_month_uses_no_number(s):
    o, po, b = bought(s)
    p = s.pay(VEND, b, 1000, day(-3), "U1")
    c = challan(s, o, -3)
    shut(s, day(-5))
    nb = s.do("accounts", "new_vendor_bill", po["id"])
    nb.update(inv_no="LATE", inv_date=day(-8), date=day(-8), taxable="10", gst="1.80")
    np_ = s.do("accounts", "new_vendor_payment", VEND["name"], None)
    np_.update(amount="10", mode="Cash", ref="U2", allocations=[], date=day(-8))
    nc = {**s.do("sales", "new_dc", o["id"]), "date": day(-8)}
    for who, step, d in (("accounts", "save_vendor_bill", nb), ("accounts", "save_vendor_payment", np_), ("sales", "save_dc", nc)):
        for _ in range(3):
            assert "books are closed" in ask(s, who, step, d)["error"], step
    nb.update(inv_date=day(-1), date=day(-1))
    assert s.do("accounts", "save_vendor_bill", nb)["doc_no"] == later(b["doc_no"])
    assert s.do("accounts", "save_vendor_payment", {**np_, "date": day(-1)})["doc_no"] == later(p["doc_no"])
    assert s.do("sales", "save_dc", {**nc, "date": day(-1)})["doc_no"] == later(c["doc_no"])


def test_f08_a_debit_note_in_a_closed_month_uses_no_number(s):
    _, _, b = bought(s)
    first = debit(s, b, "1", -3)
    n = s.do("accounts", "new_debit_note", b["id"])
    n["items"][0]["qty"], n["reason"], n["date"] = "1", "Rate difference", day(-3)
    n = s.do("accounts", "save_debit_note", n)
    shut(s, day(-2))
    for _ in range(3):
        assert "books are closed" in ask(s, "accounts", "issue_debit_note", n["id"])["error"]
    shut(s, day(-5))
    assert s.do("accounts", "issue_debit_note", n["id"])["doc_no"] == later(first["doc_no"])


def test_f09_the_ring_of_deliveries_shows_what_was_delivered(s):
    """Not a fault: the value delivered and the share of it are kept apart."""
    o = job(s)
    challan(s, o)
    ring = next(x for x in s.do("owner", "desk_home")["rings"] if x["label"] == "Open orders delivered")
    done, of = ring["sub"].split(" of ")
    assert ring["value"] == "100%" and done == of and done.startswith("₹") and done != "₹0", ring


def test_f10_a_paid_payment_keeps_its_notes_open_when_the_bill_is_disputed(s):
    _, _, b = bought(s)
    p = s.pay(VEND, b, 20000, day(-3), "U1")
    q = s.do("accounts", "new_vendor_payment", VEND["name"], b["id"])
    q.update(amount="1000", date=day(-2), mode="Cash", ref="", allocations=[{"bill_id": b["id"], "amount": "1000", "tds": "0"}])
    q = s.do("accounts", "save_vendor_payment", q)
    s.do("accounts", "set_vbill_status", b["id"], "Disputed", "Rate difference")
    d = s.trade.store().get_doc("vendor_payments", p["id"])
    got = s.do("accounts", "save_vendor_payment", {**d, "notes": "Paid before the dispute", "ref": "U1-A", "amount": "5", "allocations": []}, d["version"])
    assert (got["notes"], got["ref"], got["amount"], got["allocations"], got["status"]) == ("Paid before the dispute", "U1-A", d["amount"], d["allocations"], "Paid")
    assert "disputed" in ask(s, "accounts", "set_vpay_status", q["id"], "Paid", "")["error"], "a disputed bill is still not paid"
    sums(s)


def test_f12_a_dialog_leaves_no_listener_behind(browser, base):
    g = desk(browser, base, "manager")
    n = g.evaluate("""async () => {
      const box = $('#dlgBody'), add = box.addEventListener.bind(box), off = box.removeEventListener.bind(box); let n = 0;
      box.addEventListener = (k, f) => { if (k === 'change') n++; add(k, f); }; box.removeEventListener = (k, f) => { if (k === 'change') n--; off(k, f); };
      const was = window.call, d = { min_margin: 10, lines: 0, cols: [], rows: [] };
      call = async (name, ...a) => name === 'compare_vendor_quotes' ? d : was(name, ...a);
      const seen = [];
      for (let i = 0; i < 3; i++) { const p = compareVqs(['x']); await new Promise(r => setTimeout(r, 50)); seen.push(n); $('#dlgFoot button').click(); await p; seen.push(n); }
      call = was; return seen; }""")
    assert n == [1, 0] * 3 and not g.faults
    g.context.close()


def test_f13_what_follows_a_preview_waits_for_it(browser, base):
    g = desk(browser, base, "accounts")
    got = g.evaluate("""async () => { const seen = []; _previewDoc = async () => { await new Promise(r => setTimeout(r, 50)); seen.push('painted'); return 7; };
      onHook('previewdoc:after', () => seen.push('after')); try { seen.push(await previewDoc('x')); } catch (e) { seen.push(String(e)); } return seen; }""")
    assert got == ["painted", "after", 7]
    g.context.close()


def test_f25_a_table_that_is_being_painted_stops_nothing(browser, base):
    g = desk(browser, base, "manager")
    assert g.evaluate("() => { $('#grLines').innerHTML = ''; measureRows({ status: 'Recorded', items: [{ desc: 'x' }, { desc: 'y' }] }); return 1; }") == 1
    g.context.close()


@pytest.mark.parametrize(("file", "raw"), [
    ("v214.js", "${x.kind}|${x.id}"), ("apex.js", "/projects/${j.id}"), ("app.js", '<option value="${f}">'), ("billing.js", '<option value="${f}">'), ("docs.js", '<option value="${f}">'),
    ("v215.js", '<option value="${f}">'), ("v43.js", 'data-hgo="${go}"'), ("v43.js", 'data-x43chip="${go}'), ("v52.js", "src=\"${LT.imgs[id] || ''}\"")])
def test_f05_f14_f26_nothing_goes_into_a_page_as_it_is(file, raw):
    assert raw not in (ROOT / "trade" / "ui" / file).read_text(encoding="utf-8")


def test_f05_a_kind_with_a_quotation_mark_stays_in_its_place(browser, base):
    g = desk(browser, base, "owner")
    out = g.evaluate("""() => { const x = { kind: 'order', id: 'a"><i id="broken"></i>', doc_no: 'N', party: 'P', sub: 'S', value: 1, days: 1 };
      P2P.data = { stages: [{ key: 'z', label: 'Z', items: [x], n: 1, count: 1, value: 1 }] }; P2P.stage = 'z'; try { paintP2P(); } catch (e) { return String(e); }
      return [!!document.querySelector('#broken'), (document.querySelector('[data-p2open]') || { dataset: {} }).dataset.p2open]; }""")
    assert out == [False, 'order|a"><i id="broken"></i>'], out
    g.context.close()


# ------------------------------------------------------------------ Low
def mac(monkeypatch):
    class Any(types.ModuleType):
        def __getattr__(self, n):
            if n.startswith("__"):
                raise AttributeError(n)
            return type(n, (), {})
    cocoa = Any("cocoa")
    cocoa.BrowserView = type("B", (), {"WebKitHost": object, "DownloadDelegate": object, "BrowserDelegate": object})
    mods = {n: Any(n) for n in ("AppKit", "Foundation", "objc", "webview", "WebKit", "PyObjCTools", "webview.menu", "webview.platforms")}
    mods["webview.platforms"].cocoa = cocoa
    mods["AppKit"].NSString = object
    for n, m in {**mods, "webview.platforms.cocoa": cocoa}.items():
        monkeypatch.setitem(sys.modules, n, m)
    monkeypatch.delitem(sys.modules, "apexwin.macwindow", raising=False)
    from apexwin import macwindow
    monkeypatch.setattr(macwindow, "tell", lambda words: None)
    return macwindow


def test_f16_two_downloads_are_never_taken_for_one(tmp_path, monkeypatch):
    M = mac(monkeypatch)

    class Same:
        """Two objects can have one hash."""
        def __hash__(self):
            return 1
    one, two = Same(), Same()
    for d, n in ((one, "a"), (two, "b")):
        (tmp_path / n).write_text(n)
        M.make_way(d, str(tmp_path / n))
    M.ended(one, False)
    M.ended(two, False)
    assert {f.name: f.read_text() for f in tmp_path.iterdir()} == {"a": "a", "b": "b"}
    sys.modules.pop("apexwin.macwindow", None)


@pytest.mark.skipif(sys.platform == "win32", reason="a link needs a right on Windows")
def test_f16_a_link_that_leads_nowhere_makes_way(tmp_path, monkeypatch):
    M = mac(monkeypatch)
    f, got = tmp_path / "e.json", []
    f.symlink_to(tmp_path / "gone")
    monkeypatch.setattr(M, "where", lambda name: type("U", (), {"path": lambda self: str(f)})())
    M.ApexSaver().download_decideDestinationUsingResponse_suggestedFilename_completionHandler_(object(), None, "e.json", got.append)
    assert got[-1] and not f.is_symlink(), "the web view wants the place free"
    sys.modules.pop("apexwin.macwindow", None)


def test_f17_a_removed_template_is_not_used(w):
    tid = work.save_template(w.con, w.u("owner"), {"name": "New employee"}, [{"title": "ID card", "days": "0", "line": "", "role": ""}])
    f = {"for": "Ravi", "start": ahead(1), "owner_id": str(w.u("acc")["id"])}
    with db.tx(w.con):
        w.con.execute("UPDATE work_templates SET active = 0 WHERE id = ?", (tid,))
    with pytest.raises(Problem, match="template was removed"):
        work.use_template(w.con, w.u("sales"), tid, f)
    assert not w.con.execute("SELECT 1 FROM work").fetchone()


def test_f18_not_a_paisa_more_than_was_paid(s):
    """True in 1.4.3 also: both sides are whole paise, so half a paisa of slack let nothing through."""
    _, _, b = bought(s)
    p = s.do("accounts", "new_vendor_payment", VEND["name"], b["id"])
    p.update(amount="100.00", date=day(-3), mode="Cash", ref="")
    put_ = lambda amount, *a: ask(s, "accounts", "save_vendor_payment", {**p, "amount": amount, "allocations": [{"bill_id": b["id"], "amount": x, "tds": "0"} for x in a]})  # noqa: E731
    assert "More is set against bills" in put_("100.00", "100.005")["error"], "it is kept as 100.01"
    assert "More is set against bills" in put_("100.00", "50.00", "50.01")["error"]
    r = put_("100.00", "50.00", "50.00")
    assert r["ok"] and sum(Decimal(a["amount"]) for a in r["data"]["allocations"]) == 100
    assert put_("100.005", "100.005")["ok"], "both are kept as 100.01"


def test_f19_a_bank_line_is_matched_only_with_money_that_moved(s):
    _, _, b = bought(s)
    gone, good = s.receipt(CUST, 500, day(-3), "R1"), s.receipt(CUST, 500, day(-3), "R2")
    s.do("owner", "cancel_bill", "receipt", gone["id"], "Entered twice")
    d = s.do("accounts", "new_vendor_payment", VEND["name"], None)
    draft = s.do("accounts", "save_vendor_payment", {**d, "amount": "700", "date": day(-3), "mode": "Cash", "ref": "", "allocations": []})
    text = f"Date,Narration,Debit,Credit,Balance\n{day(-20)},A,,500,500\n{day(-20)},B,700,,0\n"
    st = s.do("accounts", "bank_import", "a.csv", base64.b64encode(text.encode()).decode(), "Bank")
    n = {("receipt" if x.get("credit") else "vendor_payment"): x["n"] for x in st["lines"]}
    for kind, x, word in (("receipt", gone, "cancelled"), ("vendor_payment", draft, "a draft")):
        r = ask(s, "accounts", "bank_match", st["id"], n[kind], kind, x["id"], "")
        assert not r["ok"] and word in r["error"], r
    assert ask(s, "accounts", "bank_match", st["id"], n["receipt"], "receipt", good["id"], "")["ok"]


def test_f20_a_challan_that_was_deleted_meanwhile_uses_no_number(s):
    o = job(s)
    c = challan(s, o, -3)
    d = {**s.do("sales", "new_dc", o["id"]), "date": day(-2)}
    d.update(id="f" * 32)
    for _ in range(3):
        assert "deleted by another user" in ask(s, "sales", "save_dc", d, 2)["error"]
    o2 = job(s)
    assert challan(s, o2, -2)["doc_no"] == later(c["doc_no"])


def test_f21_only_the_owner_reopens():
    said = approvals.check_move("order", "Closed", "Open")
    assert "only by the Owner" in said and "Admin" not in said


def test_f22_a_mac_that_does_not_let_go_stops_nothing(monkeypatch):
    from apexwin import pc
    did = []
    p = types.SimpleNamespace(terminate=lambda: did.append("asked"), kill=lambda: did.append("ended"), wait=lambda t: (_ for _ in ()).throw(subprocess.TimeoutExpired("caffeinate", t)))
    monkeypatch.setattr(pc, "MAC", True)
    monkeypatch.setattr(pc, "WINDOWS", False)
    monkeypatch.setitem(pc._AWAKE, "by", p)
    pc.awake(False)
    assert did == ["asked", "ended"] and "by" not in pc._AWAKE


def test_f24_a_margin_of_nothing_is_shown():
    """Not a fault: a margin is words here, and "0.0" is not empty."""
    from apex.rules import pricing
    t = pricing.total([{"kind": "item", "line": "in", "descr": "x", "qty": "1", "cost": "100", "rate": "100", "gst_pct": "18"}], "0", "intra", "10")
    page = (ROOT / "apex" / "templates" / "quote.html").read_text(encoding="utf-8")
    assert t["margin"] == t["by_line"][0]["margin"] == "0.0" and bool(t["margin"]) and "t.margin ~ '%' if t.margin" in page
