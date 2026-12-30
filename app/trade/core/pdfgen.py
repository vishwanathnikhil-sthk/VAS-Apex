"""What every printed document shares: the fonts, the font size of each part, and the columns of the items table with their widths.
The pages themselves are drawn in paper.py (the common parts), orderpdf.py, billpdf.py and logipdf.py. ReportLab only: no browser, no internet."""
import logging
import os
import re
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from xml.sax.saxutils import escape

from .calc import fmt_inr, fmt_qty, to_dec, D0, has_inst, line_split, line_net

LOG = logging.getLogger("compass.pdf")

# ------------------------------------------------------------------ fonts
# Body font: Inter, bundled in trade/fonts (made by tools/make_print_fonts.py) so every PC prints the same; Segoe UI / Arial
# only if the bundled files are missing. Bold is Inter semi-bold; headings are Manrope. Number columns use a copy of Inter
# whose figures all have one width, so amounts line up. A bundled fallback font (DejaVu Sans, free licence) is used, character
# by character, for anything the body font cannot draw - so symbols pasted from datasheets never print as blanks.
FONT, FONT_B, FONT_I = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"
FONT_NUM, FONT_NUM_B = FONT, FONT_B        # number columns (tabular figures)
FONT_HEAD, FONT_X = FONT_B, FONT_B         # document titles; the grand total and table headings
FB, FB_B = None, None          # fallback font names
RUPEE = "\u20b9"
FONT_NAME = "Helvetica"
_CMAP: dict = {}               # font name -> set of supported code points


def _font_dir():
    return os.environ.get("COMPASS_PDF_FONTS") or \
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")


def _cmap(name):
    if name not in _CMAP:
        try:
            _CMAP[name] = set(pdfmetrics.getFont(name).face.charToGlyph.keys())
        except Exception:
            _CMAP[name] = set(range(32, 256))
    return _CMAP[name]


def _register_fonts():
    global FONT, FONT_B, FONT_I, FB, FB_B, FONT_NAME, FONT_NUM, FONT_NUM_B, FONT_HEAD, FONT_X
    from reportlab.pdfbase.pdfmetrics import registerFontFamily
    windir = os.environ.get("WINDIR", r"C:\Windows")
    wf = os.path.join(windir, "Fonts")
    here = _font_dir()
    candidates = []
    if os.environ.get("UNT_PDF_FONT"):          # testing hook: "regular.ttf|bold.ttf"
        r, b = os.environ["UNT_PDF_FONT"].split("|")
        candidates.append(("Test", r, b, r))
    candidates += [
        ("Inter", os.path.join(here, "Inter-Regular.ttf"), os.path.join(here, "Inter-SemiBold.ttf"),
         os.path.join(here, "Inter-Slanted.ttf")),
        ("Custom", os.path.join(here, "body.ttf"), os.path.join(here, "body-bold.ttf"), os.path.join(here, "body-italic.ttf")),
        ("Segoe UI", os.path.join(wf, "segoeui.ttf"), os.path.join(wf, "segoeuib.ttf"), os.path.join(wf, "segoeuii.ttf")),
        ("Arial", os.path.join(wf, "arial.ttf"), os.path.join(wf, "arialbd.ttf"), os.path.join(wf, "ariali.ttf")),
        # macOS has no Segoe UI: use Arial, which every Mac has
        ("Arial (macOS)", "/System/Library/Fonts/Supplemental/Arial.ttf",
         "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Italic.ttf"),
        ("Arial (macOS)", "/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf", "/Library/Fonts/Arial Italic.ttf"),
        ("DejaVu Sans", os.path.join(here, "fallback.ttf"), os.path.join(here, "fallback-bold.ttf"), ""),
    ]
    for label, reg, bold, ital in candidates:
        if os.path.exists(reg) and os.path.exists(bold):
            try:
                pdfmetrics.registerFont(TTFont("QBody", reg))
                pdfmetrics.registerFont(TTFont("QBody-Bold", bold))
                pdfmetrics.registerFont(TTFont("QBody-Italic", ital if ital and os.path.exists(ital) else reg))
                registerFontFamily("QBody", normal="QBody", bold="QBody-Bold", italic="QBody-Italic",
                                   boldItalic="QBody-Bold")
                FONT, FONT_B, FONT_I, FONT_NAME = "QBody", "QBody-Bold", "QBody-Italic", label
                FONT_NUM, FONT_NUM_B, FONT_HEAD, FONT_X = FONT, FONT_B, FONT_B, FONT_B
                if label == "Inter":
                    try:
                        for name, file in (("QNum", "Inter-Num-Regular"), ("QNum-Bold", "Inter-Num-SemiBold"), ("QHead", "Manrope-ExtraBold"), ("QX", "Inter-Num-Bold")):
                            pdfmetrics.registerFont(TTFont(name, os.path.join(here, file + ".ttf")))
                        registerFontFamily("QNum", normal="QNum", bold="QNum-Bold", italic="QNum", boldItalic="QNum-Bold")
                        FONT_NUM, FONT_NUM_B, FONT_HEAD, FONT_X = "QNum", "QNum-Bold", "QHead", "QX"
                    except Exception as e:       # figures and headings fall back to the body font
                        LOG.warning("number and heading fonts not loaded: %s", e)
                break
            except Exception as e:               # try the next body font
                LOG.warning("font %s not loaded: %s", label, e)
                continue
    try:
        pdfmetrics.registerFont(TTFont("QFallback", os.path.join(here, "fallback.ttf")))
        pdfmetrics.registerFont(TTFont("QFallback-Bold", os.path.join(here, "fallback-bold.ttf")))
        FB, FB_B = "QFallback", "QFallback-Bold"
    except Exception:
        FB = FB_B = None


