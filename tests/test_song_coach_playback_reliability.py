"""Playback state boundaries and canonical settings; audible acceptance is separate."""
from dataclasses import replace
from types import SimpleNamespace
import pytest
from tests.test_song_coach_development import context, build
from song_coach_development import generation_signature
from song_coach_player import player_html


def test_tempo_edit_keeps_musical_idea_identity_but_key_edit_does_not():
    ctx=context()
    args=dict(level="Intermediate",focus="Melodic Phrasing",groove="Bossa nova",instrument="Piano",written_offset=0,idea=None)
    assert generation_signature(ctx,**args)==generation_signature(replace(ctx,bpm=150),**args)
    assert generation_signature(ctx,**args)!=generation_signature(replace(ctx,fingerprint="new-key"),**args)


def test_count_in_is_two_bars_on_shared_meter_grid():
    req=SimpleNamespace(range_key=lambda:"test",bar_count=8,start_bar=9,end_bar=16,meter="3/4",bpm=120,concert_key="C")
    loop=SimpleNamespace(request=req,signature="test",loop_seconds=12,bar_seconds=1.5,events=[],wav=b"test")
    html=player_html(loop,repeat_count=2,count_in=True)
    assert '"bars": 2, "pulses": 3' in html
    assert '"bar_sec": 1.5' in html
    assert html.count('id="play"')==1 and 'id="restart"' in html
    assert '"autoplay": false' in html
    assert html==player_html(loop,repeat_count=2,count_in=True)


def test_sidebar_tempo_is_inline_and_uses_shared_icon(monkeypatch):
    import song_visit_bpm as authority
    from music_feature_icons import semantic_field_icon
    from practice_key_tempo_label import practice_key_tempo_label
    monkeypatch.setattr(authority,"active_song_own_bpm",lambda s:112)
    monkeypatch.setattr(authority,"practice_tempo",lambda s,d:s.get("chosen",d))
    label=practice_key_tempo_label({"chosen":150},"Practice / Concert Key")
    assert label.startswith("Practice / Concert Key")
    assert semantic_field_icon("bpm") in label and label.endswith("150")
    assert "\n" not in label


def test_canonical_tempo_read_obeys_active_visit(monkeypatch):
    import song_visit_bpm as authority
    from song_coach_settings import current_tempo
    monkeypatch.setattr(authority,"active_song_own_bpm",lambda s,d:d)
    monkeypatch.setattr(authority,"practice_tempo",lambda s,d:112)
    assert current_tempo({},82)==112


def test_canonical_level_change_clears_guided_music_without_touching_source():
    from song_coach_state import CoachState, default_selection, with_built_plan, build_plan_for, reconcile, SONG_COACH_STATE_KEY
    ctx=context()
    state=CoachState(identity=ctx.identity,fingerprint=ctx.fingerprint,draft=default_selection(ctx,level="Intermediate",focus="motif_development"))
    plan,_=build_plan_for(ctx,state.draft)
    state=with_built_plan(state,plan)
    result=reconcile({SONG_COACH_STATE_KEY:state.to_dict()},ctx,level="Advanced",focus="motif_development")
    assert result.state.draft.level=="Advanced"
    assert result.plan is None
    assert result.state.draft.end_bar-result.state.draft.start_bar+1>=8


def test_coaching_tempo_changes_active_song_without_overwriting_mission(monkeypatch):
    import song_visit_bpm as authority
    import active_song_state
    from song_coach_settings import change_tempo
    monkeypatch.setattr(authority,"backing_plays_the_active_song",lambda s:False)
    monkeypatch.setattr(active_song_state,"canonical_active_song_context",lambda s:{"pick_key":"Jazz|Autumn Leaves"})
    session={"backing_track_bpm":82,"bpm":82}
    assert not authority.note_song_visit_bpm(session,112) # legacy workflow capture remains guarded
    change_tempo(session,112,context())
    assert authority.song_visit_bpm(session)==112
    assert session["backing_track_bpm"]==82 and session["bpm"]==82


def test_deferred_payload_keeps_audio_out_of_the_initial_script():
    req=SimpleNamespace(range_key=lambda:"test",bar_count=8,start_bar=1,end_bar=8,meter="4/4",bpm=112,concert_key="C")
    loop=SimpleNamespace(request=req,signature="test",loop_seconds=12,bar_seconds=1.5,events=[],wav=b"test")
    payload={}
    doc=player_html(loop,repeat_count=2,count_in=True,deferred=True,revision="r1",payload=payload)
    assert 'var B64 = ""' in doc
    assert payload["audio"]=="dGVzdA=="
    assert payload["config"]["revision"]=="r1" and payload["config"]["deferred"]


def test_new_visit_does_not_borrow_previous_backing_tempo(monkeypatch):
    import song_visit_bpm as bpm
    monkeypatch.setattr(bpm,"backing_plays_the_active_song",lambda s:True)
    monkeypatch.setattr(bpm,"active_song_own_bpm",lambda s,default=0:82)
    monkeypatch.setattr(bpm,"active_song_is_editable",lambda s:True)
    s={"_active_song_activation_identity":"Autumn Leaves","_active_song_activation_epoch":12,"_backing_settings_activation_epoch":11,"backing_track_bpm":97}
    assert bpm.practice_tempo(s,97)==82
    assert bpm.note_song_visit_bpm(s,112)
    assert bpm.practice_tempo(s,97)==112
