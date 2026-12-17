"""Focused real Streamlit widget tests, independent of the older app nav harness."""
import pytest


@pytest.fixture(autouse=True)
def restore_render_dependencies():
    # AppTest runs its script in this interpreter. Restore test-only adapters so
    # a later legacy test never inherits a fake save or context resolver.
    import song_coach_ui as ui
    import song_coach_state as state
    import song_coach_player as player
    import song_coach_development_ui as development_ui
    slots = [(ui, "commit"), (state, "commit"), (development_ui, "commit"),
             (ui, "creative_coach_context"), (player, "render_practice_loop")]
    original = [(module, key, getattr(module, key)) for module, key in slots]
    yield
    for module, key, value in original:
        setattr(module, key, value)

SCRIPT = '''
import streamlit as st
from song_coach_context import build_song_coach_context
from song_coach_state import reconcile, SONG_COACH_STATE_KEY
import song_coach_development_ui as ui
def save(session, state, *, interaction):
    session[SONG_COACH_STATE_KEY] = state.to_dict()
ui.commit = save
ctx = build_song_coach_context(identity="custom|ui-test", source_kind="custom",
    concert_sections={"A": ["Em7", "A7", "Dmaj7", "Gmaj7", "C#m7b5", "F#7", "Bm", "Bm"],
                      "B": ["Dm7", "G7", "Cmaj7", "Cmaj7", "Gm7", "C7", "Fmaj7", "Fmaj7"]},
    concert_key="Bm", chart_key="Bm", instrument="Piano", bpm=100)
rec = reconcile(st.session_state, ctx, level="Intermediate", focus="motif_development")
ui.render_development(st, st.session_state, ctx, rec, "Bossa nova")
'''


def test_build_change_level_and_extend_without_rewriting_previous_music():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string(SCRIPT, default_timeout=60).run()
    assert not at.exception
    button = next(b for b in at.button if b.label == "Turn the idea into music")
    button.click().run()
    assert not at.exception, [e.value for e in at.exception]
    first = at.session_state["song_coach_session"]["development"]["result"]
    assert first["end"] == 8
    assert len(first["phrases"]) >= 1
    next(b for b in at.button if b.label == "Learn the Next Phrase").click().run()
    assert not at.exception, [e.value for e in at.exception]
    second = at.session_state["song_coach_session"]["development"]["result"]
    assert second["end"] == 16
    assert second["phrases"][:len(first["phrases"])] == first["phrases"]
    next(r for r in at.get("button_group") if r.label == "Development level").set_value("Beginner").run()
    assert not at.exception
    next(r for r in at.radio if r.label == "Passage selection").set_value("Select a Custom Bar Range").run()
    next(n for n in at.number_input if n.label == "From song bar").set_value(1).run()
    next(n for n in at.number_input if n.label == "Through song bar").set_value(4).run()
    next(b for b in at.button if b.label == "Turn the idea into music").click().run()
    assert not at.exception
    assert at.session_state["song_coach_session"]["development"]["result"]["end"] == 4


def test_custom_range_crosses_sections_and_original_reference_survives():
    from streamlit.testing.v1 import AppTest
    from song_coach_idea import capture_idea
    from song_coach_state import CoachState
    at = AppTest.from_string(SCRIPT, default_timeout=60)
    idea = capture_idea("rhythm", {}, title="My rhythmic idea", objective="Leave room to breathe")
    at.session_state["song_coach_session"] = CoachState(identity="custom|ui-test", idea=idea.to_dict()).to_dict()
    at.run()
    assert not at.exception
    next(r for r in at.radio if r.label == "Passage selection").set_value("Select a Custom Bar Range").run()
    next(n for n in at.number_input if n.label == "From song bar").set_value(5).run()
    next(n for n in at.number_input if n.label == "Through song bar").set_value(12).run()
    next(b for b in at.button if b.label == "Turn the idea into music").click().run()
    assert not at.exception, [e.value for e in at.exception]
    state = at.session_state["song_coach_session"]
    assert (state["development"]["result"]["start"], state["development"]["result"]["end"]) == (5, 12)
    assert state["idea"] == idea.to_dict()


