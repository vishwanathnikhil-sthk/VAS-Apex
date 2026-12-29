# ruff: noqa: F811 - s is a fixture of test_trade.py
"""The accounts against Indian rules: chart of accounts, TDS, reverse charge, ITC, and the year-end papers."""
import itertools
import random
import re
from datetime import date

import pytest
from test_trade import CUST, VEND, day, full, job, s, sign_in, sums, total  # noqa: F401 - s and full are fixtures

from apex import books, db, tax
from apex.practice import lines_of


def vendor(s, **f):
    r = s.con.execute("SELECT * FROM vendors WHERE name = ?", (f.pop("name", VEND["name"]),)).fetchone()
    tax.save_vendor(s.con, s.who("accounts"), r["id"], {"kind": "Vendor", "pay_days": "30", "rev": r["rev"], **f})
    return s.con.execute("SELECT * FROM vendors WHERE id = ?", (r["id"],)).fetchone()


def make(s, **f):
    s.do("manager", "save_master", "vendor", VEND)
    return vendor(s, **f)


def expense(s, no, dated, taxable, gst=0, **more):
    return s.vendor_bill(None, no, dated, taxable, gst, vendor=dict(VEND), cost_account="4101", sline="in", **more)


def test_chart_is_whole(s):
    rows = s.con.execute("SELECT * FROM accounts").fetchall()
    heads = {h for _, blocks in books.SHEET for _, hs in blocks for h in hs}
    assert {r["head"] for r in rows if r["grp"] == "Balance sheet"} <= heads, "every balance sheet account has a place"
    assert {r["head"] for r in rows if r["grp"] != "Balance sheet"} == {n for n, x in tax.PROFIT if x}, "and every other one in the statement of profit and loss"
    assert len({r["code"] for r in rows}) == len({r["name"] for r in rows}) == len(rows) == 187
    kind = {"Balance sheet": {"Asset", "Liability", "Equity"}, "Revenue": {"Income"}, "Other income": {"Income"}}
    assert all(r["type"] in kind.get(r["grp"], {"Expense"}) for r in rows)
    assert {a for a in books.TDS_KINDS.values()} <= {r["code"] for r in rows}
    assert set(tax.TDS) == set(books.TDS_KINDS)
    assert {r["code"]: r["head"] for r in rows}[2121] == "Other Non-Current Assets"


@pytest.mark.parametrize(("kind", "rows", "want"), [
    ("Contractors", [("2026-05-01", 30000)], 0), ("Contractors", [("2026-05-01", 30001)], 30001), ("Contractors", [("2026-05-01", 25000)] * 4, 0), ("Contractors", [("2026-05-01", 25001)] * 4, 100004),
    ("Contractors", [("2026-05-01", 40000), ("2026-06-01", 20000)], 40000), ("Professional fees", [("2026-05-01", 50000)], 0), ("Professional fees", [("2026-05-01", 50001)], 50001),
    ("Rent", [("2026-05-01", 50000), ("2026-06-01", 50000)], 0), ("Rent", [("2026-05-01", 30000), ("2026-05-20", 30000), ("2026-06-01", 30000)], 60000), ("Goods", [("2026-05-01", 5100000)], 100000), ("Directors' fees", [("2026-05-01", 1)], 1),
    ("Commission", [("2026-05-01", 20000)], 0), ("Interest", [("2026-05-01", 10001)], 10001)])
def test_tds_limits(kind, rows, want):
    assert tax.tds_base([(d, v * 100) for d, v in rows], kind) == want * 100


def test_tds_is_set_aside_at_month_end_and_settled_by_the_payment(s):
    v = make(s, kind="Subcontractor", tds_kind="Contractors", tds_pct="2")
    b = expense(s, "A1", day(-3), 200000)
    t = tax.tds_of(s.con, v, books.today())
    assert (t["due"], t["cut"], t["short"]) == (400000, 0, 400000)
    rows = tax.tds_month_end(s.con, books.today())
    assert sum(x["amount"] for r in rows for x in r["lines"]) == 0 and rows[0]["amount"] == 400000
    s.pay(VEND, b, 196000, day(-1), "U1", tds="4000")
    assert tax.tds_of(s.con, v, books.today())["short"] == 0 and not tax.tds_month_end(s.con, books.today())
    assert total(s, 1421) == -400000 and total(s, 1304) == 0


def test_advance_counts_for_tds(s):
    v = make(s, tds_kind="Contractors", tds_pct="1")
    s.pay(VEND, None, 150000, day(-1), "U2")
    assert tax.tds_of(s.con, v, books.today())["short"] == 150000


