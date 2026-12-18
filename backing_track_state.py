"""Canonical Backing Track page filters — scope, tempo, groove, meter, volume."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any

BACKING_STATE_KEY = "backing_track_state"
BACKING_DIRTY_KEY = "backing_track_state_dirty"
BACKING_LOCAL_EDIT_TS_KEY = "backing_track_state_last_local_edit_ts"
BACKING_USER_EDIT_INTENT_KEY = "_backing_user_edit_intent"
BACKING_USER_EDITS_ALLOWED_KEY = "_backing_user_edits_allowed"
BACKING_PENDING_SYNC_KEY = "_backing_filters_pending_sync"
BACKING_RESTORED_KEY = "_backing_track_state_cloud_restored"
BACKING_TRANSPORT_PREPARED_RUN_KEY = "_backing_transport_prepared_for_run"
BACKING_PRESENTATION_SESSION_ID_KEY = "_backing_presentation_session_id"


def _session_key_names(session: Any) -> list[str]:
    """Key names without Streamlit rebuilding every value (see session_key_names.py)."""
    try:
        from session_key_names import session_key_names

        return session_key_names(session)
    except ImportError:
        return list(session.keys())


def backing_presentation_is_initialized(session: dict, source_id: str) -> bool:
    """Whether Play has initialized the visible experience for this source."""
    source_id = str(source_id or "").strip()
    return bool(
        source_id
        and str(session.get(BACKING_PRESENTATION_SESSION_ID_KEY) or "").strip()
        == source_id
    )


# Karaoke Set (user rule 2026-11-18): Lead Sheet On / Off is a SET-level choice -- turned on during a set it
# stays on for every following song until the singer turns it off. The Karaoke owner's set model starts / stops
# it (karaoke_mode.KARAOKE_SET_LEAD_SHEET_OPEN_KEY, same literal); only the explicit Lead Sheet choice writes it
# while a set is active, and advancing to the next song keeps it.
KARAOKE_SET_LEAD_SHEET_OPEN_KEY = "_karaoke_set_lead_sheet_open"


def _karaoke_set_active(session: Any) -> bool:
    try:
        import karaoke_mode as km

        return bool(km.is_karaoke_session_active(session))
    except Exception:
        return False


def karaoke_set_lead_sheet_choice(session: Any) -> bool | None:
    """The Lead Sheet On / Off the singer chose during the active Karaoke Set; None outside a set or before a choice."""
    if not _karaoke_set_active(session):
        return None
    choice = session.get(KARAOKE_SET_LEAD_SHEET_OPEN_KEY)
    return None if choice is None else bool(choice)


def note_karaoke_set_lead_sheet_choice(session: Any, open_: bool) -> None:
    """Record an explicit Lead Sheet On / Off as the set's choice (no-op outside an active Karaoke Set)."""
    if _karaoke_set_active(session):
        session[KARAOKE_SET_LEAD_SHEET_OPEN_KEY] = bool(open_)


def initialize_backing_presentation(session: dict, source_id: str) -> bool:
    """Open the song/playback experience after an explicit Play gesture.

    Returns True only when this initializes a different source. A stale Lead
    Sheet flag from a prior song must not auto-open the new source -- except
    the singer's own On / Off during an active Karaoke Set, which every song
    of the set follows.
    """
    source_id = str(source_id or "").strip()
    if not source_id:
        return False
    already_initialized = backing_presentation_is_initialized(session, source_id)
    session[BACKING_PRESENTATION_SESSION_ID_KEY] = source_id
    if not already_initialized:
        set_choice = karaoke_set_lead_sheet_choice(session)
        session["backing_lead_sheet_open"] = bool(set_choice) if set_choice is not None else False
        session.pop("_pending_open_backing_lead_sheet", None)
    return not already_initialized


def backing_lead_sheet_is_open(session: dict, source_id: str) -> bool:
    """Return Lead Sheet state only for an explicitly initialized source."""
    if not backing_presentation_is_initialized(session, source_id):
        session["backing_lead_sheet_open"] = False
        session.pop("_pending_open_backing_lead_sheet", None)
        return False
    return bool(session.get("backing_lead_sheet_open", False))

BACKING_SCOPE_CHOICES = (
    "Full song",
    "Selected sections",
    "Single section",
    "Multiple selected sections",
)

BACKING_LOOPS_MIN = 1
BACKING_LOOPS_MAX = 10
BACKING_LOOPS_DEFAULT = 2
BACKING_VOLUME_DEFAULT = 0.75

# Live Streamlit widget keys — must match gather_backing_filters + envelope fields.
BACKING_METER_WIDGET_KEY = "backing_time_signature"
BACKING_METER_OVERRIDE_WIDGET_KEY = "backing_time_signature_override"
# Song (sync_id) a genuine override was chosen for; persisted with the override flag.
BACKING_METER_OVERRIDE_SONG_KEY = "backing_time_signature_override_song"
BACKING_SCOPE_WIDGET_KEY = "backing_track_scope"
BACKING_SINGLE_SECTION_WIDGET_KEY = "backing_track_single_section"
BACKING_MULTI_SECTIONS_WIDGET_KEY = "backing_track_multi_sections"
BACKING_LOOPS_WIDGET_KEY = "backing_track_loops"
BACKING_QUICK_SECTION_WIDGET_KEY = "backing_quick_section"
# The musician's last Selected sections for one song (user, 2026-11-28): Full Song does not erase them and
# Selected sections brings them back. Session-only; never part of a take signature or the saved settings.
BACKING_REMEMBERED_SECTIONS_KEY = "_backing_remembered_sections"

BACKING_DURABLE_WIDGET_KEYS = frozenset(
    {
        BACKING_METER_WIDGET_KEY,
        BACKING_METER_OVERRIDE_WIDGET_KEY,
        BACKING_SCOPE_WIDGET_KEY,
        BACKING_SINGLE_SECTION_WIDGET_KEY,
        BACKING_MULTI_SECTIONS_WIDGET_KEY,
        BACKING_LOOPS_WIDGET_KEY,
        BACKING_QUICK_SECTION_WIDGET_KEY,
        "backing_track_bpm",
        "backing_groove_style",
    }
)

BACKING_SCALAR_KEYS = (
    "backing_track_scope",
    "backing_track_single_section",
    "backing_track_multi_sections",
    "backing_track_loops",
    "backing_track_bpm",
    "backing_groove_style",
    "backing_volume",
    "backing_time_signature",
    "backing_time_signature_override",
    "backing_quick_section",
    "backing_autoplay",
    "backing_transport_status",
)

_DURABLE_FILTER_KEYS = (
    "backing_track_scope",
    "backing_track_single_section",
    "backing_track_multi_sections",
    "backing_track_loops",
    "backing_track_bpm",
    "backing_groove_style",
    "backing_volume",
    "backing_time_signature",
    "backing_time_signature_override",
    "backing_quick_section",
    "backing_autoplay",
    "backing_transport_status",
)

BACKING_WIDGETS_SEEDED_KEY = "_backing_durable_widgets_seeded"

BACKING_DEVICE_COMPARE_LABELS: tuple[str, ...] = (
    "device_id",
    "trace_captured_at",
    "cloud_updated_at",
    "local_updated_at",
    "backing_last_save_at",
    "backing_local_edit_at",
    "backing_last_write",
    "last_save_cloud",
    "cloud_payload_source",
    "backing_cloud_writer_device_id",
    "backing_cloud_writer_updated_at",
    "backing_rendered_bpm",
    "backing_rendered_scope",
    "backing_rendered_loops",
    "backing_rendered_groove",
    "backing_rendered_meter",
    "backing_rendered_meter_override",
    "backing_canonical_bpm",
    "backing_canonical_scope",
    "backing_canonical_loops",
    "backing_canonical_groove",
    "backing_canonical_meter",
    "backing_payload_bpm",
    "backing_payload_scope",
    "backing_payload_loops",
    "backing_payload_groove",
    "backing_cloud_bpm",
    "backing_cloud_scope",
    "backing_cloud_loops",
    "backing_cloud_groove",
    "backing_cloud_meter",
    "backing_widget_canonical_mismatch",
    "backing_sync_failure_class",
    "backing_stale_cloud_hint",
    "backing_user_edit_intent",
    "backing_user_edits_allowed",
)

