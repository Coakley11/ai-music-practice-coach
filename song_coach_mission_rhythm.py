"""Rhythm-first Mission realization; source identity and constraints stay explicit."""
from collections import Counter
from dataclasses import replace
import math

from practice_melody_model import MelodyEvent
from song_coach_harmony import chord_facts


def needs_syncopation(level,groove):
    from practice_melody_composer import style_family
    return level!='Beginner' and style_family(groove) in {'swing','bossa','ballad','blues'}


def syncopated(events):
    return any(not e.is_rest and abs(e.beat-round(e.beat))>1e-6
               and e.beat+e.duration_beats>math.ceil(e.beat)+1e-6 for e in events)


def signature(events):
    return tuple((round(e.beat,6),round(e.duration_beats,6),e.is_rest) for e in events)


def realize(reference,events,tokens,ctx,window,level,groove,*,force_sync=False):
    from song_coach_scope import _beats_per_bar,harmony_events
    from music_theory import spell_note_in_key
    beats=_beats_per_bar(ctx.meter)
    timeline=harmony_events(tokens,meter=ctx.meter)
    if any(abs(h.start_beat/beats-round(h.start_beat/beats))>1e-6 for h in timeline):
        raise ValueError('Rhythm-first Mission development currently needs chord changes on bar lines; the original remains preserved.')
    require_sync=force_sync or needs_syncopation(level,groove)
    cell=[]
    if reference:
        for bar in sorted({e.measure for e in reference}):
            candidate=[e for e in reference if e.measure==bar]
            if (candidate and abs(candidate[0].beat)<1e-6 and not candidate[0].is_rest
                and abs(sum(e.duration_beats for e in candidate)-beats)<1e-6
                and (not require_sync or syncopated(candidate))):
                cell=candidate
                break
        if not cell:
            raise ValueError('The source rhythm cannot retain its cell while meeting this Mission\'s played chord arrivals and groove-specific syncopation. Choose another source; no unrelated rhythm was substituted.')
    else:
        # A concept-only Mission has no literal source rhythm to preserve.
        # This cell includes a clear offbeat hold and a breathing/rest ending.
        if abs(beats-4)>1e-6:
            raise ValueError('A concept-only rhythm-first Mission currently requires 4/4; explicit source rhythms can use other simple meters.')
        funk='funk' in groove.lower()
        units=[(.25,False),(.5,True),(.5,False),(.75,True),(1.,False),(.5,False),(.5,True)] if funk else [(.5,False),(1.,False),(.5,False),(1.,False),(.5,False),(.5,True)]
        at=0.
        for duration,rest in units:
            cell.append(MelodyEvent(0,at,duration,rest,midi=None if rest else 60));at+=duration
    first=next(e.midi for e in cell if not e.is_rest)
    anchor=next((e.midi for e in events if not e.is_rest),sum(window)//2)
    out=[]
    for bar,token in enumerate(tokens):
        harmony=next(h for h in timeline if h.start_beat<=bar*beats+1e-6<h.start_beat+h.beats)
        facts=chord_facts(harmony.chord) if harmony.chord else None
        if facts is None:
            raise ValueError('Rhythm-first Mission development needs readable sounding harmony in every bar.')
        pcs=list(dict.fromkeys(t.pc for t in facts.stable if t.pc in facts.charted_pcs))[:3]
        pitches=[n for n in range(window[0],window[1]+1) if n%12 in pcs]
        if not pitches:
            raise ValueError('No simple chord-tone palette fits this instrument register.')
        for e in cell:
            if e.is_rest:
                out.append(replace(e,measure=bar,chord=harmony.chord));continue
            delta=e.midi-first
            # Keep a recognizable contour while pitches remain secondary.
            wanted=anchor+(-delta if bar%4==3 else delta)
            midi=min(pitches,key=lambda n:(abs(n-wanted),n))
            out.append(replace(e,measure=bar,midi=midi,pitch=spell_note_in_key(midi%12,ctx.concert_key),
                               chord=harmony.chord,tone_role='chord_tone'))
    return out


def validate(events,timeline,beats,level,groove):
    problems=[]
    bars=sorted({e.measure for e in events})
    patterns=[signature([e for e in events if e.measure==bar]) for bar in bars]
    if not patterns or Counter(patterns).most_common(1)[0][1]/len(patterns)<.6:
        problems.append('The rhythm-first Mission needs a recurring rhythmic cell in at least 60 percent of its bars.')
    if needs_syncopation(level,groove) and not syncopated(events):
        problems.append('The rhythm-first Mission needs a syncopated hold for this groove and level.')
    for h in timeline:
        notes=[e for e in events if not e.is_rest and h.start_beat-1e-6<=e.measure*beats+e.beat<h.start_beat+h.beats-1e-6]
        if len({e.midi%12 for e in notes})>3:
            problems.append('Rhythm-first development must use at most three pitch classes per harmony.')
    return problems
