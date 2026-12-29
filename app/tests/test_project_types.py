# ruff: noqa: F811 - s is a fixture of test_trade.py
"""The three types of project: internal, against a sales order, and with the sales order awaited."""
import pytest
from test_review_money import ask
from test_trade import CUST, VEND, call, day, job, lines_of, s, sign_in, sums, total  # noqa: F401 - s is a fixture

from apex import books, bridge, db, desk, plan, starts
from apex.practice import line


def who(s, name):
    return s.con.execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()


def start(s, kind="Awaited", **f):
    if kind == "Awaited" and "customer_id" not in f:
        with db.tx(s.con):
            f["customer_id"] = s.app.config["BRIDGE"]._party(s.con, "customers", CUST)
    f = {"kind": kind, "title": "Early start" if kind == "Awaited" else "New office", "site": "Cherlapally", "start": day(-20), "handover": day(40), "manager_id": who(s, "owner")["id"], "budget": "300000",
         **({"lines": ["it"], "value": "500000"} if kind == "Awaited" else {"line": "hq", "account": "2001"}), **f}
    pid = starts.create(s.con, who(s, "owner"), f)
    return s.con.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()


def again(s, p):
    return s.con.execute("SELECT * FROM projects WHERE id = ?", (p["id"],)).fetchone()


def po_for(s, p, items=None, **more):
    d = s.do("manager", "new_vendor_doc", "vendor_po", None)
    d |= {"vendor": VEND, "items": items or [{**line("cam", 10, rate="5000"), "sline": ""}], "date": day(-15), "delivery_date": day(-5), "deliver_to": "Site", "sline": "", "project_ref": p["ref"], "project_no": p["number"], **more}
    return d


def bought(s, p, **more):
    po = s.agree("vendor_po", s.do("manager", "save_vendor_doc", "vendor_po", po_for(s, p, **more)))
    s.do("manager", "set_vendor_status", "vendor_po", po["id"], "Issued", {})
    return s.trade.store().get_doc("purchase", po["id"])


def order(s, p, **more):
    o = s.do("sales", "new_order", "VA")
    o |= {"customer": dict(CUST), "subject": "The order", "date": day(-2), "delivery_date": day(60), "sline": "it", "cust_po_no": "PO/77", "items": [line("cam", 10), line("fix", 1)], "project_ref": p["ref"], "project_no": p["number"], **more}
    return o


# ------------------------------------------------------------------ internal
def test_an_internal_project_books_its_purchases_to_its_account_head(s):
    p = start(s, "Internal")
    assert p["kind"] == "Internal" and p["value"] == 0 and p["budget"] == 30000000
    assert [t["title"] for t in s.con.execute("SELECT title FROM tasks WHERE project_id = ? ORDER BY pos", (p["id"],))][0] == "Project start"
    po = bought(s, p)
    o = s.con.execute("SELECT o.project_id, l.line, l.account FROM pos o JOIN po_lines l ON l.po_id = o.id WHERE o.ext = ?", (po["id"],)).fetchone()
    assert tuple(o) == (p["id"], "hq", 2001)
    assert plan.money_of(s.con, p)["to_come"] == 5000000
    s.vendor_bill(po, "TC/1", day(-8), 50000, 9000)
    assert total(s, 2001, "hq") == 5000000
    m = plan.money_of(s.con, p)
    assert (m["spent"], m["to_come"], m["billed"], m["margin"]) == (5000000, 0, 0, None), "an asset bought for it is its cost"
    assert not books.month_end(s.con, db.today()) or all(x["what"] not in ("Unbilled revenue", "Unearned revenue") for x in books.month_end(s.con, db.today()))
    sums(s)


def test_an_internal_project_needs_a_head_that_fits_its_service_line(s):
    with pytest.raises(db.Problem, match="kept by service line"):
        start(s, "Internal", account="4001")
    assert start(s, "Internal", account="4001", line="it")["lines"] == "it"
    with pytest.raises(db.Problem, match="Account head"):
        start(s, "Internal", account="3002")
    assert s.con.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 1, "nothing is left of what was refused"


