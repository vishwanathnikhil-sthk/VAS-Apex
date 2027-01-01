# ruff: noqa: F811 - s and w are fixtures
"""The outside review of 1.4.9 (docs/REVIEW-1.4.9.md), on the server. What is on screen is in test_window.py."""
import io
import json
import threading

import openpyxl
import pypdfium2
import pytest
from conftest import ahead, item, section
from test_books import ONE, project
from test_leads import lead
from test_review_146 import billed, goods, issued, note, order
from test_review_money import ask
from test_trade import day, s  # noqa: F401 - s is a fixture
from works import bill_done, issue, measure

from apex import bill, books, db, plan, practice, printing
from apex.db import Problem
from apex.rules import importer, textclean

from core import approvals, masters, pdfimport, users, v5, v43  # noqa: E402, I001 - after the tests that put it on the path


# ------------------------------------------------------------------ bills and the books
def small_bill(w):
    """Two items that come to 50.50 each with GST at 5%: 101 rupees."""
    pid, cid = project(w, [section(), item(qty="2", rate="48.10", cost="10", gst="5")])
    measure(w, pid, 1)
    v = bill_done(w, pid, retention_pct="0", retention_due="")
    issue(w, v)
    return pid, v


def test_credit_notes_rounded_one_by_one_come_to_the_bill_and_no_more(w):
    pid, v = small_bill(w)
    assert ONE(w, "invoices", v)["grand"] == 10100
    C = lambda: bill.save_credit(w.con, w.u("acc"), v, {"note": "x"}, [{"pos": "0", "qty": "1"}])  # noqa: E731
    a, b = C(), C()                                              # both are written before either is issued
    issue(w, a)
    issue(w, b)
    a, b = ONE(w, "invoices", a), ONE(w, "invoices", b)
    assert (a["grand"], a["round_off"], b["grand"], b["round_off"]) == (5100, 50, 5000, -50)
    owed = w.con.execute("SELECT account, SUM(amount) FROM entry_lines WHERE account IN (?, ?) GROUP BY account", (books.CUSTOMERS, books.CUST_ADVANCE)).fetchall()
    assert all(x[1] == 0 for x in owed), "nothing is owed, and no advance was made of a rounding"


def test_a_bill_under_reverse_charge_says_so_on_paper(w):
    pid, v = small_bill(w)
    v = dict(ONE(w, "invoices", v)) | {"reverse_charge": 1, "igst": 0, "grand": 100000, "taxable": 100000, "round_off": 0, "irn": ""}
    co, cust = db.get_setting(w.con, "company"), {**json.loads(v["customer"]), "pos": "29"}
    inter = bill.between_states(v, co, cust)
    assert inter and not bill.between_states({**v, "reverse_charge": 0}, co, cust)
    lines = [{**dict(bill.lines_of(w.con, v["id"])[0]), "amount": 100000, "gst_pct": "18"}]
    say = lambda x: "\n".join(p.get_textpage().get_text_range() for p in pypdfium2.PdfDocument(printing.invoice(x, lines, books.gst([(100000, "18")], not inter)[3], inter, ONE(w, "projects", pid), cust, co, "", None)))  # noqa: E731
    t = say(v)
    assert "reverse charge: Yes" in t and "IGST @ 18%, by recipient" in t and "180.00" in t and "CGST" not in t and "1,000.00" in t
    assert "reverse charge: No" in say({**v, "reverse_charge": 0})


def test_only_who_may_credit_a_bill_is_offered_a_credit_note(w):
    _pid, v = small_bill(w)
    assert 'data-open="credit"' in w.client("acc").get(f"/invoices/{v}").text


def test_a_project_handed_over_is_not_closed_with_an_open_snag(w):
    pid, _v = small_bill(w)
    w.con.execute("UPDATE projects SET status = 'Handed Over' WHERE id = ?", (pid,))
    w.con.execute("UPDATE tasks SET status = 'Done' WHERE project_id = ?", (pid,))
    plan.add_snag(w.con, w.u("pm"), pid, {"title": "Loose tile", "place": "Lobby", "line": "in", "owner_id": w.u("site")["id"], "due": ahead(1)})
    with pytest.raises(Problem, match="1 snag is not closed"):
        plan.end_project(w.con, w.u("owner"), pid, {"to": "Closed", "rev": ONE(w, "projects", pid)["rev"], "reason": ""})


