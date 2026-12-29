"""Letters (v5.2): the kinds of letter an IT / ELV systems company writes most, each with a ready subject and body
to start from, plus cleaning, the simple body markup and the letterhead settings.

Body markup (kept plain so anyone can type it):
    a blank line starts a new paragraph
    "- " or "• " at the start of a line makes a bullet; "1. " a numbered point
    **words** are bold
Placeholders in [square brackets] are left for the writer to fill; Apex fills {curly} ones from the linked
document (customer, quotation, order, tender, invoice, vendor PO) and the company when the letter is started.
Optional parts stand between {?key} and {/key}: a new letter has those that are switched on (core/paperparts.py).
"""
import re
import uuid
from datetime import date

from . import letterhtml as LH
from . import paperparts
from .storage import valid_id

GROUPS = ["Customers & tenders", "Projects & delivery", "Accounts", "Vendors", "People (HR)", "General"]

# key, group, label, what it is for, link kinds it can start from, subject, body. A "title" letter (certificates)
# has a centred heading instead of the "To" block; "hr" letters are seen only by Admin (personal data, C4 F4).
TYPES: list[dict] = [
    dict(key="offer_cover", group="Customers & tenders", label="Covering letter for a quotation / offer",
         hint="Sends a quotation or techno-commercial offer", links=["quote"],
         parts=[("value", "Value of the offer", True), ("words", "Value in words", True), ("scope", "List of the scope", True), ("terms", "Payment, delivery and warranty terms", True), ("validity", "Validity of the offer", True)],
         subject="Submission of our offer {quote_no} for {project}",
         body="We thank you for the opportunity to quote for this work.\n\n"
              "Please find enclosed our offer {quote_no} dated {quote_date} for {project}"
              "{?value}, at a total value of {quote_value}{?words} ({quote_value_words}){/words}, inclusive of GST as applicable{/value}.\n\n"
              "{?scope}The offer covers:\n- [Scope item 1]\n- [Scope item 2]\n- [Scope item 3]\n\n{/scope}"
              "{?terms}Our main terms:\n- **Payment:** {quote_payment}\n- **Delivery:** {quote_delivery}\n- **Warranty:** {quote_warranty}\n\n{/terms}"
              "{?validity}The offer is valid until {quote_valid_until}.\n\n{/validity}"
              "We trust the offer meets your requirement and look forward to your valued order. "
              "For any clarification, please contact the undersigned."),
    dict(key="tender_cover", group="Customers & tenders", label="Covering letter for a tender submission",
         hint="Goes on top of a bid", links=["tender"],
         parts=[("emd", "EMD", True), ("papers", "Company documents and experience certificates", True), ("validity", "Validity of the bid", True)],
         subject="Submission of bid against {nit_no} for {tender_title}",
         body="With reference to the above tender, we are pleased to submit our bid for {tender_title}.\n\n"
              "Our bid contains:\n1. Technical bid with compliance statement\n2. Financial bid\n"
              "{?emd}3. EMD of {emd_amount} by {emd_mode}\n{/emd}"
              "{?papers}4. [Company documents: registration, GST, PAN, ISO certificates]\n"
              "5. [Experience certificates and OEM authorisation]\n{/papers}\n"
              "We confirm that we have read and accept all the terms and conditions of the tender document"
              "{?validity}, and that the bid is valid for [90] days from the date of bid opening{/validity}.\n\n"
              "We request you to consider our bid favourably."),
    dict(key="authorisation", group="Customers & tenders", label="Authorisation letter",
         hint="Lets a person attend, sign or collect on our behalf", links=["tender", "order", "customer"],
         parts=[("specimen", "Specimen signature", True)],
         subject="Authorisation of [Name] to represent {company}",
         body="We hereby authorise **[Name]**, [Designation] of our company, to [attend the bid opening / sign and submit "
              "documents / collect the work order / attend meetings] for {reference_text} on our behalf.\n\n"
              "{?specimen}Specimen signature of the authorised person:\n\n\n______________________\n[Name]\n\n{/specimen}"
              "Kindly extend your co-operation to [him / her]."),
    dict(key="undertaking", group="Customers & tenders", label="Undertaking / declaration",
         hint="Non-blacklisting, compliance or other self-declarations", links=["tender", "customer"],
         parts=[("second", "Second declaration", True), ("third", "Third declaration", True)],
         subject="Undertaking regarding [subject of the declaration]",
         body="We, {company}, hereby declare and undertake that:\n\n"
              "1. We have not been blacklisted or debarred by any Central or State Government department, PSU or "
              "autonomous body as on the date of this declaration.\n"
              "{?second}2. [Second declaration]\n{/second}{?third}3. [Third declaration]\n{/third}\n"
              "We understand that if any of the above is found to be false, our bid / contract is liable to be rejected / "
              "terminated and the EMD / security deposit forfeited."),
    dict(key="extension", group="Customers & tenders", label="Request for extension of time",
         hint="For a bid due date, delivery or completion", links=["tender", "order"],
         parts=[("reasons", "List of reasons", True)],
         subject="Request for extension of time for {reference_text}",
         body="With reference to the above, we request you to kindly extend the [bid submission / delivery / completion] "
              "date from [present date] to [requested date].\n\n{?reasons}The extension is needed because:\n- [Reason 1]\n- [Reason 2]\n\n{/reasons}"
              "We assure you of our best efforts to complete the [work / supply] within the extended period and request your "
              "kind approval."),
    dict(key="clarification", group="Customers & tenders", label="Reply to a query / clarification",
         hint="Answers the customer's questions point by point", links=["quote", "tender", "order"],
         subject="Clarifications on {reference_text}",
         body="With reference to your [letter / email] dated [date], please find our clarifications below:\n\n"
              "1. **[Query 1]:** [Our reply]\n2. **[Query 2]:** [Our reply]\n3. **[Query 3]:** [Our reply]\n\n"
              "We hope the above is in order. Please let us know if any further information is required."),
    dict(key="order_ack", group="Customers & tenders", label="Acknowledgement of a purchase order",
         hint="Confirms the customer's PO and next steps", links=["order"],
         parts=[("value", "Value of the order", True), ("next", "Next step and its date", True), ("person", "Contact person", True)],
         subject="Acknowledgement of your purchase order {cust_po_no}",
         body="We thank you for your purchase order {cust_po_no} dated {cust_po_date} for {project}{?value}, valued at {order_value}{/value}.\n\n"
              "We acknowledge the order and confirm acceptance of its terms. Our reference for this order is {order_no}.\n\n"
              "{?next}We will [submit the drawings / deliver the material / start work] by [date]. {/next}"
              "{?person}[Name, phone] will co-ordinate with your team for this order.{/person}"),
    dict(key="dispatch", group="Projects & delivery", label="Material dispatch intimation",
         hint="Tells the customer what was sent and when it arrives", links=["dc", "order"],
         parts=[("vehicle", "Vehicle or courier", True), ("arrival", "Expected arrival", True)],
         subject="Dispatch of material against {reference_text}",
         body="We are pleased to inform you that the following material has been dispatched against {reference_text}:\n\n"
              "- Delivery challan: {dc_no} dated {dc_date}{?vehicle}\n- Vehicle / courier: [details]{/vehicle}{?arrival}\n- Expected arrival: [date]{/arrival}\n\n"
              "Kindly arrange for receipt at site and acknowledge the delivery challan."),
    dict(key="site_hindrance", group="Projects & delivery", label="Site readiness / hindrance letter",
         hint="Records that the site is not ready and asks for action", links=["order"],
         parts=[("extend", "Extension of the completion date", True), ("idle", "Charge for idle labour, with its rate", False)],
         subject="Site readiness for {reference_text}",
         body="With reference to the above order, we wish to bring to your notice that the following are pending at site, "
              "due to which our work cannot proceed:\n\n- [Civil / electrical / false ceiling work]\n- [Access, power or "
              "storage space]\n- [Drawings or approvals]\n\n"
              "We request you to arrange the above at the earliest.{?extend} The completion date will be extended by the period of "
              "this hindrance.{/extend}{?idle} Idle labour will be charged at ₹ [rate] per person per day from [date].{/idle}"),
    dict(key="inspection", group="Projects & delivery", label="Request for inspection / testing witness",
         hint="Asks the customer to inspect, test or witness commissioning", links=["order"],
         parts=[("place", "Time and place", True)],
         subject="Request for [inspection / testing and commissioning] for {reference_text}",
         body="We are pleased to inform you that the [installation / supply] under the above order is complete and ready "
              "for [inspection / testing and commissioning].\n\n"
              "We request you to depute your representative on [date]{?place} at [time] at [location]{/place} to witness the same.\n\n"
              "Kindly confirm the date so we can arrange our engineers and the test equipment."),
    dict(key="completion", group="Projects & delivery", label="Work completion and handover",
         hint="Hands over the completed work and asks for the completion certificate", links=["order"],
         parts=[("handover", "List of what is handed over", True), ("warranty", "Start of the warranty", True), ("payment", "Request for the balance payment", True)],
         subject="Completion and handover of {reference_text}",
         body="We are pleased to inform you that the work under the above order has been completed in all respects and "
              "tested to your satisfaction.\n\n"
              "{?handover}We hand over the following:\n- [As-built drawings]\n- [Operation and maintenance manuals]\n"
              "- [Warranty certificates and licences]\n- [Passwords and configuration backups]\n\n{/handover}"
              "{?warranty}The warranty period starts from [date]. {/warranty}We request you to issue the work completion certificate"
              "{?payment} and to release the balance payment of ₹ [amount]{/payment}."),
    dict(key="payment_request", group="Accounts", label="Request for release of payment",
         hint="Asks for payment of a bill or a stage", links=["invoice", "order"],
         parts=[("bank", "Bank account", True)],
         subject="Request for release of payment against {reference_text}",
         body="With reference to the above, we have submitted our invoice {bill_no} dated {bill_date} for {bill_value}.\n\n"
              "The [supply / work / milestone] covered by the invoice has been completed and accepted by your team. We request "
              "you to kindly release the payment at the earliest.\n\n"
              "{?bank}Our bank account:\n- Account name: {bank_holder}\n- Bank and branch: {bank_place}\n- Account number: {bank_account}\n- IFSC: {bank_ifsc}\n\n{/bank}Kindly share the payment advice once the payment is made."),
    dict(key="payment_reminder", group="Accounts", label="Payment reminder",
         hint="A polite reminder for an overdue bill", links=["invoice"],
         parts=[("due", "Due date", True), ("paid", "'If the payment has already been made' line", True), ("bank", "Bank account", True)],
         subject="Reminder: payment due against invoice {bill_no}",
         body="This is to remind you that the payment of {bill_balance} against our invoice {bill_no} dated {bill_date} "
              "{?due}was due on {bill_due} and {/due}is still pending.\n\n"
              "We request you to kindly arrange the payment at the earliest.{?paid} If the payment has already been made, please "
              "share the details so we can update our records.{/paid}{?bank}\n\nOur bank account:\n- Account name: {bank_holder}\n- Bank and branch: {bank_place}\n- Account number: {bank_account}\n- IFSC: {bank_ifsc}{/bank}"),
    dict(key="emd_refund", group="Accounts", label="Request for refund of EMD / release of BG",
         hint="After a tender result or contract completion", links=["tender"],
         parts=[("bank", "Bank account", True)],
         subject="Request for refund of EMD against {nit_no}",
         body="We had participated in the above tender and submitted an EMD of {emd_amount} by {emd_mode}.\n\n"
              "As the tender has been [finalised / cancelled], we request you to kindly refund the EMD"
              "{?bank} to our account below:\n\n- Account name: {bank_holder}\n- Bank and branch: {bank_place}\n- Account number: {bank_account}\n- IFSC: {bank_ifsc}{/bank}{?nobank}.{/nobank}"),
    dict(key="balance_confirmation", group="Accounts", label="Balance confirmation",
         hint="Asks a customer or vendor to confirm the account balance", links=["customer", "vendor"],
         parts=[("slip", "Reply slip to sign and return", True)],
         subject="Confirmation of balance as on [date]",
         body="As per our books of account, the balance [due from you / payable to you] as on [date] is **[amount]**.\n\n"
              "We request you to confirm the balance by signing and returning a copy of this letter. If there is any "
              "difference, kindly send us your statement of account so we can reconcile."),
    dict(key="vendor_followup", group="Vendors", label="Delivery follow-up to a vendor",
         hint="Chases material against a PO", links=["vendor_po"],
         parts=[("delay", "Warning on delay, with its rate", False)],
         subject="Delivery of material against our PO {po_no}",
         body="With reference to our purchase order {po_no} dated {po_date}, the material was due for delivery on "
              "{po_delivery}, and is still pending.\n\n"
              "As this material is needed urgently at site, we request you to dispatch it immediately and share the dispatch "
              "details.{?delay} If the material is not received by [date], we will recover [0.5]% of the order value for each week of delay.{/delay}"),
    dict(key="vendor_complaint", group="Vendors", label="Complaint / replacement request to a vendor",
         hint="Short, damaged or faulty material", links=["vendor_po"],
         parts=[("photos", "Photographs enclosed", True)],
         subject="Replacement of [short / damaged / faulty] material against PO {po_no}",
         body="We have received material against our purchase order {po_no}. On inspection, the following were found "
              "[short / damaged / not working]:\n\n- [Item, quantity, serial number, problem]\n- [Item, quantity, serial number, problem]\n\n"
              "We request you to replace the above at the earliest at no extra cost.{?photos} Photographs are enclosed for your reference.{/photos}"),
    dict(key="experience", group="People (HR)", label="Experience certificate", hint="For a current or former employee",
         links=[], title="EXPERIENCE CERTIFICATE", hr=True,
         parts=[("work", "Work done", True), ("conduct", "Conduct", True), ("wishes", "Good wishes", True)],
         subject="",
         body="This is to certify that **[Employee name]** was employed with {company} as **[Designation]** "
              "from [date of joining] to [last working day].\n\n"
              "{?work}During this period, [he / she] worked on [type of projects and responsibilities]. {/work}{?conduct}We found [him / her] "
              "sincere, hardworking and good at [strengths].{/conduct}{?wishes}\n\nWe wish [him / her] success in [his / her] future endeavours.{/wishes}"),
    dict(key="relieving", group="People (HR)", label="Relieving letter", hint="Confirms an employee has been relieved",
         links=[], hr=True,
         parts=[("settlement", "Full and final settlement", True), ("thanks", "Thanks and good wishes", True)],
         subject="Relieving letter",
         body="Dear [Employee name],\n\nWith reference to your resignation dated [date], you are relieved from the services "
              "of {company} with effect from the close of business on [last working day].\n\n"
              "{?settlement}Your full and final settlement has been [completed / will be processed by date]. {/settlement}{?thanks}We thank you for your "
              "contribution and wish you all the best.{/thanks}"),
    dict(key="noc", group="People (HR)", label="No objection certificate (NOC)", hint="For a passport, visa, loan or other purpose",
         links=[], title="NO OBJECTION CERTIFICATE", hr=True,
         parts=[("request", "'At the request of the employee' line", True)],
         subject="",
         body="This is to certify that **[Employee name]**, [Designation], is working with {company} "
              "since [date of joining].\n\nThe company has no objection to [him / her] [applying for a passport / travelling "
              "to (country) / applying for a loan] for [purpose].{?request}\n\nThis certificate is issued at the request of the employee.{/request}"),
    dict(key="to_whom", group="General", label="To whom it may concern", hint="A general certificate or confirmation",
         links=["customer", "vendor"], title="TO WHOM IT MAY CONCERN",
         parts=[("details", "Details", True), ("purpose", "Purpose", True)],
         subject="",
         body="This is to certify that [statement].{?details}\n\n[Details]{/details}{?purpose}\n\nThis certificate is issued on request for [purpose].{/purpose}"),
    dict(key="general", group="General", label="General letter", hint="A blank letter in the letterhead",
         links=["quote", "order", "tender", "invoice", "vendor_po", "dc", "customer", "vendor"],
         subject="[Subject]", body="[Body of the letter]"),
]
BY_KEY = {t["key"]: t for t in TYPES}
paperparts.PARTS.update({f"letter_{t['key']}": (t["label"], t["parts"]) for t in TYPES if t.get("parts")})      # the parts of a letter's own text
LINK_LABEL = {"quote": "Quotation", "order": "Sales order", "tender": "Tender", "invoice": "Invoice / RA bill",
              "vendor_po": "Vendor PO", "dc": "Delivery challan", "customer": "Customer", "vendor": "Vendor"}
