"""Musical revisions of a stored AMI line (AMI M3 B, owner 2026-12-13).

"Make it smoother", "start every chord on its third", "use thirds and sevenths", "only chord tones", "make it more scalar / ascend
through the chords", "simpler" and "more outside" change the NOTES of the current version; the rhythm, bar lines, section and
chords stay exactly as they are (each is a new, undoable version).

All pitch choices go through one dynamic-programming pass (``realize``): every note may only take the pitch classes the request
allows at that point (from the chord sounding at that note's own beat - a chord change in the middle of a bar counts), and among
those the whole line is chosen at once so it moves by step where it can, recovers from any leap, avoids repeated notes and stays
close to the original line so the idea keeps its identity. A line that merely minimises intervals is not the goal: repeated notes
and trills cost more than steps, and the original contour is part of the cost.
"""

from __future__ import annotations

import math
import re
from typing import Any, Callable, Iterable

INF = math.inf
DEGREE_WORDS = {"root": "R", "roots": "R", "third": "3", "thirds": "3", "3rd": "3", "3rds": "3", "fifth": "5", "fifths": "5", "5th": "5",
                "5ths": "5", "seventh": "7", "sevenths": "7", "7th": "7", "7ths": "7"}
DEGREE_NAMES = {"R": "root", "3": "third", "5": "fifth", "7": "seventh"}


def _si():
    from music_coach_ami import exercise_song_improv as si

    return si


def _strong(e: Any) -> bool:
    """Beats 1 and 3 of a 4/4 bar - the beats a line's harmony is heard on (beats 2 and 4 are weak, off-beats weaker)."""
    return float(getattr(e, "beat", 0.0) or 0.0) in (0.0, 2.0)


def _is_sus(chord: str) -> bool:
    return "sus" in str(chord or "").lower()


def degree_pc(chord: str, degree: str) -> int | None:
    """Pitch class of a chord degree from the chord's own formula (minor/major third, seventh as the chord has it); None when the
    chord has no such degree (a sus chord has no third; a triad has no seventh)."""
    if degree == "3" and _is_sus(chord):
        return None
    for pc, role in _si()._chord_roles(chord).items():
        if role == degree:
            return pc
    return None


def scale_pcs(chord: str, key: Any) -> set[int]:
    from music_coach_ami import scale_pattern_harmony as sph

    names = _si()._scale_names(chord, key)
    return {sph.pc_of(n) for n in names} or set(_si()._chord_tones(chord))


def sounding(events: list[Any]) -> list[int]:
    return [i for i, e in enumerate(events) if not _si()._is_rest(e)]


def chord_arrivals(events: list[Any]) -> list[int]:
    """The first note PLAYED under each chord of the timeline: a note whose chord differs from the previous note's (a chord that
    begins during a rest or a held note is entered by the next note that sounds under it)."""
    out, prev = [], None
    for i in sounding(events):
        ch = events[i].chord
        if ch != prev:
            out.append(i)
        prev = ch
    return out


def phrase_starts(events: list[Any]) -> set[int]:
    out, after_rest = set(), True
    for i, e in enumerate(events):
        if _si()._is_rest(e):
            after_rest = True
            continue
        if after_rest:
            out.add(i)
        after_rest = False
    return out


def _step_cost(a: int, b: int, *, direction: int = 0, reset: bool = False, repeat: float = 4.0) -> float:
    if reset:
        return 0.0
    d = b - a
    ad = abs(d)
    if direction:
        if ad == 0:
            return 6.0
        if d * direction > 0:
            return 0.0 if ad <= 2 else 1.5 if ad <= 4 else 6.0
        return 3.0 + ad
    if ad == 0:
        return repeat
    return 0.0 if ad <= 2 else 0.5 if ad <= 4 else 2.2 if ad <= 7 else 5.0 if ad < 12 else 10.0


