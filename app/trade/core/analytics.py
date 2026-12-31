"""v2.15: the numbers behind the Analytics dashboards (Insights › Analytics).

One call returns every series for one financial year (and, where a comparison helps, the year before), for one
company or all. Amounts are taxable values (before GST) unless the name says otherwise; money received is what came in.
Months run April to March."""
from datetime import date
from bisect import bisect_right
from decimal import Decimal

from . import billing, calc
from . import orders as O
from . import reports
from .num import r2
from types import SimpleNamespace

D = O.D
MONTHS = ["Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"]


def _fy_start(fy):
    try:
        return 2000 + int(str(fy).strip()[:2])
    except ValueError:              # not a year like "26-27": the current financial year
        from datetime import date
        t = date.today()
        return t.year if t.month >= 4 else t.year - 1


def _mi(iso, fy):
    """month index 0-11 within the FY, or None"""
    if not iso or len(str(iso)) < 7:
        return None
    try:
        y, m = int(str(iso)[:4]), int(str(iso)[5:7])
    except ValueError:
        return None
    s = _fy_start(fy)
    i = (y - s) * 12 + (m - 4)
    return i if 0 <= i < 12 else None


def _prev(fy):
    s = _fy_start(fy) - 1
    return f"{s % 100:02d}-{(s + 1) % 100:02d}"


def _tax(d):
    return D((d.get("totals") or {}).get("taxable"))


def _grand(d):
    return D((d.get("totals") or {}).get("grand_total"))


def _cust(d):
    return ((d.get("customer") or {}).get("name") or d.get("customer_name") or "—").strip()


def _vend(d):
    return ((d.get("vendor") or {}).get("name") or "—").strip()


def _s(v):
    return str(r2(v))


def _top(pairs, n=10):
    tot = {}
    for k, v in pairs:
        tot[k] = tot.get(k, Decimal(0)) + D(v)
    rows = sorted(tot.items(), key=lambda kv: -kv[1])
    out = [{"label": k, "value": _s(v)} for k, v in rows[:n] if v]
    rest = sum((v for _, v in rows[n:]), Decimal(0))
    if rest:
        out.append({"label": f"Other ({len(rows) - n})", "value": _s(rest), "other": True})
    return out


def _running(rows):
    """(day, amount) pairs -> sorted days and the running total up to each: 'total up to a day' by one bisect"""
    rows = sorted(rows)
    days, run, t = [], [], Decimal(0)
    for d_, v in rows:
        t += v
        days.append(d_)
        run.append(t)
    return days, run


def _upto(days, run, day):
    i = bisect_right(days, day)
    return run[i - 1] if i else Decimal(0)


def _ord(v):
    """a date as a day number; None when it is not a date"""
    try:
        return date.fromisoformat(str(v or "")[:10]).toordinal()
    except ValueError:
        return None


def _due_on(b):
    """what a bill asks to be paid: an RA bill is less its retention and TDS. The recovery of an advance stays in: that money is in the receipts already"""
    a = b.get("abstract") or {}
    return D(a.get("net_payable")) + D(a.get("recovery")) if b.get("kind") == "ra_bill" else _grand(b)


def _dso_by_month(fy, today, sales_bills, rcpts, cns=()):
    """DSO at each month end: outstanding then / billed in the 90 days before x 90 (from bill dates and receipts).
    Each list is read once (sorted running totals), not once per month."""
    bdays, brun = _running([(_ord(b.get("date")), _due_on(b)) for b in sales_bills if _ord(b.get("date"))] + [(_ord(b.get("date")), -_grand(b)) for b in cns if _ord(b.get("date"))])
    pdays, prun = _running([(_ord(r.get("date")),
                             D(r.get("amount")) + sum((D(a.get("tds")) for a in r.get("allocations") or []), Decimal(0)))
                            for r in rcpts if _ord(r.get("date"))])
    t_ord = _ord(today) or date.today().toordinal()
    out, s = [], _fy_start(fy)
    for i in range(12):
        y, m = s + (1 if i >= 9 else 0), (i + 3) % 12 + 1
        end = date(y + (m == 12), (m % 12) + 1, 1).toordinal() - 1
        if end > t_ord:
            out.append(None)
            continue
        billed_to = _upto(bdays, brun, end)
        b90 = billed_to - _upto(bdays, brun, end - 90)
        out_ = max(billed_to - _upto(pdays, prun, end), Decimal(0))
        out.append(round(float(out_ / b90 * 90), 1) if b90 > 0 else None)
    return out