STATUSES = ["Draft", "Issued", "Cancelled"]

# the letterhead: your template's content, editable in Office › Letterhead
LETTERHEAD = {
    "name": "VIJETHAARC SYNERGIES PRIVATE LIMITED",
    "cert_line": "",
    "offices": [{"title": "Registered office", "lines": ["2nd Floor, Plot no. 2A-3B, Kommu Valley,", "Near Silver Oak Bungalows, Cherlapally,", "Hyderabad - 501 301"]}],
    "contacts": [],
    "primary": "#191919", "accent": "#D9551F",
    "signatories": [],                 # added in Office › Letterhead
}
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _s(v, n=200):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(v or "")).strip()[:n]


def clean_letterhead(h):
    """keep only known fields, of sensible length (a bad value never stops a letter from printing)"""
    h = h if isinstance(h, dict) else {}
    out = dict(LETTERHEAD)
    out["name"] = _s(h.get("name"), 80) or LETTERHEAD["name"]
    out["cert_line"] = _s(h.get("cert_line"), 160) if "cert_line" in h else LETTERHEAD["cert_line"]
    offs = []
    for o in (h.get("offices") if isinstance(h.get("offices"), list) else LETTERHEAD["offices"])[:3]:
        if isinstance(o, dict) and (_s(o.get("title")) or any(_s(x) for x in o.get("lines") or [])):
            offs.append({"title": _s(o.get("title"), 60), "lines": [_s(x, 90) for x in (o.get("lines") or [])[:4] if _s(x)]})
    out["offices"], out["cin"] = offs, _s(h.get("cin"), 30)
    cons = []
    for c in (h.get("contacts") if isinstance(h.get("contacts"), list) else LETTERHEAD["contacts"])[:4]:
        if isinstance(c, dict) and _s(c.get("value")):
            cons.append({"label": _s(c.get("label"), 20), "value": _s(c.get("value"), 60)})
    out["contacts"] = cons
    for k in ("primary", "accent"):
        out[k] = h.get(k) if isinstance(h.get(k), str) and _HEX.match(h.get(k)) else LETTERHEAD[k]
    sigs = []
    for g in (h.get("signatories") if isinstance(h.get("signatories"), list) else LETTERHEAD["signatories"])[:12]:
        if isinstance(g, dict) and _s(g.get("name")):
            sigs.append({"name": _s(g.get("name"), 60), "designation": _s(g.get("designation"), 60)})
    out["signatories"] = sigs
    # v5.2.3 (decision #10): offices and contacts come from Settings > Company unless the letterhead keeps its own.
    # A letterhead saved before v5.2.3 keeps its own only if they were changed from the ones Apex came with.
    if "own_contacts" in h:
        out["own_contacts"] = bool(h.get("own_contacts"))
    else:
        out["own_contacts"] = (out["offices"] != _default_offices()) or (out["contacts"] != _default_contacts())
    return out


