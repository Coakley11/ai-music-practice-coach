"""Batch C: three ballads added as ORIGINAL PRACTICE ARRANGEMENTS.

These tests do two jobs. The ordinary one is to pin the arrangements so they
cannot drift. The less ordinary one is to pin their HONESTY: an approximate
arrangement must not describe itself as a verified transcription, and these
tests fail if it ever starts to.

What was sourced independently per song (tonal centre, meter, a tempo figure,
section names, the roman-numeral shape) is recorded in each song's
``arrangement_notes``. Everything else - bar lengths, section lengths,
turnarounds, tier colours - is this catalog's own arrangement.
"""

from __future__ import annotations

import re

import pytest

from backing_audio import chord_notes
from chart_level_arrangement import keeps_full_form, resolve_level_chart
from song_catalog.catalog import curated_song_records

LEVELS = ("Beginner", "Intermediate", "Advanced")

SONGS = {
    "If I Ain't Got You": {
        "artist": "Alicia Keys",
        "key": "G",
        "meter": "3/4",
        "bpm": 119,
        "bars": {"Intro": 4, "Verse": 8, "Pre-Chorus": 4, "Chorus": 8, "Solo": 16},
    },
    "Because You Loved Me": {
        "artist": "Celine Dion",
        "key": "Db",
        "meter": "4/4",
        "bpm": 120,
        "bars": {"Verse": 8, "Pre-Chorus": 4, "Chorus": 8, "Bridge": 4, "Solo": 16},
    },
    "Endless Love": {
        "artist": "Diana Ross & Lionel Richie",
        "key": "Bb",
        "meter": "4/4",
        "bpm": 76,
        "bars": {"Intro": 2, "Verse": 8, "Chorus": 8, "Bridge": 4, "Solo": 16},
    },
}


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


# ---------------------------------------------------------------------------
# The honesty tests. These are the point of this file.
# ---------------------------------------------------------------------------

class TestTheyDoNotClaimToBeTranscriptions:
    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_chart_status_is_not_verified(self, records, title):
        status = records[title].get("chart_status")
        assert status == "practice_simplified", (
            "%s claims status %r; an approximate arrangement must not be "
            "labelled verified" % (title, status)
        )

    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_confidence_says_approximate(self, records, title):
        conf = (records[title].get("extensions") or {}).get("chart_confidence") or {}
        assert conf.get("chords") == "approximate-arrangement", (
            "%s: chart_confidence['chords'] is %r" % (title, conf.get("chords"))
        )
        assert conf.get("form") == "arrangement"

    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_the_notes_say_so_in_words(self, records, title):
        notes = (records[title].get("extensions") or {}).get("arrangement_notes") or ""
        assert "not a transcription" in notes.lower(), (
            "%s: the arrangement notes must say plainly that this is not a "
            "transcription" % title
        )
        assert "**Ours:**" in notes or "Ours:" in notes, (
            "%s: the notes must separate what was sourced from what is ours" % title
        )

    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_no_lyric_is_quoted_in_the_cues(self, records, title):
        """Batch C ships neutral structural cues, not lyric fragments."""
        quoted = re.compile(r"[‘’'\"][^‘’'\"]{8,}[‘’'\"]")
        for section, items in (records[title].get("lyric_cues") or {}).items():
            for item in items or []:
                assert not quoted.search(str(item)), (
                    "%s / %s quotes something long enough to be a lyric: %r"
                    % (title, section, item)
                )


# ---------------------------------------------------------------------------
# Ordinary arrangement pinning
# ---------------------------------------------------------------------------

