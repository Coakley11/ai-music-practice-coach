"""Written chord names for a transposing instrument, spelled the way the part is read.

A transposing part moves every chord by the instrument's INTERVAL - letters and semitones together (alto saxophone: up a major sixth,
five letter names) - so the composer's spelling carries over: concert F#m7b5 is D#m7b5 for alto, concert Am7 is F#m7. Naming each
chord from the written KEY SIGNATURE instead (alto in A-flat reads in F, a flat key) turned a sharp-key bridge into Gbm7 / Ebm7b5 /
Ab7 / Dbmaj7 and dragged the notes into Gb / Fb spellings (found 2026-12-05 on All the Things You Are's bridge).

Only when moving by letters would need a double sharp or double flat on a root (rare: an already-awkward concert name) does the
previous key-signature spelling stay.
"""

from __future__ import annotations

from typing import Any


def interval_letters(semis: int) -> int:
    """Letter steps for a transposition of ``semis`` semitones: M6 (9) -> 5, M2 (2) -> 1, P5 (7) -> 4, m3 (3) -> 2."""
    s = int(semis) % 12
    return round(s * 7 / 12) % 7


def written_chord_name(concert_chord: str, semis: int, *, fallback: Any = None) -> str:
    """``concert_chord`` as the part reads it, ``semis`` semitones up; ``fallback(chord)`` gives the old spelling when letters can't."""
    chord = str(concert_chord or "").strip()
    if not chord or int(semis) % 12 == 0:
        return chord
    try:
        from ami_backing_exercise import transpose_chord

        out = transpose_chord(chord, interval_letters(semis), int(semis) % 12)
    except Exception:
        out = ""
    root = out[:2] if out[1:2] in ("#", "b") else out[:1]
    if out and root and len(root) <= 2 and "##" not in out and "bb" not in out.replace("b5", "").replace("b9", "").replace("b13", ""):
        return out
    return fallback(chord) if callable(fallback) else chord
