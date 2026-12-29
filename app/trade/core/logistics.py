"""
Logistics (v4.0): delivery challans (material sent to the customer) and goods received notes (material received
from a vendor against our PO). Pure functions, no file access.

Delivery challan (DC)
  Raised from a sales order. Each line keeps `so_line`, so the order shows ordered / delivered / to deliver,
  and a DC never sends more than is left on the order line. Status: Draft -> Issued (sent) -> Delivered
  (signed for by the customer), or Cancelled. Only Issued and Delivered challans count as delivered.
  Purpose: supply (the invoice follows), returnable (demo / loan / repair, comes back), or job work.

Goods received note (GRN)
  Raised against a vendor PO. Each line keeps `po_line` (and the PO line's `so_line`), so the PO shows ordered /
  received / pending. Recording a GRN moves the PO to "Partly delivered" or "Delivered" by itself, which is what the
  vendor-bill three-way match reads. Status: Draft -> Recorded, or Cancelled.
"""
from datetime import date
from decimal import Decimal

from core.orders import D, r2, line_net, _n, _first, QTY_NOTES, whole

DC_STATUSES = ["Draft", "Issued", "Delivered", "Cancelled"]
DC_COUNTED = {"Issued", "Delivered"}
DC_PURPOSES = ["Supply", "Returnable", "Job work", "Sample / demo"]
GRN_STATUSES = ["Draft", "Recorded", "Cancelled"]
PARTY_KEYS = ("name", "contact", "phone", "email", "address", "gstin", "state_code")


def _serials(v):                     # v4.4: one serial number per unit, typed or scanned
    from core.v44 import parse_serials
    return parse_serials(v)


def _party(p):
    p = p if isinstance(p, dict) else {}
    return {k: str(p.get(k) or "") for k in PARTY_KEYS}


# ------------------------------------------------------------------ delivery challans
def delivered_by_line(dcs, exclude_id=None):
    """so_line -> quantity on Issued / Delivered challans."""
    out = {}
    for d in dcs or []:
        if (exclude_id and d.get("id") == exclude_id) or d.get("status") not in DC_COUNTED:
            continue
        for it in d.get("items") or []:
            if it.get("so_line"):
                out[it["so_line"]] = out.get(it["so_line"], Decimal(0)) + D(it.get("qty"))
    return out


def blank_dc(entity):
    return {"id": None, "kind": "delivery_challan", "doc_no": "", "status": "Draft",
            "entity_id": entity.get("id"), "date": date.today().isoformat(),
            "so_id": "", "so_no": "", "cust_po_no": "", "customer": _party({}), "ship_to": "",
            "purpose": "Supply", "vehicle_no": "", "transporter": "", "lr_no": "", "eway_bill": "",
            "contact_person": "", "contact_phone": "", "received_by": "", "received_on": "",
            "notes": "", "items": [], "version": 0}


def dc_from_order(order, entity, other_dcs=()):
    """A new challan with every line of the order still to be delivered (quantity = what is left)."""
    d = blank_dc(entity)
    d.update({"so_id": order.get("id") or "", "so_no": order.get("doc_no") or "",
              "cust_po_no": order.get("cust_po_no") or "", "customer": _party(order.get("customer")),
              "ship_to": order.get("site_address") or (order.get("customer") or {}).get("address") or "",
              "entity_id": order.get("entity_id") or entity.get("id")})
    d["items"] = order_lines_for_dc(order, other_dcs)["rows"]
    d["items"] = [r if r["type"] == "section" else dict(r, qty=r["left"]) for r in d["items"]
                  if r["type"] == "section" or D(r["left"]) > 0]
    # drop sections left with no line under them
    out, pending = [], None
    for r in d["items"]:
        if r["type"] == "section":
            pending = r
            continue
        if pending:
            out.append(pending)
            pending = None
        out.append(r)
    d["items"] = out
    return d


