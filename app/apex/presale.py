"""The work before the quotation: opportunities, designs with their review, and the final BOQ.

  * An opportunity is a job worth spending design time on. Its stage follows the work that is done for it, so nobody enters it twice.
  * A deliverable is not approved while a comment on it is open, and not by the person who made it.
  * A frozen BOQ is never edited. Its next version carries the same lines (uid), so prices and everything after them know which line is which."""
import json
import secrets
from datetime import date, timedelta
from decimal import Decimal

from . import work
from .access import can
from .db import Problem, log, next_number, now, today, tx
from .rules.calc import STATES, r2, to_dec, validate_gstin
from .rules.pricing import LINES
from .sales import choice, day, number, one, same_rev, staff, text

STAGES = ("Open", "In Design", "Pricing", "Quoted", "Negotiation", "On Hold", "Won", "Lost")
LIVE = ("Open", "In Design", "Pricing", "Quoted", "Negotiation")
REASONS = ("Price", "Delivery time", "Preferred another make", "Preferred another vendor", "Project deferred", "Project cancelled", "No response", "Outside our scope", "Other")
HOW = ("Call", "Meeting", "Site Visit", "Email", "Message")
BANDS = ((0, "Value not entered"), (500_000, "Up to ₹5 L"), (2_500_000, "₹5 L to ₹25 L"), (10_000_000, "₹25 L to ₹1 Cr"), (None, "Above ₹1 Cr"))
KINDS = ("Layout", "SLD", "3D View", "BOQ", "Technical Note", "Other")
D_STATUS = ("To Do", "In Progress", "For Review", "Changes Requested", "Approved", "Submitted To Customer")
B_STATUS = ("Draft", "For Review", "Changes Requested", "Frozen", "Superseded")
SOURCES = ("Our Reviewer", "Customer", "Consultant")
R_TABLE = {"deliverable": "deliverables", "boq": "boqs"}
MEANINGS = [("Opportunity", s, w) for s, w in (("Open", "Accepted as a job to work on"), ("In Design", "A design is being made"), ("Pricing", "The BOQ is being priced"), ("Quoted", "A quotation is with the customer"), ("Negotiation", "Terms or prices are being discussed"),
                                               ("On Hold", "Stopped for a time, with a reason"), ("Won", "The customer placed an order"), ("Lost", "No order, with the reason"))] \
    + [("Deliverable", s, w) for s, w in (("To Do", "Not begun"), ("In Progress", "Being prepared"), ("For Review", "Waits for the reviewer"), ("Changes Requested", "The reviewer asked for changes"), ("Approved", "May go to the customer"), ("Submitted To Customer", "With the customer"))] \
    + [("BOQ", s, w) for s, w in (("Draft", "Being prepared"), ("For Review", "Waits for the reviewer"), ("Changes Requested", "The reviewer asked for changes"), ("Frozen", "Final. Prices and quotations refer to this version"), ("Superseded", "A later version took its place"))]


def num(v, label, high=Decimal(10 ** 9), places=4):
    return Decimal(number(v, label, high=high, places=places))


def rupees_in(v, label):
    return int(r2(num(v or "0", label, high=Decimal(10 ** 11), places=2)) * 100)


def move_stage(con, user, oid, stage):
    """The stage follows the work. It never goes back by itself, and a closed opportunity stays closed."""
    o = one(con, "opps", oid, "opportunity")
    if o["stage"] not in LIVE or stage in LIVE and LIVE.index(stage) <= LIVE.index(o["stage"]):
        return
    _stage(con, user, o, stage)


def _stage(con, user, o, stage, reason="", **more):
    v = {"stage": stage, "stage_at": now(), "reason": reason, "closed_at": now() if stage in ("Won", "Lost") else "", **more}
    con.execute(f"UPDATE opps SET {', '.join(k + ' = ?' for k in v)}, rev = rev + 1 WHERE id = ?", (*v.values(), o["id"]))  # noqa: S608 - fixed column names
    con.execute("INSERT INTO opp_stages (opp_id, stage, at, user_id) VALUES (?,?,?,?)", (o["id"], stage, now(), user["id"] if user else None))
    log(con, user, "opp", o["id"], stage, reason)


