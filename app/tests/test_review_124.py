# ruff: noqa: F811 - s, browser and base are fixtures of other files
"""The faults confirmed from the outside review of 1.2.3 (docs/REVIEW-1.2.4.md). B-01 was not a fault; its test shows why."""
from datetime import date, timedelta

import pytest
from test_audit_109 import rent
from test_expense import put
from test_map import base, desk  # noqa: F401 - a fixture
from test_review_money import ask
from test_screens import browser  # noqa: F401 - a fixture
from test_subcon import ra, work
from test_trade import CUST, call, day, full, job, lines_of, s, sign_in, sums, total  # noqa: F401 - s and full are fixtures

from apex import access, advance, books, bridge, db, expected, expense, plan
from apex.db import Problem

FIRST = date.today().replace(day=1)
OLD = (FIRST - timedelta(days=1)).isoformat()


# ------------------------------------------------------------------ B-01: the tax of advances
def test_01_the_two_halves_of_the_tax_taken_back_are_equal_for_odd_amounts(s):
    o = job(s)
    rent(s, "33333.33", order=o, dated=-18, kind="mobilisation")
    a = lines_of(o)[0]
    b = s.issue(s.bill("ra_bill", o, {a["line_id"]: 3}, day(-12), retention_pct="0", mob_adv_pct="7.77", tds_it_pct="0"))
    assert bridge.P(b["abstract"]["recovery"]) > 0
    r = s.con.execute("SELECT * FROM advance_tax LIMIT 1").fetchone()
    assert r and r["cgst"] == r["sgst"] > 0
    for v in range(1, 400, 7):                                               # odd and even amounts used
        x = {z["account"]: z["amount"] for z in advance.adjusted(s.con, [(r, v)])}
        assert sum(x.values()) == 0 and all(z % 2 == 0 for k, z in x.items() if k == advance.PAID), (v, x)
    got, back = advance.of_period(s.con, day(-60), day(0))
    assert got[1] == got[2] > 0 and back[1] == back[2]
    sums(s)


# ------------------------------------------------------------------ B-05: one bill, typed in another way
@pytest.mark.parametrize("payee, no", [("Raju Transport.", "12"), ("RAJU  TRANSPORT", "12"), ("Raju Transport", " 12."), ("Raju-Transport", "12")])
def test_05_a_bill_is_entered_once_however_it_is_typed(s, payee, no):
    job(s)
    pid = s.con.execute("SELECT id FROM projects").fetchone()[0]
    one = {"payee": "Raju Transport", "bill_no": "12", "amount": "2500"}
    put(s, **one)
    with pytest.raises(Problem, match="already"):
        put(s, **{**one, "payee": payee, "bill_no": no})
    pay = {"dated": day(-1), "account": "4121", "line": "it", "note": "Tempo (night)", "paid_by": "acct:2401"}
    expense.pay_now(s.con, s.who("accounts"), pid, {**pay, **one, "amount": "900"})
    with pytest.raises(Problem, match="already"):
        put(s, **{**one, "payee": payee, "bill_no": no, "amount": "900"})


def test_05_another_bill_is_still_accepted(s):
    job(s)
    one = {"payee": "Raju Transport", "bill_no": "12", "amount": "2500"}
    put(s, **one)
    for other in ({"bill_no": "13"}, {"payee": "Ravi Transport"}, {"amount": "2501"}, {"bill_no": ""}, {"bill_no": ""}):
        put(s, **{**one, **other})


