"""
Excel / CSV / pasted-table importer with strict validation.

Pipeline:  parse (xlsx | csv | paste)  ->  grid of cells + per-cell meta
           detect header row + suggest column mapping
           build_items(mapping)  ->  items + sections, summary rows stripped, flags, totals check
"""
import csv
import io
import logging
import re
import zlib
from decimal import Decimal

from .calc import to_dec, r2, compute, fmt_inr, D0, D100, line_parts
from .textclean import clean_item, clean_text

LOG = logging.getLogger("apex.import")

TARGETS = [
    ("ignore", "— Ignore —"), ("sno", "S.No"), ("desc", "Item / Description"), ("make", "Make / Brand"), ("model", "Model / Part No."),
    ("hsn", "HSN / SAC"), ("qty", "Qty"), ("unit", "Unit"), ("rate", "Rate (Supply)"), ("inst_rate", "Installation Rate"),
    ("part_amt", "Supply / Installation Amount (Apex calculates)"),
    ("disc_pct", "Discount %"), ("disc_amt", "Discount (Amount)"), ("gst_pct", "GST %"),
    ("amount", "Amount (check only)"), ("amount_incl", "Amount incl. GST (check only)"),
    ("extra", "Extra column (show in PDF)"),
]

# order matters: more specific patterns first
HEADER_RULES = [
    ("part_amt", r"(supply|install(ation)?|erection|i\s*&\s*c)\s*(amount|amt|value|total)"),
    ("inst_rate", r"^(?!.*supply).*(install(ation)?|erection|\bi\s*&\s*c\b|labou?r|commissioning)\s*(rate|price|charges?|cost|per\s*unit)?\s*(\(.*\))?\s*$"),
    ("amount_incl", r"(incl|including|with)\.?\s*(of\s*)?(gst|tax)|gross\s*amount|total\s*incl|amount\s*\(incl"),
    ("gst_pct", r"\b(gst|igst|tax)\s*(%|rate|percent|per)|^\s*gst\s*$|^\s*tax\s*$|^\s*gst\s*%"),
    ("disc_pct", r"disc(ount)?\s*%|disc(ount)?\s*\(%\)|^\s*disc(ount)?\.?\s*$"),
    ("disc_amt", r"disc(ount)?\s*(amt|amount|value|rs)"),
    ("sno", r"^\s*(s\.?\s*no|sl\.?\s*no|sr\.?\s*no|s\s*no|serial|item\s*no|#)\.?\s*$"),
    ("hsn", r"\bhsn\b|\bsac\b"),
    ("make", r"\bmakes?\b|\bbrand\b|\boem\b|manufacturer"),
    ("model", r"\bmodel\b|(part|material|item|product)\s*(no|code|number)|\bp/?n\b|cat(alogue)?\.?\s*no|\bsku\b"),
    ("rate", r"unit\s*(price|rate|cost)|\brate\b|\bprice\b|basic\s*rate|unit\s*value"),
    ("unit", r"^\s*(unit|units|uom|u\.o\.m\.?)\s*$"),
    ("qty", r"\bqty\b|quantity|\bqnty\b|^\s*nos\.?\s*$"),
    ("amount", r"amount|\btotal\b|\bvalue\b"),
    ("desc", r"desc|particular|item|material|specification|scope|product|equipment|name"),
]

SUMMARY_RE = re.compile(
    r"(sub[\s\-_]*total|\btotal\b|grand\s*total|net\s*(amount|total|payable|value)|\bcgst\b|\bsgst\b|"
    r"\bigst\b|\butgst\b|gst\s*@|gst\s*(amount|value)|^\s*gst\s*$|\btax(es)?\b|round(ed)?[\s\-]*off|"
    r"amount\s+in\s+words|rupees\b.*\bonly\b|less\s*:?\s*(special\s*)?discount|taxable\s*(value|amount)|"
    r"carried\s*(forward|over)|brought\s*forward|\bc/?f\b|\bb/?f\b)", re.I)


# a line with a quantity or a rate is an item, whatever words are in it ("GST billing software", "Total station"), unless it begins as a total does
SUMMARY_START = re.compile(r"^\W*(?:[A-Za-z0-9]{1,3}[.)]?\s+)?(?:add|less|plus)?\s*:?\s*(?:sub[\s\-_]*total|grand\s*total|gross\s*(?:total|amount)|net\s*(?:amount|total|payable|value)|total\b(?!\s*station)|[cs]gst\b|igst\b|utgst\b|gst\s*(?:@|amount|value|\d|$)|tax(?:es)?\s*(?:@|amount|\d|$)|round(?:ed)?[\s\-]*off|amount\s+in\s+words|taxable\s*(?:value|amount)|carried\s*(?:forward|over)|brought\s*forward|[cb]/?f\b)", re.I)


# ------------------------------------------------------------------ parsing
def _cell_meta():
    return {"pct": False, "formula_nocache": False, "bold": False}


MAX_ROWS, MAX_FILL = 20000, 200_000
MAX_UNPACKED, TOO_LARGE = 100_000_000, "This Excel file is too large to read. Copy the sheet you need into a new file and try again."


