"""Sales, Opportunities; and Design And Pricing: designs, final BOQs, RFQs, price lock and margin decision. Rules live in presale.py and rfq.py."""
import io
from datetime import date, timedelta
from urllib.parse import quote as web_quote

from flask import Response, abort, flash, g, redirect, render_template, request, url_for

from . import db, files, presale, printing, rfq, sales
from .access import can
from .db import Problem, tx
from .pages_work import everyone, grid_rows
from .presale import LIVE, STAGES
from .rules.calc import STATES, fmt_inr
from .rules.pricing import LINES
from .sales import one, show_date
from .web import act, con, like, listing, need, rid_of, rupees

BOQ_COLS = ("uid", "package", "line", "section", "descr", "make", "model", "alternatives", "hsn", "unit", "qty", "gst_pct")
SEGMENTS = [("sector", "Sector"), ("line", "Service line"), ("source", "Source"), ("city", "City"), ("known", "Customer"), ("band", "Value"), ("consultant", "Consultant"), ("owner", "Owner")]


def packages():
    return con().execute("SELECT * FROM packages WHERE active = 1 ORDER BY line, name").fetchall()


def add(app):  # noqa: C901 - one flat list of routes
    def store():
        return app.config["TRADE"].store()

    def names(kind):
        """Customers or vendors of the master list: [(id, name, email)]"""
        return sorted(((d["id"], d.get("name") or "", d.get("email") or "") for d in store().load_docs(f"masters/{kind}", None)[0] if d.get("name")), key=lambda x: x[1].lower())

    # ---------------- opportunities
    def seg(o, k):
        return {"line": LINES.get(o["line"]), "known": "Existing customer" if o["known"] else "New customer", "band": presale.band(o["value"])}.get(k) or (o[k] if k in o.keys() else "") or "Not entered"      # noqa: SIM118 - a database row

    @app.get("/opportunities")
    @need("opps.view")
    def opps():
        c, s, q = con(), request.args.get("s", "open"), request.args.get("q", "")[:80]  # noqa: F841
        where, args = ["1 = 1"], []
        if s == "open":
            where.append(f"o.stage IN ({','.join('?' * len(LIVE))})")
            args += LIVE
        elif s in STAGES:
            where.append("o.stage = ?")
            args.append(s)
        if q:
            where.append("(o.customer LIKE ? ESCAPE '\\' OR o.title LIKE ? ESCAPE '\\' OR o.number LIKE ? ESCAPE '\\')")
            args += [like(q)] * 3
        rows, pg = listing(f"SELECT o.*, u.name owner FROM opps o JOIN users u ON u.id = o.owner_id WHERE {' AND '.join(where)}", args, "o.closed_at <> '', o.next_on, o.id DESC")      # noqa: S608 - fixed words
        t = db.today()
        out = [{"cells": [{"t": o["title"], "url": f"/opportunities/{o['id']}", "sub": f"{o['number']}, {o['customer']}"}, {"line": o["line"]}, rupees(o["value"]) if o["value"] else "", f"{o['chance']}%", {"pill": o["stage"]}, o["owner"],
                          {"pill": show_date(o["next_on"]), "cls": "late"} if o["next_on"] and o["next_on"] < t and o["stage"] in LIVE else show_date(o["next_on"]) if o["stage"] in LIVE and o["next_on"] else ""]} for o in rows]
        return render_template("opps.html", rows=out, pg=pg, s=s, q=q, stages=STAGES, cols=[("Opportunity", "roomy"), ("Service line", ""), ("Value", "num"), ("Chance", "num"), ("Stage", ""), ("Owner", ""), ("Next action", "nowrap")])

    @app.get("/opportunities/analysis")
    @need("opps.view")
    def opps_analysis():
        c, by = con(), request.args.get("by", "sector")
        by = by if by in dict(SEGMENTS) else "sector"
        all_ = c.execute("SELECT o.*, u.name owner FROM opps o JOIN users u ON u.id = o.owner_id").fetchall()
        open_ = [o for o in all_ if o["stage"] in LIVE]
        months = sorted({o["month"] or "" for o in open_})
        pipe = [{"cells": [s, *[rupees(sum(o["value"] for o in open_ if o["stage"] == s and (o["month"] or "") == m)) or "" for m in months], rupees(sum(o["value"] for o in open_ if o["stage"] == s))]} for s in LIVE if any(o["stage"] == s for o in open_)]
        groups = {}
        for o in all_:
            groups.setdefault(seg(o, by), []).append(o)
        rate = lambda w, lost: f"{round(100 * w / (w + lost))}%" if w + lost else ""  # noqa: E731
        won = []
        for k, rows in sorted(groups.items(), key=lambda x: -sum(o["value"] for o in x[1])):
            w, lost = [o for o in rows if o["stage"] == "Won"], [o for o in rows if o["stage"] == "Lost"]
            won.append({"cells": [k, sum(o["stage"] in LIVE for o in rows), rupees(sum(o["value"] for o in rows if o["stage"] in LIVE)), len(w), len(lost), rate(len(w), len(lost)), rate(sum(o["value"] for o in w), sum(o["value"] for o in lost))]})
        why = {}
        for o in all_:
            if o["stage"] == "Lost":
                k = o["reason"].split(". ")[0]
                why[k] = (why.get(k, (0, 0))[0] + 1, why.get(k, (0, 0))[1] + o["value"])
        last = {r[0]: r[1] for r in c.execute("SELECT ref, MAX(on_day) FROM calls WHERE kind = 'opp' GROUP BY ref")}
        days = lambda o: (date.fromisoformat(db.today()) - date.fromisoformat(last.get(str(o["id"]), o["created_at"][:10]))).days  # noqa: E731
        quiet = sorted(((days(o), o) for o in open_), key=lambda x: -x[0])[:10]
        fun = presale.funnel(c, (date.today() - timedelta(days=365)).isoformat())
        return render_template("opps_analysis.html", by=by, segments=SEGMENTS, blocks=[
            ("Pipeline by stage and expected month", [("Stage", "")] + [(datetime_month(m), "num") for m in months] + [("Total", "num")], pipe),
            (f"Won and lost by {dict(SEGMENTS)[by].lower()}", [(dict(SEGMENTS)[by], ""), ("Open", "num"), ("Open value", "num"), ("Won", "num"), ("Lost", "num"), ("Win rate", "num"), ("By value", "num")], won),
            ("Reasons for losing", [("Reason", ""), ("Number", "num"), ("Value", "num")], [{"cells": [k, n, rupees(v)]} for k, (n, v) in sorted(why.items(), key=lambda x: -x[1][1])]),
            ("From stage to stage, last 12 months", [("Stage", ""), ("Reached", "num"), ("Median days in it", "num")], [{"cells": [s, n, "" if d is None else f"{d:g}"]} for s, n, d in fun if n]),
            ("Longest without contact", [("Opportunity", "roomy"), ("Days", "num"), ("Value", "num"), ("Owner", "")], [{"cells": [{"t": o["title"], "url": f"/opportunities/{o['id']}", "sub": o["customer"]}, n, rupees(o["value"]), o["owner"]]} for n, o in quiet])])

    def datetime_month(m):
        return f"{date.fromisoformat(m + '-01'):%b-%Y}" if m else "No month"

    def opp_form(v, err, o=None):
        from core import leads
        return render_template("opp_form.html", o=o, v=v, err=err, people=[(u["id"], u["name"]) for u in everyone()], lines=list(LINES.items()), sectors=leads.SECTORS, sources=leads.SOURCES, states=sorted(STATES.items(), key=lambda x: x[1]), customers=[n for _, n, _ in names("customers")]), 400 if err else 200

    @app.route("/opportunities/new", methods=["GET", "POST"])
    @need("opps.edit")
    def opp_new():
        lead = store().get_doc("leads", request.values.get("lead", "")) if request.values.get("lead") else None
        err = None
        if lead and (miss := presale.lead_ready(lead)):
            flash(f"The lead needs {', '.join(miss)} first.", "bad")
            return redirect(f"/app/#lead:{lead['id']}")
        if request.method == "POST":
            try:
                oid = presale.save_opp(con(), g.user, request.form)
                if lead and lead.get("stage") not in ("Won", "Lost", "Disqualified", "Converted"):
                    app.config["TRADE"].act(g.user, "save_lead", {**lead, "stage": "Converted", "opps": [*(lead.get("opps") or []), oid]}, lead.get("version"))
                flash("Opportunity created.", "ok")
                return redirect(url_for("opp", rid=oid))
            except Problem as e:
                err = str(e)
        v = request.form if err else presale.from_lead(lead) if lead else {"owner_id": g.user["id"], "chance": 25, "customer": request.args.get("customer", "")[:120], "state_code": "36"}
        if not err and not v.get("owner_id"):
            owner = con().execute("SELECT id FROM users WHERE name = ?", (str((lead or {}).get("owner") or ""),)).fetchone()
            v = {**v, "owner_id": owner["id"] if owner else g.user["id"]}
        return opp_form(v, err)

    @app.route("/opportunities/<int:rid>/edit", methods=["GET", "POST"])
    @need("opps.edit")
    def opp_edit(rid):
        o, err = one(con(), "opps", rid, "opportunity"), None
        if request.method == "POST":
            try:
                presale.save_opp(con(), g.user, request.form, rid)
                flash("Saved.", "ok")
                return redirect(url_for("opp", rid=rid))
            except Problem as e:
                err = str(e)
        return opp_form(request.form if err else {**dict(o), "value": f"{o['value'] / 100:.2f}".removesuffix(".00") if o["value"] else "", "known": "yes" if o["known"] else ""}, err, o)

    @app.get("/opportunities/<int:rid>")
    @need("opps.view")
    def opp(rid):
        c, o = con(), one(con(), "opps", rid, "opportunity")
        quotes = [q for q in store().load_all_quotes()[0] if q.get("opp_id") == rid] if can(g.user, "quotes.view") else []
        boqs = c.execute("SELECT b.*, (SELECT COUNT(*) FROM boq_lines WHERE boq_id = b.id) n FROM boqs b WHERE b.opp_id = ? ORDER BY b.number DESC, b.version DESC", (rid,)).fetchall()
        rfqs = c.execute("SELECT * FROM rfqs WHERE boq_id IN (SELECT id FROM boqs WHERE opp_id = ?) ORDER BY id DESC", (rid,)).fetchall()
        return render_template("opp.html", o=o, owner=one(c, "users", o["owner_id"], "user")["name"], calls=presale.calls_of(c, "opp", rid), designs=c.execute("SELECT d.*, u.name owner FROM designs d JOIN users u ON u.id = d.owner_id WHERE d.opp_id = ? ORDER BY d.id DESC", (rid,)).fetchall(), boqs=boqs, rfqs=rfqs,
                               quotes=sorted(quotes, key=lambda q: str(q.get("quote_no"))), tasks=tasks_on(c, f"/opportunities/{rid}"), papers=files.of(c, "opp", rid).get(rid, []), hist=db.history(c, "opp", rid), reasons=presale.REASONS, how=presale.HOW, people=everyone(), live=o["stage"] in (*LIVE, "On Hold"))

    @app.post("/opportunities/<int:rid>/call")
    @need("opps.edit")
    def opp_call(rid):
        one(con(), "opps", rid, "opportunity")
        return act(lambda: presale.call(con(), g.user, "opp", rid, request.form), "Saved.", url_for("opp", rid=rid))

    @app.post("/opportunities/<int:rid>/move")
    @need("opps.edit")
    def opp_move(rid):
        return act(lambda: presale.close_opp(con(), g.user, rid, request.form), "Done.", url_for("opp", rid=rid))

    @app.post("/opportunities/<int:rid>/quote")
    @need("quotes.edit")
    def opp_quote(rid):
        """A small job: from the opportunity straight to a quotation. What was skipped is written on it."""
        return act(lambda: make_quote(one(con(), "opps", rid, "opportunity")), "Quotation drafted. Add its items, then send it.", lambda q: f"/app/#quote:{q}" if q else url_for("opp", rid=rid))

    def make_quote(o, b=None, s=None):
        c = con()
        if o["stage"] in ("Won", "Lost"):
            raise Problem("This opportunity is closed.")
        trade = app.config["TRADE"]
        q = trade.act(g.user, "new_quote", "VA")
        skipped = rfq.skipped(c, o["id"], b)
        master = next((m for m in store().load_docs("masters/customers", None)[0] if (m.get("name") or "").lower() == o["customer"].lower()), None)
        cust = {k: (master or {}).get(k) or o[k if k != "name" else "customer"] if k in ("name", "contact", "phone", "email", "gstin", "state_code") else (master or {}).get(k) or "" for k in ("name", "contact", "phone", "email", "gstin", "state_code", "address", "designation")}
        q.update(customer=cust, subject=(b["title"] if b else o["title"]), site_address=o["site"], sline=o["line"], opp_id=o["id"], opp_no=o["number"], skipped_steps=skipped)
        if b:
            q.update(items=rfq.quote_items(s), boq_id=b["id"], boq_no=f"{b['number']} v{b['version']}", margin_call=rfq.decision(c, b["id"], s)[0]["id"])
        else:
            q["items"] = [{"type": "item", "desc": o["title"], "qty": "1", "unit": "lot", "rate": "", "gst_pct": "18", "sline": o["line"]}]
        q = trade.act(g.user, "save_quote", q)
        q = q.get("quote", q) if isinstance(q, dict) else q
        with tx(c):
            if b:
                c.execute("UPDATE boqs SET quote = ?, rev = rev + 1 WHERE id = ?", (q["id"], b["id"]))
            c.execute("UPDATE opps SET quote = ? WHERE id = ?", (q["id"], o["id"]))
            presale.move_stage(c, g.user, o["id"], "Quoted")
            if skipped:
                presale.pass_by(c, g.user, 2, f"{q.get('quote_no') or 'Quotation'} without: {', '.join(skipped)}", f"/app/#quote:{q['id']}", "Steps skipped for a small job")
        return q["id"]

    # ---------------- design
    @app.get("/designs")
    @need("design.view")
    def designs():
        s = request.args.get("s", "open")
        cond = {"open": "d.status NOT IN ('Approved', 'Submitted To Customer')", "mine": "(d.owner_id = :me OR EXISTS (SELECT 1 FROM deliverables x WHERE x.design_id = d.id AND x.owner_id = :me))", "all": "1 = 1"}.get(s, "1 = 1")
        rows, pg = listing("SELECT d.*, o.customer, u.name owner, (SELECT COUNT(*) FROM deliverables x WHERE x.design_id = d.id) n, (SELECT COUNT(*) FROM deliverables x WHERE x.design_id = d.id AND x.status IN ('Approved', 'Submitted To Customer')) ok FROM designs d JOIN opps o ON o.id = d.opp_id JOIN users u ON u.id = d.owner_id WHERE " + cond.replace(":me", "?"), (g.user["id"],) * cond.count(":me"), "d.due, d.id")  # noqa: S608
        t = db.today()
        out = [{"cells": [{"t": r["title"], "url": f"/designs/{r['id']}", "sub": f"{r['number']}, {r['customer']}"}, f"{r['ok']} of {r['n']}", r["owner"], {"pill": r["status"]}, {"pill": show_date(r["due"]), "cls": "late"} if r["due"] < t and r["status"] not in ("Approved", "Submitted To Customer") else show_date(r["due"])]} for r in rows]
        return render_template("list2.html", title="Designs", sub="Design work for opportunities, from request to approval", rows=out, pg=pg, cols=[("Design", "roomy"), ("Approved", ""), ("Owner", ""), ("Status", ""), ("Due", "nowrap")], tabs=[("Open", "/designs", s == "open"), ("Mine", "/designs?s=mine", s == "mine"), ("All", "/designs?s=all", s == "all")],
                               empty=("No designs here", "A design is requested from its opportunity."))

    @app.route("/opportunities/<int:rid>/design", methods=["POST"])
    @need("opps.edit")
    def design_new(rid):
        return act(lambda: presale.save_design(con(), g.user, rid, request.form), "Design requested, and a task given to its owner.", lambda d: url_for("design", rid=d) if d else url_for("opp", rid=rid))

    @app.get("/designs/<int:rid>")
    @need("design.view")
    def design(rid):
        c, d = con(), one(con(), "designs", rid, "design")
        rows = c.execute("SELECT x.*, u.name owner, a.name approver FROM deliverables x JOIN users u ON u.id = x.owner_id LEFT JOIN users a ON a.id = x.approved_by WHERE x.design_id = ? ORDER BY x.id", (rid,)).fetchall()
        ids = [r["id"] for r in rows]
        return render_template("design.html", d=d, o=one(c, "opps", d["opp_id"], "opportunity"), rows=rows, docs=files.of(c, "deliverable", *ids), remarks={i: presale.remarks_of(c, "deliverable", i) for i in ids}, people=everyone(), kinds=presale.KINDS, packages=packages(), owner=one(c, "users", d["owner_id"], "user")["name"],
                               sources=presale.SOURCES, papers=files.of(c, "design", rid).get(rid, []), tasks=tasks_on(c, f"/designs/{rid}"), hist=db.history(c, "design", rid))

    @app.post("/designs/<int:rid>/edit")
    @need("design.edit")
    def design_edit(rid):
        return act(lambda: presale.save_design(con(), g.user, None, request.form, rid), "Saved.", url_for("design", rid=rid))

    @app.post("/designs/<int:rid>/deliverable")
    @need("design.edit")
    def deliverable_save(rid):
        return act(lambda: presale.save_deliverable(con(), g.user, rid, request.form, rid_of(request.form.get("id", "")) or None), "Saved.", url_for("design", rid=rid))

    @app.post("/deliverables/<int:rid>/move")
    @need("design.edit")
    def deliverable_move(rid):
        d = one(con(), "deliverables", rid, "deliverable")
        return act(lambda: presale.move_deliverable(con(), g.user, rid, request.form), lambda to: f"{to}.", url_for("design", rid=d["design_id"]))

    @app.post("/remarks/<kind>/<int:rid>")
    @need("design.view")
    def remark_add(kind, rid):
        if kind not in presale.R_TABLE:
            abort(404)
        return act(lambda: presale.remark(con(), g.user, kind, rid, request.form), "Comment added.", remark_page(kind, rid))

    def remark_page(kind, rid):
        return url_for("boq", rid=rid) if kind == "boq" else url_for("design", rid=one(con(), "deliverables", rid, "deliverable")["design_id"])

    @app.post("/remarks/<int:rid>/close")
    @need("design.view")
    def remark_close(rid):
        r = one(con(), "remarks", rid, "comment")
        return act(lambda: presale.answer(con(), g.user, rid, request.form), "Saved.", remark_page(r["kind"], r["ref_id"]))

    # ---------------- BOQ
    @app.get("/boqs")
    @need("design.view")
    def boqs():
        s = request.args.get("s", "")
        rows, pg = listing("SELECT b.*, o.customer, u.name by_name, (SELECT COUNT(*) FROM boq_lines WHERE boq_id = b.id) n FROM boqs b JOIN opps o ON o.id = b.opp_id JOIN users u ON u.id = b.by_id WHERE " + ("1 = 1" if s == "all" else "b.status <> 'Superseded'"), (), "b.id DESC")  # noqa: S608
        out = [{"cells": [{"t": r["title"], "url": f"/boqs/{r['id']}", "sub": f"{r['number']} version {r['version']}, {r['customer']}"}, r["n"], r["by_name"], {"pill": r["status"]}, show_date(r["created_at"][:10])]} for r in rows]
        return render_template("list2.html", title="Final BOQs", sub="A frozen BOQ is the one list that prices, quotation, order, purchase and billing refer to", rows=out, pg=pg, cols=[("BOQ", "roomy"), ("Lines", "num"), ("Made by", ""), ("Status", ""), ("Created", "nowrap")],
                               tabs=[("Current", "/boqs", s != "all"), ("All Versions", "/boqs?s=all", s == "all")], empty=("No BOQs yet", "A BOQ is created from its opportunity."))

    @app.post("/opportunities/<int:rid>/boq")
    @need("design.edit")
    def boq_new(rid):
        def go():
            f, rows = request.files.get("file"), []
            if f and f.filename:
                rows = presale.from_sheet(sheet_rows(f), con())
            elif request.form.get("like"):
                rows = [{k: x[k] for k in BOQ_COLS if k != "uid"} for x in presale.boq_lines(con(), rid_of(request.form["like"]))]
            return presale.new_boq(con(), g.user, rid, request.form.get("title"), rows)
        return act(go, "BOQ created.", lambda b: url_for("boq", rid=b) if b else url_for("opp", rid=rid))

    def sheet_rows(f):
        from .pages_money import read_grids
        data = f.read()
        if (f.filename or "").lower().endswith(".pdf"):
            from core import pdfimport
            try:
                return pdfimport.read_pdf_table(data)[0]
            except pdfimport.PdfImportError as e:
                raise Problem(str(e)) from e
        return max(read_grids(data, f.filename), key=len, default=[])

    @app.route("/boqs/<int:rid>", methods=["GET", "POST"])
    @need("design.view")
    def boq(rid):
        c, b, err = con(), one(con(), "boqs", rid, "BOQ"), None
        edit = b["status"] in ("Draft", "Changes Requested") and can(g.user, "design.edit")
        if request.method == "POST":
            if not edit:
                abort(403)
            try:
                presale.save_boq(c, g.user, rid, request.form, grid_rows(BOQ_COLS))
                flash("Saved.", "ok")
                return redirect(url_for("boq", rid=rid))
            except Problem as e:
                err = str(e)
        rows = grid_rows(BOQ_COLS) if err else presale.boq_lines(c, rid)
        from core import defaults
        return render_template("boq.html", b=b, o=one(c, "opps", b["opp_id"], "opportunity"), rows=rows, edit=edit, err=err, lines=list(LINES.items()), packages=packages(), units=[*dict.fromkeys(["nos.", *(x["unit"] for x in rows if x["unit"]), *defaults.APP["units"]])], stop=presale.not_ready(c, rid) if b["status"] in B_OPEN else [],
                               versions=c.execute("SELECT id, version, status FROM boqs WHERE number = ? ORDER BY version DESC", (b["number"],)).fetchall(), diff=presale.compare(c, b), affected=presale.affected(c, b) if b["status"] == "Frozen" and can(g.user, "rfq.view") else [], remarks=presale.remarks_of(c, "boq", rid), people=everyone(), sources=presale.SOURCES,
                               tasks=tasks_on(c, f"/boqs/{rid}"), papers=files.of(c, "boq", rid).get(rid, []), hist=db.history(c, "boq", rid), by=one(c, "users", b["by_id"], "user")["name"]), 400 if err else 200

    app.jinja_env.globals["lines_of_boq"] = lambda rows: [(x["id"], f"{x['pos'] + 1}. {x['descr'][:60]}") for x in rows if "id" in x.keys()]      # noqa: SIM118 - a database row
    B_OPEN = ("Draft", "For Review", "Changes Requested")

    @app.post("/boqs/<int:rid>/move")
    @need("design.edit")
    def boq_move(rid):
        if request.form.get("to") == "Revise":
            return act(lambda: presale.revise(con(), g.user, rid, request.form.get("reason")), "New version created. The frozen one stays as it is.", lambda b: url_for("boq", rid=b or rid))
        return act(lambda: presale.move_boq(con(), g.user, rid, request.form), lambda to: f"{to}.", url_for("boq", rid=rid))

    # ---------------- RFQs
    @app.get("/rfqs")
    @need("rfq.view")
    def rfqs():
        s, t = request.args.get("s", "open"), db.today()
        rows, pg = listing("SELECT r.*, (SELECT COUNT(*) FROM rfq_vendors WHERE rfq_id = r.id) n, (SELECT COUNT(*) FROM rfq_vendors WHERE rfq_id = r.id AND status = 'Replied') got, (SELECT COUNT(*) FROM rfq_lines WHERE rfq_id = r.id) lines FROM rfqs r WHERE " + ("r.status <> 'Closed'" if s == "open" else "1 = 1"), (), "r.status = 'Closed', r.reply_by, r.id DESC")  # noqa: S608
        out = [{"cells": [{"t": r["title"], "url": f"/rfqs/{r['id']}", "sub": r["number"]}, r["purpose"], r["lines"], f"{r['got']} of {r['n']}", {"pill": r["status"]}, {"pill": show_date(r["reply_by"]), "cls": "late"} if r["reply_by"] < t and r["status"] == "Sent" and r["got"] < r["n"] else show_date(r["reply_by"])]} for r in rows]
        return render_template("list2.html", title="RFQs And Quotes", sub="One RFQ goes to several vendors with the same lines and the same reply date", rows=out, pg=pg, cols=[("RFQ", "roomy"), ("Purpose", ""), ("Lines", "num"), ("Replies", ""), ("Status", ""), ("Reply by", "nowrap")],
                               tabs=[("Open", "/rfqs", s == "open"), ("All", "/rfqs?s=all", s == "all"), ("Validity", "/rfqs/validity", False)], main=("New RFQ", "/rfqs/new") if can(g.user, "buy.edit") else None, empty=("No RFQs here", "An RFQ starts from a frozen BOQ, a purchase request, a sales order, or a typed list."))

    @app.get("/rfqs/validity")
    @need("rfq.view")
    def rfq_validity():
        groups, t = [("Ended", []), ("Ends within 7 days", []), ("Ends within 15 days", []), ("Ends within 30 days", []), ("Later", [])], date.fromisoformat(db.today())
        for k in rfq.ending(con()):
            n = (date.fromisoformat(k["valid_until"]) - t).days
            groups[0 if n < 0 else 1 if n <= 7 else 2 if n <= 15 else 3 if n <= 30 else 4][1].append({"cells": [{"t": k["descr"][:120], "url": f"/rfqs/{k['rfq_id']}", "sub": k["number"]}, k["vendor"], f"{k['qty']} {k['unit']}", fmt_inr(k["rate"]), show_date(k["valid_until"])]})
        return render_template("blocks.html", title="Validity of locked prices", sub="Prices that are locked and not yet on a vendor PO", blocks=[(n, [("Line", "roomy"), ("Vendor", ""), ("Quantity", "num"), ("Rate", "num"), ("Valid until", "nowrap")], r) for n, r in groups if r], tabs=[("Open", "/rfqs", False), ("All", "/rfqs?s=all", False), ("Validity", "/rfqs/validity", True)],
                               empty=("No locked prices", "Prices are locked on the page of their RFQ."))

    @app.route("/rfqs/new", methods=["GET", "POST"])
    @need("rfq.edit")
    def rfq_new():
        """From a frozen BOQ (?boq=), a purchase request (?request=), a project (?project=), or a typed list."""
        c, a, err = con(), request.values, None
        src = source_of(c, a)
        if not src and not can(g.user, "buy.edit"):
            abort(403)
        if request.method == "POST":
            try:
                if src:
                    want = set(request.form.getlist("pick"))
                    lines = [x for x in src["lines"] if x["key"] in want]
                else:
                    lines = rfq.typed_lines(grid_rows(("line", "descr", "make", "hsn", "unit", "qty", "gst_pct")))
                known = {n.lower(): (i, e) for i, n, e in names("vendors")}
                vendors = [(n, *known.get(n.lower(), ("", ""))) for n in [*request.form.getlist("vendor"), *(request.form.get("more") or "").split("\n")] if n.strip()]
                f = {**request.form.to_dict(), **(src["head"] if src else {"purpose": request.form.get("purpose") if request.form.get("purpose") in ("Stock", "Office") else "Stock"})}
                rid = rfq.create(c, g.user, f, lines, vendors)
                flash("RFQ created. Print it or write the email, then mark each vendor as sent.", "ok")
                return redirect(url_for("rfq_page", rid=rid))
            except Problem as e:
                err = str(e)
        return render_template("rfq_new.html", src=src, err=err, v=request.form if err else {"reply_by": (date.today() + timedelta(days=7)).isoformat(), "title": src["title"] if src else "", "purpose": a.get("purpose") or "Stock"}, vendors=names("vendors"), picked=set(request.form.getlist("vendor")), lines=list(LINES.items()),
                               rows=grid_rows(("line", "descr", "make", "hsn", "unit", "qty", "gst_pct")) if err and not src else [{}]), 400 if err else 200

    def source_of(c, a):
        keys = ("line", "descr", "make", "hsn", "unit", "qty", "gst_pct")
        if rid_of(a.get("boq", "")):
            b = one(c, "boqs", rid_of(a["boq"]), "BOQ")
            if b["status"] != "Frozen":
                raise Problem("Freeze the BOQ first. An RFQ refers to a frozen version.")
            asked = {r[0] for r in c.execute("SELECT b.uid FROM rfq_lines l JOIN rfqs r ON r.id = l.rfq_id JOIN boq_lines b ON b.id = l.boq_line_id WHERE r.boq_id IN (SELECT id FROM boqs WHERE number = ?)", (b["number"],))}
            return {"title": b["title"], "name": f"{b['number']} version {b['version']}", "key": ("boq", b["id"]), "head": {"purpose": "Quotation", "boq_id": b["id"]}, "lines": [{**{k: x[k] for k in keys}, "descr": x["descr"] + (f"\nApproved alternatives: {x['alternatives']}" if x["alternatives"] else ""), "make": " ".join(y for y in (x["make"], x["model"]) if y), "key": str(x["id"]), "boq_line_id": x["id"], "group": x["package"] or x["section"], "asked": x["uid"] in asked} for x in presale.boq_lines(c, b["id"])]}
        if rid_of(a.get("request", "")):
            r = one(c, "requests", rid_of(a["request"]), "request")
            if r["status"] not in ("Approved", "Ordered"):
                raise Problem("This request is not approved yet.")
            return {"title": r["note"] or r["number"], "name": r["number"], "key": ("request", r["id"]), "head": {"purpose": r["purpose"], "project_id": r["project_id"], "request_id": r["id"]},
                    "lines": [{**{k: x[k] for k in keys}, "key": str(x["id"]), "request_line_id": x["id"], "order_line_id": x["order_line_id"], "group": "", "asked": bool(c.execute("SELECT 1 FROM rfq_lines WHERE request_line_id = ?", (x["id"],)).fetchone())} for x in c.execute("SELECT * FROM request_lines WHERE request_id = ? ORDER BY pos", (r["id"],)).fetchall()]}
        if rid_of(a.get("project", "")):
            p = one(c, "projects", rid_of(a["project"]), "project")
            return {"title": p["title"], "name": p["number"], "key": ("project", p["id"]), "head": {"purpose": "Project", "project_id": p["id"]}, "lines": [{**{k: x[k] for k in keys}, "key": str(x["id"]), "order_line_id": x["id"], "group": x["part"], "asked": bool(c.execute("SELECT 1 FROM rfq_lines WHERE order_line_id = ?", (x["id"],)).fetchone())}
                                                                                                                                                                            for x in c.execute("SELECT * FROM order_lines WHERE project_id = ? AND CAST(qty AS REAL) > 0 ORDER BY pos, id", (p["id"],)).fetchall()]}
        return None

    @app.get("/rfqs/<int:rid>")
    @need("rfq.view")
    def rfq_page(rid):
        c, r = con(), one(con(), "rfqs", rid, "RFQ")
        b = rfq.board(c, rid)
        locks = {x["id"]: rfq.live(c, x["id"]) for x in b["lines"]}
        offers = [o["id"] for v in b["vendors"] for o in v["rounds"]]
        return render_template("rfq.html", r=r, b=b, locks=locks, extra=rfq.EXTRA, docs=files.of(c, "offer", *offers), hist=db.history(c, "rfq", rid), tasks=tasks_on(c, f"/rfqs/{rid}"), vendors=names("vendors"), ready=rfq.for_po(c, rfq_id=rid), proj=one(c, "projects", r["project_id"], "project") if r["project_id"] else None,
                               boq_=one(c, "boqs", r["boq_id"], "BOQ") if r["boq_id"] else None, by=one(c, "users", r["by_id"], "user")["name"], left={x["id"]: rfq.D(x["qty"]) - sum(rfq.D(k["qty"]) for k in locks[x["id"]]) for x in b["lines"]}, soon=(date.today() + timedelta(days=30)).isoformat())

    @app.post("/rfqs/<int:rid>/vendor")
    @need("rfq.edit")
    def rfq_vendor(rid):
        n = request.form.get("vendor") or ""
        hit = next((x for x in names("vendors") if x[1].lower() == n.strip().lower()), ("", "", ""))
        return act(lambda: rfq.add_vendor(con(), g.user, rid, n, hit[0], request.form.get("email") or hit[2]), "Vendor added.", url_for("rfq_page", rid=rid))

    @app.post("/rfq-vendors/<int:rid>/move")
    @need("rfq.edit")
    def rfq_vendor_move(rid):
        v = one(con(), "rfq_vendors", rid, "vendor")
        return act(lambda: rfq.move_vendor(con(), g.user, rid, request.form.get("to")), "Saved.", url_for("rfq_page", rid=v["rfq_id"]))

    @app.post("/rfq-vendors/<int:rid>/offer")
    @need("rfq.edit")
    def rfq_offer(rid):
        v = one(con(), "rfq_vendors", rid, "vendor")
        lines = con().execute("SELECT id, pos, descr FROM rfq_lines WHERE rfq_id = ? ORDER BY pos", (v["rfq_id"],)).fetchall()

        def go():
            rates = {x["id"]: request.form.get(f"r{x['id']}", "") for x in lines}
            f = request.files.get("sheet")
            if f and f.filename:
                rates = {**rates, **rates_from(f, lines)}
            oid = rfq.offer(con(), g.user, rid, request.form, rates)
            up = [(x.filename, x.read()) for x in request.files.getlist("file") if x.filename]
            if up:
                files.add(con(), g.user, app.config["DATA"], "offer", oid, up)
        return act(go, "Price entered as a new round.", url_for("rfq_page", rid=v["rfq_id"]))

    def rates_from(f, lines):
        """The Excel sheet of the RFQ that the vendor filled in: line number in the first column, rate under Rate."""
        rows = sheet_rows(f)
        low = lambda x: str(x or "").strip().lower()  # noqa: E731
        head = next((n for n, r in enumerate(rows[:40]) if any(low(x).startswith("rate") for x in r)), None)
        if head is None:
            raise Problem("The sheet has no column named Rate.")
        at, by = next(i for i, x in enumerate(rows[head]) if low(x).startswith("rate")), {x["pos"] + 1: x["id"] for x in lines}
        return {by[int(float(r[0]))]: str(r[at]) for r in rows[head + 1:] if r and low(r[0]).replace(".0", "").isdigit() and int(float(r[0])) in by and at < len(r) and r[at] not in (None, "")}

    @app.post("/rfqs/<int:rid>/lock")
    @need("rfq.edit")
    def rfq_lock(rid):
        def go():
            picks = []
            for k, v in request.form.items():
                if k.startswith("v") and k[1:].replace("_", "").isdigit() and rid_of(v):
                    line = k[1:].partition("_")[0]
                    picks.append((int(line), rid_of(v), request.form.get(f"q{k[1:]}", "")))
            if not picks:
                raise Problem("Select the vendor of at least one line.")
            return rfq.lock(con(), g.user, rid, picks, request.form.get("reason"))
        return act(go, lambda n: f"{n} {'price' if n == 1 else 'prices'} locked.", url_for("rfq_page", rid=rid) + "#lock")

    @app.post("/locks/<int:rid>/undo")
    @need("rfq.edit")
    def lock_undo(rid):
        r = con().execute("SELECT l.rfq_id FROM locks k JOIN rfq_lines l ON l.id = k.rfq_line_id WHERE k.id = ?", (rid,)).fetchone()
        return act(lambda: rfq.unlock(con(), g.user, rid, request.form.get("reason")), "Unlocked.", url_for("rfq_page", rid=r["rfq_id"]) if r else url_for("rfqs"))

    @app.post("/rfqs/<int:rid>/close")
    @need("rfq.edit")
    def rfq_close(rid):
        return act(lambda: rfq.close(con(), g.user, rid, request.form.get("rev"), request.form.get("to") == "open"), "Done.", url_for("rfq_page", rid=rid))

    @app.get("/rfqs/<int:rid>/pdf")
    @need("rfq.view")
    def rfq_pdf(rid):
        c, r = con(), one(con(), "rfqs", rid, "RFQ")
        lines = c.execute("SELECT * FROM rfq_lines WHERE rfq_id = ? ORDER BY pos", (rid,)).fetchall()
        return Response(printing.rfq(r, lines, db.get_setting(c, "company")), mimetype="application/pdf", headers={"Content-Disposition": f'inline; filename="RFQ {r["number"].replace("/", "-")}.pdf"'})

    @app.get("/rfqs/<int:rid>/sheet")
    @need("rfq.view")
    def rfq_sheet(rid):
        from openpyxl import Workbook
        from openpyxl.styles import Font
        c, r = con(), one(con(), "rfqs", rid, "RFQ")
        wb = Workbook()
        ws = wb.active
        ws.title = "RFQ"
        ws.append([f"Request for quotation {r['number']}, {db.get_setting(c, 'company')['name']}"])
        ws.append([f"{r['title']}. Reply by {show_date(r['reply_by'])}. Fill in the column Rate; leave it empty for a line you do not quote."])
        ws.append([])
        ws.append(["No.", "Description", "Make", "HSN", "Quantity", "Unit", "Rate (INR, excluding GST)", "Remarks"])
        for x in c.execute("SELECT * FROM rfq_lines WHERE rfq_id = ? ORDER BY pos", (rid,)):
            ws.append([x["pos"] + 1, safe(x["descr"]), safe(x["make"]), x["hsn"], float(rfq.D(x["qty"])), x["unit"]])
        for cell in [*ws[1], *ws[4]]:
            cell.font = Font(bold=True)
        for k, w_ in zip("ABCDEFGH", (6, 60, 22, 12, 11, 9, 24, 30), strict=True):
            ws.column_dimensions[k].width = w_
        out = io.BytesIO()
        wb.save(out)
        return Response(out.getvalue(), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="RFQ {r["number"].replace("/", "-")}.xlsx"'})

    def safe(v):
        return "'" + v if str(v)[:1] in "=+-@" else v

    @app.get("/rfq-vendors/<int:rid>/email")
    @need("rfq.view")
    def rfq_email(rid):
        """The email to one vendor, in the mail program of this PC. Nothing of our prices or the other vendors is in it."""
        v = one(con(), "rfq_vendors", rid, "vendor")
        r, co = one(con(), "rfqs", v["rfq_id"], "RFQ"), db.get_setting(con(), "company")
        words = (f"Dear Sir or Madam,\n\nPlease send us your quotation for the items in our request {r['number']}, {r['title']}. The list is attached.\n\nWe need it by {show_date(r['reply_by'])}. Please state the validity, delivery period, warranty and payment terms, and the freight if it is extra."
                 + (f"\n\n{r['note']}" if r["note"] else "") + f"\n\nRegards,\n{g.user['name']}\n{co['name']}")
        return redirect(f"mailto:{web_quote(v['email'])}?subject={web_quote('Request for quotation ' + r['number'])}&body={web_quote(words)}")

    # ---------------- pricing
    @app.get("/pricing")
    @need("margin.view")
    def pricing_list():
        out = []
        for b in con().execute("SELECT b.*, o.customer FROM boqs b JOIN opps o ON o.id = b.opp_id WHERE b.status = 'Frozen' AND o.stage NOT IN ('Lost') ORDER BY b.id DESC LIMIT 200").fetchall():
            s = rfq.sheet(con(), b["id"])
            m, ok = rfq.decision(con(), b["id"], s)
            out.append({"cells": [{"t": b["title"], "url": f"/pricing/{b['id']}", "sub": f"{b['number']} version {b['version']}, {b['customer']}"}, f"{round(s['backed'] * 100)}%", rupees(int(s["cost"] * 100)) if s["cost"] else "", rupees(int(s["sell"] * 100)) if s["sell"] else "", f"{s['margin']:.1f}%" if s["margin"] is not None else "",
                                  {"pill": "Quoted"} if b["quote"] else {"pill": "Approved"} if ok else {"pill": "Decision asked", "cls": "due"} if m and m["status"] == "Asked" and m["mark"] == s["mark"] else {"pill": "Ready for decision", "cls": "due"} if s["ready"] else {"pill": "Prices missing", "cls": "late"}]})
        return render_template("list2.html", title="Pricing", sub="Cost from locked vendor prices, selling rates, and the margin decision before a quotation", rows=out, pg={"page": 1, "more": False}, cols=[("BOQ", "roomy"), ("Cost from vendors", "num"), ("Cost", "num"), ("Selling value", "num"), ("Margin", "num"), ("Status", "")], tabs=[], empty=("No frozen BOQ yet", "Pricing begins when a BOQ is frozen."))

    PRICE = ("id", "budget", "budget_note", "added", "margin", "rate")

    @app.route("/pricing/<int:rid>", methods=["GET", "POST"])
    @need("margin.view")
    def pricing(rid):
        c, b, err = con(), one(con(), "boqs", rid, "BOQ"), None
        if request.method == "POST":
            if not can(g.user, "rfq.edit"):
                abort(403)
            try:
                rows = {rid_of(r["id"]): r for r in grid_rows(PRICE)}
                every = request.form.get("all_margin", "").strip()
                if every:
                    rows = {k: {**r, "margin": every, "rate": ""} for k, r in rows.items()}
                rfq.save_prices(c, g.user, rid, request.form.get("rev"), rows)
                flash("Prices saved.", "ok")
                return redirect(url_for("pricing", rid=rid))
            except Problem as e:
                err = str(e)
        s = rfq.sheet(c, rid)
        m, ok = rfq.decision(c, rid, s)
        o = one(c, "opps", b["opp_id"], "opportunity")
        return render_template("pricing.html", b=b, o=o, s=s, m_=m, ok=ok, err=err, edit=b["status"] == "Frozen" and can(g.user, "rfq.edit") and o["stage"] not in ("Won", "Lost"), skipped=rfq.skipped(c, b["opp_id"], b), typed={r["id"]: r for r in grid_rows(PRICE)} if err else {}, hist=db.history(c, "boq", rid)), 400 if err else 200

    @app.post("/pricing/<int:rid>/move")
    @need("rfq.edit")
    def pricing_move(rid):
        to = request.form.get("to")
        if to == "ask":
            return act(lambda: rfq.ask(con(), g.user, rid, request.form.get("reason")), "The margin decision is asked for.", url_for("pricing", rid=rid))
        if to == "quote":
            def go():
                if not can(g.user, "quotes.edit"):
                    raise Problem("A quotation is made by Sales, an Admin or the Owner.")
                s = rfq.sheet(con(), rid)
                if not rfq.decision(con(), rid, s)[1]:
                    raise Problem("The margin decision does not stand. Ask for it with the present prices.")
                b = one(con(), "boqs", rid, "BOQ")
                return make_quote(one(con(), "opps", b["opp_id"], "opportunity"), b, s)
            return act(go, "Quotation drafted from the BOQ.", lambda q: f"/app/#quote:{q}" if q else url_for("pricing", rid=rid))
        return act(lambda: rfq.decide(con(), g.user, rid, request.form), lambda x: f"Margin {x.lower()}.", url_for("pricing", rid=rid))

    # ---------------- vendor POs from locked prices
    @app.post("/rfqs/<int:rid>/po")
    @need("buy.edit")
    def rfq_po(rid):
        """One vendor PO for the locked prices of one vendor."""
        r = one(con(), "rfqs", rid, "RFQ")
        return act(lambda: make_po(rfq.for_po(con(), rfq_id=rid).get(request.form.get("vendor", ""), []), r), "Vendor PO drafted with the locked prices.", lambda p: f"/app/#vendor_po:{p}" if p else url_for("rfq_page", rid=rid))

    def make_po(locks, r, order=None, project=None):
        c, trade = con(), app.config["TRADE"]
        if not locks:
            raise Problem("No locked price of this vendor waits for a PO.")
        ended = [k for k in locks if k["valid_until"] < db.today()]
        if ended:
            raise Problem(f"The price of {len(ended)} {'line has' if len(ended) == 1 else 'lines have'} ended. Enter a new round and lock it again.")
        p = project or (one(c, "projects", r["project_id"], "project") if r["project_id"] else None)
        order = order or (store().get_doc("orders", p["ext"]) if p and p["ext"] else None)
        name, master = locks[0]["vendor"], next((m for m in store().load_docs("masters/vendors", None)[0] if (m.get("name") or "").lower() == locks[0]["vendor"].lower()), None)
        o = one(c, "offers", locks[0]["offer_id"], "price")
        d = trade.act(g.user, "new_vendor_doc", "vendor_po", "VA")
        vend = {k: (master or {}).get(k) or "" for k in ("contact", "phone", "email", "gstin", "address", "designation")} | {"name": name, "state_code": (master or {}).get("state_code") or "36"}
        items = []
        for k in locks:
            ol = c.execute("SELECT ext, line FROM order_lines WHERE id = ?", (k["order_line_id"] or 0,)).fetchone()
            items.append({"type": "item", "desc": k["descr"], "make": k["make"], "hsn": k["hsn"], "qty": k["qty"], "unit": k["unit"], "rate": k["rate"], "gst_pct": k["gst_pct"], "sline": k["line"], **({"so_line": ol["ext"]} if ol and ol["ext"] else {}), "lock_id": k["id"]})
        d.update(vendor=vend, items=items, sline=locks[0]["line"], payment_terms=o["terms"], rfq_id=r["id"], rfq_no=r["number"], purpose=r["purpose"], vendor_ref=o["ref"], **({"so_id": order["id"], "so_no": order["doc_no"]} if order else {"project_ref": p["ref"], "project_no": p["number"]} if p and p["ref"] else {}))
        d = trade.act(g.user, "save_vendor_doc", "vendor_po", d)
        rfq.used(c, g.user, [k["id"] for k in locks], d["id"], d.get("doc_no") or name)
        return d["id"]
    app.config["MAKE_PO"] = make_po

    # ---------------- packages
    @app.route("/packages", methods=["GET", "POST"])
    @need("design.view")
    def packages_page():
        if request.method == "POST":
            if not can(g.user, "items.edit"):
                abort(403)

            def go():
                f = request.form
                with tx(con()):
                    if rid_of(f.get("id", "")):
                        p = one(con(), "packages", rid_of(f["id"]), "package")
                        con().execute("UPDATE packages SET name = ?, line = ?, active = ?, rev = rev + 1 WHERE id = ?", (sales.text(f.get("name"), "Package", 60, need=True), sales.choice(f.get("line"), list(LINES), "Service line"), int(f.get("active") == "yes"), p["id"]))
                    else:
                        n = sales.text(f.get("name"), "Package", 60, need=True)
                        if con().execute("SELECT 1 FROM packages WHERE name = ?", (n,)).fetchone():
                            raise Problem("There is a package with this name.")
                        con().execute("INSERT INTO packages (name, line) VALUES (?, ?)", (n, sales.choice(f.get("line"), list(LINES), "Service line")))
            return act(go, "Saved.", url_for("packages_page"))
        return render_template("packages.html", rows=con().execute("SELECT * FROM packages ORDER BY line, name").fetchall(), lines=list(LINES.items()))


def tasks_on(c, ref):
    return c.execute("SELECT w.*, u.name owner FROM work w JOIN users u ON u.id = w.owner_id WHERE w.ref = ? AND w.status NOT IN ('Completed', 'Cancelled') ORDER BY w.due", (ref,)).fetchall()

