"""The Shadow of Your Smile — Johnny Mandel, concert G, 32-bar ABAC.

Taken bar by bar from a Learn Jazz Standards bar-lined chord chart for C
instruments, with every symbol mapped to a bar and beat from the engraving's
rhythm-slash positions, then cross-checked against the Bb-instrument edition,
which agrees on every chord.

Where the source is silent these tests assert that the catalog stays silent:
no introduction, no ending, and no claim about any recording's tempo.
"""

from __future__ import annotations

import pytest

from backing_audio import chord_notes
from chart_level_arrangement import keeps_full_form, resolve_level_chart
from song_catalog.catalog import curated_song_records

LEVELS = ("Beginner", "Intermediate", "Advanced")
TITLE = "The Shadow of Your Smile"
ARTIST = "Jazz Standard"

# Pitch classes of G major: G A B C D E F#
G_MAJOR_PCS = {7, 9, 11, 0, 2, 4, 6}

ROOT_PC = {
    "G": 7, "A": 9, "B": 11, "C": 0, "D": 2, "E": 4, "F#": 6, "C#": 1, "Bb": 10,
}


@pytest.fixture(scope="module")
def shadow():
    hits = [
        r for r in curated_song_records()
        if r.get("title") == TITLE and r.get("artist") == ARTIST
    ]
    if not hits:
        pytest.fail("%s is not in the catalog" % TITLE)
    assert len(hits) == 1, "duplicated: %d rows for %s" % (len(hits), TITLE)
    return hits[0]


def _parts(cell):
    return [p.split(":")[0].strip().rstrip("p!") for p in str(cell).split("|")]


def _versions(shadow):
    v = shadow.get("chart_versions") or {}
    missing = [lvl for lvl in LEVELS if lvl not in v]
    assert not missing, "levels missing: %s" % missing
    return v


def _ivals(symbol, root):
    return {(n - ROOT_PC[root]) % 12 for n in chord_notes(symbol)}


def _all_symbols(sections):
    out = []
    for cells in sections.values():
        for cell in cells:
            for sym in _parts(cell):
                if sym and sym not in out:
                    out.append(sym)
    return out


class TestItIsInTheCatalogOnce:
    def test_no_duplicate_under_either_title(self):
        """It is also known as the Love Theme from The Sandpiper."""
        titles = [str(r.get("title") or "").lower() for r in curated_song_records()]
        assert titles.count(TITLE.lower()) == 1
        assert not any("sandpiper" in t for t in titles), (
            "the alternate title must not be a second song"
        )

    def test_the_alternate_title_is_still_discoverable(self, shadow):
        ext = shadow.get("extensions") or {}
        blob = " ".join(str(ext.get(k) or "") for k in ("arrangement_notes",))
        tags = " ".join(ext.get("repertoire_tags") or [])
        analysis = str(ext.get("harmonic_analysis") or {})
        assert "Sandpiper" in blob + tags + analysis

    def test_the_concert_key_is_g(self, shadow):
        assert shadow.get("key") == "G"
        assert (shadow.get("extensions") or {}).get(
            "harmonic_analysis", {}
        ).get("concert_key") == "G"

    def test_the_composer_is_credited(self, shadow):
        assert shadow.get("composer") == "Johnny Mandel"


class TestTheFormIsThirtyTwoBarsABAC:
    EXPECTED = {"A1": 8, "B": 8, "A2": 8, "C": 8, "Solo": 32}

    @pytest.mark.parametrize("level", LEVELS)
    def test_section_lengths(self, shadow, level):
        v = _versions(shadow)[level]
        got = {name: len(cells) for name, cells in v.items()}
        assert got == self.EXPECTED, "%s: %s" % (level, got)

    @pytest.mark.parametrize("level", LEVELS)
    def test_the_form_sections_total_thirty_two_bars(self, shadow, level):
        v = _versions(shadow)[level]
        assert sum(len(v[s]) for s in ("A1", "B", "A2", "C")) == 32

    def test_it_is_abac_and_not_aaba(self, shadow):
        """The two A sections share four bars; B and C are their own music."""
        v = _versions(shadow)["Intermediate"]
        assert v["A1"][:4] == v["A2"][:4], "the A sections share their first four bars"
        assert v["A1"][4:] != v["A2"][4:], "and part company after them"
        assert v["B"][:4] != v["A1"][:4], "B is not another A"
        assert v["C"][:4] != v["A1"][:4], "C is not another A"

    def test_the_solo_chorus_is_the_whole_form(self, shadow):
        v = _versions(shadow)["Intermediate"]
        assert v["Solo"] == v["A1"] + v["B"] + v["A2"] + v["C"]

    def test_there_is_no_intro_and_no_ending(self, shadow):
        """Eight systems carry exactly 32 bars with nothing before or after."""
        names = {n.lower() for n in (shadow.get("section_order") or [])}
        for forbidden in ("intro", "introduction", "outro", "ending", "coda", "tag", "verse"):
            assert not any(forbidden in n for n in names), (
                "invented a(n) %s - the source has none" % forbidden
            )

    @pytest.mark.parametrize("level", LEVELS)
    def test_every_level_keeps_the_whole_form(self, shadow, level):
        _version, sections = resolve_level_chart(shadow, level)
        assert set(sections) == {"A1", "B", "A2", "C", "Solo"}, (
            "%s lost a section: %s" % (level, sorted(sections))
        )

    def test_both_lower_levels_declare_full_form(self, shadow):
        assert keeps_full_form(shadow, "Beginner")
        assert keeps_full_form(shadow, "Intermediate")


