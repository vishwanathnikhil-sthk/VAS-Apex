"""Apex v4.1 - v4.3: the controls of the C4 Standard v2.1 that live in the app.

    E9   period close        documents dated on or before the lock date cannot be added, changed or deleted
    G1   safe release        minimum version for the team, backup the first time a new version opens the folder,
                             an upgrade check on a copy of the data
    F2   tested recovery     team backup schedule (any Admin / Accounts PC), a second copy, restore drills
    F3   access lifecycle    last sign-in per person, quarterly access review
    F7   incident protocol   read-only switch, exports log
    F4   privacy             what personal data Apex holds, why and for how long; erase a contact on request
    G2   errors are seen     one error log on the main PC, reviewed weekly
    F6   sync resilience     sync conflict copies listed and resolved
    G3   built to last       data layout document, financial-year archive (read-only copy)
    P8   handoff clocks      approvals waiting and POs past their delivery date
    P9   statutory readiness IRN before a tax invoice is recorded, e-way bill before a challan is issued
    E11  master data         owners per list, near-duplicate warnings, dated list rates
    E10  reconciliation      bank statement matched to receipts and payments to vendors
    E12  contracts           schema version on every document; newer-schema files are refused
Pure functions only: main.py does the file work."""
import csv
import difflib
import io
import json
import os
import re
from datetime import date, datetime, timedelta
from decimal import Decimal

from core.storage import age

SCHEMA = 1                      # E12: bump the major number when a stored structure changes incompatibly
DRILL_DAYS = 90
REVIEW_DAYS = 90
STALE_SIGNIN_DAYS = 90


from core.num import D, iso as _iso     # noqa: E402,F401  (one copy for every module)


def days_since(iso_ts, today=None):
    if not iso_ts:
        return None
    try:
        d = datetime.fromisoformat(str(iso_ts)[:19]).date()
    except ValueError:
        return None
    return ((today or date.today()) - d).days


# ------------------------------------------------------------------ version numbers
def vtuple(v):
    parts = re.findall(r"\d+", str(v or ""))[:3]
    return tuple(int(p) for p in parts + ["0"] * (3 - len(parts))) if parts else (0, 0, 0)


def older(a, b):
    """True when version a is older than b"""
    return vtuple(a) < vtuple(b)


# ------------------------------------------------------------------ E9 period close
# folder -> (date fields that place the document in a GST period, label)
PERIOD_FOLDERS = {
    "invoices": (("date",), "tax invoice, RA bill or credit note"),
    "payments": (("date",), "receipt"),
    "vendor_bills": (("inv_date", "date"), "vendor bill"),
    "vendor_payments": (("date",), "payment to vendor"),
    "dcs": (("date",), "delivery challan"),
    "vendor_debit_notes": (("date",), "debit note to a vendor"),     # v4.4
}
# fields that may change on a locked document: where its PDF and attached files are kept
EINVOICE = {"tally", "tally_history", "irn", "ack_no", "ack_date", "signed_qr"}                              # what the e-invoice portal gives back, often after the month is closed
TOUCH_OK = EINVOICE | {"pdf", "voucher_pdf", "rv_pdf", "attachments", "files", "att_folder", "so_id", "so_no", "retention_releases"}       # a sales order linked later changes no date or amount


def _doc_period_dates(folder, d):
    fields = PERIOD_FOLDERS[folder][0]
    for f in fields:
        v = _iso((d or {}).get(f))
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            return v
    return ""


def period_block(folder, action, new, disk, lock_upto):
    """None when allowed, else the reason. action: save | delete | touch (new = the fields being set)."""
    if not lock_upto or folder not in PERIOD_FOLDERS:
        return None
    label = PERIOD_FOLDERS[folder][1]
    if action == "touch":
        keys = set((new or {}).keys())
        if all(k in TOUCH_OK or k.endswith("_pdf") for k in keys):
            return None
        new = None
    old_d = _doc_period_dates(folder, disk) if disk else ""
    new_d = _doc_period_dates(folder, new) if new else ""
    hit = [x for x in (old_d, new_d) if x and x <= lock_upto]
    if not hit:
        return None
    when = min(hit)
    verb = {"save": "saved", "delete": "deleted", "touch": "changed"}[action]
    return (f"The books are closed up to {fmt_date(lock_upto)}: a {label} dated {fmt_date(when)} cannot be {verb}. "
            "Date it in an open period, or ask the Owner to reopen it (Accounts › Month-End Closing).")


