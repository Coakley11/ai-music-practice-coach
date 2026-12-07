"""Multitrack working-session isolation (2026-11-30).

Two leaks between projects:

1. A new project kept the previous take's frozen identity. ``start_new_multitrack_project``
   cleared the layers but left ``mt_recording_identity`` / ``mt_layer_recording_keys``, and
   ``freeze_recording_identity`` never overwrites an identity that is already there - so the
   first take of a NEW project was labelled with the old song, source and key.
2. A project saved before the tempo was stored reopened at the *current* song's tempo, so its
   backing would be regenerated at an unrelated tempo under the old layers, and the next save
   wrote that tempo into the project as if it were true.

What is pinned here:

* New Project, Discard and loading another project share one clearing helper, and the next
  take after New Project freezes its identity from the CURRENT song;
* loading a saved project restores that project's own identity and tempo (never the previous
  session's), and a legacy project with none does not keep the previous one;
* a legacy project's tempo comes from its own stored fields, else its own song's catalog
  tempo, else a neutral default - flagged unknown, announced in one line, never the active
  song's visit tempo, and never written into the project until the musician sets one;
* the recorded layers' audio is exactly as stored;
* the unsaved-work guard still asks before New Project clears anything.
"""

from __future__ import annotations

import base64
import contextlib
import unittest
from pathlib import Path
from unittest import mock

import multitrack_project_tempo as tempo
import multitrack_session_persistence as persistence
import multitrack_switch_prompt_ui as ui
from media_multitrack_catalog import (
    apply_catalog_multitrack_to_session,
    load_multitrack_project_from_catalog,
)
from media_storage import PLAYBACK_PLAYABLE
from multitrack_history import (
    apply_multitrack_history,
    build_multitrack_history_payload,
)
from multitrack_recording_identity import (
    MT_LAYER_RECORDING_KEYS_KEY,
    MT_RECORDING_IDENTITY_KEY,
    note_layer_recorded,
    recording_identity_for_export,
)
from multitrack_slots import MULTITRACK_SLOTS
from multitrack_switch_intent import KIND_NEW_PROJECT, request_switch, switch_is_pending

ROOT = Path(__file__).resolve().parents[1]
SLOT = MULTITRACK_SLOTS[4]
WAV = b"RIFF" + bytes(2048)
LAYER = b"RIFF" + bytes(range(256)) * 8
BLUE_BOSSA_PICK = "Jazz\x1fBlue Bossa — Kenny Dorham"
AUTUMN_PICK = "Jazz\x1fAutumn Leaves — Joseph Kosma"
PICKER = {
    "Jazz": {
        "Blue Bossa — Kenny Dorham": {"title": "Blue Bossa", "bpm": 135},
        "Autumn Leaves — Joseph Kosma": {"title": "Autumn Leaves", "extensions": {"default_bpm": 120}},
    }
}
AUTUMN_SOURCE = {
    "song_source_type": "Catalog Song",
    "song_source_id": AUTUMN_PICK,
    "song_source_name": "Autumn Leaves",
    "song_artist": "Joseph Kosma",
}


def blue_bossa_take(**over):
    """An unsaved take recorded on Blue Bossa, with every per-recording record set."""
    state = {
        "mt_tracks": {SLOT: WAV},
        "mt_track_filenames": {},
        "active_song_title": "Blue Bossa",
        "song_picker_catalog": PICKER,
        "multitrack_bpm": 135,
        "backing_track_bpm": 150,
        # The musician's own tempo for this visit to the active song (song_visit_bpm).
        "_song_visit_bpm": {"epoch": 0, "bpm": 150},
        "mt_activity_source_context": {
            "source_type": "catalog", "source_id": BLUE_BOSSA_PICK, "song": "Blue Bossa",
        },
        MT_RECORDING_IDENTITY_KEY: {
            "identity_source": "recording_time",
            "recording_concert_key": "C",
            "bpm": 135,
            "song_source_type": "Catalog Song",
            "song_source_id": BLUE_BOSSA_PICK,
            "song_source_name": "Blue Bossa",
        },
        MT_LAYER_RECORDING_KEYS_KEY: {SLOT: "C"},
    }
    state.update(over)
    return state


