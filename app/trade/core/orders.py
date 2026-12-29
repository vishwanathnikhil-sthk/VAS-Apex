"""
Sales Orders: the hub every later document (vendor PO, proforma, invoice, RA bill) is raised from.

Pure functions - no file access - so they are easy to test (see selftest.py).
"""
import copy
import re
from datetime import date
from decimal import Decimal

from core import calc, defaults

STATUSES = ["Open", "Closed", "Cancelled"]          # stored; "Partly billed" / "Fully billed" are worked out
LINKED_KINDS = {"vendor_po": "bought", "invoice": "billed", "ra_bill": "billed", "credit_note": "credited",
                "delivery_challan": "delivered", "goods_receipt": "received"}      # v4.0


from core.num import D, r2, new_line_id, ensure_line_ids     # noqa: E402,F401  (one copy for every module)


def cost_to_buy(items, bought):
    """Quoted cost of lines pending purchase. bought: {line_id: quantity on issued vendor POs}. A line bought in part still needs the rest."""
    return sum((D(it.get("cost")) * max(D(it.get("qty")) - bought.get(it.get("line_id"), Decimal(0)), Decimal(0)) for it in items), Decimal(0))


def blank(entity, app, customer_state="36"):
    today = date.today().isoformat()
    return {
        "id": None, "kind": "sales_order", "doc_no": "", "status": "Open", "entity_id": entity.get("id"),
        "date": today, "quote_id": "", "quote_no": "",
        "customer": {"name": "", "contact": "", "designation": "", "phone": "", "email": "", "address": "",
                     "gstin": "", "state_code": entity.get("state_code", customer_state)},
        "site_address": "", "subject": "",
        # customer PO header
        "cust_po_no": "", "cust_po_date": "", "po_value": "", "payment_terms": "", "delivery_date": "",
        "retention_pct": "", "mob_adv_pct": "", "tds_it_pct": "", "tds_gst_pct": "", "ld_clause": "", "billing_contact": "", "order_notes": "",
        "attachments": [], "amendment": 0, "amendment_history": [],
        "items": [], **defaults.column_layout(app),
        "overall_discount_type": "none", "overall_discount_value": "", "round_off": app.get("round_off", True),
        "tax_mode_override": "auto", "rupee_in_cells": False, "col_widths_mm": {}, "col_font_pt": {},
        "font_sizes": {}, "paper": "A4", "orientation": "auto", "terms": [], "notes": "", "version": 0,
    }


QUOTE_FIELDS = ["sline", "entity_id", "customer", "site_address", "subject", "items", "extra_headers", "columns",
                "col_titles", "overall_discount_type", "overall_discount_value", "round_off", "tax_mode_override",
                "rupee_in_cells", "gst_lines", "col_widths_mm", "col_font_pt", "font_sizes", "paper", "orientation"]


def from_quote(quote, entity, app):
    """A won quotation -> a new (unsaved) Sales Order with the same customer, lines, rates and terms."""
    o = blank(entity, app)
    for k in QUOTE_FIELDS:
        if k in quote:
            o[k] = copy.deepcopy(quote[k])
    o["quote_id"] = quote.get("id") or ""
    o["quote_no"] = quote.get("quote_no") or ""
    o["cust_po_no"] = quote.get("po_ref") or ""
    for i, it in enumerate(o["items"]):
        if it.get("type") != "section":
            it["quote_line"] = i
            it["line_id"] = new_line_id()
            it.pop("hsn_suggested", None)
            it.pop("hsn_reason", None)
    o["payment_terms"] = _find_term(quote.get("terms") or [], "payment")
    o["order_notes"] = ""
    return o


def _find_term(terms, word):
    for t in terms:
        if re.match(rf"\s*{word}\b", t or "", re.I):
            return re.sub(rf"^\s*{word}\s*[:\-]\s*", "", t, flags=re.I).strip()
    return ""


def _key(it):
    first = (it.get("desc") or "").strip().split("\n")[0].lower()
    first = re.sub(r"[^a-z0-9]+", " ", first).strip()
    mm = re.sub(r"[^a-z0-9]+", "", f"{it.get('make', '')}{it.get('model', '')}".lower())
    return (mm, first) if mm else ("", first)


line_net = calc.line_net         # one rule for a line's value: see calc.line_parts


