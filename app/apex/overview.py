"""The Overview of each module: up to six steps with number and value, up to three things that need attention, up to three KPIs, and what can be made new.

Each step is counted from the same records that its page lists. The KPIs come from process.py, so this page and Process KPIs cannot differ."""
from datetime import date, timedelta

from . import books, db, expense, menu, process, ready, recover, rfq, site, stores, subcon
from .access import can
from .rules.calc import to_dec
from .rules.pricing import LINES
from .sales import show_date

LATE, SOON = "late", "due"
KPIS = {"tasks": ("tasks", "first"), "sales": ("win", "lead_order", "follow"), "pricing": ("req_margin", "backed", "saved"), "projects": ("handover", "margin", "snags"), "purchase": ("req_po", "vendor_time", "mat_rejected"), "subcon": ("certified", "sub_unbilled"), "billing": ("ready", "right", "dso"),
        "accounts": ("bill_paid", "expense", "close"), "master": ("checked",)}
SUBS = {"tasks": "All work that has a person and a date, whatever it is about", "sales": "From the first call to the customer’s order", "pricing": "From a design request to the margin decision", "projects": "From the kick-off to the customer’s signature", "purchase": "From a request to material at the site",
        "subcon": "Work given to subcontractors, from the work order to the last payment", "billing": "From work that can be billed to the receipt", "accounts": "What is payable, and the books of the month", "insights": "How the twelve processes are doing", "master": "Customers, vendors, products and accounts that every document uses", "office": "Letters of the company", "settings": "What is set up, and what is still to be done"}


class F:
    """The filter: period, person, service line and project. It stays while the person moves between modules."""
    PERIODS = {"month": "This month", "last": "Last month", "quarter": "Last 90 days", "year": "This financial year"}

    def __init__(self, period="", who=0, line="", project=0):
        self.period, self.who, self.line, self.project = period if period in self.PERIODS else "month", who, line if line in LINES else "", project
        t = date.today()
        a, b, _ = process.month(1 if self.period == "last" else 0)
        self.a, self.b = {"quarter": ((t - timedelta(days=90)).isoformat(), t.isoformat()), "year": (books.year_start(t.isoformat()), t.isoformat())}.get(self.period, (a, b))

    def sql(self, who="", line="", project=""):
        """Conditions for the columns that a table has."""
        out, args = [], []
        for col, v in ((who, self.who), (line, self.line), (project, self.project)):
            if col and v:
                out.append(f" AND {col} = ?")
                args.append(v)
        return "".join(out), args


def _n(con, sql, *a):
    r = con.execute(sql, a).fetchone()
    return r[0] or 0, (r[1] if len(r) > 1 else None)


