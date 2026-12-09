"""Batch D: four funk songs that must not sound like one another.

The owner's hard requirement was that four funk tunes must not collapse into
one generic backing track. Only one funk grammar exists in the engine, so the
differentiation has to live in the charts, and these tests pin that it does:
four keys, four tempos, four harmonic rhythms.

The groove assertions matter more than they look. ``normalize_groove_label``
resolves a label through a groove-name mapping, and a label that names no
groove of its own still falls back to Pop groove - "Smooth Jazz" and "Disco"
both do. Writing the canonical string is therefore not a style preference, it
is the only way to get the intended audio, and these tests check the rendered
groove rather than the stored string.
"""

from __future__ import annotations

import pytest

from backing_audio import chord_notes
from song_catalog.catalog import curated_song_records, song_genres
from songs.playback_defaults import normalize_groove_label

from ._catalog_census import EXPECTED_RECORD_COUNT

BATCH_D = {
    "Chameleon": {
        "artist": "Herbie Hancock", "key": "Bbm", "bpm": 96,
        "genres": ["Funk", "Jazz"],
    },
    "Cantaloupe Island": {
        "artist": "Herbie Hancock", "key": "Fm", "bpm": 112,
        "genres": ["Funk", "Jazz"],
    },
    "Pick Up the Pieces": {
        "artist": "Average White Band", "key": "Bb", "bpm": 102,
        "genres": ["Funk", "Jazz"],
    },
    "September": {
        "artist": "Earth, Wind & Fire", "key": "A", "bpm": 126,
        "genres": ["Funk", "Soul", "Pop"],
    },
}


@pytest.fixture(scope="module")
def records():
    return curated_song_records()


@pytest.fixture(scope="module")
def by_title(records):
    out: dict[str, dict] = {}
    for r in records:
        out.setdefault(r["title"], r)
    return out


class TestTheSongsExistExactlyOnce:
    @pytest.mark.parametrize("title", sorted(BATCH_D))
    def test_present_with_the_expected_artist(self, records, title):
        hits = [r for r in records if r["title"] == title]
        assert len(hits) == 1, "%s appears %d times" % (title, len(hits))
        assert hits[0]["artist"] == BATCH_D[title]["artist"]

    def test_no_duplicate_records_anywhere(self, records):
        keys = [(r["title"], r["artist"]) for r in records]
        dupes = sorted({k for k in keys if keys.count(k) > 1})
        assert dupes == [], "duplicate song records: %s" % dupes


class TestGenres:
    @pytest.mark.parametrize("title", sorted(BATCH_D))
    def test_genre_memberships(self, by_title, title):
        assert song_genres(by_title[title]) == BATCH_D[title]["genres"]

    @pytest.mark.parametrize("title", sorted(BATCH_D))
    def test_funk_is_the_primary_genre(self, by_title, title):
        # The primary genre is what the pick key encodes and what the musical
        # fallbacks read, so it is not interchangeable with the extra ones.
        assert by_title[title]["genre"] == "Funk"

    def test_september_reaches_soul_through_the_existing_genre(self, by_title):
        # The catalog's genre is "Soul"; the pill is relabelled "Soul/R&B".
        # Writing a literal "Soul/R&B" genre would break the artwork, whose
        # CSS classes and SVG filenames cannot carry a slash.
        assert "Soul" in song_genres(by_title["September"])
        assert not any("/" in g for g in song_genres(by_title["September"]))


