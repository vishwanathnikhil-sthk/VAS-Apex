"""Sales, Purchase, Billing, Insights, Catalogue and Settings: the modules that came from Compass, in Apex's window (trade/host.py)."""
import json
import re
import secrets
import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote, urlsplit

from flask import Response, abort, flash, g, redirect, render_template, request, send_file, send_from_directory

from . import __version__, access, bill, bridge, buy, db, desk, menu, plan, ready, starts, steps, work
from .access import can
from .books import TDS_KINDS
from .db import Problem
from .rules.calc import fmt_qty, to_dec
from .rules.pricing import LINES
from .sales import as_id, day, number, one, text
from .web import OWN_BAR, act, con, like, need
from .words import official

UI = Path(__file__).resolve().parent.parent / "trade" / "ui"
APP_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; frame-src 'self' blob:; "
           "worker-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'")
SEEN = re.compile(rf"(?:{OWN_BAR}/\w+|ApexOnMac) \(([^)#]{{1,60}})\)")


OPEN_QUOTES = ("Draft", "Sent", "Under Negotiation", "On Hold")
# Apex's own lists and records from before 0.4.0, and where the same thing is now. A record that was copied from a document opens the document.
LISTS = {"/quotes": "register", "/enquiries": "leads", "/customers": "masters:customer", "/vendors": "masters:vendor", "/items": "masters:product", "/orders": "pos", "/vendor-bills": "vbills", "/invoices": "bills:invoice",
         "/enquiries/new": "leads", "/quotes/new": "register", "/customers/new": "masters:customer", "/vendors/new": "masters:vendor", "/items/new": "masters:product", "/vendor-bills/new": "vbills"}
DOCS = {"invoices": ("invoices", "invoice"), "orders": ("pos", "vendor_po"), "vendor-bills": ("vbills", "vendor_bill"), "money": ("moneys", ""), "customers": ("customers", "cust"), "vendors": ("vendors", "page:masters:vendor"), "quotes": ("quotes", "order")}
RIGHT = {"quotes": "quotes.view", "enquiries": "enquiries.view", "customers": "customers.view", "vendors": "buy.view", "items": "items.view", "orders": "buy.view", "vendor-bills": "buy.view", "invoices": "bills.view", "money": "books.view", "payments": "pay.edit", "receipts": "pay.edit"}
CLOSED = ("/quotes", "/enquiries", "/customers", "/vendors", "/items", "/orders", "/vendor-bills", "/invoices", "/vendor-credits")


def service_line_missing(name, args, api):
    """The accounts are kept by service line, so a document must say which one before it counts."""
    if name == "save_app_settings" and args and isinstance(args[0], dict) and api._person.get("apex_role") != "Owner":
        now_ = api._app_settings()
        same = lambda a, b: isinstance(a, bool) == isinstance(b, bool) and (a == b or (to_dec(a) is not None and to_dec(a) == to_dec(b)))  # noqa: E731 - for Python True is 1, for a limit it is not
        if any(not same(v, now_.get(k)) for k, v in args[0].items() if k.startswith("appr_") or k == "min_margin_pct"):
            return "Only the Owner can change approval limits."
    d = args[1] if name in ("save_bill", "save_vendor_doc") and len(args) > 1 else args[0] if args else None
    if not isinstance(d, dict):
        return ""
    if name.startswith("save_") and any(isinstance(x, dict) and x.get("sline") not in (None, "", *LINES) for x in [d, *(d["items"] if isinstance(d.get("items"), list) else [])]):
        return "That service line is not in the list. Select it again."
    if name == "save_order" or (name == "save_bill" and args[0] in ("invoice", "ra_bill") and not d.get("so_id")):
        from core import formchecks
        if formchecks.no_service_line({**d, "items": [x for x in d["items"] if isinstance(x, dict)] if isinstance(d.get("items"), list) else []}):
            return "Choose the service line at the top. The accounts and the project are kept by service line."
    if name == "save_vendor_bill" and not d.get("po_id") and not d.get("so_id") and d.get("status") not in ("Booked", "Cancelled") and not d.get("cost_account"):
        return "This bill has no vendor PO. Select the account head for posting."
    return ""


def once(name, args):
    """What no two PCs may do in the same minute: a number of a bill, and the settlement of one bill."""
    d = args[1] if name == "save_bill" and len(args) > 1 and isinstance(args[1], dict) else {}
    if name == "issue_bill" and args:
        return [f"number:{args[0]}"]
    if name == "save_bill" and args[0] == "receipt":
        return ["number:receipt", *(f"settle:{x.get('doc_id')}" for x in d.get("allocations") or [] if isinstance(x, dict))]
    if name == "set_vpay_status" and args[1:2] == ["Paid"]:
        return [f"settle:{args[0]}", "payment"]
    return []


