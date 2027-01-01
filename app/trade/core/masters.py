"""
Masters: Customers, Vendors, Products & prices.

* Records the team types or imports are saved one file per record (7 Masters/<Customers|Vendors|Products>/).
* Products are a catalogue (description, make, model, HSN, unit, GST %, preferred vendor). They carry NO
  fixed price: the last sell / purchase rates shown are read from saved documents every time, so they are
  always the latest real rates.
* Customers and products are ALSO found automatically in saved quotations and sales orders, so the
  lists are useful from day one. Prices (last selling rate, last purchase rate, history) are always worked out
  from the documents themselves, never typed, so they cannot drift.
"""
import re
import unicodedata

KINDS = {
    "customer": {
        "folder": "masters/customers", "label": "customer",
        "fields": [("name", "Name"), ("contact", "Contact person"), ("designation", "Designation"),
                   ("phone", "Phone"), ("email", "Email"), ("address", "Billing address"),
                   ("site_address", "Site address"), ("gstin", "GSTIN"), ("state_code", "State code"),
                   ("payment_terms", "Default payment terms"), ("credit_limit", "Credit limit (₹)"), ("notes", "Notes")],
    },
    "vendor": {
        "folder": "masters/vendors", "label": "vendor",
        "fields": [("name", "Name"), ("contact", "Contact person"), ("phone", "Phone"), ("email", "Email"),
                   ("address", "Address"), ("gstin", "GSTIN"), ("state_code", "State code"), ("pan", "PAN"),
                   ("bank_name", "Bank"), ("bank_account", "Account no."), ("bank_ifsc", "IFSC"),
                   ("makes", "Makes supplied"), ("payment_terms", "Default purchase terms"), ("notes", "Notes")],
    },
    "product": {
        "folder": "masters/products", "label": "product",
        "fields": [("desc", "Description"), ("make", "Make"), ("model", "Model"), ("hsn", "HSN/SAC"),
                   ("unit", "Unit"), ("gst_pct", "GST %"), ("preferred_vendor", "Preferred vendor"),
                   ("list_rate", "List rate (₹)"), ("rate_from", "List rate valid from"),
                   ("serials", "Serial numbers (Yes / No)"), ("notes", "Notes")],
    },
}

HEADER_SYNONYMS = {
    "name": ["name", "customer", "customer name", "company", "vendor", "vendor name", "supplier", "party",
             "party name", "firm"],
    "contact": ["contact", "contact person", "kind attention", "attn", "person"],
    "designation": ["designation"],
    "phone": ["phone", "mobile", "tel", "telephone", "contact no", "phone no", "mobile no"],
    "email": ["email", "e-mail", "mail", "email id"],
    "address": ["address", "billing address", "office address", "registered address"],
    "site_address": ["site address", "site", "delivery address"],
    "gstin": ["gstin", "gst", "gst no", "gstin no", "gst number"],
    "state_code": ["state code", "state"],
    "pan": ["pan", "pan no"],
    "bank_name": ["bank", "bank name"],
    "bank_account": ["account", "account no", "a/c no", "account number", "bank account"],
    "bank_ifsc": ["ifsc", "ifsc code"],
    "makes": ["makes", "brands", "makes supplied", "brand"],
    "payment_terms": ["payment terms", "terms", "credit terms"],
    "notes": ["notes", "remarks"],
    "desc": ["description", "item", "item description", "product", "material", "particulars"],
    "make": ["make", "brand", "manufacturer", "oem"],
    "model": ["model", "model no", "part no", "part number", "part code", "sku"],
    "hsn": ["hsn", "hsn code", "sac", "hsn/sac", "hsn / sac"],
    "unit": ["unit", "uom", "units"],
    "gst_pct": ["gst %", "gst", "gst rate", "tax %", "tax rate", "gst%"],
    "preferred_vendor": ["preferred vendor", "vendor", "supplier"],
    "rate": ["rate", "price", "unit price", "unit rate", "dp", "dealer price", "basic rate"],
}


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