def tasks(con, user, f, docs):
    who = f.who or (None if user["role"] in ("Owner", "Admin", "Project Manager") else user["id"])
    t, week = db.today(), (date.today() + timedelta(days=7)).isoformat()
    w, p = "w.status IN ('Assigned', 'In Progress', 'On Hold') AND (? IS NULL OR w.owner_id = ?)", "t.status <> 'Done' AND j.status = 'Live' AND (? IS NULL OR t.owner_id = ?)"
    both = lambda a, b, *x: _n(con, f"SELECT COUNT(*) FROM work w WHERE {w} AND {a}", who, who, *x)[0] + _n(con, f"SELECT COUNT(*) FROM tasks t JOIN projects j ON j.id = t.project_id WHERE {p} AND {b}", who, who, *x)[0]  # noqa: E731, S608 - fixed words
    url = lambda s: f"/tasks/all?s={s}" + (f"&who={who}" if who else "")  # noqa: E731
    steps = [("Overdue", both("w.due < ?", "t.finish < ?", t), None, url("late")), ("Due today", both("w.due = ?", "t.finish = ?", t), None, url("today")), ("Next 7 days", both("w.due > ? AND w.due <= ?", "t.finish > ? AND t.finish <= ?", t, week), None, url("week")),
             ("Submitted", _n(con, "SELECT COUNT(*) FROM work w WHERE w.status = 'Submitted' AND (? IS NULL OR w.by_id = ?)", who, who)[0], None, url("submitted")), ("On hold", both("w.status = 'On Hold'", "t.held <> ''"), None, url("hold"))]
    need = []
    lim = process.clock(con, "task")
    for r in con.execute("SELECT w.id, w.title, w.status, w.created_at, w.submitted_at, u.name FROM work w JOIN users u ON u.id = w.owner_id WHERE w.status IN ('Assigned', 'Submitted') AND (? IS NULL OR w.owner_id = ? OR w.by_id = ?) ORDER BY w.created_at", (who, who, who)):
        n = process._days(r["submitted_at"] or r["created_at"], t)
        if lim and n > lim:
            need.append((LATE, f"{r['title']}: {'not accepted' if r['status'] == 'Assigned' else 'not verified'} for {n} days", r["name"], f"/workspace/{r['id']}"))
    for r in con.execute("SELECT w.id, w.title, w.due, u.name FROM work w JOIN users u ON u.id = w.owner_id WHERE w.status IN ('Assigned', 'In Progress', 'On Hold') AND w.due < ? AND (? IS NULL OR w.owner_id = ?) ORDER BY w.due LIMIT 3", (t, who, who)):
        need.append((LATE, r["title"], f"{r['name']}, due {show_date(r['due'])}", f"/workspace/{r['id']}"))
    for r in con.execute(f"SELECT t.id, t.title, t.finish, u.name, j.title job FROM tasks t JOIN projects j ON j.id = t.project_id LEFT JOIN users u ON u.id = t.owner_id WHERE {p} AND t.finish < ? ORDER BY t.finish LIMIT 3", (who, who, t)):  # noqa: S608
        need.append((LATE, r["title"], f"{r['name'] or 'No owner'}, {r['job']}, due {show_date(r['finish'])}", f"/tasks/{r['id']}"))
    return steps, need, [("Assign Task", "/workspace/new", "home"), ("New Follow-Up", "/workspace/new?kind=Follow-Up", "home")]


def sales(con, user, f, docs):
    from core import leads
    me = con.execute("SELECT name FROM users WHERE id = ?", (f.who,)).fetchone() if f.who else None
    ls = [d for d in docs("leads") if d.get("stage") not in leads.CLOSED and (not me or d.get("owner") == me["name"]) and (not f.line or d.get("sline") == f.line)]
    val = lambda xs: int(sum(to_dec(x.get("est_value") or 0) for x in xs) * 100)  # noqa: E731
    q, a = f.sql("owner_id", "line")
    opp = lambda s: _n(con, f"SELECT COUNT(*), SUM(value) FROM opps WHERE stage IN ({','.join('?' * len(s))}){q}", *s, *a)  # noqa: E731, S608
    new, good = [d for d in ls if d.get("stage") in ("New", "Contacted")], [d for d in ls if d.get("stage") not in ("New", "Contacted")]
    won = _n(con, f"SELECT COUNT(*), SUM(value) FROM opps WHERE stage = 'Won' AND substr(closed_at, 1, 10) BETWEEN ? AND ?{q}", f.a, f.b, *a)  # noqa: S608
    steps = [("Leads", len(new), val(new), "page:leads"), ("Qualified", len(good), val(good), "page:leads"), ("Opportunities", *opp(("Open", "In Design", "Pricing")), "/opportunities"), ("Quoted", *opp(("Quoted",)), "/opportunities?s=Quoted"), ("Negotiation", *opp(("Negotiation",)), "/opportunities?s=Negotiation"), ("Won", *won, "/opportunities?s=Won")]
    need, t = [], db.today()
    for d in sorted((d for d in ls if d.get("next_date") and d["next_date"] < t), key=lambda d: d["next_date"])[:3]:
        need.append((LATE, f"{d.get('next_action') or 'Follow up'}: {d.get('company')}", f"Lead {d.get('doc_no')}, was due {show_date(d['next_date'])}", f"/app/#lead:{d['id']}"))
    for o in con.execute(f"SELECT * FROM opps WHERE stage IN ('Open', 'In Design', 'Pricing', 'Quoted', 'Negotiation') AND next_on <> '' AND next_on < ?{q} ORDER BY next_on LIMIT 3", (t, *a)):  # noqa: S608
        need.append((LATE, f"{o['next_what'] or 'Follow up'}: {o['title']}", f"{o['customer']}, was due {show_date(o['next_on'])}", f"/opportunities/{o['id']}"))
    lim = process.clock(con, "lead")
    if lim:
        for o in con.execute(f"SELECT o.*, COALESCE((SELECT MAX(on_day) FROM calls WHERE kind = 'opp' AND ref = CAST(o.id AS TEXT)), substr(o.created_at, 1, 10)) last FROM opps o WHERE stage IN ('Open', 'In Design', 'Pricing', 'Quoted', 'Negotiation'){q} ORDER BY last LIMIT 3", a):  # noqa: S608
            if process._days(o["last"], t) > lim:
                need.append((SOON, f"No contact for {process._days(o['last'], t)} days: {o['title']}", o["customer"], f"/opportunities/{o['id']}"))
    return steps, need, [("New Opportunity", "/opportunities/new", "opps.edit")]


