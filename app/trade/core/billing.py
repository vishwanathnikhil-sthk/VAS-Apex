"""
Billing: proforma invoices, tax invoices, RA bills, credit notes and payments received (pure functions).

Rules that keep the books right
  * Tax documents (invoice, RA bill, credit note) get their GST number only when ISSUED, so a draft that is
    thrown away never leaves a gap in the series. Once issued they are locked: change = credit note, or
    cancel with a reason (the number stays used).
  * The invoice grand total is always the full value of supply; an advance already received is deducted
    only in the Payment Summary under it.
  * GST on an RA bill is charged on the full value of the bill; retention, advance recovery and TDS are
    deducted after tax.
  * Every billed line keeps `so_line`, so the order shows billed / balance per line and over-billing is
    stopped unless "allow excess" is ticked on that invoice.
"""
import copy
import re
from datetime import date, timedelta
from decimal import localcontext, Decimal, ROUND_HALF_UP

from core import calc, defaults
_CTX = calc.CTX
from core.orders import D, r2, line_net, _n, _first, new_line_id

TAX_KINDS = ("invoice", "ra_bill", "credit_note")
DOC_STATUSES = ["Draft", "Issued", "Cancelled"]
CN_REASONS = ["Rate difference", "Goods returned", "Deficiency in service", "Short supply", "Cancellation of supply",
              "Other"]
QTY_REASONS = {"Goods returned", "Short supply", "Cancellation of supply"}     # these reduce the quantity billed
PAY_MODES = ["NEFT / RTGS", "Cheque", "UPI", "Cash", "Demand draft", "Other"]
DECLARATION = ("We declare that this invoice shows the actual price of the goods / services described and that "
               "all particulars are true and correct.")


def _base(kind, entity, app):
    return {
        "id": None, "kind": kind, "doc_no": "", "status": "Draft", "entity_id": entity.get("id"),
        "date": date.today().isoformat(), "so_id": "", "so_no": "",
        "customer": {"name": "", "contact": "", "phone": "", "email": "", "address": "", "gstin": "",
                     "state_code": entity.get("state_code", "")},
        "site_address": "", "subject": "", "cust_po_no": "", "cust_po_date": "",
        "items": [], **defaults.column_layout(app),
        "overall_discount_type": "none", "overall_discount_value": "", "round_off": app.get("round_off", True),
        "tax_mode_override": "auto", "rupee_in_cells": False, "col_widths_mm": {}, "col_font_pt": {},
        "font_sizes": {}, "paper": "A4", "orientation": "auto", "notes": "", "attachments": [], "terms": [],
        "version": 0,
    }


def blank_proforma(entity, app):
    d = _base("proforma", entity, app)
    d.update({"valid_until": (date.today() + timedelta(days=15)).isoformat(), "adv_mode": "pct", "adv_value": "50",
              "payment_terms": "", "quote_id": "", "quote_no": ""})
    return d


def blank_invoice(entity, app):
    d = _base("invoice", entity, app)
    d.update({"due_date": "", "pay_days": str(app.get("default_pay_days", 30)), "dc_refs": "", "eway_bill": "",
              "reverse_charge": "No", "ship_to": "", "ship_state": "", "pi_id": "", "pi_no": "",
              "advance_adjustments": [], "allow_excess": False, "irn": "", "ack_no": "", "ack_date": "",
              "signed_qr": "", "payment_terms": ""})
    return d


def blank_credit_note(entity, app):
    d = _base("credit_note", entity, app)
    d.update({"inv_id": "", "inv_no": "", "inv_date": "", "reason": CN_REASONS[0], "reason_text": ""})
    return d


def blank_ra(entity, app):
    d = _base("ra_bill", entity, app)
    d.update({"bill_seq": 1, "period_from": "", "period_to": "", "retention_pct": "", "mob_adv_pct": "",
              "recovery_override": "", "tds_it_pct": "", "tds_gst_pct": "", "final_bill": False,
              "certified_amount": "", "certified_date": "", "due_date": "", "pay_days": "30", "abstract": {}})
    return d


BLANK = {"proforma": blank_proforma, "invoice": blank_invoice, "credit_note": blank_credit_note, "ra_bill": blank_ra}


def _copy_party(doc, order):
    doc["customer"] = copy.deepcopy(order.get("customer") or doc["customer"])
    doc["entity_id"] = order.get("entity_id") or doc.get("entity_id")
    doc["so_id"] = order.get("id") or ""
    doc["so_no"] = order.get("doc_no") or ""
    doc["sline"] = order.get("sline") or ""
    doc["subject"] = order.get("subject") or ""
    doc["site_address"] = order.get("site_address") or ""
    doc["cust_po_no"] = order.get("cust_po_no") or ""
    doc["cust_po_date"] = order.get("cust_po_date") or ""
    for k in ("extra_headers", "columns", "col_titles", "overall_discount_type", "overall_discount_value",
              "tax_mode_override", "col_font_pt", "col_widths_mm"):
        if k in order:
            doc[k] = copy.deepcopy(order[k])
    if doc["kind"] == "invoice":
        doc["payment_terms"] = order.get("payment_terms") or ""
        m = re.search(r"(\d{1,3})\s*days", order.get("payment_terms") or "", re.I)
        if m:
            doc["pay_days"] = m.group(1)
    if doc["kind"] == "proforma":
        doc["payment_terms"] = order.get("payment_terms") or ""
    if doc["kind"] == "ra_bill":
        for k in ("retention_pct", "mob_adv_pct", "tds_it_pct", "tds_gst_pct"):
            doc[k] = order.get(k) or doc.get(k) or ""
    return doc


