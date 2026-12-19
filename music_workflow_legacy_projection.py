"""One-way projection from authoritative workflow blob → legacy session keys (Commit 2)."""

from __future__ import annotations

import copy
from typing import Any

from music_workflow_state_store import (
    WorkflowStateBlob,
    record_compat_fallback,
    record_legacy_field_read,
)

# Legacy keys written by projection (documented for dev diagnostics / migration).
PROJECTED_LEGACY_KEYS: dict[str, tuple[str, ...]] = {
    "song_based_improvisation": (
        "display_key",
        "concert_key",
        "_pending_display_key",
        "improv_song_concert_sections",
    ),
    "mission_jam": (
        "display_key",
        "concert_key",
        "_pending_display_key",
        "improv_song_concert_sections",
        "ii_selected_chord",
        "ii_selected_section",
        "ii_selected_chord_index",
        "improv_active_mission",
        "improv_mission_pick",
        "improv_intelligence_tab",
        "creative_improv_intelligence_tab",
    ),
    "style_jam": (
        "improv_entry_mode",
        "improv_style_key",
        "improv_style",
        "improv_mood",
        "improv_groove",
        "improv_style_bpm",
        "improv_generated_sections",
        "display_key",
        "concert_key",
        "_pending_display_key",
    ),
    "jam_session_generator": (
        "improv_entry_mode",
        "improv_jam_key",
        "improv_jam_style",
        "improv_jam_mood",
        "improv_jam_bpm",
        "improv_jam_session",
        "display_key",
        "concert_key",
    ),
    "regular_catalog_backing": ("studio_page",),
    "regular_custom_backing": ("studio_page",),
    "entry_jam": ("improv_entry_mode", "display_key", "concert_key"),
}


def _practice_key_token(blob: WorkflowStateBlob) -> str:
    tonic = str(blob.keys.practice_tonic or "C").strip() or "C"
    mode = str(blob.keys.practice_mode or "major").strip().lower()
    if mode == "minor":
        return f"{tonic}m" if not tonic.endswith("m") else tonic
    return tonic


def _section_map_total_chords(section_map: dict[str, list[str]] | None) -> int:
    if not isinstance(section_map, dict) or not section_map:
        return 0
    return sum(len(v) for v in section_map.values() if isinstance(v, list))


def _concert_sections_for_legacy_projection(
    session: dict[str, Any],
    blob: WorkflowStateBlob,
    *,
    owner: str,
) -> dict[str, list[str]] | None:
    """Never project a one-chord mission slice onto improv_song_concert_sections."""
    if owner == "mission_jam":
        try:
            from music_workflow_song_practice import rehydrate_full_song_concert_sections

            full = rehydrate_full_song_concert_sections(
                session,
                source="legacy_projection_mission_guard",
            )
            if _section_map_total_chords(full) > 1:
                return full
        except ImportError:
            pass
    if isinstance(blob.section_map, dict) and _section_map_total_chords(blob.section_map) > 1:
        return copy.deepcopy(blob.section_map)
    return None


def clear_incompatible_legacy_fields(session: dict[str, Any], owner: str) -> list[str]:
    """Remove transient fields that conflict with the active workflow owner."""
    cleared: list[str] = []
    if owner == "mission_jam":
        for key in ("improv_generated_sections",):
            if session.pop(key, None) is not None:
                cleared.append(key)
        try:
            from generated_jam_key_context import deactivate_generated_jam_key_ownership

            deactivate_generated_jam_key_ownership(session, pre_widget=True)
            cleared.append("generated_jam_ownership")
        except ImportError:
            pass
    elif owner in {"style_jam", "jam_session_generator"}:
        pass
    elif owner == "song_based_improvisation":
        if str(session.get("improv_intelligence_tab") or "") == "Missions":
            pass
    record_compat_fallback(session, "clear_incompatible_legacy_fields", owner)
    return cleared


class RequiresPreWidgetActivation(RuntimeError):
    """Legacy projection cannot run after Streamlit widgets exist."""

    def __init__(self, owner: str, *, field: str = "display_key") -> None:
        self.owner = owner
        self.field = field
        super().__init__(f"requires_pre_widget_activation:{owner}:{field}")


