# ruff: noqa: F811 - s is a fixture of test_trade.py
"""From the order to the P&L (2.0.0): the three purchase routes, requests, stores, line status, people, subcontracting, what can be billed, and the copy for Tally."""
import io
import json
import re
import xml.etree.ElementTree as ET  # noqa: N817, S405 - our own file

import pytest
from conftest import ahead
from flow import Flow
from test_trade import call, s, sums, total  # noqa: F401 - a fixture

from apex import books, buy, process, ready, site, stores, tally
from apex.practice import lines_of


@pytest.fixture
def f(s):
    return Flow(s)


def won(f, s, margin=25):
    """One job up to its order: (opportunity, BOQ, order, project id)"""
    s.do("sales", "save_master", "customer", {"name": "Lotus Clinics", "address": "Plot 5, Hyderabad - 500081", "state_code": "36", "phone": "040 1234"})
    o, b, r, q = f.quoted(margin)
    s.agree("quote", s.trade.store().get_quote(q))
    s.do("sales", "set_status", q, "Sent")
    so = s.order({"address": "Plot 5, Hyderabad"}, "", "", [], ahead(-20), ahead(40), "PO/9", from_quote=q)
    return o, b, so, s.project(so)["id"]


def known(s, *names):
    for n in names:
        s.known({"name": n, "state_code": "36", "gstin": "", "address": "Hyderabad"})


def test_route_c_uses_the_prices_of_the_quotation(f, s):
    o, b, so, pid = won(f, s)
    assert f.one("opps", o)["stage"] == "Won" and f.one("opps", o)["ordered"] == so["id"]
    page = f.get("manager", f"/projects/{pid}/buy")
    assert "Beta Systems, ₹ 3,600" in page and "3,600" not in f.get("site", f"/projects/{pid}/buy")
    ids = [str(x[0]) for x in f.sql("SELECT id FROM order_lines WHERE project_id = ? ORDER BY pos", pid)]
    to = f.post("manager", f"/projects/{pid}/buy", pick=ids)
    assert "page:pos" in to, "two vendors, two POs"
    pos = s.trade.store().load_docs("purchase", None)[0]
    assert sorted((p["vendor"]["name"], [x["rate"] for x in p["items"]]) for p in pos) == [("Alpha Traders", ["42", "500"]), ("Beta Systems", ["3600"])]
    with pytest.raises(Exception, match="not in the vendor list"):
        s.do("manager", "set_vendor_status", "vendor_po", pos[0]["id"], "Issued", {})
    known(s, "Alpha Traders", "Beta Systems")
    for p in pos:
        s.agree("vendor_po", s.trade.store().get_doc("purchase", p["id"]))
        s.do("manager", "set_vendor_status", "vendor_po", p["id"], "Issued", {})
    rows = {x["descr"]: x for x in site.status(s.con, pid)}
    assert rows["IP dome camera, 4 MP"]["on_po"] == 40
    assert not f.sql("SELECT 1 FROM passed WHERE what LIKE '%without a comparison%'"), "they came from an RFQ"
    f.post("manager", f"/projects/{pid}/buy", "Select at least one line", pick=ids)
    # a cancelled PO gives the price back
    s.do("owner", "set_vendor_status", "vendor_po", next(p["id"] for p in pos if p["vendor"]["name"] == "Beta Systems"), "Cancelled", {"reason": "Wrong address"})
    assert len(f.sql("SELECT id FROM locks WHERE po = ''")) == 1
    sums(s)


