"""What happens at site: the status of each order line, tests, attendance, the Excel site sheet, and the records that begin and end a project.

  * One order line has up to seven quantities: ordered, on PO, delivered, installed, tested, commissioned, billed. Each comes from its own record and none is typed twice.
  * Which steps apply is kept for each line. A step cannot pass the one before it, unless a person says why.
  * People at site are counted in days. Their cost is a management figure for the project and is never posted, because wages and salaries are in the books already."""
import json
import secrets
from decimal import Decimal

from . import plan, stores
from .access import can
from .db import Problem, log, now, today, tx
from .presale import done, num, pass_by, propose
from .rules.calc import to_dec
from .rules.pricing import paise
from .sales import as_id, choice, day, one, same_rev, show_date, staff, text

D0 = Decimal(0)
STEPS = ("Delivered", "Installed", "Tested", "Commissioned")
USUAL = {"re": STEPS, "it": STEPS, "in": ("Delivered", "Installed"), "co": ("Installed",)}
PARTS = ("1", "0.5", "0")
SHEET = "apex-site-sheet"


# ------------------------------------------------------------------ line status
def steps_of(r, kept):
    """The steps of one order line: as set by a person, else as its service line usually needs. A service has nothing to deliver."""
    k = kept.get(r["id"])
    if k:
        return tuple(s for s in STEPS if s in k["steps"].split(","))
    return tuple(s for s in USUAL.get(r["line"], STEPS[:2]) if s != "Delivered") if str(r["hsn"]).startswith("99") else USUAL.get(r["line"], STEPS[:2])


def _by(con, sql, *a):
    out = {}
    for k, q in con.execute(sql, a):
        if k is not None:
            out[k] = out.get(k, D0) + to_dec(q)
    return out


def _challans(con, pid):
    """{order line: quantity on delivery challans that were issued}"""
    from .process import docs
    p, out = one(con, "projects", pid, "project"), {}
    ids = {r["ext"]: r["id"] for r in con.execute("SELECT id, ext FROM order_lines WHERE project_id = ?", (pid,))}
    for d in docs(con, "dcs") if p["ext"] else ():
        if d.get("so_id") == p["ext"] and d.get("status") not in ("Draft", "Cancelled", None):
            for x in d.get("items") or []:
                if x.get("so_line") in ids:
                    out[ids[x["so_line"]]] = out.get(ids[x["so_line"]], D0) + to_dec(x.get("qty") or 0)
    return out


def status(con, pid):
    """One row for each order line: {line fields, steps, on_po, Delivered, Installed, Tested, Commissioned, billed, next, pct}"""
    kept = {r["order_line_id"]: r for r in con.execute("SELECT s.* FROM line_steps s JOIN order_lines o ON o.id = s.order_line_id WHERE o.project_id = ?", (pid,))}
    on_po = _by(con, "SELECT COALESCE(l.order_line_id, (SELECT n.order_line_id FROM needs n WHERE n.id = l.need_id)), l.qty FROM po_lines l JOIN pos p ON p.id = l.po_id WHERE p.project_id = ? AND p.kind = 'Purchase' AND p.status NOT IN ('Draft', 'Cancelled')", pid)
    came = _by(con, "SELECT COALESCE(l.order_line_id, (SELECT n.order_line_id FROM needs n WHERE n.id = l.need_id)), g.qty FROM grn_lines g JOIN po_lines l ON l.id = g.po_line_id JOIN pos p ON p.id = l.po_id WHERE p.project_id = ? AND p.kind = 'Purchase'", pid)
    for k, q in _by(con, "SELECT COALESCE(l.order_line_id, (SELECT n.order_line_id FROM needs n WHERE n.id = l.need_id)), '-' || m.qty FROM stock_moves m JOIN po_lines l ON l.id = m.po_line_id WHERE m.project_id = ? AND m.kind IN ('Returned', 'Moved')", pid).items():
        came[k] = came.get(k, D0) + q
    for k, q in stores.to_site(con, pid).items():
        came[k] = came.get(k, D0) + q
    sent = _challans(con, pid)                                     # only where neither a PO nor a store explains the delivery, so that nothing is counted twice
    tests = {s: _by(con, "SELECT order_line_id, qty FROM tests WHERE project_id = ? AND step = ?", pid, s) for s in STEPS[2:]}
    out = []                                                       # what is installed was delivered, also when nobody recorded the receipt
    for r in plan.order_lines(con, pid):
        if not r["qty_d"]:
            continue
        x = {**r, "steps": steps_of(r, kept), "on_po": on_po.get(r["id"], D0), "Delivered": max(came.get(r["id"], D0), sent.get(r["id"], D0), r["done"]), "Installed": r["done"], "place": kept[r["id"]]["place"] if r["id"] in kept else "", "package": (kept[r["id"]]["package"] if r["id"] in kept else "") or r["part"],
             **{s: tests[s].get(r["id"], D0) for s in STEPS[2:]}}
        x["next"] = next((s for s in x["steps"] if x[s] < r["qty_d"]), "Bill" if r["billed"] < r["qty_d"] else "")
        x["pct_steps"] = int(sum(min(x[s] / r["qty_d"], 1) for s in x["steps"]) * 100 / len(x["steps"])) if x["steps"] else 100
        x["by_step"] = {s: {"q": x[s], "pct": int(min(x[s] * 100 / r["qty_d"], 100))} if s in x["steps"] else None for s in STEPS}
        out.append(x)
    return out


