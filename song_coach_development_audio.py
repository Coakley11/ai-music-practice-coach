"""On-demand, bounded demonstrations using the existing arranger and melody mixer.

Only the current clip is retained by the UI, never in saved coaching state.
Long-form audio needs streaming; do not materialize entire slow choruses as Python
float lists in the shared Composition mixer.
"""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from typing import Any

MAX_CLIP_SECONDS = 30
MAX_FORM_SECONDS = 300


def feel_of(request: Any) -> Any:
    """Where the backing really places a beat for this song and style: ``feel(beat) -> beat``.

    The arranger moves its off-beats (swing, shuffle, a laid-back pocket). A melody played exactly as written on
    top of that sounds 50-70 ms early on every off-beat, so it takes the same placement.
    """
    import backing_arrangement_profiles as arrangements
    import backing_audio as arranger

    try:
        # The same two sources the arranger reads, in the same order (backing_audio.synthesize_chords_to_numpy).
        profile = dict(arranger._song_backing_profile(request.song_title, request.artist, request.style, bpm=request.bpm))
        groove = arranger._groove_profiles.resolve_groove_profile(
            request.style, song_profile_id=arrangements.song_groove_profile_id(request.song_title, request.artist),
            time_signature=request.meter)
        for name in ("swing", "pocket_offset"):
            if groove is not None and name in groove.flags and profile.get(name) == arrangements.DEFAULT_PROFILE.get(name):
                profile[name] = groove.flags[name]
    except Exception:
        profile = {}
    swing = 0.0 if request.style in {"Bossa nova", "Samba", "Latin jazz"} else float(profile.get("swing") or 0.0)
    pocket = float(profile.get("pocket_offset") or 0.0)
    if request.meter not in {"2/4", "3/4", "4/4"}:
        return lambda beat: beat                        # 6/8 and 12/8 already divide the beat in three
    return lambda beat: arranger._groove_time(0.0, round(float(beat), 6), 1.0, request.style, swing=swing, pocket=pocket)


def _audible_event(event, beat, feel=None):
    row = {**event.to_dict(), "beat": beat}
    if feel is not None and not event.is_rest:
        start, stop = feel(beat), feel(beat + event.duration_beats)
        row.update(beat=start, duration_beats=max(0.1, stop - start))
    if not event.is_rest:
        gate = {"staccato": .55, "tenuto": .95}.get(event.articulation, 1.)
        row["duration_beats"] *= gate
    return row


def audition_events(idea: Any, beats: float, *, target_key: str = ""):
    from song_coach_development import source_events
    from music_theory import semitone_distance, spell_note_in_key
    events = source_events(idea, beats)
    if target_key:
        if not idea.key:
            raise ValueError("This source has no original key, so its audition cannot be safely transposed to the current Practice Key.")
        shift = int(semitone_distance(idea.key,target_key) or 0)
        if shift > 6:
            shift -= 12
        events = tuple(replace(e,midi=e.midi+shift,pitch=spell_note_in_key((e.midi+shift)%12,target_key))
                       if not e.is_rest else e for e in events)
    return events


def original_demonstration(idea: Any, *, bpm: int, meter: str = "4/4", target_key: str = "", instrument: str = "") -> bytes:
    """Audition explicit source pitches/timing, without retargeting to song chords."""
    import numpy as np
    from song_coach_development import source_events
    from song_coach_scope import _beats_per_bar, pulse_bpm
    from song_coach_backing import _wav, LOOP_SAMPLE_RATE
    from song_coach_instrument_audio import mix_notated_melody as _mix_melody_onto_backing
    beats = _beats_per_bar(meter)
    events = audition_events(idea, beats, target_key=target_key)
    if not events:
        raise ValueError("This source has no explicit timed notes to audition.")
    duration = max(e.measure * beats + e.beat + e.duration_beats for e in events) * 60 / pulse_bpm(bpm, meter)
    if duration > MAX_CLIP_SECONDS:
        raise ValueError("The original exceeds the 30-second audition limit.")
    bed = _wav(np.zeros(round(duration * LOOP_SAMPLE_RATE)), LOOP_SAMPLE_RATE)
    return _mix_melody_onto_backing(bed,
        [{**e.to_dict(), "beat": e.measure * beats + e.beat} for e in events],
        bpm=pulse_bpm(bpm, meter), time_signature=meter, loops=1, melody_gain=.55, backing_gain=0, instrument=instrument or idea.instrument)


