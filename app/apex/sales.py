"""Customers, items, enquiries, quotations and the project a won quotation creates.

Every function takes the signed-in user, checks the input before anything is saved (F5), refuses a stale copy (X11),
writes one history line (E2) and runs whole or not at all. Screens only call these; they hold no rules of their own.
"""
import json
import re
from datetime import date, timedelta
from decimal import Decimal

from .db import Conflict, Missing, Problem, get_setting, log, next_number, now, today, tx
from .rules import pricing
from .rules.calc import D0, D100, STATES, r2, tax_type, to_dec, validate_gstin
from .rules.pricing import LINES, PART_KINDS, paise
from .words import official

# ------------------------------------------------------------------ allowed steps (E3)
STEPS = {
    "Draft": ["Waiting For Approval", "Approved"],
    "Waiting For Approval": ["Approved", "Draft"],
    "Approved": ["Sent", "Replaced"],
    "Sent": ["Won", "Lost", "Replaced"],
    "Lost": ["Sent", "Replaced"],
    "Won": [],
    "Replaced": [],
}
ENQUIRY_STEPS = {"Open": ["Quoted", "Dropped"], "Quoted": ["Won", "Lost", "Open"], "Dropped": ["Open"], "Lost": ["Quoted"], "Won": []}
MEANINGS = [
    ("Enquiry", "Open", "Enquiry received. Quotation not prepared."),
    ("Enquiry", "Quoted", "At least one quotation has been started for it."),
    ("Enquiry", "Dropped", "Not quoted. The reason is recorded."),
    ("Quotation", "Draft", "In preparation. It can be edited."),
    ("Quotation", "Waiting For Approval", "Above an approval limit. Pending approval by a second person; it cannot be changed."),
    ("Quotation", "Approved", "Approved, within limits or by a second person. Ready for submission."),
    ("Quotation", "Sent", "Submitted to the customer. A follow-up date is set."),
    ("Quotation", "Won", "Customer order received and project created."),
    ("Quotation", "Lost", "Not awarded. The reason is recorded."),
    ("Quotation", "Replaced", "Superseded by a newer version. Retained for reference."),
    ("Project", "Live", "Order received, work in progress."),
    ("Accounts", "Margin", "Selling price less cost, as a percentage of the selling price, after discount."),
    ("Accounts", "Taxable value", "Total excluding GST, after any discount."),
]
LOST_REASONS = ["Price", "Delivery time", "Preferred another make", "Project deferred", "Project cancelled", "No response", "Other"]
MAX_LINES, MAX_QTY, MAX_RATE = 2000, Decimal("10000000"), Decimal("1000000000")


# ------------------------------------------------------------------ checks used everywhere
def text(v, label, most=200, need=False):
    s = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(v or "")).encode("utf-8", "ignore").decode().strip()      # half a character from a broken paste is dropped
    if need and not s:
        raise Problem(f"{label} is needed.")
    if len(s) > most:
        raise Problem(f"{label} is too long. The limit is {most} characters.")
    return s


def number(v, label, low=D0, high=MAX_RATE, places=4):
    if v is None or str(v).strip() == "":
        d = D0
    else:
        d = to_dec(v)
        if d is None:
            raise Problem(f"{label}: “{str(v)[:30]}” is not a number.")
    if d < low or d > high:
        raise Problem(f"{label} must be between {low:f} and {high:f}.")
    if d != d.quantize(Decimal(1).scaleb(-places)):
        raise Problem(f"{label}: use at most {places} decimal places.")
    return f"{d.normalize():f}" if d else "0"


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def day(v, label, need=True, not_before=None):
    s = str(v or "").strip()
    if not s:
        if need:
            raise Problem(f"{label} is needed.")
        return ""
    m = re.fullmatch(r"(\d{1,2})-([A-Za-z]{3})-(\d{4})", s)          # as it is shown on every page
    if m and m[2].title() in MONTHS:
        s = f"{m[3]}-{MONTHS.index(m[2].title()) + 1:02d}-{int(m[1]):02d}"
    try:
        d = date.fromisoformat(s)
    except ValueError:
        raise Problem(f"{label} is not a date.") from None
    if not 2000 <= d.year <= 2100:
        raise Problem(f"{label}: check the year.")
    if not_before and s < not_before:
        raise Problem(f"{label} cannot be earlier than {show_date(not_before)}.")
    return s


def choice(v, allowed, label):
    if v not in allowed:
        raise Problem(f"{label}: choose one from the list.")
    return v


def show_date(iso):
    return date.fromisoformat(iso[:10]).strftime("%d-%b-%Y") if iso else ""


def as_id(v, label):
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise Problem(f"{label}: choose one from the list.") from None
    if not 0 < n < 2 ** 62:
        raise Problem(f"{label}: choose one from the list.")
    return n


def one(con, table, rid, label):
    row = con.execute(f"SELECT * FROM {table} WHERE id = ?", (rid if isinstance(rid, int) and abs(rid) < 2 ** 62 else 0,)).fetchone()  # noqa: S608 - table names are constants in this file
    if not row:
        raise Missing(f"That {label} was not found.")
    return row