def _heads(pending, it):
    """The headings waiting to go in front of the next copied line: a section, then a sub-section under it."""
    h = {"type": "section", "desc": it.get("desc", "")}
    if it.get("sline"):
        h["sline"] = it["sline"]
    if it.get("level") == 2:
        h["level"] = 2
        return [x for x in pending if x.get("level") != 2] + [h]
    return [h]


def share_discount(doc, source, of):
    """A discount in rupees on the whole of `source` is shared by the bills made from it, in proportion to their sub totals. `of` is the id that those bills carry."""
    doc.pop("overall_discount_share", None)
    if doc.get("overall_discount_type") == "amt" and D(doc.get("overall_discount_value")) > 0:
        doc["overall_discount_share"] = {"of": of or "", "on": calc.compute(dict(source, tax_mode="INTRA"))["subtotal"], "billed": "0", "given": "0"}


def discount_given(of, bills, order=None):
    """{billed, given}: the sub total and the discount of the issued bills of an order or a proforma invoice, less what came back; or of the credit notes of an invoice."""
    zero = {"billed": "0", "given": "0"}
    if not of:
        return zero
    live = [b for b in bills if b.get("status") == "Issued"]
    if notes := [b for b in live if b.get("kind") == "credit_note" and b.get("inv_id") == of]:
        mine = [(1, b) for b in notes]
    else:
        mine = [(1, b) for b in live if b.get("kind") != "credit_note" and of in (b.get("so_id"), b.get("pi_id"))]
        ids = {b["id"] for _, b in mine}
        mine += [(-1, b) for b in live if b.get("kind") == "credit_note" and b.get("inv_id") in ids and b.get("reason") in QTY_REASONS]
    ra = {b["id"] for _, b in mine if b.get("kind") == "ra_bill"}
    f = _order_factor(order) if order and ra else Decimal(1)
    billed = given = Decimal(0)
    for sign, b in mine:
        t = b.get("totals") or {}
        sub, less = D(t.get("subtotal")), D(t.get("overall_discount"))
        if (b["id"] in ra or b.get("inv_id") in ra) and f:      # an RA bill, and its credit note, have the discount in their rates
            sub, less = sub / f, sub / f - sub
        billed, given = billed + sign * sub, given + sign * less
    return {"billed": str(r2(billed)), "given": str(r2(given))}


def line_discounts(doc):
    """A line's discount in rupees follows its quantity on a bill or credit note made from another document."""
    for it in doc.get("items") or []:
        if D(it.get("disc_full")) and D(it.get("disc_qty")):
            it["disc_amt"] = str(r2(D(it["disc_full"]) * D(it.get("qty")) / D(it["disc_qty"])))


def _keep_discount(it, src):
    it.pop("disc_full", None)
    it.pop("disc_qty", None)
    if D(src.get("disc_amt")) and D(src.get("qty")):
        it["disc_full"], it["disc_qty"] = str(D(src["disc_amt"])), _n(D(src["qty"]))


def from_order(doc, order, picks):
    """picks: [{line_id, qty}] -> those sales-order lines at the order's rates (sections kept)."""
    want = {p["line_id"]: D(p.get("qty")) for p in picks if D(p.get("qty")) > 0}
    items, pending = [], []
    for it in order.get("items") or []:
        if it.get("type") == "section":
            pending = _heads(pending, it)
            continue
        if it.get("line_id") in want:
            items.extend(pending)
            pending = []
            n = copy.deepcopy(it)
            n["so_line"] = it.get("line_id")
            n["line_id"] = new_line_id()
            n["qty"] = _n(want[it["line_id"]])
            _keep_discount(n, it)
            for k in ("quote_line", "hsn_suggested", "hsn_reason", "sell_rate"):
                n.pop(k, None)
            items.append(n)
    _copy_party(doc, order)
    doc["items"] = items
    line_discounts(doc)
    share_discount(doc, order, order.get("id"))
    return doc


def from_quote(doc, quote):
    for k in ("sline", "customer", "site_address", "subject", "items", "extra_headers", "columns", "col_titles",
              "overall_discount_type", "overall_discount_value", "tax_mode_override", "entity_id"):
        if k in quote:
            doc[k] = copy.deepcopy(quote[k])
    doc["quote_id"] = quote.get("id") or ""
    doc["quote_no"] = quote.get("quote_no") or ""
    for it in doc["items"]:
        if it.get("type") != "section":
            it["line_id"] = new_line_id()
    return doc


