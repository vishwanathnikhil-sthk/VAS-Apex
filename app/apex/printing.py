"""The quotation as a PDF. The preview on screen is this same file, so what is checked is what is sent (X14)."""
import io
import json
from functools import lru_cache
from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, Frame, Image, KeepTogether, PageTemplate, Paragraph, Spacer, Table, TableStyle

import apex

from .bill import QR_MOST
from .rules.calc import D0 as D0_
from .rules.calc import STATES, amount_in_words, fmt_inr, fmt_qty, to_dec
from .rules.pricing import LINES, paise
from .sales import show_date

HERE = Path(__file__).parent
INK, MUTED, RULE, TINT, EMBER = (HexColor(c) for c in ("#191919", "#5C5C5C", "#E0E0E0", "#F5F5F5", "#D9551F"))
SIDE = 16 * mm


@lru_cache(maxsize=1)
def fonts():
    for n in ("Regular", "SemiBold", "Bold"):
        pdfmetrics.registerFont(TTFont(f"Inter-{n}", str(HERE / "pdf" / f"Inter-{n}.ttf")))
    return True


def para(text, size=8.6, font="Regular", color=INK, align=0, lead=None):
    st = ParagraphStyle("x", fontName=f"Inter-{font}", fontSize=size, leading=lead or size * 1.36, textColor=color, alignment=align, splitLongWords=1)
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), st)


