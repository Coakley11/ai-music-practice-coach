from dataclasses import replace
import pytest
from tests.test_song_coach_development import context, build
from song_coach_rhythm_reference import rhythm_reference

@pytest.mark.parametrize("key,pc",[("Cm",0),("Bm",11),("Eb",3)])
def test_rhythm_uses_current_tonic_and_retains_timing(key,pc):
    ctx=context()
    phrase=build(ctx,end=8).phrases[0]
    ctx=replace(ctx,concert_key=key,chart_key=key)
    scaffold,label=rhythm_reference({},ctx,phrase,"Piano","Intermediate",0)
    assert all(e.midi%12==pc for e in scaffold.events if not e.is_rest)
    rhythm=phrase.rhythmic_events or phrase.events
    assert [(e.measure,e.beat,e.duration_beats,e.is_rest) for e in scaffold.events]==[(e.measure,e.beat,e.duration_beats,e.is_rest) for e in rhythm]
    assert "Practice this rhythm on" in label

@pytest.mark.parametrize("concert,written",[("Cm","Dm"),("Bm","C#m")])
def test_tenor_reference_sounds_in_concert_and_names_written_tonic(monkeypatch,concert,written):
    import song_coach_ui
    monkeypatch.setattr(song_coach_ui,"_transposing_type",lambda s,c:"Tenor saxophone (Bb)")
    ctx=replace(context(),instrument="Saxophone",concert_key=concert,chart_key=written)
    phrase=build(end=8).phrases[0]
    scaffold,label=rhythm_reference({},ctx,phrase,"Tenor saxophone (Bb)","Advanced",14)
    expected=0 if concert=="Cm" else 11
    assert all(e.midi%12==expected for e in scaffold.events if not e.is_rest)
    assert f"on {written[:-1]} (concert {concert[:-1]})" in label