def same_rev(row, rev, label):
    if str(row["rev"]) != str(rev or ""):
        raise Conflict(f"This {label} was changed by another user while you had it open. Your changes were not saved. "
                       "Reopen it to see the latest version.")


def staff(con, uid, label, roles=None):
    u = con.execute("SELECT * FROM users WHERE id = ? AND active = 1", (as_id(uid, label),)).fetchone()
    if not u or (roles and u["role"] not in roles):
        raise Problem(f"{label}: choose one from the list.")
    return u


# ------------------------------------------------------------------ customers
def save_customer(con, user, f, cid=None):
    name = text(f.get("name"), "Customer name", 160, need=True)
    gstin = text(f.get("gstin"), "GSTIN", 20).upper().replace(" ", "")
    g = validate_gstin(gstin)
    if not g["ok"]:
        raise Problem(g["message"])
    state = g["state_code"] or text(f.get("state_code"), "State", 2, need=True)
    if state not in STATES:
        raise Problem("State: choose one from the list.")
    row = (name, gstin, state, text(f.get("address"), "Address", 600), text(f.get("contact"), "Contact person", 120),
           text(f.get("phone"), "Phone", 40), text(f.get("email"), "Email", 160), text(f.get("city"), "City", 50), text(f.get("pin"), "PIN code", 6))
    if row[8] and not re.fullmatch(r"[1-9]\d{5}", row[8]):
        raise Problem("PIN code must be 6 digits.")
    if row[6] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", row[6]):
        raise Problem("The email address is not valid. Check for a missing @ or dot.")
    with tx(con):
        if gstin:
            other = con.execute("SELECT id, name FROM customers WHERE gstin = ? AND id <> ?", (gstin, cid or 0)).fetchone()
            if other:
                raise Problem(f"{other['name']} already has this GSTIN. Open that customer instead.")
        twin = con.execute("SELECT id FROM customers WHERE name = ? AND state_code = ? AND id <> ?", (name, state, cid or 0)).fetchone()
        if twin and f.get("same_name") != "yes":
            raise Problem(f"There is already a customer called {name} in {STATES[state]}. Select “This is a different customer” to add another.")
        if cid:
            old = one(con, "customers", cid, "customer")
            same_rev(old, f.get("rev"), "customer")
            con.execute("UPDATE customers SET name=?, gstin=?, state_code=?, address=?, contact=?, phone=?, email=?, city=?, pin=?, rev=rev+1 WHERE id=?", (*row, cid))
            keys = ("name", "gstin", "state_code", "address", "contact", "phone", "email", "city", "pin")
            log(con, user, "customer", cid, "Changed", ", ".join(k.replace("_", " ") for k, v in zip(keys, row, strict=True) if old[k] != v))
        else:
            cid = con.execute("INSERT INTO customers (name, gstin, state_code, address, contact, phone, email, city, pin, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                              (*row, now())).lastrowid
            log(con, user, "customer", cid, "Added", name)
    return cid


def switch(con, user, table, label, rid, rev):
    """Customers and items are switched off, never deleted."""
    with tx(con):
        old = one(con, table, rid, label)
        same_rev(old, rev, label)
        con.execute(f"UPDATE {table} SET active = 1 - active, rev = rev + 1 WHERE id = ?", (rid,))  # noqa: S608 - constant names
        log(con, user, label, rid, "Inactive" if old["active"] else "Active")


# ------------------------------------------------------------------ items
def clean_parts(raw):
    raw = raw if raw is not None else []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "[]")
        except ValueError:
            raise Problem("The cost build-up could not be read. Please re-enter it.") from None
    if not isinstance(raw, list) or len(raw) > 40 or not all(isinstance(p, dict) for p in raw):
        raise Problem("The cost build-up could not be read. Please re-enter it.")
    out = []
    for p in raw:
        name = text(p.get("name"), "Cost line", 80)
        amount = number(p.get("amount"), f"Amount of {name or 'a cost line'}", places=2)
        if not name and amount == "0":
            continue
        out.append({"name": name or "Unnamed", "kind": choice(p.get("kind"), PART_KINDS, "Kind of cost"), "amount": amount})
    return out


def units(con):
    """The one list of units: Settings, Units. Units that older records use stay available."""
    from flask import current_app, has_app_context
    own = get_setting(con, "units")
    if not has_app_context() or not current_app.config.get("TRADE"):
        return own
    from core import defaults
    main = (current_app.config["TRADE"].store().read_setting("app", {}) or {}).get("units") or defaults.APP["units"]
    low = {u.lower() for u in main}
    return [*main, *(r[0] for r in con.execute("SELECT DISTINCT unit FROM (SELECT unit FROM items UNION SELECT unit FROM order_lines UNION SELECT unit FROM needs) WHERE unit <> '' ORDER BY 1") if r[0].lower() not in low)]