__all__ = (
    "SETTINGS_FIELDS",
    "BACKING_FAST_START_KEY",
    "backing_take_id",
    "fast_start_allowed",
    "fast_start_verdict",
    "own_settings_record",
    "project_own_settings_onto_controls",
    "note_backing_edit_fields",
    "settings_write_class",
    "settings_write_policy",
    "SIGNATURE_SECTIONS_INDEX",
    "scope_heard_while_preparing",
    "KARAOKE_PRE_SET_SCOPE_KEY",
    "KARAOKE_SET_LEAD_SHEET_OPEN_KEY",
    "karaoke_set_lead_sheet_choice",
    "note_karaoke_set_lead_sheet_choice",
    "restore_pre_set_scope",
    "snapshot_pre_set_scope",
    "BACKING_DIRTY_KEY",
    "BACKING_LOOPS_DEFAULT",
    "BACKING_PENDING_SYNC_KEY",
    "BACKING_PRESENTATION_SESSION_ID_KEY",
    "BACKING_RESTORED_KEY",
    "BACKING_SCALAR_KEYS",
    "BACKING_SCOPE_CHOICES",
    "BACKING_STATE_KEY",
    "BACKING_VOLUME_DEFAULT",
    "BACKING_DURABLE_WIDGET_KEYS",
    "BACKING_LOOPS_WIDGET_KEY",
    "BACKING_METER_OVERRIDE_WIDGET_KEY",
    "BACKING_METER_WIDGET_KEY",
    "BACKING_QUICK_SECTION_WIDGET_KEY",
    "BACKING_SCOPE_WIDGET_KEY",
    "BACKING_SINGLE_SECTION_WIDGET_KEY",
    "backing_lead_sheet_is_open",
    "backing_presentation_is_initialized",
    "initialize_backing_presentation",
    "apply_backing_source_state_from_ami",
    "apply_cloud_backing_state_if_allowed",
    "canonical_backing_filters",
    "clear_backing_local_edit",
    "collect_backing_persistence_trace",
    "commit_backing_canonical_blob_only",
    "commit_backing_state_from_session",
    "coerce_backing_groove_for_widget",
    "flush_backing_edits",
    "gather_backing_filters",
    "is_backing_locally_dirty",
    "begin_backing_page_widget_phase",
    "enable_backing_user_edits",
    "is_backing_user_dirty",
    "mark_backing_local_edit",
    "mark_backing_user_edit",
    "mark_backing_pending_sync",
    "normalize_backing_groove",
    "normalize_backing_scope",
    "resolve_selected_section_names",
    "ensure_playback_section_names",
    "reset_backing_playback_scope_to_full_song",
    "seed_backing_multi_sections_for_widget",
    "backing_canonical_playback_seed",
    "backing_canonical_meter_seed",
    "backing_filters_for_workspace_envelope",
    "classify_backing_sync_failure_class",
    "BACKING_DEVICE_COMPARE_LABELS",
    "bind_backing_rendered_widgets_from_canonical",
    "collect_backing_device_context",
    "collect_rendered_backing_widget_trace",
    "format_backing_device_compare_trace",
    "has_restored_backing_canonical",
    "record_backing_disk_payload_trace",
    "resolve_backing_trace_payloads",
    "snapshot_backing_path_trace",
    "sync_backing_session_keys_for_save",
    "seed_backing_widgets_from_canonical",
    "prepare_backing_bpm_for_widget",
    "prepare_backing_durable_widgets",
    "prepare_backing_meter_for_widget",
    "prepare_backing_page",
    "prepare_backing_scope_for_widget",
    "render_backing_state_debug",
    "strip_durable_backing_snapshot_keys",
    "sync_backing_scope_widgets_after_user_edit",
    "remember_backing_sections",
    "remembered_backing_sections",
    "write_canonical_backing_state",
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def is_backing_locally_dirty(session: dict[str, Any]) -> bool:
    return bool(session.get(BACKING_DIRTY_KEY))


def is_backing_user_dirty(session: dict[str, Any]) -> bool:
    """True only when the user changed a Backing widget after page load."""
    return bool(session.get(BACKING_DIRTY_KEY)) and bool(session.get(BACKING_USER_EDIT_INTENT_KEY))


def mark_backing_local_edit(session: dict[str, Any]) -> None:
    session[BACKING_DIRTY_KEY] = True
    session[BACKING_LOCAL_EDIT_TS_KEY] = _utc_now_iso()


# --- settings version (user, 2026-12-03) -------------------------------------------------------------------------------
# The Backing settings carry a VERSION that only a genuine user edit (a Backing control's own on_change) increases.
# Every saved record is stamped with it. A saved / cloud copy of the Backing settings is applied only when its version
# is NEWER than this session's: the app's own writes come back with the same version and are ignored; a delayed,
# out-of-order or older copy (another device's, an earlier autosave's) can never replace a newer edit; a fresh
# session (version 0) restores normally. No clocks or timing allowances: save timestamps (which run on different
# clocks - Supabase vs the app container) are not consulted.
BACKING_SETTINGS_REV_FIELD = "settings_rev"
BACKING_SETTINGS_REV_KEY = "_backing_settings_rev"
BACKING_USER_EDIT_OWNER_KEY = "_backing_user_edit_owner"
# The source the Backing controls on screen were DRAWN for (set where the page draws them). A control callback runs at
# the START of the next run - after a source switch has already moved the current owner - so the edit is stamped with
# the source whose controls the musician actually touched, never the one that has just become active (a stale value
# the browser re-sends after a switch must not become the new song's own setting; user, 2026-12-03).
BACKING_CONTROLS_DRAWN_FOR_KEY = "_backing_controls_drawn_for"
# The source a PENDING (dirty, not yet saved) Backing edit belongs to - stamped on every dirty mark, genuine or not.
# A pending edit left over from one source must never be saved as another source's settings after a switch: the
# pending layer is guarded exactly like the live controls (user, 2026-12-03; peer review: "guarding the widget and
# leaving the queue unguarded").
BACKING_DIRTY_OWNER_KEY = "_backing_dirty_owner"
# The plain session copies of the Backing controls that a saved workspace also carries (music_persistent_state).
BACKING_RESTORABLE_PLAIN_KEYS = frozenset({
    "backing_groove_style", "backing_track_bpm", "bpm", "backing_time_signature", "backing_time_signature_override",
    "backing_time_signature_override_song", "backing_track_loops", "backing_track_scope",
})


def backing_settings_rev(session: Any) -> int:
    try:
        return max(0, int((session or {}).get(BACKING_SETTINGS_REV_KEY) or 0))
    except (TypeError, ValueError, AttributeError):
        return 0


def payload_backing_settings_rev(payload: Any) -> int:
    """The settings version a saved workspace carries (0 when it predates versions)."""
    try:
        record = payload.get(BACKING_STATE_KEY) if isinstance(payload, dict) else None
        return max(0, int((record or {}).get(BACKING_SETTINGS_REV_FIELD) or 0)) if isinstance(record, dict) else 0
    except (TypeError, ValueError):
        return 0


def backing_payload_not_newer_than_local(session: Any, payload: Any) -> bool:
    """True when this session already holds a musician's edit at least as new as the payload's settings."""
    local = backing_settings_rev(session)
    return local > 0 and payload_backing_settings_rev(payload) <= local


def adopt_backing_settings_rev(session: Any, payload: Any) -> None:
    """After a restore: this session continues from the restored version."""
    try:
        session[BACKING_SETTINGS_REV_KEY] = max(backing_settings_rev(session), payload_backing_settings_rev(payload))
    except Exception:  # noqa: BLE001
        pass


def mark_backing_user_edit(session: dict[str, Any], *, genuine: bool = True) -> None:
    """Mark a Backing settings change to save. ``genuine`` = a Backing control's own on_change (the musician):
    only that raises the settings version and makes these control values this source's own. Programmatic paths
    (rendered widget reconcile, restores, seeds) pass ``genuine=False``."""
    session[BACKING_DIRTY_KEY] = True
    session[BACKING_USER_EDIT_INTENT_KEY] = True
    session[BACKING_LOCAL_EDIT_TS_KEY] = _utc_now_iso()
    session[BACKING_PENDING_SYNC_KEY] = True
    try:
        # The musician's edit belongs to the source whose controls were drawn; a programmatic reconcile has just
        # written the ACTIVE source's record, so its pending flag is the active source's.
        drawn_for = str(session.get(BACKING_CONTROLS_DRAWN_FOR_KEY) or "").strip() if genuine else ""
        edit_owner = drawn_for or backing_state_owner(session)
    except Exception:  # noqa: BLE001
        edit_owner = ""
    if edit_owner:
        session[BACKING_DIRTY_OWNER_KEY] = edit_owner
    if genuine:
        session[BACKING_SETTINGS_REV_KEY] = backing_settings_rev(session) + 1
        if edit_owner:
            session[BACKING_USER_EDIT_OWNER_KEY] = edit_owner


def backing_pending_edit_is_foreign(session: Any) -> bool:
    """True when a pending Backing edit was made for a different source than the one now active."""
    try:
        if not is_backing_locally_dirty(session):
            return False
        pending_owner = str(session.get(BACKING_DIRTY_OWNER_KEY) or "").strip()
        return bool(pending_owner) and pending_owner != str(backing_state_owner(session) or "")
    except Exception:  # noqa: BLE001
        return False


def drop_foreign_backing_pending_edit(session: Any, *, where: str) -> bool:
    """Discard a pending edit that belongs to another source (it stays that source's, never this one's)."""
    if not backing_pending_edit_is_foreign(session):
        return False
    pending_owner = str(session.get(BACKING_DIRTY_OWNER_KEY) or "")
    clear_backing_local_edit(session)
    try:
        session["_backing_foreign_pending_dropped"] = {
            "where": where, "pending_owner": pending_owner, "active_owner": str(backing_state_owner(session) or ""),
        }
    except Exception:  # noqa: BLE001
        pass
    return True


def note_backing_controls_drawn(session: Any) -> None:
    """The Backing page drew its controls for the active source (call right after drawing them)."""
    try:
        session[BACKING_CONTROLS_DRAWN_FOR_KEY] = backing_state_owner(session)
    except Exception:  # noqa: BLE001
        pass


def clear_backing_local_edit(session: dict[str, Any]) -> None:
    session.pop(BACKING_DIRTY_KEY, None)
    session.pop(BACKING_LOCAL_EDIT_TS_KEY, None)
    session.pop(BACKING_USER_EDIT_INTENT_KEY, None)
    session.pop(BACKING_PENDING_SYNC_KEY, None)
    session.pop(BACKING_DIRTY_OWNER_KEY, None)


def mark_backing_pending_sync(session: dict[str, Any]) -> None:
    session[BACKING_PENDING_SYNC_KEY] = True


def begin_backing_page_widget_phase(session: dict[str, Any]) -> None:
    """Reset user-edit gate before Backing widgets render; drop spurious dirty flags."""
    session[BACKING_USER_EDITS_ALLOWED_KEY] = False
    if session.get(BACKING_PENDING_SYNC_KEY) and not is_backing_user_dirty(session):
        session.pop(BACKING_PENDING_SYNC_KEY, None)
    if is_backing_locally_dirty(session) and not session.get(BACKING_USER_EDIT_INTENT_KEY):
        session.pop(BACKING_DIRTY_KEY, None)
        session.pop(BACKING_LOCAL_EDIT_TS_KEY, None)


def enable_backing_user_edits(session: dict[str, Any]) -> None:
    """Allow widget on_change handlers to count as user edits after first render."""
    session[BACKING_USER_EDITS_ALLOWED_KEY] = True


def _clear_spurious_backing_dirty(session: dict[str, Any]) -> None:
    if is_backing_locally_dirty(session) and not session.get(BACKING_USER_EDIT_INTENT_KEY):
        session.pop(BACKING_DIRTY_KEY, None)
        session.pop(BACKING_LOCAL_EDIT_TS_KEY, None)
    if session.get(BACKING_PENDING_SYNC_KEY) and not is_backing_user_dirty(session):
        session.pop(BACKING_PENDING_SYNC_KEY, None)


def _should_seed_widgets_from_canonical(session: dict[str, Any]) -> bool:
    """True when canonical may hydrate widget keys (restore / first load), not mid-edit reruns."""
    try:
        from backing_play_session import play_session_blocks_canonical_seed

        if play_session_blocks_canonical_seed(session):
            return False
    except ImportError:
        pass
    if is_backing_user_dirty(session):
        return False
    if session.get(BACKING_PENDING_SYNC_KEY):
        return False
    if session.get(BACKING_RESTORED_KEY):
        return True
    if session.get(BACKING_WIDGETS_SEEDED_KEY):
        return False
    canonical = canonical_backing_filters(session)
    if canonical is None:
        return False
    if not any(key in session for key in BACKING_DURABLE_WIDGET_KEYS):
        return True
    return False


def seed_backing_widgets_from_canonical(
    session: dict[str, Any],
    canonical: dict[str, Any],
    *,
    reason: str = "canonical_preserve",
) -> dict[str, Any]:
    """One-way canonical → widget hydrate for restore / first page load only."""
    # The record keeps the owner it was saved for (Backing state v2): at start-up the active source is not known yet,
    # and re-stamping it with that unknown owner made an owned record ownerless (never shown again).
    _rec = session.get(BACKING_STATE_KEY) if hasattr(session, "get") else None
    # An ownerless (legacy) record stays ownerless: it is never adopted as the active source's own.
    _keep_owner = str(_rec.get(BACKING_STATE_OWNER_FIELD) or "") if isinstance(_rec, dict) else None
    normalized = write_canonical_backing_state(session, canonical, reason=reason, owner=_keep_owner)
    session[BACKING_WIDGETS_SEEDED_KEY] = True
    session.pop(BACKING_RESTORED_KEY, None)
    return normalized


def normalize_backing_scope(scope: Any) -> str:
    raw = str(scope or "").strip()
    if raw in BACKING_SCOPE_CHOICES:
        if raw in ("Single section", "Multiple selected sections"):
            return "Selected sections"
        return raw
    low = raw.lower()
    if "selected" in low and "section" in low:
        return "Selected sections"
    if "multiple" in low or "single" in low:
        return "Selected sections"
    return "Full song"


def resolve_selected_section_names(
    session: dict[str, Any],
    section_names_in_order: list[str],
) -> list[str]:
    """Return chosen sections in original song order.

    Empty means \"no Selected-sections choice yet\" — callers that build audio
    must not treat that the same as Full song (``chord_blocks_for_selected_sections``
    expands an empty selection to every section). Use
    ``ensure_playback_section_names`` for generate/Play.
    """
    scope = normalize_backing_scope(session.get(BACKING_SCOPE_WIDGET_KEY) or session.get("backing_track_scope"))
    if scope != "Selected sections":
        return []
    multi = _normalize_multi_sections(session.get(BACKING_MULTI_SECTIONS_WIDGET_KEY))
    if not multi:
        single = str(session.get(BACKING_SINGLE_SECTION_WIDGET_KEY) or "").strip()
        if single:
            multi = [single]
    if not multi:
        return []
    chosen = set(multi)
    return [name for name in section_names_in_order if name in chosen]


# The take signature's sections slot (streamlit_music_practice_app._backing_signature_for_bpm: song, key, level,
# groove, bpm, meter, loops, sections, ...): ``()`` for the full form, else the chosen sections in song order.
SIGNATURE_SECTIONS_INDEX = 7


def _scope_words(sections: Any) -> str:
    parts = [str(s) for s in (sections or ()) if str(s or "").strip()]
    if not parts:
        return "Full song"
    return " + ".join(parts) if len(parts) <= 3 else f"{parts[0]} + {parts[1]} +{len(parts) - 2}"


def scope_heard_while_preparing(
    session: dict[str, Any], section_names_in_order: list[str], *, playing: bool
) -> tuple[str, str]:
    """``(scope playing now, scope being prepared)`` while the playing take's scope is not the one now selected;
    ``("", "")`` otherwise (user, 2026-11-28: the visible scope must not describe audio that is not playing yet).

    The playing take is the installed one (``_last_backing_signature``), or Key Cycling's audible take while it
    rebuilds (``_kc_audible_signature``)."""
    if not playing:
        return "", ""
    sig = session.get("_last_backing_signature")
    if not isinstance(sig, (tuple, list)):
        sig = session.get("_kc_audible_signature")
    if not isinstance(sig, (tuple, list)) or len(sig) <= SIGNATURE_SECTIONS_INDEX:
        return "", ""
    heard = tuple(str(s) for s in (sig[SIGNATURE_SECTIONS_INDEX] or ()))
    scope = normalize_backing_scope(session.get(BACKING_SCOPE_WIDGET_KEY) or session.get("backing_track_scope"))
    chosen = tuple(resolve_selected_section_names(session, list(section_names_in_order or [])))
    if scope == "Selected sections" and not chosen:
        return "", ""  # nothing chosen yet: no take to prepare
    if scope != "Selected sections":
        chosen = ()
    if chosen == heard:
        return "", ""
    return _scope_words(heard), _scope_words(chosen)


def _preferred_playback_sections(section_names: list[str]) -> list[str]:
    """Verse (then Chorus) preference used when Selected scope has an empty multi."""
    names = list(section_names or [])
    preferred: list[str] = []
    for token in ("verse", "chorus"):
        for n in names:
            low = n.lower()
            if token == "chorus" and ("pre-chorus" in low or "prechorus" in low.replace(" ", "")):
                continue
            if token == "verse" and "pre-verse" in low:
                continue
            if token in low and n not in preferred:
                preferred.append(n)
                break
    if preferred:
        return preferred[:1]
    return names[:1] if names else []


def ensure_playback_section_names(
    session: dict[str, Any],
    section_names_in_order: list[str],
) -> list[str]:
    """Sections for backing audio under the current Playback scope.

    - Full song → ``[]`` (callers expand empty to the full form).
    - Selected sections → never returns ``[]`` when ``section_names_in_order``
      is non-empty. An empty multi after a remount/user-edit race must not
      silently synthesize the full-song WAV (~400s) while the UI still shows
      Selected sections.
    """
    names = list(section_names_in_order or [])
    scope = normalize_backing_scope(
        session.get(BACKING_SCOPE_WIDGET_KEY) or session.get("backing_track_scope")
    )
    if scope != "Selected sections":
        return []
    seed_backing_multi_sections_for_widget(session, names)
    chosen = resolve_selected_section_names(session, names)
    if chosen:
        return chosen
    # seed() can return empty when BACKING_USER_EDITS_ALLOWED_KEY is set and
    # the widget multi was cleared mid-rerun. Prefer a single short section.
    fallback = _preferred_playback_sections(names)
    if fallback:
        session[BACKING_MULTI_SECTIONS_WIDGET_KEY] = list(fallback)
        if len(fallback) == 1:
            session[BACKING_SINGLE_SECTION_WIDGET_KEY] = fallback[0]
    return list(fallback)


def _remembered_sections_song(session: dict[str, Any]) -> str:
    """The song the section memory belongs to: Backing's source + song identity (+ Custom revision)."""
    ctx = session.get("backing_context") or {}
    if not isinstance(ctx, dict):
        ctx = {}
    song = str(ctx.get("active_song_id") or ctx.get("bound_pick_key") or session.get("active_catalog_pick_key") or "")
    if not song.strip():
        return ""
    return "".join((str(ctx.get("source") or ""), song.strip(), str(ctx.get("custom_revision_id") or "")))


def remember_backing_sections(session: dict[str, Any], sections: Any) -> None:
    """Remember the musician's Selected sections for the current song (an explicit edit only)."""
    names = _normalize_multi_sections(sections)
    song = _remembered_sections_song(session)
    if names and song:
        session[BACKING_REMEMBERED_SECTIONS_KEY] = {"song": song, "sections": names}


def remembered_backing_sections(session: dict[str, Any]) -> list[str]:
    """The current song's remembered sections; another song's are never returned."""
    mem = session.get(BACKING_REMEMBERED_SECTIONS_KEY)
    if not isinstance(mem, dict):
        return []
    song = _remembered_sections_song(session)
    if not song or mem.get("song") != song:
        return []
    return _normalize_multi_sections(mem.get("sections"))


def seed_backing_multi_sections_for_widget(
    session: dict[str, Any],
    section_names: list[str],
) -> list[str]:
    """Ensure multiselect has a default when scope is Selected sections.

    Once the user has edited backing filters, never invent a Verse+Chorus pair
    over an empty widget — that silently undoes Verse-only (and similar) scope
    edits during remounts / regenerate. Prefer the live widget, then canonical.
    """
    names = list(section_names or [])
    if not names:
        return []
    existing = _normalize_multi_sections(session.get(BACKING_MULTI_SECTIONS_WIDGET_KEY))
    if existing and not any(n in set(existing) for n in names):
        # None of them is a section of this song: the multiselect would refuse the value.
        session.pop(BACKING_MULTI_SECTIONS_WIDGET_KEY, None)
        if str(session.get(BACKING_SINGLE_SECTION_WIDGET_KEY) or "").strip() not in names:
            session.pop(BACKING_SINGLE_SECTION_WIDGET_KEY, None)
        existing = []
    if not existing:
        try:
            canon = canonical_backing_filters(session) or {}
            if isinstance(canon, dict):
                existing = _normalize_multi_sections(canon.get("backing_track_multi_sections"))
        except Exception:
            existing = []
    if existing:
        ordered = [n for n in names if n in set(existing)]
        if ordered:
            session[BACKING_MULTI_SECTIONS_WIDGET_KEY] = ordered
            if len(ordered) == 1:
                session[BACKING_SINGLE_SECTION_WIDGET_KEY] = ordered[0]
            return ordered
    single = str(session.get(BACKING_SINGLE_SECTION_WIDGET_KEY) or "").strip()
    if single in names:
        session[BACKING_MULTI_SECTIONS_WIDGET_KEY] = [single]
        return [single]
    # After a real user edit, do not re-seed preferred Verse+Chorus — that was
    # restoring Chorus after the user removed it mid key-cycle.
    if session.get(BACKING_USER_EDITS_ALLOWED_KEY) or session.get(BACKING_USER_EDIT_INTENT_KEY):
        return _normalize_multi_sections(session.get(BACKING_MULTI_SECTIONS_WIDGET_KEY))
    preferred = []
    for token in ("verse", "chorus"):
        for n in names:
            low = n.lower()
            # Do not treat Pre-Chorus as Chorus — that silently drops the real chorus.
            if token == "chorus" and ("pre-chorus" in low or "prechorus" in low.replace(" ", "")):
                continue
            if token == "verse" and "pre-verse" in low:
                continue
            if token in low and n not in preferred:
                preferred.append(n)
                break
    seed = preferred[:2] if preferred else names[:1]
    session[BACKING_MULTI_SECTIONS_WIDGET_KEY] = seed
    if len(seed) == 1:
        session[BACKING_SINGLE_SECTION_WIDGET_KEY] = seed[0]
    return seed


def reset_backing_playback_scope_to_full_song(
    session: dict[str, Any],
    *,
    source: str,
    song_defaults: dict[str, Any] | None = None,
) -> None:
    """Reset session + canonical backing scope to Full Song (entry, song change, return handoff).

    ``song_defaults``: on a song change the canonical blob starts belonging to
    the incoming song, so its song-scoped values (tempo / groove / meter) come
    from the caller's new-song defaults instead of the outgoing song's blob.
    """
    session[BACKING_SCOPE_WIDGET_KEY] = "Full song"
    session.pop(BACKING_SINGLE_SECTION_WIDGET_KEY, None)
    session.pop(BACKING_MULTI_SECTIONS_WIDGET_KEY, None)
    session[BACKING_QUICK_SECTION_WIDGET_KEY] = "Full song"
    try:
        from custom_progression_lab import (
            PENDING_BACKING_MULTI_SECTIONS,
            PENDING_BACKING_SCOPE,
            PENDING_BACKING_SINGLE_SECTION,
        )

        session.pop(PENDING_BACKING_SCOPE, None)
        session.pop(PENDING_BACKING_SINGLE_SECTION, None)
        session.pop(PENDING_BACKING_MULTI_SECTIONS, None)
    except ImportError:
        pass
    try:
        from backing_workflow_context import BACKING_WORKFLOW_SCOPE_OWNER_KEY

        session.pop(BACKING_WORKFLOW_SCOPE_OWNER_KEY, None)
    except ImportError:
        session.pop("_backing_workflow_scope_owner", None)
    canon = dict(canonical_backing_filters(session) or {})
    merged = {
        **canon,
        **(song_defaults or {}),
        "backing_track_scope": "Full song",
        "backing_track_single_section": "",
        "backing_track_multi_sections": [],
        "backing_quick_section": "Full song",
    }
    normalized = _normalize_filters(merged)
    session[BACKING_STATE_KEY] = {
        **normalized,
        "last_write_reason": f"playback_scope_default:{source}",
    }
    session.pop(BACKING_PENDING_SYNC_KEY, None)
    session.pop(BACKING_WIDGETS_SEEDED_KEY, None)


def sync_backing_scope_widgets_after_user_edit(session: dict[str, Any], *, scope_switched: bool = False) -> None:
    """Keep section widget keys consistent with the scope radio after a user change.

    ``scope_switched``: the Playback scope control itself changed (not the section list). Choosing Full Song keeps
    the song's last Selected sections in memory; choosing Selected sections again brings them back (user,
    2026-11-28: B1 -> Full Song -> Selected sections is B1 again, not A1).
    """
    scope = normalize_backing_scope(session.get(BACKING_SCOPE_WIDGET_KEY))
    if scope == "Selected sections":
        multi = _normalize_multi_sections(session.get(BACKING_MULTI_SECTIONS_WIDGET_KEY))
        if scope_switched:
            remembered = remembered_backing_sections(session)
            if remembered:
                session[BACKING_MULTI_SECTIONS_WIDGET_KEY] = list(remembered)
                if len(remembered) == 1:
                    session[BACKING_SINGLE_SECTION_WIDGET_KEY] = remembered[0]
                else:
                    session.pop(BACKING_SINGLE_SECTION_WIDGET_KEY, None)
                session[BACKING_QUICK_SECTION_WIDGET_KEY] = remembered[0] if len(remembered) == 1 else "Full song"
        elif multi:
            remember_backing_sections(session, multi)
        return
    if scope == "Full song":
        single = str(session.get(BACKING_SINGLE_SECTION_WIDGET_KEY) or "").strip()
        current = _normalize_multi_sections(session.get(BACKING_MULTI_SECTIONS_WIDGET_KEY)) or ([single] if single else [])
        if scope_switched and current:
            remember_backing_sections(session, current)
        session.pop(BACKING_SINGLE_SECTION_WIDGET_KEY, None)
        session.pop(BACKING_MULTI_SECTIONS_WIDGET_KEY, None)
        session[BACKING_QUICK_SECTION_WIDGET_KEY] = "Full song"
        # The musician chose Full Song (user, 2026-11-27): Backing's temporary settings must not keep the earlier
        # Selected Sections, or the next sync restores them until the page is left. A capture that merely SEES Full
        # Song (a remount default) still keeps the selection; only this edit path clears it.
        try:
            from backing_play_session import clear_backing_play_session_scope_override

            clear_backing_play_session_scope_override(session)
        except ImportError:
            pass


def normalize_backing_groove(groove: Any) -> str:
    raw = str(groove or "").strip()
    if not raw:
        return ""
    try:
        from songs.playback_defaults import normalize_groove_label

        return normalize_groove_label(raw)
    except ImportError:
        return raw


def normalize_backing_bpm(val: Any, *, default: int | None = None) -> int | None:
    if val is None or val == "":
        return default
    try:
        from songs.bpm_state import normalize_backing_bpm as _clamp

        return _clamp(val)
    except ImportError:
        try:
            return int(val)
        except (TypeError, ValueError):
            return default


def normalize_backing_loops(val: Any, *, default: int = BACKING_LOOPS_DEFAULT) -> int:
    try:
        n = int(val)
    except (TypeError, ValueError):
        return default
    return max(BACKING_LOOPS_MIN, min(BACKING_LOOPS_MAX, n))


def normalize_backing_volume(val: Any, *, default: float = BACKING_VOLUME_DEFAULT) -> float:
    try:
        n = float(val)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(1.5, round(n, 2)))