def _may_go_on(path, f):
    """What is still done to a record from before 0.4: material is received, ITC is taken, a refund is entered, and what waits for a decision gets one, or its month could never be closed."""
    m = re.fullmatch(r"/(vendors|orders|vendor-bills|vendor-credits)/(\d{1,15})/(refund|receive|in-2b|decide|cancel|move)", path)
    if not m:
        return False
    what, rid, step = m.groups()
    if step in ("refund", "receive", "in-2b"):
        return True
    if what == "vendors":
        return False                                              # a vendor itself has no such step
    if what == "orders" and (step != "move" or f.get("to") not in ("Approved", "Draft", "Cancelled", "Closed")):
        return False
    r = con().execute(f"SELECT ext FROM {({'orders': 'pos', 'vendor-bills': 'vbills', 'vendor-credits': 'vcredits'})[what]} WHERE id = ?", (int(rid),)).fetchone()  # noqa: S608 - fixed names
    return bool(r) and not r["ext"]                               # a copy of a document is changed in the document


def _older_only(path, f):
    """Whether a receipt or payment typed on Apex's own page settles only bills from before 0.4. A bill that has a document is settled by a document, or the two would not agree."""
    table = "invoices" if path == "/receipts/new" else "vbills"
    ids = [i for i, v in zip(f.getlist("doc_id"), f.getlist("pay"), strict=False) if v.strip()]
    if f.get("project_id") or f.get("advance_used", "").strip() or not ids or not all(i.isdigit() and len(i) < 16 for i in ids):
        return False
    return not con().execute(f"SELECT 1 FROM {table} WHERE id IN ({','.join('?' * len(ids))}) AND ext <> '' LIMIT 1", [int(i) for i in ids]).fetchone()  # noqa: S608 - fixed table names