def test_class_moves_open_bills(s):
    make(s)
    b = expense(s, "B1", day(-60), 50000)
    assert total(s, 1302) == -5000000
    vendor(s, msme="Micro")
    assert (total(s, 1301), total(s, 1302)) == (-5000000, 0)
    late = tax.small_late(s.con, books.today())
    assert len(late) == 1 and late[0]["v"] == 5000000 and late[0]["late"] >= 15
    got = tax.ageing(s.con, "vendors", books.today())
    assert sum(got["Micro and small"]) == 5000000 and not sum(got["Others"])
    s.pay(VEND, b, 50000, day(0), "U3")
    assert total(s, 1301) == total(s, 1302) == 0
    with pytest.raises(db.Problem):
        vendor(s, msme="Micro", pay_days="60")
    sums(s)


@pytest.mark.parametrize("seed", range(4))
def test_random_vendor_work_stays_under_the_right_heading(s, seed):
    """Bills, payments, cancelled papers and changed classes in any order. What is owed is right, and nothing is left under the old heading."""
    rnd = random.Random(seed)
    make(s, tds_kind="Contractors", tds_pct="2", kind="Subcontractor")
    bills, pays, owed, small, sub = [], [], 0, "", "Subcontractor"
    for n in range(22):
        step = rnd.choice(("bill", "bill", "pay", "class", "cancel_pay", "cancel_bill"))
        if step == "bill":
            v = rnd.randint(1, 90) * 1000
            bills.append([expense(s, f"R{n}", day(-rnd.randint(1, 9)), v, v * 18 // 100), v * 118 // 100])
            owed += v * 118 // 100
        elif step == "pay" and any(b[1] for b in bills):
            b = rnd.choice([b for b in bills if b[1]])
            v, cut = max(1, b[1] // rnd.choice((1, 2))), 0
            if v > 500:
                cut = 100
            p = s.pay(VEND, b[0], v - cut, day(0), f"P{n}", tds=str(cut))
            pays.append((p, b, v))
            b[1] -= v
            owed -= v
        elif step == "class":
            small, sub = rnd.choice(("", "Micro", "Small", "Medium")), rnd.choice(("Vendor", "Subcontractor"))
            vendor(s, msme=small, kind=sub, tds_kind="Contractors", tds_pct="2")
        elif step == "cancel_pay" and pays:
            p, b, v = pays.pop(rnd.randrange(len(pays)))
            s.do("owner", "set_vpay_status", p["id"], "Cancelled", "Returned")
            b[1] += v
            owed += v
        elif step == "cancel_bill":
            free = [b for b in bills if b[1] and not any(x[1] is b for x in pays)]
            if free:
                b = free[0]
                s.do("owner", "set_vbill_status", b[0]["id"], "Cancelled", "Wrong")
                owed -= b[1]
                bills.remove(b)
        right = {("Vendor", True): 1301, ("Vendor", False): 1302, ("Subcontractor", True): 1303, ("Subcontractor", False): 1304}[(sub, small in ("Micro", "Small"))]
        got = {a: -total(s, a) for a in books.PAYABLES}
        assert got == {a: owed * 100 if a == right else 0 for a in books.PAYABLES}, (seed, n, step)
        assert sum(x["amount"] for r in tax.tds_month_end(s.con, books.today()) for x in r["lines"]) == 0
    sums(s)
    assert not s.con.execute("SELECT number, problem FROM mirror WHERE problem <> ''").fetchall()


def test_reverse_charge(s):
    make(s, rcm_pct="5")
    b = expense(s, "GTA1", day(-3), 20000)
    assert [total(s, a) for a in (1414, 1415, 1416, 2523, 2524)] == [-50000, -50000, 0, 50000, 50000] and total(s, 1302) == -2000000
    r = books.gst_report(s.con, day(-5), day(0))
    assert r["rcm"] == [2000000, 50000, 50000, 0] and r["credit"] == [0, 0, 0]
    s.do("owner", "set_vbill_status", b["id"], "Cancelled", "Wrong")
    assert [total(s, a) for a in (1414, 2511, 2523, 1302)] == [0, 0, 0, 0]


def least_cash(due, credit):
    """The smallest cash any legal use of the credit leaves, by trying every split of the IGST credit."""
    left = max(0, credit[2] - due[2])
    over = max(0, due[2] - credit[2])
    best = None
    for x in range(0, min(left, due[0]) + 1):
        y = min(left - x, due[1])
        if x + y < min(left, due[0] + due[1]):
            continue
        c, d = due[0] - x, due[1] - y
        spare = max(0, credit[0] - c) + max(0, credit[1] - d)
        cash = max(0, c - credit[0]) + max(0, d - credit[1]) + max(0, over - spare)
        best = cash if best is None else min(best, cash)
    return best


def test_gst_credit_is_used_in_the_legal_order_and_leaves_least_cash():
    rnd = random.Random(7)
    for _ in range(3000):
        due, credit = ([rnd.choice((0, rnd.randint(0, 40))) for _ in range(3)] for _ in range(2))
        used = tax.set_off(due, credit)
        by_tax, by_credit = [sum(n for _, t, n in used if t == i) for i in range(3)], [sum(n for c, _, n in used if c == i) for i in range(3)]
        assert all(a <= b for a, b in itertools.chain(zip(by_tax, due, strict=True), zip(by_credit, credit, strict=True)))
        assert not any({c, t} == {0, 1} for c, t, _ in used), "CGST credit never goes on SGST, nor the other way"
        if any(c != 2 for c, _, _ in used):
            assert by_credit[2] == min(credit[2], sum(due)) or by_credit[2] == credit[2], "IGST credit is used up first"
        assert sum(due) - sum(by_tax) == least_cash(due, credit), (due, credit)


def test_credit_is_posted_once(s):
    o = job(s)
    s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 4}, day(-40)))
    last = (date.today().replace(day=1) - books.timedelta(days=1)).isoformat()
    books.post(s.con, s.who("accounts"), "journal", None, last, "Credit", [books.ln(2511, "hq", 10000), books.ln(2512, "hq", 10000), books.ln(2901, "hq", -20000)])
    s.con.commit()
    if total(s, 1411):
        tax.post_set_off(s.con, s.who("accounts"), {"upto": last})
        assert total(s, 2511) == 0
        with pytest.raises(db.Problem):
            tax.post_set_off(s.con, s.who("accounts"), {"upto": last})


def test_statement_agrees_with_the_results(s):
    o = job(s)
    s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 4}, day(-8)))
    make(s)
    expense(s, "C1", day(-3), 9000)
    a, b = books.year_start(books.today()), books.today()
    got = {n: v for n, v, _ in tax.profit_statement(s.con, a, b)}
    want = {r["name"]: r["total"] for r in books.results(s.con, a, b)}
    assert got["Profit before tax"] == want["Profit before tax"] and got["Profit for the period"] == want["Profit after tax"]
    sheet = books.balance_sheet(s.con, b)
    assert sheet[0][2] == sheet[1][2]


