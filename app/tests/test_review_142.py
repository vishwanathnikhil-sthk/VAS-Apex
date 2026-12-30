# ruff: noqa: F811 - s and office are fixtures of test_trade.py and test_link.py
"""The points of the outside review of 1.4.2 (docs/REVIEW-1.4.2.md), other than those about records in OneDrive, which are in test_shared.py."""
import http.client
import json
import os
import re
import socket
import sys
import threading
import time
import types

import pytest
from conftest import PW, ROOT, ahead, item, section
from test_audit_109 import rent
from test_books import balanced, project
from test_link import HERE, free, get, office, sorry  # noqa: F401 - office is a fixture
from test_print_129 import challan
from test_shared import damaged, desk, pages, quick, two  # noqa: F401 - fixtures
from test_subcon import ra, work
from test_trade import CUST, VEND, call, day, job, line, lines_of, s, sign_in, sums, total  # noqa: F401 - s is a fixture
from werkzeug.datastructures import MultiDict
from works import bill_done, issue, measure

from apex import access, advance, backup, bill, books, bridge, db, expected, files, link, plan, subcon
from apex import work as tasks
from apex.db import Problem

from core import billing, logipdf, users  # noqa: E402, I001 - trade/ is on the path once apex is imported
from core.storage import FileLock, StorageError


# ------------------------------------------------------------------ the accounts
def test_rv02_a_closed_month_keeps_its_lists_as_posted(s, monkeypatch):
    """Looked at again after an upgrade that counts in another way: the entry stays, so the copy of the document must stay with it."""
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 4}, day(-60)))
    s.receipt(CUST, 1000, day(-59), "A1", o)
    shut = day(-50)
    with db.tx(s.con):
        db.put_setting(s.con, s.who("owner"), "books", {"locked_to": shut})
    see = lambda: [[tuple(r) for r in s.con.execute(q)] for q in ("SELECT * FROM invoices", "SELECT * FROM invoice_lines", "SELECT * FROM moneys", "SELECT * FROM money_for", "SELECT * FROM advance_tax", "SELECT * FROM entry_lines")]  # noqa: E731
    was = see()
    store, br = s.trade.store(), s.app.config["BRIDGE"]
    d = store.get_doc("invoices", b["id"])
    d["round_off"], d["items"][-1]["desc"] = "0.40", "Described in another way"
    p = store._safe_path("invoices", b["id"])
    with open(p, "w", encoding="utf-8") as f:
        json.dump({**d, "totals": {**d["totals"], "taxable": "1.00"}}, f)
    r = next(x for x in store.load_docs("payments", None)[0])
    with open(store._safe_path("payments", r["id"]), "w", encoding="utf-8") as f:
        json.dump({**r, "amount": "900.00"}, f)
    store._changed("invoices"), store._changed("payments")
    s.con.execute("UPDATE mirror SET ver = ''")
    assert br.all() == ""
    assert see() == was
    assert not bridge.waiting(s.con) and s.con.execute("SELECT COUNT(*) FROM mirror WHERE ver = ''").fetchone()[0] == 0, "looked at once"


def test_rv03_an_advance_comes_from_the_project_of_the_bill_first(w):
    one, cid = project(w, [section(), item(qty="100", rate="1000", cost="700")])
    two_, _ = project(w, [section(), item(qty="100", rate="1000", cost="700")], po="PO2")
    w.con.execute("UPDATE projects SET customer_id = ? WHERE id = ?", (cid, two_))
    R = lambda docs=(), **k: bill.save_money(w.con, w.u("acc"), "Receipt", {"party_id": cid, "dated": ahead(0), "account": "2402", "mode": "UPI", **k}, docs)  # noqa: E731
    R(amount="30000", ref="A1", project_id=one)
    R(amount="90000", ref="A2", project_id=two_)
    measure(w, one)
    v = bill_done(w, one, retention_pct="0")
    issue(w, v)
    held = lambda p: sum(bill.advance_held(w.con, p).values())  # noqa: E731
    R([("invoice", v, "20000")], advance_used="20000")
    assert (held(one), held(two_)) == (1000000, 9000000)
    assert bill.advance_left(w.con, "Receipt", cid) == 10000000
    R([("invoice", v, "15000")], advance_used="15000")
    assert (held(one), held(two_)) == (0, 8500000), "only what its own project does not have comes from another one"
    balanced(w)


