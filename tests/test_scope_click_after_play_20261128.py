"""A scope click made moments after Play is the musician's, even while a redrawn Feel control still shows its
start-up default (user, 2026-11-28: "Explicit user selections must take priority over stale reruns and widget
restoration").

Key Cycling's remount guard (``settings_change_is_remount_noise``) decided for the WHOLE Backing filter callback from
the Feel control alone: within 8 s of a take being installed, a Feel control that showed the song's default over the
chosen groove made every control's change "noise". A Full Song / Selected sections click in that window was flushed
to the saved settings but never reached the temporary play-session settings or Key Cycling, so the next run put the
old selection back and nothing rebuilt the take.
"""

from __future__ import annotations

import ast
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backing_key_cycle import BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, start_key_cycle
from backing_play_session import (
    BACKING_PLAY_SESSION_KEY,
    capture_backing_play_session_overrides,
    sync_backing_play_session_on_backing_page,
)
from backing_transport_intent import (
    begin_playback,
    note_playback_settings_changed,
    pause_playback,
    transport_intent,
)

from songs.key_state import BACKING_NEEDS_REGEN

from tests.test_backing_settings_follow_song import _song_session

APP = Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py"
FLY = ["A1", "B1", "A2", "B2"]
SCOPE_KEYS = ("backing_track_scope", "backing_track_multi_sections", "backing_track_single_section")


def _callbacks(ss: dict, canonical: dict) -> dict:
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    names = {"_on_backing_filter_change", "_on_backing_scope_change", "_on_backing_feel_change"}
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]

    def _sync():
        canonical.update({k: ss[k] for k in ("backing_groove_style", "backing_track_bpm", *SCOPE_KEYS) if k in ss})

    scope = {
        "st": SimpleNamespace(session_state=ss),
        "transport_intent": transport_intent,
        "note_playback_settings_changed": note_playback_settings_changed,
        "_sync_canonical_backing_after_edit": _sync,
        "km": SimpleNamespace(is_voice_mode=lambda s: False, is_karaoke_session_active=lambda s: False),
    }
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<backing callbacks>", "exec"), scope)
    return scope


def _run(ss: dict, canonical: dict, which: str) -> None:
    """Run the callback Streamlit runs for that control (the scope controls' own one when the app has it)."""
    cbs = _callbacks(ss, canonical)
    fn = cbs.get("_on_backing_scope_change") if which == "scope" else None
    if which == "feel":
        fn = cbs.get("_on_backing_feel_change")  # the Feel control's own callback (2026-11-29)
    fn = fn or cbs["_on_backing_filter_change"]
    with (
        patch("backing_track_state.canonical_backing_filters", side_effect=lambda *_a, **_k: dict(canonical)),
        patch("backing_context.backing_page_transport_defaults", return_value=(120, "Pop groove", "4/4")),
        # this scenario's song default (the guard now reads the song's OWN default, never the musician's choice)
        patch("backing_key_cycle._song_own_default_groove", return_value="Pop groove"),
    ):
        fn()


def _fly_a1_playing() -> tuple[dict, dict]:
    """Fly Me to the Moon on Backing, A1 only, Key Cycling on, a take installed a moment ago."""
    s = _song_session(bpm=120)
    s["song"] = "Fly Me to the Moon"
    sync_backing_play_session_on_backing_page(s)
    s["backing_track_scope"] = "Selected sections"
    s["backing_track_multi_sections"] = ["A1"]
    s["backing_groove_style"] = "Blues groove"
    capture_backing_play_session_overrides(s)
    start_key_cycle(s, start_key="C", interval=2, direction="up")
    begin_playback(s)
    s["_kc_settings_applied_this_play"] = True
    s["_kc_settings_applied_at"] = time.time()
    s.pop("_kc_user_arrangement_edit", None)
    canonical = {"backing_groove_style": "Blues groove", "backing_track_bpm": 120,
                 "backing_track_scope": "Selected sections", "backing_track_multi_sections": ["A1"]}
    # The remount symptom: the redrawn Feel control reports the song's default over the chosen Blues.
    s["backing_groove_style"] = "Pop groove"
    return s, canonical