def build(data, fy=None, entity="", today=None):
    today = today or date.today().isoformat()
    fy = fy or calc.financial_year(today)
    pfy = _prev(fy)
    ent = lambda d: not entity or d.get("entity_id") == entity
    z = lambda: [Decimal(0)] * 12

    quotes = [q for q in data.get("quotes") or [] if ent(q) and q.get("status") not in ("Revised", "Cancelled")]
    orders = [o for o in data["orders"] if ent(o) and o.get("status") != "Cancelled"]
    bills = [b for b in data["bills"] if ent(b) and b.get("status") == "Issued"]
    sales_bills = [b for b in bills if b.get("kind") in ("invoice", "ra_bill")]
    cns = [b for b in bills if b.get("kind") == "credit_note"]
    rcpts = [r for r in data["receipts"] if ent(r) and r.get("status") != "Cancelled"]
    pos = [p for p in data["pos"] if ent(p) and p.get("status") not in ("Cancelled", "Draft")]

    def monthly(items, val, fy_):
        m = z()
        for d in items:
            i = _mi(d.get("date"), fy_)
            if i is not None:
                m[i] += val(d)
        return m

    def total(items, val, fy_):
        return sum(monthly(items, val, fy_), Decimal(0))
    _ctx = SimpleNamespace(cns=cns, data=data, ent=ent, entity=entity, fy=fy, monthly=monthly, orders=orders, pfy=pfy, pos=pos, quotes=quotes, rcpts=rcpts, sales_bills=sales_bills, today=today, total=total)
    _build_sales(_ctx)
    _build_billing_collections(_ctx)
    return _build_procurement(_ctx)


def _build_sales(_ctx):
    """build: sales."""
    # ------------------------------------------------------------ sales
    sent = [q for q in _ctx.quotes if q.get("status") != "Draft"]
    decided = [q for q in _ctx.quotes if q.get("status") in ("Won", "Lost") and _mi(q.get("date"), _ctx.fy) is not None]
    win_m = []
    for i in range(12):                   # by the month the quotation was made
        dm = [q for q in decided if _mi(q.get("date"), _ctx.fy) == i]
        w = sum(1 for q in dm if q["status"] == "Won")
        win_m.append(round(w * 100 / len(dm), 1) if dm else None)
    pipeline = []
    for st in ("Sent", "Under Negotiation", "On Hold"):
        qs = [q for q in _ctx.quotes if q.get("status") == st or st == "Under Negotiation" and q.get("status") == "Negotiation"]      # its older name
        pipeline.append({"label": st, "count": len(qs), "value": _s(sum((_tax(q) for q in qs), Decimal(0)))})
    dec_fy = [q for q in decided]
    won_fy = sum(1 for q in dec_fy if q["status"] == "Won")
    lost_reasons = {}
    for q in decided:
        if q["status"] == "Lost":
            r = (q.get("lost_reason") or "Not stated").strip()[:40] or "Not stated"
            lost_reasons[r] = lost_reasons.get(r, 0) + 1
    _ctx.sales = {
        "kpis": [
            {"key": "quoted", "label": "Quoted this FY", "value": _s(_ctx.total(sent, _tax, _ctx.fy)), "prev": _s(_ctx.total(sent, _tax, _ctx.pfy)), "money": True},
            {"key": "ordered", "label": "Orders booked this FY", "value": _s(_ctx.total(_ctx.orders, _tax, _ctx.fy)), "prev": _s(_ctx.total(_ctx.orders, _tax, _ctx.pfy)), "money": True},
            {"key": "winrate", "label": "Win rate this FY", "value": str(round(won_fy * 100 / len(dec_fy), 1)) if dec_fy else "", "unit": "%",
             "note": f"{won_fy} won of {len(dec_fy)} decided"},
            {"key": "open", "label": "Open pipeline", "value": _s(sum((D(p["value"]) for p in pipeline), Decimal(0))), "money": True,
             "note": f"{sum(p['count'] for p in pipeline)} quotations sent, not yet decided"},
        ],
        "quoted_vs_ordered": {"cats": MONTHS, "series": [
            {"name": "Quoted", "values": [_s(v) for v in _ctx.monthly(sent, _tax, _ctx.fy)]},
            {"name": "Orders booked", "values": [_s(v) for v in _ctx.monthly(_ctx.orders, _tax, _ctx.fy)]}]},
        "win_rate": {"cats": MONTHS, "values": win_m},
        "pipeline": pipeline,
        "top_customers": _top([(_cust(o), _tax(o)) for o in _ctx.orders if _mi(o.get("date"), _ctx.fy) is not None]),
        "lost_reasons": [{"label": k, "value": str(v)} for k, v in sorted(lost_reasons.items(), key=lambda kv: -kv[1])[:8]],
    }