def save_item(con, user, f, iid=None):
    code = text(f.get("code"), "Item code", 30, need=True).upper()
    name = text(f.get("name"), "Item name", 300, need=True)
    parts = clean_parts(f.get("parts"))
    wastage = number(f.get("wastage_pct"), "Wastage", high=D100, places=2)
    cost = str(pricing.cost_of(parts, wastage)) if parts else number(f.get("cost"), "Cost", places=2)
    row = (code, name, choice(f.get("line"), LINES, "Service line"), choice(f.get("unit"), units(con), "Unit"),
           text(f.get("make"), "Make", 80), hsn(f.get("hsn")), choice(f.get("gst_pct"), get_setting(con, "gst_rates"), "GST rate"),
           json.dumps(parts), wastage, cost, number(f.get("margin_pct"), "Margin", high=Decimal(95), places=2))
    with tx(con):
        if con.execute("SELECT 1 FROM items WHERE code = ? AND id <> ?", (code, iid or 0)).fetchone():
            raise Problem(f"Item code {code} is already used.")
        if iid:
            old = one(con, "items", iid, "item")
            same_rev(old, f.get("rev"), "item")
            priced = today() if Decimal(old["cost"]) != Decimal(cost) or f.get("price_checked") == "yes" else old["priced_on"]
            con.execute("UPDATE items SET code=?, name=?, line=?, unit=?, make=?, hsn=?, gst_pct=?, parts=?, wastage_pct=?, cost=?, margin_pct=?, "
                        "priced_on=?, rev=rev+1 WHERE id=?", (*row, priced, iid))
            log(con, user, "item", iid, "Changed", f"Cost {old['cost']} to {cost}" if Decimal(old["cost"]) != Decimal(cost) else "")
        else:
            iid = con.execute("INSERT INTO items (code, name, line, unit, make, hsn, gst_pct, parts, wastage_pct, cost, margin_pct, priced_on, "
                              "created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (*row, today(), now())).lastrowid
            log(con, user, "item", iid, "Added", f"{code}, cost {cost}")
    return iid


def hsn(v):
    s = text(v, "HSN or SAC", 10)
    if s and not re.fullmatch(r"\d{4}|\d{6}|\d{8}", s):
        raise Problem("HSN or SAC must be 4, 6 or 8 digits.")
    return s


# ------------------------------------------------------------------ enquiries
def save_enquiry(con, user, f, eid=None):
    cust = one(con, "customers", as_id(f.get("customer_id"), "Customer"), "customer")
    owner = staff(con, f.get("owner_id"), "Owner", {"Owner", "Admin", "Sales"})
    old = one(con, "enquiries", eid, "enquiry") if eid else None
    fresh = not old or old["follow_up"] != f.get("follow_up")
    row = (cust["id"], text(f.get("title"), "Work", 200, need=True), text(f.get("site"), "Site", 200), choice(f.get("line"), LINES, "Service line"),
           paise(Decimal(number(f.get("value"), "Estimated value", places=2))), text(f.get("source"), "Source", 80), owner["id"],
           day(f.get("follow_up"), "Follow-up date", not_before=today() if fresh else None), text(f.get("note"), "Note", 2000))
    with tx(con):
        if eid:
            old = one(con, "enquiries", eid, "enquiry")
            same_rev(old, f.get("rev"), "enquiry")
            if old["status"] not in ("Open", "Quoted"):
                raise Problem(f"This enquiry is {official(old['status']).lower()} and can no longer be changed.")
            con.execute("UPDATE enquiries SET customer_id=?, title=?, site=?, line=?, value=?, source=?, owner_id=?, follow_up=?, note=?, rev=rev+1 "
                        "WHERE id=?", (*row, eid))
            log(con, user, "enquiry", eid, "Changed", f"Follow up {show_date(row[7])}")
        else:
            if not cust["active"]:
                raise Problem(f"{cust['name']} is inactive. Activate the customer first.")
            no = next_number(con, "enquiry", today())
            eid = con.execute("INSERT INTO enquiries (number, customer_id, title, site, line, value, source, owner_id, follow_up, note, status, "
                              "created_at) VALUES (?,?,?,?,?,?,?,?,?,?,'Open',?)", (no, *row, now())).lastrowid
            log(con, user, "enquiry", eid, "Added", no)
    return eid


def move_enquiry(con, user, eid, rev, to, reason=""):
    reason = text(reason, "Reason", 300, need=True)
    with tx(con):
        e = one(con, "enquiries", eid, "enquiry")
        same_rev(e, rev, "enquiry")
        if to not in ("Dropped", "Open") or to not in ENQUIRY_STEPS[e["status"]]:
            raise Problem(f"An enquiry that is {official(e['status']).lower()} cannot move to {official(to)}.")
        _enquiry(con, user, eid, to, reason)


def _enquiry(con, user, eid, to, reason=""):
    e = con.execute("SELECT status FROM enquiries WHERE id = ?", (eid,)).fetchone()
    if e and e["status"] != to and to in ENQUIRY_STEPS[e["status"]]:
        con.execute("UPDATE enquiries SET status = ?, reason = ?, rev = rev + 1 WHERE id = ?", (to, reason, eid))
        log(con, user, "enquiry", eid, to, reason)


# ------------------------------------------------------------------ quotations: preparing
def new_quote(con, user, f):
    enq = one(con, "enquiries", as_id(f["enquiry_id"], "Enquiry"), "enquiry") if f.get("enquiry_id") else None
    if enq and enq["status"] not in ("Open", "Quoted"):
        raise Problem(f"This enquiry is {official(enq['status']).lower()}. Reopen it before quoting.")
    cust = one(con, "customers", enq["customer_id"] if enq else as_id(f.get("customer_id"), "Customer"), "customer")
    if not cust["active"]:
        raise Problem(f"{cust['name']} is inactive. Activate the customer first.")
    title = text(enq["title"] if enq else f.get("title"), "Work", 200, need=True)
    site = text(enq["site"] if enq else f.get("site"), "Site", 200)
    line = enq["line"] if enq else choice(f.get("line"), LINES, "Service line")
    valid = (date.today() + timedelta(days=int(get_setting(con, "limits")["valid_days"]))).isoformat()
    with tx(con):
        no = next_number(con, "quote", today())
        qid = con.execute("INSERT INTO quotes (number, enquiry_id, customer_id, customer, title, site, dated, valid_until, terms, status, owner_id, "
                          "status_at, created_at) VALUES (?,?,?,?,?,?,?,?,?,'Draft',?,?,?)",
                          (no, enq["id"] if enq else None, cust["id"], snapshot(cust), title, site, today(), valid, get_setting(con, "terms"),
                           user["id"], now(), now())).lastrowid
        con.execute("INSERT INTO quote_lines (quote_id, pos, kind, line, descr) VALUES (?,0,'section',?,?)", (qid, line, LINES[line]))
        log(con, user, "quote", qid, "Started", no)
        if enq:
            _enquiry(con, user, enq["id"], "Quoted")
    return qid


def snapshot(c):
    return json.dumps({k: c[k] for k in ("name", "gstin", "state_code", "address", "contact", "phone", "email")})


def lines_of(con, qid):
    return [{**dict(r), "parts": json.loads(r["parts"])} for r in con.execute("SELECT * FROM quote_lines WHERE quote_id = ? ORDER BY pos", (qid,))]


def tax_mode(con, customer):
    return tax_type(get_setting(con, "company")["gstin"], customer["state_code"], customer["gstin"])


def clean_lines(con, raw):
    if not isinstance(raw, list) or not all(isinstance(x, dict) for x in raw):
        raise Problem("The items could not be read. Reload the page and try again.")
    if len(raw) > MAX_LINES:
        raise Problem(f"A quotation can hold {MAX_LINES} lines.")
    gst = get_setting(con, "gst_rates")
    known = {r[0] for r in con.execute("SELECT id FROM items")}
    out, line, sec, n = [], "", 0, 0
    for i, x in enumerate(raw, 1):
        where = f"Line {i}"
        if x.get("kind") == "section":
            line, sec, n = choice(x.get("line"), LINES, f"{where}, service line"), sec + 1, 0
            out.append({"kind": "section", "line": line, "no": str(sec), "descr": text(x.get("descr"), f"{where}, section name", 200, need=True),
                        "make": "", "hsn": "", "unit": "", "qty": "0", "cost": "0", "rate": "0", "gst_pct": "0", "parts": [], "wastage_pct": "0",
                        "item_id": None})
            continue
        if not line:
            raise Problem("Start with a section, so every item belongs to a service line.")
        n += 1
        parts = clean_parts(x.get("parts") or [])
        wastage = number(x.get("wastage_pct"), f"{where}, wastage", high=D100, places=2)
        iid = x.get("item_id")
        out.append({"kind": "item", "line": line, "no": text(x.get("no"), f"{where}, number", 20) or f"{sec}.{n:02d}",
                    "descr": text(x.get("descr"), f"{where}, description", 4000, need=True), "make": text(x.get("make"), f"{where}, make", 80),
                    "hsn": hsn(x.get("hsn")), "unit": text(x.get("unit"), f"{where}, unit", 20),
                    "qty": number(x.get("qty"), f"{where}, quantity", high=MAX_QTY),
                    "cost": str(pricing.cost_of(parts, wastage)) if parts else number(x.get("cost"), f"{where}, cost", places=2),
                    "rate": number(x.get("rate"), f"{where}, rate", places=2),
                    "gst_pct": choice(number(x.get("gst_pct"), f"{where}, GST", high=D100, places=2), gst, f"{where}, GST rate"),
                    "parts": parts, "wastage_pct": wastage, "item_id": iid if isinstance(iid, int) and iid in known else None})
    return out


def figures(con, lines, disc_pct, customer):
    return pricing.total(lines, disc_pct, tax_mode(con, customer), get_setting(con, "limits")["min_margin"])


def save_quote(con, user, qid, d):
    """Saves the whole draft in one go. Returns the new rev and the figures."""
    if not isinstance(d, dict):
        raise Problem("The quotation could not be read. Reload the page and try again.")
    lines = clean_lines(con, d.get("lines"))
    disc = number(d.get("disc_pct"), "Discount", high=D100, places=2)
    dated = day(d.get("dated"), "Date")
    head = (text(d.get("title"), "Work", 200, need=True), text(d.get("site"), "Site", 200), dated, day(d.get("valid_until"), "Valid until", not_before=dated),
            text(d.get("terms"), "Terms", 6000), disc)
    with tx(con):
        q = one(con, "quotes", qid, "quotation")
        if q["status"] != "Draft":
            raise Problem(f"This quotation is {official(q['status']).lower()}, so it can no longer be changed. Create a new version instead.")
        same_rev(q, d.get("rev"), "quotation")
        cust = json.loads(q["customer"])
        t = figures(con, lines, disc, cust)
        con.execute("DELETE FROM quote_lines WHERE quote_id = ?", (qid,))
        con.executemany("INSERT INTO quote_lines (quote_id, pos, kind, line, no, descr, make, hsn, unit, qty, cost, rate, gst_pct, parts, wastage_pct, "
                        "item_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        [(qid, i, x["kind"], x["line"], x["no"], x["descr"], x["make"], x["hsn"], x["unit"], x["qty"], x["cost"], x["rate"], x["gst_pct"],
                          json.dumps(x["parts"]), x["wastage_pct"], x["item_id"]) for i, x in enumerate(lines)])
        con.execute("UPDATE quotes SET title=?, site=?, dated=?, valid_until=?, terms=?, disc_pct=?, total_cost=?, taxable=?, tax=?, grand=?, rev=rev+1 "
                    "WHERE id=?", (*head, paise(Decimal(t["cost"])), paise(Decimal(t["taxable"])), paise(Decimal(t["tax"])), paise(Decimal(t["grand"])), qid))
        log(con, user, "quote", qid, "Saved", f"{t['items']} items, total {t['grand']}")
    return {"rev": q["rev"] + 1, "figures": t, "numbers": [x["no"] for x in lines]}