def normalize_backing_meter(val: Any, *, default: str = "4/4") -> str:
    try:
        from songs.meter import normalize_time_signature

        return normalize_time_signature(str(val or default))
    except ImportError:
        return str(val or default).strip() or default


def _normalize_multi_sections(val: Any) -> list[str]:
    if not isinstance(val, list):
        return []
    return [str(x).strip() for x in val if str(x).strip()]


def _normalize_filters(raw: dict[str, Any] | None) -> dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    override_raw = src.get("backing_time_signature_override")
    loops_raw = src.get("backing_track_loops")
    if loops_raw is None:
        loops_norm = BACKING_LOOPS_DEFAULT
    else:
        loops_norm = normalize_backing_loops(loops_raw)
    meter_raw = src.get("backing_time_signature")
    if meter_raw is None:
        meter_norm = "4/4"
    else:
        meter_norm = normalize_backing_meter(meter_raw)
    return {
        "backing_track_scope": normalize_backing_scope(src.get("backing_track_scope")),
        "backing_track_single_section": str(src.get("backing_track_single_section") or "").strip(),
        "backing_track_multi_sections": _normalize_multi_sections(src.get("backing_track_multi_sections")),
        "backing_track_loops": loops_norm,
        "backing_track_bpm": normalize_backing_bpm(src.get("backing_track_bpm")),
        "backing_groove_style": normalize_backing_groove(src.get("backing_groove_style")),
        "backing_volume": normalize_backing_volume(src.get("backing_volume")),
        "backing_time_signature": meter_norm,
        "backing_time_signature_override": bool(override_raw),
        # Only meaningful with a genuine override; never derived from the meter.
        BACKING_METER_OVERRIDE_SONG_KEY: (
            str(src.get(BACKING_METER_OVERRIDE_SONG_KEY) or "").strip() if override_raw else ""
        ),
        "backing_quick_section": str(src.get("backing_quick_section") or "").strip(),
        "backing_autoplay": bool(src.get("backing_autoplay")),
        "backing_transport_status": str(src.get("backing_transport_status") or "").strip(),
    }


def _filters_have_content(filters: dict[str, Any]) -> bool:
    if normalize_backing_scope(filters.get("backing_track_scope")) != "Full song":
        return True
    if str(filters.get("backing_track_single_section") or "").strip():
        return True
    if filters.get("backing_track_multi_sections"):
        return True
    if normalize_backing_loops(filters.get("backing_track_loops"), default=0) != BACKING_LOOPS_DEFAULT:
        return True
    if filters.get("backing_track_bpm") is not None:
        return True
    if str(filters.get("backing_groove_style") or "").strip():
        return True
    vol = filters.get("backing_volume")
    if vol is not None and float(vol) != BACKING_VOLUME_DEFAULT:
        return True
    if str(filters.get("backing_time_signature") or "").strip() not in ("", "4/4"):
        return True
    if filters.get("backing_time_signature_override"):
        return True
    if str(filters.get("backing_quick_section") or "").strip() not in ("", "Full song"):
        return True
    return False


def strip_durable_backing_snapshot_keys(snapshot: dict[str, Any] | None) -> dict[str, Any]:
    """Drop canonical-backed widget keys from legacy page snapshots."""
    if not isinstance(snapshot, dict):
        return {}
    return {key: val for key, val in snapshot.items() if key not in BACKING_DURABLE_WIDGET_KEYS}


def _sync_scope_keys_from_session(session: dict[str, Any]) -> dict[str, Any]:
    """Align scope, selected sections, and legacy quick-section from live widget keys."""
    quick = str(session.get(BACKING_QUICK_SECTION_WIDGET_KEY) or "").strip()
    scope_raw = session.get(BACKING_SCOPE_WIDGET_KEY)
    scope = normalize_backing_scope(scope_raw)
    if BACKING_SCOPE_WIDGET_KEY in session and scope == "Full song":
        return {
            "backing_track_scope": "Full song",
            "backing_track_single_section": "",
            "backing_track_multi_sections": [],
            "backing_quick_section": "Full song",
        }
    single = str(session.get(BACKING_SINGLE_SECTION_WIDGET_KEY) or "").strip()
    multi = _normalize_multi_sections(session.get(BACKING_MULTI_SECTIONS_WIDGET_KEY))
    if scope == "Selected sections":
        if multi:
            single = multi[0] if len(multi) == 1 else ""
            quick = multi[0] if len(multi) == 1 else "Full song"
        elif single:
            multi = [single]
            quick = single
    elif quick and quick != "Full song":
        scope = "Selected sections"
        single = quick
        multi = [quick]
    elif scope == "Full song" and not quick:
        quick = "Full song"
    return {
        "backing_track_scope": scope,
        "backing_track_single_section": single,
        "backing_track_multi_sections": multi,
        "backing_quick_section": quick,
    }


def _per_song_bpm_slider_key(sync_id: str) -> str:
    try:
        from songs.playback_defaults import backing_bpm_slider_widget_key

        return backing_bpm_slider_widget_key(sync_id)
    except ImportError:
        safe = str(sync_id).replace(":", "_").replace("/", "_").replace(" ", "_")
        return f"backing_track_bpm::{safe}"


def _rendered_bpm_from_session(session: dict[str, Any], *, sync_id: str = "") -> tuple[str, int | None]:
    """BPM from the visible per-song slider key (what Streamlit renders).

    Prefer the owner-scoped Quick BPM widget (``backing_track_bpm::catalog::…``)
    over a leftover unscoped ``backing_track_bpm::…`` key. Gathering the wrong
    key was writing a stale BPM into canonical while the visible slider and
    audible generate used the owner key.
    """
    try:
        from backing_play_session import _live_slider_bpm
        from songs.playback_defaults import backing_bpm_slider_widget_key

        sid = str(
            sync_id
            or session.get("_backing_page_bpm_sync_id")
            or session.get("_active_bpm_sync_id")
            or ""
        ).strip()
        live = int(_live_slider_bpm(session, sync_id=sid) or 0)
        if live > 0:
            preferred: list[str] = []
            if sid:
                try:
                    from backing_practice_key_control import backing_bpm_control_owner

                    preferred.append(
                        backing_bpm_slider_widget_key(sid, owner=backing_bpm_control_owner(session))
                    )
                except Exception:
                    pass
                preferred.append(backing_bpm_slider_widget_key(sid))
            for key in preferred:
                if key in session:
                    got = normalize_backing_bpm(session.get(key))
                    if got is not None and int(got) == live:
                        return key, got
            # Live value came from domain / fallback — still authoritative.
            return preferred[0] if preferred else "backing_track_bpm", live
    except ImportError:
        pass
    if sync_id:
        slider_key = _per_song_bpm_slider_key(sync_id)
        if slider_key in session:
            return slider_key, normalize_backing_bpm(session[slider_key])
        # Owner-scoped twin of the same sync id.
        try:
            from backing_practice_key_control import backing_bpm_control_owner
            from songs.playback_defaults import backing_bpm_slider_widget_key

            owned = backing_bpm_slider_widget_key(
                sync_id, owner=backing_bpm_control_owner(session)
            )
            if owned in session:
                return owned, normalize_backing_bpm(session[owned])
        except Exception:
            pass
    for key in _session_key_names(session):
        if str(key).startswith("backing_track_bpm::"):
            return str(key), normalize_backing_bpm(session.get(key))
    if "backing_track_bpm" in session:
        return "backing_track_bpm", normalize_backing_bpm(session.get("backing_track_bpm"))
    return "", None


def _widget_bpm_from_session(session: dict[str, Any]) -> int | None:
    """BPM from gather/commit keys (may differ from rendered slider)."""
    _, rendered = _rendered_bpm_from_session(session)
    if rendered is not None:
        return rendered
    if "backing_track_bpm" in session:
        return normalize_backing_bpm(session.get("backing_track_bpm"))
    return None


def _rendered_differs_from_canonical(
    session: dict[str, Any],
    sync_id: str,
    canonical: dict[str, Any] | None = None,
) -> bool:
    canon = _normalize_filters(canonical if isinstance(canonical, dict) else (canonical_backing_filters(session) or {}))
    if not _filters_have_content(canon):
        return False
    _, rendered_bpm = _rendered_bpm_from_session(session, sync_id=sync_id)
    canon_bpm = normalize_backing_bpm(canon.get("backing_track_bpm"))
    if rendered_bpm is not None and canon_bpm is not None and rendered_bpm != canon_bpm:
        return True
    pairs = (
        (BACKING_SCOPE_WIDGET_KEY, "backing_track_scope", normalize_backing_scope),
        (BACKING_LOOPS_WIDGET_KEY, "backing_track_loops", normalize_backing_loops),
        ("backing_groove_style", "backing_groove_style", normalize_backing_groove),
        (BACKING_QUICK_SECTION_WIDGET_KEY, "backing_quick_section", str),
        (BACKING_METER_WIDGET_KEY, "backing_time_signature", normalize_backing_meter),
    )
    for wkey, ckey, norm in pairs:
        if wkey not in session and ckey not in canon:
            continue
        wval = norm(session.get(wkey)) if wkey in session else None
        cval = norm(canon.get(ckey)) if canon.get(ckey) not in (None, "") else None
        if cval is not None and wval is not None and wval != cval:
            return True
    if bool(session.get(BACKING_METER_OVERRIDE_WIDGET_KEY)) != bool(canon.get("backing_time_signature_override")):
        return True
    return False


def collect_rendered_backing_widget_trace(
    session: dict[str, Any],
    *,
    sync_id: str = "",
) -> dict[str, Any]:
    """Trace values bound to visible Streamlit widget keys (not canonical blob alone)."""
    slider_key, rendered_bpm = _rendered_bpm_from_session(session, sync_id=sync_id)
    canonical = canonical_backing_filters(session) or {}
    canon_bpm = canonical.get("backing_track_bpm", "")
    mismatch = _rendered_differs_from_canonical(session, sync_id, canonical) if sync_id else False
    return {
        "backing_rendered_bpm_key": slider_key,
        "backing_rendered_bpm": rendered_bpm if rendered_bpm is not None else "",
        "backing_rendered_scope": normalize_backing_scope(session.get(BACKING_SCOPE_WIDGET_KEY, "")),
        "backing_rendered_loops": session.get(BACKING_LOOPS_WIDGET_KEY, ""),
        "backing_rendered_groove": session.get("backing_groove_style", ""),
        "backing_rendered_quick_section": session.get(BACKING_QUICK_SECTION_WIDGET_KEY, ""),
        "backing_rendered_meter": session.get(BACKING_METER_WIDGET_KEY, ""),
        "backing_rendered_meter_override": bool(session.get(BACKING_METER_OVERRIDE_WIDGET_KEY, False)),
        "backing_rendered_single_section": session.get(BACKING_SINGLE_SECTION_WIDGET_KEY, ""),
        "backing_widget_canonical_mismatch": mismatch,
        "backing_render_bind_reason": session.get("_backing_render_bind_reason", ""),
        "backing_rendered_bpm_vs_canonical": (
            f"{rendered_bpm}!={canon_bpm}"
            if rendered_bpm is not None and canon_bpm not in (None, "") and rendered_bpm != canon_bpm
            else ""
        ),
    }


