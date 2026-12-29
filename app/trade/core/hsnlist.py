"""
Official HSN / SAC code list (offline copy).

Download the list from the GST e-invoice portal (https://einvoice1.gst.gov.in/Others/MasterCodes) or the GST
portal's 'Download HSN in Excel Format', then import it in the app (HSN tab). Every sheet is scanned; any
column that holds 2-8 digit codes next to a text column is picked up, so HSN and SAC sheets both load.
"""
import csv
import io
import re

from .textclean import clean_text

_CODE = re.compile(r"^\d{2,8}$")


def _code(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip().replace(" ", "").replace(".", "")
    return s if _CODE.match(s) else ""


def _pick_columns(rows):
    """Return (code_col, desc_col) for a sheet: the column with most codes, and the most text-heavy other one."""
    if not rows:
        return None, None
    width = max(len(r) for r in rows)
    if not width:
        return None, None
    codes = [0] * width
    text = [0] * width
    for r in rows[:3000]:
        for i, v in enumerate(r):
            if _code(v):
                codes[i] += 1
            elif isinstance(v, str) and len(v.strip()) > 3:
                text[i] += len(v)
    ci = max(range(width), key=lambda i: codes[i])
    if codes[ci] < 5:
        return None, None
    di = max((i for i in range(width) if i != ci), key=lambda i: text[i], default=None)
    return ci, di


def parse(data: bytes, filename: str):
    sheets = []
    name = filename.lower()
    if name.endswith((".xlsx", ".xlsm")):
        import openpyxl
        from .importer import check_zip
        check_zip(data)
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            for ws in wb.worksheets[:20]:                        # the whole official list has about 22,000 rows
                sheets.append((ws.title, [list(r) for r in ws.iter_rows(values_only=True, max_row=100_000, max_col=30)]))
        finally:
            wb.close()
    elif name.endswith((".csv", ".txt")):
        text = None
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                pass
        sheets.append(("csv", [list(r) for r in csv.reader(io.StringIO(text))]))
    elif name.endswith(".xls"):
        raise ValueError("Old .xls format: open it in Excel, 'Save As' .xlsx, then import.")
    else:
        raise ValueError("Please choose the .xlsx (or .csv) file downloaded from the GST portal.")
    out, seen = [], set()
    for title, rows in sheets:
        ci, di = _pick_columns(rows)
        if ci is None:
            continue
        kind = "SAC" if "sac" in title.lower() else "HSN"
        for r in rows:
            c = _code(r[ci] if ci < len(r) else None)
            if not c:
                continue
            d = clean_text(r[di] if di is not None and di < len(r) else "", keep_newlines=False)
            k = "SAC" if (kind == "SAC" or c.startswith("99")) else "HSN"
            key = (c, d)
            if key in seen:
                continue
            seen.add(key)
            out.append({"code": c, "desc": d, "type": k})
    if not out:
        raise ValueError("No HSN/SAC codes found in this file.")
    out.sort(key=lambda x: (x["code"], x["desc"]))
    return out


def search(codes, query, limit=200):
    q = (query or "").strip().lower()
    if not q:
        return []
    qd = q.replace(" ", "").replace(".", "")
    if qd.isdigit():
        hits = [c for c in codes if c["code"].startswith(qd)]
        return sorted(hits, key=lambda c: (len(c["code"]), c["code"]))[:limit]
    stop = {"of", "and", "the", "with", "for", "to", "in", "on", "a", "an", "supply", "installation", "including",
            "type", "complete", "nos", "set", "sitc", "providing", "fixing"}
    words = [w for w in re.split(r"\W+", q) if w and w not in stop] or [w for w in re.split(r"\W+", q) if w]

    def has(w, d):
        return w in d or (len(w) > 3 and w.rstrip("s") in d)

    strict, loose = [], []
    for c in codes:
        d = c["desc"].lower()
        n = sum(1 for w in words if has(w, d))
        if not n:
            continue
        score = n * 3 + (5 if q in d else 0) - len(d) / 200.0 + len(c["code"]) / 8.0
        score += sum(1 for w in words if re.search(r"\b" + re.escape(w.rstrip("s")), d))
        (strict if n == len(words) else loose).append((score, c))
    strict.sort(key=lambda x: -x[0])
    if len(strict) >= 5 or len(words) == 1:
        return [c for _, c in strict[:limit]]
    # few exact hits: also show codes matching most of the words (e.g. 'fire alarm panel' -> 'fire alarms')
    loose = [x for x in loose if x[0] >= 3 * max(1, len(words) - 1) - 1] or loose
    loose.sort(key=lambda x: -x[0])
    return [c for _, c in (strict + loose)[:limit]]