class TestTheGrooveThatActuallyRenders:
    @pytest.mark.parametrize("title", sorted(BATCH_D))
    def test_every_batch_d_song_renders_as_funk(self, by_title, title):
        stored = (by_title[title]["extensions"] or {}).get("default_groove")
        assert normalize_groove_label(stored) == "Funk groove", (
            "%s stores %r, which renders as %r"
            % (title, stored, normalize_groove_label(stored))
        )

    @pytest.mark.parametrize("title", sorted(BATCH_D))
    def test_the_stored_string_is_already_canonical(self, by_title, title):
        # A descriptive label that happens to normalise correctly today is a
        # trap: the substring order is what makes it work, not the words.
        stored = (by_title[title]["extensions"] or {}).get("default_groove")
        assert stored == "Funk groove"

    @pytest.mark.parametrize(
        "label,renders_as",
        [
            # Before the groove-name repair these were decided by their first word ("jazz" before "funk", "r&b"
            # before "ballad") and were wrong; groove_ids now reads a named phrase as a whole.
            ("Jazz Funk", "Funk groove"),
            ("Bebop", "Jazz swing"),
            ("R&B ballad", "Ballad"),
        ],
    )
    def test_descriptive_labels_now_resolve_to_their_own_family_after_the_groove_repair(self, label, renders_as):
        assert normalize_groove_label(label) == renders_as

    @pytest.mark.parametrize(
        "label,renders_as",
        [
            # Interim, pending a smooth_jazz groove. Nothing stored moves: Smooth Operator stores "Bossa nova".
            ("Smooth Jazz", "Pop groove"),
            ("Disco", "Pop groove"),          # no disco groove: the Pop fallback
            ("", "Pop groove"),
        ],
    )
    def test_the_labels_that_still_name_no_groove_of_their_own(self, label, renders_as):
        """Why these charts store canonical strings and never prose.

        If this ever fails, the groove-name mapping (groove_ids) has changed and every catalog groove string
        should be re-checked.
        """
        assert normalize_groove_label(label) == renders_as


class TestTheyDoNotSoundLikeOneAnother:
    def test_four_different_keys(self, by_title):
        keys = [by_title[t]["key"] for t in BATCH_D]
        assert len(set(keys)) == 4, keys

    def test_four_different_tempos_spread_across_a_real_range(self, by_title):
        bpms = sorted((by_title[t]["extensions"] or {}).get("default_bpm") for t in BATCH_D)
        assert len(set(bpms)) == 4, bpms
        assert bpms[-1] - bpms[0] >= 25, "tempos are too bunched: %s" % bpms

    def test_the_harmonic_rhythm_differs(self, by_title):
        """How long each chord lasts - the thing that makes these feel unalike.

        Measured as the mean run length of consecutive identical chords across
        the whole chart: September changes every bar, Chameleon sits on a
        two-bar vamp, Pick Up the Pieces mixes four-bar and two-bar cells, and
        Cantaloupe Island holds each chord for four bars. An earlier version of
        this test compared section length and distinct-chord count instead,
        which collided for two songs that do in fact feel quite different - the
        proxy was wrong, not the charts.
        """
        def mean_run(rec) -> float:
            runs: list[int] = []
            for chords in rec["sections"].values():
                run = 1
                for prev, cur in zip(chords, chords[1:]):
                    if cur == prev:
                        run += 1
                    else:
                        runs.append(run)
                        run = 1
                runs.append(run)
            return round(sum(runs) / len(runs), 2)

        rhythms = {t: mean_run(by_title[t]) for t in BATCH_D}
        assert len(set(rhythms.values())) == 4, (
            "two songs share a harmonic rhythm: %s" % rhythms
        )
        assert max(rhythms.values()) >= 2 * min(rhythms.values()), (
            "the spread is too narrow to be audible: %s" % rhythms
        )

    def test_each_song_declares_its_own_bpm(self, by_title):
        for t in BATCH_D:
            assert (by_title[t]["extensions"] or {}).get("default_bpm") == BATCH_D[t]["bpm"]


