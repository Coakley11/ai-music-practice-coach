"""Transformations of an imported (MusicXML) melody - pure functions over ``ImportedScore`` (AMI phase 2, Stage E).

E1 - transposition. Every note moves by a LETTER distance and a SEMITONE distance together, so spelling follows the key (F# up a
whole step is G#, E# in F# minor becomes F## in G# minor), and nothing else changes: durations, rests, ties, bar lines, pickup,
chord-symbol positions. The key signature is the moved tonic's own (a key that would need more than seven accidentals - A# major -
is replaced by its enharmonic, Bb major). Written versus sounding pitch: a score carries its part's transposition
(``transpose_chromatic`` / ``transpose_diatonic``, written -> sounding); re-expressing it for another instrument moves the written
notes by the difference and records the new transposition.

Everything here is computed from the score it is given; callers always pass the ORIGINAL reviewed score, never a previous result,
so repeated requests cannot accumulate error.
"""

from __future__ import annotations

import copy
import re
from fractions import Fraction
from typing import Any, Iterable

from music_coach_ami.musicxml_import import ImportedScore, key_name

LETTERS = "CDEFGAB"
PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_ACC_TEXT = {-2: "bb", -1: "b", 0: "", 1: "#", 2: "##"}
_MAJOR_FIFTHS = {"Cb": -7, "Gb": -6, "Db": -5, "Ab": -4, "Eb": -3, "Bb": -2, "F": -1, "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5,
                 "F#": 6, "C#": 7}
_MINOR_FIFTHS = {"Ab": -7, "Eb": -6, "Bb": -5, "F": -4, "C": -3, "G": -2, "D": -1, "A": 0, "E": 1, "B": 2, "F#": 3, "C#": 4, "G#": 5,
                 "D#": 6, "A#": 7}

# written minus sounding, as (letters, semitones): the verified instrument offsets (scale_pattern_harmony._OFFSETS) with their
# letter distance, so a part can be re-expressed for another instrument with correct spelling
INSTRUMENT_OFFSETS: dict[str, tuple[int, int]] = {
    "flute": (0, 0), "piano": (0, 0), "violin": (0, 0), "concert pitch": (0, 0),
    "alto saxophone": (5, 9), "tenor saxophone": (8, 14), "soprano saxophone": (1, 2), "baritone saxophone": (12, 21),
    "trumpet": (1, 2), "clarinet": (1, 2), "bass guitar": (7, 12),
}

INTERVALS: dict[str, tuple[int, int]] = {     # name -> (letters, semitones), ascending
    "half step": (1, 1), "semitone": (1, 1), "minor second": (1, 1), "minor 2nd": (1, 1),
    "whole step": (1, 2), "whole tone": (1, 2), "tone": (1, 2), "major second": (1, 2), "major 2nd": (1, 2), "step": (1, 2),
    "minor third": (2, 3), "minor 3rd": (2, 3), "major third": (2, 4), "major 3rd": (2, 4),
    "fourth": (3, 5), "perfect fourth": (3, 5), "4th": (3, 5), "perfect 4th": (3, 5), "tritone": (3, 6),
    "fifth": (4, 7), "perfect fifth": (4, 7), "5th": (4, 7), "perfect 5th": (4, 7),
    "minor sixth": (5, 8), "minor 6th": (5, 8), "major sixth": (5, 9), "major 6th": (5, 9),
    "minor seventh": (6, 10), "minor 7th": (6, 10), "major seventh": (6, 11), "major 7th": (6, 11), "octave": (7, 12),
}


class Untransposable(ValueError):
    """The request cannot be carried out exactly (a spelling beyond double accidentals, a range no octave fits ...)."""


# ------------------------------------------------------------------------------------------------------------- pitches
def midi_of(step: str, alter: int, octave: int) -> int:
    return 12 * (int(octave) + 1) + PC[step] + int(alter)