def check_zip(data):
    """An Excel file is a zip. One that unpacks to an unreasonable size is refused before it is opened."""
    import zipfile
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            parts, size = z.infolist(), 0
            if len(parts) <= 5000 and sum(p.file_size for p in parts) <= MAX_UNPACKED:
                for p in parts:                          # what the file says about its size is not believed: it is unpacked once, and thrown away
                    with z.open(p) as f:
                        while got := f.read(1 << 20):
                            size += len(got)
                            if size > MAX_UNPACKED:
                                raise ValueError(TOO_LARGE)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, RuntimeError, EOFError, OSError, zlib.error):
        raise ValueError("This is not a readable Excel file. Open it in Excel, save it as .xlsx and try again.") from None
    if len(parts) > 5000 or sum(p.file_size for p in parts) > MAX_UNPACKED:
        raise ValueError(TOO_LARGE)


def parse_xlsx(data: bytes, sheet_name=None):
    import openpyxl
    check_zip(data)
    wb_v = openpyxl.load_workbook(io.BytesIO(data), data_only=True)        # the values Excel last calculated
    wb_f = openpyxl.load_workbook(io.BytesIO(data), data_only=False)       # the formulas (to spot cells with no value)
    try:
        return _parse_xlsx(wb_v, wb_f, sheet_name)
    finally:
        wb_v.close()
        wb_f.close()


def _parse_xlsx(wb_v, wb_f, sheet_name):
    sheets = wb_v.sheetnames
    if not sheet_name or sheet_name not in sheets:
        # choose the sheet with the most numeric cells
        best, score = sheets[0], -1
        for n in sheets:
            ws = wb_v[n]
            s = 0
            for row in ws.iter_rows(max_row=min(ws.max_row, 400)):
                for c in row:
                    if isinstance(c.value, (int, float)):
                        s += 1
            if s > score:
                best, score = n, s
        sheet_name = best
    ws_v, ws_f = wb_v[sheet_name], wb_f[sheet_name]
    rows, meta, src = [], [], []
    max_col = min(ws_v.max_column, 30)
    from openpyxl.utils import get_column_letter
    hidden_cols = {c for c in range(1, max_col + 1)
                   if ws_v.column_dimensions[get_column_letter(c)].hidden}
    stats = {"hidden_rows": 0, "hidden_cols": len(hidden_cols), "merged_filled": 0}
    # merged cells: text is copied down into every row of the merge (a Make or Unit written once for a block);
    # a number merged down several rows is one price for those rows - kept once and offered as "merge into one line"
    fill, price_rows, shares = {}, [], set()
    for rng in ws_v.merged_cells.ranges:
        top = ws_v.cell(rng.min_row, rng.min_col).value
        if rng.max_row == rng.min_row or top is None:
            continue
        share = "%" in (ws_v.cell(rng.min_row, rng.min_col).number_format or "")      # 18% written once for a block is the rate of each row
        if isinstance(top, (int, float)) and not isinstance(top, bool) and not share:
            price_rows.append((rng.min_row, rng.max_row))
            continue
        for rr in range(rng.min_row + 1, min(rng.max_row, MAX_ROWS) + 1):
            if len(fill) < MAX_FILL:
                fill[(rr, rng.min_col)] = top
                if share:
                    shares.add((rr, rng.min_col))
    for r_idx in range(1, min(ws_v.max_row, MAX_ROWS) + 1):
        if ws_v.row_dimensions[r_idx].hidden:
            stats["hidden_rows"] += 1
            continue
        rv, rm = [], []
        for c_idx in range(1, max_col + 1):
            if c_idx in hidden_cols:
                continue
            cv = ws_v.cell(r_idx, c_idx)
            cf = ws_f.cell(r_idx, c_idx)
            m = _cell_meta()
            fmt = cv.number_format or ""
            if "%" in fmt or (r_idx, c_idx) in shares:
                m["pct"] = True
            if cf.data_type == "f" and cv.value is None:
                m["formula_nocache"] = True
            try:
                m["bold"] = bool(cv.font and cv.font.b)
            except Exception as e:          # a damaged style record: the cell is read as not bold
                LOG.debug("cell font unreadable: %s", e)
            v = cv.value
            if cv.data_type == "e":                    # #REF!, #DIV/0! or #N/A is no text and no number
                v, m["formula_error"] = None, True
            if v is None and (r_idx, c_idx) in fill:
                v = fill[(r_idx, c_idx)]
                stats["merged_filled"] += 1
            if hasattr(v, "isoformat"):
                v = v.isoformat()[:10]
            rv.append(v)
            rm.append(m)
        rows.append(rv)
        meta.append(rm)
        src.append(r_idx)
    return _trim(rows, meta, sheets, sheet_name, src=src, stats=stats, price_rows=price_rows)


def parse_csv(data: bytes):
    text = ""
    for enc in ("utf-8-sig", "cp1252", "latin-1"):        # latin-1 reads any bytes, so text is always set
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = [list(r) for r in csv.reader(io.StringIO(text), dialect)]
    return _from_text_rows(rows)


