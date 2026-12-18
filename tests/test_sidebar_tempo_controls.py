import copy
import pytest
from streamlit.testing.v1 import AppTest
from active_song_state import ACTIVE_SONG_STATE_KEY
from active_song_transition import ACTIVE_SONG_ACTIVATION_EPOCH_KEY
from sidebar_tempo_controls import adjust_tempo, current_bpm


def session():
    return {ACTIVE_SONG_STATE_KEY:{"pick_key":"Jazz::Autumn Leaves","instrument":"Piano","display_key":"Bm"},
            ACTIVE_SONG_ACTIVATION_EPOCH_KEY:7,
            "_song_visit_bpm":{"epoch":7,"bpm":100},
            "uploaded_audio":{"bpm":73},"multitrack_project_tempo":81,
            "bpm_by_source":{"Jazz::Autumn Leaves":110}}


def test_repeated_edits_preserve_separate_workflow_and_saved_audio(monkeypatch):
    import song_visit_bpm
    monkeypatch.setattr(song_visit_bpm,'backing_plays_the_active_song',lambda s:False)
    s=session();s['backing_track_bpm']=145
    untouched=copy.deepcopy(s)
    for delta,expected in [(5,105),(5,110),(-5,105),(-5,100),(5,105)]:
        adjust_tempo(s,delta,on_backing_change=lambda:pytest.fail('Separate workflow transport was changed'))
        assert current_bpm(s)==expected
        assert {k:v for k,v in s['_song_visit_bpm'].items() if k!='song'}=={'epoch':7,'bpm':expected}  # the canonical record also names the song
    for key in ('uploaded_audio','multitrack_project_tempo','bpm_by_source','backing_track_bpm'):
        assert s[key]==untouched[key]
    # Refresh restores the existing visit; a new activation ignores that choice.
    refreshed=copy.deepcopy(s)
    assert current_bpm(refreshed)==105
    refreshed[ACTIVE_SONG_ACTIVATION_EPOCH_KEY]=8
    assert song_visit_bpm.song_visit_bpm(refreshed)==0


def test_active_backing_uses_canonical_writer_and_slider_domain(monkeypatch):
    import backing_track_state as bts
    import song_visit_bpm
    monkeypatch.setattr(song_visit_bpm,'backing_plays_the_active_song',lambda s:True)
    monkeypatch.setattr(bts,'backing_state_owner',lambda s:'catalog|autumn')
    s=session()
    bts.write_canonical_backing_state(s,{'backing_track_bpm':100,'backing_groove_style':'Jazz swing','backing_time_signature':'4/4'},reason='backing_context_catalog')
    events=[]
    for delta,expected in [(5,105),(5,110),(-5,105)]:
        adjust_tempo(s,delta,on_backing_change=lambda:events.append(current_bpm(s)))
        assert current_bpm(s)==expected
        assert bts.own_settings_record(s)['backing_track_bpm']==expected
        assert s['backing_track_bpm']==expected
        assert s['bpm']==expected
        assert bts.own_settings_record(s)['backing_groove_style']=='Jazz swing'
    assert events==[105,110,105]


def test_buttons_accumulate_from_latest_canonical_value(monkeypatch):
    import song_visit_bpm
    monkeypatch.setattr(song_visit_bpm,'backing_plays_the_active_song',lambda s:False)
    at=AppTest.from_string("""
import streamlit as st
from tests.test_sidebar_tempo_controls import session
from sidebar_tempo_controls import render_tempo_header,adjust_tempo
for k,v in session().items():
    st.session_state.setdefault(k,v)
def step(delta):
    adjust_tempo(st.session_state,delta)
render_tempo_header(st.sidebar,st.session_state,'Practice / Concert Key',step)
""").run()
    for label,expected in [('+5',105),('+5',110),('\u22125',105)]:
        next(b for b in at.button if b.label==label).click().run()
        assert not at.exception,[e.value for e in at.exception]
        assert at.session_state['_song_visit_bpm']['bpm']==expected
    at.session_state['_song_visit_bpm']={'epoch':7,'bpm':138}
    at.run();next(b for b in at.button if b.label=='+5').click().run()
    assert at.session_state['_song_visit_bpm']['bpm']==143
    for bpm,label in [(240,'+5'),(20,'\u22125')]:
        at.session_state['_song_visit_bpm']={'epoch':7,'bpm':bpm};at.run()
        assert next(b for b in at.button if b.label==label).disabled