def pricing(con, user, f, docs):
    q, a = f.sql("d.owner_id", "o.line")
    des = lambda c: _n(con, f"SELECT COUNT(*) FROM designs d JOIN opps o ON o.id = d.opp_id WHERE {c}{q}", *a)[0]  # noqa: E731, S608
    q2, a2 = f.sql("", "o.line")
    frozen = _n(con, f"SELECT COUNT(*) FROM boqs b JOIN opps o ON o.id = b.opp_id WHERE b.status = 'Frozen' AND b.quote = ''{q2}", *a2)[0]  # noqa: S608
    sent = _n(con, "SELECT COUNT(*) FROM rfqs WHERE status = 'Sent'")[0]
    ok = [b["id"] for b in con.execute(f"SELECT b.id FROM boqs b JOIN opps o ON o.id = b.opp_id WHERE b.status = 'Frozen' AND b.quote = ''{q2}", a2).fetchall() if rfq.decision(con, b["id"])[1]]  # noqa: S608
    see = can(user, "rfq.view")
    steps = [("Designs requested", des("d.status = 'To Do'"), None, "/designs"), ("In design", des("d.status IN ('In Progress', 'For Review', 'Changes Requested')"), None, "/designs"), ("BOQ frozen", frozen, None, "/boqs"), *([("RFQs sent", sent, None, "/rfqs"), ("Prices locked", len(rfq.ending(con)), None, "/rfqs/validity"), ("Margin decided", len(ok), None, "/pricing")] if see else [])]
    need, t = [], db.today()
    for d in con.execute(f"SELECT d.*, o.customer FROM designs d JOIN opps o ON o.id = d.opp_id WHERE d.status NOT IN ('Approved', 'Submitted To Customer') AND d.due < ?{q} ORDER BY d.due LIMIT 3", (t, *a)):  # noqa: S608
        need.append((LATE, f"Design is late: {d['title']}", f"{d['customer']}, due {show_date(d['due'])}", f"/designs/{d['id']}"))
    if see:
        soon = (date.today() + timedelta(days=process.clock(con, "lapse") or rfq.SOON)).isoformat()
        end = [k for k in rfq.ending(con) if k["valid_until"] <= soon]
        if end:
            need.append((LATE if end[0]["valid_until"] < t else SOON, f"{len(end)} locked {'price ends' if len(end) == 1 else 'prices end'} by {show_date(soon)}", "Ask the vendor to extend it, or lock a new one", "/rfqs/validity"))
        for r in con.execute("SELECT r.* FROM rfqs r WHERE r.status = 'Sent' AND r.reply_by < ? AND EXISTS (SELECT 1 FROM rfq_vendors v WHERE v.rfq_id = r.id AND v.status = 'Sent') ORDER BY r.reply_by LIMIT 2", (t,)):
            need.append((LATE, f"Vendors have not replied: {r['title']}", f"Reply was due {show_date(r['reply_by'])}", f"/rfqs/{r['id']}"))
    return steps, need, [("New RFQ", "/rfqs/new", "buy.edit"), ("New Opportunity", "/opportunities/new", "opps.edit")]


