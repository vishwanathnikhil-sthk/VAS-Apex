"""The whole window in a real browser: the sidebar, the documents, Projects and Accounts in their frame, over the real server."""
import json
import os
import re
from datetime import date
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from conftest import PORTS, ROOT

pw = pytest.importorskip("playwright.sync_api")
from apex import db, practice  # noqa: E402

CHROME = os.environ.get("APEX_CHROME") or next(iter(sorted(Path("/opt/pw-browsers").glob("chromium-*/chrome-linux64/chrome"))), None)
PORT = 8973 + PORTS
BASE = f"http://127.0.0.1:{PORT}"


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    d = tmp_path_factory.mktemp("window")
    practice.build(d)
    con = db.connect(d / "apex.db")                                           # the check of a new vendor has its own tests (test_delivery)
    db.put_setting(con, con.execute("SELECT * FROM users LIMIT 1").fetchone(), "process", {**db.get_setting(con, "process"), "steps_off": ["vendor_check"]})
    con.close()
    p = subprocess.Popen([sys.executable, str(ROOT / "run.py"), "--port", str(PORT)], env={**os.environ, "APEX_DATA": str(d)}, stdout=subprocess.DEVNULL)
    for _ in range(100):
        try:
            urllib.request.urlopen(BASE + "/health", timeout=1).close()
            break
        except OSError:
            time.sleep(.1)
    yield d
    p.terminate()
    p.wait(10)


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=str(CHROME) if CHROME else None)
        yield b
        b.close()


def enter(browser, who="owner", wide=1366, high=768):
    g = browser.new_context(viewport={"width": wide, "height": high}).new_page()
    g.faults = []
    g.on("console", lambda m: m.type == "error" and g.faults.append(m.text))
    g.on("pageerror", lambda e: g.faults.append((e.stack or str(e))[:500]))
    g.on("response", lambda r: r.status >= 400 and g.faults.append(f"{r.status} {r.url}"))

    def said_no(r):
        if "/api/" in r.url and r.status == 200:
            j = json.loads(r.text())
            if not j["ok"]:
                g.faults.append(f"{r.url}: {j['error']}")
    g.on("requestfinished", lambda q: said_no(q.response()))
    g.goto(BASE + "/sign-in")
    g.fill("[name=username]", who)
    g.fill("[name=password]", practice.WORDS)
    g.keyboard.press("Enter")
    g.wait_for_url("**/app/")
    g.wait_for_selector("#v5home .v5hello h1")
    g.wait_for_timeout(500)
    g.evaluate("tourEnd()")
    return g


def pages(g):
    return g.evaluate("v5Tree().flatMap(x => x.groups.flatMap(y => y.pages))")


def show(g, tab):
    g.evaluate("t => { goPage(t); }", tab)
    if tab.startswith("apex:"):
        g.wait_for_function("p => { const d = document.querySelector('#apexFrame').contentDocument, l = d && d.location; return l && l.pathname === p && d.readyState === 'complete' && d.querySelector('h1'); }", arg=tab[5:].split('?')[0])
    g.wait_for_timeout(250)


@pytest.mark.parametrize(("who", "least"), [("owner", 60), ("admin", 60), ("sales", 20), ("manager", 25), ("site", 3), ("accounts", 40)])
def test_every_page_of_every_role(server, browser, who, least):
    g = enter(browser, who)
    if who != "site":                                             # the sidebar starts with the daily pages of the role (1.2.0)
        daily = pages(g)
        assert 10 <= len(daily) <= 45, (len(daily), daily)
        g.evaluate("goPage('masters:product')")                   # a page outside the daily ones, opened from search, still shows where it is
        g.wait_for_timeout(500)
        assert g.evaluate("(document.querySelector('#v5side [aria-current=page]') || {dataset: {}}).dataset.v5go") == "masters:product" or who == "site"
        g.click("#v5All")
        assert set(daily) <= set(pages(g))
    tabs, bad = pages(g), []
    assert len(tabs) >= least and len(set(tabs)) == len(tabs), (len(tabs), tabs)
    for t in tabs:
        show(g, t)
        r = g.evaluate("""() => { const v = document.querySelector('.view.active'), f = document.querySelector('#apexFrame');
          const d = S.view === 'apex' ? f.contentDocument : document;
          return { over: document.documentElement.scrollWidth - innerWidth, inner: S.view === 'apex' ? d.documentElement.scrollWidth - f.clientWidth : 0, h1: [...document.querySelectorAll('h1'), ...(S.view === 'apex' ? d.querySelectorAll('h1') : [])].filter(e => e.offsetParent).length,
                   on: !!document.querySelector('#v5side [aria-current=page]'), blank: !v || v.innerText.trim().length + (S.view === 'apex' ? 99 : 0) < 5 }; }""")
        text = g.evaluate("(S.view === 'apex' ? document.querySelector('#apexFrame').contentDocument.body : document.querySelector('.view.active')).innerText")
        for w in re.findall(r"(?i)\b(?:tally|atlas|compass|uday|shared folder|your PIN)\b.{0,40}", text):
            bad.append((t, "words from Compass", w))
        if r["over"] > 0 or r["inner"] > 0 or r["h1"] != 1 or not r["on"] or r["blank"]:
            bad.append((t, r))
    assert not bad and not g.faults, (bad, g.faults)
    g.context.close()


