"""Site expenses: small costs of a project that have no vendor bill to book.

  Paid by the Company   from cash or a bank account. It is an ordinary payment (bill.save_money) booked to the project.
  Paid by an employee   a claim. A second person approves it, it is posted to the project and to Employee Reimbursements Payable, and a payment reimburses it.
"""
from . import bill, books
from .books import HQ, ln
from .db import Problem, get_setting, log, next_number, now, today, tx
from .rules.calc import to_dec
from .rules.pricing import LINES, inr, paise
from .sales import as_id, choice, day, one, same_rev, staff, text

OWED = 1435                                                       # Employee Reimbursements Payable
NOT_SITE = (4128, 4129, 4130)                                     # posted at the end of a project, not spent at site
SENIOR = ("Owner", "Admin")                                       # they approve claims of any amount
MEANINGS = [("Expense", "Waiting For Approval", "Entered by an employee. Pending approval by a second person."), ("Expense", "Posted", "Approved and posted to the project. Payable to the employee."),
            ("Expense", "Paid", "Reimbursed to the employee, or paid by the Company."), ("Expense", "Refused", "Not approved. Not posted to the accounts."), ("Expense", "Reversed", "Entered in error. The entry is reversed.")]
FIND = ("SELECT x.*, u.name who, a.name head, p.title proj, m.status paid, m.number pay_no FROM expenses x JOIN users u ON u.id = x.paid_by JOIN accounts a ON a.code = x.account JOIN projects p ON p.id = x.project_id "
        "LEFT JOIN moneys m ON m.id = x.money_id AND m.status <> 'Reversed' ")
UNPAID = "x.status = 'Posted' AND m.id IS NULL"                   # a payment that was reversed leaves the claim payable again


def heads(con, p):
    """Account heads a site expense of this project can go to. An internal project has its own one."""
    if p["kind"] == "Internal":
        return con.execute("SELECT code, name, split FROM accounts WHERE code = ?", (p["account"],)).fetchall()
    return con.execute(f"SELECT code, name, split FROM accounts WHERE active = 1 AND (code BETWEEN 4111 AND 4199 AND code NOT IN ({','.join(map(str, NOT_SITE))}) OR code IN (4006, 4101)) ORDER BY code < 4111, code").fetchall()  # noqa: S608 - fixed codes


def shown(x):
    """The status people see: a claim whose payment is posted is Paid."""
    return "Paid" if x["status"] == "Posted" and x["paid"] == "Posted" else x["status"]


def _typed(con, f, p):
    if p["status"] not in ("Live", "Handed Over"):
        raise Problem("This project is closed. Reopen it to record an expense.")
    dated = day(f.get("dated"), "Date")
    if dated > today():
        raise Problem("Date cannot be in the future.")
    allowed = {str(a["code"]): a for a in heads(con, p)}
    a = allowed[choice(str(f.get("account")), list(allowed), "Expense head")]
    mine = [k for k in p["lines"].split(",") if k in LINES]
    line = HQ if a["split"] == "company" else mine[0] if len(mine) == 1 else choice(f.get("line"), mine or list(LINES), "Service line")
    return {"dated": dated, "account": a["code"], "line": line, "amount": books.money_in(f.get("amount"), "Amount"), "note": text(f.get("note"), "Purpose", 300, need=True),
            "payee": text(f.get("payee"), "Paid to", 120), "bill_no": text(f.get("bill_no"), "Bill number", 60)}


def _once(con, v):
    """A bill is entered once, whoever paid it. Capitals, spaces and punctuation do not count: Raju Transport and RAJU TRANSPORT. are one."""
    from core.billing import party_name_key as key
    if not v["bill_no"]:
        return
    want = key(_bill_of(v))
    claims = con.execute("SELECT payee, bill_no FROM expenses WHERE bill_no <> '' AND amount = ? AND status IN ('Waiting For Approval', 'Posted')", (v["amount"],))
    paid = con.execute("SELECT m.note FROM moneys m JOIN money_for f ON f.money_id = m.id WHERE m.kind = 'Payment' AND m.status <> 'Reversed' AND f.doc_kind = 'spend' AND f.amount = ?", (v["amount"],))
    if any(key(_bill_of(x)) == want for x in claims) or any(key(m["note"][i:]) == want for m in paid for i, ch in enumerate(m["note"]) if ch == "("):
        raise Problem(f"Bill {v['bill_no']} with this amount is already entered.")


