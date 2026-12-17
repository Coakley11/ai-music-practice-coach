"""Exercise the real passage widgets, not independent copies of range logic."""
from streamlit.testing.v1 import AppTest

SCRIPT = """
import streamlit as st
from song_coach_context import build_song_coach_context
from song_coach_passage_controls import render_passage
ctx=build_song_coach_context(identity="custom|sections",source_kind="custom",
    concert_sections={"A1":["Dm7"]*8,"A2":["G7"]*8,"B":["Cmaj7"]*8,"A3":["Fmaj7"]*8},
    concert_key="C",instrument="Piano",bpm=100)
level=st.selectbox("Level",["Intermediate","Advanced","Beginner"])
st.session_state["actual_range"]=render_passage(st,st.session_state,ctx,level,"test")
"""


def test_section_change_updates_both_read_only_bounds_immediately():
    at=AppTest.from_string(SCRIPT).run()
    at.selectbox[1].set_value((9,16,"A2")).run()
    assert not at.exception
    assert at.session_state["actual_range"] == (9,16)
    assert [(n.value,n.disabled) for n in at.number_input] == [(9,True),(16,True)]
    at.selectbox[1].set_value((1,32,"Entire Song")).run()
    assert at.session_state["actual_range"] == (1,32)


def test_custom_crosses_sections_and_difficulty_bounds_are_enforced():
    at=AppTest.from_string(SCRIPT).run()
    at.radio[0].set_value("Select a Custom Bar Range").run()
    at.number_input[0].set_value(7).run()
    at.number_input[1].set_value(14).run()
    assert not at.exception
    assert at.session_state["actual_range"] == (7,14)
    assert at.number_input[1].min == 7
    at.selectbox[0].set_value("Advanced").run()
    at.radio[0].set_value("Select a Custom Bar Range").run()
    assert at.session_state["actual_range"] == (1,8)  # exact complete section
    at.selectbox[0].set_value("Beginner").run()
    at.radio[0].set_value("Select a Custom Bar Range").run()
    at.number_input[0].set_value(3).run()
    at.number_input[1].set_value(3).run()
    assert at.session_state["actual_range"] == (0,0)  # reject undersized range


def test_continuation_keeps_the_original_practice_unit_length():
    from song_coach_context import build_song_coach_context
    from song_coach_form import continuation_end
    ctx=build_song_coach_context(identity="custom|long",source_kind="custom",
        concert_sections={"A":["Dm7"]*48},concert_key="C",instrument="Piano",bpm=100)
    assert continuation_end(ctx,8,"Advanced",length=8) is None
    assert continuation_end(ctx,16,"Advanced",length=16)==32
    assert continuation_end(ctx,30,"Intermediate",length=11)==41
