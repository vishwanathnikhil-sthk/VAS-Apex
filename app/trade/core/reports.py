"""
Reports and dashboard figures, built from the saved documents (pure functions: no files are read here).

Each report returns {"title", "columns": [{key, label, type}], "rows": [...], "totals": {key: value}, "note"}.
type is one of text | date | money | qty | pct.
"""
from datetime import date
from decimal import Decimal

from core import billing, calc, orders as O
from core.titlecase import title
from core.orders import D, r2

REPORTS = [
    ("order_book", "Order Book", "Sales orders with value billed and balance to bill"),
    ("order_lines", "Order Line Status", "Every order line: ordered, purchased, billed, balance"),
    ("order_margin", "Sales vs Purchase Margin", "Selling value against purchase value per sales order"),
    ("purchase_register", "Vendor PO Report", "Vendor purchase orders issued"),
    ("sales_register", "GST Sales Register", "Tax invoices, RA bills, credit notes (minus) and receipt vouchers"),
    ("hsn_summary", "HSN / SAC Summary", "Taxable value and tax by HSN/SAC and rate (for GSTR-1)"),
    ("receivables", "Receivables & Ageing", "Trade receivables, by days overdue"),
    ("retention", "Retention & Advance Ledger", "Retention held and mobilisation advance per order (RA bills)"),
    ("payments", "Receipts Report", "Receipts, TDS and advances"),
    ("tally", "Bills Pending Issue", "Bills prepared, pending issue: not numbered, not posted to the accounts"),
]
REPORT_LABEL = {k: l for k, l, _ in REPORTS}


def _in(d, p):
    d = (d or "")[:10]
    if p.get("from") and d < p["from"]:
        return False
    if p.get("to") and d > p["to"]:
        return False
    return True


def _ent(doc, p):
    return not p.get("entity") or doc.get("entity_id") == p["entity"]


def _cust(doc, p):
    q = (p.get("customer") or "").strip().lower()
    return not q or q in ((doc.get("customer") or {}).get("name") or "").lower()


def _col(key, label, typ="text"):
    return {"key": key, "label": title(label), "type": typ}


def _sum(rows, keys):
    return {k: str(r2(sum((D(r.get(k)) for r in rows), Decimal(0)))) for k in keys}


def order_book(data, p):
    rows = []
    for o in data["orders"]:
        if not (_in(o.get("date"), p) and _ent(o, p) and _cust(o, p)):
            continue
        st = O.line_status(o, data["linked"].get(o["id"], []))
        t = o.get("totals") or {}
        rows.append({"doc_no": o.get("doc_no") or "", "date": o.get("date") or "", "entity": o.get("entity_id") or "",
                     "customer": (o.get("customer") or {}).get("name") or "", "cust_po": o.get("cust_po_no") or "",
                     "subject": o.get("subject") or "", "taxable": t.get("taxable") or "0",
                     "billed": st["totals"]["billed_value"], "balance": st["totals"]["balance_value"] if o.get("status") not in ("Cancelled", "Closed") else "0.00",      # nothing more is billed on these
                     "grand_total": t.get("grand_total") or "0", "status": O.display_status(o, st),
                     "_open": ("orders", o["id"])})
    rows.sort(key=lambda r: (r["date"], r["doc_no"]))
    cols = [_col("doc_no", "Order No."), _col("date", "Date", "date"), _col("entity", "Company"),
            _col("customer", "Customer"), _col("cust_po", "Customer PO"), _col("subject", "Project / subject"),
            _col("taxable", "Order value (excl. GST)", "money"), _col("billed", "Billed", "money"),
            _col("balance", "Balance to bill", "money"), _col("status", "Status")]
    return {"columns": cols, "rows": rows, "totals": _sum([r for r in rows if r["status"] != "Cancelled"], ["taxable", "billed", "balance"])}


