"""Who plays what, song by song and section by section (BE2 batch 2, user 2026-12-07). Pure plans."""
from __future__ import annotations

import pytest

import backing_instrumentation_plan as ip

ALL = set(ip.HORNS + ip.WOODWINDS + ip.GUITARS)
POP_FORM = ["Intro", "Verse 1", "Pre-Chorus", "Chorus", "Verse 2", "Chorus", "Bridge", "Solo", "Final Chorus", "Outro"]
JAZZ_FORM = ["Intro", "A1", "A2", "Bridge", "A3", "Solo", "Solo", "A4", "Outro"]


def test_the_same_song_always_gets_the_same_band():
    a = ip.plan_song(POP_FORM, style="Pop groove", song_id="song-1", available=ALL)
    b = ip.plan_song(POP_FORM, style="Pop groove", song_id="song-1", available=ALL)
    assert a == b and ip.plan_tag(a) == ip.plan_tag(b) and ip.plan_tag(a)


def test_songs_get_different_bands():
    bands = {ip.plan_song(JAZZ_FORM, style="Jazz swing", song_id=f"tune-{k}", available=ALL).band_winds
             for k in range(24)}
    assert len(bands) >= 4


@pytest.mark.parametrize("style", ["Jazz swing", "Funk groove", "Blues groove", "Bossa nova", "Ballad", "Pop groove",
                                   "Latin jazz"])
def test_never_everyone_at_once_and_instruments_come_and_go(style):
    for k in range(12):
        plan = ip.plan_song(POP_FORM, style=style, song_id=f"s{k}", available=ALL)
        pal = ip.PALETTES[plan.family]
        playing = [set(s.winds) for s in plan.sections]
        for s in plan.sections:
            assert len(s.winds) <= max(1, pal.section_max)
            if s.wind_part == ip.HARMONISED:
                assert not (set(s.winds) & set(ip.WOODWINDS))
        # Never the whole palette at once: a section plays a duo / trio at most, never every available wind.
        palette = {w for w in pal.horns + pal.colour if w in ALL}
        for p in playing:
            assert len(p) <= 3 and (len(palette) <= 3 or p != palette), (style, k)
        everyone = set(plan.band_winds)
        for inst in everyone:
            assert not all(inst in p for p in playing), (style, k, inst)  # nobody plays every section
        runs = 0
        for s in plan.sections:
            runs = runs + 1 if s.wind_part == ip.HARMONISED else 0
            assert runs <= 2


@pytest.mark.parametrize("instrument", ["", "Tenor Saxophone", "Piano"])
def test_the_solo_leaves_room(instrument):
    for k in range(20):
        plan = ip.plan_song(JAZZ_FORM, style="Jazz swing", song_id=f"t{k}", instrument=instrument, available=ALL)
        for s in plan.sections:
            if s.role == ip.SOLO:
                # 2026-12-12 rebalance (owner): backgrounds by at most two horns (pads, answers, a riff now and then),
                # never a line or a section over the soloist; the horn plan decides which phrases play.
                assert len(s.winds) <= 2 and s.wind_part in (ip.REST, ip.PAD, ip.RESPONSE, ip.RIFF)
                assert s.level_db <= -1.5


def test_a_tenor_player_gets_room_but_nothing_is_excluded():
    plain = [ip.plan_song(POP_FORM, style="Funk groove", song_id=f"f{k}", available=ALL) for k in range(20)]
    tenor = [ip.plan_song(POP_FORM, style="Funk groove", song_id=f"f{k}", instrument="Tenor Saxophone",
                          available=ALL) for k in range(20)]
    rests = lambda plans: sum(s.wind_part == ip.REST for p in plans for s in p.sections)  # noqa: E731
    assert rests(tenor) >= rests(plain)
    assert any(ip.TENOR in p.band_winds for p in tenor)  # the tenor can still be in the band
    for p in tenor:
        for s in p.sections:
            assert s.level_db <= 0.5 - 0.5 + 1e-9  # a touch lower than for a pianist (2026-12-12 rebalance: -0.5 dB)
            if s.role in (ip.VERSE, ip.PRE) and len(s.winds) == 1:
                assert s.wind_part in (ip.FILL, ip.PAD, ip.RESPONSE)  # one wind: answers in the gaps, no countermelody


