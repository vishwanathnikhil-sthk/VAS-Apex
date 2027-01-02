# ruff: noqa: F811 - s is a fixture of test_trade.py
"""The work before the order (2.0.0): opportunity, design, final BOQ, RFQs, price lock, margin decision, quotation."""
import io

import pytest
from conftest import ahead
from flow import Flow
from test_trade import s  # noqa: F401 - a fixture


@pytest.fixture
def f(s):
    return Flow(s)


def test_one_job_from_lead_to_quotation(f, s):
    """No line is typed again after the BOQ."""
    lead = s.do("sales", "save_lead", {"company": "Lotus Clinics", "contact": "Dr Rao", "requirement": "CCTV and ceiling", "sline": "in", "est_value": "3000000", "owner": s.who("sales")["name"], "next_date": ahead(2), "next_action": "Call", "stage": "Qualified"})
    page = f.get("sales", f"/opportunities/new?lead={lead['id']}")
    assert "Lotus Clinics" in page and "CCTV and ceiling" in page
    o = f.opp(lead=lead["id"])
    assert f.store().get_doc("leads", lead["id"])["stage"] == "Converted"
    f.post("sales", f"/opportunities/{o}/design", title="Clinic layout", owner_id=f.uid("designer"), due=ahead(5), note="Layout and SLD")
    d = f.last("designs")
    assert f.one("opps", o)["stage"] == "In Design"
    assert f.sql("SELECT title FROM work WHERE owner_id = ?", f.uid("designer")) == [("Prepare the design: Clinic layout",)]
    f.post("designer", f"/designs/{d}/deliverable", name="Ceiling layout", kind="Layout", owner_id=f.uid("designer"), due=ahead(4))
    x = f.last("deliverables")
    go = lambda who, to, ok=True, **k: f.post(who, f"/deliverables/{x}/move", ok, rev=f.rev("deliverables", x), to=to, **k)  # noqa: E731
    go("designer", "For Review", "Add the file first")
    f.post("designer", f"/files/deliverable/{x}", file=(io.BytesIO(b"%PDF-1.7 x"), "layout.pdf"))
    go("designer", "For Review")
    f.post("manager", f"/remarks/deliverable/{x}", text="Show the grid", source="Customer")
    go("manager", "Approved", "still open")
    f.post("designer", f"/remarks/{f.last('remarks')}/close", to="Closed", reply="Grid added")
    go("designer", "Approved", "Another person must approve")
    go("designer2", "Approved")
    assert f.one("designs", d)["status"] == "Approved"
    assert f.sql("SELECT status FROM work WHERE ref = ?", f"/designs/{d}") == [("Completed",)], "its task closed by itself"

    b = f.boq(o)
    assert f.one("boqs", b)["status"] == "Frozen" and f.one("opps", o)["stage"] == "Pricing"
    r = f.rfq(b)
    f.offer(r, "Alpha Traders", [4000, 42, 500], freight="2000")
    f.offer(r, "Beta Systems", [3800, 45])
    f.offer(r, "Beta Systems", [3600, 44], note="After a call")
    page = f.get("sales", f"/rfqs/{r}")
    assert "Not quoted" in page and "First 3,800" in page and "Lowest" in page
    f.lock(r, {0: "Alpha Traders"}, ok="Not the lowest price")
    f.lock(r, {0: ("Beta Systems", 25)})
    f.lock(r, {0: ("Alpha Traders", 15)}, reason="Beta has 25 in stock")
    f.lock(r, {0: ("Alpha Traders", 1)}, ok="locked already")
    f.lock(r, {1: "Alpha Traders"})
    f.prices(b, margin=25)
    f.post("sales", f"/pricing/{b}/move", "needs a cost", to="ask")
    f.prices(b, margin=25, budget=["", "", "480"], budget_note=["", "", "Last job"])
    page = f.get("sales", f"/pricing/{b}")
    assert "Budget rate, not from a vendor" in page
    f.post("sales", f"/pricing/{b}/move", to="ask")
    f.post("sales", f"/pricing/{b}/move", "decided by the Owner or an Admin", to="Approved")
    f.post("owner", f"/pricing/{b}/move", to="Approved")
    q = f.post("sales", f"/pricing/{b}/move", to="quote").rsplit(":", 1)[1]
    doc = f.store().get_doc("quotes", q)
    items = [i for i in doc["items"] if i.get("type") != "section"]
    assert [i["desc"] for i in items] == ["IP dome camera, 4 MP", "CAT6 cable", "Mineral fibre ceiling"] and [i["package"] for i in items] == ["CCTV", "CCTV", "False Ceiling"]
    assert doc["opp_id"] == o and doc["skipped_steps"] == [] and all(i["boq_uid"] for i in items)
    assert f.one("opps", o)["stage"] == "Quoted"
    for who in ("designer",):
        page = f.get(who, f"/boqs/{b}")
        assert 'href="/pricing' not in page and "3,600" not in page
        f.get(who, f"/pricing/{b}", 403), f.get(who, f"/rfqs/{r}", 403)


