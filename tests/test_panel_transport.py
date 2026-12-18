"""Every sheet-music panel on Backing controls the one backing transport (user, 2026-12-10).

The real strips and the real card control (``backing_transport_component``) run in Chromium around a real silent take.
Nothing here pauses, resumes or seeks except by pressing the buttons a musician presses.
"""
from __future__ import annotations

import unittest
from pathlib import Path

import panel_transport as pt
from tests.test_melody_staff_follows_the_sounding_take import _wav

ROOT = Path(pt.__file__).resolve().parent
BAR, BARS, LOOPS = 1.5, 8, 2                       # 8 bars in all: two loops of four
TL = [{"absolute_bar": b + 1, "total_bars": BARS, "start_time": b * BAR, "end_time": (b + 1) * BAR} for b in range(BARS)]
PANELS = {"practice": "Practice Melody", "original": "Original Melody", "uploaded_x": "Uploaded Melody", "ami": "AMI exercise"}

_PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0"><div data-testid="stApp"><div data-testid="stMain" style="height:100vh;overflow:auto">
<div class="st-key-backing_card_transport_row"><iframe id="card" src="/card" style="width:100%%;height:56px;border:0"></iframe></div>
<audio id="take" src="/take.wav" preload="auto"></audio>%s<div style="height:2000px"></div></div></div></body></html>"""
_PANEL = """<details open id="panel-%s" style="overflow:hidden"><summary>%s</summary><div data-testid="stLayoutWrapper"><div class="st-key-bk_panel_transport_%s" style="display:flex"><div style="display:flex;width:100%%"><iframe id="strip-%s" src="/strip/%s" style="width:100%%;height:46px;border:0"></iframe></div></div></div><div style="height:900px">music</div></details>"""

# The server's side of the card: it renders with the intent of the last command it was sent.
_SERVER = """() => { window.__sent = []; const card = document.getElementById('card').contentWindow;
  const args = { enabled: true, transport: 'stopped', consumed: '', cycle_active: false, server_playing: false };
  window.__render = (more) => { Object.assign(args, more || {}); card.postMessage({ type: 'streamlit:render', args }, '*'); };
  window.addEventListener('message', (ev) => { const d = ev.data || {}; if (d.type !== 'streamlit:setComponentValue' || !d.value) return;
    const v = d.value; window.__sent.push(v.action);
    setTimeout(() => window.__render({ transport: { play: 'playing', resume: 'playing', pause: 'paused', stop: 'stopped' }[v.action] || args.transport,
      server_playing: v.action === 'play' || v.action === 'resume', consumed: (v.session || '') + ':' + (v.nonce || '') }), window.__serverDelay || 50); });
  window.__render(); }"""
_LOOK = """() => { const a = document.getElementById('take'); const c = document.getElementById('card').contentDocument;
  const strips = {}; document.querySelectorAll('[id^="strip-"]').forEach(f => { const d = f.contentDocument, t = d.getElementById('toggle');
    strips[f.id.slice(6)] = t.disabled ? 'off' : t.getAttribute('data-mode'); });
  return { t: a.currentTime, playing: !a.paused, strips, card: c.getElementById('btn').dataset.state, cardPause: c.getElementById('pz').hidden ? '' : c.getElementById('pz').dataset.mode }; }"""


def _open(test: unittest.TestCase, body, *, width: int = 1280):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:  # pragma: no cover
        test.skipTest("playwright not installed")
    wav = _wav(BARS * BAR + 1.0)
    card = (ROOT / "backing_transport_component" / "index.html").read_text(encoding="utf-8")

    def serve(route):
        url = route.request.url
        if url.endswith(".wav"):
            rng = (route.request.headers.get("range") or "").replace("bytes=", "")
            a, _, b = rng.partition("-")
            lo, hi = int(a or 0), int(b) if b else len(wav) - 1
            route.fulfill(status=206 if rng else 200, body=wav[lo:hi + 1], headers={
                "Content-Type": "audio/wav", "Accept-Ranges": "bytes", "Content-Length": str(hi - lo + 1),
                **({"Content-Range": f"bytes {lo}-{hi}/{len(wav)}"} if rng else {})})
        elif url.endswith("/card"):
            route.fulfill(status=200, content_type="text/html", body=card)
        elif "/strip/" in url:
            route.fulfill(status=200, content_type="text/html", body=pt.strip_html(PANELS[url.rsplit("/", 1)[1]], timeline=TL, loops=LOOPS))
        else:
            route.fulfill(status=200, content_type="text/html", body=_PAGE % "".join(_PANEL % (k, v, k, k, k) for k, v in PANELS.items()))

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=["--autoplay-policy=no-user-gesture-required"])
        try:
            page = browser.new_page(viewport={"width": width, "height": 800})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route("http://panel.test/**", serve)
            page.goto("http://panel.test/")
            page.wait_for_function("() => [...document.querySelectorAll('[id^=\"strip-\"]')].every(f => f.contentWindow && f.contentWindow.__panelTransportState)")
            page.evaluate(_SERVER)
            page.wait_for_timeout(400)
            out = body(page)
            test.assertEqual(errors, [])
            return out
        finally:
            browser.close()


def _press(page, panel: str, button: str) -> None:
    page.frame_locator(f"#strip-{panel}").locator(f"#{button}").click()


def _play(page) -> None:
    """The card's Play; the take itself is started by the page the server draws."""
    page.frame_locator("#card").locator("#btn").click()
    page.wait_for_timeout(200)
    page.evaluate("() => document.getElementById('take').play()")
    page.wait_for_function("() => document.getElementById('card').contentDocument.getElementById('btn').dataset.state === 'playing'", timeout=5000)
    page.wait_for_timeout(250)