def projects(con, user, f, docs):
    q, a = f.sql("p.manager_id", "", "p.id")
    live = con.execute(f"SELECT p.* FROM projects p WHERE p.status = 'Live' AND p.kind = 'Order'{q} ORDER BY p.handover, p.id", a).fetchall()  # noqa: S608
    kick = {r[0] for r in con.execute("SELECT project_id FROM papers WHERE kind = 'Kick-Off'")}
    no_kick = [p for p in live if p["id"] not in kick]
    n, v = dict.fromkeys(site.STEPS, 0), dict.fromkeys(site.STEPS, 0)
    for p in live:
        for r in site.status(con, p["id"]):
            if r["next"] in n and (not f.line or r["line"] == f.line):
                n[r["next"]] += 1
                v[r["next"]] += int(r["value"] * (1 - min(r[r["next"]] / r["qty_d"], 1)))
    money = can(user, "money.view")
    over = _n(con, f"SELECT COUNT(*), SUM(p.value + p.extra_value) FROM projects p WHERE p.status = 'Handed Over'{q}", *a)  # noqa: S608
    steps = [("Kick-off to do", len(no_kick), None, "/projects"), *[(f"{'Lines to be ' if s != 'Delivered' else 'Lines waiting for '}{'material' if s == 'Delivered' else s.lower()}", n[s], v[s] if money else None, "/lines") for s in site.STEPS], ("Handed over", over[0], over[1] if money else None, "/projects?status=Handed+Over")]
    need, t = [], db.today()
    for p in live:
        if p["handover"] < t:
            need.append((LATE, f"Handover is late: {p['title']}", f"Agreed for {show_date(p['handover'])}", f"/projects/{p['id']}"))
    if can(user, "cost.view"):
        for p in live:
            low = ready.low(con, p)
            if low:
                need.append((SOON, f"{p['title']} is {low[0]} points below the margin decided", books.inr(low[1]), f"/projects/{p['id']}/profit"))
    for p in no_kick[:2]:
        need.append((SOON, f"No kick-off record: {p['title']}", "Terms, drawings, budget and team", f"/projects/{p['id']}/papers"))
    return steps, need, [("New Internal Project", "/projects/new?type=Internal", "projects.edit"), ("New Project, Sales Order Awaited", "/projects/new?type=Awaited", "projects.edit")]


def purchase(con, user, f, docs):
    q, a = f.sql("", "", "r.project_id")
    q2, a2 = f.sql("", "", "p.project_id")
    money = can(user, "buy.view")
    req = _n(con, f"SELECT COUNT(*) FROM requests r WHERE r.status IN ('Waiting For Approval', 'Approved'){q}", *a)[0]  # noqa: S608
    rf = _n(con, f"SELECT COUNT(*) FROM rfqs r WHERE r.status <> 'Closed' AND r.purpose <> 'Quotation'{q}", *a)[0]  # noqa: S608
    po = _n(con, f"SELECT COUNT(*), SUM(p.taxable) FROM pos p WHERE p.kind = 'Purchase' AND p.status NOT IN ('Draft', 'Cancelled') AND p.dated BETWEEN ? AND ?{q2}", f.a, f.b, *a2)  # noqa: S608
    way = _n(con, f"SELECT COUNT(*), SUM(p.taxable) FROM pos p WHERE p.kind = 'Purchase' AND p.status IN ('Sent', 'Part Received'){q2}", *a2)  # noqa: S608
    got = _n(con, f"SELECT COUNT(*) FROM grns g JOIN pos p ON p.id = g.po_id WHERE p.kind = 'Purchase' AND g.day BETWEEN ? AND ?{q2}", f.a, f.b, *a2)[0]  # noqa: S608
    have = stores.board(con, 1)
    steps = [("Requested", req, None, "/requests"), *([("RFQ", rf, None, "/rfqs")] if can(user, "rfq.view") else []), ("PO issued", po[0], po[1] if money else None, "page:pos" if money else "/deliveries"), ("On the way", way[0], way[1] if money else None, "/deliveries"), ("Received", got, None, "page:grns" if money else "/orders"), ("Items in store", len(have), sum(x["value"] for x in have) if money else None, "/stores")]
    need, t = [], db.today()
    late = _n(con, f"SELECT COUNT(*), MIN(p.due) FROM pos p WHERE p.kind = 'Purchase' AND p.status IN ('Sent', 'Part Received') AND p.due < ?{q2}", t, *a2)  # noqa: S608
    if late[0]:
        need.append((LATE, f"{late[0]} {'delivery is' if late[0] == 1 else 'deliveries are'} late", f"The oldest was due {show_date(late[1])}", "/deliveries"))
    lim = process.clock(con, "request")
    for r in con.execute(f"SELECT r.* FROM requests r WHERE r.status = 'Waiting For Approval'{q} ORDER BY r.created_at LIMIT 3", a):  # noqa: S608
        n = process._days(r["created_at"], t)
        need.append((LATE if lim and n > lim else SOON, f"Request waits for approval: {r['note'] or r['number']}", f"For {n} {'day' if n == 1 else 'days'}", f"/requests/{r['id']}"))
    n = _n(con, f"SELECT COUNT(*) FROM requests r WHERE r.status = 'Approved' AND r.needed < ?{q}", t, *a)[0]  # noqa: S608
    if n:
        need.append((LATE, f"{n} approved {'request is' if n == 1 else 'requests are'} past the date needed", "Nothing is ordered or issued for a part of it", "/requests"))
    return steps, need, [("New Purchase Request", "/requests/new?kind=Purchase", "request.add"), ("New Material Request", "/requests/new?kind=Material", "request.add"), ("New RFQ", "/rfqs/new", "buy.edit")]


