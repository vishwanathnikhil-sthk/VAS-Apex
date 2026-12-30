"""
Purchase: vendor quotations and vendor purchase orders (pure functions, no file access).

Process
  Sales order line  ->  vendor quotations (recorded, compared, one vendor awarded per line)
                    ->  vendor PO (from a quotation, from the comparison, or straight from order lines)
Every purchase line keeps `so_line` (the sales order line it buys for), so the order always shows
ordered / bought / to be purchased, and the PO is checked for margin and over-ordering before it is issued.
"""
import copy
import re
from datetime import date
from decimal import Decimal

from core.orders import D, r2, line_net, _n, _first, new_line_id
from core import calc, defaults

VQ_STATUSES = ["Received", "Under review", "Selected", "Rejected"]
PO_STATUSES = ["Draft", "Issued", "Accepted", "Partly delivered", "Delivered", "Closed", "Cancelled"]
PO_OPEN = {"Draft", "Issued", "Accepted", "Partly delivered"}

PO_TERMS = [
    "Prices: Firm and fixed till completion of supply, inclusive of packing and forwarding. GST extra as shown.",
    "Delivery: By the date shown in this order, to the delivery address shown. Part deliveries only with "
    "our written approval.",
    "Late delivery: 0.5% of the order value per week of delay, limited to 5% of the order value.",
    "Payment: 30 days from receipt of material and a correct tax invoice.",
    "Documents with each delivery: tax invoice, delivery challan, packing list, test certificates and warranty card.",
    "Quality: Material must be new, of the make and model ordered, and is subject to inspection at site. "
    "Rejected material will be returned at the vendor's cost.",
    "Warranty: Manufacturer's standard warranty from the date of commissioning, passed on back-to-back.",
    "Please quote our PO number on your invoice, delivery challan and all correspondence, and return a signed "
    "copy of this PO as acceptance within 3 days.",
]

# A work order is a vendor PO for work done by a subcontractor. The kind of work decides its account head (apex/bridge.py); "" is a PO for material.
WORK_TYPES = ["Labour With Material", "Labour Only", "Installation And Testing"]
WO_TERMS = [
    "Scope: The work shall be carried out as per the approved drawings, the specification and the instructions of our project manager.",
    "Measurement: Payment is for work measured jointly at site and accepted by us. Rates are fixed till completion of the work.",
    "RA bills: Submit each running account bill with the signed measurement. Tax is deducted at source as per law.",
    "Retention: The retention shown is held from each bill and released after completion and the defect liability period.",
    "Labour: The subcontractor is responsible for wages, PF, ESI, insurance and safety of its workers, and shall give proof when asked.",
    "Quality: Defective work shall be corrected by the subcontractor at its own cost.",
    "Delay: 0.5% of the order value per week of delay, limited to 5% of the order value.",
    "The work shall not be given to another party without our written approval.",
]


def is_work(po):
    return bool((po or {}).get("work_type"))


def clean_work(po):
    """The two fields of a work order. A PO for material has neither."""
    kind = str(po.get("work_type") or "").strip()
    typed = str(po.get("retention_pct") or "").strip().removesuffix("%").strip()
    pct = D(typed)
    if kind and kind not in WORK_TYPES:
        return "Select the type of work from the list."
    if kind and typed and not re.fullmatch(r"-?\d+(\.\d*)?|\.\d+", typed):
        return "Retention must be a number, such as 5."
    if kind and not 0 <= pct <= 20:
        return "Retention must be between 0% and 20%."
    if kind:
        po.update(work_type=kind, retention_pct=_n(pct))
    else:
        po.pop("work_type", None)
        po.pop("retention_pct", None)
    return ""


PARTY_KEYS = ("name", "contact", "phone", "email", "address", "gstin", "state_code")


def blank_party():
    return {k: "" for k in PARTY_KEYS}


