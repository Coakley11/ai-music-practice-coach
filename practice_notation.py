"""Short practice notation: guitar TAB (lesson-style HTML) and ABC for other instruments."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from typing import Any

from chord_phrase_detection import detect_chord_phrases, phrase_boundary_set
from groove_feel import get_profile as groove_get_profile
from groove_feel import resolve_groove_style as groove_resolve_style
from groove_feel import GROOVE_BALLAD, GROOVE_BOSSA, GROOVE_JAZZ
from guitar_voicing_engine import song_guitar_tabs_for_key

from practice_studio import (
    practice_active_section_name,
    practice_display_sections,
    practice_is_full_song,
)

_STRING_LABELS_HI_TO_LO = ("e", "B", "G", "D", "A", "E")
_BEATS = 4
_BEAT_WIDTH = 7  # chars per beat in plain-text export

# generate_practice_notation() takes no meter/time-signature parameter -- every
# instrument's ABC (built via build_abc_from_melody_events) and the guitar TAB
# grid (built on _BEATS-wide bars) are always laid out in 4/4, regardless of
# the song's own declared time signature. Exported so callers that need to
# describe this panel's actual musical context (e.g. seeding a metronome
# under it) use the real fixed value instead of a second "4/4" literal, or
# worse, the unrelated song-level time signature.
NOTATION_METER = "4/4"


# Issue 65 candidate. ``abc_pitch_for_spelled_note`` writes scientific C4 as ABC "c",
# which abcjs decodes as 72, so a single-line staff was drawn an octave above the MIDI
# the exercise engine chose. Composition corrects the same thing with
# COMPOSITION_ABC_OCTAVE_SHIFT. Measured over 9720 notes: this alone fixes 97.9% of them.
PRACTICE_ABC_OCTAVE_SHIFT = -1

GUITAR_SHAPES: dict[str, str] = {
    "C": "x32010",
    "Cmaj7": "x32000",
    "D": "xx0232",
    "Dm": "xx0231",
    "Dm7": "xx0211",
    "E": "022100",
    "Em": "022000",
    "Em7": "020000",
    "F": "133211",
    "Fmaj7": "1x2210",
    "G": "320003",
    "G7": "320001",
    "Gm": "355333",
    "Gm7": "353333",
    "A": "x02220",
    "Am": "x02210",
    "Am7": "x02010",
    "A7": "x02020",
    "Bb": "x13331",
    "Bbmaj7": "x13231",
    "Bbm7": "x13121",
    "Bb7": "x13131",
    "Bm": "x24432",
    "Bm7": "x24232",
    "B7": "x21202",
    "Eb": "x65343",
    "Ebmaj7": "x6533x",
    "Ab": "466544",
    "Abmaj7": "465544",
    "Dbm": "x46654",
    "Dbm7": "x46454",
    "C7": "x32310",
    "Bdim": "x2343x",
}


@dataclass
class NotationResult:
    format: str
    title: str
    chord_labels: str
    rhythm_counts: str
    body: str
    html: str = ""
    abc: str = ""
    practice_cues: list[str] = field(default_factory=list)
    num_lines: int = 2
    instrument: str = ""
    section: str = ""
    focus: str = ""
    difficulty: str = ""
    # One entry per unique section rendered separately (ABC formats only --
    # guitar TAB keeps its existing single-block html). Each entry is
    # {"name": str, "abc": str, "chord_labels": str}. When this is
    # non-empty the UI renders each section under its own heading instead
    # of the single combined ``abc`` field above (kept populated too, for
    # callers/tests that still want "the whole thing as one string").
    sections: list[dict[str, Any]] = field(default_factory=list)


def _focus_kind(focus: str) -> str:
    f = (focus or "").lower()
    # Checked first and explicitly, not aliased to "scales" or left to fall
    # through to "general" -- Pentatonics needs its own moving-melodic-line
    # material (guitar_pentatonic_engine), not the held chord-voicing grid
    # "scales"/"general" both ultimately render.
    if "pentaton" in f:
        return "pentatonic"
    if any(t in f for t in ("rhythm", "strum", "comp", "groove", "pocket")):
        return "rhythm"
    if any(t in f for t in ("transition",)):
        return "transitions"
    if any(t in f for t in ("chord", "voicing", "voice", "inversion")):
        return "chords"
    if any(t in f for t in ("scale", "improv", "solo", "lick", "arpegg", "finger")):
        return "scales"
    return "general"


def _resolve_shape(chord: str, guitar_tabs: dict[str, str]) -> str:
    if chord in guitar_tabs:
        return guitar_tabs[chord]
    if chord in GUITAR_SHAPES:
        return GUITAR_SHAPES[chord]
    head = chord.split("/")[0]
    if head in guitar_tabs:
        return guitar_tabs[head]
    if head in GUITAR_SHAPES:
        return GUITAR_SHAPES[head]
    return "x32010"


def _frets_hi_to_lo(tab6: str) -> list[str]:
    s = (tab6 + "xxxxxx")[:6]
    low = list(s)
    return [low[5], low[4], low[3], low[2], low[1], low[0]]


def _groove_pattern(groove: str, focus_kind: str) -> dict[str, Any]:
    """Guitar's strum/comp pattern for the *canonical* resolved groove.

    This must never re-infer the groove independently -- it consults the
    same single source of truth (``groove_feel.py``) every other
    groove-aware surface in the app reads from, so a song whose Practice
    groove resolves to "Jazz swing" gets the real swing/jazz comp pattern
    here too, not a silent "Pop / rock strum" fallback from a narrower
    local keyword match."""
    canonical = groove_resolve_style(groove)
    profile = groove_get_profile(canonical)
    wants_fingerstyle = focus_kind == "scales" or "finger" in (groove or "").lower()
    if wants_fingerstyle:
        return {
            "name": f"{profile['label']} — fingerstyle practice",
            "counts": ["1", "·", "2", "·", "3", "·", "4", "·"],
            "strum": ["p", "i", "m", "a", "·", "·", "·", "·"],
            "pattern": "fingerstyle",
            "finger": ["p", "i", "m", "a"],
        }
    if canonical == GROOVE_BOSSA:
        pattern_key = "bossa"
    elif canonical == GROOVE_BALLAD:
        pattern_key = "fingerstyle"
    else:
        pattern_key = "default"
    counts = (
        ["1", "·", "2", "·", "3", "·", "4", "·"]
        if pattern_key == "fingerstyle"
        else ["1", "&", "2", "&", "3", "&", "4", "&"]
    )
    return {
        "name": profile.get("tab_pattern") or profile["label"],
        "counts": counts,
        "strum": list(profile["strum"]),
        "pattern": pattern_key,
        "finger": ["p", "i", "m", "a"] if pattern_key == "fingerstyle" else None,
    }


def _plain_beat(fret: str | None) -> str:
    if not fret or fret in ("-", "x"):
        return "-" * _BEAT_WIDTH
    f = str(fret)[:2]
    mid = _BEAT_WIDTH // 2
    return ("-" * (mid - 1) + f + "-" * (_BEAT_WIDTH - mid - len(f))).ljust(_BEAT_WIDTH, "-")[:_BEAT_WIDTH]


def _plain_string_line(label: str, beats: list[str | None]) -> str:
    cells = "".join(_plain_beat(b) for b in beats)
    return f"{label}|{cells}|"


def _html_beat_cell(fret: str | None, *, highlight: bool = False, muted: bool = False, chromatic: bool = False) -> str:
    cls = "tab-beat"
    if highlight:
        cls += " tab-beat-hi"
    if muted:
        cls += " tab-beat-muted"
    if chromatic:
        cls += " tab-beat-chromatic"
    if not fret or fret == "-":
        inner = "·"
    elif fret == "x":
        inner = "×"
    else:
        inner = html.escape(str(fret))
        cls += " tab-beat-fret"
    return f'<span class="{cls}">{inner}</span>'


def _html_row(label: str, cells: list[str], *, row_class: str = "") -> str:
    parts = "".join(cells)
    rc = f" {row_class}" if row_class else ""
    return (
        f'<div class="tab-string-line{rc}">'
        f'<span class="tab-str-label">{html.escape(label)}</span>'
        f'<span class="tab-str-track">{parts}</span></div>'
    )


_OPEN_MIDI_HI_TO_LO = (64, 59, 55, 50, 45, 40)
_BASS_REGION = (3, 4, 5)  # D, A, low E in hi-to-lo string indices


def _lowest_sounding_string(grip: list[str | None]) -> int | None:
    sounding = [si for si, f in enumerate(grip) if f is not None]
    return max(sounding) if sounding else None


def _bossa_alternate_bass(grip: list[str | None], bass_si: int) -> tuple[int, str] | None:
    """Alternating bass for *grip*: the fifth above the bass when the voicing contains
    it (on a sounding low string, else on the next lower string within the hand's
    span), otherwise the next sounding string up. Never a note outside the voicing."""
    shape_pcs = {(_OPEN_MIDI_HI_TO_LO[si] + int(f)) % 12 for si, f in enumerate(grip) if f is not None}
    fifth = (_OPEN_MIDI_HI_TO_LO[bass_si] + int(grip[bass_si]) + 7) % 12
    if fifth in shape_pcs:
        for si in _BASS_REGION:
            if si < bass_si and grip[si] is not None and (_OPEN_MIDI_HI_TO_LO[si] + int(grip[si])) % 12 == fifth:
                return si, grip[si]
        lower = bass_si + 1
        if lower < len(grip) and grip[lower] is None:
            fret = (fifth - _OPEN_MIDI_HI_TO_LO[lower]) % 12
            fretted = [int(f) for f in grip if f is not None and int(f) > 0]
            if fret == 0 or not fretted or max(fretted + [fret]) - min(fretted + [fret]) <= 4:
                return lower, str(fret)
    others = [si for si, f in enumerate(grip) if f is not None and si != bass_si]
    if others:
        si = max(others)
        return si, grip[si]
    return None


def _bossa_bass_beats(grip: list[str | None], beats: int = 8) -> dict[str, list[str | None]]:
    """Bass-line strings for the bossa grid: bass on 1 and 3, alternate bass on 2 and 4,
    and the A string on the & of 1 and 3 when it is a separate voicing note."""
    bass_si = _lowest_sounding_string(grip)
    if bass_si is None:
        return {}
    bass = grip[bass_si]
    lines = {_STRING_LABELS_HI_TO_LO[bass_si]: [bass, None, None, None, bass, None, None, None][:beats]}
    alt = _bossa_alternate_bass(grip, bass_si)
    alt_si = alt[0] if alt else None
    if alt:
        lines[_STRING_LABELS_HI_TO_LO[alt_si]] = [None, None, alt[1], None, None, None, alt[1], None][:beats]
    if grip[4] is not None and 4 not in (bass_si, alt_si):
        lines["A"] = [None, grip[4], None, None, None, grip[4], None, None][:beats]
    return lines


def _measure_beats(
    shape_frets: list[str],
    groove_info: dict[str, Any],
    focus_kind: str,
    *,
    highlight_mask: list[bool] | None = None,
) -> dict[str, list[str | None]]:
    """Per string, list of fret values per eighth-note slot (8 slots = 4 beats)."""
    n = 8
    grip = [None if f in ("x", "-") else f for f in shape_frets]
    pat = groove_info["pattern"]
    out: dict[str, list[str | None]] = {s: [None] * n for s in _STRING_LABELS_HI_TO_LO}

    if pat == "bossa" and focus_kind in ("rhythm", "general", "chords"):
        bass_lines = _bossa_bass_beats(grip, n)
        for si, lbl in enumerate(_STRING_LABELS_HI_TO_LO[:4]):
            if lbl not in bass_lines:
                out[lbl] = [grip[si]] * n
        out.update(bass_lines)
    elif pat == "fingerstyle" or focus_kind == "scales":
        # Arpeggio: bass on downbeats, upper strings staggered across
        # eighth-note slots.  Pattern repeats every 2 beats (4 slots):
        #   slot 0 (beat): bass (lowest sounding string of the voicing)
        #   slot 1 (&):    G string
        #   slot 2 (beat):  B string
        #   slot 3 (&):    e string
        bass_si = _lowest_sounding_string(grip)
        arpeg_strings = [] if bass_si is None else [(bass_si, grip[bass_si])]
        arpeg_strings += [(si, grip[si]) for si in (2, 1, 0) if si != bass_si]
        for half in range(2):  # two 2-beat halves in a bar
            base = half * 4
            for offset, (si, fret) in enumerate(arpeg_strings):
                slot = base + offset
                if slot < n and fret is not None:
                    out[_STRING_LABELS_HI_TO_LO[si]][slot] = fret
    elif focus_kind == "transitions":
        for si, lbl in enumerate(_STRING_LABELS_HI_TO_LO):
            out[lbl] = [grip[si]] * n
    else:
        for si, lbl in enumerate(_STRING_LABELS_HI_TO_LO):
            out[lbl] = [grip[si]] * n

    if highlight_mask:
        for lbl in _STRING_LABELS_HI_TO_LO:
            for i in range(n):
                if highlight_mask[min(i, len(highlight_mask) - 1)]:
                    pass  # applied in html cell renderer
    return out


def _diff_mask(a: list[str], b: list[str]) -> list[bool]:
    return [fa != fb for fa, fb in zip(a, b)]


def _render_measure_html(
    *,
    chord: str,
    shape: str,
    bar_index: int,
    groove_info: dict[str, Any],
    focus_kind: str,
    highlight_strings: set[str] | None = None,
    transition_prev_shape: str | None = None,
) -> str:
    frets = _frets_hi_to_lo(shape)
    prev_frets = _frets_hi_to_lo(transition_prev_shape) if transition_prev_shape else None
    string_beats = _measure_beats(frets, groove_info, focus_kind)
    counts = groove_info["counts"]
    strum = groove_info["strum"]

    count_cells = "".join(f'<span class="tab-count-cell">{html.escape(c)}</span>' for c in counts)
    strum_cells = "".join(
        f'<span class="tab-strum-cell{" tab-strum-accent" if s in ("↓", "D") else ""}">{html.escape(s)}</span>'
        for s in strum
    )

    lines_html = []
    for lbl in _STRING_LABELS_HI_TO_LO:
        hi_row = highlight_strings and lbl in highlight_strings
        cells = []
        beats = string_beats[lbl]
        prev_beats = None
        if prev_frets:
            prev_map = _measure_beats(_frets_hi_to_lo(transition_prev_shape), groove_info, focus_kind)
            prev_beats = prev_map.get(lbl, [])
        for i, fret in enumerate(beats):
            hi = hi_row
            if prev_beats and i < len(prev_beats) and prev_beats[i] != fret and fret not in (None,):
                hi = True
            cells.append(_html_beat_cell(fret, highlight=bool(hi), muted=fret is None))
        lines_html.append(_html_row(lbl, cells, row_class="tab-str-low" if lbl == "E" else ""))

    plain_lines = []
    for lbl in _STRING_LABELS_HI_TO_LO:
        plain_lines.append(_plain_string_line(lbl, string_beats[lbl]))

    transition_badge = ""
    if transition_prev_shape:
        transition_badge = (
            f'<span class="tab-transition-badge">change → {html.escape(chord)}</span>'
        )

    measure_cls = "tab-measure"
    if transition_prev_shape:
        measure_cls += " tab-measure-transition"

    block = f"""