def bind_backing_rendered_widgets_from_canonical(
    session: dict[str, Any],
    *,
    sync_id: str,
    default_bpm: int = 100,
    default_groove: str = "",
    default_meter: str = "4/4",
) -> dict[str, Any]:
    """Push canonical blob into every visible widget key (incl. per-song BPM slider)."""
    try:
        from backing_key_cycle import key_cycle_settings_pending

        # Pending Play owns Feel/BPM until explicit Play publishes. Check this
        # *before* the dirty early-return — Feel on_change marks dirty, and that
        # used to skip the canon→widget push so a lagging selectbox kept Blues
        # and later flushed it over a committed Pop.
        if key_cycle_settings_pending(session):
            canonical = canonical_backing_filters(session)
            if isinstance(canonical, dict):
                canon_groove = normalize_backing_groove(
                    canonical.get("backing_groove_style")
                )
                widget_groove = normalize_backing_groove(
                    session.get("backing_groove_style")
                )
                if canon_groove and widget_groove != canon_groove:
                    session["backing_groove_style"] = canon_groove
                canon_bpm = normalize_backing_bpm(canonical.get("backing_track_bpm"))
                if canon_bpm is not None:
                    try:
                        widget_bpm = int(session.get("backing_track_bpm") or 0)
                    except (TypeError, ValueError):
                        widget_bpm = 0
                    if widget_bpm != int(canon_bpm):
                        session["backing_track_bpm"] = int(canon_bpm)
                        session["bpm"] = int(canon_bpm)
            return collect_rendered_backing_widget_trace(session, sync_id=sync_id)
    except Exception:
        pass
    if is_backing_user_dirty(session) or session.get("_backing_transport_user_stopped"):
        return collect_rendered_backing_widget_trace(session, sync_id=sync_id)
    try:
        from backing_play_session import play_session_blocks_canonical_seed

        if play_session_blocks_canonical_seed(session):
            return collect_rendered_backing_widget_trace(session, sync_id=sync_id)
    except ImportError:
        pass

    canonical = canonical_backing_filters(session)
    if canonical is None:
        return collect_rendered_backing_widget_trace(session, sync_id=sync_id)

    _clear_spurious_backing_dirty(session)
    rendered_mismatch = _rendered_differs_from_canonical(session, sync_id, canonical)
    if (
        rendered_mismatch
        and session.get(BACKING_WIDGETS_SEEDED_KEY)
        and not session.get(BACKING_RESTORED_KEY)
        and session.get("_backing_restore_source") != "cloud_restore"
    ):
        # Feel selectbox remounts often lag the committed canonical groove. That
        # must not win into canonical (Pop commit → Rock widget → Rock generate).
        canon_groove = normalize_backing_groove(canonical.get("backing_groove_style"))
        widget_groove = normalize_backing_groove(session.get("backing_groove_style"))
        if canon_groove and widget_groove and canon_groove != widget_groove:
            session["backing_groove_style"] = canon_groove
            rendered_mismatch = _rendered_differs_from_canonical(
                session, sync_id, canonical
            )
            if not rendered_mismatch:
                return collect_rendered_backing_widget_trace(session, sync_id=sync_id)
        if rendered_mismatch:
            # Backing state v2 (2026-12-04): a control that disagrees with the saved record without the musician
            # having changed it (a stale or re-mounted control) is put back ON the record - it never overwrites it.
            project_own_settings_onto_controls(session, sync_id=sync_id)
            return collect_rendered_backing_widget_trace(session, sync_id=sync_id)

    should_bind = (
        session.get(BACKING_RESTORED_KEY)
        or not session.get(BACKING_WIDGETS_SEEDED_KEY)
        or rendered_mismatch
    )
    if not should_bind:
        return collect_rendered_backing_widget_trace(session, sync_id=sync_id)

    bind_reason = (
        "cloud_restore"
        if session.get(BACKING_RESTORED_KEY) or session.get("_backing_restore_source") == "cloud_restore"
        else "rendered_canonical_mismatch"
    )
    _rec = session.get(BACKING_STATE_KEY)
    _rec_owner = str(_rec.get(BACKING_STATE_OWNER_FIELD) or "") if isinstance(_rec, dict) else ""
    if not record_may_drive_controls(session, reason="cloud_restore", record_owner=_rec_owner):
        # Backing state v2: a legacy (ownerless) record or another source's never binds the Feel / tempo / meter.
        _apply_filters_to_session_keys(session, canonical, settings=False)
        _song_meter = normalize_backing_meter(default_meter)  # the source's own meter, no saved override
        if _song_meter:
            session[BACKING_METER_WIDGET_KEY] = _song_meter
        session[BACKING_METER_OVERRIDE_WIDGET_KEY] = False
        session[BACKING_WIDGETS_SEEDED_KEY] = True
        session.pop(BACKING_RESTORED_KEY, None)
        session["_backing_render_bind_reason"] = f"{bind_reason}:not_own"
        return collect_rendered_backing_widget_trace(session, sync_id=sync_id)
    _apply_filters_to_session_keys(session, canonical)
    slider_key = _per_song_bpm_slider_key(sync_id)
    bpm = normalize_backing_bpm(canonical.get("backing_track_bpm"), default=default_bpm)
    if bpm is not None:
        existing = 0
        try:
            existing = int(session.get(slider_key) or 0)
        except (TypeError, ValueError):
            existing = 0
        # A restored widget value must never outrank the canonical blob it was
        # restored alongside. Keeping the rendered slider is only correct for a
        # live same-session mismatch; on a cloud restore it resurrected the
        # previous owner's BPM over the song's saved canonical tempo.
        if existing > 0 and int(existing) != int(bpm) and bind_reason != "cloud_restore":
            session["backing_track_bpm"] = int(existing)
            session["bpm"] = int(existing)
        else:
            session[slider_key] = int(bpm)
            session["backing_track_bpm"] = int(bpm)
            session["bpm"] = int(bpm)
    groove = normalize_backing_groove(canonical.get("backing_groove_style") or default_groove)
    if groove:
        session["backing_groove_style"] = groove
    canon_meter_override = bool(canonical.get("backing_time_signature_override"))
    if canon_meter_override:
        meter = normalize_backing_meter(canonical.get("backing_time_signature") or default_meter)
    else:
        # No explicit user override: the song's own meter wins over a stale saved one.
        meter = normalize_backing_meter(default_meter)
    if meter:
        session[BACKING_METER_WIDGET_KEY] = meter
    session[BACKING_METER_OVERRIDE_WIDGET_KEY] = canon_meter_override
    _seed_meter_override_song(session, canonical, canon_meter_override)
    session[BACKING_WIDGETS_SEEDED_KEY] = True
    session.pop(BACKING_RESTORED_KEY, None)
    session["_backing_render_bind_reason"] = bind_reason
    return collect_rendered_backing_widget_trace(session, sync_id=sync_id)


def sync_backing_session_keys_for_save(session: dict[str, Any]) -> None:
    """Mirror live widget keys into gather/commit keys before flush or disk build."""
    bpm = _widget_bpm_from_session(session)
    if bpm is not None:
        session["backing_track_bpm"] = int(bpm)
    groove = str(session.get("backing_groove_style") or "").strip()
    if not groove:
        try:
            from songs.playback_defaults import BACKING_GROOVE_KEY

            groove = str(session.get(BACKING_GROOVE_KEY) or "").strip()
            if groove:
                session["backing_groove_style"] = groove
        except ImportError:
            pass


def gather_backing_filters(session: dict[str, Any]) -> dict[str, Any]:
    """Read Backing page filters from live session keys."""
    sync_backing_session_keys_for_save(session)
    bpm_val = _widget_bpm_from_session(session)
    volume = session.get("backing_volume")
    if volume is None and "backing_volume" not in session:
        volume_val = None
    else:
        volume_val = normalize_backing_volume(volume)
    loops_raw = session.get(BACKING_LOOPS_WIDGET_KEY)
    if loops_raw is None and BACKING_LOOPS_WIDGET_KEY not in session:
        pending = session.get("_pending_backing_loops")
        if pending is not None:
            loops_raw = pending
            loops_val = normalize_backing_loops(pending)
        else:
            loops_val = None
    else:
        loops_val = normalize_backing_loops(loops_raw)
    scope_keys = _sync_scope_keys_from_session(session)
    meter = session.get(BACKING_METER_WIDGET_KEY)
    if meter is None and BACKING_METER_WIDGET_KEY not in session:
        meter_val = None
        if bool(session.get(BACKING_METER_OVERRIDE_WIDGET_KEY, False)):
            # Streamlit drops the radio key while another page is shown; the
            # override flag survives. A missing meter must not become the "4/4"
            # fallback (that saved ``(4/4, True)`` over a 3/4 / 6/8 choice, which
            # Load Last Song then discarded): keep the saved override's meter.
            saved_blob = session.get(BACKING_STATE_KEY)
            if isinstance(saved_blob, dict) and saved_blob.get(BACKING_METER_OVERRIDE_WIDGET_KEY):
                meter_val = saved_blob.get(BACKING_METER_WIDGET_KEY)
    else:
        meter_val = normalize_backing_meter(meter)
    return _normalize_filters(
        {
            **scope_keys,
            "backing_track_loops": loops_val,
            "backing_track_bpm": bpm_val,
            "backing_groove_style": session.get("backing_groove_style"),
            "backing_volume": volume_val,
            "backing_time_signature": meter_val,
            "backing_time_signature_override": bool(
                session.get(BACKING_METER_OVERRIDE_WIDGET_KEY, False)
            ),
            BACKING_METER_OVERRIDE_SONG_KEY: session.get(BACKING_METER_OVERRIDE_SONG_KEY),
            "backing_autoplay": bool(session.get("_backing_autoplay", False)),
            "backing_transport_status": str(session.get("backing_transport_status") or "").strip(),
        }
    )


# The saved Backing settings belong to ONE source (user, 2026-11-30: a jam / Custom song played another song's saved
# Feel and tempo). Every write stamps the owner; a reader whose active source is provably another one sees no saved
# settings. Unknown on either side (a fresh session, an older saved blob) keeps the previous behaviour.
BACKING_STATE_OWNER_FIELD = "source_owner"


def _note_ledger(session: dict[str, Any], component: str, reason: str, filters: dict[str, Any]) -> None:
    """Developer groove/BPM ledger row for a saved-settings write (only when it changes the saved Feel or tempo)."""
    try:
        from backing_groove_ledger import record

        prev = session.get("_dev_ledger_saved_pair")
        now = (str(filters.get("backing_groove_style") or ""), int(filters.get("backing_track_bpm") or 0))
        if prev is not None and tuple(prev) == now:
            return
        session["_dev_ledger_saved_pair"] = now
        record(session, component, reason=reason, groove=now[0], bpm=now[1],
               before=tuple(prev) if prev is not None else ("", 0))
    except Exception:
        pass


def backing_state_owner(session: dict[str, Any]) -> str:
    """The active Backing source as an ownership token: the Backing source identity, with every launch of a
    generated jam folded into one owner (its launch id churns within one visit)."""
    try:
        from backing_play_session import _backing_owner_family, resolve_backing_source_identity

        ident = str(resolve_backing_source_identity(session) or "").strip()
        if not ident:
            return ""
        if _backing_owner_family(session, ident) == "entry_jam":
            return _entry_jam_owner(session)
        return ident
    except Exception:
        return ""


def _entry_jam_owner(session: dict[str, Any]) -> str:
    """One owner per generated jam INSTANCE (Backing state v2, user 2026-12-04; was: per kind and groove, 12-03).

    Every launch of one jam must stay one owner (its launch id churns within a visit, 2026-11-30), but a Style Jam
    generated as Blues must not take the Jazz Swing a Jam Session Generator jam was given before it: they were one
    "entry_jam" owner, so the Generator's saved Feel became the Style Jam's. The groove is the jam's own (its style /
    groove, normalised as its source default), so a style-label spelling change does not split it.
    """
    try:
        from backing_context import get_backing_context

        ctx = get_backing_context(session)
        if ctx is None or str(getattr(ctx, "source", "") or "") != "entry_jam":
            return "entry_jam"
        # The jam INSTANCE (one per Generate press), never its groove / style: a Feel change used to rewrite the
        # context's style and flip the owner, and two Bossa Nova jams shared one owner (Cloud test, 2026-12-04).
        generation_id = str(getattr(ctx, "generation_id", "") or "").strip()
        if generation_id:
            return f"entry_jam:{generation_id}"
        mode = str(getattr(ctx, "entry_mode", "") or "").strip() or "jam"
        return f"entry_jam:{mode}:legacy"  # a jam saved before generation ids: one owner per jam kind
    except Exception:  # noqa: BLE001
        return "entry_jam"


def backing_state_owner_matches(session: dict[str, Any], stored_owner: Any) -> bool:
    stored = str(stored_owner or "").strip()
    live = backing_state_owner(session)
    if not stored or not live:
        return True
    if stored == live:
        return True
    # A Custom song's pick / revision string flicker is the same song (as sync_backing_play_session_on_backing_page).
    return stored.startswith("custom:") and live.startswith("custom:") and stored.split(":", 1)[1].split("::")[0] == live.split(":", 1)[1].split("::")[0]


def canonical_backing_filters(session: dict[str, Any]) -> dict[str, Any] | None:
    meta = session.get(BACKING_STATE_KEY)
    if not isinstance(meta, dict):
        return None
    if not backing_state_owner_matches(session, meta.get(BACKING_STATE_OWNER_FIELD)):
        return None
    filters = _as_the_visit_has_it(session, _normalize_filters(meta))
    if _filters_have_content(filters):
        return filters
    reason = str(meta.get("last_write_reason") or "")
    if reason.startswith("playback_scope_default:") or reason.startswith("song_improv_scope:"):
        return filters
    return None


def _saved_record_may_seed_controls(session: dict[str, Any]) -> bool:
    """Backing state v2: a cold-start / hard-refresh seed from the saved record only when the record is provably the
    active source's own (a legacy record without an owner put its 100 on Perfect through this path)."""
    rec = session.get(BACKING_STATE_KEY) if hasattr(session, "get") else None
    if not isinstance(rec, dict):
        return False
    return record_may_drive_controls(
        session, reason="cloud_restore", record_owner=str(rec.get(BACKING_STATE_OWNER_FIELD) or "")
    )


def has_restored_backing_canonical(session: dict[str, Any]) -> bool:
    """True when a durable backing blob exists (cloud restore or prior edit) that may seed the active source."""
    return canonical_backing_filters(session) is not None and _saved_record_may_seed_controls(session)


def backing_canonical_playback_seed(session: dict[str, Any]) -> tuple[int | None, str | None]:
    """BPM + groove from canonical blob for playback-default seeding on hard refresh."""
    if is_backing_user_dirty(session):
        return None, None
    if not _saved_record_may_seed_controls(session):
        return None, None
    canonical = canonical_backing_filters(session) or {}
    bpm = normalize_backing_bpm(canonical.get("backing_track_bpm"))
    groove = normalize_backing_groove(canonical.get("backing_groove_style"))
    return bpm, groove or None


def backing_canonical_meter_seed(session: dict[str, Any]) -> tuple[str | None, bool | None]:
    """Meter + override flag from canonical blob for hard-refresh meter sync."""
    if is_backing_user_dirty(session):
        return None, None
    if not _saved_record_may_seed_controls(session):
        return None, None
    canonical = canonical_backing_filters(session) or {}
    meter_raw = str(canonical.get("backing_time_signature") or "").strip()
    override = bool(canonical.get("backing_time_signature_override"))
    if not meter_raw and not override:
        return None, None
    meter = normalize_backing_meter(meter_raw) if meter_raw else None
    return meter, override


def _filters_differ(left: dict[str, Any], right: dict[str, Any]) -> bool:
    a = _normalize_filters(left)
    b = _normalize_filters(right)
    for key in BACKING_SCALAR_KEYS:
        if a.get(key) != b.get(key):
            return True
    return False


def _gathered_looks_like_song_defaults(
    filters: dict[str, Any],
    *,
    canonical: dict[str, Any] | None = None,
) -> bool:
    """True when live widget keys match generic song-default backing (not a user edit)."""
    f = _normalize_filters(filters)
    if normalize_backing_scope(f.get("backing_track_scope")) != "Full song":
        return False
    if normalize_backing_loops(f.get("backing_track_loops")) != BACKING_LOOPS_DEFAULT:
        return False
    if str(f.get("backing_track_single_section") or "").strip():
        return False
    if f.get("backing_track_multi_sections"):
        return False
    quick = str(f.get("backing_quick_section") or "").strip().lower()
    if quick not in ("", "full song"):
        return False
    if f.get("backing_time_signature_override"):
        return False
    if str(f.get("backing_time_signature") or "").strip() not in ("", "4/4"):
        return False
    canon = _normalize_filters(canonical) if isinstance(canonical, dict) else {}
    gather_bpm = normalize_backing_bpm(f.get("backing_track_bpm"))
    canon_bpm = normalize_backing_bpm(canon.get("backing_track_bpm"))
    if gather_bpm is not None and canon_bpm is not None and gather_bpm != canon_bpm:
        return False
    return True


def _preserve_durable_filters_for_autosave(
    session: dict[str, Any],
    filters: dict[str, Any],
    *,
    reason: str,
) -> dict[str, Any]:
    """Keep cloud-restored durable filters when song-default seeding clobbered widget keys."""
    if reason != "autosave":
        return filters
    if is_backing_locally_dirty(session) or session.get(BACKING_PENDING_SYNC_KEY):
        return filters
    existing = canonical_backing_filters(session) or {}
    merged = dict(filters)
    # Backing state v2 (user, 2026-12-04): the saved Feel / tempo / meter are kept over the controls only when the
    # record is the active source's own. A legacy record without an owner (Ballad 100) was merged into Perfect's
    # first autosave and stamped as Perfect's own (legacy-account run 2026-12-05).
    _own = own_settings_record(session) is not None
    for key in _DURABLE_FILTER_KEYS:
        if not _own and key in SETTINGS_FIELDS:
            continue
        existing_val = existing.get(key)
        if existing_val in (None, ""):
            continue
        if key == "backing_track_multi_sections" and not existing_val:
            continue
        gathered_val = merged.get(key)
        if gathered_val != existing_val:
            merged[key] = existing_val
    return merged


def _resolve_backing_filters_for_envelope(
    session: dict[str, Any],
    *,
    state_blob: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str]:
    """Authoritative backing_filters for workspace envelope + cloud (canonical first)."""
    session_canon = canonical_backing_filters(session)
    if session_canon is not None and _filters_have_content(session_canon):
        return _normalize_filters(session_canon), "canonical"

    blob = state_blob if isinstance(state_blob, dict) else {}
    blob_meta = blob.get(BACKING_STATE_KEY)
    if isinstance(blob_meta, dict):
        filters = _normalize_filters(blob_meta)
        if _filters_have_content(filters):
            return filters, "canonical"

    gathered = gather_backing_filters(session)
    normalized = _normalize_filters(gathered)
    if _filters_have_content(normalized):
        return normalized, "widget_fallback"
    return normalized, "widget_fallback"


def _seed_meter_override_song(session: dict[str, Any], filters: dict[str, Any], override: bool) -> None:
    tag = str(filters.get(BACKING_METER_OVERRIDE_SONG_KEY) or "").strip() if override else ""
    if tag:
        session[BACKING_METER_OVERRIDE_SONG_KEY] = tag
    else:
        session.pop(BACKING_METER_OVERRIDE_SONG_KEY, None)


