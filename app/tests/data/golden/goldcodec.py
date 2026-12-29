"""Helpers shared by make_golden.py and test_golden.py: a JSON form that keeps Decimal / date / tuple exactly,
a frozen clock, and the text of a PDF page by page."""
import datetime as _dt
import sys
from decimal import Decimal

TODAY = _dt.date(2026, 12, 21)


class FrozenDate(_dt.date):
    @classmethod
    def today(cls):
        return cls(TODAY.year, TODAY.month, TODAY.day)


class FrozenDatetime(_dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(TODAY.year, TODAY.month, TODAY.day, 10, 30, 0, tzinfo=tz)

    @classmethod
    def today(cls):
        return cls.now()


def freeze_today():
    """every Compass module that imported `date` / `datetime` sees 2026-12-21, 10:30"""
    for name, mod in list(sys.modules.items()):
        if not mod or not (name.startswith(("core.", "api.")) or name == "main"):
            continue
        if getattr(mod, "date", None) is _dt.date:
            mod.date = FrozenDate
        if getattr(mod, "datetime", None) is _dt.datetime:
            mod.datetime = FrozenDatetime


def enc(o):
    if isinstance(o, Decimal):
        return {"__dec__": str(o)}
    if isinstance(o, _dt.datetime):
        return {"__dtm__": o.isoformat()}
    if isinstance(o, _dt.date):
        return {"__date__": o.isoformat()}
    if isinstance(o, tuple):
        return {"__tuple__": [enc(x) for x in o]}
    if isinstance(o, (set, frozenset)):
        return {"__set__": sorted((enc(x) for x in o), key=repr)}
    if isinstance(o, bytes):
        return {"__bytes__": o.hex()}
    if isinstance(o, dict):
        if not all(isinstance(k, str) for k in o):
            return {"__kdict__": [[enc(k), enc(v)] for k, v in o.items()]}
        return {k: enc(v) for k, v in o.items()}
    if isinstance(o, list):
        return [enc(x) for x in o]
    return o


def dec(o):
    if isinstance(o, list):
        return [dec(x) for x in o]
    if isinstance(o, dict):
        if len(o) == 1:
            (k, v), = o.items()
            if k == "__dec__":
                return Decimal(v)
            if k == "__dtm__":
                return _dt.datetime.fromisoformat(v)
            if k == "__date__":
                return _dt.date.fromisoformat(v)
            if k == "__tuple__":
                return tuple(dec(x) for x in v)
            if k == "__set__":
                return {dec(x) for x in v}
            if k == "__bytes__":
                return bytes.fromhex(v)
            if k == "__kdict__":
                return {dec(a): dec(b) for a, b in v}
        return {k: dec(v) for k, v in o.items()}
    return o


def pdf_text(path):
    """the text of each page (what a reader sees), which does not change with the PDF's creation time"""
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(path)
    try:
        out = []
        for i in range(len(doc)):
            tp = doc[i].get_textpage()
            out.append(tp.get_text_range())
        return out
    finally:
        doc.close()