def test_rv15_a_vendors_credit_note_leaves_no_work_to_bill_again(s):
    wo = work(s, pct="0")
    s.got(wo, 4, day(-10), "MB-1")
    b = ra(s, wo, "RA/1")
    was = subcon.work_orders(s.con)[0]
    n = s.do("accounts", "new_debit_note", b["id"])
    n["items"][0].update(qty="1", rate="500")
    n.update(date=day(-1), reason="Rate difference")
    n = s.do("accounts", "save_debit_note", n)
    s.do("accounts", "issue_debit_note", n["id"])
    now = subcon.work_orders(s.con)[0]
    assert was["to_bill"] == now["to_bill"] == 0 and was["billed"] - now["billed"] == 50000, "as for customers, B-06 of 1.2.4"


def test_rv16_an_advance_cancelled_in_the_same_period_is_not_reported(s):
    o = job(s)
    r = rent(s, 118000, order=o, dated=-10)
    rent(s, 59000, order=o, dated=-9)
    got, back = advance.of_period(s.con, day(-60), day(0))
    assert got[0] == 15000000 and back == [0] * 4
    s.do("owner", "cancel_bill", "receipt", r["id"], "Entered twice")
    got, back = advance.of_period(s.con, day(-60), day(0))
    assert got == [5000000, 450000, 450000, 0] and back == [0] * 4
    first = lines_of(o)[1]
    s.issue({**s.bill("ra_bill", o, {first["line_id"]: 1}, day(-5)), "advance_adjustments": []})
    sums(s)


def test_rv16_a_cancellation_in_a_later_period_is_an_adjustment(s):
    o = job(s)
    r = rent(s, 118000, order=o, dated=-40)
    s.do("owner", "cancel_bill", "receipt", r["id"], "The order was not confirmed")
    assert advance.of_period(s.con, day(-60), day(-1))[0][0] == 10000000
    got, back = advance.of_period(s.con, day(0), day(0))
    assert got == [0] * 4 and back == [10000000, 900000, 900000, 0]


def test_rv17_parts_of_an_amount_go_to_the_nearest_paisa(w):
    pid, _ = project(w, [section(), item(qty="1", rate="100.30", cost="70")])
    measure(w, pid, 1)
    v = bill_done(w, pid, retention_pct="5")
    issue(w, v)
    assert w.con.execute("SELECT retention FROM invoices WHERE id = ?", (v,)).fetchone()[0] == 502, "501.5 paise"
    pid, _ = project(w, [section(), item(qty="3", rate="0.35", cost="0.1")], po="PO3")
    measure(w, pid, 1)
    v = bill_done(w, pid, retention_pct="0")
    issue(w, v)
    C = lambda **r: bill.save_credit(w.con, w.u("acc"), v, {"note": "x"}, [{"pos": "0", **r}])  # noqa: E731
    c = C(qty="0.5")
    assert w.con.execute("SELECT amount FROM invoice_lines WHERE invoice_id = ?", (c,)).fetchone()[0] == 18, "17.5 paise"
    issue(w, C(amount="1.05"))
    with pytest.raises(Problem, match="earlier credit notes already cover"):
        C(qty="1")
    balanced(w)


