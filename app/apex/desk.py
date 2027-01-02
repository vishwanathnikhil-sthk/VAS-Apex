"""Home: what needs this person, where the money is, and how we are doing (E6, P1, P6, P8)."""
import re
from datetime import date, timedelta

from . import bill, books, buy, expense, plan, tax, work
from .access import can
from .db import today
from .rules.pricing import LINES


def _age(iso):
    try:
        return (date.today() - date.fromisoformat(str(iso or "")[:10])).days
    except ValueError:                                           # no date yet
        return 0


def _due(iso):
    """(text, state) for a due date."""
    n = _age(iso)
    if n > 0:
        return f"{n} day{'s' if n > 1 else ''} late", "late", n
    return ("Due today", "due", 0) if n == 0 else (f"Due in {-n} day{'s' if n < -1 else ''}", "due", n)


def _waiting(iso):
    n = _age(iso)
    return ("New today", "due", 0) if n <= 0 else (f"Waiting {n} day{'s' if n > 1 else ''}", "late" if n > 2 else "due", n)


def needs(con, user):
    """One list of what is waiting, longest first. People see their own work; Owner and Admin see everyone's."""
    out, boss = [], user["role"] in ("Owner", "Admin")
    mine = "" if boss else " AND q.owner_id = :me"
    p = {"me": user["id"], "today": today(), "soon": (date.today() + timedelta(days=3)).isoformat(), "idle": (date.today() - timedelta(days=5)).isoformat()}

    def add(age, title, sub, who, value, url, act, desks=()):
        """desks: the desks this belongs on. None named: it is the person's own work, and shows on every desk of theirs."""
        out.append({"desks": desks, "overdue": age[0].endswith(" late"), "age": age[0], "state": age[1], "sort": age[2], "title": title, "sub": sub, "who": who, "value": value, "url": url, "act": act})

    base = "SELECT q.*, c.name AS cust, u.name AS who FROM quotes q JOIN customers c ON c.id = q.customer_id JOIN users u ON u.id = q.owner_id WHERE "
    if can(user, "quotes.approve"):
        for q in con.execute(base + "q.status = 'Waiting For Approval' AND q.owner_id <> :me AND q.submitted_by <> :me "
                             "AND NOT EXISTS (SELECT 1 FROM history h WHERE h.kind = 'quote' AND h.ref_id = q.id AND h.user_id = :me "
                             "AND h.action IN ('Saved', 'Started', 'New version', 'Sent for approval'))", p):
            add(_waiting(q["status_at"]), f"Approve quotation {q['number']}", f"{q['cust']}. {(q['needs'].splitlines() or [''])[0]}", q["who"], q["taxable"], f"/quotes/{q['id']}", "Review")
    if can(user, "quotes.edit"):
        for q in con.execute(base + "q.status = 'Approved'" + mine, p):
            add(_waiting(q["status_at"]), f"Send quotation {q['number']}", f"{q['cust']}, {q['title']}", q["who"], q["taxable"], f"/quotes/{q['id']}", "Open")
        for q in con.execute(base + "q.status = 'Sent' AND q.follow_up <= :soon" + mine, p):
            add(_due(q["follow_up"]), f"Follow up quotation {q['number']}", f"{q['cust']}, {q['title']}", q["who"], q["taxable"], f"/quotes/{q['id']}", "Open")
        for q in con.execute(base + "q.status = 'Draft' AND q.returned > 0 AND q.reason <> ''" + mine, p):
            add(_waiting(q["status_at"]), f"Correct quotation {q['number']}", f"Returned: {q['reason'][:120]}", q["who"], q["taxable"], f"/quotes/{q['id']}", "Correct")
        for q in con.execute(base + "q.status = 'Draft' AND (q.returned = 0 OR q.reason = '') AND q.status_at < :idle" + mine, p):
            add(_waiting(q["status_at"]), f"Finish quotation {q['number']}", f"{q['cust']}, {q['title']}", q["who"], q["taxable"], f"/quotes/{q['id']}", "Open")
        for e in con.execute("SELECT q.*, c.name AS cust, u.name AS who FROM enquiries q JOIN customers c ON c.id = q.customer_id JOIN users u ON u.id = q.owner_id "
                             "WHERE q.status = 'Open' AND q.follow_up <= :soon" + mine, p):
            add(_due(e["follow_up"]), f"Follow up enquiry {e['number']}", f"{e['cust']}, {e['title']}", e["who"], e["value"], f"/enquiries/{e['id']}", "Open")
    boss_p = "" if boss else " AND p.manager_id = :me"
    if can(user, "projects.edit"):
        for r in con.execute("SELECT p.*, c.name AS cust, u.name AS who FROM projects p JOIN customers c ON c.id = p.customer_id JOIN users u ON u.id = p.manager_id "
                             "WHERE p.status = 'Live' AND p.handover <= :soon" + boss_p, p):
            own = r["kind"] == "Internal"
            add(_due(r["handover"]), f"{'Complete' if own else 'Hand over'} {r['title']}", f"Internal project {r['number']}" if own else f"{r['cust']}, project {r['number']}", r["who"], r["value"] or None, f"/projects/{r['id']}", "Open", ("projects", "management") if boss else ("projects",))
        for r in con.execute("SELECT p.*, c.name AS cust, u.name AS who FROM projects p JOIN customers c ON c.id = p.customer_id JOIN users u ON u.id = p.manager_id "
                             "WHERE p.status = 'Live' AND p.kind = 'Awaited' AND p.order_by <> '' AND p.order_by <= :soon" + boss_p, p):
            add(_due(r["order_by"]), f"Obtain the sales order for {r['title']}", f"{r['cust']}, project {r['number']}", r["who"], r["value"] or None, f"/projects/{r['id']}", "Open", ("projects", "management") if boss else ("projects",))
    for when, title, sub, who, wid, act, dated in work.waiting(con, user):
        if act == "Accept" or not dated or when <= p["soon"]:
            add(_due(when) if dated else _waiting(when), title, sub, who, None, f"/workspace/{wid}", act)
    _work(con, user, boss, p, add)
    _money(con, user, p, add)
    _steps(con, user, p, add)
    if can(user, "users.edit"):
        last = con.execute("SELECT MAX(at) FROM history WHERE kind = 'access'").fetchone()[0]
        if _age(last) > 90 or not last and _age(con.execute("SELECT MIN(created_at) FROM users").fetchone()[0]) > 90:
            add(_waiting(last), "Quarterly access review", "Review who can use Apex, and with which role", "Admin", None, "/users", "Review", ("management",))
    if can(user, "system.view"):
        n = con.execute("SELECT COUNT(*) FROM errors WHERE at >= ?", ((date.today() - timedelta(days=7)).isoformat(),)).fetchone()[0]
        if n:
            add(("This week", "due", 0), f"Review {n} error{'s' if n > 1 else ''}", "An error was reported by a user", "Admin", None, "/system", "Open", ("management",))
    out.sort(key=lambda x: -x["sort"])
    return out