def test_a_subcontractor_from_work_order_to_released_retention_by_hand(server, browser):
    g = enter(browser, "admin")
    so = g.evaluate("call('list_orders').then(d => d.rows.find(r => r.status === 'Open').id)")
    g.evaluate("id => { newWorkOrder(id); }", so)
    g.wait_for_selector("#poRetention:not(.hidden)")
    assert g.inner_text("#edKind") == "WORK ORDER" and g.input_value("#p_retention_pct") == "5"
    g.evaluate("() => { S.q.customer.name = 'Window Fitters'; S.q.customer.state_code = '36'; S.q.items = [{type: 'item', desc: 'Partition', unit: 'Sqm', qty: '10', rate: '100', gst_pct: '18', hsn: '995478'}]; bindFields(); }")
    pid = g.evaluate("saveVendor().then(d => d.id)")
    g.evaluate("id => call('set_vendor_status', 'vendor_po', id, 'Issued', {}).then(() => openVendor('po', id))", pid)
    g.click("[data-wo=measure]")
    g.fill("[data-gl='0'][data-k=qty]", "4")
    assert g.inner_text("#grRecord") == "Record measurement"
    g.click("#grRecord")                                          # it asks for the line of the sales order that the work belongs to (1.2.9)
    g.click("#dlg button:has-text('Cancel')")
    g.select_option("[data-gl='0'][data-k=for_line]", index=1)
    g.fill("[data-gl='0'][data-k=location]", "Grid A")
    g.click("#grRecord")
    g.wait_for_selector("#grChip >> text=Recorded")
    assert "ordered, 0 measured before" in g.inner_text("#grLines tbody")
    g.evaluate("id => { newVB(id); }", pid)
    g.wait_for_selector("#vbRetention:not(.hidden)")
    assert g.input_value("[data-vb=taxable]").startswith("400")
    g.fill("[data-vb=inv_no]", "WF/1")
    g.fill("[data-vb=inv_date]", date.today().isoformat())
    g.click("[data-vbb=book]")
    g.click("[data-ret=release]")
    g.click("#dlg button.primary")
    g.wait_for_selector("[data-ret=cancel]")
    assert g.evaluate("AP.vb._pay.balance") == "472.00" and not g.faults, g.faults
    g.context.close()