def realize(events: list[Any], *, lo: int, hi: int, allowed: Callable[[int, Any], set[int]],
            identity: float = 0.25, keep_pc: float = 0.5, strong_chord_tone: float = 0.0, direction: Callable[[int], int] | None = None,
            resets: set[int] | None = None, repeat_cost: float | Callable[[int], float] = 4.0) -> dict[int, int]:
    """Choose a MIDI pitch for every sounding note (index -> midi) by dynamic programming over the whole line."""
    si = _si()
    idx = sounding(events)
    if not idx:
        return {}
    resets = resets or set()
    arrivals = set(chord_arrivals(events))
    cands: list[list[int]] = []
    unary: list[dict[int, float]] = []
    for i in idx:
        e = events[i]
        pcs = allowed(i, e)
        orig = si._midi(e)
        opts = [m for m in range(lo, hi + 1) if m % 12 in pcs]
        if not opts:
            opts = [orig] if lo <= orig <= hi else [min(max(orig, lo), hi)]
        u: dict[int, float] = {}
        tones = si._chord_tones(e.chord)
        for m in opts:
            c = identity * abs(m - orig) + (keep_pc if m % 12 != orig % 12 else 0.0)
            if strong_chord_tone and (_strong(e) or i in arrivals) and m % 12 not in tones:
                c += strong_chord_tone
            u[m] = c
        cands.append(opts)
        unary.append(u)
    best: list[dict[int, tuple[float, int | None]]] = [{m: (unary[0][m], None) for m in cands[0]}]
    for k in range(1, len(idx)):
        layer: dict[int, tuple[float, int | None]] = {}
        dirn = direction(idx[k]) if direction else 0
        reset = idx[k] in resets
        rep_k = repeat_cost(idx[k]) if callable(repeat_cost) else float(repeat_cost)
        for m in cands[k]:
            bc, bp = INF, None
            for p, (pc_cost, _) in best[k - 1].items():
                c = pc_cost + _step_cost(p, m, direction=dirn, reset=reset, repeat=rep_k)
                if c < bc:
                    bc, bp = c, p
            layer[m] = (bc + unary[k][m], bp)
        best.append(layer)
    m = min(best[-1], key=lambda x: best[-1][x][0])
    out: dict[int, int] = {}
    for k in range(len(idx) - 1, -1, -1):
        out[idx[k]] = m
        prev = best[k][m][1]
        if prev is None:
            break
        m = prev
    return out


def _rebuild(ex: Any, events: list[Any], pitches: dict[int, int], *, roles: dict[int, str] | None = None) -> list[Any]:
    si = _si()
    key = si._key(ex)
    out = list(events)
    for i, m in pitches.items():
        e = events[i]
        out[i] = si._place(e, m, e.chord, key, role=(roles or {}).get(i, ""))
    return out


def _line_stats(events: list[Any]) -> dict[str, Any]:
    from music_coach_ami.line_quality import metrics

    return metrics([{"spelled": e.spelled, "octave": e.octave, "duration": e.duration, "beat": e.beat, "chord": e.chord}
                    for e in events])


def _same_pitches(a: list[Any], b: list[Any]) -> bool:
    si = _si()
    return [si._midi(x) for x in a if not si._is_rest(x)] == [si._midi(x) for x in b if not si._is_rest(x)]


# ---------------------------------------------------------------------------------------------------------------------- ops
def op_smoother(ex: Any) -> tuple[list[Any], str, dict[str, Any]]:
    """Smoother voice leading: chord arrivals and strong beats stay chord tones (the line's harmonic skeleton), every other note may
    move within its chord's scale, and the whole line is re-chosen to move by step and recover from leaps. Rhythm unchanged."""
    si = _si()
    key, (lo, hi) = si._key(ex), si._bounds(ex)
    events = si._concert(ex)
    arrivals = set(chord_arrivals(events))
    before = _line_stats(events)

    def allowed(i: int, e: Any) -> set[int]:
        tones = set(si._chord_tones(e.chord))
        if i in arrivals or _strong(e):
            return tones or scale_pcs(e.chord, key)
        return scale_pcs(e.chord, key) | ({si._midi(e) % 12} if e.tone_role == "approach" else set())

    pitches = realize(events, lo=lo, hi=hi, allowed=allowed, identity=0.12, keep_pc=0.35)
    out = _rebuild(ex, events, pitches)
    after = _line_stats(out)
    if _same_pitches(events, out) or (after["mean_interval"] >= before["mean_interval"] - 0.05
                                       and after["unfilled_leaps"] >= before["unfilled_leaps"]):
        raise Refused("it already moves as smoothly as its chords allow - every chord is reached by step or from a chord tone")
    summary = (f"smoother voice leading: average move {before['mean_interval']:.1f} -> {after['mean_interval']:.1f} semitones, "
               f"leaps of a fourth or more {before['filled_leaps'] + before['unfilled_leaps']} -> "
               f"{after['filled_leaps'] + after['unfilled_leaps']}; every chord is still entered on one of its chord tones")
    return out, summary, {"before": before, "after": after}


