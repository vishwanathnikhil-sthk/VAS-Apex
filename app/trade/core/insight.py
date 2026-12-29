"""v2.13: the ERP and process principles that work across documents.

  lineage      E4  every document's parent and children, quotation -> order -> vendor POs / bills -> payments
  exceptions   E6  what falls outside the limits: low margin, overdue, delivered but not billed, not issued
  measures     P6  days in each stage, quotation-to-order conversion, bills right first time, days to collect (DSO)
  handoff      P4  what a sales order must have before Purchase or Billing can work from it
  monthly      P7  the exceptions log for a month: overrides, cancellations, reopened documents
  GLOSSARY     P2  one meaning per status, shared by every document type
  link_party   E1  documents point at their customer / vendor record; drafts follow it, issued documents keep a copy
"""
from datetime import date
from decimal import Decimal
from statistics import median

from . import billing, calc, masters
from . import orders as O
from . import reports

D = O.D
r2 = O.r2

KIND_LABEL = {"quote": "Quotation", "order": "Sales order", "vendor_quote": "Vendor RFQ / quote", "vendor_po": "Vendor PO",
              "proforma": "Proforma invoice", "invoice": "Tax invoice", "ra_bill": "RA bill", "credit_note": "Credit note",
              "receipt": "Payment received", "vendor_bill": "Vendor bill", "vendor_payment": "Payment to vendor"}