def parse_paste(text: str):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if "\t" in text:
        rows = _split_tsv(text)
    else:  # fall back: 2+ spaces or | as separator (e.g. pasted from some PDFs / Word)
        rows = [re.split(r"\s*\|\s*|\s{2,}", ln.strip().strip("|")) for ln in text.split("\n")]
    return _from_text_rows(rows)


def _split_tsv(text):
    """Cells pasted from Excel. A cell with a line break comes in quotes, with its own quotes doubled. Any other quote is an inch mark: 19" rack."""
    rows, row, i = [], [], 0
    cell = re.compile(r'"((?:[^"\t]|"")*)"(?=[\t\n]|\Z)|([^\t\n]*)')
    while i <= len(text):
        m = cell.match(text, i)
        row.append(m[1].replace('""', '"') if m[1] is not None else m[2])
        i = m.end()
        if i >= len(text):
            break
        if text[i] == "\n":
            rows.append(row)
            row = []
        i += 1
        if i == len(text) and text[i - 1] == "\n":
            return rows
    return [*rows, row]


def _from_text_rows(rows):
    meta = []
    out = []
    # (cleaning happens in _trim, for every source)
    for r in rows:
        rr, mm = [], []
        for v in r:
            m = _cell_meta()
            s = (v or "").strip()
            if s.endswith("%"):
                m["pct_text"] = True
            rr.append(s if s != "" else None)
            mm.append(m)
        out.append(rr)
        meta.append(mm)
    return _trim(out, meta, [], None)


_DECOR = re.compile(r"^[\s\-=_*.~·•]+$")
_MONEY_TEXT = re.compile(r"^\s*(?:₹|rs\.?|inr\.?)?\s*(-?[\d,]*\d(?:\.\d+)?)\s*(?:/-)?\s*$", re.I)


def clean_grid(rows, meta, src):
    """Tidy a sheet before anything reads it. Returns the cleaned rows, meta, original row numbers and counts.
    * every text cell: odd and repeated spaces, tabs, invisible characters, Excel line-break codes, blank lines
    * cells holding only spaces or a line of dashes / dots become empty
    * amounts typed as text ("₹ 1,20,000.00", "5,000/-") become numbers
    * rows and columns with nothing left in them are removed (anywhere, not only at the end)"""
    st = {"tidied": 0, "text_numbers": 0, "blank_rows": 0, "empty_cols": 0}
    out = []
    for r in rows:
        rr = []
        for v in r:
            if isinstance(v, str):
                t = clean_text(v)
                if _DECOR.match(t or " "):
                    t = ""
                if t != v:
                    st["tidied"] += 1
                money = _MONEY_TEXT.match(t) if t else None
                if money and ("," in t or re.search(r"₹|rs|inr|/-", t, re.I)):
                    n = money[1].replace(",", "")                # the figure alone: the dot of "Rs." is not a decimal point
                    try:
                        t = float(n) if "." in n else int(n)
                        if isinstance(t, float) and t.is_integer():
                            t = int(t)
                        st["text_numbers"] += 1
                    except ValueError:
                        pass
                v = t if t != "" else None
            rr.append(v)
        out.append(rr)
    width = max((len(r) for r in out), default=0)
    keep_c = [c for c in range(width) if any(c < len(r) and r[c] not in (None, "") for r in out)]
    last = max(keep_c, default=-1)
    st["empty_cols"] = len([c for c in range(last + 1) if c not in keep_c])     # empty columns between data
    rows2, meta2, src2 = [], [], []
    for r, m, s_ in zip(out, meta, src, strict=False):
        if all(v in (None, "") for v in r):
            continue
        rows2.append([r[c] if c < len(r) else None for c in keep_c])
        meta2.append([m[c] if c < len(m) else _cell_meta() for c in keep_c])
        src2.append(s_)
    first, lastrow = (src2[0], src2[-1]) if src2 else (0, 0)
    st["blank_rows"] = sum(1 for s_ in src if first <= s_ <= lastrow) - len(src2)   # blank rows inside the table
    return rows2, meta2, src2, st


def _trim(rows, meta, sheets, sheet, src=None, stats=None, price_rows=None):
    src = src or list(range(1, len(rows) + 1))
    rows, meta, src, st = clean_grid(rows, meta, src)
    st.update(stats or {})
    width = max((len(r) for r in rows), default=0)
    rows = [(r + [None] * width)[:width] for r in rows]
    meta = [(m + [_cell_meta() for _ in range(width)])[:width] for m in meta]
    header_idx, mapping = detect_header(rows)
    pos = {s_: i for i, s_ in enumerate(src)}
    groups = []
    for a, b in price_rows or []:
        g = [pos[x] for x in range(a, b + 1) if x in pos]
        if len(g) > 1 and g[0] > header_idx:
            groups.append(g)
    return {"sheets": sheets, "sheet": sheet, "rows": rows, "meta": meta, "src": src,
            "header_row": header_idx, "mapping": mapping, "width": width, "cleaned": st, "price_groups": groups}


def cleaned_rows(parsed):
    """The cleaned table as plain values, for saving a cleaned copy of the file."""
    return [list(r) for r in parsed["rows"]]


