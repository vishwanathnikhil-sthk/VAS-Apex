"""Joins the two halves of Apex. Sales, purchase and billing documents are kept as files by the modules that came from Compass.
Projects and the accounts are kept in the database. After every change to a document, this copies what they need and posts it.

  * A document and its entry always agree. Each is compared by a fingerprint of its dates and money, so a second run changes nothing.
  * A document that changed has its entry reversed and made again, so the books show both. Nothing is edited in place (E2).
  * If a copy fails, the document stays saved, the failure is listed on Month-End Closing and System, and every start tries again (F5).
"""
import hashlib
import json
import logging
import threading
import time
from collections import deque
from decimal import Decimal

from . import advance, bill, books, buy, db, plan, starts, stores
from .books import CREDITS, CUST_ADVANCE, CUSTOMERS, GST_TDS_IN, HQ, INPUT_WAIT, OUT, PAYABLES, RETENTION, ROUND, TDS_IN, TDS_KINDS, VEND_ADVANCE, ln, owed, share
from .db import log, now, tx
from .rules.calc import financial_year, to_dec
from .reading import D, P, add_days, credit_days, facts_date, factor, first_date, free, half, name_of, net_of, order_items, pct, place_of, tax_rows, ver  # noqa: F401 - others read them here
from .rules.pricing import LINES
from .sales import one
from .tax import rcm_then, reverse_tax, right_heading

LOG = logging.getLogger("apex.bridge")
ORDER = ["masters/customers", "masters/vendors", "orders", "purchase", "grns", "invoices", "payments", "vendor_bills", "vendor_payments", "vendor_debit_notes"]
STAGE = {f: n for n, fs in enumerate((ORDER[0:2], *([f] for f in ORDER[2:5]), ORDER[5:7], ORDER[7:8], ORDER[8:])) for f in fs}     # bills and receipts lean on each other, so they go by date
OF_VENDOR = {"vendor_bills": "SELECT vendor_id FROM vbills WHERE id = ?", "vendor_payments": "SELECT party_id FROM moneys WHERE id = ?", "vendor_debit_notes": "SELECT b.vendor_id FROM vcredits x JOIN vbills b ON b.id = x.vbill_id WHERE x.id = ?"}
WORK = {"Labour With Material": 4102, "Labour Only": 4101, "Installation And Testing": 4103}     # the account head of each type of work order
STOCK = 2201                                                       # what is bought for the store is an asset until it is issued to a project
COST = {"in": 4003, "it": 4001, "re": 4005, "co": 4104, HQ: 5122}     # the usual cost account of each service line, when nobody chose one


PROBLEM = "INSERT INTO mirror (folder, ext, ref_id, sig, ver, number, problem, at) VALUES (?,?,NULL,'','',?,?,?) ON CONFLICT(folder, ext) DO UPDATE SET problem = excluded.problem, at = excluded.at"


class Wait(db.Problem):
    """Something this document leans on is not posted yet. It is tried again after the others."""


class Closed(Exception):  # noqa: N818 - not an error: the document stays as it was posted in a closed month
    """(kind, record number)"""