def compare(quote, order):
    """Line-by-line differences between the quotation and the customer's PO (the order)."""
    q_items = [(i, it) for i, it in enumerate(quote.get("items") or []) if it.get("type") != "section"]
    o_items = [(i, it) for i, it in enumerate(order.get("items") or []) if it.get("type") != "section"]
    used_q = set()
    rows = []
    q_by_index = {i: it for i, it in q_items}
    q_by_key = {}
    for i, it in q_items:
        q_by_key.setdefault(_key(it), []).append(i)

    def match(oit):
        ql = oit.get("quote_line")
        if isinstance(ql, int) and ql in q_by_index and ql not in used_q:
            return ql
        for qi in q_by_key.get(_key(oit), []):
            if qi not in used_q:
                return qi
        return None

    for _oi, oit in o_items:
        qi = match(oit)
        if qi is None:
            rows.append({"kind": "added", "desc": _first(oit), "make": oit.get("make", ""), "model": oit.get("model", ""),
                         "q_qty": "", "q_rate": "", "q_amt": "0.00", "o_qty": str(D(oit.get("qty"))),
                         "o_rate": str(r2(D(oit.get("rate")))), "o_amt": str(line_net(oit)), "diff": str(line_net(oit)),
                         "note": "Not in the quotation"})
            continue
        used_q.add(qi)
        qit = q_by_index[qi]
        qq, oq = D(qit.get("qty")), D(oit.get("qty"))
        qr, orr = D(qit.get("rate")), D(oit.get("rate"))
        qi_, oi_ = D(qit.get("inst_rate")), D(oit.get("inst_rate"))
        qa, oa = line_net(qit), line_net(oit)
        notes = []
        if qq != oq:
            notes.append(f"Qty {_n(qq)} → {_n(oq)}")
        if r2(qr) != r2(orr):
            notes.append(f"Rate {r2(qr)} → {r2(orr)}")
        if r2(qi_) != r2(oi_):
            notes.append(f"Installation rate {r2(qi_)} → {r2(oi_)}")
        if any(D(qit.get(k)) != D(oit.get(k)) for k in ("disc_pct", "disc_amt")):
            say = lambda x: f"{_n(D(x.get('disc_pct')))}%" if D(x.get("disc_pct")) else str(r2(D(x.get("disc_amt"))))  # noqa: E731
            notes.append(f"Discount {say(qit)} → {say(oit)}")
        if D(qit.get("gst_pct")) != D(oit.get("gst_pct")):
            notes.append(f"GST {_n(D(qit.get('gst_pct')))}% → {_n(D(oit.get('gst_pct')))}%")
        rows.append({"kind": "changed" if notes else "same", "desc": _first(oit), "make": oit.get("make", ""),
                     "model": oit.get("model", ""), "q_qty": _n(qq), "q_rate": str(r2(qr)), "q_amt": str(qa),
                     "o_qty": _n(oq), "o_rate": str(r2(orr)), "o_amt": str(oa), "diff": str(oa - qa),
                     "note": "; ".join(notes)})
    for qi, qit in q_items:
        if qi not in used_q:
            qa = line_net(qit)
            rows.append({"kind": "dropped", "desc": _first(qit), "make": qit.get("make", ""), "model": qit.get("model", ""),
                         "q_qty": _n(D(qit.get("qty"))), "q_rate": str(r2(D(qit.get("rate")))), "q_amt": str(qa),
                         "o_qty": "", "o_rate": "", "o_amt": "0.00", "diff": str(-qa), "note": "Not in the customer PO"})
    qt = calc.compute(quote)
    ot = calc.compute(order)
    po_value = D(order.get("po_value"))
    summary = {
        "quote_taxable": qt["taxable"], "order_taxable": ot["taxable"],
        "quote_total": qt["grand_total"], "order_total": ot["grand_total"],
        "taxable_diff": str(D(ot["taxable"]) - D(qt["taxable"])),
        "total_diff": str(D(ot["grand_total"]) - D(qt["grand_total"])),
        "changed": sum(1 for r in rows if r["kind"] == "changed"),
        "added": sum(1 for r in rows if r["kind"] == "added"),
        "dropped": sum(1 for r in rows if r["kind"] == "dropped"),
        "same": sum(1 for r in rows if r["kind"] == "same"),
        "po_value": str(po_value) if po_value else "",
        "po_value_check": _po_value_check(po_value, D(ot["taxable"]), D(ot["grand_total"])),
    }
    return {"rows": rows, "summary": summary}


def _po_value_check(po_value, taxable, total):
    if not po_value:
        return ""
    if abs(po_value - taxable) <= 1:
        return "PO value matches the order's taxable value."
    if abs(po_value - total) <= 1:
        return "PO value matches the order's total including GST."
    return (f"PO value ₹{calc.fmt_inr(po_value)} differs from the order lines (taxable ₹{calc.fmt_inr(taxable)}, "
            f"with GST ₹{calc.fmt_inr(total)}). Check the lines or the PO value.")


def _first(it):
    return (it.get("desc") or "").strip().split("\n")[0][:140]


def _n(x):
    x = D(x)
    return str(int(x)) if x == x.to_integral_value() else f"{x.normalize():f}"


QTY_NOTES = ("Goods returned", "Short supply", "Cancellation of supply")      # a credit note for a rate difference does not change a quantity


def whole(parts):
    """{line: quantity} from {(line, part): quantity}. An RA bill can bill supply and installation of a line as two rows: the line is done only as far as both are."""
    out = {}
    for (line, part), q in parts.items():
        if part is None:
            out[line] = out.get(line, Decimal(0)) + q
    for line in {k[0] for k in parts if k[1]}:
        out[line] = out.get(line, Decimal(0)) + min(parts.get((line, "supply"), Decimal(0)), parts.get((line, "inst"), Decimal(0)))
    return out