def test_rv34_an_advance_in_the_forecast_is_counted_without_gst(s):
    o = job(s)
    p = s.project(o)
    s.receipt(CUST, 118000, day(-10), "A1", o)
    weeks, later, _held = expected.forecast(s.con)
    come = sum(r["by"]["work_in"] for r in weeks) + later["by"]["work_in"]
    held = sum(bill.advance_held(s.con, p["id"]).values())
    rate = {str(x["gst_pct"]) for x in plan.order_lines(s.con, p["id"])}
    assert rate == {"18"} and held == 11800000
    assert abs(come - (p["value"] - 10000000)) <= 100


def test_rv34_an_advance_to_a_vendor_is_counted_in_the_same_way(s):
    o = job(s)
    k = lines_of(o)[0]["line_id"]
    for n in (1, 2):
        s.vendor_po(VEND, o, [line("cam", n, rate="1000", so_line=k)], day(-9), day(5))
    out = lambda: sum(r["by"]["orders_out"] for r in expected.forecast(s.con)[0]) + expected.forecast(s.con)[1]["by"]["orders_out"]  # noqa: E731
    assert out() == 300000
    s.pay(VEND, None, "2360", day(-1), "N1")
    assert abs(out() - 100000) <= 100, "2,360 with GST pays for goods of 2,000, over both orders"


def test_rv34_a_very_small_quantity_is_still_a_number(s):
    con = s.con
    con.execute("INSERT INTO vendors (name, kind, state_code, created_at) VALUES ('V', 'Vendor', '36', '')")
    row = {"id": 1, "qty": "1", "rate": "90000000", "account": 4001, "line": "it", "descr": "x", "gst_pct": "18"}

    class Con:
        def execute(self, q, a=()):
            return [row] if "po_lines" in q else con.execute(q, a)
    got = s.app.config["BRIDGE"]._bill_rows(Con(), {}, {"id": 1}, 1)[0]
    assert got[4] == "0"


def test_rv34_the_checklist_is_the_one_on_the_page(w):
    from test_work import give
    wid = give(w, checklist="Print\nSign")[0]
    rev = w.con.execute("SELECT rev FROM work WHERE id = ?", (wid,)).fetchone()[0]
    assert f'name="rev" value="{rev}"' in w.client("site").get(f"/workspace/{wid}").text.split("/tick")[1].split("</form>")[0]
    f = dict(w.con.execute("SELECT * FROM work WHERE id = ?", (wid,)).fetchone())
    tasks.save(w.con, w.u("owner"), wid, MultiDict({**{k: str(v or "") for k, v in f.items()}, "checklist": "Ask first\nPrint\nSign"}))
    with pytest.raises(Problem, match="changed by another user"):
        tasks.tick(w.con, w.u("site"), wid, {"ok": ["0"], "rev": str(rev)})
    assert not any(c["ok"] for c in json.loads(w.con.execute("SELECT checklist FROM work WHERE id = ?", (wid,)).fetchone()[0]))


def test_rv34_one_payment_settles_the_bills_of_two_branches_of_a_customer(s):
    """A name with two GSTINs is one customer in the accounts, so its bills are offered together."""
    a, b = ({**CUST, "gstin": g, "state_code": g[:2]} for g in ("36AAACT2727Q1ZX", "29AAACT2727Q1ZS"))
    bills = []
    for n, c in enumerate((a, b)):
        o = s.order(c, f"Branch {n}", "it", [{"type": "section", "desc": "Goods"}, *lines_of(job(s))[:1]], day(-20), day(30), f"PO/{n}")
        bills.append(s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 1}, day(-10))))
    assert not billing.same_party(a, b)
    got = [x["id"] for x in s.do("accounts", "open_bills", CUST["name"])["bills"]]
    assert {x["id"] for x in bills} <= set(got)