def invoice_from_proforma(inv, pi):
    for k in ("sline", "customer", "site_address", "subject", "items", "extra_headers", "columns", "col_titles",
              "overall_discount_type", "overall_discount_value", "tax_mode_override", "entity_id", "so_id", "so_no",
              "cust_po_no", "cust_po_date", "payment_terms"):
        if k in pi:
            inv[k] = copy.deepcopy(pi[k])
    inv["pi_id"] = pi.get("id") or ""
    inv["pi_no"] = pi.get("doc_no") or ""
    if pi.get("overall_discount_share"):                      # made from a part of an order: the discount is still the order's
        inv["overall_discount_share"] = copy.deepcopy(pi["overall_discount_share"])
    else:
        share_discount(inv, pi, pi.get("id"))
    for it in inv["items"]:
        if it.get("type") != "section":
            it["line_id"] = new_line_id()
            if not it.get("disc_full"):
                _keep_discount(it, it)
    return inv


def credit_note_from_invoice(cn, inv):
    for k in ("sline", "customer", "site_address", "subject", "items", "extra_headers", "columns", "col_titles",
              "tax_mode_override", "entity_id", "so_id", "so_no", "cust_po_no", "cust_po_date", "reverse_charge",
              "round_off", "gst_lines"):
        if k in inv:
            cn[k] = copy.deepcopy(inv[k])
    cn["inv_id"] = inv.get("id") or ""
    cn["inv_no"] = inv.get("doc_no") or ""
    cn["inv_date"] = inv.get("date") or ""
    cn["inv_kind"] = inv.get("kind") or "invoice"
    if inv.get("kind") == "ra_bill":                 # RA bill lines carry measurement fields: plain lines here
        for it in cn["items"]:
            for k in ("boq_qty", "prev_qty"):
                it.pop(k, None)
            it["rate_exact"] = True                  # printed with all its decimals
    elif inv.get("overall_discount_type") == "pct":
        cn["overall_discount_type"], cn["overall_discount_value"] = "pct", inv.get("overall_discount_value")
    elif less := D((inv.get("totals") or {}).get("overall_discount")):          # what this invoice had of it
        cn["overall_discount_type"], cn["overall_discount_value"] = "amt", str(less)
        share_discount(cn, inv, inv.get("id"))
    for it in cn["items"]:
        if it.get("type") != "section":
            it["line_id"] = new_line_id()
            _keep_discount(it, it)
    return cn


from core.num import ensure_line_ids     # noqa: E402,F401


def due_date(doc_date, pay_days):
    try:
        days = int(D(pay_days))
    except (ValueError, ArithmeticError):
        days = 30
    try:
        return (date.fromisoformat(str(doc_date)[:10]) + timedelta(days=min(max(days, 0), 3650))).isoformat()
    except (ValueError, OverflowError):                       # not a date, or past the last one there is
        return ""


# ------------------------------------------------------------------ HSN summary (printed + GSTR-1 table)
def hsn_summary(doc, tax_mode):
    """Rows per (HSN/SAC, GST %): taxable value after the special discount, CGST, SGST, IGST. The rows add up to the document's own tax lines."""
    with localcontext(calc.CTX):
        return _hsn_summary(doc, tax_mode)


def _as_billed(doc):
    """An RA bill's rows have the order's discounts in their rates, so nothing is taken off them again: the bill's own abstract is worked out in the same way."""
    if doc.get("kind") != "ra_bill":
        return doc
    keep = ("type", "qty", "rate", "gst_pct", "hsn", "unit")
    return {"items": [{k: it.get(k) for k in keep} for it in doc.get("items") or []], "gst_lines": doc.get("gst_lines"), "reverse_charge": doc.get("reverse_charge"), "round_off": False}


def _hsn_summary(doc, tax_mode):
    doc = _as_billed(doc)
    res = calc.compute(dict(doc, tax_mode=tax_mode))
    subtotal, taxable = D(res["subtotal"]), D(res["taxable"])
    factor = (taxable / subtotal) if subtotal else Decimal(1)
    groups = {}
    for it in doc.get("items") or []:
        if it.get("type") == "section":
            continue
        key = ((it.get("hsn") or "").strip() or "-", D(it.get("gst_pct")))
        g = groups.setdefault(key, {"hsn": key[0], "gst_pct": calc.fmt_qty(key[1]),
                                    "qty": Decimal(0), "taxable": Decimal(0), "unit": it.get("unit") or ""})
        g["taxable"] += line_net(it) * factor
        g["qty"] += D(it.get("qty"))
        if (it.get("unit") or "").strip().lower() != g["unit"].strip().lower():
            g["mixed"] = True                              # numbers of different units are not added up
    rows, nums = [], {}
    for (hsn, rate), g in sorted(groups.items(), key=lambda x: (x[0][0], x[0][1])):
        tv = r2(g["taxable"])
        if tax_mode == "INTER":
            cg = sg = Decimal(0)
            ig = r2(tv * rate / 100)
        else:
            cg = sg = r2(tv * rate / 200)
            ig = Decimal(0)
        if str(doc.get("reverse_charge") or "").strip().lower() == "yes":      # the recipient pays the tax
            cg = sg = ig = Decimal(0)
        rows.append({"hsn": hsn, "gst_pct": g["gst_pct"], "qty": "" if g.get("mixed") else _n(g["qty"]), "unit": "Mixed" if g.get("mixed") else g["unit"]})
        nums.setdefault(rate, []).append([tv, cg, sg, ig, len(rows) - 1])
    # what the document itself says for each rate; a paisa of difference goes to that rate's largest row
    want = {}
    for t in res["tax_rows"]:
        part = {"C": 1, "S": 2, "I": 3}.get(t["label"][0])
        w = want.setdefault(D(t["rate"]) * (2 if part in (1, 2) else 1), {})
        w[0], w[part or 0] = D(t["taxable"]), D(t["amount"]) if part else D(t["taxable"])
    for rate, group in nums.items():
        big = max(group, key=lambda x: abs(x[0]))
        for i, total in want.get(rate, {}).items():
            big[i] += total - sum((x[i] for x in group), Decimal(0))
        for tv, cg, sg, ig, n in group:
            rows[n].update({"taxable": str(r2(tv)), "cgst": str(r2(cg)), "sgst": str(r2(sg)), "igst": str(r2(ig)), "tax": str(r2(cg + sg + ig))})
    return rows