# ------------------------------------------------------------------ helpers
def _d(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _dmy(s):
    d = _d(s)
    return d.strftime("%d-%b-%Y") if d else ""


def _days(a, b):
    a, b = _d(a), _d(b)
    return (b - a).days if a and b else None


def _amount(kind, d):
    if kind in ("receipt", "vendor_payment"):
        return str(d.get("amount") or "0")
    if kind == "ra_bill":
        return str((d.get("abstract") or {}).get("gross_rounded") or (d.get("totals") or {}).get("grand_total") or "0")
    return str((d.get("totals") or {}).get("grand_total") or d.get("grand_total") or "0")


def _party(d):
    return ((d.get("customer") or d.get("vendor") or {}).get("name")) or d.get("customer_name") or ""


def _docs(data):
    """(kind, doc) for every document, with the kind lineage uses"""
    out = [("quote", q) for q in data.get("quotes") or []]
    out += [("order", o) for o in data.get("orders") or []]
    out += [("vendor_quote", v) for v in data.get("vqs") or []]
    out += [("vendor_po", p) for p in data.get("pos") or []]
    out += [("proforma", p) for p in data.get("proformas") or []]
    out += [(b.get("kind"), b) for b in data.get("bills") or [] if b.get("kind") in ("invoice", "ra_bill", "credit_note")]
    out += [("receipt", r) for r in data.get("receipts") or []]
    out += [("vendor_bill", b) for b in data.get("vbills") or []]
    out += [("vendor_payment", x) for x in data.get("vpays") or []]
    return out


# ------------------------------------------------------------------ E4 lineage
def lineage(data, kind, did):
    docs = _docs(data)
    by_id = {d["id"]: (k, d) for k, d in docs if d.get("id")}
    if did not in by_id:
        return {"nodes": []}

    def parent(k, d):
        if k == "order":
            return d.get("quote_id")
        if k == "vendor_po":
            return d.get("vq_id") if d.get("vq_id") in by_id else d.get("so_id")
        if k in ("vendor_quote", "proforma", "ra_bill"):
            return d.get("so_id")
        if k == "invoice":
            return d.get("pi_id") if d.get("pi_id") in by_id else d.get("so_id")
        if k == "credit_note":
            return d.get("inv_id")
        if k == "receipt":
            for a in d.get("allocations") or []:
                if a.get("doc_id") in by_id:
                    return a["doc_id"]
            pi = (d.get("advance") or {}).get("pi_id")
            return pi if pi in by_id else d.get("so_id")
        if k == "vendor_bill":
            return d.get("po_id")
        if k == "vendor_payment":
            return next((a["bill_id"] for a in d.get("allocations") or [] if a.get("bill_id") in by_id), None)
        return None

    par = {}
    kids = {}
    for k, d in docs:
        p = parent(k, d)
        if p and p in by_id and p != d["id"]:
            par[d["id"]] = p
            kids.setdefault(p, []).append(d["id"])
    root, seen = did, set()
    while root in par and root not in seen:          # walk up to the first document of the chain
        seen.add(root)
        root = par[root]
    nodes = []

    def walk(i, depth):
        k, d = by_id[i]
        nodes.append({"kind": k, "label": KIND_LABEL.get(k, k), "id": i, "depth": depth,
                      "doc_no": d.get("doc_no") or d.get("quote_no") or "(draft)", "date": d.get("date") or "",
                      "status": d.get("status") or "Draft", "party": _party(d), "amount": _amount(k, d),
                      "current": i == did})
        order = {"vendor_quote": 0, "vendor_po": 1, "proforma": 2, "invoice": 3, "ra_bill": 3, "credit_note": 4, "receipt": 5, "vendor_bill": 6, "vendor_payment": 7}
        for c in sorted(kids.get(i, []), key=lambda c: (order.get(by_id[c][0], 9), by_id[c][1].get("date") or "")):
            if depth < 8:
                walk(c, depth + 1)

    walk(root, 0)
    return {"nodes": nodes}


# ------------------------------------------------------------------ P4 handoff checks
def handoff(order, stage):
    """What a sales order must have before Purchase ('purchase') or Billing ('billing') works from it."""
    c = order.get("customer") or {}
    miss = []
    if not (order.get("cust_po_no") or "").strip():
        miss.append("the customer's PO number")
    if stage == "billing":
        if not (c.get("address") or "").strip():
            miss.append("the customer's billing address")
        if not (c.get("state_code") or "").strip():
            miss.append("the place of supply (customer state)")
    if stage == "purchase":
        if not ((order.get("site_address") or "").strip() or (c.get("address") or "").strip()):
            miss.append("the site or customer address (where vendors deliver)")
    return miss


# ------------------------------------------------------------------ E6 exceptions
def exceptions(data, settings, today=None):
    today = today or date.today().isoformat()
    min_margin = D(settings.get("min_margin_pct", 10) or 0)
    tally_days = int(D(settings.get("exc_tally_days", 3)))
    unbilled_days = int(D(settings.get("exc_unbilled_days", 7)))
    out = []
    # margin below the minimum (orders with vendor POs)
    for r in reports.order_margin(data, {})["rows"]:
        if r.get("margin_pct") not in ("", None) and D(r["margin_pct"]) < min_margin:
            o = r.get("_open") or ("order", r.get("id"))
            out.append({"type": "margin", "kind": "order", "id": o[1] if isinstance(o, (list, tuple)) else r.get("id"),
                        "doc_no": r.get("doc_no") or r.get("so_no") or "", "party": r.get("customer") or "",
                        "detail": f"Margin {r['margin_pct']}% (minimum {min_margin}%)", "value": r.get("sell") or "0"})
    # overdue collections
    for r in billing.receivables(data["bills"], data["receipts"], today):
        if r["pay_status"] == "Overdue":
            out.append({"type": "overdue", "kind": r["kind"], "id": r["id"], "doc_no": r.get("doc_no") or "",
                        "party": r.get("customer") or "", "detail": f"{r['days_overdue']} days overdue",
                        "value": r["balance"], "days": r["days_overdue"]})
    # vendor bills past their due date (v2.16)
    from . import payables as AP
    for r in AP.payables(data.get("vbills") or [], data.get("vpays") or [], today, debits=data.get("vdebits")):
        if r["pay_status"] == "Overdue":
            out.append({"type": "ap_overdue", "kind": "vendor_bill", "id": r["id"], "doc_no": r.get("doc_no") or "",
                        "party": r.get("vendor") or "", "detail": f"Vendor invoice {r['inv_no']}: {r['days_overdue']} days overdue",
                        "value": r["balance"], "days": r["days_overdue"]})
    # v2.17: requests from Atlas left New for more than 3 working days
    for h in data.get("handoffs") or []:
        if h.get("status") == "New" and (h.get("waiting_days") or 0) > 3:
            out.append({"type": "handoff", "kind": "handoff", "id": h["id"], "doc_no": h["id"], "ho_type": h["type"],
                        "party": h.get("project") or "", "detail": f"{h['label']} from Atlas: waiting {h['waiting_days']} working days",
                        "value": h.get("amount") or "0", "days": h["waiting_days"]})
    # bills prepared but not issued
    for b in data["bills"]:
        waiting = b.get("status") == "Draft"
        since = b.get("created_at")
        n = _days(since, today)
        if waiting and n is not None and n >= tally_days and b.get("kind") in ("invoice", "ra_bill", "credit_note"):
            out.append({"type": "tally", "kind": b["kind"], "id": b["id"], "doc_no": b.get("doc_no") or "(draft)",
                        "party": _party(b), "detail": f"Prepared {n} days ago, not issued", "value": _amount(b["kind"], b), "days": n})
    # delivered (vendor PO marked delivered) but the order is not billed
    pos_by_so = {}
    for p in data["pos"]:
        if p.get("so_id") and p.get("status") in ("Delivered", "Partly delivered"):
            pos_by_so.setdefault(p["so_id"], []).append(p)
    for o in data["orders"]:
        ps = pos_by_so.get(o["id"])
        if not ps or o.get("status") in ("Cancelled", "Closed"):
            continue
        st = O.line_status(o, data["linked"].get(o["id"], []))
        unbilled = [r for r in st["rows"] if r["type"] == "item" and D(r.get("bought") or 0) > D(r.get("billed") or 0)]
        if not unbilled:
            continue
        since = min((p.get("status_at") or p.get("updated_at") or "") for p in ps)
        n = _days(since, today)
        if n is not None and n >= unbilled_days:
            out.append({"type": "unbilled", "kind": "order", "id": o["id"], "doc_no": o.get("doc_no") or "",
                        "party": _party(o), "detail": f"Material delivered {n} days ago; {len(unbilled)} line(s) not billed",
                        "value": st["totals"].get("balance_value") or "0", "days": n})
    labels = {"margin": "Margin below minimum", "overdue": "Payment overdue", "tally": "Bill pending issue",
              "unbilled": "Delivered, not billed", "ap_overdue": "Vendor bill overdue",
              "handoff": "Site request pending"}
    counts = {t: sum(1 for e in out if e["type"] == t) for t in labels}
    return {"rows": out, "counts": counts, "labels": labels,
            "limits": {"min_margin_pct": str(min_margin), "tally_days": tally_days, "unbilled_days": unbilled_days}}


# ------------------------------------------------------------------ P6 measures
def _med(xs):
    xs = [x for x in xs if x is not None and x >= 0]
    return {"median": round(median(xs), 1) if xs else None, "count": len(xs)}


def measures(data, today=None):
    today = today or date.today().isoformat()
    fy = calc.financial_year(today)
    in_fy = lambda s: bool(s) and calc.financial_year(str(s)[:10]) == fy
    quotes = data.get("quotes") or []
    by_q = {q["id"]: q for q in quotes}
    orders = [o for o in data["orders"] if o.get("status") != "Cancelled"]
    # quotation -> order: days, and conversion (one count per quotation family, revisions together)
    q2o = [_days(by_q[o["quote_id"]].get("date"), o.get("date")) for o in orders if o.get("quote_id") in by_q and in_fy(o.get("date"))]
    fam = {}
    for q in quotes:
        if not in_fy(q.get("date")) or (q.get("status") or "Draft") in ("Draft", "Cancelled"):
            continue
        key = q.get("base_no") or q.get("quote_no") or q["id"]
        f = fam.setdefault(key, {"ids": set(), "won": False})
        f["ids"].add(q["id"])
        f["won"] |= q.get("status") == "Won"
    with_order = {o.get("quote_id") for o in orders}
    converted = sum(1 for f in fam.values() if f["won"] or f["ids"] & with_order)
    # order -> first bill
    bills = [b for b in data["bills"] if b.get("status") == "Issued" and b.get("kind") in ("invoice", "ra_bill")]
    first_bill = {}
    for b in bills:
        if b.get("so_id"):
            first_bill[b["so_id"]] = min(first_bill.get(b["so_id"], "9999"), b.get("date") or "9999")
    o2b = [_days(o.get("date"), first_bill[o["id"]]) for o in orders if o["id"] in first_bill and in_fy(first_bill[o["id"]])]
    # bill -> paid (date of the receipt that cleared it)
    rec = {r["id"]: r for r in billing.receivables(data["bills"], data["receipts"], today)}
    last_rc = {}
    for rc in data["receipts"]:
        if rc.get("status") == "Cancelled":
            continue
        for a in rc.get("allocations") or []:
            last_rc[a.get("doc_id")] = max(last_rc.get(a.get("doc_id"), ""), rc.get("date") or "")
    b2p = [_days(b.get("date"), last_rc.get(b["id"])) for b in bills
           if rec.get(b["id"], {}).get("pay_status") == "Paid" and last_rc.get(b["id"]) and in_fy(last_rc.get(b["id"]))]
    # right first time: issued bills in the FY with no credit note and not cancelled afterwards
    fy_bills = [b for b in data["bills"] if b.get("kind") in ("invoice", "ra_bill") and in_fy(b.get("date")) and
                b.get("status") in ("Issued", "Cancelled") and (b.get("doc_no") or "")]
    credited = {b.get("inv_id") for b in data["bills"] if b.get("kind") == "credit_note" and b.get("status") == "Issued"}
    ftr_ok = sum(1 for b in fy_bills if b.get("status") == "Issued" and b["id"] not in credited)
    # DSO: outstanding / billed in the last 90 days x 90
    outstanding = sum((D(r["balance"]) for r in rec.values()), Decimal(0))
    t90 = ((_d(today) or date.today()).toordinal() - 90)
    billed90 = sum((D((b.get("abstract") or {}).get("net_payable") if b.get("kind") == "ra_bill" else (b.get("totals") or {}).get("grand_total")) for b in bills
                    if _d(b.get("date")) and _d(b.get("date")).toordinal() >= t90), Decimal(0))
    billed90 -= sum((D((b.get("totals") or {}).get("grand_total")) for b in data["bills"] if b.get("kind") == "credit_note" and b.get("status") == "Issued"
                     and _d(b.get("date")) and _d(b.get("date")).toordinal() >= t90), Decimal(0))      # the balances are after credit notes, so the billing is too
    dso = round(float(outstanding / billed90 * 90), 1) if billed90 > 0 else None
    return {"fy": fy, "rows": [
        {"key": "q2o", "label": "Quotation to order", "unit": "days", **_med(q2o), "hint": "Median days from the quotation date to the sales order date"},
        {"key": "o2b", "label": "Order to first bill", "unit": "days", **_med(o2b), "hint": "Median days from the order date to its first tax invoice or RA bill"},
        {"key": "b2p", "label": "Bill to payment", "unit": "days", **_med(b2p), "hint": "Median days from bill date to the receipt that cleared it"},
        {"key": "conv", "label": "Quotation-to-order conversion", "unit": "%",
         "median": round(converted * 100 / len(fam), 1) if fam else None, "count": len(fam),
         "hint": f"{converted} of {len(fam)} quotations sent this FY (revisions counted once) became orders or were won"},
        {"key": "ftr", "label": "First-time billing accuracy", "unit": "%",
         "median": round(ftr_ok * 100 / len(fy_bills), 1) if fy_bills else None, "count": len(fy_bills),
         "hint": f"{ftr_ok} of {len(fy_bills)} bills this FY needed no credit note and were not cancelled"},
        {"key": "dso", "label": "Days sales outstanding (DSO)", "unit": "days", "median": dso, "count": len(bills),
         "hint": "Outstanding ÷ amount billed in the last 90 days × 90. Both include GST and are after credit notes"},
    ]}


# ------------------------------------------------------------------ P7 the month's exceptions log
def monthly(data, month=None, audit=None):
    month = month or date.today().isoformat()[:7]
    rows = []

    def add(when, what, kind, d, who, detail):
        if (when or "")[:7] == month:
            rows.append({"date": (when or "")[:10], "what": what, "kind": KIND_LABEL.get(kind, kind), "doc_no": d.get("doc_no") or "(draft)",
                         "party": _party(d), "by": who or "", "detail": detail or "", "_open": (kind, d.get("id"))})
    for b in data["bills"] + (data.get("proformas") or []):
        k = b.get("kind")
        if b.get("status") == "Cancelled":
            add(b.get("cancelled_on") or b.get("status_at"), "Cancelled", k, b, b.get("cancelled_by"), b.get("cancel_reason"))
    for o in data["orders"]:
        for h in o.get("amendment_history") or []:
            add(h.get("at") or h.get("on") or h.get("date"), "Order amended (reopened)", "order", o, h.get("by"), h.get("reason") or h.get("note"))
        if o.get("status") == "Cancelled":
            add(o.get("status_at") or o.get("updated_at"), "Cancelled", "order", o, o.get("status_by"), o.get("cancel_reason") or "")
    for p in data["pos"]:
        if p.get("margin_override") or p.get("override_reason"):
            add(p.get("updated_at"), "Margin override", "vendor_po", p, p.get("updated_by"), p.get("override_reason") or "")
        if p.get("status") == "Cancelled":
            add(p.get("status_at") or p.get("updated_at"), "Cancelled", "vendor_po", p, p.get("status_by"), p.get("cancel_reason") or "")
    for q in data.get("quotes") or []:
        for h in q.get("status_history") or []:
            if h.get("from") in ("Won", "Lost") and h.get("status") not in ("Won", "Lost"):
                add(h.get("at"), "Decided quotation reopened", "quote", q, h.get("by"), f"{h['from']} → {h['status']}")
    for kind, docs in (("quote", data.get("quotes")), ("order", data["orders"]), ("vendor_po", data["pos"]), ("credit_note", data["bills"]), ("vendor_bill", data.get("vbills")), ("vendor_payment", data.get("vpays"))):
        for d in docs or []:
            for h in d.get("approval_log") or []:
                if h.get("action") == "self-approved":
                    add(h.get("at"), "Approved by its own preparer", kind, d, h.get("by"), h.get("note"))
    for h in data.get("handoffs") or []:
        if h.get("status") == "Declined" and (h.get("at") or "")[:7] == month:
            rows.append({"date": h["at"][:10], "what": "Site request declined", "kind": "Site request", "doc_no": h["id"],
                         "party": h.get("project") or "", "by": h.get("by") or "", "detail": f"{h['label']}: {h.get('reason') or ''}"})
    for a in audit or []:
        if a.get("action") in ("sign_in_locked", "reset_user_pin", "forget_user_pc", "save_user", "sign_in_refused") and (a.get("t") or "")[:7] == month:
            rows.append({"date": a["t"][:10], "what": "User access changed", "kind": "", "doc_no": "", "party": a.get("target") or "",
                         "by": a.get("name") or "", "detail": a.get("action", "").replace("_", " ")})
    rows.sort(key=lambda r: r["date"], reverse=True)
    return rows


# ------------------------------------------------------------------ P2 one meaning per status
GLOSSARY = [
    ("Draft", "In preparation. Not issued and not numbered (bills), or not final (quotations)."),
    ("Sent", "Quotation submitted to the customer; decision awaited."),
    ("Under Negotiation", "The customer is discussing price or scope; a revision may follow."),
    ("On Hold", "The customer has paused the enquiry."),
    ("Revised", "Replaced by a newer revision (R1, R2 …); the newest revision carries the decision."),
    ("Won", "The customer accepted the quotation. Next: create the sales order from it."),
    ("Lost", "Not awarded by the customer. Record the reason for review."),
    ("Expired", "Past its validity date without a decision."),
    ("Open", "Sales order confirmed by the customer's PO; work, purchase and billing go on against it."),
    ("Partly billed", "Part of the order value has been billed; the balance is pending billing."),
    ("Fully billed", "The order has been billed in full."),
    ("Closed", "Completed: no further purchase or billing against it."),
    ("Cancelled", "Cancelled. Its number remains used and it cannot be reopened (bills), or it is retained for the record (orders, POs)."),
    ("Issued", "Final: numbered and posted to the accounts (tax documents) or issued to the other party (proforma, vendor PO). Locked."),
    ("Accepted", "The vendor has confirmed the purchase order."),
    ("Partly delivered", "Some of the material on the vendor PO has arrived."),
    ("Delivered", "All the material on the vendor PO has arrived. Next: bill the customer for it."),
    ("To issue", "Prepared, pending issue: not numbered and not posted to the accounts."),
    ("Unpaid", "Bill issued to a customer or booked from a vendor; unpaid and not due."),
    ("Partly paid", "Some of the bill has been paid."),
    ("Overdue", "Past the due date with a balance outstanding (receivable from the customer or payable to the vendor)."),
    ("Paid", "Fully paid (including TDS and adjusted advances). For a payment to a vendor: the bank account has been debited."),
    ("Received", "A payment from the customer, recorded here."),
    ("Booked", "A vendor bill accepted as payable, after verification against the PO and the goods receipt."),
    ("Disputed", "A vendor bill withheld from payment until the dispute is resolved (short supply, rate difference, incorrect GSTIN)."),
    ("Planned", "A billing milestone of the order that is not reached yet."),
    ("Done", "A billing milestone that is reached. Next: bill the customer for it."),
    ("Recorded", "Goods received, entered against the vendor PO. The PO status is updated from it."),
    ("Requested", "Bank guarantee requested from the bank, not issued yet."),
    ("Live", "Bank guarantee in force."),
    ("Released", "Bank guarantee returned by the beneficiary. The margin money is due back from the bank."),
    ("Invoked", "Bank guarantee claimed by the beneficiary."),
]


# ------------------------------------------------------------------ E1 documents point at the master record
PARTY_FIELDS = ("name", "gstin", "state_code", "address", "contact", "phone", "email")


def _pkey(name):
    """customer_key, also ignoring "and" / "&" (M/s A and Co = A & Co)"""
    return " ".join(w for w in masters.customer_key(name).split() if w not in ("and", "m", "s"))


def find_master(party, recs):
    if not party:
        return None
    if party.get("master_id"):
        for r in recs:
            if r.get("id") == party["master_id"]:
                return r
    g = (party.get("gstin") or "").strip().upper()
    if len(g) == 15:
        for r in recs:
            if (r.get("gstin") or "").strip().upper() == g:
                return r
    k = _pkey(party.get("name"))
    if k:
        for r in recs:
            if _pkey(r.get("name")) == k:
                return r
    return None


def link_party(doc, key, recs, is_draft):
    """Set party.master_id; for a draft, bring in master details that changed since the document was saved.
    Returns the list of fields refreshed (shown to the user), [] when nothing changed."""
    party = doc.get(key)
    if not isinstance(party, dict) or not party.get("name"):
        return []
    m = find_master(party, recs)
    if not m:
        party.pop("master_id", None)
        return []
    party["master_id"] = m["id"]
    if not is_draft:
        return []                                         # issued: keeps the details as they were on the day
    changed = []
    if (m.get("updated_at") or "") > (doc.get("updated_at") or ""):
        for f in PARTY_FIELDS:
            mv = (m.get(f) or "").strip() if isinstance(m.get(f), str) else m.get(f)
            if mv and mv != party.get(f):
                party[f] = mv
                changed.append(f)
    return changed


def unlinked(data, cust_recs, vend_recs):
    """Documents whose customer / vendor is not in the master lists (the short list to fix once)."""
    out = []
    for k, d in _docs(data):
        key = "vendor" if k in ("vendor_quote", "vendor_po", "vendor_bill", "vendor_payment") else "customer"
        p = d.get(key) or ({"name": d.get("customer_name")} if d.get("customer_name") else None)
        if not p or not p.get("name") or d.get("status") == "Cancelled":
            continue
        if not find_master(p, vend_recs if key == "vendor" else cust_recs):
            out.append({"kind": KIND_LABEL.get(k, k), "doc_no": d.get("doc_no") or d.get("quote_no") or "(draft)",
                        "date": d.get("date") or "", "party": p.get("name"), "gstin": p.get("gstin") or "",
                        "list": "Vendors" if key == "vendor" else "Customers", "_open": (k, d.get("id"))})
    return out


# ------------------------------------------------------------------ the same lists as reports (Reports page, Excel, CSV)
def _rep_exceptions(data, p):
    res = exceptions(data, data.get("settings") or {})
    rows = [{"what": res["labels"][e["type"]], "doc_no": e["doc_no"], "party": e["party"], "detail": e["detail"],
             "value": e["value"], "_open": (e["kind"], e["id"])} for e in res["rows"]]
    lim = res["limits"]
    return {"columns": [reports._col("what", "Exception"), reports._col("doc_no", "Document"), reports._col("party", "Customer / vendor"),
                        reports._col("detail", "Detail"), reports._col("value", "Value", "money")],
            "rows": rows, "totals": {},
            "note": f"Limits (Settings › Rules & Limits): margin below {lim['min_margin_pct']}%, bill not issued after "
                    f"{lim['tally_days']} days, delivered but not billed after {lim['unbilled_days']} days, payments overdue."}


def _rep_monthly(data, p):
    month = (p.get("from") or p.get("to") or date.today().isoformat())[:7]
    rows = monthly(data, month, data.get("audit"))
    return {"columns": [reports._col("date", "Date", "date"), reports._col("what", "Event"), reports._col("kind", "Document type"),
                        reports._col("doc_no", "Document"), reports._col("party", "Customer / vendor"), reports._col("by", "By"),
                        reports._col("detail", "Reason / detail")],
            "rows": rows, "totals": {},
            "note": f"{month}: overrides, cancellations and reopened documents, for the monthly review. "
                    "The From date picks the month."}


def _rep_unlinked(data, p):
    rows = unlinked(data, data.get("cust_recs") or [], data.get("vend_recs") or [])
    return {"columns": [reports._col("list", "Add to"), reports._col("party", "Customer / vendor"), reports._col("gstin", "GSTIN"),
                        reports._col("kind", "Document type"), reports._col("doc_no", "Document"), reports._col("date", "Date", "date")],
            "rows": rows, "totals": {},
            "note": "These documents name a customer or vendor that is not in Sales › Customers or Purchase › Vendors (matched by GSTIN or name). "
                    "Add each one to the master; the documents are linked to it automatically."}


for _k, _l, _h, _f in [("exceptions", "Open Exceptions", "Low margin, overdue payments, delivered but not billed, bills not issued", _rep_exceptions),
                       ("exceptions_month", "Monthly Exceptions Review", "Overrides, cancellations and reopened documents in a month", _rep_monthly),
                       ("unlinked", "Documents Without a Customer or Vendor", "Names that are not in the customer or vendor list", _rep_unlinked)]:
    if _k not in reports.RUN:
        reports.REPORTS.append((_k, _l, _h))
        reports.REPORT_LABEL[_k] = _l
        reports.RUN[_k] = _f


# ------------------------------------------------------------------ P1 Procure-to-Pay at a glance
def p2p(data, today=None):
    """Purchasing as one flow: what is at each step, oldest first."""
    today = today or date.today().isoformat()
    vq_by_so = {}
    for v in data.get("vqs") or []:
        if v.get("so_id"):
            vq_by_so.setdefault(v["so_id"], []).append(v)

    def item(kind, d, sub="", age_from=None):
        return {"kind": kind, "id": d["id"], "doc_no": d.get("doc_no") or "(draft)", "party": _party(d),
                "sub": sub, "value": str((d.get("totals") or {}).get("taxable") or "0"),
                "days": _days(age_from or d.get("status_at") or d.get("date") or d.get("created_at"), today),
                "approval": (d.get("approval") or {}).get("state") or "none"}
    to_buy, asked = [], []
    for o in data["orders"]:
        if o.get("status") in ("Cancelled", "Closed"):
            continue
        st = O.line_status(o, data["linked"].get(o["id"], []))
        n = [r for r in st["rows"] if r["type"] == "item" and D(r.get("to_buy") or 0) > 0]
        if not n:
            continue
        open_vq = [v for v in vq_by_so.get(o["id"], []) if v.get("status") in ("Received", "Under review", None, "")]
        x = item("order", o, f"{len(n)} line(s) to be purchased", o.get("date"))
        (asked if open_vq else to_buy).append({**x, "sub": x["sub"] + (f" · {len(open_vq)} vendor quote(s) in" if open_vq else "")})
    pos = [p for p in data["pos"] if p.get("status") != "Cancelled"]
    stages = [
        {"key": "to_buy", "label": "To be purchased", "hint": "Order lines with no purchase and no vendor quotation", "items": to_buy},
        {"key": "quotes", "label": "Vendor quotes received", "hint": "Compare the quotes and place the PO", "items": asked},
        {"key": "draft", "label": "PO in draft", "hint": "Prepared, pending issue (some pending approval)",
         "items": [item("vendor_po", p, "pending approval" if (p.get("approval") or {}).get("state") == "pending" else "")
                   for p in pos if (p.get("status") or "Draft") == "Draft"]},
        {"key": "issued", "label": "Issued", "hint": "Sent to the vendor, not yet accepted",
         "items": [item("vendor_po", p, f"issued {p.get('issued_on') or ''}") for p in pos if p.get("status") == "Issued"]},
        {"key": "delivery", "label": "Awaiting delivery", "hint": "Accepted or partly delivered",
         "items": [item("vendor_po", p, (p.get("delivery_date") and f"due {p['delivery_date']}") or p.get("status", ""))
                   for p in pos if p.get("status") in ("Accepted", "Partly delivered")]},
        {"key": "delivered", "label": "Delivered", "hint": "Material in: book the vendor's bill, bill the customer, then close the PO",
         "items": [item("vendor_po", p, f"order {p.get('so_no') or ''}") for p in pos if p.get("status") == "Delivered"]},
    ]
    # v2.16: the last step of Procure-to-Pay - vendor bills booked, not yet paid
    from . import payables as AP
    vb = {b["id"]: b for b in data.get("vbills") or []}
    topay = []
    for r in AP.payables(list(vb.values()), data.get("vpays") or [], today, debits=data.get("vdebits")):
        if D(r["balance"]) <= 0:
            continue
        b = vb[r["id"]]
        topay.append({"kind": "vendor_bill", "id": r["id"], "doc_no": r["doc_no"], "party": r["vendor"],
                      "sub": f"invoice {r['inv_no']} · " + (f"{r['days_overdue']} days overdue" if r["pay_status"] == "Overdue" else
                                                           "disputed" if r["pay_status"] == "Disputed" else f"due {_dmy(r['due_date'])}"),
                      "value": r["balance"], "days": _days(b.get("inv_date") or b.get("date"), today),
                      "approval": (b.get("approval") or {}).get("state") or "none"})
    stages.append({"key": "to_pay", "label": "Billed, payable", "hint": "Vendor bills booked and unpaid (value: outstanding, including GST)",
                   "items": topay})
    for s in stages:
        s["items"].sort(key=lambda r: -(r["days"] or 0))
        s["count"] = len(s["items"])
        s["value"] = str(sum((D(r["value"]) for r in s["items"]), Decimal(0)))
    closed = sum(1 for p in pos if p.get("status") == "Closed" and (p.get("status_at") or p.get("updated_at") or "")[:7] == today[:7])
    return {"stages": stages, "closed_month": closed}