def saved_row(**over):
    """A saved Autumn Leaves project row with its own identity and tempo."""
    row = {
        "multitrack_id": "mt-autumn",
        "workspace_id": "daniel",
        "title": "Autumn Leaves take",
        "song": "Autumn Leaves",
        "bpm": 120,
        "activity_source_context": {
            "source_type": "catalog", "source_id": AUTUMN_PICK, "song": "Autumn Leaves",
        },
        "recording_identity": {
            "identity_source": "recording_time",
            "recording_concert_key": "G",
            "level": "Intermediate",
            "bpm": 120,
            **AUTUMN_SOURCE,
            "slot_instruments": {SLOT: "Alto saxophone"},
            "layer_recording_keys": {SLOT: "G"},
        },
        "tracks": [
            {
                "track_id": "t1",
                "slot": SLOT,
                "name": "Sax take",
                "storage_ref": "supabase://music-media/u/ws/mt-autumn/t1.wav",
                "recording_concert_key": "G",
                "analysis_summary": {"has_audio": True, "volume": 1.0},
            }
        ],
    }
    row.update(over)
    return row


def legacy_row(**over):
    """An older project: saved before the session tempo or recording identity existed."""
    row = saved_row(bpm=None, recording_identity={}, activity_source_context={})
    row.update(over)
    return row


@contextlib.contextmanager
def _current_song_is_autumn_leaves():
    """The studio now plays Autumn Leaves in G (the live song and key resolvers)."""
    with mock.patch(
        "recording_analysis_context.resolve_active_song_source",
        lambda _ss: dict(AUTUMN_SOURCE),
    ), mock.patch(
        "multitrack_recording_identity._resolve_recording_concert_key",
        lambda _ss: "G",
    ):
        yield


def _load(state, row, *, load_audio=False):
    """The real Project Library load path (reset, then restore), with no disk or cloud."""
    patches = [
        mock.patch("media_multitrack_catalog.load_media_catalog",
                   lambda *, st=None: {"multitrack_sessions": [row]}),
        mock.patch("multitrack_project_load_trace.finalize_project_load_trace",
                   lambda *a, **k: None),
        mock.patch("multitrack_project_load_trace.record_load_stage", lambda *a, **k: None),
        mock.patch("media_multitrack_catalog.track_playback_status",
                   lambda track, **k: PLAYBACK_PLAYABLE),
        mock.patch("media_multitrack_catalog.load_track_audio",
                   lambda track, session=None, st=None: (LAYER, "")),
    ]
    for p in patches:
        p.start()
    try:
        return load_multitrack_project_from_catalog(
            state, str(row["multitrack_id"]), st=None, load_audio=load_audio)
    finally:
        for p in reversed(patches):
            p.stop()