def _project_session_field(
    session: dict[str, Any],
    key: str,
    value: Any,
    *,
    authoritative_projection: bool = True,
) -> None:
    try:
        from music_workflow_restore_guard import block_legacy_overwrite

        if block_legacy_overwrite(
            session,
            key,
            caller="legacy_projection",
            value=value,
            authoritative_projection=authoritative_projection,
        ):
            return
    except ImportError:
        pass
    try:
        from session_widget_safe import WIDGET_BOUND_KEYS, safe_session_assign, widgets_likely_instantiated
    except ImportError:
        session[key] = value
        return
    try:
        from creative_mission_config_persistence import MISSION_WIDGET_SESSION_KEYS
    except ImportError:
        MISSION_WIDGET_SESSION_KEYS = frozenset()  # type: ignore[misc,assignment]
    if key in WIDGET_BOUND_KEYS or key in MISSION_WIDGET_SESSION_KEYS:
        safe_session_assign(session, key, value)
        return
    if key in {"display_key", "concert_key"} and widgets_likely_instantiated(session):
        try:
            from session_widget_safe import safe_assign_display_key

            safe_assign_display_key(session, str(value))
            return
        except ImportError:
            pass
    session[key] = value


def _explicit_mission_chord_outranks_blob(
    session: dict[str, Any], blob: WorkflowStateBlob
) -> bool:
    """True when a newer explicit chord click must survive this blob restore.

    The click is only allowed to win while it still describes what is open: the
    same Mission and the same source song. A click left over from another
    Mission or another song must not block a legitimate restore, which is what
    keeps refresh / reboot and Mission switching working.
    """
    click = session.get("_mission_chord_click_authority")
    if not isinstance(click, dict):
        return False
    chord = str(click.get("chord") or "").strip()
    if not chord:
        return False
    if chord == str(blob.selected_chord_symbol or "").strip() and str(
        click.get("section") or ""
    ).strip() == str(blob.selected_section or "").strip():
        # Nothing to protect — they already agree.
        return False

    live_mission = str(
        session.get("improv_active_mission") or session.get("improv_mission_pick") or ""
    ).strip()
    click_mission = str(click.get("mission_id") or "").strip()
    if click_mission and live_mission and click_mission != live_mission:
        return False
    blob_mission = str(getattr(blob, "mission_type", "") or getattr(blob, "mission_id", "") or "").strip()
    if click_mission and blob_mission and click_mission != blob_mission:
        return False

    live_source = str(
        session.get("active_catalog_pick_key") or session.get("active_song_id") or ""
    ).strip()
    click_source = str(click.get("source_identity") or "").strip()
    if click_source and live_source and click_source != live_source:
        return False

    return True


