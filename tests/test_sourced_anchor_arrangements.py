"""Six practice arrangements that each have a sourced HARMONIC anchor.

The distinction this file protects: these songs were only built because an
independent source supplied actual chords, not merely a key. Songs for which a
key was known but no harmony was are deliberately absent from the catalog, and
``test_no_song_was_built_from_a_key_alone`` keeps them absent.

Like Batch C, the honesty is asserted rather than promised: an approximate
arrangement must not describe itself as verified.
"""

from __future__ import annotations

import re

import pytest

from backing_audio import chord_notes
from chart_level_arrangement import keeps_full_form, resolve_level_chart
from song_catalog.catalog import curated_song_records

LEVELS = ("Beginner", "Intermediate", "Advanced")

SONGS = {
    # These two were recredited from the catalog's "Jazz Standard" convention to
    # documented credits. Only the artist string moved: the key, meter, tempo,
    # groove and bar counts below are the values this file has always asserted,
    # which is what keeps the recrediting provably free of musical change.
    "Let It Snow! Let It Snow! Let It Snow!": {
        "artist": "Jule Styne & Sammy Cahn", "key": "F", "meter": "4/4", "bpm": 140,
        "groove": "Jazz swing",
        "bars": {"Intro": 2, "A1": 8, "A2": 8, "Bridge": 8, "A3": 8, "Solo": 16},
    },
    "Winter Wonderland": {
        "artist": "Dean Martin", "key": "C", "meter": "4/4", "bpm": 130,
        "groove": "Jazz swing",
        "bars": {"Verse 1": 8, "Verse 2": 8, "Bridge": 8, "Verse 3": 8, "Solo": 16},
    },
    "Jingle Bell Rock": {
        "artist": "Bobby Helms", "key": "D", "meter": "4/4", "bpm": 121,
        "groove": "Jazz swing",
        "bars": {"Verse": 8, "Pre-Chorus": 4, "Chorus": 8, "Solo": 16},
    },
    "White Christmas": {
        "artist": "Bing Crosby", "key": "A", "meter": "4/4", "bpm": 90,
        "groove": "Ballad",
        "bars": {"A1": 8, "A2": 8, "Bridge": 8, "A3": 8, "Solo": 16},
    },
    "Rockin' Around the Christmas Tree": {
        "artist": "Brenda Lee", "key": "Ab", "meter": "4/4", "bpm": 141,
        "groove": "Rock groove",
        "bars": {"Verse": 8, "Chorus": 8, "Solo": 16},
    },
    "Forever in Love": {
        "artist": "Kenny G", "key": "F", "meter": "4/4", "bpm": 82,
        "groove": "Ballad",
        "bars": {"Intro": 4, "Theme": 8, "Bridge": 8, "Solo": 16},
    },
}

# These six were held back while only their key was known. Chord sources were
# later found for all of them, so they now live in
# tests/test_all_fifteen_requested_songs.py. The principle they protected -
# never build from a key alone - is now enforced for all fifteen songs by
# test_every_song_declares_where_its_chords_came_from.
FORMERLY_AWAITING_HARMONY = (
    "Have Yourself a Merry Little Christmas",
    "The Christmas Song",
    "Songbird",
    "Silhouette",
    "The Moment",
    "The Wedding Song",
)


@pytest.fixture(scope="module")
def records():
    out = {}
    for rec in curated_song_records():
        title = rec.get("title")
        if title in SONGS and rec.get("artist") == SONGS[title]["artist"]:
            out.setdefault(title, []).append(rec)
    missing = [t for t in SONGS if t not in out]
    assert not missing, "not in the catalog: %s" % missing
    dupes = {t: len(v) for t, v in out.items() if len(v) != 1}
    assert not dupes, "duplicated rows: %s" % dupes
    return {t: v[0] for t, v in out.items()}


def _parts(cell):
    return [p.split(":")[0].strip().rstrip("p!") for p in str(cell).split("|")]


def _versions(rec):
    v = rec.get("chart_versions") or {}
    missing = [lvl for lvl in LEVELS if lvl not in v]
    assert not missing, "levels missing: %s" % missing
    return v


def _symbols(sections):
    out = []
    for cells in sections.values():
        for cell in cells:
            for sym in _parts(cell):
                if sym and sym not in out:
                    out.append(sym)
    return out