def order_lines(data, p):
    rows = []
    for o in data["orders"]:
        if not (_in(o.get("date"), p) and _ent(o, p) and _cust(o, p)) or o.get("status") == "Cancelled":
            continue
        st = O.line_status(o, data["linked"].get(o["id"], []))
        for r in st["rows"]:
            if r["type"] != "item":
                continue
            if p.get("open_only") and D(r["balance"]) <= 0:
                continue
            rows.append({"doc_no": o.get("doc_no") or "", "customer": (o.get("customer") or {}).get("name") or "",
                         "desc": r["desc"], "make": " ".join(x for x in [r.get("make"), r.get("model")] if x),
                         "unit": r["unit"], "ordered": r["ordered"], "bought": r["bought"], "to_buy": r["to_buy"],
                         "billed": r["billed"], "balance": r["balance"], "value": r["value"],
                         "billed_value": r["billed_value"], "_open": ("orders", o["id"])})
    cols = [_col("doc_no", "Order No."), _col("customer", "Customer"), _col("desc", "Item"), _col("make", "Make / Model"),
            _col("unit", "Unit"), _col("ordered", "Ordered", "qty"), _col("bought", "Purchased", "qty"),
            _col("to_buy", "To be purchased", "qty"), _col("billed", "Billed", "qty"), _col("balance", "Balance", "qty"),
            _col("value", "Line value", "money"), _col("billed_value", "Billed value", "money")]
    return {"columns": cols, "rows": rows, "totals": _sum(rows, ["value", "billed_value"])}


def _bought_pct(o, pos):
    """How much of the order is on vendor POs, by selling value: the margin of an order means little until this is 100."""
    got = {}
    for d in pos:
        for it in d.get("items") or []:
            if it.get("type") != "section" and it.get("so_line"):
                got[it["so_line"]] = got.get(it["so_line"], Decimal(0)) + D(it.get("qty"))
    whole = part = Decimal(0)
    for it in o.get("items") or []:
        q, v = D(it.get("qty")), O.line_net(it)
        if it.get("type") != "section" and q:
            whole, part = whole + v, part + v * min(got.get(it.get("line_id"), Decimal(0)), q) / q
    return r2(part / whole * 100) if whole else Decimal(0)


def order_margin(data, p):
    rows = []
    for o in data["orders"]:
        if not (_in(o.get("date"), p) and _ent(o, p) and _cust(o, p)) or o.get("status") == "Cancelled":
            continue
        pos = [d for d in data["linked"].get(o["id"], []) if d.get("kind") == "vendor_po" and
               d.get("status") != "Cancelled"]
        sell = D((o.get("totals") or {}).get("taxable"))
        issued = sum((D((d.get("totals") or {}).get("taxable")) for d in pos if (d.get("status") or "Draft") != "Draft"),
                     Decimal(0))
        draft = sum((D((d.get("totals") or {}).get("taxable")) for d in pos if (d.get("status") or "Draft") == "Draft"),
                    Decimal(0))
        buy = issued + draft
        margin = sell - buy
        rows.append({"doc_no": o.get("doc_no") or "", "customer": (o.get("customer") or {}).get("name") or "",
                     "sell": str(r2(sell)), "po_issued": str(r2(issued)), "po_draft": str(r2(draft)),
                     "margin": str(r2(margin)), "margin_pct": str(r2(margin / sell * 100)) if sell and buy else "",
                     "bought_pct": str(_bought_pct(o, pos)), "pos": len(pos), "_open": ("orders", o["id"])})
    cols = [_col("doc_no", "Order No."), _col("customer", "Customer"), _col("bought_pct", "Purchased %", "pct"), _col("sell", "Selling value", "money"),
            _col("po_issued", "PO value issued", "money"), _col("po_draft", "PO value in draft", "money"),
            _col("margin", "Margin", "money"), _col("margin_pct", "Margin %", "pct"), _col("pos", "PO count", "qty")]
    return {"columns": cols, "rows": rows, "totals": _sum(rows, ["sell", "po_issued", "po_draft", "margin"]),
            "note": "Values exclude GST. Lines pending purchase are not included in the purchase value, so the margin "
                    "of a partly purchased order is overstated."}


