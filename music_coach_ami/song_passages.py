"""Exact chord passages inside a verified song chart (AMI phase 2, Stage C2).

The chart AMI reads is ``{section: [one token per bar]}`` (already in the Practice Key). A token may split its bar: ``"Cm7|F7"`` is two
equal halves, ``"C:3|G:1"`` gives each chord its beats. This module turns that into a beat-exact timeline and finds ii-V-I progressions
in it - by root motion (up a fourth, up a fourth) and chord quality, never by assumption - so an exercise and the Backing loop can be
built over exactly those bars.

Boundaries are whole measures (Backing's arrangement is built a bar at a time): the passage starts at the bar where the ii's last
portion sounds (``Cm7`` held for bars 5-8 with ``F7`` on bar 8 beat 3 gives a passage starting at bar 8) and ends with the bar where
the I arrives. The exact beats of each chord inside the passage are reported alongside, so nothing is approximated silently.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

_ROOT = re.compile(r"^([A-G](?:#|b)?)(.*)$")
_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
II_V_I = re.compile(r"\b(?:ii|2|two)\s*[-–—/ ]\s*(?:v|5|five)7?\s*[-–—/ ]\s*(?:i|1|one)\b", re.I)


@dataclass(frozen=True)
class Segment:
    section: str
    bar: int                 # 1-based bar within the section
    beat: Fraction           # 0-based beat offset inside the bar
    beats: Fraction          # duration in beats
    chord: str


@dataclass
class Passage:
    section: str
    first_bar: int           # 1-based, inclusive
    last_bar: int            # 1-based, inclusive
    tokens: list[str]        # the chart's own bar tokens for those bars (what Backing plays)
    progression: list[dict[str, Any]] = field(default_factory=list)   # ii, V, I with bar / beat / beats
    minor: bool = False
    label: str = ""

    def describe(self) -> str:
        parts = [f"{p['chord']} (bar {p['bar']}" + (f" beat {p['beat'] + 1:g}" if p["beat"] else "") + f", {p['beats']:g} beat{'s' if p['beats'] != 1 else ''})"
                 for p in self.progression]
        return " → ".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return {"section": self.section, "first_bar": self.first_bar, "last_bar": self.last_bar, "tokens": list(self.tokens),
                "progression": list(self.progression), "minor": self.minor, "label": self.label}


def _pc(name: str) -> int:
    return (_PC[name[0].upper()] + name[1:].count("#") - name[1:].count("b")) % 12


def _parts(chord: str) -> tuple[int, str] | None:
    m = _ROOT.match(str(chord or "").strip().split("/")[0])
    if not m:
        return None
    return _pc(m.group(1)), m.group(2)


def quality(chord: str) -> str:
    """minor7 | halfdim | dominant | major | minor | other."""
    p = _parts(chord)
    if p is None:
        return "other"
    q = p[1].replace("ø", "m7b5").replace("min", "m").replace("-", "m")
    low = q.lower()
    if "m7b5" in low or "dim" in low or "°" in q:
        return "halfdim" if "7" in low or "ø" in chord else "other"
    if low.startswith("maj") or low.startswith("ma7") or q.startswith("M7") or low.startswith("Δ") or low in ("", "6", "69", "6/9", "add9", "maj9", "maj13"):
        return "major"
    if low.startswith("m"):
        return "minor7" if re.search(r"(?:7|9|11|13)", low) else "minor"
    if re.match(r"(?:7|9|11|13)", low) or "alt" in low or low.startswith("7"):
        return "dominant"
    return "other"


def parse_bar(token: str, beats_per_bar: int = 4) -> list[tuple[str, Fraction, Fraction]]:
    """``(chord, beat_offset, beats)`` for one bar token. ``"Cm7|F7"`` = equal halves; ``"C:3|G:1"`` = explicit beats."""
    raw = str(token or "").strip()
    if not raw or raw in ("%", "-"):
        return []
    cells = [c.strip() for c in raw.split("|") if c.strip()]
    explicit = [re.match(r"^(.*?):(\d+(?:\.\d+)?)p?$", c) for c in cells]
    if all(explicit):
        spans = [(m.group(1).strip(), Fraction(m.group(2)).limit_denominator(8)) for m in explicit]
    else:
        each = Fraction(beats_per_bar, len(cells))
        spans = [(c.split(":")[0].strip(), each) for c in cells]
    out, at = [], Fraction(0)
    for chord, beats in spans:
        out.append((chord, at, beats))
        at += beats
    return out


def timeline(sections: dict[str, list[str]], order: list[str] | None = None, *, beats_per_bar: int = 4) -> list[Segment]:
    names = [n for n in (order or list(sections)) if n in sections]
    out: list[Segment] = []
    for name in names:
        prev: str | None = None
        for i, token in enumerate(sections.get(name) or []):
            cells = parse_bar(token, beats_per_bar)
            if not cells and prev is not None:                       # "%" repeats the previous bar's chord
                cells = [(prev, Fraction(0), Fraction(beats_per_bar))]
            for chord, beat, beats in cells:
                out.append(Segment(name, i + 1, beat, beats, chord))
                prev = chord
    return out


def _merged(segments: list[Segment]) -> list[dict[str, Any]]:
    """Consecutive segments of the same chord in the same section become one harmonic event (start, last bar, total beats)."""
    events: list[dict[str, Any]] = []
    for s in segments:
        if events and events[-1]["chord"] == s.chord and events[-1]["section"] == s.section:
            events[-1]["last_bar"] = s.bar
            events[-1]["beats"] += s.beats
            events[-1]["last_bar_beat"] = s.beat
            events[-1]["last_bar_beats"] = s.beats
            continue
        events.append({"chord": s.chord, "section": s.section, "bar": s.bar, "beat": s.beat, "beats": s.beats, "last_bar": s.bar,
                       "last_bar_beat": s.beat, "last_bar_beats": s.beats})
    return events


def find_ii_v_i(sections: dict[str, list[str]], order: list[str] | None = None, *, beats_per_bar: int = 4) -> list[Passage]:
    """Every ii-V-I (major) and ii-V-i (minor, half-diminished ii) in chart order, as whole-measure passages."""
    events = _merged(timeline(sections, order, beats_per_bar=beats_per_bar))
    found: list[Passage] = []
    for a, b, c in zip(events, events[1:], events[2:]):
        if not (a["section"] == b["section"] == c["section"]):
            continue
        pa, pb, pc_ = _parts(a["chord"]), _parts(b["chord"]), _parts(c["chord"])
        if None in (pa, pb, pc_):
            continue
        if (pb[0] - pa[0]) % 12 != 5 or (pc_[0] - pb[0]) % 12 != 5:
            continue
        qa, qb, qc = quality(a["chord"]), quality(b["chord"]), quality(c["chord"])
        if qb != "dominant":
            continue
        minor = qa == "halfdim" and qc in ("minor", "minor7")
        if not (minor or (qa in ("minor7", "minor") and qc == "major")):
            continue
        first, last = a["last_bar"], c["bar"]
        # ii as heard inside the passage: from the start of its last bar portion
        ii_beat = a["last_bar_beat"] if a["last_bar"] == first else Fraction(0)
        ii_beats = sum((s.beats for s in timeline({a["section"]: sections[a["section"]]}, beats_per_bar=beats_per_bar)
                        if s.bar >= first and s.chord == a["chord"] and (s.bar < b["bar"] or (s.bar == b["bar"] and s.beat < b["beat"]))),
                       Fraction(0))
        i_beats = sum((s.beats for s in timeline({c["section"]: sections[c["section"]]}, beats_per_bar=beats_per_bar)
                       if s.bar == last and s.chord == c["chord"]), Fraction(0))
        prog = [{"role": "ii", "chord": a["chord"], "bar": first, "beat": float(ii_beat), "beats": float(ii_beats)},
                {"role": "V", "chord": b["chord"], "bar": b["bar"], "beat": float(b["beat"]), "beats": float(b["beats"])},
                {"role": "I" if not minor else "i", "chord": c["chord"], "bar": last, "beat": float(c["beat"]), "beats": float(i_beats)}]
        tokens = list(sections[a["section"]][first - 1:last])
        found.append(Passage(a["section"], first, last, tokens, prog, minor,
                             label=f"{a['chord']} – {b['chord']} – {c['chord']} ({a['section']}, bar{'s' if last > first else ''} "
                                   f"{first}{'–' + str(last) if last > first else ''})"))
    return found


_ORDINALS = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2, "fourth": 3, "4th": 3, "last": -1}


def choose(passages: list[Passage], question: str, *, section: str = "") -> tuple[Passage | None, str]:
    """(passage, how it was chosen). A named bar wins, then a named section, then an ordinal, then the first in chart order. Identical
    repeats of a section (Head / Solo Form / Head Out) count once for ordinals."""
    if not passages:
        return None, "none"
    q = str(question or "")
    m = re.search(r"\bbars?\s+(\d+)", q, re.I)
    pool = [p for p in passages if not section or p.section.lower() == section.lower()] or passages
    if m:
        bar = int(m.group(1))
        hit = [p for p in pool if p.first_bar <= bar <= p.last_bar]
        if hit:
            return hit[0], f"bar {bar}"
    distinct: list[Passage] = []
    for p in pool:
        if not any(d.tokens == p.tokens and d.first_bar == p.first_bar for d in distinct):
            distinct.append(p)
    o = re.search(r"\b(first|1st|second|2nd|third|3rd|fourth|4th|last)\b", q, re.I)
    if o:
        idx = _ORDINALS[o.group(1).lower()]
        if -len(distinct) <= idx < len(distinct):
            return distinct[idx], f"{o.group(1).lower()} ii–V–I"
    return pool[0], ("section" if section else "first")


# ------------------------------------------------------------------------------------------------ the line over the passage
def main_chord(token: str, beats_per_bar: int = 4) -> str:
    """The chord holding most of a bar (the first on a tie): what a one-chord-per-bar generator is given for that bar."""
    cells = parse_bar(token, beats_per_bar)
    if not cells:
        return str(token or "").strip()
    return max(cells, key=lambda c: (c[2], -float(c[1])))[0]


def chord_at(tokens: list[str], bar_index: int, beat: float, beats_per_bar: int = 4) -> str:
    """The chord sounding at ``beat`` (0-based) of passage bar ``bar_index`` (0-based)."""
    if not 0 <= bar_index < len(tokens):
        return ""
    current = ""
    for chord, at, _beats in parse_bar(tokens[bar_index], beats_per_bar):
        if float(at) <= float(beat) + 1e-9:
            current = chord
    return current


def fit_line_to_passage(events: Any, tokens: list[str], key: Any, beats_per_bar: int = 4) -> tuple[list[Any], int]:
    """Re-label every event with the chord sounding at its exact beat; a note whose chord changed is refitted to that chord (chord tone
    on the beat, the chord's scale between beats, nearest to the original pitch). Rhythm and contour are the generator's own.
    Returns (events, notes refitted)."""
    from dataclasses import replace

    from music_coach_ami import scale_pattern_harmony as sph
    from music_coach_ami.exercise_song_improv import _allowed, _place, _is_rest, _midi, _strong

    out, refit = [], 0
    for ev in events:
        chord = chord_at(tokens, int(ev.bar_index), float(ev.beat), beats_per_bar) or ev.chord
        if chord == ev.chord or _is_rest(ev):
            out.append(replace(ev, chord=chord))
            continue
        moved = replace(ev, chord=chord)
        pcs = _allowed(moved, key, strong=_strong(moved))
        m0 = _midi(ev)
        if pcs and (m0 % 12) not in pcs:
            cands = [m for m in range(m0 - 6, m0 + 7) if m % 12 in pcs]
            m = min(cands, key=lambda x: (abs(x - m0), x)) if cands else m0
            moved = _place(moved, m, chord, key)
            refit += 1
        out.append(moved)
    return out, refit
