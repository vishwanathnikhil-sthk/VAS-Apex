"""The three types of project, and how the two that start without a sales order are created, changed and linked to one.

  Internal   the Company's own work. No customer, no billing. Its cost goes to one account head.
  Order      against a sales order. Created when the order is saved (bridge.py).
  Awaited    started before the customer's order. It is planned and costed, and becomes Order when its sales order is linked.
"""
import uuid
from decimal import Decimal

from . import db, plan
from .db import log, now, tx
from .rules.calc import to_dec
from .rules.pricing import LINES, inr
from .sales import Problem, as_id, choice, day, number, one, same_rev, show_date, staff, text

TYPES = {"Internal": "Internal", "Order": "Against Sales Order", "Awaited": "Sales Order Awaited"}
MANAGERS = {"Project Manager", "Owner", "Admin"}
CO = "hq"
MOST = Decimal(10) ** 10                                          # rupees
USES = {"po": ("Internal", "Awaited"), "vbill": ("Internal", "Awaited"), "receipt": ("Awaited",), "so": ("Awaited",)}
# tables with a project's own records. An order's project that has any of these is in use
IN_USE = ("changes", "site_days", "measures", "snags", "needs", "pos", "stock_moves", "vbills", "invoices", "moneys", "entry_lines")


def paise(v):
    return int((to_dec(v) * 100).to_integral_value(rounding="ROUND_HALF_UP"))


def own_company(con):
    """Internal work is the Company's own, so its record stands where the customer's would. It is inactive, so no list offers it."""
    r = con.execute("SELECT id FROM customers WHERE ext = 'own'").fetchone()
    if r:
        return r["id"]
    co = db.get_setting(con, "company")
    return con.execute("INSERT INTO customers (name, state_code, active, ext, created_at) VALUES (?,?,0,'own',?)", (co["name"], co["gstin"][:2] or "36", now())).lastrowid


def heads(con):
    """Account heads an internal project can be booked to: expenses, and the Company's own assets."""
    return con.execute("SELECT code, name, grp, split FROM accounts WHERE active = 1 AND ((type = 'Expense' AND grp <> 'Tax') OR (code BETWEEN 2001 AND 2071 AND code NOT IN (2051, 2062))) ORDER BY code").fetchall()


def _typed(con, f, kind, start):
    """What is entered for a project without an order, checked."""
    v = {"title": text(f.get("title"), "Project name", 160, need=True), "site": text(f.get("site"), "Site or location", 300),
         "handover": day(f.get("handover"), "Target completion date" if kind == "Internal" else "Planned handover", not_before=start),
         "budget": paise(number(f.get("budget"), "Budget", high=MOST, places=2))}
    if kind == "Internal":
        v["lines"] = choice(f.get("line") or CO, {CO, *LINES}, "Service line")
        code = as_id(f.get("account"), "Account head")
        a = next((r for r in heads(con) if r["code"] == code), None)
        if not a:
            raise Problem("Account head: choose one from the list.")
        if a["split"] == "line" and v["lines"] == CO:
            raise Problem(f"{a['name']} is kept by service line. Select the service line, or another account head.")
        v |= {"account": code, "value": 0, "order_by": ""}
    else:
        got = f.getlist("lines") if hasattr(f, "getlist") else f.get("lines") or []
        v["lines"] = ",".join(k for k in LINES if k in got)
        if not v["lines"]:
            raise Problem("Select at least one service line.")
        v |= {"account": None, "value": paise(number(f.get("value"), "Estimated order value", high=MOST, places=2)), "order_by": day(f.get("order_by"), "Sales order expected by", need=False)}
    return v


def create(con, user, f):
    """A new project of the type Internal or Sales Order Awaited, with its first plan."""
    kind = choice(f.get("kind"), ("Internal", "Awaited"), "Project type")
    start = day(f.get("start"), "Start date")
    mgr = staff(con, f.get("manager_id"), "Project manager", MANAGERS)
    with tx(con):
        v = _typed(con, f, kind, start)
        cid = own_company(con) if kind == "Internal" else as_id(f.get("customer_id"), "Customer")
        if kind == "Awaited" and not con.execute("SELECT 1 FROM customers WHERE id = ? AND active = 1", (cid,)).fetchone():
            raise Problem("Customer: choose one from the list.")
        ref = f"{kind.lower()}:{uuid.uuid4().hex}"
        no = db.next_number(con, "project", db.today())
        while con.execute("SELECT 1 FROM projects WHERE number = ?", (no,)).fetchone():
            no = db.next_number(con, "project", db.today())
        # the older quotation record every project points to. It was never sent, so it counts nowhere
        qid = con.execute("INSERT INTO quotes (number, version, customer_id, customer, title, dated, valid_until, status, owner_id, status_at, created_at, ext) VALUES (?,1,?,'{}',?,?,?,'Cancelled',?,?,?,?)",
                          (f"{no} ({ref[-12:]})", cid, v["title"], start, start, mgr["id"], now(), now(), ref)).lastrowid
        v |= {"number": no, "quote_id": qid, "customer_id": cid, "po_number": "", "po_date": start, "manager_id": mgr["id"], "status": "Live", "pay_days": 30, "created_at": now(), "ext": ref, "ref": ref, "kind": kind,
              "est_value": v["value"], "est_budget": v["budget"]}
        pid = con.execute(f"INSERT INTO projects ({', '.join(v)}) VALUES ({','.join('?' * len(v))})", tuple(v.values())).lastrowid  # noqa: S608 - fixed column names
        log(con, user, "project", pid, "Started", TYPES[kind])
        plan.make_plan(con, user, one(con, "projects", pid, "project"))
    return pid