def order_lines_for_dc(order, dcs, exclude_id=None):
    """Every order line with ordered / already delivered / left."""
    done = delivered_by_line(dcs, exclude_id)
    rows = []
    for it in order.get("items") or []:
        if it.get("type") == "section":
            rows.append({"type": "section", "desc": it.get("desc", "")})
            continue
        q = D(it.get("qty"))
        dl = done.get(it.get("line_id"), Decimal(0))
        rate = (line_net(it) / q) if q else Decimal(0)
        rows.append({"type": "item", "so_line": it.get("line_id"), "desc": _first(it), "make": it.get("make", ""),
                     "model": it.get("model", ""), "hsn": it.get("hsn", ""), "unit": it.get("unit", "") or "Nos",
                     "ordered": _n(q), "delivered": _n(dl), "left": _n(max(q - dl, Decimal(0))),
                     "rate": str(r2(rate)), "qty": "0"})
    return {"rows": rows}


def clean_dc(d):
    """Tidy a challan before it is saved: numbers as text, value per line from the order rate."""
    d["purpose"] = d.get("purpose") if d.get("purpose") in DC_PURPOSES else "Supply"
    d["customer"] = _party(d.get("customer"))
    items, total = [], Decimal(0)
    for it in d.get("items") or []:
        if not isinstance(it, dict):
            continue
        if it.get("type") == "section":
            items.append({"type": "section", "desc": str(it.get("desc") or "")})
            continue
        q = max(D(it.get("qty")), Decimal(0))
        val = r2(q * D(it.get("rate")))
        total += val
        items.append({"type": "item", "so_line": str(it.get("so_line") or ""), "desc": str(it.get("desc") or ""),
                      "make": str(it.get("make") or ""), "model": str(it.get("model") or ""),
                      "hsn": str(it.get("hsn") or ""), "unit": str(it.get("unit") or "Nos"), "qty": _n(q),
                      "rate": str(r2(D(it.get("rate")))), "value": str(val),
                      "ordered": str(it.get("ordered") or ""), "remarks": str(it.get("remarks") or ""),
                      "serials": _serials(it.get("serials"))})
    d["items"] = items
    d["total_value"] = str(r2(total))
    d["total_qty"] = _n(sum((D(i.get("qty")) for i in items if i["type"] == "item"), Decimal(0)))
    return d


def dc_checks(d, order, other_dcs):
    """Problems that stop a challan being issued (empty, more than is left on the order)."""
    issues = []
    lines = [i for i in d.get("items") or [] if i.get("type") == "item" and D(i.get("qty")) > 0]
    if not lines:
        issues.append("Enter a quantity on at least one line.")
    if not str((d.get("customer") or {}).get("name") or "").strip():
        issues.append("The customer name is missing.")
    if order:
        done = delivered_by_line(other_dcs, exclude_id=d.get("id"))              # with what this challan already has of the same line
        ordered = {it.get("line_id"): D(it.get("qty")) for it in order.get("items") or [] if it.get("type") != "section"}
        for it in lines:
            sl = it.get("so_line")
            if sl and sl in ordered:
                left = ordered[sl] - done.get(sl, Decimal(0))
                if D(it.get("qty")) > left:
                    issues.append(f"'{it.get('desc', '')[:40]}': {it.get('qty')} is more than the {_n(max(left, Decimal(0)))} "
                                  f"pending delivery on {order.get('doc_no') or 'the order'}.")
                done[sl] = done.get(sl, Decimal(0)) + D(it.get("qty"))
    return issues


# ------------------------------------------------------------------ goods received notes
def received_by_line(grns, exclude_id=None):
    """po_line -> quantity on Recorded GRNs."""
    out = {}
    for g in grns or []:
        if (exclude_id and g.get("id") == exclude_id) or g.get("status") != "Recorded":
            continue
        for it in g.get("items") or []:
            if it.get("po_line"):
                out[it["po_line"]] = out.get(it["po_line"], Decimal(0)) + D(it.get("qty"))
    return out