# ------------------------------------------------------------------ people and rights
def test_rv12_only_the_owner_reopens_what_is_finished(s):
    assert access.RIGHTS["quotes.reopen"] == {"Owner"}
    roles = {n: s.trade.person(s.con.execute("SELECT * FROM users WHERE role = ? LIMIT 1", (n,)).fetchone())["roles"] for n in ("Owner", "Sales")}
    with db.tx(s.con):
        access.add_user(s.con, None, "deputy", "Deputy Person", "Admin", PW, must_change=False)
    admin = s.trade.person(s.who("deputy"))["roles"]
    assert users.funcs_for(roles["Owner"]) - users.funcs_for(admin) == {"reopen"} and users.perms_for(roles["Owner"]) == users.perms_for(admin)
    s.trade.write_people()
    q = s.do("sales", "new_quote", "VA")
    q.update(customer=dict(CUST), subject="Q", sline="it", items=[{"type": "item", "desc": "x", "qty": "1", "rate": "100", "cost": "10", "gst_pct": "18", "unit": "no"}])
    q = s.agree("quote", s.do("sales", "save_quote", q, None, False))
    for st, more in (("Sent", {}), ("Lost", {"reason": "Price", "lost_reason": "Price"})):
        q = s.do("sales", "set_status", q["id"], st, more) or q
    c = s.app.test_client()
    c.post("/sign-in", data={"username": "deputy", "password": PW})
    c.apex = re.search(r'name="apex-token" content="([^"]+)"', c.get("/app/").text)[1]
    no = call(c, "set_status", q["id"], "Under Negotiation", {})
    assert not no["ok"], no
    assert "deputy" not in json.dumps(call(c, "init")["data"]["auth"]["me"].get("role_label", ""))
    sign_in(c2 := s.app.test_client(), "owner")
    assert call(c2, "set_status", q["id"], "Under Negotiation", {})["ok"]


