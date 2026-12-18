"""Short, explicitly resolving chromatic vocabulary, with independent checks."""
from dataclasses import replace


def licensed(events, index, beats, stable):
    e = events[index]
    if e.is_rest or e.midi is None or e.duration_beats > .5 + 1e-7:
        return False
    if e.tone_role == "neighbor" and index + 2 < len(events):
        below, target = events[index + 1:index + 3]
        return (not below.is_rest and not target.is_rest and below.midi is not None and target.midi is not None and below.tone_role == "approach"
                and e.beat == beats - 1 and below.beat == beats - .5
                and below.measure == e.measure and below.duration_beats == .5
                and target.measure == e.measure + 1 and target.beat == 0
                and e.midi == target.midi + 1 and below.midi == target.midi - 1 and stable(target))
    if e.beat % 1 == 0:
        return False
    if index + 1 >= len(events):
        return False
    target = events[index + 1]
    if target.midi is None:
        return False
    contiguous = abs(e.measure * beats + e.beat + e.duration_beats -
                     (target.measure * beats + target.beat)) < 1e-6
    if e.tone_role == "passing":
        previous = events[index - 1] if index else None
        return (contiguous and previous is not None and previous.midi is not None and not previous.is_rest and not target.is_rest
                and (e.midi - previous.midi) * (target.midi - e.midi) > 0          # it passes through, in one direction
                and 1 <= abs(e.midi - previous.midi) <= 2 and 1 <= abs(target.midi - e.midi) <= 2
                and stable(previous) and stable(target))
    return (contiguous and not target.is_rest and abs(e.midi - target.midi) <= 1
            and stable(target))


def add_approaches(events, *, level, groove, window, beats):
    """Replace the final half beat before an existing landing, never its arrival."""
    jazz = any(s in groove.lower() for s in ("jazz", "swing", "blues"))
    anticipation = any(s in groove.lower() for s in ("pop", "bossa", "funk"))
    if level == "Beginner" or not (jazz or anticipation):
        return events, ()
    result = []
    count = 0
    enclosures = 0
    for i, e in enumerate(events):
        next_event = events[i + 1] if i + 1 < len(events) else None
        # Only approach a played downbeat; rests remain genuine breathing space.
        if (next_event and e.chord and not next_event.is_rest and next_event.beat == 0
                and next_event.measure == e.measure + 1 and e.beat + e.duration_beats == beats
                and e.duration_beats >= 1 and (e.measure % 2 == 1 or level == "Advanced")):
            midi = next_event.midi if anticipation else next_event.midi - 1
            if window[0] <= midi <= window[1]:
                # An enclosure replaces a one-beat note completely: not when a passing note was leading to it.
                led_to = bool(result) and result[-1].tone_role == "passing" and e.duration_beats <= 1
                if jazz and level == "Advanced" and e.measure % 2 == 1 and next_event.midi + 1 <= window[1] and not led_to:
                    if e.duration_beats > 1:
                        result.append(replace(e, duration_beats=e.duration_beats - 1))
                    result.append(replace(e, beat=beats - 1, duration_beats=.5,
                        midi=next_event.midi + 1, pitch=None, is_rest=False, tone_role="neighbor", slur=""))
                    result.append(replace(e, beat=beats - .5, duration_beats=.5,
                        midi=midi, pitch=None, is_rest=False, tone_role="approach", slur=""))
                    enclosures += 1
                    continue
                result.append(replace(e, duration_beats=e.duration_beats - .5))
                result.append(replace(e, beat=beats - .5, duration_beats=.5, midi=midi,
                                      pitch=None, is_rest=False, tone_role="approach", slur=""))
                count += 1
                continue
        result.append(e)
    notes = ((f"{count} anticipation(s) introduce the next landing note half a beat early, then repeat it on the downbeat. Compare that early arrival with the straight rhythm scaffold.",)
             if anticipation else (f"{count} short chromatic approach(es) enter half a beat before a played downbeat and resolve upward by semitone. Hear the arrival first, then add its approach.",)) if count else ()
    if enclosures:
        notes += (f"{enclosures} enclosure(s) surround the next downbeat target a semitone above and below before resolving. Practice the target alone, then its lower approach, then both enclosure notes.",)
    return result, notes


def add_passing_notes(events, *, level, groove):
    if level == "Beginner" or not any(s in groove.lower() for s in ("jazz", "swing", "blues")):
        return events, ()
    out = []
    count = 0
    for i, e in enumerate(events):
        target = events[i + 1] if i + 1 < len(events) else None
        if (target and not e.is_rest and not target.is_rest and e.duration_beats >= 1
                and target.measure == e.measure and abs(target.midi - e.midi) == 2
                and abs(e.beat + e.duration_beats - target.beat) < 1e-6
                and (target.beat - .5) % 1 != 0 and e.tone_role == target.tone_role == "chord_tone"):
            out.append(replace(e, duration_beats=e.duration_beats - .5))
            out.append(replace(e, beat=target.beat - .5, duration_beats=.5,
                               midi=(e.midi + target.midi) // 2, pitch=None, tone_role="passing", slur=""))
            count += 1
        else:
            out.append(e)
    return out, ((f"{count} weak-half-beat passing note(s) connect two stable notes by step. Remove them first, sing the two endpoints, then restore the connection.",) if count else ())
