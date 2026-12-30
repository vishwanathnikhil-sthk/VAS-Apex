"""Reads a document from the modules that came from Compass: amounts, dates, names and lines, as the accounts need them (bridge.py)."""
import re
from datetime import date, timedelta
from decimal import Decimal

from .rules.calc import to_dec
from .rules.pricing import LINES


def D(v):
    """The same reading of a number as the documents have: "₹ 1,20,000.50" and "Rs. 500" are figures; text, NaN and Infinity count as 0."""
    return to_dec(v, Decimal(0))


def P(v):
    return int((D(v) * 100).to_integral_value(rounding="ROUND_HALF_UP"))


def add_days(iso, n):
    try:
        return (date.fromisoformat(iso) + timedelta(days=n)).isoformat()
    except OverflowError:                                         # past the last day there is
        return date.max.isoformat()


def credit_days(d):
    """The credit period of a document in days: 30 when none is given, and at most ten years, as for its due date (billing.due_date)."""
    return min(max(int(D(d.get("pay_days"))), 0), 3650) or 30


def ver(d):
    """What a document was like when it was posted. A cancellation, an IRN or a status is set without a new version, so those count too:
    if the PC stops before the accounts follow, the next start sees it."""
    d = d or {}
    return str(d.get("version")) + str(d.get("updated_at")) + (f"+{d['touched']}" if d.get("touched") else "") + ("x" if d.get("status") == "Cancelled" else "")


def facts_date(facts):
    return next((x for x in facts if isinstance(x, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", x)), "9999")


def name_of(d):
    return str((d or {}).get("doc_no") or (d or {}).get("name") or (d or {}).get("inv_no") or "A document")[:60]


def first_date(*vs):
    for v in vs:
        v = str(v or "")[:10]
        try:
            return date.fromisoformat(v).isoformat()
        except ValueError:
            continue
    return ""


def free(con, table, no):
    """Compass's numbers and the older Apex numbers can look alike. The later one is marked, so neither is lost."""
    n = no
    while con.execute(f"SELECT 1 FROM {table} WHERE number = ?", (n,)).fetchone():  # noqa: S608 - fixed table names
        n += "*"
    return n


def place_of(address):
    """(city, PIN code) read from the end of an address, for the e-invoice file. Compass keeps an address as one text."""
    t = re.sub(r"\s+", " ", str(address or "").replace("\n", ", "))
    m = list(re.finditer(r"(?<!\d)([1-9]\d{2}) ?(\d{3})(?!\d)", t))
    if not m:
        return "", ""
    before = [w.strip(" .-:") for w in re.split(r"[,;]|\bPIN\b", t[:m[-1].start()], flags=re.I)]
    city = next((w for w in reversed(before) if re.search(r"[A-Za-z]{3}", w)), "")
    return re.sub(r"[^A-Za-z .]", "", city).strip()[:50], m[-1][1] + m[-1][2]


def net_of(x):
    from core import calc
    return D(calc.line_net(x))


def factor(d):
    """What is left of each rupee after the discount on the whole document."""
    t = d.get("totals") or {}
    return D(t.get("taxable")) / D(t["subtotal"]) if D(t.get("subtotal")) else Decimal(1)


def pct(v):
    """18, 18.0 and 18.00 are one rate, so they are one row of the HSN table."""
    return f"{D(v).normalize():f}"


def half(x):
    """Supply and installation billed as two rows of one ordered line count as half of the line each, so the line is never counted twice."""
    q = D(x.get("qty"))
    return f"{q / 2 if x.get('ra_part') else q:f}"


def tax_rows(d):
    from core import calc
    return calc.compute(d)["tax_rows"]


def order_items(d):
    out, part, sec, n, f = [], "", "", 0, factor(d)
    base = d.get("sline") if d.get("sline") in LINES else ""
    for pos, x in enumerate(d.get("items") or []):
        if x.get("type") == "section":
            part, sec = str(x.get("desc") or "").strip()[:200], x.get("sline") if x.get("sline") in LINES else ""
            continue
        n += 1
        q = D(x.get("qty"))
        out.append({"ext": x.get("line_id") or f"{d['id']}:{pos}", "pos": pos, "line": (x.get("sline") if x.get("sline") in LINES else "") or sec or base or "it", "part": part, "no": str(n), "descr": str(x.get("desc") or "Item")[:4000],
                    "make": " ".join(str(x.get(k) or "") for k in ("make", "model")).strip()[:120], "hsn": str(x.get("hsn") or ""), "unit": str(x.get("unit") or "nos."), "qty": f"{q:f}", "rate": f"{(net_of(x) * f / q) if q else Decimal(0):.6f}",
                    "cost": f"{D(x.get('cost')):f}", "gst_pct": pct(x.get("gst_pct")), "change_id": x.get("change_id") or None})
    return out
