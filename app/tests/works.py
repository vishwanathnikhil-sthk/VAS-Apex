"""One of everything in projects, purchase, billing and accounts, in every status. Used by the page, form and screen tests."""
import io

from conftest import ahead
from PIL import Image
from werkzeug.datastructures import MultiDict

from apex import bill, books, buy, db, files, plan, sales


def photo():
    b = io.BytesIO()
    Image.new("RGB", (640, 480), (180, 90, 40)).save(b, "JPEG")
    return b.getvalue()


def ready(w):
    """What an invoice needs before it can go out."""
    with db.tx(w.con):
        db.put_setting(w.con, w.u("owner"), "company", {**db.get_setting(w.con, "company"), "signatory": "The Owner"})
        w.con.execute("UPDATE customers SET address = 'Road 1', city = 'Hyderabad', pin = '500001' WHERE address = ''")


def order_ok(w, oid, to="Sent", by="pm"):
    """Takes an order to a vendor as far as asked, with a second person where the rules want one."""
    R = lambda: sales.one(w.con, "pos", oid, "order")  # noqa: E731
    buy.move_po(w.con, w.u(by), oid, {"to": "Submit", "rev": R()["rev"]})
    if R()["status"] == "Waiting For Approval" and to != "Waiting For Approval":
        buy.move_po(w.con, w.u("owner"), oid, {"to": "Approved", "rev": R()["rev"]})
    if to in ("Sent", "Cancelled"):
        buy.move_po(w.con, w.u(by), oid, {"to": to, "rev": R()["rev"], "reason": "x"})
    return R()


def measure(w, pid, part=2, by="site"):
    m = MultiDict([("day", ahead(0))])
    for x in plan.order_lines(w.con, pid):
        m.add("order_line_id", x["id"])
        m.add("qty", f"{x['qty_d'] / part:f}")
        m.add("place", "Block A")
    return plan.measure(w.con, w.u(by), pid, m)


def bill_done(w, pid, by="pm", **f):
    rows = [{"order_line_id": x["id"], "qty": f"{x['done'] - x['billed']:f}", "hsn": "9954"} for x in plan.order_lines(w.con, pid)]
    return bill.save_invoice(w.con, w.u(by), pid, {"pos": "36", "supply": "3001", "retention_pct": "5", "retention_due": ahead(300), **f}, rows)


def issue(w, vid, by="acc"):
    return bill.issue(w.con, w.u(by), vid, {"rev": sales.one(w.con, "invoices", vid, "i")["rev"]})


def po_rows(lines):
    return [{"account": a, "line": k, "descr": d, "unit": "nos.", "qty": q, "rate": r, "gst_pct": g, "hsn": "8544"} for a, k, d, q, r, g in lines]


