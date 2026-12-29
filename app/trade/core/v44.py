"""Apex v4.4: serial numbers, tenders / EMDs / bank guarantees, vendor debit notes, the lead pipeline,
project cost control. Pure functions; main.py does the file work.

Serial numbers      typed or scanned on goods received notes and delivery challans, one per unit. A serial is
                    received once (a recorded GRN), sent once (an issued / delivered challan), and can go back to the
                    vendor on a debit note. Products marked "Serial numbers: Yes" need one serial per unit.
Tenders             the bids UNT prepares: due date, EMD (paid, refund due, refunded, forfeited), result.
Bank guarantees     EMD / performance / advance / retention BGs: expiry, claim period, release, margin money.
Vendor debit notes  goods returned to a vendor, a rate difference, short supply: against a booked vendor bill. An
                    issued debit note lowers what is receivable on that bill (and the order's actual cost).
Leads               the pipeline before a quotation: stage, chance, expected month, next action; made into a quotation.
Project cost        per sales order: budget (the quoted cost of each line, plus labour / subcontract / freight / site
                    heads), committed (vendor POs issued), actual (vendor bills booked less debit notes, plus cost
                    entries), forecast at completion, margin planned vs forecast, billing milestones.
"""
import re
from datetime import date, datetime, timedelta
from decimal import Decimal

TWO = Decimal("0.01")


from core.num import D, r2     # noqa: E402,F401  (one copy for every module)


def s2(v):
    return str(r2(v))


from core.num import iso as _iso     # noqa: E402


def _date_ok(v):
    try:
        datetime.strptime(_iso(v), "%Y-%m-%d")
        return True
    except ValueError:
        return False


def clean_date(v, label):
    v = _iso(v).strip()
    if v and not _date_ok(v):
        raise ValueError(f"{label}: a date (YYYY-MM-DD).")
    return v


def money_in(v, label, allow_zero=True):
    s = str(v if v is not None else "").replace(",", "").replace("₹", "").strip()
    if not s:
        return "0.00"
    if not re.fullmatch(r"-?\d{1,12}(\.\d{1,2})?", s):
        raise ValueError(f"{label}: an amount in rupees, for example 125000.")
    d = D(s)
    if d < 0 or (d == 0 and not allow_zero):
        raise ValueError(f"{label}: must be more than zero." if not allow_zero else f"{label}: cannot be negative.")
    return s2(d)


def text(v, n=300):
    return re.sub(r"[\x00-\x08\x0b-\x1f]", "", str(v or "")).strip()[:n]


def days_to(iso, today=None):
    try:
        return (date.fromisoformat(_iso(iso)) - (today or date.today())).days
    except ValueError:
        return None


# ================================================================== SERIAL NUMBERS
_SPLIT = re.compile(r"[\s,;]+")


def parse_serials(v):
    """'A1, A2\nA3' or ['A1','A2'] -> ['A1','A2','A3'] (upper case, no repeats, kept in order)"""
    raw = v if isinstance(v, list) else _SPLIT.split(str(v or ""))
    out, seen = [], set()
    for s in raw:
        s = re.sub(r"[^A-Za-z0-9/_.\-]", "", str(s or "")).upper()[:40]
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out[:5000]


def needs_serials(it, products):
    """a product marked 'Serial numbers: Yes' (matched on model, else on the description)"""
    model = str(it.get("model") or "").strip().lower()
    desc = str(it.get("desc") or "").strip().lower()
    for p in products:
        if not str(p.get("serials") or "").strip().lower().startswith("y"):
            continue
        pm = str(p.get("model") or "").strip().lower()
        if (model and pm and model == pm) or (desc and desc == str(p.get("desc") or "").strip().lower()):
            return True
    return False