def shift_pitch(step: str, alter: int, octave: int, letters: int, semis: int) -> tuple[str, int, int]:
    """Move one spelled pitch by a letter and a semitone distance (both signed)."""
    idx = LETTERS.index(step) + 7 * int(octave) + int(letters)
    new_step, new_oct = LETTERS[idx % 7], idx // 7
    target = midi_of(step, alter, octave) + int(semis)
    new_alter = target - (12 * (new_oct + 1) + PC[new_step])
    if abs(new_alter) > 2:
        raise Untransposable(f"{step}{_ACC_TEXT.get(alter, '?')}{octave} cannot be spelled after that move")
    return new_step, new_alter, new_oct


def tonic_of(sc: ImportedScore) -> tuple[str, int]:
    name = key_name(sc.key_fifths, sc.key_mode).rstrip("m")
    return name[0], {"": 0, "#": 1, "b": -1}[name[1:]]


def tonic_text(step: str, alter: int) -> str:
    return step + _ACC_TEXT[alter]


def key_fifths(tonic: str, mode: str) -> int | None:
    table = _MINOR_FIFTHS if mode == "minor" else _MAJOR_FIFTHS
    return table.get(tonic)


def readable_tonic(pc: int, mode: str) -> str:
    """The spelling of a key on ``pc`` with the fewest accidentals in its signature (six-each ties go to flats)."""
    table = _MINOR_FIFTHS if mode == "minor" else _MAJOR_FIFTHS
    cands = [t for t in table if (PC[t[0]] + {"": 0, "#": 1, "b": -1}[t[1:]]) % 12 == pc % 12]
    return min(cands, key=lambda t: (abs(table[t]), 0 if "b" in t else 1))


def parse_tonic(text: str) -> str:
    t = str(text or "").strip().replace("♯", "#").replace("♭", "b")
    m = re.fullmatch(r"([A-Ga-g])\s*(#|b|sharp|flat)?", t, re.I)
    if not m:
        raise Untransposable(f"“{text}” is not a key")
    acc = {"#": "#", "sharp": "#", "b": "b", "flat": "b", None: ""}[(m.group(2) or "").lower() or None] if m.group(2) else ""
    return m.group(1).upper() + acc


# ------------------------------------------------------------------------------------------------------------- scores
def _harmony_shift(text: str, letters: int, semis: int) -> str:
    def move(root: str) -> str:
        step, acc = root[0], root[1:]
        alter = {"": 0, "#": 1, "b": -1, "##": 2, "bb": -2}.get(acc, 0)
        s, a, _o = shift_pitch(step, alter, 4, letters, semis)
        return s + _ACC_TEXT[a]

    m = re.match(r"^([A-G](?:##|bb|#|b)?)(.*?)(?:/([A-G](?:##|bb|#|b)?))?$", text)
    if not m:
        return text
    out = move(m.group(1)) + (m.group(2) or "")
    if m.group(3):
        out += "/" + move(m.group(3))
    return out


def transpose_score(sc: ImportedScore, letters: int, semis: int) -> ImportedScore:
    """The whole score moved by (letters, semitones): notes, key signature and chord symbols; rhythm untouched."""
    new = copy.deepcopy(sc)
    step, alter = tonic_of(sc)
    t_step, t_alter, _o = shift_pitch(step, alter, 4, letters, semis)
    fifths = key_fifths(tonic_text(t_step, t_alter), sc.key_mode)
    if fifths is None:
        raise Untransposable(f"{tonic_text(t_step, t_alter)} {sc.key_mode} would need more than seven accidentals")
    new.key_fifths = fifths
    for n in new.notes:
        if not n.rest:
            n.step, n.alter, n.octave = shift_pitch(n.step, n.alter, n.octave, letters, semis)
    for h in new.harmonies:
        h["text"] = _harmony_shift(str(h["text"]), letters, semis)
    return new


