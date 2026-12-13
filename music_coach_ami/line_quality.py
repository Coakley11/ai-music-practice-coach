"""Measurable melodic quality of a line (AMI M3, owner 2026-12-13).

These numbers are evidence, not the whole judgement: a line that only minimises intervals and repeats one pitch scores badly here
too (flatness, repeated notes and trills are penalised), because the owner asked for a musical result, not the smallest intervals.
Events may be dicts or objects with ``spelled``/``octave``/``duration``/``beat``/``bar_index``/``chord``.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Iterable


def _get(ev: Any, key: str, default: Any = None) -> Any:
    return ev.get(key, default) if isinstance(ev, dict) else getattr(ev, key, default)


def _midi(ev: Any) -> int | None:
    spelled = str(_get(ev, "spelled", "") or "").strip()
    if not spelled or str(_get(ev, "duration", "")).startswith("rest"):
        return None
    from music_theory import midi_from_spelled_note

    return int(midi_from_spelled_note(spelled, octave=int(_get(ev, "octave", 4) or 4)))


@lru_cache(maxsize=512)
def chord_pcs(chord: str) -> tuple[tuple[int, ...], int | None, int | None]:
    """(chord-tone pitch classes, third, seventh) for a chord symbol, via the engine's own chord vocabulary."""
    from music_coach_ami.melodic_motion import chord_vocabulary
    from music_theory import pitch_class_from_spelled_note as pc

    v = chord_vocabulary(chord)
    tones = [int(pc(t)) % 12 for t in (v.get("chord_tones") or []) if t]
    third = tones[1] if len(tones) > 1 else None
    seventh = tones[3] if len(tones) > 3 else None
    return tuple(tones), third, seventh


def metrics(events: Iterable[Any]) -> dict[str, Any]:
    evs = list(events)
    notes = [(e, m) for e in evs if (m := _midi(e)) is not None]
    mids = [m for _, m in notes]
    iv = [b - a for a, b in zip(mids, mids[1:])]
    absiv = [abs(x) for x in iv]
    n_iv = max(1, len(absiv))
    strong = [(e, m) for e, m in notes if float(_get(e, "beat", 0.0) or 0.0) in (0.0, 2.0) and _get(e, "chord")]
    strong_ct = sum(1 for e, m in strong if m % 12 in chord_pcs(str(_get(e, "chord")))[0])
    changes = []
    prev_chord = None
    for e, m in notes:
        ch = str(_get(e, "chord", "") or "")
        if ch and ch != prev_chord:
            changes.append((e, m))
        prev_chord = ch or prev_chord
    guide = sum(1 for e, m in changes if m % 12 in {p for p in chord_pcs(str(_get(e, "chord")))[1:] if p is not None})
    run = best_run = 0
    last_dir = 0
    for x in iv:
        d = (x > 0) - (x < 0)
        run = run + 1 if d and d == last_dir else (1 if d else 0)
        last_dir = d or last_dir
        best_run = max(best_run, run)
    # A leap is "filled" when the next move turns back by step (how singers and players recover from a leap); an unfilled leap of
    # a fourth or more is the kind that breaks a phrase.
    filled = unfilled = 0
    for j, x in enumerate(iv):
        if abs(x) >= 5:
            nxt = iv[j + 1] if j + 1 < len(iv) else None
            if nxt is not None and nxt * x < 0 and abs(nxt) <= 2:
                filled += 1
            else:
                unfilled += 1
    trills = sum(1 for a, b, c in zip(mids, mids[1:], mids[2:]) if a == c and abs(b - a) <= 2 and a != b)
    rests = sum(1 for e in evs if str(_get(e, "duration", "")).startswith("rest"))
    return {
        "notes": len(mids),
        "rests": rests,
        "step_ratio": sum(1 for x in absiv if 1 <= x <= 2) / n_iv,
        "skip_ratio": sum(1 for x in absiv if 3 <= x <= 4) / n_iv,
        "mean_interval": sum(absiv) / n_iv,
        "leaps_ge_fifth": sum(1 for x in absiv if x >= 7),
        "octave_leaps": sum(1 for x in absiv if x >= 12),
        "max_leap": max(absiv) if absiv else 0,
        "filled_leaps": filled,
        "unfilled_leaps": unfilled,
        "repeated_ratio": sum(1 for x in absiv if x == 0) / n_iv,
        "trill_ratio": trills / n_iv,
        "longest_one_way_run": best_run,
        "range": (max(mids) - min(mids)) if mids else 0,
        "strong_beat_chord_tone_ratio": strong_ct / max(1, len(strong)),
        "chord_change_guide_tone_ratio": guide / max(1, len(changes)),
    }