def _rebuilds_while_still_playing(s: dict) -> bool:
    """Key Cycling was told: it builds the new selection's take and keeps playing (the old take until it lands)."""
    return bool(s.get(BACKING_NEEDS_REGEN) and s.get(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY)
                and transport_intent(s) == "playing")


def _next_run(s: dict) -> None:
    sync_backing_play_session_on_backing_page(s)
    capture_backing_play_session_overrides(s)


def _scope_override(s: dict) -> str | None:
    return (s[BACKING_PLAY_SESSION_KEY].get("overrides") or {}).get("scope")


def test_fly_me_a1_to_full_song_right_after_play_applies():
    s, canonical = _fly_a1_playing()
    s["backing_track_scope"] = "Full song"
    _run(s, canonical, "scope")
    _next_run(s)
    assert s["backing_track_scope"] == "Full song"
    assert _scope_override(s) in (None, "Full song")
    assert not s.get("backing_track_multi_sections")
    assert canonical["backing_track_scope"] == "Full song"
    # Key Cycling is told: the take for the new scope is built (the A1 take keeps playing until then).
    assert _rebuilds_while_still_playing(s)
    # ...and the redrawn Feel control's default is still not taken for a choice.
    assert s["backing_groove_style"] == "Blues groove"


def test_a_section_click_right_after_play_applies():
    s, canonical = _fly_a1_playing()
    s["backing_track_multi_sections"] = ["A1", "B1"]
    _run(s, canonical, "scope")
    _next_run(s)
    assert s["backing_track_scope"] == "Selected sections"
    assert s["backing_track_multi_sections"] == ["A1", "B1"]
    assert (s[BACKING_PLAY_SESSION_KEY]["overrides"] or {}).get("multi_sections") == ["A1", "B1"]
    assert _rebuilds_while_still_playing(s)
    assert s["backing_groove_style"] == "Blues groove"


def test_rapid_full_song_sections_full_song_while_playing_ends_where_the_musician_left_it():
    s, canonical = _fly_a1_playing()
    for scope, multi in (("Full song", []), ("Selected sections", ["B1"]), ("Full song", [])):
        s["_kc_settings_applied_this_play"] = True  # each rebuilt take re-arms the guard
        s["_kc_settings_applied_at"] = time.time()
        s["backing_groove_style"] = "Pop groove"
        s["backing_track_scope"] = scope
        s["backing_track_multi_sections"] = multi
        _run(s, canonical, "scope")
        _next_run(s)
        assert s["backing_track_scope"] == scope
        assert list(s.get("backing_track_multi_sections") or []) == multi
    assert canonical["backing_track_scope"] == "Full song"
    assert s["backing_groove_style"] == "Blues groove"


def test_a_scope_click_while_paused_after_play_stays_paused_and_applies():
    s, canonical = _fly_a1_playing()
    pause_playback(s)
    s["_kc_settings_applied_this_play"] = True  # a leftover marker from the Play
    s["backing_track_scope"] = "Full song"
    _run(s, canonical, "scope")
    _next_run(s)
    assert transport_intent(s) == "paused"
    assert s["backing_track_scope"] == "Full song"
    assert _scope_override(s) in (None, "Full song")


def test_the_feel_controls_own_redraw_is_still_ignored():
    """The guard keeps doing its job for the control it was written for."""
    s, canonical = _fly_a1_playing()
    _run(s, canonical, "feel")
    assert s["backing_groove_style"] == "Blues groove"
    assert s["backing_track_scope"] == "Selected sections"
    assert canonical["backing_groove_style"] == "Blues groove"


