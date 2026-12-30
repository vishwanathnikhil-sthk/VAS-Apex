"""The printed billing documents (1.2.9), each in its own look:
  Proforma invoice - the details in two lines, then the table; the 'please pay the advance' box only when it is switched on
  Tax invoice      - the statutory page: ruled particulars, HSN summary beside the totals, the bank account below the terms.
                     Printed as final only after the bill is issued; before that it is a draft
  Credit note      - says what changed: the invoice, less this credit, and what is left
  RA bill          - a wide accounts sheet: quantities and amounts before, in this bill and to date, then the abstract A, B, C ...
  Receipt          - half a page, in one sentence; as a GST receipt voucher for an advance received for services"""
from decimal import Decimal

from reportlab.graphics.shapes import Drawing
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A5, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph

from . import calc
from . import pdfgen as G
from .calc import amount_in_words, fmt_qty
from .num import D
from .paper import (FRAME, GREY, INK, MAROON, ORANGE, PALE, RULE, SOFT, Paper, bold, closing, dated, gap, grey, hx, priced_table, put, sections, stamp_of, state_name, table, tax_rows)
from .pdfgen import _dfmt, esc, money, rate_text


def _r2(x):
    return calc.r2(D(x))


def _qr(data, size):
    # imported here, not at the top: reportlab's barcode package loads its barcode modules by name at run time,
    # which a packed app can miss - then only the QR box fails, never the whole app
    try:
        from reportlab.graphics.barcode.qr import QrCodeWidget
        w = QrCodeWidget(str(data))
        b = w.getBounds()
        dw, dh = b[2] - b[0], b[3] - b[1]
        if dw <= 0 or dh <= 0:
            raise ValueError("an empty QR code")
        d = Drawing(size, size, transform=[size / dw, 0, 0, size / dh, 0, 0])
        d.add(w)
        return d
    except Exception:                       # not packed, or more text than a QR code can hold: the bill still prints
        text = Paragraph("QR code could not be drawn - print the e-invoice from the IRP portal", ParagraphStyle("qr", fontName=G.FONT, fontSize=6.8, leading=8.5, textColor=GREY, alignment=TA_CENTER))
        return table([[text]], [size], [("BOX", (0, 0), (-1, -1), 0.6, RULE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")], rowHeights=[size])


def _gst_no(doc):
    """The number printed on a tax document: only an issued bill has one."""
    return (doc.get("tally") or {}).get("voucher_no") or (doc.get("doc_no") or "" if doc.get("status") in ("Issued", "Cancelled") else "")


def _plain_money(v):
    """an amount without .00, for the large figures"""
    return money(v).removesuffix(".00")


# ------------------------------------------------------------------ tax invoice / credit note
def tax_invoice(doc, entity, out_path, logo=None, sig=None, hsn_rows=None, payment=None, credit=False):
    """payment: {"grand": .., "adjust": [(label, amount)], "net": ..} or None."""
    upright = G.resolved_orientation(doc) == "portrait"
    px = Paper(doc, entity, logo, sig, size=G.page_size(doc, "portrait" if upright else "landscape"))
    res = calc.compute(doc)
    no = _gst_no(doc)
    issued = bool(no) and doc.get("status") != "Draft"
    stamp = "CANCELLED" if doc.get("status") == "Cancelled" else (None if issued else "DRAFT")
    if credit:
        return _credit_note(px, doc, res, no if issued else "", hsn_rows, out_path, stamp)
    return _tax_invoice(px, doc, res, no if issued else "", hsn_rows, payment, out_path, stamp)


def _irn(px, doc):
    if not doc.get("irn") or doc.get("status") == "Draft":
        return []
    ack = f", Ack No. {doc['ack_no']}" + (f", {_dfmt(doc.get('ack_date'))}" if doc.get("ack_date") else "") if doc.get("ack_no") else ""
    return [px.P(f"IRN {doc['irn']}{ack}", 6.8, color=GREY), gap(1.5)]


def _tax_invoice(px, doc, res, no, hsn_rows, payment, out, stamp):
    w, cu = px.W, doc.get("customer") or {}
    show_qr = bool(no and doc.get("signed_qr"))
    mark = doc.get("_copy") or ("Original for recipient" if no else "Draft, for review only")
    title = [px.head(doc.get("_title") or "Tax invoice", align=TA_CENTER), gap(0.6), px.P(mark, 7.6, color=GREY, align=TA_CENTER, font=G.FONT)]
    cells, widths = [px.company(), title, px.logo_box(44 * mm, "right")], [70 * mm, w - 114 * mm, 44 * mm]
    if show_qr:
        cells, widths = [px.company(), title, px.logo_box(36 * mm, "right"), "", _qr(doc["signed_qr"], 25 * mm)], [62 * mm, w - 127 * mm, 36 * mm, 4 * mm, 25 * mm]
    small = max(6.2, px.F("customer") - 0.7)
    f = lambda a, b, **k: px.fact(a, b, small, **k)                              # noqa: E731
    ship = " ".join(str(doc.get("ship_to") or doc.get("site_address") or "").split())
    shp = (bold(esc(doc.get("subject") or "", True)) + "<br/>" if doc.get("subject") else "") + (esc(ship) or "Same as the billing address") + (f"<br/>State: {esc(state_name(doc['ship_state']))}" if doc.get("ship_state") else "")
    box = table([[f("Invoice no.", f'<font name="{G.FONT_X}" size="{small + 1.6}" color="{hx(ORANGE)}">{esc(no or "Assigned on issue", True)}</font>', raw=True), f("Invoice date", _dfmt(doc.get("date") or (doc.get("tally") or {}).get("date"))), f("Due date", _dfmt(doc.get("due_date")) or "-"),
                  f("Sales order", doc.get("so_no") or "-"), f("Customer PO", dated(doc.get("cust_po_no"), doc.get("cust_po_date"), "-"))],
                 [px.party_fact("Bill to", cu, size=small), "", f("Ship to", shp, raw=True, strong=False), [f("Place of supply", state_name(cu.get("state_code")) or "-"), gap(0.8), f("Reverse charge", doc.get("reverse_charge") or "No")],
                  [f("E-way bill no.", doc.get("eway_bill") or "-")] + ([gap(0.8), f("Delivery challans", doc["dc_refs"])] if doc.get("dc_refs") else [])]],
                [w * 0.2, w * 0.17, w * 0.21, w * 0.2, w * 0.22], [("BOX", (0, 0), (-1, -1), 0.7, FRAME), ("INNERGRID", (0, 0), (-1, -1), 0.35, FRAME), ("SPAN", (0, 1), (1, 1)), ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                                                                   ("TOPPADDING", (0, 0), (-1, -1), 2.4), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.6)])
    story = [table([cells], widths), gap(1.5), *_irn(px, doc), box, gap(3)]
    t, _ = priced_table(px, doc, res, "formal", pad=(2, 2.5), must=(("hsn", "qty"), ("gst", "amount")))
    story += [t, gap(2.5)]
    tot = [px.totals(tax_rows(res), "Invoice total", res["grand_total"]), gap(1), px.words(res["words"], size=max(6.4, px.F("words") - 1.4))]
    if D(res.get("tax_by_recipient")):
        tot += [gap(1), px.R(f"Tax is payable on reverse charge: GST of {money(res['tax_by_recipient'])} is payable by the recipient, and is not included in the total.", 7, G.FONT_B)]
    if payment and payment.get("adjust"):
        rows = [[px.P(lab, 7.8, color=GREY), px.R("- " + money(amt, False), 7.8)] for lab, amt in payment["adjust"]]
        net = money(payment["net"])
        vw = min(max(30 * mm, G.pdfmetrics.stringWidth(net, G.FONT_X, 9.6) + 7), 48 * mm)
        rows.append([px.P("Net balance payable", 8.6, G.FONT_B), px.R(net, px.fit(net, 9.6, vw - 5), G.FONT_X)])
        tot += [gap(1.5), table(rows, [80 * mm - vw, vw], [("TOPPADDING", (0, 0), (-1, -1), 2), ("LINEABOVE", (0, -1), (-1, -1), 0.6, INK), ("BACKGROUND", (0, 0), (-1, -1), SOFT), ("LEFTPADDING", (0, 0), (0, -1), 5), ("RIGHTPADDING", (1, 0), (1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)])]
    tot += [gap(2), *px.ours(TA_RIGHT, 8)]
    hw = w - 88 * mm
    beside = len(hsn_rows or []) <= 14
    decl = doc.get("declaration") or "We declare that this invoice shows the actual price of the goods or services described and that all particulars are true and correct."
    said = (f"Payment terms: {doc['payment_terms']}. " if doc.get("payment_terms") else "") + (f"Subject to {px.e['jurisdiction']} jurisdiction. " if px.e.get("jurisdiction") else "")
    size = max(6.6, px.F("terms") - 0.3)
    more = px.terms(doc.get("terms"))
    tail = [gap(1.5), px.P(f"{bold('Declaration.' if more else 'Terms.')} {esc(said)}{esc(decl)}", size, raw=True)]
    line = px.bank_line() if px.on.get("bank") else ""
    if line:
        tail += [gap(1.2), px.P(f"{bold('Bank account.')} {line}", size + 0.2, raw=True)]
    if hsn_rows and not beside:
        story += [_hsn_table(px, hsn_rows, doc.get("tax_mode"), w), gap(3)]
    story += px.note(doc.get("notes"))
    block = table([[_hsn_table(px, hsn_rows, doc.get("tax_mode"), hw) if hsn_rows and beside else "", "", tot]], [hw, 8 * mm, 80 * mm])
    story += [KeepTogether([block, *([] if more else tail)])] + ([gap(2), *more, KeepTogether(tail)] if more else [])
    return px.build(out, story, "Tax Invoice", no or "DRAFT", stamp=stamp)


def _hsn_table(px, rows, tax_mode, w):
    """tax by HSN/SAC code: the rate, the taxable value and each tax"""
    fs = max(6.2, px.F("table_text") - 0.6)
    inter = tax_mode == "INTER"
    head = ["HSN / SAC", "Rate", "Taxable value"] + (["IGST"] if inter else ["CGST", "SGST"])
    body = [[r["hsn"], r["gst_pct"] + "%", money(r["taxable"], False)] + ([money(r["igst"], False)] if inter else [money(r["cgst"], False), money(r["sgst"], False)]) for r in rows]
    if len(rows) > 1:
        s = lambda k: money(sum((D(r[k]) for r in rows), Decimal(0)), False)       # noqa: E731
        body.append(["Total", "", s("taxable")] + ([s("igst")] if inter else [s("cgst"), s("sgst")]))
    share = [0.2, 0.12, 0.36, 0.32] if inter else [0.18, 0.1, 0.27, 0.225, 0.225]
    fs = min(px.fit([r[i] for r in body], fs, w * share[i], G.FONT_NUM_B) for i in range(2, len(head)))
    data = [[px.P(h, fs - 0.3, G.FONT_X, align=TA_RIGHT if i else 0) for i, h in enumerate(head)]] + [[(px.R if i else px.P)(v, fs, (G.FONT_NUM_B if i else G.FONT_B) if len(rows) > 1 and r is body[-1] else None) for i, v in enumerate(r)] for r in body]
    return table(data, [w * x for x in share], [("TOPPADDING", (0, 0), (-1, -1), 1.1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1), ("LINEBELOW", (0, 0), (-1, 0), 0.6, INK)] + [("LINEBELOW", (0, i), (-1, i), 0.3, RULE) for i in range(1, len(data))], repeatRows=1)


def change_note(px, title, no, day, mark, who, sentence, boxes, rows, closing, out, stamp, name, extra=()):
    """a credit note or a debit note: who it is for, what it changes in one sentence, the figures, and the lines it is made of"""
    w = px.W
    story = [table([[px.logo_box(45 * mm), px.R(mark, 8, color=GREY)]], [w / 2, w / 2]), gap(12), px.head(title, px.F("title") * 1.3), gap(1), px.P(", ".join(x for x in (no or "Number assigned on issue", _dfmt(day)) if x), 10, G.FONT_B, ORANGE), gap(6),
             px.P("To " + who.replace("<br/>", ", "), 9, raw=True), gap(5), px.P(sentence, 12.5, raw=True, lead=1.5), gap(6), *extra]
    if boxes:
        big = px.fit([money(v) for _, v in boxes], 13.5, w / len(boxes) - 18)
        cells = [px.P(f'<font size="7.4">{grey(esc(a))}</font><br/><font name="{G.FONT_X}" size="{big:.1f}" color="{hx(ORANGE if i == 1 else INK)}">{esc(money(v), True)}</font>', 8, raw=True, lead=2.5) for i, (a, v) in enumerate(boxes)]
        story += [table([cells], [w / len(cells)] * len(cells), [("BACKGROUND", (0, 0), (-1, -1), SOFT), ("LEFTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 11)]), gap(7)]
    story += [*rows, gap(5), px.P(closing, 8.6), gap(6), KeepTogether(px.ours()), gap(8), px.company()]
    return px.build(out, story, name, no or "DRAFT", top=15 * mm, stamp=stamp)


def _credit_note(px, doc, res, no, hsn_rows, out, stamp):
    px.margin, px.W = 18 * mm, px.page[0] - 36 * mm
    cu, inv = doc.get("customer") or {}, doc.get("inv_no") or "-"
    grand, whole = D(res["grand_total"]), doc.get("_inv_total")
    t, _ = priced_table(px, doc, res, "formal", must=(("hsn", "qty"),))
    tot = [px.totals(tax_rows(res), "Credit note total", grand), gap(1), px.words(res["words"])]
    hs = _hsn_table(px, hsn_rows, doc.get("tax_mode"), px.W - 88 * mm) if hsn_rows and len(hsn_rows) <= 14 else ""
    why = f', because of: {bold(esc(str(doc["reason"]).lower(), True))}' if doc.get("reason") else ""
    before = D(whole) - D(doc.get("_inv_credited")) if whole else None
    boxes = [("Invoice value" + (", after earlier credit notes" if D(doc.get("_inv_credited")) else ""), before), ("Less this credit note", grand), ("Invoice value now", before - grand)] if whole and before >= grand else []
    closing = " ".join(x for x in ("Please adjust this amount against our outstanding account.", f"Sales order {doc['so_no']}" + (f", {doc['subject']}." if doc.get("subject") else ".") if doc.get("so_no") else "",
                                   f"Place of supply {state_name(cu.get('state_code'))}." if cu.get("state_code") else "", f"Reverse charge: {str(doc.get('reverse_charge') or 'No').lower()}.", str(doc.get("reason_text") or ""), str(doc.get("notes") or "")) if x)
    rows = [t, gap(3)] + ([_hsn_table(px, hsn_rows, doc.get("tax_mode"), px.W), gap(3)] if hsn_rows and not hs else []) + [KeepTogether(table([[hs, "", tot]], [px.W - 88 * mm, 8 * mm, 80 * mm]))]
    return change_note(px, "Credit note", no, doc.get("date"), "Original for recipient" if no else "Draft, for review only", px.party(cu) + (f"<br/>{esc(state_name(cu['state_code']))}" if cu.get("state_code") else ""),
                       f"We have reduced invoice {esc(inv)}" + (f" of {_dfmt(doc.get('inv_date'))}" if doc.get("inv_date") else "") + f" by {esc(money(grand))}{why}.", boxes, rows, closing, out, stamp, "Credit Note", _irn(px, doc))


# ------------------------------------------------------------------ proforma invoice
def proforma(doc, entity, out_path, logo=None, sig=None, advance=None, adv_label=""):
    upright = G.resolved_orientation(doc) == "portrait"
    px = Paper(doc, entity, logo, sig, size=G.page_size(doc, "portrait" if upright else "landscape"))
    res, w, no = calc.compute(doc), px.W, doc.get("doc_no") or "DRAFT"
    cu = doc.get("customer") or {}
    part = lambda a, b: f"{grey(a)} {bold(esc(b, True))}" if b else ""           # noqa: E731
    who = f"{grey('To')} " + px.party(cu).replace("<br/>", ", ")
    line = ". ".join(x for x in (who, part("Project", doc.get("subject")), part("Sales order", doc.get("so_no")), part("Customer PO", dated(doc.get("cust_po_no"), doc.get("cust_po_date"))), part("Quotation", doc.get("quote_no") if not doc.get("so_no") else ""),
                                 part("Place of supply", state_name(cu.get("state_code"))), part("Valid until", _dfmt(doc.get("valid_until")))) if x) + "."
    story = [table([[px.logo_box(38 * mm), px.P(f'{esc("Proforma invoice", True)} <font name="{G.FONT}" size="8">{grey("not a tax invoice")}</font>', px.F("title") * 0.76, G.FONT_HEAD, raw=True), [px.R(no, 10, G.FONT_B, ORANGE), px.R(_dfmt(doc.get("date")), 7.8)]]],
                   [46 * mm, w - 96 * mm, 50 * mm], [("VALIGN", (0, 0), (-1, -1), "MIDDLE")]), gap(2), px.P(line, px.F("customer"), raw=True, lead=1.5), gap(2.5)]
    asked = px.on["advance_box"] and advance is not None and D(advance) > 0
    if asked:
        story += [table([[px.P("Please pay the advance" + (f", {adv_label}" if adv_label else ""), 8.6, G.FONT_B), px.P(money(advance), px.fit(money(advance), 13.5, 50 * mm), G.FONT_X, ORANGE, lead=1.2), px.R("Work and dispatch are scheduled when it reaches our account.", 7.4, color=GREY)]], [54 * mm, 50 * mm, w - 104 * mm],
                        [("BACKGROUND", (0, 0), (-1, -1), PALE), ("LEFTPADDING", (0, 0), (0, 0), 8), ("RIGHTPADDING", (-1, 0), (-1, 0), 8), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]), gap(2)]
    t, _ = priced_table(px, doc, res, "slim", pad=(1.9, 2.6), must=(("hsn", "qty"), ("gst", "amount")))
    story += [t, gap(3)]
    terms, size = [str(x).strip() for x in doc.get("terms") or [] if str(x).strip()], px.F("terms")
    pay = (f"{adv_label or money(advance)} advance{', ' + money(advance) if adv_label else ''}. Balance: {doc.get('payment_terms') or 'on supply'}" if asked else str(doc.get("payment_terms") or "")).rstrip(".")
    own = [px.P("Terms", size + 1.4, G.FONT_HEAD, spaceAfter=2), px.P((f"{bold('Payment.')} {esc(pay)}. " if pay else "") + "A GST tax invoice will be issued at the time of supply; this proforma invoice cannot be used to claim input tax credit.", size, raw=True)]
    bank = px.bank_line() if px.on.get("bank") else ""
    if bank:
        own += [gap(2), px.P("Bank account", size + 1.4, G.FONT_HEAD, spaceAfter=2), px.P(bank, px.F("bank"), raw=True)]
    tot = [px.totals(tax_rows(res), "Proforma total", res["grand_total"], 92 * mm - 14), gap(1), px.words(res["words"], size=6.4)]
    story += px.note(doc.get("notes"))
    story.append(KeepTogether(table([[own, tot]], [w - 92 * mm, 92 * mm], [("BACKGROUND", (0, 0), (-1, -1), SOFT), ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)])))
    if terms:
        story += [gap(3), *px.terms(terms, title="Other terms")]
    story += [gap(2), KeepTogether(table([[px.company(), px.ours(TA_RIGHT, 8)]], [w * 0.62, w * 0.38]))]
    return px.build(out_path, story, "Proforma Invoice", no, stamp="CANCELLED" if doc.get("status") == "Cancelled" else None)


# ------------------------------------------------------------------ RA bill
def _ra_rows(px, doc, widths):
    """the lines of the bill: quantities and amounts before, in this bill and to date; supply and installation of one line stay together"""
    items, tot = doc.get("items") or [], {"boq": Decimal(0), "prev": Decimal(0), "this": Decimal(0), "cum": Decimal(0)}
    fs, small = px.cell_styles("desc")
    dw = widths["desc"] - 2 * G.CELL_PAD - 1
    worth = {"pa": lambda _i, it: _r2(D(it.get("prev_qty")) * D(it.get("rate"))), "ta": lambda _i, it: _r2(D(it.get("qty")) * D(it.get("rate"))), "ca": lambda _i, it: _r2((D(it.get("prev_qty")) + D(it.get("qty"))) * D(it.get("rate")))}
    each = {k: {s[0]: s for s in sections(items, fn)} for k, fn in worth.items()}
    secs = each["ca"]
    q, m = (lambda v: fmt_qty(v) if v else "-"), (lambda v: money(v, False) if v else "-")
    rows, n = [], 0
    for i, it in enumerate(items):
        if it.get("type") == "section":
            _, letter, title, _, line, level, _ = secs[i]
            rows.append({"sec": (letter, title, line or doc.get("sline"), level)})
            continue
        last = items[i - 1] if i else {}
        part = {"supply": "Supply", "inst": "Installation"}.get(it.get("ra_part"), "")
        again = it.get("ra_part") == "inst" and last.get("so_line") == it.get("so_line") and last.get("ra_part") == "supply"      # the installation of the line above: the part only
        n += not again
        rate, bq, pq, tq = D(it.get("rate")), D(it.get("boq_qty")), D(it.get("prev_qty")), D(it.get("qty"))
        cq = pq + tq
        pa, ta, ca = _r2(pq * rate), _r2(tq * rate), _r2(cq * rate)
        tot["boq"] += _r2(bq * rate)
        tot["prev"] += pa
        tot["this"] += ta
        tot["cum"] += ca
        extra = [] if again or not px.on["make"] else [x for x in (", ".join(str(it[k]) for k in ("make", "model") if it.get(k)),) if x]
        cells = {"sno": "" if again else grey(str(n)), "hsn": esc(it.get("hsn") or ""), "unit": esc(it.get("unit") or ""), "boq": fmt_qty(bq), "rate": rate_text(rate), "pq": q(pq), "tq": bold(q(tq)), "cq": q(cq),
                 "pct": f"{(cq / bq * 100):.0f}%" if bq and cq else "-", "pa": m(pa), "ta": bold(m(ta)), "ca": m(ca)}
        rows.append({"it": cells, "desc": px.desc_chunks(part if again else it.get("desc"), dw, fs, small, extra + ([part] if part and not again else [])), "joined": again})
        rows += closing(secs.values(), i, doc.get("sline"), lambda s: {k: money(x[s[0]][3], False) for k, x in each.items()})
    pct = f"{(tot['cum'] / tot['boq'] * 100):.0f}%" if tot["boq"] else "-"
    rows.append({"it": {"pct": bold(pct), "pa": bold(money(tot["prev"], False)), "ta": bold(money(tot["this"], False)), "ca": bold(money(tot["cum"], False))}, "desc": [[bold("Value of work completed, without GST")]]})
    return rows, pct


_RA_COLS = [("sno", "S.No", 10, "L"), ("desc", "Description, as in the sales order", 0, "L"), ("hsn", "HSN / SAC", 16, "L"), ("unit", "Unit", 11, "L"), ("boq", "Ordered", 14, "R"), ("rate", "Rate (₹)", 19, "R"), ("pq", "Previous", 15, "R"), ("tq", "This bill", 15, "R"),
            ("cq", "To date", 14, "R"), ("pct", "Completed", 17, "R"), ("pa", "Previous", 22, "R"), ("ta", "This bill", 23, "R"), ("ca", "To date", 24, "R")]


def _ra_table(px, doc):
    k = max(1.0, px.F("table_text") / 7.6)
    lines = [i for i in doc.get("items") or [] if i.get("type") != "section"]
    worth = lambda qty: sum((_r2(qty(i) * D(i.get("rate"))) for i in lines), Decimal(0))      # noqa: E731
    most = {"rate": max((rate_text(i.get("rate")) for i in lines), key=len, default=""), "pa": worth(lambda i: D(i.get("prev_qty"))), "ta": worth(lambda i: D(i.get("qty"))), "ca": worth(lambda i: D(i.get("prev_qty")) + D(i.get("qty")))}
    cols = [c for c in _RA_COLS if c[0] != "pct" or px.on["progress"]]
    w = {c[0]: c[2] * k * mm for c in cols}
    for c, v in most.items():                                                    # the total under a column is its longest figure
        w[c] = max(w[c], G.pdfmetrics.stringWidth(v if c == "rate" else money(v, False), G.FONT_X, G.col_fs(doc, c)) + 2 * G.CELL_PAD + G.EDGE + 2)
    w["desc"] = max(46 * mm, px.W - sum(w.values()))
    rows, pct = _ra_rows(px, doc, w)
    keys = [c[0] for c in cols]
    group = [(keys.index("pq"), keys.index("pct" if "pct" in keys else "cq"), "Quantity"), (keys.index("pa"), keys.index("ca"), "Amount (₹)")]
    return px.grid([(c[0], c[1], w[c[0]], c[3]) for c in cols], rows, "bill", pad=(2.3, 3), group=group, mark=(keys.index("tq"), keys.index("ta"))), pct


def _ra_abstract_rows(doc, ab):
    """[(letter, words, amount)]: A value to date, B less previous bills, C this bill, D.. GST, gross, then the deductions, lettered in turn"""
    pc = lambda k: f"{fmt_qty(D(doc.get(k)))}%"                                  # noqa: E731
    seq = int(doc.get("bill_seq") or 1)
    rows = [("Value of work completed to date", ab.get("value_to_date")), ("Less previous bills" + (f" (RA 01 to {seq - 1:02d})" if seq > 2 else " (RA 01)" if seq == 2 else ""), -D(ab.get("value_previous"))), ("Value of this bill (A - B)", ab.get("value_this"))]
    rows += [(f"{t['label'].replace('@ ', '')} on C", t["amount"]) for t in ab.get("tax_rows") or []]
    if D(ab.get("round_off")):
        rows.append(("Round off", ab["round_off"]))
    rows.append(("Gross bill value (C + GST)", ab.get("gross_rounded")))
    mob = f" {pc('mob_adv_pct')} of C" if D(doc.get("mob_adv_pct")) and doc.get("recovery_override") in (None, "") else ""
    rows += [(lab, -D(ab.get(k))) for k, lab in (("retention", f"Less retention, {pc('retention_pct')} of C"), ("recovery", f"Less mobilisation advance recovery{mob}"), ("tds_it", f"Less income-tax TDS, {pc('tds_it_pct')} of C"),
                                                 ("tds_gst", f"Less GST TDS u/s 51, {pc('tds_gst_pct')} of C")) if D(ab.get(k))]
    if D(ab.get("retention_release")):
        rows.append(("Add retention released (final bill)", ab["retention_release"]))
    return [(chr(65 + i), a, b) for i, (a, b) in enumerate(rows)]


def ra_bill(doc, entity, out_path, logo=None, sig=None, order=None):
    px = Paper(doc, entity, logo, sig, landscape_page=True)
    ab, w, cu = doc.get("abstract") or {}, px.W, doc.get("customer") or {}
    no = _gst_no(doc) if doc.get("status") != "Draft" else ""
    seq = f"RA {int(doc.get('bill_seq') or 1):02d}"
    t, pct = _ra_table(px, doc)
    when = ", ".join(x for x in (_dfmt(doc.get("date")), f"tax invoice {no}" if no else "invoice number assigned on issue") if x)
    if doc.get("period_from") or doc.get("period_to"):
        when += f", for {_dfmt(doc.get('period_from'))} to {_dfmt(doc.get('period_to'))}"
    show_qr = bool(no and doc.get("signed_qr"))
    head, widths = [px.P(seq, 22, G.FONT_X, ORANGE, lead=1.15), [px.head("Running account bill" + (" (final)" if doc.get("final_bill") else ""), 15), gap(0.5), px.P(when, 7.6, color=GREY)], px.company(), px.logo_box(42 * mm, "right")], [32 * mm, w - 166 * mm, 92 * mm, 42 * mm]
    if show_qr:
        head, widths = [*head, _qr(doc["signed_qr"], 24 * mm)], [32 * mm, w - 194 * mm, 92 * mm, 42 * mm, 28 * mm]
    cv = (order or {}).get("_taxable")
    f = lambda a, b: px.fact(a, b, max(6.4, px.F("customer") - 0.3))              # noqa: E731
    client = px.P(f'<font size="6">{grey("Client")}</font><br/>' + px.party(cu).replace("<br/>", ", "), max(6.4, px.F("customer") - 0.3), raw=True)
    story = [table([head], widths, [("LINEBEFORE", (1, 0), (1, 0), 0.6, RULE), ("LEFTPADDING", (1, 0), (1, 0), 9), ("RIGHTPADDING", (0, 0), (2, 0), 6)]), gap(2), *_irn(px, doc),
             table([[client, f("Project", doc.get("subject")), f("Sales order", doc.get("so_no")), f("Customer PO", dated(doc.get("cust_po_no"), doc.get("cust_po_date"), "-")), f("Contract value, without GST", money(cv) if cv else "-"), f("Place of supply", state_name(cu.get("state_code"))), f("Completed", pct)]],
                   [w * 0.27, w * 0.15, w * 0.12, w * 0.14, w * 0.14, w * 0.11, w * 0.07], [("RIGHTPADDING", (0, 0), (-1, -1), 6)]), gap(2), t, gap(3)]
    rows = [[px.P(a, 7.8, color=GREY), px.P(b, 8), px.R(money(v, False), 8.2)] for a, b, v in _ra_abstract_rows(doc, ab)]
    rows.append(["", px.P("Net payable, this bill", 9.6, G.FONT_B), px.R(money(ab.get("net_payable") or 0), px.fit(money(ab.get("net_payable") or 0), px.F("grand"), 50 * mm - 6), G.FONT_X, ORANGE, lead=1.2)])
    c = [i for i, r in enumerate(_ra_abstract_rows(doc, ab)) if r[1].startswith(("Value of this", "Gross"))]
    tb = table(rows, [7 * mm, 61 * mm, 50 * mm], [("BOX", (0, 0), (-1, -1), 0.8, INK), ("LEFTPADDING", (0, 0), (0, -1), 6), ("RIGHTPADDING", (2, 0), (2, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 1.4), ("BOTTOMPADDING", (0, 0), (-1, -1), 1), *[("LINEABOVE", (0, i), (-1, i), 0.3, RULE) for i in c],
                                                 ("LINEABOVE", (0, -1), (-1, -1), 0.8, INK), ("BACKGROUND", (0, -1), (-1, -1), PALE), ("TOPPADDING", (0, -1), (-1, -1), 4), ("BOTTOMPADDING", (0, -1), (-1, -1), 5), ("VALIGN", (0, -1), (-1, -1), "MIDDLE")])
    said = ["GST is charged on the full value of this bill (C). Retention, advance recovery and TDS are deducted after tax."]
    if doc.get("payment_terms") or doc.get("pay_days"):
        said.append(f"Payment: {doc.get('payment_terms') or str(doc.get('pay_days')) + ' days'}." if D(doc.get("pay_days")) or doc.get("payment_terms") else "")
    if doc.get("certified_amount"):
        said.append(f"Value certified by the client for this bill: {money(doc['certified_amount'])}" + (f", {_dfmt(doc.get('certified_date'))}." if doc.get("certified_date") else "."))
    left = [px.small_head("Net payable in words"), px.P(ab.get("words") or "", 8.4), gap(3), px.small_head("Terms"), px.P(" ".join(x for x in said if x), px.F("terms")), gap(2), *px.bank()]
    who = [px.theirs(x, "Name, signature and date", 8) for x in ("Measured by, our site engineer", "Checked by, client engineer", "Certified for payment, client")]
    more = px.terms(doc.get("terms"), title="Other terms")
    story += px.note(doc.get("notes")) + ([*more, gap(2)] if more else [])
    story.append(KeepTogether([table([[left, "", tb]], [w - 128 * mm, 10 * mm, 118 * mm]), px.signs([*who, px.ours(space=8)])]))
    stamp = "CANCELLED" if doc.get("status") == "Cancelled" else (None if no else "DRAFT")
    return px.build(out_path, story, "RA Bill", f"{seq[3:]}, {_gst_no(doc) or 'DRAFT'}", stamp=stamp)


# ------------------------------------------------------------------ receipt voucher / payment receipt
def receipt(rc, entity, out_path, logo=None, sig=None, voucher=None, allocations=()):
    """voucher: billing.receipt_voucher(rc) when GST is due on a service advance -> GST receipt voucher."""
    px = Paper(rc, entity, logo, sig, size=landscape(A5))
    panel, cu, adv = 66 * mm, rc.get("customer") or {}, rc.get("advance") or {}
    w = px.W - panel + 2 * mm
    px.W = w                                                                     # the text stays left of the panel
    title, no = ("Receipt voucher", rc.get("rv_no")) if voucher else ("Payment receipt", rc.get("doc_no"))
    amount = D(voucher["advance"] if voucher else rc.get("amount"))

    def under(c, pw, ph, page):
        c.setFillColor(SOFT)
        c.rect(pw - panel, 0, panel, ph, stroke=0, fill=1)
        x, room = pw - panel + 7 * mm, panel - 11 * mm
        y = put(c, px.P("Amount received", 8.4, color=GREY), x, ph - 12 * mm, room)
        big = min(25, 25 * room / max(1, G._w(_plain_money(amount), True, 25) * 1.12))
        y = put(c, px.P(_plain_money(amount), big, G.FONT_X, ORANGE, lead=1.25), x, y - 1 * mm, room) - 6 * mm
        for a, b, color in ((title + " no.", no or "DRAFT", ORANGE), ("Date", _dfmt(rc.get("date")), INK), *((("Our receipt no.", rc.get("doc_no") or "-", INK),) if voucher else ())):
            y = put(c, px.P(f'{grey(a)}<br/><font size="10.2" color="{hx(color)}">{bold(esc(b, True))}</font>', 7.8, raw=True, lead=1.85), x, y, room) - 2.5 * mm
    against = [a for a in allocations if D(a.get("amount"))]
    free = amount - sum((D(a.get("amount")) for a in against), Decimal(0)) if not voucher else amount
    order = f", our order {bold(esc(rc['so_no'], True))}" if rc.get("so_no") else ""
    if voucher:
        what = f"as an advance for {esc(adv.get('desc') or 'services to be supplied')}" + (f" (SAC {esc(adv['sac'])})" if adv.get("sac") else "") + order
    elif against:
        what = f"against {'the bills below' if len(against) > 1 else 'invoice ' + bold(esc(against[0].get('doc_no') or '', True))}" + (f", and {esc(money(free))} as an advance on account{order}" if free > 0 else "")
    else:
        what = "as an advance on account" + order
    place = esc(" ".join(str(cu.get("address") or "").split()))
    story = [px.logo_box(40 * mm), gap(5), px.head(title), gap(2), px.P(f"Received with thanks from {bold(esc(cu.get('name') or '', True))}{', ' + place if place else ''}, {bold(esc(amount_in_words(amount), True))}, {what}.", 9.6, raw=True, lead=1.55), gap(3)]
    facts = [("Paid by", rc.get("mode") or "-"), ("Reference", rc.get("ref") or "-"), ("Place of supply", state_name(cu.get("state_code")) or "-")]
    if cu.get("gstin"):
        facts.append(("Customer GSTIN", cu["gstin"]))
    tds = sum((D(a.get("tds")) for a in against), Decimal(0))
    if not voucher:
        facts.insert(2, ("TDS deducted", money(tds) if tds else "Nil"))
    facts = facts[:4]
    story += [table([[px.fact(a, b, 7.8) for a, b in facts]], [w / len(facts)] * len(facts), [("RIGHTPADDING", (0, 0), (-1, -1), 5)]), gap(3)]
    rows = []
    if voucher:
        rate, tax = D(voucher["gst_pct"]), D(voucher["tax"])
        half = _r2(tax / 2)
        rows = [("Taxable value of the advance", voucher["taxable"])] + ([(f"IGST {fmt_qty(rate)}%", tax)] if rc.get("tax_mode") == "INTER" else [(f"CGST {fmt_qty(rate / 2)}%", half), (f"SGST {fmt_qty(rate / 2)}%", tax - half)])
        rows = [[px.P(a, 7.8, color=GREY), px.R(money(b, False), 8)] for a, b in rows]
        story += [table(rows, [w - 34 * mm, 34 * mm], [("TOPPADDING", (0, 0), (-1, -1), 1.4), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.4)] + [("LINEBELOW", (0, i), (-1, i), 0.3, RULE) for i in range(len(rows))]), gap(1.5),
                  px.P("Issued under section 31(3)(d) of the CGST Act. Tax on this advance is payable at this stage; it will be adjusted in the tax invoice issued when the service is supplied.", 6.8, color=GREY), gap(3)]
    elif len(against) > 1 or tds:
        head = [px.P(h, 7, G.FONT_X, align=TA_RIGHT if i > 1 else 0) for i, h in enumerate(("Invoice", "Date", "Amount (₹)", "TDS (₹)"))]
        rows = [head] + [[px.P(a.get("doc_no") or "", 7.6), px.P(_dfmt(a.get("date")), 7.6), px.R(money(a.get("amount"), False), 7.6), px.R(money(a.get("tds"), False) if D(a.get("tds")) else "-", 7.6)] for a in against]
        story += [table(rows, [w - 78 * mm, 24 * mm, 30 * mm, 24 * mm], [("TOPPADDING", (0, 0), (-1, -1), 1.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6), ("LINEBELOW", (0, 0), (-1, 0), 0.6, INK)] + [("LINEBELOW", (0, i), (-1, i), 0.3, RULE) for i in range(1, len(rows))], repeatRows=1, hAlign="LEFT"), gap(3)]
    if rc.get("notes"):
        story += [px.P(rc["notes"], 7.6), gap(2)]
    story.append(KeepTogether([*px.ours(space=9), gap(2), table([[px.company()]], [w], hAlign="LEFT")]))
    for f in story:
        if hasattr(f, "hAlign"):
            f.hAlign = "LEFT"
    return px.build(out_path, story, title.title(), no or "DRAFT", bottom=13 * mm, under=under, stamp=stamp_of(rc, ()))
