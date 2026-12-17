"""Explicit thematic transformations before the shared harmonic/register fitting.

The reference remains immutable. All output contains timed rests, so shortening
an idea never shifts the backing or the next phrase.
"""
from dataclasses import replace

from practice_melody_model import MelodyEvent


def develop_reference(reference, *, bars, beats, role, level, groove, tempo,
                      anchor, instrument, ordinal, focus=""):
    sounding = [e for e in reference if not e.is_rest]
    if not sounding:
        return None, ()
    if "melodic" in focus.lower() or "melody" in focus.lower():
        return melodic_reference(reference,bars=bars,beats=beats,role=role,level=level,groove=groove,anchor=anchor,instrument=instrument)
    if level == "Advanced" and "ballad" in groove.lower() and "bass" not in instrument.lower():
        return advanced_ballad_reference(reference, bars=bars, beats=beats, role=role, anchor=anchor)
    if level != "Beginner" and "bass" not in instrument.lower():
        return connected_reference(reference, bars=bars, beats=beats, role=role, level=level,
                                   groove=groove, tempo=tempo, anchor=anchor, instrument=instrument)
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


def advanced_ballad_reference(reference, *, bars, beats, role, anchor):
    """An eight-bar sentence: displaced answers, expansion, peak, recall, release.

    Sophistication comes from the relationship between gestures and space;
    this deliberately has fewer attacks than repeating quarter-note arpeggios.
    Exact harmonic fitting and register checks remain the shared engine's job.
    """
    source = [e for e in reference if not e.is_rest][:4]
    first = source[0].midi
    gestures = (
        ((0,1,0,0),(1,.5,1,0),(1.5,1.5,2,0),(3.5,.5,3,0)),
        ((.5,1.5,1,0),(2,1,2,0)),
        ((0,2.5,0,2),(3.5,.5,1,2)),
        ((.5,2.5,2,0),),
        ((0,.5,0,5),(.5,1,1,5),(1.5,1.5,2,5)),
        ((.5,1.5,2,2),(2,1.5,1,2)),
        ((0,1,0,0),(1.5,1.5,2,0)),
        ((.5,2.5,0,0),),
    )
    events = []
    scale = beats / 4
    for bar in range(bars):
        cursor = 0.
        phase = bar % 8
        for onset,duration,index,lift in gestures[phase]:
            onset, duration = onset * scale, duration * scale
            if onset > cursor:
                events.append(MelodyEvent(bar,cursor,onset-cursor,True))
            delta = source[index % len(source)].midi - first
            if role == "contrast" and phase < 6:
                delta = -delta
            events.append(MelodyEvent(bar,onset,duration,False,midi=anchor+delta+lift))
            cursor = onset + duration
        if cursor < beats:
            events.append(MelodyEvent(bar,cursor,beats-cursor,True))
    return events, (
        "The eight-bar sentence develops the opening through a delayed answer, a longer fragment, and a higher-register peak in its fifth bar. Its seventh bar recalls the opening before the final release.",
        "Compare the half-beat entrances and held endings with the opening's attacks. Space is part of the phrase; keep the pulse through the rests rather than filling them with extra notes.",
    )


