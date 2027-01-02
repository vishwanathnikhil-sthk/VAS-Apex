"""Purchase And Material: requests, delivery tracking, stores and transfers; and the check of new vendors. Rules live in stores.py and recover.py."""
from datetime import date

from flask import abort, flash, g, redirect, render_template, request, url_for

from . import buy, db, plan, presale, recover, rfq, site, stores
from .access import can
from .db import Problem
from .pages_work import grid_rows, live_projects
from .process import docs
from .rules.calc import fmt_inr, to_dec
from .books import HQ
from .rules.pricing import LINES
from .sales import one, show_date
from .web import act, con, listing, need, rid_of, rupees

ROWS = ("line", "descr", "make", "qty", "unit", "cost")


def qty(v):
    return f"{v.normalize():f}" if v else ""


def late(d, done=False):
    return {"pill": show_date(d), "cls": "late"} if d and d < db.today() and not done else show_date(d)


def on_pos(con, ids):
    """{request line: quantity on vendor POs that count}, from the POs themselves."""
    out = {}
    for d in docs(con, "purchase"):
        if d.get("kind") == "vendor_po" and d.get("status") != "Cancelled":
            for x in d.get("items") or []:
                if x.get("request_line") in ids:
                    out[x["request_line"]] = out.get(x["request_line"], stores.D0) + to_dec(x.get("qty") or 0)
    return out


stores.ON_PO["of"] = on_pos