def _common(entity, app):
    return {
        "id": None, "doc_no": "", "entity_id": entity.get("id"), "date": date.today().isoformat(),
        "vendor": blank_party(), "so_id": "", "so_no": "", "subject": "",
        "items": [], **defaults.column_layout(app),
        "overall_discount_type": "none", "overall_discount_value": "", "round_off": app.get("round_off", True),
        "tax_mode_override": "auto", "rupee_in_cells": False, "col_widths_mm": {}, "col_font_pt": {},
        "font_sizes": {}, "paper": "A4", "orientation": "auto", "notes": "", "attachments": [], "version": 0,
    }


def blank_vq(entity, app):
    d = _common(entity, app)
    d.update({"kind": "vendor_quote", "status": "Received", "vendor_ref_no": "", "vendor_ref_date": "",
              "valid_until": "", "payment_terms": "", "delivery_period": "", "freight": "", "warranty": "",
              "terms": []})
    return d


def blank_po(entity, app):
    d = _common(entity, app)
    d.update({"kind": "vendor_po", "status": "Draft", "vq_id": "", "vq_no": "", "vendor_ref_no": "",
              "vendor_ref_date": "", "deliver_to": "", "deliver_state": entity.get("state_code", ""),
              "delivery_date": "", "delivery_terms": "", "payment_terms": "30 days from receipt of material and "
              "a correct tax invoice", "penalty": "0.5% of order value per week of delay, max 5%",
              "acceptance_date": "", "amendment": 0, "amendment_history": [], "terms": list(PO_TERMS)})
    return d


def _so_item(it, qty):
    o = copy.deepcopy(it)
    o["so_line"] = it.get("line_id")
    o["line_id"] = new_line_id()
    o["qty"] = _n(qty)
    o["sell_rate"] = str(r2(D(it.get("rate"))))      # kept for the margin check, never printed
    o["rate"] = ""
    o.pop("inst_rate", None)                          # installation is our own service: never on a vendor PO
    o.pop("disc_pct", None)
    o.pop("disc_amt", None)
    o.pop("quote_line", None)
    o.pop("hsn_suggested", None)
    return o


def from_order(doc, order, picks):
    """picks: [{line_id, qty}] - copy those sales order lines (sections kept) into a vendor document."""
    want = {p["line_id"]: D(p.get("qty")) for p in picks if D(p.get("qty")) > 0}
    from core.billing import _heads
    items, pending = [], []
    for it in order.get("items") or []:
        if it.get("type") == "section":
            pending = _heads(pending, it)                    # a sub-section keeps the section above it
            continue
        if it.get("line_id") in want:
            items += pending
            pending = []
            items.append(_so_item(it, want[it["line_id"]]))
    doc["items"] = items
    doc["so_id"] = order.get("id") or ""
    doc["so_no"] = order.get("doc_no") or ""
    doc["sline"] = order.get("sline") or ""
    doc["entity_id"] = order.get("entity_id") or doc.get("entity_id")
    doc["subject"] = order.get("subject") or ""
    if doc.get("kind") == "vendor_po":
        doc["deliver_to"] = order.get("site_address") or (order.get("customer") or {}).get("address") or ""
        doc["deliver_state"] = (order.get("customer") or {}).get("state_code") or doc.get("deliver_state")
        doc["delivery_date"] = order.get("delivery_date") or ""
    return doc


def work_from_order(doc, order, others):
    """A work order with the work of a sales order that no work order covers yet: its service lines, and the installation of its supply lines. Rates are left to enter.
    Installation is kept apart (`for_line`, not `so_line`), so that it is not counted as material bought."""
    given = {}
    for p in others:
        if is_work(p) and p.get("status") != "Cancelled":
            for it in p.get("items") or []:
                k = it.get("so_line") or it.get("for_line")
                given[k] = given.get(k, Decimal(0)) + D(it.get("qty"))
    work = {}
    for it in order.get("items") or []:
        if it.get("type") != "section" and (str(it.get("hsn") or "").startswith("99") or calc.line_split(it)[1]):
            work[it.get("line_id")] = D(it.get("qty")) - given.get(it.get("line_id"), Decimal(0))
    doc = from_order(doc, order, [{"line_id": k, "qty": q} for k, q in work.items() if q > 0])
    for it in doc["items"]:
        if it.get("type") != "section" and not str(it.get("hsn") or "").startswith("99"):
            it["for_line"] = it.pop("so_line")
            it["hsn"] = "995478" if doc.get("sline") == "in" else "998739"
            it["desc"] = f"Installation of {_first(it)}"
            it.pop("sell_rate", None)
    return doc


