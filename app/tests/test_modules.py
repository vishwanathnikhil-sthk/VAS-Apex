# ruff: noqa: F811 - s is a fixture of test_trade.py
"""Modules that the Owner or an Admin switches off (core/modules.py)."""
import re

import pytest
from conftest import ROOT
from test_deep import reports_agree
from test_deep_inputs import params
from test_review_103 import call, sign_in
from test_review_money import ask
from test_trade import day, job, s, sums, total  # noqa: F401 - s is a fixture

from apex.practice import lines_of

DOCS = ("d", "o", "q", "b", "p")
WHO = ("owner", "admin", "sales", "manager", "site", "accounts")


@pytest.fixture(autouse=True)
def all_on():
    yield
    from core import modules
    modules.set_off(())


def switch(s, *off, who="owner"):
    x = ask(s, who, "set_modules", list(off))
    assert x["ok"], x
    return {m["key"]: m["on"] for m in x["data"]}


def test_only_the_owner_and_an_admin_switch(s):
    for who in ("sales", "manager", "site", "accounts"):
        assert not ask(s, who, "set_modules", ["letters"])["ok"] and not ask(s, who, "list_modules")["ok"]
    assert switch(s, "letters", who="admin")["letters"] is False
    assert all(switch(s).values())
    for bad in (["x"], "letters", [None], None, [["letters"]], {"letters": 1}):
        assert not ask(s, "owner", "set_modules", bad)["ok"], bad
    assert all(m["on"] for m in ask(s, "owner", "list_modules")["data"])
    said = [r for r in ask(s, "owner", "read_audit")["data"] if r["action"] == "set_modules"]
    assert len(said) == 2


def test_every_step_of_a_module_is_refused_to_every_role(s):
    from api.base import NEED
    from core import modules
    for key, m in modules.MODULES.items():
        switch(s, key)
        steps = [n for n, need in NEED.items() if n in m.get("steps", ()) or isinstance(need, tuple) and not callable(need[0]) and need[0] in m.get("areas", ())]
        assert steps or m.get("paths"), key
        for n in steps:
            args = [{} if p.name in DOCS else "" for p in params(n) if p.default is p.empty]
            for who in WHO:
                x = ask(s, who, n, *args)
                assert not x["ok"], (key, n, who)
            assert any(w in x["error"] for w in ("is disabled", "expected form", "This bill has no vendor PO")), (n, x)      # a damaged request is refused before the module is looked at


def test_steps_shared_by_kind_follow_the_kind(s):
    switch(s, "billing")
    assert "disabled" in ask(s, "owner", "list_bills", "invoice")["error"] and "disabled" in ask(s, "accounts", "new_bill", "receipt", "VA")["error"]
    assert "disabled" in ask(s, "owner", "cancel_bill", "receipt", "x", "y z")["error"]
    switch(s, "purchase")
    assert ask(s, "owner", "list_bills", "invoice")["ok"] and "disabled" in ask(s, "owner", "list_vendor_docs", "vendor_po")["error"]
    assert ask(s, "owner", "list_vendor_bills")["ok"], "payables is another module"
    assert ask(s, "owner", "list_orders")["ok"] and ask(s, "owner", "list_quotes")["ok"]


def test_a_step_that_apex_takes_for_a_person_is_refused_too(s):
    from core.storage import StorageError
    switch(s, "billing")
    with pytest.raises(StorageError, match="disabled"):
        s.do("owner", "new_bill", "invoice", "VA")


def test_pages_menu_reports_and_what_waits(s):
    c = s.app.test_client()
    sign_in(c, "owner")
    was = call(c, "init")["data"]
    assert was["off"] == {"areas": [], "tabs": []} and "/projects" in was["apex"] and "/workspace" in was["apex"]
    switch(s, "projects", "team", "purchase", "payables", "tenders", "leads")
    now = call(c, "init")["data"]
    assert not {"/projects", "/timeline", "/workspace", "/team", "/orders"} & set(now["apex"]) and "/accounts" in now["apex"]
    assert now["off"] == {"areas": ["po", "vbill", "vpay", "vq"], "tabs": ["leads", "serials", "tenders"]}
    gone = {r["key"] for r in was["reports"]} - {r["key"] for r in now["reports"]}
    assert gone == {"purchase_register", "payables", "vendor_payments"} and not ask(s, "owner", "run_report", "payables", {})["ok"]
    assert ask(s, "owner", "run_report", "sales_register", {})["ok"], "GST is always reported"
    for path in ("/projects", "/projects/1", "/workspace", "/team", "/timeline"):
        r = c.get(path)
        assert r.status_code == 400 and "disabled" in r.text, path
    assert c.get("/accounts").status_code == 200 and c.get("/projectsx").status_code == 404
    for step in ("desk_home", "dashboard", "v44_due", "approvals_pending", "exceptions_now"):
        assert ask(s, "owner", step)["ok"], step
    switch(s)
    assert call(c, "init")["data"]["apex"] == was["apex"] and c.get("/projects").status_code == 200