def po_lines_for_grn(po, grns, exclude_id=None):
    done = received_by_line(grns, exclude_id)
    rows = []
    for it in po.get("items") or []:
        if it.get("type") == "section":
            rows.append({"type": "section", "desc": it.get("desc", "")})
            continue
        q = D(it.get("qty"))
        rc = done.get(it.get("line_id"), Decimal(0))
        rows.append({"type": "item", "po_line": it.get("line_id"), "so_line": it.get("so_line") or "",
                     "desc": _first(it), "make": it.get("make", ""), "model": it.get("model", ""),
                     "unit": it.get("unit", "") or "Nos", "ordered": _n(q), "received": _n(rc),
                     "left": _n(max(q - rc, Decimal(0))), "qty": "0", "rejected": "0", "remarks": "",
                     **({"for_line": it.get("so_line") or it.get("for_line") or "", "location": ""} if po.get("work_type") else {})})
    return {"rows": rows}


def blank_grn(entity):
    return {"id": None, "kind": "goods_receipt", "doc_no": "", "status": "Draft", "entity_id": entity.get("id"),
            "date": date.today().isoformat(), "po_id": "", "po_no": "", "so_id": "", "so_no": "",
            "vendor": _party({}), "vendor_dc_no": "", "vendor_invoice_no": "", "received_at": "",
            "received_by": "", "notes": "", "items": [], "version": 0}


def grn_from_po(po, entity, grns=()):
    g = blank_grn(entity)
    g.update({"po_id": po.get("id") or "", "po_no": po.get("doc_no") or "", "so_id": po.get("so_id") or "",
              "so_no": po.get("so_no") or "", "vendor": _party(po.get("vendor")),
              "work": bool(po.get("work_type")), "received_at": po.get("deliver_to") or "", "entity_id": po.get("entity_id") or entity.get("id")})
    rows = po_lines_for_grn(po, grns)["rows"]
    g["items"] = [dict(r, qty=r["left"]) for r in rows if r["type"] == "item" and D(r["left"]) > 0]
    return g


def clean_grn(g):
    g["vendor"] = _party(g.get("vendor"))
    items = []
    for it in g.get("items") or []:
        if not isinstance(it, dict) or it.get("type") == "section":
            continue
        items.append({"type": "item", "po_line": str(it.get("po_line") or ""), "so_line": str(it.get("so_line") or ""),
                      "desc": str(it.get("desc") or ""), "make": str(it.get("make") or ""),
                      "model": str(it.get("model") or ""), "unit": str(it.get("unit") or "Nos"),
                      "ordered": str(it.get("ordered") or ""), "qty": _n(max(D(it.get("qty")), Decimal(0))),
                      "rejected": _n(max(D(it.get("rejected")), Decimal(0))), "remarks": str(it.get("remarks") or ""),
                      "serials": _serials(it.get("serials")),
                      **({k: str(it.get(k) or "")[:500] for k in ("for_line", "location")} if g.get("work") else {})})
    g["items"] = items
    g["total_qty"] = _n(sum((D(i["qty"]) for i in items), Decimal(0)))
    return g


def grn_checks(g, po, other_grns):
    issues = []
    lines = [i for i in g.get("items") or [] if D(i.get("qty")) > 0 or D(i.get("rejected")) > 0]
    if not lines:
        issues.append("Enter a received quantity on at least one line.")
    if po:
        if po.get("status") in ("Draft", "Cancelled", "Closed", None, ""):
            issues.append(f"PO {po.get('doc_no') or ''} is {po.get('status')}: material can only be received on an issued PO.")
        done = received_by_line(other_grns, exclude_id=g.get("id"))
        ordered = {it.get("line_id"): D(it.get("qty")) for it in po.get("items") or [] if it.get("type") != "section"}
        for it in lines:
            pl = it.get("po_line")
            if pl in ordered and D(it.get("qty")) > ordered[pl] - done.get(pl, Decimal(0)):
                left = max(ordered[pl] - done.get(pl, Decimal(0)), Decimal(0))
                issues.append(f"'{it.get('desc', '')[:40]}': {it.get('qty')} is more than the {_n(left)} pending on the PO.")
            if pl in ordered:
                done[pl] = done.get(pl, Decimal(0)) + D(it.get("qty"))
    return issues