def _opp(con, f):
    gstin = str(f.get("gstin") or "").strip().upper()
    if gstin and not validate_gstin(gstin)["ok"]:
        raise Problem("GSTIN: check the number. It has 15 characters, for example 36ABCDE1234F1Z5.")
    month = str(f.get("month") or "").strip()
    if month and (len(month) != 7 or month[4] != "-" or not month.replace("-", "").isdigit() or not 1 <= int(month[5:]) <= 12):
        raise Problem("Expected order month: select a month.")
    if month and month < today()[:7]:
        raise Problem("Expected order month cannot be in the past.")
    state = gstin[:2] or str(f.get("state_code") or "36")
    if state not in STATES:
        raise Problem("Select the state.")
    return {"customer": text(f.get("customer"), "Customer", 120, need=True), "contact": text(f.get("contact"), "Contact", 80), "phone": text(f.get("phone"), "Phone", 30), "email": text(f.get("email"), "Email", 80), "gstin": gstin, "state_code": state,
            "title": text(f.get("title"), "Title", 160, need=True), "site": text(f.get("site"), "Site address", 300), "city": text(f.get("city"), "City", 60), "requirement": text(f.get("requirement"), "Requirement", 2000), "line": choice(f.get("line"), list(LINES), "Service line"),
            "sector": text(f.get("sector"), "Sector", 60), "source": text(f.get("source"), "Source", 60), "known": int(f.get("known") == "yes"), "value": rupees_in(f.get("value"), "Estimated value"), "chance": int(num(f.get("chance") or "25", "Probability", high=Decimal(100), places=0)),
            "month": month, "owner_id": staff(con, f.get("owner_id"), "Owner")["id"], "consultant": text(f.get("consultant"), "Consultant", 120), "competitor": text(f.get("competitor"), "Competitor", 120),
            "next_on": day(f.get("next_on"), "Next action on"), "next_what": text(f.get("next_what"), "Next action", 200, need=True)}


def save_opp(con, user, f, oid=None):
    v = _opp(con, f)
    with tx(con):
        if oid:
            o = one(con, "opps", oid, "opportunity")
            same_rev(o, f.get("rev"), "opportunity")
            if o["stage"] in ("Won", "Lost"):
                raise Problem("This opportunity is closed. Reopen it first.")
            con.execute(f"UPDATE opps SET {', '.join(k + ' = ?' for k in v)}, rev = rev + 1 WHERE id = ?", (*v.values(), oid))  # noqa: S608
            log(con, user, "opp", oid, "Changed")
            return oid
        v |= {"number": next_number(con, "opp", today()), "lead": str(f.get("lead") or "")[:40], "stage_at": now(), "created_at": now()}
        oid = con.execute(f"INSERT INTO opps ({', '.join(v)}) VALUES ({','.join('?' * len(v))})", tuple(v.values())).lastrowid  # noqa: S608
        con.execute("INSERT INTO opp_stages (opp_id, stage, at, user_id) VALUES (?, 'Open', ?, ?)", (oid, now(), user["id"]))
        log(con, user, "opp", oid, "Created", v["customer"])
    return oid


def from_lead(d):
    """What a lead already says, for the form of a new opportunity."""
    return {"lead": d["id"], "customer": d.get("company"), "contact": d.get("contact"), "phone": d.get("phone"), "email": d.get("email"), "gstin": d.get("gstin"), "state_code": (d.get("gstin") or "36")[:2], "title": str(d.get("requirement") or "").split("\n")[0][:160],
            "site": d.get("site_address"), "city": d.get("city"), "requirement": d.get("requirement"), "line": d.get("sline"), "sector": d.get("sector"), "source": d.get("source"), "known": "yes" if d.get("customer_kind") == "Existing customer" else "",
            "value": d.get("est_value"), "chance": max(25, int(d.get("probability") or 25)), "month": d.get("expected_close"), "consultant": d.get("consultant"), "competitor": d.get("competitor"), "next_on": d.get("next_date"), "next_what": d.get("next_action")}


def lead_ready(d):
    """What is missing on a lead before it becomes an opportunity (process 1)."""
    return [w for k, w in (("owner", "an owner"), ("next_date", "a next date"), ("requirement", "the requirement")) if not d.get(k)]


