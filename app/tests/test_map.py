"""The dashboard map and the marks for papers a colleague has open, in a real browser on the practice company."""
import re
import threading

import pytest
from test_screens import browser  # noqa: F401 - a fixture
from waitress.server import create_server

from apex import practice
from apex.web import create_app

pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    d = tmp_path_factory.mktemp("map") / "d"
    practice.build(d)
    s = create_server(create_app(d), host="127.0.0.1", port=0, threads=8)
    threading.Thread(target=s.run, daemon=True).start()
    yield f"http://127.0.0.1:{s.effective_port}"
    s.close()


def desk(browser, base, who, wide=1440, high=900):  # noqa: F811
    c = browser.new_context(viewport={"width": wide, "height": high}, reduced_motion="reduce")
    g = c.new_page()
    g.faults = []
    g.on("console", lambda m: m.type == "error" and g.faults.append(m.text))
    g.on("pageerror", lambda e: g.faults.append(str(e)))
    g.goto(base + "/sign-in")
    g.fill("[name=username]", who)
    g.fill("[name=password]", practice.WORDS)
    g.keyboard.press("Enter")
    g.wait_for_url(base + "/app/")
    g.wait_for_selector("#v5home .v5hello h1")
    g.wait_for_timeout(1300)                                      # the first-day tour opens after a moment
    g.evaluate("typeof tourEnd === 'function' && tourEnd()")
    return g


LAPS = """() => { const st = document.querySelector('#axStage'), o = st.getBoundingClientRect(), out = [];
  const es = [...st.querySelectorAll('.axline, .axtile, .axname, .axfacts p, .axstage li button, .axring, .axhub h2, .axnext')].filter(e => e.getClientRects().length && !(e.classList.contains('axtile') && e.closest('.axline'))).map(e => { const g = document.createRange(); g.selectNodeContents(e); const r = (e.matches('p, .axname') ? g : e).getBoundingClientRect(); return [e, r]; });
  es.forEach(([a, r], i) => { if (r.left < o.left - 1 || r.right > innerWidth || r.top < o.top - 1 || r.bottom > o.bottom + 1) out.push('outside: ' + a.textContent.slice(0, 40)); es.slice(i + 1).forEach(([b, q]) => { if (Math.min(r.right, q.right) - Math.max(r.left, q.left) > 2 && Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top) > 3) out.push(a.textContent.slice(0, 30) + ' / ' + b.textContent.slice(0, 30)); }); });
  return out; }"""


@pytest.mark.parametrize(("wide", "high"), [(1120, 700), (1280, 720), (1366, 700), (1366, 768), (1440, 900), (1536, 816), (1920, 1080), (2560, 1440)])
def test_nothing_overlaps(browser, base, wide, high):  # noqa: F811
    g = desk(browser, base, "owner", wide, high)
    assert g.locator(".axmap").count() == 1
    assert not g.evaluate(LAPS) and not g.faults
    # crores, a long project name and long tasks fit as well
    g.evaluate("V5.data.lines.forEach(l => { l.orders = 123456789000; l.quoted = 98765432100; l.receive = 87654321000; }); V5.data.money.forEach(m => { m.value = 123456789000; }); V5.data.jobs[0].title = 'Third floor interior fit-out with networking and nurse call at Kommu Valley'; v5Paint()")
    g.wait_for_timeout(300)
    assert not g.evaluate(LAPS)
    g.context.close()


@pytest.mark.parametrize("who", ["owner", "admin", "sales", "manager", "site", "accounts"])
def test_every_button_on_the_map_opens_its_page(browser, base, who):  # noqa: F811
    g = desk(browser, base, who)
    desk0 = g.evaluate("V5.desk")
    assert g.locator("[data-mapgo], .axwait[data-i]").count() > 4
    text = g.inner_text("#v5home")
    if who == "site":
        assert "₹" not in g.inner_text(".axstage")
    else:
        assert re.search(r"₹ [\d.]+ L", text)
    goes = g.evaluate("[...document.querySelectorAll('[data-mapgo]')].map(e => e.dataset.mapgo)")
    todo = g.evaluate("[...document.querySelectorAll('.axwait[data-i]')].map(e => e.title)")
    for sel in [f'[data-mapgo="{x}"]' for x in dict.fromkeys(goes)] + [f'.axwait[title="{x}"]' for x in todo]:
        if not g.locator(sel).count():                             # the desk follows the page that was open, as in Compass, so its list can be another one now
            g.evaluate("d => { v5store.set('desk.' + me().id, d); V5.desk = d; return v5Load(); }", desk0)
            g.wait_for_timeout(300)
        g.locator(sel).first.click()
        g.wait_for_timeout(350)
        assert not g.locator("#toast.err, .toast.err").filter(visible=True).count(), (who, sel, g.locator("#toast, .toast").first.inner_text())
        if g.locator("#dlg").is_visible():                          # a lead opens over its page
            g.keyboard.press("Escape")
        g.evaluate("goTab('home')")
        g.wait_for_selector(".axmap")
    assert not g.faults, g.faults
    g.context.close()


