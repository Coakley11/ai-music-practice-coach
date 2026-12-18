"""Plausible *sounding* pitch range of the selected instrument, for pitch analysis.

Reuses the app's shared per-instrument register table (``music_coach_ami.notation_profile`` via
``chord_navigation_notation.instrument_register``, read-only) and the transposition registry
(``instrument_transposition``), so no instrument gets a one-off hard-coded range here.

Melodic, monophonic instruments (flute, clarinet, saxophones, trumpet, trombone, voice …) get
their sounding range; chordal / full-range instruments (piano, guitar, bass…) keep the generic
analysis window, because a narrow window would hide real notes.
"""

from __future__ import annotations

GENERIC_RANGE = (36, 96)  # C2 .. C7: the analysers' default window
_MARGIN_HIGH = 4  # nothing is added below an instrument's bottom note: that is where bleed lives
# Families the shared register table actually covers with their own profile; anything else
# (piano, guitar, bass, voice, strings …) keeps the generic window.
_MELODIC = ("flute", "piccolo", "clarinet", "sax", "trumpet", "flugel", "cornet", "trombone")


# What these instruments really SOUND, bottom note to a comfortable top (concert pitch). 2026-12-17: the shared
# register table holds WRITTEN notes, and names such as "Tenor saxophone (Bb)" carried no transposition here, so a
# tenor was searched from B flat 3 although it sounds down to A flat 2 - its low notes were never heard.
# First match wins, so the more specific name comes first.
_SOUNDING: tuple[tuple[tuple[str, ...], tuple[int, int]], ...] = (
    (("soprano", "sax"), (56, 91)),
    (("tenor", "sax"), (44, 81)),
    (("bari", "sax"), (36, 73)),
    (("alto", "sax"), (49, 86)),
    (("bass clarinet",), (34, 77)),
    (("bb clarinet",), (50, 94)),
    (("clarinet (bb)",), (50, 94)),
    (("bb trumpet",), (52, 87)),
    (("trumpet (bb)",), (52, 87)),
    (("flugel",), (52, 84)),
    (("cornet",), (52, 86)),
    (("trombone",), (40, 77)),
    (("piccolo",), (74, 108)),
    (("alto flute",), (55, 94)),
)


def _sounding_shift(instrument: str) -> int:
    """Semitones the written part sits above sounding pitch (0 for concert instruments)."""
    try:
        from instrument_transposition import get_instrument_transposition_simple

        return int(get_instrument_transposition_simple(instrument).get("semitones_up") or 0)
    except Exception:
        return 0


def sounding_pitch_range(instrument: str) -> tuple[int, int, bool]:
    """(low_midi, high_midi, instrument_specific) in sounding pitch, with a small margin."""
    name = str(instrument or "").strip()
    if not name or not any(word in name.lower() for word in _MELODIC):
        return GENERIC_RANGE[0], GENERIC_RANGE[1], False
    low = name.lower()
    for words, (lo, hi) in _SOUNDING:
        if all(w in low for w in words):
            return lo, hi, True
    try:
        from chord_navigation_notation import instrument_register
        from music_coach_ami.notation_profile import notation_profile_for_instrument  # read-only

        envelope = "playable" in str(notation_profile_for_instrument(name).register_hint or "").lower()
        # A profile that *is* the playable envelope (flute: C4..C7) gives the true bottom note;
        # a "comfortable middle" profile (clarinet, sax …) does not, so its widened bottom is used.
        lo, _hi, _start = instrument_register(name, "Beginner" if envelope else "Advanced")
        _lo, hi, _start = instrument_register(name, "Advanced")  # the widest playable top
    except Exception:
        return GENERIC_RANGE[0], GENERIC_RANGE[1], False
    shift = _sounding_shift(name)
    lo, hi = int(lo) - shift, int(hi) - shift + _MARGIN_HIGH
    if hi - lo < 12:
        return GENERIC_RANGE[0], GENERIC_RANGE[1], False
    return lo, hi, True


__all__ = ["GENERIC_RANGE", "sounding_pitch_range"]