class OneTransportEverywhere(unittest.TestCase):
    def test_pause_in_one_panel_and_resume_in_another_is_one_pause_and_one_resume(self) -> None:
        def body(page):
            _play(page)
            self.assertEqual(set(page.evaluate(_LOOK)["strips"].values()), {"pause"})
            _press(page, "practice", "toggle")
            now = page.evaluate(_LOOK)                                     # at once, before any server answer
            self.assertEqual((now["playing"], now["cardPause"], set(now["strips"].values())), (False, "resume", {"resume"}))
            page.wait_for_timeout(900)
            self.assertAlmostEqual(page.evaluate(_LOOK)["t"], now["t"], delta=0.02)
            _press(page, "original", "toggle")
            page.wait_for_timeout(150)
            after = page.evaluate(_LOOK)
            self.assertEqual((after["playing"], after["cardPause"], set(after["strips"].values())), (True, "pause", {"pause"}))
            self.assertLess(after["t"] - now["t"], 0.6)                       # from the same place
            page.wait_for_timeout(600)
            self.assertEqual(page.evaluate("() => window.__sent"), ["play", "pause", "resume"])

        _open(self, body)

    def test_the_cards_own_pause_reaches_every_strip(self) -> None:
        def body(page):
            _play(page)
            page.frame_locator("#card").locator("#pz").click()
            page.wait_for_timeout(200)
            self.assertEqual(set(page.evaluate(_LOOK)["strips"].values()), {"resume"})

        _open(self, body)

    def test_a_slow_server_never_splits_the_labels(self) -> None:
        def body(page):
            _play(page)
            page.evaluate("() => { window.__serverDelay = 2500; }")
            _press(page, "ami", "toggle")
            for _ in range(18):                                                   # through the answer and past it
                page.wait_for_timeout(200)
                page.evaluate("() => window.__render()")                          # reruns with the old intent meanwhile
                now = page.evaluate(_LOOK)
                self.assertEqual((now["playing"], set(now["strips"].values())), (False, {"resume"}))

        _open(self, body)

    def test_stopped_there_is_nothing_to_control(self) -> None:
        def body(page):
            self.assertEqual(set(page.evaluate(_LOOK)["strips"].values()), {"off"})
            _play(page)
            page.frame_locator("#card").locator("#btn").click()                   # Stop
            page.wait_for_timeout(1200)
            now = page.evaluate(_LOOK)
            self.assertEqual((now["playing"], set(now["strips"].values())), (False, {"off"}))

        _open(self, body)