def exercise_pattern(ex: Any) -> str:
    """The chord-tone EXERCISE pattern of ``ex`` ("guide_tones", "root_fifth", "arpeggio", ...), or "" for any other line."""
    prov = getattr(ex, "provenance", None) or {}
    style = str(prov.get("style") or getattr(ex, "style", "") or "")
    return style.split(":", 1)[1] if style.startswith("chord_tone_exercise:") else ""


def op_exercise_smoother(ex: Any, degrees: tuple[str, ...]) -> tuple[list[Any], str, dict[str, Any]]:
    """A chord-tone EXERCISE made smoother stays that exercise: every note keeps one of the pattern's degrees (a guide-tone line stays
    thirds and sevenths); only WHICH of them and which octave are re-chosen so each chord is reached by the smallest move - a seventh
    resolving down a half step to the next chord's third, a common tone held across the change. Rhythm unchanged."""
    si = _si()
    (lo, hi) = si._bounds(ex)
    events = si._concert(ex)
    before = _line_stats(events)
    idx = sounding(events)
    prev_of = {b: a for a, b in zip(idx, idx[1:])}

    def allowed(i: int, e: Any) -> set[int]:
        return {p for p in (degree_pc(e.chord, d) for d in degrees) if p is not None} or set(si._chord_tones(e.chord))

    def rep_cost(i: int) -> float:
        # the same note twice under ONE chord skips the exercise's other degree; held across a chord change it is good voice leading
        p = prev_of.get(i)
        return 3.0 if p is not None and events[p].chord == events[i].chord else 0.2

    pitches = realize(events, lo=lo, hi=hi, allowed=allowed, identity=0.03, keep_pc=0.0, repeat_cost=rep_cost)
    out = _rebuild(ex, events, pitches)
    after = _line_stats(out)
    if _same_pitches(events, out) or after["mean_interval"] >= before["mean_interval"] - 0.05:
        raise Refused("it already moves as smoothly as these chord tones allow - each chord is reached by the smallest move")
    names = " and ".join(DEGREE_NAMES[d] + "s" for d in degrees)
    return out, (f"smoother voice leading: average move {before['mean_interval']:.1f} -> {after['mean_interval']:.1f} semitones; every "
                 f"note is still one of its chord's {names}"), {"before": before, "after": after, "degrees": list(degrees)}


_HELD = {4.0: "whole", 2.0: "half", 1.0: "quarter"}


def op_one_tone_per_chord(ex: Any, degrees: tuple[str, ...]) -> tuple[list[Any], str, dict[str, Any]]:
    """Smoother than two guide tones per chord allows: the classic guide-tone LINE - ONE of the pattern's tones per chord, held for
    the chord's length, each chord reached by a half or whole step or a held common tone. The chords and their timing are unchanged;
    the rhythm becomes one held note per chord (said in the answer)."""
    from dataclasses import replace

    si = _si()
    (lo, hi) = si._bounds(ex)
    events = si._concert(ex)
    if any(si._is_rest(e) for e in events):
        raise Refused("this exercise has rests, so one held note per chord would change its phrasing")
    bpb = 3.0 if str(getattr(ex, "meter", "4/4")) == "3/4" else 4.0
    groups: list[list[Any]] = []
    for e in events:
        if groups and int(groups[-1][0].bar_index) == int(e.bar_index) and groups[-1][0].chord == e.chord:
            groups[-1].append(e)
        else:
            groups.append([e])
    if all(len(g) == 1 for g in groups):
        raise Refused("it already plays one guide tone per chord, each reached by the smallest step")
    held: list[Any] = []
    for k, g in enumerate(groups):
        nxt = groups[k + 1][0] if k + 1 < len(groups) and int(groups[k + 1][0].bar_index) == int(g[0].bar_index) else None
        length = (float(nxt.beat) if nxt is not None else bpb) - float(g[0].beat)
        dur = _HELD.get(round(length, 3))
        if dur is None:
            raise Refused(f"a chord lasting {length:g} beats can't be shown as one held note")
        held.append(replace(g[0], duration=dur))
    before = _line_stats(events)

    def allowed(i: int, e: Any) -> set[int]:
        return {p for p in (degree_pc(e.chord, d) for d in degrees) if p is not None} or set(si._chord_tones(e.chord))

    pitches = realize(held, lo=lo, hi=hi, allowed=allowed, identity=0.02, keep_pc=0.0, repeat_cost=0.2)
    out = _rebuild(ex, held, pitches)
    after = _line_stats(out)
    names = " or ".join(DEGREE_NAMES[d] for d in degrees)
    return out, (f"a smoother guide-tone line: one {names} per chord, held for the whole chord, so each chord is reached by a half or "
                 f"whole step or a held common tone (average move {before['mean_interval']:.1f} -> {after['mean_interval']:.1f} semitones); "
                 "the chords and their timing are unchanged"), {"before": before, "after": after, "degrees": list(degrees),
                                                               "_prov": {"exercise_rhythm": "one_per_chord"}}