def test_requests_need_approval_only_outside_the_order(f, s):
    _o, _b, _so, pid = won(f, s)
    lid = f.sql("SELECT id FROM order_lines WHERE project_id = ? ORDER BY pos", pid)[0][0]
    f.post("site", "/requests/new", kind="Material", purpose="Project", project_id=str(pid), needed=ahead(5), order_line_id=[str(lid)], o_qty=["30"])
    r = f.last("requests")
    assert f.one("requests", r)["status"] == "Approved" and "₹" not in f.get("site", f"/requests/{r}")
    f.post("site", "/requests/new", "on the order", kind="Material", purpose="Project", project_id=str(pid), needed=ahead(5), order_line_id=[str(lid)], o_qty=["30"])
    f.post("site", "/requests/new", kind="Material", purpose="Project", project_id=str(pid), needed=ahead(5), order_line_id=[str(lid)], o_qty=["30"], reason="Breakage")
    r2 = f.last("requests")
    assert f.one("requests", r2)["status"] == "Waiting For Approval"
    f.post("site", f"/requests/{r2}/move", "approved by a Project Manager", rev=1, to="Approved")
    f.post("manager", f"/requests/{r2}/move", rev=1, to="Approved")
    f.post("manager", "/requests/new", kind="Purchase", purpose="Office", needed=ahead(5), line=["hq"], descr=["Printer"], make=[""], qty=["1"], unit=["nos."], cost=["12000"])
    r3 = f.last("requests")
    f.post("manager", f"/requests/{r3}/move", "Another person must approve", rev=1, to="Approved")
    f.post("owner", f"/requests/{r3}/move", rev=1, to="Approved")
    page = f.client("manager").get(f"/requests/{r3}/po", headers={"Sec-Fetch-Dest": "iframe"}).text
    more = json.loads(re.search(r'data-more="([^"]*)"', page)[1].replace("&#34;", '"'))
    assert more["items"][0]["request_line"] and more["purpose"] == "Office"
    d = s.do("manager", "new_vendor_doc", "vendor_po", "VA")
    d.update(vendor={"name": "Office Mart", "state_code": "36"}, items=more["items"], sline="it", purpose="Office", date=ahead(0), delivery_date=ahead(3))
    d = s.do("manager", "save_vendor_doc", "vendor_po", d)
    assert f.one("requests", r3)["status"] == "Ordered"


def stock_po(f, s, qty=100, rate="250", no="S1"):
    known(s, "Trial Cables")
    d = s.do("manager", "new_vendor_doc", "vendor_po", "VA")
    d.update(vendor={"name": "Trial Cables", "state_code": "36"}, purpose="Stock", sline="it", date=ahead(-10), delivery_date=ahead(-2), items=[{"type": "item", "desc": "CAT6 cable", "hsn": "85444920", "qty": str(qty), "unit": "metre", "rate": rate, "gst_pct": "18", "sline": "it"}])
    d = s.agree("vendor_po", s.do("manager", "save_vendor_doc", "vendor_po", d))
    s.do("manager", "set_vendor_status", "vendor_po", d["id"], "Issued", {})
    return d, s.got(d, qty, ahead(-6), no)


