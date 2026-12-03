"""Karaoke: the same performed take keeps the same player HTML across reruns (user contract 2026-12-03).

Browser run 2026-12-03 (candidate 0e5d05b7): after a card Pause the performance frame was still re-created -
Backing's loop count fell back to 2 on the Pause rerun while the take was made with 1, so the timeline and the
HTML changed - and the new player, keeping the take's frozen autoplay / count-in, played by itself ~7 s later.

Backing Claude's conditions: one slot, static-URL audio only, a size cap; the key covers what the panel SHOWS
(instrument, written key / transposition, Practice Key, lyrics); never held across restart-on-Resume, Stop/Play
or a new take. Regular Backing is untouched.
"""

from __future__ import annotations

import unittest
from pathlib import Path

import karaoke_mode as km
from backing_transport_intent import begin_playback, note_playback_settings_changed, pause_playback

ROOT = Path(__file__).resolve().parent.parent
KEYS = ("C", "D", "Eb", "F", "G")
TAKE = "app/static/kc/take-3.wav|7|gen-3"
SHOWN = ("Voice", "Eb", "Eb", 0, "", False, "Song 3", True, "[]", "{'Verse': {}}", "#fff", True, 4)


def _set(at: int = 2) -> dict:
    ss: dict = {"instrument": "Voice"}
    for i, key in enumerate(KEYS):
        km.add_to_queue(ss, f"Pop\x1fSong {i + 1}", title=f"Song {i + 1}", artist="Synthetic",
                        practice_key=key, bpm=90, play_count=2 if i == 2 else 1)
    km.start_session(ss)
    for _ in range(at):
        km.advance_session(ss, skip_repeats=True)
    begin_playback(ss, reason="test")
    return ss


def _hold(ss, html, *, take=TAKE, static=True, shown=SHOWN):
    return km.hold_performed_take_html(ss, html, take=take, static_audio=static, shown=shown)


class SameTakeSameHtml(unittest.TestCase):
    def test_pause_and_resume_reruns_get_the_first_html(self):
        ss = _set()
        self.assertEqual(_hold(ss, "<loops=1>"), "<loops=1>")
        pause_playback(ss, reason="test")
        self.assertEqual(_hold(ss, "<loops=2>"), "<loops=1>", "the Pause rerun keeps the mounted HTML")
        begin_playback(ss, reason="test")
        self.assertEqual(_hold(ss, "<loops=2>"), "<loops=1>", "and so does the Resume rerun")

    def test_one_slot_only(self):
        ss = _set()
        _hold(ss, "<a>")
        _hold(ss, "<b>", take="app/static/kc/other.wav|8|gen-4")
        held = ss[km.KARAOKE_HELD_TAKE_HTML_KEY]
        self.assertIsInstance(held, dict)
        self.assertEqual(held["html"], "<b>")


class AnythingNewRenders(unittest.TestCase):
    def test_a_new_take_stop_play_or_generation(self):
        ss = _set()
        _hold(ss, "<old>")
        self.assertEqual(_hold(ss, "<new>", take="app/static/kc/take-3.wav|8|gen-3"), "<new>")

    def test_what_the_panel_shows(self):
        for i in range(len(SHOWN)):
            ss = _set()
            _hold(ss, "<old>")
            shown = list(SHOWN)
            shown[i] = "changed" if not isinstance(SHOWN[i], (bool, int)) else (not SHOWN[i] if isinstance(SHOWN[i], bool) else SHOWN[i] + 1)
            self.assertEqual(_hold(ss, "<new>", shown=tuple(shown)), "<new>", f"shown[{i}]")

    def test_next_previous_and_the_repeats_next_play(self):
        ss = _set()
        _hold(ss, "<song3-play1>")
        self.assertTrue(km.advance_session(ss))          # Repeat x2: its second play
        self.assertEqual(_hold(ss, "<song3-play2>"), "<song3-play2>")
        km.advance_session(ss, skip_repeats=True)        # Next
        self.assertEqual(_hold(ss, "<song4>"), "<song4>")
        km.regress_session(ss)                           # Previous
        self.assertEqual(_hold(ss, "<song3-again>"), "<song3-again>")

    def test_a_retune_of_the_sung_entry(self):
        ss = _set()
        _hold(ss, "<Eb>")
        entry = km.current_session_entry(ss)
        before = km.performed_take_identity(ss)
        km.retune_now_singing_entry(ss, "F")
        self.assertNotEqual(km.performed_take_identity(ss), before, entry)
        self.assertEqual(_hold(ss, "<F>"), "<F>")

    def test_a_setting_changed_while_paused_restarts(self):
        ss = _set()
        _hold(ss, "<old>")
        pause_playback(ss, reason="test")
        note_playback_settings_changed(ss, reason="test")
        self.assertEqual(_hold(ss, "<new>"), "<new>")
        self.assertNotIn(km.KARAOKE_HELD_TAKE_HTML_KEY, ss)

    def test_end_set_drops_the_slot(self):
        from karaoke_ui import end_karaoke_set

        ss = _set()
        _hold(ss, "<old>")
        end_karaoke_set(ss)
        self.assertNotIn(km.KARAOKE_HELD_TAKE_HTML_KEY, ss)
        self.assertEqual(_hold(ss, "<new>"), "<new>")


