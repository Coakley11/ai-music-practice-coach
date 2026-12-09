"""Batch E: soul/R&B and pop ballads.

Two things here are easy to get wrong and are therefore pinned.

The first is the groove. ``default_groove_for_song`` falls back to a *genre*
map when no explicit groove is stored - genre ``Soul`` becomes **Funk groove**
(unchanged by the groove-name repair). So a soul ballad with no stored groove
would be played as funk. Every song in this batch therefore stores a canonical
string, and these tests assert the *rendered* groove through
``default_groove_for_song``, not the stored text.

The second is Careless Whisper. The brief asked for a second genre membership
on a song that already exists, which must not become a second record. These
tests pin that the record count went up by exactly the number of new songs, and
that Careless Whisper's own chart is untouched by the genre change.
"""

from __future__ import annotations

import pytest

from backing_audio import chord_notes, infer_groove_style
from music_theory import transpose_chord
from song_catalog.catalog import curated_song_records, song_genres
from songs.playback_defaults import default_groove_for_song, normalize_groove_label

from ._catalog_census import EXPECTED_RECORD_COUNT

# title -> artist, key, bpm, genres in order, rendered groove
BATCH_E = {
    "Sir Duke": {
        "artist": "Stevie Wonder", "key": "B", "bpm": 108,
        "genres": ["Soul", "Funk", "Pop"], "groove": "Funk groove",
    },
    "Stand by Me": {
        "artist": "Ben E. King", "key": "A", "bpm": 118,
        "genres": ["Soul", "Pop"], "groove": "Pop groove",
    },
    "My Girl": {
        "artist": "The Temptations", "key": "C", "bpm": 105,
        "genres": ["Soul", "Pop"], "groove": "Pop groove",
    },
    "Smooth Operator": {
        "artist": "Sade", "key": "Am", "bpm": 119,
        "genres": ["Soul", "Pop", "Jazz"], "groove": "Bossa nova",
    },
    "I Will Always Love You": {
        "artist": "Whitney Houston", "key": "A", "bpm": 67,
        "genres": ["Pop", "Soul"], "groove": "Ballad",
    },
    "Human Nature": {
        "artist": "Michael Jackson", "key": "D", "bpm": 92,
        "genres": ["Pop", "Soul"], "groove": "Pop groove",
    },
    "Un-Break My Heart": {
        "artist": "Toni Braxton", "key": "Bm", "bpm": 110,
        "genres": ["Pop", "Soul"], "groove": "Ballad",
    },
}

# The one existing record that gains a genre instead of being duplicated.
EXISTING_GENRE_ADD = {"Careless Whisper": {"artist": "George Michael", "add": "Soul"}}


@pytest.fixture(scope="module")
def records():
    return curated_song_records()


@pytest.fixture(scope="module")
def by_title(records):
    out: dict[str, dict] = {}
    for r in records:
        out.setdefault(r["title"], r)
    return out


def _all_level_sections(rec) -> dict[str, dict[str, list[str]]]:
    levels = dict(rec.get("chart_versions") or {})
    levels["(record sections)"] = rec["sections"]
    return levels


class TestTheSongsExistExactlyOnce:
    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_present_with_the_expected_artist(self, records, title):
        hits = [r for r in records if r["title"] == title]
        assert len(hits) == 1, f"{title}: {len(hits)} records"
        assert hits[0]["artist"] == BATCH_E[title]["artist"]

    @pytest.mark.parametrize("title", sorted(EXISTING_GENRE_ADD))
    def test_the_existing_song_was_not_duplicated(self, records, title):
        hits = [r for r in records if r["title"] == title]
        assert len(hits) == 1, (
            f"{title} must gain a genre, not a second record - found {len(hits)}"
        )

    def test_no_duplicate_title_artist_pairs_anywhere(self, records):
        pairs = [(r["title"], r["artist"]) for r in records]
        dupes = sorted({p for p in pairs if pairs.count(p) > 1})
        assert dupes == []


class TestGenres:
    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_genre_memberships_in_order(self, by_title, title):
        assert song_genres(by_title[title]) == BATCH_E[title]["genres"]

    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_primary_genre_is_the_first_membership(self, by_title, title):
        rec = by_title[title]
        assert rec["genre"] == BATCH_E[title]["genres"][0]

    def test_careless_whisper_kept_pop_and_gained_soul(self, by_title):
        genres = song_genres(by_title["Careless Whisper"])
        assert genres[0] == "Pop", "the primary genre must not change"
        assert "Soul" in genres

    def test_the_batch_uses_the_existing_soul_genre_key(self, records):
        """No new genre key: "Soul/R&B" is a display label, not a genre."""
        keys = {g for r in records for g in song_genres(r)}
        assert "Soul" in keys
        assert "Soul/R&B" not in keys
        assert "R&B" not in keys


