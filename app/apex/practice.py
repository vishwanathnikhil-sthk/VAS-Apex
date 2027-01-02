"""Makes a practice copy of Apex with invented customers, so people can learn without touching real data. Never use it for real work.

Everything is made with the same steps that people take on the pages, so this is also a test of the whole job, from enquiry to closed books."""
import io
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

from werkzeug.datastructures import MultiDict

from . import access, expense, bill, books, db, files, plan, recover, tax, work
from . import buy as material
from .web import create_app

WORDS = "practice makes perfect"
PEOPLE = [("owner", "Practice Owner", "Owner"), ("admin", "Practice Admin", "Admin"), ("sales", "Practice Sales", "Sales"), ("manager", "Practice Manager", "Project Manager"),
          ("site", "Practice Site", "Site Engineer"), ("accounts", "Practice Accounts", "Accountant")]
CUSTOMERS = [("Example Hospitals", "36", "Facilities head"), ("Sample Software Park", "36", "Projects"), ("Model College of Engineering", "37", "Registrar"), ("Trial Foods", "29", "Plant manager"), ("Specimen Bank", "36", "Premises")]
VENDORS = [("Example Solar Traders", "36"), ("Sample Security Systems", "29"), ("Model Fixing Works", "36"), ("Specimen Boards and Ply", "36")]
#        key: description, make, HSN or SAC, unit, selling rate, cost
ITEMS = {"gyp": ("Gypsum partition, 75 mm, both sides boarded", "Saint-Gobain", "68091100", "sq m", "1450", "1120"), "cei": ("Mineral fibre ceiling, 600 x 600", "Armstrong", "68080000", "sq m", "1190", "930"),
         "ws": ("Workstation, 1200 x 600, with screen and pedestal", "", "94033010", "Nos", "16200", "12600"), "cat": ("CAT6A data point, complete with face plate", "CommScope", "85444299", "Nos", "3480", "2790"),
         "cam": ("IP dome camera, 4 MP, with bracket", "Honeywell", "85258900", "Nos", "8950", "6850"), "sol": ("Rooftop solar, 550 Wp panel with structure", "Waaree", "85414300", "Nos", "19800", "15450"),
         "fix": ("Installation, testing and commissioning", "", "995461", "Job", "185000", "120000"), "des": ("Design consultant, one day", "", "998311", "Day", "9500", "7000")}


def line(key, qty, **more):
    d, make, hsn, unit, rate, cost = ITEMS[key]
    return {"type": "item", "desc": d, "make": make, "hsn": hsn, "unit": unit, "qty": str(qty), "rate": rate, "cost": cost, "gst_pct": "18", **more}


def part(name, sline=""):
    return {"type": "section", "desc": name, **({"sline": sline} if sline else {})}


