from dataclasses import replace
from tests.test_song_coach_development import context
from song_coach_scope import build_scope, coach_sections
from song_coach_guided_music import guided_form_ranges


def test_grouped_guided_sections_map_to_each_actual_form_occurrence():
    ctx = context(order=["A","B","A"])
    scope = build_scope(ctx, coach_sections(ctx)[0].section_id, 1, 8)
    assert guided_form_ranges(ctx, scope) == [(1,8),(17,24)]
    subset = build_scope(ctx, coach_sections(ctx)[0].section_id, 3,6)
    assert guided_form_ranges(ctx, subset) == [(3,6),(19,22)]
    assert guided_form_ranges(ctx, replace(scope, names=("missing",))) == []


def test_guided_button_appends_written_phrase_and_retains_all_prior_events():
    from streamlit.testing.v1 import AppTest
    script = '''
import streamlit as st
from types import SimpleNamespace
from tests.test_song_coach_development import context
from song_coach_scope import build_scope, coach_sections
from song_coach_plan import build_coaching_plan
from song_coach_state import CoachState
import song_coach_development_ui as ui
from song_coach_guided_music import render_guided_music
ctx=context(order=["A","B","A"])
scope=build_scope(ctx,coach_sections(ctx)[0].section_id,1,8)
plan=build_coaching_plan(ctx,scope,level="Advanced",focus="motif_development")
rec=SimpleNamespace(scope=scope,plan=plan,state=CoachState())
ui.render_playback=lambda *a,**k: st.caption("Shared playback")
ui._notation=lambda *a,**k: st.caption("Shared notation")
render_guided_music(st,st.session_state,ctx,rec)
'''
    import song_coach_development_ui as ui
    original = ui.render_playback, ui._notation
    try:
        at = AppTest.from_string(script,default_timeout=60).run()
        assert not at.exception, [e.value for e in at.exception]
        first = at.session_state["_song_coach_guided_music"][1]
        next(b for b in at.button if b.label == "Learn the Next Phrase").click().run()
        assert not at.exception, [e.value for e in at.exception]
        result = at.session_state["_song_coach_guided_music"][1]
        assert (result.start,result.end) == (1,16)
        assert result.phrases[:len(first.phrases)] == first.phrases
        assert all(p.end-p.start+1>=8 for p in result.phrases)
        next(b for b in at.button if b.label == "Try It Yourself").click().run()
        assert not at.exception,[e.value for e in at.exception]
        independent=at.session_state["_song_coach_guided_music"][1]
        assert independent.end==16
        assert independent.phrases[:-1]==first.phrases
        assert independent.phrases[-1].role=="independent"
        assert all(e.is_rest for e in independent.phrases[-1].events)
        at.selectbox[0].set_value((17,24)).run()
        assert not at.exception
        music = at.session_state["_song_coach_guided_music"][1]
        assert (music.start,music.end)==(17,24)
    finally:
        ui.render_playback,ui._notation=original