def _bill_of(v):
    """How the note of a payment names the bill it paid."""
    more = ", ".join(x for x in (v["payee"], f"bill {v['bill_no']}" if v["bill_no"] else "") if x)
    return f" ({more})" if more else ""


def claim(con, user, pid, f, any_person):
    """An expense that an employee paid. any_person: the user may enter it for someone else."""
    with tx(con):
        p = one(con, "projects", pid, "project")
        v = _typed(con, f, p)
        who = staff(con, f.get("paid_by"), "Paid by")
        if who["id"] != user["id"] and not any_person:
            raise Problem("Enter only the expenses that you paid.")
        books.open_day(con, v["dated"])
        _once(con, v)
        v |= {"number": next_number(con, "expense", v["dated"]), "project_id": pid, "paid_by": who["id"], "status": "Waiting For Approval", "entered_by": user["id"], "status_at": now(), "created_at": now()}
        rid = con.execute(f"INSERT INTO expenses ({', '.join(v)}) VALUES ({','.join('?' * len(v))})", tuple(v.values())).lastrowid  # noqa: S608 - fixed column names
        log(con, user, "expense", rid, "Entered", f"{who['name']}, {inr(v['amount'])}")
    return rid


def pay_now(con, user, pid, f):
    """An expense that the Company pays from cash or a bank account: an ordinary payment, booked to the project. (payment, whether it waits for approval)"""
    p = one(con, "projects", pid, "project")
    v = _typed(con, f, p)
    room = 300 - len(_bill_of(v))                                  # the note of the payment holds both
    if len(v["note"]) > room:
        raise Problem(f"Purpose is too long. With this payee and bill number, the limit is {room} characters.")
    acct = str(f.get("paid_by") or "").removeprefix("acct:")
    mode = "Cash" if acct == str(books.CASH) else f.get("mode")
    return bill.save_money(con, user, "Payment", {"dated": v["dated"], "account": acct, "mode": mode, "amount": f.get("amount"), "ref": f.get("ref"), "note": v["note"] + _bill_of(v)}, [],
                           [{"account": v["account"], "line": v["line"], "project_id": pid, "amount": f.get("amount")}],
                           lambda: _once(con, _typed(con, f, one(con, "projects", pid, "project"))))      # looked at again: the project may have been closed since


def may_decide(user, x):
    """A claim is approved by a person who neither entered it nor is paid by it."""
    return user["id"] not in (x["entered_by"], x["paid_by"])


def limit(con):
    """From this amount, in paise, only the Owner or an Admin approves a claim. 0: no limit."""
    return paise(to_dec(get_setting(con, "limits")["expense_value"]))


def needs_senior(con, x):
    return 0 < limit(con) <= x["amount"]


def decide(con, user, rid, f):
    to = choice(f.get("to"), ["Posted", "Refused", "Reversed"], "Decision")
    with tx(con):
        x = one(con, "expenses", rid, "expense")
        same_rev(x, f.get("rev"), "expense")
        why = text(f.get("reason"), "Reason", 300, need=to != "Posted")
        if x["status"] != ("Posted" if to == "Reversed" else "Waiting For Approval"):
            raise Problem("This expense is already decided. Reload the page.")
        if to == "Posted" and not may_decide(user, x):
            raise Problem("Another person must approve this expense, as you entered it or are to be reimbursed.")
        if to == "Posted" and user["role"] not in SENIOR and needs_senior(con, x):
            raise Problem(f"Expenses of {inr(limit(con))} or more are approved by the Owner or an Admin.")
        if to == "Reversed":
            m = con.execute("SELECT number FROM moneys WHERE id = ? AND status <> 'Reversed'", (x["money_id"],)).fetchone()
            if m:
                raise Problem(f"It is reimbursed by payment {m['number']}. Reverse that payment first.")
            books.undo_document(con, user, "expense", rid, max(today(), x["dated"]), why)
        if to == "Posted":
            books.open_day(con, x["dated"])
            who = one(con, "users", x["paid_by"], "user")["name"]
            books.post(con, user, "expense", rid, x["dated"], f"Expense {x['number']}, {who}: {x['note']}"[:300], [ln(x["account"], x["line"], x["amount"], x["project_id"]), ln(OWED, HQ, -x["amount"], doc=("expense", rid))])
        con.execute("UPDATE expenses SET status = ?, reason = ?, approved_by = ?, status_at = ?, rev = rev + 1 WHERE id = ?", (to, why, user["id"] if to == "Posted" else x["approved_by"], now(), rid))
        log(con, user, "expense", rid, to, why)
    return to


