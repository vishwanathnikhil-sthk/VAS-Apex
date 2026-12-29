# ruff: noqa: F811 - s is a fixture of test_trade.py
"""Subcontractor work orders, work measurement, RA bills, retention held and its release (1.2.0)."""
import os
import random
from decimal import Decimal

import pytest
from test_trade import CUST, PAY, VEND, day, job, line, lines_of, part, s, sums, total  # noqa: F401 - s is the fixture

from apex import bridge, db, subcon

from core.storage import StorageError  # noqa: E402, I001 - trade/ is on the path once apex is imported

SUBCON = {**VEND, "name": "Trial Fitters"}
HELD = 1403


def work(s, qty=10, rate="1000", pct="5", order=None, issue=True, **more):
    o = order or job(s)
    d = s.do("manager", "new_work_order", o["id"])
    d.update(vendor=dict(SUBCON), date=day(-15), delivery_date=day(20), retention_pct=pct, items=[part("Work"), {**line("fix", qty, rate=rate), "unit": "Sqm"}], **more)
    d = s.agree("vendor_po", s.do("manager", "save_vendor_doc", "vendor_po", d))
    if issue:
        s.do("manager", "set_vendor_status", "vendor_po", d["id"], "Issued", {})
    return s.trade.store().get_doc("purchase", d["id"])


def ra(s, wo, no, when=-5, **more):
    b = s.do("accounts", "new_vendor_bill", wo["id"])
    b.update(inv_no=no, inv_date=day(when), date=day(when), **more)
    b = s.do("accounts", "save_vendor_bill", b)
    return s.do("accounts", "set_vbill_status", b["id"], "Booked", "")


def row(s, b):
    return next(r for r in s.do("accounts", "list_vendor_bills")["rows"] if r["id"] == b["id"])


def test_the_whole_life_of_a_work_order(s):
    wo = work(s)
    assert s.con.execute("SELECT kind FROM pos WHERE ext = ?", (wo["id"],)).fetchone()[0] == "Work"
    assert s.con.execute("SELECT kind FROM vendors WHERE name = 'Trial Fitters'").fetchone()[0] == "Subcontractor"
    s.got(wo, 4, day(-8), "MB-1")
    b = ra(s, wo, "RA/1")                                              # filled in from the measurement: 4 of 10 at 1,000
    assert Decimal(b["taxable"]) == 4000 and Decimal(b["retention"]) == 200 and b["ra_no"] == 1 and not b["_match"]
    assert total(s, HELD) == -20000 and total(s, 4102) == 400000
    assert Decimal(b["_pay"]["balance"]) == 4000 + 720 - 200
    sums(s)
    s.pay(SUBCON, b, "4440", day(-3), "UTR1", tds="80")                # 194C on the value without GST
    assert Decimal(s.do("accounts", "get_vendor_bill", b["id"])["_pay"]["balance"]) == 0
    sums(s)
    s.do("accounts", "release_retention", b["id"], "150", day(-1), "First half")
    c = s.do("accounts", "get_vendor_bill", b["id"])
    assert Decimal(c["_pay"]["balance"]) == 150 and c["_pay"]["due_date"] == day(-1) and total(s, HELD) == -5000
    sums(s)
    s.do("accounts", "cancel_retention_release", b["id"])
    assert total(s, HELD) == -20000
    sums(s)
    s.do("accounts", "release_retention", b["id"], "200", day(-1), "")
    s.pay(SUBCON, b, "200", day(0), "UTR2")
    assert total(s, HELD) == 0 and sum(total(s, a) for a in PAY) == 0
    sums(s)
    with pytest.raises(StorageError, match="paid already"):
        s.do("accounts", "cancel_retention_release", b["id"])
    with pytest.raises(StorageError, match="up to the retention held"):
        s.do("accounts", "release_retention", b["id"], "1", day(0), "")