def test_quick_edit_updates_score_tempo_without_replacing_notes(monkeypatch):
    import song_visit_bpm
    from song_coach_development_notation import development_abc
    monkeypatch.setattr(song_visit_bpm,'backing_plays_the_active_song',lambda s:False)
    s=session()
    events=[dict(measure=0,beat=0,duration_beats=1,is_rest=False,pitch='D4'),
            dict(measure=0,beat=1,duration_beats=3,is_rest=False,pitch='F4')]
    original=copy.deepcopy(events)
    def score():
        return development_abc(events,['Dm7'],key='C',meter='4/4',bpm=current_bpm(s),title='Same idea',clef='treble')
    before=score()
    adjust_tempo(s,5)
    after=score()
    assert before.replace('Q:1/4=100','Q:1/4=105')==after
    assert 'Q:1/4=105' in after
    assert events==original


def test_new_activation_uses_source_default_and_return_does_not_restore_visit_edit(monkeypatch):
    import song_visit_bpm
    monkeypatch.setattr(song_visit_bpm,'backing_plays_the_active_song',lambda s:False)
    # Defaults are a source input, never stored by the quick command.
    monkeypatch.setattr(song_visit_bpm,'active_song_own_bpm',lambda s: song_visit_bpm.song_visit_bpm(s) or s['fixture_default'])
    # sidebar module's imported authority is the same reader, projected here
    # to exercise canonical visit expiry without loading catalog UI.
    import sidebar_tempo_controls as controls
    monkeypatch.setattr(controls,'active_song_own_bpm',song_visit_bpm.active_song_own_bpm)
    s=session();s['fixture_default']=110
    adjust_tempo(s,5);assert current_bpm(s)==105
    s[ACTIVE_SONG_ACTIVATION_EPOCH_KEY]=8;s['fixture_default']=96
    assert current_bpm(s)==96
    s[ACTIVE_SONG_ACTIVATION_EPOCH_KEY]=9;s['fixture_default']=110
    assert current_bpm(s)==110


def test_owner_scoped_backing_slider_cannot_revert_sidebar_edit(monkeypatch):
    import backing_track_state as bts
    import song_visit_bpm
    from songs.playback_defaults import backing_bpm_slider_widget_key
    import backing_practice_key_control
    monkeypatch.setattr(song_visit_bpm,'backing_plays_the_active_song',lambda s:True)
    monkeypatch.setattr(bts,'backing_state_owner',lambda s:'catalog|autumn')
    monkeypatch.setattr(backing_practice_key_control,'backing_bpm_control_owner',lambda s:'catalog')
    s=session();sid='pk::Jazz::Autumn Leaves';s['_active_bpm_sync_id']=sid
    owner_key=backing_bpm_slider_widget_key(sid,owner='catalog')
    twin_key=backing_bpm_slider_widget_key(sid)
    s[owner_key]=124;s[twin_key]=124
    s['_song_visit_bpm']={'epoch':7,'bpm':124}
    bts.write_canonical_backing_state(s,{'backing_track_bpm':124,'backing_groove_style':'Jazz swing','backing_time_signature':'4/4'},reason='backing_context_catalog')
    for expected in (129,134,139):
        adjust_tempo(s,5)
        assert current_bpm(s)==expected
        assert s[owner_key]==s[twin_key]==s['backing_track_bpm']==s['bpm']==expected