def _apply_filters_to_session_keys(session: dict[str, Any], filters: dict[str, Any], *, settings: bool = True) -> None:
    """Put a saved record onto the Backing session keys. ``settings=False`` leaves the Feel, tempo and meter alone
    (Backing state v2: a record that is not provably the active source's own never drives those controls)."""
    scope = normalize_backing_scope(filters.get("backing_track_scope"))
    session["backing_track_scope"] = scope
    if scope == "Full song":
        session.pop(BACKING_SINGLE_SECTION_WIDGET_KEY, None)
        session.pop(BACKING_MULTI_SECTIONS_WIDGET_KEY, None)
        session[BACKING_QUICK_SECTION_WIDGET_KEY] = "Full song"
    else:
        section = str(filters.get("backing_track_single_section") or "").strip()
        if section:
            session[BACKING_SINGLE_SECTION_WIDGET_KEY] = section
        else:
            session.pop(BACKING_SINGLE_SECTION_WIDGET_KEY, None)
        multi = _normalize_multi_sections(filters.get("backing_track_multi_sections"))
        if multi:
            session[BACKING_MULTI_SECTIONS_WIDGET_KEY] = multi
        else:
            session.pop(BACKING_MULTI_SECTIONS_WIDGET_KEY, None)
    session["backing_track_loops"] = normalize_backing_loops(filters.get("backing_track_loops"))
    bpm = filters.get("backing_track_bpm")
    if settings and bpm is not None:
        session["backing_track_bpm"] = int(bpm)
    groove = normalize_backing_groove(filters.get("backing_groove_style"))
    if settings and groove:
        session["backing_groove_style"] = groove
    volume = filters.get("backing_volume")
    if volume is not None:
        session["backing_volume"] = float(volume)
    if settings:
        meter_override = bool(filters.get("backing_time_signature_override"))
        if meter_override:
            meter = normalize_backing_meter(filters.get("backing_time_signature"))
            if meter:
                session["backing_time_signature"] = meter
        else:
            # A saved meter without the user-override flag is only the old default
            # ("4/4" when none was recorded) - never a musician's choice. Drop it so
            # the active catalog song's own time signature wins on the next apply.
            session.pop("backing_time_signature", None)
        session["backing_time_signature_override"] = meter_override
        _seed_meter_override_song(session, filters, meter_override)
    quick = str(filters.get("backing_quick_section") or "").strip()
    if scope == "Full song":
        session[BACKING_QUICK_SECTION_WIDGET_KEY] = "Full song"
    elif quick:
        session[BACKING_QUICK_SECTION_WIDGET_KEY] = quick
    inflight = False
    try:
        from songs.key_state import generated_backing_audio_inflight

        inflight = generated_backing_audio_inflight(session)
    except ImportError:
        inflight = bool(
            session.get("_backing_play_request")
            or session.get("_backing_preserve_generated_wav")
        )
    if "backing_autoplay" in filters and not inflight:
        from backing_transport_intent import playback_allowed

        session["_backing_autoplay"] = bool(filters.get("backing_autoplay")) and playback_allowed(session)
    transport = str(filters.get("backing_transport_status") or "").strip()
    if transport and not inflight:
        session["backing_transport_status"] = transport


def prepare_backing_transport_for_session(session: dict[str, Any]) -> None:
    """Restore backing transport — never replay autoplay from cloud; default stopped."""
    run_seq = int(session.get("_script_run_seq") or 0)
    if session.get(BACKING_TRANSPORT_PREPARED_RUN_KEY) == run_seq and run_seq:
        return
    if run_seq:
        session[BACKING_TRANSPORT_PREPARED_RUN_KEY] = run_seq
    # One-shot: honor an in-session Play / karaoke auto-generate across the next rerun,
    # unless the musician stopped or paused since it was armed.
    from backing_transport_intent import playback_allowed

    if session.pop("_backing_play_request", False) and playback_allowed(session):
        session.pop("_backing_transport_user_stopped", None)
        session["_backing_autoplay"] = True
        session["backing_transport_status"] = "playing"
        return
    # Preserve keeps the WAV for the player; it must not replay autoplay on refresh.
    session["_backing_autoplay"] = False
    if session.get("_backing_transport_user_stopped"):
        session["backing_transport_status"] = "stopped"
        return
    if session.get("_last_backing_wav") and str(session.get("backing_transport_status") or "").strip().lower() in (
        "ready",
        "generating",
        "preparing",
    ):
        session["backing_transport_status"] = "ready"
        return
    canonical = canonical_backing_filters(session) or {}
    transport = str(canonical.get("backing_transport_status") or "").strip().lower()
    if transport in ("ready", "generating", "preparing"):
        session["backing_transport_status"] = "ready"
    elif transport == "playing":
        session["backing_transport_status"] = "stopped"
    elif transport:
        session["backing_transport_status"] = transport
    else:
        session["backing_transport_status"] = "stopped"


PAGE_PLAYER_AUTOPLAY_KEY = "_backing_page_player_autoplay"
PAGE_PLAYER_PATH_KEY = "_backing_page_player_path"

# ---- Responsive playback (user 2026-12-07) -------------------------------------------------------------------------
# When the take for the current selection is already loaded in the page player, the card's Play starts it in the
# browser (count-in first) and tells the server afterwards. The server names each take, says when the loaded take
# may be started that way, and rejects a start whose take is no longer the selection's.
BACKING_FAST_START_KEY = "_backing_fast_start"


def backing_take_id(signature: Any) -> str:
    """A take's name: the digest its WAV is spilled under (songs.key_state.spill_backing_wav_to_disk)."""
    if not signature:
        return ""
    import hashlib

    return hashlib.sha1(repr(signature).encode("utf-8", errors="replace")).hexdigest()[:20]


def fast_start_allowed(
    *,
    take_matches_selection: bool,
    needs_regen: bool,
    wav_on_disk: bool,
    transport: str,
    leadsheet_open: bool,
    sheet_opens_on_play: bool,
    karaoke_active: bool,
    cycle_active: bool,
    voice_surface: bool = False,
) -> bool:
    """May the card start the loaded player itself on Play?

    The player that holds exactly the selection's take, idle: the page player, or the open Lead Sheet's own player
    (browser run 2026-12-07: a Catalog song plays through the open sheet, so the page-player-only start never ran).
    Server-driven start stays for anything that swaps or owns the audio on Play: a closed sheet that Play would open
    (its player is made on Play), Voice / Karaoke (their own surface and countdown) and Key Cycling (its own
    dual-buffer start).
    """
    return bool(
        take_matches_selection
        and not needs_regen
        and wav_on_disk
        and str(transport or "stopped").strip().lower() in ("stopped", "ended", "")
        and not (sheet_opens_on_play and not leadsheet_open)
        and not voice_surface
        and not karaoke_active
        and not cycle_active
    )


def page_player_marker_html(*, autoplay: bool, take: str = "", fast: bool = False,
                            count_in: dict[str, Any] | None = None, surface: str = "page") -> str:
    """The hidden marker after the page player: its autoplay intent (startMissedAutoplay), the take it holds
    (``data-take``), whether Play may start it in the browser (``data-fast``) and the count-in for that take
    (``data-ci``: bars / pulses / pulse_sec from the take's own tempo and meter)."""
    import html as _html
    import json as _json

    attrs = ['data-autoplay="' + ("1" if autoplay else "0") + '"']
    if surface == "sheet":
        attrs.append('data-surface="sheet"')  # the take is in the open Lead Sheet's player (live-audio)
    if take:
        attrs.append('data-take="' + _html.escape(str(take), quote=True) + '"')
        attrs.append('data-fast="' + ("1" if fast else "0") + '"')
        if fast and count_in:
            attrs.append('data-ci="' + _html.escape(_json.dumps(count_in, separators=(",", ":")), quote=True) + '"')
    return '<span class="backing-page-player-intent" hidden ' + " ".join(attrs) + "></span>"


def fast_start_verdict(session: dict[str, Any], requested_take: str) -> str:
    """The server's answer to a browser-started Play: "" (an ordinary Play), "ok", or "reject".

    "ok" only when the browser started exactly the take the server last made and no setting change is waiting to
    rebuild it; otherwise the browser must silence it at once and wait for the take the server makes now.
    """
    want = str(requested_take or "").strip()
    if not want:
        return ""
    try:
        from songs.key_state import BACKING_NEEDS_REGEN
    except Exception:  # pragma: no cover
        BACKING_NEEDS_REGEN = "_backing_needs_regen"
    if session.get(BACKING_NEEDS_REGEN):
        return "reject"
    return "ok" if want == backing_take_id(session.get("_last_backing_signature")) else "reject"


def page_player_autoplay(session: dict[str, Any], wav_path: str, *, client_started: bool = False) -> bool:
    """Autoplay prop for the page st.audio player of ``wav_path``, recorded for the next run.

    While the same take keeps playing it is mounted with the props it already
    has. prepare_backing_transport_for_session turns autoplay off on every
    rerun, and that prop change made Streamlit re-create the sounding player
    paused: opening or closing the Lead Sheet went silent until the other
    player loaded, or stayed silent. Stop and a new take still change the props.

    ``client_started``: the browser already started this very player on the card's Play (responsive playback,
    2026-12-07) -- it is mounted with exactly the props it had while waiting, or Streamlit would re-create the
    sounding element at 0:00.
    """
    from backing_transport_intent import PAUSED, playback_allowed, transport_intent

    path = str(wav_path or "").strip()
    if client_started and path and session.get(PAGE_PLAYER_PATH_KEY) == path:
        return bool(session.get(PAGE_PLAYER_AUTOPLAY_KEY))
    autoplay = bool(session.get("_backing_autoplay", False)) and playback_allowed(session)
    # A paused take keeps its props too: flipping autoplay off would re-create
    # the element at 0:00 and lose the paused position. It only ever plays from
    # an explicit Resume.
    if (
        not autoplay
        and path
        and session.get(PAGE_PLAYER_AUTOPLAY_KEY) is True
        and session.get(PAGE_PLAYER_PATH_KEY) == path
        and not session.get("_backing_transport_user_stopped")
        and (playback_allowed(session) or transport_intent(session) == PAUSED)
    ):
        autoplay = True
    session[PAGE_PLAYER_AUTOPLAY_KEY] = autoplay
    session[PAGE_PLAYER_PATH_KEY] = path
    return autoplay


def commit_backing_transport_from_session(session: dict[str, Any], *, reason: str = "transport") -> None:
    """Persist transport flags into canonical backing blob without touching BPM widgets."""
    session["_backing_autoplay"] = bool(session.get("_backing_autoplay", False))
    transport = str(session.get("backing_transport_status") or "").strip().lower()
    if session.get("_backing_transport_user_stopped") or not session["_backing_autoplay"]:
        session["_backing_autoplay"] = False
        session["backing_transport_status"] = "stopped"
        transport = "stopped"
    meta = session.get(BACKING_STATE_KEY)
    if not isinstance(meta, dict):
        meta = {}
    meta = dict(meta)
    meta["backing_autoplay"] = False
    meta["backing_transport_status"] = transport or "stopped"
    meta["last_write_reason"] = reason
    session[BACKING_STATE_KEY] = meta


def coerce_backing_groove_for_widget(session: dict[str, Any], *, default_groove: str = "") -> str:
    # Pending Play: committed canonical Feel wins over a sticky play-session
    # override left by the prior arrangement (Blues override after Pop commit).
    try:
        from backing_key_cycle import key_cycle_settings_pending

        if key_cycle_settings_pending(session):
            canonical = canonical_backing_filters(session) or {}
            canon_groove = normalize_backing_groove(
                canonical.get("backing_groove_style")
            )
            if canon_groove:
                session["backing_groove_style"] = canon_groove
                return canon_groove
    except Exception:
        pass
    try:
        from backing_play_session import backing_play_session_has_override, effective_backing_play_overrides

        if backing_play_session_has_override(session, "groove"):
            resolved = str(effective_backing_play_overrides(session).get("groove") or "").strip()
            if resolved:
                session["backing_groove_style"] = normalize_backing_groove(resolved)
                return str(session["backing_groove_style"])
    except ImportError:
        pass
    if (
        not is_backing_locally_dirty(session)
        and not session.get(BACKING_PENDING_SYNC_KEY)
        and _should_seed_widgets_from_canonical(session)
    ):
        canonical = canonical_backing_filters(session) or {}
        canon_groove = normalize_backing_groove(canonical.get("backing_groove_style"))
        if canon_groove:
            session["backing_groove_style"] = canon_groove
            return canon_groove
    current = session.get("backing_groove_style")
    if current is not None and str(current).strip():
        normalized = normalize_backing_groove(current)
        if is_backing_user_dirty(session) or normalized != normalize_backing_groove(default_groove):
            session["backing_groove_style"] = normalized
        return normalized
    fallback = normalize_backing_groove(default_groove) or "Auto"
    session.setdefault("backing_groove_style", fallback)
    return str(session["backing_groove_style"])


def prepare_backing_bpm_for_widget(session: dict[str, Any], *, default_bpm: int = 100) -> int:
    def _mirror_slider(bpm_val: int) -> None:
        sync_id = str(
            session.get("_active_bpm_sync_id")
            or session.get("_backing_trace_sync_id")
            or ""
        ).strip()
        if not sync_id:
            return
        try:
            from songs.playback_defaults import backing_bpm_slider_widget_key

            session[backing_bpm_slider_widget_key(sync_id)] = int(bpm_val)
            try:
                from backing_practice_key_control import backing_bpm_control_owner

                owned = backing_bpm_slider_widget_key(
                    sync_id, owner=backing_bpm_control_owner(session)
                )
                session[owned] = int(bpm_val)
            except Exception:
                pass
        except ImportError:
            pass

    try:
        from backing_play_session import backing_play_session_has_override, effective_backing_play_overrides

        if backing_play_session_has_override(session, "bpm"):
            resolved = int(effective_backing_play_overrides(session).get("bpm") or 0)
            if resolved > 0:
                session["backing_track_bpm"] = resolved
                _mirror_slider(resolved)
                return resolved
    except ImportError:
        pass
    if not is_backing_user_dirty(session) and _should_seed_widgets_from_canonical(session):
        canonical = canonical_backing_filters(session) or {}
        canon_bpm = normalize_backing_bpm(canonical.get("backing_track_bpm"))
        if canon_bpm is not None:
            session["backing_track_bpm"] = int(canon_bpm)
            _mirror_slider(int(canon_bpm))
            return int(canon_bpm)
    bpm = normalize_backing_bpm(session.get("backing_track_bpm"), default=default_bpm)
    if bpm is not None and (is_backing_user_dirty(session) or _should_seed_widgets_from_canonical(session)):
        session["backing_track_bpm"] = int(bpm)
        _mirror_slider(int(bpm))
    return int(bpm or default_bpm)


def prepare_backing_durable_widgets(
    session: dict[str, Any],
    *,
    sync_id: str = "",
    default_bpm: int = 100,
    default_groove: str = "",
    default_meter: str = "4/4",
) -> None:
    """Bind all visible widget keys to canonical blob before Step 1/2 widgets render."""
    if sync_id:
        bind_backing_rendered_widgets_from_canonical(
            session,
            sync_id=sync_id,
            default_bpm=default_bpm,
            default_groove=default_groove,
            default_meter=default_meter,
        )
        return
    prepare_backing_scope_for_widget(session)


def prepare_backing_scope_for_widget(session: dict[str, Any]) -> None:
    """Bind scope/loop widgets to canonical blob before Step 1 widgets render."""
    if not _should_seed_widgets_from_canonical(session):
        return
    canonical = canonical_backing_filters(session)
    if canonical is None:
        return
    session["backing_track_scope"] = normalize_backing_scope(canonical.get("backing_track_scope"))
    section = str(canonical.get("backing_track_single_section") or "").strip()
    if section:
        session["backing_track_single_section"] = section
    multi = _normalize_multi_sections(canonical.get("backing_track_multi_sections"))
    if multi:
        session["backing_track_multi_sections"] = multi
    elif section and normalize_backing_scope(session.get("backing_track_scope")) == "Selected sections":
        session["backing_track_multi_sections"] = [section]
    session["backing_track_loops"] = normalize_backing_loops(canonical.get("backing_track_loops"))
    quick = str(canonical.get("backing_quick_section") or "").strip()
    if quick:
        session["backing_quick_section"] = quick
    session[BACKING_WIDGETS_SEEDED_KEY] = True
    session.pop(BACKING_RESTORED_KEY, None)