# ------------------------------------------------------------------ header detection
def guess_target(header_text):
    h = str(header_text or "").strip().lower()
    if not h:
        return "ignore"
    for target, pat in HEADER_RULES:
        if re.search(pat, h, re.I):
            return target
    return "extra"


def detect_header(rows):
    best_idx, best_score = -1, 0
    for i, r in enumerate(rows[:40]):
        score = 0
        for v in r:
            if isinstance(v, str) and v.strip() and len(v) < 60:
                t = guess_target(v)
                if t not in ("extra", "ignore"):
                    score += 1
        if score > best_score:
            best_idx, best_score = i, score
    if best_score < 2:
        best_idx = -1
    width = max((len(r) for r in rows), default=0)
    mapping = []
    used = set()
    for c in range(width):
        if best_idx >= 0:
            t = guess_target(rows[best_idx][c])
            if t in used and t not in ("extra", "ignore", "part_amt"):
                t = "extra"      # one column per field; a second description-like column (e.g. Scope) stays its own column
            if t == "ignore" and _column_has_data(rows, best_idx, c):
                t = "extra"      # unnamed column that holds data: keep it (user can name or ignore it)
            used.add(t)
        else:
            t = "ignore"
        mapping.append(t)
    if best_idx < 0 and width:
        mapping = _guess_mapping_by_content(rows)
    return best_idx, mapping


def _column_has_data(rows, header_idx, c):
    for r in rows[header_idx + 1: header_idx + 60]:
        if c < len(r) and r[c] not in (None, ""):
            return True
    return False


def _guess_mapping_by_content(rows):
    """No header row: guess by data shape (text column = desc, numeric columns = qty, rate, amount)."""
    width = max((len(r) for r in rows[:100]), default=0)
    kinds = []
    for c in range(width):
        nums = texts = 0
        for r in rows[:100]:
            v = r[c] if c < len(r) else None
            if v in (None, ""):
                continue
            if to_dec(v) is not None:
                nums += 1
            else:
                texts += 1
        kinds.append("num" if nums > texts else ("text" if texts else "empty"))
    mapping = ["ignore"] * max((len(r) for r in rows), default=0)
    text_cols = [i for i, k in enumerate(kinds) if k == "text"]
    num_cols = [i for i, k in enumerate(kinds) if k == "num"]
    if text_cols:
        longest = max(text_cols, key=lambda i: sum(len(str(r[i] or "")) for r in rows[:100] if i < len(r)))
        mapping[longest] = "desc"
    if num_cols and num_cols[0] == 0:
        mapping[0] = "sno"
        num_cols = num_cols[1:]
    for t, i in zip(["qty", "rate", "amount"], num_cols, strict=False):
        mapping[i] = t
    return mapping


# ------------------------------------------------------------------ build items
def _pct_value(v, m, col_all_fractions):
    """Return a percentage number (18 for 18%) from a cell, handling Excel % formats."""
    d = to_dec(v)
    if d is None:
        return None, None
    if isinstance(v, str) and v.strip().endswith("%"):
        return d, None                                   # typed with its sign, so it says what it means, whatever the cell's format
    if m.get("pct"):
        return r2(d * D100) if d <= 5 else d, None       # Excel keeps 18% as 0.18 and 150% as 1.5; a cell showing 1800% was meant as 18
    if col_all_fractions and D0 < d < 1:
        return r2(d * D100), "fraction"
    return d, None


def build_items(parsed, header_row, mapping, options=None):
    """Turn the parsed sheet into Apex lines: items, sections and sub-sections; summary rows (totals) are taken
    out and kept to cross-check; every doubtful row gets a flag. The person's choices from the preview (rows deleted,
    re-typed or merged) are applied. v5.2.3: the work is done by _ItemBuilder, one method per kind of row."""
    b = _ItemBuilder(parsed, header_row, mapping, options or {})
    for ridx in range(header_row + 1, len(b.rows)):
        b.row(ridx)
    return b.result()


