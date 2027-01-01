"""Pages for subcontractors and site expenses, of one project and of all. The rules live in subcon.py and expense.py."""
from flask import abort, flash, g, redirect, render_template, request, url_for

from . import bill, books, db, expense, files, sales, subcon
from .access import can
from .db import Problem
from .pages_work import project_tabs, the_project
from .rules.pricing import LINES
from .web import alone, act, app_config, con, need, official, rid_of, rupees


def add(app):
    @app.get("/projects/<int:rid>/subcontractors")
    @need("buy.view")
    def project_subcon(rid):
        p, cust = the_project(rid)
        rows = subcon.work_orders(con(), rid)
        return render_template("subcon.html", p=p, cust=cust, tabs=project_tabs(p, "subcon"), rows=rows, sums=_sums(rows), advance=subcon.advances(con(), rid))

    @app.get("/subcontractors")
    @need("buy.view")
    def subcontractors():
        from core import modules
        rows = subcon.work_orders(con())
        if request.args.get("s") != "all":                        # finished, billed and paid in full, with nothing held
            rows = [r for r in rows if r["status"] not in ("Received", "Closed") or r["to_bill"] or r["payable"] or r["held"]]
        return render_template("subcon.html", p=None, rows=rows, sums=_sums(rows), s=request.args.get("s"), links=not modules.of_path("/projects"))

    def _sums(rows):
        return {k: sum(r[k] for r in rows) for k in ("value", "measured", "billed", "to_bill", "payable", "held")}

    # ---------------- site expenses
    def only():
        """A Site Engineer sees only the expenses that they entered or paid."""
        return g.user["id"] if g.user["role"] == "Site Engineer" else None

    def payers():
        me = [(g.user["id"], f"{g.user['name']} (to be reimbursed)")]
        others = [] if only() else [(u["id"], f"{u['name']} (to be reimbursed)") for u in con().execute("SELECT id, name FROM users WHERE active = 1 AND id <> ? ORDER BY name", (g.user["id"],))]
        return ([(f"acct:{a}", books.one_account(con(), a)["name"]) for a in (2401, 2402, 2403)] if can(g.user, "pay.edit") else []) + me + others

    @app.route("/projects/<int:rid>/expenses", methods=["GET", "POST"])
    @need("expense.view")
    def project_expenses(rid):
        p, cust = the_project(rid)
        c, err = con(), None
        if request.method == "POST":
            if not can(g.user, "expense.add"):
                abort(403)
            try:
                if str(request.form.get("paid_by")).startswith("acct:"):
                    if not can(g.user, "pay.edit"):
                        raise Problem("Your role is not authorised to record payments. Select the employee who paid.")
                    papers(None)
                    mid, wait = expense.pay_now(c, g.user, rid, request.form)
                    papers("money", mid)
                    flash("Entered. It requires approval by a second person before payment is released." if wait else "Expense saved and posted to the project.", "ok")
                else:
                    papers(None)
                    papers("expense", expense.claim(c, g.user, rid, request.form, any_person=not only()))
                    flash("Expense entered. It is posted to the project after approval by a second person.", "ok")
                return redirect(url_for("project_expenses", rid=rid))
            except Problem as e:
                err = str(e)
        rows = expense.of_project(c, rid, only())
        shown = [{"cells": [{"t": n, "url": u if can(g.user, "books.view") or not u.startswith("/money/") else "", "sub": db_day(d)}, {"t": note, "sub": official(head)}, who, {"pill": st}, rupees(v)]} for d, n, u, head, note, who, st, v in rows]
        lines = [(k, LINES[k]) for k in p["lines"].split(",") if k in LINES]
        return render_template("expenses.html", p=p, cust=cust, tabs=project_tabs(p, "expenses"), rows=shown, err=err, v=request.form if err else {"dated": db.today(), "paid_by": g.user["id"], "mode": "UPI"},
                               heads=[(a["code"], a["name"]) for a in expense.heads(c, p)], lines=lines if len(lines) > 1 else [], payers=payers(), modes=bill.MODES,
                               total=sum(r[7] for r in rows if r[6] in ("Paid", "Posted"))), 400 if err else 200

    def papers(kind, rid=0):
        """The bill photo that came with the form. Checked with kind None before anything is saved, so a wrong file does not leave an expense without it."""
        got = [f for f in request.files.getlist("file") if f.filename]
        if kind is None:
            if len(got) > files.MOST:
                raise Problem(f"One record can hold {files.MOST} files.")
            for f in got:
                files.check(f.filename, f.read())
                f.seek(0)
        elif got:
            files.add(con(), g.user, app_config("DATA"), kind, rid, [(f.filename, f.read()) for f in got])

    def db_day(d):
        return sales.show_date(d)

    @app.get("/expenses")
    @need("expense.view")
    def expenses():
        if rid_of(request.args.get("project")):                    # Enter Expense, with the project selected
            return redirect(url_for("project_expenses", rid=rid_of(request.args.get("project"))) + "#enter")
        c, s = con(), request.args.get("s") or "Open"
        find = {"Open": "(x.status = 'Waiting For Approval' OR x.status = 'Posted' AND COALESCE(m.status, '') <> 'Posted')", "All": "1"}
        if s not in find:
            abort(404)
        rows = c.execute(expense.FIND + f"WHERE {find[s]} AND (? IS NULL OR ? IN (x.paid_by, x.entered_by)) ORDER BY x.dated DESC, x.id DESC LIMIT 300", (only(), only())).fetchall()  # noqa: S608 - one of two fixed conditions
        due = {}
        for x in c.execute(expense.FIND + f"WHERE {expense.UNPAID} ORDER BY u.name, x.dated, x.id").fetchall() if can(g.user, "pay.edit") else []:  # noqa: S608 - a fixed condition
            due.setdefault((x["paid_by"], x["who"]), []).append(x)
        shown = [{"cells": [{"t": x["number"], "url": url_for("expense_one", rid=x["id"]), "sub": db_day(x["dated"])}, x["proj"], {"t": x["note"], "sub": official(x["head"])}, x["who"], {"pill": expense.shown(x)}, rupees(x["amount"])]} for x in rows]
        return render_template("expenses_all.html", rows=shown, s=s, due=due, modes=bill.MODES, accts=[(a, books.one_account(c, a)["name"]) for a in bill.ACCOUNTS],
                               projects=c.execute("SELECT id, title, number FROM projects WHERE status IN ('Live', 'Handed Over') ORDER BY title").fetchall())

    @app.get("/expenses/<int:rid>")
    @need("expense.view")
    def expense_one(rid):
        c = con()
        x = c.execute(expense.FIND + "WHERE x.id = ?", (rid,)).fetchone()
        if not x or (only() and only() not in (x["paid_by"], x["entered_by"])):
            raise db.Missing("That expense was not found.")
        names = {u["id"]: u["name"] for u in c.execute("SELECT id, name FROM users")}
        senior = expense.needs_senior(c, x)
        return render_template("expense.html", x=x, st=expense.shown(x), names=names, senior=senior,
                               may=x["status"] == "Waiting For Approval" and can(g.user, "expense.approve") and expense.may_decide(g.user, x) and (not senior or g.user["role"] in expense.SENIOR),
                               papers=files.of(c, "expense", rid).get(rid, []), hist=db.history(c, "expense", rid), entries=c.execute("SELECT * FROM entries WHERE kind = 'expense' AND ref_id = ? ORDER BY id", (rid,)).fetchall())

    @app.post("/expenses/<int:rid>/decide")
    @need("expense.add")
    def expense_decide(rid):
        x, to = sales.one(con(), "expenses", rid, "expense"), request.form.get("to")
        own = to == "Refused" and g.user["id"] in (x["entered_by"], x["paid_by"])        # a person may withdraw their own
        if not (own or can(g.user, "expense.approve" if to != "Reversed" else "pay.edit")):
            abort(403)
        return act(lambda: alone("payment") or expense.decide(con(), g.user, rid, request.form), lambda to: {"Posted": "Approved and posted to the project.", "Refused": "Not approved.", "Reversed": "Reversed."}[to], url_for("expense_one", rid=rid))

    @app.post("/expenses/reimburse")
    @need("pay.edit")
    def expense_pay():
        return act(lambda: alone("payment") or expense.reimburse(con(), g.user, request.form, request.form.getlist("claim")),
                   lambda r: "Entered. It requires approval by a second person before payment is released." if r[1] else "Reimbursement saved and posted to the accounts.", url_for("expenses"))
