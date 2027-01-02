"""Pages for projects, tasks, site, variation order, purchase and vendor bills. Rules live in plan.py, buy.py and files.py."""
import json
from datetime import date

from flask import Response, abort, flash, g, redirect, render_template, request, url_for

from . import bill, books, buy, db, desk, files, plan, printing, sales, starts, subcon, work
from .access import can
from .db import Problem
from .gantt import chart
from .plan import D
from .rules.calc import D0, to_dec
from .rules.pricing import LINES
from .sales import show_date
from .web import _customers, _staff, act, con, like, listing, need, rid_of, rupees
from .words import official


# who may open the page of a record, and who may add a file to it
RIGHTS_FOR = {"work": ("home", "home"), "task": ("plan.view", "site.edit"), "site_day": ("plan.view", "site.edit"), "snag": ("plan.view", "site.edit"), "project": ("projects.view", "projects.edit"), "customer_order": ("money.view", "projects.edit"), "change": ("changes.view", "changes.edit"), "po": ("buy.view", "buy.edit"), "vbill": ("buy.view", "vbills.edit"), "expense": ("expense.view", "expense.add"), "money": ("books.view", "pay.edit"), "opp": ("opps.view", "opps.view"), "design": ("design.view", "design.edit"), "deliverable": ("design.view", "design.edit"), "boq": ("design.view", "design.edit"), "offer": ("rfq.view", "rfq.edit"),
              "handover": ("projects.view", "site.edit"), "test": ("projects.view", "site.edit"), "recovery": ("recover.edit", "recover.edit")}


def grid_rows(names, f=None):
    """Rows typed in a form: one dict for each, from inputs that share a name."""
    f = f or request.form
    cols = [f.getlist(n) for n in names]
    n = max((len(c) for c in cols), default=0)
    if n > 1000:
        raise Problem("That is too many rows for one form.")
    if any(len(c) not in (0, n) for c in cols):
        raise Problem("The rows could not be read. Reload the page and try again.")
    return [{k: c[i] if c else "" for k, c in zip(names, cols, strict=True)} for i in range(n)]


def talk_of(kind, rid):
    return con().execute("SELECT n.*, u.name who, t.name to_name FROM notes n JOIN users u ON u.id = n.user_id LEFT JOIN users t ON t.id = n.for_id WHERE n.kind = ? AND n.ref_id = ? ORDER BY n.id", (kind, rid)).fetchall()


def everyone():
    return con().execute("SELECT id, name FROM users WHERE active = 1 ORDER BY name").fetchall()


def with_work():
    """Everyone active, and anyone switched off who still has open work to hand over."""
    return con().execute("SELECT id, name || CASE active WHEN 1 THEN '' ELSE ' (inactive)' END name FROM users u WHERE active = 1 OR EXISTS (SELECT 1 FROM tasks t JOIN projects p ON p.id = t.project_id WHERE t.owner_id = u.id AND t.status <> 'Done' AND p.status = 'Live') "
                         "OR EXISTS (SELECT 1 FROM snags s WHERE s.owner_id = u.id AND s.status = 'Open') "
                         "OR EXISTS (SELECT 1 FROM work w WHERE w.owner_id = u.id AND w.status IN ('Assigned', 'In Progress', 'On Hold')) ORDER BY name").fetchall()


def project_tabs(p, here):
    u, base = g.user, f"/projects/{p['id']}"
    rows = [("Overview", base, "home", "projects.view"), ("Plan", f"{base}/plan", "plan", "plan.view"), ("Line Status", f"{base}/lines", "lines", "plan.view"), ("Progress", f"{base}/progress", "progress", "plan.view"), ("To Buy", f"{base}/buy", "buy", "plan.view"), ("Material", f"{base}/material", "material", "plan.view"), ("Subcontractors", f"{base}/subcontractors", "subcon", "buy.view"),
            ("Site", f"{base}/site", "site", "plan.view"), ("Attendance", f"{base}/attendance", "people", "plan.view"), ("Records", f"{base}/papers", "papers", "projects.view"), ("Variation Orders", f"{base}/extra", "extra", "changes.view"), ("Expenses", f"{base}/expenses", "expenses", "expense.view"), ("Financials", f"{base}/money", "money", "bills.view"), ("Order", f"{base}/order", "order", "projects.view")]
    none = () if p["kind"] == "Order" else ("lines", "buy", "progress", "extra", "order")      # these are counted against the items of a sales order
    return [(n, url, k == here) for n, url, k, right in rows if can(u, right) and k not in none]


def the_project(rid):
    p = sales.one(con(), "projects", rid, "project")
    return p, con().execute("SELECT name FROM customers WHERE id = ?", (p["customer_id"],)).fetchone()[0]


def live_projects(also=None, ended=True):
    st = ("Live", "Handed Over") if ended else ("Live", "Live")
    return [(r["id"], f"{r['title']} ({r['number']})") for r in con().execute("SELECT id, title, number FROM projects WHERE status IN (?, ?) OR id = ? ORDER BY title", (*st, also or 0))]


def late_pill(n):
    return {"pill": f"{n} day{'s' if n > 1 else ''} late", "cls": "late"} if n > 0 else {"pill": "On time", "cls": "done"}


