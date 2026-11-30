"""The BPM the musician chose for the active song, for this visit to it (user rule, 2026-11-30).

"Once I manually change a song's BPM, that BPM remains authoritative for the entire current active-song visit":
Practice, notation and Composition melody playback, a new Multitrack project and Backing itself use it; changing the
Practice Key, instrument, level, meter or scope keeps it; choosing another song (or returning to this one later)
starts from the song's own default again. It is temporary session state -- never written to the catalog, a Custom
or Composition document, ``bpm_by_source`` or a saved Multitrack project.

One value, tagged with the active-song activation epoch (active_song_transition): a different epoch is a different
visit, so the value simply stops applying -- no reset path has to remember to clear it. Only an explicit tempo edit
made while Backing plays the active song itself writes it; a generated jam / Song-Based Improv / Mission backing
keeps its tempo in its own Backing play session and never becomes the song's.
"""
from __future__ import annotations

from typing import Any, Mapping

SONG_VISIT_BPM_KEY = "_song_visit_bpm"


def _epoch(session: Mapping[str, Any]) -> int:
    try:
        from active_song_transition import active_song_activation_epoch

        return int(active_song_activation_epoch(session) or 0)
    except Exception:
        return 0


def backing_plays_the_active_song(session: Mapping[str, Any]) -> bool:
    """True when Backing's source is the active song itself (Catalog / Custom / Composition), not a generated jam,
    a Song-Based Improv backing or a Mission's."""
    try:
        from backing_play_session import _identity_family, resolve_backing_source_identity

        fam = _identity_family(resolve_backing_source_identity(session))  # type: ignore[arg-type]
    except Exception:
        return False
    return fam in {"song", "custom"}


def note_song_visit_bpm(session: Any, bpm: Any) -> bool:
    """Record an explicit tempo choice for the active song's visit. Returns True when recorded."""
    try:
        val = int(bpm or 0)
    except (TypeError, ValueError):
        return False
    if val <= 0 or not backing_plays_the_active_song(session):
        return False
    session[SONG_VISIT_BPM_KEY] = {"epoch": _epoch(session), "bpm": val}
    return True


def song_visit_bpm(session: Mapping[str, Any]) -> int:
    """The tempo chosen for this visit to the active song, or 0 when none was chosen (or it was another visit)."""
    rec = session.get(SONG_VISIT_BPM_KEY)
    if not isinstance(rec, Mapping):
        return 0
    try:
        if int(rec.get("epoch", -1)) != _epoch(session):
            return 0
        return max(0, int(rec.get("bpm") or 0))
    except (TypeError, ValueError):
        return 0


def practice_tempo(session: Mapping[str, Any], default: int) -> int:
    """Practice-page tempo for the active song: the visit's chosen BPM, else Backing's live tempo while Backing plays
    this song, else the song's own default. A jam / Mission tempo on Backing never becomes the song's."""
    v = song_visit_bpm(session)
    if v > 0:
        return v
    if backing_plays_the_active_song(session):
        try:
            live = int(session.get("backing_track_bpm") or 0)
        except (TypeError, ValueError):
            live = 0
        if live > 0:
            return live
    return int(default or 0)


__all__ = [
    "SONG_VISIT_BPM_KEY",
    "backing_plays_the_active_song",
    "note_song_visit_bpm",
    "practice_tempo",
    "song_visit_bpm",
]
