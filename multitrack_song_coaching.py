"""Song-aware coaching: what a recorded line does with THIS song's chords (Package 4c, 2026-12-17).

The notes come from the instrument's own recording (``multitrack_stem_notes``), the chords from the chart the
player followed while recording - same sections, key and repeats - and the recording's tempo puts one on the
other. Nothing is transposed or guessed: without clear notes, a chart, or a steady enough beat, nothing is said.

What real soloists taught this module (456 transcribed jazz solos, docs/ENSEMBLE_COACHING_CALIBRATION.md):

* good players land on a chord note only about half the time on strong beats, so a "percentage of right
  notes" is never reported and a low one is never criticised;
* what shows that a player follows the harmony is that the line fits THESE chords better than the same line
  would fit other bars of the same song - that comparison is made here before anything is claimed;
* moments are more useful than averages: where a phrase lands as the chord arrives, where a long note has
  nowhere to go, where an idea comes back changed. Each one is given with its time.

Deterministic, numpy plus the app's own harmony modules; no network, no paid AI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

import numpy as np

from multitrack_stem_coaching import say
from multitrack_stem_ensemble import clock

_EARLY = 0.12            # beats before a chord change that still belong to the new chord
_STRONG = 0.17           # how close to a beat a note must start to count as being on it


@dataclass
class Chart:
    """The played form: one entry per chord, with its position in beats from bar 1."""

    key: str
    chart_key: str
    beats_per_bar: int
    starts: np.ndarray                       # beats
    end: float
    chords: list[str]                        # sounding
    shown: list[str]                         # as this player reads them
    harmony: Any = None                      # mission_span_take_evaluation.Harmony
    form_bars: int = 0


@dataclass
class LineFacts:
    ok: bool = False
    why: str = ""
    follows: bool = False                    # fits these chords clearly better than other bars would
    arrivals: list[dict[str, Any]] = field(default_factory=list)
    approaches: list[dict[str, Any]] = field(default_factory=list)
    stuck: list[dict[str, Any]] = field(default_factory=list)
    across: float = 0.0                      # share of chord changes that fall inside a phrase
    restarts: float = 0.0                    # share of changes where the line stops and starts again
    ideas: list[dict[str, Any]] = field(default_factory=list)
    same_rhythm: float = 0.0                 # share of busy bars that repeat the most common rhythm
    bars_played: int = 0


# --------------------------------------------------------------------------- the chart
def _split_bar(bar: str) -> list[str]:
    try:
        from song_card_guidance import _bar_chords

        return [str(c) for c in _bar_chords(bar)]
    except Exception:
        return [c.strip() for c in str(bar or "").replace(" ", "|").split("|") if c.strip()]


def build_chart(bars: Sequence[str], *, key: str, loops: int = 1, meter: str = "4/4",
                shown_bars: Sequence[str] | None = None, shown_key: str = "") -> Chart | None:
    """``bars``: the sounding chord(s) of every bar of one pass. None when the chords cannot be read."""
    from melodic_pattern_engine import build_context
    from mission_span_take_evaluation import Harmony
    from music_theory import semitone_distance
    from songs.meter import meter_timing

    beats = int(meter_timing(100, str(meter or "4/4")).pulses_per_bar)
    shown_bars = list(shown_bars) if shown_bars and len(shown_bars) == len(bars) else list(bars)
    shown_key = shown_key or key
    one: list[tuple[float, str, str]] = []
    last: tuple[str, str] | None = None
    for i, (bar, seen) in enumerate(zip(bars, shown_bars)):
        a, b = _split_bar(bar), _split_bar(seen)
        if len(b) != len(a):
            b = a
        if not a and last is not None:
            continue                                         # a repeat sign or an empty bar holds the chord
        for k, (c, d) in enumerate(zip(a, b)):
            if (c, d) != last:
                one.append((i * beats + k * beats / max(1, len(a)), c, d))
                last = (c, d)
    if not one:
        return None
    total = float(len(bars) * beats)
    rows = [(s + n * total, c, d) for n in range(max(1, int(loops or 1))) for s, c, d in one]
    try:
        seen_ctx = {d: build_context(shown_key, d) for d in {r[2] for r in rows}}
        heard_ctx = {c: build_context(key, c) for c in {r[1] for r in rows}}
        shift = int(semitone_distance(key, shown_key) or 0) % 12 if shown_key != key else 0
    except Exception:
        return None
    harmony = Harmony([heard_ctx[r[1]] for r in rows], [seen_ctx[r[2]] for r in rows], [r[2] for r in rows], shift)
    return Chart(key=key, chart_key=shown_key, beats_per_bar=beats, starts=np.asarray([r[0] for r in rows]),
                 end=total * max(1, int(loops or 1)), chords=[r[1] for r in rows], shown=[r[2] for r in rows],
                 harmony=harmony, form_bars=len(bars))


#: The chart of the Multitrack page now open (session only): ``{bars, key, loops, meter, owners}``.
CHART_KEY = "_mt_chart_followed"


def _owners_now(session_state: Any) -> list[str]:
    try:
        from multitrack_work_state import _song_owner_keys

        return [str(k) for k in _song_owner_keys(session_state)]
    except Exception:
        return []


def remember_chart(session_state: Any, bars: Sequence[str], *, key: str, loops: Any = 1, meter: str = "4/4") -> None:
    """The sounding chords the players follow on this page: sections, order, key and repeats as chosen there."""
    chart = {"bars": [str(b or "") for b in (bars or [])], "key": str(key or ""), "loops": max(1, int(loops or 1)),
             "meter": str(meter or "4/4")}
    if session_state.get(CHART_KEY) != chart:
        session_state[CHART_KEY] = chart


def chart_for_send(session_state: Any) -> dict[str, Any]:
    """The chart for a mix being sent: {} when the recordings belong to another song than the one shown."""
    chart = session_state.get(CHART_KEY)
    if not isinstance(chart, Mapping) or not chart.get("bars") or not chart.get("key"):
        return {}
    try:
        from multitrack_work_state import recording_owned_by

        if not recording_owned_by(session_state, _owners_now(session_state)):
            return {}
    except Exception:
        pass
    return dict(chart)


def chart_for_player(chart: Mapping[str, Any], instrument: str, *, recorded_key: str = "",
                     session_state: Any = None) -> Chart | None:
    """The chart with chord and note names as this player reads them. None when it was recorded in another key."""
    key = str(chart.get("key") or "")
    if recorded_key:
        try:
            from song_card_keys import same_key

            same = bool(same_key(recorded_key, key))
        except Exception:
            same = recorded_key.strip() == key.strip()
        if not same:
            return None
    bars = [str(b) for b in (chart.get("bars") or [])]
    shown, shown_key = bars, key
    try:
        from multitrack_layer_chords import layer_chart_key, project_chords_for_layer

        read_key, _mode = layer_chart_key(key, instrument, session_state)
        if read_key and read_key != key:
            shown = project_chords_for_layer(bars, concert_key=key, instrument=instrument, session_state=session_state)
            shown_key = str(read_key)
    except Exception:
        shown, shown_key = bars, key
    return build_chart(bars, key=key, loops=int(chart.get("loops") or 1), meter=str(chart.get("meter") or "4/4"),
                       shown_bars=shown, shown_key=shown_key)


# --------------------------------------------------------------------------- the line against the chart
def _fit(pcs: np.ndarray, beats: np.ndarray, chart: Chart, shift_bars: int) -> float:
    at = (beats + shift_bars * chart.beats_per_bar) % chart.end
    idx = np.searchsorted(chart.starts, at, side="right") - 1
    return float(np.mean([pc in chart.harmony.concert[i].chord_pcs for pc, i in zip(pcs, idx)]))


def _motifs(beats: np.ndarray, midi: np.ndarray, ends: np.ndarray, chart: Chart) -> list[dict[str, Any]]:
    """An idea of 4+ notes that returns with the same rhythm: exactly, moved, or with a changed ending."""
    gaps = beats[1:] - ends[:-1]
    heads = [0] + [int(i) + 1 for i in np.flatnonzero(gaps >= 0.75)]
    cells = []
    for h, nxt in zip(heads, heads[1:] + [len(beats)]):
        if nxt - h < 4:
            continue
        seg = slice(h, min(nxt, h + 7))
        rhythm = np.round((beats[seg] - beats[h]) * 2) / 2
        cells.append((h, rhythm, midi[seg] - midi[h], len(rhythm)))
    out: list[dict[str, Any]] = []
    for i, (h, rhythm, shape, n) in enumerate(cells):
        for h2, rhythm2, shape2, n2 in cells[i + 1:i + 5]:
            m = min(n, n2, 6)
            if m < 4 or not np.array_equal(rhythm[:m], rhythm2[:m]) or np.ptp(np.diff(rhythm[:m])) == 0 and m < 5:
                continue                                     # plain even notes repeat by accident
            up, up2 = np.sign(np.diff(shape[:m])), np.sign(np.diff(shape2[:m]))
            if float(np.mean(up == up2)) < 0.75:
                continue
            exact = np.array_equal(shape[:m], shape2[:m])
            moved = bool(midi[h] != midi[h2])
            out.append({"first": h, "again": h2, "how": "repeated" if exact and not moved else "moved" if exact else "varied"})
            break
    return out


def line_facts(sig: Mapping[str, Any], chart: Chart | None, bpm: float | None) -> LineFacts:
    """What the recorded line does with the song's harmony and its own ideas."""
    notes = list(sig.get("notes") or [])
    if chart is None or not bpm:
        return LineFacts(why="no chord chart")
    if len(notes) < 24:
        return LineFacts(why="too few clear notes")
    if getattr(sig.get("feel"), "other_tempo", False):
        return LineFacts(why="this recording follows another tempo than the project")
    if sig.get("feel") is not None:
        from multitrack_time_feel import time_verdict

        if time_verdict(sig["feel"], lead=True) == "tempo_unsure":
            return LineFacts(why="this recording's tempo cannot be told from the project's")
    beat = 60.0 / float(bpm)
    offset = float(sig.get("placement_sec") or 0.0)
    pos = (np.asarray([n["t"] for n in notes]) + offset) / beat
    end = pos + np.asarray([n["dur"] for n in notes]) / beat
    midi = np.asarray([int(n["midi"]) for n in notes])
    keep = (pos >= -0.5) & (pos < chart.end)
    pos, end, midi = pos[keep], end[keep], midi[keep]
    feel = sig.get("feel")
    if pos.size < 24:
        return LineFacts(why="too few clear notes")
    if feel is not None and getattr(feel, "confident", False) and getattr(feel, "tempo_track", ()):
        # A player who speeds up or slows down leaves the chart: only the part before that can be compared with it.
        when = np.arange(float(pos[0]), float(pos[-1]) + 1.0)
        rate = np.interp(when, [x[0] / beat for x in feel.tempo_track], [x[1] / 100.0 for x in feel.tempo_track])
        lost = np.concatenate([[0.0], np.cumsum(np.diff(when) * (rate[1:] + rate[:-1]) / 2.0)]) 
        gone = np.flatnonzero(np.abs(lost) > 0.4)
        if gone.size:
            early = pos < when[gone[0]]
            pos, end, midi = pos[early], end[early], midi[early]
            if pos.size < 24:
                return LineFacts(why="the line moves away from the recording's bars")
    facts = LineFacts(ok=True)
    h = chart.harmony
    index = np.searchsorted(chart.starts, pos + _EARLY, side="right") - 1
    index = np.clip(index, 0, len(chart.chords) - 1)
    ppb = chart.beats_per_bar
    rounded = np.round(pos).astype(int)
    on_beat = np.abs(pos - rounded) <= _STRONG
    strong = on_beat & (rounded % (2 if ppb == 4 else ppb) == 0)
    weighty = strong | ((end - pos) >= 0.9)

    # Does the line fit these chords better than it would fit other bars of the same form?
    if weighty.sum() >= 16 and len(set(chart.chords)) >= 3:
        pcs, where = midi[weighty] % 12, pos[weighty] + _EARLY
        real = _fit(pcs, where, chart, 0)
        period = max(4, chart.form_bars)
        others = [_fit(pcs, where, chart, k) for k in range(1, period)]
        others = [v for v in others if v < 0.999]
        if len(others) >= 3:
            facts.follows = real >= float(np.percentile(others, 90)) and real >= float(np.mean(others)) + 0.08

    # Arrivals: the note on a chord change is the 3rd or 7th, reached by step from the chord before.
    for i in range(1, pos.size):
        c, prev = int(index[i]), int(index[i - 1])
        if c != prev + 1:
            continue
        late = pos[i] - chart.starts[c]
        if not (-0.6 <= late <= 0.3) or end[i] - pos[i] < 0.4:
            continue
        pc = int(midi[i]) % 12
        step = abs(int(midi[i]) - int(midi[i - 1]))
        if pc in h.guide(c) and 1 <= step <= 2 and pos[i] - pos[i - 1] <= 1.5:
            facts.arrivals.append({
                "t": float(pos[i] * beat), "note": h.name(pc, c), "role": h.role(pc, c), "chord": h.chord(c),
                "from_note": h.name(int(midi[i - 1]) % 12, prev), "from_chord": h.chord(prev), "half_step": step == 1})

    # Chromatic approaches: a short note outside the chord's scale that moves a half step into a chord note.
    for i in range(1, pos.size):
        c, prev = int(index[i]), int(index[i - 1])
        pc, before = int(midi[i]) % 12, int(midi[i - 1]) % 12
        if (abs(int(midi[i]) - int(midi[i - 1])) == 1 and not h.in_scale(before, prev) and h.is_chord_tone(pc, c)
                and on_beat[i] and not strong[i - 1] and pos[i] - pos[i - 1] <= 1.0 and end[i - 1] - pos[i - 1] <= 0.8):
            facts.approaches.append({"t": float(pos[i] * beat), "note": h.name(pc, c), "chord": h.chord(c),
                                     "from_note": h.neighbour_name(before, pc, c)})

    # A long note that does not belong to the chord, starts on a strong beat, and is left hanging.
    for i in range(pos.size):
        c = int(index[i])
        pc = int(midi[i]) % 12
        in_this_chord = min(end[i], chart.starts[c + 1] if c + 1 < len(chart.starts) else chart.end) - max(pos[i], chart.starts[c])
        if in_this_chord < 1.4 or not strong[i] or h.is_chord_tone(pc, c) or h.in_scale(pc, c):
            continue
        nxt = int(midi[i + 1]) - int(midi[i]) if i + 1 < pos.size else 99
        if abs(nxt) <= 2 and pos[i + 1] - end[i] < 0.5:
            continue                                         # it resolves by step: a tension, not a mistake
        facts.stuck.append({"t": float(pos[i] * beat), "note": h.name(pc, c), "chord": h.chord(c)})

    # Phrases across the changes.
    inside = stops = seen = 0
    for c in range(1, len(chart.starts)):
        s = chart.starts[c]
        near = np.flatnonzero((pos > s - 2.0) & (pos < s + 2.0))
        if near.size < 3:
            continue
        before = [i for i in near if pos[i] < s - _EARLY]
        after = [i for i in near if pos[i] >= s - _EARLY]
        if not before or not after:
            continue
        seen += 1
        gap = pos[after[0]] - end[before[-1]]
        inside += gap < 0.4
        stops += gap >= 0.4 and abs(pos[after[0]] - s) <= 0.3
    if seen >= 6:
        facts.across, facts.restarts = inside / seen, stops / seen

    for m in _motifs(pos, midi, end, chart):
        facts.ideas.append({"t": float(pos[m["first"]] * beat), "again": float(pos[m["again"]] * beat), "how": m["how"]})

    bars: dict[tuple[float, ...], int] = {}
    total = 0
    for b in range(int(pos[-1] // ppb) + 1):
        members = pos[(pos >= b * ppb) & (pos < (b + 1) * ppb)]
        if members.size >= 3:
            total += 1
            cell = tuple(np.unique(np.round((members - b * ppb) * 2) / 2).tolist())
            bars[cell] = bars.get(cell, 0) + 1
    facts.bars_played = total
    if total >= 8:
        facts.same_rhythm = max(bars.values()) / total
    return facts


# --------------------------------------------------------------------------- what the musician reads
def _spread(rows: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    """A few moments spread over the take, not three from the same bar."""
    if len(rows) <= n:
        return rows
    return [rows[int(round(i * (len(rows) - 1) / max(1, n - 1)))] for i in range(n)] if n > 1 else [rows[len(rows) // 2]]


def harmony_lines(facts: LineFacts, *, level: str, instrument: str = "") -> tuple[list[str], list[dict[str, str]]]:
    """(what went well, what to work on) about the song itself. Empty when nothing is clear enough."""
    if not facts.ok:
        return [], []
    good: list[tuple[float, str]] = []
    work: list[tuple[float, str, str, str]] = []
    if facts.arrivals and facts.follows:
        a = max(facts.arrivals, key=lambda r: (r["half_step"], r["role"] == "3rd"))
        extra = f", and you do this {len(facts.arrivals)} times" if len(facts.arrivals) >= 3 else ""
        good.append((3.0, say(
            level, "Your notes change when the chords change. That makes the song easy to hear.",
            f"You lead into the chords well: at {clock(a['t'])}, {a['from_note']} moves to {a['note']}, the {a['role']} of "
            f"{a['chord']}, just as the chord arrives{extra}.",
            f"Your line carries the harmony: at {clock(a['t'])}, {a['from_note']} over {a['from_chord']} resolves to {a['note']}, "
            f"the {a['role']} of {a['chord']}{extra}.")))
    elif facts.follows:
        good.append((2.4, say(
            level, "Your notes fit the chords of the song.", "Your strong notes follow the chords of the song.",
            "The weight of your line follows the changes.")))
    if facts.follows and len(facts.approaches) >= 2 and level != "Beginner":
        marks = " and ".join(f"{r['from_note']} to {r['note']} at {clock(r['t'])}" for r in _spread(facts.approaches, 2))
        good.append((1.6, say(level, "", f"You lead into chord notes from a half step away, for example {marks}.",
                              f"You use half-step approaches with a clear target: {marks}.")))
    if facts.ideas:
        idea = next((i for i in facts.ideas if i["how"] != "repeated"), facts.ideas[0])
        what = {"repeated": "comes back", "moved": "comes back on different notes", "varied": "comes back with a change"}[idea["how"]]
        good.append((2.2, say(
            level, f"You play an idea at {clock(idea['t'])} and bring it back. That sounds like a melody.",
            f"The idea at {clock(idea['t'])} {what} at {clock(idea['again'])}, so your solo tells one story.",
            f"You develop material: the idea at {clock(idea['t'])} {what} at {clock(idea['again'])}.")))
    if facts.across >= 0.6 and level != "Beginner":
        good.append((1.2, say(level, "", "Your phrases keep going when the chord changes.",
                              "You phrase across the changes instead of starting again with every chord.")))
    if len(facts.stuck) >= 2:
        marks = " and ".join(clock(r["t"]) for r in _spread(facts.stuck, 2))
        one = facts.stuck[0]
        work.append((2.5, say(
            level, f"Some long notes do not fit the chord. Listen at {marks}.",
            f"A few long notes do not belong to the chord, for example {one['note']} over {one['chord']} at {clock(one['t'])}.",
            f"Some long outside notes are left hanging, for example {one['note']} over {one['chord']} at {clock(one['t'])}."),
            say(level, "Play that spot slowly. If a long note sounds wrong, move to the note just above or below it.",
                "Hold the note against the chord, then find the closest chord note and move there.",
                "Keep the note if you like its color, but resolve it by step before the chord changes."), "chords"))
    if facts.restarts >= 0.5 and facts.across < 0.35 and level != "Beginner":
        work.append((2.0, say(level, "", "You start a new phrase with almost every chord.",
                              "Most phrases begin again on the chord change, so the line sounds chord by chord."),
                     say(level, "", "Play one phrase that starts before the chord changes and ends after it.",
                         "Start a phrase in the second half of one chord and finish it in the middle of the next."), "phrases"))
    if facts.same_rhythm >= 0.6 and facts.bars_played >= 8 and level != "Beginner":
        work.append((1.4, "Many bars use the same rhythm.", say(
            level, "", "Keep the notes of one phrase and change only its rhythm.",
            "Take your first phrase and play it again starting one beat later."), "rhythm"))
    n_good, n_work = {"Beginner": (1, 1), "Advanced": (2, 1)}.get(level, (1, 1))
    good.sort(key=lambda r: -r[0])
    work.sort(key=lambda r: -r[0])
    work = [w for w in work if w[3] != "rhythm" or len(work) == 1]      # an idea for next time, not a problem
    return [g[1] for g in good[:n_good]], [{"key": w[3], "what": w[1], "how": w[2]} for w in work[:n_work]]


def conversation_lines(signals: Sequence[Mapping[str, Any]], *, level: str, bpm: float | None) -> list[str]:
    """Two lead players answering each other: one starts just after the other ends, again and again."""
    if not bpm:
        return []
    beat = 60.0 / float(bpm)
    phrases: list[tuple[str, list[tuple[float, float]]]] = []
    for s in signals:
        notes = list(s.get("notes") or [])
        if s.get("kind") != "lead" or len(notes) < 12:
            continue
        off = float(s.get("placement_sec") or 0.0)
        runs: list[tuple[float, float]] = []
        start, stop = notes[0]["t"], notes[0]["t"] + notes[0]["dur"]
        for n in notes[1:]:
            if n["t"] - stop >= 1.0 * beat:
                runs.append((start + off, stop + off))
                start = n["t"]
            stop = n["t"] + n["dur"]
        runs.append((start + off, stop + off))
        phrases.append((str(s.get("name") or ""), [r for r in runs if r[1] - r[0] >= 1.5 * beat]))
    out: list[str] = []
    for i in range(len(phrases)):
        for j in range(i + 1, len(phrases)):
            (a, pa), (b, pb) = phrases[i], phrases[j]
            answers = [y[0] for x in pa for y in pb if -0.5 * beat <= y[0] - x[1] <= 3.0 * beat]
            backs = [x[0] for y in pb for x in pa if -0.5 * beat <= x[0] - y[1] <= 3.0 * beat]
            if len(answers) >= 2 and len(backs) >= 1 and len(answers) + len(backs) >= 0.5 * (len(pa) + len(pb)):
                where = clock(answers[0])
                out.append(say(level, f"{a} and {b} answer each other, like a conversation.",
                               f"{a} and {b} answer each other, for example at {where}.",
                               f"{a} and {b} trade phrases: {b} picks up {a}'s ending at {where}."))
    return out[:1]


__all__ = ["CHART_KEY", "Chart", "LineFacts", "build_chart", "chart_for_player", "chart_for_send", "conversation_lines", "harmony_lines", "line_facts", "remember_chart"]
