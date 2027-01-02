"""Billing and money: tax invoices from measured work, credit notes, the e-invoice file, receipts and payments.

An invoice gets its number only when it is issued, so the series has no gaps. After that it never changes: a credit note corrects it.
"""
import json
import re
import textwrap
from datetime import timedelta
from decimal import ROUND_CEILING, ROUND_HALF_UP

from . import advance, books
from .access import can
from .books import CREDITS, CUST_ADVANCE, CUSTOMERS, GST_TDS_IN, HQ, OUT, PAYABLES, RETENTION, ROUND, SUB_ADVANCE, SUB_RETENTION, TDS_IN, VEND_ADVANCE, gst, ln, owed, share, to_rupee
from .db import Problem, get_setting, log, next_number, now, today, tx
from .plan import D, line_weights, live, order_lines, worth
from .rules.calc import D0, D100, STATES, financial_year, to_dec
from .rules.pricing import inr, paise, whole
from .sales import as_id, choice, day, hsn, number, one, same_rev, show_date, text
from .words import official

QR_MOST = 2953                                   # characters in the largest QR code there is

SUPPLIES = {3001: "Supply and installation", 3002: "Goods only", 3003: "Installation only", 3004: "Design and consulting", 3005: "Service or AMC"}
MODES = ["Bank transfer", "Cheque", "UPI", "Card", "Cash"]
ACCOUNTS = (2402, 2403, 2401)
UQC = {"mtr": "MTR", "rmt": "MTR", "box": "BOX", "roll": "ROL", "pair": "PRS", "ltr": "LTR", "sqft": "SQF", "nos.": "NOS", "nos": "NOS", "sq m": "SQM", "sqm": "SQM", "sq ft": "SQF", "metre": "MTR", "rm": "MTR", "m": "MTR", "kg": "KGS", "set": "SET"}
MEANINGS = [
    ("Invoice", "Draft", "In preparation. Not numbered and not posted to the accounts."), ("Invoice", "Issued", "Numbered, posted to the accounts and locked."), ("Invoice", "Cancelled", "Draft withdrawn before issue."),
    ("Payment", "Waiting For Approval", "Above the approval limit. A second person must approve it before payment is released."), ("Payment", "Posted", "Posted to the accounts."), ("Payment", "Reversed", "Recorded in error or dishonoured. The entry is reversed."),
    ("Accounts", "Retention", "Amount withheld from a bill until the end of the defect liability period."), ("Accounts", "Running account (RA) bill", "Running account bill for work measured since the previous bill."), ("Accounts", "Advance", "Amount received before the work is executed, adjusted against later bills."),
]


# ------------------------------------------------------------------ what can be billed
def done_and_billed(con, pid, upto):
    """{service line: (value of measured work, value billed)} on a date, in paise excluding GST."""
    out, done = {}, {}
    for r in con.execute("SELECT order_line_id, qty FROM measures WHERE project_id = ? AND day <= ?", (pid, upto)):
        done[r[0]] = done.get(r[0], D0) + to_dec(r[1])
    for o in con.execute("SELECT * FROM order_lines WHERE project_id = ?", (pid,)):
        if o["id"] in done:
            a = out.setdefault(o["line"], [0, 0])
            a[0] += worth(o, done[o["id"]])
    # a credit note for the rate alone (no quantity) lowers what the work is worth, not how much of it is billed, so it leaves nothing "still to bill"
    for r in con.execute("SELECT l.line, SUM(CASE v.kind WHEN 'Credit Note' THEN -l.amount ELSE l.amount END) FROM invoice_lines l JOIN invoices v ON v.id = l.invoice_id WHERE v.project_id = ? AND v.status = 'Issued' AND v.dated <= ? AND NOT (v.kind = 'Credit Note' AND CAST(l.qty AS REAL) = 0) GROUP BY l.line", (pid, upto)):
        out.setdefault(r[0], [0, 0])[1] += r[1]
    return {k: tuple(v) for k, v in out.items()}


def _lines(con, p, rows, supply):
    """Checked lines. The value of an ordered item is worked out from its running total, so bills always add up to the order."""
    order, out = {o["id"]: o for o in order_lines(con, p["id"])}, []
    for r in rows:
        oid = as_id(r["order_line_id"], "Item") if r.get("order_line_id") else None
        if not str(r.get("qty") or "").strip() or (not oid and not str(r.get("descr") or "").strip()):
            continue
        if not oid:
            raise Problem("Only ordered items can be billed. Record any other item as a variation order first.")
        o = order.get(oid)
        if not o:
            raise Problem("That item is not part of this order.")
        q = to_dec(number(r.get("qty"), f"Item {o['no']}", low=D0))
        if not q:
            continue
        if any(x["order_line_id"] == oid for x in out):
            raise Problem(f"Item {o['no']} is on this bill twice.")
        if o["billed"] + q > o["qty_d"]:
            raise Problem(f"Item {o['no']}: {o['qty_d']:f} ordered and {o['billed']:f} already billed. For additional quantity, record a variation order first.")
        out.append({"order_line_id": oid, "line": o["line"], "account": 3004 if o["line"] == "co" else supply, "descr": f"{o['no']} {o['descr']}"[:4000], "hsn": hsn(r.get("hsn")) or o["hsn"], "unit": o["unit"], "qty": f"{q:f}",
                    "rate": o["rate"], "gst_pct": o["gst_pct"], "amount": worth(o, o["billed"] + q) - worth(o, o["billed"])})
    if not out:
        raise Problem("Enter a quantity against at least one item.")
    return out


def _customer(con, p, pos):
    c = one(con, "customers", p["customer_id"], "customer")
    return {**{k: c[k] for k in ("name", "gstin", "state_code", "address", "city", "pin", "contact", "phone", "email")}, "pos": pos or c["state_code"]}


def _figures(con, cust, lines, ret_pct, advance):
    base = sum(x["amount"] for x in lines)
    if base <= 0:
        raise Problem("The bill value is nil.")
    intra = get_setting(con, "company")["gstin"][:2] == cust["pos"]
    c, s, i, table = gst([(x["amount"], x["gst_pct"]) for x in lines], intra)
    rnd, grand = to_rupee(base + c + s + i)
    ret = whole(base * to_dec(ret_pct) / D100)
    if ret + advance > grand:
        raise Problem("Retention and advance adjustment exceed the bill value.")
    return {"taxable": base, "cgst": c, "sgst": s, "igst": i, "round_off": rnd, "grand": grand, "retention": ret, "advance": advance, "table": table, "to_pay": grand - ret - advance}


