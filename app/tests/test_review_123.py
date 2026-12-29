# ruff: noqa: F811 - s, browser and base are fixtures of other files
"""What the Owner decided after the review of 1.2.0: from a limit, a site expense is approved by the Owner or an Admin."""
import pytest
from test_expense import decide, put
from test_map import base, desk  # noqa: F401 - a fixture
from test_screens import browser  # noqa: F401 - a fixture
from test_trade import call, job, s, sign_in, sums, total  # noqa: F401 - s is a fixture

from apex import db, desk as home
from apex.db import Problem


def set_limit(s, v):
    c = s.app.test_client()
    sign_in(c, "owner")
    r = call(c, "save_app_settings", {**s.trade.store().read_setting("app", {}), "appr_expense_value": v})
    assert r["ok"], r
    return c


def page(s, who, rid):
    c = s.app.test_client()
    sign_in(c, who)
    return c.get(f"/expenses/{rid}").text


def test_from_the_limit_only_the_owner_or_an_admin_approves(s):
    job(s)
    below, at, more = (put(s, "site", amount=v) for v in ("99999.99", "100000", "100001"))
    assert decide(s, "manager", below) == "Posted"
    for rid in (at, more):
        with pytest.raises(Problem, match="Owner or an Admin"):
            decide(s, "manager", rid)
        t = page(s, "manager", rid)
        assert ">Approve<" not in t and "the Owner or an Admin" in t
        assert ">Approve<" in page(s, "admin", rid)
    assert total(s, 1435) == -9999999, "nothing else is posted"
    assert (decide(s, "admin", at), decide(s, "owner", more)) == ("Posted", "Posted")
    sums(s)


def test_the_desk_shows_a_project_manager_only_what_they_can_approve(s):
    job(s)
    small, big = put(s, "site", amount="500"), put(s, "site", amount="200000")
    links = lambda who: {x["url"] for x in home.needs(s.con, s.who(who)) if x["url"].startswith("/expenses/")}  # noqa: E731
    assert links("manager") == {f"/expenses/{small}"}
    assert links("admin") == links("owner") == {f"/expenses/{small}", f"/expenses/{big}"}


def test_the_limit_is_set_in_rules_and_limits_and_0_is_no_limit(s):
    job(s)
    c, rid = set_limit(s, 5000), put(s, "site", amount="5000")
    with pytest.raises(Problem, match="5,000"):
        decide(s, "manager", rid)
    old = db.get_setting(s.con, "limits")
    r = c.post("/settings", data={"part": "limits", **old, "idle_minutes": "45"}, headers={"X-CSRF": c.apex})      # the time limit is saved on another page
    assert r.status_code == 302 and db.get_setting(s.con, "limits") == {**old, "idle_minutes": 45}
    set_limit(s, 0)
    assert decide(s, "manager", rid) == "Posted"


def test_the_limit_on_the_settings_page(browser, base):
    g = desk(browser, base, "owner")
    g.evaluate("goTab('settings:rules')")
    g.wait_for_timeout(900)
    assert g.input_value("#d_appr_expense") == "100000"
    for v in ("25000", "100000"):                                            # the last one puts it back for the other tests
        g.fill("#d_appr_expense", v)
        g.click("#d_save2")
        g.wait_for_timeout(700)
        assert g.evaluate("call('init').then(d => d.app.appr_expense_value)") == int(v)
    assert not g.faults
    g.context.close()
