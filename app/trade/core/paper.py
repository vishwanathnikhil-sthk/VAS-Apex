"""The common parts of the printed documents (1.2.9): the page, the company's details, the items table in its different looks,
totals, terms, bank account and signatures. Every document puts them together in its own way (orderpdf.py, billpdf.py,
logipdf.py), so no two kinds look alike, while the colours and the rules stay the same:
  orange - the number of the document and the main amount;  maroon - bands, sections and lines;  warm greys and black - the rest.
What a user typed is always escaped here (P), never trusted as markup; P(..., raw=True) is for text made in these files."""
import os
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.platypus import BaseDocTemplate, Frame, Image, KeepTogether, PageTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.platypus.flowables import Flowable

from . import paperparts
from . import pdfgen as G
from .calc import STATES, fmt_qty
from .num import D
from .pdfgen import MARGIN, _c, _dfmt, esc, money, rate_text

MAROON, ORANGE = colors.HexColor("#7B2230"), colors.HexColor("#D9551F")
INK, GREY, RULE = colors.HexColor("#26221E"), colors.HexColor("#6B655C"), colors.HexColor("#D5D0C8")
FRAME = colors.HexColor("#4F4A41")
SOFT, TINT, BAND = colors.HexColor("#F4F3F1"), colors.HexColor("#ECE8E2"), colors.HexColor("#F7F5F2")
PALE, PALE_MAROON = colors.HexColor("#FCEFE8"), colors.HexColor("#F6ECED")
LINES = {"in": ("Interiors", ORANGE, PALE), "it": ("IT & ELV", MAROON, PALE_MAROON), "re": ("Renewable Energy", FRAME, TINT), "co": ("Consulting", GREY, SOFT)}
DOTS = [1.2, 2]


def hx(color):
    return "#" + color.hexval()[2:]


def grey(text):
    return f'<font color="{hx(GREY)}">{text}</font>'


def bold(text):
    return f"<b>{text}</b>"


def state_name(code):
    return f"{STATES.get(code or '', '')} ({code})" if code else ""


def place_of(p):
    """the state of a customer, which is the place of supply; from the GSTIN when it is not filled in"""
    return state_name(p.get("state_code") or (p.get("gstin") or "")[:2])


class Draw(Flowable):
    """a drawing of a fixed size inside the text"""
    def __init__(self, w, h, fn):
        super().__init__()
        self.width, self.height, self.fn = w, h, fn

    def wrap(self, *_):
        return self.width, self.height

    def draw(self):
        self.canv.saveState()
        self.fn(self.canv)
        self.canv.restoreState()


def gap(h):
    return Spacer(1, h * mm)


def table(rows, widths, style=(), **k):
    t = Table(rows, colWidths=widths, **k)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0), *style]))
    return t


def rule(c, x0, y, x1, w=0.5, color=RULE, dash=None):
    c.setStrokeColor(color)
    c.setLineWidth(w)
    c.setDash(dash or [])
    c.line(x0, y, x1, y)
    c.setDash([])


def tick_box(c, x, y, size=3 * mm):
    c.setStrokeColor(INK)
    c.setLineWidth(0.7)
    c.rect(x, y, size, size)


def put(c, flowable, x, y, w):
    """a paragraph on the canvas with its top at y; returns where it ends"""
    h = flowable.wrap(w, 2000)[1]
    flowable.drawOn(c, x, y - h)
    return y - h


