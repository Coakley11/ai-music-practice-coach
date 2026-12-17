"""Fresh browser defaults cannot manufacture a C/Cm key-change callback."""
from streamlit.testing.v1 import AppTest

SCRIPT = '''
import streamlit as st
from practice_key_selector import render_practice_key_selectbox
st.session_state.setdefault("canonical", "Bm")
st.session_state.setdefault("display_key_mission_backing", st.session_state.canonical)
def commit():
    selected = st.session_state.display_key_mission_backing
    if selected:
        st.session_state.canonical = selected
st.number_input("BPM", 40, 220, 82, key="bpm")
render_practice_key_selectbox(st, st.session_state, f"Practice Key — {st.session_state.bpm}",
    ["Cm", "C#m", "Dm", "Bm"], key="display_key_mission_backing", on_change=commit)
'''


def test_fresh_and_bpm_label_rerenders_explicitly_send_restored_key_without_first_option_default():
    at = AppTest.from_string(SCRIPT).run()
    assert not at.exception
    for bpm in (100, 82, 109):
        selector = at.selectbox[0]
        assert selector.value == "Bm"
        assert selector.proto.set_value
        assert selector.proto.raw_value == "Bm"
        assert not selector.proto.HasField("default")
        at.number_input[0].set_value(bpm).run()
    # A real musician choosing the first option must still be accepted.
    at.selectbox[0].set_value("Cm").run()
    assert at.session_state.canonical == "Cm"
    assert not at.warning


def test_missing_owner_seed_stays_unselected_instead_of_committing_another_key():
    at = AppTest.from_string('''
import streamlit as st
from practice_key_selector import render_practice_key_selectbox
render_practice_key_selectbox(st, st.session_state, "Practice Key", ["C","D","G"], key="new_owner")
''').run()
    assert not at.exception
    assert at.selectbox[0].value is None
    assert not at.selectbox[0].proto.HasField("default")
