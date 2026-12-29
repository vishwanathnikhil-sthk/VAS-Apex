"""The printed quotation, sales order, purchase order and work order (1.2.9), each in its own look:
  Quotation       - opens with the total, the validity and the value by service line; sections in the colour of their line
  Sales order     - a confirmation: from the customer's order to completion, banded rows, the sections in maroon
  Purchase order  - a ruled form, like the label on a parcel: where, by when, and the quantity first
  Work order      - no border and no lines; the company and the numbers stand in a band at the foot"""
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether

from . import paperparts
from . import pdfgen as G
from .calc import compute
from .num import D
from .paper import (FRAME, GREY, INK, LINES, MAROON, ORANGE, PALE, RULE, SOFT, Draw, Paper, bold, dated, gap, grey, hx, place_of, priced_table, put, rule, stamp_of,
                    summary, table, tax_rows, tick_box)
from .pdfgen import _dfmt, esc, money

PAPERS = ["Tax invoice", "Delivery challan", "Packing list", "Test certificates", "Warranty card"]


def build(q, entity, out_path, logo=None, sig=None, stamp=None):
    """q: the document as saved, with its terms put together by the API"""
    kind = paperparts.kind_of(q)
    work = kind == "work_order"
    q = {**q, "_parts": q.get("_parts") or paperparts.resolve(q, None, entity.get("show_bank", True))}
    upright = work or G.resolved_orientation(q) == "portrait"
    px = Paper(q, entity, logo, sig, margin=15 * mm if work else G.MARGIN, size=G.page_size(q, "portrait" if upright else "landscape"))
    if q.get("status") == "Cancelled":
        stamp = "CANCELLED"
    return {"quotation": _quotation, "sales_order": _sales_order, "vendor_po": _purchase_order, "work_order": _work_order}.get(kind, _quotation)(px, q, compute(q), out_path, stamp)


def _totals_and_summary(px, q, res, secs, label):
    left = summary(px, secs, px.W - 90 * mm)
    tot = px.totals(tax_rows(res), label, res["grand_total"])
    return [gap(3), KeepTogether([table([[left, "", tot]], [px.W - 90 * mm, 10 * mm, 80 * mm]), gap(2), px.words(res["words"])]), gap(3)]


def _by_line(res, q):
    """taxable value of each line of business, from the sections (or the whole document when the sections do not say)"""
    lines = {ln["index"]: ln for ln in res["lines"]}
    out, now = {}, q.get("sline")
    for i, it in enumerate(q.get("items") or []):
        if it.get("type") == "section":
            if it.get("level") != 2:
                now = it.get("sline") or q.get("sline")
        else:
            k = it.get("sline") or now or "in"
            out[k] = out.get(k, D(0)) + D((lines.get(i) or {}).get("taxable") or (lines.get(i) or {}).get("net"))
    return {k: v for k, v in out.items() if v > 0 and k in LINES}


