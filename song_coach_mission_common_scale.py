"""Preserve the transferred Mission scale; never substitute another collection."""
from dataclasses import replace

def collection(idea,ctx,start,end):
    from music_theory import pitch_class_from_spelled_note, semitone_distance
    from song_coach_form import form_bars
    from song_coach_scope import harmony_events
    from song_coach_harmony import chord_facts
    raw=(idea.original.get("common_scale") if idea else None) or {}
    notes=raw.get("notes") or []
    if len(notes)!=7 or not idea.key:
        raise ValueError("This Mission needs its original seven-note common scale and source key; no substitute scale was generated.")
    try:
        shift=int(semitone_distance(idea.key,ctx.concert_key) or 0)
        pcs=frozenset((pitch_class_from_spelled_note(n)+shift)%12 for n in notes)
    except (ValueError,TypeError):
        raise ValueError("The transferred common scale could not be read.")
    from types import SimpleNamespace
    from mission_span_engine import common_collection
    try:
        verified=common_collection(SimpleNamespace(common_scales=(raw.get("name", ""),),key_center=idea.key),key=ctx.concert_key)
    except (ValueError,TypeError): verified=None
    if verified is None or pcs!=frozenset(verified[1]):
        raise ValueError("The original common-scale name and notes disagree; no replacement was generated.")
    if len(pcs)!=7:
        raise ValueError("The transferred common scale needs seven distinct notes.")
    for h in harmony_events([b.chord for b in form_bars(ctx)[start-1:end]],meter=ctx.meter):
        if not h.chord: continue
        facts=chord_facts(h.chord)
        if not facts or not set(facts.charted_pcs)<=pcs:
            raise ValueError(f"The original common scale does not fit {h.chord}; this Mission was preserved rather than replaced.")
    return pcs


def fit(events,pcs,ctx,window):
    from song_coach_harmony import chord_facts,HOLDABLE,note_use
    from music_theory import spell_note_in_key
    result=[]
    for e in events:
        if e.is_rest:
            result.append(e);continue
        facts=chord_facts(e.chord)
        pool=[n for n in range(window[0],window[1]+1) if n%12 in pcs and note_use(facts,n%12,key=ctx.concert_key).category in HOLDABLE]
        if abs(e.beat)<1e-7: pool=[n for n in pool if n%12 in facts.charted_pcs]
        if not pool: raise ValueError("No playable common-scale target fits this chord and instrument.")
        midi=min(pool,key=lambda n:(abs(n-e.midi),n))
        result.append(replace(e,midi=midi,pitch=spell_note_in_key(midi%12,ctx.concert_key)))
    return result
