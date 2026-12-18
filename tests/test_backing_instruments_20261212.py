"""Backing instruments, Part 1 (owner 2026-12-11 / 2026-12-12): Auto / Off / Always per instrument, per song.

The owner's rules, checked here:
* All instruments are available by default, and the arranger chooses. Off never plays. Always is seated where the
  groove can use it. The three states stay distinct: available, auto-selected ("playing"), requested.
* The choices belong to one song activation. They survive navigation and reload, and reset on a song change and on
  Reset to Default.
* With every instrument on Auto the take is byte-for-byte what it was (the same identity, the same audio).
* Multitrack creates the same band as the Backing page, with the Backing choices. Backing is the one place they are
  chosen.
"""
from __future__ import annotations

import pathlib
import re

import numpy as np
import pytest

import backing_catalog_horns as ch
import backing_instruments as bi
import backing_song_arranger as sa

ROOT = pathlib.Path(__file__).resolve().parents[1]
ALL = ("trumpet", "tenor", "trombone", "alto", "soprano", "baritone", "clarinet", "flute")


def _events(secs, loops=1):
    cyc = []
    for name, n, chords in secs:
        for i in range(n):
            cyc.append({"chord": chords[i % len(chords)], "section": name, "bar_in_section": i, "section_bars": n})
    return cyc * loops, len(cyc)


AABA = [("A1", 8, ["Dm7", "G7"]), ("A2", 8, ["Dm7", "G7"]), ("B", 8, ["Cmaj7", "A7"]), ("A3", 8, ["Dm7", "G7"])]


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


# --- The choices --------------------------------------------------------------------------------------------------


def test_everything_is_auto_by_default_and_the_default_has_no_identity():
    s: dict = {}
    assert bi.is_default(s) and bi.spec(s) == "" and bi.tag("") == ""
    assert all(bi.choice(s, i.id) == bi.AUTO for i in bi.INSTRUMENTS)
    assert bi.strings_on("", True) and bi.winds_available("", ALL) == frozenset(ALL) and bi.winds_required("", ALL) == ()


def test_off_and_always_are_kept_apart_and_canonical():
    s: dict = {}
    assert bi.set_choice(s, "alto", bi.OFF) and bi.set_choice(s, "trumpet", bi.ALWAYS)
    assert not bi.set_choice(s, "trumpet", bi.ALWAYS)  # no change
    assert not bi.set_choice(s, "nonsense", bi.OFF) and not bi.set_choice(s, "alto", "maybe")
    text = bi.spec(s)
    assert text == "off:alto|always:trumpet"
    assert bi.parse(text) == (frozenset({"alto"}), frozenset({"trumpet"}))
    assert bi.tag(text).startswith(f"+band{bi.TAG_VERSION}-") and bi.tag(text) == bi.tag("always:trumpet|off:alto")
    assert bi.canonical("always:alto|off:alto") == "off:alto"  # Off wins over a contradictory Always
    assert bi.set_choice(s, "alto", bi.AUTO) and bi.spec(s) == "always:trumpet"
    assert bi.restore_defaults(s) and bi.is_default(s) and not bi.restore_defaults(s)


def test_the_choices_follow_the_song_activation(monkeypatch):
    import active_song_transition as ast

    epoch = {"n": 7}
    monkeypatch.setattr(ast, "active_song_activation_epoch", lambda _s: epoch["n"])
    s: dict = {}
    bi.set_choice(s, "tenor", bi.OFF)
    assert not bi.follow_active_song(s) and bi.choice(s, "tenor") == bi.OFF  # a refresh / page visit keeps them
    epoch["n"] = 8  # another song became active
    assert bi.follow_active_song(s) and bi.is_default(s) and bi.choice(s, "tenor") == bi.AUTO