def test_the_scope_controls_have_their_own_callback():
    app = APP.read_text(encoding="utf-8")
    i = app.index('key="backing_track_scope",\n            on_change=')
    # The Playback scope control's own callback (2026-11-28: it also tells a scope switch from a section edit)
    # runs the scope controls' callback, which marks the click as the musician's.
    assert app[i:i + 120].count("_on_backing_playback_scope_switch") == 1
    k = app.index("def _on_backing_playback_scope_switch")
    assert "_on_backing_scope_change()" in app[k:k + 400]
    j = app.index('key="backing_track_multi_sections",')
    assert "on_change=_on_backing_scope_change" in app[j:j + 200]


# --- the visible scope never describes a take that is not playing yet ---------------------------------------------


def _take(sections: tuple) -> tuple:
    return ("Fly Me to the Moon", "C", "Intermediate", "Blues groove", 120, "4/4", 2, sections, "", False, "", 16, 16, 0,
            "d", "+tag")


def test_while_the_new_scope_is_built_the_old_take_is_named_as_playing():
    from backing_track_state import scope_heard_while_preparing

    s = {"backing_track_scope": "Full song", "backing_track_multi_sections": [], "_last_backing_signature": _take(("A1",))}
    assert scope_heard_while_preparing(s, FLY, playing=True) == ("A1", "Full song")
    s.update(backing_track_scope="Selected sections", backing_track_multi_sections=["B1", "A1"],
             _last_backing_signature=_take(()))
    assert scope_heard_while_preparing(s, FLY, playing=True) == ("Full song", "A1 + B1")  # song order


def test_nothing_is_said_once_the_take_matches_or_when_not_playing():
    from backing_track_state import scope_heard_while_preparing

    s = {"backing_track_scope": "Selected sections", "backing_track_multi_sections": ["A1"],
         "_last_backing_signature": _take(("A1",))}
    assert scope_heard_while_preparing(s, FLY, playing=True) == ("", "")
    s["backing_track_scope"] = "Full song"
    assert scope_heard_while_preparing(s, FLY, playing=False) == ("", "")
    s.pop("_last_backing_signature")
    assert scope_heard_while_preparing(s, FLY, playing=True) == ("", "")


def test_key_cyclings_audible_take_counts_while_it_rebuilds():
    from backing_track_state import scope_heard_while_preparing

    s = {"backing_track_scope": "Full song", "_kc_audible_signature": _take(("A1",))}
    assert scope_heard_while_preparing(s, FLY, playing=True) == ("A1", "Full song")


def test_the_slot_read_is_the_signatures_sections_slot():
    from backing_track_state import SIGNATURE_SECTIONS_INDEX

    app = APP.read_text(encoding="utf-8")
    i = app.index("        return (\n            song,\n            _audio_signature_key,")
    body = app[i:i + 600]
    fields = [ln.strip().rstrip(",") for ln in body.splitlines()[1:2 + SIGNATURE_SECTIONS_INDEX]]
    assert fields[SIGNATURE_SECTIONS_INDEX] == "tuple(selected_section_names)"


def test_a_background_take_keeps_its_poller_on_every_run_until_it_lands():
    """Key Cycling off, A1 playing, Full song chosen (browser 2026-11-28): the full take built in the background but
    was never installed -- only the run that started the build drew the poller that asks for the installing run."""
    app = APP.read_text(encoding="utf-8")
    i = app.index("    if not (_play_needs_generate or _karaoke_auto_gen) and backing_wav_is_building(st.session_state):")
    assert app[i:i + 220].count("_render_backing_wav_building_poller(st)") == 1
    gen = app.index("    if _play_needs_generate or _karaoke_auto_gen:\n")
    assert gen < i < app.index("    if _play_clicked:\n        _karaoke_voice_play", gen)
    # the run that starts the build still draws it there
    assert "elif _wav_pending:" in app[gen:i] and "_render_backing_wav_building_poller(st)" in app[gen:i]