class _Doc(BaseDocTemplate):
    """Counts pages first, so each page can say 'Page 2 of 5'."""

    def __init__(self, buf, foot, draft, total, **kw):
        super().__init__(buf, **kw)
        self.foot, self.draft, self.total_pages = foot, draft, total
        frame = Frame(SIDE, 18 * mm, A4[0] - 2 * SIDE, A4[1] - 32 * mm, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        self.addPageTemplates(PageTemplate(id="p", frames=[frame], onPage=self._page))

    def _page(self, c, doc):
        c.saveState()
        if apex.TEST:                                            # the TEST copy says so on every paper
            c.setFont("Inter-Bold", 58)
            c.setFillColor(HexColor("#E0E0E0"))
            c.translate(A4[0] / 2, A4[1] * .28)
            c.rotate(35)
            c.drawCentredString(0, 0, "TEST BUILD")
            c.restoreState()
            c.saveState()
        if self.draft:
            c.setFont("Inter-Bold", 64)
            c.setFillColor(HexColor("#E0E0E0"))
            c.translate(A4[0] / 2, A4[1] / 2)
            c.rotate(38)
            c.drawCentredString(0, 0, self.draft)
            c.restoreState()
            c.saveState()
        c.setStrokeColor(RULE)
        c.line(SIDE, 14 * mm, A4[0] - SIDE, 14 * mm)
        c.setFont("Inter-Regular", 7.4)
        c.setFillColor(MUTED)
        c.drawString(SIDE, 10 * mm, self.foot)
        c.drawRightString(A4[0] - SIDE, 10 * mm, f"Page {doc.page} of {self.total_pages}" if self.total_pages else "")
        c.restoreState()


def quotation(q, lines, t, company):
    fonts()
    draft = {"Draft": "DRAFT", "Waiting For Approval": "NOT APPROVED", "Replaced": "REPLACED"}.get(q["status"], "")
    count = _build(q, lines, t, company, draft, 0)[1]
    return _build(q, lines, t, company, draft, count)[0]


def _build(q, lines, t, company, draft, total):
    cust = json.loads(q["customer"])
    name = f"{q['number']}" + (f" version {q['version']}" if q["version"] > 1 else "")
    buf = io.BytesIO()
    doc = _Doc(buf, f"{company['name']} · Quotation {name}", draft, total, pagesize=A4, title=f"Quotation {name}", author=company["name"], lang="en-IN")
    wide = A4[0] - 2 * SIDE
    logo = Image(str(HERE / "static" / "vijethaarc-logo.png"), width=52 * mm, height=52 * mm * 120 / 536)
    logo.hAlign = "LEFT"
    head = [para(company["name"], 9.4, "Bold", align=TA_RIGHT), para(company["address"], 7.6, color=MUTED, align=TA_RIGHT),
            para(" · ".join(x for x in (f"GSTIN {company['gstin']}" if company["gstin"] else "", f"CIN {company['cin']}" if company["cin"] else "") if x), 7.6, color=MUTED, align=TA_RIGHT)]
    if company["phone"] or company["email"]:
        head.append(para(" · ".join(x for x in (company["phone"], company["email"]) if x), 7.6, color=MUTED, align=TA_RIGHT))
    flow = [Table([[logo, head]], colWidths=[wide * .4, wide * .6], style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]),
            Spacer(1, 5 * mm)]
    flow += [Table([[para("Quotation", 17, "Bold"), para(name, 11, "SemiBold", align=TA_RIGHT)]], colWidths=[wide * .5, wide * .5],
                   style=[("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LINEBELOW", (0, 0), (-1, -1), 1.6, EMBER), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]),
             Spacer(1, 4 * mm)]
    to = [para("To", 7.6, "SemiBold", MUTED), para(cust["name"], 9.4, "SemiBold")]
    if cust["address"]:
        to.append(para(cust["address"]))
    to.append(para(f"State: {STATES.get(cust['state_code'], 'Not stated')} ({cust['state_code']})"))
    if cust["gstin"]:
        to.append(para(f"GSTIN: {cust['gstin']}"))
    if cust["contact"]:
        to.append(para(f"Attention: {cust['contact']}"))
    info = [para("Work", 7.6, "SemiBold", MUTED), para(q["title"], 9.4, "SemiBold")]
    if q["site"]:
        info.append(para(f"Site: {q['site']}"))
    info += [para(f"Date: {show_date(q['dated'])}"), para(f"Valid until: {show_date(q['valid_until'])}")]
    flow += [Table([[to, info]], colWidths=[wide * .54, wide * .46], style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]), Spacer(1, 4 * mm)]

    makes, codes = any(x["make"] for x in lines), any(x["hsn"] for x in lines)          # an empty column only takes room
    cols = [12 * mm, 0, 24 * mm if makes else 0, 17 * mm if codes else 0, 17 * mm, 13 * mm, 23 * mm, 11 * mm, 27 * mm]
    cols[1] = wide - sum(cols)
    keep = [i for i in range(9) if (i != 2 or makes) and (i != 3 or codes)]
    H = ["No.", "Description", "Make", "HSN/SAC", "Qty", "Unit", "Rate (₹)", "GST", "Amount (₹)"]
    right = {4, 6, 7, 8}
    rows = [[para(H[i], 7.6, "SemiBold", align=TA_RIGHT if i in right else 0) for i in keep]]
    st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), TINT), ("LINEBELOW", (0, 0), (-1, -1), .5, RULE), ("LINEABOVE", (0, 0), (-1, 0), .8, INK),
          ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    for i, x in enumerate(lines):
        n = len(rows)
        if x["kind"] == "section":
            rows.append([para(x["no"], 8.4, "Bold"), para(x["descr"], 8.8, "Bold")] + [""] * (len(keep) - 2))
            st += [("SPAN", (1, n), (-1, n)), ("BACKGROUND", (0, n), (-1, n), TINT), ("NOSPLIT", (0, n), (-1, min(n + 1, n + 1 if i + 1 < len(lines) else n)))]
            continue
        cells = [x["no"], x["descr"], x["make"], x["hsn"], fmt_qty(to_dec(x["qty"])), x["unit"], fmt_inr(x["rate"]), f"{x['gst_pct']}%", fmt_inr(t["lines"][i]["amount"])]
        # a very long description is cut into rows, so it can run over a page
        chunks = _chunks(x["descr"])
        rows.append([para(chunks[0] if c == 1 else cells[c], 8.2, align=TA_RIGHT if c in right else 0) for c in keep])
        for more in chunks[1:]:
            rows.append(["", para(more, 8.2)] + [""] * (len(keep) - 2))
            st += [("LINEBELOW", (0, len(rows) - 2), (-1, len(rows) - 2), .5, HexColor("#FFFFFF"))]
    flow.append(Table(rows, colWidths=[cols[i] for i in keep], repeatRows=1, style=TableStyle(st)))

    tot = [("Total of items", t["subtotal"])]
    if to_dec(t["discount"]):
        tot += [(f"Discount {fmt_qty(to_dec(q['disc_pct']))}%", "-" + t["discount"]), ("Taxable value", t["taxable"])]
    tot += [(r["label"], r["amount"]) for r in t["tax_rows"] if r["rate"] != "0"]
    if to_dec(t["round_off"]):
        tot.append(("Round off", t["round_off"]))
    body = [[para(a, 8.4), para(fmt_inr(b), 8.4, align=TA_RIGHT)] for a, b in tot] + [[para("Total (₹)", 9.6, "Bold"), para(fmt_inr(t["grand"]), 9.6, "Bold", align=TA_RIGHT)]]
    box = Table(body, colWidths=[44 * mm, 34 * mm], style=[("LINEABOVE", (0, -1), (-1, -1), .8, INK), ("BACKGROUND", (0, -1), (-1, -1), TINT), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)])
    flow += [Spacer(1, 3 * mm), KeepTogether([Table([[[para("Amount in words", 7.6, "SemiBold", MUTED), para(t["words"], 8.8, "SemiBold")], box]], colWidths=[wide - 78 * mm, 78 * mm],
             style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)])])]
    if q["terms"].strip():
        flow += [Spacer(1, 5 * mm), para("Terms", 9.4, "Bold"), Spacer(1, 1 * mm)] + [para(p, 8.2) for p in q["terms"].split("\n") if p.strip()]
    if company["bank"]:
        flow += [Spacer(1, 3 * mm), KeepTogether([para("Bank details", 9.4, "Bold"), para(company["bank"], 8.2)])]
    flow += [Spacer(1, 8 * mm), KeepTogether([para(f"For {company['name']}", 8.8, "SemiBold", align=TA_RIGHT), Spacer(1, 14 * mm), para(company["signatory"] or "Authorised Signatory", 8.6, align=TA_RIGHT)])]
    doc.build(flow)
    return buf.getvalue(), doc.page


