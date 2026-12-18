"""Next / Previous to a key that is not ready yet: the key that sounds keeps sounding until the new one is ready.

User decision 2026-12-11: "When I press Next or Previous and the requested key's audio is not ready, KEEP THE OLD KEY
PLAYING until the new key is ready. Do not abruptly silence the music just because preparation is incomplete." with:
the press acknowledged at once; the console, Lead Sheet and Practice Melody keep showing the key that sounds; the
requested key shown as preparing, never as sounding; one coordinated handoff, never two takes at once; Pause and Stop
first; the latest press wins; paused stays silent; and an old take that ends on its own is not looped -- it does not
move the cycle on either, the musician asked for another key.

It used to silence everything at the press: 10-17 s without music after a Next on a cold key (cloud and laptop runs
2026-12-10/11). The page tests run the real bridge on a test origin with real (silent) takes.
"""
from __future__ import annotations

import unittest

import json
from types import SimpleNamespace

import tests.test_key_cycle_pause_reports_sounding_key as _P
from tests.test_key_cycle_pause_reports_sounding_key import _FINISH_ACTIVE_JS, _HEARD_JS, _kc_cmd, _run_stop_race

# The helpers of the existing cold-key tests, copied into a plain namespace (a TestCase bound to a module name here
# would be collected and run a second time).
_W = SimpleNamespace(**{k: getattr(_P.AColdKeyWaitIsNotAPause, k)
                        for k in ("_WAIT", "_COLD_NEXT", "_STATE", "_PRESS", "_CARD", "_APPLY_AFTER_FIRST_NAV")})
_WAIT = _W._WAIT
# A minimal Key Cycling console in the page, as the app renders it (sequence and labels in its data attributes).
_CONSOLE = """() => { const b = document.createElement('div'); b.className = 'ui-key-cycle-playbar kc-console';
  b.setAttribute('data-seq', 'Gm,Cm,Fm,Bbm,Ebm');
  b.setAttribute('data-kc-labels', JSON.stringify(['G minor', 'C minor', 'F minor', 'B♭ minor', 'E♭ minor']));
  document.body.appendChild(b); return true; }"""
_NOTE = """() => { const n = document.querySelector('.kc-console .kc-preparing-note');
  return n ? [n.getAttribute('data-kc-preparing'), n.textContent] : null; }"""
# What is heard, every 50 ms for ``ms``: the handoff must never sound two takes.
_WATCH = """async () => { const seen = []; const t0 = performance.now();
  while (performance.now() - t0 < %d) {
    const h = [...document.querySelectorAll('audio[id^="kc-"]')].filter(x => !x.paused && !x.ended && !x.muted
      && Number(x.volume) > 0.01).map(x => String(x.src || x.currentSrc || '').split('/').pop());
    seen.push(h.join('+')); await new Promise(r => setTimeout(r, 50)); }
  return seen; }"""


def _start_cmd(key: str, epoch: int, consumed: str = "tok-play") -> dict:
    return _kc_cmd(epoch, key, restart=True, autoplay=True, forcePlay=True, transportConsumed=consumed,
                   ackedSwitchSeq=9e15)


def _cold(target: str, seq: int) -> str:
    return _W._COLD_NEXT % (target, seq, target, seq)