def test_a_service_line_shows_its_own_path_and_figures(browser, base):  # noqa: F811
    g = desk(browser, base, "owner")
    want = g.evaluate("(() => { const d = V5.data; return MAP_LINES.map(k => { const l = d.lines.find(x => x.line === k), a = d.active[k]; return { k, sales: !!(l.quoted || l.orders), projects: a.projects.length > 0, purchase: !!(a.pay || a.pos), billing: !!(l.receive || a.unbilled), accounts: !!(a.revenue || a.margin) }; }); })()")
    assert any(w["purchase"] for w in want) and not all(w["billing"] for w in want), "the practice company has busy and quiet modules"
    for w in want:
        g.click(f'.axline[data-node="{w["k"]}"]')
        g.mouse.move(2, 2)
        g.wait_for_timeout(250)
        for m in ("sales", "projects", "purchase", "billing", "accounts"):
            assert ("dim" not in g.locator(f'[data-node="{m}"]').get_attribute("class")) is w[m], (w["k"], m)
        lit = g.evaluate("mapBands().filter(b => b.cross && mapLit(b, MAP.pick) === 2).map(b => b.a + b.b)")
        assert sorted(lit) == sorted(w["k"] + m for m in ("sales", "projects", "purchase") if w[m]), "only its own live connections cross the gap lit"
        assert not g.evaluate(LAPS)
    g.click(".axall")
    assert g.locator(".axstage .dim").count() == 0 and g.locator(".axall").count() == 0
    # the four lines add up to what the modules show together
    assert g.evaluate("(() => { const d = V5.data, pay = d.money.find(m => m.name === 'Trade payables').value; return Object.values(d.active).reduce((a, x) => a + x.pay, 0) <= pay; })()")
    assert g.evaluate("(() => { const d = V5.data, un = d.money.find(m => m.name === 'Unbilled revenue').value; return Object.values(d.active).reduce((a, x) => a + x.unbilled, 0) === un; })()")
    assert not g.faults
    g.context.close()


def test_map_or_list_is_remembered_and_a_small_window_gets_the_list(browser, base):  # noqa: F811
    g = desk(browser, base, "manager")
    g.click('.axtolist')
    assert g.locator(".axmap").count() == 0 and g.locator(".v5grid").is_visible()
    g.reload()
    g.wait_for_selector("#v5home .v5grid")
    assert g.locator(".axmap").count() == 0
    g.click('[data-axview="map"]')
    assert g.locator(".axmap").is_visible()
    g.set_viewport_size({"width": 1000, "height": 700})
    g.wait_for_timeout(400)
    assert g.locator(".axmap").is_visible(), "a choice stays, also on a small window"
    g.evaluate("goTab('register')")
    g.wait_for_timeout(500)
    assert g.evaluate("getComputedStyle(document.documentElement).backgroundImage") == "none", "only the dashboard is dark"
    g.context.close()
    g = desk(browser, base, "sales", 1000, 700)
    assert g.locator(".axmap").count() == 0 and g.locator(".v5grid").is_visible()
    g.click('.axseg [data-axview="map"]')
    assert g.locator(".axmap").is_visible()
    g.context.close()


def test_the_map_works_with_the_keyboard(browser, base):  # noqa: F811
    g = desk(browser, base, "owner")
    g.focus('.axline[data-node="in"]')
    assert g.locator(".axstage .dim").count() > 0
    g.keyboard.press("Tab")
    assert g.evaluate("document.activeElement.dataset.node") == "it", g.evaluate("document.activeElement.outerHTML.slice(0, 200)")
    g.keyboard.press("Enter")
    assert g.locator('.axline[data-node="it"]').get_attribute("aria-pressed") == "true" and g.evaluate("document.activeElement.dataset.node") == "it"
    g.keyboard.press("Enter")
    assert g.locator('.axline[aria-pressed="true"]').count() == 0
    g.focus('.axnode[data-node="sales"] li button')
    g.keyboard.press("Enter")
    g.wait_for_function("S.view === 'register'")
    g.context.close()


