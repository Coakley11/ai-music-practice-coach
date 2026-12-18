"""Where the music is, for a human: section, bar, beat, chord, repeat and what comes next.

ONE pure map built from the same bar list the backing track is rendered from (``chord_events``: one token per
bar, ``"C:2|G:2"`` for a bar with several chords, plus each bar's section name) and the same clock the
transport and the recorder publish (seconds from the start of the count-in). Nothing here keeps its own
timer: the page reads the published clock and looks the position up in this map, so the displayed bar,
beat, chord and section are by construction the audible ones.

* Bar numbers are the song's own bars (1..N); a looped selection restarts at bar 1 and says "Pass 2 of 3".
* A section is a run of bars with the same label. A label that comes back inside one pass (A, A, B, A) is
  marked "2 of 3" because the arrangement itself returns to it. Identical chords under different labels are
  NOT called a repeat.
* A bar with several chords splits on the beat weights chord_subdivisions parses for the backing audio.
"""
from __future__ import annotations

from typing import Any, Callable, Sequence

from chord_subdivisions import parse_subdivisions


def build_position_map(
    bar_tokens: Sequence[str],
    bar_sections: Sequence[str] | None,
    *,
    bar_sec: float,
    beats_per_bar: int = 4,
    count_in_sec: float = 0.0,
    loops: int = 1,
    project_chord: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    """``{"bars": [...], "sections": [...], "bar_sec", "beats_per_bar", "count_in_sec", "loops", "pass_sec"}``."""
    bar_sec = float(bar_sec or 0.0)
    bpb = max(1, int(beats_per_bar or 4))
    loops = max(1, int(loops or 1))
    names = [str(n or "").strip() for n in (bar_sections or [])]
    names += [""] * (len(bar_tokens) - len(names))
    project = project_chord or (lambda c: c)

    # --- sections of one pass: runs of the same label, and which time each label comes round
    spans: list[dict[str, Any]] = []
    for i, name in enumerate(names[: len(bar_tokens)]):
        if spans and spans[-1]["name"] == name:
            spans[-1]["last_bar"] = i + 1
        else:
            spans.append({"name": name, "first_bar": i + 1, "last_bar": i + 1})
    totals: dict[str, int] = {}
    for sp in spans:
        totals[sp["name"]] = totals.get(sp["name"], 0) + 1
    seen: dict[str, int] = {}
    for k, sp in enumerate(spans):
        seen[sp["name"]] = seen.get(sp["name"], 0) + 1
        sp["return_no"] = seen[sp["name"]]
        sp["returns"] = totals[sp["name"]]
        sp["index"] = k

    # --- bars with their chords, per pass
    bars: list[dict[str, Any]] = []
    span_of_bar = {}
    for sp in spans:
        for b in range(sp["first_bar"], sp["last_bar"] + 1):
            span_of_bar[b] = sp["index"]
    n = len(bar_tokens)
    beat_sec = bar_sec / bpb if bpb else 0.0
    for p in range(loops):
        for i, token in enumerate(bar_tokens):
            start = float(count_in_sec) + (p * n + i) * bar_sec
            subs = parse_subdivisions(token, beats_per_bar=float(bpb)) or []
            chords, cursor = [], 0.0
            for s in subs:
                chords.append({"chord": project(str(s.chord)), "beat": round(cursor, 3), "push": bool(getattr(s, "push", False))})
                cursor += float(s.weight)
            if not chords:
                chords = [{"chord": "", "beat": 0.0, "push": False}]
            bars.append({"bar": i + 1, "pass": p + 1, "start": round(start, 4), "end": round(start + bar_sec, 4),
                         "span": span_of_bar.get(i + 1, 0), "chords": chords})
    return {"bars": bars, "sections": spans, "bar_sec": bar_sec, "beat_sec": beat_sec, "beats_per_bar": bpb,
            "count_in_sec": float(count_in_sec), "loops": loops, "bars_per_pass": n, "pass_sec": n * bar_sec}


def locate(pmap: dict[str, Any], t: float) -> dict[str, Any]:
    """The position at ``t`` seconds from the start of the count-in (the JS strip does the same lookup)."""
    t = float(t)
    ci = float(pmap.get("count_in_sec") or 0.0)
    if t < ci:
        beat_sec = float(pmap.get("beat_sec") or 0.0) or 1.0
        return {"state": "count-in", "beat": int(t / beat_sec) + 1}
    for b in pmap["bars"]:
        if b["start"] <= t < b["end"]:
            beat_f = (t - b["start"]) / (float(pmap["beat_sec"]) or 1.0)
            chord = b["chords"][0]["chord"]
            for c in b["chords"]:
                if beat_f + 1e-9 >= c["beat"]:
                    chord = c["chord"]
            sp = pmap["sections"][b["span"]]
            nxt = pmap["sections"][b["span"] + 1] if b["span"] + 1 < len(pmap["sections"]) else None
            return {"state": "playing", "bar": b["bar"], "beat": int(beat_f) + 1, "pass": b["pass"], "chord": chord,
                    "section": sp["name"], "section_return": (sp["return_no"], sp["returns"]),
                    "next": ({"name": nxt["name"], "bar": nxt["first_bar"]} if nxt else None)}
    return {"state": "end"}


def section_label(sp: dict[str, Any]) -> str:
    name = sp["name"] or "Song"
    if sp.get("returns", 1) > 1:
        return f"{name} ({sp['return_no']} of {sp['returns']})"
    return name


__all__ = ["build_position_map", "locate", "section_label"]