def _chunks(s, size=900):
    out, cur = [], ""
    for ln in s.split("\n"):
        while len(ln) > size:
            cut = ln.rfind(" ", 0, size)
            cut = cut if cut > 0 else size
            out.append((cur + "\n" + ln[:cut]).strip("\n") if cur else ln[:cut])
            cur, ln = "", ln[cut:].lstrip()
        if cur and (len(cur) + len(ln) > size or cur.count("\n") > 18):
            out.append(cur)
            cur = ln
        else:
            cur = f"{cur}\n{ln}" if cur else ln
    return out + [cur] if cur or not out else out


# ------------------------------------------------------------------ the other papers, all laid out the same way
def _paper(kind, number, company, left, right, head, rows, totals, words, after, draft="", stamp=None):
    """left and right: [(text, bold)]. rows: [(section?, cells)]. head: [(name, width in mm or 0, right-aligned?)]. Built twice, so pages can be counted."""
    fonts()
    total = 0
    for _ in range(2):
        buf = io.BytesIO()
        doc = _Doc(buf, f"{company['name']} · {kind} {number}".strip(), draft, total, pagesize=A4, title=f"{kind} {number}".strip(), author=company["name"], lang="en-IN")
        doc.build(_paper_flow(kind, number, company, left, right, head, rows, totals, words, after, stamp))
        total = doc.page
    return buf.getvalue()


