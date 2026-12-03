"""The user's Karaoke set playback contract (2026-12-02), as regression tests.

A Karaoke set is a continuous playlist; the controls act on the CURRENT song:
* Stop stops the current song, cancels pending countdown / auto-advance, and KEEPS that song selected.
* Play after Stop restarts that song and the set continues automatically through the rest.
* A natural end advances with the next song's own key / tempo / Repeat; the FINAL song's end stops and
  shows the set is complete - nothing repeats the set.
* Only End Karaoke Set returns to song 1; it never deletes the saved setlist.
* A reload without End Set keeps the selected song (the position is saved when it changes, restored by
  the entry it names) and does not start playback.
Synthetic ten-song setlist; no app, browser or network.
"""

from __future__ import annotations

import copy
import unittest
from pathlib import Path

import karaoke_mode as km

ROOT = Path(__file__).resolve().parent.parent
KEYS = ("C", "D", "Eb", "F", "G", "A", "Bb", "E", "Ab", "B")


def _ten_song_set() -> dict:
    ss: dict = {"instrument": "Voice"}
    for i in range(10):
        km.add_to_queue(ss, f"Pop\x1fSong {i + 1}", title=f"Song {i + 1}", artist="Synthetic",
                        practice_key=KEYS[i], bpm=80 + 5 * i, play_count=1 + (i % 2))
    km.start_session(ss)
    return ss


def _title(ss: dict) -> str:
    return str((km.current_session_entry(ss) or {}).get("title") or "")


def _go_to(ss: dict, n: int) -> None:
    while _title(ss) != f"Song {n}":
        assert km.advance_session(ss, skip_repeats=True), "ran off the end"


class StopKeepsTheCurrentSong(unittest.TestCase):
    def test_on_song_6_stop_stays_on_6_and_cancels_everything_pending(self):
        ss = _ten_song_set()
        _go_to(ss, 6)
        ss[km.PENDING_KARAOKE_ADVANCE_KEY] = True       # an advance was queued
        ss[km.KARAOKE_SONG_ENDED_KEY] = True            # an ended marker arrived
        ss[km.KARAOKE_TRANSITION_LABEL_KEY] = "Now Singing: Song 7"
        km.stop_set_playback_keep_entry(ss)
        self.assertEqual(_title(ss), "Song 6")
        self.assertTrue(km.is_karaoke_session_active(ss))
        for key in (km.PENDING_KARAOKE_AUTO_GENERATE_KEY, km.PENDING_KARAOKE_ADVANCE_KEY,
                    km.KARAOKE_SONG_ENDED_KEY, km.KARAOKE_TRANSITION_LABEL_KEY):
            self.assertNotIn(key, ss, key)

    def test_play_after_stop_continues_6_then_7_8_9_10(self):
        ss = _ten_song_set()
        _go_to(ss, 6)
        km.stop_set_playback_keep_entry(ss)
        heard = [_title(ss)]
        while km.advance_session(ss, skip_repeats=True):
            heard.append(_title(ss))
        self.assertEqual(heard, ["Song 6", "Song 7", "Song 8", "Song 9", "Song 10"])

    def test_the_app_stop_handler_keeps_the_song(self):
        app = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        start = app.index("def _stop_backing_playback(")
        body = app[start:app.index("\ndef ", start + 10)]
        self.assertIn("km.stop_set_playback_keep_entry(st.session_state)", body)
        self.assertNotIn("rewind_session_to_first_entry", body)


