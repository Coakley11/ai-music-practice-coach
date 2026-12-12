"""What a song's Horn section plays inside a phrase that plays (:mod:`backing_catalog_horns`), 2026-11-30 revision.

Listening review of the first version (Blue Bossa, All of Me): "the horns play isolated notes and disappear". The
cause was the content, not the level: the Generator quintet's textures, written to sit *behind a soloist*, give a
song phrase one held guide tone per chord (``solo_pad`` / ``pad`` / ``staggered``, tied over when the next chord
keeps it), or two or three notes of one horn in the phrase's last bar (``response``) -- and those were most of what
a Catalog song played. This module writes the *same phrases* (the song's plan still decides which phrases play and
which rest, and each phrase keeps its level class) as small-group horn writing:

* ``line``          - a two-bar harmonised trumpet + tenor phrase (thirds / sixths; with the trombone a three-part
                      close voicing) built on each chord's guide tones and scale, an answer, a tenor fill;
* ``solo_line``     - one horn's two-bar melodic phrase; the tenor fills the phrase's last bar (or, in a Bossa,
                      the same horn continues the line);
* ``line_answer``   - the tenor states a two-bar phrase, the trumpet answers it, the tenor harmonises the close;
* ``answer``        - a one-bar harmonised answer in the gap at the end of the melody's phrase;
* ``answer_solo``   - the same, one horn, softly (behind a soloist);
* ``trade``         - trumpet and tenor trade half-bar figures in the phrase's last bar;
* ``call_response`` - the trumpet calls, the tenor answers, the trumpet calls again on the new chord, both close;
* ``riff``          - a one-bar harmonised riff, repeated on the next chords re-voiced to each (a riff that moves
                      with the changes), developed at the end of the phrase;
* ``stabs``         - a rhythmic figure of short harmonised stabs (Blues / Funk), re-voiced to every chord;
* ``ensemble``      - a four-bar harmonised soli passage (the song's last chorus; three parts with the trombone);
* ``ending``        - a harmonised phrase into a held final chord;
* ``moving_pad``    - (Ballad) sustained harmony that moves by voice leading, with neighbour-note motion inside
                      long chords and a soft tenor fill.

A phrase may also start with a one- or two-beat *pickup* in the bar before it (into a new section).

Pitch rules (pure and testable): a note on a beat or held a beat or more plays a chord tone or one of the chord's
safe tensions (:func:`chord_info`); an off-beat short note plays the chord's scale or a chromatic approach into the
next chord tone. The harmony under the lead is a chord tone a third or sixth below on the strong notes (three
parts: a close voicing holding the guide tones, never the bass note), moving in parallel on the passing notes.
Everything stays in each horn's idiomatic register (trumpet over tenor over trombone).

Nothing here renders audio: :func:`write` returns each horn's :class:`backing_horns.HornNote` list.
"""

from __future__ import annotations

import math
import random
import zlib
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Callable, Sequence

import backing_horns as bh

LINES_VERSION = 1
TROMBONE = "trombone"

# Registers (concert MIDI): (low, high, centre).
LEAD_RANGE = {"trumpet": (62, 79, 70), "tenor": (53, 72, 62)}
HARMONY_RANGE = {"tenor": (50, 72, 61), "trumpet": (60, 77, 68)}
TROMBONE_RANGE = (46, 63, 55)  # recorded F2-G4 (staccato to F4); the trombone's singing middle under the tenor
# BE2 batch 2 (2026-12-07): the song's instrumentation plan (backing_instrumentation_plan) chooses WHO plays each
# section. The writer keeps three *seats* -- "trumpet" (the top part), "tenor" (the second) and "trombone" (the third)
# -- and a phrase maps them to the winds its section plays (PhraseSpec.winds, highest register first); without a
# mapping every seat is its own horn, exactly as before. Registers of the other winds (concert MIDI, low / high /
# centre), inside each recorded range (backing_horns.HORNS):
SEATS: tuple[str, str, str] = ("trumpet", "tenor", TROMBONE)
WIND_LEAD_RANGE = {"alto": (56, 75, 65), "soprano": (63, 82, 72), "clarinet": (55, 79, 67), "flute": (67, 89, 78),
                   "trombone": (48, 65, 56), "baritone": (40, 58, 48)}
WIND_HARMONY_RANGE = {"alto": (53, 72, 62), "soprano": (60, 79, 69), "clarinet": (53, 76, 64), "flute": (64, 86, 75),
                      "trombone": TROMBONE_RANGE, "baritone": (38, 56, 47)}
# A countermelody keeps out of the tune's register (about C4-C5): the high woodwinds above it, the low winds below.
COUNTER_RANGE = {"flute": (72, 88, 79), "soprano": (67, 82, 74), "clarinet": (64, 79, 71), "trumpet": (60, 74, 67),
                 "alto": (55, 69, 62), "tenor": (50, 65, 57), "trombone": (46, 60, 53), "baritone": (38, 55, 46)}
# Where each wind sits, for ordering a section's winds top first (the centre of its background register).
REGISTER_ORDER = {"flute": 79, "soprano": 72, "trumpet": 68, "clarinet": 66, "alto": 63, "tenor": 61, "trombone": 55,
                  "baritone": 46}


def by_register(winds) -> tuple[str, ...]:
    """The winds highest register first: the top part, then the second, then the third."""
    return tuple(sorted(dict.fromkeys(winds), key=lambda w: (-REGISTER_ORDER.get(w, 60), w)))


def lead_range_of(name: str) -> tuple[int, int, int]:
    return LEAD_RANGE.get(name) or WIND_LEAD_RANGE.get(name) or LEAD_RANGE["trumpet"]


def harmony_range_of(name: str) -> tuple[int, int, int]:
    if name == TROMBONE:
        return TROMBONE_RANGE
    return HARMONY_RANGE.get(name) or WIND_HARMONY_RANGE.get(name) or HARMONY_RANGE["tenor"]
SOFT_STYLES = ("Bossa nova", "Ballad", "Jewish ballad")  # a relaxed groove: the trumpet in its warm middle
# Straight-eighth grooves (2026-12-12: Latin jazz / Samba / Pop / Rock joined Funk): their figures are never swung.
STRAIGHT_STYLES = ("Funk groove", "Latin jazz", "Samba", "Pop groove", "Rock groove", "Jewish groove", "Klezmer groove",
                   "Jewish ballad", "Jewish hora")
LATIN_STYLES = ("Latin jazz", "Samba")
POP_STYLES = ("Pop groove", "Rock groove")

_SEAT_SEC = {"trumpet": -0.004, "tenor": 0.006, "trombone": 0.008}
_JITTER_SEC = 0.006
_BASE_VELOCITY = 0.6  # the quintet's Medium base (backing_horn_arranger._BASE_VELOCITY)
# Velocity by level class (backing_horn_arranger._TEXTURE_DYNAMIC: the phrase's planned texture).
_TEXTURE_DYNAMIC = {"solo_pad": -0.06, "staggered": -0.02, "pad": 0.0, "call": 0.03, "riff": 0.05, "hits": 0.1,
                    "soli": 0.02, "response": -0.1}
_PART_TRIM = {0: 0.0, 1: -0.04, 2: -0.06}  # lead, second, third part


# --- Rhythm cells: (onset beat, length in beats) from the start of the bar or phrase they are placed at ----------

Cell = tuple[tuple[float, float], ...]

SWING_LINES: tuple[Cell, ...] = (  # two bars
    ((0.5, .5), (1, .5), (1.5, .5), (2, 1), (3, .5), (3.5, .5), (4, 1.5), (5.5, .5), (6, 2)),
    ((0, .5), (0.5, .5), (1, .5), (1.5, 1), (2.5, .5), (3, 1.5), (4.5, .5), (5, .5), (5.5, .5), (6, 2)),
    ((0, 1), (1, .5), (1.5, 1), (2.5, .5), (3, 1), (4.5, .5), (5, .5), (5.5, .5), (6, 2)),
    ((0.5, .5), (1, 1), (2, .5), (2.5, .5), (3, 1), (4, 1), (5, .5), (5.5, 2.5)),
)
SWING_ANSWERS: tuple[Cell, ...] = (  # one bar
    ((0.5, .5), (1, .5), (1.5, .5), (2, 1.5)),
    ((0, .5), (0.5, .5), (1, 1), (2.5, .5), (3, 1)),
    ((1, .5), (1.5, .5), (2, .5), (2.5, 1.5)),
)
SWING_FILLS: tuple[Cell, ...] = (  # one bar, the tenor between the melody's phrases
    ((0.5, .5), (1, .5), (1.5, .5), (2, .5), (2.5, .5), (3, 1)),
    ((0, .5), (0.5, .5), (1, .5), (1.5, .5), (2, .5), (2.5, 1.5)),
    ((1, .5), (1.5, .5), (2, .5), (2.5, .5), (3, .5), (3.5, .5)),
)
SWING_CALLS: tuple[Cell, ...] = (  # one bar
    ((0, .5), (0.5, .5), (1, .5), (1.5, 1)),
    ((0.5, .5), (1, .5), (1.5, .5), (2, 1)),
    ((0, 1), (1, .5), (1.5, .5), (2, 1)),
)
SWING_RIFFS: tuple[Cell, ...] = (  # one bar
    ((0, .5), (0.5, 1), (2, .5), (2.5, 1)),
    ((0.5, .5), (1, .5), (1.5, 1), (3, 1)),
    ((0, .75), (1, .5), (1.5, .5), (2.5, 1)),
)
CLOSE: Cell = ((0.5, .5), (1, 1.5))  # both horns close a call and response
TRADE: tuple[Cell, Cell] = (((0, .5), (0.5, .5), (1, 1)), ((2, .5), (2.5, .5), (3, 1)))

