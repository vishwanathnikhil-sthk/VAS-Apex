"""Leads: an enquiry or opportunity from the first contact until a quotation is won, lost or not pursued.

Fields, activities, stages and the figures shown above the list. Pure functions; trade/api/leads.py reads and saves.
Every field added after Apex 1.0.6 may be missing on an older lead, and is then empty."""
import re
from datetime import date
from decimal import Decimal

from core.num import D
from core.v44 import clean_date, days_to, money_in, s2, text

STAGES = [("New", 10), ("Contacted", 15), ("Qualified", 25), ("Proposal", 50), ("Negotiation", 75), ("Converted", 25), ("Won", 100), ("Lost", 0), ("Disqualified", 0)]
STAGE_PCT = dict(STAGES)
CLOSED = ("Won", "Lost", "Disqualified", "Converted")          # Converted: it went on as an opportunity (2.0)
SOURCES = ["Existing customer", "Referral", "Consultant / architect", "Tender", "Website / enquiry", "Cold call", "Exhibition", "Social media", "Vendor / OEM", "Other"]
PRIORITIES = ["High", "Medium", "Low"]
KINDS = ["New customer", "Existing customer"]
SECTORS = ["Corporate office", "Government / PSU", "Healthcare", "Education", "Hospitality", "Retail", "Industrial", "Residential", "Data centre", "Other"]
ROLES = ["Decision maker", "Budget approver", "Influencer", "Technical evaluator", "Purchase", "End user", "Consultant"]
# what makes a lead qualified: (key, what is confirmed)
CHECKS = [("need", "Requirement confirmed"), ("budget", "Budget confirmed"), ("authority", "Decision maker identified"), ("timeline", "Timeline confirmed")]
ACTIVITIES = ["Call", "Meeting", "Site visit", "Email", "Message", "Note"]
REASONS = {"Won": ["Price", "Technical fit", "Quality of earlier work", "Delivery time", "Relationship", "Other"],
           "Lost": ["Price", "Delivery time", "Preferred another make", "Preferred another vendor", "Project deferred", "Project cancelled", "No response", "Other"],
           "Disqualified": ["Outside our scope", "No budget", "Not a genuine requirement", "Location not served", "Duplicate lead", "No response", "Other"]}
IDLE_DAYS = 14                                                     # an open lead with no activity for this long needs attention
TEXTS = (("company", 200), ("contact", 120), ("designation", 80), ("phone", 40), ("email", 120), ("requirement", 1000), ("category", 80), ("owner", 80), ("next_action", 300), ("notes", 3000),
         ("lost_reason", 300), ("city", 80), ("consultant", 200), ("source_detail", 200), ("competitor", 200), ("site_address", 400))
KEPT = ("doc_no", "quote_ids", "history", "activities")            # written by Apex, never by the screen


def pick(v, allowed):
    return v if v in allowed else ""


def email_ok(v):
    return not v or re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v)