class Steps:
    """Short ways to do what the pages do, as one of the practice people."""

    def __init__(self, app):
        self.app, self.con = app, db.connect(app.config["DB"])
        self.trade = app.config["TRADE"]

    def who(self, name):
        return self.con.execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()

    def do(self, name, step, *args):
        return self.trade.act(self.who(name), step, *args)

    def agree(self, kind, doc, by="owner"):
        """A second person approves, when the limits ask for one."""
        if (doc.get("approval") or {}).get("state") == "pending":
            self.do(by, "approve_doc", kind, doc["id"], "Practice")
        return doc

    def order(self, cust, title, sline, items, dated, due, po, from_quote=None):
        o = self.do("sales", "order_from_quote", from_quote)["order"] if from_quote else self.do("sales", "new_order", "VA")
        if not from_quote:
            o.update(customer=dict(cust), subject=title, items=items, sline=sline)
        o.update(date=dated, delivery_date=due, cust_po_no=po, cust_po_date=dated, payment_terms="30 days", site_address=cust["address"])
        return self.agree("order", self.do("manager", "save_order", o))

    def project(self, order):
        return self.con.execute("SELECT * FROM projects WHERE ext = ?", (order["id"],)).fetchone()

    def known(self, vendor):
        """The vendor is in the list and was checked by a second person, as a first PO asks for."""
        rows = self.trade.store().load_docs("masters/vendors", None)[0]
        m = next((x for x in rows if x["name"].lower() == vendor["name"].lower()), None) or self.do("manager", "save_master", "vendor", {k: vendor.get(k) or "" for k in ("name", "gstin", "state_code", "address", "contact", "phone", "email")})
        for r in self.con.execute("SELECT * FROM vendor_checks WHERE master = ? AND status = 'Asked'", (m["id"],)).fetchall():
            recover.decide_check(self.con, self.who("owner") if r["by_id"] != self.who("owner")["id"] else self.who("accounts"), r["id"], {"rev": r["rev"], "to": "Approved", "reason": "Practice"})

    def vendor_po(self, vendor, order, items, dated, due, send=True, **more):
        d = self.do("manager", "new_vendor_doc", "vendor_po", "VA")
        d.update(vendor=dict(vendor), so_id=order["id"], so_no=order["doc_no"], date=dated, delivery_date=due, items=items, **more)
        d = self.agree("vendor_po", self.do("manager", "save_vendor_doc", "vendor_po", d))
        if send:
            self.known(vendor)
            self.do("manager", "set_vendor_status", "vendor_po", d["id"], "Issued", {})
        return d

    def got(self, po, qty, dated, challan):
        g = self.do("site", "new_grn", po["id"])
        for x in g["items"]:
            x["qty"] = str(qty)
        g.update(date=dated, vendor_dc_no=challan)
        return self.do("site", "record_grn", self.do("site", "save_grn", g)["id"])

    def vendor_bill(self, po, no, dated, taxable, gst, **more):
        b = self.do("accounts", "new_vendor_bill", po["id"] if po else None)
        b.update(inv_no=no, inv_date=dated, date=dated, taxable=str(taxable), gst=str(gst), **more)
        b = self.agree("vendor_bill", self.do("accounts", "save_vendor_bill", b))
        return self.do("accounts", "set_vbill_status", b["id"], "Booked", "")

    def pay(self, vendor, bill_, amount, dated, ref, tds="0"):
        p = self.do("accounts", "new_vendor_payment", vendor["name"], bill_["id"] if bill_ else None)
        p.update(amount=str(amount), date=dated, mode="NEFT / RTGS", ref=ref, allocations=[{"bill_id": bill_["id"], "amount": str(amount), "tds": tds}] if bill_ else [])
        p = self.agree("vendor_payment", self.do("accounts", "save_vendor_payment", p))
        return self.do("accounts", "set_vpay_status", p["id"], "Paid", "")

    def bill(self, kind, order, qty, dated, **more):
        """qty: {the order's line id: quantity}"""
        if kind == "ra_bill":
            b = self.do("accounts", "bill_from_order", kind, order["id"])
            for x in b["items"]:
                if x.get("type") != "section":
                    x["qty"] = str(qty.get(x["so_line"], ""))
        else:
            b = self.do("accounts", "bill_from_order", kind, order["id"], [{"line_id": k, "qty": str(v)} for k, v in qty.items()])
        b.update(date=dated, **more)
        return self.do("accounts", "save_bill", kind, b)

    def issue(self, b, dated=None):
        return self.do("accounts", "issue_bill", b["kind"], b["id"], {"date": dated or b["date"]})

    def receipt(self, cust, amount, dated, ref, order=None, against=(), advance="advance", **more):
        r = self.do("accounts", "new_bill", "receipt", "VA")
        r.update(customer=dict(cust), amount=str(amount), date=dated, ref=ref, so_id=order["id"] if order else "", allocations=[{"doc_id": d["id"], "amount": str(a), "tds": str(t)} for d, a, t in against], **more)
        r["advance"] = {"type": advance if amount > sum(a for _, a, _ in against) else ""}
        return self.do("accounts", "save_bill", "receipt", r)


