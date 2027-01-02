"""Work outside projects: a task or follow-up that one person assigns to another, what recurs, templates, and the measures.

The person it is assigned to does it and submits it. Only the person who assigned it closes it, or returns it for correction.
A task that a person assigns to themselves is closed by them directly."""
import calendar
import json
import re
from datetime import date, timedelta
from statistics import median

from . import db, plan
from .db import Missing, log, now, tx
from .sales import Problem, as_id, choice, day, one, same_rev, show_date, staff, text

KINDS = ("Task", "Follow-Up")
PRIORITIES = ("High", "Medium", "Low")
OPEN = ("Assigned", "In Progress", "On Hold", "Submitted")
EVERY = ("Daily", "Weekly", "Monthly", "Quarterly", "Half-Yearly", "Yearly")
MONTHS = {"Monthly": 1, "Quarterly": 3, "Half-Yearly": 6, "Yearly": 12}
SEES_ALL = {"Owner", "Admin", "Project Manager"}
CLOSES_ALL = {"Owner", "Admin"}                                  # they close it when the person who assigned it has left
REF = re.compile(r"(?:(?:quote|order|vendor_quote|vendor_po|goods_receipt|vendor_bill|vendor_payment|proforma|invoice|ra_bill|credit_note|receipt|delivery_challan|letter|lead):[0-9a-f]{32}|/(?:projects|extra|opportunities|designs|boqs|rfqs|pricing|requests|stores|subcontracting|invoices)/\d{1,15})")
MIN_TASKS = 5                                                     # a share worked out from fewer tasks says nothing


def sees_all(user):
    return user["role"] in SEES_ALL


def may_open(con, user, w):
    return sees_all(user) or user["id"] in (w["owner_id"], w["by_id"]) or con.execute("SELECT 1 FROM work_watch WHERE work_id = ? AND user_id = ?", (w["id"], user["id"])).fetchone() is not None


def may_close(con, user, w):
    if user["id"] == w["by_id"]:
        return True
    left = not con.execute("SELECT active FROM users WHERE id = ?", (w["by_id"],)).fetchone()[0]
    return left and user["role"] in CLOSES_ALL


def get(con, user, wid):
    w = one(con, "work", wid, "task")
    if not may_open(con, user, w):
        raise Missing("That task is not available.")
    return w


def _checks(raw, old=()):
    """One step on each line. A step that was ticked and is kept as it was stays ticked."""
    was = {c["t"]: c["ok"] for c in old}
    out = []
    for t in str(raw or "").splitlines():
        t = " ".join(t.split())[:200]
        if t and t not in [c["t"] for c in out]:
            out.append({"t": t, "ok": bool(was.get(t))})
    if len(out) > 40:
        raise Problem("Checklist: enter 40 steps or fewer.")
    return out


def _words(f):
    kind = choice(f.get("kind") or "Task", KINDS, "Type")
    v = {"title": text(f.get("title"), "Task", 160, need=True), "note": text(f.get("note"), "Details", 2000), "kind": kind, "party": text(f.get("party"), "Follow up with", 160, need=kind == "Follow-Up"),
         "priority": choice(f.get("priority") or "Medium", PRIORITIES, "Priority")}
    return v if kind == "Follow-Up" else v | {"party": ""}


def _list(f, k):
    return f.getlist(k) if hasattr(f, "getlist") else list(f.get(k) or [])


def _watchers(con, wid, ids, but):
    con.execute("DELETE FROM work_watch WHERE work_id = ?", (wid,))
    for i in sorted({staff(con, x, "Keep informed")["id"] for x in ids if x} - set(but)):
        con.execute("INSERT INTO work_watch (work_id, user_id) VALUES (?,?)", (wid, i))