def _work(con, user, boss, p, add):
    """Tasks, snags, comments, material and orders."""
    me = user["id"]
    for t in con.execute("SELECT t.*, p.title proj, u.name who FROM tasks t JOIN projects p ON p.id = t.project_id JOIN users u ON u.id = t.owner_id WHERE p.status = 'Live' AND t.status <> 'Done' AND t.owner_id = :me "
                         "AND (t.finish <= :soon OR t.start <= :today) ORDER BY t.finish LIMIT 40", p):
        add(_due(t["finish"]), t["title"], t["proj"] + (f". Delayed: {t['held'][:80]}" if t["held"] else ""), t["who"], None, f"/tasks/{t['id']}", "Update")
    for s in con.execute("SELECT s.*, p.title proj FROM snags s JOIN projects p ON p.id = s.project_id WHERE s.status = 'Open' AND s.owner_id = :me AND p.status <> 'Closed' ORDER BY s.due LIMIT 20", p):
        add(_due(s["due"]), f"Rectify: {s['title'][:80]}", f"{s['proj']}{', ' + s['place'] if s['place'] else ''}", user["name"], None, f"/projects/{s['project_id']}/site#snags", "Open")
    n, first = con.execute("SELECT COUNT(*), MIN(at) FROM notes WHERE for_id = :me AND closed_at = ''", p).fetchone()
    if n:
        add(_waiting(first), f"{n} comment{'s' if n > 1 else ''} for you", "Review, act and mark as completed", user["name"], None, "/workspace", "Read")
    mine = "" if boss else " AND p.manager_id = :me"
    if can(user, "plan.edit"):
        for r in con.execute("SELECT p.*, u.name who FROM projects p JOIN users u ON u.id = p.manager_id WHERE p.status = 'Live'" + mine + " ORDER BY p.handover LIMIT 40", p).fetchall():
            if boss and r["manager_id"] != me:
                n, first = con.execute("SELECT COUNT(*), MIN(finish) FROM tasks WHERE project_id = ? AND status <> 'Done' AND finish < ?", (r["id"], p["today"])).fetchone()
                if n:
                    add(_due(first), f"{n} overdue task{'s' if n > 1 else ''} on {r['title']}", f"Project {r['number']}", r["who"], None, f"/projects/{r['id']}/plan", "Review", ("projects",))
            late = [x for x in buy.needs_of(con, r["id"]) if x["status"] in ("To Order", "Part Ordered") and x["order_by"] <= p["soon"]]
            if late:
                add(_due(late[0]["order_by"]), f"Order {len(late)} material{'s' if len(late) > 1 else ''} for {r['title']}", late[0]["descr"][:90], r["who"], None, f"/projects/{r['id']}/material", "Order", ("projects", "purchase"))
    if can(user, "changes.edit"):
        for c in con.execute("SELECT c.*, p.title proj, u.name who FROM changes c JOIN projects p ON p.id = c.project_id JOIN users u ON u.id = c.owner_id WHERE p.status = 'Live' AND c.status IN ('Waiting For Approval', 'Approved', 'With Customer') ORDER BY c.id LIMIT 60").fetchall():
            wait, own = c["status"] == "Waiting For Approval", c["owner_id"] == me
            if wait and can(user, "changes.approve") and not plan.made_by(con, user, "change", c["id"], "Started", "Saved", "Waiting For Approval"):
                add(_waiting(c["status_at"]), f"Approve variation order {c['number']}", f"{c['proj']}, {c['title']}", c["who"], c["value"], f"/extra/{c['id']}", "Review", ("projects", "management"))
            elif not wait and (own or boss):
                add(_waiting(c["status_at"]), f"{'Submit' if c['status'] == 'Approved' else 'Obtain approval for'} variation order {c['number']}", f"{c['proj']}, {c['title']}", c["who"], c["value"], f"/extra/{c['id']}", "Open", ("projects", "sales"))
    if can(user, "buy.edit"):
        mine = "" if boss else " AND o.owner_id = :me"
        for o in con.execute("SELECT o.*, v.name vend, u.name who FROM pos o JOIN vendors v ON v.id = o.vendor_id JOIN users u ON u.id = o.owner_id WHERE (o.status IN ('Waiting For Approval', 'Approved') OR (o.status IN ('Sent', 'Part Received') AND o.due <= :today))" + mine + " ORDER BY o.due LIMIT 60", p).fetchall():
            if o["status"] == "Waiting For Approval":
                if can(user, "buy.approve") and not plan.made_by(con, user, "po", o["id"], "Started", "Saved", "Sent for approval"):
                    add(_waiting(o["status_at"]), f"Approve order {o['number']}", f"{o['vend']}. {(o['needs_ok'].splitlines() or [''])[0]}", o["who"], o["taxable"], f"/orders/{o['id']}", "Review")
            elif o["status"] == "Approved":
                add(_waiting(o["status_at"]), f"Issue order {o['number']}", o["vend"], o["who"], o["taxable"], f"/orders/{o['id']}", "Open")
            else:
                add(_due(o["due"]), f"Follow up order {o['number']}", o["vend"], o["who"], o["taxable"], f"/orders/{o['id']}", "Open")