from core import hsn       # noqa: E402
from core.num import D     # noqa: E402,F401  (one copy for every module)


def words(s):
    """As norm, with the letters of every script: a name in Telugu or Hindi is a name too. For plain English letters it gives what norm gives."""
    kinds = ((ch, unicodedata.category(ch)) for ch in unicodedata.normalize("NFC", str(s or "")).casefold())
    return " ".join("".join(ch if k[0] in "LM" or k == "Nd" else "" if k == "Cf" else " " for ch, k in kinds).split())


def customer_key(name):
    n = words(name)
    n = re.sub(r"\b(pvt|private|ltd|limited|llp|the|co|company|india)\b", " ", n)
    return " ".join(n.split()) or words(name)                     # a name made only of such words is still a name


def product_key(it):
    mm = re.sub(r"[^a-z0-9]+", "", f"{it.get('make', '')}|{it.get('model', '')}".lower())
    if it.get("model") and mm and hsn.real_model(it):
        return "mm:" + mm
    first = (it.get("desc") or "").strip().split("\n")[0]
    return "d:" + words(first)[:90]


def key_of(rec):
    """The key of a record of the product list. Before 1.4.10 "NA" or "Standard" counted as a model, and only the English letters of a description were read: such a key is worked out again."""
    k = rec.get("key") or ""
    return k if k.startswith("mm:") and hsn.real_model(rec) else product_key(rec)


def first_line(it):
    return (it.get("desc") or "").strip().split("\n")[0][:160]


# ------------------------------------------------------------------ derived from documents
def derive_customers(docs):
    out = {}
    for d in sorted(docs, key=lambda x: x.get("updated_at") or ""):
        cu = d.get("customer") or {}
        if not (cu.get("name") or "").strip():
            continue
        k = customer_key(cu["name"])
        rec = out.setdefault(k, {"name": cu["name"].strip(), "docs": 0})
        for f in ("contact", "designation", "phone", "email", "address", "gstin", "state_code"):
            if cu.get(f):
                rec[f] = cu[f]
        if d.get("site_address"):
            rec["site_address"] = d["site_address"]
        rec["name"] = cu["name"].strip()
        rec["docs"] += 1
        rec["last_doc"] = d.get("quote_no") or d.get("doc_no") or ""
        rec["last_date"] = d.get("date") or ""
    return out


def renamed_products(records):
    """{the key of a product as it was described before: its key now}, so its price history follows a new description"""
    now = {key_of(r) for r in records}
    return {k: key_of(r) for r in records for k in r.get("former_keys") or [] if k not in now}


def derive_products(sell_docs, buy_docs=(), renamed=None):
    """sell_docs: quotations + sales orders; buy_docs: vendor POs. Returns key -> product with prices."""
    out = {}

    def add(d, it, side):
        if it.get("type") == "section" or not (it.get("desc") or "").strip():
            return
        k = product_key(it)
        k = (renamed or {}).get(k, k)
        p = out.setdefault(k, {"key": k, "desc": first_line(it), "make": it.get("make", ""),
                               "model": it.get("model", ""), "hsn": "", "unit": "", "gst_pct": "",
                               "sell": [], "buy": []})
        for f in ("hsn", "unit", "gst_pct"):
            if it.get(f) and not (f == "hsn" and it.get("hsn_suggested")):
                p[f] = str(it[f])
        if side == "sell":
            p["desc"] = first_line(it) or p["desc"]
        rate = D(it.get("rate"))
        if rate:
            party = (d.get("customer") or {}).get("name") if side == "sell" else (d.get("vendor") or {}).get("name")
            p[side].append({"rate": str(rate), "date": d.get("date") or "", "doc_no": d.get("quote_no") or
                            d.get("doc_no") or "", "party": party or "", "status": d.get("status") or ""})

    for d in sell_docs:
        if d.get("status") == "Cancelled":
            continue
        for it in d.get("items") or []:
            add(d, it, "sell")
    for d in buy_docs:
        if d.get("status") == "Cancelled":
            continue
        for it in d.get("items") or []:
            add(d, it, "buy")
    for p in out.values():
        for side in ("sell", "buy"):
            p[side].sort(key=lambda x: (x["date"], x["doc_no"]), reverse=True)
            p[side] = p[side][:25]
        p["last_sell"] = p["sell"][0] if p["sell"] else None
        p["last_buy"] = p["buy"][0] if p["buy"] else None
    return out


