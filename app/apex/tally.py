"""The copy for Tally: one XML file of vouchers for a period, and a summary in Excel. Your CA imports it. Tally keeps the numbers that Apex gave.

Debits are negative and ISDEEMEDPOSITIVE Yes, credits are positive and No, as Tally reads them, and every voucher adds up to nil."""
import io
import json
import re
from decimal import Decimal
from xml.sax.saxutils import escape

from . import books
from .books import show_date
from .db import Problem, get_setting, log, now, put_setting, today, tx
from .books import HQ
from .rules.pricing import LINES
from .sales import as_id, choice, day, one, same_rev, text

TYPES = {"invoice": "Sales", "credit": "Credit Note", "money_in": "Receipt", "money_out": "Payment", "vbill": "Purchase", "vcredit": "Debit Note", "other": "Journal"}
PARTY = {"customer": (2301, 1401, 1122), "vendor": (1301, 1302, 1303, 1304, 2501, 2502)}      # these balances stand with the party in Tally; the others keep a ledger of their own


def _t(v):
    return escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(v or "")), {'"': "&quot;", "'": "&apos;"})


def names(con):
    """{account code: its ledger name in Tally}: as entered in Settings, else the name in Apex."""
    mine = get_setting(con, "tally")["names"]
    return {a["code"]: mine.get(str(a["code"])) or a["name"] for a in con.execute("SELECT code, name FROM accounts")}


def save_names(con, user, company, rows):
    with tx(con):
        out, seen = {}, {}
        for code, name in rows:
            n = " ".join(str(name or "").split())[:100]
            a = one_account(con, code)
            if n and n != a["name"]:
                out[str(a["code"])] = n
            k = (n or a["name"]).lower()
            if k in seen:
                raise Problem(f"{seen[k]} and {a['name']} have the same ledger name. Each account needs a ledger of its own.")
            seen[k] = a["name"]
        put_setting(con, user, "tally", {"company": text(company, "Company in Tally", 100), "names": out})


def one_account(con, code):
    return books.one_account(con, as_id(code, "Account"))


def copied(con):
    """{entry id: the file it is in}"""
    out = {}
    for f in con.execute("SELECT * FROM tally_files WHERE status <> 'Cancelled' ORDER BY id"):
        for i in json.loads(f["entries"]):
            out[i] = f["name"]
    return out


def waiting(con, since, upto):
    """Entries of a period that are in no file yet."""
    have = copied(con)
    return [e for e in con.execute("SELECT * FROM entries WHERE dated BETWEEN ? AND ? ORDER BY dated, id", (since, upto)).fetchall() if e["id"] not in have]


def _type(con, e):
    if e["reverses"]:
        return TYPES["other"]
    if e["kind"] == "invoice":
        r = con.execute("SELECT kind FROM invoices WHERE id = ?", (e["ref_id"],)).fetchone()
        return TYPES["credit" if r and r["kind"] == "Credit Note" else "invoice"]
    if e["kind"] == "money":
        r = con.execute("SELECT kind FROM moneys WHERE id = ?", (e["ref_id"],)).fetchone()
        return TYPES["money_in" if r and r["kind"] == "Receipt" else "money_out"]
    return TYPES.get(e["kind"], TYPES["other"])


def _number(con, e):
    t = {"invoice": ("invoices", "number"), "credit": ("invoices", "number"), "vbill": ("vbills", "bill_no"), "money": ("moneys", "number"), "vcredit": ("vcredits", "note_no")}.get(e["kind"])
    r = con.execute(f"SELECT {t[1]} FROM {t[0]} WHERE id = ?", (e["ref_id"],)).fetchone() if t and not e["reverses"] else None  # noqa: S608 - fixed words
    return r[0] if r else e["number"]


def _bill_name(con, k, i):
    if k in ("invoice", "vbill") and i:
        r = con.execute("SELECT number FROM invoices WHERE id = ?" if k == "invoice" else "SELECT bill_no FROM vbills WHERE id = ?", (i,)).fetchone()
        return r[0] if r else ""
    return ""