def serial_line_issues(items, products, what):
    """count of serials must equal the quantity: on every line that has serials, and on lines of tracked products"""
    issues = []
    for it in items:
        if it.get("type") == "section":
            continue
        q = D(it.get("qty"))
        sn = it.get("serials") or []
        if q != q.to_integral_value() and sn:
            issues.append(f"'{it.get('desc', '')[:40]}': serial numbers need a whole quantity.")
            continue
        if q != q.to_integral_value() and needs_serials(it, products):
            issues.append(f"'{it.get('desc', '')[:40]}': this product needs a serial number for each unit, so its quantity must be whole.")
            continue
        if (sn or (q > 0 and needs_serials(it, products))) and len(sn) != int(q):
            issues.append(f"'{it.get('desc', '')[:40]}': {len(sn)} serial number(s) for a quantity of {q.normalize():f} "
                          f"on this {what}: enter one per unit.")
    return issues


def _since(d, status):
    """the moment a document got this status, for two papers of one day"""
    return next((h.get("at") or "" for h in d.get("status_history") or [] if h.get("status") == status), "") or d.get("created_at") or ""


def serial_index(grns, dcs, dns):
    """serial -> its history: received (GRN), sent (challan), returned to vendor (debit note)"""
    idx = {}

    def add(sn, ev):
        idx.setdefault(sn, []).append(ev)
    for g in grns:
        if g.get("status") != "Recorded":
            continue
        for it in g.get("items") or []:
            for sn in it.get("serials") or []:
                add(sn, {"ev": "received", "date": g.get("date") or "", "at": _since(g, "Recorded"), "doc": "grn", "id": g["id"], "doc_no": g.get("doc_no") or "",
                         "party": (g.get("vendor") or {}).get("name") or "", "po_no": g.get("po_no") or "", "so_no": g.get("so_no") or "",
                         "desc": it.get("desc") or "", "make": it.get("make") or "", "model": it.get("model") or ""})
    for d in dcs:
        if d.get("status") not in ("Issued", "Delivered"):
            continue
        for it in d.get("items") or []:
            for sn in it.get("serials") or []:
                add(sn, {"ev": "sent", "date": d.get("date") or "", "at": _since(d, "Issued"), "doc": "dc", "id": d["id"], "doc_no": d.get("doc_no") or "",
                         "party": (d.get("customer") or {}).get("name") or "", "so_no": d.get("so_no") or "",
                         "site": (d.get("ship_to") or {}).get("address") if isinstance(d.get("ship_to"), dict) else d.get("ship_to") or "",
                         "desc": it.get("desc") or "", "make": it.get("make") or "", "model": it.get("model") or "",
                         "delivered_on": d.get("received_on") or ""})
    for n in dns:
        if n.get("status") != "Issued":
            continue
        for it in n.get("items") or []:
            for sn in it.get("serials") or []:
                add(sn, {"ev": "returned", "date": n.get("date") or "", "at": n.get("issued_at") or _since(n, "Issued"), "doc": "debit_note", "id": n["id"], "doc_no": n.get("doc_no") or "",
                         "party": (n.get("vendor") or {}).get("name") or "", "desc": it.get("desc") or ""})
    for v in idx.values():
        v.sort(key=lambda e: (e["date"], e["at"], {"received": 0, "sent": 1, "returned": 2}[e["ev"]]))
    return idx


def serial_state(events):
    last = events[-1]["ev"] if events else ""
    return {"received": "In stock", "sent": "With customer", "returned": "Returned to vendor"}.get(last, "")


def serial_conflicts(doc_kind, doc, idx):
    """what stops this GRN / challan / debit note: the serial is already in, already sent, not ours to return"""
    out, here = [], set()
    for it in doc.get("items") or []:
        for sn in it.get("serials") or []:
            if sn in here:
                out.append(f"Serial {sn} is there twice.")
                continue
            here.add(sn)
            ev = [e for e in idx.get(sn, []) if e["id"] != doc.get("id")]
            last = ev[-1]["ev"] if ev else ""
            if doc_kind == "grn" and last in ("received", "sent"):
                out.append(f"Serial {sn} is already recorded ({'in stock' if last == 'received' else 'sent'}: {ev[-1]['doc_no']}).")
            elif doc_kind == "dc" and last == "sent":
                out.append(f"Serial {sn} was already sent on challan {ev[-1]['doc_no']} to {ev[-1]['party']}.")
            elif doc_kind == "dc" and last == "returned":
                out.append(f"Serial {sn} was returned to the vendor on debit note {ev[-1]['doc_no']}.")
            elif doc_kind == "debit_note" and last != "received":
                out.append(f"Serial {sn} is not in stock, so it cannot be returned to the vendor"
                           + (f" (last: {ev[-1]['ev']} on {ev[-1]['doc_no']})." if ev else "."))
    return out[:20]