def purchase_register(data, p):
    rows = []
    for d in data["pos"]:
        if (d.get("status") or "Draft") == "Draft" and not p.get("with_drafts"):
            continue
        if not (_in(d.get("date"), p) and _ent(d, p)):
            continue
        v = d.get("vendor") or d.get("customer") or {}
        t = d.get("totals") or {}
        rows.append({"doc_no": d.get("doc_no") or "", "date": d.get("date") or "", "vendor": v.get("name") or "",
                     "gstin": v.get("gstin") or "", "so_no": d.get("so_no") or "", "taxable": t.get("taxable") or "0",
                     "tax": t.get("total_tax") or "0", "total": t.get("grand_total") or "0",
                     "status": d.get("status") or "Draft", "_open": ("purchase", d["id"])})
    rows.sort(key=lambda r: (r["date"], r["doc_no"]))
    cols = [_col("doc_no", "PO No."), _col("date", "Date", "date"), _col("vendor", "Vendor"), _col("gstin", "GSTIN"),
            _col("so_no", "Sales order"), _col("taxable", "Taxable", "money"), _col("tax", "GST", "money"),
            _col("total", "PO value", "money"), _col("status", "Status")]
    return {"columns": cols, "rows": rows, "totals": _sum(rows, ["taxable", "tax", "total"])}


def _tax_split(doc):
    rows = billing.hsn_summary(doc, doc.get("tax_mode") or "INTRA")
    return {k: sum((D(r[k]) for r in rows), Decimal(0)) for k in ("taxable", "cgst", "sgst", "igst")}


def sales_register(data, p):
    rows = []
    for d in data["bills"]:
        if d.get("status") not in ("Issued", "Cancelled") or not (_in(d.get("date"), p) and _ent(d, p) and _cust(d, p)):
            continue
        cu = d.get("customer") or {}
        sign = Decimal(-1) if d.get("kind") == "credit_note" else Decimal(1)
        cancelled = d.get("status") == "Cancelled"
        tx = {k: Decimal(0) for k in ("taxable", "cgst", "sgst", "igst")} if cancelled else _tax_split(d)
        total = Decimal(0) if cancelled else D((d.get("totals") or {}).get("grand_total"))
        rows.append({"type": {"invoice": "Invoice", "ra_bill": "RA bill", "credit_note": "Credit note"}[d["kind"]],
                     "doc_no": d.get("doc_no") or "", "date": d.get("date") or "", "customer": cu.get("name") or "",
                     "gstin": cu.get("gstin") or "", "b2b": "B2B" if cu.get("gstin") else "B2C",
                     "pos": cu.get("state_code") or "", "ref": d.get("inv_no") or d.get("so_no") or "",
                     "taxable": str(r2(sign * tx["taxable"])), "cgst": str(r2(sign * tx["cgst"])),
                     "sgst": str(r2(sign * tx["sgst"])), "igst": str(r2(sign * tx["igst"])),
                     "total": str(r2(sign * total)), "status": "CANCELLED - " + (d.get("cancel_reason") or "")
                     if cancelled else "", "_open": (d["kind"], d["id"])})
    rows.sort(key=lambda r: (r["date"], r["doc_no"]))
    rv = []
    then = [b for b in data["bills"] if b.get("status") == "Issued" and (not p.get("to") or str(b.get("date") or "")[:10] <= p["to"])]      # a draft adjusts nothing yet, and what bills of the period took off an advance carries its GST there
    for r in data["receipts"]:
        if not r.get("rv_no") or not (_in(r.get("date"), p) and _ent(r, p) and _cust(r, p)):
            continue
        v = billing.receipt_voucher(r, then, p.get("to") or "") if r.get("status") != "Cancelled" else None
        tax = D(v["tax"]) if v else Decimal(0)
        inter = r.get("tax_mode") == "INTER"
        half = r2(tax / 2)
        rv.append({"type": "Receipt voucher", "doc_no": r["rv_no"], "date": r.get("date") or "",
                   "customer": (r.get("customer") or {}).get("name") or "",
                   "gstin": (r.get("customer") or {}).get("gstin") or "", "b2b": "Advance",
                   "pos": (r.get("customer") or {}).get("state_code") or "", "ref": r.get("doc_no") or "",
                   "taxable": str(D(v["taxable"]) if v else 0), "cgst": "0" if inter else str(half),
                   "sgst": "0" if inter else str(tax - half), "igst": str(tax) if inter else "0",
                   "total": str(D(v["advance"]) if v else 0),
                   "status": "CANCELLED" if r.get("status") == "Cancelled" else "" if v else "Adjusted", "_open": ("receipt", r["id"])})
    cols = [_col("type", "Type"), _col("doc_no", "Number"), _col("date", "Date", "date"), _col("customer", "Customer"),
            _col("gstin", "GSTIN"), _col("b2b", "B2B / B2C"), _col("pos", "Place of supply"), _col("ref", "Against / Order"),
            _col("taxable", "Taxable", "money"), _col("cgst", "CGST", "money"), _col("sgst", "SGST", "money"),
            _col("igst", "IGST", "money"), _col("total", "Total", "money"), _col("status", "Note")]
    keys = ["taxable", "cgst", "sgst", "igst", "total"]
    return {"columns": cols, "rows": rows + rv, "totals": _sum(rows, keys),
            "note": "Totals are for invoices, RA bills and credit notes. Receipt vouchers (tax paid on advances for "
                    "services) are listed below them and not included in the totals; report them separately "
                    "(advances received / adjusted) in GSTR-1."}