<div class="{measure_cls}">
  <div class="tab-measure-head">
    <span class="tab-chord-name">{html.escape(chord)}</span>
    <span class="tab-bar-label">bar {bar_index}</span>
    {transition_badge}
  </div>
  <div class="tab-count-row">{count_cells}</div>
  <div class="tab-strum-row" title="{html.escape(groove_info['name'])}">{strum_cells}</div>
  {''.join(lines_html)}
</div>
"""
    count_plain = "   " + " ".join(f"{c:>3}" for c in counts[:8])
    strum_plain = "   " + " ".join(f"{s:>3}" for s in strum[:8])
    plain = (
        f"   {chord}\n"
        f"{count_plain}\n"
        f"{strum_plain}\n"
        + "\n".join(plain_lines)
    )
    return block, plain


def _render_pentatonic_measure_html(
    *,
    chord: str,
    events: list[Any],
    bar_index: int,
    groove_info: dict[str, Any],
) -> tuple[str, str]:
    """Render one measure of a moving single-note pentatonic line -- unlike
    ``_render_measure_html`` (one held shape repeated across every beat),
    each event here sounds on exactly one string at its own slot, the rest
    of the grid empty, so the TAB actually shows fretboard movement."""
    counts = groove_info["counts"]
    strum = groove_info["strum"]
    count_cells = "".join(f'<span class="tab-count-cell">{html.escape(c)}</span>' for c in counts)
    strum_cells = "".join(
        f'<span class="tab-strum-cell{" tab-strum-accent" if s in ("↓", "D") else ""}">{html.escape(s)}</span>'
        for s in strum
    )

    string_beats: dict[str, list[str | None]] = {s: [None] * 8 for s in _STRING_LABELS_HI_TO_LO}
    approach_mask: dict[str, list[bool]] = {s: [False] * 8 for s in _STRING_LABELS_HI_TO_LO}
    shift_mask: dict[str, list[bool]] = {s: [False] * 8 for s in _STRING_LABELS_HI_TO_LO}
    for ev in events:
        # PentatonicNoteEvent.string_idx is 0=low E ... 5=high e (low-to-high);
        # _STRING_LABELS_HI_TO_LO is high-to-low, so flip the index.
        lbl = _STRING_LABELS_HI_TO_LO[5 - ev.string_idx]
        slot = max(0, min(7, ev.slot))
        string_beats[lbl][slot] = str(ev.fret)
        approach_mask[lbl][slot] = bool(getattr(ev, "is_chromatic_approach", False))
        shift_mask[lbl][slot] = bool(getattr(ev, "position_shift", False))

    lines_html = []
    for lbl in _STRING_LABELS_HI_TO_LO:
        cells = []
        for i, fret in enumerate(string_beats[lbl]):
            cells.append(
                _html_beat_cell(
                    fret,
                    highlight=shift_mask[lbl][i],
                    muted=False,
                    chromatic=approach_mask[lbl][i] and fret is not None,
                )
            )
        lines_html.append(_html_row(lbl, cells, row_class="tab-str-low" if lbl == "E" else ""))

    plain_lines = [_plain_string_line(lbl, string_beats[lbl]) for lbl in _STRING_LABELS_HI_TO_LO]

    block = f"""