def serial_rows(idx, q="", limit=500):
    q = str(q or "").strip().upper()
    rows = []
    for sn, ev in idx.items():
        first = next((e for e in ev if e["ev"] == "received"), None)
        sent = next((e for e in reversed(ev) if e["ev"] == "sent"), None)
        desc = (first or sent or ev[0]).get("desc", "")
        model = (first or sent or ev[0]).get("model", "")
        hay = " ".join([sn, desc, model, (first or {}).get("party", ""), (sent or {}).get("party", ""),
                        (first or {}).get("doc_no", ""), (sent or {}).get("doc_no", ""), (sent or {}).get("so_no", "")]).upper()
        if q and q not in hay:
            continue
        rows.append({"serial": sn, "desc": desc, "make": (first or sent or ev[0]).get("make", ""), "model": model,
                     "state": serial_state(ev), "received_on": (first or {}).get("date", ""), "grn": (first or {}).get("doc_no", ""),
                     "vendor": (first or {}).get("party", ""), "sent_on": (sent or {}).get("date", ""), "dc": (sent or {}).get("doc_no", ""),
                     "customer": (sent or {}).get("party", ""), "so_no": (sent or {}).get("so_no", ""),
                     "dc_id": (sent or {}).get("id", ""), "grn_id": (first or {}).get("id", ""), "events": ev})
    rows.sort(key=lambda r: (r["sent_on"] or r["received_on"]), reverse=True)
    return rows[:limit]


# ================================================================== TENDERS, EMDs, BANK GUARANTEES
TENDER_STATUSES = ["Preparing", "Submitted", "Technical opened", "Financial opened", "Won", "Lost", "Not bidding", "Cancelled"]
EMD_MODES = ["None", "Exempt (MSE)", "Online", "Demand draft", "Bank guarantee", "Fixed deposit"]
EMD_STATUSES = ["Not needed", "Payable", "Paid", "Refund due", "Refunded", "Adjusted", "Forfeited"]
PORTALS = ["CPPP", "GeM", "AP eProcurement", "TS eProcurement", "IREPS", "Email / offline", "Other"]
BG_KINDS = ["EMD", "Performance", "Advance payment", "Retention", "Other"]
BG_STATUSES = ["Requested", "Live", "Released", "Invoked", "Cancelled"]


def tender_now(t):
    """A tender saved before 1.0.5 says "To pay" where it is now "Payable"."""
    return {**t, "emd_status": "Payable"} if t and t.get("emd_status") == "To pay" else t


