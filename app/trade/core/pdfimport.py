"""
Read a table of items out of a PDF (customer PO, vendor quotation, BoQ) for the normal import screen.

Works on PDFs that contain text (made by ERP / Excel / Word). A scanned image has no text: the caller gets a
clear message instead of an empty table. The result is plain rows of cells, so the usual import steps
(header row, column mapping, summary rows, totals check) apply exactly as for Excel.

Method: characters -> words (by spacing) -> lines (by height) -> cells (by wider gaps). The table's
header line (Description / Qty / Rate / Amount...) fixes the columns; every later cell goes to the column
it sits under. Wrapped description lines are joined to the item above them.
"""
import re
from datetime import date
from itertools import accumulate

import pypdfium2 as pdfium

from core.importer import guess_target

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                      "nov", "dec"], 1)}


MOST_CHARS = 60_000                 # a very full A3 page has about 15,000


class PdfImportError(Exception):
    pass


# ------------------------------------------------------------------ characters -> lines
def _page_lines(page, pno):
    """Characters with font-based ("loose") boxes, grouped into lines by their vertical centre."""
    tp = page.get_textpage()
    H = page.get_size()[1]
    chars = []
    if tp.count_chars() > MOST_CHARS:
        raise PdfImportError(f"Page {pno + 1} of this PDF holds far more than a page of words, so it cannot be read. Enter the lines, or use the Excel file.")
    for i in range(tp.count_chars()):
        ch = tp.get_text_range(i, 1)
        if not ch or ch.isspace():
            continue
        l, b, r, t = tp.get_charbox(i, loose=True)
        if r - l <= 0.01 or t - b <= 0.01:
            continue
        chars.append({"c": ch, "l": l, "r": r, "cy": (b + t) / 2, "h": t - b})
    chars.sort(key=lambda c: (-c["cy"], c["l"]))
    lines = []
    for c in chars:
        for ln in reversed(lines[-8:]):
            if abs(ln["cy"] - c["cy"]) < max(ln["h"], c["h"]) * 0.45:
                ln["chars"].append(c)
                break
        else:
            lines.append({"cy": c["cy"], "h": c["h"], "chars": [c], "page": pno})
    for ln in lines:
        ln["chars"].sort(key=lambda c: c["l"])
        ln["y"] = pno * 10000 + (H - ln["cy"])
        ln["h"] = max(c["h"] for c in ln["chars"])
    lines.sort(key=lambda ln: ln["y"])
    return lines


def _text(chars):
    out, prev = "", None
    for c in chars:
        if prev is not None and c["l"] - prev["r"] > c["h"] * 0.16:
            out += " "
        out += c["c"]
        prev = c
    return out.strip()


def _gap_cells(line):
    """Cells split at wide gaps (about a word space x 3) - used to find the header and table rows."""
    cells, cur = [], []
    for c in line["chars"]:
        if cur and c["l"] - cur[-1]["r"] > line["h"] * 0.75:
            cells.append(cur)
            cur = []
        cur.append(c)
    if cur:
        cells.append(cur)
    return [{"text": _text(x), "l": x[0]["l"], "r": x[-1]["r"]} for x in cells]


# ------------------------------------------------------------------ the table
HEADER_TARGETS = {"desc", "qty", "rate", "amount", "unit", "hsn", "sno", "make", "model", "gst_pct", "disc_pct"}


def _header_score(cells):
    found = {t for t in (guess_target(c["text"]) for c in cells) if t in HEADER_TARGETS}
    return len(found) + (2 if "desc" in found else 0) + (1 if found & {"qty", "rate", "amount"} else 0)


NUM_RE = re.compile(r"^[\(\-]?(?:₹|rs\.?|inr)?[\d,]+(?:\.\d+)?\)?%?$", re.I)


def _is_num(s):
    return bool(NUM_RE.match((s or "").replace(" ", "")))


