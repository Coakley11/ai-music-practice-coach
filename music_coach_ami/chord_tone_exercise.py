"""Chord-tone exercises over a song section (AMI M3, owner 2026-12-13).

An EXERCISE is a systematic pattern for one skill, not an improvisation: "an exercise over the bridge" (arpeggios through the
changes), "using the roots and fifths of every chord", "thirds and sevenths" / "guide tones", "chord tones". The pattern is applied
to every chord of the chart's real timeline - a chord that starts in the middle of a bar gets its own pattern from its own beat -
and each chord is entered from the nearest note of the pattern to the previous chord (voice leading), so the hand never jumps
around for no reason. Warm-ups stay with the warm-up planner; licks and improvisations stay with their own generators.
"""

from __future__ import annotations

import re
from typing import Any, Sequence

_VERBS = re.compile(r"\b(?:give|write|show|make|create|build|generate|play)\b", re.I)
_EXERCISE = re.compile(r"\b(?:exercises?|drills?|etudes?|études?)\b", re.I)
_NOT_MINE = re.compile(r"\bcomposition\b|\bmy\s+(?:song|tune|melody)\b|\bwarm[\s-]*ups?\b|\bwarmups?\b|\broutine\b|\bminutes?\b|\blick\b|\bimprovis\w*\b|\bsolo\b|\bmelody\b|"
                       r"\bscale\s+pattern\b|\buploaded\b|\brecording\b|\bmission\b|\binterval\b|\blong\s+tones?\b|\btongu\w*\b|"
                       r"\bfinger\w*\b|\bbreath\w*\b|\boverton\w*\b|\bvibrato\b|\bbend\w*\b|\barticulat\w*\b|\bstaccato\b|\blegato\b", re.I)
_WHERE = re.compile(r"\bover\s+(?:the\s+)?(?:\w+\s+){0,2}(?:section|bridge|head|verse|chorus|changes|chords|part\s+\w|[a-d]\d?\b)|"
                    r"\bover\s+(?:the\s+)?(?:bridge|verse|chorus|head|intro|outro|a\s+section|b\s+section)\b|"
                    r"\b(?:each|every)\s+chord\b|\bthrough\s+the\s+changes\b", re.I)
# a named song section (not "chords"): what a guide-tone exercise must point at to be claimed here
_SECTION = re.compile(r"\bover\s+(?:the\s+)?(?:\w+\s+){0,2}(?:section|bridge|head|verse|chorus|part\s+\w|[a-d]\d?)\b|"
                      r"\b(?:the|this)\s+(?:bridge|chorus|verse|head)\b", re.I)
_SPAN = re.compile(r"\bnext\b|\bthese\b|\b(?:two|three|four|\d)\s+chords?\b|\bover\s+(?:an?\s+)?[A-G][#b]?(?:m(?:aj)?|dim|aug|sus|\d)", re.I)
PATTERNS = {
    "root_fifth": (("R", "5"), "roots and fifths"),
    "guide_tones": (("3", "7"), "thirds and sevenths (guide tones)"),
    "arpeggio": (("R", "3", "5", "7"), "arpeggios (root, third, fifth, seventh)"),
    "roots": (("R",), "roots"),
    "thirds": (("3",), "thirds"),
}


def detect(question: str) -> dict[str, Any] | None:
    """{"pattern": ...} for a chord-tone exercise request over a song's changes, else None."""
    q = str(question or "")
    if not (_VERBS.search(q) and _EXERCISE.search(q)) or _NOT_MINE.search(q):
        return None
    low = q.lower()
    if re.search(r"\broots?\b.*\bfifths?\b|\bfifths?\b.*\broots?\b|\b1\s*(?:and|&|-)\s*5\b", low):
        pattern = "root_fifth"
    elif re.search(r"\bguide[\s-]*tones?\b|\bthirds?\b|\b3rds?\b|\bsevenths?\b|\b7ths?\b", low):
        # Owner 2026-12-13 (guide-tone decision): a guide-tone EXERCISE over a song SECTION is real notation over that section's
        # chords, not the 10-minute warm-up. A warm-up / routine / minutes wording stays the warm-up engine's (_NOT_MINE above),
        # and a span ("the next two chords", "these chords", "over Dm7 to G7") stays the span guide-tone engine's.
        if not _SECTION.search(q) or _SPAN.search(q):
            return None
        pattern = "guide_tones"
    elif re.search(r"\barpeggi\w*\b|\bchord[\s-]*tones?\b", low):
        pattern = "arpeggio"
    elif re.search(r"\b(?:just|only)\s+(?:the\s+)?roots?\b", low):
        pattern = "roots"
    elif _WHERE.search(q):
        pattern = "arpeggio"
    else:
        return None
    if not (_WHERE.search(q) or re.search(r"\b(?:each|every|all)\s+(?:the\s+)?chords?\b|\bthis\s+song\b|\bthe\s+song\b", low)):
        return None
    return {"pattern": pattern, "degrees": PATTERNS[pattern][0], "label": PATTERNS[pattern][1]}


