"""What follows by itself when a document of the other modules is saved, and what stops it before. One place, so that a step done on a page and one done on a document have the same effect.

  * An order saved from a quotation wins its opportunity. Its lines keep the package they had in the BOQ.
  * A vendor PO settles the requests and the agreed prices on its lines. A cancelled one gives them back.
  * A new vendor, or changed bank details, asks for a check by a second person."""
from . import process, recover, stores
from .db import get_setting, log, now, put_quiet, tx
from .presale import STAGES, done, move_stage, pass_by, propose
from .rules.calc import to_dec


def after(con, store, saved, user):
    """saved: [(folder, id)] of one request. Runs in the same transaction as the documents."""
    if not user:
        return
    for folder, i in dict.fromkeys((f, i) for f, i, *_ in saved):
        d = store.get_doc(folder, i) if folder in HANDLERS else None
        if d:
            HANDLERS[folder](con, store, d, user)


def _order(con, store, d, user):
    q = store.get_quote(d["quote_id"]) if d.get("quote_id") else None
    p = con.execute("SELECT * FROM projects WHERE ext = ?", (d["id"],)).fetchone()
    oid = (q or {}).get("opp_id")
    o = con.execute("SELECT * FROM opps WHERE id = ?", (oid,)).fetchone() if oid else None
    if d.get("status") == "Cancelled":
        if o and o["ordered"] == d["id"]:
            con.execute("UPDATE opps SET stage = 'Negotiation', ordered = '', closed_at = '', stage_at = ?, rev = rev + 1 WHERE id = ?", (now(), oid))
            log(con, user, "opp", oid, "Order cancelled", d.get("doc_no") or "")
        return
    if o and o["stage"] != "Won":
        con.execute("UPDATE opps SET stage = 'Won', ordered = ?, closed_at = ?, stage_at = ?, rev = rev + 1 WHERE id = ?", (d["id"], now(), now(), oid))
        con.execute("INSERT INTO opp_stages (opp_id, stage, at, user_id) VALUES (?, 'Won', ?, ?)", (oid, now(), user["id"]))
        log(con, user, "opp", oid, "Won", d.get("doc_no") or "")
        done(con, f"/opportunities/{oid}")
    if not p:
        return
    packs = {x.get("line_id"): x["package"] for x in d.get("items") or [] if x.get("package")}
    for r in con.execute("SELECT id, ext, line, hsn FROM order_lines WHERE project_id = ?", (p["id"],)).fetchall():
        if r["ext"] in packs and not con.execute("SELECT 1 FROM line_steps WHERE order_line_id = ?", (r["id"],)).fetchone():
            from .site import steps_of
            con.execute("INSERT INTO line_steps (order_line_id, steps, package) VALUES (?,?,?)", (r["id"], ",".join(steps_of(r, {})), packs[r["ext"]]))
    if p["status"] == "Live" and not con.execute("SELECT 1 FROM papers WHERE project_id = ? AND kind = 'Kick-Off'", (p["id"],)).fetchone() and not con.execute("SELECT 1 FROM work WHERE ref = ? AND title LIKE 'Kick-Off:%'", (f"/projects/{p['id']}",)).fetchone():
        propose(con, user, p["manager_id"], f"Kick-Off: {p['title']}", "", f"/projects/{p['id']}", p["number"])


def _quote(con, store, d, user):
    oid = d.get("opp_id")
    o = con.execute("SELECT * FROM opps WHERE id = ?", (oid,)).fetchone() if oid else None
    if not o or o["stage"] in ("Won", "Lost"):
        return
    if d.get("status") in ("Sent", "Negotiation") and o["stage"] != "Negotiation":
        move_stage(con, user, oid, "Negotiation" if STAGES.index(o["stage"]) >= STAGES.index("Quoted") and d.get("revision") else "Quoted")