# ------------------------------------------------------------------ checks before issuing a tax document
def issue_checks(doc, order=None, other_bills=(), entity=None):
    """errors block issuing; warnings are shown. other_bills: issued + draft invoices / RA bills of the order."""
    errors, warns = [], []
    cu = doc.get("customer") or {}
    if not (cu.get("name") or "").strip():
        errors.append("Customer name is missing.")
    if not (cu.get("address") or "").strip():
        errors.append("Customer address is missing (required on a tax invoice).")
    if not cu.get("state_code"):
        errors.append("Place of supply (state) is missing.")
    if cu.get("gstin"):
        g = calc.validate_gstin(cu["gstin"])
        if not g.get("ok"):
            errors.append("Customer GSTIN: " + g.get("message", "invalid"))
    else:
        warns.append("No customer GSTIN: this is billed as a supply to an unregistered person (B2C).")
    lines = [it for it in doc.get("items") or [] if it.get("type") != "section"]
    if not lines:
        errors.append("There are no lines to bill.")
    no_hsn = [i + 1 for i, it in enumerate(doc.get("items") or []) if it.get("type") != "section" and
              not (it.get("hsn") or "").strip()]
    if no_hsn:
        errors.append("HSN / SAC is missing on row(s) " + ", ".join(map(str, no_hsn[:12])) + ".")
    if any(D(it.get("qty")) <= 0 for it in lines) and doc.get("kind") != "ra_bill":
        errors.append("A line has zero quantity.")
    if any(D(it.get("qty")) < 0 or D(it.get("rate")) < 0 for it in lines):
        errors.append("A line has a quantity or rate below zero. Use a credit note for a reduction.")
    if any(D(a.get("amount")) < 0 for a in doc.get("advance_adjustments") or []):
        errors.append("The advance adjusted cannot be negative.")
    if doc.get("date") and doc["date"] > date.today().isoformat():
        warns.append("The document date is in the future.")
    adj = sum((D(a.get("amount")) for a in doc.get("advance_adjustments") or []), Decimal(0))
    if adj:
        g = D((doc.get("totals") or {}).get("grand_total")) if doc.get("kind") == "ra_bill" else D(calc.compute(doc)["grand_total"])      # worked out now: the totals on the draft may be older than its rows
        if adj > g:
            errors.append(f"Advance adjusted ({calc.fmt_inr(adj)}) is more than the invoice total "
                          f"({calc.fmt_inr(g)}): the net payable would be negative.")
    if entity and entity.get("einvoice") and doc.get("kind") != "ra_bill" and not doc.get("irn"):
        warns.append("E-invoicing applies to this company: generate the IRN on the e-invoice portal and paste the "
                     "IRN and signed QR here after issuing.")
    if order and doc.get("kind") in ("invoice", "ra_bill"):
        over = over_billing(doc, order, other_bills)
        for o in over:
            msg = (f"'{o['desc'][:60]}': billing {o['qty']} exceeds the unbilled balance of {o['left']} on order "
                   f"{order.get('doc_no')}.")
            (warns if doc.get("allow_excess") else errors).append(msg + ("" if doc.get("allow_excess") else
                                                                          " Select 'Allow billing above the order' "
                                                                          "if the customer agreed."))
    return {"errors": errors, "warnings": warns}


def _billed_parts(bills, exclude_id=None):
    """(so_line, part) -> quantity billed. part is None for a whole line, or 'supply' / 'inst' for the two rows an
    RA bill makes of a line that is priced for supply and installation separately (v2.17.2)."""
    out = {}
    for b in bills:
        if (exclude_id and b.get("id") == exclude_id) or b.get("status") == "Cancelled":
            continue
        k = b.get("kind")
        if k == "credit_note" and b.get("status") != "Issued":
            continue
        sign = Decimal(-1) if k == "credit_note" else Decimal(1)
        if k == "credit_note" and b.get("reason") not in QTY_REASONS:
            continue                                   # a rate difference does not change the quantity billed
        for it in b.get("items") or []:
            if it.get("so_line"):
                k = (it["so_line"], it.get("ra_part") or None)
                out[k] = out.get(k, Decimal(0)) + sign * D(it.get("qty"))
    return out


