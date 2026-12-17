"""Harmonic interval and contour studies on the existing phrase timeline.

Retain the groove-specific rhythm and rests. Pitch relationships are preferences
inside the comfortable register, never permission to override sounding harmony.
"""
from dataclasses import replace

from song_coach_harmony import HOLDABLE, chord_facts, note_use

INTERVALS = {"Thirds": (3, 4), "Fourths": (5,), "Fifths": (7,), "Sixths": (8, 9)}
PATTERNS = {"Rise, rise, fall": (1, 1, -1), "Fall, fall, rise": (-1, -1, 1),
            "Arch and answer": (1, 1, -1, -1)}


def relationship_focus(focus):
    for name in INTERVALS:
        if focus == "Interval Development: " + name:
            return "interval", name
    for name in PATTERNS:
        if focus == "Pattern Development: " + name:
            return "pattern", name
    return None


def develop_relationships(events, *, focus, key, window, role, level="Intermediate", start_bar=1):
    selection = relationship_focus(focus)
    if not selection:
        return events, ()
    kind, name = selection
    notes = [(i, e) for i, e in enumerate(events) if not e.is_rest]
    result = list(events)
    previous = None
    matched = []
    group_attacks = {}
    from music_theory import spell_note_in_key
    for ordinal, (index, event) in enumerate(notes):
        facts = chord_facts(event.chord)
        if facts is None:
            continue  # ordinary harmonic validation reports unreadable chords
        options = [n for n in range(window[0], window[1] + 1)
                   if note_use(facts, n % 12, key=key).category in HOLDABLE]
        if not options:
            raise ValueError("No harmonic pitch fits this instrument's relationship study.")
        chosen = event.midi
        group = event.measure // 2
        attack = group_attacks.get(group,0)
        group_attacks[group] = attack+1
        if previous is not None:
            if kind == "interval":
                # State the interval near the opening of each two-bar thought,
                # rather than imposing it on every fourth attack regardless of
                # rhythm. The rest of the phrase connects and resolves.
                direction = (1 if (group//2)%2==0 else -1) * (-1 if role=="contrast" else 1)
                if attack == 1:
                    candidates = [n for n in options if n - previous.midi in
                                  tuple(direction * distance for distance in INTERVALS[name])]
                    if candidates:
                        chosen = min(candidates, key=lambda n: (abs(n - event.midi), n))
                        matched.append((previous, replace(event, midi=chosen)))
                else:
                    chosen = min(options, key=lambda n: (abs(n - event.midi) + 2 * max(0,abs(n-previous.midi)-2), abs(n-previous.midi), n))
            else:
                contour = PATTERNS[name]
                direction = contour[(ordinal - 1) % len(contour)] * (-1 if role == "contrast" else 1)
                if level=="Advanced" and (event.measure//4)%2:
                    direction=-direction
                candidates = [n for n in options if 1 <= (n - previous.midi) * direction <= 5]
                if candidates:
                    chosen = min(candidates, key=lambda n: (abs(abs(n - previous.midi) - 2), abs(n - event.midi), n))
                    matched.append((previous, replace(event, midi=chosen)))
                else:
                    chosen = min(options, key=lambda n: (abs(n - event.midi) + 2 * max(0,abs(n-previous.midi)-2), abs(n-previous.midi), n))
        current = replace(event, midi=chosen, pitch=spell_note_in_key(chosen % 12, key))
        result[index] = current
        previous = current
    if not matched:
        raise ValueError("This passage cannot demonstrate the selected interval or contour in the instrument register. Choose another relationship or passage.")
    examples = []
    for before, after in matched[:3]:
        names = [spell_note_in_key(e.midi % 12, key) + str(e.midi // 12 - 1) for e in (before, after)]
        examples.append(f"bar {start_bar + after.measure}: {names[0]} to {names[1]} over {after.chord} ({abs(after.midi - before.midi)} semitones)")
    label = "an opening gesture in " + name.lower() if kind == "interval" else "the " + name.lower() + " contour"
    details = (f"Develop {label} inside the existing groove rhythm: " + "; ".join(examples) + ".",
               "Keep chord arrivals clear and stay in a comfortable range. A connecting note may adjust the shape; keep its character and try another ending.")
    if level=="Advanced" and any(e.measure>=4 for e in events):
        details += ("Let the next four bars answer the opening: reverse the interval direction or contour while keeping its rhythm recognizable. Return to the opening direction in the next group.",)
    return result, details
