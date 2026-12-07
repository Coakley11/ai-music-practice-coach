"""A Backing source switch ends the previous source's playback (user, 2026-12-05: Return to Custom Song after a
Rock D-major jam kept the jam's audio, its Lead Sheet and a "Stop" button on the Custom card).

Every transition kind is covered the same way (Catalog, Custom, Style Jam, Jam Session Generator): the playback
session belongs to the owner whose card started it; another owner on screen ends it as the card's Stop would.
"""
from __future__ import annotations

import pytest

import backing_source_switch as sw
from backing_transport_intent import PLAYING, STOPPED, transport_generation, transport_intent

JAM = "entry_jam:gen-rock-d-0001"
JAM2 = "entry_jam:gen-bossa-0002"
STYLE_JAM = "entry_jam:gen-style-blues-0003"
CUSTOM = "custom:custom::two-five-one"
CUSTOM_FLICKER = "custom:custom::two-five-one::rev-7"
CUSTOM2 = "custom:custom::misty-ballad"
CUSTOM_NO_SONG = "custom:custom"
CATALOG = "pk::Jazz\x1fBlue Bossa"
CATALOG2 = "pk::Jazz\x1fFly Me to the Moon"


@pytest.fixture
def owner(monkeypatch):
    box = {"now": JAM}
    monkeypatch.setattr(sw, "_owner", lambda _s: box["now"])
    monkeypatch.setattr(sw, "_karaoke_set_active", lambda _s: False)
    return box


def _playing_take(session: dict) -> None:
    """What a card Play on the jam leaves behind: a playing session, its take kept mounted, its Lead Sheet."""
    from backing_card_commands import apply_card_command

    apply_card_command(session, "play", "tok-1", has_chords=True, stop_backing=lambda _i: False)
    session["_backing_preserve_generated_wav"] = True
    session["_backing_autoplay"] = True
    session["_ls_rendered_take"] = "take-of-the-jam"
    session["_backing_rebuild_while_playing"] = True
    session["_kc_settings_applied_this_play"] = True
    session["_backing_feel_control_edit"] = True


@pytest.mark.parametrize(
    "first,second",
    [
        (JAM, CUSTOM),  # the user's route: Jam Session Generator -> Return to Custom Song
        (CUSTOM, JAM),
        (JAM, JAM2),  # a second Generate press is a new jam
        (STYLE_JAM, CATALOG),
        (CATALOG, STYLE_JAM),
        (CATALOG, CUSTOM),
        (CUSTOM, CATALOG),
        (CATALOG, CATALOG2),
        (CUSTOM, CUSTOM2),  # two saved Custom songs are two owners (they used to compare equal)
    ],
)
def test_a_different_source_ends_the_previous_sources_playback(owner, first, second):
    s: dict = {}
    owner["now"] = first
    assert not sw.end_previous_source_playback(s)  # the first draw only remembers whose controls are on screen
    _playing_take(s)
    assert transport_intent(s) == PLAYING and s[sw.TRANSPORT_OWNER_KEY] == first
    gen_playing = transport_generation(s)

    owner["now"] = second
    assert sw.end_previous_source_playback(s, where="test")

    assert transport_intent(s) == STOPPED  # the new card shows Play, not the previous source's Stop
    assert transport_generation(s) > gen_playing  # a take requested for the old session can no longer install
    for key in ("_backing_preserve_generated_wav", "_ls_rendered_take", "_backing_rebuild_while_playing",
                "_kc_settings_applied_this_play", "_backing_feel_control_edit", "_backing_play_request"):
        assert key not in s, key
    assert s["_backing_autoplay"] is False
    assert s["backing_transport_status"] == "stopped"
    assert sw.TRANSPORT_OWNER_KEY not in s
    assert s[sw.SWITCH_LOG_KEY][-1]["from"] == first and s[sw.SWITCH_LOG_KEY][-1]["to"] == second


def test_the_new_sources_first_play_starts_and_is_kept(owner):
    """After the switch the new card's FIRST Play plays, and the following runs do not stop it again."""
    s: dict = {}
    owner["now"] = JAM
    sw.end_previous_source_playback(s)
    _playing_take(s)
    owner["now"] = CUSTOM
    sw.end_previous_source_playback(s)

    from backing_card_commands import apply_card_command

    out = apply_card_command(s, "play", "tok-2", has_chords=True, stop_backing=lambda _i: False)
    assert out.play and transport_intent(s) == PLAYING
    assert s[sw.TRANSPORT_OWNER_KEY] == CUSTOM
    for _ in range(3):  # ordinary reruns of the Custom song
        assert not sw.end_previous_source_playback(s)
    assert transport_intent(s) == PLAYING


def test_the_same_custom_song_with_a_revision_string_flicker_keeps_playing(owner):
    s: dict = {}
    owner["now"] = CUSTOM
    sw.end_previous_source_playback(s)
    _playing_take(s)
    owner["now"] = CUSTOM_FLICKER
    assert not sw.end_previous_source_playback(s)
    assert transport_intent(s) == PLAYING
    assert s.get("_backing_preserve_generated_wav") is True