def test_print_options_and_an_inspection_request_by_hand(server, browser):
    g = enter(browser, "owner")
    dc = g.evaluate("""call('list_orders').then(async d => { const o = d.rows.find(r => r.status === 'Open'), c = await call('new_dc', o.id); c.eway_bill = '123456789012';
        const x = await call('save_dc', c); await call('set_dc_status', x.id, 'Issued', null); return x.id; })""")
    show(g, "mirs")
    g.click(f"[data-minew='{dc}']")
    g.fill("[data-mi=inspect_on]", date.today().isoformat())
    g.click("#miSave")
    g.wait_for_function("() => MI.d.id && !MI.dirty")
    g.click("#miMore")
    g.click("text=Print options… >> visible=true")
    g.uncheck("#dlgBody [data-ppk=documents]")
    g.click("#dlgFoot .btn.primary")
    g.wait_for_timeout(500)
    assert g.evaluate("call('get_mir', MI.d.id).then(d => d.parts)") == {"documents": False}
    g.evaluate("call('set_mir_status', MI.d.id, 'Issued', null).then(() => openMir(MI.d.id))")
    g.click("#miResult")
    g.click("#miAll")
    g.fill("#miBy", "Client engineer")
    g.click("#dlgFoot .btn.primary")
    g.wait_for_selector("#miChip >> text=Inspected")
    assert "Accepted" in g.inner_text("#miOverall") and not g.faults, g.faults
    show(g, "settings:defaults")
    g.check("[data-pps=proforma][data-ppk=advance_box]")
    g.click("#pp_save")
    g.wait_for_timeout(500)
    assert g.evaluate("call('init').then(d => d.app.print_parts.proforma.advance_box)") is True and not g.faults, g.faults
    g.context.close()


@pytest.mark.parametrize(("wide", "high"), [(1280, 720), (1920, 1080)])
def test_documents_and_pages_fit(server, browser, wide, high):
    g = enter(browser, "owner", wide, high)
    bad = []
    opens = ["list_quotes|quote", "list_orders|order", "list_vendor_docs:vendor_po|vendor_po", "list_bills:invoice|invoice", "list_bills:ra_bill|ra_bill", "list_bills:receipt|receipt", "list_vendor_bills|vendor_bill", "list_vendor_payments|vendor_payment"]
    for o in opens:
        fn, kind = o.split("|")
        fn, _, arg = fn.partition(":")
        g.evaluate("""async ([fn, arg, kind]) => { const r = await (arg ? call(fn, arg) : call(fn)), x = (r.rows || r)[0]; openAny(kind, x.id); }""", [fn, arg, kind])
        g.wait_for_timeout(700)
        over = g.evaluate("document.documentElement.scrollWidth - innerWidth")
        cut = g.evaluate("[...document.querySelectorAll('.view.active input.dfield')].filter(e => e.offsetParent && e.value && e.scrollWidth > e.clientWidth + 1).map(e => e.id || e.outerHTML.slice(0, 80))")
        if over > 0 or cut:
            bad.append((kind, over, cut))
    assert not bad and not g.faults, (bad, g.faults)
    g.context.close()


def test_dark_only_on_the_desk(server, browser):
    g = enter(browser)
    shade = "() => { const c = getComputedStyle(document.body.classList.contains('v5home-on') ? document.body : document.querySelector('main')).backgroundColor.match(/\\d+/g).map(Number); return c.length > 3 && c[3] === 0 ? 255 : c[0]; }"
    assert g.evaluate(shade) < 60
    assert not g.locator("#v5side").is_visible(), "the dashboard view fills the window"
    side = lambda: [int(x) for x in g.evaluate("getComputedStyle(document.querySelector('#v5side')).backgroundColor")[4:-1].split(",")[:3]]  # noqa: E731
    g.click(".axtolist")
    g.wait_for_timeout(300)
    assert g.evaluate(shade) > 230 and min(side()) > 240 and g.locator("#v5side").is_visible(), "the list view is light, with the sidebar"
    for t in ("register", "bills:invoice", "apex:/projects", "settings:company"):
        show(g, t)
        assert g.evaluate(shade) > 230 and min(side()) > 240, t
    g.context.close()