def interval_to_tonic(sc: ImportedScore, target_tonic: str) -> tuple[int, int]:
    """(letters, semitones) from the score's tonic up to ``target_tonic``, the nearer way (-6..+5 semitones)."""
    step, alter = tonic_of(sc)
    t = parse_tonic(target_tonic)
    semis = ((PC[t[0]] + {"": 0, "#": 1, "b": -1}[t[1:]]) - (PC[step] + alter)) % 12
    letters = (LETTERS.index(t[0]) - LETTERS.index(step)) % 7
    if semis > 5:                                   # the nearer way is down
        semis -= 12
        letters = letters - 7 if letters > 0 else letters      # F# -> F is the same letter, a half step down
    if semis == 0 and letters:                      # an enharmonic respelling (F# -> Gb): the smaller letter move
        letters = letters - 7 if letters > 3 else letters
    return letters, semis


def written_range(sc: ImportedScore) -> tuple[int, int]:
    pitches = [n.midi for n in sc.notes if not n.rest]
    return min(pitches), max(pitches)


def fit_octave(sc: ImportedScore, rng: tuple[int, int] | None, prefer: int = 0) -> int | None:
    """Whole octaves (0, -12, +12, ...) that put every written note inside ``rng``; ``prefer`` first. None: no octave fits."""
    if rng is None:
        return prefer
    lo, hi = written_range(sc)
    order = sorted({prefer, 0, -12, 12, -24, 24}, key=lambda o: (abs(o - prefer), abs(o)))
    for o in order:
        if rng[0] <= lo + o and hi + o <= rng[1]:
            return o
    return None


def move_octaves(sc: ImportedScore, octaves: int) -> ImportedScore:
    new = copy.deepcopy(sc)
    for n in new.notes:
        if not n.rest:
            n.octave += int(octaves)
    return new


def instrument_offset(name: str) -> tuple[int, int] | None:
    return INSTRUMENT_OFFSETS.get(str(name or "").strip().lower())


def file_offset(sc: ImportedScore) -> tuple[int, int]:
    """The score's own written-minus-sounding (letters, semitones), from its <transpose> (diatonic inferred if the file omits it)."""
    semis = -sc.sounding_shift
    if sc.transpose_diatonic or not semis:
        letters = -(int(sc.transpose_diatonic) + 7 * int(sc.transpose_octave))
    else:
        letters = next((d for d, c in INSTRUMENT_OFFSETS.values() if c == semis), round(semis * 7 / 12))
    return letters, semis


def for_instrument(sc: ImportedScore, offset: tuple[int, int]) -> ImportedScore:
    """Re-express the score for an instrument that reads ``offset`` = (letters, semitones) above concert: same sound, new page."""
    cur = file_offset(sc)
    semis = offset[1] - cur[1]
    letters = offset[0] - cur[0]
    # the instrument's letter distance, unless that page key would need eight accidentals (an alto reading concert B major in G#
    # major) or seven where a five-accidental twin exists: then the enharmonic page (Ab major)
    best = None
    for d in dict.fromkeys([letters, letters - 1, letters + 1]):
        try:
            cand = transpose_score(sc, d, semis)
        except Untransposable:
            continue
        rank = (abs(cand.key_fifths) >= 7, 0 if d == letters else 1, abs(cand.key_fifths))
        if best is None or rank < best[0]:
            best = (rank, d, cand)
    if best is None:
        raise Untransposable("that instrument's page would need a key signature with more than seven accidentals")
    _rank, used, moved = best
    # store the written -> sounding shift the way MusicXML does: chromatic within an octave + octave-change (+ diatonic letters)
    total = -int(offset[1])
    moved.transpose_octave, moved.transpose_chromatic = int(total / 12), total - 12 * int(total / 12)
    moved.transpose_diatonic = -(cur[0] + used) + 7 * (-int(moved.transpose_octave))
    return moved


