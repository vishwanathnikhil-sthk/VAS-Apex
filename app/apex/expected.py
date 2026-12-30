"""Cash flow forecast: what is expected to come in and go out, week by week (P3). Every figure is read from the documents and the ledger; only planned items are typed.

  Receipts   open invoices and retention by due date; measured work not billed; the rest of each order, spread evenly up to its handover date
  Payments   open vendor bills by due date; open POs and work orders by delivery or completion date; TDS, PF, ESI and GST by their due dates; reimbursements; planned items
"""
from datetime import date, timedelta

from . import bill, books, buy, expense, plan, tax
from .books import CUSTOMERS, PAYABLES, RETENTION, SUB_RETENTION, cash_now
from .db import log, now, tx
from .rules.calc import to_dec
from .rules.pricing import inr
from .sales import choice, day, one, text

WEEKS, CREDIT = 12, 30                                            # days a bill is usually paid in, when no bill exists yet
KINDS = [("bills_in", "Invoices to customers", "in"), ("work_in", "Unbilled order value", "in"), ("plan_in", "Planned receipts", "in"),
         ("bills_out", "Vendor and subcontractor bills", "out"), ("orders_out", "Open POs and work orders", "out"), ("tax_out", "GST, TDS, PF and ESI", "out"), ("staff_out", "Employee reimbursements", "out"), ("plan_out", "Planned payments", "out")]
DUES = (1421, 1422, 1423, 1424, 1425, 1426, 1427, 1428)            # TDS, due on the 7th
FUNDS = (1431, 1432)                                              # PF and ESI, due on the 15th
EVERY = {"Once": 0, "Monthly": 1, "Quarterly": 3, "Yearly": 12}


def _months_on(d, n):
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    last = (date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)).day
    return date(y, m, min(d.day, last))