def totals(rows):
    """{step: percent of the order's value that has passed it}, over the lines that need the step."""
    out = {}
    for s in STEPS:
        v = [(r["value"], min(r[s] / r["qty_d"], 1)) for r in rows if s in r["steps"]]
        t = sum(a for a, _ in v)
        out[s] = int(sum(a * float(b) for a, b in v) * 100 / t) if t else None
    return out


def save_steps(con, user, pid, f, rows):
    """rows: [{id, steps: [..], place, package}]"""
    with tx(con):
        plan.live(con, pid, ended=True)
        have = {r["id"] for r in con.execute("SELECT id FROM order_lines WHERE project_id = ?", (pid,))}
        for r in rows:
            if r["id"] not in have:
                raise Problem("That item is not part of this order.")
            s = ",".join(x for x in STEPS if x in r["steps"])
            if not s:
                raise Problem("Each line needs at least one step.")
            con.execute("INSERT INTO line_steps (order_line_id, steps, place, package) VALUES (?,?,?,?) ON CONFLICT(order_line_id) DO UPDATE SET steps = excluded.steps, place = excluded.place, package = excluded.package",
                        (r["id"], s, text(r.get("place"), "Location", 120), text(r.get("package"), "Package", 60)))
        log(con, user, "project", pid, "Steps of the order lines changed", f"{len(rows)} lines")


def test(con, user, pid, f, rows):
    """Tested or commissioned quantities. rows: [(order line id, quantity)]. Entered at site, with the day and the report."""
    step, d = choice(f.get("step"), STEPS[2:], "Step"), day(f.get("day"), "Day")
    if d > today():
        raise Problem("Day cannot be in the future.")
    report, note, why = text(f.get("report"), "Test report", 120), text(f.get("note"), "Note", 300), text(f.get("reason"), "Reason", 300)
    n, last = 0, None
    with tx(con):
        plan.live(con, pid, ended=True)
        have = {r["id"]: r for r in status(con, pid)}
        for oid, q in rows:
            if not str(q).strip():
                continue
            r = have.get(oid)
            if not r:
                raise Problem("That item is not part of this order.")
            if step not in r["steps"]:
                raise Problem(f"Item {r['no']}: {step.lower()} is not a step of this line.")
            v = num(q, f"Item {r['no']}", places=3) if not str(q).strip().startswith("-") else -num(str(q).strip()[1:], f"Item {r['no']}", places=3)
            if not v:
                continue
            if r[step] + v < 0:
                raise Problem(f"Item {r['no']}: only {r[step]:f} is entered as {step.lower()}.")
            if v < 0 and not note:
                raise Problem("Note: enter why the quantity is taken back.")
            if r[step] + v > r["qty_d"]:
                raise Problem(f"Item {r['no']}: {r['qty_d']:f} ordered and {r[step]:f} already {step.lower()}.")
            before = next((s for s in reversed(r["steps"][:r["steps"].index(step)])), None)
            if v > 0 and before and r[step] + v > r[before]:
                if not why:
                    raise Problem(f"Item {r['no']}: {r[before]:f} is {before.lower()}, so {r[step] + v:f} cannot be {step.lower()}. Enter the reason if it is right.")
                pass_by(con, user, 5, f"Item {r['no']} {step.lower()} beyond what is {before.lower()}", f"/projects/{pid}/lines", why)
            last = con.execute("INSERT INTO tests (project_id, order_line_id, step, day, qty, report, note, user_id, at) VALUES (?,?,?,?,?,?,?,?,?)", (pid, oid, step, d, f"{v:f}", report, " ".join(x for x in (note, why) if x), user["id"], now())).lastrowid
            r[step] += v
            n += 1
        if not n:
            raise Problem("Enter a quantity against at least one item.")
        log(con, user, "project", pid, step, f"{n} item{'s' if n > 1 else ''} on {show_date(d)}. {report}".strip())
    return last


