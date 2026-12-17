from dataclasses import replace
import pytest
from tests.test_song_coach_development import context, build
from practice_melody_model import MelodyEvent
from song_coach_projection import notation_shift, project_events, display_decisions, display_challenge
from song_coach_development_audio import audition_events
from song_coach_idea import capture_idea


def test_capo_shape_projects_down_fret_then_up_written_octave_without_touching_sound():
    ctx=replace(context(),concert_key="F",chart_key="E",instrument="Guitar")
    event=MelodyEvent(0,0,1,False,midi=65,pitch="F",chord="Fmaj7")
    session={"guitar_capo_enabled":True}
    assert notation_shift(session,ctx)==11
    shown=project_events(session,ctx,(event,))[0]
    assert (shown.midi,shown.pitch,shown.chord)==(76,"E5","Emaj7")
    assert shown.midi-12==64  # fretting pitch for TAB: open first string E
    assert event.midi==65 and event.chord=="Fmaj7"


def test_tenor_notation_and_coaching_project_the_same_notes_and_chords(monkeypatch):
    import song_coach_ui
    monkeypatch.setattr(song_coach_ui,"_transposing_type",lambda s,c:"Tenor saxophone (Bb)")
    ctx=replace(context(),concert_key="C",chart_key="D",instrument="Saxophone")
    assert notation_shift({},ctx)==14
    event=MelodyEvent(0,0,1,False,midi=60,pitch="C",chord="Cmaj7")
    assert project_events({},ctx,(event,))[0].midi==74
    assert project_events({},ctx,(event,))[0].chord=="Dmaj7"
    result=build(ctx,end=8)
    phrase=result.phrases[0]
    assert "notated range" in display_decisions({},ctx,phrase)[1]
    assert display_challenge({},ctx,phrase)!=phrase.challenge


def test_audition_transposes_from_immutable_source_not_previous_projection():
    source=capture_idea("motif",{"midi":[60,64,67],"rhythm_symbols":["♩"]*3},title="Source",key="C")
    assert [e.midi for e in audition_events(source,4,target_key="D") if not e.is_rest]==[62,66,69]
    assert [e.midi for e in audition_events(source,4,target_key="Bb") if not e.is_rest]==[58,62,65]
    assert source.original["midi"]==[60,64,67]


def test_projected_import_without_concert_register_snapshot_is_not_played_in_wrong_key():
    source=capture_idea("mission",{"midi":[62],"rhythm_symbols":["♩"],"_projected_display_key":"D"},title="Written",key="C")
    with pytest.raises(ValueError,match="concert-register snapshot"):
        audition_events(source,4,target_key="C")