def op_chord_start(ex: Any, degree: str) -> tuple[list[Any], str, dict[str, Any]]:
    """The FIRST note played under every chord (including a chord that changes in the middle of a bar) becomes that chord's
    ``degree`` - its own third (minor or major), fifth, seventh or root; the notes between are re-connected smoothly. Only those
    arrival notes are fixed - the rest of the phrase is not made of thirds."""
    si = _si()
    key, (lo, hi) = si._key(ex), si._bounds(ex)
    events = si._concert(ex)
    arrivals = chord_arrivals(events)
    if not arrivals:
        raise Refused("this line has no notes under its chords")
    fixed: dict[int, int] = {}
    missing: list[str] = []
    for i in arrivals:
        pc = degree_pc(events[i].chord, degree)
        if pc is None:
            missing.append(events[i].chord)
        else:
            fixed[i] = pc
    if not fixed:
        raise Refused(f"none of these chords has a {DEGREE_NAMES[degree]}")
    if all(si._midi(events[i]) % 12 == pc for i, pc in fixed.items()):
        raise Refused(f"every chord already starts on its {DEGREE_NAMES[degree]}")

    def allowed(i: int, e: Any) -> set[int]:
        if i in fixed:
            return {fixed[i]}
        if _strong(e):
            return set(si._chord_tones(e.chord)) or scale_pcs(e.chord, key)
        return scale_pcs(e.chord, key)

    pitches = realize(events, lo=lo, hi=hi, allowed=allowed, identity=0.15, keep_pc=0.3)
    out = _rebuild(ex, events, pitches, roles={i: "chord_tone" for i in fixed})
    bad = [i for i in fixed if si._midi(out[i]) % 12 != fixed[i]]
    if bad:
        raise Refused("the line could not reach every chord's " + DEGREE_NAMES[degree] + " inside the instrument's range")
    note = f" ({', '.join(sorted(set(missing)))} ha{'s' if len(set(missing)) == 1 else 've'} no {DEGREE_NAMES[degree]} and keep{'s' if len(set(missing)) == 1 else ''} its note)" if missing else ""
    summary = (f"the first note under each of the {len(fixed)} chord{'s' if len(fixed) != 1 else ''} is now its {DEGREE_NAMES[degree]}"
               f"{note}; the notes in between were reconnected by step")
    return out, summary, {"arrivals": len(fixed), "degree": degree}


def op_chord_tones(ex: Any, degrees: tuple[str, ...] | None, *, every_note: bool) -> tuple[list[Any], str, dict[str, Any]]:
    """Chord-tone targeting. ``degrees`` None = any chord tone. ``every_note`` False (an improvisation asked to "use thirds and
    sevenths"): the chord arrivals and strong beats take those degrees and the notes between connect by step; True ("only ...",
    "just ..."): every note does."""
    si = _si()
    key, (lo, hi) = si._key(ex), si._bounds(ex)
    events = si._concert(ex)
    arrivals = set(chord_arrivals(events))

    def pcs_for(chord: str) -> set[int]:
        if degrees is None:
            return set(si._chord_tones(chord))
        return {p for p in (degree_pc(chord, d) for d in degrees) if p is not None}

    def allowed(i: int, e: Any) -> set[int]:
        target = pcs_for(e.chord) or set(si._chord_tones(e.chord))
        if every_note or i in arrivals or _strong(e):
            return target
        return scale_pcs(e.chord, key)

    # With only two notes per chord (thirds and sevenths), holding a guide tone is better music than leaping between them.
    few = every_note and degrees is not None and len(degrees) <= 2
    # Each beat moves to a guide tone; the off-beat note of an eighth pair may hold it (a rhythmic guide-tone line, not a drone and
    # not a string of leaps).
    def rep_cost(i: int) -> float:
        return 0.8 if float(events[i].beat) % 1.0 else 3.0

    pitches = realize(events, lo=lo, hi=hi, allowed=allowed, identity=0.15, keep_pc=0.3, repeat_cost=rep_cost if few else 4.0)
    out = _rebuild(ex, events, pitches)
    if _same_pitches(events, out):
        raise Refused("it already uses those chord tones where you asked")
    what = ("chord tones" if degrees is None else " and ".join(DEGREE_NAMES[d] + "s" for d in degrees))
    where = "every note" if every_note else "every chord arrival and every beat 1 and 3"
    return out, f"{where} is now on the chord's {what}" + ("" if every_note else "; the notes between connect by step"), {
        "degrees": list(degrees or []), "every_note": every_note}