_register_fonts()
try:        # every page starts in the body font, so no un-embedded Helvetica is ever referenced
    from reportlab import rl_config as _rlc
    from reportlab.lib.styles import ParagraphStyle as _PS
    from reportlab.platypus import tables as _tables
    _rlc.canvas_basefontname = FONT
    _PS.defaults["fontName"] = FONT
    _PS.defaults["bulletFontName"] = FONT
    _tables.CellStyle.fontname = FONT
except Exception as e:      # an older reportlab without these hooks: pages still use the fonts set per style
    LOG.warning("default PDF font not set: %s", e)


def esc(text, bold=False, font=None):
    """XML-escape text for a Paragraph and route characters its font lacks to the next one that has them: the body font, then the
    fallback font. font: the Paragraph's font when it is not the body font (the heading font has no rupee sign)."""
    text = str(text if text is not None else "")
    body = FONT_B if bold else FONT
    own, others = _cmap(font or body), [n for n in (body if font else None, FB_B if bold else FB) if n]
    out, run, now = [], [], None

    def flush():
        if run:
            out.append(f'<font name="{now}">' + escape("".join(run)) + "</font>")
            run.clear()

    for ch in text:
        cp = ord(ch)
        if cp < 32 and ch not in "\n\t\r":                         # left behind by a paste from Word or Excel; a PDF cannot hold them
            continue
        if ch in "\n\t\r" or cp in own:
            flush()
            out.append(escape(ch))
            continue
        name = next((n for n in others if cp in _cmap(n)), None)
        if name != now:
            flush()
            now = name
        if name:
            run.append(ch)
        else:
            out.append("?")
    flush()
    return "".join(out)


def code_w(text, size, bold=False):
    return pdfmetrics.stringWidth(str(text or ""), FONT_B if bold else FONT, size)