def hsn_report(data, p):
    acc = {}
    for d in data["bills"]:
        if d.get("status") != "Issued" or not (_in(d.get("date"), p) and _ent(d, p)):
            continue
        sign = Decimal(-1) if d.get("kind") == "credit_note" else Decimal(1)
        b2b = "B2B" if (d.get("customer") or {}).get("gstin") else "B2C"
        for r in billing.hsn_summary(d, d.get("tax_mode") or "INTRA"):
            k = (r["hsn"], r["gst_pct"], b2b if p.get("split_b2b") else "", str(r["unit"] or ""))      # a total of metres and numbers together says nothing
            a = acc.setdefault(k, {"hsn": r["hsn"], "gst_pct": r["gst_pct"], "b2b": k[2], "unit": r["unit"],
                                   "qty": Decimal(0), "taxable": Decimal(0), "cgst": Decimal(0), "sgst": Decimal(0),
                                   "igst": Decimal(0)})
            for f in ("taxable", "cgst", "sgst", "igst"):
                a[f] += sign * D(r[f])
            if sign > 0 or d.get("reason") in billing.QTY_REASONS:      # a note for a rate difference gives no goods back
                a["qty"] += sign * D(r["qty"])
    rows = []
    for k in sorted(acc):
        a = acc[k]
        rows.append({"hsn": a["hsn"], "b2b": a["b2b"], "unit": a["unit"], "gst_pct": a["gst_pct"],
                     "qty": O._n(a["qty"]), "taxable": str(r2(a["taxable"])), "cgst": str(r2(a["cgst"])),
                     "sgst": str(r2(a["sgst"])), "igst": str(r2(a["igst"])),
                     "tax": str(r2(a["cgst"] + a["sgst"] + a["igst"]))})
    cols = [_col("hsn", "HSN / SAC"), _col("unit", "Unit"), _col("gst_pct", "GST %", "pct"), _col("qty", "Qty", "qty"),
            _col("taxable", "Taxable", "money"), _col("cgst", "CGST", "money"), _col("sgst", "SGST", "money"),
            _col("igst", "IGST", "money"), _col("tax", "Total tax", "money")]
    if p.get("split_b2b"):
        cols.insert(1, _col("b2b", "B2B / B2C"))
    return {"columns": cols, "rows": rows, "totals": _sum(rows, ["taxable", "cgst", "sgst", "igst", "tax"])}