def not_ready(con, q, lines):
    """What must be put right before it can leave Draft (P4)."""
    out = []
    items = [x for x in lines if x["kind"] == "item"]
    if not items:
        out.append("Add at least one item.")
    for test, msg in ((lambda x: to_dec(x["qty"]) <= 0, "no quantity"), (lambda x: to_dec(x["rate"]) <= 0, "no rate"), (lambda x: not x["unit"], "no unit")):
        bad = [x["no"] for x in items if test(x)]
        if bad:
            out.append(f"{len(bad)} item{'s have' if len(bad) > 1 else ' has'} {msg}: {', '.join(bad[:6])}{' and more' if len(bad) > 6 else ''}.")
    if q["valid_until"] < today():
        out.append(f"The validity date, {show_date(q['valid_until'])}, has passed.")
    if to_dec(q["disc_pct"]) >= 100:
        out.append("The discount equals or exceeds the full price.")
    if q["taxable"] >= pricing.MOST:
        out.append("The total is ₹1,000 crore or more. Check the quantities and rates.")
    return out


def approval_reasons(con, q, lines, t):
    """Why a second person must look (E5). Empty means it is within the limits."""
    lim = get_setting(con, "limits")
    out = []
    if t["low"]:
        nos = [lines[i]["no"] for i in t["low"]]
        out.append(f"{len(nos)} item{'s' if len(nos) > 1 else ''} below {lim['min_margin']}% margin: {', '.join(nos[:6])}{' and more' if len(nos) > 6 else ''}")
    if t["margin_low"]:
        out.append(f"Total margin is {t['margin']}%, below {lim['min_margin']}%" if t["margin"] else "The discount equals or exceeds the full price")
    if t["no_cost"]:
        out.append(f"{len(t['no_cost'])} item{'s have' if len(t['no_cost']) > 1 else ' has'} no cost, so the margin cannot be determined")
    if Decimal(t["taxable"]) >= to_dec(lim["quote_value"]):
        out.append("Value is at or above the approval limit")
    return out