@pytest.mark.parametrize(("folder", "opener", "view"), [("grns", "openGrn(id)", "grnedit"), ("vendor_bills", "openVB(id)", "vbedit"), ("vendor_payments", "openVP(id)", "vpedit"), ("orders", "openProject(id)", "project")])
def test_a_paper_a_colleague_has_open_is_read_only(browser, base, folder, opener, view):  # noqa: F811
    a, b = desk(browser, base, "owner"), desk(browser, base, "admin")
    find = {"grns": "list_grns", "vendor_bills": "list_vendor_bills", "vendor_payments": "list_vendor_payments", "orders": "list_orders"}[folder]
    pid = a.evaluate("async n => { const r = await call(n), l = Array.isArray(r) ? r : r.rows || r.grns || r.bills || r.payments || r.orders || Object.values(r).find(Array.isArray); return l[0].id; }", find)
    for g, held in ((a, False), (b, True)):
        g.evaluate(f"async id => {{ await {opener}; }}", pid)
        g.wait_for_timeout(1200)
        assert g.evaluate("S.view") == view
        assert (g.locator(".axheldbar").count() == 1) is held, (folder, held)
    a.evaluate("goTab('home')")
    a.wait_for_timeout(900)
    b.click("#lkAgain")
    b.wait_for_timeout(900)
    assert b.locator(".axheldbar").count() == 0 and b.locator("[data-axheld]").count() == 0
    b.evaluate("goTab('home')")
    b.wait_for_timeout(600)
    assert not a.faults and not b.faults
    a.context.close(), b.context.close()


def test_tds_is_offered_on_a_payment_and_filled_in(browser, base):  # noqa: F811
    """A subcontractor's booked bill of ₹1,50,000: the page offers 2%, and the payment and the TDS together settle the bill."""
    g = desk(browser, base, "accounts")
    bid = g.evaluate("""async () => { let b = await call('new_vendor_bill', null); Object.assign(b, { vendor: { name: 'Model Fixing Works', state_code: '36' }, inv_no: 'MF/9', inv_date: todayISO(), date: todayISO(), taxable: '150000', gst: '27000', cost_account: '4101', sline: 're' });
      b = await call('save_vendor_bill', b); return b.id; }""")
    o = desk(browser, base, "owner")
    o.evaluate("id => call('approve_doc', 'vendor_bill', id, 'Checked')", bid)
    o.context.close()
    g.evaluate("async id => { await call('set_vbill_status', id, 'Booked', ''); await showVP(await call('new_vendor_payment', 'Model Fixing Works', id), true); }", bid)
    g.wait_for_selector("#axTds:visible")
    assert "₹ 3,000.00" in g.inner_text("#axTds") and "2%" in g.inner_text("#axTds")
    g.click('[data-axtds="use"]')
    g.wait_for_timeout(600)
    d = g.evaluate("({ amount: AP.vp.amount, kind: AP.vp.tds_kind, a: AP.vp.allocations })")
    assert d["kind"] == "Contractors" and float(d["a"][0]["tds"]) == 3000 and float(d["amount"]) == 174000, d
    assert not g.faults
    g.context.close()


@pytest.mark.parametrize("wide,high", [(1440, 900), (1366, 700), (1920, 1080), (1280, 760)])
def test_the_ring_stands_in_the_middle_and_the_lines_keep_clear(browser, base, wide, high):  # noqa: F811
    g = desk(browser, base, "owner", wide, high)
    g.click("[data-axview=map]")
    off = g.evaluate("""() => { const r = s => { const b = document.querySelector(s).getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }, a = r('.axring'), p = r('.axpanel.right'); return [a[0] - p[0], a[1] - p[1]]; }""")
    assert abs(off[0]) < 1 and abs(off[1]) < 1, off
    hits = g.evaluate("""() => { const o = document.querySelector('#axStage').getBoundingClientRect(), out = [], words = [...document.querySelectorAll('.axside.right :is(.axname, .axfacts p, li button, .axnext span, .axhub h2)')].map(e => { const x = document.createRange(); x.selectNodeContents(e); const r = x.getBoundingClientRect(), b = e.getBoundingClientRect(); return [e.textContent, Math.max(r.left, b.left) - o.left, Math.min(r.right, b.right) - o.left, r.top - o.top + 2, r.bottom - o.top - 2]; });
      for (const b of mapBands()) for (const [x, y] of b.mid) for (const w of words) if (x > w[1] && x < w[2] && y > w[3] && y < w[4]) out.push(b.a + '-' + b.b + ' through ' + w[0]);
      return [...new Set(out)]; }""")
    assert not hits and not g.faults, hits
    mirror = g.evaluate("() => { const x = k => { const r = document.querySelector(`[data-node='${k}'] .axtile`).getBoundingClientRect(); return [r.left + r.width / 2, r.top]; }, q = document.querySelector('.axring').getBoundingClientRect(), c = q.left + q.width / 2, [s, b, p, a, i] = ['sales', 'billing', 'purchase', 'accounts', 'insights'].map(x); return [s[0] + b[0] - 2 * c, p[0] + a[0] - 2 * c, s[1] - b[1], p[1] - a[1], i[0] - a[0]]; }")
    assert all(abs(v) < 1 for v in mirror), mirror                # left and right stand equally far from the ring
    assert g.evaluate("mapBands().every(b => b.w <= 10 && b.threads.every(s => [0, .1, .25, .5, .75, .9, 1].every(t => Math.abs(s.off(t)) <= b.w) && Math.abs(s.off(0)) < .01 && Math.abs(s.off(1)) < .01))")