def _columns(lines, head_idx):
    """Columns = x-ranges separated by empty vertical strips that run down the table. Only the header and
    real item rows (two or more numbers) are used, so totals, amount-in-words and terms below the table
    cannot hide a column gap; a centred header or ragged description cannot create one."""
    body = [lines[head_idx]] + [ln for ln in lines[head_idx + 1:head_idx + 400]
                                if sum(1 for c in _gap_cells(ln) if _is_num(c["text"])) >= 2]
    on = lambda v: min(max(float(v), -100.0), 15000.0)  # noqa: E731 - a stray mark far off the page (a page is at most 14,400 wide)
    lo = min(on(c["l"]) for ln in body for c in ln["chars"])
    hi = max(on(c["r"]) for ln in body for c in ln["chars"])
    step = 0.5
    n = int((hi - lo) / step) + 2
    ends = [0] * (n + 1)                                       # +1 where a stretch of a line begins, -1 after its end
    for ln in body:
        upto = -1                                              # letters that lie on one another count once for the line
        for a, b in sorted((int((on(c["l"]) - lo) / step), int((on(c["r"]) - lo) / step)) for c in ln["chars"]):
            a = max(a, upto + 1)
            if b >= a:
                ends[a] += 1
                ends[b + 1] -= 1
                upto = b
    cover = list(accumulate(ends))
    allowed = max(1, int(len(body) * 0.1)) if len(body) >= 8 else 0
    segs, start, k = [], None, 0
    while k < n:
        if cover[k] > allowed:
            if start is None:
                start = k
            k += 1
            continue
        end = k
        while end < n and cover[end] <= allowed:
            end += 1
        if start is not None and ((end - k) * step >= 3.5 or end >= n):   # wider than a word space
            segs.append([lo + start * step, lo + k * step])
            start = None
        k = end
    if start is not None:
        segs.append([lo + start * step, hi])
    return segs


def read_pdf_table(data: bytes, max_pages=40):
    """Returns (rows, info): rows = list of lists of strings (header first); info = notes for the user.
    v5.2.3: the steps are methods of _PdfTable (find the header, the columns, the rows, where the table ends)."""
    try:
        pdf = pdfium.PdfDocument(data)
    except Exception as e:                       # noqa: BLE001
        raise PdfImportError(f"This PDF could not be opened ({e}). If it is password-protected, save an "
                             f"unprotected copy first.") from e
    try:
        return _read(pdf, max_pages)
    finally:
        pdf.close()


def _read(pdf, max_pages):
    lines = []
    for pno in range(min(len(pdf), max_pages)):
        lines += _page_lines(pdf[pno], pno)
    full_text = "\n".join(_text(ln["chars"]) for ln in lines)
    if len(full_text.strip()) < 20:
        raise PdfImportError("This PDF has no text in it - it is a scanned image. Ask for the Excel file or a "
                             "digital PDF, or enter the lines. The scan can still be attached as the PO document.")
    t = _PdfTable(lines)
    rows = t.table_rows()
    info = {"pages": len(pdf), "header": " | ".join(h for h in t.header if h), "columns": len(t.segs),
            "po": read_po_header(full_text), "truncated": len(pdf) > max_pages, "read": min(len(pdf), max_pages)}
    return rows, info


def _header_line(lines):
    best, best_score = None, 0
    for i, ln in enumerate(lines):
        sc = _header_score(_gap_cells(ln))
        if sc > best_score:
            best, best_score = i, sc
    if best is None or best_score < 4:
        raise PdfImportError("No item table was found in this PDF (no header row with Description / Qty / Rate). "
                             "Use the Excel file if you have it, or paste the rows.")
    return best


