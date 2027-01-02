"""What can be billed, and what is to be collected.

  * The payment stages of an order, such as 30% in advance and 60% on delivery, are compared with the status of its lines. What a stage has reached and no bill or advance covers is ready to bill.
  * A project without stages is billed for its measured work, as before.
  * Apex bills nothing by itself. An overdue bill gives a task to the Accountant and to the person who sold the job."""
from datetime import date, timedelta
from decimal import Decimal

from . import bill, plan, site
from .books import CUSTOMERS
from .db import Problem, log, today, tx
from .presale import num, propose
from .rules.calc import to_dec
from .rules.pricing import LINES
from .sales import choice, day, one, show_date, text

DUE_ON = {"Advance": "With the order", "Delivered": "On delivery", "Installed": "On installation", "Tested": "On testing", "Commissioned": "On commissioning", "Handover": "On handover", "Date": "On a date"}


def stages_of(con, pid):
    return con.execute("SELECT * FROM pay_stages WHERE project_id = ? ORDER BY pos, id", (pid,)).fetchall()


def save_stages(con, user, pid, rows):
    out, total = [], Decimal(0)
    for n, r in enumerate(rows, 1):
        if not str(r.get("pct") or "").strip() and not str(r.get("name") or "").strip():
            continue
        on = choice(r.get("due_on"), tuple(DUE_ON), f"Row {n}, due")
        pct = num(r.get("pct") or "", f"Row {n}, percent", high=Decimal(100), places=2)
        lines = ",".join(x for x in str(r.get("lines") or "").split(",") if x in LINES)
        if pct <= 0:
            raise Problem(f"Row {n}: enter a percentage above zero.")
        out.append((text(r.get("name"), f"Row {n}, name", 80) or DUE_ON[on], on, f"{pct:f}", lines, int(num(r.get("days") or "0", f"Row {n}, credit days", high=Decimal(365), places=0)), day(r.get("dated"), f"Row {n}, date", need=on == "Date") if on == "Date" else ""))
        total += pct if not lines else 0
    by = {k: total + sum((to_dec(x[2]) for x in out if k in x[3].split(",")), Decimal(0)) for k in LINES}
    with tx(con):
        p = one(con, "projects", pid, "project")
        have = {r["line"] for r in con.execute("SELECT DISTINCT line FROM order_lines WHERE project_id = ?", (pid,))} or set(LINES)
        bad = [k for k in have if by[k] != 100]
        if out and bad:
            raise Problem(f"The stages of {LINES[bad[0]]} add up to {by[bad[0]]:f}%. They must add up to 100%.")
        if p["status"] in ("Closed", "Cancelled"):
            raise Problem("This project is over.")
        con.execute("DELETE FROM pay_stages WHERE project_id = ?", (pid,))
        con.executemany("INSERT INTO pay_stages (project_id, pos, name, due_on, pct, lines, days, dated) VALUES (?,?,?,?,?,?,?,?)", [(pid, n, *x) for n, x in enumerate(out)])
        log(con, user, "project", pid, "Payment stages saved", ", ".join(f"{x[2]}% {x[0].lower()}" for x in out)[:300])
    return len(out)


def reached(con, p, rows=None):
    """[{stage, value of the whole stage, value reached}] in paise, without GST"""
    rows = site.status(con, p["id"]) if rows is None else rows
    handed, t, out = p["status"] in ("Handed Over", "Closed"), today(), []
    for s in stages_of(con, p["id"]):
        mine, full, got = [r for r in rows if not s["lines"] or r["line"] in s["lines"].split(",")], 0, 0
        for r in mine:
            v = r["value"] * to_dec(s["pct"]) / 100
            full += v
            if s["due_on"] in site.STEPS:
                step = s["due_on"] if s["due_on"] in r["steps"] else next((x for x in r["steps"] if site.STEPS.index(x) > site.STEPS.index(s["due_on"])), None) or r["steps"][-1]      # a line without this step counts at its next one
                got += v * min(r[step] / r["qty_d"], 1)
            elif s["due_on"] == "Advance" or s["due_on"] == "Handover" and handed or s["due_on"] == "Date" and s["dated"] <= t:
                got += v
        out.append({"stage": s, "value": int(full), "reached": int(got), "pct": int(got * 100 / full) if full else 0})
    return out