class NaturalAdvanceAndTheFinalSong(unittest.TestCase):
    def test_each_song_brings_its_own_key_tempo_and_repeat(self):
        ss = _ten_song_set()
        for i in range(10):
            entry = km.current_session_entry(ss) or {}
            self.assertEqual(entry.get("practice_key"), KEYS[i])
            self.assertEqual(int(entry.get("bpm") or 0), 80 + 5 * i)
            self.assertEqual(int(entry.get("play_count") or 0), 1 + (i % 2))
            self.assertEqual(int(ss.get(km.KARAOKE_ENTRY_PLAYS_LEFT_KEY) or 0), 1 + (i % 2), "own Repeat")
            if i < 9:
                self.assertTrue(km.advance_session(ss, skip_repeats=True))

    def test_the_final_song_ends_the_performance_without_repeating_the_set(self):
        ss = _ten_song_set()
        _go_to(ss, 10)
        # Song 10 has Repeat 2: its second play comes first, then the set is complete.
        self.assertEqual(km.advance_session(ss), "Pop\x1fSong 10", "the final song's own Repeat is honoured")
        self.assertIsNone(km.advance_session(ss))
        self.assertTrue(ss.get(km.KARAOKE_SET_COMPLETE_KEY))
        self.assertEqual(ss.get(km.KARAOKE_TRANSITION_LABEL_KEY), "Karaoke set complete")
        self.assertNotIn(km.PENDING_KARAOKE_AUTO_GENERATE_KEY, ss, "nothing starts again")
        self.assertEqual(_title(ss), "Song 10", "only End Set returns to song 1")
        self.assertTrue(km.is_karaoke_session_active(ss))
        self.assertIsNone(km.advance_session(ss), "and it never wraps to song 1")
        self.assertEqual(_title(ss), "Song 10")

    def test_a_repeats_next_play_is_a_new_take_that_remounts_the_player(self):
        # Browser runs 2026-12-02 (also on Dev): song 6 (Repeat 2) played once, then its second play kept the
        # same render generation, the player was not remounted, sat paused at the first take's end and never
        # reported "ended" - the set stalled on song 6.
        from karaoke_ui import _invalidate_stale_backing_for_karaoke_transition

        ss = _ten_song_set()
        _go_to(ss, 6)                                   # Song 6: play_count 2
        _invalidate_stale_backing_for_karaoke_transition(ss)
        first = km.render_generation(ss)
        self.assertEqual(km.advance_session(ss), "Pop\x1fSong 6", "the Repeat plays the same entry again")
        _invalidate_stale_backing_for_karaoke_transition(ss)
        second = km.render_generation(ss)
        self.assertNotEqual(first, second, "the second play is a new take")
        slug = lambda g: "".join(c if c.isalnum() else "_" for c in g)[:60]  # noqa: E731 - the container key
        self.assertNotEqual(slug(first), slug(second), "the performance container key changes too")
        km.advance_session(ss)                          # -> Song 7
        self.assertEqual(_title(ss), "Song 7")

    def test_selecting_a_song_again_clears_complete(self):
        ss = _ten_song_set()
        _go_to(ss, 10)
        km.advance_session(ss)
        km.regress_session(ss)
        self.assertNotIn(km.KARAOKE_SET_COMPLETE_KEY, ss)


class EndSetReturnsToSongOneAndKeepsTheSetlist(unittest.TestCase):
    def test_end_set(self):
        from karaoke_ui import end_karaoke_set

        ss = _ten_song_set()
        _go_to(ss, 6)
        before = copy.deepcopy(km.get_queue(ss))
        end_karaoke_set(ss)
        self.assertFalse(km.is_karaoke_session_active(ss))
        self.assertEqual(int(ss.get(km.KARAOKE_SESSION_INDEX_KEY) or 0), 0)
        self.assertEqual(km.get_queue(ss), before, "the saved setlist is untouched")