class TheOldKeyPlaysOnWhileTheNewOneIsPrepared(unittest.TestCase):
    def _run(self, ops: list, *, with_console: bool = False) -> list:
        head = [("cmd", _kc_cmd(10, "Gm", restart=True, autoplay=True, forcePlay=True, transportConsumed="tok-play")),
                ("eval", _WAIT % 2500)]
        if with_console:
            head.append(("eval", _CONSOLE))
        return [s["eval"] for s in _run_stop_race(self, head + ops) if "eval" in s]

    def test_the_press_keeps_the_old_key_and_still_asks_for_the_new_one(self) -> None:
        got = self._run([("eval", _cold("Cm", 7)), ("eval", _WAIT % 1500), ("eval", _HEARD_JS), ("eval", _W._STATE)])
        self.assertEqual(got[-4], "cold", got)
        self.assertEqual(got[-2]["heard"], ["gm.wav"], got[-2])          # Gm still sounds
        st = got[-1]
        self.assertEqual(st["nav"], ["Cm"], st)                           # the Next reached the server
        self.assertEqual((st["activeKey"], st["up"], st["label"]), ("Gm", False, "Pause"), st)

    def test_the_console_says_preparing_and_names_the_key_that_sounds(self) -> None:
        got = self._run([("eval", _cold("Cm", 7)), ("eval", _WAIT % 600), ("eval", _NOTE),
                         ("cmd", _start_cmd("Cm", 11)), ("eval", _WAIT % 1500), ("eval", _NOTE)], with_console=True)
        waiting, after = got[-3], got[-1]
        self.assertEqual(waiting[0], "Cm", waiting)
        self.assertIn("Preparing C minor", waiting[1])
        self.assertIn("G minor plays", waiting[1])
        self.assertIsNone(after, after)                                   # gone once C minor sounds

    def test_one_handoff_when_the_new_key_is_ready(self) -> None:
        got = self._run([("eval", _cold("Cm", 7)), ("eval", _WAIT % 1500),
                         ("cmd", _start_cmd("Cm", 11)), ("eval", _WATCH % 2500), ("eval", _W._STATE)])
        seen, st = got[-2], got[-1]
        self.assertFalse([s for s in seen if "+" in s], seen)             # never two takes
        self.assertEqual(seen[-1], "cm.wav", seen)
        self.assertEqual(st["activeKey"], "Cm", st)
        self.assertLess(st["activeCt"], 4.5, st)                          # from its first chord (2.5 s watched)

    def test_the_old_key_ending_on_its_own_does_not_move_the_cycle_on(self) -> None:
        # Cm, the natural next key, is ready; the musician asked for Fm, which is not.
        got = [s["eval"] for s in _run_stop_race(self, [
            ("cmd", _kc_cmd(10, "Gm", "Cm", restart=True, autoplay=True, forcePlay=True, transportConsumed="tok-play")),
            ("eval", _WAIT % 2500), ("eval", _cold("Fm", 7)), ("eval", _WAIT % 800), ("eval", _HEARD_JS),
            ("eval", _FINISH_ACTIVE_JS), ("eval", _WAIT % 1500), ("eval", _HEARD_JS),
            ("cmd", _start_cmd("Fm", 11)), ("eval", _WAIT % 1500), ("eval", _HEARD_JS)]) if "eval" in s]
        self.assertEqual(got[-6]["heard"], ["gm.wav"], got[-6])           # Gm plays on while Fm is prepared
        self.assertEqual(got[-3]["heard"], [], got[-3])                   # Gm ended: no Cm, no second Gm
        self.assertEqual(got[-1]["heard"], ["fm.wav"], got[-1])           # then the key that was asked for

    def test_pause_while_preparing_silences_and_the_new_key_waits_for_resume(self) -> None:
        got = self._run([("eval", _cold("Cm", 7)), ("eval", _WAIT % 800), ("eval", _W._PRESS),
                         ("eval", _W._CARD % ("paused", "tok-pause")), ("eval", _WAIT % 400), ("eval", _HEARD_JS),
                         ("cmd", _start_cmd("Cm", 11)), ("eval", _WAIT % 1500), ("eval", _HEARD_JS)])
        self.assertEqual(got[-3]["heard"], [], got[-3])
        self.assertEqual(got[-1]["heard"], [], got[-1])

    def test_stop_while_preparing_silences_and_nothing_starts_after_it(self) -> None:
        got = [s for s in _run_stop_race(self, [
            ("cmd", _kc_cmd(10, "Gm", restart=True, autoplay=True, forcePlay=True, transportConsumed="tok-play")),
            ("eval", _WAIT % 2500), ("eval", _cold("Cm", 7)), ("eval", _WAIT % 800), "stop",
            ("eval", _WAIT % 300), ("eval", _HEARD_JS),
            ("cmd", _kc_cmd(11, "Cm", restart=True, autoplay=True, ackedSwitchSeq=9e15)),
            ("eval", _WAIT % 1500), ("eval", _HEARD_JS)])]
        evals = [s["eval"] for s in got if "eval" in s]
        self.assertEqual(evals[-3]["heard"], [], evals[-3])
        self.assertEqual(evals[-1]["heard"], [], evals[-1])

    def test_the_latest_press_wins_over_an_older_preparation(self) -> None:
        got = self._run([("eval", _cold("Cm", 7)), ("eval", _WAIT % 400), ("eval", _cold("Fm", 8)),
                         ("eval", _WAIT % 600), ("eval", _HEARD_JS),
                         # Cm's start, built before the server saw the second press: it acknowledges the first only.
                         ("eval", _W._APPLY_AFTER_FIRST_NAV % json.dumps(_kc_cmd(
                             11, "Cm", restart=True, autoplay=True, forcePlay=True, transportConsumed="tok-play"))),
                         ("eval", _WAIT % 1000), ("eval", _HEARD_JS),
                         ("cmd", _start_cmd("Fm", 12)), ("eval", _WAIT % 1500), ("eval", _HEARD_JS)])
        self.assertEqual(got[-6]["heard"], ["gm.wav"], got[-6])           # still the key that sounded
        self.assertGreater(got[-5], 0, got)                               # (the late start acknowledged press 1 only)
        self.assertEqual(got[-3]["heard"], ["gm.wav"], got[-3])           # Cm's late start is not taken
        self.assertEqual(got[-1]["heard"], ["fm.wav"], got[-1])


if __name__ == "__main__":
    unittest.main()