def advance_held(con, pid):
    """Customer advances not yet taken off bills, by service line, in paise."""
    return {r[0]: -r[1] for r in con.execute("SELECT line, SUM(amount) FROM entry_lines WHERE account = ? AND project_id = ? GROUP BY line HAVING SUM(amount) < 0", (CUST_ADVANCE, pid))}


def advance_free(con, pid):
    """What a new document can use of the customer's advances: not what a refund that waits for approval will pay back."""
    return sum(advance_held(con, pid).values()) - waiting_on(con, "refund", pid)


def save_invoice(con, user, pid, f, rows, vid=None):
    dated = day(f.get("dated") or today(), "Invoice date")
    if dated > today():
        raise Problem("Invoice date cannot be in the future.")
    pos, supply = choice(f.get("pos"), STATES, "Place of supply"), int(choice(str(f.get("supply") or 3001), [str(k) for k in SUPPLIES], "Nature of supply"))
    ret = number(f.get("retention_pct"), "Retention %", high=to_dec(20), places=2)
    with tx(con):
        p = live(con, pid, ended=True)
        if dated < p["po_date"]:
            raise Problem(f"Invoice date cannot be before the order date, {show_date(p['po_date'])}.")
        lines, cust = _lines(con, p, rows, supply), _customer(con, p, pos)
        adv = books.money_in(f.get("advance"), "Less: Advance adjusted", need=False)
        if adv > advance_free(con, pid):
            raise Problem("The amount exceeds the advance held for this project.")
        t = _figures(con, cust, lines, ret, adv)
        due = day(f.get("due"), "Due date", not_before=dated) if f.get("due") else (D(dated) + timedelta(days=p["pay_days"])).isoformat()
        rdue = day(f.get("retention_due"), "Retention due", need=bool(t["retention"]), not_before=dated)
        vals = (json.dumps(cust), dated, due, text(f.get("note"), "Note", 600), t["taxable"], t["cgst"], t["sgst"], t["igst"], t["round_off"], t["grand"], t["retention"], adv, rdue if t["retention"] else "", str(f.get("retention_pct") or "0").strip())
        if vid:
            v = one(con, "invoices", vid, "invoice")
            same_rev(v, f.get("rev"), "invoice")
            if v["status"] != "Draft" or v["project_id"] != pid or v["kind"] != "Invoice":
                raise Problem("Only a draft can be changed.")
            con.execute("DELETE FROM invoice_lines WHERE invoice_id = ?", (vid,))
            con.execute("UPDATE invoices SET customer=?, dated=?, due=?, note=?, taxable=?, cgst=?, sgst=?, igst=?, round_off=?, grand=?, retention=?, advance=?, retention_due=?, retention_pct=?, rev=rev+1 WHERE id=?", (*vals, vid))
            log(con, user, "invoice", vid, "Saved")
        else:
            vid = con.execute("INSERT INTO invoices (customer, dated, due, note, taxable, cgst, sgst, igst, round_off, grand, retention, advance, retention_due, retention_pct, kind, project_id, status, owner_id, status_at, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,'Invoice',?,'Draft',?,?,?)",
                              (*vals, pid, user["id"], now(), now())).lastrowid
            log(con, user, "invoice", vid, "Started")
        _write_lines(con, vid, lines)
    return vid


