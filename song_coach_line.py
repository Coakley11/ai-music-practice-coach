"""Developing one musical idea through a phrase (2026-12-17).

The earlier development played one duration pattern in every bar and moved its pitches with the chords, which is
transposing an idea, not developing it. Here a phrase is planned first and then filled with GESTURES made from the
player's own idea:

``statement``  the idea as it is                    ``sequence``  the idea again from another note
``answer``     it turns around in its second half   ``fragment``  its head, twice, closer together
``tail``       space, then its ending as a pickup   ``extend``    it keeps going and leads into the next bar
``augment``    its head in longer notes             ``cadence``   a short approach, a long arrival, and space

The groove decides where the notes sit, the level how long and how far the line travels, the instrument where it
breathes. Pitches here are only a shape: the shared harmonic fitting still chooses the notes for each chord, and the
source idea itself is never changed. Deterministic for the same seed.
"""

from __future__ import annotations

import random
from typing import Any, Sequence

from practice_melody_model import MelodyEvent

Cell = list[tuple[float, float, int]]        # (onset in the bar, length, semitones from the first note)

_WIND = ("sax", "trumpet", "trombone", "flute", "clarinet", "voice", "horn", "oboe")


def family_of(groove: str) -> str:
    low = str(groove or "").lower()
    for name, words in (("ballad", ("ballad",)), ("funk", ("funk", "soul")), ("latin", ("bossa", "samba", "latin")),
                        ("blues", ("blues", "shuffle")), ("swing", ("swing", "jazz", "bebop")), ("pop", ("pop", "rock", "folk"))):
        if any(w in low for w in words):
            return name
    return "pop"


def source_cells(reference: Sequence[MelodyEvent], beats: float) -> list[Cell]:
    """The idea as one cell per bar that has notes: every bar of the source is used, not only its first."""
    by_bar: dict[int, list[MelodyEvent]] = {}
    for e in reference:
        if not e.is_rest:
            by_bar.setdefault(int(e.measure), []).append(e)
    if not by_bar:
        return []
    first = next(e.midi for e in reference if not e.is_rest)
    cells = []
    for bar in sorted(by_bar):
        rows = [(float(e.beat), min(float(e.duration_beats), beats - float(e.beat)), int(e.midi) - first)
                for e in by_bar[bar]][:12]
        cells.append(rows)
    # A bar with a single note is an ending, not an idea: keep it with the bar before when there is one.
    ideas = [c for c in cells if len(c) >= 2] or cells
    return ideas[:4]


# --------------------------------------------------------------------------- gestures
def _clip(cell: Cell, stop: float) -> Cell:
    return [(o, min(d, stop - o), p) for o, d, p in cell if o < stop - 1e-6]


def _shift(cell: Cell, by: float, step: int, stop: float) -> Cell:
    return _clip([(o + by, d, p + step) for o, d, p in cell], stop)


def sequence(cell: Cell, step: int, beats: float, unit: float, late: float = 0.0) -> Cell:
    out = _shift(cell, late, step, beats)
    if len(out) >= 2:                                   # the repeat leans on its last note
        o, d, p = out[-1]
        out[-1] = (o, min(beats - o, max(d, 2 * unit)), p)
    return out


