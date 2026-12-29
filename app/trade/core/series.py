"""
Number series: user-defined patterns for every document type (Settings > Document Numbering).

A pattern is plain text with building blocks in braces:
    {ENT}   entity code (TS, AP)          {DOC}  document code (SO, PO, PI, INV, CN, RV)
    {FY}    financial year (26-27 / 2026-27 / 2627, per the series' fy_style)
    {YYYY}  calendar year  {YY} 2-digit year  {MM} month
    {SEQ}   running number, padded to the series' width
Example: "{ENT}/{FY}/{SEQ}" with width 4 -> TS/26-27/0042

Allocation is safe on shared / cloud folders: under a lock file, the next number is
max(counter file, start - 1, highest number already saved in the document folders) + 1.
"""
import copy
import re
from datetime import date

DOC_TYPES = [
    # key, label, code, GST-controlled number (16-char rule)
    ("quotation", "Quotation", "QT", False),
    ("sales_order", "Sales Order", "SO", False),
    ("vendor_quote", "Vendor RFQ / Quote", "VQ", False),
    ("vendor_po", "Vendor PO", "PO", False),
    ("proforma", "Proforma Invoice", "PI", False),
    ("invoice", "Tax Invoice", "INV", True),
    ("ra_bill", "RA Bill", "RA", True),
    ("credit_note", "Credit Note", "CN", True),
    ("receipt_voucher", "Receipt Voucher", "RV", True),
    ("receipt", "Payment Receipt", "RC", False),
    ("vendor_bill", "Vendor Bill (our reference)", "VB", False),
    ("vendor_payment", "Payment to Vendor", "VP", False),
    ("delivery_challan", "Delivery Challan", "DC", False),      # v4.0
    ("goods_receipt", "Goods Received Note", "GRN", False),     # v4.0
    ("work_measurement", "Work Measurement", "WM", False),       # 1.2.9; before, it took a GRN number
    ("mir", "Material Inspection Request", "MIR", False),       # 1.2.9
    ("vendor_debit_note", "Debit Note to Vendor", "DN", False),  # v4.4
    ("letter", "Letter", "LTR", False),                         # v5.2
    ("lead", "Lead", "LD", False),
    ("tender", "Tender", "TD", False),
]
DOC_LABEL = {k: l for k, l, _, _ in DOC_TYPES}
DOC_CODE = {k: c for k, _, c, _ in DOC_TYPES}
GST_DOCS = {k for k, _, _, g in DOC_TYPES if g}
RESETS = ["fy", "year", "month", "never"]
FY_STYLES = ["26-27", "2026-27", "2627"]
TOKEN_RE = re.compile(r"\{(ENT|DOC|FY|YYYY|YY|MM|SEQ)\}")
ALLOWED_GST_CHARS = re.compile(r"^[A-Za-z0-9/-]+$")

# In Compass, Tally numbers the GST documents. Apex keeps its own accounts, so it numbers them itself.
TALLY_NUMBERED: set = set()


def quote_series(entities, width=3):
    """Quotation numbers used the entity's 'prefix' before v2.4. One series per prefix keeps every
    existing number running on (e.g. VA/QT/26-27/043 -> 044)."""
    by_prefix = {}
    for e in entities or []:
        by_prefix.setdefault((e.get("prefix") or "VA/QT").strip().rstrip("/"), []).append(e.get("id"))
    if not by_prefix:
        by_prefix = {"VA/QT": ["*"]}
    out = []
    for i, (pfx, ents) in enumerate(sorted(by_prefix.items())):
        out.append({"id": "qt" if i == 0 else f"qt{i + 1}", "name": "Quotations" + (f" ({pfx})" if len(by_prefix) > 1 else ""),
                    "doc_types": ["quotation"], "entities": ["*"] if len(by_prefix) == 1 else ents,
                    "pattern": pfx.replace("{", "").replace("}", "") + "/{FY}/{SEQ}", "width": int(width or 3),
                    "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": "-R"})
    return out


def _whole(v, other):
    try:
        return int(str(v).strip()) if str(v if v is not None else "").strip() else other
    except ValueError:
        return other


def visible(all_series):
    """Series shown in Settings: those that number at least one document this app numbers."""
    return [s for s in all_series if set(s.get("doc_types") or []) - TALLY_NUMBERED]