def test_a_change_after_the_decision_needs_a_new_one(f):
    o = f.opp()
    b = f.boq(o)
    f.prices(b, budget=100, budget_note="Estimate", margin=20)
    f.post("sales", f"/pricing/{b}/move", to="ask")
    f.post("owner", f"/pricing/{b}/move", to="Approved")
    f.prices(b, budget=110, budget_note="Estimate", margin=20)
    assert "counts no longer" in f.get("sales", f"/pricing/{b}")
    f.post("sales", f"/pricing/{b}/move", "does not stand", to="quote")


def test_below_the_minimum_margin_the_owner_decides(f):
    b = f.boq(f.opp())
    f.prices(b, budget=100, budget_note="Estimate", margin=5)
    f.post("sales", f"/pricing/{b}/move", to="ask")
    f.post("admin2", f"/pricing/{b}/move", "Only the Owner", to="Approved")
    f.post("owner", f"/pricing/{b}/move", "Note", to="Approved")
    f.post("owner", f"/pricing/{b}/move", to="Approved", reason="First job for them")
    assert f.sql("SELECT process, reason FROM passed WHERE what LIKE '%below the minimum'") == [(2, "First job for them")]


def test_a_frozen_boq_is_revised_and_keeps_the_prices_that_did_not_change(f):
    o, b, r, q = f.quoted()
    assert "Made from this version" in f.get("sales", f"/boqs/{b}")
    f.post("designer", f"/boqs/{b}", "", rev=1, title="x") if False else None
    f.post("designer", f"/boqs/{b}/move", to="Revise", rev=f.rev("boqs", b), reason="Customer wants 50 cameras")
    n = f.last("boqs")
    rows = f.sql("SELECT uid, package, line, descr, make, unit, qty FROM boq_lines WHERE boq_id = ? ORDER BY pos", n)
    f.post("designer", f"/boqs/{n}", rev=f.rev("boqs", n), title="Clinic BOQ", uid=[x[0] for x in rows[:2]] + [""], package=["CCTV"] * 3, line=["it"] * 3, section=[""] * 3, descr=[rows[0][3], rows[1][3], "Video recorder"], make=["Hikvision", "Finolex", ""], model=[""] * 3, alternatives=[""] * 3, hsn=[""] * 3, unit=["nos.", "metre", "nos."],
           qty=["50", "600", "1"], gst_pct=["18"] * 3)
    page = f.get("designer", f"/boqs/{n}")
    assert "Changed since version 1" in page and "40 to 50" in page and "Removed" in page and "Added" in page
    f.post("designer", f"/boqs/{n}/move", to="For Review", rev=f.rev("boqs", n))
    f.post("manager", f"/boqs/{n}/move", to="Frozen", rev=f.rev("boqs", n))
    assert f.one("boqs", b)["status"] == "Superseded"
    page = f.get("sales", f"/pricing/{n}")
    assert "Part of the quantity" in page and "No price" in page, "40 of 50 cameras have a price; the cable of another make has none"
    assert f.sql("SELECT COUNT(*) FROM locks WHERE boq_id = ?", n)[0][0] == 1


def test_a_price_that_ended_is_not_locked(f):
    r = f.rfq(f.boq(f.opp()))
    f.offer(r, "Alpha Traders", [4000, 42, 500], valid=ahead(0))
    f.sql("UPDATE offers SET valid_until = ?", ahead(-1))
    f.lock(r, {0: "Alpha Traders"}, ok="ended on")
    f.offer(r, "Alpha Traders", [4000, 42, 500], valid=ahead(5))
    f.lock(r, {0: "Alpha Traders"})
    assert "Ends within 7 days" in f.get("sales", "/rfqs/validity")
    k = f.last("locks")
    f.post("sales", f"/locks/{k}/undo", "Reason", reason="")
    f.post("sales", f"/locks/{k}/undo", reason="Customer changed the make")
    assert f.one("locks", k)["undone_why"] == "Customer changed the make"