BOSSA_LINES: tuple[Cell, ...] = (  # two bars: long-ish notes, gentle anticipations
    ((0, 1.5), (1.5, 1), (2.5, 1.5), (4, 1), (5, 1), (6, 2)),
    ((0.5, 1), (1.5, 1), (2.5, 1), (3.5, 1.5), (5, 1), (6, 2)),
    ((0, 2), (2, 1), (3, 1), (4, 1.5), (5.5, 2.5)),
    ((0, 1), (1, .5), (1.5, 1), (2.5, 1.5), (4, .5), (4.5, 1), (5.5, 2.5)),
)
BOSSA_ANSWERS: tuple[Cell, ...] = (
    ((0, 1), (1, .5), (1.5, 1), (2.5, 1.5)),
    ((0.5, 1), (1.5, .5), (2, .5), (2.5, 1.5)),
    ((0, .5), (0.5, 1), (1.5, .5), (2, 2)),
)

BALLAD_FILLS: tuple[Cell, ...] = (
    ((1, .5), (1.5, .5), (2, .5), (2.5, .5), (3, 1)),
    ((0.5, .5), (1, .5), (1.5, 1), (2.5, .5), (3, 1)),
)

BLUES_RIFFS: tuple[Cell, ...] = (
    ((0.5, .5), (1, .5), (1.5, .5), (2, 1)),
    ((0, .5), (0.5, .5), (1, 1), (2.5, .5), (3, 1)),
    ((1.5, .5), (2, .5), (2.5, 1)),
)
BLUES_STABS: tuple[Cell, ...] = (
    ((0.5, .5), (1.5, .5), (3, .5)),
    ((0, .5), (1.5, .5), (2.5, .5)),
    ((1.5, .5), (2, .5), (3.5, .5)),
)
FUNK_STABS: tuple[Cell, ...] = (  # sixteenths
    ((0, .25), (0.75, .25), (1.5, .5), (2.5, .25), (2.75, .5)),
    ((0.5, .25), (1, .25), (1.75, .5), (3, .25), (3.5, .25)),
    ((0, .5), (1.75, .25), (2, .25), (2.5, .25), (3.25, .5)),
)
FUNK_RIFFS: tuple[Cell, ...] = (
    ((0, .25), (0.25, .25), (0.75, .5), (1.5, .25), (2, .5), (2.75, .25), (3, .5)),
    ((0.5, .25), (0.75, .25), (1, .5), (2, .25), (2.25, .25), (2.5, .5)),
)
# Latin jazz / Samba (2026-12-12): syncopated section figures on the clave's pushes, straight eighths.
LATIN_RIFFS: tuple[Cell, ...] = (
    ((0, .5), (1, .5), (1.5, 1), (2.5, .5), (3, .5)),
    ((0.5, .5), (1.5, .5), (2, .5), (2.5, 1)),
    ((0, .5), (0.5, .5), (1.5, .5), (2.5, .5), (3.5, .5)),
)
LATIN_STABS: tuple[Cell, ...] = (  # the 3-2 son clave's three hits, and a tresillo push
    ((0, .5), (1.5, .5), (3, .5)),
    ((0, .5), (0.75, .25), (1.5, .5), (2.5, .5)),
    ((1, .5), (2, .5), (3.5, .5)),
)
# Pop / Rock (2026-12-12): melodic hooks (two bars, straight, singable) and short ensemble accents.
POP_HOOKS: tuple[Cell, ...] = (
    ((0, 1), (1, .5), (1.5, .5), (2, 1), (3, 1), (4, 1.5), (6, 2)),
    ((0.5, .5), (1, 1), (2, .5), (2.5, 1.5), (4, 1), (5, 1), (6, 2)),
    ((0, .5), (0.5, .5), (1, 1), (2, 2), (4, .5), (4.5, .5), (5, 3)),
)
POP_RIFFS: tuple[Cell, ...] = (
    ((0, .5), (0.5, .5), (1, 1), (2.5, .5), (3, .5)),
    ((0, 1), (1.5, .5), (2, 1)),
)
POP_HITS: tuple[Cell, ...] = (
    ((0, .5), (1.5, .5), (2, 1)),
    ((0, .5), (2, .5), (2.5, .5)),
    ((0.5, .5), (1, .5), (3, 1)),
)
PICKUPS: tuple[Cell, ...] = (((-1, .5), (-0.5, .5)), ((-1.5, .5), (-1, .5), (-0.5, .5)))

# One wind's fill (BE2 batch 2): three to five notes in the phrase's last bar, ending on the "and" of 4 so the line
# steps into the next downbeat (where it lands on the next chord's guide tone when the next phrase rests).
WIND_FILLS: tuple[Cell, ...] = (
    ((1.5, .5), (2, .5), (2.5, .5), (3, .5), (3.5, .5)),
    ((2, .5), (2.5, .5), (3, .5), (3.5, .5)),
    ((0.5, .5), (1, 1), (2.5, .5), (3, .5), (3.5, .5)),
    ((2.5, .5), (3, .5), (3.5, .5)),
)
WIND_FILLS_TWO_BARS: tuple[Cell, ...] = (  # the last two bars: a held note, then the run
    ((2.5, 1.5), (5, .5), (5.5, .5), (6, 1), (7.5, .5)),
    ((3, 1), (4.5, .5), (5, 1), (6.5, .5), (7.5, .5)),
)
SOFT_WIND_FILLS: tuple[Cell, ...] = (  # Ballad / Bossa: longer notes
    ((1, 1), (2, .5), (2.5, 1), (3.5, .5)),
    ((2, 1), (3, .5), (3.5, .5)),
    ((0.5, 1.5), (2, 1), (3, 1)),
)
FUNK_WIND_FILLS: tuple[Cell, ...] = (
    ((2, .25), (2.25, .25), (2.5, .5), (3.25, .25), (3.5, .5)),
    ((1.5, .25), (1.75, .25), (2, .5), (3, .25), (3.5, .5)),
)
LAND = (0.0, 1.0)  # the landing note on the next phrase's first beat (phrase beats after the fill's bar)
LAND_BARS = 0.4  # how far into the next (resting) phrase a landing reaches, for the presence envelope


# --- Harmony -----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ChordInfo:
    root: int
    bass: int
    tones: frozenset  # the chord's own pitch classes (root included)
    strong: frozenset  # chord tones + safe tensions: what a note on a beat, or held, may play
    guides: tuple  # the 3rd and 7th (a triad's 5th for the missing 7th)
    scale: tuple  # the chord scale: what a passing note may play


def _scale_steps(third, fifth, seventh, steps: set) -> list[int]:
    if third == 4:
        if seventh == 10:
            if fifth == 8 or steps & {1, 3, 8}:
                return [0, 1, 3, 4, 6, 7, 9, 10] if 7 in steps else [0, 1, 3, 4, 6, 8, 10]  # half-whole / altered
            if fifth == 6:
                return [0, 2, 4, 6, 9, 10]
            return [0, 2, 4, 6, 7, 9, 10] if 6 in steps else [0, 2, 4, 5, 7, 9, 10]  # lydian dominant / mixolydian
        return [0, 2, 4, 6, 7, 9, 11] if 6 in steps else [0, 2, 4, 5, 7, 9, 11]
    if third == 3:
        if fifth == 6:
            return [0, 1, 3, 5, 6, 8, 10] if seventh == 10 else [0, 2, 3, 5, 6, 8, 9, 11]  # locrian / diminished
        if seventh in (11, 9):
            return [0, 2, 3, 5, 7, 9, 11]  # melodic minor (m6, m-maj7)
        return [0, 2, 3, 5, 7, 9, 10]  # dorian
    if third == 5:
        return [0, 2, 5, 7, 9, 10]
    return sorted(steps | {2})


@lru_cache(maxsize=2048)
def chord_info(chord: str) -> ChordInfo | None:
    """The chord's tones, safe tensions, guide tones and scale (pitch classes), or None for no chord."""
    chord = str(chord or "").strip()
    if not chord:
        return None
    try:
        import backing_audio
        from backing_pianist import harmony_of

        h = harmony_of(chord, backing_audio.chord_notes, backing_audio.bass_note, colour=True)
    except Exception:
        return None
    r = h.root
    rel = lambda p: None if p is None else (p - r) % 12  # noqa: E731
    steps = {(p - r) % 12 for p in h.written}
    scale = sorted({(r + s) % 12 for s in _scale_steps(rel(h.third), rel(h.fifth), rel(h.seventh), steps)} | set(h.written))
    guides = tuple(p for p in (h.third, h.seventh if h.seventh is not None else h.fifth) if p is not None)
    return ChordInfo(r, h.bass, frozenset(h.written), frozenset(h.written) | frozenset(h.extensions),
                     guides or tuple(sorted(h.written))[:2], tuple(scale))


