"""Layer 2c: the real pages in a real browser, against the real server (Release Gate 3, 4 and 8)."""
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import openpyxl
import pytest
import old_practice as practice
from conftest import PORTS, ROOT

pw = pytest.importorskip("playwright.sync_api")

CHROME = os.environ.get("APEX_CHROME") or next(iter(sorted(Path("/opt/pw-browsers").glob("chromium-*/chrome-linux64/chrome"))), None)
PORT = 8971 + PORTS
BASE = f"http://127.0.0.1:{PORT}"
PAGES = ["/", "/enquiries", "/enquiries/1", "/enquiries/new", "/quotes?status=All", "/quotes/1", "/quotes/2", "/quotes/3", "/quotes/4", "/quotes/new", "/customers", "/customers/1", "/items", "/items/1", "/projects", "/projects/1",
         "/users", "/users/3", "/users/new", "/pcs", "/settings", "/system", "/help", "/search?q=network", "/password", "/workspace", "/timeline", "/projects?status=All", "/projects/1/plan", "/projects/1/plan?view=board", "/projects/1/plan?view=gantt", "/projects/1/progress", "/projects/1/material", "/projects/2/material", "/projects/1/site", "/projects/1/extra", "/projects/1/money",
         "/projects/1/order", "/projects/1/tasks/new", "/projects/1/extra/new", "/projects/1/bill", "/tasks/4", "/extra/1", "/orders", "/orders/1", "/orders/2", "/orders/3", "/orders/new", "/orders/new?kind=Work", "/vendors", "/vendors/1", "/vendor-bills", "/vendor-bills/1", "/vendor-bills/new", "/vendor-bills/new?po_id=1", "/invoices", "/invoices/1",
         "/receipts", "/receipts/new", "/receipts/new?party_id=4", "/payments", "/payments/new?party_id=1", "/payments/new?office=yes", "/receipts/new?office=yes", "/money/1", "/money/2", "/cash", "/accounts", "/accounts/sheet", "/accounts/trial", "/accounts/ledger/2402", "/accounts/entries", "/accounts/entries/3", "/accounts/journal", "/accounts/journal?opening=yes", "/accounts/gst", "/accounts/ages",
         "/accounts/bank", "/accounts/close", "/accounts/chart", "/accounts/vendors"]


class Server:
    def __init__(self, data):
        self.data, self.p = data, None

    def start(self):
        self.p = subprocess.Popen([sys.executable, str(ROOT / "tests" / "old_server.py"), str(self.data), str(PORT)], stdout=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urllib.request.urlopen(BASE + "/health", timeout=1).close()
                return self
            except OSError:
                time.sleep(.1)
        raise AssertionError("Apex did not start")

    def stop(self):
        self.p.terminate()
        self.p.wait(10)


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    d = tmp_path_factory.mktemp("screens")
    practice.build(d)
    s = Server(d).start()
    yield s
    s.stop()


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=str(CHROME) if CHROME else None)
        yield b
        b.close()


def enter(browser, who="owner", **kw):
    c = browser.new_context(**{"viewport": {"width": 1366, "height": 768}, **kw})
    g = c.new_page()
    g.faults = []
    g.on("console", lambda m: m.type == "error" and g.faults.append(m.text))
    g.on("pageerror", lambda e: g.faults.append(str(e)))
    g.goto(BASE + "/sign-in")
    g.fill("[name=username]", who)
    g.fill("[name=password]", practice.WORDS)
    g.keyboard.press("Enter")
    g.wait_for_url(BASE + "/")
    return g


# the smallest supported screen, the usual ones, 200% scaling of a 1366 screen, and a phone for looking things up
@pytest.mark.parametrize(("wide", "high"), [(1280, 720), (1366, 768), (1920, 1080), (2560, 1440), (683, 384), (390, 844)])
def test_every_screen_fits(server, browser, wide, high):
    g = enter(browser, viewport={"width": wide, "height": high})
    bad = []
    for u in PAGES:
        g.goto(BASE + u)
        g.wait_for_load_state("networkidle")
        over = g.evaluate("document.documentElement.scrollWidth - innerWidth")
        cut = g.evaluate("""() => [...document.querySelectorAll('.btn, .pill, h1, h2, .menu a, .chips a, td.num, dd')].filter(e => e.offsetParent && e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).display !== 'inline').map(e => e.textContent.trim().slice(0, 40))""")
        narrow = g.evaluate("[...document.querySelectorAll('.lines textarea')].filter(e => e.clientWidth < 150).length + [...document.querySelectorAll('.lines input')].filter(e => e.scrollWidth > e.clientWidth + 1).length")
        if over > 0 or cut or narrow:
            bad.append((u, over, cut, narrow))
    assert not bad and not g.faults, (bad, g.faults)
    g.context.close()


