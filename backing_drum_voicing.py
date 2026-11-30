"""Backing Engine 2.0: the recorded drum kit takes its place in the band -- memory-light (2026-11-30).

User report on Music Dev 10efdc42 (Band Balance off): the drums overpower the band in many songs. Measured: in
integrated loudness the drums sit 5-16 LU under the band, but their cymbals and hi-hats carry 12-22 dB more energy
above 5 kHz than the whole rest of the band (piano and bass have almost none there), and in Jazz swing and Bossa nova
the ride/hat-led kit sits closer to the band than the style wants. MUSIC_BAND_BALANCE shapes this the way a mix
engineer would, but on full-length float64 copies of the drum bus (render peak 8.3 -> 10.3 take buffers) and it is
off on Dev for that reason.

The same intent, at a fraction of the memory:

1. Brightness, per hit: each recorded drum sample gets the style's gentle high shelf (above 5.5 kHz) once, when it is
   decoded, and is cached with it (backing_drum_samples). A shelf is linear, so shelving every hit is the same as
   shelving the drum bus -- with no full-length buffer at all.
2. Level, per take: the kit plays into its own float32 bus (half a take buffer). Its loudness and the harmony
   instruments' loudness (bass, piano, guitar, strings -- horns are levelled against the band afterwards) are measured
   in 8-second chunks (backing_loudness.integrated_lufs_of_sum: no full-length sum or K-weighted copy), and the bus is
   turned DOWN in place to the style's target, never up, at most MAX_CUT_DB. Groove intensity moves the target a little.
   The targets and shelves are Band Balance's (backing_band_balance), so the two agree on what "in balance" means.

On by default wherever the recorded kit plays (MUSIC_DRUM_KIT_V2); ``MUSIC_DRUM_VOICING=0`` turns it off (A/B, rollback).
Steps aside when MUSIC_BAND_BALANCE is on (that path keeps its own full shaping). Part of every take's identity.
"""

from __future__ import annotations

import os

import numpy as np

VERSION = 1
_OFF = {"0", "off", "false", "no"}


def enabled() -> bool:
    """On with the recorded kit, unless switched off or Band Balance is doing the job."""
    if str(os.environ.get("MUSIC_DRUM_VOICING") or "").strip().lower() in _OFF:
        return False
    try:
        import backing_band_balance as _bb
        import backing_drum_kit as _dk

        return _dk.drum_kit_enabled() and not _bb.enabled()
    except ImportError:
        return False


def renderer_tag() -> str:
    return f"+dv{VERSION}" if enabled() else ""


def shelf_db(style: str) -> float:
    import backing_band_balance as _bb

    return float(_bb.SHELF_DB.get(str(style), _bb.DEFAULT_SHELF_DB))


def voice_sample(x: np.ndarray, style: str, sr: int) -> np.ndarray:
    """One decoded hit with the style's high shelf (float32; the caller caches it)."""
    import backing_band_balance as _bb

    db = shelf_db(style)
    if abs(db) < 1e-3 or len(x) == 0:
        return x
    return np.asarray(_bb._high_shelf(np.asarray(x, dtype=np.float64), int(sr), _bb.SHELF_HZ, db), dtype=np.float32)


# 3. Cymbal level, per hit. The recorded hats were trimmed UP (x1.6-2.0, Rock x2.1 again) to match the old
#    white-noise hats' brightness, which put them 11-22 dB above the rest of the band above 5 kHz. With the voicing
#    on, the cymbals give some of that back: hats about -3 dB, ride / crash about -1.5 dB (Rock's hats a little more,
#    where their style trim doubled them again). Kick, snare and toms are untouched.
CYMBAL_TRIM = {"closed": 0.7, "half": 0.7, "three": 0.72, "open": 0.75, "pedal": 0.85, "ride": 0.84, "bell": 0.84,
               "crash": 0.84, "sizzle": 0.84}
CYMBAL_TRIM_BY_STYLE = {"Rock groove": {"closed": 0.6, "half": 0.6, "three": 0.62, "open": 0.65, "crash": 0.75, "ride": 0.75}}


def cymbal_trim(voice: str, style: str) -> float:
    """The voicing's level for one recorded hit's voice (1.0 for drums that are not cymbals)."""
    v = str(voice)
    return float(CYMBAL_TRIM_BY_STYLE.get(str(style), {}).get(v, CYMBAL_TRIM.get(v, 1.0)))


def target_lu(style: str, intensity: str = "Medium") -> float:
    import backing_band_balance as _bb

    return float(_bb.TARGET_LU.get(str(style), _bb.DEFAULT_TARGET_LU)
                 + _bb.INTENSITY_LU_BY_STYLE.get(str(style), _bb.INTENSITY_LU).get(str(intensity), 0.0))


def place_drums_in_place(drum_bus: np.ndarray, harmony_parts, sr: int, *, style: str, intensity: str = "Medium") -> dict:
    """Turn ``drum_bus`` down (in place) to the style's target against ``harmony_parts``; returns stats."""
    import backing_band_balance as _bb
    import backing_loudness as _bl

    stats = {"dv_drums_lu_before": None, "dv_drums_lu_after": None, "dv_drum_gain_db": 0.0, "dv_target_lu": None}
    if drum_bus is None or not np.any(drum_bus):
        return stats
    l_music = float(_bl.integrated_lufs_of_sum(list(harmony_parts or ()), sr))
    l_drums = float(_bl.integrated_lufs_of_sum([drum_bus], sr))
    if not (np.isfinite(l_music) and np.isfinite(l_drums)) or l_music <= -90:
        return stats
    before = l_drums - l_music
    target = target_lu(style, intensity)
    cut_db = float(np.clip(target - before, -_bb.MAX_CUT_DB, 0.0))
    if cut_db < 0:
        drum_bus *= np.float32(10 ** (cut_db / 20.0))
    stats.update(dv_drums_lu_before=round(before, 2), dv_drums_lu_after=round(before + cut_db, 2),
                 dv_drum_gain_db=round(cut_db, 2), dv_target_lu=round(target, 2))
    return stats
