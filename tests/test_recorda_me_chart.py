"""Recorda Me - Joe Henderson: the form, the harmony, and the caveats.

Sources behind these expectations (recorded so a future reader can judge them,
not just re-run them):

* **Learn Jazz Standards** bar-lined chord chart, C-instrument edition, with
  each chord symbol mapped to a bar and beat from the engraving's own
  rhythm-slash positions.  Its Eb edition was decoded separately and
  transposed back (written ``F#m7`` sounds concert ``Am7``) and agrees slot for
  slot, which checks the extraction rather than the publisher.
* **Jazzadvice**: "Bb major moves to Bb minor... Ab Major moves to Ab minor",
  a ii-V whose ii is "a half step above the previous chord", and "an altered E7
  sound" at the end.  Also: "each 4 measure piece of the tune is a new section,
  not repeating anything that came before it."
* **TrueFire**: the path Bb, Ab, Gb then Gm, C, F, E7 altered.
* **Peter Spitzer**: the tune opens on two extended minor chords a minor third
  apart, "4 bars of each chord".
* **Jazz Video Lessons**: a "10-bar ambiguous modal vamp" intro, a 16-bar head,
  and an A section alternating "between A minor and C minor Dorian".

Two things are deliberately NOT asserted as facts about the recording, because
no source read states them: the tempo, and any change of feel between sections.
The tests below pin them as *labelled defaults* instead, so that a later change
has to be deliberate.
"""

from __future__ import annotations

import pytest

from backing_audio import chord_notes
from chart_level_arrangement import keeps_full_form, resolve_level_chart
from song_catalog.catalog import curated_song_records

LEVELS = ("Beginner", "Intermediate", "Advanced")
PC = {"C": 0, "C#": 1, "Db": 1, "D": 2, "Eb": 3, "E": 4, "F": 5, "F#": 6,
      "Gb": 6, "G": 7, "Ab": 8, "A": 9, "Bb": 10, "B": 11}


@pytest.fixture(scope="module")
def rec():
    for row in curated_song_records():
        if (row.get("title") or "").strip().lower() == "recorda me":
            return row
    raise AssertionError("Recorda Me is not in the catalog")


def _pcs(symbol: str) -> set[int]:
    """Sounding pitch classes, slash bass included."""
    out = {n % 12 for n in chord_notes(symbol)}
    parts = symbol.split("/")
    if len(parts) == 2 and len(parts[1]) <= 2:
        out |= {chord_notes(parts[1])[0] % 12}
    return out


def _cells(rec, level, section):
    _v, secs = resolve_level_chart(rec, level)
    return list(secs[section])


def _bars(cells, beats_per_bar=4):
    """Chart cells -> bars, counting ``|`` as an in-bar split."""
    total = 0.0
    for cell in cells:
        parts = str(cell).split("|")
        weights = [float(p.split(":", 1)[1]) for p in parts if ":" in p]
        total += (sum(weights) / beats_per_bar) if weights else 1.0
    return total


class TestItIsActuallyInTheCatalog:
    def test_the_song_is_reachable(self, rec):
        assert rec["artist"] == "Joe Henderson"
        assert rec["genre"] == "Jazz"

    def test_it_is_no_longer_the_generic_placeholder(self, rec):
        """It used to exist only as a shell sharing a template with ~20 tunes."""
        from song_catalog.bulk_songs import _JAZZ_MINOR_II_V

        head = _cells(rec, "Intermediate", "Head")
        assert head != list(_JAZZ_MINOR_II_V["A Section"])
        assert head != list(_JAZZ_MINOR_II_V["B Section"])

    def test_no_other_catalog_song_shares_this_chart(self, rec):
        mine = tuple(sorted((k, tuple(v)) for k, v in rec["sections"].items()))
        twins = [
            r["title"]
            for r in curated_song_records()
            if tuple(sorted((k, tuple(v)) for k, v in (r.get("sections") or {}).items()))
            == mine
        ]
        assert twins == ["Recorda Me"], twins


class TestTheConcertKeyIsAMinor:
    def test_the_stored_key(self, rec):
        assert rec["key"] == "Am"

    def test_the_declared_concert_key(self, rec):
        analysis = (rec["extensions"] or {}).get("harmonic_analysis") or {}
        assert analysis.get("concert_key") == "Am"

    def test_the_head_begins_and_ends_on_a_minors_own_chords(self, rec):
        head = _cells(rec, "Intermediate", "Head")
        assert head[0] == "Am7"
        # the last bar is the dominant of A minor, not of anything else.
        # The engine spells the leading tone G# as Ab; it is the same pitch.
        assert head[-1].startswith("E7")
        assert PC["Ab"] in _pcs(head[-1]), "the leading tone must sound"


