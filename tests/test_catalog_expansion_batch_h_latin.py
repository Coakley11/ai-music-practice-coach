"""Batch H: Latin.

Three things here are worth pinning.

**The groove names the style is actually called resolve to pop.** Measured, not
assumed: "Bolero", "Cha-Cha" and "Mambo" all come out of
``normalize_groove_label`` as **Pop groove**, because none of them matches a
canonical label and the function falls through to that default. The owner said
ordinary pop backing must not be presented as authentic Latin accompaniment, so
the honest style name is exactly the thing not to write. These tests pin the
fallback so that a future engine change which *does* add those grooves shows up
here as a failure to revisit, rather than silently changing two songs.

**Sway deliberately stores a non-canonical label.** It stores "Samba", which
resolves to Bossa nova today and becomes a genuine samba the moment
``MUSIC_LATIN_GROOVES`` is on - rhythmically far closer to the record's cha-cha
than bossa is. Every other song in this expansion stores a canonical string;
this is the one exception and it is asserted as such.

**A chart pack can silently discard a genre membership.** Blue Bossa's
``_blue_bossa_chart_pack()`` extensions *replace* the base record's, so adding
``additional_genres`` to the base record alone had no effect at all - the live
record came back Jazz-only while the source file looked correct. The test that
matters is therefore the one that reads the assembled record, not the source.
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

# The two genuinely new records.
NEW_LATIN = {
    "Besame Mucho": {
        "artist": "Consuelo Velazquez", "key": "Dm", "bpm": 112,
        "genres": ["Latin", "Jazz"], "stored": "Bossa nova", "rendered": "Bossa nova",
    },
    "Sway": {
        "artist": "Dean Martin", "key": "Dm", "bpm": 120,
        "genres": ["Latin", "Pop", "Jazz"], "stored": "Bossa nova", "rendered": "Bossa nova",
    },
}

# Records that existed already and gain Latin without a second record.
GENRE_ADDED = {
    "Corcovado": ["Jazz", "Latin"],
    "Desafinado": ["Jazz", "Latin"],
    "Agua de Beber": ["Jazz", "Latin"],
    "Blue Bossa": ["Jazz", "Latin"],
}

ALL_LATIN_REQUESTED = sorted({*NEW_LATIN, *GENRE_ADDED})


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
    @pytest.mark.parametrize("title", ALL_LATIN_REQUESTED)
    def test_exactly_one_record(self, records, title):
        hits = [r for r in records if r["title"] == title]
        assert len(hits) == 1, f"{title}: {len(hits)} records"

    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
    def test_new_records_have_the_expected_artist(self, by_title, title):
        assert by_title[title]["artist"] == NEW_LATIN[title]["artist"]

    def test_no_duplicate_title_artist_pairs_anywhere(self, records):
        pairs = [(r["title"], r["artist"]) for r in records]
        assert sorted({p for p in pairs if pairs.count(p) > 1}) == []

    def test_catalog_grew_by_two_not_six(self, records):
        """Four of the six were already here; only two are new records."""
        assert len(records) == EXPECTED_RECORD_COUNT


class TestGenreMemberships:
    @pytest.mark.parametrize("title", sorted(GENRE_ADDED))
    def test_existing_songs_kept_their_genre_and_gained_latin(self, by_title, title):
        assert song_genres(by_title[title]) == GENRE_ADDED[title]

    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
    def test_new_records_memberships_in_order(self, by_title, title):
        assert song_genres(by_title[title]) == NEW_LATIN[title]["genres"]

    def test_blue_bossa_keeps_jazz_its_groove_and_its_tempo(self, by_title):
        """The brief named this one specifically."""
        rec = by_title["Blue Bossa"]
        genres = song_genres(rec)
        assert genres[0] == "Jazz", "Jazz must stay the primary membership"
        assert "Latin" in genres
        ext = rec["extensions"] or {}
        assert ext.get("default_groove") == "Bossa nova"
        assert ext.get("default_bpm") == 135
        assert default_groove_for_song(rec, infer_fn=infer_groove_style) == "Bossa nova"

    def test_the_latin_membership_survives_the_chart_pack_override(self, records):
        """Blue Bossa's extensions come from a chart pack that REPLACES the
        base record's. Setting additional_genres only on the base record was
        silently dropped, so this reads the assembled record."""
        rec = next(r for r in records if r["title"] == "Blue Bossa")
        assert (rec["extensions"] or {}).get("additional_genres") == ["Latin"]
        # And the pack's own content is still there, i.e. nothing was clobbered.
        assert (rec["extensions"] or {}).get("jazz_standard_flagship") is True
        assert "Outro" in rec["sections"]


class TestLatinFilteringEndToEnd:
    def test_all_seven_latin_songs_are_reachable(self, records):
        found = {r["title"] for r in search_records(records, "", genre="Latin")}
        expected = set(ALL_LATIN_REQUESTED) | {"Song for My Father"}
        assert expected <= found, expected - found

    def test_the_real_browse_filter_agrees(self, records):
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
        titles = {r["title"] for r in rows}
        assert set(ALL_LATIN_REQUESTED) <= titles, set(ALL_LATIN_REQUESTED) - titles

    def test_latin_is_offered_as_a_genre(self, records):
        _library, _picker, genres, _recs = build_libraries(records)
        assert "Latin" in genres

    def test_the_jobim_songs_are_still_in_jazz(self, records):
        jazz = {r["title"] for r in search_records(records, "", genre="Jazz")}
        for title in ("Corcovado", "Desafinado", "Agua de Beber", "Blue Bossa"):
            assert title in jazz, f"{title} fell out of Jazz"

    def test_an_or_filter_across_both_genres_does_not_duplicate(self, records):
        rows = search_records(records, "", genres=["Jazz", "Latin"])
        keys = [(r["title"], r["artist"]) for r in rows]
        assert len(keys) == len(set(keys)), "multi-genre OR filtering duplicated rows"


class TestTheGrooveNamesThatWouldHaveBeenWrong:
    @pytest.mark.parametrize("style_name", ["Bolero", "Cha-Cha", "Cha Cha", "Mambo", "Rumba"])
    def test_the_real_style_names_resolve_to_pop(self, style_name):
        """Which is why none of them is stored. If this ever starts failing,
        the engine grew the groove and these two songs should be re-pointed."""
        assert normalize_groove_label(style_name) == "Pop groove"

    def test_samba_and_latin_jazz_at_least_stay_latin_today(self):
        """True only while MUSIC_LATIN_GROOVES is off. Both are real grooves
        behind that switch, which is exactly why neither is stored."""
        assert normalize_groove_label("Samba") == "Bossa nova"
        assert normalize_groove_label("Latin jazz") == "Bossa nova"

    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
    def test_the_rendered_groove_is_what_was_intended(self, by_title, title):
        rec = by_title[title]
        assert default_groove_for_song(rec, infer_fn=infer_groove_style) == NEW_LATIN[title]["rendered"]

    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
    def test_the_stored_label_is_what_was_intended(self, by_title, title):
        stored = (by_title[title]["extensions"] or {}).get("default_groove")
        assert stored == NEW_LATIN[title]["stored"]

    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
    def test_both_store_a_canonical_label(self, by_title, title):
        stored = (by_title[title]["extensions"] or {})["default_groove"]
        assert normalize_groove_label(stored) == stored

    def test_sway_does_not_store_samba_even_though_it_would_look_clever(self, by_title):
        """"Samba" renders as Bossa nova today, so storing it would look like a
        free self-correcting upgrade. It is not: Samba is a REAL groove behind
        MUSIC_LATIN_GROOVES, so promoting that switch would turn Sway into a
        Brazilian samba (surdo, partido alto), which is further from the
        record's cha-cha than bossa nova is. Flagged by Backing Claude, and the
        reason it must stay out of this record."""
        stored = (by_title["Sway"]["extensions"] or {})["default_groove"]
        assert stored == "Bossa nova"
        assert stored != "Samba"
        notes = (by_title["Sway"]["extensions"] or {})["arrangement_notes"]
        assert "Why not the label 'Samba'" in notes
        assert "explicit" in notes and "re-point" in notes, (
            "this one cannot fix itself, so the record has to say so"
        )

    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
    def test_the_substitution_is_flagged_in_the_data(self, by_title, title):
        ext = by_title[title]["extensions"] or {}
        assert ext.get("groove_is_temporary_substitute") is True


class TestPlayable:
    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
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

    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
    def test_three_levels_with_matching_shapes(self, by_title, title):
        rec = by_title[title]
        assert sorted(rec["chart_versions"]) == ["Advanced", "Beginner", "Intermediate"]
        shape = {s: len(c) for s, c in rec["sections"].items()}
        for level, sections in rec["chart_versions"].items():
            assert {s: len(c) for s, c in sections.items()} == shape, f"{title}/{level}"

    def test_besame_mucho_is_a_32_bar_aaba_with_a_full_solo_chorus(self, by_title):
        assert {s: len(c) for s, c in by_title["Besame Mucho"]["sections"].items()} == {
            "A1": 8, "A2": 8, "Bridge": 8, "A3": 8, "Solo": 32,
        }

    def test_sway_follows_its_sourced_verse_chorus_shape(self, by_title):
        """Not AABA. The source gives a verse loop and a chorus that leaves
        the tonic, so the chart is intro/verse/chorus/solo/outro."""
        rec = by_title["Sway"]
        assert {s: len(c) for s, c in rec["sections"].items()} == {
            "Intro": 4, "Verse": 8, "Chorus": 8, "Solo": 16, "Outro": 4,
        }
        # The verse never leaves the tonic-dominant rock.
        assert set(rec["sections"]["Verse"]) <= {"Dm6", "A", "A7"}
        # The chorus does, and that is the whole point of it.
        chorus = rec["sections"]["Chorus"]
        for expected in ("C", "F", "Bb"):
            assert expected in chorus, chorus
        assert "Dm6" not in chorus

    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
    def test_beginner_is_triads_only(self, by_title, title):
        beginner = {c for bars in by_title[title]["chart_versions"]["Beginner"].values()
                    for c in bars}
        assert not [c for c in beginner
                    if any(x in c for x in ("7", "9", "11", "13", "maj", "m7b5"))], beginner

    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
    def test_advanced_is_richer(self, by_title, title):
        versions = by_title[title]["chart_versions"]
        inter = {c for bars in versions["Intermediate"].values() for c in bars}
        adv = {c for bars in versions["Advanced"].values() for c in bars}
        assert adv != inter
        assert [c for c in adv if any(x in c for x in ("9", "11", "13"))]

    def test_the_two_new_songs_are_not_the_same_chart(self, by_title):
        """They share a key - both D minor, because their sources say so - and
        nothing else: different forms, different sections, different harmony."""
        besame = by_title["Besame Mucho"]["sections"]
        sway = by_title["Sway"]["sections"]
        assert set(besame) != set(sway)
        assert tuple(besame["Solo"]) != tuple(sway["Solo"])
        # Besame Mucho turns on its minor iv; Sway has no Gm anywhere now.
        assert any("Gm" in c for bars in besame.values() for c in bars)
        assert not any("Gm" in c for bars in sway.values() for c in bars)
        # Besame Mucho lifts in a major-key bridge; Sway lifts in its chorus.
        assert any(c.startswith(("Fmaj", "Bbmaj")) for c in besame["Bridge"])
        assert "F" in sway["Chorus"]


class TestHonesty:
    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
    def test_declares_itself_an_arrangement(self, by_title, title):
        notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
        assert "practice arrangement, not a transcription" in notes

    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
    def test_says_what_is_sourced_and_what_is_ours(self, by_title, title):
        notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
        assert "**Sourced" in notes and "**Ours" in notes

    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
    def test_the_temporary_groove_is_documented_in_words(self, by_title, title):
        notes = (by_title[title]["extensions"] or {})["arrangement_notes"]
        assert "Groove limitation, temporary" in notes, title
        assert "Pop groove" in notes, "the trap itself should be named"
        assert "stand-in" in notes

    def test_besame_mucho_discloses_the_unsettled_key_form_and_tempo(self, by_title):
        notes = (by_title["Besame Mucho"]["extensions"] or {})["arrangement_notes"]
        assert "C minor" in notes, "the alternative published key must be named"
        assert "not settled in the sources" in notes
        assert "ABA" in notes and "AABC" in notes

    def test_sway_records_the_source_disagreement(self, by_title):
        """Its harmony is sourced now, but a second reference puts the whole
        tune in G minor with a different chord set. That belongs on the
        record, not quietly dropped for being inconvenient."""
        notes = (by_title["Sway"]["extensions"] or {})["arrangement_notes"]
        assert "sourcing here is weak" not in notes
        assert "source disagreement" in notes
        assert "G minor" in notes, "the rejected reading must be named"
        assert "Quien sera" in notes, "the Spanish original should be credited"
        assert "Corrected 2026-12-08" in notes

    def test_the_shared_key_is_explained_not_hidden(self, by_title):
        """Both are in D minor. That needs to read as a source fact, not a
        copy-paste."""
        notes = (by_title["Sway"]["extensions"] or {})["arrangement_notes"]
        assert "key coincidence" in notes
        assert by_title["Sway"]["key"] == by_title["Besame Mucho"]["key"] == "Dm"

    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
    def test_names_the_writers(self, by_title, title):
        assert (by_title[title].get("composer") or "").strip()

    def test_sway_credits_the_original_writers_not_the_performer(self, by_title):
        composer = by_title["Sway"]["composer"]
        assert "Beltran Ruiz" in composer and "Demetrio" in composer
        assert by_title["Sway"]["artist"] == "Dean Martin"

    @pytest.mark.parametrize("title", sorted(NEW_LATIN))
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

    def test_the_jobim_charts_were_not_rewritten(self, by_title):
        """The genre addition must not have touched a single bar."""
        assert by_title["Desafinado"]["key"] == "F"
        assert by_title["Desafinado"]["sections"]["A Section"] == [
            "Fmaj7", "G7", "Gm7", "C7", "Am7", "D7", "Gm7", "C7"]
        assert by_title["Corcovado"]["key"] == "C"
        assert by_title["Corcovado"]["sections"]["Intro"] == ["Cmaj9", "D9", "Dm9", "G13"]
        assert by_title["Agua de Beber"]["key"] == "Am"
        assert by_title["Agua de Beber"]["sections"]["A Section"] == [
            "Am7", "D7", "Am7", "D7", "Am7", "D7", "Gmaj7", "Gmaj7"]

    def test_the_neighbouring_records_were_not_collateral_damage(self, by_title):
        """Meditation sits 25 lines below Corcovado and has its own
        extensions; an earlier version of the patch script would have edited
        it by mistake."""
        meditation = by_title["Meditation"]
        assert song_genres(meditation) == ["Jazz"]
        assert (meditation["extensions"] or {}).get("full_form_levels") == [
            "Beginner", "Intermediate"]
        insensitive = by_title["How Insensitive"]
        assert song_genres(insensitive) == ["Jazz"]

    def test_earlier_batches_are_still_present(self, by_title):
        for title in ("Chameleon", "Sir Duke", "Blues for Alice", "Solar",
                      "Song for My Father", "White Christmas"):
            assert title in by_title, f"{title} disappeared"