# ------------------------------------------------------------------ people
def save_worker(con, user, f, wid=None):
    """One of our own people who works at sites. The day rate has a date, so an earlier day keeps its cost."""
    with tx(con):
        v = {"name": text(f.get("name"), "Name", 80, need=True), "trade": text(f.get("trade"), "Trade", 60), "user_id": staff(con, f.get("user_id"), "User")["id"] if f.get("user_id") else None}
        if wid:
            w = one(con, "workers", wid, "person")
            same_rev(w, f.get("rev"), "person")
            con.execute("UPDATE workers SET name = ?, trade = ?, user_id = ?, active = ?, rev = rev + 1 WHERE id = ?", (*v.values(), int(f.get("active") == "yes"), wid))
        else:
            wid = con.execute("INSERT INTO workers (name, trade, user_id) VALUES (?,?,?)", tuple(v.values())).lastrowid
        if can(user, "rates.view") and str(f.get("rate") or "").strip():
            r, d = paise(num(f.get("rate"), "Day rate", high=Decimal(100000), places=2)), day(f.get("from_day") or today(), "From")
            if rate(con, wid, d) != r:
                old = con.execute("SELECT id FROM day_rates WHERE worker_id = ? AND from_day = ?", (wid, d)).fetchone()
                con.execute("UPDATE day_rates SET rate = ? WHERE id = ?", (r, old["id"])) if old else con.execute("INSERT INTO day_rates (worker_id, from_day, rate) VALUES (?,?,?)", (wid, d, r))
        log(con, user, "worker", wid, "Saved", v["name"])
    return wid


def rate(con, wid, d):
    r = con.execute("SELECT rate FROM day_rates WHERE worker_id = ? AND from_day <= ? ORDER BY from_day DESC LIMIT 1", (wid, d)).fetchone()
    return r["rate"] if r else 0


def save_day(con, user, pid, f, ours, subs):
    """One sheet for a site and a day. ours: [(worker id, part of the day)]. subs: [(subcontractor, number of people, note)]. Saving again replaces the sheet."""
    d = day(f.get("day"), "Day")
    if d > today():
        raise Problem("Day cannot be in the future.")
    with tx(con):
        plan.live(con, pid, ended=True)
        con.execute("DELETE FROM attendance WHERE project_id = ? AND day = ?", (pid, d))
        people, seen = D0, set()
        for w, part in ours:
            part = choice(str(part), PARTS, "Attendance")
            if w in seen or part == "0" and not con.execute("SELECT 1 FROM workers WHERE id = ?", (w,)).fetchone():
                continue
            seen.add(w)
            who = one(con, "workers", w, "person")
            other = sum((to_dec(r[0]) for r in con.execute("SELECT part FROM attendance WHERE worker_id = ? AND day = ?", (w, d))), D0)
            if other + to_dec(part) > 1:
                at = con.execute("SELECT p.title FROM attendance a JOIN projects p ON p.id = a.project_id WHERE a.worker_id = ? AND a.day = ?", (w, d)).fetchone()[0]
                raise Problem(f"{who['name']} is already entered for {'a full' if other == 1 else 'half a'} day on {at}.")
            con.execute("INSERT INTO attendance (project_id, day, worker_id, part, user_id, at) VALUES (?,?,?,?,?,?)", (pid, d, w, part, user["id"], now()))
            people += to_dec(part)
        for v, n, note in subs:
            v = text(v, "Subcontractor", 120)
            if not v and not str(n).strip():
                continue
            n = int(num(n or "0", f"{v or 'Subcontractor'}, people", high=Decimal(5000), places=0))
            if not v or not n:
                raise Problem("Enter both the subcontractor and the number of people.")
            con.execute("INSERT INTO attendance (project_id, day, vendor, people, note, user_id, at) VALUES (?,?,?,?,?,?,?)", (pid, d, v, n, text(note, "Note", 200), user["id"], now()))
            people += n
        log(con, user, "project", pid, "Attendance", f"{people:f} on {show_date(d)}")
    return d


