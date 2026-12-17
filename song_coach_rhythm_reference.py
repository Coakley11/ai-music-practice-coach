"""A concert-tonic rhythm study, projected only for its written instruction."""
from dataclasses import replace

def rhythm_reference(session, ctx, phrase, instrument, level, written_offset):
    from song_coach_development import development_register
    from music_theory import spell_note_in_key
    from song_coach_projection import notation_shift
    from song_coach_harmony import chord_facts
    facts=chord_facts(ctx.concert_key)
    if facts is None:
        raise ValueError("Select a valid practice key before practicing the rhythm.")
    pc=facts.fn_root_pc
    window,_=development_register(instrument,level,written_offset)
    lo,hi=window or (48,84)
    choices=[n for n in range(lo,hi+1) if n%12==pc]
    if not choices:
        raise ValueError("No tonic fits this instrument's practice register.")
    midi=min(choices,key=lambda n:abs(n-(lo+hi)/2))
    concert=spell_note_in_key(pc,ctx.concert_key)
    shift=notation_shift(session,ctx)
    written=spell_note_in_key((pc+shift)%12,ctx.chart_key or ctx.concert_key)
    label=f"Practice this rhythm on {written}" + (f" (concert {concert})" if shift%12 else "") + "."
    rhythm=phrase.rhythmic_events or phrase.events
    events=tuple(replace(e,midi=None if e.is_rest else midi,
        pitch=None if e.is_rest else f"{concert}{midi//12-1}") for e in rhythm)
    return replace(phrase,events=events),label