def test_a_received_order_without_a_bill_keeps_the_project_open(w):
    pid, _cid = project(w, [section(), item()])
    vend = w.con.execute("INSERT INTO vendors (name, kind, state_code, created_at) VALUES ('V', 'Vendor', '36', ?)", (db.now(),)).lastrowid
    cols = {"number": "PO-X", "vendor_id": vend, "project_id": pid, "status": "Received", "taxable": 1000}
    for c in w.con.execute("PRAGMA table_info(pos)"):            # whatever else the table asks for
        if c["notnull"] and c["dflt_value"] is None and not c["pk"] and c["name"] not in cols:
            cols[c["name"]] = 1 if "INT" in c["type"] else "Purchase" if c["name"] == "kind" else ""
    w.con.execute(f"INSERT INTO pos ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(cols.values()))
    assert any("not billed by the vendor" in x for x in plan.before_close(w.con, ONE(w, "projects", pid)))


def test_a_refund_with_the_same_bank_reference_is_not_recorded_twice(w):
    pid, cid = project(w, [section(), item()])
    bill.save_money(w.con, w.u("acc"), "Receipt", {"party_id": cid, "project_id": pid, "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "5000", "ref": "A"}, [])
    f = {"dated": ahead(0), "account": "2402", "mode": "UPI", "ref": "R1", "reason": "Work stopped", "amount": "1000"}
    bill.refund(w.con, w.u("acc"), pid, f)
    with pytest.raises(Problem, match="already recorded"):
        bill.refund(w.con, w.u("acc"), pid, f)
    bill.refund(w.con, w.u("acc"), pid, {**f, "ref": "R2"})


# ------------------------------------------------------------------ files that are read
def sheet(rows, merge=(), pct=()):
    b, x = io.BytesIO(), openpyxl.Workbook()
    for r in rows:
        x.active.append(r)
    for c in pct:
        x.active[c].number_format = "0%"
    for m in merge:
        x.active.merge_cells(m)
    x.save(b)
    return importer.parse_xlsx(b.getvalue())


HEAD = ["S.No", "Description", "Qty", "Unit", "Rate", "GST %"]


def built(p):
    return importer.build_items(p, p["header_row"], p["mapping"])


def test_an_excel_error_is_no_text_and_is_said():
    p = sheet([HEAD, [1, "Camera", 2, "Nos", 100, 18], [2, "Cable", 5, "Nos", "#REF!", 18], [3, "#N/A", 1, "Nos", 50, 18]])
    got = json.dumps(built(p), default=str)
    assert "#REF!" not in json.dumps(p["rows"]) and "#N/A" not in json.dumps(p["rows"])
    assert got.count("shows an Excel error") == 2


def test_a_gst_rate_merged_down_is_the_rate_of_every_row():
    p = sheet([HEAD, [1, "Camera", 2, "Nos", 100, 0.18], [2, "Cable", 5, "Nos", 10, None], [3, "Switch", 1, "Nos", 50, None]], ["F2:F4"], ["F2"])
    assert not p["price_groups"], "a rate is not one price for three rows"
    items = [x for x in built(p)["items"] if x.get("type") != "section"]
    assert [str(x["gst_pct"]).rstrip("0").rstrip(".") for x in items] == ["18", "18", "18"]


def test_the_columns_of_a_pdf_do_not_take_time_by_the_width_of_a_letter():
    ch = lambda x, c, r=None: {"c": c, "l": x, "r": r or x + 5, "cy": 0, "h": 10}  # noqa: E731
    row = lambda n: {"chars": [ch(10, "1"), ch(12, "1"), ch(100, "2"), ch(200, "3")], "cy": 0, "h": 10, "y": n, "page": 0}  # noqa: E731
    assert [[round(x) for x in seg] for seg in pdfimport._columns([row(n) for n in range(4)], 0)] == [[10, 18], [100, 106], [200, 206]]


def test_only_the_joined_letters_are_taken_apart():
    assert textclean.clean_text("o\ufb03ce 25 m\u00b2, \u00bd inch") == "office 25 m\u00b2, \u00bd inch"


def test_a_withdrawal_below_zero_is_money_that_came_back():
    rows = [["Date", "Narration", "Withdrawal", "Deposit"], ["01/10/2026", "Charge", "500.00", ""], ["02/10/2026", "Charge returned", "-500.00", ""]]
    a, b = v43.parse_statement(rows)
    assert (a["debit"], a["credit"], b["debit"], b["credit"]) == ("500.00", "", "", "500.00")


# ------------------------------------------------------------------ lists
def test_a_model_that_names_nothing_does_not_join_two_products():
    k = masters.product_key
    assert k({"desc": "Fire panel", "make": "X", "model": "NA"}) != k({"desc": "Cable", "make": "X", "model": "NA"})
    assert k({"desc": "Fire panel", "make": "X", "model": "FP-200"}) == k({"desc": "Panel", "make": "x", "model": "fp 200"}) == "mm:xfp200"
    a, b = "\u0c38\u0c46\u0c28\u0c4d\u0c38\u0c30\u0c4d Pro 100", "\u0c2a\u0c4d\u0c2f\u0c3e\u0c28\u0c46\u0c32\u0c4d Pro 100"
    assert k({"desc": a}) != k({"desc": b}) and k({"desc": "Cable, 4 core"}) == "d:cable 4 core"
    old = {"id": "1", "desc": "Fire panel", "make": "X", "model": "NA", "key": "mm:xna"}      # saved before 1.4.10
    sold = masters.derive_products([{"date": "2026-10-01", "status": "Won", "items": [{"desc": "Fire panel", "make": "X", "model": "NA", "rate": "70"}]},
                                    {"date": "2026-10-02", "status": "Cancelled", "items": [{"desc": "Fire panel", "make": "X", "model": "NA", "rate": "9"}]}], (), masters.renamed_products([old]))
    row, = masters.merge_products([old], sold)
    assert row["last_sell"]["rate"] == "70" and len(row["sell"]) == 1, "what was cancelled was not sold"


def test_the_most_urgent_of_two_about_one_guarantee_stays():
    t = v5.sort_tasks([v5.task("amber", "Expires soon", key="bg1"), v5.task("red", "Release overdue", key="bg1")])
    assert [x["title"] for x in t] == ["Release overdue"]


def test_the_log_of_one_person_is_not_that_of_another(s):
    st = s.trade.store()
    for uid in ("user", "user-2"):
        users.audit(st, {"id": uid, "name": uid}, "Looked", "x")
    assert {r["user"] for r in users.read_audit(st, uid="user")} == {"user"} and {r["user"] for r in users.read_audit(st, uid="user-2")} == {"user-2"}


def test_the_user_list_read_by_another_thread_does_not_hide_a_change(s):
    st = users.UserStore(s.trade.store())
    mine = st.load()
    users.UserStore(s.trade.store()).save([*mine, {"id": "new", "name": "New", "username": "new"}])
    t = threading.Thread(target=st.load)
    t.start()
    t.join()
    with pytest.raises(Exception, match="changed at the same time"):
        st.save(mine)


def test_a_quotation_from_a_lead_leaves_what_another_person_saved(s):
    d = lead(s)
    q = s.do("sales", "lead_to_quote", d["id"], "VA")
    now = s.do("sales", "get_lead", d["id"])
    assert now["quote_ids"] == [q["quote_id"]] and now["stage"] == "Proposal" and now["history"][-1]["from"] == "New"
    assert now["version"] == d["version"], "an open page can still save"


def test_an_approval_ends_when_the_company_or_the_reverse_charge_changes():
    old = {"items": [goods()], "entity_id": "VA", "reverse_charge": "No"}
    old["approval"] = {"state": "approved", "fp": approvals.fingerprint("order", old)}
    assert approvals.same_fp("order", old, old)
    assert not approvals.same_fp("order", {**old, "entity_id": "VB"}, old) and not approvals.same_fp("order", {**old, "reverse_charge": "Yes"}, old)


def test_a_rate_credited_gives_no_goods_back_in_the_hsn_report(s):
    inv = billed(s, order(s, [goods("3", "100")], "none", ""), 3)
    issued(s, note(s, inv, "Rate difference", n=1))
    r = ask(s, "accounts", "run_report", "hsn_summary", {"from": day(-30), "to": day(0)})
    assert r["ok"], r
    assert [float(x["qty"]) for x in r["data"]["rows"] if x.get("hsn") == goods()["hsn"]] == [3.0]


# ------------------------------------------------------------------ practice copy
def test_a_practice_copy_that_was_cut_off_is_made_again(tmp_path, monkeypatch):
    at = tmp_path / "practice"

    def cut(_s):
        raise KeyboardInterrupt
    monkeypatch.setattr(practice, "_fill", cut)
    with pytest.raises(KeyboardInterrupt):
        practice.build(at)
    assert (at / "apex.db").exists()
    made = []
    monkeypatch.setattr(practice, "_fill", lambda s_: made.append(s_))
    assert practice.build(at) and len(made) == 1 and not practice.build(at)
