"""v2.17 The link between Apex and Atlas (UNT's project, asset and expense app).

Neither app writes the other's files, and no file has two writers (decisions C1-C4, December 2026).

  Apex's own folder      Atlas reads it (view-only), never writes. Apex adds one small file,
                            _System/atlas_contract.json, stating the layout version (C2).
  the hand-off folder       a shared the office network folder (a setting on each PC; by default "_Atlas link" inside
                            the Apex folder). Two files:
      atlas_out.json        written ONLY by Atlas: its project list and its requests to Apex.
      compass_out.json      written ONLY by Apex: what happened to each request. Apex keeps each request's
                            state in its own folder (_System/handoffs/<id>.json) and rewrites this file from them,
                            whole and atomically, so a PC that writes it late cannot lose another PC's answer.

atlas_out.json  (format 1)
  {"format": 1, "app": "Atlas", "written_at": "2026-12-09T10:00:00+05:30",
   "projects": [{"code": "PRJ-001", "name": "NIMS Expansion BMS", "entity_id": "TS", "status": "Open",
                 "sales_orders": ["VA/SO/26-27/004"], "site": "Hyderabad"}],
   "requests": [{"id": "HO-0001", "type": "variation" | "bill" | "material",
                 "project": "PRJ-001", "so_no": "VA/SO/26-27/004", "entity_id": "TS",
                 "title": "Extra 12 detectors, Block B", "note": "",
                 "requested_by": "ravi.k", "requested_by_name": "Ravi Kumar", "requested_at": "2026-12-09T09:30:00+05:30",
                 "lines": [{"desc": "Multi sensor detector", "qty": "12", "unit": "Nos", "rate": "2450", "hsn": "8531",
                            "gst_pct": "18", "make": "Notifier", "model": "FSP-951"}],
                 "bill_kind": "proforma" | "invoice" | "ra_bill",       (bill only; default invoice)
                 "milestone": "Panel commissioning", "milestone_pct": "20"}]}   (bill only)

compass_out.json  (format 1)
  {"format": 1, "app": "Apex", "compass_version": "2.17.0", "written_at": "...",
   "requests": {"HO-0001": {"status": "New" | "Accepted" | "Done" | "Declined", "by": "Nikhil Viswanath",
                            "at": "...", "reason": "", "doc_kind": "quote", "doc_id": "...", "doc_no": "VA/QT/26-27/014",
                            "doc_status": "Sent", "history": [{"status": "Accepted", "by": "...", "at": "..."}]}}}
"""
import json
import hashlib
import os
import time
import uuid
from datetime import date, datetime, timedelta

FORMAT = 1
CONTRACT_FILE = ("_System", "atlas_contract.json")
ATLAS_FILE = "atlas_out.json"
COMPASS_FILE = "compass_out.json"
DEFAULT_DIR = "_Atlas link"
STATE_DIR = ("_System", "handoffs")

TYPES = {
    "variation": {"label": "Variation needs a quotation", "goes_to": "Sales", "area": "quote", "doc": "quote",
                  "opens": "a draft quotation, lines filled in, linked to the sales order"},
    "bill": {"label": "Milestone reached, ready to bill", "goes_to": "Accounts", "area": "invoice", "doc": "bill",
             "opens": "a draft proforma, tax invoice or RA bill for the milestone"},
    "material": {"label": "Material needed at site", "goes_to": "Purchase", "area": "po", "doc": "vendor_po",
                 "opens": "a draft vendor PO with the lines, linked to the sales order; choose the vendor and rates"},
}
STATUSES = ("New", "Accepted", "Done", "Declined")
# the document counts as done once it has left draft (a quotation sent, a bill issued, an RFQ sent)
DONE_AT = {"quote": ("Sent", "Under Negotiation", "On Hold", "Expired", "Won", "Lost"),
           "proforma": ("Issued",), "invoice": ("Issued",), "ra_bill": ("Issued",),
           "vendor_po": ("Issued", "Accepted", "Partly delivered", "Delivered", "Closed")}


def contract(version, root_layout):
    """what Atlas may rely on in Apex's folder; the format number goes up when a field Atlas reads moves"""
    return {"format": FORMAT, "app": "Apex", "compass_version": version,
            "written_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "layout": root_layout,
            "files": {"users": "_System/users.json (username, name, active, roles, apps, pin hash)",
                      "entities": "_System/settings/entities.json", "handoff_state": "_System/handoffs/<request id>.json"},
            "handoff": {"atlas_writes": ATLAS_FILE, "compass_writes": COMPASS_FILE, "format": FORMAT},
            "note": "The previous layout stays readable for one more Apex release after any change."}