def test_strings_and_guitars_follow_their_rows():
    assert not bi.strings_on("off:strings", True) and bi.strings_on("always:strings", False)
    guitars = ("electric_guitar", "acoustic_steel", "acoustic_nylon", "archtop_guitar")
    # Off does not take a guitar out of the band's plan (owner 12-12: no stand-in); its part is left out when rendered.
    assert bi.guitars_available("off:acoustic_steel", guitars) == guitars
    assert not bi.plays("off:acoustic_steel", "acoustic_steel")
    # Always: the other guitars step aside so the groove's plan picks this one (where its palette has it).
    assert bi.guitars_available("always:acoustic_nylon", guitars) == ("acoustic_nylon",)
    assert bi.guitars_available("", guitars) == guitars
    assert not bi.plays("off:latin_percussion", "latin_percussion") and bi.plays("", "latin_percussion")


# --- The arranger -------------------------------------------------------------------------------------------------


def test_off_leaves_the_part_out_and_nothing_takes_its_place(monkeypatch):
    """Owner 2026-12-12: Off removes that instrument's part; no other wind is added for it, and the rest of the
    arrangement is exactly the Auto one (Wave's flute Off = no winds; Blue Monk's trumpet Off = its trombone alone)."""
    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: True)
    monkeypatch.setattr(ch, "available_winds", lambda: frozenset(ALL))
    assert bi.silenced("off:flute|always:tenor") == frozenset({"flute"})
    cl, n = _events(AABA)
    assert ch.render_setup(("trumpet", "tenor"), cl, n, style="Bossa nova", song_title="Wave", instruments="off:flute") is None
    _p, auto = ch.render_setup(("trumpet", "tenor"), cl, n, style="Blues groove", song_title="Blue Monk")
    assert {w for _b, ws in auto.winds for w in ws} == {"trumpet", "trombone"}
    _p, off = ch.render_setup(("trumpet", "tenor"), cl, n, style="Blues groove", song_title="Blue Monk",
                              instruments="off:trumpet")
    assert {w for _b, ws in off.winds for w in ws} == {"trombone"}  # no stand-in for the trumpet
    assert off.specs == auto.specs and off.silenced == ("trumpet",)  # the arrangement itself is the Auto one
    assert [tuple(w for w in ws if w != "trumpet") for _b, ws in auto.winds] == [ws for _b, ws in off.winds]
    # Flute Off and clarinet Always: the clarinet plays (asked for), the flute does not.
    _p, swap = ch.render_setup(("trumpet", "tenor"), cl, n, style="Bossa nova", song_title="Wave",
                               instruments="off:flute|always:clarinet")
    assert {w for _b, ws in swap.winds for w in ws} == {"clarinet"}


def test_always_seats_a_wind_even_where_the_song_has_none_and_keeps_at_most_four():
    # A Rock song has no winds unless asked; asked, the trumpet plays.
    assert sa.lineup("Rock groove", title="Hotel California", genre="Rock", available=ALL) == ()
    assert sa.lineup("Rock groove", title="Hotel California", genre="Rock", available=ALL,
                     required=("trumpet",)) == ("trumpet",)
    # Superstition's four-piece section plus two requested winds: the requested ones are seated, four parts in all.
    band = sa.lineup("Funk groove", title="Superstition", available=ALL, required=("flute", "clarinet"))
    assert len(band) == 4 and {"flute", "clarinet"} <= set(band)
    # Unavailable on this server: not seated.
    assert sa.lineup("Bossa nova", title="Wave", available=("flute",), required=("trumpet",)) == ("flute",)


def test_render_setup_applies_the_choices(monkeypatch):
    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: True)
    monkeypatch.setattr(ch, "available_winds", lambda: frozenset(ALL))
    cl, n = _events(AABA)
    _p, arr = ch.render_setup(("trumpet", "tenor"), cl, n, style="Bossa nova", song_title="Wave")
    assert {w for _b, ws in arr.winds for w in ws} == {"flute"}
    _p, arr = ch.render_setup(("trumpet", "tenor"), cl, n, style="Bossa nova", song_title="Wave",
                              instruments="off:flute|always:tenor")
    played = {w for _b, ws in arr.winds for w in ws}
    assert "flute" not in played and "tenor" in played


# --- The renderer: Auto is byte-identical; Off is honoured; what played is recorded ------------------------------