def test_the_second_ra_bill_takes_only_what_is_measured_since(s):
    wo = work(s)
    s.got(wo, 4, day(-8), "MB-1")
    ra(s, wo, "RA/1")
    s.got(wo, 3, day(-4), "MB-2")
    b = ra(s, wo, "RA/2", when=-3)
    assert Decimal(b["taxable"]) == 3000 and b["ra_no"] == 2
    b = s.do("accounts", "new_vendor_bill", wo["id"])
    assert Decimal(b["taxable"] or 0) == 0
    b.update(inv_no="RA/3", inv_date=day(-2), taxable="2000", gst="360")
    b = s.do("accounts", "save_vendor_bill", b)
    assert "Work measured" in b["_match"][0] and b["approval"]["state"] == "pending", "more than was measured needs approval"
    sums(s)


def test_retention_wrong_inputs(s):
    for pct in ("-1", "21"):
        with pytest.raises(StorageError, match="between 0% and 20%"):
            work(s, pct=pct)
    with pytest.raises(StorageError, match="type of work"):
        work(s, work_type="Magic")
    wo = work(s, pct="0")
    s.got(wo, 4, day(-8), "MB-1")
    with pytest.raises(StorageError, match="must be a number"):
        ra(s, wo, "RA/1", retention="abc")
    with pytest.raises(StorageError, match="cannot exceed"):
        ra(s, wo, "RA/1", retention="4001")
    b = ra(s, wo, "RA/1")
    assert Decimal(b["retention"]) == 0
    sums(s)
    wo = work(s)
    s.got(wo, 1, day(-8), "MB-1")
    b = ra(s, wo, "RA/9")
    for amt in ("0", "-5", "x", "50.01", ""):
        with pytest.raises(StorageError):
            s.do("accounts", "release_retention", b["id"], amt, day(0), "")
    for when in ("", "soon", day(3), day(-60)):
        with pytest.raises(StorageError):
            s.do("accounts", "release_retention", b["id"], "10", when, "")
    sums(s)


def test_a_bill_with_released_retention_is_not_cancelled_and_a_booked_one_keeps_it(s):
    wo = work(s)
    s.got(wo, 4, day(-8), "MB-1")
    b = ra(s, wo, "RA/1")
    d = s.do("accounts", "get_vendor_bill", b["id"])
    with pytest.raises(StorageError):
        s.do("accounts", "save_vendor_bill", {**d, "retention": "0"})
    s.do("accounts", "release_retention", b["id"], "10", day(0), "")
    d = s.do("accounts", "get_vendor_bill", b["id"])
    d = s.do("accounts", "save_vendor_bill", {**d, "retention_releases": [], "notes": "checked"})
    assert len(d["retention_releases"]) == 1, "only its own step changes the releases"
    with pytest.raises(StorageError, match="Cancel the release first"):
        s.do("owner", "set_vbill_status", b["id"], "Cancelled", "wrong bill")
    s.do("accounts", "cancel_retention_release", b["id"])
    s.do("owner", "set_vbill_status", b["id"], "Cancelled", "wrong bill")
    assert total(s, HELD) == 0
    sums(s)


def test_a_bill_for_material_never_holds_retention(s):
    po = s.vendor_po(VEND, job(s), [line("cam", 10, rate="500")], day(-15), day(-5))
    s.got(po, 10, day(-8), "DC-1")
    b = ra(s, po, "M/1", taxable="5000", gst="900", retention="500", retention_releases=[{"amount": "5"}])
    assert "retention" not in b and Decimal(b["_pay"]["balance"]) == 5900
    sums(s)