class ANewProjectBelongsToTheCurrentSong(unittest.TestCase):
    def test_new_project_clears_every_per_recording_record(self):
        state = blue_bossa_take()
        persistence.start_new_multitrack_project(state, song_title="Autumn Leaves")
        for key in (MT_RECORDING_IDENTITY_KEY, MT_LAYER_RECORDING_KEYS_KEY,
                    "mt_activity_source_context", "mt_activity_mix_snapshot",
                    tempo.MT_PROJECT_TEMPO_UNKNOWN_KEY):
            with self.subTest(key=key):
                self.assertNotIn(key, state)
        self.assertFalse(any(state["mt_tracks"].values()))

    def test_the_next_take_after_new_project_freezes_to_the_current_song(self):
        state = blue_bossa_take()
        persistence.start_new_multitrack_project(state, song_title="Autumn Leaves")
        state["active_song_title"] = "Autumn Leaves"
        state["mt_tracks"][SLOT] = WAV
        with _current_song_is_autumn_leaves():
            note_layer_recorded(state, SLOT, concert_key="G")
        frozen = state[MT_RECORDING_IDENTITY_KEY]
        self.assertEqual(frozen["song_source_name"], "Autumn Leaves")
        self.assertEqual(frozen["song_source_id"], AUTUMN_PICK)
        self.assertEqual(frozen["recording_concert_key"], "G")
        self.assertEqual(state[MT_LAYER_RECORDING_KEYS_KEY], {SLOT: "G"})
        with _current_song_is_autumn_leaves():
            exported = recording_identity_for_export(state)
        self.assertEqual(exported["song_source_name"], "Autumn Leaves")
        self.assertEqual(exported["recording_concert_key"], "G")

    def test_without_the_fix_the_old_identity_would_have_won(self):
        """The mechanism the clearing defends against: freezing never overwrites."""
        state = blue_bossa_take()
        with _current_song_is_autumn_leaves():
            note_layer_recorded(state, SLOT, concert_key="G")
        self.assertEqual(state[MT_RECORDING_IDENTITY_KEY]["song_source_name"], "Blue Bossa")


class DiscardAndNewProjectShareTheClearing(unittest.TestCase):
    def _spy(self):
        return mock.patch.object(
            persistence, "clear_working_recording_ownership",
            wraps=persistence.clear_working_recording_ownership,
        )

    def test_new_project_uses_the_shared_helper(self):
        with self._spy() as spy:
            persistence.start_new_multitrack_project(blue_bossa_take(), song_title="Autumn Leaves")
        self.assertGreaterEqual(spy.call_count, 1)

    def test_discard_uses_the_shared_helper(self):
        state = blue_bossa_take()
        with self._spy() as spy:
            ui._discard_action(state)()
        self.assertGreaterEqual(spy.call_count, 1)
        self.assertNotIn(MT_RECORDING_IDENTITY_KEY, state)
        self.assertNotIn(MT_LAYER_RECORDING_KEYS_KEY, state)

    def test_clear_all_layers_uses_the_shared_helper(self):
        state = blue_bossa_take()
        with self._spy() as spy:
            persistence.clear_multitrack_persisted_state(state)
        self.assertGreaterEqual(spy.call_count, 1)
        self.assertNotIn(MT_RECORDING_IDENTITY_KEY, state)

    def test_both_leave_the_same_ownership_keys_behind(self):
        a, b = blue_bossa_take(), blue_bossa_take()
        persistence.start_new_multitrack_project(a, song_title="Blue Bossa")
        ui._discard_action(b)()
        owned = (MT_RECORDING_IDENTITY_KEY, MT_LAYER_RECORDING_KEYS_KEY,
                 "mt_activity_source_context", "mt_activity_mix_snapshot")
        self.assertEqual({k for k in owned if k in a}, {k for k in owned if k in b})
        self.assertEqual({k for k in owned if k in a}, set())


