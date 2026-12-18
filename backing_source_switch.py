"""A Backing source switch ends the previous source's playback (user, 2026-12-05).

User report (Cloud, Dev a451edec): after a Rock D-major Jam Session Generator jam, "Return to Custom Song" showed the
Custom card (Two Five One practice, Jazz swing, F minor) but the Lead Sheet showed the jam's sections, the audio was
the jam's, the card said "Playback stopped" beside active controls, and Play did not start the Custom song.

Cause: the transport ("playing") and everything that keeps a take mounted were only reset when the Songs-level source
or pick changed (``songs.music_source.note_active_source_change``). A jam -> Custom return does not change those (the
Custom song stays Now Editing underneath the jam), so the jam's playback session survived the switch: its take stayed
mounted (``_backing_preserve_generated_wav``), its Lead Sheet with it, and the card's single button showed "Stop".

Rule: a playback session belongs to the Backing owner whose card started it (the card's Play stamps the owner). When
the Backing owner changes - Catalog, Custom, Style Jam and Jam Session Generator alike - that session ends exactly as
the card's Stop ends it: nothing of the previous source can start, stay mounted or be installed (a stop starts a new
transport generation, and a take is only installed for the generation that requested it). Karaoke sets are excluded:
a set moves between entries on purpose and owns its own transport.
"""
from __future__ import annotations

import time
from typing import Any

TRANSPORT_OWNER_KEY = "_backing_transport_owner"
LAST_DRAWN_OWNER_KEY = "_backing_switch_last_owner"
SWITCH_LOG_KEY = "_backing_source_switch_log"
_LOG_LIMIT = 12

# What the card's Stop clears (streamlit_music_practice_app: the Backing Stop handler), plus the one-shot edit and
# rebuild markers a previous source's control or Play left behind.
_CLEARED_KEYS = (
    "_backing_play_request",
    "_backing_take_awaiting_mount",  # a Play's take waiting for its player (cached-take fix 2026-12-07)
    "_backing_preserve_generated_wav",
    "_backing_wav_building_signature",
    "_backing_rebuild_while_playing",
    "_kc_settings_applied_this_play",
    "_kc_settings_applied_at",
    "_backing_feel_control_edit",
    "_backing_scope_control_edit",
    "_backing_scope_switch_edit",
    "_backing_bpm_changed_this_run",
    "_ls_rendered_take",
    "_ls_autoplay_rendered",
    "_ls_countdown_rendered",
    "_ls_handoff_rendered",
)


def _owner(session: Any) -> str:
    try:
        from backing_track_state import backing_state_owner

        return str(backing_state_owner(session) or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def custom_song_id(owner: Any) -> str:
    """The saved Custom song an owner names: ``custom:custom::<song id>`` -> ``<song id>``; "" when the owner names
    no particular song (a Custom visit before its song is known)."""
    text = str(owner or "").strip()
    if not text.startswith("custom:"):
        return ""
    rest = text.split(":", 1)[1]
    if "::" not in rest:
        return ""
    song = rest.split("::", 1)[1].split("::", 1)[0].strip()
    return "" if song.lower() in ("", "custom") else song


def same_backing_owner(a: Any, b: Any) -> bool:
    """One owner. Two Custom owners are the same song unless both name a song and the songs differ (an owner string
    without a song id is the same visit flickering, never another song). Every saved Custom song used to compare
    equal here - ``custom:custom::A`` and ``custom:custom::B`` both reduced to ``custom`` (2026-12-06 review)."""
    x, y = str(a or "").strip(), str(b or "").strip()
    if x == y:
        return True
    if x.startswith("custom:") and y.startswith("custom:"):
        sx, sy = custom_song_id(x), custom_song_id(y)
        return not (sx and sy) or sx == sy
    return False


def stamp_transport_owner(session: Any) -> None:
    """The card's Play: this playback session belongs to the Backing owner on screen."""
    owner = _owner(session)
    if owner:
        session[TRANSPORT_OWNER_KEY] = owner
    else:
        session.pop(TRANSPORT_OWNER_KEY, None)


def _karaoke_set_active(session: Any) -> bool:
    try:
        import karaoke_mode as km

        return bool(km.is_karaoke_session_active(session))
    except Exception:  # noqa: BLE001
        return False


def end_previous_source_playback(session: Any, *, where: str = "") -> bool:
    """Call on the Backing page before the card and the controls are drawn. True when a previous source's playback
    was ended (the caller draws this run as stopped)."""
    owner = _owner(session)
    if not owner or _karaoke_set_active(session):
        return False
    last_drawn = str(session.get(LAST_DRAWN_OWNER_KEY) or "").strip()
    session[LAST_DRAWN_OWNER_KEY] = owner
    try:
        from backing_transport_intent import stop_playback, transport_intent, transport_session_active
    except Exception:  # noqa: BLE001
        return False
    started_for = str(session.get(TRANSPORT_OWNER_KEY) or "").strip()
    # The session's own owner when the card stamped one; else (a session from before the stamp existed) the owner
    # the page last drew.
    belongs_to = started_for or last_drawn
    if not belongs_to or same_backing_owner(belongs_to, owner):
        return False
    switched = not same_backing_owner(last_drawn, owner) if last_drawn else True
    intent_before = transport_intent(session)
    active = transport_session_active(session)
    mounted = bool(session.get("_backing_preserve_generated_wav") or session.get("_backing_play_request"))
    if not (active or mounted or switched):
        return False
    if active:
        stop_playback(session, reason="backing_source_changed")
    for key in _CLEARED_KEYS:
        session.pop(key, None)
    session["_backing_autoplay"] = False
    session["backing_transport_status"] = "stopped"
    session["_backing_transport_user_stopped"] = True
    session.pop(TRANSPORT_OWNER_KEY, None)
    log = session.get(SWITCH_LOG_KEY)
    log = list(log) if isinstance(log, list) else []
    log.append({"t": round(time.time(), 3), "from": belongs_to, "to": owner, "intent": intent_before, "where": where})
    session[SWITCH_LOG_KEY] = log[-_LOG_LIMIT:]
    return bool(active or mounted)


def backing_feel_widget_key(session: Any) -> str:
    """The Feel control's widget key: one per Backing owner (as the tempo slider's ``backing_track_bpm::<owner>::``).

    The control used to be ONE widget for every source. A browser that still held the previous source's Feel (the
    expander's control was not re-sent a value the server already held - same-value writes are skipped, see
    backing_widget_write_guard) sent it back as a change on the next interaction, and it was saved as the new
    song's Feel (2026-12-05: a jam's "Rock groove" saved onto the Custom song, and Play rendered Rock over its chords).
    A widget per owner cannot report another source's value: the old widget is not drawn, so it has no callback.
    """
    owner = _owner(session) or "none"
    safe = owner.replace(":", "_").replace("/", "_").replace(" ", "_")
    if owner.startswith("custom:"):  # one widget per saved Custom song, not one for every Custom song
        song = custom_song_id(owner) or "visit"
        safe = "custom_" + song.replace(":", "_").replace("/", "_").replace(" ", "_")
    return f"backing_groove_style::{safe}"


__all__ = (
    "LAST_DRAWN_OWNER_KEY",
    "SWITCH_LOG_KEY",
    "TRANSPORT_OWNER_KEY",
    "backing_feel_widget_key",
    "custom_song_id",
    "end_previous_source_playback",
    "same_backing_owner",
    "stamp_transport_owner",
)