def receivables_report(data, p):
    today = p.get("as_on") or date.today().isoformat()
    then = lambda ds: [d for d in ds if str(d.get("date") or "")[:10] <= today]  # noqa: E731 - as it stood on that day: later bills, credit notes and payments do not count
    data = {**data, "bills": then(data["bills"]), "receipts": then(data["receipts"])}
    rows = []
    for r in billing.receivables(data["bills"], data["receipts"], today):
        if D(r["balance"]) <= 0 and D(r["excess"]) <= 0:       # v5.2.3: a bill paid more than due stays, with its excess
            continue
        b = data["bill_by_id"].get(r["id"]) or {}
        if not (_ent(b, p) and _cust(b, p)):
            continue
        rows.append(dict(r, not_due=r["balance"] if not r["bucket"] and D(r["balance"]) > 0 else "0",
                         b1=r["balance"] if r["bucket"] == "1-30" else "0",
                         b2=r["balance"] if r["bucket"] == "31-60" else "0",
                         b3=r["balance"] if r["bucket"] == "61-90" else "0",
                         b4=r["balance"] if r["bucket"] == "90+" else "0",
                         type="RA bill" if r["kind"] == "ra_bill" else "Invoice", _open=(r["kind"], r["id"])))
    rows += _on_account(data, p)
    rows.sort(key=lambda r: (r["customer"].lower(), r["date"] or ""))
    cols = [_col("customer", "Customer"), _col("type", "Type"), _col("doc_no", "Number"), _col("date", "Date", "date"),
            _col("due_date", "Due", "date"), _col("amount", "Bill amount", "money"),
            _col("adjusted", "Advance adjusted", "money"), _col("received", "Received", "money"),
            _col("tds", "TDS", "money"), _col("credited", "Credit notes", "money"),
            _col("balance", "Balance", "money"), _col("excess", "Excess received", "money"),
            _col("not_due", "Not due", "money"), _col("b1", "1-30 days", "money"),
            _col("b2", "31-60", "money"), _col("b3", "61-90", "money"), _col("b4", "90+", "money")]
    return {"columns": cols, "rows": rows,
            "totals": _sum(rows, ["amount", "adjusted", "received", "tds", "credited", "balance", "excess", "not_due", "b1", "b2",
                                  "b3", "b4"]),
            "note": f"As on {today}. RA bills are counted at their net payable (after retention, recovery and TDS). "
                    "Excess received: paid more than the bill, or a payment not allocated to any bill (on account) - "
                    "refund it, or allocate it to the next bill."}


def _on_account(data, p):
    """v5.2.3: payments received that are not advances and are not (fully) allocated to bills: money held on account"""
    out = []
    for rc in data["receipts"]:
        if rc.get("status") == "Cancelled" or (rc.get("advance") or {}).get("type") or not (_ent(rc, p) and _cust(rc, p)):
            continue
        left = billing.receipt_balance(rc, (), p.get("as_on") or "")
        if left <= 0:
            continue
        z = "0"
        out.append({"id": rc["id"], "kind": "receipt", "doc_no": rc.get("doc_no") or "", "date": rc.get("date") or "",
                    "customer": (rc.get("customer") or {}).get("name") or "", "so_no": rc.get("so_no") or "",
                    "amount": z, "adjusted": z, "received": str(r2(D(rc.get("amount")))), "tds": z, "credited": z,
                    "balance": z, "excess": str(left), "due_date": "", "days_overdue": 0, "bucket": "", "pay_status": "On account",
                    "not_due": z, "b1": z, "b2": z, "b3": z, "b4": z, "type": "Payment on account", "_open": ("receipt", rc["id"])})
    return out


