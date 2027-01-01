"""Pages for invoices, receipts, payments and the accounts. Rules live in bill.py and books.py."""
import csv
import io
import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal

from flask import Response, abort, current_app, flash, g, jsonify, redirect, render_template, request, url_for
from openpyxl import load_workbook

from . import bill, books, db, desk, expected, export, files, plan, printing, sales, tax
from .access import can
from .books import ALL, HQ
from .db import Problem
from .pages_work import grid_rows, live_projects, pdf, project_tabs, the_project
from .rules import importer
from .rules.calc import D0, STATES, fmt_inr, to_dec
from .rules.pricing import paise
from .sales import show_date
from .web import alone, act, con, like, listing, need, own_args, rid_of, rupees
from .words import official



def amt(p):
    """A figure in a report. Below zero in brackets is easy to miss on screen, so a minus is used."""
    return "" if not p else fmt_inr(Decimal(p) / 100)


def month_last(d):
    return (d.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def period():
    """From and to, from the address, or this financial year so far."""
    upto = sales.day(request.args.get("to") or db.today(), "To")
    since = sales.day(request.args.get("from") or books.year_start(upto), "From")
    return since, sales.day(upto, "To", not_before=since)


def report(here, title, sub, blocks, since=None, upto=None, note="", **more):
    """One page for every report. blocks: [(heading, columns, rows)]. With ?as=xlsx the same rows go to Excel."""
    if request.args.get("as") == "xlsx":
        co = db.get_setting(con(), "company")["name"]
        data = export.book([(h or title, [f"{co}: {title}", sub, *([note] if note else [])], [c[0] for c in cols], [r["cells"] for r in rows]) for h, cols, rows in blocks])
        name = re.sub(r"[^A-Za-z0-9 ,.()-]", "", title)
        current_app.config["TRADE"].exported(g.user, f"{title}, {sub}")
        return Response(data, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="Apex {name} {upto or db.today()}.xlsx"'})
    return render_template("report.html", title=title, sub=sub, blocks=blocks, since=since, upto=upto, note=note, args=own_args(), **more)


def add(app):  # noqa: C901 - one flat list of routes
    # ---------------- project money and invoices
    @app.get("/projects/<int:rid>/money")
    @need("bills.view")
    def project_money(rid):
        p, cust = the_project(rid)
        c = con()
        inv = c.execute("SELECT * FROM invoices WHERE project_id = ? AND status <> 'Cancelled' ORDER BY id DESC", (rid,)).fetchall()
        orders = c.execute("SELECT o.*, v.name vend FROM pos o JOIN vendors v ON v.id = o.vendor_id WHERE o.project_id = ? AND o.status <> 'Cancelled' ORDER BY o.id DESC", (rid,)).fetchall() if can(g.user, "buy.view") else []
        cost = c.execute("SELECT a.code, a.name, l.line, SUM(l.amount) v FROM entry_lines l JOIN accounts a ON a.code = l.account WHERE l.project_id = ? AND (a.type = 'Expense' OR (? AND a.code BETWEEN 2001 AND 2071)) GROUP BY a.code, l.line HAVING v <> 0 ORDER BY a.code", (rid, p["kind"] == "Internal")).fetchall() if can(g.user, "cost.view") else []
        return render_template("project_money.html", p=p, cust=cust, m_=plan.money_of(c, p), inv=inv, orders=orders, cost=cost, held=sum(bill.advance_held(c, rid).values()), tabs=project_tabs(p, "money"), modes=bill.MODES, accts=[(a, books.one_account(c, a)["name"]) for a in bill.ACCOUNTS])

    @app.post("/projects/<int:rid>/refund")
    @need("pay.edit")
    def project_refund(rid):
        return act(lambda: alone("payment") or bill.refund(con(), g.user, rid, request.form), lambda r: "Entered. It requires approval by a second person before payment is released." if r[1] else "Refund recorded and posted to the accounts.", url_for("project_money", rid=rid))

    @app.get("/invoices")
    @need("bills.view")
    def invoices():
        q, s = request.args.get("q", ""), request.args.get("status", "Outstanding")
        left = "(SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE doc_kind = 'invoice' AND doc_id = v.id AND account = 2301)"
        rows, pg = listing(f"SELECT v.*, p.title proj, c.name cust, {left} owed FROM invoices v JOIN projects p ON p.id = v.project_id JOIN customers c ON c.id = p.customer_id WHERE (? = 'All' OR (? = 'Drafts' AND v.status = 'Draft') OR (? = 'Issued' AND v.status = 'Issued') "  # noqa: S608 - fixed text
                           f"OR (? = 'Outstanding' AND v.status = 'Issued' AND {left} > 0)) AND (COALESCE(v.number, '') LIKE ? ESCAPE '\\' OR p.title LIKE ? ESCAPE '\\' OR c.name LIKE ? ESCAPE '\\')", (s, s, s, s, like(q), like(q), like(q)), "CASE v.status WHEN 'Draft' THEN 0 ELSE 1 END, v.id DESC")
        out = []
        for v in rows:
            owed = v["owed"] if v["kind"] == "Invoice" else 0
            out.append({"cells": [{"t": v["number"] or "Draft", "url": url_for("invoice", rid=v["id"]), "sub": v["kind"]}, {"t": v["proj"], "sub": v["cust"]}, show_date(v["dated"]), {"pill": desk._due(v["due"])[0], "cls": "late"} if owed > 0 and v["due"] < db.today() else show_date(v["due"]) if v["kind"] == "Invoice" else "",
                                  {"pill": v["status"]}, rupees(v["taxable"]), rupees(v["grand"]), rupees(owed) if owed else ""]})
        return render_template("invoices.html", rows=out, cols=[("Invoice", ""), ("Project", "roomy"), ("Dated", "nowrap"), ("Due", "nowrap"), ("Status", ""), ("Excluding GST", "num"), ("Total", "num"), ("Receivable", "num")], pg=pg, q=q, s=s, statuses=["Outstanding", "Drafts", "Issued", "All"],
                               waiting=[(p[0], p[1], rupees(p[2])) for p in _to_bill()] if can(g.user, "bills.draft") else [])

    def _to_bill():
        out = []
        for p in con().execute("SELECT * FROM projects WHERE status IN ('Live', 'Handed Over') ORDER BY handover").fetchall():
            v = sum(max(0, plan.worth(o, o["done"]) - plan.worth(o, o["billed"])) for o in plan.order_lines(con(), p["id"]))
            if v:
                out.append((p["id"], p["title"], v))
        return out

    def invoice_form(p, v0):
        c, err = con(), None
        if request.method == "POST":
            if not can(g.user, "bills.draft"):
                abort(403)
            try:
                vid = bill.save_invoice(c, g.user, p["id"], request.form, grid_rows(("order_line_id", "hsn", "qty")), v0["id"] if v0 else None)
                flash("Draft saved. Check it, then issue it.", "ok")
                return redirect(url_for("invoice", rid=vid))
            except Problem as e:
                err = str(e)
        lines, typed = plan.order_lines(c, p["id"]), {}
        if err:
            typed = {a: (h, q) for a, h, q in zip(request.form.getlist("order_line_id"), request.form.getlist("hsn"), request.form.getlist("qty"), strict=False)}
            v = request.form
        elif v0:
            old = bill.lines_of(c, v0["id"])
            typed = {str(x["order_line_id"]): (x["hsn"], x["qty"]) for x in old}
            v = {**dict(v0), "pos": json.loads(v0["customer"])["pos"], "retention_pct": f"{(to_dec(v0['retention']) * 100 / v0['taxable']).quantize(to_dec('0.01')).normalize():f}" if v0["taxable"] else "0", "advance": f"{v0['advance'] / 100:.2f}" if v0["advance"] else "",
                 "supply": next((x["account"] for x in old if x["line"] != "co"), 3001)}
        else:
            cust = sales.one(c, "customers", p["customer_id"], "customer")
            typed = {str(o["id"]): (o["hsn"] or _last_hsn(c, o), f"{o['done'] - o['billed']:f}" if o["done"] > o["billed"] else "") for o in lines}
            before = c.execute("SELECT customer FROM invoices WHERE project_id = ? AND kind = 'Invoice' AND status = 'Issued' ORDER BY id DESC LIMIT 1", (p["id"],)).fetchone()
            v = {"dated": db.today(), "due": (date.today() + timedelta(days=p["pay_days"])).isoformat(), "pos": json.loads(before["customer"])["pos"] if before else cust["state_code"], "retention_pct": p["retention_pct"], "supply": 3001, "retention_due": (plan.D(p["handover"]) + timedelta(days=365)).isoformat() if to_dec(p["retention_pct"]) else "", "note": ""}
        return render_template("invoice_form.html", p=p, v0=v0, v=v, lines=lines, typed=typed, err=err, held=sum(bill.advance_held(c, p["id"]).values()), supplies=bill.SUPPLIES), 400 if err else 200

    def _last_hsn(c, o):
        r = c.execute("SELECT l.hsn FROM invoice_lines l JOIN order_lines x ON x.id = l.order_line_id WHERE x.descr = ? AND l.hsn <> '' ORDER BY l.id DESC LIMIT 1", (o["descr"],)).fetchone()
        return r[0] if r else ""

    @app.route("/projects/<int:rid>/bill", methods=["GET", "POST"])
    @need("bills.draft")
    def invoice_new(rid):
        p = plan.live(con(), rid, ended=True)
        if p["kind"] != "Order":
            raise Problem("This project has no sales order, so there is nothing to bill yet.")
        return invoice_form(p, None)

    @app.route("/invoices/<int:rid>/edit", methods=["GET", "POST"])
    @need("bills.draft")
    def invoice_edit(rid):
        v = sales.one(con(), "invoices", rid, "invoice")
        if v["status"] != "Draft" or v["kind"] != "Invoice":
            return redirect(url_for("invoice", rid=rid))
        return invoice_form(sales.one(con(), "projects", v["project_id"], "project"), v)

    @app.get("/invoices/<int:rid>")
    @need("bills.view")
    def invoice(rid):
        c = con()
        v = sales.one(c, "invoices", rid, "invoice")
        p, lines = sales.one(c, "projects", v["project_id"], "project"), bill.lines_of(c, rid)
        left = {k: sum(books.owed(c, k, rid, (a,)).values()) for k, a in (("invoice", books.CUSTOMERS), ("retention", books.RETENTION))} if v["status"] == "Issued" and v["kind"] == "Invoice" else {}
        cust = json.loads(v["customer"])
        return render_template("invoice.html", company_bank=db.get_setting(c, "company")["bank"], v=v, p=p, cust=cust, lines=lines, left=left, table=books.gst([(x["amount"], x["gst_pct"]) for x in lines], not v["igst"])[3], stop=bill.not_ready(c, v, lines) if v["status"] == "Draft" else [],
                               notes=c.execute("SELECT * FROM invoices WHERE against_id = ? AND status <> 'Cancelled' ORDER BY id", (rid,)).fetchall(), against=c.execute("SELECT * FROM invoices WHERE id = ?", (v["against_id"] or 0,)).fetchone(), credited=bill.credited(c, rid),
                               paid=c.execute("SELECT m.*, x.amount part FROM money_for x JOIN moneys m ON m.id = x.money_id WHERE x.doc_kind IN ('invoice', 'retention') AND x.doc_id = ? ORDER BY m.id", (rid,)).fetchall(),
                               entries=c.execute("SELECT * FROM entries WHERE kind = 'invoice' AND ref_id = ? ORDER BY id", (rid,)).fetchall() if can(g.user, "books.view") else [], hist=db.history(c, "invoice", rid))

    @app.post("/invoices/<int:rid>/issue")
    @need("bills.edit")
    def invoice_issue(rid):
        return act(lambda: bill.issue(con(), g.user, rid, request.form), lambda no: f"Issued as {no}, and posted to the accounts.", url_for("invoice", rid=rid))

    @app.post("/invoices/<int:rid>/drop")
    @need("bills.draft")
    def invoice_drop(rid):
        return act(lambda: bill.drop(con(), g.user, rid, request.form.get("rev")), "Draft cancelled.", url_for("invoice", rid=rid))

    @app.post("/invoices/<int:rid>/credit")
    @need("bills.edit")
    def invoice_credit(rid):
        return act(lambda: bill.save_credit(con(), g.user, rid, request.form, grid_rows(("pos", "qty", "amount"))), "Credit note drafted. Check it, then issue it.", lambda out: url_for("invoice", rid=out or rid))

    @app.get("/invoices/<int:rid>/pdf")
    @need("bills.view")
    def invoice_pdf(rid):
        c = con()
        v = sales.one(c, "invoices", rid, "invoice")
        p, lines = sales.one(c, "projects", v["project_id"], "project"), bill.lines_of(c, rid)
        against = c.execute("SELECT number, dated FROM invoices WHERE id = ?", (v["against_id"] or 0,)).fetchone()
        cust, company = json.loads(v["customer"]), db.get_setting(c, "company")
        inter = bill.between_states(v, company, cust)
        table = books.gst([(x["amount"], x["gst_pct"]) for x in lines], not inter)[3]
        return pdf(printing.invoice(v, lines, table, inter, p, cust, company, db.get_setting(c, "invoice_terms"), against), v["number"] or "Draft")

    @app.get("/invoices/<int:rid>/einvoice")
    @need("bills.edit")
    def invoice_file(rid):
        v = sales.one(con(), "invoices", rid, "invoice")
        try:
            data = bill.einvoice(con(), v)
        except Problem as e:
            flash(str(e), "bad")
            return redirect(url_for("invoice", rid=rid))
        return Response(json.dumps(data, ensure_ascii=False, indent=1), mimetype="application/json", headers={"Content-Disposition": f'attachment; filename="einvoice-{v["number"].replace("/", "-")}.json"'})

    @app.post("/invoices/<int:rid>/reply")
    @need("bills.edit")
    def invoice_reply(rid):
        def go():
            f = request.files.get("file")
            if not f or not f.filename:
                raise Problem("Choose the file you downloaded from the portal.")
            return bill.read_reply(con(), g.user, rid, f.read(bill.REPLY + 1))
        return act(go, "The invoice reference number and QR code are saved, and print on the invoice.", url_for("invoice", rid=rid))

    # ---------------- receipts and payments
    def money_list(side):
        q, s, party = request.args.get("q", ""), request.args.get("status", "All"), request.args.get("party", "")
        party = party if party in ("trade", "other") else ""
        rows, pg = listing("SELECT m.*, COALESCE(c.name, v.name, m.note) who, u.name by_ FROM moneys m LEFT JOIN customers c ON m.party_kind = 'customer' AND c.id = m.party_id LEFT JOIN vendors v ON m.party_kind = 'vendor' AND v.id = m.party_id JOIN users u ON u.id = m.entered_by "
                           "WHERE m.kind = ? AND (? = 'All' OR m.status = ?) AND (? = '' OR (? = 'trade') = (m.party_kind IN ('customer', 'vendor'))) AND (m.number LIKE ? ESCAPE '\\' OR m.ref LIKE ? ESCAPE '\\' OR COALESCE(c.name, v.name, m.note) LIKE ? ESCAPE '\\')", (side, s, s, party, party, like(q), like(q), like(q)), "m.dated DESC, m.id DESC")
        out = [{"cells": [{"t": m["number"], "url": url_for("money", rid=m["id"])}, m["who"], show_date(m["dated"]), m["mode"], m["ref"], {"pill": m["status"]}, rupees(m["amount"])]} for m in rows]
        return render_template("moneys.html", side=side, party=party, rows=out, cols=[(side, ""), ("Received from" if side == "Receipt" else "Paid to", ""), ("Date", "nowrap"), ("Payment Mode", ""), ("Reference", ""), ("Status", ""), ("Amount", "num")], pg=pg, q=q, s=s,
                               statuses=["All", "Waiting For Approval", "Posted", "Reversed"] if side == "Payment" else ["All", "Posted", "Reversed"])

    @app.get("/receipts")
    @need("books.view")
    def receipts():
        return money_list("Receipt")

    @app.get("/payments")
    @need("books.view")
    def payments():
        return money_list("Payment")

    def money_form(side):
        c, err, f = con(), None, request.form
        office = request.values.get("office") == "yes"
        if request.method == "POST":
            try:
                docs = [(k, sales.as_id(i, "Bill"), v) for k, i, v in ((r["doc_kind"], r["doc_id"], r["pay"]) for r in grid_rows(("doc_kind", "doc_id", "pay"))) if str(v).strip()] if not office else []
                spends = [r for r in grid_rows(("account_row", "line", "spend_project", "amount_row")) if r["account_row"] or str(r["amount_row"]).strip()] if office else []
                spends = [{"account": r["account_row"], "line": r["line"], "project_id": r["spend_project"], "amount": r["amount_row"]} for r in spends]
                if office and not spends:
                    raise Problem(f"Enter the purpose of the {side.lower()} in at least one row.")
                alone("payment")
                mid, wait = bill.save_money(c, g.user, side, f, docs, spends)
                flash("Entered. It requires approval by a second person before payment is released." if wait else f"{side} saved and posted to the accounts.", "ok")
                return redirect(url_for("money", rid=mid))
            except Problem as e:
                err = str(e)
        pid = rid_of(request.values.get("party_id"))
        table = "customers" if side == "Receipt" else "vendors"
        who = c.execute(f"SELECT * FROM {table} WHERE id = ?", (pid,)).fetchone()  # noqa: S608 - one of two fixed names
        docs = bill.open_docs(c, side, pid) if who else []
        typed = {(k, i): v for k, i, v in zip(f.getlist("doc_kind"), f.getlist("doc_id"), f.getlist("pay"), strict=False)} if err else {}
        mine = [(r["id"], r["title"]) for r in c.execute("SELECT id, title FROM projects WHERE customer_id = ? AND status <> 'Closed' ORDER BY id DESC", (pid,))] if side == "Receipt" else live_projects()
        spend_rows = []
        if err and office:
            spend_rows = [dict(zip(("account", "line", "project_id", "amount"), r, strict=True)) for r in zip(f.getlist("account_row"), f.getlist("line"), f.getlist("spend_project"), f.getlist("amount_row"), strict=False)]
        return render_template("money_form.html", side=side, office=office, who=who, docs=docs, typed=typed, err=err, v=f if err else {"dated": db.today(), "account": 2402, "mode": "Bank transfer"}, modes=bill.MODES, accts=[(a, books.one_account(c, a)["name"]) for a in bill.ACCOUNTS], projects=mine,
                               parties=[(r["id"], r["name"]) for r in c.execute(f"SELECT id, name FROM {table} WHERE active = 1 OR id = ? ORDER BY name", (pid,))], advance=bill.advance_left(c, side, pid) if who else 0,  # noqa: S608
                               spend_rows=spend_rows or [{"line": HQ}], accounts=office_accounts() if office else [], all_projects=live_projects(), lines=ALL, limit=g.limits["pay_value"]), 400 if err else 200

    @app.post("/vendors/<int:rid>/refund")
    @need("pay.edit")
    def vendor_refund(rid):
        return act(lambda: alone("payment") or bill.vendor_refund(con(), g.user, rid, request.form), "Vendor refund recorded and posted to the accounts.", url_for("vendor_tax") if request.form.get("back") == "tax" else url_for("vendor", rid=rid))

    @app.route("/receipts/new", methods=["GET", "POST"])
    @need("pay.edit")
    def receipt_new():
        return money_form("Receipt")

    @app.route("/payments/new", methods=["GET", "POST"])
    @need("pay.edit")
    def payment_new():
        return money_form("Payment")

    @app.get("/money/<int:rid>")
    @need("books.view")
    def money(rid):
        c = con()
        m = sales.one(c, "moneys", rid, "payment")
        g.menu_key = m["kind"].lower() + "s"
        who = c.execute(f"SELECT id, name FROM {'customers' if m['party_kind'] == 'customer' else 'vendors'} WHERE id = ?", (m["party_id"] or 0,)).fetchone()  # noqa: S608 - one of two fixed names
        rows = []
        for r in c.execute("SELECT x.*, a.name acct FROM money_for x LEFT JOIN accounts a ON a.code = x.account WHERE x.money_id = ? ORDER BY x.id", (rid,)):
            k, i = r["doc_kind"], r["doc_id"]
            if k in ("invoice", "retention"):
                d = sales.one(c, "invoices", i, "invoice")
                cell = {"t": d["number"] + (" retention" if k == "retention" else ""), "url": url_for("invoice", rid=i)}
            elif k in ("vbill", "vretention"):
                d = sales.one(c, "vbills", i, "bill")
                cell = {"t": d["bill_no"] + (" retention" if k == "vretention" else ""), "url": url_for("vbill", rid=i)}
            elif k == "spend":
                cell = {"t": r["acct"], "sub": ALL.get(r["line"], "")}
            elif k == "refund" and not i:
                cell = "Advance refunded by vendor"
            elif k == "refund":
                pr = sales.one(c, "projects", i, "project")
                cell = {"t": f"Advance refunded, {pr['title']}", "url": url_for("project_money", rid=i)}
            elif k == "advance":
                pr = c.execute("SELECT title FROM projects WHERE id = ?", (i or 0,)).fetchone()
                cell = f"Advance held for {pr['title']}" if r["amount"] > 0 else "Advance adjusted"
            else:
                cell = "Opening balance"
            rows.append({"cells": [cell, rupees(r["amount"])]})
        names = {u["id"]: u["name"] for u in c.execute("SELECT id, name FROM users")}
        return render_template("money.html", papers=files.of(c, "money", rid).get(rid, []), m_=m, who=who, rows=rows, names=names, acct=books.one_account(c, m["account"])["name"], entries=c.execute("SELECT * FROM entries WHERE kind = 'money' AND ref_id = ? ORDER BY id", (rid,)).fetchall(), hist=db.history(c, "money", rid))

    @app.post("/money/<int:rid>/decide")
    @need("pay.edit")
    def money_decide(rid):
        return act(lambda: alone("payment") or bill.decide_money(con(), g.user, rid, request.form), lambda to: f"{official(to)}.", url_for("money", rid=rid))

    @app.get("/cash")
    @need("books.view")
    def cash():
        c = con()
        rows, later, held = expected.forecast(c)
        shown = [(k, n, side) for k, n, side in expected.KINDS if any(r["by"][k] for r in rows) or later["by"][k]]
        short = lambda v: rupees(round(v / 100) * 100)  # noqa: E731 - whole rupees
        return render_template("cash.html", short=short, rows=rows, later=later, held=held, kinds=shown, now=books.cash_now(c), low=min(rows, key=lambda r: r["left"]), planned=expected.planned(c), every=list(expected.EVERY),
                               waiting=c.execute("SELECT COALESCE(SUM(amount), 0) FROM moneys WHERE kind = 'Payment' AND status = 'Waiting For Approval'").fetchone()[0])

    @app.post("/cash/planned")
    @need("books.edit")
    def cash_planned():
        return act(lambda: expected.save(con(), g.user, request.form), "Planned item added to the forecast.", url_for("cash") + "#planned")

    @app.post("/cash/planned/<int:rid>/remove")
    @need("books.edit")
    def cash_planned_remove(rid):
        return act(lambda: expected.remove(con(), g.user, rid), "Planned item removed.", url_for("cash") + "#planned")

    # ---------------- accounts
    @app.get("/accounts")
    @need("books.view")
    def accounts():
        a, b = period()
        rows = [{"cells": [official(r["name"])] + [amt(r["by"][k]) for k in ALL] + [amt(r["total"])], "cls": "sum" if r["sum"] else "", "indent": not r["sum"]} for r in books.results(con(), a, b)]
        c, ch = con(), books.chart(con())
        detail = [{"cells": [{"t": ch[code]["name"], "url": f"/accounts/ledger/{code}?from={a}&to={b}"}] + [amt(-by.get(k, 0)) for k in ALL] + [amt(-sum(by.values()))]} for code, by in sorted(books.totals(c, a, b).items()) if ch[code]["grp"] != "Balance sheet"]
        cols = [("", "")] + [(n, "num") for n in ALL.values()] + [("Company total", "num")]
        return report("results", "Profit And Loss", f"{show_date(a)} to {show_date(b)}, in rupees", [("Profit by service line", cols, rows), ("Each account", cols, detail), ("Statement of profit and loss, in the format of Schedule III", [("", "roomy"), ("₹", "num")], [{"cells": [n, amt(v) or "0.00"], "cls": "sum" if s else "", "indent": not s} for n, v, s in tax.profit_statement(c, a, b)])], a, b, "Common overheads such as rent are shown under Company. Figures are provisional until confirmed by your chartered accountant.")

    @app.get("/accounts/sheet")
    @need("books.view")
    def balance_sheet():
        _, b = period()
        blocks = []
        for side, parts, whole in books.balance_sheet(con(), b):
            rows = []
            for name, sub, total in parts:
                rows += [{"cells": [name, ""], "cls": "section"}] + [{"cells": [h, amt(v)], "indent": True} for h, v in sub if v] + [{"cells": [f"Total {name[0].lower()}{name[1:]}", amt(total) or "0.00"], "cls": "sum"}]
            blocks.append((side, [("", ""), ("₹", "num")], rows + [{"cells": [f"Total {side.lower()}", amt(whole) or "0.00"], "cls": "sum"}]))
        return report("sheet", "Balance Sheet", f"On {show_date(b)}, in the format of Schedule III", blocks, None, b, two=True)

    @app.get("/accounts/trial")
    @need("books.view")
    def trial():
        _, b = period()
        t = books.trial_balance(con(), b)
        rows = [{"cells": [{"t": r["name"], "url": f"/accounts/ledger/{r['code']}?to={b}", "sub": str(r["code"])}] + [amt(r["by"].get(k, 0)) for k in ALL] + [amt(r["total"]) if r["total"] > 0 else "", amt(-r["total"]) if r["total"] < 0 else ""]} for r in t]
        dr = sum(r["total"] for r in t if r["total"] > 0)
        rows.append({"cells": ["Total"] + [amt(sum(r["by"].get(k, 0) for r in t)) for k in ALL] + [amt(dr) or "0.00", amt(-sum(r["total"] for r in t if r["total"] < 0)) or "0.00"], "cls": "sum"})
        return report("trial", "Trial Balance", f"On {show_date(b)}. Line columns: debits above zero, credits below", [("", [("Account", "roomy")] + [(n, "num") for n in ALL.values()] + [("Debit", "num"), ("Credit", "num")], rows)], None, b)

    @app.get("/accounts/ledger/<int:code>")
    @need("books.view")
    def ledger(code):
        a, b = period()
        acct, line = books.one_account(con(), code), request.args.get("line", "")
        start, rows = books.ledger(con(), code, a, b, line if line in ALL else "")
        out = [{"cells": ["Opening balance", "", "", "", "", "", amt(start) or "0.00"]}] + [{"cells": [{"t": r["number"], "url": f"/accounts/entries/{r['eid']}"}, show_date(r["dated"]), r["note"], ALL[r["line"]], amt(r["amount"]) if r["amount"] > 0 else "", amt(-r["amount"]) if r["amount"] < 0 else "", amt(r["balance"]) or "0.00"]} for r in rows]
        return report("trial", acct["name"], f"Account {code}, {show_date(a)} to {show_date(b)}", [("", [("Entry", ""), ("Date", "nowrap"), ("Narration", "roomy"), ("Service line", ""), ("Debit", "num"), ("Credit", "num"), ("Balance", "num")], out)], a, b, "Only the first 5,000 lines are shown. Choose a shorter period." if len(rows) == 5000 else acct["note"])

    @app.get("/accounts/entries")
    @need("books.view")
    def entries():
        q = request.args.get("q", "")
        rows, pg = listing("SELECT e.*, (SELECT SUM(amount) FROM entry_lines WHERE entry_id = e.id AND amount > 0) v FROM entries e WHERE e.number LIKE ? ESCAPE '\\' OR e.note LIKE ? ESCAPE '\\'", (like(q), like(q)), "e.id DESC")
        out = [{"cells": [{"t": e["number"], "url": url_for("entry", rid=e["id"])}, show_date(e["dated"]), e["note"], e["who"], rupees(e["v"])]} for e in rows]
        return render_template("entries.html", rows=out, cols=[("Entry", ""), ("Date", "nowrap"), ("Narration", "roomy"), ("By", ""), ("Amount", "num")], pg=pg, q=q)

    DOCS = {"invoice": "invoice", "vbill": "vbill", "gst_credit": "vbill", "vretention": "vbill", "money": "money", "expense": "expense_one"}

    @app.get("/accounts/entries/<int:rid>")
    @need("books.view")
    def entry(rid):
        c = con()
        e = sales.one(c, "entries", rid, "entry")
        rows = [{"cells": [{"t": r["name"], "url": f"/accounts/ledger/{r['account']}", "sub": str(r["account"])}, ALL[r["line"]], r["proj"] or "", r["party"] or "", amt(r["amount"]) if r["amount"] > 0 else "", amt(-r["amount"]) if r["amount"] < 0 else ""]} for r in c.execute(
            "SELECT l.*, a.name, p.title proj, COALESCE(cu.name, v.name) party FROM entry_lines l JOIN accounts a ON a.code = l.account LEFT JOIN projects p ON p.id = l.project_id LEFT JOIN customers cu ON l.party_kind = 'customer' AND cu.id = l.party_id "
            "LEFT JOIN vendors v ON l.party_kind = 'vendor' AND v.id = l.party_id WHERE l.entry_id = ? ORDER BY l.amount < 0, l.id", (rid,))]
        if e["kind"] == "vcredit":                                # its page is that of the bill
            e = {**e, "kind": "vbill", "ref_id": c.execute("SELECT vbill_id FROM vcredits WHERE id = ?", (e["ref_id"],)).fetchone()[0]}
        return render_template("entry.html", e=e, rows=rows, back=c.execute("SELECT * FROM entries WHERE reverses = ?", (rid,)).fetchone(), of=c.execute("SELECT * FROM entries WHERE id = ?", (e["reverses"] or 0,)).fetchone(),
                               doc=url_for(DOCS[e["kind"]], rid=e["ref_id"]) if e["kind"] in DOCS and e["ref_id"] else "", hist=db.history(c, "entry", rid))

    @app.post("/accounts/entries/<int:rid>/reverse")
    @need("books.edit")
    def entry_reverse(rid):
        return act(lambda: books.reverse(con(), g.user, rid, request.form), "Reversed with a new entry.", lambda new: url_for("entry", rid=new or rid))

    @app.route("/accounts/journal", methods=["GET", "POST"])
    @need("books.edit")
    def journal():
        names, err = ("account", "line", "project_id", "customer_id", "vendor_id", "dr", "cr"), None
        opening = request.values.get("opening") == "yes" and can(g.user, "books.reopen")
        names = names if opening else tuple(n for n in names if n not in ("customer_id", "vendor_id"))
        rows = [{}, {}]
        if request.method == "POST":
            try:
                rows = grid_rows(names)
                eid = books.journal(con(), g.user, request.form, rows)
                flash("Entry posted.", "ok")
                return redirect(url_for("entry", rid=eid))
            except Problem as e:
                err = str(e)
        c = con()
        return render_template("journal.html", err=err, v=request.form if err else {"dated": db.today()}, rows=rows, opening=opening, accounts=all_accounts(), lines=ALL, projects=live_projects(),
                               customers=c.execute("SELECT id, name FROM customers ORDER BY name").fetchall() if opening else [], vendors=c.execute("SELECT id, name FROM vendors ORDER BY name").fetchall() if opening else []), 400 if err else 200

    @app.get("/accounts/gst")
    @need("books.view")
    def gst():
        last = month_last(date.today().replace(day=1) - timedelta(days=1))
        a = sales.day(request.args.get("from") or last.replace(day=1).isoformat(), "From")
        b = sales.day(request.args.get("to") or last.isoformat(), "To", not_before=a)
        r, c = books.gst_report(con(), a, b), con()
        T = lambda x: [amt(x["base"]), amt(x["cgst"]), amt(x["sgst"]), amt(x["igst"])]  # noqa: E731
        four = [("Taxable", "num"), ("CGST", "num"), ("SGST", "num"), ("IGST", "num")]
        due, credit, used, cash, rcm_due = tax.gst_now(c, b)
        names, z = ("CGST", "SGST", "IGST"), lambda xs: [amt(x) or "0.00" for x in xs]
        using = [{"cells": ["Output GST liability", *z(due)]}, {"cells": ["Eligible ITC", *z(credit)]}] + [{"cells": [f"{names[k]} ITC set off", *z([sum(n for q, t, n in used if q == k and t == i) for i in range(3)])], "indent": True} for k in (2, 0, 1)]
        using += [{"cells": ["Payable through electronic cash ledger", *z(cash)], "cls": "sum"}, {"cells": ["Reverse charge, payable in cash", *z(rcm_due)]}, {"cells": ["ITC on reverse charge, available after that payment", *z(tax.rcm_held(c, b))]}]
        tds = [{"cells": [v["name"], f"{v['tds_kind']}, {v['tds_pct']}%", *z([t["billed"], t["due"], t["cut"], t["short"]])]} for v, t in tax.tds_table(c, b) if t["billed"] or t["cut"]]
        blocks = [(f"ITC set off against GST liability, on {show_date(b)}", [("", "roomy"), ("CGST", "num"), ("SGST", "num"), ("IGST", "num")], using), ("Summary for GSTR-3B", [("", "roomy"), *four], [{"cells": ["Sales, less credit notes"] + [amt(x) or "0.00" for x in r["out"]]}, *([{"cells": ["Advances received for services"] + [amt(x) or "0.00" for x in r["adv"]]}, {"cells": ["Less: advances adjusted or refunded"] + [amt(-x) or "0.00" for x in r["adv_back"]]}] if any(r["adv"] + r["adv_back"]) else []),
                                                         *([{"cells": ["Supplies on which the recipient pays the tax (reverse charge)", amt(r["by_customer"]), "0.00", "0.00", "0.00"]}] if r["by_customer"] else []), {"cells": ["Tax payable under reverse charge"] + [amt(x) or "0.00" for x in r["rcm"]]},
                                                         {"cells": ["Eligible input tax credit (ITC)", ""] + [amt(x) or "0.00" for x in r["credit"]]}, {"cells": ["ITC pending in GSTR-2B", ""] + [amt(x) or "0.00" for x in r["wait"]]}]),
                  ("Sales to registered customers", [("Invoice", ""), ("Date", "nowrap"), ("GSTIN", ""), ("Customer", ""), ("Place of supply", ""), ("Rate", "num"), *four], [{"cells": [{"t": v["number"], "url": url_for("invoice", rid=v["id"])}, show_date(v["dated"]), k["gstin"], k["name"], STATES.get(k["pos"], k["pos"]), x["rate"] + "%", *T(x)]} for v, k, t in r["b2b"] for x in t]),
                  *([("Sales to unregistered customers in other states, invoices above Rs 1,00,000", [("Invoice", ""), ("Date", "nowrap"), ("Customer", ""), ("Place of supply", ""), ("Rate", "num"), *four], [{"cells": [{"t": v["number"], "url": url_for("invoice", rid=v["id"])}, show_date(v["dated"]), k["name"], STATES.get(k["pos"], k["pos"]), x["rate"] + "%", *T(x)]} for v, k, t in r["b2cl"] for x in t])] if r["b2cl"] else []),
                  ("Sales to unregistered customers, less credit notes", [("Place of supply", ""), ("Rate", "num"), *four], [{"cells": [STATES.get(k[0], k[0]), k[1] + "%", *[amt(x) for x in t]]} for k, t in sorted(r["b2c"].items())]),
                  ("Credit notes", [("Note", ""), ("Date", "nowrap"), ("Customer", ""), ("Rate", "num"), *four], [{"cells": [{"t": v["number"], "url": url_for("invoice", rid=v["id"])}, show_date(v["dated"]), k["name"], x["rate"] + "%", *T(x)]} for v, k, t in r["notes"] for x in t]),
                  ("By HSN or SAC", [("HSN or SAC", ""), ("Unit", ""), ("Rate", "num"), ("Quantity", "num"), ("Taxable", "num")], [{"cells": [k[0], bill.UQC.get(k[1].lower(), "OTH"), k[2] + "%", f"{v[0]:.2f}", amt(v[1])]} for k, v in sorted(r["hsn"].items())]),
                  ("TDS by vendor, this financial year", [("Vendor", "roomy"), ("Kind", ""), ("Billed and advanced", "num"), ("TDS due", "num"), ("Deducted to date", "num"), ("Balance to be deducted", "num")], tds),
                  ("TDS and other statutory dues payable", [("Account", ""), ("Payable", "num")], [{"cells": [{"t": x["name"], "url": f"/accounts/ledger/{x['code']}"}, amt(-x["v"])]} for x in c.execute(
                      "SELECT a.code, a.name, SUM(l.amount) v FROM entry_lines l JOIN accounts a ON a.code = l.account JOIN entries e ON e.id = l.entry_id WHERE a.code BETWEEN 1411 AND 1440 AND a.code NOT BETWEEN 1434 AND 1438 AND e.dated <= ? GROUP BY a.code HAVING v <> 0 ORDER BY a.code", (b,))])]
        return report("gst", "GST And TDS", f"{show_date(a)} to {show_date(b)}, in rupees", blocks, a, b, two_b=c.execute("SELECT b.*, v.name vend FROM vbills b JOIN vendors v ON v.id = b.vendor_id WHERE b.status = 'Posted' AND b.reverse_charge = 0 AND b.in_2b = '' AND b.cgst + b.sgst + b.igst > 0 AND b.bill_date <= ? ORDER BY b.bill_date, b.id LIMIT 200", (b,)).fetchall(), use_credit=bool(used) and can(g.user, "books.edit") and month_last(date.fromisoformat(b)).isoformat() == b and b <= db.today(), note="Use these figures to prepare or verify the return on the GST portal. TDS for a month is payable by the 7th of the following month, and by 30 April for March. GST on advances for services is posted with the receipt. ITC on reverse charge is available after the tax is paid in cash.")

    @app.get("/accounts/ages")
    @need("books.view")
    def ages():
        _, b = period()
        cols = [("", "roomy"), ("Not due", "num"), ("1 to 30 days", "num"), ("31 to 60", "num"), ("61 to 90", "num"), ("Over 90", "num"), ("Total", "num")]
        blocks = []
        for side, head, link in (("customers", "Trade receivables", "/receipts/new?party_id="), ("vendors", "Trade payables", "/payments/new?party_id=")):
            rows = books.ages(con(), side, b)
            t = [{"cells": [{"t": r["name"], "url": link + str(r["id"])}] + [amt(x) for x in r["by"]] + [amt(r["total"])]} for r in rows]
            if rows:
                t.append({"cells": ["Total"] + [amt(sum(r["by"][i] for r in rows)) for i in range(5)] + [amt(sum(r["total"] for r in rows)) or "0.00"], "cls": "sum"})
            blocks.append((head, cols, t))
        late = tax.small_late(con(), b)
        blocks.append(("Payments to micro and small enterprises beyond 45 days (MSMED Act)", [("Bill", ""), ("Vendor", "roomy"), ("Due date", "nowrap"), ("Days late", "num"), ("Payable", "num")], [{"cells": [{"t": r["bill_no"], "url": url_for("vbill", rid=r["id"])}, r["name"], show_date(r["last"]), str(r["late"]), amt(r["v"])]} for r in late]))
        for side, head, bands in (("customers", "Customers, with retention: ageing for the year-end accounts", ("Up to 6 months", "6 months to 1 year", "1 to 2 years", "2 to 3 years", "Over 3 years")), ("vendors", "Vendors: ageing for the year-end accounts", ("Up to 1 year", "1 to 2 years", "2 to 3 years", "Over 3 years"))):
            blocks.append((head, [("", "roomy"), ("Not due", "num")] + [(n, "num") for n in bands] + [("Total", "num")], [{"cells": [k] + [amt(x) or "0.00" for x in v] + [amt(sum(v)) or "0.00"]} for k, v in tax.ageing(con(), side, b).items()]))
        return report("ages", "Ageing Analysis", f"On {show_date(b)}, by days past the due date. The first two tables exclude retention", blocks, None, b)

    # ---------------- bank
    @app.get("/accounts/bank")
    @need("books.view")
    def bank():
        c = con()
        acct = int(request.args.get("account", "2402")) if request.args.get("account") in ("2401", "2402", "2403") else 2402
        lines = c.execute("SELECT * FROM bank_lines WHERE account = ? AND entry_line_id IS NULL ORDER BY day, id", (acct,)).fetchall()
        free = c.execute("SELECT l.id, l.amount, e.id eid, e.number, e.dated, e.note FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE l.account = ? AND l.id NOT IN (SELECT entry_line_id FROM bank_lines WHERE entry_line_id IS NOT NULL) AND e.reverses IS NULL AND e.id NOT IN "
                         "(SELECT reverses FROM entries WHERE reverses IS NOT NULL) ORDER BY e.dated, l.id", (acct,)).fetchall()
        done = c.execute("SELECT b.*, e.number, e.id eid FROM bank_lines b JOIN entry_lines l ON l.id = b.entry_line_id JOIN entries e ON e.id = l.entry_id WHERE b.account = ? ORDER BY b.day DESC, b.id DESC LIMIT 40", (acct,)).fetchall()
        books_ = c.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE account = ?", (acct,)).fetchone()[0]
        seen = c.execute("SELECT COALESCE(SUM(amount), 0), COUNT(*), MAX(day) FROM bank_lines WHERE account = ?", (acct,)).fetchone()
        same = {}                                                    # every entry can be chosen, also one below the part of the list that is shown
        for x in free:
            same.setdefault(x["amount"], []).append(x)
        on = date.fromisoformat
        fits = {b["id"]: sorted(same.get(b["amount"], []), key=lambda x: abs(on(x["dated"]) - on(b["day"]))) for b in lines[:200]}
        return render_template("bank.html", acct=acct, accts=[(a, books.one_account(c, a)["name"]) for a in bill.ACCOUNTS], lines=lines, free=free, done=done, books_=books_, seen=seen, fits=fits, accounts=office_accounts(), all_lines=ALL)

    @app.post("/accounts/bank/read")
    @need("books.edit")
    def bank_read():
        def go():
            f = request.files.get("file")
            if not f or not f.filename:
                raise Problem("Choose the statement file first.")
            return books.read_statement(con(), g.user, request.form.get("account"), statement_rows(f.read(), f.filename))
        return act(go, lambda n: f"{n[0]} new line{'s' if n[0] != 1 else ''} imported, {n[1]} reconciled automatically.", url_for("bank", account=request.form.get("account", "2402")))

    @app.post("/accounts/bank/<int:rid>/match")
    @need("books.edit")
    def bank_match(rid):
        b = sales.one(con(), "bank_lines", rid, "statement line")
        return act(lambda: books.match(con(), g.user, rid, request.form.get("entry_line")), "Done.", url_for("bank", account=b["account"]))

    @app.post("/accounts/bank/<int:rid>/make")
    @need("books.edit")
    def bank_make(rid):
        b = sales.one(con(), "bank_lines", rid, "statement line")
        return act(lambda: books.from_statement(con(), g.user, rid, request.form), "Entry posted and reconciled.", url_for("bank", account=b["account"]))

    # ---------------- month close
    @app.get("/accounts/close")
    @need("books.view")
    def month_close():
        c = con()
        locked = db.get_setting(c, "books")["locked_to"]
        first = c.execute("SELECT MIN(dated) FROM entries").fetchone()[0]
        nxt = month_last(date.fromisoformat(locked) + timedelta(days=1)) if locked else month_last(date.fromisoformat(first or db.today()))
        over = nxt.isoformat() <= db.today()
        made = c.execute("SELECT * FROM entries WHERE kind = 'month_end' AND dated = ? AND reverses IS NULL", (nxt.isoformat(),)).fetchone()
        every, gap = books.month_gap(c, nxt.isoformat()) if over else ([], [])
        rows = [{"cells": [r["what"], r["of"], {"line": r["line"]}, rupees(r["amount"])]} for r in every] if gap or not made else []
        return render_template("close.html", locked=locked, nxt=nxt, over=over, made=made, gap=gap, rows=rows, stop=books.before_close(c, nxt.isoformat()) if over else [], hist=db.history(c, "books", 0))

    @app.post("/accounts/close/month-end")
    @need("books.edit")
    def month_end():
        return act(lambda: books.post_month_end(con(), g.user, request.form), lambda e: "Month-end entry posted, with reversal on the first day of the next month." if e else "No month-end entry was required.", url_for("month_close"))

    @app.post("/accounts/close")
    @need("books.edit")
    def close_month():
        return act(lambda: books.close(con(), g.user, request.form), "The month is closed. No entry can be posted to it.", url_for("month_close"))

    @app.post("/accounts/reopen")
    @need("books.reopen")
    def reopen_month():
        return act(lambda: books.reopen(con(), g.user, request.form), "The last closed month has been reopened.", url_for("month_close"))

    @app.route("/accounts/chart", methods=["GET", "POST"])
    @need("books.view")
    def chart():
        if request.method == "POST":
            if not can(g.user, "books.edit"):
                abort(403)
            return act(lambda: books.save_account(con(), g.user, sales.as_id(request.form.get("code"), "Account"), request.form), "Account saved.", url_for("chart"))
        return render_template("chart.html", rows=con().execute("SELECT * FROM accounts ORDER BY code").fetchall(), split={"line": "By service line", "company": "Company only", "either": "Either"})

    @app.get("/accounts/check")
    @need("books.view")
    def seal_check():
        bad = books.broken_seal(con())
        return jsonify(ok=not bad, first_broken=bad)


def read_grids(data, name):
    low = str(name).lower()
    if low.endswith((".xlsx", ".xlsm")):
        try:
            importer.check_zip(data)
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            try:
                return [[list(r) for r in ws.iter_rows(max_row=20000, max_col=40, values_only=True)] for ws in wb.worksheets[:5]]
            finally:
                wb.close()
        except Exception as e:  # any broken file: say so in words, keep the cause for the error log
            raise Problem("This file could not be read. Open it in Excel, save it again as .xlsx and retry.") from e
    if low.endswith((".csv", ".txt")):
        try:
            t = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            t = data.decode("cp1252", "replace")
        sep = max(",\t;|", key=lambda c: t[:4000].count(c))
        try:
            return [list(csv.reader(io.StringIO(t.replace("\0", "")), delimiter=sep))[:20000]]
        except csv.Error as e:
            raise Problem("This CSV file could not be read. Save it again from Excel and retry.") from e
    raise Problem("Use an Excel file (.xlsx) or a .csv file. Save an old .xls file as .xlsx first.")


def statement_rows(data, name):
    """Finds the date, description and amounts in a bank's Excel or CSV statement."""
    out = []
    for grid in read_grids(data, name):
        head, one_col = None, False
        for row in grid:
            cells = [str(x if x is not None else "").strip() for x in row]
            low = [c.lower() for c in cells]
            if head is None:
                find = lambda *w: next((i for x in w for i, c in enumerate(low) if x in c), None)      # the first of the words that the row has  # noqa: E731, B023
                d, t = find("txn date", "transaction date", "tran date", "date"), find("narration", "description", "particular", "remark", "details")
                o, i = find("withdraw", "debit", "paid out"), find("deposit", "credit", "paid in")
                if d is not None and t is not None and o is not None and i is not None and o != i:
                    head = (d, t, o, i, find("ref", "chq", "cheque", "utr"))
                elif d is not None and t is not None:                       # some banks give one amount, and Dr or Cr beside it
                    amt_, side = next((k for k, c in enumerate(low) if "amount" in c), None), next((k for k, c in enumerate(low) if re.sub(r"[^a-z]", "", c) in ("drcr", "crdr", "debitcredit", "creditdebit", "type", "txntype", "transactiontype")), None)
                    if amt_ is not None and side is not None:
                        head = (d, t, amt_, side, find("ref", "chq", "cheque", "utr"))
                        one_col = True
                continue
            day = _bank_day(row[head[0]] if head[0] < len(row) else None)
            get = lambda k: cells[k] if k is not None and k < len(cells) else ""  # noqa: E731, B023
            a, b = to_dec(get(head[2]), D0), to_dec(get(head[3]), D0) if not one_col else D0
            if one_col:
                way = get(head[3]).lower()[:1]
                a, b = (a, D0) if way == "d" else (D0, a) if way == "c" else (D0, D0)
            if abs(a) + abs(b) > 10 ** 11:
                raise Problem(f"The amount on {sales.show_date(day) if day else 'one line'} is outside the permitted range. Check the file.")
            if not day or not (a or b):
                continue
            out.append((day, sales.text(get(head[1])[:300], "Description", 300) or "No description", sales.text(get(head[4])[:60], "Reference", 60) if head[4] != head[1] else "", a, b))
        if out:
            break
    # some banks put a minus on every withdrawal, and one without it came back. In the others a minus is a payment that came back, so it counts the other way
    turn = [-1 if sum(r[k] < 0 for r in out) > sum(r[k] > 0 for r in out) else 1 for k in (3, 4)]
    out = [(d, t, r, v) for d, t, r, a, b in out if (v := paise(b * turn[1] - a * turn[0]))]
    if not out:
        raise Problem("No payments were found. The file needs columns for date, description, withdrawal and deposit.")
    if len(out) > 5000:
        raise Problem("Read at most 5,000 lines at a time.")
    return out


def _bank_day(v):
    if isinstance(v, datetime):
        d = v.date()
    elif isinstance(v, date):
        d = v
    else:
        s, d = re.sub(r"(?i)[T\s,]+\d{1,2}:\d{2}.*$", "", str(v or "").strip()), None      # without the time of day
        for f in ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y", "%d-%b-%Y", "%d-%b-%y", "%d %b %Y", "%Y-%m-%d", "%d.%m.%Y"):
            try:
                d = datetime.strptime(s, f).date()
                break
            except ValueError:
                continue
    return d.isoformat() if d and 2000 <= d.year <= 2100 and d <= date.today() else None


def _grouped(where):
    out = {}
    for a in con().execute(f"SELECT * FROM accounts WHERE active = 1 AND {where} ORDER BY code"):  # noqa: S608 - fixed text
        out.setdefault(a["head"] if a["grp"] == "Balance sheet" else a["grp"], []).append((a["code"], a["name"]))
    return list(out.items())


def all_accounts():
    return _grouped("1 = 1")


def office_accounts():
    return _grouped("code NOT IN (2301, 2302, 1301, 1302, 1303, 1304, 1401, 1403, 2401, 2402, 2403, 2501, 2502)")


