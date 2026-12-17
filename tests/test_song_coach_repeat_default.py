"""Actual shared playback widgets used by both approaches; no audio or browser needed."""
import pytest
from streamlit.testing.v1 import AppTest

@pytest.mark.parametrize("prefix",["song_coach_guided_review","song_coach_dev_review"])
def test_twice_default_full_combined_range_and_manual_preference(monkeypatch,prefix):
    import streamlit as st
    import song_coach_transport
    def transport(loop,**kwargs):
        st.session_state["observed_transport"]=(loop.request.start_bar,loop.request.end_bar,kwargs["repeats"])
    monkeypatch.setattr(song_coach_transport,"render_transport",transport)
    script="""
import streamlit as st
from tests.test_song_coach_development import context,build
from song_coach_development import independent_continuation
from song_coach_development_ui import render_playback
ctx=context()
opening=build(ctx,end=8,level="Intermediate")
combined=independent_continuation(ctx,opening,end=16)
render_playback(st,st.session_state,ctx,combined,combined.phrases[0],PREFIX)
""".replace("PREFIX",repr(prefix))
    at=AppTest.from_string(script,default_timeout=60).run()
    assert not at.exception,[e.value for e in at.exception]
    repeat=next(s for s in at.selectbox if s.label.endswith("Repeats"))
    assert repeat.options==["Once","Twice","4 times","8 times","10 times"]
    assert repeat.value==2
    assert at.session_state["observed_transport"]==(1,16,2)
    repeat.set_value(1).run()
    at.run()
    assert at.session_state["observed_transport"]==(1,16,1)
    next(s for s in at.selectbox if s.label.endswith("Repeats")).set_value(4).run()
    at.run()
    assert at.session_state["observed_transport"]==(1,16,4)


def test_prepared_variants_and_repeats_do_not_rerender_audio(monkeypatch):
    import streamlit as st
    from dataclasses import replace
    import song_coach_transport
    import song_coach_development_audio
    calls=[];held={}
    def transport(loop,**kwargs):
        held["loop"]=loop
        if not loop.wav:return {"revision":kwargs["revision"],"nonce":"one-play"}
    def prepare(*args,**kwargs):
        calls.append(kwargs["mode"])
        return replace(held["loop"],wav=b"prepared")
    monkeypatch.setattr(song_coach_transport,"render_transport",transport)
    monkeypatch.setattr(song_coach_development_audio,"form_demonstration",prepare)
    script="""
import streamlit as st
from tests.test_song_coach_development import context,build
from song_coach_development_ui import render_playback
ctx=context()
music=build(ctx,end=8,level="Intermediate")
prepared=render_playback(st,st.session_state,ctx,music,music.phrases[0],"cache-review")
if prepared: st.rerun()
"""
    at=AppTest.from_string(script,default_timeout=60).run()
    assert not at.exception,[e.value for e in at.exception]
    assert calls==["Melody and backing"]
    for mode in ("Backing only","Melody only","Melody and backing"):
        next(g for g in at.get("button_group") if g.label=="Playback").set_value(mode).run()
        assert not at.exception,[e.value for e in at.exception]
    assert calls==["Melody and backing","Backing","Melody"]
    next(s for s in at.selectbox if s.label.endswith("Repeats")).set_value(10).run()
    assert not at.exception,[e.value for e in at.exception]
    assert len(calls)==3
    assert len(at.session_state["_song_coach_audio_cache"])==3
