"""Batch G: four jazz standards, four different forms.

The point of this batch sitting next to Batch F is that none of it is a blues,
including the one tune that is twelve bars long. Solar is twelve bars and is
*not* a blues, so it is filed under Jazz only - these tests pin that, because
adding a Blues membership would file it beside the nine blues and teach the
wrong thing.

Sourcing confidence genuinely differs inside this batch, so the honesty tests
differ per song rather than asserting one blanket phrase. Donna Lee is the weak
one: key and parentage are documented, bar-by-bar harmony is not, and the
record says so in those words.
"""

from __future__ import annotations

import pytest

from backing_audio import chord_notes, infer_groove_style
from chord_subdivisions import subdivisions
from song_catalog.catalog import (
    build_libraries,
    curated_song_records,
    search_records,
    song_genres,
)
from songs.picker_session import compose_browse_results
from songs.playback_defaults import default_groove_for_song, normalize_groove_label

from ._catalog_census import EXPECTED_RECORD_COUNT

BATCH_G = {
    "Georgia on My Mind": {
        "artist": "Hoagy Carmichael", "key": "F", "bpm": 80,
        "genres": ["Jazz", "Soul", "Blues"], "groove": "Ballad",
        "bars": {"A1": 8, "A2": 8, "Bridge": 8, "A3": 8, "Solo": 32},
    },
    "Donna Lee": {
        # Rebuilt 2026-12-08 on a published bar-by-bar grid of the Indiana
        # changes; 226 is the figure given for the 1947 Savoy recording.
        "artist": "Charlie Parker", "key": "Ab", "bpm": 226,
        "genres": ["Jazz"], "groove": "Jazz swing",
        "bars": {"A1": 8, "B": 8, "A2": 8, "C": 8, "Solo": 32},
    },
    "Solar": {
        "artist": "Miles Davis", "key": "Cm", "bpm": 152,
        "genres": ["Jazz"], "groove": "Jazz swing",
        "bars": {"Head": 12, "Solo": 24, "Out Head": 12},
    },
    "Song for My Father": {
        "artist": "Horace Silver", "key": "Fm", "bpm": 140,
        "genres": ["Jazz", "Latin"], "groove": "Bossa nova",
        "bars": {"A1": 8, "A2": 8, "B": 8, "Solo": 24},
    },
}

LEVELS = ("Beginner", "Intermediate", "Advanced")


@pytest.fixture(scope="module")
def records():
    return curated_song_records()


@pytest.fixture(scope="module")
def by_title(records):
    out: dict[str, dict] = {}
    for r in records:
        out.setdefault(r["title"], r)
    return out


def all_chords(rec, level: str) -> set[str]:
    out: set[str] = set()
    for bars in rec["chart_versions"][level].values():
        for token in bars:
            out.update(subdivisions(token))
    return out


class TestTheSongsExistExactlyOnce:
    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_present_with_the_expected_artist(self, records, title):
        hits = [r for r in records if r["title"] == title]
        assert len(hits) == 1, f"{title}: {len(hits)} records"
        assert hits[0]["artist"] == BATCH_G[title]["artist"]

    def test_no_duplicate_title_artist_pairs_anywhere(self, records):
        pairs = [(r["title"], r["artist"]) for r in records]
        assert sorted({p for p in pairs if pairs.count(p) > 1}) == []


class TestGenres:
    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_memberships_in_order(self, by_title, title):
        assert song_genres(by_title[title]) == BATCH_G[title]["genres"]

    def test_solar_is_twelve_bars_and_not_filed_as_blues(self, by_title):
        rec = by_title["Solar"]
        assert len(rec["sections"]["Head"]) == 12
        assert "Blues" not in song_genres(rec), (
            "twelve bars is not the same thing as a blues"
        )

    def test_georgia_reaches_three_genres_from_one_record(self, records):
        hits = [r for r in records if r["title"] == "Georgia on My Mind"]
        assert len(hits) == 1
        for genre in ("Jazz", "Soul", "Blues"):
            assert genre in song_genres(hits[0])


class TestTheLatinGenreNowExists:
    """Song for My Father is the first record to carry it."""

    def test_latin_appears_in_the_genre_list(self, records):
        _library, _picker, genres, _recs = build_libraries(records)
        assert "Latin" in genres

    def test_latin_filtering_finds_it(self, records):
        found = {r["title"] for r in search_records(records, "", genre="Latin")}
        assert "Song for My Father" in found

    def test_the_real_browse_filter_finds_it(self, records):
        result = compose_browse_results(
            records,
            query="",
            genres=["Latin"],
            favorite_pick_keys=set(),
            favorites_enabled=False,
            pick_key_for_record=lambda rec: (rec["title"], rec["artist"]),
            excluded_pick_keys=set(),
        )
        rows = result["records"] if isinstance(result, dict) else result
        assert "Song for My Father" in {r["title"] for r in rows}

    def test_it_keeps_its_jazz_membership_too(self, records):
        jazz = {r["title"] for r in search_records(records, "", genre="Jazz")}
        assert "Song for My Father" in jazz

    def test_latin_has_a_visual_style_so_the_pill_renders(self):
        from practice_studio import genre_visual_style

        style = genre_visual_style("Latin")
        assert style["label"] == "Latin"
        assert style["emoji"] and style["gradient"] and style["accent"]
        # Not the generic fallback.
        assert style["emoji"] != "🎵"