def _paper_flow(kind, number, company, left, right, head, rows, totals, words, after, stamp):
    wide, flat = A4[0] - 2 * SIDE, [("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]
    logo = Image(str(HERE / "static" / "vijethaarc-logo.png"), width=52 * mm, height=52 * mm * 120 / 536)
    logo.hAlign = "LEFT"
    ids = " · ".join(x for x in (f"GSTIN {company['gstin']}" if company["gstin"] else "", f"CIN {company['cin']}" if company["cin"] else "") if x)
    top = [para(company["name"], 9.4, "Bold", align=TA_RIGHT)] + [para(x, 7.6, color=MUTED, align=TA_RIGHT) for x in (company["address"], ids, " · ".join(x for x in (company["phone"], company["email"]) if x)) if x]
    flow = [Table([[logo, top]], colWidths=[wide * .4, wide * .6], style=[("VALIGN", (0, 0), (-1, -1), "TOP"), *flat]), Spacer(1, 5 * mm),
            Table([[para(kind, 17, "Bold"), para(number, 11, "SemiBold", align=TA_RIGHT)]], colWidths=[wide * .55, wide * .45], style=[("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LINEBELOW", (0, 0), (-1, -1), 1.6, EMBER), *flat, ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]), Spacer(1, 4 * mm)]
    side = lambda xs: [para(xs[0][0], 7.6, "SemiBold", MUTED)] + [para(t, 9.4 if b else 8.6, "SemiBold" if b else "Regular") for t, b in xs[1:] if t]  # noqa: E731
    cells, widths = [side(left), side(right)], [wide * .54, wide * .46]
    if stamp:
        cells, widths = [*cells, stamp], [wide * .42, wide * .34, wide * .24]
    flow += [Table([cells], colWidths=widths, style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]), Spacer(1, 4 * mm)]
    w = [h[1] * mm for h in head]
    w[w.index(0)] = wide - sum(w)
    body = [[para(h[0], 7.6, "SemiBold", align=TA_RIGHT if h[2] else 0) for h in head]]
    st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), TINT), ("LINEBELOW", (0, 0), (-1, -1), .5, RULE), ("LINEABOVE", (0, 0), (-1, 0), .8, INK), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
          ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    main = next(i for i, h in enumerate(head) if h[1] == 0)
    for sec, cs in rows:
        if sec:
            body.append([para(cs[0], 8.8, "Bold")] + [""] * (len(head) - 1))
            st += [("SPAN", (0, len(body) - 1), (-1, len(body) - 1)), ("BACKGROUND", (0, len(body) - 1), (-1, len(body) - 1), TINT)]
            continue
        parts = _chunks(cs[main])
        body.append([para(parts[0] if i == main else c, 8.2, align=TA_RIGHT if head[i][2] else 0) for i, c in enumerate(cs)])
        for more in parts[1:]:
            st.append(("LINEBELOW", (0, len(body) - 1), (-1, len(body) - 1), .5, HexColor("#FFFFFF")))
            body.append(["" if i != main else para(more, 8.2) for i in range(len(head))])
    flow.append(Table(body, colWidths=w, repeatRows=1, style=TableStyle(st)))
    if totals:
        t = [[para(a, 9.6 if b else 8.4, "Bold" if b else "Regular"), para(v, 9.6 if b else 8.4, "Bold" if b else "Regular", align=TA_RIGHT)] for a, v, b in totals]
        lines = [("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)] + [x for i, r in enumerate(totals) if r[2] for x in (("LINEABOVE", (0, i), (-1, i), .8, INK), ("BACKGROUND", (0, i), (-1, i), TINT))]
        flow += [Spacer(1, 3 * mm), KeepTogether([Table([[[para("Amount in words", 7.6, "SemiBold", MUTED), para(words, 8.8, "SemiBold")] if words else "", Table(t, colWidths=[46 * mm, 34 * mm], style=lines)]], colWidths=[wide - 80 * mm, 80 * mm], style=[("VALIGN", (0, 0), (-1, -1), "TOP"), *flat])])]
    for name, txt in after:
        if txt.strip():
            flow += [Spacer(1, 4 * mm), para(name, 9.4, "Bold"), Spacer(1, 1 * mm)] + [para(x, 8.2) for x in txt.split("\n") if x.strip()]
    return flow + [Spacer(1, 8 * mm), KeepTogether([para(f"For {company['name']}", 8.8, "SemiBold", align=TA_RIGHT), Spacer(1, 14 * mm), para(company["signatory"] or "Authorised Signatory", 8.6, align=TA_RIGHT)])]


def _rs(p):
    return fmt_inr(Decimal(p) / 100)


def _party(word, x):
    place = " ".join(v for v in ((x["city"], x["pin"]) if "city" in x.keys() else ()) if v)  # noqa: SIM118 - a database row has keys() but no "in"
    return [(word, 0), (x["name"], 1), (x["address"], 0), (place, 0), (f"State: {STATES.get(x['state_code'], 'Not stated')} ({x['state_code']})", 0), (f"GSTIN: {x['gstin']}" if x["gstin"] else "Not registered under GST", 0)]


def _taxes(table, inter):
    out = []
    for t in table:
        r = to_dec(t["rate"])
        if r:
            out += [(f"IGST @ {fmt_qty(r)}%", _rs(t["igst"]), 0)] if inter else [(f"CGST @ {fmt_qty(r / 2)}%", _rs(t["cgst"]), 0), (f"SGST @ {fmt_qty(r / 2)}%", _rs(t["sgst"]), 0)]
    return out


def invoice(v, lines, table, inter, p, cust, company, terms, against):
    note, qr, rc = v["kind"] == "Credit Note", v["qr"], bool(v["reverse_charge"])
    right = [("Work", 0), (p["title"], 1), (f"Date: {show_date(v['dated'])}", 0), (f"Due date: {show_date(v['due'])}" if not note else f"Against invoice {against['number']} of {show_date(against['dated'])}" if against else "", 0), (f"Your order: {p['po_number']} of {show_date(p['po_date'])}", 0),
             (f"Place of supply: {STATES.get(cust['pos'], 'Not stated')} ({cust['pos']})", 0), (f"Tax under reverse charge: {'Yes' if rc else 'No'}", 0)]
    head = [("No.", 9, 0), ("Description", 0, 0), ("HSN/SAC", 17, 0), ("Qty", 16, 1), ("Unit", 13, 0), ("Rate (₹)", 22, 1), ("GST", 11, 1), ("Taxable (₹)", 26, 1)]
    rows, last = [], None
    many = len({x["line"] for x in lines}) > 1
    for i, x in enumerate(lines, 1):
        if many and x["line"] != last:
            rows.append((True, [LINES.get(x["line"], "Company")]))
            last = x["line"]
        q = to_dec(x["qty"])
        full = to_dec(x["amount"]) / 100 / q if q else D0_
        rows.append((False, [str(i), x["descr"], x["hsn"], fmt_qty(q) if q else "", x["unit"] if q else "", fmt_inr(full) if q else "", f"{fmt_qty(to_dec(x['gst_pct']))}%", _rs(x["amount"])]))
    taxes = _taxes(table, inter)
    tot = [("Taxable value", _rs(v["taxable"]), 0), *([] if rc else taxes)]
    if v["round_off"]:
        tot.append(("Round off", _rs(v["round_off"]), 0))
    tot.append(("Total (₹)", _rs(v["grand"]), 1))
    if v["retention"]:
        tot.append((f"Retention, due {show_date(v['retention_due'])}", "-" + _rs(v["retention"]), 0))
    if v["advance"]:
        tot.append(("Less: Advance adjusted", "-" + _rs(v["advance"]), 0))
    if v["retention"] or v["advance"]:
        tot.append(("Net amount payable (₹)", _rs(v["grand"] - v["retention"] - v["advance"]), 1))
    if rc:                                                          # stated and not charged: the recipient pays it to the government
        tot += [(f"{name}, by recipient", amount, 0) for name, amount, _ in taxes]
    stamp = None
    if v["irn"] and qr and len(qr.encode()) <= QR_MOST:             # more than the largest QR code holds: the number alone is printed
        from reportlab.graphics.barcode.qr import QrCodeWidget
        from reportlab.graphics.shapes import Drawing
        w = QrCodeWidget(qr, barLevel="L")
        b, size = w.getBounds(), 36 * mm
        stamp = [Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])]
        stamp[0].add(w)
    after = [("E-invoice", f"IRN: {v['irn']}\nAcknowledgement {v['ack_no']}, {v['ack_at']}" if v["irn"] else ""), ("Reason" if note else "Note", v["note"]), ("Terms", terms if not note else ""), ("Bank details", company["bank"] if not note else "")]
    return _paper("Credit Note" if note else "Tax Invoice", v["number"] or "", company, _party("Bill to", cust), right, head, rows, tot, amount_in_words(to_dec(v["grand"]) / 100), after, {"Draft": "DRAFT", "Cancelled": "CANCELLED"}.get(v["status"], ""), stamp)