def line_status(order, linked_docs=()):
    """Per order line: ordered, bought (vendor POs), billed (invoices + RA bills - credit notes), balance."""
    acc, parts = {}, {"billed": {}, "credited": {}}
    for doc in linked_docs or []:
        kind = LINKED_KINDS.get(doc.get("kind"))
        if not kind or doc.get("status") == "Cancelled":
            continue
        if kind == "bought" and (doc.get("status") or "Draft") == "Draft":
            kind = "draft"            # not sent to the vendor yet: reserved, not bought
        if kind in ("billed", "credited") and doc.get("status") != "Issued":
            continue                  # draft invoices / RA bills / credit notes are not billed yet
        if kind == "delivered" and doc.get("status") not in ("Issued", "Delivered"):
            continue                  # v4.0: only challans sent count as delivered
        if kind == "received" and doc.get("status") != "Recorded":
            continue
        if kind == "credited" and doc.get("reason") not in QTY_NOTES:
            continue                  # a rate-difference credit note does not change the quantity billed
        for it in doc.get("items") or []:
            lid = it.get("so_line")
            if not lid:
                continue
            a = acc.setdefault(lid, {"bought": Decimal(0), "draft": Decimal(0), "billed": Decimal(0),
                                     "credited": Decimal(0), "delivered": Decimal(0), "received": Decimal(0)})
            if kind in parts:
                k = (lid, it.get("ra_part") or None)
                parts[kind][k] = parts[kind].get(k, Decimal(0)) + D(it.get("qty"))
            else:
                a[kind] += D(it.get("qty"))
    for kind, got in parts.items():
        for lid, q in whole(got).items():
            acc[lid][kind] = q
    rows, tot = [], {"ordered_value": Decimal(0), "billed_value": Decimal(0)}
    t = order.get("totals") or {}
    f = D(t.get("taxable")) / D(t.get("subtotal")) if D(t.get("subtotal")) and D(t.get("overall_discount")) else Decimal(1)      # the discount on the whole order is shared by its lines, as on its bills
    sno = 0
    for it in order.get("items") or []:
        if it.get("type") == "section":
            rows.append({"type": "section", "desc": it.get("desc", "")})
            continue
        sno += 1
        a = acc.get(it.get("line_id"), {"bought": Decimal(0), "draft": Decimal(0), "billed": Decimal(0),
                                        "credited": Decimal(0), "delivered": Decimal(0), "received": Decimal(0)})
        q = D(it.get("qty"))
        billed = a["billed"] - a["credited"]
        value = r2(line_net(it) * f)
        rate_net = (line_net(it) * f / q) if q else Decimal(0)
        bval = r2(billed * rate_net)
        tot["ordered_value"] += value
        tot["billed_value"] += bval
        rows.append({"type": "item", "sno": sno, "line_id": it.get("line_id"), "desc": _first(it),
                     "make": it.get("make", ""), "model": it.get("model", ""), "unit": it.get("unit", ""),
                     "ordered": _n(q), "bought": _n(a["bought"]), "draft": _n(a["draft"]),
                     "to_buy": _n(max(q - a["bought"] - a["draft"], Decimal(0))),
                     "billed": _n(billed), "balance": _n(q - billed), "value": str(value),
                     "delivered": _n(a["delivered"]), "to_deliver": _n(max(q - a["delivered"], Decimal(0))),
                     "received": _n(a["received"]),
                     "billed_value": str(bval), "over_billed": billed > q})
    tot = {k: str(r2(v)) for k, v in tot.items()}
    tot["balance_value"] = str(r2(D(tot["ordered_value"]) - D(tot["billed_value"])))
    return {"rows": rows, "totals": tot}


def display_status(order, status_rows):
    st = order.get("status") or "Open"
    if st != "Open":
        return st
    items = [r for r in status_rows["rows"] if r["type"] == "item" and D(r["ordered"]) > 0]
    if not items:
        return "Open"
    billed_any = any(D(r["billed"]) > 0 for r in items)
    all_billed = all(D(r["balance"]) <= 0 for r in items)
    if all_billed:
        return "Fully billed"
    if billed_any:
        return "Partly billed"
    return "Open"


def amend(order, user=""):
    """Start the next amendment: the current lines and PO header are kept in amendment_history."""
    o = copy.deepcopy(order)
    snap = {k: copy.deepcopy(order.get(k)) for k in ("cust_po_no", "cust_po_date", "po_value", "items",
                                                     "delivery_date", "payment_terms")}
    snap["amendment"] = order.get("amendment", 0)
    snap["saved_at"] = order.get("updated_at") or ""
    snap["by"] = user
    snap["totals"] = order.get("totals") or {}
    o.setdefault("amendment_history", []).append(snap)
    o["amendment"] = int(order.get("amendment") or 0) + 1
    o["amended_on"] = date.today().isoformat()
    return o
