"""Apex: what every part of the API shares - imports, the access rules (NEED), the argument checks,
the api_method wrapper and small helpers. Moved out of main.py in v5.2.2."""
import base64
import copy
import csv
import inspect
import json
import logging
import math
import os
import re
import time
import subprocess
import sys
import threading
import traceback
import uuid
import zipfile
from datetime import date, datetime, timedelta
from decimal import Decimal

APP_TITLE = "Apex"
IN_APEX = True                               # backups, people, month close and the window are Apex's own


def resource_dir():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


from version import APP_VERSION                                                          # noqa: E402,F401

try:        # BUILD.bat generates edition.py ("test" or "production") outside the source folder
    from edition import EDITION                                                         # noqa: E402
except ImportError:
    EDITION = os.environ.get("UNT_EDITION", "production")
from core import storage as _storage                                                     # noqa: E402
_storage.set_edition(EDITION == "test")
if EDITION == "test":
    APP_TITLE += " TEST"
    from core import pdfgen as _pdfgen                                                   # noqa: E402
    _pdfgen.WATERMARK = "TEST BUILD"      # every PDF from the test build says so
from core import calc, importer, defaults, hsn, hsnlist, textclean, orders, masters      # noqa: E402
from core import series as series_mod                                                    # noqa: E402
from core import purchase                                                                # noqa: E402
from core import pdfimport                                                               # noqa: E402
from core import billing, billpdf                                                        # noqa: E402
from core import reports                                                                 # noqa: E402
from core import users                                                                   # noqa: E402
from core import insight                                                                 # noqa: E402
from core import approvals                                                               # noqa: E402
from core import letters, letterpdf, letterhtml, csvsafe, paperparts                                       # noqa: E402
from core import payables as AP                                                          # noqa: E402
from core import atlas as ATL                                                            # noqa: E402
from core import backup as backup_mod                                                    # noqa: E402
from core import inspection, logistics, logipdf, measurement, v4extra                                             # noqa: E402  v4.0
from core import v43                                                                     # noqa: E402  v4.1-4.3
from core import v44                                                                     # noqa: E402  v4.4
from core import v5                                                                      # noqa: E402  v5.0
from core import titlebar                                                                # noqa: E402  v5.1.3
from core.storage import valid_id as storage_valid_id, check_id as storage_check_id   # noqa: E402
from core.storage import atomic_write_json                                               # noqa: E402  v4.0
from core.storage import (LocalConfig, SharedStore, StorageError, ConflictError, read_json,  # noqa: E402
                          local_config_dir, now_iso, folder_name, fy_folder, LAYOUT)
from core.colors import extract_palette, ensure_white_text, contrast, tint  # noqa: E402

# Quotation life cycle. "Revised" is set automatically on the older revision when a newer one is saved;
# "Expired" is not stored: a Sent / Under Negotiation quotation past its validity date is shown as expired.
STATUSES = ["Draft", "Sent", "Under Negotiation", "On Hold", "Won", "Lost", "Cancelled", "Revised"]
LEGACY_STATUS = {"Negotiation": "Under Negotiation"}
OPEN_STATUSES = ("Sent", "Under Negotiation", "On Hold")


def q_status(q):
    st = (q or {}).get("status") or "Draft"
    return LEGACY_STATUS.get(st, st)
GST_LINKS = {
    "mastercodes": "https://einvoice1.gst.gov.in/Others/MasterCodes",
    "gst_hsn_search": "https://services.gst.gov.in/services/searchhsnsac",
}


_WHO = threading.local()                    # whose request this thread is working on
_SHARED_LOG = {"dir": None}                 # v4.1 (C4 G2): errors also go to the main PC, where Admin sees them


