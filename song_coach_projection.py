"""Display-only projection; sounding events and audio caches remain concert pitch."""
from dataclasses import replace


def notation_shift(session, ctx):
    from song_coach_examples import written_semitones
    from song_coach_ui import _transposing_type
    name = ctx.instrument.lower()
    if "guitar" in name and "bass" not in name and session.get("guitar_capo_enabled"):
        from guitar_capo import capo_fret_for_shape
        # Fretted pitch is concert minus capo. Guitar is written an octave up.
        # Ascending key-class distance incorrectly added another octave here.
        return 12 - int(capo_fret_for_shape(ctx.concert_key, ctx.chart_key or ctx.concert_key))
    shift = written_semitones(ctx.concert_key, ctx.chart_key, _transposing_type(session, ctx))
    if "guitar" in name or name == "bass":
        shift += 12
    return shift


def project_events(session, ctx, events):
    from music_theory import spell_note_in_key
    from song_coach_ui import projectors
    shift = notation_shift(session,ctx)
    key = ctx.chart_key or ctx.concert_key
    chord = projectors(ctx)[1]
    return tuple(replace(e, midi=None if e.is_rest else e.midi+shift,
        pitch=None if e.is_rest else f"{spell_note_in_key((e.midi+shift)%12,key)}{(e.midi+shift)//12-1}",
        chord=chord(e.chord) if e.chord else "") for e in events)


def display_decisions(session, ctx, phrase):
    if notation_shift(session,ctx)==0:
        return phrase.decisions
    from song_coach_development import _decisions
    events=project_events(session,ctx,phrase.events)
    details=_decisions(list(events),phrase.role,(),ctx.chart_key or ctx.concert_key)
    return tuple(line.replace("Its sounding range", "Its notated range") for line in details)


def display_challenge(session,ctx,phrase):
    from music_theory import spell_note_in_key
    from song_coach_form import form_bars
    from song_coach_ui import projectors
    old=[e for e in phrase.events if not e.is_rest]
    new=[e for e in project_events(session,ctx,phrase.events) if not e.is_rest]
    text=phrase.challenge
    tokens=[b.chord for b in form_bars(ctx)[phrase.start-1:phrase.end]]
    project=projectors(ctx)[1]
    if old:
        opening="-".join(spell_note_in_key(e.midi%12,ctx.concert_key) for e in old[:4])
        shown="-".join(spell_note_in_key(e.midi%12,ctx.chart_key or ctx.concert_key) for e in new[:4])
        ending=spell_note_in_key(old[-1].midi%12,ctx.concert_key)
        target=spell_note_in_key(new[-1].midi%12,ctx.chart_key or ctx.concert_key)
        text=text.replace(f"the {opening} opening",f"the {shown} opening")
        text=text.replace(f"to {ending} over {tokens[-1]}",f"to {target} over {project(tokens[-1])}")
    elif tokens:
        text=text.replace(f"over {tokens[0]} through {tokens[-1]}",f"over {project(tokens[0])} through {project(tokens[-1])}")
    return text


def display_boundary(ctx, reason):
    """Project the engine's explicitly structured harmonic-boundary label."""
    prefix = "Harmonic resolution: "
    if reason.startswith(prefix) and " to " in reason[len(prefix):]:
        from song_coach_ui import projectors
        first, last = reason[len(prefix):].split(" to ", 1)
        project = projectors(ctx)[1]
        return prefix + project(first) + " to " + project(last)
    return reason
