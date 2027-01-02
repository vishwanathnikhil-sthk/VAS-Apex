"""Purchase and material requests, and the stores.

  * What is bought for the store is an asset (Materials in Store). Its cost goes to a project on the day it is issued to that project, at the cost it was bought for.
  * The oldest stock goes out first. Every issue, transfer, return and write-off names the lot it took from, so the value of the store can be traced to its goods receipts.
  * What is bought for a project is the project's cost from the vendor's bill, as before. It is never counted as stock, until the site returns the surplus to the store.
  * A request inside the order and the budget of its project needs no approval. Any other one is approved by a person who did not make it."""
from decimal import Decimal

from . import books, buy, plan
from .access import can
from .db import Problem, log, next_number, now, today, tx
from .presale import done, num, pass_by, propose
from .rules.calc import to_dec
from .books import HQ
from .rules.pricing import LINES, paise
from .sales import as_id, choice, day, one, same_rev, show_date, text

STOCK, ADJUST = 2201, 4009                                        # Materials in Store; Stock Adjustment
COST = {"in": 4003, "it": 4001, "re": 4005, "co": 4104, HQ: 5122}
KINDS, PURPOSES = ("Purchase", "Material"), ("Project", "Stock", "Office")
MEANINGS = [("Request", s, w) for s, w in (("Waiting For Approval", "Outside the order or budget of a project, or for stock or the office"), ("Approved", "To be purchased, or issued from the store"), ("Ordered", "Everything on it is on a vendor PO or issued"), ("Closed", "Nothing more is needed"), ("Refused", "Not approved"))]
D0 = Decimal(0)


def key(descr, unit):
    """One name for one thing in the store, so that two lots of it are added up."""
    return " ".join(str(descr).lower().split())[:200] + "|" + str(unit).strip().lower()


# ------------------------------------------------------------------ requests
def request_lines(con, rid):
    return con.execute("SELECT * FROM request_lines WHERE request_id = ? ORDER BY pos", (rid,)).fetchall()


def asked(con, pid, but=0):
    """{order line: quantity on requests that still count}"""
    out = {}
    for r in con.execute("SELECT l.order_line_id k, l.qty FROM request_lines l JOIN requests r ON r.id = l.request_id WHERE r.project_id = ? AND r.status NOT IN ('Refused', 'Cancelled') AND l.order_line_id IS NOT NULL AND r.id <> ?", (pid, but)):
        out[r["k"]] = out.get(r["k"], D0) + to_dec(r["qty"])
    return out


def outside(con, pid, kind, lines, but=0):
    """Why a request of a project is outside its order or budget, or nothing."""
    if not pid:
        return "It is not for a project"
    have = {o["id"]: o for o in plan.order_lines(con, pid)}
    used, out = asked(con, pid, but), []
    for x in lines:
        o = have.get(x["order_line_id"])
        if not o:
            out.append(f"{x['descr'][:60]} is not on the order")
            continue
        if used.get(o["id"], D0) + to_dec(x["qty"]) > o["qty_d"]:
            out.append(f"{x['descr'][:60]}: {used.get(o['id'], D0) + to_dec(x['qty']):f} requested, {o['qty_d']:f} on the order")
        elif kind == "Purchase" and to_dec(o["cost"]) and to_dec(x["cost"]) > to_dec(o["cost"]):
            out.append(f"{x['descr'][:60]}: the expected rate is above the budget")
    return ". ".join(out[:3]) + (f", and {len(out) - 3} more" if len(out) > 3 else "")


