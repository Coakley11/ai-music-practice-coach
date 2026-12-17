"""The Feel (groove) the musician chose for the active song, for this visit to it: the twin of ``song_visit_bpm``.

Same record, same lifetime: written only by a real Feel edit, valid for the same song and activation epoch, never saved
into the catalog, a Custom song or a Composition. Without one, the song's own default applies. A jam / Song-Based Improv /
Mission backing and a Karaoke Set keep their own arrangement.
"""
from __future__ import annotations

from typing import Any, Mapping

from song_visit_bpm import (
    active_custom_song,
    active_song_is_editable,
    active_song_own_bpm,
    active_song_pick,
    backing_plays_the_active_song,
    song_visit_governs_backing,
    visit_is_known,
    visit_record,
    visit_value,
)

KEY = "_song_visit_groove"


def enabled(session: Mapping[str, Any]) -> bool:
    return visit_is_known(session)


def visit_groove(session: Mapping[str, Any]) -> str:
    """The Feel chosen for this visit, or "" when none was."""
    return str(visit_value(session, KEY, "groove") or "")


def note_groove(session: Any, value: Any, *, active_song_edit: bool = False) -> bool:
    """Record an explicit Feel choice (see ``note_song_visit_bpm``). Returns True when recorded."""
    from songs.playback_defaults import GROOVE_STYLE_CHOICES

    if value not in GROOVE_STYLE_CHOICES:
        return False
    if not (active_song_is_editable(session) if active_song_edit else backing_plays_the_active_song(session)):
        return False
    session[KEY] = visit_record(session, "groove", value)
    return True


def original_groove(session: Mapping[str, Any]) -> str:
    """The active song's own default Feel, from the song only. "" when the song cannot be read."""
    from backing_context import (
        _canonical_active_song_groove,
        _composition_style_groove_for_pick,
        source_owned_default_groove,
    )

    pick = active_song_pick(session)
    # Both editors save a Style and a Groove. The saved Groove is the song's Feel; "Auto" leaves it to the Style.
    if pick.startswith("composition::"):
        style, groove = _composition_style_groove_for_pick(session, pick)  # type: ignore[arg-type]
        return source_owned_default_groove(groove=groove, style=style) if style or groove else ""
    if pick.startswith("custom::"):
        song = active_custom_song(session, pick)
        if not song:
            return ""
        from custom_progression_lab import cpl_default_groove_for_active

        return source_owned_default_groove(groove=cpl_default_groove_for_active(song), title=song.get("name"))
    return _canonical_active_song_groove(session) if pick else ""  # type: ignore[arg-type]


def active_groove(session: Mapping[str, Any]) -> str:
    return visit_groove(session) or original_groove(session)


def backing_groove(session: Mapping[str, Any]) -> str:
    """Backing's Feel while it plays the active song, else "" (Backing's source keeps its own)."""
    return active_groove(session) if song_visit_governs_backing(session) else ""


def project_filters(session: Mapping[str, Any], filters: dict[str, Any]) -> dict[str, Any]:
    """Backing's settings as the visit has them: a saved or restored tempo / Feel is a copy, never the authority."""
    if not song_visit_governs_backing(session):
        return filters
    out = dict(filters)
    groove = active_groove(session)
    if groove:
        out["backing_groove_style"] = groove
    bpm = active_song_own_bpm(session)
    if bpm > 0:
        out["backing_track_bpm"] = bpm
    return out
