"""
Calculation engine, carried over from Compass 5.2.9 (core/calc.py).

All money maths uses Decimal (never float) so totals never drift by a paisa.
Rules:
  * Line amount   = round2(Qty x Rate) - line discount        (never taken from imported "Amount")
  * GST is computed per rate slab on the taxable value of that slab
  * CGST = SGST = half the slab rate each (intra-state); IGST = full rate (inter-state)
  * Round-off to the nearest rupee happens ONCE, on the final total
"""
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation, Context, localcontext
from functools import lru_cache
import re

# v5.2.1: Compass's own arithmetic context (40 digits: 28 ran out on very large quantities x rates; half-up rounding).
# Used inside compute() and wherever money is rounded, instead of changing the process-wide default on import.
CTX = Context(prec=40, rounding=ROUND_HALF_UP)

D0 = Decimal("0")
D100 = Decimal("100")
P2 = Decimal("0.01")

# ---------------------------------------------------------------- GST state codes
STATES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh",
    "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh",
    "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur",
    "15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal",
    "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat",
    "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka",
    "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
    "97": "Other Territory", "96": "Other Country (Export)",
}

_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_checksum_ok(gstin: str) -> bool:
    """Standard GSTIN mod-36 check digit validation."""
    g = (gstin or "").strip().upper()
    if not _GSTIN_RE.match(g):
        return False
    total = 0
    for i, ch in enumerate(g[:14]):
        v = _CHARS.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    check = _CHARS[(36 - total % 36) % 36]
    return check == g[14]


def validate_gstin(gstin: str) -> dict:
    g = (gstin or "").strip().upper()
    if not g:
        return {"ok": True, "empty": True, "state_code": "", "message": ""}
    if not _GSTIN_RE.match(g):
        return {"ok": False, "state_code": g[:2] if g[:2].isdigit() else "",
                "message": "GSTIN format looks wrong (should be 15 characters, e.g. 36AAMCV3708M1ZS)."}
    sc = g[:2]
    if sc == "96":          # "Other Country" is a place of supply for exports, never a GSTIN
        return {"ok": False, "state_code": "", "message": "96 (Other Country / export) is not a GSTIN state code. "
                                                          "Leave the GSTIN empty for a foreign customer."}
    if sc not in STATES:
        return {"ok": False, "state_code": sc, "message": f"Unknown state code {sc}."}
    if not gstin_checksum_ok(g):
        return {"ok": False, "state_code": sc,
                "message": "GSTIN check digit does not match - please re-check for a typo."}
    return {"ok": True, "state_code": sc, "message": STATES[sc]}


def tax_type(company_gstin: str, customer_state_code: str, customer_gstin: str = "") -> str:
    """'INTRA' (CGST+SGST) when supplier state == place of supply, else 'INTER' (IGST)."""
    comp = str(company_gstin or "").strip()[:2]
    pos = str(customer_state_code or "").strip()
    pos = pos.zfill(2) if pos.isdigit() else pos
    if not pos and customer_gstin and customer_gstin[:2].isdigit():
        pos = customer_gstin[:2]
    if not pos or not comp:
        return "INTRA"
    return "INTRA" if pos == comp else "INTER"


# ---------------------------------------------------------------- number parsing
_NUM_CLEAN = re.compile(r"[,\s₹]|rs\.?|inr", re.I)


_MAX_NUM = Decimal("1e13")       # ₹10 lakh crore: anything bigger (or Infinity / NaN / 1e400) is not a real figure


def to_dec(v, default=None):
    """Parse anything (int/float/str like '1,20,000.50', '18%', 'Rs. 500') into Decimal.
    Non-finite or absurdly large values count as not a number (v3.0.0)."""
    d = _to_dec(v, default)
    if isinstance(d, Decimal) and d is not default and (not d.is_finite() or abs(d) > _MAX_NUM):
        return default
    return d


def _to_dec(v, default=None):
    if v is None:
        return default
    if isinstance(v, Decimal):
        return v
    if isinstance(v, bool):
        return default
    if isinstance(v, int):
        return Decimal(v)
    if isinstance(v, float):
        # repr gives shortest exact representation (0.18 -> '0.18', not 0.17999..)
        return Decimal(repr(v))
    s = str(v)
    d = _from_text(s) if len(s) <= 40 else _from_text.__wrapped__(s)      # a long text is no number worth keeping
    return default if d is None else d


@lru_cache(maxsize=8192)
def _from_text(s):
    """The number in a text, or None. The same few quantities and rates are read thousands of times for one report, so they are kept."""
    s = s.strip()
    if not s or s in ("-", "--", "NA", "N/A", "na", "n/a"):
        return None
    s = _NUM_CLEAN.sub("", s)
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").rstrip("%").strip()
    try:
        d = Decimal(s)
        return -d if neg and s[:1] not in "+-" else d            # (100) is minus 100, and so is (-100)
    except (InvalidOperation, ValueError):
        return None