def old_prices(con, lines):
    """Items whose catalogue price has not been checked for a while. A warning, not a stop."""
    ids = [x["item_id"] for x in lines if x["item_id"]]
    limit = (date.today() - timedelta(days=int(get_setting(con, "limits")["price_days"]))).isoformat()
    old = {r["id"] for r in con.execute("SELECT id FROM items WHERE priced_on < ?", (limit,))}
    return [x["no"] for x in lines if x["item_id"] in old] if ids else []


# ------------------------------------------------------------------ quotations: moving on
def _step(con, user, q, to, action, detail="", **cols):
    if to not in STEPS[q["status"]]:
        raise Problem(f"A quotation that is {official(q['status']).lower()} cannot become {official(to).lower()}.")
    sets = "".join(f", {k} = ?" for k in cols)
    con.execute(f"UPDATE quotes SET status = ?, status_at = ?, rev = rev + 1{sets} WHERE id = ?",  # noqa: S608 - column names are written below, never typed in
                (to, now(), *cols.values(), q["id"]))
    log(con, user, "quote", q["id"], action, detail)


def submit(con, user, qid, rev):
    with tx(con):
        q = one(con, "quotes", qid, "quotation")
        same_rev(q, rev, "quotation")
        if q["status"] != "Draft":
            raise Problem(f"This quotation is already {official(q['status']).lower()}.")
        lines = lines_of(con, qid)
        stop = not_ready(con, q, lines)
        if stop:
            raise Problem("Not ready. " + " ".join(stop))
        t = figures(con, lines, q["disc_pct"], json.loads(q["customer"]))
        why = approval_reasons(con, q, lines, t)
        if why:
            _step(con, user, q, "Waiting For Approval", "Sent for approval", "; ".join(why), needs="\n".join(why), submitted_by=user["id"], reason="")
        else:
            _step(con, user, q, "Approved", "Approved within the limits", f"Margin {t['margin']}%", needs="", submitted_by=user["id"], approved_by=None, reason="")
        return not why


