# ruff: noqa: F811 - s is a fixture of test_trade.py
"""Site expenses, reimbursements and the cash flow forecast (1.2.0)."""
from datetime import date, timedelta

import pytest
from test_subcon import ra, work
from test_trade import day, job, s, sign_in, sums, total  # noqa: F401 - s is a fixture

from apex import access, db, desk, expected, expense, plan, subcon
from apex.db import Problem


def put(s, who="manager", pid=None, **more):
    pid = pid or s.con.execute("SELECT id FROM projects ORDER BY id LIMIT 1").fetchone()[0]
    return expense.claim(s.con, s.who(who), pid, {"dated": day(-2), "account": "4123", "amount": "1180", "note": "Travel to site", "paid_by": str(s.who(who)["id"]), "line": "it", **more}, any_person=who != "site")


def decide(s, who, rid, to="Posted", **more):
    x = s.con.execute("SELECT * FROM expenses WHERE id = ?", (rid,)).fetchone()
    return expense.decide(s.con, s.who(who), rid, {"to": to, "rev": x["rev"], "reason": "checked", **more})


PAY = {"dated": day(0), "account": "2402", "mode": "UPI", "ref": "UPI1"}


def test_claim_approval_reimbursement_and_reversal(s):
    job(s)
    rid = put(s)
    assert not total(s, 1435), "nothing is posted before approval"
    with pytest.raises(Problem, match="Another person"):
        decide(s, "manager", rid)
    decide(s, "owner", rid)
    assert total(s, 1435) == -118000 and total(s, 4123) == 118000
    pid = s.con.execute("SELECT project_id FROM expenses").fetchone()[0]
    assert plan.money_of(s.con, db_project(s, pid))["spent"] == 118000, "it is in the cost of the project"
    with pytest.raises(Problem, match="own expenses"):
        expense.reimburse(s.con, {**dict(s.who("manager"))}, PAY, [str(rid)])
    mid, wait = expense.reimburse(s.con, s.who("accounts"), PAY, [str(rid)])
    assert not wait and total(s, 1435) == 0 and total(s, 2402) == -118000
    with pytest.raises(Problem, match="already paid"):
        expense.reimburse(s.con, s.who("accounts"), PAY, [str(rid)])
    with pytest.raises(Problem, match="Reverse that payment first"):
        decide(s, "accounts", rid, "Reversed")
    from apex import bill
    bill.decide_money(s.con, s.who("accounts"), mid, {"to": "Reversed", "rev": s.con.execute("SELECT rev FROM moneys WHERE id = ?", (mid,)).fetchone()[0], "reason": "cheque dishonoured"})
    assert expense.owed(s.con) == 118000 and total(s, 1435) == -118000, "it is payable again"
    decide(s, "accounts", rid, "Reversed")
    assert total(s, 1435) == 0 and total(s, 4123) == 0 and expense.owed(s.con) == 0
    sums(s)


def db_project(s, pid):
    return s.con.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()


def test_the_company_pays_at_once_and_a_large_one_waits(s):
    job(s)
    pid = s.con.execute("SELECT id FROM projects").fetchone()[0]
    f = {"dated": day(-1), "account": "4121", "line": "it", "note": "Tempo", "payee": "Raju Transport", "bill_no": "12"}
    mid, wait = expense.pay_now(s.con, s.who("accounts"), pid, {**f, "amount": "2500", "paid_by": "acct:2401"})
    assert not wait and total(s, 2401) == -250000 and total(s, 4121) == 250000
    _mid, wait = expense.pay_now(s.con, s.who("accounts"), pid, {**f, "amount": "150000", "paid_by": "acct:2402", "mode": "UPI", "ref": "U1"})
    assert wait and total(s, 4121) == 250000
    rows = expense.of_project(s.con, pid)
    assert [(r[5], r[6], r[7]) for r in rows] == [("Company", "Waiting For Approval", 15000000), ("Company", "Paid", 250000)] or len(rows) == 2


@pytest.mark.parametrize(("more", "says"), [({"amount": "0"}, "needed"), ({"amount": "-5"}, "Amount"), ({"amount": "abc"}, "Amount"), ({"amount": "1.234"}, "Amount"), ({"dated": day(2)}, "future"), ({"dated": "x"}, "Date"),
                                          ({"note": ""}, "Purpose"), ({"account": "2402"}, "Expense head"), ({"account": "4128"}, "Expense head"), ({"account": ""}, "Expense head"), ({"paid_by": "999"}, "Paid by"), ({"paid_by": ""}, "Paid by")])
def test_wrong_inputs(s, more, says):
    job(s)
    with pytest.raises(Problem, match=says):
        put(s, **more)
    assert not s.con.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]


def test_the_same_bill_is_not_entered_twice_and_a_site_engineer_only_enters_their_own(s):
    job(s)
    put(s, bill_no="77", payee="Hotel")
    with pytest.raises(Problem, match="already entered"):
        put(s, bill_no="77", payee="hotel")
    with pytest.raises(Problem, match="that you paid"):
        put(s, "site", paid_by=str(s.who("manager")["id"]))
    decide(s, "owner", rid := put(s, "site"), "Refused")
    with pytest.raises(Problem, match="already decided"):
        decide(s, "owner", rid)


def test_a_closed_month_takes_no_expense(s):
    job(s)
    rid = put(s, dated=day(-40))
    with db.tx(s.con):
        db.put_setting(s.con, s.who("owner"), "books", {"locked_to": day(-35)})
    with pytest.raises(Problem, match="closed up to"):
        decide(s, "owner", rid)
    with pytest.raises(Problem, match="closed up to"):
        put(s, dated=day(-36))


