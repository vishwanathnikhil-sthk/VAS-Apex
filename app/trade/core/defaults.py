"""Factory defaults - written to the main PC on first run only. Edit them in Settings."""

BANK = {"account_name": "VIJETHAARC SYNERGIES PRIVATE LIMITED", "name": "", "branch": "", "account": "", "ifsc": ""}

ENTITIES = [
    {
        "id": "VA",
        "short": "VijethaArc Synergies",
        "legal_name": "VijethaArc Synergies Private Limited",
        "address": "2nd Floor, Plot no. 2A-3B, Kommu Valley, Near Silver Oak Bungalows,\n"
                   "Cherlapally, Hyderabad - 501301, Telangana",
        "phone": "", "email": "", "website": "",
        "gstin": "36AAMCV3708M1ZS",
        "pan": "AAMCV3708M",
        "cin": "U62099TS2026PTC218167",
        "state_code": "36",
        "bank": dict(BANK),
        "show_bank": True,
        "einvoice": False,
        "jurisdiction": "Hyderabad",
        "signatory": "",
        "designation": "",
        "prefix": "VA/QT",
        "primary": "#191919",
        "accent": "#D9551F",
        "logo": "",
        "signature": "",
    },
]

TERMS = [
    {
        "name": "Supply, Installation & Commissioning",
        "terms": [
            "Prices: The above prices are in Indian Rupees, FOR site. GST is charged extra at the rates shown.",
            "Payment: 50% advance along with the Purchase Order, 40% against delivery of material and 10% on "
            "installation & commissioning. Payments are due within 15 days of invoice.",
            "Delivery: 3 to 4 weeks from the date of receipt of a clear Purchase Order and advance payment.",
            "Validity: This quotation is valid until the date shown above. Prices of imported items are subject to "
            "change with foreign exchange variation after validity.",
            "Warranty: Standard manufacturer's warranty from the date of invoice. Warranty does not cover physical "
            "damage, burning due to power fluctuation/surge, lightning, misuse or consumables.",
            "Exclusions: Civil work, chasing, false-ceiling cutting/re-fixing, raw power, earthing, UPS, scaffolding/"
            "ladders above 4 m and statutory permissions are not included unless specifically quoted above.",
            "Site readiness: The customer shall provide a ready site, secure storage space and power at the site. "
            "Idle labour charges will apply for delays due to site non-readiness.",
            "Quantities: Billing will be on actual quantities supplied and installed, measured jointly at site. "
            "Additional quantities will be charged at the unit rates quoted above.",
            "Cancellation: Material once ordered cannot be cancelled or returned.",
            "Jurisdiction: All disputes are subject to Hyderabad jurisdiction only.",
        ],
    },
    {
        "name": "Supply Only",
        "terms": [
            "Prices: The above prices are in Indian Rupees, ex-our godown. Freight and GST are extra unless shown.",
            "Payment: 100% advance along with the Purchase Order.",
            "Delivery: 2 to 3 weeks from the date of receipt of the Purchase Order and payment, subject to stock.",
            "Validity: This quotation is valid until the date shown above.",
            "Warranty: As per manufacturer's standard warranty terms. Warranty claims will be routed through the "
            "manufacturer's service centre.",
            "Cancellation: Material once ordered cannot be cancelled or returned.",
            "Jurisdiction: All disputes are subject to Hyderabad jurisdiction only.",
        ],
    },
    {
        "name": "Services / AMC",
        "terms": [
            "Prices: The above prices are in Indian Rupees. GST is charged extra at the rates shown.",
            "Payment: 100% in advance for AMC / quarterly in advance for service contracts.",
            "Scope: Covers preventive maintenance visits and breakdown calls as described above. Spares and "
            "replacement parts are charged extra unless specifically included.",
            "Response time: Breakdown calls will be attended within 24 working hours of logging the complaint.",
            "Validity: This quotation is valid until the date shown above.",
            "Jurisdiction: All disputes are subject to Hyderabad jurisdiction only.",
        ],
    },
]