def lines_of(order):
    return [x for x in order["items"] if x.get("type") != "section"]


def build(folder):
    folder = Path(folder)
    begun = folder / "being made"                              # still here: the last time was cut off, and what there is is not whole
    if (folder / "apex.db").exists() and not begun.exists():
        return False
    if begun.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True, exist_ok=True)
    begun.touch()
    app = create_app(folder)
    s = Steps(app)
    try:
        _fill(s)
    finally:
        s.con.close()
    begun.unlink()
    return True


def _fill(s):
    with db.tx(s.con):
        for u, n, r in PEOPLE:
            access.add_user(s.con, None, u, n, r, WORDS, must_change=False)
    day = lambda n: (date.today() + timedelta(days=n)).isoformat()  # noqa: E731
    s.trade.write_people()
    ents = s.trade.store().read_setting("entities", [])
    ents[0].update(signatory="Practice Owner", designation="Director", bank={**ents[0]["bank"], "name": "Example Bank", "branch": "Cherlapally", "account": "000000000000", "ifsc": "EXMP0000000"})
    s.do("owner", "save_entities", ents)
    cust = [s.do("sales", "save_master", "customer", {"name": n, "state_code": st, "contact": c, "address": f"Plot {i + 1}, Example Road, " + {"36": "Hyderabad 500001", "29": "Bengaluru 560001", "37": "Vijayawada 520001"}[st]}) for i, (n, st, c) in enumerate(CUSTOMERS)]
    vend = [s.do("manager", "save_master", "vendor", {"name": n, "state_code": st, "contact": "Sales desk", "address": "Example Trade Centre"}) for n, st in VENDORS]
    for _key, (d, make, hsn, unit, rate, _cost) in ITEMS.items():
        s.do("sales", "save_master", "product", {"desc": d, "make": make, "hsn": hsn, "unit": unit, "gst_pct": "18", "list_rate": rate})
    for i, (title, value, stage, n) in enumerate((("Fourth floor fit-out", 3200000, "New", 1), ("Access control, two blocks", 1400000, "Contacted", -2), ("Energy audit", 250000, "New", 4))):
        s.do("sales", "save_lead", {"company": CUSTOMERS[i][0], "requirement": title, "est_value": str(value), "stage": stage, "source": "Referral", "next_action": "Site visit", "next_date": day(n), "entity_id": "VA"})

    def quote(c, title, sline, items, dated, status=None):
        q = s.do("sales", "new_quote", "VA")
        q.update(customer=dict(cust[c]), subject=title, sline=sline, items=items, date=dated, site_address=cust[c]["address"])
        q = s.agree("quote", s.do("sales", "save_quote", q, None, False))
        if status:
            s.do("sales", "set_status", q["id"], status, {})
        return q
    quote(4, "Branch refresh, two sites", "in", [part("Reception"), line("gyp", 160), line("cei", 220), line("ws", 14)], day(-4))
    quote(2, "Campus network, block B", "it", [part("Data points"), line("cat", 380), line("cam", 24)], day(-9), "Sent")
    quote(2, "Lab design review", "co", [line("des", 30)], day(-3), "Sent")
    fit = quote(0, "Third floor fit-out", "in", [part("Partitions and ceiling", "in"), line("gyp", 420), line("cei", 610), line("ws", 48), part("Networking", "it"), line("cat", 96), line("cam", 12)], day(-30), "Sent")
    # three jobs: a mixed fit-out just won, a solar plant well under way, and a nurse call job that is on hold
    mixed = s.order(cust[0], "", "", None, day(-6), day(70), "EH/PO/311", from_quote=fit["id"])
    sun = s.order(cust[3], "Rooftop solar, 60 kWp", "re", [part("Supply"), line("sol", 110), part("Services"), line("fix", 1)], day(-40), day(40), "TF/2026/88")
    cctv = s.order(cust[0], "Nurse call and CCTV", "it", [part("Supply and fixing"), line("cam", 150), line("cat", 60)], day(-24), day(32), "EH/PO/298")
    _jobs(s, day, cust, vend, mixed, sun, cctv)
    _site(s, day, s.project(sun)["id"])
    _money(s, day, cust, vend, mixed, sun)
    _tasks(s, day)
    return True