def close_opp(con, user, oid, f):
    to = choice(f.get("to"), ("Lost", "On Hold", "Open"), "Step")
    with tx(con):
        o = one(con, "opps", oid, "opportunity")
        same_rev(o, f.get("rev"), "opportunity")
        if to == "Open":
            if o["stage"] not in ("Lost", "On Hold"):
                raise Problem("This opportunity is open.")
            back = "Quoted" if o["quote"] else "Pricing" if con.execute("SELECT 1 FROM boqs WHERE opp_id = ? AND status = 'Frozen'", (oid,)).fetchone() else "In Design" if con.execute("SELECT 1 FROM designs WHERE opp_id = ?", (oid,)).fetchone() else "Open"
            return _stage(con, user, o, back)
        if o["stage"] in ("Won", "Lost"):
            raise Problem("This opportunity is closed.")
        why = choice(f.get("why"), REASONS, "Reason") if to == "Lost" else ""
        note = text(f.get("reason"), "Details", 300, need=to == "On Hold" or why == "Other")
        _stage(con, user, o, to, ". ".join(x for x in (why, note) if x), **({"competitor": text(f.get("competitor"), "Competitor", 120) or o["competitor"]} if to == "Lost" else {}))


def call(con, user, kind, ref, f, table=None):
    """One contact with a customer or vendor, on the record it is about. The next date moves with it."""
    v = (day(f.get("on_day") or today(), "Date"), choice(f.get("how"), HOW, "Type"), text(f.get("note"), "Outcome", 1000, need=True), day(f.get("promised"), "Promised date", need=False) or "", day(f.get("next_on"), "Next follow-up", need=False, not_before=today()) or "")
    if v[0] > today():
        raise Problem("Date cannot be in the future.")
    with tx(con):
        con.execute("INSERT INTO calls (kind, ref, on_day, how, note, promised, next_on, user_id, at) VALUES (?,?,?,?,?,?,?,?,?)", (kind, str(ref), *v, user["id"], now()))
        if kind == "opp" and v[4]:
            con.execute("UPDATE opps SET next_on = ?, next_what = ?, rev = rev + 1 WHERE id = ?", (v[4], text(f.get("next_what"), "Next action", 200) or "Follow up", ref))


def calls_of(con, kind, ref):
    return con.execute("SELECT c.*, u.name who FROM calls c JOIN users u ON u.id = c.user_id WHERE c.kind = ? AND c.ref = ? ORDER BY c.on_day DESC, c.id DESC", (kind, str(ref))).fetchall()


def band(paise):
    return next(n for top, n in BANDS if top is None or paise <= top * 100)


# ------------------------------------------------------------------ comments of a review
def remark(con, user, kind, rid, f):
    t = R_TABLE[kind]
    with tx(con):
        r = one(con, t, rid, "record")
        if r["status"] in ("Frozen", "Superseded"):
            raise Problem("This BOQ is frozen. Revise it to change something.")
        who = staff(con, f.get("for_id"), "For")["id"] if f.get("for_id") else None
        line = con.execute("SELECT id FROM boq_lines WHERE id = ? AND boq_id = ?", (f.get("line_id") or 0, rid)).fetchone() if kind == "boq" else None
        con.execute("INSERT INTO remarks (kind, ref_id, line_id, source, who, text, for_id, user_id, at) VALUES (?,?,?,?,?,?,?,?,?)", (kind, rid, line["id"] if line else None, choice(f.get("source"), SOURCES, "Raised by"), text(f.get("who"), "Name", 80), text(f.get("text"), "Comment", 2000, need=True), who, user["id"], now()))
        log(con, user, kind, rid, "Comment", text(f.get("text"), "Comment", 2000)[:200])


def answer(con, user, mid, f):
    to = choice(f.get("to"), ("Closed", "Deferred"), "Step")
    with tx(con):
        r = one(con, "remarks", mid, "comment")
        if r["status"] != "Open":
            raise Problem("This comment is closed already.")
        reply = text(f.get("reply"), "Reply" if to == "Closed" else "Reason", 1000, need=True)
        con.execute("UPDATE remarks SET status = ?, reply = ?, closed_at = ?, closed_by = ? WHERE id = ?", (to, reply, now(), user["id"], mid))
        log(con, user, r["kind"], r["ref_id"], f"Comment {to.lower()}", reply[:200])
    return r


