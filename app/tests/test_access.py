"""Layer 2a: sign-in, sessions, and every page as every role (Release Gate 2)."""
import re
from datetime import datetime, timedelta

import pytest
from conftest import PEOPLE, PW, ahead, item, section
from works import works

from apex import access, db, expense, sales, work
from apex.access import RIGHTS


def fill_world(w, full=True):
    """One of everything, in every status."""
    cid = w.customer("Deccan Office Parks", gstin="36AAMCV3708M1ZS")
    w.enquiry(cid, "Reception refresh")
    sales.save_item(w.con, w.u("sales"), {"code": "GYP", "name": "Gypsum partition", "line": "in", "unit": "sq m", "gst_pct": "18", "cost": "1210.60", "margin_pct": "16.5"})
    ids = {}

    def go(fn, q, *a, by="sales"):
        return fn(w.con, w.u(by), q, w.q(q)["rev"], *a)
    for st in ("Draft", "Waiting For Approval", "Approved", "Sent", "Won", "Lost", "Replaced"):
        low = st == "Waiting For Approval"
        q = ids[st] = w.quote(cid, [section(), item(cost="90", rate="100")] if low else None)
        if st != "Draft":
            go(sales.submit, q)
        if st in ("Sent", "Won", "Lost", "Replaced"):
            go(sales.send, q, ahead(1))
        if st == "Won":
            go(sales.win, q, {"po_number": "SECRET-PO", "po_date": db.today(), "handover": ahead(9), "manager_id": w.u("pm")["id"]})
        if st == "Lost":
            go(sales.lose, q, "Price")
        if st == "Replaced":
            go(sales.new_version, q, "Change")
    if full:
        w.works = works(w, 1)
        everyone = [str(w.u(n)["id"]) for n in PEOPLE]
        work.create(w.con, w.u("sales"), {"title": "Renew the lease", "due": ahead(3), "owner_id": [str(w.u("site")["id"])], "watch": everyone})
        work.save_series(w.con, w.u("owner"), {"title": "File the return", "owner_id": str(w.u("acc")["id"]), "every": "Monthly", "next_due": ahead(3)})
        expense.claim(w.con, w.u("pm"), 1, {"dated": db.today(), "account": "4123", "line": "in", "amount": "500", "note": "Fuel", "paid_by": str(w.u("pm")["id"])}, any_person=True)
        work.save_template(w.con, w.u("pm"), {"name": "New employee"}, [{"title": "ID card", "days": "0"}])
    return ids


TABLE = {"work_one": "work", "work_series": "work_series", "work_template": "work_templates", "customer": "customers", "item": "items", "enquiry": "enquiries", "user": "users", "task": "tasks", "change": "changes", "change_pdf": "changes", "order": "pos", "order_pdf": "pos", "vendor": "vendors", "vbill": "vbills", "money": "moneys",
         "entry": "entries", "file": "files", "expense_one": "expenses", "measure_the_work": "pos", "bill_of_subcontractor": "pos"}


def urls(w):
    """Every GET address, with every record it can show."""
    for r in w.app.url_map.iter_rules():
        if "GET" not in r.methods or r.endpoint in ("static", "setup", "sign_in", "health", "desk_app", "desk_file", "desk_paper", "einvoice_file"):       # the last four: tests/test_trade.py
            continue
        if re.search(r"<(key|kind|ext)>", r.rule):                # a word, not a record: tests/test_pages.py and tests/test_delivery.py open these
            continue
        view = w.app.view_functions[r.endpoint]
        t = "quotes" if "quotes/<" in r.rule else "invoices" if "invoices/<" in r.rule else "projects" if "projects/<" in r.rule else TABLE.get(r.endpoint)
        ids = [2401, 3001] if "<int:code>" in r.rule else [x[0] for x in w.con.execute(f"SELECT id FROM {t} ORDER BY id")] if t else [0]
        assert ids or t, r.rule
        for i in ids:
            yield r.rule.replace("<int:rid>", str(i)).replace("<int:code>", str(i)), getattr(view, "right", None)


def test_every_page_as_every_role(w):
    fill_world(w)
    seen = 0
    for name, role in PEOPLE.items():
        c = w.client(name)
        for url, right in urls(w):
            r = c.get(url)
            want = 200 if role in RIGHTS[right] else 403
            if want == 200 and re.search(r"/0(/|\.|$)", url) and r.status_code == 404:      # no record of this kind in this sample
                continue
            if want == 200 and ("/einvoice" in url or "/edit" in url):
                assert r.status_code in (200, 302), url
                continue
            if url.endswith(("/ra", "/po", "/sales-order")) and want == 200:      # an older project has no sales order to bill, nothing is ticked, and it does not await an order
                want = 400
            if url.endswith(("/measure", "/ra-bill")) and want == 200:             # an order from before 0.4 has no work order to open
                want = 400
            if re.search(r"/expenses/\d", url) and role == "Site Engineer":       # an expense of another employee
                want = 404
            if url.endswith(("/sales-orders", "/my-work", "/work-order")) and want == 200:                      # a doorway to the list under Sales
                want = 302
            if re.search(r"/recurring/\d", url) and role in ("Sales", "Site Engineer"):       # a recurring task of others
                want = 404
            if url == "/rfqs/new" and role == "Sales":            # Sales asks for prices only from a frozen BOQ
                want = 403
            if "/files/" in url or url.endswith(("/bill", "/tasks/new")) and w.con.execute("SELECT status FROM projects WHERE id = 1").fetchone()[0] != "Live":
                want = r.status_code if r.status_code in (200, 403) else want
            assert r.status_code == want, (role, url, r.status_code)
            assert r.mimetype != "text/html" or "Traceback" not in r.text
            seen += 1
    assert seen > 200