def test_independent_continuation_and_score_pages_preserve_written_opening():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string(SCRIPT, default_timeout=60).run()
    next(s for s in at.selectbox if s.label == "Coaching Focus").set_value("Interval Development").run()
    next(s for s in at.selectbox if s.label == "Musical relationship").set_value("Fourths").run()
    next(b for b in at.button if b.label == "Turn the idea into music").click().run()
    first = at.session_state["song_coach_session"]["development"]["result"]
    next(b for b in at.button if b.label == "Try It Yourself").click().run()
    assert not at.exception, [e.value for e in at.exception]
    result = at.session_state["song_coach_session"]["development"]["result"]
    assert result["phrases"][:-1] == first["phrases"]
    assert result["phrases"][-1]["role"] == "independent"
    next(r for r in at.radio if r.label == "Sheet music view").set_value("8-bar pages").run()
    next(s for s in at.selectbox if s.label == "Score page").set_value((9,16)).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["song_coach_session"]["development"]["result"] == result


def test_send_callback_changes_tabs_without_overwriting_source_or_song():
    from streamlit.testing.v1 import AppTest
    script = '''
import streamlit as st
import song_coach_state
from song_coach_idea import render_send_button
def save(session, state, *, interaction):
    session["song_coach_session"] = state.to_dict()
song_coach_state.commit = save
st.session_state.setdefault("active_catalog_pick_key", "Jazz|Autumn Leaves")
st.radio("Creative tool", ["Motif", "Song-Aware Coaching"], key="improv_intelligence_tab")
original = {"midi": [62, 61, 59], "notes": ["D", "C#", "B"], "custom_metadata": {"kept": True}, "rhythm_events": [{"on": 0, "dur": 1, "n": 0}, {"on": 1, "dur": 1, "n": 1}, {"on": 2, "dur": 1, "n": 2}, {"on": 3, "dur": 1, "rest": True}]}
render_send_button(st, st.session_state, original, source="motif", title="My selected idea",
                   key="Bm", instrument="Piano", widget_key="send", notation_abc="X:1\\nM:4/4\\nK:Bm\\nD ^C B z|")
'''
    at = AppTest.from_string(script, default_timeout=60).run()
    assert not at.exception
    at.button(key="send").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["improv_intelligence_tab"] == "Song-Aware Coaching"
    assert at.session_state["active_catalog_pick_key"] == "Jazz|Autumn Leaves"
    assert at.session_state["song_coach_session"]["idea"]["original"]["midi"] == [62, 61, 59]
    assert at.session_state["song_coach_session"]["idea"]["original"]["custom_metadata"] == {"kept": True}
    transferred=at.session_state["song_coach_session"]["idea"]
    assert transferred["original"]["rhythm_events"][-1] == {"on":3,"dur":1,"rest":True}
    assert transferred["notation"]["abc"] == "X:1\nM:4/4\nK:Bm\nD ^C B z|"


