"""The musician's hand always wins over automatic scrolling (user, 2026-12-10), with real input in Chromium.

"The moment I touch, swipe, drag, click, or manually scroll, automatic viewport movement must stop immediately ...
Every new interaction resets the three-second inactivity countdown. A continuous touch or drag must keep scrolling
suspended regardless of duration. Only after three full seconds without user interaction should automatic following
return to the CURRENT sounding chord." The page here is laid out like the app, and also the way Streamlit Cloud serves
it (the app in a frame inside Cloud's own page).
"""
from __future__ import annotations

import unittest

import lead_sheet_page_follow as lpf

_APP = """<!doctype html><html><body style="margin:0"><div data-testid="stApp">
<div data-testid="stMain" id="main" style="height:100vh;overflow:auto"><button id="btn" style="display:block;height:60px">x</button>
<details id="panel"><summary style="height:40px">Panel</summary>text</details><input id="field" style="height:30px">
<div style="height:6000px;position:relative" id="chart"><div id="chord" style="position:absolute;top:3000px;height:40px;width:200px;background:#fc0">chord</div></div>
</div></div></body></html>"""
_CLOUD = """<!doctype html><html><body style="margin:0"><iframe id="app" src="/app" style="border:0;width:100vw;height:100vh"></iframe></body></html>"""

_SETUP = """() => {
  const C = window.top.__lsFollow, chord = document.getElementById('chord'), main = document.getElementById('main');
  const f = document.createElement('iframe'); f.style.cssText = 'position:absolute;top:0;left:0;width:300px;height:30px;border:0';
  document.getElementById('chart').appendChild(f);
  window.__on = true;
  C.register({ id: 'lead-sheet', priority: 10, frame: f, playing: () => window.__on, hasCurrent: () => true, current: () => chord });
  window.__y = () => Math.round(main.scrollTop); window.__chordTop = () => Math.round(chord.getBoundingClientRect().top); }"""


def _open(test: unittest.TestCase, body, *, cloud: bool = False, phone: bool = False):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:  # pragma: no cover
        test.skipTest("playwright not installed")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(viewport={"width": 390 if phone else 1280, "height": 780}, has_touch=phone, is_mobile=phone)
            page = ctx.new_page()
            page.route("http://follow.test/**", lambda r: r.fulfill(
                status=200, content_type="text/html", body=_APP if (not cloud or r.request.url.endswith("/app")) else _CLOUD))
            page.goto("http://follow.test/")
            app = page if not cloud else page.wait_for_selector("#app").content_frame()
            app.wait_for_selector("#chord", state="attached")
            app.evaluate("(js) => { const s = document.createElement('script'); s.textContent = js; document.head.appendChild(s); }", lpf.page_follow_controller_js())
            app.wait_for_function("() => !!window.top.__lsFollow")
            app.evaluate(_SETUP)
            app.wait_for_function("() => { const t = window.__chordTop(); return t > 0 && t < innerHeight - 60; }", timeout=5000)
            page.wait_for_timeout(1300)
            return body(page, app)
        finally:
            browser.close()