def people_on(con, pid, d):
    """How many people were at site on a day, for the daily report."""
    return int(sum(to_dec(r["part"]) if r["worker_id"] else r["people"] for r in con.execute("SELECT * FROM attendance WHERE project_id = ? AND day = ? AND part <> '0'", (pid, d))))


def cost_of_days(con, pid, since="", upto="9999"):
    """(days, paise) of our own people on a project, at the rate of each day."""
    days, cost = D0, 0
    for r in con.execute("SELECT worker_id, day, part FROM attendance WHERE project_id = ? AND worker_id IS NOT NULL AND day BETWEEN ? AND ?", (pid, since, upto)):
        p = to_dec(r["part"])
        days, cost = days + p, cost + int(p * rate(con, r["worker_id"], r["day"]))
    return days, cost


# ------------------------------------------------------------------ the Excel site sheet
def make_sheet(con, user, pid, d):
    """An Excel sheet for one site and day, for a place where Apex cannot be opened. Returns (name, bytes)."""
    import io

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Protection
    p, key = one(con, "projects", pid, "project"), secrets.token_hex(8)
    wb, bold, fill = Workbook(), Font(bold=True), PatternFill("solid", fgColor="FFF6DD")

    def sheet(ws, rows, widths, typed):
        for r in rows:
            ws.append(r)
        for i, w in enumerate(widths):
            ws.column_dimensions["ABCDEFGHIJ"[i]].width = w
        for c in ws[3]:
            c.font = bold
        for row in ws.iter_rows(min_row=4):
            for c in row:
                if c.column in typed:
                    c.protection, c.fill = Protection(locked=False), fill
        ws.protection.sheet = True
        ws.freeze_panes = "A4"
    a = wb.active
    a.title = "Attendance"
    gangs = [r[0] for r in con.execute("SELECT DISTINCT v.name FROM pos o JOIN vendors v ON v.id = o.vendor_id WHERE o.project_id = ? AND o.kind = 'Work' ORDER BY 1", (pid,))]
    sheet(a, [[f"{p['title']}, {show_date(d)}"], ["Our people: 1 for a full day, 0.5 for half a day. Subcontractors: the number of people"], ["No", "Name", "Trade or subcontractor", "Present", "Note"],
              *[[f"W{w['id']}", w["name"], w["trade"], None, None] for w in con.execute("SELECT * FROM workers WHERE active = 1 ORDER BY name")], *[[f"S{i}", v, "Subcontractor", None, None] for i, v in enumerate(gangs, 1)], *[["S", None, "Subcontractor", None, None] for _ in range(5)]], (18, 30, 26, 10, 40), (2, 4, 5))
    w = wb.create_sheet("Work")
    sheet(w, [[f"{p['title']}, {show_date(d)}"], ["Enter only what was done on this day"], ["No", "Item", "Unit", "Ordered", "Installed so far", "Installed", "Tested", "Commissioned", "Place", "Test report"],
              *[[r["id"], f"{r['no']} {r['descr']}"[:200].strip(), r["unit"], float(r["qty_d"]), float(r["Installed"]), None, None, None, None, None] for r in status(con, pid)]], (18, 60, 8, 10, 14, 10, 10, 14, 24, 24), (6, 7, 8, 9, 10))
    n = wb.create_sheet("Report")
    sheet(n, [[f"{p['title']}, {show_date(d)}"], ["The daily site report"], ["", "Entry"], ["Weather", None], ["Work completed", None], ["Cause of delay", None], ["Days lost", None], ["Remarks", None]], (20, 90), (2,))
    k = wb.create_sheet("Key")
    k.append([SHEET, key, str(pid), d])
    k.sheet_state = "hidden"
    with tx(con):
        plan.live(con, pid, ended=True)
        con.execute("INSERT INTO site_sheets (key, project_id, day, made_by, made_at) VALUES (?,?,?,?,?)", (key, pid, d, user["id"], now()))
        log(con, user, "project", pid, "Site sheet made", show_date(d))
    buf = io.BytesIO()
    wb.save(buf)
    return f"Site sheet {p['number'].replace('/', '-')} {d}.xlsx", buf.getvalue()


