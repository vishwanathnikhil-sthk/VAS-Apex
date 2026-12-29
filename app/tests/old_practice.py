"""Makes a practice copy of Apex with invented customers, so people can learn without touching real data. Never use it for real work."""
import sys
from datetime import date, timedelta
from pathlib import Path

from apex import access, bill, books, buy, db, files, plan, sales
from apex.web import create_app

WORDS = "practice makes perfect"
PEOPLE = [("owner", "Practice Owner", "Owner"), ("admin", "Practice Admin", "Admin"), ("sales", "Practice Sales", "Sales"), ("manager", "Practice Manager", "Project Manager"),
          ("site", "Practice Site", "Site Engineer"), ("accounts", "Practice Accounts", "Accountant")]
ITEMS = [("INT-GYP-01", "Gypsum partition, 75 mm, both sides boarded", "in", "sq m", "Saint-Gobain", "18", [("Boards and channels", "Material", "760"), ("Fixing labour", "Labour", "310")], "5"),
         ("INT-CEI-01", "Mineral fibre ceiling, 600 x 600", "in", "sq m", "Armstrong", "18", [("Tiles and grid", "Material", "780"), ("Fixing labour", "Labour", "125")], "4"),
         ("INT-WS-01", "Workstation, 1200 x 600, with screen and pedestal", "in", "nos.", "", "18", [("Board and hardware", "Material", "9400"), ("Making", "Labour", "2600"), ("Transport", "Transport", "500")], "3"),
         ("ELV-CAT6A", "CAT6A data point, complete with face plate", "it", "nos.", "CommScope", "18", [("Cable, jack and plate", "Material", "2150"), ("Laying and testing", "Labour", "520")], "5"),
         ("ELV-CAM-01", "IP dome camera, 4 MP, with bracket", "it", "nos.", "Honeywell", "18", [("Camera", "Material", "6400"), ("Fixing", "Labour", "450")], "0"),
         ("REN-SOL-01", "Rooftop solar, 550 Wp panel with structure", "re", "nos.", "Waaree", "18", [("Panel and structure", "Material", "13800"), ("Fixing", "Labour", "1500")], "1"),
         ("CON-DES-01", "Design consultant, one day", "co", "days", "", "18", [("Consultant", "Labour", "7000")], "0")]


def build(folder):
    folder = Path(folder)
    if (folder / "apex.db").exists():
        return False
    app = create_app(folder)
    con = db.connect(app.config["DB"])
    with db.tx(con):
        for u, n, r in PEOPLE:
            access.add_user(con, None, u, n, r, WORDS, must_change=False)
    who = {r["username"]: r for r in con.execute("SELECT * FROM users")}
    s, day = who["sales"], lambda n: (date.today() + timedelta(days=n)).isoformat()
    book = {}
    for code, name, line, unit, make, gst, parts, waste in ITEMS:
        import json
        iid = sales.save_item(con, s, {"code": code, "name": name, "line": line, "unit": unit, "make": make, "gst_pct": gst, "wastage_pct": waste, "margin_pct": "22",
                                       "parts": json.dumps([{"name": a, "kind": b, "amount": c} for a, b, c in parts])})
        book[code] = con.execute("SELECT * FROM items WHERE id = ?", (iid,)).fetchone()
    from apex.rules.pricing import rate_for

    def ln(code, qty, rate=None):
        import json
        i = book[code]
        return {"kind": "item", "descr": i["name"], "make": i["make"], "unit": i["unit"], "qty": str(qty), "cost": i["cost"], "rate": rate or str(rate_for(i["cost"], i["margin_pct"])), "gst_pct": i["gst_pct"],
                "parts": json.loads(i["parts"]), "wastage_pct": i["wastage_pct"], "item_id": i["id"]}

    def sec(line, name):
        return {"kind": "section", "line": line, "descr": name}
    cust = [sales.save_customer(con, s, {"name": n, "state_code": st, "contact": c, "address": "Plot 1, Example Road", "city": "Hyderabad" if st == "36" else "Bengaluru", "pin": "500001" if st == "36" else "560001"}) for n, st, c in
            [("Example Hospitals", "36", "Facilities head"), ("Sample Software Park", "36", "Projects"), ("Model College of Engineering", "37", "Registrar"), ("Trial Foods", "29", "Plant manager"), ("Specimen Bank", "36", "Premises")]]
    work = [(0, "Third floor fit-out", "in", 4200000, 0), (1, "Reception and meeting rooms", "in", 1800000, -2), (2, "Campus network, block B", "it", 3600000, 3), (3, "Rooftop solar, 60 kWp", "re", 2900000, 1),
            (4, "Branch refresh, two sites", "in", 2200000, 5), (0, "Nurse call and CCTV", "it", 2600000, -1), (2, "Lab design review", "co", 350000, 6)]
    enq = [sales.save_enquiry(con, s, {"customer_id": cust[c], "title": t, "line": ln_, "value": str(v), "owner_id": s["id"], "follow_up": day(max(f, 0))}) for c, t, ln_, v, f in work]
    rev = lambda q: con.execute("SELECT rev FROM quotes WHERE id = ?", (q,)).fetchone()[0]  # noqa: E731

    def quote(e, lines, disc="0"):
        q = sales.new_quote(con, s, {"enquiry_id": enq[e]})
        r = con.execute("SELECT * FROM quotes WHERE id = ?", (q,)).fetchone()
        sales.save_quote(con, s, q, {"rev": r["rev"], "title": r["title"], "site": "Hyderabad", "dated": r["dated"], "valid_until": r["valid_until"], "terms": r["terms"], "disc_pct": disc, "lines": lines})
        return q
    quote(0, [sec("in", "Partitions and ceiling"), ln("INT-GYP-01", 420), ln("INT-CEI-01", 610), ln("INT-WS-01", 48), sec("it", "Networking"), ln("ELV-CAT6A", 96, "2950"), ln("ELV-CAM-01", 12)])
    low = quote(1, [sec("in", "Reception"), ln("INT-GYP-01", 160, "1240"), ln("INT-CEI-01", 220), ln("INT-WS-01", 14)])
    sales.submit(con, s, low, rev(low))
    sent = quote(2, [sec("it", "Data points"), ln("ELV-CAT6A", 380), ln("ELV-CAM-01", 24)])
    sales.submit(con, s, sent, rev(sent))
    sales.send(con, s, sent, rev(sent), day(0))
    for e, code, n, ahead in ((3, "REN-SOL-01", 110, 45), (5, "ELV-CAM-01", 150, 32)):
        q = quote(e, [sec("re" if e == 3 else "it", "Supply and fixing"), ln(code, n)])
        sales.submit(con, s, q, rev(q))
        sales.send(con, s, q, rev(q), day(3))
        sales.win(con, s, q, rev(q), {"po_number": f"PO/{100 + e}", "po_date": day(0), "handover": day(ahead), "manager_id": who["manager"]["id"]})
    with db.tx(con):                        # a few things are made late, so Home has something to show
        for e, (_c, _t, _l, _v, f) in zip(enq, work, strict=True):
            con.execute("UPDATE enquiries SET follow_up = ? WHERE id = ?", (day(f), e))
        con.execute("UPDATE quotes SET follow_up = ? WHERE id = ?", (day(-3), sent))
    _work(con, who, day, app.config["DATA"])
    con.close()
    return True