class BackToLoopStart(unittest.TestCase):
    def _from(self, page, at: float, panel: str) -> dict:
        page.evaluate("(t) => { document.getElementById('take').currentTime = t; }", at)
        page.wait_for_timeout(150)
        _press(page, panel, "loop")
        return page.evaluate(_LOOK)

    def test_each_panel_returns_to_the_start_of_the_loop_it_is_in(self) -> None:
        def body(page):
            _play(page)
            for panel, at, start in (("practice", 3.0, 0.0), ("original", 8.0, 6.0), ("uploaded_x", 10.0, 6.0), ("ami", 5.5, 0.0)):
                now = self._from(page, at, panel)
                self.assertTrue(now["playing"])
                self.assertTrue(start <= now["t"] < start + 0.5, (panel, at, now["t"]))

        _open(self, body)

    def test_paused_it_stays_paused_and_resume_starts_there(self) -> None:
        def body(page):
            _play(page)
            _press(page, "practice", "toggle")
            now = self._from(page, 9.0, "practice")
            self.assertEqual((now["playing"], round(now["t"], 2)), (False, 6.0))
            _press(page, "uploaded_x", "toggle")
            page.wait_for_timeout(300)
            after = page.evaluate(_LOOK)
            self.assertTrue(after["playing"] and 6.0 <= after["t"] < 6.8, after)

        _open(self, body)

    def test_the_loops_of_a_take(self) -> None:
        self.assertEqual(pt.loop_start_times(TL, 2), [0.0, 6.0])
        self.assertEqual(pt.loop_start_times(TL, 1), [0.0])                        # Full Song once: its beginning
        self.assertEqual(pt.loop_start_times([], 4), [0.0])


class KeyCycling(unittest.TestCase):
    def test_the_strips_press_the_console_and_never_change_the_key(self) -> None:
        def body(page):
            _play(page)
            page.evaluate("""() => { const a = document.getElementById('take'); a.id = 'kc-buf-0'; a.setAttribute('data-kc-sounding', 'Dm');
              document.querySelector('[data-testid="stMain"]').insertAdjacentHTML('beforeend', '<div class="st-key-backing_key_cycle_pause_btn"><button>Pause</button></div>');
              window.__log = []; window.__kcDual = { enabled: true, active: 0 }; window.__kcActiveAudio = () => a; window.__kcCyclePressPauses = () => !a.paused;
              window.__kcPressCycleTransport = () => { window.__log.push('press'); a.paused ? a.play() : a.pause(); };
              window.__kcSeekAndPlay = (t) => { window.__log.push('seek ' + t); a.currentTime = t; a.play(); };
              a.currentTime = 7.2; window.__render({ cycle_active: true }); }""")
            page.wait_for_timeout(400)
            modes = "() => [...document.querySelectorAll('[id^=\"strip-\"]')].map(f => f.contentDocument.getElementById('toggle').dataset.mode)"
            _press(page, "original", "toggle")
            page.wait_for_timeout(150)
            self.assertEqual(set(page.evaluate(modes)), {"resume"})
            # Held for a while: the card, which was not told, says "starting". Every strip still offers Resume.
            page.wait_for_timeout(1500)
            self.assertEqual(page.evaluate(_LOOK.replace("'take'", "'kc-buf-0'"))["card"], "starting")
            self.assertEqual(set(page.evaluate(_LOOK.replace("'take'", "'kc-buf-0'"))["strips"].values()), {"resume"})
            _press(page, "ami", "toggle")
            page.wait_for_timeout(150)
            self.assertEqual(set(page.evaluate(modes)), {"pause"})
            _press(page, "original", "toggle")
            page.wait_for_timeout(150)
            page.evaluate("() => { window.__log = ['press']; }")
            _press(page, "practice", "loop")
            page.wait_for_timeout(200)
            self.assertEqual(page.evaluate("() => window.__log"), ["press", "seek 6"])      # paused: the loop it was in, and it plays
            self.assertEqual(set(page.evaluate(modes)), {"pause"})
            # Playing: the sounding take only moves back, with no pause and no seek-and-play restart.
            page.evaluate("""() => { const a = document.getElementById('kc-buf-0'); a.currentTime = 8.5; window.__log = []; window.__paused = 0;
              a.addEventListener('pause', () => { window.__paused += 1; }); }""")
            page.wait_for_timeout(150)
            _press(page, "practice", "loop")
            page.wait_for_timeout(200)
            after = page.evaluate("() => [window.__log, window.__paused, document.getElementById('kc-buf-0').paused, document.getElementById('kc-buf-0').currentTime]")
            self.assertEqual(after[:3], [[], 0, False])
            self.assertTrue(6.0 <= after[3] < 6.6, after[3])
            self.assertEqual(page.evaluate("() => document.getElementById('kc-buf-0').getAttribute('data-kc-sounding')"), "Dm")
            # The Lead Sheet open: its own Loop start goes through seek-and-play (cloud 2026-12-10: silent, or the next key's
            # buffer). Playing, the strip still only moves the sounding take, and never presses the sheet's button.
            page.evaluate("""() => { document.querySelector('[data-testid="stMain"]').insertAdjacentHTML('beforeend',
                '<iframe id="sheet" style="height:40px" srcdoc="<button id=live-loop-start-btn>Loop</button>"></iframe>'); }""")
            page.wait_for_timeout(400)
            page.evaluate("""() => { const b = document.getElementById('sheet').contentDocument.getElementById('live-loop-start-btn');
                b.addEventListener('click', () => window.__log.push('sheet loop')); const a = document.getElementById('kc-buf-0');
                a.currentTime = 8.5; window.__log = []; window.__paused = 0; }""")
            page.wait_for_timeout(150)
            _press(page, "practice", "loop")
            page.wait_for_timeout(200)
            after = page.evaluate("() => [window.__log, window.__paused, document.getElementById('kc-buf-0').paused, document.getElementById('kc-buf-0').currentTime]")
            self.assertEqual(after[:3], [[], 0, False])
            self.assertTrue(6.0 <= after[3] < 6.6, after[3])

        _open(self, body)