<div class="tab-measure tab-measure-pentatonic">
  <div class="tab-measure-head">
    <span class="tab-chord-name">{html.escape(chord)}</span>
    <span class="tab-bar-label">bar {bar_index}</span>
  </div>
  <div class="tab-count-row">{count_cells}</div>
  <div class="tab-strum-row" title="{html.escape(groove_info['name'])}">{strum_cells}</div>
  {''.join(lines_html)}
</div>
"""
    count_plain = "   " + " ".join(f"{c:>3}" for c in counts[:8])
    plain = f"   {chord}\n{count_plain}\n" + "\n".join(plain_lines)
    return block, plain


def _tab_legend_html() -> str:
    return """
<div class="tab-legend">
  <span class="tab-legend-title">How to read this TAB</span>
  <ul class="tab-legend-list">
    <li><strong>0</strong> = play open string</li>
    <li><strong>1–9</strong> = fret to press</li>
    <li><strong>·</strong> = string not played</li>
    <li><strong>×</strong> = muted string</li>
    <li><strong>Top line (e)</strong> = thin high E string</li>
    <li><strong>Bottom line (E)</strong> = thick low E string</li>
    <li><strong>Read left → right</strong> in time</li>
    <li><strong>Stacked vertically</strong> = play together</li>
    <li><span class="tab-strum-cell tab-strum-accent">↓</span> down · <span class="tab-strum-cell">↑</span> up · <span class="tab-beat-muted">×</span> mute</li>
  </ul>
