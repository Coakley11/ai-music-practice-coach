"""The five-note Mission retains one imported palette in one sounding octave."""
from dataclasses import replace


def source_palette(idea, ctx, window):
    from song_coach_development_audio import audition_events
    from song_coach_scope import _beats_per_bar
    notes = [e.midi for e in audition_events(idea,_beats_per_bar(ctx.meter),target_key=ctx.concert_key) if not e.is_rest]
    pcs = {n % 12 for n in notes}
    if len(pcs)!=5:
        raise ValueError("The five-note Mission needs an explicit original idea identifying all five pitch classes. Its palette cannot be guessed or reduced silently.")
    candidates=[]
    for low in range(window[0],window[1]+1):
        palette=tuple(n for n in range(low,min(low+11,window[1])+1) if n%12 in pcs)
        if len(palette)==len(pcs):
            candidates.append(palette)
    if not candidates:
        raise ValueError("The original five-note palette does not fit one octave of this instrument's comfortable register.")
    center=sum(window)/2
    return min(candidates,key=lambda p:(abs(sum(p)/len(p)-center),p))


def fit_palette(events, palette, ctx):
    from music_theory import spell_note_in_key
    from song_coach_harmony import chord_facts, note_use, HOLDABLE
    out=[]
    for e in events:
        if e.is_rest:
            out.append(e)
            continue
        facts=chord_facts(e.chord)
        # Preserve the existing stable-arrival contract. Do not add a sixth note
        # when a new chord cannot be approached using the retained source set.
        candidates=[n for n in palette if facts and n%12 in facts.charted_pcs]
        if not candidates:
            raise ValueError(f"The original five-note palette has no chord-tone arrival over {e.chord}. Choose a compatible passage or a different Mission; its notes have not been expanded.")
        target=min(candidates,key=lambda n:(abs(n-e.midi),n))
        if note_use(facts,target%12,key=ctx.concert_key).category not in HOLDABLE:
            raise ValueError("This five-note palette contains an unsuitable sustained target for the selected harmony.")
        out.append(replace(e,midi=target,pitch=spell_note_in_key(target%12,ctx.concert_key),tone_role='chord_tone'))
    return out
