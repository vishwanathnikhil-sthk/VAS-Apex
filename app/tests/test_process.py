"""The process in the profile, from first step to last, and every way it should refuse (Release Gate 1)."""
import json
import sqlite3

import pytest
from conftest import ahead, good_lines, item, section

from apex import db, sales
from apex.db import Conflict, Problem


def move(w, fn, qid, *a, by="sales"):
    return fn(w.con, w.u(by), qid, w.q(qid)["rev"], *a)


def test_enquiry_to_project(w):
    cid = w.customer(gstin="36AAMCV3708M1ZS")
    eid = w.enquiry(cid)
    qid = sales.new_quote(w.con, w.u("sales"), {"enquiry_id": eid})
    assert w.con.execute("SELECT status FROM enquiries WHERE id = ?", (eid,)).fetchone()[0] == "Quoted"
    q = w.q(qid)
    assert q["title"] == "Third floor fit-out", "nothing is typed twice (X9)"
    w.fill(qid)
    assert move(w, sales.submit, qid) is True, "within the limits"
    assert w.q(qid)["status"] == "Approved" and w.q(qid)["approved_by"] is None
    move(w, sales.send, qid, ahead(5))
    move(w, sales.follow, qid, ahead(7), "Asked for a week")
    pid = move(w, sales.win, qid, {"po_number": "SLH/881", "po_date": db.today(), "handover": ahead(60), "manager_id": w.u("pm")["id"]})
    p = w.con.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()
    assert (p["value"], p["budget"]) == (w.q(qid)["taxable"], w.q(qid)["total_cost"])
    assert w.q(qid)["status"] == "Won" and w.con.execute("SELECT status FROM enquiries WHERE id = ?", (eid,)).fetchone()[0] == "Won"
    acts = [h["action"] for h in db.history(w.con, "quote", qid)][::-1]
    assert acts == ["Started", "Saved", "Approved within the limits", "Sent to customer", "Followed up", "Won"]
    sales.save_project(w.con, w.u("pm"), pid, {"rev": 1, "manager_id": w.u("pm")["id"], "handover": ahead(70), "reason": "Site handed over late"})
    with pytest.raises(Problem, match="Reason"):
        sales.save_project(w.con, w.u("pm"), pid, {"rev": 2, "manager_id": w.u("pm")["id"], "handover": ahead(80)})


@pytest.mark.parametrize(("lines", "head", "why"), [
    ([section(), item(cost="90", rate="100")], {}, "below 15% margin"),
    ([section(), item(cost="0", rate="100")], {}, "no cost"),
    ([section(), item(cost="80", rate="100")], {"disc_pct": "10"}, "below 15% margin"),
    ([section(), item(cost="50", rate="100", qty="25000")], {}, "approval limit"),
])
def test_what_needs_a_second_person(w, lines, head, why):
    qid = w.quote(lines=lines, **head)
    assert move(w, sales.submit, qid) is False
    assert why in w.q(qid)["needs"] and w.q(qid)["status"] == "Waiting For Approval"


def test_just_under_the_value_limit_passes(w):
    assert move(w, sales.submit, w.quote(lines=[section(), item(cost="50", rate="100", qty="24999.99")])) is True


def test_nobody_approves_their_own_work(w):
    low = [section(), item(cost="90", rate="100")]
    qid = w.quote(lines=low, by="owner")
    move(w, sales.submit, qid, by="owner")
    with pytest.raises(Problem, match="second person"):
        move(w, sales.decide, qid, True, by="owner")
    move(w, sales.decide, qid, True, by="owner2")
    # someone who only changed a line has also prepared it, even when another person submits
    qid = w.quote(lines=low)
    w.fill(qid, low, by="admin")
    move(w, sales.submit, qid)
    with pytest.raises(Problem, match="second person"):
        move(w, sales.decide, qid, True, by="admin")
    with pytest.raises(Problem, match="Reason"):
        move(w, sales.decide, qid, False, by="owner")
    move(w, sales.decide, qid, False, "Raise the rate", by="owner")
    assert w.q(qid)["status"] == "Draft" and w.q(qid)["returned"] == 1


def test_steps_cannot_be_skipped(w):
    qid = w.quote()
    with pytest.raises(Problem):
        move(w, sales.send, qid, ahead(3))
    with pytest.raises(Problem):
        move(w, sales.win, qid, {"po_number": "1", "po_date": db.today(), "handover": ahead(3), "manager_id": w.u("pm")["id"]})
    move(w, sales.submit, qid)
    for fn, args in ((sales.submit, ()), (sales.lose, ("Price",)), (sales.withdraw, ()), (sales.decide, (True,)), (sales.reopen, ("x", ahead(1)))):
        with pytest.raises(Problem):
            move(w, fn, qid, *args)
    with pytest.raises(Problem, match="can no longer be changed"):
        w.fill(qid)
    for a, steps in sales.STEPS.items():
        assert all(b in sales.STEPS for b in steps), a


