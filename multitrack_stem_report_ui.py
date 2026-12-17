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

from multitrack_stem_analysis import SECTION_BAND_TITLE, SECTION_INDIVIDUAL_TITLE

_MEASURE_LABELS = {
    "tempo_difference_pct": ("tempo against the recording", "%"),
    "tempo_change_pct": ("tempo change through the take", "%"),
    "on_beat_spread_ms": ("spread of notes on the beat", " ms"),
    "tuning_offset_cents": ("average tuning", " cents"),
    "held_note_wobble_cents": ("movement inside held notes", " cents"),
    "clear_notes": ("clear notes", ""),
    "phrases": ("phrases", ""),
    "hits": ("hits", ""),
    "hit_level_spread_db": ("accent range", " dB"),
}
_SIGNED = {"tempo_difference_pct", "tempo_change_pct", "tuning_offset_cents"}


def _esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""))


def _details(entry: Mapping[str, Any]) -> str:
    """Numbers, what was not judged and the microphone note: one click away, never in the main text."""
    bits: list[str] = []
    measures = entry.get("measures") or {}
    for key, (label, unit) in _MEASURE_LABELS.items():
        val = measures.get(key)
        if not isinstance(val, (int, float)):
            continue
        val = int(val) if float(val).is_integer() else val
        bits.append(f"{label} {'+' if key in _SIGNED and val > 0 else ''}{_esc(val)}{unit}")
    lines = []
    if bits:
        lines.append("Measured: " + " · ".join(bits) + ".")
    skipped = [str(x) for x in (entry.get("not_judged") or []) if str(x).strip()]
    if skipped:
        lines.append("Not judged: " + _esc("; ".join(skipped)) + ".")
    if str(entry.get("bleed_note") or "").strip():
        lines.append(_esc(entry["bleed_note"]))
    if not lines:
        return ""
    return ("<details class='ra-stem-details'><summary class='ra-muted' style='font-size:0.8rem;cursor:pointer'>"
            "Details</summary><p class='ra-muted' style='font-size:0.8rem'>" + "<br>".join(lines) + "</p></details>")


def _instrument_card(entry: Mapping[str, Any]) -> str:
    name = str(entry.get("name") or entry.get("instrument") or "Instrument")
    inst = str(entry.get("instrument") or "")
    heading = _esc(name) + (f" <span class='ra-muted'>({_esc(inst)})</span>" if inst and inst != name else "")
    status = str(entry.get("status") or "")
    if status in ("excluded", "unavailable"):
        return (f"<div class='ra-stem-card ra-stem-{_esc(status)}'><h4 style='margin:10px 0 4px'>{heading}</h4>"
                f"<p class='ra-muted'>{_esc(entry.get('note') or '')}</p></div>")
    items = [f"<li>{_esc(x)}</li>" for x in (entry.get("well") or []) if str(x).strip()]
    for row in entry.get("improve") or []:
        if isinstance(row, Mapping) and str(row.get("what") or "").strip():
            how = str(row.get("how") or "").strip()
            label = "An idea for next time:" if row.get("idea") else "Work on:"
            items.append(f"<li><strong>{label}</strong> {_esc(row['what'])}" + (f" {_esc(how)}" if how else "") + "</li>")
    items += [f"<li>{_esc(x)}</li>" for x in (entry.get("song_well") or []) if str(x).strip()]
    for row in entry.get("song_improve") or []:
        if isinstance(row, Mapping) and str(row.get("what") or "").strip():
            items.append(f"<li><strong>Work on:</strong> {_esc(row['what'])} {_esc(row.get('how') or '')}</li>")
    for fn in entry.get("focus_notes") or []:
        if not isinstance(fn, Mapping):
            continue
        note, drill = str(fn.get("note") or "").strip(), str(fn.get("drill") or "").strip()
        if note or drill:
            items.append(f"<li><strong>{_esc(fn.get('focus') or 'Focus')}:</strong> {_esc(note)}"
                         + (f" <em>Try this:</em> {_esc(drill)}" if drill else "") + "</li>")
    if not items:
        items = ["<li>This recording did not give enough clear evidence for specific feedback.</li>"]
    return (f"<div class='ra-stem-card'><h4 style='margin:10px 0 4px'>{heading}</h4>"
            f"<ul>{''.join(items)}</ul>{_details(entry)}</div>")


def render_stem_sections_html(stem: Mapping[str, Any] | None, *, already_said: Any = ()) -> str:
    """The two sections (or one honest line). Empty string when the result has no stem block at all.

    ``already_said``: band lines the report's opening has used; they are not repeated here.
    """
    if not isinstance(stem, Mapping) or not stem:
        return ""
    if not stem.get("available"):
        reason = str(stem.get("reason") or "").strip()
        if not reason:
            return ""
        return (f"<div class='ra-card ra-stem-unavailable' style='margin-bottom:14px'>"
                f"<p class='ra-muted' style='margin:0'>{_esc(reason)}</p></div>")

    cards = "".join(_instrument_card(e) for e in (stem.get("instruments") or []) if isinstance(e, Mapping))
    ens = stem.get("ensemble") if isinstance(stem.get("ensemble"), Mapping) else {}
    ens_items = "".join(f"<li>{_esc(x)}</li>" for x in (ens.get("findings") or [])
                        if str(x).strip() and x not in set(already_said))
    if not ens_items and already_said:
        return (f"<div class='ra-card ra-stem-individual' style='margin-bottom:14px'>"
                f"<h3>{_esc(SECTION_INDIVIDUAL_TITLE)}</h3>{cards}</div>")
    if not ens_items:
        ens_items = "<li>The parts did not give enough clear evidence about playing together.</li>"
    backing = " The backing track is not part of these comments." if stem.get("include_backing") else ""
    return (
        f"<div class='ra-card ra-stem-individual' style='margin-bottom:14px'><h3>{_esc(SECTION_INDIVIDUAL_TITLE)}</h3>"
        f"{cards}</div>"
        f"<div class='ra-card ra-stem-band' style='margin-bottom:14px'><h3>{_esc(SECTION_BAND_TITLE)}</h3>"
        f"<ul>{ens_items}</ul>"
        f"<p class='ra-muted' style='font-size:0.8rem'>Measured from your separate recordings, placed and balanced as in "
        f"your finished mix.{backing}</p></div>"
    )


__all__ = ["render_stem_sections_html"]