def prepare_backing_meter_for_widget(session: dict[str, Any], *, default_meter: str = "4/4") -> tuple[str, bool]:
    """Return meter for Step 2 radio; only seed widget keys on restore / first load."""
    try:
        from backing_play_session import backing_play_session_has_override, effective_backing_play_overrides

        if backing_play_session_has_override(session, "meter"):
            ov = effective_backing_play_overrides(session)
            meter = normalize_backing_meter(str(ov.get("meter") or default_meter), default=default_meter)
            session["backing_time_signature"] = meter
            if "meter_override" in ov:
                session["backing_time_signature_override"] = bool(ov.get("meter_override"))
            return meter, bool(session.get("backing_time_signature_override"))
    except ImportError:
        pass
    if _should_seed_widgets_from_canonical(session):
        canonical = canonical_backing_filters(session) or {}
        meter_raw = str(canonical.get("backing_time_signature") or "").strip()
        override = bool(canonical.get("backing_time_signature_override"))
        if not override:
            # Saved meter without a user override is stale (default "4/4"): the
            # active song's own meter wins.
            meter_raw = str(default_meter or "").strip()
        if meter_raw or override:
            meter = normalize_backing_meter(meter_raw or default_meter)
            session["backing_time_signature"] = meter
            session["backing_time_signature_override"] = override
            _seed_meter_override_song(session, canonical, override)
            session[BACKING_WIDGETS_SEEDED_KEY] = True
            session.pop(BACKING_RESTORED_KEY, None)
            return meter, override
    meter = normalize_backing_meter(session.get("backing_time_signature"), default=default_meter)
    override = bool(session.get("backing_time_signature_override"))
    return meter, override


# --- Backing state v2: ONE validated write path for the playback settings (user, 2026-12-04) ------------------------
# Every writer of the saved Backing record goes through settings_write_policy(). Only three kinds of write may change
# the musician's playback settings (Feel, tempo, meter):
#   edit      - a Backing control's own change: ONLY the field(s) that control owns (a Feel change never writes a tempo)
#   activate  - a source becoming active (backing_context_<source>): its own defaults, for its own owner
#   restore   - cloud / workspace / startup restore: gated by the caller (owner + settings version, never timestamps)
# Everything else (autosave, page change, Play, Stop, Key Cycling, reconcile, play-session expiry ...) only PERSISTS:
# the settings fields come from the active source's own record, never from the controls; with no record of its own
# (another source's, an ownerless legacy one) or an unknown owner, nothing is written for it.
SETTINGS_FIELDS = (
    "backing_groove_style",
    "backing_track_bpm",
    "backing_time_signature",
    "backing_time_signature_override",
    "backing_time_signature_override_song",
)
BACKING_EDIT_FIELDS_KEY = "_backing_edit_fields"
_EDIT_REASONS = frozenset({"backing_edit", "local_edit_preserve"})
_RESTORE_REASONS = frozenset({"cloud_restore", "workspace_restore", "startup_restore"})


def settings_write_class(reason: Any) -> str:
    r = str(reason or "")
    if r.startswith("backing_context_"):
        return "activate"
    if r.startswith("canonical_"):
        return "restore"  # the controls put back ON the saved record: it writes the record's own values
    if r in _EDIT_REASONS:
        return "edit"
    if r in _RESTORE_REASONS:
        return "restore"
    return "persist"


def note_backing_edit_fields(session: Any, *fields: str) -> None:
    """A Backing control's callback names the setting(s) it changed (a Feel change names only the Feel)."""
    try:
        cur = session.get(BACKING_EDIT_FIELDS_KEY)
        merged = set(cur) if isinstance(cur, (list, set, tuple)) else set()
        merged.update(str(f) for f in fields if f)
        session[BACKING_EDIT_FIELDS_KEY] = sorted(merged)
    except Exception:  # noqa: BLE001
        pass


def settings_write_policy(
    session: Any, normalized: dict[str, Any], *, reason: str, owner: str
) -> tuple[bool, dict[str, Any]]:
    """(write?, values) for a write of the saved Backing record by ``reason`` for ``owner``."""
    cls = settings_write_class(reason)
    if cls in ("activate", "restore"):
        return True, normalized
    existing = session.get(BACKING_STATE_KEY) if hasattr(session, "get") else None
    existing = existing if isinstance(existing, dict) else None
    # The record is this source's own when it was saved for this owner (an unknown owner only ever matches an
    # ownerless record - never a known source's).
    own = existing is not None and str(existing.get(BACKING_STATE_OWNER_FIELD) or "") == str(owner or "")
    out = dict(normalized)
    if cls == "edit":
        edited = session.pop(BACKING_EDIT_FIELDS_KEY, None) if hasattr(session, "pop") else None
        edited = set(edited) if isinstance(edited, (list, set, tuple)) else set()
        if not owner and existing is not None and not own:
            return False, out  # never re-stamp a known source's record as ownerless
        if own and edited:
            # Only the field(s) the musician's control changed (a callback names them; none named = all).
            for f in SETTINGS_FIELDS:
                if f not in edited and f in existing:
                    out[f] = existing[f]
        return True, out
    # persist
    if existing is None:
        return True, out  # nothing saved at all yet: nothing to protect
    if owner and not own:
        try:
            drawn_for = str(session.get(BACKING_CONTROLS_DRAWN_FOR_KEY) or "").strip()
        except Exception:  # noqa: BLE001
            drawn_for = ""
        if drawn_for == owner:
            return True, out  # the controls on screen are this source's own (drawn for it): they may start its record
    if not own:
        try:
            session["_backing_persist_skipped"] = {"reason": str(reason or ""), "owner": str(owner or "")}
        except Exception:  # noqa: BLE001
            pass
        return False, out
    for f in SETTINGS_FIELDS:
        if f in existing:
            out[f] = existing[f]
    return True, out


def record_may_drive_controls(session: Any, *, reason: str, record_owner: str) -> bool:
    """May a record just written for ``record_owner`` put its Feel / tempo / meter on the controls?

    An activation (the source's own start values) and the musician's own edit always do. A persist or restore only
    when the record is provably the active source's: never an ownerless (pre-owner, legacy) record, and never one
    saved for another source while the active source is known (Backing state v2, user 2026-12-04: "unknown-owner
    records never contaminate the active source" - a legacy Ballad/100 record put 100 on Perfect at start-up).
    While the active source is not known yet (start-up), an owned record still restores (cross-device / reload)."""
    if settings_write_class(reason) in ("activate", "edit"):
        return True
    rec_owner = str(record_owner or "").strip()
    if not rec_owner:
        return False
    try:
        live = str(backing_state_owner(session) or "").strip()
    except Exception:  # noqa: BLE001
        live = ""
    return not live or live == rec_owner


def _as_the_visit_has_it(session: Any, filters: dict[str, Any]) -> dict[str, Any]:
    """The active song's tempo and Feel come from its visit (song_visit_bpm / song_visit_groove); a saved record only
    copies them, so an older copy never brings an ended visit's values back. Other sources' records are unchanged."""
    try:
        from song_visit_groove import project_filters

        return project_filters(session, filters)
    except Exception:  # noqa: BLE001
        return filters


def own_settings_record(session: Any) -> dict[str, Any] | None:
    """The saved Backing record when it is the ACTIVE source's own (None otherwise)."""
    try:
        rec = session.get(BACKING_STATE_KEY)
        if not isinstance(rec, dict):
            return None
        owner = str(backing_state_owner(session) or "")
        # An unknown owner never "owns" anything: an ownerless (legacy) record is nobody's own (v2).
        own = owner and str(rec.get(BACKING_STATE_OWNER_FIELD) or "") == owner
        return _as_the_visit_has_it(session, rec) if own else None
    except Exception:  # noqa: BLE001
        return None


def project_own_settings_onto_controls(
    session: Any, *, sync_id: str = "", slider_key: str = "", fields: tuple[str, ...] = ("groove", "bpm", "meter")
) -> bool:
    """The controls are a VIEW of the active source's own record: put the Feel, tempo and meter controls on it.

    A control is written only when it differs from the record (the write guard skips equal writes), so a change the
    musician is making is never pushed back: their change reaches the record through the control's own callback
    before the page runs. Call it right before the control is drawn (Streamlit refuses a write after that)."""
    rec = own_settings_record(session)
    if rec is None:
        return False
    changed = False

    def _put(key: str, value: Any) -> None:
        nonlocal changed
        try:
            if session.get(key) != value:
                session[key] = value
                changed = True
        except Exception:  # noqa: BLE001 - the control is already drawn in this run: leave it for the next one
            pass

    if "groove" in fields:
        groove = rec.get("backing_groove_style")
        if groove:
            _put("backing_groove_style", groove)
    if "bpm" in fields:
        bpm = normalize_backing_bpm(rec.get("backing_track_bpm"))
        if bpm is not None:
            keys = [slider_key] if slider_key else []
            if not keys and sync_id:
                try:
                    from backing_practice_key_control import backing_bpm_control_owner
                    from songs.playback_defaults import backing_bpm_slider_widget_key

                    keys = [backing_bpm_slider_widget_key(sync_id, owner=backing_bpm_control_owner(session)),
                            backing_bpm_slider_widget_key(sync_id)]
                except Exception:  # noqa: BLE001
                    keys = []
            for key in keys:
                if key and (key == slider_key or key in session):
                    _put(key, int(bpm))
            _put("backing_track_bpm", int(bpm))
    if "meter" in fields:
        meter = rec.get("backing_time_signature")
        if meter and BACKING_METER_WIDGET_KEY in session:
            _put(BACKING_METER_WIDGET_KEY, meter)
    return changed


def write_canonical_backing_state(
    session: dict[str, Any],
    filters: dict[str, Any],
    *,
    reason: str = "",
    local_edit: bool = False,
    owner: str | None = None,
) -> dict[str, Any]:
    normalized = _normalize_filters(filters)
    owner_now = backing_state_owner(session) if owner is None else str(owner or "")
    allowed, normalized = settings_write_policy(session, normalized, reason=reason, owner=owner_now)
    if not allowed:
        existing = session.get(BACKING_STATE_KEY)
        return _normalize_filters(existing) if isinstance(existing, dict) else normalized
    normalized = _as_the_visit_has_it(session, normalized) if owner_now == backing_state_owner(session) else normalized
    session[BACKING_STATE_KEY] = {
        **normalized,
        "last_write_reason": reason or None,
        BACKING_STATE_OWNER_FIELD: owner_now,
        BACKING_SETTINGS_REV_FIELD: backing_settings_rev(session),
    }
    _note_ledger(session, "saved_settings", reason, normalized)
    if not session.get(BACKING_USER_EDITS_ALLOWED_KEY):
        _apply_filters_to_session_keys(
            session, normalized, settings=record_may_drive_controls(session, reason=reason, record_owner=owner_now)
        )
    if local_edit:
        mark_backing_local_edit(session)
    session.pop(BACKING_PENDING_SYNC_KEY, None)
    return normalized


def prepare_backing_page(session: dict[str, Any]) -> dict[str, Any]:
    """Reconcile Backing canonical blob before page widgets render."""
    _clear_spurious_backing_dirty(session)
    prepare_backing_transport_for_session(session)
    # A pending edit made for another source is not this source's edit (falls through to the foreign-controls check).
    drop_foreign_backing_pending_edit(session, where="prepare")
    if is_backing_user_dirty(session):
        gathered = gather_backing_filters(session)
        return write_canonical_backing_state(
            session,
            gathered,
            reason="local_edit_preserve",
            local_edit=False,
        )
    gathered = gather_backing_filters(session)
    canonical = canonical_backing_filters(session)
    if canonical is not None and _filters_differ(canonical, gathered):
        if _should_seed_widgets_from_canonical(session) or (
            _filters_have_content(canonical)
            and _gathered_looks_like_song_defaults(gathered, canonical=canonical)
        ):
            return seed_backing_widgets_from_canonical(
                session,
                canonical,
                reason="canonical_over_defaults",
            )
        if _filters_have_content(gathered) and not _gathered_looks_like_song_defaults(gathered):
            if str(session.get(BACKING_USER_EDIT_OWNER_KEY) or "") != str(backing_state_owner(session) or ""):
                # The controls still hold another source's values (a Ballad chosen on Misty, a jam's tempo) or values
                # a programmatic path left there: they are not this source's. Its own saved settings win and the
                # controls are put back on them (user, 2026-12-03: Custom / jam reverted to Ballad 100).
                return seed_backing_widgets_from_canonical(session, canonical, reason="canonical_over_foreign_controls")
            merged = dict(canonical)
            merged.update(gathered)
            return write_canonical_backing_state(
                session,
                merged,
                reason="session_backing_wins",
                local_edit=True,
            )
    if canonical is not None and _should_seed_widgets_from_canonical(session):
        return seed_backing_widgets_from_canonical(session, canonical, reason="canonical_preserve")
    if canonical is not None:
        return canonical
    if _filters_have_content(gathered):
        return write_canonical_backing_state(session, gathered, reason="reconcile_on_load")
    return gathered


def commit_backing_canonical_blob_only(
    session: dict[str, Any],
    *,
    reason: str = "reconcile",
    local_edit: bool = False,
) -> dict[str, Any]:
    """Update canonical blob from session without writing widget-backed keys.

    Safe after Backing widgets render — use instead of write_canonical_backing_state
    or prepare_backing_durable_widgets on post-render paths.
    """
    filters = gather_backing_filters(session)
    normalized = _normalize_filters(filters)
    owner_now = backing_state_owner(session)
    allowed, normalized = settings_write_policy(session, normalized, reason=reason, owner=owner_now)
    if not allowed:
        session.pop(BACKING_PENDING_SYNC_KEY, None)
        existing = session.get(BACKING_STATE_KEY)
        return _normalize_filters(existing) if isinstance(existing, dict) else normalized
    normalized = _as_the_visit_has_it(session, normalized) if owner_now == backing_state_owner(session) else normalized
    session[BACKING_STATE_KEY] = {
        **normalized,
        "last_write_reason": reason or None,
        BACKING_STATE_OWNER_FIELD: owner_now,
        BACKING_SETTINGS_REV_FIELD: backing_settings_rev(session),
    }
    _note_ledger(session, "saved_settings", reason, normalized)
    if local_edit:
        mark_backing_local_edit(session)
    session.pop(BACKING_PENDING_SYNC_KEY, None)
    return normalized


def backing_controls_are_foreign(session: Any) -> bool:
    """True when the Backing controls in this session were last drawn for ANOTHER source.

    Right after a source switch (Generator jam -> Style Jam, one song -> another) the plain control keys still hold
    the previous source's Feel / tempo until the Backing page draws them for the new source. Nothing the musician
    did makes those values the new source's settings (user, 2026-12-03: Style Jam Blues rendered as Jazz swing - a
    page-change save wrote the Generator's Feel into the Style Jam's record a moment after its own Blues was set)."""
    try:
        drawn_for = str(session.get(BACKING_CONTROLS_DRAWN_FOR_KEY) or "").strip()
        if not drawn_for:
            return False  # never drawn in this session (fresh load / restore): unchanged behaviour
        return drawn_for != str(backing_state_owner(session) or "")
    except Exception:  # noqa: BLE001
        return False


def commit_backing_state_from_session(session: dict[str, Any], *, reason: str = "autosave") -> dict[str, Any]:
    if backing_controls_are_foreign(session):
        # A save (autosave, page change, song edit ...) never turns another source's controls into this source's
        # settings: its own record stays as it is; with no record yet there is nothing of its own to save.
        session["_backing_foreign_controls_save_kept"] = str(reason or "")
        return canonical_backing_filters(session) or {}
    filters = gather_backing_filters(session)
    if reason not in ("autosave",):
        return write_canonical_backing_state(session, filters, reason=reason, local_edit=False)
    filters = _preserve_durable_filters_for_autosave(session, filters, reason=reason)
    return write_canonical_backing_state(session, filters, reason=reason, local_edit=False)


def flush_backing_edits(session: dict[str, Any], *, reason: str = "backing_edit") -> dict[str, Any]:
    if drop_foreign_backing_pending_edit(session, where=f"flush:{reason}"):
        # Never save another source's pending values as this source's settings; this source keeps what it has.
        return canonical_backing_filters(session) or {}
    filters = gather_backing_filters(session)
    if reason == "stop":
        return commit_backing_canonical_blob_only(session, reason=reason)
    # Pending Play: a lagging Feel/BPM remount must not overwrite the committed
    # selection (shared path with BPM replace — no Feel-only force flag).
    try:
        from backing_key_cycle import key_cycle_settings_pending

        # Backing state v2 (user, 2026-12-04): a field a Backing control's own callback named IS the musician's edit -
        # never "audible lag". Choosing Jazz swing for a new jam while the previous jam's Jazz swing take was still
        # playing was reverted to the new jam's Bossa nova here.
        _named = session.get(BACKING_EDIT_FIELDS_KEY) if reason == "backing_edit" else None
        _named = set(_named) if isinstance(_named, (list, set, tuple)) else set()
        if key_cycle_settings_pending(session):
            canonical = canonical_backing_filters(session) or {}
            canon_groove = normalize_backing_groove(
                canonical.get("backing_groove_style")
            )
            gathered_groove = normalize_backing_groove(
                filters.get("backing_groove_style")
            )
            if (
                canon_groove
                and gathered_groove
                and canon_groove != gathered_groove
                and "backing_groove_style" not in _named
                and _gathered_feel_matches_audible_lag(session, gathered_groove)
            ):
                filters["backing_groove_style"] = canon_groove
                session["backing_groove_style"] = canon_groove
            canon_bpm = normalize_backing_bpm(canonical.get("backing_track_bpm"))
            gathered_bpm = normalize_backing_bpm(filters.get("backing_track_bpm"))
            if (
                canon_bpm is not None
                and gathered_bpm is not None
                and int(canon_bpm) != int(gathered_bpm)
                and "backing_track_bpm" not in _named
                and _gathered_bpm_matches_audible_lag(session, int(gathered_bpm))
            ):
                filters["backing_track_bpm"] = int(canon_bpm)
                session["backing_track_bpm"] = int(canon_bpm)
                session["bpm"] = int(canon_bpm)
    except Exception:
        pass
    return write_canonical_backing_state(session, filters, reason=reason, local_edit=False)