class LoadingRestoresTheProjectsOwnIdentityAndTempo(unittest.TestCase):
    def test_a_saved_project_brings_back_its_own_identity(self):
        state = blue_bossa_take()
        ok, msg = _load(state, saved_row())
        self.assertTrue(ok, msg)
        frozen = state[MT_RECORDING_IDENTITY_KEY]
        self.assertEqual(frozen["song_source_name"], "Autumn Leaves")
        self.assertEqual(frozen["song_source_id"], AUTUMN_PICK)
        self.assertEqual(frozen["recording_concert_key"], "G")
        # The previous take's per-layer stamps are gone, not merged into this project.
        self.assertNotIn(MT_LAYER_RECORDING_KEYS_KEY, state)
        self.assertEqual(state["mt_activity_source_context"]["source_id"], AUTUMN_PICK)

    def test_a_saved_project_brings_back_its_own_tempo(self):
        state = blue_bossa_take()
        ok, msg = _load(state, saved_row(bpm=112))
        self.assertTrue(ok, msg)
        self.assertEqual(state["multitrack_bpm"], 112)
        self.assertFalse(state.get(tempo.MT_PROJECT_TEMPO_UNKNOWN_KEY))
        self.assertEqual(tempo.project_tempo_notice(state), "")

    def test_a_reopened_projects_layer_keys_survive_its_next_save(self):
        state = blue_bossa_take()
        _load(state, saved_row(), load_audio=True)
        with _current_song_is_autumn_leaves():
            exported = recording_identity_for_export(state)
        self.assertEqual(exported["song_source_name"], "Autumn Leaves")
        self.assertEqual(exported["layer_recording_keys"].get(SLOT), "G")
        self.assertEqual(exported["recording_concert_key"], "G")

    def test_a_legacy_project_without_identity_does_not_keep_the_previous_one(self):
        state = blue_bossa_take()
        ok, msg = _load(state, legacy_row())
        self.assertTrue(ok, msg)
        frozen = state.get(MT_RECORDING_IDENTITY_KEY) or {}
        self.assertNotEqual(frozen.get("song_source_name"), "Blue Bossa")
        self.assertNotEqual(frozen.get("song_source_id"), BLUE_BOSSA_PICK)
        self.assertNotEqual(frozen.get("recording_concert_key"), "C")
        # Its layers predate the identity contract: it names only its own song, guesses nothing.
        self.assertEqual(frozen.get("identity_source"), "legacy_row")
        self.assertEqual(frozen.get("song_source_name"), "Autumn Leaves")
        self.assertEqual(frozen.get("recording_concert_key"), "")
        self.assertNotIn(MT_LAYER_RECORDING_KEYS_KEY, state)

    def test_the_legacy_history_path_also_replaces_the_previous_identity(self):
        state = blue_bossa_take()
        payload = {"song_title": "Autumn Leaves", "session_bpm": 104,
                   "tracks": [{"slot": SLOT, "has_audio": True}], "embedded_tracks": {}}
        apply_multitrack_history(state, payload)
        self.assertEqual(state[MT_RECORDING_IDENTITY_KEY]["song_source_name"], "Autumn Leaves")
        self.assertEqual(state["mt_activity_source_context"], {})
        self.assertEqual(state["multitrack_bpm"], 104)