def _default_offices():
    return [{"title": o["title"], "lines": list(o["lines"])} for o in LETTERHEAD["offices"]]


def _default_contacts():
    return [dict(c) for c in LETTERHEAD["contacts"]]


def _address_lines(address, width=44, most=3):
    """an address from Settings > Company as up to 3 short lines (split at commas so it fits the footer)"""
    parts = [p.strip() for line in str(address or "").splitlines() for p in line.split(",") if p.strip()]
    lines, cur = [], ""
    for p in parts:
        nxt = f"{cur}, {p}" if cur else p
        if cur and len(nxt) > width:
            lines.append(cur + ",")
            cur = p
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    if len(lines) > most:                          # too long: the rest joins the last line
        lines = lines[:most - 1] + [" ".join(lines[most - 1:])]
    return [_s(x, 90) for x in lines]


def with_company(head, entities, states=None):
    """the letterhead as printed: unless it keeps its own (own_contacts), the offices are the companies' addresses and
    the contacts the first company's phone / email / website (Settings > Company). When no company has any contact
    yet, the letterhead's own contacts stay, and contacts_missing says so (the page asks Admin to add them)."""
    h = dict(head)
    h["from_company"] = not h.get("own_contacts")
    offs, seen = [], set()
    for e in entities or []:
        lines = _address_lines(e.get("address"))
        key = " ".join(lines).lower()
        if not lines or key in seen:
            continue
        seen.add(key)
        title = "Registered office" if not offs else (states or {}).get(str(e.get("state_code") or "")) or _s(e.get("short"), 60)      # the first company's address
        offs.append({"title": _s(title, 60), "lines": lines})
    cons = []
    for e in entities or []:
        cons = [{"label": lab, "value": _s(e.get(k), 60)} for k, lab in (("email", "Email"), ("phone", "Phone"), ("website", "Website"))
                if _s(e.get(k))]
        if cons:
            break
    h["cin"] = next((_s(e["cin"], 30) for e in entities or [] if _s(e.get("cin"))), "")
    h["company_offices"], h["company_contacts"] = offs[:3], cons      # for the page, when the box is unticked
    h["contacts_missing"] = not cons
    if h["from_company"]:
        if offs:
            h["offices"] = offs[:3]
        if cons:
            h["contacts"] = cons
    return h


