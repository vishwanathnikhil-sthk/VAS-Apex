"""The web application: pages and the security round them. Rules live in sales.py, access.py and rules/, never here."""
import hmac
import json
import logging
import re
import secrets
import sqlite3
import traceback
from decimal import Decimal
from datetime import datetime
from functools import wraps
from pathlib import Path
from urllib.parse import quote

from flask import Flask, Response, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException
from werkzeug.routing import IntegerConverter

from . import __version__, access, backup, bill, bridge, buy, db, desk, expense, files, link, menu, plan, printing, sales, sync, work
from .access import can
from .db import Conflict, Missing, Problem
from .rules import pricing
from .rules.calc import STATES, fmt_inr, fmt_qty, to_dec, validate_gstin
from .rules.pricing import LINES
from .words import official

LOG = logging.getLogger("apex.web")
PER_PAGE = 50
CSP = "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'"
OWN_BAR = "ApexWindow"           # the Apex program says so when the page must draw its own title bar buttons
MEANINGS = sales.MEANINGS + plan.MEANINGS + buy.MEANINGS + bill.MEANINGS + expense.MEANINGS + work.MEANINGS


def create_app(data_dir, testing=False):
    data = Path(data_dir)
    data.mkdir(parents=True, exist_ok=True)
    path = data / "apex.db"
    db.upgrade(path, before=lambda p: backup.make(p, data / "backups", "before_upgrade"))
    sync.wake(path)
    app = Flask("apex", root_path=str(Path(__file__).parent))
    app.config.update(SECRET_KEY=_secret(data), DATA=data, DB=path, TESTING=testing, SHARED=None, MAX_CONTENT_LENGTH=12 * 1024 * 1024, MAX_FORM_MEMORY_SIZE=8 * 1024 * 1024,
                      SESSION_COOKIE_NAME="apex", SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SEND_FILE_MAX_AGE_DEFAULT=86400)
    app.jinja_env.trim_blocks = app.jinja_env.lstrip_blocks = True
    app.url_map.converters["int"] = RecordNumber
    _filters(app)
    _guards(app)
    _pages(app)
    from . import pages_money, pages_over, pages_pcs, pages_presale, pages_ready, pages_site, pages_stock, pages_subcon, pages_tax, pages_team, pages_trade, pages_work
    pages_work.add(app)
    pages_team.add(app)
    pages_money.add(app)
    pages_pcs.add(app), pages_tax.add(app), pages_subcon.add(app)
    pages_trade.add(app)
    pages_presale.add(app)
    pages_stock.add(app)
    pages_site.add(app)
    pages_ready.add(app)
    pages_over.add(app)
    return app


class RecordNumber(IntegerConverter):
    """A record number in an address. One too long to be real is simply not found."""
    regex = r"\d{1,15}"


def _secret(data):
    p = data / "secret.key"
    if not p.exists():
        files.private(p, secrets.token_hex(32))
    return p.read_text(encoding="ascii").strip()


# ------------------------------------------------------------------ how things are shown (X13)
def rupees(paise, blank=""):
    if paise is None:
        return blank
    return ("-" if paise < 0 else "") + "₹" + fmt_inr(Decimal(abs(int(paise))) / 100, 0 if int(paise) % 100 == 0 else 2)