def _rows(con, pid, rows):
    have = {o["id"]: o for o in plan.order_lines(con, pid)} if pid else {}
    out = []
    for n, r in enumerate(rows, 1):
        q = str(r.get("qty") or "").strip()
        if not q and (r.get("order_line_id") or not str(r.get("descr") or "").strip()):
            continue
        q = num(q or "0", f"Row {n}, quantity", places=3)
        if q <= 0:
            raise Problem(f"Row {n}: enter a quantity above zero.")
        o = have.get(as_id(r["order_line_id"], "Item")) if r.get("order_line_id") else None
        if o:
            out.append({"order_line_id": o["id"], "line": o["line"], "descr": o["descr"], "make": o["make"], "hsn": o["hsn"], "unit": o["unit"], "qty": f"{q:f}", "cost": f"{num(r.get('cost') or o['cost'] or '0', f'Row {n}, rate', places=2):f}", "gst_pct": o["gst_pct"]})
        else:
            out.append({"order_line_id": None, "line": choice(r.get("line"), (*LINES, HQ), f"Row {n}, service line"), "descr": text(r.get("descr"), f"Row {n}, description", 2000, need=True), "make": text(r.get("make"), f"Row {n}, make", 80), "hsn": "".join(c for c in str(r.get("hsn") or "") if c.isdigit())[:8],
                        "unit": text(r.get("unit"), f"Row {n}, unit", 20) or "nos.", "qty": f"{q:f}", "cost": f"{num(r.get('cost') or '0', f'Row {n}, rate', places=2):f}", "gst_pct": f"{num(r.get('gst_pct') or '18', f'Row {n}, GST', high=Decimal(40), places=2):f}"})
    if not out:
        raise Problem("Enter at least one line with a quantity.")
    return out


def save_request(con, user, f, rows):
    """A new request. Inside the order and budget of its project it is approved at once."""
    kind, purpose = choice(f.get("kind"), KINDS, "Type"), choice(f.get("purpose"), PURPOSES, "Purpose")
    with tx(con):
        pid = None
        if purpose == "Project":
            pid = as_id(f.get("project_id"), "Project")
            plan.live(con, pid, ended=True)
        lines = _rows(con, pid, rows)
        why = outside(con, pid, kind, lines) if pid else "For stock" if purpose == "Stock" else "For the office"
        if why and not text(f.get("reason"), "Reason", 300) and pid:
            raise Problem(f"Reason: {why}. Enter why it is needed.")
        v = {"number": next_number(con, "request", today()), "kind": kind, "purpose": purpose, "project_id": pid, "needed": day(f.get("needed"), "Needed by", not_before=today()), "note": text(f.get("note"), "Note", 300), "reason": " ".join(x for x in (f"{why}." if why else "", text(f.get("reason"), "Reason", 300)) if x)[:600],
             "outside": int(bool(why)), "status": "Waiting For Approval" if why else "Approved", "by_id": user["id"], "decided_at": "" if why else now(), "created_at": now()}
        rid = con.execute(f"INSERT INTO requests ({', '.join(v)}) VALUES ({','.join('?' * len(v))})", tuple(v.values())).lastrowid  # noqa: S608 - fixed column names
        con.executemany(f"INSERT INTO request_lines (request_id, pos, {', '.join(lines[0])}) VALUES (?,?,{','.join('?' * len(lines[0]))})", [(rid, n, *x.values()) for n, x in enumerate(lines)])  # noqa: S608
        log(con, user, "request", rid, "Created", f"{len(lines)} {'line' if len(lines) == 1 else 'lines'}. {why}".strip())
        if why:
            for boss in _approvers(con, user, pid):
                propose(con, user, boss, f"Approve request {v['number']}", today(), f"/requests/{rid}", v["number"])
        else:
            _hand_on(con, user, rid, v)
    return rid


def _approvers(con, user, pid):
    """The project's manager, or the Owner when the manager asked for it."""
    boss = one(con, "projects", pid, "project")["manager_id"] if pid else None
    u = con.execute("SELECT id FROM users WHERE active = 1 AND id = ? AND id <> ?", (boss or 0, user["id"])).fetchone() or con.execute("SELECT id FROM users WHERE active = 1 AND role IN ('Owner', 'Admin') AND id <> ? ORDER BY role <> 'Owner', id LIMIT 1", (user["id"],)).fetchone()
    return [u["id"]] if u else []


def _hand_on(con, user, rid, r):
    from . import process
    who = one(con, "projects", r["project_id"], "project")["manager_id"] if r["kind"] == "Material" and r["project_id"] else process.owner(con, 3)
    if who and who != user["id"]:
        propose(con, user, who, f"{'Order' if r['kind'] == 'Purchase' else 'Issue'} what request {r['number']} needs", r["needed"], f"/requests/{rid}", r["number"])