def _money(con, user, p, add):
    """Bills, payments and site expenses."""
    if can(user, "expense.approve"):
        top = 0 if user["role"] in expense.SENIOR else expense.limit(con)
        for x in con.execute(expense.FIND + "WHERE x.status = 'Waiting For Approval' AND x.entered_by <> :me AND x.paid_by <> :me AND (:top = 0 OR x.amount < :top) ORDER BY x.id LIMIT 40", {**p, "top": top}):
            add(_waiting(x["status_at"]), f"Approve expense {x['number']}", f"{x['proj']}. {x['note']}"[:120], x["who"], x["amount"], f"/expenses/{x['id']}", "Review")
    if can(user, "pay.edit"):
        for r in con.execute(f"SELECT x.paid_by, u.name who, COUNT(*) n, SUM(x.amount) v, MIN(x.status_at) at FROM expenses x JOIN users u ON u.id = x.paid_by LEFT JOIN moneys m ON m.id = x.money_id AND m.status <> 'Reversed' WHERE {expense.UNPAID} GROUP BY x.paid_by"):  # noqa: S608 - a fixed condition
            add(_waiting(r["at"]), f"Reimburse {r['who']}", f"{r['n']} approved expense{'s' if r['n'] > 1 else ''}", "Accounts", r["v"], "/expenses", "Pay", ("accounts",))
    if can(user, "buy.approve"):
        for b in con.execute("SELECT b.*, v.name vend, u.name who FROM vbills b JOIN vendors v ON v.id = b.vendor_id JOIN users u ON u.id = b.entered_by WHERE b.status = 'Waiting For Approval' AND b.entered_by <> :me ORDER BY b.id LIMIT 40", p):
            add(_waiting(b["status_at"]), f"Approve bill {b['bill_no']}", f"{b['vend']}. {(b['needs_ok'].splitlines() or [''])[0]}", b["who"], b["total"], f"/vendor-bills/{b['id']}", "Review")
        for m in con.execute("SELECT m.*, COALESCE(v.name, m.note) vend, u.name who FROM moneys m LEFT JOIN vendors v ON m.party_kind = 'vendor' AND v.id = m.party_id JOIN users u ON u.id = m.entered_by WHERE m.status = 'Waiting For Approval' AND m.entered_by <> :me ORDER BY m.id LIMIT 40", p):
            add(_waiting(m["status_at"]), f"Approve payment {m['number']}", m["vend"], m["who"], m["amount"], f"/money/{m['id']}", "Review")
    if can(user, "books.edit"):
        n, first = con.execute("SELECT COUNT(*), MIN(v.created_at) FROM vendors v WHERE v.active = 1 AND v.tax_at = '' AND v.id IN (SELECT vendor_id FROM vbills WHERE status = 'Posted')").fetchone()
        if n:
            add(_waiting(first), f"Verify the tax details of {n} vendor{'s' if n > 1 else ''}", "Udyam class, TDS and reverse charge", "Accounts", None, "/accounts/vendors?todo=1", "Check", ("accounts",))
        for r in tax.small_late(con, p["soon"])[:20]:
            add(_due(r["last"]), f"Pay {r['name']} under MSMED Act, bill {r['bill_no']}", "Payment to micro and small enterprises is due within 45 days", "Accounts", r["v"], "/accounts/ages", "Review", ("accounts", "management"))
    if can(user, "bills.edit"):
        for v in con.execute("SELECT v.*, p.title proj, u.name who FROM invoices v JOIN projects p ON p.id = v.project_id JOIN users u ON u.id = v.owner_id WHERE v.status = 'Draft' ORDER BY v.id LIMIT 30"):
            add(_waiting(v["created_at"]), f"Issue {v['kind'].lower()} for {v['proj']}", "Draft, not issued", v["who"], v["taxable"], f"/invoices/{v['id']}", "Check")
    if can(user, "pay.edit"):
        for r in con.execute("SELECT i.id, i.number, i.due, p.title proj, u.name who, SUM(l.amount) v FROM entry_lines l JOIN invoices i ON i.id = l.doc_id JOIN projects p ON p.id = i.project_id JOIN users u ON u.id = p.manager_id WHERE l.doc_kind = 'invoice' AND l.account = 2301 AND i.due < :today "
                             "GROUP BY i.id HAVING SUM(l.amount) > 0 ORDER BY i.due LIMIT 40", p):
            add(_due(r["due"]), f"Collect payment on {r['number']}", r["proj"], r["who"], r["v"], f"/invoices/{r['id']}", "Open")
        for r in con.execute("SELECT b.id, b.bill_no, b.due, v.name vend, SUM(l.amount) v FROM entry_lines l JOIN vbills b ON b.id = l.doc_id JOIN vendors v ON v.id = b.vendor_id WHERE l.doc_kind = 'vbill' AND l.account IN (1301, 1302, 1303, 1304) AND b.due <= :soon GROUP BY b.id HAVING SUM(l.amount) < 0 ORDER BY b.due LIMIT 40", p).fetchall():
            if -r["v"] > bill.waiting_on(con, "vbill", r["id"]):
                add(_due(r["due"]), f"Pay bill {r['bill_no']}", r["vend"], "Accounts", -r["v"], f"/vendor-bills/{r['id']}", "Open")