class TheHandWins(unittest.TestCase):
    def _still_then_back(self, page, app, act) -> None:
        """``act`` is the interaction. Nothing may move for the three seconds after it; then the page returns."""
        act()
        y = app.evaluate("() => window.__y()")
        app.evaluate("() => { document.getElementById('chord').style.top = '5200px'; }")      # the music moves on, far away
        for _ in range(10):                                                              # 2 s (the act itself took some)
            page.wait_for_timeout(200)
            self.assertEqual(app.evaluate("() => window.__y()"), y, "the page moved during the hold")
        app.wait_for_function("() => { const t = window.__chordTop(); return t > 0 && t < innerHeight - 60; }", timeout=3000)

    def test_a_click_that_scrolls_nothing(self) -> None:
        _open(self, lambda page, app: self._still_then_back(page, app, lambda: page.mouse.click(600, 400)))

    def test_a_tap_on_a_phone(self) -> None:
        _open(self, lambda page, app: self._still_then_back(page, app, lambda: page.touchscreen.tap(200, 400)), phone=True)

    def test_the_same_inside_clouds_own_page(self) -> None:
        _open(self, lambda page, app: self._still_then_back(page, app, lambda: page.mouse.click(600, 400)), cloud=True)
        _open(self, lambda page, app: self._still_then_back(page, app, lambda: page.touchscreen.tap(200, 400)), cloud=True, phone=True)

    def test_a_wheel_scroll(self) -> None:
        def act(page):
            page.mouse.move(600, 400)
            page.mouse.wheel(0, -900)
            page.wait_for_timeout(700)          # the wheel's own glide is the person's scroll, not ours

        _open(self, lambda page, app: self._still_then_back(page, app, lambda: act(page)))

    def test_typing(self) -> None:
        def body(page, app):
            app.evaluate("() => document.getElementById('field').focus({ preventScroll: true })")
            self._still_then_back(page, app, lambda: page.keyboard.press("a"))

        _open(self, body)

    def test_a_press_held_for_five_seconds_holds_for_all_of_it_and_three_more(self) -> None:
        def body(page, app):
            page.mouse.move(600, 400)
            page.mouse.down()
            app.evaluate("() => { document.getElementById('chord').style.top = '5200px'; }")
            y = app.evaluate("() => window.__y()")
            page.wait_for_timeout(5000)
            self.assertEqual(app.evaluate("() => window.__y()"), y)
            page.mouse.up()
            page.wait_for_timeout(2500)
            self.assertEqual(app.evaluate("() => window.__y()"), y)
            app.wait_for_function("() => { const t = window.__chordTop(); return t > 0 && t < innerHeight - 60; }", timeout=3000)

        _open(self, body)

    def test_each_new_touch_starts_the_three_seconds_again(self) -> None:
        def body(page, app):
            page.mouse.click(600, 400)
            app.evaluate("() => { document.getElementById('chord').style.top = '5200px'; }")
            y = app.evaluate("() => window.__y()")
            for _ in range(3):
                page.wait_for_timeout(2300)
                self.assertEqual(app.evaluate("() => window.__y()"), y)
                page.mouse.click(600, 400)

        _open(self, body)

    def test_a_glide_already_under_way_stops_at_the_touch(self) -> None:
        def body(page, app):
            app.evaluate("() => { window.__log = []; const m = document.getElementById('main'); m.addEventListener('scroll', () => window.__log.push([performance.now(), m.scrollTop])); document.getElementById('chord').style.top = '5600px'; }")
            try:
                app.wait_for_function("() => window.__log.length > 2", timeout=3000)           # the automatic glide is moving
            except Exception:
                # Some headless Chromium builds finish a smooth scrollTo in one jump (measured on a Windows laptop,
                # 2026-12-10: one scroll event, straight to the target). Then no glide exists to interrupt, so this
                # browser cannot test it; a skip says so instead of a pass or a false failure.
                if app.evaluate("() => window.__log.length") <= 1:
                    self.skipTest("this browser jumps instead of gliding: no glide to interrupt")
                raise
            app.evaluate("() => { document.addEventListener('pointerdown', () => { window.__down = performance.now(); }, true); }")
            page.mouse.move(600, 400)
            page.mouse.down()
            page.wait_for_timeout(900)
            late = app.evaluate("() => window.__log.filter(r => r[0] > window.__down + 60).length")
            end = app.evaluate("() => [window.__y(), window.__chordTop()]")
            page.mouse.up()
            self.assertEqual(late, 0, "the glide went on under the finger")
            self.assertGreater(end[1], 780, "the glide had already finished: nothing was tested")

        _open(self, body)

    def test_the_hold_survives_an_open_uploaded_melody(self) -> None:
        """Measured in the app: with an uploaded melody open and no staff lit for a moment, the hold was forgotten and the
        next lit measure took the page 1.7 s after a wheel scroll."""
        def body(page, app):
            app.evaluate("""() => { const d = document.createElement('div'); d.className = 'st-key-bk_upref_x'; d.innerHTML = '<details open><summary>PDF</summary></details>';
              document.getElementById('chart').appendChild(d); const p = window.top.__lsFollow.providers[0]; p.priority = 20; window.__lit = true; p.hasCurrent = () => window.__lit; }""")
            page.mouse.move(600, 400)
            page.mouse.wheel(0, -900)
            page.wait_for_timeout(700)
            y = app.evaluate("() => window.__y()")
            app.evaluate("() => { window.__lit = false; }")
            page.wait_for_timeout(600)
            app.evaluate("() => { window.__lit = true; document.getElementById('chord').style.top = '5200px'; window.top.__lsFollow.request('lead-sheet', document.getElementById('chord'), { why: 'measure' }); }")
            for _ in range(6):
                page.wait_for_timeout(200)
                self.assertEqual(app.evaluate("() => window.__y()"), y)

        _open(self, body)

    def test_moving_the_mouse_does_not_stop_the_follow(self) -> None:
        def body(page, app):
            app.evaluate("() => { document.getElementById('chord').style.top = '5200px'; }")
            for i in range(20):
                page.mouse.move(300 + i * 10, 300)
                page.wait_for_timeout(40)
            app.wait_for_function("() => { const t = window.__chordTop(); return t > 0 && t < innerHeight - 60; }", timeout=2500)

        _open(self, body)