class ReloadKeepsTheSelectedSong(unittest.TestCase):
    def test_a_reload_restores_the_saved_position_and_starts_nothing(self):
        from music_persistent_state import KARAOKE_DEVICE_POSITION_KEYS

        ss = _ten_song_set()
        _go_to(ss, 6)
        # What a reload brings back: the saved setlist and the saved position - never the run-time
        # pending markers (they are app-wide keys that are not persisted).
        restored = {"instrument": "Voice", km.KARAOKE_QUEUE_KEY: copy.deepcopy(ss[km.KARAOKE_QUEUE_KEY])}
        restored.update({k: copy.deepcopy(ss[k]) for k in KARAOKE_DEVICE_POSITION_KEYS if k in ss})
        km.reconcile_karaoke_session_after_restore(restored)
        self.assertEqual(_title(restored), "Song 6")
        self.assertTrue(km.is_karaoke_session_active(restored))
        self.assertNotIn(km.PENDING_KARAOKE_AUTO_GENERATE_KEY, restored, "a reload never starts playback")

    def test_the_pending_start_marker_is_never_persisted(self):
        src = (ROOT / "music_persistent_state.py").read_text(encoding="utf-8")
        self.assertNotIn("_pending_karaoke_auto_generate", src)

    def test_the_position_is_part_of_the_saved_fingerprint(self):
        from music_workspace_canonical_fingerprint import workspace_canonical_content_fingerprint

        ss = _ten_song_set()
        state_a = {"session": copy.deepcopy(ss)}
        km.advance_session(ss, skip_repeats=True)
        state_b = {"session": copy.deepcopy(ss)}
        self.assertNotEqual(workspace_canonical_content_fingerprint(state_a),
                            workspace_canonical_content_fingerprint(state_b),
                            "Next is not a duplicate save")

    def test_position_changes_are_saved_deliberately(self):
        src = (ROOT / "karaoke_ui.py").read_text(encoding="utf-8")
        self.assertEqual(src.count("persist_karaoke_set_position(st)"), 4,
                         "Start, End Set, natural/Next/Previous advance, set complete")
        for name in ("music_egress_config.py", "music_egress_strict_save.py", "music_startup_save_suppression.py",
                     "music_workspace_cloud_save.py", "suite_user_persistence.py"):
            self.assertIn('"karaoke_set_position"', (ROOT / name).read_text(encoding="utf-8"), name)


class StopAlwaysWins(unittest.TestCase):
    def test_an_unhandled_stop_from_any_card_instance_counts_as_stopped(self):
        html = (ROOT / "backing_transport_component" / "index.html").read_text(encoding="utf-8")
        self.assertIn("function sharedUnhandledStop()", html)
        self.assertIn('if (!s || s.intent !== "stopped" || !s.sent || s.handled || Date.now() >= s.until) return false;', html)
        self.assertIn("if (args.consumed === s.token) { s.handled = true; return false; }", html, "latched once handled")
        self.assertIn('if (sharedUnhandledStop()) return "stopped";', html)
        self.assertIn("at: Date.now()", html, "clicks carry their time for the countdown")
        # Backing review: only a real click+send counts; the End Set hook's local Stop is not 'sent'.
        self.assertIn('send("stop");\n          setLocal("stopped", { sent: true });', html)
        start = html.index("End Karaoke Set ends playback like Stop")
        end_set = html[start:html.index("render();", start)]  # the End Set hook's own block
        self.assertIn('setLocal("stopped");', end_set)
        self.assertNotIn("sent: true", end_set, "the hook's local Stop is not a sent click")

    def test_stop_during_the_countdown_cancels_it(self):
        src = (ROOT / "karaoke_ui.py").read_text(encoding="utf-8")
        self.assertIn("const countdownStartedAt = Date.now();", src)
        self.assertIn("if (stoppedSinceStart()) return;  // Stop won: no playback, no advance", src)
        self.assertIn("if (stoppedSinceStart()) {{ cancelled = true; cleanup(); return; }}", src)


class TheCardShowsTheSungSongsOwnKey(unittest.TestCase):
    def test_the_original_key_swap_never_uses_the_edited_songs_key_for_the_sung_entry(self):
        app = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        i = app.index("_kr_card_is_entry_own = False")
        block = app[i:i + 1400]
        self.assertIn("_kr_bound == _kr_now", block)
        self.assertIn("not _kr_card_is_entry_own", block)


if __name__ == "__main__":
    unittest.main()