def test_only_instruments_this_server_has():
    plan = ip.plan_song(POP_FORM, style="Jazz swing", song_id="x", available={ip.TRUMPET, ip.TENOR, ip.ARCHTOP})
    used = {w for s in plan.sections for w in s.winds} | {plan.band_guitar}
    assert used <= {ip.TRUMPET, ip.TENOR, ip.ARCHTOP, ""}
    none = ip.plan_song(POP_FORM, style="Jazz swing", song_id="x", available=())
    assert not any(s.winds for s in none.sections) and none.band_guitar == ""


def test_guitar_textures_follow_the_style_and_section():
    rock = ip.plan_song(POP_FORM, style="Rock groove", song_id="r", available=ALL)
    assert rock.band_guitar == ip.ELECTRIC  # 2026-12-12: Rock has an accent horn section in the choruses / ending only
    assert all(s.role in (ip.CHORUS, ip.OUTRO) or not s.winds or s.role == ip.SOLO for s in rock.sections)
    assert {s.guitar_texture for s in rock.sections if s.role == ip.CHORUS} == {ip.CHUG}
    bossa = ip.plan_song(JAZZ_FORM, style="Bossa nova", song_id="b", available=ALL)
    assert bossa.band_guitar == ip.NYLON
    pop = ip.plan_song(POP_FORM, style="Pop groove", song_id="p", available=ALL)
    tex = {s.role: s.guitar_texture for s in pop.sections}
    assert pop.band_guitar == ip.STEEL and tex[ip.VERSE] == ip.FINGERPICK and tex[ip.CHORUS] == ip.STRUM
    jazz = ip.plan_song(JAZZ_FORM, style="Jazz swing", song_id="j", available=ALL)
    assert jazz.band_guitar == ip.ARCHTOP and ip.COMP in {s.guitar_texture for s in jazz.sections}


def test_drums_and_bass_vary_by_section_with_fills_into_changes():
    plan = ip.plan_song(POP_FORM, style="Pop groove", song_id="p", available=ALL)
    by = {s.role: s for s in plan.sections}
    assert by[ip.CHORUS].drum_variation > by[ip.VERSE].drum_variation
    assert by[ip.CHORUS].bass_variation != by[ip.VERSE].bass_variation
    for a, b in zip(plan.sections, plan.sections[1:]):
        if a.role != b.role:
            assert a.fill_into_next


@pytest.mark.parametrize("style,genre,family", [
    ("Jazz swing", "", "jazz"), ("Bossa nova", "", "bossa"), ("Ballad", "Jazz", "ballad"), ("Ballad", "Pop", "pop"),
    ("Funk groove", "", "funk"), ("Blues groove", "", "blues"), ("Rock groove", "", "rock"), ("Pop groove", "", "pop"),
    ("Latin jazz", "", "latin"), ("Samba", "", "bossa"),
])
def test_groove_families(style, genre, family):
    assert ip.groove_family(style, genre) == family


# --- Plan version 2 (wiring into the song Horn section) -------------------------------------------------------------
AABA = ["A1", "A2", "B", "A3"]


def test_lettered_sections_of_a_horn_idiom_are_harmonised_sometimes():
    harmonised = 0
    for k in range(20):
        plan = ip.plan_song(AABA * 2, style="Jazz swing", song_id=f"std-{k}", available=ALL)
        harmonised += sum(s.wind_part == ip.HARMONISED for s in plan.sections)
        assert not plan.sections[0].wind_part == ip.HARMONISED  # the first A is never the section
    assert harmonised >= 10
    # Not in a Ballad / Bossa (no horn-section idiom). A wind player now keeps them (2026-12-12 rebalance, owner: "a
    # saxophone player should still be able to practice with a full horn section").
    for k in range(20):
        for inst, style in (("", "Bossa nova"), ("", "Ballad")):
            plan = ip.plan_song(AABA, style=style, song_id=f"std-{k}", instrument=inst, available=ALL)
            assert not any(s.wind_part == ip.HARMONISED for s in plan.sections if s.role == ip.NEUTRAL)


