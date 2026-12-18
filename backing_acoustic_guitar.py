"""Recorded steel-string, nylon-string and archtop guitars for the section textures (BE2, 2026-12-07).

Off unless its pack exists: an instrument plays only when ``assets/instruments/<pack>/manifest.json`` is on the server
(built by ``tools/prepare_guitar_packs.py``) and ``MUSIC_ACOUSTIC_GUITARS`` is not switched off ("0"). With no pack
present nothing here is used: the song's instrumentation plan is made exactly as before (:func:`available_instruments`
is empty), and :func:`renderer_tag` is "" so no take changes its identity.

Who plays it: ``backing_audio`` asks the song's plan (``backing_instrumentation_plan``) for its guitar, with these packs
among the instruments it may choose. When the plan's guitar is ``acoustic_steel`` / ``acoustic_nylon`` /
``archtop_guitar`` and the section-by-section accompaniment (``MUSIC_SECTION_ARRANGEMENT``) is on, each bar's
:class:`backing_section_accompaniment.SectionBar` names the section's ``guitar_texture`` and this module plays it:

* **strum** -- strokes built from single string notes, as a hand crosses the strings: 8-25 ms from the first string to
  the last (quicker on a hard stroke), down on the beat (low to high, every string) and up on the "and" (high to low,
  only the thin strings, softer); the hand keeps moving so the direction alternates; accents on the strong beats; a
  string rings until it is struck again, so the bass strings sound on under an upstroke. ``chug`` (the planner's Rock
  texture on an acoustic) is straight 8th strums.
* **fingerpick** -- the thumb on the bass strings on the beats (alternating bass, Travis style, on the steel guitar in
  4/4; root and fifth on 1 and 3 on the nylon), the fingers on the upper strings between them; 3/4 is p-i-m-a-m-i.
  Every note lets ring until its string is played again (and a little into the next chord).
* **arpeggio** / **clean_arpeggio** -- a broken chord in 8ths, up through the voicing and back, ringing.
* **comp** -- the archtop: 3-4 note shells (root, 3rd, 7th) as Freddie Green quarters, or on 2 and 4 with an
  occasional anticipation of the next chord on the "and" of 4 (lighter under a solo); short, damped chords, with the
  fretting hand's release noise and the odd muted "chk" from the pack. On the nylon (bossa / Latin) a bossa comp: the
  thumb on 1 and 3, short chord pinches on a two-bar syncopation.

Voicings come from the app's guitar voicing engine (``guitar_voicing_engine.build_level_guitar_voicings``: the
Intermediate level -- open and barre shapes -- for strums and picking, the Advanced level reduced to a shell for the
archtop), checked against the chord's own notes; a stacked fallback voicing is used when the engine has nothing.
Everything is a pure function of the song: the same take always plays the same way.
"""

from __future__ import annotations

import json
import math
import pathlib
import zlib
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Sequence

import numpy as np

import backing_take_storage as _ts
from backing_sound_defaults import sound_switch as _sound_switch

ROOT = pathlib.Path(__file__).resolve().parent / "assets" / "instruments"
# The planner's guitar names (backing_instrumentation_plan.STEEL / NYLON / ARCHTOP) -> pack folders.
PACKS = {"acoustic_steel": "acoustic_guitar_steel", "acoustic_nylon": "acoustic_guitar_nylon",
         "archtop_guitar": "archtop_guitar"}
_SHORT = {"acoustic_steel": "st", "acoustic_nylon": "ny", "archtop_guitar": "at"}
SWITCH = "MUSIC_ACOUSTIC_GUITARS"
VERSION = 1
OPEN_STRINGS = (40, 45, 50, 55, 59, 64)  # E A D G B e
# The top of a chord voicing: under the melody's space (an open G on the high string is 67).
TOP_NOTE = {"acoustic_steel": 71, "acoustic_nylon": 71, "archtop_guitar": 70}
STRUM_SPREAD_MS = (8.0, 25.0)  # first string to last
COMP_HELD_BEATS = (0.32, 0.5)  # a damped comp chord
# Level of the guitar against the rhythm section (RMS), and its slot EQ in the band (backing_eq stages).
BALANCE = {"acoustic_steel": 0.42, "acoustic_nylon": 0.40, "archtop_guitar": 0.36}
_ARCHTOP_TONE = "clean"
_TAIL_SEC = 0.8
_OFF = {"0", "off", "false", "no"}
_CHORUS = frozenset({"chorus", "refrain", "out", "outro", "interlude"})