class _ItemBuilder:
    def __init__(self, parsed, header_row, mapping, options):
        self.no_qty_mode = options.get("no_qty_rows", "section")      # 'section' | 'append'
        self.default_gst = to_dec(options.get("default_gst"), Decimal(18))
        self.tax_mode = options.get("tax_mode", "INTRA")
        self.rows, self.meta = parsed["rows"], parsed["meta"]
        self.src = parsed.get("src") or list(range(1, len(self.rows) + 1))
        self.header_row, self.mapping, self.width = header_row, mapping, len(mapping)
        # the person's own choices in the preview: delete a row, or make it an item / section / sub-section
        self.over = {int(k): v for k, v in (options.get("row_over") or {}).items()}
        self.merges = [sorted({int(x) for x in g if str(x).isdigit() and header_row < int(x) < len(parsed["rows"])}) for g in (options.get("merges") or []) if len(g) > 1]
        taken = set()                                                # a row is in one group at most, or its price would count twice
        for n, g in enumerate(self.merges):
            self.merges[n] = [x for x in g if x not in taken]
            taken.update(g)
        self.merges = [g for g in self.merges if len(g) > 1]
        self.merge_of = {x: gi for gi, g in enumerate(self.merges) for x in g}
        self.kinds = {}
        self.last_head = {"level": 0, "since_items": True}
        self.cols = {}
        for i, t in enumerate(mapping):
            self.cols.setdefault(t, []).append(i)
        gst_vals = [v for v in self.col_vals("gst_pct") if v != 0]
        known = {Decimal(x) for x in ("3", "5", "6", "9", "12", "14", "18", "28", "40")}
        self.gst_all_frac = bool(gst_vals) and all(v < 1 for v in gst_vals) and any(v * 100 in known for v in gst_vals)      # 0.25 and 0.1 are real GST rates
        disc_vals = [v for v in self.col_vals("disc_pct") if v != 0]
        self.disc_all_frac = bool(disc_vals) and all(D0 < v < 1 for v in disc_vals) and any(v not in (Decimal("0.25"), Decimal("0.5"), Decimal("0.75")) for v in disc_vals)      # 0.1 and 0.125 are shares; a quarter, half or three quarters alone may well be meant as that much of one percent
        self.extra_headers = self._extra_headers()
        self.items, self.flags, self.removed, self.found_totals = [], [], [], []
        self.notes = self._notes()

    # ------------------------------------------------------------------ set-up
    def col_vals(self, target):
        """numeric values of a column, skipping cells already marked as % (format or '18%' text)"""
        out = []
        for ri in range(self.header_row + 1, len(self.rows)):
            r, m = self.rows[ri], self.meta[ri]
            for i in self.cols.get(target, []):
                if i < len(r) and to_dec(r[i]) is not None:
                    mm = m[i] if i < len(m) else {}
                    if mm.get("pct") or mm.get("pct_text"):
                        continue
                    out.append(to_dec(r[i]))
        return out

    def _extra_headers(self):
        if self.header_row < 0:
            return [f"Col {i + 1}" for i in self.cols.get("extra", [])]
        return [str(self.rows[self.header_row][i] or f"Col {i + 1}").strip() for i in self.cols.get("extra", [])]

    def _notes(self):
        notes = []
        if self.gst_all_frac:
            notes.append("GST column was stored as fractions (e.g. 0.18) - converted to percentages (18%).")
        if self.disc_all_frac:
            notes.append("Discount column was stored as fractions (e.g. 0.1) - converted to percentages (10%).")
        if "rate" not in self.cols:
            notes.append("No Rate column is chosen: items come in with rate 0. Fill in the rates after importing "
                         "(or pick the Rate column above if the sheet has one).")
        return notes

    def first(self, r, m, target):
        for i in self.cols.get(target, []):
            if i < len(r) and r[i] not in (None, ""):
                return r[i], m[i], i
        return None, _cell_meta_dummy, None

    def flag(self, src_row, level, msg):
        self.flags.append({"row": src_row, "level": level, "msg": msg})

    # ------------------------------------------------------------------ headings
    def _head_level(self, r, forced):
        sno = next((str(r[i]).strip() for i in self.cols.get("sno", []) if r[i] not in (None, "")), "")
        if forced:
            return 2 if forced == "sub" else 1
        if re.match(r"^[A-Za-z0-9]{1,3}\s*[.\-]\s*[A-Za-z0-9]{1,3}", sno):
            return 2                      # 1.1, A.1, A-2 ... a sub-section
        if re.match(r"^([A-Z]|[IVX]{1,5}|\d{1,3})[.)]?$", sno):
            return 1
        if not self.last_head["since_items"] or self.last_head["level"] == 2:
            return 2                      # straight under another heading, or carrying on a run of sub-sections
        return 1

    def heading(self, text, ridx, src_row, r, forced=None):
        level = self._head_level(r, forced)
        it = {"type": "section", "desc": text, "src_row": src_row, "_ri": ridx}
        if level == 2:
            it["level"] = 2
        self.items.append(it)
        self.last_head.update(level=level, since_items=False)
        self.kinds[ridx] = "sub" if level == 2 else "section"

    # ------------------------------------------------------------------ one row of the sheet
    def row(self, ridx):
        w = self.width
        r = self.rows[ridx] + [None] * (w - len(self.rows[ridx]))
        m = self.meta[ridx] + [{}] * (w - len(self.meta[ridx]))
        src_row = self.src[ridx]
        wrong = any(x.get("formula_error") and self.mapping[i] != "ignore" for i, x in enumerate(m[:w]))
        if all(v in (None, "") for v in r) and not wrong:
            return
        ov = self.over.get(ridx)
        if ov == "del":
            self.kinds[ridx] = "del"
            return
        nocache = [i for i in range(w) if m[i].get("formula_nocache") and self.mapping[i] != "ignore"]
        desc = " - ".join(p for p in (str(r[i]).strip() for i in self.cols.get("desc", []) if r[i] not in (None, "")) if p)
        qty, rate = to_dec(self.first(r, m, "qty")[0]), to_dec(self.first(r, m, "rate")[0])
        if rate is None and to_dec(self.first(r, m, "inst_rate")[0]) is not None:
            rate = D0                     # installation only: still an item
        amt = to_dec(self.first(r, m, "amount")[0])
        amt_incl = to_dec(self.first(r, m, "amount_incl")[0])
        # label used for summary detection: all text cells in the row
        label = " ".join(str(v) for v in r if isinstance(v, str) and v.strip())
        if ov in ("section", "sub"):
            self.heading(desc or label, ridx, src_row, r, ov)
            return
        if self._summary(ridx, r, src_row, label, qty, rate, ov):
            return
        if wrong:
            self.flag(src_row, "error", "A formula in this row shows an Excel error, such as #REF!. That cell was left blank. Correct it in Excel and import again, or enter the value here.")
        if nocache and (qty is None or rate is None):
            self.flag(src_row, "error", "Excel formula has no saved value - open the file in Excel, press Save, then import again.")
        if qty is None and rate is None and ov != "item" and ridx not in self.merge_of:
            self._no_qty(ridx, r, m, src_row, desc, label, amt)
            return
        self._item_row(ridx, r, m, src_row, desc or label, qty, rate, amt, amt_incl, nocache)

    def _summary(self, ridx, r, src_row, label, qty, rate, ov):
        """a Total / Sub-total row: taken out, its value kept to check the app's own totals"""
        bare = qty is None and rate is None
        if not (SUMMARY_RE.search(label) and (bare or (qty is None or rate is None) and SUMMARY_START.search(label)) and ov != "item" and ridx not in self.merge_of):
            return False
        self.kinds[ridx] = "summary"
        cols = self.cols
        nums = [to_dec(r[i]) for i in (cols.get("amount", []) + cols.get("amount_incl", [])) if to_dec(r[i]) is not None]
        if not nums:
            nums = [to_dec(v) for v in r if to_dec(v) is not None and not isinstance(v, str)] or \
                   [to_dec(v) for v in r if to_dec(v) is not None]
        val = nums[-1] if nums else None
        self.removed.append({"row": src_row, "label": label[:80], "value": str(val) if val is not None else ""})
        if val is not None:
            self.found_totals.append({"row": src_row, "label": label[:80], "value": val, "item_pos": len(self.items)})
        return True

    def _no_qty(self, ridx, r, m, src_row, desc, label, amt):
        """no Qty and no Rate: an amount-only line (1 Lot), a heading, or text carrying on the line above"""
        if amt is not None and desc:
            self.items.append(self._new(desc, r, m, Decimal(1), amt, src_row, unit="Lot"))
            self.flag(src_row, "warn", f"Only an amount was given - taken as 1 Lot x {fmt_inr(amt)}. Please check.")
            self.items[-1]["_ri"] = ridx
            self.kinds[ridx] = "item"
            self.last_head["since_items"] = True
            return
        text = desc or label
        if not text:
            self.kinds[ridx] = "blank"
        elif self.no_qty_mode == "append" and self.items and self.items[-1]["type"] == "item":
            self.items[-1]["desc"] += "\n" + text
            self.kinds[ridx] = "append"
        else:
            self.heading(text, ridx, src_row, r)

    def _new(self, text, r, m, qty, rate, src_row, unit=None):
        it = _item(text, r, m, self.cols, qty, rate, self.default_gst, self.gst_all_frac, self.disc_all_frac, src_row, unit)
        if it["gst_pct"] is None:                                    # words where the rate should be, such as NA or TBD
            said = next(str(r[i]).strip() for i in self.cols["gst_pct"] if r[i] not in (None, ""))
            it["gst_pct"] = D0 if re.match(r"nil|exempt|zero", said, re.I) else self.default_gst
            self.flag(src_row, "warn", f"GST is '{said[:30]}' in the sheet, which is not a rate. {it['gst_pct']:f}% is used: please check.")
        return it

    def _item_row(self, ridx, r, m, src_row, text, qty, rate, amt, amt_incl, nocache):
        merged = ridx in self.merge_of
        if nocache and qty is not None and rate is not None:
            self.flag(src_row, "info", "A formula cell (e.g. Amount) has no saved value in Excel, so it could not be "
                                       "cross-checked. The app calculated it from Qty x Rate.")
        if ((qty is None and "qty" in self.cols) or (rate is None and "rate" in self.cols)) and not merged:
            self.flag(src_row, "warn", f"{'Qty' if qty is None else 'Rate'} is blank - row imported with 0; please fill it in."
                      + (" If one price covers this and the rows around it, select them and choose "
                         "Merge into one line." if rate is None and qty is not None else ""))
        it = self._new(text, r, m, qty if qty is not None else (D0 if not merged else Decimal(1)), rate or D0, src_row)
        it["_ri"] = ridx
        it["_amt"] = amt
        self.items.append(it)
        self.kinds[ridx] = "merged" if merged else "item"
        self.last_head["since_items"] = True
        self._check_amounts(it, src_row, amt, amt_incl, merged)

    def _check_amounts(self, it, src_row, amt, amt_incl, merged):
        """verify Qty x Rate (- discount) against the sheet's Amount and Amount incl. GST"""
        base, disc, net, both = line_parts(it)
        if both:
            self.flag(src_row, "warn", "Both Discount % and Discount amount are filled: only the % is used "
                                       "(the amount is usually the same discount). Clear one column if not.")
        gst = to_dec(it["gst_pct"], D0)
        if amt is not None and not merged:
            tol = max(Decimal(1), abs(net) * Decimal("0.0005"))
            if abs(amt - net) > tol:
                if abs(amt - base) <= tol and disc:
                    msg = (f"Imported Amount {fmt_inr(amt)} is before discount; app uses "
                           f"{fmt_inr(net)} after discount.")
                elif abs(amt - r2(net * (1 + gst / D100))) <= tol:
                    msg = (f"Imported Amount {fmt_inr(amt)} appears to INCLUDE GST. App uses base "
                           f"{fmt_inr(net)} (Qty x Rate) and adds GST separately.")
                else:
                    msg = (f"Qty x Rate = {fmt_inr(net)} but the sheet's Amount is {fmt_inr(amt)} "
                           f"(difference {fmt_inr(amt - net)}). The app uses Qty x Rate.")
                self.flag(src_row, "warn", msg)
        if amt_incl is not None:
            exp = r2(net * (1 + gst / D100))
            if abs(amt_incl - exp) > max(Decimal(1), exp * Decimal("0.0005")):
                self.flag(src_row, "warn", f"Amount incl. GST in sheet {fmt_inr(amt_incl)} vs calculated {fmt_inr(exp)}.")

    # ------------------------------------------------------------------ the result
    def result(self):
        items, kinds = self.items, self.kinds
        for n, it in enumerate(items):
            it["_n"] = n
        if self.merges:              # rows the person merged into one line (one price for several items)
            items = _merge_lines(items, self.merges, self.src, self.flags, kinds)
        for it in items:             # tidy text pasted from Excel / Word / datasheets
            clean_item(it)
            it.pop("_ri", None)
            it.pop("_amt", None)
        at = [it.pop("_n", 0) for it in items]
        for t in self.found_totals:  # a total stands after the same items as before, also when some became one line
            t["item_pos"] = sum(1 for n in at if n < t["item_pos"])
        totals_check = _check_totals(items, self.found_totals, self.tax_mode)   # totals in the sheet vs the app's
        return {"items": [_jsonable(i) for i in items], "flags": self.flags, "removed": self.removed,
                "row_kinds": {str(k): v for k, v in kinds.items()},
                "deleted": sum(1 for v in kinds.values() if v == "del"),
                "sub_count": sum(1 for i in items if i["type"] == "section" and i.get("level") == 2),
                "totals_check": totals_check, "notes": self.notes, "extra_headers": self.extra_headers,
                "item_count": sum(1 for i in items if i["type"] == "item"),
                "section_count": sum(1 for i in items if i["type"] == "section")}