# ------------------------------------------------------------------ B-06: a credit note for the rate alone
def test_06_a_credit_note_for_the_rate_leaves_no_work_to_bill(s):
    o = job(s)
    a = lines_of(o)[0]
    b = s.issue(s.bill("invoice", o, {a["line_id"]: 4}, day(-8)))
    p = s.project(o)
    work_in = lambda: sum(r["by"]["work_in"] for r in expected.forecast(s.con)[0]) + expected.forecast(s.con)[1]["by"]["work_in"]  # noqa: E731
    before, m = work_in(), plan.money_of(s.con, p)
    c = s.do("accounts", "credit_note_from_invoice", b["id"])
    c["items"][-1].update(qty="1", rate="1000")                             # as the page asks for a rate difference
    c["items"] = c["items"][-1:]
    c["reason"], c["date"] = "Rate difference", day(-2)
    c = s.issue({**s.agree("credit_note", s.do("accounts", "save_bill", "credit_note", c)), "date": day(-2)})
    n = plan.money_of(s.con, p)
    assert m["billed"] - n["billed"] == bridge.P(c["totals"]["taxable"]) > 0, "the billed value is less"
    assert n["to_bill"] == m["to_bill"] and work_in() == before, "but there is no more work to bill"
    sums(s)


def test_06_the_lines_of_a_bill_add_up_to_its_value(full):
    rows = full.con.execute("SELECT v.number, v.taxable, SUM(l.amount) t FROM invoices v JOIN invoice_lines l ON l.invoice_id = v.id WHERE v.status = 'Issued' GROUP BY v.id").fetchall()
    assert rows and [tuple(r) for r in rows if r["taxable"] != r["t"]] == []


# ------------------------------------------------------------------ B-07: which month a tax is due in
def tds(s, dated, paise, reverses=None):
    lines = [{"account": 1421, "line": "hq", "amount": -paise}, {"account": 2401, "line": "hq", "amount": paise}]
    return books.post(s.con, s.who("accounts"), "journal", 0, dated, "TDS", [books.ln(x["account"], x["line"], x["amount"]) for x in lines], reverses)


def dues(s):
    out = {}
    expected._dues(s.con, lambda k, d, v: out.__setitem__(d, out.get(d, 0) + v))
    nxt = (FIRST + timedelta(days=32)).replace(day=7).isoformat()
    return out.get(FIRST.replace(day=7).isoformat(), 0), out.get(nxt, 0)


def test_07_a_reversed_deduction_does_not_move_last_months_tax(s):
    tds(s, OLD, 5000)
    assert dues(s) == (5000, 0)
    e = tds(s, day(0), 10000)
    assert dues(s) == (5000, 10000)
    tds(s, day(0), -10000, e)
    assert dues(s) == (5000, 0), "last month's tax is still due this month"


def test_07_paying_last_months_tax_leaves_this_months_for_the_next(s):
    tds(s, OLD, 5000)
    tds(s, day(0), 10000)
    tds(s, day(0), -5000)                                                    # the challan for last month
    assert dues(s) == (0, 10000)


# ------------------------------------------------------------------ B-08: a release never takes more than is held
def test_08_a_release_of_more_than_is_held_is_refused_in_plain_words(s):
    job(s)
    wo = work(s)
    s.got(wo, 4, day(-8), "M")
    ra(s, wo, "R1")
    row = s.con.execute("SELECT * FROM vbills ORDER BY id DESC LIMIT 1").fetchone()
    held = -total(s, books.SUB_RETENTION)
    assert held > 0
    pay = s.con.execute("SELECT account FROM entry_lines WHERE doc_kind = 'vbill' AND doc_id = ? AND amount < 0", (row["id"],)).fetchone()[0]
    with pytest.raises(Problem, match="held in the accounts"), db.tx(s.con):
        bridge.Bridge._releases(None, s.con, s.who("accounts"), row["id"], row["bill_no"], [{"date": day(0), "amount": str((held + 100) / 100)}], pay, row["project_id"], ("vendor", row["vendor_id"]))
    assert -total(s, books.SUB_RETENTION) == held


# ------------------------------------------------------------------ B-09: a limit that is cleared
LIMITS = ("appr_quote_margin_pct", "appr_so_value", "appr_po_value", "appr_vpay_value", "appr_expense_value")