def op_scalar(ex: Any, direction: str = "") -> tuple[list[Any], str, dict[str, Any]]:
    """Scalar motion through the chords: each note moves to a NEIGHBOURING tone of its chord's scale, and a chord change is entered
    on the nearest scale tone of the new chord. ``direction`` ascending / descending (each phrase runs that way, restarting after a
    breath), alternating (phrases alternate), or '' (scalar, direction free). Rhythm unchanged."""
    si = _si()
    key, (lo, hi) = si._key(ex), si._bounds(ex)
    events = si._concert(ex)
    starts = phrase_starts(events)
    order = sorted(starts)
    sign = {"ascending": 1, "descending": -1}.get(direction, 0)

    def dir_at(i: int) -> int:
        if direction == "alternating":
            n = sum(1 for s in order if s <= i)
            return 1 if n % 2 else -1
        return sign

    pitches = realize(events, lo=lo, hi=hi, allowed=lambda i, e: scale_pcs(e.chord, key), identity=0.04 if sign else 0.1,
                      keep_pc=0.1, strong_chord_tone=2.0, direction=dir_at if (sign or direction == "alternating") else None,
                      resets=starts if (sign or direction == "alternating") else set())
    out = _rebuild(ex, events, pitches)
    if _same_pitches(events, out):
        raise Refused("it already moves by scale step in that direction")
    label = {"ascending": "ascends", "descending": "descends", "alternating": "alternates up and down"}.get(direction, "moves by scale step")
    return out, (f"the line now {label} through each chord's scale" + (", each phrase starting again after its breath" if sign else "")
                 + "; strong beats stay on chord tones where the scale allows"), {"direction": direction or "free"}


def op_simplify_pitches(ex: Any, events: list[Any]) -> list[Any]:
    """After notes are joined for "easier": strong beats on chord tones, no chromatic notes, and the whole line re-connected."""
    si = _si()
    key, (lo, hi) = si._key(ex), si._bounds(ex)

    def allowed(i: int, e: Any) -> set[int]:
        tones = set(si._chord_tones(e.chord))
        if _strong(e) and tones:
            pc = si._midi(e) % 12
            return {pc} if pc in tones else tones       # a chord tone on beat 1 or 3 is the idea's skeleton: kept
        return scale_pcs(e.chord, key)                  # never a chromatic note

    pitches = realize(events, lo=lo, hi=hi, allowed=allowed, identity=0.2, keep_pc=0.4)
    return _rebuild(ex, events, pitches)