def merge_customers(records, derived):
    rows, used = [], set()
    for r in records:
        k = customer_key(r.get("name"))
        dv = derived.get(k) or {}
        row = dict(r)
        row["source"] = "master"
        row["docs"] = dv.get("docs", 0)
        row["last_doc"] = dv.get("last_doc", "")
        rows.append(row)
        used.add(k)
    for k, dv in derived.items():
        if k in used:
            continue
        row = dict(dv)
        row["id"] = None
        row["source"] = "documents"
        rows.append(row)
    rows.sort(key=lambda x: norm(x.get("name")))
    return rows


def merge_products(records, derived):
    rows, used = [], set()
    for r in records:
        k = key_of(r)
        dv = derived.get(k) or {}
        row = dict(dv)
        row.update({f: r.get(f, "") for f, _ in KINDS["product"]["fields"] if r.get(f, "") != ""})
        row["id"] = r.get("id")
        row["key"] = k
        row["source"] = "master"
        row.setdefault("sell", [])
        row.setdefault("buy", [])
        row.setdefault("last_sell", None)
        row.setdefault("last_buy", None)
        rows.append(row)
        used.add(k)
    for k, dv in derived.items():
        if k in used:
            continue
        row = dict(dv)
        row["id"] = None
        row["source"] = "documents"
        rows.append(row)
    rows.sort(key=lambda x: (norm(x.get("make")), norm(x.get("model")), norm(x.get("desc"))))
    return rows


# ------------------------------------------------------------------ import from Excel / CSV
def guess_field(kind, header):
    h = norm(header)
    if not h:
        return ""
    allowed = [f for f, _ in KINDS[kind]["fields"]] + (["rate"] if kind == "product" else [])
    best = ""
    for f in allowed:
        for syn in HEADER_SYNONYMS.get(f, []):
            if h == syn:
                return f
            if not best and (h.startswith(syn + " ") or h.endswith(" " + syn)):
                best = f
    return best


def detect_header(kind, rows):
    best, best_score = 0, -1
    for i, r in enumerate(rows[:25]):
        fields = [guess_field(kind, c) for c in r]
        score = len({f for f in fields if f})
        if score > best_score:
            best, best_score = i, score
    return best


def rows_to_records(kind, rows, header_row, mapping):
    recs = []
    key_field = "desc" if kind == "product" else "name"
    for r in rows[header_row + 1:]:
        rec = {}
        for c, f in enumerate(mapping):
            if not f or c >= len(r):
                continue
            v = "" if r[c] is None else str(r[c]).strip()
            if v:
                rec[f] = (rec.get(f, "") + " " + v).strip() if f in rec else v
        if not rec.get(key_field):
            continue
        if rec.get("gstin"):
            rec["gstin"] = rec["gstin"].upper().replace(" ", "")
            if not rec.get("state_code") and rec["gstin"][:2].isdigit():
                rec["state_code"] = rec["gstin"][:2]
        if rec.get("state_code"):
            code = rec["state_code"].split(".")[0].zfill(2)      # Excel drops the 0 of 09
            if code.isdigit() and len(code) == 2:
                rec["state_code"] = code
            else:
                rec.pop("state_code")
        recs.append(rec)
    return recs