def _filters(app):
    f = app.jinja_env.filters
    f["rupees"] = rupees
    f["whole"] = lambda p: (abs(int(p)) // 100 * 100) * (-1 if p < 0 else 1)      # without paise. Rounded towards nothing, so minus 0.50 is not shown as minus 1
    f["inr"] = lambda v: fmt_inr(v)
    f["qty"] = lambda v: fmt_qty(to_dec(v))
    f["day"] = sales.show_date
    f["stamp"] = lambda iso: datetime.fromisoformat(iso).strftime("%d-%b-%Y, %H:%M") if iso else ""
    f["state"] = lambda c: STATES.get(c, c)
    f["line"] = lambda c: LINES.get(c, c)
    f["zip"] = lambda a, b: zip(a, b, strict=False)
    f["official"] = official
    f["slug"] = lambda s: s.lower().replace(" ", "-")
    app.jinja_env.globals.update(can=can, version=__version__, LINES=LINES, STATES=STATES, meanings={(k, s): m for k, s, m in MEANINGS}, today=db.today)


def con():
    if "con" not in g:
        g.con = db.connect(app_config("DB"))
    return g.con


def app_config(k):
    from flask import current_app
    return current_app.config[k]


# ------------------------------------------------------------------ round every request
def _guards(app):
    @app.before_request
    def _enter():
        if request.endpoint in ("static", "health", "stop"):
            return None
        g.user, g.sess = None, None
        if request.host.partition(":")[0] not in ("127.0.0.1", "localhost"):      # a web page elsewhere that points its own name at this PC gets nothing
            abort(400, "Apex answers only to its own window.")
        if request.method == "POST":
            _other_site()
        if not con().execute("SELECT 1 FROM users LIMIT 1").fetchone():
            return None if request.endpoint == "setup" else redirect(url_for("setup"))
        g.limits = db.get_setting(con(), "limits")
        g.user, g.sess = access.session_user(con(), session.get("t"), int(g.limits["idle_minutes"]))
        if request.method == "POST":
            _same_site()
        if request.method == "POST" and g.user and g.user["role"] not in ("Owner", "Admin") and request.endpoint not in ("desk_call", "sign_out", "others_out", "password") and app.config["TRADE"].stopped():
            raise Problem("Apex is read-only at present, by decision of the Owner or an Admin. Records can be viewed and printed, and nothing can be saved.")
        if g.user and g.user["must_change"] and request.endpoint not in ("password", "sign_out"):
            return redirect(url_for("password"))
        return None

    def _other_site():
        origin = request.headers.get("Origin")
        if origin and origin.split("://", 1)[-1] != request.host or request.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin"):
            abort(400, "This request came from another site.")

    def _same_site():
        if g.user:
            sent = request.form.get("csrf") or request.headers.get("X-CSRF") or ""
            if not hmac.compare_digest(sent.encode(), g.sess["csrf"].encode()):
                abort(400, "This page was open too long. Reload it and try again.")

    @app.teardown_request
    def _leave(_exc):
        c = g.pop("con", None)
        if c:
            c.close()

    @app.after_request
    def _headers(r):
        r.headers.setdefault("Content-Security-Policy", CSP)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "same-origin"
        r.headers["X-Frame-Options"] = "SAMEORIGIN"
        if request.endpoint != "static" and not r.headers.pop("X-Apex-Keep", ""):      # program files are kept by the browser, records never
            r.headers["Cache-Control"] = "no-store"
        return _in_the_window(r)

    @app.context_processor
    def _shared():
        return {"user": g.get("user"), "csrf": g.sess["csrf"] if g.get("sess") else "", "nav": menu.tree(g.get("user"), request.path, g.get("menu_key")) if g.get("user") else [],
                "crumb": menu.crumb(request.path, g.get("menu_key")), "framed": request.headers.get("Sec-Fetch-Dest") == "iframe", "own_bar": OWN_BAR in request.headers.get("User-Agent", "")}

    @app.errorhandler(HTTPException)
    def _http(e):
        words = {403: ("Your role is not authorised to open this page", "Ask the Owner or an Admin if you need it."), 404: ("This page was not found", "The address may be incorrect. Start again from the dashboard."),
                 413: ("That file is too big", "Use a file smaller than 12 MB."), 405: ("This action is not available here", "Return to the page and use the options available.")}
        head, more = words.get(e.code, ("The action could not be completed", e.description))
        if _wants_json():
            return jsonify(error=f"{head}. {more}"), e.code
        return render_template("message.html", head=head, more=more), e.code

    @app.errorhandler(Problem)
    def _problem(e):
        code = 409 if isinstance(e, Conflict) else 404 if isinstance(e, Missing) else 400
        if _wants_json():
            return jsonify(error=str(e), conflict=code == 409), code
        return render_template("message.html", head="The action could not be completed", more=str(e)), code

    @app.errorhandler(Exception)
    def _crash(e):
        busy = isinstance(e, sqlite3.OperationalError) and "locked" in str(e)
        ref = secrets.token_hex(3).upper()
        LOG.exception("Error %s on %s", ref, request.path)
        try:
            con().execute("INSERT INTO errors (at, who, page, detail) VALUES (?,?,?,?)",
                          (db.now(), g.user["name"] if g.get("user") else "", f"{ref} {request.method} {request.path}"[:300], traceback.format_exc()[-6000:]))
        except sqlite3.Error:
            LOG.exception("The error could not be saved")
        head = "Apex is busy" if busy else "An error occurred"
        more = "Nothing was saved. Try again in a minute." if busy else f"Nothing was saved. The Admin can view this error as {ref}. Go back and try again."
        if _wants_json():
            return jsonify(error=f"{head}. {more}"), 500
        return render_template("message.html", head=head, more=more), 500


def _in_the_window(r):
    """A PDF or photo opened by itself would fill the window and leave no way back, so it is shown inside an Apex page."""
    how = r.headers.get("Content-Disposition", "")
    if r.status_code != 200 or not how.startswith("inline") or not g.get("user"):
        return r
    if request.args.get("save"):
        r.headers["Content-Disposition"] = how.replace("inline", "attachment", 1)
    elif request.headers.get("Sec-Fetch-Dest") == "document":
        found = re.search(r'filename="([^"]*)"', how)
        page = app_response(render_template("viewer.html", file_url=quote(request.path, safe="/"), name=found[1] if found else "Paper", picture=r.mimetype.startswith("image/")))
        for k in ("Content-Security-Policy", "X-Content-Type-Options", "Referrer-Policy", "X-Frame-Options", "Cache-Control"):
            page.headers[k] = CSP if k == "Content-Security-Policy" else r.headers[k]
        return page
    if r.mimetype == "application/pdf":                       # the PDF reader of the window is itself a small page, and a strict rule stops it
        r.headers["Content-Security-Policy"] = "frame-ancestors 'self'"
    return r


def app_response(text):
    return Response(text, mimetype="text/html")


def _wants_json():
    return request.is_json or request.headers.get("X-CSRF") is not None


def need(right):
    def wrap(fn):
        @wraps(fn)
        def inner(*a, **k):
            if not g.user:
                if _wants_json():
                    return jsonify(error="You were signed out. Sign in again, then save.", signed_out=True), 401
                return redirect(url_for("sign_in", next=request.full_path if request.method == "GET" else "/"))
            if not can(g.user, right):
                abort(403)
            return fn(*a, **k)
        inner.right = right
        return inner
    return wrap


def alone(*keys):
    """Before money is entered on a page of Apex itself: no other PC does the same this minute (apexwin/shared.py)."""
    if app_config("SHARED"):
        app_config("SHARED").reserve(list(keys))


def act(fn, done, back):
    """Runs one step from a small form. Says what happened, or what to put right, on the page it came from."""
    try:
        out = fn()
        flash(done(out) if callable(done) else done, "ok")
        return redirect(back(out) if callable(back) else back)
    except Problem as e:
        flash(str(e), "bad")
        return redirect(back(None) if callable(back) else back)


def page_no():
    try:
        return max(1, min(100000, int(request.args.get("page", 1))))
    except ValueError:
        return 1


def listing(sql, args, order):
    """One page of a list, and whether there is more."""
    n = page_no()
    rows = con().execute(f"{sql} ORDER BY {order} LIMIT ? OFFSET ?", (*args, PER_PAGE + 1, (n - 1) * PER_PAGE)).fetchall()
    return rows[:PER_PAGE], {"page": n, "more": len(rows) > PER_PAGE, "args": own_args("page")}


def own_args(*less):
    """What the address of this page carried, to go on in its links. A word that means something to url_for itself is left out."""
    return {k: v for k, v in request.args.items() if k not in {"endpoint", "values", "as", *less, *(request.view_args or {})} and not k.startswith("_")}


def rid_of(v):
    """A record number from an address or a form, or 0 when it cannot be one."""
    v = str(v or "")
    return int(v) if v.isascii() and v.isdigit() and len(v) < 16 else 0


def like(s):
    return "%" + s.strip()[:80].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


# ------------------------------------------------------------------ pages
def _pages(app):  # noqa: C901 - one flat list of routes
    @app.get("/health")
    def health():
        return jsonify(app="apex", version=__version__, run=app.config.get("WINDOW", bool)(True))      # the window on this PC asks every few seconds, and hears which start of Apex answers

    @app.post("/stop")
    def stop():
        """Only the Apex program on the main PC knows this token. It is in a file that the other PCs cannot read."""
        want = app.config.get("STOP_TOKEN") or ""
        if not want or not hmac.compare_digest(request.headers.get("X-Stop", "").encode(), want.encode()):
            abort(404)
        app.config["WINDOW"](False) if request.headers.get("X-Leave") else app.config["STOP"].set()
        return jsonify(ok=True)

    # ---------------- first run, sign-in
    @app.route("/setup", methods=["GET", "POST"])
    def setup():
        if con().execute("SELECT 1 FROM users LIMIT 1").fetchone():
            return redirect(url_for("sign_in"))
        err = None
        if request.method == "POST":
            f = request.form
            try:
                if f.get("password") != f.get("again"):
                    raise Problem("The two passwords are not the same.")
                with db.tx(con()):
                    if con().execute("SELECT 1 FROM users LIMIT 1").fetchone():
                        raise Problem("Apex is already set up.")
                    access.add_user(con(), None, f.get("username", ""), f.get("name", ""), "Owner", f.get("password", ""), must_change=False)
                session["t"] = access.sign_in(con(), f["username"], f["password"])
                flash("Apex is ready. Next, add your team under Users.", "ok")
                return redirect(url_for("home"))
            except Problem as e:
                err = str(e)
        return render_template("setup.html", err=err, v=request.form)

    @app.route("/sign-in", methods=["GET", "POST"])
    def sign_in():
        nxt = access.own_page(request.values.get("next", "/"))
        if g.user:
            return redirect(nxt)
        err = None
        if request.method == "POST":
            try:
                token = access.sign_in(con(), request.form.get("username", ""), request.form.get("password", "")[:300])
                session.clear()
                session["t"] = token
                return redirect(nxt)
            except Problem as e:
                err = str(e)
        return render_template("sign_in.html", err=err, v=request.form, next=nxt), 400 if err else 200

    @app.post("/sign-out")
    def sign_out():
        con().execute("DELETE FROM sessions WHERE token = ?", (access.mark(session.get("t")),))
        app.config["TRADE"].shut(access.mark(session.get("t")))
        session.clear()
        flash("You are signed out.", "ok")
        return redirect(url_for("sign_in"))

    @app.route("/password", methods=["GET", "POST"])
    @need("home")
    def password():
        err = None
        if request.method == "POST":
            f = request.form
            try:
                if not access.check_password_hash(g.user["pw_hash"], f.get("old", "")[:300]):
                    raise Problem("The current password is incorrect.")
                if f.get("new") != f.get("again"):
                    raise Problem("The two new passwords are not the same.")
                if f.get("new") == f.get("old"):
                    raise Problem("Choose a password you have not used here.")
                with db.tx(con()):
                    access.set_password(con(), g.user, g.user, f.get("new", ""), must_change=False)
                app.config["TRADE"].shut_person(g.user["id"])
                session.clear()
                session["t"] = access.sign_in(con(), g.user["username"], f["new"])
                flash("Your password is changed. Other devices are signed out.", "ok")
                return redirect(url_for("home"))
            except Problem as e:
                err = str(e)
        return render_template("password.html", err=err, others=con().execute("SELECT COUNT(*) FROM sessions WHERE user_id = ? AND token <> ?", (g.user["id"], access.mark(session.get("t")))).fetchone()[0])

    @app.post("/password/others")
    @need("home")
    def others_out():
        with db.tx(con()):
            db.log(con(), g.user, "user", g.user["id"], "Signed out other sessions", str(n := con().execute("DELETE FROM sessions WHERE user_id = ? AND token <> ?", (g.user["id"], access.mark(session.get("t")))).rowcount))
        app.config["TRADE"].shut_person(g.user["id"], but=access.mark(session.get("t")))
        flash(f"{n} other session{'s are' if n != 1 else ' is'} signed out." if n else "There are no other sessions.", "ok")
        return redirect(url_for("password"))

    # ---------------- home, search, help
    @app.get("/")
    @need("home")
    def home():
        rows = desk.needs(con(), g.user)
        late = sum(1 for r in rows if r["state"] == "late")
        flow = desk.money(con()) if can(g.user, "money.view") else None
        big = max((v for r in flow for v in r["values"]), default=0) if flow else 0
        tiles = menu.tree(g.user, "/")
        for x in tiles:                                       # each thing to do is counted once, in the module it opens
            mine = [r for r in rows if menu.where(r["url"].split("#")[0])[0] == x["key"]]
            x["n"], x["late"] = len(mine), sum(1 for r in mine if r["state"] == "late")
        projects = []
        for p in con().execute("SELECT * FROM projects WHERE status = 'Live' ORDER BY handover, id LIMIT 6").fetchall():
            projects.append((p, plan.outlook(con(), p)))
        return render_template("home.html", dark=True, tiles=tiles, rows=rows[:12], total=len(rows), late=late, flow=flow, big=big, stages=desk.STAGES, measures=desk.measures(con()) if flow else [], projects=projects,
                               strip=desk.strip(con()) if can(g.user, "books.view") else [])

    @app.get("/search")
    @need("home")
    def search():
        q, out = request.args.get("q", "").strip(), []
        if len(q) >= 2:
            k = like(q)
            parts = [("quotes.view", "Quotation", "SELECT q.id, q.number || CASE WHEN q.version > 1 THEN ' version ' || q.version ELSE '' END a, q.title || ', ' || c.name b, q.status s FROM quotes q JOIN customers c ON c.id = q.customer_id "
                      "WHERE q.number LIKE :k ESCAPE '\\' OR q.title LIKE :k ESCAPE '\\' OR c.name LIKE :k ESCAPE '\\' ORDER BY q.id DESC LIMIT 12", "quote"),
                     ("projects.view", "Project", "SELECT p.id, p.number a, p.title || ', ' || c.name b, p.status s FROM projects p JOIN customers c ON c.id = p.customer_id "
                      "WHERE p.number LIKE :k ESCAPE '\\' OR p.title LIKE :k ESCAPE '\\' OR c.name LIKE :k ESCAPE '\\' OR p.po_number LIKE :k ESCAPE '\\' ORDER BY p.id DESC LIMIT 12", "project"),
                     ("enquiries.view", "Enquiry", "SELECT e.id, e.number a, e.title || ', ' || c.name b, e.status s FROM enquiries e JOIN customers c ON c.id = e.customer_id "
                      "WHERE e.number LIKE :k ESCAPE '\\' OR e.title LIKE :k ESCAPE '\\' OR c.name LIKE :k ESCAPE '\\' ORDER BY e.id DESC LIMIT 12", "enquiry"),
                     ("customers.view", "Customer", "SELECT id, name a, gstin b, CASE active WHEN 1 THEN '' ELSE 'Inactive' END s FROM customers WHERE name LIKE :k ESCAPE '\\' OR gstin LIKE :k ESCAPE '\\' ORDER BY name LIMIT 12", "customer"),
                     ("items.view", "Item", "SELECT id, code a, name b, CASE active WHEN 1 THEN '' ELSE 'Inactive' END s FROM items WHERE code LIKE :k ESCAPE '\\' OR name LIKE :k ESCAPE '\\' ORDER BY name LIMIT 12", "item")]
            parts += [("buy.view", "Order to vendor", "SELECT o.id, o.number a, v.name b, o.status s FROM pos o JOIN vendors v ON v.id = o.vendor_id WHERE o.number LIKE :k ESCAPE '\\' OR v.name LIKE :k ESCAPE '\\' ORDER BY o.id DESC LIMIT 12", "order"),
                      ("buy.view", "Vendor bill", "SELECT b.id, b.bill_no a, v.name || ', ' || b.number b, b.status s FROM vbills b JOIN vendors v ON v.id = b.vendor_id WHERE b.bill_no LIKE :k ESCAPE '\\' OR b.number LIKE :k ESCAPE '\\' ORDER BY b.id DESC LIMIT 12", "vbill"),
                      ("buy.view", "Vendor", "SELECT id, name a, gstin b, CASE active WHEN 1 THEN '' ELSE 'Inactive' END s FROM vendors WHERE name LIKE :k ESCAPE '\\' OR gstin LIKE :k ESCAPE '\\' ORDER BY name LIMIT 12", "vendor"),
                      ("bills.view", "Invoice", "SELECT i.id, i.number a, p.title b, i.status s FROM invoices i JOIN projects p ON p.id = i.project_id WHERE i.number LIKE :k ESCAPE '\\' ORDER BY i.id DESC LIMIT 12", "invoice"),
                      ("plan.view", "Task", "SELECT t.id, t.title a, p.title b, t.status s FROM tasks t JOIN projects p ON p.id = t.project_id WHERE t.title LIKE :k ESCAPE '\\' AND p.status = 'Live' ORDER BY t.finish LIMIT 12", "task")]
            for right, kind, sql, ep in parts:
                if can(g.user, right):
                    out += [{"kind": kind, "a": r["a"], "b": r["b"], "s": r["s"], "url": url_for(ep, rid=r["id"])} for r in con().execute(sql, {"k": k})]
        return render_template("search.html", q=q, rows=out)

    @app.get("/help")
    @need("home")
    def help():
        return render_template("help.html", duties=db.get_setting(con(), "duties"), rows=MEANINGS, roles=access.ROLE_NOTES, limits=g.limits)

    # ---------------- customers
    @app.get("/customers")
    @need("customers.view")
    def customers():
        q, off = request.args.get("q", ""), request.args.get("off") == "1"
        rows, pg = listing("SELECT c.*, (SELECT COUNT(*) FROM quotes WHERE customer_id = c.id) n FROM customers c WHERE c.active = ? AND (c.name LIKE ? ESCAPE '\\' OR c.gstin LIKE ? ESCAPE '\\' OR c.contact LIKE ? ESCAPE '\\')",
                           (0 if off else 1, like(q), like(q), like(q)), "c.name")
        return render_template("customers.html", rows=rows, pg=pg, q=q, off=off)

    @app.route("/customers/new", methods=["GET", "POST"])
    @need("customers.edit")
    def customer_new():
        err = None
        if request.method == "POST":
            try:
                cid = sales.save_customer(con(), g.user, request.form)
                flash("Customer added.", "ok")
                return redirect(url_for("customer", rid=cid))
            except Problem as e:
                err = str(e)
        return render_template("customer.html", c=None, v=request.form, err=err), 400 if err else 200

    @app.route("/customers/<int:rid>", methods=["GET", "POST"])
    @need("customers.view")
    def customer(rid):
        c, err = sales.one(con(), "customers", rid, "customer"), None
        if request.method == "POST":
            if not can(g.user, "customers.edit"):
                abort(403)
            try:
                sales.save_customer(con(), g.user, request.form, rid)
                flash("Customer saved.", "ok")
                return redirect(url_for("customer", rid=rid))
            except Problem as e:
                err = str(e)
        quotes = con().execute("SELECT * FROM quotes WHERE customer_id = ? AND status <> 'Replaced' ORDER BY id DESC LIMIT 30", (rid,)).fetchall()
        return render_template("customer.html", c=c, v=request.form if err else c, err=err, quotes=quotes, hist=db.history(con(), "customer", rid)), 400 if err else 200

    @app.post("/customers/<int:rid>/switch")
    @need("customers.edit")
    def customer_switch(rid):
        return act(lambda: sales.switch(con(), g.user, "customers", "customer", rid, request.form.get("rev")), "Done.", url_for("customer", rid=rid))

    @app.get("/gstin")
    @need("customers.view")
    def gstin():
        return jsonify(validate_gstin(request.args.get("v", "")[:30]))

    # ---------------- items
    @app.get("/items")
    @need("items.view")
    def items():
        q, line, off = request.args.get("q", ""), request.args.get("line", ""), request.args.get("off") == "1"
        rows, pg = listing("SELECT * FROM items WHERE active = ? AND (? = '' OR line = ?) AND (code LIKE ? ESCAPE '\\' OR name LIKE ? ESCAPE '\\' OR make LIKE ? ESCAPE '\\')",
                           (0 if off else 1, line, line, like(q), like(q), like(q)), "name")
        rows = [{**dict(r), "rate": pricing.rate_for(r["cost"], r["margin_pct"])} for r in rows]
        return render_template("items.html", rows=rows, pg=pg, q=q, line=line, off=off, old=sales.date.today() - sales.timedelta(days=int(g.limits["price_days"])))

    @app.get("/items/find")
    @need("quotes.edit")
    def items_find():
        k = like(request.args.get("q", ""))
        rows = con().execute("SELECT * FROM items WHERE active = 1 AND (code LIKE ? ESCAPE '\\' OR name LIKE ? ESCAPE '\\') ORDER BY name LIMIT 20", (k, k)).fetchall()
        return jsonify([{**{x: r[x] for x in ("id", "code", "name", "line", "unit", "make", "hsn", "gst_pct", "wastage_pct", "cost", "priced_on")}, "parts": json.loads(r["parts"]),
                         "rate": str(pricing.rate_for(r["cost"], r["margin_pct"]))} for r in rows])

    def item_page(rid):
        r, err = sales.one(con(), "items", rid, "item") if rid else None, None
        if request.method == "POST":
            if not can(g.user, "items.edit"):
                abort(403)
            try:
                new = sales.save_item(con(), g.user, request.form, rid)
                flash("Item saved.", "ok")
                return redirect(url_for("item", rid=new))
            except Problem as e:
                err = str(e)
        v = request.form if err else (r or {})
        try:
            parts = sales.clean_parts(v.get("parts") if err else (r["parts"] if r else "[]"))
        except Problem:
            parts = []
        return render_template("item.html", r=r, v=v, err=err, parts=parts, kinds=pricing.PART_KINDS, units=sales.units(con()), gst=db.get_setting(con(), "gst_rates"),
                               hist=db.history(con(), "item", rid) if rid else [], min_margin=g.limits["min_margin"]), 400 if err else 200

    @app.route("/items/new", methods=["GET", "POST"])
    @need("items.edit")
    def item_new():
        return item_page(None)

    @app.route("/items/<int:rid>", methods=["GET", "POST"])
    @need("items.view")
    def item(rid):
        return item_page(rid)

    @app.post("/items/<int:rid>/switch")
    @need("items.edit")
    def item_switch(rid):
        return act(lambda: sales.switch(con(), g.user, "items", "item", rid, request.form.get("rev")), "Done.", url_for("item", rid=rid))
    # ---------------- enquiries
    @app.get("/enquiries")
    @need("enquiries.view")
    def enquiries():
        q, s = request.args.get("q", ""), request.args.get("status", "Open")
        rows, pg = listing("SELECT e.*, c.name cust, u.name who FROM enquiries e JOIN customers c ON c.id = e.customer_id JOIN users u ON u.id = e.owner_id "
                           "WHERE (? = 'All' OR e.status = ?) AND (e.number LIKE ? ESCAPE '\\' OR e.title LIKE ? ESCAPE '\\' OR c.name LIKE ? ESCAPE '\\')", (s, s, like(q), like(q), like(q)),
                           "CASE WHEN e.status = 'Open' THEN 0 ELSE 1 END, e.follow_up, e.id")
        return render_template("enquiries.html", rows=rows, pg=pg, q=q, s=s, statuses=["Open", "Quoted", "Won", "Lost", "Dropped", "All"], due=desk._due)

    def enquiry_page(rid):
        r, err = sales.one(con(), "enquiries", rid, "enquiry") if rid else None, None
        if request.method == "POST":
            if not can(g.user, "enquiries.edit"):
                abort(403)
            try:
                new = sales.save_enquiry(con(), g.user, request.form, rid)
                flash("Enquiry saved.", "ok")
                return redirect(url_for("enquiry", rid=new))
            except Problem as e:
                err = str(e)
        if err:
            v = request.form
        elif r:
            v = {**dict(r), "value": fmt_qty(to_dec(r["value"]) / 100)}
        else:
            v = {"owner_id": g.user["id"], "customer_id": request.args.get("customer", ""), "follow_up": db.today()}
        quotes = con().execute("SELECT * FROM quotes WHERE enquiry_id = ? ORDER BY id DESC", (rid or 0,)).fetchall()
        return render_template("enquiry.html", r=r, v=v, err=err, quotes=quotes, hist=db.history(con(), "enquiry", rid) if rid else [], customers=_customers(v.get("customer_id")), staff=_staff("Owner", "Admin", "Sales")), 400 if err else 200

    @app.route("/enquiries/new", methods=["GET", "POST"])
    @need("enquiries.edit")
    def enquiry_new():
        return enquiry_page(None)

    @app.route("/enquiries/<int:rid>", methods=["GET", "POST"])
    @need("enquiries.view")
    def enquiry(rid):
        return enquiry_page(rid)

    @app.post("/enquiries/<int:rid>/move")
    @need("enquiries.edit")
    def enquiry_move(rid):
        f = request.form
        return act(lambda: sales.move_enquiry(con(), g.user, rid, f.get("rev"), f.get("to"), f.get("reason")), "Enquiry updated.", url_for("enquiry", rid=rid))
    # ---------------- quotations
    @app.get("/quotes")
    @need("quotes.view")
    def quotes():
        q, s = request.args.get("q", ""), request.args.get("status", "Open")
        openset = ("Draft", "Waiting For Approval", "Approved", "Sent")
        rows, pg = listing("SELECT q.*, c.name cust, u.name who FROM quotes q JOIN customers c ON c.id = q.customer_id JOIN users u ON u.id = q.owner_id "
                           "WHERE (? = 'All' OR q.status = ? OR (? = 'Open' AND q.status IN (?,?,?,?))) AND (q.number LIKE ? ESCAPE '\\' OR q.title LIKE ? ESCAPE '\\' OR c.name LIKE ? ESCAPE '\\')",
                           (s, s, s, *openset, like(q), like(q), like(q)), "q.id DESC")
        return render_template("quotes.html", rows=[{**dict(r), "margin": pricing.margin_pct(r["total_cost"], r["taxable"]) if r["total_cost"] else None} for r in rows], pg=pg, q=q, s=s,
                               statuses=["Open", *openset, "Won", "Lost", "Replaced", "All"], min_margin=to_dec(g.limits["min_margin"]))

    @app.route("/quotes/new", methods=["GET", "POST"])
    @need("quotes.edit")
    def quote_new():
        err = None
        if request.method == "POST":
            try:
                return redirect(url_for("quote", rid=sales.new_quote(con(), g.user, request.form)))
            except Problem as e:
                err = str(e)
                if request.form.get("enquiry_id"):
                    raise
        return render_template("quote_new.html", v=request.form or {"customer_id": request.args.get("customer", "")}, err=err, customers=_customers()), 400 if err else 200

    def load(rid):
        q = sales.one(con(), "quotes", rid, "quotation")
        lines = sales.lines_of(con(), rid)
        return q, lines, sales.figures(con(), lines, q["disc_pct"], json.loads(q["customer"]))

    @app.get("/quotes/<int:rid>")
    @need("quotes.view")
    def quote(rid):
        q, lines, t = load(rid)
        edit = q["status"] == "Draft" and can(g.user, "quotes.edit")
        others = con().execute("SELECT id, version, status FROM quotes WHERE number = ? ORDER BY version DESC", (q["number"],)).fetchall()
        proj = con().execute("SELECT id, number FROM projects WHERE quote_id = ?", (rid,)).fetchone()
        enq = con().execute("SELECT id, number FROM enquiries WHERE id = ?", (q["enquiry_id"] or 0,)).fetchone()
        names = {r["id"]: r["name"] for r in con().execute("SELECT id, name FROM users")}
        payload = {"id": rid, "rev": q["rev"], "title": q["title"], "site": q["site"], "dated": q["dated"], "valid_until": q["valid_until"], "terms": q["terms"], "disc_pct": q["disc_pct"],
                   "lines": [{k: x[k] for k in ("kind", "line", "no", "descr", "make", "hsn", "unit", "qty", "cost", "rate", "gst_pct", "parts", "wastage_pct", "item_id")} for x in lines]} if edit else None
        return render_template("quote.html", q=q, lines=lines, t=t, cust=json.loads(q["customer"]), edit=edit, others=others, proj=proj, enq=enq, names=names, hist=db.history(con(), "quote", rid), payload=payload,
                               may_approve=q["status"] == "Waiting For Approval" and can(g.user, "quotes.approve") and not sales.may_not_approve(con(), g.user, q),
                               stop=sales.not_ready(con(), q, lines) if edit else [], old=sales.old_prices(con(), lines) if can(g.user, "cost.view") else [],
                               kinds=pricing.PART_KINDS, units=sales.units(con()), gst=db.get_setting(con(), "gst_rates"), managers=_staff("Project Manager", "Owner", "Admin"),
                               lost=sales.LOST_REASONS, sellers=_staff("Owner", "Admin", "Sales"), min_margin=g.limits["min_margin"], next_week=(sales.date.today() + sales.timedelta(days=7)).isoformat())

    @app.post("/quotes/calc")
    @need("quotes.edit")
    def quote_calc():
        d = request.get_json(silent=True)
        if not isinstance(d, dict):
            raise Problem("The items could not be read. Reload the page and try again.")
        q = sales.one(con(), "quotes", sales.as_id(d.get("id"), "Quotation"), "quotation")
        lines = sales.clean_lines(con(), [{**x, "descr": x.get("descr") or "-"} if isinstance(x, dict) else x for x in d["lines"]] if isinstance(d.get("lines"), list) else None)
        t = sales.figures(con(), lines, sales.number(d.get("disc_pct"), "Discount", high=pricing.D100, places=2), json.loads(q["customer"]))
        return jsonify(figures=t, numbers=[x["no"] for x in lines])

    @app.post("/quotes/<int:rid>/save")
    @need("quotes.edit")
    def quote_save(rid):
        return jsonify(sales.save_quote(con(), g.user, rid, request.get_json(silent=True)))

    @app.post("/quotes/<int:rid>/import")
    @need("quotes.edit")
    def quote_import(rid):
        sales.one(con(), "quotes", rid, "quotation")
        f = request.files.get("file")
        if not f or not f.filename:
            raise Problem("Choose a file first.")
        return jsonify(sales.read_sheet(con(), f.read(), f.filename, request.form.get("line")))

    @app.get("/quotes/<int:rid>/pdf")
    @need("quotes.view")
    def quote_pdf(rid):
        q, lines, t = load(rid)
        name = q["number"].replace("/", "-") + (f"-v{q['version']}" if q["version"] > 1 else "")
        return Response(printing.quotation(q, lines, t, db.get_setting(con(), "company")), mimetype="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}.pdf"'})

    def step(rule, right):
        def wrap(fn):
            @need(right)
            def view(rid):
                f = request.form
                return act(lambda: fn(rid, f.get("rev"), f), lambda out: out if isinstance(out, str) else "Done.", lambda out: url_for("quote", rid=rid))
            view.__name__ = fn.__name__
            app.post(f"/quotes/<int:rid>/{rule}")(view)
            return view
        return wrap

    @step("submit", "quotes.edit")
    def quote_submit(rid, rev, f):
        return "Within the limits, so it is approved. It can now be submitted to the customer." if sales.submit(con(), g.user, rid, rev) else "Sent for approval. You will see it here once it is decided."

    @step("approve", "quotes.approve")
    def quote_approve(rid, rev, f):
        sales.decide(con(), g.user, rid, rev, True, f.get("reason"))
        return "Approved."

    @step("return", "quotes.approve")
    def quote_return(rid, rev, f):
        sales.decide(con(), g.user, rid, rev, False, f.get("reason"))
        return "Returned for correction."

    @step("withdraw", "quotes.edit")
    def quote_withdraw(rid, rev, f):
        sales.withdraw(con(), g.user, rid, rev)
        return "Returned to draft. Revise it and submit it for approval."

    @step("send", "quotes.edit")
    def quote_send(rid, rev, f):
        sales.send(con(), g.user, rid, rev, f.get("follow_up"))
        return "Marked as submitted."

    @step("owner", "quotes.approve")
    def quote_owner(rid, rev, f):
        sales.hand_over(con(), g.user, rid, rev, f.get("owner_id"))
        return "Handed over."

    @step("follow", "quotes.edit")
    def quote_follow(rid, rev, f):
        sales.follow(con(), g.user, rid, rev, f.get("follow_up"), f.get("note"))
        return "Follow-up saved."

    @step("lose", "quotes.edit")
    def quote_lose(rid, rev, f):
        sales.lose(con(), g.user, rid, rev, f.get("reason"), f.get("note"))
        return "Marked as lost."

    @step("reopen", "quotes.reopen")
    def quote_reopen(rid, rev, f):
        sales.reopen(con(), g.user, rid, rev, f.get("reason"), f.get("follow_up"))
        return "Reopened."

    @app.post("/quotes/<int:rid>/version")
    @need("quotes.edit")
    def quote_version(rid):
        f = request.form
        return act(lambda: sales.new_version(con(), g.user, rid, f.get("rev"), f.get("reason")), "New version created. The earlier version is retained.", lambda out: url_for("quote", rid=out or rid))

    @app.post("/quotes/<int:rid>/win")
    @need("quotes.edit")
    def quote_win(rid):
        f = request.form
        return act(lambda: sales.win(con(), g.user, rid, f.get("rev"), f), "Order recorded and project started.", lambda out: url_for("project", rid=out) if out else url_for("quote", rid=rid))
    # ---------------- office
    @app.get("/users")
    @need("users.edit")
    def users():
        return render_template("users.html", rows=con().execute("SELECT * FROM users ORDER BY active DESC, name").fetchall(), roles=access.ROLE_NOTES, now=db.now(),
                               checked=con().execute("SELECT who, at, at < ? AS old FROM history WHERE kind = 'access' ORDER BY id DESC LIMIT 1", ((sales.date.today() - sales.timedelta(days=90)).isoformat(),)).fetchone())

    @app.route("/users/new", methods=["GET", "POST"])
    @need("users.edit")
    def user_new():
        err, f = None, request.form
        if request.method == "POST":
            try:
                if f.get("role") == "Owner" and g.user["role"] != "Owner":
                    raise Problem("Only an Owner can add another Owner.")
                if f.get("role") == "Admin" and g.user["role"] != "Owner":
                    raise Problem("Only an Owner can add an Admin.")
                with db.tx(con()):
                    access.add_user(con(), g.user, f.get("username", ""), f.get("name", ""), f.get("role", ""), f.get("password", ""))
                flash(f"{f['name'].strip()} is added, and will choose a new password at the first sign-in.", "ok")
                return redirect(url_for("users"))
            except Problem as e:
                err = str(e)
        return render_template("user.html", u=None, v=f, err=err, roles=access.ROLE_NOTES), 400 if err else 200

    @app.route("/users/<int:rid>", methods=["GET", "POST"])
    @need("users.edit")
    def user(rid):
        u, err, f = sales.one(con(), "users", rid, "user"), None, request.form
        if request.method == "POST":
            try:
                _user_change(u, f)
                app.config["TRADE"].shut_person(u["id"]), app.config["TRADE"].write_people()      # after it is saved: the next page of this person starts with what is true now
                return redirect(url_for("users"))
            except Problem as e:
                err = str(e)
        return render_template("user.html", u=u, v=f if err else u, err=err, roles=access.ROLE_NOTES, hist=db.history(con(), "user", rid)[:60]), 400 if err else 200

    def _user_change(u, f):
        if u["role"] == "Owner" and g.user["role"] != "Owner":
            raise Problem("Only an Owner can change an Owner.")
        if u["role"] == "Admin" and g.user["role"] != "Owner" and u["id"] != g.user["id"]:
            raise Problem("Only an Owner can change another Admin.")
        do = f.get("do")
        with db.tx(con()):
            u = sales.one(con(), "users", u["id"], "user")
            if do == "password":
                access.set_password(con(), g.user, u, f.get("password", ""), must_change=True)
                flash(f"{u['name']} has a temporary password and must change it at sign-in.", "ok")
            elif do == "switch":
                if u["id"] == g.user["id"]:
                    raise Problem("You cannot deactivate your own account.")
                if u["active"]:
                    _last_owner(u)
                    left = app.config["TRADE"].open_work(u["name"]) + con().execute("SELECT (SELECT COUNT(*) FROM work WHERE owner_id = :i AND status IN ('Assigned', 'In Progress', 'On Hold')) + (SELECT COUNT(*) FROM work_series WHERE owner_id = :i AND active = 1) + (SELECT COUNT(*) FROM enquiries WHERE owner_id = :i AND status = 'Open') + (SELECT COUNT(*) FROM quotes WHERE owner_id = :i AND status IN "
                                         "('Draft','Waiting For Approval','Approved','Sent')) + (SELECT COUNT(*) FROM projects WHERE manager_id = :i AND status = 'Live') "
                                         "+ (SELECT COUNT(*) FROM tasks t JOIN projects p ON p.id = t.project_id WHERE t.owner_id = :i AND t.status <> 'Done' AND p.status = 'Live') + (SELECT COUNT(*) FROM snags WHERE owner_id = :i AND status = 'Open')", {"i": u["id"]}).fetchone()[0]
                    con().execute("DELETE FROM sessions WHERE user_id = ?", (u["id"],))
                    link.no_code(con())
                    flash(f"{u['name']} is signed out of all PCs and can no longer sign in." + (f" {left} open record{'s are' if left > 1 else ' is'} still assigned to this user: projects, tasks, snags, leads and quotations. Reassign them." if left else ""), "ok")
                else:
                    flash(f"{u['name']} can sign in again.", "ok")
                con().execute("UPDATE users SET active = 1 - active WHERE id = ?", (u["id"],))
                db.log(con(), g.user, "user", u["id"], "Inactive" if u["active"] else "Active")
            elif do == "save":
                name, role = sales.text(f.get("name"), "Name", 80, need=True), sales.choice(f.get("role"), access.ROLES, "Role")
                if role == "Owner" and g.user["role"] != "Owner":
                    raise Problem("Only an Owner can make someone an Owner.")
                if role == "Admin" and u["role"] != "Admin" and g.user["role"] != "Owner":
                    raise Problem("Only an Owner can make someone an Admin.")
                if role != u["role"]:
                    if u["id"] == g.user["id"]:
                        raise Problem("You cannot change your own role. Ask another Owner or Admin.")
                    _last_owner(u)
                    if role not in ("Owner", "Admin"):
                        link.no_code(con())
                con().execute("UPDATE users SET name = ?, role = ? WHERE id = ?", (name, role, u["id"]))
                db.log(con(), g.user, "user", u["id"], "Changed", f"{u['name']}, {u['role']} to {name}, {role}")
                flash("Saved.", "ok")
            else:
                raise Problem("Choose what to change.")

    def _last_owner(u):
        if u["role"] == "Owner" and con().execute("SELECT COUNT(*) FROM users WHERE role = 'Owner' AND active = 1").fetchone()[0] <= 1:
            raise Problem("This is the only Owner. Add another Owner first.")

    @app.route("/settings", methods=["GET", "POST"])
    @need("settings.edit")
    def settings():
        err, f = None, request.form
        keys = tuple(db.DEFAULTS)
        if request.method == "POST":
            try:
                part = f.get("part")
                with db.tx(con()):
                    db.put_setting(con(), g.user, part, _setting(part, f))
                flash("Settings saved.", "ok")
                return redirect(url_for("settings") + f"#{part}")
            except Problem as e:
                err = str(e)
        s = {k: db.get_setting(con(), k) for k in keys}
        return render_template("settings.html", s=s, err=err, hist=db.history(con(), "settings", 0)[:40]), 400 if err else 200

    def _pin(v):
        v = sales.text(v, "PIN code", 6)
        if v and not re.fullmatch(r"[1-9]\d{5}", v):
            raise Problem("PIN code must be 6 digits.")
        return v

    def _setting(part, f):
        t, n = sales.text, sales.number
        whole = lambda k, label, lo, hi: int(to_dec(n(f.get(k), label, to_dec(lo), to_dec(hi), 0)))  # noqa: E731
        if part == "company":
            chk = validate_gstin(f.get("gstin", ""))
            if not chk["ok"] or chk.get("empty"):
                raise Problem(chk["message"] or "GSTIN is needed.")
            return {"name": t(f.get("name"), "Company name", 160, True), "gstin": f["gstin"].strip().upper(), "cin": t(f.get("cin"), "CIN", 30), "address": t(f.get("address"), "Address", 400, True), "city": t(f.get("city"), "City", 50), "pin": _pin(f.get("pin")),
                    "phone": t(f.get("phone"), "Phone", 60), "email": t(f.get("email"), "Email", 120), "signatory": t(f.get("signatory"), "Signatory", 120), "bank": t(f.get("bank"), "Bank details", 500)}
        if part == "limits":
            if g.user["role"] != "Owner":
                raise Problem("Only the Owner can change limits.")
            return {"min_margin": n(f.get("min_margin"), "Lowest margin", high=to_dec(90), places=2), "quote_value": n(f.get("quote_value"), "Approval limit", places=0),
                    "price_days": whole("price_days", "Days before a price is old", 1, 3650), "valid_days": whole("valid_days", "Validity in days", 1, 365), "idle_minutes": whole("idle_minutes", "Idle minutes", 5, 480),
                    "po_value": n(f.get("po_value"), "Order limit", places=0), "pay_value": n(f.get("pay_value"), "Payment limit", places=0), "expense_value": g.limits["expense_value"]}
        if part == "gst_rates":
            v = sorted({n(x, "GST rate", high=pricing.D100, places=2) for x in f.get("gst_rates", "").split(",") if x.strip()}, key=to_dec)
        elif part == "units":
            v = list(dict.fromkeys(t(x, "Unit", 20) for x in f.get("units", "").split(",") if x.strip()))
        elif part in ("terms", "po_terms", "invoice_terms"):
            return t(f.get(part), "Terms", 6000 if part == "terms" else 4000)
        elif part == "holidays":
            v = sorted({sales.day(x, "Holiday") for x in f.get("holidays", "").replace(",", " ").split()})
            if len(v) > 200:
                raise Problem("Enter at most 200 holidays.")
            return v
        elif part == "duties":
            return {k: t(f.get(k), "Name", 80) for k in db.DEFAULTS["duties"]}
        elif part == "backup":
            folder = t(f.get("folder"), "Second backup folder", 400)
            if folder:
                backup.fit(folder, app.config["DATA"])
            return {"folder": folder, "keep": whole("keep", "Copies to retain", 7, 365)}
        elif part == "numbering":
            v = {}
            for k in db.DEFAULTS["numbering"]:
                p = t(f.get(k), "Number pattern", 40, True)
                try:
                    p = re.fullmatch(r"(?:[^{}]|\{fy\}|\{n(?::0[1-6]d)?\})+", p)[0]
                    a, b = p.format(fy="26-27", n=1), p.format(fy="27-28", n=1)
                    ok = p.format(fy="26-27", n=2) != a and b != a and len(p.format(fy="26-27", n=99999)) <= 24
                    if k in ("invoice", "credit") and not re.fullmatch(r"[A-Za-z0-9/-]{1,16}", p.format(fy="26-27", n=99999)):
                        raise Problem("Invoices and credit notes: the GST rule allows at most 16 letters, digits, dashes and slashes.")
                except (KeyError, ValueError, IndexError, AttributeError, TypeError):
                    ok = False
                if not ok:
                    raise Problem("A number pattern needs {fy} for the year and {n:03d} for the count, such as VA/Q/{fy}/{n:03d}.")
                v[k] = p
            if len({x.format(fy="26-27", n=1) for x in v.values()}) < len(v):
                raise Problem("Each kind of record needs its own pattern.")
            return v
        else:
            raise Problem("Choose what to change.")
        if not v or len(v) > 40:
            raise Problem("Enter between 1 and 40 entries.")
        return v

    @app.post("/users/checked")
    @need("users.edit")
    def users_checked():
        def go():
            with db.tx(con()):
                people = ", ".join(f"{r['name']} ({r['role']})" for r in con().execute("SELECT name, role FROM users WHERE active = 1 ORDER BY name"))
                db.log(con(), g.user, "access", 0, "Access checked", people)
        return act(go, "The check is recorded with today's date and your name.", url_for("users"))

    @app.get("/system")
    @need("system.view")
    def system():
        folder = app.config["DATA"] / "backups"
        rows = [{"name": p.name, "at": datetime.fromtimestamp(s.st_mtime).isoformat(timespec="seconds"), "kb": s.st_size // 1024} for p, s in ((p, p.stat()) for p in backup.listing(folder)[:20])]
        people = con().execute("SELECT u.name, u.role, s.created_at, s.seen_at FROM sessions s JOIN users u ON u.id = s.user_id ORDER BY s.seen_at DESC").fetchall()
        return render_template("system.html", turn=app.config["TURN"](), waiting=bridge.waiting(con()), kept=bridge.older(con()), rows=rows, folder=folder, second=db.get_setting(con(), "backup")["folder"], errors=con().execute("SELECT * FROM errors ORDER BY id DESC LIMIT 30").fetchall(), people=people)

    @app.post("/system/backup")
    @need("system.view")
    def backup_now():
        def go():
            p = backup.make(app.config["DB"], app.config["DATA"] / "backups", "manual")
            with db.tx(con()):
                db.log(con(), g.user, "settings", 0, "Backup completed", p.name)
        return act(go, "Backup completed and verified.", url_for("system"))


def _customers(also=None):
    return con().execute("SELECT id, name, state_code FROM customers WHERE active = 1 OR id = ? ORDER BY name", (rid_of(also),)).fetchall()


def _staff(*roles):
    return con().execute(f"SELECT id, name FROM users WHERE active = 1 AND role IN ({','.join('?' * len(roles))}) ORDER BY name", roles).fetchall()  # noqa: S608 - only question marks are joined