def code_lines(text, width, size, bold=False):
    """Break a code to fit a width: only after '-', '/' or a space, never inside a part (D-Link NCB-C6UGRYR1-305
    -> 'D-Link NCB-' / 'C6UGRYR1-305'); a single part that is still too wide is cut by characters."""
    parts = re.findall(r"[^-/ ]+[-/ ]?|[-/ ]", str(text or ""))
    lines, cur = [], ""
    for p in parts:
        if cur and code_w(cur + p.rstrip(), size, bold) > width:
            lines.append(cur.rstrip())
            cur = ""
        while code_w(p.rstrip(), size, bold) > width and len(p) > 1:
            n = max(1, int(len(p) * width / max(1, code_w(p, size, bold))))
            lines.append(p[:n])
            p = p[n:]
        cur += p
    if cur.strip():
        lines.append(cur.rstrip())
    return lines or [""]


def _c(hexstr):
    try:
        return colors.HexColor(hexstr)
    except (ValueError, TypeError, AttributeError):      # a colour typed wrongly long ago must not stop a paper
        return colors.HexColor("#1F2937")


# ------------------------------------------------------------------ sizes
FS = 11.0                 # reference size the column width limits were designed for

# Font size (pt) of every part of a printed document. Built-in defaults below; the team can change the defaults in
# Settings > Defaults and every document can override any of them.
SECTION_FONTS = [
    ("company", "Company name", 8.2),
    ("letterhead", "Address / GSTIN lines", 6.3),
    ("title", "Name of the document (\"Quotation\")", 21.0),
    ("customer", "Customer block & document details", 7.7),
    ("subject", "Subject & opening paragraph", 8.4),
    ("table_header", "Table header row", 7.1),
    ("table_text", "Table text (description, qty, rate, amount...)", 7.6),
    ("table_small", "Table: specification, Make, Model & extra columns", 6.8),
    ("totals", "Totals (taxable value, GST, round off)", 8.2),
    ("grand", "Grand total", 13.0),
    ("words", "Amount in words & notes", 8.0),
    ("terms", "Terms & conditions", 7.4),
    ("bank", "Bank account & signatory", 7.6),
    ("footer", "Page footer", 6.6),
]
SECTION_DEFAULTS = {k: v for k, _, v in SECTION_FONTS}
NBSP = " "


# ------------------------------------------------------------------ numbered canvas (Page X of Y)
WATERMARK: "str | None" = None          # set to "TEST BUILD" by the test edition: printed across every page of every PDF


def _watermark(c, w, h, text):
    c.saveState()
    c.setFillColor(colors.Color(0.85, 0.1, 0.1, alpha=0.13))
    c.setFont(FONT_B, 58)
    c.translate(w / 2, h * 0.28)          # lower half: does not sit on a DRAFT / CANCELLED stamp
    c.rotate(35)
    c.drawCentredString(0, 0, text)
    c.restoreState()


def make_canvas(footer_left, footer_fs=6.6, margin=10 * mm, page_decor=None, stamp=None):
    """footer_left: printed at the foot of every page with 'Page 1 of n' (None: page_decor draws its own foot).
    page_decor(canvas, width, height, page, pages): what a document draws on its pages. stamp: words across every page
    of this one PDF, such as DRAFT or NOT APPROVED."""
    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self._saved = []

        def showPage(self):
            self._saved.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._saved)
            for st in self._saved:
                self.__dict__.update(st)
                self._finish(total)
                super().showPage()
            super().save()

        def _finish(self, total):
            w, h = self._pagesize
            if page_decor:
                self.saveState()
                page_decor(self, w, h, self._pageNumber, total)
                self.restoreState()
            if WATERMARK:
                _watermark(self, w, h, WATERMARK)
            if stamp:
                self.saveState()
                self.setFillColor(colors.Color(0.85, 0.1, 0.1, alpha=0.16))
                self.setFont(FONT_B, 44 if len(stamp) > 10 else 64)
                self.translate(w / 2, h * 0.55)
                self.rotate(35)
                self.drawCentredString(0, 0, stamp)
                self.restoreState()
            if footer_left is None:
                return
            self.setFont(FONT, footer_fs)
            self.setFillColor(colors.HexColor("#6B655C"))
            page = f"Page {self._pageNumber} of {total}"
            self.drawString(margin, 7 * mm, _short(_plain(footer_left), w - 2 * margin - pdfmetrics.stringWidth(page, FONT, footer_fs) - 4 * mm, footer_fs))
            self.drawRightString(w - margin, 7 * mm, page)
    return NumberedCanvas