def of_project(con, p):
    """{ready, why, stages, billed, advance, since, stop}: what can be billed now, in paise without GST"""
    rows = site.status(con, p["id"])
    billed = plan.billed_work(con, p["id"]).get(p["id"], 0)
    st = reached(con, p, rows)
    if st:
        claim, adv = sum(x["reached"] for x in st), sum(bill.advance_held(con, p["id"]).values())
        adv = min(adv, sum(x["value"] for x in st if x["stage"]["due_on"] == "Advance")) if adv > 0 else 0
        ready = max(0, claim - billed - adv)
        full = [x["stage"]["name"] for x in st if x["reached"]]
        why = ", ".join(full)
    else:
        done = sum(plan.worth(r, min(r["Installed"], r["qty_d"])) for r in rows)
        ready, adv, why = max(0, done - billed), 0, "Measured work"
    since = con.execute("SELECT MIN(day) FROM measures WHERE project_id = ? AND day > COALESCE((SELECT MAX(dated) FROM invoices WHERE project_id = ? AND status = 'Issued' AND kind = 'Tax Invoice'), '')", (p["id"], p["id"])).fetchone()[0] or (p["po_date"] if ready and not billed else today())
    c = one(con, "customers", p["customer_id"], "customer")
    stop = [w for w, bad in (("the customer's GSTIN or state", not (c["gstin"] or c["state_code"])), ("the customer's address", not c["address"]), ("the customer's PO number", not p["po_number"])) if bad]
    return {"ready": ready if ready >= 100 else 0, "why": why, "stages": st, "billed": billed, "advance": adv, "since": since, "stop": stop}


def board(con):
    """Every project with something to bill, the longest waiting first."""
    out = []
    for p in con.execute("SELECT p.*, c.name cust FROM projects p JOIN customers c ON c.id = p.customer_id WHERE p.status IN ('Live', 'Handed Over') AND p.kind = 'Order' ORDER BY p.id").fetchall():
        x = of_project(con, p)
        if x["ready"]:
            out.append({"p": p, **x, "days": (date.fromisoformat(today()) - date.fromisoformat(x["since"])).days})
    return sorted(out, key=lambda x: -x["days"])


def expected(con, p):
    """[(day, paise)] the stages that are not reached yet, for the cash flow forecast: at the handover, or on their own date."""
    return [(s["stage"]["dated"] or p["handover"], s["value"] - s["reached"], s["stage"]["days"]) for s in reached(con, p) if s["value"] > s["reached"]]


# ------------------------------------------------------------------ collection
def open_bills(con, late=False):
    """Bills with something to be received: [{invoice fields, due, left, customer, project, last follow-up, promised}]"""
    out = []
    for r in con.execute("SELECT i.id, i.ext, i.number, i.dated, i.due, i.project_id, p.title, c.name cust, SUM(l.amount) owing FROM entry_lines l JOIN invoices i ON i.id = l.doc_id JOIN projects p ON p.id = i.project_id JOIN customers c ON c.id = p.customer_id WHERE l.doc_kind = 'invoice' AND l.account = ? GROUP BY i.id HAVING SUM(l.amount) > 0 ORDER BY i.due, i.id", (CUSTOMERS,)).fetchall():
        if late and r["due"] >= today():
            continue
        c = con.execute("SELECT c.*, u.name who FROM calls c JOIN users u ON u.id = c.user_id WHERE c.kind = 'bill' AND c.ref = ? ORDER BY c.id DESC LIMIT 1", (str(r["id"]),)).fetchone()
        out.append({**dict(r), "left": r["owing"], "days": (date.fromisoformat(today()) - date.fromisoformat(r["due"])).days, "call": c})
    return out


def seller(con, pid):
    """The person who sold a job: the owner of its opportunity, or the first owner of process 1."""
    from . import process
    p = one(con, "projects", pid, "project")
    r = con.execute("SELECT owner_id FROM opps WHERE ordered = ? AND ordered <> ''", (p["ext"] or "-",)).fetchone()
    return r["owner_id"] if r else process.owner(con, 1)


