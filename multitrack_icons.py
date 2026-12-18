"""Icons for Multitrack: each recorded instrument wears its own instrument icon, the backing track wears
its song source's logo (Catalog / Custom / Composition).

Owner request 2026-12-13: the icon follows the instrument the musician chose for the layer, never the
storage slot it happens to sit in (a Drums layer in the "Piano / Keys" slot showed a piano). An instrument
without an icon shows a neutral music glyph, never a look-alike instrument.
"""

from __future__ import annotations

from typing import Any, Mapping

from music_feature_icons import (
    NEUTRAL_INSTRUMENT_ICON,
    SONG_SOURCE_ICONS,
    format_icon_html,
    icon_is_markup,
    instrument_icon_or_neutral,
    instrument_icon_text,
    song_source_key,
)

SOURCE_TITLES = {
    "catalog": "Catalog song",
    "custom": "Custom song",
    "composition": "Composition song",
}


def layer_instrument_name(session_state: Mapping[str, Any] | None, slot: str) -> str:
    """The instrument a layer was recorded with; "" when nothing says which one.

    The musician's pick wins. Without one, a named storage slot implies its instrument (an older
    project's "Guitar" slot is a guitar), but the catch-all "Extra layer" implies nothing.
    """
    from multitrack_layer_chords import (
        LAYER_INSTRUMENT_KEY_PREFIX,
        _SLOT_DEFAULT_INSTRUMENT,
        layer_instrument,
        layer_instrument_options,
    )

    slot = str(slot or "")
    if session_state is not None:
        chosen = str(session_state.get(f"{LAYER_INSTRUMENT_KEY_PREFIX}{slot}") or "").strip()
        if chosen in layer_instrument_options():
            return chosen
    if slot in _SLOT_DEFAULT_INSTRUMENT and slot != "Extra layer":
        return layer_instrument(session_state, slot)
    return ""


def layer_icon(session_state: Mapping[str, Any] | None, slot: str) -> str:
    """Icon (emoji or trusted SVG markup) for a recorded layer."""
    name = layer_instrument_name(session_state, slot)
    return instrument_icon_or_neutral(name) if name else NEUTRAL_INSTRUMENT_ICON


def layer_icon_html(session_state: Mapping[str, Any] | None, slot: str) -> str:
    return format_icon_html(layer_icon(session_state, slot))


def instrument_option_label(instrument: str) -> str:
    """Dropdown label "🥁 Drums": the same label every instrument selector in the app uses."""
    from music_feature_icons import instrument_option_label as _shared

    return _shared(instrument)


def project_source_type(session_state: Mapping[str, Any] | None) -> str:
    """"catalog" / "custom" / "composition" for the song the recording project belongs to.

    The project's own source (recorded with the first layer) wins over the song now active elsewhere.
    """
    ss = session_state or {}
    ctx = ss.get("mt_activity_source_context")
    if isinstance(ctx, Mapping) and str(ctx.get("source_type") or "").strip():
        return song_source_key(str(ctx.get("source_type")))
    try:
        from recording_analysis_context import resolve_active_song_source

        resolved = resolve_active_song_source(ss) or {}
        return song_source_key(str(resolved.get("song_source_type") or ""))
    except Exception:
        return "catalog"


def backing_source_icon(session_state: Mapping[str, Any] | None) -> dict[str, str]:
    """``{"icon", "svg", "source", "title"}`` for the backing track's row (the song source logo)."""
    source = project_source_type(session_state)
    icon = SONG_SOURCE_ICONS.get(source, SONG_SOURCE_ICONS["catalog"])
    return {
        "icon": "" if icon_is_markup(icon) else icon,
        "svg": icon if icon_is_markup(icon) else "",
        "source": source,
        "title": SOURCE_TITLES.get(source, "Catalog song"),
    }


def layer_icon_payload(session_state: Mapping[str, Any] | None, slot: str) -> dict[str, str]:
    """``{"icon", "svg", "title"}`` for a layer's mixer row; SVG only from the app's own icon map."""
    icon = layer_icon(session_state, slot)
    name = layer_instrument_name(session_state, slot)
    return {
        "icon": "" if icon_is_markup(icon) else icon,
        "svg": icon if icon_is_markup(icon) else "",
        "title": name or "Instrument",
    }


__all__ = [
    "backing_source_icon",
    "instrument_option_label",
    "layer_icon",
    "layer_icon_html",
    "layer_icon_payload",
    "layer_instrument_name",
    "project_source_type",
]


def track_instrument(track: Mapping[str, Any]) -> str:
    """The instrument a saved track was recorded with (its chart instrument first)."""
    for field in ("chart_instrument", "instrument"):
        name = str((track or {}).get(field) or "").strip()
        if name:
            return name
    return ""


def project_icon_strip(payload: Mapping[str, Any] | None) -> str:
    """Plain-text "🎵 🪈 🥁 🎷": the project's song source, then each recorded instrument once."""
    payload = payload or {}
    source = ""
    try:
        from multitrack_project_discovery import project_source

        source = project_source(payload)[0]
    except Exception:
        source = ""
    bits: list[str] = []
    if source:
        bits.append(SONG_SOURCE_ICONS.get(song_source_key(source), SONG_SOURCE_ICONS["catalog"]))
    seen: list[str] = []
    for track in payload.get("tracks") or []:
        if not isinstance(track, Mapping):
            continue
        # 12-17 owner: the instrument's own icon AND its name ("♪ Clarinet", not a generic note), only for
        # instruments actually recorded in this project. instrument_option_label is the one shared icon rule
        # (the clarinet is a font glyph in text, which is what the dropdowns use too).
        name = track_instrument(track)
        if not name:
            continue
        from music_feature_icons import instrument_text_label

        label = instrument_text_label(name)
        if label not in seen:
            seen.append(label)
    return " ".join(bits) + (" " if bits and seen else "") + " · ".join(seen)