def remarks_of(con, kind, rid):
    return con.execute("SELECT r.*, u.name by_name, t.name for_name, l.pos, l.descr FROM remarks r JOIN users u ON u.id = r.user_id LEFT JOIN users t ON t.id = r.for_id LEFT JOIN boq_lines l ON l.id = r.line_id WHERE r.kind = ? AND r.ref_id = ? ORDER BY r.status <> 'Open', r.id DESC", (kind, rid)).fetchall()


def _open(con, kind, rid):
    return con.execute("SELECT COUNT(*) FROM remarks WHERE kind = ? AND ref_id = ? AND status = 'Open'", (kind, rid)).fetchone()[0]


# ------------------------------------------------------------------ design
def save_design(con, user, oid, f, did=None):
    v = {"title": text(f.get("title"), "Design", 160, need=True), "note": text(f.get("note"), "What is needed", 2000), "owner_id": staff(con, f.get("owner_id"), "Design owner")["id"], "due": day(f.get("due"), "Due date"), "paid": int(f.get("paid") == "yes")}
    with tx(con):
        if did:
            r = one(con, "designs", did, "design")
            same_rev(r, f.get("rev"), "design")
            con.execute(f"UPDATE designs SET {', '.join(k + ' = ?' for k in v)}, rev = rev + 1 WHERE id = ?", (*v.values(), did))  # noqa: S608
            log(con, user, "design", did, "Changed")
            return did
        o = one(con, "opps", oid, "opportunity")
        if o["stage"] in ("Won", "Lost"):
            raise Problem("This opportunity is closed.")
        v |= {"number": next_number(con, "design", today()), "opp_id": oid, "status": "To Do", "by_id": user["id"], "created_at": now()}
        did = con.execute(f"INSERT INTO designs ({', '.join(v)}) VALUES ({','.join('?' * len(v))})", tuple(v.values())).lastrowid  # noqa: S608
        log(con, user, "design", did, "Requested", f"{o['customer']}, {o['title']}")
        propose(con, user, v["owner_id"], f"Prepare the design: {v['title']}", v["due"], f"/designs/{did}", v["number"])
        move_stage(con, user, oid, "In Design")
    return did


def propose(con, user, owner, title, due, ref, name, kind="Task", party=""):
    """A task that Apex gives to the person who has the next step. Only one is open for the same step of the same record."""
    from .db import get_setting
    if "tasks" in get_setting(con, "process")["steps_off"] or con.execute("SELECT 1 FROM work WHERE ref = ? AND title = ? AND owner_id = ? AND status NOT IN ('Completed', 'Cancelled')", (ref, title[:160], owner)).fetchone():
        return None
    who = one(con, "users", owner, "person")
    if not who["active"]:
        return None
    return work._add(con, user, {"title": title[:160], "kind": kind, "party": party[:160], "priority": "Medium", "due": max(due or today(), today()), "ref": ref, "ref_name": name[:160], "owner_id": owner, "note": "", "checklist": "[]"})


def done(con, ref, title=None):
    """The step is recorded, so its task closes by itself."""
    for w in con.execute("SELECT id, title FROM work WHERE ref = ? AND status NOT IN ('Completed', 'Cancelled')", (ref,)).fetchall():
        if title is None or w["title"].startswith(title):
            con.execute("UPDATE work SET status = 'Completed', outcome = 'Done. Closed by Apex when the step was recorded', started_at = CASE started_at WHEN '' THEN created_at ELSE started_at END, submitted_at = ?, done_at = ?, rev = rev + 1 WHERE id = ?", (now(), now(), w["id"]))


