"""What is taken back from subcontractors, where each of their bills stands, site cash advances, and the check of vendors before they are used."""
import json

from . import books, expense
from .access import can
from .db import Problem, log, next_number, now, today, tx
from .presale import done, propose
from .books import HQ
from .sales import as_id, choice, day, one, same_rev, staff, text

KINDS = ("Advance", "Material We Supplied", "Food, Transport And Lodging", "Damage And Penalties")
BILL_STEPS = ("Received", "Measured", "Certified")               # Approved, Due and Paid come from the bill itself
MEANINGS = [("Recovery", s, w) for s, w in (("To Recover", "Comes off the next bill of this subcontractor"), ("Recovered", "The Accountant confirmed the deduction"), ("Our Cost", "Not taken back"))] \
    + [("Vendor check", s, w) for s, w in (("Asked", "Waits for the check"), ("Approved", "May be used"), ("Refused", "Not to be used"))]


# ------------------------------------------------------------------ recoveries
def save(con, user, f, rid=None):
    with tx(con):
        v = {"kind": choice(f.get("kind"), KINDS, "Type"), "day": day(f.get("day"), "Date"), "amount": books.money_in(f.get("amount"), "Amount"), "note": text(f.get("note"), "What it is for", 300, need=True), "status": choice(f.get("status") or "To Recover", ("To Recover", "Our Cost"), "Charged to")}
        if v["day"] > today():
            raise Problem("Date cannot be in the future.")
        if rid:
            r = one(con, "recoveries", rid, "entry")
            same_rev(r, f.get("rev"), "entry")
            if r["status"] == "Recovered":
                raise Problem("It is recovered already.")
            con.execute(f"UPDATE recoveries SET {', '.join(k + ' = ?' for k in v)}, rev = rev + 1 WHERE id = ?", (*v.values(), rid))  # noqa: S608 - fixed column names
            log(con, user, "recovery", rid, "Changed", v["note"])
            return rid
        pid = as_id(f.get("project_id"), "Project")
        one(con, "projects", pid, "project")
        name = text(f.get("vendor"), "Subcontractor", 120, need=True)
        if not con.execute("SELECT 1 FROM pos o JOIN vendors x ON x.id = o.vendor_id WHERE o.project_id = ? AND o.kind = 'Work' AND x.name = ? COLLATE NOCASE", (pid, name)).fetchone():
            raise Problem("This subcontractor has no work order on this project.")
        v |= {"vendor": name, "project_id": pid, "ref": text(f.get("ref"), "Reference", 80), "user_id": user["id"], "at": now()}
        rid = con.execute(f"INSERT INTO recoveries ({', '.join(v)}) VALUES ({','.join('?' * len(v))})", tuple(v.values())).lastrowid  # noqa: S608
        log(con, user, "recovery", rid, "Entered", f"{name}, {books.inr(v['amount'])}. {v['note']}")
        log(con, user, "project", pid, "To be recovered" if v["status"] == "To Recover" else "Our cost", f"{name}, {books.inr(v['amount'])}. {v['note']}")
    return rid


def settle(con, user, rid, f):
    """The Accountant says on which bill it was deducted. Apex never deducts it by itself."""
    to = choice(f.get("to"), ("Recovered", "To Recover", "Our Cost"), "Step")
    with tx(con):
        r = one(con, "recoveries", rid, "entry")
        same_rev(r, f.get("rev"), "entry")
        if to == r["status"]:
            raise Problem("Nothing changed.")
        bill, why = text(f.get("bill"), "Bill or debit note", 80, need=to == "Recovered"), text(f.get("reason"), "Reason", 300, need=to != "Recovered")
        if to == "Recovered" and not can(user, "vbills.edit"):
            raise Problem("The deduction is confirmed by the Accountant, an Admin or the Owner.")
        con.execute("UPDATE recoveries SET status = ?, bill = ?, done_by = ?, done_at = ?, rev = rev + 1 WHERE id = ?", (to, bill, user["id"], now() if to == "Recovered" else "", rid))
        log(con, user, "recovery", rid, to, bill or why)