def _pc(name: str) -> int:
    from music_theory import pitch_class_from_spelled_note

    return int(pitch_class_from_spelled_note(name)) % 12


def _degree_names(chord: str, reference_key: str) -> dict[str, str]:
    """Degree -> spelled note from the chord's own formula (a sus chord has no third; a triad has no seventh)."""
    from music_coach_ami.melodic_motion import chord_vocabulary

    tones = [t for t in (chord_vocabulary(chord, reference_key=reference_key).get("chord_tones") or []) if t]
    out = {}
    for deg, i in (("R", 0), ("3", 1), ("5", 2), ("7", 3)):
        if i < len(tones) and not (deg == "3" and "sus" in chord.lower()):
            out[deg] = tones[i]
    return out


def _rhythm(level: str, pattern: str, beats: float) -> list[tuple[float, str]]:
    """Note slots (offset within the chord, duration) for a chord lasting ``beats``."""
    lvl = str(level or "").lower()
    if pattern == "guide_tones":
        unit, dur = (2.0, "half") if beats >= 4 or "begin" in lvl else (1.0, "quarter")
    elif "begin" in lvl or pattern in ("root_fifth", "roots", "thirds"):
        unit, dur = 1.0, "quarter"
    else:
        unit, dur = 0.5, "eighth"
    n = max(1, int(round(beats / unit)))
    return [(k * unit, dur) for k in range(n)]


def generate(bar_slots: Sequence[str], *, pattern: str, reference_key: str, level: str, low: int, high: int,
             meter: str = "4/4") -> list[dict[str, Any]]:
    """Events (the dict form the line generators use) for the pattern over every chord of ``bar_slots``."""
    from chord_subdivisions import parse_subdivisions, is_subdivided_bar
    from music_coach_ami.musical_line_placement import octave_for_midi

    bpb = 4.0 if str(meter or "4/4") == "4/4" else 3.0
    low, high = int(low), int(high)
    if high - low < 12:                       # a window too small (or inverted) for a chord's pattern: centre an octave and a half
        mid = (low + high) // 2 if high >= low else 64
        low, high = mid - 9, mid + 9
    degrees = PATTERNS[pattern][0]
    events: list[dict[str, Any]] = []
    prev: int | None = None
    direction = 1
    for bar, token in enumerate(bar_slots):
        tok = str(token)
        parts: list[tuple[str, float, float]] = []
        if is_subdivided_bar(tok):
            beat = 0.0
            for p in parse_subdivisions(tok):
                length = float(getattr(p, "beats", 0) or 0) or bpb / max(1, len(parse_subdivisions(tok)))
                parts.append((p.chord, beat, length))
                beat += length
        else:
            from music_coach_ami.melodic_motion import _active_chord_at_beat

            parts.append((_active_chord_at_beat(tok, 0.0, beats_per_bar=bpb), 0.0, bpb))
        for chord, start, length in parts:
            names = _degree_names(chord, reference_key)
            use = [d for d in degrees if d in names] or ["R"]
            slots = _rhythm(level, pattern, length)
            seq = _pattern_pitches([_pc(names[d]) for d in use], len(slots), pattern, prev, direction, low, high)
            for (off, dur), m in zip(slots, seq):
                name = next((names[d] for d in use if _pc(names[d]) == m % 12), None)
                if name is None:
                    from music_theory import spell_note_in_key

                    name = str(spell_note_in_key(m % 12, chord) or "C")
                events.append({"spelled": name, "octave": octave_for_midi(name, m), "midi": m, "pitch_class": m % 12, "duration": dur,
                               "bar_index": bar, "beat": float(start + off), "chord": chord, "tone_role": "chord_tone"})
            prev = seq[-1]
            direction = -1 if prev > (low + high) / 2 else 1
    if pattern == "guide_tones" and events:
        _voice_lead_guide_tones(events, reference_key, low, high)
    return events