def test_debit_note_beyond_what_is_payable_waits_for_the_retention(s):
    wo = work(s)
    s.got(wo, 4, day(-8), "MB-1")
    b = ra(s, wo, "RA/1")
    n = s.do("accounts", "new_debit_note", b["id"])
    n.update(date=day(-1), reason="Short supply")
    n["items"] = [{**(n["items"][0] if n["items"] else {}), "type": "item", "desc": "Rework", "qty": "1", "rate": "3900", "gst_pct": "18"}]
    n = s.do("accounts", "save_debit_note", n)
    with pytest.raises(StorageError, match="Release the retention first"):
        s.do("accounts", "issue_debit_note", n["id"])
    s.do("accounts", "release_retention", b["id"], "200", day(-1), "")
    s.do("accounts", "issue_debit_note", n["id"])
    sums(s)


def test_the_work_of_a_sales_order_fills_a_work_order_once(s):
    o = job(s, [part("All"), {**line("cam", 10), "inst_rate": "500"}, line("fix", 2)])
    ids = [x["line_id"] for x in lines_of(o)]
    d = s.do("manager", "new_work_order", o["id"])
    it = lines_of(d)
    assert [(x.get("for_line"), x.get("so_line")) for x in it] == [(ids[0], None), (None, ids[1])], it
    d.update(vendor=dict(SUBCON), date=day(-3), delivery_date=day(9))
    for x in it:
        x["rate"] = "100"
    s.agree("vendor_po", s.do("manager", "save_vendor_doc", "vendor_po", d))
    assert not lines_of(s.do("manager", "new_work_order", o["id"])), "nothing is left to give"
    left = s.do("manager", "order_lines_for_purchase", o["id"])["rows"]
    assert Decimal(left[0]["to_buy"]) == 10, "the material itself is still to be bought"


def test_the_papers_say_work_order_and_work_measurement(s, monkeypatch):
    from pypdf import PdfReader
    words = lambda p: " ".join(x.extract_text() for x in PdfReader(p).pages).upper()  # noqa: E731
    wo = work(s)
    t = words(s.do("manager", "export_vendor_po_pdf", wo["id"], False)["path"])
    assert "WORK ORDER" in t and "RETENTION: 5%" in t and "PURCHASE ORDER" not in t
    g = s.got(wo, 4, day(-8), "MB-1")
    t = words(s.do("manager", "export_grn_pdf", g["id"], False)["path"])
    assert "WORK MEASUREMENT" in t and "GOODS RECEIVED" not in t


def test_the_upgrade_leaves_what_is_posted(s):
    po = s.vendor_po(VEND, job(s), [line("cam", 10, rate="500")], day(-15), day(-5))
    s.got(po, 10, day(-8), "DC-1")
    s.vendor_bill(po, "M/1", day(-6), "5000", "900")
    n = s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    s.con.execute("UPDATE mirror SET ver = ''")
    s.con.commit()
    assert s.app.config["BRIDGE"].all() == "" and s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == n
    assert not bridge.waiting(s.con)
    assert CUST