def vendor_order(o, lines, t, vend, p, company):
    work = o["kind"] == "Work"
    right = [("Project" if p else "For", 0), (p["title"] if p else "Office", 1), (f"Date: {show_date(o['dated'])}", 0), (f"{'Finish' if work else 'Deliver'} by: {show_date(o['due'])}", 0), (f"{'Work location' if work else 'Deliver to'}: {o['place']}" if o["place"] else "", 0),
             (f"Retention: {o['retention_pct']}%" if to_dec(o["retention_pct"]) else "", 0)]
    head = [("No.", 9, 0), ("Description", 0, 0), ("HSN/SAC", 17, 0), ("Qty", 17, 1), ("Unit", 14, 0), ("Rate (₹)", 24, 1), ("GST", 11, 1), ("Amount (₹)", 27, 1)]
    rows = [(False, [str(i), x["descr"], x["hsn"], fmt_qty(to_dec(x["qty"])), x["unit"], fmt_inr(x["rate"]), f"{x['gst_pct']}%" if vend["gstin"] else "", _rs(paise(to_dec(x["qty"]) * to_dec(x["rate"])))]) for i, x in enumerate(lines, 1)]
    tot = [("Total of items", _rs(t["taxable"]), 0), *_taxes(t["table"], bool(t["igst"]))] + ([("Round off", _rs(t["round_off"]), 0)] if t["round_off"] else []) + [("Total (₹)", _rs(t["grand"]), 1)]
    draft = {"Draft": "DRAFT", "Waiting For Approval": "NOT APPROVED", "Cancelled": "CANCELLED"}.get(o["status"], "")
    return _paper("Work Order" if work else "Purchase Order", o["number"], company, _party("To", vend), right, head, rows, tot, amount_in_words(to_dec(t["grand"]) / 100), [("Terms", o["terms"])], draft)