def create(con, user, f):
    """One task for each person selected. Each has their own, so that one person's delay does not hide behind another."""
    who = [staff(con, x, "Assigned to") for x in dict.fromkeys(x for x in _list(f, "owner_id") if x)]
    if not who:
        raise Problem("Assigned to: select at least one person.")
    if len(who) > 20:
        raise Problem("Assigned to: select 20 people or fewer.")
    v = _words(f) | {"due": day(f.get("due"), "Due date", not_before=db.today()), "checklist": json.dumps(_checks(f.get("checklist")))}
    ref = str(f.get("ref") or "")
    v |= {"ref": ref, "ref_name": text(f.get("ref_name"), "Record", 160)} if REF.fullmatch(ref) else {}
    ids = []
    with tx(con):
        for w in who:
            ids.append(_add(con, user, v | {"owner_id": w["id"]}))
            _watchers(con, ids[-1], _list(f, "watch"), (w["id"], user["id"]))
            log(con, user, "work", ids[-1], "Assigned", f"To {w['name']}, due {show_date(v['due'])}")
    return ids


def _add(con, user, v):
    own = v["owner_id"] == user["id"]                             # one's own task needs no acceptance
    v = {"status": "In Progress" if own else "Assigned", "started_at": now() if own else "", **v, "by_id": user["id"], "first_due": v.get("first_due") or v["due"], "created_at": now()}
    return con.execute(f"INSERT INTO work ({', '.join(v)}) VALUES ({','.join('?' * len(v))})", tuple(v.values())).lastrowid  # noqa: S608 - fixed column names


def _set(con, wid, **v):
    con.execute(f"UPDATE work SET {', '.join(k + ' = ?' for k in v)}, rev = rev + 1 WHERE id = ?", (*v.values(), wid))  # noqa: S608 - fixed column names


def save(con, user, wid, f):
    """Changes by the person who assigned it."""
    who = staff(con, f.get("owner_id"), "Assigned to")
    with tx(con):
        w = get(con, user, wid)
        same_rev(w, f.get("rev"), "task")
        if not may_close(con, user, w):
            raise Problem("Only the person who assigned the task can change it.")
        if w["status"] not in ("Assigned", "In Progress", "On Hold"):
            raise Problem("This task can no longer be changed.")
        v = _words(f) | {"due": w["due"] if f.get("due") == w["due"] else day(f.get("due"), "Due date", not_before=db.today()), "checklist": json.dumps(_checks(f.get("checklist"), json.loads(w["checklist"])))}
        bits = []
        if v["due"] != w["due"]:
            v |= {"moved": w["moved"] + 1, "ask_due": "", "ask_why": ""}
            bits.append(f"due {show_date(w['due'])} to {show_date(v['due'])}")
        if who["id"] != w["owner_id"]:
            own = who["id"] == w["by_id"]
            v |= {"owner_id": who["id"], "status": "In Progress" if own else "Assigned", "started_at": now() if own else "", "held": "", "ask_due": "", "ask_why": "", "returned_why": ""}
            bits.append(f"assigned to {who['name']}")
        names = {"title": "title", "note": "details", "kind": "type", "party": "follow up with", "priority": "priority", "checklist": "checklist"}
        bits += [n for k, n in names.items() if v[k] != w[k]]
        _set(con, wid, **v)
        _watchers(con, wid, _list(f, "watch"), (who["id"], w["by_id"]))
        log(con, user, "work", wid, "Changed", ", ".join(bits))


def tick(con, user, wid, f):
    """The checklist, by the person doing the task."""
    with tx(con):
        w = get(con, user, wid)
        if f.get("rev"):                                          # a page opened before the list was changed would tick the wrong lines
            same_rev(w, f.get("rev"), "task")
        if user["id"] != w["owner_id"] or w["status"] not in ("Assigned", "In Progress", "On Hold"):
            raise Problem("Only the person the task is assigned to can update its checklist.")
        rows, on = json.loads(w["checklist"]), set(_list(f, "ok"))
        _set(con, wid, checklist=json.dumps([{"t": c["t"], "ok": str(i) in on} for i, c in enumerate(rows)]))


