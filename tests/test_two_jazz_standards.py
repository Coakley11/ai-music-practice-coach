"""Tenor Madness and On the Sunny Side of the Street: the charts, bar by bar.

Both are taken from Learn Jazz Standards bar-lined chord charts, with each
chord symbol mapped to a bar and beat from the engraving's own rhythm-slash
positions. Tenor Madness was additionally decoded in its Bb-instrument edition
and transposed back; the two editions agree on all twelve bars.

These tests assert the SOURCE, not a preference. Where the source is silent -
an intro, an ending, an original tempo for Sunny Side - the tests assert that
the catalog stays silent too.
"""

from __future__ import annotations

import pytest

from backing_audio import chord_notes
from chart_level_arrangement import keeps_full_form, resolve_level_chart
from song_catalog.catalog import curated_song_records

LEVELS = ("Beginner", "Intermediate", "Advanced")

TENOR = ("Tenor Madness", "Sonny Rollins")
SUNNY = ("On the Sunny Side of the Street", "Jazz Standard")


def _find(title, artist):
    for rec in curated_song_records():
        if rec.get("title") == title and rec.get("artist") == artist:
            return rec
    pytest.fail("%s - %s is not in the catalog" % (title, artist))


@pytest.fixture(scope="module")
def tenor():
    return _find(*TENOR)


@pytest.fixture(scope="module")
def sunny():
    return _find(*SUNNY)


def _parts(cell):
    """The chord symbols inside one bar cell, in order."""
    return [p.split(":")[0].strip().rstrip("p!") for p in str(cell).split("|")]


def _all_symbols(sections):
    out = []
    for cells in sections.values():
        for cell in cells:
            for sym in _parts(cell):
                if sym and sym not in out:
                    out.append(sym)
    return out


def _versions(rec):
    v = rec.get("chart_versions") or {}
    missing = [lvl for lvl in LEVELS if lvl not in v]
    assert not missing, "levels missing: %s" % missing
    return v


def _has(symbol, interval, root_pc):
    return interval in {(n - root_pc) % 12 for n in chord_notes(symbol)}


# --------------------------------------------------------------------------
# Tenor Madness
# --------------------------------------------------------------------------

class TestTenorMadnessIsRealAndNotThePlaceholder:
    def test_it_is_in_the_catalog(self, tenor):
        assert tenor.get("genre") == "Jazz"

    def test_it_is_not_the_generic_bulk_template(self, tenor):
        """bulk_songs carried a 16-bar "bird blues" in F shared with ~20 tunes."""
        from song_catalog.bulk_songs import _JAZZ_BIRDBLUES

        generic = {tuple(v) for v in _JAZZ_BIRDBLUES.values()}
        for level in LEVELS:
            for name, cells in _versions(tenor)[level].items():
                assert tuple(cells) not in generic, (
                    "%s / %s is still the generic template" % (level, name)
                )

    def test_the_concert_key_is_b_flat(self, tenor):
        assert tenor.get("key") == "Bb"
        assert (tenor.get("extensions") or {}).get("harmonic_analysis", {}).get(
            "concert_key"
        ) == "Bb"


class TestTenorMadnessIsTwelveBars:
    @pytest.mark.parametrize("level", LEVELS)
    def test_every_section_is_twelve_bars(self, tenor, level):
        for name, cells in _versions(tenor)[level].items():
            assert len(cells) == 12, "%s / %s is %d bars" % (level, name, len(cells))

    def test_the_sections_are_a_head_and_one_solo_chorus(self, tenor):
        assert tenor.get("section_order") == ["Head", "Solo"]

    def test_there_is_no_intro_and_no_ending(self, tenor):
        """The source has none, so the catalog invents none."""
        names = {n.lower() for n in (tenor.get("section_order") or [])}
        for forbidden in ("intro", "introduction", "outro", "ending", "coda", "tag"):
            assert not any(forbidden in n for n in names), (
                "invented an %s - no source supports one" % forbidden
            )

    @pytest.mark.parametrize("level", LEVELS)
    def test_the_whole_form_survives_at_every_level(self, tenor, level):
        _version, sections = resolve_level_chart(tenor, level)
        assert set(sections) == {"Head", "Solo"}, (
            "%s lost a section: %s" % (level, sorted(sections))
        )
        assert sum(len(c) for c in sections.values()) == 24

    def test_both_lower_levels_declare_full_form(self, tenor):
        assert keeps_full_form(tenor, "Beginner")
        assert keeps_full_form(tenor, "Intermediate")