def billed_by_line(bills, exclude_id=None):
    """so_line -> quantity billed (invoices + RA bills, issued or draft) minus credit notes (issued).
    A line billed in two parts counts as billed only as far as BOTH parts are (supply 10 + installation 4 = 4)."""
    parts = _billed_parts(bills, exclude_id)
    out = {}
    for (line, part), q in parts.items():
        if part is None:
            out[line] = out.get(line, Decimal(0)) + q
    for line in {l for (l, p) in parts if p}:
        out[line] = out.get(line, Decimal(0)) + min(parts.get((line, "supply"), Decimal(0)), parts.get((line, "inst"), Decimal(0)))
    return out


def over_billing(doc, order, other_bills):
    parts = _billed_parts(other_bills, exclude_id=doc.get("id"))
    so_items = {it.get("line_id"): it for it in order.get("items") or [] if it.get("type") != "section"}
    out, seen = [], {}
    for it in doc.get("items") or []:
        s = so_items.get(it.get("so_line"))
        if not s:
            continue
        p, line = it.get("ra_part") or None, it["so_line"]
        got = lambda k: parts.get((line, k), Decimal(0)) + seen.get((line, k), Decimal(0))  # noqa: B023, E731 - used at once; the same line can be on this bill twice
        done = got(None) + (got(p) if p else max(got("supply"), got("inst")))
        seen[(line, p)] = seen.get((line, p), Decimal(0)) + D(it.get("qty"))
        left = D(s.get("qty")) - done
        if D(it.get("qty")) > left and D(it.get("qty")) > 0:
            out.append({"desc": _first(it), "qty": _n(D(it.get("qty"))), "left": _n(max(left, Decimal(0)))})
    return out


# ------------------------------------------------------------------ payments received
def receipt_balance(rc, invoices_adjusting=(), upto=""):
    """Unallocated part of a receipt = advance still available to adjust on invoices. `upto`: refunds after that day do not count."""
    used = sum((D(a.get("amount")) for a in rc.get("allocations") or []), Decimal(0))
    for inv in invoices_adjusting:
        if inv.get("status") == "Cancelled":
            continue
        for adj in inv.get("advance_adjustments") or []:
            if adj.get("receipt_id") == rc.get("id"):
                used += D(adj.get("amount"))
    return r2(D(rc.get("amount")) - used - REFUNDED(rc.get("id"), upto))


def REFUNDED(_receipt_id, _upto=""):                    # noqa: N802 - Apex puts its own function here: what was paid back to the customer from this advance
    return Decimal(0)


def RECOVERED(_receipt_id):                              # noqa: N802 - the same for what RA bills recovered from this mobilisation advance
    return Decimal(0)


def party_name_key(name):
    """a customer name for exact matching: case, spacing and punctuation do not count ("M/s. ABC & Co" = "m/s abc and co")"""
    from .masters import words
    return words(str(name or "").replace("&", " and "))


def same_party(a, b):
    """two customer records are the same customer (v5.2.3, in this order): the same customer master when both are
    linked to one; else the same GSTIN when both have one; else the same name, ignoring case, spacing and punctuation"""
    a, b = a or {}, b or {}
    ma, mb = str(a.get("master_id") or "").strip(), str(b.get("master_id") or "").strip()
    if ma and mb:
        return ma == mb
    ga, gb = (a.get("gstin") or "").strip().upper(), (b.get("gstin") or "").strip().upper()
    if ga and gb:
        return ga == gb
    na, nb = party_name_key(a.get("name")), party_name_key(b.get("name"))
    return bool(na) and na == nb


def _near_name(a, b):
    """names that look like the same company but are not matched (Pvt Ltd / Private Limited, a typo, an extra word)"""
    import difflib
    from .masters import customer_key
    ka, kb = customer_key(a), customer_key(b)
    if not ka or not kb:
        return False
    return ka == kb or difflib.SequenceMatcher(None, ka, kb).ratio() >= 0.85


def lookalike_advances(receipts, invoices, customer, exclude_inv=None):
    """v5.2.3: unused advances held under a customer that is NOT matched to this one but whose name is very close -
    shown as a warning, so an advance booked under a slightly different name is not missed (it is never offered)."""
    out = []
    name = (customer or {}).get("name") or ""
    if not name.strip():
        return out
    invs = [i for i in invoices if i.get("id") != exclude_inv]
    for rc in receipts:
        adv = rc.get("advance") or {}
        if rc.get("status") == "Cancelled" or not adv.get("type") or adv["type"] == "mobilisation":
            continue
        other = rc.get("customer") or {}
        if same_party(other, customer) or not _near_name(other.get("name"), name):
            continue
        bal = receipt_balance(rc, invs)
        if bal > 0:
            out.append({"receipt_id": rc["id"], "receipt_no": rc.get("doc_no") or "", "customer": other.get("name") or "",
                        "gstin": other.get("gstin") or "", "available": str(bal)})
    return out


