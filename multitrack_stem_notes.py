"""The notes a single-line instrument played, from one pass of the pitch tracker (Package 4, 2026-12-17).

The same pYIN track gives the tuning figures Upload Analysis already uses and a list of notes: when each
started, how long it lasted, its pitch, how far it sat from that pitch and how loud it was. Notes the tracker
is not sure of, notes outside the instrument's range and faint sound from other players are left out, so a
missing note is possible and an invented one is rare.
"""

from __future__ import annotations

from typing import Any

import numpy as np

_SR = 22050
_HOP = 512


def lead_notes(
    y: np.ndarray, sr: int, instrument: str, env: np.ndarray, attacks: np.ndarray,
) -> tuple[list[dict[str, float]], dict[str, Any]]:
    """(notes in take time, tuning figures). ``env`` is the 5 ms loudness envelope of the same take."""
    import librosa

    from fast_pitch_track import pyin
    from instrument_pitch_range import sounding_pitch_range
    from recording_analysis import _intonation_stats_from_f0

    lo, hi, specific = sounding_pitch_range(instrument)
    x = np.asarray(y, dtype=float)
    if int(sr) != _SR:
        x = librosa.resample(x, orig_sr=int(sr), target_sr=_SR)
    f0, _flag, prob = pyin(x, fmin=float(librosa.midi_to_hz(lo - 1)), fmax=float(librosa.midi_to_hz(hi)), sr=_SR,
                           frame_length=2048, hop_length=_HOP)
    rms = librosa.feature.rms(y=x, frame_length=2048, hop_length=_HOP)[0]
    tuning = _intonation_stats_from_f0(f0, voiced_prob=prob, rms=rms, midi_range=(lo, hi), instrument_specific=specific)
    return _notes(np.asarray(f0, float), np.asarray(prob, float), np.asarray(rms, float), env, attacks, lo, hi), tuning


def _notes(f0: np.ndarray, prob: np.ndarray, rms: np.ndarray, env: np.ndarray, attacks: np.ndarray,
           lo: int, hi: int) -> list[dict[str, float]]:
    n = min(f0.size, rms.size, prob.size)
    step = _HOP / float(_SR)
    ok = np.isfinite(f0[:n]) & (f0[:n] > 0)
    midi = np.full(n, np.nan)
    midi[ok] = 69.0 + 12.0 * np.log2(f0[:n][ok] / 440.0)
    attack_frames = set(np.round(np.asarray(attacks, float) / step).astype(int).tolist())
    runs: list[tuple[int, int]] = []
    start = None
    for i in range(n):
        if not ok[i]:
            if start is not None:
                runs.append((start, i))
            start = None
            continue
        if start is None:
            start = i
            continue
        seg = midi[start:i]
        centre = float(np.median(seg[-8:]))
        # A new note: the pitch moves away and stays away (vibrato and scoops come back), or a fresh attack.
        ahead = midi[i:i + 3]
        moved = abs(midi[i] - centre) > 0.6 and ahead.size == 3 and np.all(np.isfinite(ahead)) \
            and np.all(np.abs(ahead - centre) > 0.5)
        again = i in attack_frames and i - start >= 3
        if moved or again:
            runs.append((start, i))
            start = i
    if start is not None:
        runs.append((start, n))
    rows: list[dict[str, float]] = []
    for a, b in runs:
        if b - a < 3 or float(np.mean(prob[a:b])) < 0.2:
            continue
        body = midi[a + 1:b - 1] if b - a >= 5 else midi[a:b]
        pitch = float(np.median(body))
        if not (lo - 0.5 <= pitch <= hi + 0.5):
            continue
        rows.append({"t": a * step, "dur": (b - a) * step, "midi": float(round(pitch)),
                     "cents": round((pitch - round(pitch)) * 100.0, 1), "level": float(np.mean(rms[a:b])),
                     "wobble": float(np.std((midi[a:b] - pitch) * 100.0))})
    if not rows:
        return []
    typical = float(np.median([r["level"] for r in rows]))
    rows = [r for r in rows if r["level"] >= 0.2 * typical]
    # The attack is known to 5 ms from the loudness envelope; the pitch frame only to about 25 ms.
    att = np.asarray(attacks, float)
    for r in rows:
        if att.size:
            near = float(att[int(np.argmin(np.abs(att - r["t"])))])
            if abs(near - r["t"]) <= 0.06:
                r["dur"] += r["t"] - near
                r["t"] = near
        r["level_db"] = round(20.0 * float(np.log10(max(r.pop("level"), 1e-9))), 1)
        r["t"], r["dur"], r["wobble"] = round(r["t"], 3), round(r["dur"], 3), round(r["wobble"], 1)
    rows.sort(key=lambda r: r["t"])
    return rows


__all__ = ["lead_notes"]