def test_a_whole_job_by_hand(server, browser):
    """Quotation, order, project, progress, running bill, payment, books: typed and pressed as a person would."""
    g = enter(browser, "admin")
    show(g, "register")
    g.click("#btnNew")
    g.wait_for_selector("#view-editor.active")
    g.fill("#c_name", "Window Test Hotels")
    g.fill("#c_address", "Road 5, Hyderabad")
    g.select_option("#c_state", "36")
    g.fill("#q_subject", "Lobby cameras")
    g.select_option("#q_sline", "it")
    row = "#itemsTable tbody tr:not(.sec)[data-i] "
    if not g.query_selector(row + "[data-k=qty]"):
        g.click("#itemsTable .ghostadd[data-add=item]")
    for k, v in (("desc", "Dome camera"), ("qty", "10"), ("rate", "9000")):
        g.locator(f"{row}[data-k={k}]").first.fill(v)
        g.keyboard.press("Tab")
    g.wait_for_timeout(500)
    g.click("#edSave")
    g.wait_for_function("() => S.q && S.q.quote_no && !S.dirty")
    q = g.evaluate("S.q.id")
    assert g.evaluate("S.q.sline") == "it"
    g.evaluate("async q => { await call('set_status', q, 'Sent', {}); const r = await call('order_from_quote', q); r.order.cust_po_no = 'WT/1'; r.order.items.forEach(x => { if (x.type !== 'section') x.hsn = '85258900'; }); const o = await call('save_order', r.order); window.__so = o.id; await openAny('order', o.id); }", q)
    g.wait_for_timeout(600)
    show(g, "apex:/projects")
    f = g.frame_locator("#apexFrame")
    f.get_by_role("link", name="Lobby cameras").click()
    f.locator("nav.tabs, .tabs").get_by_text("Progress").click()
    f.locator("input[name=qty]").first.fill("4")
    f.locator(".top .btn.main").click()
    f.locator(".note.ok").wait_for()
    f.locator(".tabs").get_by_text("Financials").click()
    f.locator(".top .btn.main").click()
    g.wait_for_selector("#view-raedit.active")
    assert g.evaluate("BL.ra.items.find(x => x.type !== 'section').qty") == "4", "the measured quantity came along"
    g.click("#raIssue")
    g.wait_for_selector("#tl_date")
    assert "tally" not in g.inner_text("body").lower()
    g.click("#dlg .btn.primary")
    g.wait_for_function("() => BL.ra && BL.ra.status === 'Issued'")
    no = g.evaluate("BL.ra.doc_no")
    g.evaluate("() => { document.querySelector('#raPay').click(); }")         # under More
    g.wait_for_selector("#view-rcedit.active")
    g.wait_for_timeout(400)
    g.fill("[data-rc=amount]", "20000")
    g.fill("[data-rc=ref]", "UTR777")
    g.wait_for_timeout(300)
    if g.query_selector("#rcAuto:not([disabled])"):
        g.click("#rcAuto")
    g.click("#rcSave")
    g.wait_for_function("() => BL.rc && BL.rc.doc_no && !BL.rcDirty")
    show(g, "apex:/accounts/entries")
    t = g.frame_locator("#apexFrame").locator("main").inner_text()
    assert no in t and "Window Test Hotels" in t
    assert not g.faults, g.faults
    g.context.close()


def test_a_finished_pdf_opens_over_the_page(server, browser):
    g = enter(browser, "accounts")
    g.evaluate("async () => { const r = await call('list_bills', 'invoice'); const x = r.rows.find(y => y.doc_no); await call('export_bill_pdf', 'invoice', x.id); }")
    g.wait_for_selector("#axPaper[open]")
    assert ".pdf" in g.inner_text("#axPaperH")
    g.click("#axShut")
    assert not g.query_selector("#axPaper[open]")
    g.context.close()


def test_leaving_a_half_typed_project_form_asks_first(server, browser):
    g = enter(browser, "manager")
    show(g, "apex:/projects")
    f = g.frame_locator("#apexFrame")
    f.get_by_role("link", name="Rooftop solar").click()
    f.locator(".tabs").get_by_text("Progress").click()
    f.locator("input[name=qty]").first.fill("3")
    g.evaluate("() => { goPage('register'); }")
    g.wait_for_selector("#dlg:not(.hidden)")
    assert "not saved" in g.inner_text("#dlg")
    g.keyboard.press("Escape")
    g.wait_for_timeout(300)
    assert g.evaluate("S.view") == "apex" and f.locator("input[name=qty]").first.input_value() == "3"
    g.context.close()


def test_back_from_a_project_to_its_documents(server, browser):
    g = enter(browser)
    show(g, "apex:/projects/2/money")
    f = g.frame_locator("#apexFrame")
    f.get_by_role("link", name="VA/PO/").first.click()
    g.wait_for_function("() => S.view === 'editor' && S.kind === 'po'")
    show(g, "apex:/projects/2/money")
    f.get_by_role("link", name="VA/26-27/0001").first.click() if f.get_by_role("link", name="VA/26-27/0001").count() else f.locator("section a[href^='/invoices/']").first.click()
    g.wait_for_function("() => (S.view === 'editor' && S.kind === 'inv') || S.view === 'raedit'")
    assert not g.faults, g.faults
    g.context.close()