def restore_workflow_blob_to_session(session: dict[str, Any], blob: WorkflowStateBlob) -> None:
    """Apply authoritative blob fields to session (full restore, not display-only)."""
    owner = str(blob.workflow_owner or "").strip()
    mutation_source = str(session.get("_music_workflow_projection_mutation_source") or "").strip()
    skip_parent_practice_key = mutation_source in {
        "apply_atomic_mission_chord",
        "mission_example_save",
    }
    key_token = _practice_key_token(blob)
    if owner in {"song_based_improvisation", "mission_jam"}:
        projected_sections = _concert_sections_for_legacy_projection(session, blob, owner=owner)
        if owner == "mission_jam" and skip_parent_practice_key:
            try:
                from music_workflow_song_practice import rehydrate_full_song_concert_sections

                # Chord/example paths must not project Practice Key from the song blob.
                # Only refresh concert sections under the already-authoritative live key.
                rehydrate_full_song_concert_sections(
                    session,
                    source=f"skip_mission_projection_sections:{mutation_source}",
                )
            except ImportError:
                pass
        elif projected_sections:
            session["improv_song_concert_sections"] = projected_sections
        if blob.song_id:
            record_legacy_field_read(session, "active_catalog_pick_key", adapter="restore")
        # A blob kept for ANOTHER song must not set this song's Practice Key (e.g. the song that was active before an explicit
        # Set as Active): its key belongs to that song's own record.
        _other_song = False
        try:
            from music_workflow_song_practice import song_practice_storage_id

            _live_song_id = str(song_practice_storage_id(session)[1] or "").strip()
            _other_song = bool(blob.song_id and _live_song_id and str(blob.song_id).strip() != _live_song_id)
        except Exception:
            _other_song = False
        if not (owner == "mission_jam" and skip_parent_practice_key) and not _other_song:
            try:
                from creative_key_sync import apply_creative_concert_key

                apply_creative_concert_key(
                    session, key_token, source=f"workflow_restore_{owner}", owner=str(owner or "")
                )
            except ImportError:
                pass
            _project_session_field(session, "display_key", key_token)
            _project_session_field(session, "concert_key", key_token)
            session["_pending_display_key"] = key_token
    if owner == "mission_jam":
        _project_session_field(session, "improv_intelligence_tab", "Missions")
        session["creative_improv_intelligence_tab"] = "Missions"
        # An explicit chord click wins over the blob, for the same reason the
        # Mission-type pick below does. mutate_mission_chord_selection defers the
        # blob commit whenever the active workflow pointer is not mission_jam
        # (CHORD_OWNER_ACTIVATE_DEFERRED), so the blob still names the chord that
        # was selected before the click. Projecting it back is what made older
        # chords reappear on every surface bound to ii_selected_chord.
        if not _explicit_mission_chord_outranks_blob(session, blob):
            if blob.selected_chord_symbol:
                _project_session_field(session, "ii_selected_chord", blob.selected_chord_symbol)
            if blob.selected_section:
                _project_session_field(session, "ii_selected_section", blob.selected_section)
            _project_session_field(
                session, "ii_selected_chord_index", int(blob.selected_chord_index or 0)
            )
        if blob.mission_type:
            mission_tok = str(blob.mission_type)
            # An explicit Mission-type pick wins over the blob. The blob still
            # names the Mission that was active when it was saved, so projecting
            # it back would overwrite the selector the musician just changed —
            # including the widget key, which is why it visibly snapped back.
            # The canonical mission config is the authority for Mission type.
            try:
                from creative_mission_config_persistence import mission_pick_user_event_is_current
                from mission_practice_context import authoritative_mission_type

                if mission_pick_user_event_is_current(session):
                    picked = str(authoritative_mission_type(session) or "").strip()
                    if picked:
                        mission_tok = picked
            except ImportError:
                pass
            _project_session_field(session, "improv_active_mission", mission_tok)
            _project_session_field(session, "improv_mission_pick", mission_tok)
        try:
            from generated_jam_key_context import deactivate_generated_jam_key_ownership

            deactivate_generated_jam_key_ownership(session, pre_widget=True)
        except ImportError:
            pass
        try:
            from workflow_musical_authority import ACTIVE_WORKFLOW_OWNER_KEY

            from music_workflow_mutation import set_legacy_owner_compat_hint

            set_legacy_owner_compat_hint(session, "mission_jam")
        except ImportError:
            pass
    elif owner == "style_jam":
        session["improv_entry_mode"] = "Style Jam Mode"
        session["improv_style_key"] = key_token
        skip_style_controls = False
        try:
            from session_widget_safe import widgets_likely_instantiated

            skip_style_controls = bool(widgets_likely_instantiated(session))
        except ImportError:
            skip_style_controls = False
        if str(mutation_source or "") in {
            "on_improv_style_jam_setting_change",
            "on_improv_jam_setting_change",
        }:
            skip_style_controls = True
        if not skip_style_controls:
            session["improv_style"] = str(blob.style or blob.generated_session_id or "").strip()
            if str(blob.mood or "").strip():  # an empty mood would show the first option (Bright)
                session["improv_mood"] = str(blob.mood).strip()
            session["improv_groove"] = str(blob.groove or "").strip()
            if blob.tempo_bpm:
                session["improv_style_bpm"] = int(blob.tempo_bpm)
        if blob.section_map:
            session["improv_generated_sections"] = copy.deepcopy(blob.section_map)
        try:
            from creative_key_sync import apply_creative_concert_key, IMPROV_STYLE_KEY_TRACKER

            apply_creative_concert_key(
                session, key_token, source="workflow_restore_style_jam", owner="style_jam"
            )
            session[IMPROV_STYLE_KEY_TRACKER] = key_token
        except ImportError:
            pass
        try:
            from music_workflow_mutation import set_legacy_owner_compat_hint

            set_legacy_owner_compat_hint(session, "style_jam")
        except ImportError:
            pass
    elif owner == "jam_session_generator":
        session["improv_entry_mode"] = "Jam Session Generator"
        session["improv_jam_key"] = key_token
        skip_jam_controls = False
        try:
            from session_widget_safe import widgets_likely_instantiated

            skip_jam_controls = bool(widgets_likely_instantiated(session))
        except ImportError:
            skip_jam_controls = False
        if str(mutation_source or "") in {
            "on_improv_style_jam_setting_change",
            "on_improv_jam_setting_change",
        }:
            skip_jam_controls = True
        if not skip_jam_controls:
            session["improv_jam_style"] = str(blob.style or "").strip()
            if str(blob.mood or "").strip():  # an empty mood would show the first option (Bright)
                session["improv_jam_mood"] = str(blob.mood).strip()
            if blob.tempo_bpm:
                session["improv_jam_bpm"] = int(blob.tempo_bpm)
        try:
            from improv_jam_session_projection import build_improv_jam_session_from_blob, set_improv_jam_session

            existing = session.get("improv_jam_session") if isinstance(session.get("improv_jam_session"), dict) else {}
            jam = build_improv_jam_session_from_blob(blob, existing=existing)
            set_improv_jam_session(
                session,
                jam,
                writer="restore_workflow_blob_to_session",
                phase="jam_session_generator",
            )
        except ImportError:
            jam: dict[str, Any] = {}
            if isinstance(session.get("improv_jam_session"), dict):
                jam = copy.deepcopy(session["improv_jam_session"])
            if blob.generated_session_id:
                jam["id"] = blob.generated_session_id
            if blob.section_map:
                jam["sections"] = copy.deepcopy(blob.section_map)
            if jam:
                session["improv_jam_session"] = jam
        try:
            from creative_key_sync import apply_creative_concert_key, IMPROV_JAM_KEY_TRACKER
            from generated_jam_key_context import activate_generated_jam_key_ownership

            apply_creative_concert_key(
                session, key_token, source="workflow_restore_jam_gen", owner="jam_session_generator"
            )
            session[IMPROV_JAM_KEY_TRACKER] = key_token
            activate_generated_jam_key_ownership(session, entry_mode="Jam Session Generator")
        except ImportError:
            pass
        try:
            from music_workflow_mutation import set_legacy_owner_compat_hint

            set_legacy_owner_compat_hint(session, "jam_session_generator")
        except ImportError:
            pass
    elif owner == "song_based_improvisation":
        try:
            from music_workflow_mutation import set_legacy_owner_compat_hint

            set_legacy_owner_compat_hint(session, "song_based_improvisation")
        except ImportError:
            pass
    # Navigation routes are never applied from blob restore (Commit 3 B2).
    if blob.return_to_source_route or blob.return_route:
        session["_music_workflow_return_route"] = str(blob.return_to_source_route or blob.return_route or "")