def test_an_internal_project_is_closed_directly_and_can_be_cancelled(s):
    p, u = start(s, "Internal"), who(s, "owner")
    with pytest.raises(db.Problem, match="not completed"):
        plan.end_project(s.con, u, p["id"], {"to": "Closed", "rev": p["rev"], "reason": ""})
    with pytest.raises(db.Problem, match="cannot become"):
        plan.end_project(s.con, u, p["id"], {"to": "Handed Over", "rev": p["rev"], "reason": "x"})
    s.con.execute("UPDATE tasks SET status = 'Done' WHERE project_id = ?", (p["id"],))
    s.con.commit()
    plan.end_project(s.con, u, p["id"], {"to": "Closed", "rev": p["rev"], "reason": ""})
    plan.end_project(s.con, u, p["id"], {"to": "Live", "rev": again(s, p)["rev"], "reason": "More to do"})
    plan.end_project(s.con, u, p["id"], {"to": "Cancelled", "rev": again(s, p)["rev"], "reason": "Not needed"})
    assert again(s, p)["status"] == "Cancelled"
    d = po_for(s, p)
    assert "not active" in ask(s, "manager", "save_vendor_doc", "vendor_po", d)["error"]


# ------------------------------------------------------------------ sales order awaited
def test_work_goes_on_unchanged_when_the_sales_order_arrives(s):
    p = start(s)
    assert (p["kind"], p["value"], p["est_value"]) == ("Awaited", 50000000, 50000000)
    po = bought(s, p)
    b = s.vendor_bill(po, "TC/1", day(-8), 50000, 9000)
    alone = s.vendor_bill(None, "R/9", day(-7), 1000, 180, vendor=dict(VEND), cost_account="4001", sline="it", project_ref=p["ref"])
    r = s.do("accounts", "new_bill", "receipt", "VA")
    r |= {"customer": dict(CUST), "amount": "100000", "date": day(-6), "ref": "UTR1", "project_ref": p["ref"], "project_no": p["number"]}
    r = s.do("accounts", "save_bill", "receipt", r)
    assert s.con.execute("SELECT project_id FROM moneys WHERE ext = ?", (r["id"],)).fetchone()[0] == p["id"] 
    assert plan.money_of(s.con, p)["spent"] == 5100000
    entries, tasks = s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0], s.con.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    o = s.agree("order", s.do("sales", "save_order", order(s, p)))
    q = again(s, p)
    assert (q["ext"], q["kind"], q["number"], q["so_no"], q["title"], q["po_number"], q["handover"]) == (o["id"], "Order", p["number"], o["doc_no"], "The order", "PO/77", day(60))
    assert s.con.execute("SELECT COUNT(*) FROM projects WHERE status = 'Live'").fetchone()[0] == 1, "no second project"
    assert s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == entries and s.con.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == tasks
    assert q["value"] == 10 * 895000 + sum(plan.worth(x, x["qty"]) for x in plan.order_lines(s.con, p["id"])[1:])
    store = s.trade.store()
    for f, i in (("purchase", po["id"]), ("vendor_bills", b["id"]), ("vendor_bills", alone["id"]), ("payments", r["id"])):
        assert store.get_doc(f, i)["so_id"] == o["id"], f
    v = s.do("accounts", "bill_from_order", "invoice", o["id"])
    assert v, "it can be billed now"
    s.con.execute("UPDATE mirror SET ver = ''")
    s.con.commit()
    s.app.config["BRIDGE"].all()
    assert s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == entries
    assert plan.money_of(s.con, again(s, p))["spent"] == 5100000
    sums(s)
    a = s.do("sales", "amend_order", o["id"])                                            # and it follows the order from now on
    a["items"][0]["qty"] = "14"
    s.do("sales", "save_order", a, a["version"])
    assert again(s, p)["value"] > q["value"]


def test_the_budget_entered_stays_when_the_order_has_no_cost(s):
    p = start(s)
    s.do("sales", "save_order", order(s, p, items=[{**line("cam", 10), "cost": ""}]))
    assert again(s, p)["budget"] == 30000000