def test_the_title_bar_belongs_to_the_program_only(server, browser):
    g = enter(browser)
    assert g.locator("#v5Win").count() == 0
    g = browser.new_context(viewport={"width": 1280, "height": 720}, user_agent="Mozilla/5.0 ApexWindow/guest (SITE PC)", storage_state=g.context.storage_state()).new_page()
    g.add_init_script("window.told = []; window.chrome = { webview: { postMessage: m => window.told.push(JSON.parse(m[1])) } }")
    g.goto(BASE + "/app/")
    g.wait_for_selector("#v5Win")
    for n in ("Minimise", "Full size or smaller", "Close"):
        g.click(f"#v5Win [aria-label='{n}']")
    g.wait_for_timeout(200)
    assert [x[0] for x in g.evaluate("told")] == ["min", "max", "close"]
    box = g.locator("#v5Win").bounding_box()
    assert box["x"] + box["width"] == 1280 and g.evaluate("getComputedStyle(document.querySelector('.topbar')).appRegion") in ("drag", None)
    who = g.locator(".topbar .who").bounding_box()
    assert who["x"] + who["width"] <= box["x"], "the name is not under the buttons"


def test_a_part_of_a_discount_is_said_and_a_typed_one_is_whole(server, browser):
    """Points 2 and 3 of the review of 1.4.6."""
    g = enter(browser)
    g.evaluate("""async () => { const d = await call('new_bill', 'invoice');
        d.items = [{ type: 'item', desc: 'Camera', hsn: '8525', qty: '5', unit: 'nos.', rate: '100', gst_pct: '18' }];
        Object.assign(d, { overall_discount_type: 'amt', overall_discount_value: '100', overall_discount_share: { of: 'x', on: '1000', billed: '0', given: '0' } });
        await loadBill('inv', d, true, 'Test'); }""")
    said = "t => document.querySelector('#totalsTbl').textContent.includes(t)"
    g.wait_for_function(said, arg="(part of \u20b9 100.00 on \u20b9 1,000.00)")
    assert "450.00" in g.text_content("#totalsTbl")
    g.fill("#q_odv", "80")
    g.wait_for_function(said, arg="420.00")
    assert "part of" not in g.text_content("#totalsTbl") and g.evaluate("S.q.overall_discount_share === undefined")
    assert g.evaluate("['0.57', '1.00', '90', '0.999', '12345.12340', ''].map(rateText)") == ["0.57", "1.00", "90.00", "0.999", "12,345.1234", "0.00"]
    assert not g.faults, g.faults
    g.context.close()


def test_the_checks_box_marks_what_is_needed_before_saving(server, browser):
    g = enter(browser)
    vendor = "ensureVendors().then(() => call('new_vendor_doc', '%s')).then(d => loadVendor('%s', d, false))"
    bill = "call('new_bill', '%s').then(d => loadBill('%s', d, false, 'Test'))"
    for title, new in (("Sales Order Checks", "newOrder()"), ("PO Checks", vendor % ("vendor_po", "po")), ("Quotation Checks", "newQuote()"), ("Vendor Quotation Checks", vendor % ("vendor_quote", "vq")),
                       ("Proforma Checks", bill % ("proforma", "pi")), ("Invoice Checks", bill % ("invoice", "inv"))):
        g.evaluate(new)
        g.wait_for_function("t => $('#checksTitle').textContent === t && $('#docChecks').textContent.includes('Needed before s')", arg=title)
        later = ["c_address"] if title == "Invoice Checks" else []      # needed before issue
        assert g.evaluate("$$('.needed').map(e => e.id).sort()") == sorted(["c_name", *later]), title
        assert g.get_attribute("#c_name", "aria-invalid") == "true"
        g.fill("#c_name", "Trial Hotels")
        g.wait_for_function("ids => $('#docChecks').textContent.includes('Nothing is needed before saving') && String($$('.needed').map(e => e.id).sort()) === ids", arg=",".join(later))
        g.fill("#q_date", "")
        g.wait_for_selector("#q_date.needed")
    g.evaluate("newOrder().then(() => { S.q.items = [{ type: 'item', desc: 'Panel', hsn: '8531', qty: '1', unit: 'Nos', rate: '100', gst_pct: '18' }]; renderItems(); recalc(); })")
    g.wait_for_selector("#q_sline.needed")
    g.select_option("#q_sline", "it")
    g.wait_for_function("() => !$('#q_sline').classList.contains('needed')")
    g.fill("#c_gstin", "36ABCDE1234F1Z9")
    g.wait_for_selector("#c_gstin.needed")
    g.click("#docChecks [data-check] >> text=GSTIN")
    g.wait_for_timeout(700)
    assert g.evaluate("document.activeElement.id") == "c_gstin" and not g.faults, g.faults
    g.context.close()


