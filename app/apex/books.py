"""The accounts. Every document posts its own entry here, each line carrying an account and a service line.

  * Adding the lines gives the company's accounts, so results by line and the statutory accounts can never disagree.
  * An entry balances to the paisa, is never changed, and is sealed with the one before it (E2). A mistake is reversed.
  * Nothing can be dated inside a closed month without the Owner reopening it, with a reason (E9).
Amounts are whole paise: debits above zero, credits below.
"""
import hashlib
import json
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal

from . import db
from .access import can
from .db import Problem, get_setting, log, next_number, now, put_setting, today, tx
from .rules.calc import r2, to_dec
from .rules.pricing import LINES, inr
from .sales import as_id, choice, day, one, show_date, text
from .sync import maker

HQ = "hq"
ALL = {**LINES, HQ: "Company"}
(CUSTOMERS, RETENTION, CUST_ADVANCE, CASH, BANK, VEND_ADVANCE, SUB_ADVANCE, INPUT_WAIT, TDS_IN, GST_TDS_IN, SUSPENSE, UNBILLED, AHEAD, NOT_BILLED, ROUND, WIP_CHANGE, CREDITS, SUB_RETENTION, EARNINGS) = (
    2301, 2302, 1401, 2401, 2402, 2501, 2502, 2514, 2517, 2516, 2901, 2601, 1402, 1305, 5120, 3006, 3007, 1403, 1061)
OUT, IN, RCM, RCM_WAIT = (1411, 1412, 1413), (2511, 2512, 2513), (1414, 1415, 1416), (2523, 2524, 2525)
PAYABLES = (1301, 1302, 1303, 1304)
TDS_KINDS = {"Contractors": 1421, "Professional fees": 1422, "Technical services": 1422, "Directors' fees": 1422, "Rent": 1423, "Rent of machinery": 1423, "Commission": 1426, "Interest": 1427, "Goods": 1428, "Others": 1425}
BY_BILL = (CUSTOMERS, RETENTION, CUST_ADVANCE, VEND_ADVANCE, SUB_ADVANCE, SUB_RETENTION, *PAYABLES)      # posted only by documents
MONEY = "2401, 2402, 2403"


# ------------------------------------------------------------------ sums
def share(total, weights):
    """Splits whole paise in proportion, losing none. {key: weight} in, {key: paise} out."""
    whole = sum(weights.values())
    if not whole:
        if total and not weights:
            raise ValueError("No basis for apportionment")
        first = next(iter(weights), None)
        return {k: total if k == first else 0 for k in weights}
    out, used, run = {}, 0, 0
    for k, w in weights.items():
        run += w
        upto = int((Decimal(total) * run / whole).to_integral_value(rounding="ROUND_HALF_UP"))
        out[k], used = upto - used, upto
    return out


def gst(rows, intra):
    """Tax on [(taxable paise, rate)], worked out once for each rate. Returns cgst, sgst, igst and the split by rate."""
    by = {}
    for amount, rate in rows:
        k = f"{to_dec(rate):f}"
        by[k] = by.get(k, 0) + amount
    c = s = i = 0
    table = []
    for rate, base in sorted(by.items(), key=lambda x: to_dec(x[0])):
        if intra:
            half = int((Decimal(base) * to_dec(rate) / 200).to_integral_value(rounding="ROUND_HALF_UP"))
            a = (half, half, 0)
        else:
            a = (0, 0, int((Decimal(base) * to_dec(rate) / 100).to_integral_value(rounding="ROUND_HALF_UP")))
        c, s, i = c + a[0], s + a[1], i + a[2]
        table.append({"rate": rate, "base": base, "cgst": a[0], "sgst": a[1], "igst": a[2]})
    return c, s, i, table


def to_rupee(paise):
    """(rounding needed, whole-rupee amount)"""
    whole = int((Decimal(paise) / 100).to_integral_value(rounding="ROUND_HALF_UP")) * 100
    return whole - paise, whole


def money_in(v, label, need=True, low=0):
    """Rupees typed by a person, as paise."""
    d = to_dec(v, Decimal(0) if str(v or "").strip() == "" else None)
    if d is None or d != d.quantize(Decimal("0.01")) or abs(d) > Decimal("1e10"):
        raise Problem(f"{label}: enter an amount in rupees, with at most 2 decimals.")
    p = int(r2(d) * 100)
    if need and not p:
        raise Problem(f"{label} is needed.")
    if low is not None and p < low:
        raise Problem(f"{label} cannot be below zero.")
    return p


# ------------------------------------------------------------------ posting
def ln(account, line, amount, project=None, party=None, doc=None):
    return {"account": account, "line": line, "amount": amount, "project_id": project, "party_kind": party[0] if party else "", "party_id": party[1] if party else None,
            "doc_kind": doc[0] if doc else "", "doc_id": doc[1] if doc else None}


def open_day(con, dated):
    to = get_setting(con, "books")["locked_to"]
    if to and dated <= to:
        raise Problem(f"The books are closed up to {show_date(to)}. Use a later date, or ask the Owner to reopen the month.")
    return dated


