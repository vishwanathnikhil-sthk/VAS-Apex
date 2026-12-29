"""
Apex v4.0 helpers (pure functions; main.py reads and writes the files):
  price_history      what an item was last quoted / ordered at, and what it last cost from a vendor
  follow-ups         quotations with a follow-up date due (and sent ones never followed up)
  templates          reusable sets of quotation lines
  customer timeline  every document for one customer, newest first, plus notes
  statement          a customer's account: bills, credit notes, payments, running balance
  reminders          a polite payment reminder for one overdue bill (or all of a customer's)
  email draft        an .eml file marked X-Unsent, which Outlook / Mail opens as a new message to send
  reports            Planned vs Actual Margin, Salesperson Summary
"""
import os
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from email.message import EmailMessage
from email.utils import formatdate

from core.orders import D, cost_to_buy, r2, line_net, _first
from core import billing
from core.calc import compute

WORD = re.compile(r"[a-z0-9]+")


def _key(text):
    return " ".join(WORD.findall(str(text or "").lower()))


def _match(it, desc_key, model_key):
    """Same item: same model number when both have one, otherwise the same first line of description."""
    m = _key(it.get("model"))
    if model_key and m:
        return m == model_key
    return bool(desc_key) and _key(_first(it)) == desc_key


def price_history(desc, model, quotes, orders, pos, vqs, limit=6):
    dk, mk = _key(str(desc or "").split("\n")[0][:140]), _key(model)
    if not dk and not mk:
        return {"sold": [], "bought": []}
    sold, bought = [], []
    for kind, docs in (("Quotation", quotes), ("Sales order", orders)):
        for d in docs:
            if d.get("status") in ("Cancelled",):
                continue
            for it in d.get("items") or []:
                if it.get("type") == "section" or not _match(it, dk, mk):
                    continue
                q = D(it.get("qty"))
                sold.append({"kind": kind, "doc_no": d.get("quote_no") or d.get("doc_no") or "", "date": d.get("date") or "",
                             "party": (d.get("customer") or {}).get("name") or "", "status": d.get("status") or "",
                             "rate": str(r2(D(it.get("rate")))), "disc_pct": str(it.get("disc_pct") or ""),
                             "net": str(r2(line_net(it) / q)) if q else "0", "cost": str(it.get("cost") or ""),
                             "id": d.get("id"), "doc_kind": "quote" if kind == "Quotation" else "so"})
    for kind, docs in (("Vendor PO", pos), ("Vendor quote", vqs)):
        for d in docs:
            if d.get("status") in ("Cancelled", "Rejected"):
                continue
            for it in d.get("items") or []:
                if it.get("type") == "section" or not _match(it, dk, mk):
                    continue
                q = D(it.get("qty"))
                bought.append({"kind": kind, "doc_no": d.get("doc_no") or "", "date": d.get("date") or "",
                               "party": (d.get("vendor") or {}).get("name") or "", "status": d.get("status") or "",
                               "rate": str(r2(D(it.get("rate")))), "net": str(r2(line_net(it) / q)) if q else "0",
                               "id": d.get("id"), "doc_kind": "po" if kind == "Vendor PO" else "vq"})
    sold.sort(key=lambda r: r["date"], reverse=True)
    bought.sort(key=lambda r: r["date"], reverse=True)
    out = {"sold": sold[:limit], "bought": bought[:limit]}
    if bought:
        try:
            age = (date.today() - date.fromisoformat(str(bought[0]["date"])[:10])).days
        except ValueError:
            age = None
        out["cost_age_days"] = age
    return out


# ------------------------------------------------------------------ follow-ups
OPEN_Q = ("Sent", "Under Negotiation", "On Hold")