def is_strong(onset: float, length: float) -> bool:
    """A note on a beat or held a beat or more: it plays a chord tone (an off-beat short note may pass)."""
    return abs(onset - round(onset)) < 1e-6 or length >= 0.75 - 1e-9


def _note_chord(chord_of: Callable[[float], str], onset: float, length: float) -> ChordInfo | None:
    # The chord under the note's body: an anticipation on the "and" of 4 belongs to the next bar's chord.
    return chord_info(chord_of(onset + min(length, 1.0) * 0.5))


def _shape(contour: str, t: float) -> float:
    if contour == "up":
        return t
    if contour == "down":
        return -t
    if contour == "valley":
        return -4.0 * t * (1.0 - t)
    return 4.0 * t * (1.0 - t)  # arch


def _step(p: int, pcs: Sequence[int], d: int, lo: int, hi: int) -> int:
    """The next pitch above (``d`` > 0) or below ``p`` whose pitch class is in ``pcs``, kept in ``lo..hi``."""
    pcs = set(pcs)
    q = p
    for _ in range(12):
        q += 1 if d > 0 else -1
        if q % 12 in pcs:
            break
    if q > hi or q < lo:
        q = p - (q - p)  # turn back inside the range
        q = min(hi, max(lo, q))
    return q


def line(events: Sequence[tuple[float, float]], chord_of: Callable[[float], str], lo: int, hi: int, start: int,
         contour: str = "arch", *, span: float = 5.0, all_strong: bool = False, rng: random.Random | None = None,
         allow_root: bool = True) -> list[int | None]:
    """A melodic line for ``events``: strong notes on chord tones / safe tensions following ``contour`` from
    ``start`` (the last on a guide tone), passing notes on the scale or a chromatic approach into the next strong
    note. None where no chord sounds (N.C.)."""
    n = len(events)
    strong = [all_strong or i == n - 1 or is_strong(o, ln) for i, (o, ln) in enumerate(events)]
    infos = [_note_chord(chord_of, o, ln) for o, ln in events]
    out: list[int | None] = [None] * n
    s_idx = [i for i in range(n) if strong[i] and infos[i] is not None]
    prev = start
    m_s = len(s_idx)
    for j, i in enumerate(s_idx):
        info = infos[i]
        t = j / max(1, m_s - 1)
        pcs = set(info.guides) if i == n - 1 else set(info.strong)
        if not allow_root and len(pcs - {info.root, info.bass}) >= 2:
            pcs -= {info.root, info.bass}
        cands = [m for m in range(lo, hi + 1) if m % 12 in pcs] or [m for m in range(lo, hi + 1) if m % 12 in info.tones]
        if not cands:
            continue
        if j == 0:
            desired = start
        else:
            # The contour's direction from the last strong note (a third's step), held near the contour's own path.
            d = _shape(contour, t) - _shape(contour, (j - 1) / max(1, m_s - 1))
            size = 2.0 if all_strong else 3.0  # a stab figure moves by small steps; a line by thirds
            step = size if d > 1e-9 else -size if d < -1e-9 else (size if j % 2 else -size)
            desired = 0.5 * (prev + step) + 0.5 * (start + _shape(contour, t) * span)
        jitter = (rng.random() - 0.5) * 0.8 if rng is not None else 0.0
        # Nearest that, never the same note again, no leap wider than a sixth, the root (the bass has it) seldom.
        pick = min(cands, key=lambda m: (abs(m - desired) + (3.0 if (m == prev and j > 0) else 0.0)
                                         + 0.6 * max(0, abs(m - prev) - 8)
                                         + (1.0 if m % 12 in (info.root, info.bass) else 0.0)
                                         + jitter * (m - prev) / 6.0, -m))
        if pick == prev and j > 0 and i == n - 1:
            # The close would repeat the note before it: another chord tone near by instead.
            other = [m for m in range(max(lo, prev - 5), min(hi, prev + 5) + 1) if m != prev and m % 12 in info.tones]
            if other:
                pick = min(other, key=lambda m: (abs(m - desired), -m))
        out[i] = pick
        prev = pick
    # Passing notes: step from the last note toward the next strong one, a chromatic approach just before it.
    last = start
    for i in range(n):
        if out[i] is not None:
            last = out[i]
            continue
        if strong[i] or infos[i] is None:
            continue
        nxt = next((out[k] for k in range(i + 1, n) if out[k] is not None), None)
        weak_left = next((k for k in range(i + 1, n) if out[k] is not None), n) - i
        info = infos[i]
        if nxt is None:
            d = 1 if _shape(contour, 1.0) >= _shape(contour, 0.5) else -1
            q = _step(last, info.scale, d, lo - 2, hi)
        elif weak_left == 1:
            gap = nxt - last
            if abs(gap) >= 3:
                q = _step(nxt, info.scale, -1 if gap > 0 else 1, lo - 2, hi)  # a scale step into it
                if q == last:
                    q = nxt - 1 if gap > 0 else nxt + 1
            else:
                # Into a near note: a half step below it, else the scale step above it (a neighbour), else below.
                opts = [nxt - 1, _step(nxt, info.scale, 1, lo - 2, hi), _step(nxt, info.scale, -1, lo - 2, hi)]
                if rng is not None and rng.random() < 0.4:
                    opts = opts[1:] + opts[:1]  # now and then the neighbour above first, not always the half step
                q = next((x for x in opts if x != last and x != nxt), nxt - 1)
        else:
            d = 1 if nxt > last else -1 if nxt < last else (1 if contour in ("up", "arch") else -1)
            q = _step(last, info.scale, d, lo - 2, hi)
        out[i] = q
        last = q
    return out


# Interval costs of a part under the one above it (semitones); missing = not allowed.
_UNDER_COST = {3: 0.0, 4: 0.0, 8: 0.6, 9: 0.6, 6: 1.0, 5: 1.8, 7: 2.2, 15: 1.6, 16: 1.6}
_UNDER_COST_CLOSE = {3: 0.0, 4: 0.0, 5: 0.8, 6: 0.8, 7: 1.2, 8: 1.0, 9: 1.0}  # inside a three-part voicing


def _voicing(p: int, info: ChordInfo, ranges: Sequence[tuple[int, int, int]], prev: Sequence[int | None]) -> list[int | None]:
    """The parts under lead ``p`` on a strong note: chord tones (no root / bass note when avoidable) a third or sixth
    under it (three parts: a close voicing that holds the guide tones), moving least from ``prev``."""
    pcs = [q for q in info.strong if q != p % 12]
    best, best_cost = None, math.inf
    costs = _UNDER_COST if len(ranges) == 1 else _UNDER_COST_CLOSE
    lo1, hi1, c1 = ranges[0]
    for v1 in range(lo1, min(hi1, p - 3) + 1):
        if v1 % 12 not in pcs or (p - v1) not in costs:
            continue
        cost1 = costs[p - v1] + (3.0 if v1 % 12 in (info.root, info.bass) else 0.0)
        cost1 += 0.5 * abs(v1 - prev[0]) if prev and prev[0] is not None else 0.25 * abs(v1 - c1)
        if v1 < 52 and p - v1 < 5:
            cost1 += 3.0
        if len(ranges) == 1:
            have = {p % 12, v1 % 12}
            cost = cost1 + (2.0 if not (have & set(info.guides)) else 0.0)
            if cost < best_cost:
                best, best_cost = [v1], cost
            continue
        lo2, hi2, c2 = ranges[1]
        for v2 in range(lo2, min(hi2, v1 - 3) + 1):
            if v2 % 12 not in pcs or v2 % 12 == v1 % 12 or (v1 - v2) not in costs:
                continue
            if (p - v2) % 12 == 1 or (v1 - v2) == 13:
                continue  # no minor ninth inside the section
            have = {p % 12, v1 % 12, v2 % 12}
            cost = cost1 + costs[v1 - v2] + 2.0 * len(set(info.guides) - have)
            cost += 3.0 if v2 % 12 in (info.root, info.bass) else 0.0
            cost += 0.5 * abs(v2 - prev[1]) if len(prev) > 1 and prev[1] is not None else 0.25 * abs(v2 - c2)
            if v2 < 52 and v1 - v2 < 5:
                cost += 4.0  # thirds this low are muddy
            if cost < best_cost:
                best, best_cost = [v1, v2], cost
    return best if best is not None else [None] * len(ranges)