def test_a_trio_band_enters_as_a_duo():
    sizes = []
    for k in range(30):
        plan = ip.plan_song(POP_FORM, style="Funk groove", song_id=f"f{k}", available=ALL)
        harm = [len(s.winds) for s in plan.sections if s.wind_part in (ip.HARMONISED, ip.RIFF)]
        if len(set(plan.band_winds) & set(ip.PALETTES["funk"].horns)) >= 3 and harm:
            sizes.append(harm)
    assert sizes and any(h[0] == 2 for h in sizes) and any(3 in h for h in sizes)


def test_a_generic_wind_player_gets_a_wind_players_room():
    assert ip.musician_room("wind") == ip.musician_room("Tenor Saxophone")
    assert ip.musician_family("wind") == ""


def test_repeat_index_counts_each_roles_occurrences():
    plan = ip.plan_song(POP_FORM, style="Pop groove", song_id="p", available=ALL)
    got = [(s.role, s.repeat_index) for s in plan.sections]
    assert got[1] == (ip.VERSE, 0) and got[4] == (ip.VERSE, 1)
    assert got[3] == (ip.CHORUS, 0) and got[5] == (ip.CHORUS, 1) and got[8] == (ip.CHORUS, 2)


def test_a_wind_players_room_is_balanced_not_silence():
    """2026-12-12 rebalance (owner: at least 70-85 % of the normal activity): a tenor player keeps nearly all of the
    band's wind sections (room from a lighter hand, not from removed sections)."""
    assert ip.musician_room("Tenor Saxophone") == {"rest_bias": 0.04, "level_db": -0.5}
    for form, style in ((POP_FORM, "Funk groove"), (JAZZ_FORM, "Jazz swing")):
        plain = [ip.plan_song(form, style=style, song_id=f"b{k}", available=ALL) for k in range(30)]
        tenor = [ip.plan_song(form, style=style, song_id=f"b{k}", instrument="Tenor Saxophone", available=ALL)
                 for k in range(30)]
        playing = lambda plans: sum(bool(s.winds) for p in plans for s in p.sections)  # noqa: E731
        assert playing(tenor) >= 0.85 * playing(plain), (style, playing(tenor), playing(plain))
        assert playing(tenor) <= playing(plain)


def test_a_wind_player_keeps_the_harmonised_lettered_sections_and_hears_their_own_family():
    """2026-12-12 rebalance (owner): a wind player practises with the full section, and selecting a practice
    instrument never removes that instrument from the band."""
    form = ["A1", "A2", "B", "A3"]
    harm = {"": 0, "Tenor Saxophone": 0}
    sax_in_band = 0
    for k in range(20):
        for inst in harm:
            plan = ip.plan_song(form, style="Jazz swing", song_id=f"l{k}", instrument=inst, available=ALL)
            harm[inst] += sum(s.wind_part == ip.HARMONISED for s in plan.sections)
            if inst:
                sax_in_band += any(ip._FAMILY_OF.get(w) == "sax" for w in plan.band_winds)
    assert harm["Tenor Saxophone"] >= 0.85 * harm[""] > 0
    assert sax_in_band >= 10


def test_the_same_input_always_plans_the_same():
    a = ip.plan_song(POP_FORM, style="Pop groove", song_id="same", instrument="Tenor Saxophone", available=ALL)
    b = ip.plan_song(POP_FORM, style="Pop groove", song_id="same", instrument="Tenor Saxophone", available=ALL)
    assert a == b and ip.plan_tag(a) == ip.plan_tag(b)