def move_request(con, user, rid, f):
    to = choice(f.get("to"), ("Approved", "Refused", "Cancelled", "Closed"), "Step")
    with tx(con):
        r = one(con, "requests", rid, "request")
        same_rev(r, f.get("rev"), "request")
        mine, boss = r["by_id"] == user["id"], can(user, "request.approve")
        if r["status"] not in {"Approved": ("Waiting For Approval",), "Refused": ("Waiting For Approval",), "Cancelled": ("Waiting For Approval", "Approved"), "Closed": ("Approved", "Ordered")}[to]:
            raise Problem("This request has moved on. Reload the page.")
        if to in ("Approved", "Refused") and not boss:
            raise Problem("A request is approved by a Project Manager, an Admin or the Owner.")
        if to == "Approved" and mine and user["role"] != "Owner":
            raise Problem("Another person must approve what you requested.")
        if to in ("Cancelled", "Closed") and not (mine or boss or can(user, "buy.edit")):
            raise Problem("Only the person who made this request, or a manager, can end it.")
        if to == "Cancelled" and any(covered(con, rid).values()):
            raise Problem("A part of it is ordered or issued already. Close it instead.")
        why = text(f.get("reason"), "Reason", 300, need=to != "Approved" and not (to == "Cancelled" and mine))
        if to == "Approved" and mine:
            pass_by(con, user, 3, f"Approved own request {r['number']}", f"/requests/{rid}", why or "The Owner approved own request")
        con.execute("UPDATE requests SET status = ?, decided_by = ?, decided_at = CASE WHEN ? IN ('Approved', 'Refused') THEN ? ELSE decided_at END, rev = rev + 1 WHERE id = ?", (to, user["id"], to, now(), rid))
        log(con, user, "request", rid, to, why)
        done(con, f"/requests/{rid}")
        if to == "Approved":
            _hand_on(con, user, rid, r)
    return to


ON_PO = {}                                                        # filled by pages_stock: {"of": function(con, request lines) -> {request line: quantity on vendor POs}}


def covered(con, rid):
    """{request line: quantity on vendor POs or issued from a store}"""
    ids = [x["id"] for x in request_lines(con, rid)]
    out = dict.fromkeys(ids, D0)
    for k, q in (ON_PO["of"](con, set(ids)) if "of" in ON_PO else {}).items():
        out[k] += q
    for u in con.execute("SELECT u.request_line_id k, u.qty FROM lot_uses u JOIN request_lines l ON l.id = u.request_line_id WHERE l.request_id = ?", (rid,)):
        out[u["k"]] += to_dec(u["qty"])
    return out


def settle(con, user, rid):
    """Ordered, when nothing of it is left to order or issue; Approved again, when a PO was cancelled."""
    r = one(con, "requests", rid, "request")
    if r["status"] not in ("Approved", "Ordered"):
        return
    got = covered(con, rid)
    to = "Ordered" if all(got[x["id"]] >= to_dec(x["qty"]) for x in request_lines(con, rid)) else "Approved"
    if to != r["status"]:
        con.execute("UPDATE requests SET status = ?, accepted_at = CASE WHEN accepted_at = '' THEN ? ELSE accepted_at END, rev = rev + 1 WHERE id = ?", (to, now(), rid))
        log(con, user, "request", rid, to)
        if to == "Ordered":
            done(con, f"/requests/{rid}")