def retention_report(data, p):
    rows = []
    for o in data["orders"]:
        if not _ent(o, p) or not _cust(o, p):
            continue
        led = billing.ra_ledgers(o["id"], data["bills"], data["receipts"])
        if not led["bills"] and D(led["advance_received"]) <= 0:
            continue
        rows.append({"doc_no": o.get("doc_no") or "", "customer": (o.get("customer") or {}).get("name") or "",
                     "bills": led["bills"], "value_billed": led["value_billed"],
                     "retention_held": led["retention_held"], "advance_received": led["advance_received"],
                     "advance_recovered": led["advance_recovered"],
                     "advance_left": str(r2(D(led["advance_received"]) - D(led["advance_recovered"]))),
                     "_open": ("orders", o["id"])})
    cols = [_col("doc_no", "Order No."), _col("customer", "Customer"), _col("bills", "RA bills", "qty"),
            _col("value_billed", "Work billed (excl. GST)", "money"), _col("retention_held", "Retention held", "money"),
            _col("advance_received", "Mobilisation advance", "money"),
            _col("advance_recovered", "Recovered", "money"), _col("advance_left", "Balance to be recovered", "money")]
    return {"columns": cols, "rows": rows,
            "totals": _sum(rows, ["value_billed", "retention_held", "advance_received", "advance_recovered",
                                  "advance_left"])}


def payments_report(data, p):
    bills = data["bill_by_id"]
    rows = []
    for r in data["receipts"]:
        if not (_in(r.get("date"), p) and _ent(r, p) and _cust(r, p)) or r.get("status") == "Cancelled":
            continue
        alloc = sum((D(a.get("amount")) for a in r.get("allocations") or []), Decimal(0))
        rows.append({"doc_no": r.get("doc_no") or "", "date": r.get("date") or "",
                     "customer": (r.get("customer") or {}).get("name") or "", "mode": r.get("mode") or "",
                     "ref": r.get("ref") or "", "amount": str(D(r.get("amount"))),
                     "against_bills": str(r2(alloc)),
                     "tds": str(r2(sum((D(a.get("tds")) for a in r.get("allocations") or []), Decimal(0)))),
                     "advance": str(r2(D(r.get("amount")) - alloc)),
                     "against": ", ".join((bills.get(a.get("doc_id")) or {}).get("doc_no") or "" for a in
                                          r.get("allocations") or []),
                     "rv_no": r.get("rv_no") or "", "_open": ("receipt", r["id"])})
    rows.sort(key=lambda r: (r["date"], r["doc_no"]))
    cols = [_col("doc_no", "Receipt No."), _col("date", "Date", "date"), _col("customer", "Customer"),
            _col("mode", "Mode"), _col("ref", "Reference"), _col("amount", "Received", "money"),
            _col("against_bills", "Against bills", "money"), _col("tds", "TDS deducted", "money"),
            _col("advance", "Advance", "money"), _col("against", "Bills"), _col("rv_no", "Receipt voucher")]
    return {"columns": cols, "rows": rows, "totals": _sum(rows, ["amount", "against_bills", "tds", "advance"])}


_TALLY_KIND = {"invoice": "Tax invoice", "ra_bill": "RA bill", "credit_note": "Credit note"}


def tally_report(data, p):
    """Bills prepared, pending issue. In Compass this list was the Tally Entry Check; Apex keeps the books itself,
    so what is left to do is to issue the bill, which gives it its number and posts it."""
    rows = []
    for b in data["bills"]:
        if b.get("status") != "Draft" or not (_ent(b, p) and _cust(b, p)):
            continue
        total = (b.get("abstract") or {}).get("gross_rounded") if b["kind"] == "ra_bill" else (b.get("totals") or {}).get("grand_total")
        rows.append({"what": _TALLY_KIND[b["kind"]], "ref": b.get("so_no") or "", "date": b.get("date") or "",
                     "customer": (b.get("customer") or {}).get("name") or "", "amount": total or "0",
                     "issue": "Check it and issue it", "_open": (b["kind"], b["id"])})
    rows.sort(key=lambda r: (r["date"], r["customer"]))
    cols = [_col("what", "Document"), _col("ref", "Sales order"), _col("date", "Date", "date"), _col("customer", "Customer"),
            _col("amount", "Amount", "money"), _col("issue", "Pending")]
    return {"columns": cols, "rows": rows, "totals": _sum(rows, ["amount"]),
            "note": "A bill has no number and is not in the accounts until it is issued."}