def clean_tender(t):
    t = dict(tender_now(t))
    for k, n in (("title", 300), ("nit_no", 120), ("organisation", 200), ("department", 200), ("owner", 80),
                 ("location", 200), ("emd_ref", 120), ("notes", 3000), ("lost_reason", 300), ("bid_time", 10), ("result_note", 300)):
        t[k] = text(t.get(k), n)
    for k, lbl in (("bid_due", "Bid due date"), ("prebid", "Pre-bid meeting"), ("published", "Published on"),
                   ("emd_paid_on", "EMD paid on"), ("emd_refund_due", "EMD refund due"), ("emd_refunded_on", "EMD refunded on"),
                   ("result_on", "Result on")):
        t[k] = clean_date(t.get(k), lbl)
    for k, lbl in (("est_value", "Estimated value"), ("emd_amount", "EMD amount"), ("tender_fee", "Tender fee"),
                   ("our_bid", "Our bid value"), ("l1_value", "L1 value")):
        t[k] = money_in(t.get(k), lbl)
    t["portal"] = t.get("portal") if t.get("portal") in PORTALS else "Other"
    t["status"] = t.get("status") if t.get("status") in TENDER_STATUSES else "Preparing"
    t["emd_mode"] = t.get("emd_mode") if t.get("emd_mode") in EMD_MODES else ("None" if D(t["emd_amount"]) == 0 else "Online")
    est = t.get("emd_status") if t.get("emd_status") in EMD_STATUSES else ""
    if not est:
        est = "Not needed" if D(t["emd_amount"]) == 0 or t["emd_mode"] in ("None", "Exempt (MSE)") else "Payable"
    t["emd_status"] = est
    if not t["title"] and not t["nit_no"]:
        raise ValueError("Enter the tender's title or its NIT / bid number.")
    if not t["organisation"]:
        raise ValueError("Enter the organisation that floated the tender.")
    if est == "Refunded" and not t["emd_refunded_on"]:
        t["emd_refunded_on"] = date.today().isoformat()
    if t["status"] in ("Lost", "Cancelled", "Not bidding") and est == "Paid":
        t["emd_status"] = "Refund due"
    if t["emd_status"] == "Refund due" and not t["emd_refund_due"]:
        t["emd_refund_due"] = (date.today() + timedelta(days=30)).isoformat()
    return t


def tender_flags(t, today=None):
    t, out = tender_now(t), []
    dd = days_to(t.get("bid_due"), today)
    if t.get("status") == "Preparing" and dd is not None:
        if dd < 0:
            out.append(("bad", "Bid due date has passed"))
        elif dd <= 7:
            out.append(("warn", f"Bid due in {dd} day{'s' if dd != 1 else ''}"))
    if t.get("emd_status") == "Payable" and t.get("status") == "Preparing":
        out.append(("warn", "EMD payable"))
    if t.get("emd_status") == "Refund due":
        rd = days_to(t.get("emd_refund_due"), today)
        out.append(("bad" if rd is not None and rd < 0 else "warn",
                    f"EMD refund overdue by {-rd} days" if rd is not None and rd < 0 else "EMD refund due"))
    return out


def clean_bg(g):
    g = dict(g)
    for k, n in (("bg_no", 80), ("bank", 120), ("branch", 120), ("beneficiary", 200), ("so_no", 60), ("tender_no", 120),
                 ("notes", 3000), ("purpose", 300), ("invoked_note", 300)):
        g[k] = text(g.get(k), n)
    for k, lbl in (("issued_on", "Issued on"), ("expiry", "Expiry date"), ("claim_until", "Claim period ends"),
                   ("release_due", "Release expected on"), ("released_on", "Released on")):
        g[k] = clean_date(g.get(k), lbl)
    for k, lbl in (("amount", "BG amount"), ("margin_amount", "Margin money"), ("charges", "Bank charges")):
        g[k] = money_in(g.get(k), lbl)
    g["kind"] = g.get("kind") if g.get("kind") in BG_KINDS else "Performance"
    g["status"] = g.get("status") if g.get("status") in BG_STATUSES else "Live"
    if not g["beneficiary"]:
        raise ValueError("Enter the beneficiary (who holds the guarantee).")
    if D(g["amount"]) <= 0:
        raise ValueError("BG amount: must be more than zero.")
    if g["status"] in ("Live", "Released", "Invoked"):
        if not g["bg_no"]:
            raise ValueError("Enter the BG number from the bank.")
        if not g["expiry"]:
            raise ValueError("Enter the expiry date.")
    if g["expiry"] and g["issued_on"] and g["expiry"] < g["issued_on"]:
        raise ValueError("The expiry date is before the issue date.")
    if g["claim_until"] and g["expiry"] and g["claim_until"] < g["expiry"]:
        raise ValueError("The claim period cannot end before the expiry date.")
    if g["status"] == "Released" and not g["released_on"]:
        g["released_on"] = date.today().isoformat()
    return g