def _build_billing_collections(_ctx):
    """build: billing & collections."""
    # ------------------------------------------------------------ billing & collections
    billed_m = _ctx.monthly(_ctx.sales_bills, _tax, _ctx.fy)
    billed_m = [b - c for b, c in zip(billed_m, _ctx.monthly(_ctx.cns, _tax, _ctx.fy), strict=False)]
    recv_m = _ctx.monthly(_ctx.rcpts, lambda r: D(r.get("amount")), _ctx.fy)
    bill_entity = {b["id"]: b.get("entity_id") for b in _ctx.sales_bills}
    rec = [r for r in billing.receivables(_ctx.data["bills"], _ctx.data["receipts"], _ctx.today)
           if not _ctx.entity or bill_entity.get(r["id"]) == _ctx.entity]
    buckets = [("Not yet due", None, 0), ("1–30 days", 1, 30), ("31–60 days", 31, 60), ("61–90 days", 61, 90), ("Over 90 days", 91, 10 ** 6)]
    ageing = []
    for lab, lo, hi in buckets:
        rows = [r for r in rec if D(r["balance"]) > 0 and ((lo is None and r["days_overdue"] <= 0) or (lo is not None and lo <= r["days_overdue"] <= hi))]
        ageing.append({"label": lab, "value": _s(sum((D(r["balance"]) for r in rows), Decimal(0))), "count": len(rows)})
    outstanding = sum((D(r["balance"]) for r in rec), Decimal(0))
    overdue = sum((D(r["balance"]) for r in rec if r["days_overdue"] > 0 and D(r["balance"]) > 0), Decimal(0))
    # DSO at each month end: outstanding then / billed in the 90 days before x 90 (approximation from bill dates and receipts)
    dso_m = _dso_by_month(_ctx.fy, _ctx.today, _ctx.sales_bills, _ctx.rcpts, _ctx.cns)
    _ctx.collections = {
        "kpis": [
            {"key": "billed", "label": "Billed this FY", "value": _s(sum(billed_m, Decimal(0))), "prev": _s(_ctx.total(_ctx.sales_bills, _tax, _ctx.pfy) - _ctx.total(_ctx.cns, _tax, _ctx.pfy)), "money": True, "note": "less credit notes"},
            {"key": "received", "label": "Received this FY", "value": _s(sum(recv_m, Decimal(0))), "prev": _s(_ctx.total(_ctx.rcpts, lambda r: D(r.get("amount")), _ctx.pfy)), "money": True},
            {"key": "outstanding", "label": "Total outstanding", "value": _s(outstanding), "money": True, "note": f"{sum(1 for r in rec if D(r['balance']) > 0)} bills"},
            {"key": "overdue", "label": "Total overdue", "value": _s(overdue), "money": True, "bad": overdue > 0,
             "note": f"{round(float(overdue * 100 / outstanding), 1) if outstanding else 0}% of outstanding"},
        ],
        "billed_vs_received": {"cats": MONTHS, "series": [
            {"name": "Billed", "values": [_s(v - c) for v, c in zip(_ctx.monthly(_ctx.sales_bills, _grand, _ctx.fy), _ctx.monthly(_ctx.cns, _grand, _ctx.fy), strict=False)]},
            {"name": "Received", "values": [_s(v) for v in recv_m]}]},
        "ageing": ageing,
        "dso": {"cats": MONTHS, "values": dso_m},
        "top_outstanding": _top([(r.get("customer") or "—", r["balance"]) for r in rec if D(r["balance"]) > 0]),
    }