def test_lines_meet_their_tiles_while_the_desk_opens(browser, base):  # noqa: F811
    g = desk(browser, base, "owner", 1366, 700)
    ends = "() => mapBands().map(b => b.c.map(Math.round))"
    g.click("[data-axview=map]")
    still = g.evaluate(ends)
    g.evaluate("document.querySelector('#axStage').classList.add('axin')")
    g.evaluate("document.querySelectorAll('.axnode, .axhub').forEach(e => { e.style.transform = 'translateY(10px)'; }); document.querySelector('.axside.left').style.transform = 'translateX(-24px)'")
    moved = g.evaluate(ends)
    off = [(i, p, q) for i, (p, q) in enumerate(zip(still, moved, strict=True)) if any(abs(a - b) > 1 for a, b in zip(p, q, strict=True))]
    assert not off, off
    g.evaluate("document.querySelectorAll('.axnode, .axhub, .axside').forEach(e => { e.style.transform = 'scale(.94)'; })")      # as the panels grow while they open
    moved = g.evaluate(ends)
    off = [(i, p, q) for i, (p, q) in enumerate(zip(still, moved, strict=True)) if any(abs(a - b) > 1 for a, b in zip(p, q, strict=True))]
    assert not off, off


def test_c1_words_in_a_chart_tip_stay_words(browser, base):  # noqa: F811
    """A customer called <img onerror=...> shows as those words, and runs nothing (review of 1.0.3, C1)."""
    g = desk(browser, base, "owner")
    bad = "<img src=x onerror=\"window.hit=1\"> & 'Sons' \""
    tips = g.evaluate("""bad => { const out = [], d = document.createElement('div'); d.style.cssText = 'position:fixed;inset:0;width:900px;height:600px;z-index:99999;background:#fff'; document.body.append(d);
      const draw = [['vzColumns', { title: 'T', cats: [bad, 'B'], series: [{ name: bad, values: [5, 3] }, { name: 'two', values: [1, 2] }], money: true }], ['vzLine', { title: 'T', name: bad, cats: [bad, 'B', 'C'], values: [1, 2, 3] }], ['vzBars', { title: 'T', rows: [{ label: bad, value: 5, count: bad }, { label: 'x', value: 2, count: 1 }], countLabel: bad }]];
      for (const [f, o] of draw) { const e = document.createElement('div'); d.append(e); window[f] ? window[f](e, o) : eval(f)(e, o);
        const m = e.querySelector('[data-tip]'), r = m.getBoundingClientRect(); for (const t of ['pointerover', 'pointermove', 'mouseover', 'mousemove']) m.dispatchEvent(new PointerEvent(t, { bubbles: true, clientX: r.left + 1, clientY: r.top + 1 }));
        const tip = e.querySelector('.vz-tip'); out.push([f, tip.hidden, tip.textContent, tip.querySelectorAll('img').length, e.querySelectorAll('img').length]); } return out; }""", bad)
    g.wait_for_timeout(300)
    assert len(tips) == 3 and all(not hidden and bad in words and not a and not b for _f, hidden, words, a, b in tips), tips
    assert g.evaluate("window.hit === undefined")
    g.context.close()


def test_the_vendor_po_picker_answers_its_dialog(browser, base):  # noqa: F811
    """Picking a PO closes the dialog in the ordinary way, so nothing keeps waiting for it (M30)."""
    g = desk(browser, base, "accounts")
    out = g.evaluate("""async () => { const p = dialog('Pick', '<table id="poPick"><tbody><tr data-po="p1"><td>One</td></tr></tbody></table>', [{ label: 'Cancel', value: null }]);  document.querySelector('#poPick td').click();
      const v = await Promise.race([p, new Promise(r => setTimeout(() => r('still waiting'), 800))]); return [v, document.querySelector('#dlg').classList.contains('hidden')]; }""")
    assert out == ["p1", True], out
    g.context.close()
