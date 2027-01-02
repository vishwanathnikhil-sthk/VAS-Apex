"""Running a project: tasks and dates, the critical path, measured progress, variation order, the site diary and snags.

A date is typed once. The list, the board, the timeline and the Gantt chart all read the same tasks.
"""
import json
from bisect import bisect_right
from datetime import date, timedelta
from functools import lru_cache

from .access import can
from .db import Problem, get_setting, log, next_number, now, today, tx
from .rules import pricing
from .rules.calc import D0, D100, to_dec
from .rules.pricing import LINES, inr, paise
from .sales import as_id, choice, clean_lines, day, number, one, same_rev, show_date, staff, text
from .words import official

STATUSES = ["Not Started", "In Progress", "With Customer", "Held Up", "Done"]
KINDS = ["Task", "Milestone", "Customer Approval", "Inspection", "Site Visit"]
PHASES = ["Design And Approvals", "Material", "Site Work", "Handover"]
HELD_BY = ["Material", "Approval", "People", "Site access", "Weather", "Customer change", "Other"]
MEANINGS = [
    ("Task", "Not Started", "Work has not commenced."), ("Task", "In Progress", "Work is in progress."), ("Task", "With Customer", "Awaiting the customer's response or approval."),
    ("Task", "Held Up", "Work is suspended. The reason is recorded."), ("Task", "Done", "Completed, with its checklist."),
    ("Project", "Handed Over", "The customer has accepted the work. Bills and payments can still be recorded."), ("Project", "Closed", "Handed over, billed and paid."),
    ("Variation order", "Draft", "Under pricing."), ("Variation order", "Waiting For Approval", "Pending approval by a second person before submission to the customer."), ("Variation order", "With Customer", "Submitted to the customer for approval."),
    ("Variation order", "Accepted", "The customer agreed in writing. It is now part of the order."), ("Variation order", "Refused", "Not approved by the customer. The work must not be executed."),
    ("Snag", "Open", "Defect to be rectified."), ("Snag", "Fixed", "Rectified, pending verification."), ("Snag", "Closed", "Verified by a second person."),
]
# stage, title, kind, share of the working days, checklist. Each step waits for the one before it.
PLAN = {
    "in": [(0, "Site measurement", "Site Visit", 6, ["Room sizes", "Slab and beam heights", "Power and drain points"]), (0, "Shop drawings and samples", "Customer Approval", 14, ["Drawings approved", "Shades and finishes approved"]),
           (1, "Order boards, laminates and hardware", "Task", 14, []), (2, "Partitions and framing", "Task", 18, []), (2, "Ceiling", "Task", 13, ["Services above the ceiling checked"]),
           (2, "Joinery and furniture", "Task", 17, []), (2, "Flooring and paint", "Task", 12, []), (3, "Snags and cleaning, Interiors", "Inspection", 6, ["Snags closed", "Finish warranty issued"])],
    "it": [(0, "Drawings and makes approved", "Customer Approval", 16, ["Layouts approved", "Makes approved", "Network plan agreed"]), (1, "Order equipment and cables", "Task", 18, []), (2, "Conduits and trays", "Task", 16, []),
           (2, "Cabling and termination", "Task", 18, ["Cables labelled at both ends"]), (2, "Equipment installation", "Task", 15, ["Serial numbers noted"]), (2, "Testing and commissioning", "Inspection", 11, ["Test sheets filled", "Customer witnessed"]),
           (3, "As-builts, manuals and training", "Task", 6, ["As-built drawings", "Manuals", "Training completed", "Warranty dates recorded"])],
    "re": [(0, "Site survey and layout frozen", "Site Visit", 10, ["Roof strength checked", "Shadow study completed"]), (0, "Power company approval", "Customer Approval", 20, ["Application filed", "Approval received"]), (1, "Order modules, inverter and structure", "Task", 22, []),
           (2, "Structure", "Task", 14, []), (2, "Modules and wiring", "Task", 16, ["Earthing tested"]), (2, "Inspection and net meter", "Inspection", 14, ["Inspection passed", "Net meter fitted"]), (3, "Commissioning report", "Task", 4, [])],
    "co": [(0, "Brief and site study", "Site Visit", 20, []), (2, "Draft report", "Task", 45, []), (2, "Customer comments", "Customer Approval", 25, []), (3, "Final report accepted", "Task", 10, ["Written acceptance"])],
}


# ------------------------------------------------------------------ working days
def off_days(con):
    return frozenset(get_setting(con, "holidays"))


def works(d, off):
    return d.weekday() != 6 and d.isoformat() not in off


def on_or_after(d, off):
    while not works(d, off):
        d += timedelta(days=1)
    return d


@lru_cache(maxsize=8)
def _closed(off):
    """The holidays that are not Sundays, as day numbers in order. Sundays are the day numbers that divide by 7."""
    return sorted(n for n in (D(x).toordinal() for x in off) if n % 7)


def _count(n, shut):
    """Working days up to and including day number n."""
    return n - n // 7 - bisect_right(shut, n)


def add_days(d, n, off):
    """The day `n` working days after d. n may be below zero."""
    shut, at = _closed(off), d.toordinal()
    if n > 0:
        want, e = _count(at, shut) + n, at + n
        while (short := want - _count(e, shut)) > 0:
            e += short
    else:
        have, e = _count(at - 1, shut), at + n
        while (short := -n - (have - _count(e - 1, shut))) > 0:
            e -= short
    return date.fromordinal(e)


def length(a, b, off):
    """Working days from a to b, both counted. At least 1."""
    shut = _closed(off)
    return max(1, _count(b.toordinal(), shut) - _count(a.toordinal() - 1, shut))


