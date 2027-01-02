# ruff: noqa: F811 - s is a fixture of test_trade.py
"""Every page of 2.0.0 opens for every role that may open it, with real records in it, and no other role gets in."""
import re

import pytest
from conftest import ahead
from flow import Flow
from test_delivery import stock_po, won, work_order
from test_trade import s  # noqa: F401 - a fixture

from apex import access, menu

WHO = {"Owner": "owner", "Admin": "admin2", "Sales": "sales", "Design Engineer": "designer", "Project Manager": "manager", "Site Engineer": "site", "Accountant": "accounts"}


@pytest.fixture
def f(s):
    return Flow(s)


def crawl(f, who, start, most=260):
    """Follows every link of Apex's own pages from the given ones."""
    seen, todo, bad = set(), list(start), []
    while todo and len(seen) < most:
        u = todo.pop(0).split("#")[0]
        k = re.sub(r"\d+", "N", u)
        if not u or u in seen or sum(1 for x in seen if re.sub(r"\d+", "N", x) == k) >= 2:
            continue
        seen.add(u)
        r = f.client(who).get(u)
        if r.status_code not in (200, 302):
            bad.append((who, u, r.status_code, f.sql("SELECT detail FROM errors ORDER BY id DESC LIMIT 1")[0][0].strip().splitlines()[-1] if r.status_code >= 500 else ""))
        if "text/html" in r.content_type and r.status_code == 200:
            todo += [x.replace("&amp;", "&") for x in re.findall(r'href="(/[^"]*)"', r.text) if not x.startswith(("/app", "/static", "/trade", "/files", "/sign", "/help", "/search")) and "as=xlsx" not in x]
    assert not bad, "\n".join(map(str, bad))
    return seen


def test_every_page_of_every_role(f, s):
    _o, _b, so, pid = won(f, s)
    stock_po(f, s)
    w = work_order(f, s, so, pid)
    s.got(w, 50, ahead(-3), "")
    s.vendor_bill(w, "RI/1", ahead(-2), 5000, 900)
    f.opp(title="Another job")
    f.post("site", "/requests/new", kind="Material", purpose="Stock", needed=ahead(5), line=["it"], descr=["Connectors"], make=[""], qty=["50"], unit=["nos."])
    for role, who in WHO.items():
        u = f.sql("SELECT role FROM users WHERE username = ?", who)[0][0]
        assert u == role
        mine = menu.own({"role": role})
        seen = crawl(f, who, mine)
        assert set(mine) <= seen | {m for m in mine if "?" in m}, role
        for _k, _n, subs in menu.MODULES:
            for _s, pages in subs:
                for p in pages:
                    if not p[1].startswith("page:") and role not in access.RIGHTS[p[2]]:
                        f.get(who, p[1], 403)


def test_daily_pages_are_on_the_menu():
    every = {p[1] for _k, _n, subs in menu.MODULES for _s, pages in subs for p in pages}
    for role, pages in menu.DAILY.items():
        assert set(pages) <= every, (role, set(pages) - every)
        assert len(pages) == len(set(pages)), role
    assert ahead(1)