def log_error(e):
    try:
        with open(os.path.join(local_config_dir(), "error.log"), "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now().isoformat()}] {e}\n{traceback.format_exc()}\n")
    except Exception as le:     # the error log itself cannot be written: the standard log is all that is left
        logging.getLogger("compass").warning("error.log not written (%s); error was: %s", le, e)
    try:
        d = _SHARED_LOG["dir"]
        if d and os.path.isdir(d):
            tb = traceback.format_exc()
            line = {"t": datetime.now().isoformat(timespec="seconds"), "pc": users.pc_id(), "user": getattr(_WHO, "name", ""),
                    "version": APP_VERSION, "error": f"{type(e).__name__}: {str(e)[:400]}",
                    "where": (tb.strip().splitlines()[-3:-1] if tb and "NoneType: None" not in tb else [])}
            pc = re.sub(r"[^A-Za-z0-9_.-]", "_", users.pc_id())[:60]
            with open(os.path.join(d, f"errors-{pc}.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(line, ensure_ascii=False) + "\n")
    except Exception as le:     # the main PC is away: the local error.log above still has it
        logging.getLogger("compass").debug("shared error log not written: %s", le)


# ------------------------------------------------------------------ who may call what (v2.9 users and roles)
# Every API call is checked here, on the Python side, so a hidden button is not the only guard.
#   None        open, even before signing in (start-up, sign-in screen, choosing the main PC)
#   "auth"      anyone signed in
#   (area, L)   needs that level in that area (V view, E edit drafts, I issue / record); area may be a function of
#               the call's arguments (the kind of vendor document or bill)
#   "admin"     Admin only
_VAREA = {"vendor_quote": "vq", "vendor_po": "po"}
_BAREA = {"proforma": "proforma", "invoice": "invoice", "ra_bill": "invoice", "credit_note": "cn", "receipt": "receipt"}
MKIND = lambda k: "masters"                                                     # noqa: E731
_vk = lambda a: _VAREA.get(a[0] if a else "", "po")                              # noqa: E731
_bk = lambda a: _BAREA.get(a[0] if a else "", "invoice")                         # noqa: E731
# the kind of paper on screen (ui/concur.js) and the area it belongs to
_LAREA = {"quote": "quote", "so": "so", "vq": "vq", "vpo": "po", "po": "po", "pi": "proforma", "inv": "invoice", "cn": "cn", "ra": "invoice", "rc": "receipt", "dc": "so", "mir": "so", "grn": "po", "dn": "vbill",
          "vbill": "vbill", "vpay": "vpay", "costsheet": "so"}
_lk = lambda a: _LAREA.get(a[0] if a and isinstance(a[0], str) else "", "")       # noqa: E731
_PAREA = {"quotation": "quote", "sales_order": "so", "vendor_po": "po", "work_order": "po", "proforma": "proforma", "invoice": "invoice", "ra_bill": "invoice", "credit_note": "cn", "delivery_challan": "so", "mir": "so",
          "goods_receipt": "po", "work_measurement": "po", "letter": "letter"}      # the kinds of core/paperparts.py
_pk = lambda a: _PAREA.get(a[0] if a and isinstance(a[0], str) else "", "")       # noqa: E731
_dk = lambda a: _PAREA.get((a[0].get("kind") if a and isinstance(a[0], dict) else "") or "quotation", "") or _VAREA.get(a[0]["kind"], "") or _BAREA.get(a[0]["kind"], "")       # noqa: E731 - the document itself
NEED = {
    **{k: "admin" for k in ("list_roles", "save_role", "delete_role", "list_modules", "set_modules")},
    **{k: None for k in ("init", "auth_state", "sign_in", "setup_admin", "set_local", "browse_folder", "tint_title_bar", "win_info", "win_ctl", "win_edge", "win_move", "win_frame",
                         "get_asset", "open_link", "folder_guide", "check_color")},
    **{k: "auth" for k in ("sign_out", "lock", "search_all", "change_my_pin", "forget_this_pc", "open_data_folder", "validate_gstin",
                           "clean_items", "compute", "suggest_hsn", "hsn_status", "hsn_search", "product_search",
                           "vendor_lookup", "report_list", "get_series", "preview_series", "dashboard", "run_report",
                           "export_report", "save_app_settings", "list_master",
                           "doc_lineage", "exceptions_now", "measures", "status_glossary",
                           "approve_doc", "reject_doc", "approvals_pending", "allowed_moves", "analytics")},
    "p2p_overview": ("po", "V"), "order_handoff": ("so", "V"),
    **{k: (_lk, "E") for k in ("open_lock", "release_lock")},      # the mark "being edited by" is for those who may edit
    **{k: "admin" for k in ("save_entities", "save_terms", "upload_asset", "save_series", "list_users", "save_user",
                            "reset_user_pin", "read_audit", "forget_user_pc", "unlock_user")},
    **{k: ("quote", "V") for k in ("list_quotes", "get_quote", "export_register_csv")}, "preview_pdf": (_dk, "V"),
    **{k: ("quote", "E") for k in ("new_quote", "save_quote", "revise_quote", "duplicate_quote", "renumber_quote",
                                   "delete_quote", "import_file", "import_paste", "import_header", "import_apply", "import_save_clean")},
    **{k: ("quote", "I") for k in ("set_status", "export_pdf")},
    **{k: ("so", "V") for k in ("list_orders", "get_order", "order_view", "compare_order", "open_attachment",
                                "open_order_folder", "export_order_pdf")},
    **{k: ("so", "E") for k in ("new_order", "order_from_quote", "save_order", "amend_order", "delete_order",
                                "attach_order_file", "remove_attachment", "restore_attachment")},
    "set_order_status": ("so", "I"),
    **{k: ("masters", "E") for k in ("save_master", "delete_master", "master_import_read", "master_import_apply",
                                     "save_hsn_master", "reset_hsn_master", "import_hsn_official")},
    **{k: (_vk, "V") for k in ("list_vendor_docs", "get_vendor_doc", "open_vendor_file", "open_vendor_folder")},
    **{k: (_vk, "E") for k in ("new_vendor_doc", "vendor_doc_from_order", "save_vendor_doc", "delete_vendor_doc",
                               "attach_vendor_file", "remove_vendor_file", "restore_vendor_file")},
    "set_vendor_status": (_vk, "I"),
    **{k: ("vq", "V") for k in ("compare_vendor_quotes", "order_lines_for_purchase")},
    **{k: ("po", "V") for k in ("vendor_po_checks",)}, "document_checks": (_lk, "V"),
    **{k: ("po", "E") for k in ("po_from_vendor_quote", "amend_vendor_po", "create_pos_from_award")},
    "export_vendor_po_pdf": ("po", "I"),
    **{k: (_bk, "V") for k in ("list_bills", "get_bill", "bill_checks")},
    **{k: (_bk, "E") for k in ("new_bill", "bill_from_order", "save_bill", "delete_bill")},
    **{k: (_bk, "I") for k in ("issue_bill", "update_irn", "export_bill_pdf")},
    "ra_preview": ("invoice", "V"), "order_lines_for_billing": ("proforma", "V"), "open_bills": ("receipt", "V"),
    "bill_from_quote": ("proforma", "E"), "invoice_from_proforma": ("invoice", "E"), "credit_note_from_invoice": ("cn", "E"),
    **{k: ("cancel", "I") for k in ("cancel_bill", "return_cancel")},
    # v2.16 payables
    **{k: ("vbill", "V") for k in ("list_vendor_bills", "get_vendor_bill", "pos_for_vendor_bill", "open_vbill_file",
                                   "payables_summary")},
    **{k: ("vbill", "E") for k in ("new_vendor_bill", "save_vendor_bill", "delete_vendor_bill", "attach_vbill_file")},
    **{k: ("vbill", "I") for k in ("set_vbill_status", "release_retention", "cancel_retention_release")},
    "new_work_order": ("po", "E"),
    **{k: ("vpay", "V") for k in ("list_vendor_payments", "get_vendor_payment", "vendor_open_bills")},
    **{k: ("vpay", "E") for k in ("new_vendor_payment", "save_vendor_payment", "delete_vendor_payment")},
    "set_vpay_status": ("vpay", "I"),
    # v2.16 backup
    **{k: "admin" for k in ("backup_settings", "save_backup_settings", "backup_now", "list_backups", "restore_backup",
                            "browse_backup_folder", "open_backup_folder")},
    **{k: "auth" for k in ("backup_due", "help_seen")},
    # v2.17 Atlas link
    **{k: "auth" for k in ("handoffs", "handoff_accept", "handoff_decline", "atlas_projects")},
    **{k: "admin" for k in ("atlas_settings", "save_atlas_settings", "open_atlas_folder")},
    # v4.0
    **{k: ("so", "V") for k in ("list_dcs", "get_dc", "dc_lines", "export_dc_pdf", "order_progress")},
    **{k: ("so", "E") for k in ("new_dc", "save_dc", "delete_dc")},
    "set_dc_status": ("so", "I"),
    # 1.2.9
    **{k: ("so", "V") for k in ("list_mirs", "get_mir", "challans_to_inspect", "export_mir_pdf")},
    **{k: ("so", "E") for k in ("new_mir", "save_mir", "delete_mir")},
    "set_mir_status": ("so", "I"), "print_parts": (_pk, "V"), "set_print_parts": (_pk, "E"),
    **{k: ("po", "V") for k in ("list_grns", "get_grn", "pos_to_receive", "export_grn_pdf", "measure_lines")},
    **{k: ("po", "E") for k in ("new_grn", "save_grn")},
    **{k: ("po", "I") for k in ("record_grn", "cancel_grn")},
    **{k: "auth" for k in ("pdf_copy_settings", "save_pdf_copy_settings", "browse_pdf_folder", "save_pdf_as",
                           "credit_warning", "email_draft", "email_doc", "bulk_pdfs", "export_table")},
    **{k: ("quote", "V") for k in ("price_history", "follow_up_list", "list_templates", "get_template")},
    **{k: ("so", "V") for k in ("customer_view", "add_note", "delete_note")},
    "set_follow_up": ("quote", "E"), "save_template": ("quote", "E"), "delete_template": ("quote", "E"),
    **{k: ("receipt", "V") for k in ("customer_statement", "reminder")},
    # v4.4
    **{k: "auth" for k in ("serial_list", "v44_due", "desk_home")},
    **{k: ("vbill", "V") for k in ("list_debit_notes", "get_debit_note", "debit_note_bills", "export_debit_note_pdf")},
    **{k: ("vbill", "E") for k in ("new_debit_note", "save_debit_note", "cancel_debit_note")},
    "issue_debit_note": ("vbill", "I"),
    **{k: ("letter", "V") for k in ("list_letter_types", "list_letter_links", "list_letters", "get_letter", "preview_letter",
                                    "export_letter_pdf", "get_letterhead", "export_letterhead_pdf")},
    **{k: ("letter", "E") for k in ("new_letter", "copy_letter", "save_letter", "upload_letter_image")},
    "issue_letter": ("letter", "I"),
    # v5.2.3: drafts are deleted by those who prepare letters, issued letters cancelled by Admin / Approver (checked inside)
    "cancel_letter": ("letter", "V"), "request_letter_cancel": ("letter", "E"),
    "save_letterhead": "admin",
    "import_sheet": "auth", "open_pdf": ("quote", "V"),
    **{k: ("quote", "V") for k in ("list_tenders", "get_tender", "list_leads", "get_lead")},
    **{k: ("quote", "E") for k in ("save_tender", "delete_tender", "save_lead", "add_lead_activity", "delete_lead", "lead_to_quote", "tender_to_quote")},
    "get_bg": ("receipt", "V"),
    **{k: ("receipt", "I") for k in ("save_bg", "extend_bg", "delete_bg")},
    **{k: ("so", "V") for k in ("project_list", "project_get")},
    "project_save": ("so", "E"),
    # v4.1 - v4.3 (C4 Standard v2.1)
    **{k: "auth" for k in ("period_status", "set_period_lock", "release_status", "readonly_status", "privacy_info",
                           "ageing_list", "master_owners", "statutory_settings", "conflicts_list", "fy_archive_list")},
    **{k: "admin" for k in ("set_min_version", "upgrade_check", "team_backup_settings", "save_team_backup", "restore_drill",
                            "access_review", "mark_access_reviewed", "set_readonly", "exports_log", "erase_contact",
                            "error_log", "mark_errors_reviewed", "resolve_conflict", "data_layout", "fy_archive",
                            "save_master_owners")},
    "save_statutory_settings": ("settings_tally", "I"), "master_dup_check": ("masters", "V"),
    **{k: ("receipt", "V") for k in ("bank_list", "bank_get")},
    **{k: ("receipt", "I") for k in ("bank_import", "bank_match", "bank_unmatch", "bank_automatch", "bank_delete")},
}
# calls written to the audit log (what changed, not what was looked at)
AUDIT = {k for k, v in NEED.items() if isinstance(v, tuple) and v[1] in ("E", "I")} | {
    "save_entities", "save_terms", "upload_asset", "save_series", "save_user", "reset_user_pin", "forget_user_pc",
    "unlock_user", "save_app_settings", "set_local", "forget_this_pc", "change_my_pin",
    "set_min_version", "save_team_backup", "mark_access_reviewed", "erase_contact", "mark_errors_reviewed",
    "set_modules", "resolve_conflict", "fy_archive", "save_master_owners", "delete_role", "save_letterhead", "save_backup_settings", "save_atlas_settings",
    # v4.1 (C4 F7): every export is logged, so a copy of company data can be traced
    "export_table", "bulk_pdfs", "export_report", "export_register_csv", "customer_statement", "email_doc"} - {
    "import_file", "import_paste", "import_header", "import_save_clean", "master_import_read"}
AREA_NAME = {"quote": "quotations", "so": "sales orders", "vq": "vendor RFQs and quotes", "po": "vendor POs",
             "proforma": "proforma invoices", "invoice": "tax invoices and RA bills", "cn": "credit notes",
             "receipt": "payments received", "masters": "customers, vendors, products and HSN codes",
             "cancel": "cancelling issued documents", "settings": "settings", "vbill": "vendor bills",
             "vpay": "payments to vendors"}
LEVEL_VERB = {"V": "open", "E": "change", "I": "issue or record"}


def _ref_of(res, args):
    """Something short that identifies the document an audited call touched."""
    if isinstance(res, dict):
        for k in ("doc_no", "quote_no", "number", "id"):
            if res.get(k):
                return res[k]
        for k in ("doc", "quote", "order", "bill"):
            v = res.get(k)
            if isinstance(v, dict):
                return v.get("doc_no") or v.get("quote_no") or v.get("id") or ""
    for a in args:
        if isinstance(a, str) and a and len(a) < 80:
            if a not in _VAREA and a not in _BAREA:
                return a
        if isinstance(a, dict):
            return a.get("doc_no") or a.get("quote_no") or a.get("id") or a.get("name") or ""
    return ""


# ---- the API's front door (v3.0.0): every call is checked against what its parameters must be, by name,
# before anything else runs, so a wrong-shaped request gets one clear message instead of failing deep inside.
_ID_RE = re.compile(r"^(?!.*\.\.)[A-Za-z0-9_\-.@]{1,64}$")
_ASSET_RE = re.compile(r"^[A-Za-z0-9_\-]{1,80}\.(png|jpg|jpeg)$", re.I)
_P_ID = {"did", "oid", "qid", "uid", "so_id", "po_id", "pi_id", "inv_id", "vq_id", "bill_id", "pay_id", "receipt_id",
         "quote_id", "entity_id", "dc_id"}
_P_STR = {"kind", "status", "name", "key", "filename", "folder", "reason", "note", "query", "text", "g", "hex_color",
          "colour", "fmt", "fy", "entity", "since", "until", "sub", "what", "vendor", "customer", "username",
          "pin", "new", "old", "email", "user_name", "shared_folder", "b64", "sheet", "rid", "on", "attach",
          "upto", "ver"}
_P_DICT = {"d", "o", "q", "b", "p", "u", "rec", "app", "cfg", "options", "params", "info", "extra", "tally", "awards", "table",
           "dn", "t", "bg", "letter", "head", "parts"}
_P_LIST = {"ids", "items", "picks", "rows", "mapping"}
def gstin_or_fail(party, whose):
    """The GSTIN on a document is checked in the same way everywhere: 15 characters, a state code that exists and a correct last character."""
    g = str((party or {}).get("gstin") or "").strip().upper()
    if g:
        r = calc.validate_gstin(g)
        if not r.get("ok"):
            raise StorageError(f"{whose} GSTIN {g}: {r.get('message') or 'it is not valid'}")
        party["gstin"] = g


_P_BOOL = {"force", "new_anyway", "open_after", "only_blank", "remember", "history", "voucher", "show_value", "firm", "enable"}
_P_INT = {"limit", "header_row", "expected_version", "n"}


def _check_args(fn, sig, args, kwargs):
    try:
        bound = sig.bind(None, *args, **kwargs)
    except TypeError:
        raise StorageError("Apex received a request it did not expect. Please try again; if it keeps happening, "
                           "send the error log to your administrator.") from None
    for name, v in list(bound.arguments.items())[1:]:
        p = sig.parameters[name]
        if (v is None and (p.default is None or (name in _P_DICT and p.default is not inspect.Parameter.empty) or name in _P_BOOL)) or \
                (p.default is not inspect.Parameter.empty and v == p.default and type(v) is type(p.default)):
            continue           # an optional argument left as it is (e.g. uid "" = everyone)
        ok = True
        if name in _P_ID:
            ok = isinstance(v, str) and bool(_ID_RE.match(v))
        elif name in _P_STR:
            ok = isinstance(v, str) and len(v) <= (60_000_000 if name in ("b64", "text") else 20_000)
        elif name in _P_DICT:
            ok = isinstance(v, dict)
        elif name in _P_LIST:
            ok = isinstance(v, list)
        elif name in _P_BOOL:
            ok = isinstance(v, bool) or v in (0, 1)
        elif name in _P_INT:
            ok = (isinstance(v, int) and not isinstance(v, bool) and -1 <= v <= 1_000_000_000) or \
                 (isinstance(v, str) and re.fullmatch(r"-?[0-9]{1,10}", v.strip()) is not None)
        if not ok:
            raise StorageError(f"That request was not in the expected form ({name}). Nothing was changed.")
        if name in _P_INT and isinstance(v, str):
            bound.arguments[name] = int(v.strip())               # a count sent as text is used as a number
            if name in kwargs:
                kwargs[name] = bound.arguments[name]
            else:
                args_l = list(args)
                idx = list(sig.parameters).index(name) - 1
                if 0 <= idx < len(args_l):
                    args_l[idx] = bound.arguments[name]
                    args[:] = args_l
        if name in _DOC_ARGS and isinstance(v, dict) and v.get("id") is not None and not isinstance(v["id"], str):
            raise StorageError("That request was not in the expected form (id). Nothing was changed.")
        if name in _P_DICT and name != "parts" and isinstance(v, dict):
            _in_shape(v)
        if name in _DOC_ARGS and isinstance(v, dict):
            _norm_doc(v)
        if name == "ids" and isinstance(v, list):
            v[:] = [x for x in v if isinstance(x, str)]                # ids are text
        if name in ("items", "rows", "entities", "all_series", "picks") and isinstance(v, list):
            v[:] = [x for x in v if isinstance(x, dict)]            # a list of records holds only records
        if name in ("entities", "all_series") and not isinstance(v, list):
            raise StorageError(f"That request was not in the expected form ({name}). Nothing was changed.")
        if (fn.__name__, name) in (("save_role", "role"),) and not isinstance(v, dict):
            raise StorageError("That request was not in the expected form (role). Nothing was changed.")


def _b64decode(data, *a, **kw):
    """Decode a file sent from the screen; a damaged one gets a plain message."""
    try:
        return base64.b64decode(data, *a, **kw)
    except (ValueError, TypeError):           # binascii.Error is a ValueError
        raise StorageError("That file could not be read. It may be damaged or still downloading: try saving it again and re-attaching.") from None


_DOC_ARGS = {"d", "o", "q", "b", "p"}
_DOC_DATES = ("date", "valid_until", "cust_po_date", "due_date", "delivery_date", "po_date", "bill_date", "inv_date", "paid_on", "inspect_on")


LETTER_IMG_MAX_PIXELS = 60_000_000


from core.imagesafe import write_atomic as _atomic_write_bytes     # noqa: E402  (one helper for every whole-file write)
from core import imagesafe     # noqa: E402,F401


def _full_path(p, what="folder"):
    """v4.3: a folder typed by hand must be a full path (D:\\Backups), never relative to wherever Apex was started"""
    p = os.path.expanduser(str(p or "").strip())
    if p and not os.path.isabs(p):
        raise StorageError(f"Enter the full path of the {what} (for example D:\\Apex Backups), or use Browse.")
    return os.path.abspath(p) if p else ""


def _settings_shape(app):
    """Settings keep the shape of the defaults: a record stays a record, a list a list, a number a number.
    A value of the wrong shape is dropped (the default is used), so one bad save cannot break every screen."""
    out = {}
    for k, v in app.items():
        dflt = defaults.APP.get(k, None)
        if dflt is None:
            out[k] = v
        elif v is None:
            continue
        elif k.endswith("_days") and isinstance(dflt, int) and not 0 <= (calc.to_dec(v) if calc.to_dec(v) is not None else -1) <= 3650:
            continue
        elif isinstance(dflt, bool):
            if isinstance(v, bool):
                out[k] = v
        elif isinstance(dflt, dict):
            if isinstance(v, dict):
                out[k] = v
        elif isinstance(dflt, list):
            if isinstance(v, list):
                out[k] = v
        elif isinstance(dflt, (int, float)):
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                if math.isfinite(v):
                    out[k] = v
            elif isinstance(v, str) and calc.to_dec(v) is not None and calc.to_dec(v).is_finite():
                n_ = calc.to_dec(v)
                out[k] = int(n_) if n_ == int(n_) else float(n_)      # keep decimals (a 0.5% tolerance)
        elif isinstance(dflt, str):
            if isinstance(v, (str, int, float)) and not isinstance(v, bool):
                out[k] = str(v)
        else:
            out[k] = v
    return out


def _valid_date(v):
    try:
        date.fromisoformat(str(v)[:10])
        return True
    except ValueError:
        return False


def day_or_fail(v, label, not_before="", why=""):
    """The day on which something happened: a full date, not after today, and not before `not_before` when that is known."""
    when = str(v or "").strip()
    if not _valid_date(when) or len(when) != 10 or when < "2000":
        raise StorageError(f"Enter {label}.")
    if when > date.today().isoformat():
        raise StorageError(f"{label[0].upper()}{label[1:]} cannot be after today.")
    if not_before and when < str(not_before)[:10]:
        raise StorageError(why)
    return when


_RECORDS = {"advance_adjustments", "allocations", "amendment_history", "approval_log", "status_history", "attachments", "contacts", "files", "history", "items", "over_boq", "tax_rows"}
_RECORD = {"abstract", "advance", "approval", "col_font_pt", "col_titles", "col_widths_mm", "columns", "customer", "font_sizes", "tally", "totals", "vendor", "handoff", "overall_discount_share"}
_TEXTS = {"extra_headers", "reasons", "terms"}
_NUMBERS = {"amendment", "bill_seq", "probability", "quote_line", "rev", "schema", "validity_days", "version"}
_PLAIN = set("""ack_date ack_no action address advance_outstanding amount at bank bank_account bank_ifsc bank_name base_no bill_id bill_kind billing_contact boq_qty by by_uid cancel_reason
category certified_amount certified_date certified_diff city close_reason company competitor contact cost cost_account created_at credit_days credit_limit cust_po_date cust_po_no date dc_refs
delivery_date desc descr designation disc doc_id doc_no due_date email entity_id est_value eway_bill expected_close fy gross gst gst_pct gstin hsn id inst intro inv_date inv_no irn kind label
ld_clause line_id lost_reason make makes master_id milestone mob_adv_pct mode model name next_action next_date note notes order_notes orientation overall_discount_type overall_discount_value owner pan paper pay_days
payment_terms period_from period_to phone pi_id pi_no po_id po_line po_no po_ref prepared_by prev_qty priority project qty quote_id quote_no rate reason receipt_id receipt_no received_by recovery
recovery_override ref reference rejected remarks requirement retention retention_pct retention_release reverse_charge role sac sector ship_state ship_to signed_qr site_address sline sno so_id so_line
so_no source source_detail stage state state_code status subject supply tax_mode tax_mode_override taxable tds tds_gst tds_gst_pct tds_it tds_it_pct terms_template type unit valid_until
vendor_dc_no vendor_invoice_no voucher_no voucher_type words service_pct dc_id dc_no for_line inspect_on inspect_time inspected_by inspected_on kept_at location result result_note site_contact""".split())


def _in_shape(d, deep=0):
    """Whatever a screen sends, a list of records stays one, a record stays a record, and a text or a number is one plain value.
    A value of another kind is taken as not given, so a damaged form gets a plain message about the missing field."""
    for k, v in list(d.items()):
        if not isinstance(k, str):
            del d[k]
        elif isinstance(v, float) and not math.isfinite(v):
            d[k] = ""
        elif k in ("parts", "print_parts"):                  # switches, on or off; some have the name of a text box, such as bank
            d[k] = v if isinstance(v, dict) else {}
            continue
        elif k in _RECORDS:
            d[k] = [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []
        elif k in _RECORD:
            d[k] = v if isinstance(v, dict) else {}
        elif k in _TEXTS:
            d[k] = [x for x in v if isinstance(x, str)] if isinstance(v, list) else []
        elif k in _NUMBERS:
            if isinstance(v, (str, dict, list, bool)):
                n = calc.to_dec(v) if isinstance(v, str) else None
                d[k] = int(n) if n is not None else 0
        elif k in _PLAIN and (isinstance(v, (dict, list)) or isinstance(v, bool) and k != "reverse_charge"):
            d[k] = ""
        elif k in _PLAIN and isinstance(v, (int, float)) and not isinstance(v, bool):
            d[k] = str(v)
        if deep < 6:
            for x in d[k] if isinstance(d.get(k), list) else [d.get(k)]:
                if isinstance(x, dict):
                    _in_shape(x, deep + 1)


def _norm_doc(d):
    """A document from the screen always has a list of item dicts and a customer dict (v3.0.0)."""
    if "items" in d:
        items = d["items"] if isinstance(d["items"], list) else []
        d["items"] = [it for it in items if isinstance(it, dict)]
        for it in d["items"]:
            if it.get("type") not in ("item", "section"):
                it["type"] = "item"
    for k in _DOC_DATES:
        v = d.get(k)
        if v not in (None, "") and not _valid_date(v):
            raise StorageError(f"'{str(v)[:30]}' is not a valid date. Use the date picker, or a date like 2026-12-31.")
    for k in ("id", "kind", "status", "entity_id", "project", "so_no", "so_id", "po_id", "quote_id", "doc_no", "quote_no",
              "base_no", "subject", "notes", "site_address", "cust_po_no", "fy", "tax_mode", "bill_kind", "milestone"):
        if k in d and isinstance(d[k], (dict, list, bool)):
            d[k] = ""                     # these are always text
        elif k in d and isinstance(d[k], (int, float, Decimal)):
            d[k] = str(d[k])
    if "terms" in d and isinstance(d["terms"], dict):
        d["terms"] = []                   # terms are a list of lines
    for it in d.get("items") or []:
        for k in ("desc", "hsn", "unit", "make", "model", "sno"):
            if k in it and it[k] is not None and not isinstance(it[k], str):
                it[k] = str(it[k]) if isinstance(it[k], (int, float, Decimal)) else ""
    for k in ("customer", "vendor", "tally", "approval", "handoff", "columns", "col_titles", "font_sizes",
              "col_widths_mm", "col_font_pt", "totals"):
        if k in d and d[k] is not None and not isinstance(d[k], dict):
            d[k] = {}                     # these are always records


def _friendly(e):
    """The message for an error nobody planned for. The details still go to the error log."""
    t, m = type(e).__name__, str(e)
    if (t in ("AttributeError", "TypeError") and "NoneType" in m) or t == "KeyError":
        return ("A required record was not found. It may have been deleted or changed on another PC. "
                "Refresh the page and try again.")
    if t in ("InvalidOperation", "DivisionByZero", "Overflow") or "decimal" in m:
        return "A number on this document could not be worked out. Check its quantities, rates and percentages."
    if t == "LayoutError":
        return "The PDF could not be made: one text on this document is longer than a page. Shorten it, for example the address, and try again."
    return f"An error occurred ({t}: {m[:160]}). It has been logged."


def api_method(fn):
    """Wrap every API call: never let a Python exception crash the UI; return {ok, data|error}."""
    sig = inspect.signature(fn)

    def wrapper(self, *args, **kwargs):
        before, _WHO.name = getattr(_WHO, "name", ""), (self._me or {}).get("name", "")
        try:
            args = list(args)
            _check_args(fn, sig, args, kwargs)
            area = self._gate(fn.__name__, args)
            res = fn(self, *args, **kwargs)
            if isinstance(res, dict) and isinstance(res.get("path"), str) and hasattr(self, "_made"):
                self._made.add(os.path.realpath(res["path"]))        # what this person made may go out in their emails
            if fn.__name__ in AUDIT and self._me:
                asked = fn.__name__ == "cancel_bill" and isinstance(res, dict) and res.get("status") == "Issued"
                users.audit(self._store, self._me, "request_cancel" if asked else fn.__name__, area or "", _ref_of(res, args))
            return {"ok": True, "data": res}
        except ConflictError as e:
            return {"ok": False, "error": str(e), "conflict": True,
                    "other": {k: e.other.get(k) for k in ("updated_by", "updated_at", "version")}}
        except StorageError as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:   # noqa
            log_error(e)
            return {"ok": False, "error": _friendly(e)}
        finally:
            _WHO.name = before
    wrapper.__name__ = fn.__name__
    return wrapper


def file_in(folder, name):
    """The full path of a file kept with a document, or None when it is not there. The name is one plain name, and the file itself lies in that folder."""
    if not isinstance(name, str) or not name or os.path.basename(name) != name or name in (".", ".."):
        raise StorageError("That is not the name of a file kept here.")
    p = os.path.join(folder, name)
    return p if os.path.isfile(p) and os.path.dirname(os.path.realpath(p)) == os.path.realpath(folder) else None


def open_with_os(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])   # noqa: S603,S607 - fixed system opener, path is a file Apex wrote
        else:
            subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603,S607
    except Exception as e:   # no default viewer - not fatal
        log_error(e)


def safe_filename(s, maxlen=80):
    s = str(s or "").replace("&", " and ")
    keep = "".join(c if c.isalnum() or c in " -_.()" else "-" for c in str(s or ""))
    return " ".join(keep.split())[:maxlen].strip(" .-") or "quote"


# v4.0: every PDF a person makes can also be copied to a folder on this PC, or saved where they choose (Settings >
# Documents & PDF defaults > PDF copies). Only exports that open the PDF count; email and bulk zips do not copy.
_PDF_COPY = {"export_pdf": ("Quotations", 1), "export_order_pdf": ("Sales Orders", 1),
             "export_vendor_po_pdf": ("Purchase Orders", 1), "export_bill_pdf": ("Bills", 2),
             "export_dc_pdf": ("Delivery Challans", 1), "export_grn_pdf": ("Goods Received", 1), "export_mir_pdf": ("Inspection Requests", 1),
             "customer_statement": ("Customer Statements", 3), "export_debit_note_pdf": ("Debit Notes", 1), "export_letter_pdf": ("Letters", 1)}


_BILL_DIR = {"proforma": "Proforma Invoices", "invoice": "Tax Invoices", "ra_bill": "RA Bills",
             "credit_note": "Credit Notes", "receipt": "Payment Receipts"}


from core.num import D     # noqa: E402,F401  (one copy for every module)


def fmt_pct(v):
    return orders._n(orders.D(v))


def _pdf_date(d):
    from core.pdfgen import _dfmt
    return _dfmt(d) if d else ""


def _fresh_webview_profile():
    """The window's browser profile. Its caches are emptied whenever this program's version or screen files
    change, so a new version can never show the screens of an older one (pywebview's file server sends no
    caching rules, which lets the browser keep old copies of the screen files)."""
    import hashlib
    import shutil
    prof = os.path.join(local_config_dir(), "webview")
    ui_dir = os.path.join(resource_dir(), "ui")
    h = hashlib.sha256(APP_VERSION.encode())
    for dp, _dn, fns in sorted(os.walk(ui_dir)):
        for fn in sorted(fns):
            try:
                st = os.stat(os.path.join(dp, fn))
                h.update(f"{fn}:{st.st_size}:{int(st.st_mtime)}".encode())
            except OSError as _ex:
                logging.getLogger("compass." + __name__).debug("api/base.py _fresh_webview_profile: %s", _ex)
    stamp_file = os.path.join(local_config_dir(), "webview-screens.txt")
    stamp = h.hexdigest()
    try:
        old = open(stamp_file, encoding="utf-8").read().strip()
    except OSError:
        old = ""
    if old == stamp:
        return prof
    cleared = True
    for dp, dn, _fn in os.walk(prof, topdown=True):
        for d in list(dn):
            if d in ("Cache", "Code Cache", "GPUCache", "Service Worker", "CacheStorage", "ScriptCache", "DawnCache",
                     "DawnGraphiteCache", "DawnWebGPUCache", "GrShaderCache", "ShaderCache"):
                try:
                    shutil.rmtree(os.path.join(dp, d))
                except OSError:
                    cleared = False         # another Apex window still has it open: try again next start
                dn.remove(d)
    if cleared:
        try:
            with open(stamp_file, "w", encoding="utf-8") as f:
                f.write(stamp)
        except OSError as _ex:
            logging.getLogger("compass." + __name__).debug("api/base.py _fresh_webview_profile: %s", _ex)
    return prof


_SCREEN_RELOADED: list = []


def _check_screens(win):
    """The window must show the screens that came with THIS program. If it shows older ones (another copy's
    files, or anything stale), reload once; if they are still wrong, say so plainly and name this program's file."""
    try:
        got = win.evaluate_js("(document.querySelector('meta[name=compass-ui]')||{}).content||''") or ""
    except Exception as e:
        log_error(e)
        return
    if got == APP_VERSION:
        return
    log_error(RuntimeError(f"screens are {got or 'unknown (older)'}, program is {APP_VERSION} ({sys.executable})"))
    if not _SCREEN_RELOADED:
        _SCREEN_RELOADED.append(1)
        win.evaluate_js("location.reload()")
        return
    exe = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
    msg = (f"This window is showing Apex screens {('from version ' + got) if got else 'from an older version'}, "
           f"but the program is version {APP_VERSION}. Close every Apex window, then open Apex from: {exe}")
    win.evaluate_js("(function(m){var d=document.createElement('div');d.setAttribute('role','alert');"
                    "d.style.cssText='position:fixed;left:0;right:0;top:0;z-index:99999;background:#B8231C;color:#fff;"
                    "font:600 14px/1.45 Segoe UI,sans-serif;padding:10px 16px';d.textContent=m;document.body.appendChild(d)})("
                    + json.dumps(msg) + ")")


def _hex_colorref(h):
    h = (h or "#1E0A67").lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r | (g << 8) | (b << 16)


def _win_is_max(api):
    """the window's real state (Win+Up, snapping and double-clicks can change it without us)"""
    try:
        form = getattr(api._window, "native", None)
        if form is not None:
            return str(form.WindowState) == "Maximized"
    except Exception as _ex:
        logging.getLogger("compass." + __name__).debug("api/base.py _win_is_max: %s", _ex)
    return bool(getattr(api, "_win_max", False))


DWM_NO_BORDER = 0xFFFFFFFE          # DWMWA_COLOR_NONE


def _tint_title_bar(api, caption=None):
    """Windows 11: colour the window's own title bar like the app bar, so the two blend into one band
    (the Windows title bar keeps its normal buttons, snapping and resizing). Windows 10 ignores it."""
    try:
        import ctypes
        from ctypes import wintypes
        if caption is None:
            store = getattr(api, "_store", None)
            ents = store.read_setting("entities", []) if store else []
            last = api._local.get("last_entity") if getattr(api, "_local", None) else None
            e = next((x for x in ents if x.get("id") == last), ents[0] if ents else {})
            caption = "#FFFFFF"           # v5: the app bar is white
            del e
        user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
        pid = os.getpid()
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(hwnd, _):
            owner = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):
                found.append(hwnd)
            return True
        user32.EnumWindows(each, 0)
        for hwnd in found:
            c = caption.lstrip("#")
            dark = (0.299 * int(c[0:2], 16) + 0.587 * int(c[2:4], 16) + 0.114 * int(c[4:6], 16)) < 140
            # v5.2.6: no line round a dark screen or a maximised window (it showed as a pale line at the screen's edge)
            border = DWM_NO_BORDER if dark or _win_is_max(api) else _hex_colorref("#D6D0C6")
            for attr, val in ((20, 1 if dark else 0),               # dark mode: white caption buttons on a dark bar
                              (35, _hex_colorref(caption)),          # caption colour
                              (34, border),                          # the thin line round the window
                              (36, _hex_colorref(caption))):         # title text = caption colour: no visible title, like a seamless app bar
                v = ctypes.c_uint(val)
                dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), ctypes.c_uint(attr), ctypes.byref(v),
                                          ctypes.sizeof(v))
            _hide_caption_icon(hwnd)
        _paint_form(api, caption)
    except Exception as _e:
        log_error(_e)