def test_rv27_two_windows_write_the_people_at_the_same_moment(s, monkeypatch):
    f = s.trade.folder
    with db.tx(s.con):
        s.con.execute("UPDATE users SET name = 'Another Name' WHERE username = 'sales'")
    saves, real = [], users.UserStore.save
    monkeypatch.setattr(users.UserStore, "save", lambda self, x: (saves.append(1), time.sleep(.05), real(self, x)))
    ts = [threading.Thread(target=s.trade.write_people) for _ in range(6)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert len(saves) == 1 and f


def test_rv29_the_other_windows_end_with_their_sign_in(s):
    a, b = s.app.test_client(), s.app.test_client()
    sign_in(a, "sales"), sign_in(b, "sales")
    assert call(a, "init")["ok"] and call(b, "init")["ok"] and len(s.trade.open) >= 2
    t = a.get("/password").text
    n = len(s.trade.open)
    a.post("/password/others", data={"csrf": re.search(r'name="csrf" value="([^"]+)"', t)[1]})
    assert len(s.trade.open) == n - 1 and call(a, "init")["ok"] and call(b, "init")["error"] != ""
    assert len(s.trade.open) == n - 1
    a.post("/sign-out", data={"csrf": re.search(r'name="csrf" value="([^"]+)"', a.get("/password").text)[1]})
    assert len(s.trade.open) == n - 2, "and after signing out"


def test_rv32_a_step_taken_for_a_person_is_checked_too(s):
    s.trade.check, was = lambda name, args, api: "Not now" if name == "new_order" else "", s.trade.check
    try:
        with pytest.raises(StorageError, match="Not now"):
            s.trade.act(s.who("sales"), "new_order", "VA")
    finally:
        s.trade.check = was


def test_rv33_a_username_is_the_same_in_small_and_capital_letters(w):
    with pytest.raises(Problem, match="already taken"):
        access.add_user(w.con, None, "OWNER", "X", "Sales", PW)
    assert access.sign_in(w.con, "OwNeR", PW)


# ------------------------------------------------------------------ the link
def test_rv13_a_flood_of_calls_is_not_answered(office):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as c:
        c.settimeout(.5)
        time.sleep(1.01 - time.monotonic() % 1)                # at the start of a second
        for _ in range(400):
            c.sendto(link.ASK, ("127.0.0.1", office.find))
        n = 0
        try:
            while c.recv(1000):
                n += 1
        except TimeoutError:
            pass
        assert 0 < n <= 2 * link.ASKS
    time.sleep(1)
    assert link.look_round(.6, office.find, HERE), "and in the next second it is found as before"
    h = office.host
    h.told, h.asked = 0, {}
    assert sum(not h._often(f"10.0.{n // 250}.{n % 250}") for n in range(1000)) <= 2 * link.ASKERS


def test_rv14_connections_of_the_window_have_a_limit(office, monkeypatch):
    g = office.guest(office.join())
    assert get(g, "/sign-in")[0] == 200
    real, n = threading.Thread.start, [0]

    def start(t):
        if getattr(t._target, "__name__", "") == "_one" and t._target.__self__ is g:
            n[0] += 1
            raise RuntimeError("can't start new thread")
        return real(t)
    monkeypatch.setattr(threading.Thread, "start", start)
    for _ in range(3):
        with pytest.raises((OSError, http.client.HTTPException)):
            get(g, "/sign-in")
    monkeypatch.undo()
    assert n[0] and get(g, "/sign-in")[0] == 200, "it goes on listening"
    while g.room.acquire(blocking=False):
        pass
    with pytest.raises((OSError, http.client.HTTPException)):
        get(g, "/sign-in")


def test_rv26_and_rv30_the_link_says_which_pc_it_is(office):
    g = office.guest(office.join("Site Office"))
    seen = []
    app = office.w.app
    app.config["HOST"] = office.host
    real = app.config["TRADE"].call
    app.config["TRADE"].call = lambda key, u, pc, name, args: (seen.append(pc), real(key, u, pc, name, args))[1]
    st, t, h, _ = get(g, "/sign-in", "POST", f"username=owner&password={PW.replace(' ', '+')}", **{"Content-Type": "application/x-www-form-urlencoded"})
    jar = h["Set-Cookie"].split(";")[0]
    token = re.search(r'name="apex-token" content="([^"]+)"', get(g, "/app/", Cookie=jar)[1])[1]
    get(g, "/api/init", "POST", "[]", Cookie=jar, **{"Content-Type": "application/json", "X-CSRF": token, "User-Agent": "ApexWindow/guest (Another PC)"})
    assert seen == ["Site Office"]
    assert office.host.in_use_now() <= {1} and office.host.name_at(1) == "" and office.host.name_at(None) == ""


def test_rv28_a_barred_address_waits_half_an_hour_and_no_longer(office):
    office.code()
    h = office.host
    for _ in range(link.WRONG_CODES):
        h._wrong_code("10.0.0.9")
    assert h._barred("10.0.0.9")
    was = h.wrong["10.0.0.9"]
    time.sleep(.02)
    h._wrong_code("10.0.0.9")
    assert h.wrong["10.0.0.9"] == was


def test_rv31_a_link_is_never_negotiated_again(office, monkeypatch):
    import ssl
    made, real = [], ssl.SSLContext.wrap_socket
    monkeypatch.setattr(ssl.SSLContext, "wrap_socket", lambda self, *a, **k: (made.append(self.options), real(self, *a, **k))[1])
    assert office.guest(office.join()).here()
    assert len(made) >= 4 and all(o & ssl.OP_NO_RENEGOTIATION for o in made)


# ------------------------------------------------------------------ documents
def test_rv18_the_record_of_who_did_what_stays_also_when_it_is_full(s):
    store = s.trade.store()
    mine = store.user
    old = [{"at": f"2026-01-01T00:00:{n:02d}", "by": "Someone", "status": "x", "n": n} for n in range(30)]
    d = {"id": "d" * 32, "kind": "note", "status": "Draft", "approval_log": []}
    store.save_doc("leads", d, None, True)
    p = store._safe_path("leads", d["id"])
    with open(p, encoding="utf-8") as f:
        disk = json.load(f)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({**disk, "approval_log": old}, f)
    store._changed("leads")
    save = lambda log: store.save_doc("leads", {**store.get_doc("leads", d["id"]), "approval_log": log}, None, True)["approval_log"]  # noqa: E731
    new = {"at": "2026-02-01", "by": mine, "action": "approve"}
    assert save([{**old[0], "by": mine}] * 30) == old, "another record altogether"
    assert save([{**x, "status": "changed"} for x in old]) == old
    assert save([new] * 30) == old and save([]) == old and save(old[1:]) == old
    assert save([*old[1:], {**new, "by": "Someone"}]) == old, "in the name of another person"
    assert save([*old[1:], new]) == [*old[1:], new], "the oldest makes room for a new one"


def test_rv19_a_unit_with_signs_prints_on_a_challan(s, tmp_path):
    from pypdf import PdfReader
    dc = challan(s, job(s))
    dc["items"] = [{**i, "unit": "R&D <b>set"} for i in dc["items"]]
    out = tmp_path / "dc.pdf"
    logipdf.delivery_challan(dc, s.trade.store().read_setting("entities", [])[0], str(out))
    assert "R&D <b>set in all" in " ".join(PdfReader(out).pages[0].extract_text().split())


def test_rv20_a_request_that_is_refused_uses_no_number(s):
    dc = challan(s, job(s))
    m = s.do("sales", "new_mir", dc["id"])
    for bad in ("31-12-2026", "2026-13-01", "20260101", "x"):
        with pytest.raises(StorageError, match="date"):
            s.do("sales", "save_mir", {**m, "date": bad})
    a = s.do("sales", "save_mir", {**m, "date": day(-1)})
    s.do("sales", "delete_mir", a["id"])
    used = []
    real = s.trade.store().__class__.allocate_series
    from unittest.mock import patch
    with patch.object(s.trade.store().__class__, "allocate_series", lambda self, *x, **k: (used.append(1), real(self, *x, **k))[1]), pytest.raises(StorageError, match="deleted by another user"):
        s.do("sales", "save_mir", a, a["version"])
    assert not used


def test_rv34_a_release_of_a_closed_month_stays(s):
    wo = work(s)
    s.got(wo, 4, day(-10), "MB-1")
    b = ra(s, wo, "RA/1", when=-40)
    s.do("accounts", "release_retention", b["id"], "50", day(-35), "")
    with db.tx(s.con):
        db.put_setting(s.con, s.who("owner"), "books", {"locked_to": day(-30)})
    with pytest.raises(StorageError, match="closed"):
        s.do("accounts", "cancel_retention_release", b["id"])
    s.do("accounts", "release_retention", b["id"], "20", day(-1), "")
    s.do("accounts", "cancel_retention_release", b["id"])
    assert total(s, books.SUB_RETENTION) == -15000
    sums(s)


def test_rv34_a_break_file_of_a_third_pc_is_not_replaced(tmp_path, monkeypatch):
    lock = FileLock(str(tmp_path), "a")
    brk = tmp_path / "a.lock.break"
    brk.write_text("old")
    os.utime(brk, (1, 1))
    real = os.replace

    def replace(a, b):
        if str(b) != str(brk):                                 # just before it is taken, its owner went on and a second PC made its own; then a third one does
            brk.write_text("second")
            real(a, b)
            brk.write_text("third")
        else:
            real(a, b)
    monkeypatch.setattr(os, "replace", replace)
    lock._expire_break(str(brk))
    monkeypatch.undo()
    assert brk.read_text() == "third" and [f.name for f in tmp_path.iterdir()] == [brk.name]


def test_rv21_and_rv34_what_the_screens_show_is_written_as_text():
    ui = ROOT / "trade" / "ui"
    words = "".join((ui / f).read_text(encoding="utf-8") for f in ("docs.js", "app.js", "billing.js", "purchase.js", "mir.js"))
    assert "${r.sno}" not in words and '="${r.id}"' not in words
    mir = (ui / "mir.js").read_text(encoding="utf-8")
    assert "Object.assign(d" not in mir


# ------------------------------------------------------------------ files, backups and the window
def test_rv11_a_paper_that_is_open_does_not_make_a_restore_fail(w, tmp_path, monkeypatch):
    data, usb = tmp_path / "data2", tmp_path / "usb"
    (usb / "files" / "ab").mkdir(parents=True)
    for n in ("one", "two"):
        (usb / "files" / "ab" / n).write_text(n)
    backup.mark_second(usb)
    copy = backup.make(w.path, usb, "manual")
    monkeypatch.setattr(backup.time, "sleep", lambda _: None)
    real, tries = type(copy).replace, [0]

    def replace(self, to):
        if str(to).endswith("one"):
            tries[0] += 1
            if tries[0] <= busy:
                raise PermissionError(13, "in use")
        return real(self, to)
    monkeypatch.setattr(type(copy), "replace", replace)
    busy = 2
    backup.restore(copy, data / "apex.db")
    assert (data / "files" / "ab" / "one").read_text() == "one"
    (data / "files" / "ab" / "one").unlink()
    (data / "files" / "ab" / "two").unlink()
    busy, tries[0] = 99, 0
    with pytest.raises(backup.PapersHeld, match="The records are restored, but 1 of .*one"):
        backup.restore(copy, data / "apex.db")
    assert (data / "files" / "ab" / "two").exists() and not list(data.rglob("*.part"))


def test_rv22_a_small_file_is_on_the_disk_before_it_replaces_the_old_one(tmp_path, monkeypatch):
    did, real = [], type(tmp_path).replace
    monkeypatch.setattr(files.os, "fsync", lambda fd: did.append("disk"))
    monkeypatch.setattr(type(tmp_path), "replace", lambda self, to: (did.append("name"), real(self, to))[1])
    files.private(tmp_path / "a.json", "{}")
    assert did == ["disk", "name"]


def test_rv23_a_backup_that_is_being_written_is_finished_first(tmp_path, monkeypatch):
    from apexwin import server
    done, over, begun = [], threading.Event(), threading.Event()

    def slow(app, stop):
        begun.set()
        stop.wait(20)
        time.sleep(.5)
        done.append("copy")
    monkeypatch.setattr(backup, "daily_backup", slow)
    real = server._hold

    def hold(data):
        h = real(data)

        class Held:
            def close(self):
                done.append("free")
                h.close()
        return h and Held()
    monkeypatch.setattr(server, "_hold", hold)
    t = threading.Thread(target=lambda: server.run(tmp_path / "d", port=free(), office=False, stop_event=over))
    t.start()
    assert begun.wait(30)
    over.set()
    t.join(30)
    assert done == ["copy", "free"]


def test_rv25_a_download_that_fails_leaves_the_older_file(tmp_path, monkeypatch):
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
    from apexwin import macwindow as M
    said, f = [], tmp_path / "e.json"
    monkeypatch.setattr(M, "tell", said.append)
    monkeypatch.setattr(M, "where", lambda name: type("U", (), {"path": lambda self: str(f)})())
    d, one, got = M.ApexSaver(), object(), []
    start = lambda x: d.download_decideDestinationUsingResponse_suggestedFilename_completionHandler_(x, None, "e.json", got.append)  # noqa: E731
    f.write_text("old")
    start(one)
    assert got[-1] and not f.exists(), "the web view wants the place free"
    d.download_didFailWithError_resumeData_(one, type("E", (), {"code": lambda self: 5})(), None)
    assert f.read_text() == "old" and len(said) == 1 and len(list(tmp_path.iterdir())) == 1
    start(one)
    f.write_text("new")
    d.downloadDidFinish_(one)
    assert f.read_text() == "new" and len(list(tmp_path.iterdir())) == 1
    f.unlink()
    f.mkdir()
    start(one)
    assert got[-1] is None and f.is_dir() and len(said) == 2
    sys.modules.pop("apexwin.macwindow", None)