def _write_lines(con, vid, lines):
    con.executemany("INSERT INTO invoice_lines (invoice_id, pos, order_line_id, line, account, descr, hsn, unit, qty, rate, gst_pct, amount) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(vid, x.get("pos", i), x["order_line_id"], x["line"], x["account"], x["descr"], x["hsn"], x["unit"], x["qty"], x["rate"], x["gst_pct"], x["amount"]) for i, x in enumerate(lines)])


def lines_of(con, vid):
    return [dict(r) for r in con.execute("SELECT * FROM invoice_lines WHERE invoice_id = ? ORDER BY pos", (vid,))]


def not_ready(con, v, lines):
    """What the law asks for before a tax invoice goes out (P9)."""
    c, out = json.loads(v["customer"]), []
    if not c["address"]:
        out.append("The customer's address is missing.")
    if any(len(x["hsn"]) < 4 for x in lines):
        out.append("Every item needs its HSN or SAC code.")
    if any(not to_dec(x["gst_pct"]) for x in lines):
        out.append("An item has 0% GST. An exempt supply needs a bill of supply, which Apex does not make.")
    if not get_setting(con, "company")["signatory"]:
        out.append("Enter the authorised signatory under Settings, Company & Branding.")
    if v["dated"] > today():
        out.append("The invoice date is in the future.")
    return out


def _number(con, v, kind):
    fy = financial_year(v["dated"])
    last = con.execute("SELECT MAX(dated) FROM invoices WHERE kind = ? AND status = 'Issued'", (v["kind"],)).fetchone()[0]
    if last and last > v["dated"]:
        raise Problem(f"The last {v['kind'].lower()} is dated {show_date(last)}. Numbers must follow the dates, so use that date or later.")
    no = next_number(con, kind, v["dated"])
    if len(no) > 16 or not re.fullmatch(r"[A-Za-z0-9/-]+", no):
        raise Problem(f"The number {no} breaks the GST rule: at most 16 letters, digits, dashes and slashes. Change it under Settings, Document Numbering.")
    return no, fy


def issue(con, user, vid, f):
    with tx(con):
        v = one(con, "invoices", vid, "invoice")
        same_rev(v, f.get("rev"), "invoice")
        if v["status"] != "Draft":
            raise Problem(f"This is already {official(v['status']).lower()}.")
        p = live(con, v["project_id"], ended=True)
        books.open_day(con, v["dated"])
        rows = lines_of(con, vid)
        if v["kind"] == "Invoice":
            old = json.loads(v["customer"])
            lines = _lines(con, p, rows, next((x["account"] for x in rows if x["line"] != "co"), 3001))
            cust = _customer(con, p, old["pos"])
            pct = to_dec(v["retention_pct"]) if v["retention_pct"] else (to_dec(v["retention"]) * 100 / v["taxable"]).quantize(to_dec("0.0001"))
            t = _figures(con, cust, lines, pct, v["advance"])
            if [x["amount"] for x in lines] != [x["amount"] for x in rows] or json.dumps(cust) != v["customer"] or any(t[k] != v[k] for k in ("cgst", "sgst", "igst")):      # the last: the Company's own state was changed
                con.execute("DELETE FROM invoice_lines WHERE invoice_id = ?", (vid,))
                _write_lines(con, vid, lines)
                con.execute("UPDATE invoices SET customer=?, taxable=?, cgst=?, sgst=?, igst=?, round_off=?, grand=?, retention=? WHERE id=?", (json.dumps(cust), t["taxable"], t["cgst"], t["sgst"], t["igst"], t["round_off"], t["grand"], t["retention"], vid))
                v, rows = one(con, "invoices", vid, "invoice"), lines_of(con, vid)
            if v["advance"] > advance_free(con, p["id"]):
                raise Problem("The advance adjusted on this bill exceeds the advance held. Open the draft and correct it.")
        else:
            _credit_room(con, v, rows)
            rnd, grand = _credit_total(con, v["against_id"], rows, v["grand"] - v["round_off"], vid)      # another note may have been issued since this draft
            if grand != v["grand"]:
                con.execute("UPDATE invoices SET round_off = ?, grand = ? WHERE id = ?", (rnd, grand, vid))
                v = one(con, "invoices", vid, "invoice")
        stop = not_ready(con, v, rows)
        if stop:
            raise Problem("Not issued. " + " ".join(stop))
        no, _ = _number(con, v, "invoice" if v["kind"] == "Invoice" else "credit")
        con.execute("UPDATE invoices SET number = ?, status = 'Issued', issued_by = ?, status_at = ?, rev = rev + 1 WHERE id = ?", (no, user["id"], now(), vid))
        (_post_invoice if v["kind"] == "Invoice" else _post_credit)(con, user, p, one(con, "invoices", vid, "invoice"), rows)
        log(con, user, "invoice", vid, "Issued", no)
        log(con, user, "project", p["id"], "Billed" if v["kind"] == "Invoice" else "Credit note", f"{no}, {inr(v['taxable'])} excluding GST")
    return no


def _by_line(rows):
    by = {}
    for x in rows:
        by[x["line"]] = by.get(x["line"], 0) + x["amount"]
    return by


def _post_invoice(con, user, p, v, rows):
    party, by = ("customer", p["customer_id"]), _by_line(rows)
    out = [ln(x["account"], x["line"], -x["amount"], p["id"]) for x in rows]
    out += [ln(a, HQ, -x) for a, x in zip(OUT, (v["cgst"], v["sgst"], v["igst"]), strict=True)] + [ln(ROUND, HQ, -v["round_off"])]
    out += [ln(CUSTOMERS, k, x, p["id"], party, ("invoice", v["id"])) for k, x in share(v["grand"] - v["retention"] - v["advance"], by).items()]
    out += [ln(RETENTION, k, x, p["id"], party, ("retention", v["id"])) for k, x in share(v["retention"], by).items()]
    if v["advance"]:
        out += [ln(CUST_ADVANCE, k, x, p["id"], party, ("advance", p["id"])) for k, x in share(v["advance"], advance_held(con, p["id"])).items()]
    books.post(con, user, "invoice", v["id"], v["dated"], f"Invoice {v['number']}, {p['title']}", out)


# ------------------------------------------------------------------ credit notes
def credited(con, inv_id, but=0):
    """{position on the invoice: (quantity, paise)} already credited."""
    out = {}
    for r in con.execute("SELECT l.pos, l.qty, l.amount FROM invoice_lines l JOIN invoices v ON v.id = l.invoice_id WHERE v.against_id = ? AND v.status = 'Issued' AND v.id <> ?", (inv_id, but)):
        q, a = out.get(r["pos"], (D0, 0))
        out[r["pos"]] = (q + to_dec(r["qty"]), a + r["amount"])
    return out


def _credit_room(con, v, rows):
    old, orig = credited(con, v["against_id"], v["id"]), {x["pos"]: x for x in lines_of(con, v["against_id"])}
    for x in rows:
        q, a = old.get(x["pos"], (D0, 0))
        old[x["pos"]] = q, a = q + to_dec(x["qty"]), a + x["amount"]
        if a > orig[x["pos"]]["amount"] or q > to_dec(orig[x["pos"]]["qty"]):
            raise Problem("The amount exceeds the invoice balance after earlier credit notes.")


def _credit_total(con, inv_id, rows, exact, but=0):
    """(round off, total) of a credit note. Several notes, each rounded to the rupee, never come to more than the invoice, and the one that completes it takes what is left."""
    rnd, grand = to_rupee(exact)
    whole_ = con.execute("SELECT grand FROM invoices WHERE id = ?", (inv_id,)).fetchone()[0]
    left = max(whole_ - con.execute("SELECT COALESCE(SUM(grand), 0) FROM invoices WHERE against_id = ? AND status = 'Issued' AND id <> ?", (inv_id, but)).fetchone()[0], 0)
    done = sum(a for _, a in credited(con, inv_id, but).values()) + sum(x["amount"] for x in rows) == sum(x["amount"] for x in lines_of(con, inv_id))
    return (left - exact, left) if done or grand > left else (rnd, grand)


def save_credit(con, user, inv_id, f, rows):
    """Against one issued invoice. A quantity credits work billed wrongly; an amount alone credits a rate or a deduction."""
    dated, why = day(f.get("dated") or today(), "Date"), text(f.get("note"), "Reason", 300, need=True)
    if dated > today():
        raise Problem("Date cannot be in the future.")
    with tx(con):
        v = one(con, "invoices", inv_id, "invoice")
        if v["kind"] != "Invoice" or v["status"] != "Issued":
            raise Problem("A credit note needs an issued invoice.")
        if dated < v["dated"]:
            raise Problem("A credit note cannot be dated before its invoice.")
        orig, old, out = {x["pos"]: x for x in lines_of(con, inv_id)}, credited(con, inv_id), []
        for r in rows:
            x = next((v_ for k_, v_ in orig.items() if str(k_) == ("" if r.get("pos") is None else str(r["pos"]))), None)      # the first item is number 0
            if not x:
                raise Problem("That item is not on the invoice.")
            q, amt = to_dec(number(r.get("qty"), "Quantity")), books.money_in(r.get("amount"), "Amount", need=False)
            if not q and not amt:
                continue
            if any(o["pos"] == x["pos"] for o in out):
                raise Problem(f"{x['descr'][:50]} appears twice on this credit note. Combine it in one row.")
            q0, a0 = old.get(x["pos"], (D0, 0))
            if q and amt:
                raise Problem("For each item, give a quantity or an amount, not both.")
            if q:
                full = to_dec(x["qty"])
                if q0 + q > full:
                    raise Problem(f"Only {full - q0:f} is left to credit on {x['descr'][:50]}.")
                amt = x["amount"] - a0 if q0 + q == full else min(whole(x["amount"] * q / full), x["amount"] - a0)
                if amt <= 0:
                    raise Problem(f"{x['descr'][:50]}: earlier credit notes already cover its full amount, or this quantity is worth less than a paisa.")
            if a0 + amt > x["amount"] or amt <= 0:
                raise Problem(f"The amount exceeds the balance on {x['descr'][:50]}.")
            out.append({**x, "qty": f"{q:f}", "amount": amt})
        if not out:
            raise Problem("Enter a quantity or an amount against at least one item.")
        cust = json.loads(v["customer"])
        t = _figures(con, cust, out, "0", 0)
        t["round_off"], t["grand"] = _credit_total(con, inv_id, out, t["grand"] - t["round_off"])
        cid = con.execute("INSERT INTO invoices (kind, project_id, against_id, customer, dated, due, note, status, taxable, cgst, sgst, igst, round_off, grand, owner_id, status_at, created_at) VALUES ('Credit Note',?,?,?,?,?,?,'Draft',?,?,?,?,?,?,?,?,?)",
                          (v["project_id"], inv_id, v["customer"], dated, dated, why, t["taxable"], t["cgst"], t["sgst"], t["igst"], t["round_off"], t["grand"], user["id"], now(), now())).lastrowid
        _write_lines(con, cid, out)
        log(con, user, "invoice", cid, "Started", f"Against {v['number']}: {why}")
    return cid


def _post_credit(con, user, p, v, rows):
    party, by = ("customer", p["customer_id"]), _by_line(rows)
    out = [ln(CREDITS, k, x, p["id"]) for k, x in by.items()]
    out += [ln(a, HQ, x) for a, x in zip(OUT, (v["cgst"], v["sgst"], v["igst"]), strict=True)] + [ln(ROUND, HQ, v["round_off"])]
    # it comes off what is still owed on the invoice, then off its retention, and anything already paid becomes an advance
    left = v["grand"]
    for k, a in (("invoice", CUSTOMERS), ("retention", RETENTION)):
        room = {x: r for (x, _), r in owed(con, k, v["against_id"], (a,)).items() if r > 0}
        take = min(left, sum(room.values()))
        out += [ln(a, x, -r, p["id"], party, (k, v["against_id"])) for x, r in share(take, room).items()] if take else []
        left -= take
    out += [ln(CUST_ADVANCE, k, -x, p["id"], party, ("advance", p["id"])) for k, x in share(left, by).items()] if left else []
    books.post(con, user, "invoice", v["id"], v["dated"], f"Credit note {v['number']}, {p['title']}", out)


def drop(con, user, vid, rev):
    with tx(con):
        v = one(con, "invoices", vid, "invoice")
        same_rev(v, rev, "invoice")
        if v["status"] != "Draft":
            raise Problem("An issued invoice cannot be cancelled. Issue a credit note.")
        con.execute("UPDATE invoices SET status = 'Cancelled', status_at = ?, rev = rev + 1 WHERE id = ?", (now(), vid))
        log(con, user, "invoice", vid, "Cancelled")


# ------------------------------------------------------------------ e-invoice
def _rs(p):
    return round(p / 100, 2)


def between_states(v, company, customer):
    """Is it IGST? A bill under reverse charge has no tax on it, so there the two states tell."""
    return bool(v["igst"]) or bool(v["reverse_charge"]) and company["gstin"][:2] != (customer.get("pos") or customer["state_code"])


def einvoice(con, v):
    """The government's INV-01 file, schema 1.1, for upload on an invoice registration portal."""
    if v["status"] != "Issued":
        raise Problem("Issue the invoice first.")
    co, c, rows = get_setting(con, "company"), json.loads(v["customer"]), lines_of(con, v["id"])
    stop = []
    if not c["gstin"]:
        stop.append("The customer has no GSTIN, so no e-invoice is needed")
    for who, x in (("Your company", co), ("The customer", c)):
        if not re.fullmatch(r"[1-9]\d{5}", x.get("pin") or "") or len(x.get("city") or "") < 3:
            stop.append(f"{who} needs a city and a 6-digit PIN code")
    if stop:
        raise Problem(". ".join(stop) + ". Correct it, then create the file again.")
    rc = v["reverse_charge"]                                        # the bill states that tax and does not charge it: the file has it by item and in total, and not in the values
    inter, per = between_states(v, co, c), {}
    for r in {x["gst_pct"] for x in rows}:
        same = {i: x["amount"] for i, x in enumerate(rows) if x["gst_pct"] == r}
        cg, _, ig, _ = gst([(sum(same.values()), r)], not inter)
        one_, two = share(cg, same), share(ig, same)
        for i in same:
            per[i] = (one_[i], two[i])

    def addr(s):
        s = re.sub(r"\s+", " ", s).strip()
        parts = textwrap.wrap(s, 100, break_on_hyphens=False) or [""]      # two lines of 100, broken between words
        if len(parts) > 1 and len(parts[-1]) < 3 and len(parts) == 2:      # the portal wants at least 3 letters on a line
            parts = [s[:97].rstrip(), s[97:].strip()]
        return {"Addr1": parts[0], **({"Addr2": parts[1]} if len(parts) > 1 else {})}
    items = []
    for i, x in enumerate(rows):
        cg, ig = per[i]
        q = (to_dec(x["qty"]) or D100 / D100).quantize(to_dec("0.001"), ROUND_HALF_UP)
        price = (to_dec(x["amount"]) / 100 / (q or 1)).quantize(to_dec("0.001"), ROUND_HALF_UP)
        gross = x["amount"]
        if abs(paise(price * q) - gross) > 100:                       # a price of three decimals does not come to the amount of a large quantity: the next one up, less a discount, does
            price = (to_dec(x["amount"]) / 100 / q).quantize(to_dec("0.001"), ROUND_CEILING)
            gross = paise(price * q)
        items.append({"SlNo": str(i + 1), "PrdDesc": re.sub(r"\s+", " ", x["descr"])[:300], "IsServc": "Y" if x["hsn"].startswith("99") else "N", "HsnCd": x["hsn"], "Qty": float(q), "Unit": UQC.get(x["unit"].lower(), "OTH"),
                      "UnitPrice": float(price), "TotAmt": _rs(gross), "Discount": _rs(gross - x["amount"]), "AssAmt": _rs(x["amount"]), "GstRt": float(to_dec(x["gst_pct"])), "IgstAmt": _rs(ig), "CgstAmt": _rs(cg), "SgstAmt": _rs(cg),
                      "TotItemVal": _rs(x["amount"] + (0 if rc else ig + 2 * cg))})
    cgst, igst = (sum(per[i][k] for i in per) for k in (0, 1)) if rc else (v["cgst"], v["igst"])
    out = {"Version": "1.1", "TranDtls": {"TaxSch": "GST", "SupTyp": "B2B", "RegRev": "Y" if rc else "N", "IgstOnIntra": "N"},
           "DocDtls": {"Typ": "INV" if v["kind"] == "Invoice" else "CRN", "No": v["number"], "Dt": D(v["dated"]).strftime("%d/%m/%Y")},
           "SellerDtls": {"Gstin": co["gstin"], "LglNm": co["name"][:100], **addr(co["address"]), "Loc": co["city"][:50], "Pin": int(co["pin"]), "Stcd": co["gstin"][:2]},
           "BuyerDtls": {"Gstin": c["gstin"], "LglNm": c["name"][:100], "Pos": c["pos"], **addr(c["address"]), "Loc": c["city"][:50], "Pin": int(c["pin"]), "Stcd": c["gstin"][:2]},
           "ItemList": items,
           "ValDtls": {"AssVal": _rs(v["taxable"]), "CgstVal": _rs(cgst), "SgstVal": _rs(cgst if rc else v["sgst"]), "IgstVal": _rs(igst), "Discount": 0, "OthChrg": 0, "RndOffAmt": _rs(v["round_off"]), "TotInvVal": _rs(v["grand"])}}
    if v["against_id"]:
        a = one(con, "invoices", v["against_id"], "invoice")
        out["RefDtls"] = {"PrecDocDtls": [{"InvNo": a["number"], "InvDt": D(a["dated"]).strftime("%d/%m/%Y")}]}
    return [out]


REPLY = 2_000_000                                                  # bytes of an answer file; the pages read one more, so that a longer one is known


def read_reply(con, user, vid, raw, keep=True):
    """Takes the portal's answer file and keeps the invoice's reference number and signed QR code. With keep=False it only checks and returns them."""
    if len(raw) > REPLY:
        raise Problem("This file is too large to be the portal's answer for one invoice.")
    try:
        d = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError):
        raise Problem("This is not the portal's JSON file.") from None
    found = {}

    def walk(x, depth=0):
        if depth > 8 or len(found) > 3:
            return
        if isinstance(x, dict):
            for k, val in x.items():
                key = {"irn": "irn", "ackno": "ack_no", "ackdt": "ack_at", "ackdate": "ack_at", "signedqrcode": "qr"}.get(str(k).lower().replace("_", ""))
                if key and isinstance(val, (str, int)):
                    found.setdefault(key, str(val))
                elif isinstance(val, (dict, list)):
                    walk(val, depth + 1)
                elif isinstance(val, str) and val[:1] in "{[" and depth < 4:
                    try:
                        walk(json.loads(val), depth + 1)
                    except ValueError:
                        continue
        elif isinstance(x, list):
            if len(x) > 1 and depth == 0:
                raise Problem("This file holds several invoices. Download the answer for this one alone.")
            for y in x:
                walk(y, depth + 1)
    walk(d)
    if not re.fullmatch(r"[0-9a-fA-F]{64}", found.get("irn", "")) or len(found.get("qr", "")) < 50:
        raise Problem("The invoice reference number or the QR code is missing in this file.")
    if len(found["qr"]) > QR_MOST:                                  # cut short it could not be read by anyone
        raise Problem("The QR code in this file is longer than a QR code can be. Download the file again from the portal.")
    with tx(con):
        v = one(con, "invoices", vid, "invoice")
        if v["status"] != "Issued":
            raise Problem("Issue the invoice first.")
        if v["irn"]:
            raise Problem("This invoice already has its reference number.")
        if not _names(raw.decode("utf-8-sig"), v["number"]) and not _in_qr(found["qr"], v["number"]):
            raise Problem(f"This file is for another invoice, not {v['number']}.")
        if con.execute("SELECT 1 FROM invoices WHERE irn = ?", (found["irn"].lower(),)).fetchone():
            raise Problem("Another invoice already has this reference number.")
        if not keep:
            return found
        con.execute("UPDATE invoices SET irn = ?, ack_no = ?, ack_at = ?, qr = ?, rev = rev + 1 WHERE id = ?", (found["irn"].lower(), found.get("ack_no", "")[:20], found.get("ack_at", "")[:30], found["qr"], vid))
        log(con, user, "invoice", vid, "E-invoice number added", found["irn"][:16] + "...")
    return found