def save(con, user, pid, f):
    """Changes to a project that has no sales order yet. What an order fixes is changed on the order."""
    mgr = staff(con, f.get("manager_id"), "Project manager", MANAGERS)
    with tx(con):
        p = one(con, "projects", pid, "project")
        same_rev(p, f.get("rev"), "project")
        if p["kind"] == "Order":
            raise Problem("Change this project on its sales order.")
        if p["status"] != "Live":
            raise Problem("Reopen the project before changing it.")
        v = _typed(con, f, p["kind"], p["po_date"]) | {"manager_id": mgr["id"]}
        reason = text(f.get("reason"), "Reason for the new date", 300, need=v["handover"] != p["handover"])
        v |= {"est_value": v["value"], "est_budget": v["budget"]}
        names = {"title": "name", "site": "site", "budget": "budget", "value": "estimated order value", "lines": "service lines", "account": "account head", "order_by": "expected date of the sales order", "manager_id": "manager"}
        bits = ["Changed: " + ", ".join(n for k, n in names.items() if v[k] != p[k])] if any(v[k] != p[k] for k in names) else []
        if v["handover"] != p["handover"]:
            bits.insert(0, f"{'Target completion' if p['kind'] == 'Internal' else 'Planned handover'} {show_date(p['handover'])} to {show_date(v['handover'])}: {reason}")
        con.execute(f"UPDATE projects SET {', '.join(k + ' = ?' for k in v)}, rev = rev + 1 WHERE id = ?", (*v.values(), pid))  # noqa: S608 - fixed column names
        log(con, user, "project", pid, "Changed", "; ".join(bits))


# ------------------------------------------------------------------ documents made for a project without an order
def of_ref(con, ref):
    return con.execute("SELECT * FROM projects WHERE ref = ?", (ref,)).fetchone() if ref else None


def offered(con):
    """Active projects without an order, for the lists on a vendor PO, a vendor bill, a receipt and a sales order."""
    out = []
    for p in con.execute("SELECT p.*, c.name cname, c.gstin, c.address, c.contact, c.phone, c.email, c.state_code FROM projects p JOIN customers c ON c.id = p.customer_id WHERE p.kind IN ('Internal', 'Awaited') AND p.status = 'Live' ORDER BY p.title, p.id"):
        lines = [k for k in p["lines"].split(",") if k in LINES]
        out.append({"ref": p["ref"], "number": p["number"], "title": p["title"], "kind": p["kind"], "type": TYPES[p["kind"]], "site": p["site"], "sline": lines[0] if lines else "", "account": p["account"] or "", "handover": p["handover"],
                    "uses": [k for k, v in USES.items() if p["kind"] in v],
                    "customer": {k: p[n] for k, n in (("name", "cname"), ("gstin", "gstin"), ("address", "address"), ("contact", "contact"), ("phone", "phone"), ("email", "email"), ("state_code", "state_code"))} if p["kind"] == "Awaited" else None})
    return out


SAVES = {"save_order": ("so", 0), "save_vendor_doc": ("po", 1), "save_vendor_bill": ("vbill", 0), "save_bill": ("receipt", 1)}
FOLDER = {"so": "orders", "po": "purchase", "vbill": "vendor_bills", "receipt": "payments"}


