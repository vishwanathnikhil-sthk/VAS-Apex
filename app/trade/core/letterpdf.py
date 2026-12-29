"""Letters on the company's letterhead (1.2.9), in two formats; every page has the same head and foot.
  Format 1 - a tinted head with the logo and the registration numbers, a band at the foot with the registered office and the contact
  Format 2 - fine lines: the office and the contact in the head, the name and the registration numbers at the foot
The name, the registered office, the CIN, the phone, the email and the website are always there (Companies Act, section 12(3)(c)).
What else is printed is switched on or off for all letters or for one (core/paperparts.py)."""
from types import SimpleNamespace

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import BaseDocTemplate, Frame, KeepTogether, PageTemplate, Paragraph

from . import letterhtml as LH
from . import paperparts
from . import pdfgen as G
from .paper import GREY, INK, MAROON, ORANGE, RULE, Draw, Paper, bold, gap, grey, hx, put, rule, table
from .pdfgen import _dfmt, esc

W, H = A4
DEEP, RUST, WARM = colors.HexColor("#6A1B2B"), colors.HexColor("#A93A1E"), colors.HexColor("#F07F35")
HEAD_TINT, SOFT_INK = colors.HexColor("#F8F2EE"), colors.HexColor("#4A443D")
TEXT = 10                                                                         # size of the letter's text


def _band(c, x, y, w, h, shades):
    c.saveState()
    p = c.beginPath()
    p.rect(x, y, w, h)
    c.clipPath(p, stroke=0, fill=0)
    c.linearGradient(x, y, x + w, y, shades)
    c.restoreState()


class _Letterhead:
    """what is printed at the head and the foot"""
    def __init__(self, px, head, on):
        e = px.e
        self.px, self.name = px, e.get("legal_name") or head.get("name") or ""
        office = next(iter(head.get("offices") or []), {})
        self.office = [esc(x) for x in office.get("lines") or [] if x]
        by = {}
        for x in head.get("contacts") or []:
            by.setdefault(str(x.get("label") or "").strip().lower(), []).append(str(x.get("value") or ""))
        phone, mail, web = (", ".join(by.pop(k, [])) for k in ("phone", "email", "website"))
        self.contact = [esc(x) for x in (phone, mail, web, *(v for vs in by.values() for v in vs)) if x]
        self.ids = [f"{k} {esc(e[f])}" for k, f in (("GSTIN", "gstin"), ("PAN", "pan")) if e.get(f)] if on["ids"] else []
        self.cin = f"CIN {esc(e['cin'])}" if e.get("cin") else ""
        self.cert = esc(head.get("cert_line") or "")

    def _page_no(self, c, page, pages, x, y):
        if pages > 1:
            c.setFont(G.FONT, 6.8)
            c.setFillColor(GREY)
            c.drawRightString(x, y, f"Page {page} of {pages}")


class _Format1(_Letterhead):
    margin, bottom, top = 22 * mm, 20 * mm, 31 * mm

    def draw(self, c, w, h, page, pages):
        px, m, head, foot = self.px, self.margin, 24 * mm, 14.5 * mm
        c.setFillColor(HEAD_TINT)
        c.rect(0, h - head, w, head, stroke=0, fill=1)
        _band(c, 0, h - head - 0.8 * mm, w, 0.8 * mm, (DEEP, ORANGE))
        px.draw_logo(c, m, h - 6.4 * mm, 50 * mm)
        lines = [f'<font size="8" color="{hx(INK)}">{bold(esc(self.name, True))}</font>', " &nbsp; ".join(self.ids), self.cin, self.cert]
        put(c, px.P("<br/>".join(x for x in lines if x), 6.8, G.FONT, SOFT_INK, TA_RIGHT, raw=True, lead=1.45), w / 2, h - 6.8 * mm, w / 2 - m)
        _band(c, 0, 0, w, foot, (DEEP, RUST))
        _band(c, 0, foot, w, 1.1 * mm, (ORANGE, WARM))
        white = lambda rows, al: px.P("<br/>".join(rows), 6.6, G.FONT, colors.white, al, raw=True, lead=1.45)      # noqa: E731
        put(c, table([[white([bold("Registered office"), *_two(self.office)], 0), white([bold(self.contact[0]), *self.contact[1:]] if self.contact else [], TA_RIGHT)]], [w - 2 * m - 62 * mm, 62 * mm]), m, foot - 2.2 * mm, w - 2 * m)
        self._page_no(c, page, pages, w - m, foot + 3.2 * mm)