@pytest.fixture
def quiet_env(monkeypatch):
    monkeypatch.setenv("MUSIC_BACKING_LOUDNESS", "0")


def test_auto_renders_exactly_as_before(quiet_env):
    import backing_audio as ba

    chords, _n = _events([("A", 4, ["Dm7", "G7"])])
    a, _ = ba.synthesize_chords_to_numpy(chords, bpm=140, style="Bossa nova", song_title="Wave", strings=True)
    b, _ = ba.synthesize_chords_to_numpy(chords, bpm=140, style="Bossa nova", song_title="Wave", strings=True,
                                         instruments="")
    assert np.array_equal(a, b)


def test_off_winds_are_not_in_the_take_and_the_playing_marks_say_so(quiet_env, monkeypatch):
    import backing_audio as ba

    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: True)
    chords, _n = _events(AABA)
    ba.synthesize_chords_to_numpy(chords, bpm=140, style="Bossa nova", song_title="Wave", horns=("trumpet", "tenor"))
    auto = bi.playing("Wave", "Bossa nova", "")
    if not ch.available_winds() or "flute" not in ch.available_winds():
        pytest.skip("the flute's recorded pack is not on this machine")
    assert auto is not None and "flute" in auto
    ba.synthesize_chords_to_numpy(chords, bpm=140, style="Bossa nova", song_title="Wave", horns=("trumpet", "tenor"),
                                  instruments="off:flute")
    off = bi.playing("Wave", "Bossa nova", "off:flute")
    assert off is not None and "flute" not in off and not (off & set(bi.WINDS))  # no stand-in wind either
    assert bi.playing("Wave", "Bossa nova", "") == auto  # each choice keeps its own record


def test_off_trumpet_leaves_the_trombone_playing_exactly_its_auto_part(quiet_env, monkeypatch):
    """The renderer: the notes each remaining wind plays are the Auto notes, note for note."""
    import backing_audio as ba
    import backing_horns as bh

    if not {"trumpet", "trombone"} <= set(ch.available_winds()):
        pytest.skip("the trumpet / trombone recorded packs are not on this machine")
    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: True)
    heard: dict[str, dict[str, list]] = {}
    real = bh.render_line

    def spy(notes, sr, *a, **k):
        heard.setdefault(cur[0], {})[k.get("instrument") or "?"] = [(x.start_sec, x.midi) for x in (notes or [])]
        return real(notes, sr, *a, **k)

    monkeypatch.setattr(bh, "render_line", spy)
    chords, _n = _events(AABA)
    cur = ["auto"]
    ba.synthesize_chords_to_numpy(chords, bpm=140, style="Blues groove", song_title="Blue Monk", horns=("trumpet", "tenor"))
    cur[0] = "off"
    ba.synthesize_chords_to_numpy(chords, bpm=140, style="Blues groove", song_title="Blue Monk", horns=("trumpet", "tenor"),
                                  instruments="off:trumpet")
    assert set(heard["auto"]) >= {"trumpet", "trombone"}
    assert "trumpet" not in heard["off"] and set(heard["off"]) <= set(heard["auto"])
    assert heard["off"]["trombone"] == heard["auto"]["trombone"]


# --- The app: identity, Key Cycling, persistence, Multitrack (source checks: the app module is not imported) ------


APP = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
APP_S = _squash(APP)


def test_the_take_identity_carries_the_choice_and_key_cycling_keeps_its_own():
    assert _squash("+_instruments_tag(instruments))") in APP_S
    assert _squash('"instruments": _backing_instruments_spec(),') in APP_S  # the cycle's snapshot
    assert APP_S.count(_squash('str(snap.get("instruments") or "")')) >= 3  # its match, prefetch tag and render
    assert _squash("instruments=_backing_instruments_spec(),") in APP_S  # the Backing page's render


