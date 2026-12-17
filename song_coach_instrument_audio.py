"""Notated coaching notes played by the existing recorded-instrument renderers.

No part-writing, breathing rewrite, octave folding, transposition, or backing
arrangement happens here. The score's concert events remain the authority.
"""
from functools import lru_cache
from pathlib import Path
import numpy as np

RENDERER_VERSION="recorded-coaching-1"
PACKS=Path(__file__).resolve().parent/"assets"/"instruments"


def voice_for(instrument):
    name=str(instrument or "").lower()
    if "sax" in name:
        return next((s for s in ("soprano","alto","tenor","baritone") if s in name),"alto")
    if "guitar" in name:
        if "nylon" in name or "classical" in name:return "acoustic_guitar_nylon"
        if "steel" in name or "acoustic" in name:return "acoustic_guitar_steel"
        if "electric" in name:return "electric_guitar"
    for name_part,voice in (("flute","flute"),("clarinet","clarinet"),("trumpet","trumpet"),
        ("trombone","trombone"),("piano","grand_piano"),("keyboard","grand_piano"),
        ("bass","double_bass"),("guitar","archtop_guitar")):
        if name_part in name:return voice
    return ""


@lru_cache(maxsize=4)
def _sampled(voice):
    from backing_sampled_instrument import SampledInstrument
    return SampledInstrument(PACKS/voice)


def sound_label(instrument):
    voice=voice_for(instrument)
    if not voice:return "Reference tone (no recorded sound for this instrument yet)"
    from backing_horns import HORNS,available
    ready=available(voice) if voice in HORNS else (PACKS/voice/"manifest.json").is_file()
    if not ready:return "Reference tone (recorded instrument unavailable)"
    names={"grand_piano":"grand piano","archtop_guitar":"archtop guitar","double_bass":"double bass","electric_guitar":"electric guitar","acoustic_guitar_nylon":"nylon-string guitar","acoustic_guitar_steel":"steel-string guitar"}
    return "Recorded "+names.get(voice,voice+" saxophone" if voice in {"alto","tenor","soprano","baritone"} else voice)


def mix_notated_melody(wav_bytes,events,*,bpm,time_signature="4/4",loops=1,
                        melody_gain=.55,backing_gain=1.,instrument=""):
    from song_coach_backing import decode_wav,_wav
    from composition_preview import _mix_melody_onto_backing
    voice=voice_for(instrument)
    if not voice or sound_label(instrument).startswith("Reference"):
        ratio=max(40.,float(bpm))/float(bpm)
        timed=[{**e,"beat":float(e["beat"])*ratio,"duration_beats":float(e["duration_beats"])*ratio} for e in events]
        return _mix_melody_onto_backing(wav_bytes,timed,bpm=max(40,bpm),time_signature=time_signature,
            loops=loops,melody_gain=melody_gain,backing_gain=backing_gain)
    if loops!=1:raise ValueError("The coaching transport owns passage repetitions.")
    bed,sr=decode_wav(wav_bytes)
    seconds_per_beat=60./float(bpm)
    end=max((float(e["beat"])+float(e["duration_beats"]) for e in events),default=0)*seconds_per_beat+.35
    out=np.zeros(max(len(bed),round(end*sr)),dtype=np.float64)
    out[:len(bed)]=bed*backing_gain
    bus=np.zeros(len(out),dtype=np.float32)
    from backing_horns import HORNS,HornNote,_add_note
    avoid={}
    for index,event in enumerate(events):
        if event.get("is_rest"):continue
        pitch=int(event["midi"])
        start=float(event["beat"])*seconds_per_beat
        duration=float(event["duration_beats"])*seconds_per_beat
        velocity={"p":.35,"mp":.5,"mf":.7,"f":.85}.get(event.get("dynamic"),.7)
        seed=f"coaching:{voice}:{index}:{pitch}"
        if voice in HORNS:
            h=HORNS[voice]
            if not h.low<=pitch<=h.high:
                raise ValueError(f"A written pitch ({pitch}) is outside the recorded {voice} range. Change instrument or regenerate in its comfortable register; pitches were not shifted.")
            note=HornNote(start,duration,pitch,velocity,
                "staccato" if event.get("articulation")=="staccato" else None)
            _add_note(bus,sr,note,seed,avoid,None,h)
        else:
            _sampled(voice).add_note(bus,sr,start,duration,pitch,1.,velocity,seed,avoid)
    out+=bus*melody_gain
    peak=float(np.max(np.abs(out))) if len(out) else 0.
    if peak>.98:out*=.98/peak
    return _wav(out,sr)