def under(lead: Sequence[int | None], events: Sequence[tuple[float, float]], chord_of: Callable[[float], str],
          ranges: Sequence[tuple[int, int, int]], *, all_strong: bool = False) -> list[list[int | None]]:
    """The parts under ``lead`` (one per range, top first): voiced on strong notes, parallel on passing notes
    (the same interval below, on the scale, or planed exactly when the lead is chromatic)."""
    n = len(lead)
    parts: list[list[int | None]] = [[None] * n for _ in ranges]
    prev: list[int | None] = [None] * len(ranges)
    prev_int: list[int | None] = [None] * len(ranges)
    for i, ((o, ln), p) in enumerate(zip(events, lead)):
        if p is None:
            continue
        info = _note_chord(chord_of, o, ln)
        if info is None:
            continue
        strong = all_strong or i == n - 1 or is_strong(o, ln) or any(x is None for x in prev_int)
        if strong:
            vs = _voicing(p, info, ranges, prev)
        else:
            vs = []
            upper = p
            for k, (lo, hi, _c) in enumerate(ranges):
                target = p - (prev_int[k] or 4)
                # The same interval under it on the chord's scale (parallel thirds / sixths); a chromatic lead note is
                # planed exactly only when no scale note a third, fourth or sixth under it is at hand.
                cands = [m for m in range(target - 1, target + 2) if m % 12 in info.scale and m <= upper - 3 and lo <= m <= hi
                         and (p % 12 in info.scale or (p - m) in (3, 4, 5, 8, 9))]
                if cands:
                    q = min(cands, key=lambda m: (abs(m - target), -m))
                elif p % 12 not in info.scale and lo <= target <= hi and target <= upper - 3:
                    q = target
                else:
                    q = None
                vs.append(q)
                upper = q if q is not None else upper - 3
        for k, q in enumerate(vs):
            parts[k][i] = q
            if q is not None:
                prev[k] = q
                prev_int[k] = p - q
    return parts


def revoice(pitches: Sequence[int | None], events: Sequence[tuple[float, float]], src_chord_of, dst_chord_of,
            near: int, lo: int, hi: int, *, all_strong: bool = False) -> list[int | None]:
    """A riff moved to new chords: its first note takes the same chord function on the new chord (or the nearest
    chord tone to ``near``), the rest keep the riff's intervals, each strong note snapped to the new chord's tones
    and each passing note to its scale."""
    first = next((i for i, p in enumerate(pitches) if p is not None), None)
    if first is None:
        return [None] * len(pitches)
    src = _note_chord(src_chord_of, *events[first])
    dst = _note_chord(dst_chord_of, *events[first])
    if src is None or dst is None:
        return [None] * len(pitches)
    n = len(pitches)
    p0 = pitches[first]
    first_pcs = dst.strong if (all_strong or first == n - 1 or is_strong(*events[first])) else set(dst.scale)
    want = (dst.root + (p0 - src.root)) % 12
    # The whole riff stays in the register: its lowest and highest notes bound where it may start.
    offs = [p - p0 for p in pitches if p is not None]
    lo = lo - 3  # a riff may dip a little under the line register rather than jump an octave
    lo0, hi0 = lo - min(offs), hi - max(offs)
    if lo0 > hi0:
        lo0, hi0 = lo, hi
    pool = [m for m in range(lo0, hi0 + 1) if m % 12 == want] if want in first_pcs else []
    pool = pool or [m for m in range(lo0, hi0 + 1) if m % 12 in first_pcs]
    if not pool:
        return [None] * len(pitches)
    q0 = min(pool, key=lambda m: (abs(m - near), -m))
    out: list[int | None] = []
    for i, ((o, ln), p) in enumerate(zip(events, pitches)):
        if p is None:
            out.append(None)
            continue
        info = _note_chord(dst_chord_of, o, ln)
        if info is None:
            out.append(None)
            continue
        target = q0 + (p - p0)
        strong = all_strong or i == n - 1 or is_strong(o, ln)
        pcs = info.strong if strong else set(info.scale)
        cands = [m for m in range(max(lo, target - 2), min(hi, target + 2) + 1) if m % 12 in pcs]
        if cands:
            d = (p - pitches[i - 1]) if i > 0 and pitches[i - 1] is not None else 0
            out.append(min(cands, key=lambda m: (abs(m - target), (m - target) * (1 if d < 0 else -1))))
        else:
            out.append(target if lo <= target <= hi else None)
    return out


# --- Writing a phrase --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Figure:
    """What one phrase plays (see the module doc)."""

    name: str = "rest"
    lead: str = "trumpet"  # the horn that leads / calls / plays alone
    parts: int = 2  # 1: one horn; 2: trumpet + tenor; 3: with the trombone
    pickup: bool = False  # a pickup into the phrase from the bar before
    fill: bool = False  # a tenor fill in the phrase's last bar

    def label(self) -> str:
        bits = [self.name]
        if self.parts == 3:
            bits.append("3pt")
        if self.parts == 1:
            bits.append(self.lead)
        if self.pickup:
            bits.append("pickup")
        if self.fill:
            bits.append("fill")
        return "+".join(bits)


@dataclass(frozen=True)
class PhraseSpec:
    first: int  # the phrase's first bar (take index)
    n_bars: int
    texture: str  # the plan's texture: the phrase's level class (backing_audio.horn_phrase_target_lu)
    figure: Figure
    dynamic: float = 0.0  # added to the velocity (style touch + the section's dynamic)
    # The winds this phrase's section plays (backing_instrumentation_plan), highest register first: they sit in the
    # top / second / third seats. () = the take's own horns (the trumpet + tenor section, as before).
    winds: tuple[str, ...] = ()
    # The song arranger (backing_song_arranger, 2026-12-12): a motif id makes the phrase's rhythm cells and contour
    # repeat wherever the same motif comes back (on new chords: the same idea, re-voiced); variant 1 develops it.
    motif: int = -1
    variant: int = 0


@dataclass
class Written:
    notes: dict[str, list[bh.HornNote]]
    phrases: tuple[tuple[int, str], ...]  # (first bar, texture): the plan, as the horn stage reports it
    envelope: tuple[tuple[float, str], ...]  # (first bar, texture) for the presence envelope: a pickup's bar included
    figures: tuple[tuple[int, str], ...]
    counts: tuple[tuple[int, int], ...]  # (first bar, notes written) per phrase