def clean_lead(l_, old=None):
    d = dict(l_)
    for k, n in TEXTS:
        d[k] = text(d.get(k), n)
    d["source"] = d.get("source") if d.get("source") in SOURCES else "Other"
    d["stage"] = d.get("stage") if d.get("stage") in STAGE_PCT else "New"
    for k, allowed in (("priority", PRIORITIES), ("customer_kind", KINDS), ("sector", SECTORS), ("role", ROLES), ("sline", ("in", "it", "re", "co"))):
        d[k] = pick(d.get(k), allowed)
    d["checks"] = [k for k, _ in CHECKS if k in (d.get("checks") if isinstance(d.get("checks"), list) else [])]
    d["est_value"] = money_in(d.get("est_value"), "Estimated value")
    d["next_date"] = clean_date(d.get("next_date"), "Next action date")
    ec = str(d.get("expected_close") or "").strip()[:7]
    if ec and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", ec):
        raise ValueError("Expected order month: YYYY-MM, for example 2027-02.")
    d["expected_close"] = ec
    p = d.get("probability")
    if p in (None, "") or not (str(p).strip().isascii() and str(p).strip().isdigit()):
        p = STAGE_PCT[d["stage"]]
    d["probability"] = STAGE_PCT[d["stage"]] if d["stage"] in CLOSED else max(0, min(100, int(p)))
    if not d["company"]:
        raise ValueError("Enter the company (or person) the lead is for.")
    if not email_ok(d["email"]):
        raise ValueError("Email: not a valid address.")
    g = re.sub(r"\s", "", str(d.get("gstin") or "")).upper()
    if g and not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]", g):
        raise ValueError("GSTIN: 15 characters, for example 36ABCDE1234F1Z5.")
    d["gstin"] = g
    people = []
    for c in d.get("contacts") if isinstance(d.get("contacts"), list) else []:
        c = {"name": text(c.get("name"), 120), "designation": text(c.get("designation"), 80), "phone": text(c.get("phone"), 40), "email": text(c.get("email"), 120), "role": pick(c.get("role"), ROLES)} if isinstance(c, dict) else {}
        if not any(c.values()):
            continue
        if not c["name"]:
            raise ValueError("Enter the name of each additional contact.")
        if not email_ok(c["email"]):
            raise ValueError(f"Email of {c['name']}: not a valid address.")
        people.append(c)
    d["contacts"] = people[:10]
    d["close_reason"] = pick(d.get("close_reason"), REASONS.get(d["stage"], ()))
    before = (old or {}).get("stage")
    if d["stage"] in ("Lost", "Disqualified") and not d["close_reason"] and not (before == d["stage"] and (old.get("lost_reason") or d["lost_reason"])):
        raise ValueError(f"Select the reason the lead was {d['stage'].lower()}. It is used in the win and loss analysis.")
    return d


def clean_activity(a, by, at):
    """One call, meeting, visit, message or note, as it is kept on the lead."""
    kind = a.get("kind") if isinstance(a, dict) and a.get("kind") in ACTIVITIES else None
    if not kind:
        raise ValueError("Select the type of activity.")
    on = clean_date(a.get("on"), "Date of the activity") or date.today().isoformat()
    if on > date.today().isoformat():
        raise ValueError("The date of an activity cannot be in the future. Enter a planned activity as the next action.")
    note = text(a.get("note"), 1000)
    if not note:
        raise ValueError("Enter the outcome or remarks of the activity.")
    return {"kind": kind, "on": on, "with": text(a.get("with"), 120), "note": note, "by": by, "at": at}


def since_stage(d):
    """The day the lead entered its present stage."""
    h = d.get("history") or []
    return str((h[-1].get("at") if h else d.get("created_at")) or "")[:10]


def last_touch(d):
    """The day of the latest activity, or when there is none, the day the lead was recorded."""
    return max((a.get("on") or "" for a in d.get("activities") or []), default="") or str(d.get("created_at") or "")[:10]


def lead_row(d, quotes_by_id, today=None):
    qs = [quotes_by_id[q] for q in d.get("quote_ids") or [] if q in quotes_by_id]
    qst = [q.get("status") or "Draft" for q in qs]
    hint, stage = "", d.get("stage") or "New"
    if "Won" in qst and stage != "Won":
        hint = "A quotation is Won: mark the lead Won"
    elif qst and all(s == "Lost" for s in qst) and stage != "Lost":
        hint = "Every quotation is Lost"
    nd, acts, open_ = days_to(d.get("next_date"), today), d.get("activities") or [], stage not in CLOSED
    idle, here = days_to(last_touch(d), today), days_to(since_stage(d), today)
    outreach = sorted(a["on"] for a in acts if a.get("kind") != "Note")
    first = (days_to(outreach[0], date.fromisoformat(str(d["created_at"])[:10])) if outreach and re.match(r"\d{4}-\d\d-\d\d", str(d.get("created_at") or "")) else None)
    return {"id": d["id"], "doc_no": d.get("doc_no") or "", "company": d.get("company") or "", "contact": d.get("contact") or "", "phone": d.get("phone") or "", "email": d.get("email") or "", "city": d.get("city") or "",
            "requirement": (d.get("requirement") or "")[:140], "category": d.get("category") or "", "source": d.get("source") or "", "sline": d.get("sline") or "", "sector": d.get("sector") or "", "priority": d.get("priority") or "",
            "customer_kind": d.get("customer_kind") or "", "checks": len(d.get("checks") or []), "close_reason": d.get("close_reason") or "",
            "stage": stage, "probability": d.get("probability") or 0, "est_value": d.get("est_value") or "0",
            "weighted": s2(D(d.get("est_value")) * D(d.get("probability") or 0) / 100), "expected_close": d.get("expected_close") or "",
            "owner": d.get("owner") or d.get("created_by") or "", "next_action": d.get("next_action") or "", "next_date": d.get("next_date") or "",
            "overdue": nd is not None and nd < 0 and open_, "activities": len(acts), "last_activity": max((a.get("on") or "" for a in acts), default=""),
            "idle": max(0, -idle) if open_ and idle is not None else 0, "stage_days": max(0, -here) if here is not None else 0, "first_response": None if first is None else max(0, first),
            "quotes": [{"id": q["id"], "no": q.get("quote_no") or "", "status": q.get("status") or "Draft"} for q in qs],
            "hint": hint, "tender_id": d.get("tender_id") or "", "updated_at": d.get("updated_at") or ""}