def _paint_form(api, colour):
    """the window behind the page is white until told otherwise, and can show as a line along the top edge"""
    form = getattr(getattr(api, "_window", None), "native", None)
    if form is None:
        return
    try:
        from System import Action
        from System.Drawing import ColorTranslator
        c = ColorTranslator.FromHtml(colour)

        def paint():
            form.BackColor = c
        if form.InvokeRequired:
            form.BeginInvoke(Action(paint))          # not waited for: the page may be waiting for this call
        else:
            paint()
    except Exception as _ex:
        logging.getLogger("compass." + __name__).debug("api/base.py _paint_form: %s", _ex)


def _hide_caption_icon(hwnd):
    """the small logo in the title bar repeats the one in the sidebar: give the title bar a blank icon
    (the taskbar and Alt+Tab keep the big one)"""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.CreateIcon.restype = wintypes.HICON
        and_mask = (ctypes.c_ubyte * 32)(*([0xFF] * 32))       # 16 x 16, 1 bit: all transparent
        xor_mask = (ctypes.c_ubyte * 32)(*([0x00] * 32))
        icon = user32.CreateIcon(None, 16, 16, 1, 1, and_mask, xor_mask)
        if icon:
            user32.SendMessageW(wintypes.HWND(hwnd), 0x0080, 0, icon)      # WM_SETICON, ICON_SMALL
    except Exception as _ex:       # the logo simply stays
        logging.getLogger("compass." + __name__).debug("api/base.py _hide_caption_icon: %s", _ex)
