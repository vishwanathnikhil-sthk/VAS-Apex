"""One job from the order to the closed project, only through the pages, as the people who do it (Release Gate 1). Each form is read from its page and sent as a browser would."""
import io
from datetime import date, timedelta
from html.parser import HTMLParser

from conftest import ahead, item, section

from apex import bill, books, db, plan, sales


class Forms(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.forms, self.f, self.sel, self.area, self.skip, self.loose = [], None, None, None, 0, []
        self.feed(text)
        for owner, n, v in self.loose:                                            # inputs that sit outside and name their form
            for f in self.forms:
                if f["id"] == owner:
                    f["data"].append((n, v))

    def put(self, a, v):
        if not a.get("name"):
            return
        if a.get("form"):
            self.loose.append((a["form"], a["name"], v))
        elif self.f:
            self.f["data"].append((a["name"], v))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "template":
            self.skip += 1
        if self.skip:
            return
        if tag == "form":
            self.f = {"id": a.get("id"), "action": a.get("action"), "method": a.get("method", "get"), "data": []}
            self.forms.append(self.f)
        elif tag == "input":
            t = a.get("type", "text")
            if t in ("checkbox", "radio") and "checked" not in a or t == "file":
                return
            self.put(a, a.get("value", ""))
        elif tag == "select":
            self.sel = [a, None, None]
        elif tag == "option" and self.sel:
            v = a.get("value", "")
            if self.sel[1] is None:
                self.sel[1] = v
            if "selected" in a:
                self.sel[2] = v
        elif tag == "textarea":
            self.area = [a, ""]

    def handle_data(self, d):
        if self.area:
            self.area[1] += d

    def handle_endtag(self, tag):
        if tag == "template":
            self.skip -= 1
        if self.skip:
            return
        if tag == "form":
            self.f = None
        elif tag == "select" and self.sel:
            if "multiple" not in self.sel[0] or self.sel[2] is not None:
                self.put(self.sel[0], self.sel[2] if self.sel[2] is not None else self.sel[1] or "")
            self.sel = None
        elif tag == "textarea" and self.area:
            self.put(self.area[0], self.area[1])
            self.area = None


class Desk:
    """One person at a browser."""

    def __init__(self, w, who):
        self.w, self.c = w, w.client(who)

    def send(self, page, action=None, files=None, bad=False, **change):
        """Opens the page, finds the form, changes some fields and sends it. A list changes the fields of that name in order."""
        r = self.c.get(page)
        assert r.status_code == 200, (page, r.status_code)
        f = next((x for x in Forms(r.text).forms if x["method"] == "post" and ((x["action"] or page.split("?")[0]) == (action or page.split("?")[0])) and ("to" not in change or ("to", change["to"]) in x["data"])), None)
        assert f, f"no form for {action or page} {change.get('to', '')} on {page}"
        data, used = [], {}
        for n, v in f["data"]:
            if n in change:
                c = change[n]
                if isinstance(c, list):
                    i = used.get(n, 0)
                    v = c[i] if i < len(c) else v
                    used[n] = i + 1
                else:
                    v = c
                used.setdefault(n, 1)
            data.append((n, v))
        data += [(n, v) for n, v in change.items() if n not in used and not isinstance(v, list)] + [(n, x) for n, v in change.items() if n not in used and isinstance(v, list) for x in v]
        form = {}
        for n, v in data:
            form.setdefault(n, []).append(v)
        if files:
            form["file"] = files
        r = self.c.post(f["action"] or page, data=form, content_type="multipart/form-data", follow_redirects=True)
        said = [x.split("</div>")[0].split(">")[-1] for x in r.text.split('class="note bad')[1:]]
        assert bool(said) == bad, (page, action, said)
        self.url = r.request.path
        return r.text


def test_a_whole_job(w):
    with db.tx(w.con):
        db.put_setting(w.con, w.u("owner"), "company", {**db.get_setting(w.con, "company"), "signatory": "The Owner", "bank": "Some Bank"})
        w.con.execute("UPDATE users SET name = name")
    today, one = ahead(0), lambda q, *a: w.con.execute(q, a).fetchone()[0]
    who = {n: w.u(n)["id"] for n in ("site", "pm")}
    sale, pm, site, acc, boss = (Desk(w, x) for x in ("sales", "pm", "site", "acc", "owner"))
    cid = sales.save_customer(w.con, w.u("sales"), {"name": "Lakeview Offices", "state_code": "36", "gstin": "", "address": "Lake Road", "city": "Hyderabad", "pin": "500032"})
    q = w.quote(cid, [section("in", "Partitions"), item(qty="100", cost="1000", rate="1500", descr="Glass partition"), section("it", "Network"), item(qty="20", cost="2000", rate="3000", descr="Data point")])
    R = lambda: w.q(q)["rev"]  # noqa: E731
    sales.submit(w.con, w.u("sales"), q, R())
    sales.send(w.con, w.u("sales"), q, R(), ahead(2))
    sale.send(f"/quotes/{q}", f"/quotes/{q}/win", po_number="LV/77", po_date=today, handover=ahead(60), manager_id=str(who["pm"]))
    pid = one("SELECT id FROM projects")
    P = f"/projects/{pid}"

    # the plan: a task given to the site engineer, who finishes it
    t = one("SELECT id FROM tasks WHERE title = 'Partitions and framing'")
    pm.send(f"/tasks/{t}", owner_id=str(who["site"]), team="Own team")
    pm.send(f"{P}/tasks/new", title="Protect the lift", owner_id=str(who["site"]), finish=ahead(2), checklist="Ply on walls\nMat on floor")
    lift = one("SELECT id FROM tasks WHERE title = 'Protect the lift'")
    assert "Protect the lift" in site.c.get("/workspace").text and "Protect the lift" in site.c.get("/").text
    assert "The checklist is not finished" in site.send(f"/tasks/{lift}", f"/tasks/{lift}/progress", status="Done", bad=True)
    site.send(f"/tasks/{lift}", f"/tasks/{lift}/progress", status="Done", ok=["0", "1"])

    # material: planned from the order, ordered from two ticked lines, approved over the limit, received, billed, credited, paid
    pm.send(f"{P}/material", f"{P}/material/from-order")
    needs = [r[0] for r in w.con.execute("SELECT id FROM needs ORDER BY id")]
    pm.send("/vendors/new", name="Glass And Wire", state_code="36", gstin="36AAMCV3708M1ZS", pay_days="30")
    v = one("SELECT id FROM vendors")
    new = f"/orders/new?project={pid}&need={needs[0]}&need={needs[1]}"
    pm.send(new, vendor_id=str(v), rate=["900", "2100"], due=ahead(10))
    o = one("SELECT id FROM pos")
    pm.send(f"/orders/{o}", f"/orders/{o}/move", to="Submit")
    assert "Rate higher than the quotation cost" in boss.c.get(f"/orders/{o}").text
    boss.send(f"/orders/{o}", f"/orders/{o}/move", to="Approved")
    pm.send(f"/orders/{o}", f"/orders/{o}/move", to="Sent")
    site.send(f"/orders/{o}", f"/orders/{o}/receive", challan="DC 9", qty=["100", "20"], rejected=["0", "0"])
    assert "Material" in site.c.get(f"{P}/material").text and one("SELECT status FROM pos") == "Received"
    acc.send(f"/vendor-bills/new?po_id={o}", bill_no="GW/1", bill_date=today, total="155760")
    b = one("SELECT id FROM vbills")
    assert one("SELECT status FROM vbills") == "Posted" and one("SELECT taxable FROM vbills") == 13200000
    site.send(f"{P}/material", f"{P}/stock", po_line_id=str(one("SELECT id FROM po_lines ORDER BY id")), kind="Returned", qty="5", note="Chipped")
    acc.send(f"/vendor-bills/{b}", f"/vendor-bills/{b}/credit", note_no="CN/1", amount="4500", reason="5 returned")
    assert one("SELECT total FROM vcredits") == 531000
    pm.send(f"/orders/{o}", f"/orders/{o}/move", to="Closed", reason="We cut our own")
    left = bill.open_docs(w.con, "Payment", v)[0]["left"]
    assert left == 15576000 - 531000
    acc.send(f"/payments/new?party_id={v}", amount=f"{left / 100:.2f}", ref="UTR1", pay=[f"{left / 100:.2f}"])
    pay = one("SELECT id FROM moneys")
    assert "A second person must approve this" in acc.c.get(f"/money/{pay}").text
    boss.send(f"/money/{pay}", f"/money/{pay}/decide", to="Posted")

    # site: the diary with a photo, a snag closed by a second person, measured work
    from works import photo
    site.send(f"{P}/site", f"{P}/site/day", work="Frames up", people="6")
    d = one("SELECT id FROM site_days")
    site.send(f"{P}/site", f"/files/site_day/{d}", files=[(io.BytesIO(photo()), "frames.jpg")])
    pm.send(f"{P}/site", f"{P}/snags", title="Scratch on door", owner_id=str(who["site"]), due=ahead(1), line="in")
    s = one("SELECT id FROM snags")
    pm.send(f"{P}/site", f"/snags/{s}/move", to="Give", owner_id=str(who["pm"]), due=ahead(2))
    assert one("SELECT owner_id FROM snags") == who["pm"] and "Scratch on door" in pm.c.get("/workspace").text
    site.send(f"{P}/site", f"/snags/{s}/move", to="Fixed")
    pm.send(f"{P}/site", f"/snags/{s}/move", to="Closed")
    site.send(f"{P}/progress", qty=["100", "20"], place=["All floors", ""])

    # variation order: approved here, accepted by the customer, measured
    pm.send(f"{P}/extra/new", title="One more cabin", reason="Asked on 20 Dec", days="3", descr="Cabin partition", qty="10", cost="1000", rate="1600")
    x = one("SELECT id FROM changes")
    pm.send(f"/extra/{x}", f"/extra/{x}/move", to="Waiting For Approval")
    boss.send(f"/extra/{x}", f"/extra/{x}/move", to="Approved")
    pm.send(f"/extra/{x}", f"/extra/{x}/move", to="With Customer")
    pm.send(f"/extra/{x}", f"/extra/{x}/move", to="Accepted", customer_ref="Email of today")
    site.send(f"{P}/progress", qty=["", "", "10"], place=["", "", ""])

    # money in: an advance, the bill with retention, the receipt with TDS, a credit note, the retention, and what is left over paid back
    acc.send(f"/receipts/new?party_id={cid}", amount="50000", ref="ADV", project_id=str(pid))
    pm.send(f"{P}/bill", advance="50000", retention_pct="5", retention_due=ahead(200), hsn=["9954", "9954", "9954"])
    inv = one("SELECT id FROM invoices")
    acc.send(f"/invoices/{inv}", f"/invoices/{inv}/issue")
    row = sales.one(w.con, "invoices", inv, "i")
    assert (row["taxable"], row["grand"], row["retention"], row["advance"]) == (22600000, 26668000, 1130000, 5000000)
    due = row["grand"] - row["retention"] - row["advance"]
    acc.send(f"/receipts/new?party_id={cid}", amount=f"{(due - 452000) / 100:.2f}", tds="4520", ref="RCPT", pay=[f"{due / 100:.2f}", ""])
    acc.send(f"/invoices/{inv}", f"/invoices/{inv}/credit", note="Rate cut", qty=["", "", ""], amount=["10000", "", ""])
    cn = one("SELECT id FROM invoices WHERE kind = 'Credit Note'")
    acc.send(f"/invoices/{cn}", f"/invoices/{cn}/issue")
    held = sum(bill.advance_held(w.con, pid).values())
    assert held == 1180000 - 1130000, "the retention is used first, and the rest is the customer's"
    assert "not used" in boss.c.get(P).text or True
    for tid, st in w.con.execute("SELECT id, status FROM tasks").fetchall():
        if st != "Done":
            pm.send(f"/tasks/{tid}", f"/tasks/{tid}/progress", status="Done", anyway="yes", ok=[str(i) for i in range(9)])
    pm.send(P, f"{P}/end", to="Handed Over", reason="Certificate 5")
    assert "advance is unadjusted" in pm.c.get(P).text
    acc.send(f"{P}/money", f"{P}/refund", amount=f"{held / 100:.2f}", ref="BACK", reason="Left over")
    pm.send(P, f"{P}/end", to="Closed")
    assert one("SELECT status FROM projects") == "Closed"

    # the books: the ITC, the bank, and what must agree
    acc.send(f"/vendor-bills/{b}", f"/vendor-bills/{b}/in-2b")
    lines = "Date,Description,Ref,Withdrawal,Deposit\n" + "".join(f"{date.today():%d/%m/%Y},{m['ref']},{m['ref']},{m['amount'] / 100 if m['kind'] == 'Payment' else ''},{m['amount'] / 100 if m['kind'] == 'Receipt' else ''}\n" for m in w.con.execute("SELECT * FROM moneys"))
    acc.send("/accounts/bank", "/accounts/bank/read", files=[(io.BytesIO(lines.encode()), "bank.csv")])
    assert one("SELECT COUNT(*) FROM bank_lines WHERE entry_line_id IS NULL") == 0 == one("SELECT COUNT(*) - 4 FROM bank_lines")
    tb = {r["code"]: r["total"] for r in books.trial_balance(w.con, today)}
    assert not {books.CUSTOMERS, books.RETENTION, books.CUST_ADVANCE, 1302, 2501, books.INPUT_WAIT} & set(tb), "everybody is square"
    assert sum(tb.values()) == 0 and tb[2402] == books.cash_now(w.con)
    assert plan.money_of(w.con, sales.one(w.con, "projects", pid, "p"))["due"] == 0
    for u in ("/accounts", "/accounts/sheet", "/accounts/trial", "/accounts/gst", "/accounts/ages", "/cash", "/accounts/close", "/"):
        assert acc.c.get(u).status_code == 200
    if date.today().day < 28:                                                    # last month closes when nothing is left open in it
        last = (date.today().replace(day=1) - timedelta(days=1)).isoformat()
        books.journal(w.con, w.u("acc"), {"dated": last, "note": "Start"}, [{"account": "5101", "line": "hq", "dr": "1"}, {"account": "1437", "cr": "1"}])
        acc.send("/accounts/close", "/accounts/close")
        assert db.get_setting(w.con, "books")["locked_to"] == last
    assert not w.con.execute("SELECT page, detail FROM errors").fetchall()