def move(con, user, wid, f):
    """The steps of a task: accept, hold, submit, complete, return, cancel, and a new date that is asked for and answered."""
    to = str(f.get("to") or "")
    with tx(con):
        w = get(con, user, wid)
        same_rev(w, f.get("rev"), "task")
        mine, closes, st = user["id"] == w["owner_id"], may_close(con, user, w), w["status"]
        why = lambda label="Reason": text(f.get("reason"), label, 1000, need=True)  # noqa: E731
        if to == "accept" and mine and st in ("Assigned", "On Hold"):
            _set(con, wid, status="In Progress", started_at=w["started_at"] or now(), held="")
            log(con, user, "work", wid, "Accepted" if st == "Assigned" else "Resumed")
        elif to == "hold" and mine and st in ("Assigned", "In Progress"):
            r = why()
            _set(con, wid, status="On Hold", held=r[:300], started_at=w["started_at"] or now())
            log(con, user, "work", wid, "On Hold", r)
        elif to == "submit" and mine and st in ("Assigned", "In Progress", "On Hold"):
            left = sum(not c["ok"] for c in json.loads(w["checklist"]))
            if left:
                raise Problem(f"{left} checklist step{'s are' if left > 1 else ' is'} pending. Complete the checklist first.")
            r = text(f.get("reason"), "Outcome", 1000, need=w["kind"] == "Follow-Up")
            t = now()
            done = closes                                         # assigned by the same person: nobody else has to check it
            _set(con, wid, status="Completed" if done else "Submitted", outcome=r, submitted_at=t, done_at=t if done else "", started_at=w["started_at"] or t, held="", ask_due="", ask_why="", returned_why="")
            log(con, user, "work", wid, "Completed" if done else "Submitted", r)
        elif to == "complete" and closes and st == "Submitted":
            _set(con, wid, status="Completed", done_at=now())
            log(con, user, "work", wid, "Completed", text(f.get("reason"), "Remarks", 1000))
        elif to == "return" and closes and st == "Submitted":
            r = why("What is to be corrected")
            _set(con, wid, status="In Progress", returned=w["returned"] + 1, returned_why=r[:300], submitted_at="")
            log(con, user, "work", wid, "Returned", r)
        elif to == "reopen" and closes and st in ("Completed", "Cancelled"):
            r = why()
            _set(con, wid, status="In Progress", returned=w["returned"] + (st == "Completed"), returned_why=r[:300], submitted_at="", done_at="")
            log(con, user, "work", wid, "Reopened", r)
        elif to == "cancel" and closes and st in OPEN:
            r = why()
            _set(con, wid, status="Cancelled", done_at=now(), held="", ask_due="", ask_why="")
            log(con, user, "work", wid, "Cancelled", r)
        elif to == "ask" and mine and not closes and st in ("Assigned", "In Progress", "On Hold"):
            d, r = day(f.get("due"), "New due date", not_before=db.today()), why()
            if d == w["due"]:
                raise Problem("Select a date other than the present due date.")
            _set(con, wid, ask_due=d, ask_why=r[:300])
            log(con, user, "work", wid, "New date requested", f"{show_date(d)}: {r}")
        elif to in ("agree", "decline") and closes and w["ask_due"] and st in OPEN:
            if to == "agree":
                _set(con, wid, due=w["ask_due"], moved=w["moved"] + 1, ask_due="", ask_why="")
                log(con, user, "work", wid, "New date approved", f"{show_date(w['due'])} to {show_date(w['ask_due'])}")
            else:
                r = why()
                _set(con, wid, ask_due="", ask_why="")
                log(con, user, "work", wid, "New date declined", r)
        else:
            raise Problem("That step is not available for this task now. Reload the page.")


def comment(con, user, wid, f):
    """A comment on a task. The person it is for can open the task from then on."""
    who = staff(con, f["for_id"], "For") if f.get("for_id") else None
    plan.comment(con, user, "work", wid, f)
    if who and not may_open(con, who, get(con, user, wid)):
        with tx(con):
            con.execute("INSERT OR IGNORE INTO work_watch (work_id, user_id) VALUES (?,?)", (wid, who["id"]))


# ------------------------------------------------------------------ recurring tasks
def _month_day(y, m, d):
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return date(y, m, min(d, calendar.monthrange(y, m)[1]))


def after(s, d, off):
    """The due date that follows d. A daily task skips Sundays and holidays; the others keep their date, as statutory dates do."""
    if s["every"] == "Daily":
        return plan.on_or_after(d + timedelta(days=1), off)
    if s["every"] == "Weekly":
        return d + timedelta(days=7)
    return _month_day(d.year, d.month + MONTHS[s["every"]], s["day_no"])


