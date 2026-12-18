import copy
import hashlib
import numpy as np
import pytest
from song_coach_backing import _wav,decode_wav
from song_coach_instrument_audio import mix_notated_melody,voice_for,sound_label

@pytest.mark.parametrize("instrument,voice",[("Piano","grand_piano"),("Guitar","archtop_guitar"),
    ("Bass Guitar","double_bass"),("Electric Guitar","electric_guitar"),
    ("Classical Guitar","acoustic_guitar_nylon"),("Acoustic Guitar","acoustic_guitar_steel"),("Flute","flute"),("Clarinet","clarinet"),("Trumpet","trumpet"),
    ("Soprano Saxophone","soprano"),("Alto saxophone (Eb)","alto"),
    ("Tenor saxophone (Bb)","tenor"),("Baritone Saxophone","baritone")])
def test_recorded_instruments_render_without_changing_events_or_timeline(instrument,voice):
    assert voice_for(instrument)==voice
    assert sound_label(instrument).startswith("Recorded")
    events=[dict(beat=1,duration_beats=1,midi=66,is_rest=False,dynamic="mp")]
    before=copy.deepcopy(events)
    wav=mix_notated_melody(_wav(np.zeros(44100*2),44100),events,bpm=120,instrument=instrument)
    samples,rate=decode_wav(wav)
    assert len(samples)==rate*2
    assert np.max(np.abs(samples[:round(.5*rate)]))==0
    assert np.max(np.abs(samples[round(.5*rate):]))>.001
    assert events==before


def test_four_sax_subtypes_use_distinct_recorded_audio_with_same_pitches():
    audio=[]
    events=[dict(beat=0,duration_beats=1,midi=66,is_rest=False)]
    for subtype in ["Soprano","Alto","Tenor","Baritone"]:
        audio.append(mix_notated_melody(_wav(np.zeros(44100),44100),events,bpm=120,instrument=subtype+" Saxophone"))
    assert len({hashlib.sha256(w).digest() for w in audio})==4


def test_recorded_horn_out_of_range_is_rejected_not_octave_shifted():
    with pytest.raises(ValueError,match="pitches were not shifted"):
        mix_notated_melody(_wav(np.zeros(44100),44100),
            [dict(beat=0,duration_beats=1,midi=90,is_rest=False)],bpm=120,instrument="Tenor Saxophone")


def test_unrecorded_voice_is_explicitly_labelled_reference_tone():
    assert sound_label("Voice").startswith("Reference tone")


def test_empty_practice_measures_keep_chords_and_time_without_visible_rests():
    from song_coach_development_notation import development_abc
    abc=development_abc([dict(measure=0,beat=0,duration_beats=4,is_rest=True,practice_space=True)],
        ["Dm7"],key="C",meter="4/4",bpm=100,title="Your turn",clef="treble")
    assert '\"Dm7\"x8' in abc
    assert 'z8' not in abc


def test_reference_tone_obeys_canonical_tempo_below_legacy_mixer_minimum():
    events=[dict(beat=1,duration_beats=.25,midi=66,is_rest=False)]
    samples,rate=decode_wav(mix_notated_melody(_wav(np.zeros(44100*5),44100),events,
        bpm=20,instrument="Voice"))
    assert np.max(np.abs(samples[:3*rate]))==0
    assert np.max(np.abs(samples[3*rate:]))>.01