def _names(text, no):
    """The whole number, so that VA/26-27/0001 is not found inside VA/26-27/00012."""
    return re.search(r"(?<![A-Za-z0-9/-])" + re.escape(no) + r"(?![A-Za-z0-9/-])", text.replace("\\", "")) is not None


def _in_qr(qr, no):
    """The signed QR code is a JWT. Its middle part names the invoice."""
    import base64
    try:
        part = qr.split(".")[1]
        body = base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)).decode()
    except (IndexError, ValueError):
        return False
    return _names(body, no)


# ------------------------------------------------------------------ receipts and payments
SIDES = {"Receipt": ("customer", {"invoice": (CUSTOMERS,), "retention": (RETENTION,), "copening": (CUSTOMERS,)}, 1), "Payment": ("vendor", {"vbill": PAYABLES, "vretention": (SUB_RETENTION,), "vopening": PAYABLES}, -1)}


def waiting_on(con, kind, doc_id):
    """Already in a payment that waits for approval, so it cannot be paid twice."""
    return con.execute("SELECT COALESCE(SUM(x.amount), 0) FROM money_for x JOIN moneys m ON m.id = x.money_id WHERE x.doc_kind = ? AND x.doc_id = ? AND m.status = 'Waiting For Approval'", (kind, doc_id)).fetchone()[0]