class TestTheGrooveThatActuallyRenders:
    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_rendered_groove_matches_the_intent(self, by_title, title):
        rec = by_title[title]
        assert default_groove_for_song(rec, infer_fn=infer_groove_style) == BATCH_E[title]["groove"]

    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_stored_label_is_already_canonical(self, by_title, title):
        stored = (by_title[title]["extensions"] or {}).get("default_groove")
        assert stored, f"{title} stores no groove, so the genre map would decide"
        assert normalize_groove_label(stored) == stored

    @pytest.mark.parametrize("label,renders_as", [
        # Before the groove-name repair "r&b" / "soul" were tested before "ballad" (both played Funk); groove_ids
        # now reads the named phrase as a whole.
        ("R&B ballad", "Ballad"),
        ("Soul ballad", "Ballad"),
    ])
    def test_descriptive_labels_now_resolve_to_their_own_family_after_the_groove_repair(self, label, renders_as):
        assert normalize_groove_label(label) == renders_as

    @pytest.mark.parametrize("label,renders_as", [
        ("Motown / Soul", "Funk groove"),   # "soul" -> the Funk groove: no soul groove of its own
        # Interim, pending a smooth_jazz groove (was Jazz swing, wrong for Sade). Nothing stored moves: Smooth
        # Operator stores "Bossa nova".
        ("Smooth Jazz", "Pop groove"),
        ("Quiet Storm", "Pop groove"),      # unmatched -> Pop fallback
        ("", "Pop groove"),
    ])
    def test_the_labels_that_still_name_no_groove_of_their_own(self, label, renders_as):
        assert normalize_groove_label(label) == renders_as

    def test_a_soul_song_with_no_stored_groove_would_be_played_as_funk(self):
        """Why every ballad in this batch stores its groove explicitly."""
        bare = {"title": "x", "artist": "y", "genre": "Soul", "key": "A",
                "sections": {"A": ["A"]}, "extensions": {}}
        assert default_groove_for_song(bare, infer_fn=infer_groove_style) == "Funk groove"


class TestTheyDoNotSoundLikeOneAnother:
    def test_seven_distinct_tempos(self, by_title):
        bpms = [(by_title[t]["extensions"] or {}).get("default_bpm") for t in BATCH_E]
        assert sorted(bpms) == sorted(set(bpms)), f"repeated tempo: {bpms}"

    def test_the_tempo_range_is_wide(self, by_title):
        bpms = [(by_title[t]["extensions"] or {}).get("default_bpm") for t in BATCH_E]
        assert min(bpms) <= 70 and max(bpms) >= 115

    def test_at_least_four_different_grooves(self):
        assert len({v["groove"] for v in BATCH_E.values()}) >= 4

    def test_six_different_tonics(self, by_title):
        keys = {by_title[t]["key"] for t in BATCH_E}
        assert len(keys) >= 6, keys

    def test_both_major_and_minor_keys(self, by_title):
        keys = [by_title[t]["key"] for t in BATCH_E]
        assert any(k.endswith("m") for k in keys)
        assert any(not k.endswith("m") for k in keys)


class TestPlayable:
    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_every_chord_at_every_level_voices(self, by_title, title):
        bad = []
        for level, sections in _all_level_sections(by_title[title]).items():
            for section, chords in sections.items():
                for symbol in chords:
                    try:
                        if not chord_notes(symbol):
                            bad.append((level, section, symbol, "empty"))
                    except Exception as exc:  # pragma: no cover - diagnostic
                        bad.append((level, section, symbol, repr(exc)))
        assert bad == []

    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_three_complete_levels_with_the_same_sections(self, by_title, title):
        rec = by_title[title]
        versions = rec.get("chart_versions") or {}
        assert sorted(versions) == ["Advanced", "Beginner", "Intermediate"]
        wanted = set(rec["sections"])
        for level, sections in versions.items():
            assert set(sections) == wanted, f"{title}/{level} section mismatch"

    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_bar_counts_agree_across_levels(self, by_title, title):
        rec = by_title[title]
        shape = {s: len(c) for s, c in rec["sections"].items()}
        for level, sections in (rec.get("chart_versions") or {}).items():
            assert {s: len(c) for s, c in sections.items()} == shape, f"{title}/{level}"

    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_beginner_is_simpler_than_advanced(self, by_title, title):
        rec = by_title[title]
        versions = rec["chart_versions"]
        beg = {c for s in versions["Beginner"].values() for c in s}
        adv = {c for s in versions["Advanced"].values() for c in s}
        assert beg != adv, f"{title}: Beginner and Advanced are identical"
        # Beginner avoids extended harmony entirely.
        assert not [c for c in beg if any(x in c for x in ("9", "11", "13", "maj7"))], beg

    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_has_an_instrumental_section_worth_looping(self, by_title, title):
        rec = by_title[title]
        solo = [s for s in rec["sections"] if any(
            w in s.lower() for w in ("solo", "interlude", "break")
        )]
        assert solo, f"{title} has no instrumental section: {list(rec['sections'])}"
        assert max(len(rec["sections"][s]) for s in solo) >= 8

    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_section_order_covers_every_section(self, by_title, title):
        rec = by_title[title]
        assert set(rec.get("section_order") or []) == set(rec["sections"])