def available_advances(receipts, invoices, customer_key=None, so_id=None, exclude_inv=None):
    """advances that can be adjusted on an invoice. customer_key: the invoice's customer (dict); when given, only that
    customer's advances. so_id: when given, an advance taken against another order is not offered."""
    out = []
    invs = [i for i in invoices if i.get("id") != exclude_inv]
    for rc in receipts:
        if rc.get("status") == "Cancelled" or not (rc.get("advance") or {}).get("type"):
            continue
        if rc["advance"]["type"] == "mobilisation":
            continue                    # a mobilisation advance is recovered through RA bills, not on invoices
        if so_id and rc.get("so_id") and rc["so_id"] != so_id:
            continue
        if customer_key is not None and not same_party(rc.get("customer"), customer_key):
            continue
        bal = receipt_balance(rc, invs)
        if bal > 0:
            out.append({"receipt_id": rc["id"], "receipt_no": rc.get("doc_no") or "", "date": rc.get("date") or "",
                        "so_no": rc.get("so_no") or "", "pi_no": (rc.get("advance") or {}).get("pi_no") or "",
                        "type": rc["advance"]["type"], "rv_no": rc.get("rv_no") or "", "available": str(bal)})
    return out


def receipt_voucher(rc, bills=(), upto=""):
    """GST on an advance received for services (goods advances carry no GST): the advance is tax-inclusive."""
    adv = rc.get("advance") or {}
    unalloc = receipt_balance(rc, bills, upto)
    return advance_gst(unalloc, adv, rc.get("tax_mode"))


def advance_gst(amount, adv, tax_mode=""):
    """The GST inside an advance: its part for services includes the tax. CGST and SGST are always equal, to the paisa. None when there is no tax."""
    svc = r2(D(amount) * D((adv or {}).get("service_pct")) / 100)
    rate = D(adv.get("gst_pct") if str(adv.get("gst_pct") or "").strip() else 18)
    if svc <= 0 or rate <= 0:
        return None
    if tax_mode == "INTER":
        c, i = Decimal(0), r2(svc * rate / (100 + rate))
    else:
        c, i = r2(svc * rate / (2 * (100 + rate))), Decimal(0)
    tax = 2 * c + i
    return {"advance": str(svc), "taxable": str(svc - tax), "tax": str(tax), "cgst": str(c), "sgst": str(c), "igst": str(i), "gst_pct": str(rate)}


def receivables(bills, receipts, today=None):
    """Per issued invoice / RA bill: amount due, received (incl. TDS), adjusted advance, credit notes, balance."""
    today = today or date.today().isoformat()
    paid, tds = {}, {}
    gone = {rc.get("id") for rc in receipts if rc.get("status") == "Cancelled"}       # an advance that was cancelled pays nothing
    for rc in receipts:
        if rc.get("status") == "Cancelled":
            continue
        for a in rc.get("allocations") or []:
            paid[a.get("doc_id")] = paid.get(a.get("doc_id"), Decimal(0)) + D(a.get("amount"))
            tds[a.get("doc_id")] = tds.get(a.get("doc_id"), Decimal(0)) + D(a.get("tds"))
    credit = {}
    for b in bills:
        if b.get("kind") == "credit_note" and b.get("status") == "Issued" and b.get("inv_id"):
            credit[b["inv_id"]] = credit.get(b["inv_id"], Decimal(0)) + D((b.get("totals") or {}).get("grand_total"))
    rows = []
    for b in bills:
        if b.get("kind") not in ("invoice", "ra_bill") or b.get("status") != "Issued":
            continue
        t = b.get("totals") or {}
        due_amt = D((b.get("abstract") or {}).get("net_payable")) if b.get("kind") == "ra_bill" else D(t.get("grand_total"))
        adj = sum((D(a.get("amount")) for a in b.get("advance_adjustments") or [] if a.get("receipt_id") not in gone), Decimal(0))
        got = paid.get(b["id"], Decimal(0)) + tds.get(b["id"], Decimal(0))
        bal = r2(due_amt - adj - got - credit.get(b["id"], Decimal(0)))
        dd = str(b.get("due_date") or "")[:10] or due_date(b.get("date"), b.get("pay_days") or 30)
        try:
            days = (date.fromisoformat(str(today)[:10]) - date.fromisoformat(dd)).days if dd else 0
        except ValueError:                  # a due date that is not a date: shown, not counted as overdue
            days = 0
        st = "Paid" if bal <= 0 else ("Overdue" if days > 0 else ("Partly paid" if got + adj + credit.get(b["id"], Decimal(0)) > 0 else "Unpaid"))
        bucket = "" if bal <= 0 or days <= 0 else ("1-30" if days <= 30 else "31-60" if days <= 60 else
                                                     "61-90" if days <= 90 else "90+")
        rows.append({"id": b["id"], "kind": b["kind"], "doc_no": b.get("doc_no"), "date": b.get("date"),
                     "customer": (b.get("customer") or {}).get("name") or "", "so_no": b.get("so_no") or "",
                     "amount": str(r2(due_amt)), "adjusted": str(r2(adj)), "received": str(r2(paid.get(b["id"], Decimal(0)))),
                     "tds": str(r2(tds.get(b["id"], Decimal(0)))), "tds_on_bill": str(r2(D((b.get("abstract") or {}).get("tds_it")) + D((b.get("abstract") or {}).get("tds_gst")))) if b.get("kind") == "ra_bill" else "0", "credited": str(r2(credit.get(b["id"], Decimal(0)))),
                     "balance": str(max(bal, Decimal(0))), "excess": str(max(-bal, Decimal(0))),   # received more than due
                     "due_date": dd, "days_overdue": max(days, 0),
                     "bucket": bucket, "pay_status": st})
    return rows