def save_deliverable(con, user, did, f, xid=None):
    v = {"name": text(f.get("name"), "Deliverable", 160, need=True), "kind": choice(f.get("kind"), KINDS, "Type"), "package": text(f.get("package"), "Package", 60), "owner_id": staff(con, f.get("owner_id"), "Owner")["id"], "due": day(f.get("due"), "Due date")}
    with tx(con):
        one(con, "designs", did, "design")
        if xid:
            r = one(con, "deliverables", xid, "deliverable")
            same_rev(r, f.get("rev"), "deliverable")
            con.execute(f"UPDATE deliverables SET {', '.join(k + ' = ?' for k in v)}, rev = rev + 1 WHERE id = ?", (*v.values(), xid))  # noqa: S608
            return xid
        v |= {"design_id": did, "status": "To Do", "created_at": now()}
        xid = con.execute(f"INSERT INTO deliverables ({', '.join(v)}) VALUES ({','.join('?' * len(v))})", tuple(v.values())).lastrowid  # noqa: S608
        log(con, user, "design", did, "Deliverable added", v["name"])
        if v["owner_id"] != user["id"]:
            propose(con, user, v["owner_id"], f"Prepare {v['name']}", v["due"], f"/designs/{did}", one(con, "designs", did, "design")["number"])
    return xid


STEPS = {"In Progress": ("To Do", "Changes Requested"), "For Review": ("To Do", "In Progress", "Changes Requested"), "Changes Requested": ("For Review", "Approved", "Submitted To Customer"), "Approved": ("For Review",), "Submitted To Customer": ("Approved",)}


def move_deliverable(con, user, xid, f):
    to = choice(f.get("to"), tuple(STEPS), "Step")
    with tx(con):
        r = one(con, "deliverables", xid, "deliverable")
        same_rev(r, f.get("rev"), "deliverable")
        if r["status"] not in STEPS[to]:
            raise Problem("This deliverable has moved on. Reload the page.")
        own = r["owner_id"] == user["id"]
        if to == "For Review" and not con.execute("SELECT 1 FROM files WHERE kind = 'deliverable' AND ref_id = ?", (xid,)).fetchone():
            raise Problem("Add the file first, then send it for review.")
        if to == "Approved":
            if not can(user, "design.approve"):
                raise Problem("A deliverable is approved by an Admin, a Project Manager, the Owner or another Design Engineer.")
            if n := _open(con, "deliverable", xid):
                raise Problem(f"{n} {'comment is' if n == 1 else 'comments are'} still open. Close or defer them first.")
            if own and user["role"] != "Owner":
                raise Problem("Another person must approve what you made.")
            if own:
                pass_by(con, user, 2, f"Approved own design: {r['name']}", f"/designs/{r['design_id']}", "The Owner approved own work")
        if to == "Changes Requested" and not _open(con, "deliverable", xid) and not text(f.get("reason"), "Reason", 300):
            raise Problem("Enter what is to be changed, or add a comment first.")
        con.execute("UPDATE deliverables SET status = ?, approved_by = ?, version = version + ?, rev = rev + 1 WHERE id = ?", (to, user["id"] if to == "Approved" else r["approved_by"], int(to == "Changes Requested" and r["status"] != "For Review"), xid))
        log(con, user, "design", r["design_id"], f"{r['name']}: {to}", text(f.get("reason"), "Reason", 300))
        _design_status(con, r["design_id"])
    return to


def _design_status(con, did):
    got = [r[0] for r in con.execute("SELECT status FROM deliverables WHERE design_id = ?", (did,))]
    to = "To Do" if not got or set(got) == {"To Do"} else "Submitted To Customer" if set(got) == {"Submitted To Customer"} else "Approved" if set(got) <= {"Approved", "Submitted To Customer"} else "Changes Requested" if "Changes Requested" in got else "For Review" if set(got) <= {"For Review", "Approved", "Submitted To Customer"} else "In Progress"
    con.execute("UPDATE designs SET status = ?, rev = rev + 1 WHERE id = ? AND status <> ?", (to, did, to))
    if to in ("Approved", "Submitted To Customer"):
        done(con, f"/designs/{did}")


def pass_by(con, user, process, what, url, reason):
    """A check that was passed with a right and a reason. All of them are in one list, under Exceptions."""
    con.execute("INSERT INTO passed (process, what, url, reason, user_id, at) VALUES (?,?,?,?,?,?)", (process, what[:300], url, reason[:300], user["id"], now()))


# ------------------------------------------------------------------ BOQ
COLS = ("package", "line", "section", "descr", "make", "model", "alternatives", "hsn", "unit", "qty", "gst_pct")