def test_stock_is_an_asset_until_it_goes_to_a_project(f, s):
    _o, _b, _so, pid = won(f, s)
    po, grn = stock_po(f, s)
    po2, _g2 = stock_po(f, s, 50, "300", "S2")
    assert [(x["left"], x["value"]) for x in stores.board(s.con, 1)] == [(150, 4000000)]
    s.vendor_bill(po, "TC/1", ahead(-5), 25000, 4500)
    s.vendor_bill(po2, "TC/2", ahead(-5), 15500, 2790)                 # ₹ 500 above its PO
    sums(s)
    assert total(s, 2201, "it") == 4050000 and total(s, 4001) == 0, "nothing is a cost yet"
    lid = f.sql("SELECT id FROM order_lines WHERE project_id = ? AND descr LIKE 'CAT6%'", pid)[0][0]
    f.post("site", "/requests/new", kind="Material", purpose="Project", project_id=str(pid), needed=ahead(5), order_line_id=[str(lid)], o_qty=["120"])
    r = f.last("requests")
    rl = f.sql("SELECT id FROM request_lines WHERE request_id = ?", r)[0][0]
    assert "Issue From Store" in f.get("manager", f"/requests/{r}") and "150" in f.get("manager", f"/stores/transfer?request={r}")
    key = stores.key("CAT6 cable", "metre")
    f.post("manager", "/stores/transfer", "only 150", request=str(r), store_id="1", to=f"p{pid}", day=ahead(-1), item=[key], qty=["500"], request_line_id=[str(rl)])
    f.post("manager", "/stores/transfer", request=str(r), store_id="1", to=f"p{pid}", day=ahead(-1), item=[key], qty=["120"], request_line_id=[str(rl)])
    assert f.one("requests", r)["status"] == "Ordered"
    cost, _ = books.project_money(s.con, pid)
    assert cost == 100 * 25000 + 20 * 30000, "the oldest first"
    assert next(x for x in site.status(s.con, pid) if x["id"] == lid)["Delivered"] == 120
    own = f.sql("SELECT id FROM stores WHERE project_id = ?", pid)[0][0]
    f.post("site", "/stores/use", store_id=str(own), item=key, kind="Used", qty="100", day=ahead(0))
    f.post("site", "/stores/use", "Note", store_id=str(own), item=key, kind="Wasted", qty="5", day=ahead(0))
    f.post("site", "/stores/use", store_id=str(own), item=key, kind="Wasted", qty="5", day=ahead(0), note="Cut ends")
    f.post("manager", "/stores/transfer", "only 15", store_id=str(own), to="1", day=ahead(0), item=[key], qty=["16"], request_line_id=[""])
    f.post("manager", "/stores/transfer", store_id=str(own), to="1", day=ahead(0), item=[key], qty=["15"], request_line_id=[""])
    assert books.project_money(s.con, pid)[0] == 100 * 25000 + 5 * 30000
    assert sum(x["left"] for x in stores.board(s.con, 1)) == 45
    f.post("manager", "/stores/use", store_id="1", item=key, kind="Count", qty="44", day=ahead(0), note="Counted")
    assert total(s, 4009) == 30000
    with pytest.raises(Exception, match="left the store"):
        s.do("owner", "cancel_grn", grn["id"], "Wrong")
    assert stores.gap(s.con, ahead(0)) == {"it": -50000}
    f.post("accounts", "/stores/level", day=ahead(0))
    assert stores.gap(s.con, ahead(0)) == {} and total(s, 2201) == sum(x["value"] for x in stores.board(s.con, 1))
    for who in ("owner", "manager", "site", "accounts"):
        page = f.get(who, "/stores")
        assert ("₹" in page) == (who != "site"), who
    sums(s)


def test_stock_received_and_not_billed_is_right_at_the_month_end(f, s):
    stock_po(f, s)
    assert stores.gap(s.con, ahead(0)) == {} and [(r["account"], r["amount"]) for r in buy.received_not_billed(s.con, ahead(0))] == [(2201, 2500000)]


def test_surplus_of_a_project_goes_to_the_store(f, s):
    _o, _b, so, pid = won(f, s)
    a = lines_of(so)[1]
    po = s.vendor_po({"name": "Trial Cables", "state_code": "36"}, so, [{"type": "item", "desc": "CAT6 cable", "hsn": "85444920", "qty": "600", "unit": "metre", "rate": "40", "gst_pct": "18", "so_line": a["line_id"], "sline": "it"}], ahead(-10), ahead(-2))
    s.got(po, 600, ahead(-6), "C1")
    x = buy.stock(s.con, pid)[0]
    f.post("manager", f"/projects/{pid}/surplus", "bill for this material is not booked", po_line_id=str(x["id"]), qty="100", day=ahead(0))
    s.vendor_bill(po, "TC/1", ahead(-5), 24000, 4320)
    f.post("manager", f"/projects/{pid}/surplus", po_line_id=str(x["id"]), qty="100", day=ahead(0))
    assert books.project_money(s.con, pid)[0] == 2000000 and total(s, 2201) == 400000 and buy.stock(s.con, pid)[0]["left"] == 500
    assert next(r for r in site.status(s.con, pid) if r["descr"] == "CAT6 cable")["Delivered"] == 500
    sums(s)


