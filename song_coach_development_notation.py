"""Exact fractional durations on the shared pitch-spelling / beaming primitives.

Composition's general renderer rounds to eighths. Coaching split-chord examples
must not round a sixteenth-note harmonic arrival to a different time.
"""
from __future__ import annotations

from fractions import Fraction
from typing import Any


def development_abc(events: list[dict[str, Any]], tokens: list[str], *, key: str, meter: str,
                    bpm: int, title: str, clef: str, show_chords: bool = True, start_bar: int = 1, bar_labels=None) -> str:
    from composition_melody_notation import (
        _pitch_token_to_abc, abc_beat_group_eighths, composition_abc_key_field, join_abc_tokens_with_beams,
    )
    from composition_hum_transcription import is_compound_meter
    from song_coach_scope import _beats_per_bar, harmony_events
    compound = is_compound_meter(meter)
    unit = 1 if compound else 2
    bpb = _beats_per_bar(meter)
    timeline = harmony_events(tokens, meter=meter)
    k = composition_abc_key_field(key)
    state: dict = {}
    entries = []
    bar = 0
    labelled = set()
    expanded=[]
    for event in events:
        start=event["measure"]*bpb+event["beat"]
        end=start+event["duration_beats"]
        cuts=[start]+[h.start_beat for h in timeline if event["is_rest"] and start+1e-7<h.start_beat<end-1e-7]+[end]
        for a,b in zip(cuts,cuts[1:]):
            expanded.append({**event,"measure":int(a//bpb),"beat":a%bpb,"duration_beats":b-a})
    for e in expanded:
        measure, beat = int(e["measure"]), float(e["beat"])
        if measure != bar:
            entries.append(("|", False, None, True))
            state.clear()
            bar = measure
        duration = Fraction(str(e["duration_beats"])).limit_denominator(96)
        if duration <= 0 or abs(float(duration) - e["duration_beats"]) > 1e-7:
            raise ValueError("This timing cannot yet be represented accurately in the score.")
        length = duration * unit
        length_token = "" if length == 1 else str(length.numerator) if length.denominator == 1 else f"{length.numerator}/{length.denominator}"
        at = measure * bpb + beat
        h = next((h for h in timeline if h.start_beat <= at + 1e-7 < h.start_beat + h.beats), None)
        prefix = ""
        if show_chords and h and (abs(at - h.start_beat) < 1e-7 or abs(beat) < 1e-7):
            prefix = '"' + (h.chord or "N.C.").replace('"', "") + '"'
        if measure not in labelled:
            label = (bar_labels or {}).get(start_bar+measure, "")
            text = f"{start_bar+measure}" + (f" - {label}" if label else "")
            prefix = '"^' + text.replace('"', "").replace("\n", " ") + '"' + prefix
            labelled.add(measure)
        rest = e["is_rest"]
        pitch = ("x" if e.get("practice_space") else "z") if rest else _pitch_token_to_abc(e["pitch"], key=key, octave_shift=-1,
                                                    musical_spelling=True, bar_state=state)
        articulation = {"accent": "!>!", "staccato": ".", "tenuto": "!tenuto!"}.get(e.get("articulation"), "")
        dynamic = e.get("dynamic")
        dyn = f"!{dynamic}!" if dynamic in {"p", "mp", "mf", "f"} else ""
        slur = e.get("slur")
        opening = "(" if slur in {"start", "both"} and not rest else ""
        closing = ")" if slur in {"end", "both"} and not rest else ""
        token = prefix + opening + dyn + articulation + pitch + length_token + closing
        group = (measure, int(beat * unit // abc_beat_group_eighths(meter)))
        entries.append((token, not rest and length <= 1, group, bool(prefix) or rest))
    entries.append(("|", False, None, True))
    music = join_abc_tokens_with_beams(entries)
    return (f"X:1\nT:{title.replace(chr(10), ' ')}\nM:{meter}\nL:1/8\n"
            f"Q:{'3/8' if compound else '1/4'}={bpm}\nK:{k}" + (f" clef={clef}" if clef else "") + "\n" + music)