DEFAULT_SERIES = [
    {"id": "inv", "name": "Tax Invoices & RA Bills", "doc_types": ["invoice", "ra_bill"], "entities": ["VA"],
     "pattern": "VA/{FY}/{SEQ}", "width": 4, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "cn", "name": "Credit Notes", "doc_types": ["credit_note"], "entities": ["VA"],
     "pattern": "VA/CN/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "so", "name": "Sales Orders", "doc_types": ["sales_order"], "entities": ["*"],
     "pattern": "VA/SO/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": "-A"},
    {"id": "vq", "name": "Vendor RFQs & Quotes", "doc_types": ["vendor_quote"], "entities": ["*"],
     "pattern": "VA/VQ/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "po", "name": "Vendor POs", "doc_types": ["vendor_po"], "entities": ["*"],
     "pattern": "VA/PO/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": "-A"},
    {"id": "pi", "name": "Proforma Invoices", "doc_types": ["proforma"], "entities": ["*"],
     "pattern": "VA/PI/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": "-R"},
    {"id": "rc", "name": "Payment Receipts", "doc_types": ["receipt"], "entities": ["*"],
     "pattern": "VA/RC/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "rv", "name": "GST Receipt Vouchers", "doc_types": ["receipt_voucher"], "entities": ["VA"],
     "pattern": "VA/RV/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "vb", "name": "Vendor Bills", "doc_types": ["vendor_bill"], "entities": ["*"],
     "pattern": "VA/VB/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "vp", "name": "Payments to Vendors", "doc_types": ["vendor_payment"], "entities": ["*"],
     "pattern": "VA/VP/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "dc", "name": "Delivery Challans", "doc_types": ["delivery_challan"], "entities": ["*"],
     "pattern": "VA/DC/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "grn", "name": "Goods Received Notes", "doc_types": ["goods_receipt"], "entities": ["*"],
     "pattern": "VA/GRN/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "wm", "name": "Work Measurements", "doc_types": ["work_measurement"], "entities": ["*"],
     "pattern": "VA/WM/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "mir", "name": "Material Inspection Requests", "doc_types": ["mir"], "entities": ["*"],
     "pattern": "VA/MIR/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "dn", "name": "Debit Notes to Vendors", "doc_types": ["vendor_debit_note"], "entities": ["*"],
     "pattern": "VA/DN/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "ltr", "name": "Letters", "doc_types": ["letter"], "entities": ["*"],
     "pattern": "VA/LTR/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "ld", "name": "Leads", "doc_types": ["lead"], "entities": ["*"],
     "pattern": "LD/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
    {"id": "td", "name": "Tenders", "doc_types": ["tender"], "entities": ["*"],
     "pattern": "TD/{FY}/{SEQ}", "width": 3, "start": 1, "reset": "fy", "fy_style": "26-27", "rev_suffix": ""},
]


def fy_parts(d: date):
    start = d.year if d.month >= 4 else d.year - 1
    return start, start + 1


def fy_text(d: date, style="26-27"):
    a, b = fy_parts(d)
    if style == "2026-27":
        return f"{a}-{b % 100:02d}"
    if style == "2627":
        return f"{a % 100:02d}{b % 100:02d}"
    return f"{a % 100:02d}-{b % 100:02d}"


def period_key(series, d: date):
    r = series.get("reset") or "fy"
    if r == "fy":
        return "FY" + fy_text(d, "2627")
    if r == "year":
        return f"Y{d.year}"
    if r == "month":
        return f"M{d.year}{d.month:02d}"
    return "ALL"


def _parse_date(d):
    if isinstance(d, date):
        return d
    try:
        return date.fromisoformat(str(d)[:10])
    except (TypeError, ValueError):
        return date.today()


def _token_values(series, entity_id, doc_type, d):
    return {"ENT": entity_id or "", "DOC": DOC_CODE.get(doc_type, ""),
            "FY": fy_text(d, series.get("fy_style") or "26-27"),
            "YYYY": str(d.year), "YY": f"{d.year % 100:02d}", "MM": f"{d.month:02d}"}


def render(series, entity_id, doc_type, d, seq):
    d = _parse_date(d)
    vals = _token_values(series, entity_id, doc_type, d)
    width = _whole(series.get("width"), 3)

    def rep(m):
        t = m.group(1)
        return f"{int(seq):0{width}d}" if t == "SEQ" else vals[t]
    return TOKEN_RE.sub(rep, series.get("pattern") or "")


def number_regex(series, entity_id, doc_type, d):
    """Regex that matches numbers of this series for one entity + period; group 1 = running number."""
    d = _parse_date(d)
    vals = _token_values(series, entity_id, doc_type, d)
    out, pos = [], 0
    pat = series.get("pattern") or ""
    for m in TOKEN_RE.finditer(pat):
        out.append(re.escape(pat[pos:m.start()]))
        t = m.group(1)
        if t == "SEQ":
            out.append(r"(\d+)")
        elif t == "DOC":
            out.append("(?:" + "|".join(re.escape(DOC_CODE.get(x, "")) for x in series.get("doc_types") or [doc_type]) + ")")
        else:
            out.append(re.escape(vals[t]))
        pos = m.end()
    out.append(re.escape(pat[pos:]))
    return re.compile("^" + "".join(out) + "$")


def find_series(all_series, doc_type, entity_id):
    exact = [s for s in all_series if doc_type in (s.get("doc_types") or []) and entity_id in (s.get("entities") or [])]
    if exact:
        return exact[0]
    anyent = [s for s in all_series if doc_type in (s.get("doc_types") or []) and "*" in (s.get("entities") or [])]
    return anyent[0] if anyent else None


def validate(series, all_series=None, companies=("VA",)):
    """Return a list of problems (empty = OK)."""
    errs = []
    pat = (series.get("pattern") or "").strip()
    name = series.get("name") or series.get("id") or "series"
    if not pat:
        return [f"{name}: the pattern is empty."]
    if "{SEQ}" not in pat:
        errs.append(f"{name}: the pattern needs a running number {{SEQ}}.")
    bad = re.findall(r"\{([^}]*)\}", pat)
    unknown = [b for b in bad if b not in ("ENT", "DOC", "FY", "YYYY", "YY", "MM", "SEQ")]
    if unknown:
        errs.append(f"{name}: unknown building block(s) " + ", ".join("{" + u + "}" for u in unknown) + ".")
    width = _whole(series.get("width"), 0)
    if not 1 <= width <= 6:
        errs.append(f"{name}: running number width must be 1 to 6 digits.")
    r = series.get("reset") or "fy"
    if r not in RESETS:
        errs.append(f"{name}: unknown reset rule '{r}'.")
    # a series that restarts must carry its period in the number, or numbers would repeat
    if r == "fy" and "{FY}" not in pat:
        errs.append(f"{name}: numbering restarts every financial year, so the pattern needs {{FY}}.")
    if r == "year" and not ("{YYYY}" in pat or "{YY}" in pat):
        errs.append(f"{name}: numbering restarts every calendar year, so the pattern needs {{YYYY}} or {{YY}}.")
    if r == "month" and not ("{MM}" in pat and ("{YYYY}" in pat or "{YY}" in pat or "{FY}" in pat)):
        errs.append(f"{name}: numbering restarts every month, so the pattern needs {{MM}} and a year.")
    multi_ent = "*" in (series.get("entities") or []) or len(series.get("entities") or []) > 1
    gst = any(t in GST_DOCS for t in series.get("doc_types") or [])
    if gst:
        if multi_ent and "{ENT}" not in pat:
            errs.append(f"{name}: tax documents need one series per GSTIN; add {{ENT}} to the pattern or pick "
                        f"a single company.")
        ents = series.get("entities") or ["VA"]
        sample_ent = max(companies if "*" in ents else ents, key=len, default="VA")      # the longest company code gives the longest number
        for dt in series.get("doc_types") or []:
            longest = render(series, sample_ent, dt, date(2026, 12, 31), 10 ** max(1, width) - 1)
            if len(longest) > 16:
                errs.append(f"{name}: '{longest}' is {len(longest)} characters; GST allows at most 16.")
                break
            if not ALLOWED_GST_CHARS.match(longest):
                errs.append(f"{name}: GST invoice numbers may use only letters, numbers, / and -.")
                break
    start = str(1 if series.get("start") in (None, "") else series["start"]).strip()
    if not (start.isascii() and start.isdigit() and int(start) >= 1):
        errs.append(f"{name}: start number must be 1 or more.")
    if all_series is not None:
        # the same document type + entity must not be claimed by two series
        for dt in series.get("doc_types") or []:
            for ent in series.get("entities") or []:
                for o in all_series:
                    if o is series or o.get("id") == series.get("id"):
                        continue
                    if dt in (o.get("doc_types") or []) and ent in (o.get("entities") or []):
                        errs.append(f"{name}: {DOC_LABEL.get(dt, dt)} for {'all companies' if ent == '*' else ent} "
                                    f"is also numbered by '{o.get('name')}'.")
    return errs


def preview(series, entity_id, doc_type, d=None, last_used=0, count=3):
    d = _parse_date(d or date.today())
    start = max(int(last_used or 0), _whole(series.get("start"), 1) - 1) + 1
    return [render(series, entity_id, doc_type, d, start + i) for i in range(count)]


def gaps(numbers_with_seq, issued_cancelled=None):
    """numbers_with_seq: list of ints used in one period. Returns missing running numbers."""
    used = sorted(set(numbers_with_seq))
    if not used:
        return []
    return [n for n in range(used[0], used[-1] + 1) if n not in set(used)]


def add_missing_defaults(all_series):
    """New document types in a newer version get their default series, without touching the user's own."""
    covered = {t for s in all_series for t in (s.get("doc_types") or [])}
    added = []
    for d in DEFAULT_SERIES:
        if not covered.intersection(d["doc_types"]) and d["id"] not in {s.get("id") for s in all_series}:
            all_series.append(copy.deepcopy(d))
            added.append(d["id"])
    return added