class TestNothingWasBuiltFromAKeyAlone:
    def test_the_formerly_blocked_six_now_have_a_chord_source(self):
        """They were held back until their chords could be sourced.

        They are present now, so each must declare its chord provenance. If a
        future edit adds a song with no provenance, this fails.
        """
        recs = {str(r.get("title") or ""): r for r in curated_song_records()}
        for title in FORMERLY_AWAITING_HARMONY:
            assert title in recs, "%s went missing" % title
            conf = (recs[title].get("extensions") or {}).get("chart_confidence") or {}
            assert str(conf.get("chords", "")).startswith("sourced"), (
                "%s is present but does not say where its chords came from "
                "(%r) - a key alone is not a basis for an accompaniment"
                % (title, conf.get("chords"))
            )

    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_each_added_song_names_its_chord_source(self, records, title):
        conf = (records[title].get("extensions") or {}).get("chart_confidence") or {}
        assert str(conf.get("chords", "")).startswith("sourced"), (
            "%s: chart_confidence['chords'] is %r; every song in this file "
            "must record that its chords came from a source"
            % (title, conf.get("chords"))
        )


class TestTheyDoNotClaimToBeTranscriptions:
    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_status_is_not_verified(self, records, title):
        assert records[title].get("chart_status") == "practice_simplified"

    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_the_notes_say_so_and_separate_ours(self, records, title):
        notes = (records[title].get("extensions") or {}).get("arrangement_notes") or ""
        assert "not a transcription" in notes.lower(), title
        assert "Ours:" in notes, "%s must say which parts are ours" % title

    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_timing_and_form_are_marked_as_arrangement(self, records, title):
        conf = (records[title].get("extensions") or {}).get("chart_confidence") or {}
        assert conf.get("timing") == "arrangement", title
        assert conf.get("form") == "arrangement", title

    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_no_lyric_is_quoted(self, records, title):
        quoted = re.compile(r"[‘’'\"][^‘’'\"]{8,}[‘’'\"]")
        for section, items in (records[title].get("lyric_cues") or {}).items():
            for item in items or []:
                assert not quoted.search(str(item)), "%s / %s: %r" % (title, section, item)


class TestTheArrangements:
    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_key_meter_tempo_and_groove(self, records, title):
        spec = SONGS[title]
        ext = records[title].get("extensions") or {}
        assert records[title].get("key") == spec["key"], title
        assert ext.get("time_signature") == spec["meter"], title
        assert ext.get("default_bpm") == spec["bpm"], title
        assert ext.get("default_groove") == spec["groove"], title

    @pytest.mark.parametrize("title", sorted(SONGS))
    @pytest.mark.parametrize("level", LEVELS)
    def test_section_lengths(self, records, title, level):
        got = {n: len(c) for n, c in _versions(records[title])[level].items()}
        assert got == SONGS[title]["bars"], "%s / %s: %s" % (title, level, got)

    @pytest.mark.parametrize("title", sorted(SONGS))
    @pytest.mark.parametrize("level", LEVELS)
    def test_every_level_keeps_every_section(self, records, title, level):
        _v, sections = resolve_level_chart(records[title], level)
        assert set(sections) == set(SONGS[title]["bars"]), (
            "%s / %s lost: %s" % (title, level, sorted(sections))
        )

    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_lower_levels_declare_full_form(self, records, title):
        assert keeps_full_form(records[title], "Beginner"), title
        assert keeps_full_form(records[title], "Intermediate"), title

    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_levels_share_one_bar_grid(self, records, title):
        v = _versions(records[title])
        shapes = {
            lvl: [len(_parts(c)) for c in v[lvl]["Solo"]] for lvl in LEVELS
        }
        assert shapes["Beginner"] == shapes["Intermediate"] == shapes["Advanced"], title

    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_no_level_changes_a_chord_root(self, records, title):
        v = _versions(records[title])
        roots = {}
        for lvl in LEVELS:
            seq = []
            for cell in v[lvl]["Solo"]:
                for sym in _parts(cell):
                    seq.append(sym[:2] if len(sym) > 1 and sym[1] in "#b" else sym[:1])
            roots[lvl] = seq
        assert roots["Beginner"] == roots["Intermediate"] == roots["Advanced"], title

    @pytest.mark.parametrize("title", sorted(SONGS))
    @pytest.mark.parametrize("level", LEVELS)
    def test_every_symbol_voices(self, records, title, level):
        for sym in _symbols(_versions(records[title])[level]):
            assert chord_notes(sym), "%s / %s: %r does not voice" % (title, level, sym)