@pytest.mark.parametrize("relationship,label",[("interval_development","Interval Development"),("pattern_development","Pattern Development")])
def test_original_guided_panel_and_new_approach_both_render(relationship,label):
    from streamlit.testing.v1 import AppTest
    script = '''
import streamlit as st
from types import SimpleNamespace
from song_coach_context import build_song_coach_context
import song_coach_ui as ui
import song_coach_state
import song_coach_player
def save(session, state, *, interaction):
    session["song_coach_session"] = state.to_dict()
ui.commit = save
song_coach_state.commit = save
song_coach_player.render_practice_loop = lambda *a, **k: st.caption("Backing loop placeholder for the widget test")
ctx = build_song_coach_context(identity="custom|whole-ui", source_kind="custom",
    concert_sections={"A": ["Em7", "A7", "Dmaj7", "Gmaj7"]*2}, concert_key="Bm", instrument="Piano", bpm=100)
ui.creative_coach_context = lambda *a: ctx
ui.render_song_aware_coaching_tab(st, session_state=st.session_state, improv_ctx=SimpleNamespace())
'''
    at = AppTest.from_string(script, default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    at.button(key="song_coach_build").click().run()
    assert not at.exception
    assert at.session_state["song_coach_session"]["plan_id"]
    next(s for s in at.selectbox if s.label == "Coaching Focus").set_value(relationship).run()
    assert not at.exception
    assert any(b.label == "Turn the idea into music" for b in at.button)
    assert next(s for s in at.selectbox if s.label == "Coaching Focus").value == label


@pytest.mark.parametrize("actions",[("Learn the Next Phrase",)*3,("Try It Yourself",)*3,
    ("Learn the Next Phrase","Try It Yourself","Learn the Next Phrase")])
def test_repeated_equal_length_widget_continuations_keep_all_previous_music(actions):
    from streamlit.testing.v1 import AppTest
    start=SCRIPT.index('    concert_sections=')
    end=SCRIPT.index('    concert_key=',start)
    long_script=SCRIPT[:start]+'    concert_sections={name:["Dm7","G7","Cmaj7","Cmaj7"]*2 for name in ["A1","A2","B","A3"]},\n'+SCRIPT[end:]
    at=AppTest.from_string(long_script,default_timeout=60).run()
    next(s for s in at.selectbox if s.label=="Song section").set_value((9,16,"A2")).run()
    next(b for b in at.button if b.label=="Turn the idea into music").click().run()
    previous=at.session_state["song_coach_session"]["development"]["result"]
    original=previous
    for label in actions:
        end=24
        next(b for b in at.button if b.label==label).click().run()
        assert not at.exception,[e.value for e in at.exception]
        result=at.session_state["song_coach_session"]["development"]["result"]
        assert (result["start"],result["end"])==(9,end)
        assert result["phrases"][:len(original["phrases"])]==original["phrases"]
        assert at.session_state["song_coach_session"]["development"]["unit_length"]==8
        if label=="Try It Yourself":
            assert result["phrases"][-1]["role"]=="independent"
            assert all(e["is_rest"] for e in result["phrases"][-1]["events"])
        previous=result


@pytest.mark.parametrize("choice,label",[("interval_development","Interval Development"),("pattern_development","Pattern Development")])
def test_main_guided_focus_routes_to_actual_relationship_development(choice,label):
    from streamlit.testing.v1 import AppTest
    script=SCRIPT[:SCRIPT.index('ui.render_development')]+"""
import song_coach_ui as coach_ui
coach_ui._render_selectors(st,st.session_state,ctx,rec)
"""
    at=AppTest.from_string(script,default_timeout=60).run()
    next(s for s in at.selectbox if s.label=="Coaching Focus").set_value(choice).run()
    assert not at.exception,[e.value for e in at.exception]
    assert at.session_state["song_coach_lesson_mode"]=="Develop an idea through the song"
    assert any(v==label for k,v in at.session_state.filtered_state.items() if k.endswith("_focus"))


def test_guided_uses_the_same_absolute_section_and_custom_range_controls():
    from streamlit.testing.v1 import AppTest
    script="""
import streamlit as st
from tests.test_song_coach_development import context
from song_coach_state import reconcile
import song_coach_ui as ui
import song_coach_state

def save(session,state,*,interaction):
    session["song_coach_session"]=state.to_dict()
ui.commit=save
song_coach_state.commit=save
ctx=context({name:["Dm7","G7","Cmaj7","Cmaj7"]*2 for name in ["A1","A2","B","A3"]})
rec=reconcile(st.session_state,ctx,level="Intermediate",focus="motif_development")
ui._render_selectors(st,st.session_state,ctx,rec)
"""
    at=AppTest.from_string(script,default_timeout=60).run()
    next(s for s in at.selectbox if s.label=="Song section").set_value((9,16,"A2")).run()
    assert not at.exception,[e.value for e in at.exception]
    draft=at.session_state["song_coach_session"]["draft"]
    assert (draft["section_id"],draft["start_bar"],draft["end_bar"])==("song-form",9,16)
    next(r for r in at.radio if r.label=="Passage selection").set_value("Select a Custom Bar Range").run()
    next(n for n in at.number_input if n.label=="From song bar").set_value(7).run()
    next(n for n in at.number_input if n.label=="Through song bar").set_value(14).run()
    assert not at.exception,[e.value for e in at.exception]
    draft=at.session_state["song_coach_session"]["draft"]
    assert (draft["start_bar"],draft["end_bar"])==(7,14)
