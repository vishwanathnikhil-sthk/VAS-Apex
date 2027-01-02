"""Purchase: vendors, what each project needs and when, orders to vendors and subcontractors, receipts, site stock and vendor bills.

A vendor bill is paid only against what was ordered and received (three-way check). Anything else needs a second person.
"""
from datetime import timedelta

from . import books
from .access import can
from .books import HQ, INPUT_WAIT, PAYABLES, RCM, ROUND, SUB_RETENTION, TDS_KINDS, gst, ln, owed, share, to_rupee
from .db import Problem, get_setting, log, next_number, now, today, tx
from .plan import D, live, made_by
from .rules.calc import D0, D100, STATES, financial_year, tax_type, to_dec, validate_gstin
from .rules.pricing import LINES, MOST, inr, paise, whole
from .sales import as_id, choice, day, hsn, number, one, same_rev, show_date, text
from .words import official

VENDOR_KINDS = ["Vendor", "Subcontractor"]
MSME = {"": "Not registered", "Micro": "Micro", "Small": "Small", "Medium": "Medium"}
PO_KINDS = {"Purchase": "Purchase order", "Work": "Work order"}
SAFE_DAYS = 5
MEANINGS = [
    ("Order to vendor", "Draft", "In preparation."), ("Order to vendor", "Waiting For Approval", "Above an approval limit. Pending approval by a second person."), ("Order to vendor", "Approved", "Approved. Ready to be issued."),
    ("Order to vendor", "Sent", "Issued to the vendor. Delivery pending."), ("Order to vendor", "Part Received", "Partially received."), ("Order to vendor", "Received", "Received in full."),
    ("Order to vendor", "Closed", "Closed. No further delivery is expected."), ("Order to vendor", "Cancelled", "Cancelled before delivery."),
    ("Vendor bill", "Waiting For Approval", "It does not agree with the order or the goods receipt. Pending approval by a second person."), ("Vendor bill", "Posted", "Posted to the accounts, payable on its due date."), ("Vendor bill", "Cancelled", "Recorded in error. The entry is reversed."),
]
# usual cost account for each kind of work, offered on a new order
COST = {"in": 4003, "it": 4001, "re": 4005, "co": 4104, HQ: 5106}