class TestTheHarmony:
    """Bar by bar against the chart. Index 0 of each section is its first bar."""

    def test_the_descending_two_fives_open_the_tune(self, shadow):
        v = _versions(shadow)["Intermediate"]
        assert v["A1"][:7] == ["F#m7", "B7", "Em7", "A7", "Am7", "D7", "Gmaj7"], (
            "F#m7 B7 -> Em7, Em7 A7 -> Am7, Am7 D7 -> Gmaj7"
        )
        assert v["A1"][7] == "Cmaj7", "bar 8 is the IV"

    def test_the_b_section_opens_half_diminished(self, shadow):
        """Bars 1 and 17 are F#m7; bar 9 is F#m7b5. The chart distinguishes them."""
        v = _versions(shadow)["Intermediate"]
        assert v["A1"][0] == "F#m7"
        assert v["A2"][0] == "F#m7"
        assert v["B"][0] == "F#m7b5"
        assert 6 in _ivals("F#m7b5", "F#"), "the half-diminished needs its flat fifth"
        assert 7 in _ivals("F#m7", "F#"), "and the plain minor seventh a perfect fifth"

    def test_the_inversion_in_bar_twelve(self, shadow):
        v = _versions(shadow)["Intermediate"]
        assert v["B"][3] == "Em7/D", "the chart's own slash chord"

    def test_the_altered_dominants_are_the_sources_own(self, shadow):
        v = _versions(shadow)["Intermediate"]
        assert v["B"][5] == "F#7b9", "bar 14"
        assert v["A2"][7] == "E7b9", "bar 24"
        for sym, root in (("F#7b9", "F#"), ("E7b9", "E")):
            iv = _ivals(sym, root)
            assert 4 in iv, "%s keeps its major third" % sym
            assert 10 in iv, "%s keeps its flat seventh" % sym

    def test_the_second_a_turns_to_a_minor_two_five(self, shadow):
        v = _versions(shadow)["Intermediate"]
        assert v["A2"][6] == "Bm7b5", "bar 23"
        assert v["A2"][7] == "E7b9", "bar 24"

    def test_the_dominant_chain_walks_home(self, shadow):
        """Bars 28-31: E7 A7 D7 to Gmaj7 - dominants, not ii-Vs."""
        v = _versions(shadow)["Intermediate"]
        assert v["C"][3:] == ["E7", "A7", "D7", "Gmaj7", "Gmaj7"]
        for sym, root in (("E7", "E"), ("A7", "A"), ("D7", "D")):
            assert 10 in _ivals(sym, root), "%s needs its flat seventh to pull" % sym

    def test_it_ends_on_the_tonic_held(self, shadow):
        v = _versions(shadow)["Intermediate"]
        assert v["C"][-1] == "Gmaj7" and v["C"][-2] == "Gmaj7"