def may_not_approve(con, user, q):
    """Whoever prepared or submitted it, now or in an earlier round, cannot approve it."""
    if user["id"] in (q["owner_id"], q["submitted_by"]):
        return True
    return con.execute("SELECT 1 FROM history WHERE kind = 'quote' AND ref_id = ? AND user_id = ? AND action IN ('Saved', 'Started', 'New version', 'Sent for approval')",
                       (q["id"], user["id"])).fetchone() is not None


def decide(con, user, qid, rev, yes, reason=""):
    reason = text(reason, "Reason", 500, need=not yes)
    with tx(con):
        q = one(con, "quotes", qid, "quotation")
        same_rev(q, rev, "quotation")
        if q["status"] != "Waiting For Approval":
            raise Problem(f"This quotation is {official(q['status']).lower()}, so there is nothing to approve.")
        if may_not_approve(con, user, q):
            raise Problem("You prepared this quotation, so a second person must approve it.")
        if yes:
            _step(con, user, q, "Approved", "Approved", reason or q["needs"].replace("\n", "; "), approved_by=user["id"], reason=reason)
        else:
            _step(con, user, q, "Draft", "Returned", reason, reason=reason, returned=q["returned"] + 1)


def withdraw(con, user, qid, rev):
    with tx(con):
        q = one(con, "quotes", qid, "quotation")
        same_rev(q, rev, "quotation")
        if q["status"] != "Waiting For Approval":
            raise Problem("Only a quotation pending approval can be recalled.")
        _step(con, user, q, "Draft", "Recalled for revision")


def send(con, user, qid, rev, follow_up):
    follow_up = day(follow_up, "Follow-up date", not_before=today())
    with tx(con):
        q = one(con, "quotes", qid, "quotation")
        same_rev(q, rev, "quotation")
        if q["status"] != "Approved":
            raise Problem("Only an approved quotation can be marked as sent.")
        if q["valid_until"] < today():
            raise Problem(f"Its validity ended on {show_date(q['valid_until'])}. Create a new version with a new date.")
        _step(con, user, q, "Sent", "Sent to customer", f"Follow up {show_date(follow_up)}", follow_up=follow_up)


def follow(con, user, qid, rev, follow_up, note):
    follow_up = day(follow_up, "Next follow-up", not_before=today())
    note = text(note, "Customer response", 500, need=True)
    with tx(con):
        q = one(con, "quotes", qid, "quotation")
        same_rev(q, rev, "quotation")
        if q["status"] != "Sent":
            raise Problem("Follow-ups apply only while a quotation is pending with the customer.")
        con.execute("UPDATE quotes SET follow_up = ?, rev = rev + 1 WHERE id = ?", (follow_up, qid))
        log(con, user, "quote", qid, "Followed up", f"{note} (next {show_date(follow_up)})")


def hand_over(con, user, qid, rev, owner_id):
    """Gives an open quotation to someone else, such as when a person leaves. Whoever prepared it still cannot approve it."""
    to = staff(con, owner_id, "New owner", {"Owner", "Admin", "Sales"})
    with tx(con):
        q = one(con, "quotes", qid, "quotation")
        same_rev(q, rev, "quotation")
        if q["status"] not in ("Draft", "Waiting For Approval", "Approved", "Sent"):
            raise Problem("Only an open quotation can be handed over.")
        if to["id"] == q["owner_id"]:
            raise Problem(f"{to['name']} already has it.")
        was = con.execute("SELECT name FROM users WHERE id = ?", (q["owner_id"],)).fetchone()[0]
        con.execute("UPDATE quotes SET owner_id = ?, rev = rev + 1 WHERE id = ?", (to["id"], qid))
        log(con, user, "quote", qid, "Handed over", f"{was} to {to['name']}")


def lose(con, user, qid, rev, reason, note=""):
    reason = choice(reason, LOST_REASONS, "Reason")
    note = text(note, "Note", 500, need=reason == "Other")
    with tx(con):
        q = one(con, "quotes", qid, "quotation")
        same_rev(q, rev, "quotation")
        if q["status"] != "Sent":
            raise Problem("Only a quotation that was sent can be marked as lost.")
        full = f"{reason}. {note}".strip() if note else reason
        _step(con, user, q, "Lost", "Lost", full, reason=full, follow_up="")
        if q["enquiry_id"]:
            _enquiry(con, user, q["enquiry_id"], "Lost", full)