def _steps(con, user, p, add):
    """What waits in the modules of 2.0: requests, designs, BOQs, margins, vendor prices, vendor checks, and projects below their margin."""
    from . import process, ready, rfq
    me = user["id"]
    if can(user, "request.approve"):
        for r in con.execute("SELECT r.*, j.title proj, u.name who FROM requests r LEFT JOIN projects j ON j.id = r.project_id JOIN users u ON u.id = r.by_id WHERE r.status = 'Waiting For Approval' AND r.by_id <> :me ORDER BY r.id LIMIT 40", p):
            add(_waiting(r["created_at"]), f"Approve the request for {r['note'] or r['proj'] or r['purpose'].lower()}", f"{r['number']}. {r['reason']}"[:160].rstrip(". "), r["who"], None, f"/requests/{r['id']}", "Review")
    if can(user, "boq.freeze"):
        for b in con.execute("SELECT b.*, o.customer, u.name who FROM boqs b JOIN opps o ON o.id = b.opp_id JOIN users u ON u.id = b.by_id WHERE b.status = 'For Review' AND b.by_id <> :me LIMIT 40", p):
            add(_waiting(b["created_at"]), f"Approve the BOQ for {b['customer']}", f"{b['title']}, version {b['version']}", b["who"], None, f"/boqs/{b['id']}", "Review")
    if can(user, "design.approve"):
        for d in con.execute("SELECT x.*, d.opp_id, o.customer, u.name who FROM deliverables x JOIN designs d ON d.id = x.design_id JOIN opps o ON o.id = d.opp_id JOIN users u ON u.id = x.owner_id WHERE x.status = 'For Review' AND x.owner_id <> :me LIMIT 40", p):
            add(_waiting(d["created_at"]), f"Approve {d['name']} for {d['customer']}", d["kind"], d["who"], None, f"/designs/{d['design_id']}", "Review")
    if can(user, "margin.decide"):
        for m in con.execute("SELECT m.*, b.title, o.customer, u.name who FROM margin_calls m JOIN boqs b ON b.id = m.boq_id JOIN opps o ON o.id = b.opp_id JOIN users u ON u.id = m.asked_by WHERE m.status = 'Asked' ORDER BY m.id LIMIT 40"):
            add(_waiting(m["asked_at"]), f"Approve the margin for {m['customer']}", f"{m['title']}, {m['margin']}%", m["who"], m["sell"], f"/pricing/{m['boq_id']}", "Review")
    if can(user, "checks.decide") and (user["role"] in ("Owner", "Admin") or process.owner(con, 11) == me):
        n = con.execute("SELECT COUNT(*), MIN(at), MIN(vendor) FROM vendor_checks WHERE status = 'Asked' AND by_id <> :me", p).fetchone()
        if n[0]:
            add(_waiting(n[1]), f"Approve {n[0]} vendor {'check' if n[0] == 1 else 'checks'}", n[2], "Accounts", None, "/vendor-checks", "Review")
    if user["role"] == "Design Engineer" or can(user, "design.edit") and user["role"] != "Sales":
        for d in con.execute("SELECT x.*, o.customer FROM deliverables x JOIN designs d ON d.id = x.design_id JOIN opps o ON o.id = d.opp_id WHERE x.owner_id = :me AND (x.status IN ('To Do', 'In Progress') AND x.due <= :soon OR x.status = 'Changes Requested') ORDER BY x.due LIMIT 40", p):
            add(_due(d["due"]), f"{'Change' if d['status'] == 'Changes Requested' else 'Prepare'} {d['name']} for {d['customer']}", d["kind"], user["name"], None, f"/designs/{d['design_id']}", "Open", ("design", "projects", "management"))
    if can(user, "opps.edit"):
        mine = "" if user["role"] in ("Owner", "Admin") else " AND o.owner_id = :me"
        for o in con.execute("SELECT o.*, u.name who FROM opps o JOIN users u ON u.id = o.owner_id WHERE o.stage NOT IN ('Won', 'Lost') AND o.next_on <> '' AND o.next_on <= :today" + mine + " ORDER BY o.next_on LIMIT 40", p):  # noqa: S608 - fixed words
            add(_due(o["next_on"]), f"{o['next_what'] or 'Follow up'}: {o['customer']}", o["title"], o["who"], o["value"], f"/opportunities/{o['id']}", "Open", ("sales",))
    if can(user, "rfq.edit") and user["role"] in ("Sales", "Owner", "Admin"):
        end = [k for k in rfq.ending(con) if k["valid_until"] <= p["soon"]]
        if end:
            add(_due(end[0]["valid_until"]), f"Renew {len(end)} vendor {'price' if len(end) == 1 else 'prices'}", "Locked prices that end, or have ended", "Sales", None, "/rfqs/validity", "Open", ("sales",))
    if can(user, "cost.view") and user["role"] in ("Owner", "Admin", "Project Manager"):
        for j in con.execute("SELECT * FROM projects WHERE status = 'Live' AND kind = 'Order'" + ("" if user["role"] in ("Owner", "Admin") else " AND manager_id = :me"), p).fetchall():  # noqa: S608
            low = ready.low(con, j)
            if low:
                add(("Below plan", "due", 0), f"{j['title']} is below its margin", f"{low[0]} points below what was decided", "", low[1], f"/projects/{j['id']}/profit", "Open", ("management", "projects") if user["role"] == "Project Manager" else ("management",))
    if can(user, "ready.view") and can(user, "bills.draft") and user["role"] != "Project Manager":
        for x in ready.board(con)[:40]:
            add(("Ready", "due", x["days"]), f"Bill {x['p']['cust']} for {x['p']['title']}", x["why"], "Accounts", x["ready"], "/ready", "Bill", ("accounts",))