def add(app):  # noqa: C901 - one flat list of routes
    from trade import host

    def former():
        """The names that users had before, from the history of Users: {a name: the name now}."""
        roles, c = "|".join(access.ROLES), db.connect(app.config["DB"])
        try:
            out = {}
            for h in c.execute("SELECT h.detail, u.name FROM history h JOIN users u ON u.id = h.ref_id WHERE h.kind = 'user' AND h.action = 'Changed' ORDER BY h.id"):
                m = re.fullmatch(rf"(.*), (?:{roles}) to .*, (?:{roles})", h["detail"])
                if m and m[1] != h["name"]:
                    out[m[1]] = h["name"]
            return out
        finally:
            c.close()

    def people():
        c = db.connect(app.config["DB"])
        try:
            return c.execute("SELECT * FROM users ORDER BY id").fetchall()
        finally:
            c.close()

    def locked():
        c = db.connect(app.config["DB"])
        try:
            return db.get_setting(c, "books")["locked_to"]
        finally:
            c.close()
    link = app.config["BRIDGE"] = bridge.Bridge(app.config["DB"])

    def after(saved, uid):
        with db.together(app.config["DB"]):                        # with the documents, or not at all
            note = link.after(saved, uid)
            c = db.connect(app.config["DB"])
            try:
                with db.tx(c):
                    steps.after(c, trade.store(), saved, c.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone())
            finally:
                c.close()
        if any(f in ("settings/entities", "settings/app") for f, _ in saved):
            take_company(app, trade, uid)
        return note

    def check(name, args, api):
        stop = service_line_missing(name, args, api) or link.refuse(name, args)
        if not stop:
            c = db.connect(app.config["DB"])
            try:
                stop = steps.refuse(c, trade.store(), name, args)
            finally:
                c.close()
        keys = [] if stop else once(name, args)
        if keys and app.config.get("SHARED"):
            try:
                app.config["SHARED"].reserve(keys)
            except Problem as e:
                return str(e)
        return stop
    from core import box
    business = Path(app.config["DATA"]) / "business"
    business.mkdir(parents=True, exist_ok=True)
    box.Box(business, lambda: db.connect(app.config["DB"]), lambda: db.together(app.config["DB"])).take_in()
    trade = app.config["TRADE"] = link.trade = host.Trade(business, people, after, check, locked, lambda: db.span(app.config["DB"]))
    trade.former = former
    from core import billing, modules
    billing.REFUNDED = link.refunded
    billing.RECOVERED = link.recovered
    first_day(app, trade)
    link.all()
    c = db.connect(app.config["DB"])
    try:
        steps.first_start(c, trade.store())
    finally:
        c.close()

    def key():
        return g.sess["token"]
    carry: dict = {}

    def go(what, more=None):
        """Leads the window to a page or document of the other modules. Outside the window's frame, it opens the window itself there."""
        if request.headers.get("Sec-Fetch-Dest") == "iframe":
            return render_template("go.html", what=what, more=json.dumps(more) if more else "")
        if more:                                                  # kept here for the window to fetch once, as an address is no place for it
            t = secrets.token_urlsafe(12)
            if len(carry) > 200:
                carry.pop(next(iter(carry)), None)               # the oldest
            carry[t] = (key(), more)
            return redirect(f"/app/#go={quote(what, safe='')}&more={t}")
        return redirect("/app/#go=" + quote(what, safe=""))
    app.config["GO"] = go

    @app.get("/app-more/<t>")
    @need("home")
    def more_of(t):
        who, more = carry.get(t, ("", None))
        if who != key():                                          # it stays for the person it is for
            return Response(host.as_json(None), mimetype="application/json")
        carry.pop(t, None)
        return Response(host.as_json(more), mimetype="application/json")

    @app.before_request
    def _moved():
        if not g.get("user") or app.config.get("OLD_WAYS"):
            return None
        path = request.path.rstrip("/") or "/"
        role = g.user["role"]
        label = modules.of_path(path)
        if label:
            raise Problem(modules.refusal(label))
        if path == "/" and request.method == "GET":
            return redirect("/app/")
        m = re.fullmatch(r"/([a-z-]+)/(\d{1,15})(/pdf)?", path)
        if role == "Site Engineer" and path.startswith("/orders"):
            return None                                           # no prices: a site engineer receives material on Apex's own page
        right = RIGHT.get(path.split("/")[1])
        if right and not can(g.user, right):                      # before anything is looked up, so the answer gives nothing away
            abort(403)
        if request.method == "GET":
            inside = urlsplit(request.referrer or "").path.rstrip("/") == path       # a filter or the next page of a list of older records
            if path in LISTS and not request.args.get("old") and not inside:
                return go(f"page:{LISTS[path]}")
            if path in ("/payments/new", "/receipts/new") and request.args.get("office") != "yes" and not request.args.get("old"):
                return go("page:vpays" if path == "/payments/new" else "page:bills:receipt")
            if path == "/orders/new" or re.fullmatch(r"/projects/\d+/bill", path):
                return None
            if m and m[1] in DOCS:
                table, kind = DOCS[m[1]]
                r = con().execute(f"SELECT * FROM {table} WHERE id = ?", (int(m[2]),)).fetchone()  # noqa: S608 - fixed table names
                if r and r["ext"]:
                    if table == "moneys":
                        kind = "receipt" if r["kind"] == "Receipt" else "vendor_payment"
                    if table == "invoices":
                        kind = (trade.store().get_doc("invoices", r["ext"]) or {}).get("kind")
                        if not kind:                              # its document is missing: the copy in the accounts is shown
                            return None
                    return go(f"cust:{r['name']}" if kind == "cust" else kind if kind.startswith("page:") else f"{kind}:{r['ext']}")
        elif path in ("/payments/new", "/receipts/new") and request.values.get("office") != "yes" and not _older_only(path, request.form):
            raise Problem("Enter this under Billing, Receipts, or Purchase, Vendor Payments. The accounts are posted from there.")
        elif path.startswith(CLOSED) and not _may_go_on(path, request.form):
            raise Problem("Records created before Apex 0.4 are read-only here. Create new records under Sales, Purchase or Billing.")
        return None

    def do(name, *args):
        try:
            return trade.act(g.user, name, *args)
        except host.base.StorageError as e:
            raise Problem(str(e)) from None

    def add_extra(cid, f):
        """Variation order the customer said yes to goes on the sales order as an amendment. Asking twice adds it once.
        Gives back a way to take it off again, for when the step that follows fails."""
        c = one(con(), "changes", cid, "variation order")
        p = one(con(), "projects", c["project_id"], "project")
        if f.get("to") != "Accepted" or not plan.has_order(p):
            return None
        if "Accepted" not in plan.CHANGE_STEPS[c["status"]] or str(c["rev"]) != str(f.get("rev")) or not can(g.user, "changes.edit") or p["status"] != "Live":
            return None                                            # the step itself says what is wrong
        text(f.get("customer_ref"), "Customer's written approval (email date, letter or order number)", 160, need=True)      # refused here, before the order is touched
        o = trade.store().get_doc("orders", p["ext"])
        if not o:
            raise Problem("The sales order of this project was not found, so nothing was changed.")
        if any(x.get("change_id") == cid for x in o["items"]):
            return None
        before = json.loads(json.dumps(o))
        o = do("amend_order", p["ext"])
        less = Decimal(1) - to_dec(o.get("overall_discount_value") or 0) / 100 if o.get("overall_discount_type") == "pct" else Decimal(1)
        if less <= 0:
            raise Problem("The discount on this sales order is 100% or more, so no rate can be worked out for the variation order. Correct the order first.")
        o["items"] = [*o["items"], {"type": "section", "desc": f"Variation order {c['number']}: {c['title']}"}] + [
            {"type": "item", "desc": x["descr"], "hsn": x["hsn"], "unit": x["unit"], "qty": x["qty"], "rate": f"{billing.unit_rate(to_dec(x['qty']) * to_dec(x['rate']) / less, to_dec(x['qty']) or Decimal(1)):f}", "cost": x["cost"], "gst_pct": x["gst_pct"], "sline": x["line"], "change_id": cid} for x in json.loads(c["lines"])]

        def undo():
            trade.store().save_doc("orders", before, None, True, "sales order")
            link.after([("orders", p["ext"])], g.user["id"])
        try:
            do("save_order", o, o.get("version"))
        except Exception:
            if any(x.get("change_id") == cid for x in (trade.store().get_doc("orders", p["ext"]) or {}).get("items") or []):
                undo()                                            # saved, and then something after it failed
            raise
        return undo

    def receive(rid, f, rows):
        """Material received on Apex's own page, which shows no prices. It makes the same goods received note as Purchase does."""
        o = one(con(), "pos", rid, "order")
        want = {}
        for r in rows:
            x = con().execute("SELECT ext, descr FROM po_lines WHERE id = ? AND po_id = ?", (as_id(r.get("po_line_id"), "Item"), rid)).fetchone()
            if not x:
                raise Problem("That item is not on this order.")
            q, bad = to_dec(number(r.get("qty"), x["descr"][:40])), to_dec(number(r.get("rejected"), "Rejected"))
            if x["ext"] in want:
                raise Problem(f"{x['descr'][:60]} appears twice. Enter its full quantity once.")
            if q or bad:
                want[x["ext"]] = (q, bad)
        if not want:
            raise Problem("Enter a quantity against at least one item.")
        d = day(f.get("day"), "Day")
        if d > db.today() or d < o["dated"]:
            raise Problem("Day cannot be in the future, or before the order.")
        n = do("new_grn", o["ext"])
        items = [{**x, "qty": f"{want[x['po_line']][0]:f}", "rejected": f"{want[x['po_line']][1]:f}"} for x in n["items"] if x.get("po_line") in want]
        if len(items) != len(want):
            raise Problem("One of these items is already received in full. Reload the page.")
        n |= {"items": items, "date": d, "vendor_dc_no": text(f.get("challan"), "Challan number", 60), "notes": text(f.get("note"), "Note", 600), "received_by": g.user["name"]}
        g_ = do("save_grn", n)
        try:
            do("record_grn", g_["id"])
        except Problem:
            do("cancel_grn", g_["id"], "It could not be recorded")
            raise
        return "Received" if con().execute("SELECT status FROM pos WHERE id = ?", (rid,)).fetchone()[0] == "Received" else "Part Received"
    app.config["TRADE_STEPS"] = {"extra": add_extra, "receive": receive}

    @app.post("/system/try-again")
    @need("system.view")
    def try_again():
        note = link.all(g.user["id"])
        flash(note or "All documents are now posted to the accounts.", "bad" if note else "ok")
        return redirect("/system")

    # ---------------- the government's e-invoice file, and the portal's answer
    def _bill_row(ext):
        r = con().execute("SELECT * FROM invoices WHERE ext = ?", (ext,)).fetchone() if re.fullmatch(r"[0-9a-f]{32}", ext) else None
        if not r:
            raise Problem("Issue the bill first.")
        return r

    @app.get("/app-einvoice/<ext>")
    @need("bills.edit")
    def einvoice_file(ext):
        try:
            return Response(json.dumps(bill.einvoice(con(), _bill_row(ext)), ensure_ascii=False, indent=1), mimetype="application/json")
        except Problem as e:
            return Response(host.as_json({"ok": False, "error": str(e)}), 400, mimetype="application/json")

    @app.post("/app-einvoice/<ext>")
    @need("bills.edit")
    def einvoice_answer(ext):
        f = request.files.get("file")
        try:
            r = _bill_row(ext)
            if not f:
                raise Problem("Choose the file you downloaded from the portal.")
            v = bill.read_reply(con(), g.user, r["id"], f.read(bill.REPLY + 1), keep=False)      # the document keeps it, and the copy in the accounts follows
            kind = (trade.store().get_doc("invoices", ext) or {}).get("kind")
            if not kind:
                raise Problem("The bill itself is missing. Restore the latest backup, or ask for help.")
            when = re.search(r"(\d{4})-(\d\d)-(\d\d)|(\d\d)[/-](\d\d)[/-](\d{4})", v.get("ack_at", ""))
            do("update_irn", kind, ext, {"irn": v["irn"], "ack_no": v.get("ack_no", ""), "ack_date": "" if not when else "-".join(when.group(1, 2, 3) if when[1] else when.group(6, 5, 4)), "signed_qr": v["qr"]})
        except Problem as e:
            return Response(host.as_json({"ok": False, "error": str(e)}), 400, mimetype="application/json")
        return Response(host.as_json({"ok": True}), mimetype="application/json")

    # ---------------- from a project to its documents
    @app.get("/app-projects")
    @need("projects.view")
    def projects_offered():
        """Active projects without a sales order, for the Project field of the documents made for them."""
        return Response(host.as_json(starts.offered(con()) if can(g.user, "money.view") else []), mimetype="application/json")

    @app.get("/projects/sales-orders")
    @need("quotes.view")
    def order_list():
        return go("page:orders")

    @app.get("/projects/<int:rid>/sales-order")
    @need("projects.edit")
    def order_for(rid):
        """A new sales order for work that was started before it."""
        p = one(con(), "projects", rid, "project")
        if p["kind"] != "Awaited" or p["status"] != "Live":
            raise Problem("Only an active project with its sales order awaited takes a sales order.")
        return go("so:", {"project": p["ref"]})

    @app.post("/projects/<int:rid>/link-order")
    @need("projects.edit")
    def link_order(rid):
        def run():
            p, ext, store = one(con(), "projects", rid, "project"), str(request.form.get("order") or ""), trade.store()
            if ext not in dict(starts.linkable(con(), store, p)):
                raise Problem("Sales order: choose one from the list.")
            if starts.used(con(), con().execute("SELECT id FROM projects WHERE ext = ?", (ext,)).fetchone()[0]):
                raise Problem("That sales order already has work or transactions on its own project, so it cannot be linked here.")
            store.touch_doc("orders", ext, project_ref=p["ref"], project_no=p["number"])      # first, so that a power cut after this is put right at the next start
            starts.take_over(con(), g.user, rid, ext, request.form.get("rev"))
            note = link.after([("orders", ext)], g.user["id"])
            if note:
                raise Problem(note)
        return act(run, "Sales order linked. The project now follows it.", f"/projects/{rid}")

    @app.get("/projects/<int:rid>/ra")
    @need("bills.draft")
    def bill_the_work(rid):
        """What is measured and not billed, for a new RA bill of the project's sales order."""
        p = one(con(), "projects", rid, "project")
        if not plan.has_order(p):
            raise Problem("This project has no sales order. Create the sales order first, then bill it.")
        want = {o["ext"]: f"{o['done'] - o['billed']:f}" for o in plan.order_lines(con(), rid) if o["done"] > o["billed"]}
        if not want:
            raise Problem("There is no unbilled measured work. Enter the measurements under Progress first.")
        return go(f"ra:{p['ext']}", want)

    @app.get("/projects/<int:rid>/po")
    @need("buy.edit")
    def order_the_material(rid):
        """The ticked material, for a new vendor PO."""
        p = one(con(), "projects", rid, "project")
        ids = {as_id(i, "Material") for i in request.args.getlist("need")}
        rows = [n for n in buy.needs_of(con(), rid) if n["id"] in ids]
        if not rows:
            raise Problem("Select at least one material to order.")
        ext = {r["id"]: r for r in con().execute("SELECT * FROM order_lines WHERE project_id = ?", (rid,))}
        items = []
        for n in rows:
            o = ext.get(n["order_line_id"])
            items.append({"type": "item", "desc": n["descr"], "make": o["make"] if o else "", "hsn": o["hsn"] if o else "", "qty": f"{max(to_dec(n['qty']) - n['ordered'], 0) or to_dec(n['qty']):f}", "unit": n["unit"], "rate": n["cost"] if can(g.user, "cost.view") and to_dec(n["cost"]) else "",
                          "gst_pct": o["gst_pct"] if o else "18", "so_line": o["ext"] if o else "", "sline": n["line"], "need": n["id"]})
        return go(f"po:{p['ext'] if plan.has_order(p) else ''}", {"items": items, "due": min(n["on_site"] for n in rows), "project": p["ref"] if p["kind"] != "Order" else ""})

    @app.get("/projects/<int:rid>/work-order")
    @need("buy.edit")
    def give_the_work(rid):
        """A new work order for a subcontractor, with the work of the sales order that is not given out yet."""
        p = one(con(), "projects", rid, "project")
        has = plan.has_order(p)
        return go(f"wo:{p['ext'] if has else ''}", None if has else {"project": p["ref"]})

    def work_order(rid):
        o = one(con(), "pos", rid, "order")
        if o["kind"] != "Work" or not o["ext"]:
            raise Problem("This is not a work order.")
        return o["ext"]

    @app.get("/orders/<int:rid>/measure")
    @need("buy.receive")
    def measure_the_work(rid):
        return go(f"measure:{work_order(rid)}")

    @app.get("/orders/<int:rid>/ra-bill")
    @need("vbills.edit")
    def bill_of_subcontractor(rid):
        return go(f"rabill:{work_order(rid)}")

    @app.get("/app/")
    @need("home")
    def desk_app():
        trade.write_people()
        r = Response(host.page(g.sess["csrf"], __version__, "own" if OWN_BAR in request.headers.get("User-Agent", "") else "plain", menu.script()), mimetype="text/html")
        r.headers["Content-Security-Policy"] = APP_CSP
        return r

    @app.get("/app/<path:name>")
    @need("home")
    def desk_file(name):
        r = send_from_directory(UI, name, max_age=86400 if request.args.get("v") or name.startswith("fonts/") else 0)
        r.headers["X-Apex-Keep"] = "1"
        return r

    @app.post("/api/<name>")
    @need("home")
    def desk_call(name):
        args = request.get_json(silent=True)
        if not isinstance(args, list) or len(args) > 12:
            abort(400)
        m, link_ = SEEN.search(request.headers.get("User-Agent", "")), app.config.get("HOST")
        pc = (link_.name_at(request.environ.get("REMOTE_PORT")) if link_ else "").replace("#", " ") or (m[1] if m else "Apex")      # the link knows which PC it is. What a browser says of itself is asked only without one
        r = trade.call(key(), g.user, pc, name, args)
        if r["ok"] and name == "init":                            # Apex's own pages that this person may open, and the lists its fields need
            r["data"] = {**r["data"], "shared_folder": "", "apex": [p for p in menu.own(g.user) if not modules.of_path(p)], "lines": LINES, "tds_kinds": list(TDS_KINDS), "costs": cost_accounts() if can(g.user, "buy.view") else []}
        if r["ok"] and name == "search_all" and args and isinstance(args[0], str):
            r["data"] = (found(args[0]) + r["data"])[:20]
        if r["ok"] and name == "desk_home":
            r["data"] = with_projects(r["data"])
        return Response(host.as_json(r), mimetype="application/json")

    def cost_accounts():
        return [[r["code"], r["name"], r["grp"]] for r in con().execute("SELECT code, name, grp FROM accounts WHERE type = 'Expense' AND active = 1 AND grp <> 'Tax' UNION ALL SELECT code, name, 'Things we keep' FROM accounts WHERE code BETWEEN 2001 AND 2071 AND active = 1 AND code NOT IN (2051, 2062) ORDER BY 1")]

    def found(q):
        """Ctrl+K also finds projects, project tasks and the tasks of regular work this person may open."""
        words = q.split()[:6]
        if not words or len(q.strip()) < 2:
            return []
        c, out = con(), []

        def rows(sql, cols, *a):
            return c.execute(sql + "".join(f" AND ({' OR '.join(x + chr(32) + 'LIKE ? ESCAPE ' + chr(39) + chr(92) + chr(39) for x in cols)})" for _ in words) + " ORDER BY 1 DESC LIMIT 6", (*a, *(like(w) for w in words for _ in cols))).fetchall()
        for p in rows("SELECT p.id, p.number, p.title, c.name, p.status FROM projects p JOIN customers c ON c.id = p.customer_id WHERE p.status <> 'Direct'", ("p.number", "p.title", "c.name")):
            out.append({"kind": "apex", "label": "Project", "id": f"/projects/{p[0]}", "no": p[1], "party": p[2], "sub": p[3], "date": "", "status": official(p[4])})
        for t in rows("SELECT t.id, t.title, p.title, t.status FROM tasks t JOIN projects p ON p.id = t.project_id WHERE p.status = 'Live' AND t.status <> 'Done'", ("t.title",)):
            out.append({"kind": "apex", "label": "Project Task", "id": f"/tasks/{t[0]}", "no": "", "party": t[1], "sub": t[2], "date": "", "status": official(t[3])})
        me = "" if work.sees_all(g.user) else " AND (w.owner_id = :me OR w.by_id = :me OR EXISTS (SELECT 1 FROM work_watch x WHERE x.work_id = w.id AND x.user_id = :me))".replace(":me", str(int(g.user["id"])))
        for w in rows("SELECT w.id, w.title, w.party, w.status, w.due FROM work w WHERE 1 = 1" + me, ("w.title", "w.party", "w.ref_name")):  # noqa: S608 - the person's own number
            out.append({"kind": "apex", "label": "Task", "id": f"/workspace/{w[0]}", "no": "", "party": w[1], "sub": w[2], "date": w[4], "status": w[3]})
        return [x for x in out if not modules.of_path(x["id"])]

    def with_projects(d):
        """My Desk also shows what waits in Projects and Accounts, and the money of each service line."""
        from core import v5
        c, mine, role = con(), [], host.ROLE[g.user["role"]]
        work.roll(c)
        ready.chase(c)
        first = v5.default_desk([role], [x["key"] for x in d["desks"]])      # what has no desk of its own shows once, on the desk this person opens first
        for x in desk.needs(c, g.user):
            if not x["url"].startswith(CLOSED) and not modules.of_path(x["url"]) and (d["desk"] in x["desks"] if x["desks"] else d["desk"] == first):
                mine.append({"tone": "red" if x["state"] == "late" else "amber" if x["sort"] >= 0 else "blue", "late": x["overdue"], "title": x["title"], "sub": ". ".join(t for t in (x["sub"], x["age"]) if t), "amount": f"{x['value'] / 100:.2f}" if x["value"] and can(g.user, "money.view") else "", "go": "apex:" + x["url"], "open": None,
                             "action": x["act"], "desks": [], "key": "ax" + x["url"] + x["title"]})
        for m in bridge.waiting(c) if can(g.user, "books.view") and d["desk"] == "accounts" else []:
            mine.append({"tone": "red", "late": False, "title": f"{m['number']} is not posted to the accounts", "sub": m["problem"], "amount": "", "go": "apex:/accounts/close", "open": None, "action": "View reason", "desks": [], "key": "ax" + m["number"]})
        ours = [t for t in d["tasks"] if not t["key"].startswith(("access", "pj"))]      # the review of users, and margins below plan, are on Apex's own pages (desk.needs)
        every = [*ours, *mine]
        tasks = desk.short(every)
        out = {**d, "tasks": tasks[:40], "shown": desk.LINES_SHOWN, "count": len(every), "more": 0, "late": sum(t["late"] for t in every)}
        soon, week = db.today(), (date.today() + timedelta(days=7)).isoformat()
        due = [{"date": w[0], "title": w[1], "sub": w[2] or "Task", "tone": "blue", "go": f"apex:/workspace/{w[4]}", "open": None, "desks": []} for w in work.waiting(c, g.user) if w[6] and w[5] != "Accept" and soon < w[0] <= week]
        if d["desk"] == "projects":
            rings, more = desk.projects_desk(c, g.user)
            out["rings"] = [v5.ring(n, p, sub, v5.tone_for(p)) for n, p, sub in rings]
            due += [{"date": w[0], "title": w[1], "sub": w[2], "tone": "blue", "go": "apex:" + w[3], "open": None, "desks": []} for w in more]
        out["week"] = sorted((w for w in [*d["week"], *due] if not modules.of_path(w.get("go") or "")), key=lambda w: w["date"])[:8]
        if can(g.user, "money.view"):
            quoted = dict.fromkeys(LINES, 0)
            for q in trade.store().load_all_quotes()[0]:
                if q.get("status") in OPEN_QUOTES:
                    for x in bridge.order_items(q) if q.get("items") else []:
                        quoted[x["line"]] += int((to_dec(x["qty"]) or 0) * (to_dec(x["rate"]) or 0) * 100)
            out["lines"] = [{"line": r["line"], "name": r["name"], "quoted": quoted[r["line"]], "orders": r["values"][3], "receive": r["values"][4]} for r in desk.money(c)]
            if can(g.user, "books.view"):
                out["strip"] = d["desk"] in ("accounts", "management", "purchase")      # in the list, the financial position stands only where it is acted on
                out["money"] = [{"name": n, "value": v, "go": u} for n, v, u in desk.strip(c)]
        jobs, off = [], modules.of_path("/projects")
        for p in [] if off else c.execute("SELECT * FROM projects WHERE status = 'Live' ORDER BY handover, id LIMIT 20").fetchall():
            o = plan.outlook(c, p)
            jobs.append({"id": p["id"], "title": p["title"], "done": o["done"], "late": o["late"], "handover": p["handover"]})
        out["jobs"], out["live"] = jobs, 0 if off else c.execute("SELECT COUNT(*) FROM projects WHERE status = 'Live'").fetchone()[0]
        out["active"] = desk.by_line(c, g.user)
        return out

    @app.get("/trade/file/<token>/<path:_name>")
    @need("home")
    def desk_paper(token, _name):
        path = trade.file(key(), token)
        if not path:
            abort(404)
        r = send_file(path, as_attachment=False)
        name = Path(path).name.replace('"', "'")
        kind = "inline" if r.mimetype in ("application/pdf", "image/png", "image/jpeg") else "attachment"
        r.headers["Content-Disposition"] = f'{kind}; filename="{name.encode("ascii", "replace").decode().replace("?", "_")}"'
        return r


