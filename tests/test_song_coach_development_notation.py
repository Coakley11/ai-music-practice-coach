from song_coach_development_notation import development_abc


def test_fractional_harmonic_arrival_does_not_round_to_eighths():
    events = [dict(measure=0, beat=0, duration_beats=.25, is_rest=False, pitch="C4"),
              dict(measure=0, beat=.25, duration_beats=3.75, is_rest=False, pitch="B3")]
    abc = development_abc(events, ["C:.25|G:3.75"], key="C", meter="4/4", bpm=100, title="Exact timing", clef="treble")
    assert '"C"C1/2' in abc
    assert '"G"B,15/2' in abc
    assert "L:1/8" in abc


def test_bar_accidentals_reset_and_bass_clef_is_explicit():
    events = [dict(measure=0, beat=0, duration_beats=1, is_rest=False, pitch="F#3"),
              dict(measure=0, beat=1, duration_beats=3, is_rest=False, pitch="F3"),
              dict(measure=1, beat=0, duration_beats=4, is_rest=False, pitch="F#3")]
    abc = development_abc(events, ["D7", "D7"], key="C", meter="4/4", bpm=100, title="Accidentals", clef="bass")
    assert "clef=bass" in abc
    assert abc.count("^F,") == 2
    assert "=F," in abc


def test_actual_song_bar_numbers_and_section_labels_survive_page_offsets():
    events=[dict(measure=i,beat=0,duration_beats=4,is_rest=True) for i in range(8)]
    abc=development_abc(events,["Dm7"]*8,key="C",meter="4/4",bpm=100,title="A2",clef="treble",
        start_bar=9,bar_labels={9:"A2",13:"Try It Yourself"})
    assert '\"^9 - A2\"' in abc
    assert '\"^13 - Try It Yourself\"' in abc
    assert '\"^16\"' in abc
    assert '\"^1\"' not in abc


def test_empty_improvisation_measure_shows_each_actual_chord_change():
    events=[dict(measure=0,beat=0,duration_beats=4,is_rest=True,practice_space=True)]
    abc=development_abc(events,["Dm7:2|G7:2"],key="C",meter="4/4",bpm=90,title="Try",clef="treble",start_bar=17)
    assert '\"Dm7\"x4' in abc and '\"G7\"x4' in abc
    assert len(events)==1 and events[0]["duration_beats"]==4
