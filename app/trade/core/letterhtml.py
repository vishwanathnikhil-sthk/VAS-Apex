"""The letter body (v5.2): a small, safe set of HTML from the letter editor, and how it prints.

Kept:   p, h3 (a heading), b, i, u, br, ul / ol / li (one level of nesting), table / thead / tbody / tr / th / td,
        img (a photo saved in "10 Letters/Images", by its id), hr data-break (a page break).
        text-align on paragraphs, headings and cells; on a photo: its width (data-w, % of the line) and caption (data-cap).
Dropped: everything else (fonts, colours, classes, scripts, links, styles), keeping the text inside.
The same rules are applied in the editor when you paste, and again here before saving, so what is stored is always clean.
Photos in the same paragraph print side by side; a photo in a table cell fills its cell."""
import logging
import os
import re
from html import escape
from html.parser import HTMLParser

IMG_ID = re.compile(r"\A[a-f0-9]{24}\.(jpg|png)\Z")
ALIGNS = {"left", "center", "right", "justify"}
WIDTHS = ("25", "33", "50", "75", "100")
BLOCK = {"p", "h3", "ul", "ol", "table", "hr"}
VOID = {"br", "img", "hr"}
MAX_IMAGES = 60


class _Node:
    __slots__ = ("tag", "attrs", "kids")

    def __init__(self, tag, attrs=None):
        self.tag, self.attrs, self.kids = tag, attrs or {}, []


_SKIP = {"script", "style", "head", "title", "xml", "template", "noscript", "svg", "math", "iframe", "object"}


DEEPEST = 60                               # no letter nests this deep; a made-up one would run Python out of stack