def clean_boq(rows, usual="it"):
    out, seen = [], set()
    for i, r in enumerate(rows, 1):
        if not any(str(r.get(k) or "").strip() for k in ("descr", "qty", "make", "model")):
            continue
        uid = str(r.get("uid") or "")
        uid = uid if uid.isalnum() and len(uid) == 12 and uid not in seen else secrets.token_hex(6)
        seen.add(uid)
        out.append({"uid": uid, "package": text(r.get("package"), f"Row {i}, package", 60), "line": choice(r.get("line") or usual, list(LINES), f"Row {i}, service line"), "section": text(r.get("section"), f"Row {i}, section", 120), "descr": text(r.get("descr"), f"Row {i}, description", 2000, need=True),
                    "make": text(r.get("make"), f"Row {i}, make", 80), "model": text(r.get("model"), f"Row {i}, model", 80), "alternatives": text(r.get("alternatives"), f"Row {i}, approved alternatives", 200), "hsn": "".join(c for c in str(r.get("hsn") or "") if c.isdigit())[:8],
                    "unit": text(r.get("unit"), f"Row {i}, unit", 20) or "nos.", "qty": f"{num(r.get('qty') or '0', f'Row {i}, quantity', places=3):f}", "gst_pct": f"{num(r.get('gst_pct') or '18', f'Row {i}, GST', high=Decimal(40), places=2):f}"})
    if len(out) > 2000:
        raise Problem("A BOQ can hold 2,000 lines.")
    return out


def new_boq(con, user, oid, title, rows=()):
    lines = clean_boq(rows, one(con, "opps", oid, "opportunity")["line"])
    with tx(con):
        o = one(con, "opps", oid, "opportunity")
        if o["stage"] in ("Won", "Lost"):
            raise Problem("This opportunity is closed.")
        bid = con.execute("INSERT INTO boqs (number, opp_id, title, status, by_id, created_at) VALUES (?,?,?,'Draft',?,?)", (next_number(con, "boq", today()), oid, text(title, "BOQ", 160) or o["title"], user["id"], now())).lastrowid
        _put(con, bid, lines)
        log(con, user, "boq", bid, "Created", f"{len(lines)} lines" if lines else "")
    return bid


def _put(con, bid, lines):
    had = {r["uid"]: r for r in con.execute("SELECT * FROM boq_lines WHERE boq_id = ?", (bid,))}
    for n, x in enumerate(lines):
        r = had.pop(x["uid"], None)
        if r:
            con.execute(f"UPDATE boq_lines SET pos = ?, {', '.join(k + ' = ?' for k in COLS)} WHERE id = ?", (n, *(x[k] for k in COLS), r["id"]))  # noqa: S608
        else:
            con.execute(f"INSERT INTO boq_lines (boq_id, pos, uid, {', '.join(COLS)}) VALUES (?,?,?,{','.join('?' * len(COLS))})", (bid, n, x["uid"], *(x[k] for k in COLS)))  # noqa: S608
    for r in had.values():
        con.execute("DELETE FROM remarks WHERE line_id = ?", (r["id"],))
        con.execute("DELETE FROM boq_lines WHERE id = ?", (r["id"],))


def save_boq(con, user, bid, f, rows):
    with tx(con):
        b = one(con, "boqs", bid, "BOQ")
        same_rev(b, f.get("rev"), "BOQ")
        if b["status"] not in ("Draft", "Changes Requested"):
            raise Problem("Only a draft can be changed. Revise a frozen BOQ to make its next version.")
        _put(con, bid, clean_boq(rows, one(con, "opps", b["opp_id"], "opportunity")["line"]))
        con.execute("UPDATE boqs SET title = ?, rev = rev + 1 WHERE id = ?", (text(f.get("title"), "BOQ", 160, need=True), bid))
        log(con, user, "boq", bid, "Changed")


def boq_lines(con, bid):
    return con.execute("SELECT * FROM boq_lines WHERE boq_id = ? ORDER BY pos", (bid,)).fetchall()


