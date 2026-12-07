"""A take installed for Play stays protected until its player mounts (cached-take fix, 2026-12-07).

Browser run 2026-12-07 (1500 px): Custom song (Bossa nova 120) -> Generator jam (Rock 112) -> Return to Custom Song
while the jam played -> Play: the card said Stop and nothing sounded, with no new render. The Custom take came from the
WAV cache; Play installed it, spilled it to disk and reran; on the mount run the one-shot request was already spent,
so the old guard (bytes only) no longer protected it, the return's deferred first-run work dropped it or switched its
autoplay off, and nothing ever made it again.
"""
from __future__ import annotations

import pathlib

import pytest

from backing_track_state import _apply_filters_to_session_keys, prepare_backing_transport_for_session
from backing_transport_intent import begin_playback, transport_generation
from songs.key_state import (
    BACKING_TAKE_AWAITING_MOUNT,
    arm_take_awaiting_mount,
    clear_take_awaiting_mount,
    generated_backing_audio_inflight,
    invalidate_backing_cache,
    take_awaiting_mount,
)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")


@pytest.fixture()
def installed(tmp_path):
    """The session as Play's run leaves it after installing a cached take (bytes spilled to disk)."""
    wav = tmp_path / "take.wav"
    wav.write_bytes(b"RIFF....WAVE")
    s: dict = {}
    begin_playback(s, reason="card_play", command="x:1")
    s.update({"_last_backing_wav_path": str(wav), "_last_backing_signature": ("custom", "Cm", 120),
              "_backing_play_request": True, "_backing_autoplay": True})
    arm_take_awaiting_mount(s)
    return s


def test_the_take_stays_protected_after_the_one_shot_request_is_spent(installed):
    s = installed
    prepare_backing_transport_for_session(s)                 # the mount run spends _backing_play_request
    assert "_backing_play_request" not in s
    assert take_awaiting_mount(s) and generated_backing_audio_inflight(s)   # still in flight: spilled audio counts
    invalidate_backing_cache(s)                              # e.g. a song-id reset on the mount run
    assert s.get("_last_backing_wav_path") and s.get("_last_backing_signature")
    _apply_filters_to_session_keys(s, {"backing_autoplay": False, "backing_transport_status": "stopped"})
    assert s.get("_backing_autoplay") is True                # a saved record cannot switch the Play off


def test_mounting_stop_or_a_new_play_ends_the_protection(installed):
    s = dict(installed)
    clear_take_awaiting_mount(s)                             # the player mounted
    s.pop("_backing_play_request", None)
    assert not take_awaiting_mount(s) and not generated_backing_audio_inflight(s)
    s = dict(installed)
    s["_backing_transport_user_stopped"] = True              # Stop
    assert not generated_backing_audio_inflight(s)
    s = dict(installed)
    s.pop("_backing_play_request", None)
    begin_playback(s, reason="card_play", command="x:2")     # a later Play is another playback session
    assert s[BACKING_TAKE_AWAITING_MOUNT] != transport_generation(s)
    assert not take_awaiting_mount(s)


def test_without_audio_nothing_is_in_flight(tmp_path):
    s: dict = {"_backing_play_request": True}
    assert not generated_backing_audio_inflight(s)
    s["_last_backing_wav_path"] = str(tmp_path / "missing.wav")
    assert not generated_backing_audio_inflight(s)


def test_play_clears_a_stop_left_by_a_source_switch():
    from backing_card_commands import apply_card_command

    s = {"_backing_transport_user_stopped": True}
    out = apply_card_command(s, "play", "card:7", has_chords=True, stop_backing=lambda _i: False)
    assert out.play and "_backing_transport_user_stopped" not in s


def test_the_marker_is_armed_at_install_and_spent_or_cleared_everywhere_the_request_is():
    i = APP.index('st.session_state["_backing_play_request"] = True\n                    from songs.key_state import arm_take_awaiting_mount')
    assert "_arm_mount(st.session_state)" in APP[i:i + 400]
    pops = APP.count('st.session_state.pop("_backing_play_request", None)')
    marker_pops = APP.count('st.session_state.pop("_backing_take_awaiting_mount", None)')
    assert marker_pops == pops - 1      # every spend / cancel except the presentation check, which keeps the Play
    switch = (ROOT / "backing_source_switch.py").read_text(encoding="utf-8")
    assert '"_backing_take_awaiting_mount",' in switch
    assert 'session_state.pop("_backing_take_awaiting_mount", None)' in (ROOT / "songs" / "music_source.py").read_text(encoding="utf-8")


def test_a_play_waiting_for_its_player_rebuilds_its_take_at_most_twice():
    i = APP.index("_mount_liveness = False")
    block = APP[i:i + 1800]
    assert "_awaiting_mount2(st.session_state)" in block and "not _backing_audio_ready" in block
    assert "if _n < 2:" in block
    assert "or _mount_liveness" in APP
    pres = APP[APP.index("from songs.key_state import take_awaiting_mount as _awaiting_mount"):][:900]
    assert "initialize_backing_presentation(st.session_state, _bpm_sync_id)" in pres