def read_sheet(con, data):
    """What a filled site sheet says: {key, project, day, ours, subs, done: {Installed: [(id, qty, place)], ...}, report}. Nothing is saved yet: a person looks at it first."""
    import io

    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        k = next(wb["Key"].iter_rows(values_only=True))
    except Exception:  # noqa: BLE001 - any file that is not our sheet
        raise Problem("This is not a site sheet that Apex made.") from None
    if k[0] != SHEET:
        raise Problem("This is not a site sheet that Apex made.")
    s = con.execute("SELECT * FROM site_sheets WHERE key = ?", (str(k[1]),)).fetchone()
    if not s:
        raise Problem("Apex does not know this site sheet. If it was made on another PC, wait until the changes of that PC have arrived.")
    if s["in_at"]:
        raise Problem(f"This site sheet was imported already, on {show_date(s['in_at'][:10])}. A sheet can be imported once.")
    val = lambda v: "" if v is None else str(v).strip().removesuffix(".0")  # noqa: E731
    out = {"key": s["key"], "project": s["project_id"], "day": s["day"], "ours": [], "subs": [], "done": {x: [] for x in STEPS[1:]}, "report": {}}
    for r in wb["Attendance"].iter_rows(min_row=4, values_only=True):
        r = [*r, *[None] * 5]
        if not val(r[3]):
            continue
        if val(r[0]).startswith("W"):
            out["ours"].append((as_id(val(r[0])[1:], "Person"), val(r[3])))
        else:
            out["subs"].append((val(r[1]), val(r[3]), val(r[4])))
    for r in wb["Work"].iter_rows(min_row=4, values_only=True):
        r = [*r, *[None] * 10]
        for i, s_ in ((5, "Installed"), (6, "Tested"), (7, "Commissioned")):
            if val(r[i]):
                out["done"][s_].append((as_id(val(r[0]), "Item"), val(r[i]), val(r[8]), val(r[9])))
    out["report"] = {val(r[0]): val(r[1]) for r in (([*x, None, None]) for x in wb["Report"].iter_rows(min_row=4, values_only=True)) if val(r[0])}
    return out


class _Rows(dict):
    """A form with lists, as the pages send them."""
    def getlist(self, k):
        v = self.get(k, [])
        return v if isinstance(v, list) else [v]


