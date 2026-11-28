"""Advanced playback settings carries the card's settings icon (user, 2026-11-27).

One expander serves every Backing source (Catalog, Custom, Jam Session Generator, Entry & Style Jam, Composition,
Missions): it is drawn by ``_render_backing_step2_playback_action``, the single playback-settings step of the page.
"""

from __future__ import annotations

import re
from pathlib import Path

from music_feature_icons import FEATURE_ICONS

APP = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")


def _expander_call() -> str:
    start = APP.index('with st.expander("Advanced playback settings"')
    return APP[start:APP.index("):", start) + 2]


def test_the_expander_uses_the_cards_settings_icon_through_its_icon_slot():
    call = _expander_call()
    assert 'icon=FEATURE_ICONS.get("action_settings"' in call
    # The card's own settings button uses the same entry.
    assert "FEATURE_ICONS.get('action_settings', '⚙️')} Advanced settings" in APP
    assert FEATURE_ICONS["action_settings"] == "⚙️"


def test_label_key_and_toggle_are_unchanged():
    call = _expander_call()
    assert call.startswith('with st.expander("Advanced playback settings", key=BACKING_ADVANCED_SETTINGS_KEY')
    assert "on_change=_note_backing_advanced_toggle" in call
    assert "expanded=" not in call


def test_one_expander_for_every_backing_source():
    assert len(re.findall(r'st\.expander\(\s*"Advanced playback settings"', APP)) == 1
    fn = APP.index("def _render_backing_step2_playback_action(")
    nxt = APP.index("\ndef ", fn + 10)
    assert fn < APP.index('with st.expander("Advanced playback settings"') < nxt
    assert APP.count("_render_backing_step2_playback_action(") == 2  # the definition and the page's one call