def clean_letter(d):
    """a letter as saved: known fields only; the type must exist"""
    if not isinstance(d, dict):
        raise ValueError("That is not a letter.")
    t = BY_KEY.get(d["type"]) if isinstance(d.get("type"), str) else None
    if not t:
        raise ValueError("Choose the kind of letter.")
    to = d.get("to") if isinstance(d.get("to"), dict) else {}
    sig = d.get("signatory") if isinstance(d.get("signatory"), dict) else {}
    link = d.get("link") if isinstance(d.get("link"), dict) else {}
    dt = _s(d.get("date"), 10) or date.today().isoformat()
    try:
        date.fromisoformat(dt)
    except ValueError:
        raise ValueError("The letter date is not a valid date.") from None
    lid = d.get("id")
    if lid not in (None, "") and not valid_id(lid):
        raise ValueError("That letter reference is not valid.")
    out = {
        "id": lid or uuid.uuid4().hex, "kind": "letter", "type": t["key"],
        "doc_no": _s(d.get("doc_no"), 40), "date": dt, "entity_id": _s(d.get("entity_id"), 40),
        "status": d.get("status") if d.get("status") in STATUSES else "Draft",
        "title": _s(d.get("title"), 80) if t.get("title") else "",
        "to": {k: _s(to.get(k), 400 if k == "address" else 120) for k in ("name", "designation", "org", "address")},
        "salutation": _s(d["salutation"], 60) if "salutation" in d else ("" if t.get("title") else "Dear Sir / Madam,"),
        "subject": _s(d.get("subject"), 300), "reference": _s(d.get("reference"), 300),
        "body": body_html(d.get("body")),
        "closing": _s(d["closing"], 60) if "closing" in d else ("" if t.get("title") else "Yours faithfully,"),
        "signatory": {"name": _s(sig.get("name"), 60), "designation": _s(sig.get("designation"), 60)},
        "sign": bool(d.get("sign")), "enclosures": _s(d.get("enclosures"), 400), "copy_to": _s(d.get("copy_to"), 400),
        "link": {"kind": _s(link.get("kind"), 20), "id": _s(link.get("id"), 40), "no": _s(link.get("no"), 60)},
        "hr": bool(t.get("hr")), "parts": paperparts.clean(d.get("parts"), "letter"),
    }
    # who made, issued or cancelled it, its version, PDF and year are set by Apex only: never taken from the screen
    return out


