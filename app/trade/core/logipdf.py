"""The printed documents of material and site, and the statement of account (1.2.9), each in its own look:
  Delivery challan             - the address as on a parcel, boxes for the transport details to write in, a slip the driver brings back
  Material inspection request  - a form in two parts: our request, and the result by the customer or the consultant
  Goods received note          - a small store card, half a page
  Work measurement             - a wide site sheet by sales order line: before, this time and to date, with squared space for a sketch
  Statement of account         - the balance and what it is made of, then every entry
  Debit note                   - says what changed, like the credit note (billpdf.change_note)"""
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, A5, landscape
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether

from . import inspection
from . import pdfgen as G
from .billpdf import change_note
from .calc import fmt_qty
from .num import D
from .paper import (DOTS, FRAME, GREY, INK, MAROON, ORANGE, RULE, SOFT, TINT, Draw, Paper, bold, dated, gap, grey, hx, place_of, put, rule, stamp_of, table, tick_box)
from .pdfgen import _dfmt, esc, money

LIGHT_ORANGE, PALE_FORM, FORM_LINE = colors.HexColor("#F0B79C"), colors.HexColor("#FBF6F5"), colors.HexColor("#C9AEB0")


# ------------------------------------------------------------------ rows of material
def _goods(doc):
    """the lines that carry a quantity; sections have no figures on these papers"""
    return [it for it in doc.get("items") or [] if it.get("type") != "section" and (D(it.get("qty")) or D(it.get("rejected")))]


def _make_columns(items, two, wide=22):
    """Make and Model in two columns, or together in one; a column with nothing in it is left out"""
    make, model = any(it.get("make") for it in items), any(it.get("model") for it in items)
    if two:
        return [c for c, there in ((("make", "Make", wide * mm, "L"), make), (("model", "Model", (wide + 3) * mm, "L"), model)) if there]
    return [("mm", "Make / Model" if make and model else "Make" if make else "Model", (wide + 6) * mm, "L")] if make or model else []


def _make_cells(px, it, cols):
    out = {}
    for key, _, width, _ in cols:
        if key not in ("make", "model", "mm"):
            continue
        fs = G.col_fs(px.doc, key) - (0.8 if key == "mm" else 0)
        model = "<br/>".join(esc(x) for x in G.code_lines(it.get("model"), width - 2 * G.CELL_PAD - 1, fs)) if it.get("model") and key != "make" else ""
        out[key] = esc(it.get("make") or "") if key == "make" else model if key == "model" else "<br/>".join(x for x in (esc(it.get("make") or ""), f'<font size="{fs}">{grey(model)}</font>' if model else "") if x)
    return out


def _columns(px, cols):
    """the description takes the width that is left"""
    left = px.W - sum(c[2] for c in cols)
    return [(k, t, w or left, a) for k, t, w, a in cols]


def _desc(px, it, cols, extra=()):
    fs, small = px.cell_styles("desc")
    width = next(c[2] for c in cols if c[0] == "desc") - 2 * G.CELL_PAD - 1
    more = ["Serial nos. " + ", ".join(it["serials"])] if it.get("serials") else []
    return px.desc_chunks(it.get("desc"), width, fs, small, [*more, *(x for x in extra if x)])


def _so_line(doc, it):
    """the number of the line on the sales order"""
    return esc(str(it.get("so_sno") or (doc.get("_so_lines") or {}).get(it.get("so_line")) or ""))


def _write_here(px, h, labels, w=None):
    """boxes with a small label, to write in by hand, with what is known already filled in"""
    w = w or px.W
    q = w / len(labels)
    known = [px.P(value, 8.4, G.FONT_B) if value else None for _, value in labels]
    h = max(h, *(p.wrap(q - 3 * mm, 2000)[1] / mm + 6 for p in known if p), 0)      # a long name needs a taller box

    def draw(c):
        c.setStrokeColor(FRAME)
        c.setLineWidth(0.6)
        for k, (label, _) in enumerate(labels):
            c.rect(k * q, 0, q, h * mm)
            put(c, px.P(label, 6.6, color=GREY), k * q + 2 * mm, (h - 1) * mm, q - 3 * mm)
            if known[k]:
                put(c, known[k], k * q + 2 * mm, (h - 5) * mm, q - 3 * mm)
    return Draw(w, h * mm, draw)


def _sign_lines(labels, px, w=None):
    w = w or px.W
    q = w / len(labels)
    return [Draw(w, 1 * mm, lambda c: [rule(c, k * q, 0, (k + 1) * q - 6 * mm, 0.6, INK) for k in range(len(labels))]), gap(0.6), table([[px.P(t, 7.2, color=GREY) for t in labels]], [q] * len(labels))]