def _sheet(con, entries):
    """[(voucher type, number, entry, [(ledger, paise, party or None, bill, project)])]"""
    nm, who = names(con), {}
    for t, k in (("customers", "customer"), ("vendors", "vendor")):
        for r in con.execute(f"SELECT id, name, gstin, state_code FROM {t}"):  # noqa: S608 - fixed words
            who[(k, r["id"])] = r
    proj = {r["id"]: r for r in con.execute("SELECT id, number, title FROM projects")}
    out, parties = [], {}
    for e in entries:
        rows = []
        for x in con.execute("SELECT * FROM entry_lines WHERE entry_id = ? ORDER BY id", (e["id"],)):
            p = who.get((x["party_kind"], x["party_id"]))
            mine = p and x["account"] in PARTY.get(x["party_kind"], ())
            if mine:
                parties[(x["party_kind"], p["name"])] = p
            rows.append((p["name"] if mine else nm[x["account"]], x["amount"], x["party_kind"] if mine else None, _bill_name(con, x["doc_kind"], x["doc_id"]) if mine else "", proj.get(x["project_id"]), x["line"], x["account"]))
        out.append((_type(con, e), _number(con, e), e, rows))
    return out, parties


def _state(code):
    from .rules.calc import STATES
    return STATES.get(code, "")


def xml(con, entries):
    sheet, parties = _sheet(con, entries)
    nm = names(con)
    used = {x[6] for _, _, _, rows in sheet for x in rows if not x[2]}
    msg = []
    master = lambda kind, name, body: msg.append(f'<TALLYMESSAGE xmlns:UDF="TallyUDF"><{kind} NAME="{_t(name)}" ACTION="Create"><NAME>{_t(name)}</NAME>{body}</{kind}></TALLYMESSAGE>')  # noqa: E731
    master("COSTCATEGORY", "Projects", "<ALLOCATEREVENUE>Yes</ALLOCATEREVENUE><ALLOCATENONREVENUE>Yes</ALLOCATENONREVENUE>")
    for p in {x[4]["id"]: x[4] for _, _, _, rows in sheet for x in rows if x[4]}.values():
        master("COSTCENTRE", p["number"], "<CATEGORY>Projects</CATEGORY>")
    for a in con.execute("SELECT * FROM accounts ORDER BY code").fetchall():
        if a["code"] in used:
            master("LEDGER", nm[a["code"]], f"<PARENT>{_t(_group(a))}</PARENT><ISCOSTCENTRESON>{'Yes' if a['type'] in ('Income', 'Expense') else 'No'}</ISCOSTCENTRESON>")
    for (k, name), p in sorted(parties.items(), key=lambda x: x[0]):
        gst = f"<PARTYGSTIN>{_t(p['gstin'])}</PARTYGSTIN><GSTREGISTRATIONTYPE>Regular</GSTREGISTRATIONTYPE>" if p["gstin"] else "<GSTREGISTRATIONTYPE>Unregistered</GSTREGISTRATIONTYPE>"
        master("LEDGER", name, f"<PARENT>{'Sundry Debtors' if k == 'customer' else 'Sundry Creditors'}</PARENT><ISBILLWISEON>Yes</ISBILLWISEON><COUNTRYOFRESIDENCE>India</COUNTRYOFRESIDENCE><LEDSTATENAME>{_t(_state(p['gstin'][:2] or p['state_code']))}</LEDSTATENAME>{gst}")
    for kind, no, e, rows in sheet:
        got = {}
        for name, amt, party, bill, pr, _l, code in rows:
            k = (name, party, code if not party else 0)
            g = got.setdefault(k, {"v": 0, "bills": {}, "cc": {}})
            g["v"] += amt
            if party:
                g["bills"][bill] = g["bills"].get(bill, 0) + amt
            if pr and not party:
                g["cc"][pr["number"]] = g["cc"].get(pr["number"], 0) + amt
        pl = next((k[0] for k in got if k[1]), "")
        chart = {a["code"]: a["type"] for a in con.execute("SELECT code, type FROM accounts")}
        body = "".join(_entry(k[0], g, k[1], no, chart.get(k[2]) in ("Income", "Expense"), kind) for k, g in got.items() if g["v"])
        d = e["dated"].replace("-", "")
        msg.append(f'<TALLYMESSAGE xmlns:UDF="TallyUDF"><VOUCHER REMOTEID="apex-{e["id"]}" VCHTYPE="{kind}" ACTION="Create" OBJVIEW="Accounting Voucher View"><DATE>{d}</DATE><EFFECTIVEDATE>{d}</EFFECTIVEDATE><GUID>apex-{e["id"]}</GUID><VOUCHERTYPENAME>{kind}</VOUCHERTYPENAME>'
                   f"<VOUCHERNUMBER>{_t(no)}</VOUCHERNUMBER><REFERENCE>{_t(no)}</REFERENCE>{f'<PARTYLEDGERNAME>{_t(pl)}</PARTYLEDGERNAME>' if pl else ''}<PERSISTEDVIEW>Accounting Voucher View</PERSISTEDVIEW><ISINVOICE>No</ISINVOICE><NARRATION>{_t(e['note'])} (Apex {_t(e['number'])})</NARRATION>{body}</VOUCHER></TALLYMESSAGE>")
    co = get_setting(con, "tally")["company"]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<ENVELOPE><HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER><BODY><IMPORTDATA><REQUESTDESC><REPORTNAME>All Masters</REPORTNAME><STATICVARIABLES>'
            f"<SVCURRENTCOMPANY>{_t(co)}</SVCURRENTCOMPANY></STATICVARIABLES></REQUESTDESC><REQUESTDATA>\n" + "\n".join(msg) + "\n</REQUESTDATA></IMPORTDATA></BODY></ENVELOPE>\n")


