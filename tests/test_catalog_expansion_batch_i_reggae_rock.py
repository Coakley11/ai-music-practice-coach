"""Batch I: three reggae songs, one rock song, and the Reggae genre.

The owner's instruction on reggae was specific: develop the songs now, accept a
temporary pop groove, document clearly that it is temporary, and do not let
ordinary pop backing be permanently presented as authentic reggae.

So the honest-sounding label is the trap. ``normalize_groove_label("Reggae")``
resolves to **Pop groove**, because no reggae grammar exists; these three
songs store "Reggae" anyway. It renders identically to storing the literal
"Pop groove" today - that is measured below, not assumed - but it keeps the
intent in the data, so the songs correct themselves when a reggae groove ships
rather than needing a catalog edit nobody remembers.

The tests that matter most here are therefore the ones that would fail
*usefully*: if the engine grows a reggae groove,
``test_reggae_still_resolves_to_pop_groove_today`` fails and the stand-in
documentation has to be revisited. That is the intended behaviour of that
test, not a bug in it.

This file also covers the genre presentation work, which is presentation only:
Reggae gets a palette and a card treatment, and the Soul pill reads "Soul/R&B"
while the genre key stays "Soul". The key cannot be renamed and the palette's
``label`` cannot be changed - ``song_card_header._STYLE`` is keyed on that
exact string - so a separate display-name map does the job.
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

REGGAE = {
    "No Woman, No Cry": {
        "artist": "Bob Marley & The Wailers", "key": "C", "bpm": 78,
        "genres": ["Reggae"],
    },
    "One Love / People Get Ready": {
        "artist": "Bob Marley & The Wailers", "key": "Bb", "bpm": 76,
        "genres": ["Reggae"],
    },
    "Rude": {
        # Corrected 2026-12-08. Every reference gives Db major as the tonal
        # centre; Bb minor is its relative minor, which is why sources split.
        # 144 is the recording pulse and 72 the half-time count, and at one
        # chord per bar 72 is what produces the feel the record has.
        "artist": "MAGIC!", "key": "Db", "bpm": 72,
        "genres": ["Reggae", "Pop"],
    },
}

ROCK = {
    "Oh, Pretty Woman": {
        "artist": "Roy Orbison", "key": "A", "bpm": 127,
        "genres": ["Rock", "Pop"],
    },
}

BATCH_I = {**REGGAE, **ROCK}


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
    @pytest.mark.parametrize("title", sorted(BATCH_I))
    def test_present_with_the_expected_artist(self, records, title):
        hits = [r for r in records if r["title"] == title]
        assert len(hits) == 1, f"{title}: {len(hits)} records"
        assert hits[0]["artist"] == BATCH_I[title]["artist"]

    def test_no_duplicate_title_artist_pairs_anywhere(self, records):
        pairs = [(r["title"], r["artist"]) for r in records]
        assert sorted({p for p in pairs if pairs.count(p) > 1}) == []

    def test_the_expansion_landed_on_the_number_the_audit_predicted(self, records):
        """140 at the accepted Dev head, 30 new records, 5 genre additions.

        This used to assert ``== EXPECTED_RECORD_COUNT == 170``. A further
        authorised addition has since landed (Santa Claus Is Comin' to Town,
        2026-12-17), so the live catalog has grown past Batch I's own number.
        EXPECTED_RECORD_COUNT still moves only in the same commit as the
        records that justify it, so it still catches an accidental duplicate
        or a dropped record - this test just no longer claims 170 is final.
        """
        assert len(records) == EXPECTED_RECORD_COUNT
        assert EXPECTED_RECORD_COUNT >= 170


class TestGenres:
    @pytest.mark.parametrize("title", sorted(BATCH_I))
    def test_memberships_in_order(self, by_title, title):
        assert song_genres(by_title[title]) == BATCH_I[title]["genres"]

    @pytest.mark.parametrize("title", sorted(BATCH_I))
    def test_key_and_tempo(self, by_title, title):
        """The fixture carried these but nothing asserted them, so Rude's
        wrong key and tempo would not have failed this suite at all."""
        rec = by_title[title]
        assert rec["key"] == BATCH_I[title]["key"]
        assert (rec["extensions"] or {})["default_bpm"] == BATCH_I[title]["bpm"]

    def test_the_reggae_genre_now_exists(self, records):
        _library, _picker, genres, _recs = build_libraries(records)
        assert "Reggae" in genres

    def test_reggae_filtering_finds_all_three(self, records):
        found = {r["title"] for r in search_records(records, "", genre="Reggae")}
        assert found == set(REGGAE), found

    def test_the_real_browse_filter_agrees(self, records):
        result = compose_browse_results(
            records,
            query="",
            genres=["Reggae"],
            favorite_pick_keys=set(),
            favorites_enabled=False,
            pick_key_for_record=lambda rec: (rec["title"], rec["artist"]),
            excluded_pick_keys=set(),
        )
        rows = result["records"] if isinstance(result, dict) else result
        assert {r["title"] for r in rows} == set(REGGAE)

    def test_rude_is_reachable_from_pop_as_well(self, records):
        pop = {r["title"] for r in search_records(records, "", genre="Pop")}
        assert "Rude" in pop
        assert "Oh, Pretty Woman" in pop

    def test_an_or_filter_across_reggae_and_pop_does_not_duplicate_rude(self, records):
        rows = search_records(records, "", genres=["Reggae", "Pop"])
        keys = [(r["title"], r["artist"]) for r in rows]
        assert len(keys) == len(set(keys))
        assert keys.count(("Rude", "MAGIC!")) == 1


class TestTheTemporaryReggaeGroove:
    def test_reggae_still_resolves_to_pop_groove_today(self):
        """Deliberately brittle. When this fails, the engine has grown a reggae
        groove and the three stand-in notes should be revisited - the three
        songs will already have corrected themselves."""
        assert normalize_groove_label("Reggae") == "Pop groove"

    @pytest.mark.parametrize("label", ["Reggae", "One Drop", "Ska", "Dub", "Skank"])
    def test_no_reggae_family_label_has_a_grammar(self, label):
        assert normalize_groove_label(label) == "Pop groove"

    def test_rocksteady_is_worse_than_unmatched_it_becomes_rock(self):
        """Found while writing these tests. "Rocksteady" contains "rock", and
        normalize_groove_label matches by substring, so the Jamaican style
        resolves to the engine's Rock groove - a backbeat rock kit, which is
        further from reggae than the pop fallback is. Nothing in the catalog
        stores it; this pins the hazard for whoever adds the real groove."""
        assert normalize_groove_label("Rocksteady") == "Rock groove"

    @pytest.mark.parametrize("title", sorted(REGGAE))
    def test_the_stored_label_carries_the_intent(self, by_title, title):
        stored = (by_title[title]["extensions"] or {})["default_groove"]
        assert stored == "Reggae", (
            "storing the literal 'Pop groove' would render the same today but "
            "would not correct itself when a reggae groove ships"
        )

    @pytest.mark.parametrize("title", sorted(REGGAE))
    def test_what_actually_plays_today_is_pop_groove(self, by_title, title):
        rec = by_title[title]
        assert default_groove_for_song(rec, infer_fn=infer_groove_style) == "Pop groove"

    @pytest.mark.parametrize("title", sorted(REGGAE))
    def test_the_substitution_is_flagged_in_data(self, by_title, title):
        assert (by_title[title]["extensions"] or {}).get("groove_is_temporary_substitute") is True

    @pytest.mark.parametrize("title", sorted(REGGAE))
    def test_the_substitution_is_explained_in_words(self, by_title, title):
        notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
        assert "Groove limitation, temporary" in notes
        assert "no reggae grammar" in notes
        assert "Pop groove" in notes
        assert "stand-in" in notes
        assert "not authentic reggae" in notes

    def test_the_rock_song_is_not_flagged_as_a_substitute(self, by_title):
        """Rock groove is a genuine match; claiming a gap would be padding."""
        rec = by_title["Oh, Pretty Woman"]
        ext = rec["extensions"] or {}
        assert ext["default_groove"] == "Rock groove"
        assert normalize_groove_label("Rock groove") == "Rock groove"
        assert default_groove_for_song(rec, infer_fn=infer_groove_style) == "Rock groove"
        assert ext.get("groove_is_temporary_substitute") is None
        assert "genuine match, not" in ext["arrangement_notes"]


class TestPlayable:
    @pytest.mark.parametrize("title", sorted(BATCH_I))
    def test_every_chord_voices(self, by_title, title):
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
                                bad.append((level, section, symbol, "empty"))
                        except Exception as exc:  # pragma: no cover - diagnostic
                            bad.append((level, section, symbol, repr(exc)))
        assert bad == []

    @pytest.mark.parametrize("title", sorted(BATCH_I))
    def test_three_levels_with_matching_shapes(self, by_title, title):
        rec = by_title[title]
        assert sorted(rec["chart_versions"]) == ["Advanced", "Beginner", "Intermediate"]
        shape = {s: len(c) for s, c in rec["sections"].items()}
        for level, sections in rec["chart_versions"].items():
            assert {s: len(c) for s, c in sections.items()} == shape, f"{title}/{level}"

    @pytest.mark.parametrize("title", sorted(BATCH_I))
    def test_a_sixteen_bar_solo(self, by_title, title):
        assert len(by_title[title]["sections"]["Solo"]) == 16

    @pytest.mark.parametrize("title", sorted(BATCH_I))
    def test_beginner_is_triads_only(self, by_title, title):
        beginner = {c for bars in by_title[title]["chart_versions"]["Beginner"].values()
                    for c in bars}
        assert not [c for c in beginner
                    if any(x in c for x in ("7", "9", "11", "13", "maj", "/"))], beginner

    @pytest.mark.parametrize("title", sorted(BATCH_I))
    def test_advanced_is_richer(self, by_title, title):
        versions = by_title[title]["chart_versions"]
        inter = {c for bars in versions["Intermediate"].values() for c in bars}
        adv = {c for bars in versions["Advanced"].values() for c in bars}
        assert adv != inter
        assert [c for c in adv if any(x in c for x in ("6", "9", "11", "13"))]

    @pytest.mark.parametrize("title", sorted(BATCH_I))
    def test_section_order_covers_every_section(self, by_title, title):
        rec = by_title[title]
        assert set(rec.get("section_order") or []) == set(rec["sections"])

    def test_the_three_reggae_songs_are_three_different_charts(self, by_title):
        keys = {t: by_title[t]["key"] for t in REGGAE}
        assert len(set(keys.values())) == 3, keys
        bpms = {t: (by_title[t]["extensions"] or {})["default_bpm"] for t in REGGAE}
        assert len(set(bpms.values())) == 3, bpms
        solos = {t: tuple(by_title[t]["sections"]["Solo"]) for t in REGGAE}
        assert len(set(solos.values())) == 3


class TestHonesty:
    @pytest.mark.parametrize("title", sorted(BATCH_I))
    def test_declares_itself_an_arrangement(self, by_title, title):
        notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
        assert "practice arrangement, not a transcription" in notes

    @pytest.mark.parametrize("title", sorted(BATCH_I))
    def test_says_what_is_sourced_and_what_is_ours(self, by_title, title):
        notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
        assert "**Sourced" in notes and "**Ours" in notes

    @pytest.mark.parametrize("title", sorted(BATCH_I))
    def test_names_the_writers(self, by_title, title):
        assert (by_title[title].get("composer") or "").strip()

    def test_every_chart_here_now_cites_a_source(self, by_title):
        """All three started with unsourced harmony. References were located
        for One Love and Rude, so neither still claims its harmony is ours."""
        for title in sorted(BATCH_I):
            notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
            # "**Sourced and high confidence:**" counts too - that record is
            # more strongly sourced, not less.
            assert "**Sourced" in notes, title
            assert "harmonic sourcing is weak" not in notes, title
        assert "high confidence" in (
            by_title["No Woman, No Cry"]["extensions"] or {})["arrangement_notes"]

    def test_the_vincent_ford_credit_is_recorded(self, by_title):
        """Widely discussed; flattening it to Marley alone would be wrong."""
        composer = by_title["No Woman, No Cry"]["composer"]
        assert "Vincent Ford" in composer and "Marley" in composer

    def test_the_medley_credits_curtis_mayfield(self, by_title):
        rec = by_title["One Love / People Get Ready"]
        assert "Curtis Mayfield" in (rec["composer"] or "")
        notes = (rec["extensions"] or {})["arrangement_notes"]
        assert "medley" in notes.lower()
        assert "either song in the medley is reproduced" in notes

    def test_one_love_now_cites_the_published_key(self, by_title):
        notes = (by_title["One Love / People Get Ready"]["extensions"] or {})["arrangement_notes"]
        assert "original published key as B flat major" in notes
        assert "G minor in the verse is therefore confirmed" in notes
        assert "Corrected 2026-12-08" in notes

    def test_rude_records_the_relative_minor_ambiguity(self, by_title):
        """Db major is the tonal centre and Bb minor is its relative minor.
        That relationship is WHY the sources split, so it is on the record
        rather than resolved silently."""
        notes = (by_title["Rude"]["extensions"] or {})["arrangement_notes"]
        assert "D flat major" in notes
        assert "relative" in notes and "minor" in notes
        assert "B flat minor" in notes, "the rejected reading must be named"
        assert "Corrected 2026-12-08" in notes
        assert "144" in notes and "72" in notes, "both tempo readings"

    def test_rudes_harmony_is_identical_in_every_section_on_purpose(self, by_title):
        """A theory text uses this song as its example of sections that differ
        by texture while the harmony barely moves. A later tidy-up that made
        sections differ would break the song, so this pins the sameness."""
        rec = by_title["Rude"]
        loop = ["Gbmaj7", "Ab", "Dbmaj7", "Bbm7"]
        for section in ("Intro", "Outro"):
            assert rec["sections"][section] == loop, section
        for section in ("Verse", "Pre-Chorus", "Chorus"):
            assert rec["sections"][section] == loop * 2, section
        assert rec["sections"]["Solo"] == loop * 4

    def test_the_famous_riff_is_declared_not_reproduced(self, by_title):
        notes = (by_title["Oh, Pretty Woman"]["extensions"] or {})["arrangement_notes"]
        assert "guitar riff is **not** reproduced" in notes

    @pytest.mark.parametrize("title", sorted(BATCH_I))
    def test_cues_describe_rather_than_quote(self, by_title, title):
        cues = by_title[title].get("lyric_cues") or {}
        assert cues
        for section, lines in cues.items():
            for line in lines:
                assert '"' not in line and "“" not in line, f"{title}/{section}"


class TestGenrePresentation:
    """Presentation only: no membership and no genre key changes."""

    def test_reggae_has_its_own_palette_not_the_generic_fallback(self):
        from practice_studio import genre_visual_style

        reggae = genre_visual_style("Reggae")
        generic = genre_visual_style("Something Unmapped")
        assert reggae["label"] == "Reggae"
        assert reggae["emoji"] != generic["emoji"]
        assert reggae["gradient"] != generic["gradient"]
        for field in ("accent", "soft", "ink"):
            assert reggae[field] and reggae[field] != generic[field]

    def test_reggae_has_its_own_card_treatment(self):
        from song_card_header import header_style_label, header_theme

        assert header_style_label("Reggae") == "Reggae"
        reggae = header_theme("catalog", "Reggae")
        unknown = header_theme("catalog", "Something Unmapped")
        assert reggae != unknown

    def test_reggae_is_in_the_pill_css_default_list(self):
        from practice_studio import genre_filter_pill_css

        assert "reggae" in genre_filter_pill_css().lower()

    def test_the_soul_pill_reads_soul_r_and_b(self):
        from practice_studio import genre_filter_label, genre_pill_label

        assert "Soul/R&B" in genre_filter_label("Soul")
        assert "Soul/R&B" in genre_pill_label("Soul")

    def test_but_the_genre_key_is_still_soul(self, records):
        keys = {g for r in records for g in song_genres(r)}
        assert "Soul" in keys
        assert "Soul/R&B" not in keys
        found = {r["title"] for r in search_records(records, "", genre="Soul")}
        assert "Sir Duke" in found and "Careless Whisper" in found

    def test_and_the_palette_label_is_still_soul(self):
        """song_card_header._STYLE is keyed on this exact string, so changing
        it would send every soul card to the neutral fallback."""
        from practice_studio import genre_visual_style
        from song_card_header import header_style_label, header_theme

        assert genre_visual_style("Soul")["label"] == "Soul"
        assert header_style_label("Soul") == "Soul"
        assert header_theme("catalog", "Soul") != header_theme("catalog", "Unmapped")

    def test_the_display_map_leaves_every_other_genre_alone(self, records):
        from practice_studio import genre_display_name

        _library, _picker, genres, _recs = build_libraries(records)
        for genre in genres:
            if genre == "Soul":
                continue
            assert genre_display_name(genre) == genre, genre

    def test_an_unknown_genre_passes_through_the_display_map(self):
        from practice_studio import genre_display_name

        assert genre_display_name("Nonexistent") == "Nonexistent"
        assert genre_display_name("") == ""
        assert genre_display_name(None) == ""


class TestNothingElseMoved:
    def test_catalog_size_and_uniqueness(self, records):
        assert len(records) == EXPECTED_RECORD_COUNT
        assert len({(r["title"], r["artist"]) for r in records}) == EXPECTED_RECORD_COUNT

    def test_every_earlier_batch_is_still_present(self, by_title):
        for title in ("Chameleon", "Sir Duke", "Blues for Alice", "Solar",
                      "Song for My Father", "Besame Mucho", "Sway",
                      "Careless Whisper", "Blue Bossa", "White Christmas"):
            assert title in by_title, f"{title} disappeared"

    def test_the_twelve_genres(self, records):
        _library, _picker, genres, _recs = build_libraries(records)
        assert set(genres) == {
            "Jazz", "Pop", "Rock", "Funk", "Blues", "Jewish", "Holiday",
            "Classical", "Country", "Latin", "Reggae", "Soul",
        }, sorted(genres)

    def test_no_record_lost_its_primary_genre(self, records):
        for rec in records:
            assert rec["genre"], rec["title"]
            assert song_genres(rec)[0] == rec["genre"], rec["title"]