def test_line_status_steps_and_tests(f, s):
    _o, _b, _so, pid = won(f, s)
    rows = f.sql("SELECT id, descr FROM order_lines WHERE project_id = ? ORDER BY pos", pid)
    cam = rows[0][0]
    f.post("site", f"/projects/{pid}/progress", day=ahead(0), order_line_id=[str(cam)], qty=["10"], place=[""])
    f.post("site", f"/projects/{pid}/tests", "10 is installed", step="Tested", day=ahead(0), id=[str(cam)], qty=["12"])
    f.post("site", f"/projects/{pid}/tests", step="Tested", day=ahead(0), id=[str(cam)], qty=["10"], report="T/1")
    f.post("site", f"/projects/{pid}/tests", step="Commissioned", day=ahead(0), id=[str(cam)], qty=["12"], reason="Two more were tested by the customer")
    assert f.sql("SELECT process FROM passed WHERE what LIKE 'Item%'") == [(5,)]
    f.post("site", f"/projects/{pid}/tests", "Note", step="Commissioned", day=ahead(0), id=[str(cam)], qty=["-2"])
    f.post("site", f"/projects/{pid}/tests", step="Commissioned", day=ahead(0), id=[str(cam)], qty=["-2"], note="Counted twice")
    x = next(r for r in site.status(s.con, pid) if r["id"] == cam)
    assert (x["Installed"], x["Tested"], x["Commissioned"]) == (10, 10, 10) and x["package"] == "CCTV"
    f.post("manager", f"/projects/{pid}/steps", id=[str(r[0]) for r in rows], place=["Ground floor"] * 3, package=["CCTV", "CCTV", "False Ceiling"], **{f"Installed{r[0]}": "yes" for r in rows}, **{f"Delivered{rows[0][0]}": "yes"})
    assert next(r for r in site.status(s.con, pid) if r["id"] == cam)["steps"] == ("Delivered", "Installed")
    assert "Ground floor" in f.get("site", f"/projects/{pid}/lines?by=place") and "By location" in f.get("owner", f"/projects/{pid}/lines")
    f.post("manager", f"/projects/{pid}/papers", kind="Kick-Off", scope="As ordered", stages="30/60/10", drawings="Yes", budget="Yes", team="Ravi", risks="")
    assert f.sql("SELECT status FROM work WHERE title LIKE 'Kick-Off:%'") == [("Completed",)]


def test_attendance_and_the_site_sheet(f, s):
    from openpyxl import load_workbook
    _o, _b, _so, pid = won(f, s)
    f.post("owner", "/workers", name="Ravi Kumar", trade="Electrician", rate="900", from_day=ahead(-30))
    f.post("owner", "/workers", name="Suresh", trade="Helper", rate="600", from_day=ahead(-30))
    a, b = (r[0] for r in f.sql("SELECT id FROM workers ORDER BY id"))
    f.post("site", f"/projects/{pid}/attendance", day=ahead(-1), worker=[str(a), str(b)], part=["1", "0.5"], vendor=["Gang of Rao", ""], people=["6", ""], note=["", ""])
    assert site.people_on(s.con, pid, ahead(-1)) == 7 and site.cost_of_days(s.con, pid) == (1.5, 120000)
    f.post("owner", "/workers", id=str(a), rev="1", name="Ravi Kumar", trade="Electrician", active="yes", rate="1000", from_day=ahead(0))
    assert site.cost_of_days(s.con, pid)[1] == 120000, "the day keeps its rate"
    assert "900" not in f.get("site", "/workers") and "1,000" not in f.get("manager", "/workers") and "1,000" in f.get("owner", "/workers")
    r = f.client("site").post(f"/projects/{pid}/sheet/new", data={"csrf": f.client("site").token, "day": ahead(0)})
    wb = load_workbook(io.BytesIO(r.data))
    wb["Attendance"]["D4"] = 1
    wb["Work"]["F4"], wb["Work"]["G4"], wb["Work"]["J4"] = 8, 6, "T/9"
    wb["Report"]["B5"] = "Cameras fixed on the ground floor"
    buf = io.BytesIO()
    wb.save(buf)
    up = lambda who, ok=True: f.post(who, f"/projects/{pid}/sheet", ok, file=(io.BytesIO(buf.getvalue()), "sheet.xlsx"))  # noqa: E731
    up("site", "imported by a Project Manager")
    up("manager")
    up("manager", "imported already")
    x = site.status(s.con, pid)[0]
    assert (x["Installed"], x["Tested"]) == (8, 6) and site.people_on(s.con, pid, ahead(0)) == 1
    assert f.sql("SELECT people, work FROM site_days") == [(1, "Cameras fixed on the ground floor")]
    f.get("site", "/attendance"), f.get("owner", "/attendance"), f.get("site", f"/projects/{pid}/attendance?day={ahead(-1)}")


