"""Billing And Collections and the new pages of Accounts: ready to bill, payment stages, collection, site cash, the copy to Tally, profit by project and by segment. Rules live in ready.py, recover.py and tally.py."""
import io
import json

from flask import flash, g, redirect, render_template, request, send_file, url_for

from . import bill, books, db, expense, plan, presale, ready, recover, tally
from .access import can
from .db import Problem
from .pages_site import XLSX, head
from .pages_work import everyone, grid_rows, live_projects
from .rules.pricing import LINES
from .sales import one, show_date
from .web import act, con, need, rupees


def add(app):  # noqa: C901 - one flat list of routes
    # ---------------- ready to bill
    @app.get("/ready")
    @need("ready.view")
    def ready_page():
        from . import process
        c, lim = con(), process.clock(con(), "ready")
        rows = []
        for x in ready.board(c):
            p = x["p"]
            rows.append({"cells": [{"t": p["title"], "url": f"/projects/{p['id']}/stages", "sub": p["cust"]}, x["why"], rupees(x["ready"]), rupees(x["billed"]), {"pill": f"{x['days']} {'day' if x['days'] == 1 else 'days'}", "cls": "late" if lim and x["days"] > lim else ""}, {"t": "", "sub": "Missing: " + ", ".join(x["stop"])} if x["stop"] else "", {"acts": make_bill(p, x)} if can(g.user, "bills.draft") else ""]})
        return render_template("page.html", title="Ready To Bill", sub="What the payment stages and the line status allow, less what is billed or received in advance. Apex bills nothing by itself",
                               stats=[("Ready to bill, without GST", rupees(sum(x["ready"] for x in ready.board(c))) or "₹ 0", None), ("Projects", len(rows), None)] if rows else None, blocks=[{"cols": [("Project", "roomy"), ("Reached", ""), ("Ready, without GST", "num"), ("Billed so far", "num"), ("Waiting", ""), ("Before the bill", ""), ("", "")], "rows": rows, "empty": ("Nothing to bill now", "A project shows here when a payment stage is reached, or when measured work is not billed.")}])

    def make_bill(p, x):
        only_advance = x["stages"] and all(s["stage"]["due_on"] == "Advance" for s in x["stages"] if s["reached"])
        out = [{"name": "New Proforma Invoice", "slim": True, "url": f"/projects/{p['id']}/bill-from/proforma"}] if only_advance else [{"name": "New RA Bill", "slim": True, "main": True, "url": f"/projects/{p['id']}/ra"}]
        return [*out, {"name": "New Tax Invoice", "slim": True, "url": f"/projects/{p['id']}/bill-from/invoice"}]

    @app.get("/projects/<int:rid>/bill-from/<kind>")
    @need("bills.draft")
    def bill_from(rid, kind):
        p = one(con(), "projects", rid, "project")
        if kind not in ("proforma", "invoice") or not plan.has_order(p):
            raise Problem("This project has no sales order to bill from.")
        return app.config["GO"](f"bill:{kind}:{p['ext']}")

    @app.route("/projects/<int:rid>/stages", methods=["GET", "POST"])
    @need("bills.view")
    def project_stages(rid):
        c, err, p = con(), None, one(con(), "projects", rid, "project")
        ed = can(g.user, "bills.draft") and p["status"] in ("Live", "Handed Over")
        cols = ("name", "due_on", "pct", "lines", "days", "dated")
        if request.method == "POST" and ed:
            try:
                n = ready.save_stages(c, g.user, rid, grid_rows(cols))
                flash(f"{n} payment stages saved." if n else "The stages are removed. The project is billed for its measured work.", "ok")
                return redirect(url_for("project_stages", rid=rid))
            except Problem as e:
                err = str(e)
        x = ready.of_project(c, p)
        rows = grid_rows(cols) if err else [dict(s) for s in ready.stages_of(c, rid)]
        rows += [{}] * max(2, 5 - len(rows)) if ed else []
        order = app.config["TRADE"].store().get_doc("orders", p["ext"]) if p["ext"] else None
        terms = (order or {}).get("payment_terms") or ""
        lines = [("", "All"), *[(k, LINES[k]) for k in sorted({r["line"] for r in c.execute("SELECT DISTINCT line FROM order_lines WHERE project_id = ?", (rid,))} & set(LINES))]]
        now_ = [{"cells": [f"{s['stage']['pct']}% {s['stage']['name']}", ready.DUE_ON[s["stage"]["due_on"]] + (f", {show_date(s['stage']['dated'])}" if s["stage"]["dated"] else ""), rupees(s["value"]), {"bar": s["pct"], "kind": "done" if s["pct"] == 100 else "fg", "t": f"{s['pct']}%"}, rupees(s["reached"]), f"{s['stage']['days']} days" if s["stage"]["days"] else ""]} for s in x["stages"]]
        edit = {"head": "Payment stages", "more": "Such as 30% with the order, 60% on delivery, 10% on handover. Blank rows are left out", "post": url_for("project_stages", rid=rid), "done": "Save Stages", "cols": [("Stage", ""), ("Due", ""), ("Percent", "num"), ("Service line", ""), ("Credit days", "num"), ("Date, if on a date", "")],
                "rows": [{"cells": [{"field": "name", "v": r.get("name"), "label": "Name of the stage", "kind": "text", "max": 80}, {"sel": "due_on", "o": list(ready.DUE_ON.items()), "v": r.get("due_on") or "Advance", "label": "Due"}, {"field": "pct", "v": r.get("pct"), "label": "Percent"}, {"sel": "lines", "o": lines, "v": r.get("lines") or "", "label": "Service line"}, {"field": "days", "v": r.get("days") or "", "label": "Credit days"}, {"field": "dated", "v": r.get("dated") or "", "label": "Date as year-month-day", "kind": "text", "max": 10}]} for r in rows]}
        return head(rid, "money", err=err, note=f"Payment terms on the order: {terms}" if terms else "", stats=[("Ready to bill, without GST", rupees(x["ready"]) or "₹ 0", None), ("Billed", rupees(x["billed"]) or "₹ 0", None), ("Advance not adjusted", rupees(x["advance"]) or "₹ 0", None)], acts=[{**a, "slim": False} for a in make_bill(p, x)] if x["ready"] and ed and p["kind"] == "Order" else [],
                    blocks=[*([{"head": "Where the stages are", "cols": [("Stage", "roomy"), ("Due", ""), ("Value", "num"), ("Reached", ""), ("Reached value", "num"), ("Credit", "")], "rows": now_}] if now_ else []), *([edit] if ed else [])]), 400 if err else 200

    # ---------------- collection
    @app.get("/collections")
    @need("bills.view")
    def collections():
        c, s = con(), request.args.get("s", "late")
        rows, money = ready.open_bills(c, late=s == "late"), can(g.user, "bills.edit") or g.user["role"] == "Sales"
        out = []
        for b in rows:
            k = b["call"]
            out.append({"id": f"b{b['id']}", "cells": [{"t": b["cust"], "url": f"/projects/{b['project_id']}/money", "sub": f"{b['number']}, {b['title']}"}, rupees(b["left"]), show_date(b["due"]), {"pill": f"{b['days']} {'day' if b['days'] == 1 else 'days'} late", "cls": "late"} if b["days"] > 0 else {"pill": "Not due"}, {"t": show_date(k["on_day"]), "sub": f"{k['note'][:100]} ({k['who']})"} if k else "", {"pill": show_date(k["promised"]), "cls": "late" if k["promised"] < db.today() else ""} if k and k["promised"] else "",
                        {"acts": [{"name": "Log Follow-Up", "slim": True, "post": f"/collections/{b['id']}", "title": f"Follow-up with {b['cust']}", "done": "Save", "fields": [{"n": "how", "l": "How", "t": "pick", "o": [(h, h) for h in presale.HOW], "v": "Call"}, {"n": "on_day", "l": "Date", "t": "date", "v": db.today(), "need": True}, {"n": "note", "l": "What was said", "t": "area", "need": True}, {"n": "promised", "l": "Payment promised for", "t": "date"}, {"n": "next_on", "l": "Next follow-up", "t": "date"}]}]} if money else ""]})
        return render_template("page.html", title="Collection Follow-Ups", sub="Amounts receivable, with each call and the date promised", tabs=[("Overdue", "/collections", s == "late"), ("All Open Bills", "/collections?s=all", s != "late")], stats=[("Overdue" if s == "late" else "To be received", rupees(sum(b["left"] for b in rows)) or "₹ 0", None), ("Bills", len(rows), None)],
                               blocks=[{"cols": [("Customer", "roomy"), ("Amount", "num"), ("Due", "nowrap"), ("", ""), ("Last follow-up", ""), ("Promised", "nowrap"), ("", "")], "rows": out, "empty": ("Nothing is overdue" if s == "late" else "No open bills", "")}])

    @app.post("/collections/<int:rid>")
    @need("bills.view")
    def collection_call(rid):
        one(con(), "invoices", rid, "invoice")

        def go():
            with db.tx(con()):
                presale.call(con(), g.user, "bill", rid, request.form)
                presale.done(con(), f"/collections#b{rid}")
        return act(go, "Follow-up saved.", url_for("collections"))

    # ---------------- site cash
    @app.get("/site-cash")
    @need("expense.view")
    def site_cash():
        c, u, boss = con(), g.user, can(g.user, "pay.edit")
        only = None if boss or can(u, "expense.approve") else u["id"]
        names, have = {x["id"]: x["name"] for x in c.execute("SELECT id, name FROM users")}, recover.held(c, only)
        acts, accounts = [], [(a, books.one_account(c, a)["name"]) for a in bill.ACCOUNTS]
        if boss:
            base = [{"n": "user_id", "l": "Person", "t": "pick", "o": [(x["id"], x["name"]) for x in everyone()], "b": "Choose"}, {"n": "project_id", "l": "Project", "t": "pick", "o": live_projects(), "b": "Choose"}, {"n": "amount", "l": "Amount (₹)", "t": "num", "need": True}, {"n": "day", "l": "Date", "t": "date", "v": db.today(), "need": True}, {"n": "account", "l": "Bank or cash account", "t": "pick", "o": accounts, "v": 2401}, {"n": "note", "l": "Note", "max": 200}]
            acts = [{"name": "Give Site Cash", "main": True, "post": "/site-cash", "hide": {"kind": "Given"}, "fields": base, "done": "Save"}, {"name": "Cash Returned", "post": "/site-cash", "hide": {"kind": "Returned"}, "fields": base, "done": "Save"}]
        blocks = [{"head": "With each person", "cols": [("Person", "roomy"), ("Cash with them", "num")], "rows": [{"cells": [names[i], rupees(v)]} for i, v in have.items()], "empty": ("No site cash is outstanding", "")}]
        if boss:
            for i, v in have.items():
                rows = c.execute(f"{expense.FIND} WHERE {expense.UNPAID} AND x.paid_by = ? ORDER BY x.dated, x.id", (i,)).fetchall()
                if rows:
                    blocks.append({"head": f"Approved expenses of {names[i]}", "more": f"{rupees(v)} is with {names[i]}", "post": "/site-cash/against", "done": "Set Against Site Cash", "cols": [("", ""), ("Expense", "roomy"), ("Project", ""), ("Date", "nowrap"), ("Amount", "num")], "rows": [{"cells": [{"tick": "id", "v": x["id"], "label": f"Expense {x['number']}", "on": True}, {"t": x["note"], "sub": x["number"]}, x["proj"], show_date(x["dated"]), rupees(x["amount"])]} for x in rows]})
        hist = c.execute("SELECT h.*, u.name who, p.title proj FROM cash_held h JOIN users u ON u.id = h.user_id LEFT JOIN projects p ON p.id = h.project_id WHERE (? IS NULL OR h.user_id = ?) ORDER BY h.id DESC LIMIT 100", (only, only)).fetchall()
        blocks.append({"head": "Entries", "cols": [("Number", ""), ("Date", "nowrap"), ("Person", ""), ("Project", "roomy"), ("Type", ""), ("Amount", "num")], "rows": [{"cells": [{"t": x["number"], "sub": x["note"]}, show_date(x["dated"]), x["who"], x["proj"] or "", {"pill": {"Spent": "Against expenses"}.get(x["kind"], x["kind"]) if x["status"] == "Posted" else "Reversed"}, rupees(x["amount"])]} for x in hist]})
        return render_template("page.html", title="Site Cash Advances", sub="Cash given to a person for a site. Their approved expenses are set against it", acts=acts, blocks=blocks)

    @app.post("/site-cash")
    @need("pay.edit")
    def site_cash_save():
        return act(lambda: recover.cash(con(), g.user, request.form), lambda n: f"{n} saved and posted.", url_for("site_cash"))

    @app.post("/site-cash/against")
    @need("pay.edit")
    def site_cash_against():
        return act(lambda: recover.against(con(), g.user, request.form.getlist("id")), lambda v: f"{rupees(v)} set against site cash.", url_for("site_cash"))

    # ---------------- the copy to Tally
    @app.get("/tally")
    @need("books.view")
    def tally_page():
        from . import process
        c, ed = con(), can(g.user, "tally.edit")
        a, b, _ = process.month(1)
        first = c.execute("SELECT MIN(dated) FROM entries").fetchone()[0]
        wait = tally.waiting(c, "", db.today())
        cfg = db.get_setting(c, "tally")
        rows = []
        for f in c.execute("SELECT f.*, u.name who FROM tally_files f JOIN users u ON u.id = f.made_by ORDER BY f.id DESC LIMIT 120").fetchall():
            go, h = [], {"rev": f["rev"]}
            if f["status"] != "Cancelled":
                go += [{"name": "XML File", "slim": True, "url": f"/tally/{f['id']}.xml"}, {"name": "Summary", "slim": True, "url": f"/tally/{f['id']}.xlsx"}]
            if ed and f["status"] == "Made":
                go.append({"name": "Mark As Sent", "slim": True, "post": f"/tally/{f['id']}", "hide": {**h, "to": "Sent"}})
            if ed and f["status"] in ("Made", "Sent"):
                go += [{"name": "Confirmed By CA", "slim": True, "post": f"/tally/{f['id']}", "hide": {**h, "to": "Confirmed By CA"}, "fields": [{"n": "reason", "l": "Note", "max": 300}], "done": "Save"}, {"name": "Cancel File", "slim": True, "post": f"/tally/{f['id']}", "hide": {**h, "to": "Cancelled"}, "ask": "Its entries go into the next file. Cancel it only if it was not imported.", "fields": [{"n": "reason", "l": "Reason", "need": True}]}]
            s = json.loads(f["sums"])
            rows.append({"cells": [{"t": f["name"], "url": f"/tally/{f['id']}", "sub": f"{f['who']}, {show_date(f['made_at'][:10])}"}, len(json.loads(f["entries"])), rupees(s["Sales and other income"]), rupees(s["Purchases and expenses"]), {"pill": f["status"], "cls": "done" if f["status"] == "Confirmed By CA" else ""}, {"acts": go}]})
        fields = [{"n": "since", "l": "From", "t": "date", "v": max(a, first or a) if first else a, "need": True}, {"n": "upto", "l": "To", "t": "date", "v": b, "need": True}]
        return render_template("page.html", title="Copy To Tally", sub="Apex holds the official books. Your CA imports this file, and Tally keeps the numbers that Apex gave",
                               note="" if cfg["company"] else "Enter the name of the company in Tally under Ledger Names first, and agree the ledger names with your CA.", stats=[("Entries in no file yet", len(wait), None), ("The oldest is of", show_date(wait[0]["dated"]) if wait else "None", None)], acts=([{"name": "New File", "main": True, "post": "/tally/new", "fields": fields, "done": "Make File"}] if ed else []) + [{"name": "Ledger Names", "url": "/tally/names"}],
                               blocks=[{"head": "Files", "cols": [("File", "roomy"), ("Entries", "num"), ("Income", "num"), ("Expense", "num"), ("Status", ""), ("", "")], "rows": rows, "empty": ("No file yet", "The CA should first import one file of sample entries into a trial company in Tally, and confirm the totals.")}])

    @app.post("/tally/new")
    @need("tally.edit")
    def tally_new():
        return act(lambda: tally.make(con(), g.user, request.form), "File made. Send the XML file and the summary to your CA.", url_for("tally_page"))

    @app.post("/tally/<int:rid>")
    @need("tally.edit")
    def tally_move(rid):
        return act(lambda: tally.move(con(), g.user, rid, request.form), "Saved.", url_for("tally_page"))

    @app.get("/tally/<int:rid>")
    @need("books.view")
    def tally_one(rid):
        f = one(con(), "tally_files", rid, "file")
        s = json.loads(f["sums"])
        types = s.pop("types")
        return render_template("page.html", title=f["name"], sub="Compare these totals with Tally after the import", pill={"pill": f["status"]}, acts=[{"name": "Back To Files", "url": "/tally"}], hist=db.history(con(), "tally", rid),
                               blocks=[{"head": "Totals", "cols": [("", "roomy"), ("Amount", "num")], "rows": [{"cells": [k, rupees(v) or "₹ 0"]} for k, v in s.items()]}, {"head": "Vouchers", "cols": [("Type", "roomy"), ("Number", "num")], "rows": [{"cells": [k, v]} for k, v in types.items()]}])

    @app.get("/tally/<int:rid>.<ext>")
    @need("books.view")
    def tally_file(rid, ext):
        c, f = con(), one(con(), "tally_files", rid, "file")
        if f["status"] == "Cancelled" or ext not in ("xml", "xlsx"):
            raise Problem("This file is cancelled.")
        data = tally.xml(c, tally.entries_of(c, f)).encode() if ext == "xml" else tally.summary(c, f)
        return send_file(io.BytesIO(data), mimetype="application/xml" if ext == "xml" else XLSX, as_attachment=True, download_name=f"{f['name'].replace(',', '')}.{ext}")

    @app.route("/tally/names", methods=["GET", "POST"])
    @need("books.view")
    def tally_names():
        c, err, ed = con(), None, can(g.user, "tally.edit")
        if request.method == "POST" and ed:
            try:
                tally.save_names(c, g.user, request.form.get("company"), zip(request.form.getlist("code"), request.form.getlist("name"), strict=False))
                flash("Saved.", "ok")
                return redirect(url_for("tally_page"))
            except Problem as e:
                err = str(e)
        nm, cfg = tally.names(c), db.get_setting(c, "tally")
        typed = dict(zip(request.form.getlist("code"), request.form.getlist("name"), strict=False)) if err else {}
        rows = [{"cells": [{"t": a["name"], "sub": str(a["code"])}, {"field": "name", "v": typed.get(str(a["code"]), nm[a["code"]]), "label": f"Ledger for {a['name']}", "kind": "text", "max": 100, "hide": {"code": a["code"]}} if ed else nm[a["code"]]]} for a in c.execute("SELECT * FROM accounts ORDER BY code").fetchall()]
        b = {"head": "Ledger names in Tally", "more": "Customers and vendors go under their own names", "cols": [("Account in Apex", "roomy"), ("Ledger in Tally", "")], "rows": rows}
        if ed:
            b |= {"post": url_for("tally_names"), "done": "Save Ledger Names", "fields": [{"n": "company", "l": "Name of the company in Tally, exactly as it is there", "v": request.form.get("company") if err else cfg["company"], "max": 100}]}
        return render_template("page.html", title="Ledger Names", sub="Agree these with your CA before the first file", err=err, acts=[{"name": "Back To Files", "url": "/tally"}], blocks=[b]), 400 if err else 200

    # ---------------- profit by project and by segment
    @app.get("/accounts/projects")
    @need("books.view")
    def profit_projects():
        c, by = con(), request.args.get("by", "project")
        rows, t = [], {}
        keys = ("order", "done", "billed", "cost", "to_come")
        for p in c.execute("SELECT p.*, c.name cust FROM projects p JOIN customers c ON c.id = p.customer_id WHERE p.status NOT IN ('Cancelled') AND p.kind <> 'Internal' ORDER BY p.status <> 'Live', p.id DESC").fetchall():
            m = ready.profit(c, p)
            if not any(m[k] for k in ("order", "billed", "cost")):
                continue
            o = c.execute("SELECT sector, known FROM opps WHERE ordered = ? AND ordered <> ''", (p["ext"] or "-",)).fetchone()
            seg = {"sector": (o and o["sector"]) or "Not entered", "known": ("Existing customer" if o["known"] else "New customer") if o else "Not entered"}.get(by)
            if seg is None:
                rows.append({"cells": [{"t": p["title"], "url": f"/projects/{p['id']}/profit", "sub": p["cust"]}, *[rupees(m[k]) for k in keys], rupees(m["now"]), rupees(m["at_end"]) if m["order"] else "", points(m["at_end"], m["order"], m["decided"])]})
            x = t.setdefault(seg, dict.fromkeys((*keys, "now", "at_end", "decided", "n"), 0))
            for k in (*keys, "now", "at_end", "decided"):
                x[k] += m[k]
            x["n"] += 1
        if by in ("sector", "known"):
            rows = [{"cells": [{"t": k, "sub": f"{x['n']} {'project' if x['n'] == 1 else 'projects'}"}, *[rupees(x[j]) for j in keys], rupees(x["now"]), rupees(x["at_end"]), points(x["at_end"], x["order"], x["decided"])]} for k, x in sorted(t.items(), key=lambda z: -z[1]["order"])]
        elif rows:
            x = t[None]
            rows.append({"cls": "total", "cells": ["Total", *[rupees(x[k]) for k in keys], rupees(x["now"]), rupees(x["at_end"]), ""]})
        free = salaries_left(c)
        return render_template("page.html", title="Profit By Project", sub="Contract, work and cost of each project, without GST. People are counted by days at the day rate, which the books do not hold", tabs=[("Profit And Loss", "/accounts", False), ("By Project", "/accounts/projects", by == "project"), ("By Sector", "/accounts/projects?by=sector", by == "sector"), ("New And Existing Customers", "/accounts/projects?by=known", by == "known")],
                               note=f"Salaries in the books of this year that no day at a site explains: {rupees(free)}. They are a cost of the Company and not of a project." if free > 0 and by == "project" else "",
                               blocks=[{"cols": [("Project" if by == "project" else "Segment", "roomy"), ("Contract", "num"), ("Work done", "num"), ("Billed", "num"), ("Cost so far", "num"), ("Committed", "num"), ("Profit now", "num"), ("At completion", "num"), ("Margin", "num")], "rows": rows, "empty": ("No projects yet", "")}])

    def points(v, order, decided):
        return {"t": f"{v * 100 / order:.1f}%", "sub": f"Decided {decided * 100 / order:.1f}%"} if order else ""

    def salaries_left(c):
        from . import site
        a = books.year_start(db.today())
        t = books.totals(c, a, db.today())
        paid = sum(sum(t.get(k, {}).values()) for k in (5001, 5003))
        return paid - sum(site.cost_of_days(c, r[0], a, db.today())[1] for r in c.execute("SELECT DISTINCT project_id FROM attendance").fetchall())

    @app.get("/projects/<int:rid>/profit")
    @need("ready.view")
    def project_profit(rid):
        c, p = con(), one(con(), "projects", rid, "project")
        m, rates = ready.profit(c, p), can(g.user, "rates.view")
        add_ = lambda name, v, url="": {"cells": [{"t": name, "url": url} if url else name, rupees(v) or "₹ 0"]}  # noqa: E731
        cost = [add_(n, v) for n, v in sorted(m["groups"].items())]
        cost += [add_(f"Our people, {m['days']:g} days at the day rate", m["people"])] if rates and m["days"] else [add_("Our people, by days", m["people"])] if m["people"] else []
        cost += [add_("Less: to be recovered from subcontractors", -m["back"], f"/subcontracting/recoveries?project={rid}")] if m["back"] else []
        low = ready.low(c, p)
        return head(rid, "money", note=f"The expected margin is {low[0]} points, {rupees(low[1])}, below the margin decided." if low else "", stats=[("Contract", rupees(m["order"]), None), ("Work done", rupees(m["done"]), f"/projects/{rid}/progress"), ("Billed", rupees(m["billed"]), f"/projects/{rid}/money"), ("Cost so far", rupees(m["cost"]), None), ("Profit now", rupees(m["now"]), None), ("At completion", rupees(m["at_end"]), None)],
                    blocks=[{"head": "Income", "cols": [("", "roomy"), ("Amount", "num")], "rows": [add_("Sales order", m["order"] - m["extra"]), add_("Variation orders", m["extra"]), add_("Work done and not billed", m["to_bill"]), add_("To be received on bills", m["due"])]},
                            {"head": "Cost in the books", "cols": [("", "roomy"), ("Amount", "num")], "rows": [*cost, {"cls": "total", "cells": ["Cost so far", rupees(m["cost"])]}]},
                            {"head": "Committed", "cols": [("", "roomy"), ("Amount", "num")], "rows": [add_("Vendor POs not billed yet", m["mat_to_come"], f"/deliveries?project={rid}"), add_("Work orders not billed yet", m["sub_to_come"], f"/projects/{rid}/subcontractors"), add_("Budget, from the margin decision", m["budget"]), add_("Expected cost at completion", m["likely_all"])]}])