def _voice_lead_guide_tones(events: list[dict[str, Any]], reference_key: str, low: int, high: int) -> None:
    """Re-choose the guide-tone line as a whole (owner 2026-12-13: "connect them using smooth voice leading"): every note stays its
    chord's third or seventh, both are played under a chord that has both, a common tone may be HELD across a chord change, and the
    sum of the moves is the smallest the range allows - so a seventh resolves down a half step to the next chord's third instead of
    the line jumping to restart each chord on its third. Rhythm and chords are unchanged. In place."""
    from music_coach_ami.musical_line_placement import octave_for_midi

    inf = float("inf")
    centre = (low + high) / 2.0
    names = [{_pc(n): n for d, n in _degree_names(e["chord"], reference_key).items() if d in ("3", "7")} for e in events]
    cands = [[m for m in range(low, high + 1) if m % 12 in nm] or [int(e["midi"])] for e, nm in zip(events, names)]
    best: list[dict[int, tuple[float, int | None]]] = [{m: (0.04 * abs(m - centre), None) for m in cands[0]}]
    for k in range(1, len(events)):
        same = events[k]["chord"] == events[k - 1]["chord"]
        single = len(names[k]) < 2
        layer: dict[int, tuple[float, int | None]] = {}
        for m in cands[k]:
            bc, bp = inf, None
            for p, (pc_cost, _) in best[k - 1].items():
                d = abs(m - p)
                if same and not single and m % 12 == p % 12:
                    continue                                   # under one chord: third AND seventh, not one of them twice
                c = 0.3 if d == 0 else (d if d <= 2 else 1.2 * d + (10.0 if d > 7 else 0.0))
                if pc_cost + c < bc:
                    bc, bp = pc_cost + c, p
            if bp is not None:
                layer[m] = (bc + 0.04 * abs(m - centre), bp)
        if not layer:                                          # no legal continuation (should not happen): keep the greedy line
            return
        best.append(layer)
    m = min(best[-1], key=lambda x: best[-1][x][0])
    chosen = [0] * len(events)
    for k in range(len(events) - 1, -1, -1):
        chosen[k] = m
        m = best[k][m][1] if best[k][m][1] is not None else m
    for e, nm, mid in zip(events, names, chosen):
        name = nm.get(mid % 12) or e["spelled"]
        e.update({"spelled": name, "octave": octave_for_midi(name, mid), "midi": mid, "pitch_class": mid % 12})


def _stack(pcs: list[int], start: int, count: int, direction: int) -> list[int]:
    """``count`` notes from ``start`` through the chord's pitch classes in order, each the next one up (or down)."""
    out = [start]
    order = pcs if direction > 0 else [pcs[0]] + list(reversed(pcs[1:]))
    k = 1
    while len(out) < count:
        pc = order[k % len(order)]
        cur = out[-1] + direction
        while cur % 12 != pc:
            cur += direction
        out.append(cur)
        k += 1
    return out


def _pattern_pitches(pcs: list[int], n: int, pattern: str, prev: int | None, direction: int, low: int, high: int) -> list[int]:
    """The chord's notes for ``n`` slots. Arpeggio: up through the chord and back down (or the mirror image), entered on the root
    nearest the previous chord's last note. Roots and fifths: root, fifth, root, fifth. Guide tones: third then seventh, each at
    the octave nearest the note before (so a seventh falls a half step to the next chord's third)."""
    ref = prev if prev is not None else (low + high) // 2 - 3
    if pattern == "arpeggio" and len(pcs) > 1:
        best = None
        for span_up, d in [(min(n, len(pcs) + 1), direction), (min(n, len(pcs) + 1), -direction),
                           (min(n, len(pcs)), direction), (min(n, len(pcs)), -direction)]:
            if best is not None:
                break
            for root in (m for m in range(low - 12, high + 13) if m % 12 == pcs[0]):
                run = _stack(pcs, root, span_up, d)
                # up the run and back, bouncing (never restarting on the same note)
                walk = list(range(len(run))) + list(range(len(run) - 2, 0, -1)) if len(run) > 1 else [0]
                seq = [run[walk[k % len(walk)]] for k in range(n)]
                if min(seq) < low or max(seq) > high:
                    continue
                score = (abs(seq[0] - ref), 0)
                if best is None or score < best[0]:
                    best = (score, seq)
        if best:
            return best[1]
    if pattern == "root_fifth" and len(pcs) > 1:
        root = _nearest(pcs[0], ref, low, high)
        # the fifth above or below the root - whichever keeps the line nearer the middle of the range, so the next chord's root is
        # never stranded beyond the edge
        near = sorted((m for m in range(low, high + 1) if m % 12 == pcs[1] and abs(m - root) <= 7), key=lambda m: abs(m - (low + high) / 2))
        fifth = near[0] if near else root
        return [root if k % 2 == 0 else fifth for k in range(n)]
    out: list[int] = []
    cur = ref
    for k in range(n):
        cur = _nearest(pcs[k % len(pcs)], cur, low, high)
        out.append(cur)
    return out


def _nearest(pc: int, prev: int | None, low: int, high: int) -> int:
    cands = [m for m in range(low, high + 1) if m % 12 == pc]
    if not cands:
        return low
    ref = prev if prev is not None else (low + high) // 2 - 3
    return min(cands, key=lambda m: (abs(m - ref), m))


def _next_in_direction(cur: int, pc: int, direction: int, low: int, high: int) -> int | None:
    rng = range(cur + 1, high + 1) if direction > 0 else range(cur - 1, low - 1, -1)
    for m in rng:
        if m % 12 == pc:
            return m
    return None