def project_active_blob_to_legacy_session(
    session: dict[str, Any],
    blob: WorkflowStateBlob,
    *,
    allow_widget_phase_user_key: bool = False,
) -> dict[str, Any]:
    """One-way compatibility projection after activation — does not mutate store or pointer."""
    owner = str(blob.workflow_owner or "").strip()
    if not allow_widget_phase_user_key:
        try:
            from session_widget_safe import widgets_likely_instantiated

            if widgets_likely_instantiated(session) and owner in {
                "mission_jam",
                "style_jam",
                "jam_session_generator",
                "song_based_improvisation",
            }:
                session["_music_workflow_projection_diag"] = {
                    "blocked": True,
                    "reason": "requires_pre_widget_activation",
                    "owner": owner,
                }
                try:
                    from music_workflow_projection_diagnostics import record_requires_pre_widget_activation

                    record_requires_pre_widget_activation(
                        session,
                        RequiresPreWidgetActivation(owner),
                        path_class="legacy_projection",
                        workflow_owner=owner,
                        mutation_source=str(session.get("_music_workflow_projection_mutation_source") or ""),
                    )
                except ImportError:
                    pass
                raise RequiresPreWidgetActivation(owner)
        except ImportError:
            pass
    cleared = clear_incompatible_legacy_fields(session, owner)
    restore_workflow_blob_to_session(session, blob)
    projected = list(PROJECTED_LEGACY_KEYS.get(owner, ()))
    for k in projected:
        record_legacy_field_read(session, k, adapter="projection")
    return {"owner": owner, "projected_keys": projected, "cleared": cleared}


__all__ = [
    "PROJECTED_LEGACY_KEYS",
    "RequiresPreWidgetActivation",
    "clear_incompatible_legacy_fields",
    "project_active_blob_to_legacy_session",
    "restore_workflow_blob_to_session",
]
