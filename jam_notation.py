"""How a generated jam's chords are shown to the musician (user, 2026-11-28): one progression per section.

- Concert-pitch instrument (no Guitar Shape Mode): the large chords are the concert chords; the key is named once,
  in the jam's key summary ("Concert Practice Key: D♭ major"), never under every section.
- Transposing instrument with written charts (tenor / alto / soprano sax, B♭ clarinet, B♭ trumpet): the large chords
  are the WRITTEN chords, labelled as such, with the written key and the instrument's icon in the summary; a compact
  "Concert chords: ..." reference under a section only where it differs.
- Guitar Shape Mode: the large chords are the playable SHAPES, labelled "Guitar shapes", with the shape key and capo
  in the summary and the sounding key named apart; a compact concert reference only where it differs.

Display only: the jam's own chords (concert pitch) and its backing audio are never changed here. The same rules are
used by the Creative jam cards (Jam Session Generator, Entry & Style Jam) and the Backing jam card.
"""

from __future__ import annotations

import html
from typing import Any, Mapping

CONCERT, WRITTEN, SHAPE = "concert", "written", "shape"
LABELS = {CONCERT: "", WRITTEN: "Written chords", SHAPE: "Guitar shapes"}

_E = html.escape


def _key_words(token: str) -> str:
    try:
        from music_theory import display_key_label

        return str(display_key_label(token) or token)
    except Exception:
        return str(token or "")


def _clean(chords: Any) -> list[str]:
    return [str(c).strip() for c in (chords or []) if str(c or "").strip()]


def jam_notation(session: Mapping[str, Any], sections: Mapping[str, Any], *, concert_key: str = "") -> dict[str, Any]:
    """``mode``, ``label``, ``main`` (section -> the large chords), ``reference`` (section -> concert chords, only
    where they differ from the large ones), ``concert_key``, ``playing_key``, ``instrument_icon``, ``instrument_name``,
    ``shape``, ``capo``."""
    concert_sections = {str(k): _clean(v) for k, v in (sections or {}).items()}
    out: dict[str, Any] = {
        "mode": CONCERT, "label": "", "main": concert_sections, "reference": {}, "concert_key": str(concert_key or ""),
        "playing_key": "", "instrument_icon": "", "instrument_name": "", "shape": "", "capo": 0,
    }
    try:
        from creative_key_sync import _chart_display_label, creative_progression_display

        concert = str(creative_progression_display(dict(session), dict(concert_sections), concert_key=concert_key)
                      .get("concert_key") or concert_key or "C")
        chart_label = _chart_display_label(dict(session))
    except Exception:
        return out
    out["concert_key"] = concert
    mode = SHAPE if chart_label == "Guitar shape chart" else WRITTEN if chart_label == "Written chart" else CONCERT
    if mode == CONCERT:
        return out
    try:
        from backing_context import _resolve_chart_display_key, sections_dict_for_chart_display

        playing_key = str(_resolve_chart_display_key(dict(session), concert) or concert)
        shown = sections_dict_for_chart_display(dict(session), dict(concert_sections), concert_key=concert) or concert_sections
    except Exception:
        return out
    main = {str(k): _clean(v) for k, v in shown.items()}
    out.update(mode=mode, label=LABELS[mode], main=main, playing_key=playing_key)
    out["reference"] = {sec: chs for sec, chs in concert_sections.items() if main.get(sec) != chs}
    instrument = str(session.get("instrument") or "")
    try:
        from music_feature_icons import semantic_field_icon

        out["instrument_icon"] = semantic_field_icon("shape_key" if mode == SHAPE else "written_key", instrument=instrument)
    except Exception:
        out["instrument_icon"] = ""
    if mode == WRITTEN:
        try:
            from instrument_transposition import instrument_display_name, selected_transposing_type

            out["instrument_name"] = str(instrument_display_name(selected_transposing_type(dict(session), instrument), instrument))
        except Exception:
            out["instrument_name"] = instrument
    else:
        try:
            from guitar_capo import CAPO_SHAPE_KEY, capo_fret_for_shape, shape_tonic_only

            out["shape"] = shape_tonic_only(str(session.get(CAPO_SHAPE_KEY) or "").strip())
            out["capo"] = int(capo_fret_for_shape(concert, out["shape"]) or 0) % 12 if out["shape"] else 0
        except Exception:
            pass
    return out


def key_summary_lines(nota: Mapping[str, Any]) -> list[str]:
    """The jam's key, named once (HTML; the instrument icon may be an inline SVG)."""
    try:
        from music_feature_icons import FEATURE_ICONS

        concert_icon = FEATURE_ICONS.get("practice_concert_key", "")
    except Exception:
        concert_icon = ""
    concert = _key_words(str(nota.get("concert_key") or ""))
    mode = nota.get("mode")
    if mode == WRITTEN:
        who = f" for <strong>{_E(str(nota.get('instrument_name') or ''))}</strong>" if nota.get("instrument_name") else ""
        return [
            f'{nota.get("instrument_icon") or ""} Written chords{who} · Written key: '
            f'<strong>{_E(_key_words(str(nota.get("playing_key") or "")))}</strong>',
            f"{concert_icon} Concert Practice Key: <strong>{_E(concert)}</strong> (the backing sounds here)",
        ]
    if mode == SHAPE:
        shape = str(nota.get("shape") or "")
        capo = int(nota.get("capo") or 0)
        shape_bit = f"<strong>{_E(shape)} shapes</strong>" + (f", capo {capo}" if capo else ", no capo") if shape else "shapes"
        return [
            f'{nota.get("instrument_icon") or ""} Guitar shapes: {shape_bit}',
            f"{concert_icon} Sounding key (Concert Practice Key): <strong>{_E(concert)}</strong>",
        ]
    return [f"{concert_icon} Concert Practice Key: <strong>{_E(concert)}</strong>"]


def key_summary_html(nota: Mapping[str, Any]) -> str:
    rows = "".join(f'<p class="jc-key-line">{line}</p>' for line in key_summary_lines(nota))
    return f'<div class="jc-key-summary" data-jam-notation="{_E(str(nota.get("mode") or CONCERT))}">{rows}</div>'


def concert_reference_html(nota: Mapping[str, Any], section: str) -> str:
    chs = (nota.get("reference") or {}).get(section)
    if not chs:
        return ""
    return f'<p class="jc-concert-ref">Concert chords: {_E(" · ".join(chs))}</p>'


__all__ = (
    "CONCERT",
    "LABELS",
    "SHAPE",
    "WRITTEN",
    "concert_reference_html",
    "jam_notation",
    "key_summary_html",
    "key_summary_lines",
)
