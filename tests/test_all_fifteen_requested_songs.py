"""All fifteen requested songs, and the invariants that hold across them.

The per-song arrangements are pinned in the two sibling files. This file
protects the properties of the SET: that all fifteen are present exactly once,
that the catalog grew by exactly fifteen, that none of them claims to be a
verified transcription, and - the rule that shaped the whole batch - that every
one of them records where its chords came from. A key and a tempo are not a
basis for an accompaniment a melody will sit on.
"""

from __future__ import annotations

import re

import pytest

from backing_audio import chord_notes
from chart_level_arrangement import keeps_full_form, resolve_level_chart
from song_catalog.catalog import curated_song_records

from ._catalog_census import EXPECTED_RECORD_COUNT

LEVELS = ("Beginner", "Intermediate", "Advanced")

# title -> (artist, concert key, meter, bpm, expected chord-provenance prefix)
REQUESTED = {
    # Batch A - Christmas
    "White Christmas": ("Bing Crosby", "A", "4/4", 90, "sourced"),
    "Rockin' Around the Christmas Tree": ("Brenda Lee", "Ab", "4/4", 141, "sourced"),
    "Have Yourself a Merry Little Christmas": ("Judy Garland", "Gb", "4/4", 82, "sourced"),
    "The Christmas Song": ("Nat King Cole", "Db", "4/4", 68, "sourced"),
    # Credited to its writers: no single recording was referenced for the chart.
    "Let It Snow! Let It Snow! Let It Snow!": ("Jule Styne & Sammy Cahn", "F", "4/4", 140, "sourced"),
    # Credited to Dean Martin: his reading is the one the chart was sourced from.
    "Winter Wonderland": ("Dean Martin", "C", "4/4", 130, "sourced"),
    "Jingle Bell Rock": ("Bobby Helms", "D", "4/4", 121, "sourced"),
    # Batch B - Kenny G
    "Forever in Love": ("Kenny G", "F", "4/4", 82, "sourced"),
    "Songbird": ("Kenny G", "G", "4/4", 66, "sourced"),
    "Silhouette": ("Kenny G", "F", "4/4", 118, "sourced"),
    "The Moment": ("Kenny G", "Bb", "4/4", 92, "sourced"),
    "The Wedding Song": ("Kenny G", "Eb", "3/4", 84, "sourced"),
    # Batch C - ballads
    "Endless Love": ("Diana Ross & Lionel Richie", "Bb", "4/4", 76, "approximate"),
    "Because You Loved Me": ("Celine Dion", "Db", "4/4", 120, "approximate"),
    "If I Ain't Got You": ("Alicia Keys", "G", "3/4", 119, "approximate"),
}

# The catalog before this work.
BASELINE_SONG_COUNT = 125


@pytest.fixture(scope="module")
def recs():
    return list(curated_song_records())


@pytest.fixture(scope="module")
def requested(recs):
    out = {}
    for rec in recs:
        title = rec.get("title")
        if title in REQUESTED and rec.get("artist") == REQUESTED[title][0]:
            out.setdefault(title, []).append(rec)
    missing = sorted(t for t in REQUESTED if t not in out)
    assert not missing, "not in the catalog: %s" % missing
    dupes = {t: len(v) for t, v in out.items() if len(v) != 1}
    assert not dupes, "duplicated: %s" % dupes
    return {t: v[0] for t, v in out.items()}


def _parts(cell):
    return [p.split(":")[0].strip().rstrip("p!") for p in str(cell).split("|")]


def _versions(rec):
    v = rec.get("chart_versions") or {}
    missing = [lvl for lvl in LEVELS if lvl not in v]
    assert not missing, "levels missing: %s" % missing
    return v


class TestAllFifteenArePresent:
    def test_every_requested_song_exists_exactly_once(self, requested):
        assert len(requested) == 15

    def test_the_catalog_matches_the_shared_census(self, recs):
        """This used to assert BASELINE_SONG_COUNT + 15 == 140.

        A second authorised expansion has since landed, so the absolute figure
        belongs in one place rather than in every suite that wants a guard.
        EXPECTED_RECORD_COUNT only moves in the same commit as the records that
        justify it, so this still catches an accidental duplicate or a dropped
        record - it just no longer claims the fifteen are the only growth.
        """
        assert len(recs) == EXPECTED_RECORD_COUNT, (
            "expected %d songs, found %d - if another session added or removed "
            "a song concurrently this needs re-checking, not re-baselining"
            % (EXPECTED_RECORD_COUNT, len(recs))
        )

    def test_the_growth_since_the_baseline_is_fully_accounted_for(self, recs):
        """Every record beyond the 125-song baseline belongs to a recorded
        expansion: 15 from this suite's batch, 30 from Batches D-I, 2 from
        the Holiday backlog (Santa Claus Is Comin' to Town and It's
        Beginning to Look a Lot Like Christmas, 2026-12-17)."""
        assert len(recs) - BASELINE_SONG_COUNT == 15 + 30 + 2, (
            "catalog grew by %d since the baseline; if that is intentional, raise "
            "EXPECTED_RECORD_COUNT and this figure together, in the commit that "
            "adds the records" % (len(recs) - BASELINE_SONG_COUNT)
        )

    def test_no_record_is_duplicated(self, recs):
        """What the old padding guard was really protecting against."""
        keys = [(str(r.get("title") or ""), str(r.get("artist") or "")) for r in recs]
        dupes = sorted({k for k in keys if keys.count(k) > 1})
        assert dupes == [], "duplicate song records: %s" % dupes