class TestFourDifferentForms:
    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_bar_counts_per_section(self, by_title, title):
        rec = by_title[title]
        assert {s: len(c) for s, c in rec["sections"].items()} == BATCH_G[title]["bars"]

    def test_the_four_forms_are_genuinely_different_shapes(self, by_title):
        """Not merely different totals - different section shapes.

        Length alone would not prove it: Georgia and Donna Lee are both 32
        bars, and Solar's head plus out-head is 24 like Song for My Father.
        AABA, ABAC, 12-bar and AAB is the actual claim.
        """
        # Bar counts cannot tell AABA from ABAC - both are four 8-bar
        # sections. What separates them is which sections repeat, so that is
        # what gets asserted.
        def repeat_pattern(title: str) -> tuple[int, ...]:
            rec = by_title[title]
            grids = [tuple(c) for s, c in rec["sections"].items() if s != "Solo"]
            seen: dict[tuple, int] = {}
            out = []
            for grid in grids:
                out.append(seen.setdefault(grid, len(seen)))
            return tuple(out)

        patterns = {t: repeat_pattern(t) for t in BATCH_G}
        assert patterns["Georgia on My Mind"] == (0, 1, 2, 1), (
            "AABA: the last A should repeat the second A exactly"
        )
        assert patterns["Donna Lee"] == (0, 1, 2, 3), (
            "ABAC: four distinct 8-bar grids, which is what makes it not AABA"
        )
        assert patterns["Song for My Father"] == (0, 0, 1), "AAB"
        assert patterns["Solar"] == (0, 0), "12-bar head and out head"
        assert len(set(patterns.values())) == 4, patterns
        # And the opening must actually MOVE. The defect that prompted the
        # rebuild was four bars of Abmaj7 inside the first eight.
        a1 = by_title["Donna Lee"]["sections"]["A1"]
        assert a1[:4] == ["Abmaj7", "F7", "Bb7", "Bb7"], a1[:4]
        assert a1.count("Abmaj7") <= 2, a1
        described = {
            t: (by_title[t]["extensions"] or {})["form"].split(";")[0].strip()
            for t in BATCH_G
        }
        assert len(set(described.values())) == 4, described

    def test_four_distinct_tempos_and_three_grooves(self, by_title):
        bpms = [(by_title[t]["extensions"] or {})["default_bpm"] for t in BATCH_G]
        assert sorted(bpms) == sorted(set(bpms))
        assert min(bpms) == 80 and max(bpms) == 226
        assert len({BATCH_G[t]["groove"] for t in BATCH_G}) == 3

    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_rendered_groove_matches_the_intent(self, by_title, title):
        rec = by_title[title]
        assert default_groove_for_song(rec, infer_fn=infer_groove_style) == BATCH_G[title]["groove"]

    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_stored_groove_label_is_canonical(self, by_title, title):
        stored = (by_title[title]["extensions"] or {}).get("default_groove")
        assert stored and normalize_groove_label(stored) == stored


class TestPlayable:
    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_every_chord_in_every_bar_voices(self, by_title, title):
        rec = by_title[title]
        levels = dict(rec["chart_versions"])
        levels["(record sections)"] = rec["sections"]
        bad = []
        for level, sections in levels.items():
            for section, bars in sections.items():
                for token in bars:
                    for symbol in subdivisions(token):
                        try:
                            if not chord_notes(symbol):
                                bad.append((level, section, token, symbol, "empty"))
                        except Exception as exc:  # pragma: no cover - diagnostic
                            bad.append((level, section, token, symbol, repr(exc)))
        assert bad == []

    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_three_levels_with_matching_shapes(self, by_title, title):
        rec = by_title[title]
        assert sorted(rec["chart_versions"]) == ["Advanced", "Beginner", "Intermediate"]
        shape = {s: len(c) for s, c in rec["sections"].items()}
        for level, sections in rec["chart_versions"].items():
            assert {s: len(c) for s, c in sections.items()} == shape, f"{title}/{level}"

    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_the_solo_chorus_is_a_full_form(self, by_title, title):
        rec = by_title[title]
        head_bars = sum(
            len(c) for s, c in rec["sections"].items() if s != "Solo" and s != "Out Head"
        )
        solo = len(rec["sections"]["Solo"])
        assert solo in (head_bars, head_bars * 2), (
            f"{title}: solo is {solo} bars against a {head_bars}-bar form"
        )

    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_beginner_is_plain_and_one_chord_per_bar(self, by_title, title):
        beginner = all_chords(by_title[title], "Beginner")
        assert not [c for c in beginner if any(x in c for x in ("9", "11", "13", "maj7", "m7b5"))], beginner
        for bars in by_title[title]["chart_versions"]["Beginner"].values():
            assert not [b for b in bars if "|" in b]

    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_advanced_is_richer_than_intermediate(self, by_title, title):
        inter = all_chords(by_title[title], "Intermediate")
        adv = all_chords(by_title[title], "Advanced")
        assert adv != inter
        assert [c for c in adv if any(x in c for x in ("9", "11", "13"))]

    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_section_order_covers_every_section(self, by_title, title):
        rec = by_title[title]
        assert set(rec.get("section_order") or []) == set(rec["sections"])


