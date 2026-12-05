"""A deliberate Backing Feel choice is kept (user, 2026-11-28/29: Fly Me to the Moon, Pop reverted to Jazz swing and
the take played Jazz swing).

Key Cycling's remount guard ignores a redrawn Feel control that reports the song's default over the chosen groove
moments after Play. Its "default" was read from the Backing page's transport defaults, and capturing the musician's
choice writes that choice into exactly those (the play-session override and the Backing context's style). So once
Pop was chosen, the guard's "default" was Pop: the redraw reporting Jazz swing was taken as the musician's edit (saved,
rebuilt in Jazz swing), and a genuine re-pick could be thrown away. The guard also judged every Backing control's
callback by the Feel control, so a tempo change could put the saved groove back.

Now the guard compares against the song's OWN default (its catalog record; else the play session's recorded
default), and only the Feel control's own callback is ever judged noise.
"""

from __future__ import annotations

import ast
import time
from pathlib import Path

import pytest
from types import SimpleNamespace
from unittest.mock import patch

from backing_key_cycle import _song_own_default_groove, settings_change_is_remount_noise
from backing_play_session import capture_backing_play_session_overrides
from backing_track_state import canonical_backing_filters, commit_backing_canonical_blob_only
from backing_transport_intent import note_playback_settings_changed, transport_intent

APP = Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py"
FLY = "Jazz\x1fFly Me to the Moon — Bart Howard"


def _fly(**extra) -> dict:
    s = {
        "studio_page": "backing",
        "active_music_source": "catalog_song",
        "active_catalog_pick_key": FLY,
        "selected_song": {"pick_key": FLY, "title": "Fly Me to the Moon"},
        "backing_context": {"source": "regular_song", "bound_pick_key": FLY, "active_song_id": FLY,
                            "song_title": "Fly Me to the Moon", "groove": "Jazz swing", "style": ""},
        "backing_groove_style": "Jazz swing",
        "_backing_transport_intent": "playing",
    }
    s.update(extra)
    return s


def _choose(s: dict, groove: str) -> None:
    """The musician's Feel choice through the app's normal path: saved and captured as Backing's temporary setting."""
    s["backing_groove_style"] = groove
    commit_backing_canonical_blob_only(s, reason="test_feel_edit")
    capture_backing_play_session_overrides(s)


def _take_installed_just_now(s: dict) -> None:
    s["_kc_settings_applied_this_play"] = True
    s["_kc_settings_applied_at"] = time.time()


def _saved(s: dict) -> str:
    return str((canonical_backing_filters(s) or {}).get("backing_groove_style") or "")


# --- the guard's "default" is the song's, never the musician's -----------------------------------------------------


def test_fly_me_to_the_moons_own_default_is_jazz_swing_even_after_pop_was_chosen():
    s = _fly()
    _choose(s, "Pop groove")
    assert _saved(s) == "Pop groove"
    assert _song_own_default_groove(s) == "Jazz swing"


def test_the_redrawn_default_right_after_a_pop_take_is_ignored():
    """The case the guard exists for, with the real defaults (no mock): before, it said False here."""
    s = _fly()
    _choose(s, "Pop groove")
    _take_installed_just_now(s)
    s["backing_groove_style"] = "Jazz swing"  # the redrawn control
    assert settings_change_is_remount_noise(s)


def test_re_picking_pop_is_kept_while_the_context_still_says_pop():
    """The saved groove went back to Jazz swing but the Backing context still says Pop: picking Pop is the musician's.
    Before, the guard's "default" was that stale Pop and the pick was thrown away."""
    s = _fly()
    _choose(s, "Pop groove")
    _choose(s, "Jazz swing")
    s["backing_context"]["style"] = "Pop groove"
    _take_installed_just_now(s)
    s["backing_groove_style"] = "Pop groove"
    assert not settings_change_is_remount_noise(s)


def test_a_genuine_pop_pick_right_after_play_is_kept():
    s = _fly()
    _take_installed_just_now(s)
    s["backing_groove_style"] = "Pop groove"
    assert not settings_change_is_remount_noise(s)


