"""Where a generated Practice Melody should live on each instrument: comfortable-register profiles.

User, 2026-11-30: "A note being within the instrument's playable range does not mean it belongs in an ordinary
melody." Generated melodies kept sitting at the top of the instrument's window (a tenor saxophone repeatedly on its
high D / E / F / F#). This module is the single source of truth for *idiomatic* register choice. For each instrument
family and level it says:

* ``core``          - the tessitura most notes of an ordinary phrase should live in;
* ``comfortable``   - (floor, top): core plus the comfortable extension on either side. Every ordinary note lies here;
* ``ceiling``       - the hard top for an ordinary section. Notes above ``comfortable[1]`` up to the ceiling form the
                      **peak zone**: allowed only as occasional expressive peaks (a limited number per 4-bar phrase,
                      never two in a row, never reached by a large leap, none at all for a Beginner);
* ``climax_ceiling``- the hard top in a chorus / climax section, which may peak a little higher;
* ``peaks_per_phrase`` / ``climax_peaks_per_phrase`` - how many peak-zone notes one 4-bar phrase may have;
* ``max_peak_approach`` - the largest upward leap allowed INTO a peak-zone note (a climax is approached, not jumped to).

Pitch domain: **written** MIDI, MIDI 60 = C4 (middle C, one ledger line below the treble staff). Bass-clef
instruments (trombone, bass) are given in the pitch their part is written at (bass guitar and guitar sound an octave
lower than written). When a melody is held in another domain (a concert-pitch chart shown for a transposing
instrument), :func:`level_register` subtracts the app's ``written_offset`` (see ``practice_melody_session``), so a
range check never compares concert pitch with written pitch.

Musical reasoning behind the numbers (all written pitch):

* Saxophones share one fingering system and one written range (Bb3-F6), so alto, tenor and soprano share a table.
  Low Bb3, the staff E4-F5, the palm keys D6-F#6, altissimo above. An ordinary phrase lives around the staff and
  just above it (E4-D5 Beginner, E4-E5 Intermediate, F4-G5 Advanced). The palm-key notes are occasional peaks only
  (C6 at Intermediate, C6-E6 at Advanced, F6 only in an Advanced chorus); F#6 and altissimo are never generated.
  A Beginner stays inside D4-F5 with no peaks. The baritone uses the same written numbers, clamped by the app's
  comfortable table (C#5).
* Clarinet: chalumeau E3-F#4, throat tones G4-Bb4, the break, clarion B4-C6. A Beginner stays below the break
  (chalumeau and throat, no crossings); Intermediate and Advanced cross into the clarion with a small cost per
  crossing (so a line does not zig-zag across the break), and only Advanced peaks reach C6 (D6 in a chorus).
* Flute: the bottom octave is weak, so the core starts higher than on the reeds and the normal register runs up to
  about G6; D6-E6 (Intermediate) and G6-A6 (Advanced) are climaxes only.
* Trumpet: core around the staff (C4-C5 rising to E4-F5 at Advanced); endurance and accuracy limit the top, so
  peaks are G5 (Intermediate) to A5 / C6-in-a-chorus (Advanced), approached by small intervals.
* Trombone (bass clef): core Bb2-F3 rising to C3-D4; D4-F4 (Intermediate) and F4-Bb4 (Advanced) are peaks.
* Guitar (written, sounds 8vb) and bass (written, sounds 8vb): first/fifth-position melody registers; these reproduce
  the windows the library used before (Beginner G3-D5 / E2-G3, and so on), now with a core and peak budget inside.
* Voice (untrained, treble-written): the level windows the app already used, with a core around D4-C5.
* Piano and unknown instruments have no profile: their behaviour is unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Mapping

PROFILE_VERSION = "comfort-registers-20261130b"

LEVELS = ("Beginner", "Intermediate", "Advanced")

# Section types that may peak a little higher (a chorus is where a melody is allowed its climax).
_CLIMAX_WORDS = ("chorus", "refrain", "hook", "climax", "shout")


@dataclass(frozen=True)
class LevelRegister:
    """One instrument's register plan at one level (see the module docstring)."""

    core: tuple[int, int]
    comfortable: tuple[int, int]
    ceiling: int
    climax_ceiling: int
    peaks_per_phrase: int
    climax_peaks_per_phrase: int
    max_peak_approach: int
    # First note above a register break that costs something to cross often (clarinet B4), else None.
    register_break: int | None = None

    @property
    def floor(self) -> int:
        return int(self.comfortable[0])

    @property
    def comfortable_top(self) -> int:
        return int(self.comfortable[1])

    def ceiling_for(self, climax: bool = False) -> int:
        return int(self.climax_ceiling if climax else self.ceiling)

    def peak_budget(self, climax: bool = False) -> int:
        return int(self.climax_peaks_per_phrase if climax else self.peaks_per_phrase)

    def is_peak(self, midi: int) -> bool:
        return int(midi) > self.comfortable_top

    def window(self) -> tuple[int, int]:
        """(lowest, highest) any note may be: the floor and the chorus ceiling."""
        return self.floor, int(self.climax_ceiling)

    def shifted(self, offset: int) -> "LevelRegister":
        """The same register in a domain ``offset`` semitones BELOW written pitch (a concert-pitch chart)."""
        o = int(offset)
        if not o:
            return self
        return replace(
            self,
            core=(self.core[0] - o, self.core[1] - o),
            comfortable=(self.comfortable[0] - o, self.comfortable[1] - o),
            ceiling=self.ceiling - o,
            climax_ceiling=self.climax_ceiling - o,
            register_break=None if self.register_break is None else self.register_break - o,
        )

    def clamped(self, low: int, high: int) -> "LevelRegister":
        """Kept inside a hard window, while every pitch class still has a non-peak note (comfortable >= 12 wide)."""
        floor = max(self.floor, int(low))
        climax = max(floor + 11, min(int(self.climax_ceiling), int(high)))
        ceiling = max(floor + 11, min(int(self.ceiling), climax))
        top = min(self.comfortable_top, ceiling)
        if top - floor < 11:
            top = min(ceiling, floor + 11)
        core_lo = min(max(self.core[0], floor), top)
        core_hi = max(min(self.core[1], top), core_lo)
        return replace(self, core=(core_lo, core_hi), comfortable=(floor, top), ceiling=ceiling, climax_ceiling=climax)