def test_pages(full):
    c = full.app.test_client()
    t = sign_in(c, "accounts")
    page = c.get("/accounts/vendors").text
    assert "Model Fixing Works" in page and "Contractors, 2%" in page
    r = full.con.execute("SELECT * FROM vendors WHERE name = 'Specimen Boards and Ply'").fetchone()
    csrf = re.search(r'name="csrf" value="([^"]+)"', page)[1]
    form = {"csrf": csrf, "vid": r["id"], "rev": r["rev"], "kind": "Vendor", "msme": "Small", "pay_days": "45", "tds_kind": "Rent", "tds_pct": "10", "rcm_pct": ""}
    assert c.post("/accounts/vendors", data={**form, "pay_days": "46"}).status_code == 400
    assert c.post("/accounts/vendors", data={**form, "vid": "x"}).status_code in (400, 404)
    assert c.post("/accounts/vendors", data=form).status_code == 302
    assert "was changed by another user" in c.post("/accounts/vendors", data=form).text
    assert c.get("/accounts/tds-now?vendor=Model Fixing Works").get_json()["kind"] == "Contractors"
    assert c.get("/accounts/tds-now?vendor=Nobody").get_json() == {"known": False}
    assert "Statement of profit and loss" in c.get("/accounts").text
    assert "ageing for the year-end accounts" in c.get("/accounts/ages").text
    last = date.today().replace(day=1) - books.timedelta(days=1)
    assert "ITC set off against GST liability" in c.get(f"/accounts/gst?from={last.replace(day=1)}&to={last}").text
    for u in ("/accounts", "/accounts/ages", "/accounts/gst"):
        assert c.get(u + "?as=xlsx").status_code == 200
    m = full.app.test_client()
    sign_in(m, "site")
    assert m.get("/accounts/vendors").status_code == 403 and m.get("/accounts/tds-now?vendor=x").status_code == 403
    assert t