def add(app):  # noqa: C901 - one flat list of routes
    def store():
        return app.config["TRADE"].store()

    # ---------------- requests
    @app.get("/requests")
    @need("request.view")
    def requests_():
        k = "Material" if request.args.get("k") == "Material" else "Purchase"
        s = request.args.get("s", "open")
        cond, args = ["r.kind = ?"], [k]
        cond.append({"open": "r.status IN ('Waiting For Approval', 'Approved')", "wait": "r.status = 'Waiting For Approval'", "mine": "r.by_id = ?"}.get(s, "1 = 1"))
        if s == "mine":
            args.append(g.user["id"])
        rows, pg = listing(f"SELECT r.*, p.title proj, u.name who, (SELECT COUNT(*) FROM request_lines WHERE request_id = r.id) n FROM requests r LEFT JOIN projects p ON p.id = r.project_id JOIN users u ON u.id = r.by_id WHERE {' AND '.join(cond)}", args, "r.status NOT IN ('Waiting For Approval', 'Approved'), r.needed, r.id DESC")  # noqa: S608 - fixed words
        out = [{"cells": [{"t": r["note"] or r["proj"] or r["purpose"], "url": f"/requests/{r['id']}", "sub": f"{r['number']}" + (f", {r['proj']}" if r["proj"] else "" if not r["note"] else f", {r['purpose'].lower()}")}, r["n"], r["who"], {"pill": r["status"]}, late(r["needed"], r["status"] not in ("Waiting For Approval", "Approved"))]} for r in rows]
        base = f"/requests?k={k}&s="
        return render_template("list2.html", title=f"{k} Requests", sub="What is needed, before it is purchased" if k == "Purchase" else "What a site needs, from the store or from a vendor", rows=out, pg=pg, cols=[("Request", "roomy"), ("Lines", "num"), ("Asked by", ""), ("Status", ""), ("Needed by", "nowrap")],
                               tabs=[("Open", base + "open", s == "open"), ("Waiting For Approval", base + "wait", s == "wait"), ("Mine", base + "mine", s == "mine"), ("All", base + "all", s == "all")], main=(f"New {k} Request", f"/requests/new?kind={k}") if can(g.user, "request.add") else None, empty=("No requests here", ""))

    @app.route("/requests/new", methods=["GET", "POST"])
    @need("request.add")
    def request_new():
        c, a, err = con(), request.values, None
        pid = rid_of(a.get("project", "")) or rid_of(a.get("project_id", ""))
        p = one(c, "projects", pid, "project") if pid else None
        kind = "Material" if a.get("kind") == "Material" or g.user["role"] == "Site Engineer" else "Purchase"
        v = {"kind": kind, "purpose": "Project" if p else a.get("purpose") if a.get("purpose") in ("Stock", "Office") else "Project", "needed": a.get("needed") or "", "note": a.get("note") or "", "reason": a.get("reason") or ""}
        cost = can(g.user, "cost.view")
        if request.method == "POST":
            rows = [{"order_line_id": i, "qty": q, "cost": k} for i, q, k in zip(request.form.getlist("order_line_id"), request.form.getlist("o_qty"), request.form.getlist("o_cost") or [""] * 9999, strict=False)]
            try:
                rid = stores.save_request(c, g.user, request.form, rows + grid_rows(ROWS))
                flash("Request sent." if one(c, "requests", rid, "request")["status"] == "Waiting For Approval" else "Request saved. It is inside the order and budget, so it needs no approval.", "ok")
                return redirect(url_for("request_page", rid=rid))
            except Problem as e:
                err = str(e)
        items = []
        if p and p["kind"] == "Order":
            used, have = stores.asked(c, pid), {x["item"]: x["left"] for x in stores.board(c, 1)}
            want = {rid_of(x) for x in request.args.getlist("line")}
            items = [{**o, "asked": used.get(o["id"]), "stock": have.get(stores.key(o["descr"], o["unit"]))} for o in site.status(c, pid) if not want or o["id"] in want]
        typed = {rid_of(i): q for i, q in zip(request.form.getlist("order_line_id"), request.form.getlist("o_qty"), strict=False)} if err else {}
        return render_template("request_new.html", v=v, p=p, items=items, err=err, cost=cost, typed=typed, projects=live_projects(), rows=grid_rows(ROWS) if err else ([] if items else [{}]), lines=[*LINES.items(), (HQ, "Company")]), 400 if err else 200

    @app.get("/requests/<int:rid>")
    @need("request.view")
    def request_page(rid):
        c, r = con(), one(con(), "requests", rid, "request")
        p = one(c, "projects", r["project_id"], "project") if r["project_id"] else None
        lines, got, u, rev = stores.request_lines(c, rid), stores.covered(c, rid), g.user, {"rev": r["rev"]}
        have = {x["item"]: x["left"] for x in stores.board(c, 1)}
        why, acts, post = {"n": "reason", "l": "Reason", "t": "area", "need": True}, [], f"/requests/{rid}/move"
        boss, wait, open_ = can(u, "request.approve"), r["status"] == "Waiting For Approval", r["status"] == "Approved"
        rest = {x["id"]: to_dec(x["qty"]) - got[x["id"]] for x in lines}
        if wait and boss:
            acts += [{"name": "Approve", "post": post, "hide": {**rev, "to": "Approved"}, "main": True}, {"name": "Reject", "post": post, "hide": {**rev, "to": "Refused"}, "fields": [why]}]
        if open_ and can(u, "stores.edit") and any(have.get(stores.key(x["descr"], x["unit"])) and rest[x["id"]] > 0 for x in lines) and p:
            acts.append({"name": "Issue From Store", "url": f"/stores/transfer?request={rid}", "main": True})
        if open_ and can(u, "buy.edit") and any(v > 0 for v in rest.values()):
            acts += [{"name": "New RFQ", "url": f"/rfqs/new?request={rid}", "main": True}, {"name": "New Vendor PO", "url": f"/requests/{rid}/po"}]
        if r["status"] in ("Waiting For Approval", "Approved") and not any(got.values()) and (r["by_id"] == u["id"] or boss):
            acts.append({"name": "Cancel Request", "post": post, "hide": {**rev, "to": "Cancelled"}, "fields": [why]})
        elif r["status"] in ("Approved", "Ordered") and (r["by_id"] == u["id"] or boss):
            acts.append({"name": "Close Request", "post": post, "hide": {**rev, "to": "Closed"}, "fields": [why]})
        rows = [{"cells": [{"t": x["descr"], "sub": x["make"]}, {"line": x["line"]}, f"{x['qty']} {x['unit']}", qty(got[x["id"]]), qty(have.get(stores.key(x["descr"], x["unit"]))), {"pill": "Ordered", "cls": "done"} if rest[x["id"]] <= 0 else {"pill": "To Order", "cls": "due"} if open_ else ""]} for x in lines]
        rfqs = c.execute("SELECT * FROM rfqs WHERE request_id = ?", (rid,)).fetchall()
        blocks = [{"head": "Lines", "cols": [("Item", "roomy"), ("Service line", ""), ("Requested", "num"), ("Ordered or issued", "num"), ("In store", "num"), ("", "")], "rows": rows}]
        if rfqs and can(u, "rfq.view"):
            blocks.append({"head": "RFQs", "cols": [("RFQ", "roomy"), ("Status", "")], "rows": [{"cells": [{"t": q["title"], "url": f"/rfqs/{q['id']}", "sub": q["number"]}, {"pill": q["status"]}]} for q in rfqs]})
        return render_template("page.html", title=r["note"] or f"{r['kind']} request", sub=r["number"], pill={"pill": r["status"]}, acts=acts, blocks=blocks, hist=db.history(c, "request", rid),
                               facts=[("Project", {"t": p["title"], "url": f"/projects/{p['id']}"} if p else ""), ("Purpose", r["purpose"]), ("Needed by", show_date(r["needed"])), ("Asked by", one(c, "users", r["by_id"], "user")["name"]), ("Why it needs approval" if r["outside"] else "", r["reason"] if r["outside"] else "")])

    @app.post("/requests/<int:rid>/move")
    @need("request.add")
    def request_move(rid):
        return act(lambda: stores.move_request(con(), g.user, rid, request.form), lambda to: f"{'Rejected' if to == 'Refused' else to}.", url_for("request_page", rid=rid))

    @app.get("/requests/<int:rid>/po")
    @need("buy.edit")
    def request_po(rid):
        """What is left of an approved request, for a new vendor PO."""
        c, r = con(), one(con(), "requests", rid, "request")
        if r["status"] != "Approved":
            raise Problem("This request is not approved yet, or all of it is ordered.")
        p = one(c, "projects", r["project_id"], "project") if r["project_id"] else None
        got, ext = stores.covered(c, rid), {o["id"]: o["ext"] for o in c.execute("SELECT id, ext FROM order_lines WHERE project_id = ?", (r["project_id"] or 0,))}
        items = [{"type": "item", "desc": x["descr"], "make": x["make"], "hsn": x["hsn"], "qty": f"{to_dec(x['qty']) - got[x['id']]:f}", "unit": x["unit"], "rate": x["cost"] if to_dec(x["cost"]) and can(g.user, "cost.view") else "", "gst_pct": x["gst_pct"], "sline": x["line"] if x["line"] in LINES else "", "so_line": ext.get(x["order_line_id"]) or "", "request_line": x["id"]}
                 for x in stores.request_lines(c, rid) if to_dec(x["qty"]) > got[x["id"]]]
        return app.config["GO"](f"po:{p['ext'] if p and plan.has_order(p) else ''}", {"items": items, "due": r["needed"], "purpose": r["purpose"], "project": p["ref"] if p and p["kind"] != "Order" else ""})

    # ---------------- what of an order is still to be bought
    @app.route("/projects/<int:rid>/buy", methods=["GET", "POST"])
    @need("plan.view")
    def project_buy(rid):
        from .pages_work import project_tabs, the_project
        c, (p, cust), u = con(), the_project(rid), g.user
        o = c.execute("SELECT * FROM opps WHERE ordered = ? AND ordered <> ''", (p["ext"] or "-",)).fetchone()
        q = store().get_quote(o["quote"]) if o and o["quote"] else None
        locks = {}
        if q and q.get("boq_id"):
            for rows in rfq.for_po(c, boq_id=q["boq_id"]).values():
                for k in rows:
                    locks.setdefault(k["boq_uid"], []).append(k)
        order = store().get_doc("orders", p["ext"]) if p["kind"] == "Order" else None
        uid = {x.get("line_id"): x.get("boq_uid") for x in (order or {}).get("items") or []}
        rows, asked, have = site.status(c, rid), stores.asked(c, rid), {x["item"]: x["left"] for x in stores.board(c, 1)}
        usable = {}
        for r in rows:
            for k in locks.get(uid.get(r["ext"]), ()):
                usable.setdefault(r["id"], []).append((k, rfq.recheck(c, k, r)))
        if request.method == "POST":
            if not can(u, "buy.edit"):
                abort(403)
            want = {rid_of(x) for x in request.form.getlist("pick")}

            def go():
                take = {}
                for i, ks in usable.items():
                    for k, bad in ks:
                        if i in want and not bad:
                            take.setdefault(k["vendor"], []).append({**dict(k), "order_line_id": i})
                if not take:
                    raise Problem("Select at least one line whose agreed price can be used.")
                made = []
                for ks in take.values():
                    made.append(app.config["MAKE_PO"](ks, one(c, "rfqs", ks[0]["rfq_id"], "RFQ"), order, p))
                return made
            return act(go, lambda m: f"{len(m)} vendor {'PO' if len(m) == 1 else 'POs'} drafted with the prices of the quotation. Check and issue {'it' if len(m) == 1 else 'them'}.", lambda m: f"/app/#vendor_po:{m[0]}" if m and len(m) == 1 else "/app/#go=page:pos" if m else url_for("project_buy", rid=rid))
        money = can(u, "cost.view")
        out = []
        for r in rows:
            ks = usable.get(r["id"], [])
            words = [f"{k['vendor']}, ₹ {fmt_inr(k['rate'])}, {k['qty']} {k['unit']}, until {show_date(k['valid_until'])}" for k, _ in ks]
            bad = [b for _, x in ks for b in x]
            short = r["qty_d"] - r["on_po"]
            out.append({"cells": [{"t": f"{r['no']} {r['descr']}"[:300], "sub": r["make"]}, qty(r["qty_d"]), qty(asked.get(r["id"])), qty(r["on_po"]), qty(r["Delivered"]), qty(have.get(stores.key(r["descr"], r["unit"]))), {"t": "; ".join(words), "sub": ". ".join(bad) + (". Send a new RFQ for it" if bad else "")} if ks and money else "",
                                  {"tick": "pick", "v": r["id"], "label": f"Use the price of item {r['no']}", "on": True} if ks and not bad and short > 0 and can(u, "buy.edit") else {"pill": "Ordered", "cls": "done"} if short <= 0 else ""]})
        acts = []
        if can(u, "request.add") and p["status"] in ("Live", "Handed Over"):
            acts.append({"name": "New Material Request", "url": f"/requests/new?kind=Material&project={rid}"})
        if can(u, "rfq.edit") and can(u, "buy.edit") and p["status"] == "Live":
            acts.append({"name": "New RFQ", "url": f"/rfqs/new?project={rid}", "main": True})
        b = {"head": "Lines of the order", "cols": [("Item", "roomy"), ("Ordered by customer", "num"), ("Requested", "num"), ("On PO", "num"), ("At site", "num"), ("In store", "num"), ("Price agreed before the quotation" if money else "", ""), ("", "")], "rows": out, "empty": ("No lines", "The lines come from the sales order.")}
        if any(c_["cells"][-1].get("tick") for c_ in out if isinstance(c_["cells"][-1], dict)):
            b |= {"post": url_for("project_buy", rid=rid), "done": "New Vendor POs At Agreed Prices"}
        return render_template("page.html", title=p["title"], p=p, cust=cust, tabs=project_tabs(p, "buy"), acts=acts, blocks=[b])

    # ---------------- deliveries
    @app.get("/deliveries")
    @need("orders.view")
    def deliveries():
        c, only = con(), rid_of(request.args.get("project", ""))
        out, t = [], date.fromisoformat(db.today())
        for o in c.execute("SELECT p.*, v.name vend, j.title proj FROM pos p JOIN vendors v ON v.id = p.vendor_id LEFT JOIN projects j ON j.id = p.project_id WHERE p.kind = 'Purchase' AND p.status IN ('Sent', 'Part Received') AND (? = 0 OR p.project_id = ?) ORDER BY p.due, p.id", (only or 0, only or 0)).fetchall():
            got, lines = buy.got_by_line(c, o["id"]), buy.po_lines(c, o["id"])
            left = [x for x in lines if got.get(x["id"], stores.D0) < to_dec(x["qty"])]
            if not left:
                continue
            calls = presale.calls_of(c, "po", o["id"])
            last = next((x for x in calls if x["promised"]), None)
            new = last["promised"] if last else o["due"]
            n = (t - date.fromisoformat(new)).days
            moved = len({x["promised"] for x in calls if x["promised"]})
            out.append({"id": f"o{o['id']}", "cells": [{"t": o["vend"], "url": f"/app/#vendor_po:{o['ext']}", "sub": f"{o['number']}, {o['proj'] or (o['purpose'] or 'No project').lower()}"}, {"t": "; ".join(f"{x['descr'].splitlines()[0][:60]} ({qty(to_dec(x['qty']) - got.get(x['id'], stores.D0))} {x['unit']})" for x in left[:3]) + (f", and {len(left) - 3} more" if len(left) > 3 else "")},
                                  show_date(o["due"]), {"t": show_date(new) if last else "", "sub": f"Changed {moved} times" if moved > 1 else ""}, {"pill": f"{n} {'day' if n == 1 else 'days'} late", "cls": "late"} if n > 0 else {"pill": "On time", "cls": "done"}, {"t": show_date(calls[0]["on_day"]), "sub": calls[0]["note"][:80]} if calls else "",
                                  {"acts": [{"name": "Log Follow-Up", "slim": True, "post": f"/deliveries/{o['id']}/call", "title": f"Follow-up with {o['vend']}", "done": "Save", "fields": [{"n": "how", "l": "How", "t": "pick", "o": [(h, h) for h in presale.HOW], "v": "Call"}, {"n": "on_day", "l": "Date", "t": "date", "v": db.today(), "need": True}, {"n": "promised", "l": "Delivery now promised for", "t": "date"}, {"n": "note", "l": "What was said", "t": "area", "need": True}]}]} if can(g.user, "buy.edit") else ""]})
        return render_template("page.html", title="Delivery Tracking", sub="Every vendor PO with pending deliveries, the earliest promise first", filters=[{"n": "project", "l": "Project", "o": live_projects(), "v": only or "", "b": "All projects"}],
                               blocks=[{"cols": [("Vendor", ""), ("Pending", "roomy"), ("Promised on PO", "nowrap"), ("Promised now", "nowrap"), ("", ""), ("Last follow-up", ""), ("", "")], "rows": out, "empty": ("Nothing is on the way", "An issued vendor PO shows here until all of it is received.")}])

    @app.post("/deliveries/<int:rid>/call")
    @need("buy.edit")
    def delivery_call(rid):
        one(con(), "pos", rid, "order")
        return act(lambda: presale.call(con(), g.user, "po", rid, request.form), "Follow-up saved.", url_for("deliveries"))

    # ---------------- stores
    def places(also_sites=True):
        return con().execute("SELECT s.*, p.title proj, p.status pst FROM stores s LEFT JOIN projects p ON p.id = s.project_id WHERE s.active = 1 AND (s.project_id IS NULL OR ? = 1 AND p.status IN ('Live', 'Handed Over')) ORDER BY s.kind, s.name", (int(also_sites),)).fetchall()

    def name_of(s):
        return f"Site: {s['proj']}" if s["project_id"] else s["name"]

    @app.get("/stores")
    @need("stores.view")
    def stores_page():
        c, u = con(), g.user
        rows, money = places(), can(u, "buy.view")
        sid = rid_of(request.args.get("store", "")) or 1
        s = next((x for x in rows if x["id"] == sid), None) or one(c, "stores", sid, "store")
        have, edit = stores.board(c, s["id"]), can(u, "stores.edit")
        moves = c.execute("SELECT u.*, l.descr, l.unit, w.name who, p.title proj FROM lot_uses u JOIN lots l ON l.id = u.lot_id JOIN users w ON w.id = u.user_id LEFT JOIN projects p ON p.id = u.project_id WHERE l.store_id = ? ORDER BY u.id DESC LIMIT 40", (s["id"],)).fetchall()
        came = c.execute("SELECT l.*, w.name who FROM lots l JOIN users w ON w.id = l.user_id WHERE l.store_id = ? ORDER BY l.id DESC LIMIT 40", (s["id"],)).fetchall()
        acts = []
        if edit and have:
            acts.append({"name": "Transfer Material", "url": f"/stores/transfer?store={s['id']}", "main": True})
        if edit and not s["project_id"]:
            acts.append({"name": "Opening Stock", "post": "/stores/opening", "title": "Opening stock", "ask": "Stock that was there before Apex. Its value is entered with the opening balances, by journal.", "hide": {"store_id": s["id"]}, "done": "Save", "fields": [{"n": "descr", "l": "Material", "need": True, "max": 400}, {"n": "line", "l": "Service line", "t": "pick", "o": list(LINES.items())}, {"n": "qty", "l": "Quantity", "t": "num", "need": True}, {"n": "unit", "l": "Unit", "v": "nos.", "need": True}, *([{"n": "cost", "l": "Cost of one, without GST", "t": "num"}] if money else []), {"n": "day", "l": "Date", "t": "date", "v": db.today(), "need": True}]})
        if u["role"] in ("Owner", "Admin"):
            acts.append({"name": "New Store", "post": "/stores/new", "fields": [{"n": "name", "l": "Name", "need": True, "max": 80}, {"n": "state_code", "l": "State code", "v": "36", "max": 2}]})
        kinds = [("Used", "Consumed"), ("Wasted", "Wastage or breakage")] if s["project_id"] else [("Wasted", "Written off"), ("Count", "Stock count: the quantity found")]
        use = lambda x: {"acts": [{"name": "Record Use" if s["project_id"] else "Correct Stock", "slim": True, "post": "/stores/use", "hide": {"store_id": s["id"], "item": x["item"]}, "title": x["descr"][:80], "done": "Save", "fields": [{"n": "kind", "l": "Transaction type", "t": "pick", "o": kinds}, {"n": "qty", "l": f"Quantity, {x['unit']}", "t": "num", "need": True}, {"n": "day", "l": "Date", "t": "date", "v": db.today(), "need": True}, {"n": "note", "l": "Note", "h": "Needed for wastage and for a stock count"}]}]}  # noqa: E731
        blocks = [{"head": name_of(s) if s["id"] in [x["id"] for x in rows] else s["name"], "more": f"₹ {fmt_inr(sum(x['value'] for x in have) / 100)} without GST" if money and have else "", "cols": [("Material", "roomy"), ("Service line", ""), ("In stock", "num"), ("Oldest since", "nowrap"), *([("Value", "num")] if money else []), ("", "")],
                   "rows": [{"cells": [{"t": x["descr"]}, {"line": x["line"]}, f"{qty(x['left'])} {x['unit']}", show_date(x["oldest"]), *([rupees(x["value"])] if money else []), use(x) if edit else ""]} for x in have], "empty": ("Nothing in this store", "Material purchased for stock enters the store when its goods receipt is recorded." if not s["project_id"] else "Material sent from a store shows here. What a vendor delivered to the site is under Material on the project.")},
                  {"head": "Came in", "cols": [("Date", "nowrap"), ("Material", "roomy"), ("Quantity", "num"), ("From", ""), ("By", "")], "rows": [{"cells": [show_date(x["day"]), x["descr"][:200], f"{x['qty']} {x['unit']}", {"grn": "Goods receipt", "transfer": "Transfer", "opening": "Opening stock", "count": "Stock count", "surplus": "Surplus from a project"}.get(x["ref_kind"], ""), x["who"]]} for x in came if to_dec(x["qty"])]} if came else None,
                  {"head": "Went out", "cols": [("Date", "nowrap"), ("Material", "roomy"), ("Quantity", "num"), ("For", ""), ("By", "")], "rows": [{"cells": [show_date(x["day"]), x["descr"][:200], f"{x['qty']} {x['unit']}", {"t": {"Transfer": "Transfer", "Used": "Consumed", "Wasted": "Wastage", "Count": "Stock count"}[x["kind"]], "sub": ". ".join(y for y in (x["proj"] if x["kind"] == "Transfer" else "", x["note"]) if y)}, x["who"]]} for x in moves]} if moves else None]
        gap = stores.gap(c, db.today()) if can(u, "books.view") and not s["project_id"] else {}
        note = f"The accounts and the stores differ by ₹ {fmt_inr(sum(gap.values()) / 100)}, because vendor bills were above or below the rate of their PO." if gap else ""
        if gap and can(u, "books.edit"):
            acts.append({"name": "Post Difference", "post": "/stores/level", "ask": "The difference goes to Stock Adjustment, so the accounts show the value of the stores.", "fields": [{"n": "day", "l": "Date", "t": "date", "v": db.today(), "need": True}]})
        return render_template("page.html", title="Stores And Transfers", sub="The oldest stock goes out first. Material becomes a project’s cost when it goes to that project", acts=acts, note=note, filters=[{"n": "store", "l": "Store", "o": [(x["id"], name_of(x)) for x in rows], "v": s["id"], "b": "Central Store"}], blocks=[b for b in blocks if b])

    @app.route("/stores/transfer", methods=["GET", "POST"])
    @need("stores.edit")
    def transfer():
        c, a, err = con(), request.values, None
        r = one(c, "requests", rid_of(a.get("request", "")), "request") if a.get("request") else None
        sid = rid_of(a.get("store", "")) or rid_of(a.get("store_id", "")) or 1
        s = one(c, "stores", sid, "store")
        if request.method == "POST":
            try:
                f = request.form
                _a, b = stores.transfer(c, g.user, {**f.to_dict(), **({"project_id": f["to"][1:]} if f.get("to", "").startswith("p") else {"to_id": f.get("to")})}, grid_rows(("item", "qty", "request_line_id")))
                flash(f"Transferred to {b['name']}." + (" For another state, make a delivery challan with the GST papers and the e-way bill." if b["state_code"] != _a["state_code"] else ""), "ok")
                return redirect(url_for("request_page", rid=r["id"]) if r else url_for("stores_page", store=sid))
            except Problem as e:
                err = str(e)
        have = stores.board(c, sid)
        if r:
            got, by = stores.covered(c, r["id"]), {x["item"]: x for x in have}
            rows = [(by[k], x["id"], min(by[k]["left"], to_dec(x["qty"]) - got[x["id"]])) for x in stores.request_lines(c, r["id"]) if (k := stores.key(x["descr"], x["unit"])) in by and to_dec(x["qty"]) > got[x["id"]]]
        else:
            rows = [(x, "", None) for x in have]
        typed = request.form.getlist("qty") if err else []
        to = [(f"p{i}", n) for i, n in live_projects()] + [(x["id"], x["name"]) for x in places(False) if x["id"] != sid]
        want = a.get("to") or (f"p{r['project_id']}" if r and r["project_id"] else "")
        return render_template("page.html", title="Transfer Material", sub=f"From {s['name']}" + (f", for request {r['number']}" if r else ""), err=err, blocks=[{"head": "Material", "cols": [("Material", "roomy"), ("In stock", "num"), ("Quantity to send", "num")], "post": url_for("transfer"), "hide": {"store_id": sid, **({"request": r["id"]} if r else {})}, "done": "Transfer",
                               "rows": [{"cells": [{"t": x["descr"]}, f"{qty(x['left'])} {x['unit']}", {"field": "qty", "v": typed[i] if i < len(typed) else qty(q) if q else "", "label": f"Quantity of {x['descr'][:60]}", "hide": {"item": x["item"], "request_line_id": rl}}]} for i, (x, rl, q) in enumerate(rows)], "empty": ("Nothing to send", "This store has none of it."),
                               "fields": [{"n": "to", "l": "To", "t": "pick", "o": [(k, n) for k, n in to if k != f"p{s['project_id']}"], "v": want, "b": "Choose"}, {"n": "day", "l": "Date", "t": "date", "v": a.get("day") or db.today(), "need": True}, {"n": "note", "l": "Note, vehicle or challan", "v": a.get("note") or ""}]}]), 400 if err else 200

    @app.post("/stores/use")
    @need("stores.edit")
    def store_use():
        return act(lambda: stores.write_off(con(), g.user, request.form), "Saved.", url_for("stores_page", store=request.form.get("store_id")))

    @app.post("/stores/opening")
    @need("stores.edit")
    def store_opening():
        return act(lambda: stores.opening(con(), g.user, request.form), "Opening stock saved.", url_for("stores_page", store=request.form.get("store_id")))

    @app.post("/stores/new")
    @need("settings.edit")
    def store_new():
        return act(lambda: stores.rename(con(), g.user, None, request.form), "Store added.", url_for("stores_page"))

    @app.post("/stores/level")
    @need("books.edit")
    def store_level():
        return act(lambda: stores.level(con(), g.user, request.form), "Posted to Stock Adjustment.", url_for("stores_page"))

    @app.post("/projects/<int:rid>/surplus")
    @need("stores.edit")
    def surplus(rid):
        return act(lambda: stores.surplus(con(), g.user, rid, request.form), "The surplus is in the Central Store.", url_for("project_material", rid=rid))

    # ---------------- vendors before they are used
    @app.get("/vendor-checks")
    @need("vendors.edit")
    def vendor_checks():
        c, u, s = con(), g.user, request.args.get("s", "open")
        masters = {d["id"]: d for d in store().load_docs("masters/vendors", None)[0]}
        out = []
        for r in c.execute("SELECT v.*, u.name who, d.name decider FROM vendor_checks v JOIN users u ON u.id = v.by_id LEFT JOIN users d ON d.id = v.decided_by WHERE (? = 'all' OR v.status = 'Asked') ORDER BY v.status <> 'Asked', v.id DESC LIMIT 300", (s,)).fetchall():
            m = masters.get(r["master"]) or {}
            miss = recover.missing(m) if m else ["the vendor is no longer in the list"]
            f = [{"n": "reason", "l": "What was checked", "t": "area", "need": True, "h": "Such as the GST portal, a cancelled cheque, the Udyam certificate"}]
            say = "Missing: " + ", ".join(miss) + "." if miss and r["status"] == "Asked" else r["reason"]
            out.append({"cells": [{"t": r["vendor"], "url": "/app/#go=page:masters:vendor", "sub": say}, r["what"], {"t": m.get("gstin") or "", "sub": m.get("pan") or ""}, {"t": m.get("bank_account") or "", "sub": " ".join(x for x in (m.get("bank_name"), m.get("bank_ifsc")) if x)} if can(u, "buy.view") else "", {"t": r["who"], "sub": show_date(r["at"][:10])}, {"pill": r["status"], "tip": r["decider"] or ""},
                                  {"acts": [{"name": "Approve", "slim": True, "main": True, "post": f"/vendor-checks/{r['id']}", "hide": {"rev": r["rev"], "to": "Approved"}, "ask": say, "fields": f}, {"name": "Reject", "slim": True, "post": f"/vendor-checks/{r['id']}", "hide": {"rev": r["rev"], "to": "Refused"}, "fields": f}]} if r["status"] == "Asked" and can(u, "checks.decide") and r["by_id"] != u["id"] else ""]})
        done_ = {r[0] for r in c.execute("SELECT DISTINCT master FROM vendor_checks")}
        new = [m for m in masters.values() if m["id"] not in done_]
        blocks = [{"head": "Checks", "cols": [("Vendor", "roomy"), ("What", ""), ("GSTIN and PAN", ""), ("Bank", ""), ("Asked by", ""), ("Status", ""), ("", "")], "rows": out, "empty": ("Nothing to check", "")}]
        if new:
            blocks.append({"head": "Not checked yet", "more": "The first PO to them is held until they are checked", "cols": [("Vendor", "roomy"), ("Missing", ""), ("", "")], "rows": [{"cells": [m.get("name") or "", ", ".join(recover.missing(m)), {"acts": [{"name": "Ask For Check", "slim": True, "post": "/vendor-checks/ask", "hide": {"master": m["id"]}}]}]} for m in sorted(new, key=lambda m: (m.get("name") or "").lower())[:200]]})
        return render_template("page.html", title="Vendor Checks", sub="A new vendor is checked before its first PO, and changed bank details before the next payment", tabs=[("Open", "/vendor-checks", s != "all"), ("All", "/vendor-checks?s=all", s == "all")], blocks=blocks)

    @app.post("/vendor-checks/<int:rid>")
    @need("checks.decide")
    def vendor_check(rid):
        return act(lambda: recover.decide_check(con(), g.user, rid, request.form), lambda x: "Rejected." if x == "Refused" else "Approved.", url_for("vendor_checks"))

    @app.post("/vendor-checks/ask")
    @need("vendors.edit")
    def vendor_ask():
        m = store().get_doc("masters/vendors", str(request.form.get("master") or ""))
        if not m:
            raise Problem("That vendor is no longer in the list.")

        def go():
            with db.tx(con()):
                recover.ask_check(con(), g.user, m, "New vendor")
        return act(go, "Asked. The person who checks vendors has a task for it.", url_for("vendor_checks"))