# ------------------------------------------------------------------ delivery challan
_PURPOSE = {"Supply": "For supply. Tax invoice to follow; this is not a tax invoice.", "Returnable": "Returnable: to be returned to us in the same condition. This is not a sale.",
            "Job work": "For job work. This is not a sale.", "Sample / demo": "Sample or demonstration, to be returned to us in the same condition. This is not a sale."}


def delivery_challan(dc, entity, out_path, logo=None, sig=None, show_value=True):
    px = Paper(dc, entity, logo, sig)
    w, no, cu, items = px.W, dc.get("doc_no") or "DRAFT", dc.get("customer") or {}, _goods(dc)
    value = show_value and px.on["value"]
    so_nos = any(_so_line(dc, it) for it in items)
    title = [px.head("Delivery challan", px.F("title") * 1.15, align=TA_RIGHT), gap(1), px.R(f'{bold(f"""<font size="11" color="{hx(ORANGE)}">{esc(no, True)}</font>""")}, {_dfmt(dc.get("date"))}', 8.6, raw=True)]
    ship = " ".join(str(dc.get("ship_to") or cu.get("address") or "").split())
    ask = ", ".join(x for x in (dc.get("contact_person"), dc.get("contact_phone")) if x)
    own, state = " ".join(str(cu.get("address") or "").split()), place_of(cu)      # rule 55 of the CGST Rules: the consignee's address, GSTIN and state, and the place of supply
    ids = [f"Address of the customer: {own}"] if own and own != ship else []
    ids += [x for x in (", ".join(x for x in (f"GSTIN {cu['gstin']}" if cu.get("gstin") else "", f"State: {state}" if state else "") if x), f"Place of supply: {state}" if state else "") if x]
    left = [px.P("Deliver to", 7, color=GREY), px.P(cu.get("name") or "-", 15, G.FONT_HEAD, lead=1.3), px.P(ship, 9.4, lead=1.5)] + ([px.P(f"Ask for: {ask}", 9.4, lead=1.5)] if ask else []) + [px.P(x, 7.6, color=GREY) for x in ids]
    order = [px.P("Sales order", 7, color=GREY), px.P(dc.get("so_no") or "Not against a sales order", 15 if dc.get("so_no") else 9, G.FONT_X, ORANGE if dc.get("so_no") else INK, lead=1.3)] + ([px.P(f"Customer PO {dated(dc['cust_po_no'], dc.get('cust_po_date'))}", 8.4)] if dc.get("cust_po_no") else [])
    story = [table([[[px.logo_box(42 * mm), gap(2), px.company()], title]], [w * 0.55, w * 0.45]), gap(4),
             table([[left, order]], [w * 0.62, w * 0.38], [("BOX", (1, 0), (1, 0), 1.2, MAROON), ("LEFTPADDING", (1, 0), (1, 0), 10), ("RIGHTPADDING", (0, 0), (0, 0), 10), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]), gap(3),
             _write_here(px, 13, [("Vehicle no.", dc.get("vehicle_no")), ("Transporter", dc.get("transporter")), ("LR no.", dc.get("lr_no")), ("E-way bill no.", dc.get("eway_bill"))]), gap(4)]
    cols = _columns(px, [("tick", "Check", 12 * mm, "L"), ("sno", "S.No", 11 * mm, "L"), ("desc", "Goods", 0, "L"), *_make_columns(items, px.on["mm_two"])] + ([("so", "SO line", 13 * mm, "C")] if so_nos else [])
                    + [("hsn", "HSN / SAC", 18 * mm, "L"), ("qty", "Qty", 16 * mm, "R"), ("unit", "Unit", 12 * mm, "L")] + ([("amount", "Value (₹)", 25 * mm, "R")] if value else []))
    rows = [{"it": {"tick": Draw(5 * mm, 4.4 * mm, lambda c: tick_box(c, 0, 0, 4.2 * mm)), "sno": grey(str(n)), "so": _so_line(dc, it), "hsn": esc(it.get("hsn") or ""), "qty": f'<font size="{G.col_fs(dc, "qty") + 2.4}">{bold(fmt_qty(D(it.get("qty"))))}</font>', "unit": esc(it.get("unit") or ""),
                    "amount": money(it.get("value") or 0, False), **_make_cells(px, it, cols)}, "desc": _desc(px, it, cols, [it.get("remarks")])} for n, it in enumerate(items, 1)]
    units = {str(it.get("unit") or "").strip().lower() for it in items}
    count = f"{len(items)} item{'s' if len(items) != 1 else ''}" + (f", {dc.get('total_qty') or '0'} {items[0].get('unit') or ''} in all" if len(units) == 1 else "")
    worth = f" Value for transport, without GST: {esc(money(dc.get('total_value') or 0))}" if value else ""
    purpose = dc.get("purpose") or "Supply"
    story += [px.grid(cols, rows, "dots"), gap(2.5), *px.note(dc.get("notes")),
              KeepTogether([table([[px.P(f"{bold(esc(count, True) + '.')}{worth}<br/>{grey(esc(_PURPOSE.get(purpose, purpose)))}", 8.2, raw=True, lead=1.5), px.ours(space=8)]], [w * 0.64, w * 0.36]), gap(2), *_received(px, dc, cu, items, no, ship)])]
    return px.build(out_path, story, "Delivery Challan", no, stamp=stamp_of(dc))