def post(con, user, kind, ref_id, dated, note, lines, reverses=None):
    """Writes one entry. Call inside tx(), with the document it belongs to, so both are saved or neither."""
    open_day(con, dated)
    chart = {r["code"]: r for r in con.execute("SELECT * FROM accounts")}
    got = {}
    for x in lines:
        if not x["amount"]:
            continue
        a = chart.get(x["account"])
        if not a:
            raise Problem(f"Account {x['account']} is not in the chart of accounts.")
        if not a["active"]:
            raise Problem(f"{a['name']} is inactive in the chart of accounts.")
        if a["split"] == "company":
            x = {**x, "line": HQ}
        elif x["line"] not in (LINES if a["split"] == "line" and a["grp"] != "Balance sheet" else ALL):   # an office bill is owed by the Company
            raise Problem(f"{a['name']} needs a service line.")
        k = tuple(x[f] for f in ("account", "line", "project_id", "party_kind", "party_id", "doc_kind", "doc_id"))
        got[k] = got.get(k, 0) + x["amount"]
    if any(k[0] in RCM for k in got):
        _hold_rcm(con, got)
    rows = [(*k, v) for k, v in got.items() if v]
    if not rows:
        return None
    if sum(r[-1] for r in rows):
        raise ValueError(f"Entry for {kind} {ref_id} does not balance by {sum(r[-1] for r in rows)}")
    pc = con.ids.no if con.ids else None                         # with several PCs each has journal numbers and a chain of seals of its own, because none of them waits for the others
    no, at = next_number(con, "entry", dated, pc), now()
    last = con.execute("SELECT seal FROM entries WHERE id < ? ORDER BY id DESC LIMIT 1", (1 << 32,)).fetchone() if pc is None else con.execute("SELECT seal FROM entries WHERE id >= ? AND (id >> 10 & 511) = ? ORDER BY id DESC LIMIT 1", (1 << 32, pc)).fetchone()
    head = [no, dated, kind, ref_id, note[:300], reverses, user["id"], user["name"], at]
    eid = con.execute("INSERT INTO entries (number, dated, kind, ref_id, note, reverses, user_id, who, at, seal) VALUES (?,?,?,?,?,?,?,?,?,?)", (*head, _seal(last[0] if last else "", head, rows))).lastrowid
    con.executemany("INSERT INTO entry_lines (entry_id, account, line, project_id, party_kind, party_id, doc_kind, doc_id, amount) VALUES (?,?,?,?,?,?,?,?,?)", [(eid, *r) for r in rows])
    return eid


def _hold_rcm(con, got):
    """ITC on reverse charge can be used only after the tax is paid in cash (section 16(2)(c)). As much of it as the tax still payable stands under Pending Payment; paying the tax moves it to Input CGST, SGST or IGST."""
    bal = {r[0]: r[1] for r in con.execute(f"SELECT account, SUM(amount) FROM entry_lines WHERE account IN ({','.join(map(str, RCM + RCM_WAIT))}) GROUP BY 1")}  # noqa: S608 - fixed codes
    for owe, use, wait in zip(RCM, IN, RCM_WAIT, strict=True):
        after = {a: bal.get(a, 0) + sum(v for k, v in got.items() if k[0] == a) for a in (owe, wait)}
        move = max(0, -after[owe]) - after[wait]
        if move:
            for a, v in ((wait, move), (use, -move)):
                k = (a, HQ, None, "", None, "", None)
                got[k] = got.get(k, 0) + v


