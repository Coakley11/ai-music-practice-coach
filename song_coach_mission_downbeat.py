"""Phrase resolution on beat one, without shortening the practice passage."""
from dataclasses import replace
from practice_melody_model import MelodyEvent


def ending(events,bars,beats):
    """Keep the preceding phrase; arrive on the final bar's downbeat, then release.

    One beat of sound followed by space prevents a later chord change in the
    bar from introducing a second, non-downbeat attack. Harmonic fitting still
    picks a chord tone using the real last bar.
    """
    source=next((e for e in reversed(events) if not e.is_rest),None)
    if source is None:raise ValueError("This phrase has no musical idea to resolve on beat one.")
    final=bars-1
    prefix=[e for e in events if e.measure<final]
    duration=min(1.,beats)
    note=replace(source,measure=final,beat=0.,duration_beats=duration,pitch=None,slur="",dynamic="")
    rest=MelodyEvent(final,duration,beats-duration,True) if beats>duration else None
    return prefix+[note]+([rest] if rest else [])
