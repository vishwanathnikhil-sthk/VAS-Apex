"""The sidebar: twelve modules in the order of a job, and the pages in each (X1). The one place where a page is put on the menu; the window reads the same list (script below).

A page: (name, address, right, addresses it covers, other words that find it). An address that begins with page: is a page of the modules that came from Compass."""
import functools
import json
import re

from .access import can

GROUPS = [("Daily Work", ("tasks",)), ("Win", ("sales", "pricing")), ("Deliver", ("projects", "purchase", "subcon")), ("Money", ("billing", "accounts")), ("Support", ("insights", "master", "office", "settings"))]


def _over(k):
    return ("Overview", f"/overview/{k}", "home", (f"overview/{k}",), "")


MODULES = [
    ("tasks", "Tasks", [("", [
        _over("tasks"), ("My Tasks", "/workspace", "home", ("workspace",), "my work | my workspace | to do | snags | reminders"), ("Follow-Ups", "/follow-ups", "home", ("follow-ups",), "calls | reminders"), ("Approvals", "/approvals", "home", ("approvals",), "pending decisions"),
        ("Assigned By Me", "/workspace?view=assigned", "home", ("workspace/assigned",), "delegate"), ("Team", "/team", "team.view", ("team",), "team tasks | productivity | board | calendar"), ("Recurring", "/workspace/recurring", "home", ("workspace/recurring",), "repeat"), ("Templates", "/workspace/templates", "home", ("workspace/templates",), "")])]),
    ("sales", "Sales", [("", [
        _over("sales"), ("Leads", "page:leads", "opps.view", (), ""), ("Opportunities", "/opportunities", "opps.view", ("opportunities", "enquiries"), "pipeline | deals"), ("Quotations", "page:register", "quotes.view", ("quotes",), ""), ("Sales Orders", "page:orders", "quotes.view", (), ""), ("Tenders", "page:tenders", "quotes.view", (), ""),
        ("Customer Follow-Ups", "page:followups", "quotes.view", (), ""), ("Customer History", "page:cust360", "customers.view", (), "")])]),
    ("pricing", "Design And Pricing", [("", [
        _over("pricing"), ("Designs", "/designs", "design.view", ("designs", "deliverables"), "layouts | SLD | drawings"), ("Final BOQs", "/boqs", "design.view", ("boqs",), "bill of quantities"), ("Pricing", "/pricing", "margin.view", ("pricing",), "price lock | margin call")])]),
    ("projects", "Projects", [("", [
        _over("projects"), ("All Projects", "/projects", "projects.view", ("projects", "tasks", "extra"), "jobs | sites"), ("Line Status", "/lines", "plan.view", ("lines",), "delivered | installed | tested | commissioned"), ("Attendance", "/attendance", "plan.view", ("attendance", "workers"), "people | manpower | day rates"),
        ("Site Expenses", "/expenses", "expense.view", ("expenses",), "claims | reimbursement | travel | petty cash"), ("Site Reports And Snags", "/snags", "plan.view", ("snags",), "daily report | defects"), ("Timeline", "/timeline", "plan.view", ("timeline",), "gantt | schedule"), ("Project Cost Sheets", "page:projects", "cost.view", (), "")])]),
    ("purchase", "Purchase And Material", [
        ("", [_over("purchase")]),
        ("Purchase", [("Purchase Requests", "/requests", "request.view", ("requests",), "indent | requisition"), ("RFQs And Quotes", "/rfqs", "rfq.view", ("rfqs",), "vendor quotations | comparison"), ("Vendor POs", "page:pos", "buy.view", (), ""), ("Delivery Tracking", "/deliveries", "orders.view", ("deliveries",), "expediting | promised dates"),
                      ("Older Vendor Quotations", "page:vqs", "buy.edit", (), "")]),
        ("Material", [("Material Requests", "/requests?k=Material", "request.view", ("requests/material",), "site indent"), ("Goods Receipts", "page:grns", "buy.view", (), "GRN | receive"), ("Receive Material", "/orders", "orders.view", ("orders",), "goods receipts | GRN | delivery"), ("Stores And Transfers", "/stores", "stores.view", ("stores",), "stock | inventory | central store"),
                      ("Delivery Challans", "page:dcs", "quotes.view", (), ""), ("Inspection Requests", "page:mirs", "quotes.view", (), ""), ("Serial Numbers", "page:serials", "buy.view", (), "")])]),
    ("subcon", "Subcontracting", [("", [
        _over("subcon"), ("Subcontractors", "/subcontractors", "buy.view", ("subcontractors",), "labour | retention"), ("Work Orders", "/work-orders", "buy.view", ("work-orders",), ""), ("Work Measurement", "/measurements", "orders.view", ("measurements",), "measurement book"),
        ("Subcontractor Bills", "/subcontracting/bills", "buy.view", ("subcontracting/bills",), "RA bills of subcontractors | certify"), ("Subcontractor Site Expenses", "/subcontracting/recoveries", "recover.edit", ("subcontracting/recoveries",), "recovery | recoveries | wastage")])]),
    ("billing", "Billing And Collections", [("", [
        _over("billing"), ("Ready To Bill", "/ready", "ready.view", ("ready",), "payment stages | unbilled"), ("Proforma Invoices", "page:bills:proforma", "bills.view", (), ""), ("Tax Invoices", "page:bills:invoice", "bills.view", ("invoices",), ""), ("RA Bills", "page:bills:ra_bill", "bills.view", (), ""), ("Credit Notes", "page:bills:credit_note", "bills.view", (), ""),
        ("Receipts", "page:bills:receipt", "bills.view", (), ""), ("Collection Follow-Ups", "/collections", "bills.view", ("collections",), "overdue | promised payments"), ("Receivables", "page:#rep:receivables", "bills.view", (), ""), ("Bills Pending Issue", "page:#rep:tally", "bills.view", (), "")])]),
    ("accounts", "Accounts", [
        ("", [_over("accounts")]),
        ("Payables", [("Vendor Bills", "page:vbills", "buy.view", ("vendor-bills",), ""), ("Debit Notes", "page:dns", "buy.view", (), ""), ("Payments", "page:vpays", "buy.view", (), ""), ("Payables Ageing", "page:#rep:payables", "buy.view", (), ""), ("Ageing Analysis", "/accounts/ages", "books.view", ("accounts/ages",), "ageing | receivable | payable | MSME dates"), ("Site Cash Advances", "/site-cash", "expense.view", ("site-cash",), "imprest"),
                      ("Payments Register", "/payments", "books.view", ("payments", "money"), "other payments | rent | salary | tax"), ("Receipts Register", "/receipts", "books.view", ("receipts",), "capital | loan | interest")]),
        ("Books", [("Profit And Loss", "/accounts", "books.view", ("accounts",), "results | P&L"), ("Profit By Project", "/accounts/projects", "books.view", ("accounts/projects",), "project P&L | segment"), ("Balance Sheet", "/accounts/sheet", "books.view", ("accounts/sheet",), ""), ("Trial Balance", "/accounts/trial", "books.view", ("accounts/trial", "accounts/ledger"), "ledger"),
                   ("Day Book", "/accounts/entries", "books.view", ("accounts/entries", "accounts/journal"), "entries | journal | voucher"), ("Bank Reconciliation", "/accounts/bank", "books.view", ("accounts/bank",), "BRS | bank book"), ("GST And TDS", "/accounts/gst", "books.view", ("accounts/gst",), "GSTR-3B"),
                   ("Cash Flow Forecast", "/cash", "books.view", ("cash",), "cash flow"), ("Copy To Tally", "/tally", "books.view", ("tally",), "export | CA"), ("Month-End Closing", "/accounts/close", "books.view", ("accounts/close",), "month close | lock")])]),
    ("insights", "Insights", [
        ("", [_over("insights"), ("Process KPIs", "/kpis", "kpis.view", ("kpis",), "APQC | measures | targets"), ("Exceptions", "/exceptions", "kpis.view", ("exceptions",), "skipped steps | overrides"), ("Monthly Review", "/review", "kpis.view", ("review",), "improvement actions")]),
        ("Reports", [("Business Overview", "page:dashboard", "money.view", (), ""), ("Analytics", "page:analytics", "money.view", (), ""), ("Order Book", "page:#rep:order_book", "money.view", (), ""), ("Order Line Status", "page:#rep:order_lines", "money.view", (), ""), ("Sales And Purchase Margin", "page:#rep:order_margin", "cost.view", (), ""), ("Order Profit", "page:#rep:order_profit", "cost.view", (), ""),
                     ("Sales By Person", "page:#rep:sales_people", "money.view", (), ""), ("Vendor PO Report", "page:#rep:purchase_register", "buy.view", (), ""), ("Vendor Payments", "page:#rep:vendor_payments", "buy.view", (), ""), ("GST Sales Register", "page:#rep:sales_register", "bills.view", (), ""), ("HSN And SAC Summary", "page:#rep:hsn_summary", "bills.view", (), ""),
                     ("Retention And Advance Ledger", "page:#rep:retention", "bills.view", (), ""), ("Receipts And TDS", "page:#rep:payments", "bills.view", (), ""), ("Open Exceptions", "page:#rep:exceptions", "money.view", (), ""), ("Exceptions Of The Month", "page:#rep:exceptions_month", "money.view", (), ""), ("Documents Without A Party", "page:#rep:unlinked", "money.view", (), "")])]),
    ("master", "Master Data", [("", [
        _over("master"), ("Customers", "page:masters:customer", "customers.view", ("customers",), ""), ("Vendors And Subcontractors", "page:masters:vendor", "buy.view", ("vendors",), ""), ("Vendor Checks", "/vendor-checks", "vendors.edit", ("vendor-checks",), "new vendor | bank details"), ("Vendor Tax Details", "/accounts/vendors", "books.view", ("accounts/vendors",), "MSME | Udyam | reverse charge | RCM | TDS rate"),
        ("Products", "page:masters:product", "items.view", ("items",), ""), ("Packages", "/packages", "design.view", ("packages",), "false ceiling | CCTV | networking"), ("HSN And SAC", "page:hsn:search", "items.view", (), ""), ("HSN Rules", "page:hsn:master", "items.view", (), ""), ("Chart Of Accounts", "/accounts/chart", "books.view", ("accounts/chart",), "ledger list")])]),
    ("office", "Office", [("", [_over("office"), ("Letters", "page:letters", "home", (), ""), ("Letterhead", "page:letterhead", "home", (), "")])]),
    ("settings", "Settings", [("", [
        _over("settings"), ("Company", "page:settings:company", "settings.edit", (), ""), ("Document Numbering", "page:settings:series", "settings.edit", (), ""), ("Document Defaults", "page:settings:defaults", "settings.edit", (), ""), ("Terms Templates", "page:settings:terms", "settings.edit", (), ""), ("Rules And Limits", "page:settings:rules", "settings.edit", (), ""),
        ("Limits And Holidays", "/settings", "settings.edit", ("settings",), "holidays | approval limits | wastage"), ("Process Owners And Clocks", "/process-owners", "process.edit", ("process-owners",), "time limits | targets"), ("Users", "/users", "users.edit", ("users",), "people | roles | passwords"), ("PCs", "/pcs", "pcs.edit", ("pcs",), "OneDrive | join | computers"), ("Modules", "page:settings:modules", "settings.edit", (), ""),
        ("Controls And Audit", "page:settings:controls", "settings.edit", (), ""), ("Backups And Error Log", "/system", "system.view", ("system",), "restore")])]),
]
_BILLS = ["/ready", "page:bills:proforma", "page:bills:invoice", "page:bills:ra_bill", "page:bills:receipt", "/collections", "page:#rep:receivables"]
_OWNER = ["/workspace", "/approvals", "page:leads", "/opportunities", "page:register", "page:orders", "/boqs", "/pricing", "/projects", "/lines", "/expenses", "/requests", "page:pos", "/stores", "/subcontracting/bills",
          "/ready", "page:bills:invoice", "page:bills:receipt", "/collections", "page:vbills", "/accounts", "/accounts/projects", "/kpis", "/review", "page:masters:customer", "page:masters:vendor", "page:letters"]