class _PdfTable:
    def __init__(self, lines):
        self.lines = lines
        self.best = _header_line(lines)
        self.segs = _columns(lines, self.best)
        self._read_header()
        self._join_empty_columns()
        self._roles()

    # ------------------------------------------------------------------ columns
    def seg_of(self, x):
        segs = self.segs
        return min(range(len(segs)), key=lambda i: 0 if segs[i][0] - 1 <= x <= segs[i][1] + 1 else
                   min(abs(x - segs[i][0]), abs(x - segs[i][1])))

    def split(self, ln):
        # whole words go to the column under their middle: a heading or label is never cut in two
        words, cur = [], []
        for c in ln["chars"]:
            if cur and c["l"] - cur[-1]["r"] > c["h"] * 0.16:
                words.append(cur)
                cur = []
            cur.append(c)
        if cur:
            words.append(cur)
        parts = [[] for _ in self.segs]
        for w in words:
            parts[self.seg_of((w[0]["l"] + w[-1]["r"]) / 2)] += w
        return [_text(p) for p in parts]

    def close_words(self, i):
        """A header line split over two lines ("HSN/" above "SAC", "Unit" above "Price"): the line just above
        or below, holding only words."""
        lines, best = self.lines, self.best
        if not 0 <= i < len(lines):
            return None
        ln = lines[i]
        cells = self.split(ln)
        if abs(ln["y"] - lines[best]["y"]) < lines[best]["h"] * 1.8 and any(cells) and \
                not any(_is_num(v) for v in cells if v) and sum(1 for v in cells if v) <= len(self.segs):
            return cells
        return None

    def _read_header(self):
        best = self.best
        header = self.split(self.lines[best])
        above, below = self.close_words(best - 1), self.close_words(best + 1)
        if above:
            header = [(a + " " + h).strip() for a, h in zip(above, header, strict=False)]
        self.first = best
        if below:
            header = [(h + " " + b).strip() for h, b in zip(header, below, strict=False)]
            self.first = best + 1
        self.header = header

    def _join_empty_columns(self):
        """a short description under a centred "Description" header leaves an empty strip between them: a
        column with no header and only words joins the description column next to it"""
        self.targets = [guess_target(h) if h else "" for h in self.header]
        for _ in range(len(self.segs)):
            if not self._join_one():
                break

    def _join_one(self):
        segs, header, targets, first = self.segs, self.header, self.targets, self.first
        for i in range(len(segs)):
            if targets[i]:
                continue
            for j in (i + 1, i - 1):
                if 0 <= j < len(segs) and targets[j] == "desc":
                    vals = [self.split(ln)[i] for ln in self.lines[first + 1:first + 60]]
                    if any(_is_num(v) for v in vals if v):
                        break
                    segs[j] = [min(segs[i][0], segs[j][0]), max(segs[i][1], segs[j][1])]
                    del segs[i]
                    header[j] = header[j] or header[i]
                    del header[i]
                    del targets[i]
                    return True
        return False

    def _roles(self):
        targets = self.targets = [t or "extra" for t in self.targets]
        segs = self.segs
        self.desc_col = targets.index("desc") if "desc" in targets else max(range(len(segs)), key=lambda i: segs[i][1] - segs[i][0])
        self.num_cols = {i for i, t in enumerate(targets) if t in ("qty", "rate", "amount", "gst_pct", "disc_pct")}
        self.qty_cols = {i for i, t in enumerate(targets) if t == "qty"} or self.num_cols
        self.sno_col = targets.index("sno") if "sno" in targets else None
        self.text_join = {i for i, t in enumerate(targets) if t == "desc"}
        self.header_key = re.sub(r"\s+", "", "".join(self.header)).lower()
        self.amt_cols = {i for i, t in enumerate(targets) if t in ("rate", "amount")}

    # ------------------------------------------------------------------ rows
    def fix_sno(self, row):
        # "A. Fire alarm system" starting under S.No: keep the serial there, the words go to the description
        sno_col, desc_col = self.sno_col, self.desc_col
        if sno_col is None or not row[sno_col] or " " not in row[sno_col]:
            return row
        first, rest = row[sno_col].split(" ", 1)
        if re.match(r"^\(?[A-Za-z0-9]{1,3}(\.\d{1,2})?[.)]?$", first):
            row[sno_col] = first
            row[desc_col] = (rest + " " + row[desc_col]).strip()
        else:
            row[desc_col] = (row[sno_col] + " " + row[desc_col]).strip()
            row[sno_col] = ""
        return row

    def _kind(self, row, nums):
        # an item has a quantity AND a rate or amount ("within 3 days" in the terms is not an item)
        has_q = any(row[i] and _is_num(row[i]) for i in self.qty_cols - self.amt_cols)
        has_a = sum(1 for i in self.amt_cols if row[i] and _is_num(row[i]))
        is_item = (has_q and has_a >= 1) if self.qty_cols - self.amt_cols else has_a >= 2
        return "item" if is_item else ("total" if nums else "text")

    def _all_rows(self):
        rows, kinds = [self.header], ["header"]
        last_y, last_h, last_page, has_item = None, None, None, False
        for ln in self.lines[self.first + 1:]:
            row = self.fix_sno(self.split(ln))
            text = " ".join(v for v in row if v)
            if re.sub(r"\s+", "", "".join(row)).lower() == self.header_key:        # header repeated on the next page
                last_y = None
                continue
            if re.match(r"^\s*(page\s*\d+(\s*(of|/)\s*\d+)?|continued.*|contd\.?)\s*$", text, re.I) or len(text) <= 1:
                continue
            nums = [i for i in self.num_cols if row[i] and _is_num(row[i])]
            new_item = bool(nums) or (self.sno_col is not None and bool(row[self.sno_col]))
            close = last_y is not None and ln["page"] == last_page and ln["y"] - last_y < (last_h or ln["h"]) * 1.9
            if not new_item and has_item and close:
                prev = rows[-1]                     # wrapped description (and make / model) of the item above
                for i, v in enumerate(row):
                    if v:
                        prev[i] = (prev[i] + ("\n" if i in self.text_join else " ") + v).strip() if prev[i] else v
            else:
                rows.append(row)
                kinds.append(self._kind(row, nums))
                has_item = kinds[-1] == "item" or (has_item and close)
            last_y, last_h, last_page = ln["y"], ln["h"], ln["page"]
        return rows, kinds

    def table_rows(self):
        """the table ends with the last item and the total lines right under it: terms etc. are left out"""
        rows, kinds = self._all_rows()
        end = max((k for k, t in enumerate(kinds) if t == "item"), default=0) + 1
        while end < len(rows) and _table_tail(" ".join(rows[end]), kinds[end]):
            end += 1
        return rows[:max(end, 2)]