def test_what_does_not_fit_is_refused_before_it_is_saved(s):
    p, own = start(s), start(s, "Internal")
    other = {"name": "Another Company", "gstin": "", "state_code": "36", "address": "Road 1"}
    assert "another customer" in ask(s, "sales", "save_order", order(s, p, customer=other))["error"]
    assert "internal project" in ask(s, "sales", "save_order", order(s, own))["error"]
    assert "not found" in ask(s, "sales", "save_order", order(s, {"ref": "awaited:none", "number": "X"}))["error"]
    assert not s.trade.store().load_docs("orders", None)[0]
    o = job(s)
    d = po_for(s, p, so_id=o["id"], so_no=o["doc_no"])
    assert "not both" in ask(s, "manager", "save_vendor_doc", "vendor_po", d)["error"]
    po = bought(s, p)
    po["project_ref"] = own["ref"]
    assert "cannot be changed" in ask(s, "manager", "save_vendor_doc", "vendor_po", po, po["version"])["error"]
    s.do("sales", "save_order", order(s, p))
    assert "now has sales order" in ask(s, "manager", "save_vendor_doc", "vendor_po", po_for(s, p))["error"]
    assert "now has sales order" in ask(s, "sales", "save_order", order(s, p))["error"], "an order is linked once"
    sums(s)


def test_nothing_is_billed_or_handed_over_before_the_order(s):
    p, u = start(s), who(s, "owner")
    c = s.app.test_client()
    sign_in(c, "owner")
    assert "no sales order" in c.get(f"/projects/{p['id']}/ra", follow_redirects=True).get_data(as_text=True)
    assert "no sales order" in c.get(f"/projects/{p['id']}/bill", follow_redirects=True).get_data(as_text=True)
    s.con.execute("UPDATE tasks SET status = 'Done'")
    s.con.commit()
    with pytest.raises(db.Problem, match="sales order is not linked"):
        plan.end_project(s.con, u, p["id"], {"to": "Handed Over", "rev": p["rev"], "reason": "Certificate 1"})
    with pytest.raises(db.Problem, match="has none"):
        plan.save_change(s.con, u, p["id"], {"title": "More", "reason": "Asked", "days": "0"}, [{"line": "it", "descr": "x", "hsn": "", "qty": "1", "unit": "nos.", "cost": "1", "rate": "2", "gst_pct": "18"}])


def test_an_order_saved_without_choosing_the_project_is_linked_afterwards(s):
    p, o = start(s), job(s)
    c = s.app.test_client()
    sign_in(c, "owner")
    page = c.get(f"/projects/{p['id']}").get_data(as_text=True)
    assert "Link Sales Order" in page and o["doc_no"] in page
    old = s.project(o)
    post = lambda path, **f: c.post(path, data={**f, "csrf": token(c)}, follow_redirects=True).get_data(as_text=True)  # noqa: E731
    assert "Sales order linked" in post(f"/projects/{p['id']}/link-order", order=o["id"], rev=p["rev"])
    q = again(s, p)
    assert (q["ext"], q["kind"], q["value"]) == (o["id"], "Order", old["value"]) and again(s, old)["status"] == "Cancelled"
    assert len(plan.order_lines(s.con, p["id"])) == 2 and not plan.order_lines(s.con, old["id"])
    sums(s)


def test_an_order_whose_own_project_is_in_use_is_not_taken_over(s):
    p, o = start(s), job(s)
    s.vendor_po(VEND, o, [line("cam", 1, rate="5000", so_line=lines_of(o)[0]["line_id"])], day(-15), day(-5))
    c = s.app.test_client()
    sign_in(c, "owner")
    t = c.post(f"/projects/{p['id']}/link-order", data={"order": o["id"], "rev": p["rev"], "csrf": token(c)}, follow_redirects=True).get_data(as_text=True)
    assert "already has work" in t and again(s, p)["kind"] == "Awaited" and not s.trade.store().get_doc("orders", o["id"]).get("project_ref")


def token(c):
    import re
    return re.search(r'name="csrf" value="([^"]+)"', c.get("/projects/new?type=Internal").get_data(as_text=True))[1]