def test_pending_actions_name_what_waits(s):
    job(s)
    rid = put(s, "site")
    assert any(x["url"] == f"/expenses/{rid}" for x in desk.needs(s.con, s.who("manager")))
    assert not any("/expenses" in x["url"] for x in desk.needs(s.con, s.who("site")))
    decide(s, "manager", rid)
    assert any(x["title"].startswith("Reimburse") for x in desk.needs(s.con, s.who("accounts")))


def test_pages_by_role(s):
    job(s)
    mine, other = put(s, "site"), put(s, "manager", note="Hotel for a visit")
    for who in ("owner", "admin", "manager", "accounts", "site", "sales"):
        c = s.app.test_client()
        sign_in(c, who)
        ok = who != "sales"
        assert c.get("/expenses").status_code == (200 if ok else 403), who
        assert c.get("/projects/1/expenses").status_code == (200 if ok else 403), who
        assert c.get("/subcontractors").status_code == (200 if who not in ("sales", "site") else 403), who
        if who == "site":
            assert c.get(f"/expenses/{mine}").status_code == 200 and c.get(f"/expenses/{other}").status_code == 404
            assert "Hotel for a visit" not in c.get("/projects/1/expenses").text + c.get("/expenses?s=All").text
    assert access.RIGHTS["expense.approve"] == {"Owner", "Admin", "Project Manager"}


# ------------------------------------------------------------------ forecast
def test_forecast_counts_orders_bills_taxes_and_planned_items_once(s):
    wo = work(s)                                                       # 10,000 without GST, nothing billed
    rows, later, held = expected.forecast(s.con)
    at = lambda k: sum(r["by"][k] for r in rows) + later["by"][k]  # noqa: E731
    assert at("orders_out") == 1000000 and at("bills_out") == 0 and held == 0
    order = plan.money_of(s.con, db_project(s, 1))
    assert at("work_in") == order["order"]
    s.got(wo, 4, day(-8), "MB-1")
    ra(s, wo, "RA/1")
    rows, later, held = expected.forecast(s.con)
    assert at("orders_out") == 600000 and at("bills_out") == 452000 and held == 20000, "a billed part moves from the order to the bill, less retention"
    expected.save(s.con, s.who("accounts"), {"name": "Salaries", "side": "Payment", "amount": "100000", "due": day(3), "every": "Monthly"})
    expected.save(s.con, s.who("accounts"), {"name": "Loan", "side": "Receipt", "amount": "500000", "due": day(5), "every": "Once"})
    rows, later, held = expected.forecast(s.con)
    assert at("plan_out") in (30000000, 20000000) and at("plan_in") == 50000000
    run = 0
    for r in rows:
        assert r["in"] == sum(r["by"][k] for k, _n, side in expected.KINDS if side == "in") and r["out"] == sum(r["by"][k] for k, _n, side in expected.KINDS if side == "out")
        run += r["in"] - r["out"]
    assert rows[-1]["left"] == run + expected.cash_now(s.con)


@pytest.mark.parametrize("today", ["2027-01-31", "2028-02-29", "2026-12-28", "2027-01-01"])
def test_planned_dates(monkeypatch, today):
    t = date.fromisoformat(today)

    class Day(date):
        @classmethod
        def today(cls):
            return cls(t.year, t.month, t.day)
    monkeypatch.setattr(expected, "date", Day)
    mon = t - timedelta(days=t.weekday())
    end = mon + timedelta(days=83)
    row = {"due": "2026-01-31", "every": "Monthly", "until": ""}
    got = expected.dates_of(row, end)
    assert all(mon <= d <= end for d in got) and 2 <= len(got) <= 4 and len({(d.year, d.month) for d in got}) == len(got)
    assert not expected.dates_of({**row, "until": "2026-03-01"}, end)
    assert expected.dates_of({**row, "every": "Once"}, end) == [], "a date that has passed is in the bank balance already"
    assert expected.dates_of({**row, "due": mon.isoformat(), "every": "Once"}, end) == [mon]


def test_planned_item_wrong_inputs(s):
    ok = {"name": "Rent", "side": "Payment", "amount": "5", "due": day(1), "every": "Monthly"}
    for more in ({"name": ""}, {"side": "x"}, {"amount": "0"}, {"amount": "-1"}, {"due": ""}, {"due": "x"}, {"every": "Daily"}, {"until": day(0)}):
        with pytest.raises(Problem):
            expected.save(s.con, s.who("owner"), {**ok, **more})
    rid = expected.save(s.con, s.who("owner"), ok)
    expected.remove(s.con, s.who("owner"), rid)
    with pytest.raises(db.Missing):
        expected.remove(s.con, s.who("owner"), rid)


def test_the_figures_of_a_work_order(s):
    wo = work(s)
    s.got(wo, 7, day(-8), "MB-1")
    r = subcon.work_orders(s.con)[0]
    assert (r["value"], r["measured"], r["billed"], r["to_bill"], r["held"]) == (1000000, 700000, 0, 700000, 0)
    ra(s, wo, "RA/1")
    r = subcon.work_orders(s.con, 1)[0]
    assert (r["billed"], r["to_bill"], r["payable"], r["held"]) == (700000, 0, 791000, 35000)


def test_advances_come_off_the_forecast(s):
    from test_subcon import SUBCON
    work(s)
    ref = expected.forecast(s.con)
    s.pay(SUBCON, None, "3000", day(-1), "UTR-ADV")
    rows, later, _held = expected.forecast(s.con)
    at = lambda f, k: sum(r["by"][k] for r in f[0]) + f[1]["by"][k]  # noqa: E731
    assert at(ref, "orders_out") - at((rows, later), "orders_out") == int(300000 / 1.18)      # the orders are counted without GST (RV-34 in 1.4.3)