def _money(p):
    return f"{Decimal(p) / 100:.2f}"


def _entry(name, g, party, no, cost, kind):
    v = -g["v"]                                                   # in Apex a debit is above zero, in Tally below
    bills = "".join(f"<BILLALLOCATIONS.LIST><NAME>{_t(b or no)}</NAME><BILLTYPE>{'New Ref' if kind in ('Sales', 'Purchase') and (b or no) == no else 'Agst Ref' if b else 'Advance'}</BILLTYPE><AMOUNT>{_money(-x)}</AMOUNT></BILLALLOCATIONS.LIST>" for b, x in g["bills"].items() if x)
    cc = "".join(f"<COSTCENTREALLOCATIONS.LIST><NAME>{_t(c)}</NAME><AMOUNT>{_money(-x)}</AMOUNT></COSTCENTREALLOCATIONS.LIST>" for c, x in g["cc"].items() if x) if cost else ""
    cc = f"<CATEGORYALLOCATIONS.LIST><CATEGORY>Projects</CATEGORY>{cc}</CATEGORYALLOCATIONS.LIST>" if cc else ""
    return f"<ALLLEDGERENTRIES.LIST><LEDGERNAME>{_t(name)}</LEDGERNAME><ISDEEMEDPOSITIVE>{'Yes' if v < 0 else 'No'}</ISDEEMEDPOSITIVE><ISPARTYLEDGER>{'Yes' if party else 'No'}</ISPARTYLEDGER><AMOUNT>{_money(v)}</AMOUNT>{bills}{cc}</ALLLEDGERENTRIES.LIST>"


def _group(a):
    """The group of Tally that a ledger stands under when it is made there."""
    c = a["code"]
    if c in (2401,):
        return "Cash-in-Hand"
    if c in (2402, 2403):
        return "Bank Accounts"
    if 1411 <= c <= 1428 or 2511 <= c <= 2525:
        return "Duties & Taxes"
    if c in (2201, 2202, 2203, 2204):
        return "Stock-in-Hand"
    return {"Equity": "Capital Account", "Liability": "Loans (Liability)" if c < 1121 or 1201 <= c <= 1203 else "Provisions" if 1131 <= c <= 1132 or c >= 1501 else "Current Liabilities", "Asset": "Fixed Assets" if c < 2100 else "Current Assets",
            "Income": "Sales Accounts" if c < 3100 else "Indirect Incomes", "Expense": "Purchase Accounts" if c < 4100 else "Direct Expenses" if c < 5000 else "Indirect Expenses"}[a["type"]]


def sums(con, entries):
    """What to compare with Tally: {sales, purchase, output GST, input GST, TDS deducted, bank} by paise, and the number of vouchers of each type."""
    ids = [e["id"] for e in entries]
    by = {}
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        for r in con.execute(f"SELECT account, SUM(amount) v FROM entry_lines WHERE entry_id IN ({','.join('?' * len(part))}) GROUP BY account", part):  # noqa: S608 - question marks
            by[r["account"]] = by.get(r["account"], 0) + r["v"]
    chart, add = {a["code"]: a for a in con.execute("SELECT * FROM accounts")}, lambda f: sum(v for k, v in by.items() if f(k))
    types = {}
    for e in entries:
        k = _type(con, e)
        types[k] = types.get(k, 0) + 1
    return {"Sales and other income": -add(lambda k: chart[k]["type"] == "Income"), "Purchases and expenses": add(lambda k: chart[k]["type"] == "Expense"), "Output GST": -add(lambda k: k in (1411, 1412, 1413)), "Input GST": add(lambda k: 2511 <= k <= 2514), "TDS deducted from vendors": -add(lambda k: 1421 <= k <= 1428),
            "TDS deducted by customers": add(lambda k: k == 2517), "Bank and cash": add(lambda k: k in (2401, 2402, 2403)), "types": types}