DAILY = {  # the pages each role uses day to day. The Overview of a module shows with them; Show All Pages adds the rest, and the search finds every page
    "Owner": _OWNER,
    "Admin": [*_OWNER, "/users", "/pcs", "/system", "page:settings:modules"],
    "Sales": ["/workspace", "/follow-ups", "/approvals", "page:leads", "/opportunities", "page:register", "page:orders", "/designs", "/boqs", "/pricing", "/rfqs", "/projects", "page:bills:proforma", "/collections", "page:masters:customer", "page:masters:product", "page:letters"],
    "Design Engineer": ["/workspace", "/workspace?view=assigned", "/opportunities", "/designs", "/boqs", "/projects", "/packages"],
    "Project Manager": ["/workspace", "/approvals", "/team", "/designs", "/boqs", "/projects", "/lines", "/attendance", "/expenses", "/snags", "/timeline", "/requests", "/rfqs", "page:pos", "/deliveries", "/requests?k=Material", "page:grns", "/stores", "page:mirs", "/subcontractors", "/work-orders", "/measurements", "/subcontracting/bills", "/subcontracting/recoveries", "/ready", "page:masters:vendor"],
    "Site Engineer": ["/workspace", "/projects", "/lines", "/attendance", "/expenses", "/snags", "/requests?k=Material", "/orders", "/deliveries", "/stores", "/measurements", "/site-cash"],
    "Accountant": ["/workspace", "/approvals", *_BILLS, "page:bills:credit_note", "page:vbills", "page:dns", "page:vpays", "page:#rep:payables", "/site-cash", "/expenses", "/subcontracting/bills", "/subcontracting/recoveries", "/accounts", "/accounts/projects", "/accounts/sheet", "/accounts/entries", "/accounts/bank", "/accounts/gst", "/cash", "/tally", "/accounts/close", "/vendor-checks",
                   "page:masters:vendor", "page:masters:customer"],
}


