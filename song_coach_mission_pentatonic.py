"""The original Mission's chord-specific pentatonic, never a full-scale fallback."""
from dataclasses import replace


def collection(chord,key):
    from span_motif_engine import _ctx,_pentatonic
    ctx=_ctx(key,chord)
    pcs=tuple(_pentatonic(ctx))
    if len(set(pcs))!=5:
        raise ValueError(f"No verified five-note pentatonic fits {chord}; the Mission was not replaced with a full scale.")
    return frozenset(pcs)


def fit(events,ctx,window,beats):
    from music_theory import spell_note_in_key
    from song_coach_harmony import chord_facts,note_use,HOLDABLE
    from song_coach_scope import harmony_events
    result=[]
    for event in events:
        if event.is_rest:
            result.append(event);continue
        pcs=collection(event.chord,ctx.concert_key)
        facts=chord_facts(event.chord)
        # The engine has split events at every chord change. A bar-start
        # landing is stable; other notes may use the pentatonic's extensions.
        pool=[n for n in range(window[0],window[1]+1) if n%12 in pcs
              and note_use(facts,n%12,key=ctx.concert_key).category in HOLDABLE]
        if abs(event.beat)<1e-7:
            pool=[n for n in pool if n%12 in facts.charted_pcs]
        if not pool:raise ValueError(f"The selected pentatonic has no playable target over {event.chord}.")
        target=min(pool,key=lambda n:(abs(n-event.midi),n))
        result.append(replace(event,midi=target,pitch=spell_note_in_key(target%12,ctx.concert_key)))
    return result