class Close(unittest.TestCase):
    def test_it_folds_its_own_panel_only_and_the_music_goes_on(self) -> None:
        def body(page):
            _play(page)
            _press(page, "original", "close")
            page.wait_for_timeout(300)
            opened = page.evaluate("() => Object.fromEntries([...document.querySelectorAll('details')].map(d => [d.id.slice(6), d.open]))")
            self.assertEqual(opened, {"practice": True, "original": False, "uploaded_x": True, "ami": True})
            self.assertTrue(page.evaluate(_LOOK)["playing"])
            self.assertEqual(page.evaluate("() => window.__sent"), ["play"])

        _open(self, body)


class Layout(unittest.TestCase):
    def test_one_row_nothing_cut_off_on_desktop_390_and_360(self) -> None:
        look = """() => [...document.querySelectorAll('[id^="strip-"]')].map(f => { const d = f.contentDocument, b = [...d.querySelectorAll('button')];
          return { text: b.map(x => x.innerText.trim()), rows: new Set(b.map(x => Math.round(x.getBoundingClientRect().top))).size, cut: b.filter(x => x.scrollWidth > x.clientWidth + 1).map(x => x.id),
                   wide: d.documentElement.scrollWidth - d.documentElement.clientWidth, tall: Math.min(...b.map(x => x.getBoundingClientRect().height)) }; })"""
        for width in (1280, 390, 360):
            rows = _open(self, lambda page: page.evaluate(look), width=width)
            for r, name in zip(rows, PANELS.values()):
                self.assertEqual((r["rows"], r["cut"], r["wide"]), (1, [], 0), (width, r))
                self.assertGreaterEqual(r["tall"], 36)
                self.assertEqual(r["text"][2], f"Close {name}")

    def test_the_strip_stays_in_reach_while_its_panel_is_read(self) -> None:
        def body(page):
            page.evaluate("() => { document.querySelector('[data-testid=\"stMain\"]').scrollTop = 600; }")
            page.wait_for_timeout(1300)
            return page.evaluate("() => { const r = document.getElementById('strip-practice').getBoundingClientRect(); return [r.top, r.bottom]; }")

        top, bottom = _open(self, body, width=390)
        self.assertTrue(-1 <= top and bottom <= 120, (top, bottom))


class EveryPanelHasIt(unittest.TestCase):
    def test_the_four_panels_and_no_second_player(self) -> None:
        app = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        self.assertIn('_pmb_transport(st, "Practice Melody", slot="practice"', app)
        self.assertIn('_bk_om_transport(st, "Original Melody", slot="original"', app)
        self.assertIn('render_panel_transport(st, "Uploaded Melody"', (ROOT / "backing_melody_modes.py").read_text(encoding="utf-8"))
        self.assertIn('render_panel_transport(st, "AMI exercise"', (ROOT / "ami_backing_exercise.py").read_text(encoding="utf-8"))
        self.assertNotIn("<audio", pt.strip_html("x", timeline=TL, loops=1))
        for own in (".play()", ".pause()"):
            self.assertNotIn(own, pt._JS)


if __name__ == "__main__":
    unittest.main()