def answer(cell: Cell, beats: float, late: float = 0.0) -> Cell:
    """The same beginning, the opposite direction afterwards."""
    turn = max(1, len(cell) // 2)
    pivot = cell[turn - 1][2]
    return _clip([(o + late, d, p if i < turn else 2 * pivot - p) for i, (o, d, p) in enumerate(cell)], beats)


def fragment(cell: Cell, step: int, beats: float, half: float, late: float = 0.0) -> Cell:
    head = cell[: 3 if len(cell) >= 5 else 2]
    start = head[0][0]
    head = [(o - start, d, p) for o, d, p in head if o - start < half - 1e-6]
    room = half - late
    first = [(o + late, min(d, room - o), p) for o, d, p in head if o < room - 1e-6]
    second = [(o + half + late, min(d, room - o), p + step) for o, d, p in head if o < room - 1e-6]
    return _clip(first + second, beats)


def tail(cell: Cell, beats: float, unit: float) -> Cell:
    """Space first, then the idea's last notes as a pickup into the next bar."""
    last = cell[-3:]
    count = len(last)
    return [(beats - (count - i) * unit, unit, p) for i, (_o, _d, p) in enumerate(last)]


def extend(cell: Cell, direction: int, beats: float, unit: float, step: int = 0) -> Cell:
    """The idea, then a connecting run that keeps its direction to the end of the bar."""
    keep = _clip([(o, d, p + step) for o, d, p in cell], beats - 2 * unit)
    if not keep:
        keep = [(0.0, unit, step)]
    o, d, p = keep[-1]
    at = min(beats, round((o + min(d, 2 * unit)) / unit) * unit)
    at = max(at, o + unit)
    keep[-1] = (o, at - o, p)
    move = (2, 1, 2, 2, 1, 2, 2, 2)
    i = 0
    while at < beats - 1e-6:
        p += direction * move[i % len(move)]
        keep.append((at, min(unit, beats - at), p))
        at += unit
        i += 1
    return keep


#: Ways to sing two long notes in four beats: (start, length) of each.
_LONG = (((0.0, 2.0), (2.0, 2.0)), ((0.0, 3.0), (3.0, 1.0)), ((0.5, 2.5), (3.0, 1.0)), ((0.0, 1.0), (1.0, 3.0)), ((0.0, 1.5), (1.5, 2.5)))


def augment(cell: Cell, beats: float, count: int, step: int = 0, shape: int = 0) -> Cell:
    head = cell[:count]
    if beats == 4 and len(head) == 2:
        return [(o, d, p + step) for (o, d), (_o, _d, p) in zip(_LONG[shape % len(_LONG)], head)]
    length = beats / max(1, len(head))
    return [(i * length, length, p + step) for i, (_o, _d, p) in enumerate(head)]


def cadence(cell: Cell, beats: float, unit: float, *, rest: float, step: int = 0, late: float = 0.0) -> Cell:
    """Two notes of the idea lead to one long arrival; then the phrase breathes."""
    lead = [p + step for _o, _d, p in (cell[-3:-1] if len(cell) >= 3 else cell[:1])]
    out: Cell = [(late + i * unit, unit, p) for i, p in enumerate(lead)]
    at = late + len(lead) * unit
    if beats - rest - at >= unit - 1e-6:
        out.append((at, beats - rest - at, step))
    return out


# --------------------------------------------------------------------------- plans
def _plans(level: str, role: str, family: str, lyrical: bool) -> list[list[tuple[str, int]]]:
    """Alternative four-bar (Intermediate) or eight-bar (Advanced) plans: (gesture, how far it moves)."""
    if family == "pop":                                   # a hook returns; its ending changes
        four = [[("statement", 0), ("cadence", 2), ("statement", 0), ("extend", 2)],
                [("statement", 0), ("sequence", 2), ("statement", 0), ("cadence", 0)]]
    elif family == "blues":                               # call, call again higher, response, space
        four = [[("statement", 0), ("tail", 0), ("sequence", 3), ("cadence", 0)],
                [("statement", 0), ("answer", 0), ("statement", 0), ("cadence", 3)]]
    elif family == "ballad":
        four = [[("statement", 0), ("augment", 2), ("sequence", 4), ("cadence", 0)],
                [("augment", 0), ("statement", 2), ("augment", 5), ("cadence", 0)]]
    elif family == "funk":
        four = [[("statement", 0), ("fragment", 2), ("statement", 0), ("cadence", 0)],
                [("fragment", 3), ("statement", 0), ("tail", 0), ("cadence", 2)]]
    else:
        four = [[("statement", 0), ("sequence", 2), ("extend", -1), ("cadence", 0)],
                [("statement", 0), ("tail", 0), ("answer", 2), ("cadence", 0)],
                [("answer", 0), ("sequence", 3), ("fragment", 2), ("cadence", -2)]]
    if lyrical:
        # A melodic study sings: longer arcs instead of small figures, and a stretched bar where a motif study
        # would simply repeat itself.
        swap = {"fragment": "sequence", "tail": "augment", "augment": "sequence"}
        four = [[(("augment", s + 2) if i == 2 and g in ("sequence", "statement", "answer") else (swap.get(g, g), s))
                 for i, (g, s) in enumerate(plan)] for plan in four]
        four = [[("augment", s) if i == 2 and g == "extend" and family != "ballad" else (g, s) for i, (g, s) in enumerate(plan)]
                for plan in four]
    if role in ("answer", "contrast"):
        four = four[1:] + four[:1]
        four = [[("answer" if i == 0 and g == "statement" else g, s) for i, (g, s) in enumerate(plan)] for plan in four]
    if level != "Advanced":
        return four
    # Advanced: an eight-bar sentence. The second half starts higher or closer together, climbs to one high
    # point in bar 6, and comes home with the opening.
    middle = {
        "ballad": [[("sequence", 5), ("augment", 7), ("statement", 0), ("cadence", 0)]],
        "funk": [[("fragment", 4), ("fragment", 7), ("statement", 0), ("cadence", 0)],
                 [("tail", 0), ("fragment", 7), ("statement", 0), ("cadence", 0)]],
        "pop": [[("sequence", 4), ("extend", 2), ("statement", 0), ("cadence", 0)]],
        "blues": [[("sequence", 5), ("fragment", 7), ("statement", 0), ("cadence", 0)]],
        "latin": [[("sequence", 4), ("extend", 3), ("statement", 0), ("cadence", 0)],
                  [("tail", 0), ("sequence", 7), ("statement", 0), ("cadence", 0)]],
        "swing": [[("fragment", 4), ("extend", 3), ("statement", 0), ("cadence", 0)],
                  [("sequence", 5), ("fragment", 7), ("statement", 0), ("cadence", 0)],
                  [("extend", 1), ("sequence", 7), ("statement", 0), ("cadence", 0)]],
    }[family]
    out = []
    for i, plan in enumerate(four):
        first = list(plan)
        if first[3][0] == "cadence":                      # bar 4 leans forward instead of stopping
            first[3] = ("tail", 0) if family != "ballad" else ("augment", 2)
        out.append(first + middle[i % len(middle)])
    return out


def develop_line(reference: Sequence[MelodyEvent], *, bars: int, beats: float, role: str, level: str, groove: str,
                 anchor: int, instrument: str, ordinal: int, seed: int = 0, lyrical: bool = False,
                 compound: bool = False) -> tuple[list[MelodyEvent] | None, tuple[str, ...]]:
    """Timed notes and rests for ``bars`` bars, and what was done, in words."""
    cells = source_cells(reference, beats)
    if not cells:
        return None, ()
    family = family_of(groove)
    unit = 1.0 if compound else 0.5
    half = beats / 2 if compound or beats % 2 == 0 else 2.0
    low = instrument.lower()
    wind = any(w in low for w in _WIND)
    rng = random.Random(seed * 1009 + ordinal)
    plans = _plans("Advanced" if level == "Advanced" else "Intermediate", role, family, lyrical)
    size = len(plans[0])
    pick = (ordinal + rng.randrange(len(plans))) % len(plans) if role != "statement" or ordinal else 0
    late_bar = {"latin": unit, "swing": unit, "blues": unit, "funk": unit / 2 if level == "Advanced" and not compound else unit}.get(family, 0.0)
    notes: list[MelodyEvent] = []
    used: list[str] = []
    seen: list[tuple] = []
    long_notes = ordinal + seed % 3
    for bar in range(bars):
        group, place = divmod(bar, size)
        plan = plans[(pick + group) % len(plans)]
        name, step = plan[place]
        last = bar == bars - 1
        if last:
            name, step = "cadence", 0
        elif bars - bar <= 2 and name == "cadence" and not last and bars % size:
            name = "sequence"                             # the phrase is cut short: save the ending for the end
        cell = cells[(group + (1 if place >= size / 2 else 0)) % len(cells)] if len(cells) > 1 else cells[0]
        if bar == 0 and role not in ("answer", "contrast"):
            name, step, cell = "statement", 0, cells[0]   # the opening is always recognisable
        # Phrase answers enter late; a sequence keeps its downbeat and lets the groove move single notes.
        late = late_bar if place % 2 == 1 and name in ("answer", "cadence", "fragment") else 0.0
        rest = (1.0 if compound else 1.0) if wind or last else unit
        made = _gesture(name, cell, step, beats, unit, half, late, rest, level, long_notes)
        long_notes += name == "augment"
        if name == "tail" and not compound and beats >= 4:
            made = _pickup(made, groove, beats)
        moved = name in ("sequence", "answer", "cadence", "augment", "fragment") or (
            name == "statement" and bar and place != 6 and family not in ("pop", "blues"))
        if moved and not compound:
            made = _place(made, groove, beats)
        if family == "funk":
            made = [(o, min(d, unit), p) if name != "cadence" else (o, d, p) for o, d, p in made]
        shape = tuple((round(o, 3), round(d, 3)) for o, d, _ in made)
        if shape in seen[-2:] and name != "statement" and len(made) > 2:
            made = made[1:] if made[0][0] < 1e-6 else [(0.0, made[0][0], made[0][2])] + made   # enter after a breath, or before it
        if wind and place == size - 1:
            made = _clip(made, beats - unit)              # somewhere to breathe at the end of every sentence
        seen.append(tuple((round(o, 3), round(d, 3)) for o, d, _ in made))
        used.append(name)
        _write(notes, made, bar, beats, anchor)
    return notes, _explain(used, bars, size, level, family, len(cells))


#: Where each groove likes to place a note that is not part of the opening statement: beat -> new place. Only used
#: when that place is free, so a running line is never broken up.
_PLACES = (("samba", {1.0: 0.5, 3.0: 2.5}), ("bossa", {2.0: 1.5}), ("latin", {1.0: 1.5, 3.0: 2.5}),
           ("funk", {1.0: 1.5, 2.0: 2.5}), ("blues", {3.0: 2.5}), ("swing", {1.0: 1.5}), ("jazz", {1.0: 1.5}))


#: How a three-note pickup is spaced, in beats before the bar line.
_PICKUPS = (("samba", (2.5, 1.5, 0.5)), ("bossa", (2.0, 1.5, 0.5)), ("latin", (2.5, 2.0, 0.5)), ("funk", (1.5, 0.75, 0.5)))


def _pickup(made: Cell, groove: str, beats: float) -> Cell:
    low = str(groove or "").lower()
    spots = next((x for name, x in _PICKUPS if name in low), None)
    if spots is None or len(made) != 3:
        return made
    at = [beats - x for x in spots] + [beats]
    return [(at[i], min(at[i + 1] - at[i], 1.0), p) for i, (_o, _d, p) in enumerate(made)]


def _place(made: Cell, groove: str, beats: float) -> Cell:
    low = str(groove or "").lower()
    moves = next((m for name, m in _PLACES if name in low and "ballad" not in low), {})
    rows = sorted(made)
    for i, (o, d, p) in enumerate(rows):
        to = moves.get(round(o, 3))
        if to is None or to >= beats:
            continue
        before = rows[i - 1] if i else None
        after = rows[i + 1][0] if i + 1 < len(rows) else beats
        if to < o and (before is None or before[0] < to - 1e-6):
            if before is not None:
                rows[i - 1] = (before[0], min(before[1], to - before[0]), before[2])
            rows[i] = (to, d + o - to, p)
        elif to > o and to < after - 1e-6:
            if before is not None and abs(before[0] + before[1] - o) < 1e-6:
                rows[i - 1] = (before[0], to - before[0], before[2])     # the note before is held into the gap
            rows[i] = (to, min(d, after - to), p)
    return rows


def _gesture(name: str, cell: Cell, step: int, beats: float, unit: float, half: float, late: float, rest: float,
             level: str, shape: int = 0) -> Cell:
    if name == "statement":
        return _shift(cell, 0.0, step, beats)
    if name == "sequence":
        return sequence(cell, step, beats, unit, late)
    if name == "answer":
        return _shift(answer(cell, beats, late), 0.0, step, beats)
    if name == "fragment":
        return fragment(cell, step, beats, half, late)
    if name == "tail":
        return tail(cell, beats, unit)
    if name == "extend":
        return extend(cell, 1 if step > 0 else -1, beats, unit, abs(step) if step > 0 else 2)
    if name == "augment":
        return augment(cell, beats, 2 if beats >= 4 else 1, step, shape)
    return cadence(cell, beats, unit, rest=rest, step=step, late=late)


def _write(notes: list[MelodyEvent], made: Cell, bar: int, beats: float, anchor: int) -> None:
    cursor = 0.0
    for o, d, p in sorted(made):
        o, d = round(o, 6), round(d, 6)
        if o < cursor - 1e-6:
            d -= cursor - o
            o = cursor
        if d < 0.2 or o >= beats - 1e-6:
            continue
        if o > cursor + 1e-6:
            notes.append(MelodyEvent(bar, cursor, round(o - cursor, 6), True))
        d = min(d, beats - o)
        notes.append(MelodyEvent(bar, o, round(d, 6), False, midi=int(anchor + p)))
        cursor = round(o + d, 6)
    if cursor < beats - 1e-6:
        notes.append(MelodyEvent(bar, cursor, round(beats - cursor, 6), True))


_WORDS = {
    "sequence": "repeats the idea from another note", "answer": "keeps the beginning and turns the ending around",
    "fragment": "plays only the first notes, twice, closer together", "tail": "leaves space, then uses the ending as a pickup",
    "extend": "lets the idea run on into the next bar", "augment": "stretches the first notes", "cadence": "comes to rest",
    "statement": "brings the idea back",
}


def _explain(used: list[str], bars: int, size: int, level: str, family: str, sources: int) -> tuple[str, ...]:
    parts = []
    for i, name in enumerate(used[1:size], start=2):
        if name != "statement" or i > 2:
            parts.append(f"bar {i} {_WORDS[name]}")
    lines = ["Bar 1 plays the idea; " + "; ".join(parts) + ". Learn one bar at a time, then hear it as one sentence."] if parts else []
    if level == "Advanced" and bars >= 6:
        lines.append("The second half climbs to one high point in bar 6, and bar 7 brings the opening back before the ending. "
                     "Save your strongest sound for the high point.")
    if sources > 1:
        lines.append("Later bars use the second half of your idea as well, so listen for where it enters.")
    lines.append({
        "ballad": "Let the long notes sing; the space belongs to the phrase.",
        "funk": "Keep the notes short and the gaps exact - the rhythm is the idea.",
        "latin": "The off-beat entrances stay relaxed and even.",
        "blues": "Play the call, and really leave room for the response.",
        "pop": "Keep the hook the same each time and change only its ending.",
        "swing": "Let the off-beats lead into the next beat.",
    }[family])
    return tuple(lines)


# --------------------------------------------------------------------------- bass
_BASS: dict[str, tuple[tuple[tuple[float, float, int], ...], ...]] = {
    # (onset, length, semitones above the root); four different bars so the line moves through the phrase
    "swing": (((0, 1, 0), (1, 1, 4), (2, 1, 7), (3, 1, 9)), ((0, 1, 12), (1, 1, 9), (2, 1, 7), (3, 1, 4)),
              ((0, 1, 0), (1, 1, 2), (2, 1, 4), (3, 1, 5)), ((0, 1, 7), (1, 1, 4), (2, 1.5, 0), (3.5, .5, -1))),
    "latin": (((0, 1.5, 0), (1.5, .5, 7), (2, 1.5, 7), (3.5, .5, 0)), ((0, 1.5, 0), (1.5, .5, 7), (2, 1, 12), (3, 1, 7)),
              ((0, 1.5, 0), (1.5, 2, 7), (3.5, .5, 0)), ((0, 1.5, 0), (1.5, .5, 7), (2, 1, 5), (3, .5, 4), (3.5, .5, 2))),
    "funk": (((0, .5, 0), (1.5, .5, 0), (2, .5, 10), (2.5, .5, 12), (3.5, .5, 0)), ((0, .5, 0), (.5, .5, 12), (1.5, .5, 10), (2.5, 1, 7)),
             ((0, .5, 0), (1.5, .5, 0), (2, .5, 10), (2.5, .5, 12), (3.5, .5, 7)), ((0, 1, 0), (1.5, .5, 7), (2, .5, 9), (2.5, .5, 10), (3, 1, 12))),
    "ballad": (((0, 3, 0), (3, 1, 7)), ((0, 2, 0), (2, 2, 7)), ((0, 2.5, 0), (2.5, 1.5, 4)), ((0, 2, 0), (2, 1, 7), (3, 1, -1))),
    "pop": (((0, 1.5, 0), (1.5, .5, 0), (2, 1, 0), (3, 1, 7)), ((0, 1.5, 0), (1.5, .5, 0), (2, 2, 7)),
            ((0, 1.5, 0), (1.5, .5, 0), (2, 1, 0), (3, 1, 4)), ((0, 1, 0), (1, 1, 7), (2, 1, 12), (3, 1, 7))),
    "blues": (((0, 1, 0), (1, 1, 4), (2, 1, 7), (3, 1, 9)), ((0, 1, 10), (1, 1, 9), (2, 1, 7), (3, 1, 4)),
              ((0, 1, 0), (1, 1, 0), (2, 1, 4), (3, 1, 7)), ((0, 1, 12), (1, 1, 10), (2, 1, 7), (3, 1, 4))),
}


def bass_line(reference: Sequence[MelodyEvent], *, bars: int, beats: float, level: str, groove: str, anchor: int,
              compound: bool = False) -> tuple[list[MelodyEvent], tuple[str, ...]]:
    """A real bass part for the groove; the player's idea returns as a short fill at the end of each phrase."""
    family = family_of(groove)
    patterns = _BASS[family]
    cells = source_cells(reference, beats)
    notes: list[MelodyEvent] = []
    for bar in range(bars):
        pattern = patterns[bar % len(patterns)]
        if compound:                                       # two big beats, each of three pulses
            made: Cell = [(0.0, 3.0, 0), (3.0, 2.0, 7), (5.0, 1.0, 12 if bar % 2 else -1)] if bar % 4 != 3 else \
                [(0.0, 3.0, 0), (3.0, 1.0, 7), (4.0, 1.0, 9), (5.0, 1.0, 12)]
        else:
            made = _clip([(float(o), float(d), p) for o, d, p in pattern], beats)
        if level == "Intermediate" and family in ("swing", "blues") and bar % 4 == 1:
            made = made[:3] + [(made[3][0], made[3][1], -1)] if len(made) > 3 else made   # lead into the next bar by step
        if level == "Advanced" and cells and not compound and bar % 4 == 3:
            head = [p for _o, _d, p in cells[0][:4]]
            made = _clip(made, beats / 2) + [(beats / 2 + i * .5, .5, max(-5, min(12, p))) for i, p in enumerate(head)
                                             if beats / 2 + i * .5 < beats]
        _write(notes, made, bar, beats, anchor)
    words = {"swing": "Walk in quarter notes and lead into each new chord by step.",
             "latin": "Hold the long first note and place the short note just before the third beat.",
             "funk": "Lock the first note of every bar with the bass drum, and keep the rest short.",
             "ballad": "Let each note ring; move only where the harmony moves.",
             "pop": "Keep the eighth-note push steady and simple.",
             "blues": "Walk through the chord and keep the shuffle relaxed."}[family]
    fill = ("Every fourth bar answers with a short fill made from your idea.",) if level == "Advanced" and cells and not compound else ()
    return notes, (words,) + fill


__all__ = ["bass_line", "develop_line", "family_of", "source_cells"]