def open_docs(con, side, party_id):
    """Every bill of one customer or vendor with something left on it."""
    pk, kinds, sign = SIDES[side]
    out = []
    accts = sorted({a for v in kinds.values() for a in v})
    for r in con.execute(f"SELECT doc_kind, doc_id, project_id, SUM(amount) v FROM entry_lines WHERE party_kind = ? AND party_id = ? AND account IN ({','.join('?' * len(accts))}) GROUP BY doc_kind, doc_id HAVING v <> 0", (pk, party_id, *accts)).fetchall():  # noqa: S608
        k, i, left = r["doc_kind"], r["doc_id"], sign * r["v"]
        if k not in kinds:
            continue
        name, due, dated = "Opening balance", "", ""
        if k in ("invoice", "retention"):
            d = one(con, "invoices", i, "invoice")
            name, due, dated = d["number"] + (" retention" if k == "retention" else ""), d["retention_due"] if k == "retention" else d["due"], d["dated"]
        elif k in ("vbill", "vretention"):
            d = one(con, "vbills", i, "vendor bill")
            name, due, dated = f"{d['bill_no']} ({d['number']})" + (" retention" if k == "vretention" else ""), "" if k == "vretention" else d["due"], d["bill_date"]
        left -= waiting_on(con, k, i)
        if left:
            out.append({"kind": k, "id": i, "name": name, "due": due, "dated": dated, "left": left, "project_id": r["project_id"]})
    return sorted(out, key=lambda x: (x["due"] or "9999", x["dated"], x["id"]))