# --- Availability ------------------------------------------------------------------------------------------------


def enabled() -> bool:
    """``MUSIC_ACOUSTIC_GUITARS`` is not switched off (unset = on: the packs themselves decide)."""
    return str(_sound_switch(SWITCH) or "").strip().lower() not in _OFF


def pack_dir(instrument: str) -> pathlib.Path | None:
    name = PACKS.get(str(instrument or ""))
    return ROOT / name if name else None


def pack_present(instrument: str) -> bool:
    d = pack_dir(instrument)
    return d is not None and (d / "manifest.json").is_file()


def plays(instrument: str) -> bool:
    return enabled() and pack_present(instrument)


def available_instruments() -> tuple[str, ...]:
    """The planner names of the guitars this server can play (``()`` with no pack: the plan is made as before)."""
    if not enabled():
        return ()
    return tuple(i for i in PACKS if pack_present(i))


def renderer_tag() -> str:
    """Part of a take's identity: '' while no pack is present (no take changes)."""
    avail = available_instruments()
    if not avail:
        return ""
    return f"+acgtr{VERSION}-" + ".".join(_SHORT[i] for i in avail)


@lru_cache(maxsize=3)
def _instrument(instrument: str):
    from backing_sampled_instrument import SampledInstrument

    return SampledInstrument(pack_dir(instrument))


@lru_cache(maxsize=3)
def pack_range(instrument: str) -> tuple[int, int]:
    manifest = json.loads((pack_dir(instrument) / "manifest.json").read_text(encoding="utf-8"))
    rng = manifest.get("range")
    if rng:
        return int(rng[0]), int(rng[1])
    keys = [int(z["key"]) for z in manifest["zones"]]
    return min(keys), max(keys)


def fit_range(midi: int, low: int, high: int) -> int:
    m = int(midi)
    while m < low:
        m += 12
    while m > high:
        m -= 12
    return min(high, max(low, m))


def _roll(*parts) -> float:
    return (zlib.crc32(":".join(str(p) for p in parts).encode("utf-8")) % 100000) / 100000.0


# --- Voicings ----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Voicing:
    notes: tuple[int, ...]  # low to high, one per string
    strings: tuple[int, ...]  # the string each note is on (0 = low E)

    @property
    def bass(self) -> int:
        return self.notes[0]


def _parse_shape(shape: str) -> tuple[tuple[int, int], ...] | None:
    """A 6-character fret string (low E .. high e, ``x`` muted) as ``(string, midi)`` pairs."""
    if not isinstance(shape, str) or len(shape) != 6:
        return None
    out = []
    for i, ch in enumerate(shape):
        if ch in "xX":
            continue
        if not ch.isdigit():
            return None
        out.append((i, OPEN_STRINGS[i] + int(ch)))
    return tuple(out)


@lru_cache(maxsize=512)
def _engine_shape(chord: str, level: str) -> str:
    """The voicing engine's grip for one chord ('' when it has none)."""
    try:
        from guitar_voicing_engine import build_level_guitar_voicings

        events = build_level_guitar_voicings([str(chord)], level=level)
        return str(events[0].shape) if events else ""
    except Exception:
        return ""


def _stacked(notes: Sequence[int], top: int) -> Voicing:
    """A guitar-like voicing when the engine has none: the root on a bass string, then each string a 3rd to a 5th above
    the last, covering the chord's other tones first."""
    pcs = list(dict.fromkeys(int(n) % 12 for n in notes))
    bass = 40 + (pcs[0] - 40) % 12
    out = [(0 if bass < 45 else 1, bass)]
    have = {bass % 12}
    for s in range(out[0][0] + 1, 6):
        prev = out[-1][1]
        lo, hi = max(prev + 3, OPEN_STRINGS[s]), min(prev + 7, OPEN_STRINGS[s] + 7, top)
        cands = [m for m in range(lo, hi + 1) if m % 12 in pcs]
        if not cands:
            continue
        fresh = [m for m in cands if m % 12 not in have]
        pick = (fresh or cands)[0]
        out.append((s, pick))
        have.add(pick % 12)
    return Voicing(tuple(m for _s, m in out), tuple(s for s, _m in out))