def make(con, user, f):
    """Marks every entry of the period that is in no file yet, and returns the id of the new file."""
    a, b = day(f.get("since"), "From"), day(f.get("upto"), "To")
    if a > b or b > today():
        raise Problem("Choose a period that has ended, from the earlier day to the later one.")
    with tx(con):
        rows = waiting(con, a, b)
        if not rows:
            raise Problem("Every entry of this period is in a file already.")
        if not get_setting(con, "tally")["company"]:
            raise Problem("Enter the name of the company in Tally first, under Ledger Names.")
        s = sums(con, rows)
        fid = con.execute("INSERT INTO tally_files (name, since, upto, status, entries, sums, made_by, made_at) VALUES (?,?,?,'Made',?,?,?,?)", (f"Apex to Tally {show_date(a)} to {show_date(b)}", a, b, json.dumps([r["id"] for r in rows]), json.dumps(s), user["id"], now())).lastrowid
        n = con.execute("SELECT COUNT(*) FROM tally_files").fetchone()[0]
        con.execute("UPDATE tally_files SET name = ? WHERE id = ?", (f"Apex to Tally {n:03d}, {show_date(a)} to {show_date(b)}", fid))
        log(con, user, "tally", fid, "Made", f"{len(rows)} entries")
    return fid


def entries_of(con, f):
    ids, out = json.loads(f["entries"]), []
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        out += con.execute(f"SELECT * FROM entries WHERE id IN ({','.join('?' * len(part))})", part).fetchall()  # noqa: S608
    return sorted(out, key=lambda e: (e["dated"], e["id"]))


def move(con, user, fid, f):
    to = choice(f.get("to"), ("Sent", "Confirmed By CA", "Cancelled"), "Step")
    with tx(con):
        r = one(con, "tally_files", fid, "file")
        same_rev(r, f.get("rev"), "file")
        if r["status"] not in {"Sent": ("Made",), "Confirmed By CA": ("Made", "Sent"), "Cancelled": ("Made", "Sent")}[to]:
            raise Problem("This file has moved on. Reload the page.")
        note = text(f.get("reason"), "Note", 300, need=to == "Cancelled")
        con.execute("UPDATE tally_files SET status = ?, note = ?, sent_at = CASE WHEN ? = 'Sent' THEN ? ELSE sent_at END, confirmed_at = CASE WHEN ? = 'Confirmed By CA' THEN ? ELSE confirmed_at END, rev = rev + 1 WHERE id = ?", (to, note, to, now(), to, now(), fid))
        log(con, user, "tally", fid, to, note)
    return to


def summary(con, f):
    """The same file as an Excel list, for the CA to compare."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb, rows = Workbook(), entries_of(con, f)
    ws = wb.active
    ws.title = "Totals"
    s = json.loads(f["sums"])
    ws.append([f["name"]])
    for k, v in s.items():
        if k != "types":
            ws.append([k, v / 100])
    ws.append([])
    for k, v in s["types"].items():
        ws.append([f"{k} vouchers", v])
    d = wb.create_sheet("Vouchers")
    d.append(["Date", "Voucher type", "Number", "Journal number in Apex", "Ledger", "Project", "Service line", "Debit", "Credit", "Narration"])
    for kind, no, e, lines in _sheet(con, rows)[0]:
        for name, amt, _p, _b, pr, line, _c in lines:
            d.append([e["dated"], kind, no, e["number"], name, pr["number"] if pr else "", LINES.get(line, "Company" if line == HQ else line), amt / 100 if amt > 0 else None, -amt / 100 if amt < 0 else None, e["note"]])
    for w in (ws, d):
        for c in w[1]:
            c.font = Font(bold=True)
        for col, n in zip("ABCDEFGHIJ", (30, 16, 22, 24, 40, 18, 18, 14, 14, 60), strict=True):
            w.column_dimensions[col].width = n
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