def _plain(text):
    """text drawn straight on the page (no fallback font there): what the body font lacks is left out"""
    body = _cmap(FONT)
    return "".join(ch for ch in str(text or "") if ord(ch) in body)


def _short(text, room, size):
    """the text, cut off with ... where it would run into what stands beside it"""
    if pdfmetrics.stringWidth(text, FONT, size) <= room:
        return text
    while text and pdfmetrics.stringWidth(text + "...", FONT, size) > room:
        text = text[:-1]
    return text.rstrip(" ,") + "..."


# ------------------------------------------------------------------ columns
def visible_columns(quote):
    cols = quote.get("columns") or {}
    items = quote.get("items") or []
    has_hsn = any((i.get("hsn") or "").strip() for i in items if i.get("type") == "item")
    has_disc = any(to_dec(i.get("disc_pct"), D0) or to_dec(i.get("disc_amt"), D0)
                   for i in items if i.get("type") == "item")
    gst_rates = {str(to_dec(i.get("gst_pct"), D0)) for i in items if i.get("type") == "item"}
    extras = quote.get("extra_headers") or []
    v = ["sno", "desc"]
    named = [k for k in ("make", "model") if cols.get(k, not quote.get("work_type")) and any(str(i.get(k) or "").strip() for i in items if i.get("type") != "section")]
    v += named if len(named) < 2 or (quote.get("_parts") or {}).get("mm_two") else ["mm"]          # untick to hide; left out when no item has one, and on a work order unless ticked; side by side, or the model below the make
    if cols.get("extras", True):
        v += [f"extra{i}" for i in range(len(extras))]
    if cols.get("hsn", has_hsn):
        v.append("hsn")
    v += ["qty"]
    if cols.get("unit", True):
        v.append("unit")
    v.append("rate")
    if has_inst(quote) or cols.get("inst"):     # v2.17.1: supply and installation priced separately (never hidden while priced)
        v += [k for k in ("samt", "inst", "iamt") if k == "inst" or cols.get(k)]
    if cols.get("disc", has_disc):
        v.append("disc")
    if quote.get("gst_lines") or cols.get("gst", len(gst_rates) > 1):
        v.append("gst")
    v.append("amount")
    if quote.get("gst_lines"):          # v2.17.3: GST worked out on every line (a per-document choice)
        v += ["gamt", "tincl"]
    return v


DEFAULT_TITLES = {"sno": "S.No", "desc": "Description", "make": "Make", "model": "Model", "mm": "Make / model", "hsn": "HSN/SAC",
                  "qty": "Qty", "unit": "Unit", "rate": "Rate (₹)", "disc": "Disc %", "gst": "GST %",
                  "amount": "Amount (₹)", "samt": "Supply Amount (₹)", "inst": "Installation Rate (₹)",
                  "iamt": "Installation Amount (₹)", "gamt": "GST Amount (₹)", "tincl": "Total incl. GST (₹)"}
NUMERIC = {"sno", "qty", "unit", "rate", "disc", "gst", "amount", "samt", "inst", "iamt", "gamt", "tincl"}
# min / max column widths in mm (description takes whatever is left)
LIMITS = {"sno": (10, 14), "make": (15, 34), "model": (17, 42), "mm": (22, 40), "hsn": (15, 24), "qty": (10, 20), "unit": (11, 18),
          "rate": (22, 36), "disc": (12, 18), "gst": (12, 16), "amount": (26, 40), "extra": (15, 44),
          "samt": (24, 38), "inst": (22, 36), "iamt": (24, 38), "gamt": (22, 34), "tincl": (26, 40)}