def _build_procurement(_ctx):
    """build: procurement."""
    # ------------------------------------------------------------ procurement
    margins = [r for r in reports.order_margin(_ctx.data, {"entity": _ctx.entity, "from": f"{_fy_start(_ctx.fy)}-04-01", "to": f"{_fy_start(_ctx.fy) + 1}-03-31"})["rows"] if r.get("margin_pct") not in ("", None)]
    margin_rows = sorted(({"label": f"{r.get('doc_no') or ''} · {r.get('customer') or ''}"[:48], "value": str(round(float(r["margin_pct"]), 1))} for r in margins),
                         key=lambda r: D(r["value"]))[:12]
    st = {}
    for p in _ctx.data["pos"]:
        if _ctx.ent(p) and p.get("status") != "Cancelled":
            st[p.get("status") or "Draft"] = st.get(p.get("status") or "Draft", 0) + 1
    order_st = ["Draft", "Issued", "Accepted", "Partly delivered", "Delivered", "Closed"]
    spend = sum(_ctx.monthly(_ctx.pos, _tax, _ctx.fy), Decimal(0))
    sold = sum((D(r.get("sell") or 0) for r in margins), Decimal(0))
    bought = sum((D(r.get("sell") or 0) - D(r.get("margin") or 0) for r in margins), Decimal(0))
    from . import payables as AP
    ap = AP.summary([b for b in _ctx.data.get("vbills") or [] if _ctx.ent(b)], _ctx.data.get("vpays") or [], _ctx.today, debits=_ctx.data.get("vdebits"))
    procurement = {
        "kpis": [
            {"key": "spend", "label": "Purchases this FY (POs issued)", "value": _s(spend), "prev": _s(_ctx.total(_ctx.pos, _tax, _ctx.pfy)), "money": True},
            {"key": "margin", "label": "Margin on purchased lines", "value": str(round(float((sold - bought) * 100 / sold), 1)) if sold else "", "unit": "%",
             "note": "orders with vendor POs"},
            {"key": "open_pos", "label": "POs awaiting delivery", "value": str(st.get("Issued", 0) + st.get("Accepted", 0) + st.get("Partly delivered", 0))},
            {"key": "to_pay", "label": "Payable to vendors", "value": ap["owed"], "money": True,
             "note": f"₹ {AP._inr(ap['overdue'])} overdue" if D(ap["overdue"]) > 0 else "no overdue amounts"},
        ],
        "ap_ageing": [{"label": b["label"], "value": b["value"], "count": b["count"]} for b in ap["ageing"]],
        "ap_top": _top([(r["vendor"], r["balance"]) for r in ap["rows"] if D(r["balance"]) > 0]),
        "spend_monthly": {"cats": MONTHS, "values": [_s(v) for v in _ctx.monthly(_ctx.pos, _tax, _ctx.fy)]},
        "top_vendors": _top([(_vend(p), _tax(p)) for p in _ctx.pos if _mi(p.get("date"), _ctx.fy) is not None]),
        "po_status": [{"label": s_, "value": str(st.get(s_, 0))} for s_ in order_st],
        "margin_by_order": margin_rows,
        "min_margin": str(_ctx.data.get("settings", {}).get("min_margin_pct", 15)),
    }
    years = sorted({calc.financial_year(str(d.get("date"))[:10]) for d in _ctx.orders + _ctx.quotes + _ctx.sales_bills if _ord(d.get("date"))} | {_ctx.fy}, reverse=True)
    return {"fy": _ctx.fy, "prev_fy": _ctx.pfy, "fys": years, "today": _ctx.today, "sales": _ctx.sales, "collections": _ctx.collections, "procurement": procurement}