class _Parse(HTMLParser):
    """builds a small tree; whatever is inside a skipped element (script, svg ...) is dropped. Skipped elements are
    tracked on a stack, so a self-closing one (<svg/>) or a stray end tag never swallows the rest of the letter."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = _Node("root")
        self.stack = [self.root]
        self.skips = []
        self.over = []                      # opened below DEEPEST: their words are kept, the nesting is not

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self.skips.append(tag)
            return
        if self.skips:
            return
        if len(self.stack) > DEEPEST and tag not in VOID:
            self.over.append(tag)
            return
        n = _Node(tag, {k: (v or "") for k, v in attrs})
        self.stack[-1].kids.append(n)
        if tag not in VOID:
            self.stack.append(n)

    def handle_startendtag(self, tag, attrs):
        if tag in _SKIP or self.skips:
            return                          # <svg/>: nothing inside, nothing to close
        n = _Node(tag, {k: (v or "") for k, v in attrs})
        self.stack[-1].kids.append(n)

    def handle_endtag(self, tag):
        if tag in _SKIP:
            if tag in self.skips:           # close up to the matching skipped element
                while self.skips and self.skips.pop() != tag:
                    pass
            return
        if self.skips or tag in VOID:
            return
        if tag in self.over:
            while self.over.pop() != tag:
                pass
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if not self.skips and data:
            self.stack[-1].kids.append(data)


def _align(attrs):
    m = re.search(r"text-align\s*:\s*([a-z]+)", attrs.get("style", ""), re.I)
    a = (m.group(1).lower() if m else attrs.get("align", "").lower())
    return a if a in ALIGNS else ""


# ---------------------------------------------------------------- cleaning: any HTML -> the kept set
def _inline(nodes, out, in_cell=False):
    """inline content: text, b/i/u, br, img"""
    for n in nodes:
        if isinstance(n, str):
            t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u200b\ufeff]", "", n)
            t = re.sub(r"\s+", " ", t)
            if t:
                out.append(escape(t, quote=False))
            continue
        tag = n.tag
        if tag in ("b", "strong"):
            out.append("<b>"); _inline(n.kids, out, in_cell); out.append("</b>")
        elif tag in ("i", "em"):
            out.append("<i>"); _inline(n.kids, out, in_cell); out.append("</i>")
        elif tag == "u":
            out.append("<u>"); _inline(n.kids, out, in_cell); out.append("</u>")
        elif tag == "br":
            out.append("<br>")
        elif tag == "img":
            iid = n.attrs.get("data-id", "")
            if IMG_ID.match(iid):
                w = n.attrs.get("data-w", "")
                w = w if w in WIDTHS else ("100" if in_cell else "50")
                cap = re.sub(r"\s+", " ", n.attrs.get("data-cap", ""))[:200]
                out.append(f'<img data-id="{iid}" data-w="{w}"' + (f' data-cap="{escape(cap)}"' if cap else "") + ">")
        elif tag in ("p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "pre"):
            if out and out[-1] != "<br>":
                out.append("<br>")
            _inline(n.kids, out, in_cell)
        elif tag in ("ul", "ol", "table", "tbody", "thead", "tr"):
            _inline(n.kids, out, in_cell)
        elif tag in ("td", "th"):
            _inline(n.kids, out, in_cell); out.append(" ")
        else:                       # span, a, font, o:p and anything else: keep only what is inside
            _inline(n.kids, out, in_cell)
    return out


def _tidy(parts):
    s = "".join(parts)
    s = re.sub(r"(<br>\s*)+$", "", s.strip())
    s = re.sub(r"^(\s*<br>)+", "", s)
    s = re.sub(r"<(b|i|u)>\s*</\1>", "", s)
    return s.strip()


def _list(n, depth=0):
    tag = "ol" if n.tag == "ol" else "ul"
    items = []
    for k in n.kids:
        if isinstance(k, str):
            if k.strip():
                items.append("<li>" + escape(k.strip(), quote=False) + "</li>")
            continue
        if k.tag == "li":
            inl, sub = [], []
            for c in k.kids:
                if not isinstance(c, str) and c.tag in ("ul", "ol") and depth < 1:
                    sub.append(_list(c, depth + 1))
                else:
                    _inline([c], inl)
            items.append("<li>" + _tidy(inl) + "".join(sub) + "</li>")
        elif k.tag in ("ul", "ol") and depth < 1:
            if items:
                items[-1] = items[-1][:-5] + _list(k, depth + 1) + "</li>"
            else:
                items.append("<li>" + _list(k, depth + 1) + "</li>")
        else:
            inl = _tidy(_inline([k], []))
            if inl:
                items.append("<li>" + inl + "</li>")
    return f"<{tag}>" + "".join(items) + f"</{tag}>" if items else ""


def _rows(n, out, head):
    for k in n.kids:
        if isinstance(k, str):
            continue
        if k.tag == "tr":
            cells = []
            tds = [c for c in k.kids if not isinstance(c, str) and c.tag in ("td", "th")]
            row_head = head or bool(tds) and all(c.tag == "th" for c in tds)
            for c in tds:
                al = _align(c.attrs)
                t = "th" if (row_head or c.tag == "th") else "td"
                cells.append(f"<{t}" + (f' style="text-align:{al}"' if al else "") + ">" + _tidy(_inline(c.kids, [], True)) + f"</{t}>")
            if cells:
                out.append((row_head, "<tr>" + "".join(cells[:12]) + "</tr>", len(cells[:12])))
        elif k.tag in ("thead", "tbody", "tfoot", "table"):
            _rows(k, out, head or k.tag == "thead")


def _table(n):
    rows = []
    _rows(n, rows, False)
    if not rows or not max(c for _, _, c in rows):
        return ""
    rows = rows[:400]
    width = max(c for _, _, c in rows)
    fixed = []
    for h, r, c in rows:
        if c < width:
            r = r[:-5] + (("<th></th>" if h else "<td></td>") * (width - c)) + "</tr>"
        fixed.append((h, r))
    n = 0
    while n < len(fixed) and fixed[n][0]:      # only the header rows at the top repeat on each page
        n += 1
    head = [r for _, r in fixed[:n]]
    body = [r for _, r in fixed[n:]]
    return "<table>" + ("<thead>" + "".join(head) + "</thead>" if head else "") + "<tbody>" + "".join(body) + "</tbody></table>"


_BLOCKS = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "table", "blockquote", "pre", "hr", "section", "article"}


def _has_block(n):
    return any(not isinstance(k, str) and (k.tag in _BLOCKS or _has_block(k)) for k in n.kids)


def _blocks(nodes, out, loose):
    for n in nodes:
        if not isinstance(n, str) and n.tag in ("b", "strong", "i", "em", "u", "span", "a", "font", "small", "big") and _has_block(n):
            _flush(out, loose)               # a bold / span wrapped round whole paragraphs or a table: keep the blocks
            _blocks(n.kids, out, loose)
            _flush(out, loose)
            continue
        if isinstance(n, str) or n.tag in ("b", "strong", "i", "em", "u", "br", "img", "span", "a", "font", "o:p", "sub", "sup", "small", "big"):
            loose.append(n)
            continue
        _flush(out, loose)
        tag = n.tag
        if tag in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "li", "dt", "dd"):
            if any(not isinstance(k, str) and (k.tag in ("table", "ul", "ol", "p", "div", "h3") or _has_block(k)) for k in n.kids):
                inner = []
                _blocks(n.kids, out, inner)       # a block that holds a table or list: its parts become blocks, and so do the words after them
                _flush(out, inner)
                continue
            h = tag in ("h1", "h2", "h3", "h4")
            al = _align(n.attrs)
            inner = _tidy(_inline(n.kids, []))
            t = "h3" if h else "p"
            out.append(f"<{t}" + (f' style="text-align:{al}"' if al else "") + ">" + inner + f"</{t}>")
        elif tag in ("ul", "ol"):
            s = _list(n)
            if s:
                out.append(s)
        elif tag == "table":
            s = _table(n)
            if s:
                out.append(s)
        elif tag == "hr":
            out.append('<hr data-break="1">')
        else:                                     # div, section, body, html, article ...
            _blocks(n.kids, out, loose)
            _flush(out, loose)
    return out


def _flush(out, loose):
    if loose:
        inner = _tidy(_inline(loose, []))
        if inner:
            out.append("<p>" + inner + "</p>")
        loose.clear()


def clean(html):
    """any HTML (the editor, pasted Word / Excel / web) -> the kept set, as text"""
    p = _Parse()
    try:
        p.feed(str(html or "")[:2_000_000])
        p.close()
    except Exception as _ex:       # a broken fragment keeps what was read
        logging.getLogger("compass." + __name__).debug("core/letterhtml.py clean: %s", _ex)
    loose = []
    out = _blocks(p.root.kids, [], loose)
    _flush(out, loose)
    # an empty paragraph is a blank line the writer wanted (kept, but never more than two together)
    res, empties = [], 0
    for b in out:
        if b in ("<p></p>",):
            empties += 1
            if empties > 2:
                continue
        else:
            empties = 0
        res.append(b)
    while res and res[-1] == "<p></p>":
        res.pop()
    s = "".join(res)
    if len(re.findall(r"<img ", s)) > MAX_IMAGES:
        raise ValueError(f"A letter can carry at most {MAX_IMAGES} photos.")
    return s[:600_000]


def image_ids(html):
    return re.findall(r'data-id="([a-f0-9]{24}\.(?:jpg|png))"', html or "")


def from_markup(text, inline):
    """the plain typing rules of the letter templates -> HTML (blank line = paragraph, "- " bullet, "1. " numbered)"""
    from .letters import blocks
    out = []
    esc = lambda s: escape(s, quote=False)  # noqa: E731
    for kind, v in blocks(text or ""):
        if kind == "p":
            out.append("<p>" + inline(v, esc).replace("<br/>", "<br>") + "</p>")
        elif kind == "space":
            out.extend(["<p></p>"] * int(v))
        elif kind in ("ul", "ol"):
            out.append(f"<{kind}>" + "".join("<li>" + inline(x, esc) + "</li>" for x in v) + f"</{kind}>")
    return "".join(out)


def plain(html, n=200):
    """the text of a body, for searching and the register"""
    t = re.sub(r"<[^>]+>", " ", html or "")
    from html import unescape
    return re.sub(r"\s+", " ", unescape(t)).strip()[:n]


# ---------------------------------------------------------------- printing: the kept set -> reportlab
def flowables(html, look, frame_w, image_path, st):
    """look: colours (ind, red, mut, rule, ink); image_path(id) -> file or None; st(**kw) -> ParagraphStyle"""
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import (Image, KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph, Spacer, Table,
                                    TableStyle)
    from reportlab.lib.utils import ImageReader
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
    from .pdfgen import esc as _pdf                        # the rupee sign and other signs come from the font that has them
    AL = {"left": TA_LEFT, "center": TA_CENTER, "right": TA_RIGHT, "justify": TA_JUSTIFY}
    MAXH = 150 * mm
    body = st(spaceAfter=7, alignment=TA_JUSTIFY)
    p = _Parse()
    p.feed(html or "")
    p.close()

    def markup(nodes):
        """inline nodes -> (paragraph markup, [image nodes])"""
        txt, imgs = [], []

        def walk(ns):
            for n in ns:
                if isinstance(n, str):
                    txt.append(_pdf(n))
                elif n.tag in ("b", "i", "u"):
                    txt.append(f"<{n.tag}>"); walk(n.kids); txt.append(f"</{n.tag}>")
                elif n.tag == "br":
                    txt.append("<br/>")
                elif n.tag == "img":
                    imgs.append(n)
                else:
                    walk(n.kids)
        walk(nodes)
        s = "".join(txt).strip()
        s = re.sub(r"^(<br/>\s*)+|(\s*<br/>)+$", "", s)
        return s, imgs

    def picture(n, width, maxh=MAXH):
        """one photo at this width (points), with its caption; None if the file is gone"""
        path = image_path(n.attrs.get("data-id", ""))
        if not path:
            return [Paragraph(f'<font color="#9A2A22">[Photo missing: {escape(n.attrs.get("data-id", ""))}]</font>', st(fontSize=8.5))]
        try:
            iw, ih = ImageReader(path).getSize()
        except Exception:       # noqa - a damaged photo prints as a note, the letter still prints
            iw = ih = 0
        if not iw or not ih:
            return [Paragraph('<font color="#9A2A22">[This photo could not be read]</font>', st(fontSize=8.5))]
        w = width
        h = w * ih / iw
        if h > maxh:
            h, w = maxh, maxh * iw / ih
        out = [Image(path, width=w, height=h)]
        cap = n.attrs.get("data-cap", "")
        if cap:
            out.append(Paragraph(_pdf(cap), st(fontSize=8.5, leading=11, alignment=TA_CENTER, textColor=look.mut, spaceBefore=2)))
        return out

    def photo_row(imgs, align):
        if len(imgs) > 4:                                 # more than fit side by side: they go on in the next row
            return [x for i in range(0, len(imgs), 4) for x in photo_row(imgs[i:i + 4], align)]
        ws = [_width(i.attrs.get("data-w")) for i in imgs]
        tot = sum(ws)
        gap = 4 * mm
        if len(imgs) == 1:
            w = frame_w * ws[0] / 100
            fl = picture(imgs[0], w)
            t = Table([[fl]], colWidths=[w])
            t.hAlign = {"left": "LEFT", "right": "RIGHT"}.get(align, "CENTER")
        else:
            scale = min(1, (frame_w - gap * (len(imgs) - 1)) / (frame_w * tot / 100))
            cols = [frame_w * x / 100 * scale for x in ws]
            t = Table([[picture(i, c) for i, c in zip(imgs, cols, strict=False)]], colWidths=[c + gap for c in cols[:-1]] + [cols[-1]])
            t.hAlign = "CENTER"
        t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                               ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
        return [Spacer(1, 2 * mm), KeepTogether([t]), Spacer(1, 4 * mm)]

    def lst(n, depth=0):
        items = []
        for li in n.kids:
            if isinstance(li, str) or li.tag != "li":
                continue
            inl = [k for k in li.kids if isinstance(k, str) or k.tag not in ("ul", "ol")]
            subs = [k for k in li.kids if not isinstance(k, str) and k.tag in ("ul", "ol")]
            s, imgs = markup(inl)
            parts = [Paragraph(s or "&nbsp;", st(spaceAfter=2))]
            if imgs:
                parts += photo_row(imgs, "left")
            for sb in subs:
                parts.append(lst(sb, depth + 1))
            items.append(ListItem(parts if len(parts) > 1 else parts[0], leftIndent=14))
        if n.tag == "ol":
            return ListFlowable(items, bulletType="1" if depth == 0 else "a", bulletFormat="%s.", leftIndent=16, bulletFontName=look.font,
                                bulletFontSize=10.5, spaceAfter=7 if depth == 0 else 2)
        return ListFlowable(items, bulletType="bullet", start="•" if depth == 0 else "–", leftIndent=14,
                            bulletColor=look.red, spaceAfter=7 if depth == 0 else 2)

    def table(n):
        rows, heads = [], 0
        for part in n.kids:
            if isinstance(part, str):
                continue
            for tr in (part.kids if part.tag in ("thead", "tbody") else [part]):
                if isinstance(tr, str) or tr.tag != "tr":
                    continue
                cells = [c for c in tr.kids if not isinstance(c, str) and c.tag in ("td", "th")]
                if part.tag == "thead" or (cells and all(c.tag == "th" for c in cells) and len(rows) == heads):
                    heads += 1
                rows.append(cells)
        if not rows:
            return []
        ncol = max(len(r) for r in rows)
        if not ncol:
            return []
        # column widths: by how much each column holds (a photo counts as a lot), never narrower than 9% of the line
        wt = [4.0] * ncol
        for r in rows:
            for j, c in enumerate(r):
                s, imgs = markup(c.kids)
                ln = len(re.sub(r"<[^>]+>", "", s)) + (22 if imgs else 0)
                wt[j] = max(wt[j], min(ln, 60) + 3)
        tot = sum(wt)
        cw = [max(frame_w * 0.09, frame_w * w / tot) for w in wt]
        k = frame_w / sum(cw)
        cw = [w * k for w in cw]
        data, style = [], [("GRID", (0, 0), (-1, -1), 0.5, look.rule), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
        for i, r in enumerate(rows):
            line = []
            for j in range(ncol):
                c = r[j] if j < len(r) else None
                if c is None:
                    line.append("")
                    continue
                s, imgs = markup(c.kids)
                al = AL.get(_align(c.attrs), TA_LEFT)
                hd = i < heads
                cell = []
                if s:
                    cell.append(Paragraph(s, st(fontSize=9.5, leading=12.5, alignment=al,
                                                textColor=colors.white if hd else look.ink, fontName=look.font_b if hd else look.font)))
                for im in imgs:
                    cell += picture(im, cw[j] - 8, 60 * mm)
                line.append(cell or "")
            data.append(line)
        if heads:
            style.append(("BACKGROUND", (0, 0), (-1, heads - 1), look.ind))
        t = Table(data, colWidths=cw, repeatRows=heads, hAlign="LEFT")
        t.setStyle(TableStyle(style))
        return [Spacer(1, 1 * mm), t, Spacer(1, 5 * mm)]

    out = []
    for n in p.root.kids:
        if isinstance(n, str):
            if n.strip():
                out.append(Paragraph(_pdf(n.strip()), body))
            continue
        if n.tag in ("p", "h3"):
            s, imgs = markup(n.kids)
            al = _align(n.attrs)
            if n.tag == "h3":
                if s:
                    out.append(Paragraph(f"<b>{s}</b>", st(fontSize=11.5, leading=15, textColor=look.ind, spaceBefore=4, spaceAfter=5,
                                                          alignment=AL.get(al, TA_LEFT))))
            elif s:
                out.append(Paragraph(s, st(spaceAfter=7, alignment=AL.get(al, TA_JUSTIFY))))
            elif not imgs:
                out.append(Spacer(1, 5 * mm))
            if imgs:
                out += photo_row(imgs, al)
        elif n.tag in ("ul", "ol"):
            out.append(lst(n))
        elif n.tag == "table":
            out += table(n)
        elif n.tag == "hr":
            out.append(PageBreak())
    return out


def _width(v):
    """a photo's width in % of the line: one of the allowed widths, else half"""
    return int(v) if v in WIDTHS else 50


def resolve(folder):
    """image id -> its file in the Images folder (or None)"""
    def f(iid):
        if not IMG_ID.match(iid or ""):
            return None
        path = os.path.join(folder, iid)
        return path if os.path.exists(path) else None
    return f