CELL_PAD = 2.8            # left/right padding inside table cells (pt)
EDGE = 2.4                # and a little more at the outer edges of the table


FS_MIN, FS_MAX = 6.0, 24.0


def _clamp(v):
    return float(min(Decimal(str(FS_MAX)), max(Decimal(str(FS_MIN)), v)))


def sec(quote, key):
    """Font size of a section: the quotation's own setting, else the team default, else the built-in default."""
    v = to_dec((quote.get("font_sizes") or {}).get(key))
    if not v and key == "table_header":
        v = to_dec(quote.get("header_font_pt"))          # setting from v1.7
    if not v:
        v = to_dec((quote.get("font_defaults") or {}).get(key))
    return _clamp(v) if v else SECTION_DEFAULTS[key]


def col_fs(quote, c):
    """Font size (pt) of a table column's text rows - per column, else the table text / small default."""
    v = to_dec((quote.get("col_font_pt") or {}).get(c))
    if v:
        return _clamp(v)
    return sec(quote, "table_small" if c.startswith("extra") else "table_text")


def header_fs(quote):
    """Font size (pt) of the table's header row - one setting for the whole row."""
    return sec(quote, "table_header")


def column_titles(quote):
    t = dict(DEFAULT_TITLES)
    t.update({k: v for k, v in (quote.get("col_titles") or {}).items() if str(v or "").strip()})
    for i, h in enumerate(quote.get("extra_headers") or []):
        t[f"extra{i}"] = str(h or "").strip() or f"Column {i + 1}"
    if not (quote.get("col_titles") or {}).get("mm") and (t["make"], t["model"]) != ("Make", "Model"):
        t["mm"] = f"{t['make']} / {t['model']}"
    vis = visible_columns(quote)
    if "inst" in vis and t["rate"] == DEFAULT_TITLES["rate"]:
        t["rate"] = "Supply Rate (₹)"          # next to the installation columns, plain "Rate" would be unclear
    if quote.get("gst_lines") and t["amount"] == DEFAULT_TITLES["amount"]:
        t["amount"] = "Taxable Amount (₹)"
    elif "gst" in vis and t["amount"] == DEFAULT_TITLES["amount"]:
        t["amount"] = "Amount before GST (₹)"  # beside a GST % column, a plain "Amount" reads as if GST were in it
    return t


def money(v, with_symbol=True):
    d = to_dec(v, D0) or D0                        # nothing yet, or "1,000": a draft still prints
    s = fmt_inr(abs(d))
    if with_symbol:
        s = RUPEE + NBSP + s
    return ("-" + NBSP if d < 0 else "") + s


def rate_text(v, with_symbol=False):
    """a rate worked out for an RA bill, with the decimals it has: two at least"""
    whole, _, dec = f"{(to_dec(v, D0) or D0).normalize():f}".partition(".")
    return money(v, with_symbol) if len(dec) <= 2 else money(whole, with_symbol)[:-2] + dec