def _received(px, dc, cu, items, no, ship):
    """who received the goods; the slip to tear off; or only the lines to sign on"""
    w = px.W
    if dc.get("received_by"):
        return [table([[px.P(f"{grey('Goods received by')} {bold(esc(dc['received_by'], True))} {grey('on')} {bold(_dfmt(dc.get('received_on')))}", 9, raw=True)]], [w], [("LINEABOVE", (0, 0), (-1, 0), 1.2, MAROON), ("TOPPADDING", (0, 0), (-1, -1), 6)])]
    said = f"We have received the {len(items)} item{'s' if len(items) != 1 else ''} on this challan, in good condition, at {', '.join(x for x in (cu.get('name'), ship) if x)}."
    if not px.on["slip"]:
        return [gap(3), px.P(said, 8.2), gap(11), *_sign_lines(("Received by: name and mobile", "Date and time", "Signature and seal"), px)]

    def cut(c):
        rule(c, -px.margin, 1 * mm, w + px.margin, 0.8, FRAME, [4, 3])
        c.setFont(G.FONT, 6.4)
        c.setFillColor(GREY)
        c.drawCentredString(w / 2, 2.4 * mm, "Tear here. The driver brings this part back.")
    return [Draw(w, 6 * mm, cut), gap(2), table([[px.head("Goods received", 14), px.R(f'{bold(f"""<font size="10" color="{hx(ORANGE)}">{esc(no, True)}</font>""")}, {_dfmt(dc.get("date"))}' + (f"<br/>Sales order {bold(esc(dc['so_no'], True))}" if dc.get("so_no") else ""), 8, raw=True)]], [w / 2, w / 2]),
            gap(1), px.P(said, 8.6), gap(3), px.P("Short or damaged, with S.No:", 7.6, color=GREY), gap(4), Draw(w, 10 * mm, lambda c: [rule(c, 0, y * mm, w, 0.4, GREY, DOTS) for y in (1, 9)]), gap(12), *_sign_lines(("Name and mobile", "Date and time", "Signature and seal"), px)]