def _jobs(s, day, cust, vend, mixed, sun, cctv):
    con, pm, site = s.con, s.who("manager"), s.who("site")
    with db.tx(con):
        con.execute("UPDATE projects SET manager_id = ? WHERE ext IN (?, ?, ?)", (pm["id"], mixed["id"], sun["id"], cctv["id"]))
    for o, done in ((sun, 3), (cctv, 2)):
        pid = s.project(o)["id"]
        ts = plan.tasks_of(con, pid)
        for t in ts[:done]:
            plan.update_task(con, pm, t["id"], {"status": "Done", "rev": t["rev"], "anyway": "yes", "ok": [str(i) for i in range(9)]})
        t = ts[done]
        plan.update_task(con, pm, t["id"], {"status": "Held Up" if o is cctv else "In Progress", "done_pct": "40", "held": "Makes not approved yet" if o is cctv else "", "rev": t["rev"]})
        with db.tx(con):
            con.execute("UPDATE tasks SET owner_id = ? WHERE project_id = ? AND phase = 'Site Work'", (site["id"], pid))
            con.execute("UPDATE tasks SET done_at = finish WHERE status = 'Done' AND finish < done_at")
        material.needs_from_order(con, pm, pid)
    for v, f in zip(vend, ({"kind": "Vendor", "msme": "Small"}, {"kind": "Vendor"}, {"kind": "Subcontractor", "msme": "Micro", "tds_kind": "Contractors", "tds_pct": "2"}), strict=False):
        r = con.execute("SELECT * FROM vendors WHERE name = ?", (v["name"],)).fetchone()
        tax.save_vendor(con, s.who("accounts"), r["id"], {"pay_days": "30", **f, "rev": r["rev"]})
    a, c = lines_of(sun)[0], lines_of(cctv)[0]
    p1 = s.vendor_po(vend[0], sun, [line("sol", 55, rate="12400", so_line=a["line_id"])], day(-32), day(-8))
    s.got(p1, 45, day(-12), "DC-118")
    b1 = s.vendor_bill(p1, "ES/204", day(-11), 558000, 100440)
    s.pay(vend[0], b1, 300000, day(-6), "UTR00502")
    s.vendor_po(vend[1], cctv, [line("cam", 75, rate="5500", so_line=c["line_id"])], day(-15), day(-2))
    s.vendor_po(vend[2], sun, [{"type": "item", "desc": "Fixing panels and structure", "hsn": "995461", "unit": "Nos", "qty": "55", "rate": "650", "gst_pct": "18", "so_line": lines_of(sun)[1]["line_id"]}], day(-1), day(20), send=False, work_type="Labour Only", retention_pct="5")


def _site(s, day, pid):
    con, site, pm = s.con, s.who("site"), s.who("manager")
    expense.claim(con, site, pid, {"dated": day(-2), "account": "4123", "amount": "860", "line": "re", "note": "Auto and bus fare to site, two days", "paid_by": str(site["id"])}, any_person=False)
    o = plan.order_lines(con, pid)[0]
    plan.measure(con, site, pid, MultiDict([("day", day(-10)), ("order_line_id", o["id"]), ("qty", "36"), ("place", "Block A roof")]))
    plan.save_day(con, site, pid, {"day": day(-10), "people": "9", "weather": "Clear", "work": "Structure fixed on Block A. 36 panels placed."})
    plan.save_day(con, site, pid, {"day": day(-2), "people": "4", "weather": "Rain", "work": "Cable tray only.", "held_by": "Weather", "held": "Rain from noon", "days_lost": "0.5"})
    plan.add_snag(con, pm, pid, {"title": "Clamp loose on row 3", "place": "Block A roof", "line": "re", "owner_id": site["id"], "due": day(1)})
    plan.save_change(con, pm, pid, {"title": "Walkway between panel rows", "reason": "Asked by the plant manager on site", "days": "4"}, [{"line": "re", "descr": "GI walkway, 450 mm wide", "hsn": "73089090", "qty": "60", "unit": "metre", "cost": "1450", "rate": "1950", "gst_pct": "18"}])
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (900, 600), (150, 170, 180))
    d = ImageDraw.Draw(im)
    for i in range(6):
        d.polygon([(60 + i * 140, 420), (170 + i * 140, 420), (200 + i * 140, 250), (90 + i * 140, 250)], fill=(30, 50, 90), outline=(220, 220, 220))
    b = io.BytesIO()
    im.save(b, "JPEG")
    files.add(con, site, s.app.config["DATA"], "site_day", 1, [("roof.jpg", b.getvalue())])


