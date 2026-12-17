"""Audio preparation must not clean up score widgets rendered after the player."""
from dataclasses import replace
from streamlit.testing.v1 import AppTest
from tests.test_song_coach_development_ui import SCRIPT


def test_score_page_and_follow_survive_single_play_audio_preparation(monkeypatch):
    import streamlit as st
    import song_coach_transport
    import song_coach_development_audio
    import song_coach_development_ui as ui
    held={}
    notation=[]
    def transport(loop,**kwargs):
        held['stub']=loop
        if st.session_state.get('test_request_audio') and not loop.wav:
            return {'revision':kwargs['revision'],'nonce':'single-play'}
    def prepare(*args,**kwargs):
        return replace(held['stub'],wav=b'prepared')
    monkeypatch.setattr(song_coach_transport,'render_transport',transport)
    monkeypatch.setattr(song_coach_development_audio,'form_demonstration',prepare)
    monkeypatch.setattr(ui,'_notation',lambda *args,**kwargs:notation.append(kwargs))
    script=SCRIPT.replace('ui.render_development(',
        'st.button("Test Play",on_click=lambda:st.session_state.update(test_request_audio=True))\nui.render_development(')
    original_commit=ui.commit
    try:
        at=AppTest.from_string(script,default_timeout=60).run()
        next(b for b in at.button if b.label=='Turn the idea into music').click().run()
        next(b for b in at.button if b.label=='Learn the Next Phrase').click().run()
        next(r for r in at.radio if r.label=='Sheet music view').set_value('8-bar pages').run()
        next(s for s in at.selectbox if s.label=='Score page').set_value((9,16)).run()
        assert not at.exception,[e.value for e in at.exception]
        original=at.session_state['song_coach_session']['development']['result']
        next(b for b in at.button if b.label=='Test Play').click().run()
        assert not at.exception,[e.value for e in at.exception]
        assert next(r for r in at.radio if r.label=='Sheet music view').value=='8-bar pages'
        assert next(s for s in at.selectbox if s.label=='Score page').value==(9,16)
        assert next(c for c in at.checkbox if c.label=='Follow playback automatically').value
        assert notation[-1]['page_bars']==8 and notation[-1]['initial_start']==9
        assert at.session_state['song_coach_session']['development']['result']==original
        assert at.session_state['_song_coach_development_audio']['loop'].wav==b'prepared'
    finally:
        # SCRIPT's test-only save adapter is deliberately restored too.
        ui.commit=original_commit