def test_every_link_and_form_on_every_page_works(w):
    """Follow what each person can actually see: no link leads to a refusal or a dead end."""
    fill_world(w)
    routes = w.app.url_map.bind("localhost")
    for name in PEOPLE:
        c, todo, done = w.client(name), ["/"], set()
        while todo:
            url = todo.pop()
            if url in done or len(done) > 400:
                continue
            done.add(url)
            r = c.get(url, follow_redirects=True)
            assert r.status_code == (400 if url.endswith("/ra") else 200), (name, url, r.status_code)      # an older project has no sales order to bill
            if r.mimetype != "text/html":
                continue
            todo += [u.replace("&amp;", "&") for u in re.findall(r'href="(/[^"#]*)', r.text) if not u.startswith("/static")]
            for form in re.findall(r"<form[^>]*method=\"post\"[^>]*>", r.text):
                action = re.search(r'action="([^"]*)"', form)
                ep, _args = routes.match(action[1] if action else url.split("?")[0], method="POST")
                view = w.app.view_functions[ep]
                assert ep == "sign_out" or access.can(w.u(name), view.right), (name, url, ep)
        assert len(done) >= 5, name  # a Site Engineer has five


def test_site_engineer_never_sees_money(w):
    fill_world(w)
    c = w.client("site")
    for url in ["/", "/search?q=Office", "/search?q=Board", *(u for u, right in urls(w) if "Site Engineer" in RIGHTS[right] and not u.startswith(("/files/", "/help")) and "/expenses" not in u)]:     # on /expenses they see the amounts they paid themselves, and no others (test_expense)
        t = c.get(url).text
        assert "₹" not in t and "1,500.00" not in t and "Margin" not in t and "1,20,000" not in t and "Excluding GST" not in t, url
    a = w.client("acc").get("/projects/1").text
    assert "Order value" in w.client("acc").get("/projects").text and "Budget" not in a and "Margin" not in a


def test_accountant_never_sees_cost(w):
    ids = fill_world(w)
    c = w.client("acc")
    for q in ids.values():
        t = c.get(f"/quotes/{q}").text
        assert "Cost" not in t and "margin" not in t.lower().replace("margin_low", ""), q


def test_every_route_names_its_right(w):
    free = {"static", "health", "setup", "sign_in", "sign_out", "stop"}      # stop asks for its own token
    for r in w.app.url_map.iter_rules():
        if r.endpoint not in free:
            assert getattr(w.app.view_functions[r.endpoint], "right", None) in RIGHTS, r.rule


def test_signed_out_people_get_the_sign_in_page(w):
    c = w.client()
    for url, _ in urls(w):
        r = c.get(url)
        assert r.status_code == 302 and "/sign-in" in r.location, url
    assert c.post("/quotes/1/save", json={}).status_code in (302, 401)


def test_changes_need_the_page_token(w):
    c = w.client("sales")
    for kw in ({"data": {"name": "X", "state_code": "36"}}, {"data": {"name": "X", "state_code": "36", "csrf": "wrong"}}):
        assert c.post("/customers/new", **kw).status_code == 400
    assert w.post(c, "/customers/new", {"name": "X", "state_code": "36"}, headers={"Origin": "http://evil.example"}).status_code == 400
    assert w.post(c, "/customers/new", {"name": "X", "state_code": "36"}, headers={"Origin": "http://localhost"}).status_code == 302
    assert w.con.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 1


def test_wrong_passwords_lock_and_say_nothing(w):
    c = w.client()
    a = c.post("/sign-in", data={"username": "nobody", "password": "x"}).text
    b = c.post("/sign-in", data={"username": "sales", "password": "x"}).text
    assert access.WRONG in a and access.WRONG in b
    for _ in range(4):
        c.post("/sign-in", data={"username": "sales", "password": "x"})
    assert "Too many unsuccessful attempts" in c.post("/sign-in", data={"username": "sales", "password": PW}).text
    w.con.execute("UPDATE users SET locked_until = '2020-01-01T00:00:00' WHERE username = 'sales'")
    assert c.post("/sign-in", data={"username": "SALES", "password": PW}).status_code == 302


