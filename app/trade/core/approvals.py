"""v2.14: approvals (E5) and the allowed status moves (E3).

Approvals
  quotation    margin below the minimum (15%), or any line sold below its cost
  sales order  value (taxable) at or above the limit (Rs 25 lakh)
  vendor PO    value at or above the limit (Rs 5 lakh), or buying leaves less than the minimum margin on a line
  credit note  always
  vendor bill  does not match its PO and delivery (more than is left on the PO, material not received), or has no PO
  payment to a vendor  at or above the limit (Rs 1 lakh)
A document that needs approval is "pending" until someone with the approve function for that document approves it.
No user can approve their own document; when no one else can, an Admin may, with a written reason ("self-approved").
Changing the lines or values after approval sends it back to pending; changing only wording does not.

Allowed moves: each document type has a fixed set of next statuses; the status menu offers only those."""
import hashlib
import json
from decimal import Decimal, localcontext

from .orders import D, r2
from . import calc


def _inr(v):
    t = calc.fmt_inr(v)
    return t[:-3] if t.endswith(".00") else t


def _p(v):
    """15.00 -> 15, 8.50 -> 8.5"""
    t = f"{r2(v):f}".rstrip("0").rstrip(".")
    return t or "0"

# a limit in rupees of 0 is "no limit": the check is off. A margin of 0 still stops what is sold below cost
DEFAULTS = {"appr_on": True, "appr_quote_margin_pct": 15, "appr_so_value": 2500000, "appr_po_value": 500000,
            "appr_cn": True, "appr_vbill_match": True, "appr_vbill_tol_pct": 1, "appr_vpay_value": 100000}
APPROVE_FUNC = {"quote": "approve_quote", "order": "approve_so", "vendor_po": "approve_po", "credit_note": "approve_cn",
                "vendor_bill": "approve_vbill", "vendor_payment": "approve_pay"}
LABEL = {"quote": "quotation", "order": "sales order", "vendor_po": "vendor PO", "credit_note": "credit note",
         "vendor_bill": "vendor bill", "vendor_payment": "payment to a vendor"}

# ------------------------------------------------------------------ allowed status moves (E3)
MOVES = {
    "quote": {
        "Draft": ["Sent", "Lost", "Cancelled"],
        "Sent": ["Under Negotiation", "On Hold", "Won", "Lost"],
        "Under Negotiation": ["Sent", "On Hold", "Won", "Lost"],
        "On Hold": ["Sent", "Under Negotiation", "Won", "Lost"],
        "Expired": ["Sent", "Under Negotiation", "Won", "Lost"],
        "Won": [], "Lost": [], "Revised": [], "Cancelled": [],
    },
    "order": {"Open": ["Closed", "Cancelled"], "Closed": [], "Cancelled": []},
    "vendor_po": {
        "Draft": ["Issued", "Cancelled"],
        "Issued": ["Accepted", "Partly delivered", "Delivered", "Cancelled"],
        "Accepted": ["Partly delivered", "Delivered", "Cancelled"],
        "Partly delivered": ["Delivered"],
        "Delivered": ["Closed"],
        "Closed": [], "Cancelled": [],
    },
    "vendor_bill": {"Draft": ["Booked", "Cancelled"], "Booked": ["Disputed", "Cancelled"], "Disputed": ["Booked", "Cancelled"],
                    "Cancelled": []},
    "vendor_payment": {"Draft": ["Paid", "Cancelled"], "Paid": ["Cancelled"], "Cancelled": []},
}
# reopening a finished document: a separate, logged right ("reopen")
REOPEN = {"quote": {"Won": "Under Negotiation", "Lost": "Under Negotiation"},
          "order": {"Closed": "Open"},
          "vendor_po": {"Closed": "Delivered"}}


def allowed_moves(kind, status, can_reopen=False):
    st = status or ("Open" if kind == "order" else "Draft")
    nxt = list(MOVES.get(kind, {}).get(st, []))
    if can_reopen and st in REOPEN.get(kind, {}):
        nxt.append(REOPEN[kind][st])
    return nxt


def check_move(kind, old, new, can_reopen=False):
    """None when allowed, else the reason in plain words."""
    old = old or ("Open" if kind == "order" else "Draft")
    if old == new or kind not in MOVES:
        return None
    if new in allowed_moves(kind, old, can_reopen):
        return None
    if old in REOPEN.get(kind, {}) and REOPEN[kind][old] == new:
        return f"Reopening a {old.lower()} {LABEL.get(kind, kind)} can be done only by the Owner."
    nxt = allowed_moves(kind, old, can_reopen)
    opts = (", ".join(nxt[:-1]) + " or " + nxt[-1]) if len(nxt) > 1 else (nxt[0] if nxt else "")
    return (f"A {LABEL.get(kind, kind)} that is {old} can only go to {opts}, not {new}." if nxt else
            f"A {LABEL.get(kind, kind)} that is {old} cannot change status.")