_cell_meta_dummy: dict = {}


def _merge_lines(items, merges, src, flags, kinds):
    """Each group of rows becomes ONE line: 1 Lot, priced at the group's total, the rows listed in its description."""
    out, done = [], set()
    by_ri = {}
    for it in items:
        if "_ri" in it:
            by_ri.setdefault(it["_ri"], it)
    for it in items:
        ri = it.get("_ri")
        g = next((g for g in merges if ri in g), None)
        if g is None:
            out.append(it)
            continue
        gi = merges.index(g)
        if gi in done:
            continue
        done.add(gi)
        parts = [by_ri[x] for x in g if x in by_ri]
        heads = [p for p in parts if p["type"] == "section"]
        lines = [p for p in parts if p["type"] == "item"]
        if not lines:
            out.extend(parts)
            continue
        total = D0
        for p in lines:
            worth = line_parts(p)[2]                  # supply and installation, less its discount
            total += worth if worth or p.get("_amt") is None else p["_amt"]
        rows_txt = f"{src[g[0]]}" + (f"-{src[g[-1]]}" if g[-1] != g[0] else "")
        body = []
        for p in lines:
            q = to_dec(p["qty"], D0)
            qty_txt = f" - {format(q.normalize(), 'f')} {p.get('unit') or ''}".rstrip() if q and not (q == 1 and len(lines) == 1) else ""
            d = (p["desc"] or "").strip().split("\n")
            body.append("• " + d[0] + qty_txt + ("\n" + "\n".join(d[1:]) if len(d) > 1 else ""))
        title = heads[0]["desc"].strip() if heads else ""
        first = lines[0]
        merged = dict(first)
        merged.update({"desc": (title + "\n" if title else "") + "\n".join(body), "qty": Decimal(1), "unit": "Lot",
                       "rate": total, "disc_pct": None, "disc_amt": None, "src_row": first["src_row"],
                       "make": ", ".join(dict.fromkeys(p["make"] for p in lines if p.get("make"))),
                       "model": ", ".join(dict.fromkeys(p["model"] for p in lines if p.get("model")))})
        merged.pop("_ri", None)
        merged.pop("inst_rate", None)                 # it is in the total already
        for x in g:
            kinds[x] = "merged"
        hsns = list(dict.fromkeys(p["hsn"] for p in lines if p.get("hsn")))
        gsts = list(dict.fromkeys(str(to_dec(p["gst_pct"], D0)) for p in lines))
        merged["hsn"] = hsns[0] if hsns else ""
        flags.append({"row": first["src_row"], "level": "info" if total else "warn",
                      "msg": (f"Rows {rows_txt} merged into one line: 1 Lot at {fmt_inr(total)}."
                              if total else f"Rows {rows_txt} merged into one line, but no price was found in them: "
                                            "enter the rate after importing.")})
        if len(hsns) > 1:
            flags.append({"row": first["src_row"], "level": "warn",
                          "msg": f"The merged rows had different HSN/SAC codes ({', '.join(hsns)}); {hsns[0]} is used. Check it."})
        if len(gsts) > 1:
            flags.append({"row": first["src_row"], "level": "warn",
                          "msg": f"The merged rows had different GST rates ({', '.join(g_ + '%' for g_ in gsts)}); "
                                 f"{gsts[0]}% is used. A tax invoice needs one rate per line: check it."})
        out.append(merged)
    return out