class TestChordDurations:
    """Not every chord fills a bar."""

    def test_the_three_half_bar_bars(self, shadow):
        v = _versions(shadow)["Intermediate"]
        assert _parts(v["B"][6]) == ["F#m7b5", "B7"], "bar 15"
        assert _parts(v["C"][1]) == ["Cm7", "F7"], "bar 26, spaced in the engraving"
        assert _parts(v["C"][2]) == ["Gmaj7", "Bm7"], "bar 27"

    @pytest.mark.parametrize("level", LEVELS)
    def test_the_half_bar_bars_stay_split_at_every_level(self, shadow, level):
        v = _versions(shadow)[level]
        for section, idx, bar in (("B", 6, 15), ("C", 1, 26), ("C", 2, 27)):
            assert len(_parts(v[section][idx])) == 2, (
                "%s flattened bar %d" % (level, bar)
            )

    @pytest.mark.parametrize("level", LEVELS)
    def test_every_other_bar_holds_one_chord(self, shadow, level):
        v = _versions(shadow)[level]
        split = {("B", 6), ("C", 1), ("C", 2)}
        for section in ("A1", "B", "A2", "C"):
            for idx, cell in enumerate(v[section]):
                want = 2 if (section, idx) in split else 1
                assert len(_parts(cell)) == want, (
                    "%s / %s bar %d has %d chords, expected %d"
                    % (level, section, idx + 1, len(_parts(cell)), want)
                )

    def test_a_split_bar_divides_evenly_in_four_four(self, shadow):
        """The inferred half-bar reading: two beats each."""
        from chord_subdivisions import parse_subdivisions

        subs = parse_subdivisions("Gmaj7|Bm7", beats_per_bar=4.0)
        assert [s.chord for s in subs] == ["Gmaj7", "Bm7"]
        assert [s.weight for s in subs] == [2.0, 2.0]


class TestTheLevels:
    def test_the_levels_share_one_bar_grid(self, shadow):
        v = _versions(shadow)
        shapes = {
            lvl: [len(_parts(c)) for c in v[lvl]["Solo"]] for lvl in LEVELS
        }
        assert shapes["Beginner"] == shapes["Intermediate"] == shapes["Advanced"]

    def test_no_level_changes_a_chord_root(self, shadow):
        v = _versions(shadow)
        roots = {}
        for lvl in LEVELS:
            seq = []
            for cell in v[lvl]["Solo"]:
                for sym in _parts(cell):
                    seq.append(sym[:2] if len(sym) > 1 and sym[1] in "#b" else sym[:1])
            roots[lvl] = seq
        assert roots["Beginner"] == roots["Intermediate"] == roots["Advanced"]

    def test_beginner_keeps_the_flat_fifth_of_every_half_diminished(self, shadow):
        """A dim triad, NOT a minor one - dropping to F#m would raise the fifth."""
        beg = _versions(shadow)["Beginner"]
        assert beg["B"][0] == "F#dim"
        assert beg["B"][4] == "C#dim"
        assert beg["A2"][6] == "Bdim"
        for sym, root in (("F#dim", "F#"), ("C#dim", "C#"), ("Bdim", "B")):
            assert 6 in _ivals(sym, root), "%s lost its flat fifth" % sym
            assert 3 in _ivals(sym, root), "%s lost its minor third" % sym

    def test_beginner_keeps_the_dominant_sevenths(self, shadow):
        beg = _versions(shadow)["Beginner"]
        assert beg["A1"][1] == "B7"
        assert beg["A1"][3] == "A7"
        assert beg["A1"][5] == "D7"
        for sym, root in (("B7", "B"), ("A7", "A"), ("D7", "D")):
            assert 10 in _ivals(sym, root)

    def test_beginner_simplifies_the_major_sevenths_to_triads(self, shadow):
        beg = _versions(shadow)["Beginner"]
        assert beg["A1"][6] == "G"
        assert beg["A1"][7] == "C"

    def test_beginner_keeps_the_bass_of_the_inversion(self, shadow):
        assert _versions(shadow)["Beginner"]["B"][3] == "Em/D"

    def test_advanced_extends_without_leaving_g_major(self, shadow):
        adv = _versions(shadow)["Advanced"]
        assert adv["A1"][6] == "Gmaj9"
        assert adv["A1"][7] == "Cmaj9"
        assert adv["A1"][2] == "Em9"
        assert adv["A1"][4] == "Am9"
        assert adv["A1"][5] == "D13"

    def test_advanced_alters_the_dominant_that_resolves_to_the_minor(self, shadow):
        """Every B7 here goes to Em7, so a flat ninth is idiomatic."""
        adv = _versions(shadow)["Advanced"]
        assert adv["A1"][1] == "B7b9"
        assert 1 in _ivals("B7b9", "B"), "B7b9 needs its flat ninth (C)"

    def test_advanced_leaves_two_minor_sevenths_plain_on_purpose(self, shadow):
        """F#m9 and Bm9 would add G# and C#, outside G major."""
        adv = _versions(shadow)["Advanced"]
        assert adv["A1"][0] == "F#m7"
        assert _parts(adv["C"][2])[1] == "Bm7"
        for bad, extra in (("F#m9", 8), ("Bm9", 1)):
            assert extra not in G_MAJOR_PCS, (
                "the note %d that %s would add really is outside G major" % (extra, bad)
            )


