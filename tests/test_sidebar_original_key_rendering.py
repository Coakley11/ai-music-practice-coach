"""Render the actual application sidebar source with real Streamlit containers."""
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest

@pytest.mark.parametrize("original",["Bm","Not selected"])
def test_actual_original_key_block_renders_with_key_and_tempo_controls(original):
    source=Path("streamlit_music_practice_app.py").read_text(encoding="utf-8")
    first=source.index('_sidebar_original_key_label =')
    last=source.index('\nif is_fixed_practice_key_mode',first)
    block=source[first:last]
    script="""
import streamlit as st
from music_feature_icons import FEATURE_ICONS,render_instrument_option_font,instrument_option_label
from sidebar_tempo_controls import render_tempo_header,adjust_tempo
from tests.test_sidebar_tempo_controls import session
_working_sidebar=st.sidebar
_custom_preview_only=False
for k,v in session().items():st.session_state.setdefault(k,v)
original_key=ORIGINAL
""".replace('ORIGINAL',repr(original))+block+"""
def step(delta):adjust_tempo(st.session_state,delta)
render_tempo_header(st.sidebar,st.session_state,"Practice / Concert Key",step)
render_instrument_option_font(st)
st.sidebar.selectbox("Instrument",["Piano","Clarinet"],index=1,format_func=instrument_option_label,key="instrument")
"""
    at=AppTest.from_string(script).run()
    assert not at.exception,[e.value for e in at.exception]
    assert any("Song Original Key" in m.value and original in m.value for m in at.sidebar.markdown)
    assert any("Practice / Concert Key" in m.value for m in at.sidebar.markdown)
    assert at.sidebar.selectbox[0].value=="Clarinet"
    assert at.sidebar.button(key="sidebar_bpm_minus")
    assert at.sidebar.button(key="sidebar_bpm_plus")