def save_series(con, user, f, sid=None):
    who = staff(con, f.get("owner_id"), "Assigned to")
    every = choice(f.get("every"), EVERY, "Repeats")
    first = day(f.get("next_due"), "Next due date", not_before=db.today())
    until = day(f.get("until"), "End date", need=False, not_before=first) if f.get("until") else ""
    lead = as_id(f.get("lead_days") or 0, "Days in advance") if str(f.get("lead_days") or "0") != "0" else 0
    if lead > 60:
        raise Problem("Days in advance: enter 60 or fewer.")
    v = _words(f) | {"owner_id": who["id"], "every": every, "next_due": first, "day_no": int(first[8:]), "until": until, "lead_days": 0 if every == "Daily" else lead, "checklist": json.dumps(_checks(f.get("checklist")))}
    with tx(con):
        if sid:
            s = one(con, "work_series", sid, "recurring task")
            same_rev(s, f.get("rev"), "recurring task")
            if user["id"] != s["by_id"] and user["role"] not in CLOSES_ALL:
                raise Problem("Only the person who created the recurring task can change it.")
            con.execute(f"UPDATE work_series SET {', '.join(k + ' = ?' for k in v)}, rev = rev + 1 WHERE id = ?", (*v.values(), sid))  # noqa: S608 - fixed column names
        else:
            v |= {"by_id": user["id"], "created_at": now()}
            sid = con.execute(f"INSERT INTO work_series ({', '.join(v)}) VALUES ({','.join('?' * len(v))})", tuple(v.values())).lastrowid  # noqa: S608 - fixed column names
        log(con, user, "series", sid, "Saved", f"{every}, next due {show_date(first)}, assigned to {who['name']}")
    roll(con)
    return sid


def switch_series(con, user, sid, rev):
    with tx(con):
        s = one(con, "work_series", sid, "recurring task")
        same_rev(s, rev, "recurring task")
        if user["id"] != s["by_id"] and user["role"] not in CLOSES_ALL:
            raise Problem("Only the person who created the recurring task can change it.")
        on = not s["active"]
        nxt, off = date.fromisoformat(s["next_due"]), plan.off_days(con)
        while on and nxt < date.today():                          # what fell due while it was stopped is not created now
            nxt = after(s, nxt, off)
        con.execute("UPDATE work_series SET active = ?, next_due = ?, rev = rev + 1 WHERE id = ?", (int(on), nxt.isoformat(), sid))
        log(con, user, "series", sid, "Started" if on else "Stopped")
    if on:
        roll(con)


def roll(con):
    """Creates the recurring tasks that are due to appear. Called when Apex is used, so nothing has to run at night."""
    today = date.today()
    due = "SELECT * FROM work_series WHERE active = 1 AND date(next_due, '-' || lead_days || ' days') <= ?"
    if not con.execute(due, (today.isoformat(),)).fetchone():
        return 0
    made, off = 0, plan.off_days(con)
    with tx(con):
        for s in con.execute(due, (today.isoformat(),)).fetchall():
            d, by, owner = date.fromisoformat(s["next_due"]), *(con.execute("SELECT * FROM users WHERE id = ?", (s[k],)).fetchone() for k in ("by_id", "owner_id"))
            if not owner["active"]:                               # nobody would do it: it is stopped, and its creator is told
                con.execute("UPDATE work_series SET active = 0, rev = rev + 1 WHERE id = ?", (s["id"],))
                log(con, by, "series", s["id"], "Stopped", f"{owner['name']} no longer uses Apex. Assign it to another person.")
                continue
            for _ in range(400):
                if (d - timedelta(days=s["lead_days"])) > today or (s["until"] and d.isoformat() > s["until"]):
                    break
                nxt = after(s, d, off)
                late = s["every"] == "Daily" and nxt <= today     # days on which Apex was not opened: only the last one still matters
                if not late and not con.execute("SELECT 1 FROM work WHERE series_id = ? AND first_due = ?", (s["id"], d.isoformat())).fetchone():
                    wid = _add(con, by, {k: s[k] for k in ("title", "note", "kind", "party", "priority", "checklist", "owner_id")} | {"due": d.isoformat(), "series_id": s["id"]})
                    log(con, by, "work", wid, "Assigned", f"To {owner['name']}, due {show_date(d.isoformat())}. Recurring, {s['every'].lower()}")
                    made += 1
                d = nxt
            con.execute("UPDATE work_series SET next_due = ?, active = ? WHERE id = ?", (d.isoformat(), int(not (s["until"] and d.isoformat() > s["until"])), s["id"]))
    return made