class TestTenorMadnessHarmony:
    """Bar by bar, against the chart. Index 0 is bar 1."""

    def test_the_quick_change_and_the_tonic_bars(self, tenor):
        head = _versions(tenor)["Intermediate"]["Head"]
        assert head[0] == "Bb7"
        assert head[1] == "Eb7", "bar 2 is the quick change to IV"
        assert head[2] == "Bb7" and head[3] == "Bb7"

    def test_the_fourth_degree_and_the_passing_diminished(self, tenor):
        head = _versions(tenor)["Intermediate"]["Head"]
        assert head[4] == "Eb7", "bar 5 is IV"
        assert head[5] == "Edim7", "bar 6 is the #IV diminished passing chord"
        assert head[6] == "Bb7", "bar 7 returns to I"

    def test_the_secondary_dominant_in_bar_eight(self, tenor):
        head = _versions(tenor)["Intermediate"]["Head"]
        assert head[7] == "G7", "bar 8 is VI7, the dominant into the ii"
        assert _has("G7", 4, 7), "VI7 must keep its major third"

    def test_the_two_five_in_bars_nine_and_ten(self, tenor):
        head = _versions(tenor)["Intermediate"]["Head"]
        assert head[8] == "Cm7", "bar 9 is the ii"
        assert head[9] == "F7", "bar 10 is the V"

    def test_the_turnaround_is_in_half_bars(self, tenor):
        head = _versions(tenor)["Intermediate"]["Head"]
        assert _parts(head[10]) == ["Bb7", "G7"], "bar 11 is I then VI7, two beats each"
        assert _parts(head[11]) == ["Cm7", "F7"], "bar 12 is ii then V, two beats each"

    @pytest.mark.parametrize("level", LEVELS)
    def test_the_half_bar_turnaround_survives_every_level(self, tenor, level):
        """It is the only doubling of the harmonic rhythm; it must not flatten."""
        head = _versions(tenor)[level]["Head"]
        assert len(_parts(head[10])) == 2, "%s flattened bar 11" % level
        assert len(_parts(head[11])) == 2, "%s flattened bar 12" % level

    @pytest.mark.parametrize("level", LEVELS)
    def test_the_blues_keeps_its_dominant_sevenths(self, tenor, level):
        """A blues without flat sevenths is not a blues - including at Beginner."""
        head = _versions(tenor)[level]["Head"]
        for idx, root_pc, label in ((0, 10, "I"), (1, 3, "IV"), (4, 3, "IV")):
            sym = _parts(head[idx])[0]
            assert _has(sym, 10, root_pc), (
                "%s bar %d (%s): %r has no flat seventh" % (level, idx + 1, label, sym)
            )

    def test_the_levels_share_one_bar_grid(self, tenor):
        v = _versions(tenor)
        shapes = {
            level: [len(_parts(c)) for c in v[level]["Head"]] for level in LEVELS
        }
        assert shapes["Beginner"] == shapes["Intermediate"] == shapes["Advanced"], (
            "levels disagree on the bar grid: %s" % shapes
        )

    def test_no_level_changes_a_chord_root(self, tenor):
        v = _versions(tenor)
        roots = {}
        for level in LEVELS:
            seq = []
            for cell in v[level]["Head"]:
                for sym in _parts(cell):
                    seq.append(sym[:2] if len(sym) > 1 and sym[1] in "#b" else sym[:1])
            roots[level] = seq
        assert roots["Beginner"] == roots["Intermediate"] == roots["Advanced"]