def fmt_date(iso):
    try:
        return datetime.strptime(_iso(iso), "%Y-%m-%d").strftime("%d-%b-%Y")
    except ValueError:
        return str(iso or "")


def clean_lock_date(v):
    v = _iso(v).strip()
    if not v:
        return ""
    try:
        d = datetime.strptime(v, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("Enter the lock date as YYYY-MM-DD.") from None
    if d >= date.today():
        raise ValueError("The lock date must be in the past: lock a month once its GST return is filed.")
    return d.isoformat()


def month_end(d):
    nxt = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return nxt - timedelta(days=1)


def suggest_lock(today=None):
    """the end of the month before last (GSTR-1 for a month is filed by the 11th of the next one)"""
    t = today or date.today()
    first = t.replace(day=1)
    prev_end = first - timedelta(days=1)
    return (month_end(prev_end) if t.day > 11 else (prev_end.replace(day=1) - timedelta(days=1))).isoformat()


# ------------------------------------------------------------------ F7 read-only switch: which calls change data
# Every call that only reads, by its full name. A call that is not here changes data, so a new one is stopped until it is put on this list.
# Making a backup and noting who has a document open are allowed on purpose.
READS = frozenset("""
access_review ageing_list allowed_moves analytics approvals_pending atlas_projects atlas_settings auth_state backup_due backup_now backup_settings
bank_get bank_list bill_checks bill_from_order bill_from_quote browse_backup_folder browse_folder browse_pdf_folder bulk_pdfs check_color clean_items
compare_order compare_vendor_quotes compute conflicts_list credit_note_from_invoice credit_warning customer_statement customer_view dashboard document_checks
challans_to_inspect data_layout dc_lines debit_note_bills desk_home doc_lineage email_doc email_draft error_log exceptions_now export_bill_pdf export_dc_pdf
export_debit_note_pdf export_grn_pdf export_letter_pdf export_letterhead_pdf export_mir_pdf export_order_pdf export_pdf export_register_csv export_report
export_table export_vendor_po_pdf exports_log folder_guide follow_up_list fy_archive_list get_asset get_bg get_bill get_dc get_debit_note get_grn
get_lead get_letter get_letterhead get_mir get_order get_quote get_series get_template get_tender get_vendor_bill get_vendor_doc get_vendor_payment handoffs
hsn_search hsn_status init invoice_from_proforma list_backups list_bills list_dcs list_debit_notes list_grns list_leads list_letter_links
list_letter_types list_letters list_master list_mirs list_orders list_quotes list_roles list_templates list_tenders list_users list_vendor_bills
list_vendor_docs list_vendor_payments lock master_dup_check master_import_read master_owners measures new_bill new_dc new_debit_note new_grn new_mir measure_lines print_parts
new_letter new_order new_quote new_vendor_bill new_vendor_doc new_vendor_payment open_atlas_folder open_attachment open_backup_folder open_bills
open_data_folder open_link open_lock open_order_folder open_pdf open_vbill_file open_vendor_file open_vendor_folder order_from_quote
order_lines_for_billing order_lines_for_purchase order_progress order_view p2p_overview payables_summary pdf_copy_settings period_status
pos_for_vendor_bill pos_to_receive preview_letter preview_pdf preview_series price_history privacy_info product_search project_get project_list
ra_preview read_audit readonly_status release_lock release_status reminder report_list run_report search_all serial_list sign_in sign_out
status_glossary statutory_settings suggest_hsn team_backup_settings tint_title_bar upgrade_check v44_due validate_gstin vendor_doc_from_order
vendor_lookup vendor_open_bills vendor_po_checks win_ctl win_edge win_frame win_info win_move
""".split())


def is_write(name, need):
    return need is not None and name not in READS


# ------------------------------------------------------------------ F3 access review
def last_sign_ins(audit_folder):
    """user id -> newest sign-in time, read from the audit files (one per person per month, newest first)"""
    out = {}
    if not os.path.isdir(audit_folder):
        return out
    files = sorted((f for f in os.listdir(audit_folder) if f.endswith(".jsonl")), key=lambda f: f[-13:-6], reverse=True)
    for fn in files:
        uid = fn[:-14]
        if uid in out:
            continue
        try:
            with open(os.path.join(audit_folder, fn), encoding="utf-8") as f:
                for ln in f:
                    if '"sign_in"' not in ln:
                        continue
                    try:
                        r = json.loads(ln)
                    except ValueError:
                        continue
                    if r.get("action") == "sign_in" and r.get("t", "") > out.get(uid, ""):
                        out[uid] = r["t"]
        except OSError as _e:
            __import__('core.storage', fromlist=['log_storage']).log_storage(f"core/v43.py: {type(_e).__name__}: {_e}")
            continue
    return out


def access_rows(team, signins, role_label, sod, today=None):
    rows, flags = [], []
    admins = 0
    for u in team:
        roles = u.get("roles") or []
        active = u.get("active", True)
        last = signins.get(u.get("id"), "")
        age = days_since(last, today)
        notes = []
        if active and (age is None or age > STALE_SIGNIN_DAYS):
            notes.append("No sign-in for over 90 days: make inactive if the person has left" if age else "Never signed in")
        conf = sod(roles) if active and "admin" not in roles else []     # Admin holds every duty by design
        if conf:
            notes.append("Conflicting duties: " + "; ".join(conf))
        if active and "admin" in roles:
            admins += 1
        rows.append({"id": u.get("id"), "name": u.get("name") or "", "username": u.get("username") or "",
                     "email": u.get("email") or "", "active": bool(active), "roles": [role_label(r) for r in roles if r != "deputy"],
                     "last_sign_in": last, "days": age, "pcs": len(u.get("pcs") or []), "notes": notes})
    if admins > 3:
        flags.append(f"{admins} people are Admin. Keep Admin to the few who manage Apex.")
    if admins == 0:
        flags.append("No active Admin.")
    rows.sort(key=lambda r: (not r["active"], -(r["days"] if r["days"] is not None else 10 ** 6)))
    return rows, flags


# ------------------------------------------------------------------ F4 privacy
PRIVACY = [
    {"what": "Customer contact person: name, designation, phone, email", "where": "Customers list, quotations, orders, bills",
     "why": "To send quotations, documents and payment reminders", "keep": "While the customer is active, then as long as the documents that carry it (8 years)"},
    {"what": "Lead contacts: name, designation, phone, email, and notes of calls and meetings", "where": "Leads & Pipeline",
     "why": "To follow up an enquiry", "keep": "While the lead is open, then as long as sales history is needed (8 years)"},
    {"what": "Vendor contact person: name, phone, email", "where": "Vendors list, RFQs, POs",
     "why": "To send RFQs and purchase orders", "keep": "While the vendor is active, then as long as the documents that carry it (8 years)"},
    {"what": "Vendor bank account, IFSC and PAN", "where": "Vendors list", "why": "Vendor payments and TDS deduction",
     "keep": "While the vendor is active"},
    {"what": "Staff profile: name, username, role, last sign-in, and the tasks assigned", "where": "Users, My Workspace, Team Tasks",
     "why": "For sign-in and audit trail", "keep": "While the person works for VijethaArc; inactive profiles are kept with the audit log"},
    {"what": "Audit log: who signed in, saved, issued, exported, on which PC and when", "where": "Audit log on the main PC",
     "why": "Control and audit", "keep": "8 years"},
    {"what": "Call notes about customers", "where": "Customer Timeline", "why": "Follow-up of sales",
     "keep": "While the customer is active"},
]
CONTACT_FIELDS = {"customer": ("contact", "designation", "phone", "email"), "vendor": ("contact", "phone", "email")}


# ------------------------------------------------------------------ G2 errors
def parse_error_files(folder, since="", limit=300):
    rows = []
    if not os.path.isdir(folder):
        return rows
    for fn in os.listdir(folder):
        if not fn.endswith(".jsonl"):
            continue
        try:
            with open(os.path.join(folder, fn), encoding="utf-8") as f:
                for ln in f:
                    try:
                        r = json.loads(ln)
                    except ValueError:
                        continue
                    if since and r.get("t", "") <= since:
                        continue
                    rows.append(r)
        except OSError as _e:
            __import__('core.storage', fromlist=['log_storage']).log_storage(f"core/v43.py: {type(_e).__name__}: {_e}")
            continue
    rows.sort(key=lambda r: r.get("t", ""), reverse=True)
    return rows[:limit]


# ------------------------------------------------------------------ P9 statutory checks
def einvoice_block(kind, tally, cfg):
    if not cfg.get("einvoice_on") or kind not in ("invoice", "ra_bill", "credit_note"):
        return None
    if not str((tally or {}).get("irn") or "").strip():
        return ("E-invoicing is on: enter the IRN from the e-invoice portal before issuing this "
                f"{'credit note' if kind == 'credit_note' else 'bill'}.")
    return None


def eway_block(dc, cfg):
    if not cfg.get("eway_on"):
        return None
    limit = D(cfg.get("eway_limit") or "50000")
    val = D(dc.get("total_value"))
    if val > limit and not str(dc.get("eway_bill") or "").strip():
        return (f"This challan's goods are worth ₹ {val:,.2f}, above the e-way bill limit of ₹ {limit:,.0f}: "
                "enter the e-way bill number before issuing it.")
    return None


# ------------------------------------------------------------------ E11 master data
def _norm_name(s):
    s = re.sub(r"[^a-z0-9 ]", " ", str(s or "").lower())
    s = re.sub(r"\b(m s|ms|messrs|pvt|private|ltd|limited|llp|the|india|co|company|and)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def near_duplicates(kind, rec, others):
    out = []
    name_f = "desc" if kind == "product" else "name"
    me = _norm_name(rec.get(name_f))
    g = str(rec.get("gstin") or "").upper().strip()
    for o in others:
        if o.get("id") and o.get("id") == rec.get("id"):
            continue
        og = str(o.get("gstin") or "").upper().strip()
        if g and og == g:
            out.append(f"Same GSTIN as '{o.get(name_f)}'.")
            continue
        on = _norm_name(o.get(name_f))
        if me and on and me != on and difflib.SequenceMatcher(None, me, on).ratio() >= 0.88:
            out.append(f"Very like '{o.get(name_f)}'.")
        elif me and on and me == on:
            out.append(f"Same name as '{o.get(name_f)}' once punctuation and 'Pvt Ltd' are ignored.")
    return out[:5]


# ------------------------------------------------------------------ F6 sync conflict copies
def conflict_groups(folder_path):
    """files in one _data folder whose name is not <id>.json, grouped with the main file of the same id"""
    if not os.path.isdir(folder_path):
        return []
    files = [f for f in os.listdir(folder_path) if f.lower().endswith(".json") and not f.startswith(".~")]
    by_id = {}
    for fn in files:
        try:
            with open(os.path.join(folder_path, fn), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            by_id.setdefault("?" + fn, []).append({"file": fn, "unreadable": True})
            continue
        did = d.get("id") if isinstance(d, dict) else None
        if not did:
            continue
        if not isinstance(did, str):                             # damaged: it is listed, and does not stop the list
            by_id.setdefault("?" + fn, []).append({"file": fn, "unreadable": True})
            continue
        by_id.setdefault(did, []).append({"file": fn, "version": d.get("version", 0), "updated_by": d.get("updated_by", ""),
                                          "updated_at": d.get("updated_at", ""), "status": d.get("status", ""),
                                          "doc_no": d.get("doc_no") or d.get("quote_no") or d.get("name") or d.get("desc") or "",
                                          "main": fn == f"{did}.json"})
    out = []
    for did, cps in by_id.items():
        if did.startswith("?"):
            out.append({"id": "", "copies": cps, "unreadable": True})
        elif len(cps) > 1 or not cps[0]["main"]:
            cps.sort(key=age, reverse=True)
            out.append({"id": did, "copies": cps})
    return out


# ------------------------------------------------------------------ G3 data layout and archive
LAYOUT_DOC = """COMPASS DATA LAYOUT (schema {schema})
=====================================
Written by Apex {version} on {when}. Every document is one UTF-8 JSON file in a "_data" folder, named <id>.json.
Files are written whole (a temporary file, then an atomic rename), never edited in place.

Common fields on every document
  id            32 hex characters, never reused
  version       1, 2, 3 ... (+1 on every save; a save from an older copy is refused)
  schema        the layout version of the file (missing = 1)
  created_at / created_by, updated_at / updated_by    ISO date-time and the person's name
  status, status_history[]                            current status and who moved it, when
  entity_id                                           which company
  date                                                the document date (YYYY-MM-DD)
  doc_no                                              the number on the document 
  items[]       lines: type (item | section), line_id, desc, make, model, hsn, qty, unit, rate, disc_pct, gst_pct
  totals        taxable, cgst, sgst, igst, grand_total (strings, 2 decimals)

Collections (folder: what is in it)
{folders}

Links between documents
  quotation -> sales order (quote_id), order -> vendor PO (so_id), order -> challan (so_id), vendor PO -> GRN (po_id),
  order -> proforma / invoice / RA bill (so_id), invoice -> credit note (inv_id), receipt -> invoices (allocations[].doc_id),
  vendor bill -> PO (po_id), vendor payment -> vendor bills (allocations[].bill_id)

Settings: _System/settings/<name>.json      Counters: _System/counters      Audit: _System/audit/<user>-<YYYY-MM>.jsonl
Errors: _System/logs/errors-<PC>.jsonl      Bank statements: _System/bank/<id>.json
Atlas link: see the contract file written in the Atlas folder (C4 E12).
"""


def layout_text(layout, version, folders_help):
    lines = []
    for k, v in layout.items():
        lines.append(f"  {v:<48} {folders_help.get(k, '')}")
    return LAYOUT_DOC.format(schema=SCHEMA, version=version, when=datetime.now().isoformat(timespec="minutes"),
                             folders="\n".join(lines))


FINAL = {"Issued", "Cancelled", "Won", "Lost", "Closed", "Revised", "Delivered", "Received", "Paid", "Recorded",
         "Booked", "Expired", "Completed"}


def fy_of(iso):
    try:
        d = datetime.strptime(_iso(iso), "%Y-%m-%d").date()
    except ValueError:
        return ""
    y = d.year if d.month >= 4 else d.year - 1
    return f"{y}-{str(y + 1)[2:]}"


# ------------------------------------------------------------------ P8 ageing
def late_pos(pos, today=None):
    t = (today or date.today()).isoformat()
    out = []
    for p in pos:
        if p.get("kind", "vendor_po") != "vendor_po":
            continue
        if p.get("status") not in ("Issued", "Accepted", "Partly delivered"):
            continue
        due = _iso(p.get("delivery_date"))
        if not due or due >= t:
            continue
        out.append({"id": p.get("id"), "doc_no": p.get("doc_no") or "", "vendor": (p.get("vendor") or {}).get("name") or "",
                    "due": due, "days_late": (date.fromisoformat(t) - date.fromisoformat(due)).days,
                    "status": p.get("status"), "so_no": p.get("so_no") or "", "owner": p.get("created_by") or ""})
    out.sort(key=lambda r: -r["days_late"])
    return out


# ------------------------------------------------------------------ E10 bank reconciliation
_HDR = {
    "date": ("txn date", "transaction date", "value date", "date", "tran date", "posting date"),
    "text": ("narration", "description", "particulars", "remarks", "details", "transaction details"),
    "ref": ("chq", "cheque", "ref", "reference", "utr", "instrument"),
    "debit": ("debit", "withdrawal", "withdrawals", "dr amount", "amount dr", "paid out"),
    "credit": ("credit", "deposit", "deposits", "cr amount", "amount cr", "paid in"),
    "amount": ("amount",),
    "drcr": ("dr/cr", "cr/dr", "type", "dr / cr"),
}


def read_table(filename, data):
    name = (filename or "").lower()
    if name.endswith((".xlsx", ".xlsm")):
        import openpyxl
        from .importer import check_zip
        check_zip(data)
        wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        try:
            return [list(r) for r in wb[wb.sheetnames[0]].iter_rows(values_only=True, max_row=20000, max_col=40)]
        finally:
            wb.close()
    if name.endswith(".xls"):
        raise ValueError("Save the statement as .xlsx or .csv first (Excel: File › Save As).")
    text = None
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [list(r) for r in csv.reader(io.StringIO(text), dialect)]


def _cell(v):
    return "" if v is None else (v if isinstance(v, (datetime, date)) else str(v).strip())


def _find_header(rows):
    for i, r in enumerate(rows[:40]):
        cells = [str(_cell(c)).lower() for c in r]
        m = {}
        for key, names in _HDR.items():
            for j, c in enumerate(cells):
                if not c or j in m.values():
                    continue
                if any(c == n or c.startswith(n) or n in c for n in names):
                    if key in ("amount", "debit", "credit") and re.search(r"balance|opening|closing", c) or key == "amount" and ("debit" in c or "credit" in c):
                        continue
                    m.setdefault(key, j)
                    break
        if "date" in m and ("debit" in m or "credit" in m or "amount" in m):
            return i, m
    return None, {}


_DATE_FMTS = ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y", "%Y-%m-%d", "%d-%b-%Y", "%d %b %Y",
              "%d-%b-%y", "%d %b %y", "%d/%b/%Y")


def parse_date(v):
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    s = str(v or "").strip()[:20]
    s = re.sub(r"\s+\d{1,2}:\d{2}(:\d{2})?.*$", "", s)
    for f in _DATE_FMTS:
        try:
            return datetime.strptime(s, f).date().isoformat()
        except ValueError:
            continue
    return ""


def parse_statement(rows):
    """rows: the sheet as a list of lists -> statement lines, or raises ValueError"""
    hi, m = _find_header(rows)
    if hi is None:
        raise ValueError("No header row found. The statement needs a Date column and Debit / Credit (or Amount) columns.")
    out = []
    for r in rows[hi + 1:]:
        g = lambda k, r=r: _cell(r[m[k]]) if k in m and m[k] < len(r) else ""   # noqa: E731
        dt = parse_date(g("date"))
        if not dt or re.match(r"\s*(opening|closing)\s+balance|\s*balance\s+(brought|carried)|\s*[bc]/f\b", str(g("text")), re.I):
            continue                                     # a balance is not a payment
        dr, cr = D(g("debit")), D(g("credit"))
        dr, cr = max(dr, 0) + max(-cr, 0), max(cr, 0) + max(-dr, 0)      # a withdrawal of -500 is money that came back
        if "amount" in m and not dr and not cr:
            tail = re.search(r"(?i)\s*\b(dr|cr)\.?\s*$", str(g("amount")))      # 1,250.00 DR
            a = D(str(g("amount"))[:tail.start()]) if tail else D(g("amount"))
            side = str(g("drcr") or (tail and tail[1]) or "").lower()
            if a < 0 or side.startswith("d"):
                dr = abs(a)
            else:
                cr = abs(a)
        if not dr and not cr:
            continue
        out.append({"n": len(out) + 1, "date": dt, "text": str(g("text"))[:240], "ref": str(g("ref"))[:60],
                    "debit": f"{dr:.2f}" if dr else "", "credit": f"{cr:.2f}" if cr else "", "match": None})
    if not out:
        raise ValueError("No transactions found under the header row.")
    return out


def _refs_in(text):
    return {t for t in re.findall(r"[A-Z0-9]{6,}", str(text or "").upper())}


def match_lines(lines, receipts, vpays, window=7, taken=None):
    """auto-match each line not yet matched: credits to receipts, debits to payments to vendors; same amount,
    dates within the window, a reference seen in the narration wins, then the nearest date"""
    taken = set(taken or ())
    for ln in lines:
        if ln.get("match"):
            taken.add((ln["match"]["kind"], ln["match"]["id"]))
    pools = {"receipt": [r for r in receipts if r.get("status") != "Cancelled"],
             "vendor_payment": [p for p in vpays if p.get("status") not in ("Cancelled", "Draft")]}
    made = 0
    for ln in lines:
        if ln.get("match"):
            continue
        kind = "receipt" if ln.get("credit") else "vendor_payment"
        amt = D(ln.get("credit") or ln.get("debit"))
        try:
            ld = date.fromisoformat(ln["date"])
        except ValueError:
            continue
        best, score = None, None
        refs = _refs_in(ln.get("text")) | _refs_in(ln.get("ref"))
        for d in pools[kind]:
            if (kind, d.get("id")) in taken or D(d.get("amount")) != amt:
                continue
            try:
                gap = abs((date.fromisoformat(_iso(d.get("date"))) - ld).days)
            except ValueError:
                continue
            if gap > window:
                continue
            dref = str(d.get("ref") or "").upper().replace(" ", "")
            hit = bool(dref and len(dref) >= 6 and (dref in refs or any(dref in r or r in dref for r in refs if len(r) >= 6)))
            sc = (0 if hit else 1, gap)
            if score is None or sc < score:
                best, score = d, sc
        if best:
            party = (best.get("customer") or best.get("vendor") or {}).get("name") or ""
            ln["match"] = {"kind": kind, "id": best["id"], "doc_no": best.get("doc_no") or best.get("rv_no") or "",
                           "party": party, "date": _iso(best.get("date")), "how": "auto" + (" (reference)" if score[0] == 0 else "")}
            taken.add((kind, best["id"]))
            made += 1
    return made


def rec_summary(stmt, receipts, vpays):
    lines = stmt.get("lines") or []
    lo = min((ln["date"] for ln in lines), default="")
    hi = max((ln["date"] for ln in lines), default="")
    matched = {(ln["match"]["kind"], ln["match"]["id"]) for ln in lines if ln.get("match")}
    un_lines = [ln for ln in lines if not ln.get("match")]
    in_range = lambda d: lo <= _iso(d.get("date")) <= hi   # noqa: E731
    un_rec = [r for r in receipts if r.get("status") != "Cancelled" and in_range(r) and ("receipt", r["id"]) not in matched]
    un_pay = [p for p in vpays if p.get("status") not in ("Cancelled", "Draft") and in_range(p) and ("vendor_payment", p["id"]) not in matched]
    row = lambda k, d: {"kind": k, "id": d["id"], "doc_no": d.get("doc_no") or "", "date": _iso(d.get("date")),   # noqa: E731
                        "party": (d.get("customer") or d.get("vendor") or {}).get("name") or "", "amount": str(d.get("amount") or "0"),
                        "ref": d.get("ref") or ""}
    return {"from": lo, "to": hi, "lines": len(lines), "matched": len(lines) - len(un_lines),
            "unmatched_lines": len(un_lines),
            "credits": f"{sum((D(ln.get('credit')) for ln in lines), Decimal(0)):.2f}",
            "debits": f"{sum((D(ln.get('debit')) for ln in lines), Decimal(0)):.2f}",
            "receipts_not_in_bank": [row("receipt", r) for r in un_rec],
            "payments_not_in_bank": [row("vendor_payment", p) for p in un_pay]}
