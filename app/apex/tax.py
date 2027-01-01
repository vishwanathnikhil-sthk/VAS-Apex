"""Tax work on the accounts: what a vendor's bills need (TDS, reverse charge, Udyam class), ITC against GST due, and the year-end papers of Schedule III.

The TDS figures are those of section 393 of the Income-tax Act 2025 for tax year 2026-27. They are in one table, so a new Finance Act changes one place."""
import re
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from . import books
from .books import HQ, IN, OUT, PAYABLES, TDS_KINDS, ln, share, to_rupee, totals, year_start
from .db import Problem, get_setting, log, now, tx
from .rules.calc import to_dec
from .sales import choice, number, one, same_rev

CR = 10_000_000
# kind: (payment codes, usual rates, limit for one bill, limit for the year, limit for a month, what it covers). Limits in rupees; 0 means none, so TDS is cut from the first rupee.
TDS = {
    "Contractors": ("1023, 1024", "1 (one person or HUF), 2 (firm or company)", 30_000, 100_000, None, "Work, labour, installation, transport, printing"),
    "Professional fees": ("1027", "10", None, 50_000, None, "Architects, lawyers, chartered accountants, design consultants"),
    "Technical services": ("1026", "2", None, 50_000, None, "Technical services, call centres"),
    "Directors' fees": ("1028", "10", None, 0, None, "Any payment to a director that is not salary"),
    "Rent": ("1009", "10", None, None, 50_000, "Land, building or furniture"),
    "Rent of machinery": ("1008", "2", None, None, 50_000, "Scaffolding, lifts, machines, vehicles"),
    "Commission": ("1006", "2", None, 20_000, None, "Commission or brokerage"),
    "Interest": ("1022", "10", None, 10_000, None, "Interest on loans that are not from a bank"),
    "Goods": ("1031", "0.1", None, 50 * CR // 100, None, "Goods over ₹50 lakh a year from one vendor. Only if last year's turnover was over ₹10 crore"),
    "Others": ("", "", None, 0, None, "As advised by your chartered accountant"),
}
RCM_RATES = ("", "5", "18")


# ------------------------------------------------------------------ vendor tax details
def save_vendor(con, user, vid, f):
    """The class, TDS and reverse charge of one vendor. Bills still to pay move to the right heading at once."""
    from .buy import MSME, VENDOR_KINDS
    tds = choice(f.get("tds_kind") or "", ("", *TDS_KINDS), "TDS")
    pct = number(f.get("tds_pct"), "TDS %", high=to_dec(30), places=2)
    if bool(tds) != bool(to_dec(pct)):
        raise Problem("TDS: choose the kind and its rate together, or neither.")
    kind, msme, rcm = choice(f.get("kind"), VENDOR_KINDS, "Kind"), choice(f.get("msme") or "", MSME, "Udyam"), choice(f.get("rcm_pct") or "", RCM_RATES, "Reverse charge")
    days = int(to_dec(number(f.get("pay_days"), "Credit period (days)", high=to_dec(365), places=0)))
    if msme in ("Micro", "Small") and days > 45:
        raise Problem("Micro and small enterprises must be paid within 45 days. Enter 45 or fewer.")
    pan = str(f.get("pan") or "").strip().upper()
    if pan and not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", pan):
        raise Problem("PAN: 10 characters, such as ABCDE1234F.")
    with tx(con):
        old = one(con, "vendors", vid, "vendor")
        if pan and len(old["gstin"]) == 15 and old["gstin"][2:12] != pan:
            raise Problem("PAN does not match the vendor's GSTIN. Correct the one that is wrong.")
        same_rev(old, f.get("rev"), "vendor")
        con.execute("UPDATE vendors SET kind = ?, msme = ?, tds_kind = ?, tds_pct = ?, rcm_pct = ?, pay_days = ?, pan = ?, tax_at = ?, rev = rev + 1 WHERE id = ?", (kind, msme, tds, pct if tds else "", rcm, days, pan, now(), vid))
        right_heading(con, user, vid)
        old_ones = con.execute("SELECT COUNT(*) FROM vbills WHERE vendor_id = ? AND status = 'Posted' AND cgst + sgst + igst = 0", (vid,)).fetchone()[0] if rcm != old["rcm_pct"] else 0
        log(con, user, "vendor", vid, "Tax details saved", ", ".join(x for x in (kind, msme and f"{msme} enterprise", tds and f"TDS {tds} {pct}%", rcm and f"reverse charge {rcm}%") if x))
    return old_ones                                            # bills without GST that were entered under the other reverse charge


def right_heading(con, user, vid):
    """What is still owed to a vendor stands under the heading of its class today, bill by bill. Call inside tx()."""
    from .buy import payable_account
    v = one(con, "vendors", vid, "vendor")
    new, out = payable_account(v), []
    for r in con.execute(f"SELECT account, line, project_id, doc_kind, doc_id, SUM(amount) v FROM entry_lines WHERE party_kind = 'vendor' AND party_id = ? AND account IN ({','.join(map(str, PAYABLES))}) AND account <> ? "  # noqa: S608 - fixed codes
                         "GROUP BY 1, 2, 3, 4, 5 HAVING SUM(amount) <> 0", (vid, new)).fetchall():
        doc = (r["doc_kind"], r["doc_id"]) if r["doc_kind"] else None
        out += [ln(a, r["line"], x, r["project_id"], ("vendor", vid), doc) for a, x in ((r["account"], -r["v"]), (new, r["v"]))]
    if out:
        books.post(con, user, "class", vid, books.today(), f"{v['name']}: reclassified to the correct trade payables head", out)


def rcm_then(b):
    """The rate in % at which reverse charge was applied to a vendor bill that is posted; 0 when it was not. A few rupees do not tell it to the paisa."""
    if not b["reverse_charge"] or not b["taxable"]:
        return Decimal(0)
    return min((to_dec(x) for x in RCM_RATES if x), key=lambda x: abs(b["taxable"] * x / 100 - (b["cgst"] + b["sgst"] + b["igst"])))


def reverse_tax(v, base, ours):
    """(CGST, SGST, IGST) on a bill with no GST from a vendor whose services fall under reverse charge."""
    pct = to_dec(v["rcm_pct"] or 0)
    if not pct or not base:
        return 0, 0, 0
    c, s, i, _ = books.gst([(base, pct)], not ours or (v["gstin"][:2] or v["state_code"] or ours) == ours)      # no state on file: from here
    return c, s, i


# ------------------------------------------------------------------ TDS
def tds_base(rows, kind):
    """The part of the year's bills that TDS is cut on. rows: [(date, paise)]."""
    _code, _rate, single, year, month, _what = TDS[kind]
    whole = sum(v for _, v in rows)
    if kind == "Goods":
        return max(0, whole - year * 100)
    if month is not None:
        by = {}
        for d, v in rows:
            by[d[:7]] = by.get(d[:7], 0) + v
        return sum(v for v in by.values() if v > month * 100)
    if year is not None and whole > year * 100:
        return whole
    return sum(v for _, v in rows if v > single * 100) if single else 0


def _open_advances(con, vid, since, upto):
    """[(date, paise)] of the year's advances that no bill has taken yet, each on the day it was paid. An advance of an earlier year had its TDS in that year, and is used up first.
    So is what a vendor's credit note left with the vendor: that was billed, and the note is taken off the bill already."""
    before, held = 0, []
    for d, kind, x in con.execute("SELECT e.dated, e.kind, SUM(l.amount) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE l.party_kind = 'vendor' AND l.party_id = ? AND l.account IN (?, ?) AND e.dated <= ? "
                            "AND COALESCE((SELECT o.dated FROM entries o WHERE o.id = e.reverses), '9999') > ? AND NOT EXISTS (SELECT 1 FROM entries r WHERE r.reverses = e.id AND r.dated <= ?) "      # an advance that was cancelled, and its reversal, count for nothing
                            "GROUP BY e.id HAVING SUM(l.amount) <> 0 ORDER BY e.dated, SUM(l.amount) < 0, e.id",
                            (vid, books.VEND_ADVANCE, books.SUB_ADVANCE, upto, upto, upto)):
        if d < since or kind == "vcredit":
            before += x
        elif x > 0:
            held.append([d, x])
        else:
            use = min(max(before, 0), -x)
            before, left = before - use, -x - use
            for h in held:
                take = min(h[1], left)
                h[1] -= take
                left -= take
    return [(d, x) for d, x in held if x]


def pan_of(v):
    """The vendor's PAN: as recorded, or characters 3 to 12 of the GSTIN."""
    return v["pan"] or (v["gstin"][2:12] if len(v["gstin"]) == 15 else "")


def tds_of(con, v, upto):
    """{billed, base, due, cut, short} for one vendor, for the financial year up to a day. Advances with no bill yet count too: the law looks at the earlier of bill and payment."""
    since, kind = year_start(upto), v["tds_kind"]
    rows = [(r[0], r[1]) for r in con.execute("SELECT bill_date, taxable - COALESCE((SELECT SUM(x.amount) FROM vcredits x WHERE x.vbill_id = b.id AND x.status = 'Posted' AND x.dated <= ?), 0) FROM vbills b WHERE vendor_id = ? AND status = 'Posted' AND bill_date BETWEEN ? AND ?", (upto, v["id"], since, upto))]
    rows += _open_advances(con, v["id"], since, upto)
    marks = ",".join(str(a) for a in sorted(set(TDS_KINDS.values())))
    cut = -con.execute(f"SELECT COALESCE(SUM(l.amount), 0) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE l.party_kind = 'vendor' AND l.party_id = ? AND l.account IN ({marks}) AND e.kind <> 'month_end' AND e.dated BETWEEN ? AND ? AND COALESCE((SELECT o.dated FROM entries o WHERE o.id = e.reverses), e.dated) >= ?", (v["id"], since, upto, since)).fetchone()[0]  # noqa: S608 - fixed codes
    base = tds_base(rows, kind) if kind and not (kind == "Goods" and not get_setting(con, "tax")["goods_tds"]) else 0      # on goods only when last year's turnover was above ₹10 crore
    due = to_rupee(int((Decimal(base) * to_dec(v["tds_pct"] or 0) / 100).quantize(Decimal(1), ROUND_HALF_UP)))[1]
    return {"billed": sum(x for _, x in rows), "base": base, "due": due, "cut": cut, "short": max(0, due - cut)}


def tds_table(con, upto):
    """Every vendor that TDS applies to, with what is still to be cut."""
    return [(v, tds_of(con, v, upto)) for v in con.execute("SELECT * FROM vendors WHERE tds_kind <> '' ORDER BY name").fetchall()]


def tds_month_end(con, upto):
    """TDS on bills that are entered and not paid yet. The law wants it in the month of the bill, so the month-end entry sets it aside."""
    out = []
    for v, t in tds_table(con, upto):
        open_ = {(r[0], r[1]): -r[2] for r in con.execute(f"SELECT l.line, l.account, SUM(l.amount) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE l.party_kind = 'vendor' AND l.party_id = ? AND l.account IN ({','.join(map(str, PAYABLES))}) "  # noqa: S608 - fixed codes
                                                          "AND e.dated <= ? AND e.kind <> 'month_end' GROUP BY 1, 2 HAVING SUM(l.amount) < 0 ORDER BY 1, 2", (v["id"], upto))}
        amount = min(t["short"], sum(open_.values()))
        if amount > 0:
            party = ("vendor", v["id"])
            out.append({"what": "TDS on unpaid bills", "of": v["name"], "line": max(open_, key=open_.get)[0], "amount": amount,
                        "lines": [ln(a, k, x, party=party) for (k, a), x in share(amount, open_).items()] + [ln(TDS_KINDS[v["tds_kind"]], HQ, -amount, party=party)]})
    return out


# ------------------------------------------------------------------ GST: credit against what is due
def set_off(due, credit):
    """The order of section 49A and rule 88A: IGST credit first, on IGST and then the other two; then CGST and SGST credit on their own tax, and what is left of each on IGST.
    due and credit are (cgst, sgst, igst) in paise. Returns [(credit, tax, paise)]; 0 is CGST, 1 SGST, 2 IGST."""
    due, credit, out = [max(0, x) for x in due], [max(0, x) for x in credit], []

    def use(c, t, most=None):
        n = min(due[t], credit[c], *([most] if most is not None else []))
        if n > 0:
            out.append((c, t, n))
            due[t] -= n
            credit[c] -= n
    use(2, 2)
    # IGST credit may go on CGST and SGST in any share. It goes where own credit falls short, then equally.
    for t in (0, 1):
        use(2, t, max(0, due[t] - credit[t]))
    half = credit[2] // 2
    use(2, 0, half)
    use(2, 1)
    use(2, 0)
    for t in (0, 1):
        use(t, t)
    for c in (0, 1):
        use(c, 2)
    return out


def gst_now(con, upto):
    """(tax due, credit, how it is used, to pay in cash, reverse charge to pay) from the ledger up to a day."""
    bal = {r[0]: r[1] for r in con.execute("SELECT l.account, SUM(l.amount) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE e.dated <= ? AND l.account BETWEEN 1411 AND 2513 GROUP BY 1", (upto,))}
    due, credit = [-bal.get(a, 0) for a in OUT], [bal.get(a, 0) for a in IN]
    used = set_off(due, credit)
    cash = [max(0, due[t]) - sum(n for _, k, n in used if k == t) for t in range(3)]
    return due, credit, used, cash, [max(0, -bal.get(a, 0)) for a in books.RCM]


def rcm_held(con, upto):
    bal = dict(con.execute("SELECT l.account, SUM(l.amount) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE e.dated <= ? AND l.account BETWEEN 2523 AND 2525 GROUP BY 1", (upto,)).fetchall())
    return [bal.get(a, 0) for a in books.RCM_WAIT]


def post_set_off(con, user, f):
    upto = books._month_of(f.get("upto")).isoformat()
    if upto > books.today():
        raise Problem("That month has not ended.")
    with tx(con):
        used = gst_now(con, upto)[2]
        if not used:
            raise Problem("There is no ITC to set off for that month, or the set-off is already recorded.")
        out = [x for c, t, n in used for x in (ln(OUT[t], HQ, n), ln(IN[c], HQ, -n))]
        eid = books.post(con, user, "journal", None, upto, f"ITC set off, {date.fromisoformat(upto):%B %Y}", out)
        log(con, user, "entry", eid, "Entered", "ITC set off against GST liability")
    return eid


# ------------------------------------------------------------------ year-end papers of Schedule III
PROFIT = [("Revenue from Operations", -1), ("Other Income", -1), ("Total income", None), ("Cost of Materials Consumed", 1), ("Purchases of Stock-in-Trade", 1), ("Changes in Inventories", 1), ("Employee Benefits Expense", 1), ("Finance Costs", 1),
          ("Depreciation and Amortisation", 1), ("Other Expenses", 1), ("Total expenses", None), ("Profit before tax", None), ("Current Tax", 1), ("Deferred Tax", 1), ("Profit for the period", None)]


def profit_statement(con, since, upto):
    """[(name, paise, is a total)] in the format of Schedule III, Division I, Part II."""
    c, heads = books.chart(con), {}
    for code, by in totals(con, since, upto).items():
        if c[code]["grp"] != "Balance sheet":
            heads[c[code]["head"]] = heads.get(c[code]["head"], 0) + sum(by.values())
    left = set(heads) - {n for n, s in PROFIT if s}
    if left:
        raise ValueError(f"No statement head for {sorted(left)}")
    inc = -sum(heads.get(n, 0) for n, s in PROFIT if s == -1)
    exp = sum(heads.get(n, 0) for n, _ in PROFIT[3:10])
    tax = heads.get("Current Tax", 0) + heads.get("Deferred Tax", 0)
    sums = {"Total income": inc, "Total expenses": exp, "Profit before tax": inc - exp, "Profit for the period": inc - exp - tax}
    return [(n, sums[n] if s is None else s * heads.get(n, 0), s is None) for n, s in PROFIT]


def _late(iso, upto):
    return (date.fromisoformat(upto) - date.fromisoformat(iso or upto)).days


def ageing(con, side, upto):
    """The ageing notes of Schedule III, from the due date. Customers: 5 bands after Not due. Vendors: 4 bands, micro and small apart."""
    edges = (182, 365, 730, 1095) if side == "customers" else (365, 730, 1095)
    accts, sign, table, party = ((books.CUSTOMERS, books.RETENTION), 1, "invoices", "customer") if side == "customers" else (PAYABLES, -1, "vbills", "vendor")
    kinds = "('invoice', 'retention')" if side == "customers" else "('vbill')"
    due = "CASE l.doc_kind WHEN 'retention' THEN d.retention_due ELSE d.due END" if side == "customers" else "d.due"
    rows = {"Customers": [0] * 6} if side == "customers" else {"Micro and small": [0] * 5, "Others": [0] * 5}
    for r in con.execute(f"SELECT l.account, COALESCE(NULLIF({due}, ''), MIN(e.dated)) due, SUM(l.amount) v FROM entry_lines l JOIN entries e ON e.id = l.entry_id LEFT JOIN {table} d ON l.doc_kind IN {kinds} AND d.id = l.doc_id "  # noqa: S608 - fixed words
                         f"WHERE l.account IN ({','.join(map(str, accts))}) AND l.party_kind = ? AND e.dated <= ? GROUP BY l.account, l.party_id, l.doc_kind, l.doc_id HAVING SUM(l.amount) <> 0", (party, upto)):
        late = _late(r["due"], upto)
        band = 0 if late <= 0 else 1 + sum(late > x for x in edges)
        rows["Customers" if side == "customers" else "Micro and small" if r["account"] in (1301, 1303) else "Others"][band] += sign * r["v"]
    return rows


def small_late(con, upto):
    """Bills of micro and small vendors that are unpaid past the legal limit: the agreed date, and never more than 45 days."""
    out = []
    for r in con.execute(f"SELECT b.id, b.bill_no, b.bill_date, b.due, v.name, -SUM(l.amount) v FROM entry_lines l JOIN entries e ON e.id = l.entry_id JOIN vbills b ON b.id = l.doc_id JOIN vendors v ON v.id = b.vendor_id WHERE l.doc_kind = 'vbill' AND l.account IN ({','.join(map(str, PAYABLES))}) "  # noqa: S608 - fixed codes
                         "AND v.msme IN ('Micro', 'Small') AND e.dated <= ? GROUP BY b.id HAVING SUM(l.amount) < 0 ORDER BY b.bill_date", (upto,)):
        last = min(date.fromisoformat(r["due"]), date.fromisoformat(r["bill_date"]) + timedelta(days=45)).isoformat()
        if last < upto:
            out.append({**dict(r), "last": last, "late": _late(last, upto)})
    return out