def po_from_vq(po, vq, line_ids=None):
    """A vendor PO from (some lines of) a vendor quotation: vendor, rates and terms come across."""
    po["vendor"] = copy.deepcopy(vq.get("vendor") or blank_party())
    po["vq_id"] = vq.get("id") or ""
    po["vq_no"] = vq.get("doc_no") or ""
    po["vendor_ref_no"] = vq.get("vendor_ref_no") or ""
    po["vendor_ref_date"] = vq.get("vendor_ref_date") or ""
    po["so_id"] = vq.get("so_id") or po.get("so_id") or ""
    po["so_no"] = vq.get("so_no") or po.get("so_no") or ""
    po["entity_id"] = vq.get("entity_id") or po.get("entity_id")
    po["sline"] = vq.get("sline") or po.get("sline") or ""
    po["subject"] = vq.get("subject") or po.get("subject") or ""
    if vq.get("payment_terms"):
        po["payment_terms"] = vq["payment_terms"]
    if vq.get("delivery_period"):
        po["delivery_terms"] = vq["delivery_period"]
    for k in ("extra_headers", "columns", "col_titles"):
        if vq.get(k):
            po[k] = copy.deepcopy(vq[k])
    keep = set(line_ids) if line_ids else None
    items, pending = [], []
    for it in vq.get("items") or []:
        if it.get("type") == "section":
            sub = str(it.get("level") or "1") != "1"
            pending = [*(h for h in pending if sub and str(h.get("level") or "1") == "1"), copy.deepcopy(it)]      # a sub-heading comes with the heading it is under
            continue
        if keep is not None and it.get("line_id") not in keep:
            continue
        items += pending
        pending = []
        n = copy.deepcopy(it)
        n["vq_line"] = it.get("line_id")
        n["line_id"] = new_line_id()
        items.append(n)
    po["items"] = items
    return po


from core.num import ensure_line_ids     # noqa: E402,F401


# ------------------------------------------------------------------ comparison of vendor quotations
def _key(it):
    if it.get("so_line"):
        return "so:" + it["so_line"]
    mm = re.sub(r"[^a-z0-9]+", "", f"{it.get('make', '')}{it.get('model', '')}".lower())
    if it.get("model") and mm:
        return "mm:" + mm
    return "d:" + re.sub(r"[^a-z0-9]+", " ", _first(it).lower()).strip()


def _order_factor(order):
    """what is left of each rupee after the discount on the whole order"""
    res = calc.compute(dict(order, tax_mode="INTRA"))
    return D(res["taxable"]) / D(res["subtotal"]) if D(res["subtotal"]) else Decimal(1)


def sell_rate_of(s, it, factor):
    """What the customer pays for one of what is being bought: the supply alone, unless the vendor also installs, or only installs."""
    q = D(s.get("qty"))
    if not q:
        return Decimal(0)
    sup, inst = calc.line_split(s)
    part = Decimal(1)
    if inst and sup + inst and not D((it or {}).get("inst_rate")):
        part = (inst if str((it or {}).get("hsn") or "").startswith("99") else sup) / (sup + inst)
    return line_net(s) * part * factor / q


