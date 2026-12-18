"""Which of the performance scores a recording can honestly support (owner 2026-12-17).

A 4-second take of singing and tapping was given Musicality 94, Timing 80, Groove 78 and Technique 75. A score is
shown only where the recording holds enough of the right kind of evidence; otherwise the report says what is
missing. Different categories need different evidence:

* timing / groove: enough time and attacks to follow a beat, and a detected tempo that agrees with the project's
  (or its half / double / triple feel) - a tempo that does not agree cannot be told from poor timing;
* musicality (dynamics and shape): several seconds of real playing, not a few sounds;
* tone / energy: a few seconds of sound;
* pitch: the existing pitch-evidence check, and never for an unpitched drum kit;
* technique: a blend of the others, so it needs both timing and pitch (or, for drums, timing) to be supported.

Pure, deterministic, numpy only.
"""

from __future__ import annotations

from typing import Any

import numpy as np

MIN_SECONDS_TIMING = 12.0
MIN_ACTIVE_SECONDS = 8.0
MIN_ATTACKS_TIMING = 16
MIN_BEATS_TIMING = 8
MIN_SECONDS_ANY = 8.0
#: The detected tempo may be the project's tempo or a whole/triple feel of it; anything else is a mismatch.
_TEMPO_FAMILY = (0.5, 2.0 / 3.0, 1.0, 1.5, 2.0)
_TEMPO_TOLERANCE = 0.10


def is_unpitched(instrument: str) -> bool:
    low = str(instrument or "").lower()
    return any(w in low for w in ("drum", "percussion", "cajon", "conga", "bongo"))


def _active_seconds(features: Any) -> float:
    rms = np.asarray(getattr(features, "rms", []), dtype=float)
    duration = float(getattr(features, "duration", 0.0) or 0.0)
    if rms.size == 0 or duration <= 0:
        return 0.0
    loud = float(np.max(rms))
    if loud <= 1e-9:
        return 0.0
    return duration * float(np.mean(rms > 0.1 * loud))


def tempo_agrees(detected: float | None, reference: float | None) -> bool | None:
    """True / False when both tempos are known, None when there is nothing to compare."""
    try:
        d, r = float(detected), float(reference)
    except (TypeError, ValueError):
        return None
    if d <= 0 or r <= 0:
        return None
    return any(abs(d / r / f - 1.0) <= _TEMPO_TOLERANCE for f in _TEMPO_FAMILY)


def score_evidence(features: Any, ctx: dict[str, Any] | None, instrument: str = "") -> dict[str, str]:
    """``{score name: why it is not given}`` for every score this recording cannot support."""
    ctx = ctx or {}
    duration = float(getattr(features, "duration", 0.0) or 0.0)
    active = _active_seconds(features)
    attacks = int(np.size(getattr(features, "onset_times", [])))
    beats = int(np.size(getattr(features, "beat_times", [])))
    out: dict[str, str] = {}

    short = (f"the recording is only {duration:.1f} seconds long and a score needs at least {int(MIN_SECONDS_ANY)} seconds of playing"
             if duration < MIN_SECONDS_ANY else f"only about {active:.0f} seconds of it contains playing")
    if duration < MIN_SECONDS_ANY or active < MIN_SECONDS_ANY * 0.75:  # under ~8 s nothing is a pattern yet
        for k in ("timing", "pitch", "technique", "groove", "musicality", "confidence", "tone"):
            out[k] = f"Not enough to score: {short}."
        return out

    # The tempo the musician was asked to play at comes first (a Mission's practice tempo), then the practice tempo,
    # and only then the song's own reference.
    reference = next((ctx.get(k) for k in ("mission_tempo_bpm", "practice_bpm", "reference_bpm") if ctx.get(k) not in (None, "", 0)), None)
    agrees = tempo_agrees(getattr(features, "tempo", None), reference)
    beat_reason = ""
    if duration < MIN_SECONDS_TIMING or attacks < MIN_ATTACKS_TIMING or beats < MIN_BEATS_TIMING:
        beat_reason = (f"Not enough to score: timing needs at least {int(MIN_SECONDS_TIMING)} seconds with {MIN_ATTACKS_TIMING}+ clear attacks "
                       f"and {MIN_BEATS_TIMING}+ steady beats (this recording has {duration:.0f} seconds, {attacks} attacks, {beats} steady beats).")
    elif agrees is False:
        beat_reason = (f"Not scored: the beat heard in this recording (about {float(features.tempo):.0f} BPM) does not match the "
                       f"project's tempo ({float(reference):.0f} BPM), so poor timing cannot be told from a different tempo.")
    if beat_reason:
        out["timing"] = out["groove"] = beat_reason
    if duration < MIN_SECONDS_TIMING or active < MIN_ACTIVE_SECONDS or attacks < MIN_ATTACKS_TIMING // 2:
        out["musicality"] = (f"Not enough to score: shape and dynamics need several seconds of real playing "
                             f"(this recording has about {active:.0f} seconds of it).")
    if is_unpitched(instrument):
        out["pitch"] = "Not scored: a drum kit has no pitch."
    elif str(getattr(features, "pitch_evidence", "high")) not in ("high", "limited"):
        out["pitch"] = "Not enough to score: too few clear, steady notes to measure pitch."
    if "timing" in out and "pitch" in out:
        out["technique"] = "Not scored: technique blends timing and pitch, and neither could be measured."
    return {k: v for k, v in out.items() if v}


def unscored_note(withheld: dict[str, str]) -> str:
    """One plain sentence naming what could not be scored (the first reason stands for the rest)."""
    if not withheld:
        return ""
    names = {"timing": "timing", "pitch": "pitch", "technique": "technique", "groove": "groove", "musicality": "musicality",
             "confidence": "energy", "tone": "tone"}
    first = next(iter(withheld.values()))
    what = ", ".join(names.get(k, k) for k in withheld)
    return f"Not scored: {what}. {first.replace('Not enough to score: ', '').replace('Not scored: ', '').capitalize()}"


__all__ = ["score_evidence", "tempo_agrees", "unscored_note", "is_unpitched"]