</div>
"""


def _practice_cues(
    *,
    chords: list[str],
    section: str,
    focus: str,
    focus_kind: str,
    bpm: int,
    difficulty: str,
    groove_info: dict[str, Any],
) -> list[str]:
    slow = max(45, int(bpm * 0.7))
    cues = [
        f"Section: {section} only",
        f"Groove: {groove_info['name']}",
        f"Practice slowly at {slow} BPM" if difficulty != "advanced" else f"Full tempo {bpm} BPM",
        "Loop each measure 4× before speeding up",
    ]
    if len(chords) >= 2 and focus_kind == "transitions":
        cues.append(f"Focus on smooth {chords[0]} → {chords[1]} — keep one finger anchored if possible")
    elif len(chords) >= 2:
        cues.append(f"Watch the change {chords[0]} → {chords[1]}")
    if focus_kind == "rhythm":
        cues.append("Keep strumming light — let the bass notes speak in bossa patterns")
    if focus_kind == "scales":
        cues.append("Target chord tones on beat 1 — use arpeggio fingers p-i-m-a")
    if focus_kind == "pentatonic":
        cues.append("Moving pentatonic line — one note at a time, let positions connect")
    return cues


def _render_subdivided_measure_html(
    *,
    token: str,
    bar_index: int,
    groove_info: dict[str, Any],
    focus_kind: str,
    level: str,
    guitar_tabs: dict[str, str],
    prev_shape: str | None = None,
    precomputed_voicings: list | None = None,
) -> tuple[str, str, str, list[str]] | None:
    """Render a subdivided bar with distinct voicings for each sub-chord.

    Returns (html_block, plain_text, last_shape, voicing_labels).
    When *precomputed_voicings* is supplied (from the progression-aware
    DP), those voicings are used directly instead of generating new ones.
    """
    from chord_subdivisions import parse_subdivisions

    subs = parse_subdivisions(token, beats_per_bar=4.0)
    if len(subs) < 2:
        return None

    total_weight = sum(max(0.0, float(s.weight)) for s in subs) or 4.0
    sub_weights = [max(0.0, float(s.weight)) for s in subs]

    if precomputed_voicings is not None:
        voicings = precomputed_voicings
    else:
        from guitar_voicing_engine import build_level_guitar_voicings
        sub_chords = [s.chord for s in subs]
        voicings = build_level_guitar_voicings(sub_chords, level=level, guitar_tabs=guitar_tabs)
    labels = [v.label for v in voicings]

    n_slots = 8
    slot_boundaries: list[int] = []
    cumulative = 0.0
    for w in sub_weights[:-1]:
        cumulative += w
        slot_boundaries.append(round(cumulative / total_weight * n_slots))
    slot_boundaries.append(n_slots)

    slot_starts = [0] + slot_boundaries[:-1]
    slot_ends = slot_boundaries

    frets_per_slot: list[list[str]] = []
    for vi, v in enumerate(voicings):
        shape_frets = _frets_hi_to_lo(v.shape)
        start = slot_starts[vi]
        end = slot_ends[vi]
        count = end - start
        frets_per_slot.append((shape_frets, start, count))

    counts = groove_info["counts"]
    strum = groove_info["strum"]
    count_cells = "".join(f'<span class="tab-count-cell">{html.escape(c)}</span>' for c in counts)
    strum_cells = "".join(
        f'<span class="tab-strum-cell{" tab-strum-accent" if s in ("↓", "D") else ""}">{html.escape(s)}</span>'
        for s in strum
    )

    lines_html = []
    plain_lines = []
    for si, lbl in enumerate(_STRING_LABELS_HI_TO_LO):
        cells = []
        plain_vals = []
        for shape_frets, start, count in frets_per_slot:
            fret = shape_frets[si]
            val = None if fret in ("x", "-") else fret
            for _ in range(count):
                cells.append(_html_beat_cell(val, highlight=False, muted=val is None))
                plain_vals.append(val)
        lines_html.append(_html_row(lbl, cells, row_class="tab-str-low" if lbl == "E" else ""))
        plain_lines.append(_plain_string_line(lbl, plain_vals))

    chord_label = " → ".join(
        f"{s.chord} ({s.weight:g})"
        for s in subs
    )
    transition_badge = (
        f'<span class="tab-transition-badge">split bar</span>'
    )

    measure_cls = "tab-measure tab-measure-transition"
    block = f"""
<div class="{measure_cls}">
  <div class="tab-measure-head">
    <span class="tab-chord-name">{html.escape(chord_label)}</span>
    <span class="tab-bar-label">bar {bar_index}</span>
    {transition_badge}
  </div>
  <div class="tab-count-row">{count_cells}</div>
  <div class="tab-strum-row" title="{html.escape(groove_info['name'])}">{strum_cells}</div>
  {''.join(lines_html)}
