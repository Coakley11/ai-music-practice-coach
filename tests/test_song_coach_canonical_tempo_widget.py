from streamlit.testing.v1 import AppTest


def test_stale_coaching_slider_cannot_override_current_tempo_on_refresh_or_return(monkeypatch):
    import song_coach_transport
    seen=[]
    monkeypatch.setattr(song_coach_transport,'render_transport',lambda loop,**kw:seen.append(loop.request.bpm))
    script='''
import streamlit as st
from tests.test_song_coach_development import context,build
from song_coach_development import Development
from song_coach_development_ui import render_playback
st.session_state.setdefault('_active_song_activation_epoch',7)
st.session_state.setdefault('_song_visit_bpm',{'epoch':7,'bpm':82})
st.session_state.setdefault('review_audio_bpm_7_82',150)
st.session_state.setdefault('music',build(end=8,level='Intermediate').to_dict())
music=Development.from_dict(st.session_state.music)
render_playback(st,st.session_state,context(),music,music.phrases[0],'review')
'''
    at=AppTest.from_string(script,default_timeout=60).run()
    assert not at.exception,[e.value for e in at.exception]
    original=at.session_state['music']
    assert at.slider[0].value==82 and seen[-1]==82
    # Simulate canonical edits on another page, including returning to a BPM
    # whose old widget token was retained by a saved session.
    for bpm in (105,82,120):
        at.session_state['_song_visit_bpm']={'epoch':7,'bpm':bpm}
        at.session_state[f'review_audio_bpm_7_{bpm}']=150
        at.run()
        assert not at.exception,[e.value for e in at.exception]
        assert at.slider[0].value==bpm and seen[-1]==bpm
        assert at.session_state['music']==original