def test_a_power_cut_while_linking_heals_at_the_next_start(s, monkeypatch):
    p = start(s)
    po = bought(s, p)
    monkeypatch.setattr(starts, "stamp", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    ask(s, "sales", "save_order", order(s, p))
    assert again(s, p)["kind"] == "Awaited" and bridge.waiting(s.con)
    monkeypatch.undo()
    s.app.config["BRIDGE"].all()
    assert again(s, p)["kind"] == "Order" and s.trade.store().get_doc("purchase", po["id"])["so_id"]
    sums(s)


# ------------------------------------------------------------------ pages
def test_pages_of_each_type(s):
    a, i, o = start(s, order_by=day(-1)), start(s, "Internal"), s.project(job(s))
    c = s.app.test_client()
    sign_in(c, "owner")
    get = lambda u: c.get(u).get_data(as_text=True)  # noqa: E731
    t = get("/projects/new")
    assert all(x in t for x in starts.TYPES.values())
    for u in ("Internal", "Awaited"):
        assert c.get(f"/projects/new?type={u}").status_code == 200
    r = c.post("/projects/new", data={"kind": "Awaited", "title": "Typed", "lines": ["in", "re"], "csrf": token(c)})
    page = r.get_data(as_text=True)
    assert r.status_code == 400 and 'value="Typed"' in page and page.count(" checked") == 2, "what was typed stays"
    t = get("/projects")
    assert all(x["title"] in t for x in (a, i, o)) and "New Project" in t
    t = get("/projects?type=Internal")
    assert i["title"] in t and a["title"] not in t and o["title"] not in t
    for p in (a, i, o):
        for x in ("", "/plan", "/material", "/site", "/money"):
            assert c.get(f"/projects/{p['id']}{x}").status_code == 200, (p["kind"], x)
        t = get(f"/projects/{p['id']}")
        assert ("Variation Orders" in t) == (p["kind"] == "Order")
    assert "Create Sales Order" in get(f"/projects/{a['id']}") and "The sales order is awaited" in get(f"/projects/{a['id']}")
    assert any("Obtain the sales order" in x["title"] for x in desk.needs(s.con, who(s, "owner")))
    rows = c.get("/app-projects").get_json()
    assert {x["number"]: x["uses"] for x in rows} == {a["number"]: ["po", "vbill", "receipt", "so"], i["number"]: ["po", "vbill"]}
    r = c.post(f"/projects/{a['id']}", data={"title": "Renamed", "site": "", "handover": a["handover"], "manager_id": a["manager_id"], "value": "600000", "budget": "1", "lines": ["it", "in"], "rev": a["rev"], "csrf": token(c)})
    assert r.status_code == 302 and (again(s, a)["title"], again(s, a)["value"], again(s, a)["lines"]) == ("Renamed", 60000000, "in,it")
    e = s.app.test_client()
    sign_in(e, "site")
    assert e.get("/app-projects").get_json() == [] and e.get("/projects/new").status_code == 403 and e.get(f"/projects/{a['id']}").status_code == 200


def test_an_update_keeps_every_older_project_as_one_against_an_order(s):
    p = s.project(job(s))
    assert (p["kind"], p["ref"], p["so_no"]) == ("Order", "", p["number"])


def test_an_awaited_project_is_cancelled_only_when_nothing_is_open_on_it(s):
    p, u = start(s), who(s, "owner")
    bought(s, p)
    with pytest.raises(db.Problem, match="purchase order is still open"):
        plan.end_project(s.con, u, p["id"], {"to": "Cancelled", "rev": p["rev"], "reason": "Customer withdrew"})


def test_an_amended_po_and_one_cancelled_order_keep_the_books_equal(s):
    p = start(s)
    po = bought(s, p)
    a = s.do("manager", "amend_vendor_po", po["id"])
    a["items"][0]["qty"] = "12"
    s.do("manager", "save_vendor_doc", "vendor_po", a, a["version"])
    o = s.do("sales", "save_order", order(s, p))
    s.do("sales", "set_order_status", o["id"], "Cancelled", "Customer withdrew")
    assert again(s, p)["status"] == "Cancelled"
    sums(s)


def test_bills_dated_in_a_closed_month_do_not_stop_the_order_from_being_linked(s):
    p = start(s)
    po = bought(s, p)
    b = s.vendor_bill(po, "TC/1", day(-8), 50000, 9000)
    s.do("owner", "set_period_lock", day(-3))
    n = s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    s.do("sales", "save_order", order(s, p, date=day(0)))
    assert again(s, p)["kind"] == "Order" and s.trade.store().get_doc("vendor_bills", b["id"])["so_id"]
    assert s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == n
    sums(s)
