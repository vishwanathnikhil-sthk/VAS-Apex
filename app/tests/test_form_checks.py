# ruff: noqa: F811 - s is a fixture
"""The Checks box of the editor: what a document needs before it is saved or issued (trade/core/formchecks.py, document_checks)."""
import copy

import pytest
from test_review_money import ask
from test_trade import CUST, VEND, day, s  # noqa: F401 - s is a fixture

from core import formchecks  # noqa: E402, I001

NEW = {"quote": ("new_quote", "save_quote"), "so": ("new_order", "save_order"), "pi": ("new_bill", "save_bill"), "inv": ("new_bill", "save_bill")}
GSTIN = "36ABCDE1234F1Z1"
FULL = {"date": day(0), "subject": "Test", "valid_until": day(20), "cust_po_no": "PO-1", "cust_po_date": day(0), "delivery_date": day(20), "payment_terms": "30 days",
        "vendor_ref_no": "Q-1", "deliver_to": "Site", "sline": "it"}


def line(desc, qty, rate):
    return {"type": "item", "desc": desc, "hsn": "8531", "unit": "Nos", "qty": str(qty), "rate": str(rate), "gst_pct": "18"}


def said(r, level):
    return [w["msg"] for w in r["warnings"] if w["level"] == level]


def blank(s, kind):
    if kind in ("vq", "po"):
        return s.do("owner", "new_vendor_doc", {"vq": "vendor_quote", "po": "vendor_po"}[kind])
    return s.do("owner", NEW[kind][0], *({"pi": ["proforma"], "inv": ["invoice"]}.get(kind, [])))


def save(s, kind, d):
    if kind in ("vq", "po"):
        return ask(s, "owner", "save_vendor_doc", {"vq": "vendor_quote", "po": "vendor_po"}[kind], d)
    return ask(s, "owner", NEW[kind][1], *({"pi": ["proforma"], "inv": ["invoice"]}.get(kind, [])), d)


@pytest.mark.parametrize("kind", ["so", "vq", "po", "pi", "inv"])
def test_what_is_needed_before_saving_is_what_the_save_refuses(s, kind):
    d, who = blank(s, kind), "vendor" if kind in ("vq", "po") else "customer"
    d[who] = {}
    assert any(who in m.lower() for m in said(s.do("owner", "document_checks", kind, d), "error")) and not save(s, kind, d)["ok"]
    if kind in ("so", "vq", "po"):
        d[who] = {**(VEND if who == "vendor" else CUST), "gstin": "36ABCDE1234F1Z9"}
        assert any("GSTIN" in m for m in said(s.do("owner", "document_checks", kind, d), "error")) and not save(s, kind, d)["ok"]
    d[who] = dict(VEND if who == "vendor" else CUST)
    assert not said(s.do("owner", "document_checks", kind, d), "error") and save(s, kind, d)["ok"]


@pytest.mark.parametrize("kind", ["so", "inv"])
def test_a_line_without_a_service_line_is_needed_before_saving(s, kind):
    d = {**blank(s, kind), "customer": dict(CUST), "items": [line("Panel", 1, 100)]}
    asked = lambda: [w["field"] for w in s.do("owner", "document_checks", kind, d)["warnings"] if w["level"] == "error"]      # noqa: E731
    assert asked() == ["sline"] and "service line" in save(s, kind, d)["error"]
    d["items"] = [{"type": "section", "desc": "Cabling", "sline": "it"}, *d["items"]]      # the section says it for its lines
    assert asked() == []
    d["items"][0].pop("sline")
    assert asked() == ["sline"]
    d["sline"] = "it"
    assert asked() == [] and save(s, kind, d)["ok"]


@pytest.mark.parametrize("kind", ["quote", "so", "vq", "po", "pi"])
def test_a_full_document_has_nothing_to_say_and_each_gap_is_named(kind):
    who = "vendor" if kind in ("vq", "po") else "customer"
    party = {"name": "A", "gstin": "", "state_code": "36", "address": "Road 1", **({"gstin": GSTIN} if kind == "po" else {})}
    d = {**FULL, who: party, "items": [line("Panel", 2, 100)]}
    assert formchecks.needed(kind, d) == []
    for k in ("date", *(x[0] for x in formchecks.FILL[kind])):
        assert [w["field"] for w in formchecks.needed(kind, {**d, k: ""})] == [k]
    for k, v in (("desc", " "), ("hsn", ""), ("qty", "0"), ("rate", "")):
        x = copy.deepcopy(d)
        x["items"] = [{"type": "section", "desc": ""}, line("One", 1, 1), {**line("Two", 1, 1), k: v}]
        w, = formchecks.needed(kind, x)
        assert (w["level"], w["field"], w["row"]) == ("warn", k, 2) and "row 3" in w["msg"]
    assert formchecks.needed(kind, {**d, "items": []})[0]["msg"] == "There are no line items."


@pytest.mark.parametrize("kind", ["quote", "so", "vq", "po", "pi", "inv", "cn"])
def test_the_name_and_the_date_are_needed_on_every_document(kind):
    """As on screen, where Save stops without them (trade/ui/a11y.js)."""
    assert {w["field"] for w in formchecks.needed(kind, {"items": []}) if w["level"] == "error"} == {"customer.name", "date"}


def test_an_invoice_says_what_is_needed_before_issue(s):
    d = blank(s, "inv")
    d["customer"], d["items"], d["sline"] = {**CUST, "address": ""}, [{**line("Panel", 1, 100), "hsn": ""}], "it"
    r = s.do("owner", "document_checks", "inv", d)
    assert not said(r, "error") and any("address" in m for m in said(r, "issue")) and any("HSN" in m for m in said(r, "issue"))


def test_checks_follow_the_rights_and_change_nothing(s):
    d = blank(s, "po")
    before = copy.deepcopy(d)
    s.do("owner", "document_checks", "po", d)
    assert d == before
    assert not ask(s, "owner", "document_checks", "letter", d)["ok"] and not ask(s, "owner", "document_checks", None, d)["ok"]
    assert ask(s, "sales", "document_checks", "po", d)["ok"] == ask(s, "sales", "vendor_po_checks", d)["ok"]
    assert ask(s, "site", "document_checks", "inv", blank(s, "inv"))["ok"] == ask(s, "site", "bill_checks", "invoice", d)["ok"]
    for bad in ({}, {"customer": None, "items": [None]}, {"items": "x"}, None, []):
        r = ask(s, "owner", "document_checks", "so", bad)
        assert r["ok"] or "logged" not in r["error"], r