def follow_ups(quotes, today=None, quiet_days=14):
    """Quotations to follow up: a follow-up date that is due, or sent and untouched for `quiet_days`."""
    today = today or date.today().isoformat()
    quiet = (date.fromisoformat(today) - timedelta(days=quiet_days)).isoformat()
    latest = {}
    for q in quotes:
        b = q.get("base_no") or q.get("id")
        if b not in latest or (q.get("rev") or 0) > (latest[b].get("rev") or 0):
            latest[b] = q
    rows = []
    for q in latest.values():
        st = q.get("status") or "Draft"
        if st not in OPEN_Q:
            continue
        fu = (q.get("follow_up") or "")[:10]
        last = (q.get("status_at") or q.get("updated_at") or q.get("date") or "")[:10]
        if fu and fu <= today:
            why = "Follow-up due" if fu == today else f"Follow-up overdue since {_d(fu)}"
        elif not fu and last and last <= quiet:
            why = f"Sent, no follow-up set, quiet since {_d(last)}"
        else:
            continue
        rows.append({"id": q.get("id"), "quote_no": q.get("quote_no") or "", "customer": (q.get("customer") or {}).get("name") or "",
                     "subject": q.get("subject") or "", "status": st, "follow_up": fu, "note": q.get("follow_note") or "",
                     "value": (q.get("totals") or {}).get("grand_total") or "0", "why": why,
                     "owner": q.get("created_by") or "", "contact": (q.get("customer") or {}).get("phone") or ""})
    rows.sort(key=lambda r: (r["follow_up"] or "9999", r["quote_no"]))
    return rows


# ------------------------------------------------------------------ customer timeline + statement
def _cname(d, who="customer"):
    return str(((d.get(who) or {}).get("name")) or "").strip()


def same_customer(a, b):
    return bool(_key(a)) and (_key(a) == _key(b) or billing.party_name_key(a) == billing.party_name_key(b))      # A & B is A and B


def customer_docs(name, data):
    """Everything for one customer: [{date, kind, label, doc_no, amount, status, id, open}]"""
    rows = []
    add = lambda d, kind, label, amt, opener: rows.append({
        "date": d.get("date") or "", "kind": kind, "label": label, "doc_no": d.get("quote_no") or d.get("doc_no") or "Draft",
        "amount": str(amt), "status": d.get("status") or "Draft", "id": d.get("id"), "open": opener,
        "subject": d.get("subject") or d.get("so_no") or ""})
    for q in data.get("quotes") or []:
        if same_customer(_cname(q), name):
            add(q, "quote", "Quotation", (q.get("totals") or {}).get("grand_total") or "0", "quote")
    for o in data.get("orders") or []:
        if same_customer(_cname(o), name):
            add(o, "so", "Sales order", (o.get("totals") or {}).get("grand_total") or "0", "so")
    lab = {"proforma": "Proforma invoice", "invoice": "Tax invoice", "ra_bill": "RA bill", "credit_note": "Credit note"}
    for b in (data.get("bills") or []) + (data.get("proformas") or []):
        if same_customer(_cname(b), name) and b.get("kind") in lab:
            amt = (b.get("abstract") or {}).get("net_payable") if b.get("kind") == "ra_bill" else (b.get("totals") or {}).get("grand_total")
            add(b, b["kind"], lab[b["kind"]], amt or "0", b["kind"])
    for r in data.get("receipts") or []:
        if same_customer(_cname(r), name):
            add(r, "receipt", "Payment received", r.get("amount") or "0", "receipt")
    for c in data.get("dcs") or []:
        if same_customer(_cname(c), name):
            add(c, "dc", "Delivery challan", c.get("total_value") or "0", "dc")
    rows.sort(key=lambda r: (r["date"], r["doc_no"]), reverse=True)
    return rows