def not_ready(con, bid):
    lines = boq_lines(con, bid)
    out = [] if lines else ["It has no lines"]
    bad = [str(x["pos"] + 1) for x in lines if not to_dec(x["qty"]) or not x["unit"]]
    if bad:
        out.append(f"{'Line' if len(bad) == 1 else 'Lines'} {', '.join(bad[:10])}: enter the quantity and unit")
    if n := _open(con, "boq", bid):
        out.append(f"{n} {'comment is' if n == 1 else 'comments are'} still open")
    return out


def move_boq(con, user, bid, f):
    to = choice(f.get("to"), ("For Review", "Changes Requested", "Frozen"), "Step")
    with tx(con):
        b = one(con, "boqs", bid, "BOQ")
        same_rev(b, f.get("rev"), "BOQ")
        if b["status"] not in {"For Review": ("Draft", "Changes Requested"), "Changes Requested": ("For Review",), "Frozen": ("For Review",)}[to]:
            raise Problem("This BOQ has moved on. Reload the page.")
        if to != "Changes Requested" and (stop := not_ready(con, bid)) and (to == "Frozen" or stop[0] == "It has no lines"):
            raise Problem(". ".join(stop) + ".")
        if to == "Frozen":
            if not can(user, "boq.freeze"):
                raise Problem("A BOQ is frozen by the Owner, an Admin or a Project Manager.")
            if b["by_id"] == user["id"] and user["role"] != "Owner":
                raise Problem("Another person must freeze the BOQ that you made.")
            con.execute("UPDATE boqs SET status = 'Superseded' WHERE number = ? AND version < ? AND status = 'Frozen'", (b["number"], b["version"]))
            _carry(con, b)
            move_stage(con, user, b["opp_id"], "Pricing")
        con.execute("UPDATE boqs SET status = ?, reason = ?, frozen_by = ?, frozen_at = ?, rev = rev + 1 WHERE id = ?", (to, text(f.get("reason"), "Reason", 300, need=to == "Changes Requested"), user["id"] if to == "Frozen" else None, now() if to == "Frozen" else "", bid))
        log(con, user, "boq", bid, to, text(f.get("reason"), "Reason", 300))
    return to


SAME = ("descr", "make", "model", "unit")                          # a line with the same of these keeps its price in the next version


def _carry(con, b):
    """Prices of the version before stay with the lines that did not change. A line whose specification changed is asked for again."""
    was = con.execute("SELECT id FROM boqs WHERE number = ? AND version = ?", (b["number"], b["version"] - 1)).fetchone()
    if not was:
        return
    old = {r["uid"]: r for r in boq_lines(con, was["id"])}
    for x in boq_lines(con, b["id"]):
        o = old.get(x["uid"])
        if o and all(o[k] == x[k] for k in SAME):
            con.execute("UPDATE boq_lines SET budget = ?, budget_note = ?, added = ?, margin = ?, rate = ? WHERE id = ?", (o["budget"], o["budget_note"], o["added"], o["margin"], o["rate"], x["id"]))
            con.execute("UPDATE locks SET boq_id = ? WHERE boq_id = ? AND boq_uid = ? AND undone_at = ''", (b["id"], was["id"], x["uid"]))


def revise(con, user, bid, reason):
    with tx(con):
        b = one(con, "boqs", bid, "BOQ")
        if b["status"] != "Frozen":
            raise Problem("Only a frozen BOQ is revised. This one can be changed directly.")
        if con.execute("SELECT 1 FROM boqs WHERE number = ? AND version > ?", (b["number"], b["version"])).fetchone():
            raise Problem("There is a later version already.")
        new = con.execute("INSERT INTO boqs (number, version, opp_id, title, status, reason, by_id, created_at) VALUES (?,?,?,?,'Draft',?,?,?)", (b["number"], b["version"] + 1, b["opp_id"], b["title"], text(reason, "Reason", 300, need=True), user["id"], now())).lastrowid
        cols = ", ".join(("pos", "uid", *COLS))
        con.execute(f"INSERT INTO boq_lines (boq_id, {cols}) SELECT ?, {cols} FROM boq_lines WHERE boq_id = ? ORDER BY pos", (new, bid))  # noqa: S608
        log(con, user, "boq", new, "Revised", reason)
    return new