def works(w, pid):
    c, pm, acc, ow, site = w.con, w.u("pm"), w.u("acc"), w.u("owner"), w.u("site")
    ready(w)
    ts = plan.tasks_of(c, pid)
    for t, st in zip(ts, ("Done", "In Progress", "Held Up", "With Customer"), strict=False):
        plan.update_task(c, pm, t["id"], {"status": st, "done_pct": "40" if st != "Done" else "100", "held": "No access", "rev": t["rev"], "ok": [str(i) for i in range(9)]})
    plan.comment(c, pm, "task", ts[1]["id"], {"text": "Please look", "for_id": site["id"]})
    files.add(c, pm, w.app.config["DATA"], "task", ts[1]["id"], [("site.jpg", photo()), ("note.txt", b"hello")])
    plan.save_task(c, pm, pid, MultiDict({"kind": "Site Visit", "title": "Review the site", "phase": "Site Work", "start": ahead(0), "finish": ahead(1), "owner_id": str(site["id"])}))
    plan.save_day(c, site, pid, {"day": ahead(0), "people": "6", "work": "Framing", "held_by": "Material", "held": "Late boards", "days_lost": "0.5"})
    for i in range(3):
        s = plan.add_snag(c, pm, pid, {"title": f"Scratch {i}", "place": "Lobby", "line": "in", "owner_id": site["id"], "due": ahead(1)})
        for to, by in (("Fixed", site), ("Closed", pm))[:i]:
            plan.move_snag(c, by, s, {"to": to, "rev": sales.one(c, "snags", s, "s")["rev"]})
    buy.needs_from_order(c, pm, pid)
    measure(w, pid)
    ch = {}
    for st in ("Draft", "Waiting For Approval", "Approved", "With Customer", "Accepted", "Refused", "Dropped"):
        x = ch[st] = plan.save_change(c, pm, pid, {"title": f"Extra {st}", "reason": "Asked by email", "days": "2"}, [{"line": "in", "descr": "More partition", "qty": "3", "unit": "sq m", "cost": "100", "rate": "160", "gst_pct": "18"}])
        steps = {"Draft": [], "Dropped": ["Dropped"]}.get(st, ["Waiting For Approval", "Approved", "With Customer", "Accepted"])
        steps = ["Waiting For Approval", "Approved", "With Customer", "Refused"] if st == "Refused" else steps[:steps.index(st) + 1] if st in steps else steps
        for to in steps:
            plan.move_change(c, ow if to == "Approved" else pm, x, {"to": to, "rev": sales.one(c, "changes", x, "c")["rev"], "reason": "r", "customer_ref": "Email"})
    v = buy.save_vendor(c, pm, {"name": "Boards And Ply", "kind": "Vendor", "state_code": "36", "gstin": "36AAMCV3708M1ZS", "pay_days": "30", "msme": "Small"})
    s = buy.save_vendor(c, pm, {"name": "Raju Carpentry", "kind": "Subcontractor", "state_code": "36", "tds_kind": "Contractors", "tds_pct": "1", "pay_days": "15"})
    o = {}
    for st in ("Draft", "Waiting For Approval", "Approved", "Sent", "Cancelled"):
        big = st == "Waiting For Approval"
        o[st] = buy.save_po(c, pm, {"kind": "Purchase", "vendor_id": v, "project_id": pid, "due": ahead(5)}, po_rows([(4003, "in", "Board", "10", "90000" if big else "50", "18")]))
        if st != "Draft":
            order_ok(w, o[st], st)
    wo = buy.save_po(c, pm, {"kind": "Work", "vendor_id": s, "project_id": pid, "due": ahead(5), "retention_pct": "5"}, po_rows([(4101, "in", "Carpentry", "2", "1000", "0")]))
    order_ok(w, wo)
    got = buy.save_po(c, pm, {"kind": "Purchase", "vendor_id": v, "project_id": pid, "due": ahead(0)}, po_rows([(4001, "it", "Cable", "10", "200", "18"), (2002, "hq", "Laptop", "1", "4000", "18")]))
    order_ok(w, got)
    pl = buy.po_lines(c, got)
    buy.receive(c, site, got, {"day": ahead(0), "challan": "C1"}, [{"po_line_id": pl[0]["id"], "qty": "4", "rejected": "1"}])
    buy.receive(c, site, got, {"day": ahead(0), "challan": "C2"}, [{"po_line_id": x["id"], "qty": q} for x, q in zip(pl, ("6", "1"), strict=True)])
    buy.receive(c, pm, wo, {"day": ahead(0)}, [{"po_line_id": buy.po_lines(c, wo)[0]["id"], "qty": "1"}])
    buy.use_stock(c, site, pid, {"kind": "Used", "day": ahead(0), "po_line_id": pl[0]["id"], "qty": "2"})
    B = lambda no, oid, vid, rows, **k: buy.save_bill(c, acc, {"vendor_id": vid, "po_id": oid or "", "bill_no": no, "bill_date": ahead(0), **k}, rows)  # noqa: E731
    line = lambda x, q: {**{k: x[k] for k in ("account", "line", "descr", "unit", "rate", "gst_pct")}, "qty": q, "po_line_id": x["id"]}  # noqa: E731
    b1, _ = B("B1", got, v, [line(pl[0], "5"), line(pl[1], "1")])
    b2, why = B("B2", got, v, [line(pl[0], "9")])
    assert why
    b3, _ = B("B3", got, v, [line(pl[0], "1")])
    buy.decide_bill(c, acc, b3, {"to": "Cancelled", "reason": "twice", "rev": sales.one(c, "vbills", b3, "b")["rev"]})
    b4, _ = B("S1", wo, s, [line(buy.po_lines(c, wo)[0], "1")], tds_kind="Contractors", tds="10", retention="50")
    buy.seen_in_2b(c, acc, b1, {"rev": sales.one(c, "vbills", b1, "b")["rev"]})
    x = buy.credit_bill(c, acc, b1, {"note_no": "VC1", "amount": "100", "reason": "Scratched", "rev": sales.one(c, "vbills", b1, "b")["rev"]})
    buy.cancel_credit(c, acc, x, {"reason": "Wrong bill", "rev": 1})
    buy.credit_bill(c, acc, b1, {"note_no": "VC2", "amount": "50", "reason": "Rate", "rev": sales.one(c, "vbills", b1, "b")["rev"]})
    cust = sales.one(c, "projects", pid, "p")["customer_id"]
    bill.save_money(c, acc, "Receipt", {"party_id": cust, "project_id": pid, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "900", "ref": "ADV1"}, [])
    bill.refund(c, acc, pid, {"dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "100", "ref": "RF1", "reason": "Paid twice"})
    inv = bill_done(w, pid, advance="300")
    issue(w, inv)
    draft = bill.save_invoice(c, pm, pid, {"pos": "36", "supply": "3001"}, [{"order_line_id": plan.order_lines(c, pid)[0]["id"], "qty": "1", "hsn": "9954"}])
    gone = bill.save_invoice(c, pm, pid, {"pos": "37", "supply": "3001"}, [{"order_line_id": plan.order_lines(c, pid)[0]["id"], "qty": "1"}])
    bill.drop(c, pm, gone, 1)
    cn = bill.save_credit(c, acc, inv, {"note": "Rate"}, [{"pos": "0", "amount": "50"}])
    issue(w, cn)
    d = bill.open_docs(c, "Receipt", cust)[0]
    r, _ = bill.save_money(c, acc, "Receipt", {"party_id": cust, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "500", "ref": "R2", "tds": "20"}, [(d["kind"], d["id"], "520")])
    bill.save_money(c, acc, "Payment", {"party_id": s, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "100", "ref": "P1"}, [("vbill", b4, "100")])
    bill.save_money(c, acc, "Payment", {"party_id": s, "project_id": pid, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "200000", "ref": "P2"}, [])
    bill.vendor_refund(c, acc, s, {"dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "50", "ref": "VR1", "reason": "Work stopped"}) if bill.advance_left(c, "Payment", s) > 0 else None
    bill.save_money(c, acc, "Receipt", {"dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "70", "ref": "CAP", "note": "Interest"}, [], [{"account": "3201", "line": "hq", "amount": "70"}])
    x, _ = bill.save_money(c, acc, "Payment", {"dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "700", "ref": "P3", "note": "Rent"}, [], [{"account": "5101", "line": "hq", "amount": "700"}])
    bill.decide_money(c, acc, x, {"to": "Reversed", "reason": "bounced", "rev": sales.one(c, "moneys", x, "m")["rev"]})
    books.journal(c, acc, {"dated": ahead(0), "note": "Salaries", "reverse": ""}, [{"account": "5001", "line": "it", "dr": "1000"}, {"account": "1434", "line": "hq", "cr": "1000"}])
    books.read_statement(c, acc, 2402, [(ahead(0), "UPI R2 from customer", "R2", 50000), (ahead(0), "Charges", "", -1180)])
    return {"project": pid, "invoice": inv, "draft": draft, "credit": cn, "order": o, "bill": b1, "vendor": v, "sub": s, "receipt": r, "change": ch, "task": ts[1]["id"]}
