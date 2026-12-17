"""One temporary groove per active-song activation; shared by Backing and Coaching.

Uses the existing activation epoch. Never writes song metadata or per-song defaults.
Workflow Backing sessions (Mission/Jam/SBI) retain their separate arrangements.
"""
from typing import Mapping
from active_song_transition import active_song_activation_epoch, ACTIVE_SONG_ACTIVATION_ID_KEY

KEY = "_song_visit_groove"

def enabled(session):
    return bool(session.get(ACTIVE_SONG_ACTIVATION_ID_KEY))

def visit_groove(session):
    rec = session.get(KEY)
    if isinstance(rec, Mapping) and rec.get("epoch") == active_song_activation_epoch(session):
        return str(rec.get("groove") or "")
    return ""

def note_groove(session, value, *, active_song_edit=False):
    from songs.playback_defaults import GROOVE_STYLE_CHOICES
    from song_visit_bpm import backing_plays_the_active_song
    if not enabled(session) or value not in GROOVE_STYLE_CHOICES:
        return False
    if not active_song_edit and not backing_plays_the_active_song(session):
        return False
    session[KEY] = {"epoch": active_song_activation_epoch(session), "groove": value}
    return True

def original_groove(session):
    from backing_context import _canonical_active_song_groove, _composition_style_groove_for_pick, source_owned_default_groove
    from songs.practice_key_state import resolve_practice_source_pick
    pick = str(resolve_practice_source_pick(session) or "")
    if pick.startswith("composition::"):
        style, groove = _composition_style_groove_for_pick(session, pick)
        return source_owned_default_groove(groove=style, style=groove)
    if pick.startswith("custom::"):
        song = session.get("cpl_active_progression") or {}
        return source_owned_default_groove(groove=song.get("backing_groove_style") or song.get("groove") or "", style=song.get("style") or "")
    return _canonical_active_song_groove(session)

def active_groove(session):
    return visit_groove(session) or original_groove(session)

def backing_groove(session):
    from song_visit_bpm import backing_plays_the_active_song
    return active_groove(session) if enabled(session) and backing_plays_the_active_song(session) else ""

def project_filters(session, filters):
    value = backing_groove(session)
    return {**filters, "backing_groove_style": value} if value else filters