def test_the_block_replaces_the_strings_and_horn_section_switches():
    assert "_render_backing_instruments_block(song_title=" in APP
    assert 'key=BACKING_STRINGS_WIDGET_KEY,' not in APP  # the old app-wide Strings switch is gone
    assert "_render_backing_horn_section_toggle(sync_id=" not in APP
    assert _squash("return _bi.strings_on(_backing_instruments_spec(), BACKING_STRINGS_DEFAULT)") in APP_S


def test_multitrack_makes_the_backing_with_the_backing_band():
    assert _squash('"instruments": _backing_instruments_spec(),') in APP_S
    assert _squash("band=_mt_band,") in APP_S and _squash("**(band or {}),") in APP_S
    assert _squash('"strings": _backing_strings_on(),') in APP_S
    # Recreating keeps the backing each recorded layer was made over (MT-2), untouched by this change.
    mmc = (ROOT / "media_multitrack_catalog.py").read_text(encoding="utf-8")
    assert "retain_current_before_replacing(session_state)" in mmc


def test_the_choices_are_saved_with_music_and_cleared_by_reset_to_default():
    from music_persistent_state import _PERSIST_KEYS

    assert bi.STATE_KEY in _PERSIST_KEYS
    mps = (ROOT / "music_persistent_state.py").read_text(encoding="utf-8")
    body = mps[mps.index("def apply_music_session_defaults"):]
    body = body[:body.index("\ndef ")]
    assert f'"{bi.STATE_KEY}"' in body


# --- Guitars (owner 2026-12-12): one acoustic-style seat; the electric beside it; no silent ignoring ---------------


def test_a_second_acoustic_style_guitar_on_always_takes_the_seat_and_says_so():
    s = {}
    assert bi.set_choice(s, "acoustic_nylon", bi.ALWAYS)
    assert bi.displaced_by_last_change(s) == ""
    assert bi.set_choice(s, "archtop_guitar", bi.ALWAYS)
    assert bi.choice(s, "archtop_guitar") == bi.ALWAYS and bi.choice(s, "acoustic_nylon") == bi.AUTO
    note = bi.displaced_by_last_change(s)
    assert "Jazz guitar" in note and "Nylon" in note and "Auto" in note
    assert bi.displaced_by_last_change(s) == ""  # shown once
    # The electric guitar is not part of the acoustic seat: it stays on Always beside one.
    assert bi.set_choice(s, "electric_guitar", bi.ALWAYS)
    assert bi.choice(s, "archtop_guitar") == bi.ALWAYS and bi.displaced_by_last_change(s) == ""


def test_an_always_guitar_the_groove_cannot_use_is_named_not_ignored():
    assert bi.guitar_notes("", "Bossa nova") == []
    assert bi.guitar_notes("always:acoustic_nylon", "Bossa nova") == []  # Bossa's own guitar
    msgs = bi.guitar_notes("always:acoustic_nylon|always:electric_guitar", "Rock groove")
    assert len(msgs) == 1 and "Nylon" in msgs[0] and "Rock groove" in msgs[0]
    msgs = bi.guitar_notes("always:electric_guitar", "Bossa nova")
    assert len(msgs) == 1 and "Electric" in msgs[0] and "Rock groove only" in msgs[0]


def test_the_acoustic_beside_the_electric_plays_a_complementary_part():
    import backing_acoustic_guitar as ag

    assert ag.beside_electric("chug", "chug") == "strum"  # open strummed chords under palm mutes
    assert ag.beside_electric("chug", "riff") == "strum"
    assert ag.beside_electric("strum", "strum") == "fingerpick"  # never two strummed guitars
    assert ag.beside_electric("clean_arpeggio", "arena") == "fingerpick"
    assert ag.beside_electric("rest", "chug") == "rest"


def test_an_off_electric_keeps_its_seat_so_no_other_guitar_replaces_it():
    src = _squash((ROOT / "backing_audio.py").read_text(encoding="utf-8"))
    assert _squash('_electric_seat = bool(style == "Rock groove"') in src
    assert _squash('if _electric_seat and _bi.plays(instruments, "electric_guitar")') in src
    assert _squash('(("electric_guitar",) if _electric_seat else ())') in src
    assert _squash("_ag_tex = _ag.beside_electric(") in src