def add(app):  # noqa: C901 - one flat list of routes
    # ---------------- projects
    @app.get("/projects")
    @need("projects.view")
    def projects():
        q, s, t = request.args.get("q", ""), request.args.get("status", "Live"), request.args.get("type", "")
        t = t if t in starts.TYPES else ""
        rows, pg = listing("SELECT p.*, c.name cust, u.name who FROM projects p JOIN customers c ON c.id = p.customer_id JOIN users u ON u.id = p.manager_id "
                           "WHERE (? = 'All' OR p.status = ?) AND (? = '' OR (p.kind = ? AND p.status <> 'Direct')) AND (p.number LIKE ? ESCAPE '\\' OR p.title LIKE ? ESCAPE '\\' OR c.name LIKE ? ESCAPE '\\')", (s, s, t, t, like(q), like(q), like(q)), "p.handover, p.id")
        money, out = can(g.user, "money.view"), []
        for p in rows:
            o = plan.outlook(con(), p)
            likely = {"t": show_date(o["finish"].isoformat()), "sub": o["why"] and f"Due to {o['why']}"} if o["finish"] and p["status"] == "Live" else ""
            out.append({"cells": [{"t": p["title"], "url": url_for("project", rid=p["id"]), "sub": p["number"] + ("" if p["kind"] == "Internal" else f", {p['cust']}") + (f". {starts.TYPES[p['kind']]}" if p["status"] != "Direct" else "")}, {"bar": o["done"], "t": f"{o['done']}% of the plan", "kind": "ok" if o["done"] == 100 else "fg"}, p["who"],
                                  show_date(p["handover"]), likely, late_pill(o["late"]) if p["status"] == "Live" and o["finish"] else {"pill": p["status"]}] + (["" if p["kind"] == "Internal" else {"t": rupees(p["value"] + p["extra_value"]), "sub": "Estimated" if p["kind"] == "Awaited" else ""}] if money else [])})
        cols = [("Project", "roomy"), ("Progress", ""), ("Manager", ""), ("Baseline", "nowrap"), ("Expected", "nowrap"), ("", "")] + ([("Order value", "num")] if money else [])
        return render_template("projects.html", cols=cols, rows=out, pg=pg, q=q, s=s, t=t, types=starts.TYPES)

    @app.route("/projects/new", methods=["GET", "POST"])
    @need("projects.edit")
    def project_new():
        """Internal work, or work that starts before the customer's order. A project against an order is created by the order."""
        err = None
        if request.method == "POST":
            try:
                rid = starts.create(con(), g.user, request.form)
                flash("Project created with its first plan. Revise the dates and assign the tasks.", "ok")
                return redirect(url_for("project", rid=rid))
            except Problem as e:
                err = str(e)
        v = request.form if err else {"kind": request.args.get("type") or "", "start": db.today(), "manager_id": g.user["id"], "line": starts.CO}
        return render_template("project_new.html", v=v, err=err, picked=request.form.getlist("lines"), customers=[(c["id"], c["name"]) for c in _customers()], managers=_staff("Project Manager", "Owner", "Admin"), heads=_heads()), 400 if err else 200

    def _heads():
        by = {}
        for a in starts.heads(con()):
            by.setdefault(a["grp"] if a["code"] >= 3000 else "Company assets", []).append((a["code"], a["name"]))
        return list(by.items())

    @app.route("/projects/<int:rid>", methods=["GET", "POST"])
    @need("projects.view")
    def project(rid):
        p, cust = the_project(rid)
        err = None
        if request.method == "POST":
            if not can(g.user, "projects.edit"):
                abort(403)
            try:
                (sales.save_project if p["kind"] == "Order" else starts.save)(con(), g.user, rid, request.form)
                flash("Project saved.", "ok")
                return redirect(url_for("project", rid=rid))
            except Problem as e:
                err = str(e)
        o = plan.outlook(con(), p)
        c = con()
        todo = _attention(c, p, o)
        nxt = [t for t in o["tasks"] if t["t"]["status"] != "Done"][:6]
        mgr = c.execute("SELECT name FROM users WHERE id = ?", (p["manager_id"],)).fetchone()["name"]
        own, waits = p["kind"] == "Internal", p["kind"] == "Awaited"
        stop = plan.before_handover(c, p) + (plan.before_close(c, p) if own else []) if p["status"] == "Live" else plan.before_close(c, p) if p["status"] == "Handed Over" else []
        more = {"heads": _heads(), "head": next((a["name"] for a in starts.heads(c) if a["code"] == p["account"]), ""), "type": starts.TYPES[p["kind"]], "picked": request.form.getlist("lines") if err else p["lines"].split(","),
                "orders": starts.linkable(c, app.config["TRADE"].store(), p) if waits and p["status"] == "Live" and can(g.user, "projects.edit") else []} if own or waits else {}
        return render_template("project.html", subs=subcon.work_orders(c, rid) if can(g.user, "buy.view") else [], x=more, own=own, waits=waits, p=p, cust=cust, tabs=project_tabs(p, "home"), o=o, todo=todo, nxt=nxt, mgr=mgr, err=err, v=request.form if err else p, managers=_staff("Project Manager", "Owner", "Admin"), stop=stop,
                               m_=plan.money_of(c, p) if can(g.user, "money.view") else None, hist=db.history(c, "project", rid), papers=files.of(c, "project", rid).get(rid, []), talk=talk_of("project", rid), people=everyone()), 400 if err else 200

    def _attention(c, p, o):
        out, pid = [], p["id"]
        if p["status"] != "Live":
            return out
        if p["kind"] == "Awaited":
            due = p["order_by"]
            out.append(("late" if due and due < db.today() else "due", "The sales order is awaited" + (f", expected by {show_date(due)}" if due else ""), f"/projects/{pid}/sales-order", "Create Sales Order"))
        if not o["tasks"]:
            out.append(("late", "No plan available", f"/projects/{pid}/plan", "Open The Plan"))
        if o["late"]:
            out.append(("late", f"Expected to finish {o['late']} day{'s' if o['late'] > 1 else ''} late" + (f", due to “{o['why']}”" if o["why"] else ""), f"/projects/{pid}/plan?view=gantt", "View Plan"))
        n = sum(1 for t in o["tasks"] if t["t"]["status"] != "Done" and D(t["t"]["finish"]) < date.today())
        if n:
            out.append(("late", f"{n} task{'s are' if n > 1 else ' is'} past the finish date", f"/projects/{pid}/plan", "Open Tasks"))
        n = sum(1 for t in o["tasks"] if t["t"]["status"] == "Held Up")
        if n:
            out.append(("late", f"{n} task{'s are' if n > 1 else ' is'} on hold", f"/projects/{pid}/plan?view=board", "Open Board"))
        ns = buy.needs_of(c, pid)
        n = sum(1 for x in ns if x["late"])
        if n:
            out.append(("late", f"{n} material{'s' if n > 1 else ''} overdue for order or delivery", f"/projects/{pid}/material", "Open Material"))
        n = c.execute("SELECT COUNT(*) FROM snags WHERE project_id = ? AND status = 'Open' AND due < ?", (pid, db.today())).fetchone()[0]
        if n:
            out.append(("late", f"{n} snag{'s are' if n > 1 else ' is'} past the date", f"/projects/{pid}/site", "Open Snags"))
        n = sum(1 for x in subcon.work_orders(c, pid) if x["to_bill"]) if can(g.user, "buy.view") else 0
        if n:
            out.append(("due", f"Measured work of {n} work order{'s' if n > 1 else ''} is not billed by the subcontractor", f"/projects/{pid}/subcontractors", "Open Subcontractors"))
        n = c.execute("SELECT COUNT(*) FROM expenses WHERE project_id = ? AND status = 'Waiting For Approval'", (pid,)).fetchone()[0] if can(g.user, "expense.approve") else 0
        if n:
            out.append(("due", f"{n} expense{'s are' if n > 1 else ' is'} pending approval", f"/projects/{pid}/expenses", "Open Expenses"))
        if can(g.user, "money.view"):
            m = plan.money_of(c, p)
            if m["over"] and can(g.user, "cost.view"):
                out.append(("late", f"Cost is {rupees(m['over'])} over the budget", f"/projects/{pid}/money", "View Cost"))
            if m["to_bill"] and can(g.user, "bills.view"):
                out.append(("due", f"{rupees(m['to_bill'])} of measured work is unbilled", f"/projects/{pid}/money", "Open Bills"))
        return out

    @app.post("/projects/<int:rid>/end")
    @need("projects.edit")
    def project_end(rid):
        return act(lambda: plan.end_project(con(), g.user, rid, request.form), lambda to: f"The project is now {official(to).lower()}.", url_for("project", rid=rid))

    @app.get("/projects/<int:rid>/order")
    @need("projects.view")
    def project_order(rid):
        p, cust = the_project(rid)
        q = sales.one(con(), "quotes", p["quote_id"], "quotation")
        return render_template("project_order.html", p=p, cust=cust, q=q, lines=plan.order_lines(con(), rid), tabs=project_tabs(p, "order"), papers=files.of(con(), "customer_order", rid).get(rid, []) if can(g.user, "money.view") else [])

    # ---------------- plan and tasks
    @app.get("/projects/<int:rid>/plan")
    @need("plan.view")
    def project_plan(rid):
        p, cust = the_project(rid)
        o, view = plan.outlook(con(), p), request.args.get("view", "list")
        view = view if view in ("list", "board", "gantt") else "list"
        c = None
        if view == "gantt" and o["tasks"]:
            rows, last = [], None
            for x in o["tasks"]:
                t = x["t"]
                if t["phase"] != last:
                    rows.append({"name": t["phase"], "stage": True})
                    last = t["phase"]
                rows.append({"id": t["id"], "name": t["title"], "url": f"/tasks/{t['id']}", "start": x["es"], "finish": x["ef"], "base_start": D(t["base_start"]) if t["base_start"] else None, "base_finish": D(t["base_finish"]) if t["base_finish"] else None,
                             "line": t["line"] or "none", "pct": 100 if t["status"] == "Done" else t["done_pct"], "critical": x["critical"], "milestone": t["kind"] == "Milestone", "waits": t["waits"], "late": x["ef"] > D(t["finish"]) and t["status"] != "Done"})
            c = chart(rows, D(p["handover"]))
        return render_template("plan.html", p=p, cust=cust, o=o, view=view, c=c, tabs=project_tabs(p, "plan"), statuses=plan.STATUSES, today_=date.today())

    @app.post("/projects/<int:rid>/plan/start")
    @need("plan.edit")
    def plan_start(rid):
        return act(lambda: plan.start_plan(con(), g.user, rid), lambda n: f"{n} standard tasks added. Revise dates and owners as required.", url_for("project_plan", rid=rid))

    @app.post("/projects/<int:rid>/plan/agree")
    @need("plan.edit")
    def plan_agree(rid):
        return act(lambda: plan.set_baseline(con(), g.user, rid, request.form.get("reason")), "Current dates are now set as the baseline.", url_for("project_plan", rid=rid, view="gantt"))

    def task_page(p, tid):
        t = next((x for x in plan.tasks_of(con(), p["id"]) if x["id"] == tid), None) if tid else None
        err = None
        if request.method == "POST":
            if not can(g.user, "plan.edit"):
                abort(403)
            try:
                new, moved = plan.save_task(con(), g.user, p["id"], request.form, tid)
                flash("Task saved." + (f" {moved} later task{'s' if moved > 1 else ''} revised with it." if moved else ""), "ok")
                return redirect(url_for("task", rid=new))
            except Problem as e:
                err = str(e)
        if err:
            v = {**request.form.to_dict(), "waits": [rid_of(x) for x in request.form.getlist("waits")]}
        elif t:
            v = {**t, "checklist": "\n".join(("[x] " if c["ok"] else "") + c["t"] for c in t["checklist"])}
        else:
            v = {"phase": request.args.get("phase", plan.PHASES[2]), "start": db.today(), "finish": db.today(), "kind": "Task", "waits": [], "owner_id": p["manager_id"]}
        others = [x for x in plan.tasks_of(con(), p["id"]) if x["id"] != tid]
        after = [x for x in others if tid in x["waits"]] if tid else []
        return render_template("task.html", p=p, t=t, v=v, err=err, others=others, after=after, kinds=plan.KINDS, phases=list(dict.fromkeys(plan.PHASES + [x["phase"] for x in others])), statuses=plan.STATUSES, people=everyone(),
                               mine=bool(t) and plan.may_update(g.user, t), papers=files.of(con(), "task", tid).get(tid, []) if t else [], talk=talk_of("task", tid) if t else [], hist=db.history(con(), "task", tid) if t else []), 400 if err else 200

    @app.route("/projects/<int:rid>/tasks/new", methods=["GET", "POST"])
    @need("plan.edit")
    def task_new(rid):
        return task_page(plan.live(con(), rid), None)

    @app.route("/tasks/<int:rid>", methods=["GET", "POST"])
    @need("plan.view")
    def task(rid):
        t = sales.one(con(), "tasks", rid, "task")
        return task_page(sales.one(con(), "projects", t["project_id"], "project"), rid)

    @app.post("/tasks/<int:rid>/progress")
    @need("plan.view")
    def task_progress(rid):
        return act(lambda: plan.update_task(con(), g.user, rid, request.form), lambda s: f"Marked as {s.lower()}.", url_for("task", rid=rid))

    @app.post("/tasks/<int:rid>/remove")
    @need("plan.edit")
    def task_remove(rid):
        return act(lambda: plan.remove_task(con(), g.user, rid, request.form.get("rev")), "Task removed.", lambda pid: url_for("project_plan", rid=pid) if pid else url_for("task", rid=rid))

    @app.get("/my-work")
    @need("home")
    def my_work():
        return redirect(url_for("workspace", **{k: v for k, v in request.args.items() if k == "who"}))

    @app.get("/timeline")
    @need("plan.view")
    def timeline():
        rows, c = [], con()
        for p in c.execute("SELECT p.*, c.name cust FROM projects p JOIN customers c ON c.id = p.customer_id WHERE p.status = 'Live' ORDER BY p.handover, p.id LIMIT 60").fetchall():
            o = plan.outlook(c, p)
            if not o["tasks"]:
                continue
            rows.append({"name": p["title"], "url": f"/projects/{p['id']}/plan?view=gantt", "stage": True, "late": o["late"], "note": f"{o['late']} days late" if o["late"] else ""})
            for k in dict.fromkeys(x["t"]["line"] for x in o["tasks"] if x["t"]["line"]):
                part = [x for x in o["tasks"] if x["t"]["line"] == k]
                size = sum(x["n"] for x in part)
                rows.append({"name": LINES[k], "url": f"/projects/{p['id']}/plan", "start": min(x["es"] for x in part), "finish": max(x["ef"] for x in part), "line": k, "base_start": min(D(x["t"]["base_start"] or x["t"]["start"]) for x in part), "base_finish": max(D(x["t"]["base_finish"] or x["t"]["finish"]) for x in part),
                             "pct": sum(x["n"] * (100 if x["t"]["status"] == "Done" else x["t"]["done_pct"]) for x in part) // size})
            rows.append({"name": "Handover", "url": f"/projects/{p['id']}", "start": o["finish"], "finish": o["finish"], "line": "none", "milestone": True, "critical": bool(o["late"]), "base_start": D(p["handover"]), "base_finish": D(p["handover"])})
        return render_template("timeline.html", c=chart(rows, None), n=sum(1 for r in rows if r.get("stage")), late=sum(1 for r in rows if r.get("late")))

    # ---------------- progress
    @app.route("/projects/<int:rid>/progress", methods=["GET", "POST"])
    @need("plan.view")
    def project_progress(rid):
        p, cust = the_project(rid)
        err = None
        if request.method == "POST":
            if not can(g.user, "site.edit"):
                abort(403)
            try:
                n = plan.measure(con(), g.user, rid, request.form)
                flash(f"{n} measurement{'s' if n > 1 else ''} saved.", "ok")
                return redirect(url_for("project_progress", rid=rid))
            except Problem as e:
                err = str(e)
        typed = dict(zip(request.form.getlist("order_line_id"), zip(request.form.getlist("qty"), request.form.getlist("place"), strict=False), strict=False)) if err else {}
        hist = con().execute("SELECT m.*, o.no, o.descr, o.unit, u.name who FROM measures m JOIN order_lines o ON o.id = m.order_line_id JOIN users u ON u.id = m.user_id WHERE m.project_id = ? ORDER BY m.id DESC LIMIT 60", (rid,)).fetchall()
        return render_template("progress.html", p=p, cust=cust, lines=plan.order_lines(con(), rid), tabs=project_tabs(p, "progress"), err=err, typed=typed, hist=hist, v=request.form), 400 if err else 200

    # ---------------- material and stock
    @app.get("/projects/<int:rid>/material")
    @need("plan.view")
    def project_material(rid):
        p, cust = the_project(rid)
        return render_template("material.html", p=p, cust=cust, needs=buy.needs_of(con(), rid), stock=buy.stock(con(), rid), tabs=project_tabs(p, "material"), units=sales.units(con()), v={"on_site": p["handover"], "lead_days": 14})

    @app.post("/projects/<int:rid>/material/add")
    @need("plan.edit")
    def need_add(rid):
        nid = request.form.get("id")
        return act(lambda: buy.save_need(con(), g.user, rid, request.form, sales.as_id(nid, "Material") if nid else None), "Material saved.", url_for("project_material", rid=rid))

    @app.post("/projects/<int:rid>/material/from-order")
    @need("plan.edit")
    def need_all(rid):
        return act(lambda: buy.needs_from_order(con(), g.user, rid), lambda n: f"{n} material{'s' if n > 1 else ''} added from the order. Correct the vendor's lead time for each.", url_for("project_material", rid=rid))

    @app.post("/needs/<int:rid>/drop")
    @need("plan.edit")
    def need_drop(rid):
        pid = sales.one(con(), "needs", rid, "material")["project_id"]
        return act(lambda: buy.drop_need(con(), g.user, rid, request.form.get("rev")), "Removed from the list.", url_for("project_material", rid=pid))

    @app.post("/projects/<int:rid>/stock")
    @need("site.edit")
    def stock_use(rid):
        return act(lambda: buy.use_stock(con(), g.user, rid, request.form), "Site stock updated.", url_for("project_material", rid=rid))

    # ---------------- site diary and snags
    @app.get("/projects/<int:rid>/site")
    @need("plan.view")
    def project_site(rid):
        p, cust = the_project(rid)
        c = con()
        days = c.execute("SELECT d.*, u.name who FROM site_days d JOIN users u ON u.id = d.user_id WHERE d.project_id = ? ORDER BY d.day DESC, d.id DESC LIMIT 40", (rid,)).fetchall()
        snags = c.execute("SELECT s.*, u.name who, r.name raiser FROM snags s JOIN users u ON u.id = s.owner_id JOIN users r ON r.id = s.raised_by WHERE s.project_id = ? ORDER BY CASE s.status WHEN 'Open' THEN 0 WHEN 'Fixed' THEN 1 ELSE 2 END, s.due, s.id LIMIT 200", (rid,)).fetchall()
        lost = c.execute("SELECT held_by, SUM(CAST(days_lost AS REAL)) n FROM site_days WHERE project_id = ? AND held_by <> '' GROUP BY held_by ORDER BY n DESC", (rid,)).fetchall()
        return render_template("site.html", p=p, cust=cust, days=days, snags=snags, lost=lost, tabs=project_tabs(p, "site"), held=plan.HELD_BY, people=everyone(), dpics=files.of(c, "site_day", *[d["id"] for d in days]), spics=files.of(c, "snag", *[s["id"] for s in snags]))

    @app.post("/projects/<int:rid>/site/day")
    @need("site.edit")
    def site_day(rid):
        return act(lambda: plan.save_day(con(), g.user, rid, request.form), "Daily site report saved. Add photos beside it.", url_for("project_site", rid=rid))

    @app.post("/projects/<int:rid>/snags")
    @need("site.edit")
    def snag_new(rid):
        return act(lambda: plan.add_snag(con(), g.user, rid, request.form), "Snag added.", url_for("project_site", rid=rid) + "#snags")

    @app.post("/snags/<int:rid>/move")
    @need("site.edit")
    def snag_move(rid):
        pid = sales.one(con(), "snags", rid, "snag")["project_id"]
        return act(lambda: plan.move_snag(con(), g.user, rid, request.form), "Snag updated.", url_for("project_site", rid=pid) + "#snags")

    # ---------------- variation order
    @app.get("/projects/<int:rid>/extra")
    @need("changes.view")
    def project_extra(rid):
        p, cust = the_project(rid)
        rows = [{"cells": [{"t": r["title"], "url": url_for("change", rid=r["id"]), "sub": r["number"]}, r["reason"][:120], {"pill": r["status"]}, f"{r['days']} days" if r["days"] else "", rupees(r["value"])]} for r in
                con().execute("SELECT * FROM changes WHERE project_id = ? ORDER BY id DESC", (rid,))]
        return render_template("extra.html", p=p, cust=cust, rows=rows, tabs=project_tabs(p, "extra"))

    def change_page(p, cid):
        c, err = sales.one(con(), "changes", cid, "variation order") if cid else None, None
        names = ("line", "descr", "hsn", "qty", "unit", "cost", "rate", "gst_pct")
        if request.method == "POST":
            if not can(g.user, "changes.edit"):
                abort(403)
            try:
                new = plan.save_change(con(), g.user, p["id"], request.form, grid_rows(names), cid)
                flash("Variation order saved.", "ok")
                return redirect(url_for("change", rid=new))
            except Problem as e:
                err = str(e)
        if err:
            try:
                v, lines = request.form, grid_rows(names)
            except Problem:
                v, lines = request.form, [{}]
        else:
            v, lines = c or {"days": 0}, json.loads(c["lines"]) if c else [{"line": next(iter(plan.line_weights(con(), p["id"])), "in"), "gst_pct": "18"}]
        edit = can(g.user, "changes.edit") and p["status"] == "Live" and (not c or c["status"] == "Draft")
        t = plan._price(con(), json.loads(c["lines"]))[2] if c else None
        mine = bool(c) and plan.made_by(con(), g.user, "change", cid, "Started", "Saved", "Waiting For Approval")
        return render_template("change.html", p=p, c=c, v=v, lines=lines, edit=edit, err=err, t=t, mine=mine, units=sales.units(con()), gst=db.get_setting(con(), "gst_rates"), hist=db.history(con(), "change", cid) if c else [],
                               papers=files.of(con(), "change", cid).get(cid, []) if c else [], min_margin=g.limits["min_margin"]), 400 if err else 200

    @app.route("/projects/<int:rid>/extra/new", methods=["GET", "POST"])
    @need("changes.edit")
    def change_new(rid):
        return change_page(plan.live(con(), rid), None)

    @app.route("/extra/<int:rid>", methods=["GET", "POST"])
    @need("changes.view")
    def change(rid):
        c = sales.one(con(), "changes", rid, "variation order")
        return change_page(sales.one(con(), "projects", c["project_id"], "project"), rid)

    @app.post("/extra/<int:rid>/move")
    @need("changes.edit")
    def change_move(rid):
        def step():
            undo = app.config["TRADE_STEPS"]["extra"](rid, request.form)
            try:
                return plan.move_change(con(), g.user, rid, request.form)
            except Exception:
                if undo:
                    undo()                                       # the order goes back to what it was: both are changed, or neither
                raise
        return act(step, lambda to: "Accepted, and added to the order." if to == "Accepted" else f"Status: {official(to)}.", url_for("change", rid=rid))

    @app.get("/extra/<int:rid>/pdf")
    @need("changes.view")
    def change_pdf(rid):
        c = sales.one(con(), "changes", rid, "variation order")
        p = sales.one(con(), "projects", c["project_id"], "project")
        cust = dict(sales.one(con(), "customers", p["customer_id"], "customer"))
        return pdf(printing.extra_work(c, json.loads(c["lines"]), p, cust, db.get_setting(con(), "company"), sales.tax_mode(con(), cust)), c["number"])

    # ---------------- orders to vendors
    @app.get("/orders")
    @need("orders.view")
    def orders():
        q, s = request.args.get("q", ""), request.args.get("status", "Open")
        openset, money = ("Draft", "Waiting For Approval", "Approved", "Sent", "Part Received"), can(g.user, "buy.view")
        rows, pg = listing("SELECT o.*, v.name vend, p.title proj FROM pos o JOIN vendors v ON v.id = o.vendor_id LEFT JOIN projects p ON p.id = o.project_id WHERE (? = 'All' OR o.status = ? OR (? = 'Open' AND o.status IN (?,?,?,?,?))) "
                           "AND (o.number LIKE ? ESCAPE '\\' OR v.name LIKE ? ESCAPE '\\' OR p.title LIKE ? ESCAPE '\\')", (s, s, s, *openset, like(q), like(q), like(q)), "o.id DESC")
        out = []
        for o in rows:
            late = o["status"] in ("Sent", "Part Received") and o["due"] < db.today()
            out.append({"cells": [{"t": o["number"], "url": url_for("order", rid=o["id"]), "sub": buy.PO_KINDS[o["kind"]]}, o["vend"], o["proj"] or "Office", {"pill": desk._due(o["due"])[0], "cls": "late"} if late else show_date(o["due"]), {"pill": official(o["status"], "Order to vendor"), "cls": o["status"].lower().replace(" ", "-")}] + ([rupees(o["taxable"])] if money else [])})
        cols = [("Order", ""), ("Vendor", ""), ("Project", ""), ("Due", "nowrap"), ("Status", "")] + ([("Excluding GST", "num")] if money else [])
        return render_template("orders.html", rows=out, cols=cols, pg=pg, q=q, s=s, statuses=["Open", *openset, "Received", "Closed", "Cancelled", "All"])

    PO_ROW = ("need_id", "descr", "line", "account", "hsn", "qty", "unit", "rate", "gst_pct")

    def order_page(oid):
        o, err, c = sales.one(con(), "pos", oid, "order") if oid else None, None, con()
        if request.method == "POST":
            if not can(g.user, "buy.edit"):
                abort(403)
            try:
                new = buy.save_po(c, g.user, request.form, grid_rows(PO_ROW), oid)
                flash("Order saved.", "ok")
                return redirect(url_for("order", rid=new))
            except Problem as e:
                err = str(e)
        money = can(g.user, "buy.view")
        if err:
            v = request.form
            try:
                lines = grid_rows(PO_ROW)
            except Problem:
                lines = [{}]
        elif o:
            v, lines = o, buy.po_lines(c, oid)
        else:
            v, lines = _new_order()
        vend = sales.one(c, "vendors", o["vendor_id"], "vendor") if o else None
        got, billed = (buy.got_by_line(c, oid), buy.billed_by_line(c, oid)) if o else ({}, {})
        grns = c.execute("SELECT g.*, u.name who FROM grns g JOIN users u ON u.id = g.user_id WHERE g.po_id = ? ORDER BY g.id DESC", (oid or 0,)).fetchall()
        grn_lines = {}
        for r in c.execute("SELECT x.*, l.descr, l.unit FROM grn_lines x JOIN grns g ON g.id = x.grn_id JOIN po_lines l ON l.id = x.po_line_id WHERE g.po_id = ? ORDER BY x.id", (oid or 0,)):
            grn_lines.setdefault(r["grn_id"], []).append(r)
        proj = c.execute("SELECT id, title FROM projects WHERE id = ?", (o["project_id"] or 0,)).fetchone() if o else None
        return render_template("order.html", o=o, v=v, lines=lines, err=err, edit=can(g.user, "buy.edit") and (not o or o["status"] == "Draft"), money=money, vend=vend, proj=proj, t=buy.po_totals(c, vend, lines) if o and not err else None, got=got, billed=billed, grns=grns, grn_lines=grn_lines,
                               vendors=[(r["id"], f"{r['name']} ({r['kind']})") for r in c.execute("SELECT id, name, kind FROM vendors WHERE active = 1 OR id = ? ORDER BY name", (o["vendor_id"] if o else 0,))], projects=live_projects(o["project_id"] if o else None),
                               accounts=spend_accounts(), units=sales.units(c), gst=db.get_setting(c, "gst_rates"), kinds=buy.PO_KINDS, mine=bool(o) and plan.made_by(c, g.user, "po", oid, "Started", "Saved", "Sent for approval"),
                               bills=c.execute("SELECT * FROM vbills WHERE po_id = ? ORDER BY id", (oid or 0,)).fetchall() if money else [], hist=db.history(c, "po", oid) if o and money else [], papers=files.of(c, "po", oid).get(oid, []) if o and money else [], D0=D0), 400 if err else 200

    def _new_order():
        """Blank, or filled from the material plan of a project."""
        c, pid = con(), request.args.get("project", "")
        v = {"kind": "Work" if request.args.get("kind") == "Work" else "Purchase", "project_id": pid, "vendor_id": request.args.get("vendor", ""), "dated": db.today(), "due": "", "terms": db.get_setting(c, "po_terms"), "retention_pct": "5" if request.args.get("kind") == "Work" else "0", "place": ""}
        lines, want = [], {x for x in request.args.getlist("need") if x.isdigit()}
        if rid_of(pid):
            p = c.execute("SELECT * FROM projects WHERE id = ?", (rid_of(pid),)).fetchone()
            v["place"] = p["site"] if p else ""
            for n in buy.needs_of(c, rid_of(pid)) if want else []:
                left = to_dec(n["qty"]) - n["ordered"]
                if str(n["id"]) in want and left > 0:
                    lines.append({"need_id": n["id"], "descr": n["descr"], "line": n["line"], "account": buy.COST[n["line"]], "hsn": "", "qty": f"{left:f}", "unit": n["unit"], "rate": "", "gst_pct": "18"})
                    v["due"] = min(v["due"] or n["on_site"], n["on_site"])
        if v["due"] < v["dated"]:
            v["due"] = v["dated"]
        return v, lines or [{"gst_pct": "18", "line": "in", "account": 4101 if v["kind"] == "Work" else 4003}]

    @app.route("/orders/new", methods=["GET", "POST"])
    @need("buy.edit")
    def order_new():
        return order_page(None)

    @app.route("/orders/<int:rid>", methods=["GET", "POST"])
    @need("orders.view")
    def order(rid):
        return order_page(rid)

    @app.post("/orders/<int:rid>/move")
    @need("buy.edit")
    def order_move(rid):
        return act(lambda: buy.move_po(con(), g.user, rid, request.form), lambda to: {"Waiting For Approval": "Sent for approval.", "Approved": "Approved. Send it to the vendor.", "Draft": "Returned to draft."}.get(to, f"Status: {official(to)}."), url_for("order", rid=rid))

    @app.post("/orders/<int:rid>/receive")
    @need("buy.receive")
    def order_receive(rid):
        def step():
            rows = grid_rows(("po_line_id", "qty", "rejected"))
            if sales.one(con(), "pos", rid, "order")["ext"]:
                return app.config["TRADE_STEPS"]["receive"](rid, request.form, rows)
            return buy.receive(con(), g.user, rid, request.form, rows)
        return act(step, lambda st: "Receipt saved." + (" The order is complete." if st == "Received" else ""), url_for("order", rid=rid))

    @app.get("/orders/<int:rid>/pdf")
    @need("buy.view")
    def order_pdf(rid):
        o, c = sales.one(con(), "pos", rid, "order"), con()
        v, lines = sales.one(c, "vendors", o["vendor_id"], "vendor"), buy.po_lines(c, rid)
        p = c.execute("SELECT * FROM projects WHERE id = ?", (o["project_id"] or 0,)).fetchone()
        return pdf(printing.vendor_order(o, lines, buy.po_totals(c, v, lines), v, p, db.get_setting(c, "company")), o["number"])

    # ---------------- vendors
    @app.get("/vendors")
    @need("buy.view")
    def vendors():
        q, off = request.args.get("q", ""), request.args.get("off") == "1"
        rows, pg = listing("SELECT v.*, (SELECT -COALESCE(SUM(amount), 0) FROM entry_lines WHERE party_kind = 'vendor' AND party_id = v.id AND account IN (1301, 1302, 1303, 1304)) due FROM vendors v WHERE active = ? AND (name LIKE ? ESCAPE '\\' OR gstin LIKE ? ESCAPE '\\')", (0 if off else 1, like(q), like(q)), "name")
        out = [{"cells": [{"t": v["name"], "url": url_for("vendor", rid=v["id"]), "sub": v["gstin"]}, v["kind"], v["msme"] or "", v["contact"], v["phone"], rupees(v["due"]) if v["due"] else ""]} for v in rows]
        return render_template("vendors.html", rows=out, cols=[("Vendor", ""), ("Kind", ""), ("Udyam", ""), ("Contact", ""), ("Phone", "nowrap"), ("Balance payable", "num")], pg=pg, q=q, off=off)

    def vendor_page(vid):
        v0, err = sales.one(con(), "vendors", vid, "vendor") if vid else None, None
        if request.method == "POST":
            if not can(g.user, "vendors.edit"):
                abort(403)
            try:
                new = buy.save_vendor(con(), g.user, request.form, vid)
                flash("Vendor saved.", "ok")
                return redirect(url_for("vendor", rid=new))
            except Problem as e:
                err = str(e)
        c = con()
        ords = c.execute("SELECT * FROM pos WHERE vendor_id = ? ORDER BY id DESC LIMIT 20", (vid or 0,)).fetchall()
        bills = c.execute("SELECT * FROM vbills WHERE vendor_id = ? ORDER BY id DESC LIMIT 20", (vid or 0,)).fetchall()
        return render_template("vendor.html", advance=bill.advance_left(c, "Payment", vid) if vid else 0, modes=bill.MODES, accts=[(a, books.one_account(c, a)["name"]) for a in bill.ACCOUNTS], x=v0, v=request.form if err else v0 or {"pay_days": 30, "kind": "Vendor", "state_code": "36"}, err=err, kinds=buy.VENDOR_KINDS, msme=buy.MSME, tds=list(books.TDS_KINDS), orders=ords, bills=bills, hist=db.history(c, "vendor", vid) if vid else []), 400 if err else 200

    @app.route("/vendors/new", methods=["GET", "POST"])
    @need("vendors.edit")
    def vendor_new():
        return vendor_page(None)

    @app.route("/vendors/<int:rid>", methods=["GET", "POST"])
    @need("buy.view")
    def vendor(rid):
        return vendor_page(rid)

    @app.post("/vendors/<int:rid>/switch")
    @need("vendors.edit")
    def vendor_switch(rid):
        return act(lambda: sales.switch(con(), g.user, "vendors", "vendor", rid, request.form.get("rev")), "Done.", url_for("vendor", rid=rid))

    # ---------------- vendor bills
    @app.get("/vendor-bills")
    @need("buy.view")
    def vbills():
        q, s = request.args.get("q", ""), request.args.get("status", "Outstanding")
        left = "(SELECT -COALESCE(SUM(amount), 0) FROM entry_lines WHERE doc_kind = 'vbill' AND doc_id = b.id AND account IN (1301, 1302, 1303, 1304))"
        rows, pg = listing(f"SELECT b.*, v.name vend, p.title proj, {left} owed FROM vbills b JOIN vendors v ON v.id = b.vendor_id LEFT JOIN projects p ON p.id = b.project_id WHERE (? = 'All' OR b.status = ? OR (? = 'Outstanding' AND b.status = 'Posted' AND {left} > 0) "  # noqa: S608 - fixed text
                           "OR (? = 'ITC Pending' AND b.status = 'Posted' AND b.in_2b = '' AND b.reverse_charge = 0 AND b.cgst + b.igst > 0)) AND (b.bill_no LIKE ? ESCAPE '\\' OR b.number LIKE ? ESCAPE '\\' OR v.name LIKE ? ESCAPE '\\')", (s, s, s, s, like(q), like(q), like(q)), "b.due, b.id")
        out = [{"cells": [{"t": b["bill_no"], "url": url_for("vbill", rid=b["id"]), "sub": b["number"]}, b["vend"], b["proj"] or "Office", show_date(b["bill_date"]), {"pill": desk._due(b["due"])[0], "cls": "late"} if b["owed"] and b["due"] < db.today() else show_date(b["due"]), {"pill": b["status"]}, rupees(b["total"]), rupees(b["owed"]) if b["owed"] else ""]} for b in rows]
        return render_template("vbills.html", rows=out, cols=[("Bill", ""), ("Vendor", ""), ("Project", ""), ("Dated", "nowrap"), ("Due", "nowrap"), ("Status", ""), ("Total", "num"), ("Payable", "num")], pg=pg, q=q, s=s, statuses=["Outstanding", "Waiting For Approval", "ITC Pending", "Posted", "Cancelled", "All"])

    BILL_ROW = ("po_line_id", "descr", "line", "account", "qty", "unit", "rate", "gst_pct")

    @app.route("/vendor-bills/new", methods=["GET", "POST"])
    @need("vbills.edit")
    def vbill_new():
        err, c = None, con()
        if request.method == "POST":
            try:
                bid, why = buy.save_bill(c, g.user, request.form, grid_rows(BILL_ROW))
                flash("Entered. It needs approval: " + "; ".join(why) if why else "Bill entered and posted to the accounts.", "ok")
                return redirect(url_for("vbill", rid=bid))
            except Problem as e:
                err = str(e)
        src = request.form if err else request.args
        po = c.execute("SELECT * FROM pos WHERE id = ?", (rid_of(src.get("po_id")),)).fetchone()
        vid = po["vendor_id"] if po else src.get("vendor_id")
        vend = c.execute("SELECT * FROM vendors WHERE id = ?", (rid_of(vid),)).fetchone()
        if err:
            v = request.form
            try:
                lines = grid_rows(BILL_ROW)
            except Problem:
                lines = [{}]
        else:
            v, lines = {"vendor_id": vend["id"] if vend else "", "po_id": po["id"] if po else "", "project_id": po["project_id"] if po else "", "bill_date": ""}, []
            if po:
                got, billed = buy.got_by_line(c, po["id"]), buy.billed_by_line(c, po["id"])
                for x in buy.po_lines(c, po["id"]):
                    left = got.get(x["id"], D0) - billed.get(x["id"], D0)
                    if left > 0:
                        lines.append({**x, "po_line_id": x["id"], "qty": f"{left:f}"})
                base = sum(sales.paise(to_dec(x["qty"]) * to_dec(x["rate"])) for x in lines)
                if vend["tds_kind"]:
                    v |= {"tds_kind": vend["tds_kind"], "tds": str(books.to_rupee(int(base * to_dec(vend["tds_pct"]) / 100))[1] // 100)}
                if to_dec(po["retention_pct"]):
                    v["retention"] = f"{base * to_dec(po['retention_pct']) / 10000:.2f}"
        nothing = bool(po) and not lines
        if not lines:
            lines = [{"gst_pct": "18", "line": "hq", "account": 5106}] if not po else [{"gst_pct": "18", "line": "in", "account": 4003}]
        can_bill = [(r["id"], f"{r['number']}, {r['name']}") for r in c.execute("SELECT o.id, o.number, v.name FROM pos o JOIN vendors v ON v.id = o.vendor_id WHERE o.status IN ('Sent', 'Part Received', 'Received', 'Closed') ORDER BY o.id DESC LIMIT 300")]
        return render_template("vbill_new.html", nothing=nothing, v=v, lines=lines, err=err, po=po, vend=vend, orders=can_bill, vendors=[(r["id"], r["name"]) for r in c.execute("SELECT id, name FROM vendors WHERE active = 1 ORDER BY name")], projects=live_projects(), accounts=spend_accounts(),
                               gst=db.get_setting(c, "gst_rates"), tds=list(books.TDS_KINDS)), 400 if err else 200

    @app.get("/vendor-bills/<int:rid>")
    @need("buy.view")
    def vbill(rid):
        c = con()
        b = sales.one(c, "vbills", rid, "vendor bill")
        v = sales.one(c, "vendors", b["vendor_id"], "vendor")
        lines = c.execute("SELECT l.*, a.name acct FROM vbill_lines l JOIN accounts a ON a.code = l.account WHERE l.vbill_id = ? ORDER BY l.pos", (rid,)).fetchall()
        left = -sum(books.owed(c, "vbill", rid, books.PAYABLES).values())
        paid = c.execute("SELECT m.*, x.amount part FROM money_for x JOIN moneys m ON m.id = x.money_id WHERE x.doc_kind IN ('vbill', 'vretention') AND x.doc_id = ? ORDER BY m.id", (rid,)).fetchall()
        return render_template("vbill.html", b=b, v=v, lines=lines, left=left, paid=paid, po=c.execute("SELECT id, number FROM pos WHERE id = ?", (b["po_id"] or 0,)).fetchone(), proj=c.execute("SELECT id, title FROM projects WHERE id = ?", (b["project_id"] or 0,)).fetchone(),
                               entries=c.execute("SELECT * FROM entries WHERE (kind IN ('vbill', 'gst_credit') AND ref_id = ?) OR (kind = 'vcredit' AND ref_id IN (SELECT id FROM vcredits WHERE vbill_id = ?)) ORDER BY id", (rid, rid)).fetchall(), credits=buy.credits_of(c, rid, True), hist=db.history(c, "vbill", rid), papers=files.of(c, "vbill", rid).get(rid, []))

    @app.post("/vendor-bills/<int:rid>/decide")
    @need("vbills.edit")
    def vbill_decide(rid):
        return act(lambda: buy.decide_bill(con(), g.user, rid, request.form), lambda to: f"Bill {official(to).lower()}.", url_for("vbill", rid=rid))

    @app.post("/vendor-bills/<int:rid>/credit")
    @need("vbills.edit")
    def vbill_credit(rid):
        return act(lambda: buy.credit_bill(con(), g.user, rid, request.form), "Credit note recorded. The payable is reduced accordingly.", url_for("vbill", rid=rid))

    @app.post("/vendor-credits/<int:rid>/cancel")
    @need("vbills.edit")
    def vcredit_cancel(rid):
        bid = sales.one(con(), "vcredits", rid, "credit note")["vbill_id"]
        return act(lambda: buy.cancel_credit(con(), g.user, rid, request.form), "Credit note cancelled.", url_for("vbill", rid=bid))

    @app.post("/vendor-bills/<int:rid>/in-2b")
    @need("vbills.edit")
    def vbill_2b(rid):
        return act(lambda: buy.seen_in_2b(con(), g.user, rid, request.form), "ITC availed.", url_for("gst") if request.form.get("back") == "gst" else url_for("vbill", rid=rid))

    # ---------------- files and comments, for any record
    def back_to(kind, rid):
        if kind in ("site_day", "snag"):
            r = con().execute(f"SELECT project_id FROM {files.KINDS[kind]} WHERE id = ?", (rid,)).fetchone()  # noqa: S608 - a fixed name
            return url_for("project_site", rid=r[0]) if r else "/"
        up = {"deliverable": ("design_id", "/designs/{}"), "offer": ("rfq_id", "/rfqs/{}"), "handover": ("project_id", "/projects/{}/papers"), "test": ("project_id", "/projects/{}/tests")}.get(kind)
        if up:
            r = con().execute(f"SELECT {up[0]} FROM {files.KINDS[kind]} WHERE id = ?", (rid,)).fetchone()  # noqa: S608 - fixed names
            return up[1].format(r[0]) if r else "/"
        return {"opp": f"/opportunities/{rid}", "design": f"/designs/{rid}", "boq": f"/boqs/{rid}", "recovery": "/subcontracting/recoveries", "work": f"/workspace/{rid}", "task": f"/tasks/{rid}", "project": f"/projects/{rid}", "customer_order": f"/projects/{rid}/order", "change": f"/extra/{rid}", "po": f"/orders/{rid}", "vbill": f"/vendor-bills/{rid}", "expense": f"/expenses/{rid}", "money": f"/money/{rid}"}.get(kind, "/")

    def own_expense(rid):
        x = sales.one(con(), "expenses", rid, "expense")
        return g.user["id"] in (x["paid_by"], x["entered_by"])

    def note_link(n):
        return back_to(n["kind"], n["ref_id"])

    @app.get("/files/<int:rid>")
    @need("home")
    def file(rid):
        f = sales.one(con(), "files", rid, "file")
        if not can(g.user, RIGHTS_FOR[f["kind"]][0]):
            abort(403)
        if f["kind"] == "work":
            work.get(con(), g.user, f["ref_id"])                  # a task is seen only by those it concerns
        if f["kind"] == "expense" and g.user["role"] == "Site Engineer" and not own_expense(f["ref_id"]):
            abort(404)
        path = files.where(app.config["DATA"], f["sha"])
        if not path.exists():
            raise Problem("This file is missing on the Apex PC. Restore it from the second backup folder.")
        show = f["type"] in ("image/jpeg", "application/pdf")
        name = f["name"].encode("ascii", "replace").decode().replace('"', "'").replace("?", "_")
        return Response(path.read_bytes(), mimetype=f["type"], headers={"Content-Disposition": f'{"inline" if show else "attachment"}; filename="{name}"', "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'self'; sandbox"
                                                                        if f["type"] != "application/pdf" else "default-src 'self'; object-src 'self'; style-src 'unsafe-inline'"})

    @app.post("/files/<kind>/<int:rid>")
    @need("home")
    def file_add(kind, rid):
        if kind not in RIGHTS_FOR:
            abort(404)
        if not can(g.user, RIGHTS_FOR[kind][1]) or not can(g.user, RIGHTS_FOR[kind][0]):
            abort(403)
        if kind == "work":
            work.get(con(), g.user, rid)
        if kind == "expense" and g.user["role"] == "Site Engineer" and not own_expense(rid):
            abort(404)
        return act(lambda: files.add(con(), g.user, app.config["DATA"], kind, rid, [(f.filename, f.read()) for f in request.files.getlist("file") if f.filename]), lambda n: f"{n} file{'s' if n > 1 else ''} added.", back_to(kind, rid))

    @app.post("/comments/<kind>/<int:rid>")
    @need("home")
    def comment_add(kind, rid):
        if kind not in RIGHTS_FOR:
            abort(404)
        if not can(g.user, RIGHTS_FOR[kind][0]):
            abort(403)
        sales.one(con(), files.KINDS[kind], rid, "record")
        if kind == "expense" and g.user["role"] == "Site Engineer" and not own_expense(rid):
            abort(404)
        if kind == "work":
            work.get(con(), g.user, rid)
            return act(lambda: work.comment(con(), g.user, rid, request.form), "Comment added.", back_to(kind, rid))
        return act(lambda: plan.comment(con(), g.user, kind, rid, request.form, RIGHTS_FOR[kind][0]), "Comment added.", back_to(kind, rid))

    @app.post("/comments/<int:rid>/close")
    @need("home")
    def comment_close(rid):
        n = sales.one(con(), "notes", rid, "comment")
        return act(lambda: plan.close_comment(con(), g.user, rid), "Marked as completed.", note_link(n))


def spend_accounts():
    """Accounts a purchase can be booked to, grouped as the chart groups them."""
    out = {}
    for a in con().execute("SELECT * FROM accounts WHERE active = 1 AND side = 'Dr' AND (type = 'Expense' OR head IN ('Property, Plant and Equipment', 'Intangible Assets')) AND grp <> 'Tax' AND code NOT IN (4009, 4128, 4129, 5118, 5120, 6101, 6102) ORDER BY code"):
        out.setdefault("Assets for own use" if a["type"] == "Asset" else a["grp"], []).append((a["code"], a["name"]))
    return list(out.items())


def pdf(data, number):
    return Response(data, mimetype="application/pdf", headers={"Content-Disposition": f'inline; filename="{str(number).replace("/", "-")}.pdf"'})