class TestNoneClaimsToBeATranscription:
    @pytest.mark.parametrize("title", sorted(REQUESTED))
    def test_status_is_practice_simplified(self, requested, title):
        assert requested[title].get("chart_status") == "practice_simplified", title

    @pytest.mark.parametrize("title", sorted(REQUESTED))
    def test_the_notes_say_not_a_transcription_and_name_ours(self, requested, title):
        notes = (requested[title].get("extensions") or {}).get("arrangement_notes") or ""
        assert "not a transcription" in notes.lower(), title
        assert "Ours:" in notes, "%s must separate sourced from ours" % title

    @pytest.mark.parametrize("title", sorted(REQUESTED))
    def test_timing_and_form_are_arrangement(self, requested, title):
        conf = (requested[title].get("extensions") or {}).get("chart_confidence") or {}
        assert conf.get("timing") == "arrangement", title
        assert conf.get("form") == "arrangement", title

    @pytest.mark.parametrize("title", sorted(REQUESTED))
    def test_no_lyric_is_quoted_anywhere(self, requested, title):
        quoted = re.compile(r"[‘’'\"][^‘’'\"]{8,}[‘’'\"]")
        for section, items in (requested[title].get("lyric_cues") or {}).items():
            for item in items or []:
                assert not quoted.search(str(item)), "%s / %s: %r" % (title, section, item)


class TestEverySongSaysWhereItsChordsCameFrom:
    """The rule that shaped the batch: never build from a key alone."""

    @pytest.mark.parametrize("title", sorted(REQUESTED))
    def test_chord_provenance_is_declared(self, requested, title):
        expected_prefix = REQUESTED[title][4]
        conf = (requested[title].get("extensions") or {}).get("chart_confidence") or {}
        got = str(conf.get("chords", ""))
        assert got.startswith(expected_prefix), (
            "%s declares chord provenance %r, expected something starting %r"
            % (title, got, expected_prefix)
        )

    def test_the_weakest_provenance_is_marked_as_order_ours(self, requested):
        """Four Kenny G tunes had a trustworthy chord SET but no usable order."""
        for title in ("Songbird", "Silhouette", "The Moment", "The Wedding Song"):
            conf = (requested[title].get("extensions") or {}).get("chart_confidence") or {}
            assert conf.get("chords") == "sourced-set-order-ours", (
                "%s: %r - these four must admit that their chord order is ours"
                % (title, conf.get("chords"))
            )

    def test_songs_whose_whole_section_is_ours_say_so(self, requested):
        for title, marker in (
            ("White Christmas", "A-section-only"),
            ("Rockin' Around the Christmas Tree", "chorus-only"),
        ):
            conf = (requested[title].get("extensions") or {}).get("chart_confidence") or {}
            assert marker in str(conf.get("chords", "")), (
                "%s must record that only part of it was sourced" % title
            )


class TestKeysMetersAndTempos:
    @pytest.mark.parametrize("title", sorted(REQUESTED))
    def test_key_meter_and_tempo(self, requested, title):
        _artist, key, meter, bpm, _prov = REQUESTED[title]
        ext = requested[title].get("extensions") or {}
        assert requested[title].get("key") == key, title
        assert ext.get("time_signature") == meter, title
        assert ext.get("default_bpm") == bpm, title

    def test_the_two_waltzes_are_in_three_four(self, requested):
        """A 4/4 backing would not fit either melody."""
        for title in ("The Wedding Song", "If I Ain't Got You"):
            ext = requested[title].get("extensions") or {}
            assert ext.get("time_signature") == "3/4", title

    def test_silhouettes_cut_time_was_converted_not_copied(self, requested):
        """Published 2/2 at half-note 60; stored 4/4 at 118 for the same bar."""
        from songs.meter import meter_timing

        from songs.meter import normalize_time_signature

        ext = requested["Silhouette"].get("extensions") or {}
        assert ext.get("default_bpm") == 118

        # The published print is 2/2 with half-note = 60, so one bar lasts
        # 2 x (60/60) = 2.000 s. The stored 4/4 at 118 must match that.
        stored = meter_timing(118, "4/4").bar_sec
        assert abs(stored - 2.0) < 0.05, (
            "stored bar is %.3f s; the printed cut-time bar is 2.000 s" % stored
        )

        # Why it is stored in 4/4 rather than 2/2: the engine does not support
        # 2/2 at all - it normalises to 4/4 and then reads the BPM as a QUARTER
        # rate. So "2/2 at 59" would play a 4.068 s bar, exactly half speed.
        assert normalize_time_signature("2/2") == "4/4", (
            "if 2/2 ever becomes a supported meter, revisit this song: the "
            "reason for converting the beat unit was that it was not"
        )
        assert abs(meter_timing(59, "2/2").bar_sec - 4.068) < 0.05, (
            "pins the trap: 2/2 at 59 is read as 4/4 at 59, i.e. half speed"
        )
        assert "beat-unit" in str((ext.get("chart_confidence") or {}).get("tempo", ""))