def test_not_ready_is_stopped_with_reasons(w):
    qid = w.quote(lines=[section(), item(qty="0"), item(rate="0"), item(unit="")])
    with pytest.raises(Problem) as e:
        move(w, sales.submit, qid)
    assert "no quantity" in str(e.value) and "no rate" in str(e.value) and "no unit" in str(e.value)
    with pytest.raises(Problem, match="at least one item"):
        move(w, sales.submit, w.quote(lines=[section()]))
    with pytest.raises(Problem, match="Start with a section"):
        w.quote(lines=[item()])


def test_new_version_keeps_the_old_one(w):
    qid = w.quote()
    before = [tuple(r) for r in w.con.execute("SELECT * FROM quote_lines WHERE quote_id = ? ORDER BY pos", (qid,))]
    move(w, sales.submit, qid)
    move(w, sales.send, qid, ahead(3))
    nid = move(w, sales.new_version, qid, "Customer wants laminate")
    assert (w.q(qid)["status"], w.q(nid)["status"], w.q(nid)["version"], w.q(nid)["number"]) == ("Replaced", "Draft", 2, w.q(qid)["number"])
    w.fill(nid, [section(), item(rate="999")])
    assert before == [tuple(r) for r in w.con.execute("SELECT * FROM quote_lines WHERE quote_id = ? ORDER BY pos", (qid,))]
    with pytest.raises(Problem):
        move(w, sales.new_version, qid, "Again")


def test_a_changed_customer_does_not_change_old_quotations(w):
    cid = w.customer("Old Name Ltd")
    qid = w.quote(cid)
    move(w, sales.submit, qid)
    sales.save_customer(w.con, w.u("sales"), {"name": "New Name Ltd", "state_code": "37", "rev": 1}, cid)
    assert json.loads(w.q(qid)["customer"])["name"] == "Old Name Ltd"
    nid = move(w, sales.new_version, qid, "New details")
    assert json.loads(w.q(nid)["customer"])["state_code"] == "37"
    lines = sales.lines_of(w.con, nid)
    assert "IGST" in sales.figures(w.con, lines, "0", json.loads(w.q(nid)["customer"]))["tax_rows"][0]["label"]
    assert w.q(nid)["grand"] == round(float(sales.figures(w.con, lines, "0", json.loads(w.q(nid)["customer"]))["grand"]) * 100)


def test_two_people_editing_one_record(w):
    qid = w.quote()
    old = w.q(qid)["rev"]
    w.fill(qid)
    with pytest.raises(Conflict):
        w.fill(qid, [section(), item(rate="1")], rev=old)
    assert len(sales.lines_of(w.con, qid)) == 5, "the first save is untouched"
    with pytest.raises(Conflict):
        sales.submit(w.con, w.u("sales"), qid, old)


def test_a_failed_save_leaves_nothing_behind(w):
    qid = w.quote()
    before, n = [tuple(x.items()) for x in map(dict, sales.lines_of(w.con, qid))], len(db.history(w.con, "quote", qid))
    w.con.execute("CREATE TEMP TRIGGER boom BEFORE INSERT ON main.history BEGIN SELECT RAISE(ABORT, 'disk trouble'); END")
    with pytest.raises(sqlite3.Error):
        w.fill(qid, [section(), item(descr="Should not stay")])
    w.con.execute("DROP TRIGGER boom")
    assert str(before) == str([tuple(x.items()) for x in map(dict, sales.lines_of(w.con, qid))]) and len(db.history(w.con, "quote", qid)) == n


def test_the_database_itself_refuses(w):
    qid = w.quote()
    move(w, sales.submit, qid)
    for sql in ("UPDATE history SET who = 'x'", "DELETE FROM history", "DELETE FROM quotes", f"UPDATE quote_lines SET rate = '1' WHERE quote_id = {qid}",
                f"DELETE FROM quote_lines WHERE quote_id = {qid}", f"UPDATE quotes SET taxable = 1 WHERE id = {qid}",
                f"INSERT INTO quote_lines (quote_id, pos, kind, descr) VALUES ({qid}, 99, 'item', 'x')"):
        with pytest.raises(sqlite3.Error):
            w.con.execute(sql)


def test_customers_and_items(w):
    cid = w.customer("Aster Labs", gstin="36AAMCV3708M1ZS")
    for f, why in (({"name": "Other", "gstin": "36AAMCV3708M1ZS"}, "already has this GSTIN"), ({"name": "Other", "gstin": "36AAMCV3708M1ZT"}, "check digit"),
                   ({"name": "aster labs", "state_code": "36"}, "already a customer"), ({"name": "", "state_code": "36"}, "needed"), ({"name": "X", "state_code": "99"}, "State"),
                   ({"name": "X", "state_code": "36", "email": "nope"}, "email address")):
        with pytest.raises(Problem, match=why):
            sales.save_customer(w.con, w.u("sales"), f)
    sales.save_customer(w.con, w.u("sales"), {"name": "Aster Labs", "state_code": "36", "same_name": "yes"})
    sales.switch(w.con, w.u("sales"), "customers", "customer", cid, 1)
    with pytest.raises(Problem, match="inactive"):
        sales.new_quote(w.con, w.u("sales"), {"customer_id": cid, "title": "x", "line": "in"})
    f = {"code": "GYP75", "name": "Gypsum partition", "line": "in", "unit": "sq m", "gst_pct": "18", "wastage_pct": "6", "margin_pct": "16.5",
         "parts": json.dumps([{"name": "Boards", "kind": "Material", "amount": "1010"}, {"name": "Carpentry", "kind": "Contractor", "amount": "140"}])}
    iid = sales.save_item(w.con, w.u("sales"), f)
    assert sales.one(w.con, "items", iid, "item")["cost"] == "1210.60"
    with pytest.raises(Problem, match="already used"):
        sales.save_item(w.con, w.u("sales"), {**f, "code": "gyp75"})