def customer_summary(name, data, credit_limit=""):
    docs = customer_docs(name, data)
    qv = sum((D(r["amount"]) for r in docs if r["kind"] == "quote" and r["status"] not in ("Draft", "Revised", "Cancelled")), Decimal(0))
    won = sum((D(r["amount"]) for r in docs if r["kind"] == "quote" and r["status"] == "Won"), Decimal(0))
    ov = sum((D(r["amount"]) for r in docs if r["kind"] == "so" and r["status"] != "Cancelled"), Decimal(0))
    rec = [r for r in billing.receivables(data.get("bills") or [], data.get("receipts") or []) if same_customer(r["customer"], name)]
    billed = sum((D(r["amount"]) for r in rec), Decimal(0))
    outstanding = sum((D(r["balance"]) for r in rec), Decimal(0))
    overdue = sum((D(r["balance"]) for r in rec if r["days_overdue"] > 0), Decimal(0))
    got = sum((D(r["amount"]) for r in docs if r["kind"] == "receipt" and r["status"] != "Cancelled"), Decimal(0))
    lim = D(credit_limit)
    return {"quoted": str(r2(qv)), "won": str(r2(won)), "ordered": str(r2(ov)), "billed": str(r2(billed)),
            "received": str(r2(got)), "outstanding": str(r2(outstanding)), "overdue": str(r2(overdue)),
            "credit_limit": str(r2(lim)) if lim else "", "credit_left": str(r2(lim - outstanding)) if lim else "",
            "docs": docs}


def credit_check(name, data, credit_limit, adding=Decimal(0)):
    """None if fine (or no limit), else a sentence for the person saving the order / bill."""
    lim = D(credit_limit)
    if lim <= 0 or not name:
        return None
    rec = [r for r in billing.receivables(data.get("bills") or [], data.get("receipts") or []) if same_customer(r["customer"], name)]
    out = sum((D(r["balance"]) for r in rec), Decimal(0))
    if out + D(adding) <= lim:
        return None
    return (f"{name} has an outstanding balance of ₹{_money(out)} against a credit limit of ₹{_money(lim)}"
            + (f"; this document adds ₹{_money(adding)}" if D(adding) else "") + ".")


def _money(v):
    v = r2(D(v))
    s = f"{abs(v):.2f}"
    ip, fp = s.split(".")
    if len(ip) > 3:
        head, tail = ip[:-3], ip[-3:]
        head = ",".join([head[max(i - 2, 0):i] for i in range(len(head), 0, -2)][::-1])
        ip = head + "," + tail
    return ("-" if v < 0 else "") + ip + "." + fp