def advance_left(con, side, party_id):
    a = (CUST_ADVANCE,) if side == "Receipt" else (VEND_ADVANCE, SUB_ADVANCE)
    pk = SIDES[side][0]
    v = con.execute(f"SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE party_kind = ? AND party_id = ? AND account IN ({','.join('?' * len(a))})", (pk, party_id, *a)).fetchone()[0]  # noqa: S608
    used = con.execute("SELECT COALESCE(SUM(-x.amount), 0) FROM money_for x JOIN moneys m ON m.id = x.money_id WHERE m.party_kind = ? AND m.party_id = ? AND m.status = 'Waiting For Approval' AND x.doc_kind = 'advance' AND x.amount < 0", (pk, party_id)).fetchone()[0]
    return (-v if side == "Receipt" else v) - used


def save_money(con, user, side, f, docs, spends=(), check=None):
    """docs: [(kind, id, rupees)] being settled. spends: [{account, line, project_id, amount}] for payments that are not to a vendor.
    check(): asked while nobody else can save; it raises when this must not be entered."""
    pk, kinds, _ = SIDES[side]
    dated = day(f.get("dated"), "Date")
    if dated > today():
        raise Problem("Date cannot be in the future.")
    acct, mode = int(choice(str(f.get("account")), [str(a) for a in ACCOUNTS], "Bank or cash account")), choice(f.get("mode"), MODES, "Payment mode")
    if (mode == "Cash") != (acct == books.CASH):
        raise Problem("Payment mode Cash must be posted to Cash in Hand; all other modes to a bank account.")
    amount = books.money_in(f.get("amount"), "Amount", need=False)
    tds, gtds = (books.money_in(f.get(k), n, need=False) if side == "Receipt" else 0 for k, n in (("tds", "TDS deducted"), ("gst_tds", "GST TDS deducted")))
    ref, note = text(f.get("ref"), "Reference", 60, need=mode != "Cash" and amount > 0), text(f.get("note"), "Note", 300)
    with tx(con):
        books.open_day(con, dated)
        if check:
            check()
        rows, project = [], as_id(f["project_id"], "Project") if f.get("project_id") else None
        if spends:
            party, pname = None, note
            if not note:
                raise Problem(f"Enter the purpose of the {side.lower()}.")
            if tds or gtds:
                raise Problem("Enter TDS in a separate row under its own account head.")
            for i, s in enumerate(spends, 1):
                a = books.one_account(con, as_id(s.get("account"), f"Row {i}, account"))
                if a["code"] in (CUSTOMERS, RETENTION, *PAYABLES, CUST_ADVANCE, *ACCOUNTS, SUB_RETENTION, VEND_ADVANCE, SUB_ADVANCE):
                    raise Problem(f"Row {i}: record customer and vendor payments by name, so that they are allocated to their bills.")
                line = HQ if a["split"] == "company" else choice(s.get("line"), books.LINES if a["split"] == "line" else books.ALL, f"Row {i}, service line")
                spid = as_id(s["project_id"], f"Row {i}, project") if s.get("project_id") else None
                if spid:
                    one(con, "projects", spid, "project")
                rows.append(("spend", spid, line, a["code"], books.money_in(s.get("amount"), f"Row {i}, amount")))
        else:
            table = "customers" if pk == "customer" else "vendors"
            who = one(con, table, as_id(f.get("party_id"), pk.capitalize()), pk)
            party, pname = who["id"], who["name"]
            open_ = {(d["kind"], d["id"]): d for d in open_docs(con, side, party)}
            for k, i, v in docs:
                p = books.money_in(v, "Amount against a bill", need=False)
                if not p:
                    continue
                d = open_.get((k, i))
                if k not in kinds or not d:
                    raise Problem("That bill has no outstanding balance. Reload the page.")
                if p > d["left"]:
                    raise Problem(f"Only {inr(d['left'])} is left on {d['name']}.")
                if d["dated"] and dated < d["dated"]:
                    raise Problem(f"The date is before {d['name']}. Record it as an advance.")
                if any(r[:2] == (k, i) for r in rows):
                    raise Problem("The same bill appears twice.")
                rows.append((k, i, "", None, p))
            use = books.money_in(f.get("advance_used"), "Advance adjusted", need=False)
            if use:
                if use > advance_left(con, side, party):
                    raise Problem("The amount exceeds the advance available.")
                rows.append(("advance", None, "", None, -use))
        total, left = amount + tds + gtds, 0
        left = total - sum(r[4] for r in rows)
        if left < 0:
            raise Problem(f"The bills come to {inr(-left)} more than the payment amount. Correct one of the amounts.")
        if left and spends:
            raise Problem(f"The rows come to {inr(left)} less than the payment amount.")
        if left:
            if any(r[0] == "advance" for r in rows):
                raise Problem("Allocate the full advance adjustment to bills.")
            if not project:
                raise Problem(f"{inr(left)} is not allocated to any bill. Allocate it to a bill, or choose a project to treat it as an advance.")
            pr = one(con, "projects", project, "project")
            if side == "Receipt" and pr["customer_id"] != party:
                raise Problem("That project belongs to another customer.")
            rows.append(("advance", project, "", None, left))
        if not rows:
            raise Problem("Enter an amount.")
        once(con, side, ref, acct, amount)
        wait = side == "Payment" and amount >= paise(to_dec(get_setting(con, "limits")["pay_value"]))
        mid = con.execute("INSERT INTO moneys (number, kind, party_kind, party_id, project_id, dated, account, amount, tds, gst_tds, mode, ref, note, status, entered_by, status_at, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'Waiting For Approval',?,?,?)",
                          (next_number(con, side.lower(), dated), side, pk if party else "", party, project, dated, acct, amount, tds, gtds, mode, ref, note, user["id"], now(), now())).lastrowid
        con.executemany("INSERT INTO money_for (money_id, doc_kind, doc_id, line, account, amount) VALUES (?,?,?,?,?,?)", [(mid, *r) for r in rows])
        log(con, user, "money", mid, "Entered", f"{pname}, {inr(amount)}")
        if not wait:
            _post_money(con, user, mid, None)
    return mid, wait