# ------------------------------------------------------------------ material inspection request
def material_inspection(m, entity, out_path, logo=None, sig=None):
    px = Paper(m, entity, logo, sig)
    w, no, cu, items, band = px.W, m.get("doc_no") or "DRAFT", m.get("customer") or {}, _goods(m), 29 * mm

    def head(c, pw, ph, page):
        if page > 1:
            return
        c.setFillColor(MAROON)
        c.rect(0, ph - band, pw, band, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.roundRect(px.margin, ph - 21.5 * mm, 48 * mm, 15 * mm, 2, stroke=0, fill=1)
        px.draw_logo(c, px.margin + 3 * mm, ph - 9 * mm, 42 * mm)
        put(c, px.P(f'Material inspection request<br/><font name="{G.FONT}" size="8.8">{esc(no)}, {_dfmt(m.get("date"))}</font>', 17, G.FONT_HEAD, colors.white, TA_RIGHT, raw=True, lead=1.2), px.margin + 55 * mm, ph - 8.5 * mm, w - 55 * mm)

    part = lambda a, b: table([[px.P(a, 9.6, G.FONT_HEAD, MAROON), px.R(b, 7.4, color=GREY)]], [w / 2, w / 2], [("LINEBELOW", (0, 0), (-1, 0), 0.9, MAROON), ("BOTTOMPADDING", (0, 0), (-1, -1), 3), ("VALIGN", (0, 0), (-1, -1), "BOTTOM")])      # noqa: E731
    f = lambda a, b: px.fact(a, b)                                                # noqa: E731
    when = ", ".join(x for x in (_dfmt(m.get("inspect_on")), m.get("inspect_time")) if x)
    facts = table([[f("To", ", ".join(x for x in (cu.get("name"), cu.get("contact")) if x)), f("Sales order", m.get("so_no")), f("Delivery challan", m.get("dc_no")), f("Please inspect on", when)],
                   [f("Project", m.get("subject")), f("Customer PO", dated(m.get("cust_po_no"), m.get("cust_po_date"))), f("Material kept at", m.get("kept_at")), f("Contact at site", m.get("site_contact"))]],
                  [w * 0.31, w * 0.22, w * 0.25, w * 0.22], [("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("RIGHTPADDING", (0, 0), (-1, -1), 6)])
    so_nos = any(_so_line(m, it) for it in items)
    marks = [("accepted", "Accepted", 16 * mm, "C"), ("comments", "With comments", 18.5 * mm, "C"), ("rejected", "Rejected", 16 * mm, "C")]
    cols = _columns(px, [("sno", "S.No", 11 * mm, "L")] + ([("so", "SO line", 13 * mm, "C")] if so_nos else []) + [("desc", "Material", 0, "L"), *_make_columns(items, px.on["mm_two"], 21), ("qty", "Qty", 14 * mm, "R"), ("unit", "Unit", 11 * mm, "L"), *marks])

    def box(width, on):
        def draw(c):
            x = (width - 2 * G.CELL_PAD - 3 * mm) / 2
            tick_box(c, x, 0)
            if on:
                c.setStrokeColor(ORANGE)
                c.setLineWidth(1.6)
                c.lines([(x + 0.5 * mm, 1.5 * mm, x + 1.3 * mm, 0.6 * mm), (x + 1.3 * mm, 0.6 * mm, x + 3 * mm, 3.2 * mm)])
        return Draw(width - 2 * G.CELL_PAD, 4 * mm, draw)
    rows = [{"it": {"sno": grey(str(n)), "so": _so_line(m, it), "qty": bold(fmt_qty(D(it.get("qty")))), "unit": esc(it.get("unit") or ""), **{k: box(cw, it.get("result") == t) for (k, _, cw, _), t in zip(marks, inspection.MIR_RESULTS, strict=True)}, **_make_cells(px, it, cols)},
             "desc": _desc(px, it, cols, [it.get("remarks")])} for n, it in enumerate(items, 1)]
    at = [i for i, c in enumerate(cols) if c[0] in ("accepted", "rejected")]
    story = [gap((band - 4 * mm) / mm + 2), px.company(one_line=True), gap(3), part("Part A. Request", f"Filled by {entity.get('trade_name') or entity.get('legal_name') or 'us'}"), gap(1.5), facts, gap(1.5),
             px.grid(cols, rows, "solid", MAROON, extra_style=[("BACKGROUND", (at[0], 1), (at[1], -1), PALE_FORM)]), gap(3)]
    if px.on["documents"]:
        have = m.get("documents") or []
        names = [*inspection.MIR_PAPERS, *(x for x in have if x not in inspection.MIR_PAPERS)]
        cell = lambda t: table([[box(3 * mm + 2 * G.CELL_PAD, t in have), px.P(t, 7.8)]], [5 * mm, w / 3 - 6 * mm])      # noqa: E731
        story.append(KeepTogether([px.P("Documents attached", 8, G.FONT_B), gap(1.5), table([[cell(t) for t in names[i:i + 3]] + [""] * (3 - len(names[i:i + 3])) for i in range(0, len(names), 3)], [w / 3] * 3, [("BOTTOMPADDING", (0, 0), (-1, -1), 3)]), gap(3)]))
    story += px.note(m.get("notes"))
    iw = w - 12 * mm
    result = table([[table([[box(4 * mm + 2 * G.CELL_PAD, m.get("result") == r), px.P(t, 9, G.FONT_B)]], [6 * mm, iw / 3 - 7 * mm]) for r, t in zip(inspection.MIR_RESULTS, ("Accepted", "Accepted with comments", "Rejected, to be replaced"), strict=True)]], [iw / 3] * 3)
    comments = [px.P("Comments", 7, color=GREY), px.P(m["result_note"], 8.6), gap(2)] if m.get("result_note") else [px.lines_box(iw, 22, "Comments", FORM_LINE), gap(3)]
    by = ", ".join(x for x in (m.get("inspected_by"), _dfmt(m.get("inspected_on"))) if x)
    sign = table([[px.theirs(f"Requested by, for {entity.get('legal_name') or 'us'}", "Name, signature and date"), px.theirs("Inspected by, for the customer or consultant", by or "Name, signature, seal and date")]], [iw / 2, iw / 2])
    story.append(KeepTogether([part("Part B. Result of the inspection", "Filled by the customer or consultant"), table([[[gap(1), result, gap(4), *comments, sign]]], [w], [("BACKGROUND", (0, 0), (-1, -1), PALE_FORM), ("LEFTPADDING", (0, 0), (-1, -1), 6 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 6 * mm),
                                                                                                                                                                      ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)])]))
    return px.build(out_path, story, "Material Inspection Request", no, top=4 * mm, under=head, stamp=stamp_of(m))


# ------------------------------------------------------------------ goods received note and work measurement
def goods_receipt(g, entity, out_path, logo=None, sig=None):
    return _measurement(g, entity, out_path, logo, sig) if g.get("work") else _store_card(g, entity, out_path, logo, sig)


def _store_card(g, entity, out_path, logo, sig):
    px = Paper(g, entity, logo, sig, size=landscape(A5))
    w, no, items = px.W, g.get("doc_no") or "DRAFT", _goods(g)

    def band(c, pw, ph, _page):
        c.setFillColor(MAROON)
        c.rect(0, ph - 2.4 * mm, pw, 2.4 * mm, stroke=0, fill=1)
    f = lambda a, b: px.fact(a, b, 7.6)                                           # noqa: E731
    vd = g.get("vendor") or {}
    where = " ".join(str(g.get("received_at") or "").split())
    story = [table([[px.logo_box(34 * mm), px.company(address=False), [px.head("Goods received note", 14, align=TA_RIGHT), gap(1), px.R(f"{no}, {_dfmt(g.get('date'))}", 8, G.FONT_B, ORANGE)]]], [40 * mm, w - 108 * mm, 68 * mm]), gap(3),
             table([[f("Vendor", vd.get("name")), f("Purchase order", g.get("po_no")), f("Sales order", g.get("so_no")), f("Vendor challan", g.get("vendor_dc_no")), f("Vendor invoice", g.get("vendor_invoice_no") or "Awaited")]], [w * 0.28, w * 0.2, w * 0.2, w * 0.16, w * 0.16], [("RIGHTPADDING", (0, 0), (-1, -1), 5)]), gap(2.5)]
    cols = _columns(px, [("sno", "S.No", 11 * mm, "L"), ("desc", "Material", 0, "L"), *_make_columns(items, px.on["mm_two"]), ("unit", "Unit", 12 * mm, "L"), ("ordered", "Ordered", 16 * mm, "R"), ("qty", "Accepted", 18 * mm, "R"), ("rejected", "Rejected", 17 * mm, "R")]
                    + ([("remarks", "Remarks", 30 * mm, "L")] if px.on["remarks"] else []))
    rows = [{"it": {"sno": grey(str(n)), "unit": esc(it.get("unit") or ""), "ordered": fmt_qty(D(it.get("ordered"))), "qty": bold(fmt_qty(D(it.get("qty")))), "rejected": fmt_qty(D(it.get("rejected"))), "remarks": esc(it.get("remarks") or ""), **_make_cells(px, it, cols)},
             "desc": _desc(px, it, cols, [] if px.on["remarks"] else [it.get("remarks")])} for n, it in enumerate(items, 1)]
    story += [px.grid(cols, rows, "formal"), gap(2)]
    if where:
        story += [px.P(f"{grey('Received at')} {esc(where)}", 7.4, raw=True), gap(1)]
    by = ", ".join(x for x in (g.get("received_by"), _dfmt(g.get("date"))) if x) if g.get("received_by") else ""
    story += [*px.note(g.get("notes")), KeepTogether([gap(11), *_sign_lines((f"Received by {by}" if by else "Received by, name and date", "Checked by, name and date", "Entered in stores by, name and date"), px)])]
    return px.build(out_path, story, "Goods Received Note", no, top=7 * mm, bottom=11 * mm, under=band, stamp=stamp_of(g))


def _progress(px, it):
    """how much of the ordered quantity is done: before in light orange, this time in orange"""
    total, before, now = D(it.get("so_ordered")), D(it.get("so_before")) + D(it.get("so_here")), D(it.get("qty"))
    if total <= 0:
        return ""
    a, b, full = float(min(before / total, Decimal(1))), float(min((before + now) / total, Decimal(1))), 25 * mm

    def draw(c):
        for color, x0, x1 in ((TINT, 0, full), (LIGHT_ORANGE, 0, full * a), (ORANGE, full * a, full * b)):
            c.setFillColor(color)
            c.rect(x0, 1, x1 - x0, 2.6 * mm, stroke=0, fill=1)
        c.setFont(G.FONT_NUM_B, 7.4)
        c.setFillColor(INK)
        c.drawString(full + 1.6 * mm, 1.6, f"{(before + now) / total * 100:.0f}%")
    return Draw(36 * mm, 3.4 * mm, draw)


def _measurement(g, entity, out_path, logo, sig):
    px = Paper(g, entity, logo, sig, size=landscape(A4))
    w, no, items = px.W, g.get("doc_no") or "DRAFT", _goods(g)
    against_order = any(it.get("so_ordered") for it in items)                     # measurements before 1.2.9 are of the work order's lines
    f = lambda a, b, **k: px.fact(a, b, 8.4, **k)                                  # noqa: E731
    vendor, site = (g.get("vendor") or {}).get("name") or "-", " ".join(str(g.get("received_at") or "").split())
    where = lambda *parts: ", ".join(x for x in parts if x)                      # noqa: E731
    story = [table([[px.logo_box(40 * mm), px.head("Work measurement", 19), px.fact("Measurement no.", f'<font color="{hx(ORANGE)}">{esc(no, True)}</font>', 8.4, raw=True), f("Date", _dfmt(g.get("date"))), f("Measurement sheet", g.get("vendor_dc_no"))]], [50 * mm, w - 158 * mm, 46 * mm, 28 * mm, 34 * mm],
                   [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBEFORE", (2, 0), (-1, 0), 0.5, RULE), ("LEFTPADDING", (2, 0), (-1, 0), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]),
             table([[px.fact("Sales order", where(bold(esc(g.get("so_no") or "-", True)), f"customer PO {esc(g['cust_po_no'])}" if g.get("cust_po_no") else ""), 8, raw=True, strong=False), px.fact("Customer and site", where(bold(esc(g["customer_name"], True)) if g.get("customer_name") else "", esc(g.get("subject") or ""), esc(site)) or "-", 8, raw=True, strong=False),
                     px.fact("Work done by", where(bold(esc(vendor, True)), f"work order {esc(g.get('po_no') or '')}"), 8, raw=True, strong=False)]], [w * 0.3, w * 0.4, w * 0.3],
                   [("LINEABOVE", (0, 0), (-1, 0), 1.4, ORANGE), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 8)]), gap(2)]
    place = [("location", "Location", 40 * mm, "L")] if px.on["location"] else []
    if against_order:
        cols = _columns(px, [("sno", "SO line", 14 * mm, "L"), ("desc", "Item, as in the sales order", 0, "L"), *place, ("unit", "Unit", 12 * mm, "L"), ("ordered", "Ordered", 19 * mm, "R"), ("before", "Before", 19 * mm, "R"), ("qty", "This time", 23 * mm, "R"), ("todate", "To date", 19 * mm, "R"),
                              ("balance", "Balance", 19 * mm, "R"), ("done", "Completed", 40 * mm, "L")])
    else:
        cols = _columns(px, [("sno", "S.No", 11 * mm, "L"), ("desc", "Item of work", 0, "L"), *place, ("unit", "Unit", 13 * mm, "L"), ("ordered", "Ordered", 22 * mm, "R"), ("qty", "Measured", 24 * mm, "R")])
    rows = []
    for n, it in enumerate(items, 1):
        now, before, total = D(it.get("qty")), D(it.get("so_before")) + D(it.get("so_here")), D(it.get("so_ordered") or it.get("ordered"))
        q = lambda v: esc(fmt_qty(v))                                             # noqa: E731
        size = G.col_fs(g, "qty") + 2.8
        extra = [it["desc"] if it.get("so_desc") and it["so_desc"].split("\n")[0].lower() not in str(it.get("desc")).lower() else "", it.get("remarks"), f"Rejected: {fmt_qty(D(it['rejected']))}" if D(it.get("rejected")) else ""]
        linked = bool(it.get("so_ordered"))
        rows.append({"it": {"sno": bold(esc(str(it.get("so_sno") or ("-" if against_order else n)), True)), "location": esc(it.get("location") or ""), "unit": esc(it.get("unit") or ""), "ordered": q(total), "before": q(before) if linked else "-", "qty": f'<font size="{size}" color="{hx(ORANGE)}">{bold(q(now))}</font>',
                            "todate": bold(q(before + now)) if linked else "-", "balance": q(total - before - now) if linked else "-", "done": _progress(px, it)}, "desc": _desc(px, {**it, "desc": it.get("so_desc") or it.get("desc")}, cols, extra)})
    keys = [c[0] for c in cols]
    group = [(keys.index("before"), keys.index("todate"), "Quantity measured")] if against_order else None
    story += [px.grid(cols, rows, "formal", group=group, mark=(keys.index("qty"),)), gap(3), *px.note(g.get("notes"))]
    end = [_squared(px, 36), gap(1)] if px.on["sketch"] else []
    ours = f"{g['received_by']}, signature and date" if g.get("received_by") else "Name, signature and date"
    end.append(px.signs([px.theirs("Measured by, our site engineer", ours), px.theirs("For the subcontractor", "Name, signature and date"), px.theirs("Checked by, for the customer", "Name, signature and date")]))
    story.append(KeepTogether([*end, gap(2), px.company(one_line=True)]))
    return px.build(out_path, story, "Work Measurement", no, stamp=stamp_of(g))


def _squared(px, h):
    """squared paper, to write dimensions and draw on"""
    w = px.W

    def draw(c):
        c.setStrokeColor(colors.HexColor("#E6E0D8"))
        c.setLineWidth(0.3)
        c.grid([i * 5 * mm for i in range(int(w / (5 * mm)) + 1)] + [w], [h * mm - i * 5 * mm for i in range(int(h / 5) + 1)] + [0])
        c.setStrokeColor(FRAME)
        c.setLineWidth(0.6)
        c.rect(0, 0, w, h * mm)
        c.setFillColor(colors.white)
        c.rect(1 * mm, (h - 5.4) * mm, 47 * mm, 4.4 * mm, stroke=0, fill=1)
        put(c, px.P("Remarks, dimensions and sketch", 7.2, color=GREY), 2 * mm, (h - 1.2) * mm, 60 * mm)
    return Draw(w, h * mm, draw)


# ------------------------------------------------------------------ statement of account
def customer_statement(st, entity, out_path, logo=None, sig=None):
    """st: {customer, from, to, opening, rows:[{date, doc, kind, debit, credit, balance, due}], closing, overdue}"""
    px = Paper({"kind": "statement"}, entity, logo, sig, margin=14 * mm)
    w, cu, rows = px.W, st.get("customer") or {}, st.get("rows") or []
    close, overdue = D(st.get("closing")), D(st.get("overdue"))
    span, until = f"{_dfmt(st.get('from')) or 'From the start'} to {_dfmt(st.get('to')) or 'today'}", _dfmt(st.get("to")) or "today"
    amount = lambda v: money(abs(v)) + (" in advance" if v < 0 else "")          # noqa: E731
    story = [table([[px.logo_box(45 * mm), [px.head("Statement of account", 18, align=TA_RIGHT), gap(0.6), px.R(span, 8.6, color=GREY)]]], [w / 2, w / 2]), gap(8),
             table([[px.party_fact("Customer", cu, size=8.6, name_size=10.6), [px.R(f"Balance on {until}", 7.6, color=GREY), px.R(amount(close), px.fit(amount(close), 24 if close >= 0 else 17, w * 0.48), G.FONT_X, ORANGE, lead=1.25)]]], [w * 0.52, w * 0.48]), gap(6)]
    parts = [(a, v, c) for a, v, c in (("Not yet due", close - overdue, ORANGE), ("Overdue", overdue, MAROON))]
    if close > 0 and all(v >= 0 for _, v, _ in parts):
        def bar(c):
            x = 0.0
            for _, v, color in parts:
                k = w * float(v / close)
                c.setFillColor(color)
                c.rect(x, 0, k, 7 * mm, stroke=0, fill=1)
                x += k

        def key(color):
            def draw(c):
                c.setFillColor(color)
                c.rect(0, 0, 2.6 * mm, 2.6 * mm, stroke=0, fill=1)
            return Draw(3 * mm, 3 * mm, draw)
        story += [Draw(w, 7 * mm, bar), gap(3), table([[table([[key(c), px.P(f'{a}<br/>{bold(f"""<font size="10">{esc(money(v), True) if v else "Nil"}</font>""")}', 8, raw=True, lead=1.7)]], [4.5 * mm, w / 3 - 6 * mm]) for a, v, c in parts]], [w / 3] * len(parts), hAlign="LEFT"), gap(7)]
    head = [px.P(h, 7.4, G.FONT_X, align=TA_RIGHT if i > 1 else 0) for i, h in enumerate(("Date", "Entry", "Debit (₹)", "Credit (₹)", "Balance (₹)"))]
    side = lambda v: money(abs(v), False) + (" Cr" if v < 0 else "")             # noqa: E731
    data = [head, [px.P(_dfmt(st.get("from")), 8.4), px.P("Opening balance", 8.4, G.FONT_B), "", "", px.R(side(D(st.get("opening"))), 8.4, G.FONT_NUM_B)]]
    for r in rows:
        due = f'<br/><font size="7">{grey("Due " + _dfmt(r["due"]))}</font>' if r.get("due") else ""
        data.append([px.P(_dfmt(r.get("date")), 8.4), px.P(esc(f"{r.get('kind', '')} {r.get('doc', '')}".strip()) + due, 8.4, raw=True), *(px.R(money(r[k], False) if D(r.get(k)) else "", 8.4) for k in ("debit", "credit")), px.R(side(D(r.get("balance"))), 8.4, G.FONT_NUM_B)])
    total = lambda k: money(sum((D(r.get(k)) for r in rows), Decimal(0)), False)  # noqa: E731
    data.append(["", px.P("Total", 8.8, G.FONT_B), px.R(total("debit"), 8.8, G.FONT_NUM_B), px.R(total("credit"), 8.8, G.FONT_NUM_B), px.R(side(close), 9.2, G.FONT_X, ORANGE)])
    story += [table(data, [25 * mm, w - 121 * mm, 32 * mm, 32 * mm, 32 * mm], [("TOPPADDING", (0, 0), (-1, -1), 3.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.6), ("LINEABOVE", (0, 0), (-1, 0), 0.9, INK), ("LINEBELOW", (0, 0), (-1, 0), 0.5, INK), ("LINEABOVE", (0, -1), (-1, -1), 0.9, INK),
                                                                       *[("LINEBELOW", (0, i), (-1, i), 0.3, RULE) for i in range(1, len(data) - 2)]], repeatRows=1), gap(6)]
    bank = px.bank_line()
    said = "If your books show a different balance, please write to us within 15 days." + (f" Pay to {bank}." if bank else "")
    story.append(KeepTogether([table([[px.P(said, 8.2, raw=True, lead=1.5), "", px.ours()]], [w * 0.6, w * 0.06, w * 0.34]), gap(5), px.company()]))
    return px.build(out_path, story, "Statement of Account", cu.get("name", ""))


# ------------------------------------------------------------------ debit note
def debit_note(n, entity, out_path, logo=None, sig=None):
    """to a vendor, against their tax invoice: goods returned, a rate difference or a short supply"""
    px = Paper(n, entity, logo, sig, margin=16 * mm)
    w, items = px.W, n.get("items") or []
    room = lambda key, least: max(least * mm, max((G.pdfmetrics.stringWidth(money(it.get(key) or 0, False), G.FONT_NUM_B, G.col_fs(n, "amount")) for it in items), default=0) + 2 * G.CELL_PAD + G.EDGE + 2)      # noqa: E731
    cols = _columns(px, [("sno", "S.No", 10 * mm, "L"), ("desc", "Description", 0, "L"), ("hsn", "HSN / SAC", 17 * mm, "L"), ("qty", "Qty", 13 * mm, "R"), ("unit", "Unit", 11 * mm, "L"), ("rate", "Rate (₹)", room("rate", 21), "R"), ("amount", "Taxable value (₹)", room("taxable", 25), "R"), ("gst", "GST", 11 * mm, "R"), ("gamt", "GST (₹)", room("gst", 20), "R")])
    rows = [{"it": {"sno": grey(str(k)), "hsn": esc(it.get("hsn") or ""), "qty": fmt_qty(D(it.get("qty"))), "unit": esc(it.get("unit") or ""), "rate": money(it.get("rate") or 0, False), "amount": bold(money(it.get("taxable") or 0, False)), "gst": f"{esc(str(it.get('gst_pct') or '0'))}%", "gamt": money(it.get("gst") or 0, False)},
             "desc": _desc(px, it, cols, [" ".join(x for x in (it.get("make"), it.get("model")) if x)])} for k, it in enumerate(items, 1)]
    total = D(n.get("total"))
    against = f"your invoice {esc(n.get('inv_no') or '-')}" + (f" of {_dfmt(n['inv_date'])}" if n.get("inv_date") else "")
    why = f", because of: {bold(esc(str(n['reason']).lower(), True))}" if n.get("reason") else ""
    whole, before = n.get("_inv_total"), None
    if whole:
        before = D(whole) - D(n.get("_inv_debited"))
    boxes = [("Your invoice" + (", after earlier debit notes" if D(n.get("_inv_debited")) else ""), before), ("Less this debit note", total), ("Your invoice now", before - total)] if before is not None and before >= total else []
    ask = ("The goods listed above are returned to you. " if n.get("reason") == "Goods returned" else "") + "Please issue a credit note for this amount against your invoice, so that our books and your GST return agree."
    refs = ". ".join(x for x in (f"Purchase order {n['po_no']}" if n.get("po_no") else "", f"Our bill entry {n['bill_no']}" if n.get("bill_no") else "", f"Sales order {n['so_no']}" if n.get("so_no") else "") if x)
    closing = " ".join(x for x in (ask, refs + "." if refs else "", str(n.get("notes") or "")) if x)
    tot = px.totals([("Taxable value", n.get("taxable") or 0), ("GST", n.get("gst") or 0)], "Total debited", total)
    draft = (n.get("status") or "Draft") == "Draft"
    return change_note(px, "Debit note", n.get("doc_no") or "", n.get("date"), "Draft, for review only" if draft else "Original for recipient", px.party(n.get("vendor") or {}), f"We have debited your account by {esc(money(total))} against {against}{why}.", boxes,
                       [px.grid(cols, rows, "formal"), gap(3), KeepTogether(table([["", tot]], [w - 80 * mm, 80 * mm]))], closing, out_path, stamp_of(n), "Debit Note")