def take_company(app, trade, uid=None):
    """The company's details are typed once, under Settings, Company & Branding. The accounts, the project papers and the e-invoice file read the copy made here."""
    e = next((x for x in trade.store().read_setting("entities", None) or [] if x.get("id") == "VA"), None)
    if not e:
        return
    c = db.connect(app.config["DB"])
    try:
        with db.tx(c):
            old = db.get_setting(c, "company")
            b = e.get("bank") or {}
            bank = ", ".join(x for x in (b.get("name"), b.get("branch"), b.get("account") and f"account {b['account']}", b.get("ifsc") and f"IFSC {b['ifsc']}") if x)
            by = c.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone() if uid else None
            a, lim = trade.store().read_setting("app", {}), db.get_setting(c, "limits")
            num = lambda k, was: fmt_qty(a[k]) if a.get(k) is not None and str(a[k]).strip() and to_dec(a[k]) is not None else was  # noqa: E731
            db.put_setting(c, by, "limits", {**lim, "min_margin": num("appr_quote_margin_pct", lim["min_margin"]), "pay_value": num("appr_vpay_value", lim["pay_value"]), "expense_value": num("appr_expense_value", lim["expense_value"]), "quote_value": num("appr_so_value", lim["quote_value"]), "po_value": num("appr_po_value", lim["po_value"])})
            place = bridge.place_of(e.get("address"))
            db.put_setting(c, by, "company", {**old, "city": place[0] or old["city"], "pin": place[1] or old["pin"], "cin": e.get("cin") or old["cin"], "name": e.get("legal_name") or old["name"], "gstin": e.get("gstin") or old["gstin"], "address": " ".join(str(e.get("address") or old["address"]).split("\n")), "phone": e.get("phone") or "",
                                                "email": e.get("email") or "", "signatory": e.get("signatory") or "", "bank": bank or old["bank"]})
    finally:
        c.close()