class TestTheArrangements:
    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_key_meter_and_tempo(self, records, title):
        spec = SONGS[title]
        rec = records[title]
        ext = rec.get("extensions") or {}
        assert rec.get("key") == spec["key"]
        assert ext.get("time_signature") == spec["meter"]
        assert ext.get("default_bpm") == spec["bpm"]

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
            "%s / %s lost a section: %s" % (title, level, sorted(sections))
        )

    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_both_lower_levels_declare_full_form(self, records, title):
        assert keeps_full_form(records[title], "Beginner")
        assert keeps_full_form(records[title], "Intermediate")

    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_the_levels_share_one_bar_grid(self, records, title):
        v = _versions(records[title])
        shapes = {
            lvl: [len(_parts(c)) for c in v[lvl]["Solo"]] for lvl in LEVELS
        }
        assert shapes["Beginner"] == shapes["Intermediate"] == shapes["Advanced"]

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
        assert roots["Beginner"] == roots["Intermediate"] == roots["Advanced"]

    @pytest.mark.parametrize("title", sorted(SONGS))
    @pytest.mark.parametrize("level", LEVELS)
    def test_every_symbol_voices(self, records, title, level):
        for sym in _symbols(_versions(records[title])[level]):
            assert chord_notes(sym), "%s / %s: %r does not voice" % (title, level, sym)


class TestTheRecognisableShapes:
    """The one thing that must survive: the harmony a player would recognise."""

    def test_if_i_aint_got_you_descends(self, records):
        v = _versions(records["If I Ain't Got You"])["Intermediate"]
        assert v["Intro"] == ["Cmaj7", "Bm7", "Am7", "Gmaj7"], (
            "the descending IV-iii-ii-I figure is the song's signature"
        )
        assert v["Chorus"][:4] == ["Cmaj7", "Bm7", "Am7", "Gmaj7"]
        assert v["Verse"][:4] == ["Gmaj7", "Em7", "Am7", "D7"], "verse is I-vi-ii-V"

    def test_because_you_loved_me_turns_to_the_relative_minor(self, records):
        v = _versions(records["Because You Loved Me"])["Intermediate"]
        assert v["Verse"][:3] == ["Db", "Gb", "Bbm"], "I-IV-vi opening"
        assert v["Bridge"][0] == "Bbm", "the bridge sits in the relative minor"
        assert "F7" in v["Bridge"], "and its dominant pulls back"

    def test_endless_love_chorus_is_four_five_one(self, records):
        v = _versions(records["Endless Love"])["Intermediate"]
        assert v["Chorus"][:3] == ["Eb", "F", "Bb"], "IV-V-I is the sourced shape"
        assert v["Verse"][:4] == ["Bb", "Gm7", "Eb", "F"]


class TestTheGrooveAndTheInstruments:
    @pytest.mark.parametrize("title", sorted(SONGS))
    def test_the_groove_resolves_to_the_ballad_profile(self, records, title):
        """These are ballads, so here the Ballad profile IS the right answer."""
        from groove_feel import GROOVE_BALLAD, resolve_groove_style

        rec = records[title]
        declared = (rec.get("extensions") or {}).get("default_groove")
        assert declared == "Ballad"
        assert resolve_groove_style(declared, rec) == GROOVE_BALLAD

    @pytest.mark.parametrize(
        "title,bb,eb",
        [
            ("If I Ain't Got You", "A", "E"),
            ("Because You Loved Me", "Eb", "Bb"),
            ("Endless Love", "C", "G"),
        ],
    )
    def test_written_keys_for_transposing_players(self, records, title, bb, eb):
        from instrument_transposition import written_key_for_type

        concert = records[title]["key"]
        assert written_key_for_type(concert, "Tenor saxophone (Bb)") == bb
        assert written_key_for_type(concert, "Alto saxophone (Eb)") == eb

    def test_the_three_four_song_keeps_its_meter_through_the_engine(self, records):
        """3/4 must reach the timing grid as a simple triple meter.

        Also pins the alternative the notes mention: were this ever re-read as
        compound 6/8, the engine would treat the bar as two dotted-quarter
        pulses, which is a different grid - so the choice is not cosmetic.
        """
        from songs.meter import meter_timing

        t = meter_timing(119, "3/4")
        assert t.pulses_per_bar == 3, "a 3/4 bar must have three pulses"
        assert not t.compound, "3/4 is a simple meter"
        assert t.bar_sec == pytest.approx(3 * 60.0 / 119, rel=1e-6)

        six_eight = meter_timing(60, "6/8")
        assert six_eight.compound, "6/8 must be recognised as compound"
        assert six_eight.bar_sec == pytest.approx(2.0, rel=1e-6), (
            "in 6/8 the BPM is the dotted-quarter rate, so 60 gives a 2-second bar"
        )