class TestTenorMadnessTempoIsHonest:
    def test_the_default_is_labelled_a_practice_tempo(self, tenor):
        ext = tenor.get("extensions") or {}
        assert ext.get("chart_confidence", {}).get("tempo") == "practice-default"

    def test_the_default_is_not_presented_as_the_recording(self, tenor):
        """The 1956 take runs near 176; the default is deliberately slower."""
        ext = tenor.get("extensions") or {}
        assert ext.get("default_bpm") == 140
        recorded = ext.get("harmonic_analysis", {}).get("recording_tempo_bpm", "")
        assert "176" in recorded and "NOT the default" in recorded

    def test_the_meter_and_groove(self, tenor):
        ext = tenor.get("extensions") or {}
        assert ext.get("time_signature") == "4/4"
        assert ext.get("default_groove") == "Jazz swing"


# --------------------------------------------------------------------------
# On the Sunny Side of the Street
# --------------------------------------------------------------------------

class TestSunnySideBasics:
    def test_it_is_in_the_catalog_in_c(self, sunny):
        assert sunny.get("key") == "C", "the C-instruments edition is written in C"
        assert sunny.get("genre") == "Jazz"

    def test_the_form_is_thirty_two_bars_aaba(self, sunny):
        for level in LEVELS:
            v = _versions(sunny)[level]
            form = ["A1", "A2", "Bridge", "A3"]
            assert all(len(v[s]) == 8 for s in form), (
                "%s: sections are %s" % (level, {s: len(v[s]) for s in form})
            )
            assert sum(len(v[s]) for s in form) == 32
            assert len(v["Solo"]) == 32, "the solo chorus is one full 32-bar pass"

    def test_there_is_no_intro_and_no_ending(self, sunny):
        names = {n.lower() for n in (sunny.get("section_order") or [])}
        for forbidden in ("intro", "introduction", "outro", "ending", "coda", "tag"):
            assert not any(forbidden in n for n in names), (
                "invented an %s - the source has none" % forbidden
            )

    @pytest.mark.parametrize("level", LEVELS)
    def test_the_whole_form_survives_at_every_level(self, sunny, level):
        _version, sections = resolve_level_chart(sunny, level)
        assert set(sections) == {"A1", "A2", "Bridge", "A3", "Solo"}, (
            "%s lost a section: %s" % (level, sorted(sections))
        )

    def test_no_original_tempo_is_claimed(self, sunny):
        ext = sunny.get("extensions") or {}
        assert ext.get("chart_confidence", {}).get("tempo") == "practice-default"
        assert ext.get("default_bpm") == 132
        claim = ext.get("harmonic_analysis", {}).get("recording_tempo_bpm", "")
        assert "not claimed" in claim, (
            "the tune is from 1930 with many recordings and no single original "
            "was specified, so no recording tempo may be asserted"
        )


