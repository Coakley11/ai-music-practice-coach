"""The song in the Custom editor and the active song are two things (owner's model, 2026-12-17).

Loading, editing or saving a song in the editor never changes the active song's title, key, chords, id, tempo or groove;
only an explicit activation (a Songs pick, Set as Active) does, and then every feature recognises it at once.

These tests call the app's own functions on one session, in the order the app calls them (Load selected =
``apply_cpl_session_progression(reset_display_key=True)`` + ``snapshot_last_custom_state``, as in ``cpl_page_ui``).
The same rules through the whole running app: ``tests/test_custom_identity_app_matrix.py``.
"""

from __future__ import annotations

import copy
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

os.environ.setdefault("MUSIC_APP_DATA_DIR", tempfile.mkdtemp(prefix="cid_unit_"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import custom_identity_harness as H  # noqa: E402

B, C, BL, TF = (H.SONGS[t] for t in ("B", "C", "BL", "TF"))


def custom_session(*songs: dict) -> types.SimpleNamespace:
    st = types.SimpleNamespace(session_state={
        "cpl_saved_progressions": {s["name"]: copy.deepcopy(s) for s in songs}, "studio_page": "picker", "instrument": "Piano", "level": "Intermediate"})
    return st


def activate(st, song: dict) -> None:
    from custom_progression_lab import apply_cpl_session_progression, load_saved_progression
    from songs.music_source import commit_custom_active_song

    s = st.session_state
    active = load_saved_progression(s["cpl_saved_progressions"], song["name"])
    apply_cpl_session_progression(s, active, reset_display_key=True)
    commit_custom_active_song(st, active, invalidate_backing=lambda *_a, **_k: None)


def load_in_editor(st, song: dict) -> None:
    from custom_progression_lab import apply_cpl_session_progression, load_saved_progression
    from songs.music_source import snapshot_last_custom_state

    s = st.session_state
    s["studio_page"] = "custom"
    apply_cpl_session_progression(s, load_saved_progression(s["cpl_saved_progressions"], song["name"]), reset_display_key=True)
    snapshot_last_custom_state(s)


def chart(session: dict) -> dict:
    from songs.music_source import build_active_chart_bundle
    from music_theory import transpose_sections_dict

    return build_active_chart_bundle(
        session, catalog_genre="", catalog_song="", catalog_song_data={}, level="Intermediate", display_key=str(session.get("display_key") or "C"),
        cpl_active_key="cpl_active_progression", sections_for_level=lambda d, _l: d.get("sections") or {},
        transpose_sections=lambda d, k: transpose_sections_dict(d["sections"], d["key"], k))


class TestEditorLoadKeepsTheActiveSong(unittest.TestCase):
    """Custom song active, another saved song loaded in the editor (the owner's symptom shapes as well)."""

    def check(self, active: dict, loaded: dict, read) -> None:
        st = custom_session(active, loaded)
        activate(st, active)
        before = read(st.session_state)
        load_in_editor(st, loaded)
        self.assertEqual(st.session_state["cpl_active_progression"]["id"], loaded["id"], "the editor must hold the loaded song")
        self.assertEqual(read(st.session_state), before)

    def both(self, read) -> None:
        for a, b in ((B, C), (C, B), (BL, TF), (TF, BL)):
            with self.subTest(active=a["name"], loaded=b["name"]):
                self.check(a, b, read)

    def test_chart_title_key_and_chords(self):
        def read(s):
            c = chart(s)
            return c["song"], c["original_key"], H.who(H.flat(c["level_source_sections"]))
        self.both(read)

    def test_practice_key_source_is_the_active_song(self):
        from songs.practice_key_state import resolve_practice_source_pick

        self.both(lambda s: (resolve_practice_source_pick(s), s.get("active_catalog_pick_key")))

    def test_a_read_never_rewrites_the_active_song(self):
        from songs.practice_key_state import resolve_practice_source_pick

        def read(s):
            resolve_practice_source_pick(s)
            sel = s.get("selected_song") or {}
            return s.get("active_catalog_pick_key"), sel.get("pick_key"), sel.get("title"), sel.get("key")
        self.both(read)

    def test_identity(self):
        from songs.music_source import resolve_active_song_identity

        def read(s):
            s.pop("_display_key_owner_identity", None)
            return resolve_active_song_identity(s)
        self.both(read)

    def test_practice_key_shown(self):
        self.both(lambda s: (s.get("display_key"), s.get("concert_key")))

    def test_tempo(self):
        from song_visit_bpm import active_song_own_bpm

        self.both(active_song_own_bpm)

    def test_coaching(self):
        from song_coach_context import song_coach_context_from_session

        def read(s):
            c = song_coach_context_from_session(s, concert_sections=None, concert_key=str(s.get("display_key") or ""))
            return c.song_title, H.who(H.flat(c.section_map())), c.bpm
        self.both(read)

    def test_saved_songs_are_untouched(self):
        def read(s):
            return {n: H.describe(r) for n, r in s["cpl_saved_progressions"].items()}
        self.both(read)


class TestVisitStampAtActivation(unittest.TestCase):
    """The visit (epoch) must belong to the activated song before ANY page reads it, also Creative / Custom / Composition."""

    def test_set_as_active_then_straight_to_creative(self):
        from active_song_transition import active_song_activation_epoch, note_active_song_activation
        from song_visit_bpm import note_song_visit_bpm, song_visit_bpm

        st = custom_session(B, C)
        s = st.session_state
        activate(st, B)
        s["studio_page"] = "practice"
        note_active_song_activation(s)
        s["_song_visit_bpm"] = {"bpm": 111, "epoch": active_song_activation_epoch(s)}
        note_song_visit_bpm(s, 111)
        self.assertEqual(song_visit_bpm(s), 111)
        load_in_editor(st, C)
        activate(st, C)  # Set as Active Song
        s["studio_page"] = "creative"
        note_active_song_activation(s)  # the app's once-per-run stamp
        self.assertIn(C["id"], str(s.get("_active_song_activation_identity")))
        self.assertEqual(song_visit_bpm(s), 0, "the previous song's tempo is still the visit's tempo")


if __name__ == "__main__":
    unittest.main()