def form_demonstration(ctx: Any, development: Any, *, bpm: int, mode: str,
                       melody_gain: float = .55, backing_gain: float = .65) -> Any:
    """One continuous shared backing render; bounded melody overlays on its timeline."""
    import numpy as np
    from song_coach_instrument_audio import mix_notated_melody as _mix_melody_onto_backing
    from song_coach_scope import _beats_per_bar, bar_seconds, playable_meter, pulse_bpm
    from song_coach_backing import (loop_events, loop_request, LOOP_SAMPLE_RATE, PracticeLoop,
                                     check_loop, render_loop, decode_wav, _wav)
    from song_coach_form import form_bars, section_passages
    if mode not in {"Melody", "Melody and backing", "Backing"}:
        raise ValueError("Choose a demonstration mode.")
    if not playable_meter(ctx.meter):
        raise ValueError(f"The practice player cannot count {ctx.meter} yet.")
    if not 20 <= bpm <= 240:
        raise ValueError("Choose a tempo between 20 and 240.")
    beats = _beats_per_bar(ctx.meter)
    seconds_per_bar = bar_seconds(bpm, ctx.meter)
    count = development.end - development.start + 1
    if count < 1 or seconds_per_bar * count > MAX_FORM_SECONDS:
        raise ValueError("Choose a passage under five minutes for the connected preview.")
    selected = form_bars(ctx)[development.start - 1:development.end]
    tokens = tuple(b.chord for b in selected)
    if len(tokens) != count:
        raise ValueError("The selected form is outside the active song.")
    scope = SimpleNamespace(start_bar=development.start, end_bar=development.end, bars=tokens,
                            key_center=ctx.concert_key, meter=ctx.meter, section_label="Connected application")
    request = loop_request(ctx, scope, start_bar=development.start, end_bar=development.end,
                           bpm=bpm, style=development.groove, level=development.level)
    sections = section_passages(ctx)
    layout = []
    for bar in selected:
        section = next(p for p in sections if p.start <= bar.number <= p.end)
        # Preserve the real section name for the arranger's section-role logic.
        layout.append((bar.section, bar.local_bar - 1, section.end - section.start + 1))
    request = replace(request, form_layout=tuple(layout))
    sr = LOOP_SAMPLE_RATE
    length = round(count * seconds_per_bar * sr)
    if mode != "Melody":
        refusal = check_loop(request)
        if refusal:
            raise ValueError(refusal.message + " Melody alone is still available.")
        loop = render_loop(request)  # exactly once: full-form arranger memory is continuous
        bed, sr = decode_wav(loop.wav)
        samples = bed.astype(np.float64) * max(0., min(1., backing_gain))
    else:
        samples = np.zeros(length, dtype=np.float64)
        loop = PracticeLoop(request, b"", sr, seconds_per_bar, length / sr, loop_events(request), 1)
    if mode != "Backing" and melody_gain > 0:
        events = tuple(replace(e, measure=e.measure + p.start - development.start)
                       for p in development.phrases for e in p.events)
        chunk_bars = max(1, int(MAX_CLIP_SECONDS // seconds_per_bar))
        feel = feel_of(request)
        for offset in range(0, count, chunk_bars):
            size = min(chunk_bars, count - offset)
            notes = [_audible_event(e, (e.measure - offset) * beats + e.beat, feel)
                     for e in events if offset <= e.measure < offset + size]
            blank = _wav(np.zeros(round(size * seconds_per_bar * sr)), sr)
            mixed = _mix_melody_onto_backing(blank, notes, bpm=pulse_bpm(bpm, ctx.meter), time_signature=ctx.meter,
                loops=1, melody_gain=melody_gain, backing_gain=1.,instrument=development.instrument)
            melody, _ = decode_wav(mixed)
            start = round(offset * seconds_per_bar * sr)
            size_samples = min(len(melody), len(samples) - start)
            # Keep release/reverb tails over the following buffer, never cut them
            # off at chunk edges. Normalize the completed mix once, globally.
            samples[start:start + size_samples] += melody[:size_samples]
    peak = float(np.max(np.abs(samples))) if len(samples) else 0.
    if peak > .98:
        samples *= .98 / peak
    return replace(loop, request=request, wav=_wav(samples, sr),
                   loop_seconds=len(samples) / sr, events=loop_events(request))


def demonstration(ctx: Any, phrase: Any, *, groove: str, bpm: int, mode: str,
                  level: str, melody_gain: float = .55, backing_gain: float = .65, instrument: str = "") -> Any:
    import numpy as np
    from song_coach_instrument_audio import mix_notated_melody as _mix_melody_onto_backing
    from song_coach_backing import (
        LOOP_SAMPLE_RATE, PracticeLoop, _wav, check_loop, loop_events, loop_request, render_loop,
    )
    from song_coach_form import form_bars
    from song_coach_scope import _beats_per_bar, bar_seconds, playable_meter, pulse_bpm
    if mode not in {"Melody", "Melody and backing", "Backing"}:
        raise ValueError("Choose a demonstration mode.")
    # Events are written in the bar's pulses (eighth notes in 6/8); both the mixer and the arranger get the
    # same seconds for them.
    if not playable_meter(ctx.meter):
        raise ValueError(f"The practice player cannot count {ctx.meter} yet. The written lesson remains available in this meter.")
    tokens = tuple(b.chord for b in form_bars(ctx)[phrase.start - 1:phrase.end])
    scope = SimpleNamespace(start_bar=phrase.start, end_bar=phrase.end, bars=tokens,
                            key_center=ctx.concert_key, meter=ctx.meter, section_label="Idea development")
    request = loop_request(ctx, scope, start_bar=phrase.start, end_bar=phrase.end, bpm=bpm, style=groove, level=level)
    bar_sec = bar_seconds(request.bpm, ctx.meter)
    seconds = bar_sec * len(tokens)
    if seconds > MAX_CLIP_SECONDS:
        raise ValueError(f"This phrase lasts {seconds:.0f} seconds. Choose a shorter passage or a faster practice tempo for a demonstration (maximum {MAX_CLIP_SECONDS} seconds per clip).")
    if mode != "Melody":
        refusal = check_loop(request)
        if refusal:
            raise ValueError(refusal.message + " Melody alone is still available.")
        loop = render_loop(request)
    else:
        sr = LOOP_SAMPLE_RATE
        loop = PracticeLoop(request, _wav(np.zeros(int(round(seconds * sr))), sr), sr, bar_sec, seconds,
                            loop_events(request), 1)
    from song_coach_backing import decode_wav
    bed, bed_sr = decode_wav(loop.wav)
    loop = replace(loop, wav=_wav(bed * max(0.0, min(1.0, backing_gain)), bed_sr))
    if mode == "Backing" or melody_gain <= 0:
        return loop
    bpb = _beats_per_bar(ctx.meter)
    feel = feel_of(request)
    events = [_audible_event(e, e.measure * bpb + e.beat, feel) for e in phrase.events]
    mixed = _mix_melody_onto_backing(loop.wav, events, bpm=pulse_bpm(request.bpm, ctx.meter), time_signature=ctx.meter,
                                   loops=1, melody_gain=melody_gain, backing_gain=1.0,instrument=instrument or ctx.instrument)
    # The existing mixer adds a release tail. The reusable loop transport needs
    # precisely the selected passage length so its chord cursor stays aligned.
    import io
    import wave
    with wave.open(io.BytesIO(mixed), "rb") as wav:
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16).astype(np.float64) / 32767
        sr = wav.getframerate()
    samples = samples[:int(round(seconds * sr))]
    return replace(loop, wav=_wav(samples, sr))