class TestSunnySideHarmony:
    def test_the_three_a_sections_share_their_front_four_bars(self, sunny):
        v = _versions(sunny)["Intermediate"]
        assert v["A1"][:4] == v["A2"][:4] == v["A3"][:4]
        assert v["A1"][0] == "Cmaj7"

    def test_the_secondary_dominant_in_bar_two(self, sunny):
        v = _versions(sunny)["Intermediate"]
        assert _parts(v["A1"][1]) == ["Bm7", "E7"], "bar 2 is a half-bar ii-V of vi"

    def test_the_fourth_bar_walks_through_a_passing_diminished(self, sunny):
        v = _versions(sunny)["Intermediate"]
        assert _parts(v["A1"][3]) == ["G7", "G#dim7"], (
            "bar 4 is G7 then the passing G#dim7 on beats 3-4"
        )
        assert v["A1"][4] == "Am7", "bar 5 completes the G - G# - A bass walk"

    def test_bar_eight_compresses_a_turnaround_into_single_beats(self, sunny):
        v = _versions(sunny)["Intermediate"]
        assert _parts(v["A1"][7]) == ["Em7", "A7", "Dm7", "G7"], (
            "bar 8 is iii-VI7-ii-V, one beat each"
        )

    def test_all_three_a_sections_agree_through_their_first_seven_bars(self, sunny):
        """One engraving prints a two-bar D7 at bars 13-14; it was outvoted.

        An independently engraved concert chart gives ``Am7 | D7`` there, as do
        its own A1 and A3, and a published analysis of Sonny Stitt's solo
        describes "the D7 ... and the Am7 before it" as the ii-V of the V. Two
        independent supports against one chart, so A2 matches its neighbours.
        """
        v = _versions(sunny)["Intermediate"]
        assert v["A1"][:7] == v["A2"][:7] == v["A3"][:7], (
            "the A sections should only part company in their eighth bar"
        )
        assert v["A2"][4] == "Am7" and v["A2"][5] == "D7", (
            "bars 13-14 are Am7 then D7, not a two-bar D7"
        )

    def test_only_the_eighth_bar_distinguishes_the_a_sections(self, sunny):
        """A1 runs the fast turnaround; A2 and A3 land on the tonic."""
        v = _versions(sunny)["Intermediate"]
        assert _parts(v["A1"][7]) == ["Em7", "A7", "Dm7", "G7"]
        assert v["A2"][7] == "Cmaj7"
        assert v["A3"][7] == "Cmaj7"

    def test_the_bridge_leaves_the_tonic_through_its_own_dominant(self, sunny):
        v = _versions(sunny)["Intermediate"]
        assert v["Bridge"][:4] == ["C7", "C7", "Fmaj7", "Fmaj7"], (
            "the bridge is V7/IV for two bars into IV for two"
        )
        assert _has("C7", 10, 0), "C7 needs its flat seventh to pull to F"
        assert v["Bridge"][4:] == ["Am7", "D7", "Dm7", "G7"]

    def test_every_secondary_dominant_keeps_its_major_third(self, sunny):
        for sym, root_pc in (("E7", 4), ("D7", 2), ("A7", 9), ("C7", 0)):
            assert _has(sym, 4, root_pc), "%s lost its leading tone" % sym
            assert _has(sym, 10, root_pc), "%s lost its flat seventh" % sym


class TestSunnySideLevels:
    def test_the_levels_share_one_bar_grid(self, sunny):
        v = _versions(sunny)
        shapes = {
            level: [len(_parts(c)) for c in v[level]["Solo"]] for level in LEVELS
        }
        assert shapes["Beginner"] == shapes["Intermediate"] == shapes["Advanced"]

    def test_beginner_keeps_the_dominants_and_simplifies_the_rest(self, sunny):
        beg = _versions(sunny)["Beginner"]
        assert beg["A1"][0] == "C", "the maj7 becomes a triad"
        assert _parts(beg["A1"][1]) == ["Bm", "E7"], "the m7 simplifies, the V7 stays"
        assert _parts(beg["A1"][3]) == ["G7", "G#dim"]
        assert beg["Bridge"][0] == "C7", "the bridge dominant must not become a triad"

    def test_advanced_adds_no_note_outside_c_major_without_reason(self, sunny):
        """Bm7 and Em7 stay plain: their ninths (C#, F#) are outside the key."""
        adv = _versions(sunny)["Advanced"]
        assert _parts(adv["A1"][1])[0] == "Bm7"
        assert _parts(adv["A1"][7])[0] == "Em7"
        assert adv["A1"][0] == "Cmaj9"

    def test_no_level_changes_a_chord_root(self, sunny):
        v = _versions(sunny)
        roots = {}
        for level in LEVELS:
            seq = []
            for cell in v[level]["Solo"]:
                for sym in _parts(cell):
                    seq.append(sym[:2] if len(sym) > 1 and sym[1] in "#b" else sym[:1])
            roots[level] = seq
        assert roots["Beginner"] == roots["Intermediate"] == roots["Advanced"]


class TestEverySymbolActuallyVoices:
    """A chart may not display a chord the engine cannot play."""

    @pytest.mark.parametrize("level", LEVELS)
    def test_tenor_madness(self, tenor, level):
        for sym in _all_symbols(_versions(tenor)[level]):
            assert chord_notes(sym), "%s: %r does not voice" % (level, sym)

    @pytest.mark.parametrize("level", LEVELS)
    def test_sunny_side(self, sunny, level):
        for sym in _all_symbols(_versions(sunny)[level]):
            assert chord_notes(sym), "%s: %r does not voice" % (level, sym)

    def test_the_new_diminished_symbol_is_understood(self, sunny):
        """G#dim7 is new to this catalog, so prove it rather than assume it."""
        notes = chord_notes("G#dim7")
        assert notes
        ivals = sorted({(n - 8) % 12 for n in notes})
        assert ivals == [0, 3, 6, 9], "G#dim7 should be a symmetrical diminished seventh"