class NeverHeld(unittest.TestCase):
    def test_inline_audio(self):
        ss = _set()
        _hold(ss, "<a>", static=False)
        self.assertEqual(_hold(ss, "<b>", static=False), "<b>")
        self.assertNotIn(km.KARAOKE_HELD_TAKE_HTML_KEY, ss)

    def test_oversized(self):
        ss = _set()
        big = "x" * (km.KARAOKE_HELD_TAKE_HTML_MAX + 1)
        self.assertIs(_hold(ss, big), big)
        self.assertNotIn(km.KARAOKE_HELD_TAKE_HTML_KEY, ss)

    def test_regular_backing(self):
        ss: dict = {"instrument": "Piano"}
        begin_playback(ss, reason="test")
        self.assertEqual(_hold(ss, "<a>"), "<a>")
        self.assertEqual(_hold(ss, "<b>"), "<b>")
        self.assertNotIn(km.KARAOKE_HELD_TAKE_HTML_KEY, ss)


class LyricTextIsTheInput(unittest.TestCase):
    """held_take trace 2026-12-03: the panel object moved on the Pause rerun (its chord lists follow the loop
    count); the take, entry and every other part were unchanged. The key uses the words, not the panel."""

    PANEL = {"Verse": {"lyrics": ["one", "two"], "chords": ["F", "Dm"]}, "Bridge": {"lyrics": [], "chords": ["Bb"]}}

    def test_chord_lists_do_not_move_the_key(self):
        drifted = {"Verse": {"lyrics": ["one", "two"], "chords": ["F", "Dm", "F", "Dm"]},
                   "Bridge": {"lyrics": [], "chords": ["Bb", "Bb"]}}
        self.assertEqual(km.held_take_lyric_text(self.PANEL), km.held_take_lyric_text(drifted))

    def test_a_changed_word_does(self):
        edited = {"Verse": {"lyrics": ["one", "TWO"], "chords": ["F", "Dm"]}}
        self.assertNotEqual(km.held_take_lyric_text(self.PANEL), km.held_take_lyric_text(edited))

    def test_cycle_lyrics_count(self):
        a = {"Verse": {"lyrics": ["x"], "lyrics_by_key": {"F": ["x F"]}}}
        b = {"Verse": {"lyrics": ["x"], "lyrics_by_key": {"F": ["x G"]}}}
        self.assertNotEqual(km.held_take_lyric_text(a), km.held_take_lyric_text(b))

    def test_no_panel(self):
        self.assertEqual(km.held_take_lyric_text(None), ())
        self.assertEqual(km.held_take_lyric_text({"Performance": {"lyrics": [], "chords": ["C"]}}), ())


class AppWiring(unittest.TestCase):
    def test_the_key_uses_the_lyric_text_and_show_chords_not_the_panel(self):
        src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        j = src.index("km.hold_performed_take_html(")
        block = src[j - 1600:j]
        self.assertIn("km.held_take_lyric_text(_karaoke_lyric_panel)", block)
        self.assertIn("bool(_karaoke_show_chords)", block)
        self.assertNotIn("repr(_karaoke_lyric_panel)", block)

    def test_the_performance_mount_uses_the_hold(self):
        src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        i = src.index("_kr_component_html = live_follow_along_component_html(")
        j = src.index("km.hold_performed_take_html(", i)
        k = src.index("components.html(\n                    _kr_component_html", j)
        self.assertLess(i, j)
        self.assertLess(j, k)
        block = src[j - 1500:j + 1400]
        self.assertIn("if _karaoke_engaged:", block)
        self.assertIn("static_audio=bool(_ls_url)", block)
        self.assertIn("take=str(_ls_take or \"\")", block)
        for shown in ("instrument", "display_key", "_fa_display_semis", "_fa_reading_key", "_karaoke_lyric_panel"):
            self.assertIn(shown, block)


if __name__ == "__main__":
    unittest.main()