# ------------------------------------------------------------------ templates
def save_template(con, user, f, rows, tid=None):
    name, note, steps = text(f.get("name"), "Template name", 120, need=True), text(f.get("note"), "Purpose", 300), []
    for r in rows:
        if not str(r.get("title") or "").strip() and str(r.get("days") or "0").strip() == "0" and not r.get("owner"):
            continue
        n = str(r.get("days") or "0").strip()
        if not (n.isascii() and n.isdigit() and int(n) <= 365):
            raise Problem("Days: enter a whole number from 0 to 365.")
        steps.append({"title": text(r.get("title"), "Task", 160, need=True), "days": int(n), "owner": staff(con, r["owner"], "Assigned to")["id"] if r.get("owner") else 0, "priority": choice(r.get("priority") or "Medium", PRIORITIES, "Priority")})
    if not steps:
        raise Problem("Enter at least one task.")
    if len(steps) > 40:
        raise Problem("Enter 40 tasks or fewer.")
    with tx(con):
        if tid:
            same_rev(one(con, "work_templates", tid, "template"), f.get("rev"), "template")
            con.execute("UPDATE work_templates SET name = ?, note = ?, steps = ?, rev = rev + 1 WHERE id = ?", (name, note, json.dumps(steps), tid))
        else:
            tid = con.execute("INSERT INTO work_templates (name, note, steps, created_at) VALUES (?,?,?,?)", (name, note, json.dumps(steps), now())).lastrowid
        log(con, user, "work_template", tid, "Saved", f"{len(steps)} tasks")
    return tid


def drop_template(con, user, tid, rev):
    with tx(con):
        same_rev(one(con, "work_templates", tid, "template"), rev, "template")
        con.execute("UPDATE work_templates SET active = 0, rev = rev + 1 WHERE id = ?", (tid,))
        log(con, user, "work_template", tid, "Removed")


def use_template(con, user, tid, f):
    """All the tasks of a template at once. `for` names what they are for, such as the new employee."""
    t = one(con, "work_templates", tid, "template")
    if not t["active"]:
        raise Problem("This template was removed.")
    what, start = text(f.get("for"), "Reference", 100), day(f.get("start"), "Start date", not_before=db.today())
    usual = staff(con, f.get("owner_id"), "Assigned to")
    off, n = plan.off_days(con), 0
    with tx(con):
        for s in json.loads(t["steps"]):
            who = con.execute("SELECT * FROM users WHERE id = ? AND active = 1", (s["owner"],)).fetchone() or usual
            due = plan.on_or_after(date.fromisoformat(start) + timedelta(days=s["days"]), off).isoformat()
            wid = _add(con, user, {"title": (f"{s['title']}: {what}" if what else s["title"])[:160], "priority": s["priority"], "owner_id": who["id"], "due": due})
            log(con, user, "work", wid, "Assigned", f"To {who['name']}, due {show_date(due)}. From the template {t['name']}")
            n += 1
    return n


MEANINGS = [
    ("Assignment", "Assigned", "Assigned. Pending acceptance by the assignee."), ("Assignment", "In Progress", "Accepted. Work is in progress."), ("Assignment", "On Hold", "Work is suspended. The reason is recorded."),
    ("Assignment", "Submitted", "Submitted by the assignee. Pending verification by the person who assigned it."), ("Assignment", "Completed", "Verified and closed by the person who assigned it."),
    ("Assignment", "Cancelled", "Withdrawn by the person who assigned it."),
]


# ------------------------------------------------------------------ what waits, and the measures
LIST = "SELECT w.*, o.name owner, b.name by_name FROM work w JOIN users o ON o.id = w.owner_id JOIN users b ON b.id = w.by_id WHERE "