# ------------------------------------------------------------------ quotation
def _quotation(px, q, res, out, stamp):
    no, w = q.get("quote_no") or "DRAFT", px.W
    share = _by_line(res, q) if px.on["lines_bar"] else {}
    card = lambda a, b, size, color: px.P(f'<font size="7.2">{grey(a)}</font><br/><font name="{G.FONT_X}" size="{size}" color="{hx(color)}">{esc(b, True)}</font>', 9, raw=True, lead=1.75)      # noqa: E731
    total = money(res["grand_total"]).removesuffix(".00")
    many = len(share) > 1
    cards = [card("Total, including GST", total, px.fit(total, 17, w * (0.31 if many else 0.5) - 17), ORANGE),
             card("Valid until", _dfmt(q.get("valid_until")) or "-", 12.5, INK)]
    widths = [w * 0.5, w * 0.5]
    if many:
        bw, whole = w * 0.44 - 24, sum(share.values())
        size = px.fit([money(v).removesuffix(".00") for v in share.values()], 7.8, bw / len(share) - 4, G.FONT_B)

        def bar(c):
            x, step = 0, bw / len(share)
            for i, (k, v) in enumerate(share.items()):
                name, color, _ = LINES[k]
                part = bw * float(v / whole)
                c.setFillColor(color)
                c.rect(x, 8.6 * mm, part, 3 * mm, stroke=0, fill=1)
                x += part
                put(c, px.P(f'<font size="6.6">{grey(esc(name))}</font><br/>{bold(esc(money(v).removesuffix(".00"), True))}', size, color=color, raw=True, lead=1.38 * 7.8 / size), i * step, 8 * mm, step)
        cards.append([px.P("Value by service line, without GST", 7.2, color=GREY), gap(1), Draw(bw, 11.5 * mm, bar)])
        widths = [w * 0.31, w * 0.25, w * 0.44]
    boxes = table([cards], widths, [("BACKGROUND", (0, 0), (-1, -1), colors.white), ("LEFTPADDING", (0, 0), (-1, -1), 11), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                                    ("LINEAFTER", (0, 0), (-2, 0), 0.5, RULE)])
    cu = q.get("customer") or {}
    more = [px.fact("Place of supply", place_of(cu) or "-")]
    for label, key in (("Your reference", "reference"), ("Contact", "prepared_by")):
        if q.get(key):
            more += [gap(1), px.fact(label, q[key])]
    middle = [px.fact("Project", q.get("subject"))]
    if (q.get("site_address") or "").strip():
        middle += [gap(1), px.fact("Site / delivery address", " ".join(q["site_address"].split()), strong=False)]
    who = table([[px.party_fact("Prepared for", cu), middle, more]], [w * 0.42, w * 0.34, w * 0.24], [("RIGHTPADDING", (0, 0), (-1, -1), 8)])
    title = table([[px.logo_box(), px.company(), [px.head("Quotation", align=TA_RIGHT), gap(1.6), px.R(no, 10, G.FONT_B, ORANGE), px.R(_dfmt(q.get("date")), 7.6, color=GREY)]]], [52 * mm, w - 124 * mm, 72 * mm], [("RIGHTPADDING", (1, 0), (1, 0), 10)])
    head = [title, gap(4), boxes, gap(3), who]
    tall = sum(f.wrap(w, 2000)[1] for f in head)

    def under(c, pw, ph, page):
        if page == 1:
            c.setFillColor(SOFT)
            c.rect(0, ph - 8 * mm - tall - 3 * mm, pw, tall + 11 * mm, stroke=0, fill=1)
    story = [*head, gap(4)]
    if q.get("intro"):
        story += [px.P(q["intro"], px.F("subject")), gap(3)]
    t, secs = priced_table(px, q, res, "tint")
    story += [t, *_totals_and_summary(px, q, res, secs, "Total")]
    story += px.note(q.get("notes")) + px.terms(q.get("terms")) + [gap(0.8)]
    story += _tail(px, "Accepted by the customer")
    return px.build(out, story, "Quotation", no, under=under, stamp=stamp)


def _tail(px, accept, extra=()):
    """bank account and an empty notes box side by side, then the signatures; never left alone on a page"""
    bank, half = px.bank(), (px.W - 8 * mm) / 2
    rows = []
    if px.on.get("notes_box"):
        rows.append(table([[bank or "", "", px.lines_box(half, 20, "Notes")]], [half, 8 * mm, half]))
    else:
        rows += bank
    cells = [px.theirs(accept, "Name, seal and date"), px.ours()] if px.on.get("accept") else ["", px.ours()]
    return [KeepTogether([*extra, *rows, px.signs(cells)])]


# ------------------------------------------------------------------ sales order
def _sales_order(px, q, res, out, stamp):
    no, w = q.get("quote_no") or "DRAFT", px.W
    stops = [("Your purchase order", dated(q.get("cust_po_no"), q.get("cust_po_date"), "-")), ("Order confirmed", _dfmt(q.get("date"))), ("Completion", _dfmt(q.get("delivery_date")) or "as agreed")]

    third = w / 3 - 4 * mm
    said = [px.P(f"{bold(esc(a, True))}, {grey(esc(b))}", 7.6, align=(0, TA_CENTER, TA_RIGHT)[i], font=G.FONT, raw=True) for i, (a, b) in enumerate(stops)]
    low = max(6.7 * mm, *(p.wrap(third, 2000)[1] for p in said))                  # a long purchase order number needs more lines

    def way(c):
        y, xs = low + 1.8 * mm, [3, w / 2, w - 3]
        rule(c, 3, y, w - 3, 1.6)
        rule(c, 3, y, w / 2, 1.6, MAROON)
        for i, p in enumerate(said):
            c.setFillColor(MAROON if i < 2 else colors.white)
            c.setStrokeColor(MAROON)
            c.setLineWidth(1.4)
            c.circle(xs[i], y, 2.8, fill=1)
            put(c, p, [0, (w - third) / 2, w - third][i], y - 1.8 * mm, third)
    cu = q.get("customer") or {}
    site = [px.fact("Site", bold(esc(q.get("subject") or "", True)) + (("<br/>" + esc(" ".join(q["site_address"].split()))) if (q.get("site_address") or "").strip() else ""), raw=True, strong=False)]
    last = [px.fact("Place of supply", place_of(cu) or "-")]
    if q.get("billing_contact"):
        last += [gap(1), px.fact("Billing contact", q["billing_contact"])]
    story = [table([[[px.head("Sales order", px.F("title") * 1.25), gap(1), px.P(no, 11, G.FONT_B, ORANGE)], [px.logo_box(70 * mm, "right"), gap(1), px.company(TA_RIGHT)]]], [w - 84 * mm, 84 * mm]), gap(1), Draw(w, low + 5.3 * mm, way), gap(1.5),
             table([[px.party_fact("Customer", cu), site, last]], [w * 0.42, w * 0.36, w * 0.22], [("LINEBEFORE", (1, 0), (-1, 0), 0.5, RULE), ("LEFTPADDING", (1, 0), (-1, 0), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8)]), gap(4)]
    t, secs = priced_table(px, q, res, "band", MAROON)
    story += [t, *_totals_and_summary(px, q, res, secs, "Order value")]
    story += px.note(q.get("notes")) + px.terms(q.get("terms")) + [gap(3), *_tail(px, "Confirmed by the customer")]
    return px.build(out, story, "Sales Order", no, stamp=stamp)


