"""Package 4: the two report sections for a Multitrack mix analysed with its separate recordings.

* **Individual instruments (from your separate recordings)** - one short card per instrument, from its
  own recording; an instrument whose recording changed or is gone says so in one line; a muted /
  un-soloed layer is marked as not in the finished mix.
* **The band together (finished mix)** - shared pulse, balance, space and dynamic shape, said once.

When no separate recording can be used, both sections are replaced by one honest line. Technical
numbers are secondary (small, muted). Every value is HTML-escaped. Pure string building, no Streamlit.
"""

from __future__ import annotations

import html
from typing import Any, Mapping

from multitrack_stem_analysis import BLEED_NOTE_GENERAL, SECTION_BAND_TITLE, SECTION_INDIVIDUAL_TITLE

_MEASURE_LABELS = {
    "tuning_offset_cents": ("average tuning offset", " cents"),
    "clear_notes": ("clear notes", ""),
    "held_note_wobble_cents": ("held-note wobble", " cents"),
    "volume_range_db": ("volume range", " dB"),
    "phrases": ("phrases", ""),
    "hits": ("hits", ""),
    "drift_pct": ("tempo change", "%"),
    "jitter_pct": ("hit spacing variation", "%"),
    "grid_dev_ms": ("distance from the beat", " ms"),
    "hit_level_spread_db": ("accent range", " dB"),
}
_SCORE_LABELS = {"pitch": "Tuning", "pulse": "Pulse", "groove": "Groove"}


def _esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""))


def _measures_line(measures: Mapping[str, Any], scores: Mapping[str, Any]) -> str:
    bits: list[str] = []
    for key, val in (scores or {}).items():
        label = _SCORE_LABELS.get(str(key), str(key).title())
        bits.append(f"{label} {_esc(val)}/100")
    for key, (label, unit) in _MEASURE_LABELS.items():
        if key in (measures or {}) and measures[key] not in (None, ""):
            val = measures[key]
            if isinstance(val, float) and val.is_integer():
                val = int(val)
            if key == "tuning_offset_cents" and isinstance(val, (int, float)) and val > 0:
                val = f"+{val}"
            bits.append(f"{label} {_esc(val)}{unit}")
    if not bits:
        return ""
    return f"<p class='ra-muted' style='font-size:0.78rem'>Details: {' · '.join(bits)}</p>"


def _instrument_card(entry: Mapping[str, Any]) -> str:
    name = str(entry.get("name") or entry.get("instrument") or "Instrument")
    inst = str(entry.get("instrument") or "")
    heading = _esc(name) + (f" <span class='ra-muted'>({_esc(inst)})</span>" if inst and inst != name else "")
    status = str(entry.get("status") or "")
    if status in ("excluded", "unavailable"):
        return (f"<div class='ra-stem-card ra-stem-{_esc(status)}'><h4 style='margin:10px 0 4px'>{heading}</h4>"
                f"<p class='ra-muted'>{_esc(entry.get('note') or '')}</p></div>")
    findings = "".join(f"<li>{_esc(x)}</li>" for x in (entry.get("findings") or []) if str(x).strip())
    focus_items = []
    for fn in entry.get("focus_notes") or []:
        if not isinstance(fn, Mapping):
            continue
        note = str(fn.get("note") or "").strip()
        drill = str(fn.get("drill") or "").strip()
        if not note and not drill:
            continue
        text = f"<li><strong>{_esc(fn.get('focus') or 'Focus')}:</strong> {_esc(note)}"
        if drill:
            text += f" <span class='ra-muted'>Try: {_esc(drill)}</span>"
        focus_items.append(text + "</li>")
    focus_html = ("<p style='margin:6px 0 2px'><strong>Your Practice Focus</strong></p><ul>"
                  + "".join(focus_items) + "</ul>") if focus_items else ""
    tip = str(entry.get("tip") or "").strip()
    tip_html = f"<p style='margin:4px 0'><strong>Practice idea:</strong> {_esc(tip)}</p>" if tip else ""
    bleed = str(entry.get("bleed_note") or "").strip()
    bleed_html = f"<p class='ra-muted'>{_esc(bleed)}</p>" if bleed else ""
    return (
        f"<div class='ra-stem-card'><h4 style='margin:10px 0 4px'>{heading}</h4>"
        f"<ul>{findings}</ul>{focus_html}{tip_html}{bleed_html}"
        f"{_measures_line(entry.get('measures') or {}, entry.get('scores') or {})}</div>"
    )


def render_stem_sections_html(stem: Mapping[str, Any] | None) -> str:
    """The two sections (or one honest line). Empty string when the result has no stem block at all."""
    if not isinstance(stem, Mapping) or not stem:
        return ""
    if not stem.get("available"):
        reason = str(stem.get("reason") or "").strip()
        if not reason:
            return ""
        return (f"<div class='ra-card ra-stem-unavailable' style='margin-bottom:14px'>"
                f"<p class='ra-muted' style='margin:0'>{_esc(reason)}</p></div>")

    cards = "".join(_instrument_card(e) for e in (stem.get("instruments") or []) if isinstance(e, Mapping))
    individual = (
        f"<div class='ra-card ra-stem-individual' style='margin-bottom:14px'>"
        f"<h3>{_esc(SECTION_INDIVIDUAL_TITLE)}</h3>"
        f"<p class='ra-muted'>Each instrument here was listened to on its own, from the recording you made of it "
        f"in Multitrack - not from the finished mix. {_esc(BLEED_NOTE_GENERAL)}</p>"
        f"{cards}</div>"
    )
    ens = stem.get("ensemble") if isinstance(stem.get("ensemble"), Mapping) else {}
    ens_items = "".join(f"<li>{_esc(x)}</li>" for x in (ens.get("findings") or []) if str(x).strip())
    backing = ("your finished mix includes the backing track, which is not part of these measures"
               if stem.get("include_backing") else "your finished mix has no backing track")
    band = (
        f"<div class='ra-card ra-stem-band' style='margin-bottom:14px'>"
        f"<h3>{_esc(SECTION_BAND_TITLE)}</h3>"
        f"<ul>{ens_items}</ul>"
        f"<p class='ra-muted'>Shared timing, balance and space are measured from your separate recordings, placed "
        f"and balanced exactly as in your finished mix, with muted parts left out ({_esc(backing)}). The summary, "
        f"scores and sections below come from the finished mix itself.</p></div>"
    )
    return individual + band


__all__ = ["render_stem_sections_html"]