def sub(con, user, f, docs):
    rows = subcon.work_orders(con, f.project or None)
    t, lim = db.today(), process.clock(con, "certify")
    live = [r for r in rows if r["status"] not in ("Closed",)]
    works = {r["ext"] for r in rows}
    bills = [d for d in docs("vendor_bills") if d.get("po_id") in works and d.get("status") not in ("Cancelled", "Paid", None)]
    marks = {}
    for r in con.execute("SELECT bill, step, at FROM bill_steps"):
        marks.setdefault(r["bill"], {})[r["step"]] = r["at"]
    amt = lambda xs: int(sum(to_dec((x.get("totals") or {}).get("grand_total") or 0) for x in xs) * 100)  # noqa: E731
    cert = [d for d in bills if "Certified" in marks.get(d["id"], {})]
    steps = [("Work orders", len(live), sum(r["value"] for r in live), "/work-orders"), ("Measured, not billed", sum(bool(r["to_bill"]) for r in rows), sum(r["to_bill"] for r in rows), "/subcontracting/bills"), ("Bills open", len(bills), amt(bills), "/subcontracting/bills"), ("Certified", len(cert), amt(cert), "/subcontracting/bills"), ("Payable", sum(bool(r["payable"]) for r in rows), sum(r["payable"] for r in rows), "/subcontractors"), ("Retention held", sum(bool(r["held"]) for r in rows), sum(r["held"] for r in rows), "/subcontractors")]
    need = []
    for d in bills:
        m = marks.get(d["id"], {})
        n = process._days(m["Received"], t) if "Received" in m and "Certified" not in m else 0
        if lim and n > lim:
            need.append((LATE, f"Bill of {(d.get('vendor') or {}).get('name')} waits to be certified", f"Received {n} days ago", "/subcontracting/bills"))
    back = recover.to_recover(con, pid=f.project or None)
    if back:
        need.append((SOON, f"{books.inr(sum(r['amount'] for r in back))} to be recovered from subcontractors", f"{len(back)} {'entry' if len(back) == 1 else 'entries'}, for their next bills", "/subcontracting/recoveries"))
    waste = recover.over_waste(con, f.project or None)
    if waste:
        need.append((SOON, f"Wastage above the limit: {waste[0]['descr'][:60]}", f"{waste[0]['pct']}% on {waste[0]['project']}", "/subcontracting/recoveries"))
    return steps, need, [("New Subcontractor Site Expense", "/subcontracting/recoveries", "recover.edit")]