class TestTheSourcedHarmonySurvived:
    """The chords that came from a source must still be there."""

    def test_let_it_snow_keeps_its_passing_diminished_chords(self, records):
        v = _versions(records["Let It Snow! Let It Snow! Let It Snow!"])["Intermediate"]
        flat = [s for cell in v["A1"] for s in _parts(cell)]
        assert "Abdim" in flat, "the sourced passing diminished is the character"
        assert "F/A" in flat, "and the sourced inversion"
        bridge = [s for cell in v["Bridge"] for s in _parts(cell)]
        assert "Dbdim" in bridge
        assert v["Bridge"][0] == "C", "the bridge moves to the dominant key area"

    def test_winter_wonderland_bridge_uses_the_secondary_dominants(self, records):
        v = _versions(records["Winter Wonderland"])["Intermediate"]
        assert v["Bridge"][:4] == ["E7", "A7", "E7", "A7"], (
            "the E and A secondary dominants are the song's signature lift"
        )
        assert v["Verse 1"][:4] == ["C6", "G7", "G", "F"], "sourced verse order"

    def test_jingle_bell_rock_keeps_its_passing_diminished(self, records):
        v = _versions(records["Jingle Bell Rock"])["Intermediate"]
        assert v["Verse"][3] == "D#dim7"
        assert v["Verse"][1] == "Bm7/D", "vi in first inversion, as sourced"
        assert v["Chorus"][3] == "D7", "V7/IV pushes to the G"

    def test_white_christmas_keeps_the_sourced_a_section(self, records):
        v = _versions(records["White Christmas"])["Intermediate"]
        assert v["A1"][:4] == ["Amaj7", "D/A", "Amaj7", "Bm7"], (
            "I(maj7) - IV(2nd inv) - I - ii7 is the sourced motion"
        )
        assert v["A1"][4] == "D#dim7", "the passing diminished into the dominant"

    def test_rockin_around_chorus_shape(self, records):
        v = _versions(records["Rockin' Around the Christmas Tree"])["Intermediate"]
        assert v["Chorus"][:4] == ["Db", "Cm7", "Fm7", "Bb7"], (
            "IV - iii - vi - V/V is the sourced chorus shape"
        )

    def test_forever_in_love_keeps_its_loop(self, records):
        v = _versions(records["Forever in Love"])["Intermediate"]
        assert v["Theme"][:4] == ["Fmaj7", "Am7", "Bbmaj7", "C"], (
            "I - iii - IV - V is the sourced loop two sites agree on"
        )
        assert v["Bridge"][:4] == ["Bbmaj7", "C", "Dm7", "Am7"]


class TestInstrumentReach:
    @pytest.mark.parametrize(
        "title,bb,eb",
        [
            ("Let It Snow! Let It Snow! Let It Snow!", "G", "D"),
            ("Winter Wonderland", "D", "A"),
            ("Jingle Bell Rock", "E", "B"),
            ("White Christmas", "B", "F#"),
            ("Forever in Love", "G", "D"),
        ],
    )
    def test_written_keys(self, records, title, bb, eb):
        from instrument_transposition import written_key_for_type

        concert = records[title]["key"]
        assert written_key_for_type(concert, "Tenor saxophone (Bb)") == bb, title
        assert written_key_for_type(concert, "Alto saxophone (Eb)") == eb, title

    def test_the_grooves_resolve_as_declared(self, records):
        from groove_feel import GROOVE_BALLAD, GROOVE_JAZZ, GROOVE_ROCK, resolve_groove_style

        want = {
            "Let It Snow! Let It Snow! Let It Snow!": GROOVE_JAZZ,
            "Winter Wonderland": GROOVE_JAZZ,
            "Jingle Bell Rock": GROOVE_JAZZ,
            "White Christmas": GROOVE_BALLAD,
            "Rockin' Around the Christmas Tree": GROOVE_ROCK,
            "Forever in Love": GROOVE_BALLAD,
        }
        for title, expected in want.items():
            rec = records[title]
            declared = (rec.get("extensions") or {}).get("default_groove")
            assert resolve_groove_style(declared, rec) == expected, (
                "%s declared %r which resolved to something else"
                % (title, declared)
            )