def lyrical_score(events: Iterable[Any]) -> float:
    m = metrics(events)
    if not m["notes"]:
        return -99.0
    score = 3.0 * m["step_ratio"] + 1.0 * m["skip_ratio"] - 0.35 * m["mean_interval"]
    score -= 0.8 * m["unfilled_leaps"] + 2.0 * m["octave_leaps"]
    score += 0.4 * min(m["filled_leaps"], max(1, m["notes"] // 25))       # an intentional, recovered leap is part of a good line
    score -= 3.0 * m["repeated_ratio"] + 2.5 * m["trill_ratio"]
    score += 2.0 * m["strong_beat_chord_tone_ratio"] + 1.5 * m["chord_change_guide_tone_ratio"]
    score += 0.5 if m["rests"] else -1.0
    score -= 0.3 * max(0, m["longest_one_way_run"] - 7)
    score -= 2.0 if m["range"] < 7 else 0.0                                 # a flat line is not a melody
    return round(score, 4)


def lyrical_acceptance(events: Iterable[Any]) -> list[str]:
    """Problems that make a line unacceptable as a lyrical improvisation ([] = acceptable)."""
    m = metrics(events)
    problems = []
    if m["step_ratio"] + m["skip_ratio"] < 0.75:
        problems.append(f"only {round(100 * (m['step_ratio'] + m['skip_ratio']))} % of moves are steps or thirds")
    if m["octave_leaps"]:
        problems.append(f"{m['octave_leaps']} octave leap(s)")
    if m["unfilled_leaps"] > max(1, m["notes"] // 40):
        problems.append(f"{m['unfilled_leaps']} leaps of a fourth or more that the line does not recover from")
    if not m["rests"]:
        problems.append("no breathing points")
    if m["strong_beat_chord_tone_ratio"] < 0.7:
        problems.append("strong beats are not on chord tones")
    if m["repeated_ratio"] > 0.15:
        problems.append("too many repeated notes")
    if m["range"] < 7:
        problems.append("the line hardly moves")
    return problems


def style_score(events: Iterable[Any], steps: tuple[float, float] = (0.55, 0.85)) -> float:
    """How well a line fits a style (owner 2026-12-13, 2nd brief: expressive phrasing, not the smallest intervals). The share of steps
    should sit INSIDE the style's band - above it is as wrong as below it - and a line that mixes steps, thirds, fourths and the odd
    larger interval scores better than one that only ever does one thing (except a scalar run, which is meant to)."""
    m = metrics(events)
    if not m["notes"]:
        return -99.0
    lo, hi = steps
    sr = m["step_ratio"]
    score = -5.0 * max(0.0, lo - sr, sr - hi)
    evs = list(events)
    mids = [x for x in (_midi(e) for e in evs) if x is not None]
    absiv = [abs(b - a) for a, b in zip(mids, mids[1:])]
    if lo < 0.8 and absiv:
        classes = [sum(1 for x in absiv if a <= x <= b) / len(absiv) for a, b in ((1, 2), (3, 4), (5, 7), (8, 11))]
        score += 0.4 * sum(1 for c in classes if c >= 0.05)
    score += 2.0 * m["strong_beat_chord_tone_ratio"] + 1.5 * m["chord_change_guide_tone_ratio"]
    score += 0.5 if m["rests"] else -1.0
    score -= 2.0 * m["octave_leaps"] + 3.0 * m["repeated_ratio"] + 2.5 * m["trill_ratio"]
    score -= (0.5 if lo >= 0.45 else 0.15) * m["unfilled_leaps"]
    score -= 2.0 if m["range"] < 7 else 0.0
    score -= 0.3 * max(0, m["longest_one_way_run"] - (14 if lo >= 0.8 else 7))
    return round(score, 4)