def billing(con, user, f, docs):
    rd = [x for x in ready.board(con) if not f.project or x["p"]["id"] == f.project] if can(user, "ready.view") else []
    pi = [d for d in docs("proforma") if d.get("status") == "Issued" and not d.get("invoice_id")]
    q, a = f.sql("", "", "project_id")
    made = _n(con, f"SELECT SUM(kind <> 'Credit Note'), SUM(CASE kind WHEN 'Credit Note' THEN -grand ELSE grand END) FROM invoices WHERE status = 'Issued' AND dated BETWEEN ? AND ?{q}", f.a, f.b, *a)  # noqa: S608
    opened = [b for b in ready.open_bills(con) if not f.project or b["project_id"] == f.project]
    late = [b for b in opened if b["days"] > 0]
    got = _n(con, f"SELECT COUNT(*), SUM(amount) FROM moneys WHERE kind = 'Receipt' AND party_kind = 'customer' AND status = 'Posted' AND dated BETWEEN ? AND ?{q}", f.a, f.b, *a)  # noqa: S608
    steps = [*([("Ready to bill", len(rd), sum(x["ready"] for x in rd), "/ready")] if can(user, "ready.view") else []), ("Proforma", len(pi), int(sum(to_dec((d.get("totals") or {}).get("grand_total") or 0) for d in pi) * 100), "page:bills:proforma"), ("Billed", made[0], made[1], "page:bills:invoice"), ("Not due yet", len(opened) - len(late), sum(b["left"] for b in opened if b["days"] <= 0), "/collections?s=all"), ("Overdue", len(late), sum(b["left"] for b in late), "/collections"), ("Received", *got, "page:bills:receipt")]
    need, t, lim = [], db.today(), process.clock(con, "ready")
    for b in late:
        k = b["call"]
        if k and k["promised"] and k["promised"] < t:
            need.append((LATE, f"{b['cust']} promised to pay by {show_date(k['promised'])}", f"{b['number']}, {books.inr(b['left'])}", "/collections"))
    if late:
        need.append((LATE, f"{b_count(len(late))} overdue, {books.inr(sum(x['left'] for x in late))}", f"The oldest is {late[0]['days']} days late: {late[0]['cust']}", "/collections"))
    for x in rd:
        if lim and x["days"] > lim:
            need.append((SOON, f"Ready and not billed for {x['days']} days: {x['p']['title']}", books.inr(x["ready"]), "/ready"))
    return steps, need, []


def b_count(n):
    return f"{n} {'bill is' if n == 1 else 'bills are'}"


def accounts(con, user, f, docs):
    from . import buy
    see, t = can(user, "books.view"), db.today()
    came = buy.received_not_billed(con, t)
    pay = con.execute(f"SELECT b.id, b.due, -SUM(l.amount) v FROM entry_lines l JOIN vbills b ON b.id = l.doc_id WHERE l.doc_kind = 'vbill' AND l.account IN ({','.join(map(str, books.PAYABLES))}) GROUP BY b.id HAVING SUM(l.amount) < 0").fetchall()  # noqa: S608 - fixed codes
    late = [r for r in pay if r["due"] < t]
    back = expense.owed(con)
    people = _n(con, f"SELECT COUNT(*) FROM ({expense.FIND} WHERE {expense.UNPAID})")[0]  # noqa: S608
    bank = _n(con, "SELECT COUNT(*) FROM bank_lines WHERE entry_line_id IS NULL")[0]
    last = db.get_setting(con, "books")["locked_to"]
    a, b, name = process.month(1)
    first = con.execute("SELECT MIN(dated) FROM entries").fetchone()[0]
    shut = not first or first > b or bool(last and last >= b)
    steps = [("Received, no bill yet", len({r["number"] for r in came}), sum(r["amount"] for r in came), "page:vbills"), ("Payable", len(pay), sum(r["v"] for r in pay), "page:#rep:payables"), ("Overdue", len(late), sum(r["v"] for r in late), "page:#rep:payables"), ("To reimburse", people, back, "/expenses"), *([("Bank lines to match", bank, None, "/accounts/bank"), (f"{name.split(' ')[0]} to close", 0 if shut else 1, None, "/accounts/close")] if see else [])]
    need = []
    lim = process.clock(con, "close")
    if see and not shut and lim and process.working_days(con, b, t) > lim:
        need.append((LATE, f"{name} is not closed", f"It was to be closed by the {lim}th working day", "/accounts/close"))
    if late:
        need.append((LATE, f"{books.inr(sum(r['v'] for r in late))} payable is overdue", f"{len(late)} vendor {'bill' if len(late) == 1 else 'bills'}", "page:#rep:payables"))
    if see:
        from . import tally
        w = tally.waiting(con, "", b)
        if w and con.execute("SELECT 1 FROM tally_files LIMIT 1").fetchone():
            need.append((SOON, f"{len(w)} entries up to {show_date(b)} are in no file for Tally", "", "/tally"))
        for r in con.execute("SELECT number, problem FROM mirror WHERE problem <> '' LIMIT 2"):
            need.append((LATE, f"{r['number']} is not posted to the accounts", r["problem"], "/accounts/close"))
    return steps, need, [("New Journal Entry", "/accounts/journal", "books.edit"), ("New Payment", "/payments/new", "pay.edit")]