SAME = [  # what is one kind of work: (how its lines begin, one line for several, where its list is)
    (r"Approve ", "{n} approvals wait for you", "apex:/approvals", 2), (r"Collect ", "Collect {n} overdue payments", "apex:/collections", 2), (r"Bill ", "Bill {n} projects that are ready", "apex:/ready", 2), (r"Pay ", "Pay {n} vendor bills", "#rep:payables", 2), (r"Follow up the delivery|Follow up order", "Follow up {n} late deliveries", "apex:/deliveries", 2),
    (r"Receive material", "Receive material from {n} vendors", "", 2), (r"Purchase for ", "Purchase for {n} orders", "apex:/projects", 2), (r"Finish the PO", "Finish {n} draft POs", "pos", 2), (r"Follow up the quotation", "Follow up {n} quotations", "register", 2), (r"\d+ overdue tasks? on ", "Review {all} overdue tasks on {n} projects", "apex:/tasks/all?s=late", 2),
    (r"Order \d+ materials? for ", "Order material for {n} projects", "apex:/projects", 2), (r"(Hand over|Complete) ", "Hand over {n} projects", "apex:/projects", 2), (r".* is below its margin$", "{n} projects are below their margin", "apex:/accounts/projects", 2), (r"Issue the challan", "Issue {n} challans", "dcs", 2), (r"Obtain the signed challan", "Obtain {n} signed challans", "dcs", 2),
    (r"Record the inspection", "Record {n} inspection results", "mirs", 2), (r"Milestone overdue", "{n} milestones are overdue", "projects", 2), (r"Reimburse ", "Reimburse {n} people", "apex:/expenses", 2), (r"Order .*|Issue order|Submit variation|Obtain approval for variation", "{n} orders and variations to issue", "apex:/approvals", 9)]