def _item(desc, r, m, cols, qty, rate, default_gst, gst_frac, disc_frac, src_row, unit=None):
    def get(target):
        for i in cols.get(target, []):
            if r[i] not in (None, ""):
                return r[i], m[i]
        return None, {}

    gv, gm = get("gst_pct")
    gst, _ = _pct_value(gv, gm, gst_frac) if gv is not None else (default_gst, None)
    dv, dm = get("disc_pct")
    dpct, _ = _pct_value(dv, dm, disc_frac) if dv is not None else (None, None)
    damt = to_dec(get("disc_amt")[0])
    hsn = get("hsn")[0]
    if isinstance(hsn, float) and hsn.is_integer():
        hsn = int(hsn)
    extras = []
    for i in cols.get("extra", []):
        v = r[i]
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        extras.append("" if v is None else str(v))
    make = get("make")[0]
    model = get("model")[0]
    if isinstance(model, float) and model.is_integer():
        model = int(model)
    inst = to_dec(get("inst_rate")[0])
    return {"type": "item", "desc": str(desc).strip(), "make": "" if make is None else str(make).strip(),
            **({"inst_rate": inst} if inst else {}),
            "model": "" if model is None else str(model).strip(),
            "hsn": "" if hsn is None else str(hsn).strip(), "qty": qty, "unit": unit or str(get("unit")[0] or "Nos").strip(),
            "rate": rate, "disc_pct": dpct, "disc_amt": damt, "gst_pct": gst, "extras": extras,
            "src_row": src_row}