@functools.lru_cache(maxsize=2048)
def where(path, key=None):
    """(module key, group name, page name) that an address belongs to. The longer match wins, so a ledger is under Trial Balance."""
    path, best = (key or path).split("?")[0].strip("/"), (None, None, None, -1)
    for k, _name, subs in MODULES:
        for sub, pages in subs:
            for p in pages:
                for c in p[3]:
                    if (path == c or path.startswith(c + "/")) and len(c) > best[3]:
                        best = (k, sub, p[0], len(c))
    return best[:3]


def address(p):
    """Where a page opens from a page of Apex's own."""
    return "/app/#go=" + p[1].replace("#", "%23") if p[1].startswith("page:") else p[1]


def _shows(user, p):
    """Who works with Vendor POs has that page, so Receive Material is for the others, at the site."""
    return can(user, p[2]) and not (p[1] == "/orders" and can(user, "buy.view"))


def tree(user, path, key=None):
    """Only what this person may open, with the place they are in marked."""
    at, out = where(path, key), []
    for k, name, subs in MODULES:
        shown = []
        for sub, pages in subs:
            pages = [{"name": p[0], "url": address(p), "on": at == (k, sub, p[0])} for p in pages if _shows(user, p)]
            if pages:
                shown.append({"name": sub or name, "pages": pages, "on": at[:2] == (k, sub)})
        if shown and not (len(shown) == 1 and len(shown[0]["pages"]) == 1):      # an Overview alone is no module for this person
            out.append({"key": k, "name": name, "subs": shown, "url": shown[0]["pages"][0]["url"], "on": at[0] == k})
    return out