def rfq(r, lines, company):
    """The same paper for every vendor of the RFQ. It shows no selling price, no customer and no other vendor."""
    right = [(r["title"], 1), (f"Date: {show_date(r['created_at'][:10])}", 0), (f"Reply by: {show_date(r['reply_by'])}", 1)]
    head = [("No.", 9, 0), ("Description", 0, 0), ("Make", 30, 0), ("HSN", 17, 0), ("Qty", 18, 1), ("Unit", 14, 0), ("Your rate (₹)", 28, 1)]
    rows = [(False, [str(x["pos"] + 1), x["descr"], x["make"], x["hsn"], fmt_qty(to_dec(x["qty"])), x["unit"], ""]) for x in lines]
    after = [("Please state", "Validity of the price, delivery period, warranty, payment terms, GST, and freight, packing and insurance if they are extra. Leave the rate empty for an item you do not quote."), ("Note", r["note"])]
    return _paper("Request For Quotation", r["number"], company, [("To the vendor", 0)], right, head, rows, [], "", [x for x in after if x[1]])


def extra_work(c, lines, p, cust, company, mode):
    from .books import gst
    from .rules.pricing import paise
    amounts = [paise(to_dec(x["qty"]) * to_dec(x["rate"])) for x in lines]
    cg, sg, ig, table = gst([(a, x["gst_pct"]) for a, x in zip(amounts, lines, strict=True)], mode == "INTRA")
    right = [("Project", 0), (p["title"], 1), (f"Your order: {p['po_number']} of {show_date(p['po_date'])}", 0), (f"Date: {show_date(c['status_at'][:10])}", 0), (f"Extension of time: {c['days']} days" if c["days"] else "No extension of time", 0)]
    head = [("No.", 9, 0), ("Description", 0, 0), ("Qty", 18, 1), ("Unit", 14, 0), ("Rate (₹)", 26, 1), ("GST", 11, 1), ("Amount (₹)", 28, 1)]
    rows = [(False, [str(i), x["descr"], fmt_qty(to_dec(x["qty"])), x["unit"], fmt_inr(x["rate"]), f"{x['gst_pct']}%", _rs(a)]) for i, (x, a) in enumerate(zip(lines, amounts, strict=True), 1)]
    whole = sum(amounts) + cg + sg + ig
    tot = [("Total of items", _rs(sum(amounts)), 0), *_taxes(table, bool(ig)), ("Total (₹)", _rs(whole), 1)]
    after = [("Reason for variation", c["reason"]), ("Please confirm", "Work will commence only after your written approval of this price" + (" and the extension of time" if c["days"] else "") + ".\n\nApproved by: ______________________________     Date: ________________")]
    draft = {"Draft": "DRAFT", "Waiting For Approval": "NOT APPROVED", "Refused": "REFUSED", "Dropped": "DROPPED"}.get(c["status"], "")
    return _paper("Variation Order", c["number"], company, _party("To", cust), right, head, rows, tot, amount_in_words(to_dec(whole) / 100), after, draft)