LINES_SHOWN = 5


def short(tasks):
    """Similar work as one line, late work first, so that a desk can be read at a glance. A line of several opens into its items."""
    left, out = list(tasks), []
    groups = [(re.compile(a), b, c, d, lambda t, a=a: re.match(a, t["title"])) for a, b, c, d in SAME]
    groups.append((None, "{n} of your tasks are due", "apex:/workspace", 3, lambda t: str(t.get("go") or "").startswith(("apex:/workspace/", "apex:/tasks/", "apex:/projects/")) and t["key"].startswith("ax")))
    for _rx, words, go, least, fits in groups:
        mine = [t for t in left if fits(t)]
        if len(mine) < least:
            continue
        left = [t for t in left if t not in mine]
        rank = {"red": 0, "amber": 1, "blue": 2}
        n_all = sum(int(m[0]) for t in mine if (m := re.match(r"\d+", t["title"])))
        names = [re.sub(r"^(Approve the|Approve|Collect from|Collect payment on|Pay|Follow up the (delivery of|quotation to)|Receive material · |Purchase for|Finish the PO to|\d+ overdue tasks? on|Order \d+ materials? for|Hand over|Complete|Issue the challan for|Obtain the signed challan from|Record the inspection result for|Milestone overdue · |Reimburse|Bill) ?|( is below its margin)$", "", t["title"]) for t in mine]
        out.append({"tone": min((t["tone"] for t in mine), key=lambda x: rank.get(x, 3)), "late": any(t["late"] for t in mine), "title": words.format(n=len(mine), all=n_all), "sub": ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else ""), "amount": f"{sum(float(t['amount'] or 0) for t in mine):.2f}" if any(t["amount"] for t in mine) else "", "go": go or mine[0].get("go") or "", "open": None, "action": "Show", "desks": [], "key": "grp" + words, "items": mine})
    rank = {"red": 0, "amber": 1, "blue": 2}
    return sorted([*out, *left], key=lambda t: (not t["late"], rank.get(t["tone"], 3)))


