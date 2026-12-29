"""Modules that the Owner or an Admin can disable (Settings, Modules). This is the one list: what each module covers is written here only.

Off means that no page shows it and the main PC refuses its steps, for every role. Nothing is deleted: the records stay, the accounts keep
their entries, and the module comes back as it was. Quotations, Sales Orders and Customers cannot be disabled, because projects, purchase and
billing start from them; nor can Accounts, Insights, Catalogue and Settings.

  areas    rights (core/users.py) that count as "no access" while the module is off; its steps and pages follow from them
  steps    steps that share their right with another module, or need only a sign-in
  tabs     pages of the menu that share their right with another module
  paths    addresses of Apex's own pages
  reports  reports of the module. GST registers are never listed here: a past month is still reported"""
import re

MODULES = {
    "leads": {"label": "Leads & Pipeline", "group": "Sales", "hint": "Leads, their stages and follow-ups, before a quotation",
              "steps": ("list_leads", "get_lead", "save_lead", "add_lead_activity", "delete_lead", "lead_to_quote"), "tabs": ("leads",)},
    "tenders": {"label": "Tenders & Bank Guarantees", "group": "Sales", "hint": "Tenders, EMD and bank guarantees with their expiry dates",
                "steps": ("list_tenders", "get_tender", "save_tender", "delete_tender", "tender_to_quote", "get_bg", "save_bg", "extend_bg", "delete_bg"), "tabs": ("tenders",)},
    "challans": {"label": "Delivery Challans", "group": "Sales", "hint": "Challans for material sent to a customer or a site, and the requests for its inspection",
                 "steps": ("list_dcs", "get_dc", "dc_lines", "export_dc_pdf", "new_dc", "save_dc", "delete_dc", "set_dc_status", "list_mirs", "get_mir", "challans_to_inspect", "new_mir", "save_mir", "delete_mir", "set_mir_status", "export_mir_pdf"), "tabs": ("dcs", "mirs")},
    "projects": {"label": "Projects", "group": "Projects", "hint": "Plan, tasks, timeline, site reports and variation orders. A project is still opened for each order, for the accounts",
                 "paths": ("/projects", "/timeline", "/tasks", "/extra", "/expenses")},
    "costsheets": {"label": "Project Cost Sheets", "group": "Projects", "hint": "Cost of an order against its budget",
                   "steps": ("project_list", "project_get", "project_save"), "tabs": ("projects", "project")},
    "team": {"label": "Team Work", "group": "Projects", "hint": "My Workspace and Team Tasks: tasks, follow-ups, recurring work and KPIs", "paths": ("/workspace", "/team")},
    "purchase": {"label": "Purchase", "group": "Purchase", "hint": "Vendor RFQs and quotes, vendor POs, goods received and serial numbers",
                 "areas": ("vq", "po"), "steps": ("serial_list",), "tabs": ("serials",), "paths": ("/orders", "/subcontractors"), "reports": ("purchase_register",)},
    "payables": {"label": "Payables", "group": "Purchase", "hint": "Vendor bills, debit notes and payments to vendors. Bills not yet paid stay in the accounts",
                 "areas": ("vbill", "vpay"), "paths": ("/vendor-bills",), "reports": ("payables", "vendor_payments")},
    "billing": {"label": "Billing & Collections", "group": "Billing", "hint": "Proformas, tax invoices, RA bills, credit notes and receipts. Amounts not yet received stay in the accounts",
                "areas": ("proforma", "invoice", "cn", "receipt"), "steps": ("cancel_bill", "return_cancel"), "paths": ("/invoices",), "reports": ("receivables", "tally")},
    "letters": {"label": "Letters", "group": "Office", "hint": "Letters and the letterhead", "areas": ("letter",)},
}
_off = frozenset()                          # read-only, replaced whole, like the roles in core/users.py


def set_off(keys):
    """What is off now, from the settings. A name that is no longer in the list has no effect."""
    global _off
    _off = frozenset(k for k in keys or () if k in MODULES)


def off():
    return _off


def _all(what):
    return {x for k in _off for x in MODULES[k].get(what, ())}


def off_areas():
    return _all("areas")


def off_tabs():
    return _all("tabs")


def off_reports():
    return _all("reports")


def of_step(name, area):
    """The label of the module that is off and has this step, or "" when the step may go on."""
    return next((m["label"] for k, m in MODULES.items() if k in _off and (name in m.get("steps", ()) or area in m.get("areas", ()))), "")


def of_path(path):
    """The same for an address of Apex's own pages, or a link to one ("apex:/projects/3/site#snags")."""
    path = re.split(r"[?#]", path.removeprefix("apex:"))[0]
    return next((m["label"] for k, m in MODULES.items() if k in _off and any(path == p or path.startswith(p + "/") for p in m.get("paths", ()))), "")


def refusal(label):
    return f"{label} is disabled. The Owner or an Admin can enable it under Settings, Modules."