class ALegacyProjectsTempoComesFromTheProject(unittest.TestCase):
    def test_its_own_stored_identity_tempo_is_used_when_session_bpm_is_missing(self):
        state = blue_bossa_take()
        row = legacy_row(recording_identity={"bpm": 92, "song_source_name": "Autumn Leaves"})
        ok, msg = _load(state, row)
        self.assertTrue(ok, msg)
        self.assertEqual(state["multitrack_bpm"], 92)
        self.assertFalse(state.get(tempo.MT_PROJECT_TEMPO_UNKNOWN_KEY))
        self.assertEqual(state[tempo.MT_PROJECT_TEMPO_SOURCE_KEY], tempo.SOURCE_STORED_FIELD)

    def test_a_legacy_alias_field_is_used(self):
        self.assertEqual(tempo.stored_project_tempo({"tempo": "96"}), (96, tempo.SOURCE_STORED_FIELD))
        self.assertEqual(tempo.stored_project_tempo({"payload": {"session_bpm": 88}}),
                         (88, tempo.SOURCE_SESSION_BPM))
        self.assertEqual(tempo.stored_project_tempo({"bpm": None, "tempo": 0}), (0, ""))

    def test_no_stored_tempo_uses_its_own_songs_catalog_tempo_not_the_active_songs(self):
        state = blue_bossa_take()
        ok, msg = _load(state, legacy_row())
        self.assertTrue(ok, msg)
        # Autumn Leaves' own catalog tempo - not Blue Bossa's 135, not the visit tempo 150.
        self.assertEqual(state["multitrack_bpm"], 120)
        self.assertTrue(state[tempo.MT_PROJECT_TEMPO_UNKNOWN_KEY])
        self.assertEqual(state[tempo.MT_PROJECT_TEMPO_SOURCE_KEY], tempo.SOURCE_SONG_DEFAULT)
        # The Step-1 control reads the project's tempo first, so the visit tempo never applies.
        from song_visit_bpm import practice_tempo

        shown = int(state.get("multitrack_bpm") or practice_tempo(state, 100))
        self.assertEqual(shown, 120)
        self.assertNotIn(shown, (135, 150))

    def test_no_stored_tempo_and_no_identifiable_song_uses_the_neutral_default(self):
        state = blue_bossa_take()
        ok, msg = _load(state, legacy_row(song="", title="Old take"))
        self.assertTrue(ok, msg)
        self.assertEqual(state["multitrack_bpm"], tempo.NEUTRAL_PROJECT_BPM)
        self.assertTrue(state[tempo.MT_PROJECT_TEMPO_UNKNOWN_KEY])
        self.assertEqual(state[tempo.MT_PROJECT_TEMPO_SOURCE_KEY], tempo.SOURCE_NEUTRAL_DEFAULT)

    def test_an_unknown_song_is_not_matched_to_some_other_record(self):
        self.assertEqual(tempo.catalog_song_bpm({"song_picker_catalog": PICKER}, title="Nope"), 0)
        # A pick key whose record names a different song than the project is not its song.
        self.assertEqual(
            tempo.catalog_song_bpm({"song_picker_catalog": PICKER},
                                   title="Autumn Leaves", pick_key=BLUE_BOSSA_PICK), 0)

    def test_the_notice_shows_until_the_musician_sets_the_tempo(self):
        state = blue_bossa_take()
        _load(state, legacy_row())
        self.assertEqual(
            tempo.project_tempo_notice(state),
            "This older project has no saved tempo; using 120 BPM. Set the tempo to match your "
            "recording before re-recording or exporting.",
        )
        state["multitrack_bpm"] = 104          # the musician moves the slider
        self.assertEqual(tempo.project_tempo_notice(state), "")
        self.assertNotIn(tempo.MT_PROJECT_TEMPO_UNKNOWN_KEY, state)

    def test_the_page_renders_the_notice_beside_the_tempo_control(self):
        src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        start = src.index("def _render_multitrack_session_setup_panel(")
        body = src[start:src.index("\ndef ", start + 10)]
        self.assertIn("project_tempo_notice(st.session_state)", body)
        self.assertLess(body.index('key="multitrack_bpm"'), body.index("project_tempo_notice("))

    def test_no_save_writes_the_stand_in_tempo_until_the_musician_sets_one(self):
        state = blue_bossa_take()
        _load(state, legacy_row(), load_audio=True)
        payload, _err = build_multitrack_history_payload(state, project_name="Old take")
        self.assertIsNone(payload["session_bpm"])
        with _current_song_is_autumn_leaves():
            self.assertIsNone(recording_identity_for_export(state).get("bpm"))
        from media_multitrack_catalog import build_multitrack_catalog_fields

        with _current_song_is_autumn_leaves():
            fields = build_multitrack_catalog_fields(state, project_name="Old take")
        self.assertIsNone(fields["bpm"])

        state["multitrack_bpm"] = 104           # set explicitly: now it is the project's tempo
        payload, _err = build_multitrack_history_payload(state, project_name="Old take")
        self.assertEqual(payload["session_bpm"], 104)

    def test_the_unknown_marker_survives_a_page_snapshot(self):
        from studio_page_persistence import capture_page_snapshot

        state = blue_bossa_take(studio_page="multitrack")
        _load(state, legacy_row())
        snap = capture_page_snapshot(state, "multitrack")
        self.assertTrue(snap.get(tempo.MT_PROJECT_TEMPO_UNKNOWN_KEY))
        self.assertEqual(snap.get(tempo.MT_PROJECT_TEMPO_FALLBACK_KEY), 120)

    def test_a_new_project_after_a_legacy_load_is_not_unknown(self):
        state = blue_bossa_take()
        _load(state, legacy_row())
        persistence.start_new_multitrack_project(state, song_title="Blue Bossa")
        for key in tempo.PROJECT_TEMPO_SESSION_KEYS:
            self.assertNotIn(key, state)
        self.assertNotIn("multitrack_bpm", state)   # the control starts from the current song again


