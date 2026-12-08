"""An exact bar range inside one Backing section, owned by the AMI "Practice with Backing" hand-off (phase 2, Stage C2).

Backing's own scope is whole sections. AMI can hand over "bars 8-9 of Head" (a ii-V-I); this module holds that range and decides,
on every Backing render, whether it still applies:

* only for the song it was handed over for (the song identity must match);
* only while Backing's selected scope is still exactly that one section - the moment the musician edits the scope themselves, the
  range stops applying (whole-section behaviour returns, untouched);
* whole measures only (Backing builds its arrangement a bar at a time); partial-bar loops are not attempted.

When it applies, the per-bar events are filtered to the range and the range is folded into the section-selection element of the
WAV signature (no extra tuple field, so position-based consumers such as Key Cycling's arrangement fingerprint are unaffected and a
range always produces its own take). Nothing here writes song, key, tempo or scope state.
"""

from __future__ import annotations

from typing import Any, Mapping, MutableMapping, Sequence

RANGE_KEY = "_backing_ami_bar_range"


def _clean(v: object) -> str:
    return str(v or "").strip()


def begin(session: MutableMapping[str, Any], *, song_identity: str, section: str, first_bar: int, last_bar: int, exercise_id: str = "") -> None:
    first, last = int(first_bar), int(last_bar)
    if not _clean(section) or first < 1 or last < first:
        session.pop(RANGE_KEY, None)
        return
    session[RANGE_KEY] = {"song_identity": _clean(song_identity), "section": _clean(section), "first_bar": first, "last_bar": last,
                          "exercise_id": _clean(exercise_id)}


def clear(session: MutableMapping[str, Any]) -> None:
    session.pop(RANGE_KEY, None)


def active(session: Mapping[str, Any], *, song_identity: str, selected_section_names: Sequence[str]) -> dict[str, Any] | None:
    """The range, if it still applies to what Backing is about to play; otherwise None (and a stale range is dropped)."""
    rng = session.get(RANGE_KEY)
    if not isinstance(rng, dict):
        return None
    if rng.get("song_identity") != _clean(song_identity):
        if isinstance(session, MutableMapping):
            session.pop(RANGE_KEY, None)
        return None
    names = [_clean(n) for n in (selected_section_names or []) if _clean(n)]
    if names != [rng.get("section")]:
        return None          # the musician changed the scope: whole-section behaviour, range ignored (kept for a return to it)
    return rng


def slice_events(events: Sequence[Mapping[str, Any]], rng: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The per-bar events of the range (``bar_in_section`` is 0-based in Backing's events; the range is 1-based)."""
    first, last, section = int(rng["first_bar"]), int(rng["last_bar"]), rng["section"]
    out = [ev for ev in events or () if isinstance(ev, Mapping) and _clean(ev.get("section")) == section
           and first <= int(ev.get("bar_in_section") or 0) + 1 <= last]
    return out


def scope_signature(selected_section_names: Sequence[str], rng: Mapping[str, Any] | None) -> tuple:
    """The section-selection element of the WAV signature: unchanged without a range; with one, the range is part of it."""
    base = tuple(selected_section_names or ())
    if not rng:
        return base
    return base + (("bars", int(rng["first_bar"]), int(rng["last_bar"])),)


def label(rng: Mapping[str, Any] | None) -> str:
    if not rng:
        return ""
    f, l = int(rng["first_bar"]), int(rng["last_bar"])
    return f"bar{'s' if l > f else ''} {f}{'–' + str(l) if l > f else ''} of {rng['section']}"


def loop_summary(session: Mapping[str, Any], summary: str, *, scope: str, selected_section_names: Sequence[str], loops: int) -> str:
    """Backing's "Looping: Head ×4" badge, naming the bars when an AMI passage is what actually plays ("Looping: bars 8–9 of
    Head ×4"). Unchanged whenever the passage does not apply (another song, another scope, the musician's own sections)."""
    if "selected" not in _clean(scope).lower() or not isinstance(session.get(RANGE_KEY), dict):
        return summary
    try:
        from songs.music_source import resolve_active_song_identity

        rng = active(session, song_identity=resolve_active_song_identity(session), selected_section_names=selected_section_names)
    except Exception:
        return summary
    return f"Looping: {label(rng)} ×{max(1, int(loops or 1))}" if rng else summary