# ------------------------------------------------------------------ RA bills (running account bills)
def _order_factor(order):
    res = calc.compute(dict(order, tax_mode="INTRA"))
    sub, tax = D(res["subtotal"]), D(res["taxable"])
    return (tax / sub) if sub else Decimal(1)


def _unit_rate(value, qty, before=None):
    """The rate per unit at which the whole quantity comes to the value: two decimals, or as many more (up to eight) as that needs.
    An order that has RA bills at the rate in two decimals goes on with it, so that its bills agree with each other."""
    rate = r2(value / qty)
    if before == rate:
        return rate
    for places in range(3, 9):
        if r2(rate * qty) == r2(value):
            break
        rate = (value / qty).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return rate


def ra_lines(order, prev_bills):
    """Measurement lines for the next RA bill: BoQ qty, rate, quantity in earlier bills, this bill blank."""
    prev, last = {}, {}
    for b in prev_bills:
        if b.get("kind") == "ra_bill" and b.get("status") == "Issued":
            for it in b.get("items") or []:
                k = (it.get("so_line"), it.get("ra_part"))
                prev[k] = prev.get(k, Decimal(0)) + D(it.get("qty"))
                last[k] = D(it.get("rate"))
    f = _order_factor(order)
    out, pending = [], []
    for it in order.get("items") or []:
        if it.get("type") == "section":
            pending = _heads(pending, it)
            continue
        out.extend(pending)
        pending = []
        q = D(it.get("qty"))
        row = {"type": "item", "so_line": it.get("line_id"), "desc": it.get("desc", ""),
               "make": it.get("make", ""), "model": it.get("model", ""), "hsn": it.get("hsn", ""),
               "unit": it.get("unit", ""), "gst_pct": it.get("gst_pct", "18"), "boq_qty": _n(q), "qty": ""}
        lid = it.get("line_id")
        s_amt, i_amt = calc.line_split(it)
        if s_amt and i_amt and q:
            # priced for supply AND installation: two rows, so each is measured and billed as the work goes
            # (material is often supplied well before it is installed). The line's discount and the order's
            # overall discount are shared by both rows in proportion.
            k = line_net(it) / (s_amt + i_amt) * f
            for part, amt in (("supply", s_amt), ("inst", i_amt)):
                done = prev.get((lid, part), Decimal(0)) + prev.get((lid, None), Decimal(0))   # older whole-line bills count for both
                out.append(dict(row, line_id=new_line_id(), ra_part=part, rate=str(_unit_rate(amt * k, q, last.get((lid, part)))), prev_qty=_n(done)))
        else:
            rate = _unit_rate(line_net(it) * f, q, last.get((lid, None))) if q else Decimal(0)
            done = prev.get((lid, None), Decimal(0)) + min(prev.get((lid, "supply"), Decimal(0)), prev.get((lid, "inst"), Decimal(0)))
            out.append(dict(row, line_id=new_line_id(), rate=str(rate), prev_qty=_n(done)))
    return out


def wrong_pct(doc):
    """Why a deduction in per cent of an order or RA bill cannot be used, or "": one below zero would raise what the customer pays."""
    for k, label in (("retention_pct", "Retention"), ("mob_adv_pct", "Recovery of the mobilisation advance"), ("tds_it_pct", "TDS (income tax)"), ("tds_gst_pct", "TDS (GST)")):
        if not 0 <= D(doc.get(k)) <= 100:
            return f"{label} must be between 0% and 100%."
    return ""


