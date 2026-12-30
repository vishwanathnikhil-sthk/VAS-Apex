"""Price rules: cost build-up, rate from margin, and the margin of a quotation after its discount. Decimal throughout."""
from decimal import Decimal

from .calc import D0, D100, compute, fmt_inr, r2, to_dec

LINES = {"in": "Interiors", "it": "IT & ELV", "re": "Renewable Energy", "co": "Consulting"}
PART_KINDS = ["Material", "Labour", "Contractor", "Transport", "Other"]


def paise(d):
    return int(r2(d) * 100)


def whole(p):
    """A part of an amount in paise, to the nearest paisa."""
    return int(p.to_integral_value(rounding="ROUND_HALF_UP"))


def cost_of(parts, wastage_pct):
    """Wastage is added to material only."""
    mat = sum((to_dec(p.get("amount"), D0) for p in parts if p.get("kind") == "Material"), D0)
    rest = sum((to_dec(p.get("amount"), D0) for p in parts if p.get("kind") != "Material"), D0)
    return r2(mat + r2(mat * to_dec(wastage_pct, D0) / D100) + rest)


def rate_for(cost, margin_pct):
    """Margin is a share of the selling rate, so rate = cost / (1 - margin)."""
    m = to_dec(margin_pct, D0)
    if m >= D100:
        raise ValueError("Margin must be below 100%")
    return r2(to_dec(cost, D0) * D100 / (D100 - m))


def margin_pct(cost, sell):
    """None when there is nothing to compare."""
    cost, sell = to_dec(cost, D0), to_dec(sell, D0)
    return None if sell <= 0 else ((sell - cost) * D100 / sell).quantize(Decimal("0.1"))


def total(lines, disc_pct, tax_mode, min_margin):
    """Everything a quotation shows. `lines` are dicts with kind, line, qty, cost, rate, gst_pct.
    The discount lowers the selling side of every line, so margins here are what is really earned."""
    keep = (D100 - to_dec(disc_pct, D0)) / D100
    limit = to_dec(min_margin, D0)
    res = compute({"tax_mode": tax_mode, "round_off": True, "overall_discount_type": "pct", "overall_discount_value": disc_pct,
                   "items": [{"type": "section", "desc": ln["descr"]} if ln["kind"] == "section" else
                             {"type": "item", "desc": ln["descr"], "qty": ln["qty"], "rate": ln["rate"], "gst_pct": ln["gst_pct"]}
                             for ln in lines]})
    out, by, cost_all, low, nocost = [], {}, D0, [], []
    for i, ln in enumerate(lines):
        if ln["kind"] == "section":
            out.append({"amount": None, "margin": None, "low": False})
            continue
        qty = to_dec(ln["qty"], D0)
        cost, amount = r2(qty * to_dec(ln["cost"], D0)), Decimal(res["lines"][i]["net"])
        earned = amount * keep
        m = margin_pct(cost, earned) if cost else None
        exact_low = cost > 0 and (earned <= 0 or (earned - cost) * D100 < limit * earned)
        if exact_low:
            low.append(i)
        if not cost:
            nocost.append(i)
        cost_all += cost
        b = by.setdefault(ln["line"], [D0, D0])
        b[0] += cost
        b[1] += earned
        out.append({"amount": str(amount), "margin": None if m is None else str(m), "low": exact_low})
    taxable = Decimal(res["taxable"])
    return {"lines": out, "cost": str(cost_all), "subtotal": res["subtotal"], "discount": res["overall_discount"], "taxable": res["taxable"],
            "tax_rows": res["tax_rows"], "tax": res["total_tax"], "round_off": res["round_off"], "grand": res["grand_total"], "words": res["words"],
            "margin": None if not cost_all or taxable <= 0 else str(margin_pct(cost_all, taxable)),
            "margin_low": bool(cost_all) and (taxable <= 0 or (taxable - cost_all) * D100 < limit * taxable),
            "by_line": [{"line": k, "cost": str(r2(c)), "amount": str(r2(s)), "margin": None if not c else (str(margin_pct(c, s)) if s > 0 else None)}
                        for k, (c, s) in by.items()],
            "low": low, "no_cost": nocost, "items": len(out) - sum(1 for ln in lines if ln["kind"] == "section")}


MOST = 10 ** 12      # paise. ₹1,000 crore on one paper is a slip of the finger


def inr(p):
    """Paise as people read it: ₹5,00,000 or ₹1,234.50."""
    return ("-" if p < 0 else "") + "₹" + fmt_inr(Decimal(abs(p)) / 100, 0 if p % 100 == 0 else 2)
