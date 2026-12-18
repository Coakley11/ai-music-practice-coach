"""The owner's horn rebalance (2026-12-12, after "I do not hear the horns" on hosted Batch 2A).

"Raise their levels substantially so that they are clearly audible ... Do not simply apply a uniform gain increase";
"Increase the frequency and variety of horn passages"; "Do not excessively suppress horns when the user selects tenor
saxophone ... at least 70-85 % of the normal horn arrangement activity ... Do not unnecessarily reduce their volume by
another 5-10 dB"; "Selecting a practice instrument should not automatically prevent the user from hearing that
instrument in the backing band"; "Pop and rock: selective accents and melodic hooks ... Do not force horns into songs
where they are stylistically inappropriate". Pure plans and level tables: no audio.
"""
from __future__ import annotations

import pytest

import backing_audio as ba
import backing_catalog_horn_lines as hl
import backing_catalog_horns as ch
import backing_instrumentation_plan as ip

ALL = ("trumpet", "tenor", "trombone", "alto", "soprano", "baritone", "clarinet", "flute")
SEEDS = range(1, 13)
WINDS = ("Tenor Saxophone", "Alto Saxophone", "Soprano Saxophone", "Trumpet", "Clarinet", "Flute")


def _events(secs, loops=1):
    cyc = []
    for name, n, chords in secs:
        chords = chords if isinstance(chords, (list, tuple)) else [chords]
        for i in range(n):
            cyc.append({"chord": chords[i % len(chords)], "section": name, "bar_in_section": i, "section_bars": n})
    return cyc * loops, len(cyc)


SONGS = {
    # An AABA head, then a solo chorus, then the out head (a standard's usual shape).
    "Jazz swing": [("A1", 8, ["Dm7", "G7"]), ("A2", 8, ["Dm7", "G7"]), ("B", 8, ["Cmaj7", "A7"]),
                   ("A3", 8, ["Dm7", "G7"]), ("Solo", 32, ["Dm7", "G7"]), ("Out Head", 32, ["Dm7", "G7"])],
    "Blues groove": [("Head", 12, ["F7", "Bb7"]), ("Solo", 24, ["F7", "C7"]), ("Out Head", 12, ["F7", "Bb7"])],
    "Funk groove": [("Intro", 4, "Ebm7"), ("Verse 1", 8, "Ebm7"), ("Chorus", 8, "Ab7"), ("Verse 2", 8, "Ebm7"),
                    ("Chorus", 8, "Ab7"), ("Solo", 8, "Ebm7"), ("Chorus", 8, "Ab7"), ("Outro", 4, "Ebm7")],
    "Bossa nova": [("A", 16, ["Cm7", "Fm7"]), ("B", 16, "Ebm7"), ("Solo", 16, "Cm7"), ("Outro", 4, "Cm7")],
    "Pop groove": [("Intro", 4, "C"), ("Verse 1", 8, ["C", "Am"]), ("Chorus", 8, ["F", "G"]), ("Verse 2", 8, "C"),
                   ("Chorus", 8, ["F", "G"]), ("Bridge", 8, "Dm"), ("Chorus", 8, ["F", "G"]), ("Outro", 4, "C")],
}


def _playing(style, seed, instrument=""):
    cl, n = _events(SONGS[style])
    arr = ch.build_arrangement(cl, n, style=style, seed=seed, trombone=style in ch.TROMBONE_STYLES,
                               space=ch.musician_space(instrument), player=ch.musician_player(instrument),
                               available=ALL)
    tex = [t for _b, t in arr.phrases]
    return sum(t != "rest" for t in tex), len(tex), arr


@pytest.mark.parametrize("style", ["Jazz swing", "Blues groove", "Funk groove"])
def test_the_horns_play_like_a_band_not_occasional_effects(style):
    played = total = 0
    for seed in SEEDS:
        p, t, _arr = _playing(style, seed)
        played, total = played + p, total + t
    assert played / total >= 0.40, (style, played, total)  # was ~0.25-0.35 on Batch 2A (79865cff)


@pytest.mark.parametrize("instrument", WINDS)
@pytest.mark.parametrize("style", ["Jazz swing", "Blues groove", "Funk groove", "Bossa nova"])
def test_a_wind_player_keeps_at_least_70_percent_of_the_horn_activity(style, instrument):
    piano = wind = 0
    for seed in SEEDS:
        piano += _playing(style, seed)[0]
        wind += _playing(style, seed, instrument)[0]
    assert piano > 0 and wind >= 0.70 * piano, (style, instrument, wind, piano)