def statement(name, data, since="", until=""):
    """Debits: tax invoices / RA bills (net payable). Credits: credit notes, payments received (incl. TDS),
    advances adjusted. Opening balance = everything before `since`."""
    until = until or date.today().isoformat()
    ent = []
    bills = data.get("bills") or []
    for b in bills:
        if not same_customer(_cname(b), name) or b.get("status") != "Issued":
            continue
        if b.get("kind") in ("invoice", "ra_bill"):
            amt = D((b.get("abstract") or {}).get("net_payable")) if b["kind"] == "ra_bill" else D((b.get("totals") or {}).get("grand_total"))
            if b["kind"] == "ra_bill":                     # the advance recovered here was credited in full when it was received
                amt += D((b.get("abstract") or {}).get("recovery"))
            ent.append({"date": b.get("date") or "", "doc": b.get("doc_no") or "", "kind": "RA bill" if b["kind"] == "ra_bill" else "Tax invoice",
                        "debit": amt, "credit": Decimal(0),
                        "due": b.get("due_date") or billing.due_date(b.get("date"), b.get("pay_days") or 30)})
            adj = sum((D(a.get("amount")) for a in b.get("advance_adjustments") or []), Decimal(0))
            if adj:                                        # for reading only: the receipt itself is the credit
                ent.append({"date": b.get("date") or "", "doc": b.get("doc_no") or "", "kind": f"Of this, ₹ {_money(adj)} was paid in advance",
                            "debit": Decimal(0), "credit": Decimal(0), "due": "", "memo": True})
        elif b.get("kind") == "credit_note":
            ent.append({"date": b.get("date") or "", "doc": b.get("doc_no") or "", "kind": "Credit note",
                        "debit": Decimal(0), "credit": D((b.get("totals") or {}).get("grand_total")), "due": ""})
    for r in data.get("receipts") or []:
        if not same_customer(_cname(r), name) or r.get("status") == "Cancelled":
            continue
        tds = sum((D(a.get("tds")) for a in r.get("allocations") or []), Decimal(0))
        ent.append({"date": r.get("date") or "", "doc": r.get("doc_no") or "", "kind": "Payment received" + (f" ({r.get('mode')})" if r.get("mode") else ""),
                    "debit": Decimal(0), "credit": D(r.get("amount")) + tds, "due": ""})
    ent.sort(key=lambda e: (e["date"], 0 if e["debit"] or e.get("memo") else 1))
    opening = sum((e["debit"] - e["credit"] for e in ent if since and e["date"] < since), Decimal(0))
    bal, rows = opening, []
    for e in ent:
        if (since and e["date"] < since) or e["date"] > until:
            continue
        bal += e["debit"] - e["credit"]
        rows.append({"date": e["date"], "doc": e["doc"], "kind": e["kind"], "debit": str(r2(e["debit"])),
                     "credit": str(r2(e["credit"])), "balance": str(r2(bal)), "due": e["due"]})
    rec = [r for r in billing.receivables(bills, data.get("receipts") or [], until) if same_customer(r["customer"], name)]
    overdue = sum((D(r["balance"]) for r in rec if r["days_overdue"] > 0), Decimal(0))
    return {"from": since, "to": until, "opening": str(r2(opening)), "rows": rows, "closing": str(r2(bal)),
            "overdue": str(r2(overdue))}


# ------------------------------------------------------------------ reminders and email drafts
def reminder_text(rows, customer, company, tone="polite"):
    """rows: receivables rows for one customer (overdue ones first)."""
    rows = [r for r in rows if D(r.get("balance")) > 0]
    total = sum((D(r["balance"]) for r in rows), Decimal(0))
    lines = [f"- {r.get('doc_no')} dated {_d(r.get('date'))}: ₹{_money(r['balance'])} "
             f"({'due ' + _d(r.get('due_date')) if not r.get('days_overdue') else str(r['days_overdue']) + ' days overdue'})"
             for r in rows]
    if not rows:
        return {"subject": "", "body": "", "total": "0.00", "count": 0}
    who = (customer or {}).get("contact") or "Sir / Madam"
    firm = "" if tone == "polite" else "\nAs these are now well past due, we request payment within 7 days.\n"
    subject = f"Payment reminder - ₹{_money(total)} outstanding" + (f" ({rows[0].get('doc_no')})" if len(rows) == 1 else "")
    body = (f"Dear {who},\n\nGreetings from {company}.\n\nThis is a gentle reminder that the following "
            f"{'bill is' if len(rows) == 1 else 'bills are'} outstanding in our books of account:\n\n" + "\n".join(lines) +
            f"\n\nTotal outstanding: ₹{_money(total)}\n{firm}\nIf the payment has already been made, please share the "
            f"UTR / reference so that we can update our records. Thank you for your continued support.\n\n"
            f"Regards,\n{company}")
    return {"subject": subject, "body": body, "total": str(r2(total)), "count": len(rows)}


def _d(iso):
    try:
        return datetime.strptime(str(iso)[:10], "%Y-%m-%d").strftime("%d-%b-%Y")
    except Exception:
        return str(iso or "")


