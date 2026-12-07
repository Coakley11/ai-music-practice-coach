"""Responsive Backing playback (user approved 2026-12-07).

QA 2026-12-06 measured Play -> first sound 12.1-12.6 s (first press) and 8.5 s (second) at 390 px: every Play waited
for a full server rerun to mount the page player, then the two-bar count-in. Now:
  * count-in Off / 1 bar / 2 bars (default 2), at the take's own tempo and meter;
  * after Stop the take of the current selection stays loaded (paused at 0:00, never autoplaying);
  * Play on that loaded take counts in and starts it in the browser, then tells the server, which keeps the
    sounding element (same props) or rejects a take that is no longer the selection's;
  * Stop cancels the count-in and the pending start; a player that leaves the page ends its count-in;
  * the count-in never holds another page's audio (Multitrack).
The browser timing itself is proven in the real app; these pin the rules and the wiring.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backing_count_in import (  # noqa: E402
    COUNT_IN_BARS,
    COUNT_IN_BARS_KEY,
    COUNT_IN_SETTING_KEY,
    backing_count_in_for_card,
    count_in_bars,
    count_in_label,
    count_in_spec,
    set_count_in_bars,
)
from backing_track_state import (  # noqa: E402
    PAGE_PLAYER_AUTOPLAY_KEY,
    PAGE_PLAYER_PATH_KEY,
    backing_take_id,
    fast_start_allowed,
    fast_start_verdict,
    page_player_autoplay,
    page_player_marker_html,
)

JS = (ROOT / "backing_transport_component" / "index.html").read_text(encoding="utf-8")
APP = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
CARD = (ROOT / "backing_card_transport.py").read_text(encoding="utf-8")


# ---- count-in choice -----------------------------------------------------------------------------------------------
def test_default_is_two_bars_and_an_earlier_off_stays_off():
    assert count_in_bars({}) == COUNT_IN_BARS == 2
    assert count_in_bars({COUNT_IN_SETTING_KEY: False}) == 0
    assert count_in_bars({COUNT_IN_SETTING_KEY: True}) == 2


@pytest.mark.parametrize("bars,label", [(0, "Off"), (1, "1 bar"), (2, "2 bars")])
def test_off_one_or_two_bars(bars, label):
    s: dict = {}
    set_count_in_bars(s, bars)
    assert count_in_bars(s) == bars and count_in_label(s) == label
    assert s[COUNT_IN_SETTING_KEY] is (bars > 0)  # older readers agree
    spec = backing_count_in_for_card({**s, "backing_track_bpm": 140, "backing_time_signature": "4/4"},
                                     karaoke=False, cycle_active=False)
    if bars == 0:
        assert spec is None
    else:
        assert spec["bars"] == bars and spec["bpm"] == 140 and spec["pulses"] == 4


@pytest.mark.parametrize("raw", [3, -1, "x", None])
def test_an_unknown_choice_reads_as_the_default(raw):
    assert count_in_bars({COUNT_IN_BARS_KEY: raw}) in (0, 1, 2)
    s: dict = {}
    set_count_in_bars(s, raw)
    assert s[COUNT_IN_BARS_KEY] in (0, 1, 2)


@pytest.mark.parametrize("meter,bpm", [("4/4", 140), ("3/4", 90), ("6/8", 60), ("12/8", 50)])
def test_one_bar_is_exactly_one_bar_of_the_take_grid(meter, bpm):
    from songs.meter import meter_timing

    s = count_in_spec(bpm=bpm, time_signature=meter, bars=1)
    assert s["bars"] * s["pulses"] * s["pulse_sec"] == pytest.approx(meter_timing(bpm, meter).bar_sec)


def test_the_jam_card_chip_reads_the_setting_with_its_default():
    src = (ROOT / "backing_jam_card.py").read_text(encoding="utf-8")
    assert "count_in_bars(session)" in src and "COUNT_IN_SETTING_KEY" not in src


# ---- take identity and the start rules -------------------------------------------------------------------------------
def test_a_take_is_named_like_its_spilled_wav():
    import hashlib

    sig = ("Tenor Madness", "Bb", "Jazz swing", 140, "4/4")
    assert backing_take_id(sig) == hashlib.sha1(repr(sig).encode("utf-8")).hexdigest()[:20]
    assert backing_take_id(None) == "" and backing_take_id(()) == ""
    key_state = (ROOT / "songs" / "key_state.py").read_text(encoding="utf-8")
    assert 'hashlib.sha1(repr(signature).encode("utf-8", errors="replace")).hexdigest()[:20]' in key_state


BASE = dict(take_matches_selection=True, needs_regen=False, wav_on_disk=True, transport="stopped",
            leadsheet_open=False, sheet_opens_on_play=False, karaoke_active=False, cycle_active=False)


def test_the_loaded_take_of_the_selection_may_start_in_the_browser():
    assert fast_start_allowed(**BASE)
    assert fast_start_allowed(**{**BASE, "transport": "ended"})
    # Browser run 2026-12-07: a Catalog song plays through the OPEN Lead Sheet -- its own loaded player starts too.
    assert fast_start_allowed(**{**BASE, "leadsheet_open": True})
    assert fast_start_allowed(**{**BASE, "leadsheet_open": True, "sheet_opens_on_play": True})


@pytest.mark.parametrize("change", [
    {"take_matches_selection": False}, {"needs_regen": True}, {"wav_on_disk": False}, {"transport": "playing"},
    {"transport": "paused"}, {"sheet_opens_on_play": True}, {"karaoke_active": True},
    {"cycle_active": True}, {"voice_surface": True},
])
def test_anything_else_keeps_the_server_start(change):
    assert not fast_start_allowed(**{**BASE, **change})


def test_the_server_accepts_only_the_take_it_last_made():
    sig = ("song", "C", 120)
    s = {"_last_backing_signature": sig}
    assert fast_start_verdict(s, "") == ""
    assert fast_start_verdict(s, backing_take_id(sig)) == "ok"
    assert fast_start_verdict(s, "someothertake") == "reject"
    assert fast_start_verdict({**s, "_backing_needs_regen": True}, backing_take_id(sig)) == "reject"
    assert fast_start_verdict({}, backing_take_id(sig)) == "reject"  # the song changed: no take any more


def test_a_browser_started_player_keeps_its_props():
    s = {"_backing_autoplay": False, "_backing_transport_user_stopped": True}
    assert page_player_autoplay(s, "/t/a.wav") is False                     # loaded while stopped
    s.update({"_backing_autoplay": True, "_backing_transport_user_stopped": False})  # the Play run
    assert page_player_autoplay(s, "/t/a.wav", client_started=True) is False  # same props: the element keeps playing
    assert s[PAGE_PLAYER_AUTOPLAY_KEY] is False and s[PAGE_PLAYER_PATH_KEY] == "/t/a.wav"
    # A different take is never "kept": it is judged and recorded afresh.
    page_player_autoplay(s, "/t/b.wav", client_started=True)
    assert s[PAGE_PLAYER_PATH_KEY] == "/t/b.wav"


def test_the_marker_names_the_take_and_its_count_in():
    html = page_player_marker_html(autoplay=False, take="abc123", fast=True,
                                   count_in={"bars": 1, "pulses": 4, "pulse_sec": 0.43})
    assert 'class="backing-page-player-intent" hidden data-autoplay="0"' in html
    assert 'data-take="abc123"' in html and 'data-fast="1"' in html
    assert 'data-ci="{&quot;bars&quot;:1,&quot;pulses&quot;:4,&quot;pulse_sec&quot;:0.43}"' in html
    slow = page_player_marker_html(autoplay=True, take="abc123", fast=False, count_in={"bars": 2})
    assert 'data-fast="0"' in slow and "data-ci" not in slow and 'data-autoplay="1"' in slow
    sheet = page_player_marker_html(autoplay=False, take="abc123", fast=True, surface="sheet")
    assert 'data-surface="sheet"' in sheet and "data-surface" not in html


def test_the_pending_play_carries_the_take_only_for_play():
    from backing_card_commands import pending_card_play_take
    from backing_card_transport import BACKING_CARD_TRANSPORT_KEY

    s = {BACKING_CARD_TRANSPORT_KEY: {"action": "play", "nonce": 3, "session": "x", "take": "abc"}}
    assert pending_card_play_take(s) == "abc"
    s = {BACKING_CARD_TRANSPORT_KEY: {"action": "play", "nonce": 4, "session": "x"}}
    assert pending_card_play_take(s) == ""
    s = {BACKING_CARD_TRANSPORT_KEY: {"action": "stop", "nonce": 5, "session": "x", "take": "abc"}}
    assert pending_card_play_take(s) == ""


# ---- server wiring --------------------------------------------------------------------------------------------------
def test_after_stop_the_selections_take_stays_loaded_only_when_it_is_current():
    i = APP.index("_stopped_take_loaded = bool(")
    block = APP[i:i + 700]
    for need in ("_StlPath(_stl_path).is_file()", "backing_signatures_equal(", "_current_backing_signature",
                 "not st.session_state.get(BACKING_NEEDS_REGEN)", "not _stl_kc_active(st.session_state)",
                 "not km.is_karaoke_session_active(st.session_state)"):
        assert need in block, need
    assert 'if st.session_state.get("_backing_transport_user_stopped") and not _surface_owns_audio:' in APP
    assert ")) or _stopped_take_loaded:" in APP


def test_the_play_run_judges_a_browser_start_once_and_stop_ends_it():
    i = APP.index("pending_card_play_take as _fs_take")
    block = APP[i:i + 1200]
    assert '_fs_prev.get("token") == _fs_token' in block  # judged once per command
    assert '{"take": _fs_req, "token": _fs_token, "verdict": _fs_v}' in block
    assert 'st.session_state.pop("_backing_fast_start", None)  # responsive playback' in APP
    assert "client_started=_client_started" in APP
    assert '_fs_now.get("verdict") == "ok"' in APP and '_fs_now.get("take") == _mount_take' in APP
    assert "fast_reject=fast_reject," in CARD and '_fast.get("verdict") == "reject"' in CARD


# ---- browser wiring -------------------------------------------------------------------------------------------------
def _between(text: str, a: str, b: str) -> str:
    i = text.index(a)
    return text[i:text.index(b, i + len(a))]


def test_play_uses_the_loaded_take_first_and_the_server_path_otherwise():
    play = _between(JS, "} else if (args.enabled) {", "render();")
    assert play.index("fastCandidate()") < play.index("armCountIn();")
    assert "startFast(fast);" in play and 'send("play");' in play


def test_the_browser_start_needs_the_servers_go_and_an_idle_app():
    cand = _between(JS, "function fastCandidate()", "function preloadFastTake()")
    assert ".backing-page-player-intent[data-fast=\"1\"]" in cand and "appBusy()" in cand
    assert "args.cycle_active" in cand and "!a.paused" in cand
    start = _between(JS, "function startFast(f)", "function abandonFast(")
    assert 'send("play", { take: f.take });' in start and "ci.startNow(f.el, spec, tellServer)" in start
    # The server hears of the Play when the take starts (its page re-render blocked the count-in's timers).
    assert start.index("const tellServer = function ()") < start.index("ci.startNow(f.el, spec, tellServer)")
    eng = _between(JS, "function backingCountInEngine()", "W.__backingCountIn = E;")
    assert "try { if (r.onStart) r.onStart(); } catch (e) {}" in eng and "E.run.onStart = onStart || null;" in eng


def test_stop_and_a_rejection_cancel_the_count_in_and_the_start():
    stop = _between(JS, 'if (btn.dataset.state !== "stopped") {', "} else if (args.enabled) {")
    assert "ci.cancel()" in stop and "fastRun = null;" in stop and "silenceBackingAudio();" in stop
    msg = _between(JS, 'event.data.type !== "streamlit:render"', "render();")
    assert "fastRun.token && args.fast_reject && args.fast_reject === fastRun.token) abandonFast(true);" in msg
    assert 'String(args.transport || "") === "stopped") abandonFast(false);' in msg
    rend = _between(JS, "function render() {", "const playing = audiblePlaying();")
    assert "if (st0 && st0.el && !alive(st0.el)) ci0.cancel();" in rend  # a player that left the page


def test_the_count_in_engine_v2_never_holds_another_pages_audio():
    eng = _between(JS, "function backingCountInEngine()", "W.__backingCountIn = E;")
    assert "v: 2" in eng and "E.startNow = function (a, spec, onStart)" in eng
    on_play = _between(eng, "E.onPlay = function (a) {", "var r = E.run;")
    assert "if (!backingPlayer(a)) return;" in on_play
    assert '.st-key-backing_page_player_slot' in eng and 'a.id === "live-audio"' in eng
    assert "Number(window.parent.__backingCountIn.v) >= 2" in JS


def test_the_card_says_what_it_is_doing():
    assert '"Preparing backing track…"' in JS and '"Loading backing track…"' in JS


def test_the_open_lead_sheet_names_its_take_and_keeps_its_frame_on_a_browser_start():
    assert "elif _leadsheet_open and not _karaoke_needs_surface:" in APP
    i = APP.index("elif _leadsheet_open and not _karaoke_needs_surface:")
    assert 'surface="sheet",' in APP[i:i + 2600] and "leadsheet_open=True," in APP[i:i + 2600]
    j = APP.index("_ls_client_started_alias")
    alias = APP[j - 1200:j + 1500]
    assert '_ls_alias = {"take": _ls_take, "drawn": str(st.session_state.get(_LS_RENDERED))}' in alias
    assert '_ls_take = str(_ls_alias.get("drawn") or _ls_take)' in alias
    assert "st.session_state.pop(_LS_FS_KEY, None)" in alias
    cand = _between(JS, "function fastCandidate()", "function preloadFastTake()")
    assert 'm.getAttribute("data-surface") === "sheet"' in cand and 'x.id === "live-audio"' in cand