def _table_tail(t, kind):
    """a total / tax / amount-in-words line under the items belongs to the table; terms and notes do not"""
    if kind != "total" and re.search(r"terms|schedule|condition|delivery|payment|warranty|note", t, re.I) or re.search(r"^\W*(terms|schedule|conditions?|delivery\s*(schedule|period|terms)|payment|warranty|notes?)\b", t, re.I):
        return False                     # "Delivery charges" and "Total as per note" with a figure are part of the table
    return bool((kind == "total" and re.search(r"total|gst|cgst|sgst|igst|round|tax|value|amount|freight|"
                                               r"packing|delivery|charges", t, re.I)) or
                (kind == "text" and re.search(r"amount\s+in\s+words|rupees|only", t, re.I)))


# ------------------------------------------------------------------ PO number, date, value, GSTIN
def _iso(dtext):
    s = dtext.strip().replace(",", " ")
    m = re.match(r"^(\d{1,2})[./\-\s]+(\d{1,2})[./\-\s]+(\d{2,4})$", s)
    if m:
        d_, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = re.match(r"^(\d{1,2})[./\-\s]*([A-Za-z]{3,9})[./\-\s]*(\d{2,4})$", s)
        if m:
            d_, mo, y = int(m.group(1)), MONTHS.get(m.group(2)[:3].lower(), 0), int(m.group(3))
        else:
            m = re.match(r"^(\d{4})[./\-](\d{1,2})[./\-](\d{1,2})$", s)
            if not m:
                return ""
            y, mo, d_ = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if y < 100:
        y += 2000
    try:
        return date(y, mo, d_).isoformat()
    except ValueError:
        return ""


DATE_PAT = r"(\d{1,2}[./\-\s]+(?:\d{1,2}|[A-Za-z]{3,9})[./\-\s,]+\d{2,4}|\d{4}[./\-]\d{1,2}[./\-]\d{1,2})"


def read_po_header(text):
    flat = re.sub(r"[ \t]+", " ", text)
    out = {"po_no": "", "po_date": "", "po_value": "", "gstins": []}
    m = re.search(r"(?:purchase\s*order|work\s*order|p\.?\s*o\.?|order)\s*(?:no\.?|number|#)\s*[:.\-]?\s*"
                  r"([A-Z0-9][A-Z0-9/\-_.]{3,40})", flat, re.I)
    if m:
        out["po_no"] = m.group(1).rstrip(".")
    m = re.search(r"(?:p\.?\s*o\.?|order|purchase\s*order)\s*date\s*[:.\-]?\s*" + DATE_PAT, flat, re.I) or \
        re.search(r"\bdate[d]?\s*[:.\-]?\s*" + DATE_PAT, flat, re.I)
    if m:
        out["po_date"] = _iso(m.group(1))
    vals = re.findall(r"(?:grand\s*total|total\s*(?:po|order)?\s*value|net\s*(?:amount|value)|total\s*amount|"
                      r"po\s*value|order\s*value)[^\d\n]{0,25}([\d,]+\.\d{2})", flat, re.I)
    if vals:
        out["po_value"] = max(vals, key=lambda v: float(v.replace(",", ""))).replace(",", "")
    out["gstins"] = list(dict.fromkeys(re.findall(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b", flat)))
    return out
