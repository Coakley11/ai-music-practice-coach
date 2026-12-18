"""Responsive sizing host for the existing shared ABCJS notation document."""
from pathlib import Path
import streamlit.components.v1 as components
_score = components.declare_component("song_coach_score", path=str(Path(__file__).parent / "static" / "song_coach_score"))

def render_score_document(document, *, follow=None):
    return _score(document=document,follow=follow or {},key="song_coach_responsive_score",default=None)