def compare(vqs, order=None):
    """Rows = items, columns = vendor quotations; the lowest net rate per row is L1 (the default award)."""
    sell, factor = {}, _order_factor(order) if order else Decimal(1)
    if order:
        for it in order.get("items") or []:
            if it.get("type") != "section" and it.get("line_id"):
                sell["so:" + it["line_id"]] = it
    rows, index = [], {}
    for v_i, vq in enumerate(vqs):
        for it in vq.get("items") or []:
            if it.get("type") == "section":
                continue
            k = base = _key(it)
            n = 1
            while k in index and rows[index[k]]["offers"][v_i]:      # the same item twice in one quotation: each is compared by itself
                n += 1
                k = f"{base}#{n}"
            if k not in index:
                index[k] = len(rows)
                so_it = sell.get(base)
                rows.append({"key": k, "desc": _first(it), "make": it.get("make", ""), "model": it.get("model", ""),
                             "unit": it.get("unit", ""), "qty": _n(D(it.get("qty"))), "so_line": it.get("so_line", ""),
                             "sell_rate": str(r2(sell_rate_of(so_it, it, factor))) if so_it and D(so_it.get("qty"))
                             else (it.get("sell_rate") or ""),
                             "offers": [None] * len(vqs)})
            q = D(it.get("qty"))
            net_rate = (line_net(it) / q) if q else D(it.get("rate"))
            rows[index[k]]["offers"][v_i] = {"rate": str(r2(net_rate)), "amount": str(line_net(it)),
                                             "line_id": it.get("line_id"), "make": it.get("make", ""),
                                             "model": it.get("model", ""), "gst_pct": str(D(it.get("gst_pct")))}
    totals = [Decimal(0)] * len(vqs)
    for r in rows:
        priced = [(D(o["rate"]), i) for i, o in enumerate(r["offers"]) if o and D(o["rate"]) > 0]
        r["l1"] = min(priced)[1] if priced else None
        r["award"] = r["l1"]
        for i, o in enumerate(r["offers"]):
            if o:
                totals[i] += D(o["amount"])
        if r["sell_rate"] and r["l1"] is not None:
            sr, br = D(r["sell_rate"]), D(r["offers"][r["l1"]]["rate"])
            r["l1_margin_pct"] = str(r2((sr - br) / sr * 100)) if sr else ""
        else:
            r["l1_margin_pct"] = ""
    cols = [{"id": v.get("id"), "doc_no": v.get("doc_no") or "", "vendor": (v.get("vendor") or {}).get("name") or "",
             "vendor_ref_no": v.get("vendor_ref_no") or "", "valid_until": v.get("valid_until") or "",
             "payment_terms": v.get("payment_terms") or "", "delivery_period": v.get("delivery_period") or "",
             "freight": v.get("freight") or "", "warranty": v.get("warranty") or "",
             "taxable": str(r2(totals[i])),
             "lines_quoted": sum(1 for r in rows if r["offers"][i])} for i, v in enumerate(vqs)]
    return {"rows": rows, "cols": cols, "lines": len(rows)}


def awarded_pos(vqs, awards):
    """awards: {row_key: column index} -> {vq index: [vq line ids]} (one PO per awarded vendor quotation)."""
    out = {}
    cmp_ = compare(vqs)
    by_key = {r["key"]: r for r in cmp_["rows"]}
    for k, col in awards.items():
        r = by_key.get(k)
        if r is None or col is None:
            continue
        if not re.fullmatch(r"\d{1,3}", str(col)):
            continue
        col = int(col)
        o = r["offers"][col] if 0 <= col < len(r["offers"]) else None
        if o:
            out.setdefault(col, []).append(o["line_id"])
    return out