def test_without_an_independent_default_nothing_is_noise():
    s = _fly(active_catalog_pick_key="custom::abc",
             backing_context={"source": "custom_progression", "bound_pick_key": "custom::abc"})
    s["backing_groove_style"] = "Pop groove"
    commit_backing_canonical_blob_only(s, reason="test")
    _take_installed_just_now(s)
    s["backing_groove_style"] = "Jazz swing"
    assert _song_own_default_groove(s) == ""  # no catalog record, no play session yet
    assert not settings_change_is_remount_noise(s)


# --- the callbacks: only the Feel control's own change is judged ---------------------------------------------------


# Parsed once, at import: parsing the app takes seconds under load, and the remount window is 8 s from the install.
_TREE = ast.parse(APP.read_text(encoding="utf-8"))


def _callbacks(ss: dict, canonical: dict) -> dict:
    tree = _TREE
    names = {"_on_backing_filter_change", "_on_backing_feel_change"}
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]

    def _sync():
        canonical.update({k: ss[k] for k in ("backing_groove_style", "backing_track_bpm") if k in ss})

    scope = {
        "st": SimpleNamespace(session_state=ss),
        "transport_intent": transport_intent,
        "note_playback_settings_changed": note_playback_settings_changed,
        "_sync_canonical_backing_after_edit": _sync,
        "km": SimpleNamespace(is_voice_mode=lambda s: False, is_karaoke_session_active=lambda s: False),
    }
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<backing callbacks>", "exec"), scope)
    return scope


def _run(ss: dict, canonical: dict, name: str) -> None:
    cbs = _callbacks(ss, canonical)
    with patch("backing_track_state.canonical_backing_filters", side_effect=lambda *_a, **_k: dict(canonical)):
        cbs[name]()


def test_the_feel_redraw_after_a_pop_take_keeps_pop_in_the_control_and_the_saved_settings():
    s = _fly()
    _choose(s, "Pop groove")
    _take_installed_just_now(s)
    canonical = {"backing_groove_style": "Pop groove", "backing_track_bpm": 120}
    s["backing_groove_style"] = "Jazz swing"  # the redrawn control fires its own callback
    _run(s, canonical, "_on_backing_feel_change")
    assert s["backing_groove_style"] == "Pop groove"
    assert canonical["backing_groove_style"] == "Pop groove"  # what the next take is built with
    assert not s.get("_backing_rebuild_while_playing")


@pytest.mark.parametrize("window", ["inside", "outside"])
def test_a_tempo_change_never_changes_the_chosen_feel(window):
    """Pop is chosen and saved; the Feel control has been redrawn to Jazz swing; the musician moves the tempo.
    The tempo is kept and the groove stays Pop -- inside the remount window or long after it."""
    s = _fly(backing_track_bpm=132)
    _choose(s, "Pop groove")
    _take_installed_just_now(s)
    if window == "outside":
        s["_kc_settings_applied_at"] = time.time() - 60
    canonical = {"backing_groove_style": "Pop groove", "backing_track_bpm": 120}
    s["backing_groove_style"] = "Jazz swing"  # the redrawn control, which fired no callback of its own
    _run(s, canonical, "_on_backing_filter_change")  # the BPM slider's callback
    assert s["backing_groove_style"] == "Pop groove"
    assert canonical["backing_groove_style"] == "Pop groove"
    assert s["backing_track_bpm"] == 132 and canonical["backing_track_bpm"] == 132


def test_the_feel_control_has_its_own_callback():
    src = APP.read_text(encoding="utf-8")
    # One Feel widget per Backing owner (2026-12-05); its callback hands the value to the Feel's own callback.
    i = src.index("key=_feel_wkey,")
    assert "on_change=_on_backing_feel_widget_change" in src[i:i + 160]
    w = src.index("def _on_backing_feel_widget_change")
    assert 'st.session_state["backing_groove_style"] = st.session_state.get(_wkey)' in src[w:w + 300]
    assert "_on_backing_feel_change()" in src[w:w + 300]
    j = src.index("def _on_backing_feel_change")
    feel_cb = src[j:src.index("\ndef ", j + 10)]  # the whole callback (v2 added the field-scoped edit note to it)
    assert '_backing_feel_control_edit' in feel_cb and "_on_backing_filter_change()" in feel_cb
    k = src.index("def _on_backing_filter_change")
    body = src[k:k + 6000]
    assert "_kc_noise = _feel_click and settings_change_is_remount_noise(" in body
