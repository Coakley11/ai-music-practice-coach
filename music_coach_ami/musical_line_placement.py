"""Place a melodic line in a written window without changing its shape (AMI M3, owner 2026-12-13).

A line is transposed as a whole: every note moves by the same interval, so every melodic interval the composer chose is kept.
Only when the whole line is wider than the window is it split, and then only at musical seams (rests, phrase starts, and as a last
resort its widest leap), and each piece is moved by whole octaves so the join is as small as possible.
"""

from __future__ import annotations

from typing import Any, Sequence


def _midi(spelled: str, octave: int) -> int:
    from music_theory import midi_from_spelled_note

    return int(midi_from_spelled_note(spelled, octave=octave))


def octave_for_midi(spelled: str, midi: int) -> int:
    """The octave number that makes ``spelled`` sound at ``midi`` (B#/Cb cross octave numbers, so this is computed, not divided)."""
    best = None
    for octv in range(-1, 10):
        m = _midi(spelled, octv)
        if m == int(midi):
            return octv
        if best is None or abs(m - int(midi)) < abs(best[1] - int(midi)):
            best = (octv, m)
    return best[0] if best else 4


def _sounding(ev: Any) -> bool:
    spelled = str(getattr(ev, "spelled", "") or "").strip()
    return bool(spelled) and not str(getattr(ev, "duration", "") or "").lower().startswith("rest")


def _segments(events: Sequence[Any], phrase_bars: int) -> list[list[int]]:
    """Indices of sounding notes, split at rests and at phrase starts (every ``phrase_bars`` bars)."""
    segs: list[list[int]] = []
    cur: list[int] = []
    last_bar = None
    for i, ev in enumerate(events):
        if not _sounding(ev):
            if cur:
                segs.append(cur)
                cur = []
            continue
        bar = int(getattr(ev, "bar_index", 0) or 0)
        if cur and last_bar is not None and bar != last_bar and phrase_bars > 0 and bar % phrase_bars == 0:
            segs.append(cur)
            cur = []
        cur.append(i)
        last_bar = bar
    if cur:
        segs.append(cur)
    return segs


def _fit(vals: list[int], low: int, high: int, *, anchor: int | None, center: int) -> tuple[int, int]:
    """(octave shift, notes left outside) for a piece: inside the window first, then the smallest join, then nearest the centre."""
    best = None
    for k in range(-5, 6):
        sh = 12 * k
        moved = [v + sh for v in vals]
        outside = sum(1 for m in moved if m < low or m > high)
        join = abs(moved[0] - anchor) if anchor is not None else 0
        mid = abs((min(moved) + max(moved)) / 2 - center)
        score = (outside, join, mid)
        if best is None or score < best[0]:
            best = (score, sh)
    assert best is not None
    return best[1], best[0][0]


def _place_pieces(idx: list[int], base: dict[int, int], low: int, high: int, center: int, anchor: int | None,
                  out: dict[int, int]) -> int | None:
    """Place one piece whole if some octave puts all of it inside; otherwise split it at its widest leap and place each part."""
    vals = [base[i] for i in idx]
    sh, outside = _fit(vals, low, high, anchor=anchor, center=center)
    if outside == 0 or len(idx) == 1:
        for i in idx:
            out[i] = base[i] + sh
        return out[idx[-1]]
    gaps = [abs(vals[j + 1] - vals[j]) for j in range(len(vals) - 1)]
    cut = max(range(len(gaps)), key=lambda j: (gaps[j], -abs(j - len(gaps) / 2))) + 1
    anchor = _place_pieces(idx[:cut], base, low, high, center, anchor, out)
    return _place_pieces(idx[cut:], base, low, high, center, anchor, out)


def place_line_by_intervals(events: Sequence[Any], *, steps: int, low: int, high: int, phrase_bars: int = 4) -> dict[int, int]:
    """Map event index -> written MIDI for every sounding note: concert MIDI + ``steps`` (mod 12) + whole octaves.

    Returns {} when the events carry no usable pitch (callers then keep their old placement)."""
    concert: dict[int, int] = {}
    for i, ev in enumerate(events):
        if not _sounding(ev):
            continue
        try:
            concert[i] = _midi(str(ev.spelled), int(getattr(ev, "octave", 4) or 4))
        except Exception:
            return {}
    if not concert:
        return {}
    low, high = int(low), int(high)
    center = (low + high) // 2
    base = {i: m + int(steps) % 12 for i, m in concert.items()}
    order = sorted(base)
    sh, outside = _fit([base[i] for i in order], low, high, anchor=None, center=center)
    if outside == 0:
        return {i: base[i] + sh for i in order}
    out: dict[int, int] = {}
    anchor = None
    for seg in _segments(events, phrase_bars):
        anchor = _place_pieces(seg, base, low, high, center, anchor, out)
    return out