def waiting(con, user):
    """(date it is due or waits since, what to do, details, who, id, action, is it a due date) for the person's own list."""
    me, out = user["id"], []
    for w in con.execute(LIST + "w.owner_id = ? AND w.status IN ('Assigned', 'In Progress', 'On Hold') ORDER BY w.due, w.id LIMIT 200", (me,)):
        sub = [f"Assigned by {w['by_name']}" if w["by_id"] != me else "", f"with {w['party']}" if w["party"] else "", f"On hold: {w['held'][:80].rstrip('.')}" if w["held"] else "", f"Returned: {w['returned_why'][:80].rstrip('.')}" if w["returned_why"] else ""]
        out.append((w["due"], w["title"], ". ".join(x for x in sub if x), w["owner"], w["id"], "Accept" if w["status"] == "Assigned" else "Update", True))
    left = " OR b.active = 0" if user["role"] in CLOSES_ALL else ""      # somebody still has to verify what a leaver assigned
    for w in con.execute(LIST + f"(w.by_id = ?{left}) AND w.owner_id <> ? AND (w.status = 'Submitted' OR (w.ask_due <> '' AND w.status IN ('Assigned', 'In Progress', 'On Hold'))) ORDER BY w.id LIMIT 200", (me, me)):
        if w["status"] == "Submitted":
            out.append((w["submitted_at"][:10], f"Verify: {w['title']}", f"Submitted by {w['owner']}", w["owner"], w["id"], "Verify", False))
        else:
            out.append((db.today(), f"New date requested: {w['title']}", f"{w['owner']} asks for {show_date(w['ask_due'])}: {w['ask_why'][:80].rstrip('.')}", w["owner"], w["id"], "Decide", False))
    return out


def _days(a, b):
    return max(0, (date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days)


def measures(con, days, owner=None):
    """For each person, and for the team: from tasks submitted in the last `days` days, and from what is open now."""
    since, today = (date.today() - timedelta(days=days)).isoformat(), db.today()
    who = {r["id"]: r["name"] for r in con.execute("SELECT id, name FROM users WHERE active = 1 ORDER BY name") if owner in (None, r["id"])}
    ended = [w for w in con.execute("SELECT * FROM work WHERE status IN ('Submitted', 'Completed') AND submitted_at >= ?", (since,)).fetchall() if w["owner_id"] in who]
    live = [w for w in con.execute("SELECT * FROM work WHERE status IN ('Assigned', 'In Progress', 'On Hold')").fetchall() if w["owner_id"] in who]
    checked = [w for w in con.execute("SELECT * FROM work WHERE status = 'Completed' AND by_id <> owner_id AND done_at >= ?", (since,)).fetchall() if w["by_id"] in who]
    checked_wait = [w for w in con.execute("SELECT * FROM work WHERE status = 'Submitted'").fetchall() if w["by_id"] in who]

    def of(end, op, ch, wait):
        n, share = len(end), lambda k: round(100 * k / len(end)) if len(end) >= MIN_TASKS else None
        started = [w for w in op if w["started_at"]]
        others = [w for w in end if w["by_id"] != w["owner_id"]]
        return {"done": n, "on_time": share(sum(w["submitted_at"][:10] <= w["due"] for w in end)), "first_date": share(sum(w["submitted_at"][:10] <= w["first_due"] for w in end)),
                "cycle": median(_days(w["started_at"], w["submitted_at"]) for w in end) if n else None,
                "first_time": round(100 * sum(w["returned"] == 0 for w in others) / len(others)) if len(others) >= MIN_TASKS else None,
                "open": len(op), "late": sum(w["due"] < today for w in op), "hold": sum(w["status"] == "On Hold" for w in op),
                "age": max((_days(w["started_at"], today) for w in started), default=None),
                "review": median(_days(w["submitted_at"], w["done_at"]) for w in ch) if ch else None, "to_verify": len(wait)}
    rows = [{"id": i, "name": nm, **of([w for w in ended if w["owner_id"] == i], [w for w in live if w["owner_id"] == i], [w for w in checked if w["by_id"] == i], [w for w in checked_wait if w["by_id"] == i])} for i, nm in who.items()]
    return {"team": of(ended, live, checked, checked_wait), "people": rows}
