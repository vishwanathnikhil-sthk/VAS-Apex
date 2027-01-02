import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PORTS = 10 * int(os.environ.get("PYTEST_XDIST_WORKER", "gw0")[2:])      # tests that run side by side start their servers on ports of their own
sys.path.insert(0, str(ROOT))

from apex import access, db, sales  # noqa: E402
from apex.web import create_app  # noqa: E402

PW = "blue river seven"
PEOPLE = {"owner": "Owner", "owner2": "Owner", "admin": "Admin", "sales": "Sales", "sales2": "Sales", "pm": "Project Manager", "site": "Site Engineer", "acc": "Accountant"}


def ahead(n):
    return (date.today() + timedelta(days=n)).isoformat()


class World:
    """An Apex with people and a little data, and short ways to use it."""

    def __init__(self, folder):
        self.app = create_app(folder, testing=False)
        self.app.config["OLD_WAYS"] = True                       # these worlds work the pages from before 0.4.0, whose records must stay readable and whose rules the accounts still use
        self.path = self.app.config["DB"]
        self.con = db.connect(self.path)
        with db.tx(self.con):
            for u, r in PEOPLE.items():
                access.add_user(self.con, None, u, u.title() + " Person", r, PW, must_change=False)

    def u(self, name):
        return self.con.execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()

    def client(self, name=None):
        c = self.app.test_client()
        if name:
            r = c.post("/sign-in", data={"username": name, "password": PW})
            assert r.status_code == 302, r.text
        return c

    def token(self, c):
        return re.search(r'name="csrf" value="([^"]+)"', c.get("/help").text)[1]

    def post(self, c, url, data=None, json=None, **kw):
        t = self.token(c)
        if json is not None:
            return c.post(url, json=json, headers={"X-CSRF": t}, **kw)
        return c.post(url, data={"csrf": t, **(data or {})}, **kw)

    def q(self, qid):
        return self.con.execute("SELECT * FROM quotes WHERE id = ?", (qid,)).fetchone()

    def customer(self, name="Sri Lakshmi Hospitals", gstin="", state="36"):
        return sales.save_customer(self.con, self.u("sales"), {"name": name, "gstin": gstin, "state_code": state})

    def enquiry(self, cid, title="Third floor fit-out", line="in"):
        return sales.save_enquiry(self.con, self.u("sales"), {"customer_id": cid, "title": title, "line": line, "value": "2500000", "owner_id": self.u("sales")["id"], "follow_up": ahead(2)})

    def quote(self, cid=None, lines=None, by="sales", **head):
        cid = cid or self.customer(f"Customer {self.con.execute('SELECT COUNT(*) FROM customers').fetchone()[0]}")
        qid = sales.new_quote(self.con, self.u(by), {"customer_id": cid, "title": "Office work", "line": "in"})
        self.fill(qid, lines, by, **head)
        return qid

    def fill(self, qid, lines=None, by="sales", **head):
        q = self.q(qid)
        d = {"rev": q["rev"], "title": q["title"], "site": "Hyderabad", "dated": q["dated"], "valid_until": q["valid_until"], "terms": q["terms"], "disc_pct": "0", "lines": lines or good_lines(), **head}
        return sales.save_quote(self.con, self.u(by), qid, d)


def item(cost="100", rate="150", qty="10", gst="18", descr="Gypsum partition", **k):
    return {"kind": "item", "descr": descr, "unit": "sq m", "qty": qty, "cost": cost, "rate": rate, "gst_pct": gst, **k}


def section(line="in", descr="Partitions"):
    return {"kind": "section", "line": line, "descr": descr}


def good_lines():
    return [section(), item(), item(cost="905", rate="1200", descr="Mineral fibre ceiling"), section("it", "Networking"), item(cost="2780", rate="3450", qty="24", descr="CAT6A data point")]


@pytest.fixture
def w(tmp_path):
    x = World(tmp_path)
    yield x
    x.con.close()


@pytest.fixture(autouse=True)
def vendors_are_known(request, monkeypatch):
    """The tests from before 2.0 issue POs to vendors they make up on the way. The check of a new vendor has its own tests in test_delivery, where it stays on."""
    from apex import process
    if request.module.__name__ not in ("test_delivery", "test_presale", "test_pages"):
        real = process.on
        monkeypatch.setattr(process, "on", lambda con, step: step != "vendor_check" and real(con, step))
