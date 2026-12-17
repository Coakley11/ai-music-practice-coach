"""Explicit thematic transformations before the shared harmonic/register fitting.

The reference remains immutable. All output contains timed rests, so shortening
an idea never shifts the backing or the next phrase.
"""
from dataclasses import replace

from practice_melody_model import MelodyEvent


def develop_reference(reference, *, bars, beats, role, level, groove, tempo,
                      anchor, instrument, ordinal, focus="", seed=0):
    sounding = [e for e in reference if not e.is_rest]
    if not sounding:
        return None, ()
    bass = "bass" in instrument.lower() and not any(w in instrument.lower() for w in ("bassoon", "bass clarinet"))
    lyrical = "melodic" in focus.lower() or "melody" in focus.lower()
    if level != "Beginner":
        from song_coach_line import bass_line, develop_line

        compound = abs(beats - 6) < 1e-6 or abs(beats - 12) < 1e-6
        if bass and not lyrical:
            return bass_line(reference, bars=bars, beats=beats, level=level, groove=groove, anchor=anchor, compound=compound)
        return develop_line(reference, bars=bars, beats=beats, role=role, level=level, groove=groove, anchor=anchor,
                            instrument=instrument, ordinal=ordinal, seed=seed, lyrical=lyrical, compound=compound)
    first = sounding[0].midi
    family = groove.lower()
    ballad = "ballad" in family
    funk = "funk" in family
    latin = any(s in family for s in ("bossa", "latin", "samba"))
    blues = "blues" in family
    pop = "pop" in family
    tenor = "tenor" in instrument.lower() and "sax" in instrument.lower()
    flute = "flute" in instrument.lower()
    # Beginners hear a literal cell; faster tempos also keep the cell short.
    count = min(len(sounding), 3 if level == "Beginner" or tempo >= 180 else 5)
    if tenor:
        count = min(count, 3)
    elif flute:
        count = min(count, 4)
    cell = sounding[:count]
    origin = cell[0].measure * beats + cell[0].beat
    scale = 2.0 if ballad and level != "Beginner" else 1.0
    if tenor and not ballad and level != "Beginner":
        scale = 1.5
    fragment = role == "develop" and level != "Beginner"
    if fragment:
        cell = cell[:max(2, len(cell) // 2)]
    displacement = .5 if level != "Beginner" and (funk or latin or role == "develop") else 0.0
    if funk and level == "Advanced":
        displacement = .25
    if pop or blues:
        displacement = 0.0
    if level == "Advanced" and role == "answer":
        displacement = 1.0
    notes = []
    wind = any(s in instrument.lower() for s in ("sax", "trumpet", "trombone", "flute", "clarinet", "voice"))
    bass = "bass" in instrument.lower() and "bassoon" not in instrument.lower()
    if bass:
        # A bass study supplies the pulse and a small recurring contour rather
        # than imitating a wind's utterance/breath alternation. Chord fitting
        # below still decides the actual pitches in the sounding bass register.
        for bar in range(bars):
            for beat in range(int(beats)):
                source = cell[beat % len(cell)]
                delta = max(-5, min(5, source.midi - first))
                notes.append(MelodyEvent(bar, float(beat), 1., False, midi=anchor + delta))
        return notes, ("Bass role: keep a quarter-note pulse and recall a compact version of the source contour; hear how the notes support each chord. This is a melodic bass study, not a complete walking-bass arrangement.",)
    for bar in range(bars):
        # Alternate utterances and space rather than filling every bar with notes.
        if bar % 2 and (level == "Beginner" or wind or ballad or blues):
            notes.append(MelodyEvent(bar, 0, beats, True))
            continue
        cursor = 0.0
        step = (bar // 2) % 3 if fragment and not pop else 0
        for e in cell:
            at = (e.measure * beats + e.beat - origin) * scale + displacement
            if at >= beats - .5:
                break
            if at < cursor:
                continue
            if at > cursor:
                notes.append(MelodyEvent(bar, cursor, at - cursor, True))
            duration = min(e.duration_beats * scale, beats - at - .5)
            if duration <= 0:
                break
            delta = e.midi - first
            if role == "answer" and level != "Beginner":
                delta = -delta
            # A small sequence changes contour placement, then harmony fitting
            # chooses the actual arrival notes for the sounding chord.
            midi = anchor + delta + step * 2
            notes.append(replace(e, measure=bar, beat=at, duration_beats=duration,
                                 midi=midi, pitch=None, slur="", dynamic=""))
            cursor = at + duration
        if cursor < beats:
            notes.append(MelodyEvent(bar, cursor, beats - cursor, True))
    explanation = [f"Recall the opening {len(cell)}-note cell; leave space after each short phrase."]
    if fragment:
        explanation.append("Use a shorter part of the opening, then move its shape upward in small steps. Listen to where it lands on each chord.")
    if displacement:
        explanation.append(f"Delay the cell by {displacement:g} beat: the recognizable contour now enters at a different rhythmic position.")
    if ballad:
        explanation.append("Lengthen the source rhythm for the ballad and leave alternate bars open.")
    if blues:
        explanation.append("Repeat a short blues call on the beat and leave the next bar open for a response of your own.")
    if pop:
        explanation.append("Keep the hook's rhythmic placement and starting register stable; let the chord arrivals change its color.")
    if role == "answer" and level != "Beginner":
        explanation.append("Reverse the opening contour to answer it; harmonic fitting may change individual intervals.")
    if wind:
        explanation.append("Alternate played bars with a full bar for breathing and listening to the accompaniment.")
    if tenor and not ballad and level != "Beginner":
        explanation.append("Tenor phrasing: stretch the cell by half again and limit it to three notes, favoring a broad vocal gesture over a busy run.")
    if flute:
        explanation.append("Flute phrasing: keep the cell to four notes or fewer and use the open bar to release the phrase and breathe.")
    return notes, tuple(explanation)


def instrument_expression(events, instrument):
    """Add idiomatic releases only where the shared focus supplied no mark."""
    name = instrument.lower()
    out = []
    for i, e in enumerate(events):
        if e.is_rest or e.articulation:
            out.append(e)
            continue
        after = events[i + 1] if i + 1 < len(events) else None
        if "flute" in name and e.duration_beats <= .5 and (after is None or after.is_rest):
            e = replace(e, articulation="staccato")
        elif "tenor" in name and "sax" in name and e.duration_beats >= 1:
            e = replace(e, articulation="tenuto")
        elif "bass" in name and "bassoon" not in name:
            e = replace(e, articulation="tenuto", slur="")
        out.append(e)
    return out