def test_two_presses_on_save_make_one_document(server, browser):
    """Point 6 of the review of 1.4.8."""
    g = enter(browser)
    sent = []
    g.on("request", lambda q: "/api/save_" in q.url and sent.append(q.url.rsplit("/", 1)[-1]))
    g.evaluate("newQuote()")
    g.wait_for_selector("#c_name")
    g.fill("#c_name", "Pressed Twice")
    g.wait_for_timeout(300)
    g.evaluate("$('#edSave').click(); $('#edSave').click()")
    g.wait_for_function("() => S.q.quote_no && !S.dirty")
    assert sent == ["save_quote"]
    g.fill("#c_name", "Pressed Again")
    g.evaluate("saveDoc()")
    assert sent == ["save_quote"] * 2 and not g.faults, g.faults
    g.context.close()


def test_the_draft_of_a_new_document_stays_when_another_is_saved(server, browser):
    """Point 19 of the review of 1.4.8."""
    g = enter(browser)
    keys = "Object.keys(draftsAll()).sort()"
    g.evaluate("newQuote()")
    g.fill("#c_name", "First")
    g.evaluate("saveDraftNow()")
    assert g.evaluate(keys) == ["quote:new"]
    g.evaluate("saveDoc()")
    assert g.evaluate(keys) == []
    g.evaluate("draftsPut({ 'quote:new': { kind: 'quote', at: '2026-12-30T10:00:00Z', q: { items: [] } } })")      # left for later
    g.fill("#c_name", "Second")
    g.evaluate("saveDraftNow()")
    g.evaluate("saveDoc()")
    assert g.evaluate(keys) == ["quote:new"] and not g.faults, g.faults
    g.context.close()


def test_every_unsaved_page_asks_before_a_document_opens(server, browser):
    """Point 18 of the review of 1.4.8: a debit note and a challan were left without a question."""
    g = enter(browser)
    order = g.evaluate("call('list_orders').then(d => d.rows[0].id)")
    g.evaluate("id => { V4.dc = {}; V4.dcDirty = true; S.view = 'dcedit'; openOrderView(id); }", order)
    g.wait_for_function("() => $('#dlgBody').textContent.includes('delivery challan')")
    g.click("#dlgFoot .btn.danger")
    g.wait_for_function("() => S.view === 'orderview'")
    g.evaluate("id => { V44.dnDirty = true; S.view = 'dnedit'; openOrderView(id); }", order)
    g.wait_for_function("() => $('#dlgBody').textContent.includes('debit note')")
    g.click("#dlgFoot .btn >> nth=0")
    g.wait_for_timeout(300)
    assert g.evaluate("S.view") == "dnedit"
    g.evaluate("$('#dlgBody').textContent = ''; openEditorKind('so'); 0")
    g.wait_for_function("() => $('#dlgBody').textContent.includes('debit note')")
    assert g.evaluate("S.view") == "dnedit" and not g.faults, g.faults
    g.context.close()