class Bridge:
    def __init__(self, path, trade=None):
        self.path, self.trade, self._back, self._now = path, trade, None, threading.local()      # two requests may post at the same moment

    def refunded(self, receipt, upto=""):
        """Rupees of one advance that were refunded to the customer from the project's Financials page, up to a day or in all. Which advance a refund returns is noted when it is posted (advance.py)."""
        now_, day = time.monotonic(), str(upto or "9999")[:10]
        if not self._back or now_ - self._back[0] > 1 or self._back[2] != (day, bill.MOVED[0]):
            con, moved = db.connect(self.path), bill.MOVED[0]
            try:
                out = {r["ext"]: Decimal(r["v"]) / 100 for r in con.execute(
                    "SELECT m.ext, SUM(u.amount) v FROM advance_use u JOIN moneys f ON f.id = u.ref_id AND f.status = 'Posted' JOIN moneys m ON m.id = u.money_id WHERE u.kind = 'refund' AND f.dated <= ? GROUP BY m.ext", (day,))}
            finally:
                con.close()
            self._back = (now_, out, (day, moved))
        return self._back[1].get(receipt, Decimal(0))

    def recovered(self, receipt):
        """Rupees of one mobilisation advance that issued RA bills have recovered."""
        con = db.connect(self.path)
        try:
            return Decimal(con.execute("SELECT COALESCE(SUM(u.amount), 0) FROM advance_use u JOIN moneys m ON m.id = u.money_id JOIN advance_tax a ON a.money_id = m.id WHERE u.kind = 'invoice' AND a.mobilisation = 1 AND m.ext = ?", (receipt,)).fetchone()[0]) / 100
        finally:
            con.close()

    def refuse(self, name, args):
        """Words for a step in Compass's modules that the accounts cannot follow any more, asked before the step is taken."""
        if name == "save_vendor_bill" and args and isinstance(args[0], dict):
            d, con = args[0], db.connect(self.path)
            try:
                a = con.execute("SELECT split FROM accounts WHERE CAST(code AS TEXT) = ? AND active = 1", (str(d.get("cost_account")),)).fetchone()
                if d.get("cost_account") and not a:
                    return "The account head on this bill is not in the chart of accounts. Select it again from the list."
                if not d.get("po_id") and not d.get("sline") and d.get("status") not in ("Booked", "Disputed", "Cancelled") and not (a and a["split"] == "company"):
                    return "This bill has no vendor PO. Select its service line: this account head is kept by service line."
            finally:
                con.close()
        if name in starts.SAVES:
            con = db.connect(self.path)
            try:
                return starts.refuse(con, self.trade.store(), lambda c, p: (self._find_party(c, "customers", p)[0] or {"id": 0})["id"], name, args)
            finally:
                con.close()
        if name not in ("set_vbill_status", "cancel_debit_note") or not args or not isinstance(args[0], str) or name == "set_vbill_status" and args[1:2] != ["Cancelled"]:
            return ""
        con = db.connect(self.path)
        try:
            if name == "cancel_debit_note":
                x = con.execute("SELECT * FROM vcredits WHERE ext = ? AND status = 'Posted'", (args[0],)).fetchone()
                return buy.credit_stays(con, x) if x else ""
            b = con.execute("SELECT * FROM vbills WHERE ext = ? AND status = 'Posted'", (args[0],)).fetchone()
            return "The ITC on this bill is already availed. Ask the vendor for a credit note, and enter it as a debit note." if b and b["in_2b"] else ""
        finally:
            con.close()

    # ------------------------------------------------------------ running
    def after(self, changed, uid):
        """Called after a request that saved documents. Returns a sentence for the person when something could not be posted."""
        return self._run(changed, uid)

    def all(self, uid=None):
        """Every document. Used at each start, before a month is closed and after a restore."""
        store = self.trade.store()
        todo = []
        for f in ORDER:
            todo += [(f, d["id"], d) for d in sorted(store.load_docs(f, None)[0], key=lambda d: (str(d.get("date") or d.get("inv_date") or ""), str(d.get("created_at") or "")))]
        con = db.connect(self.path)
        try:
            with tx(con):
                advance.fill(con, store)
            known = [(r["folder"], r["ext"]) for r in con.execute("SELECT folder, ext FROM mirror")]
        finally:
            con.close()
        have = {(f, i) for f, i, _ in todo}
        todo += [(f, i, None) for f, i in known if (f, i) not in have and f in ORDER]
        return self._run(todo, uid, whole=True)

    def _run(self, todo, uid, whole=False):
        seen, bad = set(), []
        store = self.trade.store()
        todo = [x if len(x) == 3 else (*x, store.get_doc(*x)) for x in todo if x[0] in ORDER]
        dated = lambda d: str((d or {}).get("date") or (d or {}).get("inv_date") or "")  # noqa: E731
        todo = deque(sorted(todo, key=lambda x: (STAGE[x[0]], *((dated(x[2]), ORDER.index(x[0])) if STAGE[x[0]] >= STAGE["invoices"] else ("", 0)))))
        con = db.connect(self.path)
        try:
            user = con.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone() if uid else con.execute("SELECT * FROM users WHERE active = 1 ORDER BY role <> 'Owner', id LIMIT 1").fetchone()
            if not user:
                return ""
            stuck = 0                                             # how many in a row still wait: a full round of waiting ends it
            while todo:
                f, i, d = todo.popleft()
                if (f, i) in seen:
                    continue
                old = con.execute("SELECT * FROM mirror WHERE folder = ? AND ext = ?", (f, i)).fetchone()
                if whole and old and old["ver"] == ver(d) and not old["problem"]:
                    continue
                self._now.late = old["ver"] or old["problem"] if old and whole else "now"
                try:
                    with tx(con):
                        ref, sig = getattr(self, "_" + f.rsplit("/", 1)[-1])(con, user, i, d, old)
                        if f in OF_VENDOR and ref and sig != (old["sig"] if old else ""):      # a bill or payment changed after the vendor's class did
                            right_heading(con, user, con.execute(OF_VENDOR[f], (ref,)).fetchone()[0])
                        con.execute("INSERT INTO mirror (folder, ext, ref_id, sig, ver, number, problem, at) VALUES (?,?,?,?,?,?,'',?) ON CONFLICT(folder, ext) DO UPDATE SET ref_id = excluded.ref_id, sig = excluded.sig, ver = excluded.ver, number = excluded.number, problem = '', at = excluded.at",
                                    (f, i, ref, sig, ver(d), name_of(d), now()))
                    stuck = 0
                except Closed as e:                               # nothing of it is changed, so the lists here agree with what was posted
                    LOG.warning("Retained as posted in a closed period: %s %s", *e.args)
                    con.execute("UPDATE mirror SET ver = ?, problem = '', at = ? WHERE folder = ? AND ext = ?", (ver(d), now(), f, i))
                    stuck = 0
                except Wait as e:
                    stuck += 1
                    if stuck <= len(todo):
                        todo.append((f, i, d))
                        continue
                    con.execute(PROBLEM, (f, i, name_of(d), str(e)[:300], now()))
                    bad.append(f"{name_of(d)}: {e}")
                    stuck -= 1
                except Exception as e:  # noqa: BLE001 - the document is saved already; what stopped the entry is kept and shown
                    LOG.exception("Not copied: %s %s", f, i)
                    msg = str(e) if isinstance(e, db.Problem) else f"{type(e).__name__}: {e}"
                    con.execute(PROBLEM, (f, i, name_of(d), msg[:300], now()))
                    bad.append(f"{name_of(d)}: {msg}")
                seen.add((f, i))
        finally:
            con.close()
        return ("Saved, not posted to the accounts. " + bad[0])[:300] if bad else ""

    KIND = {"invoices": "invoice", "payments": "money", "vendor_bills": "vbill", "vendor_payments": "money", "vendor_debit_notes": "vcredit"}
    TABLE = {"invoices": "invoices", "payments": "moneys", "vendor_bills": "vbills", "vendor_payments": "moneys", "vendor_debit_notes": "vcredits", "orders": "projects", "purchase": "pos", "grns": "grns"}

    def mend(self, contested, no):
        """Two PCs changed one document at the same time, and both posted it. Exactly one of them, the one whose version did not count, puts the accounts right:
        what both posted is reversed, and the document that counts is posted again. Nothing is taken out of the books."""
        from core.storage import LAYOUT
        where, todo = {v: k for k, v in LAYOUT.items()}, set()
        for t, what, by in contested:
            if by != no:
                continue
            if t == "docs":
                f, _, name = what.rpartition("/")
                if where.get(f) in ORDER:
                    todo.add((where[f], name[:-5]))
            else:
                todo |= {(f, what) for f, x in self.TABLE.items() if x == t}
        for f, ext in sorted(todo, key=lambda x: STAGE[x[0]]):
            with db.together(self.path) as con:
                old = con.execute("SELECT * FROM mirror WHERE folder = ? AND ext = ?", (f, ext)).fetchone()
                if not old:
                    continue
                user = con.execute("SELECT * FROM users WHERE active = 1 ORDER BY role <> 'Owner', id LIMIT 1").fetchone()
                kind, t = self.KIND.get(f), self.TABLE.get(f)
                refs = [r["id"] for r in con.execute(f"SELECT id FROM {t} WHERE ext = ? OR ext LIKE ?", (ext, ext + "*%"))] if t else []      # noqa: S608 - fixed names
                for ref in refs if kind else []:
                    self._level(con, user, kind, ref)
                con.execute("UPDATE mirror SET sig = '', ver = '' WHERE folder = ? AND ext = ?", (f, ext))
            self._run([(f, ext)], None)

    @staticmethod
    def _level(con, user, kind, ref):
        """Reverses what is posted for one document until it comes to nothing. An entry that was reversed on two PCs was taken back once too often: one of the reversals is reversed."""
        rows = con.execute("SELECT id, dated, reverses FROM entries WHERE kind = ? AND ref_id = ? ORDER BY id", (kind, ref)).fetchall()
        back = {}
        for r in rows:
            if r["reverses"]:
                back.setdefault(r["reverses"], []).append(r["id"])
        live = lambda i: not any(live(x) for x in back.get(i, []))      # noqa: E731
        for r in rows:
            if r["reverses"]:
                continue
            on = [x for x in back.get(r["id"], []) if live(x)]
            for x in on[1:]:
                books._undo(con, user, x, db.today(), "It was reversed on two PCs")
            if not on:
                books._undo(con, user, r["id"], max(db.today(), r["dated"]), "Posted on two PCs")

    def _entry(self, con, user, old, kind, ref, facts, make, details=False):
        """Posts what `make()` gives, unless the same facts are posted already. make: None for a document with no entry (a draft, or cancelled).
        details: only the e-invoice details of the document changed, so what is posted in a closed month stays."""
        sig = hashlib.sha256(json.dumps(facts, sort_keys=True, default=str).encode()).hexdigest() if make else ""
        if make and old and old["sig"] == sig:
            return sig
        shut = books.get_setting(con, "books")["locked_to"]
        if make and shut and self._posted(con, kind, ref) and facts_date(facts) <= shut:
            if details:                                           # these are saved, and no figure of the bill is another one
                return old["sig"] if old else sig
            if not self._now.late:                                    # only looked at again after an upgrade: a closed month stays as it was closed
                raise Closed(kind, ref)
            raise db.Problem(f"It is dated in a month that is closed (up to {books.show_date(shut)}). Correct it with a credit or debit note dated now, or ask the Owner to reopen the month.")
        for (eid, dated) in con.execute("SELECT id, dated FROM entries WHERE kind = ? AND ref_id = ? AND reverses IS NULL AND id NOT IN (SELECT reverses FROM entries WHERE reverses IS NOT NULL)", (kind, ref)).fetchall():
            # it must be matched again by a person. A statement of a closed month stays matched as it was closed: the entry it shows did happen, and what takes it back is dated now
            con.execute("UPDATE bank_lines SET entry_line_id = NULL, matched_by = '' WHERE day > ? AND entry_line_id IN (SELECT id FROM entry_lines WHERE entry_id = ?)", (shut or "", eid))
            when = max(db.today(), dated) if not make or (shut and dated <= shut) else dated
            books._undo(con, user, eid, when, "Cancelled" if not make else "Amended and reposted")
        if make:
            dated, note, lines = make()
            books.post(con, user, kind, ref, dated, note, lines)
        return sig

    @staticmethod
    def _posted(con, kind, ref):
        return con.execute("SELECT 1 FROM entries WHERE kind = ? AND ref_id = ? AND reverses IS NULL AND id NOT IN (SELECT reverses FROM entries WHERE reverses IS NOT NULL)", (kind, ref)).fetchone() is not None

    # ------------------------------------------------------------ people and companies
    def _find_party(self, con, table, p):
        """(the record of this customer or vendor, its key, name and GSTIN)"""
        from core import masters
        name = str((p or {}).get("name") or "").strip()[:120]
        if not name:
            return None, "", "", ""
        name = self.trade.store().name_now(table[:-1], name, str(p.get("master_id") or ""))       # renamed since the document was made: it is the same customer or vendor
        key, gstin = "n:" + masters.customer_key(name), str(p.get("gstin") or "").strip().upper()
        r = con.execute(f"SELECT * FROM {table} WHERE ext = ?", (key,)).fetchone() or (con.execute(f"SELECT * FROM {table} WHERE gstin = ? ORDER BY ext = '', id LIMIT 1", (gstin,)).fetchone() if gstin else None) \
            or con.execute(f"SELECT * FROM {table} WHERE name = ? COLLATE NOCASE ORDER BY ext <> '', id LIMIT 1", (name,)).fetchone()  # noqa: S608 - fixed table names
        return r, key, name, gstin

    def _party(self, con, table, p, extra=None):
        r, key, name, gstin = self._find_party(con, table, p)
        if not name:
            raise db.Problem("The document has no customer or vendor name.")
        vals = {"name": name, "gstin": gstin, "state_code": str(p.get("state_code") or gstin[:2] or "36"), "address": str(p.get("address") or "").replace("\n", ", ")[:400], "contact": str(p.get("contact") or "")[:80],
                "phone": str(p.get("phone") or "")[:30], "email": str(p.get("email") or "")[:80], **(extra or {})}
        if r:
            sets = {k: v for k, v in vals.items() if v and v != r[k] and k != "name"}
            if not r["ext"] or r["ext"] != key and r["name"].lower() == name.lower():      # the key of a name in another script was a shorter one before 1.4.6
                sets["ext"] = key
            if sets:
                con.execute(f"UPDATE {table} SET {', '.join(k + ' = ?' for k in sets)}, rev = rev + 1 WHERE id = ?", (*sets.values(), r["id"]))  # noqa: S608
            return r["id"]
        vals |= {"ext": key, "created_at": now()}
        if table == "vendors":
            vals.setdefault("kind", "Vendor")
        return con.execute(f"INSERT INTO {table} ({', '.join(vals)}) VALUES ({','.join('?' * len(vals))})", tuple(vals.values())).lastrowid  # noqa: S608

    def _record(self, con, table, d, old):
        """A customer or vendor saved in its own list: the accounts follow it, a new name and details that were removed included."""
        if not d:
            return (old["ref_id"], old["sig"]) if old else (None, "")
        from core import masters
        was = con.execute(f"SELECT * FROM {table} WHERE id = ?", (old["ref_id"],)).fetchone() if old and old["ref_id"] else None  # noqa: S608 - fixed table names
        if not was and d.get("former"):
            was = next((r for n in d["former"] if (r := con.execute(f"SELECT * FROM {table} WHERE ext = ?", ("n:" + masters.customer_key(n),)).fetchone())), None)  # noqa: S608 - fixed table names
        name = str(d.get("name") or "").strip()[:120]
        key = "n:" + masters.customer_key(name)
        if was and name and (was["name"], was["ext"]) != (name, key) and not con.execute(f"SELECT 1 FROM {table} WHERE ext = ? AND id <> ?", (key, was["id"])).fetchone():  # noqa: S608 - fixed table names
            con.execute(f"UPDATE {table} SET name = ?, ext = ?, rev = rev + 1 WHERE id = ?", (name, key, was["id"]))  # noqa: S608 - fixed table names
        rid = self._party(con, table, d)
        gone = [k for k in ("contact", "phone", "email", "address", "gstin") if not str(d.get(k) or "").strip()]
        if gone:                                                  # erased in the list, so erased here
            con.execute(f"UPDATE {table} SET {', '.join(k + chr(61) + chr(39) * 2 for k in gone)} WHERE id = ?", (rid,))  # noqa: S608 - fixed names
        return rid, ""

    def _customers(self, con, user, ext, d, old):
        return self._record(con, "customers", d, old)

    def _vendors(self, con, user, ext, d, old):
        return self._record(con, "vendors", d, old)

    # ------------------------------------------------------------ sales orders and projects
    def _orders(self, con, user, ext, d, old):
        p = con.execute("SELECT * FROM projects WHERE ext = ?", (ext,)).fetchone()
        if not d or d.get("status") == "Cancelled":
            if p:
                con.execute("UPDATE projects SET status = 'Cancelled', rev = rev + 1 WHERE id = ? AND status <> 'Cancelled'", (p["id"],))
            return (p["id"] if p else None), ""
        cid = self._party(con, "customers", d.get("customer"))
        items = order_items(d)
        title = str(d.get("subject") or "").strip() or next((s.splitlines()[0] for s in (str(x.get("desc") or "").strip() for x in d.get("items") or []) if s), "Order")
        dated = d.get("date") or db.today()
        ref = str(d.get("project_ref") or "")
        first = not p
        if not p and ref:                                         # the work was started before this order: it goes on, on the same project
            p = con.execute("SELECT * FROM projects WHERE ref = ? AND ext = ref AND kind = 'Awaited' AND status = 'Live' AND customer_id = ?", (ref, cid)).fetchone()
            if p:
                starts.link_order(con, user, p, ext, d, P((d.get("totals") or {}).get("taxable")))
                p = one(con, "projects", p["id"], "project")
        if p and p["ref"]:
            starts.stamp(self.trade.store(), p["ref"], ext, d["doc_no"])
        if not p:
            boss = user if user["role"] in ("Project Manager", "Owner", "Admin") else con.execute("SELECT * FROM users WHERE active = 1 AND role IN ('Owner', 'Admin') ORDER BY role <> 'Owner', id LIMIT 1").fetchone()
            handover = max(d.get("delivery_date") or add_days(dated, 45), dated)
            pid = self._project(con, ext, d["doc_no"], cid, title[:160], str(d.get("site_address") or "")[:300], str(d.get("cust_po_no") or "")[:60], dated, handover, boss["id"], "Live", credit_days(d))
            log(con, user, "project", pid, "Started", f"From sales order {d['doc_no']}")
        else:
            pid = p["id"]
            back = {"Cancelled": "Live"}.get(p["status"], p["status"])
            con.execute("UPDATE projects SET customer_id = ?, title = ?, site = ?, po_number = ?, po_date = ?, status = ? WHERE id = ?", (cid, title[:160], str(d.get("site_address") or "")[:300], str(d.get("cust_po_no") or "")[:60], dated, back, pid))
        self._order_lines(con, pid, items)
        rows = con.execute("SELECT * FROM order_lines WHERE project_id = ?", (pid,)).fetchall()
        worth = {k: sum(plan.worth(r, r["qty"]) for r in rows if bool(r["change_id"]) == k) for k in (False, True)}
        cost = {k: sum(P(D(r["qty"]) * D(r["cost"])) for r in rows if bool(r["change_id"]) == k) for k in (False, True)}
        now_ = one(con, "projects", pid, "project")
        budget = cost[False] or now_["est_budget"]                # an order with no cost on its items leaves the budget that was entered
        con.execute("UPDATE projects SET value = ?, extra_value = ?, budget = ?, extra_budget = ?, so_no = ? WHERE id = ?", (worth[False], worth[True], budget, cost[True], d["doc_no"], pid))
        if first and not con.execute("SELECT 1 FROM tasks WHERE project_id = ? LIMIT 1", (pid,)).fetchone():
            plan.make_plan(con, user, one(con, "projects", pid, "project"))
        return pid, ""

    def _project(self, con, ext, number, cid, title, site, po, dated, handover, manager, status, pay_days=30):
        uid = manager
        qid = con.execute("INSERT INTO quotes (number, version, customer_id, customer, title, dated, valid_until, status, owner_id, status_at, created_at, ext) VALUES (?,1,?,'{}',?,?,?,'Won',?,?,?,?)", (f"{number} ({ext[:12]})", cid, title, dated, dated, uid, now(), now(), ext)).lastrowid
        return con.execute("INSERT INTO projects (number, quote_id, customer_id, title, site, po_number, po_date, handover, manager_id, value, budget, status, pay_days, created_at, ext) VALUES (?,?,?,?,?,?,?,?,?,0,0,?,?,?,?)",
                           (free(con, "projects", number), qid, cid, title, site, po, dated, handover, manager, status, pay_days, now(), ext)).lastrowid

    def _direct(self, con, user, cid, dated):
        """Bills and money of a customer with no sales order are kept on one record for that customer, so every rupee has a home."""
        r = con.execute("SELECT id FROM projects WHERE ext = ?", (f"direct:{cid}",)).fetchone()
        return r["id"] if r else self._project(con, f"direct:{cid}", f"Direct/{cid}", cid, "Sales without an order", "", "", dated, dated, user["id"], "Direct")

    def _order_lines(self, con, pid, items):
        have = {r["ext"]: r for r in con.execute("SELECT * FROM order_lines WHERE project_id = ?", (pid,))}
        for x in items:
            vals = {k: x[k] for k in ("pos", "line", "part", "no", "descr", "make", "hsn", "unit", "qty", "rate", "cost", "gst_pct", "change_id")}
            r = have.pop(x["ext"], None)
            if r:
                con.execute(f"UPDATE order_lines SET {', '.join(k + ' = ?' for k in vals)} WHERE id = ?", (*vals.values(), r["id"]))  # noqa: S608 - fixed column names
            else:
                con.execute(f"INSERT INTO order_lines (project_id, ext, {', '.join(vals)}) VALUES (?,?,{','.join('?' * len(vals))})", (pid, x["ext"], *vals.values()))  # noqa: S608
        for r in have.values():                                   # taken off the order
            used = any(con.execute(f"SELECT 1 FROM {t} WHERE order_line_id = ? LIMIT 1", (r["id"],)).fetchone() for t in ("measures", "needs", "invoice_lines"))  # noqa: S608
            con.execute("UPDATE order_lines SET qty = '0' WHERE id = ?" if used else "DELETE FROM order_lines WHERE id = ?", (r["id"],))

    def _pid(self, con, user, d, cid):
        if d.get("so_id"):
            r = con.execute("SELECT id FROM projects WHERE ext = ?", (d["so_id"],)).fetchone()
            if r:
                return r["id"]
            raise Wait(f"Its sales order {d.get('so_no') or ''} is not posted yet.")
        p = self._of_ref(con, d)
        if p:
            return p["id"]
        return self._direct(con, user, cid, d.get("date") or db.today())

    @staticmethod
    def _of_ref(con, d):
        """The project selected on a document that has no sales order."""
        if not d.get("project_ref") or d.get("so_id"):
            return None
        p = starts.of_ref(con, d["project_ref"])
        if not p:
            raise db.Problem(f"Its project {d.get('project_no') or ''} was not found.")
        return p

    # ------------------------------------------------------------ vendor POs and material
    def _lines_from(self, con, d, items, ext_key="line_id"):
        """Service line of each row: its order line's, else its section's, else the document's."""
        out, sec, part = [], "", ""
        p = starts.of_ref(con, d.get("project_ref"))              # also after its order is linked, so that what is posted stays where it is
        usual = p["lines"].split(",")[0] if p else ""             # an internal project of the Company, or the first service line of one that awaits its order
        for x in items or []:
            if x.get("type") == "section":
                sec, part = x.get("sline") or "", str(x.get("desc") or "").strip()
                continue
            o = con.execute("SELECT id, line FROM order_lines WHERE ext = ?", (x.get("so_line"),)).fetchone() if x.get("so_line") else None
            line = x.get("sline") or (o["line"] if o else "") or sec or d.get("sline") or usual
            if line not in LINES and (not line or line != usual):
                r = con.execute("SELECT l.line FROM order_lines l JOIN projects p ON p.id = l.project_id WHERE p.ext = ? GROUP BY l.line ORDER BY COUNT(*) DESC LIMIT 1", (d.get("so_id") or "-",)).fetchone()
                line = r["line"] if r else "it"
            out.append({**x, "_line": line, "_oid": o["id"] if o else None, "_part": part})
        return out

    def _purchase(self, con, user, ext, d, old):
        r = con.execute("SELECT * FROM pos WHERE ext = ?", (ext,)).fetchone()
        st = (d or {}).get("status")
        if not d or (st in ("Draft", None) and not r):
            return (r["id"] if r else None), ""
        work = WORK.get(d.get("work_type"))                       # the account head of a subcontractor's work
        vid = self._party(con, "vendors", d.get("vendor"), {"kind": "Subcontractor"} if work else None)
        if work:                                                  # a vendor that becomes a subcontractor: its open bills follow, as in its tax details
            right_heading(con, user, vid)
        pid = self._pid(con, user, d, None) if d.get("so_id") or d.get("project_ref") else None
        home = one(con, "projects", pid, "project") if pid else None
        purpose = "" if work or pid else str(d.get("purpose") or "") if d.get("purpose") in ("Stock", "Office") else ""
        t = d.get("totals") or {}
        status = {"Draft": "Draft", "Issued": "Sent", "Accepted": "Sent", "Partly delivered": "Part Received", "Delivered": "Received", "Closed": "Closed", "Cancelled": "Cancelled"}.get(st, "Sent")
        due = max(first_date(d.get("delivery_date"), d.get("deliver_by")) or add_days(d["date"], 15), d["date"])
        vals = {"kind": "Work" if work else "Purchase", "vendor_id": vid, "project_id": pid, "dated": d["date"], "due": due, "place": str(d.get("deliver_to") or "")[:300], "purpose": purpose, "status": status, "taxable": P(t.get("taxable")), "tax": P(t.get("total_tax")), "grand": P(t.get("grand_total"))}
        if r:
            oid = r["id"]
            con.execute(f"UPDATE pos SET {', '.join(k + ' = ?' for k in vals)}, status_at = ?, rev = rev + 1 WHERE id = ?", (*vals.values(), now(), oid))  # noqa: S608
        else:
            vals |= {"number": free(con, "pos", d["doc_no"]), "owner_id": user["id"], "status_at": now(), "created_at": now(), "ext": ext}
            oid = con.execute(f"INSERT INTO pos ({', '.join(vals)}) VALUES ({','.join('?' * len(vals))})", tuple(vals.values())).lastrowid  # noqa: S608
            if pid:
                log(con, user, "project", pid, "Material ordered", f"{d['doc_no']}, {(d.get('vendor') or {}).get('name') or ''}")
        have, f = {x["ext"]: x for x in con.execute("SELECT * FROM po_lines WHERE po_id = ?", (oid,))}, factor(d)
        for n, x in enumerate(self._lines_from(con, d, d.get("items"))):
            if purpose == "Office" and not x.get("sline"):         # the Company's own, and no service line's
                x = {**x, "_line": HQ}
            q = D(x.get("qty"))
            hsn = str(x.get("hsn") or "").strip()
            need = con.execute("SELECT id FROM needs WHERE id = ? AND project_id = ?", (x.get("need") or 0, pid or 0)).fetchone() or (con.execute("SELECT id FROM needs WHERE project_id = ? AND order_line_id = ? AND dropped = 0", (pid, x["_oid"])).fetchone() if x["_oid"] and pid else None)
            row = {"pos": n, "need_id": need["id"] if need else None, "order_line_id": x["_oid"], "line": x["_line"], "account": home["account"] if home and home["account"] else work if work else STOCK if purpose == "Stock" and not hsn.startswith("99") else 4103 if hsn.startswith("99") else COST[x["_line"]], "descr": str(x.get("desc") or "Item")[:4000], "hsn": hsn, "unit": str(x.get("unit") or "nos."), "qty": f"{q:f}",
                   "rate": f"{(net_of(x) * f / q) if q else Decimal(0):.6f}", "gst_pct": pct(x.get("gst_pct"))}
            k = x.get("line_id") or f"{ext}:{n}"
            o = have.pop(k, None)
            if o:
                con.execute(f"UPDATE po_lines SET {', '.join(c + ' = ?' for c in row)} WHERE id = ?", (*row.values(), o["id"]))  # noqa: S608
            else:
                con.execute(f"INSERT INTO po_lines (po_id, ext, {', '.join(row)}) VALUES (?,?,{','.join('?' * len(row))})", (oid, k, *row.values()))  # noqa: S608
        for o in have.values():
            used = any(con.execute(f"SELECT 1 FROM {t} WHERE po_line_id = ? LIMIT 1", (o["id"],)).fetchone() for t in ("grn_lines", "vbill_lines", "stock_moves"))  # noqa: S608
            con.execute("UPDATE po_lines SET qty = '0' WHERE id = ?" if used else "DELETE FROM po_lines WHERE id = ?", (o["id"],))
        return oid, ""

    def _grns(self, con, user, ext, d, old):
        r = con.execute("SELECT * FROM grns WHERE ext = ?", (ext,)).fetchone()
        if not d or d.get("status") != "Recorded":
            if r:                                                 # cancelled: it no longer counts as received
                con.execute("UPDATE grn_lines SET qty = '0', rejected = '0' WHERE grn_id = ?", (r["id"],))
                stores.received(con, user, r["id"])
            return (r["id"] if r else None), ""
        o = con.execute("SELECT id FROM pos WHERE ext = ?", (d.get("po_id"),)).fetchone()
        if not o:
            raise Wait(f"Its vendor PO {d.get('po_no') or ''} is not posted yet.")
        if r:
            gid = r["id"]
            con.execute("UPDATE grns SET po_id = ?, day = ?, challan = ? WHERE id = ?", (o["id"], d["date"], str(d.get("vendor_dc_no") or "")[:60], gid))
            con.execute("DELETE FROM grn_lines WHERE grn_id = ?", (gid,))
        else:
            gid = con.execute("INSERT INTO grns (number, po_id, day, challan, note, user_id, created_at, ext) VALUES (?,?,?,?,?,?,?,?)", (free(con, "grns", d["doc_no"]), o["id"], d["date"], str(d.get("vendor_dc_no") or "")[:60], "", user["id"], now(), ext)).lastrowid
        for x in d.get("items") or []:
            pl = con.execute("SELECT id FROM po_lines WHERE ext = ? AND po_id = ?", (x.get("po_line"), o["id"])).fetchone()
            if pl and D(x.get("qty")) + D(x.get("rejected")):
                con.execute("INSERT INTO grn_lines (grn_id, po_line_id, qty, rejected) VALUES (?,?,?,?)", (gid, pl["id"], f"{D(x.get('qty')):f}", f"{D(x.get('rejected')):f}"))
        stores.received(con, user, gid)
        return gid, ""

    # ------------------------------------------------------------ tax invoices, RA bills and credit notes
    def _invoices(self, con, user, ext, d, old):
        r = con.execute("SELECT * FROM invoices WHERE ext = ?", (ext,)).fetchone()
        st = (d or {}).get("status")
        if not d or st not in ("Issued", "Cancelled") or not d.get("doc_no"):
            if not r:
                return None, ""
            # it was in the accounts and its document is gone, or a draft again: the copy is cancelled and its entry reversed
            con.execute("UPDATE invoices SET status = 'Cancelled', status_at = ?, rev = rev + 1 WHERE id = ? AND status <> 'Cancelled'", (now(), r["id"]))
            advance.used_by(con, r["id"], None, [], 0)
            return r["id"], self._entry(con, user, old, "invoice", r["id"], [], None)
        cid = self._party(con, "customers", d.get("customer"))
        pid = self._pid(con, user, d, cid)
        note, ra = d["kind"] == "credit_note", d["kind"] == "ra_bill"
        a, t = d.get("abstract") or {}, d.get("totals") or {}
        rows = self._lines_from(con, d, d.get("items"))
        nets = {n: net_of(x) for n, x in enumerate(rows) if D(x.get("qty"))}
        taxable = P(a.get("value_this")) if ra else P(t.get("taxable"))
        amounts = share(taxable, nets) if sum(nets.values()) else {}
        rows = [(x, amounts[n]) for n, x in enumerate(rows) if amounts.get(n)]
        if not rows and not (ra and not taxable and P(a.get("retention_release"))):       # a final RA bill can claim the retention alone
            raise db.Problem("The document value is nil.")
        tax = [0, 0, 0]
        for x in a.get("tax_rows") if ra else tax_rows(d):
            tax[{"C": 0, "S": 1, "I": 2}.get(x["label"][0], 2)] += P(x["amount"])
        grand = P(a.get("gross_rounded")) if ra else P(t.get("grand_total"))
        rnd = grand - taxable - sum(tax)
        ret, rec, tds, gtds, back = (P(a.get(k)) if ra else 0 for k in ("retention", "recovery", "tds_it", "tds_gst", "retention_release"))
        used = [(x["receipt_id"], P(x.get("amount"))) for x in d.get("advance_adjustments") or [] if P(x.get("amount"))] if d["kind"] == "invoice" else []
        services = [str(x.get("hsn") or "").startswith("99") for x, _ in rows]
        kind = 3001 if ra or (any(services) and not all(services)) else 3003 if all(services) else 3002
        inv = con.execute("SELECT * FROM invoices WHERE ext = ?", (d.get("inv_id") or "-",)).fetchone() if note else None
        if note and not inv:
            raise Wait(f"Its invoice {d.get('inv_no') or ''} is not posted yet.")
        cust = {**{k: str((d.get("customer") or {}).get(k) or "") for k in ("name", "gstin", "state_code", "address", "contact", "phone", "email")}, **dict(zip(("city", "pin"), place_of((d.get("customer") or {}).get("address")), strict=True)), "pos": books.get_setting(con, "company")["gstin"][:2] if tax[0] else str((d.get("customer") or {}).get("state_code") or (d.get("customer") or {}).get("gstin") or "36")[:2]}
        due = first_date(d.get("due_date")) or add_days(d["date"], credit_days(d))
        vals = {"number": d["doc_no"], "kind": "Credit Note" if note else "Invoice", "project_id": pid, "against_id": inv["id"] if inv else None, "customer": json.dumps(cust), "dated": d["date"], "due": max(due, d["date"]), "note": str(d.get("reason") or "")[:300],
                "status": st, "taxable": taxable, "cgst": tax[0], "sgst": tax[1], "igst": tax[2], "round_off": rnd, "grand": grand, "retention": ret, "advance": rec + sum(v for _, v in used), "retention_due": add_days(d["date"], 365) if ret else "",
                "irn": str(d.get("irn") or "").lower(), "reverse_charge": int(str(d.get("reverse_charge") or "") == "Yes"), "qr": str(d.get("signed_qr") or ""), "ack_no": str(d.get("ack_no") or ""), "ack_at": str(d.get("ack_date") or "")}
        details = bool(r) and all(r[k] == v for k, v in vals.items() if k not in ("number", "irn", "qr", "ack_no", "ack_at"))      # the number is checked below
        if r:
            iid = r["id"]
            if r["number"].rstrip("*") != d["doc_no"]:            # a star marks a number an older invoice had already
                raise db.Problem("The number of an issued bill changed. Inform the Apex administrator.")
            vals["number"] = r["number"]
            con.execute(f"UPDATE invoices SET {', '.join(k + ' = ?' for k in vals)}, status_at = ?, rev = rev + 1 WHERE id = ?", (*vals.values(), now(), iid))  # noqa: S608
        else:
            vals |= {"owner_id": user["id"], "issued_by": user["id"], "status_at": now(), "created_at": now(), "ext": ext, "number": free(con, "invoices", d["doc_no"])}
            iid = con.execute(f"INSERT INTO invoices ({', '.join(vals)}) VALUES ({','.join('?' * len(vals))})", tuple(vals.values())).lastrowid  # noqa: S608
            log(con, user, "project", pid, "Credit note" if note else "Billed", f"{d['doc_no']}, {books.inr(taxable)} excluding GST")
        con.execute("DELETE FROM invoice_lines WHERE invoice_id = ?", (iid,))
        from core.billing import QTY_REASONS
        by_rate = note and d.get("reason") not in QTY_REASONS          # nothing came back: only the price was lowered
        con.executemany("INSERT INTO invoice_lines (invoice_id, pos, order_line_id, line, account, descr, hsn, unit, qty, rate, gst_pct, amount) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        [(iid, n, x["_oid"], x["_line"], CREDITS if note else 3004 if x["_line"] == "co" else kind, str(x.get("desc") or "Item")[:4000], str(x.get("hsn") or ""), str(x.get("unit") or ""), "0" if by_rate else half(x), str(x.get("rate") or "0"), pct(x.get("gst_pct")), amt) for n, (x, amt) in enumerate(rows)])
        party, by = ("customer", cid), {}
        for x, amt in rows:
            by[x["_line"]] = by.get(x["_line"], 0) + amt
        by = by or {r[0]: r[1] for r in con.execute("SELECT line, SUM(amount) FROM entry_lines WHERE account = ? AND project_id = ? GROUP BY line HAVING SUM(amount) > 0 ORDER BY line", (RETENTION, pid))} or {"it": 1}
        acct = [(3004 if x["_line"] == "co" else kind, x["_line"], amt) for x, amt in rows]

        split = self._credit_split(con, r["id"] if r else 0, inv["id"], grand, by) if note else []

        def make():
            if note:
                out = [ln(CREDITS, k, v, pid) for k, v in by.items()] + [ln(b, HQ, v) for b, v in zip(OUT, tax, strict=True)] + [ln(ROUND, HQ, rnd)]
                out += [ln(a, k, -v, inv["project_id"], party, (dk, inv["project_id"] if dk == "advance" else inv["id"])) for dk, a, k, v in split]
                return d["date"], f"Credit note {d['doc_no']}, {cust['name']}", out
            out = [ln(b, k, -v, pid) for b, k, v in acct] + [ln(b, HQ, -v) for b, v in zip(OUT, tax, strict=True)] + [ln(ROUND, HQ, -rnd)]
            left = grand - ret - rec - tds - gtds + back - sum(v for _, v in used)
            out += [ln(CUSTOMERS, k, v, pid, party, ("invoice", iid)) for k, v in share(left, by).items()] + [ln(RETENTION, k, v, pid, party, ("retention", iid)) for k, v in share(ret, by).items()]
            out += [ln(TDS_IN, HQ, tds, party=party), ln(GST_TDS_IN, HQ, gtds, party=party)]
            out += self._off_advance(con, pid, party, rec, by)
            for rid, v in used:
                out += self._off_advance(con, homes[rid], party, v, by)
            out += self._release(con, pid, party, back, by) + advance.adjusted(con, gst_adv)
            return d["date"], f"{'RA bill' if ra else 'Invoice'} {d['doc_no']}, {cust['name']}", out
        homes, off = {}, []
        for rid, v in used if st == "Issued" else []:             # an advance is taken from the project it was received on
            m = con.execute("SELECT id, project_id, status, party_id FROM moneys WHERE ext = ?", (rid,)).fetchone()
            if not m:
                raise Wait("The receipt of its advance is not posted yet.")
            if m["party_id"] != cid:
                raise db.Problem("An advance adjusted on it was received from another customer.")
            if m["status"] != "Posted":
                raise Wait("The receipt of its advance is cancelled.")
            homes[rid] = m["project_id"]
            off.append((m["id"], v))
        gst_adv = advance.taxed(con, advance.used_by(con, iid, pid, off, rec if st == "Issued" else 0))
        facts = [d["kind"], d["date"], d["doc_no"], cid, pid, taxable, tax, rnd, grand, ret, rec, tds, gtds, back, used, sorted(acct), inv["id"] if inv else 0, *([split] if split else []), *([["gst", *((r["money_id"], v, r["advance"], r["cgst"], r["igst"]) for r, v in gst_adv)]] if gst_adv else [])]
        return iid, self._entry(con, user, old, "invoice", iid, facts, make if st == "Issued" else None, details)

    def _room(self, con, kind, ref, accounts, amount, by):
        """Splits a settlement by what is open on that bill, or by its rows when it is settled past nothing."""
        got = {}
        for (k, _), v in owed(con, kind, ref, accounts).items():
            got[k] = got.get(k, 0) + abs(v)
        return share(amount, got if sum(got.values()) >= amount and got else by)

    def _credit_split(self, con, cid, inv, amount, by):
        """[(kind, account, line, paise)]: a credit note comes off what is still owed on its invoice, then off the retention, and what was paid already becomes an advance.
        Read as if this note were not posted, so looking twice gives the same answer."""
        out, left = [], amount
        for kind, a in (("invoice", CUSTOMERS), ("retention", RETENTION)):
            room = {r[0]: r[1] for r in con.execute("SELECT l.line, SUM(l.amount) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE l.doc_kind = ? AND l.doc_id = ? AND l.account = ? AND NOT (e.kind = 'invoice' AND e.ref_id = ?) "
                                                    "GROUP BY l.line HAVING SUM(l.amount) > 0 ORDER BY l.line", (kind, inv, a, cid))}
            take = min(left, sum(room.values()))
            if take > 0:
                out += [(kind, a, k, v) for k, v in share(take, room).items() if v]
                left -= take
        return out + ([("advance", CUST_ADVANCE, k, v) for k, v in share(left, by).items() if v] if left else [])

    def _credit_again(self, con, user, invoices):
        """A receipt that changed can change where a credit note on the same invoice went: to what is owed, or to an advance."""
        for i in invoices:
            for c in con.execute("SELECT c.ext FROM invoices c WHERE c.against_id = ? AND c.ext <> '' AND c.status = 'Issued'", (i,)).fetchall():
                d, old = self.trade.store().get_doc("invoices", c["ext"]), con.execute("SELECT * FROM mirror WHERE folder = 'invoices' AND ext = ?", (c["ext"],)).fetchone()
                shut = books.get_setting(con, "books")["locked_to"]
                if d and old and not (shut and d["date"] <= shut):
                    _, sig = self._invoices(con, user, c["ext"], d, old)
                    con.execute("UPDATE mirror SET sig = ? WHERE folder = 'invoices' AND ext = ?", (sig, c["ext"]))

    def _notes_again(self, con, user, bills):
        """A vendor's bill or payment that changed can change where a debit note on that bill went: which heading its GST came off, and what is an advance with the vendor."""
        shut = books.get_setting(con, "books")["locked_to"]
        for b in dict.fromkeys(bills):
            for c in con.execute("SELECT ext FROM vcredits WHERE vbill_id = ? AND ext <> '' AND status = 'Posted'", (b,)).fetchall():
                d, old = self.trade.store().get_doc("vendor_debit_notes", c["ext"]), con.execute("SELECT * FROM mirror WHERE folder = 'vendor_debit_notes' AND ext = ?", (c["ext"],)).fetchone()
                if d and old and not (shut and d["date"] <= shut):
                    _, sig = self._vendor_debit_notes(con, user, c["ext"], d, old)
                    con.execute("UPDATE mirror SET sig = ? WHERE folder = 'vendor_debit_notes' AND ext = ?", (sig, c["ext"]))

    def _open_payable(self, con, bid, amount, by, usual):
        """{(line, account): paise}. A vendor's bill is settled in the account it was booked to, also when the vendor's class changed since."""
        got = {k: -v for k, v in owed(con, "vbill", bid, PAYABLES).items() if v < 0}
        if got and sum(got.values()) >= amount:
            return share(amount, got)
        first = {(r[0], r[1]): -r[2] for r in con.execute("SELECT l.line, l.account, SUM(l.amount) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE e.kind = 'vbill' AND e.ref_id = ? AND l.account IN (?, ?, ?, ?) GROUP BY 1, 2 HAVING SUM(l.amount) < 0 ORDER BY 1, 2", (bid, *PAYABLES))}
        return share(amount, first or {(k, usual): v for k, v in by.items()})

    def _off_advance(self, con, pid, party, amount, by):
        if not amount:
            return []
        held = {r[0]: -r[1] for r in con.execute("SELECT line, SUM(amount) FROM entry_lines WHERE account = ? AND project_id = ? GROUP BY line HAVING SUM(amount) < 0", (CUST_ADVANCE, pid))}
        return [ln(CUST_ADVANCE, k, v, pid, party, ("advance", pid)) for k, v in share(amount, held if sum(held.values()) >= amount else by).items()]

    def _release(self, con, pid, party, amount, by):
        """The final RA bill asks for the retention kept on the earlier ones."""
        out = []
        for r in con.execute("SELECT doc_id, line, SUM(amount) v FROM entry_lines WHERE account = ? AND project_id = ? AND doc_kind = 'retention' GROUP BY doc_id, line HAVING v > 0 ORDER BY doc_id, line", (RETENTION, pid)):
            v = min(amount, r["v"])
            if v > 0:
                out.append(ln(RETENTION, r["line"], -v, pid, party, ("retention", r["doc_id"])))
                amount -= v
        return out + ([ln(RETENTION, k, -v, pid, party, ("advance", pid)) for k, v in share(amount, by).items()] if amount else [])

    # ------------------------------------------------------------ money
    def _money(self, con, user, ext, d, side, party_kind, party, pid, tds, rows, on):
        """The copy of a receipt or a payment. rows: [(kind, doc id, paise)]."""
        r = con.execute("SELECT * FROM moneys WHERE ext = ?", (ext,)).fetchone()
        cash = str(d.get("mode") or "").lower() == "cash"
        vals = {"kind": side, "party_kind": party_kind, "party_id": party, "project_id": pid, "dated": d["date"], "account": books.CASH if cash else books.BANK, "amount": P(d.get("amount")), "tds": tds, "mode": str(d.get("mode") or "Bank transfer")[:40],
                "ref": str(d.get("ref") or "")[:60], "note": str(d.get("notes") or "")[:300], "status": "Posted" if on else "Reversed"}
        if r:
            mid = r["id"]
            con.execute(f"UPDATE moneys SET {', '.join(k + ' = ?' for k in vals)}, status_at = ?, rev = rev + 1 WHERE id = ?", (*vals.values(), now(), mid))  # noqa: S608
        else:
            vals |= {"number": free(con, "moneys", d["doc_no"]), "entered_by": user["id"], "status_at": now(), "created_at": now(), "ext": ext}
            mid = con.execute(f"INSERT INTO moneys ({', '.join(vals)}) VALUES ({','.join('?' * len(vals))})", tuple(vals.values())).lastrowid  # noqa: S608
        con.execute("DELETE FROM money_for WHERE money_id = ?", (mid,))
        con.executemany("INSERT INTO money_for (money_id, doc_kind, doc_id, amount) VALUES (?,?,?,?)", [(mid, *x) for x in rows])
        return mid, vals["account"], vals["amount"]

    def _payments(self, con, user, ext, d, old):
        r = con.execute("SELECT id FROM moneys WHERE ext = ?", (ext,)).fetchone()
        if not d and not r:
            return None, ""
        if not d:
            con.execute("UPDATE moneys SET status = 'Reversed', status_at = ? WHERE id = ?", (now(), r["id"]))
            sig = self._entry(con, user, old, "money", r["id"], [], None)
            self._credit_again(con, user, [x[0] for x in con.execute("SELECT doc_id FROM money_for WHERE money_id = ? AND doc_kind = 'invoice'", (r["id"],)).fetchall()])
            return r["id"], sig
        was = [x[0] for x in con.execute("SELECT doc_id FROM money_for WHERE money_id = ? AND doc_kind = 'invoice'", (r["id"],)).fetchall()] if r else []
        on = d.get("status") != "Cancelled"
        cid = self._party(con, "customers", d.get("customer"))
        pid = self._pid(con, user, d, cid)
        docs, tds = [], 0
        for x in d.get("allocations") or []:
            inv = con.execute("SELECT id, project_id FROM invoices WHERE ext = ?", (x.get("doc_id"),)).fetchone()
            if not inv:
                raise Wait(f"The bill {x.get('doc_no') or ''} it pays is not posted yet.")
            docs.append((inv["id"], inv["project_id"], P(x.get("amount")) + P(x.get("tds"))))
            tds += P(x.get("tds"))
        amount = P(d.get("amount"))
        left = amount + tds - sum(x[2] for x in docs)
        if left < 0:
            raise db.Problem("The amount allocated to bills exceeds the amount received.")
        mid, acct, _ = self._money(con, user, ext, d, "Receipt", "customer", cid, pid, tds, [("invoice", i, v) for i, _, v in docs] + ([("advance", pid, left)] if left else []), on)
        party = ("customer", cid)
        gst = advance.keep(con, mid, d, left if on else 0)

        def make():
            out = advance.on_receipt(mid, gst) + [ln(acct, HQ, amount), ln(TDS_IN, HQ, tds, party=party)]
            for iid, ipid, v in docs:
                by = {r["line"]: r["v"] for r in con.execute("SELECT line, SUM(amount) v FROM invoice_lines WHERE invoice_id = ? GROUP BY line", (iid,))}
                out += [ln(CUSTOMERS, k, -x, ipid, party, ("invoice", iid)) for k, x in self._room(con, "invoice", iid, (CUSTOMERS,), v, by).items()]
            if left:
                out += [ln(CUST_ADVANCE, k, -x, pid, party, ("advance", pid)) for k, x in share(left, self._weights(con, pid, cid)).items()]
            return d["date"], f"Received from {d['customer']['name']}, {d['doc_no']}", out
        sig = self._entry(con, user, old, "money", mid, [d["date"], cid, pid, amount, tds, acct, sorted(docs), *([["gst", *gst]] if any(gst) else [])], make if on else None)
        if not old or old["sig"] != sig:
            self._credit_again(con, user, dict.fromkeys([*was, *(x[0] for x in docs)]))
        return mid, sig

    def _weights(self, con, pid, cid=None):
        w = plan.line_weights(con, pid) if pid else {}
        if not w and cid:
            r = con.execute("SELECT l.line, SUM(l.amount) v FROM invoice_lines l JOIN invoices i ON i.id = l.invoice_id JOIN projects p ON p.id = i.project_id WHERE p.customer_id = ? GROUP BY l.line", (cid,)).fetchall()
            w = {x["line"]: x["v"] for x in r if x["v"] > 0}
        return w or {"it": 1}

    # ------------------------------------------------------------ vendor bills, debit notes and payments
    def _vendor_bills(self, con, user, ext, d, old):
        r = con.execute("SELECT * FROM vbills WHERE ext = ?", (ext,)).fetchone()
        on = bool(d) and d.get("status") in ("Booked", "Disputed", "On hold", "Paid")
        if not on:
            if not r:
                return None, ""
            con.execute("UPDATE vbills SET status = 'Cancelled', status_at = ?, rev = rev + 1 WHERE id = ?", (now(), r["id"]))
            for (eid,) in con.execute("SELECT id FROM entries WHERE kind = 'gst_credit' AND ref_id = ? AND reverses IS NULL AND id NOT IN (SELECT reverses FROM entries WHERE reverses IS NOT NULL)", (r["id"],)).fetchall():
                books._undo(con, user, eid, max(db.today(), r["in_2b"] or ""), "Bill cancelled")
            buy.itc_open(con, r["id"])
            return r["id"], self._entry(con, user, old, "vbill", r["id"], [], None)
        vid = self._party(con, "vendors", d.get("vendor"))
        v = one(con, "vendors", vid, "vendor")
        o = con.execute("SELECT * FROM pos WHERE ext = ?", (d.get("po_id") or "-",)).fetchone()
        if d.get("po_id") and not o and self.trade.store().get_doc("purchase", d["po_id"]):
            raise Wait(f"Its vendor PO {d.get('po_no') or ''} is not posted yet. If that PO is still a draft, issue it first.")
        pid = o["project_id"] if o else self._pid(con, user, d, None) if d.get("so_id") or d.get("project_ref") else None
        base, gst, rnd = P(d.get("taxable")), P(d.get("gst")), P(d.get("round_off"))
        total, ret = base + gst + rnd, P(d.get("retention"))
        gone = d.get("retention_releases") or []
        ours = books.get_setting(con, "company")["gstin"][:2]
        kept = r and not gst and r["status"] == "Posted" and r["vendor_id"] == vid and (r["reverse_charge"] or not r["cgst"] + r["sgst"] + r["igst"])      # posted without GST before: it keeps the reverse charge of that day
        rcm = rcm_then(r) if kept else to_dec(v["rcm_pct"] or 0)
        rc = not gst and bool(rcm)                                    # the vendor charges no GST: we pay it ourselves, and take the credit
        if not ours or (v["gstin"][:2] or v["state_code"]) == ours:   # CGST and SGST are always equal: an odd paisa goes to rounding
            tax, rnd, gst = (gst // 2, gst // 2, 0), rnd + gst % 2, gst - gst % 2
        else:
            tax = (0, 0, gst)
        if rc:
            tax = reverse_tax({**dict(v), "rcm_pct": rcm}, base, ours)
        rows = self._bill_rows(con, d, o, base)
        bdate = first_date(d.get("inv_date"), d.get("date"))
        vals = {"vendor_id": vid, "po_id": o["id"] if o else None, "project_id": pid, "bill_no": str(d.get("inv_no") or d["doc_no"])[:60], "bill_date": bdate, "fy": financial_year(bdate), "due": max(first_date(d.get("due_date")) or bdate, bdate), "status": "Posted", "taxable": base,
                "cgst": tax[0], "sgst": tax[1], "igst": tax[2], "round_off": rnd, "total": total, "retention": ret, "payable": total - ret, "reverse_charge": int(rc)}
        if r:
            bid = r["id"]
            con.execute(f"UPDATE vbills SET {', '.join(k + ' = ?' for k in vals)}, rev = rev + 1 WHERE id = ?", (*vals.values(), bid))  # noqa: S608
        else:
            vals |= {"number": free(con, "vbills", d["doc_no"]), "entered_by": user["id"], "status_at": now(), "created_at": now(), "ext": ext}
            bid = con.execute(f"INSERT INTO vbills ({', '.join(vals)}) VALUES ({','.join('?' * len(vals))})", tuple(vals.values())).lastrowid  # noqa: S608
        con.execute("DELETE FROM vbill_lines WHERE vbill_id = ?", (bid,))
        con.executemany("INSERT INTO vbill_lines (vbill_id, pos, po_line_id, line, account, descr, qty, rate, gst_pct, amount) VALUES (?,?,?,?,?,?,?,?,?,?)", [(bid, n, *x) for n, x in enumerate(rows)])
        party, doc = ("vendor", vid), ("vbill", bid)
        from .buy import payable_account
        by = {}
        for x in rows:
            by[x[1]] = by.get(x[1], 0) + x[7]
        was = con.execute(f"SELECT l.account FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE e.kind = 'vbill' AND e.ref_id = ? AND l.account IN ({','.join(map(str, PAYABLES))}) ORDER BY l.id DESC LIMIT 1", (bid,)).fetchone()  # noqa: S608 - fixed codes
        pay = was[0] if was and con.execute("SELECT 1 FROM entry_lines WHERE doc_kind = 'vbill' AND doc_id = ? AND account = ? LIMIT 1", doc[1:] + (was[0],)).fetchone() else payable_account(v)

        def make():
            out = [ln(x[2], x[1], x[7], pid) for x in rows] + [ln(INPUT_WAIT, HQ, gst, doc=doc), ln(ROUND, HQ, rnd)]
            if rc:
                out += [ln(a, HQ, x) for a, x in zip(books.IN, tax, strict=True)] + [ln(a, HQ, -x) for a, x in zip(books.RCM, tax, strict=True)]
            out += [ln(books.SUB_RETENTION, k, -x, pid, party, ("vretention", bid)) for k, x in share(ret, by).items() if x]
            return bdate, f"Bill {vals['bill_no']}, {v['name']}", out + [ln(pay, k, -x, pid, party, doc) for k, x in share(total - ret, by).items()]
        sig = self._entry(con, user, old, "vbill", bid, [bdate, vid, pid, base, gst, rnd, tax, [(x[1], x[2], x[7]) for x in rows], *([ret] if ret else [])], make)
        self._releases(con, user, bid, vals["bill_no"], gone, pay, pid, party)
        if r and r["in_2b"] and old and old["sig"] and sig != old["sig"]:     # its GST was taken for the figures it had: that is taken back, and waits for GSTR-2B again
            books.undo_document(con, user, "gst_credit", bid, max(db.today(), r["in_2b"]), "The bill changed")
            buy.itc_open(con, bid)
        if old and old["sig"] and sig != old["sig"]:
            self._notes_again(con, user, [bid])
        return bid, sig

    def _releases(self, con, user, bid, no, gone, pay, pid, party):
        """One entry for each release of retention: from the retention held to the amount payable. The document says which stand; only the last one can be taken back."""
        want = [(r["date"], P(r["amount"])) for r in gone]
        have = con.execute("SELECT e.id, e.dated, (SELECT SUM(amount) FROM entry_lines WHERE entry_id = e.id AND amount > 0) v FROM entries e WHERE e.kind = 'vretention' AND e.ref_id = ? AND e.reverses IS NULL "
                           "AND e.id NOT IN (SELECT reverses FROM entries WHERE reverses IS NOT NULL) ORDER BY e.id", (bid,)).fetchall()
        same = next((n for n, (a, b) in enumerate(zip(have, want, strict=False)) if (a["dated"], a["v"]) != b), min(len(have), len(want)))
        for x in reversed(have[same:]):
            books._undo(con, user, x["id"], max(db.today(), x["dated"]), "Release of retention cancelled")
        for when, amt in want[same:]:
            left = {x["line"]: x["v"] for x in con.execute("SELECT line, -SUM(amount) v FROM entry_lines WHERE account = ? AND doc_kind = 'vretention' AND doc_id = ? GROUP BY line HAVING v > 0 ORDER BY line", (books.SUB_RETENTION, bid))}
            if amt > sum(left.values()):
                raise db.Problem(f"Retention of {books.inr(amt)} cannot be released on bill {no}: {books.inr(sum(left.values()))} is held in the accounts.")
            lines = [z for k, x in share(amt, left).items() if x for z in (ln(books.SUB_RETENTION, k, x, pid, party, ("vretention", bid)), ln(pay, k, -x, pid, party, ("vbill", bid)))]
            books.post(con, user, "vretention", bid, when, f"Retention released, bill {no}", lines)
        if have[same:] or want[same:]:                            # the vendor's class may have changed since the bill was posted
            right_heading(con, user, party[1])

    def _bill_rows(self, con, d, o, base):
        """[(PO line, service line, account, description, quantity, rate, GST %, paise)]. Compass takes a vendor's bill as one amount; here it is shared over the PO's rows."""
        acct, line = int(D(d.get("cost_account")) or 0), d.get("sline") or ""
        lines = [x for x in con.execute("SELECT * FROM po_lines WHERE po_id = ? ORDER BY pos", (o["id"],))] if o else []
        w = {x["id"]: P(D(x["qty"]) * D(x["rate"])) for x in lines}
        if sum(w.values()):
            out, part = [], share(base, w)
            for x in lines:
                amt = part[x["id"]]
                if amt:
                    q = Decimal(amt) / 100 / D(x["rate"]) if D(x["rate"]) else D(x["qty"])
                    q = D(x["qty"]) if abs(q - D(x["qty"])) < Decimal("0.005") else q
                    head = x["account"] if x["account"] == STOCK else acct or x["account"]
                    out.append((x["id"], self._line_for(con, head, line or x["line"]), head, x["descr"], f"{q:.6f}".rstrip("0").rstrip("."), x["rate"], x["gst_pct"], amt))
            return out
        a = acct or COST.get(line or "it", 4001)
        return [(None, self._line_for(con, a, line or "it"), a, str(d.get("notes") or "Vendor bill")[:300] or "Vendor bill", "1", f"{Decimal(base) / 100:f}", "0", base)]

    @staticmethod
    def _line_for(con, account, line):
        a = con.execute("SELECT split FROM accounts WHERE code = ?", (account,)).fetchone()
        return HQ if a and a["split"] == "company" else line

    def _vendor_debit_notes(self, con, user, ext, d, old):
        r = con.execute("SELECT x.*, b.vendor_id FROM vcredits x JOIN vbills b ON b.id = x.vbill_id WHERE x.ext = ?", (ext,)).fetchone()
        on = bool(d) and d.get("status") == "Issued"
        if not on and not r:
            return None, ""
        if not on:
            con.execute("UPDATE vcredits SET status = 'Cancelled', rev = rev + 1 WHERE id = ?", (r["id"],))
            sig = self._entry(con, user, old, "vcredit", r["id"], [], None)
            if r["advance"]:
                books.level_advances(con, user, "vcredit", r["id"], max(db.today(), r["dated"]), "vendor", r["vendor_id"])
            return r["id"], sig
        b = con.execute("SELECT * FROM vbills WHERE ext = ?", (d.get("bill_id") or "-",)).fetchone()
        if not b:
            raise Wait(f"The vendor bill {d.get('bill_no') or ''} it relates to is not posted yet.")
        if b["status"] != "Posted":
            raise db.Problem(f"The vendor bill {b['bill_no']} it relates to is cancelled. Cancel this debit note too.")
        base, gst, total = P(d.get("taxable")), P(d.get("gst")), P(d.get("total"))
        others = con.execute("SELECT COALESCE(SUM(amount), 0) FROM vcredits WHERE vbill_id = ? AND status = 'Posted' AND ext <> ?", (b["id"], ext)).fetchone()[0]
        if base + others > b["taxable"] + 100:                        # a rupee of rounding is allowed where the note is issued
            raise db.Problem("Its value, with the other notes on this bill, exceeds the value of the bill." if others else "Its value exceeds the value of the bill it relates to.")
        rc = bool(b["reverse_charge"])
        if rc:                                                        # the vendor charged no GST, so none of it comes off what we owe
            total, gst = total - gst, 0
        gst -= 0 if b["igst"] else gst % 2
        rnd = total - base - gst
        tax = (0, 0, gst) if b["igst"] else (gst // 2, gst // 2, 0)
        if rc and b["taxable"]:                                       # the same share of the tax we paid ourselves goes back
            tax = tuple(int((Decimal(b[k]) * base / b["taxable"]).to_integral_value(rounding="ROUND_HALF_UP")) for k in ("cgst", "sgst", "igst"))
        vals = {"vbill_id": b["id"], "note_no": d["doc_no"], "dated": d["date"], "reason": str(d.get("reason") or "")[:300], "amount": base, "cgst": tax[0], "sgst": tax[1], "igst": tax[2], "round_off": rnd, "total": total}
        if r:
            cid = r["id"]
            con.execute(f"UPDATE vcredits SET {', '.join(k + ' = ?' for k in vals)}, status = 'Posted', rev = rev + 1 WHERE id = ?", (*vals.values(), cid))  # noqa: S608 - fixed column names
        else:
            vals |= {"advance": 0, "user_id": user["id"], "created_at": now(), "ext": ext}
            cid = con.execute(f"INSERT INTO vcredits ({', '.join(vals)}) VALUES ({','.join('?' * len(vals))})", tuple(vals.values())).lastrowid  # noqa: S608 - fixed column names
        by, acc = {}, {}
        for x in con.execute("SELECT line, account, amount FROM vbill_lines WHERE vbill_id = ? ORDER BY pos", (b["id"],)):
            by[x["line"]] = by.get(x["line"], 0) + x["amount"]
            acc[(x["line"], x["account"])] = acc.get((x["line"], x["account"]), 0) + x["amount"]
        ven = one(con, "vendors", b["vendor_id"], "vendor")
        party, doc, adv = ("vendor", ven["id"]), ("vbill", b["id"]), books.SUB_ADVANCE if ven["kind"] == "Subcontractor" else VEND_ADVANCE
        # it comes off what is still owed on the bill; what was paid already becomes an advance with the vendor. Read as if this note were not posted, so looking twice gives the same answer
        room = {(x[0], x[1]): -x[2] for x in con.execute("SELECT l.line, l.account, SUM(l.amount) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE l.doc_kind = 'vbill' AND l.doc_id = ? AND l.account IN (?, ?, ?, ?) AND NOT (e.kind = 'vcredit' AND e.ref_id = ?) "
                                                         "GROUP BY 1, 2 HAVING SUM(l.amount) < 0 ORDER BY 1, 2", (b["id"], *PAYABLES, cid))}
        take = min(total, sum(room.values()))
        spare = total - take
        con.execute("UPDATE vcredits SET advance = ? WHERE id = ?", (spare, cid))
        used = not rc and bool(b["in_2b"]) and not (r and r["before_2b"])      # the bill's ITC was taken before this note: the note takes its share back

        def make():
            out = [ln(a, k, -v, b["project_id"]) for (k, a), v in share(base, acc).items()] + [ln(ROUND, HQ, -rnd)]
            if rc:
                out += [ln(a, HQ, -v) for a, v in zip(books.IN, tax, strict=True)] + [ln(a, HQ, v) for a, v in zip(books.RCM, tax, strict=True)]
            else:
                out += [ln(a, HQ, -v) for a, v in zip(books.IN, tax, strict=True)] if used else [ln(INPUT_WAIT, HQ, -gst, doc=doc)]
            out += [ln(a, k, v, b["project_id"], party, doc) for (k, a), v in share(take, room).items()] if take else []
            out += [ln(adv, k, v, b["project_id"], party, ("advance", b["project_id"])) for k, v in share(spare, by).items()] if spare else []
            return d["date"], f"Debit note {d['doc_no']} on bill {b['bill_no']}", out
        facts = [d["date"], b["id"], base, gst, total, *(["2b"] if used else []), *([["advance", spare]] if spare else []), *([["tax", *tax]] if rc else [])]
        return cid, self._entry(con, user, old, "vcredit", cid, facts, make)

    def _vendor_payments(self, con, user, ext, d, old):
        r = con.execute("SELECT id FROM moneys WHERE ext = ?", (ext,)).fetchone()
        on = bool(d) and d.get("status") == "Paid"
        if not on and not r:
            return None, ""
        if not on:
            con.execute("UPDATE moneys SET status = 'Reversed', status_at = ? WHERE id = ?", (now(), r["id"]))
            sig = self._entry(con, user, old, "money", r["id"], [], None)
            self._notes_again(con, user, [x[0] for x in con.execute("SELECT doc_id FROM money_for WHERE money_id = ? AND doc_kind = 'vbill'", (r["id"],)).fetchall()])
            return r["id"], sig
        vid = self._party(con, "vendors", d.get("vendor"))
        docs, tds = [], 0
        for x in d.get("allocations") or []:
            b = con.execute("SELECT * FROM vbills WHERE ext = ?", (x.get("bill_id"),)).fetchone()
            if not b:
                raise Wait(f"The vendor bill {x.get('inv_no') or ''} it pays is not posted yet.")
            docs.append((b["id"], b["project_id"], P(x.get("amount")) + P(x.get("tds"))))
            tds += P(x.get("tds"))
        amount = P(d.get("amount"))
        left = amount + tds - sum(x[2] for x in docs)
        if left < 0:
            raise db.Problem("The amount allocated to bills exceeds the amount paid.")
        ven = one(con, "vendors", vid, "vendor")
        kind = next((k for k in (d.get("tds_kind"), ven["tds_kind"]) if k in TDS_KINDS), "Contractors")
        pid = docs[0][1] if docs else None
        mid, acct, _ = self._money(con, user, ext, d, "Payment", "vendor", vid, pid, tds, [("vbill", i, v) for i, _, v in docs] + ([("advance", pid, left)] if left else []), on)
        party = ("vendor", vid)
        from .buy import payable_account
        pay, adv = payable_account(ven), books.SUB_ADVANCE if ven["kind"] == "Subcontractor" else VEND_ADVANCE

        def make():
            out = [ln(acct, HQ, -amount), ln(TDS_KINDS[kind], HQ, -tds, party=party)]
            by = {}
            for bid, bpid, v in docs:
                w = {r["line"]: r["v"] for r in con.execute("SELECT line, SUM(amount) v FROM vbill_lines WHERE vbill_id = ? GROUP BY line", (bid,))}
                by = {k: by.get(k, 0) + w.get(k, 0) for k in {**by, **w}}
                out += [ln(a, k, x, bpid, party, ("vbill", bid)) for (k, a), x in self._open_payable(con, bid, v, w, pay).items()]
            if left:
                out += [ln(adv, k, x, pid, party, ("advance", pid)) for k, x in share(left, by or {"it" if d.get("sline") not in LINES else d["sline"]: 1}).items()]
            return d["date"], f"Paid to {d['vendor']['name']}, {d['doc_no']}", out
        sig = self._entry(con, user, old, "money", mid, [d["date"], vid, amount, tds, kind, acct, sorted(docs, key=str)], make)
        if old and old["sig"] and old["sig"] != sig:
            self._notes_again(con, user, [x[0] for x in docs])
        return mid, sig


def older(con):
    """How many documents were made before Apex 0.4, which can be read but not changed."""
    return {k: con.execute(f"SELECT COUNT(*) FROM {t} WHERE ext = ''").fetchone()[0] for k, t in (("quotes", "quotes"), ("invoices", "invoices"), ("orders", "pos"), ("vendor-bills", "vbills"))}  # noqa: S608 - fixed table names


def waiting(con):
    """Documents that are saved but could not be copied or posted."""
    return con.execute("SELECT * FROM mirror WHERE problem <> '' ORDER BY at").fetchall()