def key_order(start_tonic: str, mode: str, order: str) -> list[str]:
    """Twelve tonics from ``start_tonic``: 'fourths' (circle of fourths), 'fifths', or 'chromatic' (ascending half steps)."""
    step = {"fourths": 5, "fifths": 7, "chromatic": 1}.get(order, 5)
    base = PC[start_tonic[0]] + {"": 0, "#": 1, "b": -1}[start_tonic[1:]]
    out = [start_tonic]
    for i in range(1, 12):
        out.append(readable_tonic((base + step * i) % 12, mode))
    return out


def notes_text(sc: ImportedScore) -> list[str]:
    bars: dict[int, list[str]] = {}
    for n in sc.notes:
        bars.setdefault(n.measure, []).append("rest" if n.rest else f"{n.name}{n.octave}")
    first = 0 if sc.measures and sc.measures[0].pickup else 1
    return [("Pickup" if (sc.measures and sc.measures[m].pickup) else f"Bar {m + first}") + ": " + " ".join(v)
            for m, v in sorted(bars.items())]


def same_rhythm(a: ImportedScore, b: ImportedScore) -> bool:
    return [(n.measure, n.beat, n.duration, n.rest, n.tie_start, n.tie_stop) for n in a.notes] == \
           [(n.measure, n.beat, n.duration, n.rest, n.tie_start, n.tie_stop) for n in b.notes]


def contour(sc: ImportedScore) -> list[int]:
    p = [n.midi for n in sc.notes if not n.rest]
    return [y - x for x, y in zip(p, p[1:])]


# ============================================================================================================ E2 rhythm
#: note values that can be written without tuplets, longest first (quarter notes)
WRITABLE = (Fraction(4), Fraction(3), Fraction(2), Fraction(3, 2), Fraction(1), Fraction(3, 4), Fraction(1, 2), Fraction(3, 8),
            Fraction(1, 4), Fraction(1, 8))
VALUE_NAMES = {"whole": Fraction(4), "half": Fraction(2), "quarter": Fraction(1), "eighth": Fraction(1, 2),
               "sixteenth": Fraction(1, 4), "16th": Fraction(1, 4), "thirty-second": Fraction(1, 8), "32nd": Fraction(1, 8)}


def sounding_events(sc: ImportedScore) -> list[tuple[tuple[str, int, int] | None, Fraction]]:
    """The line as heard: (pitch | None for a rest, duration), tied notes joined into one."""
    out: list[tuple[tuple[str, int, int] | None, Fraction]] = []
    tie_open = False
    for n in sc.notes:
        if n.rest:
            out.append((None, n.duration))
            tie_open = False
            continue
        p = (n.step, n.alter, n.octave)
        if n.tie_stop and tie_open and out and out[-1][0] == p:
            out[-1] = (p, out[-1][1] + n.duration)
        else:
            out.append((p, n.duration))
        tie_open = n.tie_start
    return out


def _pieces(length: Fraction) -> list[Fraction]:
    out, rem = [], Fraction(length)
    while rem > 0:
        v = next((w for w in WRITABLE if w <= rem), None)
        if v is None:
            raise Untransposable(f"a length of {length} quarter notes cannot be written without tuplets")
        out.append(v)
        rem -= v
    return out


