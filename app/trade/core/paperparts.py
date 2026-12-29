"""What a printed document may leave out (1.2.9). Every optional part has one switch: the company's standard is set once in
Settings › Defaults, and any single document or letter can differ. What the law asks for (the company's name, address, CIN and
GSTIN, and every particular of a GST bill) is not in this list, so it cannot be switched off."""

TWO = ("mm_two", "Make and Model in two columns", False)
BANK = ("bank", "Bank account", True)
ACCEPT = ("accept", "Place for the other party to sign", True)
SUMMARY = ("summary", "Summary of the sections", True)

# kind of document -> its name, and its switches: key, label, on or off to start with
PARTS: dict[str, tuple[str, list[tuple[str, str, bool]]]] = {
    "quotation": ("Quotation", [TWO, ("lines_bar", "Value by service line, on the first page", True), SUMMARY, BANK, ("notes_box", "Empty box for notes", False), ACCEPT]),
    "sales_order": ("Sales Order", [TWO, SUMMARY, BANK, ("notes_box", "Empty box for notes", True), ACCEPT]),
    "vendor_po": ("Purchase Order", [(TWO[0], TWO[1], True), ("checklist", "List of papers to send with every delivery", True), ACCEPT]),
    "work_order": ("Work Order", [ACCEPT]),
    "proforma": ("Proforma Invoice", [("advance_box", "'Please pay the advance' box", False), TWO, BANK]),
    "invoice": ("Tax Invoice", [TWO, BANK]),
    "ra_bill": ("RA Bill", [("make", "Make and Model below the description", False), ("progress", "Work completed, in %", True), BANK]),
    "credit_note": ("Credit Note", [TWO]),
    "delivery_challan": ("Delivery Challan", [TWO, ("value", "Value of the goods", True), ("slip", "Tear-off slip for the receiver", True)]),
    "mir": ("Material Inspection Request", [(TWO[0], TWO[1], True), ("documents", "List of documents attached", True)]),
    "goods_receipt": ("Goods Received Note", [(TWO[0], TWO[1], True), ("remarks", "Remarks column", True)]),
    "work_measurement": ("Work Measurement", [("location", "Location column", True), ("sketch", "Squared space for remarks and sketch", True)]),
    "letter": ("Letters", [("format_2", "Letterhead format 2 (off: format 1)", False), ("ids", "GSTIN and PAN", True), ("reference", "Reference line", True), ("greeting", "Greeting and closing lines", True),
                           ("seal", "Space for the company seal", False), ("receipt", "'Received by' box for the addressee to sign", False), ("confirm", "'Confirmed by' box, for a balance or a statement", False)]),
}


def kind_of(doc):
    """which list a document uses: a vendor PO with a type of work is a work order, a GRN of work is a measurement"""
    k = doc.get("kind") or "quotation"
    if k == "vendor_po" and doc.get("work_type"):
        return "work_order"
    if k == "goods_receipt" and doc.get("work"):
        return "work_measurement"
    return {"quote": "quotation", "vendor_quote": "vendor_po"}.get(k, k)


def clean(v, kind):
    """the switches of one document as saved: known ones only, each on or off"""
    known = {k for k, _, _ in PARTS.get(kind, ("", []))[1]}
    return {k: bool(x) for k, x in (v if isinstance(v, dict) else {}).items() if k in known}


def clean_standard(v):
    """the company's standard: {kind: {part: on}}"""
    v = v if isinstance(v, dict) else {}
    out = {kind: clean(v.get(kind), kind) for kind in PARTS}
    return {k: x for k, x in out.items() if x}


def resolve(doc, standard=None, show_bank=True):
    """every switch of this document, on or off: its own choice, else the company's standard, else the built-in one.
    Bank details that were switched off for the company before 1.2.9 stay off until a standard is chosen."""
    kind = kind_of(doc)
    own, std = clean(doc.get("parts"), kind), clean((standard or {}).get(kind), kind)
    return {k: own.get(k, std.get(k, d and (k != "bank" or show_bank))) for k, _, d in PARTS.get(kind, ("", []))[1]}


def listing(standard=None, show_bank=True):
    """for the screens: every kind with its switches and the company's standard"""
    return [{"kind": kind, "label": label, "parts": [{"key": k, "label": lab, "on": on} for (k, lab, _), on in zip(parts, resolve({"kind": kind, **({"work_type": "x"} if kind == "work_order" else {})}, standard, show_bank).values(), strict=True)]}
            for kind, (label, parts) in PARTS.items()]
