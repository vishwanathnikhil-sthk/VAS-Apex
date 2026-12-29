"""Layer 2b: every form, as every role, with empty, wrong, huge and hostile values. Nothing may crash or half-save."""
import io
import os
import random

from conftest import PEOPLE
from test_access import TABLE, fill_world

from apex import books

NASTY = ["", " ", "0", "-1", "abc", "1e400", "NaN", "Infinity", "99999999999999999999", "2026-13-45", "0001-01-01", "9999-12-31", "'; DROP TABLE users;--", "<script>x</script>",
         "x" * 5000, "\x00\x01", "₹1,20,000.50", "Owner", "Draft", "[]", "{}", '[{"kind":"Material"}]', "null", "../../etc/passwd", "अपार्टमेंट", "2026-12-20", "2401", "5101", "hq", "in", "yes", "1", "2", "Done", "Posted", "Issued", "{n}", "{fy.x}", "36"]
FIELDS = ["name", "gstin", "state_code", "address", "contact", "phone", "email", "same_name", "rev", "code", "line", "unit", "make", "hsn", "gst_pct", "parts", "wastage_pct", "cost", "margin_pct", "price_checked",
          "customer_id", "title", "site", "value", "source", "owner_id", "follow_up", "note", "to", "reason", "enquiry_id", "po_number", "po_date", "handover", "manager_id", "do", "role", "username", "password", "part",
          "min_margin", "quote_value", "price_days", "valid_days", "idle_minutes", "gst_rates", "units", "enquiry", "quote", "project", "folder", "keep", "note_no", "phase", "kind", "start", "finish", "waits", "checklist", "status", "done_pct", "held", "ok", "push", "text", "for_id", "day", "people", "weather", "work", "held_by", "days_lost", "place", "due", "days", "customer_ref", "order_line_id", "descr", "hsn", "qty", "cost", "rate", "on_site", "lead_days",
          "need_id", "account", "vendor_id", "dated", "retention_pct", "retention_due", "po_line_id", "rejected", "challan", "msme", "tds_kind", "tds_pct", "pay_days", "city", "pin", "bill_no", "bill_date", "total", "tds", "gst_tds", "retention", "reverse_charge", "pos", "supply", "advance", "amount", "dr", "cr", "opening", "reverse", "upto",
          "party_id", "mode", "ref", "doc_kind", "doc_id", "pay", "advance_used", "office", "account_row", "spend_project", "amount_row", "entry_line", "active", "look", "holidays", "po_value", "pay_value", "po_terms", "invoice_terms", "change", "po", "work", "grn", "vbill", "invoice", "credit", "receipt", "payment", "entry", "terms", "cin", "signatory", "bank", "old", "new", "again"]


def forms(w):
    for r in w.app.url_map.iter_rules():
        if "POST" in r.methods and r.endpoint not in ("sign_out", "setup", "backup_now", "user"):
            yield r


def test_every_form_with_bad_values(w):
    ids = fill_world(w)
    rnd = random.Random(int(os.environ.get("APEX_SEED", 11)))
    n = 0
    for name in PEOPLE:
        c = w.client(name)
        for r in forms(w):
            tok = w.token(c)
            for rid in ([1, 2, 3, 999999] if "quotes/<" not in r.rule else [*ids.values(), 999999]):
                url = r.rule.replace("<int:rid>", str(rid)).replace("<kind>", rnd.choice(["task", "snag", "po", "x"]))
                for k in range(3):
                    data = {} if k == 0 else {f: rnd.choice(NASTY) for f in FIELDS}
                    if k == 2 and "quotes/<" in r.rule and rid != 999999:
                        data["rev"] = w.q(rid)["rev"]
                    if data.get("do") == "switch" or "/switch" in r.rule and k == 2:
                        data["rev"] = "-5"
                        data["do"] = "x"
                    if k == 2 and "quotes/<" not in r.rule:                # a right version number, so the form gets past the first check
                        t = TABLE.get(r.endpoint.split("_")[0]) or {"snag": "snags", "need": "needs", "vbill": "vbills", "money": "moneys", "invoice": "invoices", "project": "projects", "plan": "projects"}.get(r.endpoint.split("_")[0])
                        x = w.con.execute(f"SELECT rev FROM {t} WHERE id = ?", (rid,)).fetchone() if t in ("tasks", "changes", "pos", "vendors", "vbills", "moneys", "snags", "needs", "invoices", "projects") else None
                        data["rev"] = x[0] if x else ""
                        if data.get("do") == "switch":
                            data["do"] = "x"
                    if rnd.random() < .2:
                        data["file"] = (io.BytesIO(rnd.choice([b"", b"x", b"%PDF-1", b"{}", b"a,b\n1,2", b"PK\x03\x04zz"])), rnd.choice(["a.pdf", "b.json", "c.csv", "d.xlsx", "e.jpg", "../f.txt"]))
                    res = c.post(url, data={**data, "csrf": tok})
                    assert res.status_code in (200, 302, 400, 403, 404, 409, 413), (name, url, res.status_code, data)
                    n += 1
    assert n > 1500
    assert not w.con.execute("SELECT page, detail FROM errors").fetchall()
    assert w.con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert w.con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines").fetchone()[0] == 0 and books.broken_seal(w.con) is None