def test_names_labels_and_headings(server, browser):
    g = enter(browser)
    for u in PAGES:
        g.goto(BASE + u)
        g.wait_for_load_state("networkidle")
        r = g.evaluate("""() => { const named = e => (e.getAttribute('aria-label') || '').trim() || [...(e.labels || [])].some(l => l.textContent.trim()) || (['BUTTON', 'A'].includes(e.tagName) && (e.textContent.trim() || (e.querySelector('img') || {}).alt));
          const ids = [...document.querySelectorAll('[id]')].map(e => e.id);
          return { h1: document.querySelectorAll('h1').length, bare: [...document.querySelectorAll('a, button, input:not([type=hidden]), select, textarea')].filter(e => !named(e)).map(e => e.outerHTML.slice(0, 90)),
                   twice: ids.filter((x, i) => ids.indexOf(x) !== i), title: document.title, main: [...document.querySelectorAll('.top .btn.main')].filter(e => e.offsetParent).length }; }""")
        assert r["h1"] == 1 and not r["bare"] and not r["twice"] and r["title"] and r["main"] <= 1, (u, r)
    g.context.close()


def test_small_targets(server, browser):
    g = enter(browser)
    for u in PAGES:
        g.goto(BASE + u)
        small = g.evaluate("[...document.querySelectorAll('button:not(.link), .btn, .chips a, .menu a, .tabs a, input:not([type=hidden]), select')].filter(e => e.offsetParent).filter(e => { const r = e.getBoundingClientRect(); return (r.width < 24 || r.height < 24) && e.type !== 'checkbox'; }).map(e => e.outerHTML.slice(0, 80))")
        assert not small, (u, small)
    g.context.close()


def test_a_whole_quotation_without_the_mouse(server, browser):
    g = enter(browser, "sales")

    def tab_to(sel, most=90, key="Tab"):
        for _ in range(most):
            if g.evaluate("s => document.activeElement && document.activeElement.matches(s)", sel):
                assert g.evaluate("(() => { const s = getComputedStyle(document.activeElement); return s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2; })()"), "the focus can be seen: " + sel
                return
            g.keyboard.press(key)
        raise AssertionError("could not reach " + sel)
    g.keyboard.press("Control+k")
    assert g.evaluate("document.activeElement.id") == "find"
    g.goto(BASE + "/quotes/new")
    tab_to("[name=customer_id]")
    g.keyboard.press("ArrowDown")
    tab_to("[name=title]")
    g.keyboard.type("Keyboard only")
    tab_to("[name=line]")
    g.keyboard.press("ArrowDown")
    tab_to(".btn.main", key="Tab")
    g.keyboard.press("Enter")
    g.wait_for_selector("#builder")
    tab_to("#b-item")
    g.keyboard.press("Enter")
    g.keyboard.type("Glass partition")
    for v in ("12",):
        g.keyboard.press("Tab")
        g.keyboard.type(v)
    g.keyboard.press("Tab")
    g.keyboard.press("Tab")
    g.keyboard.type("1000")
    g.keyboard.press("Tab")
    g.keyboard.type("20")
    g.keyboard.press("Tab")
    pw.expect(g.locator("#totals")).to_contain_text("15,000.00")
    g.keyboard.press("Control+s")
    pw.expect(g.locator("#state")).to_have_text("Saved")
    g.reload()
    assert g.input_value("[data-k=rate]") == "1250" and g.input_value("textarea[data-k=descr]") == "Glass partition"
    tab_to("#submit-form .main")
    g.keyboard.press("Enter")
    g.wait_for_selector(".note.ok")
    assert "Approved" in g.inner_text(".top")
    tab_to("[data-open=d-send]")
    g.keyboard.press("Enter")
    assert g.evaluate("document.querySelector('#d-send').open && document.querySelector('#d-send').contains(document.activeElement)")
    g.keyboard.press("Escape")
    assert not g.evaluate("document.querySelector('#d-send').open")
    assert not g.faults
    g.context.close()


def fresh(g):
    g.goto(BASE + "/quotes/new")
    g.select_option("[name=customer_id]", index=1)
    g.fill("[name=title]", "Screen test")
    g.select_option("[name=line]", "in")
    g.click("main .btn.main")
    g.wait_for_selector("#builder")
    return g.url


def saved(g):
    g.click("#save")
    pw.expect(g.locator("#state")).to_have_text("Saved")