# ------------------------------------------------------------------ purchase order
def _purchase_order(px, q, res, out, stamp):
    no, w, e = q.get("quote_no") or "DRAFT", px.W, px.e
    to = q.get("deliver_to") or ""
    ours = " ".join((e.get("address") or "").split())
    same = not to.strip() or " ".join(to.split()) == ours
    small = max(6.6, px.F("customer") - 0.8)
    ids = "<br/>".join(x for x in (", ".join(f"{k} {esc(e[f])}" for k, f in (("GSTIN", "gstin"), ("PAN", "pan")) if e.get(f)), f"CIN {esc(e['cin'])}" if e.get("cin") else "",
                                   esc(", ".join(str(x) for x in (e.get("phone"), e.get("email"), e.get("website")) if x))) if x)
    ref = [px.fact("For our sales order", dated(q.get("so_no"), "", "-"))]
    for label, v in (("Customer PO", q.get("_customer_po")), ("Project", q.get("subject")), ("Your quotation", dated(q.get("vendor_ref_no"), q.get("vendor_ref_date")))):
        if v:
            ref += [gap(0.8), px.fact(label, v, small)]
    deliver = f'<font size="{px.F("customer") + 2:.1f}">{bold(esc(e.get("legal_name") or "", True))}</font><br/>{esc(ours)}' if same else esc(" ".join(to.split()))
    form = table([[px.logo_box(42 * mm), px.head("Purchase order", px.F("title") * 0.8), px.P(f'<font size="6.2">{grey("Order no. and date")}</font><br/><font name="{G.FONT_X}" size="12" color="{hx(ORANGE)}">{esc(no, True)}</font><br/>{esc(_dfmt(q.get("date")))}', 8, raw=True, lead=1.68)],
                  [px.fact("Deliver to", deliver, raw=True, strong=False), "", px.P(f'<font size="6.2">{grey("Deliver by")}</font><br/><font name="{G.FONT_X}" size="15">{esc(_dfmt(q.get("delivery_date")) or "as agreed", True)}</font>', 8, raw=True, lead=2.35)],
                  [px.party_fact("Vendor", q.get("vendor") or q.get("customer") or {}), px.P(f'<font size="6.2">{grey("Bill to")}</font><br/>' + (("Same as the delivery address" if same else bold(esc(e.get("legal_name") or "", True)) + "<br/>" + esc(ours)) + "<br/>" + ids), small, raw=True), ref]],
                 [62 * mm, w - 124 * mm, 62 * mm], [("BOX", (0, 0), (-1, -1), 1.1, INK), ("INNERGRID", (0, 0), (-1, -1), 0.45, FRAME), ("SPAN", (0, 1), (1, 1)), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                                                    ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("VALIGN", (0, 0), (1, 0), "MIDDLE")])
    story = [form, gap(3), px.P("Please supply the following. Quote our order number on your invoice and delivery challan.", 7.8, color=GREY), gap(2)]
    if q.get("delivery_terms"):
        story += [px.fact("Delivery", q["delivery_terms"], strong=False), gap(2)]
    t, _ = priced_table(px, q, res, "form", order=["sno", "qty", "unit", "desc"], mark=("qty", "unit"))
    tot = [px.totals(tax_rows(res), "Purchase order value", res["grand_total"]), gap(1), px.words(res["words"])]

    def papers(c):
        c.setStrokeColor(FRAME)
        c.setLineWidth(0.8)
        c.rect(0, 0, w - 88 * mm, 29 * mm)
        put(c, px.head("Send with every delivery", 9), 4 * mm, 27 * mm, 80 * mm)
        for i, name in enumerate(PAPERS):
            x, y = 4 * mm + (i % 2) * 44 * mm, 15 * mm - (i // 2) * 5.8 * mm
            tick_box(c, x, y)
            c.setFont(G.FONT, 7.8)
            c.setFillColor(INK)
            c.drawString(x + 4.6 * mm, y + 0.6 * mm, name)
    left = Draw(w - 88 * mm, 29 * mm, papers) if px.on["checklist"] else ""
    terms = [t_ for t_ in q.get("terms") or [] if not (left and str(t_).strip().lower().startswith("documents with each delivery"))]
    story += [t, gap(4), KeepTogether(table([[left, "", tot]], [w - 88 * mm, 8 * mm, 80 * mm])), gap(4), *px.note(q.get("notes")), *px.terms(terms, title="Terms of purchase"), gap(3)]
    box = [("BOX", (0, 0), (-1, -1), 0.8, FRAME), ("INNERGRID", (0, 0), (-1, -1), 0.45, FRAME), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]
    cells = [px.theirs("Accepted by the vendor"), px.ours()] if px.on["accept"] else [px.ours()]
    story.append(KeepTogether(table([cells], [w / 2] * len(cells), box, hAlign="LEFT" if len(cells) > 1 else "RIGHT")))
    return px.build(out, story, "Purchase Order", no, stamp=stamp or stamp_of(q))


# ------------------------------------------------------------------ work order
def _work_order(px, q, res, out, stamp):
    no, w = q.get("quote_no") or "DRAFT", px.W
    company = px.company()
    room = (px.page[0] - px.margin * 2 - 68 * mm) / 3
    cell = lambda a, b, color: px.P(f'<font size="6.2">{grey(a)}</font><br/><font color="{hx(color)}">{bold(esc(b, True))}</font>', 8.2, raw=True)      # noqa: E731
    second = [cell("Project", q.get("subject") or "-", INK), cell("Sales order", q.get("so_no") or "-", INK), cell("Customer PO", q.get("_customer_po") or "-", INK)]
    foot_h = max(34 * mm, company.wrap(62 * mm, 500)[1] + 19 * mm, max(p.wrap(room - 3 * mm, 2000)[1] for p in second) + 21 * mm)      # a long project name makes the band taller

    def foot(c, pw, _ph, page, pages):
        c.setFillColor(SOFT)
        c.rect(0, 0, pw, foot_h, stroke=0, fill=1)
        px.draw_logo(c, px.margin, foot_h - 5 * mm, 40 * mm)
        put(c, company, px.margin, foot_h - 15 * mm, 62 * mm)
        first = [cell("Work order no.", no, ORANGE), cell("Date", _dfmt(q.get("date")), INK), cell("Sheet", f"{page} of {pages}", INK)]
        for i, col in enumerate(zip(first, second, strict=True)):
            for j, p in enumerate(col):
                put(c, p, px.margin + 68 * mm + i * room, foot_h - 5 * mm - j * 12 * mm, room - 3 * mm)
    v = q.get("vendor") or q.get("customer") or {}
    story = [table([[px.head("Work order", px.F("title") * 1.19), px.P("Please carry out this work at the rates, terms and dates below.", px.F("subject"), color=GREY, align=TA_RIGHT, font=G.FONT)]], [w * 0.5, w * 0.5], [("VALIGN", (0, 0), (-1, -1), "BOTTOM")]), gap(6),
             table([[px.party_fact("Subcontractor", v), px.fact("Site of work", " ".join((q.get("deliver_to") or "-").split())), px.fact("Type of work", q.get("work_type")), px.fact("Complete by", _dfmt(q.get("delivery_date")) or "as agreed")]], [w * 0.32, w * 0.3, w * 0.2, w * 0.18],
                   [("RIGHTPADDING", (0, 0), (-1, -1), 8)]), gap(5)]
    if q.get("delivery_terms"):
        story += [px.fact("Completion", q["delivery_terms"], strong=False), gap(3)]
    t, _ = priced_table(px, q, res, "plain", pad=(3.4, 4.4))
    words = px.fact("In words", res["words"], px.F("words"), strong=False)
    tot = px.totals(tax_rows(res), "Work order value", res["grand_total"])
    tot.setStyle([("LINEABOVE", (0, 0), (-1, -1), 0, colors.white)])
    story += [t, gap(4), KeepTogether(table([[words, "", tot]], [w - 90 * mm, 10 * mm, 80 * mm])), gap(6), *px.note(q.get("notes")), *px.terms(q.get("terms"), title="General notes", color=ORANGE), gap(6)]
    cells = [px.theirs("Accepted by the subcontractor"), px.ours()] if px.on["accept"] else ["", px.ours()]
    story.append(KeepTogether(px.signs(cells, line=False)))
    return px.build(out, story, "Work Order", no, top=13 * mm, bottom=foot_h + 4 * mm, over=foot, stamp=stamp or stamp_of(q), foot=False)