def D(s):
    return date.fromisoformat(s)


OWN_PLAN = [(0, "Scope and budget approved", "Task", 15, []), (1, "Procurement", "Task", 25, []), (2, "Execution", "Task", 45, []), (3, "Inspection and acceptance", "Inspection", 15, [])]


def has_order(p):
    """Whether the project has a sales order. Without one its key is a word and an id, such as awaited:..."""
    return bool(p["ext"]) and ":" not in p["ext"]


# ------------------------------------------------------------------ the first plan
def make_plan(con, user, p):
    """Usual steps for each service line in the order, one after another from the order date to handover. Call inside tx()."""
    if con.execute("SELECT 1 FROM tasks WHERE project_id = ?", (p["id"],)).fetchone():
        raise Problem("This project already has a plan.")
    off = off_days(con)
    a, end = on_or_after(D(p["po_date"]), off), D(p["handover"])
    while not works(end, off) and end > a:
        end -= timedelta(days=1)
    end = max(a, end)
    days = length(a, end, off)
    lines = [r[0] for r in con.execute("SELECT line FROM order_lines WHERE project_id = ? GROUP BY line ORDER BY MIN(pos)", (p["id"],))] or [k for k in p["lines"].split(",") if k]
    own = p["kind"] == "Internal"                                 # the Company's own work: no customer to meet or hand over to
    first, end_name = ("Project start", "Project completion") if own else ("Kick-off with the customer", "Handover to the customer")
    usual = {k if k != "hq" else "": OWN_PLAN for k in lines} if own else {k: PLAN[k] for k in lines}
    lines = list(usual)
    rows = [(0, "", first, "Milestone", a, a, [], None)]
    for k in lines:
        whole, run, prev = sum(x[3] for x in usual[k]), 0, None
        for i, (stage, title, kind, part, checks) in enumerate(usual[k]):
            start = add_days(a, max(i, days * run // whole), off)
            run += part
            rows.append((stage, k, title, kind, start, add_days(a, max(i, days * run // whole - 1), off), checks, prev))
            prev = (k, title)
    rows.append((3, "", end_name, "Milestone", end, end, [] if own else ["Handover certificate signed"], None))
    ids = {}
    for pos, (stage, k, title, kind, start, finish, checks, _prev) in enumerate(sorted(rows, key=lambda x: x[0]), 1):
        ids[(k, title)] = con.execute(
            "INSERT INTO tasks (project_id, phase, title, line, kind, owner_id, start, finish, base_start, base_finish, status, checklist, pos, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,'Not Started',?,?,?)",
            (p["id"], PHASES[stage], title, k, kind, p["manager_id"], start.isoformat(), finish.isoformat(), start.isoformat(), finish.isoformat(), json.dumps([{"t": c, "ok": False} for c in checks]), pos * 10, now())).lastrowid
    last = ids[("", end_name)]
    con.executemany("INSERT INTO task_links VALUES (?,?)", [(ids[(r[1], r[2])], ids[r[7]]) for r in rows if r[7]] + [(last, ids[(k, usual[k][-1][1])]) for k in lines])
    log(con, user, "project", p["id"], "Plan created", f"{len(ids)} tasks")
    return len(ids)


def start_plan(con, user, pid):
    with tx(con):
        return make_plan(con, user, live(con, pid))


def live(con, pid, ended=False):
    p = one(con, "projects", pid, "project")
    if p["status"] == "Closed" or (p["status"] != "Live" and not ended):
        raise Problem(f"This project is {official(p['status']).lower()}, so it cannot be changed here.")
    return p


# ------------------------------------------------------------------ tasks
def tasks_of(con, pid):
    rows = [{**dict(r), "checklist": json.loads(r["checklist"]), "waits": []} for r in con.execute(
        "SELECT t.*, u.name who FROM tasks t LEFT JOIN users u ON u.id = t.owner_id WHERE t.project_id = ? ORDER BY t.pos, t.id", (pid,))]
    by = {t["id"]: t for t in rows}
    for a, b in con.execute("SELECT l.task_id, l.waits_for FROM task_links l JOIN tasks t ON t.id = l.task_id WHERE t.project_id = ?", (pid,)):
        by[a]["waits"].append(b)
    return rows


def _order(rows):
    """Tasks with everything they wait for first. Raises when tasks wait for each other in a ring."""
    by, state, out = {t["id"]: t for t in rows}, {}, []
    for t in rows:
        stack = [(t["id"], iter(t["waits"]))] if t["id"] not in state else []
        if stack:
            state[t["id"]] = 1
        while stack:
            tid, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                state[tid] = 2
                out.append(by[tid])
                stack.pop()
            elif state.get(nxt) == 1:
                raise Problem(f"“{by[tid]['title']}” and “{by[nxt]['title']}” cannot be predecessors of each other.")
            elif nxt not in state:
                state[nxt] = 1
                stack.append((nxt, iter(by[nxt]["waits"])))
    return out


def outlook(con, p, rows=None):
    """Expected dates, the critical path, and what moves the handover. Finished tasks stay where they were."""
    rows = tasks_of(con, p["id"]) if rows is None else rows
    if not rows:
        return {"finish": None, "late": 0, "why": "", "done": 0, "tasks": []}
    off = off_days(con)
    base = on_or_after(date.today(), off)
    seq, by = _order(rows), {}
    for t in seq:
        s, f = D(t["start"]), D(t["finish"])
        n = left = length(s, f, off)
        if t["status"] == "Done":                                   # finished: it stays where it was
            ef = D(t["done_at"]) if t["done_at"] else f
            es = min(s, ef)
        elif t["done_pct"] or t["status"] != "Not Started":         # begun: what is left starts today at the earliest
            left = max(1, -(-n * (100 - t["done_pct"]) // 100))
            es, ef = s, max(f, add_days(base, left - 1, off))
        else:                                                       # not begun: after what it waits for, and not in the past
            es = on_or_after(max([s, base] + [_next(by[w]["ef"], t, off) for w in t["waits"]]), off)
            ef = es if t["kind"] == "Milestone" else add_days(es, n - 1, off)
        by[t["id"]] = {"t": t, "es": es, "ef": ef, "n": n, "left": left, "slack": None}      # n: the days it was planned for, by which its share of the work is judged. left: the days it still needs
    end = max(x["ef"] for x in by.values())
    after = {}
    for t in seq:
        for w in t["waits"]:
            after.setdefault(w, []).append(t["id"])
    for t in reversed(seq):
        x = by[t["id"]]
        lf = min([_before(by[a]["ls"], by[a]["t"], off) for a in after.get(t["id"], [])] + [end])
        x["lf"] = lf
        x["ls"] = lf if t["kind"] == "Milestone" else add_days(lf, -(x["left"] - 1), off)
        x["slack"] = (length(x["ef"], lf, off) - 1) if lf > x["ef"] else 0
        x["critical"] = t["status"] != "Done" and lf <= x["ef"]
    agreed = D(p["handover"])
    todo = [x for x in by.values() if x["t"]["status"] != "Done"]
    finish = max((x["ef"] for x in todo), default=end)
    late = (finish - agreed).days if finish > agreed else 0
    why = ""
    if late:
        push = [x for x in todo if x["critical"] and x["ef"] > D(x["t"]["finish"])]
        first = min(push, key=lambda x: x["es"], default=None)
        why = first["t"]["title"] if first else ""
    weight = sum(x["n"] for x in by.values() if x["t"]["kind"] != "Milestone") or 1
    done = sum(x["n"] * (100 if x["t"]["status"] == "Done" else x["t"]["done_pct"]) for x in by.values() if x["t"]["kind"] != "Milestone") // weight
    return {"finish": finish, "late": late, "why": why, "done": done if todo else 100, "tasks": [by[t["id"]] for t in rows]}


def _next(d, t, off):
    """A milestone can fall on the day the work before it ends. Other work starts on the next working day."""
    return on_or_after(d, off) if t["kind"] == "Milestone" else add_days(d, 1, off)


def _before(d, t, off):
    return d if t["kind"] == "Milestone" else add_days(d, -1, off)


def _check(raw):
    out = []
    for x in str(raw or "").splitlines():
        s = text(x, "Checklist line", 120)
        if s:
            ok = s.lower().startswith("[x]")
            out.append({"t": s[3:].strip() if ok or s.startswith("[ ]") else s, "ok": ok})
    if len(out) > 40:
        raise Problem("A checklist can have at most 40 lines.")
    return out


def save_task(con, user, pid, f, tid=None):
    kind = choice(f.get("kind"), KINDS, "Kind")
    title, phase = text(f.get("title"), "Task", 160, need=True), text(f.get("phase"), "Stage", 60, need=True)
    line = choice(f.get("line") or "", ("", *LINES), "Service line")
    owner = staff(con, f.get("owner_id"), "Assigned to")["id"] if f.get("owner_id") else None
    start = day(f.get("start"), "Start")
    finish = start if kind == "Milestone" else day(f.get("finish"), "Finish", not_before=start)
    checks, note = _check(f.get("checklist")), text(f.get("note"), "Note", 2000)
    waits = sorted({as_id(x, "Predecessors") for x in f.getlist("waits")}) if hasattr(f, "getlist") else sorted(set(f.get("waits", [])))
    with tx(con):
        p = live(con, pid)
        inside = {r[0] for r in con.execute("SELECT id FROM tasks WHERE project_id = ?", (pid,))}
        if tid in waits or not set(waits) <= inside:
            raise Problem("Predecessors: choose other tasks of this project.")
        vals = (phase, title, line, kind, owner, text(f.get("team"), "Team", 80), start, finish, json.dumps(checks), note)
        if tid:
            t = one(con, "tasks", tid, "task")
            if t["project_id"] != pid:
                raise Problem("That task belongs to another project.")
            same_rev(t, f.get("rev"), "task")
            if t["status"] == "Done" and not all(c["ok"] for c in checks):
                raise Problem("This task is completed, so its checklist stays complete. Reopen the task first.")
            con.execute("UPDATE tasks SET phase=?, title=?, line=?, kind=?, owner_id=?, team=?, start=?, finish=?, checklist=?, note=?, rev=rev+1 WHERE id=?", (*vals, tid))
            con.execute("DELETE FROM task_links WHERE task_id = ?", (tid,))
        else:
            pos = con.execute("SELECT COALESCE(MAX(pos), 0) + 10 FROM tasks WHERE project_id = ?", (pid,)).fetchone()[0]
            t = None
            tid = con.execute("INSERT INTO tasks (phase, title, line, kind, owner_id, team, start, finish, checklist, note, project_id, base_start, base_finish, status, pos, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'Not Started',?,?)",
                              (*vals, pid, start, finish, pos, now())).lastrowid
        con.executemany("INSERT INTO task_links VALUES (?,?)", [(tid, w) for w in waits])
        rows = tasks_of(con, pid)
        _order(rows)
        moved = 0
        if f.get("push") == "yes":
            moved = _push(con, user, rows, tid)
        what = "Added" if not t else "Changed"
        bits = [] if not t or (t["start"], t["finish"]) == (start, finish) else [f"{show_date(t['start'])} to {show_date(t['finish'])} is now {show_date(start)} to {show_date(finish)}"]
        if moved:
            bits.append(f"{moved} later task{'s' if moved > 1 else ''} revised with it")
        log(con, user, "task", tid, what, "; ".join(bits))
        if not t or bits:
            log(con, user, "project", p["id"], f"Task {what.lower()}", f"{title}. {'; '.join(bits)}".strip())
    return tid, moved


def _push(con, user, rows, tid):
    """Moves what waits for this task, keeping each one's length. Nothing is pulled earlier."""
    off, n, late = off_days(con), 0, {tid}
    by = {t["id"]: t for t in rows}
    for t in _order(rows):
        if t["status"] == "Done" or not late & set(t["waits"]):
            continue
        need = max(_next(D(by[w]["finish"]), t, off) for w in t["waits"])
        s = D(t["start"])
        if need > s:
            size = length(s, D(t["finish"]), off)
            t["start"] = need.isoformat()
            t["finish"] = need.isoformat() if t["kind"] == "Milestone" else add_days(need, size - 1, off).isoformat()
            con.execute("UPDATE tasks SET start = ?, finish = ?, rev = rev + 1 WHERE id = ?", (t["start"], t["finish"], t["id"]))
            log(con, user, "task", t["id"], "Moved", f"Now {show_date(t['start'])} to {show_date(t['finish'])}, as “{by[tid]['title']}” was rescheduled")
            late.add(t["id"])
            n += 1
    return n


def may_update(user, t):
    return can(user, "plan.edit") or t["owner_id"] == user["id"]


def update_task(con, user, tid, f):
    """Progress, from the person doing the work."""
    st = choice(f.get("status"), STATUSES, "Status")
    pct = int(to_dec(number(f.get("done_pct"), "Completion %", high=D100, places=0)))
    held = text(f.get("held"), "Reason for hold", 300, need=st == "Held Up")
    ticks = set(f.getlist("ok")) if hasattr(f, "getlist") else set(f.get("ok", []))
    with tx(con):
        t = one(con, "tasks", tid, "task")
        same_rev(t, f.get("rev"), "task")
        if not may_update(user, t):
            raise Problem("Only the person doing this task or the project manager can update it.")
        live(con, t["project_id"])
        checks = [{**c, "ok": str(i) in ticks} for i, c in enumerate(json.loads(t["checklist"]))]
        if st == "Done":
            left = [c["t"] for c in checks if not c["ok"]]
            if left:
                raise Problem(f"The checklist is not finished: {left[0]}{f' and {len(left) - 1} more' if len(left) > 1 else ''}.")
            open_ = con.execute("SELECT t.title FROM task_links l JOIN tasks t ON t.id = l.waits_for WHERE l.task_id = ? AND t.status <> 'Done'", (tid,)).fetchone()
            if open_ and f.get("anyway") != "yes":
                raise Problem(f"This task depends on “{open_[0]}”, which is not completed. Complete that first, or select “Completed ahead of predecessor”.")
            pct = 100
        elif st == "Not Started":
            pct = 0
        elif pct == 100:
            raise Problem("At 100%, choose Completed.")
        con.execute("UPDATE tasks SET status = ?, done_pct = ?, held = ?, checklist = ?, done_at = ?, rev = rev + 1 WHERE id = ?",
                    (st, pct, held if st == "Held Up" else "", json.dumps(checks), (t["done_at"] or today()) if st == "Done" else "", tid))
        log(con, user, "task", tid, st, f"{pct}%" + (f". {held}" if st == "Held Up" else ""))
    return st


def remove_task(con, user, tid, rev):
    with tx(con):
        t = one(con, "tasks", tid, "task")
        same_rev(t, rev, "task")
        live(con, t["project_id"])
        if t["status"] != "Not Started" or t["done_pct"]:
            raise Problem("Work has started on this task, so it stays in the plan.")
        if con.execute("SELECT 1 FROM notes WHERE kind = 'task' AND ref_id = ?", (tid,)).fetchone() or con.execute("SELECT 1 FROM files WHERE kind = 'task' AND ref_id = ?", (tid,)).fetchone():
            raise Problem("This task has comments or files, so it stays in the plan.")
        con.execute("DELETE FROM task_links WHERE task_id = ? OR waits_for = ?", (tid, tid))
        con.execute("DELETE FROM tasks WHERE id = ?", (tid,))
        log(con, user, "project", t["project_id"], "Task removed", t["title"])
    return t["project_id"]


def set_baseline(con, user, pid, reason):
    reason = text(reason, "Reason", 300, need=True)
    with tx(con):
        live(con, pid)
        con.execute("UPDATE tasks SET base_start = start, base_finish = finish WHERE project_id = ?", (pid,))
        log(con, user, "project", pid, "Agreed dates reset", reason)


# ------------------------------------------------------------------ what was ordered, done and billed
def done_by_line(con, pid, upto="9999"):
    """{order line: quantity done} up to a day: what our people measured, or what the work order of a subcontractor was measured for, whichever is more.
    It is not the sum, because both often measure the same work, and two work orders can be two parts of one line."""
    own, subs = {}, {}
    for r in con.execute("SELECT order_line_id k, qty FROM measures WHERE project_id = ? AND day <= ?", (pid, upto)):
        own[r["k"]] = own.get(r["k"], D0) + to_dec(r["qty"])
    for r in con.execute("SELECT l.order_line_id k, l.po_id, g.qty FROM grn_lines g JOIN grns h ON h.id = g.grn_id JOIN po_lines l ON l.id = g.po_line_id JOIN pos o ON o.id = l.po_id JOIN order_lines x ON x.id = l.order_line_id AND x.unit = l.unit "
                         "WHERE o.project_id = ? AND o.kind = 'Work' AND h.day <= ?", (pid, upto)):
        subs[(r["k"], r["po_id"])] = subs.get((r["k"], r["po_id"]), D0) + to_dec(r["qty"])
    for (k, _po), q in subs.items():
        own[k] = max(own.get(k, D0), q)
    return own


def order_lines(con, pid):
    """Each ordered line with what is measured and billed so far."""
    done = done_by_line(con, pid)
    billed = {r[0]: r[1] for r in _sum(con, "SELECT l.order_line_id, CASE v.kind WHEN 'Credit Note' THEN '-' || l.qty ELSE l.qty END FROM invoice_lines l JOIN invoices v ON v.id = l.invoice_id "
                                            "WHERE v.project_id = ? AND v.status = 'Issued' AND l.order_line_id IS NOT NULL", pid)}
    out = []
    for r in con.execute("SELECT o.*, c.number change_no FROM order_lines o LEFT JOIN changes c ON c.id = o.change_id WHERE o.project_id = ? ORDER BY o.pos, o.id", (pid,)):
        q, d, b = to_dec(r["qty"]), done.get(r["id"], D0), billed.get(r["id"], D0)
        out.append({**dict(r), "qty_d": q, "done": d, "billed": b, "pct": int(min(D100, d * 100 / q)) if q else 0, "value": worth(r, q)})
    return out


def _sum(con, sql, *a):
    t = {}
    for k, q in con.execute(sql, a):
        t[k] = t.get(k, D0) + to_dec(q)
    return t.items()


def worth(o, qty):
    """Selling value of a quantity, in paise, after the quotation's discount."""
    return paise(to_dec(qty) * to_dec(o["rate"]) * (D100 - to_dec(o["disc_pct"])) / D100)


def measure(con, user, pid, f):
    """Work measured at site. A wrong figure is put right with a second one, so nothing is lost."""
    d = day(f.get("day"), "Day")
    if d > today():
        raise Problem("Day cannot be in the future.")
    ids, qtys, places = (f.getlist(k) for k in ("order_line_id", "qty", "place"))
    if not len(ids) == len(qtys) == len(places):                      # or a quantity would go to the item beside it
        raise Problem("The rows could not be read. Reload the page and try again.")
    n = 0
    with tx(con):
        p = live(con, pid)
        if d < p["po_date"]:
            raise Problem(f"Day cannot be before the order date, {show_date(p['po_date'])}.")
        lines = {o["id"]: o for o in order_lines(con, pid)}
        own = dict(_sum(con, "SELECT order_line_id, qty FROM measures WHERE project_id = ?", pid))      # what a work order was measured for is corrected on that measurement
        for oid, q, pl in zip(ids, qtys, places, strict=True):
            if not str(q).strip():
                continue
            o = lines.get(as_id(oid, "Item"))
            if not o:
                raise Problem("That item is not part of this order.")
            v = to_dec(number(q, f"Item {o['no']}", low=-own.get(o["id"], D0), high=to_dec("10000000")))
            if not v:
                continue
            if v < 0 and o["done"] + v < o["billed"]:
                raise Problem(f"Item {o['no']}: {o['billed']:f} is already billed, so the measurement cannot be reduced to {o['done'] + v:f}. Issue a credit note for the excess billed first.")
            if o["done"] + v > o["qty_d"]:
                raise Problem(f"Item {o['no']}: {o['qty_d']:f} ordered and {o['done']:f} already measured. For additional quantity, record a variation order first.")
            o["done"] += v
            con.execute("INSERT INTO measures (project_id, order_line_id, day, qty, place, user_id, created_at) VALUES (?,?,?,?,?,?,?)", (pid, o["id"], d, f"{v:f}", text(pl, "Place", 120), user["id"], now()))
            n += 1
        if not n:
            raise Problem("Enter a quantity against at least one item.")
        log(con, user, "project", pid, "Measured", f"{n} item{'s' if n > 1 else ''} on {show_date(d)}")
    return n


# ------------------------------------------------------------------ variation order
CHANGE_STEPS = {"Draft": ["Waiting For Approval", "Dropped"], "Waiting For Approval": ["Approved", "Draft"], "Approved": ["With Customer", "Draft"], "With Customer": ["Accepted", "Refused", "Draft"], "Accepted": [], "Refused": [], "Dropped": []}


def _price(con, lines):
    t = pricing.total([{**x, "kind": "item"} for x in lines], "0", "INTRA", get_setting(con, "limits")["min_margin"])
    return paise(to_dec(t["taxable"])), paise(to_dec(t["cost"])), t


def change_lines(con, rows):
    raw, last = [], None
    for r in rows:
        if not str(r.get("descr") or "").strip() and not str(r.get("rate") or "").strip():
            continue
        if r.get("line") != last:
            raw.append({"kind": "section", "line": r.get("line"), "descr": LINES.get(r.get("line"), "")})
            last = r.get("line")
        raw.append({"kind": "item", **{k: r.get(k) for k in ("descr", "unit", "qty", "cost", "rate", "gst_pct", "hsn")}})
    out = [{k: x[k] for k in ("line", "descr", "hsn", "unit", "qty", "cost", "rate", "gst_pct")} for x in clean_lines(con, raw) if x["kind"] == "item"]
    if not out:
        raise Problem("Add at least one item.")
    for i, x in enumerate(out, 1):
        if not to_dec(x["qty"]) or not to_dec(x["rate"]) or not x["unit"]:
            raise Problem(f"Item {i} needs a quantity, a unit and a rate.")
    return out


def save_change(con, user, pid, f, rows, cid=None):
    title, reason = text(f.get("title"), "Description of variation", 160, need=True), text(f.get("reason"), "Reason and requested by", 600, need=True)
    days = int(to_dec(number(f.get("days"), "Extension of time", high=to_dec(730), places=0)))
    lines = change_lines(con, rows)
    value, cost, _ = _price(con, lines)
    if max(value, cost) >= pricing.MOST:
        raise Problem("The total is ₹1,000 crore or more. Check the quantities and rates.")
    with tx(con):
        p = live(con, pid)
        if p["kind"] != "Order":
            raise Problem("A variation order changes a sales order, and this project has none.")
        if cid:
            c = one(con, "changes", cid, "variation order")
            same_rev(c, f.get("rev"), "variation order")
            if c["project_id"] != p["id"]:
                raise Problem("That variation order is on another project.")
            if c["status"] != "Draft":
                raise Problem("Only a draft can be changed.")
            con.execute("UPDATE changes SET title=?, reason=?, days=?, lines=?, value=?, cost=?, rev=rev+1 WHERE id=?", (title, reason, days, json.dumps(lines), value, cost, cid))
            log(con, user, "change", cid, "Saved")
        else:
            cid = con.execute("INSERT INTO changes (number, project_id, title, reason, days, status, lines, value, cost, owner_id, status_at, created_at) VALUES (?,?,?,?,?,'Draft',?,?,?,?,?,?)",
                              (next_number(con, "change", today()), p["id"], title, reason, days, json.dumps(lines), value, cost, user["id"], now(), now())).lastrowid
            log(con, user, "change", cid, "Started")
    return cid


def made_by(con, user, kind, rid, *actions):
    q = ",".join("?" * len(actions))
    return con.execute(f"SELECT 1 FROM history WHERE kind = ? AND ref_id = ? AND user_id = ? AND action IN ({q})", (kind, rid, user["id"], *actions)).fetchone() is not None  # noqa: S608 - only question marks are joined


def move_change(con, user, cid, f):
    to = f.get("to")
    with tx(con):
        c = one(con, "changes", cid, "variation order")
        same_rev(c, f.get("rev"), "variation order")
        p = live(con, c["project_id"])
        if to not in CHANGE_STEPS[c["status"]]:
            raise Problem(f"A variation order that is {official(c['status']).lower()} cannot become {official(to).lower()}.")
        note, sets = "", {}
        if to == "Waiting For Approval":
            sets["submitted_by"] = user["id"]
        elif c["status"] == "Waiting For Approval":
            if to == "Approved" or not made_by(con, user, "change", cid, "Started", "Saved", "Waiting For Approval"):
                if not can(user, "changes.approve"):
                    raise Problem("Your role is not authorised to decide on variation orders.")
            if to == "Approved":
                if made_by(con, user, "change", cid, "Started", "Saved", "Waiting For Approval"):
                    raise Problem("You prepared this, so a second person must approve it.")
                sets["approved_by"] = user["id"]
            else:
                note = text(f.get("reason"), "Correction required", 300, need=user["id"] != c["submitted_by"])
        elif to == "Draft":
            note = text(f.get("reason"), "Reason for return", 300, need=True)
        elif to == "Accepted":
            ref = text(f.get("customer_ref"), "Customer's written approval (email date, letter or order number)", 160, need=True)
            sets["customer_ref"], note = ref, ref
            _accept(con, user, p, c)
        elif to in ("Refused", "Dropped"):
            note = text(f.get("reason"), "Reason", 300, need=True)
        cols = "".join(f", {k} = ?" for k in sets)
        con.execute(f"UPDATE changes SET status = ?, status_at = ?, rev = rev + 1{cols} WHERE id = ?", (to, now(), *sets.values(), cid))  # noqa: S608 - fixed column names
        log(con, user, "change", cid, to, note)
    return to


def _accept(con, user, p, c):
    pos = con.execute("SELECT COALESCE(MAX(pos), 0) FROM order_lines WHERE project_id = ?", (p["id"],)).fetchone()[0]
    short = "X" + c["number"].rsplit("/", 1)[-1].lstrip("0")
    for i, x in enumerate(json.loads(c["lines"]) if not p["ext"] else [], 1):      # a sales order was amended already, and its lines and value are copied from it
        con.execute("INSERT INTO order_lines (project_id, change_id, pos, line, part, no, descr, hsn, unit, qty, rate, cost, gst_pct) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (p["id"], c["id"], pos + i, x["line"], f"Variation order: {c['title']}", f"{short}.{i:02d}", x["descr"], x["hsn"], x["unit"], x["qty"], x["rate"], x["cost"], x["gst_pct"]))
    handover = (D(p["handover"]) + timedelta(days=c["days"])).isoformat()
    con.execute("UPDATE projects SET extra_value = extra_value + ?, extra_budget = extra_budget + ?, handover = ?, rev = rev + 1 WHERE id = ?", (0 if p["ext"] else c["value"], 0 if p["ext"] else c["cost"], handover, p["id"]))
    log(con, user, "project", p["id"], "Variation order accepted", f"{c['number']}, {c['title']}" + (f". Handover is now {show_date(handover)}" if c["days"] else ""))


# ------------------------------------------------------------------ site diary and snags
def save_day(con, user, pid, f):
    d = day(f.get("day"), "Day")
    if d > today():
        raise Problem("Day cannot be in the future.")
    held_by = choice(f.get("held_by") or "", ("", *HELD_BY), "Cause of delay")
    vals = (int(to_dec(number(f.get("people"), "People at site", high=to_dec(5000), places=0))), text(f.get("weather"), "Weather", 60), text(f.get("work"), "Work completed", 3000, need=True), held_by,
            text(f.get("held"), "Details of delay", 600, need=bool(held_by)), number(f.get("days_lost"), "Days lost", high=to_dec(30), places=1))
    with tx(con):
        p = live(con, pid)
        if d < p["po_date"]:
            raise Problem(f"Day cannot be before the order date, {show_date(p['po_date'])}.")
        sid = con.execute("INSERT INTO site_days (project_id, day, people, weather, work, held_by, held, days_lost, user_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)", (pid, d, *vals, user["id"], now())).lastrowid
        log(con, user, "project", pid, "Daily site reports", show_date(d))
    return sid


def add_snag(con, user, pid, f):
    title, place, line = text(f.get("title"), "Description of snag", 300, need=True), text(f.get("place"), "Where", 120), choice(f.get("line"), LINES, "Service line")
    owner, due = staff(con, f.get("owner_id"), "Assigned to"), day(f.get("due"), "Target date", not_before=today())
    with tx(con):
        live(con, pid, ended=True)
        sid = con.execute("INSERT INTO snags (project_id, title, place, line, owner_id, due, status, raised_by, created_at) VALUES (?,?,?,?,?,?,'Open',?,?)", (pid, title, place, line, owner["id"], due, user["id"], now())).lastrowid
        log(con, user, "snag", sid, "Raised", title)
    return sid


def move_snag(con, user, sid, f):
    to = f.get("to")
    with tx(con):
        s = one(con, "snags", sid, "snag")
        same_rev(s, f.get("rev"), "snag")
        live(con, s["project_id"], ended=True)
        if to == "Give" and s["status"] != "Closed":
            who, due = staff(con, f.get("owner_id"), "Assigned to"), day(f.get("due"), "Target date", not_before=today())
            con.execute("UPDATE snags SET owner_id = ?, due = ?, rev = rev + 1 WHERE id = ?", (who["id"], due, sid))
            log(con, user, "snag", sid, "Reassigned", f"To {who['name']}, by {show_date(due)}")
            return s["project_id"]
        if to not in {"Open": ["Fixed"], "Fixed": ["Closed", "Open"], "Closed": ["Open"]}[s["status"]]:
            raise Problem(f"A snag that is {official(s['status']).lower()} cannot become {official(to).lower()}.")
        if to == "Closed" and s["fixed_by"] == user["id"]:
            raise Problem("You marked this as rectified, so a second person must verify and close it.")
        con.execute("UPDATE snags SET status = ?, fixed_by = ?, rev = rev + 1 WHERE id = ?", (to, user["id"] if to == "Fixed" else s["fixed_by"], sid))
        log(con, user, "snag", sid, to, text(f.get("reason"), "Note", 300))
    return s["project_id"]


# ------------------------------------------------------------------ ending a project
def before_handover(con, p):
    out = ["The sales order is not linked"] if p["kind"] == "Awaited" else []
    n = con.execute("SELECT COUNT(*) FROM tasks WHERE project_id = ? AND status <> 'Done'", (p["id"],)).fetchone()[0]
    if n:
        out.append(f"{n} task{'s are' if n > 1 else ' is'} not completed")
    n = con.execute("SELECT COUNT(*) FROM snags WHERE project_id = ? AND status <> 'Closed'", (p["id"],)).fetchone()[0]
    if n:
        out.append(f"{n} snag{'s are' if n > 1 else ' is'} not closed")
    n = con.execute("SELECT COUNT(*) FROM changes WHERE project_id = ? AND status IN ('Draft', 'Waiting For Approval', 'Approved', 'With Customer')", (p["id"],)).fetchone()[0]
    if n:
        out.append(f"{n} variation order record{'s are' if n > 1 else ' is'} pending decision")
    return out


def before_close(con, p):
    from . import books
    out = []
    left = [o["no"] for o in order_lines(con, p["id"]) if o["done"] > o["billed"]]
    if left:
        out.append(f"{len(left)} item{'s have' if len(left) > 1 else ' has'} work that is not billed")
    v = con.execute("SELECT COALESCE(SUM(l.amount), 0) FROM entry_lines l WHERE l.project_id = ? AND l.account IN (?, ?)", (p["id"], books.CUSTOMERS, books.RETENTION)).fetchone()[0]
    if v:
        out.append(f"{inr(abs(v))} is {'still to be received' if v > 0 else 'received in excess of bills'}")
    v = con.execute("SELECT COALESCE(SUM(l.amount), 0) FROM entry_lines l WHERE l.project_id = ? AND l.account = ?", (p["id"], books.CUST_ADVANCE)).fetchone()[0]
    if v:
        out.append(f"{inr(abs(v))} of the customer's advance is unadjusted. Adjust it against a bill, or refund it from the Financials page")
    n = con.execute("SELECT COUNT(*) FROM pos WHERE project_id = ? AND status IN ('Draft', 'Waiting For Approval', 'Approved', 'Sent', 'Part Received')", (p["id"],)).fetchone()[0]
    if n:
        out.append(f"{n} purchase order{'s are' if n > 1 else ' is'} still open")
    n = con.execute("SELECT COUNT(*) FROM pos o WHERE project_id = ? AND status = 'Received' AND taxable > 0 AND NOT EXISTS (SELECT 1 FROM vbills WHERE po_id = o.id AND status <> 'Cancelled')", (p["id"],)).fetchone()[0]
    if n:
        out.append(f"{n} purchase order{'s are' if n > 1 else ' is'} received and not billed by the vendor. Enter the bill, or close the order if there will be none")
    n = con.execute("SELECT COUNT(*) FROM vbills WHERE project_id = ? AND status = 'Waiting For Approval'", (p["id"],)).fetchone()[0]
    if n:
        out.append(f"{n} vendor bill{'s are' if n > 1 else ' is'} pending approval")
    n = con.execute("SELECT COUNT(*) FROM expenses WHERE project_id = ? AND status = 'Waiting For Approval'", (p["id"],)).fetchone()[0]
    if n:
        out.append(f"{n} site expense{'s are' if n > 1 else ' is'} pending approval")
    return out


def end_project(con, user, pid, f):
    to = f.get("to")
    with tx(con):
        p = one(con, "projects", pid, "project")
        same_rev(p, f.get("rev"), "project")
        ways = {("Live", "Closed"), ("Closed", "Live")} if p["kind"] == "Internal" else {("Live", "Handed Over"), ("Handed Over", "Closed"), ("Handed Over", "Live"), ("Closed", "Handed Over")}
        if p["kind"] != "Order":                                  # the order of the others is what is cancelled
            ways |= {("Live", "Cancelled"), ("Cancelled", "Live")}
        if (p["status"], to) not in ways:
            raise Problem(f"A project that is {official(p['status']).lower()} cannot become {official(to).lower()}.")
        why = ""
        if to == "Closed" or (p["status"], to) == ("Live", "Handed Over"):
            stop = before_handover(con, p) + (before_close(con, p) if to == "Closed" else [])
            if stop:
                raise Problem("Not yet. " + ". ".join(stop) + ".")
            why = text(f.get("reason"), "Certificate or note", 300, need=to == "Handed Over")
            if to == "Handed Over" and p["kind"] == "Order" and not con.execute("SELECT 1 FROM papers WHERE project_id = ? AND kind = 'Handover'", (pid,)).fetchone():
                why = f"Without a handover record. {why}"
        else:
            stop = before_close(con, p) if to == "Cancelled" else []
            if stop:
                raise Problem("Not yet. " + ". ".join(stop) + ".")
            why = text(f.get("reason"), "Reason", 300, need=True)
        con.execute("UPDATE projects SET status = ?, rev = rev + 1 WHERE id = ?", (to, pid))
        log(con, user, "project", pid, to if to != "Live" else "Reopened", why)
    return to


def billed_work(con, pid=None):
    """{project: value billed of its work, in paise}. A credit note for the rate alone (no quantity) leaves nothing to bill again, as in bill.done_and_billed."""
    return dict(con.execute("SELECT v.project_id, SUM(CASE v.kind WHEN 'Credit Note' THEN -l.amount ELSE l.amount END) FROM invoice_lines l JOIN invoices v ON v.id = l.invoice_id "
                            "WHERE v.status = 'Issued' AND NOT (v.kind = 'Credit Note' AND CAST(l.qty AS REAL) = 0) AND (? IS NULL OR v.project_id = ?) GROUP BY v.project_id", (pid, pid)).fetchall())


def money_of(con, p):
    """Order, cost and forecast of one project, in paise."""
    from . import books, buy
    order, budget = p["value"] + p["extra_value"], p["budget"] + p["extra_budget"]
    lines = order_lines(con, p["id"])
    done = sum(worth(o, o["done"]) for o in lines)
    billed = con.execute("SELECT COALESCE(SUM(CASE kind WHEN 'Credit Note' THEN -taxable ELSE taxable END), 0) FROM invoices WHERE project_id = ? AND status = 'Issued'", (p["id"],)).fetchone()[0]
    spent, _ = books.project_money(con, p["id"], assets=p["kind"] == "Internal")
    to_come = buy.still_to_bill(con, p["id"])
    done_cost = sum(paise(min(o["done"], o["qty_d"]) * to_dec(o["cost"])) for o in lines)
    likely = max(budget, spent + to_come)
    due = con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE project_id = ? AND account IN (?, ?)", (p["id"], books.CUSTOMERS, books.RETENTION)).fetchone()[0]
    return {"order": order, "extra": p["extra_value"], "budget": budget, "done": done, "billed": billed, "to_bill": max(0, done - billed_work(con, p["id"]).get(p["id"], 0)), "spent": spent, "to_come": to_come, "likely": likely, "over": max(0, spent + to_come - budget),
            "margin": pricing.margin_pct(likely, order), "due": due, "done_cost": done_cost, "pct": min(100, done * 100 // order) if order else 0}


def line_weights(con, pid):
    """How the order divides between service lines, for amounts that belong to the whole project."""
    t = {}
    for o in con.execute("SELECT * FROM order_lines WHERE project_id = ? ORDER BY pos", (pid,)):
        t[o["line"]] = t.get(o["line"], 0) + worth(o, o["qty"])
    return t or {k: 1 for k in one(con, "projects", pid, "project")["lines"].split(",") if k in LINES}


# ------------------------------------------------------------------ comments
def comment(con, user, kind, rid, f, right="home"):
    body = text(f.get("text"), "Comment", 2000, need=True)
    who = staff(con, f.get("for_id"), "For") if f.get("for_id") else None
    if who and not can(who, right):
        raise Problem(f"{who['name']} cannot open this page. Select a user with access.")
    to = who["id"] if who else None
    with tx(con):
        con.execute("INSERT INTO notes (kind, ref_id, at, user_id, text, for_id) VALUES (?,?,?,?,?,?)", (kind, rid, now(), user["id"], body, to))


def close_comment(con, user, nid):
    with tx(con):
        n = one(con, "notes", nid, "comment")
        if user["id"] not in (n["for_id"], n["user_id"]):
            raise Problem("Only the assignee or the author can mark it as completed.")
        con.execute("UPDATE notes SET closed_at = ? WHERE id = ? AND closed_at = ''", (now(), nid))
    return n


