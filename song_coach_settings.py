"""Coaching is a view/editor of the existing source-owned Backing settings."""
from __future__ import annotations

from typing import Any


def current_groove(session: Any, ctx: Any) -> str:
    from song_visit_groove import enabled, active_groove
    if enabled(session):
        return active_groove(session)
    from backing_track_state import own_settings_record
    from song_coach_player import song_style
    record = own_settings_record(session)
    if record:
        return str(record.get("backing_groove_style") or "Auto")
    # The legacy full-app scope handoff can persist the same canonical settings
    # without source_owner. Accept only a proven edit for the current owner,
    # with agreement between the shared record and its projected control.
    from backing_track_state import backing_state_owner, BACKING_USER_EDIT_OWNER_KEY, BACKING_STATE_KEY, BACKING_STATE_OWNER_FIELD
    owner = backing_state_owner(session)
    raw = session.get(BACKING_STATE_KEY)
    receipt = session.get("_song_coach_groove_edit_context")
    context_match = receipt == (str(ctx.identity), str(ctx.fingerprint)) if ctx is not None else False
    if owner and (session.get(BACKING_USER_EDIT_OWNER_KEY) == owner or context_match) and isinstance(raw, dict):
        value = raw.get("backing_groove_style")
        if raw.get(BACKING_STATE_OWNER_FIELD) in (None, "", owner) and value and session.get("backing_groove_style") == value:
            return str(value)
    return song_style(session, ctx)


def effective_groove(session: Any, ctx: Any) -> str:
    value = current_groove(session, ctx)
    if value == "Auto":
        from song_coach_player import song_style
        return song_style(session, ctx)
    return value


def change_groove(session: Any, value: str, ctx: Any = None) -> None:
    from backing_track_state import (
        backing_state_owner, backing_settings_rev, BACKING_SETTINGS_REV_KEY,
        note_backing_edit_fields, own_settings_record, write_canonical_backing_state,
        mark_backing_user_edit, BACKING_USER_EDIT_OWNER_KEY,
    )
    from songs.playback_defaults import GROOVE_STYLE_CHOICES
    if value not in GROOVE_STYLE_CHOICES:
        raise ValueError("Choose one of the application's available backing grooves.")
    from song_visit_groove import enabled, note_groove
    from song_visit_bpm import backing_plays_the_active_song
    if enabled(session):
        note_groove(session, value, active_song_edit=True)
        if not backing_plays_the_active_song(session):
            return  # A separate Mission/Jam arrangement is not the active song.
    owner = backing_state_owner(session)
    if not owner:
        raise ValueError("The active song's backing owner is not settled yet.")
    record = own_settings_record(session)
    if record is None and ctx is None:
        raise ValueError("The active song's playback settings are not available yet.")
    filters = dict(record or {"backing_track_bpm": ctx.bpm or 100, "backing_time_signature": ctx.meter})
    filters["backing_groove_style"] = value
    note_backing_edit_fields(session, "backing_groove_style")
    # The Backing widget's drawn-for marker may belong to a different page/source.
    # Mark the current owner explicitly, then count this real callback as a new edit.
    mark_backing_user_edit(session, genuine=False)
    session[BACKING_SETTINGS_REV_KEY] = backing_settings_rev(session) + 1
    session[BACKING_USER_EDIT_OWNER_KEY] = owner
    write_canonical_backing_state(session, filters, reason="backing_edit", owner=owner, local_edit=True)
    from backing_play_session import capture_backing_play_session_overrides
    if backing_plays_the_active_song(session):
        capture_backing_play_session_overrides(session, groove=value, skip_bpm=True)
    from backing_track_state import project_own_settings_onto_controls
    project_own_settings_onto_controls(session, fields=("groove",))
    if ctx is not None:
        # Evidence of a real edit, not a second copy of the playback setting.
        # The legacy handoff clears its edit-owner marker as well as source_owner.
        session["_song_coach_groove_edit_context"] = (str(ctx.identity), str(ctx.fingerprint))


def current_tempo(session, default=100):
    from song_visit_bpm import practice_tempo, active_song_own_bpm
    from songs.bpm_state import normalize_backing_bpm
    return normalize_backing_bpm(practice_tempo(session, active_song_own_bpm(session, default) or default))


def change_tempo(session, value, ctx=None):
    from backing_track_state import (backing_state_owner, own_settings_record, note_backing_edit_fields,
        mark_backing_user_edit, write_canonical_backing_state, project_own_settings_onto_controls)
    from backing_play_session import capture_backing_play_session_overrides
    from song_visit_bpm import backing_plays_the_active_song
    bpm = int(value)
    from songs.bpm_state import BACKING_BPM_MIN, BACKING_BPM_MAX
    if not BACKING_BPM_MIN <= bpm <= BACKING_BPM_MAX:
        raise ValueError(f"Choose a tempo between {BACKING_BPM_MIN} and {BACKING_BPM_MAX}.")
    from song_visit_bpm import note_song_visit_bpm
    active_backing = backing_plays_the_active_song(session)
    if not note_song_visit_bpm(session, bpm, active_song_edit=not active_backing):
        raise ValueError("Choose an active song before changing its practice tempo.")
    if not active_backing:
        return  # Preserve a Mission/Jam's separate Backing-session tempo.

    owner = backing_state_owner(session)
    filters = dict(own_settings_record(session) or {"backing_time_signature":getattr(ctx, "meter", None) or session.get("backing_time_signature", "4/4"),
        "backing_groove_style":current_groove(session,ctx)})
    filters["backing_track_bpm"] = bpm
    note_backing_edit_fields(session, "backing_track_bpm")
    mark_backing_user_edit(session)
    write_canonical_backing_state(session, filters, reason="backing_edit", owner=owner, local_edit=True)
    capture_backing_play_session_overrides(session, bpm=bpm)
    from songs.playback_defaults import resolve_active_bpm_sync_id
    project_own_settings_onto_controls(session, sync_id=resolve_active_bpm_sync_id(session), fields=("bpm",))


def tempo_changed(session, key, ctx):
    try:
        change_tempo(session, session[key], ctx)
    except ValueError as exc:
        session["_song_coach_tempo_error"] = str(exc)


def canonical_level_changed(session, key):
    from practice_setup_globals import set_active_level
    from active_song_state import mark_active_song_local_edit
    from music_phase1_write_journal import note_phase1_user_widget_event
    note_phase1_user_widget_event(session, field="level", value=str(session[key]), source="song_coach_on_change")
    mark_active_song_local_edit(session)
    set_active_level(session, session[key], source="song_coach_on_change")
    from active_song_state import flush_global_control_edits
    flush_global_control_edits(session, reason="level_change")