@pytest.mark.parametrize("seed", range(int(os.environ.get("APEX_SEEDS", 4))))
def test_random_work_orders_agree_with_the_accounts(s, seed):
    """Any order of measuring, billing, paying, releasing, debiting and cancelling: the accounts agree with the documents to the paisa."""
    rnd = random.Random(seed)
    wos = [work(s, qty=20, rate=f"{rnd.randint(100, 99999) / 100:.2f}", pct=rnd.choice(["0", "5", "7.5", "10"])) for _ in range(2)]
    bills, refused, done = [], 0, {}
    for n in range(int(os.environ.get("APEX_STEPS", 25))):
        step, wo = rnd.choice(["measure", "bill", "bill", "pay", "pay", "release", "release", "unrelease", "debit", "cancel", "advance"]), rnd.choice(wos)
        try:
            if step == "measure":
                s.got(wo, f"{rnd.randint(1, 900) / 100:.2f}", day(-10), f"M{n}")
            elif step == "bill":
                bills.append(ra(s, wo, f"R{n}", when=rnd.randint(-9, -4)))
            elif step == "advance":
                s.pay(SUBCON, None, f"{rnd.randint(100, 90000) / 100:.2f}", day(-3), f"A{n}")
            elif bills:
                b = s.do("accounts", "get_vendor_bill", rnd.choice(bills)["id"])
                left, held = Decimal((b.get("_pay") or {}).get("balance") or 0), Decimal((b.get("_work") or {}).get("held") or 0)
                if step == "pay" and left:
                    amt = left if rnd.random() < .5 else (left * rnd.randint(1, 100) / 100).quantize(Decimal("0.01"))
                    s.pay(SUBCON, b, f"{amt}", day(-2), f"P{n}")
                elif step == "release":
                    s.do("accounts", "release_retention", b["id"], f"{held if rnd.random() < .5 else (held * rnd.randint(1, 110) / 100).quantize(Decimal('0.01'))}", day(-rnd.randint(0, 3)), "")
                elif step == "unrelease":
                    s.do("accounts", "cancel_retention_release", b["id"])
                elif step == "cancel":
                    s.do("owner", "set_vbill_status", b["id"], "Cancelled", "wrong bill")
                elif step == "debit":
                    d = s.do("accounts", "new_debit_note", b["id"])
                    d.update(date=day(-1), reason="Short supply", items=[{"type": "item", "desc": "Rework", "qty": "1", "rate": f"{rnd.randint(100, 300000) / 100:.2f}", "gst_pct": "18"}])
                    s.do("accounts", "issue_debit_note", s.do("accounts", "save_debit_note", d)["id"])
            done[step] = done.get(step, 0) + 1
        except (StorageError, AssertionError) as e:
            assert "Traceback" not in str(e)
            refused += 1
        sums(s)
    rows = subcon.work_orders(s.con)
    assert sum(r["held"] for r in rows) == -total(s, HELD) and sum(r["payable"] for r in rows) == -sum(total(s, a) for a in PAY), (seed, done, refused)


def test_retention_of_a_closed_month_is_released_in_an_open_one(s):
    wo = work(s)
    s.got(wo, 4, day(-10), "MB-1")
    b = ra(s, wo, "RA/1", when=-40)
    s.app.config["TRADE"].store().write_setting("v43", {**(s.trade.store().read_setting("v43", {}) or {}), "period": {"lock_upto": day(-30)}})
    s.trade.store().write_setting("period", {"lock_upto": day(-30)})
    with db.tx(s.con):
        db.put_setting(s.con, s.who("owner"), "books", {"locked_to": day(-30)})
    with pytest.raises(StorageError, match="closed"):
        s.do("accounts", "release_retention", b["id"], "50", day(-35), "")
    s.do("accounts", "release_retention", b["id"], "50", day(-1), "")
    assert total(s, HELD) == -15000
    sums(s)


def test_a_new_bill_cannot_bring_its_own_release(s):
    wo = work(s)
    s.got(wo, 4, day(-8), "MB-1")
    b = ra(s, wo, "RA/1", retention_releases=[{"date": day(-1), "amount": "200"}], ra_no=9)
    assert not b.get("retention_releases") and b["ra_no"] == 1 and total(s, HELD) == -20000
    sums(s)


def test_two_drafts_are_numbered_as_they_are_booked(s):
    wo = work(s)
    s.got(wo, 4, day(-8), "MB-1")
    d = []
    for no, amt in (("A", "1000"), ("B", "3000")):
        b = s.do("accounts", "new_vendor_bill", wo["id"])
        b.update(inv_no=no, inv_date=day(-5), date=day(-5), taxable=amt, gst="0")
        d.append(s.do("accounts", "save_vendor_bill", b)["id"])
    got = [s.do("accounts", "set_vbill_status", i, "Booked", "") for i in reversed(d)]
    assert [(b["inv_no"], b["ra_no"], b["retention"]) for b in got] == [("B", 1, "150.00"), ("A", 2, "50.00")]
    sums(s)
