"""The sidebar: modules, their sub-modules, and the pages in each (X1). The one place where a page is put on the menu."""
from .access import can

# module: (key, name, sub-modules)   sub-module: (name, pages)   page: (name, address, right, addresses it covers)
MODULES = [
    ("sales", "Sales", [
        ("Enquiries And Quotations", [("Enquiries", "/enquiries", "enquiries.view", ("enquiries",)), ("Quotations", "/quotes", "quotes.view", ("quotes",))]),
        ("Customers And Items", [("Customers", "/customers", "customers.view", ("customers",)), ("Items", "/items", "items.view", ("items",))])]),
    ("projects", "Projects", [
        ("Delivery", [("All Projects", "/projects", "projects.view", ("projects", "tasks", "extra")), ("Timeline", "/timeline", "plan.view", ("timeline",)), ("Site Expenses", "/expenses", "expense.view", ("expenses",))]),
        ("Team", [("My Workspace", "/workspace", "home", ("workspace",)), ("Team Tasks", "/team", "team.view", ("team",))])]),
    ("purchase", "Purchase", [
        ("Orders", [("Orders To Vendors", "/orders", "orders.view", ("orders",)), ("Subcontractors", "/subcontractors", "buy.view", ("subcontractors",))]),
        ("Vendors And Bills", [("Vendors", "/vendors", "buy.view", ("vendors",)), ("Vendor Bills", "/vendor-bills", "buy.view", ("vendor-bills",))])]),
    ("money", "Billing", [
        ("From Customers", [("Invoices", "/invoices", "bills.view", ("invoices",)), ("Receipts Register", "/receipts", "books.view", ("receipts",))]),
        ("Cash", [("Payments Register", "/payments", "books.view", ("payments", "money")), ("Cash Flow Forecast", "/cash", "books.view", ("cash",))])]),
    ("accounts", "Accounts", [
        ("Financial Statements", [("Profit And Loss", "/accounts", "books.view", ("accounts",)), ("Balance Sheet", "/accounts/sheet", "books.view", ("accounts/sheet",)),
                     ("Trial Balance", "/accounts/trial", "books.view", ("accounts/trial", "accounts/ledger"))]),
        ("Books Of Accounts", [("Day Book", "/accounts/entries", "books.view", ("accounts/entries", "accounts/journal")), ("Bank Reconciliation", "/accounts/bank", "books.view", ("accounts/bank",)),
                   ("Chart Of Accounts", "/accounts/chart", "books.view", ("accounts/chart",))]),
        ("Ageing And Taxation", [("Ageing Analysis", "/accounts/ages", "books.view", ("accounts/ages",)), ("GST And TDS", "/accounts/gst", "books.view", ("accounts/gst",)), ("Vendor Tax Details", "/accounts/vendors", "books.view", ("accounts/vendors",))]),
        ("Closing", [("Month-End Closing", "/accounts/close", "books.view", ("accounts/close",))])]),
    ("office", "Office", [
        ("People And PCs", [("Users", "/users", "users.edit", ("users",)), ("PCs", "/pcs", "pcs.edit", ("pcs",))]),
        ("Set Up", [("Settings", "/settings", "settings.edit", ("settings",)), ("System", "/system", "system.view", ("system",))])]),
]


def where(path, key=None):
    """(module key, sub-module name, page name) that an address belongs to. The longer match wins, so a ledger is under Trial Balance."""
    parts = path.strip("/").split("/")
    for look in ([key] if key else []) + ["/".join(parts[:2]), parts[0]]:
        for k, _n, subs in MODULES:
            for sub, pages in subs:
                for p in pages:
                    if look and look in p[3]:
                        return k, sub, p[0]
    return None, None, None


def tree(user, path, key=None):
    """What this person may open, with the module, sub-module and page on screen marked."""
    at, out = where(path, key), []
    for k, name, subs in MODULES:
        shown = []
        for sub, pages in subs:
            pages = [{"name": p[0], "url": p[1], "on": at == (k, sub, p[0])} for p in pages if can(user, p[2])]
            if pages:
                shown.append({"name": sub, "pages": pages, "on": at[:2] == (k, sub)})
        if shown:
            out.append({"key": k, "name": name, "subs": shown, "url": shown[0]["pages"][0]["url"], "on": at[0] == k})
    return out


def crumb(path, key=None):
    k, sub, page = where(path, key)
    return next(({"module": n, "sub": sub, "page": page} for key_, n, _s in MODULES if key_ == k), None)


def own(user):
    """Addresses of Apex's own pages in the window's sidebar: the person's workspace, projects, accounts and the office."""
    keep = {"projects": None, "accounts": None, "office": None, "money": ("/cash", "/payments", "/receipts"), "purchase": ("/subcontractors",)}
    site = ["/orders"] if user["role"] == "Site Engineer" else []      # material is received here, without prices; the others have Purchase
    return ["/workspace", *site] + [p[1] for k, _n, subs in MODULES if k in keep for _s, pages in subs for p in pages if p[1] != "/workspace" and can(user, p[2]) and (keep[k] is None or p[1] in keep[k])]