class AStaffMeasureInView(unittest.TestCase):
    """The staves' follow target is a box drawn BEHIND the measure's notes (melody_staff_follow.positionBox). Its own
    notes are on top of it and must not count as covering it; a box pinned over it on the page still does."""

    def test_its_own_notes_do_not_hide_it_but_a_pinned_strip_does(self) -> None:
        def body(page, app):
            return app.evaluate("""() => { const C = window.top.__lsFollow, NS = 'http://www.w3.org/2000/svg', m = document.getElementById('main');
              const svg = document.createElementNS(NS, 'svg'); svg.setAttribute('width', '400'); svg.setAttribute('height', '120');
              svg.style.cssText = 'position:absolute;left:0;top:' + (m.scrollTop + 300) + 'px';
              const box = document.createElementNS(NS, 'rect'); box.setAttribute('x', '10'); box.setAttribute('y', '10'); box.setAttribute('width', '300'); box.setAttribute('height', '100'); box.setAttribute('fill', '#fde');
              svg.appendChild(box);
              [[40, 60], [160, 60], [160, 35], [160, 85]].forEach(([x, y]) => { const n = document.createElementNS(NS, 'rect'); n.setAttribute('x', x - 30); n.setAttribute('y', y - 14); n.setAttribute('width', '60'); n.setAttribute('height', '28'); n.setAttribute('fill', '#000'); svg.appendChild(n); });
              document.getElementById('chart').appendChild(svg);
              const own = C.notVisible(box);
              const strip = document.createElement('div'); strip.style.cssText = 'position:fixed;left:0;width:100%;height:120px;background:#fff;top:' + Math.round(svg.getBoundingClientRect().top) + 'px';
              document.body.appendChild(strip);
              const pinned = C.notVisible(box);
              return [own, pinned && pinned.why]; }""")

        own, pinned = _open(self, body)
        self.assertIsNone(own, "its own notes were taken for something covering it")
        self.assertEqual(pinned, "covered")


class TheInnerChartToo(unittest.TestCase):
    def test_key_cycling_asks_the_one_controller_before_it_scrolls_the_chart(self) -> None:
        from pathlib import Path

        src = Path(lpf.__file__).with_name("backing_key_cycle.py").read_text(encoding="utf-8")
        fn = src[src.index("function kcScrollChartCell(cell, scope)"):]
        fn = fn[:fn.index("function kcPinTransportRow()")]
        self.assertLess(fn.index("if (ctl && ctl.suspended && ctl.suspended()) return;"), fn.index("target.scrollTop ="))


class AButtonsOwnJump(unittest.TestCase):
    def test_the_press_that_asked_for_a_jump_does_not_drop_it_but_scrolling_does(self) -> None:
        def body(page, app):
            page.mouse.click(600, 400)
            after_click = app.evaluate("() => [window.top.__lsFollow.suspended(), window.top.__lsFollow.handScrolling()]")
            page.mouse.wheel(0, 300)
            page.wait_for_timeout(150)
            return after_click, app.evaluate("() => window.top.__lsFollow.handScrolling()")

        after_click, after_wheel = _open(self, body)
        self.assertEqual(after_click, [True, False])
        self.assertTrue(after_wheel)


if __name__ == "__main__":
    unittest.main()