def _jsonable(i):
    out = {}
    for k, v in i.items():
        if isinstance(v, Decimal):
            out[k] = format(v.normalize(), "f") if v == v.to_integral() else str(v)
        else:
            out[k] = v
    for k in ("disc_pct", "disc_amt"):
        if out.get(k) is None:
            out[k] = ""
    return out


def _check_totals(items, found_totals, tax_mode):
    if not found_totals:
        return {"found": 0, "results": [], "mismatch": False}
    res = compute({"items": [_jsonable(i) for i in items], "tax_mode": tax_mode, "round_off": True})
    res_no_round = compute({"items": [_jsonable(i) for i in items], "tax_mode": tax_mode, "round_off": False})
    total_tax = Decimal(res["total_tax"])
    candidates = {
        "Sub Total": Decimal(res["subtotal"]),
        "Gross (before line discounts)": Decimal(res["gross"]),
        "Total GST": total_tax,
        "CGST/SGST (half of GST)": r2(total_tax / 2),
        "Total before round-off": Decimal(res_no_round["grand_total"]),
        "Grand Total": Decimal(res["grand_total"]),
    }
    for tr in res["tax_rows"]:
        candidates[tr["label"]] = Decimal(tr["amount"])
    # running / section sums
    results = []
    mismatch = False
    prev_pos = 0
    for ft in found_totals:
        pos = ft["item_pos"]
        sec = sum((line_parts(i)[2] for i in items[prev_pos:pos] if i["type"] == "item"), D0)
        run = sum((line_parts(i)[2] for i in items[:pos] if i["type"] == "item"), D0)
        local = dict(candidates)
        local["Section total (rows above)"] = sec
        local["Running total (all rows above)"] = run
        v = ft["value"]
        match = None
        for name, cv in local.items():
            if abs(cv - v) <= Decimal(1):
                match = name
                break
        if match is None:
            # closest for the message
            name, cv = min(local.items(), key=lambda kv: abs(kv[1] - v))
            mismatch = True
            results.append({"row": ft["row"], "label": ft["label"], "sheet_value": fmt_inr(v), "ok": False,
                            "msg": f"No app total matches. Closest: {name} = {fmt_inr(cv)} (difference {fmt_inr(v - cv)})."})
        else:
            results.append({"row": ft["row"], "label": ft["label"], "sheet_value": fmt_inr(v), "ok": True,
                            "msg": f"Matches app's {match}."})
        if match in ("Section total (rows above)", "Running total (all rows above)") or match is None:
            prev_pos = pos
    return {"found": len(found_totals), "results": results, "mismatch": mismatch,
            "app_subtotal": fmt_inr(Decimal(res["subtotal"])), "app_grand_total": fmt_inr(Decimal(res["grand_total"]))}