class _Format2(_Letterhead):
    margin, bottom, top = 20 * mm, 20 * mm, 40 * mm

    def draw(self, c, w, h, page, pages):
        px, m = self.px, self.margin
        inner = w - 2 * m
        _band(c, m, h - 12 * mm, inner, 0.8 * mm, (DEEP, ORANGE))
        px.draw_logo(c, m, h - 16 * mm, 50 * mm)
        part = lambda a, rows: px.P("<br/>".join([f'<font color="{hx(MAROON)}">{bold(a)}</font>', *rows]), 6.5, color=colors.HexColor("#5A544C"), raw=True, lead=1.49)      # noqa: E731
        put(c, table([[part("Registered office", self.office), part("Contact", self.contact) if self.contact else ""]], [54 * mm, 46 * mm]), w - m - 100 * mm, h - 15.4 * mm, 100 * mm)
        c.setFillColor(ORANGE)
        c.rect(m, h - 33 * mm, 14 * mm, 1.6 * mm, stroke=0, fill=1)
        rule(c, m + 14 * mm, h - 32.2 * mm, w - m, 0.4, RULE)
        _band(c, m, 14 * mm, inner, 0.8 * mm, (DEEP, ORANGE))
        right = " &nbsp; ".join(x for x in (*self.ids, self.cin, self.cert) if x)
        put(c, table([[px.P(self.name, 7, G.FONT_B, MAROON), px.P(right, 6.4, G.FONT, GREY, TA_RIGHT, raw=True)]], [58 * mm, inner - 58 * mm]), m, 12 * mm, inner)
        self._page_no(c, page, pages, w - m, 17 * mm)


def _two(lines):
    """an address of up to four short lines on two"""
    if len(lines) < 3:
        return lines
    return [" ".join(lines[:2]), " ".join(lines[2:])]


def _st(**k):
    return ParagraphStyle("letter", **{**dict(fontName=G.FONT, fontSize=TEXT, leading=TEXT * 1.5, textColor=INK), **k})


def _seal(w):
    """room for the company's seal"""
    def draw(c):
        r = 14 * mm
        c.setStrokeColor(RULE)
        c.setLineWidth(0.7)
        c.setDash([1.5, 2])
        c.circle(w - r - 1 * mm, r, r)
        c.setDash([])
        c.setFont(G.FONT, 6.8)
        c.setFillColor(GREY)
        c.drawCentredString(w - r - 1 * mm, r - 1 * mm, "Company seal")
    return Draw(w, 29 * mm, draw)


def _signature(px, letter, on, w):
    """the closing words, the signature and who signs"""
    out = []
    if on["greeting"] and letter.get("closing"):
        out += [px.P(letter["closing"], TEXT, lead=1.5), gap(2)]
    who = letter.get("signatory") or {}
    signer = Paper({**letter, "kind": "letter"}, {**px.e, "signatory": who.get("name"), "designation": who.get("designation")}, None, px.sig if letter.get("sign") else None)
    ours = signer.ours(space=15)
    out.append(table([[ours, _seal(w * 0.4)]], [w * 0.6, w * 0.4]) if on["seal"] else table([[ours]], [w]))
    return out