def _sum(rows, k):
    return s2(sum((D(r[k]) for r in rows), Decimal(0)))


def _rate(won, lost):
    return round(100 * won / (won + lost)) if won + lost else None


def pipeline(rows, today=None):
    t = today or date.today()
    open_ = [r for r in rows if r["stage"] not in CLOSED]
    by_stage = [{"stage": s, "count": len(rs), "value": _sum(rs, "est_value"), "weighted": _sum(rs, "weighted")} for s, _ in STAGES for rs in [[r for r in rows if r["stage"] == s]]]
    months, m0 = [], date(t.year, t.month, 1)
    for k in range(6):
        y, mth = m0.year + (m0.month - 1 + k) // 12, (m0.month - 1 + k) % 12 + 1
        rs = [r for r in open_ if r["expected_close"] == f"{y}-{mth:02d}"]
        months.append({"month": f"{y}-{mth:02d}", "count": len(rs), "weighted": _sum(rs, "weighted"), "value": _sum(rs, "est_value")})
    late = [r for r in open_ if r["expected_close"] and r["expected_close"] < m0.isoformat()[:7]]
    count = lambda rs, s: sum(1 for r in rs if r["stage"] == s)  # noqa: E731
    by_source = []
    for s in SOURCES:
        rs = [r for r in rows if r["source"] == s]
        if rs:
            won, lost = count(rs, "Won"), count(rs, "Lost")
            by_source.append({"source": s, "count": len(rs), "open": sum(1 for r in rs if r["stage"] not in CLOSED), "won": won, "lost": lost, "win_rate": _rate(won, lost), "won_value": _sum([r for r in rs if r["stage"] == "Won"], "est_value")})
    why = {}
    for r in rows:
        if r["stage"] in ("Lost", "Disqualified"):
            why[(r["stage"], r["close_reason"] or "Not recorded")] = why.get((r["stage"], r["close_reason"] or "Not recorded"), 0) + 1
    first = [r["first_response"] for r in rows if r["first_response"] is not None]
    # a disqualified lead was never a chance to win, so it does not lower the win rate
    return {"open": len(open_), "open_value": _sum(open_, "est_value"), "weighted": _sum(open_, "weighted"), "by_stage": by_stage, "by_month": months,
            "past_month": len(late), "follow_up": sum(1 for r in open_ if r["overdue"]), "idle": sum(1 for r in open_ if r["idle"] >= IDLE_DAYS),
            "no_action": sum(1 for r in open_ if not r["next_date"]), "win_rate": _rate(count(rows, "Won"), count(rows, "Lost")),
            "by_source": sorted(by_source, key=lambda x: (-x["count"], x["source"])), "reasons": [{"stage": k[0], "reason": k[1], "count": n} for k, n in sorted(why.items(), key=lambda x: (-x[1], x[0]))],
            "first_response": round(sum(first) / len(first), 1) if first else None}


def options():
    """What the lists on the screen offer."""
    return {"stages": STAGES, "closed": CLOSED, "sources": SOURCES, "priorities": PRIORITIES, "kinds": KINDS, "sectors": SECTORS, "roles": ROLES, "checks": CHECKS, "activities": ACTIVITIES, "reasons": REASONS, "idle_days": IDLE_DAYS}