def _shell(v: Voicing, notes: Sequence[int], size: int) -> Voicing:
    """At most ``size`` notes: the bass, the guide tones (3rd, 7th or 6th), then the highest others."""
    if len(v.notes) <= size:
        return v
    root = int(notes[0]) % 12
    keep = [0]
    for i in range(1, len(v.notes)):
        if len(keep) < size and (v.notes[i] - root) % 12 in (3, 4, 9, 10, 11) and \
                v.notes[i] % 12 not in {v.notes[k] % 12 for k in keep}:
            keep.append(i)
    for i in range(len(v.notes) - 1, 0, -1):
        if len(keep) >= size:
            break
        if i not in keep and v.notes[i] % 12 not in {v.notes[k] % 12 for k in keep}:
            keep.append(i)
    keep.sort()
    return Voicing(tuple(v.notes[i] for i in keep), tuple(v.strings[i] for i in keep))


@lru_cache(maxsize=2048)
def voicing(chord: str, notes: tuple[int, ...], kind: str = "open", top: int = 71) -> Voicing:
    """The grip for ``chord`` (its sounding notes ``notes``): ``open`` (strums, picking) or ``shell`` (jazz comping)."""
    if not notes:
        return Voicing((), ())
    pcs = {int(n) % 12 for n in notes}
    parsed = _parse_shape(_engine_shape(str(chord), "Advanced" if kind == "shell" else "Intermediate")) if chord else None
    v = None
    if parsed and len(parsed) >= 3:
        got = {m % 12 for _s, m in parsed}
        if got <= pcs and len(got) >= min(3, len(pcs)):
            v = Voicing(tuple(m for _s, m in parsed), tuple(s for s, _m in parsed))
    if v is None:
        v = _stacked(notes, top)
    while len(v.notes) > 3 and v.notes[-1] > top:  # stay under the melody's space
        v = Voicing(v.notes[:-1], v.strings[:-1])
    if v.notes[-1] > top:
        v = _stacked(notes, top)
    if kind == "shell":
        v = _shell(v, notes, 4)
    return v


# --- What a bar plays (pure) --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class GNote:
    t: float  # seconds from the bar's start
    held: float  # seconds held before the release
    midi: int  # 0 for a noise (dead stroke / release)
    velocity: float
    role: str  # strum | thumb | finger | arp | comp | dead | release
    stroke: int  # notes of one strum / chord share it
    beat: float  # the grid position the stroke belongs to (beats from the bar's start)
    up: bool = False
    release: float = 0.08
    string: int = -1  # 0 = low E .. 5 = high e (-1: a noise)


Segment = tuple  # (start beat, end beat, chord symbol, sounding notes)

_STRUM_4 = (
    ((0.0, 0), (1.0, 0), (1.5, 1), (2.5, 1), (3.0, 0), (3.5, 1)),  # D . D U . U D U: the campfire pattern
    ((0.0, 0), (1.0, 0), (1.5, 1), (2.0, 0), (2.5, 1), (3.0, 0), (3.5, 1)),
    ((0.0, 0), (0.5, 1), (1.0, 0), (1.5, 1), (2.0, 0), (2.5, 1), (3.0, 0), (3.5, 1)),  # straight 8ths
)
_STRUM_3 = (
    ((0.0, 0), (1.0, 0), (1.5, 1), (2.0, 0), (2.5, 1)),
    ((0.0, 0), (1.0, 0), (2.0, 0)),
)


def beside_electric(texture: str, electric_part: str) -> str:
    """The acoustic-style guitar's texture when the electric guitar plays too (owner 2026-12-12: complementary parts,
    not the same accompaniment twice): open strummed chords under the electric's palm mutes, riffs, stabs or boogie;
    fingerpicking under its strum. A rest stays a rest."""
    t = str(texture or "")
    if t in ("", "rest"):
        return t
    return "fingerpick" if str(electric_part or "") in ("strum", "arena") else "strum"


def _texture_pattern(texture: str, instrument: str) -> str:
    t = str(texture or "")
    if t in ("strum", "chug"):
        return "strum"
    if t == "fingerpick":
        return "fingerpick" if instrument != "archtop_guitar" else "arpeggio"
    if t in ("arpeggio", "clean_arpeggio"):
        return "arpeggio"
    if t == "comp":
        return "comp"
    return "rest"


def _time(beat: float, pulse: float, swing: float) -> float:
    whole = math.floor(beat + 1e-9)
    frac = beat - whole
    pos = whole + swing if abs(frac - 0.5) < 1e-6 else beat
    return pos * pulse


