"""Occurrence-aware passages and harmonic phrase suggestions for idea development.

Song bars are one-based; local bars retain their section identity. Suggestions are
editable, never a replacement chart or a claim about the original melody.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from song_coach_scope import harmony_events
from song_coach_harmony import chord_facts

MIN_PASSAGE = {"Beginner": 4, "Intermediate": 8, "Advanced": 16}


def minimum_passage(level: str) -> int:
    if level not in MIN_PASSAGE:
        raise ValueError("Choose Beginner, Intermediate or Advanced.")
    return MIN_PASSAGE[level]


def passage_allowed(start: int, end: int, level: str, ctx: Any = None) -> bool:
    """A short Advanced range is valid only when it is an exact form section."""
    if start < 1 or end < start:
        return False
    if ctx is not None and end > len(form_bars(ctx)):
        return False
    return end-start+1 >= minimum_passage(level) or (
        level == "Advanced" and ctx is not None and
        any((p.start,p.end) == (start,end) for p in section_passages(ctx)))


def section_minimum(level: str, bar_count: int) -> int:
    return min(minimum_passage(level), bar_count) if level == "Advanced" else minimum_passage(level)


def require_passage(start: int, end: int, level: str, ctx: Any = None) -> None:
    if not passage_allowed(start,end,level,ctx):
        extra = " or one complete song section" if level == "Advanced" else ""
        raise ValueError(f"{level} coaching needs at least {minimum_passage(level)} consecutive bars{extra}.")


def continuation_end(ctx: Any, end: int, level: str, *, length: int | None = None) -> int | None:
    total = len(form_bars(ctx))
    target = min(total, end + (length if length is not None else minimum_passage(level)))
    return target if passage_allowed(end+1,target,level,ctx) else None


@dataclass(frozen=True)
class FormBar:
    number: int
    section: str
    occurrence: int
    local_bar: int
    chord: str


@dataclass(frozen=True)
class Passage:
    start: int
    end: int
    label: str
    reason: str
    role: str = "statement"


def form_bars(ctx: Any) -> tuple[FormBar, ...]:
    """Preserve occurrences, including explicit repeated names when supplied."""
    pairs = getattr(ctx, "form_sections", ()) or ctx.sections
    result: list[FormBar] = []
    counts: dict[str, int] = {}
    for name, tokens in pairs:
        counts[name] = counts.get(name, 0) + 1
        for i, token in enumerate(tokens, 1):
            result.append(FormBar(len(result) + 1, name, counts[name], i, token))
    return tuple(result)


def section_passages(ctx: Any) -> tuple[Passage, ...]:
    bars = form_bars(ctx)
    result: list[Passage] = []
    for bar in bars:
        if not result or (bar.section, bar.occurrence) != (bars[result[-1].start - 1].section, bars[result[-1].start - 1].occurrence):
            suffix = f" (occurrence {bar.occurrence})" if bar.occurrence > 1 else ""
            result.append(Passage(bar.number, bar.number, bar.section + suffix, "Chart section boundary"))
        else:
            p = result[-1]
            result[-1] = Passage(p.start, bar.number, p.label, p.reason)
    return tuple(result)


def phrase_passages(ctx: Any, start: int, end: int, level: str) -> tuple[Passage, ...]:
    """Prefer section edges, dominant resolutions and rests over a fixed grid.

    A maximum practice span provides a fallback in long unbroken vamps; cadence
    suggestions are deliberately called harmonic boundaries, not melody phrases.
    """
    bars = form_bars(ctx)
    if not 1 <= start <= end <= len(bars):
        raise ValueError("Choose a range inside the active song.")
    require_passage(start, end, level, ctx)
    max_length = {"Beginner": 4, "Intermediate": 8, "Advanced": 16}.get(level, 8)
    minimum = section_minimum(level, end-start+1)
    edges = {p.end: p.reason for p in section_passages(ctx)}
    symbols = [harmony_events([b.chord], meter=ctx.meter) for b in bars]
    for i in range(start, end):
        a = next((chord_facts(e.chord) for e in reversed(symbols[i - 1]) if e.chord), None)
        b = next((chord_facts(e.chord) for e in symbols[i] if e.chord), None)
        if a and b and a.fn_family == "dominant" and (a.fn_root_pc - b.fn_root_pc) % 12 == 7:
            # Include the resolution bar and any immediately held continuation.
            stop = i + 1
            while stop < end and bars[stop].chord == bars[stop - 1].chord and stop not in edges:
                stop += 1
            edges.setdefault(stop, f"Harmonic resolution: {a.symbol} to {b.symbol}")
        if not b:
            edges.setdefault(i, "Space before a no-chord passage")
    out: list[Passage] = []
    pos = start
    while pos <= end:
        limit = min(end, pos + max_length - 1)
        candidates = [n for n in edges if pos <= n <= limit and passage_allowed(pos,n,level,ctx) and (end == n or passage_allowed(n+1,end,level,ctx))]
        stop = min(candidates) if candidates else limit
        if 0 < end - stop < minimum and not passage_allowed(stop+1,end,level,ctx):
            stop = end
        reason = edges.get(stop, "Practice-sized subdivision; adjust these bars to suit your phrasing")
        out.append(Passage(pos, stop, f"Bars {pos}–{stop}", reason))
        pos = stop + 1
    return tuple(out)


def development_path(ctx: Any, start: int, end: int, level: str) -> tuple[Passage, ...]:
    """Different teaching units, with chart-dependent recurrence and contrast."""
    phrases = phrase_passages(ctx, start, end, level)
    bars = form_bars(ctx)
    seen: dict[tuple[str, ...], int] = {}
    previous_section = ""
    out: list[Passage] = []
    for i, phrase in enumerate(phrases):
        signature = tuple(b.chord for b in bars[phrase.start - 1:phrase.end])
        section = bars[phrase.start - 1].section
        if i == 0:
            role = "statement"
        elif signature in seen:
            role = "return"
        elif level == "Advanced" and section != previous_section:
            role = "contrast"
        elif level == "Beginner":
            role = "connect"
        else:
            role = "answer" if i % 2 else "develop"
        out.append(Passage(phrase.start, phrase.end, phrase.label, phrase.reason, role))
        seen[signature] = i
        previous_section = section
    return tuple(out)


def default_range(ctx: Any, level: str) -> tuple[int, int]:
    sections = section_passages(ctx)
    if not sections:
        return 0, 0
    body = next((p for p in sections if "intro" not in p.label.lower()), sections[0])
    minimum = minimum_passage(level)
    if level == "Advanced":
        return body.start, body.end
    if len(form_bars(ctx)) < minimum:
        return 0, 0
    body = next((p for p in sections if p.end-p.start+1 >= minimum and "intro" not in p.label.lower()), None)
    if body:
        return body.start, body.start+minimum-1
    return 1,minimum
