"""CSV files Apex writes are opened in Excel: a cell that starts with = + - @ (or a tab / carriage return) would be
run there as a formula (CSV injection, CWE-1236). Such text is written with a leading apostrophe, which Excel shows
as plain text; numbers (also negative ones) are left as numbers."""
import csv
import re
import unicodedata

_NUM = re.compile(r"^[+-]?(\d+(,\d{2,3})*|\d*)(\.\d+)?%?$")
_RISKY = ("=", "+", "-", "@", "\t", "\r", "\n")


def _lead(v):
    """without the spaces and marks that cannot be seen, which Excel passes over before it looks for a formula"""
    n = 0
    while n < len(v) and (v[n].isspace() or unicodedata.category(v[n])[0] in "CZ"):
        n += 1
    return v[n:]


def csv_safe(v):
    if not isinstance(v, str) or not v or not (v.startswith(_RISKY) or _lead(v).startswith(_RISKY)):
        return v
    if _NUM.match(v.strip()) and any(ch.isdigit() for ch in v):
        return v
    return "'" + v


class _Writer:
    def __init__(self, f, **kw):
        self._w = csv.writer(f, **kw)

    def writerow(self, row):
        return self._w.writerow([csv_safe(x) for x in row])

    def writerows(self, rows):
        for r in rows:
            self.writerow(r)


def writer(f, **kw):
    return _Writer(f, **kw)