def refuse(con, store, party, name, args):
    """Words for a document whose project does not fit, asked before it is saved. party(con, customer) finds the customer's record."""
    if name not in SAVES:
        return ""
    use, at = SAVES[name]
    d = args[at] if len(args) > at else None
    if not isinstance(d, dict) or (name == "save_vendor_doc" and args[0] != "vendor_po") or (name == "save_bill" and args[0] != "receipt"):
        return ""
    ref, was = str(d.get("project_ref") or ""), store.get_doc(FOLDER[use], d["id"]) if d.get("id") else None
    old = str((was or {}).get("project_ref") or "")
    if was and ref != old and (use == "so" or (was.get("status") or "Draft") not in ("Draft", "Received")):
        return "Its project cannot be changed after the document is issued." if use != "so" else "The project of a sales order is selected when the order is first saved. Open the project and select Link Sales Order."
    if not ref or ref == old or (use == "vbill" and d.get("po_id")):
        return ""
    p = of_ref(con, ref)
    if not p:
        return "That project was not found. Select it again."
    if p["kind"] == "Order" and p["ext"] == d.get("so_id"):
        return ""                                                 # its order was linked while this document was open
    if use != "so" and d.get("so_id"):
        return "Select either a sales order or a project, not both."
    if p["status"] != "Live":
        return f"Project {p['number']} is not active."
    if p["kind"] == "Order":
        return f"Project {p['number']} now has sales order {p['so_no']}. Select that sales order."
    if p["kind"] not in USES[use]:
        return f"Project {p['number']} is an internal project, so it has no customer or sales order."
    if use in ("so", "receipt") and party(con, d.get("customer")) != p["customer_id"]:
        return f"Project {p['number']} is for another customer."
    return ""


# ------------------------------------------------------------------ the sales order arrives
def link_order(con, user, p, ext, d, value):
    """The project started earlier takes its sales order. Call inside tx(), before the order's details are copied to it."""
    con.execute("UPDATE projects SET ext = ?, kind = 'Order', order_by = '', rev = rev + 1 WHERE id = ?", (ext, p["id"]))
    con.execute("UPDATE quotes SET status = 'Won', status_at = ? WHERE id = ?", (now(), p["quote_id"]))
    due = d.get("delivery_date") or ""
    if due and due != p["handover"] and due >= (d.get("date") or due):
        con.execute("UPDATE projects SET handover = ? WHERE id = ?", (due, p["id"]))
        log(con, user, "project", p["id"], "Changed", f"Handover {show_date(p['handover'])} to {show_date(due)}, from the sales order")
    log(con, user, "project", p["id"], "Sales order linked", f"{d['doc_no']}, value {inr(value)}" + (f" against the estimate of {inr(p['est_value'])}" if p["est_value"] else ""))


def stamp(store, ref, ext, no):
    """Documents made while the order was awaited now name the order too, so its cost sheet, billing and purchase lists include them."""
    mine = set()
    for f in ("purchase", "vendor_bills", "payments", "grns"):
        for x in store.load_docs(f, None)[0]:
            if x.get("project_ref") == ref or (f in ("vendor_bills", "grns") and x.get("po_id") in mine):
                if f == "purchase":
                    mine.add(x["id"])
                if not x.get("so_id"):
                    store.touch_doc(f, x["id"], so_id=ext, so_no=no)


def linkable(con, store, p):
    """Sales orders of this customer that are not finished, for the list on the project."""
    out = []
    for r in con.execute("SELECT * FROM projects WHERE customer_id = ? AND kind = 'Order' AND status = 'Live' AND ref = '' AND ext <> '' AND ext NOT LIKE '%:%' ORDER BY id DESC", (p["customer_id"],)):
        o = store.get_doc("orders", r["ext"])
        if o:
            out.append((r["ext"], f"{o.get('doc_no') or ''}, {r['title']}"[:120]))
    return out


def used(con, pid):
    """Whether anything was recorded on a project since its order created it."""
    return any(con.execute(f"SELECT 1 FROM {t} WHERE project_id = ? LIMIT 1", (pid,)).fetchone() for t in IN_USE) \
        or con.execute("SELECT 1 FROM tasks WHERE project_id = ? AND (status <> 'Not Started' OR done_pct > 0) LIMIT 1", (pid,)).fetchone() is not None  # noqa: S608 - fixed table names


def take_over(con, user, pid, ext, rev):
    """An order that was saved without selecting this project has its own, empty project. That one is cancelled, and its ordered items move here."""
    with tx(con):
        p, a = one(con, "projects", pid, "project"), con.execute("SELECT * FROM projects WHERE ext = ?", (ext or "-",)).fetchone()
        same_rev(p, rev, "project")
        if p["kind"] != "Awaited" or p["status"] != "Live":
            raise Problem("Only an active project with its sales order awaited can be linked.")
        if not a or a["kind"] != "Order" or a["ref"] or a["status"] != "Live" or a["customer_id"] != p["customer_id"]:
            raise Problem("Sales order: choose one from the list.")
        if used(con, a["id"]):
            raise Problem(f"Sales order {a['so_no'] or a['number']} already has work or transactions on its own project, so it cannot be linked here.")
        con.execute("UPDATE order_lines SET project_id = ? WHERE project_id = ?", (pid, a["id"]))
        con.execute("UPDATE projects SET ext = ?, status = 'Cancelled', value = 0, budget = 0, extra_value = 0, extra_budget = 0, rev = rev + 1 WHERE id = ?", (f"merged:{a['id']}", a["id"]))
        log(con, user, "project", a["id"], "Cancelled", f"Its sales order is linked to project {p['number']}")