RUN = {"order_book": order_book, "order_lines": order_lines, "order_margin": order_margin,
       "purchase_register": purchase_register, "sales_register": sales_register, "hsn_summary": hsn_report,
       "receivables": receivables_report, "retention": retention_report, "payments": payments_report,
       "tally": tally_report}


def run(name, data, params):
    if name not in RUN:
        from .storage import StorageError
        raise StorageError(f"There is no report called '{str(name)[:60]}'. It may have been renamed: open Reports and choose it again.")
    data.setdefault("bill_by_id", {b["id"]: b for b in data.get("bills") or []})
    res = RUN[name](data, params or {})
    res["title"] = REPORT_LABEL[name]
    res.setdefault("note", "")
    return res


def _dash_billed(data, fy, month, today):
    """taxable value of issued tax invoices + RA bills, less credit notes: this FY and this month"""
    in_fy = lambda d: calc.financial_year((d or today)[:10]) == fy        # noqa: E731
    bills = [b for b in data["bills"] if b.get("status") == "Issued" and b.get("kind") in ("invoice", "ra_bill")]
    cns = [b for b in data["bills"] if b.get("status") == "Issued" and b.get("kind") == "credit_note"]
    tv = lambda b: D((b.get("totals") or {}).get("taxable"))             # noqa: E731
    billed_fy = sum((tv(b) for b in bills if in_fy(b.get("date"))), Decimal(0)) - \
        sum((tv(b) for b in cns if in_fy(b.get("date"))), Decimal(0))
    billed_m = sum((tv(b) for b in bills if (b.get("date") or "")[:7] == month), Decimal(0)) - \
        sum((tv(b) for b in cns if (b.get("date") or "")[:7] == month), Decimal(0))
    return billed_fy, billed_m


def _dash_orders(data):
    """open orders with value left to bill, and orders with lines still to be purchased"""
    open_orders, to_bill, to_buy_rows = 0, Decimal(0), []
    for o in data["orders"]:
        if o.get("status") in ("Cancelled", "Closed"):
            continue
        st = O.line_status(o, data["linked"].get(o["id"], []))
        bal = D(st["totals"]["balance_value"])
        if bal > 0:
            open_orders += 1
            to_bill += bal
        n_buy = sum(1 for r in st["rows"] if r["type"] == "item" and D(r["to_buy"]) > 0)
        if n_buy:
            to_buy_rows.append({"id": o["id"], "doc_no": o.get("doc_no") or "",
                                "customer": (o.get("customer") or {}).get("name") or "", "lines": n_buy})
    return open_orders, to_bill, to_buy_rows


def _dash_quotes(data, fy, today):
    in_fy = lambda d: calc.financial_year((d or today)[:10]) == fy        # noqa: E731
    quotes = [q for q in data.get("quotes") or [] if in_fy(q.get("date"))]
    q_open = [q for q in data.get("quotes") or []
              if (q.get("status") or "Draft") in ("Draft", "Sent", "Negotiation", "Under Negotiation", "On Hold")]
    won = [q for q in quotes if q.get("status") == "Won"]
    decided = [q for q in quotes if q.get("status") in ("Won", "Lost")]
    return q_open, won, decided


