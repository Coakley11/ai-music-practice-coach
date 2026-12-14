"""Package 4: the band together, measured from the separate Multitrack recordings.

Every layer is placed on the song's timeline exactly as the finished mix placed it (the take placement
rule) and weighted by its mixer gain, then four things are measured once for the whole band:

* **shared pulse** - each melodic part's note starts against the drums (or, with no drums, against the
  beat grid at the recording's tempo): ahead, behind or locked in, and whether it drifts apart;
* **balance** - each part's level at its actual mixer gain: who dominates, who is hard to hear;
* **space** - how often two lead parts sound at the same time versus taking turns;
* **dynamic shape** - whether the band builds, fades or stays at one level.

Also holds the small signal helpers the per-instrument analysis shares (decode, loudness envelope,
note-start detection, activity). numpy only - no network, no paid AI, deterministic.
"""

from __future__ import annotations

import io
import wave
from typing import Any, Mapping, Sequence

import numpy as np

#: Envelope hop in seconds (5 ms: fine enough for millisecond-level timing statements).
HOP_SEC = 0.005

_DRUM_WORDS = ("drum", "percussion", "kit", "cajon", "conga", "bongo", "cymbal", "snare")
_LEAD_FAMILIES = ("flute", "clarinet", "saxophone", "trumpet", "trombone", "voice")
_LEAD_WORDS = ("violin", "viola", "cello", "oboe", "piccolo", "flugel", "horn")
_CHORDAL_FAMILIES = ("piano", "guitar")


# --------------------------------------------------------------------------- instrument kinds
def instrument_kind(instrument: str) -> str:
    """``drums`` / ``lead`` (pitch judged) / ``chordal`` / ``bass`` / ``other``."""
    name = str(instrument or "").strip().lower()
    if any(w in name for w in _DRUM_WORDS):
        return "drums"
    try:
        from analysis_coach_quality import instrument_family

        fam = instrument_family(instrument)
    except Exception:
        fam = "general"
    if fam in _LEAD_FAMILIES or any(w in name for w in _LEAD_WORDS):
        return "lead"
    if fam in _CHORDAL_FAMILIES or "keys" in name or "keyboard" in name:
        return "chordal"
    if fam == "bass":
        return "bass"
    return "other"