@dataclass
class _Pen:
    bars: dict
    swing: float
    rng: random.Random
    style: str
    parts_names: tuple[str, ...]  # the seats in play
    notes: dict[str, list[bh.HornNote]] = field(default_factory=dict)  # by instrument
    last: dict[str, int] = field(default_factory=dict)  # by instrument
    seats: dict[str, str] = field(default_factory=dict)  # seat -> instrument ({}: every seat is its own horn)
    land_next: bool = False  # the next phrase rests: a fill may land on its first chord
    landed: bool = False  # the phrase just written landed a note on the next phrase's first beat
    first: int = 0
    n_bars: int = 4
    velocity: float = 0.6
    count: int = 0

    # Time and harmony in phrase beats (0 = the phrase's first downbeat) -------------------------------------
    def _bar(self, pb: float):
        b = self.first + math.floor(pb / 4.0 + 1e-9)
        return b, pb - 4.0 * (b - self.first)

    def chord_of(self, pb: float) -> str:
        b, beat = self._bar(pb)
        bar = self.bars.get(b)
        if bar is None or not bar.chords:
            return ""
        return bar.chord_at(min(beat, bar.beats - 1e-6))

    def time(self, pb: float) -> float | None:
        b, beat = self._bar(pb)
        bar = self.bars.get(b)
        if bar is None:
            prev = self.bars.get(b - 1)
            if prev is None or beat > 1e-6:
                return None
            return prev.start_sec + prev.beats * prev.beat_sec
        sw = self.swing if self.style not in STRAIGHT_STYLES else 0.5
        whole = math.floor(beat + 1e-9)
        frac = beat - whole
        pos = whole + sw if abs(frac - 0.5) < 1e-6 else beat
        return bar.start_sec + pos * bar.beat_sec

    def inst(self, seat: str) -> str:
        """The instrument sitting in ``seat`` for this phrase."""
        return self.seats.get(seat, seat)

    def last_of(self, seat: str, default: int) -> int:
        return self.last.get(self.inst(seat), default)

    # Playing ------------------------------------------------------------------------------------------------------
    def play(self, horn: str, events, pitches, *, part: int = 0, art: str | None = None, at: float = 0.0,
             hold_to: float | None = None, swell_last: float = 0.0, accent: float = 0.0) -> None:
        """``events`` placed at phrase beat ``at``; None pitches rest. The last note may be held to ``hold_to``."""
        if horn not in self.parts_names:
            return
        horn = self.inst(horn)  # the seat's instrument from here on
        h = bh.horn(horn)
        limit = 4.0 * self.n_bars + 0.01
        n = len(events)
        for i, ((o, ln), p) in enumerate(zip(events, pitches)):
            if p is None:
                continue
            o += at
            if i == n - 1 and hold_to is not None:
                ln = max(ln, hold_to - o)
            if o >= limit:
                continue
            ln = min(ln, limit - o)
            s, e = self.time(o), self.time(o + ln)
            if s is None:
                continue
            if e is None:
                e = s + ln * (self.bars[self.first].beat_sec if self.first in self.bars else 0.5)
            dur = (e - s) - (bh.TONGUE_GAP_SEC if i < n - 1 else max(bh.TONGUE_GAP_SEC, 0.12))
            a = art
            if a is None:
                a = "sustain" if dur >= 0.16 else "staccato"
            if a == "staccato":
                dur = min(dur, 0.22)
            if dur < 0.06:
                continue
            off = abs((o % 1.0) - 0.5) < 1e-6 or abs((o % 1.0) - 0.75) < 1e-6
            v = self.velocity + _PART_TRIM.get(part, -0.06) + (0.04 if off else 0.0) + accent + (0.02 if i == n - 1 else 0.0)
            v = min(1.0, max(0.2, v + self.rng.uniform(-0.03, 0.03)))
            jitter = self.rng.uniform(-_JITTER_SEC, _JITTER_SEC)
            start = max(0.0, s + _SEAT_SEC.get(horn, 0.0) + jitter)
            midi = bh.clamp_to_range(int(p), h.low, h.high)
            swell = swell_last if (i == n - 1 and dur > 0.6) else 0.0
            self.notes.setdefault(horn, []).append(bh.HornNote(start, dur, midi, v, a, 0, swell=swell))
            self.last[horn] = midi
            self.count += 1

    def parts_for(self, fig: Figure) -> tuple[str, ...]:
        if fig.parts >= 3 and TROMBONE in self.parts_names:
            return ("trumpet", "tenor", TROMBONE)
        if fig.parts >= 2:
            return ("trumpet", "tenor")
        return (fig.lead,)

    def lead_range(self, horn: str) -> tuple[int, int, int]:
        horn = self.inst(horn)
        lo, hi, c = lead_range_of(horn)
        if horn == "trumpet" and self.style in SOFT_STYLES:
            return lo, hi - 4, c - 2  # a Bossa / Ballad trumpet stays in its warm middle
        return lo, hi, c

    def under_ranges(self, names: Sequence[str]) -> list[tuple[int, int, int]]:
        return [harmony_range_of(self.inst(nm)) for nm in names[1:]]

    def harmonise(self, lead, events, chord_of, names: Sequence[str], *, all_strong: bool = False) -> list:
        """The parts under ``lead`` for the seats ``names[1:]``. A part that sits far below the one above it (a
        baritone under a trumpet, an alto under a flute) is voiced an octave (or two) up, close under the part above,
        and played down where its instrument sits: an open voicing, never a missing part. The trumpet / tenor /
        trombone section keeps its own registers (no shift)."""
        ranges, shifts = [], []
        upper = self.lead_range(names[0])[2]
        for nm in names[1:]:
            lo, hi, c = harmony_range_of(self.inst(nm))
            sh = 12 * max(0, (upper - c - 3) // 12)
            ranges.append((lo + sh, hi + sh, c + sh))
            shifts.append(sh)
            upper = c + sh
        lows = under(lead, events, chord_of, ranges, all_strong=all_strong)
        return [[None if q is None else q - sh for q in ps] for ps, sh in zip(lows, shifts)]

    def section(self, names: Sequence[str], events, *, at: float = 0.0, contour: str = "arch", span: float = 5.0,
                start: int | None = None, all_strong: bool = False, art: str | None = None, hold_to: float | None = None,
                swell_last: float = 0.0, accent: float = 0.0, lead_pitches=None, allow_root: bool = True) -> list:
        """``names[0]`` plays a line on ``events`` (at phrase beat ``at``), the others harmonise it below."""
        chord_of = lambda pb: self.chord_of(pb + at)  # noqa: E731
        top = names[0]
        lo, hi, centre = self.lead_range(top)
        if lead_pitches is None:
            if start is None:
                # Between where the horn left off and the middle of its register, room left for the contour.
                off = {"down": 0.5, "up": -0.5, "arch": -0.3, "valley": 0.3}.get(contour, 0.0) * span
                start = round(0.5 * (self.last_of(top, centre) + centre) + off)
            st = min(hi - 3, max(lo + 3, int(start)))
            lead_pitches = line(events, chord_of, lo, hi, st, contour, span=span, all_strong=all_strong, rng=self.rng,
                                allow_root=allow_root)
        self.play(top, events, lead_pitches, part=0, art=art, at=at, hold_to=hold_to, swell_last=swell_last, accent=accent)
        if len(names) > 1:
            lows = self.harmonise(lead_pitches, events, chord_of, names, all_strong=all_strong)
            for k, (nm, ps) in enumerate(zip(names[1:], lows), start=1):
                self.play(nm, events, ps, part=k, art=art, at=at, hold_to=hold_to, swell_last=swell_last, accent=accent)
        return lead_pitches

    def riff_again(self, names: Sequence[str], events, pitches, src_at: float, at: float, **kw) -> list:
        """The riff written at ``src_at`` played again at ``at``, re-voiced to the chords there."""
        lo, hi, _c = self.lead_range(names[0])
        near = next((p for p in pitches if p is not None), self.last_of(names[0], _c))
        moved = revoice(pitches, events, lambda pb: self.chord_of(pb + src_at), lambda pb: self.chord_of(pb + at),
                        near, lo, hi, all_strong=kw.get("all_strong", False))
        return self.section(names, events, at=at, lead_pitches=moved, **kw)


def _pick(rng: random.Random, cells: Sequence, *, starts_by: float | None = None):
    pool = [c for c in cells if starts_by is None or c[0][0] <= starts_by + 1e-9] or list(cells)
    return pool[rng.randrange(len(pool))]


def _contour(rng: random.Random, options=("arch", "down", "up", "valley")) -> str:
    return options[rng.randrange(len(options))]


_TURN = {"up": "down", "down": "up", "arch": "valley", "valley": "arch"}


def _lines_for(style: str):
    if style == "Bossa nova":
        return BOSSA_LINES, BOSSA_ANSWERS, BOSSA_ANSWERS, 4.0
    if style in ("Ballad", "Jewish ballad"):
        return BOSSA_LINES, BOSSA_ANSWERS, BALLAD_FILLS, 4.0
    if style in LATIN_STYLES:
        return BOSSA_LINES, BOSSA_ANSWERS, BOSSA_ANSWERS, 4.0
    if style in POP_STYLES:
        return POP_HOOKS, BOSSA_ANSWERS, BOSSA_ANSWERS, 4.0
    return SWING_LINES, SWING_ANSWERS, SWING_FILLS, 6.0


def _write_phrase(pen: _Pen, spec: PhraseSpec) -> None:
    fig, n, rng, style = spec.figure, spec.n_bars, pen.rng, pen.style
    names = pen.parts_for(fig)
    lines, answers, fills, span = _lines_for(style)
    end = 4.0 * n
    fill_bar = 4.0 * (n - 1)

    def tenor_fill(at: float) -> None:
        cell = _pick(rng, fills)
        pen.section(("tenor",), cell, at=at, contour=_contour(rng, ("down", "arch", "valley")), span=4.0,
                    start=pen.last_of("tenor", pen.lead_range("tenor")[2] + 2))

    name = fig.name
    if name == "line":
        if n >= 2:
            c = _contour(rng)
            cell = _pick(rng, lines, starts_by=0.5 if fig.pickup else None)
            pen.section(names, cell, contour=c, span=span)
            if n >= 3 and style == "Bossa nova":
                pen.section(names, _pick(rng, lines), at=8.0, contour=_TURN[c], span=span,
                            hold_to=end - 0.5 if n == 4 else None, swell_last=-3.0)
            elif n >= 3:
                pen.section(names, _pick(rng, answers), at=8.0, contour=_TURN[c], span=4.0)
                if n >= 4 and fig.fill:
                    tenor_fill(fill_bar)
        else:
            pen.section(names, _pick(rng, answers), contour=_contour(rng), span=4.0)
    elif name == "solo_line":
        who = fig.lead
        c = _contour(rng)
        cell = _pick(rng, lines, starts_by=0.5 if fig.pickup else None)
        pen.section((who,), cell, contour=c, span=span)
        if n >= 3:
            if style in ("Bossa nova", "Ballad"):
                pen.section((who,), _pick(rng, answers), at=8.0, contour=_TURN[c], span=4.0, swell_last=-3.0)
            elif fig.fill and n >= 4:
                tenor_fill(fill_bar)
    elif name == "line_answer":
        c = _contour(rng)
        pen.section(("tenor",), _pick(rng, lines, starts_by=0.5 if fig.pickup else None), contour=c, span=span)
        if n >= 3:
            st = pen.last_of("tenor", 62) + 7
            two = n >= 4
            cell = _pick(rng, lines) if two else _pick(rng, answers)
            first_half = tuple(e for e in cell if e[0] < 4.0)
            second_half = tuple((o - 4.0, ln) for o, ln in cell if o >= 4.0)
            if two and second_half:
                pen.section(("trumpet",), first_half, at=8.0, contour=_TURN[c], span=span, start=st)
                pen.section(("trumpet", "tenor"), second_half, at=12.0, contour="down", span=3.0, swell_last=-3.0)
            else:
                pen.section(("trumpet", "tenor"), cell, at=8.0, contour=_TURN[c], span=4.0, start=st)
    elif name in ("answer", "answer_solo"):
        who = (fig.lead,) if name == "answer_solo" else names
        pen.section(who, _pick(rng, answers), at=fill_bar, contour=_contour(rng, ("down", "arch")), span=4.0)
    elif name == "trade":
        pen.section(("trumpet",), TRADE[0], at=fill_bar, contour="arch", span=3.0)
        pen.section(("tenor",), TRADE[1], at=fill_bar, contour="down", span=3.0,
                    start=pen.last_of("trumpet", 70) - 8)
    elif name == "call_response":
        cells = (BLUES_RIFFS if style == "Blues groove" else LATIN_RIFFS if style in LATIN_STYLES
                 else POP_RIFFS if style in POP_STYLES else SWING_CALLS)
        call = _pick(rng, cells)
        c = _contour(rng, ("up", "arch", "down"))
        first = pen.section(("trumpet",), call, contour=c, span=4.0)
        if n >= 2:
            pen.section(("tenor",), call, at=4.0, contour=_TURN[c], span=4.0, start=pen.last_of("trumpet", 70) - 9)
        if n >= 3:
            pen.riff_again(("trumpet",), call, first, 0.0, 8.0)
        if n >= 4:
            pen.section(names, CLOSE, at=12.0, contour="down", span=2.0, swell_last=-3.0)
    elif name == "riff":
        cells = {"Blues groove": BLUES_RIFFS, "Funk groove": FUNK_RIFFS, "Latin jazz": LATIN_RIFFS, "Samba": LATIN_RIFFS,
                 "Pop groove": POP_RIFFS, "Rock groove": POP_RIFFS}.get(style, SWING_RIFFS)
        riff = _pick(rng, cells)
        art = None
        pitches = pen.section(names, riff, contour=_contour(rng, ("up", "arch")), span=3.0, art=art)
        reps = [8.0] if n >= 3 else []
        for at in reps:
            pen.riff_again(names, riff, pitches, 0.0, at, art=art)
        if n >= 2:
            # The riff developed: its first half again on the last bar's chord, then a held note.
            half = tuple(e for e in riff if e[0] < 2.0) or riff[:1]
            last_at = fill_bar
            moved = revoice(pitches[: len(half)], half, lambda pb: pen.chord_of(pb), lambda pb: pen.chord_of(pb + last_at),
                            pitches[0] or 70, *pen.lead_range(names[0])[:2])
            tail = half + ((half[-1][0] + half[-1][1] + 0.5, 1.5),)
            pen.section(names, tail, at=last_at, contour="up", span=3.0,
                        lead_pitches=moved + line(((0.0, 1.5),), lambda pb: pen.chord_of(pb + last_at + tail[-1][0]),
                                                 *pen.lead_range(names[0])[:2], (moved[-1] or 70) + 2, "up"),
                        swell_last=-3.0)
    elif name == "stabs":
        cells = (FUNK_STABS if style == "Funk groove" else LATIN_STABS if style in LATIN_STYLES
                 else POP_HITS if style in POP_STYLES else BLUES_STABS)
        cell = _pick(rng, cells)
        pitches = pen.section(names, cell, contour=_contour(rng, ("up", "arch", "valley")), span=3.0, all_strong=True,
                              art="staccato", accent=0.05, allow_root=style in ("Funk groove", "Rock groove"))
        for b in range(1, n):
            at = 4.0 * b
            if b == n - 1:
                held = tuple(e for e in cell if e[0] < 2.0)[:2] or cell[:1]
                held = held[:-1] + ((held[-1][0], max(1.0, 3.0 - held[-1][0])),)
                moved = revoice(pitches[: len(held)], held, lambda pb: pen.chord_of(pb), lambda pb, a=at: pen.chord_of(pb + a),
                                pitches[0] or 70, *pen.lead_range(names[0])[:2], all_strong=True)
                pen.section(names, held, at=at, lead_pitches=moved, all_strong=True, swell_last=-4.0, accent=0.05)
            else:
                pen.riff_again(names, cell, pitches, 0.0, at, all_strong=True, art="staccato", accent=0.05)
    elif name == "ensemble":
        c = _contour(rng, ("arch", "up"))
        pen.section(names, _pick(rng, lines, starts_by=0.5 if fig.pickup else None), contour=c, span=span)
        if n >= 3:
            cell = _pick(rng, lines)
            pen.section(names, cell, at=8.0, contour=_TURN[c], span=span, swell_last=-2.0)
    elif name == "ending":
        if n >= 3:
            pen.section(names, _pick(rng, lines, starts_by=0.5 if fig.pickup else None), contour="arch", span=span)
            pen.section(names, ((0.0, end - 8.0 - 0.5),), at=8.0, contour="down", span=2.0, swell_last=-3.0)
        elif n == 2:
            pen.section(names, _pick(rng, answers), contour="arch", span=4.0)
            pen.section(names, ((0.0, 3.5),), at=4.0, contour="down", span=2.0, swell_last=-3.0)
        else:
            pen.section(names, ((0.0, 3.5),), contour="down", span=2.0, swell_last=-3.0)
    elif name == "moving_pad":
        _moving_pad(pen, spec, names)
    elif name == "wind_fill":
        _wind_fill(pen, spec)
    elif name == "wind_response":
        _wind_response(pen, spec)
    elif name in ("counter", "wind_pad"):
        _counter(pen, spec, sparse=name == "wind_pad")
    if fig.pickup and name != "moving_pad":
        _pickup(pen, spec, names)


def _moving_pad(pen: _Pen, spec: PhraseSpec, names: Sequence[str]) -> None:
    """Ballad: sustained harmony that moves by voice leading -- each chord's guide-tone voicing, with a neighbour
    note inside a long chord; the trumpet joins half-way in a staggered entry; a soft tenor fill to close."""
    fig, n = spec.figure, spec.n_bars
    who = list(pen.parts_for(fig))
    staggered = fig.parts == 2 and fig.lead == "tenor"
    fill = fig.fill and n >= 3
    end = 4.0 * (n - 1) if fill else 4.0 * n
    # Each chord span of the phrase: (start beat, end beat, chord).
    spans: list[list] = []
    for b in range(n):
        bar = pen.bars.get(spec.first + b)
        if bar is None:
            continue
        for chord, a, e in bar.chords:
            s0, e0 = 4.0 * b + a, min(end, 4.0 * b + e)
            if e0 - s0 < 0.5:
                continue
            if spans and spans[-1][2] == chord and abs(spans[-1][1] - s0) < 1e-6:
                spans[-1][1] = e0
            else:
                spans.append([s0, e0, chord])
    if not spans:
        return
    lead = who[0]
    lo, hi, centre = pen.lead_range(lead)
    events, pitches = [], []
    prev = pen.last_of(lead, centre - 2)
    for s0, e0, chord in spans:
        info = chord_info(chord)
        if info is None:
            continue
        cands = [m for m in range(lo, hi + 1) if m % 12 in set(info.guides)] or [m for m in range(lo, hi + 1) if m % 12 in info.strong]
        p = min(cands, key=lambda m: (abs(m - prev), -m))
        if e0 - s0 >= 3.5:
            # A long chord: the top moves by step among its chord tones and tensions (half notes in a one-bar chord,
            # whole notes in a longer one) and comes back, as a section breathes; the parts below follow it.
            seg = 2.0 if e0 - s0 < 6 else 4.0
            nb = sorted(m for m in range(p - 4, p + 5) if m % 12 in info.strong and lo <= m <= hi)
            k = nb.index(p) if p in nb else 0
            d = 1 if pen.rng.random() < 0.5 else -1
            walk = [p]
            at = s0 + seg
            # Out and back: the neighbour on one side, home, the neighbour on the other side -- never a climb.
            for j in range(1, max(1, int(round((e0 - s0) / seg)))):
                if at >= e0 - 1e-6:
                    break
                off = (0, d, 0, -d)[j % 4]
                q = nb[max(0, min(len(nb) - 1, k + off))]
                if off and q == p:
                    q = nb[max(0, min(len(nb) - 1, k - off))]  # no room on that side: the other neighbour
                walk.append(q)
                at += seg
            for j, q in enumerate(walk):
                a = s0 + j * seg
                events.append((a, (e0 - a) if j == len(walk) - 1 else seg))
                pitches.append(q)
        else:
            events.append((s0, e0 - s0))
            pitches.append(p)
        prev = pitches[-1]
    if len(who) > 1:
        lows = pen.harmonise(pitches, events, pen.chord_of, who, all_strong=True)
        if staggered:
            # The tenor holds the whole phrase; the trumpet enters above it half-way through.
            pen.play("tenor", events, lows[0], part=1, art="sustain", swell_last=-3.0)
            half = 4.0 * (n // 2)
            pen.play("trumpet", [e for e in events if e[0] >= half - 1e-6],
                     [p for e, p in zip(events, pitches) if e[0] >= half - 1e-6], part=0, art="sustain", swell_last=-3.0)
        else:
            pen.play(who[0], events, pitches, part=0, art="sustain", swell_last=-3.0)
            for k, (nm, ps) in enumerate(zip(who[1:], lows), start=1):
                pen.play(nm, events, ps, part=k, art="sustain", swell_last=-3.0)
    else:
        pen.play(who[0], events, pitches, part=0, art="sustain", swell_last=-3.0)
    if fill:
        cell = _pick(pen.rng, BALLAD_FILLS)
        pen.section(("tenor",), cell, at=4.0 * (n - 1), contour="down", span=3.0,
                    start=pen.last_of("tenor", pen.lead_range("tenor")[2]))


# --- One wind (BE2 batch 2: the section's plan gives it a single instrument) ---------------------------------------


def _wind_fill(pen: _Pen, spec: PhraseSpec) -> None:
    """One wind's fill: 3-6 notes in the phrase's last bar (now and then its last two), the passing notes stepping
    into a guide tone; when the next phrase rests the fill lands on the next chord's guide tone on its first beat."""
    seat, n, rng, style = spec.figure.lead, spec.n_bars, pen.rng, pen.style
    lo, hi, centre = pen.lead_range(seat)
    two = n >= 4 and style not in SOFT_STYLES and style not in STRAIGHT_STYLES and rng.random() < 0.35
    if two:
        cell, at = _pick(rng, WIND_FILLS_TWO_BARS), 4.0 * (n - 2)
    else:
        cells = (SOFT_WIND_FILLS if style in SOFT_STYLES or style in POP_STYLES
                 else FUNK_WIND_FILLS if style == "Funk groove" or style in LATIN_STYLES else WIND_FILLS)
        cell, at = _pick(rng, cells), 4.0 * (n - 1)
    land = pen.land_next and (pen.first + n) in pen.bars and bool(pen.bars[pen.first + n].chords)
    if land:
        cell = tuple(cell) + ((4.0 * n - at + LAND[0], LAND[1]),)
    saved = pen.n_bars
    if land:
        pen.n_bars = n + 1  # the landing note sounds on the next (resting) phrase's first beat
    try:
        pen.section((seat,), cell, at=at, contour=_contour(rng, ("down", "up", "arch")), span=4.0,
                    start=round(0.5 * (pen.last_of(seat, centre) + centre)))
    finally:
        pen.n_bars = saved
    pen.landed = land


def _wind_response(pen: _Pen, spec: PhraseSpec) -> None:
    """One wind's answer in the gap at the end of the phrase: a one-bar answer, or (four bars, now and then) the
    back half of a two-bar line from the middle of the third bar."""
    seat, n, rng, style = spec.figure.lead, spec.n_bars, pen.rng, pen.style
    lines, answers, _fills, _span = _lines_for(style)
    if n >= 4 and rng.random() < 0.4:
        cell = tuple((o - 2.0, ln) for o, ln in _pick(rng, lines) if o >= 2.0)
        pen.section((seat,), cell, at=4.0 * (n - 2) + 2.0, contour=_contour(rng, ("down", "arch")), span=4.0)
    else:
        pen.section((seat,), _pick(rng, answers), at=4.0 * (n - 1), contour=_contour(rng, ("down", "arch")), span=4.0)


def _counter(pen: _Pen, spec: PhraseSpec, *, sparse: bool = False) -> None:
    """One wind's countermelody: long notes on each chord's guide tones (3rds / 7ths), moving by step where it can,
    out of the tune's register (:data:`COUNTER_RANGE`); a breath before the phrase ends. ``sparse`` (a pad behind a
    soloist): one note every two bars, entering after the phrase's first bar."""
    seat, n = spec.figure.lead, spec.n_bars
    inst = pen.inst(seat)
    lo, hi, centre = COUNTER_RANGE.get(inst, pen.lead_range(seat))
    end = 4.0 * n - 2.0  # a breath: the phrase's last two beats are left to the tune / the soloist
    spans: list[list] = []
    if sparse:
        for b in range(1, n, 2):
            bar = pen.bars.get(spec.first + b)
            if bar is None or not bar.chords:
                continue
            s0 = 4.0 * b
            spans.append([s0, min(end, s0 + 8.0), bar.chords[0][0]])
    else:
        for b in range(n):
            bar = pen.bars.get(spec.first + b)
            if bar is None:
                continue
            for chord, a, e in bar.chords:
                s0, e0 = 4.0 * b + a, min(end, 4.0 * b + e)
                if e0 - s0 < 0.5:
                    continue
                if spans and (spans[-1][2] == chord or s0 - spans[-1][0] < 2.0) and abs(spans[-1][1] - s0) < 1e-6:
                    spans[-1][1] = e0  # a chord shorter than two beats does not move the counterline
                else:
                    spans.append([s0, e0, chord])
    events, pitches = [], []
    prev = pen.last_of(seat, centre)
    prev = min(hi, max(lo, prev))
    for s0, e0, chord in spans:
        if e0 - s0 < 1.0:
            continue
        info = chord_info(chord)
        if info is None:
            continue
        cands = [m for m in range(lo, hi + 1) if m % 12 in set(info.guides)] or \
            [m for m in range(lo, hi + 1) if m % 12 in info.tones]
        if not cands:
            continue
        # By step (a guide tone resolving a half or whole step) first, a held common tone next, a leap last.
        p = min(cands, key=lambda m: (0.0 if 1 <= abs(m - prev) <= 2 else 1.0 if m == prev else 1.5 + abs(m - prev),
                                      abs(m - centre), -m))
        events.append((s0, e0 - s0))
        pitches.append(p)
        prev = p
    if events:
        pen.play(seat, events, pitches, part=0, art="sustain", swell_last=-3.0, accent=-0.04 if sparse else 0.0)


def _pickup(pen: _Pen, spec: PhraseSpec, names: Sequence[str]) -> None:
    """Two or three notes in the bar before the phrase, stepping into its first notes (the parts planed)."""
    if (spec.first - 1) not in pen.bars or not pen.bars[spec.first - 1].chords:
        return
    first: dict[str, tuple[float, int]] = {}
    lim = pen.bars[spec.first].start_sec + 2.0 * pen.bars[spec.first].beat_sec
    for nm in names:
        ns = [x for x in pen.notes.get(pen.inst(nm), ()) if pen.bars[spec.first].start_sec - 0.05 <= x.start_sec <= lim]
        if ns:
            x = min(ns, key=lambda x: x.start_sec)
            first[nm] = (x.start_sec, x.midi)
    names = [nm for nm in names if nm in first]  # the horns the phrase starts with (a line_answer: the tenor alone)
    if not names:
        return
    cell = _pick(pen.rng, PICKUPS)
    target = first[names[0]][1]
    lo, hi, _c = pen.lead_range(names[0])
    info = chord_info(pen.chord_of(-0.25))
    scale = info.scale if info is not None else tuple(range(12))
    # Up the scale into the target, the last note a half step under it (or a scale step above it, falling in).
    lead: list[int] = []
    from_above = pen.rng.random() < 0.35
    cur = target + (2 if from_above else -1)
    if cur > hi:
        cur, from_above = target - 1, False
    lead.append(cur)
    for _ in range(len(cell) - 1):
        cur = _step(cur, scale, 1 if from_above else -1, lo - 2, hi)
        lead.append(cur)
    lead.reverse()
    saved = (pen.first, pen.n_bars)
    pen.first, pen.n_bars = spec.first, spec.n_bars
    pen.play(names[0], cell, lead, part=0, art="sustain" if pen.style in ("Bossa nova", "Ballad") else None)
    for k, nm in enumerate(names[1:], start=1):
        if nm not in first:
            continue
        gap = target - first[nm][1]
        r_lo, r_hi, _rc = harmony_range_of(pen.inst(nm))
        part: list[int | None] = []
        for j, p in enumerate(lead):
            t = p - gap
            # On the chord's scale a third, fourth or sixth under the lead; only the last note, the approach into
            # the phrase, is planed exactly (a chromatic approach in parallel).
            near = [m for m in (t, t - 1, t + 1) if m % 12 in scale and (p - m) in (3, 4, 5, 8, 9)]
            q = t if j == len(lead) - 1 or not near else near[0]
            part.append(q if r_lo <= q <= r_hi else None)
        pen.play(nm, cell, part, part=k, art="sustain" if pen.style in ("Bossa nova", "Ballad") else None)
    pen.first, pen.n_bars = saved


def _label(spec: PhraseSpec) -> str:
    """The figure's label; a planned phrase names its winds (``wind_fill@flute``, ``line+fill@trumpet+alto``)."""
    fig = spec.figure
    if not spec.winds:
        return fig.label()
    ws = by_register(spec.winds)[:3]
    seats = dict(zip(SEATS, ws))
    who = (seats.get(fig.lead, fig.lead),) if fig.parts <= 1 else ws[: max(2, min(fig.parts, len(ws)))]
    bits = [fig.name] + (["pickup"] if fig.pickup else []) + (["fill"] if fig.fill else [])
    return "+".join(bits) + "@" + "+".join(who)


def _sing(pen: _Pen, spec: PhraseSpec, before: dict, beat_sec: float, seed: int) -> None:
    """A wind whose pack has a recorded vibrato sustain (the flute) sings the long, soft notes of this phrase's pad or
    countermelody with it (``backing_horns.choose_vibrato``: ballads, bossa, slow tempi only; never every note). A pack
    without vibrato is not touched, so its phrase is written exactly as before."""
    for nm, notes in pen.notes.items():
        first = before.get(nm, 0)
        if len(notes) <= first or not bh.has_vibrato(nm):
            continue
        notes[first:] = bh.choose_vibrato(notes[first:], style=pen.style, part=spec.figure.name, beat_sec=beat_sec,
                                          seed=f"{int(seed)}:{spec.first}:{nm}")


# Each instrument's own way of playing (owner 2026-12-12: "A flute part should not simply be a trumpet part played with
# flute samples"): (legato: how much of the gap to the next note a note fills inside a phrase -- 1.0 fully connected,
# lower a cleaner separation; velocity offset). Flute, clarinet and trombone sing connected lines and sit lighter; the
# trumpet and the baritone articulate short notes crisply with a little more attack. Registers are per instrument
# already (WIND_LEAD_RANGE / COUNTER_RANGE); the breaths come after (backing_horns.breathe).
CHARACTER: dict[str, tuple[float, float]] = {
    "flute": (0.98, -0.06), "clarinet": (0.96, -0.03), "soprano": (0.94, -0.03), "alto": (0.9, 0.0),
    "tenor": (0.92, 0.0), "trumpet": (0.82, 0.03), "trombone": (0.96, -0.02), "baritone": (0.8, 0.02),
}


def _fourth_part(pen: "_Pen", spec: PhraseSpec, before: dict) -> None:
    """A fourth wind in a section (owner 2026-12-12: "Remove the three-instrument limitation where a larger horn
    section is musically appropriate", e.g. Superstition's baritone): it doubles the section's lowest written part an
    octave down, inside its own range -- the low punch a baritone gives a funk / soul section. Only for section
    figures (two or more parts); a one-wind phrase is never doubled."""
    ws = by_register(spec.winds) if spec.winds else ()
    if len(ws) < 4 or spec.figure.parts < 2:
        return
    fourth = ws[3]
    seated = [pen.seats.get(seat, seat) for seat in SEATS if seat in pen.seats]
    written = [nm for nm in reversed(seated) if len(pen.notes.get(nm, ())) > before.get(nm, 0)]
    if not written:
        return
    src = written[0]  # the lowest seat that played in this phrase
    lo, hi, _c = WIND_HARMONY_RANGE.get(fourth, (38, 56, 47))
    out = pen.notes.setdefault(fourth, [])
    for x in pen.notes[src][before.get(src, 0):]:
        m = int(x.midi) - 12
        while m > hi:
            m -= 12
        while m < lo:
            m += 12
        out.append(replace(x, midi=m, velocity=max(0.05, float(x.velocity) - 0.03)))
    pen.last[fourth] = out[-1].midi if out else pen.last.get(fourth, lo)


def _character(name: str, notes: Sequence, beat: float) -> list:
    from dataclasses import replace as _rep

    legato, dv = CHARACTER.get(name, (0.9, 0.0))
    out = []
    by_voice: dict[int, list] = {}
    for x in notes:
        by_voice.setdefault(int(getattr(x, "voice", 0)), []).append(x)
    for ns in by_voice.values():
        ns = sorted(ns, key=lambda x: x.start_sec)
        for i, x in enumerate(ns):
            dur = float(x.dur_sec)
            nxt = ns[i + 1].start_sec if i + 1 < len(ns) else None
            gap = (nxt - (x.start_sec + dur)) if nxt is not None else None
            if gap is not None and 0.0 < gap <= 0.75 * beat and legato >= 0.9:
                dur = (nxt - x.start_sec) * legato  # a sung line: connected inside the phrase
            elif legato < 0.9 and dur < 0.75 * beat:
                dur *= legato  # a crisp short note
            out.append(_rep(x, dur_sec=max(0.05, dur), velocity=float(min(1.0, max(0.05, x.velocity + dv)))))
    return sorted(out, key=lambda x: x.start_sec)


def write(bars: Sequence, specs: Sequence[PhraseSpec], *, style: str, swing: float = 0.5, seed: int = 0,
          horns: Sequence[str] = ("trumpet", "tenor"), trombone: bool = False) -> Written:
    """Each horn's notes for the song's phrases (``specs``, in order). ``bars`` are the take's
    :class:`backing_horn_arranger.ArrBar` (one per rendered bar). ``trombone``: the third part may play."""
    by_index = {b.index: b for b in bars}
    names = tuple(horns) + ((TROMBONE,) if trombone and TROMBONE not in horns else ())
    # The take's own seats: the top / second horn (and the trombone's third part); a planned phrase re-seats them.
    default_seats = dict(zip(SEATS, tuple(horns)[:2] + ((TROMBONE,) if TROMBONE in names else ())))
    planned = any(s.winds for s in specs)
    pen = _Pen(by_index, float(swing), random.Random(zlib.crc32(f"catalog-horn-lines:{LINES_VERSION}:{style}:{int(seed)}".encode())),
               str(style), SEATS[: len(default_seats)])
    # Only the instruments that play get a part (and so a render: each pack opens only when it is used).
    present = sorted({w for s in specs for w in s.winds}) if planned else list(names)
    pen.notes = {} if planned else {nm: [] for nm in names}
    for nm in present:
        if nm == TROMBONE:
            pen.last[nm] = TROMBONE_RANGE[2]
        else:
            pen.last[nm] = (LEAD_RANGE.get(nm) or WIND_LEAD_RANGE.get(nm) or LEAD_RANGE["tenor"])[2]
    envelope: list[tuple[float, str]] = []
    counts: list[tuple[int, int]] = []
    plays = [s.texture != "rest" and s.figure.name != "rest" for s in specs]
    for k, spec in enumerate(specs):
        pen.first, pen.n_bars, pen.count = spec.first, spec.n_bars, 0
        pen.velocity = _BASE_VELOCITY + _TEXTURE_DYNAMIC.get(spec.texture, 0.0) + float(spec.dynamic)
        if spec.winds:
            ws = by_register(spec.winds)[:3]
            pen.seats, pen.parts_names = dict(zip(SEATS, ws)), SEATS[: len(ws)]
        else:
            pen.seats, pen.parts_names = dict(default_seats), SEATS[: len(default_seats)]
        pen.land_next = k + 1 < len(specs) and not plays[k + 1]
        landed_before, pen.landed = pen.landed, False
        start = float(spec.first)
        if landed_before and not plays[k] and envelope:
            start = max(envelope[-1][0] + 0.25, spec.first + LAND_BARS)  # the landing note keeps the fill's level
        if spec.texture != "rest" and spec.figure.name != "rest" and spec.first in by_index:
            before = {nm: len(v) for nm, v in pen.notes.items()}
            take_rng = pen.rng
            if spec.motif >= 0:
                # The same motif comes back with the same cells and contour; its development (variant) differs.
                pen.rng = random.Random(zlib.crc32(f"motif:{style}:{int(seed)}:{spec.motif}:{spec.figure.name}:{spec.variant}".encode()))
            _write_phrase(pen, spec)
            pen.rng = take_rng
            _fourth_part(pen, spec, before)
            _sing(pen, spec, before, by_index[spec.first].beat_sec, seed)
            t0 = by_index[spec.first].start_sec
            early = [x.start_sec for nm, v in pen.notes.items() for x in v[before.get(nm, 0):] if x.start_sec < t0 - 0.05]
            if early and envelope:
                bar_sec = by_index[spec.first].beat_sec * by_index[spec.first].beats
                # The pickup's bar belongs to this phrase's level, not the rest before it.
                start = max(envelope[-1][0] + 0.25, spec.first - (t0 - min(early)) / bar_sec - 0.03)
        envelope.append((start, spec.texture))
        counts.append((spec.first, pen.count))
    beat = next(iter(by_index.values())).beat_sec if by_index else 0.5
    notes = {nm: bh.breathe(_character(nm, v, beat)) for nm, v in pen.notes.items()}
    return Written(
        notes=notes,
        phrases=tuple((s.first, s.texture) for s in specs),
        envelope=tuple(envelope),
        figures=tuple((s.first, _label(s) if s.texture != "rest" else "rest") for s in specs),
        counts=tuple(counts),
    )


__all__ = (
    "ChordInfo",
    "Figure",
    "LINES_VERSION",
    "PhraseSpec",
    "Written",
    "chord_info",
    "is_strong",
    "line",
    "revoice",
    "under",
    "write",
)
