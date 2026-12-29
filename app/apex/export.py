"""Any list or report as an Excel file, with real numbers and dates."""
import io
import re
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter


CODES = re.compile(r"(?i)\b(no|number|code|version|ref|reference|item|hsn|sac|phone|pin|invoice|bill|order|note|description)\b")


def plain(x, head=""):
    """The cell as Excel should have it. A number like 1.10 under No. or Item is a name, not a figure."""
    if isinstance(x, dict):
        x = x.get("t") or x.get("pill") or x.get("name") or ""
    s = ILLEGAL_CHARACTERS_RE.sub(" ", str(x if x is not None else "")).strip()
    try:
        if re.fullmatch(r"-?₹?[0-9][0-9,]*(\.[0-9]+)?", s) and (re.search("[₹,]", s) or "." in s and not CODES.search(str(head))) and len(re.sub(r"[^0-9]", "", s)) <= 15:
            return float(s.replace("₹", "").replace(",", ""))
        if re.fullmatch(r"[0-9]{2}-[A-Z][a-z]{2}-[0-9]{4}", s):
            return datetime.strptime(s, "%d-%b-%Y").date()
    except ValueError:                                       # looks like a date or a figure, but is a name
        return s
    return s


def _text(c, v):
    c.value, c.data_type = ILLEGAL_CHARACTERS_RE.sub(" ", str(v))[:32000], "s"          # text stays text, so a name can never run as a formula
    return c


def book(sheets):
    """sheets: [(name, title lines, column names, rows of cells)]"""
    wb = Workbook()
    wb.remove(wb.active)
    for name, title, cols, rows in sheets:
        ws = wb.create_sheet(re.sub(r"[\[\]:*?/\\]", " ", name)[:31])
        for i, t in enumerate(title, 1):
            _text(ws.cell(i, 1), t).font = Font(bold=i == 1, size=14 if i == 1 else 11)
        top = len(title) + 2
        for i, c in enumerate(cols, 1):
            _text(ws.cell(top, i), c).font = Font(bold=True)
        for r, row in enumerate(rows, top + 1):
            for i, x in enumerate(row, 1):
                v = plain(x, cols[i - 1] if i <= len(cols) else "")
                c = ws.cell(r, i)
                if isinstance(v, str):
                    _text(c, v)
                else:
                    c.value = v
                    c.number_format = "DD-MMM-YYYY" if isinstance(v, date) else "#,##0.00"
                    c.alignment = Alignment(horizontal="right")
        for i in range(1, len(cols) + 1):
            w = max([len(str(cols[i - 1]))] + [len(str(plain(row[i - 1]))) for row in rows[:400] if i <= len(row)])
            ws.column_dimensions[get_column_letter(i)].width = min(60, max(10, w + 3))
        ws.freeze_panes = ws.cell(top + 1, 2)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