class TestHonesty:
    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_declares_itself_an_arrangement(self, by_title, title):
        notes = (by_title[title]["extensions"] or {}).get("arrangement_notes") or ""
        assert "practice arrangement, not a transcription" in notes

    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_says_what_is_sourced_and_what_is_ours(self, by_title, title):
        notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
        assert "**Sourced" in notes
        assert "**Ours" in notes

    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_names_the_composer(self, by_title, title):
        assert (by_title[title].get("composer") or "").strip()

    def test_the_two_well_sourced_tunes_claim_high_confidence(self, by_title):
        for title in ("Solar", "Song for My Father"):
            notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
            assert "high confidence" in notes, title

    def test_donna_lee_now_cites_its_harmony_and_its_open_questions(self, by_title):
        """It used to carry the weakest sourcing in the batch - no citable
        bar-by-bar chart at all. A published grid of the Indiana changes was
        located, so the harmony is sourced now and what stays open is named.
        """
        notes = (by_title["Donna Lee"]["extensions"] or {})["arrangement_notes"]
        assert "high confidence" not in notes
        assert "**Sourced:**" in notes and "Indiana" in notes
        assert "could not obtain a citable bar-by-bar chart" not in notes
        assert "bar 8" in notes and "D7" in notes, "name the disputed bar"
        assert "bar 28" in notes
        assert "Corrected 2026-12-08" in notes, (
            "a chart that was rebuilt should say so in the record"
        )

    def test_georgia_discloses_that_the_key_is_unsettled(self, by_title):
        notes = (by_title["Georgia on My Mind"]["extensions"] or {})["arrangement_notes"]
        assert "not settled in the sources" in notes
        assert "F, D and G" in notes, "the alternative keys must be named"

    def test_contested_authorship_is_recorded_not_flattened(self, by_title):
        donna = by_title["Donna Lee"]
        assert "Miles Davis" in (donna["composer"] or "")
        solar = by_title["Solar"]
        assert "Chuck Wayne" in (solar["composer"] or "")
        notes = (solar["extensions"] or {})["arrangement_notes"]
        assert "contested" in notes

    def test_solars_jazz_only_filing_is_explained(self, by_title):
        notes = (by_title["Solar"]["extensions"] or {})["arrangement_notes"]
        assert "not Blues" in notes

    def test_what_was_left_out_is_stated(self, by_title):
        father = (by_title["Song for My Father"]["extensions"] or {})["arrangement_notes"]
        assert "Not reproduced" in father
        assert "fourths" in father, "the omitted reharmonisation should be named"
        georgia = (by_title["Georgia on My Mind"]["extensions"] or {})["arrangement_notes"]
        assert "verse that sits outside the refrain is not included" in georgia

    @pytest.mark.parametrize("title", sorted(BATCH_G))
    def test_cues_describe_rather_than_quote(self, by_title, title):
        cues = by_title[title].get("lyric_cues") or {}
        assert cues
        for section, lines in cues.items():
            for line in lines:
                assert '"' not in line and "“" not in line, f"{title}/{section}"


class TestNothingElseMoved:
    def test_catalog_size_and_uniqueness(self, records):
        assert len(records) == EXPECTED_RECORD_COUNT
        assert len({(r["title"], r["artist"]) for r in records}) == EXPECTED_RECORD_COUNT

    def test_earlier_batches_are_still_present(self, by_title):
        for title in ("Chameleon", "Sir Duke", "Blues for Alice", "Equinox",
                      "Careless Whisper", "White Christmas"):
            assert title in by_title, f"{title} disappeared"

    def test_the_nine_jazz_blues_still_carry_both_genres(self, records):
        for title in ("Blues for Alice", "Freddie Freeloader", "Equinox"):
            rec = next(r for r in records if r["title"] == title)
            assert song_genres(rec) == ["Jazz", "Blues"]