</div>
"""
    count_plain = "   " + " ".join(f"{c:>3}" for c in counts[:8])
    strum_plain = "   " + " ".join(f"{s:>3}" for s in strum[:8])
    plain = (
        f"   {chord_label}\n"
        f"{count_plain}\n"
        f"{strum_plain}\n"
        + "\n".join(plain_lines)
    )
    last_shape = voicings[-1].shape
    return block, plain, last_shape, labels


def _group_measures_by_phrase(
    measures_html: list[str],
    phrases: list["PhraseGroup"],
) -> str:
    """Wrap measure cards in phrase-group divs with optional labels."""
    from chord_phrase_detection import PhraseGroup

    if len(phrases) <= 1:
        return f'<div class="tab-measures-row">{"".join(measures_html)}</div>'
    parts: list[str] = []
    for pg in phrases:
        group_cards = measures_html[pg.start : pg.start + pg.length]
        label_html = ""
        if pg.label:
            escaped = html.escape(pg.label)
            cls = "tab-phrase-label-repeat" if pg.repeat_of is not None else "tab-phrase-label"
            label_html = f'<div class="{cls}">{escaped}</div>'
        parts.append(
            f'<div class="tab-phrase-group">'
            f'{label_html}'
            f'<div class="tab-measures-row">{"".join(group_cards)}</div>'
            f'</div>'
        )
    return "".join(parts)


def _build_guitar_tab(
    *,
    section_chord_pairs: list[tuple[str, list[str]]],
    guitar_tabs: dict[str, str],
    focus: str,
    groove: str,
    difficulty: str,
    section: str,
    song_title: str,
    bpm: int,
    display_key: str = "C",
    exercise_mode: str = "auto",
) -> NotationResult:
    """Level-aware guitar TAB: real voicing differentiation (open/compact
    shell -> movable barre shapes -> jazz shell/drop-2 voicings) from
    ``guitar_voicing_engine``, the canonical resolved groove's own comp
    pattern (``_groove_pattern``), and one block per canonical section
    (matching the piano/bass/arpeggio builders' Full Song behavior: each
    unique section once, in first-appearance order)."""
    from guitar_voicing_engine import build_level_guitar_voicings

    from notation_exercise_patterns import normalize_exercise_mode

    fk = _focus_kind(focus)
    # An explicitly chosen Scales or Arpeggios exercise is authoritative over whatever the
    # Practice Focus would otherwise have produced: the selector is the user saying which
    # study they want, and a focus of Pentatonics must not quietly override it.
    ex_mode = normalize_exercise_mode(exercise_mode)
    is_exercise = ex_mode in ("scales", "arpeggios")
    groove_info = _groove_pattern(groove, fk)
    level = _DIFFICULTY_TO_LEVEL.get(difficulty, "Intermediate")
    canonical_groove = groove_resolve_style(groove)
    is_jazz_groove = canonical_groove == GROOVE_JAZZ
    is_sparse_groove = canonical_groove == GROOVE_BALLAD

    all_chords: list[str] = []
    all_plain_parts: list[str] = []
    section_blocks_html: list[str] = []
    voicing_labels: list[str] = []
    pentatonic_shift_count = 0
    first_section_chords: list[str] = []

    for sec_idx, (sec_name, sec_chords) in enumerate(section_chord_pairs):
        use = list(sec_chords) or ["C"]
        if sec_idx == 0:
            first_section_chords = use

        section_badge = html.escape(sec_name)
        prog = " ".join(f'<span class="tab-prog-chord">{html.escape(c)}</span>' for c in use)
        progression_html = (
            f'<div class="tab-section-badge">[{section_badge}]</div>'
            f'<div class="tab-progression">{prog}</div>'
        )

        measures_html: list[str] = []

        if is_exercise:
            # Scales/arpeggios: the notes come from the shared notation_exercise_patterns
            # engine - the same one the wind instruments and the piano use - and
            # guitar_exercise_tab only puts them on the fretboard.
            from guitar_exercise_tab import build_guitar_exercise_measures

            measures = build_guitar_exercise_measures(
                use,
                level=level,
                mode=ex_mode,
                focus=focus,
                key_center=display_key or "C",
            )
            for i, (ch, events) in enumerate(zip(use, measures), start=1):
                pentatonic_shift_count += sum(1 for ev in events if ev.position_shift)
                block, plain = _render_pentatonic_measure_html(
                    chord=ch,
                    events=events,
                    bar_index=i,
                    groove_info=groove_info,
                )
                measures_html.append(block)
                all_plain_parts.append(plain)
        elif fk == "pentatonic":
            from guitar_pentatonic_engine import build_guitar_pentatonic_measures

            measures = build_guitar_pentatonic_measures(
                use,
                level=level,
                is_jazz_groove=is_jazz_groove,
                is_sparse_groove=is_sparse_groove,
            )
            for i, (ch, events) in enumerate(zip(use, measures), start=1):
                pentatonic_shift_count += sum(1 for ev in events if ev.position_shift)
                block, plain = _render_pentatonic_measure_html(
                    chord=ch,
                    events=events,
                    bar_index=i,
                    groove_info=groove_info,
                )
                measures_html.append(block)
                all_plain_parts.append(plain)
        else:
            voicings = build_level_guitar_voicings(
                use, level=level, guitar_tabs=guitar_tabs,
            )
            voicing_iter = iter(voicings)
            prev_shape = None
            for i, ch in enumerate(use, start=1):
                vev = next(voicing_iter, None)
                if vev is None:
                    continue
                if vev.sub_voicings:
                    result = _render_subdivided_measure_html(
                        token=ch,
                        bar_index=i,
                        groove_info=groove_info,
                        focus_kind=fk,
                        level=level,
                        guitar_tabs=guitar_tabs,
                        prev_shape=prev_shape,
                        precomputed_voicings=vev.sub_voicings,
                    )
                    if result is not None:
                        block, plain, prev_shape, sub_labels = result
                        voicing_labels.extend(sub_labels)
                        measures_html.append(block)
                        all_plain_parts.append(plain)
                    continue
                voicing_labels.append(vev.label)
                if fk == "scales":
                    hi_strings = {"e", "B", "G"}
                elif fk == "chords":
                    hi_strings = {"e", "B"}
                else:
                    hi_strings = set()
                prev_sh = prev_shape if i > 1 else None
                block, plain = _render_measure_html(
                    chord=ch,
                    shape=vev.shape,
                    bar_index=i,
                    groove_info=groove_info,
                    focus_kind=fk,
                    highlight_strings=hi_strings if fk == "scales" else None,
                    transition_prev_shape=prev_sh,
                )
                measures_html.append(block)
                all_plain_parts.append(plain)
                prev_shape = vev.shape

        phrases = detect_chord_phrases(use)
        grouped_html = _group_measures_by_phrase(measures_html, phrases)
        section_blocks_html.append(
            f'{progression_html}<div class="tab-scroll-wrap">'
            f'{grouped_html}</div>'
        )
        all_chords.extend(use)

    cues = _practice_cues(
        chords=first_section_chords,
        section=section,
        focus=focus,
        focus_kind=fk,
        bpm=bpm,
        difficulty=difficulty,
        groove_info=groove_info,
    )
    if is_exercise:
        label = "scale" if ex_mode == "scales" else "arpeggio"
        cues.append(
            f"{level} {label} study: "
            + (
                f"{pentatonic_shift_count} position shift(s) across the neck"
                if pentatonic_shift_count
                else "stays in one position"
            )
        )
    elif fk == "pentatonic":
        cues.append(
            f"{level} pentatonic phrasing: "
            + ("position shifts across the neck" if pentatonic_shift_count else "one connected position")
        )
    else:
        distinct_labels = sorted(set(voicing_labels))
        cues.append(f"{level} voicing style: " + ", ".join(distinct_labels))
    cues_html = "".join(f"<li>{html.escape(c)}</li>" for c in cues)

    doc = f"""
