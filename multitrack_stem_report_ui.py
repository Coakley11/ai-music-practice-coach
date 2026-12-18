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


_TOPIC_WORDS = {
    "balance": ("louder", "quieter", "hard to hear", "buried", "balanced", "balance", "mixer", "bring the others up", "turn it down"),
    "space": ("overlap", "in each other's way", "space", "room for"),
    "pulse": ("same pulse", "pulse", "play together", "held together"),
    "shape": ("softer towards", "fade", "one volume", "dynamic"),
}


def _topics(text: Any) -> set[str]:
    """Which band topics a sentence is about; one topic is said once in the whole report (owner 12-18)."""
    low = str(text or "").lower()
    return {t for t, words in _TOPIC_WORDS.items() if any(w in low for w in words)}


def _first(rows: Any, *, ideas: bool | None = None) -> Mapping[str, Any] | None:
    for row in rows or []:
        if isinstance(row, Mapping) and str(row.get("what") or "").strip() and (ideas is None or bool(row.get("idea")) == ideas):
            return row
    return None


def _instrument_card(entry: Mapping[str, Any], seen_drills: set[str] | None = None) -> str:
    """One instrument, three plain lines: what went well, the most important improvement, one exercise.

    Owner 12-17: a musician reads this in seconds. The strongest evidence-based point of each kind is kept; the
    rest of what the analysis found stays in the numbers under Details. A practice-focus exercise that is the
    same as one already given to another instrument is not repeated (it was advice about the focus, not about
    this player).
    """
    seen_drills = seen_drills if seen_drills is not None else set()
    name = str(entry.get("name") or entry.get("instrument") or "Instrument")
    inst = str(entry.get("instrument") or "")
    same = bool(inst) and name.split()[0].lower() in inst.lower()
    heading = _esc(name) + (f" <span class='ra-muted'>({_esc(inst)})</span>" if inst and inst != name and not same else "")
    status = str(entry.get("status") or "")
    if status in ("excluded", "unavailable"):
        return (f"<div class='ra-stem-card ra-stem-{_esc(status)}'><h4 style='margin:10px 0 4px'>{heading}</h4>"
                f"<p class='ra-muted'>{_esc(entry.get('note') or '')}</p></div>")
    items: list[str] = []
    # Went well: a named moment over the song's chords is the most specific; else the first measured good point.
    well = next((str(x) for x in (entry.get("song_well") or []) if str(x).strip()), "") \
        or next((str(x) for x in (entry.get("well") or []) if str(x).strip()), "")
    if well:
        items.append(f"<li><strong>Went well:</strong> {_esc(well)}</li>")
    # Most important improvement: a real finding (song-specific first), else the first idea.
    row = _first(entry.get("song_improve")) or _first(entry.get("improve"), ideas=False) or _first(entry.get("improve"), ideas=True)
    exercise_in_row = False
    if row:
        how = str(row.get("how") or "").strip()
        label = "Next step" if row.get("idea") else "Most important improvement"
        items.append(f"<li><strong>{label}:</strong> {_esc(row['what'])}" + (f" {_esc(how)}" if how else "") + "</li>")
        exercise_in_row = bool(how) and not row.get("idea")
    elif well:
        items.append("<li><strong>Most important improvement:</strong> nothing clear stood out in this take.</li>")
    # One exercise: the improvement's own when it has one; else the practice-focus exercise (once per exercise).
    if not exercise_in_row:
        for fn in entry.get("focus_notes") or []:
            if not isinstance(fn, Mapping):
                continue
            drill = str(fn.get("drill") or "").strip()
            note = str(fn.get("note") or "").strip()
            if not drill or drill in seen_drills:
                continue
            seen_drills.add(drill)
            items.append(f"<li><strong>General exercise for your {_esc(fn.get('focus') or 'Focus')} focus"
                         f" (not a fault found in this take):</strong> "
                         + (f"{_esc(note)} " if note else "") + f"{_esc(drill)}</li>")
            break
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

    seen_drills: set[str] = set()
    cards = "".join(_instrument_card(e, seen_drills) for e in (stem.get("instruments") or []) if isinstance(e, Mapping))
    ens = stem.get("ensemble") if isinstance(stem.get("ensemble"), Mapping) else {}
    said_topics = {t for x in already_said for t in _topics(x)}
    ens_items = "".join(f"<li>{_esc(x)}</li>" for x in (ens.get("findings") or [])
                        if str(x).strip() and x not in set(already_said) and not (_topics(x) & said_topics))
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