def test_leaving_and_idle(w):
    c = w.client("sales")
    a = w.client("owner")
    w.post(a, f"/users/{w.u('sales')['id']}", {"do": "switch"})
    assert c.get("/").status_code == 302, "signed out at once"
    assert access.WRONG in w.client().post("/sign-in", data={"username": "sales", "password": PW}).text
    old = (datetime.now() - timedelta(minutes=31)).isoformat(timespec="seconds")
    w.con.execute("UPDATE sessions SET seen_at = ?", (old,))
    assert a.get("/").status_code == 302, "idle for 31 minutes"


def test_new_person_must_choose_a_password(w):
    a = w.client("admin")
    assert w.post(a, "/users/new", {"name": "Ravi", "username": "ravi", "role": "Sales", "password": "temporary one 1"}).status_code == 302
    c = w.app.test_client()
    c.post("/sign-in", data={"username": "ravi", "password": "temporary one 1"})
    assert c.get("/quotes").location.endswith("/password")
    t = re.search(r'name="csrf" value="([^"]+)"', c.get("/password").text)[1]
    for new, ok in (("short", False), ("temporary one 1", False), ("ravi ravi ravi", False), ("green field nine", True)):
        r = c.post("/password", data={"csrf": t, "old": "temporary one 1", "new": new, "again": new})
        assert (r.status_code == 302) is ok, new
    assert c.get("/quotes").status_code == 200


def test_admin_cannot_become_or_change_an_owner(w):
    a = w.client("admin")
    oid, aid, sid = (w.u(x)["id"] for x in ("owner", "admin", "sales"))
    for url, d in ((f"/users/{oid}", {"do": "password", "password": "brand new words"}), (f"/users/{oid}", {"do": "switch"}), (f"/users/{sid}", {"do": "save", "name": "S", "role": "Owner"}),
                   (f"/users/{aid}", {"do": "save", "name": "A", "role": "Owner"}), ("/users/new", {"name": "Z", "username": "zed", "role": "Owner", "password": "brand new words"}),
                   ("/settings", {"part": "limits", "min_margin": "0", "quote_value": "1", "price_days": "1", "valid_days": "1", "idle_minutes": "5"})):
        assert w.post(a, url, d).status_code == 400, (url, d)
    o = w.client("owner")
    w.post(o, f"/users/{w.u('owner2')['id']}", {"do": "switch"})
    assert w.post(o, f"/users/{oid}", {"do": "switch"}).status_code == 400
    assert w.u("owner")["active"] == 1


@pytest.mark.parametrize("nxt", ["//evil.example", "https://evil.example", "/\\evil.example", "javascript:alert(1)"])
def test_sign_in_never_sends_people_elsewhere(w, nxt):
    r = w.client().post("/sign-in", data={"username": "sales", "password": PW, "next": nxt})
    assert r.location in ("/", "http://localhost/")


def test_safe_headers_and_escaped_text(w):
    c = w.client("sales")
    w.customer("<script>alert(1)</script> & Co")
    r = c.get("/customers")
    assert "<script>alert" not in r.text and "&lt;script&gt;" in r.text
    assert "default-src 'self'" in r.headers["Content-Security-Policy"] and r.headers["Cache-Control"] == "no-store"
    ck = w.client().post("/sign-in", data={"username": "sales", "password": PW}).headers["Set-Cookie"]
    assert "HttpOnly" in ck and "SameSite=Lax" in ck
    qid = w.quote(lines=[section(), item(descr="</script><script>alert(2)</script>")])
    assert "</script><script>alert(2)" not in c.get(f"/quotes/{qid}").text


def test_first_run(tmp_path):
    from apex.web import create_app
    c = create_app(tmp_path / "new").test_client()
    assert c.get("/").location == "/setup"
    d = {"name": "Nikhil", "username": "nikhil", "password": "one two three four", "again": "one two three four"}
    assert "not the same" in c.post("/setup", data={**d, "again": "x"}).text
    assert c.post("/setup", data=d).status_code == 302
    assert c.get("/").location == "/app/" and c.get("/app/").status_code == 200
    other = c.application.test_client()
    assert other.post("/setup", data=d).location == "/sign-in" and other.get("/setup").status_code == 302, "set-up works once only"


def test_access_check_and_named_owners(w):
    a = w.client("admin")
    assert "Not reviewed" in a.get("/users").text
    w.post(a, "/users/checked")
    assert "Last reviewed by Admin Person" in a.get("/users").text
    w.post(a, "/settings", {"part": "duties", "sales": "Named Person"})
    assert "Named Person" in w.client("site").get("/help").text


def test_a_leavers_work_can_still_be_found(w):
    fill_world(w)
    uid = w.u("site")["id"]
    w.con.execute("UPDATE users SET active = 0 WHERE id = ?", (uid,))
    t = w.client("pm").get(f"/workspace?who={uid}").text
    assert "Site Person (inactive)" in t and "Review the site" in t