<div class="tab-lesson">
  {_tab_legend_html()}
  <div class="tab-cues"><strong>Practice cues</strong><ul>{cues_html}</ul></div>
  {''.join(section_blocks_html)}
</div>
"""

    return NotationResult(
        format="tab",
        title=f"{song_title} — {section} — Guitar TAB",
        chord_labels=" | ".join(all_chords),
        rhythm_counts=groove_info["name"],
        body="\n\n".join(all_plain_parts),
        html=doc.strip(),
        practice_cues=cues,
        num_lines=len(all_chords),
        instrument="Guitar",
        section=section,
        focus=focus,
        difficulty=difficulty,
    )


_DIFFICULTY_TO_LEVEL = {"easy": "Beginner", "medium": "Intermediate", "advanced": "Advanced"}


def _build_piano_voicings(
    *,
    section_chord_pairs: list[tuple[str, list[str]]],
    display_key: str,
    difficulty: str,
    section: str,
    song_title: str,
    bpm: int,
    focus: str = "",
    groove_style: str = "",
    exercise_mode: str = "auto",
) -> NotationResult:
    """Connected close-position chord voicings -- each chosen to minimize
    movement from the previous one (voice leading), not independent
    root-position stacks per chord. See chord_navigation_notation.py.

    One ABC string per section in ``section_chord_pairs`` (voice leading
    resets at each section's own start, matching how a lead sheet presents
    distinct sections rather than treating the whole form as one unbroken
    phrase) -- the UI renders each under its own heading."""
    from chord_navigation_notation import build_connected_piano_voicings
    from piano_grand_staff import (
        grand_staff_abc,
        hands_for_scale,
        hands_for_voicing,
        scale_motion_for,
    )

    level = _DIFFICULTY_TO_LEVEL.get(difficulty, "Intermediate")
    mode = str(exercise_mode or "auto").strip().lower()
    sections_out: list[dict[str, Any]] = []
    all_chords: list[str] = []
    all_staff_lines: list[str] = []
    plans: list[str] = []
    for sec_name, sec_chords in section_chord_pairs:
        use = list(sec_chords) or ["C"]
        bars: list[list[list[int]]] = []
        hit_lengths: list[list[float]] = []      # filled when the hits have their own rhythm (Auto comping)

        if mode in ("scales", "arpeggios"):
            # Both read their pitches from the shared exercise engine, so the harmony is
            # the same one the wind instruments get - only the two-hand realization here
            # is piano-specific.
            from notation_exercise_patterns import build_exercise_midis

            # instrument_register("Piano") is a low left-hand range, which would put the
            # whole exercise below middle C and leave the treble staff a bar of rests.
            # A two-handed study is written for the RIGHT hand, with the left derived
            # below it, so the generated line belongs in the right hand's register - one
            # octave of it for a beginner, two for the levels whose patterns need the room.
            from piano_grand_staff import left_hand_octaves, piano_exercise_register

            _low, _high = piano_exercise_register(level)
            per_bar, plan = build_exercise_midis(
                use, level=level, instrument="Piano", key_center=display_key,
                focus=focus, mode=mode, low=_low, high=_high,
            )
            plans.extend(plan)
            # Decided once for the whole section: the left hand must not change octave
            # between bars of one study.
            apart = left_hand_octaves([m for bar in per_bar for m in bar])
            motion = scale_motion_for(level, focus) if mode == "scales" else "parallel"
            for bar_i, line in enumerate(per_bar):
                if mode == "scales":
                    # Contrary motion walks the left hand down the same scale the right
                    # hand is climbing, so it needs to know which scale that is. The answer
                    # comes from the shared selector, not from inverting the line.
                    from notation_exercise_patterns import scale_pcs as _scale_pcs

                    _chord = use[bar_i] if bar_i < len(use) else use[-1]
                    # Two chords in the bar: the left hand follows the right in octaves, because one
                    # scale walked the other way would run through the first chord under the second.
                    _split = "|" in str(_chord)
                    bars.append(
                        hands_for_scale(
                            line, motion="parallel" if _split and motion == "contrary" else motion,
                            octaves_apart=apart,
                            scale_pcs=_scale_pcs(_chord, display_key or "C"),
                        )
                    )
                else:
                    # Arpeggios: the right hand breaks the chord and the left answers
                    # below it, at the same distance the scales use so a two-octave
                    # arpeggio does not write the left hand above the bass staff.
                    # How much it answers is the left hand's job for this
                    # focus - the same roles the Auto voicings use, so one focus means one
                    # thing across the piano's three modes rather than two unrelated ideas.
                    from piano_grand_staff import (
                        LH_OCTAVE,
                        LH_ROOT,
                        left_hand_role,
                    )

                    role = left_hand_role(level, focus)
                    if role == LH_ROOT:
                        # Keep the left hand out of the way: the foundation on the downbeat
                        # only, so the right hand's line is the exercise.
                        answers = lambda i: i == 0
                    elif role == LH_OCTAVE:
                        answers = lambda i: True       # both hands all the way down
                    else:
                        answers = lambda i: i % 2 == 0  # alternate notes
                    bars.append([
                        ([m - 12 * apart, m] if answers(i) else [m])
                        for i, m in enumerate(line)
                    ])
        else:
            voicings = build_connected_piano_voicings(
                use, level=level, focus=focus, groove_style=groove_style
            )
            by_measure: dict[int, list[list[int]]] = {}
            lengths: dict[int, list[float]] = {}
            for v in voicings:
                lengths.setdefault(v.measure, []).append(float(v.duration_beats))
                # Keep the hands as assigned; merging them would hand the re-split at
                # middle C back the decision the roles just made.
                hands = hands_for_voicing(list(v.midis), v.chord, level=level, focus=focus)
                by_measure.setdefault(v.measure, []).append(hands)
            bars = [by_measure.get(i, [[]]) for i in range(len(use))]
            hit_lengths = [lengths.get(i, []) for i in range(len(use))]
            all_staff_lines.extend(
                f"Bar {v.measure + 1}  {v.chord}:  {' '.join(v.pitches)}" for v in voicings
            )

        abc = grand_staff_abc(
            bars, key=display_key, meter=NOTATION_METER, bpm=bpm,
            title=sec_name, chords=use, durations=hit_lengths,
        )
        sections_out.append({"name": sec_name, "abc": abc.strip(), "chord_labels": " | ".join(use)})
        all_chords.extend(use)

    combined_abc = (sections_out[0]["abc"] if len(sections_out) == 1 else "\n\n".join(s["abc"] for s in sections_out))
    return NotationResult(
        format="abc",
        title=f"{song_title} — {section} — Piano",
        chord_labels=" | ".join(all_chords),
        rhythm_counts=(
            _exercise_rhythm_counts(level, plans)
            if plans
            else f"{level} connected voicings with comping rhythm"
        ),
        body="\n".join(all_staff_lines),
        html="",
        abc=combined_abc,
        num_lines=len(all_chords),
        instrument="Piano",
        section=section,
        focus="chord navigation",
        difficulty=difficulty,
        sections=sections_out,
    )


def _exercise_rhythm_counts(level: str, plans: list[str]) -> str:
    """What this exercise drills, for the caption above the staff."""
    if plans:
        try:
            from notation_exercise_patterns import exercise_summary

            summary = exercise_summary(plans)
            if summary:
                return f"{level} technical exercise — {summary}"
        except ImportError:
            pass
    return f"{level} connected chord-tone line"


def _build_arpeggio_line(
    *,
    section_chord_pairs: list[tuple[str, list[str]]],
    display_key: str,
    difficulty: str,
    section: str,
    song_title: str,
    instrument: str,
    bpm: int,
    focus: str = "",
    groove_style: str = "",
    exercise_mode: str = "auto",
    register_instrument: str = "",
) -> NotationResult:
    """A single connected chord-tone line through *chords* for wind/vocal/
    generic instruments -- each chord's tones realized nearest the previous
    note (voice leading) rather than independent fixed-octave arpeggios, and
    kept inside *instrument*'s own playable written register (see
    ``chord_navigation_notation.instrument_register``). See
    chord_navigation_notation.py.

    One ABC string per section in ``section_chord_pairs``, same rationale
    as the piano voicings above."""
    from chord_navigation_notation import (
        arpeggio_events_to_melody_dicts,
        build_connected_arpeggio_line,
    )
    from composition_melody_notation import build_abc_from_melody_events

    level = _DIFFICULTY_TO_LEVEL.get(difficulty, "Intermediate")
    clef = "bass" if "bass" in (instrument or "").lower() else "treble"
    sections_out: list[dict[str, Any]] = []
    all_chords: list[str] = []
    all_staff_lines: list[str] = []
    exercise_plans: list[str] = []
    for sec_name, sec_chords in section_chord_pairs:
        use = list(sec_chords) or ["C"]
        # Technical-exercise motion (arpeggios and scales up and down, thirds, fourths, voice
        # leading). Practice Melody keeps its own phrasing - this is the exercise builder.
        exercise_plan: list[str] = []
        events = []
        try:
            from notation_exercise_patterns import build_exercise_events

            events, exercise_plan = build_exercise_events(
                use, level=level, instrument=instrument, key_center=display_key,
                focus=focus, mode=exercise_mode,
                register_instrument=register_instrument,
            )
        except Exception:
            events = []
        if not events:
            events = build_connected_arpeggio_line(
                use, level=level, instrument=register_instrument or instrument,
                focus=focus, groove_style=groove_style,
            )
        exercise_plans.extend(exercise_plan)
        dicts = arpeggio_events_to_melody_dicts(events)
        abc = build_abc_from_melody_events(
            dicts,
            key=display_key,
            meter=NOTATION_METER,
            bpm=bpm,
            title=sec_name,
            chords=use,
            clef=clef,
            octave_shift=PRACTICE_ABC_OCTAVE_SHIFT,
            musical_spelling=True,
        )
        sections_out.append({"name": sec_name, "abc": abc.strip(), "chord_labels": " | ".join(use)})
        all_chords.extend(use)
        for m_idx, chord in enumerate(use):
            measure_events = [e for e in events if e.measure == m_idx]
            tones = " ".join(e.pitch for e in measure_events if not e.is_rest and e.pitch)
            all_staff_lines.append(f"Bar {m_idx + 1}  {chord}:  {tones}")

    combined_abc = (sections_out[0]["abc"] if len(sections_out) == 1 else "\n\n".join(s["abc"] for s in sections_out))
    return NotationResult(
        format="abc",
        title=f"{song_title} — {section} — {instrument}",
        chord_labels=" | ".join(all_chords),
        rhythm_counts=_exercise_rhythm_counts(level, exercise_plans),
        body="\n".join(all_staff_lines),
        html="",
        abc=combined_abc,
        num_lines=len(all_chords),
        instrument=instrument,
        section=section,
        focus="chord navigation",
        difficulty=difficulty,
        sections=sections_out,
    )


def _build_bass_line(
    *,
    section_chord_pairs: list[tuple[str, list[str]]],
    display_key: str,
    difficulty: str,
    groove_style: str,
    section: str,
    song_title: str,
    bpm: int,
    focus: str = "",
) -> NotationResult:
    """An actual bass-line study (roots/fifths -> passing/approach tones ->
    walking/latin/ballad-style connected line, by level and by the song's
    own resolved groove) -- not the wind arpeggio engine rendered in bass
    clef. See ``chord_navigation_notation.build_bass_line``."""
    from chord_navigation_notation import (
        arpeggio_events_to_melody_dicts,
        bass_groove_style,
        build_bass_line,
    )
    from composition_melody_notation import build_abc_from_melody_events

    level = _DIFFICULTY_TO_LEVEL.get(difficulty, "Intermediate")
    style = bass_groove_style(groove_style)
    sections_out: list[dict[str, Any]] = []
    all_chords: list[str] = []
    all_staff_lines: list[str] = []
    for sec_name, sec_chords in section_chord_pairs:
        use = list(sec_chords) or ["C"]
        events = build_bass_line(use, level=level, groove_style=groove_style, focus=focus)
        dicts = arpeggio_events_to_melody_dicts(events)
        abc = build_abc_from_melody_events(
            dicts,
            key=display_key,
            meter=NOTATION_METER,
            bpm=bpm,
            title=sec_name,
            chords=use,
            clef="bass",
            octave_shift=PRACTICE_ABC_OCTAVE_SHIFT,
            musical_spelling=True,
        )
        sections_out.append({"name": sec_name, "abc": abc.strip(), "chord_labels": " | ".join(use)})
        all_chords.extend(use)
        for m_idx, chord in enumerate(use):
            measure_events = [e for e in events if e.measure == m_idx]
            tones = " ".join(e.pitch for e in measure_events if not e.is_rest and e.pitch)
            all_staff_lines.append(f"Bar {m_idx + 1}  {chord}:  {tones}")

    combined_abc = (sections_out[0]["abc"] if len(sections_out) == 1 else "\n\n".join(s["abc"] for s in sections_out))
    return NotationResult(
        format="abc",
        title=f"{song_title} — {section} — Bass",
        chord_labels=" | ".join(all_chords),
        rhythm_counts=f"{level} {style} bass line",
        body="\n".join(all_staff_lines),
        html="",
        abc=combined_abc,
        num_lines=len(all_chords),
        instrument="Bass",
        section=section,
        focus="bass line",
        difficulty=difficulty,
        sections=sections_out,
    )


# Which instruments the Scales / Arpeggios choice actually reaches. Guitar renders TAB,
# Piano renders connected voicings and Bass renders a walking line - three builders that
# predate the exercise modes and have their own musical logic. Offering a mode that
# silently does nothing is worse than saying so, which is what this answers.
def notation_builder_kind(instrument: str) -> str:
    """Which builder an instrument's notation comes from: guitar, piano, bass or line.

    This is the single statement of that precedence. ``generate_practice_notation`` used to
    decide it inline while ``exercise_mode_supported`` decided it again separately, and the
    two could disagree - they did: an instrument matching both "bass" and "guitar" routed to
    the guitar builder but was declared a bass, so the selector claimed to do nothing while
    actually changing the output. One function cannot contradict itself.
    """
    inst = str(instrument or "").lower()
    if "guitar" in inst:
        return "guitar"
    if "piano" in inst or "keyboard" in inst:
        return "piano"
    if "bass" in inst:
        return "bass"
    return "line"


# Builders that do not yet answer to the Scales / Arpeggios choice, and what they render
# instead. Guitar and piano were here until each grew a real exercise path: guitar via
# guitar_exercise_tab (absolute pitches on the fretboard) and piano via piano_grand_staff
# (two staves, hands with roles). Bass still comps a walking line, so it is declared
# honestly rather than offered a selector that does nothing.
EXERCISE_MODE_BUILDERS: dict[str, str] = {
    "bass": "a walking bass line",
}


def exercise_mode_supported(instrument: str) -> bool:
    """True when Scales / Arpeggios changes what this instrument is given."""
    return notation_builder_kind(instrument) not in EXERCISE_MODE_BUILDERS


def exercise_mode_unsupported_reason(instrument: str) -> str:
    """Why the choice does nothing here, in the musician's terms. "" when it does work."""
    what = EXERCISE_MODE_BUILDERS.get(notation_builder_kind(instrument))
    if not what:
        return ""
    return (
        f"Scales and Arpeggios do not apply to {str(instrument).strip()} yet - "
        f"its notation is {what}."
    )