def bg_flags(g, today=None):
    out = []
    if g.get("status") != "Live":
        return out
    ex = days_to(g.get("expiry"), today)
    cl = days_to(g.get("claim_until") or g.get("expiry"), today)
    rd = days_to(g.get("release_due"), today)
    if ex is not None and ex < 0:
        if cl is not None and cl >= 0:
            out.append(("warn", f"Expired; claim period ends in {cl} days"))
        else:
            out.append(("bad", "Expired and past its claim period: obtain the original guarantee and close it with the bank"))
    elif ex is not None and ex <= 30:
        out.append(("warn", f"Expires in {ex} days: extend or obtain release"))
    if rd is not None and rd < 0:
        out.append(("bad", f"Release was due {-rd} days ago: ask the customer to release it"))
    return out


def bg_summary(bgs, tenders, today=None):
    live = [g for g in bgs if g.get("status") == "Live"]
    t = today or date.today()
    soon = [g for g in live if (days_to(g.get("expiry"), t) is not None and days_to(g.get("expiry"), t) <= 30)]
    emd_out = [x for x in tenders if x.get("emd_status") in ("Paid", "Refund due")]
    return {"live": len(live), "live_amount": s2(sum((D(g.get("amount")) for g in live), Decimal(0))),
            "margin_locked": s2(sum((D(g.get("margin_amount")) for g in live), Decimal(0))),
            "expiring_30": len(soon), "emd_out": len(emd_out),
            "emd_out_amount": s2(sum((D(x.get("emd_amount")) for x in emd_out), Decimal(0))),
            "emd_refund_overdue": sum(1 for x in tenders if x.get("emd_status") == "Refund due"
                                      and (days_to(x.get("emd_refund_due"), t) or 0) < 0)}


# ================================================================== VENDOR DEBIT NOTES
DN_REASONS = ["Goods returned", "Rate difference", "Short supply", "Damaged / rejected", "Other"]
DN_STATUSES = ["Draft", "Issued", "Cancelled"]


def clean_dn(n):
    n = dict(n)
    n["reason"] = n.get("reason") if n.get("reason") in DN_REASONS else "Other"
    n["notes"] = text(n.get("notes"), 2000)
    n["date"] = clean_date(n.get("date") or date.today().isoformat(), "Date")
    items, tax, gst = [], Decimal(0), Decimal(0)
    for it in n.get("items") or []:
        if not isinstance(it, dict):
            continue
        q, rate, g = D(it.get("qty")), D(it.get("rate")), D(it.get("gst_pct"))
        if q < 0 or rate < 0 or g < 0 or g > 40:
            raise ValueError("Debit note lines: quantity, rate and GST % cannot be negative (GST at most 40%).")
        if not text(it.get("desc")) and q == 0 and rate == 0:
            continue
        val = r2(q * rate)
        tg = r2(val * g / 100)
        tax += val
        gst += tg
        items.append({"desc": text(it.get("desc"), 300), "hsn": text(it.get("hsn"), 12), "qty": f"{q.normalize():f}",
                      "unit": text(it.get("unit") or "Nos", 12), "rate": s2(rate), "gst_pct": f"{g.normalize():f}",
                      "taxable": s2(val), "gst": s2(tg), "serials": parse_serials(it.get("serials")),
                      "make": text(it.get("make"), 60), "model": text(it.get("model"), 60)})
    n["items"] = items
    n["taxable"], n["gst"] = s2(tax), s2(gst)
    n["total"] = s2(tax + gst)
    n["status"] = n.get("status") if n.get("status") in DN_STATUSES else "Draft"
    return n


def dn_total(n):
    return D(n.get("taxable")) + D(n.get("gst"))


def debits_by_bill(dns, exclude_id=None):
    out = {}
    for n in dns:
        if n.get("status") == "Issued" and n.get("bill_id") and n.get("id") != exclude_id:
            out[n["bill_id"]] = out.get(n["bill_id"], Decimal(0)) + dn_total(n)
    return out