def test_price_list_build_up_and_undo(server, browser):
    g = enter(browser, "sales")
    fresh(g)
    g.click("#b-find")
    g.fill("#find-q", "ceiling")
    g.click("#found button:has-text('ceiling')")
    g.keyboard.type("10")
    pw.expect(g.locator("#totals")).to_contain_text("12,002.60")
    g.click("#add-part")
    g.keyboard.type("Lift")
    g.fill("#parts .part:last-child .num", "63.80")
    assert g.input_value("[data-k=cost]") == "1002.55", "material carries 4% wastage"
    g.select_option("#parts .part:last-child select", "Transport")
    assert g.input_value("[data-k=cost]") == "1000.00", "other costs do not"
    g.select_option("#s-gst", "5")
    pw.expect(g.locator("#totals")).to_contain_text("CGST @ 2.5%")
    g.click("tbody tr:nth-child(2) .icon-btn")
    assert g.locator("textarea[data-k=descr]").count() == 0
    g.click("#say .link")
    assert g.locator("textarea[data-k=descr]").count() == 1
    saved(g)
    assert not g.faults
    g.context.close()


def test_two_people_on_one_quotation(server, browser):
    a, b = enter(browser, "sales"), enter(browser, "admin")
    url = fresh(a)
    a.click("#b-item")
    a.keyboard.type("First words")
    saved(a)
    b.goto(url)
    a.fill("textarea[data-k=descr]", "Words by A")
    saved(a)
    b.fill("textarea[data-k=descr]", "Words by B")
    b.click("#save")
    b.wait_for_selector("#say .note.bad")
    assert "Not saved" in b.inner_text("#state") and b.input_value("textarea[data-k=descr]") == "Words by B"
    b.click("#say .link")
    b.wait_for_load_state("networkidle")
    assert b.input_value("textarea[data-k=descr]") == "Words by A"
    a.context.close()
    b.context.close()


def test_the_server_goes_away_and_comes_back(server, browser):
    g = enter(browser, "sales")
    url = fresh(g)
    g.click("#b-item")
    g.keyboard.type("Before")
    saved(g)
    server.stop()
    g.fill("textarea[data-k=descr]", "Typed while it was down")
    g.click("#save")
    g.wait_for_selector("#say .note.bad")
    assert "retained on this PC" in g.inner_text("#say")
    server.start()
    g.on("dialog", lambda d: d.accept())
    g.goto(url)
    g.click("text=Restore it")
    assert g.input_value("textarea[data-k=descr]") == "Typed while it was down"
    saved(g)
    g.reload()
    assert g.input_value("textarea[data-k=descr]") == "Typed while it was down" and "Restore it" not in g.inner_text("main")
    g.context.close()


def test_the_server_freezes_in_mid_save(server, browser):
    """An office PC that sleeps does not refuse a connection. It just never answers."""
    import signal
    g = enter(browser, "sales")
    url = fresh(g)
    g.click("#b-item")
    g.keyboard.type("Before")
    saved(g)
    server.p.send_signal(signal.SIGSTOP)
    try:
        g.fill("textarea[data-k=descr]", "Typed while it slept")
        g.click("#save")
        g.wait_for_selector("#say .note.bad", timeout=25000)
        assert "retained on this PC" in g.inner_text("#say")
    finally:
        server.p.send_signal(signal.SIGCONT)
    g.on("dialog", lambda d: d.accept())
    g.goto(url)
    if g.query_selector("text=Restore it"):                      # the save may have gone through once it woke
        g.click("text=Restore it")
    assert g.input_value("textarea[data-k=descr]") == "Typed while it slept"
    g.context.close()


def test_read_an_excel_boq(server, browser, tmp_path):
    wb = openpyxl.Workbook()
    s = wb.active
    for r in (["S.No", "Description", "Qty", "Unit", "Rate"], [1, "Gypsum partition, 75 mm, both sides boarded", 30, "sqm", 1500], [2, "Toughened glass door", 2, "Nos", 18500]):
        s.append(r)
    wb.save(tmp_path / "boq.xlsx")
    g = enter(browser, "sales")
    fresh(g)
    g.click("[data-open=d-import]")
    g.set_input_files("#import-form [type=file]", str(tmp_path / "boq.xlsx"))
    g.select_option("#import-form [name=line]", "in")
    g.click("#import-form .main")
    g.wait_for_selector("#say .note.ok")
    assert "2 items read, 1 found" in g.inner_text("#say")
    assert g.locator("textarea[data-k=descr]").count() == 2 and g.input_value("textarea[data-k=descr] >> nth=1") == "Toughened glass door"
    saved(g)
    assert not g.faults
    g.context.close()