def generate_practice_notation(
    *,
    song_title: str,
    artist: str,
    display_key: str,
    original_key: str,
    bpm: int,
    groove_style: str,
    instrument: str,
    focus: str,
    section_focus: str | None,
    sections: dict[str, list[str]],
    guitar_tabs: dict[str, str] | None = None,
    difficulty: str = "medium",
    exercise_mode: str = "auto",
    register_instrument: str = "",
) -> NotationResult:
    diff = (difficulty or "medium").lower()
    if diff not in ("easy", "medium", "advanced"):
        diff = "medium"

    view = practice_display_sections(sections, section_focus)
    active = practice_active_section_name(section_focus, sections)
    is_full = practice_is_full_song(section_focus)
    section_label = "Full Song" if is_full else (active or "Section")
    if is_full:
        # Full Song must show each musically unique section once, in
        # first-appearance/form order -- not a literal repeat for every
        # time that section recurs in the form (A -> A -> B -> A should
        # read as A, B, not A, A, B, A). "Unique" is the section's own
        # chord content, the same canonical-identity test
        # practice_melody_generator.py already uses to decide whether a
        # repeated section needs fresh material or can reuse the earlier
        # one's -- not label similarity, so two differently-named sections
        # that happen to share a generic label pattern are never merged
        # unless their harmony is actually identical. Sections stay
        # SEPARATE here (not flattened into one chord list) so each one
        # renders under its own heading as its own notation system(s).
        seen_chord_keys: set[tuple[str, ...]] = set()
        section_chord_pairs: list[tuple[str, list[str]]] = []
        for sec_name, chs in view.items():
            chs = chs or []
            key = tuple(chs)
            if not chs or key in seen_chord_keys:
                continue
            seen_chord_keys.add(key)
            section_chord_pairs.append((sec_name, list(chs)))
    else:
        section_chord_pairs = [(active or section_label, list(view.get(active or "", []) or []))]
    if not any(chs for _name, chs in section_chord_pairs):
        section_chord_pairs = [(section_label, ["C"])]

    # A lone ``X:w`` cell (``C:4``) is just chord X; never let the weight leak
    # into the notation text. Pipe splits/pushes are left exactly as before.
    from chord_subdivisions import bare_chord_token as _bare_chord_token

    section_chord_pairs = [
        (_n, [_bare_chord_token(_c) for _c in _chs]) for _n, _chs in section_chord_pairs
    ]

    tabs = song_guitar_tabs_for_key(guitar_tabs, original_key, display_key)
    kind = notation_builder_kind(instrument)

    if kind == "guitar":
        return _build_guitar_tab(
            section_chord_pairs=section_chord_pairs,
            guitar_tabs=tabs,
            focus=focus,
            groove=groove_style,
            difficulty=diff,
            section=section_label,
            song_title=song_title,
            bpm=bpm,
            display_key=display_key,
            exercise_mode=exercise_mode,
        )
    if kind == "piano":
        return _build_piano_voicings(
            section_chord_pairs=section_chord_pairs,
            display_key=display_key,
            difficulty=diff,
            section=section_label,
            song_title=song_title,
            bpm=bpm,
            focus=focus,
            groove_style=groove_style,
            exercise_mode=exercise_mode,
        )
    if kind == "bass":
        return _build_bass_line(
            section_chord_pairs=section_chord_pairs,
            display_key=display_key,
            difficulty=diff,
            groove_style=groove_style,
            focus=focus,
            section=section_label,
            song_title=song_title,
            bpm=bpm,
        )
    return _build_arpeggio_line(
        section_chord_pairs=section_chord_pairs,
        display_key=display_key,
        difficulty=diff,
        section=section_label,
        song_title=song_title,
        instrument=instrument,
        bpm=bpm,
        focus=focus,
        groove_style=groove_style,
        exercise_mode=exercise_mode,
        register_instrument=register_instrument,
    )


def notation_tab_html(result: NotationResult) -> str:
    if result.html:
        return f"""
<div class="notation-output notation-tab">
  <div class="notation-title">{html.escape(result.title)}</div>
  {result.html}
</div>
""".strip()
    body = html.escape(result.body)
    return f"""
<div class="notation-output notation-tab">
  <div class="notation-title">{html.escape(result.title)}</div>
  <pre class="notation-tab-pre">{body}</pre>
</div>
""".strip()