def write_eml(path, to, subject, body, attachments=(), sender=""):
    """A draft email: X-Unsent makes Outlook open it as a new message (with the PDF attached) to check and send."""
    one = lambda v: " ".join(str(v or "").split())  # noqa: E731 - a line break in an address or a subject is not allowed
    m = EmailMessage()
    m["To"] = one(to)
    if sender:
        m["From"] = one(sender)
    m["Subject"] = one(subject)
    m["Date"] = formatdate(localtime=True)
    m["X-Unsent"] = "1"
    m.set_content(body)
    for a in attachments or []:
        if a and os.path.exists(a):
            with open(a, "rb") as f:
                m.add_attachment(f.read(), maintype="application", subtype="pdf", filename=os.path.basename(a))
    with open(path, "wb") as f:
        f.write(bytes(m))
    return path


def email_body(kind_label, doc_no, party, company, extra=""):
    who = (party or {}).get("contact") or "Sir / Madam"
    return (f"Dear {who},\n\nPlease find attached our {kind_label} {doc_no}.{(' ' + extra) if extra else ''}\n\n"
            f"Please let us know if you need anything further.\n\nRegards,\n{company}")


# ------------------------------------------------------------------ reports
def _col(key, label, typ="text"):
    from core.titlecase import title
    return {"key": key, "label": title(label), "type": typ}


def order_profit(data, p):
    from core import reports as R
    vbills = data.get("vbills") or []
    rows = []
    for o in data["orders"]:
        if not (R._in(o.get("date"), p) and R._ent(o, p) and R._cust(o, p)) or o.get("status") == "Cancelled":
            continue
        linked = data["linked"].get(o["id"], [])
        items = [it for it in o.get("items") or [] if it.get("type") != "section"]
        sell = D(compute(dict(o, tax_mode="INTRA"))["taxable"])          # after the discount on the whole order
        est = sum((D(it.get("cost")) * D(it.get("qty")) for it in items), Decimal(0))
        pos = [d for d in linked if d.get("kind") == "vendor_po" and (d.get("status") or "Draft") not in ("Draft", "Cancelled")]
        from core.purchase import _order_factor
        from core.v44 import bought_cost
        bought, po_val = {}, Decimal(0)
        for d in pos:
            less = _order_factor(d)                               # the discount on the whole order
            for it in d.get("items") or []:
                if it.get("type") == "section":
                    continue
                po_val += line_net(it) * less                     # freight and extras not on the sales order cost money too
                if it.get("so_line"):
                    bought[it["so_line"]] = bought.get(it["so_line"], Decimal(0)) + D(it.get("qty"))
        po_ids = {d["id"] for d in pos}
        booked = sum((D(b.get("taxable") or (b.get("totals") or {}).get("taxable")) for b in vbills
                      if b.get("status") not in ("Draft", "Cancelled") and (b.get("po_id") in po_ids or b.get("so_id") == o["id"])), Decimal(0))
        mine = {b["id"] for b in vbills if b.get("po_id") in po_ids or b.get("so_id") == o["id"]}
        back = sum((D(n.get("taxable")) for n in data.get("vdns") or [] if n.get("status") == "Issued" and n.get("bill_id") in mine), Decimal(0))
        booked -= back
        # cost now: what was bought less what vendors gave back, plus the quoted cost of lines pending purchase
        now = bought_cost(po_val, booked + back, back) + cost_to_buy(items, bought)
        plan_m, now_m = sell - est, sell - now
        rows.append({"doc_no": o.get("doc_no") or "", "customer": (o.get("customer") or {}).get("name") or "",
                     "sell": str(r2(sell)), "est_cost": str(r2(est)), "plan_margin": str(r2(plan_m)),
                     "plan_pct": str(r2(plan_m / sell * 100)) if sell and est else "",
                     "po_value": str(r2(po_val)), "booked": str(r2(booked)), "cost_now": str(r2(now)),
                     "margin_now": str(r2(now_m)), "now_pct": str(r2(now_m / sell * 100)) if sell and now else "",
                     "drift": str(r2(now_m - plan_m)) if est else "", "_open": ("orders", o["id"])})
    cols = [_col("doc_no", "Order No."), _col("customer", "Customer"), _col("sell", "Selling value", "money"),
            _col("est_cost", "Quoted cost", "money"), _col("plan_margin", "Planned margin", "money"),
            _col("plan_pct", "Planned %", "pct"), _col("po_value", "Purchased (PO value)", "money"),
            _col("booked", "Vendor bills booked", "money"), _col("cost_now", "Current cost", "money"),
            _col("margin_now", "Current margin", "money"), _col("now_pct", "Current margin %", "pct"),
            _col("drift", "Change vs plan", "money")]
    return {"columns": cols, "rows": rows,
            "totals": R._sum(rows, ["sell", "est_cost", "plan_margin", "po_value", "booked", "cost_now", "margin_now"]),
            "note": "Excluding GST. Current cost = vendor POs issued, less debit notes to vendors, plus the quoted cost (internal cost column) of what "
                    "is pending purchase. A negative change against plan means that the order margin is below the quoted margin."}