def to_recover(con, vendor=None, pid=None):
    return con.execute("SELECT r.*, p.title proj, u.name who FROM recoveries r JOIN projects p ON p.id = r.project_id JOIN users u ON u.id = r.user_id WHERE r.status = 'To Recover' AND (? IS NULL OR r.vendor = ? COLLATE NOCASE) AND (? IS NULL OR r.project_id = ?) ORDER BY r.day, r.id", (vendor, vendor, pid, pid)).fetchall()


def over_waste(con, pid=None):
    """Material at a site of which more was wasted than the limit in Settings: [{project, item, used, wasted, pct}]"""
    from . import buy
    from .db import get_setting
    from .rules.calc import to_dec
    lim = to_dec(get_setting(con, "limits").get("wastage") or 0)
    if not lim:
        return []
    out = []
    for p in con.execute("SELECT id, title FROM projects WHERE status IN ('Live', 'Handed Over') AND (? IS NULL OR id = ?)", (pid, pid)).fetchall():
        rows = [(x["descr"], x["unit"], x["Used"], x["Wasted"]) for x in buy.stock(con, p["id"])]
        for r in con.execute("SELECT l.descr, l.unit, SUM(CASE u.kind WHEN 'Used' THEN CAST(u.qty AS REAL) ELSE 0 END) a, SUM(CASE u.kind WHEN 'Wasted' THEN CAST(u.qty AS REAL) ELSE 0 END) b FROM lot_uses u JOIN lots l ON l.id = u.lot_id JOIN stores s ON s.id = l.store_id WHERE s.project_id = ? GROUP BY l.item", (p["id"],)):
            rows.append((r["descr"], r["unit"], to_dec(str(r["a"])), to_dec(str(r["b"]))))
        for descr, unit, used, wasted in rows:
            if wasted and used + wasted and wasted * 100 / (used + wasted) > lim:
                out.append({"project_id": p["id"], "project": p["title"], "descr": descr, "unit": unit, "used": used, "wasted": wasted, "pct": round(wasted * 100 / (used + wasted), 1)})
    return out


# ------------------------------------------------------------------ where a subcontractor's bill is
def bill_step(con, user, ext, f):
    step = choice(f.get("step"), BILL_STEPS, "Step")
    with tx(con):
        have = [r["step"] for r in con.execute("SELECT step FROM bill_steps WHERE bill = ? ORDER BY id", (ext,))]
        if step in have:
            raise Problem("This step is recorded already.")
        if step == "Certified" and "Measured" not in have:
            raise Problem("Record that the work is measured first.")
        if step == "Certified" and not can(user, "buy.edit"):
            raise Problem("A bill is certified by a Project Manager, an Admin or the Owner.")
        con.execute("INSERT INTO bill_steps (bill, step, user_id, at, note) VALUES (?,?,?,?,?)", (ext, step, user["id"], now(), text(f.get("note"), "Note", 300)))


# ------------------------------------------------------------------ site cash advances
def held(con, uid=None):
    """{person: paise of site cash with them}"""
    return {r[0]: r[1] for r in con.execute("SELECT user_id, SUM(CASE kind WHEN 'Given' THEN amount ELSE -amount END) v FROM cash_held WHERE status = 'Posted' AND (? IS NULL OR user_id = ?) GROUP BY user_id HAVING v <> 0", (uid, uid))}


IMPREST = 2405


