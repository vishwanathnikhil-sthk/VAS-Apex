"""v2.16 Payables: trade payables vendors.

  vendor bill     the vendor's tax invoice, booked against our vendor PO. Three-way match: the PO, the delivery
                  (PO marked Partly delivered / Delivered / Closed) and the bill. A bill that does not match
                  (more than is left on the PO, material not received, or no PO at all) needs approval before it
                  is booked. Due date = vendor invoice date + the credit days in the PO's payment terms.
  vendor payment  money paid to a vendor, set against one or more booked bills (TDS per bill); money not set
                  against a bill is an advance to that vendor. A payment at or above the limit needs approval
                  before it is marked Paid. Whoever records it cannot approve it (segregation of duties).

Statuses
  vendor bill     Draft -> Booked -> (Disputed <-> Booked) ; Draft / Booked / Disputed -> Cancelled
                  what is paid shows separately: Unpaid, Partly paid, Paid, Overdue
  vendor payment  Draft -> Paid -> Cancelled (cancelling a paid payment needs the cancel right)
"""
import re
from datetime import date, timedelta
from decimal import Decimal

from .orders import D, r2

KIND_BILL, KIND_PAY = "vendor_bill", "vendor_payment"
BILL_FOLDER, PAY_FOLDER = "vendor_bills", "vendor_payments"
PAY_MODES = ["NEFT / RTGS", "Cheque", "UPI", "Cash", "Other"]
BOOKED = ("Booked", "Disputed")              # bills that count as owed
RECEIVED_PO = ("Partly delivered", "Delivered", "Closed")
BUCKETS = [("Not due", None, 0), ("1-30 days", 1, 30), ("31-60 days", 31, 60), ("61-90 days", 61, 90),
           ("Over 90 days", 91, None)]
_DAYS = re.compile(r"(\d{1,3})\s*(?:calendar\s+|working\s+)?days?", re.I)