def crumb(path, key=None):
    k, sub, page = where(path, key)
    return next(({"module": n, "sub": sub or page, "page": page} for key_, n, _s in MODULES if key_ == k), None)


def may(user, url):
    """Whether this person may open an address, by the right of the page it belongs to. An address on no page of the menu is left to the server."""
    if url.startswith("page:"):
        return next((can(user, p[2]) for _k, _n, subs in MODULES for _s, pages in subs for p in pages if p[1] == url), True)
    at = where(re.split(r"[?#]", url)[0])
    return next((can(user, p[2]) for k, _n, subs in MODULES if k == at[0] for s, pages in subs if s == at[1] for p in pages if p[0] == at[2]), True)


def own(user):
    """Addresses of Apex's own pages that this person may open, for the window's sidebar. An Overview counts only when something else of its module is theirs."""
    mine = {x["key"] for x in tree(user, "/")}
    return [p[1] for k, _n, subs in MODULES if k in mine for _s, pages in subs for p in pages if not p[1].startswith("page:") and _shows(user, p)]


def _tab(a):
    return a[5:] if a.startswith("page:") else "apex:" + a


def script():
    """The same menu for the window: modules, their groups and pages, the words that find them, and the daily pages of each role."""
    return json.dumps({"groups": GROUPS, "modules": [[k, n, [[s, [[p[0], _tab(p[1]), p[4]] for p in pages]] for s, pages in subs]] for k, n, subs in MODULES], "daily": {r: [_tab(a) for a in v] for r, v in DAILY.items()}}).replace("<", "\\u003c")