@dataclass(frozen=True)
class RegisterProfile:
    name: str
    levels: Mapping[str, LevelRegister]
    # True: the composer itself aims at the core (melodic winds, voice). False: only the fitting uses the profile
    # (guitar and bass, whose composition has always used the plain level window).
    shapes_composition: bool = True


def _levels(beginner: LevelRegister, intermediate: LevelRegister, advanced: LevelRegister) -> dict[str, LevelRegister]:
    return {"Beginner": beginner, "Intermediate": intermediate, "Advanced": advanced}


L = LevelRegister

# Written pitch. Columns: core, comfortable (floor, top), ceiling, chorus ceiling, peaks / 4 bars, chorus peaks,
# largest leap into a peak. A Beginner has no peak budget, so notes between the comfortable top and the ceiling never
# occur for a Beginner. The shared ``instrument_register_fit.comfortable_written_range`` table still caps some of
# these windows (register_window intersects with it): tenor sax Ab5 (all levels), alto B5 (Int / Adv), soprano C6 /
# Eb6 (Int / Adv), baritone sax C#5, clarinet Advanced chorus C#6, flute Intermediate C6, trumpet Advanced chorus
# B5, trombone Advanced F#4.
SAXOPHONE = RegisterProfile("saxophone", _levels(
    L((64, 74), (62, 77), 79, 79, 0, 0, 5),        # E4-D5 core; D4-F5; ceiling G5, no peaks
    L((64, 76), (60, 81), 84, 86, 1, 2, 7),        # E4-E5 core; C4-A5; peaks to C6 (C#6/D6 in a chorus)
    L((65, 79), (58, 84), 88, 89, 2, 3, 9),        # F4-G5 core; Bb3-C6; palm-key peaks to E6 (F6 chorus); never F#6
))
# Same written numbers as the other saxophones (one fingering system); the shared comfortable table clamps it to
# Bb3-C#5, so in practice its window, core and peaks are cut off at C#5.
BARITONE_SAXOPHONE = RegisterProfile("baritone saxophone", dict(SAXOPHONE.levels))
CLARINET = RegisterProfile("clarinet", _levels(
    L((55, 67), (54, 70), 70, 70, 0, 0, 5, 71),    # chalumeau + throat: never crosses the break
    L((57, 74), (54, 77), 79, 81, 1, 2, 7, 71),    # into the low clarion; peaks G5 (A5 in a chorus)
    L((57, 79), (54, 81), 84, 86, 2, 3, 9, 71),    # clarion to A5; peaks to C6 (D6 in a chorus)
))
FLUTE = RegisterProfile("flute", _levels(
    L((65, 77), (62, 79), 81, 81, 0, 0, 5),        # F4-F5 core; D4-G5; ceiling A5, no peaks
    L((67, 81), (62, 86), 88, 89, 1, 2, 7),        # G4-A5 core; D4-D6; peaks to E6 (F6 in a chorus)
    L((69, 86), (62, 91), 93, 95, 2, 3, 9),        # A4-D6 core; D4-G6; peaks to A6 (B6 in a chorus)
))
TRUMPET = RegisterProfile("trumpet", _levels(
    L((60, 72), (58, 74), 76, 76, 0, 0, 5),        # C4-C5 core; Bb3-D5; ceiling E5, no peaks
    L((62, 74), (57, 77), 79, 81, 1, 2, 5),        # D4-D5 core; A3-F5; peaks to G5 (A5 in a chorus), small approach
    L((64, 77), (55, 79), 81, 84, 2, 3, 7),        # E4-F5 core; G3-G5; peaks to A5 (C6 in a chorus)
))
TROMBONE = RegisterProfile("trombone", _levels(
    L((46, 53), (41, 58), 60, 60, 0, 0, 5),        # bass clef: Bb2-F3 core; F2-Bb3; ceiling C4, no peaks
    L((46, 58), (41, 62), 65, 65, 1, 2, 5),        # Bb2-Bb3 core; F2-D4; peaks to F4
    L((48, 62), (40, 65), 70, 70, 2, 3, 7),        # C3-D4 core; E2-F4; peaks to Bb4
))
GUITAR = RegisterProfile("guitar", _levels(
    L((57, 71), (55, 74), 74, 74, 0, 0, 7),        # written G3-D5 (sounds 8vb)
    L((57, 72), (52, 74), 76, 76, 1, 2, 9),
    L((57, 74), (52, 76), 77, 79, 2, 3, 12),
), shapes_composition=False)
BASS = RegisterProfile("bass", _levels(
    L((40, 52), (40, 55), 55, 55, 0, 0, 7),        # written E2-G3 (sounds 8vb)
    L((40, 55), (40, 57), 59, 60, 1, 2, 9),
    L((43, 57), (40, 60), 62, 64, 2, 3, 12),
), shapes_composition=False)
VOICE = RegisterProfile("voice", _levels(
    L((62, 72), (60, 74), 74, 74, 0, 0, 5),
    L((62, 72), (59, 74), 76, 77, 1, 2, 7),
    L((62, 74), (57, 76), 77, 79, 2, 3, 9),
))