# Default column titles printed in the PDF table (editable per quotation and in Settings > Defaults)
COL_TITLES = {
    "sno": "S.No", "desc": "Description", "make": "Make", "model": "Model", "hsn": "HSN/SAC", "qty": "Qty",
    "unit": "Unit", "rate": "Rate (\u20b9)", "inst": "Installation Rate (\u20b9)",
    "samt": "Supply Amount (\u20b9)", "iamt": "Installation Amount (\u20b9)", "disc": "Disc %", "gst": "GST %", "amount": "Amount (\u20b9)",
}

# Optional standard columns: shown / hidden in every new document (missing = automatic: HSN, Disc % and GST %
# appear when the lines need them). S.No, Description, Qty, Rate and Amount are always printed.
OPTIONAL_COLS = ("make", "model", "hsn", "unit", "disc", "gst")
REQUIRED_COLS = ("sno", "desc", "qty", "rate", "amount")


def column_layout(app):
    """Default table columns for a NEW document of any kind (quotation, order, RFQ, PO, proforma, invoice, ...).
    Each document keeps its own copy afterwards, so it can still rename, hide or add columns."""
    titles = dict(COL_TITLES)
    titles.update({k: v for k, v in (app.get("col_titles") or {}).items() if str(v or "").strip()})
    shown = {k: bool(v) for k, v in (app.get("col_default_shown") or {}).items()
             if k in OPTIONAL_COLS and v is not None}
    extras = [str(h).strip() for h in (app.get("default_extra_cols") or []) if str(h or "").strip()]
    return {"col_titles": titles, "columns": shown, "extra_headers": extras}


APP = {
    "col_titles": dict(COL_TITLES),
    "col_default_shown": {},   # optional column -> True (show) / False (hide); missing = automatic
    "default_extra_cols": [],  # extra columns (e.g. "Remarks") added to every new document
    "rupee_in_cells": False,   # the headings say (₹)
    "font_sizes": {},          # team defaults per PDF section; empty = built-in sizes
    "print_parts": {},         # 1.2.9: optional parts of each kind of document (core/paperparts.py); empty = built-in ones
    "print_look": 0,           # 129 once these settings were saved for the documents of 1.2.9
    "validity_days": 30,
    "default_gst": 18,
    "gst_rates": [0, 0.25, 3, 5, 18, 40],   # GST rates offered on line items (GST 2.0, from 22-Sep-2025)
    "tally_tolerance": 1,      # rupees by which two entries may differ and still be the same
    "exc_tally_days": 3,       # exceptions: a bill waiting this many days for its Tally entry
    "exc_unbilled_days": 7,    # exceptions: delivered (DC raised) but not billed after this many days
    "owner_o2c": "",           # process owner, Order-to-Cash (user id); empty = the first Admin
    "owner_p2p": "",           # process owner, Procure-to-Pay
    "default_unit": "Nos",
    "units": ["Nos", "Set", "Mtr", "Rmt", "Box", "Roll", "Pair", "Kg", "Ltr", "Sqm", "Sqft", "Job", "Lot", "LS",
              "Month", "Year", "Visit", "Day", "Hr"],
    "number_width": 3,
    "min_margin_pct": 15,      # vendor POs warn when buying leaves less margin than this (and exceptions flag it)
    "appr_on": True,           # v2.14 approvals. A limit in rupees of 0 means: no approval by value. A margin of 0 means: only what is sold below cost
    "appr_quote_margin_pct": 15,
    "appr_so_value": 2500000,
    "appr_po_value": 500000,
    "appr_cn": True,
    "appr_vbill_match": True,  # v2.16 payables
    "appr_vbill_tol_pct": 1,
    "appr_vpay_value": 100000,
    "appr_expense_value": 100000,  # site expenses paid by an employee: from here the Owner or an Admin approves
    "ap_credit_days": 30,
    "default_pay_days": 30,    # invoice due date = invoice date + these days (unless the order says otherwise)
    "ra_retention_pct": 5,     # RA bills: retention % of the bill value (sales order can override)
    "ra_mob_recovery_pct": 10, # RA bills: mobilisation advance recovery % of the bill value
    "cancel_users": [],        # names allowed to cancel issued tax documents (empty = anyone)
    "round_off": True,
    "intro": "Dear Sir/Madam,\nWith reference to your enquiry, we are pleased to submit our best offer for the "
             "following:",
}
