from tests.test_song_coach_development import build, context
from song_coach_development import check_saved_development
from song_coach_idea import capture_idea


def test_advanced_ballad_turns_quarter_note_source_into_long_sentence_without_density_inflation():
    source = capture_idea("motif", {"midi":[60,64,67,69],"rhythm_symbols":["♩"]*4},title="Opening")
    ctx = context()
    result = build(ctx,end=8,groove="Ballad",idea=source)
    check_saved_development(result,ctx,source)
    events = result.phrases[0].events
    notes = [e for e in events if not e.is_rest]
    assert len(notes) < 8*4
    assert {e.duration_beats for e in notes} >= {1, 2}                     # stretched notes beside the original pulse
    assert any(e.is_rest and e.duration_beats >= .5 for e in events)
    first, seventh = ([(e.beat, e.duration_beats) for e in notes if e.measure == bar] for bar in (0, 6))
    assert first == seventh and any("bar 7 brings the opening back" in d for d in result.phrases[0].decisions)
    extended = build(ctx,groove="Ballad",idea=source,previous=result)
    assert extended.phrases[:len(result.phrases)] == result.phrases
    assert source.original["midi"] == [60,64,67,69]


def test_ballad_chord_tone_mission_keeps_its_constraint_with_sophisticated_timing():
    source = capture_idea("mission",{"midi":[60,64,67],"rhythm_symbols":["♩"]*3},
        title="Chord tones",constraints={"chord_tones_only":True})
    ctx = context()
    result = build(ctx,end=8,groove="Ballad",idea=source)
    check_saved_development(result,ctx,source)
    assert any(e.beat==.5 and not e.is_rest for e in result.phrases[0].events)