def first_day(app, trade):
    """The first start with the modules from Compass: people, companies and numbers move over from the older Apex records, once."""
    trade.write_people()
    store = trade.store()
    if store.read_setting("apex_start", None):
        return
    c = db.connect(app.config["DB"])
    try:
        co = db.get_setting(c, "company")
        ents = store.read_setting("entities", [])
        for e in ents:
            if e.get("id") == "VA":
                e.update({k: v for k, v in (("legal_name", co["name"]), ("gstin", co["gstin"]), ("address", co["address"]), ("phone", co["phone"]), ("email", co["email"]), ("signatory", co["signatory"])) if v})
                if co["bank"] and not any((e.get("bank") or {}).get(k) for k in ("name", "account")):
                    e["bank"] = {**(e.get("bank") or {}), "name": co["bank"]}      # it was one line of text before
        store.write_setting("entities", ents)
        if c.execute("SELECT 1 FROM settings WHERE key = 'limits'").fetchone():       # limits the Owner had set go on
            lim = db.get_setting(c, "limits")
            store.write_setting("app", {**store.read_setting("app", {}), **{k: float(to_dec(lim[v])) for k, v in (("appr_quote_margin_pct", "min_margin"), ("min_margin_pct", "min_margin"), ("appr_so_value", "quote_value"), ("appr_po_value", "po_value"), ("appr_vpay_value", "pay_value"))}})
        from core import masters
        for table, folder in (("customers", "masters/customers"), ("vendors", "masters/vendors")):
            have = {masters.customer_key(x.get("name")) for x in store.load_docs(folder, None)[0]}
            for r in c.execute(f"SELECT * FROM {table} WHERE active = 1 AND ext = '' ORDER BY id").fetchall():  # noqa: S608 - two fixed names
                if masters.customer_key(r["name"]) not in have:
                    store.save_doc(folder, {k: r[k] for k in ("name", "gstin", "state_code", "address", "contact", "phone", "email")}, None, True, "record")
        for r in c.execute("SELECT * FROM items WHERE active = 1 ORDER BY id").fetchall():
            x = {"desc": r["name"], "make": r["make"], "model": r["code"], "hsn": r["hsn"], "unit": r["unit"], "gst_pct": r["gst_pct"]}
            store.save_doc("masters/products", {**x, "key": masters.product_key(x)}, None, True, "product")
        carry_numbers(c, store)
        carry_projects(c, trade)
        store.write_setting("apex_start", {"at": db.now()})
    finally:
        c.close()


