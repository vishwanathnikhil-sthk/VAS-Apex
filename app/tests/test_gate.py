"""The sign-in screen: its backdrop, a wrong password, and the movement from the card to the dashboard, in a real browser."""
import pytest
from test_map import base  # noqa: F401 - a fixture
from test_screens import browser  # noqa: F401 - a fixture

from apex import practice

pytest.importorskip("playwright.sync_api")
INK = "() => { const c = document.querySelector('#gate canvas.light'), r = c.getBoundingClientRect(), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let warm = 0; for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 200 && d[i] > d[i + 2] + 40) warm++; return [Math.round(r.left + r.width / 2), Math.round(r.top + r.height / 2), warm]; }"


def gate(browser, base, motion="no-preference", wide=1440, high=900):  # noqa: F811
    g = browser.new_context(viewport={"width": wide, "height": high}, reduced_motion=motion).new_page()
    g.faults = []
    g.on("pageerror", lambda e: g.faults.append(str(e)))
    g.goto(base + "/sign-in")
    return g


def enter(g, words=practice.WORDS):
    g.fill("[name=username]", "owner")
    g.fill("[name=password]", words)
    g.keyboard.press("Enter")


def watch(g):
    """Notes, from inside the page, whether the opening played."""
    g.add_init_script("new MutationObserver(() => { if (document.getElementById('axIntro')) window.sawIntro = true; }).observe(document, { childList: true, subtree: true });")


@pytest.mark.parametrize("motion", ["no-preference", "reduce"])
def test_light_follows_the_pointer(browser, base, motion):  # noqa: F811
    g = gate(browser, base, motion)
    for to in ((250, 330), (1250, 640)):
        g.mouse.move(*to)
        g.wait_for_timeout(1500)
        x, y, warm = g.evaluate(INK)
        assert abs(x - to[0]) < 8 and abs(y - to[1]) < 8 and warm > 3000
    g.mouse.move(720, 450)                                        # over the card the light stays where it was
    g.wait_for_timeout(300)
    assert abs(g.evaluate(INK)[0] - 1250) < 8 and not g.faults


def test_all_twelve_projects_are_drawn(browser, base):  # noqa: F811
    g = gate(browser, base, "reduce")
    seen = g.evaluate("""() => { const s = ApexRooms.draw(1440, 900, 1); return s.middles.map(([x, y]) => [s.lines, s.lit].map(c => { const d = c.getContext('2d').getImageData(x - 60, y - 40, 120, 80).data; let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i] > 90) n++; return n; })); }""")
    assert len(seen) == 12 and all(line > 200 and lit > 2 * line for line, lit in seen), seen


def test_the_light_wanders_when_the_mouse_rests(browser, base):  # noqa: F811
    g = gate(browser, base)
    was = g.evaluate(INK)[:2]
    g.wait_for_timeout(7000)
    assert g.evaluate(INK)[:2] != was
    g = gate(browser, base, "reduce")
    was = g.evaluate(INK)[:2]
    g.wait_for_timeout(1500)
    assert g.evaluate(INK)[:2] == was


def test_wrong_password_is_answered_in_place(browser, base):  # noqa: F811
    g = gate(browser, base)
    for _ in range(2):
        enter(g, "not the right words")
        g.wait_for_selector(".note.bad")
        g.wait_for_function("() => document.activeElement.name === 'password' && !document.activeElement.value")
    assert g.locator(".note.bad").count() == 1 and "do not match" in g.inner_text(".note.bad")
    assert g.input_value("[name=username]") == "owner"
    watch(g)
    enter(g)
    g.wait_for_url(base + "/app/")
    assert g.evaluate("window.sawIntro") and not g.faults


def test_movement_plays_once_and_leaves_nothing(browser, base):  # noqa: F811
    g = gate(browser, base)
    watch(g)
    enter(g)
    g.wait_for_url(base + "/app/")
    g.wait_for_selector("#axIntro", state="detached", timeout=9000)
    g.wait_for_selector("#v5home .v5hello h1")
    assert g.evaluate("window.sawIntro === true && !document.documentElement.classList.contains('axintro') && getComputedStyle(document.querySelector('#brandLogo')).opacity === '1'")
    g.reload()
    g.wait_for_selector("#v5home .v5hello h1")
    assert not g.evaluate("window.sawIntro") and not g.faults


def test_a_key_skips_it(browser, base):  # noqa: F811
    g = gate(browser, base)
    enter(g)
    g.wait_for_selector("#axIntro", state="attached")
    g.keyboard.press("Shift")
    assert g.locator("#axIntro").count() == 0
    g.wait_for_selector("#v5home .v5hello h1")
    assert not g.faults


def test_less_motion_and_a_page_asked_for(browser, base):  # noqa: F811
    g = gate(browser, base, "reduce")
    watch(g)
    enter(g)
    g.wait_for_url(base + "/app/")
    assert not g.evaluate("window.sawIntro")
    g = gate(browser, base)
    g.goto(base + "/projects")
    assert "/sign-in" in g.url
    enter(g)
    g.wait_for_url(base + "/projects")
    assert not g.faults


@pytest.mark.parametrize("wide,high", [(1366, 768), (1100, 640), (900, 560), (390, 800)])
def test_card_fits(browser, base, wide, high):  # noqa: F811
    g = gate(browser, base, "reduce", wide, high)
    assert g.evaluate("document.documentElement.scrollWidth <= innerWidth")
    g.click("main .btn.main", trial=True)
    b = g.locator("main").bounding_box()
    assert b["x"] >= 0 and abs(b["x"] * 2 + b["width"] - wide) <= 16


def test_the_opening_is_only_for_the_dashboard(browser, base):  # noqa: F811
    """Signing in to go to another page leaves nothing behind that would play the opening later (review of 1.0.3, M34)."""
    c = browser.new_context(viewport={"width": 1440, "height": 900})
    g = c.new_page()
    g.goto(base + "/sign-in?next=/projects")
    enter(g)
    g.wait_for_url(base + "/projects")
    assert g.evaluate("sessionStorage.getItem('apex-intro')") is None
    g.evaluate("sessionStorage.setItem('apex-intro', String(Date.now()))")        # as 1.0.3 left it
    g.goto(base + "/projects")
    watch(g)
    g.goto(base + "/app/")
    g.wait_for_selector("#v5home .v5hello h1")
    assert not g.evaluate("window.sawIntro")
    c.close()


def test_a_click_goes_straight_in(browser, base):  # noqa: F811
    g = gate(browser, base)
    watch(g)
    g.fill("[name=username]", "owner")
    g.fill("[name=password]", practice.WORDS)
    g.evaluate("""() => { const real = Element.prototype.animate; Element.prototype.animate = function (k, o) { return real.call(this, k, { ...o, duration: 60000 }); };      // it would take minutes
      new MutationObserver(() => 0); const go = setInterval(() => { if (document.querySelector('canvas.all').getAnimations().length) { clearInterval(go); dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); } }, 30); }""")
    g.keyboard.press("Enter")
    g.wait_for_url(base + "/app/", timeout=8000)
    assert not g.evaluate("window.sawIntro") and not g.faults