class TestTheJazzBalladMetadata:
    def test_the_meter_is_four_four(self, shadow):
        assert (shadow.get("extensions") or {}).get("time_signature") == "4/4"

    def test_the_groove_resolves_to_jazz_and_not_to_the_ballad_profile(self, shadow):
        """A jazz ballad is a slow swing. The engine's Ballad profile is
        straight-eighth with whole-note roots, which would lose the walking
        bass and the swing."""
        from groove_feel import GROOVE_BALLAD, GROOVE_JAZZ, resolve_groove_style

        declared = (shadow.get("extensions") or {}).get("default_groove")
        assert declared == "Jazz swing"
        resolved = resolve_groove_style(declared, shadow)
        assert resolved == GROOVE_JAZZ
        assert resolved != GROOVE_BALLAD

    def test_a_jazz_ballad_label_would_have_resolved_to_swing_anyway(self):
        """Pins the resolver's ordering, which is why the label is explicit."""
        from groove_feel import GROOVE_JAZZ, resolve_groove_style

        assert resolve_groove_style("Jazz ballad", {}) == GROOVE_JAZZ, (
            "the resolver tests 'jazz' before 'ballad', so 'Jazz ballad' is "
            "not a way to request the ballad profile"
        )

    def test_the_tempo_is_a_practice_default_not_a_recording_claim(self, shadow):
        ext = shadow.get("extensions") or {}
        assert ext.get("default_bpm") == 80
        assert ext.get("chart_confidence", {}).get("tempo") == "practice-default"
        claim = ext.get("harmonic_analysis", {}).get("recording_tempo_bpm", "")
        assert "not claimed" in claim

    def test_the_bossa_reading_is_recorded_as_an_alternative(self, shadow):
        ext = shadow.get("extensions") or {}
        alt = ext.get("harmonic_analysis", {}).get("alternate_feel", "")
        assert "bossa" in alt.lower()

    def test_the_inferred_split_is_labelled_as_inferred(self, shadow):
        ext = shadow.get("extensions") or {}
        note = ext.get("harmonic_analysis", {}).get("inferred_split", "")
        assert "INFERRED" in note and "15" in note and "27" in note


class TestInstrumentReach:
    def test_written_keys_for_the_transposing_families(self, shadow):
        from instrument_transposition import written_key_for_type

        concert = shadow["key"]
        for t_type in ("Tenor saxophone (Bb)", "Soprano saxophone (Bb)",
                       "Bb Trumpet", "Bb Clarinet"):
            assert written_key_for_type(concert, t_type) == "A", (
                "%s should read a concert-G tune in A" % t_type
            )
        for t_type in ("Alto saxophone (Eb)", "Baritone saxophone (Eb)"):
            assert written_key_for_type(concert, t_type) == "E", (
                "%s should read a concert-G tune in E" % t_type
            )

    def test_concert_pitch_players_read_g(self, shadow):
        from instrument_transposition import transpose_key_for_instrument

        for name in ("Piano", "Flute"):
            assert transpose_key_for_instrument(shadow["key"], name) == "G"

    @pytest.mark.parametrize("level", LEVELS)
    def test_every_symbol_voices(self, shadow, level):
        for sym in _all_symbols(_versions(shadow)[level]):
            assert chord_notes(sym), "%s: %r does not voice" % (level, sym)

    def test_the_inversion_is_actually_played_as_one(self, shadow):
        """``chord_notes`` returns the chord HEAD; the slash bass is separate.

        So Em7/D voicing as E G B D is correct, not a bug - the inversion is
        carried by ``bass_note``, which the bass line uses for beat 1. Both
        halves are asserted, because the chart is only honest about the
        inversion if the engine puts the D underneath.
        """
        from backing_audio import bass_note

        assert chord_notes("Em7/D"), "Em7/D does not voice"
        assert bass_note("Em7/D") % 12 == 2, "the slash bass should be D"
        assert bass_note("Em7") % 12 == 4, "and a plain Em7 should sit on E"