MOVED = [0]                                                       # counts refunds and reversals, so that a balance read a moment ago is read again (bridge.refunded)


def once(con, side, ref, acct, amount):
    """The same payment is not recorded twice: its bank reference, account and amount."""
    if amount and ref and con.execute("SELECT 1 FROM moneys WHERE kind = ? AND ref = ? COLLATE NOCASE AND account = ? AND amount = ? AND status <> 'Reversed'", (side, ref, acct, amount)).fetchone():
        raise Problem(f"Reference {ref} with this amount is already recorded.")


def refund(con, user, pid, f):
    """Pays a customer's unused advance back, such as after a credit note on a bill already paid."""
    dated, amount = day(f.get("dated"), "Date"), books.money_in(f.get("amount"), "Amount")
    if dated > today():
        raise Problem("Date cannot be in the future.")
    acct, mode = int(choice(str(f.get("account")), [str(a) for a in ACCOUNTS], "Bank or cash account")), choice(f.get("mode"), MODES, "Payment mode")
    if (mode == "Cash") != (acct == books.CASH):
        raise Problem("Payment mode Cash must be posted to Cash in Hand; all other modes to a bank account.")
    ref, note = text(f.get("ref"), "Reference", 60, need=mode != "Cash"), text(f.get("reason"), "Reason", 300, need=True)
    with tx(con):
        books.open_day(con, dated)
        p = one(con, "projects", pid, "project")
        if amount > advance_free(con, pid):
            raise Problem("The amount exceeds the advance held for this project.")
        once(con, "Payment", ref, acct, amount)
        wait = amount >= paise(to_dec(get_setting(con, "limits")["pay_value"]))
        mid = con.execute("INSERT INTO moneys (number, kind, party_kind, party_id, project_id, dated, account, amount, mode, ref, note, status, entered_by, status_at, created_at) VALUES (?,'Payment','customer',?,?,?,?,?,?,?,?,'Waiting For Approval',?,?,?)",
                          (next_number(con, "payment", dated), p["customer_id"], pid, dated, acct, amount, mode, ref, note, user["id"], now(), now())).lastrowid
        con.execute("INSERT INTO money_for (money_id, doc_kind, doc_id, amount) VALUES (?,'refund',?,?)", (mid, pid, amount))
        log(con, user, "money", mid, "Entered", f"Refund to customer, {inr(amount)}")
        if not wait:
            _post_money(con, user, mid, None)
    MOVED[0] += 1
    return mid, wait


def _with_vendor(con, vid):
    return {(x["account"], x["line"], x["project_id"], x["doc_id"]): x["v"] for x in con.execute(
        "SELECT account, line, project_id, doc_id, SUM(amount) v FROM entry_lines WHERE party_kind = 'vendor' AND party_id = ? AND account IN (?, ?) GROUP BY 1, 2, 3, 4 HAVING v > 0 ORDER BY 1, 2, 3, 4", (vid, VEND_ADVANCE, SUB_ADVANCE))}


def vendor_refund(con, user, vid, f):
    """A vendor pays back an advance, or what was paid beyond their bills."""
    dated, amount = day(f.get("dated"), "Date"), books.money_in(f.get("amount"), "Amount")
    if dated > today():
        raise Problem("Date cannot be in the future.")
    acct, mode = int(choice(str(f.get("account")), [str(a) for a in ACCOUNTS], "Bank or cash account")), choice(f.get("mode"), MODES, "Payment mode")
    if (mode == "Cash") != (acct == books.CASH):
        raise Problem("Payment mode Cash must be posted to Cash in Hand; all other modes to a bank account.")
    ref, note = text(f.get("ref"), "Reference", 60, need=mode != "Cash"), text(f.get("reason"), "Reason", 300, need=True)
    with tx(con):
        books.open_day(con, dated)
        v = one(con, "vendors", vid, "vendor")
        if amount > advance_left(con, "Payment", vid):
            raise Problem("The amount exceeds the advance held with this vendor. If a bill was paid twice, record the vendor's credit note against the bill first.")
        once(con, "Receipt", ref, acct, amount)
        mid = con.execute("INSERT INTO moneys (number, kind, party_kind, party_id, dated, account, amount, mode, ref, note, status, entered_by, status_at, created_at) VALUES (?,'Receipt','vendor',?,?,?,?,?,?,?,'Waiting For Approval',?,?,?)",
                          (next_number(con, "receipt", dated), vid, dated, acct, amount, mode, ref, note, user["id"], now(), now())).lastrowid
        con.execute("INSERT INTO money_for (money_id, doc_kind, amount) VALUES (?,'refund',?)", (mid, amount))
        log(con, user, "money", mid, "Entered", f"Refund from {v['name']}, {inr(amount)}")
        _post_money(con, user, mid, None)
    return mid


def _spread(con, side, party, k, i, amount):
    """Splits a settlement over the service lines and accounts still open on that bill."""
    _, kinds, sign = SIDES[side]
    left = {x: sign * v for x, v in owed(con, k, i, kinds[k]).items()}
    room = {x: v for x, v in left.items() if v > 0}
    if amount > sum(left.values()):
        raise Problem("The outstanding balance of a bill in this payment has reduced. Reverse the payment and record it again.")
    return share(amount, room)


def _of_bills(con, mid):
    """The projects of the bills that a payment settles."""
    return {r[0] for r in con.execute("SELECT DISTINCT l.project_id FROM money_for f JOIN entry_lines l ON l.doc_kind = f.doc_kind AND l.doc_id = f.doc_id WHERE f.money_id = ? AND f.doc_kind NOT IN ('advance', 'spend', 'refund') AND l.project_id IS NOT NULL", (mid,))}


