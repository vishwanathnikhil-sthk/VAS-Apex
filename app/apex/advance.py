"""GST on advances received for services. The tax is due when the money is received, against a GST receipt voucher (section 31(3)(d)), and is taken back when the
advance is adjusted on a tax invoice, recovered in an RA bill or refunded. Advances for goods carry no GST (Notification 66/2017-Central Tax). Amounts in paise."""
from decimal import ROUND_HALF_UP, Decimal

from .books import CUST_ADVANCE, HQ, OUT, ln, share

PAID = 2519                                                       # GST Paid on Customer Advances
TAX = ("cgst", "sgst", "igst")


def keep(con, mid, rc, free):
    """Notes what one receipt holds as an advance, and the GST in its part for services. rc: the receipt; free: what is not against a bill."""
    from core import billing
    adv = rc.get("advance") or {}
    v = billing.advance_gst(Decimal(free) / 100, adv, rc.get("tax_mode")) if rc.get("rv_no") and free > 0 else None
    p = {k: int(Decimal(v[k]) * 100) if v else 0 for k in ("advance", "taxable", *TAX)}
    if rc.get("status") == "Cancelled":                           # the entry is reversed; the row stays, for the return of the month it was received in
        return [0, 0, 0]
    con.execute("DELETE FROM advance_tax WHERE money_id = ?", (mid,))
    if free > 0:
        con.execute("INSERT INTO advance_tax (money_id, number, advance, service, gst_pct, taxable, cgst, sgst, igst, mobilisation) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (mid, str(rc.get("rv_no") or ""), free, p["advance"], v["gst_pct"] if v else "0", p["taxable"], *(p[k] for k in TAX), int(adv.get("type") == "mobilisation")))
    return [p[k] for k in TAX]


def on_receipt(mid, tax):
    """The entry of the receipt: the tax is payable now."""
    return [ln(PAID, HQ, sum(tax), doc=("advance_tax", mid)), *(ln(a, HQ, -x) for a, x in zip(OUT, tax, strict=True))] if any(tax) else []


def _open(con, mid):
    return con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE account = ? AND doc_kind = 'advance_tax' AND doc_id = ?", (PAID, mid)).fetchone()[0]


def _back(r, x):
    """x paise of tax taken back, in the accounts it was payable in. CGST and SGST are always equal."""
    tax = (0, 0, x) if r["igst"] else (x // 2, x // 2, 0)
    return [ln(PAID, HQ, -sum(tax), doc=("advance_tax", r["money_id"])), *(ln(a, HQ, v) for a, v in zip(OUT, tax, strict=True))]


def taxed(con, pairs):
    """[(row, paise adjusted)] of the receipts that carried GST. pairs: [(money id, paise)]."""
    rows = ((con.execute("SELECT * FROM advance_tax WHERE money_id = ?", (m,)).fetchone(), v) for m, v in pairs)
    return [(r, v) for r, v in rows if r and r["cgst"] + r["sgst"] + r["igst"]]


def _free(con, pid=None, mob=None, but=("", 0)):
    """[(money id, paise still open)] of the advances of a project, the oldest first. but: a bill whose own use does not count."""
    q = ("SELECT a.money_id, a.advance - COALESCE((SELECT SUM(u.amount) FROM advance_use u LEFT JOIN moneys f ON u.kind = 'refund' AND f.id = u.ref_id WHERE u.money_id = a.money_id AND (u.kind = 'invoice' OR f.status = 'Posted') "
         "AND NOT (u.kind = ? AND u.ref_id = ?)), 0) v FROM advance_tax a JOIN moneys m ON m.id = a.money_id WHERE m.status = 'Posted' AND m.project_id IS ? AND (? IS NULL OR a.mobilisation = ?) ORDER BY m.dated, m.id")
    return [(r[0], r[1]) for r in con.execute(q, (*but, pid, mob, mob)) if r[1] > 0]


def _note(con, kind, ref, pairs):
    con.execute("DELETE FROM advance_use WHERE kind = ? AND ref_id = ?", (kind, ref))
    con.executemany("INSERT INTO advance_use (kind, ref_id, money_id, amount) VALUES (?,?,?,?)", [(kind, ref, m, v) for m, v in pairs if v > 0])


def used_by(con, iid, pid, pairs, recovery):
    """Notes what one issued bill takes from each advance, and gives it back as [(money id, paise)]. pairs: advances named on an invoice. recovery: in an RA bill it comes off the
    mobilisation advances of the project, in proportion to what is open; once shared, it stays as it was."""
    got = {}
    for m, v in pairs:
        got[m] = got.get(m, 0) + v
    if recovery:
        was = {r[0]: r[1] for r in con.execute("SELECT u.money_id, u.amount FROM advance_use u JOIN moneys m ON m.id = u.money_id WHERE u.kind = 'invoice' AND u.ref_id = ? AND m.status = 'Posted'", (iid,))}
        held = dict(_free(con, pid, 1, ("invoice", iid)))
        got = was if sum(was.values()) == recovery else share(min(recovery, sum(held.values())), held) if held else {}
    _note(con, "invoice", iid, got.items())
    return list(got.items())


def fill(con, store):
    """Once, after the upgrade to layout 13: the same notes for the documents that were there before."""
    if not con.execute("SELECT 1 FROM meta WHERE key = 'advance_use'").fetchone():
        return
    from core import billing
    ids = {r["ext"]: r for r in con.execute("SELECT id, ext, project_id FROM moneys WHERE ext <> '' AND status = 'Posted'")}
    for d in store.load_docs("payments", None)[0]:
        m = ids.get(d.get("id"))
        left = int(billing.r2(billing.D(d.get("amount")) - sum((billing.D(a.get("amount")) for a in d.get("allocations") or []), Decimal(0))) * 100)
        if m and left > 0:
            con.execute("INSERT OR IGNORE INTO advance_tax (money_id, advance, service, gst_pct, taxable, cgst, sgst, igst, mobilisation) VALUES (?,?,0,'0',0,0,0,0,?)", (m["id"], left, int((d.get("advance") or {}).get("type") == "mobilisation")))
    bills = {r["ext"]: r for r in con.execute("SELECT id, ext, project_id FROM invoices WHERE ext <> '' AND status = 'Issued'")}
    for d in sorted(store.load_docs("invoices", None)[0], key=lambda d: (str(d.get("date") or ""), str(d.get("doc_no") or ""))):
        b = bills.get(d.get("id"))
        if b and d.get("status") == "Issued" and d.get("kind") in ("invoice", "ra_bill"):
            named = [(ids[x["receipt_id"]]["id"], int(billing.D(x.get("amount")) * 100)) for x in d.get("advance_adjustments") or [] if x.get("receipt_id") in ids] if d["kind"] == "invoice" else []
            used_by(con, b["id"], b["project_id"], named, int(billing.D((d.get("abstract") or {}).get("recovery")) * 100) if d["kind"] == "ra_bill" else 0)
    for r in con.execute("SELECT f.doc_id, m.id, m.amount FROM moneys m JOIN money_for f ON f.money_id = m.id AND f.doc_kind = 'refund' WHERE m.kind = 'Payment' AND m.party_kind = 'customer' AND m.status = 'Posted' ORDER BY m.dated, m.id").fetchall():
        _refund_of(con, r["id"], r["doc_id"], r["amount"])
    con.execute("DELETE FROM meta WHERE key = 'advance_use'")


def adjusted(con, rows):
    """The lines that take back the tax of an advance as a bill uses it. rows: from taxed()."""
    out = []
    for r, v in rows:
        left, x = _open(con, r["money_id"]), 0
        for k in TAX:
            x += int((Decimal(r[k]) * v / r["advance"]).to_integral_value(rounding=ROUND_HALF_UP))
        out += _back(r, left if x > left or left - x <= 2 else x)      # the last use takes the last paise
    return out


def _refund_of(con, mid, pid, amount, held=None):
    """Notes which advances a refund returns: first what credit notes on paid bills made into an advance, then the oldest receipt that is still open."""
    notes = con.execute("SELECT COALESCE(SUM(-l.amount), 0) FROM entry_lines l JOIN entries e ON e.id = l.entry_id JOIN invoices i ON e.kind = 'invoice' AND i.id = e.ref_id WHERE i.kind = 'Credit Note' AND l.account = ? AND l.project_id = ?", (CUST_ADVANCE, pid)).fetchone()[0]
    notes -= con.execute("SELECT COALESCE(SUM(f.amount - COALESCE((SELECT SUM(u.amount) FROM advance_use u WHERE u.kind = 'refund' AND u.ref_id = m.id), 0)), 0) FROM money_for f JOIN moneys m ON m.id = f.money_id "
                         "WHERE f.doc_kind = 'refund' AND f.doc_id = ? AND m.kind = 'Payment' AND m.party_kind = 'customer' AND m.status = 'Posted' AND m.id <> ?", (pid, mid)).fetchone()[0]
    free = _free(con, pid, None, ("refund", mid))
    if held is not None:                                         # a bill may have used the advance that a credit note made: only what is held and belongs to no receipt is left of it
        notes = min(notes, held - sum(v for _m, v in free))
    left, out = amount - min(max(notes, 0), amount), []
    for m, v in free:
        if left > 0:
            out.append((m, min(left, v)))
            left -= out[-1][1]
    _note(con, "refund", mid, out)
    return out


def refunded(con, mid, pid, amount, held):
    """The lines that take back the tax of what is refunded to the customer. held: the advance in the ledger before this refund."""
    return adjusted(con, taxed(con, _refund_of(con, mid, pid, amount, held)))


def of_period(con, since, upto):
    """([taxable, cgst, sgst, igst] received, the same adjusted or refunded), for GSTR-1 table 11 and GSTR-3B.
    A bill or refund of an earlier period that is cancelled in this one lowers what is adjusted, so that part can be below zero."""
    out = ([0] * 4, [0] * 4)
    # for each receipt, what its own entries come to in this period (one that is cancelled in the same period leaves nothing), and apart from it what bills and refunds do to it
    for r in con.execute("SELECT SUM(l.amount) v, e.kind = 'money' AND e.ref_id = a.money_id own, a.* FROM entry_lines l JOIN entries e ON e.id = l.entry_id JOIN advance_tax a ON a.money_id = l.doc_id WHERE l.account = ? AND l.doc_kind = 'advance_tax' AND e.dated BETWEEN ? AND ? "
                         "GROUP BY a.money_id, own HAVING v <> 0 ORDER BY a.money_id", (PAID, since, upto)):
        new = r["own"] and r["v"] > 0                           # only a receipt itself is an advance received
        t, v, sign = out[0 if new else 1], abs(r["v"]), 1 if new or r["v"] < 0 else -1
        t[0] += sign * int((Decimal(v) * r["taxable"] / (r["cgst"] + r["sgst"] + r["igst"])).to_integral_value(rounding=ROUND_HALF_UP))
        for i, x in enumerate((0, 0, v) if r["igst"] else (v // 2, v - v // 2, 0), 1):
            t[i] += sign * x
    return out
