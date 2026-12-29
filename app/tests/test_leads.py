# ruff: noqa: F811 - s is a fixture of test_trade.py
"""Leads: fields, qualification, activities, closing reasons and the pipeline figures."""
from datetime import date

import pytest
from test_review_money import ask
from test_trade import day, s  # noqa: F401 - s is a fixture

from apex.web import create_app  # noqa: F401 - puts trade/ on the path
from core import leads


def lead(s, **f):
    return s.do("sales", "save_lead", {"company": "Trial Hotels", "requirement": "Lobby fit-out", "stage": "New", "source": "Referral", "est_value": "500000", "entity_id": "VA", **f})


def row(s, d):
    return next(r for r in s.do("sales", "list_leads")["rows"] if r["id"] == d["id"])


def test_what_is_entered_is_kept_and_what_is_not_allowed_is_dropped(s):
    d = lead(s, sline="in", priority="High", customer_kind="New customer", sector="Hospitality", role="Influencer", checks=["need", "budget", "nonsense"], gstin="36 abcde1234f1z5", activities=[{"kind": "Call"}], doc_no="FAKE",
             contacts=[{"name": "A Buyer", "role": "Purchase", "email": "a@b.in"}, {}, {"name": "B", "role": "King"}])
    assert (d["sline"], d["priority"], d["checks"], d["gstin"]) == ("in", "High", ["need", "budget"], "36ABCDE1234F1Z5")
    assert [c["name"] for c in d["contacts"]] == ["A Buyer", "B"] and d["contacts"][1]["role"] == ""
    assert not d.get("activities") and d["doc_no"] != "FAKE"
    r = row(s, d)
    assert r["checks"] == 2 and r["idle"] == 0 and r["last_activity"] == ""
    assert "not a valid address" in ask(s, "sales", "save_lead", {**d, "contacts": [{"name": "X", "email": "nothing"}]}, d["version"])["error"]
    assert "15 characters" in ask(s, "sales", "save_lead", {**d, "gstin": "36ABC"}, d["version"])["error"]


def test_an_activity_is_added_and_moves_a_new_lead_on(s):
    d = lead(s)
    n = s.do("sales", "add_lead_activity", d["id"], {"kind": "Note", "note": "Found on the website"})
    assert n["stage"] == "New", "a note is not a contact with the customer"
    n = s.do("sales", "add_lead_activity", d["id"], {"kind": "Call", "on": day(0), "note": "Asked for a visit", "with": "A Buyer", "next_action": "Site visit", "next_date": day(3)})
    assert (n["stage"], n["probability"], n["next_action"], n["next_date"], n["history"][-1]["from"]) == ("Contacted", 15, "Site visit", day(3), "New")
    assert [a["kind"] for a in n["activities"]] == ["Note", "Call"] and n["activities"][1]["by"]
    n = s.do("sales", "add_lead_activity", d["id"], {"kind": "Email", "note": "Sent the layout"})
    assert n["next_action"] == "Site visit", "the planned action stays when none is entered"
    x = s.do("sales", "save_lead", {**n, "activities": [], "history": [], "stage": "Qualified"}, n["version"])
    assert len(x["activities"]) == 3 and [h["stage"] for h in x["history"]] == ["Contacted", "Qualified"], "the screen cannot remove what is recorded"
    r = row(s, d)
    assert (r["last_activity"], r["first_response"], r["activities"]) == (day(0), 0, 3)
    for bad, why in (({"kind": "Party", "note": "x"}, "type"), ({"kind": "Call", "note": ""}, "remarks"), ({"kind": "Call", "note": "x", "on": day(2)}, "future")):
        assert why in ask(s, "sales", "add_lead_activity", d["id"], bad)["error"]
    assert not ask(s, "site", "add_lead_activity", d["id"], {"kind": "Call", "note": "x"})["ok"]