def ra_abstract(ra, tax_mode, mob_received=Decimal(0), mob_recovered_before=Decimal(0),
                retention_held_before=Decimal(0), value_before=None):
    """A to I of the bill abstract. Amounts are strings (2 decimals)."""
    lines = [it for it in ra.get("items") or [] if it.get("type") != "section"]
    this = sum((r2(D(it.get("qty")) * D(it.get("rate"))) for it in lines), Decimal(0))
    cum = sum((r2((D(it.get("prev_qty")) + D(it.get("qty"))) * D(it.get("rate"))) for it in lines), Decimal(0))
    prev = cum - this if value_before is None else D(value_before)
    res = calc.compute({"items": [{"type": "item", "qty": it.get("qty") or "0", "rate": it.get("rate"),
                                   "gst_pct": it.get("gst_pct")} for it in lines], "tax_mode": tax_mode,
                        "gst_lines": ra.get("gst_lines"), "reverse_charge": ra.get("reverse_charge"), "round_off": False})
    gst = D(res["total_tax"])
    gross = this + gst
    gross_r = gross.quantize(Decimal(1), rounding=ROUND_HALF_UP, context=_CTX) if ra.get("round_off", True) else gross
    ret = r2(this * D(ra.get("retention_pct")) / 100)
    mob_due = r2(this * D(ra.get("mob_adv_pct")) / 100)
    outstanding = max(D(mob_received) - D(mob_recovered_before), Decimal(0))
    if ra.get("recovery_override") not in (None, ""):
        rec = r2(min(max(D(ra["recovery_override"]), Decimal(0)), outstanding))      # never below zero, nor more than is held
    else:
        rec = r2(min(mob_due, outstanding))         # never recover more than is still outstanding
    tds_it = r2(this * D(ra.get("tds_it_pct")) / 100)
    tds_gst = r2(this * D(ra.get("tds_gst_pct")) / 100)
    release = r2(D(retention_held_before)) if ra.get("final_bill") else Decimal(0)
    net = gross_r - ret - rec - tds_it - tds_gst + release
    over = [{"desc": _first(it), "cum": _n(D(it.get("prev_qty")) + D(it.get("qty"))), "boq": it.get("boq_qty")}
            for it in lines if D(it.get("prev_qty")) + D(it.get("qty")) > D(it.get("boq_qty"))]
    return {"value_to_date": str(r2(cum)), "value_previous": str(r2(prev)), "value_this": str(r2(this)),
            "tax_rows": res["tax_rows"], "gst": str(r2(gst)), "gross": str(r2(gross)),
            "round_off": str(r2(gross_r - gross)), "gross_rounded": str(r2(gross_r)),
            "retention": str(ret), "recovery": str(rec), "recovery_due": str(mob_due),
            "advance_outstanding": str(r2(outstanding)), "tds_it": str(tds_it), "tds_gst": str(tds_gst),
            "retention_release": str(release), "net_payable": str(r2(net)),
            "retention_held_to_date": str(r2(D(retention_held_before) + ret - release)),
            "certified_diff": str(r2(D(ra.get("certified_amount")) - this)) if ra.get("certified_amount") else "",
            "over_boq": over, "words": calc.amount_in_words(r2(net))}


def _retention_credited(ras, bills, receipts):
    """A credit note above the balance of its bill comes off the retention of that bill, as in the accounts, so that part is not claimed again.
    What a final bill claimed already is not taken off a second time: it notes how much was credited when it was made."""
    kept = {b["id"]: D((b.get("abstract") or {}).get("retention")) for b in ras}
    notes = [b for b in bills if b.get("kind") == "credit_note" and b.get("status") == "Issued" and b.get("inv_id") in kept]
    if not notes or not any(kept.values()):
        return Decimal(0)
    given = {r["id"]: min(D(r["excess"]), kept[r["id"]]) for r in receivables([*ras, *notes], receipts) if D(r["credited"]) > 0}
    final = max((n for n, b in enumerate(ras) if D((b.get("abstract") or {}).get("retention_release")) > 0), default=-1)
    before = sum((given.get(b["id"], Decimal(0)) for b in ras[:max(final, 0)]), Decimal(0))
    if final >= 0:
        before = min(before, D(ras[final]["abstract"].get("retention_credited")))
    return before + sum((given.get(b["id"], Decimal(0)) for b in ras[max(final, 0):]), Decimal(0))      # a final bill keeps retention of its own


def ra_ledgers(order_id, bills, receipts):
    """Retention held and mobilisation advance for one order, from issued RA bills and receipts."""
    ras = sorted([b for b in bills if b.get("kind") == "ra_bill" and b.get("so_id") == order_id and
                  b.get("status") == "Issued"], key=lambda b: (int(D(b.get("bill_seq"))), str(b.get("date") or "")))
    held = recovered = value = Decimal(0)
    for b in ras:
        a = b.get("abstract") or {}
        held += D(a.get("retention")) - D(a.get("retention_release"))
        recovered += D(a.get("recovery"))
        value += D(a.get("value_this"))
    credited = _retention_credited(ras, bills, receipts)
    if held > 0:
        held = max(held - credited, Decimal(0))
    mob = sum((receipt_balance(r)
               for r in receipts if r.get("so_id") == order_id and r.get("status") != "Cancelled" and
               (r.get("advance") or {}).get("type") == "mobilisation"), Decimal(0))
    return {"bills": len(ras), "retention_held": str(r2(held)), "retention_credited": str(r2(credited)), "advance_received": str(r2(mob)),
            "advance_recovered": str(r2(recovered)), "value_billed": str(r2(value)),
            "next_seq": (max([int(D(b.get("bill_seq"))) for b in ras], default=0) + 1)}


def pi_received(pi_id, receipts):
    return r2(sum((D(r.get("amount")) - REFUNDED(r.get("id")) for r in receipts if r.get("status") != "Cancelled" and
                   (r.get("advance") or {}).get("pi_id") == pi_id), Decimal(0)))


def advance_payable(pi, grand_total):
    v = D(pi.get("adv_value"))
    if pi.get("adv_mode") == "amount":
        return r2(min(v, D(grand_total)))
    return r2(D(grand_total) * v / 100)
