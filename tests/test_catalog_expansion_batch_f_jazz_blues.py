"""Batch F: nine jazz blues that must not collapse into one 12-bar grid.

The brief's requirement was explicit - do not assign the same generic 12-bar
progression to all nine, and preserve each composition's distinctive harmonic
identity. The interesting tests here are therefore comparative: that all nine
grids differ *from each other* at every tier, and that each tune's identifying
chord is still present at the Advanced tier, where the reflex is to "improve"
it away. Freddie Freeloader's bar-11 Ab7 and the Bird-blues chain are the two
that would go first.

Bars that hold two chords use the engine's subdivision token ("Am7|D7"), so
chord validation has to go through ``chord_subdivisions`` rather than feed the
raw token to ``chord_notes``.
"""

from __future__ import annotations

import pytest

from backing_audio import chord_notes, infer_groove_style
from chord_subdivisions import is_subdivided_bar, subdivisions
from song_catalog.catalog import curated_song_records, song_genres
from songs.playback_defaults import default_groove_for_song, normalize_groove_label

from ._catalog_census import EXPECTED_RECORD_COUNT

BATCH_F = {
    "C Jam Blues": {"artist": "Duke Ellington", "key": "C", "bpm": 168, "groove": "Jazz swing"},
    "Now's the Time": {"artist": "Charlie Parker", "key": "F", "bpm": 144, "groove": "Jazz swing"},
    "Billie's Bounce": {"artist": "Charlie Parker", "key": "F", "bpm": 176, "groove": "Jazz swing"},
    "Au Privave": {"artist": "Charlie Parker", "key": "F", "bpm": 184, "groove": "Jazz swing"},
    "Blues for Alice": {"artist": "Charlie Parker", "key": "F", "bpm": 200, "groove": "Jazz swing"},
    "Blue Monk": {"artist": "Thelonious Monk", "key": "Bb", "bpm": 108, "groove": "Blues groove"},
    "Straight, No Chaser": {"artist": "Thelonious Monk", "key": "Bb", "bpm": 152, "groove": "Jazz swing"},
    "Freddie Freeloader": {"artist": "Miles Davis", "key": "Bb", "bpm": 132, "groove": "Blues groove"},
    "Equinox": {"artist": "John Coltrane", "key": "C#m", "bpm": 64, "groove": "Blues groove"},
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


def head(rec, level: str) -> tuple[str, ...]:
    return tuple(rec["chart_versions"][level]["Head"])


def chords_in(rec, level: str) -> set[str]:
    out: set[str] = set()
    for token in rec["chart_versions"][level]["Head"]:
        out.update(subdivisions(token))
    return out


class TestTheSongsExistExactlyOnce:
    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_present_with_the_expected_artist(self, records, title):
        hits = [r for r in records if r["title"] == title]
        assert len(hits) == 1, f"{title}: {len(hits)} records"
        assert hits[0]["artist"] == BATCH_F[title]["artist"]

    def test_bags_groove_was_not_added(self, records):
        """The brief said not to add it."""
        titles = {r["title"].casefold() for r in records}
        assert not [t for t in titles if "bags" in t and "groove" in t]

    def test_no_duplicate_title_artist_pairs_anywhere(self, records):
        pairs = [(r["title"], r["artist"]) for r in records]
        assert sorted({p for p in pairs if pairs.count(p) > 1}) == []


class TestGenres:
    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_jazz_primary_blues_secondary(self, by_title, title):
        rec = by_title[title]
        assert rec["genre"] == "Jazz"
        assert song_genres(rec) == ["Jazz", "Blues"]

    def test_they_reach_the_blues_genre_without_leaving_jazz(self, records):
        """A second membership, not a second record, and not a genre swap."""
        jazz = {r["title"] for r in records if "Jazz" in song_genres(r)}
        blues = {r["title"] for r in records if "Blues" in song_genres(r)}
        for title in BATCH_F:
            assert title in jazz and title in blues


class TestNoTwoAreTheSameTune:
    @pytest.mark.parametrize("level", LEVELS)
    def test_all_nine_grids_differ(self, by_title, level):
        grids = {title: head(by_title[title], level) for title in BATCH_F}
        collisions = [
            (a, b)
            for a in grids for b in grids
            if a < b and grids[a] == grids[b]
        ]
        assert collisions == [], f"{level}: identical grids {collisions}"

    @pytest.mark.parametrize("level", LEVELS)
    def test_every_grid_is_twelve_bars(self, by_title, level):
        for title in BATCH_F:
            assert len(head(by_title[title], level)) == 12, title

    def test_nine_distinct_tempos(self, by_title):
        bpms = [(by_title[t]["extensions"] or {})["default_bpm"] for t in BATCH_F]
        assert sorted(bpms) == sorted(set(bpms))
        assert min(bpms) <= 70 and max(bpms) >= 195

    def test_the_grooves_are_split_not_uniform(self, by_title):
        grooves = {
            t: default_groove_for_song(by_title[t], infer_fn=infer_groove_style)
            for t in BATCH_F
        }
        assert set(grooves.values()) == {"Jazz swing", "Blues groove"}
        assert len([g for g in grooves.values() if g == "Blues groove"]) == 3

    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_rendered_groove_matches_the_intent(self, by_title, title):
        rec = by_title[title]
        assert default_groove_for_song(rec, infer_fn=infer_groove_style) == BATCH_F[title]["groove"]

    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_stored_groove_label_is_canonical(self, by_title, title):
        stored = (by_title[title]["extensions"] or {}).get("default_groove")
        assert stored and normalize_groove_label(stored) == stored

    def test_jazz_blues_as_a_label_would_have_rendered_as_swing(self):
        """Why "Blues groove" is written out for the three blues-feel tunes."""
        assert normalize_groove_label("Jazz Blues") == "Jazz swing"
        assert normalize_groove_label("Minor Blues") == "Blues groove"


class TestEachTuneKeepsItsIdentity:
    """The identifying harmony must survive every tier, Advanced included."""

    def test_freddie_freeloader_bar_11_is_still_ab7(self, by_title):
        rec = by_title["Freddie Freeloader"]
        for level in LEVELS:
            bar11 = head(rec, level)[10]
            assert "Ab" in bar11, f"{level}: bar 11 is {bar11!r}, not an Ab7"
            assert not is_subdivided_bar(bar11), (
                f"{level}: bar 11 was split into a turnaround, which deletes the tune"
            )

    def test_blues_for_alice_keeps_the_descending_chain(self, by_title):
        rec = by_title["Blues for Alice"]
        # Intermediate and Advanced: eight bars carry two chords each.
        for level in ("Intermediate", "Advanced"):
            split = [b for b in head(rec, level) if is_subdivided_bar(b)]
            assert len(split) >= 7, f"{level}: only {len(split)} subdivided bars"
        # The tonic is major, which is what makes it a Bird blues.
        assert head(rec, "Intermediate")[0].startswith("Fmaj")
        assert head(rec, "Advanced")[0].startswith("Fmaj")
        # Beginner keeps the chain as one chord per bar instead of deleting it.
        beginner = head(rec, "Beginner")
        assert not any(is_subdivided_bar(b) for b in beginner)
        for dominant in ("A7", "G7", "Eb7", "D7", "Db7"):
            assert dominant in beginner, f"Beginner lost {dominant} from the chain"

    def test_equinox_is_the_only_minor_blues(self, by_title):
        minor = [t for t in BATCH_F if by_title[t]["key"].endswith("m")]
        assert minor == ["Equinox"]
        rec = by_title["Equinox"]
        assert rec["key"] == "C#m"
        for level in LEVELS:
            grid = head(rec, level)
            assert all("C#m" in c for c in grid[:4]), "the first four bars are all i"
            assert all("F#m" in c for c in grid[4:6]), "bars 5-6 are iv"

    def test_au_privave_has_the_bar_11_ii_v_that_billies_bounce_does_not(self, by_title):
        for level in ("Intermediate", "Advanced"):
            au = head(by_title["Au Privave"], level)[10]
            billie = head(by_title["Billie's Bounce"], level)[10]
            assert is_subdivided_bar(au) and subdivisions(au)[0].startswith("Am7"), au
            assert au != billie, f"{level}: the two F blues are not distinguished"

    def test_billies_bounce_has_a_bare_vi7_in_bar_8(self, by_title):
        for level in ("Intermediate", "Advanced"):
            bar8 = head(by_title["Billie's Bounce"], level)[7]
            assert bar8.startswith("D7"), bar8
            assert not is_subdivided_bar(bar8), "the bare D7 is the feature"

    def test_nows_the_time_stays_free_of_the_chromatic_detours(self, by_title):
        """Its identity is that it does *not* have them."""
        grid = head(by_title["Now's the Time"], "Intermediate")
        assert grid[7] == "F7", "bar 8 should not borrow a VI7 here"
        assert grid[3] == "F7", "bar 4 should not take a ii-V at this tier"

    def test_blue_monk_has_the_minor_iv_straight_no_chaser_does_not(self, by_title):
        monk = head(by_title["Blue Monk"], "Intermediate")
        chaser = head(by_title["Straight, No Chaser"], "Intermediate")
        assert monk[5] == "Ebm7", monk[5]
        assert chaser[5] == "Eb7", chaser[5]
        assert monk[7] == "G7" and chaser[7] == "Bb7"

    def test_c_jam_blues_is_left_plain_at_the_lower_tiers(self, by_title):
        rec = by_title["C Jam Blues"]
        for level in ("Beginner", "Intermediate"):
            grid = head(rec, level)
            assert not any(is_subdivided_bar(b) for b in grid), (
                f"{level}: the plainest blues in the batch was dressed up"
            )

    def test_advanced_adds_harmony_rather_than_removing_it(self, by_title):
        """Advanced must be richer than Intermediate, not merely different."""
        for title in BATCH_F:
            rec = by_title[title]
            inter = chords_in(rec, "Intermediate")
            adv = chords_in(rec, "Advanced")
            assert adv != inter, f"{title}: Advanced is identical to Intermediate"
            extended = [c for c in adv if any(x in c for x in ("9", "11", "13"))]
            assert extended, f"{title}: Advanced adds no extended harmony"


class TestPlayable:
    @pytest.mark.parametrize("title", sorted(BATCH_F))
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

    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_three_levels_with_matching_shapes(self, by_title, title):
        rec = by_title[title]
        assert sorted(rec["chart_versions"]) == ["Advanced", "Beginner", "Intermediate"]
        shape = {s: len(c) for s, c in rec["sections"].items()}
        for level, sections in rec["chart_versions"].items():
            assert {s: len(c) for s, c in sections.items()} == shape, f"{title}/{level}"

    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_the_solo_is_two_full_choruses(self, by_title, title):
        rec = by_title[title]
        assert len(rec["sections"]["Solo"]) == 24
        assert rec["sections"]["Solo"] == rec["sections"]["Head"] * 2

    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_beginner_avoids_extended_harmony(self, by_title, title):
        beginner = chords_in(by_title[title], "Beginner")
        assert not [c for c in beginner if any(x in c for x in ("9", "11", "13", "maj7", "m7b5"))], beginner

    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_beginner_holds_one_chord_per_bar(self, by_title, title):
        """A reading tier should not ask for two chords in a bar."""
        assert not [b for b in head(by_title[title], "Beginner") if is_subdivided_bar(b)]

    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_section_order_covers_every_section(self, by_title, title):
        rec = by_title[title]
        assert rec.get("section_order") == ["Head", "Solo", "Out Head"]
        assert set(rec["section_order"]) == set(rec["sections"])


class TestHonesty:
    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_declares_itself_an_arrangement(self, by_title, title):
        notes = (by_title[title]["extensions"] or {}).get("arrangement_notes") or ""
        assert "practice arrangement, not a transcription" in notes

    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_separates_sourced_facts_from_our_own_work(self, by_title, title):
        notes = (by_title[title]["extensions"] or {}).get("arrangement_notes") or ""
        assert "**Sourced and high confidence:**" in notes
        assert "**Ours:**" in notes

    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_the_tempo_is_claimed_as_ours_not_as_a_fact(self, by_title, title):
        """Jazz blues tempos are performer choices; none is sourced."""
        notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
        assert "practice tempo" in notes, title

    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_says_the_melody_is_not_reproduced(self, by_title, title):
        notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
        assert "melody is not reproduced" in notes

    @pytest.mark.parametrize("title", sorted(BATCH_F))
    def test_names_the_composer(self, by_title, title):
        assert (by_title[title].get("composer") or "").strip()

    def test_every_blues_groove_tune_explains_the_choice(self, by_title):
        for title in ("Blue Monk", "Freddie Freeloader", "Equinox"):
            notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
            assert "Groove note" in notes, title

    def test_the_two_genuine_engine_gaps_are_named_as_gaps(self, by_title):
        """Blue Monk wants brushes and Equinox wants a slow 12/8; neither
        exists. Freddie Freeloader is deliberately not in this list - Blues
        groove is an honest fit there, and claiming a gap would be padding."""
        for title in ("Blue Monk", "Equinox"):
            notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
            assert "engine has no" in notes, title
        freddie = (by_title["Freddie Freeloader"]["extensions"] or {})["arrangement_notes"]
        assert "engine has no" not in freddie

    def test_the_tier_decisions_that_could_look_wrong_are_explained(self, by_title):
        alice = (by_title["Blues for Alice"]["extensions"] or {})["arrangement_notes"]
        assert "deliberate tier decision" in alice
        freddie = (by_title["Freddie Freeloader"]["extensions"] or {})["arrangement_notes"]
        assert "deliberate tier decision" in freddie

    def test_the_two_bb_monk_tunes_explain_how_they_differ(self, by_title):
        chaser = (by_title["Straight, No Chaser"]["extensions"] or {})["arrangement_notes"]
        assert "Why it differs from Blue Monk" in chaser


class TestNothingElseMoved:
    def test_catalog_size_and_uniqueness(self, records):
        assert len(records) == EXPECTED_RECORD_COUNT
        assert len({(r["title"], r["artist"]) for r in records}) == EXPECTED_RECORD_COUNT

    def test_earlier_batches_are_still_present(self, by_title):
        for title in ("Chameleon", "September", "Sir Duke", "Un-Break My Heart",
                      "Careless Whisper", "White Christmas"):
            assert title in by_title, f"{title} disappeared"