def test_a_wind_players_room_is_a_touch_not_another_5_to_10_db():
    assert {s for s in ch.HORN_STYLES if ch.policy(s) is None} == {"Jewish ballad", "Klezmer groove", "Jewish groove"}
    for style in ch.HORN_STYLES:
        pol = ch.policy(style)
        if pol is None:  # the Jewish grooves have no planner policy: the song arranger plays them (backing_song_arranger)
            continue
        roomy = ch.space_policy(pol, ch.SPACE_HORN)
        assert pol.extra_lu - roomy.extra_lu <= 0.5 + 1e-9
        assert pol.velocity - roomy.velocity <= 0.01 + 1e-9
    assert ip.musician_room("Tenor Saxophone")["level_db"] >= -0.5


def test_the_practice_instrument_never_removes_its_own_family_from_the_band():
    with_sax = 0
    for k in range(30):
        plan = ip.plan_song(["A1", "A2", "B", "A3"], style="Jazz swing", song_id=f"fam{k}",
                            instrument="Alto Saxophone", available=ALL)
        with_sax += any(ip._FAMILY_OF.get(w) == "sax" for w in plan.band_winds)
    assert with_sax >= 15


def test_a_solo_is_staffed_for_backgrounds_but_never_gets_two_phrases_running():
    for seed in SEEDS:
        _p, _t, arr = _playing("Jazz swing", seed)
        groups = {b.index: b.role for b in arr.bars}
        tex = list(arr.phrases)
        solo_playing = [(b, t) for b, t in tex if t != "rest" and groups.get(int(b)) == "solo_pass"]
        for (b1, _t1), (b2, _t2) in zip(solo_playing, solo_playing[1:]):
            assert b2 - b1 > 4  # every other solo phrase left to the soloist at least


def test_song_horns_are_louder_than_a_jams_ordered_by_role_and_still_capped():
    for key, jam in ba.HORN_TARGET_LU.items():
        assert ba.HORN_TARGET_LU_SONG[key] >= jam + 3.0, key  # clearly audible: not a uniform +x dB, but each role up
    for where in ("head", "solo", "other"):
        t = {k: ba.HORN_TARGET_LU_SONG[(where, k)] for k in ("lead", "answer", "bed")}
        assert t["lead"] > t["answer"] > t["bed"]  # a lead line forward, answers next, beds behind
    assert ba.horn_phrase_target_lu("head", "riff", intensity="Heavy", extra_lu=9.0, song=True) == ba.HORN_CEILING_LU_SONG
    assert ba.horn_phrase_target_lu("head", "riff") <= ba.HORN_CEILING_LU  # the jam quintet is unchanged
    for wind in ("alto", "soprano", "baritone", "clarinet", "flute"):
        assert 0.7 <= ba.TWO_HORN_TRIM[wind] <= 1.0  # each wind balanced on its own, none boosted over the trumpet


def test_pop_and_rock_get_selective_accents_not_a_running_section():
    for style in ("Pop groove", "Rock groove"):
        pol = ch.policy(style)
        assert pol.min_rest >= 0.5 and pol.intro_figure == "rest"
        mel = pol.palettes[ch.MELODY]
        assert mel["rest"] / sum(mel.values()) >= 0.75  # the verses stay the band's
        assert pol.palettes[ch.CHORUS].get("hits", 0) > 0  # accents where the song opens up
    played = total = 0
    for seed in SEEDS:
        p, t, _arr = _playing("Pop groove", seed)
        played, total = played + p, total + t
    assert 0 < played / total <= 0.5


def test_latin_pop_and_rock_figures_are_straight_and_have_their_own_vocabulary():
    for style in ("Latin jazz", "Samba", "Pop groove", "Rock groove", "Funk groove"):
        assert style in hl.STRAIGHT_STYLES
    assert hl.LATIN_RIFFS and hl.LATIN_STABS and hl.POP_HOOKS and hl.POP_HITS


def test_six_eight_and_other_meters_still_get_no_horns():
    assert not ch.eligible("Pop groove", "6/8", playable=True)  # e.g. Gravity: horns are not forced in
    assert not ch.eligible("Jewish hora", "4/4", playable=True) and not ch.eligible("Reggae", "4/4", playable=True)
    assert ch.eligible("Jewish groove", "4/4", playable=True)  # 2026-12-12: Jewish songs get their winds (clarinet ...)


def test_the_rebalance_is_part_of_every_takes_identity():
    assert ch.CATALOG_HORNS_VERSION == 4 and ip.PLAN_VERSION == 3
    tag = ch.take_tag(("trumpet", "tenor", "space=horn", "player=sax"))
    assert "+cathorns4" in tag and "+roomh3" in tag