# ------------------------------------------------------------------ vendors
def save_vendor(con, user, f, vid=None):
    name, kind = text(f.get("name"), "Vendor name", 160, need=True), choice(f.get("kind"), VENDOR_KINDS, "Kind")
    chk = validate_gstin(f.get("gstin", ""))
    if not chk["ok"]:
        raise Problem(chk["message"])
    gstin, state = (f.get("gstin") or "").strip().upper(), choice(f.get("state_code"), STATES, "State")
    if gstin and gstin[:2] != state:
        raise Problem("The state does not match the first two digits of the GSTIN.")
    tds = choice(f.get("tds_kind") or "", ("", *TDS_KINDS), "TDS")
    pct = number(f.get("tds_pct"), "TDS %", high=to_dec(30), places=2)
    if bool(tds) != bool(to_dec(pct)):
        raise Problem("TDS: choose the kind and its rate together, or neither.")
    vals = (name, kind, gstin, state, text(f.get("address"), "Address", 600), text(f.get("contact"), "Contact person", 120), text(f.get("phone"), "Phone", 40), text(f.get("email"), "Email", 160),
            choice(f.get("msme") or "", MSME, "Udyam"), tds, pct, int(to_dec(number(f.get("pay_days"), "Credit period (days)", high=to_dec(365), places=0))))
    if vals[8] in ("Micro", "Small") and vals[11] > 45:
        raise Problem("Micro and small enterprises must be paid within 45 days. Enter 45 or fewer.")
    with tx(con):
        twin = con.execute("SELECT name FROM vendors WHERE id <> ? AND ((gstin <> '' AND gstin = ?) OR (name = ? AND kind = ?))", (vid or 0, gstin, name, kind)).fetchone()
        if twin:
            raise Problem(f"{twin['name']} is already in the list.")
        if vid:
            old = one(con, "vendors", vid, "vendor")
            same_rev(old, f.get("rev"), "vendor")
            con.execute("UPDATE vendors SET name=?, kind=?, gstin=?, state_code=?, address=?, contact=?, phone=?, email=?, msme=?, tds_kind=?, tds_pct=?, pay_days=?, rev=rev+1 WHERE id=?", (*vals, vid))
            if (old["kind"], old["msme"]) != (kind, vals[8]):
                from .tax import right_heading
                right_heading(con, user, vid)
            log(con, user, "vendor", vid, "Saved")
        else:
            vid = con.execute("INSERT INTO vendors (name, kind, gstin, state_code, address, contact, phone, email, msme, tds_kind, tds_pct, pay_days, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (*vals, now())).lastrowid
            log(con, user, "vendor", vid, "Added", name)
    return vid


def vendor(con, vid):
    v = one(con, "vendors", as_id(vid, "Vendor"), "vendor")
    if not v["active"]:
        raise Problem(f"{v['name']} is inactive.")
    return v


# ------------------------------------------------------------------ what a project needs
def save_need(con, user, pid, f, nid=None):
    descr, unit, line = text(f.get("descr"), "Material", 400, need=True), text(f.get("unit"), "Unit", 20, need=True), choice(f.get("line"), LINES, "Service line")
    qty = number(f.get("qty"), "Quantity", low=to_dec("0.0001"))
    on_site = day(f.get("on_site"), "Required at site")
    lead = int(to_dec(number(f.get("lead_days"), "Vendor lead time", high=to_dec(365), places=0)))
    by = (D(on_site) - timedelta(days=lead + SAFE_DAYS)).isoformat()
    with tx(con):
        live(con, pid)
        if nid:
            n = one(con, "needs", nid, "material")
            same_rev(n, f.get("rev"), "material")
            if n["project_id"] != pid:
                raise Problem("That material belongs to another project.")
            if to_dec(qty) < ordered(con, nid):
                raise Problem("More than that is already ordered.")
            con.execute("UPDATE needs SET descr=?, unit=?, line=?, qty=?, on_site=?, lead_days=?, order_by=?, rev=rev+1 WHERE id=?", (descr, unit, line, qty, on_site, lead, by, nid))
        else:
            nid = con.execute("INSERT INTO needs (project_id, line, descr, unit, qty, on_site, lead_days, order_by, created_at) VALUES (?,?,?,?,?,?,?,?,?)", (pid, line, descr, unit, qty, on_site, lead, by, now())).lastrowid
        log(con, user, "project", pid, "Material planned", f"{descr[:120]}, by {show_date(on_site)}")
    return nid


def needs_from_order(con, user, pid):
    """One material line for each ordered item, timed from the first site task of its service line."""
    with tx(con):
        p = live(con, pid)
        have = {r[0] for r in con.execute("SELECT order_line_id FROM needs WHERE project_id = ? AND order_line_id IS NOT NULL", (pid,))}
        first = {r[0]: r[1] for r in con.execute("SELECT line, MIN(start) FROM tasks WHERE project_id = ? AND phase = 'Site Work' GROUP BY line", (pid,))}
        n = 0
        for o in con.execute("SELECT * FROM order_lines WHERE project_id = ? AND line <> 'co' ORDER BY pos", (pid,)).fetchall():
            if o["id"] in have:
                continue
            site = first.get(o["line"]) or p["handover"]
            con.execute("INSERT INTO needs (project_id, order_line_id, line, descr, unit, qty, on_site, lead_days, order_by, cost, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (pid, o["id"], o["line"], o["descr"][:400], o["unit"], o["qty"], site, 14, (D(site) - timedelta(days=14 + SAFE_DAYS)).isoformat(), o["cost"], now()))
            n += 1
        if not n:
            raise Problem("Every ordered item is already in the material plan.")
        log(con, user, "project", pid, "Material planned", f"{n} from the order")
    return n


def drop_need(con, user, nid, rev):
    with tx(con):
        n = one(con, "needs", nid, "material")
        same_rev(n, rev, "material")
        if ordered(con, nid):
            raise Problem("Some of it is already ordered.")
        con.execute("UPDATE needs SET dropped = 1 - dropped, rev = rev + 1 WHERE id = ?", (nid,))
        log(con, user, "project", n["project_id"], "Material not required" if not n["dropped"] else "Material requirement restored", n["descr"][:120])
    return n["project_id"]


def _qty(con, sql, *a):
    return sum((to_dec(r[0]) for r in con.execute(sql, a)), D0)


def ordered(con, nid):
    """How much is on order. Of an order closed early, only what came counts, so the rest shows as still to order."""
    return _qty(con, "SELECT l.qty FROM po_lines l JOIN pos p ON p.id = l.po_id WHERE l.need_id = ? AND p.status NOT IN ('Cancelled', 'Closed')", nid) + _qty(
        con, "SELECT g.qty FROM grn_lines g JOIN po_lines l ON l.id = g.po_line_id JOIN pos p ON p.id = l.po_id WHERE l.need_id = ? AND p.status = 'Closed'", nid) - _sent_back(con, nid, "Closed")


def _sent_back(con, nid, status=""):
    return _qty(con, "SELECT m.qty FROM stock_moves m JOIN po_lines l ON l.id = m.po_line_id JOIN pos p ON p.id = l.po_id WHERE m.kind = 'Returned' AND l.need_id = ? AND (? = '' OR p.status = ?)", nid, status, status)


def needs_of(con, pid):
    out = []
    for n in con.execute("SELECT * FROM needs WHERE project_id = ? AND dropped = 0 ORDER BY order_by, id", (pid,)):
        got = _qty(con, "SELECT g.qty FROM grn_lines g JOIN po_lines l ON l.id = g.po_line_id WHERE l.need_id = ?", n["id"]) - _sent_back(con, n["id"])
        due = con.execute("SELECT MIN(p.due) FROM pos p JOIN po_lines l ON l.po_id = p.id WHERE l.need_id = ? AND p.status IN ('Approved', 'Sent', 'Part Received')", (n["id"],)).fetchone()[0]
        o, q = ordered(con, n["id"]), to_dec(n["qty"])
        st = "At Site" if got >= q else "To Order" if not o else "Part Ordered" if o < q else "Part Received" if got else "Ordered"
        out.append({**dict(n), "ordered": o, "got": got, "status": st, "due": due, "late": (st in ("To Order", "Part Ordered") and n["order_by"] < today()) or (st in ("Ordered", "Part Received") and bool(due) and due > n["on_site"])})
    return out


# ------------------------------------------------------------------ orders to vendors
def po_lines(con, pid):
    return [dict(r) for r in con.execute("SELECT * FROM po_lines WHERE po_id = ? ORDER BY pos", (pid,))]


def _clean(con, rows, project):
    gst_rates, chart = get_setting(con, "gst_rates"), books.chart(con)
    out = []
    for r in rows:
        if not str(r.get("descr") or "").strip() and not str(r.get("rate") or "").strip():
            continue
        i = len(out) + 1
        code = as_id(r.get("account"), f"Row {i}, account head")
        a = chart.get(code)
        if not a or not (a["type"] == "Expense" or a["head"] in ("Property, Plant and Equipment", "Intangible Assets")) or a["side"] != "Dr":
            raise Problem(f"Row {i}, account head: choose one from the list.")
        line = HQ if a["split"] == "company" else choice(r.get("line"), LINES if a["split"] == "line" else books.ALL, f"Row {i}, service line")
        nid = as_id(r["need_id"], f"Row {i}, material") if r.get("need_id") else None
        if nid:
            n = one(con, "needs", nid, "material")
            if n["project_id"] != project:
                raise Problem(f"Row {i}: that material belongs to another project.")
        qty, rate = number(r.get("qty"), f"Row {i}, quantity", low=to_dec("0.0001")), number(r.get("rate"), f"Row {i}, rate", low=to_dec("0.01"), places=2)
        out.append({"need_id": nid, "line": line, "account": code, "descr": text(r.get("descr"), f"Row {i}, item", 1000, need=True), "hsn": hsn(r.get("hsn")), "unit": text(r.get("unit"), f"Row {i}, unit", 20, need=True),
                    "qty": qty, "rate": rate, "gst_pct": choice(str(r.get("gst_pct")), {*gst_rates, "0"}, f"Row {i}, GST"), "amount": paise(to_dec(qty) * to_dec(rate))})
    if not out:
        raise Problem("Add at least one item.")
    if len(out) > 500:
        raise Problem("An order can hold 500 items.")
    if sum(x["amount"] for x in out) >= MOST:
        raise Problem("The total is ₹1,000 crore or more. Check the quantities and rates.")
    return out


def intra(con, vend):
    return tax_type(get_setting(con, "company")["gstin"], vend["state_code"], vend["gstin"]) == "INTRA"


def po_totals(con, vend, lines):
    taxed = [(x["amount"] if "amount" in x else paise(to_dec(x["qty"]) * to_dec(x["rate"])), x["gst_pct"]) for x in lines]
    base = sum(a for a, _ in taxed)
    c, s, i, table = gst(taxed, intra(con, vend)) if vend["gstin"] else (0, 0, 0, [])
    rnd, grand = to_rupee(base + c + s + i)
    return {"taxable": base, "cgst": c, "sgst": s, "igst": i, "tax": c + s + i, "round_off": rnd, "grand": grand, "table": table}


def save_po(con, user, f, rows, oid=None):
    kind = choice(f.get("kind"), PO_KINDS, "Kind")
    dated = day(f.get("dated") or today(), "Date")
    due = day(f.get("due"), "Completion date" if kind == "Work" else "Delivery date", not_before=dated)
    ret = number(f.get("retention_pct"), "Retention %", high=to_dec(20), places=2)
    with tx(con):
        v = vendor(con, f.get("vendor_id"))
        pid = as_id(f["project_id"], "Project") if f.get("project_id") else None
        if pid:
            live(con, pid, ended=True)
        lines = _clean(con, rows if v["gstin"] else [{**r, "gst_pct": "0"} for r in rows], pid)      # no GSTIN, no GST
        t = po_totals(con, v, lines)
        vals = (kind, v["id"], pid, dated, due, text(f.get("place"), "Deliver to", 300), text(f.get("terms"), "Terms", 4000), ret, t["taxable"], t["tax"], t["grand"])
        if oid:
            o = one(con, "pos", oid, "order")
            same_rev(o, f.get("rev"), "order")
            if o["status"] != "Draft":
                raise Problem("Only a draft can be changed.")
            if o["kind"] != kind:
                raise Problem("The kind of order cannot change, because its number shows it. Cancel this one and start another.")
            con.execute("UPDATE pos SET kind=?, vendor_id=?, project_id=?, dated=?, due=?, place=?, terms=?, retention_pct=?, taxable=?, tax=?, grand=?, rev=rev+1 WHERE id=?", (*vals, oid))
            con.execute("DELETE FROM po_lines WHERE po_id = ?", (oid,))
            log(con, user, "po", oid, "Saved")
        else:
            no = next_number(con, "work" if kind == "Work" else "po", dated)
            oid = con.execute("INSERT INTO pos (kind, vendor_id, project_id, dated, due, place, terms, retention_pct, taxable, tax, grand, number, status, owner_id, status_at, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'Draft',?,?,?)",
                              (*vals, no, user["id"], now(), now())).lastrowid
            log(con, user, "po", oid, "Started", no)
        con.executemany("INSERT INTO po_lines (po_id, pos, need_id, line, account, descr, hsn, unit, qty, rate, gst_pct) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        [(oid, i, x["need_id"], x["line"], x["account"], x["descr"], x["hsn"], x["unit"], x["qty"], x["rate"], x["gst_pct"]) for i, x in enumerate(lines)])
    return oid


def po_reasons(con, o):
    """Why an order needs a second person."""
    out, limit = [], paise(to_dec(get_setting(con, "limits")["po_value"]))
    if o["taxable"] >= limit:
        out.append(f"{inr(limit)} or more excluding GST")
    if o["project_id"]:
        p = one(con, "projects", o["project_id"], "project")
        from .plan import money_of
        m = money_of(con, p)
        after = m["spent"] + m["to_come"] + (0 if o["status"] in ("Approved", "Sent", "Part Received", "Received") else o["taxable"])
        if after > m["budget"]:
            out.append("It exceeds the project budget")
    for x in con.execute("SELECT l.descr, l.rate, l.qty, n.id nid, n.cost, n.qty nq FROM po_lines l JOIN needs n ON n.id = l.need_id WHERE l.po_id = ?", (o["id"],)).fetchall():
        if to_dec(x["cost"]) and to_dec(x["rate"]) > to_dec(x["cost"]):
            out.append(f"Rate higher than the quotation cost: {x['descr'][:60]}")
        if ordered(con, x["nid"]) > to_dec(x["nq"]):
            out.append(f"Quantity exceeds the project requirement: {x['descr'][:60]}")
    return list(dict.fromkeys(out))


PO_STEPS = {"Draft": ["Waiting For Approval", "Approved", "Cancelled"], "Waiting For Approval": ["Approved", "Draft"], "Approved": ["Sent", "Draft", "Cancelled"], "Sent": ["Cancelled", "Closed"], "Part Received": ["Closed"], "Received": ["Closed"], "Closed": [], "Cancelled": []}


def move_po(con, user, oid, f):
    to = f.get("to")
    with tx(con):
        o = one(con, "pos", oid, "order")
        same_rev(o, f.get("rev"), "order")
        if to == "Submit" and o["status"] == "Draft":
            if o["project_id"]:
                live(con, o["project_id"], ended=True)
            why = po_reasons(con, o)
            to = "Waiting For Approval" if why else "Approved"
            con.execute("UPDATE pos SET status = ?, needs_ok = ?, reason = '', submitted_by = ?, status_at = ?, rev = rev + 1 WHERE id = ?", (to, "\n".join(why), user["id"], now(), oid))
            log(con, user, "po", oid, "Sent for approval" if why else "Approved within the limits", "; ".join(why))
            return to
        if to not in PO_STEPS[o["status"]] or o["status"] == "Draft" and to != "Cancelled":
            raise Problem(f"An order that is {official(o['status'], 'Order to vendor').lower()} cannot become {official(to, 'Order to vendor').lower()}.")
        note, who = "", None
        if o["status"] == "Waiting For Approval":
            mine = made_by(con, user, "po", oid, "Started", "Saved", "Sent for approval")
            if to == "Approved":
                if not can(user, "buy.approve"):
                    raise Problem("Your role is not authorised to approve orders.")
                if mine:
                    raise Problem("You prepared this order, so a second person must approve it.")
                who = user["id"]
            else:
                if not mine and not can(user, "buy.approve"):
                    raise Problem("Your role is not authorised to return this order.")
                note = text(f.get("reason"), "Correction required", 300, need=user["id"] != o["submitted_by"])
        elif to in ("Draft", "Cancelled", "Closed"):
            note = text(f.get("reason"), "Reason", 300, need=to != "Closed" or o["status"] != "Received")
        if to == "Cancelled" and con.execute("SELECT 1 FROM vbills WHERE po_id = ? AND status <> 'Cancelled'", (oid,)).fetchone():
            raise Problem("A vendor bill is entered against this order. Cancel the bill first.")
        if to == "Closed" and o["status"] == "Sent":
            raise Problem("No material has been received against this order. Cancel it instead.")
        con.execute("UPDATE pos SET status = ?, reason = ?, approved_by = COALESCE(?, approved_by), status_at = ?, rev = rev + 1 WHERE id = ?", (to, note, who, now(), oid))
        if to == "Draft":
            con.execute("UPDATE pos SET approved_by = NULL, needs_ok = '' WHERE id = ?", (oid,))
        log(con, user, "po", oid, "Returned" if to == "Draft" else to, note)
    return to


# ------------------------------------------------------------------ receipts and stock
def got_by_line(con, oid):
    """Accepted, less what was returned to the vendor."""
    out = {}
    for r in con.execute("SELECT g.po_line_id, g.qty FROM grn_lines g JOIN po_lines l ON l.id = g.po_line_id WHERE l.po_id = ?", (oid,)):
        out[r[0]] = out.get(r[0], D0) + to_dec(r[1])
    for r in con.execute("SELECT m.po_line_id, m.qty FROM stock_moves m JOIN po_lines l ON l.id = m.po_line_id WHERE l.po_id = ? AND m.kind = 'Returned'", (oid,)):
        out[r[0]] = out.get(r[0], D0) - to_dec(r[1])
    return out


def billed_by_line(con, oid):
    out = {}
    for r in con.execute("SELECT b.po_line_id, b.qty FROM vbill_lines b JOIN vbills v ON v.id = b.vbill_id JOIN po_lines l ON l.id = b.po_line_id WHERE l.po_id = ? AND v.status <> 'Cancelled'", (oid,)):
        out[r[0]] = out.get(r[0], D0) + to_dec(r[1])
    return out


def billed_of(con, line):
    """Quantity of one PO line on posted bills."""
    return sum((to_dec(r[0]) for r in con.execute("SELECT b.qty FROM vbill_lines b JOIN vbills v ON v.id = b.vbill_id WHERE b.po_line_id = ? AND v.status = 'Posted'", (line,))), D0)


def receive(con, user, oid, f, rows):
    d = day(f.get("day"), "Day")
    if d > today():
        raise Problem("Day cannot be in the future.")
    challan, note = text(f.get("challan"), "Challan number", 60), text(f.get("note"), "Note", 600)
    with tx(con):
        o = one(con, "pos", oid, "order")
        if o["status"] not in ("Sent", "Part Received", "Received"):
            raise Problem(f"This order is {official(o['status'], 'Order to vendor').lower()}, so no receipt can be recorded against it.")
        if d < o["dated"]:
            raise Problem(f"Day cannot be before the order date, {show_date(o['dated'])}.")
        if o["project_id"]:
            live(con, o["project_id"], ended=True)
        if challan and con.execute("SELECT 1 FROM grns g JOIN pos p ON p.id = g.po_id WHERE p.vendor_id = ? AND g.challan = ? COLLATE NOCASE AND g.day = ?", (o["vendor_id"], challan, d)).fetchone():
            raise Problem(f"Challan {challan} is already entered for this day.")
        lines, got, take = {x["id"]: x for x in po_lines(con, oid)}, got_by_line(con, oid), []
        billed, here = billed_by_line(con, oid), {r["id"]: r["left"] for r in stock(con, o["project_id"])} if o["project_id"] else {}
        for r in rows:
            x = lines.get(as_id(r.get("po_line_id"), "Item"))
            if not x:
                raise Problem("That item is not on this order.")
            q, bad = to_dec(number(r.get("qty"), x["descr"][:40], low=-got.get(x["id"], D0))), to_dec(number(r.get("rejected"), "Rejected"))
            if q < 0:                                           # an earlier receipt was typed wrongly: the difference, with a reason
                if not note:
                    raise Problem("Enter in the note the reason for reducing the received quantity.")
                if got.get(x["id"], D0) + q < billed.get(x["id"], D0):
                    raise Problem(f"{x['descr'][:60]}: {billed[x['id']]:f} is already billed by the vendor, so it cannot go below that.")
                if here.get(x["id"], -q) + q < 0:
                    raise Problem(f"{x['descr'][:60]}: only {here[x['id']]:f} is left at site. Correct the consumption entry first.")
            if x["id"] in here:
                here[x["id"]] += q                                # the same item may be there twice
            if q + got.get(x["id"], D0) > to_dec(x["qty"]):
                raise Problem(f"{x['descr'][:60]}: that is more than was ordered. Accept the ordered quantity, or change the order.")
            if q or bad:
                got[x["id"]] = got.get(x["id"], D0) + q
                take.append((x["id"], f"{q:f}", f"{bad:f}"))
        if not take:
            raise Problem("Enter a quantity against at least one item.")
        gid = con.execute("INSERT INTO grns (number, po_id, day, challan, note, user_id, created_at) VALUES (?,?,?,?,?,?,?)", (next_number(con, "grn", d), oid, d, challan, note, user["id"], now())).lastrowid
        con.executemany("INSERT INTO grn_lines (grn_id, po_line_id, qty, rejected) VALUES (?,?,?,?)", [(gid, *t) for t in take])
        st = _come(got, lines)
        con.execute("UPDATE pos SET status = ?, status_at = ?, rev = rev + 1 WHERE id = ?", (st, now(), oid))
        less = any(to_dec(t[1]) < 0 for t in take)
        log(con, user, "po", oid, "Receipt corrected" if less else st if any(got.values()) else "Rejected at site", note)
    return st


def _come(got, lines):
    """The order's status from what has come."""
    return "Received" if all(got.get(k, D0) >= to_dec(x["qty"]) for k, x in lines.items()) else "Part Received" if any(got.values()) else "Sent"


def stock(con, pid):
    """What is at site: received, less used, wasted, returned, and moved to the store."""
    out = {}
    for r in con.execute("SELECT l.id, l.descr, l.unit, l.line, l.rate, g.qty, p.number FROM grn_lines g JOIN po_lines l ON l.id = g.po_line_id JOIN pos p ON p.id = l.po_id JOIN accounts a ON a.code = l.account "
                         "WHERE p.project_id = ? AND p.kind = 'Purchase' AND a.grp = 'Materials' ORDER BY l.id", (pid,)):
        x = out.setdefault(r["id"], {"id": r["id"], "descr": r["descr"], "unit": r["unit"], "line": r["line"], "rate": r["rate"], "number": r["number"], "in": D0, "Used": D0, "Wasted": D0, "Returned": D0, "Moved": D0})
        x["in"] += to_dec(r["qty"])
    for r in con.execute("SELECT po_line_id, kind, qty FROM stock_moves WHERE project_id = ?", (pid,)):
        if r["po_line_id"] in out:
            out[r["po_line_id"]][r["kind"]] += to_dec(r["qty"])
    rows = [x for x in out.values() if x["in"]]
    for x in rows:
        x["left"] = x["in"] - x["Used"] - x["Wasted"] - x["Returned"] - x["Moved"]
    return rows


def use_stock(con, user, pid, f):
    kind, d = choice(f.get("kind"), ("Used", "Wasted", "Returned"), "Transaction type"), day(f.get("day"), "Day")
    if d > today():
        raise Problem("Day cannot be in the future.")
    note = text(f.get("note"), "Note", 300, need=kind != "Used" or str(f.get("qty") or "").strip().startswith("-"))
    with tx(con):
        live(con, pid, ended=True)
        x = next((r for r in stock(con, pid) if r["id"] == as_id(f.get("po_line_id"), "Material")), None)
        if not x:
            raise Problem("That material is not at this site.")
        q = to_dec(number(f.get("qty"), "Quantity", low=-x[kind]))
        if not q:
            raise Problem("Quantity is needed.")
        if kind == "Returned" and q < 0:                          # taking a return back: not when the vendor has already sent the replacement
            pl = con.execute("SELECT po_id, qty FROM po_lines WHERE id = ?", (x["id"],)).fetchone()
            if got_by_line(con, pl["po_id"]).get(x["id"], D0) - q > to_dec(pl["qty"]):
                raise Problem("The vendor has already sent the replacement, so this return cannot be reversed. The stock would exceed the ordered quantity.")
        if q > x["left"]:
            raise Problem(f"Only {x['left']:f} {x['unit']} is at site.")
        con.execute("INSERT INTO stock_moves (project_id, po_line_id, kind, qty, day, note, user_id, created_at) VALUES (?,?,?,?,?,?,?,?)", (pid, x["id"], kind, f"{q:f}", d, note, user["id"], now()))
        if kind == "Returned":                                      # the vendor owes it again, unless the order is closed
            o = con.execute("SELECT o.* FROM pos o JOIN po_lines l ON l.po_id = o.id WHERE l.id = ?", (x["id"],)).fetchone()
            if o["status"] != "Closed":
                con.execute("UPDATE pos SET status = ?, status_at = ?, rev = rev + 1 WHERE id = ?", (_come(got_by_line(con, o["id"]), {r["id"]: r for r in po_lines(con, o["id"])}), now(), o["id"]))
            log(con, user, "po", o["id"], "Returned", f"{q:f} {x['unit']}, {x['descr'][:100]}. {note}")
        log(con, user, "project", pid, f"Material {'returned' if kind == 'Returned' else kind.lower()}", f"{q:f} {x['unit']}, {x['descr'][:100]}. {note}".strip())


# ------------------------------------------------------------------ vendor bills
def save_bill(con, user, f, rows):
    """Enters a vendor's bill. It goes to the accounts at once when it agrees with the order and the receipt."""
    no, bdate = text(f.get("bill_no"), "Vendor's bill number", 40, need=True), day(f.get("bill_date"), "Bill date")
    if bdate > today():
        raise Problem("Bill date cannot be in the future.")
    rc = f.get("reverse_charge") == "yes"
    with tx(con):
        v = vendor(con, f.get("vendor_id"))
        o = one(con, "pos", as_id(f["po_id"], "Order"), "order") if f.get("po_id") else None
        if o and o["vendor_id"] != v["id"]:
            raise Problem("That order is with another vendor.")
        if o and o["status"] in ("Draft", "Waiting For Approval", "Approved", "Cancelled"):
            raise Problem(f"That order is {official(o['status'], 'Order to vendor').lower()}, so it cannot be billed yet.")
        pid = o["project_id"] if o else (as_id(f["project_id"], "Project") if f.get("project_id") else None)
        if pid:
            one(con, "projects", pid, "project")
        books.open_day(con, bdate)
        fy = financial_year(bdate)
        if con.execute("SELECT 1 FROM vbills WHERE vendor_id = ? AND bill_no = ? AND fy = ? AND status <> 'Cancelled'", (v["id"], no, fy)).fetchone():
            raise Problem(f"Bill {no} from {v['name']} is already entered this year.")
        lines = _clean(con, [{**r, "need_id": None, **({} if v["gstin"] or rc else {"gst_pct": "0"})} for r in rows], pid)
        kept = [r for r in rows if str(r.get("descr") or "").strip() or str(r.get("rate") or "").strip()]
        mine = {x["id"]: x for x in po_lines(con, o["id"])} if o else {}
        for x, r in zip(lines, kept, strict=True):
            x["po_line_id"] = as_id(r["po_line_id"], "Item") if r.get("po_line_id") else None
            if x["po_line_id"] and x["po_line_id"] not in mine:
                raise Problem("That item is not on this order.")
        base = sum(x["amount"] for x in lines)
        taxed = [(x["amount"], x["gst_pct"]) for x in lines]
        c = s = i = 0
        if v["gstin"] or rc:
            c, s, i, _ = gst(taxed, intra(con, v))
        own = str(f.get("total") or "").strip() or None          # words here are refused below, not passed over
        gross = base + (0 if rc else c + s + i)
        rnd, total = to_rupee(gross)
        if own is not None:
            total = books.money_in(f.get("total"), "Total on the bill")
            rnd = total - gross
            if abs(rnd) > 100:
                raise Problem(f"The items and GST total {inr(gross)}, but the bill total is {inr(total)}. Check the rates and the GST.")
        tds_kind = choice(f.get("tds_kind") or "", ("", *TDS_KINDS), "TDS")
        tds = books.money_in(f.get("tds"), "TDS", need=bool(tds_kind))
        if tds and not tds_kind:
            raise Problem("TDS: choose what kind it is.")
        ret = books.money_in(f.get("retention"), "Retention", need=False)
        payable = total - tds - ret
        if payable < 0 or tds > base:
            raise Problem("TDS and retention are more than the bill.")
        why = _check(con, o, mine, lines, base, ret)
        days = v["pay_days"]
        due = day(f.get("due"), "Due date", not_before=bdate) if f.get("due") else (D(bdate) + timedelta(days=days)).isoformat()
        bid = con.execute("INSERT INTO vbills (number, vendor_id, po_id, project_id, bill_no, bill_date, fy, due, reverse_charge, status, needs_ok, taxable, cgst, sgst, igst, round_off, total, tds_kind, tds, retention, payable, entered_by, status_at, created_at) "
                          "VALUES (?,?,?,?,?,?,?,?,?,'Waiting For Approval',?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (next_number(con, "vbill", bdate), v["id"], o["id"] if o else None, pid, no, bdate, fy, due, int(rc), "\n".join(why), base, c, s, i, rnd, total, tds_kind, tds, ret, payable, user["id"], now(), now())).lastrowid
        con.executemany("INSERT INTO vbill_lines (vbill_id, pos, po_line_id, line, account, descr, qty, rate, gst_pct, amount) VALUES (?,?,?,?,?,?,?,?,?,?)",
                        [(bid, n, x["po_line_id"], x["line"], x["account"], x["descr"], x["qty"], x["rate"], x["gst_pct"], x["amount"]) for n, x in enumerate(lines)])
        log(con, user, "vbill", bid, "Entered", f"{no} from {v['name']}" + (f". Needs approval: {'; '.join(why)}" if why else ""))
        if not why:
            _post_bill(con, user, bid, None)
    return bid, why


def _check(con, o, mine, lines, base, ret):
    """The three-way check: ordered, received, billed."""
    if not o:
        return ["No purchase order reference"] if base >= paise(to_dec(get_setting(con, "limits")["pay_value"])) else []
    out, got, billed = [], got_by_line(con, o["id"]), billed_by_line(con, o["id"])
    for x in lines:
        p = mine.get(x["po_line_id"])
        if not p:
            out.append(f"Not on the order: {x['descr'][:60]}")
            continue
        billed[p["id"]] = billed.get(p["id"], D0) + to_dec(x["qty"])
        if billed[p["id"]] > got.get(p["id"], D0):
            out.append(f"Billed quantity exceeds received quantity: {p['descr'][:60]}")
        if to_dec(x["rate"]) > to_dec(p["rate"]):
            out.append(f"Rate higher than the order: {p['descr'][:60]}")
        if to_dec(x["gst_pct"]) != to_dec(p["gst_pct"]):
            out.append(f"GST rate differs from the order: {p['descr'][:60]}")
        if x["account"] != p["account"] or x["line"] != p["line"]:
            out.append(f"Account head or service line differs from the order: {p['descr'][:60]}")
    want = whole(base * to_dec(o["retention_pct"]) / D100)
    if ret + 100 < want:
        out.append(f"Retention is less than the {o['retention_pct']}% agreed")
    return list(dict.fromkeys(out))


def payable_account(v):
    small = v["msme"] in ("Micro", "Small")
    return {("Vendor", True): 1301, ("Vendor", False): 1302, ("Subcontractor", True): 1303, ("Subcontractor", False): 1304}[(v["kind"], small)]


def _post_bill(con, user, bid, approver):
    b = one(con, "vbills", bid, "vendor bill")
    v = one(con, "vendors", b["vendor_id"], "vendor")
    rows = con.execute("SELECT * FROM vbill_lines WHERE vbill_id = ? ORDER BY pos", (bid,)).fetchall()
    by = {}
    out = []
    for r in rows:
        by[r["line"]] = by.get(r["line"], 0) + r["amount"]
        out.append(ln(r["account"], r["line"], r["amount"], b["project_id"]))
    party, doc = ("vendor", v["id"]), ("vbill", bid)
    tax = (b["cgst"], b["sgst"], b["igst"])
    if b["reverse_charge"]:
        out += [ln(a, HQ, x) for a, x in zip(books.IN, tax, strict=True)] + [ln(a, HQ, -x) for a, x in zip(RCM, tax, strict=True)]
    else:
        out.append(ln(INPUT_WAIT, HQ, sum(tax), doc=doc))
    out.append(ln(ROUND, HQ, b["round_off"]))
    acct = payable_account(v)
    out += [ln(acct, k, -x, b["project_id"], party, doc) for k, x in share(b["payable"], by).items()]
    out += [ln(SUB_RETENTION, k, -x, b["project_id"], party, ("vretention", bid)) for k, x in share(b["retention"], by).items() if x]
    if b["tds"]:
        out.append(ln(TDS_KINDS[b["tds_kind"]], HQ, -b["tds"], party=party))
    books.post(con, user, "vbill", bid, b["bill_date"], f"Bill {b['bill_no']}, {v['name']}", out)
    con.execute("UPDATE vbills SET status = 'Posted', approved_by = ?, status_at = ?, rev = rev + 1 WHERE id = ?", (approver, now(), bid))
    log(con, user, "vbill", bid, "Posted")


def decide_bill(con, user, bid, f):
    ok = f.get("to") == "Posted"
    with tx(con):
        b = one(con, "vbills", bid, "vendor bill")
        same_rev(b, f.get("rev"), "vendor bill")
        if ok:
            if b["status"] != "Waiting For Approval":
                raise Problem("This bill is already decided.")
            if not can(user, "buy.approve"):
                raise Problem("Your role is not authorised to approve bills.")
            if b["entered_by"] == user["id"]:
                raise Problem("You recorded this bill, so a second person must approve it.")
            log(con, user, "vbill", bid, "Approved", text(f.get("reason"), "Note", 300))
            _post_bill(con, user, bid, user["id"])
            return "Posted"
        why = text(f.get("reason"), "Reason", 300, need=True)
        if b["status"] == "Cancelled":
            raise Problem("This bill is already cancelled.")
        if b["status"] == "Posted":
            if b["in_2b"]:
                raise Problem("Its ITC is already availed. Ask the vendor for a credit note, and enter it on this page.")
            if credits_of(con, bid):
                raise Problem("A vendor's credit note is entered against this bill. Cancel that first.")
            left = owed(con, "vbill", bid, PAYABLES)
            if -sum(left.values()) != b["payable"] or con.execute("SELECT 1 FROM money_for x JOIN moneys m ON m.id = x.money_id WHERE x.doc_kind IN ('vbill', 'vretention') AND x.doc_id = ? AND m.status <> 'Reversed'", (bid,)).fetchone():
                raise Problem("A payment is recorded against this bill. Reverse the payment first.")
            books.undo_document(con, user, "vbill", bid, max(today(), b["bill_date"]), f"Bill {b['bill_no']} cancelled: {why}")
        con.execute("UPDATE vbills SET status = 'Cancelled', reason = ?, status_at = ?, rev = rev + 1 WHERE id = ?", (why, now(), bid))
        log(con, user, "vbill", bid, "Cancelled", why)
    return "Cancelled"


def seen_in_2b(con, user, bid, f):
    """The vendor's filing shows this bill, so its ITC can be used."""
    with tx(con):
        b = one(con, "vbills", bid, "vendor bill")
        same_rev(b, f.get("rev"), "vendor bill")
        if b["status"] != "Posted" or b["reverse_charge"] or b["in_2b"] or not b["cgst"] + b["sgst"] + b["igst"]:
            raise Problem("There is no ITC pending on this bill.")
        d = day(f.get("day") or today(), "Date", not_before=b["bill_date"])
        if d > today():
            raise Problem("Date cannot be in the future.")
        cr = credits_of(con, bid)
        tax = tuple(max(0, b[k] - sum(x[k] for x in cr)) for k in ("cgst", "sgst", "igst"))      # a note may be a rupee more than the bill
        if not any(tax):
            raise Problem("The vendor's credit notes have reversed the full GST on this bill, so no ITC is available.")
        books.post(con, user, "gst_credit", bid, d, f"ITC on bill {b['bill_no']}", [ln(a, HQ, x) for a, x in zip(books.IN, tax, strict=True)] + [ln(INPUT_WAIT, HQ, -sum(tax), doc=("vbill", bid))])
        con.execute("UPDATE vbills SET in_2b = ?, rev = rev + 1 WHERE id = ?", (d, bid))
        con.execute("UPDATE vcredits SET before_2b = 1 WHERE vbill_id = ? AND status = 'Posted'", (bid,))      # the ITC availed is less these notes, whatever is posted again later
        log(con, user, "vbill", bid, "ITC availed", show_date(d))


def itc_open(con, bid):
    """The bill's ITC was reversed and is pending again, so its notes are counted afresh when it is next availed."""
    con.execute("UPDATE vbills SET in_2b = '' WHERE id = ?", (bid,))
    con.execute("UPDATE vcredits SET before_2b = 0 WHERE vbill_id = ?", (bid,))


def credits_of(con, bid, all_=False):
    return con.execute("SELECT x.*, u.name who FROM vcredits x JOIN users u ON u.id = x.user_id WHERE x.vbill_id = ? AND (? OR x.status = 'Posted') ORDER BY x.id", (bid, int(all_))).fetchall()


def credit_bill(con, user, bid, f):
    """The vendor's credit note against one posted bill: goods returned, a rate corrected. It takes back the cost and the ITC, and what we owe falls."""
    no, why, d = text(f.get("note_no"), "Vendor's credit note number", 40, need=True), text(f.get("reason"), "Reason", 300, need=True), day(f.get("dated") or today(), "Date")
    amt = books.money_in(f.get("amount"), "Amount excluding GST")
    if d > today():
        raise Problem("Date cannot be in the future.")
    with tx(con):
        b = one(con, "vbills", bid, "vendor bill")
        same_rev(b, f.get("rev"), "vendor bill")
        if b["status"] != "Posted":
            raise Problem("A credit note can be recorded only against a posted bill.")
        if d < b["bill_date"]:
            raise Problem("A credit note cannot be dated before its bill.")
        old = credits_of(con, bid)
        if any(x["note_no"].lower() == no.lower() for x in old):
            raise Problem(f"Credit note {no} is already entered on this bill.")
        before = sum(x["amount"] for x in old)
        if amt + before > b["taxable"]:
            raise Problem(f"The balance on this bill is {inr(b['taxable'] - before)}, excluding GST.")
        # worked out on the running total, so credits for the whole bill take back exactly its whole GST
        part = lambda k: whole(to_dec(b[k]) * (amt + before) / b["taxable"]) - sum(x[k] for x in old)  # noqa: E731
        c, s, i = part("cgst"), part("sgst"), part("igst")
        gross = amt + (0 if b["reverse_charge"] else c + s + i)
        rnd, total = to_rupee(gross)
        if amt + before == b["taxable"]:                          # the last of it: whatever the earlier notes left, never below nothing
            total = max(0, b["total"] - sum(x["total"] for x in old))
            rnd = total - gross
        if str(f.get("total") or "").strip():
            total = books.money_in(f.get("total"), "Total on the credit note")
            rnd = total - gross
            if abs(rnd) > 100:
                raise Problem(f"The amount and GST total {inr(gross)}, but the credit note total is {inr(total)}. Check it.")
        v = one(con, "vendors", b["vendor_id"], "vendor")
        party, doc = ("vendor", v["id"]), ("vbill", bid)
        room = {k: -x for k, x in owed(con, "vbill", bid, PAYABLES).items() if x < 0}
        from .bill import waiting_on
        take = min(total, max(0, sum(room.values()) - waiting_on(con, "vbill", bid)))
        out = [ln(a, k, x, b["project_id"], party, doc) for (k, a), x in share(take, room).items()] if take else []
        by = {}
        for r in con.execute("SELECT line, account, amount FROM vbill_lines WHERE vbill_id = ? ORDER BY pos", (bid,)):
            by[(r["line"], r["account"])] = by.get((r["line"], r["account"]), 0) + r["amount"]
        spare = total - take
        if spare:
            lines = {}
            for (k, _), x in by.items():
                lines[k] = lines.get(k, 0) + x
            adv = books.SUB_ADVANCE if v["kind"] == "Subcontractor" else books.VEND_ADVANCE
            out += [ln(adv, k, x, b["project_id"], party, ("advance", b["project_id"])) for k, x in share(spare, lines).items()]
        out += [ln(a, k, -x, b["project_id"]) for (k, a), x in share(amt, by).items()] + [ln(ROUND, HQ, -rnd)]
        if b["reverse_charge"]:
            out += [ln(a, HQ, -x) for a, x in zip(books.IN, (c, s, i), strict=True)] + [ln(a, HQ, x) for a, x in zip(RCM, (c, s, i), strict=True)]
        elif b["in_2b"]:
            out += [ln(a, HQ, -x) for a, x in zip(books.IN, (c, s, i), strict=True)]
        else:
            out.append(ln(INPUT_WAIT, HQ, -(c + s + i), doc=doc))
        cid = con.execute("INSERT INTO vcredits (vbill_id, note_no, dated, reason, amount, cgst, sgst, igst, round_off, total, advance, user_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (bid, no, d, why, amt, c, s, i, rnd, total, spare, user["id"], now())).lastrowid
        books.post(con, user, "vcredit", cid, d, f"Credit note {no} on bill {b['bill_no']}, {v['name']}", out)
        con.execute("UPDATE vbills SET rev = rev + 1 WHERE id = ?", (bid,))
        log(con, user, "vbill", bid, "Credit note", f"{no}, {inr(total)}: {why}")
    return cid


def credit_stays(con, x):
    """Why a vendor's credit note cannot be cancelled any more, or nothing."""
    b = one(con, "vbills", x["vbill_id"], "vendor bill")
    if b["in_2b"] and x["before_2b"]:
        return "ITC was availed after this credit note, so it is retained. Correct it with your chartered accountant."
    if x["advance"]:
        held = con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE account IN (?, ?) AND party_kind = 'vendor' AND party_id = ? AND doc_id IS ?", (books.VEND_ADVANCE, books.SUB_ADVANCE, b["vendor_id"], b["project_id"])).fetchone()[0]
        if held < x["advance"]:
            return "The advance it created is already adjusted against another bill."
    return ""


def cancel_credit(con, user, cid, f):
    why = text(f.get("reason"), "Reason", 300, need=True)
    with tx(con):
        x = one(con, "vcredits", cid, "credit note")
        same_rev(x, f.get("rev"), "credit note")
        b = one(con, "vbills", x["vbill_id"], "vendor bill")
        if x["status"] != "Posted":
            raise Problem("This credit note is already cancelled.")
        if stays := credit_stays(con, x):
            raise Problem(stays)
        books.undo_document(con, user, "vcredit", cid, max(today(), x["dated"]), f"Credit note {x['note_no']} cancelled: {why}")
        books.level_advances(con, user, "vcredit", cid, max(today(), x["dated"]), "vendor", b["vendor_id"])
        con.execute("UPDATE vcredits SET status = 'Cancelled', rev = rev + 1 WHERE id = ?", (cid,))
        con.execute("UPDATE vbills SET rev = rev + 1 WHERE id = ?", (b["id"],))
        log(con, user, "vbill", b["id"], "Credit note cancelled", f"{x['note_no']}: {why}")
    return b["id"]


def unbilled(con, pid=None):
    """{order: what it will still cost, in paise excluding GST} for the issued orders of one project or of all: what no bill covers, or only what was received when the order is closed."""
    of = "o.status IN ('Approved', 'Sent', 'Part Received', 'Received', 'Closed')" + ("" if pid is None else " AND o.project_id = ?")      # its own words, so that the index of the project is used
    arg = () if pid is None else (pid,)
    got, posted, out = {}, {}, {}
    for r in con.execute(f"SELECT g.po_line_id, g.qty FROM grn_lines g JOIN po_lines l ON l.id = g.po_line_id JOIN pos o ON o.id = l.po_id WHERE o.status = 'Closed' AND {of}", arg):  # noqa: S608 - a fixed condition
        got[r[0]] = got.get(r[0], D0) + to_dec(r[1])
    for r in con.execute(f"SELECT m.po_line_id, m.qty FROM stock_moves m JOIN po_lines l ON l.id = m.po_line_id JOIN pos o ON o.id = l.po_id WHERE m.kind = 'Returned' AND o.status = 'Closed' AND {of}", arg):  # noqa: S608
        got[r[0]] = got.get(r[0], D0) - to_dec(r[1])
    for r in con.execute(f"SELECT b.po_line_id, b.qty FROM vbill_lines b JOIN vbills v ON v.id = b.vbill_id JOIN po_lines l ON l.id = b.po_line_id JOIN pos o ON o.id = l.po_id WHERE v.status = 'Posted' AND {of}", arg):  # noqa: S608
        posted[r[0]] = posted.get(r[0], D0) + to_dec(r[1])
    for x in con.execute(f"SELECT l.id, l.po_id, l.qty, l.rate, o.status FROM po_lines l JOIN pos o ON o.id = l.po_id WHERE {of}", arg):  # noqa: S608
        full = got.get(x["id"], D0) if x["status"] == "Closed" else to_dec(x["qty"])
        out[x["po_id"]] = out.get(x["po_id"], 0) + max(0, paise((full - posted.get(x["id"], D0)) * to_dec(x["rate"])))
    return out


def still_to_bill(con, pid):
    """Cost already promised to vendors for this project and not yet billed, in paise excluding GST."""
    return sum(unbilled(con, pid).values())


def received_not_billed(con, upto):
    out = []
    got, billed = {}, {}
    for r in con.execute("SELECT l.po_line_id k, l.qty FROM grn_lines l JOIN grns g ON g.id = l.grn_id WHERE g.day <= ?", (upto,)):
        got[r["k"]] = got.get(r["k"], D0) + to_dec(r["qty"])
    for r in con.execute("SELECT po_line_id k, qty FROM stock_moves WHERE kind = 'Returned' AND day <= ?", (upto,)):
        got[r["k"]] = got.get(r["k"], D0) - to_dec(r["qty"])
    for r in con.execute("SELECT l.po_line_id k, l.qty FROM vbill_lines l JOIN vbills b ON b.id = l.vbill_id WHERE b.status = 'Posted' AND l.po_line_id IS NOT NULL AND b.bill_date <= ?", (upto,)):
        billed[r["k"]] = billed.get(r["k"], D0) + to_dec(r["qty"])
    for k, q in got.items():
        left = q - billed.get(k, D0)
        if left > 0:
            x = con.execute("SELECT l.*, p.number, p.vendor_id, p.project_id, v.name vendor FROM po_lines l JOIN pos p ON p.id = l.po_id JOIN vendors v ON v.id = p.vendor_id WHERE l.id = ?", (k,)).fetchone()
            if amt := paise(left * to_dec(x["rate"])):
                out.append({**dict(x), "amount": amt, "line": x["line"]})
    return out