def work_order(f, s, so, pid):
    a = lines_of(so)[2]
    known(s, "Rao Interiors")
    d = s.do("manager", "new_vendor_doc", "vendor_po", "VA")
    d.update(vendor={"name": "Rao Interiors", "state_code": "36"}, so_id=so["id"], so_no=so["doc_no"], work_type="Labour Only", sline="in", date=ahead(-15), delivery_date=ahead(20), items=[{"type": "item", "desc": "Mineral fibre ceiling, labour", "hsn": "995477", "qty": "200", "unit": "sq m", "rate": "100", "gst_pct": "18", "so_line": a["line_id"], "sline": "in"}])
    d = s.agree("vendor_po", s.do("manager", "save_vendor_doc", "vendor_po", d))
    s.do("manager", "set_vendor_status", "vendor_po", d["id"], "Issued", {})
    return d


def test_recoveries_bill_steps_and_site_cash(f, s):
    _o, _b, so, pid = won(f, s)
    w = work_order(f, s, so, pid)
    f.post("manager", "/subcontracting/recoveries/new", "no work order", firm=f"{pid}|Somebody Else", kind="Advance", amount="100", day=ahead(0), note="x")
    f.post("manager", "/subcontracting/recoveries/new", firm=f"{pid}|Rao Interiors", kind="Food, Transport And Lodging", amount="2500", day=ahead(0), note="Food for six days", status="To Recover")
    r = f.last("recoveries")
    f.post("manager", f"/subcontracting/recoveries/{r}", "confirmed by the Accountant", rev="1", to="Recovered", bill="RI/1")
    f.post("accounts", f"/subcontracting/recoveries/{r}", rev="1", to="Recovered", bill="RI/1")
    s.got(w, 50, ahead(-3), "")
    b = s.vendor_bill(w, "RI/1", ahead(-2), 5000, 900)
    assert next(x for x in site.status(s.con, pid) if x["line"] == "in")["Installed"] == 50, "the work of a subcontractor is installed work"
    url = f"/subcontracting/bills/{b['id']}"
    f.post("accounts", url, step="Received")
    f.post("manager", url, "measured first", step="Certified")
    f.post("manager", url, step="Measured")
    f.post("accounts", url, "certified by a Project Manager", step="Certified")
    f.post("manager", url, step="Certified")
    page = f.get("owner", "/subcontracting/bills")
    assert "Certified" in page and "Rao Interiors" in page, page[page.index("<main"):][:3000]
    f.post("accounts", "/site-cash", kind="Given", user_id=str(f.uid("site")), project_id=str(pid), amount="5000", day=ahead(-4), account="2401")
    assert total(s, 2405) == 500000 and total(s, 2401) == -500000
    f.post("site", f"/projects/{pid}/expenses", dated=ahead(-1), line="it", account="4121", amount="1200", note="Auto for cable", payee="Auto", bill_no="", paid_by=str(f.uid("site")))
    x = f.last("expenses")
    f.post("manager", f"/expenses/{x}/decide", rev=f.rev("expenses", x), to="Posted")
    f.post("accounts", "/site-cash/against", id=[str(x)])
    assert total(s, 2405) == 380000 and total(s, 1435) == 0
    m = f.one("expenses", x)["money_id"]
    f.post("accounts", f"/money/{m}/decide", rev=f.rev("moneys", m), to="Reversed", reason="Wrong person")
    assert total(s, 2405) == 500000 and total(s, 1435) == -120000
    f.post("accounts", "/site-cash", "holds", kind="Returned", user_id=str(f.uid("site")), project_id=str(pid), amount="5000.50", day=ahead(0), account="2401")
    f.post("accounts", "/site-cash", kind="Returned", user_id=str(f.uid("site")), project_id=str(pid), amount="5000", day=ahead(0), account="2401")
    assert total(s, 2405) == 0
    assert "5,000" in f.get("site", "/site-cash")
    sums(s)