def read_json(path, tries=3, wait=0.4):
    """a file caught mid-sync is retried; returns (data, error)"""
    last = ""
    for i in range(tries):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f), ""
        except FileNotFoundError:
            return None, ""
        except (OSError, ValueError) as e:
            last = str(e)
            time.sleep(wait * (i + 1))
    return None, f"Could not read {os.path.basename(path)}: {last}"


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.~{os.getpid()}-{uuid.uuid4().hex[:8]}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
        os.replace(tmp, path)
    finally:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass


def _s(v, n=300):
    return ("" if v is None else str(v)).strip()[:n]


def _num(v):
    try:
        return 0 <= float(str(v).replace(",", "")) < 1e13        # not inf, and not a figure nobody has
    except ValueError:
        return False


def load_atlas(folder):
    """Atlas's file, checked: {"found", "ok", "written_at", "projects", "requests", "problems"}"""
    out = {"found": False, "ok": False, "written_at": "", "projects": [], "requests": [], "problems": [], "folder": folder}
    data, err = read_json(os.path.join(folder, ATLAS_FILE))
    if err:
        out["problems"].append(err)
        return out
    if data is None:
        return out
    out["found"] = True
    if not isinstance(data, dict):
        out["problems"].append(f"{ATLAS_FILE} is not in the agreed format.")
        return out
    try:
        fmt = int(str(data.get("format")).strip())
    except ValueError:
        out["problems"].append(f"{ATLAS_FILE} has no format number, so it cannot be imported.")
        return out
    if fmt < 1:
        out["problems"].append(f"{ATLAS_FILE} has no format number, so it cannot be imported.")
        return out
    if fmt > FORMAT:
        out["problems"].append(f"{ATLAS_FILE} is format {fmt}; this Apex reads format {FORMAT}. Update Apex.")
        return out
    for k in ("projects", "requests"):
        if data.get(k) is not None and not isinstance(data.get(k), list):
            out["problems"].append(f"{ATLAS_FILE}: \"{k}\" is not a list, so it was ignored.")
    out["written_at"] = _s(data.get("written_at"), 40)
    codes = set()
    for p in (data.get("projects") if isinstance(data.get("projects"), list) else []):
        if not isinstance(p, dict) or not _s(p.get("code")):
            out["problems"].append("A project without a code was skipped.")
            continue
        if _s(p.get("code"), 40) in codes:
            out["problems"].append(f"Project {_s(p.get('code'), 40)} is listed twice; the first one is used.")
            continue
        codes.add(_s(p.get("code"), 40))
        out["projects"].append({"code": _s(p.get("code"), 40), "name": _s(p.get("name"), 120), "entity_id": _s(p.get("entity_id"), 20),
                                "status": "Closed" if _s(p.get("status")).lower() == "closed" else "Open",
                                "sales_orders": [_s(x, 60) for x in (p.get("sales_orders") if isinstance(p.get("sales_orders"), list) else []) if _s(x)],
                                "site": _s(p.get("site"), 120)})
    seen = set()
    for r in (data.get("requests") if isinstance(data.get("requests"), list) else []):
        if not isinstance(r, dict):
            continue
        rid, typ = _s(r.get("id"), 60), _s(r.get("type"), 20)
        if not rid or typ not in TYPES or rid in seen:
            out["problems"].append(f"Request {rid or '(no id)'} was skipped: " +
                                   ("the same id twice." if rid in seen else "no id or an unknown type."))
            continue
        seen.add(rid)
        lines, bad = [], False
        for ln in (r.get("lines") if isinstance(r.get("lines"), list) else []):
            if isinstance(ln, dict) and _s(ln.get("desc")):
                x = {k: _s(ln.get(k), 2000 if k == "desc" else 60) for k in
                     ("desc", "qty", "unit", "rate", "hsn", "gst_pct", "make", "model")}
                for k in ("qty", "rate", "gst_pct"):
                    x[k] = x[k].replace(",", "").rstrip("%").strip()
                    if x[k] and not _num(x[k]):
                        x[k], bad = "", True
                lines.append(x)
        if bad:
            out["problems"].append(f"Request {rid}: a quantity, rate or GST % was not a number and was left blank.")
        pct = _s(r.get("milestone_pct"), 10).rstrip("%").strip()
        if pct and not _num(pct):
            out["problems"].append(f"Request {rid}: milestone % \"{pct}\" is not a number and was ignored.")
            pct = ""
        out["requests"].append({"id": rid, "type": typ, "project": _s(r.get("project"), 40), "so_no": _s(r.get("so_no"), 60),
                                "entity_id": _s(r.get("entity_id"), 20), "title": _s(r.get("title"), 200), "note": _s(r.get("note"), 1000),
                                "requested_by": _s(r.get("requested_by"), 60).lower(), "requested_by_name": _s(r.get("requested_by_name"), 80),
                                "requested_at": _s(r.get("requested_at"), 40), "lines": lines,
                                "bill_kind": _s(r.get("bill_kind"), 20) if _s(r.get("bill_kind")) in ("proforma", "invoice", "ra_bill") else "invoice",
                                "milestone": _s(r.get("milestone"), 200), "milestone_pct": pct,
                                "amount": _s(r.get("amount"), 30)})
    out["ok"] = True
    return out


