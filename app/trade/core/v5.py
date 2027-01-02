"""Apex v5.0 "Apex Desk": one desk per kind of work. Pure functions; main.desk_home gathers the data.

A desk is the person's home: what is theirs to do today (sorted by money at risk), three score rings, what falls due
in the next seven days, and one thing worth a look. Desks: Sales, Projects, Purchase, Stores, Accounts, Management. Which desks a
person sees follows their roles (C4 E5: users see only their work); the default follows their main role.
"""
from datetime import date, timedelta

DESKS = [("sales", "Sales"), ("design", "Design"), ("projects", "Projects"), ("purchase", "Purchase"), ("stores", "Stores"), ("accounts", "Accounts"), ("management", "Management")]
DESK_LABEL = dict(DESKS)
ROLE_DESK = {"admin": "management", "approver": "management", "accounts": "accounts", "purchase": "purchase",
             "sales": "sales", "viewer": "management", "manager": "projects", "site": "projects", "design": "design"}
TONE_RANK = {"red": 0, "amber": 1, "blue": 2}


from core.num import D     # noqa: E402,F401  (one copy for every module)


def desks_for(can, has, roles=()):
    """can(area, level) and has(func) for the signed-in person -> the desks they may open: a desk for each kind of
    work they prepare or issue; someone who only reads gets the desks they can read"""
    def pick(lv):
        out = []
        if can("quote", lv) or can("so", lv):
            out.append("sales")
        if can("vq", lv) or can("po", lv):
            out.append("purchase")
        if can("po", lv):
            out.append("stores")
        if can("invoice", lv if lv == "V" else "I") or can("receipt", lv if lv == "V" else "I") or can("vbill", lv):
            out.append("accounts")
        return out
    if list(roles) == ["design"]:
        return ["design"]
    runs = [r for r in roles if r in ("manager", "site")]            # their day is their projects, so that desk comes first
    out = (["projects"] if runs else []) + pick("E")
    if runs == list(roles) and "sales" in out:                       # a Project Manager enters orders, and has nothing to follow up in Sales
        out.remove("sales")
    if has("all_reports") or has("system") or any(has(f) for f in ("approve_quote", "approve_so", "approve_po", "approve_pay")):
        out.append("management")
        if has("system") and "projects" not in out:
            out.insert(1, "projects")
    return out or pick("V") or ["sales"]


def default_desk(roles, allowed):
    for r in roles or []:
        d = ROLE_DESK.get(r)
        if d in allowed:
            return d
    return allowed[0]


def task(tone, title, sub="", amount="", go="", open_=None, action="Open", desks=(), key="", late=False):
    """late: a date has passed. The tone says how much it matters, which is something else."""
    return {"late": bool(late), "tone": tone, "title": title, "sub": sub, "amount": str(amount or ""), "go": go, "open": open_ or None,
            "action": action, "desks": list(desks), "key": key or title}


# the page a document's task belongs to (the counts on the home network)
PAGE_OF = {"quote": "register", "order": "orders", "sales_order": "orders", "vendor_quote": "vqs", "vendor_po": "pos", "vendor_bill": "vbills",
           "vendor_payment": "vpays", "delivery_challan": "dcs", "mir": "mirs", "goods_receipt": "grns", "vendor_debit_note": "dns", "letter": "letters",
           "proforma": "bills:proforma", "invoice": "bills:invoice", "ra_bill": "bills:ra_bill", "credit_note": "bills:credit_note",
           "receipt": "bills:receipt", "lead": "leads"}


def where_waiting(tasks):
    """[{page, n, late}] - how many of the tasks wait on each page, late ones first (all tasks, not only the first 30)"""
    out = {}
    for t in tasks:
        page = "approvals" if t["title"].startswith("Approve ") else t.get("go") or PAGE_OF.get((t.get("open") or {}).get("kind") or "", "")
        if not page:
            continue
        r = out.setdefault(page, {"page": page, "n": 0, "late": 0})
        r["n"] += 1
        r["late"] += t["late"]
    return sorted(out.values(), key=lambda r: (-r["late"], -r["n"]))


def sort_tasks(tasks):
    """The most urgent first. Of several about one matter, the most urgent stays."""
    out = {}
    for t in sorted(tasks, key=lambda t: (TONE_RANK.get(t["tone"], 3), -D(t["amount"]))):
        out.setdefault(t["key"], t)
    return list(out.values())


def ring(label, pct, sub, tone, value_text=None):
    p = max(0.0, min(1.0, float(pct))) if pct is not None else None
    return {"label": label, "pct": p, "value": value_text if value_text is not None else ("—" if p is None else f"{round(p * 100)}%"),
            "sub": sub, "tone": tone}


def tone_for(p, good=.85, ok=.6):
    if p is None:
        return "blue"
    return "green" if p >= good else "amber" if p >= ok else "red"


def week_item(day, title, sub="", tone="blue", go="", open_=None, desks=()):
    return {"date": day, "title": title, "sub": sub, "tone": tone, "go": go, "open": open_ or None, "desks": list(desks)}


def gst_dates(today):
    """the monthly GST return dates in the next seven days (GSTR-1 by the 11th, GSTR-3B by the 20th)"""
    out = []
    for k in range(8):
        d = today + timedelta(days=k)
        prev = (d.replace(day=1) - timedelta(days=1)).strftime("%B")
        if d.day == 11:
            out.append(week_item(d.isoformat(), f"GSTR-1 for {prev} due", "File, then close the books for the month", "amber",
                                 go="apex:/accounts/close", desks=("accounts",)))
        if d.day == 20:
            out.append(week_item(d.isoformat(), f"GSTR-3B for {prev} due", "Tax payment and return", "amber", desks=("accounts",)))
    return out


def in_week(iso, today):
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return False
    return today <= d <= today + timedelta(days=7)


def money_short(v):
    v = D(v)
    if v < 0:
        return "-" + money_short(-v)
    if v >= 10000000:
        return f"₹{v / 10000000:.2f} Cr"
    if v >= 100000:
        return f"₹{v / 100000:.1f} L"
    return f"₹{v:,.0f}"