def projects_desk(con, user):
    """The three measures of the Projects desk, and what falls due in the next seven days. (measures, week)"""
    boss, t, week = user["role"] in ("Owner", "Admin"), today(), (date.today() + timedelta(days=7)).isoformat()
    site = user["role"] == "Site Engineer"
    live = con.execute("SELECT * FROM projects WHERE status = 'Live'" + ("" if boss or site else " AND manager_id = ?") + " ORDER BY handover", () if boss or site else (user["id"],)).fetchall()
    late = sum(1 for p in live if plan.outlook(con, p)["late"])
    ids, own = [p["id"] for p in live], " AND owner_id = ?" if site else ""
    marks, args = ",".join("?" * len(ids)), (*ids, *([user["id"]] if site else []))
    tasks = con.execute(f"SELECT id, title, finish, owner_id FROM tasks WHERE status <> 'Done' AND project_id IN ({marks}){own}", args).fetchall()  # noqa: S608 - only question marks are joined
    snags = con.execute(f"SELECT status, COUNT(*) n FROM snags WHERE project_id IN ({marks}){own} GROUP BY status", args).fetchall()  # noqa: S608 - only question marks are joined
    total, left = sum(r["n"] for r in snags), sum(r["n"] for r in snags if r["status"] == "Open")
    behind = sum(x["finish"] < t for x in tasks)
    rings = [("Projects on schedule", (len(live) - late) / len(live) if live else None, f"{late} of {len(live)} expected late"),
             ("Tasks within date", (len(tasks) - behind) / len(tasks) if tasks else None, f"{behind} of {len(tasks)} open tasks overdue"),
             ("Snags rectified", (total - left) / total if total else None, f"{left} open")]
    due = [(p["handover"], f"{'Complete' if p['kind'] == 'Internal' else 'Hand over'} {p['title']}", p["number"], f"/projects/{p['id']}") for p in live if t <= p["handover"] <= week]
    due += [(x["finish"], x["title"], "Project task", f"/tasks/{x['id']}") for x in tasks if x["owner_id"] == user["id"] and t <= x["finish"] <= week]
    return rings, sorted(due)[:8]


def strip(con):
    """Financial position, for those who look after it."""
    rec = con.execute("SELECT COALESCE(SUM(l.amount), 0), COALESCE(SUM(CASE WHEN i.due < ? THEN l.amount ELSE 0 END), 0) FROM entry_lines l LEFT JOIN invoices i ON l.doc_kind = 'invoice' AND i.id = l.doc_id WHERE l.account = ?", (today(), books.CUSTOMERS)).fetchone()
    pay = con.execute("SELECT COALESCE(-SUM(l.amount), 0) FROM entry_lines l WHERE l.account IN (1301, 1302, 1303, 1304)").fetchone()[0]
    to_bill = 0
    for p in con.execute("SELECT id FROM projects WHERE status IN ('Live', 'Handed Over')").fetchall():
        to_bill += sum(max(0, plan.worth(o, o["done"]) - plan.worth(o, o["billed"])) for o in plan.order_lines(con, p["id"]))
    return [("Bank and cash", books.cash_now(con), "/cash"), ("Trade receivables", rec[0], "/accounts/ages"), ("Of which overdue", rec[1], "/invoices"), ("Trade payables", pay, "/vendor-bills"), ("Unbilled revenue", to_bill, "/invoices")]


def by_line(con, user):
    """What is active on each service line now: live projects, vendor orders, money to pay and to bill, and this year's result. Each part only for those who may see it."""
    out = {k: {"projects": [r[0] for r in con.execute("SELECT DISTINCT p.id FROM projects p JOIN order_lines o ON o.project_id = p.id WHERE p.status = 'Live' AND o.line = ? ORDER BY p.handover, p.id", (k,))]} for k in LINES}
    for r in con.execute("SELECT id, lines FROM projects WHERE status = 'Live' AND kind <> 'Order' ORDER BY handover, id"):      # started without an order: its service lines are its own
        for k in r["lines"].split(","):
            if k in out:
                out[k]["projects"].append(r["id"])
    if can(user, "buy.view"):
        owe = dict(con.execute("SELECT line, -SUM(amount) FROM entry_lines WHERE account IN (1301, 1302, 1303, 1304) GROUP BY line").fetchall())
        pos = dict(con.execute("SELECT l.line, COUNT(DISTINCT o.id) FROM pos o JOIN po_lines l ON l.po_id = o.id WHERE o.status IN ('Approved', 'Sent', 'Part Received') GROUP BY l.line").fetchall())
        for k in LINES:
            out[k] |= {"pay": max(0, owe.get(k, 0)), "pos": pos.get(k, 0)}
    if can(user, "books.view"):
        rows = {r["name"]: r["by"] for r in books.results(con, books.year_start(today()), today())}
        for k in LINES:
            out[k] |= {"revenue": rows["Revenue"][k], "margin": rows["Gross margin"][k], "unbilled": 0}
        for p in con.execute("SELECT id FROM projects WHERE status IN ('Live', 'Handed Over')").fetchall():
            for o in plan.order_lines(con, p["id"]):
                if o["line"] in out:
                    out[o["line"]]["unbilled"] += max(0, plan.worth(o, o["done"]) - plan.worth(o, o["billed"]))
    return out


