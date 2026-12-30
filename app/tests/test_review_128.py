# ruff: noqa: F811 - s and office are fixtures of other files
"""The faults found in the review of the finished Windows program of 1.2.7."""
import ssl

import pytest
from test_link import office  # noqa: F401 - a fixture
from test_trade import CUST, day, job, lines_of, s  # noqa: F401 - s is a fixture
from werkzeug.datastructures import MultiDict

from apex import bill, db, expected, link, plan


def to_come(s):
    rows, later, _held = expected.forecast(s.con)
    return sum(r["by"]["work_in"] for r in [*rows, later])


def measure_half(s, pid):
    f = MultiDict([("day", day(0))])
    for o in plan.order_lines(s.con, pid):
        f.update({"order_line_id": o["id"], "qty": str(o["qty_d"] / 2), "place": ""})
    plan.measure(s.con, s.who("site"), pid, f)


# ------------------------------------------------------------------ an advance in the forecast
@pytest.mark.parametrize("advance", [0, 20000, 90000, 274500])
def test_measuring_work_does_not_bring_an_advance_back(s, advance):
    o = job(s)
    p = s.project(o)
    if advance:
        s.receipt(CUST, advance, day(-18), "M1", o, advance="mobilisation")
    held = sum(bill.advance_held(s.con, p["id"]).values())
    assert (held > 0) == (advance > 0)
    want = max(0, p["value"] - int(held / 1.18))      # the work is counted without GST, which the advance holds (RV-34 in 1.4.3)
    assert 0 <= want - to_come(s) < 100, "before the work"
    for part in ("half", "all"):
        measure_half(s, p["id"])
        assert 0 <= want - to_come(s) < 100, f"{part} of it measured, nothing billed"


def test_an_advance_beside_a_bill(s):
    o = job(s)
    p, a = s.project(o), lines_of(o)[0]
    s.receipt(CUST, 90000, day(-18), "M1", o, advance="mobilisation")
    s.issue(s.bill("invoice", o, {a["line_id"]: 1}, day(-2)))
    measured = to_come(s)
    held, billed = sum(bill.advance_held(s.con, p["id"]).values()), plan.billed_work(s.con)[p["id"]]
    assert billed > 0 and 0 <= max(0, p["value"] - billed - int(held / 1.18)) - measured < 100


# ------------------------------------------------------------------ a PC that is refused
def refusal(office, who, key):
    with pytest.raises(ssl.SSLError) as e:
        link._open("127.0.0.1", office.host.port, who, key)
    return e.value.reason


def test_every_refusal_is_the_same(office):
    """Without a key at all the link closed while the other PC was still sending, and Windows then drops the refusal. That cannot be seen on Linux; the reason given can."""
    m = office.join()
    good = office.code()
    wrong = refusal(office, "join", b"ABCDEFGHJKMN")
    with db.tx(office.w.con):
        office.w.con.execute("UPDATE pcs SET removed_at = ? WHERE id = ?", (db.now(), m["id"]))
        db.put_quiet(office.w.con, "office", {**db.get_setting(office.w.con, "office"), "until": "2020-01-01T00:00:00+00:00"})
    assert refusal(office, f"pc:{m['id']}", bytes.fromhex(m["key"])) == wrong, "a removed PC"
    assert refusal(office, "pc:999", b"\0" * 32) == wrong, "a made-up PC"
    assert refusal(office, "join", good.encode()) == wrong, "an ended code"
    assert office.w.con.execute("SELECT COUNT(*) FROM pcs").fetchone()[0] == 1, "nobody came in"