def test_the_desk_and_the_workspace_leave_out_what_is_off(tmp_path):
    from apex import practice
    from apex.web import create_app
    practice.build(tmp_path / "data")
    app = create_app(tmp_path / "data")
    c = app.test_client()
    sign_in(c, "owner")
    links = lambda: {str(t.get("go") or "").split("/")[1] for d in [call(c, "desk_home", "management")["data"]] for t in [*d["tasks"], *d["week"]] if str(t.get("go") or "").startswith("apex:/")}  # noqa: E731
    was = links()
    assert was & {"projects", "tasks", "workspace"}
    assert call(c, "set_modules", ["projects", "team"])["ok"]
    assert not links() & {"projects", "tasks", "workspace", "extra", "timeline"}
    assert call(c, "set_modules", ["projects"])["ok"]
    r = c.get("/workspace")
    assert r.status_code == 200 and 'href="/tasks/' not in r.text and 'href="/projects/' not in r.text
    for who in WHO:                                               # with every module on and off, nobody's page breaks
        w = app.test_client()
        sign_in(w, who)
        for off in ([], ["projects"], ["projects", "purchase", "billing", "leads"]):
            assert call(c, "set_modules", off)["ok"]
            assert w.get("/workspace").status_code == 200 and call(w, "desk_home")["ok"], (who, off)
    assert call(c, "set_modules", [])["ok"] and links() == was


def test_records_and_accounts_stay_and_come_back(s):
    o = job(s)
    k = lines_of(o)[0]["line_id"]
    b = s.issue(s.bill("ra_bill", o, {k: 4}, day(-5), retention_pct="5"))
    due, n = total(s, 2301), s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    switch(s, "billing", "projects", "team", "purchase", "payables", "letters")
    s.app.config["TRADE"].store()
    assert total(s, 2301) == due and s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == n
    o2 = job(s)                                                   # an order still opens its project, so its cost has a place in the accounts
    assert s.project(o2)
    switch(s)
    assert ask(s, "accounts", "get_bill", "ra_bill", b["id"])["data"]["status"] == "Issued"
    sums(s)
    reports_agree(s)


def test_approvals_of_a_module_that_is_off_wait(s):
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 2}, day(-3)))
    assert ask(s, "accounts", "cancel_bill", "invoice", b["id"], "Wrong rate")["ok"]
    assert len(ask(s, "owner", "approvals_pending")["data"]) == 1
    switch(s, "billing")
    assert not ask(s, "owner", "approvals_pending")["data"]
    assert not ask(s, "owner", "approve_doc", "credit_note", "x")["ok"]
    switch(s)
    assert len(ask(s, "owner", "approvals_pending")["data"]) == 1


def test_a_restart_and_a_damaged_setting(s):
    from core import modules
    switch(s, "letters")
    modules.set_off(())
    s.trade._store = None
    s.trade.store()
    assert modules.off() == {"letters"}, "read again when Apex starts"
    s.trade.store().write_setting("modules", {"off": ["letters", "a module of a later version", 5]})
    s.trade._store = None
    s.trade.store()
    assert modules.off() == {"letters"}


def test_the_list_names_only_what_exists():
    from api.base import NEED
    from core import modules, reports, users
    names = (ROOT / "trade" / "ui" / "names.js").read_text(encoding="utf-8")
    used = set()
    for k, m in modules.MODULES.items():
        assert m["label"] and m["hint"] and set(m) <= {"label", "group", "hint", "areas", "steps", "tabs", "paths", "reports"}, k
        assert set(m.get("areas", ())) <= set(users.DOC_AREAS) and set(m.get("steps", ())) <= set(NEED) and set(m.get("reports", ())) <= set(reports.REPORT_LABEL), k
        assert all(re.search(rf"^  '{t}'", names, re.M) for t in m.get("tabs", ()) if t != "project"), k
        for w in ("areas", "steps", "tabs", "paths", "reports"):
            mine = {(w, x) for x in m.get(w, ())}
            assert not mine & used, "one place for each"
            used |= mine