def fill(text, ctx):
    """{name} placeholders from the linked document; the ones Apex does not know become [Name] for the writer"""
    def rep(m):
        v = ctx.get(m.group(1))
        return str(v) if v not in (None, "") else "[" + m.group(1).replace("_", " ").capitalize() + "]"
    return re.sub(r"\{([a-z_]+)\}", rep, text or "")


def with_parts(text, on):
    """the template with the parts that are switched on; a part inside another goes with it. {?nobank} is there when bank is not"""
    on = {**on, **{f"no{k}": not v for k, v in on.items()}}

    def rep(m):
        return keep(m.group(2)) if on.get(m.group(1)) else ""

    def keep(t):
        return re.sub(r"\{\?([a-z]+)\}(.*?)\{/\1\}", rep, t, flags=re.S)
    return keep(text or "")


def start(type_key, ctx, signatory=None, on=None):
    """a new draft of this kind, filled from the linked document's context. on: its optional parts, {part: True or False}"""
    t = BY_KEY.get(type_key) or BY_KEY["general"]
    on = on or {k: d for k, _, d in t.get("parts") or []}
    body = with_parts(t["body"], on)
    return {"type": t["key"], "status": "Draft", "date": date.today().isoformat(),
            "title": t.get("title") or "",
            "to": {"name": "", "designation": "", "org": "", "address": ""} if t.get("title") else dict(ctx.get("to") or {"name": "", "designation": "", "org": "", "address": ""}),
            "salutation": "" if t.get("title") else "Dear Sir / Madam,",
            "subject": fill(t["subject"], ctx), "reference": "" if t.get("title") else (ctx.get("reference_text") or ""),
            "body": LH.from_markup(fill(body, ctx).strip(), inline), "closing": "" if t.get("title") else "Yours faithfully,",
            "signatory": dict(signatory or {"name": "", "designation": ""}), "sign": False, "enclosures": "", "copy_to": "",
            "link": ctx.get("link") or {"kind": "", "id": "", "no": ""}, "entity_id": ctx.get("entity_id") or "",
            "parts": {"confirm": True} if on.get("slip") else {}}      # the slip is printed below our signature