del L


def profile_for_instrument(instrument: str) -> RegisterProfile | None:
    """The comfortable-register profile for an instrument name, or None (piano, unknown: behaviour unchanged)."""
    name = str(instrument or "").strip().lower()
    if not name:
        return None
    if "sax" in name:
        return BARITONE_SAXOPHONE if "bari" in name else SAXOPHONE
    if "clarinet" in name:
        return CLARINET
    if "flute" in name or "piccolo" in name:
        return FLUTE
    if any(w in name for w in ("trumpet", "flugel", "cornet")):
        return TRUMPET
    if "trombone" in name:
        return TROMBONE
    if "guitar" in name:
        return GUITAR
    if "bass" in name and "bassoon" not in name:
        return BASS
    if any(w in name for w in ("voice", "vocal", "sing")):
        return VOICE
    if name in {"alto", "tenor", "soprano", "baritone"}:
        return BARITONE_SAXOPHONE if name == "baritone" else SAXOPHONE
    return None


def _level(level: str) -> str:
    text = str(level or "").strip().title()
    return text if text in LEVELS else "Intermediate"


def written_level_register(instrument: str, level: str) -> LevelRegister | None:
    """The written-pitch register plan for ``instrument`` at ``level`` (None without a profile)."""
    profile = profile_for_instrument(instrument)
    if profile is None:
        return None
    return profile.levels[_level(level)]


def level_register(
    instrument: str, level: str, written_offset: int = 0, window: tuple[int, int] | None = None
) -> LevelRegister | None:
    """The register plan in the melody's own pitch domain (``written_offset`` below written pitch), optionally
    clamped into a hard ``window`` in that domain."""
    reg = written_level_register(instrument, level)
    if reg is None:
        return None
    reg = reg.shifted(int(written_offset or 0))
    if window is not None:
        reg = reg.clamped(int(window[0]), int(window[1]))
    return reg


def is_climax_section(section_type_or_name: str) -> bool:
    """True for a chorus / refrain / hook / climax section, which may peak a little higher."""
    s = str(section_type_or_name or "").lower()
    return "pre-chorus" not in s and "prechorus" not in s and any(w in s for w in _CLIMAX_WORDS)


__all__ = (
    "BARITONE_SAXOPHONE", "BASS", "CLARINET", "FLUTE", "GUITAR", "LEVELS", "LevelRegister", "PROFILE_VERSION",
    "RegisterProfile", "SAXOPHONE", "TROMBONE", "TRUMPET", "VOICE", "is_climax_section", "level_register",
    "profile_for_instrument", "written_level_register",
)