def cash(con, user, f):
    """Cash given to a person for a site, or what they return of it. Posted to Site Imprest With Engineers."""
    from . import bill
    kind, d, amt = choice(f.get("kind"), ("Given", "Returned"), "Type"), day(f.get("day"), "Date"), books.money_in(f.get("amount"), "Amount")
    if d > today():
        raise Problem("Date cannot be in the future.")
    acct, note = int(choice(str(f.get("account")), [str(a) for a in bill.ACCOUNTS], "Bank or cash account")), text(f.get("note"), "Note", 200)
    with tx(con):
        who, pid = staff(con, f.get("user_id"), "Person"), as_id(f.get("project_id"), "Project")
        p = one(con, "projects", pid, "project")
        if kind == "Given" and p["status"] not in ("Live", "Handed Over"):
            raise Problem("Choose an active project.")
        if who["id"] == user["id"] and user["role"] != "Owner":
            raise Problem("Another person must record the cash you hold yourself.")
        with_him = held(con, who["id"]).get(who["id"], 0)
        if kind == "Returned" and amt > with_him:
            raise Problem(f"{who['name']} holds {books.inr(with_him)}.")
        no, s = next_number(con, "held", d), 1 if kind == "Given" else -1
        rid = con.execute("INSERT INTO cash_held (number, user_id, project_id, kind, dated, amount, account, note, status, by_id, at) VALUES (?,?,?,?,?,?,?,?,'Posted',?,?)", (no, who["id"], pid, kind, d, amt, acct, note, user["id"], now())).lastrowid
        line = _line(con, pid)
        books.post(con, user, "site_cash", rid, d, f"Site cash {kind.lower()}, {who['name']}, {p['title']}. {note}".strip(), [books.ln(IMPREST, line, s * amt, pid), books.ln(acct, HQ, -s * amt)])
        log(con, user, "site_cash", rid, kind, f"{who['name']}, {books.inr(amt)}")
    return no


def _line(con, pid):
    from . import plan
    w = plan.line_weights(con, pid)
    p = one(con, "projects", pid, "project")
    line = max(w, key=w.get) if w else (p["lines"] or "it").split(",")[0]
    return line if line != HQ else "it"


def against(con, user, ids):
    """Approved expenses of one person are set against the cash they hold. What they spent is the project's cost already; this clears what we owe them."""
    ids = sorted({as_id(i, "Expense") for i in ids})
    if not ids:
        raise Problem("Select at least one expense.")
    with tx(con):
        books.open_day(con, today())
        rows = con.execute(f"{expense.FIND} WHERE {expense.UNPAID} AND x.id IN ({','.join('?' * len(ids))})", ids).fetchall()  # noqa: S608 - fixed words
        if len(rows) != len(ids):
            raise Problem("One of these expenses is already paid or reversed. Reload the page.")
        if len({x["paid_by"] for x in rows}) > 1:
            raise Problem("Settle one person at a time.")
        who, total = rows[0]["paid_by"], sum(x["amount"] for x in rows)
        if who == user["id"] and user["role"] != "Owner":
            raise Problem("Another person must settle your own expenses.")
        have = held(con, who).get(who, 0)
        if total > have:
            raise Problem(f"{rows[0]['who']} holds {books.inr(have)}, and these expenses are {books.inr(total)}. Select fewer, or reimburse the rest.")
        by = _held_lines(con, who)
        mid = con.execute("INSERT INTO moneys (number, kind, party_kind, dated, account, amount, mode, ref, note, status, entered_by, status_at, created_at) VALUES (?,'Payment','',?,?,?,'Cash',?,?,'Posted',?,?,?)",
                          (next_number(con, "payment", today()), today(), IMPREST, total, "Site cash", f"Expenses of {rows[0]['who']} against site cash: {', '.join(x['number'] for x in rows)}"[:300], user["id"], now(), now())).lastrowid
        con.execute("INSERT INTO money_for (money_id, doc_kind, line, account, amount) VALUES (?,'spend',?,?,?)", (mid, HQ, expense.OWED, total))
        con.executemany("UPDATE expenses SET money_id = ?, rev = rev + 1 WHERE id = ?", [(mid, i) for i in ids])
        lines, left = [books.ln(expense.OWED, HQ, x["amount"], doc=("expense", x["id"])) for x in rows], total
        for (line, pid), v in by.items():
            take = min(left, v)
            if take > 0:
                lines.append(books.ln(IMPREST, line, -take, pid))
                con.execute("INSERT INTO cash_held (number, user_id, project_id, kind, dated, amount, note, money_id, status, by_id, at) VALUES (?,?,?,'Spent',?,?,?,?,'Posted',?,?)", (next_number(con, "held", today()), who, pid, today(), take, ", ".join(x["number"] for x in rows)[:200], mid, user["id"], now()))
                left -= take
        books.post(con, user, "money", mid, today(), f"Expenses of {rows[0]['who']} against site cash", lines)
        log(con, user, "money", mid, "Posted", "Against site cash")
    return total


