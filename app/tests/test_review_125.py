# ruff: noqa: F811 - s and full are fixtures of other files
"""What was made faster in 1.2.5 gives the same results as before."""
from decimal import Decimal

import pytest
from test_trade import call, full, s, sign_in  # noqa: F401 - fixtures

from apex import __version__, desk
from apex.rules import calc


# ------------------------------------------------------------------ program files are kept, records never
def test_program_files_are_kept_by_the_browser_and_records_are_not(s):
    c = s.app.test_client()
    sign_in(c, "owner")
    r = c.get(f"/app/app.js?v={__version__}")
    assert r.status_code == 200 and "max-age=86400" in r.headers["Cache-Control"] and "no-store" not in r.headers["Cache-Control"]
    assert "X-Apex-Keep" not in r.headers and "default-src 'self'" in r.headers["Content-Security-Policy"] and r.headers["X-Content-Type-Options"] == "nosniff"
    assert "max-age=86400" not in c.get("/app/app.js").headers["Cache-Control"], "without a version it is asked for again"
    for url in ("/", "/app/", "/projects", "/cash", "/app/nothing.js?v=1"):
        assert c.get(url).headers["Cache-Control"] == "no-store", url
    assert c.post("/api/list_orders", json=[], headers={"X-CSRF": c.apex}).headers["Cache-Control"] == "no-store"


def test_every_program_file_of_the_page_names_its_version(s):
    import re
    c = s.app.test_client()
    sign_in(c, "owner")
    files = re.findall(r'(?:src|href)="([\w.-]+\.(?:js|css)[^"]*)"', c.get("/app/").text)
    assert len(files) > 30 and all(f.endswith(f"?v={__version__}") for f in files), files


# ------------------------------------------------------------------ numbers read from text
@pytest.mark.parametrize("v, want", [("1,20,000.50", "120000.50"), (" 18% ", "18"), ("Rs. 500", "500"), ("(100)", "-100"), ("(-100)", "-100"), ("0", "0"), ("1", "1"), (1, "1"), (1.5, "1.5"),
                                     ("", None), ("-", None), ("N/A", None), ("abc", None), ("NaN", None), ("Infinity", None), ("1" * 41, None), (True, None), (None, None)])
def test_a_number_is_read_the_same_every_time(v, want):
    want = None if want is None else Decimal(want)
    for default in (None, Decimal(7), Decimal(-1), None):                    # what is given for "no number" is not remembered from the call before
        for _ in range(2):
            got = calc.to_dec(v, default)
            assert got == (default if want is None else want) and type(got) is type(default if want is None else want)


def test_few_numbers_are_remembered_and_no_long_text():
    n = calc._from_text.cache_info()
    assert n.maxsize == 8192
    calc.to_dec("a long description of a line in a quotation, " * 9)
    assert calc._from_text.cache_info().currsize == n.currsize


# ------------------------------------------------------------------ the home page
OLD_VENDORS = "SELECT COUNT(*) FROM vendors v WHERE v.active = 1 AND v.tax_at = '' AND EXISTS (SELECT 1 FROM vbills b WHERE b.vendor_id = v.id AND b.status = 'Posted')"


def test_the_vendors_to_verify_are_the_same(full):
    n = full.con.execute(OLD_VENDORS).fetchone()[0]
    said = [x["title"] for x in desk.needs(full.con, full.who("accounts")) if x["title"].startswith("Verify the tax details")]
    assert n and said == [f"Verify the tax details of {n} vendor{'s' if n > 1 else ''}"]