def reopen(con, user, qid, rev, reason, follow_up):
    reason = text(reason, "Reason", 300, need=True)
    follow_up = day(follow_up, "Follow-up date", not_before=today())
    with tx(con):
        q = one(con, "quotes", qid, "quotation")
        same_rev(q, rev, "quotation")
        if q["status"] != "Lost":
            raise Problem("Only a lost quotation can be reopened.")
        _step(con, user, q, "Sent", "Reopened", reason, reason="", follow_up=follow_up)
        if q["enquiry_id"]:
            _enquiry(con, user, q["enquiry_id"], "Quoted", reason)


def new_version(con, user, qid, rev, reason):
    reason = text(reason, "Reason for revision", 300, need=True)
    with tx(con):
        q = one(con, "quotes", qid, "quotation")
        same_rev(q, rev, "quotation")
        cust = one(con, "customers", q["customer_id"], "customer")
        valid = (date.today() + timedelta(days=int(get_setting(con, "limits")["valid_days"]))).isoformat()
        _step(con, user, q, "Replaced", "Replaced by a new version", reason, reason=reason, follow_up="")
        v = con.execute("SELECT MAX(version) FROM quotes WHERE number = ?", (q["number"],)).fetchone()[0] + 1
        nid = con.execute("INSERT INTO quotes (number, version, enquiry_id, customer_id, customer, title, site, dated, valid_until, terms, disc_pct, status, "
                          "owner_id, status_at, total_cost, taxable, tax, grand, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,'Draft',?,?,?,?,?,?,?)",
                          (q["number"], v, q["enquiry_id"], cust["id"], snapshot(cust), q["title"], q["site"], today(), valid, q["terms"], q["disc_pct"],
                           user["id"], now(), q["total_cost"], q["taxable"], q["tax"], q["grand"], now())).lastrowid
        con.execute("INSERT INTO quote_lines (quote_id, pos, kind, line, no, descr, make, hsn, unit, qty, cost, rate, gst_pct, parts, wastage_pct, item_id) "
                    "SELECT ?, pos, kind, line, no, descr, make, hsn, unit, qty, cost, rate, gst_pct, parts, wastage_pct, item_id FROM quote_lines "
                    "WHERE quote_id = ?", (nid, qid))
        t = figures(con, lines_of(con, nid), q["disc_pct"], json.loads(snapshot(cust)))      # the customer's state may have changed
        con.execute("UPDATE quotes SET tax = ?, grand = ? WHERE id = ?", (paise(Decimal(t["tax"])), paise(Decimal(t["grand"])), nid))
        log(con, user, "quote", nid, "New version", f"{q['number']} version {v}: {reason}")
        if q["enquiry_id"]:
            _enquiry(con, user, q["enquiry_id"], "Quoted", reason)
    return nid


def win(con, user, qid, rev, f):
    """The customer's order: the quotation is won and its project is made, together."""
    po = text(f.get("po_number"), "Customer's order number", 60, need=True)
    po_date = day(f.get("po_date"), "Order date")
    if po_date > today():
        raise Problem("Order date cannot be in the future.")
    handover = day(f.get("handover"), "Handover date", not_before=po_date)
    mgr = staff(con, f.get("manager_id"), "Project manager", {"Project Manager", "Owner", "Admin"})
    with tx(con):
        q = one(con, "quotes", qid, "quotation")
        same_rev(q, rev, "quotation")
        if q["status"] != "Sent":
            raise Problem("Only a quotation that was sent can be won.")
        twin = con.execute("SELECT number FROM projects WHERE customer_id = ? AND po_number = ? COLLATE NOCASE", (q["customer_id"], po)).fetchone()
        if twin:
            raise Problem(f"Order {po} from this customer is already on project {twin['number']}.")
        no = next_number(con, "project", today())
        pid = con.execute("INSERT INTO projects (number, quote_id, customer_id, title, site, po_number, po_date, handover, manager_id, value, budget, status, "
                          "created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,'Live',?)",
                          (no, qid, q["customer_id"], q["title"], q["site"], po, po_date, handover, mgr["id"], q["taxable"], q["total_cost"], now())).lastrowid
        _step(con, user, q, "Won", "Won", f"Order {po}, project {no}", follow_up="")
        log(con, user, "project", pid, "Started", f"From {q['number']} version {q['version']}, order {po}")
        if q["enquiry_id"]:
            _enquiry(con, user, q["enquiry_id"], "Won", f"Order {po}")
        _take_order(con, user, pid, q)
    return pid