def reimburse(con, user, f, ids):
    """One payment to one employee for the approved claims that are ticked. (payment, whether it waits for approval)"""
    dated = day(f.get("dated"), "Date")
    if dated > today():
        raise Problem("Date cannot be in the future.")
    acct, mode = int(choice(str(f.get("account")), [str(a) for a in bill.ACCOUNTS], "Bank or cash account")), choice(f.get("mode"), bill.MODES, "Payment mode")
    if (mode == "Cash") != (acct == books.CASH):
        raise Problem("Payment mode Cash must be posted to Cash in Hand; all other modes to a bank account.")
    ref, ids = text(f.get("ref"), "Reference", 60, need=mode != "Cash"), sorted({as_id(i, "Expense") for i in ids})
    if not ids:
        raise Problem("Select at least one expense.")
    with tx(con):
        books.open_day(con, dated)
        rows = con.execute(f"{FIND} WHERE {UNPAID} AND x.id IN ({','.join('?' * len(ids))})", ids).fetchall()
        if len(rows) != len(ids):
            raise Problem("One of these expenses is already paid or reversed. Reload the page.")
        if len({x["paid_by"] for x in rows}) > 1:
            raise Problem("Reimburse one employee at a time.")
        if any(dated < x["dated"] for x in rows):
            raise Problem("The payment cannot be dated before the expense.")
        if rows[0]["paid_by"] == user["id"] and user["role"] != "Owner":
            raise Problem("Another person must record the reimbursement of your own expenses.")
        amount, note = sum(x["amount"] for x in rows), f"Reimbursement to {rows[0]['who']}: {', '.join(x['number'] for x in rows)}"[:300]
        bill.once(con, "Payment", ref, acct, amount)
        wait = amount >= paise(to_dec(get_setting(con, "limits")["pay_value"]))
        mid = con.execute("INSERT INTO moneys (number, kind, party_kind, dated, account, amount, mode, ref, note, status, entered_by, status_at, created_at) VALUES (?,'Payment','',?,?,?,?,?,?,'Waiting For Approval',?,?,?)",
                          (next_number(con, "payment", dated), dated, acct, amount, mode, ref, note, user["id"], now(), now())).lastrowid
        con.execute("INSERT INTO money_for (money_id, doc_kind, line, account, amount) VALUES (?,'spend',?,?,?)", (mid, HQ, OWED, amount))
        con.executemany("UPDATE expenses SET money_id = ?, rev = rev + 1 WHERE id = ?", [(mid, i) for i in ids])
        log(con, user, "money", mid, "Entered", note)
        if not wait:
            bill._post_money(con, user, mid, None)
    return mid, wait


def of_project(con, pid, only=None):
    """[(date, number, address, head, purpose, who paid, status, paise)] of one project: claims, and what the Company paid at once. only: the claims of one person."""
    out = [(x["dated"], x["number"], f"/expenses/{x['id']}", x["head"], x["note"], x["who"], shown(x), x["amount"])
           for x in con.execute(FIND + "WHERE x.project_id = ? AND (? IS NULL OR x.paid_by = ? OR x.entered_by = ?)", (pid, only, only, only))]
    if only is None:
        out += [(r["dated"], r["number"], f"/money/{r['id']}", r["head"], r["note"], "Company", "Paid" if r["status"] == "Posted" else r["status"], r["amount"]) for r in con.execute(
            "SELECT m.id, m.number, m.dated, m.note, m.status, a.name head, SUM(f.amount) amount FROM money_for f JOIN moneys m ON m.id = f.money_id JOIN accounts a ON a.code = f.account "
            "WHERE m.kind = 'Payment' AND f.doc_kind = 'spend' AND f.doc_id = ? GROUP BY m.id, f.account", (pid,))]
    return sorted(out, reverse=True)


def owed(con):
    """What is payable to employees: approved claims not yet paid."""
    return sum(x["amount"] for x in con.execute(f"{FIND} WHERE {UNPAID}"))  # noqa: S608 - a fixed condition