class TestEveryArrangementIsPlayable:
    @pytest.mark.parametrize("title", sorted(REQUESTED))
    @pytest.mark.parametrize("level", LEVELS)
    def test_every_symbol_voices(self, requested, title, level):
        for cells in _versions(requested[title])[level].values():
            for cell in cells:
                for sym in _parts(cell):
                    assert chord_notes(sym), "%s / %s: %r" % (title, level, sym)

    @pytest.mark.parametrize("title", sorted(REQUESTED))
    @pytest.mark.parametrize("level", LEVELS)
    def test_no_level_drops_a_section(self, requested, title, level):
        rec = requested[title]
        _v, resolved = resolve_level_chart(rec, level)
        authored = set((rec.get("chart_versions") or {})[level])
        assert set(resolved) == authored, (
            "%s / %s dropped %s" % (title, level, sorted(authored - set(resolved)))
        )

    @pytest.mark.parametrize("title", sorted(REQUESTED))
    def test_lower_levels_declare_full_form(self, requested, title):
        assert keeps_full_form(requested[title], "Beginner"), title
        assert keeps_full_form(requested[title], "Intermediate"), title

    @pytest.mark.parametrize("title", sorted(REQUESTED))
    def test_there_is_a_solo_section_to_play_over(self, requested, title):
        order = requested[title].get("section_order") or []
        assert "Solo" in order, "%s has no Solo section" % title
        for level in LEVELS:
            solo = _versions(requested[title])[level]["Solo"]
            assert len(solo) >= 12, (
                "%s / %s: a %d-bar solo chorus is too short to improvise over"
                % (title, level, len(solo))
            )

    @pytest.mark.parametrize("title", sorted(REQUESTED))
    def test_levels_share_one_bar_grid(self, requested, title):
        v = _versions(requested[title])
        shapes = {
            lvl: [len(_parts(c)) for c in v[lvl]["Solo"]] for lvl in LEVELS
        }
        assert shapes["Beginner"] == shapes["Intermediate"] == shapes["Advanced"], title

    @pytest.mark.parametrize("title", sorted(REQUESTED))
    def test_no_level_changes_a_chord_root(self, requested, title):
        v = _versions(requested[title])
        roots = {}
        for lvl in LEVELS:
            seq = []
            for cell in v[lvl]["Solo"]:
                for sym in _parts(cell):
                    seq.append(sym[:2] if len(sym) > 1 and sym[1] in "#b" else sym[:1])
            roots[lvl] = seq
        assert roots["Beginner"] == roots["Intermediate"] == roots["Advanced"], title


class TestInstrumentReach:
    @pytest.mark.parametrize("title", sorted(REQUESTED))
    def test_both_transposing_families_get_a_written_key(self, requested, title):
        from instrument_transposition import written_key_for_type

        concert = requested[title]["key"]
        for t_type in ("Tenor saxophone (Bb)", "Alto saxophone (Eb)",
                       "Soprano saxophone (Bb)", "Baritone saxophone (Eb)",
                       "Bb Trumpet", "Bb Clarinet"):
            written = written_key_for_type(concert, t_type)
            assert written and written != concert or concert == written, title
            assert isinstance(written, str) and written, "%s / %s" % (title, t_type)

    @pytest.mark.parametrize("title", sorted(REQUESTED))
    def test_the_declared_groove_resolves_to_a_real_profile(self, requested, title):
        from groove_feel import ALL_GROOVE_LABELS, resolve_groove_style

        rec = requested[title]
        declared = (rec.get("extensions") or {}).get("default_groove")
        resolved = resolve_groove_style(declared, rec)
        assert resolved in ALL_GROOVE_LABELS, "%s -> %r" % (title, resolved)
        assert declared in ALL_GROOVE_LABELS, (
            "%s declares %r, which is not a real groove label, so it would be "
            "silently remapped" % (title, declared)
        )
