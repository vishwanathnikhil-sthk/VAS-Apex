"""
Material inspection request, MIR (1.2.9): material sent on a delivery challan is offered to the customer or the consultant, who
accepts it, accepts it with comments, or rejects it, item by item and as a whole. Pure functions, no file access.
Status: Draft -> Issued (sent for inspection) -> Inspected (the result of the signed copy is entered), or Cancelled.
"""
from datetime import date
from itertools import zip_longest

from core.logistics import _party
from core.orders import D, _n

MIR_STATUSES = ["Draft", "Issued", "Inspected", "Cancelled"]
MIR_RESULTS = ("Accepted", "Accepted with comments", "Rejected")
MIR_PAPERS = ("Delivery challan", "Approved material submittal", "Data sheet", "Test certificate", "Warranty certificate", "Packing list")
_TEXTS = ("so_id", "so_no", "dc_id", "dc_no", "cust_po_no", "cust_po_date", "subject", "kept_at", "inspect_on", "inspect_time", "site_contact", "notes", "entity_id")


def from_challan(dc, order=None):
    """A new request with the lines of the challan"""
    order = order or {}
    contact = ", ".join(x for x in (dc.get("contact_person"), dc.get("contact_phone")) if x)
    m = {"id": None, "kind": "mir", "doc_no": "", "status": "Draft", "date": date.today().isoformat(), "dc_id": dc.get("id") or "", "dc_no": dc.get("doc_no") or "",
         "so_id": dc.get("so_id") or "", "so_no": dc.get("so_no") or "", "cust_po_no": dc.get("cust_po_no") or order.get("cust_po_no") or "", "cust_po_date": order.get("cust_po_date") or "",
         "subject": order.get("subject") or "", "customer": dc.get("customer"), "entity_id": dc.get("entity_id") or "", "kept_at": " ".join(str(dc.get("ship_to") or "").split()), "inspect_on": "", "inspect_time": "",
         "site_contact": contact, "documents": ["Delivery challan"], "notes": "", "items": [dict(it, remarks="") for it in dc.get("items") or [] if it.get("type") != "section" and D(it.get("qty")) > 0], "version": 0}
    return clean(m)


def clean(m):
    m["kind"] = "mir"
    m["customer"] = _party(m.get("customer"))
    for k in _TEXTS:
        m[k] = str(m.get(k) or "").strip()[:2000]
    papers = m.get("documents")
    m["documents"] = [str(x)[:80] for x in papers if isinstance(x, str) and x.strip()][:20] if isinstance(papers, list) else []
    m["items"] = [{"type": "item", "so_line": str(it.get("so_line") or ""), "desc": str(it.get("desc") or ""), "make": str(it.get("make") or ""), "model": str(it.get("model") or ""), "unit": str(it.get("unit") or "Nos"),
                   "qty": _n(max(D(it.get("qty")), D(0))), "serials": it.get("serials") if isinstance(it.get("serials"), list) else [], "remarks": str(it.get("remarks") or "")[:500],
                   "result": it.get("result") if it.get("result") in MIR_RESULTS else ""} for it in m.get("items") or [] if isinstance(it, dict) and it.get("type") != "section"]
    m["total_qty"] = _n(sum((D(i["qty"]) for i in m["items"]), D(0)))
    return m


def checks(m, dc, others):
    """what stops a request being issued. others: the other requests of the same challan"""
    out = []
    lines = [i for i in m.get("items") or [] if D(i.get("qty")) > 0]
    if not lines:
        out.append("Enter a quantity on at least one item.")
    if not m.get("inspect_on"):
        out.append("Enter the date of inspection.")
    elif m["inspect_on"] < str(m.get("date") or ""):
        out.append("The date of inspection cannot be before the date of the request.")
    if not dc or dc.get("status") not in ("Issued", "Delivered"):
        return [*out, "The delivery challan must be issued first."]
    if str(m.get("date") or "") < str(dc.get("date") or ""):
        out.append(f"The date of the request cannot be before the date of challan {dc.get('doc_no') or ''}.")
    return out + too_much(m, dc, others)


def _key(it):
    return it.get("so_line") or "", it.get("desc") or ""


def left(dc, requests):
    """line of the challan -> quantity that no issued request covers. Rejected material may be offered again, so it does not count."""
    out: dict = {}
    for it in dc.get("items") or []:
        if it.get("type") != "section":
            out[_key(it)] = out.get(_key(it), D(0)) + D(it.get("qty"))
    for r in requests:
        if r.get("status") in ("Issued", "Inspected"):
            for it in r.get("items") or []:
                if it.get("result") != "Rejected":
                    out[_key(it)] = out.get(_key(it), D(0)) - D(it.get("qty"))
    return out


def too_much(m, dc, others):
    """the items of a request that are more than the challan has left for it"""
    out, room = [], left(dc, others)
    for it in m.get("items") or []:
        if D(it.get("qty")) > 0 and it.get("result") != "Rejected":
            room[_key(it)] = room.get(_key(it), D(0)) - D(it.get("qty"))
            if room[_key(it)] < 0:
                out.append(f"'{it.get('desc', '')[:40]}': the quantity is more than what challan {dc.get('doc_no') or ''} has for inspection.")
    return out


def apply_result(m, info):
    """The result as signed by the customer or the consultant. Returns what is missing or does not agree."""
    each = info.get("results") if isinstance(info.get("results"), list) else []
    for it, r in zip_longest(m["items"], each[:len(m["items"])]):      # an item with no result of its own keeps none from before
        r = r if isinstance(r, dict) else {}
        it["result"] = r.get("result") if r.get("result") in MIR_RESULTS else ""
        it["remarks"] = str(r.get("remarks") or "")[:500]
    m["result"] = info.get("result") if info.get("result") in MIR_RESULTS else ""
    m["result_note"] = str(info.get("result_note") or "").strip()[:2000]
    m["inspected_by"] = str(info.get("inspected_by") or "").strip()[:120]
    out, got = [], {i["result"] for i in m["items"] if D(i["qty"]) > 0}
    if not m["result"]:
        out.append("Select the overall result.")
    if "" in got:
        out.append("Select the result of every item.")
    if not m["inspected_by"]:
        out.append("Enter who inspected the material.")
    if m["result"] == "Accepted" and got - {"Accepted", ""}:
        out.append("The overall result cannot be Accepted while an item has comments or is rejected.")
    if m["result"] == "Rejected" and "Rejected" not in got and "" not in got:
        out.append("The overall result cannot be Rejected while no item is rejected.")
    if m["result"] == "Accepted with comments" and got == {"Rejected"}:
        out.append("The overall result cannot be Accepted with comments while every item is rejected.")
    return out