def chase(con):
    """Once a day: a task for the Accountant and for the seller of each overdue bill. It closes when the bill is paid."""
    from . import process
    if not process.on(con, "tasks"):
        return
    boss = process.owner(con, 7)
    user = con.execute("SELECT * FROM users WHERE id = ?", (boss or 0,)).fetchone()
    if not user:
        return
    late = {f"/collections#b{b['id']}": b for b in open_bills(con, late=True)}
    with tx(con):
        for w in con.execute("SELECT id, ref FROM work WHERE ref LIKE '/collections#b%' AND status NOT IN ('Completed', 'Cancelled')").fetchall():
            if w["ref"] not in late:
                from .presale import done
                done(con, w["ref"])
        for ref, b in late.items():
            for who in {boss, seller(con, b["project_id"])} - {None}:
                due = b["call"]["promised"] or b["call"]["next_on"] if b["call"] else ""
                if not due or due <= today():
                    _once(con, user, who, b, ref)


def _once(con, user, who, b, ref):
    """One task for each bill and person, until it is paid. A closed one is not given again within a week."""
    title = f"Collect {b['number']} from {b['cust']}"[:160]
    was = con.execute("SELECT done_at FROM work WHERE ref = ? AND owner_id = ? ORDER BY id DESC LIMIT 1", (ref, who)).fetchone()
    if was and was["done_at"] and was["done_at"][:10] > (date.fromisoformat(today()) - timedelta(days=7)).isoformat():
        return
    propose(con, user, who, title, today(), ref, f"Overdue since {show_date(b['due'])}", "Follow-Up", b["cust"])


# ------------------------------------------------------------------ one project, one view of its money
def profit(con, p):
    """The P&L of one project in paise: contract, billed, to be billed, cost booked and committed, people by days, recoveries, and the margin now and at completion against the decision."""
    from . import books, buy
    m = plan.money_of(con, p)
    t = books.totals(con, "", today(), p["id"])
    grp = {}
    chart = {a["code"]: a for a in con.execute("SELECT * FROM accounts")}
    for code, by in t.items():
        a = chart[code]
        if a["type"] == "Expense":
            g = "Subcontractors" if a["code"] in (4101, 4102, 4103) else a["grp"]
            grp[g] = grp.get(g, 0) + sum(by.values())
    days, people = site.cost_of_days(con, p["id"])
    subs = sum(v for o, v in buy.unbilled(con, p["id"]).items() if con.execute("SELECT kind FROM pos WHERE id = ?", (o,)).fetchone()[0] == "Work")
    back = _to_recover(con, p["id"])
    cost = m["spent"] + people - back
    likely = max(cost + m["to_come"], m["budget"])
    return {**m, "groups": grp, "days": days, "people": people, "sub_to_come": subs, "mat_to_come": m["to_come"] - subs, "back": back, "cost": cost, "likely_all": likely, "now": m["done"] - cost, "at_end": m["order"] - likely, "decided": m["order"] - m["budget"]}


def _to_recover(con, pid):
    return con.execute("SELECT COALESCE(SUM(amount), 0) FROM recoveries WHERE project_id = ? AND status = 'To Recover'", (pid,)).fetchone()[0]


def low(con, p):
    """Whether a project is below its decided margin by more than the limit in Settings: (points, rupees) or None."""
    from . import books, buy
    from .db import get_setting
    order, budget = p["value"] + p["extra_value"], p["budget"] + p["extra_budget"]
    if not order or not budget:
        return None
    s = get_setting(con, "margin")
    gap = books.project_money(con, p["id"], assets=p["kind"] == "Internal")[0] + site.cost_of_days(con, p["id"])[1] - _to_recover(con, p["id"]) + buy.still_to_bill(con, p["id"]) - budget     # as in profit(), without the parts that are not needed
    pts = gap * 100 / order
    return (round(pts, 1), gap) if gap > 0 and (pts >= float(s["points"]) or gap >= int(float(s["value"]) * 100)) else None


CALL_FOR = {"bill": "invoices", "po": "pos"}