# ------------------------------------------------------------------ checks before a PO is issued
def po_checks(po, order=None, other_pos=(), min_margin_pct=10):
    """Warnings (never blocking): buying below the minimum margin, buying more than the order still needs,
    an expired vendor quotation, missing vendor GSTIN."""
    warns, lines = [], {}
    if not (po.get("vendor") or {}).get("name"):
        warns.append({"level": "error", "party": True, "msg": "Vendor name is missing."})
    if not (po.get("vendor") or {}).get("gstin"):
        warns.append({"level": "warn", "party": True, "msg": "Vendor GSTIN is empty: input tax credit needs the vendor's GSTIN "
                                              "on their invoice."})
    if order:
        so_items = {it.get("line_id"): it for it in order.get("items") or [] if it.get("type") != "section"}
        bought, factor = {}, _order_factor(order)
        for p in other_pos:
            if p.get("id") == po.get("id") or p.get("status") == "Cancelled":
                continue
            for it in p.get("items") or []:
                if it.get("so_line"):
                    bought[it["so_line"]] = bought.get(it["so_line"], Decimal(0)) + D(it.get("qty"))
        for i, it in enumerate(po.get("items") or []):
            if it.get("type") == "section" or not it.get("so_line"):
                continue
            s = so_items.get(it["so_line"])
            if not s:
                continue
            q, bq = D(it.get("qty")), D(it.get("rate"))
            sell_rate = sell_rate_of(s, it, factor)
            buy_rate = (line_net(it) / q) if q else bq
            margin = ((sell_rate - buy_rate) / sell_rate * 100) if sell_rate else None
            left = D(s.get("qty")) - bought.get(it["so_line"], Decimal(0))
            bought[it["so_line"]] = bought.get(it["so_line"], Decimal(0)) + q      # the same line can be on this PO twice
            lines[i] = {"sell_rate": str(r2(sell_rate)), "margin_pct": str(r2(margin)) if margin is not None else "",
                        "to_buy": _n(left)}
            if margin is not None and buy_rate > 0 and margin < Decimal(str(min_margin_pct)):
                warns.append({"level": "warn", "row": i, "code": "low_margin", "field": "rate",      # a PO at a loss is saved all the same; the approval looks at the code
                              "msg": f"'{_first(it)[:60]}': margin {r2(margin)}% (cost {r2(buy_rate)}, selling price "
                                     f"{r2(sell_rate)}) is below the {min_margin_pct}% minimum."})
            if q > left:
                warns.append({"level": "warn", "row": i, "field": "qty",
                              "msg": f"'{_first(it)[:60]}': ordering {_n(q)} but the sales order needs only "
                                     f"{_n(left)} more."})
    return {"warnings": warns, "lines": lines}


def amend(po, user=""):
    o = copy.deepcopy(po)
    snap = {k: copy.deepcopy(po.get(k)) for k in ("items", "delivery_date", "payment_terms", "vendor_ref_no")}
    snap.update({"amendment": po.get("amendment", 0), "doc_no": po.get("doc_no"), "saved_at": po.get("updated_at"),
                 "by": user, "totals": po.get("totals") or {}, "status": po.get("status")})
    o.setdefault("amendment_history", []).append(snap)
    o["amendment"] = int(po.get("amendment") or 0) + 1
    o["amended_on"] = date.today().isoformat()
    o["status"] = "Draft"
    o["acceptance_date"] = ""
    return o


def vq_display_status(vq, today=None):
    today = today or date.today().isoformat()
    st = vq.get("status") or "Received"
    if st in ("Received", "Under review") and vq.get("valid_until") and vq["valid_until"] < today:
        return "Expired"
    return st


def po_tax_mode(po, entity_state):
    """Vendor (supplier) state vs place of supply. When a vendor delivers to a site on our order, the supply is to us, so the place of supply is
    our state, wherever the site is (IGST Act, section 10(1)(b)). bill_to_state is for the rare order billed to us in another state."""
    v = po.get("vendor") or {}
    two = lambda x: str(x or "").strip()[:2].zfill(2) if str(x or "").strip() else ""  # noqa: E731 - "9", " 09" and "09" are one state
    return calc.tax_type(two(po.get("bill_to_state") or entity_state), two(v.get("gstin")) or two(v.get("state_code")))