def test_payment_stages_collection_and_profit(f, s):
    _o, _b, so, pid = won(f, s)
    p = s.project(so)
    save = lambda ok=True, **k: f.post("accounts", f"/projects/{pid}/stages", ok, **{"name": ["Advance", "Delivery", "Handover"], "due_on": ["Advance", "Installed", "Handover"], "pct": ["30", "60", "10"], "lines": [""] * 3, "days": ["0", "30", "30"], "dated": [""] * 3, **k})  # noqa: E731
    save("must add up to 100%", pct=["30", "60", "5"])
    save()
    x = ready.of_project(s.con, p)
    assert x["ready"] == p["value"] * 30 // 100 and "New Proforma Invoice" in f.get("accounts", "/ready")
    cam = f.sql("SELECT id, qty, rate FROM order_lines WHERE project_id = ? ORDER BY pos", pid)[0]
    f.post("site", f"/projects/{pid}/progress", day=ahead(0), order_line_id=[str(cam[0])], qty=["20"], place=[""])
    half = int(20 * float(cam[2]) * 100 * 0.6 + 0.5)
    assert abs(ready.of_project(s.con, p)["ready"] - p["value"] * 30 // 100 - half) <= 2
    a = lines_of(so)[0]
    inv = s.issue(s.bill("invoice", so, {a["line_id"]: 5}, ahead(-5), due_date=ahead(-2)))
    assert [b["number"] for b in ready.open_bills(s.con, late=True)] == [inv["doc_no"]]
    ready.chase(s.con), ready.chase(s.con)
    got = f.sql("SELECT u.username FROM work w JOIN users u ON u.id = w.owner_id WHERE w.title LIKE 'Collect VA/%' ORDER BY 1")
    assert got == [("accounts",), ("sales",)], f.sql("SELECT title, owner_id, ref, status FROM work")
    assert got == [("accounts",), ("sales",)], "once for each, and for both"
    iid = f.sql("SELECT id FROM invoices WHERE ext = ?", inv["id"])[0][0]
    f.post("sales", f"/collections/{iid}", how="Call", on_day=ahead(0), note="Cheque on Friday", promised=ahead(3))
    assert "Cheque on Friday" in f.get("accounts", "/collections")
    ready.chase(s.con)
    assert f.sql("SELECT COUNT(*) FROM work WHERE title LIKE 'Collect VA/%' AND status <> 'Completed'") == [(0,)], "nothing until the promised day"
    for who in ("owner", "manager", "accounts"):
        assert "At completion" in f.get(who, f"/projects/{pid}/profit")
    f.get("site", f"/projects/{pid}/profit", 403)
    page = f.get("accounts", "/accounts/projects")
    assert "Clinic BOQ" in page or "Lotus" in page
    assert "Healthcare" in f.get("owner", "/accounts/projects?by=sector")
    sums(s)


def test_the_file_for_tally(f, s):
    _o, _b, so, pid = won(f, s)
    a = lines_of(so)[0]
    inv = s.issue(s.bill("invoice", so, {a["line_id"]: 5}, ahead(-5)))
    w = work_order(f, s, so, pid)
    s.got(w, 50, ahead(-3), "")
    s.vendor_bill(w, "RI/1", ahead(-2), 5000, 900)
    make = lambda ok=True: f.post("accounts", "/tally/new", ok, since=ahead(-30), upto=ahead(0))  # noqa: E731
    make("name of the company in Tally")
    codes = [r[0] for r in f.sql("SELECT code FROM accounts ORDER BY code")]
    f.post("accounts", "/tally/names", "same ledger name", company="VijethaArc", code=[str(c) for c in codes[:2]], name=["Capital", "Capital"])
    f.post("accounts", "/tally/names", company="VijethaArc Synergies", code=["3001", "3002"], name=["Sales & Works", "Sales & Goods"])
    make()
    make("in a file already")
    t = f.last("tally_files")
    raw = f.client("accounts").get(f"/tally/{t}.xml").data
    root = ET.fromstring(raw)  # noqa: S314 - our own file
    v = root.findall(".//VOUCHER")
    assert len(v) == len(json.loads(f.one("tally_files", t)["entries"])) >= 2
    for x in v:
        assert sum(float(e.findtext("AMOUNT")) for e in x.findall("ALLLEDGERENTRIES.LIST")) == pytest.approx(0)
        for e in x.findall("ALLLEDGERENTRIES.LIST"):
            assert (float(e.findtext("AMOUNT")) < 0) == (e.findtext("ISDEEMEDPOSITIVE") == "Yes")
            if e.findall("BILLALLOCATIONS.LIST"):
                assert sum(float(b.findtext("AMOUNT")) for b in e.findall("BILLALLOCATIONS.LIST")) == pytest.approx(float(e.findtext("AMOUNT")))
    sale = next(x for x in v if x.get("VCHTYPE") == "Sales")
    assert sale.findtext("VOUCHERNUMBER") == inv["doc_no"] and sale.findtext("PARTYLEDGERNAME") == "Lotus Clinics" and b"Sales &amp; " in raw
    names = {x.findtext("LEDGERNAME") for x in root.iter("ALLLEDGERENTRIES.LIST")}
    assert names <= {x.get("NAME") for x in root.iter("LEDGER")}, "every ledger is in the file"
    assert f.client("accounts").get(f"/tally/{t}.xlsx").data[:2] == b"PK"
    f.post("accounts", f"/tally/{t}", rev="1", to="Cancelled", reason="Sent too early")
    assert len(tally.waiting(s.con, "", ahead(0))) == len(v)
    make()


def test_kpis_owners_and_the_review(f, s):
    won(f, s)
    for k in process.KPI:
        for a, b, _ in (process.month(0), process.month(1)):
            process.value(s.con, k, a, b)
    a, b, _ = process.month(0)
    assert process.value(s.con, "win", a, b)["value"] == 100 and process.value(s.con, "win", a, b)["few"]
    assert process.value(s.con, "backed", a, b)["value"] == 100
    want = round(100 * 40 * 200 / (40 * 3800 + 600 * 42 + 200 * 500), 1)
    assert process.value(s.con, "saved", a, b)["value"] == want
    f.post("owner", "/process-owners", "from 1 to 365", clock_lead="abc")
    f.post("owner", "/process-owners", owner1=str(f.uid("sales")), clock_lead="14", target_win="40", step_tasks="yes", step_vendor_check="yes")
    assert process.owner(s.con, 1) == f.uid("sales") and process.clock(s.con, "lead") == 14
    f.post("owner", "/review", process="1", what="Win rate fell", cause="Price", action="Check prices", owner_id=str(f.uid("sales")), due=ahead(10))
    x = f.last("actions")
    f.post("sales", f"/review/{x}", "Result", rev="1", status="Closed", result="")
    f.post("sales", f"/review/{x}", rev="1", status="Closed", result="Two vendors added")
    assert "Two vendors added" in f.get("owner", "/review?m=" + ahead(0)[:7])
    f.get("owner", "/exceptions"), f.get("owner", "/kpis")


def test_a_desk_is_short_and_an_overview_keeps_its_shape(f, s):
    from apex import desk, menu, overview
    won(f, s)
    for who in ("owner", "sales", "designer", "manager", "site", "accounts"):
        d = call(f.client(who), "desk_home", "", token=f.client(who).token)["data"]
        assert d["shown"] == desk.LINES_SHOWN == 5 and len({t["key"] for t in d["tasks"]}) == len(d["tasks"])
        u = s.con.execute("SELECT * FROM users WHERE username = ?", (who,)).fetchone()
        for x in menu.tree(u, "/"):
            o = overview.build(s.con, u, x["key"], overview.F())
            assert len(o["steps"]) <= 6 and len(o["need"]) <= 3 and len(o["kpis"]) <= 3, (who, x["key"])
            f.get(who, f"/overview/{x['key']}?period=year&set=1")


def test_what_is_installed_was_delivered(f, s):
    _o, _b, _so, pid = won(f, s)
    lid = f.sql("SELECT id FROM order_lines WHERE project_id = ? ORDER BY pos", pid)[0][0]
    f.post("site", f"/projects/{pid}/progress", day=ahead(0), order_line_id=[str(lid)], qty=["3"], place=["Ground floor"])
    r = next(x for x in site.status(s.con, pid) if x["id"] == lid)
    assert r["Installed"] == 3 and r["Delivered"] == 3