def _gathered_feel_matches_audible_lag(session: dict[str, Any], gathered_groove: str) -> bool:
    """True when the widget Feel echoes the sealed/audible arrangement (remount lag)."""
    audible = str(session.get("_kc_audible_groove") or "").strip()
    if audible and normalize_backing_groove(audible) == gathered_groove:
        return True
    sig = session.get("_kc_audible_signature") or session.get("_last_backing_signature")
    if isinstance(sig, (tuple, list)) and len(sig) >= 4:
        try:
            return normalize_backing_groove(sig[3]) == gathered_groove
        except Exception:
            return False
    return False


def _gathered_bpm_matches_audible_lag(session: dict[str, Any], gathered_bpm: int) -> bool:
    try:
        audible = int(session.get("_kc_audible_bpm") or 0)
    except (TypeError, ValueError):
        audible = 0
    if audible > 0 and audible == int(gathered_bpm):
        return True
    sig = session.get("_kc_audible_signature") or session.get("_last_backing_signature")
    if isinstance(sig, (tuple, list)) and len(sig) >= 5:
        try:
            return int(sig[4]) == int(gathered_bpm)
        except (TypeError, ValueError):
            return False
    return False


def backing_filters_for_workspace_envelope(
    session: dict[str, Any],
    *,
    state_blob: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalized ``music_workspace_state.backing_filters`` from canonical blob or live widgets."""
    filters, source = _resolve_backing_filters_for_envelope(session, state_blob=state_blob)
    session["_backing_filters_source"] = source
    return filters


def _backing_filters_from_blob(state: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(state, dict):
        return None
    meta = state.get(BACKING_STATE_KEY)
    if isinstance(meta, dict):
        filters = _normalize_filters(meta)
        if _filters_have_content(filters):
            return filters
    ws = state.get("music_workspace_state")
    if isinstance(ws, dict) and isinstance(ws.get("backing_filters"), dict):
        filters = _normalize_filters(ws["backing_filters"])
        if _filters_have_content(filters):
            return filters
    session_extra = state.get("session") if isinstance(state.get("session"), dict) else {}
    if isinstance(session_extra, dict):
        filters = _normalize_filters(
            {
                key: session_extra.get(key)
                for key in (*BACKING_SCALAR_KEYS, BACKING_METER_OVERRIDE_SONG_KEY)
                if key in session_extra
            }
        )
        if _filters_have_content(filters):
            return filters
    return None


def apply_cloud_backing_state_if_allowed(session: dict[str, Any], state: dict[str, Any]) -> bool:
    if is_backing_user_dirty(session):
        session["_backing_restore_skipped_reason"] = "local_dirty"
        session["_backing_restore_source"] = "skipped_local_dirty"
        return False
    _clear_spurious_backing_dirty(session)
    if backing_payload_not_newer_than_local(session, state):
        # This session's own write coming back, or an older / out-of-order copy: the newer edit stands.
        session["_backing_restore_skipped_reason"] = "not_newer_than_local"
        session["_backing_restore_source"] = "skipped_not_newer"
        return False
    # Backing state v2 (user, 2026-12-04): one saved slot - a copy saved for ANOTHER source never evicts the active
    # source's own record (and its newer edits). At start-up (source not known yet / nothing saved) it restores.
    try:
        _meta = state.get(BACKING_STATE_KEY) if isinstance(state, dict) else None
        _incoming_owner = str((_meta or {}).get(BACKING_STATE_OWNER_FIELD) or "") if isinstance(_meta, dict) else ""
        _owner_now = str(backing_state_owner(session) or "")
        if _owner_now and own_settings_record(session) is not None and _incoming_owner and _incoming_owner != _owner_now:
            session["_backing_restore_skipped_reason"] = "other_source"
            session["_backing_restore_source"] = "skipped_other_source"
            return False
    except Exception:  # noqa: BLE001
        pass
    filters = _backing_filters_from_blob(state)
    if not filters:
        try:
            from music_persistent_state import APP_ID
            from suite_cloud_state import load_cloud_full_session

            cloud_state, _ = load_cloud_full_session(APP_ID)
            if isinstance(cloud_state, dict):
                filters = _backing_filters_from_blob(cloud_state)
        except Exception:
            filters = None
    if not filters:
        session.pop(BACKING_RESTORED_KEY, None)
        session["_backing_restore_source"] = "skipped_no_blob"
        return False
    # Restored settings keep the owner they were saved for (never re-stamped as the source active right now).
    stored_owner = ""
    meta = state.get(BACKING_STATE_KEY) if isinstance(state, dict) else None
    if isinstance(meta, dict):
        stored_owner = str(meta.get(BACKING_STATE_OWNER_FIELD) or "")
    write_canonical_backing_state(session, filters, reason="cloud_restore", owner=stored_owner)
    adopt_backing_settings_rev(session, state)
    meta_now = session.get(BACKING_STATE_KEY)
    if isinstance(meta_now, dict):
        meta_now[BACKING_SETTINGS_REV_FIELD] = backing_settings_rev(session)
    session[BACKING_RESTORED_KEY] = True
    session.pop(BACKING_WIDGETS_SEEDED_KEY, None)
    session["_backing_restore_skipped_reason"] = None
    session["_backing_restore_source"] = "cloud_restore"
    clear_backing_local_edit(session)
    return True


def apply_backing_source_state_from_ami(
    session: dict[str, Any],
    source_state: dict[str, Any],
) -> None:
    if not isinstance(source_state, dict):
        return
    filters = gather_backing_filters(session)
    widgets = source_state.get("widget_params")
    if isinstance(widgets, dict):
        for key in BACKING_SCALAR_KEYS:
            if key not in widgets or widgets[key] in (None, ""):
                continue
            if key == "backing_track_multi_sections":
                filters[key] = _normalize_multi_sections(widgets[key])
            elif key == "backing_track_bpm":
                filters[key] = normalize_backing_bpm(widgets[key])
            elif key == "backing_volume":
                filters[key] = normalize_backing_volume(widgets[key])
            elif key == "backing_track_loops":
                filters[key] = normalize_backing_loops(widgets[key])
            elif key == "backing_time_signature_override":
                filters[key] = bool(widgets[key])
            elif key == "backing_groove_style":
                filters[key] = normalize_backing_groove(widgets[key])
            elif key == "backing_track_scope":
                filters[key] = normalize_backing_scope(widgets[key])
            elif key == "backing_time_signature":
                filters[key] = normalize_backing_meter(widgets[key])
            else:
                filters[key] = str(widgets[key]).strip()
    write_canonical_backing_state(session, filters, reason="ami_return")
    clear_backing_local_edit(session)


def resolve_backing_trace_payloads(
    st: Any,
    session: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Resolve envelope (canonical-derived) and cloud payloads for ?dev=1 backing trace."""
    envelope: dict[str, Any] = {}
    cloud: dict[str, Any] = {}

    filters, source = _resolve_backing_filters_for_envelope(session)
    session["_backing_filters_source"] = source
    if _filters_have_content(filters):
        ws = session.get("music_workspace_state")
        ws_shell = dict(ws) if isinstance(ws, dict) else {}
        envelope = {
            "music_workspace_state": {**ws_shell, "backing_filters": filters},
            BACKING_STATE_KEY: session.get(BACKING_STATE_KEY) or filters,
        }

    last_write = session.get("_suite_last_cloud_save_payload")
    if isinstance(last_write, dict) and session.get("_suite_persist_last_save_cloud"):
        cloud = last_write
        session["_backing_cloud_payload_source"] = "last_write"
    else:
        try:
            from music_persistent_state import APP_ID
            from suite_cloud_state import load_cloud_full_session

            cloud_state, _ = load_cloud_full_session(APP_ID)
            if isinstance(cloud_state, dict):
                cloud = cloud_state
            session["_backing_cloud_payload_source"] = "fetch" if cloud else "none"
        except Exception:
            session["_backing_cloud_payload_source"] = "none"

    return envelope, cloud


def _trace_bpm(val: Any) -> int | str:
    if val in (None, ""):
        return ""
    try:
        return int(val)
    except (TypeError, ValueError):
        return ""


def classify_backing_sync_failure_class(trace: dict[str, Any]) -> str:
    """Classify Test C failure into Dell save vs phone restore vs flush timing."""
    widget_bpm = _trace_bpm(trace.get("backing_widget_bpm"))
    canonical_bpm = _trace_bpm(trace.get("backing_canonical_bpm"))
    payload_bpm = _trace_bpm(trace.get("backing_payload_bpm"))
    cloud_bpm = _trace_bpm(trace.get("backing_cloud_bpm"))
    pending = bool(trace.get("backing_pending_sync"))
    last_write = str(trace.get("backing_last_write") or "")
    force_reason = str(trace.get("force_save_reason") or "")
    restore_source = str(trace.get("backing_restore_source") or "")
    last_save_cloud = bool(trace.get("last_save_cloud"))

    if restore_source.startswith("skipped"):
        return "phone_restore_skipped"

    if (
        cloud_bpm != ""
        and widget_bpm != ""
        and cloud_bpm != widget_bpm
        and restore_source == "cloud_restore"
        and _gathered_looks_like_song_defaults(
            {
                "backing_track_scope": trace.get("backing_widget_scope"),
                "backing_track_loops": trace.get("backing_widget_loops"),
                "backing_quick_section": trace.get("backing_widget_quick_section"),
                "backing_track_bpm": widget_bpm,
            }
        )
    ):
        return "phone_restore_overwrite_defaults"

    if widget_bpm != "" and canonical_bpm != "" and widget_bpm != canonical_bpm:
        return "dell_widget_canonical_mismatch"

    if trace.get("backing_widget_canonical_mismatch"):
        return "rendered_canonical_mismatch"

    if canonical_bpm != "" and payload_bpm != "" and canonical_bpm != payload_bpm:
        return "dell_canonical_payload_mismatch"

    if payload_bpm != "" and cloud_bpm != "" and payload_bpm != cloud_bpm:
        return "dell_payload_cloud_mismatch"

    if pending and force_reason != "backing_edit":
        block = str(trace.get("force_save_block_reason") or trace.get("cloud_write_error") or "")
        if block:
            return f"flush_save_not_triggered:{block}"
        return "flush_save_not_triggered"

    if widget_bpm != "" and not last_save_cloud and force_reason != "backing_edit":
        block = str(trace.get("force_save_block_reason") or trace.get("cloud_write_error") or "")
        if block:
            return f"flush_save_not_triggered:{block}"
        return "flush_save_not_triggered"

    if (
        widget_bpm != ""
        and canonical_bpm == widget_bpm
        and payload_bpm == widget_bpm
        and (cloud_bpm == "" or cloud_bpm == payload_bpm)
    ):
        return "path_ok"

    if cloud_bpm != "" and widget_bpm == cloud_bpm:
        return "path_ok"

    return "unclassified"


def record_backing_disk_payload_trace(session: dict[str, Any], state: dict[str, Any]) -> None:
    """Capture backing BPM from the disk/cloud payload about to be written."""
    if not isinstance(state, dict):
        return
    ws = state.get("music_workspace_state")
    bf: dict[str, Any] = {}
    if isinstance(ws, dict) and isinstance(ws.get("backing_filters"), dict):
        bf = _normalize_filters(ws["backing_filters"])
    elif isinstance(state.get(BACKING_STATE_KEY), dict):
        bf = _normalize_filters(state[BACKING_STATE_KEY])
    session["_music_backing_payload_bpm"] = bf.get("backing_track_bpm", "")
    session["_music_backing_payload_scope"] = bf.get("backing_track_scope", "")
    session["_music_backing_payload_loops"] = bf.get("backing_track_loops", "")
    session["_music_backing_payload_groove"] = bf.get("backing_groove_style", "")


def collect_backing_device_context(st: Any | None, session: dict[str, Any]) -> dict[str, Any]:
    """Device id + timestamps for cross-device Test C comparison."""
    device_id = "unknown"
    if st is not None:
        try:
            from music_persistent_state import get_music_device_id

            device_id = get_music_device_id(st)
        except ImportError:
            pass

    cloud_updated = (
        session.get("_suite_cloud_fetch_updated_at")
        or session.get("_suite_persist_debug_cloud_ts")
        or ""
    )
    if not cloud_updated and st is not None:
        try:
            from music_persistent_state import APP_ID
            from suite_cloud_state import load_cloud_full_session

            _, cloud_ts = load_cloud_full_session(APP_ID)
            if cloud_ts:
                cloud_updated = cloud_ts
                session["_suite_cloud_fetch_updated_at"] = cloud_ts
        except Exception:
            pass

    local_updated = (
        session.get("_suite_persist_debug_disk_ts")
        or session.get("_suite_persist_last_save_at")
        or session.get("_suite_persist_last_restore_at")
        or ""
    )

    cloud_writer_device = ""
    cloud_writer_updated = ""
    last_write = session.get("_suite_last_cloud_save_payload")
    if isinstance(last_write, dict):
        ws = last_write.get("music_workspace_state")
        if isinstance(ws, dict):
            cloud_writer_device = str(ws.get("device_id") or "")
            cloud_writer_updated = str(ws.get("updated_at") or "")
    if not cloud_writer_device:
        ws_local = session.get("music_workspace_state")
        if isinstance(ws_local, dict):
            cloud_writer_device = str(ws_local.get("device_id") or "")
            if not cloud_writer_updated:
                cloud_writer_updated = str(ws_local.get("updated_at") or "")

    return {
        "device_id": device_id,
        "trace_captured_at": _utc_now_iso(),
        "cloud_updated_at": cloud_updated,
        "local_updated_at": local_updated,
        "backing_last_save_at": session.get("_suite_persist_last_save_at", ""),
        "backing_local_edit_at": session.get(BACKING_LOCAL_EDIT_TS_KEY, ""),
        "backing_cloud_writer_device_id": cloud_writer_device,
        "backing_cloud_writer_updated_at": cloud_writer_updated,
    }


def format_backing_device_compare_trace(trace: dict[str, Any]) -> str:
    """Single copy-paste block for side-by-side Dell vs phone comparison."""
    lines = ["# Backing device compare (Test C)", ""]
    for label in BACKING_DEVICE_COMPARE_LABELS:
        val = trace.get(label)
        if val is None or val == "":
            lines.append(f"{label}: (empty)")
        else:
            lines.append(f"{label}: {val}")
    return "\n".join(lines)


def classify_backing_stale_cloud_hint(trace: dict[str, Any]) -> str:
    """Single-device hint: cloud may be older than local or rendered widgets."""
    cloud_updated = str(trace.get("cloud_updated_at") or "")
    local_updated = str(trace.get("local_updated_at") or "")
    last_save = str(trace.get("backing_last_save_at") or "")
    cloud_bpm = _trace_bpm(trace.get("backing_cloud_bpm"))
    rendered_bpm = _trace_bpm(trace.get("backing_rendered_bpm"))
    payload_bpm = _trace_bpm(trace.get("backing_payload_bpm"))

    if trace.get("backing_widget_canonical_mismatch"):
        return "rendered_widgets_stale_vs_canonical"

    if cloud_bpm != "" and rendered_bpm != "" and cloud_bpm != rendered_bpm:
        if local_updated and cloud_updated and local_updated > cloud_updated:
            return "local_newer_than_cloud_fetch"
        if last_save and cloud_updated and last_save > cloud_updated:
            return "local_save_after_cloud_fetch"
        return "rendered_differs_from_cloud"

    if payload_bpm != "" and cloud_bpm != "" and payload_bpm != cloud_bpm:
        if trace.get("last_save_cloud"):
            return "local_payload_ahead_of_cloud_fetch"
        return "payload_differs_from_cloud_fetch"

    if local_updated and cloud_updated and local_updated > cloud_updated:
        return "local_newer_than_cloud_no_field_diff"

    return ""


def snapshot_backing_path_trace(st: Any) -> dict[str, Any]:
    """Refresh full Backing path trace for ?dev=1 (widget → canonical → payload → cloud)."""
    try:
        from music_persistence_trace import get_trace, update_trace

        session = st.session_state
        sync_id = str(session.get("_backing_trace_sync_id") or "")
        envelope_payload, cloud_payload = resolve_backing_trace_payloads(st, session)
        trace = collect_backing_persistence_trace(
            session,
            envelope_payload=envelope_payload,
            cloud_payload=cloud_payload,
            sync_id=sync_id,
            st=st,
        )
        update_trace(st, **trace)
        return trace
    except Exception:
        return {}


def collect_backing_persistence_trace(
    session: dict[str, Any],
    *,
    payload: dict[str, Any] | None = None,
    envelope_payload: dict[str, Any] | None = None,
    cloud_payload: dict[str, Any] | None = None,
    sync_id: str = "",
    st: Any | None = None,
) -> dict[str, Any]:
    sync_backing_session_keys_for_save(session)
    effective_sync_id = sync_id or str(session.get("_backing_trace_sync_id") or "")
    canonical = canonical_backing_filters(session) or {}
    envelope: dict[str, Any] = {}
    cloud_meta: dict[str, Any] = {}
    env_src = envelope_payload if envelope_payload is not None else payload
    cloud_src = cloud_payload if cloud_payload is not None else payload
    if isinstance(env_src, dict):
        ws = env_src.get("music_workspace_state")
        if isinstance(ws, dict) and isinstance(ws.get("backing_filters"), dict):
            envelope = _normalize_filters(ws["backing_filters"])
        elif isinstance(env_src.get(BACKING_STATE_KEY), dict):
            envelope = _normalize_filters(env_src[BACKING_STATE_KEY])
    if isinstance(cloud_src, dict):
        cloud_meta = _backing_filters_from_blob(cloud_src) or {}
    payload_bpm = session.get("_music_backing_payload_bpm")
    if payload_bpm in (None, "") and envelope.get("backing_track_bpm") not in (None, ""):
        payload_bpm = envelope.get("backing_track_bpm")
    rendered_trace = collect_rendered_backing_widget_trace(session, sync_id=effective_sync_id)
    _, rendered_bpm = _rendered_bpm_from_session(session, sync_id=effective_sync_id)
    widget_bpm = rendered_bpm if rendered_bpm is not None else _widget_bpm_from_session(session)
    trace = {
        **rendered_trace,
        "backing_widget_bpm": widget_bpm if widget_bpm is not None else "",
        "backing_widget_scope": session.get(BACKING_SCOPE_WIDGET_KEY, ""),
        "backing_widget_loops": session.get(BACKING_LOOPS_WIDGET_KEY, ""),
        "backing_widget_groove": session.get("backing_groove_style", ""),
        "backing_widget_quick_section": session.get(BACKING_QUICK_SECTION_WIDGET_KEY, ""),
        "backing_canonical_bpm": canonical.get("backing_track_bpm", ""),
        "backing_canonical_groove": canonical.get("backing_groove_style", ""),
        "backing_canonical_scope": canonical.get("backing_track_scope", ""),
        "backing_canonical_loops": canonical.get("backing_track_loops", ""),
        "backing_canonical_meter": canonical.get("backing_time_signature", ""),
        "backing_canonical_section": canonical.get("backing_track_single_section", ""),
        "backing_filters_bpm": envelope.get("backing_track_bpm", ""),
        "backing_filters_groove": envelope.get("backing_groove_style", ""),
        "backing_filters_scope": envelope.get("backing_track_scope", ""),
        "backing_filters_loops": envelope.get("backing_track_loops", ""),
        "backing_filters_meter": envelope.get("backing_time_signature", ""),
        "backing_filters_section": envelope.get("backing_track_single_section", ""),
        "cloud_payload_backing_bpm": cloud_meta.get("backing_track_bpm", ""),
        "cloud_payload_backing_groove": cloud_meta.get("backing_groove_style", ""),
        "cloud_payload_backing_scope": cloud_meta.get("backing_track_scope", ""),
        "cloud_payload_backing_loops": cloud_meta.get("backing_track_loops", ""),
        "cloud_payload_backing_meter": cloud_meta.get("backing_time_signature", ""),
        "cloud_payload_backing_section": cloud_meta.get("backing_track_single_section", ""),
        "backing_cloud_bpm": cloud_meta.get("backing_track_bpm", ""),
        "backing_cloud_scope": cloud_meta.get("backing_track_scope", ""),
        "backing_cloud_loops": cloud_meta.get("backing_track_loops", ""),
        "backing_cloud_groove": cloud_meta.get("backing_groove_style", ""),
        "backing_cloud_meter": cloud_meta.get("backing_time_signature", ""),
        "backing_cloud_section": cloud_meta.get("backing_track_single_section", ""),
        "backing_payload_bpm": payload_bpm if payload_bpm is not None else "",
        "backing_payload_scope": session.get("_music_backing_payload_scope", envelope.get("backing_track_scope", "")),
        "backing_payload_loops": session.get("_music_backing_payload_loops", envelope.get("backing_track_loops", "")),
        "backing_payload_groove": session.get("_music_backing_payload_groove", envelope.get("backing_groove_style", "")),
        "backing_restore_source": session.get("_backing_restore_source", ""),
        "backing_render_bind_reason": session.get("_backing_render_bind_reason", ""),
        "restored_backing_bpm": session.get("backing_track_bpm", ""),
        "restored_backing_groove": session.get("backing_groove_style", ""),
        "restored_backing_scope": session.get("backing_track_scope", ""),
        "restored_backing_loops": session.get("backing_track_loops", ""),
        "restored_backing_meter": session.get("backing_time_signature", ""),
        "restored_backing_section": session.get("backing_track_single_section", ""),
        "restored_backing_quick_section": session.get("backing_quick_section", ""),
        "restored_backing_meter_override": session.get("backing_time_signature_override", ""),
        "backing_dirty": is_backing_locally_dirty(session),
        "backing_user_edit_intent": bool(session.get(BACKING_USER_EDIT_INTENT_KEY)),
        "backing_user_edits_allowed": bool(session.get(BACKING_USER_EDITS_ALLOWED_KEY)),
        "backing_restore_applied": bool(session.get(BACKING_RESTORED_KEY)),
        "backing_restore_skipped": session.get("_backing_restore_skipped_reason"),
        "backing_last_write": canonical.get("last_write_reason")
        or (session.get(BACKING_STATE_KEY) or {}).get("last_write_reason"),
        "backing_overwrite_source": session.get("_backing_overwrite_source"),
        "raw_backing_track_scope": session.get(BACKING_SCOPE_WIDGET_KEY, ""),
        "raw_backing_track_loops": session.get(BACKING_LOOPS_WIDGET_KEY, ""),
        "raw_backing_quick_section": session.get(BACKING_QUICK_SECTION_WIDGET_KEY, ""),
        "raw_backing_time_signature": session.get(BACKING_METER_WIDGET_KEY, ""),
        "raw_backing_time_signature_override": session.get(BACKING_METER_OVERRIDE_WIDGET_KEY, ""),
        "raw_pending_backing_loops": session.get("_pending_backing_loops", ""),
        "backing_pending_sync": bool(session.get(BACKING_PENDING_SYNC_KEY)),
        "backing_filters_source": session.get("_backing_filters_source", ""),
        "cloud_payload_source": session.get("_backing_cloud_payload_source", ""),
        "force_save_reason": session.get("_suite_persist_last_save_reason", ""),
        "last_save_cloud": bool(session.get("_suite_persist_last_save_cloud")),
        "cloud_save_blocked_reason": (
            ""
            if session.get("_suite_persist_last_save_cloud")
            else str(session.get("_suite_autosave_cloud_blocked_reason") or "")
        ),
    }
    try:
        from music_workspace_cloud_save import collect_save_transaction_diagnostics

        tx = collect_save_transaction_diagnostics(session)
        for key in (
            "force_save_requested",
            "force_save_reason",
            "force_save_allowed",
            "force_save_block_reason",
            "workspace_dirty_before_save",
            "workspace_dirty_fields",
            "envelope_built",
            "envelope_revision_before",
            "envelope_revision_after",
            "cloud_write_attempted",
            "cloud_write_succeeded",
            "cloud_write_error",
            "cloud_readback_attempted",
            "cloud_readback_revision",
            "cloud_readback_matches",
            "dirty_cleared_after_confirmed_save",
        ):
            if key in tx and tx[key] is not None:
                trace[key] = tx[key]
        if tx.get("force_save_block_reason") and not trace.get("cloud_save_blocked_reason"):
            if not session.get("_suite_persist_last_save_cloud"):
                trace["cloud_save_blocked_reason"] = tx["force_save_block_reason"]
        for key in (
            "save_cloud_full_session_failure_stage",
            "save_cloud_full_session_exception",
            "supabase_response_status",
            "cloud_upsert_attempted",
            "cloud_upsert_succeeded",
        ):
            if key in tx and tx[key] not in (None, "", "(none)"):
                trace[key] = tx[key]
    except ImportError:
        pass
    if st is not None:
        trace.update(collect_backing_device_context(st, session))
    trace["backing_stale_cloud_hint"] = classify_backing_stale_cloud_hint(trace)
    trace["backing_sync_failure_class"] = classify_backing_sync_failure_class(trace)
    return trace


def render_backing_state_debug(st: Any, session: dict[str, Any]) -> None:
    envelope_payload, cloud_payload = resolve_backing_trace_payloads(st, session)
    trace = collect_backing_persistence_trace(
        session,
        envelope_payload=envelope_payload,
        cloud_payload=cloud_payload,
    )
    st.sidebar.caption(
        f"**backing canonical:** scope=`{trace['backing_canonical_scope']}` "
        f"sec=`{trace['backing_canonical_section']}` "
        f"loops=`{trace['backing_canonical_loops']}` "
        f"meter=`{trace['backing_canonical_meter']}` "
        f"bpm=`{trace['backing_canonical_bpm']}` "
        f"groove=`{trace['backing_canonical_groove']}` "
        f"dirty=`{trace['backing_dirty']}`"
    )
    st.sidebar.caption(
        f"**backing envelope:** scope=`{trace['backing_filters_scope']}` "
        f"sec=`{trace['backing_filters_section']}` "
        f"loops=`{trace['backing_filters_loops']}` "
        f"meter=`{trace['backing_filters_meter']}` "
        f"bpm=`{trace['backing_filters_bpm']}` "
        f"groove=`{trace['backing_filters_groove']}`"
    )
    st.sidebar.caption(
        f"**backing cloud:** scope=`{trace['cloud_payload_backing_scope']}` "
        f"sec=`{trace['cloud_payload_backing_section']}` "
        f"loops=`{trace['cloud_payload_backing_loops']}` "
        f"meter=`{trace['cloud_payload_backing_meter']}` "
        f"bpm=`{trace['cloud_payload_backing_bpm']}` "
        f"groove=`{trace['cloud_payload_backing_groove']}`"
    )
    st.sidebar.caption(
        f"**backing widget:** scope=`{trace['restored_backing_scope']}` "
        f"sec=`{trace['restored_backing_section']}` "
        f"loops=`{trace['restored_backing_loops']}` "
        f"meter=`{trace['restored_backing_meter']}` "
        f"ovr=`{trace['restored_backing_meter_override']}` "
        f"quick=`{trace['restored_backing_quick_section']}` "
        f"bpm=`{trace['restored_backing_bpm']}` "
        f"groove=`{trace['restored_backing_groove']}` "
        f"restore=`{trace['backing_restore_applied']}`"
    )
    if trace.get("backing_last_write"):
        st.sidebar.caption(f"**backing last_write:** `{trace['backing_last_write']}`")
    if trace.get("backing_restore_skipped"):
        st.sidebar.caption(f"**backing restore skipped:** `{trace['backing_restore_skipped']}`")
    if trace.get("backing_overwrite_source"):
        st.sidebar.caption(f"**backing overwrite:** `{trace['backing_overwrite_source']}`")
    st.sidebar.caption(
        f"**backing raw:** scope=`{trace.get('raw_backing_track_scope', '')}` "
        f"loops=`{trace.get('raw_backing_track_loops', '')}` "
        f"quick=`{trace.get('raw_backing_quick_section', '')}` "
        f"meter=`{trace.get('raw_backing_time_signature', '')}` "
        f"ovr=`{trace.get('raw_backing_time_signature_override', '')}` "
        f"pending_loops=`{trace.get('raw_pending_backing_loops', '')}` "
        f"sync=`{trace.get('backing_pending_sync', '')}`"
    )
    if trace.get("backing_filters_source"):
        st.sidebar.caption(f"**backing_filters_source:** `{trace['backing_filters_source']}`")
    if trace.get("cloud_payload_source"):
        st.sidebar.caption(f"**cloud_payload_source:** `{trace['cloud_payload_source']}`")
    if trace.get("force_save_reason"):
        st.sidebar.caption(f"**force_save_reason:** `{trace['force_save_reason']}`")
    st.sidebar.caption(f"**last_save_cloud:** `{trace.get('last_save_cloud', False)}`")
    if trace.get("cloud_save_blocked_reason"):
        st.sidebar.caption(f"**cloud_save_blocked:** `{trace['cloud_save_blocked_reason']}`")
    failure_class = trace.get("backing_sync_failure_class")
    if failure_class:
        st.sidebar.caption(f"**backing_sync_class:** `{failure_class}`")


# --- Karaoke Set: Playback Scope is per performance, never the user's Backing preference -------------------------
# User rule 2026-11-18: a scope change during a Karaoke Set (e.g. Intro only) applies to that performance only; the
# next song and a new set start from Full song, and ending the set puts back the scope the user had in ordinary
# Backing. The Karaoke owner calls these through a guarded getattr: snapshot at start_session, restore at
# stop_session. The per-song reset inside a set is theirs (karaoke_ui sets the pending scope to Full song).
KARAOKE_PRE_SET_SCOPE_KEY = "_karaoke_pre_set_backing_scope"
_SCOPE_FIELDS = ("backing_track_scope", "backing_track_single_section", "backing_track_multi_sections", "backing_quick_section")
_PS_SCOPE_FIELDS = ("scope", "single_section", "multi_sections")


def _scope_owner_id(session: Any) -> str:
    try:
        from backing_context import backing_page_sync_id

        sid = str(backing_page_sync_id(session) or "").strip()
        if sid:
            return sid
    except Exception:
        pass
    return str(session.get("active_catalog_pick_key") or "").strip()


def snapshot_pre_set_scope(session: Any) -> None:
    """Retired (user rule 2026-11-20: End Set returns Full song, the ordinary default, not the pre-set scope).
    Kept as a no-op for one release; clears a snapshot an older build left behind."""
    session.pop(KARAOKE_PRE_SET_SCOPE_KEY, None)


def restore_pre_set_scope(session: Any) -> None:
    """Retired: End Set runs backing_play_session.reset_backing_after_karaoke_set (Full song). Drops a leftover
    snapshot only."""
    session.pop(KARAOKE_PRE_SET_SCOPE_KEY, None)


# --- Karaoke Set: the repeat count is the SET's, the ordinary Loop Count comes back at End Set ---------------------
# User rule 2026-11-19: during a set the repeat count is a set-level setting (karaoke_mode.KARAOKE_SET_LOOPS_KEY:
# 1 at Start, carried to every following song, changed only by an explicit Loop Count change). Ordinary Backing's
# Loop Count is remembered when the set starts and given back when it ends. The Karaoke owner calls these through
# its guarded lifecycle hook (start_session / stop_session).
KARAOKE_PRE_SET_LOOPS_KEY = "_karaoke_pre_set_backing_loops"
#: Set by restore_pre_set_loops: the activation identity Backing had when the set started. The first song change
#: Backing sees after the set is not a new song when it lands back on that identity (End Set gives Now Editing back).
KARAOKE_POST_SET_ADOPT_KEY = "_karaoke_post_set_adopt_identity"


def snapshot_pre_set_loops(session: Any) -> None:
    """Retired (user rule 2026-11-20: End Set gives ordinary defaults, not the pre-set Loop Count). Kept as a
    no-op for one release so a guarded caller never breaks; clears any snapshot an older build left behind."""
    session.pop(KARAOKE_PRE_SET_LOOPS_KEY, None)
    session.pop(KARAOKE_POST_SET_ADOPT_KEY, None)


def restore_pre_set_loops(session: Any) -> None:
    """Retired: End Set runs backing_play_session.reset_backing_after_karaoke_set instead. No-op apart from
    dropping a leftover snapshot."""
    session.pop(KARAOKE_PRE_SET_LOOPS_KEY, None)
    session.pop(KARAOKE_POST_SET_ADOPT_KEY, None)


# Backing widget writes never push an older value back into the browser (2026-12-03): installed as soon as the
# Backing state module loads, i.e. before any Backing writer runs. See backing_widget_write_guard.
try:
    from backing_widget_write_guard import install as _install_backing_widget_write_guard

    _install_backing_widget_write_guard()
except Exception:  # noqa: BLE001
    pass