def _story(px, letter, on, w, images):
    look = SimpleNamespace(ind=MAROON, red=ORANGE, ink=INK, mut=GREY, rule=RULE, font=G.FONT, font_b=G.FONT_B)
    ref, day = letter.get("doc_no") or "DRAFT", _dfmt(letter.get("date")) if letter.get("date") else ""
    s = [table([[px.P(f"{grey('Ref:')} {esc(ref)}", 8.8, raw=True), px.P(f"{grey('Date:')} {esc(day)}", 8.8, align=TA_RIGHT, font=G.FONT, raw=True)]], [w / 2, w / 2]), gap(5.5)]
    if letter.get("title"):
        s += [px.P(letter["title"], 14, G.FONT_HEAD, align=TA_CENTER), gap(5)]
    to = letter.get("to") or {}
    lines = [bold(esc(to["name"], True))] if to.get("name") else []
    lines += [esc(to[k]) for k in ("designation", "org") if to.get(k)] + [esc(x) for x in (to.get("address") or "").split("\n") if x.strip()]
    if lines:
        s += [px.P("To<br/>" + "<br/>".join(lines), TEXT, raw=True, lead=1.48), gap(5)]
    if letter.get("subject"):
        s += [px.P(f"Subject: {letter['subject']}", TEXT + 1.6, G.FONT_HEAD, lead=1.35), gap(1.5)]
    if on["reference"] and letter.get("reference"):
        s += [px.P(f"Reference: {letter['reference']}", TEXT - 1, color=GREY), gap(1)]
    s.append(gap(2.5))
    if on["greeting"] and letter.get("salutation"):
        s += [px.P(letter["salutation"], TEXT), gap(2.5)]
    body = LH.flowables(letter.get("body") or "", look, w, images or (lambda i: None), _st)
    last = [body.pop()] if body and isinstance(body[-1], Paragraph) else []          # a signature never stands alone on a page
    s += [*body, KeepTogether([*last, gap(3), *_signature(px, letter, on, w)])]
    tail = [f"{bold(name)} {esc(letter[k])}" for k, name in (("enclosures", "Enclosures:"), ("copy_to", "Copy to:")) if letter.get(k)]
    if tail:
        s += [gap(4), *(px.P(t, 8.8, color=GREY, raw=True) for t in tail)]
    for key, name, said in (("receipt", "Received by", ""), ("confirm", "Confirmed by", "We confirm the details stated in this letter.")):
        if on[key]:
            cell = lambda t: [gap(9), px.P(t, 7.4, color=GREY)]                   # noqa: E731
            box = table([[[px.P(name, 8.4, G.FONT_B, MAROON), *([px.P(said, 8.4)] if said else []), *cell("Name and designation")], cell("Signature and seal"), cell("Date")]], [w * 0.46, w * 0.32, w * 0.22],
                        [("BOX", (0, 0), (-1, -1), 0.6, RULE), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("VALIGN", (0, 0), (-1, -1), "BOTTOM")])
            s += [gap(5), KeepTogether([box])]
    return s


def build(letter, head, out, logo=None, signature=None, blank=False, images=None):
    """letter: a saved letter (letters.clean_letter). head: the letterhead with `entity`, the company (Settings › Company).
    blank=True prints the letterhead only."""
    letter = {**letter, "kind": "letter"}
    on = letter.get("_parts") or paperparts.resolve(letter)
    px = Paper(letter, head.get("entity") or {}, logo, signature)
    look = (_Format2 if on["format_2"] else _Format1)(px, head, on)
    m = look.margin
    doc = BaseDocTemplate(out, pagesize=A4, title=(letter.get("subject") or letter.get("title") or "Letter")[:120], author=look.name)
    doc.addPageTemplates([PageTemplate("page", [Frame(m, look.bottom, W - 2 * m, H - look.bottom - look.top, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)])])
    stamp = "CANCELLED" if letter.get("status") == "Cancelled" else "DRAFT" if not blank and not letter.get("doc_no") else None
    doc.build([gap(1)] if blank else _story(px, letter, on, W - 2 * m, images), canvasmaker=G.make_canvas(None, page_decor=look.draw, stamp=stamp))
    return out