# ------------------------------------------------------------------ what needs approval
def quote_margin(q):
    """margin on the lines whose cost is known: (pct or None, lines with cost, lines, below-cost line numbers)"""
    with localcontext(calc.CTX):
        return _quote_margin(q)


def _quote_margin(q):
    sell = cost = Decimal(0)
    known = n = 0
    below = []
    # v5.2.1: the special (overall) discount comes off every line in proportion before the margin is judged
    nets = [calc.line_net(it) for it in q.get("items") or [] if it.get("type") != "section"]
    subtotal = sum(nets, Decimal(0))
    odt, odv = q.get("overall_discount_type") or "none", D(q.get("overall_discount_value"))
    od = subtotal * odv / 100 if odt == "pct" else (odv if odt == "amt" else Decimal(0))
    od = min(max(od, Decimal(0)), subtotal)
    factor = (subtotal - od) / subtotal if subtotal else Decimal(1)
    for i, it in enumerate(q.get("items") or []):
        if it.get("type") == "section" or not D(it.get("qty")):
            continue
        n += 1
        c = D(it.get("cost"))
        if c <= 0:
            continue
        known += 1
        s = calc.line_net(it) * factor
        sell += s
        cost += c * D(it.get("qty"))
        if s < c * D(it.get("qty")):
            below.append(i + 1)
    pct = r2((sell - cost) / sell * 100) if sell else None
    return pct, known, n, below


def reasons(kind, doc, settings, extra=None):
    a = {**DEFAULTS, **(settings or {})}
    if not a.get("appr_on", True):
        return []
    out = []
    if kind == "quote":
        lim = D(a.get("appr_quote_margin_pct"))
        pct, known, n, below = quote_margin(doc)
        if pct is not None and pct < lim:
            out.append(f"Margin {_p(pct)}% is below {_p(lim)}%" + (f" (on the {known} of {n} lines with a cost)" if known < n else ""))
        if below:
            out.append("Sold below cost on line " + ", ".join(map(str, below[:8])) + ("…" if len(below) > 8 else ""))
    elif kind == "order":
        lim = D(a.get("appr_so_value"))
        val = D((doc.get("totals") or {}).get("taxable"))
        if lim and val >= lim:
            out.append(f"Order value ₹ {_inr(val)} is ₹ {_inr(lim)} or more")
    elif kind == "vendor_po":
        lim = D(a.get("appr_po_value"))
        val = D((doc.get("totals") or {}).get("taxable"))
        if lim and val >= lim:
            out.append(f"PO value ₹ {_inr(val)} is ₹ {_inr(lim)} or more")
        low = [w for w in (extra or {}).get("warnings") or [] if w.get("code") == "low_margin"]
        if low:
            out.append(f"Buying leaves less than {_p(D(a.get('appr_quote_margin_pct')))}% margin on {len(low)} line(s)")
    elif kind == "credit_note":
        if a.get("appr_cn", True):
            out.append("Every credit note needs approval")
    elif kind == "vendor_bill":
        if a.get("appr_vbill_match", True):
            out += list((extra or {}).get("mismatch") or [])
    elif kind == "vendor_payment":
        lim = D(a.get("appr_vpay_value"))
        val = D(doc.get("amount"))
        if lim and val >= lim:
            out.append(f"Payment ₹ {_inr(val)} is ₹ {_inr(lim)} or more")
    return out


# besides the lines, the totals and the party: what else changes the money, or who it goes to
FP_FIELDS = {"quote": ("round_off", "gst_lines", "tax_mode_override"),
             "order": ("round_off", "gst_lines", "tax_mode_override", "quote_id", "retention_pct", "mob_adv_pct", "pay_days"),
             "vendor_po": ("round_off", "gst_lines", "tax_mode_override", "so_id", "deliver_state", "bill_to_state", "amendment"),
             "credit_note": ("round_off", "gst_lines", "tax_mode_override", "inv_id", "reason"),
             "vendor_bill": ("po_id", "so_id", "inv_no", "inv_date", "due_date", "cost_account", "sline", "tds_it_pct", "tds_gst_pct"),
             "vendor_payment": ("mode", "ref", "date", "bank", "tds_kind")}


