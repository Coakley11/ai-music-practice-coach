"""Transfers require an actual timed example and its displayed notation."""
from streamlit.testing.v1 import AppTest
from song_coach_idea import motif_notation_receipt

SCRIPT="""
import streamlit as st
from song_coach_idea import render_send_button
original=st.session_state.get("source",{})
render_send_button(st,st.session_state,original,source="motif",title="Selected motif",
    key="C",instrument="Piano",widget_key="send",notation_abc=st.session_state.get("abc",""))
"""
MATERIAL={"midi":[60,62],"rhythm_events":[{"on":0,"dur":0.5,"n":0},
    {"on":0.5,"dur":0.5,"rest":True},{"on":1,"dur":1,"n":1}],"pattern":{"direction":"up"}}


def test_transfer_is_absent_without_score_or_timed_music():
    at=AppTest.from_string(SCRIPT).run()
    assert not at.button
    at.session_state["source"]=MATERIAL
    at.run()
    assert not at.button
    at.session_state["abc"]="X:1 K:C C z D|"
    at.run()
    assert not at.exception
    assert at.button(key="send")
    at.session_state["source"]={"objective":"Explore rhythm"}
    at.run()
    assert not at.button


def test_notation_receipt_expires_after_music_or_generation_settings_change():
    import copy
    state={"focus":"Rhythm","style":"Swing"}
    receipt=motif_notation_receipt(MATERIAL,state,key="C",instrument="Piano",level="Intermediate")
    state["bpm"]=135
    assert receipt==motif_notation_receipt(MATERIAL,state,key="C",instrument="Piano",level="Intermediate")
    state["focus"]="Pentatonic"
    assert receipt!=motif_notation_receipt(MATERIAL,state,key="C",instrument="Piano",level="Intermediate")
    material=copy.deepcopy(MATERIAL);material["rhythm_events"][0]["dur"]=1
    assert receipt!=motif_notation_receipt(material,{},key="C",instrument="Piano",level="Intermediate")