def compare(con, b):
    """[(what, line now, line before, the fields that differ)] against the version before."""
    was = con.execute("SELECT id FROM boqs WHERE number = ? AND version = ?", (b["number"], b["version"] - 1)).fetchone()
    if not was:
        return []
    old, out = {r["uid"]: r for r in boq_lines(con, was["id"])}, []
    for x in boq_lines(con, b["id"]):
        o = old.pop(x["uid"], None)
        if not o:
            out.append(("Added", x, None, ""))
        elif diff := [k for k in ("descr", "make", "model", "unit", "qty", "package", "gst_pct") if x[k] != o[k]]:
            out.append(("Changed", x, o, ", ".join({"descr": "description", "gst_pct": "GST"}.get(k, k) for k in diff)))
    return out + [("Removed", o, None, "") for o in old.values()]


def affected(con, b):
    """What was made from a frozen version, for a person to decide about when it is revised."""
    out = [(f"RFQ {r['number']}", f"/rfqs/{r['id']}", r["status"]) for r in con.execute("SELECT * FROM rfqs WHERE boq_id = ? AND status <> 'Closed'", (b["id"],))]
    n = con.execute("SELECT COUNT(*) FROM locks WHERE boq_id = ? AND undone_at = ''", (b["id"],)).fetchone()[0]
    if n:
        out.append((f"{n} locked prices", f"/pricing/{b['id']}", "Locked"))
    if b["quote"]:
        out.append(("Quotation", f"/app/#quote:{b['quote']}", "Made from this BOQ"))
    return out


def from_sheet(rows, con):
    """Rows of an Excel or CSV file as BOQ lines. The headings are found by their usual names."""
    names = {"descr": ("description", "item description", "particulars", "item", "details"), "qty": ("qty", "quantity", "qty."), "unit": ("unit", "uom", "units"), "make": ("make", "brand", "oem"), "model": ("model", "part no", "part number", "model no"), "hsn": ("hsn", "hsn/sac", "hsn code"),
             "gst_pct": ("gst", "gst %", "gst%"), "package": ("package", "system"), "section": ("section", "area", "location"), "alternatives": ("alternatives", "approved makes", "alternate makes")}
    low = lambda c: " ".join(str(c or "").lower().split())  # noqa: E731
    for at, r in enumerate(rows[:40]):  # noqa: B007 - used after the loop
        cols = {k: next((i for i, c in enumerate(r) if low(c) in ws), None) for k, ws in names.items()}
        if cols["descr"] is not None and cols["qty"] is not None:
            break
    else:
        raise Problem("The columns were not found. The sheet needs a heading row with at least Description and Quantity.")
    out, sec = [], ""
    for r in rows[at + 1:]:
        v = {k: str(r[i]).strip() if i is not None and i < len(r) and r[i] is not None else "" for k, i in cols.items()}
        if not v["descr"]:
            continue
        q = to_dec(v["qty"].replace(",", ""))
        if q is None:                                          # a row without a quantity is a heading
            sec = v["descr"].split("\n")[0][:120]
            continue
        out.append({**v, "qty": f"{q:f}", "section": v["section"] or sec, "gst_pct": str(to_dec(v["gst_pct"].replace("%", "")) or "18")})
    if not out:
        raise Problem("No line with a description and a quantity was found.")
    return out


# ------------------------------------------------------------------ figures
def funnel(con, since):
    """How many opportunities reached each stage, and the median days they stayed in it."""
    from statistics import median
    seen, stay = {s: set() for s in STAGES}, {s: [] for s in STAGES}
    per = {}
    for r in con.execute("SELECT s.* FROM opp_stages s JOIN opps o ON o.id = s.opp_id WHERE o.created_at >= ? ORDER BY s.opp_id, s.id", (since,)):
        per.setdefault(r["opp_id"], []).append((r["stage"], r["at"]))
    for oid, rows in per.items():
        for n, (s, at) in enumerate(rows):
            seen[s].add(oid)
            end = rows[n + 1][1] if n + 1 < len(rows) else now()
            stay[s].append((date.fromisoformat(end[:10]) - date.fromisoformat(at[:10])).days)
    return [(s, len(seen[s]), median(stay[s]) if stay[s] else None) for s in STAGES]


def month_end(d=None):
    d = date.fromisoformat(d or today())
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def deliverables_json(rows):
    return json.dumps([dict(r) for r in rows])