def test_the_builder_with_bad_json(w):
    ids = fill_world(w)
    c, qid = w.client("sales"), ids["Draft"]
    before = w.con.execute("SELECT COUNT(*) FROM quote_lines WHERE quote_id = ?", (qid,)).fetchone()[0]
    good = {"rev": w.q(qid)["rev"], "title": "t", "dated": "2026-12-24", "valid_until": "2027-01-24", "disc_pct": "0"}
    sec, it = {"kind": "section", "line": "in", "descr": "S"}, {"kind": "item", "descr": "I", "unit": "nos.", "qty": "1", "cost": "1", "rate": "2", "gst_pct": "18"}
    bad = [[], "x", 5, {}, {**good}, {**good, "lines": "x"}, {**good, "lines": [1]}, {**good, "lines": [it]}, {**good, "lines": [sec] * 2001}]
    for f, vals in {"qty": ["-1", "abc", "1e400", "1.23456", None, [], {}], "rate": ["-1", "1e20", "0.001"], "gst_pct": ["17", "-5", "x"], "descr": ["", None, "x" * 5000], "hsn": ["12", "abcd"],
                    "parts": ["x", [1], [{"kind": "Gold", "name": "x", "amount": "1"}], [{"kind": "Material", "name": "x", "amount": "-4"}]], "wastage_pct": ["101", "x"]}.items():
        bad += [{**good, "lines": [sec, {**it, f: v}]} for v in vals if not (f == "qty" and v is None)]
    bad += [{**good, "disc_pct": "101", "lines": [sec, it]}, {**good, "dated": "x", "lines": [sec, it]}, {**good, "valid_until": "2020-01-01", "lines": [sec, it]}, {**good, "line": 1, "lines": [{**sec, "line": "zz"}]}]
    for b in bad:
        r = w.post(c, f"/quotes/{qid}/save", json=b)
        assert r.status_code == 400 and r.get_json()["error"], b
        assert w.post(c, "/quotes/calc", json={"id": qid, **(b if isinstance(b, dict) else {"lines": b})}).status_code in (200, 400), b
    assert w.con.execute("SELECT COUNT(*) FROM quote_lines WHERE quote_id = ?", (qid,)).fetchone()[0] == before
    assert w.post(c, f"/quotes/{qid}/save", json={**good, "lines": [sec, {**it, "item_id": "7; DROP"}]}).status_code == 200
    r = w.post(c, f"/quotes/{qid}/save", json={**good, "lines": [sec, it]})
    assert r.status_code == 409 and r.get_json()["conflict"]
    assert not w.con.execute("SELECT detail FROM errors").fetchall()


def test_an_error_is_kept_and_the_person_gets_plain_words(w, monkeypatch):
    from apex import desk
    monkeypatch.setattr(desk, "needs", lambda *_: 1 / 0)
    r = w.client("sales").get("/")
    assert r.status_code == 500 and "Nothing was saved" in r.text and "ZeroDivision" not in r.text
    e = w.con.execute("SELECT * FROM errors").fetchone()
    assert "ZeroDivisionError" in e["detail"] and e["who"] == "Sales Person"


def test_made_up_addresses_get_plain_answers(w):
    fill_world(w)
    c = w.client("owner")
    big = "9" * 22
    for r in w.app.url_map.iter_rules():
        if "GET" in r.methods and "<int" in r.rule:
            u = r.rule.replace("<int:rid>", big).replace("<int:code>", big)
            assert c.get(u).status_code in (302, 404), u
    for u in ("/orders/new?project={0}&need={0}&vendor={0}", "/vendor-bills/new?po_id={0}&vendor_id={0}", "/receipts/new?party_id={0}", "/payments/new?party_id={0}&office=yes", "/workspace?who={0}", "/enquiries/new?customer={0}", "/quotes/new?customer={0}", "/projects?page={0}", "/accounts?from=2026-13-01&to=x",
              "/accounts?from=2030-01-01&to=2020-01-01", "/accounts/gst?from={0}", "/accounts/bank?account={0}", "/accounts/ledger/2402?line=zz&from=1999-01-01", "/projects/1/plan?view=zz", "/accounts/trial?to=9999-12-31", "/accounts/sheet?as=xlsx", "/accounts/ages?as=xlsx", "/accounts/gst?as=xlsx", "/accounts?as=xlsx"):
        assert c.get(u.format(big)).status_code in (200, 302, 400), u
    assert not w.con.execute("SELECT page, detail FROM errors").fetchall()