class TestPlayable:
    @pytest.mark.parametrize("title", sorted(BATCH_D))
    def test_every_chord_symbol_voices(self, by_title, title):
        rec = by_title[title]
        pools = [("sections", rec["sections"])] + list(rec["chart_versions"].items())
        for level, sections in pools:
            for section, chords in sections.items():
                for sym in chords:
                    assert chord_notes(sym), (
                        "%s / %s / %s: %r does not voice" % (title, level, section, sym)
                    )

    @pytest.mark.parametrize("title", sorted(BATCH_D))
    def test_three_practice_levels_each_with_every_section(self, by_title, title):
        rec = by_title[title]
        versions = rec["chart_versions"]
        assert set(versions) == {"Beginner", "Intermediate", "Advanced"}
        for level, sections in versions.items():
            assert set(sections) == set(rec["sections"]), (
                "%s / %s has different sections" % (title, level)
            )

    @pytest.mark.parametrize("title", sorted(BATCH_D))
    def test_every_section_has_whole_bars_and_the_order_is_complete(self, by_title, title):
        rec = by_title[title]
        order = rec.get("section_order") or []
        assert set(order) == set(rec["sections"]), (
            "%s: section_order does not cover the sections" % title
        )
        for section, chords in rec["sections"].items():
            assert len(chords) >= 4, "%s / %s is only %d bars" % (title, section, len(chords))

    @pytest.mark.parametrize("title", sorted(BATCH_D))
    def test_there_is_somewhere_to_improvise(self, by_title, title):
        rec = by_title[title]
        solo = [s for s in rec["sections"] if "solo" in s.lower()]
        assert solo, "%s has no solo section to practise over" % title
        for s in solo:
            assert len(rec["sections"][s]) >= 8, (
                "%s / %s is too short to blow over" % (title, s)
            )

    @pytest.mark.parametrize("title", sorted(BATCH_D))
    def test_meter_is_declared(self, by_title, title):
        assert (by_title[title]["extensions"] or {}).get("time_signature") == "4/4"


class TestHonesty:
    @pytest.mark.parametrize("title", sorted(BATCH_D))
    def test_the_notes_say_it_is_not_a_transcription(self, by_title, title):
        notes = (by_title[title]["extensions"] or {}).get("arrangement_notes") or ""
        assert "not a transcription" in notes.lower(), title

    @pytest.mark.parametrize("title", sorted(BATCH_D))
    def test_the_notes_separate_what_is_sourced_from_what_is_ours(self, by_title, title):
        notes = (by_title[title]["extensions"] or {}).get("arrangement_notes") or ""
        assert "**Ours:**" in notes, (
            "%s must mark which part of the chart is an arrangement decision" % title
        )
        assert "**Sourced" in notes or "**Harmonic anchor sourced" in notes, title

    @pytest.mark.parametrize("title", ["Pick Up the Pieces", "September"])
    def test_the_weaker_two_say_their_harmony_is_ours(self, by_title, title):
        """No bar-lined source existed for these, and the notes must admit it."""
        notes = ((by_title[title]["extensions"] or {}).get("arrangement_notes") or "").lower()
        assert "independent arrangement" in notes, title
        assert "confidence" in notes, title

    @pytest.mark.parametrize("title", ["Chameleon", "Cantaloupe Island"])
    def test_the_documented_two_say_so(self, by_title, title):
        notes = ((by_title[title]["extensions"] or {}).get("arrangement_notes") or "").lower()
        assert "high confidence" in notes, title

    @pytest.mark.parametrize("title", sorted(BATCH_D))
    def test_no_lyrics_are_reproduced(self, by_title, title):
        """Cues are structural practice directions, never quoted lyrics."""
        for cues in (by_title[title].get("lyric_cues") or {}).values():
            for cue in cues:
                assert len(cue) < 120, "%s: cue looks like quoted text: %r" % (title, cue)


class TestNothingElseMoved:
    def test_the_previous_expansion_is_untouched(self, by_title):
        # The 15-song expansion and the Holiday work must survive this batch.
        for title in ("White Christmas", "Jingle Bell Rock", "Songbird", "Shalom Aleichem"):
            assert title in by_title, "%s disappeared" % title

    def test_the_christmas_songs_keep_holiday(self, by_title):
        assert "Holiday" in song_genres(by_title["White Christmas"])

    def test_the_catalog_matches_the_shared_census(self, records):
        assert len(records) == EXPECTED_RECORD_COUNT