class RecordedLayersAreUntouched(unittest.TestCase):
    def test_catalog_layers_load_byte_for_byte_whatever_the_tempo(self):
        for row in (saved_row(), legacy_row()):
            with self.subTest(bpm=row.get("bpm")):
                state = blue_bossa_take()
                ok, msg = _load(state, row, load_audio=True)
                self.assertTrue(ok, msg)
                self.assertEqual(state["mt_tracks"][SLOT], LAYER)

    def test_embedded_history_layers_are_restored_exactly(self):
        state = blue_bossa_take()
        payload = {
            "song_title": "Autumn Leaves",
            "tracks": [{"slot": SLOT, "layer_name": "Sax", "has_audio": True}],
            "embedded_tracks": {SLOT: base64.b64encode(LAYER).decode("ascii")},
        }
        apply_multitrack_history(state, payload)
        self.assertEqual(state["mt_tracks"][SLOT], LAYER)
        self.assertTrue(state[tempo.MT_PROJECT_TEMPO_UNKNOWN_KEY])

    def test_the_saved_row_is_not_modified_by_loading(self):
        import copy

        row = legacy_row()
        before = copy.deepcopy(row)
        _load(blue_bossa_take(), row, load_audio=True)
        self.assertEqual(row, before)


class TheUnsavedWorkGuardStillAsksBeforeNewProject(unittest.TestCase):
    def test_new_project_with_an_unsaved_take_is_held(self):
        state = blue_bossa_take()
        asked = request_switch(state, kind=KIND_NEW_PROJECT, target="", reason=KIND_NEW_PROJECT)
        self.assertFalse(asked["allowed"])
        self.assertTrue(switch_is_pending(state))
        # Nothing has been cleared yet: the question comes first.
        self.assertEqual(state["mt_tracks"][SLOT], WAV)
        self.assertEqual(state[MT_RECORDING_IDENTITY_KEY]["song_source_name"], "Blue Bossa")

    def test_the_new_project_button_asks_before_it_clears(self):
        from studio_history_ui import start_new_project_clicked

        state = blue_bossa_take()
        self.assertTrue(start_new_project_clicked(state, song_title="Blue Bossa"))
        self.assertTrue(switch_is_pending(state))
        self.assertEqual(state["mt_tracks"][SLOT], WAV)          # nothing cleared before the answer

    def test_the_new_project_button_runs_before_the_name_box_exists(self):
        # 12-06: run inline, after the Project name box was drawn, it reset that box's name; Streamlit
        # refused and the error was swallowed half way (recordings cleared, old name kept, no list).
        src = (ROOT / "studio_history_ui.py").read_text(encoding="utf-8")
        start = src.index('key="mt_new_project_btn"')
        self.assertIn("on_click=start_new_project_clicked", src[start:start + 400])
        # 12-05: the shared path asks before clearing.
        body = src[src.index("def request_start_new_project"):]
        body = body[:body.index("\ndef ", 10)]
        guard = body.index('_guard_mt_switch(ss, kind="new_project", apply=_start_new)')
        direct = body.index("    _start_new()\n    return False")
        self.assertLess(guard, direct)


if __name__ == "__main__":
    unittest.main()