def _held_lines(con, uid):
    """{(service line, project): paise still with a person}, from what was given for each project."""
    out = {}
    for r in con.execute("SELECT project_id, SUM(CASE kind WHEN 'Given' THEN amount ELSE -amount END) v FROM cash_held WHERE status = 'Posted' AND user_id = ? GROUP BY project_id ORDER BY MIN(id)", (uid,)):
        if r["v"] > 0:
            out[(_line(con, r["project_id"]), r["project_id"])] = r["v"]
    return out


# ------------------------------------------------------------------ vendors before they are used
def _bank(m):
    return json.dumps([str(m.get(k) or "").strip().upper() for k in ("bank_name", "bank_account", "bank_ifsc")])


def ask_check(con, user, m, what):
    """Asks for the check of a vendor, once."""
    from . import process
    have = con.execute("SELECT * FROM vendor_checks WHERE master = ? AND what = ? AND status = 'Asked'", (m["id"], what)).fetchone()
    if have:
        con.execute("UPDATE vendor_checks SET bank = ? WHERE id = ?", (_bank(m), have["id"]))
        return have["id"]
    cid = con.execute("INSERT INTO vendor_checks (master, vendor, what, bank, status, by_id, at) VALUES (?,?,?,?,'Asked',?,?)", (m["id"], m.get("name") or "", what, _bank(m), user["id"], now())).lastrowid
    who = process.owner(con, 11)
    if who == user["id"]:
        who = next((r["id"] for r in con.execute("SELECT id FROM users WHERE active = 1 AND role IN ('Owner', 'Admin') AND id <> ? ORDER BY role <> 'Owner', id", (user["id"],))), None)
    if who:
        propose(con, user, who, f"Check vendor {m.get('name')}: {what.lower()}"[:160], today(), "/vendor-checks", m.get("name") or "")
    return cid


def missing(m):
    """What a vendor's record lacks for the check."""
    out = [w for k, w in (("pan", "PAN"), ("bank_account", "bank account"), ("bank_ifsc", "IFSC")) if not str(m.get(k) or "").strip()]
    return (["GSTIN, or the note that the vendor is not registered"] if not m.get("gstin") and "unregistered" not in str(m.get("notes") or "").lower() else []) + out


def checked(con, master):
    """(may be used, its changed bank details wait)"""
    rows = con.execute("SELECT what, status FROM vendor_checks WHERE master = ? ORDER BY id", (master,)).fetchall()
    last = {r["what"]: r["status"] for r in rows}
    return last.get("New vendor") == "Approved", last.get("Bank details") in ("Asked", "Refused")


def decide_check(con, user, cid, f):
    to = choice(f.get("to"), ("Approved", "Refused"), "Decision")
    with tx(con):
        r = one(con, "vendor_checks", cid, "check")
        same_rev(r, f.get("rev"), "check")
        if r["status"] != "Asked":
            raise Problem("This check is decided already.")
        if r["by_id"] == user["id"]:
            raise Problem("Another person must check what you entered. If you enter vendors yourself, the Owner checks them.")
        why = text(f.get("reason"), "Reason or what was seen", 300, need=True)
        con.execute("UPDATE vendor_checks SET status = ?, decided_by = ?, decided_at = ?, reason = ?, rev = rev + 1 WHERE id = ?", (to, user["id"], now(), why, cid))
        log(con, user, "vendor_check", cid, to, f"{r['vendor']}, {r['what'].lower()}. {why}")
        if not con.execute("SELECT 1 FROM vendor_checks WHERE status = 'Asked' AND master = ?", (r["master"],)).fetchone():
            done(con, "/vendor-checks", f"Check vendor {r['vendor']}"[:160])
    return to