def po_delivery_status(po, grns):
    """The PO status the recorded GRNs say it should have (None = leave as it is)."""
    if po.get("status") not in ("Issued", "Accepted", "Partly delivered", "Delivered"):
        return None
    done = received_by_line(grns)
    lines = [it for it in po.get("items") or [] if it.get("type") != "section" and D(it.get("qty")) > 0]
    if not lines:
        return None
    got = [done.get(it.get("line_id"), Decimal(0)) for it in lines]
    if all(g >= D(it.get("qty")) for g, it in zip(got, lines, strict=False)):
        return "Delivered"
    if any(g > 0 for g in got):
        return "Partly delivered"
    return "Issued" if po.get("status") in ("Partly delivered", "Delivered") else None


# ------------------------------------------------------------------ order progress (v4.0)
def order_progress(order, linked, receipts_amount=Decimal(0)):
    """ordered -> bought -> received -> delivered -> billed -> collected, as values (excl. GST) and percentages."""
    items = [it for it in order.get("items") or [] if it.get("type") != "section"]
    rate = {it.get("line_id"): ((line_net(it) / D(it.get("qty"))) if D(it.get("qty")) else Decimal(0)) for it in items}
    qty = {it.get("line_id"): D(it.get("qty")) for it in items}
    ordered = sum((line_net(it) for it in items), Decimal(0))
    acc = {"bought": {}, "received": {}, "delivered": {}, "billed": {}}
    parts = {}
    for doc in linked or []:
        k, st = doc.get("kind"), doc.get("status") or "Draft"
        if st == "Cancelled":
            continue
        if k == "vendor_po" and st != "Draft":
            stage = "bought"
        elif k == "goods_receipt" and st == "Recorded":
            stage = "received"
        elif k == "delivery_challan" and st in DC_COUNTED:
            stage = "delivered"
        elif k in ("invoice", "ra_bill") and st == "Issued":
            stage = "billed"
        elif k == "credit_note" and st == "Issued" and doc.get("reason") in QTY_NOTES:
            stage = "billed"
        else:
            continue
        for it in doc.get("items") or []:
            sl = it.get("so_line")
            if sl in qty and stage == "billed":
                key = (sl, it.get("ra_part") or None)
                parts[key] = parts.get(key, Decimal(0)) + D(it.get("qty")) * (-1 if k == "credit_note" else 1)
            elif sl in qty:
                acc[stage][sl] = acc[stage].get(sl, Decimal(0)) + D(it.get("qty"))
    acc["billed"] = whole(parts)
    out = [{"key": "ordered", "label": "Ordered", "value": str(r2(ordered)), "pct": "100" if ordered else "0"}]
    for key, label in (("bought", "Purchased"), ("received", "Received"), ("delivered", "Delivered"), ("billed", "Billed")):
        v = sum((max(min(q, qty[sl]), Decimal(0)) * rate[sl] for sl, q in acc[key].items()), Decimal(0))
        out.append({"key": key, "label": label, "value": str(r2(v)),
                    "pct": str(r2(v / ordered * 100)) if ordered else "0"})
    gt = D((order.get("totals") or {}).get("grand_total"))
    col = min(D(receipts_amount), gt) if gt else D(receipts_amount)
    out.append({"key": "collected", "label": "Collected", "value": str(r2(col)),
                "pct": str(r2(col / gt * 100)) if gt else "0", "incl_gst": True})
    return out