# --------------------------------------------------------------------------- decoding
def _wav_to_mono(data: bytes) -> tuple[np.ndarray, int] | None:
    try:
        with wave.open(io.BytesIO(bytes(data)), "rb") as wf:
            sr = int(wf.getframerate())
            ch = int(wf.getnchannels())
            width = int(wf.getsampwidth())
            raw = wf.readframes(wf.getnframes())
    except Exception:
        return None
    if width == 2:
        y = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    elif width == 4:
        y = np.frombuffer(raw, dtype="<i4").astype(np.float64) / 2147483648.0
    elif width == 1:
        y = (np.frombuffer(raw, dtype=np.uint8).astype(np.float64) - 128.0) / 128.0
    else:
        return None
    if ch > 1:
        y = y[: (len(y) // ch) * ch].reshape(-1, ch).mean(axis=1)
    return y, sr


def decode_mono(data: bytes, filename: str = "take.wav") -> tuple[np.ndarray, int]:
    """Mono float samples and the sample rate. PCM WAV via the standard library, else soundfile/librosa."""
    if not data:
        return np.zeros(0), 44100
    out = _wav_to_mono(data)
    if out is not None:
        return out
    try:
        import soundfile as sf

        y, sr = sf.read(io.BytesIO(bytes(data)), always_2d=True)
        return np.asarray(y, dtype=np.float64).mean(axis=1), int(sr)
    except Exception:
        pass
    try:
        from recording_analysis import _load_audio

        y, sr, _ = _load_audio(bytes(data), filename or "take.wav")
        return np.asarray(y, dtype=np.float64), int(sr)
    except Exception:
        return np.zeros(0), 44100


# --------------------------------------------------------------------------- envelope + onsets
def envelope(y: np.ndarray, sr: int, hop_sec: float = HOP_SEC) -> np.ndarray:
    """RMS per hop (linear). Frame k ends exactly at (k+1)*hop_sec at any sample rate (no drift from rounding)."""
    y = np.asarray(y, dtype=np.float64)
    if sr <= 0 or y.size == 0:
        return np.zeros(0)
    per = float(sr) * float(hop_sec)
    n = int(y.size // per)
    if n <= 0:
        return np.zeros(0)
    edges = np.round(np.arange(n + 1) * per).astype(np.int64)
    edges[-1] = min(int(edges[-1]), int(y.size))
    csum = np.concatenate([[0.0], np.cumsum(y * y)])
    # A trailing 20 ms window per 5 ms hop: long enough that a low note's waveform (a bass E is a 12 ms
    # period) does not flicker in level, short enough that a start is still seen in its first hop.
    smooth = max(1, int(round(0.02 / float(hop_sec))))
    lo = edges[np.maximum(np.arange(1, n + 1) - smooth, 0)]
    energy = np.maximum(csum[edges[1:]] - csum[lo], 0.0)
    lens = np.maximum(edges[1:] - lo, 1)
    return np.sqrt(energy / lens)


def _db(x: np.ndarray) -> np.ndarray:
    return 20.0 * np.log10(np.maximum(np.asarray(x, dtype=np.float64), 1e-9))


def onset_times(env: np.ndarray, hop_sec: float = HOP_SEC, *, min_gap_sec: float = 0.06) -> np.ndarray:
    """Note / hit starts (seconds into the take): a quick rise of >= 9 dB, within 35 dB of the take's peak."""
    if env.size < 4:
        return np.zeros(0)
    db = _db(env)
    peak = float(np.percentile(db, 99.5))
    floor = peak - 35.0
    look = 6  # 30 ms: wider than the envelope's 20 ms smoothing, so a rise is seen whole
    out: list[float] = []
    last = -1e9
    i = look
    n = db.size
    while i < n:
        prior = float(np.min(db[i - look:i]))
        if db[i] > floor and db[i] - prior >= 9.0:
            t = i * hop_sec
            if t - last >= min_gap_sec:
                out.append(t)
                last = t
            # Skip the rest of this rise.
            j = i + 1
            while j < n and db[j] >= db[j - 1] - 0.5 and j - i < 20:
                j += 1
            i = max(j, i + 1)
            continue
        i += 1
    return np.asarray(out, dtype=np.float64)


def activity_mask(env: np.ndarray, hop_sec: float = HOP_SEC, *, below_peak_db: float = 30.0,
                  bridge_sec: float = 0.2) -> np.ndarray:
    """Frames where this part is sounding; short gaps (articulation) are bridged, rests are not."""
    if env.size == 0:
        return np.zeros(0, dtype=bool)
    db = _db(env)
    peak = float(np.percentile(db, 99))
    mask = db > (peak - below_peak_db)
    bridge = max(1, int(round(bridge_sec / hop_sec)))
    # Close gaps shorter than ``bridge`` frames.
    idx = np.flatnonzero(mask)
    if idx.size >= 2:
        gaps = np.diff(idx)
        for k in np.flatnonzero((gaps > 1) & (gaps <= bridge)):
            mask[idx[k]: idx[k + 1]] = True
    return mask


def place(arr: np.ndarray, placement_sec: float, hop_sec: float = HOP_SEC) -> tuple[np.ndarray, int]:
    """Shift a per-hop array onto the song timeline; returns (array, start frame >= 0)."""
    shift = int(round(float(placement_sec) / hop_sec))
    if shift >= 0:
        return arr, shift
    return arr[-shift:], 0


# --------------------------------------------------------------------------- per-stem signal summary
def stem_signal(stem: Mapping[str, Any]) -> dict[str, Any]:
    """Decode one separate recording and summarise it on the song timeline (no audio kept)."""
    y, sr = decode_mono(stem.get("audio_bytes") or b"", str(stem.get("filename") or "take.wav"))
    env = envelope(y, sr)
    placement = float(stem.get("placement_sec") or 0.0)
    gain = float(stem.get("gain") if stem.get("gain") is not None else 1.0)
    on = onset_times(env)
    return {
        "name": str(stem.get("name") or stem.get("instrument") or ""),
        "instrument": str(stem.get("instrument") or ""),
        "kind": instrument_kind(str(stem.get("instrument") or "")),
        "env": env,
        "onsets": on,  # take time
        "song_onsets": on + placement,
        "placement_sec": placement,
        "gain": gain,
        "duration": float(len(y) / sr) if sr else 0.0,
    }


# --------------------------------------------------------------------------- ensemble measures
def _match_offsets(onsets: np.ndarray, ref: np.ndarray, window: float) -> tuple[np.ndarray, np.ndarray]:
    """Signed offset (onset - nearest reference) for onsets within ``window``; returns (times, offsets)."""
    if onsets.size == 0 or ref.size == 0:
        return np.zeros(0), np.zeros(0)
    ref = np.sort(ref)
    idx = np.clip(np.searchsorted(ref, onsets), 1, ref.size - 1) if ref.size > 1 else np.zeros(onsets.size, int)
    if ref.size > 1:
        left = ref[idx - 1]
        right = ref[idx]
        nearest = np.where(np.abs(onsets - left) <= np.abs(onsets - right), left, right)
    else:
        nearest = np.full(onsets.size, ref[0])
    off = onsets - nearest
    keep = np.abs(off) <= window
    return onsets[keep], off[keep]


def _grid(bpm: float, start: float, end: float, *, phase: float = 0.0, per_beat: int = 2) -> np.ndarray:
    step = 60.0 / float(bpm) / per_beat
    if step <= 0 or end <= start:
        return np.zeros(0)
    k0 = int(np.floor((start - phase) / step)) - 1
    k1 = int(np.ceil((end - phase) / step)) + 1
    return phase + step * np.arange(k0, k1 + 1)


def _fit_phase(onsets: np.ndarray, step: float) -> float:
    if onsets.size == 0 or step <= 0:
        return 0.0
    ang = 2 * np.pi * (onsets % step) / step
    mean = np.angle(np.mean(np.exp(1j * ang)))
    return float((mean / (2 * np.pi)) * step) % step


def _join(names: Sequence[str]) -> str:
    names = [n for n in names if n]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def shared_pulse(signals: list[dict[str, Any]], *, bpm: float | None) -> dict[str, Any]:
    """Each non-drum part against the drums, or against the beat grid when there are no drums."""
    drums = [s for s in signals if s["kind"] == "drums" and s["song_onsets"].size >= 6]
    others = [s for s in signals if s["kind"] != "drums" and s["song_onsets"].size >= 4]
    findings: list[str] = []
    parts: list[dict[str, Any]] = []
    if not others:
        return {"reference": "", "findings": findings, "parts": parts}
    if drums:
        ref = np.sort(np.concatenate([d["song_onsets"] for d in drums]))
        ref_name = "the drums"
        unit = float(np.median(np.diff(ref))) if ref.size > 2 else 0.25
    elif bpm:
        step = 60.0 / float(bpm) / 2
        allon = np.concatenate([s["song_onsets"] for s in others])
        phase = _fit_phase(allon, step)
        ref = _grid(float(bpm), float(allon.min()), float(allon.max()), phase=phase)
        ref_name = "the beat"
        unit = step
    else:
        return {"reference": "", "findings": ["Shared timing was not measured: there are no drums and the "
                                              "recording's tempo is not known."], "parts": parts}
    window = min(0.12, max(0.04, 0.45 * unit))
    for s in others:
        times, off = _match_offsets(s["song_onsets"], ref, window)
        if off.size < 4:
            continue
        med_ms = float(np.median(off) * 1000.0)
        spread_ms = float(np.median(np.abs(off - np.median(off))) * 1000.0)
        mid = float(np.median(times))
        first = off[times <= mid]
        second = off[times > mid]
        f_ms = float(np.median(np.abs(first)) * 1000.0) if first.size else 0.0
        s_ms = float(np.median(np.abs(second)) * 1000.0) if second.size else 0.0
        parts.append({"name": s["name"], "offset_ms": round(med_ms, 1), "spread_ms": round(spread_ms, 1),
                      "first_half_ms": round(f_ms, 1), "second_half_ms": round(s_ms, 1), "notes": int(off.size)})
        if s_ms - f_ms > 25.0:
            findings.append(f"{s['name']} and {ref_name} drift apart in the second half - listen back to where "
                            "you stop feeling the same pulse.")
        elif med_ms < -20.0:
            findings.append(f"{s['name']} tends to play ahead of {ref_name} (about {abs(med_ms):.0f} ms early) - "
                            "relax into the beat.")
        elif med_ms > 20.0:
            findings.append(f"{s['name']} sits behind {ref_name} (about {med_ms:.0f} ms late) - fine as a "
                            "laid-back feel if it is on purpose; otherwise lean forward.")
        else:
            findings.append(f"{s['name']} locks in with {ref_name}.")
    return {"reference": ref_name, "findings": findings, "parts": parts}


def _level_db(s: dict[str, Any]) -> float | None:
    env = s["env"]
    if env.size == 0:
        return None
    mask = activity_mask(env)
    if not mask.any():
        return None
    rms = float(np.sqrt(np.mean(env[mask] ** 2)))
    g = max(float(s["gain"]), 1e-6)
    return float(20.0 * np.log10(max(rms * g, 1e-9)))


def balance(signals: list[dict[str, Any]]) -> dict[str, Any]:
    """Levels at the actual mixer gains (while each part is playing)."""
    levels = [(s["name"], _level_db(s)) for s in signals]
    levels = [(n, v) for n, v in levels if v is not None]
    findings: list[str] = []
    if len(levels) < 2:
        return {"levels_db": {n: round(v, 1) for n, v in levels}, "findings": findings}
    ranked = sorted(levels, key=lambda x: x[1], reverse=True)
    top_name, top = ranked[0]
    second_name, second = ranked[1]
    if top - second > 8.0:
        findings.append(f"{top_name} is much louder than everyone else in the finished mix (about "
                        f"{top - second:.0f} dB above {second_name}) - bring it down or the others up.")
    quiet = [n for n, v in ranked[1:] if top - v > 15.0]
    if quiet:
        findings.append(f"{_join(quiet)} {'is' if len(quiet) == 1 else 'are'} hard to hear next to {top_name}.")
    if not findings:
        findings.append("The instruments sit at similar levels - nobody is buried.")
    return {"levels_db": {n: round(v - top, 1) for n, v in ranked}, "findings": findings}


def _song_mask(s: dict[str, Any], length: int) -> np.ndarray:
    mask = activity_mask(s["env"])
    arr, start = place(mask, s["placement_sec"])
    out = np.zeros(length, dtype=bool)
    end = min(length, start + arr.size)
    if end > start:
        out[start:end] = arr[: end - start]
    return out


def space(signals: list[dict[str, Any]]) -> dict[str, Any]:
    """How often two lead parts sound at once (simultaneous activity) versus taking turns."""
    leads = [s for s in signals if s["kind"] == "lead"]
    pairs: list[dict[str, Any]] = []
    findings: list[str] = []
    if len(leads) < 2:
        return {"pairs": pairs, "findings": findings}
    length = max(int(round(s["placement_sec"] / HOP_SEC)) + s["env"].size for s in leads)
    length = max(length, 1)
    masks = {id(s): _song_mask(s, length) for s in leads}
    for i in range(len(leads)):
        for j in range(i + 1, len(leads)):
            a, b = masks[id(leads[i])], masks[id(leads[j])]
            denom = min(int(a.sum()), int(b.sum()))
            if denom <= 0:
                continue
            overlap = float((a & b).sum() / denom)
            pair = {"a": leads[i]["name"], "b": leads[j]["name"], "overlap": round(overlap, 2)}
            pairs.append(pair)
            if overlap >= 0.6:
                findings.append(f"{pair['a']} and {pair['b']} play at the same time for most of the take - two lead "
                                "lines can crowd each other; try trading phrases, or one playing softly underneath.")
            elif overlap <= 0.3:
                findings.append(f"{pair['a']} and {pair['b']} take turns well - they leave each other space.")
            else:
                findings.append(f"{pair['a']} and {pair['b']} share some phrases and leave space in others.")
    return {"pairs": pairs, "findings": findings}


def dynamic_shape(signals: list[dict[str, Any]]) -> dict[str, Any]:
    """The band's combined loudness over the take, at the mixer gains: builds, fades or level."""
    if not signals:
        return {"findings": []}
    length = max(int(round(max(0.0, s["placement_sec"]) / HOP_SEC)) + s["env"].size for s in signals)
    if length < 40:
        return {"findings": []}
    total = np.zeros(length)
    for s in signals:
        arr, start = place(s["env"] * float(s["gain"]), s["placement_sec"])
        end = min(length, start + arr.size)
        total[start:end] += arr[: end - start] ** 2
    total = np.sqrt(total)
    active = np.flatnonzero(total > (np.max(total) * 0.03))
    if active.size < 40:
        return {"findings": []}
    seg = total[active[0]: active[-1] + 1]
    quarters = [q for q in np.array_split(seg, 4) if q.size]
    levels = [float(20 * np.log10(max(np.sqrt(np.mean(q ** 2)), 1e-9))) for q in quarters]
    change = levels[-1] - levels[0]
    spread = max(levels) - min(levels)
    if change >= 3.0:
        line = "The band builds through the take - it ends stronger than it starts."
    elif change <= -3.0:
        line = "The band gets quieter towards the end - fine for a fade, otherwise keep the energy up."
    elif spread < 2.0:
        line = "The band stays at one level the whole way - plan a build or a softer section for contrast."
    else:
        line = "The band's level moves between sections and comes back to where it started."
    return {"quarters_db": [round(v - max(levels), 1) for v in levels], "findings": [line]}


def ensemble_measures(signals: list[dict[str, Any]], *, bpm: float | None = None) -> dict[str, Any]:
    """All four band measures from the per-stem signal summaries (only parts in the finished mix)."""
    pulse = shared_pulse(signals, bpm=bpm)
    bal = balance(signals)
    spc = space(signals)
    shape = dynamic_shape(signals)
    return {
        "shared_pulse": pulse,
        "balance": bal,
        "space": spc,
        "dynamic_shape": shape,
        "findings": list(pulse["findings"]) + list(bal["findings"]) + list(spc["findings"])
        + list(shape["findings"]),
    }


__all__ = [
    "HOP_SEC",
    "activity_mask",
    "balance",
    "decode_mono",
    "dynamic_shape",
    "ensemble_measures",
    "envelope",
    "instrument_kind",
    "onset_times",
    "place",
    "shared_pulse",
    "space",
    "stem_signal",
]