STAGES = [("Enquiries", "Open enquiries, estimated value"), ("In preparation", "Drafts and those pending approval"),
          ("With customer", "Approved or sent"), ("Orders", "Active projects, value excluding GST"), ("Receivable", "Billed and outstanding, including GST and retention")]


def money(con):
    """Value excluding GST at each step, by service line, in paise. Quotations and projects are split by their own lines."""
    t = {k: [0] * 5 for k in LINES}
    n = {k: [0] * 5 for k in LINES}
    hold: dict = {}
    for r in con.execute("SELECT line, SUM(value) v, COUNT(*) n FROM enquiries WHERE status = 'Open' GROUP BY line"):
        t[r["line"]][0], n[r["line"]][0] = r["v"], r["n"]
    where = {1: ("Draft", "Waiting For Approval"), 2: ("Approved", "Sent"), 3: ("Won",)}
    # the exact split of each quotation: line amounts in whole paise, less its discount; the last line takes the rounding
    # CROSS JOIN: SQLite starts from the quotations that count, not from every line of every quotation
    for q in con.execute("SELECT q.id, q.status, q.taxable, l.line, SUM(ROUND(CAST(l.qty AS REAL) * CAST(l.rate AS REAL) * 100)) amt FROM quotes q "
                         "CROSS JOIN quote_lines l ON l.quote_id = q.id AND l.kind = 'item' WHERE (q.status IN ('Draft','Waiting For Approval','Approved','Sent') OR EXISTS (SELECT 1 FROM projects p WHERE p.quote_id = q.id AND p.status = 'Live' AND p.ext = '')) "
                         "GROUP BY q.id, l.line ORDER BY q.id, amt").fetchall():
        step = next((k for k, v in where.items() if q["status"] in v), None)
        if step is None or q["line"] not in LINES:
            continue
        n[q["line"]][step] += 1
        hold.setdefault(q["id"], [step, q["taxable"], []])[2].append((q["line"], q["amt"] or 0))
    for step, taxable, parts in hold.values():
        whole, left = sum(a for _, a in parts), taxable
        for i, (ln, a) in enumerate(parts):
            share = left if i == len(parts) - 1 else (round(taxable * a / whole) if whole else 0)
            left -= share
            t[ln][step] += share
    # the order as it stands now: its own lines, which follow every amendment and all variation order
    for o in con.execute("SELECT o.*, p.ext pext FROM order_lines o JOIN projects p ON p.id = o.project_id WHERE p.status = 'Live' AND (o.change_id IS NOT NULL OR p.ext <> '')"):
        t[o["line"]][3] += plan.worth(o, o["qty"])
    for r in con.execute("SELECT o.line, COUNT(DISTINCT p.id) n FROM order_lines o JOIN projects p ON p.id = o.project_id WHERE p.status = 'Live' AND p.ext <> '' GROUP BY o.line"):
        n[r["line"]][3] += r["n"]
    for r in con.execute("SELECT line, SUM(v) v, SUM(v > 0) n FROM (SELECT line, SUM(amount) v FROM entry_lines WHERE account IN (2301, 2302) AND line IN ('in', 'it', 're', 'co') GROUP BY line, CASE WHEN doc_kind IN ('invoice', 'retention') THEN 'invoice' ELSE doc_kind END, doc_id) GROUP BY line"):
        t[r["line"]][4], n[r["line"]][4] = max(0, r["v"]), r["n"] if r["v"] > 0 else 0
    return [{"line": k, "name": LINES[k], "values": t[k], "counts": n[k]} for k in LINES]


def measures(con):
    since = (date.today() - timedelta(days=90)).isoformat()
    won, lost = (con.execute("SELECT COUNT(*) FROM quotes WHERE status = ? AND status_at >= ?", (s, since)).fetchone()[0] for s in ("Won", "Lost"))
    sent = con.execute("SELECT AVG(julianday(h.at) - julianday(q.created_at)) FROM quotes q JOIN history h ON h.kind = 'quote' AND h.ref_id = q.id "
                       "AND h.action = 'Sent to customer' WHERE h.at >= ?", (since,)).fetchone()[0]
    tot, back = con.execute("SELECT COUNT(*), SUM(returned > 0) FROM quotes WHERE submitted_by IS NOT NULL AND created_at >= ?", (since,)).fetchone()
    return [("Quotations won", f"{round(won * 100 / (won + lost))}%" if won + lost else "No data", f"{won} won, {lost} lost"),
            ("Average quotation turnaround (days)", f"{sent:.1f}" if sent is not None else "No data", "From preparation to submission"),
            ("First-time approval rate", f"{round((tot - (back or 0)) * 100 / tot)}%" if tot else "No data", "Approved without correction")]
