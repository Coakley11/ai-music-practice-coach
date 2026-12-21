"""Practice Melodies sit in each instrument's comfortable register, not at the top of what it can play.

User, 2026-11-30: "A note being within the instrument's playable range does not mean it belongs in an ordinary
melody." A tenor saxophone kept getting high D / E / F / F#. Profiles (``practice_melody_register_profiles``) give
each instrument a core tessitura, a comfortable extension, a rationed peak zone and a hard ceiling per level; the
composer aims at the core and the register fitting (``practice_melody_library.fit_to_register``) places octaves for
the core. All pitches below are WRITTEN (stored MIDI + written_offset, MIDI 60 = C4).
"""

from __future__ import annotations

import statistics
from unittest import mock

import pytest

import practice_melody_generator as generator
import practice_melody_library as library
from music_theory import transpose_sections_dict
from practice_melody_generator import generate_practice_melody, register_window
from practice_melody_register_profiles import (
    LEVELS,
    BARITONE_SAXOPHONE,
    BASS,
    CLARINET,
    FLUTE,
    GUITAR,
    SAXOPHONE,
    TROMBONE,
    TRUMPET,
    VOICE,
    is_climax_section,
    profile_for_instrument,
    written_level_register,
)

JAZZ_D = {"Head": ["Em7", "A7", "Dmaj7", "B7", "Em7", "A7", "Dmaj7", "Dmaj7"],
          "Bridge": ["Gm7", "C7", "F#m7", "B7", "Em7", "A7", "D6", "D6"]}
POP_C = {"Verse 1": ["C", "G", "Am", "F", "C", "G", "F", "C"], "Chorus 1": ["F", "G", "Em", "Am", "F", "G", "C", "C"]}
SONGS = {"jazz": (JAZZ_D, "D"), "pop": (POP_C, "C")}
# (instrument, written_offset): concert charts for the Bb / Eb instruments and written charts.
PLAYERS = [
    ("Tenor saxophone (Bb)", 2), ("Tenor saxophone (Bb)", 0), ("Alto saxophone (Eb)", 9), ("Alto saxophone (Eb)", 0),
    ("Clarinet", 2), ("Flute", 0), ("Trumpet", 2), ("Trombone", 0),
]
ALL_PROFILES = [SAXOPHONE, BARITONE_SAXOPHONE, CLARINET, FLUTE, TRUMPET, TROMBONE, GUITAR, BASS, VOICE]


def _written_sections(m, offset):
    return [(s.section_type or s.section_id, [(e.midi + offset, e.measure) for e in s.events if e.midi is not None])
            for s in m.sections]