def op_outside(ex: Any) -> tuple[list[Any], str, dict[str, Any]]:
    """Deliberate outside tension with resolution (a half-step side-slip): in bars that hold one chord for the whole bar and are
    followed by another bar, the notes of beats 3-4 are moved up a half step - the same shape, played "outside" - and the next
    downbeat resolves by a half step onto a chord tone of the next chord. Only where that resolution exists; otherwise refused."""
    si = _si()
    key, (lo, hi) = si._key(ex), si._bounds(ex)
    events = si._concert(ex)
    by_bar: dict[int, list[int]] = {}
    for i in sounding(events):
        by_bar.setdefault(int(events[i].bar_index), []).append(i)
    bars = sorted(by_bar)
    out = list(events)
    slipped: list[int] = []
    for b in bars:
        if b + 1 not in by_bar or len(slipped) >= max(1, len(bars) // 4) or (slipped and b - slipped[-1] < 2):
            continue
        idx = by_bar[b]
        if len({events[i].chord for i in idx}) != 1:
            continue
        tail = [i for i in idx if float(events[i].beat) >= 2.0]
        nxt = by_bar[b + 1][0]
        if len(tail) < 2 or float(events[nxt].beat) != 0.0:
            continue
        moved = [si._midi(events[i]) + 1 for i in tail]
        if max(moved) > hi:
            continue
        tones = si._chord_tones(events[nxt].chord)
        res = [m for m in (moved[-1] - 1, moved[-1] + 1) if m % 12 in tones and lo <= m <= hi]
        if not res:
            continue
        for i, m in zip(tail, moved):
            out[i] = si._place(events[i], m, events[i].chord, key, role="outside")
        out[nxt] = si._place(events[nxt], res[0], events[nxt].chord, key, role="chord_tone")
        slipped.append(b)
    if not slipped:
        raise Refused("there is no bar here whose second half can slip a half step outside and resolve by a half step onto the next "
                      "chord - ask for it over a section with longer chords")
    names = ", ".join(str(b + 1) for b in slipped)
    return out, (f"outside tension in bar{'s' if len(slipped) > 1 else ''} {names}: beats 3-4 slip a half step above the chord "
                 "(same shape, deliberately outside), then the next downbeat resolves by a half step onto a chord tone"), {
        "slipped_bars": [b + 1 for b in slipped]}


class Refused(ValueError):
    """Bound to exercise_song_improv.Refused at import time (see bottom)."""


# ------------------------------------------------------------------------------------------------------------- the words
_EVERY = re.compile(r"\b(?:only|just|nothing\s+but|exclusively)\b", re.I)


def parse(question: str) -> dict[str, Any] | None:
    """The musical revision a sentence asks for, or None. Order matters: the most specific wording first."""
    q = str(question or "").strip()
    low = q.lower()
    if not q:
        return None
    m = re.search(r"\b(?:start|begin|first\s+note)\w*\b.*?\b(root|third|3rd|fifth|5th|seventh|7th)\b", low) or \
        re.search(r"\b(root|third|3rd|fifth|5th|seventh|7th)\b\s+(?:as\s+the\s+)?(?:starting|first)\s+note\b", low) or \
        re.search(r"\b(?:land|arrive)\w*\s+on\s+(?:the\s+)?(root|third|3rd|fifth|5th|seventh|7th)\b.*\b(?:each|every)\s+chord\b", low)
    if m and re.search(r"\b(?:each|every|all)\s+(?:new\s+)?chords?\b|\bon\s+every\s+chord\b|\bof\s+each\s+chord\b", low):
        return {"op": "chord_start", "degree": DEGREE_WORDS[m.group(1)]}
    degs = [DEGREE_WORDS[w] for w in re.findall(r"\b(roots?|thirds?|3rds?|fifths?|5ths?|sevenths?|7ths?)\b", low)]
    if degs and re.search(r"\b(?:use|using|with|only|just|change\s+(?:it\s+)?to|connect\w*|target\w*|play)\b", low) and \
            not re.search(r"\btranspos|\bkey\s+of\b|\bup\s+a\b|\bdown\s+a\b", low):
        uniq = tuple(dict.fromkeys(degs))
        return {"op": "chord_tones", "degrees": uniq, "every_note": bool(_EVERY.search(low))}
    if re.search(r"\b(?:only|just)\s+(?:use\s+)?chord[\s-]*tones\b|\bchord[\s-]*tones\s+only\b|\buse\s+(?:only\s+)?chord[\s-]*tones\b", low):
        return {"op": "chord_tones", "degrees": None, "every_note": True}
    if re.search(r"\bsmooth\w*\b|\bconnect\w*\b.*\b(?:better|notes|smooth)\b|\bvoice[\s-]*lead\w*\b|\bmore\s+lyrical\b|\blyrical\b|"
                 r"\bless\s+jumpy\b|\bfewer\s+(?:leaps|jumps)\b|\bmore\s+connected\b|\bsingable\b|\bflow\w*\s+better\b", low):
        return {"op": "smoother"}
    if re.search(r"\boutside\b|\bmore\s+tension\b|\badd\s+(?:some\s+)?tension\b|\bside[\s-]*slip", low):
        return {"op": "outside"}
    if re.search(r"\bascend\w*\b|\bgo(?:es)?\s+up\b|\bupward\b|\brising\b|\bclimb\w*\b", low):
        return {"op": "scalar", "direction": "ascending"}
    if re.search(r"\balternat\w*\b.*\b(?:up|down|direction)\b|\bup\s+and\s+down\b", low):
        return {"op": "scalar", "direction": "alternating"}
    if re.search(r"\bscal(?:ar|e[\s-]*wise)\b|\bscale\s+(?:tones|steps|runs?)\b|\bclosest\s+scale\s+tones\b|\bstepwise\b", low):
        direction = "descending" if re.search(r"\bdescend\w*\b|\bdown\w*\b", low) else ""
        return {"op": "scalar", "direction": direction}
    return None


def _bind_refused() -> None:
    global Refused
    Refused = _si().Refused  # noqa: N806 - one exception type for every op


_bind_refused()