def sales_people(data, p):
    from core import reports as R
    acc = {}
    latest = {}
    for q in data.get("quotes") or []:
        b = q.get("base_no") or q.get("id")
        if b not in latest or (q.get("rev") or 0) > (latest[b].get("rev") or 0):
            latest[b] = q
    for q in latest.values():
        if not (R._in(q.get("date"), p) and R._ent(q, p)):
            continue
        who = q.get("created_by") or "(not recorded)"
        mon = (q.get("date") or "")[:7] if p.get("by_month") else ""
        a = acc.setdefault((who, mon), {"made": 0, "sent": 0, "sent_value": Decimal(0), "won": 0, "won_value": Decimal(0),
                                        "lost": 0, "open_value": Decimal(0)})
        st = q.get("status") or "Draft"
        v = D((q.get("totals") or {}).get("taxable"))
        a["made"] += 1
        if st not in ("Draft", "Cancelled"):
            a["sent"] += 1
            a["sent_value"] += v
        if st == "Won":
            a["won"] += 1
            a["won_value"] += v
        elif st == "Lost":
            a["lost"] += 1
        elif st in OPEN_Q:
            a["open_value"] += v
    rows = []
    for (who, mon), a in sorted(acc.items(), key=lambda kv: (kv[0][1], -kv[1]["won_value"])):
        decided = a["won"] + a["lost"]
        rows.append({"who": who, "month": mon, "made": a["made"], "sent": a["sent"], "sent_value": str(r2(a["sent_value"])),
                     "won": a["won"], "won_value": str(r2(a["won_value"])), "lost": a["lost"],
                     "win_rate": str(r2(Decimal(a["won"]) / decided * 100)) if decided else "",
                     "open_value": str(r2(a["open_value"]))})
    cols = ([_col("month", "Month")] if p.get("by_month") else []) + [
        _col("who", "Prepared by"), _col("made", "Quotations", "qty"), _col("sent", "Sent", "qty"),
        _col("sent_value", "Value sent", "money"), _col("won", "Won", "qty"), _col("won_value", "Value won", "money"),
        _col("lost", "Lost", "qty"), _col("win_rate", "Win rate %", "pct"), _col("open_value", "Open", "money")]
    return {"columns": cols, "rows": rows, "totals": R._sum(rows, ["sent_value", "won_value", "open_value"]),
            "note": "Latest revision of each quotation, by the person who prepared it. Values exclude GST. "
                    "Win rate = won / (won + lost)."}


def register_reports():
    from core import reports as R
    for k, l, h, f in [("order_profit", "Planned vs Actual Margin", "Planned margin from the quotation against the actual cost to date, per order", order_profit),
                       ("sales_people", "Salesperson Summary", "Quotations sent, won and lost per person", sales_people)]:
        if k not in R.RUN:
            R.REPORTS.append((k, l, h))
            R.REPORT_LABEL[k] = l
            R.RUN[k] = f


register_reports()