def _ring(events: list[dict], seg_end_sec: float, ring_over: float) -> None:
    """Each note held until its string is struck again, or to the segment's end (+ ``ring_over``)."""
    by_string: dict[int, list[dict]] = {}
    for e in events:
        by_string.setdefault(e["string"], []).append(e)
    for notes in by_string.values():
        notes.sort(key=lambda e: e["t"])
        for i, e in enumerate(notes):
            end = notes[i + 1]["t"] if i + 1 < len(notes) else seg_end_sec + ring_over
            e["held"] = max(0.03, end - e["t"] - 0.005)


def _spread(n: int, total_ms: float, seed, key) -> list[float]:
    """Offsets (s) of ``n`` strings across a stroke lasting ``total_ms``: monotonic, the first at 0, the last at the end."""
    if n <= 1:
        return [0.0]
    gap = total_ms / 1000.0 / (n - 1)
    out = [0.0]
    for k in range(1, n - 1):
        out.append(k * gap + (_roll(seed, "sp", key, k) - 0.5) * 0.3 * gap)
    out.append(total_ms / 1000.0)
    return out


def _strum(segs, *, instrument, pulse, bpb, swing, seed, bar_index, role, repeat_index, density, top,
           eighths: bool = False) -> list[GNote]:
    chorus = role in _CHORUS or eighths
    if bpb == 4:
        if eighths:
            idx = 2
        else:
            idx = 2 if chorus and _roll(seed, "busy", bar_index // 2) < 0.5 else 1 if chorus else 0
            if repeat_index % 2 == 1:
                idx = (idx + 1) % len(_STRUM_4)
        grid = _STRUM_4[idx]
    elif bpb == 3:
        grid = _STRUM_3[1 if role in ("intro", "solo") else 0]
    else:
        grid = tuple((float(b), 0) for b in range(int(bpb)))
    raw: list[dict] = []
    out: list[GNote] = []
    stroke = 0
    for s0, s1, chord, notes in segs:
        v = voicing(str(chord), tuple(notes), "open", top)
        if not v.notes:
            continue
        seg_events: list[dict] = []
        for beat, up in grid:
            if not (s0 - 1e-6 <= beat < s1 - 1e-6):
                continue
            strong = abs(beat) < 1e-6 or (bpb == 4 and abs(beat - 2.0) < 1e-6)
            if up and not strong and _roll(seed, "drop", bar_index, beat) > density + 0.15:
                continue  # the hand moves past without touching the strings
            vel = (0.88 if strong else 0.74 if not up else 0.58) * (1.04 if chorus else 1.0)
            vel = min(1.0, vel + (_roll(seed, "sv", bar_index, beat) - 0.5) * 0.06)
            pairs = list(zip(v.strings, v.notes))
            if up:
                pairs = pairs[-3:][::-1]  # an upstroke catches the thin strings, high to low
            lo, hi = STRUM_SPREAD_MS
            total = hi - (hi - lo) * vel + (_roll(seed, "spd", bar_index, beat) - 0.5) * 4.0
            total = min(hi, max(lo, total * (0.8 if up else 1.0)))
            offs = _spread(len(pairs), total, seed, (bar_index, beat))
            t0 = _time(beat, pulse, swing) + (_roll(seed, "tm", bar_index, beat) - 0.5) * 0.008
            for k, ((string, midi), off) in enumerate(zip(pairs, offs)):
                seg_events.append(dict(t=max(0.0, t0) + off, string=string, midi=midi, stroke=stroke, beat=beat, up=bool(up),
                                       velocity=max(0.2, vel * (1.0 - (0.03 if up else 0.04) * k))))
            stroke += 1
        _ring(seg_events, s1 * pulse, 0.0)
        raw += seg_events
    for e in sorted(raw, key=lambda e: (e["t"], e["midi"])):
        out.append(GNote(e["t"], e["held"], e["midi"], e["velocity"], "strum", e["stroke"], e["beat"], e["up"], 0.06,
                         e["string"]))
    return out


def _fingerpick(segs, *, instrument, pulse, bpb, swing, seed, bar_index, role, repeat_index, density, top) -> list[GNote]:
    travis = instrument == "acoustic_steel" and bpb == 4
    raw: list[dict] = []
    stroke = 0
    for s0, s1, chord, notes in segs:
        v = voicing(str(chord), tuple(notes), "open", top)
        if len(v.notes) < 2:
            continue
        pairs = list(zip(v.strings, v.notes))
        bass = pairs[0]
        alt = pairs[1] if len(pairs) > 2 and pairs[1][0] <= 2 else pairs[0]
        upper = pairs[-3:] if len(pairs) >= 4 else pairs[1:]
        plan: list[tuple[float, str, tuple[int, int]]] = []
        if bpb == 3:
            plan += [(0.0, "thumb", bass)]
            order = [0, 1, 2, 1, 0] if len(upper) >= 3 else [0, len(upper) - 1, 0, len(upper) - 1, 0]
            for k, b in enumerate((0.5, 1.0, 1.5, 2.0, 2.5)):
                plan.append((b, "finger", upper[min(order[k], len(upper) - 1)]))
        elif travis:
            for b in range(4):
                plan.append((float(b), "thumb", bass if b % 2 == 0 else alt))
            order = (2, 1, 2, 0) if (repeat_index + bar_index // 4) % 2 == 0 else (1, 2, 0, 2)
            for k, b in enumerate((0.5, 1.5, 2.5, 3.5)):
                plan.append((b, "finger", upper[min(order[k], len(upper) - 1)]))
            if _roll(seed, "pinch", bar_index) < 0.6:
                plan.append((0.0, "finger", upper[-1]))  # the pinch: thumb and top string together
        else:
            # p-i-m-a: the thumb on 1 and 3 (root, then the alternate bass), the fingers climbing between; every other
            # cell turns back down (a-m-i), so the figure breathes.
            for cell, b in enumerate(range(0, int(bpb), 2)):
                plan.append((float(b), "thumb", bass if cell % 2 == 0 else alt))
                order = (0, 1, 2) if (cell + repeat_index) % 2 == 0 else (2, 1, 0)
                for k, h in enumerate((0.5, 1.0, 1.5)):
                    plan.append((b + h, "finger", upper[min(order[k], len(upper) - 1)]))
        seg_events: list[dict] = []
        for b, who, (string, midi) in sorted(plan, key=lambda p: (p[0], p[1] != "thumb")):
            if not (s0 - 1e-6 <= b < s1 - 1e-6):
                continue
            if who == "finger" and abs(b - round(b)) > 1e-6 and _roll(seed, "fp", bar_index, b, string) > density + 0.3:
                continue  # a finger rests: never too busy
            if who == "thumb":
                vel = 0.6 if abs(b) < 1e-6 else 0.52
            else:
                vel = 0.46 + 0.06 * (string == upper[-1][0]) + (_roll(seed, "fv", bar_index, b, string) - 0.5) * 0.06
            if instrument == "acoustic_nylon":
                vel *= 0.85  # the fingerstyle layer
            t = _time(b, pulse, swing) + (_roll(seed, "ft", bar_index, b, string) - 0.5) * 0.008
            seg_events.append(dict(t=max(0.0, t), string=string, midi=midi, stroke=stroke, beat=b, role=who, velocity=vel))
            stroke += 1
        _ring(seg_events, s1 * pulse, 0.12)
        raw += seg_events
    return [GNote(e["t"], e["held"], e["midi"], e["velocity"], e["role"], e["stroke"], e["beat"], False, 0.22, e["string"])
            for e in sorted(raw, key=lambda e: (e["t"], e["midi"]))]


def _arpeggio(segs, *, instrument, pulse, bpb, swing, seed, bar_index, role, repeat_index, density, top) -> list[GNote]:
    raw: list[dict] = []
    stroke = 0
    for s0, s1, chord, notes in segs:
        v = voicing(str(chord), tuple(notes), "open", top)
        if len(v.notes) < 2:
            continue
        pairs = list(zip(v.strings, v.notes))
        n = len(pairs)
        cycle = list(range(n)) + list(range(n - 2, 0, -1))
        if repeat_index % 2 == 1 and n >= 4:
            cycle = [0, 2, 1, 3] + list(range(4, n)) + list(range(n - 2, 0, -1))  # the same chord, another path
        seg_events: list[dict] = []
        b, i = s0, 0
        while b < s1 - 1e-6:
            string, midi = pairs[cycle[i % len(cycle)]]
            first = i == 0
            vel = (0.6 if first else 0.5) + (_roll(seed, "av", bar_index, b) - 0.5) * 0.06
            t = _time(b, pulse, swing) + (_roll(seed, "at", bar_index, b) - 0.5) * 0.008
            seg_events.append(dict(t=max(0.0, t), string=string, midi=midi, stroke=stroke, beat=b, velocity=vel))
            stroke += 1
            b += 0.5
            i += 1
        _ring(seg_events, s1 * pulse, 0.1)
        raw += seg_events
    return [GNote(e["t"], e["held"], e["midi"], e["velocity"], "arp", e["stroke"], e["beat"], False, 0.2, e["string"])
            for e in sorted(raw, key=lambda e: (e["t"], e["midi"]))]


def _chord_hit(out: list, v: Voicing, t: float, beat: float, held: float, vel: float, stroke: int, seed, key) -> None:
    """One short comp chord: its notes a few ms apart (a quick downstroke)."""
    offs = _spread(len(v.notes), 6.0 + 4.0 * _roll(seed, "cs", key), seed, key)
    for k, (midi, string, off) in enumerate(zip(v.notes, v.strings, offs)):
        out.append(GNote(max(0.0, t + off), held, midi, max(0.2, vel * (1.0 - 0.03 * k)), "comp", stroke, beat, False, 0.04,
                         string))


def _comp(segs, *, instrument, pulse, bpb, swing, seed, bar_index, role, repeat_index, density, top, next_chord=None,
          has_dead=False, has_release=False) -> list[GNote]:
    out: list[GNote] = []
    stroke = 0
    if instrument == "archtop_guitar":
        two_four = role in ("solo", "intro") or (role == "verse" and repeat_index % 2 == 1) or 60.0 / max(pulse, 1e-6) > 220
        light = role == "solo"
        for s0, s1, chord, notes in segs:
            v = voicing(str(chord), tuple(notes), "shell", top)
            if not v.notes:
                continue
            beats = [float(b) for b in range(int(bpb)) if s0 - 1e-6 <= b < s1 - 1e-6]
            if two_four and bpb == 4:
                beats = [b for b in beats if b in (1.0, 3.0)]
            for b in beats:
                accent = b in (1.0, 3.0)
                vel = (0.6 if accent else 0.52) * (0.85 if light else 1.0) + (_roll(seed, "cv", bar_index, b) - 0.5) * 0.05
                held_b = COMP_HELD_BEATS[0] + (COMP_HELD_BEATS[1] - COMP_HELD_BEATS[0]) * _roll(seed, "ch", bar_index, b)
                t = _time(b, pulse, swing) + (_roll(seed, "ct", bar_index, b) - 0.5) * 0.006
                _chord_hit(out, v, t, b, held_b * pulse, vel, stroke, seed, (bar_index, b))
                stroke += 1
                if has_release and _roll(seed, "rel", bar_index, b) < 0.3:
                    out.append(GNote(t + held_b * pulse, 0.0, 0, 0.5, "release", stroke, b))
                if has_dead and two_four and not light and _roll(seed, "chk", bar_index, b) < 0.2 and b - 0.5 >= s0:
                    out.append(GNote(_time(b - 0.5, pulse, swing), 0.0, 0, 0.35, "dead", stroke, b - 0.5))
        # An anticipation: the next chord pushed onto the "and" of the last beat (2-and-4 comping only).
        if (two_four and bpb == 4 and next_chord is not None and segs and segs[-1][1] >= bpb - 1e-6
                and _roll(seed, "anti", bar_index) < 0.25):
            nchord, nnotes = next_chord
            nv = voicing(str(nchord), tuple(nnotes), "shell", top) if nnotes else Voicing((), ())
            if nv.notes and set(nv.notes) != set(voicing(str(segs[-1][2]), tuple(segs[-1][3]), "shell", top).notes):
                _chord_hit(out, nv, _time(bpb - 0.5, pulse, swing), bpb - 0.5, 0.45 * pulse, 0.6, stroke, seed, (bar_index, "anti"))
        return sorted(out, key=lambda g: (g.t, g.midi))
    # Bossa / Latin comp (nylon, or a steel guitar given a comp texture): the thumb on 1 and 3, chord pinches on a
    # two-bar syncopation.
    hits = (0.0, 1.5, 3.0) if bar_index % 2 == 0 else (0.5, 2.0, 3.0)
    if bpb != 4:
        hits = tuple(float(b) for b in range(int(bpb)))
    for s0, s1, chord, notes in segs:
        v = voicing(str(chord), tuple(notes), "open", top)
        if len(v.notes) < 3:
            continue
        upper = Voicing(v.notes[-3:], v.strings[-3:])
        fifth = next((m for m in v.notes[1:3] if (m - v.notes[0]) % 12 == 7), v.notes[0])
        for b in (0.0, 2.0) if bpb == 4 else (0.0,):
            if s0 - 1e-6 <= b < s1 - 1e-6:
                m = v.notes[0] if b == 0.0 or fifth == v.notes[0] else fifth
                out.append(GNote(_time(b, pulse, swing), min(0.95 * pulse, (s1 - b) * pulse), m, 0.55, "thumb", stroke, b,
                                 False, 0.12, v.strings[v.notes.index(m)]))
                stroke += 1
        for b in hits:
            if s0 - 1e-6 <= b < s1 - 1e-6 and _roll(seed, "bh", bar_index, b) <= density + 0.5:
                held = min(0.55 * pulse, (s1 - b) * pulse)
                _chord_hit(out, upper, _time(b, pulse, swing), b, held, 0.48, stroke, seed, (bar_index, b))
                stroke += 1
    return sorted(out, key=lambda g: (g.t, g.midi))


def bar_notes(instrument: str, texture: str, segments: Sequence[Segment], *, pulse: float, beats_per_bar: int = 4,
              seed: str = "", bar_index: int = 0, role: str = "", repeat_index: int = 0, swing: float = 0.5,
              next_chord: tuple[str, tuple[int, ...]] | None = None, is_hit: bool = False,
              has_dead: bool = False, has_release: bool = False) -> list[GNote]:
    """What the guitar plays in one bar. ``segments``: ``(start beat, end beat, chord symbol, sounding notes)`` per
    chord of the bar (a ``None`` chord rests). Pure and deterministic."""
    from backing_section_accompaniment import guitar_texture_params

    segs = [(float(a), float(b), c, tuple(int(m) for m in n)) for a, b, c, n in segments if c and n and b > a]
    if not segs:
        return []
    top = TOP_NOTE.get(instrument, 71)
    swing = min(0.72, max(0.5, float(swing)))
    if is_hit:
        # A stop-time hit: one chord on the downbeat, held a beat.
        s0, _s1, chord, notes = segs[0]
        v = voicing(str(chord), notes, "shell" if instrument == "archtop_guitar" else "open", top)
        out: list[GNote] = []
        offs = _spread(len(v.notes), 12.0, seed, ("hit", bar_index))
        for k, (midi, string, off) in enumerate(zip(v.notes, v.strings, offs)):
            out.append(GNote(off, 0.9 * pulse, midi, 0.85, "strum", 0, 0.0, False, 0.06, string))
        return out
    pattern = _texture_pattern(texture, instrument)
    if pattern == "rest":
        return []
    params = guitar_texture_params(str(texture), instrument)
    density = float(params.get("density", 0.7) or 0.7)
    kw = dict(instrument=instrument, pulse=float(pulse), bpb=int(beats_per_bar), swing=swing, seed=seed,
              bar_index=int(bar_index), role=str(role or ""), repeat_index=int(repeat_index), density=density, top=top)
    if pattern == "strum":
        return _strum(segs, **kw, eighths=str(texture) == "chug")  # chug: driving straight 8ths
    if pattern == "fingerpick":
        return _fingerpick(segs, **kw)
    if pattern == "arpeggio":
        return _arpeggio(segs, **kw)
    return _comp(segs, **kw, next_chord=next_chord, has_dead=has_dead, has_release=has_release)


# --- Playing -----------------------------------------------------------------------------------------------------


def slot_eq(instrument: str) -> tuple:
    """The guitar's place in the band (backing_eq stages): out of the bass's range, less body boom."""
    if instrument == "archtop_guitar":
        return (("highpass", 90.0, 0.707), ("peak", 300.0, 1.0, -2.0), ("peak", 2500.0, 1.0, 1.0))
    return (("highpass", 85.0, 0.707), ("peak", 220.0, 1.0, -2.5), ("peak", 900.0, 1.2, -1.0),
            ("high_shelf", 7000.0, 1.0))


@dataclass
class AcousticPart:
    instrument: str
    length: int
    sr: int
    seed: str
    bus: np.ndarray | None = None
    spans: list = field(default_factory=list)
    _takes: dict = field(default_factory=dict)
    _noise_n: int = 0

    def _noise(self, takes, t: float, gain: float) -> None:
        if not takes or gain <= 0.0:
            return
        take = takes[self._noise_n % len(takes)]
        self._noise_n += 1
        x = _instrument(self.instrument)._audio(take["file"])
        start = int(max(0.0, t) * self.sr)
        n = min(len(x), len(self.bus) - start)
        if n > 0:
            self.bus[start : start + n] += x[:n].astype(np.float32) / 32768.0 * float(take["gain"]) * gain

    def play(self, events: Sequence[GNote], bar_start: float, bar_seconds: float, level: float = 1.0) -> None:
        if self.bus is None:
            self.bus = _ts.zeros(self.length, np.float32)
        self.spans.append((int(bar_start * self.sr), int((bar_start + bar_seconds) * self.sr)))
        if not events:
            return
        inst = _instrument(self.instrument)
        low, high = pack_range(self.instrument)
        release_noises = inst.manifest.get("release", [])
        for k, e in enumerate(events):
            t = bar_start + e.t
            if e.role == "dead":
                self._noise(inst.dead, t, level * e.velocity)
                continue
            if e.role == "release":
                self._noise(release_noises, t, level * e.velocity)
                continue
            midi = fit_range(e.midi, low, high)
            r = _roll(self.seed, "n", f"{t:.4f}", midi, k)
            inst.add_note(
                self.bus, self.sr, t, max(0.03, e.held), midi, level * (0.45 + 0.55 * e.velocity), e.velocity,
                f"{self.seed}:{t:.4f}:{midi}", self._takes, release_sec=e.release,
                # Where the pick or finger meets the string: the attack softens by a moment, the pitch leans a little.
                offset_sec=0.0015 * r * (1.5 if e.up else 1.0), detune_cents=(r - 0.5) * 4.0,
            )

    def finish(self) -> np.ndarray:
        """The guitar's audio (the archtop's pickup through a clean amp, span by span)."""
        if self.bus is None:
            return _ts.zeros(self.length, np.float32)
        if self.instrument != "archtop_guitar":
            return self.bus
        from backing_guitar_amp import amplify_into

        tail = int(_TAIL_SEC * self.sr)
        merged: list[list[int]] = []
        for a, b in sorted(self.spans):
            if merged and a <= merged[-1][1] + tail:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        # Memory (2026-12-14): the amp writes each span back into the bus itself (it reads every sample before it
        # writes there) and the bus becomes the output: the same values as a new zeroed array with each span's
        # amplified audio added, without that second take-length array or the amp's span-length scratch arrays.
        out = self.bus
        self.bus = None
        kept = 0  # out[kept:] not yet decided: zeroed unless a span below writes it
        for a, b in merged:
            a, b = max(0, a), min(self.length, b + tail)
            if b <= a:
                continue
            if a > kept:
                out[kept:a] = 0.0
            if _ts.any_in(out, a, b):
                amplify_into(out, a, _ts.view(out, a, b), _ARCHTOP_TONE, self.sr, replace=True)
            else:
                out[a:b] = 0.0  # a silent span: the old output was 0.0 there too
            kept = max(kept, b)
        out[kept:] = 0.0
        return out


def start_part(instrument: str, length: int, sr: int, seed: str) -> AcousticPart | None:
    """A guitarist for the take, or None when this instrument's pack is not here."""
    if not plays(instrument):
        return None
    return AcousticPart(str(instrument), int(length), int(sr), str(seed))


def add_bar(part: AcousticPart, *, texture: str, role: str, repeat_index: int, segments: Sequence[Segment],
            next_chord: tuple[str, tuple[int, ...]] | None, bar_start: float, pulse: float, beats_per_bar: int,
            bar_index: int, intensity: float = 1.0, is_hit: bool = False, swing: float = 0.5,
            section_level: float = 1.0) -> None:
    inst = _instrument(part.instrument)
    events = bar_notes(part.instrument, texture, segments, pulse=pulse, beats_per_bar=beats_per_bar, seed=part.seed,
                       bar_index=bar_index, role=role, repeat_index=repeat_index, swing=swing, next_chord=next_chord,
                       is_hit=is_hit, has_dead=bool(inst.dead), has_release=bool(inst.manifest.get("release")))
    level = float(np.clip(intensity, 0.5, 1.2)) * float(section_level)
    part.play(events, bar_start, pulse * beats_per_bar, level)


__all__ = (
    "AcousticPart", "BALANCE", "GNote", "PACKS", "SWITCH", "VERSION", "Voicing", "add_bar", "available_instruments",
    "bar_notes", "enabled", "fit_range", "pack_present", "pack_range", "plays", "renderer_tag", "slot_eq", "start_part",
    "voicing",
)