class TestTheFormIsTenPlusSixteen:
    def test_the_intro_is_ten_bars(self, rec):
        for level in LEVELS:
            assert _bars(_cells(rec, level, "Intro")) == 10.0, level

    def test_the_head_is_sixteen_bars(self, rec):
        for level in LEVELS:
            assert _bars(_cells(rec, level, "Head")) == 16.0, level

    def test_the_intro_is_a_separate_section_from_the_head(self, rec):
        order = rec["section_order"]
        assert order[0] == "Intro"
        assert "Head" in order
        assert _cells(rec, "Intermediate", "Intro") != _cells(
            rec, "Intermediate", "Head"
        )

    def test_the_improvisation_form_repeats_the_head_not_the_intro(self, rec):
        """A solo chorus must be the head's changes, with no intro in it."""
        head = _cells(rec, "Intermediate", "Head")
        assert _cells(rec, "Intermediate", "Solo Form") == head
        assert _cells(rec, "Intermediate", "Head Out") == head
        intro = _cells(rec, "Intermediate", "Intro")
        assert rec["section_order"].count("Intro") == 1
        assert intro not in (
            _cells(rec, "Intermediate", "Solo Form"),
            _cells(rec, "Intermediate", "Head Out"),
        )

    def test_every_level_keeps_the_whole_form(self, rec):
        for level in ("Beginner", "Intermediate"):
            assert keeps_full_form(rec, level), level
        for level in LEVELS:
            _v, secs = resolve_level_chart(rec, level)
            assert set(secs) == set(rec["section_order"]), level

    def test_all_three_levels_share_one_bar_grid(self, rec):
        """Levels may change colour, never the grid - otherwise playback resyncs."""
        for section in rec["section_order"]:
            lengths = {level: len(_cells(rec, level, section)) for level in LEVELS}
            assert len(set(lengths.values())) == 1, (section, lengths)
            bars = {level: _bars(_cells(rec, level, section)) for level in LEVELS}
            assert len(set(bars.values())) == 1, (section, bars)


class TestTheSignatureHarmony:
    def test_the_opening_is_four_bars_of_a_minor(self, rec):
        assert _cells(rec, "Intermediate", "Head")[:4] == ["Am7"] * 4

    def test_the_second_four_bars_sit_on_c_minor(self, rec):
        """Spitzer: 'four bars of each chord'; the area is C minor, not a ii-V."""
        bars_5_to_8 = _cells(rec, "Intermediate", "Head")[4:8]
        assert bars_5_to_8[:3] == ["Cm7"] * 3
        assert bars_5_to_8[3].startswith("Cm7")

    def test_the_c_minor_is_a_minor_third_above_the_a_minor(self, rec):
        head = _cells(rec, "Intermediate", "Head")
        assert (PC["C"] - PC["A"]) % 12 == 3
        assert PC["Eb"] in _pcs(head[4]), "C minor needs its minor third"

    def test_the_descent_falls_by_whole_steps(self, rec):
        """Bb -> Ab -> Gb, each major seventh becoming the next key's ii."""
        head = _cells(rec, "Intermediate", "Head")
        assert head[8] == "Bbmaj7"
        assert head[9] == "Bbm7|Eb7"
        assert head[10] == "Abmaj7"
        assert head[11] == "Abm7|Db7"
        assert head[12] == "Gbmaj7"
        roots = [PC["Bb"], PC["Ab"], PC["Gb"]]
        assert [(roots[i] - roots[i + 1]) % 12 for i in range(2)] == [2, 2]

    def test_each_major_seventh_turns_into_the_ii_of_the_next_key(self, rec):
        """Bbmaj7 -> Bbm7 is the pivot; Bbm7-Eb7 is the ii-V of Ab."""
        head = _cells(rec, "Intermediate", "Head")
        for maj_bar, pivot_bar, landing in ((8, 9, 10), (10, 11, 12)):
            maj = head[maj_bar]
            pivot, dominant = head[pivot_bar].split("|")
            assert maj[:2] == pivot[:2], (maj, pivot)  # same root, major -> minor
            # the dominant is a fourth below the chord it lands on
            landing_root = head[landing][:2].rstrip("m").rstrip("a")
            assert (PC[dominant[:2]] - PC[landing_root]) % 12 == 7, (dominant, landing)

    def test_the_turnaround_lands_on_f_then_the_altered_dominant(self, rec):
        head = _cells(rec, "Intermediate", "Head")
        assert head[13] == "Gm7|C7"
        assert head[14] == "Fmaj7"
        assert head[15] == "E7#9"

    def test_the_intro_vamp_alternates_a_minor_and_b_minor(self, rec):
        assert _cells(rec, "Intermediate", "Intro")[:4] == [
            "Am7", "Bm7", "Am7", "Bm7",
        ]

    def test_the_intro_turns_toward_bb_before_returning(self, rec):
        intro = _cells(rec, "Intermediate", "Intro")
        assert intro[5] == "C7/G"
        assert intro[6] == "Fmaj7"
        assert intro[7] == "Bbmaj7"
        assert intro[8] == "Am7|G"
        assert intro[9] == "Am7"

    def test_the_slash_bass_in_the_intro_actually_sounds(self, rec):
        assert PC["G"] in _pcs("C7/G")


