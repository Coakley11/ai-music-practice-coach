from pathlib import Path
from streamlit.testing.v1 import AppTest
from music_feature_icons import instrument_option_label


def test_native_selector_keeps_canonical_values_with_embedded_clarinet_font():
    at=AppTest.from_string("""
import streamlit as st
from music_feature_icons import instrument_option_label,render_instrument_option_font
render_instrument_option_font(st)
st.selectbox("Instrument",["Piano","Clarinet","Tenor Saxophone"],format_func=instrument_option_label,key="instrument")
""").run()
    at.selectbox[0].set_value("Clarinet").run()
    assert not at.exception
    assert at.session_state["instrument"]=="Clarinet"
    assert "\ue000" in instrument_option_label("Clarinet")
    from types import SimpleNamespace
    from music_feature_icons import render_instrument_option_font
    styles=[]
    render_instrument_option_font(SimpleNamespace(html=styles.append))
    assert any("@font-face" in m and "data:font/ttf;base64" in m for m in styles)
    assert (Path("static/instrument_icons/clarinet.ttf").read_bytes()[:4])==b"\x00\x01\x00\x00"
