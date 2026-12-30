"""My Workspace and Team Tasks: the pages. Rules live in work.py."""
import calendar
import json
import re
from datetime import date, timedelta

from flask import abort, g, render_template, request

from . import db, desk, files, sales, work
from .access import can
from .db import Problem, history
from .pages_work import RIGHTS_FOR, everyone, grid_rows, talk_of, with_work
from .web import act, con, listing, need, rid_of

BACK = {"todo": "To Do", "assigned": "Assigned By Me", "informed": "For Information", "completed": "Completed", "recurring": "Recurring", "templates": "Templates", "kpis": "My KPIs"}
PERIODS = [("7", "Last 7 Days"), ("30", "Last 30 Days"), ("90", "Last 90 Days")]


def tabs(here):
    at = {"recurring": "/workspace/recurring", "templates": "/workspace/templates", "todo": "/workspace"}
    return [(n, at.get(k, f"/workspace?view={k}"), k == here) for k, n in BACK.items()]


def cut(rows, today=None):
    """Rows with a due date, put under the headings people think in: overdue, today, this week, later."""
    t = today or db.today()
    week = (date.fromisoformat(t) + timedelta(days=7)).isoformat()
    parts = [("Overdue", lambda d: d < t), ("Due Today", lambda d: d == t), ("Next 7 Days", lambda d: t < d <= week), ("Later", lambda d: d > week)]
    return [(n, [r for r in sorted(rows, key=lambda r: r["due"]) if ok(r["due"])]) for n, ok in parts]


def own_work(app, user, me):
    """Everything with a date that one person has to do, wherever it was recorded. (rows, decisions, comments)"""
    from core import modules
    c, uid, rows, decide = con(), user["id"], [], []

    def add(due, title, url, kind, sub, status=None):
        rows.append({"due": due[:10], "title": title, "url": url, "kind": kind, "sub": sub, "status": status})
    for w in c.execute(work.LIST + "w.owner_id = ? AND w.status IN ('Assigned', 'In Progress', 'On Hold') ORDER BY w.due LIMIT 300", (uid,)):
        sub = [w["party"], f"Assigned by {w['by_name']}" if w["by_id"] != uid else "", w["ref_name"]]
        add(w["due"], w["title"], f"/workspace/{w['id']}", "Follow-up" if w["kind"] == "Follow-Up" else "Task", ". ".join(x for x in sub if x), ("Assignment", w["status"]))
    for t in c.execute("SELECT t.*, p.title proj FROM tasks t JOIN projects p ON p.id = t.project_id WHERE t.owner_id = ? AND t.status <> 'Done' AND p.status = 'Live' ORDER BY t.finish, t.id LIMIT 300", (uid,)):
        add(t["finish"], t["title"], f"/tasks/{t['id']}", "Project task", t["proj"], ("Task", t["status"]))
    for s in c.execute("SELECT s.*, p.title proj FROM snags s JOIN projects p ON p.id = s.project_id WHERE s.owner_id = ? AND s.status = 'Open' ORDER BY s.due LIMIT 100", (uid,)):
        add(s["due"], s["title"], f"/projects/{s['project_id']}/site#snags", "Snag", s["proj"] + (f", {s['place']}" if s["place"] else ""), ("Snag", s["status"]))
    notes = c.execute("SELECT n.*, u.name who FROM notes n JOIN users u ON u.id = n.user_id WHERE n.for_id = ? AND n.closed_at = '' ORDER BY n.id LIMIT 100", (uid,)).fetchall()
    if can(user, "quotes.view"):
        from core import leads, v4extra                           # a page of the sales modules is not needed to know what waits there
        store = app.config["TRADE"].store()
        for x in store.load_docs("leads", None)[0]:
            if x.get("owner") == user["name"] and x.get("next_date") and x.get("stage") not in leads.CLOSED:
                add(x["next_date"], x.get("next_action") or f"Follow up {x.get('doc_no') or 'lead'}", f"/app/#lead:{x['id']}", "Lead", x.get("company") or "")
        newest = {}
        for q in store.load_all_quotes()[0]:
            k = q.get("base_no") or q.get("id")
            if k not in newest or (q.get("rev") or 0) > (newest[k].get("rev") or 0):
                newest[k] = q
        for q in newest.values():
            if q.get("created_by") == user["name"] and q.get("follow_up") and (q.get("status") or "Draft") in v4extra.OPEN_Q:
                add(q["follow_up"], f"Follow up quotation {q.get('quote_no')}", f"/app/#quote:{q['id']}", "Quotation", (q.get("customer") or {}).get("name") or "")
    if me:
        for w in c.execute(work.LIST + "(w.by_id = ? OR (? AND b.active = 0)) AND w.owner_id <> ? AND (w.status = 'Submitted' OR (w.ask_due <> '' AND w.status IN ('Assigned', 'In Progress', 'On Hold'))) ORDER BY w.id LIMIT 200", (uid, user["role"] in work.CLOSES_ALL, uid)):
            done = w["status"] == "Submitted"
            decide.append({"title": w["title"], "url": f"/workspace/{w['id']}", "what": "Verify completion" if done else "New due date requested", "sub": f"Submitted by {w['owner']}" if done else f"{w['owner']} requests {sales.show_date(w['ask_due'])}"})
        r = app.config["TRADE"].call(g.sess["token"], user, "Apex", "approvals_pending", [])
        for a in (r.get("data") or []) if r["ok"] else []:
            if a.get("can_approve"):
                decide.append({"title": f"{a['doc_no']}, {a['party']}", "url": f"/app/#{a['kind']}:{a['id']}", "what": "Approve document", "sub": "; ".join(a.get("reasons") or [])[:160]})
        for x in desk.needs(c, user):
            if x["title"].startswith("Approve variation order"):
                decide.append({"title": x["title"][8:].capitalize(), "url": x["url"], "what": "Approve document", "sub": x["sub"]})
    on = lambda x: not modules.of_path(x["url"])  # noqa: E731
    return list(filter(on, rows)), list(filter(on, decide)), notes