def test_double_press_makes_one_record(server, browser):
    g = enter(browser, "sales")
    g.goto(BASE + "/customers/new")
    g.fill("[name=name]", "Pressed Twice")
    g.select_option("[name=state_code]", "36")
    g.dblclick(".btn.main")
    g.wait_for_load_state("networkidle")
    g.goto(BASE + "/customers?q=Pressed")
    assert g.locator("tbody tr").count() == 1
    g.context.close()


def test_high_contrast_and_no_motion(server, browser):
    g = enter(browser, forced_colors="active", reduced_motion="reduce")
    for u in ("/", "/quotes/1", "/quotes/2"):
        g.goto(BASE + u)
        assert g.evaluate("[...document.querySelectorAll('.btn')].filter(e => e.offsetParent).every(e => parseFloat(getComputedStyle(e).borderTopWidth) >= 1)")
        assert g.evaluate("getComputedStyle(document.querySelector('.btn')).transitionDuration") == "0s"
    g.context.close()


def test_eight_people_at_once(server):
    """Eight people save different quotations at the same time. Every save lands, and every number is different."""
    code = (ROOT / "tests" / "conftest.py")
    assert code.exists()
    from concurrent.futures import ThreadPoolExecutor

    from apex import db, sales
    path = server.data / "apex.db"

    def one(n):
        con = db.connect(path)
        try:
            who = con.execute("SELECT * FROM users WHERE username = 'sales'").fetchone()
            out = []
            for i in range(10):
                q = sales.new_quote(con, who, {"customer_id": 1, "title": f"Together {n}-{i}", "line": "in"})
                r = con.execute("SELECT * FROM quotes WHERE id = ?", (q,)).fetchone()
                sales.save_quote(con, who, q, {"rev": r["rev"], "title": r["title"], "dated": r["dated"], "valid_until": r["valid_until"], "lines": [{"kind": "section", "line": "in", "descr": "S"}]})
                out.append(r["number"])
            return out
        finally:
            con.close()
    with ThreadPoolExecutor(8) as ex:
        nums = [x for r in ex.map(one, range(8)) for x in r]
    assert len(set(nums)) == 80


# ---------------- the sidebar, the dark screens, and the pages of the program itself
def test_sidebar_modules_and_sub_modules(server, browser):
    g = enter(browser)
    seen = lambda: g.evaluate("[...document.querySelectorAll('.menu a, .menu button')].filter(e => e.offsetParent).map(e => e.innerText.trim())")  # noqa: E731
    assert seen() == ["Dashboard", "Sales", "Projects", "Purchase", "Billing", "Accounts", "Office"]
    g.click(".mod:has-text('Accounts')")
    assert "Profit And Loss" in seen() and "Day Book" not in seen()
    g.click(".sub:has-text('Books')")
    assert "Day Book" in seen() and "Profit And Loss" not in seen(), "one sub-module open at a time"
    g.click(".mod:has-text('Sales')")
    assert "Quotations" in seen() and "Books Of Accounts" not in seen(), "one module open at a time"
    g.focus(".mod:has-text('Office')")
    g.keyboard.press("ArrowRight")
    for k in ("ArrowRight", "ArrowDown", "ArrowDown"):
        g.keyboard.press(k)
    assert g.evaluate("document.activeElement.innerText.trim()") == "PCs"
    g.keyboard.press("ArrowLeft")
    assert "People And PCs" in g.evaluate("document.activeElement.innerText")
    g.keyboard.press("ArrowLeft")
    assert "PCs" not in seen()
    g.goto(BASE + "/accounts/ledger/2402")
    assert g.inner_text(".mod.here") == "Accounts" and g.inner_text(".pages [aria-current]") == "Trial Balance" and "Financial Statements" in g.inner_text(".crumb")
    g.set_viewport_size({"width": 900, "height": 700})
    pw.expect(g.locator(".side-bar")).not_to_be_visible()
    g.click("#menu-open")
    pw.expect(g.locator(".side-bar")).to_be_in_viewport()
    assert g.evaluate("!!document.activeElement.closest('.menu')"), "the keyboard follows into the sidebar"
    g.keyboard.press("Escape")
    assert g.evaluate("document.activeElement.id") == "menu-open"
    assert not g.faults
    g.context.close()


