"""The twelve processes: who owns each, how long a step may wait, and the 26 KPIs. Every figure is worked out from the records, here and nowhere else, so a desk, an overview and the KPI page cannot disagree."""
import json
from datetime import date, timedelta
from statistics import median

from . import rfq
from .db import Problem, get_setting, now, put_setting, today, tx
from .rules.calc import to_dec
from .sales import as_id, choice, day, one, same_rev, staff, text

FEW = 5                                                           # fewer records than this say nothing
P = [  # number, name, starts when, ends when, role that owns it when no person is set, APQC (our reading of version 7.4)
    (1, "Lead To Order", "A lead is recorded", "The sales order is confirmed", "Sales", "3.5.1, 3.5.3, 3.5.4"),
    (2, "Design To Price", "A design or price is requested", "The margin decision is recorded", "Sales", "3.5.3, 4.2.2"),
    (3, "Procure To Pay", "A purchase request is raised", "The vendor is paid", "Project Manager", "4.2.2 to 4.2.4, 9.6.1"),
    (4, "Material To Site", "Site requests material", "It is accepted and in site stock", "Project Manager", "4.4.2 to 4.4.4"),
    (5, "Order To Handover", "The sales order is confirmed", "The customer signs the handover", "Project Manager", "5.3, 13.2.3"),
    (6, "Subcontract To Pay", "Work is to be given out", "Retention is released", "Project Manager", "4.2.2 to 4.2.4, 9.6.1"),
    (7, "Bill To Cash", "Work is ready to bill", "The money is received and matched", "Accountant", "9.2"),
    (8, "Expense To Reimbursement", "Money is spent at site", "The person is reimbursed", "Accountant", "9.6.2"),
    (9, "Month End To P&L", "The month ends", "The month is closed and the P&L reviewed", "Accountant", "9.1.4, 9.3, 9.9"),
    (10, "Task To Completion", "A task is assigned", "The assigner accepts the result", "Owner", "Own"),
    (11, "New Party To Master Record", "A customer, vendor or product is added", "It is checked and approved for use", "Accountant", "2.1.4, 4.2.2"),
    (12, "Review To Improvement", "The month ends", "Every action is closed", "Owner", "13.1.4, 13.1.5")]
NAME = {p[0]: p[1] for p in P}
CLOCKS = [  # key, process, what waits, days proposed. 0 or blank: switched off
    ("lead", 1, "Opportunity without contact", 14), ("lapse", 2, "Vendor price or quotation ends in", 7), ("request", 3, "Purchase request without a decision", 2), ("challan", 4, "Challan not confirmed", 3), ("certify", 6, "Subcontractor bill to be certified", 7),
    ("ready", 7, "Ready and not billed", 3), ("expense", 8, "Expense waiting for approval", 5), ("close", 9, "Month closed by working day", 7), ("task", 10, "Task not accepted or verified", 2), ("vendor", 11, "Vendor not checked", 3)]
STEPS = [("tasks", "Tasks that Apex gives to the person with the next step"), ("vendor_check", "Check of a new vendor before its first PO, and of changed bank details")]
ACTION = ("Open", "Closed")


def owner(con, no):
    """The person who owns a process: the one set in Settings, else the first active person of its role."""
    o = get_setting(con, "process")["owners"].get(str(no))
    r = con.execute("SELECT id FROM users WHERE id = ? AND active = 1", (int(o),)).fetchone() if o else None
    r = r or con.execute("SELECT id FROM users WHERE role = ? AND active = 1 ORDER BY id LIMIT 1", (P[no - 1][4],)).fetchone() or con.execute("SELECT id FROM users WHERE role IN ('Owner', 'Admin') AND active = 1 ORDER BY role <> 'Owner', id LIMIT 1").fetchone()
    return r["id"] if r else None


def clock(con, k):
    """Days a step may wait, or 0 when this limit is switched off."""
    return int(get_setting(con, "process")["clocks"].get(k) or 0)


def on(con, step):
    return step not in get_setting(con, "process")["steps_off"]