def _cell_text(it, c):
    if c in ("make", "model"):
        return it.get(c) or ""
    if c == "mm":
        return max(str(it.get("make") or ""), str(it.get("model") or ""), key=len)
    if c == "hsn":
        return it.get("hsn") or ""
    if c == "qty":
        return fmt_qty(to_dec(it.get("qty"), D0))
    if c == "unit":
        return it.get("unit") or ""
    if c == "rate":
        return (rate_text if it.get("rate_exact") else money)(to_dec(it.get("rate"), D0))
    if c == "amount":
        return money(line_net(it))
    if c in ("samt", "iamt"):
        return money(line_split(it)[0 if c == "samt" else 1])
    if c in ("gamt", "tincl"):
        return money(line_net(it) * (max(to_dec(it.get("gst_pct"), D0) or D0, Decimal(28)) / 100 + (1 if c == "tincl" else 0)))
    if c == "inst":
        return money(to_dec(it.get("inst_rate"), D0))
    if c == "disc":
        own = f"{fmt_qty(to_dec(it.get('disc_pct'), D0))}%" if to_dec(it.get("disc_pct"), D0) else money(to_dec(it.get("disc_amt"), D0))
        return max(own, "100.00%", key=len)
    if c == "gst":
        return max(f"{fmt_qty(to_dec(it.get('gst_pct'), D0))}%", "28%", key=len)
    if c.startswith("extra"):
        ex = it.get("extras") or []
        k = int(c[5:])
        return str(ex[k]) if k < len(ex) else ""
    return ""


def _w(text, bold=False, size=FS):
    """Width of text as it will really be drawn: characters the body font lacks are measured in the fallback font."""
    body_name = FONT_B if bold else FONT
    fb_name = (FB_B if bold else FB) or body_name
    body = _cmap(body_name)
    total = 0.0
    run, run_font = [], body_name
    for ch in str(text):
        f = body_name if (ord(ch) in body or ord(ch) < 32) else fb_name
        if f != run_font and run:
            total += pdfmetrics.stringWidth("".join(run), run_font, size)
            run = []
        run_font = f
        run.append(ch)
    if run:
        total += pdfmetrics.stringWidth("".join(run), run_font, size)
    return total


def _content_width(quote, title, c, items, fs, hi):
    """(longest word, width wanted) of a column: its title words and up to 400 items' text"""
    hfs = header_fs(quote)                # title words may break after '/', e.g. HSN/ SAC
    need = word = max((_w(part, True, hfs) for x in title.split() for part in re.split(r"(?<=/)", x) if part), default=0)
    for it in items[:400]:
        txt = _cell_text(it, c)
        if not txt:
            continue
        if c in ("model", "mm"):              # codes: may break after '-' / '/'
            longest = max((code_w(x, fs) for x in re.split(r"(?<=[-/ ])", txt) if x.strip()), default=0)
            whole = code_w(txt, fs)
        else:
            longest = pdfmetrics.stringWidth(txt, FONT_NUM_B, fs) if c in NUMERIC else max((_w(x, size=fs) for x in txt.split()), default=0)
            whole = max(longest, _w(txt, size=fs))
        word = max(word, longest)
        need = max(need, longest, min(whole, hi * mm * 0.9))
    return word, need