def relayout(sc: ImportedScore, events: list[tuple[tuple[str, int, int] | None, Fraction]]) -> ImportedScore:
    """A new score with ``events`` laid end to end from where the original starts (a pickup keeps its length), split and TIED
    across bar lines, the last bar completed with rests. Key, meter, clef, transposition and title are kept."""
    from music_coach_ami.musicxml_import import ImportedMeasure, ImportedNote

    new = copy.deepcopy(sc)
    bar = Fraction(sc.beats * 4, sc.beat_type)
    pickup = sc.measures[0].filled if sc.measures and sc.measures[0].pickup else Fraction(0)
    total = sum((d for _p, d in events), Fraction(0))
    first_len = pickup or bar
    length_after_first = max(Fraction(0), total - first_len)
    n_bars = 1 + int(-(-length_after_first // bar))
    bounds = [first_len] + [first_len + bar * k for k in range(1, n_bars)]
    end = bounds[-1]
    if total < end:
        events = list(events) + [(None, end - total)]
    notes: list[Any] = []
    cursor = Fraction(0)
    idx = 0
    for pitch, dur in events:
        remaining, start = dur, cursor
        while remaining > 0:
            m = next(i for i, b in enumerate(bounds) if start < b)
            bar_start = 0 if m == 0 else bounds[m - 1]
            room = min(remaining, bounds[m] - start)
            for k, piece in enumerate(_pieces(room)):
                last_piece = k == len(_pieces(room)) - 1 and room == remaining
                n = ImportedNote(idx, m, start - bar_start, piece, pitch is None)
                if pitch is not None:
                    n.step, n.alter, n.octave = pitch
                    n.tie_stop = start > cursor
                    n.tie_start = not last_piece
                notes.append(n)
                idx += 1
                start += piece
            remaining -= room
        cursor += dur
    new.notes = notes
    new.measures = [ImportedMeasure(i, str(i if pickup else i + 1), bar,
                                    sum((x.duration for x in notes if x.measure == i), Fraction(0)), pickup=bool(i == 0 and pickup))
                    for i in range(len(bounds))]
    new.harmonies = []          # chord symbols belonged to the old beat positions; a rhythm change does not move harmony silently
    return new


def retrograde(sc: ImportedScore) -> ImportedScore:
    """The pitches in reverse order on the SAME rhythm (every note and rest keeps its length and place): a rising line descends."""
    ev = sounding_events(sc)
    pitches = [p for p, _d in ev if p is not None][::-1]
    it = iter(pitches)
    return relayout(sc, [((next(it) if p is not None else None), d) for p, d in ev])


def uniform(sc: ImportedScore, value: Fraction) -> ImportedScore:
    """Every note becomes ``value`` long, in order (tied notes count once); every rest keeps its own length."""
    return relayout(sc, [(p, Fraction(value) if p is not None else d) for p, d in sounding_events(sc)])


def scaled(sc: ImportedScore, factor: Fraction) -> ImportedScore:
    """Augmentation (factor 2) / diminution (factor 1/2): every length times ``factor`` - the line takes that much more or less time."""
    return relayout(sc, [(p, d * Fraction(factor)) for p, d in sounding_events(sc)])


PATTERNS = {
    # long-short: a dotted eighth then a sixteenth, repeating (notes kept in order, rests kept as eighth rests)
    "long-short": [Fraction(3, 4), Fraction(1, 4)],
    # syncopated: off the beat - each pair of notes is an eighth and a quarter (eighth, quarter, eighth, quarter ...), starting after
    # an eighth rest, so the accents land on the "and"s
    "syncopated": [Fraction(1, 2), Fraction(1)],
}


def patterned(sc: ImportedScore, name: str) -> ImportedScore:
    cycle = PATTERNS[name]
    events, k = [], 0
    if name == "syncopated":
        events.append((None, Fraction(1, 2)))
    for p, _d in sounding_events(sc):
        if p is None:
            events.append((None, _d))          # a rest keeps its own length
            continue
        events.append((p, cycle[k % len(cycle)]))
        k += 1
    return relayout(sc, events)


def inverted(sc: ImportedScore) -> ImportedScore:
    """Same rhythm, new notes: the contour mirrored around the first note, step for step IN THE KEY (a step up becomes a step
    down, a third up a third down), so every new note belongs to the key signature."""
    from music_coach_ami.musicxml_import import key_signature_alters

    alters = key_signature_alters(sc.key_fifths)
    new = copy.deepcopy(sc)
    first = next((n for n in sc.notes if not n.rest), None)
    if first is None:
        return new
    axis = LETTERS.index(first.step) + 7 * first.octave
    for n, old in zip(new.notes, sc.notes):
        if old.rest:
            continue
        idx = 2 * axis - (LETTERS.index(old.step) + 7 * old.octave)
        n.step, n.octave = LETTERS[idx % 7], idx // 7
        n.alter = alters[n.step]
    return new