def save(con, user, f):
    with tx(con):
        s = get_setting(con, "process")
        owners, clocks, targets = {}, {}, {}
        for p in P:
            v = f.get(f"owner{p[0]}")
            if v:
                owners[str(p[0])] = staff(con, v, p[1])["id"]
        for k, _, name, _ in CLOCKS:
            v = str(f.get(f"clock_{k}") or "").strip()
            if v and (not v.isdigit() or int(v) > 365):
                raise Problem(f"{name}: enter days, from 1 to 365, or leave it blank.")
            if v and int(v):
                clocks[k] = int(v)
        for k in KPI:
            v = str(f.get(f"target_{k}") or "").strip()
            if v:
                try:
                    targets[k] = float(v)
                except ValueError:
                    raise Problem(f"{KPI[k][1]}: enter the target as a number.") from None
        put_setting(con, user, "process", {**s, "owners": owners, "clocks": clocks, "targets": targets, "steps_off": [k for k, _ in STEPS if f.get(f"step_{k}") != "yes"]})


# ------------------------------------------------------------------ reading
def docs(con, folder):
    """The documents of one folder of the sales, purchase and billing modules."""
    from core.storage import LAYOUT
    return [json.loads(r[0]) for r in con.execute("SELECT data FROM docs WHERE folder = ?", (LAYOUT[folder],))]