def test_the_checks_box_shows_the_latest_answer_for_the_document_on_screen(server, browser):
    """Point 17 of the review of 1.4.8."""
    g = enter(browser)
    g.evaluate("newOrder()")
    g.wait_for_selector("#c_name.needed")
    g.wait_for_timeout(600)
    held = []
    g.route("**/api/document_checks", lambda r: held.append(r))
    g.fill("#c_name", "A")
    g.wait_for_timeout(700)
    g.fill("#c_name", "")
    g.wait_for_timeout(700)
    first, second = held
    second.continue_()
    g.wait_for_timeout(500)
    first.continue_()                                             # the older answer comes last
    g.wait_for_timeout(500)
    assert "Enter the customer name" in g.text_content("#docChecks")
    g.evaluate("S.dirty = false; newQuote()")
    g.wait_for_function("() => S.kind === 'quote'")
    assert g.text_content("#docChecks") == "" and g.evaluate("$$('.needed').length") == 0
    assert not g.faults, g.faults
    g.context.close()


def test_the_calendar_opens_from_the_keyboard(server, browser):
    g = enter(browser)
    g.evaluate("newQuote()")
    g.wait_for_selector("#q_date")
    g.evaluate("HTMLInputElement.prototype.showPicker = function () { window.opened = this.className; }")
    g.focus("#q_date")
    g.keyboard.press("Alt+ArrowDown")
    assert g.evaluate("window.opened") == "dpick" and not g.faults, g.faults
    g.context.close()


def test_what_is_typed_while_a_save_is_on_its_way_stays(server, browser):
    """The review of 1.4.9: the answer of the server took the place of it, and the terms typed after a save went to an old list."""
    g = enter(browser)
    g.evaluate("() => { const real = window.fetch; window.fetch = async (...a) => { const r = await real(...a); if (window.slow && String(a[0]).includes('save_quote')) await new Promise(x => setTimeout(x, 700)); return r; }; window.slow = true; }")
    g.evaluate("newQuote()")
    g.fill("#c_name", "Typed Before")
    g.evaluate("S.q.terms = ['One', 'Two']; bindFields(); window.saving = saveDoc(); 0")
    g.wait_for_timeout(150)
    g.fill("#c_name", "Typed After")
    g.evaluate("window.saving")
    assert g.evaluate("[S.q.customer.name, S.dirty, !!S.q.quote_no]") == ["Typed After", True, True]
    assert g.input_value("#c_name") == "Typed After"
    g.evaluate("() => { window.slow = false; }")
    g.evaluate("saveDoc()")
    assert g.evaluate("call('get_quote', S.q.id).then(q => q.customer.name)") == "Typed After" and not g.evaluate("S.dirty")
    assert not g.faults, g.faults
    g.context.close()


def test_a_half_typed_form_asks_also_between_two_pages_of_the_frame(server, browser):
    g = enter(browser, "manager")
    show(g, "apex:/projects")
    f = g.frame_locator("#apexFrame")
    f.get_by_role("link", name="Rooftop solar").click()
    f.locator(".tabs").get_by_text("Progress").click()
    f.locator("input[name=qty]").first.fill("3")
    g.evaluate("() => { goPage('apex:/projects'); }")
    g.wait_for_selector("#dlg:not(.hidden)")
    assert "not saved" in g.inner_text("#dlg")
    g.keyboard.press("Escape")
    g.wait_for_timeout(300)
    assert f.locator("input[name=qty]").first.input_value() == "3"
    g.context.close()


def test_an_activity_being_written_on_a_lead_stays(server, browser):
    """The review of 1.4.9: another stage, or Delete and then Cancel, lost it."""
    g = enter(browser, "sales")
    g.evaluate("call('save_lead', { company: 'Noted Hotels', requirement: 'Lobby', stage: 'New', source: 'Referral', entity_id: 'VA' }).then(d => { window.lead = d.id; })")
    show(g, "leads")
    g.evaluate("() => { openLead(window.lead, 'acts'); }")
    g.wait_for_selector("#la_note")
    g.fill("#la_note", "Asked for drawings")
    g.click("[data-ldtab=details]")
    g.select_option("#l_stage", "Contacted")
    assert g.input_value("#la_note") == "Asked for drawings"
    g.fill("#l_req", "Lobby and lift hall")
    g.click("#dlgFoot >> text=Delete")
    g.wait_for_function("() => $('#dlgBody').textContent.includes('Delete lead')")
    g.click("#dlgFoot >> text=Cancel")
    g.wait_for_selector("#l_req")
    assert g.input_value("#l_req") == "Lobby and lift hall" and not g.faults, g.faults
    g.context.close()
