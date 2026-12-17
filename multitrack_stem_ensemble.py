"""Package 4: the band together, measured from the separate Multitrack recordings.

Every layer is placed on the song's timeline exactly as the finished mix placed it (the take placement
rule) and weighted by its mixer gain, then four things are measured once for the whole band:

* **shared pulse** - every player's own time (``multitrack_time_feel``) compared with the others': who holds
  it, who moves away and where. Playing a little behind or ahead of the beat is a feel, not a mistake;
* **balance** - how loud each part sounds at its mixer gain (a listening-weighted level): who covers whom;
* **space** - whether two lead lines share a rhythm, take turns, or are both busy at the same moment;
* **dynamic shape** - whether the band builds, fades or stays at one level.

The limits come from real performances and controlled recordings (docs/ENSEMBLE_COACHING_CALIBRATION.md).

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
def _listening_level(y: np.ndarray, sr: int) -> float | None:
    """How loud the part sounds while it plays (dB): its louder tenths of a second, low rumble counted less.

    Short moments, because a drum part is all short sounds: averaged over longer stretches a clearly audible
    ride cymbal looks 20 dB quieter than a flute.
    """
    if y.size < sr // 2:
        return None
    x = y
    try:
        from scipy.signal import butter, sosfilt

        x = sosfilt(butter(2, 110.0, "highpass", fs=sr, output="sos"), y)
    except Exception:
        pass
    block = max(1, int(0.1 * sr))
    hop = max(1, block // 2)
    csum = np.concatenate([[0.0], np.cumsum(x * x)])
    starts = np.arange(0, max(1, x.size - block), hop)
    power = (csum[np.minimum(starts + block, x.size)] - csum[starts]) / block
    playing = power[power > float(power.max()) * 1e-3]        # the part's own rests do not make it "quiet"
    if playing.size == 0 or float(power.max()) <= 1e-12:
        return None
    return float(10.0 * np.log10(np.percentile(playing, 90)))


def stem_signal(stem: Mapping[str, Any], *, pitch: bool = True) -> dict[str, Any]:
    """Decode one separate recording ONCE and keep everything the coaching needs from it (no audio kept).

    For a lead instrument this includes its pitch track: the intonation figures Upload Analysis uses and the
    list of notes played. Chords, drums and bass are never run through a one-note-at-a-time pitch tracker.
    """
    instrument = str(stem.get("instrument") or "")
    kind = instrument_kind(instrument)
    y, sr = decode_mono(stem.get("audio_bytes") or b"", str(stem.get("filename") or "take.wav"))
    env = envelope(y, sr)
    placement = float(stem.get("placement_sec") or 0.0)
    gain = float(stem.get("gain") if stem.get("gain") is not None else 1.0)
    on = onset_times(env)
    notes: list[dict[str, float]] = []
    tuning: dict[str, Any] = {}
    if pitch and kind == "lead" and y.size:
        from multitrack_stem_notes import lead_notes

        notes, tuning = lead_notes(y, sr, instrument, env, on)
        if len(notes) >= 8:
            on = np.asarray([n["t"] for n in notes])  # slurred notes have no attack of their own to find
    return {
        "name": str(stem.get("name") or instrument),
        "instrument": instrument,
        "kind": kind,
        "env": env.astype(np.float32),
        "onsets": on,  # take time
        "song_onsets": on + placement,
        "notes": notes,
        "tuning": tuning,
        "placement_sec": placement,
        "gain": gain,
        "level_db": _listening_level(y, sr),
        "duration": float(len(y) / sr) if sr else 0.0,
    }


# --------------------------------------------------------------------------- ensemble measures
def clock(seconds: float) -> str:
    seconds = max(0, int(round(float(seconds))))
    return f"{seconds // 60}:{seconds % 60:02d}"


def _join(names: Sequence[str]) -> str:
    names = [n for n in names if n]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _many(names: Sequence[str]) -> bool:
    """Drums, Keys, two players: "are" and "them"."""
    return len(names) != 1 or str(names[0]).strip().lower().endswith(("drums", "keys", "bongos", "congas", "vocals"))


def _say(level: str, beginner: str, intermediate: str, advanced: str) -> str:
    return {"Beginner": beginner, "Advanced": advanced}.get(level, intermediate)


def _tempo_at(feel: Any, t: float) -> float:
    track = feel.tempo_track
    return float(np.interp(t, [x[0] for x in track], [x[1] for x in track])) if track else 0.0


def shared_pulse(signals: list[dict[str, Any]], *, bpm: float | None, level: str = "Intermediate") -> dict[str, Any]:
    """Every player's own time, compared with the drums' (or, with no drums, with the recording's tempo)."""
    from multitrack_time_feel import time_feel

    findings: list[dict[str, Any]] = []
    parts: list[dict[str, Any]] = []
    for s in signals:
        s.setdefault("feel", time_feel(s["song_onsets"], bpm))
    clear = [s for s in signals if s["feel"].ok and s["feel"].confident]
    drums = [s for s in clear if s["kind"] == "drums"]
    leader = max(drums, key=lambda s: s["feel"].notes) if drums else None
    others = [s for s in clear if s is not leader]
    unclear = [s["name"] for s in signals if s not in clear]
    ref_name = leader["name"] if leader else "the recording's tempo"
    together: list[str] = []
    for s in others:
        f = s["feel"]
        times = np.asarray([t for t, _ in f.tempo_track])
        base = np.asarray([_tempo_at(leader["feel"], t) if leader else 0.0 for t in times])
        gap = np.asarray([v for _, v in f.tempo_track]) - base
        limit = 2.5 if s["kind"] != "lead" else 3.5
        apart = np.abs(gap) >= limit
        row: dict[str, Any] = {"name": s["name"], "tempo_gap_pct": round(float(np.median(gap)), 1) if gap.size else 0.0}
        if f.offset_ms is not None and leader is not None and leader["feel"].offset_ms is not None:
            row["offset_ms"] = round(f.offset_ms - leader["feel"].offset_ms, 1)
        parts.append(row)
        if gap.size >= 3 and apart.mean() >= 0.3:
            k = int(np.flatnonzero(apart)[0])
            ahead = float(np.median(gap[apart])) > 0
            where = clock(times[k])
            findings.append({"good": False, "weight": 3.0, "text": _say(
                level,
                f"{s['name']} and {ref_name} come apart from about {where}. Listen to each other there.",
                f"{s['name']} moves {'ahead of' if ahead else 'behind'} {ref_name} from about {where}. Loop that "
                "spot together until it feels like one beat.",
                f"From about {where}, {s['name']} runs {'faster' if ahead else 'slower'} than {ref_name} "
                f"(about {abs(float(np.median(gap[apart]))):.0f}%). Decide who leads the time there, and follow them.")})
        else:
            together.append(s["name"])
            off = row.get("offset_ms")
            if level != "Beginner" and off is not None and 80.0 <= abs(off) <= 180.0:
                findings.append({"good": True, "weight": .8, "text": (
                    f"{s['name']} plays a little {'behind' if off > 0 else 'ahead of'} {ref_name}. That is a feel, not "
                    "a mistake - keep it if you meant it.")})
    if together and (leader is not None or len(together) > 1):
        names = _join(together + ([leader["name"]] if leader else []))
        findings.append({"good": True, "weight": 2.5, "names": together + ([leader["name"]] if leader else []), "text": _say(
            level, f"{names} kept the same beat.", f"{names} held the same pulse through the take.",
            f"{names} shared one time feel from start to finish.")})
    return {"reference": ref_name if (leader or others) else "", "findings": findings, "parts": parts,
            "not_judged": unclear}


def _level_db(s: dict[str, Any]) -> float | None:
    v = s.get("level_db")
    return None if v is None else float(v) + 20.0 * float(np.log10(max(float(s["gain"]), 1e-6)))


def balance(signals: list[dict[str, Any]], *, level: str = "Intermediate") -> dict[str, Any]:
    """How loud each part sounds at its actual mixer gain. A lead may sit on top; nobody should vanish."""
    # Drums are heard by their attacks, which carry about 12 dB less energy than a held note sounding as loud.
    rows = [(s["name"], _level_db(s), s["kind"]) for s in signals]
    rows = [(n, v + (12.0 if k == "drums" else 0.0), k) for n, v, k in rows if v is not None]
    findings: list[dict[str, Any]] = []
    ranked = sorted(rows, key=lambda x: x[1], reverse=True)
    if len(ranked) >= 2:
        (top_name, top, top_kind), (_, second, _) = ranked[0], ranked[1]
        if top - second > (12.0 if top_kind == "lead" else 9.0):
            findings.append({"good": False, "weight": 2.5, "text": _say(
                level, f"{top_name} {'cover' if _many([top_name]) else 'covers'} the others. Turn "
                f"{'them' if _many([top_name]) else 'it'} down a little in the mixer.",
                f"{top_name} {'are' if _many([top_name]) else 'is'} much louder than the others. Turn "
                f"{'them' if _many([top_name]) else 'it'} down, or bring the others up.",
                f"{top_name} {'sit' if _many([top_name]) else 'sits'} far on top of the mix, so the detail in the other "
                f"parts is lost. Bring {'them' if _many([top_name]) else 'it'} down until you can follow every part.")})
        quiet = [n for n, v, k in ranked[1:] if top - v > (12.0 if k == "lead" else 16.0)]
        if quiet:
            names = _join(quiet)
            be, it = ("are", "them") if _many(quiet) else ("is", "it")
            findings.append({"good": False, "weight": 2.0, "text": _say(
                level, f"{names} {be} hard to hear. Turn {it} up a little.",
                f"{names} {be} hard to hear next to {top_name}. Raise {it} in the mixer.",
                f"{names} {be} buried under {top_name}. Raise {it}, or leave more room in the {top_name} part where you "
                "play together.")})
        if not findings:
            findings.append({"good": True, "weight": 1.5, "text": _say(
                level, "You can hear everyone in the mix.", "The instruments are well balanced - nobody is buried.",
                "The balance is clear: every part can be followed.")})
    return {"levels_db": {n: round(v - ranked[0][1], 1) for n, v, _ in ranked}, "findings": findings}


def _song_mask(s: dict[str, Any], length: int) -> np.ndarray:
    mask = activity_mask(s["env"])
    arr, start = place(mask, s["placement_sec"])
    out = np.zeros(length, dtype=bool)
    end = min(length, start + arr.size)
    if end > start:
        out[start:end] = arr[: end - start]
    return out


def _busy_spans(a: dict[str, Any], b: dict[str, Any], *, width: float = 4.0) -> tuple[list[float], int, int]:
    """(starts of the spans where both lines are busy with different rhythms, spans shared, spans in step)."""
    x, y = np.asarray(a["song_onsets"]), np.asarray(b["song_onsets"])
    if x.size < 8 or y.size < 8:
        return [], 0, 0
    busy: list[float] = []
    shared = unison = 0
    for t in np.arange(max(x.min(), y.min()), min(x.max(), y.max()), width):
        p, q = x[(x >= t) & (x < t + width)], y[(y >= t) & (y < t + width)]
        if p.size < 3 or q.size < 3:
            continue
        shared += 1
        few, many = (p, q) if p.size <= q.size else (q, p)
        in_step = float(np.mean(np.min(np.abs(few[:, None] - many[None, :]), axis=1) <= .06))
        if in_step >= .7 and few.size >= .6 * many.size:
            unison += 1
        elif few.size / width >= 2.5:
            busy.append(float(t))
    return busy, shared, unison


def space(signals: list[dict[str, Any]], *, level: str = "Intermediate") -> dict[str, Any]:
    """Two lead lines: playing in harmony, trading, supporting each other - or both busy at once."""
    leads = [s for s in signals if s["kind"] == "lead"]
    pairs: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    if len(leads) < 2:
        return {"pairs": pairs, "findings": findings}
    length = max(1, max(int(round(s["placement_sec"] / HOP_SEC)) + s["env"].size for s in leads))
    masks = {id(s): _song_mask(s, length) for s in leads}
    for i in range(len(leads)):
        for j in range(i + 1, len(leads)):
            a, b = leads[i], leads[j]
            ma, mb = masks[id(a)], masks[id(b)]
            denom = min(int(ma.sum()), int(mb.sum()))
            if denom <= 0:
                continue
            overlap = float((ma & mb).sum() / denom)
            busy, shared, unison = _busy_spans(a, b)
            pairs.append({"a": a["name"], "b": b["name"], "overlap": round(overlap, 2), "busy_spans": len(busy)})
            both = f"{a['name']} and {b['name']}"
            if shared and unison / shared >= .5:
                findings.append({"good": True, "weight": 1.4, "text": _say(
                    level, f"{both} play the same rhythm together.", f"{both} play together in the same rhythm, "
                    "like one section.", f"{both} phrase as a section: the rhythms line up.")})
            elif len(busy) >= 2 and len(busy) >= .3 * max(1, shared):
                where = clock(busy[0])
                findings.append({"good": False, "weight": 1.8, "text": _say(
                    level, f"{both} both play many notes at the same time (listen at {where}). Try taking turns.",
                    f"{both} are both busy at the same moment, for example at {where}. Trade phrases, or let one "
                    "hold long notes.",
                    f"Two active lines compete from about {where}. Let one carry the idea while the other answers it or "
                    "holds long notes.")})
            elif overlap <= 0.35:
                findings.append({"good": True, "weight": 1.6, "text": _say(
                    level, f"{both} take turns. That sounds clear.", f"{both} take turns well and leave each other space.",
                    f"{both} converse: each leaves room for the other's phrases.")})
            elif level != "Beginner":
                findings.append({"good": True, "weight": .7, "text": f"{both} overlap without getting in each other's way."})
    return {"pairs": pairs, "findings": findings}


def dynamic_shape(signals: list[dict[str, Any]], *, level: str = "Intermediate") -> dict[str, Any]:
    """The band's combined loudness over the take, at the mixer gains. Staying level is a choice, not a fault."""
    if not signals:
        return {"findings": []}
    length = max(int(round(max(0.0, s["placement_sec"]) / HOP_SEC)) + s["env"].size for s in signals)
    if length * HOP_SEC < 20.0:
        return {"findings": []}
    total = np.zeros(length)
    for s in signals:
        arr, start = place(np.asarray(s["env"], dtype=np.float64) * float(s["gain"]), s["placement_sec"])
        end = min(length, start + arr.size)
        total[start:end] += arr[: end - start] ** 2
    active = np.flatnonzero(total > (np.max(total) * 1e-3))
    if active.size < 40:
        return {"findings": []}
    seg = total[active[0]: active[-1] + 1]
    levels = [float(10 * np.log10(max(float(np.mean(q)), 1e-12))) for q in np.array_split(seg, 4)]
    change, spread = levels[-1] - levels[0], max(levels) - min(levels)
    rows: list[dict[str, Any]] = []
    if change >= 3.0:
        rows.append({"good": True, "weight": 1.3, "text": _say(
            level, "The band gets stronger towards the end. That is exciting.",
            "The band builds through the take and ends stronger than it starts.",
            "The performance has a clear arc: it builds to the end.")})
    elif change <= -3.0:
        rows.append({"good": True, "weight": .6, "text": _say(
            level, "The band gets softer towards the end.", "The band gets softer towards the end - fine for a fade.",
            "The energy comes down towards the end. Keep it if the ending is meant to settle.")})
    elif spread < 1.5 and level != "Beginner":
        rows.append({"good": False, "weight": .6, "idea": True, "text": (
            "The band stays at one volume the whole way. Try one softer section, so the next one has somewhere to grow.")})
    return {"quarters_db": [round(v - max(levels), 1) for v in levels], "findings": rows}


def ensemble_measures(signals: list[dict[str, Any]], *, bpm: float | None = None,
                      level: str = "Intermediate") -> dict[str, Any]:
    """All band measures from the per-stem summaries (only parts in the finished mix), most useful first."""
    pulse = shared_pulse(signals, bpm=bpm, level=level)
    bal = balance(signals, level=level)
    spc = space(signals, level=level)
    shape = dynamic_shape(signals, level=level)
    rows = sorted(pulse["findings"] + bal["findings"] + spc["findings"] + shape["findings"], key=lambda r: -r["weight"])
    keep = {"Beginner": (1, 1), "Advanced": (2, 3)}.get(level, (2, 2))
    good = [r["text"] for r in rows if r["good"]][: keep[0]]
    # An idea for next time is never mixed with problems: said only when there are none.
    ideas = [r["text"] for r in rows if r.get("idea")][:1]
    work = [r["text"] for r in rows if not r["good"] and not r.get("idea")][: keep[1]]
    ideas = [] if work else ideas
    same_pulse = next((r.get("names") or [] for r in pulse["findings"] if r["good"] and r.get("names")), [])
    return {"shared_pulse": pulse, "balance": bal, "space": spc, "dynamic_shape": shape,
            "same_pulse": same_pulse if any(r["text"] in good for r in pulse["findings"] if r.get("names")) else [],
            "well": good, "improve": work, "ideas": ideas, "findings": good + work + ideas}


__all__ = [
    "HOP_SEC",
    "activity_mask",
    "balance",
    "clock",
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
