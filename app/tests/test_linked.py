# ruff: noqa: F811 - s is a fixture of test_trade.py
"""What is changed in one place has changed everywhere it is linked to (1.0.9): names, erased details, the read-only switch, search, and who still has work."""
import pytest
from test_leads import lead
from test_roles import call, ok
from test_trade import day, job, s  # noqa: F401 - s is a fixture


def post(s, who, url, **data):
    call(s, who, "app_info")
    c, t = s.clients[who]
    return c.post(url, data={"csrf": t, **data})


def rename(s, kind, old, new):
    m = next(x for x in s.do("owner", "list_master", kind)["rows"] if x["name"] == old)
    return s.do("owner", "save_master", kind, {**m, "name": new})


def master(s, kind, name, **f):
    return s.do("owner", "save_master", kind, {"name": name, "state_code": "36", **f})


def test_a_renamed_customer_stays_one_customer(s):
    m = master(s, "customer", "Trial Hotels", contact="A Buyer", phone="9000000001")
    o = job(s, customer={"name": "Trial Hotels", "state_code": "36", "master_id": m["id"]})
    before = s.con.execute("SELECT id, name FROM customers").fetchall()
    rename(s, "customer", "Trial Hotels", "Trial Resorts")
    after = s.con.execute("SELECT id, name FROM customers").fetchall()
    assert [r["id"] for r in after] == [r["id"] for r in before] and [r["name"] for r in after] == ["Trial Resorts"], "one record in the accounts, under the new name"
    assert {r["customer"] for r in s.do("owner", "list_orders")["rows"]} == {"Trial Resorts"}
    assert [r["name"] for r in s.do("owner", "list_master", "customer")["rows"]] == ["Trial Resorts"], "the old name does not come back from the documents"
    assert s.trade.store().get_doc("orders", o["id"])["customer"]["name"] == "Trial Hotels", "the document keeps the name it was made with"
    r = call(s, "owner", "save_master", "customer", {"name": "Trial Hotels", "state_code": "36"})
    assert not r["ok"] and "earlier name of Trial Resorts" in r["error"], "the documents of the first would move to the second"
    rename(s, "customer", "Trial Resorts", "Trial Hotels")          # and back again
    assert {r["customer"] for r in s.do("owner", "list_orders")["rows"]} == {"Trial Hotels"} and s.con.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 1


def test_a_renamed_vendor_keeps_its_tax_details(s):
    master(s, "vendor", "Old Traders")
    v = s.con.execute("SELECT * FROM vendors WHERE name = 'Old Traders'").fetchone()
    s.con.execute("UPDATE vendors SET tds_kind = 'Contractors', tds_pct = '2', tax_at = ? WHERE id = ?", (day(0), v["id"]))
    rename(s, "vendor", "Old Traders", "New Traders")
    call(s, "accounts", "app_info")
    for name in ("Old Traders", "New Traders"):
        r = s.clients["accounts"][0].get("/accounts/tds-now", query_string={"vendor": name}).get_json()
        assert r["known"] and r["kind"] == "Contractors", name
    assert s.con.execute("SELECT COUNT(*) FROM vendors").fetchone()[0] == 1


def test_a_product_with_a_new_description_keeps_its_prices(s):
    p = s.do("owner", "save_master", "product", {"desc": "Camera", "unit": "Nos"})
    job(s, items=[{"type": "item", "desc": "Camera", "qty": "2", "unit": "Nos", "rate": "500", "cost": "300", "gst_pct": "18", "sline": "it"}])
    s.do("owner", "save_master", "product", {**p, "desc": "Dome camera, 4 MP"})
    rows = [r for r in s.do("owner", "list_master", "product")["rows"] if "amera" in r["desc"]]
    assert [r["desc"] for r in rows] == ["Dome camera, 4 MP"] and rows[0]["last_sell"]["rate"] == "500"


def test_an_erased_contact_is_erased_in_the_accounts_too(s):
    m = master(s, "customer", "Trial Hotels", contact="A Buyer", phone="9000000001", email="a@b.in")
    assert s.con.execute("SELECT contact FROM customers").fetchone()[0] == "A Buyer"
    s.do("owner", "erase_contact", "customer", m["id"])
    assert tuple(s.con.execute("SELECT contact, phone, email FROM customers").fetchone()) == ("", "", "")


def test_a_renamed_user_keeps_their_leads_and_quotations(s):
    lead(s, company="Trial Hotels", next_action="Call", next_date=day(-1))
    uid = s.who("sales")["id"]
    assert post(s, "owner", f"/users/{uid}", do="save", name="Ravi Kumar", role="Sales").status_code == 302
    assert {r["owner"] for r in ok(s, "sales", "list_leads")["rows"]} == {"Ravi Kumar"}
    assert any("Trial Hotels" in t["title"] and t["late"] for t in ok(s, "sales", "desk_home", "")["tasks"])
    assert "Trial Hotels" in s.clients["sales"][0].get("/workspace").text
    assert ok(s, "sales", "get_lead", ok(s, "sales", "list_leads")["rows"][0]["id"])["owner"] == "Ravi Kumar"
    r = post(s, "owner", f"/users/{uid}", do="switch")
    assert r.status_code == 302 and "1 open record is still assigned" in s.clients["owner"][0].get("/users").text


def test_the_read_only_switch_holds_everywhere(s):
    f = {"title": "Renew the lease", "due": day(3), "owner_id": str(s.who("site")["id"])}
    s.do("owner", "set_readonly", True, "A laptop was lost")
    r = post(s, "manager", "/workspace/new", **f)
    assert r.status_code == 400 and "read-only" in r.text and not s.con.execute("SELECT 1 FROM work").fetchone()
    assert s.clients["manager"][0].get("/workspace").status_code == 200, "it can still be read"
    s.do("owner", "set_readonly", False, "")
    assert post(s, "manager", "/workspace/new", **f).status_code == 302


def test_search_finds_every_kind_of_record_and_only_what_may_be_opened(s):
    lead(s, company="Trial Hotels", requirement="Lobby")
    o = job(s)
    post(s, "owner", "/workspace/new", title="Quiet lease matter", due=day(3), owner_id=str(s.who("accounts")["id"]))
    kinds = {r["label"] for r in ok(s, "owner", "search_all", "Trial")}
    assert "Lead" in kinds
    assert any(r["label"] == "Project" and r["id"].startswith("/projects/") for r in ok(s, "site", "search_all", o["doc_no"]))
    assert not [r for r in ok(s, "site", "search_all", "Trial Hotels") if r["label"] == "Lead"], "a Site Engineer opens no leads"
    assert [r["label"] for r in ok(s, "accounts", "search_all", "lease matter")] == ["Task"] and not ok(s, "sales", "search_all", "lease matter")
    assert ok(s, "owner", "search_all", "100%_ '\"") == []


@pytest.mark.parametrize("who", ["owner", "accounts"])
def test_an_excel_file_of_the_accounts_is_in_the_exports_log(s, who):
    call(s, who, "app_info")
    assert s.clients[who][0].get("/accounts/trial?as=xlsx").status_code == 200
    assert any("Trial" in r["ref"] for r in s.do("owner", "exports_log", "")["rows"])