def _days(a, b):
    return max(0, (date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days)


def _within(d, a, b):
    return bool(d) and a <= d[:10] <= b


def _share(good, all_):
    """(percent, how many it is from)"""
    return (round(100 * good / all_, 1) if all_ else None, all_)


def _median(xs):
    return (median(xs) if xs else None, len(xs))


def working_days(con, a, b):
    """Working days after a, up to and including b. Sundays and the holidays in Settings are left out."""
    off, n, d, end = set(get_setting(con, "holidays")), 0, date.fromisoformat(a) + timedelta(days=1), date.fromisoformat(b)
    while d <= end:
        n += d.weekday() != 6 and d.isoformat() not in off
        d += timedelta(days=1)
    return n


# ------------------------------------------------------------------ the KPIs: (value, number of records)
def _win(con, a, b):
    r = [x[0] for x in con.execute("SELECT stage FROM opps WHERE stage IN ('Won', 'Lost') AND substr(closed_at, 1, 10) BETWEEN ? AND ?", (a, b))]
    return _share(r.count("Won"), len(r))


def _lead_order(con, a, b):
    made = {d["id"]: str(d.get("created_at") or "") for d in docs(con, "leads")}
    return _median([_days(made.get(o["lead"]) or o["created_at"], o["closed_at"]) for o in con.execute("SELECT * FROM opps WHERE stage = 'Won' AND substr(closed_at, 1, 10) BETWEEN ? AND ?", (a, b))])


def _follow(con, a, b):
    by, good, n = {}, 0, 0
    for c in con.execute("SELECT kind, ref, on_day, next_on FROM calls ORDER BY on_day, id"):
        by.setdefault((c["kind"], c["ref"]), []).append(c)
    for rows in by.values():
        for i, c in enumerate(rows):
            if _within(c["next_on"], a, min(b, today())) and (i + 1 < len(rows) or c["next_on"] < today()):
                n += 1
                good += i + 1 < len(rows) and rows[i + 1]["on_day"] <= c["next_on"]
    return _share(good, n)


def _req_margin(con, a, b):
    return _median([_days(r["first"], r["at"]) for r in con.execute("SELECT MIN(m.at) at, MIN(COALESCE((SELECT MIN(created_at) FROM designs WHERE opp_id = b.opp_id), b.created_at)) first FROM margin_calls m JOIN boqs b ON b.id = m.boq_id WHERE m.status = 'Approved' GROUP BY b.opp_id HAVING substr(MIN(m.at), 1, 10) BETWEEN ? AND ?", (a, b))])


def _backed(con, a, b):
    cost = vend = n = 0
    for (bid,) in con.execute("SELECT DISTINCT boq_id FROM margin_calls WHERE status = 'Approved' AND substr(at, 1, 10) BETWEEN ? AND ?", (a, b)).fetchall():
        s = rfq.sheet(con, bid)
        cost, vend, n = cost + s["cost"], vend + s["backed"] * s["cost"], n + 1
    return (round(100 * vend / cost, 1) if cost else None, n)


def _saved(con, a, b):
    r = con.execute("SELECT SUM(CAST(qty AS REAL) * CAST(first_rate AS REAL)) f, SUM(CAST(qty AS REAL) * CAST(rate AS REAL)) r, COUNT(*) n FROM locks WHERE undone_at = '' AND substr(at, 1, 10) BETWEEN ? AND ?", (a, b)).fetchone()
    return (round(100 * (r["f"] - r["r"]) / r["f"], 1) if r["f"] else None, r["n"])


def _req_po(con, a, b):
    return _median([_days(r["created_at"], r["accepted_at"]) for r in con.execute("SELECT * FROM requests WHERE kind = 'Purchase' AND accepted_at <> '' AND substr(accepted_at, 1, 10) BETWEEN ? AND ?", (a, b))])


def _vendor_time(con, a, b):
    good = n = 0
    for r in con.execute("SELECT l.id, l.qty, p.due FROM po_lines l JOIN pos p ON p.id = l.po_id WHERE p.kind = 'Purchase' AND p.status NOT IN ('Draft', 'Cancelled', 'Waiting For Approval') AND p.due BETWEEN ? AND ? AND CAST(l.qty AS REAL) > 0", (a, min(b, today()))).fetchall():
        got = sum(to_dec(x[0]) for x in con.execute("SELECT g.qty FROM grn_lines g JOIN grns h ON h.id = g.grn_id WHERE g.po_line_id = ? AND h.day <= ?", (r["id"], r["due"])))
        if r["due"] < today() or got >= to_dec(r["qty"]):
            n += 1
            good += got >= to_dec(r["qty"])
    return _share(good, n)


PAID = "SELECT b.id, b.bill_date, b.po_id, MAX(m.dated) paid FROM vbills b JOIN money_for f ON f.doc_kind = 'vbill' AND f.doc_id = b.id JOIN moneys m ON m.id = f.money_id AND m.status = 'Posted' WHERE b.status = 'Posted' GROUP BY b.id HAVING MAX(m.dated) BETWEEN ? AND ?"


def _po_paid(con, a, b):
    return _median([_days(r["dated"], r["paid"]) for r in con.execute(f"SELECT x.*, p.dated FROM ({PAID}) x JOIN pos p ON p.id = x.po_id", (a, b))])  # noqa: S608 - fixed words


def _bill_paid(con, a, b):
    return _median([_days(r["bill_date"], r["paid"]) for r in con.execute(PAID, (a, b))])


def _mat_time(con, a, b):
    rows = con.execute("SELECT needed, accepted_at, status FROM requests WHERE kind = 'Material' AND status IN ('Approved', 'Ordered', 'Closed') AND needed BETWEEN ? AND ? AND (needed < ? OR accepted_at <> '')", (a, b, today())).fetchall()
    return _share(sum(bool(r["accepted_at"]) and r["accepted_at"][:10] <= r["needed"] for r in rows), len(rows))


def _rejected(con, a, b):
    r = con.execute("SELECT SUM(CAST(g.rejected AS REAL)) x, SUM(CAST(g.qty AS REAL) + CAST(g.rejected AS REAL)) q, COUNT(*) n FROM grn_lines g JOIN grns h ON h.id = g.grn_id JOIN pos p ON p.id = h.po_id WHERE p.kind = 'Purchase' AND h.day BETWEEN ? AND ?", (a, b)).fetchone()
    return (round(100 * r["x"] / r["q"], 1) if r["q"] else None, r["n"])


def _handed(con):
    return {r[0]: r[1][:10] for r in con.execute("SELECT ref_id, MIN(at) FROM history WHERE kind = 'project' AND action = 'Handed Over' GROUP BY ref_id")}


def _handover(con, a, b):
    got = _handed(con)
    rows = con.execute("SELECT id, handover FROM projects WHERE kind <> 'Internal' AND status NOT IN ('Direct', 'Cancelled') AND handover BETWEEN ? AND ? AND (handover < ? OR status <> 'Live')", (a, b, today())).fetchall()
    return _share(sum(bool(got.get(r["id"])) and got[r["id"]] <= r["handover"] for r in rows), len(rows))


def _margin(con, a, b):
    """Points of margin on the work of projects that were handed over in the period, against the budget of their margin decision."""
    from . import plan
    got, out = _handed(con), []
    for p in con.execute("SELECT * FROM projects WHERE kind = 'Order' AND status IN ('Handed Over', 'Closed')").fetchall():
        v = p["value"] + p["extra_value"]
        if _within(got.get(p["id"]), a, b) and v and p["budget"]:
            m = plan.money_of(con, p)
            out.append(100 * (p["budget"] + p["extra_budget"] - m["spent"] - m["to_come"]) / v)
    return (round(sum(out) / len(out), 1) if out else None, len(out))


def _snags(con, a, b):
    return _median([_days(r["created_at"], r["at"]) for r in con.execute("SELECT s.created_at, MAX(h.at) at FROM snags s JOIN history h ON h.kind = 'snag' AND h.ref_id = s.id AND h.action = 'Closed' WHERE s.status = 'Closed' GROUP BY s.id HAVING substr(MAX(h.at), 1, 10) BETWEEN ? AND ?", (a, b))])


def _certified(con, a, b):
    lim = clock(con, "certify")
    if not lim:
        return None, 0
    got = con.execute("SELECT MIN(CASE step WHEN 'Received' THEN at END) a, MIN(CASE step WHEN 'Certified' THEN at END) b FROM bill_steps GROUP BY bill").fetchall()
    rows = [r for r in got if r["a"] and _within(r["a"], a, b) and (r["b"] or _days(r["a"], today()) > lim)]
    return _share(sum(bool(r["b"]) and _days(r["a"], r["b"]) <= lim for r in rows), len(rows))


def _unbilled_sub(con, _a, _b):
    from . import subcon
    rows = subcon.work_orders(con)
    return sum(r["to_bill"] for r in rows) / 100, len(rows)


def _ready(con, a, b):
    out = []
    for v in con.execute("SELECT project_id, dated FROM invoices WHERE kind = 'Tax Invoice' AND status = 'Issued' AND project_id IS NOT NULL AND dated BETWEEN ? AND ?", (a, b)).fetchall():
        last = con.execute("SELECT MAX(dated) FROM invoices WHERE project_id = ? AND status = 'Issued' AND kind = 'Tax Invoice' AND dated < ?", (v["project_id"], v["dated"])).fetchone()[0] or ""
        first = con.execute("SELECT MIN(day) FROM measures WHERE project_id = ? AND day > ? AND day <= ?", (v["project_id"], last, v["dated"])).fetchone()[0]
        if first:
            out.append(_days(first, v["dated"]))
    return _median(out)


def _right(con, a, b):
    rows = con.execute("SELECT v.status, EXISTS (SELECT 1 FROM invoices c WHERE c.against_id = v.id AND c.kind = 'Credit Note' AND c.status = 'Issued') back FROM invoices v WHERE v.kind <> 'Credit Note' AND v.status IN ('Issued', 'Cancelled') AND v.dated BETWEEN ? AND ?", (a, b)).fetchall()
    return _share(sum(r["status"] == "Issued" and not r["back"] for r in rows), len(rows))


def _dso(con, _a, b):
    from .books import CUSTOMERS
    since = (date.fromisoformat(b) - timedelta(days=90)).isoformat()
    r = con.execute("SELECT SUM(CASE kind WHEN 'Credit Note' THEN -grand ELSE grand END) v, COUNT(*) n FROM invoices WHERE status = 'Issued' AND dated > ? AND dated <= ?", (since, b)).fetchone()
    due = con.execute("SELECT COALESCE(SUM(l.amount), 0) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE l.account = ? AND e.dated <= ?", (CUSTOMERS, b)).fetchone()[0]
    return (round(due * 90 / r["v"]) if r["v"] and r["v"] > 0 else None, r["n"])


def _expense(con, a, b):
    return _median([_days(r["created_at"], r["at"]) for r in con.execute("SELECT x.created_at, MIN(h.at) at FROM expenses x JOIN history h ON h.kind = 'expense' AND h.ref_id = x.id AND h.action = 'Posted' GROUP BY x.id HAVING substr(MIN(h.at), 1, 10) BETWEEN ? AND ?", (a, b))])


def _close(con, a, b):
    out = []
    for h in con.execute("SELECT at, detail FROM history WHERE kind = 'books' AND action = 'Closed' AND substr(at, 1, 10) BETWEEN ? AND ?", (a, b)):
        try:
            from datetime import datetime
            out.append(working_days(con, datetime.strptime(h["detail"].removeprefix("Up to "), "%d-%b-%Y").date().isoformat(), h["at"][:10]))      # noqa: DTZ007 - a date only
        except ValueError:
            continue
    return _median(out)


def _tasks(con, a, b):
    rows = con.execute("SELECT submitted_at, due FROM work WHERE status IN ('Submitted', 'Completed') AND submitted_at <> '' AND substr(submitted_at, 1, 10) BETWEEN ? AND ?", (a, b)).fetchall()
    more = con.execute("SELECT done_at, finish FROM tasks WHERE status = 'Done' AND done_at <> '' AND substr(done_at, 1, 10) BETWEEN ? AND ?", (a, b)).fetchall()
    return _share(sum(r[0][:10] <= r[1] for r in (*rows, *more)), len(rows) + len(more))


def _first(con, a, b):
    rows = con.execute("SELECT returned FROM work WHERE status = 'Completed' AND by_id <> owner_id AND substr(done_at, 1, 10) BETWEEN ? AND ?", (a, b)).fetchall()
    return _share(sum(r[0] == 0 for r in rows), len(rows))


def _checked(con, a, b):
    rows = con.execute("SELECT v.ext, MIN(p.dated) first FROM pos p JOIN vendors v ON v.id = p.vendor_id WHERE p.status NOT IN ('Draft', 'Cancelled') GROUP BY v.id HAVING MIN(p.dated) BETWEEN ? AND ?", (a, b)).fetchall()
    ok = {r[0]: r[1][:10] for r in con.execute("SELECT master, MIN(decided_at) FROM vendor_checks WHERE what = 'New vendor' AND status = 'Approved' GROUP BY master")}
    return _share(sum(bool(r["ext"]) and ok.get(r["ext"], "9") <= r["first"] for r in rows), len(rows))


def _actions(con, a, b):
    rows = con.execute("SELECT due, done_at FROM actions WHERE due BETWEEN ? AND ? AND (due < ? OR done_at <> '')", (a, b, today())).fetchall()
    return _share(sum(bool(r["done_at"]) and r["done_at"][:10] <= r["due"] for r in rows), len(rows))


KPI = {  # key: (process, name, unit, more is better, how it is worked out, APQC, the page with its records, function)
    "win": (1, "Win rate", "%", True, "Won ÷ (won + lost) opportunities", "Own", "/opportunities?s=Won", _win),
    "lead_order": (1, "Lead to order", "days", False, "Median days from lead to sales order", "Own", "/opportunities?s=Won", _lead_order),
    "follow": (1, "Follow-ups on time", "%", True, "Next actions done by their date ÷ all due", "Own", "/opportunities", _follow),
    "req_margin": (2, "Request to margin decision", "days", False, "Median days from the design or BOQ to the decision", "Own", "/pricing", _req_margin),
    "backed": (2, "Cost backed by vendors", "%", True, "Cost with a locked vendor price ÷ total cost", "Own", "/pricing", _backed),
    "saved": (2, "Saving from renegotiation", "%", True, "(First price − locked price) ÷ first price, for the quantity locked", "Own", "/rfqs/validity", _saved),
    "req_po": (3, "Request to PO", "days", False, "Median days from request until all of it is ordered", "Own", "/requests?s=all", _req_po),
    "vendor_time": (3, "Vendor on-time delivery", "%", True, "PO lines received by the promised date ÷ lines due", "Own", "/deliveries", _vendor_time),
    "po_paid": (3, "Procure to pay", "days", False, "Median days from PO to payment", "103094, near", "page:vpays", _po_paid),
    "bill_paid": (3, "Vendor bill to payment", "days", False, "Median days from bill date to payment", "100575", "page:vbills", _bill_paid),
    "mat_time": (4, "Material on time at site", "%", True, "Requests served by the date required ÷ all due", "Own", "/requests?k=Material&s=all", _mat_time),
    "mat_rejected": (4, "Material rejected", "%", False, "Rejected ÷ inspected quantity", "Own", "page:grns", _rejected),
    "handover": (5, "Handover on time", "%", True, "Projects handed over by the agreed date ÷ projects due", "101903, near", "/projects?status=All", _handover),
    "margin": (5, "Margin against decision", "points", True, "Margin of handed over projects − margin decided", "Own", "/projects?status=Handed+Over", _margin),
    "snags": (5, "Snag closing time", "days", False, "Median days from raised to closed", "Own", "/snags", _snags),
    "certified": (6, "Certified in time", "%", True, "Bills certified within the limit ÷ all bills", "Own", "/subcontracting/bills", _certified),
    "sub_unbilled": (6, "Measured and not billed", "₹", False, "Measured value − billed value, of all subcontractors", "Own", "/subcontractors", _unbilled_sub),
    "ready": (7, "Ready to billed", "days", False, "Median days from measured to billed", "100164, near", "/ready", _ready),
    "right": (7, "Bills right first time", "%", True, "Bills without credit note or cancellation ÷ all bills", "Own", "page:bills:invoice", _right),
    "dso": (7, "Days sales outstanding", "days", False, "Outstanding ÷ billed in 90 days × 90", "100178", "page:#rep:receivables", _dso),
    "expense": (8, "Expense to approval", "days", False, "Median days", "100587, near", "/expenses", _expense),
    "close": (9, "Days to close", "days", False, "Working days from month end to closing", "100162, near", "/accounts/close", _close),
    "tasks": (10, "Tasks on time", "%", True, "Submitted by the due date ÷ all submitted", "Own", "/tasks/all?s=done", _tasks),
    "first": (10, "Accepted first time", "%", True, "Accepted without being returned ÷ all accepted", "Own", "/tasks/all?s=done", _first),
    "checked": (11, "Vendors checked before first PO", "%", True, "Checked ÷ vendors with a first PO in the period", "Own", "/vendor-checks", _checked),
    "actions": (12, "Actions closed on time", "%", True, "Closed by their date ÷ all due", "Own", "/review", _actions),
}
COUNTS_ALL = ("sub_unbilled", "dso")                              # a position on a day, not a share of some records
MONEY = {"margin", "backed", "saved", "sub_unbilled"}             # hidden without the right to see costs


def month(back=0, d=None):
    """(first day, last day, name) of a month, `back` months before the present one."""
    d = d or date.today()
    y, m = divmod(d.year * 12 + d.month - 1 - back, 12)
    a = date(y, m + 1, 1)
    b = (a + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    return a.isoformat(), b.isoformat(), f"{a:%B %Y}"


def value(con, k, a, b):
    """{value, n, text, few} of one KPI for a period."""
    v, n = KPI[k][7](con, a, b)
    few = v is not None and n < FEW and k not in COUNTS_ALL
    return {"value": v, "n": n, "few": few, "text": "No records" if v is None else "Too few to judge" if few else show(k, v)}


def show(k, v):
    u = KPI[k][2]
    if u == "₹":
        from .rules.calc import fmt_inr
        return f"₹ {fmt_inr(round(v))}"
    return f"{v:g}%" if u == "%" else f"{v:+g} points" if u == "points" else f"{v:g} {'day' if v == 1 else 'days'}"


def missed(con, k, v):
    """Whether a value is outside its target. Without a target nothing is judged."""
    t = get_setting(con, "process")["targets"].get(k)
    return bool(t is not None and v["value"] is not None and not v["few"] and (v["value"] < t if KPI[k][3] else v["value"] > t))


def shown_to(user):
    from .access import can
    return [k for k in KPI if k not in MONEY or can(user, "margin.view") or k == "sub_unbilled" and can(user, "buy.view")]


# ------------------------------------------------------------------ the monthly review
def save_action(con, user, f, aid=None):
    with tx(con):
        if aid:
            r = one(con, "actions", aid, "action")
            same_rev(r, f.get("rev"), "action")
            to, res = choice(f.get("status"), ACTION, "Status"), text(f.get("result"), "Result", 500, need=f.get("status") == "Closed")
            if user["id"] not in (r["owner_id"], r["by_id"]) and user["role"] not in ("Owner", "Admin"):
                raise Problem("Only its owner, the person who entered it, an Admin or the Owner can change this action.")
            con.execute("UPDATE actions SET status = ?, result = ?, done_at = ?, rev = rev + 1 WHERE id = ?", (to, res, now() if to == "Closed" else "", aid))
            return aid
        from .presale import propose
        m = str(f.get("month") or "")
        v = {"month": m if len(m) == 7 else today()[:7], "process": as_id(f.get("process"), "Process"), "what": text(f.get("what"), "What was seen", 300, need=True), "cause": text(f.get("cause"), "Cause", 300), "action": text(f.get("action"), "Action", 300, need=True), "owner_id": staff(con, f.get("owner_id"), "Owner")["id"],
             "due": day(f.get("due"), "Due date", not_before=today()), "status": "Open", "by_id": user["id"], "at": now()}
        if v["process"] not in NAME:
            raise Problem("Process: choose one from the list.")
        aid = con.execute(f"INSERT INTO actions ({', '.join(v)}) VALUES ({','.join('?' * len(v))})", tuple(v.values())).lastrowid  # noqa: S608
        if v["owner_id"] != user["id"]:
            propose(con, user, v["owner_id"], f"Improve: {v['action']}"[:160], v["due"], "/review", f"Monthly review, {v['month']}")
    return aid