def test_closing_a_lead_needs_its_reason(s):
    d = lead(s)
    for st in ("Lost", "Disqualified"):
        assert "Select the reason" in ask(s, "sales", "save_lead", {**d, "stage": st}, d["version"])["error"]
    assert "Select the reason" in ask(s, "sales", "save_lead", {**d, "stage": "Lost", "close_reason": "Location not served"}, d["version"])["error"], "a reason of the other outcome does not count"
    d = s.do("sales", "save_lead", {**d, "stage": "Disqualified", "close_reason": "Location not served"}, d["version"])
    lead(s, company="Two", stage="Lost", close_reason="Price")
    lead(s, company="Three", stage="Won")
    p = s.do("sales", "list_leads")["pipeline"]
    assert p["win_rate"] == 50 and p["open"] == 0, "a disqualified lead does not lower the win rate"
    assert p["by_source"] == [{"source": "Referral", "count": 3, "open": 0, "won": 1, "lost": 1, "win_rate": 50, "won_value": "500000.00"}]
    assert {(x["stage"], x["reason"]) for x in p["reasons"]} == {("Disqualified", "Location not served"), ("Lost", "Price")}
    assert "disqualified" in ask(s, "sales", "lead_to_quote", d["id"], "")["error"]


def test_a_quotation_takes_what_the_lead_knows(s):
    d = lead(s, sline="it", gstin="29ABCDE1234F1Z5", site_address="Plot 9, Bengaluru", contact="A Buyer", phone="9000000000")
    q = s.do("sales", "lead_to_quote", d["id"], "")
    q = s.do("sales", "get_quote", q["quote_id"])
    assert (q["sline"], q["site_address"], q["customer"]["gstin"], q["customer"]["state_code"], q["customer"]["contact"]) == ("it", "Plot 9, Bengaluru", "29ABCDE1234F1Z5", "29", "A Buyer")
    n = s.do("sales", "get_lead", d["id"])
    assert n["stage"] == "Proposal" and n["history"][-1]["stage"] == "Proposal"


def test_a_lead_from_before_these_fields_still_opens_and_saves(s):
    old = {"id": "a" * 32, "doc_no": "LD/1", "company": "Old", "stage": "Lost", "lost_reason": "Too costly", "source": "Referral", "est_value": "100.00", "probability": 0, "created_at": "2026-01-02T10:00:00+05:30"}
    s.trade.store().save_doc("leads", old, None, True, "lead")
    d = s.do("sales", "get_lead", old["id"])
    assert row(s, d)["close_reason"] == "" and s.do("sales", "save_lead", {**d, "notes": "x"}, d["version"])["lost_reason"] == "Too costly"
    r = leads.lead_row({"id": "b", "company": "Bare"}, {})
    assert r["idle"] == 0 and r["stage"] == "New" and r["first_response"] is None


def test_a_lead_with_no_activity_is_counted(s):
    r = leads.lead_row({"id": "c", "company": "Quiet", "stage": "Qualified", "created_at": "2026-05-01T09:00:00", "activities": [{"kind": "Call", "on": "2026-05-03", "note": "x"}]}, {}, date(2026, 5, 20))
    assert (r["idle"], r["stage_days"], r["first_response"]) == (17, 19, 2)
    assert leads.pipeline([r], date(2026, 5, 20))["idle"] == 1 and leads.pipeline([r])["no_action"] == 1


@pytest.mark.parametrize("bad", [None, "x", [1], [{"name": 5}], {"a": 1}])
def test_odd_input_never_breaks_a_lead(bad):
    d = leads.clean_lead({"company": "X", "contacts": bad, "checks": bad, "stage": bad if not isinstance(bad, (list, dict)) else "New"})
    assert isinstance(d["contacts"], list) and isinstance(d["checks"], list)


def test_my_desk_opens_with_leads_on_it(s):
    lead(s, next_action="Call back", next_date=day(-1))
    d = s.do("sales", "desk_home", "sales")
    assert any("Call back" in t["title"] for t in d["tasks"])