def column_widths(quote, vis, W):
    """Size every column to its content (longest word must fit, long text wraps), description gets the rest."""
    titles = column_titles(quote)
    items = [i for i in (quote.get("items") or []) if i.get("type") != "section"]
    user = quote.get("col_widths_mm") or {}
    widths, floor = {}, {}
    for c in vis:
        if c == "desc":
            continue
        lo, hi = LIMITS["extra" if c.startswith("extra") else c]
        fs = col_fs(quote, c)
        k = fs / FS                       # min / max widths scale with the column's font size
        lo, hi = lo * k, hi * k
        word, need = _content_width(quote, titles[c], c, items, fs, hi)
        pad = 2 * CELL_PAD + (EDGE if c in (vis[0], vis[-1]) else 0) + 1.5
        floor[c] = max(lo * mm, min(hi * mm, word + pad)) if c not in NUMERIC else max(lo * mm, word + pad)
        fixed = to_dec(user.get(c))
        if fixed and fixed > 0:          # width set by the user in the editor, kept within sensible bounds (v3.0.0)
            widths[c] = min(max(float(fixed), 5.0, lo * 0.6), max(hi * 2.5, 40.0), 0.6 * W / mm) * mm
        elif c in NUMERIC:               # numbers never wrap
            widths[c] = max(lo * mm, need + pad)
        else:
            widths[c] = max(lo * mm, min(hi * mm, need + pad))
    min_desc = max(50 * mm, 0.3 * W)
    text_cols = [c for c in widths if c not in NUMERIC and c != "hsn" and not to_dec(user.get(c))]

    def squeeze(limit):
        for _ in range(40):
            short = min_desc - (W - sum(widths.values()))
            room = {c: widths[c] - limit[c] for c in text_cols}
            total_room = sum(v for v in room.values() if v > 0)
            if short <= 0 or total_room <= 0.5:
                return
            for c in text_cols:
                if room[c] > 0:
                    widths[c] -= min(room[c], short * room[c] / total_room)

    # 1) shrink text columns down to their longest word; 2) if the description is still too narrow,
    #    let them go to their minimum width (long words then break across lines)
    squeeze(floor)
    if W - sum(widths.values()) < 40 * mm:      # only then may words in other columns break across lines
        min_desc = 40 * mm
        squeeze({c: LIMITS["extra" if c.startswith("extra") else c][0] * mm * col_fs(quote, c) / FS for c in text_cols})
    desc_w = W - sum(widths.values())
    if desc_w < 45 * mm:   # still too wide: shrink everything else proportionally
        scale = (W - 45 * mm) / sum(widths.values())
        least = 2 * CELL_PAD + 6          # every column keeps room for at least a character
        widths = {k: max(v * scale, least) for k, v in widths.items()}
        desc_w = max(W - sum(widths.values()), 30 * mm)
    widths["desc"] = desc_w
    return [widths[c] for c in vis], desc_w


def page_size(quote, orient):
    base = A3 if (quote.get("paper") or "A4") == "A3" else A4
    return landscape(base) if orient == "landscape" else base


MARGIN = 10 * mm          # left and right; what an office printer can always reach


def _usable_width(orient, quote=None):
    return page_size(quote or {}, orient)[0] - 2 * MARGIN


def suggested_orientation(quote):
    """upright, unless the columns leave too little room for the description"""
    _, desc_w = column_widths(quote, visible_columns(quote), _usable_width("portrait", quote))
    return "landscape" if desc_w < 44 * mm else "portrait"


def resolved_orientation(quote):
    o = quote.get("orientation") or "auto"
    return suggested_orientation(quote) if o == "auto" else o


def widths_report(quote):
    """Column widths in mm as they will be printed (for the editor's 'PDF column widths' dialog)."""
    orient = resolved_orientation(quote)
    W = _usable_width(orient, quote)
    vis = visible_columns(quote)
    ws, _ = column_widths(quote, vis, W)
    titles = column_titles(quote)
    return {"orientation": orient, "paper": quote.get("paper") or "A4", "page_width_mm": round(W / mm, 1),
            "header_pt": header_fs(quote),
            "sections": {k: sec(quote, k) for k in SECTION_DEFAULTS},
            "columns": [{"key": c, "title": titles[c], "mm": round(w / mm, 1), "pt": col_fs(quote, c),
                         "fixed": bool(to_dec((quote.get("col_widths_mm") or {}).get(c)))} for c, w in zip(vis, ws, strict=False)]}


# ------------------------------------------------------------------ the documents on this table
def generate_pdf(quote, entity, out_path, logo_path=None, signature_path=None, stamp=None):
    """a quotation, sales order, purchase order or work order (orderpdf.py)"""
    from . import orderpdf
    return orderpdf.build(quote, entity, out_path, logo_path, signature_path, stamp)


def _dfmt(d):
    """a date as 05 Dec 2026; nothing when there is none; anything that is not a date Apex wrote is printed as it is"""
    if not d:
        return ""
    try:
        y, m, dd = str(d)[:10].split("-")
        if not 1 <= int(m) <= 12:
            return str(d)[:20]
        return f"{dd} {['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][int(m) - 1]} {y}"
    except (ValueError, IndexError):
        return str(d)[:20]