def _assert_comfortable(m, instrument, offset, level, where):
    reg = written_level_register(instrument, level)
    notes = []
    for kind, written in _written_sections(m, offset):
        climax = is_climax_section(kind)
        peaks_per_group: dict[int, int] = {}
        for k, (w, bar) in enumerate(written):
            assert w <= reg.ceiling_for(climax), (where, kind, "above the ceiling", w)                       # (iv)
            assert w >= reg.floor, (where, kind, "below the floor", w)
            if reg.is_peak(w):
                peaks_per_group[bar // 4] = peaks_per_group.get(bar // 4, 0) + 1
                if k:
                    prev = written[k - 1][0]
                    assert not reg.is_peak(prev), (where, kind, "two peak-zone notes in a row", prev, w)       # (v)
                    assert w - prev <= reg.max_peak_approach, (where, kind, "leap into the peak zone", prev, w)
        assert max(peaks_per_group.values(), default=0) <= reg.peak_budget(climax), (where, kind, peaks_per_group)  # (iii)
        if level == "Beginner":
            assert not peaks_per_group, (where, kind, "a Beginner never gets peak-zone notes")
        notes += [w for w, _bar in written]
    assert notes
    med = statistics.median(notes)
    assert reg.core[0] <= med <= reg.core[1], (where, "median outside the core", med, reg.core)                   # (i)
    inside = sum(reg.floor <= w <= reg.comfortable_top for w in notes) / len(notes)
    assert inside >= 0.85, (where, "too much outside the comfortable register", inside)                         # (ii)


# --- the profiles themselves -------------------------------------------------------------------------


@pytest.mark.parametrize("profile", ALL_PROFILES, ids=lambda p: p.name)
def test_every_profile_is_coherent(profile):
    for level in LEVELS:
        reg = profile.levels[level]
        assert reg.floor <= reg.core[0] <= reg.core[1] <= reg.comfortable_top, (profile.name, level)
        assert reg.comfortable_top - reg.floor >= 11, (profile.name, level)     # every pitch class has an ordinary note
        assert reg.comfortable_top <= reg.ceiling <= reg.climax_ceiling, (profile.name, level)
        assert reg.climax_ceiling - reg.comfortable_top <= 12
        assert reg.peaks_per_phrase <= reg.climax_peaks_per_phrase
    beginner, intermediate, advanced = (profile.levels[level] for level in LEVELS)
    assert beginner.peaks_per_phrase == beginner.climax_peaks_per_phrase == 0
    assert beginner.ceiling == beginner.climax_ceiling      # no peak budget: nothing above the comfortable top is used
    assert beginner.climax_ceiling <= intermediate.climax_ceiling <= advanced.climax_ceiling


def test_saxophones_keep_the_palm_keys_for_peaks_and_never_reach_altissimo():
    for profile in (SAXOPHONE, BARITONE_SAXOPHONE):
        for level in LEVELS:
            assert profile.levels[level].climax_ceiling <= 89              # F6 at most (Advanced chorus); never F#6
    beginner, intermediate, advanced = (SAXOPHONE.levels[level] for level in LEVELS)
    assert beginner.comfortable_top <= 77 and beginner.ceiling <= 79       # F5; G5 ceiling, no peaks
    assert intermediate.comfortable_top <= 81 and intermediate.ceiling <= 84 and intermediate.climax_ceiling <= 86
    assert advanced.comfortable_top <= 84 and advanced.ceiling <= 88       # palm keys D6-E6 only as peaks
    assert all(reg.core[1] <= 79 for reg in SAXOPHONE.levels.values())     # ordinary phrases live below the palm keys


def test_clarinet_beginner_stays_below_the_break_and_flute_saves_its_top_for_advanced():
    assert CLARINET.levels["Beginner"].climax_ceiling < CLARINET.levels["Beginner"].register_break == 71
    assert CLARINET.levels["Advanced"].ceiling <= 84 and CLARINET.levels["Advanced"].climax_ceiling <= 86   # C6 / D6
    assert FLUTE.levels["Beginner"].ceiling <= 81                          # A5
    assert FLUTE.levels["Intermediate"].climax_ceiling <= 89 < FLUTE.levels["Advanced"].ceiling <= 93     # F6 / A6
    assert FLUTE.levels["Advanced"].climax_ceiling <= 95                   # B6


def test_instrument_names_find_their_profile():
    assert profile_for_instrument("Tenor saxophone (Bb)") is SAXOPHONE
    assert profile_for_instrument("Baritone saxophone (Eb)") is BARITONE_SAXOPHONE
    assert profile_for_instrument("Bass clarinet") is CLARINET
    assert profile_for_instrument("Trombone") is TROMBONE
    assert profile_for_instrument("Bass") is BASS and profile_for_instrument("Guitar") is GUITAR
    assert profile_for_instrument("Piano") is None and profile_for_instrument("") is None
    assert is_climax_section("Chorus") and not is_climax_section("Pre-Chorus") and not is_climax_section("Verse")


# --- register_window ---------------------------------------------------------------------------------


@pytest.mark.parametrize("instrument", ["Flute", "Clarinet", "Trumpet", "Alto saxophone (Eb)", "Tenor saxophone (Bb)",
                                        "Soprano saxophone (Bb)", "Baritone saxophone (Eb)", "Trombone"])
def test_register_window_is_never_anchored_at_the_top_of_the_instrument(instrument):            # (vi)
    from instrument_register_fit import comfortable_written_range

    for level in LEVELS:
        for offset in (0, 2, 9):
            lo, hi = register_window(level, instrument, offset)
            wlo, whi = comfortable_written_range(instrument, level)
            assert hi - lo >= 12
            assert lo + offset >= wlo and hi + offset <= whi
            # Not a slice off the top of the instrument: the window reaches down to the comfortable floor (or the
            # instrument's own bottom) and below the core tessitura, wherever the shared table caps its top.
            reg = written_level_register(instrument, level)
            assert lo + offset <= max(reg.floor, wlo), (instrument, level, offset, (lo, hi), reg.floor, wlo)
            assert lo + offset <= reg.core[0], (instrument, level, offset, (lo, hi), reg.core)


def test_the_fallback_window_is_centred_not_pinned_to_the_top():
    # Without a profile the trombone's comfortable range (E2-F#4) barely overlaps the generic C4-D5 window: the
    # window used to be F#3-F#4, the top of the horn. It is now centred in the instrument's range.
    with mock.patch.object(generator, "_composition_register", return_value=None):
        lo, hi = register_window("Beginner", "Trombone")
    assert (lo, hi) != (54, 66)
    assert hi < 66 and abs((lo + hi) / 2 - (40 + 66) / 2) <= 1


def test_non_profiled_instruments_keep_the_level_window():
    for instrument in ("", "Piano", "Guitar", "Bass"):
        assert register_window("Beginner", instrument) == (60, 74)
        assert register_window("Advanced", instrument) == (55, 81)


# --- the melodies the player sees (resolve: composed once, refitted per instrument) ---------------------


@pytest.mark.parametrize("instrument,offset", PLAYERS)
@pytest.mark.parametrize("level", LEVELS)
def test_shown_melodies_live_in_the_comfortable_register(instrument, offset, level):
    for song, (sections, key) in SONGS.items():
        for style in ("Jazz swing", "Pop"):
            for shown in ("Eb", "A"):
                kw = dict(identity=f"pmreg::{song}", title=song, sections=sections, section_order=list(sections),
                          sections_key=key, key_center=shown, level=level, tempo_bpm=120, style=style)
                m = library.resolve({}, instrument=instrument, written_offset=offset, **kw)
                _assert_comfortable(m, instrument, offset, level, (song, style, shown))
                # Only octaves move: the tune, its rhythm and its chords are the instrument-free melody's.
                plain = library.resolve({}, **kw)
                assert [(e.measure, e.beat, e.duration_beats, None if e.midi is None else e.midi % 12)
                        for s in m.sections for e in s.events] == [
                    (e.measure, e.beat, e.duration_beats, None if e.midi is None else e.midi % 12)
                    for s in plain.sections for e in s.events]


def test_the_tenor_saxophone_no_longer_lives_at_the_top_of_its_window():
    # The palm keys D6-F#6 the musician reported are never reached (the shared comfortable table also caps the tenor
    # at Ab5), and notes above the core (E5) are occasional, not the tessitura.
    tops = []
    for shown in ("C", "Eb", "F#", "A"):
        m = library.resolve({}, identity="pmreg::tenor", title="t", sections=JAZZ_D, section_order=list(JAZZ_D),
                            sections_key="D", key_center=shown, level="Intermediate", tempo_bpm=120, style="Jazz swing",
                            instrument="Tenor saxophone (Bb)", written_offset=2)
        written = [e.midi + 2 for s in m.sections for e in s.events if e.midi is not None]
        tops.append(sum(w > 76 for w in written) / len(written))
        assert max(written) <= 80 and 64 <= statistics.median(written) <= 76
    assert max(tops) <= 0.2


def test_refitting_is_deterministic():
    kw = dict(identity="pmreg::det", title="t", sections=POP_C, section_order=list(POP_C), sections_key="C",
              key_center="F#", level="Advanced", tempo_bpm=100, style="Rock", instrument="Trumpet", written_offset=2)
    a, b = library.resolve({}, **kw), library.resolve({}, **kw)
    assert [e.midi for s in a.sections for e in s.events] == [e.midi for s in b.sections for e in s.events]


# --- the composer itself (generate_practice_melody with an instrument) ---------------------------------


@pytest.mark.parametrize("instrument,offset", PLAYERS)
@pytest.mark.parametrize("level", LEVELS)
def test_composed_melodies_aim_at_the_core(instrument, offset, level):
    for song, (sections, key) in SONGS.items():
        for style in ("Jazz swing", "Pop"):
            for shown in ("Eb", "A"):
                m = generate_practice_melody(song_id=song, song_title=song, sections=transpose_sections_dict(sections, key, shown),
                                             key_center=shown, level=level, style=style, instrument=instrument,
                                             written_offset=offset, seed=11)
                _assert_comfortable(m, instrument, offset, level, (song, style, shown))
                again = generate_practice_melody(song_id=song, song_title=song, sections=transpose_sections_dict(sections, key, shown),
                                                 key_center=shown, level=level, style=style, instrument=instrument,
                                                 written_offset=offset, seed=11)
                assert [e.midi for s in m.sections for e in s.events] == [e.midi for s in again.sections for e in s.events]


# --- piano and no instrument: pinned -------------------------------------------------------------------
# Generator 5 (tensions that resolve) changed these notes on purpose. Read note by note 2026-12-21: every tension falls
# by step to a chord tone, and both lines end on a chord tone.


SECTIONS_EM = {"A": ["Am7", "D7", "Gmaj7", "Cmaj7", "F#m7b5", "B7", "Em7", "Em7"]}


def test_no_instrument_composition_is_unchanged():                                               # (vii)
    m = generate_practice_melody(song_id="s", song_title="t", sections=SECTIONS_EM, key_center="Em", level="Intermediate", seed=3)
    assert [e.midi for s in m.sections for e in s.events if not e.is_rest] == [
        64, 67, 71, 69, 72, 76, 74, 74, 72, 72, 71, 69, 66, 69, 71, 75, 71, 71, 67, 64, 67, 67]


def test_piano_refitting_is_unchanged():                                                         # (vii)
    m = library.resolve({}, identity="pin", title="t", sections=SECTIONS_EM, section_order=["A"], sections_key="Em", key_center="Bb",
                        level="Advanced", tempo_bpm=100, style="Pop", instrument="Piano")
    assert [e.midi for s in m.sections for e in s.events if not e.is_rest] == [
        75, 73, 75, 73, 72, 70, 72, 66, 68, 72, 68, 68, 70, 72, 73, 75, 73, 72, 70, 69, 70, 69, 67, 70, 72, 73, 72, 70, 70, 73]
