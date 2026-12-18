"""Where a player sits in the time, measured the way a musician hears it (Package 4 calibration, 2026-12-17).

The first version compared every note with a fixed eighth-note grid, so a swung ride cymbal or a busier
pattern read as "uneven". This one works in three steps:

1. the player's LOCAL TEMPO, two to four bars at a time, against the recording's tempo - this is what
   rushing and dragging are;
2. HOW the player divides the beat (straight, swung, triplets, sixteenths), learned from the take itself, so
   swing, syncopation, rests and fills are never compared with a rigid grid;
3. how tightly the notes played on the beat agree with that player's own beat.

Validated on real performances and on the same performances with deliberate errors added
(docs/ENSEMBLE_COACHING_CALIBRATION.md). numpy only, deterministic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

_BINS = 48                                   # phase bins per beat
_RATES = np.arange(-36, 37) * 0.005          # local tempo against the recording's: -18 % ... +18 %
_NEAR_BEAT = 0.17                            # notes within this much of a beat count as "on the beat"


@dataclass(frozen=True)
class TimeFeel:
    ok: bool
    notes: int = 0
    beats: float = 0.0
    tempo_pct: float = 0.0          # typical local tempo against the recording's (+ faster)
    start_pct: float = 0.0          # ... in the first third
    end_pct: float = 0.0            # ... in the last third
    tempo_range_pct: float = 0.0    # how much the local tempo moves around through the take
    drift_beats: float = 0.0        # beats gained (+) or lost (-) over the take
    offset_ms: float | None = None  # early (-) / late (+) against the recording's beat; None when it drifts
    beat_spread_ms: float = 0.0     # how tightly the on-beat notes agree
    on_beat_share: float = 0.0
    clarity: float = 0.0            # how clearly the notes follow ANY steady division of a beat (0 ... 1)
    confident: bool = False         # the beat is clear enough in THIS take to say anything about its time
    swing: float | None = None      # where the off-beat falls: 0.50 straight, about 0.67 triplet swing
    tempo_track: tuple[tuple[float, float], ...] = ()   # (seconds, % against the recording's tempo)
    other_tempo: bool = False       # clearly played to some other tempo: nothing may be compared with this one
    peak_off: float = 0.0           # how far the take's strongest pulse sits from a whole multiple of the project's beat


def _template() -> np.ndarray:
    phase = np.arange(_BINS) / _BINS
    out = np.full(_BINS, 0.08)
    for centre, weight, width in ((0.0, 1.0, .04), (.5, .5, .04), (.58, .3, .04), (.667, .45, .045),
                                  (.333, .15, .04), (.25, .2, .035), (.75, .25, .035)):
        d = np.abs((phase - centre + .5) % 1.0 - .5)
        out += weight * np.exp(-.5 * (d / width) ** 2)
    return out / out.mean()


_T0 = _template()
_KERNEL = np.exp(-.5 * (np.arange(-4, 5) / 1.2) ** 2)
_KERNEL /= _KERNEL.sum()


def _smooth(hist: np.ndarray) -> np.ndarray:
    return sum(w * np.roll(hist, int(i), axis=-1) for i, w in zip(range(-4, 5), _KERNEL))


def _hists(pos: np.ndarray, centre: float, rates: np.ndarray) -> np.ndarray:
    """Phase histogram of one window at each candidate tempo (folded about the window's centre)."""
    phase = (np.outer(1.0 + rates, pos - centre) + centre) % 1.0
    idx = np.floor(phase * _BINS).astype(int) % _BINS
    flat = (idx + np.arange(rates.size)[:, None] * _BINS).ravel()
    return np.bincount(flat, minlength=rates.size * _BINS).reshape(rates.size, _BINS).astype(float)


def _correlate(hist: np.ndarray, log_template: np.ndarray) -> np.ndarray:
    return np.real(np.fft.ifft(np.fft.fft(hist, axis=-1) * np.conj(np.fft.fft(log_template)), axis=-1))


def _local_tempo(pos: np.ndarray, centres: np.ndarray, width: float, log_t: np.ndarray) -> np.ndarray:
    """The smoothest believable local-tempo curve (index into _RATES per window)."""
    score = np.zeros((centres.size, _RATES.size))
    for w, c in enumerate(centres):
        members = pos[(pos >= c - width / 2) & (pos < c + width / 2)]
        if members.size >= 8:
            score[w] = _correlate(_hists(members, c, _RATES), log_t).max(axis=1)
    score -= 20.0 * np.abs(_RATES)[None, :] * 10.0 / max(1.0, centres.size ** .5)   # no reason yet to be off tempo
    step = np.subtract.outer(np.arange(_RATES.size), np.arange(_RATES.size))
    cost = 2.5 * np.abs(step).astype(float)
    best = score[0]
    back = np.zeros((centres.size, _RATES.size), dtype=int)
    for w in range(1, centres.size):
        cand = best[None, :] - cost
        back[w] = np.argmax(cand, axis=1)
        best = cand[np.arange(_RATES.size), back[w]] + score[w]
    path = np.zeros(centres.size, dtype=int)
    path[-1] = int(np.argmax(best))
    for w in range(centres.size - 1, 0, -1):
        path[w - 1] = back[w][path[w]]
    return path


_TICKS = np.arange(.40, 4.61, .02)           # an even pulse, in pulses per beat of the recording's tempo
_OWN_TICKS = np.any(np.abs(_TICKS[:, None] / np.array([1.0, 2.0, 3.0, 4.0]) - 1.0) <= .06, axis=1)
_OWN_BEATS = np.any(np.abs(_TICKS[:, None] / np.array([1.0, 2.0]) - 1.0) <= .06, axis=1)


def _pulse_scan(pos: np.ndarray, centres: np.ndarray, width: float) -> np.ndarray | None:
    """How evenly the notes follow a pulse at every tempo in ``_TICKS`` (0 by chance, 1 when every note is on it)."""
    total = np.zeros(_TICKS.size)
    used = 0
    for c in centres:
        x = pos[(pos >= c - width / 2) & (pos < c + width / 2)]
        if x.size < 8:
            continue
        together = np.abs(np.exp(2j * np.pi * np.outer(_TICKS, x - c)).sum(axis=1)) ** 2
        total += (together / x.size - 1.0) / (x.size - 1.0)          # 0 by chance, 1 when every note is on the pulse
        used += 1
    return total / used if used else None


def _follows_other_tempo(pos: np.ndarray, centres: np.ndarray, width: float, total: np.ndarray | None = None) -> bool:
    """True when the notes clearly follow an even pulse that this tempo cannot produce.

    A file recorded at 130 BPM in a project set to 160 is not "slightly ahead": it has nothing to do with the
    project's beat. Beats, eighths, triplets and sixteenths at (or near) the project's tempo all count as its own.
    """
    if total is None:
        total = _pulse_scan(pos, centres, width)
    if total is None:
        return False
    # Chosen on 372 real drummers and 431 jazz solos: 1 of those 803 performances in tempo is mistaken
    # (docs/ENSEMBLE_COACHING_CALIBRATION.md, "A recording at another tempo").
    other = float(total[~_OWN_TICKS].max())
    if other >= .13 and other >= 2.0 * max(float(total[_OWN_TICKS].max()), 0.0):
        return True
    # Its sixteenths can look like this tempo's triplets; then no beat or eighth of this tempo is heard at all.
    # ... and only when this tempo's own pulse is not the stronger one: a drummer who slows down or rushes through
    # a swung pattern also smears the beat (a 7 % change over the second half of 46 s was mistaken for another tempo).
    return (other >= .25 and other >= 3.0 * max(float(total[_OWN_BEATS].max()), 0.0)
            and other >= max(float(total[_OWN_TICKS].max()), 0.0))


_WHOLE = np.array([1.0, 2.0, 3.0, 4.0])
#: A player who really is in the project's tempo keeps the strongest pulse within this share of one of its beats
#: (every one of 124 real drummers did; 83 % of 108 jazz soloists). Further off, a steady tempo that is a little
#: fast or slow cannot be told from a recording made at a slightly different tempo.
SURE_PEAK = 0.02


def _peak_offset(total: np.ndarray | None) -> float:
    """How far (as a share) the strongest pulse sits from the nearest whole multiple of the project's beat."""
    if total is None:
        return 0.0
    peak = float(_TICKS[int(np.argmax(total))])
    return float(np.min(np.abs(peak / _WHOLE - 1.0)))


def _one_long_change(pos: np.ndarray) -> float | None:
    """A plain part that steadily speeds up or slows down a lot (%, + faster), too fast to follow bar by bar.

    Only when a single steady change explains nearly every note does it count, so a free or loose part never
    passes: about 8 of 10 notes must fall together on that bending beat (or half beat).
    """
    x = pos - pos[0]
    span = float(x[-1])
    if x.size < 24 or span < 16.0:
        return None
    best, found = 0.0, None
    for start in (-.04, -.02, 0.0, .02, .04):
        y = x * (1.0 + start)
        for total in np.arange(-70, 71) * .005:              # change of the beat's length over the take
            if abs(total) < .06:
                continue
            bend = total / span
            inside = 1.0 + 2.0 * bend * y
            if inside.min() <= 0.05:
                continue
            own = (np.sqrt(inside) - 1.0) / bend
            together = max(abs(np.mean(np.exp(2j * np.pi * own))), abs(np.mean(np.exp(4j * np.pi * own))))
            if together > best:
                best, found = float(together), float(100.0 * (1.0 / np.sqrt(inside[-1]) - 1.0))
    return round(found, 1) if found is not None and best >= .82 and abs(found) >= 6.0 else None


def time_feel(onsets: Any, bpm: float | None) -> TimeFeel:
    """Follow one player's time against the recording's tempo. ``onsets`` are seconds from bar 1."""
    on = np.unique(np.asarray(onsets, dtype=float))
    if not bpm or bpm <= 0 or on.size < 16:
        return TimeFeel(False, notes=int(on.size))
    beat = 60.0 / float(bpm)
    pos = on / beat
    span = float(pos[-1] - pos[0])
    if span < 16.0:
        return TimeFeel(False, notes=int(on.size), beats=round(span, 1))
    width = 12.0 if span < 40 else 16.0
    count = max(2, int((span - width) // 4) + 1) if span > width else 1
    centres = pos[0] + width / 2 + 4.0 * np.arange(count)
    scan = _pulse_scan(pos, centres, width)
    if _follows_other_tempo(pos, centres, width, scan):
        return TimeFeel(True, notes=int(on.size), beats=round(span, 1), other_tempo=True)
    peak_off = _peak_offset(scan)
    template = _T0
    rates = np.zeros(centres.size)
    warped = pos
    resid = pos % 1.0
    for _ in range(2):
        rates = _RATES[_local_tempo(pos, centres, width, np.log(template))]
        # The player's own beat count at every note: the local tempo, added up.
        knots = np.concatenate([[pos[0] - 1.0], centres, [pos[-1] + 1.0]])
        speed = 1.0 + np.concatenate([[rates[0]], rates, [rates[-1]]])
        own = np.concatenate([[0.0], np.cumsum(np.diff(knots) * (speed[1:] + speed[:-1]) / 2)]) + knots[0]
        warped = np.interp(pos, knots, own)
        # The remaining slow movement of the beat, window by window, near where it was before.
        shifts = []
        last = None
        for c in centres:
            m = warped[(pos >= c - width / 2) & (pos < c + width / 2)]
            if m.size < 8:
                shifts.append(last if last is not None else 0.0)
                continue
            s = _correlate(_hists(m, 0.0, np.zeros(1)), np.log(template))[0]
            away = np.abs((np.arange(_BINS) / _BINS - (last or 0.0) + .5) % 1.0 - .5)
            k = int(np.argmax(s - 30.0 * away))
            near = (k / _BINS - (last or 0.0) + .5) % 1.0 - .5
            last = (last or 0.0) + near
            shifts.append(last)
        resid = (warped - np.interp(pos, centres, shifts)) % 1.0
        hist = np.bincount(np.floor(resid * _BINS).astype(int) % _BINS, minlength=_BINS).astype(float)
        learned = _smooth(hist)
        template = .7 * learned / max(float(learned.mean()), 1e-9) + .3 * _T0
    # Very plain parts (one note per beat) can be read as all on or all off the beat. Their time is just as
    # clear: judge them about the place they actually play, and say nothing about early or late.
    on_the_beat = True
    if float(np.mean(np.abs((resid + .5) % 1.0 - .5) <= _NEAR_BEAT)) < .2:
        peak = int(np.argmax(_smooth(np.bincount(np.floor(resid * _BINS).astype(int) % _BINS, minlength=_BINS).astype(float))))
        resid = (resid - (peak + .5) / _BINS) % 1.0
        on_the_beat = False
    signed = (resid + .5) % 1.0 - .5
    near = np.abs(signed) <= _NEAR_BEAT
    bias = float(np.median(signed[near])) if near.any() else 0.0
    # Agreement on the beat, judged a few bars at a time so a relaxed phrase is not "loose".
    off = []
    for c in centres[::2] if centres.size > 3 else centres:
        m = signed[near & (pos >= c - width / 2) & (pos < c + width / 2)]
        if m.size >= 4:
            off.append(np.abs(m - np.median(m)))
    spread = 1.4826 * float(np.median(np.concatenate(off))) if off else 0.0
    smoothed = _smooth(np.bincount(np.floor(resid * _BINS).astype(int) % _BINS, minlength=_BINS).astype(float))
    p = smoothed / max(float(smoothed.sum()), 1e-9)
    clarity = 1.0 + float(np.sum(p * np.log(p + 1e-12))) / float(np.log(_BINS))
    mid = resid[(resid > .4) & (resid < .8)]
    swing = float(np.median(mid)) if mid.size >= max(8, .12 * on.size) else None
    # Chance alone makes a few notes look organised: what counts is the clarity beyond that.
    beyond_chance = clarity - (_BINS - 1) / (2.0 * on.size * float(np.log(_BINS)))
    third = max(1, centres.size // 3)
    drift = float((warped[-1] - pos[-1]) - (warped[0] - pos[0]))
    confident = bool(beyond_chance > .012 and near.mean() >= .2)
    if not confident:
        change = _one_long_change(pos)
        if change is not None:
            return TimeFeel(True, notes=int(on.size), beats=round(span, 1), tempo_pct=round(change / 2, 1), end_pct=change,
                            tempo_range_pct=abs(change), confident=True,
                            tempo_track=((round(float(pos[0]) * beat, 1), 0.0), (round(float(pos[-1]) * beat, 1), change)))
    offset = None
    if on_the_beat and abs(drift) < .25 and float(np.max(np.abs(rates))) < .015:
        offset = round(float(np.median(shifts) + bias) * beat * 1000.0, 1)
    return TimeFeel(
        ok=True, notes=int(on.size), beats=round(span, 1), tempo_pct=round(float(np.median(rates)) * 100, 1),
        start_pct=round(float(np.median(rates[:third])) * 100, 1), end_pct=round(float(np.median(rates[-third:])) * 100, 1),
        tempo_range_pct=round(float(np.percentile(rates, 90) - np.percentile(rates, 10)) * 100, 1),
        drift_beats=round(drift, 2), offset_ms=offset, beat_spread_ms=round(spread * beat * 1000.0, 1),
        on_beat_share=round(float(near.mean()), 2), clarity=round(clarity, 3), swing=round(swing, 2) if swing else None,
        confident=confident, peak_off=round(peak_off, 3),
        tempo_track=tuple((round(float(c) * beat, 1), round(float(r) * 100, 1)) for c, r in zip(centres, rates)),
    )


def settle_shared_tempo(signals: Any, bpm: float | None) -> list[str]:
    """Names of the recordings that clearly follow another tempo than the project's.

    Recordings of one session share their tempo. When one clearly follows another tempo and none is clearly steady
    in the project's, the others are not compared with it either.
    """
    for s in signals:
        s.setdefault("feel", time_feel(s["song_onsets"], bpm))
    if not any(s["feel"].other_tempo for s in signals):
        return []
    if not any(time_verdict(s["feel"], lead=s.get("kind") == "lead") == "steady" for s in signals):
        for s in signals:
            if not s["feel"].other_tempo:
                s["feel"] = TimeFeel(s["feel"].ok, notes=s["feel"].notes, beats=s["feel"].beats, other_tempo=True)
    return [str(s.get("name") or "") for s in signals if s["feel"].other_tempo]


#: Outside what real players do (99 of 100 stay inside): drums and rhythm parts / lead lines.
_LIMITS = {"rhythm": {"change": 2.0, "tempo": 1.5, "range": 3.0, "spread": 42.0},
           "lead": {"change": 3.5, "tempo": 2.0, "range": 5.5, "spread": 36.0}}


def time_verdict(feel: TimeFeel, *, lead: bool = False) -> str:
    """One word for the player's time: ``steady``, ``speeds_up``, ``slows_down``, ``fast``, ``slow``,
    ``moves``, ``loose``, ``tempo_unsure`` or ``unclear`` (nothing may be said about it).

    ``tempo_unsure``: the take sits a little above or below the project's tempo all the way through, but its pulse is
    not close enough to the project's beat to tell "played at a slightly different tempo" from "rushed or dragged".
    Said honestly instead of as a timing fault (real performances: docs/ENSEMBLE_COACHING_CALIBRATION.md)."""
    if not feel.ok or not feel.confident:
        return "unclear"
    lim = _LIMITS["lead" if lead else "rhythm"]
    change = feel.end_pct - feel.start_pct
    if abs(change) >= lim["change"] and feel.tempo_range_pct >= 0.8 * lim["change"]:
        return "speeds_up" if change > 0 else "slows_down"
    if abs(feel.tempo_pct) >= lim["tempo"] and feel.start_pct * feel.tempo_pct > 0 and feel.end_pct * feel.tempo_pct > 0:
        return "tempo_unsure" if feel.peak_off > SURE_PEAK else ("fast" if feel.tempo_pct > 0 else "slow")
    off = feel.peak_off > 3 * SURE_PEAK                      # a pulse this far from the beat: the beat cannot be judged
    if feel.tempo_range_pct >= lim["range"]:
        return "unclear" if off else "moves"
    if feel.beat_spread_ms >= lim["spread"]:
        return "unclear" if off else "loose"
    return "steady"


def moment_of_change(feel: TimeFeel, *, lead: bool = False) -> float | None:
    """Seconds from bar 1 where the tempo first leaves the place it started from."""
    if not feel.tempo_track:
        return None
    limit = _LIMITS["lead" if lead else "rhythm"]["change"] / 2.0
    first = feel.tempo_track[0][1]
    return next((t for t, v in feel.tempo_track if abs(v - first) >= limit), None)


def unsure_tempo_names(signals: Any, bpm: float | None) -> list[str]:
    """Names of the recordings whose tempo cannot be told from the project's (see ``time_verdict``)."""
    for s in signals:
        s.setdefault("feel", time_feel(s["song_onsets"], bpm))
    return [str(s.get("name") or "") for s in signals
            if not s["feel"].other_tempo and time_verdict(s["feel"], lead=s.get("kind") == "lead") == "tempo_unsure"]


__all__ = ["SURE_PEAK", "TimeFeel", "moment_of_change", "settle_shared_tempo", "time_feel", "time_verdict", "unsure_tempo_names"]
