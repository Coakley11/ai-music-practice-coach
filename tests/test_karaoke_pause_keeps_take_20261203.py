"""Karaoke Pause keeps the take mounted so Resume continues it (user contract 2026-12-03).

Browser runs 2026-12-03 (candidate 357a8075, 1280 and 390 px): Pause during a Karaoke song unmounted the
performance player (the take's stored signature never equals the current one in a set, so readiness fell
back to autoplay, which Pause turns off) and Resume mounted a new player that counted in and restarted at 0:00.

Backing Claude's review conditions: (A) a paused set never mounts the OLD take for another entry - Next,
Previous, removing the sung entry, End Set; (B) a setting changed while paused still restarts. Regular Backing
(no set) is unchanged.
"""

from __future__ import annotations

import unittest
from pathlib import Path

import karaoke_mode as km
import streamlit_music_practice_app as app
from backing_transport_intent import begin_playback, note_playback_settings_changed, pause_playback

ROOT = Path(__file__).resolve().parent.parent
KEYS = ("C", "D", "Eb", "F", "G")


def _paused_set(*, note: bool = True, at: int = 2) -> dict:
    ss: dict = {"instrument": "Voice"}
    for i, key in enumerate(KEYS):
        km.add_to_queue(ss, f"Pop\x1fSong {i + 1}", title=f"Song {i + 1}", artist="Synthetic",
                        practice_key=key, bpm=90, play_count=2 if i == 2 else 1)
    km.start_session(ss)
    for _ in range(at):
        km.advance_session(ss, skip_repeats=True)
    # The take being performed is installed; its stored signature does not match the current one
    # (as measured in every Karaoke set), and Pause turned autoplay off.
    ss["_last_backing_wav"] = b"RIFF-performed-take"
    ss["_last_backing_signature"] = ("take-as-stored",)
    begin_playback(ss, reason="test")
    pause_playback(ss, reason="test")
    ss[app.BACKING_AUTOPLAY] = False
    if note:
        km.note_paused_take(ss)
    return ss


CURRENT = ("current-selection",)


class PauseKeepsThePerformedTake(unittest.TestCase):
    def test_a_paused_karaoke_take_stays_ready(self):
        self.assertTrue(app._session_backing_audio_ready(_paused_set(), CURRENT))

    def test_without_the_held_take_it_falls_back_as_before(self):
        self.assertFalse(app._session_backing_audio_ready(_paused_set(note=False), CURRENT))

    def test_the_card_pause_records_the_held_take(self):
        src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        i = src.index("_card_outcome = apply_card_command(")
        block = src[i:i + 1600]
        self.assertIn('if _card_action == "pause" and km.is_karaoke_session_active(st.session_state):', block)
        self.assertIn("km.note_paused_take(st.session_state)", block)


class NoOldTakeForAnotherEntry(unittest.TestCase):
    """Condition A: even with the old take's bytes still present."""

    def test_next_while_paused(self):
        ss = _paused_set()
        km.advance_session(ss, skip_repeats=True)
        self.assertFalse(app._session_backing_audio_ready(ss, CURRENT))

    def test_previous_while_paused(self):
        ss = _paused_set()
        km.regress_session(ss)
        self.assertFalse(app._session_backing_audio_ready(ss, CURRENT))

    def test_the_repeats_next_play_is_another_take(self):
        ss = _paused_set()                       # song 3 has Repeat x2
        self.assertTrue(km.advance_session(ss))  # its second play
        self.assertFalse(app._session_backing_audio_ready(ss, CURRENT))

    def test_removing_the_sung_entry_while_paused(self):
        ss = _paused_set()
        idx = int(ss.get(km.KARAOKE_SESSION_INDEX_KEY) or 0)
        self.assertTrue(km.remove_entry_at(ss, idx))
        self.assertFalse(app._session_backing_audio_ready(ss, CURRENT))

    def test_end_set_while_paused(self):
        from karaoke_ui import end_karaoke_set

        ss = _paused_set()
        end_karaoke_set(ss)
        self.assertFalse(app._session_backing_audio_ready(ss, CURRENT))

    def test_stop_while_paused(self):
        ss = _paused_set()
        ss["_backing_transport_user_stopped"] = True
        self.assertFalse(app._session_backing_audio_ready(ss, CURRENT))


class SettingChangedWhilePausedStillRestarts(unittest.TestCase):
    """Condition B: readiness falls back to the signature / autoplay rule."""

    def test_restart_on_resume_is_not_held(self):
        ss = _paused_set()
        note_playback_settings_changed(ss, reason="test")
        self.assertFalse(app._session_backing_audio_ready(ss, CURRENT))
        ss[app.BACKING_AUTOPLAY] = True
        self.assertTrue(app._session_backing_audio_ready(ss, CURRENT), "the old fallback is untouched")


class RegularBackingUnchanged(unittest.TestCase):
    def _paused_plain(self) -> dict:
        ss: dict = {"instrument": "Piano", "_last_backing_wav": b"RIFF", "_last_backing_signature": ("a",)}
        begin_playback(ss, reason="test")
        pause_playback(ss, reason="test")
        ss[app.BACKING_AUTOPLAY] = False
        km.note_paused_take(ss)                   # no set: records nothing
        return ss

    def test_paused_with_a_matching_signature_is_ready(self):
        self.assertTrue(app._session_backing_audio_ready(self._paused_plain(), ("a",)))

    def test_paused_with_a_changed_signature_is_not(self):
        ss = self._paused_plain()
        self.assertNotIn(km.KARAOKE_PAUSED_TAKE_KEY, ss)
        self.assertFalse(app._session_backing_audio_ready(ss, ("b",)))


if __name__ == "__main__":
    unittest.main()