def add(app):  # noqa: C901 - one flat list of routes
    def note_link(n):
        k, i = n["kind"], n["ref_id"]
        if k in ("site_day", "snag"):
            r = con().execute(f"SELECT project_id FROM {files.KINDS[k]} WHERE id = ?", (i,)).fetchone()  # noqa: S608 - a fixed name
            return f"/projects/{r[0]}/site" if r else "/workspace"
        return {"work": f"/workspace/{i}", "task": f"/tasks/{i}", "project": f"/projects/{i}", "customer_order": f"/projects/{i}/order", "change": f"/extra/{i}", "po": f"/orders/{i}", "vbill": f"/vendor-bills/{i}"}.get(k, "/workspace")

    @app.get("/workspace")
    @need("home")
    def workspace():
        c, view, who = con(), request.args.get("view", "todo"), rid_of(request.args.get("who", ""))
        if view not in BACK or view in ("recurring", "templates"):
            abort(404)
        work.roll(c)
        user = g.user
        if who and view == "todo" and can(g.user, "team.view"):
            user = sales.one(c, "users", who, "user")
        me = user["id"] == g.user["id"]
        base = {"tabs": tabs(view), "view": view, "people": with_work() if can(g.user, "team.view") else [], "who": user, "me": me}
        if view == "todo":
            rows, decide, notes = own_work(app, user, me)
            notes = [n for n in notes if can(g.user, RIGHTS_FOR[n["kind"]][0])]      # a comment is read by those who may open its page
            return render_template("workspace.html", groups=cut(rows), decide=decide, notes=notes, link=note_link, **base)
        if view == "kpis":
            days = _days()
            return render_template("work_kpis.html", k=work.measures(c, int(days), g.user["id"]), days=days, periods=PERIODS, team=False, weeks=[], **base)
        sql = {"assigned": "w.by_id = :me AND w.owner_id <> :me AND w.status IN ('Assigned', 'In Progress', 'On Hold', 'Submitted')",
               "informed": "EXISTS (SELECT 1 FROM work_watch x WHERE x.work_id = w.id AND x.user_id = :me)", "completed": "(w.by_id = :me OR w.owner_id = :me) AND w.status IN ('Completed', 'Cancelled')"}[view]
        rows, pg = listing(work.LIST + sql.replace(":me", "?"), (g.user["id"],) * sql.count(":me"), "w.done_at DESC, w.id DESC" if view == "completed" else "w.status = 'Completed', w.due, w.id")
        return render_template("work_list.html", rows=rows, pg=pg, **base)

    def _days():
        return request.args.get("days") if request.args.get("days") in dict(PERIODS) else "7"

    def _form(v, err=None, **more):
        steps = v.get("checklist") or ""
        kinds, prios = [(k, "Follow-up" if k == "Follow-Up" else k) for k in work.KINDS], [(k, k) for k in work.PRIORITIES]
        return {"v": {**v, "checklist": steps}, "err": err, "people": everyone(), "kinds": kinds, "prios": prios, **more}

    def _typed():
        return {**request.form.to_dict(), "owner_id": request.form.getlist("owner_id"), "watch": request.form.getlist("watch")}

    @app.route("/workspace/new", methods=["GET", "POST"])
    @need("home")
    def work_new():
        err = None
        if request.method == "POST":
            try:
                ids = work.create(con(), g.user, request.form)
                return act(lambda: ids, lambda x: "Task assigned." if len(x) == 1 else f"{len(x)} tasks assigned.", f"/workspace/{ids[0]}" if len(ids) == 1 else "/workspace?view=assigned")
            except Problem as e:
                err = str(e)
        a = request.args
        ref = a.get("ref", "") if work.REF.fullmatch(a.get("ref", "")) else ""
        v = _typed() if err else {"kind": "Follow-Up" if a.get("kind") == "Follow-Up" else "Task", "priority": "Medium", "owner_id": [str(rid_of(a.get("who", "")) or (g.user["id"] if a.get("kind") == "Follow-Up" else ""))], "watch": [], "due": sales_day(),
                                  "ref": ref, "ref_name": a.get("ref_name", "")[:160] if ref else "", "party": a.get("party", "")[:160], "title": ""}
        return render_template("work_form.html", **_form(v, err)), 400 if err else 200

    def sales_day():
        from . import plan
        return plan.on_or_after(date.today() + timedelta(days=1), plan.off_days(con())).isoformat()

    @app.route("/workspace/<int:rid>", methods=["GET", "POST"])
    @need("home")
    def work_one(rid):
        c, err = con(), None
        w = work.get(c, g.user, rid)
        if request.method == "POST":
            try:
                work.save(c, g.user, rid, request.form)
                return act(lambda: None, "Task saved.", f"/workspace/{rid}")
            except Problem as e:
                err = str(e)
        w = work.get(c, g.user, rid)
        names = {u["id"]: u["name"] for u in c.execute("SELECT id, name FROM users")}
        watch = [r[0] for r in c.execute("SELECT user_id FROM work_watch WHERE work_id = ?", (rid,))]
        steps = json.loads(w["checklist"])
        v = {**_typed(), "owner_id": request.form.get("owner_id")} if err else {**dict(w), "checklist": "\n".join(x["t"] for x in steps), "watch": [str(i) for i in watch]}
        return render_template("work_one.html", **_form(v, err, w=w, steps=steps, names=names, watch=watch, mine=w["owner_id"] == g.user["id"], closes=work.may_close(c, g.user, w), talk=talk_of("work", rid), papers=files.of(c, "work", rid).get(rid, []), hist=history(c, "work", rid),
                               ref=_ref(w["ref"]))), 400 if err else 200

    def _ref(r):
        return "" if not r else r if r.startswith("/") else f"/app/#{r}"

    @app.post("/workspace/<int:rid>/move")
    @need("home")
    def work_move(rid):
        said = {"accept": "Task accepted.", "hold": "Task placed on hold.", "submit": "Submitted.", "complete": "Task completed.", "return": "Returned for correction.", "reopen": "Task reopened.", "cancel": "Task cancelled.",
                "ask": "New due date requested.", "agree": "New due date approved.", "decline": "The due date is unchanged."}
        return act(lambda: work.move(con(), g.user, rid, request.form), said.get(request.form.get("to"), "Saved."), f"/workspace/{rid}")

    @app.post("/workspace/<int:rid>/tick")
    @need("home")
    def work_tick(rid):
        return act(lambda: work.tick(con(), g.user, rid, request.form), "Checklist saved.", f"/workspace/{rid}")

    # ---------------- recurring
    @app.get("/workspace/recurring")
    @need("home")
    def work_recurring():
        work.roll(con())
        every = "" if work.sees_all(g.user) else " AND (s.by_id = :me OR s.owner_id = :me)"
        rows = con().execute("SELECT s.*, o.name owner, b.name by_name FROM work_series s JOIN users o ON o.id = s.owner_id JOIN users b ON b.id = s.by_id WHERE 1 = 1" + every + " ORDER BY s.active DESC, s.next_due, s.id LIMIT 300", {"me": g.user["id"]}).fetchall()  # noqa: S608 - one of two fixed conditions
        return render_template("work_recurring.html", rows=rows, tabs=tabs("recurring"), boss=g.user["role"] in work.CLOSES_ALL)

    @app.route("/workspace/recurring/new", methods=["GET", "POST"], defaults={"rid": None})
    @app.route("/workspace/recurring/<int:rid>", methods=["GET", "POST"])
    @need("home")
    def work_series(rid):
        c, err, s = con(), None, None
        if rid:
            s = sales.one(c, "work_series", rid, "recurring task")
            if g.user["id"] not in (s["by_id"], s["owner_id"]) and not work.sees_all(g.user):
                abort(404)
        if request.method == "POST":
            try:
                work.save_series(c, g.user, request.form, rid)
                return act(lambda: None, "Recurring task saved.", "/workspace/recurring")
            except Problem as e:
                err = str(e)
        v = _typed() | {"owner_id": request.form.get("owner_id")} if err else {**dict(s), "checklist": "\n".join(x["t"] for x in json.loads(s["checklist"]))} if s else {"kind": "Task", "priority": "Medium", "every": "Monthly", "owner_id": g.user["id"], "next_due": sales_day(), "lead_days": 0}
        ok = not s or g.user["id"] == s["by_id"] or g.user["role"] in work.CLOSES_ALL
        return render_template("work_series.html", **_form(v, err, s=s, ok=ok, every=work.EVERY, hist=history(c, "series", rid) if rid else [])), 400 if err else 200

    @app.post("/workspace/recurring/<int:rid>/switch")
    @need("home")
    def work_switch(rid):
        return act(lambda: work.switch_series(con(), g.user, rid, request.form.get("rev")), "Saved.", "/workspace/recurring")

    # ---------------- templates
    @app.get("/workspace/templates")
    @need("home")
    def work_templates():
        rows = [{**dict(t), "steps": json.loads(t["steps"])} for t in con().execute("SELECT * FROM work_templates WHERE active = 1 ORDER BY name").fetchall()]
        return render_template("work_templates.html", rows=rows, tabs=tabs("templates"), people=everyone(), day=sales_day())

    @app.route("/workspace/templates/new", methods=["GET", "POST"], defaults={"rid": None})
    @app.route("/workspace/templates/<int:rid>", methods=["GET", "POST"])
    @need("team.view")
    def work_template(rid):
        c, err = con(), None
        t = sales.one(c, "work_templates", rid, "template") if rid else None
        if t and not t["active"]:
            abort(404)
        rows = []
        if request.method == "POST":
            try:
                rows = grid_rows(("title", "days", "owner", "priority"))
                work.save_template(c, g.user, request.form, rows, rid)
                return act(lambda: None, "Template saved.", "/workspace/templates")
            except Problem as e:
                err = str(e)
        elif t:
            rows = json.loads(t["steps"])
        v = request.form if err else t or {}
        return render_template("work_template.html", t=t, v=v, rows=rows or [{}], people=everyone(), prios=[(k, k) for k in work.PRIORITIES], err=err), 400 if err else 200

    @app.post("/workspace/templates/<int:rid>/remove")
    @need("team.view")
    def work_template_remove(rid):
        return act(lambda: work.drop_template(con(), g.user, rid, request.form.get("rev")), "Template removed.", "/workspace/templates")

    @app.post("/workspace/templates/<int:rid>/use")
    @need("home")
    def work_template_use(rid):
        return act(lambda: work.use_template(con(), g.user, rid, request.form), lambda n: f"{n} task{'s' if n > 1 else ''} assigned.", lambda n: "/workspace?view=assigned" if n else "/workspace/templates")

    # ---------------- the whole team
    @app.get("/team")
    @need("team.view")
    def team():
        c, a, view = con(), request.args, request.args.get("view", "list")
        work.roll(c)
        if view not in ("list", "board", "calendar", "kpis"):
            abort(404)
        if view == "kpis":
            days, weeks, t = _days(), [], date.today()
            mon = t - timedelta(days=t.weekday())
            for i in range(7, -1, -1):
                s = mon - timedelta(weeks=i)
                weeks.append((s.isoformat(), c.execute("SELECT COUNT(*) FROM work WHERE status IN ('Submitted', 'Completed') AND submitted_at >= ? AND submitted_at < ?", (s.isoformat(), (s + timedelta(days=7)).isoformat())).fetchone()[0]))
            return render_template("work_kpis.html", k=work.measures(c, int(days)), days=days, periods=PERIODS, team=True, weeks=weeks, view=view)
        who, state, q = rid_of(a.get("who", "")), a.get("state", "open"), a.get("q", "").strip()[:80]
        sql, args = "1 = 1", []
        if who:
            sql, args = sql + " AND w.owner_id = ?", [*args, who]
        if q:
            pat = "%" + re.sub(r"([\\%_])", r"\\\1", q) + "%"
            sql, args = sql + " AND (w.title LIKE ? ESCAPE '\\' OR w.party LIKE ? ESCAPE '\\' OR w.ref_name LIKE ? ESCAPE '\\')", [*args, pat, pat, pat]
        base = {"view": view, "people": with_work(), "who": who, "q": q, "state": state, "statuses": work.OPEN}
        if view == "calendar":
            return _calendar(c, sql, args, a.get("month", ""), base)
        states = {"open": " AND w.status IN ('Assigned', 'In Progress', 'On Hold', 'Submitted')", "late": f" AND w.status IN ('Assigned', 'In Progress', 'On Hold') AND w.due < '{db.today()}'", "submitted": " AND w.status = 'Submitted'",
                  "closed": " AND w.status IN ('Completed', 'Cancelled')", "all": ""}
        if view == "board":
            rows = c.execute(work.LIST + sql + states["open"] + " ORDER BY w.due, w.id LIMIT 300", args).fetchall()
            return render_template("team.html", rows=rows, pg=None, **base)
        rows, pg = listing(work.LIST + sql + states.get(state, states["open"]), args, "w.done_at DESC, w.id DESC" if state == "closed" else "w.due, w.id")
        load = c.execute("SELECT u.id, u.name, COUNT(w.id) n, SUM(w.due < ?) late FROM users u LEFT JOIN work w ON w.owner_id = u.id AND w.status IN ('Assigned', 'In Progress', 'On Hold') WHERE u.active = 1 GROUP BY u.id ORDER BY n DESC, u.name", (db.today(),)).fetchall()
        return render_template("team.html", rows=rows, pg=pg, load=load, **base)

    def _calendar(c, sql, args, month, base):
        m = re.fullmatch(r"(20\d\d)-(0[1-9]|1[0-2])", month)
        y, n = (int(m[1]), int(m[2])) if m else (date.today().year, date.today().month)
        weeks = calendar.Calendar().monthdatescalendar(y, n)
        rows = c.execute(work.LIST + sql + " AND w.status <> 'Cancelled' AND w.due BETWEEN ? AND ? ORDER BY w.due, w.id LIMIT 1000", (*args, weeks[0][0].isoformat(), weeks[-1][-1].isoformat())).fetchall()
        by = {}
        for w in rows:
            by.setdefault(w["due"], []).append(w)
        prev, nxt = date(y, n, 1) - timedelta(days=1), date(y, n, 28) + timedelta(days=4)
        return render_template("team.html", weeks=[[(d.isoformat(), d.day, d.month == n) for d in wk] for wk in weeks], by=by, month=date(y, n, 1).strftime("%B %Y"), prev=prev.strftime("%Y-%m"), nxt=nxt.strftime("%Y-%m"), rows=rows, pg=None, **base)