def project_index(projects):
    """sales order no. -> the projects that name it"""
    idx = {}
    for p in projects:
        for so in p["sales_orders"]:
            idx.setdefault(so, []).append(p)
    return idx


def project_for(doc, idx, by_code):
    """the project a document belongs to: its own (picked or kept from the day it was issued), else its sales
    order's when exactly one project names that order. Returns (project or None, how)."""
    own = (doc.get("project") or "").strip()
    if own:
        return by_code.get(own) or {"code": own, "name": "", "status": "Unknown", "entity_id": doc.get("entity_id") or ""}, "set"
    so = doc.get("so_no") or (doc.get("doc_no") if doc.get("kind") == "order" else "")
    hits = idx.get(so) or []
    if len(hits) == 1:
        return hits[0], "order"
    return None, "several" if len(hits) > 1 else "none"


def state_path(root, rid):
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in rid)[:80]
    if safe != rid:     # "HO/1" and "HO_1" must not share a file
        old = os.path.join(root, *STATE_DIR, safe + "-" + hashlib.sha1(rid.encode("utf-8")).hexdigest()[:8] + ".json")  # noqa: S324
        if os.path.exists(old):           # kept by a version before v5.2.1
            return old
        safe += "-" + hashlib.sha256(rid.encode("utf-8")).hexdigest()[:8]
    return os.path.join(root, *STATE_DIR, safe + ".json")


def working_days_since(at, today=None):
    try:
        d = date.fromisoformat((at or "")[:10])
    except ValueError:
        return 0
    today = today or date.today()
    if d >= today:
        return 0
    weeks, rest = divmod((today - d).days, 7)            # Monday to Saturday are working days
    return weeks * 6 + sum((d + timedelta(days=k)).weekday() < 6 for k in range(1, rest + 1))


# ------------------------------------------------------------------ report (registered with core.reports)
def _no_project_report(data, p):
    """C1: vendor POs, vendor bills and customer bills of the last 90 days with neither a sales order nor a project"""
    from . import reports as R
    at = data.get("atlas") or {}
    since = (date.today() - timedelta(days=90)).isoformat()
    rows = []
    srcs = [("vendor_po", "Vendor PO", d, (d.get("vendor") or {}).get("name")) for d in data.get("pos") or []] + \
        [("vendor_bill", "Vendor bill", d, (d.get("vendor") or {}).get("name")) for d in data.get("vbills") or []] + \
        [(d.get("kind"), {"invoice": "Tax invoice", "ra_bill": "RA bill", "credit_note": "Credit note"}.get(d.get("kind"), "Bill"),
          d, (d.get("customer") or {}).get("name")) for d in data.get("bills") or []]
    for kind, label, d, party in srcs:
        if d.get("status") == "Cancelled" or (d.get("date") or "") < since:
            continue
        if p.get("entity") and d.get("entity_id") != p["entity"]:
            continue
        if d.get("so_id") or d.get("so_no") or (d.get("project") or "").strip():
            continue
        rows.append({"what": label, "doc_no": d.get("doc_no") or "(draft)", "date": d.get("date") or "", "party": party or "",
                     "amount": (d.get("totals") or {}).get("grand_total") or "0", "status": d.get("status") or "Draft",
                     "_open": (kind, d["id"])})
    rows.sort(key=lambda r: r["date"], reverse=True)
    c = R._col
    note = "Last 90 days. Open each one and select its project (or raise it from the sales order)." if at.get("ok") else \
        "Atlas's project list is not found yet (Settings › Atlas Link), so no project can be picked."
    return {"columns": [c("what", "Document"), c("doc_no", "No."), c("date", "Date", "date"), c("party", "Customer / vendor"),
                        c("amount", "Amount", "money"), c("status", "Status")], "rows": rows,
            "totals": R._sum(rows, ["amount"]), "note": note}


def register_reports():
    from . import reports as R
    k = "no_project"
    if k not in R.RUN:
        R.REPORTS.append((k, "Documents Without a Project", "Vendor POs and bills with neither a sales order nor a project"))
        R.REPORT_LABEL[k] = "Documents Without a Project"
        R.RUN[k] = _no_project_report


register_reports()