@pytest.mark.parametrize("key", LIMITS)
def test_09_a_cleared_limit_is_refused_and_0_is_no_limit(s, key):
    c = s.app.test_client()
    sign_in(c, "owner")
    app = call(c, "init")["data"]["app"]
    for bad in ("", " ", "abc", "-1", -1):
        r = call(c, "save_app_settings", {**app, key: bad})
        assert not r["ok"] and "0 for no limit" in r["error"], (bad, r)
    assert call(c, "init")["data"]["app"][key] == app[key], "the limit stays"
    for good, kept in (("5000" if "pct" not in key else "20", 5000 if "pct" not in key else 20), ("0", 0)):
        assert call(c, "save_app_settings", {**app, key: good})["ok"]
        assert call(c, "init")["data"]["app"][key] == kept
    assert call(c, "save_app_settings", {k: v for k, v in app.items() if k not in LIMITS})["ok"], "a screen that does not send the limits still saves"


def test_09_an_admin_still_saves_the_other_settings(s):
    c = s.app.test_client()
    sign_in(c, "admin")
    app = call(c, "init")["data"]["app"]
    sent = {k: str(v) if k in LIMITS and not isinstance(v, bool) else v for k, v in app.items()}      # the page sends what the boxes show
    assert not call(c, "save_app_settings", {**sent, "appr_so_value": ""})["ok"]
    assert call(c, "save_app_settings", {**sent, "validity_days": 21})["ok"]
    now = call(c, "init")["data"]["app"]
    assert (now["appr_so_value"], now["validity_days"]) == (app["appr_so_value"], 21)


def test_09_the_settings_page_says_so(browser, base):
    g = desk(browser, base, "owner")
    g.evaluate("goTab('settings:rules')")
    g.wait_for_timeout(900)
    was = g.input_value("#d_appr_expense")
    g.fill("#d_appr_expense", "")
    g.click("#d_save2")
    g.wait_for_timeout(700)
    assert "0 for no limit" in g.inner_text(".toast.err")
    assert str(g.evaluate("call('init').then(d => d.app.appr_expense_value)")) == was != "0"
    g.context.close()


# ------------------------------------------------------------------ B-11: usernames
def test_11_a_new_username_is_in_plain_letters(s):
    for bad in ("оwner", "राम", "ravi٣", "a b", "a-b", "", "...", "x" * 41):      # the first has a Cyrillic o
        with pytest.raises(Problem, match="Username"):
            access.add_user(s.con, s.who("owner"), bad, "New person", "Sales", "a long enough password")
    for good in ("ravi.k", "ravi_2", "Q", "_x"):
        access.add_user(s.con, s.who("owner"), good, "New person", "Sales", "green table 4417 moon")


def test_12_the_note_on_the_admin_role_names_what_it_lacks():
    assert "all rights" not in access.ROLE_NOTES["Admin"] and "limits" in access.ROLE_NOTES["Admin"]


# ------------------------------------------------------------------ B-13 and B-15: the Subcontractors page
def test_13_15_the_subcontractors_page(s):
    from core import modules
    o = job(s)
    work(s, order=o)
    c = s.app.test_client()
    sign_in(c, "owner")
    link = f'href="/projects/{s.project(o)["id"]}/subcontractors"'
    t = c.get("/subcontractors").text
    assert t.count("Billed, less debit notes") == 2 and link in t
    try:
        assert ask(s, "owner", "set_modules", ["projects"])["ok"]
        t = c.get("/subcontractors").text
        assert link not in t and s.project(o)["title"] in t, "the name stays, the link that would be refused goes"
    finally:
        modules.set_off(())


# ------------------------------------------------------------------ B-10: text shown on the pages of documents
def test_10_text_in_an_order_is_shown_as_text(browser, base):
    g = desk(browser, base, "owner")
    bad = "5<img src=x onerror=window.hit=1>"

    def answer(route):
        r = route.fetch()
        j = r.json()
        j["data"]["order"]["retention_pct"] = bad
        route.fulfill(response=r, json=j)
    g.route("**/api/order_view", answer)
    g.evaluate("call('list_orders').then(r => openAny('order', (r.rows || r)[0].id))")
    g.wait_for_timeout(900)
    assert bad in g.text_content(".view.active") and g.evaluate("!document.querySelector('.view.active img[src=x]') && !window.hit")
    g.context.close()