class TestTheLevelsDoNotChangeAnyChordsQuality:
    """The Iris and Kiss Me lesson: a simplification must not re-colour a chord."""

    def test_no_level_loses_a_thirds_quality(self, rec):
        want = {  # root -> is minor, for every root used in this chart
            "Am": True, "Cm": True, "Bbm": True, "Abm": True, "Bm": True,
            "Gm": True, "Bb": False, "Ab": False, "Gb": False, "F": False,
            "C": False, "Eb": False, "Db": False, "E": False, "G": False,
        }
        for level in LEVELS:
            _v, secs = resolve_level_chart(rec, level)
            for section, cells in secs.items():
                for cell in cells:
                    for part in str(cell).split("|"):
                        symbol = part.split(":")[0]
                        head = symbol.split("/")[0]
                        root = head[:2] if head[1:2] in "#b" else head[:1]
                        minor = head[len(root):].startswith("m") and not head[
                            len(root):
                        ].startswith("maj")
                        key = root + ("m" if minor else "")
                        assert key in want, (level, section, symbol)
                        third = (PC[root] + (3 if want[key] else 4)) % 12
                        assert third in _pcs(symbol), (
                            "%s at %s (%s) has lost its third" % (symbol, level, section)
                        )

    def test_the_final_dominant_keeps_its_leading_tone_at_every_level(self, rec):
        """E7 is the V of A minor: without G# it stops resolving."""
        for level in LEVELS:
            last = _cells(rec, level, "Head")[-1]
            assert PC["Ab"] in _pcs(last), (level, last)

    def test_advanced_adds_colour_without_leaving_the_mode(self, rec):
        """A Dorian has no C#, so Bm must not become Bm9 in the vamp."""
        intro_adv = _cells(rec, "Advanced", "Intro")
        for cell in intro_adv:
            for part in cell.split("|"):
                if part.startswith("Bm"):
                    assert PC["C#"] not in _pcs(part), part

    def test_beginner_keeps_the_dominants_as_dominants(self, rec):
        head_beg = _cells(rec, "Beginner", "Head")
        assert head_beg[7].endswith("F7")
        assert "Eb7" in head_beg[9]
        assert "Db7" in head_beg[11]
        assert "C7" in head_beg[13]

    def test_every_symbol_in_every_level_voices(self, rec):
        for level in LEVELS:
            _v, secs = resolve_level_chart(rec, level)
            for cells in secs.values():
                for cell in cells:
                    for part in str(cell).split("|"):
                        symbol = part.split(":")[0]
                        assert chord_notes(symbol), (level, symbol)

    def test_no_enharmonic_root_is_introduced(self, rec):
        for level in LEVELS:
            _v, secs = resolve_level_chart(rec, level)
            for cells in secs.values():
                for cell in cells:
                    for part in str(cell).split("|"):
                        assert part[:2] not in {"E#", "B#", "Fb", "Cb"}, part


class TestTheCaveatsAreRecordedInTheData:
    """What is uncertain must stay visibly uncertain, not harden into a claim."""

    def test_the_disputed_bar_eight_is_the_sourced_reading(self, rec):
        """The bar-lined chart gives the dominant only beats 3-4 of bar 8.

        If a second bar-lined source later shows Cm7 and F7 two bars each, this
        is the assertion to change - deliberately, with that source named.
        """
        assert _cells(rec, "Intermediate", "Head")[7] == "Cm7|F7"

    def test_the_disputed_slot_is_flagged_in_the_notes(self, rec):
        notes = (rec["extensions"] or {}).get("arrangement_notes") or ""
        assert "UNRESOLVED" in notes
        assert "two beats" in notes

    def test_the_tempo_is_labelled_a_practice_default(self, rec):
        """No source read states Page One's tempo, so nothing may imply one."""
        ext = rec["extensions"] or {}
        assert ext.get("default_bpm") == 140
        assert (ext.get("chart_confidence") or {}).get("tempo") == "practice-default"
        assert "PRACTICE DEFAULT" in (ext.get("arrangement_notes") or "").upper()

    def test_no_groove_change_is_declared(self, rec):
        """No source documents a Latin-to-swing move; two say one feel."""
        ext = rec["extensions"] or {}
        assert ext.get("default_groove") == "Bossa nova"
        assert "NO GROOVE CHANGE" in (ext.get("arrangement_notes") or "").upper()
        assert "section_grooves" not in ext
        assert "groove_changes" not in ext

    def test_the_meter_is_four_four(self, rec):
        assert (rec["extensions"] or {}).get("time_signature") == "4/4"