def _dash_pis(data):
    """proformas whose advance is not fully received"""
    pis = []
    for p in data.get("proformas") or []:
        if p.get("status") == "Cancelled":
            continue
        adv = billing.advance_payable(p, (p.get("totals") or {}).get("grand_total") or 0)
        got = billing.pi_received(p["id"], data["receipts"])
        if adv > 0 and got < adv:
            pis.append({"id": p["id"], "doc_no": p.get("doc_no") or "", "customer": (p.get("customer") or {}).get("name"),
                        "due": str(r2(adv - got)), "valid_until": p.get("valid_until") or ""})
    return pis


def _dash_kpis(fy, billed_fy, billed_m, received_m, outstanding, overdue, open_orders, to_bill, pending, q_open, won, decided):
    return [
        {"key": "billed_fy", "label": f"Billed this FY ({fy})", "value": str(r2(billed_fy)), "type": "money",
         "hint": "Taxable value of tax invoices + RA bills, less credit notes"},
        {"key": "billed_month", "label": "Billed this month", "value": str(r2(billed_m)), "type": "money"},
        {"key": "received_month", "label": "Received this month", "value": str(r2(received_m)), "type": "money"},
        {"key": "outstanding", "label": "Outstanding (customers)", "value": str(r2(outstanding)), "type": "money",
         "go": "receivables"},
        {"key": "overdue", "label": "Overdue", "value": str(r2(overdue)), "type": "money", "alert": overdue > 0,
         "go": "receivables"},
        {"key": "to_bill", "label": f"Order book to bill ({open_orders} order{'' if open_orders == 1 else 's'})", "value": str(r2(to_bill)),
         "type": "money", "go": "order_book"},
        {"key": "tally", "label": "Bills pending issue", "value": str(pending), "type": "count", "go": "tally",
         "alert": pending > 0, "hint": "Bills prepared, pending issue"},
        {"key": "quotes_open", "label": "Quotations open", "value": str(len(q_open)), "type": "count"},
        {"key": "win_rate", "label": "Win rate this FY",
         "value": f"{(round(len(won) * 100 / len(decided))) if decided else 0}%", "type": "text",
         "hint": f"{len(won)} won of {len(decided)} decided"},
    ]


def dashboard(data, today=None):
    today = today or date.today().isoformat()
    fy = calc.financial_year(today)
    month = today[:7]
    billed_fy, billed_m = _dash_billed(data, fy, month, today)
    rec = billing.receivables(data["bills"], data["receipts"], today)
    outstanding = sum((D(r["balance"]) for r in rec), Decimal(0))
    overdue_rows = sorted([r for r in rec if r["pay_status"] == "Overdue"], key=lambda r: -r["days_overdue"])
    overdue = sum((D(r["balance"]) for r in overdue_rows), Decimal(0))
    open_orders, to_bill, to_buy_rows = _dash_orders(data)
    received_m = sum((D(r.get("amount")) for r in data["receipts"] if r.get("status") != "Cancelled" and
                      (r.get("date") or "")[:7] == month), Decimal(0))
    q_open, won, decided = _dash_quotes(data, fy, today)
    po_wait = [{"id": d["id"], "doc_no": d.get("doc_no") or "", "vendor": (d.get("vendor") or {}).get("name") or "",
                "date": d.get("date") or ""} for d in data["pos"] if (d.get("status") or "Draft") == "Draft"]
    # one list, one count: what the Bills Pending Issue report shows
    tal = tally_report(data, {})["rows"]
    pending = len(tal)
    drafts = [{"id": r["_open"][1], "kind": r["_open"][0], "label": r["what"], "doc_no": r.get("ref") or "",
               "customer": r.get("customer") or "", "date": r.get("date") or ""} for r in tal]
    return {
        "fy": fy, "month": month,
        "kpis": _dash_kpis(fy, billed_fy, billed_m, received_m, outstanding, overdue, open_orders, to_bill, pending,
                           q_open, won, decided),
        "overdue": overdue_rows[:8], "to_buy": to_buy_rows[:8], "drafts": drafts[:8], "po_drafts": po_wait[:8],

        "pi_due": _dash_pis(data)[:8],
    }
