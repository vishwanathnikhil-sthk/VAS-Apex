"""Projects and Subcontracting: line status, attendance, site sheets, kick-off and handover records, snags of all projects, recoveries, the steps of a subcontractor's bill. Rules live in site.py and recover.py."""
import io
from datetime import date, timedelta

from flask import abort, flash, g, redirect, render_template, request, send_file, url_for

from . import db, recover, site, subcon
from .access import can
from .db import Problem
from .pages_work import everyone, live_projects, project_tabs, the_project
from .process import docs
from .rules.calc import to_dec
from .rules.pricing import LINES
from .sales import day, one, show_date
from .web import act, con, listing, need, rid_of, rupees

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def qty(v):
    return f"{v.normalize():f}" if v else ""


def bill_total(d):
    """Paise of a vendor bill, GST included."""
    return int(to_dec((d.get("totals") or {}).get("grand_total") or 0) * 100)


def head(rid, tab, title=None, **k):
    p, cust = the_project(rid)
    return render_template("page.html", title=title or p["title"], p=p, cust=cust, tabs=project_tabs(p, tab), **k)


def add(app):  # noqa: C901 - one flat list of routes
    def today_field(n="day", label="Date"):
        return {"n": n, "l": label, "t": "date", "v": db.today(), "need": True}

    # ---------------- line status
    def line_cells(r, money):
        def step(s):
            b = r["by_step"][s]
            return "" if b is None else {"bar": b["pct"], "t": f"{qty(b['q']) or 0} of {qty(r['qty_d'])}"}
        return [{"t": f"{r['no']} {r['descr']}".strip()[:240], "sub": ", ".join(x for x in (r["package"], r["place"]) if x)}, {"line": r["line"]}, f"{qty(r['qty_d'])} {r['unit']}", qty(r["on_po"]), *[step(s) for s in site.STEPS], *([qty(r["billed"])] if money else []), {"pill": {"Bill": "To Bill"}.get(r["next"], r["next"]), "cls": "due"} if r["next"] else {"pill": "Completed", "cls": "done"}]

    def line_cols(money):
        return [("Item", "roomy"), ("Service line", ""), ("Ordered", "num"), ("On PO", "num"), *[(s, "") for s in site.STEPS], *([("Billed", "num")] if money else []), ("Next", "")]

    @app.get("/lines")
    @need("plan.view")
    def lines_all():
        """Every active project in one row, by how far its lines are."""
        c, money, out = con(), can(g.user, "money.view"), []
        for p in c.execute("SELECT p.*, c.name cust FROM projects p JOIN customers c ON c.id = p.customer_id WHERE p.kind = 'Order' AND p.status IN ('Live', 'Handed Over') ORDER BY p.handover, p.id").fetchall():
            rows = site.status(c, p["id"])
            if not rows:
                continue
            t = site.totals(rows)
            out.append({"cells": [{"t": p["title"], "url": f"/projects/{p['id']}/lines", "sub": f"{p['cust']}, {len(rows)} lines"}, *[({"bar": t[s], "t": f"{t[s]}%"} if t[s] is not None else "") for s in site.STEPS], sum(bool(r["next"]) for r in rows), show_date(p["handover"])]})
        return render_template("page.html", title="Line Status", sub="How far the lines of each order are, by value" if money else "How far the lines of each order are", blocks=[{"cols": [("Project", "roomy"), *[(s, "") for s in site.STEPS], ("Lines open", "num"), ("Handover", "nowrap")], "rows": out, "empty": ("No active order", "")}])

    @app.get("/projects/<int:rid>/lines")
    @need("plan.view")
    def project_lines(rid):
        c, money = con(), can(g.user, "money.view")
        rows, by = site.status(c, rid), request.args.get("by", "")
        groups = {}
        for r in rows:
            groups.setdefault({"package": r["package"] or "No package", "line": LINES[r["line"]], "place": r["place"] or "No location"}.get(by, "Lines of the order"), []).append(r)
        p = one(c, "projects", rid, "project")
        ed, acts = can(g.user, "site.edit") and p["status"] in ("Live", "Handed Over"), []
        if ed:
            acts.append({"name": "Enter Measurement", "url": f"/projects/{rid}/progress"})
            if any(s in r["steps"] for r in rows for s in site.STEPS[2:]):
                acts.append({"name": "Enter Tests", "url": f"/projects/{rid}/tests", "main": True})
        if can(g.user, "plan.edit") and rows:
            acts.append({"name": "Change Steps", "url": f"/projects/{rid}/steps"})
        hist = c.execute("SELECT t.*, o.no, o.descr, o.unit, u.name who FROM tests t JOIN order_lines o ON o.id = t.order_line_id JOIN users u ON u.id = t.user_id WHERE t.project_id = ? ORDER BY t.id DESC LIMIT 60", (rid,)).fetchall()
        blocks = [{"head": n, "more": f"{len(x)} {'line' if len(x) == 1 else 'lines'}", "cols": line_cols(money), "rows": [{"cells": line_cells(r, money)} for r in x]} for n, x in groups.items()] or [{"rows": [], "empty": ("No lines", "The lines come from the sales order.")}]
        if hist:
            blocks.append({"head": "Tests entered", "cols": [("Date", "nowrap"), ("Step", ""), ("Item", "roomy"), ("Quantity", "num"), ("Report", ""), ("By", "")], "rows": [{"cells": [show_date(x["day"]), x["step"], f"{x['no']} {x['descr']}"[:160], f"{x['qty']} {x['unit']}", {"t": x["report"], "sub": x["note"]}, x["who"]]} for x in hist]})
        return head(rid, "lines", acts=acts, blocks=blocks, filters=[{"n": "by", "l": "Group by", "b": "No groups", "o": [("package", "By package"), ("line", "By service line"), ("place", "By location")], "v": by}])

    @app.route("/projects/<int:rid>/tests", methods=["GET", "POST"])
    @need("site.edit")
    def project_tests(rid):
        c, err = con(), None
        if request.method == "POST":
            try:
                site.test(c, g.user, rid, request.form, [(rid_of(i), q) for i, q in zip(request.form.getlist("id"), request.form.getlist("qty"), strict=False)])
                flash("Saved.", "ok")
                return redirect(url_for("project_lines", rid=rid))
            except Problem as e:
                err = str(e)
        f, rows = request.form if err else {}, [r for r in site.status(c, rid) if set(r["steps"]) & set(site.STEPS[2:])]
        typed = dict(zip(f.getlist("id"), f.getlist("qty"), strict=False)) if err else {}
        return head(rid, "lines", err=err, blocks=[{"head": "Tested or commissioned", "post": url_for("project_tests", rid=rid), "done": "Save Quantities", "cols": [("Item", "roomy"), ("Ordered", "num"), ("Installed", "num"), ("Tested", "num"), ("Commissioned", "num"), ("Quantity now", "num")],
                    "rows": [{"cells": [{"t": f"{r['no']} {r['descr']}"[:240]}, f"{qty(r['qty_d'])} {r['unit']}", qty(r["Installed"]), qty(r["Tested"]), qty(r["Commissioned"]), {"field": "qty", "v": typed.get(str(r["id"]), ""), "label": f"Quantity of item {r['no']}", "hide": {"id": r["id"]}}]} for r in rows], "empty": ("No line needs a test", "Change Steps on Line Status sets which lines are tested."),
                    "fields": [{"n": "step", "l": "Step", "t": "pick", "o": [(s, s) for s in site.STEPS[2:]], "v": f.get("step") or "Tested"}, {**today_field("day", "Day"), "v": f.get("day") or db.today()}, {"n": "report", "l": "Test report number", "v": f.get("report"), "max": 120}, {"n": "note", "l": "Note", "v": f.get("note"), "max": 300, "h": "Needed when a quantity is taken back with a minus"}, {"n": "reason", "l": "Reason", "v": f.get("reason"), "max": 300, "h": "Needed when it is more than the step before"}]}]), 400 if err else 200

    @app.route("/projects/<int:rid>/steps", methods=["GET", "POST"])
    @need("plan.edit")
    def project_steps(rid):
        c, err = con(), None
        rows = site.status(c, rid)
        if request.method == "POST":
            f = request.form
            try:
                site.save_steps(c, g.user, rid, f, [{"id": rid_of(i), "steps": [s for s in site.STEPS if f.get(f"{s}{i}")], "place": pl, "package": pk} for i, pl, pk in zip(f.getlist("id"), f.getlist("place"), f.getlist("package"), strict=False)])
                flash("Saved.", "ok")
                return redirect(url_for("project_lines", rid=rid))
            except Problem as e:
                err = str(e)
        return head(rid, "lines", err=err, blocks=[{"head": "Steps of each line", "more": "A line is complete when its steps are done and it is billed", "post": url_for("project_steps", rid=rid), "done": "Save Steps", "cols": [("Item", "roomy"), *[(s, "") for s in site.STEPS], ("Location", ""), ("Package", "")],
                    "rows": [{"cells": [{"t": f"{r['no']} {r['descr']}"[:200]}, *[{"tick": f"{s}{r['id']}", "v": "yes", "label": f"{s}, item {r['no']}", "on": s in r["steps"]} for s in site.STEPS], {"field": "place", "v": r["place"], "label": "Location", "kind": "text", "max": 120, "hide": {"id": r["id"]}}, {"field": "package", "v": r["package"], "label": "Package", "kind": "text"}]} for r in rows]}]), 400 if err else 200

    # ---------------- attendance
    @app.get("/attendance")
    @need("plan.view")
    def attendance():
        c, rates = con(), can(g.user, "rates.view")
        m = request.args.get("m") or db.today()[:7]
        try:
            a = date.fromisoformat(m + "-01")
        except ValueError:
            a = date.today().replace(day=1)
        b = (a + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        rows = c.execute("SELECT a.*, p.title, w.name FROM attendance a JOIN projects p ON p.id = a.project_id LEFT JOIN workers w ON w.id = a.worker_id WHERE a.day BETWEEN ? AND ?", (a.isoformat(), b.isoformat())).fetchall()
        by, ours = {}, {}
        for r in rows:
            x = by.setdefault(r["project_id"], {"t": r["title"], "days": site.D0, "subs": 0, "sheets": set()})
            x["sheets"].add(r["day"])
            if r["worker_id"]:
                x["days"] += to_dec(r["part"])
                y = ours.setdefault(r["worker_id"], {"n": r["name"], "days": site.D0, "cost": 0, "at": set()})
                y["days"] += to_dec(r["part"])
                y["cost"] += int(to_dec(r["part"]) * site.rate(c, r["worker_id"], r["day"])) if rates else 0
                y["at"].add(r["title"])
            else:
                x["subs"] += r["people"]
        months = [(d := date.today().replace(day=1))] + [d := (d - timedelta(days=1)).replace(day=1) for _ in range(11)]
        blocks = [{"head": "By project", "cols": [("Project", "roomy"), ("Days entered", "num"), ("Our people, days", "num"), ("Subcontractors, days", "num"), *([("Cost of our people", "num")] if rates else []), ("", "")],
                   "rows": [{"cells": [{"t": x["t"], "url": f"/projects/{i}/attendance"}, len(x["sheets"]), qty(x["days"]), x["subs"] or "", *([rupees(site.cost_of_days(c, i, a.isoformat(), b.isoformat())[1])] if rates else []), ""]} for i, x in sorted(by.items(), key=lambda z: z[1]["t"])], "empty": ("No attendance this month", "Open a project and enter who was there.")},
                  {"head": "Our people", "cols": [("Name", "roomy"), ("Days", "num"), *([("Cost", "num")] if rates else []), ("Projects", "")], "rows": [{"cells": [y["n"], qty(y["days"]), *([rupees(y["cost"])] if rates else []), ", ".join(sorted(y["at"]))]} for y in sorted(ours.values(), key=lambda y: y["n"])]} if ours else None]
        acts = [{"name": f"Enter Attendance, {n}"[:60], "url": f"/projects/{i}/attendance"} for i, n in live_projects()[:1]] if can(g.user, "people.edit") and len(live_projects()) == 1 else []
        return render_template("page.html", title="Attendance", sub="Who was at which site. The cost is for the project’s figures and is not posted to the accounts", acts=[*acts, *([{"name": "Our People", "url": "/workers"}] if can(g.user, "people.edit") else [])], blocks=[x for x in blocks if x],
                               filters=[{"n": "m", "l": "Month", "b": "This month", "o": [(f"{d:%Y-%m}", f"{d:%B %Y}") for d in months], "v": f"{a:%Y-%m}"}, ], note="" if not can(g.user, "people.edit") or len(live_projects()) == 1 else "To enter attendance, open the project and its Attendance page.")

    @app.route("/projects/<int:rid>/attendance", methods=["GET", "POST"])
    @need("plan.view")
    def project_attendance(rid):
        c, err = con(), None
        try:
            d = day(request.values.get("day") or db.today(), "Day")
        except Problem as e:
            d, err = db.today(), str(e)
        ed = can(g.user, "people.edit") and one(c, "projects", rid, "project")["status"] in ("Live", "Handed Over")
        if request.method == "POST":
            if not ed:
                abort(403)
            f = request.form
            try:
                site.save_day(c, g.user, rid, f, [(rid_of(i), p) for i, p in zip(f.getlist("worker"), f.getlist("part"), strict=False) if p], list(zip(f.getlist("vendor"), f.getlist("people"), f.getlist("note"), strict=False)))
                flash(f"Attendance of {show_date(d)} saved.", "ok")
                return redirect(url_for("project_attendance", rid=rid, day=d))
            except Problem as e:
                err = str(e)
        now_ = c.execute("SELECT * FROM attendance WHERE project_id = ? AND day = ?", (rid, d)).fetchall()
        part = {r["worker_id"]: r["part"] for r in now_ if r["worker_id"]}
        f = request.form
        if err:
            part = {rid_of(i): p for i, p in zip(f.getlist("worker"), f.getlist("part"), strict=False)}
        gangs = [r[0] for r in c.execute("SELECT DISTINCT v.name FROM pos o JOIN vendors v ON v.id = o.vendor_id WHERE o.project_id = ? AND o.kind = 'Work' AND o.status NOT IN ('Draft', 'Cancelled') ORDER BY 1", (rid,))]
        subs = [(r["vendor"], str(r["people"]), r["note"]) for r in now_ if r["vendor"]] if not err else list(zip(f.getlist("vendor"), f.getlist("people"), f.getlist("note"), strict=False))
        subs += [(v, "", "") for v in gangs if v not in [s[0] for s in subs]] + [("", "", "")] * 2
        people = c.execute("SELECT * FROM workers WHERE active = 1 OR id IN (SELECT worker_id FROM attendance WHERE project_id = ? AND day = ?) ORDER BY name", (rid, d)).fetchall()
        opts = [("", "Not here"), ("1", "Full day"), ("0.5", "Half day"), ("0", "Absent")]
        rows = [{"cells": [w["name"], w["trade"], {"sel": "part", "o": opts, "v": part.get(w["id"], ""), "label": f"Attendance of {w['name']}", "hide": {"worker": w["id"]}}, ""]} for w in people]
        rows += [{"cells": [{"field": "vendor", "v": v, "label": "Subcontractor", "kind": "text", "max": 120}, "Subcontractor", {"field": "people", "v": n, "label": "Number of people"}, {"field": "note", "v": t, "label": "Note", "kind": "text", "max": 200}]} for v, n, t in subs]
        if not ed:
            rows = [{"cells": [next((w["name"] for w in people if w["id"] == r["worker_id"]), r["vendor"]), "" if r["worker_id"] else "Subcontractor", {"1": "Full day", "0.5": "Half day", "0": "Absent"}[r["part"]] if r["worker_id"] else r["people"], r["note"]]} for r in now_]
        last = c.execute("SELECT day, SUM(CASE WHEN worker_id IS NULL THEN people ELSE CAST(part AS REAL) END) n FROM attendance WHERE project_id = ? GROUP BY day ORDER BY day DESC LIMIT 14", (rid,)).fetchall()
        b = {"head": show_date(d), "cols": [("Name", "roomy"), ("Trade", ""), ("Present, or number of people", ""), ("Note", "")], "rows": rows, "empty": ("No attendance for this day", "")}
        if ed:
            b |= {"post": url_for("project_attendance", rid=rid), "hide": {"day": d}, "done": "Save Attendance"}
        acts = [{"name": "Our People", "url": "/workers"}] if can(g.user, "people.edit") else []
        if can(g.user, "site.edit"):
            acts.append({"name": "Site Sheet", "url": f"/projects/{rid}/sheet"})
        return head(rid, "people", err=err, acts=acts, filters=[{"n": "day", "l": "Day", "t": "date", "v": d}], blocks=[b, *([{"head": "Last days", "cols": [("Day", ""), ("People", "num")], "rows": [{"cells": [{"t": show_date(x["day"]), "url": f"/projects/{rid}/attendance?day={x['day']}"}, f"{x['n']:g}"]} for x in last]}] if last else [])]), 400 if err else 200

    @app.route("/workers", methods=["GET", "POST"])
    @need("people.edit")
    def workers():
        c, rates = con(), can(g.user, "rates.view")
        if request.method == "POST":
            return act(lambda: site.save_worker(con(), g.user, request.form, rid_of(request.form.get("id", "")) or None), "Saved.", url_for("workers"))
        users = [(u["id"], u["name"]) for u in everyone()]

        def fields(w=None):
            r = site.rate(c, w["id"], db.today()) if w and rates else 0
            return [{"n": "name", "l": "Name", "v": w and w["name"], "need": True, "max": 80}, {"n": "trade", "l": "Trade", "v": w and w["trade"], "max": 60}, {"n": "user_id", "l": "User of Apex", "t": "opt", "o": users, "v": w and w["user_id"]}, *([{"n": "rate", "l": "Day rate (₹)", "t": "num", "v": f"{r / 100:g}" if r else ""}, {"n": "from_day", "l": "This rate applies from", "t": "date", "v": db.today()}] if rates else []), *([{"n": "active", "l": "Works with us", "t": "tick", "v": w["active"]}] if w else [])]
        rows = [{"cells": [{"t": w["name"]}, w["trade"], *([rupees(site.rate(c, w["id"], db.today()))] if rates else []), {"pill": "Active", "cls": "done"} if w["active"] else {"pill": "Left"}, {"acts": [{"name": "Change", "slim": True, "post": "/workers", "hide": {"id": w["id"], "rev": w["rev"]}, "fields": fields(w), "done": "Save"}]}]} for w in c.execute("SELECT * FROM workers ORDER BY active DESC, name").fetchall()]
        return render_template("page.html", title="Our People At Sites", sub="Those whose days are charged to projects. Day rates are seen by the Owner, an Admin and the Accountant only", acts=[{"name": "Add Person", "main": True, "post": "/workers", "fields": fields(), "done": "Save"}], blocks=[{"cols": [("Name", "roomy"), ("Trade", ""), *([("Day rate", "num")] if rates else []), ("", ""), ("", "")], "rows": rows, "empty": ("No people yet", "Add the people who work at your sites.")}])

    # ---------------- the Excel site sheet
    @app.route("/projects/<int:rid>/sheet", methods=["GET", "POST"])
    @need("site.edit")
    def site_sheet(rid):
        c, err = con(), None
        if request.method == "POST":
            f = request.files.get("file")
            try:
                if not f or not f.filename:
                    raise Problem("Choose the filled site sheet.")
                site.take_sheet(c, g.user, f.read())
                flash("Site sheet imported: attendance, quantities and the daily report.", "ok")
                return redirect(url_for("project_site", rid=rid))
            except Problem as e:
                err = str(e)
        rows = c.execute("SELECT s.*, a.name maker, b.name taker FROM site_sheets s JOIN users a ON a.id = s.made_by LEFT JOIN users b ON b.id = s.in_by WHERE s.project_id = ? ORDER BY s.made_at DESC LIMIT 60", (rid,)).fetchall()
        boss = g.user["role"] in ("Owner", "Admin", "Project Manager")
        return head(rid, "people", err=err, file=True, form_head="Import a filled sheet" if boss else None, fields=[{"n": "file", "l": "Site sheet", "t": "file", "need": True, "accept": ".xlsx", "h": "Look through it before you import it. It is saved as a whole, once"}] if boss else None, done="Import Site Sheet", note="For a site without a laptop: make the sheet, fill the yellow cells in Excel, and send it back to the office.",
                    acts=[{"name": "Make Site Sheet", "main": True, "post": f"/projects/{rid}/sheet/new", "fields": [{"n": "day", "l": "For the day", "t": "date", "v": db.today(), "need": True}]}],
                    blocks=[{"head": "Sheets made", "cols": [("For the day", ""), ("Made by", ""), ("Imported", "")], "rows": [{"cells": [show_date(r["day"]), {"t": r["maker"], "sub": show_date(r["made_at"][:10])}, {"t": show_date(r["in_at"][:10]), "sub": r["taker"]} if r["in_at"] else {"pill": "Not yet"}]} for r in rows]}]), 400 if err else 200

    @app.post("/projects/<int:rid>/sheet/new")
    @need("site.edit")
    def sheet_new(rid):
        from .sales import day
        name, data = site.make_sheet(con(), g.user, rid, day(request.form.get("day"), "For the day"))
        return send_file(io.BytesIO(data), mimetype=XLSX, as_attachment=True, download_name=name)

    # ---------------- kick-off, handover, review
    @app.route("/projects/<int:rid>/papers", methods=["GET", "POST"])
    @need("projects.view")
    def project_papers(rid):
        c, err = con(), None
        if request.method == "POST":
            if not can(g.user, "projects.edit"):
                abort(403)
            try:
                k = site.save_paper(c, g.user, rid, request.form)
                flash(f"{k} record saved.", "ok")
                return redirect(url_for("project_papers", rid=rid))
            except Problem as e:
                err = str(e)
        p, out, acts = one(c, "projects", rid, "project"), [], []
        for k, fields in site.PAPERS.items():
            r = site.paper(c, rid, k)
            f = request.form if err and request.form.get("kind") == k else {}
            ok = {"Kick-Off": p["status"] == "Live", "Handover": p["status"] in ("Live", "Handed Over"), "Project Review": p["status"] in ("Handed Over", "Closed")}[k]
            if can(g.user, "projects.edit") and ok:
                acts.append({"name": f"{'Change' if r else 'New'} {k}", "main": not r and k == "Kick-Off", "post": url_for("project_papers", rid=rid), "title": f"{k} record", "done": "Save", "hide": {"kind": k, "rev": r["rev"] if r else ""},
                             "fields": [{"n": n, "l": name, "t": "date" if n in ("from", "until") else "area", "v": f.get(n) or (r["data"].get(n) if r else ""), "need": bool(need_), "rows": 2} for n, name, need_ in fields]})
            if r:
                out.append({"head": f"{k} record", "more": f"{one(c, 'users', r['user_id'], 'user')['name']}, {show_date(r['at'][:10])}", "cols": [("", ""), ("", "roomy")], "rows": [{"cells": [name, {"t": show_date(r["data"][n]) if n in ("from", "until") else r["data"].get(n)}]} for n, name, _ in fields if r["data"].get(n)]})
        wait = [n for n in site.not_tested(c, rid)] if p["status"] == "Live" else []
        note = f"Tests are still to be entered for {'item' if len(wait) == 1 else 'items'} {', '.join(wait[:12])}." if wait else ""
        return head(rid, "papers", err=err, note=note, acts=acts, blocks=out or [{"rows": [], "empty": ("No record yet", "The kick-off record is made when the work begins, the handover record when the customer signs, and the review after that.")}]), 400 if err else 200

    # ---------------- site reports and snags of every project
    @app.get("/snags")
    @need("plan.view")
    def snags_all():
        c, s, pid = con(), request.args.get("s", "open"), rid_of(request.args.get("project", "")) or 0
        rows, pg = listing("SELECT s.*, p.title proj, p.status pst, u.name who FROM snags s JOIN projects p ON p.id = s.project_id JOIN users u ON u.id = s.owner_id WHERE (? = 0 OR s.project_id = ?) AND " + ("s.status <> 'Closed'" if s == "open" else "1 = 1"), (pid, pid), "s.status = 'Closed', s.due, s.id")  # noqa: S608 - fixed words
        out = [{"cells": [{"t": r["title"], "url": f"/projects/{r['project_id']}/site#snags", "sub": ", ".join(x for x in (r["place"], "Within the defect liability period" if site.in_liability(c, r["project_id"], r["created_at"][:10]) else "") if x)}, r["proj"], {"line": r["line"]}, r["who"], {"pill": r["status"]}, {"pill": show_date(r["due"]), "cls": "late"} if r["due"] < db.today() and r["status"] == "Open" else show_date(r["due"])]} for r in rows]
        days = c.execute("SELECT d.*, p.title proj, u.name who FROM site_days d JOIN projects p ON p.id = d.project_id JOIN users u ON u.id = d.user_id WHERE (? = 0 OR d.project_id = ?) ORDER BY d.day DESC, d.id DESC LIMIT 20", (pid, pid)).fetchall()
        return render_template("page.html", title="Site Reports And Snags", sub="From all projects. They are entered on the Site page of the project", pg=pg, filters=[{"n": "project", "l": "Project", "b": "All projects", "o": live_projects(), "v": pid or ""}, {"n": "s", "l": "Snags", "b": "Snags not closed", "o": [("all", "All snags")], "v": "all" if s == "all" else ""}],
                               blocks=[{"head": "Snags", "cols": [("Snag", "roomy"), ("Project", ""), ("Service line", ""), ("Assigned to", ""), ("Status", ""), ("Target", "nowrap")], "rows": out, "empty": ("No snags here", "")},
                                       {"head": "Last site reports", "cols": [("Day", "nowrap"), ("Project", ""), ("Work completed", "roomy"), ("People", "num"), ("Delay", ""), ("By", "")], "rows": [{"cells": [{"t": show_date(d["day"]), "url": f"/projects/{d['project_id']}/site"}, d["proj"], d["work"][:200], d["people"], {"pill": d["held_by"], "cls": "late"} if d["held_by"] else "", d["who"]]} for d in days], "empty": ("No site reports", "")}])

    # ---------------- subcontracting
    @app.get("/subcontracting/recoveries")
    @need("recover.edit")
    def recoveries():
        c, u, s = con(), g.user, request.args.get("s", "open")
        pid, rows = rid_of(request.args.get("project", "")) or 0, []
        for r in c.execute("SELECT r.*, p.title proj, w.name who FROM recoveries r JOIN projects p ON p.id = r.project_id JOIN users w ON w.id = r.user_id WHERE (? = 'all' OR r.status = 'To Recover') AND (? = 0 OR r.project_id = ?) ORDER BY r.status <> 'To Recover', r.day DESC, r.id DESC LIMIT 300", (s, pid, pid)).fetchall():
            a, base = [], {"rev": r["rev"]}
            if r["status"] == "To Recover":
                if can(u, "vbills.edit"):
                    a.append({"name": "Confirm Recovery", "slim": True, "main": True, "post": f"/subcontracting/recoveries/{r['id']}", "hide": {**base, "to": "Recovered"}, "ask": "Enter the RA bill or debit note it was deducted on. The deduction comes off the amount payable; the taxable value and the TDS do not change.", "fields": [{"n": "bill", "l": "Bill or debit note", "need": True, "max": 80}]})
                a.append({"name": "Make It Our Cost", "slim": True, "post": f"/subcontracting/recoveries/{r['id']}", "hide": {**base, "to": "Our Cost"}, "fields": [{"n": "reason", "l": "Reason", "t": "area", "need": True}]})
            rows.append({"cells": [{"t": r["vendor"], "sub": r["proj"]}, {"t": r["kind"], "sub": r["note"]}, show_date(r["day"]), rupees(r["amount"]), r["who"], {"pill": r["status"], "cls": {"To Recover": "due", "Recovered": "done"}.get(r["status"], "")}, {"acts": a} if a else r["bill"]]})
        firms = [(f"{r['project_id']}|{r['name']}", f"{r['name']}, {r['title']}") for r in c.execute("SELECT DISTINCT o.project_id, v.name, p.title FROM pos o JOIN vendors v ON v.id = o.vendor_id JOIN projects p ON p.id = o.project_id WHERE o.kind = 'Work' AND o.status NOT IN ('Draft', 'Cancelled') AND p.status IN ('Live', 'Handed Over') ORDER BY 2, 3")]
        blocks = [{"cols": [("Subcontractor", "roomy"), ("What", "roomy"), ("Date", "nowrap"), ("Amount", "num"), ("Entered by", ""), ("Status", ""), ("", "")], "rows": rows, "empty": ("Nothing to recover", "Money or material that we give to a subcontractor is entered here.")}]
        waste = recover.over_waste(c)
        if waste:
            blocks.append({"head": "Wastage above the limit", "more": "Decide whether it is to be recovered", "cols": [("Material", "roomy"), ("Project", ""), ("Consumed", "num"), ("Wastage", "num"), ("", "num")], "rows": [{"cells": [x["descr"][:160], {"t": x["project"], "url": f"/projects/{x['project_id']}/material"}, f"{qty(x['used'])} {x['unit']}", qty(x["wasted"]), {"pill": f"{x['pct']}%", "cls": "late"}]} for x in waste]})
        return render_template("page.html", title="Subcontractor Site Expenses", sub="What we paid or supplied for a subcontractor: our cost, or to be recovered from the next bill", tabs=[("To Recover", "/subcontracting/recoveries", s != "all"), ("All", "/subcontracting/recoveries?s=all", s == "all")], blocks=blocks,
                               acts=[{"name": "New Entry", "main": True, "post": "/subcontracting/recoveries/new", "done": "Save", "fields": [{"n": "firm", "l": "Subcontractor and project", "t": "pick", "o": firms, "b": "Choose"}, {"n": "kind", "l": "Type", "t": "pick", "o": [(k, k) for k in recover.KINDS], "v": recover.KINDS[1]}, {"n": "amount", "l": "Amount (₹)", "t": "num", "need": True}, today_field(), {"n": "note", "l": "Purpose", "need": True, "max": 300}, {"n": "ref", "l": "Bill or challan number", "max": 80}, {"n": "status", "l": "Charged to", "t": "pick", "o": [("To Recover", "The subcontractor: to be recovered"), ("Our Cost", "Our cost")]}]}] if firms else [])

    @app.post("/subcontracting/recoveries/new")
    @need("recover.edit")
    def recovery_new():
        pid, _, name = request.form.get("firm", "").partition("|")
        return act(lambda: recover.save(con(), g.user, {**request.form.to_dict(), "project_id": pid, "vendor": name}), "Saved.", url_for("recoveries"))

    @app.post("/subcontracting/recoveries/<int:rid>")
    @need("recover.edit")
    def recovery_settle(rid):
        return act(lambda: recover.settle(con(), g.user, rid, request.form), "Saved.", url_for("recoveries"))

    @app.get("/subcontracting/bills")
    @need("buy.view")
    def sub_bills():
        """One row for each work order, and where each open bill of a subcontractor is."""
        from . import process
        c, u, lim, t = con(), g.user, process.clock(con(), "certify"), date.fromisoformat(db.today())
        marks = {}
        for r in c.execute("SELECT b.*, u.name who FROM bill_steps b JOIN users u ON u.id = b.user_id ORDER BY b.id"):
            marks.setdefault(r["bill"], {})[r["step"]] = r
        works = {r["ext"]: r for r in c.execute("SELECT o.ext, o.number, p.title proj FROM pos o LEFT JOIN projects p ON p.id = o.project_id WHERE o.kind = 'Work'")}
        rows = []
        for d in sorted(docs(c, "vendor_bills"), key=lambda d: str(d.get("date") or ""), reverse=True):
            if d.get("po_id") not in works or d.get("status") in ("Cancelled", None):
                continue
            m, paid = marks.get(d["id"], {}), d.get("status") == "Paid"
            if paid and request.args.get("s") != "all":
                continue
            here = "Paid" if paid else "Certified" if "Certified" in m else "Measured" if "Measured" in m else "Received" if "Received" in m else "To Be Received"
            nxt = None if paid or here == "Certified" else recover.BILL_STEPS[("To Be Received", "Received", "Measured").index(here)]
            wait = (t - date.fromisoformat(m["Received"]["at"][:10])).days if "Received" in m and "Certified" not in m else 0
            rows.append({"cells": [{"t": (d.get("vendor") or {}).get("name") or "", "url": f"/app/#vendor_bill:{d['id']}", "sub": f"{d.get('inv_no') or d.get('doc_no')}, {works[d['po_id']]['proj'] or ''}"}, rupees(bill_total(d)), *[{"t": show_date(m[s]["at"][:10]), "sub": m[s]["who"]} if s in m else "" for s in recover.BILL_STEPS], {"pill": d["status"]}, late_cell(d.get("due_date"), paid),
                                   {"pill": f"{wait} days", "cls": "late" if lim and wait > lim else ""} if wait else "", {"acts": [{"name": f"Mark As {nxt}", "slim": True, "post": f"/subcontracting/bills/{d['id']}", "hide": {"step": nxt}, "fields": [{"n": "note", "l": "Note", "max": 300}], "done": "Save"}]} if nxt and (nxt != "Certified" and can(u, "buy.view") or can(u, "buy.edit")) else ""]})
        money = []
        for o in subcon.work_orders(c):
            money.append({"cells": [{"t": o["vendor"], "url": f"/app/#vendor_po:{o['ext']}", "sub": f"{o['number']}, {o['project']}"}, *[rupees(o[k]) for k in ("value", "measured", "billed", "to_bill", "payable", "held")], rupees(sum(r["amount"] for r in recover.to_recover(c, o["vendor"], o["project_id"])))]})
        return render_template("page.html", title="Subcontractor Bills", sub="Where each bill is, and what each work order has measured, billed and paid", tabs=[("Open", "/subcontracting/bills", request.args.get("s") != "all"), ("All", "/subcontracting/bills?s=all", request.args.get("s") == "all")],
                               blocks=[{"head": "Bills", "cols": [("Subcontractor", "roomy"), ("Amount", "num"), *[(s, "") for s in recover.BILL_STEPS], ("Status", ""), ("Due", "nowrap"), ("Waiting", ""), ("", "")], "rows": rows, "empty": ("No open bills", "A bill is entered from the measured work of its work order.")},
                                       {"head": "Work orders", "cols": [("Subcontractor", "roomy"), ("Value", "num"), ("Measured", "num"), ("Billed", "num"), ("To be billed", "num"), ("Payable", "num"), ("Retention", "num"), ("To recover", "num")], "rows": money, "empty": ("No work orders", "")}])

    def late_cell(d, done):
        return {"pill": show_date(d), "cls": "late"} if d and d < db.today() and not done else show_date(d) if d else ""

    @app.post("/subcontracting/bills/<ext>")
    @need("buy.view")
    def sub_bill_step(ext):
        if not app.config["TRADE"].store().get_doc("vendor_bills", ext):
            raise Problem("That bill was not found.")
        return act(lambda: recover.bill_step(con(), g.user, ext, request.form), "Saved.", url_for("sub_bills"))

    @app.get("/work-orders")
    @need("buy.view")
    def work_orders():
        rows = [{"cells": [{"t": o["vendor"], "url": f"/app/#vendor_po:{o['ext']}", "sub": o["number"]}, {"t": o["project"], "url": f"/projects/{o['project_id']}/subcontractors"} if o["project_id"] else "", rupees(o["value"]), {"bar": min(100, o["measured"] * 100 // o["value"]) if o["value"] else 0, "t": f"{rupees(o['measured'])} measured"}, {"pill": o["status"], "kind": "Order to vendor"}, show_date(o["due"])]} for o in subcon.work_orders(con())]
        return render_template("page.html", title="Work Orders", sub="Work given to subcontractors, against the lines of the sales order", blocks=[{"cols": [("Subcontractor", "roomy"), ("Project", ""), ("Value", "num"), ("Measured", ""), ("Status", ""), ("Complete by", "nowrap")], "rows": rows, "empty": ("No work orders", "A work order is made from its project, under Subcontractors.")}],
                               acts=[{"name": "New Work Order", "main": True, "post": "/work-orders/new", "fields": [{"n": "project", "l": "Project", "t": "pick", "o": live_projects(ended=False), "b": "Choose"}]}] if can(g.user, "buy.edit") and live_projects(ended=False) else [])

    @app.post("/work-orders/new")
    @need("buy.edit")
    def work_order_new():
        return redirect(f"/projects/{rid_of(request.form.get('project', ''))}/work-order")

    @app.get("/measurements")
    @need("orders.view")
    def measurements():
        c = con()
        names = {r["ext"]: r for r in c.execute("SELECT o.id, o.ext, o.number, v.name vend, p.title proj, p.id pid FROM pos o JOIN vendors v ON v.id = o.vendor_id LEFT JOIN projects p ON p.id = o.project_id WHERE o.kind = 'Work'")}
        rows = [{"cells": [{"t": names[d["po_id"]]["vend"], "url": f"/app/#goods_receipt:{d['id']}", "sub": f"{d.get('doc_no') or 'Draft'}, {names[d['po_id']]['number']}"}, names[d["po_id"]]["proj"] or "", show_date(d.get("date")), sum(bool(to_dec(x.get("qty") or 0)) for x in d.get("items") or []), {"pill": d.get("status") or "Draft"}]} for d in sorted(docs(c, "grns"), key=lambda d: str(d.get("date") or ""), reverse=True) if d.get("po_id") in names]
        todo = [(o["id"], f"{o['vendor']}, {o['number']}, {o['project']}") for o in subcon.work_orders(c) if o["status"] in ("Sent", "Part Received")]
        return render_template("page.html", title="Work Measurement", sub="Work of subcontractors, measured against the lines of the sales order. It counts as installed on the project", blocks=[{"cols": [("Subcontractor", "roomy"), ("Project", ""), ("Date", "nowrap"), ("Lines", "num"), ("Status", "")], "rows": rows[:300], "empty": ("No measurement yet", "")}],
                               acts=[{"name": "New Measurement", "main": True, "post": "/measurements/new", "fields": [{"n": "order", "l": "Work order", "t": "pick", "o": todo, "b": "Choose"}]}] if can(g.user, "buy.receive") and todo else [])

    @app.post("/measurements/new")
    @need("buy.receive")
    def measurement_new():
        return redirect(f"/orders/{rid_of(request.form.get('order', ''))}/measure")


