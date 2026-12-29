# ruff: noqa: F811 - s is a fixture of test_trade.py
"""What the Owner decided after the review of 1.2.0: measured work that is billed is not cancelled before its RA bill."""
from test_review_money import ask
from test_subcon import SUBCON, ra, work
from test_trade import day, job, line, s, sums  # noqa: F401 - s is a fixture

from apex import subcon


def cancel(s, g, who="owner"):
    return ask(s, who, "cancel_grn", g["id"], "Wrong count")


def test_a_billed_measurement_is_cancelled_after_its_ra_bill(s):
    wo = work(s)
    a = s.got(wo, 4, day(-8), "MB-1")
    b = ra(s, wo, "RA/1")
    for who in ("owner", "admin"):
        r = cancel(s, a, who)
        assert not r["ok"] and "already billed" in r["error"] and b["doc_no"] in r["error"], r
    assert s.do("manager", "get_grn", a["id"])["status"] == "Recorded"
    s.do("accounts", "set_vbill_status", b["id"], "Disputed", "Rate difference")
    assert not cancel(s, a)["ok"], "a disputed bill is still a bill"
    s.do("owner", "set_vbill_status", b["id"], "Cancelled", "Wrong measurement")
    assert cancel(s, a)["data"]["status"] == "Cancelled"
    assert subcon.work_orders(s.con)[0]["measured"] == 0
    sums(s)


def test_work_that_is_not_billed_is_cancelled_as_before(s):
    wo = work(s)
    a = s.got(wo, 4, day(-8), "MB-1")
    d = s.do("accounts", "new_vendor_bill", wo["id"])
    s.do("accounts", "save_vendor_bill", {**d, "inv_no": "D/1", "inv_date": day(-5)})      # a draft does not count: it is matched again when it is booked
    assert cancel(s, a)["ok"]
    a = s.got(wo, 4, day(-8), "MB-1")
    ra(s, wo, "RA/1")
    later = s.got(wo, 2, day(-3), "MB-2")
    assert cancel(s, later)["ok"] and not cancel(s, a)["ok"]


def test_a_goods_received_note_of_material_is_cancelled_as_before(s):
    po = s.vendor_po(SUBCON, job(s), [line("cam", 10, rate="500")], day(-15), day(-5))
    g = s.got(po, 10, day(-8), "DC-1")
    s.vendor_bill(po, "M/1", day(-6), "5000", "900")
    assert cancel(s, g)["ok"]


def test_a_rounded_bill_does_not_hold_another_measurement(s):
    wo = work(s, qty="6", rate="333.30")
    s.got(wo, 3, day(-8), "MB-1")
    ra(s, wo, "RA/1", taxable="1000")                                       # measured work is worth 999.90
    assert cancel(s, s.got(wo, 1, day(-3), "MB-2"))["ok"]
