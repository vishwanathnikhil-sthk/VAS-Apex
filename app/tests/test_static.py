"""Layer 1: what can be checked without running anything (Release Gate 5: X7, plus P1 to P3 and E4)."""
import re
import shutil
import subprocess

import pytest
from conftest import ROOT

import apex
from apex import db

STATIC, PAGES = ROOT / "apex" / "static", ROOT / "apex" / "templates"
TOKENS = (STATIC / "tokens.css").read_text(encoding="utf-8")
APP = re.sub(r"/\*.*?\*/", "", (STATIC / "app.css").read_text(encoding="utf-8"), flags=re.S)
PAINT = {x.upper() for x in re.findall(r"#[0-9A-Fa-f]{6}\b", TOKENS)}


def test_no_colour_size_or_corner_outside_the_tokens():
    assert not re.findall(r"#[0-9A-Fa-f]{3,8}\b|rgba?\(|hsla?\(", APP)
    for prop, v in re.findall(r"[;{]\s*(font|font-size|border-radius|font-family)\s*:\s*([^;}]+)", APP):
        rest = re.sub(r"var\(--[\w-]+\)|clip-path.*", "", v)
        assert not re.search(r"\d(px|rem|em|pt|%)", rest), (prop, v)
    used = set(re.findall(r"var\((--[\w-]+)\)", APP))
    made = set(re.findall(r"(--[\w-]+)\s*:", TOKENS))
    assert used <= made, used - made
    assert not made - used, f"tokens nobody uses: {made - used}"


def test_print_uses_the_same_colours():
    for f in (ROOT / "apex" / "printing.py",):
        assert {x.upper() for x in re.findall(r"#[0-9A-Fa-f]{6}\b", f.read_text(encoding="utf-8"))} <= PAINT, f.name


def _lum(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


@pytest.mark.parametrize(("a", "b", "least"), [("text", "panel", 7), ("text", "page", 7), ("text", "pick", 7), ("quiet", "panel", 4.5), ("quiet", "page", 4.5), ("quiet", "pick", 4.5), ("on-ink", "ink", 7), ("on-ink", "ink-2", 7), ("on-ink", "shut", 4.5),
                                               ("ember-light", "ink", 4.5), ("late", "late-soft", 4.5), ("late", "pick", 4.5), ("late", "panel", 4.5), ("on-ink", "act", 4.5), ("on-ink", "act-deep", 4.5), ("ember-deep", "panel", 4.5), ("ember-deep", "pick", 4.5), ("due", "due-soft", 4.5), ("done", "done-soft", 4.5),
                                               ("text", "late-soft", 4.5), ("text", "due-soft", 4.5), ("text", "done-soft", 4.5), ("field", "panel", 3), ("field", "page", 3), ("ember", "panel", 3), ("ember", "ink", 3), ("in", "panel", 3), ("it", "panel", 3), ("re", "panel", 3), ("co", "panel", 3)])
@pytest.mark.parametrize("screen", ["light", "dark"])
def test_contrast(a, b, least, screen):
    light, dark = (dict(re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})", x)) for x in TOKENS.split(".dark {"))
    v = light | (dark if screen == "dark" else {})
    x, y = sorted((_lum(v[a]), _lum(v[b])), reverse=True)
    assert (x + .05) / (y + .05) >= least


def test_dark_is_for_sign_in_and_the_dashboard_only():
    for f in [*PAGES.glob("*.html"), *(ROOT / "apexwin" / "templates").glob("*.html")]:
        t = f.read_text(encoding="utf-8")
        assert f.name in ("base.html", "_m.html") or not re.search(r'class="[^"]*\bdark\b', t), f.name
    assert [ln for f in (ROOT / "apex").glob("*.py") for ln in f.read_text(encoding="utf-8").splitlines() if "dark=True" in ln and "home.html" not in ln] == []


@pytest.mark.parametrize("page", sorted([*PAGES.glob("*.html"), *(ROOT / "apexwin" / "templates").glob("*.html")]), ids=lambda p: p.name)
def test_templates_hold_no_style_or_script(page):
    t = page.read_text(encoding="utf-8")
    assert not re.search(r"\sstyle=|\son\w+=\"|<style|javascript:", t)
    for s in re.findall(r"<script[^>]*>", t):
        assert "src=" in s or 'type="application/json"' in s, s
    assert "http://" not in t and "https://" not in t, "nothing is fetched from the internet"
    for form in re.findall(r"<form[^>]*method=\"post\"[^>]*>(.{0,60})", t, flags=re.S):
        assert "token()" in form or page.name in ("sign_in.html", "setup.html", "first.html", "join.html", "restore.html", "shared.html", "take.html"), form


def test_no_code_left_over():
    for f in [*(ROOT / "apex").rglob("*.py"), *(ROOT / "apexwin").rglob("*.py"), *STATIC.glob("*.js")]:
        t = f.read_text(encoding="utf-8")
        assert not re.search(r"\b(TODO|FIXME|XXX|HACK)\b|console\.log|innerHTML|\beval\(", t), f.name
        assert len(t.splitlines()) <= 900, f"{f.name} is too long to follow"


def test_no_secret_in_the_code():
    for f in ROOT.rglob("*"):
        if f.is_file() and f.suffix in (".py", ".js", ".html", ".md", ".txt", ".toml", ".bat") and "tests" not in f.parts and ".git" not in f.parts and "site-packages" not in f.parts and "dist" not in f.parts:
            t = f.read_text(encoding="utf-8")
            assert not re.search(r"(api[_-]?key|secret|password)\s*=\s*[\"'][^\"'{}]{8,}[\"']", t, re.I), f


def test_ruff():
    assert subprocess.run([shutil.which("ruff"), "check", str(ROOT)], capture_output=True).returncode == 0


def test_version_is_written_once_and_in_the_release_notes():
    assert re.fullmatch(r"\d+\.\d+\.\d+", apex.__version__)
    assert f"## {apex.__version__}" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_dates_and_money_are_shown_one_way(w):
    from apex import sales
    from apex.web import rupees
    assert sales.show_date("2026-12-04") == "04-Dec-2026"
    assert rupees(12345678900) == "₹12,34,56,789" and rupees(150) == "₹1.50" and rupees(None) == ""


def test_every_table_in_the_data_layout_document(w):
    doc = (ROOT / "docs" / "DATA-LAYOUT.md").read_text(encoding="utf-8")
    for t in w.con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"):
        assert f"`{t[0]}`" in doc, t[0]
        for c in w.con.execute(f"PRAGMA table_info({t[0]})"):
            assert f"`{c[1]}`" in doc, (t[0], c[1])
    assert db.MIGRATIONS
