"""Layer 3a: the money rules, checked against a second, separate way of working them out."""
import random
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

import pytest

from apex.rules import pricing
from apex.rules.calc import amount_in_words, fmt_inr, validate_gstin


def half_up(fr, places=2):
    k = 10 ** places
    n = fr * k
    whole = (abs(n) + Fraction(1, 2)).__floor__()
    return Fraction(whole if n >= 0 else -whole, k)


def F(x):
    return Fraction(str(x))


def test_build_up_matches_the_worked_example():
    parts = [("Material", 520), ("Material", 265), ("Material", 140), ("Material", 85), ("Contractor", 140)]
    c = pricing.cost_of([{"name": "x", "kind": k, "amount": str(a)} for k, a in parts], "6")
    assert c == Decimal("1210.60")
    assert pricing.margin_pct(c, "1450") == Decimal("16.5")


def test_rate_from_margin_gives_back_the_margin():
    rnd = random.Random(7)
    for _ in range(5000):
        cost, m = Decimal(rnd.randint(1, 10 ** 8)) / 100, Decimal(rnd.randint(0, 9000)) / 100
        rate = pricing.rate_for(cost, m)
        assert abs(rate - cost * 100 / (100 - m)) <= Decimal("0.005")
    with pytest.raises(ValueError):
        pricing.rate_for("100", "100")


@pytest.mark.parametrize("seed", range(6))
def test_totals_match_an_independent_calculation(seed):
    rnd = random.Random(seed)
    for _ in range(150):
        disc = rnd.choice(["0", "0", "5", "7.5", "12.25", str(rnd.randint(1, 60))])
        mode = rnd.choice(["INTRA", "INTER"])
        lines = [{"kind": "section", "line": "in", "descr": "S", "qty": "0", "cost": "0", "rate": "0", "gst_pct": "0"}]
        for _i in range(rnd.randint(1, 25)):
            lines.append({"kind": "item", "line": rnd.choice(list(pricing.LINES)), "descr": "I", "qty": str(Decimal(rnd.randint(1, 10 ** 6)) / rnd.choice([1, 10, 100, 1000])),
                          "cost": str(Decimal(rnd.randint(0, 10 ** 6)) / 100), "rate": str(Decimal(rnd.randint(1, 2 * 10 ** 6)) / 100), "gst_pct": rnd.choice(["0", "5", "18", "40"])})
        t = pricing.total(lines, disc, mode, "15")
        items = [x for x in lines if x["kind"] == "item"]
        amounts = [half_up(F(x["qty"]) * F(x["rate"])) for x in items]
        sub = sum(amounts)
        d = half_up(sub * F(disc) / 100)
        assert F(t["subtotal"]) == sub and F(t["discount"]) == d and F(t["taxable"]) == sub - d
        assert F(t["cost"]) == sum(half_up(F(x["qty"]) * F(x["cost"])) for x in items)
        tax = sum(F(r["amount"]) for r in t["tax_rows"])
        assert F(t["tax"]) == tax
        assert sum({r["rate"]: F(r["taxable"]) for r in t["tax_rows"] if not r["label"].startswith("SGST")}.values()) == sub - d or disc != "0"
        if mode == "INTRA":
            c, s = (sum(F(r["amount"]) for r in t["tax_rows"] if r["label"].startswith(p)) for p in ("CGST", "SGST"))
            assert c == s
        # GST is right to within a paisa for each rate and side, after the discount is shared
        exact = sum(a * (1 - (d / sub if sub else 0)) * F(x["gst_pct"]) / 100 for a, x in zip(amounts, items, strict=True))
        assert abs(tax - exact) < Fraction(6, 100)
        assert F(t["grand"]) == half_up(sub - d + tax, 0) and abs(F(t["round_off"])) <= Fraction(1, 2)
        for x, out, a in zip(items, [q for q in t["lines"] if q["amount"] is not None], amounts, strict=True):
            cost, earned = half_up(F(x["qty"]) * F(x["cost"])), a * (1 - F(disc) / 100)
            assert out["low"] == (cost > 0 and (earned <= 0 or (earned - cost) / earned < Fraction(15, 100)))


def test_exactly_fifteen_percent_is_allowed():
    ln = [{"kind": "item", "line": "in", "descr": "x", "qty": "1", "cost": "85", "rate": "100", "gst_pct": "18"}]
    assert not pricing.total(ln, "0", "INTRA", "15")["low"]
    assert pricing.total(ln, "0.01", "INTRA", "15")["low"] == [0]


def test_indian_formats():
    assert fmt_inr("61141500.5") == "6,11,41,500.50"
    assert amount_in_words("944000") == "Rupees Nine Lakh Forty Four Thousand Only"
    assert validate_gstin("36AAMCV3708M1ZS")["ok"] and not validate_gstin("36AAMCV3708M1ZT")["ok"]
    assert Decimal("0.125").quantize(Decimal("0.01"), ROUND_HALF_UP) == Decimal("0.13")


def test_working_days_agree_with_counting_one_by_one():
    import random
    from datetime import date, timedelta

    from apex import plan
    r = random.Random(3)

    def slow_add(d, n, off):
        step = 1 if n >= 0 else -1
        while n:
            d += timedelta(days=step)
            n -= step * plan.works(d, off)
        return d
    for _ in range(3000):
        start = date(2026, 1, 1) + timedelta(days=r.randint(0, 700))
        off = frozenset((start + timedelta(days=r.randint(-40, 40))).isoformat() for _ in range(r.choice([0, 1, 5, 25])))
        n = r.randint(-45, 45)
        assert plan.add_days(start, n, off) == slow_add(start, n, off), (start, n, off)
        end = start + timedelta(days=r.randint(-3, 60))
        assert plan.length(start, end, off) == max(1, sum(plan.works(start + timedelta(days=i), off) for i in range((end - start).days + 1)))