def connected_reference(reference, *, bars, beats, role, level, groove, tempo, anchor, instrument):
    """Four-bar development cycles: statement, variation, fragment, release.

    Rhythm/contour always comes from the opening cell, including section contrast.
    Harmony fitting remains separate so the same idea can follow different changes.
    """
    source = [e for e in reference if e.measure == reference[0].measure]
    sounding = [e for e in source if not e.is_rest]
    if not sounding:
        source = list(reference)
        sounding = [e for e in source if not e.is_rest]
    first = sounding[0].midi
    cell = sounding[:8 if level == "Intermediate" else 12]
    if "tenor" in instrument.lower():
        cell = cell[:6]
    wind = any(x in instrument.lower() for x in ("flute", "sax", "trumpet", "clarinet", "voice"))
    ballad = "ballad" in groove.lower()
    from practice_melody_composer import style_family
    family=style_family(groove)
    funk=family=='funk'
    active = not ballad and family not in {'pop','funk'} and tempo < 180
    placements={
        'bossa':(0.,.5,.5,0.),
        'latin':(0.,.5,.5,0.),
        'samba':(0.,.5,0.,.5),
        'funk':(0.,.25 if level=='Advanced' else .5,.5,0.),
        'pop':(0.,0.,0.,0.),
        'blues':(0.,2/3,0.,0.),
    }.get(family,(0.,.5,0.,0.))
    notes = []
    for bar in range(bars):
        phase = bar % 4
        cursor = 0.
        delay = placements[phase] if not ballad else 0.
        if delay:
            notes.append(MelodyEvent(bar, 0, delay, True))
            cursor = delay
        stretch = 1.5 if "tenor" in instrument.lower() and phase in (1, 3) else 1.0
        if ballad and phase in (1,2):
            stretch=max(stretch,1.5)
        selected = cell[:max(2, len(cell)//2)] if phase == 2 else cell
        for index, e in enumerate(selected):
            # Retain source rests and offbeat entrances, including the statement.
            source_at = e.beat * stretch + delay
            if source_at > cursor:
                gap = min(source_at, beats) - cursor
                notes.append(MelodyEvent(bar, cursor, gap, True))
                cursor += gap
            if cursor >= beats - (.5 if wind or phase == 3 else 0):
                break
            delta = e.midi - first
            if (role in {"answer", "contrast"} and phase != 0) or phase == 3:
                delta = -delta
            # A second four-bar group develops the same contour toward a peak,
            # then releases it. It is not an unrelated freshly composed cell.
            arc = (0,5,2,0)[phase] if level=='Advanced' and (bar//4)%2 else 0
            target = anchor + delta + (2 if phase == 2 else 0) + arc
            duration = min(e.duration_beats * stretch, beats - cursor - (.5 if wind or phase == 3 else 0))
            if funk and phase in (1,2):
                duration=min(duration,.5)  # short syncopated figures, with real gaps
            if duration <= 0:
                break
            # Develop long values into connected eighths in active grooves.
            # Ballads retain sustained values; difficulty is not note density.
            if active and phase in (1, 2) and duration >= 1:
                for part in range(int(duration / .5)):
                    movement = (cell[(index + 1) % len(cell)].midi - first) if part % 2 else delta
                    notes.append(replace(e, measure=bar, beat=cursor, duration_beats=.5,
                                         midi=anchor + movement + (2 if phase == 2 else 0) + arc, pitch=None, slur="", dynamic=""))
                    cursor += .5
            else:
                notes.append(replace(e, measure=bar, beat=cursor, duration_beats=duration,
                                     midi=target, pitch=None, slur="", dynamic=""))
                cursor += duration
        if cursor < beats:
            notes.append(MelodyEvent(bar, cursor, beats - cursor, True))
    descriptions={
        'bossa':'The bossa answer and fragment enter half a beat later; sustain the offbeat shape rather than filling every gap.',
        'latin':'The Latin answer and fragment enter half a beat later, retaining the source contour through the syncopation.',
        'samba':'The samba answer and release enter off the beat, while the middle fragment keeps a clear pulse.',
        'funk':'The funk answer uses short displaced figures and actual spaces between attacks. Keep the source contour audible in the gaps.',
        'pop':'The pop version keeps a direct, recognizable pulse and changes the fragment and ending without automatically adding eighth-note runs.',
        'blues':'The blues answer enters late in the beat; the source contour answers that placement before the phrase releases.',
    }
    decisions=["The four-bar phrase recalls the opening cell, varies its rhythm, develops a fragment, then leaves space at the ending. Compare the first and third bars to hear the shared contour."]
    if family in descriptions:
        decisions.append(descriptions[family])
    if level=='Advanced' and bars>=8:
        decisions.append('In the second four-bar group, the answer rises toward a register peak, then the fragment descends toward the returning ending; the opening rhythm and contour link both groups.')
    return notes, tuple(decisions)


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


def melodic_reference(reference,*,bars,beats,role,level,groove,anchor,instrument=""):
    """A connected phrase arc, rather than repeated short Motif utterances.

    Source intervals color the phrase; harmony fitting still chooses usable
    pitches. Groove controls duration, and phrase endings create room to answer.
    """
    sounding=[e for e in reference if not e.is_rest]
    if not sounding:return None,()
    if level=="Beginner":
        return develop_reference(reference,bars=bars,beats=beats,role=role,level=level,
            groove=groove,tempo=100,anchor=anchor,instrument="",ordinal=0)
    low=groove.lower()
    ballad="ballad" in low
    durations=((1.5,.5,2.) if ballad else (.5,1.,.5,1.,1.) if any(w in low for w in ("bossa","samba","latin"))
        else (.25,.75,.5,.5,1.,1.) if "funk" in low else (1.,1.,2.) if "pop" in low
        else (.5,.5,1.,.5,.5,1.))
    notes=[];ordinal=0;origin=sounding[0].midi
    arc=(0,2,3,4,5,7,3,0) if level=="Advanced" else (0,2,5,2,0,-2,3,0)
    wind=any(w in instrument.lower() for w in ("sax","flute","clarinet","trumpet","voice"))
    for bar in range(bars):
        # A statement lasts several bars; its ending breathes before the answer.
        ending=bar%4==3 or bar==bars-1
        pause=1. if bar==bars-1 or (ending and level!="Advanced") else .5 if ending else 0.
        if wind and bar%2==1:pause=max(pause,.5)
        limit=beats-pause
        cursor=.5 if ballad and bar%4==0 else 0.
        if cursor:notes.append(MelodyEvent(bar,0,cursor,True))
        local_durations=durations
        if ballad:
            local_durations=((1.,2.5), (1.5,2.,.5), (.5,2.5,1.), (.5,2.5))[bar%4]
        if ballad and bar==6:ordinal=0
        index=0
        while cursor<limit-1e-7:
            source=sounding[ordinal%min(8,len(sounding))]
            duration=min(local_durations[index%len(local_durations)],limit-cursor)
            delta=source.midi-origin
            if role=="contrast":delta=-delta
            # The arc shapes several bars, not each successive chord root.
            pitch=anchor+delta+arc[bar%len(arc)]
            notes.append(replace(source,measure=bar,beat=cursor,duration_beats=duration,
                midi=pitch,pitch=None,slur="",dynamic=""))
            cursor+=duration;ordinal+=1;index+=1
        if cursor<beats:notes.append(MelodyEvent(bar,cursor,beats-cursor,True))
    recall=("The seventh bar recalls the opening shape as the longer phrase turns toward its ending.",) if ballad and bars>=7 else ()
    breadth=("Let the second half of the phrase carry the high point, then bring the opening shape back toward the ending.",) if level=="Advanced" else ()
    return notes,recall+breadth+("Carry the opening shape through a four-bar statement. Let it rise toward the middle, then relax into a longer ending and leave room for an answer.",
        "Hear the phrase as one line across the chord changes; the note-by-note explanations show where it lands.")
