"""The Overview of every module, the Tasks module, Process KPIs, process owners and clocks, exceptions, and the monthly review."""
import json
import re
from datetime import date, timedelta

from flask import abort, flash, g, make_response, redirect, render_template, request, url_for

from . import db, desk, menu, overview, process, sales
from .access import ROLE_NOTES, can
from .db import Problem
from .pages_team import own_work
from .pages_work import everyone, live_projects, with_work
from .rules.pricing import LINES
from .web import act, con, listing, need, rid_of

NAMES = {k: n for k, n, _ in menu.MODULES}
COOKIE = "apex_ov"
OPEN_W, OPEN_T = "('Assigned', 'In Progress', 'On Hold')", "t.status <> 'Done' AND j.status = 'Live'"


def page_url(u):
    return menu.address((None, u)) if u.startswith("page:") else u


def add(app):  # noqa: C901 - one flat list of routes
    app.jinja_env.filters["page"] = page_url

    def chosen():
        """The filter of this person, as chosen last. It stays while they move between modules."""
        a = request.args
        if a.get("set"):
            return {k: a.get(k, "")[:20] for k in ("period", "who", "line", "project")}
        try:
            v = json.loads(request.cookies.get(COOKIE) or "{}")
            return {k: str(v.get(k) or "")[:20] for k in ("period", "who", "line", "project")} if v.get("u") == g.user["id"] else {}
        except (ValueError, AttributeError):
            return {}

    @app.get("/overview/<key>")
    @need("home")
    def overview_page(key):
        if key not in NAMES or not any(x["key"] == key for x in menu.tree(g.user, "/")):
            abort(404)
        v = chosen()
        f = overview.F(v.get("period", ""), rid_of(v.get("who", "")) or 0, v.get("line", ""), rid_of(v.get("project", "")) or 0)
        uses = {"tasks": "w", "sales": "wl", "pricing": "wl", "projects": "wlp", "purchase": "p", "subcon": "p", "billing": "p"}.get(key, "")
        picks = []
        if "w" in uses and can(g.user, "team.view"):
            picks.append(("who", "Person", "Everyone", [(u["id"], u["name"]) for u in everyone()], f.who))
        if "l" in uses:
            picks.append(("line", "Service line", "All service lines", list(LINES.items()), f.line))
        if "p" in uses:
            picks.append(("project", "Project", "All projects", live_projects(), f.project))
        here = overview.F(f.period, f.who if "w" in uses and can(g.user, "team.view") else 0, f.line if "l" in uses else "", f.project if "p" in uses else 0)
        r = make_response(render_template("overview.html", name=NAMES[key], sub=overview.SUBS[key], o=overview.build(con(), g.user, key, here), f=f, periods=list(f.PERIODS.items()), picks=picks))
        if request.args.get("set"):
            keep = {k: x for k, x in v.items() if x}
            old = {}
            try:
                old = json.loads(request.cookies.get(COOKIE) or "{}")
            except ValueError:
                pass
            shown = {"period", *(p[0] for p in picks)}
            r.set_cookie(COOKIE, json.dumps({**{k: x for k, x in old.items() if k not in shown and k != "u" and isinstance(x, str)}, **keep, "u": g.user["id"]}), samesite="Strict", httponly=True, path="/")
        return r

    # ---------------- tasks
    @app.get("/tasks/all")
    @need("home")
    def tasks_all():
        """Every task in one list: regular work and the tasks of projects."""
        s, t = request.args.get("s", "open"), db.today()
        who = rid_of(request.args.get("who", "")) or None
        if not can(g.user, "team.view"):
            who = g.user["id"]
        week = (date.today() + timedelta(days=7)).isoformat()
        c = {"late": (f"w.status IN {OPEN_W} AND w.due < :t", f"{OPEN_T} AND t.finish < :t"), "today": (f"w.status IN {OPEN_W} AND w.due = :t", f"{OPEN_T} AND t.finish = :t"), "week": (f"w.status IN {OPEN_W} AND w.due > :t AND w.due <= :week", f"{OPEN_T} AND t.finish > :t AND t.finish <= :week"),
             "submitted": ("w.status = 'Submitted'", "0"), "hold": ("w.status = 'On Hold'", f"{OPEN_T} AND t.held <> ''"), "done": ("w.status IN ('Submitted', 'Completed')", "t.status = 'Done'")}.get(s, (f"w.status IN {OPEN_W}", OPEN_T))
        mine = "w.by_id" if s == "submitted" else "w.owner_id"
        sql = (f"SELECT * FROM (SELECT '/workspace/' || w.id url, w.title title, w.ref_name about, u.name who, w.due due, w.status st, 'Assignment' kind, CASE w.kind WHEN 'Follow-Up' THEN 'Follow-up' ELSE 'Task' END type FROM work w JOIN users u ON u.id = w.owner_id WHERE {c[0]} AND (:who IS NULL OR {mine} = :who) "  # noqa: S608 - fixed words
               f"UNION ALL SELECT '/tasks/' || t.id, t.title, j.title, u.name, t.finish, t.status, 'Task', 'Project task' FROM tasks t JOIN projects j ON j.id = t.project_id JOIN users u ON u.id = t.owner_id WHERE {c[1]} AND (:who IS NULL OR t.owner_id = :who))")
        args, out = [], ""
        for part in re.split(r"(:(?:t|week|who)\b)", sql):          # listing() takes question marks
            if part[:1] == ":":
                args.append({":t": t, ":week": week, ":who": who}[part])
                part = "?"
            out += part
        rows, pg = listing(out, args, "due DESC, title" if s == "done" else "due, title")
        cells = [{"cells": [{"t": r["title"], "url": r["url"], "sub": r["about"]}, r["type"], r["who"], {"pill": r["st"]}, {"pill": sales.show_date(r["due"]), "cls": "late"} if r["due"] < t and s != "done" else sales.show_date(r["due"])]} for r in rows]
        base = "/tasks/all?" + (f"who={who}&" if who and can(g.user, "team.view") else "") + "s="
        return render_template("page.html", title="All Tasks", sub="Regular work and project tasks in one list", tabs=[(n, base + k, s == k) for k, n in (("open", "Open"), ("late", "Overdue"), ("today", "Due Today"), ("week", "Next 7 Days"), ("submitted", "Submitted"), ("hold", "On Hold"), ("done", "Completed"))], pg=pg,
                               filters=[{"n": "who", "l": "Person", "b": "Everyone", "o": [(u["id"], u["name"]) for u in with_work()], "v": who or ""}, {"n": "s", "v": s, "t": "hide"}] if can(g.user, "team.view") else None, acts=[{"name": "Assign Task", "url": "/workspace/new", "main": True}],
                               blocks=[{"cols": [("Task", "roomy"), ("Type", ""), ("Person", ""), ("Status", ""), ("Due", "nowrap")], "rows": cells, "empty": ("No tasks here", "")}])

    @app.get("/follow-ups")
    @need("home")
    def follow_ups():
        """Calls and reminders: follow-up tasks, and the next dates on opportunities, bills and vendor POs."""
        c, u, t = con(), g.user, db.today()
        boss, rows = can(u, "team.view"), []
        who = None if boss and request.args.get("s") == "all" else u["id"]
        for w in c.execute("SELECT w.*, u.name who FROM work w JOIN users u ON u.id = w.owner_id WHERE w.kind = 'Follow-Up' AND w.status IN ('Assigned', 'In Progress', 'On Hold') AND (? IS NULL OR w.owner_id = ?)", (who, who)):
            rows.append((w["due"], w["title"], w["party"], f"/workspace/{w['id']}", "Task", w["who"]))
        if can(u, "opps.view"):
            for o in c.execute("SELECT o.*, u.name who FROM opps o JOIN users u ON u.id = o.owner_id WHERE o.stage NOT IN ('Won', 'Lost') AND o.next_on <> '' AND (? IS NULL OR o.owner_id = ?)", (who, who)):
                rows.append((o["next_on"], f"{o['next_what'] or 'Follow up'}: {o['title']}", o["customer"], f"/opportunities/{o['id']}", "Opportunity", o["who"]))
        for k, right, kind, sql in (("bill", "bills.view", "Bill", "SELECT i.number n, c.name p FROM invoices i JOIN projects j ON j.id = i.project_id JOIN customers c ON c.id = j.customer_id WHERE i.id = ?"), ("po", "orders.view", "Vendor PO", "SELECT o.number n, v.name p FROM pos o JOIN vendors v ON v.id = o.vendor_id WHERE o.id = ?")):
            if not can(u, right):
                continue
            last = {}
            for x in c.execute("SELECT c.*, u.name who FROM calls c JOIN users u ON u.id = c.user_id WHERE c.kind = ? ORDER BY c.id", (k,)):
                last[x["ref"]] = x
            for ref, x in last.items():
                d = x["next_on"] or x["promised"]
                r = c.execute(sql, (int(ref),)).fetchone() if d and (who is None or x["user_id"] == who) else None
                if r:
                    rows.append((d, f"{'Payment' if k == 'bill' else 'Delivery'} promised" if d == x["promised"] else "Follow up", f"{r['p']}, {r['n']}", "/collections?s=all" if k == "bill" else "/deliveries", kind, x["who"]))
        rows.sort()
        return render_template("page.html", title="Follow-Ups", sub="Calls and reminders to customers and vendors, by date", acts=[{"name": "New Follow-Up", "url": "/workspace/new?kind=Follow-Up", "main": True}], tabs=[("Mine", "/follow-ups", who is not None), ("Everyone", "/follow-ups?s=all", who is None)] if boss else None,
                               blocks=[{"cols": [("What", "roomy"), ("With", ""), ("About", ""), ("Person", ""), ("Date", "nowrap")], "rows": [{"cells": [{"t": n, "url": url}, p, k, w, {"pill": sales.show_date(d), "cls": "late"} if d < t else {"pill": "Today", "cls": "due"} if d == t else sales.show_date(d)]} for d, n, p, url, k, w in rows[:400]], "empty": ("No follow-ups", "")}])

    @app.get("/approvals")
    @need("home")
    def approvals():
        """Everything that waits for this person's decision, from all modules."""
        rows = [(x["title"], x["what"], x["sub"], x["url"]) for x in own_work(app, g.user, True)[1]]
        have = {r[3] for r in rows}
        for x in desk.needs(con(), g.user):
            if x["act"] in ("Review", "Decide", "Approve") and x["title"].startswith(("Approve", "Decide", "Freeze", "Check")) and x["url"] not in have:
                rows.append((x["title"], x["title"].split(" ")[0], x["sub"], x["url"]))
        return render_template("page.html", title="Approvals", sub="What waits for your decision", blocks=[{"cols": [("Item", "roomy"), ("Decision", ""), ("Details", "roomy")], "rows": [{"cells": [{"t": a, "url": u}, b, d]} for a, b, d, u in rows], "empty": ("Nothing waits for you", "Approvals of documents, requests, designs, margins and payments show here.")}])

    # ---------------- process KPIs
    @app.get("/kpis")
    @need("kpis.view")
    def kpis():
        c, tgt, mine = con(), db.get_setting(con(), "process")["targets"], process.shown_to(g.user)
        now_, was, old = process.month(0), process.month(1), process.month(2)
        names = {u["id"]: u["name"] for u in everyone()}
        out = []
        for p in process.P:
            rows = []
            for k in [k for k in mine if process.KPI[k][0] == p[0]]:
                _, n, _u, _more, how, apqc, url, _f = process.KPI[k]
                v = [process.value(c, k, x[0], x[1]) for x in (now_, was, old)]
                cell = lambda x, k=k: {"pill": x["text"], "cls": "late"} if process.missed(c, k, x) else {"t": x["text"], "sub": f"From {x['n']}" if x["n"] and not x["few"] and k not in process.COUNTS_ALL else ""}  # noqa: E731
                rows.append({"cells": [{"t": n, "url": page_url(url) if menu.may(g.user, url) else "", "sub": how}, *[cell(x) for x in v], process.show(k, tgt[k]) if k in tgt else "", apqc]})
            if rows:
                own = process.owner(c, p[0])
                out.append({"head": f"{p[0]}. {p[1]}", "more": f"Owner: {names.get(own, 'None')}. From “{p[2].lower()}” to “{p[3].lower()}”", "cols": [("KPI", "roomy"), (now_[2], ""), (was[2], ""), (old[2], ""), ("Target", ""), ("APQC", "")], "rows": rows})
        return render_template("page.html", title="Process KPIs", sub="Worked out from the records. They describe the process, and never rank people", note="Fewer than five records say too little, so no figure is judged from them. Set targets after three months, from your own figures." if not tgt else "", acts=[{"name": "Owners, Clocks And Targets", "url": "/process-owners"}] if can(g.user, "process.edit") else [], blocks=out)

    @app.route("/process-owners", methods=["GET", "POST"])
    @need("process.edit")
    def process_owners():
        c, err = con(), None
        if request.method == "POST":
            try:
                process.save(c, g.user, request.form)
                flash("Saved.", "ok")
                return redirect(url_for("process_owners"))
            except Problem as e:
                err = str(e)
        s, f = db.get_setting(c, "process"), request.form
        people = [(u["id"], u["name"]) for u in everyone()]
        fields = [{"n": f"owner{p[0]}", "l": f"{p[0]}. {p[1]}", "t": "opt", "o": people, "v": f.get(f"owner{p[0]}") if err else s["owners"].get(str(p[0])), "b": f"First person with the role {p[4]}"} for p in process.P]
        clocks = [{"n": f"clock_{k}", "l": name, "t": "num", "v": f.get(f"clock_{k}") if err else s["clocks"].get(k, ""), "h": f"Days. Proposed: {d}. Blank: no limit"} for k, _p, name, d in process.CLOCKS]
        target = [{"n": f"target_{k}", "l": process.KPI[k][1], "t": "num", "v": f.get(f"target_{k}") if err else s["targets"].get(k, ""), "h": f"{'At least' if process.KPI[k][3] else 'At most'}, in {process.KPI[k][2]}"} for k in process.KPI]
        return render_template("owners.html", err=err, groups=[("Owners", "One person answers for each process from its first step to its last.", fields), ("Time limits", "When a step waits longer than this, it shows under Needs attention. Dates that a person entered are always followed.", clocks), ("Targets", "Leave these blank for the first three months, then set them from your own figures.", target)],
                               steps=[(k, n, (f.get(f"step_{k}") == "yes") if err else k not in s["steps_off"]) for k, n in process.STEPS]), 400 if err else 200

    # ---------------- exceptions and the monthly review
    @app.get("/exceptions")
    @need("kpis.view")
    def exceptions():
        p = rid_of(request.args.get("p", "")) or 0
        rows, pg = listing("SELECT x.*, u.name who FROM passed x JOIN users u ON u.id = x.user_id WHERE (? = 0 OR x.process = ?)", (p, p), "x.id DESC")
        out = [{"cells": [{"t": r["what"], "url": r["url"], "sub": r["reason"]} if r["url"] else {"t": r["what"], "sub": r["reason"]}, process.NAME[r["process"]], r["who"], sales.show_date(r["at"][:10]), {"acts": [{"name": "New Action", "slim": True, "post": "/review", "hide": {"process": r["process"], "what": r["what"]}, "fields": action_fields(), "done": "Save"}]}]} for r in rows]
        return render_template("page.html", title="Exceptions", sub="Checks that were passed with a right and a reason, and steps that were skipped", pg=pg, filters=[{"n": "p", "l": "Process", "b": "All processes", "o": list(process.NAME.items()), "v": p or ""}], acts=[{"name": "Document Exceptions", "url": page_url("page:#rep:exceptions")}] if can(g.user, "money.view") else [],
                               blocks=[{"cols": [("What", "roomy"), ("Process", ""), ("By", ""), ("Date", "nowrap"), ("", "")], "rows": out, "empty": ("No exceptions", "Nothing was skipped or passed with a reason.")}])

    def action_fields():
        return [{"n": "cause", "l": "Cause", "t": "area", "rows": 2, "max": 300}, {"n": "action", "l": "Action", "t": "area", "rows": 2, "max": 300, "need": True}, {"n": "owner_id", "l": "Owner", "t": "pick", "o": [(u["id"], u["name"]) for u in everyone()], "v": g.user["id"]}, {"n": "due", "l": "Due date", "t": "date", "need": True}]

    @app.route("/review", methods=["GET", "POST"])
    @need("kpis.view")
    def review():
        c = con()
        if request.method == "POST":
            return act(lambda: process.save_action(con(), g.user, request.form), "Action saved.", url_for("review"))
        months = [process.month(i) for i in range(12)]
        m = request.args.get("m") or months[1][0][:7]
        sel = next((x for x in months if x[0].startswith(m)), months[1])
        miss = [(k, process.value(c, k, sel[0], sel[1])) for k in process.shown_to(g.user)]
        bad = [(k, v) for k, v in miss if process.missed(c, k, v)]
        skipped = c.execute("SELECT process, COUNT(*) n FROM passed WHERE substr(at, 1, 10) BETWEEN ? AND ? GROUP BY process ORDER BY n DESC", sel[:2]).fetchall()
        acts = c.execute("SELECT a.*, u.name who FROM actions a JOIN users u ON u.id = a.owner_id WHERE a.status = 'Open' OR a.month = ? ORDER BY a.status = 'Closed', a.due, a.id", (sel[0][:7],)).fetchall()
        t = db.today()
        new = lambda pr, what: {"acts": [{"name": "New Action", "slim": True, "post": "/review", "hide": {"process": pr, "what": what[:300], "month": sel[0][:7]}, "fields": action_fields(), "done": "Save"}]}  # noqa: E731
        rows = [{"cells": [{"t": r["action"], "sub": ". ".join(x for x in (r["what"], f"Cause: {r['cause']}" if r["cause"] else "", f"Result: {r['result']}" if r["result"] else "") if x)}, process.NAME[r["process"]], r["who"], {"pill": sales.show_date(r["due"]), "cls": "late"} if r["due"] < t and r["status"] == "Open" else sales.show_date(r["due"]), {"pill": r["status"], "cls": "done" if r["status"] == "Closed" else ""},
                           {"acts": [{"name": "Close", "slim": True, "post": f"/review/{r['id']}", "hide": {"rev": r["rev"], "status": "Closed"}, "fields": [{"n": "result", "l": "Result", "t": "area", "need": True, "max": 500}], "done": "Save"}]} if r["status"] == "Open" and (g.user["id"] in (r["owner_id"], r["by_id"]) or g.user["role"] in ("Owner", "Admin")) else ""]} for r in acts]
        return render_template("page.html", title="Monthly Review", sub=f"{sel[2]}: what was outside its limit, and what is done about it", filters=[{"n": "m", "l": "Month", "b": "Last month", "o": [(x[0][:7], x[2]) for x in months], "v": sel[0][:7]}], acts=[{"name": "New Action", "main": True, "post": "/review", "hide": {"month": sel[0][:7]}, "done": "Save", "fields": [{"n": "process", "l": "Process", "t": "pick", "o": list(process.NAME.items())}, {"n": "what", "l": "What was seen", "need": True, "max": 300}, *action_fields()]}],
                               blocks=[{"head": "KPIs outside their target", "cols": [("KPI", "roomy"), ("Process", ""), ("Value", ""), ("Target", ""), ("", "")], "rows": [{"cells": [{"t": process.KPI[k][1], "url": page_url(process.KPI[k][6])}, process.NAME[process.KPI[k][0]], {"pill": v["text"], "cls": "late"}, process.show(k, db.get_setting(c, "process")["targets"][k]), new(process.KPI[k][0], f"{process.KPI[k][1]} was {v['text']}")]} for k, v in bad], "empty": ("None", "A KPI shows here when it has a target and misses it.")},
                                       {"head": "Checks passed and steps skipped", "cols": [("Process", "roomy"), ("Number", "num"), ("", "")], "rows": [{"cells": [{"t": process.NAME[r["process"]], "url": f"/exceptions?p={r['process']}"}, r["n"], new(r["process"], f"{r['n']} exceptions in {sel[2]}")]} for r in skipped], "empty": ("None", "")},
                                       {"head": "Actions", "cols": [("Action", "roomy"), ("Process", ""), ("Owner", ""), ("Due", "nowrap"), ("Status", ""), ("", "")], "rows": rows, "empty": ("No actions", "An action has a person and a date, and is closed with its result.")}])

    @app.post("/review/<int:rid>")
    @need("kpis.view")
    def review_close(rid):
        return act(lambda: process.save_action(con(), g.user, request.form, rid), "Saved.", url_for("review"))

    # ---------------- help
    @app.get("/help")
    @need("home")
    def help():
        from .pages import MEANINGS
        return render_template("help.html", duties=db.get_setting(con(), "duties"), rows=MEANINGS, roles=ROLE_NOTES, limits=g.limits)