def r2(d: Decimal) -> Decimal:
    q = d.quantize(P2, rounding=ROUND_HALF_UP, context=CTX)
    return q if q else abs(q)                # never "-0.00"


def fmt_inr(d, decimals=2) -> str:
    """Indian digit grouping: 12,34,567.89"""
    if d is None:
        return ""
    d = to_dec(d, Decimal(0))         # text, Infinity or absurd figures print as 0, never stop a PDF (v4.0)
    neg = d < 0
    d = abs(d).quantize(Decimal(1).scaleb(-decimals) if decimals else Decimal(1), rounding=ROUND_HALF_UP, context=CTX)
    s = f"{d:.{decimals}f}"
    if decimals:
        ip, fp = s.split(".")
    else:
        ip, fp = s, ""
    if len(ip) > 3:
        head, tail = ip[:-3], ip[-3:]
        parts: list[str] = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        ip = ",".join(parts + [tail])
    out = ip + ("." + fp if decimals else "")
    return ("-" if neg and d else "") + out


def fmt_qty(d) -> str:
    if d is None:
        return ""
    d = (to_dec(d, D0) or D0).normalize()
    s = f"{d:f}"
    return s


# ---------------------------------------------------------------- amount in words (Indian)
_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
         "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen",
         "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two(n):
    if n < 20:
        return _ONES[n]
    return (_TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else "")).strip()


def _three(n):
    h, rest = divmod(n, 100)
    parts = []
    if h:
        parts.append(_ONES[h] + " Hundred")
    if rest:
        parts.append(_two(rest))
    return " ".join(parts)


def int_to_indian_words(n: int) -> str:
    if n == 0:
        return "Zero"
    parts = []
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1000)
    if crore:
        parts.append(int_to_indian_words(crore) + " Crore")
    if lakh:
        parts.append(_two(lakh) + " Lakh")
    if thousand:
        parts.append(_two(thousand) + " Thousand")
    if n:
        parts.append(_three(n))
    return " ".join(parts)


def amount_in_words(amount) -> str:
    with localcontext(CTX):
        return _amount_in_words(amount)


def _amount_in_words(amount) -> str:
    amount = r2(amount if isinstance(amount, Decimal) and amount.is_finite() else to_dec(amount, D0))      # a total worked out here is read as it is, however large
    neg = amount < 0
    amount = abs(amount)
    rupees = int(amount)
    paise = int((amount - rupees) * 100)
    s = "Rupees " + int_to_indian_words(rupees)
    if paise:
        s += " and " + _two(paise) + " Paise"
    s += " Only"
    return ("Minus " if neg else "") + s


# ---------------------------------------------------------------- the engine
def line_parts(it):
    """The one rule for a line's value, used everywhere (documents, orders, billing, purchase, imports):
    base = Qty x Rate (rounded to paise); discount = Discount % when it is filled, otherwise Discount amount
    (never both - an imported sheet often has both columns for the same discount); net never below zero.
    Returns (base, discount, net, both_filled)."""
    s_amt, i_amt = line_split(it)
    base = s_amt + i_amt                      # supply + installation (v2.17.1); installation is blank on most lines
    dpct = max(to_dec(it.get("disc_pct"), D0) or D0, D0)      # a discount below zero would be a hidden extra charge
    damt = max(to_dec(it.get("disc_amt"), D0) or D0, D0)
    disc = r2(base * dpct / D100) if dpct else r2(damt)
    net = max(D0, base - disc) if base >= 0 else base - disc
    return base, disc, net, bool(dpct and damt)


def line_split(it):
    """(supply amount, installation amount) before discount: Qty x Rate and Qty x Installation rate, each to paise."""
    qty = to_dec(it.get("qty"), D0) or D0
    return r2(qty * (to_dec(it.get("rate"), D0) or D0)), r2(qty * (to_dec(it.get("inst_rate"), D0) or D0))


def has_inst(doc):
    """True when any line of the document has an installation rate."""
    return any(it.get("type") != "section" and (to_dec(it.get("inst_rate"), D0) or D0) for it in doc.get("items") or [])


def line_net(it):
    return line_parts(it)[2]


def compute(quote: dict) -> dict:
    with localcontext(CTX):
        return _compute(quote)