# ------------------------------------------------------------------ lots
def _lot(con, user, store, x, qty, cost, d, kind, ref, ref_line="", came=None):
    return con.execute("INSERT INTO lots (store_id, item, descr, unit, line, order_line_id, qty, cost, day, ref_kind, ref, ref_line, from_lot, user_id, at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (store, key(x["descr"], x["unit"]), x["descr"], x["unit"], x["line"], x.get("order_line_id"), f"{qty:f}", f"{cost:f}", d, kind, str(ref), str(ref_line), came, user["id"], now())).lastrowid


def _use(con, user, lot, kind, qty, d, project=None, note="", ref_kind="", ref="", request_line=None):
    return con.execute("INSERT INTO lot_uses (lot_id, kind, qty, day, project_id, note, ref_kind, ref, request_line_id, user_id, at) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (lot, kind, f"{qty:f}", d, project, note, ref_kind, str(ref), request_line, user["id"], now())).lastrowid


def left(con, store, item=None, upto="9999"):
    """Lots of a store with something left, the oldest first: [{lot fields, left}]"""
    gone = {}
    for u in con.execute("SELECT u.lot_id, u.qty FROM lot_uses u JOIN lots l ON l.id = u.lot_id WHERE l.store_id = ? AND u.day <= ?", (store, upto)):
        gone[u["lot_id"]] = gone.get(u["lot_id"], D0) + to_dec(u["qty"])
    out = []
    for r in con.execute("SELECT * FROM lots WHERE store_id = ? AND (? IS NULL OR item = ?) AND day <= ? ORDER BY day, id", (store, item, item, upto)):
        if (q := to_dec(r["qty"]) - gone.get(r["id"], D0)) != 0:
            out.append({**dict(r), "left": q})
    return out


def site_store(con, pid):
    """The store of a project's site, made when something first goes there. Its ID comes from the project's, so that two PCs make the same one."""
    r = con.execute("SELECT id FROM stores WHERE project_id = ?", (pid,)).fetchone()
    if r:
        return r["id"]
    p = one(con, "projects", pid, "project")
    c = con.execute("SELECT state_code FROM customers WHERE id = ?", (p["customer_id"],)).fetchone()
    return con.execute("INSERT INTO stores (id, name, kind, project_id, state_code) VALUES (?, ?, 'Site', ?, ?)", (pid + 1000, f"Site, {p['number']}", pid, (c and c["state_code"]) or "36")).lastrowid


def received(con, user, gid):
    """The lots of one goods receipt for stock follow the receipt: made when it is recorded, emptied when it is cancelled."""
    g = one(con, "grns", gid, "goods receipt")
    o = one(con, "pos", g["po_id"], "order")
    if o["purpose"] != "Stock":
        return
    have = {r["ref_line"]: r for r in con.execute("SELECT * FROM lots WHERE ref_kind = 'grn' AND ref = ?", (str(gid),))}
    want = {str(x["po_line_id"]): x for x in con.execute("SELECT g.po_line_id, g.qty, l.descr, l.unit, l.line, l.rate FROM grn_lines g JOIN po_lines l ON l.id = g.po_line_id JOIN accounts a ON a.code = l.account WHERE g.grn_id = ? AND l.account = ?", (gid, STOCK)) if to_dec(x["qty"])}
    for k, x in want.items():
        r = have.pop(k, None)
        if r is None:
            _lot(con, user, 1, dict(x), to_dec(x["qty"]), to_dec(x["rate"]), g["day"], "grn", gid, k)
        elif to_dec(r["qty"]) != to_dec(x["qty"]) or to_dec(r["cost"]) != to_dec(x["rate"]):
            con.execute("UPDATE lots SET qty = ?, cost = ?, day = ? WHERE id = ?", (x["qty"], x["rate"], g["day"], r["id"]))
    for r in have.values():
        con.execute("UPDATE lots SET qty = '0' WHERE id = ?", (r["id"],))


def taken(con, gid):
    """Whether anything of a goods receipt has left the store."""
    return con.execute("SELECT 1 FROM lot_uses u JOIN lots l ON l.id = u.lot_id WHERE l.ref_kind = 'grn' AND l.ref = ? AND CAST(l.qty AS REAL) > 0 LIMIT 1", (str(gid),)).fetchone() is not None


def _post(con, user, d, note, rows):
    """rows: [(lot, quantity, debit account, debit project, credit account, credit project)]"""
    lines = []
    for x, q, da, dp, ca, cp in rows:
        v = paise(q * to_dec(x["cost"]))
        lines += [books.ln(da, x["line"], v, dp), books.ln(ca, x["line"], -v, cp)]
    first = con.execute("SELECT MAX(id) FROM lot_uses").fetchone()[0]
    return books.post(con, user, "store", first, d, note[:300], lines)


def _take(con, user, store, item, qty, d, kind, project=None, note="", request_line=None, ref_kind="", ref=""):
    """Takes a quantity from the oldest lots. [(lot, quantity, use id)]"""
    out, want = [], qty
    for x in left(con, store, item):
        if x["day"] > d:
            continue
        q = min(want, x["left"])
        if q <= 0:
            continue
        out.append((x, q, _use(con, user, x["id"], kind, q, d, project, note, ref_kind, ref, request_line)))
        want -= q
        if not want:
            return out
    name = con.execute("SELECT descr, unit FROM lots WHERE store_id = ? AND item = ?", (store, item)).fetchone()
    raise Problem(f"{name['descr'][:80] if name else 'This item'}: only {qty - want:f} {name['unit'] if name else ''} {'is' if qty - want == 1 else 'are'} in the store on {show_date(d)}.")


def _day(f):
    d = day(f.get("day") or today(), "Date")
    if d > today():
        raise Problem("Date cannot be in the future.")
    return d


def _places(con, f):
    a, b = one(con, "stores", as_id(f.get("store_id"), "From"), "store"), None
    if f.get("to_id"):
        b = one(con, "stores", as_id(f.get("to_id"), "To"), "store")
    elif f.get("project_id"):
        b = one(con, "stores", site_store(con, as_id(f.get("project_id"), "Project")), "store")
    return a, b


def head_of(con, pid, line):
    """The cost account that material goes to on a project."""
    p = one(con, "projects", pid, "project")
    return p["account"] or COST[line]


def transfer(con, user, f, rows):
    """From one store to another. rows: [{item, qty, request_line_id}]. Between the company's store and a site, the cost moves with the material; also between two sites."""
    d, note = _day(f), text(f.get("note"), "Note", 300)
    with tx(con):
        a, b = _places(con, f)
        if not b or a["id"] == b["id"]:
            raise Problem("Choose two different places.")
        if b["project_id"]:
            p = plan.live(con, b["project_id"], ended=True)
            if d < p["po_date"]:
                raise Problem(f"The date cannot be before the project started, {show_date(p['po_date'])}.")
        out, moved, n = [], [], 0
        for r in rows:
            if not str(r.get("qty") or "").strip():
                continue
            q = num(r["qty"], "Quantity", places=3)
            if q <= 0:
                raise Problem("Enter quantities above zero.")
            rl = one(con, "request_lines", as_id(r["request_line_id"], "Request line"), "request line") if r.get("request_line_id") else None
            for x, part, uid in _take(con, user, a["id"], str(r.get("item") or ""), q, d, "Transfer", b["project_id"], note, rl["id"] if rl else None):
                _lot(con, user, b["id"], {**x, "order_line_id": rl["order_line_id"] if rl else x["order_line_id"] if b["project_id"] == a["project_id"] else None}, part, to_dec(x["cost"]), d, "transfer", uid, "", x["id"])
                da, ca = (head_of(con, s["project_id"], x["line"]) if s["project_id"] else STOCK for s in (b, a))
                moved.append((x, part, da, b["project_id"], ca, a["project_id"]))
            n += 1
            out.append(f"{q:f} {r['item'].split('|')[0][:40]}")
        if not n:
            raise Problem("Enter a quantity against at least one item.")
        if any(m[2:4] != m[4:6] for m in moved):
            _post(con, user, d, f"Material from {a['name']} to {b['name']}", [m for m in moved if m[2:4] != m[4:6]])
        for s in (a, b):
            log(con, user, "store", s["id"], "Transferred", f"{a['name']} to {b['name']}: {', '.join(out)}"[:400])
        for rid in {one(con, "request_lines", as_id(r["request_line_id"], "Request line"), "request line")["request_id"] for r in rows if r.get("request_line_id")}:
            settle(con, user, rid)
    return a, b


def write_off(con, user, f):
    """Used at site, wasted, or a stock count that differs. At a site the cost is on the project already, so nothing is posted."""
    kind, d = choice(f.get("kind"), ("Used", "Wasted", "Count"), "Transaction type"), _day(f)
    with tx(con):
        s, item = one(con, "stores", as_id(f.get("store_id"), "Store"), "store"), str(f.get("item") or "")
        note = text(f.get("note"), "Note", 300, need=kind != "Used")
        if kind == "Used" and not s["project_id"]:
            raise Problem("Material is used on a project. Transfer it to the site first.")
        q = num(f.get("qty") or "", "Quantity", places=3)
        if kind == "Count":
            lots = left(con, s["id"], item)
            diff = q - sum((x["left"] for x in lots), D0)
            if not diff:
                raise Problem("The count agrees with the store.")
            if s["project_id"]:
                raise Problem("At a site, enter what was used or wasted instead.")
            if diff > 0:
                like = con.execute("SELECT * FROM lots WHERE store_id = ? AND item = ? ORDER BY day DESC, id DESC LIMIT 1", (s["id"], item)).fetchone()
                if not like:
                    raise Problem("That item was never in this store. Enter it as opening stock.")
                _lot(con, user, s["id"], dict(like), diff, to_dec(like["cost"]), d, "count", "")
                _post(con, user, d, f"Stock count, {s['name']}: {note}", [(like, diff, STOCK, None, ADJUST, None)])
            else:
                got = _take(con, user, s["id"], item, -diff, d, "Count", note=note)
                _post(con, user, d, f"Stock count, {s['name']}: {note}", [(x, p, ADJUST, None, STOCK, None) for x, p, _ in got])
        else:
            if q <= 0:
                raise Problem("Enter a quantity above zero.")
            got = _take(con, user, s["id"], item, q, d, kind, s["project_id"], note)
            if not s["project_id"]:
                _post(con, user, d, f"Written off from {s['name']}: {note}", [(x, p, ADJUST, None, STOCK, None) for x, p, _ in got])
        log(con, user, "store", s["id"], {"Count": "Stock counted", "Used": "Consumed", "Wasted": "Wastage"}[kind], f"{q:f}, {item.split('|')[0][:80]}. {note}"[:400])
    return kind


def opening(con, user, f):
    """Stock that was there before Apex. Its value is a part of the opening balances, which the Accountant enters by journal."""
    with tx(con):
        s = one(con, "stores", as_id(f.get("store_id"), "Store"), "store")
        if s["project_id"]:
            raise Problem("Opening stock is entered for a store of the Company.")
        x = {"descr": text(f.get("descr"), "Material", 400, need=True), "unit": text(f.get("unit"), "Unit", 20, need=True), "line": choice(f.get("line"), list(LINES), "Service line")}
        q, c = num(f.get("qty") or "", "Quantity", places=3), num(f.get("cost") or "0", "Cost of one", places=2)
        if q <= 0:
            raise Problem("Enter a quantity above zero.")
        _lot(con, user, s["id"], x, q, c, _day(f), "opening", "")
        log(con, user, "store", s["id"], "Opening stock entered", f"{q:f} {x['unit']}, {x['descr'][:80]}, at {c:f}")


def surplus(con, user, pid, f):
    """Material bought for a project and left over goes to the store, at the rate of its order. The project's cost comes down by the same amount."""
    d = _day(f)
    with tx(con):
        plan.live(con, pid, ended=True)
        x = next((r for r in buy.stock(con, pid) if r["id"] == as_id(f.get("po_line_id"), "Material")), None)
        if not x:
            raise Problem("That material is not at this site.")
        q = num(f.get("qty") or "", "Quantity", places=3)
        if not 0 < q <= x["left"]:
            raise Problem(f"Only {x['left']:f} {x['unit']} is at site.")
        if q > buy.billed_of(con, x["id"]):
            raise Problem("The vendor's bill for this material is not booked yet. Transfer it after that, so that its cost is known.")
        con.execute("INSERT INTO stock_moves (project_id, po_line_id, kind, qty, day, note, user_id, created_at) VALUES (?,?,'Moved',?,?,?,?,?)", (pid, x["id"], f"{q:f}", d, "To the store", user["id"], now()))
        pl = con.execute("SELECT * FROM po_lines WHERE id = ?", (x["id"],)).fetchone()
        lot = {"descr": x["descr"], "unit": x["unit"], "line": x["line"], "cost": x["rate"]}
        _lot(con, user, 1, lot, q, to_dec(x["rate"]), d, "surplus", x["id"])
        v = paise(q * to_dec(x["rate"]))
        books.post(con, user, "store", x["id"], d, f"Surplus to the store: {x['descr'][:120]}", [books.ln(STOCK, x["line"], v), books.ln(pl["account"], x["line"], -v, pid)])
        log(con, user, "project", pid, "Surplus to the store", f"{q:f} {x['unit']}, {x['descr'][:100]}")


# ------------------------------------------------------------------ what is where
def board(con, store):
    """What one store holds: [{item, descr, unit, line, left, value, oldest}]"""
    out = {}
    for x in left(con, store):
        r = out.setdefault(x["item"], {"item": x["item"], "descr": x["descr"], "unit": x["unit"], "line": x["line"], "left": D0, "value": D0, "oldest": x["day"]})
        r["left"] += x["left"]
        r["value"] += x["left"] * to_dec(x["cost"])
    return [{**r, "value": paise(r["value"])} for r in sorted(out.values(), key=lambda r: r["descr"].lower()) if r["left"]]


def gap(con, upto):
    """{service line: paise} by which the accounts differ from the value of the stores on a day: bills above or below the rate of their PO. Goods received with no bill are counted as billed."""
    want = {}
    for s in con.execute("SELECT id FROM stores WHERE project_id IS NULL"):
        for x in left(con, s["id"], upto=upto):
            want[x["line"]] = want.get(x["line"], D0) + x["left"] * to_dec(x["cost"])
    have = dict(con.execute("SELECT l.line, SUM(l.amount) FROM entry_lines l JOIN entries e ON e.id = l.entry_id WHERE l.account = ? AND e.dated <= ? GROUP BY l.line", (STOCK, upto)).fetchall())
    wait = {}
    for r in buy.received_not_billed(con, upto):
        if r["account"] == STOCK:
            wait[r["line"]] = wait.get(r["line"], 0) + r["amount"]
    out = {k: paise(want.get(k, D0)) - have.get(k, 0) - wait.get(k, 0) for k in {*want, *have, *wait}}
    return {k: v for k, v in out.items() if abs(v) >= 100}


def level(con, user, f):
    """Posts the difference between the stores and the accounts to Stock Adjustment."""
    d = _day(f)
    with tx(con):
        g = gap(con, d)
        if not g:
            raise Problem("The accounts agree with the stores.")
        books.post(con, user, "store", None, d, f"Stock valuation on {show_date(d)}", [x for k, v in g.items() for x in (books.ln(STOCK, k, v), books.ln(ADJUST, k, -v))])


def to_site(con, pid):
    """{order line: quantity that came to the site from a store, less what went back}"""
    out = {}
    s = con.execute("SELECT id FROM stores WHERE project_id = ?", (pid,)).fetchone()
    if s:
        for r in con.execute("SELECT l.order_line_id k, l.qty, (SELECT SUM(CAST(u.qty AS REAL)) FROM lot_uses u WHERE u.lot_id = l.id AND u.kind = 'Transfer') back FROM lots l WHERE l.store_id = ? AND l.order_line_id IS NOT NULL", (s["id"],)):
            out[r["k"]] = out.get(r["k"], D0) + to_dec(r["qty"]) - to_dec(str(r["back"] or 0))
    return out


def rename(con, user, sid, f):
    with tx(con):
        name = text(f.get("name"), "Name", 80, need=True)
        if con.execute("SELECT 1 FROM stores WHERE name = ? AND id <> ?", (name, sid or 0)).fetchone():
            raise Problem("There is a store with this name.")
        if sid:
            con.execute("UPDATE stores SET name = ?, active = ? WHERE id = ?", (name, int(f.get("active") == "yes"), sid))
        else:
            con.execute("INSERT INTO stores (name, kind, state_code) VALUES (?, 'Central', ?)", (name, text(f.get("state_code"), "State", 2) or "36"))
