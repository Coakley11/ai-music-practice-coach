"""Tests for canonical Backing Track page state (Phase C acceptance A–E)."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import MagicMock

from backing_track_state import (
    BACKING_DIRTY_KEY,
    BACKING_DURABLE_WIDGET_KEYS,
    BACKING_PENDING_SYNC_KEY,
    BACKING_RESTORED_KEY,
    BACKING_USER_EDIT_INTENT_KEY,
    BACKING_USER_EDITS_ALLOWED_KEY,
    BACKING_WIDGETS_SEEDED_KEY,
    apply_backing_source_state_from_ami,
    apply_cloud_backing_state_if_allowed,
    BACKING_DEVICE_COMPARE_LABELS,
    bind_backing_rendered_widgets_from_canonical,
    classify_backing_stale_cloud_hint,
    classify_backing_sync_failure_class,
    collect_backing_device_context,
    format_backing_device_compare_trace,
    coerce_backing_groove_for_widget,
    backing_filters_for_workspace_envelope,
    collect_backing_persistence_trace,
    collect_rendered_backing_widget_trace,
    commit_backing_canonical_blob_only,
    commit_backing_state_from_session,
    flush_backing_edits,
    gather_backing_filters,
    is_backing_locally_dirty,
    is_backing_user_dirty,
    mark_backing_local_edit,
    mark_backing_user_edit,
    mark_backing_pending_sync,
    prepare_backing_page,
    record_backing_disk_payload_trace,
    resolve_backing_trace_payloads,
    normalize_backing_scope,
    resolve_selected_section_names,
    write_canonical_backing_state,
)
from music_persistent_state import apply_music_disk_state, build_music_disk_state

_SAMPLE = {
    "backing_track_scope": "Single section",
    "backing_track_single_section": "Chorus",
    "backing_track_multi_sections": ["Verse", "Chorus"],
    "backing_track_loops": 4,
    "backing_track_bpm": 108,
    "backing_groove_style": "Jazz swing",
    "backing_volume": 0.9,
    "backing_time_signature": "3/4",
    "backing_time_signature_override": True,
    "backing_quick_section": "Chorus",
}


_PHASE_C_PAUSED = "Phase C backing persistence paused for page-sync recovery"

# Backing state v2 (user, 2026-12-04): a saved record drives the Feel / tempo / meter controls only when it is provably
# the active source's own - a legacy record without an owner never does. These restores are the musician's own saved
# settings, so their records carry the owner they were saved for.
_OWNER = "pk::Pop::Song — Artist"
_OWNED = {**_SAMPLE, "source_owner": _OWNER}


def _live_owner(owner: str = _OWNER):
    from unittest.mock import patch

    return patch("backing_track_state.backing_state_owner", lambda _s: owner)


class TestBackingTrackState(unittest.TestCase):
    def test_a_local_persist_prepare_preserves_edits(self) -> None:
        session: dict = {}
        write_canonical_backing_state(session, _SAMPLE, reason="setup")
        session["backing_track_bpm"] = 120
        session["backing_groove_style"] = "Rock groove"
        mark_backing_user_edit(session)
        flush_backing_edits(session, reason="backing_edit")
        prepare_backing_page(session)
        self.assertEqual(session["backing_track_bpm"], 120)
        self.assertEqual(session["backing_groove_style"], "Rock groove")
        self.assertEqual(session["backing_track_state"]["backing_track_bpm"], 120)
        self.assertTrue(is_backing_user_dirty(session))

    def test_a_prepare_seeds_from_canonical(self) -> None:
        session = {"backing_track_state": {**_OWNED, "last_write_reason": "cloud"}}
        prepare_backing_page(session)
        self.assertEqual(session["backing_track_bpm"], 108)
        self.assertEqual(session["backing_groove_style"], "Jazz swing")
        self.assertEqual(session["backing_track_scope"], "Selected sections")

    def test_b_cross_device_cloud_restore(self) -> None:
        session: dict = {"backing_track_bpm": 100, "backing_groove_style": "Auto"}
        cloud = {
            "backing_track_state": dict(_OWNED),
            "music_workspace_state": {"backing_filters": dict(_SAMPLE)},
        }
        self.assertTrue(apply_cloud_backing_state_if_allowed(session, cloud))
        self.assertEqual(session["backing_track_bpm"], 108)
        self.assertEqual(session["backing_groove_style"], "Jazz swing")
        self.assertFalse(is_backing_locally_dirty(session))

    @unittest.skip(_PHASE_C_PAUSED)
    def test_b_disk_blob_round_trip(self) -> None:
        st = MagicMock()
        st.session_state = dict(_SAMPLE)
        write_canonical_backing_state(st.session_state, _SAMPLE, reason="setup")
        blob = build_music_disk_state(st)
        self.assertIn("backing_track_state", blob)
        meta = blob.get("music_workspace_state") or {}
        self.assertEqual(meta.get("backing_filters", {}).get("backing_track_bpm"), 108)
        self.assertEqual(meta.get("backing_filters", {}).get("backing_groove_style"), "Jazz swing")

        st2 = MagicMock()
        st2.session_state = {}
        apply_music_disk_state(st2, blob, song_picker_catalog={}, song_library={})
        self.assertEqual(st2.session_state.get("backing_track_bpm"), 108)
        self.assertEqual(st2.session_state.get("backing_groove_style"), "Jazz swing")

    def test_c_stale_cloud_blocked_when_user_dirty(self) -> None:
        session = {**_SAMPLE, "backing_track_bpm": 130}
        mark_backing_user_edit(session)
        cloud = {"backing_track_state": dict(_SAMPLE)}
        self.assertFalse(apply_cloud_backing_state_if_allowed(session, cloud))
        self.assertEqual(session["backing_track_bpm"], 130)

    def test_spurious_dirty_does_not_block_cloud_restore(self) -> None:
        session = {
            "backing_track_bpm": 100,
            "backing_track_scope": "Full song",
            "backing_track_loops": 2,
            BACKING_DIRTY_KEY: True,
        }
        cloud = {
            "backing_track_state": dict(_OWNED),
            "music_workspace_state": {"backing_filters": dict(_SAMPLE)},
        }
        self.assertTrue(apply_cloud_backing_state_if_allowed(session, cloud))
        self.assertEqual(session["backing_track_bpm"], 108)
        self.assertFalse(is_backing_user_dirty(session))

    def test_pending_sync_alone_does_not_mark_user_dirty(self) -> None:
        session = {
            "backing_track_bpm": 100,
            "backing_track_scope": "Full song",
            "backing_track_loops": 2,
        }
        mark_backing_pending_sync(session)
        prepare_backing_page(session)
        self.assertFalse(is_backing_user_dirty(session))
        self.assertNotIn("local_edit_preserve", (session.get("backing_track_state") or {}).get("last_write_reason", ""))

    def test_flush_without_user_intent_does_not_block_restore(self) -> None:
        session = {
            "backing_track_scope": "Full song",
            "backing_track_loops": 2,
            "backing_track_bpm": 100,
        }
        flush_backing_edits(session, reason="backing_edit")
        cloud = {
            "backing_track_state": dict(_OWNED),
            "music_workspace_state": {"backing_filters": dict(_SAMPLE)},
        }
        self.assertTrue(apply_cloud_backing_state_if_allowed(session, cloud))
        self.assertEqual(session["backing_track_bpm"], 108)

    def test_d_navigation_does_not_clear_backing_filters(self) -> None:
        session = dict(_SAMPLE)
        write_canonical_backing_state(session, _SAMPLE, reason="setup")
        session["studio_page"] = "practice"
        prepare_backing_page(session)
        self.assertEqual(session["backing_track_bpm"], 108)

    def test_e_ami_return_restores_backing_filters(self) -> None:
        session: dict = {}
        source = {
            "source_page": "backing",
            "widget_params": {
                "backing_track_scope": "Full song",
                "backing_track_bpm": 95,
                "backing_groove_style": "Bossa Nova",
                "backing_track_loops": 3,
            },
        }
        with _live_owner():  # the Backing source the musician returns to
            apply_backing_source_state_from_ami(session, source)
        self.assertEqual(session["backing_track_scope"], "Full song")
        self.assertEqual(session["backing_track_bpm"], 95)
        self.assertEqual(session["backing_groove_style"], "Bossa nova")
        self.assertEqual(session["backing_track_loops"], 3)
        self.assertFalse(session.get(BACKING_DIRTY_KEY))

    def test_backing_edit_bypasses_post_restore_block(self) -> None:
        from suite_user_persistence import _cloud_autosave_blocked_reason

        st = MagicMock()
        st.session_state = {}
        state = {"backing_track_state": dict(_SAMPLE)}
        self.assertIsNone(
            _cloud_autosave_blocked_reason(st, "music", state, save_reason="backing_edit")
        )

    def test_autosave_preserves_canonical_bpm_without_dirty(self) -> None:
        session = {
            "backing_track_state": {
                **_OWNED,
                "last_write_reason": "backing_edit",
            },
            "backing_track_bpm": 100,
            "backing_groove_style": "Ballad",
        }
        with _live_owner():
            commit_backing_state_from_session(session, reason="autosave")
        self.assertEqual(session["backing_track_state"]["backing_track_bpm"], 108)
        self.assertEqual(session["backing_track_bpm"], 108)
        self.assertEqual(session["backing_groove_style"], "Jazz swing")

    def test_coerce_prefers_canonical_over_song_default(self) -> None:
        session = {"backing_track_state": {**_SAMPLE, "last_write_reason": "cloud_restore"}}
        apply_cloud_backing_state_if_allowed(
            session,
            {
                "backing_track_state": session["backing_track_state"],
                "music_workspace_state": {"backing_filters": session["backing_track_state"]},
            },
        )
        session.pop("backing_groove_style", None)
        groove = coerce_backing_groove_for_widget(session, default_groove="Ballad")
        self.assertEqual(groove, "Jazz swing")

    def test_hard_refresh_playback_defaults_seed_from_canonical(self) -> None:
        from songs.playback_defaults import apply_backing_defaults_for_song, canonicalize_backing_defaults_for_song

        session = {"backing_track_state": {**_OWNED, "last_write_reason": "cloud_restore"}}
        prepare_backing_page(session)
        st = MagicMock()
        st.session_state = session
        sync_id = "pk::Pop::Song — Artist"
        bpm, groove = apply_backing_defaults_for_song(
            st,
            song_id=sync_id,
            default_bpm=100,
            default_groove="Ballad",
        )
        self.assertEqual(bpm, 108)
        self.assertEqual(groove, "Jazz swing")
        self.assertEqual(st.session_state["backing_track_scope"], "Selected sections")
        self.assertEqual(st.session_state["backing_track_loops"], 4)

        canon = canonicalize_backing_defaults_for_song(
            st,
            sync_id=sync_id,
            active_song_bpm=100,
            active_song_groove="Ballad",
            active_song_meter="4/4",
        )
        self.assertFalse(canon["did_reset"])
        self.assertEqual(canon["applied_bpm"], 108)
        self.assertEqual(canon["applied_groove"], "Jazz swing")

    def test_autosave_after_playback_default_clobber_preserves_scope(self) -> None:
        session = {
            "backing_track_state": {
                **_SAMPLE,
                "last_write_reason": "backing_edit",
            },
            "backing_track_bpm": 100,
            "backing_groove_style": "Ballad",
            "backing_track_scope": "Full song",
            "backing_track_loops": 2,
        }
        commit_backing_state_from_session(session, reason="autosave")
        self.assertEqual(session["backing_track_state"]["backing_track_bpm"], 108)
        self.assertEqual(session["backing_track_state"]["backing_track_scope"], "Selected sections")
        self.assertEqual(session["backing_track_state"]["backing_track_loops"], 4)
        self.assertEqual(session["backing_track_scope"], "Selected sections")
        self.assertEqual(session["backing_track_loops"], 4)

    def test_prepare_canonical_over_song_default_clobber(self) -> None:
        session = {
            "backing_track_state": {**_SAMPLE, "last_write_reason": "cloud_restore"},
            "backing_track_scope": "Full song",
            "backing_track_loops": 2,
            "backing_quick_section": "Full song",
            "backing_time_signature": "4/4",
            "backing_time_signature_override": False,
            BACKING_WIDGETS_SEEDED_KEY: True,
        }
        prepare_backing_page(session)
        self.assertEqual(session["backing_track_scope"], "Selected sections")
        self.assertEqual(session["backing_track_loops"], 4)
        self.assertEqual(session["backing_quick_section"], "Chorus")

    def test_prepare_session_backing_wins_over_stale_canonical(self) -> None:
        session = {
            "backing_track_scope": "Single section",
            "backing_track_single_section": "Verse",
            "backing_track_loops": 1,
            "backing_quick_section": "Verse",
            "backing_track_bpm": 120,
            "backing_groove_style": "Rock groove",
            "backing_track_state": {
                **_SAMPLE,
                "backing_track_scope": "Full song",
                "backing_track_loops": 2,
                "last_write_reason": "cloud_restore",
            },
            BACKING_WIDGETS_SEEDED_KEY: True,
        }
        prepare_backing_page(session)
        self.assertEqual(session["backing_track_scope"], "Selected sections")
        self.assertEqual(session["backing_track_loops"], 1)
        self.assertEqual(session["backing_track_state"]["backing_track_scope"], "Selected sections")
        self.assertEqual(session["backing_track_state"]["backing_track_loops"], 1)
        self.assertEqual(session["backing_track_state"]["last_write_reason"], "session_backing_wins")

    def test_meter_hard_refresh_seeds_from_canonical(self) -> None:
        from songs.meter_state import BACKING_METER_KEY, BACKING_METER_OVERRIDE_KEY, apply_backing_meter_for_song

        session = {
            "backing_track_state": {
                **_OWNED,
                "last_write_reason": "cloud_restore",
            }
        }
        prepare_backing_page(session)
        st = MagicMock()
        st.session_state = session
        applied, override, _default = apply_backing_meter_for_song(
            st,
            song_id="pk::Pop::Song — Artist",
            default_time_signature="4/4",
        )
        self.assertEqual(applied, "3/4")
        self.assertTrue(override)
        self.assertEqual(st.session_state[BACKING_METER_KEY], "3/4")
        self.assertTrue(st.session_state[BACKING_METER_OVERRIDE_KEY])

    def test_loops_one_persists_through_backing_edit(self) -> None:
        session = {
            "backing_track_state": {
                **_SAMPLE,
                "backing_track_loops": 2,
                "last_write_reason": "backing_edit",
            },
            "backing_track_loops": 1,
            "backing_track_scope": "Full song",
        }
        commit_backing_state_from_session(session, reason="backing_edit")
        self.assertEqual(session["backing_track_state"]["backing_track_loops"], 1)
        self.assertEqual(session["backing_track_loops"], 1)

    def test_gather_full_song_scope_wins_over_stale_quick_section(self) -> None:
        session = {
            "backing_quick_section": "Chorus",
            "backing_track_scope": "Full song",
        }
        filters = gather_backing_filters(session)
        self.assertEqual(filters["backing_track_scope"], "Full song")
        self.assertEqual(filters["backing_track_single_section"], "")
        self.assertEqual(filters["backing_quick_section"], "Full song")

    def test_gather_syncs_quick_section_to_scope_when_scope_unset(self) -> None:
        session = {
            "backing_quick_section": "Chorus",
        }
        filters = gather_backing_filters(session)
        self.assertEqual(filters["backing_track_scope"], "Selected sections")
        self.assertEqual(filters["backing_track_single_section"], "Chorus")
        self.assertEqual(filters["backing_quick_section"], "Chorus")

    def test_commit_canonical_blob_only_does_not_mutate_widget_keys(self) -> None:
        session = {
            "backing_track_state": {
                **_SAMPLE,
                "backing_track_scope": "Full song",
                "backing_track_loops": 2,
                "last_write_reason": "cloud",
            },
            "backing_track_scope": "Full song",
            "backing_track_loops": 2,
            "backing_time_signature": "4/4",
            "backing_time_signature_override": False,
            "backing_track_bpm": 100,
            "backing_groove_style": "Ballad",
        }
        before = {key: session[key] for key in BACKING_DURABLE_WIDGET_KEYS if key in session}
        commit_backing_canonical_blob_only(session, reason="post_render")
        after = {key: session[key] for key in BACKING_DURABLE_WIDGET_KEYS if key in session}
        self.assertEqual(before, after)
        self.assertEqual(session["backing_track_state"]["backing_track_scope"], "Full song")
        self.assertEqual(session["backing_track_state"]["backing_track_loops"], 2)
        # Backing state v2 (user, 2026-12-04): a post-render save persists the saved Feel / tempo; it never
        # copies a control's value (100) over the record (108).
        self.assertEqual(session["backing_track_state"]["backing_track_bpm"], 108)
        self.assertEqual(session["backing_track_state"]["backing_groove_style"], "Jazz swing")

    def test_backing_prepare_durable_before_playback_widgets(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        src = (repo_root / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        backing_block = src.split('elif _studio_page == "backing":', 1)[1]
        prepare_idx = backing_block.find("prepare_backing_durable_widgets")
        playback_idx = backing_block.find("_render_backing_step2_playback_action")
        self.assertGreater(prepare_idx, -1, "prepare_backing_durable_widgets missing on backing page")
        self.assertGreater(playback_idx, prepare_idx, "prepare must run before playback widgets")
        self.assertNotIn("_render_backing_playback_setup_panel", backing_block)

    def test_backing_playback_panel_unified(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        src = (repo_root / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        step2_body = src.split("def _render_backing_step2_playback_action", 1)[1].split("\ndef ", 1)[0]
        scope_body = src.split("def _render_backing_scope_controls", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("_render_backing_scope_controls", step2_body)
        self.assertIn("Selected sections", scope_body)
        self.assertNotIn("Quick section", step2_body)
        self.assertNotIn("Step 1", step2_body)
        self.assertNotIn("Step 2", step2_body)
        self.assertNotIn(
            "prepare_backing_durable_widgets",
            step2_body,
            "playback panel must not write widget keys after prepare",
        )
        self.assertNotIn("prepare_backing_scope_for_widget", step2_body)

    def test_bpm_slider_does_not_pass_value_when_key_is_session_backed(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        src = (repo_root / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        step2_body = src.split("def _render_backing_step2_playback_action", 1)[1].split("\ndef ", 1)[0]
        slider_block = step2_body.split("bpm = st.slider(", 1)[1].split(")", 1)[0]
        self.assertIn("key=slider_key", slider_block)
        self.assertNotIn("widget_bpm", slider_block)

    def test_normalize_legacy_scope_to_selected_sections(self) -> None:
        self.assertEqual(normalize_backing_scope("Single section"), "Selected sections")
        self.assertEqual(normalize_backing_scope("Multiple selected sections"), "Selected sections")
        self.assertEqual(normalize_backing_scope("Selected sections"), "Selected sections")
        self.assertEqual(normalize_backing_scope("Full song"), "Full song")

    def test_resolve_selected_sections_preserves_song_order(self) -> None:
        session = {
            "backing_track_scope": "Selected sections",
            "backing_track_multi_sections": ["Chorus", "Bridge", "Verse 1"],
        }
        ordered = ["Intro", "Verse 1", "Chorus", "Bridge", "Outro"]
        self.assertEqual(
            resolve_selected_section_names(session, ordered),
            ["Verse 1", "Chorus", "Bridge"],
        )

    def test_ensure_playback_sections_never_empty_under_selected(self) -> None:
        """Selected + empty multi must not mean full-song audio (empty→all)."""
        from backing_track_state import (
            BACKING_USER_EDITS_ALLOWED_KEY,
            ensure_playback_section_names,
        )

        ordered = ["Intro", "Verse 1", "Chorus 1", "Bridge", "Outro"]
        # Full song → empty list (caller expands to all sections).
        full = {"backing_track_scope": "Full song"}
        self.assertEqual(ensure_playback_section_names(full, ordered), [])

        # Selected with explicit Verse 1.
        verse = {
            "backing_track_scope": "Selected sections",
            "backing_track_multi_sections": ["Verse 1"],
        }
        self.assertEqual(ensure_playback_section_names(verse, ordered), ["Verse 1"])

        # Selected + empty multi after user-edit gate: must still pick a short
        # preferred section, never [].
        raced = {
            "backing_track_scope": "Selected sections",
            "backing_track_multi_sections": [],
            BACKING_USER_EDITS_ALLOWED_KEY: True,
        }
        got = ensure_playback_section_names(raced, ordered)
        self.assertEqual(got, ["Verse 1"])
        self.assertEqual(raced.get("backing_track_multi_sections"), ["Verse 1"])

    @unittest.skip(_PHASE_C_PAUSED)
    def test_workspace_envelope_populates_all_backing_filters(self) -> None:
        st = MagicMock()
        st.session_state = dict(_SAMPLE)
        write_canonical_backing_state(st.session_state, _SAMPLE, reason="backing_edit")
        blob = build_music_disk_state(st)
        bf = (blob.get("music_workspace_state") or {}).get("backing_filters") or {}
        self.assertEqual(bf.get("backing_track_scope"), "Selected sections")
        self.assertEqual(bf.get("backing_track_single_section"), "Chorus")
        self.assertEqual(bf.get("backing_track_loops"), 4)
        self.assertEqual(bf.get("backing_track_bpm"), 108)
        self.assertEqual(bf.get("backing_groove_style"), "Jazz swing")
        self.assertEqual(bf.get("backing_time_signature"), "3/4")
        self.assertTrue(bf.get("backing_time_signature_override"))
        self.assertEqual(bf.get("backing_quick_section"), "Chorus")
        top = blob.get("backing_track_state") or {}
        self.assertEqual(top.get("backing_track_loops"), 4)
        ws_session = st.session_state.get("music_workspace_state") or {}
        session_bf = ws_session.get("backing_filters") or {}
        self.assertEqual(session_bf.get("backing_track_loops"), 4)

    def test_envelope_from_canonical_when_state_blob_missing_key(self) -> None:
        session = dict(_SAMPLE)
        write_canonical_backing_state(session, _SAMPLE, reason="backing_edit")
        filters = backing_filters_for_workspace_envelope(session, state_blob={"core": {}})
        self.assertEqual(filters["backing_track_loops"], 4)
        self.assertEqual(filters["backing_track_bpm"], 108)

    def test_trace_envelope_from_local_workspace_state(self) -> None:
        session = dict(_SAMPLE)
        write_canonical_backing_state(session, _SAMPLE, reason="backing_edit")
        session["music_workspace_state"] = {
            "backing_filters": dict(_SAMPLE),
        }
        trace = collect_backing_persistence_trace(
            session,
            envelope_payload={"music_workspace_state": session["music_workspace_state"]},
            cloud_payload={"backing_track_state": dict(_SAMPLE)},
        )
        self.assertEqual(trace["backing_filters_loops"], 4)
        self.assertEqual(trace["backing_filters_bpm"], 108)
        self.assertEqual(trace["cloud_payload_backing_loops"], 4)
        self.assertEqual(trace["cloud_payload_backing_bpm"], 108)

    def test_resolve_trace_envelope_prefers_canonical_over_stale_workspace(self) -> None:
        from backing_track_state import resolve_backing_trace_payloads

        session = {
            "backing_track_state": {
                **_SAMPLE,
                "backing_track_scope": "Single section",
                "backing_track_single_section": "Intro",
                "backing_track_loops": 1,
                "backing_time_signature": "2/4",
                "backing_time_signature_override": True,
                "last_write_reason": "backing_edit",
            },
            "backing_track_scope": "Single section",
            "backing_track_single_section": "Intro",
            "backing_track_loops": 1,
            "backing_time_signature": "2/4",
            "backing_time_signature_override": True,
            "music_workspace_state": {
                "backing_filters": {
                    "backing_track_scope": "Full song",
                    "backing_track_loops": 2,
                    "backing_time_signature": "4/4",
                }
            },
        }
        envelope_payload, _cloud = resolve_backing_trace_payloads(MagicMock(), session)
        bf = (envelope_payload.get("music_workspace_state") or {}).get("backing_filters") or {}
        self.assertEqual(bf.get("backing_track_scope"), "Selected sections")
        self.assertEqual(bf.get("backing_track_loops"), 1)
        self.assertEqual(bf.get("backing_time_signature"), "2/4")
        self.assertEqual(session.get("_backing_filters_source"), "canonical")

    @unittest.skip(_PHASE_C_PAUSED)
    def test_autosave_envelope_uses_widget_values_when_canonical_stale(self) -> None:
        st = MagicMock()
        st.session_state = {
            **_SAMPLE,
            "backing_track_state": {
                **_SAMPLE,
                "backing_track_scope": "Single section",
                "backing_track_single_section": "Intro",
                "backing_track_loops": 1,
                "backing_time_signature": "2/4",
                "backing_time_signature_override": True,
                "last_write_reason": "backing_edit",
            },
            "backing_track_scope": "Single section",
            "backing_track_single_section": "Intro",
            "backing_track_loops": 1,
            "backing_time_signature": "2/4",
            "backing_time_signature_override": True,
            "music_workspace_state": {
                "backing_filters": {
                    "backing_track_scope": "Full song",
                    "backing_track_loops": 2,
                    "backing_time_signature": "4/4",
                    "backing_time_signature_override": False,
                }
            },
        }
        blob = build_music_disk_state(st)
        bf = (blob.get("music_workspace_state") or {}).get("backing_filters") or {}
        self.assertEqual(bf.get("backing_track_scope"), "Selected sections")
        self.assertEqual(bf.get("backing_track_single_section"), "Intro")
        self.assertEqual(bf.get("backing_track_loops"), 1)
        self.assertEqual(bf.get("backing_time_signature"), "2/4")
        self.assertTrue(bf.get("backing_time_signature_override"))
        self.assertEqual(st.session_state.get("_backing_filters_source"), "canonical")

    @unittest.skip(_PHASE_C_PAUSED)
    def test_autosave_preserves_canonical_in_envelope(self) -> None:
        st = MagicMock()
        st.session_state = {
            **_SAMPLE,
            "backing_track_state": {
                **_SAMPLE,
                "backing_track_loops": 7,
                "last_write_reason": "backing_edit",
            },
            "backing_track_loops": 2,
            "backing_track_scope": "Full song",
        }
        blob = build_music_disk_state(st)
        bf = (blob.get("music_workspace_state") or {}).get("backing_filters") or {}
        self.assertEqual(bf.get("backing_track_loops"), 2)
        self.assertEqual(bf.get("backing_track_bpm"), 108)

    def test_prepare_does_not_clobber_seeded_widgets(self) -> None:
        session = {
            "backing_track_state": {**_OWNED, "last_write_reason": "cloud"},
            "backing_track_scope": "Full song",
            "backing_track_loops": 1,
            "backing_time_signature": "2/4",
            "backing_time_signature_override": True,
            BACKING_WIDGETS_SEEDED_KEY: True,
            "_backing_user_edit_owner": _OWNER,  # the controls on screen were seeded for this very source
        }
        with _live_owner():  # on the Backing page the active source is known
            prepare_backing_page(session)
        self.assertEqual(session["backing_track_scope"], "Full song")
        self.assertEqual(session["backing_track_loops"], 1)
        # Backing state v2 (user, 2026-12-04): the meter shown is the saved record's (3/4); a meter change
        # reaches the record through the meter control's own callback, never through a page reconcile.
        self.assertEqual(session["backing_time_signature"], "3/4")
        self.assertEqual(session["backing_track_state"]["backing_time_signature"], "3/4")

    def test_gather_reads_per_song_slider_bpm_key(self) -> None:
        session = {
            "backing_track_bpm::pk__Pop__Song": 125,
            "backing_track_scope": "Single section",
            "backing_track_single_section": "Verse",
            "backing_track_loops": 3,
            "backing_groove_style": "Rock groove",
        }
        filters = gather_backing_filters(session)
        self.assertEqual(filters["backing_track_bpm"], 125)
        self.assertEqual(session["backing_track_bpm"], 125)

    def test_gather_prefers_owner_scoped_slider_over_stale_unscoped(self) -> None:
        """Visible catalog:: slider must win over a leftover unscoped twin."""
        from songs.playback_defaults import backing_bpm_slider_widget_key

        sync_id = "pk::Pop\x1fShape of You — Ed Sheeran"
        owned = backing_bpm_slider_widget_key(sync_id, owner="catalog")
        unscoped = backing_bpm_slider_widget_key(sync_id)
        session = {
            "studio_page": "backing",
            "active_catalog_pick_key": "Pop\x1fShape of You — Ed Sheeran",
            "_active_bpm_sync_id": sync_id,
            "_backing_page_bpm_sync_id": sync_id,
            unscoped: 113,
            owned: 140,
            "backing_track_bpm": 113,
            "backing_track_scope": "Selected sections",
            "backing_track_loops": 1,
            "backing_groove_style": "Pop groove",
        }
        filters = gather_backing_filters(session)
        self.assertEqual(filters["backing_track_bpm"], 140)
        self.assertEqual(session["backing_track_bpm"], 140)

    def test_classify_dell_widget_canonical_mismatch(self) -> None:
        trace = {
            "backing_widget_bpm": 125,
            "backing_canonical_bpm": 108,
            "backing_payload_bpm": 108,
            "backing_cloud_bpm": 108,
        }
        self.assertEqual(
            classify_backing_sync_failure_class(trace),
            "dell_widget_canonical_mismatch",
        )

    def test_classify_phone_restore_overwrite_defaults(self) -> None:
        trace = {
            "backing_widget_bpm": 100,
            "backing_cloud_bpm": 125,
            "backing_restore_source": "cloud_restore",
            "backing_widget_scope": "Full song",
            "backing_widget_loops": 2,
            "backing_widget_quick_section": "Full song",
        }
        self.assertEqual(
            classify_backing_sync_failure_class(trace),
            "phone_restore_overwrite_defaults",
        )

    def test_classify_rendered_canonical_mismatch_scope(self) -> None:
        trace = {
            "backing_widget_bpm": 130,
            "backing_canonical_bpm": 130,
            "backing_payload_bpm": 130,
            "backing_cloud_bpm": 130,
            "backing_widget_canonical_mismatch": True,
            "backing_rendered_scope": "Full song",
            "backing_canonical_scope": "Single section",
        }
        self.assertEqual(
            classify_backing_sync_failure_class(trace),
            "rendered_canonical_mismatch",
        )

    def test_bind_rendered_widgets_reconciles_stale_per_song_slider(self) -> None:
        sync_id = "pk::Pop::Song — Artist"
        slider_key = f"backing_track_bpm::{sync_id.replace(':', '_').replace('/', '_').replace(' ', '_')}"
        session = {
            "backing_track_state": {**_OWNED, "backing_track_bpm": 130, "last_write_reason": "cloud"},
            "backing_track_bpm": 130,
            "backing_track_scope": "Single section",
            "backing_track_single_section": "Chorus",
            "backing_track_loops": 3,
            "backing_groove_style": "Rock groove",
            slider_key: 100,
            BACKING_WIDGETS_SEEDED_KEY: True,
        }
        with _live_owner():  # the song on the Backing page owns the saved record
            trace = bind_backing_rendered_widgets_from_canonical(session, sync_id=sync_id, default_bpm=100)
        # Backing state v2 (user, 2026-12-04): a stale slider is put back ON the saved record (130); it never
        # overwrites it ("rendered widget wins" was the snap-back class). Only the musician's own edit changes it.
        self.assertEqual(session["backing_track_state"]["backing_track_bpm"], 130)
        self.assertEqual(session[slider_key], 130)
        self.assertFalse(is_backing_user_dirty(session))

    def test_bind_restores_canonical_on_cloud_restore_mismatch(self) -> None:
        sync_id = "pk::Pop::Song — Artist"
        slider_key = f"backing_track_bpm::{sync_id.replace(':', '_').replace('/', '_').replace(' ', '_')}"
        session = {
            "backing_track_state": {**_OWNED, "backing_track_bpm": 130, "last_write_reason": "cloud_restore"},
            "backing_track_bpm": 130,
            "backing_track_scope": "Single section",
            "backing_track_single_section": "Chorus",
            "backing_track_loops": 3,
            "backing_groove_style": "Rock groove",
            slider_key: 100,
            BACKING_WIDGETS_SEEDED_KEY: True,
            BACKING_RESTORED_KEY: True,
        }
        trace = bind_backing_rendered_widgets_from_canonical(session, sync_id=sync_id, default_bpm=100)
        self.assertEqual(session[slider_key], 130)
        self.assertEqual(trace["backing_rendered_bpm"], 130)
        self.assertEqual(session["_backing_render_bind_reason"], "cloud_restore")

    def test_prepare_preserves_user_bpm_change(self) -> None:
        session = {
            "backing_track_state": {
                "backing_track_scope": "Full song",
                "backing_track_loops": 2,
                "backing_track_bpm": 100,
                "backing_groove_style": "Ballad",
                "last_write_reason": "reconcile_on_load",
            },
            "backing_track_bpm": 125,
            "backing_track_scope": "Full song",
            "backing_track_loops": 2,
            "backing_groove_style": "Ballad",
            BACKING_WIDGETS_SEEDED_KEY: True,
        }
        mark_backing_user_edit(session)
        prepare_backing_page(session)
        self.assertEqual(session["backing_track_bpm"], 125)
        self.assertEqual(session["backing_track_state"]["backing_track_bpm"], 125)

    def test_trace_reports_rendered_widget_keys(self) -> None:
        sync_id = "pk::Pop::Song — Artist"
        slider_key = f"backing_track_bpm::{sync_id.replace(':', '_').replace('/', '_').replace(' ', '_')}"
        session = dict(_SAMPLE)
        write_canonical_backing_state(session, _SAMPLE, reason="backing_edit")
        session[slider_key] = 100
        session["backing_track_loops"] = 1
        trace = collect_backing_persistence_trace(session, sync_id=sync_id)
        self.assertEqual(trace["backing_rendered_bpm_key"], slider_key)
        self.assertEqual(trace["backing_rendered_bpm"], 100)
        self.assertEqual(trace["backing_canonical_bpm"], 108)
        self.assertTrue(trace["backing_widget_canonical_mismatch"])
        self.assertIn("100!=108", trace["backing_rendered_bpm_vs_canonical"])

    def test_collect_rendered_trace_all_controls(self) -> None:
        sync_id = "pk::Pop::Song"
        session = {
            "backing_track_scope": "Single section",
            "backing_track_loops": 3,
            "backing_groove_style": "Rock groove",
            "backing_quick_section": "Verse",
            "backing_track_single_section": "Verse",
            "backing_time_signature": "3/4",
            "backing_time_signature_override": True,
        }
        trace = collect_rendered_backing_widget_trace(session, sync_id=sync_id)
        self.assertEqual(trace["backing_rendered_scope"], "Selected sections")
        self.assertEqual(trace["backing_rendered_loops"], 3)
        self.assertEqual(trace["backing_rendered_groove"], "Rock groove")
        self.assertEqual(trace["backing_rendered_quick_section"], "Verse")
        self.assertEqual(trace["backing_rendered_meter"], "3/4")
        self.assertTrue(trace["backing_rendered_meter_override"])

    def test_record_disk_payload_trace_from_envelope(self) -> None:
        session: dict = {}
        state = {
            "music_workspace_state": {
                "backing_filters": {
                    **_SAMPLE,
                    "backing_track_bpm": 125,
                }
            }
        }
        record_backing_disk_payload_trace(session, state)
        self.assertEqual(session["_music_backing_payload_bpm"], 125)

    def test_flush_after_pending_sync_captures_widget_values(self) -> None:
        session = {
            "backing_track_state": dict(_SAMPLE),
            "backing_track_scope": "Single section",
            "backing_track_single_section": "Verse",
            "backing_track_loops": 1,
            "backing_time_signature": "2/4",
            "backing_time_signature_override": True,
            "backing_track_bpm": 120,
            "backing_groove_style": "Rock groove",
        }
        mark_backing_pending_sync(session)
        flush_backing_edits(session, reason="backing_edit")
        meta = session["backing_track_state"]
        self.assertEqual(meta["backing_track_scope"], "Selected sections")
        self.assertEqual(meta["backing_track_loops"], 1)
        self.assertEqual(meta["backing_time_signature"], "2/4")
        self.assertTrue(meta["backing_time_signature_override"])
        self.assertEqual(meta["backing_track_bpm"], 120)

    def test_meter_two_four_reaches_canonical_after_flush(self) -> None:
        session = {
            "backing_track_state": {
                **_SAMPLE,
                "backing_time_signature": "4/4",
                "backing_time_signature_override": False,
            },
            "backing_time_signature": "2/4",
            "backing_time_signature_override": True,
            "backing_track_scope": "Single section",
            "backing_track_single_section": "Chorus",
            "backing_track_loops": 1,
        }
        flush_backing_edits(session, reason="backing_edit")
        meta = session["backing_track_state"]
        self.assertEqual(meta["backing_time_signature"], "2/4")
        self.assertTrue(meta["backing_time_signature_override"])

    @unittest.skip(_PHASE_C_PAUSED)
    def test_apply_backing_meter_preserves_non_default_without_override_flag(self) -> None:
        from songs.meter_state import (
            BACKING_METER_KEY,
            BACKING_METER_OVERRIDE_KEY,
            apply_backing_meter_for_song,
        )

        session = {
            BACKING_METER_KEY: "2/4",
            BACKING_METER_OVERRIDE_KEY: False,
            "_last_backing_meter_song": "pk::Pop::Song — Artist",
        }
        st = MagicMock()
        st.session_state = session
        applied, override, default = apply_backing_meter_for_song(
            st,
            song_id="pk::Pop::Song — Artist",
            default_time_signature="4/4",
        )
        self.assertEqual(applied, "2/4")
        self.assertTrue(override)
        self.assertEqual(default, "4/4")
        self.assertTrue(st.session_state[BACKING_METER_OVERRIDE_KEY])

    @unittest.skip(_PHASE_C_PAUSED)
    def test_sync_backing_meter_override_from_widget(self) -> None:
        from songs.meter_state import (
            BACKING_METER_KEY,
            BACKING_METER_OVERRIDE_KEY,
            sync_backing_meter_override_from_widget,
        )

        session = {BACKING_METER_KEY: "2/4"}
        meter, override = sync_backing_meter_override_from_widget(session, "4/4")
        self.assertEqual(meter, "2/4")
        self.assertTrue(override)
        self.assertTrue(session[BACKING_METER_OVERRIDE_KEY])

    @unittest.skip(_PHASE_C_PAUSED)
    def test_device_context_includes_timestamps_and_writer(self) -> None:
        st = MagicMock()
        st.session_state = {
            **_SAMPLE,
            "_suite_cloud_fetch_updated_at": "2026-06-09T10:00:00+00:00",
            "_suite_persist_last_save_at": "2026-06-09T10:00:05+00:00",
            "_suite_persist_last_save_cloud": True,
            "_suite_last_cloud_save_payload": {
                "music_workspace_state": {
                    "device_id": "dell-device-uuid",
                    "updated_at": "2026-06-09T10:00:05+00:00",
                    "backing_filters": dict(_SAMPLE),
                }
            },
        }
        ctx = collect_backing_device_context(st, st.session_state)
        self.assertIn("device_id", ctx)
        self.assertEqual(ctx["cloud_updated_at"], "2026-06-09T10:00:00+00:00")
        self.assertEqual(ctx["backing_last_save_at"], "2026-06-09T10:00:05+00:00")
        self.assertEqual(ctx["backing_cloud_writer_device_id"], "dell-device-uuid")

    def test_format_device_compare_includes_all_labels(self) -> None:
        trace = {label: f"val_{label}" for label in BACKING_DEVICE_COMPARE_LABELS}
        text = format_backing_device_compare_trace(trace)
        for label in BACKING_DEVICE_COMPARE_LABELS:
            self.assertIn(f"{label}: val_{label}", text)

    def test_stale_cloud_hint_rendered_differs_from_cloud(self) -> None:
        hint = classify_backing_stale_cloud_hint(
            {
                "backing_rendered_bpm": 130,
                "backing_cloud_bpm": 100,
                "cloud_updated_at": "2026-06-09T09:00:00+00:00",
                "local_updated_at": "2026-06-09T10:00:00+00:00",
            }
        )
        self.assertEqual(hint, "local_newer_than_cloud_fetch")

    def test_trace_includes_device_fields_when_st_passed(self) -> None:
        st = MagicMock()
        st.session_state = dict(_SAMPLE)
        write_canonical_backing_state(st.session_state, _SAMPLE, reason="backing_edit")
        st.session_state["_suite_cloud_fetch_updated_at"] = "2026-06-09T10:00:00+00:00"
        cloud_payload = {
            "backing_track_state": dict(_SAMPLE),
            "music_workspace_state": {"backing_filters": dict(_SAMPLE)},
        }
        trace = collect_backing_persistence_trace(
            st.session_state,
            cloud_payload=cloud_payload,
            st=st,
        )
        self.assertIn("device_id", trace)
        self.assertEqual(trace["cloud_updated_at"], "2026-06-09T10:00:00+00:00")
        self.assertEqual(trace["backing_cloud_scope"], "Selected sections")
        self.assertEqual(trace["backing_cloud_loops"], 4)

    def test_resolve_trace_cloud_prefers_last_write_payload(self) -> None:
        session = {
            "backing_track_state": {
                **_SAMPLE,
                "backing_track_scope": "Single section",
                "backing_track_loops": 1,
                "backing_time_signature": "2/4",
                "backing_time_signature_override": True,
            },
            "_suite_persist_last_save_cloud": True,
            "_suite_last_cloud_save_payload": {
                "backing_track_state": {
                    "backing_track_scope": "Single section",
                    "backing_track_loops": 1,
                    "backing_time_signature": "2/4",
                },
                "music_workspace_state": {
                    "backing_filters": {
                        "backing_track_scope": "Single section",
                        "backing_track_loops": 1,
                        "backing_time_signature": "2/4",
                    }
                },
            },
        }
        _envelope, cloud = resolve_backing_trace_payloads(MagicMock(), session)
        trace = collect_backing_persistence_trace(session, cloud_payload=cloud)
        self.assertEqual(trace["cloud_payload_backing_scope"], "Selected sections")
        self.assertEqual(trace["cloud_payload_backing_loops"], 1)
        self.assertEqual(trace["cloud_payload_backing_meter"], "2/4")
        self.assertEqual(session.get("_backing_cloud_payload_source"), "last_write")

    def test_write_canonical_skips_widget_keys_after_user_edits_enabled(self) -> None:
        session = {
            BACKING_USER_EDITS_ALLOWED_KEY: True,
            "backing_groove_style": "Jazz swing",
            "backing_track_state": dict(_SAMPLE),
        }
        write_canonical_backing_state(
            session,
            {**_SAMPLE, "backing_groove_style": "Rock groove"},
            reason="stop",
        )
        self.assertEqual(session["backing_groove_style"], "Jazz swing")
        # Backing state v2 (user, 2026-12-04): Stop persists; it never changes the saved Feel.
        self.assertEqual(session["backing_track_state"]["backing_groove_style"], "Jazz swing")

    def test_flush_stop_does_not_mutate_widget_backed_filters(self) -> None:
        session = {
            BACKING_USER_EDITS_ALLOWED_KEY: True,
            "backing_track_state": dict(_SAMPLE),
            "backing_groove_style": "Jazz swing",
            "backing_track_scope": "Full song",
            "backing_transport_status": "playing",
            "_backing_autoplay": True,
        }
        session["backing_transport_status"] = "stopped"
        session["_backing_autoplay"] = False
        flush_backing_edits(session, reason="stop")
        self.assertEqual(session["backing_groove_style"], "Jazz swing")
        self.assertEqual(session["backing_track_state"]["backing_transport_status"], "stopped")
        self.assertFalse(session["backing_track_state"]["backing_autoplay"])

    def test_seed_multi_sections_prefers_verse_and_real_chorus(self) -> None:
        from backing_track_state import seed_backing_multi_sections_for_widget

        session: dict = {}
        names = [
            "Intro",
            "Verse 1",
            "Pre-Chorus 1",
            "Chorus 1",
            "Verse 2",
            "Chorus 2",
        ]
        got = seed_backing_multi_sections_for_widget(session, names)
        self.assertEqual(got, ["Verse 1", "Chorus 1"])
        self.assertEqual(session.get("backing_track_multi_sections"), ["Verse 1", "Chorus 1"])

    def test_seed_multi_sections_keeps_canon_verse_only_after_user_edit(self) -> None:
        """Empty remount must not re-invent Chorus after Verse-only user edit."""
        from backing_track_state import (
            BACKING_USER_EDITS_ALLOWED_KEY,
            seed_backing_multi_sections_for_widget,
            write_canonical_backing_state,
        )

        names = ["Intro", "Verse 1", "Pre-Chorus 1", "Chorus 1", "Verse 2"]
        session: dict = {BACKING_USER_EDITS_ALLOWED_KEY: True}
        write_canonical_backing_state(
            session,
            {
                "backing_track_scope": "Selected sections",
                "backing_track_multi_sections": ["Verse 1"],
                "backing_track_loops": 1,
                "backing_track_bpm": 96,
                "backing_groove_style": "Pop groove",
                "backing_time_signature": "4/4",
            },
            reason="test",
            local_edit=True,
        )
        # Widget emptied by remount noise.
        session["backing_track_multi_sections"] = []
        got = seed_backing_multi_sections_for_widget(session, names)
        self.assertEqual(got, ["Verse 1"])
        self.assertEqual(session.get("backing_track_multi_sections"), ["Verse 1"])

    def test_pending_bind_pushes_canon_feel_even_when_dirty(self) -> None:
        """Dirty+pending must still push Pop canon into a lagging Blues widget."""
        from backing_key_cycle import BACKING_KEY_CYCLE_SETTINGS_PENDING_KEY

        session = {
            BACKING_KEY_CYCLE_SETTINGS_PENDING_KEY: True,
            BACKING_DIRTY_KEY: True,
            BACKING_USER_EDIT_INTENT_KEY: True,
            "backing_track_state": {
                **_SAMPLE,
                "backing_groove_style": "Pop groove",
                "last_write_reason": "backing_edit",
            },
            "backing_groove_style": "Blues groove",
            "backing_track_bpm": 82,
            BACKING_WIDGETS_SEEDED_KEY: True,
        }
        bind_backing_rendered_widgets_from_canonical(
            session, sync_id="pk::Pop::Shape", default_bpm=82
        )
        self.assertEqual(session.get("backing_groove_style"), "Pop groove")

    def test_flush_pending_rejects_audible_feel_lag(self) -> None:
        """Lagging Blues widget must not overwrite Pop canon while Pending."""
        from backing_key_cycle import BACKING_KEY_CYCLE_SETTINGS_PENDING_KEY
        from backing_track_state import flush_backing_edits, write_canonical_backing_state

        session: dict = {
            BACKING_KEY_CYCLE_SETTINGS_PENDING_KEY: True,
            BACKING_DIRTY_KEY: True,
            BACKING_USER_EDIT_INTENT_KEY: True,
            BACKING_PENDING_SYNC_KEY: True,
            "_kc_audible_groove": "Blues groove",
            "_last_backing_signature": (
                "Shape of You",
                "Bm",
                "Intermediate",
                "Blues groove",
                82,
                "4/4",
                1,
                ("Verse 1", "Chorus 1"),
                "Strong",
                False,
            ),
            "backing_groove_style": "Blues groove",
            "backing_track_bpm": 82,
            "backing_track_scope": "Selected sections",
            "backing_track_loops": 1,
            "backing_time_signature": "4/4",
        }
        write_canonical_backing_state(
            session,
            {
                "backing_track_bpm": 82,
                "backing_groove_style": "Pop groove",
                "backing_time_signature": "4/4",
                "backing_track_scope": "Selected sections",
                "backing_track_loops": 1,
            },
            reason="test_pop_commit",
            local_edit=True,
        )
        session["backing_groove_style"] = "Blues groove"
        flush_backing_edits(session, reason="backing_edit")
        canon = session.get("backing_track_state") or {}
        self.assertEqual(canon.get("backing_groove_style"), "Pop groove")
        self.assertEqual(session.get("backing_groove_style"), "Pop groove")


if __name__ == "__main__":
    unittest.main()