# --------------------------------------------------------------------------
# What the engine actually does with this metadata
# --------------------------------------------------------------------------

class TestTheGrooveResolvesToSwingAndNotBallad:
    """A catalog string is not a groove until ``resolve_groove_style`` says so."""

    @pytest.mark.parametrize("fixture_name", ["tenor", "sunny"])
    def test_the_engine_picks_jazz_swing(self, request, fixture_name):
        from groove_feel import GROOVE_BALLAD, GROOVE_JAZZ, resolve_groove_style

        rec = request.getfixturevalue(fixture_name)
        declared = (rec.get("extensions") or {}).get("default_groove")
        resolved = resolve_groove_style(declared, rec)
        assert resolved == GROOVE_JAZZ, (
            "%s declares %r which resolves to %r, not jazz"
            % (rec.get("title"), declared, resolved)
        )
        assert resolved != GROOVE_BALLAD, "must not fall back to the ballad feel"

    def test_an_unknown_groove_would_not_silently_pass(self):
        """Pins why the check above is worth making."""
        from groove_feel import GROOVE_POP, resolve_groove_style

        assert resolve_groove_style("Nonsense groove", {}) == GROOVE_POP, (
            "unknown labels fall back silently, which is why the declared "
            "string must be checked through the resolver"
        )


class TestWrittenKeyTransposition:
    """Every instrument the owner listed, for both concert keys."""

    # concert -> written, per transposing family
    BB_STEP_SONGS = {"Bb": "C", "C": "D"}   # Bb instruments read a tone up
    EB_STEP_SONGS = {"Bb": "G", "C": "A"}   # Eb instruments read a minor 3rd down

    BB_TYPES = (
        "Tenor saxophone (Bb)",
        "Soprano saxophone (Bb)",
        "Bb Trumpet",
        "Bb Clarinet",
    )
    EB_TYPES = (
        "Alto saxophone (Eb)",
        "Baritone saxophone (Eb)",
    )

    @pytest.mark.parametrize("concert", ["Bb", "C"])
    def test_bb_instruments_read_a_tone_higher(self, concert):
        from instrument_transposition import written_key_for_type

        want = self.BB_STEP_SONGS[concert]
        for t_type in self.BB_TYPES:
            assert written_key_for_type(concert, t_type) == want, (
                "%s on a concert-%s tune should read in %s" % (t_type, concert, want)
            )

    @pytest.mark.parametrize("concert", ["Bb", "C"])
    def test_eb_instruments_read_a_minor_third_lower(self, concert):
        from instrument_transposition import written_key_for_type

        want = self.EB_STEP_SONGS[concert]
        for t_type in self.EB_TYPES:
            assert written_key_for_type(concert, t_type) == want, (
                "%s on a concert-%s tune should read in %s" % (t_type, concert, want)
            )

    def test_concert_pitch_instruments_are_left_alone(self, tenor, sunny):
        from instrument_transposition import is_transposing_instrument, transpose_key_for_instrument

        for name in ("Piano", "Flute"):
            assert not is_transposing_instrument(name)
            assert transpose_key_for_instrument(tenor["key"], name) == "Bb"
            assert transpose_key_for_instrument(sunny["key"], name) == "C"

    def test_the_songs_own_keys_reach_the_players(self, tenor, sunny):
        from instrument_transposition import written_key_for_type

        assert written_key_for_type(tenor["key"], "Tenor saxophone (Bb)") == "C"
        assert written_key_for_type(tenor["key"], "Alto saxophone (Eb)") == "G"
        assert written_key_for_type(sunny["key"], "Tenor saxophone (Bb)") == "D"
        assert written_key_for_type(sunny["key"], "Alto saxophone (Eb)") == "A"
