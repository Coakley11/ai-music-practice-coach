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


def note_song_visit_bpm(session: Any, bpm: Any, *, active_song_edit: bool = False) -> bool:
    """Record an explicit tempo choice for the active song's visit. Returns True when recorded."""
    try:
        val = int(bpm or 0)
    except (TypeError, ValueError):
        return False
    if val <= 0:
        return False
    if active_song_edit:
        # An active-song editor (such as Coaching) can change the song's visit
        # tempo while Backing holds a separate Mission/Jam session. It must not
        # rewrite that workflow's transport. Existing Backing callers keep the
        # stricter source check below.
        from active_song_state import canonical_active_song_context
        active = canonical_active_song_context(session)
        if not active or not active.get("pick_key"):
            return False
    elif not backing_plays_the_active_song(session):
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


#: Backing sources that are a temporary / workflow session, never the active song (a jam, Song-Based Improv, a Mission).
WORKFLOW_BACKING_SOURCES = frozenset({"entry_jam", "song_improv", "mission"})


def backing_tempo_is_a_workflows(session: Mapping[str, Any]) -> bool:
    """True while Backing's context is a jam / SBI / Mission: the shared transport keys (``backing_track_bpm``,
    ``bpm``, ``backing_groove_style``) then hold THAT session's tempo and feel, never the active song's (browser QA
    2026-11-30: a Style Jam's 82 BPM opened Blue Bossa's Backing, a Generator jam's 112 showed on Practice)."""
    try:
        from backing_context import get_backing_context

        ctx = get_backing_context(session)  # type: ignore[arg-type]
    except Exception:
        return False
    return ctx is not None and str(getattr(ctx, "source", "") or "").strip() in WORKFLOW_BACKING_SOURCES


def active_song_own_bpm(session: Mapping[str, Any], song_default: int = 0) -> int:
    """The active song's own tempo, read only from the song: the visit's chosen BPM, else its saved per-source BPM,
    else ``song_default`` (else its catalog BPM). Never Backing's shared transport keys. 0 when nothing is known."""
    v = song_visit_bpm(session)
    if v > 0:
        return v
    try:
        base = int(song_default or 0)
    except (TypeError, ValueError):
        base = 0
    pick = ""
    try:
        from songs.practice_key_state import resolve_practice_source_pick

        pick = str(resolve_practice_source_pick(session) or "").strip()  # type: ignore[arg-type]
    except Exception:
        pick = str(session.get("active_catalog_pick_key") or "").strip()
    if pick.startswith("creative::"):
        pick = str(session.get("active_catalog_pick_key") or "").strip()
    if base <= 0 and pick:
        try:
            from songs.music_source import catalog_transport_bpm_for_pick

            base = int(catalog_transport_bpm_for_pick(session, pick) or 0)  # type: ignore[arg-type]
        except Exception:
            base = 0
    if pick.startswith("composition::"):
        # A Composition song's own tempo is its document's (browser QA 2026-11-30: it was unknown here, so Practice fell
        # back to 100 and the Practice Melody handoff to the jam's 82).
        try:
            from backing_context import _composition_bpm_for_pick

            comp = int(_composition_bpm_for_pick(session, pick) or 0)  # type: ignore[arg-type]
        except Exception:
            comp = 0
        if comp > 0:
            base = comp
    if base <= 0 and pick.startswith("custom::"):
        cpl = session.get("cpl_active_progression")
        try:
            base = int((cpl or {}).get("bpm") or 0) if isinstance(cpl, Mapping) else 0
        except (TypeError, ValueError):
            base = 0
    if pick and not pick.startswith("creative::"):
        try:
            from songs.practice_key_state import get_source_bpm

            saved = int(get_source_bpm(session, pick, default=0) or 0)  # type: ignore[arg-type]
            if saved > 0:
                return saved
        except Exception:
            pass
    return max(0, base)


def practice_tempo(session: Mapping[str, Any], default: int) -> int:
    """Practice-page tempo for the active song: the visit's chosen BPM, else Backing's live tempo while Backing plays
    this song, else the song's own default. A jam / Mission tempo on Backing never becomes the song's: while one
    holds Backing's transport, ``default`` (often read from those shared keys) is replaced by the song's own tempo."""
    v = song_visit_bpm(session)
    if v > 0:
        return v
    # Between song activation and the next Backing render, its transport may
    # still hold the PREVIOUS visit's tempo. A song-family identity alone is
    # not proof those live keys belong to this activation.
    backing_epoch = session.get("_backing_settings_activation_epoch")
    if backing_epoch is not None:
        try:
            stale = int(backing_epoch) != _epoch(session)
        except (TypeError, ValueError):
            stale = True
        if stale:
            return active_song_own_bpm(session) or int(default or 0)
    if backing_plays_the_active_song(session):
        try:
            live = int(session.get("backing_track_bpm") or 0)
        except (TypeError, ValueError):
            live = 0
        if live > 0:
            return live
    if backing_tempo_is_a_workflows(session):
        own = active_song_own_bpm(session)
        if own > 0:
            return own
    return int(default or 0)


__all__ = [
    "SONG_VISIT_BPM_KEY",
    "WORKFLOW_BACKING_SOURCES",
    "active_song_own_bpm",
    "backing_tempo_is_a_workflows",
    "backing_plays_the_active_song",
    "note_song_visit_bpm",
    "practice_tempo",
    "song_visit_bpm",
]
