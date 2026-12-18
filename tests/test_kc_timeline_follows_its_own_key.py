"""A prepared chord timeline is used only for the key it was made for.

Cloud traces 2026-12-10 (Blue Bossa, Key Cycling, Dev 11505e3f and the sync candidate alike): after a Pause / Resume
or rapid Next / Previous the Lead Sheet showed another key's chords for a whole pass -- F#m chords while Fm played, Bbm
or C#m chords under Ebm. The player re-points its next key in many places but its prepared timeline in only a few;
the hand-off at the end of a pass took the prepared timeline without asking which key it belonged to, showed it, and
stored it under the incoming key, where it stayed.

The page tests run the real bridge on a test origin with real (silent) takes.
"""
from __future__ import annotations

import json
import unittest

import backing_key_cycle as kc
from tests.test_kc_late_next_take_handoff import _END_PASS_JS, _PARENT, _cmd
from tests.test_key_cycle_pause_reports_sounding_key import _silent_wav


def _tl(chords: list[str]) -> list[dict]:
    return [{"chord": c, "start_time": i * 1.5, "end_time": (i + 1) * 1.5, "absolute_bar": i + 1, "section": "A",
             "bar_in_section": i + 1, "total_bars": 4} for i, c in enumerate(chords)]


_TL = {"Am": _tl(["Am7", "Dm7", "E7", "Am7"]), "Dm": _tl(["Dm7", "Gm7", "A7", "Dm7"]),
       "Gm": _tl(["Gm7", "Cm7", "D7", "Gm7"])}

_LOOK = """() => ({ follow: (window.__kcFollowTimeline || []).map(r => r.chord),
  byKey: Object.fromEntries(Object.entries(window.__kcTimelineByKey || {}).map(([k, v]) => [k, (v || []).map(r => r.chord)])),
  sounding: (() => { const d = window.__kcDual || {}; const a = document.getElementById(d.active === 1 ? 'kc-buf-1' : 'kc-buf-0');
    return a ? (a.getAttribute('data-kc-sounding') || '') : ''; })(),
  awaiting: String(window.__kcFollowAwaitingKey || ''),
  refused: (window.__kcPlayDiag || []).filter(r => r && r.ev === 'next_timeline_refused').map(r => [r.sounding, r.timelineKey]) })"""


def _page(test: unittest.TestCase, ops: list) -> dict:
    try:
        from playwright import sync_api
    except Exception:  # pragma: no cover - browser tooling not installed
        test.skipTest("playwright not installed")
    wav = _silent_wav(seconds=6.0)
    bridge = kc.cycle_persistent_player_bridge_html(cmd_json=json.dumps(ops[0]))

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
            page.wait_for_timeout(1800)
            for op in ops[1:]:
                if op == "end":
                    page.evaluate(_END_PASS_JS)
                    page.wait_for_timeout(1500)
                elif op == "next":                      # the console's Next, as the page presses it
                    page.evaluate("() => window.__kcSwitchPrepared(1)")
                    page.wait_for_timeout(1500)
                else:
                    page.evaluate("(c) => window.__kcApplyCmd(c)", op)
                    page.wait_for_timeout(1500)
            out = page.evaluate(_LOOK)
        finally:
            browser.close()
    test.assertEqual(errors, [], errors)
    return out


def _with_tl(c: dict, nxt_tl: list | None) -> dict:
    c = dict(c, followTimeline=_TL[c["sounding"]])
    c["nextFollowTimeline"] = nxt_tl or []
    return c


_GM_URL = "app/static/kc/gm.wav"


def _start() -> dict:
    c = _with_tl(_cmd(10, "Am", "Dm", restart=True, autoplay=True, forcePlay=True), _TL["Dm"])
    c.update(followingUrl=_GM_URL, followingSounding="Gm",
             liveUrls=["app/static/kc/am.wav", "app/static/kc/dm.wav", _GM_URL])
    return c


def _again() -> dict:
    """The server's next command while Am plays: the same neighbours, Dm's timeline prepared."""
    c = _with_tl(_cmd(10, "Am", "Dm"), _TL["Dm"])
    c.update(followingUrl=_GM_URL, followingSounding="Gm", liveUrls=_start()["liveUrls"])
    return c


class TheTimelineOfTheKeyThatSounds(unittest.TestCase):
    """Next: Dm sounds and the page points its next key at Gm itself. When Dm's pass ends, Gm's take starts.
    Gm's chords, or none until they arrive; never another key's."""

    def _gm_never_wears_dm(self, out: dict) -> None:
        self.assertEqual(out["sounding"], "Gm")
        self.assertNotEqual(out["byKey"].get("Gm", [""])[:1], ["Dm7"], out)        # what the Lead Sheet reads
        self.assertTrue(out["byKey"].get("Gm", [""])[:1] == ["Gm7"] or out["awaiting"] == "Gm", out)

    def test_the_prepared_timeline_of_the_previous_next_key_is_refused(self) -> None:
        out = _page(self, [_start(), _again(), "next", "end"])
        self._gm_never_wears_dm(out)
        self.assertIn(["Gm", "Dm"], out["refused"])

    def test_the_follow_timeline_of_another_key_is_never_transposed_into_this_one(self) -> None:
        out = _page(self, [_start(), "next", "end"])
        self._gm_never_wears_dm(out)

    def test_the_timeline_made_for_the_incoming_key_is_used(self) -> None:
        out = _page(self, [_start(), _again(), "end"])
        self.assertEqual(out["sounding"], "Dm")
        self.assertEqual(out["byKey"].get("Dm", [])[:2], ["Dm7", "Gm7"])
        self.assertEqual(out["follow"][:2], ["Dm7", "Gm7"])
        self.assertEqual(out["refused"], [])


if __name__ == "__main__":
    unittest.main()