def take_sheet(con, user, data):
    """Saves a filled sheet: attendance, quantities and the report, all together or nothing."""
    if user["role"] not in ("Owner", "Admin", "Project Manager"):
        raise Problem("A site sheet is imported by a Project Manager, an Admin or the Owner, who checks it first.")
    x = read_sheet(con, data)
    with tx(con):
        pid, d = x["project"], x["day"]
        if x["ours"] or x["subs"]:
            save_day(con, user, pid, {"day": d}, x["ours"], x["subs"])
        if x["done"]["Installed"]:
            plan.measure(con, user, pid, _Rows(day=d, order_line_id=[str(r[0]) for r in x["done"]["Installed"]], qty=[r[1] for r in x["done"]["Installed"]], place=[r[2] for r in x["done"]["Installed"]]))
        for s in STEPS[2:]:
            for rep in {r[3] for r in x["done"][s]}:
                test(con, user, pid, {"step": s, "day": d, "report": rep}, [(r[0], r[1]) for r in x["done"][s] if r[3] == rep])
        r = x["report"]
        if r.get("Work completed"):
            held = next((h for h in plan.HELD_BY if h.lower() == r.get("Cause of delay", "").lower()), "Other" if r.get("Cause of delay") and "Other" in plan.HELD_BY else "")
            plan.save_day(con, user, pid, _Rows(day=d, people=str(people_on(con, pid, d)), weather=r.get("Weather", ""), work=(r["Work completed"] + (f"\n{r['Remarks']}" if r.get("Remarks") else "")), held_by=held, held=r.get("Cause of delay", "") if held else "", days_lost=r.get("Days lost", "") if held else ""))
        con.execute("UPDATE site_sheets SET in_by = ?, in_at = ? WHERE key = ?", (user["id"], now(), x["key"]))
        log(con, user, "project", pid, "Site sheet imported", show_date(d))
    return pid


# ------------------------------------------------------------------ kick-off, handover, review
PAPERS = {
    "Kick-Off": [("scope", "Scope of work", 1), ("stages", "Payment stages agreed", 1), ("drawings", "Drawings received", 1), ("budget", "Budget confirmed", 1), ("team", "Team at site", 1), ("risks", "Risks, and what is done about them", 0)],
    "Handover": [("tests", "Test reports given", 1), ("documents", "Documents and manuals given", 1), ("training", "Training of the customer’s people", 0), ("certificate", "Certificate number and who signed it", 1), ("from", "Defect liability begins on", 1), ("until", "Defect liability ends on", 1)],
    "Project Review": [("margin", "Planned and actual margin, and the reasons", 1), ("dates", "Planned and actual dates, and the reasons", 1), ("claims", "Claims and variations", 0), ("vendors", "Vendors and subcontractors to use again, and not", 0), ("next", "What to do differently next time", 1)],
}


def paper(con, pid, kind):
    r = con.execute("SELECT * FROM papers WHERE project_id = ? AND kind = ? ORDER BY id LIMIT 1", (pid, kind)).fetchone()
    return ({**dict(r), "data": json.loads(r["data"])} if r else None)


def save_paper(con, user, pid, f):
    kind = choice(f.get("kind"), tuple(PAPERS), "Record")
    data = {k: day(f.get(k), name) if k in ("from", "until") else text(f.get(k), name, 1000, need=bool(need)) for k, name, need in PAPERS[kind]}
    if kind == "Handover" and data["until"] < data["from"]:
        raise Problem("The defect liability period cannot end before it begins.")
    with tx(con):
        p = one(con, "projects", pid, "project")
        if kind == "Project Review" and p["status"] == "Live":
            raise Problem("The review is made after the handover.")
        if kind == "Kick-Off" and p["status"] != "Live":
            raise Problem("This project is over.")
        r = paper(con, pid, kind)
        if r:
            same_rev(r, f.get("rev"), "record")
            con.execute("UPDATE papers SET data = ?, user_id = ?, at = ?, rev = rev + 1 WHERE id = ?", (json.dumps(data), user["id"], now(), r["id"]))
        else:
            con.execute("INSERT INTO papers (project_id, kind, data, user_id, at) VALUES (?,?,?,?,?)", (pid, kind, json.dumps(data), user["id"], now()))
        log(con, user, "project", pid, f"{kind} record saved")
        if kind == "Handover":
            propose(con, user, p["manager_id"], f"Release retention and close: {p['title']}"[:160], data["until"], f"/projects/{pid}", p["number"])
        done(con, f"/projects/{pid}", f"{kind}:")
    return kind


def in_liability(con, pid, d):
    """Whether a day falls in the defect liability period of a project."""
    r = paper(con, pid, "Handover")
    return bool(r and r["data"]["from"] <= d <= r["data"]["until"])


def not_tested(con, pid):
    """What the handover still needs at the lines: their tests."""
    return [r["no"] or str(r["pos"] + 1) for r in status(con, pid) if any(s in r["steps"] and r[s] < r["qty_d"] for s in STEPS[2:])]