class TestWindTransposition:
    """The practice focus is saxophones, clarinet and flute."""

    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_concert_key_transposes_for_bflat_and_eflat_instruments(self, by_title, title):
        key = by_title[title]["key"]
        root = key[:-1] if key.endswith("m") else key
        minor = "m" if key.endswith("m") else ""
        bflat = transpose_chord(root, 2)
        eflat = transpose_chord(root, 9)
        assert bflat and eflat and bflat != root
        assert f"{bflat}{minor}" and f"{eflat}{minor}"


class TestHonesty:
    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_declares_itself_an_arrangement(self, by_title, title):
        notes = (by_title[title]["extensions"] or {}).get("arrangement_notes") or ""
        assert "practice arrangement, not a transcription" in notes

    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_separates_sourced_facts_from_our_own_work(self, by_title, title):
        notes = (by_title[title]["extensions"] or {}).get("arrangement_notes") or ""
        assert "**Sourced" in notes, f"{title} claims nothing as sourced"
        assert "**Ours:**" in notes, f"{title} does not say what is ours"

    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_names_the_writer(self, by_title, title):
        assert (by_title[title].get("composer") or "").strip()

    def test_disputed_facts_are_disclosed_not_hidden(self, by_title):
        """Where the sources disagreed, the note has to say so."""
        sade = (by_title["Smooth Operator"]["extensions"] or {})["arrangement_notes"]
        assert "disputed" in sade.lower()
        assert "D minor" in sade, "the rejected alternative key must be named"
        braxton = (by_title["Un-Break My Heart"]["extensions"] or {})["arrangement_notes"]
        assert "disagree" in braxton.lower()

    def test_omissions_are_stated(self, by_title):
        """Two songs are commonly remembered with a modulation we cannot cite."""
        for title in ("My Girl", "I Will Always Love You"):
            notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
            assert "Deliberately omitted" in notes, title

    def test_groove_and_feel_limitations_are_documented(self, by_title):
        sade = (by_title["Smooth Operator"]["extensions"] or {})["arrangement_notes"]
        assert "nearest supported" in sade
        braxton = (by_title["Un-Break My Heart"]["extensions"] or {})["arrangement_notes"]
        assert "limitation" in braxton.lower()

    @pytest.mark.parametrize("title", sorted(BATCH_E))
    def test_lyric_cues_describe_rather_than_quote(self, by_title, title):
        """Cues are performance directions, not reproduced lyrics."""
        cues = by_title[title].get("lyric_cues") or {}
        assert cues, f"{title} has no cues"
        for section, lines in cues.items():
            for line in lines:
                assert '"' not in line and "“" not in line, (
                    f"{title}/{section}: a quoted lyric would be a rights problem"
                )


class TestNothingElseMoved:
    def test_catalog_size_and_uniqueness(self, records):
        assert len(records) == EXPECTED_RECORD_COUNT
        assert len({(r["title"], r["artist"]) for r in records}) == EXPECTED_RECORD_COUNT

    def test_batch_d_funk_songs_are_still_there(self, by_title):
        for title in ("Chameleon", "Cantaloupe Island", "Pick Up the Pieces", "September"):
            assert title in by_title

    def test_careless_whisper_chart_is_unchanged(self, by_title):
        rec = by_title["Careless Whisper"]
        assert rec["key"] == "Dm"
        assert (rec["extensions"] or {}).get("default_bpm") == 76
        assert rec["sections"]["Sax Intro"] == ["Dm7", "Gm7", "Bbmaj7", "A7"] * 2
        assert list(rec["sections"]) == [
            "Sax Intro", "Verse", "Pre-Chorus", "Chorus", "Bridge", "Outro Sax",
        ]

    def test_careless_whisper_groove_did_not_change(self, by_title):
        rec = by_title["Careless Whisper"]
        assert default_groove_for_song(rec, infer_fn=infer_groove_style) == "Pop groove"
