"""Apex's own pages and forms on a company with real work: every role, right and wrong values, addresses with odd endings.
Nothing may crash, and the books must agree with the documents after it."""
import os
import random
import re

import pytest
from test_forms import FIELDS, NASTY
from test_trade import day, sums

from apex import practice
from apex.practice import Steps
from apex.web import create_app

ROLES = ("owner", "admin", "sales", "manager", "site", "accounts")
QUERY = ["", "x", "-1", "0", "99999999999999999999999", "2026-13-45", "0001-01-01", "9999-12-31", "%00", "<b>", "'", "All", "in", "hq", "26-27", "99-00", "board", "gantt", "yes", "1", "\u0905"]
KEYS = ["q", "status", "view", "from", "to", "fy", "line", "page", "kind", "project_id", "party_id", "po_id", "month", "sort", "day", "tab", "who", "all", "show", "since", "upto", "vendor_id", "office", "opening", "id", "period", "quarter", "as_on", "on", "at", "level", "filter", "mine"]


@pytest.mark.parametrize("seed", range(int(os.environ.get("APEX_SEEDS", 1))))
def test_every_form_and_address_on_real_work(tmp_path, seed):
    seed += int(os.environ.get("APEX_FROM", 0))
    rnd = random.Random(seed)
    practice.build(tmp_path / "data")
    app = create_app(tmp_path / "data", testing=False)
    s = Steps(app)
    con, clients = s.con, {}
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    for u in ROLES:
        c = clients[u] = app.test_client()
        assert c.post("/sign-in", data={"username": u, "password": practice.WORDS}).status_code == 302
    skip = ("sign_out", "setup", "backup_now", "user", "sign_in", "static", "desk_file", "desk_call", "restore", "lines_down")
    rules = [r for r in app.url_map.iter_rules() if r.endpoint not in skip and "/password" not in r.rule and "restore" not in r.rule and "shut" not in r.rule and "stream" not in r.rule and "events" not in r.rule]
    exts = [r[0] for r in con.execute("SELECT ext FROM projects UNION SELECT ext FROM invoices UNION SELECT ext FROM vbills")] + ["x", "0" * 32]
    right = [day(0), day(-3), day(5), "100", "1", "2", "5000", "it", "in", "re", "co", "A plain reason", "yes", "Work", "4001", "2401", "NEFT", "UTR9", "Done", "In progress", "High", "Issue", "Return"]
    steps = ["Posted", "Reversed", "Approved", "Cancelled", "Closed", "Draft", "Issued", "Sent", "Done", "Won"]
    bad = []
    for n in range(int(os.environ.get("APEX_STEPS", 700))):
        r, u = rnd.choice(rules), rnd.choice(ROLES)
        url = re.sub(r"<int:\w+>", lambda m: str(rnd.choice([1, 1, 2, 2, 3, 4, 5, 6, 7, 8, 999999, 0])), r.rule)
        url = re.sub(r"<[^>]*>", lambda m: rnd.choice([*exts, "task", "snag", "po", "2402", "1401"]), url)
        page = clients[u]
        if "POST" in r.methods and rnd.random() < .7:
            tok = re.search(r'name="csrf" value="([^"]+)"', page.get("/help").text)[1]
            data = {f: rnd.choice(right if rnd.random() < .7 else NASTY) for f in FIELDS if rnd.random() < .85}
            for f in list(data):
                if f.endswith("_id") and rnd.random() < .8:
                    data[f] = str(rnd.randint(1, 6))
            m = re.search(r"/(\d+)", url)
            t = [x for x in tables if x.startswith(url.split("/")[1][:4])]
            if m and t and rnd.random() < .8:
                for x in t:
                    try:
                        v = con.execute(f"SELECT rev FROM {x} WHERE id = ?", (m[1],)).fetchone()
                    except Exception:
                        v = None
                    data["rev"] = v[0] if v else data.get("rev", "")
            if "to" in data or rnd.random() < .5:
                data["to"] = rnd.choice(steps)
            if rnd.random() < .3:
                data["office"] = "yes"
            res = page.post(url, data={**data, "csrf": tok})
        elif "GET" in r.methods:
            data = {k: rnd.choice(QUERY) for k in rnd.sample(KEYS, 5)}
            res = page.get(url, query_string=data)
        else:
            continue
        if res.status_code >= 500 or res.status_code not in (200, 302, 304, 400, 403, 404, 405, 409, 413):
            bad.append((u, r.rule, res.status_code, {k: str(v)[:60] for k, v in data.items()} if len(bad) < 3 else ""))
        if os.environ.get("APEX_TRACE") and "POST" in r.methods and res.status_code == 302:
            print(n, u, url, {k: str(v)[:40] for k, v in data.items() if k in ("do", "amount", "kind", "mode", "dated", "party_id", "project_id", "account", "reason", "status")}, con.execute("SELECT COUNT(*) FROM entries").fetchone()[0])
        if n % 50 == 0 or os.environ.get("APEX_TRACE"):
            sums(s)
    said = [(r["page"], r["detail"][-700:]) for r in con.execute("SELECT page, detail FROM errors")]
    seen = {}
    for p, d in said:
        seen.setdefault(re.sub(r"\s+", " ", d[-260:]), p)
    assert not bad and not seen, "\n" + "\n".join(f"E {p} :: {d}" for d, p in seen.items()) + f"\n{bad[:4]}"
    sums(s)


def test_the_accounts_of_a_document_change_only_with_the_document(tmp_path):
    practice.build(tmp_path / "data")
    app = create_app(tmp_path / "data")
    s, c = Steps(app), app.test_client()
    c.post("/sign-in", data={"username": "accounts", "password": practice.WORDS})
    tok = re.search(r'name="csrf" value="([^"]+)"', c.get("/help").text)[1]
    n = s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    for m in s.con.execute("SELECT id, rev FROM moneys WHERE ext <> ''").fetchall():
        for to in ("Reversed", "Posted", "", "x"):
            assert "Reversed" not in c.post(f"/money/{m['id']}/decide", data={"csrf": tok, "rev": m["rev"], "to": to, "reason": "Entered twice"}, follow_redirects=True).text.split("<h1")[0]
    v = s.con.execute("SELECT v.id, p.customer_id, v.project_id FROM invoices v JOIN projects p ON p.id = v.project_id WHERE v.ext <> '' AND v.status = 'Issued'").fetchone()
    form = {"csrf": tok, "party_id": v["customer_id"], "dated": day(0), "account": "2402", "mode": "Bank transfer", "amount": "100", "ref": "U1"}
    for more in ({"doc_kind": "invoice", "doc_id": v["id"], "pay": "100"}, {"project_id": v["project_id"]}):
        assert "Billing, Receipts" in c.post("/receipts/new", data={**form, **more}, follow_redirects=True).text
    b = s.con.execute("SELECT id, vendor_id FROM vbills WHERE ext <> ''").fetchone()
    assert "Vendor Payments" in c.post("/payments/new", data={**form, "party_id": b["vendor_id"], "doc_kind": "vbill", "doc_id": b["id"], "pay": "100"}, follow_redirects=True).text
    assert s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == n
    sums(s)
