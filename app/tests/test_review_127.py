# ruff: noqa: F811 - s is a fixture of another file
"""The faults confirmed from the outside review of 1.2.6 (docs/REVIEW-1.2.7.md). N-04 was not a fault; its test shows why."""
from datetime import timedelta

import pytest
from test_review_124 import FIRST, OLD, dues, tds
from test_trade import call, day, job, s, sign_in  # noqa: F401 - s is a fixture

from apex import books, db, expense
from apex.db import Problem

MARGINS = ("appr_quote_margin_pct", "min_margin_pct")


# ------------------------------------------------------------------ N-02: the lowest margin
@pytest.mark.parametrize("key", MARGINS)
def test_n02_the_lowest_margin_is_from_0_to_100(s, key):
    c = s.app.test_client()
    sign_in(c, "owner")
    app = call(c, "init")["data"]["app"]
    for bad in ("100.01", "150", 500, "-5", "", "abc"):
        r = call(c, "save_app_settings", {key: bad})
        assert not r["ok"] and "lowest margin" in r["error"], (bad, r)
    assert call(c, "init")["data"]["app"][key] == app[key], "the limit stays"
    for good, kept in (("0", 0), ("12.5", 12.5), ("100", 100)):
        assert call(c, "save_app_settings", {key: good})["ok"]
        assert call(c, "init")["data"]["app"][key] == kept
    assert call(c, "save_app_settings", {"validity_days": 21})["ok"], "a screen that does not send the margin still saves"


def test_n02_an_admin_still_saves_when_a_wrong_margin_is_kept(s):
    st = s.trade.store()
    st.write_setting("app", {**(st.read_setting("app", {}) or {}), "appr_quote_margin_pct": 150, "min_margin_pct": 150})
    c = s.app.test_client()
    sign_in(c, "admin")
    assert call(c, "save_app_settings", {**call(c, "init")["data"]["app"], "validity_days": 21})["ok"]


@pytest.mark.parametrize("pct", ["0", "20"])
def test_analytics_shows_the_lowest_margin_that_is_set(s, pct):
    c = s.app.test_client()
    sign_in(c, "owner")
    assert call(c, "save_app_settings", dict.fromkeys(MARGINS, pct))["ok"]
    assert call(c, "analytics")["data"]["procurement"]["min_margin"] == pct == db.get_setting(s.con, "limits")["min_margin"]


# ------------------------------------------------------------------ N-03: the purpose of an expense that the Company pays
def test_n03_a_purpose_that_does_not_fit_is_named_with_its_limit(s):
    pid = s.project(job(s))["id"]
    f = {"dated": day(-1), "account": "4121", "line": "it", "payee": "Raju Transport", "bill_no": "12", "paid_by": "acct:2401"}
    room = 300 - len(" (Raju Transport, bill 12)")
    count = lambda: s.con.execute("SELECT COUNT(*) FROM moneys").fetchone()[0]  # noqa: E731
    was = count()
    with pytest.raises(Problem, match=f"Purpose is too long.*{room} characters"):
        expense.pay_now(s.con, s.who("accounts"), pid, {**f, "amount": "900", "note": "x" * (room + 1)})
    assert count() == was
    expense.pay_now(s.con, s.who("accounts"), pid, {**f, "amount": "900", "note": "x" * room})
    with pytest.raises(Problem, match="already"):
        expense.pay_now(s.con, s.who("accounts"), pid, {**f, "amount": "900", "note": "again"})
    expense.pay_now(s.con, s.who("accounts"), pid, {**f, "payee": "", "bill_no": "", "amount": "800", "note": "x" * 300})      # nothing is added, so all of it fits
    longest = {**f, "payee": "p" * 120, "bill_no": "b" * 60, "amount": "700"}
    with pytest.raises(Problem, match="the limit is 1[01][0-9] characters"):
        expense.pay_now(s.con, s.who("accounts"), pid, {**longest, "note": "x" * 300})
    expense.pay_now(s.con, s.who("accounts"), pid, {**longest, "note": "x" * 100})


# ------------------------------------------------------------------ N-04: a reversal dated in the next month
def test_n04_a_reversal_dated_later_leaves_last_months_tax_due_now(s):
    tds(s, OLD, 5000)
    e = tds(s, day(0), 10000)
    assert dues(s) == (5000, 10000)
    with db.tx(s.con):                                            # as a journal with a reversal in the next month does. A person cannot choose such a date (1.4.5, R-14)
        books._undo(s.con, s.who("owner"), e, (FIRST + timedelta(days=40)).isoformat(), "Entered twice")
    assert dues(s) == (5000, 0), "with a date limit on the reversal alone, last month's tax would move to the next month"