def test_numbers_run_by_financial_year_and_never_repeat(w):
    with db.tx(w.con):
        got = [db.next_number(w.con, "quote", d) for d in ("2027-03-31", "2027-03-31", "2027-04-01")]
    assert got == ["VA/Q/26-27/001", "VA/Q/26-27/002", "VA/Q/27-28/001"]


def test_reading_an_excel_boq(w):
    import io

    import openpyxl
    sales.save_item(w.con, w.u("sales"), {"code": "CAT6A", "name": "CAT6A data point", "line": "it", "unit": "nos.", "gst_pct": "18", "cost": "2780", "margin_pct": "20"})
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in (["Office BoQ"], ["S.No", "Description", "Qty", "Unit", "Rate", "Amount"], ["A", "Networking"], [1, "CAT6A data point", 24, "nos.", None, None],
              [2, "Rack 42U", 1, "nos.", 45000, 45000], [None, "Total", None, None, None, 45000]):
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    out = sales.read_sheet(w.con, buf.getvalue(), "boq.xlsx", "it")
    items = [x for x in out["lines"] if x["kind"] == "item"]
    assert [x["descr"] for x in items] == ["CAT6A data point", "Rack 42U"] and out["matched"] == 1
    assert (items[0]["cost"], items[0]["rate"], items[1]["rate"]) == ("2780", "3475.00", "45000.00")
    w.quote(lines=out["lines"])
    for data, name in ((b"not excel", "a.xlsx"), (b"x", "a.pdf"), (b"", "a.csv"), (b"a,b\n1,2\n", "b.csv")):
        with pytest.raises(Problem):
            sales.read_sheet(w.con, data, name, "it")


def test_lost_and_reopened(w):
    qid = w.quote(lines=good_lines())
    move(w, sales.submit, qid)
    move(w, sales.send, qid, ahead(3))
    with pytest.raises(Problem, match="Note"):
        move(w, sales.lose, qid, "Other")
    move(w, sales.lose, qid, "Price", "8% higher")
    move(w, sales.reopen, qid, "They called back", ahead(2), by="owner")
    assert w.q(qid)["status"] == "Sent"


def test_same_order_cannot_be_booked_twice(w):
    cid = w.customer()
    ids = []
    for _ in range(2):
        qid = w.quote(cid)
        move(w, sales.submit, qid)
        move(w, sales.send, qid, ahead(3))
        ids.append(qid)
    f = {"po_number": "PO-1", "po_date": db.today(), "handover": ahead(30), "manager_id": w.u("pm")["id"]}
    move(w, sales.win, ids[0], f)
    with pytest.raises(Problem, match="already on project"):
        move(w, sales.win, ids[1], {**f, "po_number": "po-1"})
    assert w.q(ids[1])["status"] == "Sent"


def test_a_leaver_hands_over_a_quotation(w):
    qid = w.quote(by="sales")
    sales.submit(w.con, w.u("sales"), qid, w.q(qid)["rev"])
    sales.send(w.con, w.u("sales"), qid, w.q(qid)["rev"], ahead(0))
    new = w.u("sales2")
    assert w.post(w.client("sales"), f"/quotes/{qid}/owner", {"rev": w.q(qid)["rev"], "owner_id": new["id"]}).status_code == 403
    a = w.client("admin")
    assert "Reassign this quotation" in a.get(f"/quotes/{qid}").text
    w.post(a, f"/quotes/{qid}/owner", {"rev": w.q(qid)["rev"], "owner_id": new["id"]})
    assert w.q(qid)["owner_id"] == new["id"]
    assert w.q(qid)["number"] in w.client("sales2").get("/").text and w.q(qid)["number"] not in w.client("sales").get("/").text


def test_handing_over_does_not_free_the_preparer_to_approve(w):
    from conftest import item, section
    qid = w.quote(lines=[section(), item(cost="99", rate="100")], by="admin")
    sales.submit(w.con, w.u("admin"), qid, w.q(qid)["rev"])
    sales.hand_over(w.con, w.u("owner"), qid, w.q(qid)["rev"], w.u("sales")["id"])
    with pytest.raises(Exception, match="second person|prepared"):
        sales.decide(w.con, w.u("admin"), qid, w.q(qid)["rev"], True, "")
    sales.decide(w.con, w.u("owner"), qid, w.q(qid)["rev"], True, "")