def test_a_small_job_says_what_was_skipped(f):
    o = f.opp()
    q = f.post("sales", f"/opportunities/{o}/quote").rsplit(":", 1)[1]
    assert f.store().get_doc("quotes", q)["skipped_steps"] == ["Design", "Final BOQ", "Vendor prices", "Margin decision"]
    assert f.sql("SELECT what FROM passed")[0][0].endswith("Design, Final BOQ, Vendor prices, Margin decision")


def test_lost_needs_a_reason_and_can_be_reopened(f):
    o = f.opp()
    f.post("sales", f"/opportunities/{o}/move", "Reason", rev=f.rev("opps", o), to="Lost")
    f.post("sales", f"/opportunities/{o}/move", rev=f.rev("opps", o), to="Lost", why="Price", competitor="Delta")
    page = f.get("sales", "/opportunities/analysis")
    assert "Price" in page and "0%" in page
    f.post("sales", f"/opportunities/{o}/call", how="Call", on_day=ahead(0), note="They ask again", next_on=ahead(2))
    f.post("sales", f"/opportunities/{o}/move", rev=f.rev("opps", o), to="Open")
    assert f.one("opps", o)["stage"] == "Open" and "They ask again" in f.get("sales", f"/opportunities/{o}")


def test_boq_from_a_sheet_and_rates_from_the_vendors_sheet(f):
    from openpyxl import Workbook, load_workbook
    wb = Workbook()
    for row in (["Clinic"], ["S.No", "Description", "Qty", "UOM", "Make"], ["", "CCTV system"], [1, "Dome camera", 12, "nos.", "CP Plus"], [2, "Cable", "1,200", "m", ""]):
        wb.active.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    o = f.opp()
    b = int(f.post("designer", f"/opportunities/{o}/boq", title="From sheet", file=(io.BytesIO(buf.getvalue()), "boq.xlsx")).rsplit("/", 1)[1])
    assert f.sql("SELECT section, descr, qty, unit, make FROM boq_lines WHERE boq_id = ? ORDER BY pos", b) == [("CCTV system", "Dome camera", "12", "nos.", "CP Plus"), ("CCTV system", "Cable", "1200", "m", "")]
    f.post("designer", f"/boqs/{b}/move", rev=f.rev("boqs", b), to="For Review")
    f.post("owner", f"/boqs/{b}/move", rev=f.rev("boqs", b), to="Frozen")
    r = f.rfq(b, ("Alpha Traders",))
    sheet = load_workbook(io.BytesIO(f.client("sales").get(f"/rfqs/{r}/sheet").data))
    sheet.active["G5"], sheet.active["G6"] = 1850, 11.5
    buf = io.BytesIO()
    sheet.save(buf)
    v = f.sql("SELECT id FROM rfq_vendors WHERE rfq_id = ?", r)[0][0]
    f.post("sales", f"/rfq-vendors/{v}/offer", dated=ahead(0), valid_until=ahead(20), sheet=(io.BytesIO(buf.getvalue()), "x.xlsx"))
    assert f.sql("SELECT rate FROM offer_rates ORDER BY id") == [("1850",), ("11.5",)]
    pdf = f.client("sales").get(f"/rfqs/{r}/pdf")
    assert pdf.data[:5] == b"%PDF-"
    from pypdf import PdfReader
    words = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf.data)).pages)
    assert "Dome camera" in words and "Lotus" not in words and "Alpha" not in words


def test_who_may_open_what(f):
    o = f.opp()
    b = f.boq(o)
    for who, url, code in (("site", "/opportunities", 403), ("accounts", "/designs", 403), ("designer", "/rfqs", 403), ("designer", "/pricing", 403), ("site", "/rfqs", 403), ("designer", "/opportunities", 200), ("manager", "/pricing", 200)):
        f.get(who, url, code)
    for url in ("/designs", "/designs?s=mine", "/designs?s=all", "/boqs", "/boqs?s=all", "/rfqs", "/rfqs?s=all", "/rfqs/validity", "/rfqs/new", "/packages", f"/opportunities/{o}/edit", f"/rfqs/new?boq={b}", "/opportunities?s=all&q=cli"):
        f.get("owner", url)
    f.post("owner", "/packages", name="Lifts", line="in")
    assert "Lifts" in f.get("owner", "/packages")


def test_two_packages_cannot_have_one_name(f):
    f.post("owner", "/packages", "There is a package with this name", id="1", name="flooring", line="in", active="yes")
    f.post("owner", "/packages", id="1", name="Ceiling", line="in", active="yes")
