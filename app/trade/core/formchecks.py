"""What a document on screen still needs: shown in its Checks box while it is filled in. Pure functions, and nothing here refuses a save:
the steps that save do that themselves, and the messages at level "error" are about the same things and about the date, which the screen asks for (ui/a11y.js).
  error  it is not saved on screen without it
  issue  it is not issued without it
  warn   it can be saved, but look at it first. `field` is where it is on the document, `row` the line
"""
import re

from core.calc import validate_gstin
from core.num import D

FILL = {      # kind on screen -> [(field, words)] of what is usually filled in
    "quote": [("subject", "Subject is empty."), ("valid_until", "Valid Until is empty.")],
    "so": [("cust_po_no", "Customer PO number is empty."), ("cust_po_date", "Customer PO date is empty."), ("delivery_date", "Delivery date is empty."), ("payment_terms", "Payment terms are empty.")],
    "vq": [("vendor_ref_no", "Vendor's quotation number is empty."), ("valid_until", "Valid Until is empty.")],
    "po": [("delivery_date", "The date to deliver by is empty."), ("deliver_to", "The place to deliver to is empty."), ("payment_terms", "Payment terms are empty.")],
    "pi": [("valid_until", "Valid Until is empty.")]}
LINE = [("desc", "Description is empty", lambda v: not str(v or "").strip()), ("hsn", "HSN / SAC is empty", lambda v: not str(v or "").strip()), ("qty", "Quantity is empty or zero", lambda v: D(v) <= 0)]


def _say(level, msg, field="", row=None):
    return {"level": level, "msg": msg, "field": field, **({} if row is None else {"row": row})}


PLACE = [("Customer address", "customer.address"), ("Place of supply", "customer.state_code"), ("Customer GSTIN", "customer.gstin"), ("No customer GSTIN", "customer.gstin"), ("The document date", "date"),
         ("HSN / SAC is missing", "hsn"), ("A line has zero quantity", "qty")]      # how a message of billing.issue_checks starts -> where it is on the document


def placed(level, msg, doc):
    """A message of the checks before issue, with the field and line it is about."""
    field = next((f for start, f in PLACE if msg.startswith(start)), "")
    if field == "hsn":
        return _say(level, msg, field, int(re.search(r"\d+", msg)[0]) - 1)
    if field == "qty":
        return _say(level, msg, field, next(i for i, it in enumerate(doc["items"]) if it.get("type") != "section" and D(it.get("qty")) <= 0))
    return _say(level, msg, field)


def no_service_line(doc):
    """Whether a line has no service line: not its own, not of its section, and not of the document. The accounts are kept by it."""
    sec = ""
    for x in doc.get("items") or []:
        if x.get("type") == "section":
            sec = x.get("sline") or ""
        elif not (x.get("sline") or sec or doc.get("sline")):
            return True
    return False


def needed(kind, doc):
    """[{level, msg, field, row}] for a document of the editor, by its kind on screen: quote, so, vq, po, pi, inv or cn."""
    buying = kind in ("vq", "po")
    who, party = ("Vendor", doc.get("vendor") or {}) if buying else ("Customer", doc.get("customer") or {})
    text = lambda k: str(party.get(k) or "").strip()      # noqa: E731
    out = []
    if not text("name"):
        out.append(_say("error", f"Enter the {who.lower()} name.", "customer.name"))
    if not doc.get("date"):
        out.append(_say("error", "Select the date.", "date"))
    if (kind == "so" or kind == "inv" and not doc.get("so_id")) and no_service_line(doc):
        out.append(_say("error", "Select the service line. The accounts and the project are kept by it.", "sline"))
    if kind in ("inv", "cn"):      # the checks before issue say the rest
        return out
    if text("gstin"):
        g = validate_gstin(text("gstin").upper())
        if not g.get("ok"):
            out.append(_say("error" if kind in ("so", "vq", "po") else "warn", f"{who} GSTIN: {g.get('message') or 'it is not valid'}", "customer.gstin"))
    elif kind == "po":
        out.append(_say("warn", "Vendor GSTIN is empty: input tax credit needs the vendor's GSTIN on their invoice.", "customer.gstin"))
    if not text("state_code"):
        out.append(_say("warn", f"{'State' if buying else 'Place of supply'} is not selected. It decides between CGST with SGST and IGST.", "customer.state_code"))
    if not text("address"):
        out.append(_say("warn", f"{'Address' if buying else 'Billing address'} is empty.", "customer.address"))
    out += [_say("warn", words, k) for k, words in FILL[kind] if not str(doc.get(k) or "").strip()]
    if doc.get("valid_until") and doc.get("date") and str(doc["valid_until"]) < str(doc["date"]):
        out.append(_say("warn", "Valid Until is before the date of the document.", "valid_until"))
    lines = [(i, it) for i, it in enumerate(doc.get("items") or []) if it.get("type") != "section"]
    if not lines:
        out.append(_say("warn", "There are no line items."))
    rate = ("rate", "Rate is empty or zero", lambda it: D(it.get("rate")) <= 0 and D(it.get("inst_rate")) <= 0)
    for k, words, wrong in [(k, w, lambda it, k=k, f=f: f(it.get(k))) for k, w, f in LINE] + [rate]:
        rows = [i for i, it in lines if wrong(it)]
        if rows:
            out.append(_say("warn", f"{words} on row{'s' if len(rows) > 1 else ''} {', '.join(str(i + 1) for i in rows[:8])}{' and others' if len(rows) > 8 else ''}.", k, rows[0]))
    return out
