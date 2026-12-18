"""BE2 batch 2 (user 2026-12-07): the recorded horn section for every song source, on by default, leaving room for the
musician's own instrument.

"When I am practicing tenor saxophone, accompanying horns should leave sufficient musical space for my playing. Do not
unnecessarily exclude instruments solely because their ranges overlap; use appropriate registers, volume, phrasing and
rests." Pure plans: nothing renders here.
"""
from __future__ import annotations

import pathlib

import pytest

import backing_catalog_horns as ch
from tests.test_catalog_horns_20261130 import CASES, _events

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("instrument,space", [
    ("Saxophone", ch.SPACE_HORN), ("Tenor Saxophone", ch.SPACE_HORN), ("Alto Saxophone", ch.SPACE_HORN),
    ("Trumpet", ch.SPACE_HORN), ("Trombone", ch.SPACE_HORN), ("Clarinet", ch.SPACE_HORN), ("Flute", ch.SPACE_HORN),
    ("Violin", ch.SPACE_MELODIC), ("Voice", ch.SPACE_MELODIC),
    ("Piano", ""), ("Guitar", ""), ("Bass", ""), ("Drums", ""), ("", ""), (None, ""),
])
def test_how_much_room_each_instrument_gets(instrument, space):
    assert ch.musician_space(instrument) == space


def test_the_room_is_part_of_the_take(monkeypatch):
    horns = ch.horns_for_take(True, "Jazz swing", "4/4", playable=True, space=ch.SPACE_HORN)
    assert horns == ("trumpet", "tenor", "space=horn")  # every horn still plays
    assert ch.split_space(horns) == (("trumpet", "tenor"), ch.SPACE_HORN)
    assert ch.horns_for_take(True, "Jazz swing", "4/4", playable=True) == ("trumpet", "tenor")
    assert ch.horns_for_take(False, "Jazz swing", "4/4", playable=True, space=ch.SPACE_HORN) == ()
    assert ch.with_space((), ch.SPACE_HORN) == ()
    monkeypatch.setattr(ch, "trombone_playable", lambda: True)
    plain = ch.take_tag(("trumpet", "tenor"))
    roomy = ch.take_tag(horns)
    # A tenor player's take is never a pianist's (the room marker is in its identity; the flute-vibrato marker, when
    # present, closes both tags, so the roomy tag need not start with the plain one).
    assert plain and roomy != plain and "+roomh" in roomy and "+roomh" not in plain


def test_a_horn_player_gets_more_rests_shorter_runs_and_a_lower_level():
    for style in ch.HORN_STYLES:
        pol = ch.policy(style)
        if pol is None:  # the Jewish grooves have no planner policy: the song arranger plays them (backing_song_arranger)
            continue
        roomy = ch.space_policy(pol, ch.SPACE_HORN)
        # 2026-12-12 rebalance (owner: not excessively suppressed, not another 5-10 dB): the style's own runs, a few
        # more rests, 0.5 LU lower, busy figures over the tune rarer (not gone).
        assert roomy.max_run == pol.max_run and pol.min_rest < roomy.min_rest <= pol.min_rest + 0.03 + 1e-9
        assert roomy.extra_lu == pytest.approx(pol.extra_lu - 0.5) and roomy.velocity < pol.velocity
        for tex in ("riff", "call", "hits", "staggered"):
            if tex in pol.palettes[ch.MELODY]:
                assert roomy.palettes[ch.MELODY][tex] < pol.palettes[ch.MELODY][tex]  # rarer over the tune
        assert roomy.palettes[ch.MELODY].get("solo_pad", 0) > 0 and roomy.palettes[ch.MELODY].get("response", 0) > 0
        # The room is a lighter hand, not more silence (2026-12-12): busy figures take a smaller share over the tune,
        # and a solo leaves a little more space.
        busy = lambda w: sum(v for t, v in w.items() if t in ("riff", "call", "hits", "staggered")) / sum(w.values())  # noqa: E731
        assert busy(roomy.palettes[ch.MELODY]) <= busy(pol.palettes[ch.MELODY]) + 1e-9, style
        rest = lambda w: w.get("rest", 0.0) / sum(w.values())  # noqa: E731
        assert rest(roomy.palettes[ch.SOLO]) >= rest(pol.palettes[ch.SOLO]) - 1e-9, style
        assert roomy.palettes[ch.CHORUS] == pol.palettes[ch.CHORUS]  # ensemble moments keep their writing
        assert ch.space_policy(pol, "") is pol


@pytest.mark.parametrize("style", list(CASES))
def test_with_a_horn_player_the_section_still_plays_but_leaves_room(style):
    secs, loops = CASES[style]
    cl, n = _events(secs, loops)
    phrases = ch.phrases_for(cl, n)
    plain = ch.plan_textures(phrases, style, seed=7)
    roomy = ch.plan_textures(phrases, style, seed=7, space=ch.SPACE_HORN)
    assert ch.longest_run(roomy) <= ch.policy(style).max_run or len(phrases) <= 2
    assert ch.rest_share(phrases, roomy) >= ch.rest_share(phrases, plain)
    assert ch.rest_share(phrases, roomy) >= ch.space_policy(ch.policy(style), ch.SPACE_HORN).min_rest - 1e-9 \
        or len(phrases) <= 2
    if len(phrases) > 2:
        assert any(t != "rest" for t in roomy), style  # never silenced just because the ranges overlap


def test_the_arrangement_carries_the_lower_level():
    secs, loops = CASES["Jazz swing"]
    cl, n = _events(secs, loops)
    plain = ch.build_arrangement(cl, n, style="Jazz swing", seed=7)
    roomy = ch.build_arrangement(cl, n, style="Jazz swing", seed=7, space=ch.SPACE_HORN)
    assert roomy.extra_lu < plain.extra_lu


def test_on_by_default_and_the_switch_still_turns_it_off():
    s: dict = {}
    assert ch.choice_on(s, "song-a")
    ch.set_choice(s, "song-a", False)
    assert not ch.choice_on(s, "song-a") and ch.choice_on(s, "song-b")


def test_style_jam_starts_with_its_horn_section(monkeypatch):
    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: True)
    assert ch.STYLE_JAM_HORN_DEFAULT == "On"
    assert ch.style_jam_ensemble(None, "Jazz Swing") == "Jazz quintet"
    assert ch.style_jam_ensemble("", "Blues") == "Jazz quintet"
    assert ch.style_jam_ensemble("Off", "Jazz Swing") == ""


def test_the_horns_switch_is_on_by_default(monkeypatch):
    from backing_sound_defaults import BASE_DEFAULTS, EXPERIMENTAL_SWITCHES, sound_switch

    monkeypatch.delenv("MUSIC_HORNS", raising=False)
    assert BASE_DEFAULTS["MUSIC_HORNS"] == "1" and "MUSIC_HORNS" not in EXPERIMENTAL_SWITCHES
    assert sound_switch("MUSIC_HORNS") == "1"
    monkeypatch.setenv("MUSIC_HORNS", "0")
    import backing_horns

    assert not backing_horns.enabled()


def test_every_song_source_gets_the_horn_section_and_the_musicians_room():
    i = APP.index("def _backing_catalog_horns_for_take(")
    fn = APP[i:i + 2200]
    assert 'if str(card_kind or "") not in ("song", "custom", "composition"):' in fn
    assert 'space=_ch.musician_space(st.session_state.get("instrument"))' in fn
    assert 'if _backing_card_kind in ("song", "custom", "composition")' in APP  # the switch is offered there too
