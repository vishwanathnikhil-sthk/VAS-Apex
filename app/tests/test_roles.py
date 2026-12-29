# ruff: noqa: F811 - s is a fixture of test_trade.py
"""What each role finds on its desk, and what it must not be shown or told (1.0.8)."""
import json
import re

import pytest
from test_leads import lead
from test_trade import day, s  # noqa: F401 - s is a fixture

from apex import practice as pr

ROLES = ("owner", "admin", "sales", "manager", "site", "accounts")


def call(s, who, name, *args):
    """As the window asks, through the page's own address, with the rights of that person only."""
    s.__dict__.setdefault("clients", {})
    if who not in s.clients:
        c = s.app.test_client()
        assert c.post("/sign-in", data={"username": who, "password": pr.WORDS}).status_code == 302
        s.clients[who] = c, re.search(r'name="csrf" value="([^"]+)"', c.get("/help").text)[1]
    c, t = s.clients[who]
    return c.post("/api/" + name, json=list(args), headers={"X-CSRF": t}).get_json()


def ok(s, who, name, *args):
    r = call(s, who, name, *args)
    assert r["ok"], r
    return r["data"]


def home(s, who, desk=""):
    return ok(s, who, "desk_home", desk)


def test_everyone_starts_on_the_desk_of_their_own_work(s):
    first = {who: home(s, who)["desk"] for who in ROLES}
    assert first == {"owner": "management", "admin": "management", "sales": "sales", "manager": "projects", "site": "projects", "accounts": "accounts"}
    assert [d["key"] for d in home(s, "site")["desks"]] == ["projects"]
    assert "sales" not in [d["key"] for d in home(s, "manager")["desks"]] and "projects" in [d["key"] for d in home(s, "owner")["desks"]]


@pytest.mark.parametrize("asked", ["", "sales", "management", "projects"])
def test_the_site_engineer_is_shown_no_money(s, asked):
    d = home(s, "site", asked)
    t = json.dumps(d, ensure_ascii=False)
    assert "₹" not in t and not d.get("money") and not any(x["amount"] for x in d["tasks"]) and d["desk"] == "projects"
    b = ok(s, "site", "dashboard")
    assert not b["kpis"] and set(b["hidden"]) == {"overdue", "drafts", "pi_due", "to_buy", "po_drafts"}, "hidden, and said to be hidden"


def test_hidden_lists_are_named_and_shown_ones_are_not(s):
    assert set(ok(s, "sales", "dashboard")["hidden"]) >= {"to_buy", "po_drafts"}
    assert not ok(s, "owner", "dashboard").get("hidden") and "po_drafts" not in ok(s, "manager", "dashboard")["hidden"]
    assert not call(s, "sales", "p2p_overview")["ok"] and ok(s, "manager", "p2p_overview")


def test_overdue_means_past_its_date(s):
    lead(s, company="Late Hotels", next_action="Call", next_date=day(-2))
    d = home(s, "sales")
    late = [t for t in d["tasks"] if "Late Hotels" in t["title"]]
    assert late and late[0]["late"] and late[0]["open"]["kind"] == "lead" and d["late"] == sum(t["late"] for t in d["tasks"])
    for who in ROLES:
        for k in [x["key"] for x in home(s, who)["desks"]]:
            h = home(s, who, k)
            assert h["late"] == sum(t["late"] for t in h["tasks"]) or h["more"], (who, k)
            assert not (h["tasks"] and "No pending actions" in (h["insight"].get("text") or "")), (who, k)


def test_project_items_stand_on_the_desks_they_belong_to(s):
    for k in ("sales", "accounts", "stores"):
        assert not [t for t in home(s, "owner", k)["tasks"] if t["go"].endswith("/plan")], k


def test_the_role_is_named_as_in_users(s):
    assert ok(s, "owner", "auth_state")["me"]["role_label"] == "Owner"