def _compute(quote: dict) -> dict:
    """
    quote = {
      items: [{type:'item'|'section', desc, qty, rate, disc_pct, disc_amt, gst_pct, ...}],
      overall_discount_type: 'none'|'pct'|'amt', overall_discount_value,
      overall_discount_share: {on, billed, given}  # only when the amount is for a whole of which this is a part: the sub total of
          the whole, and the sub total and discount of the other parts. The parts together get the amount once, to the paisa
      tax_mode: 'INTRA'|'INTER', round_off: bool
    }
    Returns per-line amounts + totals (all as strings for JSON safety) + warnings.
    """
    items = quote.get("items") or []
    tax_mode = quote.get("tax_mode") or "INTRA"
    lines: list[dict] = []
    warnings = []
    subtotal = D0          # sum of line nets (after line discounts)
    gross = D0             # sum of qty*rate before line discounts
    line_disc_total = D0
    slabs: dict[Decimal, Decimal] = {}             # gst% -> net amount
    section_sums = []
    current_section = None
    sno = 0

    for idx, it in enumerate(items):
        typ = it.get("type", "item")
        if typ == "section":
            current_section = {"index": idx, "title": it.get("desc", ""), "sum": D0}
            section_sums.append(current_section)
            lines.append({"index": idx, "type": "section"})
            continue
        qty = to_dec(it.get("qty"), D0)
        rate = (to_dec(it.get("rate"), D0) or D0) + (to_dec(it.get("inst_rate"), D0) or D0)
        gst = to_dec(it.get("gst_pct"), D0)
        base, disc, net, both = line_parts(it)
        if both:
            warnings.append(f"Row {idx + 1}: both Discount % and Discount amount are filled - only the % is used. "
                            f"Clear one of them.")
        if disc > base >= 0:
            warnings.append(f"Row {idx + 1}: discount exceeds line value - the line is taken as zero.")
            disc = base
        sno += 1
        gross += base
        line_disc_total += disc
        subtotal += net
        slabs[gst] = slabs.get(gst, D0) + net
        if current_section is not None:
            current_section["sum"] += net
        if gst not in (D0, Decimal(5), Decimal(12), Decimal(18), Decimal(28), Decimal("0.1"),
                       Decimal("0.25"), Decimal(3), Decimal(40)):
            warnings.append(f"Row {idx + 1}: unusual GST rate {gst}%.")
        if qty == 0 or rate == 0:
            warnings.append(f"Row {idx + 1}: Qty or Rate is zero/blank.")
        if qty < 0 or rate < 0:
            warnings.append(f"Row {idx + 1}: negative {'quantity' if qty < 0 else 'rate'} - use a credit note "
                            f"for returns or a discount for a reduction.")
        s_amt, i_amt = line_split(it)
        lines.append({"index": idx, "type": "item", "sno": sno, "base": str(base), "supply_amt": str(s_amt), "inst_amt": str(i_amt),
                      "disc": str(disc), "net": str(net),
                      "gst_amt": str(r2(net * gst / D100)), "net_incl_gst": str(r2(net * (1 + gst / D100)))})

    # overall (special) discount, allocated proportionally across GST slabs
    odt = quote.get("overall_discount_type") or "none"
    odv = max(to_dec(quote.get("overall_discount_value"), D0) or D0, D0)
    overall_disc = D0
    if odt == "pct" and odv:
        overall_disc = r2(subtotal * odv / D100)
    elif odt == "amt" and odv:
        overall_disc = r2(odv)
        part = quote.get("overall_discount_share")        # a bill of a part of an order, or a credit note of a part of a bill
        if isinstance(part, dict) and (whole := to_dec(part.get("on"), D0) or D0) > 0:
            before, given = to_dec(part.get("billed"), D0) or D0, to_dec(part.get("given"), D0) or D0
            overall_disc = max(min(overall_disc, r2(odv * (before + subtotal) / whole)) - given, D0)
    if overall_disc > subtotal:
        warnings.append("Overall discount is larger than the sub total.")
        overall_disc = subtotal

    slab_taxable = {}
    keys = sorted(slabs.keys())                      # printed order: by GST rate
    remaining = overall_disc
    by_size = sorted(keys, key=lambda k: (slabs[k], k))   # the largest slab takes the last rounding paisa
    for i, k in enumerate(by_size):
        if subtotal and overall_disc:
            share = remaining if i == len(by_size) - 1 else r2(overall_disc * slabs[k] / subtotal)
            remaining -= share
        else:
            share = D0
        slab_taxable[k] = slabs[k] - share

    taxable = subtotal - overall_disc
    # "GST on each line" (v2.17.3, a per-document choice): GST is worked out and rounded line by line, and the
    # totals are the sums of the lines, so the printed line columns and the totals box always agree. Any special
    # discount is shared by the lines in proportion first. Otherwise GST is worked out on each rate's total.
    line_half: dict[object, Decimal] = {}
    if quote.get("gst_lines"):
        item_lines = [ln for ln in lines if ln["type"] == "item"]
        share_of = [r2(overall_disc * Decimal(ln["net"]) / subtotal) if subtotal and overall_disc else D0 for ln in item_lines]
        if item_lines:                                           # the largest line takes the last paise, so no small or free line goes below zero
            big = max(range(len(item_lines)), key=lambda i: Decimal(item_lines[i]["net"]))
            share_of[big] += overall_disc - sum(share_of, D0)
        for ln, share in zip(item_lines, share_of, strict=True):
            net = Decimal(ln["net"])
            tv = net - share
            k = to_dec(items[ln["index"]].get("gst_pct"), D0)
            if tax_mode == "INTER":
                g = r2(tv * k / D100)
            else:
                half = r2(tv * k / 200)
                g = half * 2
                line_half[k] = line_half.get(k, D0) + half
            line_half.setdefault(("all", k), D0)
            line_half[("all", k)] += g
            ln.update({"taxable": str(tv), "gst_amt": str(g), "total_incl_gst": str(tv + g)})
            line_half[("tv", k)] = line_half.get(("tv", k), D0) + tv
    tax_rows = []
    total_tax = D0
    for k in keys:
        tv = slab_taxable[k]
        if quote.get("gst_lines") and ("tv", k) in line_half:
            tv = slab_taxable[k] = line_half[("tv", k)]      # the lines of this rate, exactly as printed on them
        if quote.get("gst_lines") and k != 0:
            if tax_mode == "INTER":
                amt = line_half.get(("all", k), D0)
                tax_rows.append({"label": f"IGST @ {fmt_qty(k)}%", "rate": str(k), "taxable": str(tv), "amount": str(amt)})
                total_tax += amt
            else:
                half_k, amt = k / 2, line_half.get(k, D0)
                tax_rows.append({"label": f"CGST @ {fmt_qty(half_k)}%", "rate": str(half_k), "taxable": str(tv), "amount": str(amt)})
                tax_rows.append({"label": f"SGST @ {fmt_qty(half_k)}%", "rate": str(half_k), "taxable": str(tv), "amount": str(amt)})
                total_tax += amt * 2
            continue
        if k == 0:
            tax_rows.append({"label": "GST @ 0%", "rate": "0", "taxable": str(tv), "amount": "0.00"})
            continue
        if tax_mode == "INTER":
            amt = r2(tv * k / D100)
            tax_rows.append({"label": f"IGST @ {fmt_qty(k)}%", "rate": str(k), "taxable": str(tv), "amount": str(amt)})
            total_tax += amt
        else:
            half = k / 2
            amt = r2(tv * half / D100)
            tax_rows.append({"label": f"CGST @ {fmt_qty(half)}%", "rate": str(half), "taxable": str(tv), "amount": str(amt)})
            tax_rows.append({"label": f"SGST @ {fmt_qty(half)}%", "rate": str(half), "taxable": str(tv), "amount": str(amt)})
            total_tax += amt * 2

    # reverse charge on our own supply: the recipient pays the GST to the government, so it is stated and not charged (section 9(3), rule 46(p))
    by_recipient = D0
    if str(quote.get("reverse_charge") or "").strip().lower() == "yes":
        by_recipient, total_tax = total_tax, D0
        tax_rows = [{**t, "amount": "0.00"} for t in tax_rows]
        for ln in lines:
            if ln["type"] == "item":
                ln.update({"gst_amt": "0.00", "net_incl_gst": ln["net"], **({"total_incl_gst": ln["taxable"]} if "taxable" in ln else {})})
    total = taxable + total_tax
    round_off = D0
    if quote.get("round_off", True):
        grand = total.quantize(Decimal(1), rounding=ROUND_HALF_UP, context=CTX)
        round_off = grand - total
    else:
        grand = total
    left = to_dec(quote.get("credit_left"))              # a credit note: what is left of its bill. The last one of several takes the rounding of the others
    if left is not None and grand > left > total - 1:
        round_off, grand = round_off - (grand - left), left

    return {
        "lines": lines,
        "gross": str(gross),
        "line_discount": str(line_disc_total),
        "subtotal": str(subtotal),
        "overall_discount": str(overall_disc),
        "taxable": str(taxable),
        "tax_rows": tax_rows,
        "total_tax": str(total_tax),
        "tax_by_recipient": str(by_recipient),
        "total_before_round": str(total),
        "round_off": str(round_off),
        "grand_total": str(r2(grand)),
        "words": amount_in_words(grand),
        "section_sums": [{"index": s["index"], "title": s["title"], "sum": str(s["sum"])} for s in section_sums],
        "warnings": warnings,
        "item_count": sno,
    }


# ---------------------------------------------------------------- dates / FY
def financial_year(date_iso: str) -> str:
    """'2026-12-04' -> '26-27'. Nothing for a text that is not a date."""
    try:
        y, m = int(str(date_iso)[:4]), int(str(date_iso)[5:7])
    except ValueError:
        return ""
    if not 1 <= m <= 12:
        return ""
    start = y if m >= 4 else y - 1
    return f"{start % 100:02d}-{(start + 1) % 100:02d}"