def test_a_custom_owner_without_a_song_id_is_the_same_visit(owner):
    s: dict = {}
    owner["now"] = CUSTOM
    sw.end_previous_source_playback(s)
    _playing_take(s)
    owner["now"] = CUSTOM_NO_SONG
    assert not sw.end_previous_source_playback(s)
    assert transport_intent(s) == PLAYING


def test_custom_owners_compare_by_their_song():
    assert sw.custom_song_id(CUSTOM) == "two-five-one"
    assert sw.custom_song_id(CUSTOM_FLICKER) == "two-five-one"
    assert sw.custom_song_id(CUSTOM_NO_SONG) == "" and sw.custom_song_id("custom:custom::custom") == ""
    assert sw.custom_song_id(JAM) == ""
    assert not sw.same_backing_owner(CUSTOM, CUSTOM2)
    assert sw.same_backing_owner(CUSTOM, CUSTOM_FLICKER) and sw.same_backing_owner(CUSTOM, CUSTOM_NO_SONG)


def test_ordinary_reruns_of_the_playing_source_change_nothing(owner):
    s: dict = {}
    owner["now"] = JAM
    sw.end_previous_source_playback(s)
    _playing_take(s)
    for _ in range(3):
        assert not sw.end_previous_source_playback(s)
    assert transport_intent(s) == PLAYING and s["_ls_rendered_take"] == "take-of-the-jam"


def test_a_karaoke_set_moves_between_entries_without_this_rule(owner, monkeypatch):
    s: dict = {}
    owner["now"] = CATALOG
    sw.end_previous_source_playback(s)
    _playing_take(s)
    monkeypatch.setattr(sw, "_karaoke_set_active", lambda _s: True)
    owner["now"] = CUSTOM
    assert not sw.end_previous_source_playback(s)
    assert transport_intent(s) == PLAYING


def test_an_unknown_owner_never_stops_anything(owner):
    s: dict = {}
    owner["now"] = JAM
    sw.end_previous_source_playback(s)
    _playing_take(s)
    owner["now"] = ""
    assert not sw.end_previous_source_playback(s)
    assert transport_intent(s) == PLAYING


def test_a_session_started_before_the_stamp_existed_uses_the_last_drawn_owner(owner):
    s: dict = {}
    owner["now"] = JAM
    sw.end_previous_source_playback(s)
    _playing_take(s)
    s.pop(sw.TRANSPORT_OWNER_KEY)  # e.g. Key Cycling's own resume, which does not go through the card
    owner["now"] = CUSTOM
    assert sw.end_previous_source_playback(s)
    assert transport_intent(s) == STOPPED


def test_a_stopped_previous_source_still_drops_its_mounted_take(owner):
    s: dict = {}
    owner["now"] = JAM
    sw.end_previous_source_playback(s)
    _playing_take(s)
    s["_backing_transport_intent"] = STOPPED  # stopped, but its take still held for an instant replay
    owner["now"] = CUSTOM
    assert sw.end_previous_source_playback(s)
    assert "_backing_preserve_generated_wav" not in s and "_ls_rendered_take" not in s


# --- the Feel control: one widget per owner ------------------------------------------------------------------------


def test_each_source_has_its_own_feel_widget(owner):
    s: dict = {}
    keys = {}
    for o in (JAM, JAM2, CUSTOM, CUSTOM2, CATALOG, CATALOG2, STYLE_JAM):
        owner["now"] = o
        keys[o] = sw.backing_feel_widget_key(s)
    assert len(set(keys.values())) == len(keys)
    assert all(k.startswith("backing_groove_style::") for k in keys.values())
    owner["now"] = CUSTOM_FLICKER
    assert sw.backing_feel_widget_key(s) == keys[CUSTOM]  # the same Custom song keeps its widget


def test_the_feel_widget_keys_are_guarded_like_the_tempo_sliders():
    from backing_widget_write_guard import is_guarded_key

    assert is_guarded_key("backing_groove_style::custom_custom")
    assert is_guarded_key("backing_groove_style")


# --- wiring ---------------------------------------------------------------------------------------------------------


def test_the_backing_page_ends_a_previous_sources_playback_before_the_card_command():
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[1]
    app = (root / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    i = app.index('end_previous_source_playback(st.session_state, where="playback_controls")')
    j = app.index("_card_action, _card_token = card_command_for_this_run(st.session_state)")
    assert i < j
    ps = (root / "backing_play_session.py").read_text(encoding="utf-8")
    k = ps.index("def sync_backing_play_session_on_backing_page")
    assert 'end_previous_source_playback(session, where="sync_play_session")' in ps[k:k + 1500]
    cc = (root / "backing_card_commands.py").read_text(encoding="utf-8")
    assert "stamp_transport_owner(session)" in cc