def fingerprint(kind, doc):
    """what an approval covers: the lines, the totals, the party and the fields above"""
    text = lambda v: "" if v in (None, "", False) else str(v).strip()  # noqa: E731
    num = lambda v: f"{D(v).normalize():f}"  # noqa: E731
    lines = [[text(it.get("type")), text(it.get("desc")), *(num(it.get(k)) for k in ("qty", "rate", "inst_rate", "disc_pct", "disc_amt", "gst_pct", "cost"))]
             for it in doc.get("items") or []]
    who = doc.get("customer") or doc.get("vendor") or {}
    keys = [num((doc.get("totals") or {}).get("taxable")), text(doc.get("overall_discount_type") if doc.get("overall_discount_type") != "none" else ""), num(doc.get("overall_discount_value")),
            text(who.get("name")), text(who.get("gstin")).upper(), text(who.get("state_code")).zfill(2), [text(doc.get(k)) for k in FP_FIELDS.get(kind, ())]]
    if kind in ("vendor_bill", "vendor_payment"):
        keys += [num(doc.get(k)) for k in ("taxable", "gst", "round_off", "amount")]
        keys += [[text(a.get("bill_id")), num(a.get("amount")), num(a.get("tds"))] for a in doc.get("allocations") or []]
    if kind == "vendor_po" and doc.get("work_type"):                  # only a work order has these, so approvals given before 1.2.0 stand
        keys += [text(doc.get("work_type")), num(doc.get("retention_pct"))]
    return hashlib.sha256(json.dumps([kind, lines, keys]).encode()).hexdigest()[:16]


def facts(kind, doc):
    """all that a document which has gone out must keep: what its approval covers, and how each line is described"""
    text = lambda v: "" if v in (None, "", False) else str(v).strip()  # noqa: E731
    return [fingerprint(kind, doc), text(doc.get("date")), text(doc.get("entity_id")), [[text(it.get(k)) for k in ("hsn", "unit", "make", "model", "notes")] for it in doc.get("items") or []]]


def _beside(kind, doc):
    """What an approval covers as well and a fingerprint does not hold: it is compared with the saved copy, so the approvals given before stand."""
    return [str(doc.get("entity_id") or ""), str(doc.get("reverse_charge") or "No"), [D(doc.get(k)) for k in ("retention", "retention_pct")] if kind == "vendor_bill" else []]


def same_fp(kind, doc, old):
    """the document is as it was when its approval was asked or given. old: the saved copy"""
    fp = (old.get("approval") or {}).get("fp")
    return bool(fp) and fp == fingerprint(kind, doc) and _beside(kind, doc) == _beside(kind, old)


def apply(kind, doc, old, settings, user, now, extra=None, uid=""):
    """Set doc["approval"] on save: none / pending / approved / rejected. The approval state comes only from the
    saved copy (old): what the screen sends is never trusted, so a new document cannot arrive already approved."""
    rs = reasons(kind, doc, settings, extra)
    prev = dict((old or {}).get("approval") or {})
    if not rs:
        doc["approval"] = {"state": "none"} if prev.get("state") != "approved" or not same_fp(kind, doc, old) \
            else {**prev, "reasons": []}
        if doc["approval"]["state"] == "none" and prev.get("state") in ("pending", "rejected"):
            doc["approval"]["note"] = "No longer needs approval after the change."
        return doc["approval"]
    fp = fingerprint(kind, doc)
    known = set(rs) <= set(prev.get("reasons") or [])             # a new reason, such as a bill beyond its PO, was never approved
    if prev and same_fp(kind, doc, old) and (prev.get("state") == "rejected" or prev.get("state") == "approved" and known):
        doc["approval"] = {**prev, "reasons": prev.get("reasons") if prev.get("state") == "approved" else rs}
        return doc["approval"]
    a = {"state": "pending", "reasons": rs, "fp": fp, "requested_by": user, "requested_uid": uid, "requested_at": now}
    if prev.get("state") == "approved":
        a["note"] = f"Changed after {prev.get('by')} approved it on {str(prev.get('at'))[:10]}: approval needed again."
    doc["approval"] = a
    return a


def is_clear(doc):
    """True when nothing is waiting: no approval needed, or approved."""
    return ((doc.get("approval") or {}).get("state") or "none") in ("none", "approved")


def blocked_msg(kind, doc, action):
    a = doc.get("approval") or {}
    st = a.get("state")
    why = "; ".join(a.get("reasons") or [])
    if st == "rejected":
        return (f"This {LABEL.get(kind, kind)} was not approved by {a.get('by')}: {a.get('note') or 'no reason stated'}. "
                f"Revise and save it to resubmit for approval, before you {action}.")
    return f"This {LABEL.get(kind, kind)} needs approval before you can {action} ({why}). It is on the approvers' list."
