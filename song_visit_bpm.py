"""The BPM the musician chose for the active song, for this visit to it (user rule, 2026-11-30).

"Once I manually change a song's BPM, that BPM remains authoritative for the entire current active-song visit":
Practice, notation and Composition melody playback, a new Multitrack project and Backing itself use it; changing the
Practice Key, instrument, level, meter or scope keeps it; choosing another song (or returning to this one later)
starts from the song's own default again. It is temporary session state -- never written to the catalog, a Custom
or Composition document, ``bpm_by_source`` or a saved Multitrack project.

One value, tagged with the active song's identity and activation epoch (active_song_transition): a different song or
epoch is a different visit, so the value simply stops applying -- no reset path has to remember to clear it. Only an
explicit tempo edit writes it; a generated jam / Song-Based Improv / Mission backing keeps its tempo in its own Backing
play session and never becomes the song's.

The record is the ONLY evidence of a choice (owner, 2026-12-17). While Backing plays the active song
(``song_visit_governs_backing``) its tempo is this record, else the song's own default. The slider, the saved Backing
record, the play session, its lock and a rendered take are views of it: a value found in one of them is never an edit.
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


def _song(session: Mapping[str, Any]) -> str:
    """The active song this visit belongs to, as stamped once per run ("" before the first stamp)."""
    try:
        from active_song_transition import ACTIVE_SONG_ACTIVATION_ID_KEY

        return str(session.get(ACTIVE_SONG_ACTIVATION_ID_KEY) or "").strip()
    except Exception:
        return ""


def visit_is_known(session: Mapping[str, Any]) -> bool:
    return bool(_song(session))


def _song_to_match(session: Mapping[str, Any]) -> str:
    """The visit's song; before the very first stamp (a first session that starts on Creative), the song that stamp
    will name, so an edit made there still counts once it is stamped."""
    song = _song(session)
    if song:
        return song
    try:
        from songs.music_source import resolve_active_song_identity

        return str(resolve_active_song_identity(session) or "").strip()  # type: ignore[arg-type]
    except Exception:
        return ""


def visit_record(session: Mapping[str, Any], field: str, value: Any) -> dict[str, Any]:
    """A choice for this visit: both the song and the epoch, since another tab or device can reach the same epoch."""
    return {"song": _song_to_match(session), "epoch": _epoch(session), field: value}


def visit_value(session: Mapping[str, Any], key: str, field: str) -> Any:
    """The choice saved under ``key`` when it was made in this visit to this song, else None."""
    rec = session.get(key)
    if not isinstance(rec, Mapping):
        return None
    song = str(rec.get("song") or "")
    if song != _song_to_match(session) and (song or visit_is_known(session)):
        return None
    try:
        return rec.get(field) if int(rec.get("epoch", -1)) == _epoch(session) else None
    except (TypeError, ValueError):
        return None


def active_song_is_editable(session: Any) -> bool:
    """An active song exists for an editor outside Backing (Coaching, the sidebar) to change."""
    try:
        from active_song_state import canonical_active_song_context

        return bool((canonical_active_song_context(session) or {}).get("pick_key"))
    except Exception:
        return False


def song_visit_governs_backing(session: Mapping[str, Any]) -> bool:
    """Backing's tempo and Feel are the active song's: the visit's choice, else the song's default. False for a jam,
    SBI or Mission, during a Karaoke Set (the set owns each entry's values) and before the song was first stamped."""
    return visit_is_known(session) and backing_plays_the_active_song(session)


def backing_plays_the_active_song(session: Mapping[str, Any]) -> bool:
    """True when Backing's source is the active song itself (Catalog / Custom / Composition), not a generated jam,
    a Song-Based Improv backing or a Mission's, nor the entry a Karaoke Set is singing."""
    try:
        from backing_play_session import _identity_family, _karaoke_voice_set_active, resolve_backing_source_identity

        if _karaoke_voice_set_active(session):  # type: ignore[arg-type]
            return False
        fam = _identity_family(resolve_backing_source_identity(session))  # type: ignore[arg-type]
    except Exception:
        return False
    return fam in {"song", "custom"}


def note_song_visit_bpm(session: Any, bpm: Any, *, active_song_edit: bool = False) -> bool:
    """Record an explicit tempo choice for the active song's visit: the one writer of the song's tempo, called only from
    a musician's edit. Returns True when recorded.

    ``active_song_edit``: the edit was made on the song itself (Coaching, the sidebar) and not on Backing, so it counts
    while Backing holds a jam or Mission, whose own tempo it must not touch."""
    try:
        val = int(bpm or 0)
    except (TypeError, ValueError):
        return False
    if val <= 0 or not (active_song_is_editable(session) if active_song_edit else backing_plays_the_active_song(session)):
        return False
    session[SONG_VISIT_BPM_KEY] = visit_record(session, "bpm", val)
    return True


def song_visit_bpm(session: Mapping[str, Any]) -> int:
    """The tempo chosen for this visit to the active song, or 0 when none was chosen (or it was another visit)."""
    try:
        return max(0, int(visit_value(session, SONG_VISIT_BPM_KEY, "bpm") or 0))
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
    """The active song's own tempo, read only from the song: the visit's chosen BPM, else the default its source names
    (``song_default``, the catalog record, the Composition or the Custom song). Never Backing's shared transport keys, and
    never the old per-source store, which nothing has written for months. 0 when nothing is known."""
    v = song_visit_bpm(session)
    if v > 0:
        return v
    try:
        base = int(song_default or 0)
    except (TypeError, ValueError):
        base = 0
    pick = active_song_pick(session)
    if base <= 0 and pick:
        try:
            from songs.music_source import catalog_transport_bpm_for_pick

            base = int(catalog_transport_bpm_for_pick(session, pick) or 0) or _catalog_card_bpm(pick)  # type: ignore[arg-type]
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
        try:
            base = int((active_custom_song(session, pick) or {}).get("bpm") or 0)
        except (TypeError, ValueError):
            base = 0
    return max(0, base)


def _catalog_card_bpm(pick: str) -> int:
    """The tempo the song card shows for a catalog song whose record names none (so an old saved tempo never fills in)."""
    if pick.startswith(("custom::", "composition::", "creative::")):
        return 0
    from song_catalog.catalog import load_song_catalog, record_for_pick_key
    from songs.playback_defaults import canonical_active_song_bpm

    record = record_for_pick_key(load_song_catalog()[3], pick)
    return int(canonical_active_song_bpm(record) or 0) if record else 0


def active_song_pick(session: Mapping[str, Any]) -> str:
    """The active song's pick key. A Custom or Composition pick is the song made active, whatever its page has open."""
    active = str(session.get("active_catalog_pick_key") or "").strip()
    if active.startswith(("custom::", "composition::")):
        return active
    try:
        from songs.practice_key_state import resolve_practice_source_pick

        pick = str(resolve_practice_source_pick(session) or "").strip()  # type: ignore[arg-type]
    except Exception:
        return active
    return active if pick.startswith("creative::") else pick


def active_custom_song(session: Mapping[str, Any], pick: str) -> dict[str, Any]:
    """The saved content of the ACTIVE Custom song, not of whatever the Custom page has loaded for editing."""
    try:
        from songs.music_source import custom_progression_for_pick_key

        return dict(custom_progression_for_pick_key(session, pick) or {})  # type: ignore[arg-type]
    except Exception:
        return {}


def practice_tempo(session: Mapping[str, Any], default: int) -> int:
    """Practice-page tempo for the active song: the visit's chosen BPM, else Backing's live tempo while Backing plays
    this song, else the song's own default. A jam / Mission tempo on Backing never becomes the song's: while one
    holds Backing's transport, ``default`` (often read from those shared keys) is replaced by the song's own tempo."""
    v = song_visit_bpm(session)
    if v > 0:
        return v
    if song_visit_governs_backing(session):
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
    "active_custom_song",
    "active_song_own_bpm",
    "backing_tempo_is_a_workflows",
    "backing_plays_the_active_song",
    "note_song_visit_bpm",
    "practice_tempo",
    "song_visit_bpm",
    "song_visit_governs_backing",
]