def _d(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def credit_days(terms, default=30):
    """'30 days from receipt of material' -> 30; 'Advance' / '100% advance' -> 0; nothing found -> default"""
    t = str(terms or "")
    m = _DAYS.search(t)
    if m:
        return int(m.group(1))
    if re.search(r"\badvance\b|\bagainst (?:proforma|pi)\b", t, re.I):
        return 0
    return int(default or 0)


def due_date(inv_date, days):
    d, n = _d(inv_date), min(max(int(D(days)), 0), 3650)
    try:
        return (d + timedelta(days=n)).isoformat() if d else ""
    except OverflowError:                                     # past the last date there is
        return ""


def same_party(a, b):
    """The same firm: capitals, spaces, dots and & do not count. ABC Ltd and ABC LLP stay two firms."""
    from .billing import party_name_key
    ka = party_name_key(a)
    return bool(ka) and ka == party_name_key(b)


def total(b):
    return D(b.get("taxable")) + D(b.get("gst")) + D(b.get("round_off"))


def released(b, today=None):
    """The releases of a subcontractor's retention, up to a day when one is given."""
    return [r for r in b.get("retention_releases") or [] if not today or str(r.get("date") or "")[:10] <= today.isoformat()]


def held(b, today=None):
    """What is still kept back from a subcontractor's bill: its retention, less what was released."""
    return D(b.get("retention")) - sum((D(r.get("amount")) for r in released(b, today)), Decimal(0))


def po_left(po, bills, exclude_id=None):
    """taxable value of the PO not yet covered by vendor bills (booked or disputed)"""
    used = sum((D(b.get("taxable")) for b in bills if b.get("po_id") == po.get("id") and b.get("id") != exclude_id
                and b.get("status") in BOOKED), Decimal(0))
    return r2(D((po.get("totals") or {}).get("taxable")) - used), r2(used)


def received_value(po, grns):
    """(value of what was accepted on this PO by goods received notes, whether there is any note). Without GST, after the PO's discount."""
    mine = [g for g in grns or [] if g.get("po_id") == po.get("id") and g.get("status") == "Recorded"]
    got = {}
    for g in mine:
        for it in g.get("items") or []:
            k = it.get("po_line")
            got[k] = got.get(k, Decimal(0)) + D(it.get("qty"))
    from .purchase import _order_factor, line_net
    f, out = _order_factor(po), Decimal(0)
    for it in po.get("items") or []:
        q = D(it.get("qty"))
        if it.get("type") != "section" and q:
            out += line_net(it) * f * min(got.get(it.get("line_id"), Decimal(0)), q) / q
    return r2(out), bool(mine)


def match(bill, po, bills, tol_pct=1, grns=()):
    """Three-way match of a vendor bill: [] when it matches, else what is off, in plain words."""
    issues = []
    if not po:
        return ["No vendor PO: the bill is not matched to a purchase order"]
    left, used = po_left(po, bills, bill.get("id"))
    tax = D(bill.get("taxable"))
    tol = max(D((po.get("totals") or {}).get("taxable")) * D(tol_pct) / 100, Decimal(100))
    if tax > left + tol:
        issues.append(f"Bill (taxable) is ₹ {_inr(tax)}; the unbilled balance on PO {po.get('doc_no') or ''} is ₹ {_inr(max(left, Decimal(0)))}")
    if po.get("status") not in RECEIVED_PO:
        issues.append(f"{'Work not measured' if po.get('work_type') else 'Material pending receipt'}: PO {po.get('doc_no') or ''} is {po.get('status') or 'Draft'}")
    worth, noted = received_value(po, grns)
    if noted and tax <= left + tol and tax + used > worth + tol:         # the goods received notes say how much was accepted, whatever the status says
        issues.append(f"{'Work measured' if po.get('work_type') else 'Goods accepted'} on PO {po.get('doc_no') or ''} are worth ₹ {_inr(worth)}; its bills with this one come to ₹ {_inr(tax + used)}")
    elif not noted and po.get("status") == "Partly delivered":
        issues.append(f"PO {po.get('doc_no') or ''} is partly delivered and has no goods received note, so the quantity cannot be checked")
    keep = r2(tax * D(po.get("retention_pct")) / 100) if po.get("work_type") and not bill.get("booked_on") and str(bill.get("retention") or "").strip() else Decimal(0)
    if keep - D(bill.get("retention")) > 1:                              # the work order was approved with this retention, so holding less is approved too
        issues.append(f"Retention is ₹ {_inr(D(bill.get('retention')))}; work order {po.get('doc_no') or ''} holds {po.get('retention_pct')}%, ₹ {_inr(keep)}")
    pv, bv = (po.get("vendor") or {}).get("name") or "", (bill.get("vendor") or {}).get("name") or ""
    if pv.strip() and bv.strip() and not same_party(pv, bv):
        issues.append(f"Vendor on the bill ({bill['vendor']['name']}) is not the PO's vendor ({po['vendor']['name']})")
    return issues


def _inr(v):
    from .calc import fmt_inr
    t = fmt_inr(v)
    return t[:-3] if t.endswith(".00") else t


def _alloc_by_bill(payments, exclude_pay=None):
    paid, tds = {}, {}
    for p in payments:
        if p.get("status") != "Paid" or p.get("id") == exclude_pay:
            continue
        for a in p.get("allocations") or []:
            paid[a.get("bill_id")] = paid.get(a.get("bill_id"), Decimal(0)) + D(a.get("amount"))
            tds[a.get("bill_id")] = tds.get(a.get("bill_id"), Decimal(0)) + D(a.get("tds"))
    return paid, tds


def payables(bills, payments, today=None, exclude_pay=None, debits=None):
    """one row per booked bill: what is paid, what is left, when it is due. debits: bill id -> issued debit notes (v4.4)"""
    today = _d(today) or date.today()
    paid, tds = _alloc_by_bill(payments, exclude_pay)
    debits = debits or {}
    out = []
    for b in bills:
        if b.get("status") not in BOOKED:
            continue
        tot = total(b)
        p, t = paid.get(b["id"], Decimal(0)), tds.get(b["id"], Decimal(0))
        dn = debits.get(b["id"], Decimal(0))
        kept = held(b, today)
        bal = r2(tot - p - t - dn - kept)
        few = abs(bal) <= Decimal("0.5")          # a few paise of rounding are not chased; the balance still shows them, as the ledger does
        gone = released(b, today)                         # when only released retention is left to pay, it is due from the day it was released
        due = _d(gone[-1].get("date")) if gone and p + t + dn >= tot - D(b.get("retention")) else _d(b.get("due_date"))
        late = (today - due).days if due and bal > 0 and not few and today > due else 0
        st = "Paid" if bal <= 0 or few else "Disputed" if b.get("status") == "Disputed" else \
            "Overdue" if late > 0 else "Partly paid" if p + t + dn > 0 else "Unpaid"
        out.append({"id": b["id"], "doc_no": b.get("doc_no") or "", "vendor": (b.get("vendor") or {}).get("name") or "",
                    "inv_no": b.get("inv_no") or "", "inv_date": b.get("inv_date") or "", "po_no": b.get("po_no") or "",
                    "total": str(r2(tot)), "paid": str(r2(p)), "tds": str(r2(t)), "debited": str(r2(dn)),
                    "balance": str(max(bal, Decimal(0))), "retention": str(r2(kept)),
                    "due_date": due.isoformat() if due else "", "days_overdue": late, "pay_status": st,
                    "entity_id": b.get("entity_id") or ""})
    return out


def open_bills(vendor, bills, payments, exclude_pay=None, today=None, debits=None):
    rows = [r for r in payables(bills, payments, today, exclude_pay, debits) if same_party(r["vendor"], vendor)
            and D(r["balance"]) > 0 and r["pay_status"] not in ("Disputed", "Paid")]
    rows.sort(key=lambda r: (r["due_date"] or "9999", r["doc_no"]))
    return rows


def advance_left(p, bills=()):
    """What is not set against a bill. When a bill was cancelled, what was paid on it is with the vendor again."""
    gone = {b.get("id") for b in bills if b.get("status") == "Cancelled"}
    return r2(D(p.get("amount")) - sum((D(a.get("amount")) for a in p.get("allocations") or [] if a.get("bill_id") not in gone), Decimal(0)))


def ageing(rows, today=None):
    """by how late: (label, amount, count) per bucket, of what is still owed"""
    today = _d(today) or date.today()
    out = [{"label": l, "value": Decimal(0), "count": 0} for l, _, _ in BUCKETS]
    for r in rows:
        bal = D(r["balance"])
        if bal <= 0:
            continue
        n = r["days_overdue"] or 0
        i = 0 if n <= 0 else next(k for k, (_, lo, hi) in enumerate(BUCKETS) if lo and n >= lo and (hi is None or n <= hi))
        out[i]["value"] += bal
        out[i]["count"] += 1
    return [{**x, "value": str(r2(x["value"]))} for x in out]


def summary(bills, payments, today=None, debits=None):
    rows = payables(bills, payments, today, debits=debits)
    owed = sum((D(r["balance"]) for r in rows), Decimal(0))
    over = sum((D(r["balance"]) for r in rows if r["pay_status"] == "Overdue"), Decimal(0))
    t = _d(today) or date.today()
    week = (t + timedelta(days=7)).isoformat()
    due7 = sum((D(r["balance"]) for r in rows if r["pay_status"] in ("Unpaid", "Partly paid") and r["due_date"] and r["due_date"] <= week), Decimal(0))
    adv = sum((max(advance_left(p, bills), Decimal(0)) for p in payments if p.get("status") == "Paid"), Decimal(0))
    return {"owed": str(r2(owed)), "overdue": str(r2(over)), "due_7": str(r2(due7)), "advances": str(r2(adv)),
            "bills_open": sum(1 for r in rows if D(r["balance"]) > 0 and r["pay_status"] != "Paid"), "ageing": ageing(rows, today), "rows": rows}


# ------------------------------------------------------------------ reports (registered with core.reports)
def _payables_report(data, p):
    from . import reports as R
    from .v44 import debits_by_bill
    today = p.get("as_on") or date.today().isoformat()
    bills = {b["id"]: b for b in data.get("vbills") or []}
    rows = []
    paid = [x for x in data.get("vpays") or [] if str(x.get("date") or "")[:10] <= str(today)[:10]]      # as it stood on that day
    notes = debits_by_bill([n for n in data.get("vdns") or [] if str(n.get("date") or "")[:10] <= str(today)[:10]]) if "vdns" in data else data.get("vdebits")
    for r in payables([b for b in bills.values() if str(b.get("inv_date") or b.get("date") or "")[:10] <= str(today)[:10]], paid, today, debits=notes):
        if D(r["balance"]) <= 0:
            continue
        b = bills.get(r["id"]) or {}
        if p.get("entity") and b.get("entity_id") != p["entity"]:
            continue
        q = (p.get("customer") or "").strip().lower()          # the report's party filter
        if q and q not in r["vendor"].lower():
            continue
        n = r["days_overdue"] or 0
        bk = lambda lo, hi, r=r, n=n: r["balance"] if n >= lo and (hi is None or n <= hi) else "0"    # noqa: E731
        rows.append(dict(r, not_due=r["balance"] if n <= 0 else "0", b1=bk(1, 30), b2=bk(31, 60), b3=bk(61, 90), b4=bk(91, None),
                         _open=("vendor_bill", r["id"])))
    rows.sort(key=lambda r: (r["vendor"].lower(), r["due_date"]))
    c = R._col
    cols = [c("vendor", "Vendor"), c("doc_no", "Our ref."), c("inv_no", "Vendor invoice"), c("inv_date", "Invoice date", "date"),
            c("po_no", "PO"), c("due_date", "Due", "date"), c("total", "Bill amount", "money"), c("paid", "Paid", "money"),
            c("tds", "TDS", "money"), c("debited", "Debit notes", "money"), c("balance", "Payable", "money"), c("not_due", "Not due", "money"), c("b1", "1-30 days", "money"),
            c("b2", "31-60", "money"), c("b3", "61-90", "money"), c("b4", "90+", "money"), c("pay_status", "Status")]
    return {"columns": cols, "rows": rows,
            "totals": R._sum(rows, ["total", "paid", "tds", "debited", "balance", "not_due", "b1", "b2", "b3", "b4"]),
            "note": f"As on {today}. Booked vendor bills (and disputed bills) with a balance payable, by days past the due date."}


def _vpay_report(data, p):
    from . import reports as R
    rows = []
    for x in data.get("vpays") or []:
        if x.get("status") != "Paid" or not R._in(x.get("date"), p) or (p.get("entity") and x.get("entity_id") != p["entity"]):
            continue
        q = (p.get("customer") or "").strip().lower()
        if q and q not in ((x.get("vendor") or {}).get("name") or "").lower():
            continue
        al = x.get("allocations") or []
        rows.append({"doc_no": x.get("doc_no") or "", "date": x.get("date") or "", "vendor": (x.get("vendor") or {}).get("name") or "",
                     "mode": x.get("mode") or "", "ref": x.get("ref") or "", "amount": x.get("amount") or "0",
                     "tds": str(sum((D(a.get("tds")) for a in al), Decimal(0))),
                     "against": ", ".join(f"{a.get('doc_no')} ({a.get('inv_no') or ''})" for a in al),
                     "advance": str(max(advance_left(x, data.get("vbills") or []), Decimal(0))),
                     "_open": ("vendor_payment", x["id"])})
    rows.sort(key=lambda r: (r["date"], r["doc_no"]))
    c = R._col
    cols = [c("doc_no", "Payment no."), c("date", "Date", "date"), c("vendor", "Vendor"), c("mode", "Mode"), c("ref", "UTR / cheque"),
            c("amount", "Paid", "money"), c("tds", "TDS deducted", "money"), c("advance", "Advance", "money"),
            c("against", "Against bills")]
    return {"columns": cols, "rows": rows, "totals": R._sum(rows, ["amount", "tds", "advance"])}


def register_reports():
    from . import reports as R
    for k, l, h, f in [("payables", "Payables & Ageing", "Trade payables, by days overdue", _payables_report),
                       ("vendor_payments", "Payments to Vendors Report", "Payments to vendors, TDS deducted and advances", _vpay_report)]:
        if k not in R.RUN:
            R.REPORTS.append((k, l, h))
            R.REPORT_LABEL[k] = l
            R.RUN[k] = f


register_reports()