def blocks(body):
    """the body as paragraphs and lists: [("p", text) | ("ul", [items]) | ("ol", [items])]"""
    out, para = [], []

    def flush():
        if para:
            out.append(("p", "\n".join(x.strip() for x in para)))     # a single line break stays a line break
            para.clear()
    for raw in (body or "").split("\n"):
        line = raw.rstrip()
        m_ul = re.match(r"^\s*[-•*]\s+(.*)$", line)
        m_ol = re.match(r"^\s*(\d+)[.)]\s+(.*)$", line)
        if not line.strip():
            flush()
            out.append(("gap", ""))
        elif m_ul:
            flush()
            if out and out[-1][0] == "ul":
                out[-1][1].append(m_ul.group(1))
            else:
                out.append(("ul", [m_ul.group(1)]))
        elif m_ol:
            flush()
            if out and out[-1][0] == "ol":
                out[-1][1].append(m_ol.group(2))
            else:
                out.append(("ol", [m_ol.group(2)]))
        elif line.startswith("   ") and out and out[-1][0] in ("ul", "ol") and not para:
            out[-1][1][-1] += " " + line.strip()       # an indented line continues the point above
        else:
            if out and out[-1][0] in ("ul", "ol") and not para:
                pass
            para.append(line)
    flush()
    # gaps only separate; keep blank lines that the writer stacked on purpose (signature space) as "space"
    res, gaps = [], 0
    for k, v in out:
        if k == "gap":
            gaps += 1
            continue
        if gaps > 1 and res:
            res.append(("space", gaps - 1))
        gaps = 0
        res.append((k, v))
    return res


def inline(text, esc):
    """escape, then **bold**"""
    s = esc(text)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s).replace("\n", "<br/>")


def amount_words(v):
    """rupees and paise in words, Indian style (lakh, crore): the same words as on invoices"""
    from .calc import amount_in_words, to_dec
    from decimal import Decimal
    n = to_dec(v, Decimal(0))
    return amount_in_words(n) if n > 0 else ""


def body_html(v):
    """the body as saved: clean HTML (text typed by the old rules is turned into HTML first)"""
    v = str(v or "")
    if v and not re.search(r"</?(?:p|h[1-6]|b|strong|i|em|u|br|ul|ol|li|table|thead|tbody|tr|t[dh]|img|hr|div|span|a|font|script|style)\b[^>]*>", v, re.I):      # "gap < 5 mm" is a sentence, not a page
        v = LH.from_markup(v, inline)
    return LH.clean(v)


PLACEHOLDER = re.compile(r"\[[^\[\]\n]{1,80}\]")


def placeholders(*texts):
    """every blank still in [square brackets] (any case, words or numbers): a letter is not issued with one"""
    out = []
    for t in texts:
        out += PLACEHOLDER.findall(t or "")
    return list(dict.fromkeys(out))