# ================================================================== PROJECT COST CONTROL
HEADS = ["Material", "Labour", "Subcontract", "Freight", "Site expenses", "Other"]
OTHER_HEADS = HEADS[1:]
MS_STATUSES = ["Planned", "Done", "Billed"]


def clean_project(p):
    p = dict(p)
    bud = {}
    for h in OTHER_HEADS:
        bud[h] = money_in((p.get("budget") or {}).get(h), f"Budget for {h.lower()}")
    p["budget"] = bud
    costs = []
    for c in p.get("costs") or []:
        if not isinstance(c, dict):
            continue
        amt = money_in(c.get("amount"), "Cost amount")
        if D(amt) == 0 and not text(c.get("desc")):
            continue
        head = c.get("head") if c.get("head") in OTHER_HEADS else "Other"
        costs.append({"id": text(c.get("id"), 40) or _uid(), "date": clean_date(c.get("date") or date.today().isoformat(), "Cost date"),
                      "head": head, "desc": text(c.get("desc"), 300), "party": text(c.get("party"), 200),
                      "ref": text(c.get("ref"), 80), "amount": amt, "by": text(c.get("by"), 80), "at": text(c.get("at"), 30)})
    costs.sort(key=lambda c: c["date"])
    p["costs"] = costs[-2000:]
    ms = []
    for m in p.get("milestones") or []:
        if not isinstance(m, dict) or not text(m.get("name")):
            continue
        st = m.get("status") if m.get("status") in MS_STATUSES else "Planned"
        ms.append({"id": text(m.get("id"), 40) or _uid(), "name": text(m.get("name"), 200), "due": clean_date(m.get("due"), "Milestone due date"),
                   "pct": str(max(0, min(100, int(D(m.get("pct")))))) if str(m.get("pct") or "").strip() else "",
                   "amount": money_in(m.get("amount"), "Milestone billing amount"), "status": st,
                   "done_on": clean_date(m.get("done_on"), "Milestone done on") or (date.today().isoformat() if st != "Planned" else ""),
                   "note": text(m.get("note"), 300)})
    ms.sort(key=lambda m: (m["due"] or "9999", m["name"]))
    p["milestones"] = ms[:200]
    p["notes"] = text(p.get("notes"), 3000)
    p["contingency_pct"] = str(max(0, min(50, int(D(p.get("contingency_pct") or 0)))))
    return p


def _uid():
    import uuid
    return uuid.uuid4().hex[:12]


from core.calc import compute   # noqa: E402
from core.orders import cost_to_buy, line_net   # noqa: E402  (the same net value every report uses)


def _material_head(order, items, linked, vbills, dns):
    """Material: budget = quoted cost of each line; committed = vendor POs issued; actual = bills booked less
    debit notes; forecast = the larger of committed and actual, plus the quoted cost of lines pending purchase"""
    mat_budget = sum((D(it.get("cost")) * D(it.get("qty")) for it in items), Decimal(0))
    pos = [d for d in linked if d.get("kind") == "vendor_po" and (d.get("status") or "Draft") not in ("Draft", "Cancelled")]
    bought = {}
    po_val = Decimal(0)
    from .purchase import _order_factor
    for d in pos:
        less = _order_factor(d)                          # the discount on the whole order
        for it in d.get("items") or []:
            if it.get("type") == "section":
                continue
            v = line_net(it) * less
            po_val += v
            if it.get("so_line"):
                bought[it["so_line"]] = bought.get(it["so_line"], Decimal(0)) + D(it.get("qty"))
    po_ids = {d["id"] for d in pos}
    my_bills = [b for b in vbills if b.get("status") in ("Booked", "Disputed") and (b.get("po_id") in po_ids or b.get("so_id") == order["id"])]
    booked = sum((D(b.get("taxable") or (b.get("totals") or {}).get("taxable")) for b in my_bills), Decimal(0))
    bill_ids = {b["id"] for b in my_bills}
    debited = sum((D(n.get("taxable")) for n in dns if n.get("status") == "Issued" and n.get("bill_id") in bill_ids), Decimal(0))
    unbought = cost_to_buy(items, bought)
    mat_actual = booked - debited
    mat_forecast = bought_cost(po_val, booked, debited) + unbought
    return mat_budget, {"head": "Material", "budget": s2(mat_budget), "committed": s2(po_val), "actual": s2(mat_actual),
                        "forecast": s2(mat_forecast), "note": "Budget: quoted cost of each line. Committed: vendor POs issued. "
                        "Actual: vendor bills booked, less debit notes."}