def _seal(before, head, rows):
    return hashlib.sha256(json.dumps([before, head, [list(r) for r in rows]], ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def broken_seal(con):
    """The first entry that was altered behind Apex's back, or None."""
    before, lines = {}, {}
    for r in con.execute("SELECT entry_id, account, line, project_id, party_kind, party_id, doc_kind, doc_id, amount FROM entry_lines ORDER BY id"):
        lines.setdefault(r[0], []).append(tuple(r)[1:])
    for e in con.execute("SELECT * FROM entries ORDER BY id"):
        head = [e[k] for k in ("number", "dated", "kind", "ref_id", "note", "reverses", "user_id", "who", "at")]
        pc = maker(e["id"])
        if _seal(before.get(pc, ""), head, lines.pop(e["id"], [])) != e["seal"]:
            return e["number"]
        before[pc] = e["seal"]
    return "a statement line with no entry" if lines else None


def _undo(con, user, eid, dated, note):
    e = one(con, "entries", eid, "entry")
    if con.execute("SELECT 1 FROM entries WHERE reverses = ?", (eid,)).fetchone():
        raise Problem(f"{e['number']} is already reversed.")
    if con.execute("SELECT 1 FROM bank_lines b JOIN entry_lines l ON l.id = b.entry_line_id WHERE l.entry_id = ?", (eid,)).fetchone():
        raise Problem(f"{e['number']} is reconciled with the bank statement. Cancel the reconciliation first.")
    if dated < e["dated"]:
        raise Problem(f"The reversal cannot be dated before {show_date(e['dated'])}.")
    rows = con.execute("SELECT * FROM entry_lines WHERE entry_id = ?", (eid,)).fetchall()
    return post(con, user, e["kind"], e["ref_id"], dated, note, [{**{k: r[k] for k in ("account", "line", "project_id", "party_kind", "party_id", "doc_kind", "doc_id")}, "amount": -r["amount"]} for r in rows], reverses=eid)


def undo_document(con, user, kind, ref_id, dated, note):
    for (eid,) in con.execute("SELECT id FROM entries WHERE kind = ? AND ref_id = ? AND reverses IS NULL AND id NOT IN (SELECT reverses FROM entries WHERE reverses IS NOT NULL)", (kind, ref_id)).fetchall():
        _undo(con, user, eid, dated, note)


def level_advances(con, user, kind, ref_id, dated, party_kind, party_id):
    """After a reversal, an advance can be short on one service line and over on another of the same project. This moves the difference, so no line is below zero."""
    sign, held = (-1 if party_kind == "customer" else 1), {}
    for r in con.execute("SELECT account, project_id, doc_id, line, SUM(amount) v FROM entry_lines WHERE party_kind = ? AND party_id = ? AND account IN (?, ?, ?) GROUP BY 1, 2, 3, 4 ORDER BY 1, 2, 3, 4", (party_kind, party_id, CUST_ADVANCE, VEND_ADVANCE, SUB_ADVANCE)):
        held.setdefault((r["account"], r["project_id"], r["doc_id"]), {})[r["line"]] = sign * r["v"]
    out = []
    for (acct, pid, doc), by in held.items():
        short, over = -sum(v for v in by.values() if v < 0), {k: v for k, v in by.items() if v > 0}
        if short and sum(over.values()) >= short:
            move = {k: -v for k, v in share(short, over).items()} | {k: -v for k, v in by.items() if v < 0}
            out += [ln(acct, k, sign * v, pid, (party_kind, party_id), ("advance", doc)) for k, v in move.items()]
    if out:
        post(con, user, kind, ref_id, dated, "Advance moved between service lines after a reversal", out)


def owed(con, doc_kind, doc_id, accounts):
    """What is still open on one document, by (service line, account). Read from the ledger, so it is always true."""
    q = ",".join("?" * len(accounts))
    return {(r[0], r[1]): r[2] for r in con.execute(f"SELECT line, account, SUM(amount) FROM entry_lines WHERE doc_kind = ? AND doc_id = ? AND account IN ({q}) GROUP BY line, account HAVING SUM(amount) <> 0 "  # noqa: S608 - only question marks are joined
                                                    "ORDER BY line, account", (doc_kind, doc_id, *accounts))}  # noqa: S608 - only question marks are joined


# ------------------------------------------------------------------ journals typed by a person
def journal(con, user, f, rows):
    dated, note = day(f.get("dated"), "Date"), text(f.get("note"), "Narration", 300, need=True)
    if dated > today():
        raise Problem("Date cannot be in the future.")
    opening = f.get("opening") == "yes"
    if opening and not can(user, "books.reopen"):
        raise Problem("Only the Owner can enter opening balances.")
    lines, cash = [], 0
    for i, r in enumerate(rows, 1):
        dr, cr = money_in(r.get("dr"), f"Row {i}, debit", need=False), money_in(r.get("cr"), f"Row {i}, credit", need=False)
        if not dr and not cr and not r.get("account"):
            continue
        if bool(dr) == bool(cr):
            raise Problem(f"Row {i}: fill in either the debit or the credit.")
        code = as_id(r.get("account"), f"Row {i}, account")
        party = doc = None
        if code in (CUSTOMERS, *PAYABLES) and opening:
            pk = "customer" if code == CUSTOMERS else "vendor"
            who = one(con, pk + "s", as_id(r.get(pk + "_id"), f"Row {i}, {pk}"), pk)
            party, doc = (pk, who["id"]), (pk[0] + "opening", who["id"])
        elif code in BY_BILL:
            raise Problem(f"Row {i}: customers and vendors are posted from their bills and payments, so that every amount is supported by a bill.")
        cash += code in (2401, 2402, 2403)
        pid = as_id(r["project_id"], f"Row {i}, project") if r.get("project_id") else None
        lines.append(ln(code, choice(r.get("line") or HQ, ALL, f"Row {i}, service line"), dr - cr, pid, party, doc))
    if cash and cash != len(lines) and not opening:
        raise Problem("Receipts and payments are recorded under Receipts and Payments. A journal can only transfer funds between the company's own accounts.")
    if len(lines) < 2:
        raise Problem("An entry needs at least two rows.")
    gap = sum(x["amount"] for x in lines)
    if gap:
        raise Problem(f"Debits and credits differ by {abs(gap) / 100:.2f}. They must be equal.")
    with tx(con):
        eid = post(con, user, "journal", None, dated, ("Opening balances: " if opening else "") + note, lines)
        if not eid:
            raise Problem("These rows net to nil. There is no entry to post.")
        log(con, user, "entry", eid, "Entered", note)
        if f.get("reverse") == "yes":
            nxt = (date.fromisoformat(dated).replace(day=1) + timedelta(days=32)).replace(day=1).isoformat()
            _undo(con, user, eid, nxt, f"Reversal: {note}")
    return eid


def reverse(con, user, eid, f):
    why, dated = text(f.get("reason"), "Reason", 200, need=True), day(f.get("dated") or today(), "Date")
    if dated > today():
        raise Problem("Date cannot be in the future.")
    with tx(con):
        e = one(con, "entries", eid, "entry")
        if e["kind"] != "journal" or e["reverses"]:
            raise Problem("Correct this from its source document, so that the document and the books agree.")
        for k, i in con.execute("SELECT DISTINCT doc_kind, doc_id FROM entry_lines WHERE entry_id = ? AND doc_kind IN ('copening', 'vopening')", (eid,)).fetchall():
            if con.execute("SELECT 1 FROM money_for x JOIN moneys m ON m.id = x.money_id WHERE x.doc_kind = ? AND x.doc_id = ? AND m.status <> 'Reversed'", (k, i)).fetchone():
                raise Problem("A receipt or payment is recorded against this opening balance. Reverse that first.")
        if e["note"].startswith("Opening balances: ") and not can(user, "books.reopen"):
            raise Problem("Only the Owner can reverse opening balances.")
        new = _undo(con, user, eid, dated, f"Reversal of {e['number']}: {why}")
        log(con, user, "entry", eid, "Reversed", why)
    return new


# ------------------------------------------------------------------ closing a month
def month_end(con, upto):
    """What the month-end entry would say: work done and not billed, billed ahead, and goods received with no bill."""
    from . import bill, buy, tax
    out = tax.tds_month_end(con, upto)
    # sales without an order have no measured work to compare with: what is billed there is earned
    for p in con.execute("SELECT * FROM projects WHERE status NOT IN ('Direct', 'Cancelled') AND (status <> 'Closed' OR EXISTS (SELECT 1 FROM history h WHERE h.kind = 'project' AND h.ref_id = projects.id AND h.action = 'Closed' AND h.at > ?)) ORDER BY id", (upto + "~",)).fetchall():
        for line, (done, billed) in bill.done_and_billed(con, p["id"], upto).items():
            if done > billed:
                out.append({"what": "Unbilled revenue", "of": p["title"], "line": line, "amount": done - billed, "lines": [ln(UNBILLED, line, done - billed, p["id"]), ln(WIP_CHANGE, line, billed - done, p["id"])]})
            elif billed > done:
                out.append({"what": "Unearned revenue", "of": p["title"], "line": line, "amount": billed - done, "lines": [ln(WIP_CHANGE, line, billed - done, p["id"]), ln(AHEAD, line, done - billed, p["id"])]})
    for r in buy.received_not_billed(con, upto):
        out.append({"what": "Goods received but not invoiced", "of": f"{r['vendor']}, {r['number']}", "line": r["line"], "amount": r["amount"],
                    "lines": [ln(r["account"], r["line"], r["amount"], r["project_id"]), ln(NOT_BILLED, r["line"], -r["amount"], r["project_id"], ("vendor", r["vendor_id"]))]})
    return out


def month_gap(con, upto):
    """What the month-end entry still has to say: what is true now, less any entry already made for that day. (rows to show, lines to post)"""
    rows, keys = month_end(con, upto), ("account", "line", "project_id", "party_kind", "party_id", "doc_kind", "doc_id")
    want = {}
    for x in (x for r in rows for x in r["lines"]):
        k = tuple(x[f] for f in keys)
        want[k] = want.get(k, 0) + x["amount"]
    for r in con.execute(f"SELECT {', '.join('l.' + k for k in keys)}, l.amount FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE e.kind = 'month_end' AND e.dated = ? AND e.reverses IS NULL", (upto,)):  # noqa: S608 - fixed names
        k = tuple(r)[:-1]
        want[k] = want.get(k, 0) - r["amount"]
    return rows, [{**dict(zip(keys, k, strict=True)), "amount": v} for k, v in want.items() if v]


def _month_of(v):
    d = date.fromisoformat(day(v, "Month end"))
    last = (d.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    if d != last:
        raise Problem("Choose the last day of a month.")
    return d


def post_month_end(con, user, f):
    d = _month_of(f.get("upto"))
    if d.isoformat() > today():
        raise Problem("That month has not ended.")
    with tx(con):
        open_day(con, d.isoformat())
        eid = post(con, user, "month_end", None, d.isoformat(), f"Month end, {d:%B %Y}", month_gap(con, d.isoformat())[1])
        if eid:
            _undo(con, user, eid, (d + timedelta(days=1)).isoformat(), f"Month end reversed, {d:%B %Y}")
            log(con, user, "entry", eid, "Entered", f"Month end, {d:%B %Y}")
    return eid


def before_close(con, upto):
    """What must be right before a month is closed (P4)."""
    out = []
    n = con.execute("SELECT COALESCE(SUM(l.amount), 0) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE l.account = ? AND e.dated <= ?", (SUSPENSE, upto)).fetchone()[0]
    if n:
        out.append(f"Suspense holds {inr(abs(n))}. Transfer it to the correct account.")
    for r in con.execute("SELECT number, problem FROM mirror WHERE problem <> '' ORDER BY at LIMIT 5").fetchall():
        out.append(f"{r['number']} is saved but not posted to the accounts: {r['problem']}")
    n = con.execute("SELECT COUNT(*) FROM vbills WHERE status = 'Waiting For Approval' AND bill_date <= ?", (upto,)).fetchone()[0]
    if n:
        out.append(f"{n} vendor bill{'s are' if n > 1 else ' is'} pending approval.")
    n = con.execute("SELECT COUNT(*) FROM moneys WHERE status = 'Waiting For Approval' AND dated <= ?", (upto,)).fetchone()[0]
    if n:
        out.append(f"{n} payment{'s are' if n > 1 else ' is'} pending approval.")
    n = con.execute("SELECT COUNT(*) FROM expenses WHERE status = 'Waiting For Approval' AND dated <= ?", (upto,)).fetchone()[0]
    if n:
        out.append(f"{n} site expense{'s are' if n > 1 else ' is'} pending approval.")
    n = con.execute("SELECT COUNT(*) FROM bank_lines WHERE entry_line_id IS NULL AND day <= ?", (upto,)).fetchone()[0]
    if n:
        out.append(f"{n} bank statement line{'s are' if n > 1 else ' is'} not matched.")
    if month_gap(con, upto)[1]:
        made = con.execute("SELECT 1 FROM entries WHERE kind = 'month_end' AND dated = ? AND reverses IS NULL", (upto,)).fetchone()
        out.append("Transactions changed after the month-end entry. Post it again; only the difference is posted." if made else "The month-end entry is not posted.")
    bad = broken_seal(con)
    if bad:
        out.append(f"Entry {bad} was altered outside Apex. Do not close. Restore the last good backup.")
    return out


def close(con, user, f):
    d = _month_of(f.get("upto"))
    if d.isoformat() > today():
        raise Problem("That month has not ended.")
    with tx(con):
        old = get_setting(con, "books")["locked_to"]
        if old and d.isoformat() <= old:
            raise Problem(f"The books are already closed up to {show_date(old)}.")
        stop = before_close(con, d.isoformat())
        if stop:
            raise Problem("Not closed. " + " ".join(stop))
        put_setting(con, user, "books", {"locked_to": d.isoformat()})
        log(con, user, "books", 0, "Closed", f"Up to {show_date(d.isoformat())}")


def reopen(con, user, f):
    why = text(f.get("reason"), "Reason", 300, need=True)
    with tx(con):
        old = get_setting(con, "books")["locked_to"]
        if not old:
            raise Problem("No month is closed.")
        back = (date.fromisoformat(old).replace(day=1) - timedelta(days=1)).isoformat()
        if not con.execute("SELECT 1 FROM entries WHERE dated <= ?", (back,)).fetchone():
            back = ""                                             # it was the first month ever closed, so nothing stays closed
        put_setting(con, user, "books", {"locked_to": back})
        log(con, user, "books", 0, "Reopened", f"{show_date(old)[3:]}: {why}")


# ------------------------------------------------------------------ bank statement
def read_statement(con, user, account, rows):
    """rows: [(day, text, ref, paise)]. Reading the same statement twice adds nothing."""
    account = choice(int(as_id(account, "Bank account")), (2401, 2402, 2403), "Bank account")
    new, seen = 0, {}
    with tx(con):
        for d, t, ref, amt in rows:
            k = (d, t, ref, amt)
            seen[k] = seen.get(k, 0) + 1
            new += con.execute("INSERT OR IGNORE INTO bank_lines (account, day, text, ref, amount, same) VALUES (?,?,?,?,?,?)", (account, *k, seen[k])).rowcount
        found = _match(con, account)
        log(con, user, "books", 0, "Bank statement imported", f"{new} new lines, {found} reconciled automatically")
    return new, found


def _match(con, account):
    """Matches only where one entry and one statement line fit each other and nothing else does."""
    n = 0
    free = con.execute("SELECT l.id, l.amount, e.dated, COALESCE(m.ref, '') ref FROM entry_lines l JOIN entries e ON e.id = l.entry_id LEFT JOIN moneys m ON e.kind = 'money' AND m.id = e.ref_id "
                       "WHERE l.account = ? AND l.id NOT IN (SELECT entry_line_id FROM bank_lines WHERE entry_line_id IS NOT NULL) AND e.reverses IS NULL "
                       "AND e.id NOT IN (SELECT reverses FROM entries WHERE reverses IS NOT NULL)", (account,)).fetchall()
    open_ = con.execute("SELECT * FROM bank_lines WHERE account = ? AND entry_line_id IS NULL AND day > ?", (account, get_setting(con, "books")["locked_to"] or "")).fetchall()      # a closed month stays as it was agreed with the bank
    same, day_no = {}, lambda s: date.fromisoformat(s).toordinal()
    for x in free:
        same.setdefault(x["amount"], []).append((day_no(x["dated"]), x))
    fits = {b["id"]: [x for n_, x in same.get(b["amount"], ()) if abs(n_ - day_no(b["day"])) <= 7] for b in open_}
    wanted = Counter(x["id"] for v in fits.values() for x in v)
    for b in open_:
        by_ref = [x for x in fits[b["id"]] if len(x["ref"]) > 4 and x["ref"].lower() in (b["text"] + " " + b["ref"]).lower()]
        cand = by_ref if len(by_ref) == 1 else fits[b["id"]]
        if len(cand) == 1 and (by_ref or wanted[cand[0]["id"]] == 1):
            n += con.execute("UPDATE OR IGNORE bank_lines SET entry_line_id = ?, matched_by = 'Apex' WHERE id = ?", (cand[0]["id"], b["id"])).rowcount
    return n


def match(con, user, bid, entry_line):
    with tx(con):
        b = one(con, "bank_lines", bid, "statement line")
        open_day(con, b["day"])                                   # a closed month stays as it was agreed with the bank
        if not entry_line:
            con.execute("UPDATE bank_lines SET entry_line_id = NULL, matched_by = '' WHERE id = ?", (bid,))
            return
        x = one(con, "entry_lines", as_id(entry_line, "Entry"), "entry")
        if b["entry_line_id"] or con.execute("SELECT 1 FROM bank_lines WHERE entry_line_id = ?", (x["id"],)).fetchone():
            raise Problem("One of these is already reconciled.")
        if x["account"] != b["account"] or x["amount"] != b["amount"]:
            raise Problem("The amounts are different, so they cannot be the same payment.")
        if con.execute("SELECT 1 FROM entries WHERE (id = :e AND reverses IS NOT NULL) OR reverses = :e", {"e": x["entry_id"]}).fetchone():
            raise Problem("That entry was reversed, so it is not a payment any more.")
        con.execute("UPDATE bank_lines SET entry_line_id = ?, matched_by = ? WHERE id = ?", (x["id"], user["name"], bid))


def from_statement(con, user, bid, f):
    """Bank charges, interest and the like: made straight from the statement line, and matched with it."""
    code, line = as_id(f.get("account"), "Account"), choice(f.get("line") or HQ, ALL, "Service line")
    if code in (*BY_BILL, CASH, BANK, 2403):
        raise Problem("Record customer receipts and vendor payments under Receipts or Payments, then reconcile them here.")
    with tx(con):
        b = one(con, "bank_lines", bid, "statement line")
        if b["entry_line_id"]:
            raise Problem("This line is already reconciled.")
        if not b["amount"]:
            raise Problem("This line has no amount, so there is nothing to enter.")
        note = text(f.get("note"), "Note", 200) or b["text"][:200]
        eid = post(con, user, "journal", None, b["day"], note, [ln(b["account"], HQ, b["amount"]), ln(code, line, -b["amount"])])
        x = con.execute("SELECT id FROM entry_lines WHERE entry_id = ? AND account = ?", (eid, b["account"])).fetchone()[0]
        con.execute("UPDATE bank_lines SET entry_line_id = ?, matched_by = ? WHERE id = ?", (x, user["name"], bid))
        log(con, user, "entry", eid, "Entered", f"From the bank statement: {note}")
    return eid


# ------------------------------------------------------------------ reports: every figure is read from the entries
def year_start(d):
    y = int(d[:4]) - (d[5:7] < "04")
    return f"{y}-04-01"


def totals(con, since, upto, project=None):
    """{account: {line: paise}} between two dates."""
    out = {}
    one_project = " AND l.project_id = ?" if project is not None else ""          # its own words, so that the index of the project is used
    for r in con.execute("SELECT l.account, l.line, SUM(l.amount) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE e.dated BETWEEN ? AND ?" + one_project + " GROUP BY l.account, l.line",  # noqa: S608 - fixed words
                         (since, upto, *([project] if one_project else []))):
        if r[2]:
            out.setdefault(r[0], {})[r[1]] = r[2]
    return out


def chart(con):
    return {r["code"]: dict(r) for r in con.execute("SELECT * FROM accounts ORDER BY code")}


def trial_balance(con, upto):
    """Balance sheet accounts since the start, income and cost since 1 April. Earlier profit is shown in Retained Earnings."""
    c, start = chart(con), year_start(upto)
    before = (date.fromisoformat(start) - timedelta(days=1)).isoformat()
    all_, old = totals(con, "0000", upto), totals(con, "0000", before)
    rows, past = [], 0
    for code, a in c.items():
        t = dict(all_.get(code, {}))
        if a["grp"] != "Balance sheet":
            for k, v in old.get(code, {}).items():
                t[k] = t.get(k, 0) - v
                past += v
        rows.append({"code": code, "name": a["name"], "head": a["head"], "grp": a["grp"], "type": a["type"], "by": t, "total": sum(t.values())})
    for r in rows:
        if r["code"] == EARNINGS and past:
            r["by"][HQ] = r["by"].get(HQ, 0) + past
            r["total"] += past
    return [r for r in rows if r["total"] or any(r["by"].values())]


GROUPS = [("Revenue", ["Revenue"]), ("Direct cost", ["Materials", "Subcontract", "Site costs"]), ("Line overheads", ["Line overheads"]), ("Other income", ["Other income"]), ("Shared costs", ["Shared costs"]), ("Tax", ["Tax"])]


def results(con, since, upto):
    """Profit by service line, in paise. Income is above zero, costs below."""
    c, t = chart(con), totals(con, since, upto)
    rows, run = [], dict.fromkeys(ALL, 0)
    for head, grps in GROUPS:
        for g in grps:
            by = dict.fromkeys(ALL, 0)
            for code, lines in t.items():
                if c[code]["grp"] == g:
                    for k, v in lines.items():
                        by[k] -= v
            rows.append({"name": g, "by": by, "total": sum(by.values()), "sum": False})
            for k in ALL:
                run[k] += by[k]
        after = {"Direct cost": "Gross margin", "Line overheads": "Service line result", "Shared costs": "Profit before tax", "Tax": "Profit after tax"}.get(head)
        if after:
            rows.append({"name": after, "by": dict(run), "total": sum(run.values()), "sum": True})
    return rows


SHEET = [("Equity and liabilities", [("Shareholders' funds", ["Share Capital", "Reserves and Surplus"]), ("Share application money", ["Share Application Money"]), ("Non-current liabilities", ["Long-Term Borrowings", "Other Long-Term Liabilities", "Long-Term Provisions"]),
                                     ("Current liabilities", ["Short-Term Borrowings", "Trade Payables: Micro and Small", "Trade Payables: Others", "Other Current Liabilities", "Short-Term Provisions"])]),
         ("Assets", [("Non-current assets", ["Property, Plant and Equipment", "Intangible Assets", "Capital Work in Progress", "Deferred Tax (Net)", "Long-Term Loans and Advances", "Other Non-Current Assets"]),
                     ("Current assets", ["Inventories", "Trade Receivables", "Cash and Bank Balances", "Short-Term Loans and Advances", "Other Current Assets"])])]


def balance_sheet(con, upto):
    heads = {}
    for r in trial_balance(con, upto):
        k = r["head"] if r["grp"] == "Balance sheet" else "Reserves and Surplus"
        heads[k] = heads.get(k, 0) + r["total"]
    out = []
    for side, blocks in SHEET:
        sign, whole, rows = (1 if side == "Assets" else -1), 0, []
        for name, hs in blocks:
            sub = [(h, sign * heads.get(h, 0)) for h in hs]
            rows.append((name, sub, sum(v for _, v in sub)))
            whole += rows[-1][2]
        out.append((side, rows, whole))
    return out


def ledger(con, code, since, upto, line="", project=None, party=None):
    w, a = "l.account = ? AND (? = '' OR l.line = ?) AND (? IS NULL OR l.project_id = ?) AND (? IS NULL OR (l.party_kind = ? AND l.party_id = ?))", (code, line, line, project, project, party and party[0], party and party[0], party and party[1])
    start = con.execute(f"SELECT COALESCE(SUM(l.amount), 0) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE {w} AND e.dated < ?", (*a, since)).fetchone()[0]  # noqa: S608 - fixed text
    rows, run = [], start
    for r in con.execute(f"SELECT e.id eid, e.number, e.dated, e.kind, e.ref_id, e.note, l.line, l.amount, p.number proj FROM entry_lines l JOIN entries e ON e.id = l.entry_id LEFT JOIN projects p ON p.id = l.project_id "  # noqa: S608 - fixed text
                         f"WHERE {w} AND e.dated BETWEEN ? AND ? ORDER BY e.dated, e.id, l.id LIMIT 5000", (*a, since, upto)):
        run += r["amount"]
        rows.append({**dict(r), "balance": run})
    return start, rows


B2C_LARGE = 1_00_000_00       # an inter-state invoice above this to an unregistered customer is listed by itself in GSTR-1 (Notification 12/2024-Central Tax)


def gst_report(con, since, upto):
    """Figures for GSTR-1 and GSTR-3B. Filing stays on the GST portal."""
    out = {"b2b": [], "b2c": {}, "b2cl": [], "notes": [], "hsn": {}, "out": [0, 0, 0, 0], "credit": [0, 0, 0], "wait": [0, 0, 0], "rcm": [0, 0, 0, 0], "by_customer": 0}
    for v in con.execute("SELECT * FROM invoices WHERE status = 'Issued' AND dated BETWEEN ? AND ? ORDER BY number", (since, upto)).fetchall():
        c, sign = json.loads(v["customer"]), -1 if v["kind"] == "Credit Note" else 1
        lines = con.execute("SELECT * FROM invoice_lines WHERE invoice_id = ? ORDER BY pos", (v["id"],)).fetchall()
        _, _, _, table = gst([(x["amount"], x["gst_pct"]) for x in lines], not v["igst"])
        if v["reverse_charge"]:                                   # the recipient pays the tax: table 4B of GSTR-1, and no output GST here
            table = [{**t, "cgst": 0, "sgst": 0, "igst": 0} for t in table]
            out["by_customer"] += sign * v["taxable"]
        else:
            for i, k in enumerate(("taxable", "cgst", "sgst", "igst")):
                out["out"][i] += sign * v[k]
        for x in lines:
            h = out["hsn"].setdefault((x["hsn"], x["unit"], f"{to_dec(x['gst_pct']).normalize():f}"), [Decimal(0), 0])
            h[0] += sign * to_dec(x["qty"])
            h[1] += sign * x["amount"]
        of = v if sign > 0 else con.execute("SELECT * FROM invoices WHERE id = ?", (v["against_id"],)).fetchone() or v
        large = bool(of["igst"]) and of["grand"] > B2C_LARGE
        if sign < 0 and (c["gstin"] or large):
            out["notes"].append((v, c, table))
        elif c["gstin"]:
            out["b2b"].append((v, c, table))
        elif large:
            out["b2cl"].append((v, c, table))
        else:
            for t in table:
                b = out["b2c"].setdefault((c.get("pos") or c["state_code"], t["rate"]), [0, 0, 0, 0])
                for i, k in enumerate(("base", "cgst", "sgst", "igst")):
                    b[i] += sign * t[k]                          # a credit note to an unregistered customer lowers these figures
    for r in con.execute("SELECT reverse_charge rc, in_2b, SUM(taxable) t, SUM(cgst) c, SUM(sgst) s, SUM(igst) i FROM vbills WHERE status = 'Posted' AND ((reverse_charge = 0 AND in_2b BETWEEN ? AND ?) OR (reverse_charge = 1 AND bill_date BETWEEN ? AND ?)) GROUP BY rc",
                         (since, upto, since, upto)):
        if r["rc"]:
            out["rcm"] = [r["t"], r["c"], r["s"], r["i"]]
        else:
            out["credit"] = [a + b for a, b in zip(out["credit"], (r["c"], r["s"], r["i"]), strict=True)]
    # a vendor's credit note takes ITC back in its own month, or in the month the bill's credit is taken if that is later
    for r in con.execute("SELECT b.reverse_charge rc, x.amount, x.cgst, x.sgst, x.igst FROM vcredits x JOIN vbills b ON b.id = x.vbill_id WHERE x.status = 'Posted' AND b.status = 'Posted' AND (b.reverse_charge = 1 OR b.in_2b <> '') AND MAX(x.dated, b.in_2b) BETWEEN ? AND ?", (since, upto)):
        if not r["rc"]:
            out["credit"] = [a - r[k] for a, k in zip(out["credit"], ("cgst", "sgst", "igst"), strict=True)]
        else:
            out["rcm"] = [a - r[k] for a, k in zip(out["rcm"], ("amount", "cgst", "sgst", "igst"), strict=True)]
    out["wait"] = list(con.execute("SELECT COALESCE(SUM(cgst), 0), COALESCE(SUM(sgst), 0), COALESCE(SUM(igst), 0) FROM vbills WHERE status = 'Posted' AND reverse_charge = 0 AND (in_2b = '' OR in_2b > ?) AND bill_date <= ?", (upto, upto)).fetchone())
    less = con.execute("SELECT COALESCE(SUM(x.cgst), 0), COALESCE(SUM(x.sgst), 0), COALESCE(SUM(x.igst), 0) FROM vcredits x JOIN vbills b ON b.id = x.vbill_id WHERE x.status = 'Posted' AND b.status = 'Posted' AND b.reverse_charge = 0 AND (b.in_2b = '' OR b.in_2b > ?) AND x.dated <= ?", (upto, upto)).fetchone()
    out["wait"] = [a - b for a, b in zip(out["wait"], less, strict=True)]
    # ITC on reverse charge counts when the tax is paid (_hold_rcm)
    marks = ",".join(map(str, RCM + RCM_WAIT))
    for a, v in con.execute(f"SELECT l.account, SUM(l.amount) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE l.account IN (?, ?, ?) AND e.dated BETWEEN ? AND ? "  # noqa: S608 - fixed codes
                            f"AND EXISTS (SELECT 1 FROM entry_lines x WHERE x.entry_id = e.id AND x.account IN ({marks})) GROUP BY 1", (*IN, since, upto)):
        out["credit"][IN.index(a)] += v
    from . import advance
    out["adv"], out["adv_back"] = advance.of_period(con, since, upto)
    return out


def ages(con, side, upto):
    """Who owes us, or whom we owe, by how late it is. Not due, 1 to 30, 31 to 60, 61 to 90, over 90 days."""
    if side == "customers":
        sql, sign = f"SELECT l.party_id, c.name, i.due, l.doc_id, SUM(l.amount) v FROM entry_lines l JOIN entries e ON e.id = l.entry_id JOIN customers c ON c.id = l.party_id LEFT JOIN invoices i ON i.id = l.doc_id AND l.doc_kind = 'invoice' WHERE l.account = {CUSTOMERS} AND e.dated <= ? GROUP BY l.party_id, l.doc_kind, l.doc_id HAVING v <> 0", 1  # noqa: S608
    else:
        sql, sign = "SELECT l.party_id, v.name, b.due, l.doc_id, SUM(l.amount) v FROM entry_lines l JOIN entries e ON e.id = l.entry_id JOIN vendors v ON v.id = l.party_id LEFT JOIN vbills b ON b.id = l.doc_id AND l.doc_kind = 'vbill' WHERE l.account IN (1301, 1302, 1303, 1304) AND e.dated <= ? GROUP BY l.party_id, l.doc_kind, l.doc_id HAVING SUM(l.amount) <> 0", -1
    out = {}
    for r in con.execute(sql, (upto,)):
        late = (date.fromisoformat(upto) - date.fromisoformat(r["due"] or upto)).days
        i = 0 if late <= 0 else 1 if late <= 30 else 2 if late <= 60 else 3 if late <= 90 else 4
        row = out.setdefault(r["party_id"], {"id": r["party_id"], "name": r["name"], "by": [0] * 5, "total": 0})
        row["by"][i] += sign * r["v"]
        row["total"] += sign * r["v"]
    return sorted(out.values(), key=lambda x: -x["total"])


def cash_now(con):
    return con.execute(f"SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE account IN ({MONEY})").fetchone()[0]  # noqa: S608 - fixed codes


def project_money(con, pid, assets=False):
    """Cost booked and income booked on one project, from the ledger. assets: what an internal project spends on the Company's own assets counts as its cost too."""
    cost = inc = 0
    if assets:
        cost = con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE project_id = ? AND account BETWEEN 2001 AND 2071 AND account NOT IN (2051, 2062)", (pid,)).fetchone()[0]
    for r in con.execute("SELECT a.type, SUM(l.amount) FROM entry_lines l JOIN accounts a ON a.code = l.account WHERE l.project_id = ? AND a.type IN ('Income', 'Expense') GROUP BY a.type", (pid,)):
        cost, inc = (cost + r[1], inc) if r[0] == "Expense" else (cost, -r[1])
    return cost, inc


def save_account(con, user, code, f):
    with tx(con):
        a = one_account(con, code)
        name = text(f.get("name"), "Name", 80, need=True)
        off = f.get("active") != "yes"
        if off and con.execute("SELECT SUM(amount) FROM entry_lines WHERE account = ?", (code,)).fetchone()[0]:
            raise Problem("This account still has a balance, so it cannot be made inactive.")
        if con.execute("SELECT 1 FROM accounts WHERE name = ? COLLATE NOCASE AND code <> ?", (name, code)).fetchone():
            raise Problem("Another account has that name.")
        con.execute("UPDATE accounts SET name = ?, active = ? WHERE code = ?", (name, int(not off), code))
        log(con, user, "account", code, "Changed", f"{a['name']} to {name}" + (", inactive" if off else ""))


def one_account(con, code):
    r = con.execute("SELECT * FROM accounts WHERE code = ?", (code,)).fetchone()
    if not r:
        raise db.Missing("That account was not found.")
    return r


