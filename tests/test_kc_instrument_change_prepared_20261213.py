"""Backing instruments changed while Key Cycling plays (owner 2026-12-13).

An instrument set to Off must stay Off in every later key cycle. The key sounding now finishes as it is; the keys
already prepared for the old band must not play. Browser trace kctr1 (12-13): flute Off at 689 s while D played; the
prepared Eb (old band, with flute) was promoted at the handoff 48 s later, because a prepared take's request
identity names the key and the cycle, not the band. Only the keys prepared after the change had the new band.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

import backing_key_cycle as kc

_ROOT = Path(__file__).resolve().parents[1]
_KC = (_ROOT / "backing_key_cycle.py").read_text(encoding="utf-8")
_APP = (_ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")


def _js_function(src: str, name: str) -> str:
    m = re.search(r"function " + re.escape(name) + r"\(.*?\n    \}\}\n", src, re.S)
    assert m, f"{name} not found"
    return m.group(0)


def _bag(**urls: str) -> dict:
    return {k: {"static_url": u, "signature": ("sig", k), "path": f"/tmp/{k}.wav"} for k, u in urls.items()}


class DiscardPreparedNeighborsTests(unittest.TestCase):
    def test_keeps_the_sounding_take_and_drops_every_other_prepared_key(self) -> None:
        session = {
            kc.BACKING_KEY_CYCLE_PREPARED_KEY: _bag(D="/app/static/kc/d.wav", Eb="/app/static/kc/eb.wav",
                                                    E="/app/static/kc/e.wav", Db="/app/static/kc/db.wav"),
            kc.BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY: "Eb",
            "_kc_current_static_url": "/app/static/kc/d.wav",
        }
        self.assertEqual(kc.discard_prepared_neighbors(session), 3)
        self.assertEqual(list(session[kc.BACKING_KEY_CYCLE_PREPARED_KEY]), ["D"])
        self.assertNotIn(kc.BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY, session)

    def test_the_playing_take_counts_as_sounding_too(self) -> None:
        session = {
            kc.BACKING_KEY_CYCLE_PREPARED_KEY: _bag(Eb="/u/eb.wav", E="/u/e.wav"),
            "_kc_playing_static_url": "/u/eb.wav",
        }
        kc.discard_prepared_neighbors(session)
        self.assertEqual(list(session[kc.BACKING_KEY_CYCLE_PREPARED_KEY]), ["Eb"])

    def test_nothing_prepared_changes_nothing(self) -> None:
        session = {kc.BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY: "Eb"}
        self.assertEqual(kc.discard_prepared_neighbors(session), 0)
        self.assertEqual(session, {kc.BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY: "Eb"})
        only_sounding = {kc.BACKING_KEY_CYCLE_PREPARED_KEY: _bag(D="/u/d.wav"), "_kc_current_static_url": "/u/d.wav",
                         kc.BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY: "Eb"}
        self.assertEqual(kc.discard_prepared_neighbors(only_sounding), 0)
        self.assertIn(kc.BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY, only_sounding)

    def test_dropped_takes_leave_the_live_list_the_page_is_sent(self) -> None:
        session = {
            kc.BACKING_KEY_CYCLE_PREPARED_KEY: _bag(D="/u/d.wav", Eb="/u/eb.wav", E="/u/e.wav"),
            "_kc_current_static_url": "/u/d.wav",
        }
        self.assertIn("/u/eb.wav", kc._kc_live_static_urls(session))
        kc.discard_prepared_neighbors(session)
        live = kc._kc_live_static_urls(session)
        self.assertIn("/u/d.wav", live)
        self.assertNotIn("/u/eb.wav", live)
        self.assertNotIn("/u/e.wav", live)


class AppHookContractTests(unittest.TestCase):
    def test_an_instrument_change_while_cycling_drops_the_old_bands_prepared_keys(self) -> None:
        body = _APP[_APP.index("def _backing_instruments_changed("):]
        body = body[: body.index("\ndef ", 10)]
        active = body[body.index("if is_cycle_active(st.session_state):"):]
        active = active[: active.index("return")]
        self.assertIn("discard_prepared_neighbors(st.session_state)", active)
        # The sounding take is left alone: no cache invalidation / regen before that return.
        self.assertNotIn("invalidate_backing_cache", active)
        # Both the per-instrument change and Restore Defaults go through this hook.
        self.assertIn("_backing_instruments_changed()", _APP)
        self.assertIn('_backing_instruments_changed(reason="backing_instruments_restore")', _APP)


class PageForgetsUnlistedNeighborContractTests(unittest.TestCase):
    def test_a_neighbor_the_server_no_longer_lists_is_forgotten(self) -> None:
        note = _js_function(_KC, "noteCmdNeighbors")
        live = note[note.index("if (Array.isArray(cmd.liveUrls)) {{\n          parentWin.__kcLiveUrls"):]
        live = live[: live.index("retireUnlistedParked();")]
        for url, key in (("nextUrl", "nextSounding"), ("followingUrl", "followingSounding"),
                         ("aheadUrl", "aheadSounding"), ("prevUrl", "prevSounding")):
            self.assertIn(f"['{url}', '{key}']", live)
        self.assertIn("!kcUrlIsLive(state[p[0]])", live)
        self.assertIn("state[p[0]] = '';", live)
        self.assertIn("state[p[1]] = '';", live)

    def test_with_no_next_take_the_pass_end_waits_for_the_new_one(self) -> None:
        # The existing late-take wait: an idle take that is not live is refused, and the page asks for the next take.
        self.assertIn("kcUrlKeyOf(idleUrl) === expectS && kcUrlIsLive(idleUrl)", _KC)
        self.assertIn("requestNextTake(attempt);", _KC)


if __name__ == "__main__":
    unittest.main()