class Paper:
    """one document being printed: its sizes, its styles and its blocks"""
    def __init__(self, doc, entity, logo=None, sig=None, landscape_page=False, margin=MARGIN, size=None):
        self.doc, self.e, self.sig = doc, entity, sig
        self.page = size or (landscape(A4) if landscape_page else A4)
        self.margin, self.W = margin, self.page[0] - 2 * margin
        self.on = doc.get("_parts") or paperparts.resolve(doc, None, entity.get("show_bank", True))
        self.logo = None
        if logo and os.path.exists(logo):
            try:
                self.logo = ImageReader(logo)
            except Exception as e:                       # a damaged picture: the company's name is printed instead
                self._log(e)
        self._styles: dict = {}

    @staticmethod
    def _log(e):
        from core.storage import log_storage
        log_storage(f"core/paper.py: {type(e).__name__}: {e}")

    # ---------------- text
    def F(self, key):
        return G.sec(self.doc, key)

    def st(self, size, font=None, color=INK, align=TA_LEFT, lead=1.38, **k):
        key = (size, font, color.hexval(), align, lead, tuple(sorted(k.items())))
        if key not in self._styles:
            self._styles[key] = ParagraphStyle(f"p{len(self._styles)}", fontName=font or (G.FONT_NUM if align == TA_RIGHT else G.FONT), fontSize=size, leading=round(size * lead, 2),
                                               textColor=color, alignment=align, **k)
        return self._styles[key]

    def P(self, text, size=8.0, font=None, color=INK, align=TA_LEFT, raw=False, **k):
        t = str(text if text is not None else "")
        return Paragraph(t if raw else esc(t, font in (G.FONT_B, G.FONT_X, G.FONT_HEAD), font).replace("\n", "<br/>"), self.st(size, font, color, align, **k))

    def R(self, text, size=8.0, font=None, color=INK, **k):
        return self.P(text, size, font, color, TA_RIGHT, **k)

    @staticmethod
    def fit(texts, size, room, font=None):
        """the size, made smaller when the longest of these amounts would not stay on one line in this room"""
        longest = max((G.pdfmetrics.stringWidth(t, font or G.FONT_X, size) for t in ([texts] if isinstance(texts, str) else texts)), default=0)
        return min(size, size * (room - 1) / longest) if longest else size

    def head(self, text, size=None, color=INK, align=TA_LEFT, **k):
        """the name of a document, in the heading font"""
        return self.P(text, size or self.F("title"), G.FONT_HEAD, color, align, lead=1.18, **k)

    def small_head(self, text, color=INK, after=3):
        return self.P(text, self.F("terms") + 2.1, G.FONT_HEAD, color, spaceAfter=after)

    def fact(self, label, value, size=None, raw=False, strong=True):
        """a small grey label with its value below"""
        size = size or self.F("customer")
        v = value if raw else esc(str(value or "-"), strong).replace("\n", "<br/>")
        return self.P(f'<font size="{max(5.6, size * 0.8):.1f}">{grey(esc(label))}</font><br/>{bold(v) if strong else v}', size, raw=True)

    # ---------------- the company
    def logo_box(self, w=44 * mm, align="left"):
        """the logo as a drawing w wide; the company's name when there is no logo"""
        if not self.logo:
            return self.P(self.e.get("legal_name") or "", 12, G.FONT_HEAD, align=TA_RIGHT if align == "right" else TA_LEFT)
        iw, ih = self.logo.getSize()
        k = min(w / iw, 16 * mm / ih)
        lw, lh = iw * k, ih * k
        return Draw(w, lh, lambda c: c.drawImage(self.logo, w - lw if align == "right" else 0, 0, lw, lh, mask="auto"))

    def draw_logo(self, c, x, top, w):
        if self.logo:
            iw, ih = self.logo.getSize()
            k = min(w / iw, 16 * mm / ih)
            c.drawImage(self.logo, x, top - ih * k, iw * k, ih * k, mask="auto")
        else:
            put(c, self.P(self.e.get("legal_name") or "", 9, G.FONT_HEAD), x, top, w)

    def company(self, align=TA_LEFT, color=GREY, name=True, address=True, one_line=False):
        """name, address, phone / email / website, GSTIN, PAN and CIN (Companies Act, section 12(3)(c)): what is filled in Settings"""
        e, size = self.e, self.F("letterhead")
        lines = [f'<font size="{self.F("company"):.1f}" color="{hx(INK if color is GREY else color)}">{bold(esc(e.get("legal_name") or "", True))}</font>'] if name else []
        if address and e.get("address"):
            lines.append(esc(" ".join(str(e["address"]).split())))
        contact = ", ".join(str(x) for x in (e.get("phone"), e.get("email"), e.get("website")) if x)
        if contact:
            lines.append(esc(contact))
        ids = ", ".join(f"{k} {esc(e[f])}" for k, f in (("GSTIN", "gstin"), ("PAN", "pan")) if e.get(f))
        lines += [x for x in (ids, f"CIN {esc(e['cin'])}" if e.get("cin") else "", esc(e.get("extra_id") or "")) if x]
        return self.P((", ".join(lines) if one_line else "<br/>".join(lines)), size, color=color, align=align, raw=True, lead=1.42)

    # ---------------- the other party
    def party(self, p, address=None, size=None, name_size=None):
        """name, person, address, phone, GSTIN and state of a customer or vendor, as one paragraph"""
        size = size or self.F("customer")
        rows = [f'<font size="{name_size or size}">{bold(esc(p.get("name") or "", True))}</font>']
        if p.get("contact"):
            rows.append(esc(p["contact"]) + (", " + esc(p["designation"]) if p.get("designation") else ""))
        a = address if address is not None else p.get("address")
        if a:
            rows.append(esc(" ".join(str(a).split())))
        line = ", ".join(str(x) for x in (p.get("phone"), p.get("email")) if x)
        if line:
            rows.append(esc(line))
        if p.get("gstin"):
            rows.append("GSTIN " + bold(esc(p["gstin"], True)))
        return "<br/>".join(rows)

    def party_fact(self, label, p, address=None, size=None, name_size=None):
        size = size or self.F("customer")
        return self.P(f'<font size="{max(5.6, size * 0.8):.1f}">{grey(esc(label))}</font><br/>{self.party(p, address, size, name_size)}', size, raw=True)

    # ---------------- items
    def cell_styles(self, c):
        fs = G.col_fs(self.doc, c)
        return fs, max(5.5, min(fs - 0.8, self.F("table_small")))

    def desc_chunks(self, text, width, fs, small, extra=(), per_row=5):
        """the description as lines cut into rows of the table, so a page break only falls between rows: the first line in bold when
        more follows or it is short, the specification below in small grey"""
        paras = str(text or "").split("\n")
        strong = len(paras) > 1 or len(paras[0]) <= 90
        out = [bold(esc(x, True)) if strong else esc(x) for x in simpleSplit(paras[0], G.FONT_B if strong else G.FONT, fs, width) or [""]]
        for para in [*paras[1:], *extra]:
            out += [f'<font size="{small}">{grey(esc(x))}</font>' for x in simpleSplit(para, G.FONT, small, width) or [""]]
        return [out[i:i + per_row] for i in range(0, len(out), per_row)]

    def grid(self, cols, rows, look="tint", accent=ORANGE, pad=(2.8, 3.6), group=None, mark=(), extra_style=()):
        """The table of a document. cols: (key, heading, width, align L/R/C). rows: {"sec": (letter, title, line of business, level)},
        {"sum": the same, "it": {key: amount}} after the last line of a section, or {"it": {key: text made here, or a flowable}, "desc": chunks}. The heading is repeated on each page; a section never starts at the foot of a page
        with only its heading or one line. look: one of the documents' own styles (see _look)."""
        al = {"L": TA_LEFT, "R": TA_RIGHT, "C": TA_CENTER}
        g, n, widths = (1 if group else 0), len(cols), [c[2] for c in cols]
        cols = [(k, str(t)[:40], w, a) for k, t, w, a in cols]                   # a heading is repeated on every page, so it stays short
        hfs, head_color = self.F("table_header"), {"solid": colors.white, "slim": accent}.get(look, INK)
        heads = [self.P(esc(c[1], True).replace("/", "/ ") if len(c[1].split()) == 1 and "/" in c[1] else esc(c[1], True), hfs, G.FONT_X, head_color, al[c[3]], raw=True, lead=1.24) for c in cols]
        data, sty = [], []
        if group:
            top = [""] * n
            for a, b, t in group:
                top[a] = self.P(t, hfs, G.FONT_X, align=TA_CENTER, lead=1.24)
                sty += [("SPAN", (a, 0), (b, 0)), ("LINEBELOW", (a, 0), (b, 0), 0.5, FRAME)]
            data.append(top)
        data.append(heads)
        sty += [("VALIGN", (0, g), (-1, g), "BOTTOM" if group else "MIDDLE"), ("TOPPADDING", (0, 0), (-1, g), 4.4), ("BOTTOMPADDING", (0, 0), (-1, g), 4.8),
                ("LEFTPADDING", (0, 0), (-1, -1), G.CELL_PAD), ("RIGHTPADDING", (0, 0), (-1, -1), G.CELL_PAD), ("LEFTPADDING", (0, 0), (0, -1), G.CELL_PAD + G.EDGE),
                ("RIGHTPADDING", (-1, 0), (-1, -1), G.CELL_PAD + G.EDGE), ("TOPPADDING", (0, g + 1), (-1, -1), pad[0]), ("BOTTOMPADDING", (0, g + 1), (-1, -1), pad[1])]
        if group:
            sty += [("TOPPADDING", (0, 0), (-1, 0), 3), ("BOTTOMPADDING", (0, 0), (-1, 0), 1.6), ("TOPPADDING", (0, 1), (-1, 1), 1.6)]
        sty += self._look(look, g, accent)
        sty += [("BACKGROUND", (a, g + 1), (a, -1), PALE) for a in mark]
        band, spans, ends, last_line, desc_at = 0, [], [], g, [c[0] for c in cols].index("desc")
        for r in rows:
            k = len(data)
            if "sec" in r:
                band = 0
                data.append(self._section_row(r["sec"], n, look, accent, k, sty))
                spans.append([k, k, 0, 0])
                continue
            if "sum" in r:
                if not any(c[0] in r["it"] for c in cols):                       # the amount column is switched off
                    continue
                data.append(self._section_sum(r, cols, look, accent, k, sty))
                ends.append((last_line, k))                                      # never alone at the top of the next page
                last_line = k
                continue
            cells = {}
            for i, c in enumerate(cols):
                v = None if i == desc_at else r["it"].get(c[0], "")
                if isinstance(v, str):
                    v = self._pieces(self.P(v, G.col_fs(self.doc, c[0]), align=al[c[3]], raw=True, lead=1.32), c[2] - 2 * G.CELL_PAD) if v else []
                cells[i] = v if isinstance(v, list) else [v]
            fs = G.col_fs(self.doc, "desc")
            cells[desc_at] = [self.P("<br/>".join(x), fs, align=al[cols[desc_at][3]], raw=True, lead=1.32) for x in r["desc"]]
            for ci in range(max(len(v) for v in cells.values())):                # a long text runs over several rows, so a page can end between them
                data.append([cells[i][ci] if ci < len(cells[i]) else "" for i in range(n)])
            if r.get("joined"):                                                  # the second part of the item above stays with it
                ends.append((last_line, k))
            last = last_line = len(data) - 1
            band += 1
            if look == "band" and band % 2 == 0:
                sty.append(("BACKGROUND", (0, k), (-1, last), BAND))
            if look in ("tint", "formal", "slim", "solid", "form", "bill"):
                sty.append(("LINEBELOW", (0, last), (-1, last), 0.3, RULE))
            if look == "dots":
                sty.append(("LINEBELOW", (0, last), (-1, last), 0.5, GREY, 1, [1, 2]))
            if last > k:
                sty += [("BOTTOMPADDING", (0, k), (-1, last - 1), 0), ("TOPPADDING", (0, k + 1), (-1, last), 0)]
            tall = max(sum(len(c) for c in r["desc"]), 5 * (last - k))              # lines of text in this item
            if spans and spans[-1][2] < 2:                       # the section's first items stay with its heading, unless they are long
                fits = spans[-1][3] + tall <= 16
                spans[-1][1:] = [last, spans[-1][2] + 1, spans[-1][3] + tall] if fits else [spans[-1][1], 2, 99]
        sty += [("NOSPLIT", (0, a), (-1, b)) for a, b in [*((a, b) for a, b, _, _ in spans), *ends] if b > a > g]
        return table(data, widths, [*sty, *extra_style], repeatRows=1 + g)

    @staticmethod
    def _pieces(para, width, lines=5):
        """a paragraph in pieces of a few lines"""
        out, height = [], para.style.leading * lines + 0.5
        while para.wrap(width, 1e6)[1] > height + para.style.leading:
            parts = para.split(width, height)
            if len(parts) < 2:
                break
            out.append(parts[0])
            para = parts[1]
        return [*out, para]

    @staticmethod
    def _look(look, g, accent):
        head = (0, 0), (-1, g)
        return {
            "tint": [("BACKGROUND", *head, TINT), ("LINEBELOW", (0, g), (-1, g), 1.1, accent)],
            "band": [("LINEABOVE", (0, 0), (-1, 0), 1.6, accent), ("LINEBELOW", (0, g), (-1, g), 0.5, INK)],
            "form": [("BOX", (0, 0), (-1, -1), 0.8, FRAME), ("LINEAFTER", (0, 0), (-2, -1), 0.35, colors.HexColor("#B9B3A9")), ("LINEBELOW", (0, g), (-1, g), 0.8, FRAME)],
            "solid": [("BACKGROUND", *head, accent)],
            "formal": [("LINEABOVE", (0, 0), (-1, 0), 0.9, INK), ("LINEBELOW", (0, g), (-1, g), 0.9, INK)],
            "slim": [("LINEBELOW", (0, g), (-1, g), 0.8, accent)],
            "plain": [("BACKGROUND", *head, TINT)],
            "dots": [("LINEABOVE", (0, 0), (-1, 0), 1.2, INK), ("LINEBELOW", (0, g), (-1, g), 0.5, INK)],
            "bill": [("LINEABOVE", (0, 0), (-1, 0), 1.1, INK), ("LINEBELOW", (0, g), (-1, g), 1.1, INK)],
        }[look]

    def _section_row(self, sec, n, look, accent, k, sty):
        letter, title, line, level = sec
        _, own, pale = LINES.get(line or "in", LINES["in"])
        color = own if look in ("tint", "plain") else accent if look in ("band", "slim", "solid") else INK
        fs = self.F("table_text") + (0.9 if level < 2 else 0.2)
        first = self.P(letter, fs - 0.3, G.FONT_X, colors.white if look == "band" and letter else color, TA_CENTER if look == "band" else TA_LEFT)
        sty += [("SPAN", (1, k), (-1, k))]
        if level < 2:
            sty += {"tint": [("BACKGROUND", (0, k), (-1, k), pale), ("LINEBEFORE", (0, k), (0, k), 2.6, own)], "plain": [("BACKGROUND", (0, k), (-1, k), pale)],
                    "band": [("BACKGROUND", (0, k), (0, k), accent), ("LINEBELOW", (0, k), (-1, k), 0.8, accent), ("LEFTPADDING", (0, k), (0, k), 2), ("LEFTPADDING", (1, k), (1, k), 6), ("TOPPADDING", (0, k), (-1, k), 4)],
                    "slim": [("LINEBELOW", (0, k), (-1, k), 0.3, accent), ("TOPPADDING", (0, k), (-1, k), 4)]}.get(look, [("BACKGROUND", (0, k), (-1, k), BAND), ("LINEBELOW", (0, k), (-1, k), 0.3, RULE)])
        else:
            sty.append(("LINEBELOW", (0, k), (-1, k), 0.3, RULE))
        return [first, self.P(title, fs, G.FONT_X, color)] + [""] * (n - 2)

    def _section_sum(self, r, cols, look, accent, k, sty):
        """'Total, A. Partition and ceiling' below the last line of the section, with its amount in the amount column"""
        letter, title, line, level = r["sum"]
        _, own, _ = LINES.get(line or "in", LINES["in"])
        color = own if look in ("tint", "plain") else accent if look in ("band", "slim", "solid") else INK
        fs, keys = self.F("table_text") + 0.2, [c[0] for c in cols]
        first = min(keys.index(x) for x in r["it"] if x in keys)
        sty += [("SPAN", (0, k), (first - 1, k)), ("LINEABOVE", (0, k), (-1, k), 0.6, color if level < 2 else RULE), ("LINEBELOW", (0, k), (-1, k), 0.3, RULE), ("BACKGROUND", (0, k), (-1, k), BAND), ("TOPPADDING", (0, k), (-1, k), 2), ("BOTTOMPADDING", (0, k), (-1, k), 2.8)]
        name = (f"{letter}. " if letter else "") + (title if len(title) <= 90 else title[:88] + "…")
        return [self.R(f"Total, {name}", fs, G.FONT_B, color)] + [""] * (first - 1) + [self.R(r["it"].get(x, ""), G.col_fs(self.doc, x), G.FONT_X, color) for x in keys[first:]]

    # ---------------- money
    def totals(self, rows, label, grand, w=80 * mm):
        """the figures under the table; the last one is the main amount, in orange"""
        t, g = self.F("totals"), self.F("grand")
        vw = min(max(28 * mm, G.pdfmetrics.stringWidth(money(grand), G.FONT_X, g) + G.CELL_PAD + G.EDGE + 3), w * 0.72)
        g, t = self.fit(money(grand), g, vw - G.CELL_PAD - G.EDGE), self.fit([money(b, False) for _, b in rows], t, vw - G.CELL_PAD - G.EDGE, G.FONT_NUM)
        data = [[self.P(a, t, color=GREY), self.R(money(b, False), t)] for a, b in rows] + [[self.P(label, min(g, t + 1.4), G.FONT_B), self.R(money(grand), g, G.FONT_X, ORANGE, lead=1.2)]]
        k = len(data) - 1
        return table(data, [w - vw, vw], [("TOPPADDING", (0, 0), (-1, -1), 2), ("LINEABOVE", (0, k), (-1, k), 0.9, INK), ("TOPPADDING", (0, k), (-1, k), 4.5), ("VALIGN", (0, k), (-1, k), "MIDDLE"),
                                          ("RIGHTPADDING", (1, 0), (1, -1), G.CELL_PAD + G.EDGE)])

    def words(self, text, align=TA_RIGHT, size=None):
        return self.P(text, size or self.F("words"), color=GREY, align=align, font=G.FONT)

    def bank_line(self):
        b = self.e.get("bank") or {}
        if not (b.get("account") or b.get("name")):
            return ""
        name = b.get("account_name") or self.e.get("legal_name") or ""
        place = ", ".join(esc(x) for x in (b.get("name"), b.get("branch")) if x)
        nos = ", ".join(f"{k} {bold(esc(b[f], True))}" for k, f in (("Account", "account"), ("IFSC", "ifsc")) if b.get(f))
        return ". ".join(x for x in (bold(esc(name, True)) + (", " + place if place else ""), nos) if x)

    def bank(self):
        """the bank account, always right below the terms"""
        line = self.bank_line() if self.on.get("bank") else ""
        return [self.small_head("Bank account"), self.P(line, self.F("bank"), raw=True)] if line else []

    # ---------------- terms
    def terms(self, terms, w=None, title="Terms", color=INK):
        """the document's own terms: two columns when they are short enough for one page, else one below the other"""
        w = w or self.W
        terms = [str(t).strip() for t in terms or [] if str(t).strip()]
        if not terms:
            return []
        size = self.F("terms")
        ps = []
        for t in terms:
            h, sep, rest = t.partition(":")
            named = sep and rest.strip() and len(h) < 40 and "\n" not in h
            ps.append(self.P((bold(esc(h, True)) + ". " + esc(rest.strip()) if named else esc(t)).replace("\n", "<br/>"), size, raw=True, lead=1.4, spaceAfter=3))
        head, mid = self.small_head(title, color), 8 * mm
        cw = (w - mid) / 2
        hs = [p.wrap(cw, 10000)[1] + 3 for p in ps]
        if len(ps) < 4 or sum(hs) > 260 * mm:
            return [KeepTogether([head, *ps[:2]]), *ps[2:]]
        k = min(range(1, len(ps)), key=lambda i: abs(sum(hs[:i]) - sum(hs[i:])))
        return [KeepTogether([head, table([[ps[:k], "", ps[k:]]], [cw, mid, cw])])]

    def note(self, text, title="Notes"):
        return [self.small_head(title), self.P(text, self.F("words")), gap(1.5)] if str(text or "").strip() else []

    def lines_box(self, w, h, label, line=RULE, step=7):
        """an empty box with faint lines, to write in"""
        def draw(c):
            c.setStrokeColor(line)
            c.setLineWidth(0.6)
            c.rect(0, 0, w, h * mm)
            y = h - step - 3
            while y > 2:
                rule(c, 3 * mm, y * mm, w - 3 * mm, 0.35, line, DOTS)
                y -= step
            put(c, self.P(label, 7, color=GREY), 3 * mm, h * mm - 1.6 * mm, w)
        return Draw(w, h * mm, draw)

    # ---------------- signatures
    def ours(self, align=TA_LEFT, space=10):
        """'For the company', the signature picture or room to sign, and who signs"""
        size = self.F("bank")
        out = [self.P("For " + (self.e.get("legal_name") or ""), size - 0.4, color=GREY, align=align, font=G.FONT)]
        pic = None
        if self.sig and os.path.exists(self.sig):
            try:
                iw, ih = ImageReader(self.sig).getSize()
                k = min(48 * mm / iw, (space + 2) * mm / ih)
                pic = Image(self.sig, iw * k, ih * k, hAlign="RIGHT" if align == TA_RIGHT else "LEFT")
            except Exception as e:                       # a damaged picture: room to sign by hand
                self._log(e)
        out += [gap(1), pic, gap(0.5)] if pic else [gap(space)]
        who = ", ".join(str(x) for x in (self.e.get("signatory"), self.e.get("designation")) if x)
        if who:
            out.append(self.P(who, size + 0.6, G.FONT_B, align=align))
        out.append(self.P("Authorised signatory", size - (0.6 if who else -0.4), G.FONT if who else G.FONT_B, GREY if who else INK, align))
        return out

    def theirs(self, title, below="Name, signature, seal and date", space=10):
        size = self.F("bank") - 0.4
        return [self.P(title, size, color=GREY), gap(space), self.P(below, size, color=GREY)]

    def signs(self, cells, w=None, line=True):
        w = w or self.W
        return table([cells], [w / len(cells)] * len(cells), [("TOPPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 6)] + ([("LINEABOVE", (0, 0), (-1, 0), 0.5, RULE)] if line else []),
                     spaceBefore=3 * mm)

    # ---------------- the page
    def build(self, out_path, story, name, no="", top=8 * mm, bottom=12 * mm, under=None, over=None, stamp=None, foot=True):
        """under(canvas, width, height, page): drawn before the text (a tinted head); over(canvas, width, height, page, pages): after it."""
        w, h = self.page
        run = f"{name} {no}".strip()

        def on_page(c, d):
            c.saveState()
            if under:
                under(c, w, h, d.page)
            if d.page > 1:
                self.draw_logo(c, self.margin, h - 7 * mm, 24 * mm)
                put(c, self.R(run, 7.4, G.FONT_B), w / 2, h - 7 * mm, w / 2 - self.margin)
                put(c, self.R("Continued", 6.6, color=GREY), w / 2, h - 10.6 * mm, w / 2 - self.margin)
            c.restoreState()

        def frame(t):
            return Frame(self.margin, bottom, self.W, h - bottom - t, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        doc = BaseDocTemplate(out_path, pagesize=self.page, title=run, author=self.e.get("legal_name", ""), subject=str(self.doc.get("subject") or ""))
        doc.addPageTemplates([PageTemplate("first", [frame(top)], onPage=on_page, autoNextPageTemplate="later"), PageTemplate("later", [frame(max(top, 17 * mm) if not under else 17 * mm)], onPage=on_page)])
        doc.build(story, canvasmaker=G.make_canvas(f"{self.e.get('legal_name', '')}, {run}" if foot else None, self.F("footer"), self.margin, over, stamp))
        return {"path": out_path, "orientation": "landscape" if w > h else "portrait", "font": G.FONT_NAME}


# ------------------------------------------------------------------ the lines of a priced document
def letters(n):
    """A, B ... Z, AA, AB"""
    s = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def numbered(title):
    """a section the user already numbered ('A. Civil works', '2) Cabling') gets no second letter"""
    first = str(title or "").strip().split(" ")[0]
    return len(first) < 6 and first[-1:] in ".):" and first[:-1].replace(".", "").isalnum() and (first[:-1].isdigit() or first[:-1].isupper() or "." in first[:-1])


def sections(items, amount):
    """[(index, letter, title, sum, line of business, level, index of its last line)] of a document: a section's sum runs to the next section of its own level"""
    out, count = [], 0
    for i, it in enumerate(items):
        if it.get("type") != "section":
            continue
        level, total, end = (2 if it.get("level") == 2 else 1), Decimal(0), i
        for j in range(i + 1, len(items)):
            x = items[j]
            if x.get("type") == "section" and (2 if x.get("level") == 2 else 1) <= level:
                break
            if x.get("type") != "section":
                total += amount(j, x)
                end = j
        count += level == 1
        title = (it.get("desc") or "").strip()
        out.append((i, "" if level == 2 or numbered(title) else letters(count), title, total, it.get("sline"), level, end))
    return out


def closing(secs, i, line, amounts):
    """the total rows due after line i: the sub-section first, then its section. amounts: what a section shows in each column"""
    return [{"sum": (s[1], s[2], s[4] or line, s[5]), "it": amounts(s)} for s in sorted(secs, key=lambda x: -x[5]) if s[6] == i and s[6] > s[0]]


def priced_rows(px, doc, res, vis, widths):
    """the rows of a quotation, order, purchase order, proforma, invoice or note, and its sections"""
    lines = {ln["index"]: ln for ln in res.get("lines") or []}
    items = doc.get("items") or []
    net = lambda i, _it: D((lines.get(i) or {}).get("taxable" if doc.get("gst_lines") else "net"))      # noqa: E731
    secs = {s[0]: s for s in sections(items, net)}
    fs, small = px.cell_styles("desc")
    dw = widths[vis.index("desc")] - 2 * G.CELL_PAD - 1
    sym, rows, n = bool(doc.get("rupee_in_cells")), [], 0
    for i, it in enumerate(items):
        if it.get("type") == "section":
            _, letter, title, _, line, level, _ = secs[i]
            rows.append({"sec": (letter, title, line or doc.get("sline"), level)})
            continue
        n += 1
        ln = lines.get(i) or {}
        cell = {c: _cell(px, c, it, ln, doc, sym, widths[k], vis) for k, c in enumerate(vis) if c != "desc"}
        cell["sno"] = grey(esc(it.get("sno") or ln.get("sno") or str(n)))
        rows.append({"it": cell, "desc": px.desc_chunks(it.get("desc"), dw, fs, small)})
        rows += closing(secs.values(), i, doc.get("sline"), lambda s: {"amount": money(s[3], sym)})
    return rows, list(secs.values())


def _cell(px, c, it, ln, doc, sym, width, vis):
    """one figure or word of an item, as markup"""
    fs = G.col_fs(doc, c)
    if c in ("model", "mm"):
        room = width - 2 * G.CELL_PAD - 1
        model = "<br/>".join(esc(x) for x in G.code_lines(it.get("model"), room, fs if c == "model" else fs - 0.8)) if it.get("model") else ""
        if c == "model":
            return model
        return "<br/>".join(x for x in (esc(it.get("make") or ""), f'<font size="{fs - 0.8}">{grey(model)}</font>' if model else "") if x)
    if c in ("make", "hsn", "unit"):
        return esc(it.get(c) or "")
    if c.startswith("extra"):
        ex, k = it.get("extras") or [], int(c[5:])
        return esc(str(ex[k]) if k < len(ex) else "").replace("\n", "<br/>")
    if c == "qty":
        return esc(fmt_qty(D(it.get("qty"))))
    if c == "rate":
        return "-" if "inst" in vis and not D(it.get("rate")) and D(it.get("inst_rate")) else esc((rate_text if it.get("rate_exact") else money)(D(it.get("rate")), sym))
    if c in ("samt", "inst", "iamt"):
        v = D(ln.get("supply_amt")) if c == "samt" else D(ln.get("inst_amt")) if c == "iamt" else D(it.get("inst_rate"))
        return esc(money(v, sym)) if v else "-"                                  # a part that is not priced
    if c == "disc":
        dp, da = D(it.get("disc_pct")), D(it.get("disc_amt"))
        return fmt_qty(dp) + "%" if dp else esc(money(da, sym)) if da else ""    # the percentage wins
    if c == "gst":
        return fmt_qty(D(it.get("gst_pct"))) + "%"
    if c == "amount":
        return bold(esc(money(D(ln.get("taxable") if doc.get("gst_lines") else ln.get("net")), sym), True))
    if c in ("gamt", "tincl"):
        return esc(money(D(ln.get("gst_amt" if c == "gamt" else "total_incl_gst")), sym))
    return ""


def priced_table(px, doc, res, look, accent=ORANGE, pad=(2.8, 3.6), order=None, mark=(), must=()):
    """the items of a priced document as its table, with the sections found in it. order: another order of the columns; mark: columns
    picked out in a pale tint; must: columns a GST document always has."""
    vis = G.visible_columns(doc)
    for c, before in must:
        if c not in vis:
            vis.insert(vis.index(before), c)
    if order:
        vis = [c for c in order if c in vis] + [c for c in vis if c not in order]
    widths, _ = G.column_widths(doc, vis, px.W)
    titles = G.column_titles(doc)
    align = {c: "L" if c in ("sno", "desc", "make", "model", "mm", "hsn", "unit") or c.startswith("extra") else "R" for c in vis}
    rows, secs = priced_rows(px, doc, res, vis, widths)
    if doc.get("gst_lines"):                 # GST worked out on every line: a total row, so the columns add up in front of the reader
        t, tax, sym = D(res["taxable"]), D(res["total_tax"]), bool(doc.get("rupee_in_cells"))
        sums = {"amount": t, "gamt": tax, "tincl": t + tax}
        rows.append({"it": {c: bold(esc(money(sums[c], sym), True)) for c in vis if c in sums}, "desc": [[bold("Total")]]})
    return px.grid([(c, titles[c], w, align[c]) for c, w in zip(vis, widths, strict=True)], rows, look, accent, pad, mark=[vis.index(c) for c in mark if c in vis]), secs


def tax_rows(res, subtotal_label="Total before discount"):
    """taxable value, discount, each GST rate on its value, and the rounding"""
    rows = []
    if D(res.get("overall_discount")):
        rows += [(subtotal_label, res["subtotal"]), ("Less special discount", -D(res["overall_discount"]))]
    rows.append(("Taxable value", res["taxable"]))
    many = len([t for t in res["tax_rows"] if D(t["amount"])]) > 2
    rows += [(t["label"].replace("@ ", "") + (f" on {money(t['taxable'], False)}" if many else ""), t["amount"]) for t in res["tax_rows"] if D(t["amount"]) or t.get("rate") != "0"]
    if D(res.get("round_off")):
        rows.append(("Round off", res["round_off"]))
    return rows


def summary(px, secs, w):
    """the sections with their amounts, beside the totals; for a document with three or more sections, and not too many for one block"""
    top = [s for s in secs if s[5] == 1 and s[3]]
    if not px.on.get("summary") or not 3 <= len(top) <= 16:
        return ""
    fs = px.F("table_text")
    rows = [["", px.P("Summary", px.F("table_header"), G.FONT_X), ""]] + [[px.P(s[1], fs, G.FONT_B, LINES.get(s[4] or px.doc.get("sline") or "in", LINES["in"])[1]), px.P(s[2], fs), px.R(money(s[3], False), fs)] for s in top]
    return table(rows, [7 * mm, w - 37 * mm, 30 * mm], [("TOPPADDING", (0, 0), (-1, -1), 1.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.4)] + [("LINEBELOW", (0, i), (-1, i), 0.3, RULE) for i in range(len(rows))])


def stamp_of(doc, draft_until=("Draft",)):
    """CANCELLED or DRAFT across the page, from the document's status"""
    s = doc.get("status") or "Draft"
    return "CANCELLED" if s == "Cancelled" else "DRAFT" if s in draft_until else None


def dated(no, day, label=""):
    """'SSP/PO/118, 18 Nov 2026' from the parts that are filled"""
    return ", ".join(x for x in (str(no or ""), _dfmt(day)) if x) or label