def _take_order(con, user, pid, q):
    """The ordered items, which progress, purchase and billing are all counted against, and the first plan."""
    from . import plan
    part, rows = "", []
    for x in lines_of(con, q["id"]):
        if x["kind"] == "section":
            part = x["descr"]
        else:
            rows.append((pid, x["pos"], x["line"], part, x["no"], x["descr"], x["make"], x["hsn"], x["unit"], x["qty"], x["rate"], x["cost"], x["gst_pct"], q["disc_pct"]))
    con.executemany("INSERT INTO order_lines (project_id, pos, line, part, no, descr, make, hsn, unit, qty, rate, cost, gst_pct, disc_pct) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    plan.make_plan(con, user, one(con, "projects", pid, "project"))


def save_project(con, user, pid, f):
    mgr = staff(con, f.get("manager_id"), "Project manager", {"Project Manager", "Owner", "Admin"})
    with tx(con):
        p = one(con, "projects", pid, "project")
        same_rev(p, f.get("rev"), "project")
        handover = day(f.get("handover"), "Handover date", not_before=p["po_date"])
        reason = text(f.get("reason"), "Reason for the new date", 300, need=handover != p["handover"])
        ret = number(f.get("retention_pct", p["retention_pct"]), "Retention %", high=Decimal(20), places=2)
        days = int(to_dec(number(f.get("pay_days", p["pay_days"]), "Credit period (days)", high=Decimal(365), places=0)))
        con.execute("UPDATE projects SET manager_id = ?, handover = ?, retention_pct = ?, pay_days = ?, rev = rev + 1 WHERE id = ?", (mgr["id"], handover, ret, days, pid))
        bits = []
        if handover != p["handover"]:
            bits.append(f"Handover {show_date(p['handover'])} to {show_date(handover)}: {reason}")
        if mgr["id"] != p["manager_id"]:
            bits.append(f"Manager is now {mgr['name']}")
        if (ret, days) != (p["retention_pct"], p["pay_days"]):
            bits.append(f"Retention {ret}%, payment in {days} days")
        log(con, user, "project", pid, "Changed", "; ".join(bits))


# ------------------------------------------------------------------ Excel
def read_sheet(con, data, filename, line):
    """A customer's BoQ from Excel or CSV, as draft lines. Known items get their catalogue cost and rate."""
    from .rules import importer
    from .rules.calc import fmt_qty, line_parts
    choice(line, LINES, "Service line")
    low = filename.lower()
    try:
        if low.endswith((".xlsx", ".xlsm")):
            parsed = importer.parse_xlsx(data)
        elif low.endswith(".csv"):
            parsed = importer.parse_csv(data)
        else:
            raise Problem("Use an Excel file (.xlsx) or a .csv file. Save an old .xls file as .xlsx first.")
        head, mapping = importer.detect_header(parsed["rows"])
        res = importer.build_items(parsed, head, mapping, {"default_gst": "18"})
    except Problem:
        raise
    except Exception as e:  # any broken file: say so in words, keep the cause for the error log
        raise Problem("This file could not be read. Open it in Excel, save it again as .xlsx and retry.") from e
    if "desc" not in mapping:
        raise Problem("No description column was found. Check that the sheet has a row of headings.")
    gst = get_setting(con, "gst_rates")
    cat = {}
    for r in con.execute("SELECT * FROM items WHERE active = 1"):
        cat[r["code"].lower()] = cat[" ".join(r["name"].lower().split())] = r
    out, matched, less, notes = [], 0, 0, list(res.get("notes") or [])
    for it in res["items"][:MAX_LINES]:
        if it["type"] == "section":
            out.append({"kind": "section", "line": line, "descr": str(it["desc"])[:200] or "Section"})
            continue
        if not out:
            out.append({"kind": "section", "line": line, "descr": LINES[line]})
        c = cat.get(" ".join(str(it["desc"]).lower().split())) or (cat.get(str(it.get("model") or "").lower()) if it.get("model") else None)
        g = fmt_qty(to_dec(it.get("gst_pct"), Decimal(18)))
        rate = max(D0, to_dec(it.get("rate"), D0) + to_dec(it.get("inst_rate"), D0))
        net, full = line_parts(it)[2], rate * max(D0, to_dec(it.get("qty"), D0))
        if full and net < full:                                   # these lines have no discount of their own, so the rate carries it
            rate, less = rate * net / full, less + 1
        rate = r2(rate)
        x = {"kind": "item", "descr": str(it["desc"])[:4000], "make": " ".join(v for v in (it.get("make"), it.get("model")) if v)[:80],
             "hsn": it["hsn"] if re.fullmatch(r"\d{4}|\d{6}|\d{8}", str(it.get("hsn") or "")) else "", "unit": str(it.get("unit") or "nos.")[:20],
             "qty": fmt_qty(max(D0, to_dec(it.get("qty"), D0)).quantize(Decimal("0.0001"))), "cost": "0", "rate": str(rate), "gst_pct": g if g in gst else "18",
             "parts": [], "wastage_pct": "0", "item_id": None}
        if c:
            matched += 1
            x.update(cost=c["cost"], parts=json.loads(c["parts"]), wastage_pct=c["wastage_pct"], item_id=c["id"], hsn=x["hsn"] or c["hsn"])
            if not rate:
                x["rate"] = str(pricing.rate_for(c["cost"], c["margin_pct"]))
        out.append(x)
    if less:
        notes.insert(0, f"The discount of {less} item{'s' if less > 1 else ''} is deducted from the rate.")
    if not any(x["kind"] == "item" for x in out):
        raise Problem("No items were found in this file.")
    flags = [f"Row {f.get('row', '?')}: {f.get('msg') or f.get('message') or ''}".strip() for f in (res.get("flags") or [])][:20]
    return {"lines": out, "matched": matched, "notes": notes + flags}