def dates_of(r, upto):
    """The days one planned item falls due, from the first one that is still ahead of this week's Monday."""
    first, step = date.fromisoformat(r["due"]), EVERY[r["every"]]
    end = min(upto, date.fromisoformat(r["until"])) if r["until"] else upto
    mon = _monday()
    if not step:
        return [first] if mon <= first <= end else []
    n = max(0, ((mon.year - first.year) * 12 + mon.month - first.month) // step - 1)
    out = []
    while (d := _months_on(first, n * step)) <= end:
        if d >= mon:
            out.append(d)
        n += 1
    return out


def _monday():
    return date.today() - timedelta(days=date.today().weekday())


def _open_bills(con, put):
    for r in con.execute("SELECT CASE l.doc_kind WHEN 'retention' THEN i.retention_due ELSE i.due END d, SUM(l.amount) v FROM entry_lines l JOIN invoices i ON i.id = l.doc_id WHERE l.doc_kind IN ('invoice', 'retention') AND l.account IN (?, ?) "
                         "GROUP BY l.doc_kind, l.doc_id HAVING v <> 0", (CUSTOMERS, RETENTION)):
        put("bills_in", r["d"] or date.today().isoformat(), r["v"])
    for r in con.execute(f"SELECT b.due, SUM(l.amount) v FROM entry_lines l JOIN vbills b ON b.id = l.doc_id WHERE l.doc_kind = 'vbill' AND l.account IN ({','.join('?' * len(PAYABLES))}) GROUP BY l.doc_id HAVING v <> 0", PAYABLES):  # noqa: S608
        put("bills_out", r["due"], -r["v"])
    for r in con.execute("SELECT doc_kind, SUM(amount) v FROM entry_lines WHERE doc_kind IN ('copening', 'vopening') GROUP BY doc_kind, doc_id HAVING v <> 0"):      # opening balances have no due date
        put(*(("bills_in", date.today().isoformat(), r["v"]) if r["doc_kind"] == "copening" else ("bills_out", date.today().isoformat(), -r["v"])))


def _without_gst(lines, amount):
    """The part of an advance that pays for work or goods. It comes off bills with their GST, and what is still to be billed is counted without. lines: [(value, GST %)]."""
    worth = sum(v for v, _p in lines)
    gst = sum(v * to_dec(p) for v, p in lines)
    return int(amount * worth * 100 / (worth * 100 + gst)) if worth > 0 else amount


def _orders(con, put):
    """Work and purchases agreed and not yet billed. Without GST: what is collected on one side is paid or credited on the other."""
    today = date.today()
    billed = plan.billed_work(con)
    for p in con.execute("SELECT * FROM projects WHERE status IN ('Live', 'Handed Over') AND kind = 'Order'").fetchall():
        lines = plan.order_lines(con, p["id"])
        done = sum(plan.worth(o, o["done"]) for o in lines)
        was, held = billed.get(p["id"], 0), _without_gst([(o["value"], o["gst_pct"]) for o in lines], sum(bill.advance_held(con, p["id"]).values()))                # an advance received is in the bank already
        rest = max(0, p["value"] + p["extra_value"] - max(was, done))
        put("work_in", (today + timedelta(days=CREDIT)).isoformat(), max(0, done - was - max(0, held - rest)))        # it comes off the work ahead first, then off the work measured
        left = max(0, rest - held)
        weeks = max(1, (date.fromisoformat(p["handover"]) - today).days // 7 + 1)
        for i, v in books.share(left // 100, dict.fromkeys(range(weeks), 1)).items():       # in whole rupees: it is an estimate
            put("work_in", (today + timedelta(days=CREDIT + 7 * i)).isoformat(), v * 100)
    paid = {r[0]: r[1] for r in con.execute("SELECT party_id, SUM(amount) FROM entry_lines WHERE party_kind = 'vendor' AND account IN (?, ?) GROUP BY 1", (books.VEND_ADVANCE, books.SUB_ADVANCE))}
    left_on, rates = buy.unbilled(con), {}
    for r in con.execute("SELECT po_id, qty, rate, gst_pct FROM po_lines").fetchall():
        rates.setdefault(r["po_id"], []).append((to_dec(r["qty"]) * to_dec(r["rate"]), r["gst_pct"]))
    for o in con.execute("SELECT id, due, vendor_id FROM pos ORDER BY due, id").fetchall():
        v = left_on.get(o["id"], 0)
        adv = max(0, paid.get(o["vendor_id"], 0))                   # an advance paid to this vendor comes off its orders
        net = _without_gst(rates.get(o["id"], []), adv)
        used = min(v, net)
        paid[o["vendor_id"]] = adv - (adv * used // net if net else 0)
        put("orders_out", (max(today, date.fromisoformat(o["due"])) + timedelta(days=CREDIT)).isoformat(), v - used)


def _dues(con, put):
    """Taxes and contributions: what is owed for last month is due this month, and this month's in the next."""
    today = date.today()
    first = today.replace(day=1)
    ended = (first - timedelta(days=1)).isoformat()
    for accts, dom in ((DUES, 7), (FUNDS, 15)):
        q = f"SELECT -COALESCE(SUM(l.amount), 0) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE l.account IN ({','.join('?' * len(accts))})"  # noqa: S608 - fixed codes
        whole = max(0, con.execute(q, accts).fetchone()[0])
        # what this month added. A payment is for the earlier months, so it does not count; nor does an entry that was reversed
        new = min(whole, max(0, con.execute(q + " AND e.dated > ? AND l.amount < 0 AND e.reverses IS NULL AND NOT EXISTS (SELECT 1 FROM entries r WHERE r.reverses = e.id)", (*accts, ended)).fetchone()[0]))  # noqa: S608 - fixed codes
        put("tax_out", first.replace(day=dom).isoformat(), whole - new)
        put("tax_out", _months_on(first, 1).replace(day=dom).isoformat(), new)
    due = lambda upto: sum(sum(x) for x in tax.gst_now(con, upto)[3:5])  # noqa: E731 - in cash after credit, and reverse charge
    whole = due(today.isoformat())
    old = min(whole, due(ended))
    put("tax_out", first.replace(day=20).isoformat(), old)
    put("tax_out", _months_on(first, 1).replace(day=20).isoformat(), whole - old)


def forecast(con, weeks=WEEKS):
    """(rows, later, held). rows: [{from, in, out, left, by: {kind: paise}}]. What is overdue is in the first week. held: retention of subcontractors, which has no date until it is released."""
    mon = _monday()
    rows = [{"from": (mon + timedelta(days=7 * i)).isoformat(), "in": 0, "out": 0, "by": dict.fromkeys((k for k, _n, _s in KINDS), 0)} for i in range(weeks)]
    later, side = {"in": 0, "out": 0, "by": dict.fromkeys((k for k, _n, _s in KINDS), 0)}, {k: s for k, _n, s in KINDS}

    def put(kind, due, amt):
        if amt:
            i = max(0, (date.fromisoformat(due) - mon).days // 7)
            r = rows[i] if i < weeks else later
            r[side[kind]] += amt
            r["by"][kind] += amt
    _open_bills(con, put)
    _orders(con, put)
    _dues(con, put)
    put("staff_out", date.today().isoformat(), expense.owed(con))
    for r in planned(con):
        for d in dates_of(r, mon + timedelta(days=7 * weeks - 1)):
            put("plan_in" if r["side"] == "Receipt" else "plan_out", d.isoformat(), r["amount"])
    run = cash_now(con)
    for r in rows:
        run += r["in"] - r["out"]
        r["left"] = run
    return rows, later, -con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE account = ?", (SUB_RETENTION,)).fetchone()[0]


# ------------------------------------------------------------------ planned items: salaries, rent, loan instalments
def planned(con):
    return con.execute("SELECT * FROM cash_plan ORDER BY side, due, id").fetchall()


def save(con, user, f):
    v = {"name": text(f.get("name"), "Description", 120, need=True), "side": choice(f.get("side"), ["Payment", "Receipt"], "Type"), "amount": books.money_in(f.get("amount"), "Amount"),
         "due": day(f.get("due"), "First date"), "every": choice(f.get("every"), list(EVERY), "Frequency")}
    v["until"] = day(f.get("until"), "Last date", need=False, not_before=v["due"]) or ""
    with tx(con):
        rid = con.execute(f"INSERT INTO cash_plan ({', '.join(v)}, user_id, created_at) VALUES ({','.join('?' * len(v))},?,?)", (*v.values(), user["id"], now())).lastrowid  # noqa: S608 - fixed column names
        log(con, user, "cash_plan", rid, "Added", f"{v['name']}, {inr(v['amount'])}, {v['every'].lower()}")
    return rid


def remove(con, user, rid):
    with tx(con):
        r = one(con, "cash_plan", rid, "planned item")
        con.execute("DELETE FROM cash_plan WHERE id = ?", (rid,))
        log(con, user, "cash_plan", rid, "Removed", f"{r['name']}, {inr(r['amount'])}")