def carry_projects(c, trade):
    """Projects that are still open get a sales order, so their next bills and purchases are made in the new pages. What was billed before stays counted on the project."""
    u = c.execute("SELECT * FROM users WHERE active = 1 ORDER BY role <> 'Owner', id LIMIT 1").fetchone()

    def undo(pid):
        with db.tx(c):
            c.execute("UPDATE projects SET ext = '' WHERE id = ?", (pid,))
            c.execute("UPDATE order_lines SET ext = '' WHERE project_id = ?", (pid,))
    for p in c.execute("SELECT * FROM projects WHERE ext <> '' AND ext NOT LIKE '%:%'").fetchall():      # the PC went off half-way through the last time
        if not trade.store().get_doc("orders", p["ext"]):
            undo(p["id"])
    for p in c.execute("SELECT * FROM projects WHERE ext = '' AND status IN ('Live', 'Handed Over') ORDER BY id").fetchall():
        cust, oid, items, part = one(c, "customers", p["customer_id"], "customer"), uuid.uuid4().hex, [], None
        o = trade.act(u, "new_order", "VA")
        with db.tx(c):
            c.execute("UPDATE projects SET ext = ? WHERE id = ?", (oid, p["id"]))
            for x in c.execute("SELECT * FROM order_lines WHERE project_id = ? ORDER BY pos, id", (p["id"],)).fetchall():
                if x["part"] != part:
                    part = x["part"]
                    items.append({"type": "section", "desc": part or "Items"})
                lid = uuid.uuid4().hex[:10]
                c.execute("UPDATE order_lines SET ext = ? WHERE id = ?", (lid, x["id"]))
                items.append({"type": "item", "line_id": lid, "desc": x["descr"], "make": x["make"], "hsn": x["hsn"], "unit": x["unit"], "qty": x["qty"], "rate": x["rate"], "cost": x["cost"], "gst_pct": x["gst_pct"], "disc_pct": x["disc_pct"] if to_dec(x["disc_pct"]) else "", "sline": x["line"],
                              "change_id": x["change_id"]})
        was = c.execute("SELECT customer FROM invoices WHERE project_id = ? AND status = 'Issued' ORDER BY id DESC LIMIT 1", (p["id"],)).fetchone()
        at = json.loads(was["customer"])["pos"] if was else cust["state_code"]   # its bills so far say in which state the work is supplied
        o.update(id=oid, date=p["po_date"], customer={**{k: cust[k] for k in ("name", "gstin", "address", "contact", "phone", "email")}, "state_code": at}, subject=p["title"], site_address=p["site"], cust_po_no=p["po_number"], delivery_date=p["handover"], payment_terms=f"{p['pay_days']} days",
                 items=items, notes=f"Brought forward from project {p['number']}, created before Apex 0.4.")
        try:
            trade.act(u, "save_order", o)
        except BaseException:                                     # it is tried again at the next start
            undo(p["id"])
            raise


def carry_numbers(c, store):
    """Numbers go on from the last one the older Apex gave, so no tax invoice number is ever used twice."""
    from core import series as S
    for old, kinds in (("invoice", "invoice"), ("credit", "credit_note")):
        for r in c.execute("SELECT key, next FROM series WHERE key LIKE ?", (old + "%",)).fetchall():
            fy = re.search(r"(\d\d)-(\d\d)$", r["key"])
            if not fy or r["next"] < 2:
                continue
            ser = S.find_series(store.read_setting("series", []), kinds, "VA")
            name = re.sub(r"[^A-Za-z0-9]", "_", f"series_{ser['id']}_FY{fy[1]}{fy[2]}_ALL")
            path = store.p("counters", name + ".json")
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(json.dumps({"series": ser["id"], "period": f"FY{fy[1]}{fy[2]}", "entity": "VA", "last": r["next"] - 1}), encoding="utf-8")