def _money(s, day, cust, vend, mixed, sun):
    acc, a = s.who("accounts"), lines_of(sun)[0]
    pi = s.bill("proforma", mixed, {x["line_id"]: x["qty"] for x in lines_of(mixed)}, day(-5))
    s.receipt(cust[0], 500000, day(-3), "UTR00471", mixed)
    adv = s.receipt(cust[3], 400000, day(-36), "UTR00451", sun)
    inv = s.issue(s.bill("invoice", sun, {a["line_id"]: 10}, day(-20), advance_adjustments=[{"receipt_id": adv["id"], "receipt_no": adv["doc_no"], "amount": "100000"}]))
    s.issue(s.bill("ra_bill", sun, {a["line_id"]: 20}, day(-8), retention_pct="5"))
    s.receipt(cust[3], 100000, day(-5), "UTR00488", against=[(inv, 100000, 0)])
    s.bill("invoice", mixed, {lines_of(mixed)[4]["line_id"]: 6}, day(0))                    # prepared, not issued
    s.vendor_bill(None, "AIR/9012", day(-7), 1800, 324, vendor={"name": "Example Broadband", "state_code": "36"}, cost_account="5104", sline="", notes="Office internet")
    bill.save_money(s.con, acc, "Payment", {"dated": day(-1), "account": "2402", "mode": "Bank transfer", "amount": "35000", "ref": "UTR00503", "note": "Office rent"}, [], [{"account": "5101", "line": "hq", "amount": "35000"}])
    books.read_statement(s.con, acc, 2402, [(day(-36), "NEFT CR UTR00451 TRIAL FOODS", "UTR00451", 40000000), (day(-1), "NEFT DR UTR00503 RENT", "UTR00503", -3500000), (day(-1), "SMS CHARGES", "", -1770)])
    return pi


def _tasks(s, day):
    """Regular work outside projects: tasks at different steps, a follow-up and a recurring task."""
    def give(by, to, title, due, **more):
        return work.create(s.con, s.who(by), {"title": title, "due": day(due), "owner_id": [str(s.who(to)["id"])], **more})[0]

    def step(who, wid, to, **more):
        work.move(s.con, s.who(who), wid, {"to": to, "rev": s.con.execute("SELECT rev FROM work WHERE id = ?", (wid,)).fetchone()[0], **more})

    step("accounts", give("owner", "accounts", "Renew the office fire insurance", 5, priority="High", checklist="Obtain two quotations\nCompare cover and premium\nPay the premium"), "accept")
    step("accounts", give("owner", "accounts", "Submit the ESI and PF challans", 2), "submit", reason="Paid. Challans attached.")
    give("manager", "site", "Calibrate the laser level", 4)
    step("sales", give("admin", "sales", "Follow up on the vendor registration form", 0, kind="Follow-Up", party="Specimen Bank, procurement cell"), "accept")
    work.save_series(s.con, s.who("owner"), {"title": "File GSTR-3B", "owner_id": str(s.who("accounts")["id"]), "every": "Monthly", "next_due": day(20), "lead_days": "5", "priority": "High"})


if __name__ == "__main__":
    build(sys.argv[1])
