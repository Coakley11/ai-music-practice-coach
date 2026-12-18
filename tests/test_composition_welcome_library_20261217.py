"""The Composition welcome page lists every saved composition and reopens one (owner 2026-12-17)."""
from streamlit.testing.v1 import AppTest


def _app() -> None:
    import streamlit as st

    from composition_document import bootstrap_from_vision
    from composition_library import save_document_to_library, set_active_document
    from composition_studio_page import _render_welcome_entry, inject_composition_studio_styles

    if "seeded" not in st.session_state:
        for title in ("First Song", "Second Song", "Third Song"):
            doc = bootstrap_from_vision(genre="Pop", song_idea="x", title=title, key="C major", bpm=100, meter="4/4")
            set_active_document(st.session_state, doc)
            save_document_to_library(st.session_state, doc)
        st.session_state.pop("composer_active_document", None)  # "Start new song": the welcome page
        st.session_state["seeded"] = True
    inject_composition_studio_styles()
    _render_welcome_entry(st.session_state)
    from composition_library import get_active_document

    st.session_state["_now_editing"] = (get_active_document(st.session_state) or {}).get("title", "")


def test_every_saved_composition_is_listed_and_one_reopens():
    at = AppTest.from_function(_app, default_timeout=60).run()
    assert not at.exception
    opens = [b for b in at.button if str(b.key or "").startswith("composer_lib_open_")]
    assert len(opens) == 3
    assert any("Second Song" in str(m.value) for m in at.markdown)
    opens[1].click().run()
    assert not at.exception
    assert at.session_state["_now_editing"] != ""