def test_dark_only_where_it_was_asked_for(server, browser):
    """Sign-in and the dashboard are dark. Every other page is light, and only the chosen module is dark on it."""
    dark = lambda g, sel: g.evaluate("s => { const c = getComputedStyle(document.querySelector(s)).backgroundColor.match(/[0-9.]+/g).map(Number); return c[3] !== 0 && c[0] + c[1] + c[2] < 200; }", sel)  # noqa: E731
    g = browser.new_context().new_page()
    g.goto(BASE + "/sign-in")
    assert dark(g, "body")
    g.context.close()
    g = enter(browser)
    assert dark(g, "main") and not dark(g, ".side-bar")
    for u in PAGES[1:]:
        g.goto(BASE + u)
        assert not dark(g, "body") and not dark(g, ".bar") and not dark(g, ".side-bar") and not g.query_selector(".dark"), u
        if g.query_selector(".mod.here"):
            assert dark(g, ".mod.here"), u
    g.context.close()


def test_a_pdf_and_the_way_back(server, browser):
    g = enter(browser)
    g.goto(BASE + "/quotes/1")
    g.click("#pdf")
    g.wait_for_selector("iframe.paper")
    assert g.query_selector(".side-bar") and g.inner_text("h1").endswith(".pdf")
    with g.expect_download() as d:
        g.click("text=Save A Copy")
    assert Path(d.value.path()).read_bytes().startswith(b"%PDF")
    g.click("main [data-back]")
    g.wait_for_url(BASE + "/quotes/1")
    g.context.close()


@pytest.mark.parametrize(("wide", "high"), [(1024, 640), (1366, 768)])
def test_the_programs_own_pages(browser, wide, high):
    from apexwin.start import StartPages
    s = StartPages(lambda c: None, lambda f, papers: "", find_port=9)
    s.own_bar = True
    g = browser.new_context(viewport={"width": wide, "height": high}).new_page()
    faults = []
    g.on("pageerror", lambda e: faults.append(str(e)))
    for page in ("", "join", "restore", "wait", "lost"):
        g.goto(s.url(page))
        assert g.locator("h1").count() == 1 and g.locator(".win button").count() == 3
        assert g.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, page
        assert g.locator(".btn.main").count() <= 1
        assert not g.evaluate("[...document.querySelectorAll('input:not([type=hidden]), select')].filter(e => !e.labels.length).length"), page
    assert not faults
    g.context.close()


def test_typing_survives_the_main_pc_going_away(server, browser):
    """On another PC: a quotation is typed, the main PC goes off, the page says so, the PC comes back, and the typing is still there."""
    import contextlib
    import socket

    from apex import db, link
    from apexwin.start import StartPages
    path = server.data / "apex.db"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
        u.bind(("127.0.0.1", 0))
        find = u.getsockname()[1]
    host = link.Host(path, PORT, "MAIN-PC", "x", 0, find, "127.0.0.1")
    with contextlib.closing(db.connect(path)) as c:
        code = link.new_code(c, c.execute("SELECT * FROM users WHERE role = 'Owner'").fetchone())
    main = link.join("127.0.0.1", code, "PC-2", host.port)
    pages = StartPages(lambda c: None, lambda f, papers: "", find_port=find)
    guest = link.Guest(main, 0, pages.cannot, find_port=find, to=("127.0.0.1",))
    at = f"http://127.0.0.1:{guest.page_port}"
    g = browser.new_context(viewport={"width": 1366, "height": 768}).new_page()
    g.goto(at + "/sign-in")
    g.fill("[name=username]", "sales")
    g.fill("[name=password]", practice.WORDS)
    g.keyboard.press("Enter")
    g.wait_for_url(at + "/")
    g.goto(at + "/quotes/new")
    g.select_option("[name=customer_id]", index=1)
    g.fill("[name=title]", "Over the link")
    g.select_option("[name=line]", "in")
    g.click("main .btn.main")
    g.wait_for_selector("#builder")
    url = g.url
    g.click("#b-item")
    g.keyboard.type("Before")
    saved(g)
    host.close()
    g.fill("textarea[data-k=descr]", "Typed while it was away")
    g.click("#save")
    g.wait_for_selector("#say .note.bad")
    assert "cannot be reached" in g.inner_text("#say") and "retained on this PC" in g.inner_text("#say")
    g.on("dialog", lambda d: d.accept())
    g.goto(url)
    assert "Awaiting the main PC" in g.inner_text("h1")
    assert g.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(25, 25, 25)", "the look comes from this PC"
    host = link.Host(path, PORT, "MAIN-PC", "x", 0, find, "127.0.0.1")
    g.click("text=Try Again")
    g.click("text=Restore it")
    assert g.input_value("textarea[data-k=descr]") == "Typed while it was away"
    saved(g)
    g.context.close()
    guest.close()
    host.close()