def insights(con, user, f, docs):
    tgt, rows = db.get_setting(con, "process")["targets"], []
    for k in process.shown_to(user):
        v = process.value(con, k, f.a, f.b)
        rows.append((k, v, tgt.get(k)))
    bad = [r for r in rows if process.missed(con, r[0], r[1])]
    good = [r for r in rows if r[2] is not None and r[1]["value"] is not None and not r[1]["few"] and r not in bad]
    few = [r for r in rows if r[1]["value"] is None or r[1]["few"]]
    t = db.today()
    steps = [("Within target", len(good), None, "/kpis"), ("Outside target", len(bad), None, "/kpis"), ("No target set", len([r for r in rows if r[2] is None and r not in few]), None, "/kpis"), ("Too few records", len(few), None, "/kpis"), ("Checks passed", _n(con, "SELECT COUNT(*) FROM passed WHERE substr(at, 1, 10) BETWEEN ? AND ?", f.a, f.b)[0], None, "/exceptions"), ("Actions open", _n(con, "SELECT COUNT(*) FROM actions WHERE status = 'Open'")[0], None, "/review")]
    need = [(LATE, f"{process.KPI[k][1]} is {v['text']}", f"Target {process.show(k, x)}. {process.NAME[process.KPI[k][0]]}", "/kpis") for k, v, x in bad]
    need += [(LATE, f"Action is late: {r['action']}", f"Due {show_date(r['due'])}", "/review") for r in con.execute("SELECT * FROM actions WHERE status = 'Open' AND due < ? ORDER BY due LIMIT 3", (t,))]
    return steps, need, []


def master(con, user, f, docs):
    ven = docs("masters/vendors")
    last = {}
    for r in con.execute("SELECT master, status FROM vendor_checks WHERE what = 'New vendor' ORDER BY id"):
        last[r["master"]] = r["status"]
    ask = _n(con, "SELECT COUNT(*) FROM vendor_checks WHERE status = 'Asked'")[0]
    steps = [("To be checked", ask, None, "/vendor-checks"), ("Vendors incomplete", sum(bool(recover.missing(m)) for m in ven), None, "page:masters:vendor"), ("Vendors approved", sum(last.get(m["id"]) == "Approved" for m in ven), None, "page:masters:vendor"), ("Vendors rejected", sum(last.get(m["id"]) == "Refused" for m in ven), None, "/vendor-checks?s=all"), ("Customers", len(docs("masters/customers")), None, "page:masters:customer"), ("Products", len(docs("masters/products")), None, "page:masters:product")]
    need, lim, t = [], process.clock(con, "vendor"), db.today()
    for r in con.execute("SELECT * FROM vendor_checks WHERE status = 'Asked' ORDER BY at LIMIT 3"):
        n = process._days(r["at"], t)
        need.append((LATE if lim and n > lim else SOON, f"{r['vendor']}: {r['what'].lower()} to be checked", f"For {n} {'day' if n == 1 else 'days'}", "/vendor-checks"))
    return steps, need, []