def _work(con, who, day, folder):
    """Projects part of the way through, so every page has something to learn from."""
    pm, acc, own, site = who["manager"], who["accounts"], who["owner"], who["site"]
    with db.tx(con):
        db.put_setting(con, own, "company", {**db.get_setting(con, "company"), "signatory": "Practice Owner"})
        con.execute("UPDATE projects SET po_date = ?", (day(-24),))                     # started a few weeks ago
        con.execute("UPDATE projects SET retention_pct = '5' WHERE id = 1")
        con.execute("DELETE FROM task_links")
        con.execute("DELETE FROM tasks")
    rev = lambda t, i: con.execute(f"SELECT rev FROM {t} WHERE id = ?", (i,)).fetchone()[0]  # noqa: E731, S608
    v1 = buy.save_vendor(con, pm, {"name": "Example Solar Traders", "kind": "Vendor", "state_code": "36", "msme": "Small", "pay_days": "30", "contact": "Sales desk"})
    v2 = buy.save_vendor(con, pm, {"name": "Sample Security Systems", "kind": "Vendor", "state_code": "29", "gstin": "29AAGCB7383J1Z4", "pay_days": "45"})
    v3 = buy.save_vendor(con, pm, {"name": "Model Fixing Works", "kind": "Subcontractor", "state_code": "36", "tds_kind": "Contractors", "tds_pct": "1", "pay_days": "15"})
    for pid, vend, cost in ((1, v1, 4005), (2, v2, 4001)):
        plan.start_plan(con, pm, pid)
        ts = plan.tasks_of(con, pid)
        for t in ts[:3 if pid == 1 else 2]:
            plan.update_task(con, pm, t["id"], {"status": "Done", "rev": t["rev"], "anyway": "yes", "ok": [str(i) for i in range(9)]})
        t = ts[3 if pid == 1 else 2]
        plan.update_task(con, pm, t["id"], {"status": "Held Up" if pid == 2 else "In Progress", "done_pct": "40", "held": "Makes not approved yet" if pid == 2 else "", "rev": t["rev"]})
        with db.tx(con):
            con.execute("UPDATE tasks SET owner_id = ? WHERE project_id = ? AND phase = 'Site Work'", (site["id"], pid))
            con.execute("UPDATE tasks SET done_at = finish WHERE status = 'Done' AND finish < done_at")
        buy.needs_from_order(con, pm, pid)
        o = plan.order_lines(con, pid)[0]
        half = o["qty_d"] // 2
        oid = buy.save_po(con, pm, {"kind": "Purchase", "vendor_id": vend, "project_id": pid, "dated": day(-18), "due": day(-2 if pid == 2 else 0), "terms": db.get_setting(con, "po_terms"), "place": "Hyderabad"},
                          [{"need_id": buy.needs_of(con, pid)[0]["id"], "descr": o["descr"], "line": o["line"], "account": cost, "qty": str(half), "unit": o["unit"], "rate": f"{float(o['cost']) * .8:.2f}", "gst_pct": "18"}])
        buy.move_po(con, pm, oid, {"to": "Submit", "rev": rev("pos", oid)})
        if con.execute("SELECT status FROM pos WHERE id = ?", (oid,)).fetchone()[0] == "Waiting For Approval" and pid == 1:
            buy.move_po(con, own, oid, {"to": "Approved", "rev": rev("pos", oid)})
        if pid == 1:
            buy.move_po(con, pm, oid, {"to": "Sent", "rev": rev("pos", oid)})
            x = buy.po_lines(con, oid)[0]
            buy.receive(con, site, oid, {"day": day(-6), "challan": "DC-118"}, [{"po_line_id": x["id"], "qty": str(half - 10)}])
            buy.save_bill(con, acc, {"vendor_id": vend, "po_id": oid, "bill_no": "ES/204", "bill_date": day(-5)}, [{**{k: x[k] for k in ("account", "line", "descr", "unit", "rate", "gst_pct")}, "qty": str(half - 10), "po_line_id": x["id"]}])
    from werkzeug.datastructures import MultiDict
    o = plan.order_lines(con, 1)[0]
    plan.measure(con, site, 1, MultiDict([("day", day(-3)), ("order_line_id", o["id"]), ("qty", str(o["qty_d"] // 3)), ("place", "Block A roof")]))
    plan.save_day(con, site, 1, {"day": day(-3), "people": "9", "weather": "Clear", "work": "Structure fixed on Block A. 36 panels placed."})
    plan.save_day(con, site, 1, {"day": day(-2), "people": "4", "weather": "Rain", "work": "Cable tray only.", "held_by": "Weather", "held": "Rain from noon", "days_lost": "0.5"})
    plan.add_snag(con, pm, 1, {"title": "Clamp loose on row 3", "place": "Block A roof", "line": "re", "owner_id": site["id"], "due": day(1)})
    plan.save_change(con, pm, 1, {"title": "Walkway between panel rows", "reason": "Asked by the plant manager on site", "days": "4"}, [{"line": "re", "descr": "GI walkway, 450 mm wide", "qty": "60", "unit": "metre", "cost": "1450", "rate": "1950", "gst_pct": "18"}])
    cust = con.execute("SELECT customer_id FROM projects WHERE id = 1").fetchone()[0]
    bill.save_money(con, acc, "Receipt", {"party_id": cust, "project_id": 1, "dated": day(-20), "account": "2402", "mode": "Bank transfer", "amount": "400000", "ref": "UTR00451"}, [])
    v = bill.save_invoice(con, pm, 1, {"pos": "36", "supply": "3001", "dated": day(-2), "retention_pct": "5", "retention_due": day(300), "advance": "100000"}, [{"order_line_id": o["id"], "qty": str(o["qty_d"] // 4), "hsn": "8541"}])
    bill.issue(con, acc, v, {"rev": rev("invoices", v)})
    bill.save_money(con, acc, "Payment", {"party_id": v1, "dated": day(-1), "account": "2402", "mode": "Bank transfer", "amount": "150000", "ref": "UTR00502"}, [("vbill", 1, "150000")])
    bill.save_money(con, acc, "Payment", {"dated": day(-1), "account": "2402", "mode": "Bank transfer", "amount": "35000", "ref": "UTR00503", "note": "Office rent"}, [], [{"account": "5101", "line": "hq", "amount": "35000"}])
    books.read_statement(con, acc, 2402, [(day(-20), "NEFT CR UTR00451 TRIAL FOODS", "UTR00451", 40000000), (day(-1), "NEFT DR UTR00503 RENT", "UTR00503", -3500000), (day(-1), "SMS CHARGES", "", -1770)])
    buy.save_po(con, pm, {"kind": "Work", "vendor_id": v3, "project_id": 1, "dated": day(0), "due": day(20), "retention_pct": "5", "terms": ""}, [{"descr": "Fixing panels and structure", "line": "re", "account": 4101, "qty": "55", "unit": "nos.", "rate": "650", "gst_pct": "0"}])
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (900, 600), (150, 170, 180))
    d = ImageDraw.Draw(im)
    for i in range(6):
        d.polygon([(60 + i * 140, 420), (170 + i * 140, 420), (200 + i * 140, 250), (90 + i * 140, 250)], fill=(30, 50, 90), outline=(220, 220, 220))
    import io
    b = io.BytesIO()
    im.save(b, "JPEG")
    files.add(con, site, folder, "site_day", 1, [("roof.jpg", b.getvalue())])


if __name__ == "__main__":
    build(sys.argv[1])
