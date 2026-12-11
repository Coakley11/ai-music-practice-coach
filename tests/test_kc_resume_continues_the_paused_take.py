"""Resume continues the take that was paused: that key, from that place, on one press, and nothing else sounds.

Cloud runs 2026-12-10 (full app, Key Cycling, panel strips and console): Resume sometimes continued from the held
place in the NEXT key, and the server then moved on to it; at other times it needed a second press. Page tests
2026-12-11 on Dev showed why:
* Resume (the console's and the Lead Sheet's seek-and-play alike) unmuted BOTH buffers. Pause moves both to the held
  time, and the idle one -- the next key -- is often playing muted to warm up: at Resume both keys sounded at the
  held place, the next one too (Gm+Cm at 3.4 s). On a busy page that lasts long enough for the next key to be taken
  for the one heard.
* Seek-and-play's follow-up kicks re-seeked the take to the start point whenever it had moved 0.35 s on: the first
  half second played three times. Two of its timers also ignored a Pause made in the meantime.

The page tests run the real bridge on a test origin with real (silent) takes.
"""
from __future__ import annotations

import unittest
from types import SimpleNamespace

import tests.test_key_cycle_pause_reports_sounding_key as _P
from tests.test_key_cycle_pause_reports_sounding_key import _HEARD_JS, _kc_cmd, _run_stop_race

_W = SimpleNamespace(**{k: getattr(_P.AColdKeyWaitIsNotAPause, k) for k in ("_WAIT", "_PRESS", "_CARD", "_STATE")})
_WAIT = _W._WAIT
# The idle buffer warming up muted, as the player decodes the next take ahead.
_WARM = """async () => { const d = window.__kcDual; const idle = document.getElementById(d.active === 1 ? 'kc-buf-0' : 'kc-buf-1');
  idle.muted = true; idle.volume = 0; try { await idle.play(); } catch (e) {} return !idle.paused; }"""
# Every 50 ms for ``ms``: each audible take with its position.
_WATCH = """async () => { const seen = []; const t0 = performance.now();
  while (performance.now() - t0 < %d) { seen.push([...document.querySelectorAll('audio[id^="kc-"]')].filter(x => !x.paused
    && !x.ended && !x.muted && Number(x.volume) > 0.01).map(x => [String(x.src).split('/').pop(), Number(x.currentTime)]));
    await new Promise(r => setTimeout(r, 50)); }
  return seen; }"""
_CONSOLE_RESUME = [("eval", _W._PRESS), ("eval", _W._CARD % ("playing", "tok-resume"))]
_SHEET_RESUME = [("eval", "() => { window.__kcSeekAndPlay(window.__kcLastPauseT); return true; }")]


def _paused_gm_with_cm_ready() -> list:
    return [("cmd", _kc_cmd(10, "Gm", "Cm", restart=True, autoplay=True, forcePlay=True, transportConsumed="tok-play")),
            ("eval", _WAIT % 2500), ("eval", "() => { window.__backingTransportState = {transport: 'playing'}; return true; }"),
            ("eval", _W._PRESS), ("eval", _W._CARD % ("paused", "tok-pause")), ("eval", _WAIT % 600),
            ("eval", "() => window.__kcLastPauseT")]


class ResumeSoundsOnlyThePausedTake(unittest.TestCase):
    def _watch_after(self, resume: list, *, warm: bool = True) -> tuple:
        ops = _paused_gm_with_cm_ready() + ([("eval", _WARM)] if warm else []) + resume + [("eval", _WATCH % 2500)]
        got = [s["eval"] for s in _run_stop_race(self, ops) if "eval" in s]
        held = got[5]
        return held, got[-1]

    def _assert_one_take_from_the_held_place(self, held: float, seen: list) -> None:
        self.assertFalse([s for s in seen if len(s) > 1], seen[:6])                       # never two takes
        heard = [s[0] for s in seen if s]
        self.assertTrue(heard, seen[:6])                                                   # one press: it sounds
        self.assertEqual({k for k, _t in heard}, {"gm.wav"}, heard[:6])                  # the paused key
        self.assertLess(abs(heard[0][1] - held), 0.4, (held, heard[:3]))                # from the held place

    def test_the_console_resume_never_sounds_the_warming_next_take(self) -> None:
        held, seen = self._watch_after(_CONSOLE_RESUME)
        self._assert_one_take_from_the_held_place(held, seen)

    def test_the_lead_sheet_resume_never_sounds_the_warming_next_take(self) -> None:
        held, seen = self._watch_after(_SHEET_RESUME)
        self._assert_one_take_from_the_held_place(held, seen)

    def test_seek_and_play_plays_on_from_its_place_without_jumping_back(self) -> None:
        _held, seen = self._watch_after(_SHEET_RESUME, warm=False)
        times = [s[0][1] for s in seen if s]
        jumps = [(a, b) for a, b in zip(times, times[1:]) if b < a - 0.05]
        self.assertEqual(jumps, [], times)


class APauseRightAfterASeekHolds(unittest.TestCase):
    def test_a_pause_150_ms_after_seek_and_play_is_not_undone(self) -> None:
        ops = _paused_gm_with_cm_ready() + _SHEET_RESUME + [
            ("eval", _WAIT % 150), ("eval", _W._PRESS), ("eval", _W._CARD % ("paused", "tok-pause2")),
            ("eval", _WAIT % 2500), ("eval", _HEARD_JS)]
        got = [s["eval"] for s in _run_stop_race(self, ops) if "eval" in s]
        self.assertEqual(got[-1]["heard"], [], got[-1])


if __name__ == "__main__":
    unittest.main()
