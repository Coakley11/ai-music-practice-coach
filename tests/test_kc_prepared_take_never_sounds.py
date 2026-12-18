"""A take that is being prepared never sounds; only the take the musician hears plays.

Cloud traces 2026-12-10 (Blue Bossa, Key Cycling, both Dev 11505e3f and the sync candidate): every one of the 19
overlaps whose elements were recorded was a kc-prep-* element -- the next key, from 0:00, at full volume -- sounding
over the playing take, mostly 9-15 s after the last press, with no play() call. Elements swap ids: a buffer that once
played (and was given autoplay and unmute then) lives on as a preparation slot, and arming it with a new take made the
browser start it by itself. The one-take-at-a-time check looked at the two buffers only.

The page tests run the real bridge on a test origin with real (silent) takes.
"""
from __future__ import annotations

import json
import unittest

import backing_key_cycle as kc
from tests.test_kc_late_next_take_handoff import _PARENT, _cmd
from tests.test_key_cycle_pause_reports_sounding_key import _silent_wav

_SEQ = ["Am", "Dm", "Gm", "Cm", "Fm", "Bbm"]
_URL = {k: f"app/static/kc/{k.lower()}.wav" for k in _SEQ}


def _with_neighbours(epoch: int, cur: str, nxt: str, fol: str, ahead: str, **extra) -> dict:
    c = _cmd(epoch, cur, nxt, **extra)
    c.update(followingUrl=_URL[fol], followingSounding=fol, aheadUrl=_URL[ahead], aheadSounding=ahead)
    c["liveUrls"] = [_URL[k] for k in (cur, nxt, fol, ahead)]
    return c


_AUDIBLE = """() => [...document.querySelectorAll('audio[id^="kc-"]')]
  .filter(a => !a.paused && !a.ended && !a.muted && a.volume > 0.01)
  .map(a => [a.id, String(a.getAttribute('data-kc-url') || '').split('/').pop()])"""


def _page(test: unittest.TestCase, body) -> None:
    try:
        from playwright import sync_api
    except Exception:  # pragma: no cover - browser tooling not installed
        test.skipTest("playwright not installed")
    wav = _silent_wav(seconds=8.0)
    start = _with_neighbours(10, "Am", "Dm", "Gm", "Cm", restart=True, autoplay=True, forcePlay=True)
    bridge = kc.cycle_persistent_player_bridge_html(cmd_json=json.dumps(start))

    def handle(route):
        if route.request.url.endswith(".wav"):
            rng = (route.request.headers.get("range") or "").replace("bytes=", "")
            if rng:
                a, _, b = rng.partition("-")
                lo = int(a or 0)
                hi = int(b) if b else len(wav) - 1
                route.fulfill(status=206, body=wav[lo:hi + 1], headers={
                    "Content-Type": "audio/wav", "Accept-Ranges": "bytes",
                    "Content-Range": f"bytes {lo}-{hi}/{len(wav)}", "Content-Length": str(hi - lo + 1)})
            else:
                route.fulfill(status=200, body=wav, headers={"Content-Type": "audio/wav", "Accept-Ranges": "bytes",
                                                             "Content-Length": str(len(wav))})
        else:
            route.fulfill(status=200, content_type="text/html", body=_PARENT)

    errors: list = []
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--autoplay-policy=no-user-gesture-required"])
        try:
            page = browser.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route("http://kc.test/**", handle)
            page.goto("http://kc.test/app/")
            page.evaluate("(html) => { document.getElementById('kc-bridge').srcdoc = html; }", bridge)
            page.wait_for_function("() => typeof window.__kcApplyCmd === 'function'", timeout=15000)
            page.wait_for_timeout(2000)
            test.assertEqual(page.evaluate(_AUDIBLE), [["kc-buf-0", "am.wav"]])     # Am plays, alone
            body(page)
        finally:
            browser.close()
    test.assertEqual(errors, [], errors)


class APreparedTakeNeverStartsByItself(unittest.TestCase):
    def test_re_arming_a_slot_that_once_played_keeps_it_silent(self) -> None:
        def body(page):
            # What a buffer that played carries into its life as a preparation slot (play retry / kick / handoff).
            page.evaluate("""() => { const p = document.getElementById('kc-prep-follow');
                p.autoplay = true; p.muted = false; p.volume = 1; }""")
            # The server's next command moves the following key on: the slot is armed with Cm's take.
            page.evaluate("(c) => window.__kcApplyCmd(c)", _with_neighbours(10, "Am", "Dm", "Cm", "Fm"))
            page.wait_for_timeout(2000)
            slot = page.evaluate("""() => { const p = document.getElementById('kc-prep-follow');
                return [String(p.getAttribute('data-kc-url') || '').split('/').pop(), p.paused, p.autoplay]; }""")
            self.assertEqual(slot[0], "cm.wav")                                      # it was re-armed
            self.assertEqual(page.evaluate(_AUDIBLE), [["kc-buf-0", "am.wav"]])      # and Am is still the only take heard
            self.assertEqual(slot[1:], [True, False])                                 # paused, no autoplay left

        _page(self, body)


class OnlyTheHeardTakeSounds(unittest.TestCase):
    def test_a_preparation_take_that_starts_beside_the_playing_one_is_silenced(self) -> None:
        def body(page):
            # However it got started: the next key sounding over the playing one.
            page.evaluate("""async () => { const p = document.getElementById('kc-prep-next');
                p.muted = false; p.volume = 1; try { await p.play(); } catch (e) {} }""")
            page.wait_for_timeout(1200)
            self.assertEqual(page.evaluate(_AUDIBLE), [["kc-buf-0", "am.wav"]])
            diag = page.evaluate("() => (window.__kcPlayDiag || []).filter(r => r && r.ev === 'stray_take_silenced')"
                                 ".map(r => [r.id, r.why])")
            self.assertIn(["kc-prep-next", "tick"], diag)

        _page(self, body)

    def test_the_playing_take_itself_is_never_touched(self) -> None:
        def body(page):
            t0 = page.evaluate("() => document.getElementById('kc-buf-0').currentTime")
            page.wait_for_timeout(1500)
            a = page.evaluate("() => { const a = document.getElementById('kc-buf-0'); return [a.paused, a.muted, a.currentTime]; }")
            self.assertEqual(a[:2], [False, False])
            self.assertGreater(a[2], t0 + 1.0)

        _page(self, body)


if __name__ == "__main__":
    unittest.main()