def _post_money(con, user, mid, approver):
    m = one(con, "moneys", mid, "payment")
    side, sign = m["kind"], 1 if m["kind"] == "Receipt" else -1
    party = (m["party_kind"], m["party_id"]) if m["party_id"] else None
    out = [ln(m["account"], HQ, sign * m["amount"]), ln(TDS_IN, HQ, m["tds"], party=party), ln(GST_TDS_IN, HQ, m["gst_tds"], party=party)]
    v = one(con, "vendors", m["party_id"], "vendor") if m["party_kind"] == "vendor" else None
    adv = CUST_ADVANCE if side == "Receipt" else (SUB_ADVANCE if v and v["kind"] == "Subcontractor" else VEND_ADVANCE)
    for r in con.execute("SELECT * FROM money_for WHERE money_id = ? ORDER BY id", (mid,)).fetchall():
        k, a = r["doc_kind"], r["amount"]
        if k == "spend":
            out.append(ln(r["account"], r["line"], -sign * a, r["doc_id"]))
        elif k == "refund" and v:                                   # a vendor returns what we had with them
            held = _with_vendor(con, v["id"])
            if a > sum(held.values()):
                raise Problem("The advance has been fully adjusted. Reverse this receipt.")
            out += [ln(x[0], x[1], -p, x[2], party, ("advance", x[3])) for x, p in share(a, held).items()]
        elif k == "refund":
            held = advance_held(con, r["doc_id"])
            if a > sum(held.values()):
                raise Problem("The advance has been fully adjusted. Cancel this payment.")
            out += [ln(CUST_ADVANCE, x, p, r["doc_id"], party, ("advance", r["doc_id"])) for x, p in share(a, held).items()] + advance.refunded(con, mid, r["doc_id"], a, sum(held.values()))
        elif k == "advance" and a > 0:
            w = line_weights(con, r["doc_id"]) or {x["line"]: x["v"] for x in con.execute("SELECT l.line, SUM(l.amount) v FROM invoice_lines l JOIN invoices i ON i.id = l.invoice_id WHERE i.project_id = ? GROUP BY l.line HAVING v > 0", (r["doc_id"],))} or {"it": 1}
            out += [ln(adv, x, -sign * p, r["doc_id"], party, ("advance", r["doc_id"])) for x, p in share(a, w).items()]
        elif k == "advance":
            held = {(x["account"], x["line"], x["project_id"], x["doc_id"]): -sign * x["v"] for x in con.execute(
                "SELECT account, line, project_id, doc_id, SUM(amount) v FROM entry_lines WHERE party_kind = ? AND party_id = ? AND account IN (?, ?, ?) GROUP BY account, line, project_id, doc_id ORDER BY 1, 2, 3, 4", (*party, CUST_ADVANCE, VEND_ADVANCE, SUB_ADVANCE))}
            held = {x: v_ for x, v_ in held.items() if v_ > 0}
            if -a > sum(held.values()):
                raise Problem("The advance has been fully adjusted. Reverse this entry and record it again.")
            own = _of_bills(con, mid)                               # the advances of the projects of these bills first, then the others
            first = {x: v_ for x, v_ in held.items() if x[3] in own}
            take = min(-a, sum(first.values()))
            for n, room in ((take, first), (-a - take, {x: v_ for x, v_ in held.items() if x not in first})):
                out += [ln(x[0], x[1], sign * p, x[2], party, ("advance", x[3])) for x, p in share(n, room).items() if p] if n else []
        else:
            proj = con.execute("SELECT project_id FROM entry_lines WHERE doc_kind = ? AND doc_id = ? AND party_kind = ? LIMIT 1", (k, r["doc_id"], m["party_kind"])).fetchone()
            out += [ln(x[1], x[0], -sign * p, proj[0] if proj else None, party, (k, r["doc_id"])) for x, p in _spread(con, side, party, k, r["doc_id"], a).items()]
    books.post(con, user, "money", mid, m["dated"], f"{side} {m['number']}" + (f", {m['note']}" if m["note"] else ""), out)
    con.execute("UPDATE moneys SET status = 'Posted', approved_by = ?, status_at = ?, rev = rev + 1 WHERE id = ?", (approver, now(), mid))
    log(con, user, "money", mid, "Posted")


def decide_money(con, user, mid, f):
    with tx(con):
        m = one(con, "moneys", mid, "payment")
        same_rev(m, f.get("rev"), "payment")
        if m["ext"]:
            raise Problem("This is posted from a receipt or a vendor payment. Cancel it there, and the accounts follow.")
        if f.get("to") not in ("Posted", "Reversed"):
            raise Problem("Select Approve or Reverse.")
        if f.get("to") == "Posted":
            if m["status"] != "Waiting For Approval":
                raise Problem("This payment is already decided.")
            if not can(user, "pay.approve"):
                raise Problem("Your role is not authorised to approve payments.")
            if m["entered_by"] == user["id"]:
                raise Problem("You recorded this payment, so a second person must approve it.")
            if user["role"] != "Owner" and con.execute("SELECT 1 FROM expenses WHERE money_id = ? AND paid_by = ?", (mid, user["id"])).fetchone():
                raise Problem("This payment reimburses your own expenses, so another person must approve it.")
            log(con, user, "money", mid, "Approved")
            _post_money(con, user, mid, user["id"])
            done = "Posted"
        else:
            if m["status"] == "Reversed":
                raise Problem("This is already reversed.")
            why = text(f.get("reason"), "Reason", 300, need=True)
            if m["status"] == "Posted":
                _still_there(con, m)
                books.undo_document(con, user, "money", mid, max(today(), m["dated"]), f"{m['kind']} {m['number']} reversed: {why}")
                if m["party_id"]:
                    books.level_advances(con, user, "money", mid, max(today(), m["dated"]), m["party_kind"], m["party_id"])
            con.execute("UPDATE cash_held SET status = 'Reversed', rev = rev + 1 WHERE money_id = ?", (mid,))      # site cash that was set against expenses is with the person again
            con.execute("UPDATE moneys SET status = 'Reversed', status_at = ?, rev = rev + 1 WHERE id = ?", (now(), mid))
            log(con, user, "money", mid, "Reversed", why)
            done = "Reversed"
    MOVED[0] += 1
    return done


def _still_there(con, m):
    """An advance already taken off a bill cannot be reversed from under it."""
    for r in con.execute("SELECT doc_id, amount FROM money_for WHERE money_id = ? AND doc_kind = 'advance' AND amount > 0", (m["id"],)).fetchall():
        if m["kind"] == "Receipt":
            held = sum(advance_held(con, r["doc_id"]).values())
        else:
            held = con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE account IN (?, ?) AND party_kind = 'vendor' AND party_id = ? AND doc_id IS ?", (VEND_ADVANCE, SUB_ADVANCE, m["party_id"], r["doc_id"])).fetchone()[0]
        if held < r["amount"]:
            raise Problem("Part of this advance is already adjusted against a bill, so it cannot be reversed.")