def bought_cost(ordered, booked, back):
    """What is bought will cost: the orders, or the bills when they came to more, less what vendors gave back (the order profit report says the same)"""
    return max(ordered, booked) - back


def _other_heads(bud, costs):
    """Labour, Subcontract, ...: budget as set; committed = actual = the costs entered; forecast = the larger"""
    out = []
    for h in OTHER_HEADS:
        b = D(bud.get(h))
        a = sum((D(c.get("amount")) for c in costs if c.get("head") == h), Decimal(0))
        out.append({"head": h, "budget": s2(b), "committed": s2(a), "actual": s2(a), "forecast": s2(max(b, a)), "note": ""})
    return out


def _due_count(ms, t):
    return sum(1 for m in ms if m.get("status") == "Planned" and m.get("due") and m["due"] < t)


def _over_budget(heads):
    return [h["head"] for h in heads if D(h["budget"]) and D(h["forecast"]) > D(h["budget"])]


def _pct(a, b):
    return s2(a / b * 100) if b else ""


def project_view(order, proj, linked, vbills, dns, bills_issued, today=None):
    """budget / committed / actual / forecast by head, margins, milestones, for one sales order"""
    items = [it for it in order.get("items") or [] if it.get("type") != "section"]
    sell = D(compute(dict(order, tax_mode="INTRA"))["taxable"])                # after the discount on the whole order
    mat_budget, mat = _material_head(order, items, linked, vbills, dns)
    proj = proj or {}
    bud = proj.get("budget") or {}
    costs = proj.get("costs") or []
    heads = [mat] + _other_heads(bud, costs)
    tb, tf, ta, tc = (sum((D(h[k]) for h in heads), Decimal(0)) for k in ("budget", "forecast", "actual", "committed"))
    cont = D(proj.get("contingency_pct") or 0)
    billed = sum((D((b.get("totals") or {}).get("taxable")) * (-1 if b.get("kind") == "credit_note" else 1) for b in bills_issued), Decimal(0))
    ms = proj.get("milestones") or []
    t = (today or date.today()).isoformat()
    plan_m, fc_m = sell - tb, sell - tf
    for h in heads:
        h["variance"] = s2(D(h["budget"]) - D(h["forecast"]))
        h["used_pct"] = str(int(D(h["actual"]) / D(h["budget"]) * 100)) if D(h["budget"]) else ""
    so_head = {"so_id": order["id"], "doc_no": order.get("doc_no") or "", "customer": (order.get("customer") or {}).get("name") or "",
               "status": order.get("status") or "", "date": order.get("date") or ""}
    return {**so_head, "sell": s2(sell),
            "budget": s2(tb), "committed": s2(tc), "actual": s2(ta), "forecast": s2(tf),
            "contingency": s2(tb * cont / 100), "plan_margin": s2(plan_m), "plan_pct": _pct(plan_m, sell),
            "fc_margin": s2(fc_m), "fc_pct": _pct(fc_m, sell), "variance": s2(fc_m - plan_m),
            "billed": s2(billed), "billed_pct": _pct(billed, sell),
            "cost_pct": _pct(ta, tf), "heads": heads,
            "no_cost": not mat_budget and bool(items),
            "milestones_due": _due_count(ms, t), "milestones": ms, "costs": costs, "over_budget": _over_budget(heads)}