def _purchase(con, store, d, user):
    if d.get("kind") != "vendor_po":
        return
    ids = {x["request_line"] for x in d.get("items") or [] if x.get("request_line")}
    rids = {r[0] for r in con.execute(f"SELECT DISTINCT request_id FROM request_lines WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))} if ids else set()  # noqa: S608 - question marks
    for rid in rids:
        stores.settle(con, user, rid)
    on = {x["lock_id"] for x in d.get("items") or [] if x.get("lock_id")} if d.get("status") != "Cancelled" else set()
    for k in con.execute("SELECT id FROM locks WHERE po = ?", (d["id"],)).fetchall():
        if k["id"] not in on:
            con.execute("UPDATE locks SET po = '' WHERE id = ?", (k["id"],))
    for i in on:
        con.execute("UPDATE locks SET po = ? WHERE id = ? AND po = ''", (d["id"], i))
    if d.get("status") == "Issued" and not d.get("rfq_id") and not d.get("vq_id") and not d.get("work_type") and to_dec((d.get("totals") or {}).get("taxable") or 0) > 0:
        what = f"{d.get('doc_no') or 'PO'} issued without a comparison of vendors"
        if not con.execute("SELECT 1 FROM passed WHERE what = ?", (what,)).fetchone():
            pass_by(con, user, 3, what, f"/app/#vendor_po:{d['id']}", d.get("no_rfq") or "No RFQ was made for it")


def _vendor(con, store, d, user):
    if not process.on(con, "vendor_check"):
        return
    rows = con.execute("SELECT * FROM vendor_checks WHERE master = ? ORDER BY id", (d["id"],)).fetchall()
    if not rows:
        recover.ask_check(con, user, d, "New vendor")
        return
    bank, last = recover._bank(d), rows[-1]
    if last["status"] == "Asked":
        con.execute("UPDATE vendor_checks SET bank = ?, vendor = ? WHERE id = ?", (bank, d.get("name") or "", last["id"]))
    elif bank != last["bank"] and any(str(d.get(k) or "").strip() for k in ("bank_name", "bank_account", "bank_ifsc")):
        recover.ask_check(con, user, d, "Bank details")


HANDLERS = {"orders": _order, "quotes": _quote, "purchase": _purchase, "masters/vendors": _vendor}


# ------------------------------------------------------------------ before a step
def refuse(con, store, name, args):
    """Words for a step that a check of 2.0 stops, or nothing."""
    if name == "cancel_grn" and args:
        g = con.execute("SELECT id FROM grns WHERE ext = ?", (str(args[0]),)).fetchone()
        if g and stores.taken(con, g["id"]):
            return "A part of this material has left the store already. Transfer it back first, then cancel the goods receipt."
    if not process.on(con, "vendor_check"):
        return ""
    if name == "set_vendor_status" and len(args) > 2 and args[0] == "vendor_po" and args[2] == "Issued":
        d = store.get_doc("purchase", str(args[1])) or {}
        v = (d.get("vendor") or {}).get("name") or ""
        m = _master(store, v)
        if v and not m:
            return f"{v} is not in the vendor list. Add the vendor first, so that its tax and bank details can be checked."
        if m and not recover.checked(con, m["id"])[0]:
            return f"{v} is not checked yet. The first PO to a new vendor is issued after its GSTIN, PAN and bank details are checked, under Vendor Checks."
    if name == "set_vpay_status" and len(args) > 1 and args[1] == "Paid":
        d = store.get_doc("vendor_payments", str(args[0])) or {}
        v = (d.get("vendor") or {}).get("name") or ""
        m = _master(store, v)
        if m and recover.checked(con, m["id"])[1]:
            return f"The bank details of {v} were changed and are not checked yet. A second person checks them under Vendor Checks before the next payment."
    return ""


def _master(store, name):
    k = str(name or "").strip().lower()
    return next((m for m in store.load_docs("masters/vendors", None)[0] if str(m.get("name") or "").strip().lower() == k), None) if k else None


def first_start(con, store):
    """Once, when 2.0 opens older records: vendors that were used before count as checked, and the lines of older POs learn their order line."""
    if get_setting(con, "process").get("taken_in"):
        return
    user = con.execute("SELECT * FROM users WHERE active = 1 ORDER BY role <> 'Owner', id LIMIT 1").fetchone()
    if not user:
        return
    with tx(con):
        pos = [d for d in process.docs(con, "purchase") if d.get("kind") == "vendor_po"]
        known = {str((d.get("vendor") or {}).get("name") or "").strip().lower() for d in pos if d.get("status") not in ("Draft", None)}
        for m in store.load_docs("masters/vendors", None)[0]:
            if str(m.get("name") or "").strip().lower() in known and not con.execute("SELECT 1 FROM vendor_checks WHERE master = ?", (m["id"],)).fetchone():
                con.execute("INSERT INTO vendor_checks (master, vendor, what, bank, status, by_id, at, decided_by, decided_at, reason) VALUES (?,?,'New vendor',?,'Approved',?,?,?,?,'In use before version 2.0')", (m["id"], m.get("name") or "", recover._bank(m), user["id"], now(), user["id"], now()))
        lines = {r["ext"]: r["id"] for r in con.execute("SELECT id, ext FROM order_lines WHERE ext <> ''")}
        for d in pos:
            for x in d.get("items") or []:
                if x.get("so_line") in lines and x.get("line_id"):
                    con.execute("UPDATE po_lines SET order_line_id = ? WHERE ext = ? AND order_line_id IS NULL", (lines[x["so_line"]], x["line_id"]))
        put_quiet(con, "process", {**get_setting(con, "process"), "taken_in": True})


