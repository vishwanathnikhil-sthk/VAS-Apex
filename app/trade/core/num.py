"""Numbers and small text helpers shared by every module (v5.2.2: one copy instead of seven).

D(v)    a number from a document or a list: '₹ 1,20,000.50', 'Rs. 500', '(100)', 12, 0.18 ... Anything that is not a
        real figure (text, blank, Infinity, NaN, 1e400, more than ₹10 lakh crore) counts as 0.
r2(v)   rounded to paise, half up (the rule for every document total).
iso(v)  the date part (YYYY-MM-DD) of a date or timestamp text.
"""
from decimal import Decimal

from . import calc


def D(v):
    d = calc.to_dec(v, Decimal(0))
    return d if d is not None else Decimal(0)


def r2(v):
    return calc.r2(v if isinstance(v, Decimal) else D(v))


def iso(v):
    return str(v or "")[:10]


def new_line_id():
    import uuid
    return uuid.uuid4().hex[:10]


def ensure_line_ids(doc):
    """every item line (not section headings) gets a unique line_id: the key that links lines between documents"""
    seen = set()
    for it in doc.get("items") or []:
        if it.get("type") == "section":
            continue
        if not it.get("line_id") or it["line_id"] in seen:
            it["line_id"] = new_line_id()
        seen.add(it["line_id"])
    return doc