def office(con, user, f, docs):
    ls = docs("letters")
    draft = [d for d in ls if d.get("status") in ("Draft", None)]
    done = [d for d in ls if d.get("status") == "Issued" and f.a <= str(d.get("date") or "")[:10] <= f.b]
    need = [(SOON, f"Letter in draft: {d.get('subject') or d.get('doc_no') or 'No subject'}", (d.get("to") or {}).get("name") or "" if isinstance(d.get("to"), dict) else "", "page:letters") for d in draft[:3]]
    return [("In draft", len(draft), None, "page:letters"), ("Issued", len(done), None, "page:letters")], need, []


def settings(con, user, f, docs):
    c, p = db.get_setting(con, "company"), db.get_setting(con, "process")
    n = lambda ok: "Done" if ok else "To do"  # noqa: E731
    people = con.execute("SELECT role, COUNT(*) n FROM users WHERE active = 1 GROUP BY role").fetchall()
    full = bool(c.get("phone") and c.get("email") and c.get("bank"))
    steps = [("Company details", n(full), None, "page:settings:company"), ("Users", sum(r["n"] for r in people), None, "/users"), ("PCs", _n(con, "SELECT COUNT(*) FROM pcs WHERE removed_at IS NULL")[0], None, "/pcs"), ("Process owners", n(len(p["owners"]) == len(process.P)), None, "/process-owners"), ("Time limits", n(bool(p["clocks"])), None, "/process-owners"), ("Ledger names for Tally", n(bool(db.get_setting(con, "tally")["company"])), None, "/tally/names")]
    need = []
    if not full:
        need.append((SOON, "Complete the company’s phone, email and bank account", "They print on every document", "page:settings:company"))
    if not any(r["role"] == "Accountant" for r in people):
        need.append((SOON, "No user has the role Accountant", "Vendor checks and payments wait for this role", "/users"))
    if not p["owners"]:
        need.append((SOON, "No process has an owner yet", "Until then the first person of each role is taken", "/process-owners"))
    return steps, need, []


PAGES = {"tasks": tasks, "sales": sales, "pricing": pricing, "projects": projects, "purchase": purchase, "subcon": sub, "billing": billing, "accounts": accounts, "insights": insights, "master": master, "office": office, "settings": settings}
MOST = {"steps": 6, "need": 3, "kpis": 3}


def build(con, user, key, f):
    """{steps, need, more, kpis, new} of one module for one person."""
    seen = {}

    def docs(folder):
        if folder not in seen:
            seen[folder] = process.docs(con, folder)
        return seen[folder]
    steps, need, new = PAGES[key](con, user, f, docs)
    money = can(user, "money.view")
    steps, need = [x for x in steps if menu.may(user, x[3])], [x for x in need if menu.may(user, x[3])]
    need = sorted(need, key=lambda x: x[0] != LATE)
    mine = process.shown_to(user) if can(user, "kpis.view") else [k for k in KPIS.get(key, ()) if k in ("tasks", "first")]
    ks = [k for k in KPIS.get(key, ()) if k in mine]
    if key == "insights":
        t = db.get_setting(con, "process")["targets"]
        ks = [k for k in mine if process.missed(con, k, process.value(con, k, f.a, f.b))][:3] or [k for k in t if k in mine][:3]
    out = []
    for k in ks[:MOST["kpis"]]:
        v = process.value(con, k, f.a, f.b)
        was = process.value(con, k, *_before(f))
        out.append({"key": k, "name": process.KPI[k][1], "text": v["text"], "was": was["text"], "how": process.KPI[k][4], "url": process.KPI[k][6] if menu.may(user, process.KPI[k][6]) else "", "bad": process.missed(con, k, v), "few": v["few"] or v["value"] is None})
    return {"steps": [{"name": n, "n": c, "value": v if money and v else None, "url": u} for n, c, v, u in steps[:MOST["steps"]]], "need": need[:MOST["need"]], "more": max(0, len(need) - MOST["need"]), "kpis": out, "new": [(n, u) for n, u, r in new if can(user, r)]}


def _before(f):
    """The period before the one that is shown, of the same length."""
    a, b = date.fromisoformat(f.a), date.fromisoformat(f.b)
    if f.period in ("month", "last"):
        return process.month(1, a)[:2]
    d = b - a + timedelta(days=1)
    return (a - d).isoformat(), (b - d).isoformat()


