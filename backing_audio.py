"""Backing track synthesis and groove inference (no Streamlit UI)."""

from __future__ import annotations

import contextvars
import functools
import io
import os
import wave
import zlib
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import numpy as np

from backing_render_control import checkpoint as _checkpoint
from backing_render_guard import guarded_render
from chord_subdivisions import (
    chord_at_beat as _sub_chord_at_beat,
    chord_at_pulse as _sub_chord_at_pulse,
    has_push as _sub_has_push,
    hit_underlying_chord as _sub_hit_underlying_chord,
    is_hit_token as _sub_is_hit_token,
    is_subdivided_bar as _sub_is_subdivided_bar,
    next_chord_at_beat as _sub_next_chord_at_beat,
    next_chord_at_pulse as _sub_next_chord_at_pulse,
    parse_subdivisions as _sub_parse_subdivisions,
    primary_chord as _sub_primary_chord,
)
from music_theory import NOTE_TO_MIDI, is_no_chord_token, normalize_root, split_chord

import backing_arrangement_profiles as _arr_profiles
import backing_drum_kit as _drum_kit
import backing_arrangement_plan as _ap
import backing_groove_profiles as _groove_profiles
import backing_latin_grooves as _lg
import backing_latin_percussion as _lp
import backing_band_balance as _bb
import backing_drum_voicing as _dv
import backing_samba_ensemble as _se
import backing_bass_voice as _bv
import backing_keys_voice as _kv
import backing_pianist as _pn
import backing_rock_guitar as _rg
import backing_acoustic_guitar as _ag
import backing_section_arrangement as _sa
import backing_section_accompaniment as _sacc
import backing_take_storage as _ts

try:
    from practice_studio import song_groove_seed
except ImportError:

    def song_groove_seed(title: str, artist: str = "") -> int:
        return 0

try:
    from songs.meter import meter_timing, normalize_time_signature
except ImportError:

    def normalize_time_signature(time_signature: str) -> str:
        return str(time_signature or "4/4").strip() or "4/4"

    def meter_timing(bpm: int, time_signature: str):
        ts = normalize_time_signature(time_signature)
        num = int(ts.split("/")[0]) if "/" in ts else 4
        bpm = max(1, int(bpm))
        if ts == "6/8":
            bar_sec = 2 * (60.0 / bpm)
            pulse_sec = bar_sec / 6
            return type("T", (), {"pulses_per_bar": 6, "pulse_sec": pulse_sec, "bar_sec": bar_sec})()
        bar_sec = num * (60.0 / bpm)
        return type("T", (), {"pulses_per_bar": num, "pulse_sec": bar_sec / num, "bar_sec": bar_sec})()


__all__ = [
    "_chord_head",
    "_chord_bass",
    "chord_notes",
    "bass_note",
    "infer_groove_style",
    "synthesize_chords_to_numpy",
    "pcm16_wav_bytes_from_float",
    "generate_backing_track",
    "backing_bytes_to_float",
    "wav_bytes_from_float",
]


def _is_slash_bass(text: str) -> bool:
    """Is the text after a "/" a bass note, or part of the chord quality?

    "C/E" names a bass note. "C6/9" does not: the 9 belongs to the quality, and
    reading it as a bass both dropped the ninth and sent the bass to a fallback
    pitch regardless of the root.
    """
    return bool(text) and text[0] in "ABCDEFGabcdefg"


def _chord_head(chord: str) -> str:
    """First usable chord token (strip bars, slash bass, light annotations)."""
    if not chord:
        return ""
    token = str(chord).strip()
    token = token.replace("|", " ").split()[0] if token else ""
    head, sep, tail = token.partition("/")
    if sep and not _is_slash_bass(tail):
        head = token
    token = head
    return token.replace("(", "").replace(")", "")


def _chord_bass(chord):
    primary = _sub_primary_chord(chord) or str(chord).strip()
    parts = primary.split("/", 1)
    if len(parts) == 2 and _is_slash_bass(parts[1]):
        return parts[1]
    return parts[0]


def _midi_for_root_symbol(symbol, fallback=60):
    root = split_chord(symbol)[0]
    return NOTE_TO_MIDI.get(root, NOTE_TO_MIDI.get(normalize_root(root), fallback))


# Chord-suffix spellings that the quality matching below would otherwise misread
# (ø7 / °7 / -7 / Δ7 as dominant, M7 as minor 7, min7 as a triad, aug without its #5 ...).
# Case-sensitive, applied before lower-casing; longest first.
_SUFFIX_ALIASES = (
    ("mMaj7", "mmaj7"), ("m(maj7)", "mmaj7"), ("mM7", "mmaj7"), ("min(maj7)", "mmaj7"),
    ("ø7", "m7b5"), ("ø", "m7b5"), ("m7(b5)", "m7b5"), ("-7b5", "m7b5"),
    ("°7", "dim7"), ("o7", "dim7"), ("°", "dim"),
    ("Δ7", "maj7"), ("Δ", "maj7"), ("M7", "maj7"), ("ma7", "maj7"), ("Maj7", "maj7"),
    ("min7", "m7"), ("mi7", "m7"), ("-7", "m7"), ("min", "m"), ("mi", "m"),
    ("7+5", "7#5"), ("7aug", "7#5"), ("aug7", "7#5"), ("+7", "7#5"),
    ("6/9", "69"),
)


def _canonical_suffix(suffix: str) -> str:
    s = str(suffix or "")
    for alias, canon in _SUFFIX_ALIASES:
        if s.startswith(alias):
            s = canon + s[len(alias):]
            break
    if s in ("o",):
        s = "dim"
    if s in ("+", "aug") or s.startswith("aug") and "7" not in s:
        s = "aug"
    if s.startswith("-") and not s.startswith("-7"):
        s = "m" + s[1:]
    return s


def chord_notes(chord):

    head = _chord_head(chord)

    root, suffix = split_chord(head)

    base = NOTE_TO_MIDI.get(root, 60)
    base = NOTE_TO_MIDI.get(normalize_root(root), base)

    low = _canonical_suffix(suffix).lower()

    altered_ninth = "b9" in low or "#9" in low
    if "mmaj7" in low:
        intervals = [0,3,7,11]

    elif "mmaj13" in low:
        # minor third, MAJOR seventh, 9, 13. Checked before "maj13", whose
        # substring it contains.
        intervals = [0,3,7,11,14,21]

    elif "alt" in low:
        # Altered dominant: 3, #5, b7, b9, #9 (slots stay root / 3rd / 5th / 7th / extensions).
        intervals = [0,4,8,10,13,15]

    elif "m7b5" in low:
        intervals = [0,3,6,10]

    elif "dim7" in low:
        intervals = [0,3,6,9]

    elif "dim" in low:
        intervals = [0,3,6]

    elif "maj13" in low:
        # major third, MAJOR seventh, 9, 13. Without this, "maj13" fell through
        # to the dominant-13 rule below and came out with a minor seventh, so
        # Dbmaj13 in New York State of Mind sounded a dominant chord.
        intervals = [0,4,7,11,14,21]

    elif "maj9" in low:
        intervals = [0,4,7,11,14]

    elif "maj7" in low:
        intervals = [0,4,7,11]

    elif "m13" in low:
        # minor third, minor seventh, 9, 13. Without this, "m13" reached the
        # generic `"m" in low` rule further down and came out a bare minor
        # triad - the dominant-13 rule after it was never reached - so Gm13,
        # the opening chord of Blue in Green, sounded Gm.
        intervals = [0,3,7,10,14,21]

    elif "m11" in low:
        # a minor eleventh keeps its minor third: no clash with the eleventh
        intervals = [0,3,7,10,14,17]

    elif ("11" in low and "sus" not in low and "add" not in low
          and "#11" not in low and "b11" not in low):
        # A dominant eleventh drops the third, which would clash with the eleventh.
        # Excluded: "11sus", already read as a suspension; an ALTERED eleventh,
        # since C7#11 is a dominant seventh with a raised eleventh and is handled
        # further down; and "add11", which ADDS the eleventh to whatever quality
        # the rest of the symbol names (see the append below).
        intervals = [0,7,10,14,17]

    elif "m9" in low:
        intervals = [0,3,7,10,14]

    elif "m7" in low:
        intervals = [0,3,7,10]

    elif low.startswith("m6"):
        intervals = [0,3,7,9]

    elif "m" in low and "maj" not in low:
        intervals = [0,3,7]

    elif low.startswith("7#5"):
        intervals = [0,4,8,10]

    elif low.startswith("aug"):
        intervals = [0,4,8]

    elif low.startswith("69"):
        intervals = [0,4,7,9,14]

    elif "13" in low and "b13" not in low:
        intervals = [0,4,7,10,14,21]

    elif "add9" in low:
        intervals = [0,4,7,14]

    elif "9" in low and not altered_ninth:
        intervals = [0,4,7,10,14]

    elif "6" in low:
        intervals = [0,4,7,9]

    elif "add2" in low:
        intervals = [0,2,4,7]

    elif "sus2" in low:
        intervals = [0,2,7,10] if "7" in low else [0,2,7]

    elif "sus" in low:
        intervals = [0,5,7,10] if "7" in low else [0,5,7]

    elif "7" in low:
        intervals = [0,4,7,10]

    else:
        intervals = [0,4,7]

    # An explicit b5 / #5 replaces the perfect fifth (7b5, 9b5, maj7#5 ...); m7b5, dim, aug,
    # 7#5 and alt already spell theirs.
    if 7 in intervals:
        if "b5" in low:
            intervals[intervals.index(7)] = 6
        elif "#5" in low or "+5" in low:
            intervals[intervals.index(7)] = 8

    if "alt" in low:
        pass  # already spelled
    elif "b9" in low:
        intervals.append(13)
    elif "#9" in low:
        intervals.append(15)
    # "add4" and "add11" name the same added note, and they ADD it to whatever
    # quality the rest of the symbol gave rather than replacing the chord. The
    # third therefore survives, which is exactly what separates an added fourth
    # from a suspended one: Dadd4 is D-F#-A-G, while Dsus4 replaces the F# with
    # the G. Appending also keeps the base quality, so Cm7add4 keeps its seventh
    # (C-Eb-G-Bb-F) and a minor chord keeps its minor third.
    if "add11" in low or "add4" in low:
        intervals.append(17)
    if "#11" in low:
        intervals.append(18)
    if "b13" in low:
        intervals.append(20)

    return [base+i for i in intervals]


def bass_note(chord):
    return _midi_for_root_symbol(_chord_bass(chord), 48)

def infer_groove_style(song_data, selected_style="Auto"):
    if selected_style != "Auto":
        return selected_style

    def safe_text(x):
        if x is None:
            return ""
        if isinstance(x, (list, tuple)):
            return " ".join(str(i) for i in x)
        if isinstance(x, dict):
            return " ".join(str(v) for v in x.values())
        return str(x)

    song_data = song_data or {}
    ext = song_data.get("extensions") or {}
    if ext.get("default_groove"):
        return str(ext["default_groove"])
    genre_name = safe_text(song_data.get("genre", ""))
    artist = safe_text(song_data.get("artist", ""))
    composer = safe_text(song_data.get("composer", ""))
    titleish = " ".join([
        safe_text(genre_name),
        safe_text(artist),
        safe_text(composer),
        safe_text(song_data.get("title", "")),
    ]).lower()
    if "ballad" in titleish:
        return "Ballad"
    if "jobim" in titleish or "bossa" in titleish or "samba" in titleish:
        return "Bossa nova"
    if "blues" in titleish:
        return "Blues groove"
    if genre_name == "Jazz":
        return "Jazz swing"
    if genre_name == "Blues":
        return "Blues groove"
    if genre_name in ["Funk", "Soul"]:
        return "Funk groove"
    if genre_name == "Rock":
        return "Rock groove"
    if genre_name == "Jewish Traditional":
        return "Jewish ballad"
    if genre_name == "Jewish":
        return "Jewish groove"
    return "Pop groove"


@lru_cache(maxsize=256)
def _freq(midi_num):
    """Hz for a MIDI pitch. Cached because the synth hits roughly the
    same handful of voicing pitches thousands of times per generation."""
    return 440.0 * (2.0 ** ((midi_num - 69) / 12.0))


@lru_cache(maxsize=64)
def _attack_ramp(length: int) -> np.ndarray:
    """Cached fade-in ramp; the synth calls _add_tone with the same
    attack length many times per bar."""
    if length <= 0:
        return np.zeros(0, dtype=np.float64)
    return np.linspace(0.0, 1.0, length)


@lru_cache(maxsize=64)
def _release_ramp(length: int) -> np.ndarray:
    """Cached fade-out ramp (paired with _attack_ramp above)."""
    if length <= 0:
        return np.zeros(0, dtype=np.float64)
    return np.linspace(1.0, 0.02, length)


def _add_tone(audio, sr, start_sec, dur_sec, midi_num, volume, wave_type="sine"):
    if wave_type == "bass" and _BASS_TACET.get():
        return  # Backing Engine 2.0: an ensemble without a bass player (a Lo-fi duo)
    start = int(start_sec * sr)
    if start >= len(audio) or dur_sec <= 0:
        return
    n = max(1, int(dur_sec * sr))
    end = min(len(audio), start + n)
    n = end - start
    # Build the time axis with arange (cheaper than np.linspace's extra
    # division work for tight loops).
    inv_sr = 1.0 / sr
    base_freq = _freq(midi_num)
    two_pi = 2.0 * np.pi
    phase = two_pi * base_freq * inv_sr * np.arange(n, dtype=np.float64)
    if wave_type == "bass":
        # Round bass with a gentle pluck: the 2nd harmonic and level settle after the attack.
        t = np.arange(n, dtype=np.float64) * inv_sr
        sig = np.sin(phase) + 0.35 * np.sin(phase * 2.0) * (0.5 + 0.5 * np.exp(-t * 4.0))
        sig *= 0.8 + 0.2 * np.exp(-t * 2.5)
    elif wave_type == "bass_upright":
        # Plucked upright for long legato notes: same tone as "bass", but the note keeps
        # decaying after the pluck instead of holding level like an organ.
        t = np.arange(n, dtype=np.float64) * inv_sr
        sig = np.sin(phase) + 0.4 * np.sin(phase * 2.0) * (0.45 + 0.55 * np.exp(-t * 5.0))
        sig *= 0.42 + 0.58 * np.exp(-t * 2.2)
    elif wave_type == "piano":
        # Piano-like comping voice: decaying harmonics (upper ones fade faster) and a second,
        # slightly detuned string, so chords bloom and decay instead of holding like a test tone.
        t = np.arange(n, dtype=np.float64) * inv_sr
        detune = 2.0 ** (0.7 / 1200.0)
        sig = np.zeros(n, dtype=np.float64)
        for k, amp in ((1, 1.0), (2, 0.30), (3, 0.10), (4, 0.04)):
            decay = np.exp(-t * (1.6 + 2.2 * (k - 1)))
            sig += amp * decay * (np.sin(phase * k) + 0.6 * np.sin(phase * k * detune)) / 1.6
        sig *= 0.80
    elif wave_type == "drive":
        # Rock rhythm guitar: harmonic-rich (saw-like) tone, softly clipped.
        sig = np.zeros(n, dtype=np.float64)
        for k in range(1, 11):
            sig += np.sin(phase * k) / k
        sig = np.tanh(1.8 * sig) * 0.75
    elif wave_type == "organ":
        # +12 semitones = doubled frequency
        sig = np.sin(phase)
        sig += 0.25 * np.sin(phase * 2.0)
    else:
        sig = np.sin(phase)
    attack = max(1, int(0.01 * sr))
    release = max(1, int(min(0.08, dur_sec * 0.35) * sr))
    # In-place envelope shaping uses pre-cached ramp arrays so we skip
    # the np.ones allocation and the np.linspace calls that the original
    # version did on every single tone.
    a = min(attack, n)
    r = min(release, n)
    out = sig
    if a > 0:
        out[:a] *= _attack_ramp(a)
    if r > 0:
        out[-r:] *= _release_ramp(r)
    audio[start:end] += out * volume


# Keys level over the drums alone when an ensemble has no bass player (the keys carry harmony and low end).
_KEYS_OVER_BEAT = 1.3
# The improved kit for the song being rendered; None keeps today's drum voices.
_ACTIVE_DRUM_KIT: contextvars.ContextVar[Any] = contextvars.ContextVar("backing_drum_kit", default=None)
# True while rendering a jam whose ensemble has no bass player (backing_performance_plan).
_BASS_TACET: contextvars.ContextVar[bool] = contextvars.ContextVar("backing_bass_tacet", default=False)


def _add_noise_hit(audio, sr, start_sec, dur_sec, volume, seed=0, *, tone: float = 0.0):
    kit = _ACTIVE_DRUM_KIT.get()
    if kit is not None:
        return kit.noise_hit(audio, start_sec, dur_sec, volume, seed, tone)
    start = int(start_sec * sr)
    if start >= len(audio):
        return
    n = max(1, int(dur_sec * sr))
    end = min(len(audio), start + n)
    n = end - start
    rng = np.random.default_rng(seed)
    sig = rng.normal(0, 1, n)
    # ``tone`` mixes a bright ping into the noise (for ride/hat colour):
    # 0.0 = pure noise (snare/closed hat), 1.0 = strong pitched shimmer.
    if tone > 0.0:
        two_pi = 2.0 * np.pi
        t = np.arange(n, dtype=np.float64) / sr
        ping = np.sin(two_pi * 3200.0 * t) + 0.5 * np.sin(two_pi * 5400.0 * t)
        sig = (1.0 - tone) * sig + tone * ping
    env = np.linspace(1, 0.01, n)
    audio[start:end] += sig * env * volume


def _add_kick(audio, sr, start_sec, volume, *, punch: float = 1.0, seed: int = 0):
    """Style-aware kick: pitch-swept sine body + short click transient.

    ``punch`` scales the click transient and pitch drop so rock/funk kicks
    read harder than a pop/ballad thump.
    """
    kit = _ACTIVE_DRUM_KIT.get()
    if kit is not None:
        return kit.kick(audio, start_sec, volume, seed)
    start = int(start_sec * sr)
    if start >= len(audio) or volume <= 0:
        return
    dur = 0.11 + 0.03 * punch
    n = max(1, int(dur * sr))
    end = min(len(audio), start + n)
    n = end - start
    t = np.arange(n, dtype=np.float64) / sr
    # Pitch sweep from ~110Hz down to ~45Hz — harder punch drops faster.
    f_start = 90.0 + 40.0 * punch
    f_end = 45.0
    k = 22.0 + 14.0 * punch
    freq = f_end + (f_start - f_end) * np.exp(-k * t)
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    body = np.sin(phase)
    env = np.exp(-t * (26.0 + 8.0 * punch))
    sig = body * env
    # Click transient for attack definition.
    click_n = max(1, int(0.006 * sr))
    click_n = min(click_n, n)
    rng = np.random.default_rng(seed)
    click = rng.normal(0, 1, click_n) * np.linspace(1.0, 0.0, click_n)
    sig[:click_n] += click * 0.5 * punch
    audio[start:end] += sig * volume


def _add_snare(audio, sr, start_sec, volume, *, crack: float = 1.0, seed: int = 0):
    """Style-aware snare: noise burst + tonal shell. ``crack`` = brightness."""
    kit = _ACTIVE_DRUM_KIT.get()
    if kit is not None:
        return kit.snare(audio, start_sec, volume, seed)
    start = int(start_sec * sr)
    if start >= len(audio) or volume <= 0:
        return
    dur = 0.06 + 0.02 * crack
    n = max(1, int(dur * sr))
    end = min(len(audio), start + n)
    n = end - start
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, 1, n)
    # Tonal shell around 180-220Hz gives the snare a body/pitch.
    shell = np.sin(2.0 * np.pi * (190.0 + 30.0 * crack) * t)
    mix = (0.72 + 0.15 * crack) * noise + (0.28 - 0.1 * crack) * shell
    env = np.exp(-t * (34.0 - 8.0 * crack))
    audio[start:end] += mix * env * volume


def _add_ride(audio, sr, start_sec, volume, seed=0):
    """Jazz ride cymbal: pitched shimmer with a long, sizzling tail."""
    kit = _ACTIVE_DRUM_KIT.get()
    if kit is not None:
        return kit.ride(audio, start_sec, volume, seed)
    start = int(start_sec * sr)
    if start >= len(audio) or volume <= 0:
        return
    dur = 0.32
    n = max(1, int(dur * sr))
    end = min(len(audio), start + n)
    n = end - start
    t = np.arange(n, dtype=np.float64) / sr
    two_pi = 2.0 * np.pi
    # Inharmonic partials = metallic cymbal ping.
    ping = (
        np.sin(two_pi * 2400.0 * t)
        + 0.6 * np.sin(two_pi * 3700.0 * t)
        + 0.3 * np.sin(two_pi * 5600.0 * t)
    )
    rng = np.random.default_rng(seed)
    # Wash, not hiss: the sizzle is low-passed (~6 kHz) like a dark jazz ride.
    from scipy.signal import lfilter

    alpha = 1.0 - np.exp(-2.0 * np.pi * 6000.0 / sr)
    sizzle = lfilter([alpha], [1.0, alpha - 1.0], rng.normal(0, 1, n)) * 0.75
    env = np.exp(-t * 11.0)
    audio[start:end] += (ping * 0.6 + sizzle) * env * volume


def _coerce_chord_events(chords_or_events):
    events = []
    for idx, item in enumerate(chords_or_events or []):
        if isinstance(item, dict):
            chord = item.get("chord", "")
            section = item.get("section", "Practice Loop")
            bar_in_section = int(item.get("bar_in_section", idx))
            section_bars = int(item.get("section_bars", len(chords_or_events) or 1))
        else:
            chord = item
            section = "Practice Loop"
            bar_in_section = idx
            section_bars = len(chords_or_events) or 1
        events.append({
            "chord": chord,
            "section": section,
            "bar_in_section": bar_in_section,
            "section_bars": max(1, section_bars),
        })
    return events


def _section_role(section_name):
    """Arrangement role of a section label (exact names, then controlled synonyms)."""
    return _sa.section_role(section_name)


def _section_intensity(section_name, style):
    role = _section_role(section_name)
    base = {
        "intro": 0.68,
        "verse": 0.78,
        "pre": 0.95,
        "chorus": 1.18,
        "bridge": 1.02,
        "solo": 1.08,
        "outro": 0.82,
        "neutral": 0.92,
    }.get(role, 0.92)
    if style == "Ballad":
        base *= 0.78
    elif style == "Blues groove":
        base *= 0.94
    elif style in ("Rock groove", "Funk groove") and role == "chorus":
        base *= 1.08
    return base


def _style_drum_character(style: str) -> dict[str, Any]:
    """Per-style kit voicing — exaggerated for obvious identity (Phase 2C)."""
    base: dict[str, Any] = {
        "kick_punch": 1.0,
        "snare_crack": 1.0,
        "hat_tone": 0.0,
        "hat_vol_mul": 1.0,
        "snare_vol_mul": 1.0,
        "kick_vol_mul": 1.0,
        "use_ride": False,
        "ride_vol_mul": 1.0,
        "cross_stick_vol_mul": 1.0,
        "suppress_snare": False,
        "suppress_hats": False,
        "ghost_vol_mul": 1.0,
    }
    if style == "Rock groove":
        base.update(
            kick_punch=1.85,
            snare_crack=1.55,
            snare_vol_mul=1.65,
            kick_vol_mul=1.55,
            hat_vol_mul=1.2,
            ghost_vol_mul=1.4,
        )
    elif style == "Funk groove":
        base.update(
            kick_punch=1.45,
            snare_crack=1.35,
            hat_tone=0.2,
            hat_vol_mul=1.2,
            snare_vol_mul=1.15,
            # Ghosts sit about a quarter of the backbeat (felt, not heard as hits).
            ghost_vol_mul=0.75,
        )
    elif style == "Jazz swing":
        base.update(
            kick_punch=0.45,
            snare_crack=0.45,
            snare_vol_mul=0.35,
            kick_vol_mul=0.45,
            use_ride=True,
            ride_vol_mul=5.5,
            suppress_snare=True,
        )
    elif style == "Bossa nova":
        base.update(
            kick_punch=0.55,
            snare_crack=0.4,
            hat_vol_mul=0.0,
            cross_stick_vol_mul=2.8,
            kick_vol_mul=0.55,
            suppress_snare=True,
            suppress_hats=True,
        )
    elif style == _lg.SAMBA:
        # Surdo-like kick (soft, round), shaker on the closed hat, partido alto on the rim.
        base.update(kick_punch=0.6, snare_crack=0.4, kick_vol_mul=0.62, hat_vol_mul=0.75, hat_tone=0.05,
                    cross_stick_vol_mul=1.9, suppress_snare=True)
    elif style == _lg.LATIN_JAZZ:
        # Cascara on the closed hat (the timbale shell), clave on the cross-stick, a light tumbao kick.
        base.update(kick_punch=0.55, snare_crack=0.4, kick_vol_mul=0.6, hat_vol_mul=1.05, hat_tone=0.1,
                    cross_stick_vol_mul=2.2, suppress_snare=True)
    elif style == "Blues groove":
        base.update(
            kick_punch=0.95,
            snare_crack=0.9,
            hat_tone=0.12,
            use_ride=True,
            ride_vol_mul=3.2,
            hat_vol_mul=0.85,
            ghost_vol_mul=1.3,
        )
    elif style in ("Pop groove", "Pop"):
        base.update(kick_punch=0.95, snare_crack=0.92, hat_vol_mul=0.9, snare_vol_mul=0.88)
    return base


def _style_arrangement_character(style: str) -> dict[str, float]:
    """Per-style bass/comp level and duration — arrangement feel, not timbre only."""
    base = {"bass_vol_mul": 1.0, "comp_vol_mul": 1.0, "bass_dur_mul": 1.0}
    if style in ("Pop groove", "Pop"):
        base.update(bass_vol_mul=0.82, comp_vol_mul=0.72, bass_dur_mul=0.55)
    elif style == "Rock groove":
        base.update(bass_vol_mul=1.35, comp_vol_mul=1.45, bass_dur_mul=0.38)
    elif style == "Jazz swing":
        base.update(bass_vol_mul=1.25, comp_vol_mul=0.50, bass_dur_mul=0.82)
    elif style == "Bossa nova":
        base.update(bass_vol_mul=1.1, comp_vol_mul=0.78, bass_dur_mul=0.62)
    elif style == _lg.SAMBA:
        base.update(bass_vol_mul=1.15, comp_vol_mul=0.80, bass_dur_mul=0.5)
    elif style == _lg.LATIN_JAZZ:
        base.update(bass_vol_mul=1.15, comp_vol_mul=0.82, bass_dur_mul=0.8)
    elif style == "Funk groove":
        base.update(bass_vol_mul=1.2, comp_vol_mul=1.55, bass_dur_mul=0.22)
    elif style == "Blues groove":
        base.update(bass_vol_mul=1.15, comp_vol_mul=1.12, bass_dur_mul=0.68)
    return base


def _is_section_edge(event, next_event):
    return bool(next_event and next_event.get("section") != event.get("section"))


# ---------------------------------------------------------------------------
# Arrangement intelligence
#
# Up until now the synth treated every bar as standalone: ``role`` and
# ``intensity`` came from the section name and that was that. A real
# arrangement evolves *across* a song — the second chorus is bigger
# than the first, the bar after a bridge breakdown lifts back in,
# pre-choruses ramp into the drop, the outro fades out. The
# ``ArrangementContext`` is the small cache the synth builds once
# before the per-bar render loop so every per-bar decision (intensity
# multiplier, fill choice, anticipation, fade) can ask "where am I in
# the song?" rather than "what does my section name say?".
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ArrangementContext:
    """Per-render arrangement memory.

    Attributes
    ----------
    chorus_index_for_event:
        For each event index, the 1-based chorus-pass number. ``0``
        for non-chorus bars. Lets the synth know "this is the second
        chorus" / "this is the final chorus".
    total_choruses:
        How many distinct chorus passes are in the rendered chord
        list. Used to identify the *final* chorus for a lift.
    section_phrase_pos:
        For each event, ``bar_in_section / max(1, section_bars - 1)``
        clamped to ``[0, 1]``. Drives phrase-level dynamic curves so
        the section gently builds toward its end.
    bridge_recovery:
        Set of event indices where the *previous* event's section had
        ``role == "bridge"`` and this bar does not. Used to drop a
        crash + lift on the breakdown-recovery downbeat.
    is_final_section_bar:
        True when this is the last bar of the song (used by outro
        fade and final-fill logic).
    is_song_last_bar:
        Convenience: integer index of the very last bar in the
        rendered chord list. Equal to ``len(chord_list) - 1``.
    final_chorus_first_bar:
        Integer index of the first bar of the final chorus, or
        ``None`` if there are no choruses. Lets the fill engine put a
        bigger transition fill into the final chorus.
    """

    chorus_index_for_event: tuple[int, ...] = field(default_factory=tuple)
    total_choruses: int = 0
    section_phrase_pos: tuple[float, ...] = field(default_factory=tuple)
    bridge_recovery: frozenset[int] = field(default_factory=frozenset)
    is_song_last_bar: int = 0
    final_chorus_first_bar: int | None = None

    def chorus_pass_at(self, idx: int) -> int:
        if 0 <= idx < len(self.chorus_index_for_event):
            return int(self.chorus_index_for_event[idx])
        return 0

    def is_final_chorus_event(self, idx: int) -> bool:
        return (
            self.total_choruses > 0
            and self.chorus_pass_at(idx) == self.total_choruses
        )

    def phrase_pos(self, idx: int) -> float:
        if 0 <= idx < len(self.section_phrase_pos):
            return float(self.section_phrase_pos[idx])
        return 0.0


def _build_arrangement_context(chord_list: list[dict]) -> ArrangementContext:
    """Pre-compute arrangement metadata for the rendered chord list."""
    if not chord_list:
        return ArrangementContext()

    # ------ Chorus pass numbering ------
    # Walk the events; every time we *enter* a new chorus section
    # (role == "chorus" and previous event was not in the same chorus
    # section) we increment the chorus counter. All bars inside that
    # section share the chorus index. Events that aren't chorus get
    # chorus_index = 0.
    chorus_index_for_event: list[int] = [0] * len(chord_list)
    chorus_pass = 0
    last_chorus_section: str | None = None
    final_chorus_first_bar: int | None = None
    for idx, event in enumerate(chord_list):
        section = str(event.get("section") or "")
        role = _section_role(section)
        if role == "chorus":
            if section != last_chorus_section:
                chorus_pass += 1
                last_chorus_section = section
            chorus_index_for_event[idx] = chorus_pass
        else:
            # Reset the "current chorus section" tracker so the next
            # chorus block (even one with the same name) counts as a
            # new pass. This is what makes "Chorus 1" → "Verse 2" →
            # "Chorus 1" still register as two distinct chorus passes.
            last_chorus_section = None
    total_choruses = chorus_pass
    if total_choruses > 0:
        for idx, pass_no in enumerate(chorus_index_for_event):
            if pass_no == total_choruses:
                final_chorus_first_bar = idx
                break

    # ------ Phrase position within section ------
    section_phrase_pos: list[float] = []
    for event in chord_list:
        bar_in_section = float(event.get("bar_in_section", 0) or 0)
        section_bars = max(1.0, float(event.get("section_bars", 1) or 1))
        denom = max(1.0, section_bars - 1.0)
        ratio = max(0.0, min(1.0, bar_in_section / denom))
        section_phrase_pos.append(ratio)

    # ------ Bridge recovery ------
    bridge_recovery: set[int] = set()
    for idx in range(1, len(chord_list)):
        prev_role = _section_role(chord_list[idx - 1].get("section") or "")
        cur_role = _section_role(chord_list[idx].get("section") or "")
        if prev_role == "bridge" and cur_role != "bridge":
            bridge_recovery.add(idx)

    return ArrangementContext(
        chorus_index_for_event=tuple(chorus_index_for_event),
        total_choruses=total_choruses,
        section_phrase_pos=tuple(section_phrase_pos),
        bridge_recovery=frozenset(bridge_recovery),
        is_song_last_bar=len(chord_list) - 1,
        final_chorus_first_bar=final_chorus_first_bar,
    )


def _arrangement_intensity_overlay(
    idx: int,
    role: str,
    arr_ctx: ArrangementContext,
) -> float:
    """Multiplier (~0.88..1.18) on top of base section intensity.

    Combines four "where am I in the arrangement?" signals:

    1. **Final chorus lift** — last chorus is +10% over earlier ones,
       so the climax actually feels like a climax.
    2. **Phrase position curve** — gentle build across the section
       (0.96 at bar 1 → 1.04 at last bar) so each section breathes.
       Slightly stronger curve for pre-choruses (0.92 → 1.06) which
       are *meant* to feel like a ramp into the drop.
    3. **Bridge recovery** — first bar after a bridge gets +8% so
       the breakdown→band-back feels intentional, not a continuation.
    4. **Repeated chorus growth** — every chorus pass after the first
       gains +3% (capped at +9%) so even non-final repeats feel
       slightly fuller than the first one.
    """
    mul = 1.0

    if role == "pre":
        # Stronger ramp on pre-choruses (they exist to lift).
        mul *= 0.92 + 0.14 * arr_ctx.phrase_pos(idx)
    else:
        # Subtle phrase-shape ramp for everything else: -4% at bar 1,
        # +4% at last bar of the section.
        mul *= 0.96 + 0.08 * arr_ctx.phrase_pos(idx)

    if role == "chorus":
        chorus_pass = arr_ctx.chorus_pass_at(idx)
        if chorus_pass > 1:
            growth = min(0.09, 0.03 * (chorus_pass - 1))
            mul *= 1.0 + growth
        if arr_ctx.is_final_chorus_event(idx):
            mul *= 1.10  # final chorus = climax

    if idx in arr_ctx.bridge_recovery:
        mul *= 1.08

    return mul


BASS_ROOT_LOW = 36  # C2: bass roots sit in C2 .. B2 and the line climbs from there (upright / electric bass)


def _bass_register(midi_num, near=None):
    """Pitch class of ``midi_num`` in the bass register (C2 .. B2), or the octave nearest ``near``."""
    m = BASS_ROOT_LOW + ((int(midi_num) - BASS_ROOT_LOW) % 12)
    if near is not None:
        while m - near > 6:
            m -= 12
        while near - m > 6:
            m += 12
    return m


def _bass_motion_pitch(chord, next_chord, style, slot_index, slot_count, *, beat=None, pulses_per_bar=None):
    notes = chord_notes(chord)
    root = _bass_register(bass_note(chord))
    # The chord's own root in the bass octave (equal to ``root`` unless a slash bass), so the
    # 3rd / 5th sit next to the root instead of an octave below it (no C#3 -> E2 -> G2 leaps).
    chord_root = root - ((root - notes[0]) % 12)
    third = chord_root + (notes[1] - notes[0]) if len(notes) > 1 else chord_root + 4
    fifth = chord_root + (notes[2] - notes[0]) if len(notes) > 2 else chord_root + 7

    # A half-step approach belongs on the last beat before the change; on an earlier hit
    # (beat 3 of a two-hit bar) it would sustain a non-chord tone under the current chord.
    on_last_beat = beat is None or pulses_per_bar is None or float(beat) >= float(pulses_per_bar) - 1.0
    # Dev: only where the last hit is a short one (>= 4 hits a bar); in a two-hit bar the approach
    # note would sustain under the current chord for half the bar.
    if next_chord and slot_index == slot_count - 1 and slot_count >= 4 and on_last_beat:
        # Approach the octave the next downbeat is actually played in (roots sit in C2 .. B2):
        # aiming near this bar's root put the approach an 11th away from the note it leads to.
        target = _bass_register(bass_note(next_chord))
        if target % 12 == root % 12:
            # Same root next bar: walk to the 5th (below, when the line is already up high).
            return fifth - 12 if (root - BASS_ROOT_LOW) >= 7 else fifth
        return target - 1 if target > root else target + 1

    if style == "Jazz swing":
        # Walking quarters (the approach into the next chord is the last-beat rule above).
        # From a low root walk up (root, 3rd, 5th, chromatic step); from a high root walk down
        # (root, b7 / 6th below, 5th below, chromatic step) so the line stays in the bass range.
        if (root - BASS_ROOT_LOW) >= 7:
            low7 = chord_root + ((notes[3] - notes[0]) if len(notes) >= 4 else 10) - 12
            low5 = fifth - 12
            line = [root, low7, low5, low5 - 1 if slot_index % 2 else low5 + 1]
        else:
            chrom = fifth - 1 if slot_index % 2 else third + 1
            line = [root, third, fifth, chrom]
    elif style == "Bossa nova":
        line = [root, fifth, root + 7, fifth, root, root + 7]
    elif style == "Funk groove":
        chrom_up = root + 1
        line = [root, chrom_up, root, fifth, root + 12, third, fifth, chrom_up]
    elif style == "Rock groove":
        line = [root, root, fifth, fifth, root + 12, root, fifth, root + 12]
    elif style == "Blues groove":
        # Root - 5th - 7th: the 7th is the chord's own (b7 or major 7th), its 6th / bb7 on a 6 or dim7 chord
        # (Fm6 -> D), else the blues b7. It used to be ``fifth - 2``, the 4th: on beat 3 of every bar the bass
        # sounded the root of the chord a 4th up -- the next chord in a blues -- half a bar before the change.
        intervals = {(n - notes[0]) % 12 for n in notes[1:]}
        seventh = next((i for i in (10, 11, 9) if i in intervals), 10)
        flat7 = chord_root + seventh
        line = [root, fifth, flat7, root, root + 12, fifth, flat7]
    elif style == "Ballad":
        line = [root, fifth]
    elif style in ("Pop groove", "Pop"):
        line = [root, fifth]
    else:
        line = [root, fifth, root + 12, fifth]
    return int(line[slot_index % len(line)])


# Bossa nova bass (upright / acoustic bass guitar) lives in E1 .. C3 and is voice-led: each
# note takes the octave nearest the previous one, pulled gently back toward C2.
BOSSA_BASS_LOW = 28
BOSSA_BASS_HIGH = 48
_BOSSA_BASS_CENTER = 36


def _bass_fifth_interval(chord) -> int:
    """Semitones from the root to the fifth the chord actually has: b5, #5 or a perfect 5th."""
    low = _canonical_suffix(split_chord(_chord_head(chord))[1]).lower()
    if "alt" in low or "#5" in low or "+5" in low or low.startswith("aug"):
        return 8
    if "b5" in low or "dim" in low:
        return 6
    return 7


def _bossa_bass_pcs(chord) -> tuple[int, int]:
    """Pitch classes for (beat 1, beat 3) of a chord.

    Beat 1 is the written bass, so an inversion starts on its slash note. Beat 3 is the
    chord's own fifth in root position; with the 3rd in the bass it is the fifth, with the
    fifth in the bass it is the root, and over a 7th or a pedal (non-chord) bass it stays
    on the written note so the line the chart asks for is not covered up.
    """
    notes = chord_notes(chord)
    root = notes[0] % 12
    bass = bass_note(chord) % 12
    fifth = (root + _bass_fifth_interval(chord)) % 12
    if bass == root:
        return bass, fifth
    third = notes[1] % 12 if len(notes) > 1 else (root + 4) % 12
    if bass == third:
        return bass, fifth
    if bass == fifth:
        return bass, root
    return bass, bass


def _bossa_bass_pitch(pc, near, toward_pc=None) -> int:
    """``pc`` in E1 .. C3, in the octave nearest ``near`` (C2 when there is no previous note).

    ``toward_pc`` (the next chord's bass) also counts, so beat 3 does not drop to the low
    fifth only to leap a 9th up into the next bar.
    """
    ref = _BOSSA_BASS_CENTER if near is None else near
    cands = [m for m in range(BOSSA_BASS_LOW, BOSSA_BASS_HIGH + 1) if m % 12 == pc % 12]
    ahead = [m for m in range(BOSSA_BASS_LOW, BOSSA_BASS_HIGH + 1) if toward_pc is not None and m % 12 == toward_pc % 12]

    def cost(m):
        step_on = 0.5 * min(abs(a - m) for a in ahead) if ahead else 0.0
        return (abs(m - ref) + 0.35 * abs(m - _BOSSA_BASS_CENTER) + step_on, m)

    return min(cands, key=cost)


def _bossa_bass_approach(target, prev, kind, chord) -> int:
    """A short note on the last eighth that leads into ``target`` (the next downbeat)."""
    if kind == "chromatic":
        options = [target - 1, target + 1]
    elif kind == "fifth":
        options = [target + 7, target - 5]
    else:
        # Step into a held chord: its 7th below (b7 on dominant / minor chords), or the 9th.
        notes = chord_notes(chord)
        minorish = len(notes) > 1 and (notes[1] - notes[0]) == 3
        flat7 = len(notes) > 3 and (notes[3] - notes[0]) == 10
        options = [target - (2 if minorish or flat7 else 1), target + 2]
    options = [m for m in options if BOSSA_BASS_LOW <= m <= BOSSA_BASS_HIGH] or [target]
    return min(options, key=lambda m: (abs(m - prev), m))


def _bossa_next_head(next_chord) -> str | None:
    """First sounding chord of the next bar, or None when it is tacet or a stop-time hit."""
    if not next_chord or _sub_is_hit_token(next_chord) or is_no_chord_token(next_chord):
        return None
    subs = _sub_parse_subdivisions(next_chord)
    head = subs[0].chord if subs else ""
    return None if not head or is_no_chord_token(head) else head


def _bossa_bass_bar(chord, next_chord, pulses_per_bar, state, rng, *, density=1.0, phrase_end=False):
    """One bar of bossa nova bass as ``(beat, beats, midi, accent)`` notes.

    Two-feel anchored on 1 and 3 (written bass, then its fifth), with the surdo pickups on
    the "and" of 2 (anticipating beat 3) and the "and" of 4 (anticipating the next bar, or a
    chromatic / fifth / scale-step approach into it). The pickups come and go with
    ``density`` and ``rng`` so bars are not copies of each other. Every chord change in a
    subdivided bar gets its own bass note on the beat it starts. ``state`` carries the
    previous note and the planned next downbeat across bars, so approaches land on the
    octave that is actually played.
    """
    segs = _sub_parse_subdivisions(chord, beats_per_bar=pulses_per_bar)
    p_mid = min(0.95, 0.25 + 0.6 * density)
    p_end = min(0.95, 0.35 + 0.6 * density)
    hits: list[list] = []
    rests: list[float] = []
    cursor = 0.0
    for i, seg in enumerate(segs):
        start, end = cursor, cursor + float(seg.weight)
        cursor = end
        if is_no_chord_token(seg.chord):
            state["planned"] = None
            rests.append(start)
            continue
        pushed = False
        if i + 1 < len(segs):
            nxt = None if is_no_chord_token(segs[i + 1].chord) else segs[i + 1].chord
            pushed = bool(segs[i + 1].push)
        else:
            nxt = _bossa_next_head(next_chord)
        bass_pc, alt_pc = _bossa_bass_pcs(seg.chord)
        planned = state.get("planned")
        down = planned if planned is not None and planned % 12 == bass_pc else _bossa_bass_pitch(bass_pc, state.get("prev"))
        state["planned"] = None
        hits.append([start, down, 1.0])
        last = down
        if end - start >= 3.0:
            three = _bossa_bass_pitch(alt_pc, down, _bossa_bass_pcs(nxt)[0] if nxt is not None else None)
            if rng.random() < p_mid:
                hits.append([start + 1.5, three, 0.72])
            hits.append([start + 2.0, three, 0.9])
            last = three
        if nxt is not None and end - start >= 1.5:
            nxt_pc = _bossa_bass_pcs(nxt)[0]
            target = _bossa_bass_pitch(nxt_pc, last)
            state["planned"] = target
            p = max(p_end, 0.9) if phrase_end and i == len(segs) - 1 else p_end
            if pushed or rng.random() < p:
                pick = rng.random()
                if pushed:
                    kind = "anticipate"  # lands with the comp's push attack
                elif nxt_pc == bass_pc:
                    kind = "step" if pick < 0.3 else "anticipate"
                elif pick < 0.55:
                    kind = "anticipate"
                elif pick < 0.85:
                    kind = "chromatic"
                else:
                    kind = "fifth"
                pitch = target if kind == "anticipate" else _bossa_bass_approach(target, last, kind, nxt)
                hits.append([end - 0.5, pitch, 0.7])
                last = pitch
        state["prev"] = last
    hits.sort(key=lambda h: h[0])
    notes = []
    for j, (beat, midi, accent) in enumerate(hits):
        until = hits[j + 1][0] if j + 1 < len(hits) else float(pulses_per_bar)
        until = min([until] + [r for r in rests if r > beat])
        notes.append((beat, until - beat, int(midi), accent))
    return notes


def _latin_chord(chord, beat):
    """The chord sounding at ``beat`` of a 4/4 bar (None on N.C.)."""
    c = _sub_chord_at_beat(chord, beat, beats_per_bar=4)
    return None if not c or is_no_chord_token(c) else c


def _fifth_below(root_midi: int, fifth_pc: int) -> int:
    """The chord's fifth under its root (a surdo / tumbao low fifth), or above when that is out of range."""
    below = root_midi - ((root_midi - fifth_pc) % 12 or 12)
    return below if below >= BOSSA_BASS_LOW else below + 12


def _samba_bass_bar(chord, next_chord, state, rng, *, bar_index=0, density=1.0, figure=""):
    """One bar of samba bass, surdo-style, as ``(beat, beats, midi, accent)`` notes.

    The 4/4 bar is two 2/4 samba bars. Each half: a short root on its "1", an optional pickup on the "a"
    and the long, accented low fifth on its "2" -- the surdo's open stroke. A half takes the chord
    sounding at its start, so a two-chord bar changes on beat 3.
    """
    notes = []
    p_pick = min(0.95, 0.45 + 0.5 * density)
    for h in (0.0, 2.0):
        c = _latin_chord(chord, h)
        if c is None:
            continue
        root_pc, alt_pc = _bossa_bass_pcs(c)
        root = _bossa_bass_pitch(root_pc, state.get("prev"))
        low5 = _fifth_below(root, alt_pc) if alt_pc != root_pc else root
        notes.append((h, 0.7, root, 0.8))
        # The arrangement plan's figure: "two" = root and low fifth only (under a light bateria); "busy" = the pickup
        # every time and a chromatic approach into the next half's root (with the full bateria).
        pick = rng.random() < p_pick
        if figure == "two":
            pick = False
        elif figure == "busy":
            pick = True
        if pick:
            notes.append((h + 0.75, 0.22, low5, 0.5))
        if figure == "busy":
            notes.append((h + 1.0, 0.68, low5, 1.0))
            nxt = _latin_chord(chord, h + 2.0) if h == 0.0 else (_bossa_next_head(next_chord) if next_chord else None)
            if nxt is not None:
                tgt = _bossa_bass_pitch(_bossa_bass_pcs(nxt)[0], root)
                notes.append((h + 1.75, 0.22, tgt - 1 if tgt - 1 != low5 else tgt + 1, 0.6))
        else:
            notes.append((h + 1.0, 0.92, low5, 1.0))
        state["prev"] = root
    return notes


def _tumbao_bass_bar(chord, next_chord, state, rng, *, bar_index=0, density=1.0):
    """One bar of Afro-Cuban tumbao bass as ``(beat, beats, midi, accent)`` notes.

    The "and" of 2 anticipates beat 3 (the fifth of the chord there, or the root when the chord changes
    on 3); beat 4 anticipates the next bar's root and is tied over the bar line, so beat 1 is left open.
    A bar whose downbeat no tie covers (the first bar, after N.C. or a stop) plays its root on 1.
    """
    notes = []
    head = _latin_chord(chord, 0.0)
    if head is not None:
        head_pc = _bossa_bass_pcs(head)[0]
        covered = state.get("tie_bar") == bar_index and state.get("tie_pc") == head_pc
        if not covered:
            root = _bossa_bass_pitch(head_pc, state.get("prev"))
            notes.append((0.0, 1.4, root, 0.9))
            state["prev"] = root
    state["tie_bar"] = state["tie_pc"] = None
    mid = _latin_chord(chord, 2.0)
    if mid is not None:
        mid_root_pc, mid_alt_pc = _bossa_bass_pcs(mid)
        changes = head is None or _bossa_bass_pcs(head)[0] != mid_root_pc
        if changes:
            pitch = _bossa_bass_pitch(mid_root_pc, state.get("prev"))
        else:
            prev = state.get("prev") if state.get("prev") is not None else _bossa_bass_pitch(mid_root_pc, None)
            pitch = _fifth_below(prev, mid_alt_pc) if mid_alt_pc != mid_root_pc else prev
        notes.append((1.5, 1.5, pitch, 0.85))
        state["prev"] = pitch
    nxt = _bossa_next_head(next_chord)
    if nxt is not None:
        nxt_pc = _bossa_bass_pcs(nxt)[0]
        pitch = _bossa_bass_pitch(nxt_pc, state.get("prev"))
        notes.append((3.0, 1.9, pitch, 1.0))  # rings through the next downbeat
        state.update(prev=pitch, tie_bar=bar_index + 1, tie_pc=nxt_pc)
    elif mid is not None:
        notes[-1] = (1.5, 2.4, notes[-1][2], notes[-1][3])  # nothing to anticipate: hold to the end
    return notes


# Jazz upright: a walking line in E1 .. D3, each note in the octave nearest the last.
JAZZ_BASS_LOW = 28
JAZZ_BASS_HIGH = 50
_JAZZ_BASS_CENTER = 38
_JAZZ_ACCENTS = (1.0, 0.86, 0.95, 0.86)
UPRIGHT_GAIN = 1.5


def _walk_pitch(pc: int, near: int | None) -> int:
    """``pc`` in the walking range, in the octave nearest ``near``, leaning toward the centre."""
    ref = _JAZZ_BASS_CENTER if near is None else near
    cands = [m for m in range(JAZZ_BASS_LOW, JAZZ_BASS_HIGH + 1) if m % 12 == pc % 12]
    return min(cands, key=lambda m: (abs(m - ref) + 0.25 * abs(m - _JAZZ_BASS_CENTER), m))


def _walk_chord_tones(chord: str) -> list[int]:
    """Pitch classes of the chord's root, 3rd, 5th and 7th (or 6th) as written."""
    notes = chord_notes(chord)
    return [n % 12 for n in notes[:4]] or [bass_note(chord) % 12]


def _walk_scale(chord: str) -> set[int]:
    """Chord tones plus the plain steps between them, for passing notes on weak beats."""
    notes = chord_notes(chord)
    if not notes:
        return set()
    root = notes[0] % 12
    fifth = (notes[2] - notes[0]) % 12 if len(notes) > 2 else 7
    # 9th, 11th and a 6th that fits the 5th (the flat 6th over an altered 5th).
    steps = {2, 5, 9 if fifth == 7 else 8}
    return {(root + i) % 12 for i in steps} | set(_walk_chord_tones(chord))


def _walk_approach(target: int, prev: int, next_chord: str, rng) -> int:
    """The note before a chord change: a half step, the next chord's 5th, or a whole step."""
    pick = rng.random()
    next_fifth = _bass_fifth_interval(next_chord)
    if pick < 0.58:
        options = [target - 1, target + 1]
    elif pick < 0.80:
        options = [target + next_fifth, target + next_fifth - 12]
    else:
        options = [target - 2, target + 2]
    options = [m for m in options if JAZZ_BASS_LOW <= m <= JAZZ_BASS_HIGH and m != prev]
    if not options:
        options = [m for m in (target - 1, target + 1) if JAZZ_BASS_LOW <= m <= JAZZ_BASS_HIGH] or [target]
    return min(options, key=lambda m: (abs(m - prev), m))


def _walk_passing(prev: int, target: int, left: int, chord: str, *, strong: bool, last: int | None, rng) -> int:
    """A note between the chord's first note and the next target: chord tones on strong beats."""
    tones = set(_walk_chord_tones(chord))
    pool = tones if strong else _walk_scale(chord)
    cands = [m for m in range(max(JAZZ_BASS_LOW, prev - 7), min(JAZZ_BASS_HIGH, prev + 7) + 1) if m % 12 in pool]

    def cost(m: int) -> float:
        return (
            0.45 * abs(m - prev)
            + 0.30 * abs(abs(m - target) - 2.5 * left)
            + 0.06 * abs(m - _JAZZ_BASS_CENTER)
            + (5.0 if m == prev else 0.0)
            + (1.5 if last is not None and m == last else 0.0)
            + (0.0 if m % 12 in tones else 0.6)
            + 2.2 * float(rng.random())
        )

    return min(cands, key=cost) if cands else prev


def _jazz_walk_bar(chord, next_chord, pulses_per_bar, state, rng, *, phrase_start=False, phrase_end=False):
    """One bar of walking bass as ``(beat, beats, midi, accent)`` notes.

    Every chord starts on its written bass (a long-held chord may start on its 3rd or 5th
    from its second bar, but never at the head of a phrase). The beat before a change leads
    into the next chord; strong beats between are chord tones and weak ones may step through
    the scale. An occasional swung skip adds a ghost note. ``state`` carries the last notes
    and the planned next downbeat across bars.
    """
    segs = _sounding_segments(chord, pulses_per_bar)
    hits: list[list] = []
    rests = [a for a, _b, c in segs if c is None]
    for i, (start, end, seg_chord) in enumerate(segs):
        if seg_chord is None:
            state["planned"] = None
            continue
        nxt = segs[i + 1][2] if i + 1 < len(segs) else _bossa_next_head(next_chord)
        beats = [start] + [float(b) for b in range(int(np.ceil(start + 1e-6)), int(np.ceil(end - 1e-6)))]
        first_pc = bass_note(seg_chord) % 12
        held_on = state.get("head") == seg_chord and "/" not in seg_chord
        tones = _walk_chord_tones(seg_chord)
        if held_on and i == 0 and not phrase_start and len(tones) > 2 and rng.random() < 0.35:
            first_pc = tones[1] if rng.random() < 0.5 else tones[2]
        planned = state.get("planned")
        down = planned if planned is not None and planned % 12 == first_pc else _walk_pitch(first_pc, state.get("prev"))
        state["planned"] = None
        state["head"] = seg_chord
        prev, last = down, state.get("prev")
        hits.append([start, down, _JAZZ_ACCENTS[int(start) % 4]])
        target = None
        if nxt is not None:
            target = _walk_pitch(bass_note(nxt) % 12, prev)
            state["planned"] = target
        for n, b in enumerate(beats[1:], start=1):
            if n == len(beats) - 1 and nxt is not None and nxt != seg_chord:
                m = _walk_approach(target, prev, nxt, rng)
            else:
                goal = target if target is not None else down
                m = _walk_passing(prev, goal, len(beats) - n, seg_chord, strong=int(b) % 2 == 0, last=last, rng=rng)
            hits.append([b, m, _JAZZ_ACCENTS[int(b) % 4]])
            last, prev = prev, m
        if pulses_per_bar == 4 and end - start >= 4.0 and rng.random() < (0.42 if phrase_end else 0.10):
            # A swung skip: the note on 2 or 4 picked quietly on the "and" before it.
            at = 3.0 if phrase_end or rng.random() < 0.5 else 1.0
            source = next((h for h in hits if abs(h[0] - at) < 1e-6), None)
            if source is not None:
                hits.append([at - 0.5, source[1], 0.5])
        state["prev"] = prev
    hits.sort(key=lambda h: h[0])
    notes = []
    for j, (beat, midi, accent) in enumerate(hits):
        until = hits[j + 1][0] if j + 1 < len(hits) else float(pulses_per_bar)
        until = min([until] + [r for r in rests if r > beat])
        notes.append((beat, until - beat, int(midi), float(accent) * (0.97 + 0.06 * float(rng.random()))))
    return notes


FUNK_BASS_MAX_NOTES = 9


def _funk_chord_tones(chord) -> tuple[int, int, int]:
    """(root, fifth, seventh-or-octave) of a chord in the bass register."""
    root = _bass_register(bass_note(chord))
    suffix = _canonical_suffix(split_chord(_chord_head(chord))[1]).lower()
    seventh = root + 10 if "7" in suffix and "maj7" not in suffix else root + 12
    return root, root + _bass_fifth_interval(chord), seventh


def _funk_sounding_starts(chord) -> list[tuple[int, str | None]]:
    """Where each chord of a 4/4 bar sounds, as ``(16th slot, chord or None for N.C.)``.

    A pushed chord (``"G:3.5|C:0.5p"``) sounds an 8th before its written start, where
    the comp's push attack plays it.
    """
    if not _sub_is_subdivided_bar(chord):
        return [(0, chord)]
    starts, cursor = [], 0.0
    for seg in _sub_parse_subdivisions(chord, beats_per_bar=4):
        at = max(0.0, cursor - 0.5) if seg.push and cursor > 0 else cursor
        starts.append((int(round(at * 4)), None if is_no_chord_token(seg.chord) else seg.chord))
        cursor += float(seg.weight)
    return starts


def _funk_chord_at(chord, beat: float) -> str:
    """The chord sounding at ``beat`` of a 4/4 funk bar ("N.C." in a tacet segment)."""
    slot = int(round(float(beat) * 4))
    sounding = [c for s0, c in _funk_sounding_starts(chord) if s0 <= slot]
    return (sounding[-1] if sounding else None) or "N.C."


def _funk_bass_bar(chord, next_chord, kick_beats, rng, *, density=1.0, phrase_end=False):
    """One 4/4 bar of funk bass as ``(beat, beats, midi, accent)`` notes, or ``None``.

    Each chord's root lands where the chord starts (the one, and a second chord's
    beat in a split bar); every kick gets a bass note on the same 16th (kick and
    bass are one instrument in a funk pocket); an octave (or minor-7th) pop answers
    on an off-beat; a syncopated fifth / seventh fills the back half; short, quiet
    dead notes lead into accented notes for the 16th feel; and a chromatic 16th on
    the "a" of 4 walks into a new root. The rest of the bar is rests -- the space is
    the groove. ``rng`` varies the choices bar to bar; ``density`` below 1 drops the
    dead notes and the extra syncopation first.

    A pushed chord (``"G:3.5|C:0.5p"``) lands an 8th before its written start, where
    the comp's push attack plays it, and owns the bar from there
    (:func:`_funk_sounding_starts`). An N.C. segment is silence: nothing starts inside
    it and nothing rings into it.
    """
    starts = _funk_sounding_starts(chord)
    if all(c is None for _s, c in starts):
        return []

    def owner(slot: int) -> str | None:
        return [c for s0, c in starts if s0 <= slot][-1] if slot >= starts[0][0] else None

    def tones(slot: int) -> tuple[int, int, int]:
        return _funk_chord_tones(owner(slot))

    # slot (16th of the bar) -> [midi, accent, wanted length in 16ths]
    notes: dict[int, list] = {}

    def put(slot: int, midi: int, accent: float, want: float, *, replace: bool = True) -> None:
        if owner(slot) is not None and (replace or slot not in notes):
            notes[slot] = [midi, accent, want]

    for s0, c in starts:
        if c is not None and 0 <= s0 < 16:
            notes[s0] = [tones(s0)[0], 1.0 if s0 == 0 else 0.95, 3.0]
    for k in sorted({int(round(float(b) * 4)) for b in kick_beats}):
        if 0 < k < 15 and k not in notes and owner(k) is not None:
            root, fifth, _sev = tones(k)
            put(k, fifth if k >= 8 and rng.random() < 0.4 else root, 0.85, 1.5)
    pop = next((s for s in rng.permutation([6, 7, 14]) if s not in notes and owner(int(s)) is not None), None)
    if pop is not None:
        root, _f, seventh = tones(int(pop))
        put(int(pop), seventh if rng.random() < 0.3 else root + 12, 0.9, 1.0)
    if density >= 0.9:
        extra = next((s for s in rng.permutation([9, 11, 13])
                      if s not in notes and s - 1 not in notes and owner(int(s)) is not None), None)
        if extra is not None:
            _r, fifth, seventh = tones(int(extra))
            put(int(extra), fifth if rng.random() < 0.6 else seventh, 0.75, 1.0)
    if phrase_end and owner(12) is not None:
        root, _f, seventh = tones(12)
        for s, midi in ((12, root), (13, seventh), (14, root + 12)):
            if owner(s) == owner(12):
                put(s, midi, 0.8, 1.0, replace=False)
    nxt = _bossa_next_head(next_chord)
    if nxt is not None and owner(15) is not None and 15 not in {s0 for s0, _c in starts}:
        root = tones(15)[0]
        target = _bass_register(bass_note(nxt), near=root)
        if target % 12 != root % 12:
            notes[15] = [target - 1 if target > root else target + 1, 0.7, 0.8]
    if density >= 0.75:
        dead = 0
        for s in sorted(notes):
            if dead >= 2 or s < 2 or notes[s][1] < 0.8:
                continue
            if s - 1 not in notes and owner(s - 1) is not None and rng.random() < 0.6:
                notes[s - 1] = [tones(s - 1)[0], 0.35, 0.4]
                dead += 1
    # Over the cap: drop the quietest (dead notes, then fills) -- never a chord's root.
    anchors = {s0 for s0, _c in starts}
    while len(notes) > FUNK_BASS_MAX_NOTES:
        drop = min((s for s in notes if s not in anchors), key=lambda s: (notes[s][1], -s))
        notes.pop(drop)
    slots = sorted(notes)
    silences = [s0 for s0, c in starts if c is None]
    out = []
    for i, s in enumerate(slots):
        midi, accent, want = notes[s]
        until = min([slots[i + 1] if i + 1 < len(slots) else 16] + [q for q in silences if q > s])
        length = max(0.3, min(want, until - s - 0.15))
        out.append((s / 4.0, length / 4.0, int(midi), float(accent)))
    return out


def _sounding_segments(chord, pulses_per_bar: int) -> list[tuple[float, float, str | None]]:
    """``(start beat, end beat, chord or None for N.C.)`` for each chord of a bar.

    A pushed chord starts an 8th before its written start, where the comp's push
    attack plays it (as in :func:`_funk_sounding_starts`).
    """
    if not _sub_is_subdivided_bar(chord):
        return [(0.0, float(pulses_per_bar), None if is_no_chord_token(chord) else chord)]
    segs: list[list] = []
    cursor = 0.0
    for seg in _sub_parse_subdivisions(chord, beats_per_bar=pulses_per_bar):
        at = max(0.0, cursor - 0.5) if seg.push and cursor > 0 else cursor
        segs.append([at, 0.0, None if is_no_chord_token(seg.chord) else seg.chord])
        cursor += float(seg.weight)
    for i, seg in enumerate(segs):
        seg[1] = segs[i + 1][0] if i + 1 < len(segs) else float(pulses_per_bar)
    return [(a, b, c) for a, b, c in segs if b > a]


def _texture_bass_bar(chord, mode: str, pulses_per_bar: int) -> list[tuple[float, float, int]]:
    """A section texture's bass as ``(beat, beats, midi)``.

    ``"roots"``: each chord's root, held through the chord. ``"half"``: a two-feel,
    the root then the fifth on beat 3 when the chord lasts that long.
    """
    hits: list[tuple[float, float, int]] = []
    for start, end, c in _sounding_segments(chord, pulses_per_bar):
        if c is None:
            continue
        root = _bass_register(bass_note(c))
        if mode == "half" and end - start > 2.0 + 1e-6:
            hits += [(start, start + 2.0, root), (start + 2.0, end, root + _bass_fifth_interval(c))]
        else:
            hits.append((start, end, root))
    return [(b, max(0.25, (e - b) - 0.08), int(m)) for b, e, m in hits]


def _voicing_for_comp(chord, level, style, beat_index=0):
    """Style-aware comping voicing.

    Voicing strategy by style (subject to ``level`` thinning):

    * Jazz swing  — rootless 3-7-9 / 7-3-5 shells (what a jazz pianist
      actually plays under the bass).
    * Bossa nova  — stacked-thirds upper structure (no doubled root,
      preserves João Gilberto-style chord clarity).
    * Funk groove — punchy upper structures (drop the root, push the
      9th / 13th up so the comp sits *on top of* the bass instead of
      colliding with it).
    * Ballad      — open, wider spacing in the lower octave so
      sustained chords don't cloud the vocal.
    * Pop/Rock    — block voicing (close-position triad/seventh)
      which is what the previous implementation produced. Kept as
      the default to avoid surprising existing arrangements.
    """
    notes = chord_notes(chord)
    if not notes:
        return []
    style_key = (style or "").lower()

    # Helper: rotate so that ``rotation`` becomes the bottom note
    # (mod len). Used for inversion variation across beats.
    def _rotate(seq, rotation):
        if not seq:
            return seq
        rotation = rotation % len(seq)
        rotated = list(seq[rotation:]) + [n + 12 for n in seq[:rotation]]
        return rotated

    if "jazz" in style_key and len(notes) >= 3:
        # Rootless shell: drop the root, lean on 3rd/7th.
        # ``chord_notes`` returns root, 3, 5, (7), so notes[1] is the
        # 3rd and notes[3] is the 7th when present.
        third = notes[1]
        seventh = notes[3] if len(notes) >= 4 else notes[2]
        root = notes[0]
        half_dim = (notes[1] - root) == 3 and len(notes) >= 3 and (notes[2] - root) == 6
        # Extensions are counted from the root: 9th = root + 14 (the 11th, root + 17, on a
        # half-diminished chord, whose natural 9th is not diatonic); 13th = root + 21, only
        # on dominant / major chords.
        ninth = root + (17 if half_dim else 14)
        thirteenth = root + 21 if (notes[1] - root) == 4 else None
        # Alternate between two classic shells to add motion across
        # beats: A-form (3-5-7-9) and B-form (7-9-3-5).
        if beat_index % 2 == 0:
            voicing = [third, seventh, ninth]
        else:
            voicing = [seventh, ninth, third + 12]
        if level == "Advanced" and thirteenth is not None:
            voicing.append(thirteenth)

    elif "bossa" in style_key and len(notes) >= 3:
        # Stacked thirds, no doubled root; rotate gently per beat for
        # the João Gilberto/Tom Jobim "thumb-and-fingers" feel.
        upper = [n + 12 for n in notes[1:4]] if len(notes) >= 4 else [n + 12 for n in notes[1:3]]
        if level == "Beginner":
            upper = upper[:2]
        voicing = _rotate(upper, beat_index)

    elif "funk" in style_key and len(notes) >= 3:
        # Drop root, push the 9th + 13th up. Keeps the comp in the
        # mid/upper register so it sits cleanly above a busy bass.
        upper = [notes[1], notes[2]]
        if len(notes) >= 4:
            upper.append(notes[3])
        ninth = notes[0] + 14
        thirteenth = notes[0] + 21
        if level == "Beginner":
            voicing = [n + 12 for n in upper[:2]]
        elif level == "Advanced":
            voicing = [n + 12 for n in upper] + [ninth + 12, thirteenth + 12]
        else:
            voicing = [n + 12 for n in upper] + [ninth + 12]

    elif "rock" in style_key and len(notes) >= 3:
        # Driving piano rock voicing: root, fifth and octave with the third on
        # top -- a bare power chord left a piano unable to say major or minor.
        voicing = [notes[0], notes[2], notes[1] + 12]
        if level != "Beginner":
            voicing.append(notes[0] + 12)
        if beat_index % 2 and len(notes) >= 4:
            voicing.append(notes[3])

    elif "blues" in style_key and len(notes) >= 3:
        seventh = notes[3] if len(notes) >= 4 else notes[2]
        if beat_index % 2 == 0:
            voicing = [notes[0], notes[1], seventh]
        else:
            voicing = [notes[1], seventh, notes[1] + 12]
        if level == "Advanced":
            voicing.append(notes[0] + 12)

    elif "ballad" in style_key and len(notes) >= 3:
        # Wider open voicing so sustained chords have air.
        voicing = [notes[0], notes[2]]
        if len(notes) >= 4:
            voicing.append(notes[3] + 12)
        voicing.append(notes[1] + 12)
        if level == "Beginner":
            voicing = voicing[:3]

    else:
        # Pop / Rock / unrecognised: previous block voicing,
        # preserved verbatim so existing arrangements stay stable.
        if level == "Advanced" and len(notes) > 4:
            voicing = [notes[0], notes[2], notes[3], notes[4]]
        elif level == "Beginner":
            voicing = notes[:3]
        else:
            voicing = notes[:4]
        if beat_index % 2 and len(voicing) >= 3:
            voicing = voicing[1:] + voicing[:1]

    octave = 12 if style != "Ballad" else 0
    return [n + octave for n in voicing]


COMP_REGISTER = (52, 79)  # E3 .. G5: piano comping range, clear of the bass and the soloist


def _voice_lead(voicing, prev, *, lo=COMP_REGISTER[0], hi=COMP_REGISTER[1]):
    """Same chord tones and shape, moved to the inversion / octave nearest the previous hit.

    Candidates are the voicing transposed by octaves and its inversions (bottom note up an
    octave); the one inside ``[lo, hi]`` with the least total movement from ``prev`` wins (with
    no ``prev``, the one centred in the band). Pitch classes never change.
    """
    if not voicing:
        return voicing
    base = sorted(int(n) for n in voicing)
    shapes = [base]
    cur = list(base)
    for _ in range(len(base) - 1):
        cur = sorted(cur[1:] + [cur[0] + 12])
        shapes.append(cur)
    cands = []
    for shape in shapes:
        for k in range(-4, 5):
            c = [n + 12 * k for n in shape]
            if c[0] >= lo and c[-1] <= hi:
                cands.append(c)
    if not cands:
        return voicing
    if prev:
        p = sorted(prev)

        def cost(c):
            n = min(len(c), len(p))
            return sum(abs(a - b) for a, b in zip(c[:n], p[:n])) + abs(c[-1] - p[-1]) * 0.5
    else:
        mid = (lo + hi) / 2.0

        def cost(c):
            return abs(sum(c) / len(c) - mid)
    return min(cands, key=cost)


def _groove_time(
    bar_start,
    beat,
    beat_len,
    style,
    *,
    swing: float = 0.0,
    pocket: float = 0.0,
):
    """Place a hit at ``bar_start + beat * beat_len`` with style feel.

    ``pocket`` is a per-style "where the band sits" offset in beats:

    * Negative -> ahead-of-the-beat / pushed (rock, funk).
    * Zero     -> tight quantized (modern pop).
    * Positive -> laid-back / behind-the-beat (R&B, neo-soul, hip-hop).

    Pocket only nudges off-beats so the kick/downbeat anchor doesn't
    drift — keeps the groove glued to the metronome while everything
    *around* the kick breathes.
    """
    t = bar_start + beat * beat_len
    is_offbeat = bool(beat % 1)
    if swing and is_offbeat:
        # Blues gets extra shuffle push on off-beats.
        swing_amt = swing * (1.35 if style == "Blues groove" else 1.0)
        t = bar_start + (beat + swing_amt) * beat_len
    elif style == "Jazz swing" and is_offbeat:
        t = bar_start + (beat + 0.12) * beat_len
    elif style == "Funk groove" and is_offbeat:
        t = bar_start + (beat - 0.03) * beat_len
    if pocket and is_offbeat:
        t = t + pocket * beat_len
    return t


def _outro_fade_envelope(
    idx: int,
    total_bars: int,
    fade_bars: int,
) -> float:
    """Linear taper across the last ``fade_bars`` bars of the song.

    Returns a multiplier in ``[0.0, 1.0]``: ``1.0`` for any bar more
    than ``fade_bars`` from the end, then a smooth linear fade down
    to a soft floor (0.10) on the very last bar so the final downbeat
    still has presence.
    """
    if fade_bars <= 0 or total_bars <= 0:
        return 1.0
    bars_left = max(0, total_bars - 1 - idx)
    if bars_left >= fade_bars:
        return 1.0
    progress = 1.0 - (bars_left / float(fade_bars))  # 0.0..1.0
    return max(0.10, 1.0 - 0.90 * progress)


def _scale_pattern_beats(beats: list[float], *, from_pulses: int, to_pulses: int) -> list[float]:
    if from_pulses <= 0 or to_pulses <= 0 or from_pulses == to_pulses:
        return list(beats)
    factor = to_pulses / from_pulses
    return [round(b * factor, 4) for b in beats]


def _add_cymbal_swell(
    audio,
    sr,
    fill_start,
    pulse_sec,
    pulses_per_bar,
    intensity,
    *,
    seed_base: int,
    duration_pulses: float = 1.5,
):
    """Cymbal/white-noise crescendo into a section drop.

    Stacks short hi-hat-style noise hits at increasing volumes so the
    listener hears a "shhhhhhhh" rising into the next downbeat. Used
    for chorus drops (especially the final chorus) and for
    breakdown→band-back recoveries.
    """
    kit = _ACTIVE_DRUM_KIT.get()
    if kit is not None:
        return kit.swell(audio, max(0.0, fill_start), max(0.4, float(duration_pulses)) * pulse_sec, intensity, seed_base)
    swell_start = max(0.0, fill_start)
    swell_dur = max(0.4, float(duration_pulses)) * pulse_sec
    n_hits = max(8, int(duration_pulses * 12))
    for i in range(n_hits):
        progress = i / max(1, n_hits - 1)
        # Quadratic ramp so the swell *crests* into the downbeat.
        vol = 0.005 + 0.045 * (progress ** 1.6) * intensity
        t = swell_start + progress * swell_dur
        _add_noise_hit(
            audio,
            sr,
            t,
            0.045,
            vol,
            seed=seed_base * 23 + i,
        )


def _add_section_transition_fill(
    audio,
    sr,
    bar_start,
    pulse_sec,
    pulses_per_bar,
    style,
    role,
    next_event,
    intensity,
    *,
    seed_base: int,
    next_intensity: float = 1.0,
    is_into_final_chorus: bool = False,
):
    """Drum fill and lift between sections.

    The fill complexity scales with how *big* the section we're going
    into is. A tom roll into the final chorus is a different beast
    from a soft brush-fill into a verse, so we ramp:

    * Number of fill hits scales with ``next_intensity``.
    * Cymbal swell is added for chorus drops (and is bigger for the
      final chorus or anthem-rock songs).
    * Bridge transitions still get the long organ tone.
    """
    fill_anchor = max(0.0, pulses_per_bar - 0.8)
    fill_start = bar_start + fill_anchor * pulse_sec
    next_role = _section_role(next_event.get("section")) if next_event else "neutral"

    # Number of fill hits scales with the *target* section intensity.
    base_hits = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5]
    # Final chorus / chorus drops get a denser tom-style roll.
    drop_into_chorus = next_role == "chorus"
    if drop_into_chorus or is_into_final_chorus:
        base_hits = [0.0, 0.33, 0.66, 1.0, 1.33, 1.66, 2.0, 2.33, 2.66]
    fill_volume = 0.022 * intensity * max(0.6, min(1.4, next_intensity))
    for i, off in enumerate(base_hits):
        _add_noise_hit(
            audio,
            sr,
            fill_start + off * pulse_sec * 0.15,
            0.04,
            fill_volume,
            seed=seed_base * 17 + i,
        )

    # Cymbal swell into chorus drops. The swell is louder and longer
    # for the final chorus / anthem songs, giving the climax its
    # dramatic "lift".
    if drop_into_chorus:
        swell_intensity = intensity * (1.4 if is_into_final_chorus else 1.0)
        swell_start = bar_start + max(0.0, pulses_per_bar - 1.6) * pulse_sec
        _add_cymbal_swell(
            audio,
            sr,
            swell_start,
            pulse_sec,
            pulses_per_bar,
            swell_intensity,
            seed_base=seed_base,
            duration_pulses=1.8 if is_into_final_chorus else 1.2,
        )
        for t, freq in [(3.5, 200), (3.65, 260), (3.8, 330)]:
            pulse = min(float(pulses_per_bar) - 0.5, t)
            _add_tone(
                audio,
                sr,
                bar_start + pulse * pulse_sec,
                0.06,
                freq,
                0.04 * intensity * (1.20 if is_into_final_chorus else 1.0),
                "bass",
            )
    elif next_role == "bridge":
        _add_tone(
            audio,
            sr,
            bar_start + min(float(pulses_per_bar) - 0.6, 3.4) * pulse_sec,
            0.12,
            90,
            0.05 * intensity,
            "organ",
        )
    if role == "intro":
        _add_noise_hit(audio, sr, bar_start + 0.1 * pulse_sec, 0.08, 0.012 * intensity, seed=seed_base * 3)


def _add_groove_fill(
    audio,
    sr,
    bar_start,
    pulse_sec,
    pulses_per_bar,
    fill_type,
    intensity,
    *,
    seed_base: int,
    light: bool = False,
):
    """The groove profile's own fill on the last beat of a bar.

    ``light`` is the shorter phrase-end version (inside a section); the full
    fill closes a section. Seeded per bar, so a song plays the same fills on
    every render.
    """
    last = float(pulses_per_bar) - 1.0
    if fill_type == "pickup":
        hits = [(last + 0.5, 0.7), (last + 0.75, 1.0)] if not light else [(last + 0.75, 0.8)]
        for i, (beat, vel) in enumerate(hits):
            _add_snare(audio, sr, bar_start + beat * pulse_sec, 0.030 * vel * intensity, crack=1.1, seed=seed_base * 19 + i)
    elif fill_type == "snare_roll":
        steps = [0.0, 0.25, 0.5, 0.75] if not light else [0.5, 0.75]
        for i, off in enumerate(steps):
            vel = 0.45 + 0.55 * (i + 1) / len(steps)
            _add_snare(audio, sr, bar_start + (last + off) * pulse_sec, 0.034 * vel * intensity, crack=0.95, seed=seed_base * 29 + i)
    elif fill_type == "tom_run":
        toms = [(0.0, 50), (0.25, 47), (0.5, 43), (0.75, 40)] if not light else [(0.5, 45), (0.75, 40)]
        _add_snare(audio, sr, bar_start + last * pulse_sec, 0.030 * intensity, crack=1.2, seed=seed_base * 31)
        for i, (off, midi) in enumerate(toms):
            _kit = _ACTIVE_DRUM_KIT.get()
            if _kit is not None:
                _kit.tom(audio, bar_start + (last + off) * pulse_sec, midi, 0.06 * intensity, seed_base + i)
                continue
            _add_tone(audio, sr, bar_start + (last + off) * pulse_sec, pulse_sec * 0.3, midi, 0.06 * intensity, "sine")
            _add_noise_hit(audio, sr, bar_start + (last + off) * pulse_sec, 0.05, 0.012 * intensity, seed=seed_base * 37 + i, tone=0.35)
    elif fill_type == "swell" and not light:
        _add_cymbal_swell(
            audio, sr, bar_start + max(0.0, float(pulses_per_bar) - 1.6) * pulse_sec, pulse_sec,
            pulses_per_bar, intensity * 0.8, seed_base=seed_base, duration_pulses=1.4,
        )


def _add_crash(audio, sr, start_sec, intensity, *, seed: int):
    """Crash cymbal on a section downbeat."""
    _add_noise_hit(audio, sr, start_sec, 0.45, 0.034 * intensity, seed=seed * 43, tone=0.15)


def _add_breakdown_recovery_crash(
    audio,
    sr,
    bar_start,
    pulse_sec,
    intensity,
    *,
    seed_base: int,
    root_midi: int | None = None,
):
    """Crash + sub-tone on the downbeat following a bridge breakdown.

    Real bands punctuate the "we're back!" moment with a cymbal crash
    and a deep low-end hit. This adds both on the very first
    downbeat after the bridge ends so the recovery actually lands.
    """
    # The crash itself: short, bright noise burst.
    _add_noise_hit(
        audio,
        sr,
        bar_start,
        0.18,
        0.060 * intensity,
        seed=seed_base * 41,
    )
    # Sub-tone underneath the crash: the bar's own root (a fixed C2 clashed in most keys).
    if root_midi is not None:
        _add_tone(audio, sr, bar_start, 0.15, int(root_midi), 0.085 * intensity, "bass")


def _comp_wave_for_style(style: str, role: str, song_profile: dict | None = None) -> str:
    profile = song_profile or {}
    hinted = str(profile.get("comp_wave") or "").strip()
    if hinted in ("organ", "sine", "piano", "drive"):
        return hinted
    # Piano is the accompaniment voice; a song profile can still ask for organ.
    return "piano"


# Piano comp level (RMS) relative to the rhythm section, by style: piano-led
# ballads and pop up front, comping under the groove in funk and jazz.
_KEYS_BALANCE: dict[str, float] = {
    "Ballad": 0.75,
    "Jewish ballad": 0.75,
    "Pop groove": 0.6,
    "Pop": 0.6,
    "Bossa nova": 0.55,
    "Rock groove": 0.5,
    "Blues groove": 0.5,
    "Funk groove": 0.45,
    "Jazz swing": 0.4,
}

# Rock guitar level (RMS) relative to the rhythm section, and what is left of the piano.
_ROCK_GUITAR_BALANCE = float(os.environ.get("MUSIC_GTR_BALANCE") or 0.55)
# The arrangement plan's Rock orchestration (backing_arrangement_plan.kit_part): the ride and the floor tom where the
# right hand leaves the hi-hat, against the hat stroke they replace.
_ROCK_RIDE_GAIN = 2.2
_ROCK_FLOOR_GAIN = 0.55
_ROCK_WASH_GAIN = 0.45  # a half-open hat on every stroke rings longer than a closed one: it plays softer
_ROCK_KEYS_BEHIND_GUITAR = float(os.environ.get("MUSIC_GTR_KEYS_BEHIND") or 0.9)
# The piano under a recorded acoustic / archtop guitar (backing_acoustic_guitar): a little less than behind the Rock guitar.
_ACOUSTIC_KEYS_BEHIND_GUITAR = float(os.environ.get("MUSIC_ACGTR_KEYS_BEHIND") or 0.94)
# The guitar's slot in the band: out of the bass's range, less low-mid mud, a dip where the piano's core
# sits, presence and air so the band does not turn dark (the cab rolls the top off). Tunable for listening.
_GTR_SLOT_PRESENCE_DB = float(os.environ.get("MUSIC_GTR_PRESENCE_DB") or 3.0)
_GTR_SLOT_PIANO_DIP_DB = float(os.environ.get("MUSIC_GTR_PIANO_DIP_DB") or -2.0)


def _guitar_slot_eq() -> tuple:
    return (
        ("highpass", 110.0, 0.707),
        ("peak", 280.0, 1.0, -3.0),
        ("peak", 800.0, 1.2, _GTR_SLOT_PIANO_DIP_DB),
        ("peak", 3200.0, 0.9, _GTR_SLOT_PRESENCE_DB),
        ("high_shelf", 6000.0, 2.0),
    )


def chord_notes_for_guitar(chord: str) -> list[int]:
    """The chord as written, with any bar-split or hit marking already resolved by the caller."""
    notes = list(chord_notes(chord))
    head = str(chord).split("/")[0]
    if head.endswith("5") and "b5" not in head and "#5" not in head:
        return [notes[0], notes[0] + 7]  # a power chord: the engine's note list holds a third that the symbol does not
    return notes


# Pre-mix bus levels of the last render (diagnostics / balance tests).
LAST_MIX_STATS: dict[str, float] = {}

# Loudness of the piano comp relative to the old sustained organ voice: a struck
# note decays, so it needs more headroom to carry the same harmony.
_PIANO_GAIN = 2.6


def _add_comp_chord(
    keys_bus,
    sr,
    t_start,
    dur,
    voicing,
    base_vol,
    wave,
    *,
    beat: float,
    seed: int,
    pulses_per_bar: int,
    roll: bool = False,
):
    """Sound one comp chord on the keys bus.

    Piano: one velocity per hit from the beat (downbeat strongest, off-beats
    lighter, small deterministic variation), the top voice slightly louder than
    the inner voices, and an optional gentle roll for sustained ballad chords.
    Other voices keep the original per-note humanized sine/organ tone.
    """
    if not voicing:
        return
    if wave != "piano":
        for note in voicing:
            _add_tone(keys_bus, sr, t_start, dur, note, _humanize_volume(base_vol, seed + note), wave)
        return
    vel = _kv.hit_velocity(beat, seed=seed, pulses_per_bar=pulses_per_bar)
    gains = _kv.voice_gains(voicing)
    loud = base_vol * _PIANO_GAIN * (vel / 0.72)
    order = sorted(range(len(voicing)), key=lambda i: voicing[i])
    for rank, i in enumerate(order):
        offset = rank * 0.016 if roll else 0.0
        _kv.add_piano_note(keys_bus, sr, t_start + offset, max(0.03, dur - offset), voicing[i], loud * gains[i], vel)


def _song_backing_profile(
    song_title: str,
    song_artist: str,
    style: str,
    *,
    bpm: int = 100,
) -> dict[str, Any]:
    """Song-aware groove character (energy, swing, anthem, soul-pop, etc.).

    The per-song rules live as data in ``backing_arrangement_profiles``.
    """
    return _arr_profiles.song_arrangement_profile(song_title, song_artist, style, bpm=bpm)


def _humanize_time(
    t_sec: float,
    *,
    seed: int,
    amount: float,
    beat_len: float,
) -> float:
    if amount <= 0:
        return t_sec
    rng = np.random.default_rng(seed)
    jitter = float(rng.uniform(-amount, amount)) * beat_len
    return max(0.0, t_sec + jitter)


def _humanize_volume(base: float, seed: int) -> float:
    rng = np.random.default_rng(seed % 999983)
    return base * float(rng.uniform(0.88, 1.12))


def _style_patterns(style, profile: dict | None = None, *, time_signature: str = "4/4"):
    profile = profile or {}
    timing = meter_timing(100, time_signature)
    pulses = timing.pulses_per_bar
    base_pulses = 4

    def _fit(pattern: dict[str, Any]) -> dict[str, Any]:
        out = dict(pattern)
        for key in (
            "bass_beats",
            "comp_beats",
            "hat_beats",
            "snare_beats",
            "kick_beats",
            "ghost_snare",
            "cross_stick",
        ):
            if key in out:
                out[key] = _scale_pattern_beats(out[key], from_pulses=base_pulses, to_pulses=pulses)
        return out

    if time_signature == "6/8" and style in ("Jewish groove", "Jewish hora"):
        return {
            "bass_beats": [0, 3],
            "comp_beats": [0, 1.5, 3, 4.5],
            "hat_beats": [0, 1, 2, 3, 4, 5],
            "snare_beats": [2, 5],
            "kick_beats": [0, 3],
            "comp_dur": 0.34,
        }
    if time_signature == "6/8" and style == "Ballad":
        return {
            "bass_beats": [0, 3],
            "comp_beats": [0, 2, 3, 5],
            "hat_beats": [0, 1, 2, 3, 4, 5],
            "snare_beats": [3],
            "kick_beats": [0],
            "comp_dur": 0.55,
        }
    if time_signature == "6/8":
        return {
            "bass_beats": [0, 3],
            "comp_beats": [0, 1.5, 3, 4.5],
            "hat_beats": [0, 1, 2, 3, 4, 5],
            "snare_beats": [3],
            "kick_beats": [0, 3],
            "comp_dur": 0.38,
        }
    if time_signature == "12/8":
        return {
            "bass_beats": [0, 3, 6, 9],
            "comp_beats": [0, 2, 3, 5, 6, 8, 9, 11],
            "hat_beats": list(range(12)),
            "snare_beats": [3, 9],
            "kick_beats": [0, 6],
            "comp_dur": 0.34,
        }

    try:
        from backing_style_recipes import style_pattern_for_recipe, style_recipe_id

        _recipe_styles = {
            "Pop groove", "Pop", "Rock groove", "Jazz swing",
            "Bossa nova", "Funk groove", "Blues groove",
        }
        if style in _recipe_styles:
            pat = style_pattern_for_recipe(style_recipe_id(style), pulses=pulses if pulses in (4, 12) else 4)
            if pulses == base_pulses:
                return pat
            return _fit(pat)
    except ImportError:
        pass

    if style in _lg.LATIN_STYLES:
        return _fit(dict(_lg.bar(style, 0).grid))

    if style == "Ballad":
        return _fit({
            "bass_beats": [0, 2],
            "comp_beats": [0, 2.5, 3.5],
            "hat_beats": [0, 1, 2, 3],
            "snare_beats": [3.0],
            "kick_beats": [0],
            "comp_dur": 0.95,
        })
    if style == "Jewish ballad":
        return _fit({
            "bass_beats": [0, 2],
            "comp_beats": [0, 3.5],
            "hat_beats": [0, 2],
            "snare_beats": [3.0],
            "kick_beats": [0],
            "comp_dur": 1.05,
        })
    if style in ("Jewish groove", "Klezmer groove"):
        return _fit({
            "bass_beats": [0, 1.5, 2, 3],
            "comp_beats": [0, 0.75, 1.5, 2.25, 3],
            "hat_beats": [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5],
            "snare_beats": [1.0, 2.5, 3.0],
            "kick_beats": [0, 2],
            "comp_dur": 0.32,
        })
    if not profile.get("style_locked") and profile.get("pop_soul"):
        return _fit({
            "bass_beats": [0, 1.5, 2.5, 3.5],
            "comp_beats": [0, 1.5, 2.5, 3.5],
            "hat_beats": [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5],
            "snare_beats": [1.0, 3.0],
            "kick_beats": [0, 2.5],
            "comp_dur": 0.40,
        })
    if not profile.get("style_locked") and profile.get("riff_driven"):
        return _fit({
            "bass_beats": [0, 1, 2, 3],
            "comp_beats": [0, 2],
            "hat_beats": [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5],
            "snare_beats": [1.0, 3.0],
            "kick_beats": [0, 2],
            "ghost_snare": [1.5, 3.5],
            "comp_dur": 0.26,
        })
    if not profile.get("style_locked") and profile.get("groove_based"):
        return _fit({
            "bass_beats": [0, 0.75, 1.5, 2, 2.75, 3.5],
            "comp_beats": [0.5, 1.25, 2.5, 3.25],
            "hat_beats": [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5],
            "snare_beats": [1.0, 3.0],
            "ghost_snare": [0.5, 1.5, 2.5, 3.5],
            "kick_beats": [0, 1.5, 2.75],
            "comp_dur": 0.18,
        })
    if not profile.get("style_locked") and profile.get("acoustic_unplugged"):
        return _fit({
            "bass_beats": [0, 2],
            "comp_beats": [0, 2.5, 3.5],
            "hat_beats": [0, 2],
            "snare_beats": [3.0],
            "kick_beats": [0],
            "cross_stick": [1.0],
            "comp_dur": 0.78,
        })
    if not profile.get("style_locked") and profile.get("vocal_ballad"):
        return _fit({
            "bass_beats": [0, 2],
            "comp_beats": [0, 3.5],
            "hat_beats": [0, 1, 2, 3],
            "snare_beats": [3.0],
            "kick_beats": [0, 2.5],
            "comp_dur": 0.62,
        })
    if not profile.get("style_locked") and profile.get("broadway_gospel"):
        return _fit({
            "bass_beats": [0, 2],
            "comp_beats": [0, 1.5, 2.5, 3.5],
            "hat_beats": [0, 2],
            "snare_beats": [3.0],
            "kick_beats": [0],
            "cross_stick": [1.0],
            "comp_dur": 0.52,
        })
    if not profile.get("style_locked") and profile.get("disney_cinematic"):
        return _fit({
            "bass_beats": [0, 2],
            "comp_beats": [0, 2.5],
            "hat_beats": [0, 2],
            "snare_beats": [],
            "kick_beats": [0],
            "cross_stick": [2.0],
            "comp_dur": 0.88,
        })
    if not profile.get("style_locked") and profile.get("piano_centric"):
        return _fit({
            "bass_beats": [0, 2],
            "comp_beats": [0, 1.5, 2.5, 3.5],
            "hat_beats": [0, 2],
            "snare_beats": [3.0],
            "kick_beats": [0],
            "cross_stick": [1.0],
            "comp_dur": 0.82,
        })
    if not profile.get("style_locked") and profile.get("alt_rock_ballad"):
        return _fit({
            "bass_beats": [0, 2],
            "comp_beats": [0, 2, 2.5, 3.5],
            "hat_beats": [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5],
            "snare_beats": [1.0, 3.0],
            "kick_beats": [0, 2.5],
            "comp_dur": 0.52,
        })
    if not profile.get("style_locked") and profile.get("jewish_traditional"):
        return _fit({
            "bass_beats": [0, 2],
            "comp_beats": [0, 2.5, 3.5],
            "hat_beats": [0, 2],
            "snare_beats": [3.0],
            "kick_beats": [0],
            "cross_stick": [1.0],
            "comp_dur": 1.05,
        })
    return _fit({
        "bass_beats": [0, 2],
        "comp_beats": [0, 1.5, 2.5, 3.5],
        "hat_beats": [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5],
        "snare_beats": [1.0, 3.0],
        "kick_beats": [0, 2.5],
        "comp_dur": 0.36,
    })


def mix_float32() -> bool:
    """MUSIC_BACKING_MIX_FLOAT32 (memory experiment, 2026-12-14; OFF unless the server sets it): the mix and the
    harmony / horn buses are float32 instead of float64 (half their memory). NOT bit-identical to the float64 mix --
    the 16-bit output differs by about one LSB on many samples (tests/test_backing_render_memory_20261214.py reports
    how much); it is kept behind this switch for the owner's review, and tags the renderer so its takes never stand
    in for float64 ones."""
    return str(os.environ.get("MUSIC_BACKING_MIX_FLOAT32") or "").strip().lower() in {"1", "on", "true", "yes"}


def _mix_dtype():
    return np.float32 if mix_float32() else np.float64


def drum_renderer_tag() -> str:
    """Part of a saved backing's identity, so audio from another drum sound is never replayed as this one."""
    tag = "+drums2-" + _drum_kit._samples.pack_token() if _drum_kit.drum_kit_enabled() else ""
    # the recorded Latin percussionist ("" unless MUSIC_LATIN_GROOVES is on); the drum balance (MUSIC_BAND_BALANCE)
    # + the arrangement plan (MUSIC_ARRANGEMENT_PLAN): a planned take is never replayed as an unplanned one
    return (tag + _lp.renderer_tag() + _se.renderer_tag() + _bb.renderer_tag()  # + the Samba ensemble (MUSIC_SAMBA_ENSEMBLE)
            + (f"+arrplan{_ap.PLAN_VERSION}" if _ap.enabled() else "") + _dv.renderer_tag()
            # + the section-by-section accompaniment (MUSIC_SECTION_ARRANGEMENT, BE2 batch 2): "" when off
            + _sacc.renderer_tag()
            + ("+mix32" if mix_float32() else ""))


def _with_drum_kit(render):
    """Render with the improved drum kit when it is switched on, and exactly as before when it is not."""

    @functools.wraps(render)
    def synthesize(*args, **kwargs):
        if not _drum_kit.drum_kit_enabled():
            return render(*args, **kwargs)
        sr = kwargs.get("sr", args[3] if len(args) > 3 else 44100)
        folder, mode = _drum_kit._samples.pack_settings()
        pack = _drum_kit._samples.SamplePack(folder, mode) if folder else None
        token = _ACTIVE_DRUM_KIT.set(_drum_kit.DrumKit(int(sr), str(kwargs.get("style", "Pop groove")), pack=pack, defer_hats=True))
        try:
            return render(*args, **kwargs)
        finally:
            _ACTIVE_DRUM_KIT.reset(token)

    return synthesize


def _with_performance(render):
    """A jam whose ensemble has no bass player renders with the bass tacet; every other render as before."""

    @functools.wraps(render)
    def synthesize(*args, **kwargs):
        plan = kwargs.get("performance")
        if plan is None:
            return render(*args, **kwargs)
        token = _BASS_TACET.set(True) if not plan.plays("bass") else None
        try:
            out = render(*args, **kwargs)
        finally:
            if token is not None:
                _BASS_TACET.reset(token)
        _trace_performance_render(plan, args, kwargs)
        return out

    return synthesize


def _trace_performance_render(plan, args, kwargs) -> None:
    """Off unless MUSIC_BE2_TRACE names a file: one JSON line per jam take (QA proof that the
    musician's settings reached the engine). Never raises into a render."""
    path = os.environ.get("MUSIC_BE2_TRACE", "").strip()
    if not path:
        return
    try:
        import json as _json
        import time as _time

        chords = args[0] if args else kwargs.get("chords") or []
        # Every chord (bounded), so QA can compare the take with the card section by section.
        names = [str(c.get("chord") if isinstance(c, dict) else c) for c in list(chords)[:256]]
        stats = {k: v for k, v in dict(LAST_MIX_STATS).items() if isinstance(v, (int, float, str, bool))}
        rec = {
            "t": round(_time.time(), 3), "tag": plan.tag(), "plan": plan.describe(),
            "style": kwargs.get("style"), "bpm": kwargs.get("bpm"), "level_arg": kwargs.get("level"),
            "meter": kwargs.get("time_signature"), "chords": names, "n_chords": len(list(chords)), "mix": stats,
        }
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(_json.dumps(rec, default=str) + chr(10))
    except Exception:
        pass


def _with_take_storage(render):
    """A long take's buses on scratch disk when the server asks for it (backing_take_storage; off by default)."""

    @functools.wraps(render)
    def synthesize(chords, bpm=100, loops=1, sr=44100, **kwargs):
        if not _ts.mode():
            return render(chords, bpm, loops, sr, **kwargs)
        timing = meter_timing(bpm, kwargs.get("time_signature", "4/4"))
        samples = int(sr * timing.bar_sec * max(1, len(_coerce_chord_events(chords))) * max(1, int(loops))) + sr
        # Band Balance and the diagnostics renders (layers) keep whole arrays.
        with _ts.rendering(samples, allowed=kwargs.get("layers") is None and not _bb.enabled()):
            return render(chords, bpm, loops, sr, **kwargs)

    return synthesize


@_with_take_storage
@_with_drum_kit
@_with_performance
def synthesize_chords_to_numpy(
    chords,
    bpm=100,
    loops=1,
    sr=44100,
    *,
    style="Pop groove",
    level="Intermediate",
    song_title: str = "",
    song_artist: str = "",
    time_signature: str = "4/4",
    musical_profile=None,
    layers=None,
    strings: bool = False,
    performance=None,
    horns=None,
    instruments: str = "",
):
    """Render the backing track.

    ``performance`` (Backing Engine 2.0, generated jams only) is a
    :class:`backing_performance_plan.PerformancePlan`: who plays and how, from the jam's ensemble, mood,
    groove intensity and difficulty. ``None`` renders exactly as before.

    ``horns`` (a song's optional Horn section, :mod:`backing_catalog_horns`): the horns to add to a take that has
    no performance plan, e.g. ``("trumpet", "tenor")``. ``None`` / empty renders exactly as before.

    ``strings`` adds the optional string section (arrangement setting).
    ``instruments``: the musician's Backing instruments (backing_instruments.spec; "" = every instrument on Auto,
    exactly as before): Off instruments never play, Always winds / guitars are seated where the groove can use them.
    ``layers`` (diagnostics / tests) limits the mix to some of ``"rhythm"``
    (bass + drums), ``"keys"`` (piano comp) and ``"strings"``; ``None``
    renders every layer that is switched on.
    """

    plan = performance
    if plan is not None:
        level = plan.level  # the jam's own difficulty, not the sidebar's ability level
    timing = meter_timing(bpm, time_signature)
    pulse = timing.pulse_sec
    bar = timing.bar_sec
    pulses_per_bar = timing.pulses_per_bar
    event_cycle = _coerce_chord_events(chords)
    cycle_len = max(1, len(event_cycle))
    chord_list = event_cycle * max(1, int(loops))
    audio = _ts.zeros(int(sr * bar * len(chord_list)) + sr, _mix_dtype())
    keys_bus = _ts.zeros(len(audio), audio.dtype)
    # MUSIC_BAND_BALANCE: the recorded kit and the percussionist play into their own bus, placed at the mix.
    drum_bus = _ts.zeros(len(audio), audio.dtype) if _bb.enabled() else None
    # The recorded kit's own placement (backing_drum_voicing, on with the kit unless Band Balance is): a float32 bus,
    # half a take buffer, turned down in place to the style's level before it joins the mix.
    if drum_bus is None and _dv.enabled():
        drum_bus = _ts.zeros(len(audio), np.float32)
    import backing_instruments as _bi

    # The electric guitar's seat in the band (the Rock groove's part); Off leaves its part out but keeps the seat, so
    # the band's plan does not hand it to another guitar (owner 2026-12-12: no stand-in).
    _electric_seat = bool(style == "Rock groove" and _rg.enabled() and (plan is None or plan.plays("guitar")))
    guitar_part = (
        _rg.start_part(
            len(audio), sr,
            [str(e.get("chord") or "") for e in chord_list if not is_no_chord_token(str(e.get("chord") or ""))],
            chord_notes_for_guitar, bpm, str(song_groove_seed(song_title, song_artist) if song_title else 0),
        )
        if _electric_seat and _bi.plays(instruments, "electric_guitar")
        else None
    )
    pianist = (
        _pn.start(
            style, song_groove_seed(song_title, song_artist) if song_title else 0,
            has_guitar=guitar_part is not None, level=level, chord_notes=chord_notes, bass_note=bass_note,
            **({"performance": plan.keys} if plan is not None else {}),
        )
        if _pn.mode() and (plan is None or plan.plays("keys"))
        else None
    )
    prev_comp: list[int] | None = None
    strings_bus = _ts.zeros(len(audio), audio.dtype) if strings else None
    prev_strings: list[int] | None = None
    synth_style = style
    if musical_profile is not None:
        synth_style = musical_profile.canonical_style() or style
    song_profile = _song_backing_profile(song_title, song_artist, synth_style, bpm=bpm)
    if str(style or "").strip().lower() not in ("", "auto"):
        song_profile["style_locked"] = True
    patterns = _style_patterns(synth_style, song_profile, time_signature=timing.time_signature)
    if musical_profile is not None:
        try:
            from backing_style_recipes import apply_profile_to_synthesis

            song_profile, patterns = apply_profile_to_synthesis(
                style=synth_style,
                song_profile=song_profile,
                patterns=patterns,
                profile=musical_profile,
            )
        except ImportError:
            pass
    style = synth_style
    _style_kit = _ACTIVE_DRUM_KIT.get()
    _kit_song_seed = 0
    if _style_kit is not None:
        _style_kit.style = str(style)  # the kit tunes to the style actually played
        _style_kit.redirect = (audio, drum_bus) if drum_bus is not None else None
        if plan is not None:
            _style_kit.touch = float(plan.drums.velocity)
            _style_kit.fill_rate = float(plan.drums.fills)
        _kit_song_seed = zlib.crc32(repr((song_title, song_artist, style, [c.get("chord") if isinstance(c, dict) else c for c in (chords or [])])).encode("utf-8", "replace"))
    # The song's groove profile (drums / bass / comp rhythm per section role).
    # Song tweaks keep their values; the groove fills in what they left alone.
    groove = _groove_profiles.resolve_groove_profile(
        synth_style,
        song_profile_id=_arr_profiles.song_groove_profile_id(song_title, song_artist),
        time_signature=timing.time_signature,
    )
    if groove is not None:
        for _gk, _gv in groove.flags.items():
            if song_profile.get(_gk) == _arr_profiles.DEFAULT_PROFILE.get(_gk):
                song_profile[_gk] = _gv
    groove_seed = song_groove_seed(song_title, song_artist) if song_title else 0
    swing_amt = float(song_profile.get("swing", 0.0))
    if style == "Bossa nova" or style in _lg.LATIN_STYLES:
        # Bossa nova, Samba and Latin jazz are straight: song tweaks and feel text must not swing them.
        swing_amt = 0.0
    humanize = float(song_profile.get("humanize_ms", 0.012))
    kick_mul = float(song_profile.get("kick_push", 1.0))
    hat_mul = float(song_profile.get("hat_soft", 1.0))
    pocket_offset = float(song_profile.get("pocket_offset", 0.0))
    hat_open_ands = list(song_profile.get("hat_open_ands", []))
    outro_fade_bars = int(song_profile.get("outro_fade_bars", 0) or 0)
    drum_char = _style_drum_character(style)
    arr_char = _style_arrangement_character(style)
    bass_density = float(song_profile.get("bass_density", 1.0)) * float(song_profile.get("density_mul", 1.0))
    bossa_bass_state: dict[str, Any] = {"prev": None, "planned": None}
    latin_bass_state: dict[str, Any] = {"prev": None, "tie_bar": None, "tie_pc": None}
    # Latin jazz plays a montuno where the harmony suits one (and the jam is not Light); else sparse comping.
    latin_montuno = bool(
        style == _lg.LATIN_JAZZ and pulses_per_bar == 4
        and (plan is None or plan.intensity != "Light")
        and _lg.montuno_fits(
            [[sub.chord for sub in _sub_parse_subdivisions(str(e.get("chord") or ""), beats_per_bar=4)
              if sub.chord and not is_no_chord_token(sub.chord)]
             for e in event_cycle if not is_no_chord_token(str(e.get("chord") or ""))],
            lambda c: split_chord(_chord_head(c))[1],
        )
    )
    jazz_bass_state: dict[str, Any] = {"prev": None, "planned": None, "head": None}
    upright = style == "Jazz swing" and bool(_bv.upright_mode()) and (plan is None or plan.plays("bass"))
    upright_takes: dict = {}
    # The recorded upright plays into its own bus, shaped once before the mix is balanced.
    upright_bus = _ts.zeros(len(audio), audio.dtype) if upright and _bv.uses_own_bus() else None
    upright_dest = upright_bus if upright_bus is not None else audio

    # Pre-compute arrangement memory (chorus passes, phrase positions,
    # bridge-recovery bars) so per-bar decisions know "where am I in
    # the song?" rather than relying on section name alone.
    arr_ctx = _build_arrangement_context(chord_list)
    # Section-aware textures: what each bar plays given its place in the song's form.
    section_plan = _sa.build_plan(chord_list, cycle_len)
    # Backing Engine 2.0 (MUSIC_ARRANGEMENT_PLAN): one plan the whole band follows (backing_arrangement_plan).
    arr_plan = None
    if _ap.enabled() and chord_list:
        _arr_seed = int(_kit_song_seed or 0) or zlib.crc32(
            repr((song_title, song_artist, style, [e.get("chord") for e in chord_list[:cycle_len]])).encode("utf-8", "replace"))
        arr_plan = _ap.build(chord_list, cycle_len, style=style, performance=plan, seed=_arr_seed)
    total_song_bars = len(chord_list)
    # The song's instrumentation plan (backing_instrumentation_plan, BE2 batch 2), made ONCE per take, before any
    # player renders: the Horn section below plays it (the same inputs it used to plan with itself: identical
    # result), and with MUSIC_SECTION_ARRANGEMENT on the piano, drums, bass and guitar play each section's part of it
    # (backing_section_accompaniment). Off and without horns: nothing is planned and the take renders as before.
    _horn_stage = bool(horns) and plan is None and pulses_per_bar == 4
    _sec_on = _sacc.enabled() and bool(chord_list)
    _sec_rhythm = _sec_on and _sacc.rhythm_enabled()
    take_instrumentation = None
    sec_bars = None
    if _horn_stage or _sec_on:
        import backing_catalog_horns as _ch

        _inst_seed = int(_kit_song_seed or 0) or zlib.crc32(
            repr((song_title, song_artist, style, [e.get("chord") for e in chord_list[:cycle_len]])).encode("utf-8", "replace"))
        try:
            take_instrumentation = _ch.take_instrumentation(
                horns if _horn_stage else (), chord_list, cycle_len, style=str(style), seed=_inst_seed,
                # + the recorded acoustic / archtop guitars whose packs are here (none: the plan is made as before).
                extra_available=_bi.guitars_available(instruments, (("electric_guitar",) if _electric_seat else ())
                                                      + (_ag.available_instruments() if _sec_on else ())),
            )
        except Exception:
            take_instrumentation = None  # never let the planner break a take: the band plays as before
        if _sec_on and take_instrumentation is not None:
            try:
                sec_bars = _sacc.build(take_instrumentation[0], chord_list, cycle_len, style=str(style),
                                       pulses_per_bar=pulses_per_bar, upright=upright) or None
            except Exception:
                sec_bars = None  # the band plays the bar as before
    # The plan's acoustic / nylon / archtop guitar (backing_acoustic_guitar), only when the section-by-section
    # accompaniment plays and that guitar's recorded pack is on the server; otherwise None and nothing changes.
    acoustic_part = None
    _acoustic_error = ""
    if sec_bars is not None and take_instrumentation is not None and (plan is None or plan.plays("guitar")):
        _ag_name = str(getattr(take_instrumentation[0], "band_guitar", "") or "")
        if _ag_name in _ag.PACKS and _ag.plays(_ag_name) and _bi.plays(instruments, _ag_name):
            acoustic_part = _ag.start_part(
                _ag_name, len(audio), sr, str(song_groove_seed(song_title, song_artist) if song_title else _kit_song_seed or 0))

    for idx, event in enumerate(chord_list):

        _checkpoint()  # between two bars: stop here when nobody wants the take, let a short take go first
        chord = event["chord"]
        next_event = chord_list[idx + 1] if idx + 1 < len(chord_list) else None
        next_chord = next_event["chord"] if next_event else None
        bar_start = idx * bar
        section_name = event.get("section", "Practice Loop")
        base_intensity = _section_intensity(section_name, style)
        role = _section_role(section_name)
        # Arrangement-aware overlay: pre-chorus ramp, final chorus
        # lift, phrase-position curve, bridge recovery.
        arrangement_mul = _arrangement_intensity_overlay(idx, role, arr_ctx)
        # Outro fade: only the last ``outro_fade_bars`` taper down.
        fade_mul = _outro_fade_envelope(idx, total_song_bars, outro_fade_bars)
        intensity = base_intensity * arrangement_mul * fade_mul
        if song_profile.get("groove_based") and role == "bridge":
            intensity *= 0.82
        if song_profile.get("vocal_ballad") and role == "verse":
            intensity *= 0.88
        if song_profile.get("vocal_ballad") and role in ("pre", "bridge"):
            intensity *= 1.05
        if song_profile.get("broadway_gospel") and "ensemble" in str(section_name).lower():
            intensity *= 1.12
        if song_profile.get("disney_cinematic") and role == "pre":
            intensity *= 1.06
        if song_profile.get("disney_cinematic") and (
            "final" in str(section_name).lower()
            or "ending" in str(section_name).lower()
            or "key change" in str(section_name).lower()
        ):
            intensity *= 1.14
        if song_profile.get("piano_centric") and role == "verse":
            intensity *= 0.86
        if song_profile.get("piano_centric") and (
            "final" in str(section_name).lower() or role == "chorus"
        ):
            intensity *= 1.08
        # Song-specific section lifts (arrangement profile data).
        intensity = _arr_profiles.apply_section_lifts(song_profile, role, section_name, intensity)
        if groove is not None:
            intensity *= groove.dynamics(role)
            bar_patterns = groove.bar_grid(patterns, _sa.grid_role(role), bpm=int(bpm))
        else:
            bar_patterns = patterns
        if song_profile.get("alt_rock_ballad") and role == "verse":
            intensity *= 0.90
        if song_profile.get("alt_rock_ballad") and role == "chorus":
            intensity *= 1.08
        if song_profile.get("alt_rock_ballad") and any(
            k in str(section_name).lower()
            for k in ("build", "instrumental", "ending", "final chorus")
        ):
            intensity *= 1.12
        section_edge = _is_section_edge(event, next_event)
        is_breakdown_recovery = idx in arr_ctx.bridge_recovery
        is_final_chorus_bar = arr_ctx.is_final_chorus_event(idx)
        if song_profile.get("alt_rock_ballad") and is_final_chorus_bar:
            intensity *= 1.06
        if song_profile.get("jewish_traditional") and role == "verse":
            intensity *= 0.88
        if song_profile.get("jewish_traditional") and "instrumental" in str(section_name).lower():
            intensity *= 0.94
        if song_profile.get("jewish_traditional") and (
            "verse 4" in str(section_name).lower() or "outro" in str(section_name).lower()
        ):
            intensity *= 1.04
        # Loop pass index — used to seed humanization so loop 2 of a
        # repeated section is *slightly* different from loop 1
        # (different micro-timing + velocity jitter). Keeps the take
        # from sounding like a copy-paste while staying deterministic
        # for a given (song, settings) input.
        # The section's texture (``None`` for unlabelled / unknown sections: the groove
        # exactly as before). It narrows the loudness spread between sections and
        # reshapes the bar's grid; the bass, comp and drum blocks below read it.
        # This bar's place in the arrangement plan (MUSIC_ARRANGEMENT_PLAN; None when the plan is off). Read by the
        # percussion, guitar, drum-fill and horn blocks below, so it is set before any of them.
        _arr_bar = arr_plan.at(idx) if arr_plan is not None else None
        latin_bar = None
        if style in _lg.LATIN_STYLES and pulses_per_bar == 4:
            latin_bar = _lg.bar(style, idx, intensity=(plan.intensity if plan is not None else "Medium"))
            bar_patterns = dict(bar_patterns)
            bar_patterns.update(latin_bar.grid)
        # The recorded Latin percussionist (MUSIC_LATIN_GROOVES): its parts replace the kit's stand-ins.
        perc_hits = None
        samba_strokes = None
        if pulses_per_bar == 4 and style == _lg.SAMBA and _se.enabled() and _bi.plays(instruments, "latin_percussion"):
            # MUSIC_SAMBA_ENSEMBLE: a recorded Samba section; its surdos, ganza and tamborim replace the kit's kick,
            # shaker hat and rim, so the drum kit lays out under the bateria.
            samba_strokes = _se.bar_strokes(
                idx, intensity=(_arr_bar.perc_intensity if _arr_bar is not None else plan.intensity if plan is not None else "Medium"),
                bar_in_section=int(event.get("bar_in_section", idx) or 0), section_bars=int(event.get("section_bars", 0) or 0),
                seed=_kit_song_seed,
                # The arrangement plan's players for this section and its call into the next ("" = as written).
                texture=(_arr_bar.perc_texture if _arr_bar is not None else ""),
                call=(_arr_bar.perc_call if _arr_bar is not None else ""),
            )
            bar_patterns = dict(bar_patterns)
            for part in ("kick_beats", "hat_beats", "cross_stick"):
                bar_patterns[part] = []
        elif pulses_per_bar == 4 and _lp.plays(style) and _bi.plays(instruments, "latin_percussion"):
            perc_hits = _lp.bar_hits(
                style, idx, intensity=(_arr_bar.perc_intensity if _arr_bar is not None else plan.intensity if plan is not None else "Medium"),
                bar_in_section=int(event.get("bar_in_section", -1)) if isinstance(event, dict) else None,
                section_bars=int(event.get("section_bars", 0) or 0) if isinstance(event, dict) else 0,
                seed=int(_kit_song_seed or 0),
            )
            replaced = _lp.replaced_kit_parts(style)
            if replaced:
                bar_patterns = dict(bar_patterns)
                for part in replaced:
                    bar_patterns[part] = []
        section_tex = (_ap.bar_texture(arr_plan, idx, section_plan[idx]) if arr_plan is not None
                       else _sa.bar_texture(style, section_plan[idx]))
        if plan is not None:
            section_tex = plan.texture(section_tex, role)  # the jam's groove intensity, around the form
        # This section's part of the song's plan (MUSIC_SECTION_ARRANGEMENT; None when off: the bar as before).
        _sbar = sec_bars[idx] if sec_bars is not None and idx < len(sec_bars) else None
        # The rhythm section's part of it (full mode only; "instruments" keeps the guitar's and winds' parts).
        _sbar_rhythm = _sbar if _sec_rhythm else None
        _shaped_tex = section_tex  # the loudness is shaped from the texture the bar had before the plan's touches
        if _sbar_rhythm is not None:
            section_tex = _sacc.adjust_texture(section_tex, _sbar_rhythm)
        tex_bass = section_tex.bass if section_tex is not None else "groove"
        if section_tex is not None:
            if _shaped_tex is not None:
                intensity = _sa.shape_intensity(
                    intensity / max(fade_mul, 1e-6), style, _shaped_tex,
                    spread_scale=_bv.SECTION_SPREAD if upright_bus is not None else 1.0,
                ) * fade_mul
            bar_patterns = _sa.apply_to_grid(bar_patterns, section_tex, pulses_per_bar)
        if _sbar_rhythm is not None:
            intensity *= _sbar_rhythm.dynamic  # the song's arc (a few percent)
            bar_patterns = _sacc.adjust_grid(bar_patterns, _sbar_rhythm, pulses_per_bar)
        # The plan's Rock orchestration (MUSIC_ARRANGEMENT_PLAN): the section's kick / snare / cymbal / bass rhythm, what
        # the right hand plays and the band's dynamic for the section. None for other styles and with the plan off.
        _kit_part = _ap.kit_part(arr_plan, idx) if (arr_plan is not None and pulses_per_bar == 4) else None
        if _kit_part is not None:
            intensity *= _kit_part.level
            if _kit_part.grid:
                bar_patterns = dict(bar_patterns)
                bar_patterns.update({k: list(v) for k, v in _kit_part.grid})
        loop_pass = idx // cycle_len
        loop_seed = loop_pass * 9173 + groove_seed * 31
        # For subdivided bars, ``chord`` is e.g. ``"Fmaj7|Am7|C/D"`` (equal
        # subdivisions) or ``"C:2|G:2"`` / ``"C:3.5|D:0.5p"`` (weighted /
        # pushed). The per-pulse chord lookup goes through
        # ``chord_at_beat`` so weighted durations and push markers are
        # honoured exactly - ``chord_notes(_sub_primary_chord(chord))``
        # only seeds the head chord for any non-pulse-aware fallback uses.
        bar_is_subdivided = _sub_is_subdivided_bar(chord)
        # ``N.C.`` (no chord / tacet) bars: harmony instruments lay
        # out so the breakdown stays stark. Drums/percussion still
        # carry the groove via the kick/snare/hat blocks below.
        bar_is_no_chord = (
            False if bar_is_subdivided else is_no_chord_token(chord)
        )
        # ``Bm.hit`` rhythmic-hit / stop-time bar: the band stings
        # the chord on beat 1, then the rest of the bar lays out so
        # the gap reads as a band-stab rather than a tame bar of
        # comping. Solo bars also get one snare crack on beat 1.
        bar_is_hit = (
            False if bar_is_subdivided else _sub_is_hit_token(chord)
        )
        # Bridge dropout: when the bridge starts on a tacet bar we
        # pull the kit back even further than a plain N.C. (no hat,
        # no full snare — just kick + cross-stick) so the breakdown
        # has real space. Re-engages automatically on the next bar
        # that has chords.
        bar_is_bridge_dropout = bar_is_no_chord and role == "bridge"
        # Resolve the *sounding* chord for hit bars: ``"Bm.hit"`` ->
        # ``"Bm"`` so chord_notes/voicing/bass calls all agree.
        sounding_chord = (
            _sub_hit_underlying_chord(chord) if bar_is_hit else chord
        )
        notes = chord_notes(
            _sub_primary_chord(chord) if bar_is_subdivided else sounding_chord
        )
        bass_hits = bar_patterns["bass_beats"]
        if groove_seed % 3 == 0 and role == "verse":
            bass_hits = bass_hits[: max(2, len(bass_hits) - 1)]
        comp_wave = "piano" if pianist is not None else _comp_wave_for_style(style, role, song_profile)
        if guitar_part is not None and not bar_is_no_chord:
            _rg.add_bar(
                guitar_part, sounding_chord if bar_is_hit else chord, _bossa_next_head(next_chord), role, section_tex,
                int(event.get("bar_in_section", 0) or 0), bar_is_hit, section_edge, bar_start, pulse, bar, intensity,
                idx + 1009 * loop_seed, segments=_sounding_segments(chord, pulses_per_bar), chord_notes=chord_notes_for_guitar,
                # The arrangement plan's part when it names one, else this section's part of the song's plan.
                section_part=(_arr_bar.guitar_part if _arr_bar is not None and (_arr_bar.guitar_part or _sbar is None)
                              else (_sbar.guitar_part if _sbar is not None else "")),
                section_level=(_arr_bar.guitar_level if _arr_bar is not None
                               else (_sbar.guitar_level if _sbar is not None else 1.0)),
            )
        if (acoustic_part is not None and not bar_is_no_chord and _sbar is not None
                and _sbar.guitar == acoustic_part.instrument and _sbar.guitar_texture not in ("", "rest")):
            try:
                _ag_segs = [(s0, s1, c, tuple(chord_notes_for_guitar(c)) if c else ())
                            for s0, s1, c in _sounding_segments(sounding_chord if bar_is_hit else chord, pulses_per_bar)]
                _ag_next = None
                if next_chord and not is_no_chord_token(str(next_chord)):
                    _ag_nc = _sub_primary_chord(next_chord) if _sub_is_subdivided_bar(next_chord) else next_chord
                    _ag_nc = _sub_hit_underlying_chord(_ag_nc) if _sub_is_hit_token(_ag_nc) else _ag_nc
                    _ag_next = (str(_ag_nc), tuple(chord_notes_for_guitar(_ag_nc)))
                _ag_tex = _sbar.guitar_texture
                if guitar_part is not None:
                    # Beside the electric guitar (a guitar on Always in the Rock groove): a complementary part.
                    _ag_tex = _ag.beside_electric(_ag_tex, (_arr_bar.guitar_part if _arr_bar is not None and _arr_bar.guitar_part
                                                            else (_sbar.guitar_part or guitar_part.plan.part)))
                _ag.add_bar(
                    acoustic_part, texture=_ag_tex, role=_sbar.role, repeat_index=_sbar.repeat_index,
                    segments=_ag_segs, next_chord=_ag_next, bar_start=bar_start, pulse=pulse,
                    beats_per_bar=pulses_per_bar, bar_index=idx, intensity=intensity, is_hit=bar_is_hit,
                    swing=0.5 + swing_amt, section_level=_sbar.guitar_level,
                )
            except Exception as _ag_exc:  # never let the guitar break a take: it lays out from here
                _acoustic_error = f"{type(_ag_exc).__name__}: {_ag_exc}"
                acoustic_part = None

        def _pulse_chord(b_pos: float) -> str:
            if bar_is_hit:
                return sounding_chord
            if not bar_is_subdivided:
                return chord
            return _sub_chord_at_beat(chord, b_pos, beats_per_bar=pulses_per_bar)

        def _pulse_next_chord(b_pos: float) -> str | None:
            if not bar_is_subdivided:
                return next_chord
            return _sub_next_chord_at_beat(
                chord,
                b_pos,
                beats_per_bar=pulses_per_bar,
                fallback_next_bar_chord=next_chord,
            )

        # ----- Bass line ----------------------------------------------
        # Hit bars play exactly one short, accented attack on beat 1
        # (the "stab"); the rest of the bar lays out so the gap reads
        # as a stop-time break.
        # Funk bars write their own line (anchored one, kick-locked syncopation, pops,
        # dead notes, rests, pushes, N.C. gaps); hit / whole-N.C. bars keep the shared paths.
        funk_notes = (
            _funk_bass_bar(
                chord,
                next_chord,
                bar_patterns.get("kick_beats", []),
                np.random.default_rng(idx * 7919 + groove_seed * 131 + loop_seed),
                density=bass_density * (0.85 if role == "verse" else 1.0)
                * (section_tex.bass_density if section_tex is not None else 1.0),
                phrase_end=section_edge or int(event.get("bar_in_section", 0) or 0) % 4 == 3,
            )
            if style == "Funk groove" and pulses_per_bar == 4 and not bar_is_hit and not bar_is_no_chord
            else None
        )
        # Jazz walks its own line on the upright; a section texture's held roots or two-feel
        # and hit / N.C. bars keep the shared paths, on the same instrument.
        walk_notes = (
            _jazz_walk_bar(
                chord,
                next_chord,
                pulses_per_bar,
                jazz_bass_state,
                np.random.default_rng(idx * 7919 + groove_seed * 131 + loop_seed),
                phrase_start=int(event.get("bar_in_section", 0) or 0) % 4 == 0,
                phrase_end=section_edge or int(event.get("bar_in_section", 0) or 0) % 4 == 3,
            )
            if upright and pulses_per_bar in (3, 4) and not bar_is_hit and not bar_is_no_chord
            and tex_bass not in ("roots", "half")
            else None
        )
        if bar_is_hit and not bar_is_no_chord:
            stab_pitch = _bass_motion_pitch(
                sounding_chord, next_chord, style, 0, max(1, len(bass_hits))
            )
            t_stab = _humanize_time(
                bar_start,
                seed=idx * 41 + groove_seed + loop_seed,
                amount=humanize * 0.5,
                beat_len=pulse,
            )
            _stab_vol = _humanize_volume(0.16 * intensity, idx * 41 + loop_seed)
            if upright:
                _bv.add_upright_note(
                    upright_dest, sr, t_stab, pulse * 0.40, stab_pitch, _stab_vol * UPRIGHT_GAIN, 0.8,
                    seed=f"{groove_seed}:{idx}:stab", avoid=upright_takes,
                )
            else:
                _add_tone(audio, sr, t_stab, pulse * 0.40, stab_pitch, _stab_vol, "bass")
        elif tex_bass in ("roots", "half") and not bar_is_no_chord:
            # Section texture: roots held through each chord, or a two-feel.
            # Held notes carry far more energy than the groove's short ones: keep them under it.
            bass_vol = (
                (0.15 if song_profile.get("groove_based") else 0.11) * intensity * arr_char["bass_vol_mul"]
                * (0.6 if tex_bass == "roots" else 0.7)
            )
            for n, (b, beats, bass_pitch) in enumerate(_texture_bass_bar(chord, tex_bass, pulses_per_bar)):
                t_hit = _humanize_time(
                    _groove_time(bar_start, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                    seed=idx * 41 + n + groove_seed + loop_seed,
                    amount=humanize * 0.5,
                    beat_len=pulse,
                )
                _held_vol = _humanize_volume(bass_vol, idx * 41 + n + loop_seed)
                if upright:
                    # A decaying pluck carries less than a held tone at the same level.
                    _bv.add_upright_note(
                        upright_dest, sr, t_hit, max(0.05, beats * pulse), bass_pitch, _held_vol * UPRIGHT_GAIN * 1.5, 0.5,
                        seed=f"{groove_seed}:{idx}:{n}", avoid=upright_takes,
                    )
                else:
                    _add_tone(audio, sr, t_hit, max(0.05, beats * pulse), bass_pitch, _held_vol, "bass")
        elif walk_notes is not None:
            bass_vol = 0.11 * intensity * arr_char["bass_vol_mul"] * UPRIGHT_GAIN
            for n, (b, beats, bass_pitch, accent) in enumerate(walk_notes):
                t_hit = _humanize_time(
                    _groove_time(bar_start, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                    seed=idx * 41 + n + groove_seed + loop_seed,
                    amount=humanize * 0.5,
                    beat_len=pulse,
                )
                # Legato: each note rings up to the next, minus the finger coming off.
                _bv.add_upright_note(
                    upright_dest, sr, t_hit, max(0.05, beats * pulse - min(0.02, 0.05 * pulse)), bass_pitch,
                    _humanize_volume(bass_vol * accent, idx * 41 + n + loop_seed),
                    0.25 + 0.5 * accent,
                    seed=f"{groove_seed}:{idx}:{n}", avoid=upright_takes,
                )
        elif funk_notes is not None:
            bass_vol = (0.15 if song_profile.get("groove_based") else 0.11) * intensity * arr_char["bass_vol_mul"]
            for n, (b, beats, bass_pitch, accent) in enumerate(funk_notes):
                t_hit = _humanize_time(
                    _groove_time(bar_start, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                    seed=idx * 41 + n + groove_seed + loop_seed,
                    amount=humanize * 0.5,
                    beat_len=pulse,
                )
                _add_tone(
                    audio,
                    sr,
                    t_hit,
                    max(0.03, beats * pulse),
                    bass_pitch,
                    _humanize_volume(bass_vol * accent, idx * 41 + n + loop_seed),
                    "bass",
                )
        elif style in _lg.LATIN_STYLES and pulses_per_bar == 4 and not bar_is_no_chord:
            _latin_bar_fn = _samba_bass_bar if style == _lg.SAMBA else _tumbao_bass_bar
            _latin_kw = {"figure": _ap.samba_bass_figure(arr_plan, idx)} if (style == _lg.SAMBA and arr_plan is not None) else {}
            latin_notes = _latin_bar_fn(
                chord,
                next_chord,
                latin_bass_state,
                np.random.default_rng(idx * 7919 + groove_seed * 131 + loop_seed),
                bar_index=idx,
                density=bass_density * (0.85 if role == "verse" else 1.0)
                * (section_tex.bass_density if section_tex is not None else 1.0),
                **_latin_kw,
            )
            bass_vol = 0.11 * intensity * arr_char["bass_vol_mul"]
            for n, (b, beats, bass_pitch, accent) in enumerate(latin_notes):
                t_hit = _humanize_time(
                    _groove_time(bar_start, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                    seed=idx * 41 + n + groove_seed + loop_seed,
                    amount=humanize * 0.5,
                    beat_len=pulse,
                )
                _add_tone(
                    audio,
                    sr,
                    t_hit,
                    max(0.05, beats * pulse - min(0.03, 0.08 * pulse)),
                    bass_pitch,
                    _humanize_volume(bass_vol * accent, idx * 41 + n + loop_seed),
                    "bass_upright",
                )
        elif style == "Bossa nova" and not bar_is_no_chord:
            bossa_notes = _bossa_bass_bar(
                chord,
                next_chord,
                pulses_per_bar,
                bossa_bass_state,
                np.random.default_rng(idx * 7919 + groove_seed * 131 + loop_seed),
                density=bass_density * (0.85 if role == "verse" else 1.0)
                * (section_tex.bass_density if section_tex is not None else 1.0),
                phrase_end=section_edge or int(event.get("bar_in_section", 0) or 0) % 4 == 3,
            )
            bass_vol = 0.11 * intensity * arr_char["bass_vol_mul"]
            for n, (b, beats, bass_pitch, accent) in enumerate(bossa_notes):
                t_hit = _humanize_time(
                    _groove_time(bar_start, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                    seed=idx * 41 + n + groove_seed + loop_seed,
                    amount=humanize * 0.6,
                    beat_len=pulse,
                )
                # Legato: each note rings into the next one, minus a small breath.
                _add_tone(
                    audio,
                    sr,
                    t_hit,
                    max(0.05, beats * pulse - min(0.03, 0.08 * pulse)),
                    bass_pitch,
                    _humanize_volume(bass_vol * accent, idx * 41 + n + loop_seed),
                    "bass_upright",
                )
        else:
            hit_beats = list(bass_hits)
            seg_starts = [0.0]
            if bar_is_subdivided:
                # A chord that starts between two hits gets its own bass note on the beat it
                # starts (pushed chords already get an anticipation attack below).
                _subs = _sub_parse_subdivisions(chord, beats_per_bar=pulses_per_bar)
                seg_starts = [sum(float(s.weight) for s in _subs[:i]) for i in range(len(_subs))]
                hit_beats = sorted(set(hit_beats) | {
                    s for s, sub in zip(seg_starts, _subs)
                    if not sub.push and all(abs(s - h) > 0.01 for h in hit_beats)
                })
            sounded_segs: set[int] = set()
            for n, b in enumerate(hit_beats):
                if bar_is_no_chord:
                    break  # tacet — bass lays out for the whole bar
                pulse_chord = _pulse_chord(b)
                pulse_next = _pulse_next_chord(b)
                if is_no_chord_token(pulse_chord):
                    continue  # bar contains an N.C. sub-segment
                bass_pitch = _bass_motion_pitch(pulse_chord, pulse_next, style, n, len(hit_beats),
                                                beat=b, pulses_per_bar=pulses_per_bar)
                if bar_is_subdivided:
                    seg_i = sum(1 for s in seg_starts if s <= b + 0.01) - 1
                    if seg_i not in sounded_segs:
                        # The first note of each chord in the bar is that chord's bass (slash note).
                        sounded_segs.add(seg_i)
                        bass_pitch = _bass_register(bass_note(pulse_chord))
                bass_dur = pulse * (0.72 if style in ["Ballad", "Jazz swing"] else 0.50)
                bass_dur *= arr_char["bass_dur_mul"]
                if style == "Funk groove":
                    bass_dur = pulse * 0.18
                elif style == "Blues groove":
                    bass_dur = pulse * 0.62
                elif style == "Rock groove":
                    bass_dur = pulse * 0.36
                elif style in ("Pop groove", "Pop"):
                    bass_dur = pulse * 0.48
                elif style == "Bossa nova":
                    bass_dur = pulse * 0.58
                elif song_profile.get("pop_soul"):
                    bass_dur = pulse * 0.55
                elif song_profile.get("riff_driven"):
                    bass_dur = pulse * 0.42
                elif song_profile.get("groove_based"):
                    bass_dur = pulse * 0.36
                t_hit = _humanize_time(
                    _groove_time(bar_start, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                    seed=idx * 41 + n + groove_seed + loop_seed,
                    amount=humanize,
                    beat_len=pulse,
                )
                _add_tone(
                    audio,
                    sr,
                    t_hit,
                    bass_dur,
                    bass_pitch,
                    _humanize_volume(
                        (
                            0.16
                            if song_profile.get("riff_driven")
                            else 0.15
                            if song_profile.get("groove_based")
                            else 0.11
                        )
                        * intensity
                        * arr_char["bass_vol_mul"],
                        idx * 41 + n + loop_seed,
                    ),
                    "bass",
                )

        # ----- Chord comping -------------------------------------------
        if bar_is_hit and not bar_is_no_chord:
            # Single chord stab on beat 1, brighter and shorter than
            # a normal comping hit — the punctuation that makes a
            # hit bar sound like a band stop.
            stab_voicing = _kv.lead_voicing(_voicing_for_comp(sounding_chord, level, style, 0), prev_comp)
            prev_comp = stab_voicing or prev_comp
            stab_dur = pulse * 0.32
            stab_vol = 0.034 * intensity
            t_stab = _humanize_time(
                bar_start,
                seed=idx * 53 + loop_seed,
                amount=humanize * 0.4,
                beat_len=pulse,
            )
            _add_comp_chord(
                keys_bus, sr, t_stab, stab_dur, stab_voicing, stab_vol, comp_wave,
                beat=0, seed=idx * 53 + loop_seed, pulses_per_bar=pulses_per_bar,
            )
        else:
            # A "sustain" texture holds one chord per chord of the bar instead of the comp rhythm.
            comp_mode = section_tex.comp if section_tex is not None else "groove"
            _montuno_here = (
                latin_montuno and pianist is not None and not bar_is_no_chord and comp_mode != "sustain"
                and role not in ("intro", "outro")
            )
            if _montuno_here:
                _played = pianist.montuno_bar(
                    _sounding_segments(chord, pulses_per_bar), _bossa_next_head(next_chord), side=idx % 2,
                )
                pianist.perform(
                    keys_bus, sr, _played,
                    lambda b: _groove_time(bar_start, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                    pulse,
                    gain=0.06 * float(np.clip(intensity, 0.4, 1.3)),
                )
            elif pianist is not None and not bar_is_no_chord:
                _played = pianist.bar(
                    _sounding_segments(chord, pulses_per_bar),
                    _bossa_next_head(next_chord),
                    role=role,
                    quiet=comp_mode == "sustain",
                    bar_in_section=int(event.get("bar_in_section", 0) or 0),
                    section_bars=int(event.get("section_bars", 0) or 0),
                    section_end=bool(section_edge),
                    bar_index=idx + 1009 * loop_seed,
                    pulses_per_bar=pulses_per_bar,
                    lift=bool(section_tex is not None and section_tex.pad),
                    **({"comp": _sbar_rhythm.piano} if _sbar_rhythm is not None else {}),
                )
                pianist.perform(
                    keys_bus, sr, _played,
                    lambda b: _groove_time(bar_start, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                    pulse,
                    gain=0.06 * float(np.clip(intensity, 0.4, 1.3)),
                )
            comp_plan = [] if pianist is not None else (
                [(s0, c, e0 - s0) for s0, e0, c in _sounding_segments(chord, pulses_per_bar) if c is not None]
                if comp_mode == "sustain"
                else [(b, None, 0.0) for b in bar_patterns["comp_beats"]]
            )
            for comp_idx, (b, held_chord, held_beats) in enumerate(comp_plan):
                if bar_is_no_chord:
                    break  # tacet — chord comping lays out for the whole bar
                # Funk comps a pushed chord from where it sounds, with the bass line.
                comp_chord = held_chord or (
                    _funk_chord_at(chord, b) if funk_notes is not None and bar_is_subdivided else _pulse_chord(b)
                )
                if is_no_chord_token(comp_chord):
                    continue  # bar contains an N.C. sub-segment
                if comp_mode in ("groove", "sparse"):
                    if role == "verse" and comp_idx % 3 == 2 and not song_profile.get("anthem_rock"):
                        continue
                    if role == "intro" and comp_idx > 1:
                        continue
                dur = pulse * bar_patterns.get("comp_dur", 0.45)
                if role == "chorus":
                    dur *= 1.18 if song_profile.get("anthem_rock") else 1.15
                elif role == "bridge":
                    dur *= 0.95
                elif song_profile.get("latin_relaxed"):
                    dur *= 0.88
                # Voice-led into the comp register: nearest inversion / octave to
                # the previous chord, above the bass and below the lead.
                voicing = _kv.lead_voicing(_voicing_for_comp(comp_chord, level, style, comp_idx), prev_comp)
                prev_comp = voicing or prev_comp
                if section_tex is not None and section_tex.comp_extra_voice:
                    voicing = _sa.add_top_voice(voicing)
                comp_vol = 0.022 * intensity
                if role == "verse":
                    comp_vol *= 0.72
                elif role == "chorus":
                    comp_vol *= 1.14 if song_profile.get("anthem_rock") else 1.12
                if song_profile.get("riff_driven"):
                    head = _sub_primary_chord(comp_chord).split("/")[0]
                    if head.startswith("Dm"):
                        comp_vol *= 0.28
                    elif is_no_chord_token(comp_chord):
                        comp_vol = 0.0
                    else:
                        comp_vol *= 0.65
                if song_profile.get("groove_based"):
                    comp_vol *= 0.52
                    dur *= 0.62
                if song_profile.get("acoustic_unplugged"):
                    comp_vol *= 0.68 if role == "verse" else 0.88 if role == "chorus" else 0.78
                    dur *= 1.05 if role == "chorus" else 0.92
                if song_profile.get("vocal_ballad"):
                    comp_vol *= 0.55 if role == "verse" else 0.72
                    if role == "chorus":
                        comp_vol *= 1.08
                if song_profile.get("broadway_gospel"):
                    comp_vol *= 0.50 if role == "verse" else 0.65
                    if role == "pre":
                        comp_vol *= 0.78
                    if role == "chorus" or "ensemble" in str(section_name).lower():
                        comp_vol *= 1.10
                    dur *= 0.95
                if song_profile.get("disney_cinematic"):
                    comp_vol *= 0.48 if role == "verse" else 0.62
                    if role == "pre":
                        comp_vol *= 0.75
                    if role == "chorus":
                        comp_vol *= 0.85
                    if "final" in str(section_name).lower() or "ending" in str(section_name).lower():
                        comp_vol *= 1.05
                    dur *= 1.08
                if song_profile.get("piano_centric"):
                    comp_vol *= 0.58 if role == "verse" else 0.78
                    if role == "chorus" or "final" in str(section_name).lower():
                        comp_vol *= 1.06
                    dur *= 1.12
                if song_profile.get("alt_rock_ballad"):
                    comp_vol *= 0.72 if role == "verse" else 0.92
                    if role == "chorus":
                        comp_vol *= 1.06
                    if any(
                        k in str(section_name).lower()
                        for k in ("build", "instrumental", "ending", "final")
                    ):
                        comp_vol *= 1.05
                    dur *= 1.02 if role == "chorus" else 0.96
                if song_profile.get("jewish_traditional"):
                    comp_vol *= 0.62 if role == "verse" else 0.74
                    if "instrumental" in str(section_name).lower():
                        comp_vol *= 0.88
                    if "verse 4" in str(section_name).lower():
                        comp_vol *= 1.06
                    if "outro" in str(section_name).lower():
                        comp_vol *= 0.92
                    dur *= 1.10
                # ----- Style articulation ----------------------------
                # Shape the comp attack/sustain so each style's chords
                # read characteristically by ear, not just by timing.
                if style == "Funk groove":
                    # A "chank": one 16th, tight but long enough to hear the chord
                    # (the old 0.10-beat cap, then the stab cut, left ~33 ms clicks).
                    dur = pulse * 0.24
                elif style == "Rock groove":
                    dur = min(dur, pulse * 0.42)
                    comp_vol *= 1.50
                elif style == "Jazz swing":
                    comp_vol *= 0.48
                    dur = min(dur, pulse * 0.30)
                elif style == "Bossa nova":
                    comp_vol *= 0.72
                    dur *= 1.28
                elif style == _lg.SAMBA:
                    comp_vol *= 0.70
                    dur = min(dur, pulse * 0.30)  # partido alto: short, percussive chords
                elif style == _lg.LATIN_JAZZ:
                    comp_vol *= 0.74
                    dur = min(dur, pulse * 0.45)
                elif style == "Blues groove":
                    dur *= 1.38
                    comp_vol *= 1.18
                elif style in ("Pop groove", "Pop"):
                    comp_vol *= 0.68
                    dur = min(dur, pulse * 0.30)
                comp_vol *= arr_char["comp_vol_mul"]
                if song_profile.get("comp_stab") and style != "Funk groove":
                    dur *= 0.55
                    comp_vol *= 1.2
                if comp_mode == "sustain":
                    dur = held_beats * pulse * 0.95
                    comp_vol *= 0.45  # a held chord is far louder than a stab at the same level
                t_comp = _humanize_time(
                    _groove_time(bar_start, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                    seed=idx * 53 + comp_idx + loop_seed,
                    amount=humanize * 0.7,
                    beat_len=pulse,
                )
                # A comp chord is held no longer than its chord: ringing past the
                # bar line sounded the old harmony over the new one (Eb over Bb in
                # Bossa). Written anticipations come through push markers instead.
                dur = max(0.03, min(dur, bar_start + bar - t_comp - 0.01))
                _add_comp_chord(
                    keys_bus, sr, t_comp, dur, voicing, comp_vol, comp_wave,
                    beat=b, seed=idx * 53 + comp_idx + loop_seed, pulses_per_bar=pulses_per_bar,
                    roll=bool(style == "Ballad" and dur >= pulse * 0.5),
                )

        # Final-chorus layer: a quiet held chord an octave above the comp.
        if section_tex is not None and section_tex.pad and not bar_is_no_chord and not bar_is_hit:
            for s0, e0, c in _sounding_segments(chord, pulses_per_bar):
                if c is None:
                    continue
                pad_voicing = [] if pianist is not None else [n + 12 for n in _voicing_for_comp(c, level, style, 0) if n + 12 <= 96]
                _add_comp_chord(
                    keys_bus, sr, bar_start + s0 * pulse, max(0.05, (e0 - s0) * pulse * 0.95), pad_voicing,
                    0.008 * intensity, comp_wave,
                    beat=s0, seed=idx * 61 + loop_seed, pulses_per_bar=pulses_per_bar,
                )

        # ----- Strings (optional) ----------------------------------------
        # One sustained, voice-led chord per chord segment of the bar -- the
        # same segments the chord timeline highlights -- with a slow bow attack
        # and a release that overlaps the next chord. Laid out on N.C. / hit bars.
        if strings_bus is not None and not bar_is_no_chord and not bar_is_hit:
            if bar_is_subdivided:
                _segs = []
                _cursor = 0.0
                for _sub in _sub_parse_subdivisions(chord, beats_per_bar=pulses_per_bar):
                    _segs.append((_cursor, float(_sub.weight), _sub.chord))
                    _cursor += float(_sub.weight)
            else:
                _segs = [(0.0, float(pulses_per_bar), chord)]
            _s_level, _s_low, _s_high, _s_voices = _kv.strings_style(style)
            _s_role = {"verse": 0.82, "intro": 0.85, "pre": 0.95, "chorus": 1.1, "bridge": 0.95}.get(role, 0.9)
            for _beat0, _beats, _seg_chord in _segs:
                if is_no_chord_token(_seg_chord):
                    continue
                _tones = chord_notes(_sub_primary_chord(_seg_chord) or _seg_chord)
                _svoice = _kv.strings_voicing(_tones, prev_strings, style)
                prev_strings = _svoice or prev_strings
                _t0 = bar_start + _beat0 * pulse
                for _note in _svoice:
                    _kv.add_string_note(
                        strings_bus, sr, _t0, _beats * pulse, _note,
                        0.02 * _s_level * _s_role * min(1.25, intensity),
                    )

        # Hit / stop-time bars: drums lay out for the bar except for
        # one snare crack on beat 1 to punctuate the band-stab. The
        # kick + percussion blocks below are skipped via
        # ``bar_drums_silent``.
        bar_drums_silent = bar_is_hit or (plan is not None and not plan.plays("drums"))
        if bar_is_hit and (plan is None or plan.plays("drums")):
            _add_noise_hit(
                audio,
                sr,
                bar_start,
                0.060,
                0.040 * intensity,
                seed=idx * 67 + loop_seed,
            )

        # Bridge dropout: when the bridge starts on a tacet bar drop
        # the kit to kick + cross-stick only so the breakdown breathes.
        # The flag controls hat/snare/ghost suppression below.
        bar_bridge_breakdown = bar_is_bridge_dropout

        if not bar_drums_silent and not bar_bridge_breakdown and not drum_char.get("suppress_hats"):
            bar_open_ands = list(bar_patterns.get("hat_open_ands", hat_open_ands))
            if section_tex is not None and section_tex.open_hat_and4:
                bar_open_ands.append(3.5)
            for b in bar_patterns["hat_beats"]:
                hat_vol = (0.006 if style == "Ballad" else 0.010) * hat_mul * drum_char["hat_vol_mul"]
                if role == "chorus":
                    hat_vol *= 1.28
                if groove is not None:
                    hat_vol *= groove.hat_accent(b)
                if latin_bar is not None:
                    hat_vol *= latin_bar.hat_accent(b)
                is_open_hat = any(abs(b - oa) < 0.06 for oa in bar_open_ands)
                hat_t = _humanize_time(
                    _groove_time(bar_start, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                    seed=idx * 31 + int(b * 100) + loop_seed,
                    amount=humanize * 0.5,
                    beat_len=pulse,
                )
                if _kit_part is not None and _kit_part.cymbal in ("ride", "floor"):
                    on_beat = abs(float(b) - round(float(b))) < 1e-6
                    _seed_c = idx * 31 + int(b * 100) + loop_seed
                    if _kit_part.cymbal == "ride":
                        _add_ride(audio, sr, hat_t, hat_vol * intensity * _ROCK_RIDE_GAIN * (1.15 if on_beat else 0.85), seed=_seed_c)
                        continue
                    _kit_c = _ACTIVE_DRUM_KIT.get()
                    if _kit_c is not None:
                        _kit_c.tom(audio, hat_t, 40, 0.060 * intensity * _ROCK_FLOOR_GAIN * (1.0 if on_beat else 0.78), _seed_c)
                        continue
                if _kit_part is not None and _kit_part.cymbal == "wash":
                    is_open_hat = True  # a half-open hat on every stroke, each choked by the next
                    hat_vol *= _ROCK_WASH_GAIN
                if drum_char["use_ride"]:
                    # Spang-a-lang: loud downbeats, softer skip beats.
                    is_accent = float(b) == int(float(b))
                    ride_vol = hat_vol * (2.8 if is_accent else 1.0) * drum_char["ride_vol_mul"]
                    _add_ride(
                        audio,
                        sr,
                        hat_t,
                        ride_vol * intensity,
                        seed=idx * 31 + int(b * 100) + loop_seed,
                    )
                    continue
                hat_dur = 0.090 if is_open_hat else 0.028
                hat_vol_local = hat_vol
                if is_open_hat:
                    hat_vol_local *= 1.35
                _add_noise_hit(
                    audio,
                    sr,
                    hat_t,
                    hat_dur,
                    hat_vol_local * intensity,
                    seed=idx * 31 + int(b * 100) + (groove_seed % 997) + loop_seed,
                    tone=drum_char["hat_tone"],
                )

        if not bar_drums_silent and not bar_bridge_breakdown and not drum_char.get("suppress_snare"):
            for b in bar_patterns["snare_beats"]:
                snare_vol = 0.040 * intensity * drum_char["snare_vol_mul"]
                if song_profile.get("cross_stick") and style != "Bossa nova":
                    snare_vol *= 0.65
                _add_snare(
                    audio,
                    sr,
                    _groove_time(bar_start, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                    _humanize_volume(snare_vol, idx * 67 + int(b * 100) + loop_seed),
                    crack=drum_char["snare_crack"],
                    seed=idx * 67 + int(b * 100) + loop_seed,
                )

        if not bar_drums_silent and not bar_bridge_breakdown:
            for b in bar_patterns.get("ghost_snare", []):
                _add_snare(
                    audio,
                    sr,
                    _groove_time(bar_start, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                    0.014 * intensity * drum_char["snare_vol_mul"] * drum_char["ghost_vol_mul"],
                    crack=drum_char["snare_crack"] * 0.7,
                    seed=idx * 71 + int(b * 50) + loop_seed,
                )

        # Cross-stick keeps its 2/4 colouring even on a bridge
        # dropout — that's the only piece of the kit that stays so
        # the listener still has a pulse reference to count against.
        if not bar_drums_silent:
            cross_beats = bar_patterns.get("cross_stick", [])
            if bar_bridge_breakdown and not cross_beats:
                # Bridge bar without baked-in cross-stick gets a soft
                # 2 & 4 click so the dropout still has a pulse.
                cross_beats = [b for b in (1.0, 3.0) if b < pulses_per_bar]
            for b in cross_beats:
                _add_noise_hit(
                    audio,
                    sr,
                    _groove_time(bar_start, b, pulse, style),
                    0.050,
                    0.028 * intensity * drum_char["cross_stick_vol_mul"] * (0.85 if bar_bridge_breakdown else 1.0),
                    seed=idx * 73 + int(b * 40) + loop_seed,
                    tone=0.45,
                )

        if samba_strokes and not bar_drums_silent and not bar_bridge_breakdown:
            _se.play_bar(
                drum_bus if drum_bus is not None else audio,
                sr,
                idx,
                samba_strokes,
                lambda b, _bs=bar_start: _groove_time(_bs, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                intensity=intensity * _lp.style_gain(style),
            )
        if perc_hits and not bar_drums_silent and not bar_bridge_breakdown:
            _lp.play_bar(
                drum_bus if drum_bus is not None else audio,
                sr,
                perc_hits,
                lambda b, _bs=bar_start, _i=idx: _humanize_time(
                    _groove_time(_bs, b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                    seed=_i * 89 + int(b * 100) + loop_seed,
                    amount=humanize * 0.4,
                    beat_len=pulse,
                ),
                touch=(float(plan.drums.velocity) if plan is not None else 1.0),
                intensity=intensity * _lp.style_gain(style),
                seed=idx * 97 + loop_seed,
            )

        if not bar_drums_silent and section_tex is not None and section_tex.crash:
            _add_crash(audio, sr, bar_start, intensity, seed=idx)  # the ending hit
        elif not bar_drums_silent and _kit_part is not None and _kit_part.crash:
            _add_crash(audio, sr, bar_start, intensity, seed=idx)  # the last chorus re-crashes each phrase

        if not bar_drums_silent:
            kick_beats = bar_patterns["kick_beats"]
            if bar_bridge_breakdown:
                # Pull kicks down to just beat 1 (and beat 3 in 4/4)
                # so the bridge breakdown reads as dropout, not as a
                # full bar of drums under N.C.
                kick_beats = [b for b in kick_beats if b in (0.0, 2.0)]
            kick_vol_mul = 0.78 if bar_bridge_breakdown else 1.0
            for b in kick_beats:
                # Funk pushes its off-beats (bass, hats, snare); its kick takes the same
                # placement so a kick and the bass note on it land as one (they flammed
                # ~40 ms apart).
                kick_t = (
                    _groove_time(bar_start, b, pulse, style, swing=swing_amt, pocket=pocket_offset)
                    if style == "Funk groove"
                    else bar_start + b * pulse
                )
                _add_kick(
                    audio,
                    sr,
                    _humanize_time(
                        kick_t,
                        seed=idx * 83 + int(b * 10) + loop_seed,
                        amount=humanize * 0.35,
                        beat_len=pulse,
                    ),
                    _humanize_volume(
                        0.095 * intensity * kick_mul * kick_vol_mul * drum_char["kick_vol_mul"]
                        * (latin_bar.kick_accent(b) if latin_bar is not None else 1.0),
                        idx * 83 + loop_seed,
                    ),
                    punch=drum_char["kick_punch"],
                    seed=idx * 83 + int(b * 10) + loop_seed,
                )

        # ----- Mid-bar bass anticipation pickup -------------------
        # On the "and of 4" (last off-beat of the bar) play a short
        # chromatic-approach note toward the next bar's chord root.
        # This is the classic "walk-up into the change" that bass
        # players add to glue the bar line. Only fires when:
        #   * the next bar exists and has a *different* root,
        #   * the current bar isn't tacet/hit/subdivided (those have
        #     their own logic),
        #   * the style is one where this groove fits (skip Ballad
        #     which prefers held notes).
        try:
            if (
                next_chord
                and not bar_is_no_chord
                and not bar_is_hit
                and not bar_is_subdivided
                and funk_notes is None  # the funk bar writes its own walk-in on the "a" of 4
                and walk_notes is None
                and tex_bass not in ("roots", "half")  # held roots / two-feel: no walk-up
                and style not in ("Ballad", "Bossa nova")  # Bossa writes its own "and" of 4
                and style not in _lg.LATIN_STYLES  # so do Samba (the "a" pickups) and the tumbao
            ):
                cur_root = bass_note(sounding_chord)
                # ``next_chord`` may itself be a hit/tacet/subdivided
                # token; resolve to a sounding chord head before
                # asking for its root.
                if _sub_is_hit_token(next_chord):
                    nxt_head = _sub_hit_underlying_chord(next_chord)
                elif _sub_is_subdivided_bar(next_chord):
                    nxt_head = _sub_primary_chord(next_chord)
                elif is_no_chord_token(next_chord):
                    nxt_head = None
                else:
                    nxt_head = next_chord
                if nxt_head:
                    nxt_root = bass_note(nxt_head)
                    if (cur_root % 12) != (nxt_root % 12):
                        # Half-step chromatic approach toward the
                        # next downbeat, in the octave it is played
                        # (C2 .. B2), not the one nearest this root.
                        here = _bass_register(cur_root)
                        target = _bass_register(nxt_root)
                        approach_pitch = (
                            target - 1 if target > here else target + 1
                        )
                        pickup_b = max(0.0, pulses_per_bar - 0.5)
                        t_pickup = _humanize_time(
                            _groove_time(
                                bar_start, pickup_b, pulse, style,
                                swing=swing_amt, pocket=pocket_offset,
                            ),
                            seed=idx * 113 + loop_seed,
                            amount=humanize * 0.6,
                            beat_len=pulse,
                        )
                        # Volume scales gently so the pickup doesn't
                        # eclipse the downbeat that follows.
                        _add_tone(
                            audio,
                            sr,
                            t_pickup,
                            pulse * 0.30,
                            approach_pitch,
                            _humanize_volume(
                                0.055 * intensity, idx * 113 + loop_seed
                            ),
                            "bass",
                        )
        except Exception:
            # Pickup is purely decorative — never let an unexpected
            # chord-token form (e.g. a custom non-standard symbol)
            # break the synth. Silently skip and continue.
            pass

        _kit = _ACTIVE_DRUM_KIT.get()
        _kit_next_role = _section_role(next_event.get("section") or "") if next_event else ""
        if _kit is not None and not bar_drums_silent and not bar_bridge_breakdown and not bar_is_no_chord:
            _drum_kit.play_extras(
                _kit,
                audio,
                _drum_kit.bar_extras(
                    _drum_kit.BarContext(
                        style=style,
                        bar_in_section=int(event.get("bar_in_section", 0) or 0),
                        role=role,
                        next_role=_kit_next_role,
                        ends_section=bool(section_edge),
                        pulses_per_bar=float(pulses_per_bar),
                        drums=str(section_tex.drums) if section_tex is not None else "",
                        song_seed=_kit_song_seed,
                        bar_index=idx,
                        fill_rate=float(plan.drums.fills) if plan is not None else 1.0,
                        # The section plan's fill size (not for a jam drummer asked to leave space: their own rate).
                        fill=(_arr_bar.fill if _arr_bar is not None else (
                            _sbar_rhythm.fill if _sbar_rhythm is not None and (plan is None or float(plan.drums.fills) >= 1.0)
                            else "")),
                        move_rate=(_arr_bar.move_rate if _arr_bar is not None else 1.0),
                    )
                ),
                lambda _b: _groove_time(bar_start, _b, pulse, style, swing=swing_amt, pocket=pocket_offset),
                intensity,
                idx * 89 + loop_seed,
            )

        # Phrase-end fill inside a section (the groove's lighter version).
        if (
            groove is not None
            and _kit is None  # the kit's drummer plays its own moves, at no fixed interval
            and groove.phrase_fill_bars
            and not (section_tex is not None and section_tex.drums in ("hats", "minimal", "ending"))
            and not section_edge
            and not bar_drums_silent
            and not bar_is_no_chord
            and (int(event.get("bar_in_section", 0) or 0) + 1) % groove.phrase_fill_bars == 0
        ):
            _add_groove_fill(
                audio, sr, bar_start, pulse, pulses_per_bar, groove.fill, intensity * 0.8,
                seed_base=idx, light=True,
            )

        # Breakdown recovery: first downbeat after a bridge gets a
        # crash + sub-tone so the band-back-in moment lands. We do
        # this *before* the section-edge fill check so the crash
        # sits cleanly under any pickup that follows.
        if is_breakdown_recovery and not bar_is_no_chord:
            _add_breakdown_recovery_crash(
                audio,
                sr,
                bar_start,
                pulse,
                intensity,
                seed_base=idx,
                root_midi=next(
                    (_bass_register(bass_note(c)) for _s0, _e0, c in _sounding_segments(sounding_chord, pulses_per_bar)
                     if c is not None),
                    None,
                ),
            )

        if section_edge:
            # Estimate the *next* section's intensity so the fill
            # engine can size the roll appropriately (bigger fill
            # before a chorus, more so for the final chorus).
            next_section_name = next_event.get("section") if next_event else ""
            next_role_for_fill = _section_role(next_section_name)
            next_arr_mul = _arrangement_intensity_overlay(idx + 1, next_role_for_fill, arr_ctx)
            next_intensity_estimate = (
                _section_intensity(next_section_name, style) * next_arr_mul
            )
            into_final_chorus = (
                next_role_for_fill == "chorus"
                and arr_ctx.is_final_chorus_event(idx + 1)
            )
            if groove is None:
                _add_section_transition_fill(
                    audio,
                    sr,
                    bar_start,
                    pulse,
                    pulses_per_bar,
                    style,
                    role,
                    next_event,
                    intensity,
                    seed_base=idx,
                    next_intensity=next_intensity_estimate,
                    is_into_final_chorus=into_final_chorus,
                )
            elif not bar_drums_silent:
                if not (_kit is not None and _drum_kit.replaces_section_fill(style, next_role_for_fill)):
                    _add_groove_fill(
                        audio, sr, bar_start, pulse, pulses_per_bar, groove.fill,
                        intensity * max(0.7, min(1.3, next_intensity_estimate)), seed_base=idx,
                    )
                if next_role_for_fill == "chorus" and groove.fill != "none" and (_kit is None or style != "Jazz swing"):
                    _add_crash(audio, sr, bar_start + bar, intensity * (1.3 if into_final_chorus else 1.0), seed=idx)
            tail = max(0.0, pulses_per_bar - 0.45)
            tail_chord = _pulse_chord(tail)
            tail_next = next_chord if not bar_is_subdivided else (
                _sub_primary_chord(next_chord) if next_chord else None
            )
            # Skip the pickup bass note if this bar (or its tail
            # segment) is tacet — N.C. bars shouldn't suddenly fire a
            # bass attack just because a section ends.
            # Bossa's and Funk's own bar lines already lead into the next section.
            if (not bar_is_no_chord and not is_no_chord_token(tail_chord) and style != "Bossa nova"
                    and style not in _lg.LATIN_STYLES and funk_notes is None and walk_notes is None and tex_bass not in ("roots", "half")):
                approach = _bass_motion_pitch(tail_chord, tail_next, style, len(bass_hits) - 1, len(bass_hits))
                _add_tone(audio, sr, bar_start + tail * pulse, pulse * 0.25, approach, 0.075 * intensity, "bass")
            _add_noise_hit(
                audio,
                sr,
                bar_start + (tail + 0.2) * pulse,
                0.050,
                0.018 * intensity,
                seed=idx * 101,
            )
            if (
                not bar_is_no_chord
                and next_event
                and _section_role(next_event.get("section")) == "chorus"
                and style != "Bossa nova"
                and style not in _lg.LATIN_STYLES
                and funk_notes is None
                and walk_notes is None
                and tex_bass not in ("roots", "half")
            ):
                # A pickup into the chorus on its first root (a fixed C3 clashed in most keys).
                _chorus_head = _bossa_next_head(next_chord)
                if _chorus_head is not None:
                    _add_tone(audio, sr, bar_start + (tail + 0.33) * pulse, 0.09,
                              _bass_register(bass_note(_chorus_head)) + 12, 0.055, "bass")

        # Pushed-chord anticipations: when a sub-chord inside this bar is
        # marked with ``push`` (e.g. ``"C:3.5|D:0.5p"``) the synth bass
        # / comp grid above won't fire on the off-beat, so we add a
        # single extra attack a half-beat *before* its written start
        # time to give the chord change an audible anticipation.
        if bar_is_subdivided:
            push_subs = _sub_parse_subdivisions(chord, beats_per_bar=pulses_per_bar)
            if any(s.push for s in push_subs):
                beat_cursor = 0.0
                for sub in push_subs:
                    if sub.push and beat_cursor > 0:
                        push_b = max(0.0, beat_cursor - 0.5)
                        # Bossa's and Funk's bar lines already play the pushed chord.
                        if (style != "Bossa nova" and style not in _lg.LATIN_STYLES and funk_notes is None
                                and walk_notes is None and tex_bass not in ("roots", "half")):
                            push_pitch = _bass_motion_pitch(
                                sub.chord, None, style, 0, 1
                            )
                            _add_tone(
                                audio,
                                sr,
                                bar_start + push_b * pulse,
                                pulse * 0.42,
                                push_pitch,
                                0.085 * intensity,
                                "bass",
                            )
                        push_voicing = [] if pianist is not None else _kv.lead_voicing(_voicing_for_comp(sub.chord, level, style, 0), prev_comp)
                        prev_comp = push_voicing or prev_comp
                        _add_comp_chord(
                            keys_bus, sr, bar_start + push_b * pulse, pulse * 0.55, push_voicing,
                            0.020 * intensity, comp_wave,
                            beat=push_b, seed=idx * 59 + loop_seed, pulses_per_bar=pulses_per_bar,
                        )
                    beat_cursor += float(sub.weight)

    _finish_kit = _ACTIVE_DRUM_KIT.get()
    if _finish_kit is not None:
        _finish_kit.flush()  # the held hi-hat hits, with chokes, join the drums before the mix is levelled
    _ts.stage("bars")

    # Memory (2026-12-14): every stage below is bit-identical to the whole-array code it replaced (the same values
    # summed in the same order); full-length scratch copies are avoided and each bus is released once it is in the mix.
    # tests/test_backing_render_memory_20261214.py pins the rendered PCM.
    _checkpoint()
    _has_upright = upright_bus is not None
    del upright_dest  # an alias of the upright's bus (or of the mix): it must not keep either alive
    if upright_bus is not None:
        _bv.add_finished_upright_bus(audio, upright_bus, sr)  # == audio += _bv.finish_upright_bus(upright_bus, sr)
        _ts.release(upright_bus)
        upright_bus = None
    # Keys bus level per style, relative to the rhythm section (bass + drums):
    # the old per-style comp multipliers were tuned for a sustained organ and
    # left the piano at 0.05x the rhythm in Jazz and 0.2x in Pop / Bossa.
    # The band is levelled against the rhythm section as it has always been (bass + drums at today's level).
    if drum_bus is not None and _bb.enabled():
        # Band Balance's path, exactly as it always measured (its takes stay byte-identical).
        _rhythm_rms = float(np.sqrt(_loud_mean_square(_SumBus(audio, drum_bus))))  # == np.mean((audio + drum_bus) ** 2)
    else:
        _rhythm_rms = _bus_sum_rms(audio, drum_bus)  # chunked: no full-length sum with the voicing's float32 bus
    _keys_rms = _rms(keys_bus)
    if _rhythm_rms > 1e-6 and _keys_rms > 1e-6:
        _target = _KEYS_BALANCE.get(style, 0.55) * float(song_profile.get("keys_level", 1.0))
        if _has_upright:
            _target *= _bv.KEYS_LIFT  # the trio's balance with the recorded upright (bass under piano and drums)
        if plan is not None and plan.plays("keys") and not plan.plays("bass"):
            _target = _KEYS_OVER_BEAT  # a duo with no bass player: the keys lead, the beat sits under them
        keys_bus *= float(np.clip(_target * _rhythm_rms / _keys_rms, 0.25, 12.0))
    if strings_bus is not None:
        _strings_rms = _rms(strings_bus)
        if _rhythm_rms > 1e-6 and _strings_rms > 1e-6:
            # Supportive, never on top: a fraction of the piano's level, and
            # less where the style's groove needs the space (strings_style).
            _s_target = (
                _KEYS_BALANCE.get(style, 0.55)
                * 0.55
                * _kv.strings_style(style)[0]
                * float(song_profile.get("strings_level", 1.0))
            )
            strings_bus *= float(np.clip(_s_target * _rhythm_rms / _strings_rms, 0.05, 20.0))
    _checkpoint()
    guitar_bus = None
    # The guitars' EQ'd buses are read a slice at a time (backing_eq.FilteredBus: the float32 source + the filter's
    # state, exactly the values of the whole-array filter); diagnostics renders (layers) keep full arrays.
    _lazy_guitar = layers is None
    if guitar_part is not None:
        # The guitar has its own layer; the piano moves behind it.
        import backing_eq as _eq

        _g32 = guitar_part.finish()
        guitar_part = None  # its tone buses go with it
        guitar_bus = (_eq.FilteredBus(_g32, sr, _guitar_slot_eq()) if _lazy_guitar
                      else _eq.apply_f64(_g32, sr, _guitar_slot_eq()))  # == _eq.apply(_g32.astype(np.float64), ...)
        del _g32
        _guitar_rms = _rms(guitar_bus)
        if _rhythm_rms > 1e-6 and _guitar_rms > 1e-6:
            keys_bus *= _ROCK_KEYS_BEHIND_GUITAR
            _scale_bus(guitar_bus, float(np.clip(_ROCK_GUITAR_BALANCE * _rhythm_rms / _guitar_rms, 0.05, 20.0)))
    if acoustic_part is not None:
        # The acoustic / archtop guitar in its own slot, levelled against the rhythm section; the piano a touch behind it.
        import backing_eq as _eq

        _a32 = acoustic_part.finish()
        acoustic_part.bus = None  # the part's own float32 bus (finish returns it, or the archtop's amplified copy)
        _ac_bus = (_eq.FilteredBus(_a32, sr, _ag.slot_eq(acoustic_part.instrument)) if _lazy_guitar
                   else _eq.apply_f64(_a32, sr, _ag.slot_eq(acoustic_part.instrument)))
        del _a32
        _ac_rms = _rms(_ac_bus)
        if _rhythm_rms > 1e-6 and _ac_rms > 1e-6:
            keys_bus *= _ACOUSTIC_KEYS_BEHIND_GUITAR
            _scale_bus(_ac_bus, float(np.clip(_ag.BALANCE.get(acoustic_part.instrument, 0.4) * _rhythm_rms / _ac_rms, 0.05, 20.0)))
            if guitar_bus is None:
                guitar_bus = _ac_bus
            else:  # both guitars (== guitar_bus + _ac_bus)
                guitar_bus = _as_array(guitar_bus)
                _add_into(guitar_bus, _ac_bus)
        del _ac_bus
    if plan is not None and not plan.plays("keys"):
        keys_bus[:] = 0.0  # a band without keys (a Rock trio): the comping lays out entirely
    _dv_stats = None
    _checkpoint()
    if drum_bus is not None and not _bb.enabled():
        # The kit at the style's level against the harmony instruments (bass, piano, guitar, strings), measured in
        # chunks and applied in place; the horns are then levelled against the band WITH these drums.
        _dv_stats = _dv.place_drums_in_place(drum_bus, (audio, keys_bus, guitar_bus, strings_bus), sr, style=str(style),
                                             intensity=(plan.intensity if plan is not None else "Medium"))
        # Into the mix now and released before the horns render (their stage is the render's memory peak). The kit's
        # redirect held the bus too: every hit (the held hats included) has been placed by now.
        audio += drum_bus
        _ts.release(drum_bus)
        drum_bus = None
        if _style_kit is not None:
            _style_kit.redirect = None
    # The harmony layers join the mix now, in the order the final mix has always added them (rhythm, keys, guitar,
    # strings), when nothing else is added between them: the horn stage below measures the band as that same sum
    # (_band_segment adds the parts in this order), so the values are identical and the buses are released before
    # the horns render. Diagnostics renders (layers) and Band Balance (drums placed after the horns) keep the old path.
    _early_mix = layers is None and drum_bus is None
    _checkpoint()
    _pre_stats = None
    if _early_mix:
        _pre_stats = dict(
            rhythm_rms=_rms(audio), keys_rms=_rms(keys_bus),
            strings_rms=_rms(strings_bus) if strings_bus is not None else 0.0,
            guitar_rms=0.0,
        )
        audio += keys_bus
        _ts.release(keys_bus)
        keys_bus = None
        if guitar_bus is not None:
            # Its RMS (diagnostics) and its place in the mix in one read of the bus: each value is added to the mix
            # exactly as audio += guitar_bus would (elementwise), while the same values are summed for the RMS.
            def _mix_in(start, seg, _dest=audio):
                _dest[start : start + len(seg)] += seg

            _pre_stats["guitar_rms"] = float(np.sqrt(_loud_mean_square(guitar_bus, on_leaf=_mix_in)))
            _ts.release(getattr(guitar_bus, "src", guitar_bus))
            guitar_bus = None
        if strings_bus is not None:
            audio += strings_bus
            _ts.release(strings_bus)
            strings_bus = None
    _checkpoint()
    _ts.stage("band")
    _horn_plan, _horn_arr = plan, arr_plan
    if horns and plan is None and pulses_per_bar == 4:
        # A song's Horn section (backing_catalog_horns): the quintet's horns, placed by the song's own sections.
        import backing_catalog_horns as _ch

        _cat = _ch.render_setup(horns, chord_list, cycle_len, style=str(style), seed=int(_kit_song_seed or 0) or zlib.crc32(
            repr((song_title, song_artist, style, [e.get("chord") for e in chord_list[:cycle_len]])).encode("utf-8", "replace")),
            instrumentation=take_instrumentation,  # the take's one plan (made before the band rendered)
            song_title=song_title,  # the song arranger picks a curated song's band by its title
            song_artist=song_artist,  # ... and a catalog song's genre rules by title + artist
            instruments=instruments)  # the musician's Backing instruments (Off / Always winds)
        if _cat is not None:
            _horn_plan, _horn_arr = _cat
    elif plan is not None and instruments and getattr(plan, "horns", ()):
        # A jam's band: its Off winds' parts are left out (owner 2026-12-12: no stand-in; the other horn plays its own
        # part exactly as written; none left = no horns).
        if not any(_bi.plays(instruments, h) for h in plan.horns):
            _horn_plan = None
    _silenced_winds = _bi.silenced(instruments) if instruments else frozenset()
    horns_bus = _horn_background(_horn_plan, chord_list, bar, pulse, pulses_per_bar, sr, len(audio), _rhythm_rms,
                                 style=style, swing=swing_amt, seed=_kit_song_seed, arrangement=_horn_arr,
                                 band_parts=(audio, keys_bus, guitar_bus, strings_bus), silenced=_silenced_winds)
    try:  # what this take played, for the Backing instruments block's "playing" marks (backing_instruments)
        _played: set[str] = set()
        if horns_bus is not None:
            _arr_w = [w for _b, ws in (getattr(_horn_arr, "winds", ()) or ()) for w in (ws or ())]
            _played.update(_arr_w or (getattr(_horn_plan, "horns", ()) or ()))
        if guitar_part is not None:
            _played.add("electric_guitar")
        if acoustic_part is not None:
            _played.add(str(getattr(take_instrumentation[0], "band_guitar", "") or ""))
        if strings_bus is not None:
            _played.add("strings")
        if pulses_per_bar == 4 and _bi.plays(instruments, "latin_percussion") and (
                (style == _lg.SAMBA and _se.enabled()) or _lp.plays(style)):
            _played.add("latin_percussion")
        _bi.record_playing(song_title, style, instruments, _played)
    except Exception:
        pass
    _ts.stage("horns")
    _balance_stats = None
    _checkpoint()
    if drum_bus is not None:
        # The drums take their place under the music (backing_band_balance): softer cymbals, rounded attacks, a
        # per-style perceived level against piano, bass, guitar, strings and horns.
        # Memory (2026-11-28): the musical layers' mix is summed in place, measured, and released before the drum
        # bus is shaped, and the drum bus is released once it is in the mix -- the same numbers, a lower peak.
        _music = audio + keys_bus
        for _bus in (guitar_bus, strings_bus, horns_bus):
            if isinstance(_bus, np.ndarray):
                _music += _bus
            elif _bus is not None:  # a guitar read a slice at a time (FilteredBus)
                _add_into(_music, _bus)
        _music_lufs = _bb.music_loudness(_music, sr)
        del _music
        _mix_key = _bb.SAMBA_ENSEMBLE if (style == _lg.SAMBA and _se.enabled() and pulses_per_bar == 4) else str(style)
        _placed, _balance_stats = _bb.place_drums(
            drum_bus, None, sr, style=_mix_key, intensity=(plan.intensity if plan is not None else "Medium"),
            music_lufs=_music_lufs,
        )
        drum_bus = None
        audio += _placed
        del _placed
    LAST_MIX_STATS.clear()
    if _pre_stats is not None:
        LAST_MIX_STATS.update(_pre_stats)
    else:
        LAST_MIX_STATS.update(
            rhythm_rms=_rms(audio),
            keys_rms=_rms(keys_bus),
            strings_rms=_rms(strings_bus) if strings_bus is not None else 0.0,
            guitar_rms=_rms(guitar_bus) if guitar_bus is not None else 0.0,
        )
    if sec_bars is not None:
        LAST_MIX_STATS["section_plan"] = _sacc.take_plan_tag(take_instrumentation[0])  # diagnostics: which plan played
        # Diagnostics for listening checks: each section block's role, guitar texture, drum / bass variation, winds.
        LAST_MIX_STATS["section_plan_detail"] = " | ".join(
            f"{s.role}:{s.guitar_texture or '-'}:d{s.drum_variation}:b{s.bass_variation}:{'+'.join(s.winds) or '-'}"
            f":{s.wind_part}" for s in getattr(take_instrumentation[0], "sections", ()))
    if acoustic_part is not None:
        LAST_MIX_STATS["acoustic_guitar"] = acoustic_part.instrument
    if _acoustic_error:
        LAST_MIX_STATS["acoustic_guitar_error"] = _acoustic_error
    if horns_bus is not None:
        LAST_MIX_STATS["horns_rms"] = _rms(horns_bus)
        LAST_MIX_STATS.update(LAST_MIX_STATS_PENDING)
    if _balance_stats:
        LAST_MIX_STATS.update({f"balance_{k}": v for k, v in _balance_stats.items() if v is not None})
    if _dv_stats:
        LAST_MIX_STATS.update({k: v for k, v in _dv_stats.items() if v is not None})
    want = {"rhythm", "keys", "strings", "guitar", "horns"} if layers is None else set(layers)
    if "rhythm" not in want:
        audio[:] = 0.0
    if keys_bus is not None and "keys" in want:  # None: already in the mix (_early_mix)
        audio += keys_bus
    keys_bus = None
    if guitar_bus is not None and "guitar" in want:
        _add_into(audio, guitar_bus)
    guitar_bus = None
    if strings_bus is not None and "strings" in want:
        audio += strings_bus
    strings_bus = None
    if horns_bus is not None and "horns" in want:
        audio += horns_bus
        _ts.release(horns_bus)
    horns_bus = None
    if _style_kit is not None:
        _style_kit.redirect = None  # the kit's view of the mix (every hit has been placed)
    _checkpoint()
    import backing_loudness as _loud

    if _ts.active() is not None:
        # A long take: the soft clip and the master run on the mix as it is read, and the 16-bit take is written
        # straight to its WAV (the same values as the two steps below and the 16-bit conversion after them).
        return _master_stored_take(audio, sr, layers), sr
    for _s in range(0, len(audio), 1 << 18):  # == audio = np.tanh(audio): nothing else reads the mix before it
        np.tanh(audio[_s : _s + (1 << 18)], out=audio[_s : _s + (1 << 18)])
        _checkpoint()

    if layers is None and _loud.loudness_mode():
        # One loudness for every full-mix take, peaks held under the ceiling (MUSIC_BACKING_LOUDNESS=match).
        # The master is written into the mix itself (owned): no second full-length array. A float32 mix
        # (MUSIC_BACKING_MIX_FLOAT32) is mastered into a new float64 take, so the output is not rounded twice.
        audio, _loud_stats = _loud.master(audio, sr, owned=audio.dtype == np.float64)
        LAST_MIX_STATS.update({f"master_{k}": float(v) for k, v in _loud_stats.items()})
        return audio, sr
    if audio.dtype != np.float64:
        audio = audio.astype(np.float64)
    audio = audio / (np.max(np.abs(audio)) + 1e-9) * 0.86
    return audio, sr


def _master_stored_take(audio, sr: int, layers) -> "_ts.StoredTake":
    """``np.tanh`` + the master + :func:`_pcm16`, read from the mix a chunk at a time into a WAV file."""
    import tempfile

    import backing_loudness as _loud

    path = _ts._WAV_PATH.get()
    if not path:
        fd, path = tempfile.mkstemp(prefix="bk-take-", suffix=".wav", dir=_ts.scratch_dir())
        os.close(fd)
    n = len(audio)
    try:
        if layers is None and _loud.loudness_mode():
            stats = _loud.master_to_wav(audio, sr, path)
            LAST_MIX_STATS.update({f"master_{k}": float(v) for k, v in stats.items()})
        else:
            top = 0.0
            for s in range(0, n, _ts.CHUNK):
                top = max(top, float(np.max(np.abs(np.tanh(audio[s : s + _ts.CHUNK])))))
            with _loud.wav_writer(path, sr, n) as wf:
                for s in range(0, n, _ts.CHUNK):
                    y = np.tanh(np.asarray(audio[s : s + _ts.CHUNK], dtype=np.float64)) / (top + 1e-9) * 0.86
                    wf.writeframes(memoryview((y * 32767).astype(np.int16)).cast("B"))
    except BaseException:
        if os.path.exists(path):
            os.unlink(path)
        raise
    _ts.release(audio)
    _ts.stage("master")
    return _ts.StoredTake(path, n, sr)


# The horn section sits under the rhythm section and the piano: a background, never the lead.
HORNS_BALANCE = 0.42
# Two horns, levelled on the part where they play (their rests do not count): the same place as the
# quartet's tenor pad, whose line never rests.
TWO_HORNS_BALANCE = 0.42
# The trumpet over the tenor: the lead a little forward of the lower horn (K-weighted, measured on the
# quintet's pads and figures; see tests/test_jazz_quintet.py).
TWO_HORN_TRIM = {"trumpet": 1.0, "tenor": 0.9, "trombone": 0.9,
                 # 2026-12-12: the BE2 batch 2 winds, each line set by its sounding RMS: the bright, high ones sit a
                 # little back (they read louder than their RMS), the baritone a touch under the section it supports.
                 "alto": 0.92, "soprano": 0.85, "baritone": 0.9, "clarinet": 0.88, "flute": 0.8}


def _rms(x: np.ndarray) -> float:
    """``float(np.sqrt(np.mean(x ** 2)))`` for a float64 bus, bit-identical, without the full-length squared copy."""
    import backing_loudness as _loud

    return float(np.sqrt(_loud.mean_square(x)))


class _SumBus:
    """``a + b`` read a slice at a time (for :func:`backing_loudness.mean_square`: no full-length sum)."""

    def __init__(self, a: np.ndarray, b: np.ndarray):
        self.a, self.b = a, b

    def __len__(self) -> int:
        return len(self.a)

    def __getitem__(self, key) -> np.ndarray:
        return self.a[key] + self.b[key]


def _loud_mean_square(x, **kw) -> float:
    import backing_loudness as _loud

    return _loud.mean_square(x, **kw)


def _scale_bus(bus, gain: float) -> None:
    """``bus *= gain`` for an array or a :class:`backing_eq.FilteredBus` (the same multiplication, applied as read)."""
    if isinstance(bus, np.ndarray):
        bus *= gain
    else:
        bus.scale(gain)


def _as_array(bus) -> np.ndarray:
    if isinstance(bus, np.ndarray):
        return bus
    if _ts.active() is not None:  # a long take: the filtered bus goes to the disk, not to one full-length array
        out = _ts.zeros(len(bus), np.float64)
        for s in range(0, len(bus), _ts.CHUNK):
            e = min(len(bus), s + _ts.CHUNK)
            out[s:e] = bus[s:e]
        return out
    return bus.materialize()


def _add_into(dest: np.ndarray, bus, chunk: int = 1 << 18) -> None:
    """``dest += bus`` (elementwise, so the same values when a lazy bus is added a slice at a time)."""
    if isinstance(bus, np.ndarray):
        dest += bus
        return
    for s in range(0, len(dest), chunk):
        e = min(len(dest), s + chunk)
        dest[s:e] += bus[s:e]


def _bus_sum_rms(a: np.ndarray, b: np.ndarray | None, chunk: int = 1 << 18) -> float:
    """RMS of ``a + b`` (``b`` may be None or float32) in chunks: the full-length sum is never built."""
    if b is None:
        return _rms(a) if len(a) else 0.0
    n = min(len(a), len(b))
    acc = 0.0
    for s in range(0, n, chunk):
        _checkpoint()
        seg = np.asarray(a[s:s + chunk], dtype=np.float64) + b[s:s + chunk]
        acc += float(np.dot(seg, seg))
    return float(np.sqrt(acc / max(1, n)))


def _sounding_rms(x: np.ndarray, sr: int, within_db: float = 40.0) -> float:
    """RMS of the 50 ms frames where ``x`` plays (within ``within_db`` of its loudest frame): rests do not count."""
    hop = max(1, int(0.05 * sr))
    m = len(x) // hop
    if m == 0:
        return 0.0
    # A block of frames at a time (2026-12-14): each frame's mean is its own row's sum, so the values are identical
    # to the whole-array form, without its float64 copy and squared copy.
    fr = np.empty(m)
    rows = max(1, (1 << 18) // hop)
    for r0 in range(0, m, rows):
        _checkpoint()
        r1 = min(m, r0 + rows)
        fr[r0:r1] = np.sqrt(np.mean(np.asarray(x[r0 * hop : r1 * hop], dtype=np.float64).reshape(r1 - r0, hop) ** 2, axis=1))
    top = float(fr.max())
    if top <= 1e-9:
        return 0.0
    on = fr > top * 10 ** (-float(within_db) / 20.0)
    return float(np.sqrt(np.mean(fr[on] ** 2)))


def _two_horn_background(plan, chord_list, bar, pulses_per_bar, pulse, sr, n, rhythm_rms, *, style, swing, seed, arrangement=None,
                         band_parts=None, silenced=frozenset()):
    """The quintet's two horns (``plan.horns``, top first) arranged phrase by phrase (backing_horn_arranger)."""
    import backing_horn_arranger as _arr
    import backing_horns as _bh

    top, bottom = plan.horns[0], plan.horns[1]
    if not (_bh.available(top) and _bh.available(bottom)):
        return None
    bars = []
    for idx, event in enumerate(chord_list):
        segs = tuple((str(ch), float(s0), float(e0)) for s0, e0, ch in _sounding_segments(str(event.get("chord") or ""), pulses_per_bar)
                     if ch and e0 > s0)
        bars.append(_arr.ArrBar(index=idx, start_sec=idx * bar, beat_sec=pulse, chords=segs, beats=float(pulses_per_bar),
                                bar_in_section=int(event.get("bar_in_section", -1)) if "bar_in_section" in event else -1,
                                section_bars=int(event.get("section_bars", 0) or 0)))
    # Where the band puts its off-beat 8th: straight for bossa, the drums' own swing otherwise.
    swing_at = 0.5 if style == "Bossa nova" else min(0.7, 0.5 + float(swing or 0.0) + (0.12 if style == "Jazz swing" else 0.0))
    weights = None
    if arrangement is not None:
        # The arrangement plan decides what each phrase may be (rests in an intro or a solo, harmony in a chorus).
        weights = {b.index: b.horn_weights for b in arrangement.bars if b.horn_weights}
        dynamics = {b.index: b.horn_dynamic for b in arrangement.bars if b.horn_weights}
    # A song's Horn section (backing_catalog_horns) plans every phrase itself and writes its phrases as horn-section
    # figures (backing_catalog_horn_lines: lines, fills, riffs, pickups; a trombone third part where its pack is).
    # The jam path below is the quintet's arranger exactly as before.
    _catalog = bool(getattr(arrangement, "catalog_horns", False)) and hasattr(arrangement, "write")
    _seed = int(seed or 0) or zlib.crc32(repr([e.get("chord") for e in chord_list]).encode("utf-8", "replace"))
    if _catalog:
        arr = arrangement.write(bars, horns=(top, bottom), swing=swing_at, seed=_seed)
        _names, _env_phrases = tuple(arr.notes), list(arr.envelope)
    else:
        arr = _arr.arrange(bars, top=top, bottom=bottom, intensity=plan.intensity, mood=plan.mood, level=plan.level,
                           phrase_weights=weights, phrase_dynamics=(dynamics if arrangement is not None else None),
                           swing=swing_at, seed=_seed)
        _names, _env_phrases = (top, bottom), list(arr.phrases)
    bus = _ts.zeros(n, _mix_dtype())
    for name in _names:
        if name in silenced or name not in arr.notes:
            continue  # switched Off (backing_instruments): its part is left out, the others play theirs as written
        line = _bh.render_line(arr.notes[name], sr, gain=1.0, seconds=n / sr, seed=f"quintet-{name}", instrument=name)
        if line is None:
            continue
        r = _sounding_rms(line, sr)
        if r > 1e-9:
            # == bus[:m] += line[:m] * (...), a chunk at a time
            m, trim = min(n, len(line)), TWO_HORN_TRIM.get(name, 1.0) / r
            for s in range(0, m, _ts.CHUNK):
                e = min(m, s + _ts.CHUNK)
                seg = line[s:e] * trim
                bus[s:e] += seg
                del seg
        _ts.release(line)
        del line
    horns_rms = _sounding_rms(bus, sr)
    if rhythm_rms > 1e-6 and horns_rms > 1e-9:
        bus *= float(np.clip(TWO_HORNS_BALANCE * rhythm_rms / horns_rms, 0.0, 50.0))
    # Level 3: every phrase at its role's loudness against the band (with or without the arrangement plan's roles).
    _extra_lu = float(getattr(arrangement, "extra_lu", 0.0) or 0.0) if _catalog else 0.0
    bus = _horn_presence_envelope(bus, sr, bar, arrangement, _env_phrases, n, band_parts=band_parts,
                                  style=style, intensity=str(plan.intensity or "Medium"),
                                  **({"extra_lu": _extra_lu} if _extra_lu else {}), **({"song": True} if _catalog else {}))
    LAST_MIX_STATS_PENDING["horn_textures"] = list(arr.phrases)
    if _catalog:
        LAST_MIX_STATS_PENDING["catalog_horns"] = True
        LAST_MIX_STATS_PENDING["horn_figures"] = list(arr.figures)
        LAST_MIX_STATS_PENDING["horn_note_counts"] = list(arr.counts)
        LAST_MIX_STATS_PENDING["horn_parts"] = list(_names)
    return bus


# Horn presence by section (user approval 2026-11-29, local experiment): the quintet was clear only in the heads and
# all but silent under the solos (answers 14-34 LU under the band). The opening and closing heads come forward a
# little; an answer or pad under a soloist is brought up to a floor under the rest of the band in that phrase (not
# under the horns' own level: the band plays louder under a solo, so a horn-relative floor never acted) and capped
# under it -- still behind the soloist and the heads, never a second lead. Rests stay rests. Needs the arrangement
# plan's roles (head / solo_pass / out_head).
#
# Level 3 (user, 2026-11-30, after the Cloud review of 10efdc42: "musically appropriate horn levels, not simply louder
# horns"). Level 2 lifted the heads by a fixed 3.5 dB and set answers against the band by RMS: measured, the closing
# head reached 2.8-3.8 LU under the WHOLE band and 1.0 LU in a Ballad -- a second lead. Each phrase is now set to a
# target loudness against the rest of the band (BS.1770 K-weighted, the horns measured on their notes, the band on the
# same stretch), by its role in the form and its texture, then moved by style and intensity, never above a ceiling:
#   heads (opening / closing) - the tune, clearly heard, still under the band;
#   answers under a soloist - softer, leaving the soloist room;
#   pads / sustained beds - behind the piano and bass;
#   Ballads especially restrained; Heavy a little more energy, never louder than the ceiling.
HORN_TARGET_LU = {
    ("head", "lead"): -6.5, ("head", "answer"): -9.5, ("head", "bed"): -9.5,
    ("solo", "lead"): -11.0, ("solo", "answer"): -12.5, ("solo", "bed"): -14.0,
    ("other", "lead"): -8.5, ("other", "answer"): -11.5, ("other", "bed"): -12.5,
}
HORN_STYLE_OFFSET_LU = {"Ballad": -3.0, "Bossa nova": -1.5, "Latin jazz": -0.5}
HORN_INTENSITY_OFFSET_LU = {"Light": -1.0, "Medium": 0.0, "Heavy": 1.0}
HORN_CEILING_LU = -5.0  # no phrase, in any style or intensity, closer than this to the rest of the band
# A SONG's Horn section (backing_catalog_horns; 2026-12-12, owner: "far too quiet ... clearly audible and musically
# recognizable within the ensemble ... not simply a uniform gain increase"). Measured on 79865cff: every playing
# phrase reached its target, and the targets (-10 to -16 LU under the band) read as background noise. A song's horns
# are a section of the band, not a jam's backing behind a soloist: their own table, still ordered by role (a head's
# lead line forward, answers next, beds behind), still under a ceiling. The Style Jam / Generator quintet keeps
# HORN_TARGET_LU.
HORN_TARGET_LU_SONG = {
    ("head", "lead"): -3.5, ("head", "answer"): -5.5, ("head", "bed"): -6.5,
    ("solo", "lead"): -6.0, ("solo", "answer"): -7.5, ("solo", "bed"): -9.0,
    ("other", "lead"): -4.0, ("other", "answer"): -6.0, ("other", "bed"): -7.5,
}
HORN_CEILING_LU_SONG = -2.5
HORN_GAIN_RANGE_DB_SONG = (-18.0, 14.0)  # the higher targets need more lift for a thin single-wind line
HORN_GAIN_RANGE_DB = (-18.0, 9.0)  # how far one phrase may be moved from the section's balanced level
_LEAD_TEXTURES = frozenset({"soli", "riff", "call", "hits", "feature"})
_BED_TEXTURES = frozenset({"pad", "staggered", "solo_pad"})
_HORN_ENVELOPE_RAMP_SEC = 0.03


def horn_phrase_target_lu(role: str, texture: str, *, style: str = "", intensity: str = "Medium",
                          extra_lu: float = 0.0, song: bool = False) -> float | None:
    """The phrase's target loudness against the rest of the band (LU), or None for a rest. ``extra_lu`` (a song's
    Horn section only, backing_catalog_horns): a further style offset, still under the ceiling."""
    tex = str(texture or "")
    if tex == "rest":
        return None
    try:
        import backing_arrangement_plan as _plan

        where = "head" if role in (_plan.HEAD, _plan.OUT_HEAD) else ("solo" if role == _plan.SOLO_PASS else "other")
    except ImportError:
        where = "other"
    if tex in _BED_TEXTURES:
        kind = "bed"
    elif tex == "response" or (where == "solo" and tex == "call"):
        kind = "answer"
    elif where == "head" or tex in _LEAD_TEXTURES:
        kind = "lead"
    else:
        kind = "answer"
    table = HORN_TARGET_LU_SONG if song else HORN_TARGET_LU
    base = table.get((where, kind), table[(where, "bed")])  # a new texture never fails a render
    t = base + HORN_STYLE_OFFSET_LU.get(str(style), 0.0) + HORN_INTENSITY_OFFSET_LU.get(str(intensity), 0.0)
    if extra_lu:
        t += float(extra_lu)
    return min(HORN_CEILING_LU_SONG if song else HORN_CEILING_LU, t)


def _band_segment(parts, a, e):
    """The band parts' sum over ``[a, e)`` (a segment-length array; the full-length sum is never built)."""
    seg = None
    for part in parts or ():
        if part is None or len(part) <= a:
            continue
        x = np.asarray(part[a:e], dtype=np.float64)
        if seg is None:
            seg = x.copy()
        else:
            seg[: len(x)] += x
    return seg


def _band_segment_rms(parts, a, e, sr):
    """Sounding RMS of the band parts' sum over ``[a, e)``, without building the full-length sum."""
    seg = None
    for part in parts or ():
        if part is None or len(part) <= a:
            continue
        x = np.asarray(part[a:e], dtype=np.float64)
        if seg is None:
            seg = x.copy()
        else:
            seg[: len(x)] += x
    return _sounding_rms(seg, sr) if seg is not None else 0.0


def _horn_presence_envelope(bus, sr, bar_sec, arrangement, phrases, n, band_parts=None, *, style="", intensity="Medium",
                            extra_lu=0.0, song=False):
    """``bus`` with each phrase set to its role's target loudness against the rest of the band (smooth at the joins).

    ``phrases`` are ``(first_bar, texture)`` (``first_bar`` may be fractional: a song's Horn section phrase that starts
    with a pickup in the bar before it); ``arrangement`` gives each bar's role (head / solo pass / out head) when
    the plan is on (without it every phrase is judged by its texture). ``band_parts`` are the rest of the band's buses
    as they will sound (with the drums when they are mixed in); without them the bus is left as it is. Memory: one
    gain per phrase and short ramps at the joins, applied in place -- no full-length gain envelope.
    """
    import backing_loudness as _bl

    if not phrases or not band_parts or _sounding_rms(bus, sr) <= 1e-9:
        return bus
    roles = {int(b.index): str(b.role or "") for b in getattr(arrangement, "bars", ()) or ()}
    last_bar = max(max(roles) + 1 if roles else 0, int(np.ceil(n / sr / bar_sec)))
    lo_db, hi_db = HORN_GAIN_RANGE_DB_SONG if song else HORN_GAIN_RANGE_DB
    spans = []  # (a, e, gain)
    for k, (first, texture) in enumerate(phrases):
        end_bar = phrases[k + 1][0] if k + 1 < len(phrases) else last_bar
        a, e = int(first * bar_sec * sr), min(n, int(end_bar * bar_sec * sr))
        if e <= a:
            continue
        g = 1.0
        # A song's Horn section may start a phrase a beat or two early (its pickup): the role is the phrase's own bar's.
        _role_bar = int(first) if first == int(first) else int(first) + 1
        target = horn_phrase_target_lu(roles.get(_role_bar, ""), str(texture), style=style, intensity=intensity,
                                       **({"extra_lu": extra_lu} if extra_lu else {}), **({"song": True} if song else {}))
        if target is not None:
            band = _band_segment(band_parts, a, e)
            l_h = float(_bl.integrated_lufs(bus[a:e], sr))
            l_b = float(_bl.integrated_lufs(band, sr)) if band is not None else float("-inf")
            del band
            if np.isfinite(l_h) and np.isfinite(l_b):
                g = 10 ** (float(np.clip(target - (l_h - l_b), lo_db, hi_db)) / 20.0)
        spans.append((a, e, g))
    if not spans:
        return bus
    ramp = max(1, int(_HORN_ENVELOPE_RAMP_SEC * sr))
    for i, (a, e, g) in enumerate(spans):
        bus[a:e] *= g
        if i + 1 < len(spans) and ramp > 1:
            # Crossfade the step at the join: [b - ramp, b) goes from this phrase's gain to the next one's.
            b, g2 = spans[i + 1][0], spans[i + 1][2]
            s = max(a, b - ramp)
            if b > s and g > 0:
                bus[s:b] *= np.linspace(1.0, g2 / g, b - s, endpoint=False)
    if spans[0][0] > 0:
        bus[: spans[0][0]] *= spans[0][2]
    return bus


# Filled by the horn writer during a render and copied into LAST_MIX_STATS (which is cleared after it runs).
LAST_MIX_STATS_PENDING: dict = {}


def _horn_background(plan, chord_list, bar, pulse, pulses_per_bar, sr, n, rhythm_rms, *, style="", swing=0.0, seed=0, arrangement=None,
                     band_parts=None, silenced=frozenset()):
    """The horn background for a plan that plays horns (``MUSIC_HORNS``), else None.

    One horn (the Jazz quartet's tenor): a guide-tone pad. Two horns (the Jazz quintet's trumpet and
    tenor): :func:`_two_horn_background`. Built from the take's own bars (each bar starts at
    ``idx * bar``, its chords from ``_sounding_segments``), so the parts follow the form, repeats and
    pushes exactly as the band does.
    """
    LAST_MIX_STATS_PENDING.clear()
    if plan is None or not plan.plays("horns"):
        return None
    import backing_horns as _bh

    if not _bh.enabled():
        return None
    if len(getattr(plan, "horns", ()) or ()) > 1:
        return _two_horn_background(plan, chord_list, bar, pulses_per_bar, pulse, sr, n, rhythm_rms,
                                    style=style, swing=swing, seed=seed, arrangement=arrangement, band_parts=band_parts,
                                    silenced=silenced)
    if any(h in silenced for h in (getattr(plan, "horns", ()) or ())):
        return None  # the quartet's one horn is switched Off (backing_instruments)
    spans = []
    for idx, event in enumerate(chord_list):
        for s0, e0, ch in _sounding_segments(str(event.get("chord") or ""), pulses_per_bar):
            if ch and e0 > s0:
                spans.append(_bh.ChordSpan(chord=str(ch), start_sec=idx * bar + s0 * pulse,
                                           dur_sec=(e0 - s0) * pulse, beats=float(e0 - s0)))
    if not spans:
        return None
    velocity = {"Light": 0.45, "Medium": 0.6, "Heavy": 0.75}.get(str(plan.intensity), 0.6)
    notes = _bh.sustained_background(spans, voices=1, beats_per_bar=pulses_per_bar, velocity=velocity)
    line = _bh.render_line(notes, sr, gain=1.0, seconds=n / sr, seed="horns")
    if line is None:
        return None
    bus = _ts.zeros(n, _mix_dtype())
    for s in range(0, min(n, len(line)), _ts.CHUNK):
        e = min(n, len(line), s + _ts.CHUNK)
        bus[s:e] = line[s:e]
    _ts.release(line)
    del line
    horns_rms = _rms(bus)
    if rhythm_rms > 1e-6 and horns_rms > 1e-6:
        bus *= float(np.clip(HORNS_BALANCE * rhythm_rms / horns_rms, 0.05, 50.0))
    # Level 3: the quartet's tenor is a sustained bed -- behind the piano and bass, judged every four bars.
    n_bars = max(1, len(chord_list))
    bus = _horn_presence_envelope(bus, sr, bar, arrangement, [(b, "pad") for b in range(0, n_bars, 4)], n,
                                  band_parts=band_parts, style=style, intensity=str(plan.intensity or "Medium"))
    return bus


def _pcm16(audio) -> np.ndarray:
    """``(audio * 32767).astype(np.int16)``, bit-identical, a chunk at a time (no full-length float64 copy)."""
    audio = np.asarray(audio)
    if audio.ndim != 1 or audio.dtype != np.float64:
        return (audio * 32767).astype(np.int16)
    out = np.empty(len(audio), dtype=np.int16)
    for s in range(0, len(audio), 1 << 18):
        _checkpoint()
        out[s : s + (1 << 18)] = (audio[s : s + (1 << 18)] * 32767).astype(np.int16)
    return out


def pcm16_wav_bytes_from_float(audio, sr=44100):

    return _wav_bytes_from_pcm16(_pcm16(audio), sr)


def _wav_bytes_from_pcm16(pcm: np.ndarray, sr=44100) -> bytes:
    """A mono 16-bit WAV of ``pcm`` (int16): the same bytes ``pcm16_wav_bytes_from_float`` has always written."""

    out = io.BytesIO()

    with wave.open(out, "wb") as wf:

        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)

        wf.writeframes(memoryview(pcm).cast("B"))  # the same bytes as pcm.tobytes(), without the copy

    out.seek(0)

    return out.getvalue()


@guarded_render
def _generate_take(
    chords,
    bpm=100,
    loops=1,
    style="Pop groove",
    level="Intermediate",
    song_title: str = "",
    song_artist: str = "",
    time_signature: str = "4/4",
    *,
    mood: str = "",
    intensity: str = "",
    musical_profile=None,
    strings: bool = False,
    performance=None,
    horns=None,
    instruments: str = "",
):
    """The take as (samples, rate), or a :class:`backing_take_storage.StoredTake` for a long one."""

    if musical_profile is None and (mood or intensity):
        try:
            from backing_musical_profile import resolve_backing_musical_profile

            musical_profile = resolve_backing_musical_profile(
                style=style,
                mood=mood,
                intensity=intensity,
                tempo=int(bpm),
                level=level,
                time_signature=time_signature,
            )
        except ImportError:
            musical_profile = None

    out = synthesize_chords_to_numpy(
        chords,
        bpm=bpm,
        loops=loops,
        style=style,
        level=level,
        song_title=song_title,
        song_artist=song_artist,
        time_signature=time_signature,
        musical_profile=musical_profile,
        strings=bool(strings),
        **({"performance": performance} if performance is not None else {}),
        # A song's Horn section (backing_catalog_horns); without one the call is exactly as before.
        **({"horns": tuple(horns)} if horns else {}),
        # The musician's Backing instruments (backing_instruments); "" = exactly as before.
        **({"instruments": str(instruments)} if instruments else {}),
    )
    return out[0] if isinstance(out[0], _ts.StoredTake) else out


def generate_backing_track(
    chords,
    bpm=100,
    loops=1,
    style="Pop groove",
    level="Intermediate",
    song_title: str = "",
    song_artist: str = "",
    time_signature: str = "4/4",
    *,
    mood: str = "",
    intensity: str = "",
    musical_profile=None,
    strings: bool = False,
    performance=None,
    horns=None,
    instruments: str = "",
):

    audio = _generate_take(
        chords, bpm, loops, style, level, song_title, song_artist, time_signature, mood=mood, intensity=intensity,
        musical_profile=musical_profile, strings=strings, performance=performance, horns=horns,
        instruments=instruments,
    )
    if isinstance(audio, _ts.StoredTake):
        try:
            with open(audio.path, "rb") as fh:
                return fh.read()
        finally:
            os.unlink(audio.path)
    audio, sr = audio
    pcm = _pcm16(audio)
    del audio  # the float mix is released before the WAV's bytes are built (memory, 2026-12-14)
    return _wav_bytes_from_pcm16(pcm, sr)


def generate_backing_track_to_file(path, chords, **kwargs) -> int:
    """:func:`generate_backing_track` written to ``path`` (the same bytes); returns the WAV's size.

    A long take (backing_take_storage) goes from the disk to the file without ever being one object in memory; any
    other take is rendered as always and its bytes written. The file appears whole or not at all."""
    path = str(path)
    part = path + ".part"
    try:
        with _ts.wav_path(part):
            audio = _generate_take(chords, **kwargs)
        if not isinstance(audio, _ts.StoredTake):
            with open(part, "wb") as fh:
                fh.write(_wav_bytes_from_pcm16(_pcm16(audio[0]), audio[1]))
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.unlink(part)
    return os.path.getsize(path)


def backing_bytes_to_float(
    chords,
    bpm=100,
    style="Pop groove",
    level="Intermediate",
    time_signature: str = "4/4",
    *,
    song_title: str = "",
    song_artist: str = "",
    strings: bool = False,
    horns=None,
    instruments: str = "",
):
    """One pass of the backing as float audio (Multitrack's monitor backing, exports). With the song's identity,
    strings, horns and Backing instruments (owner 2026-12-12: Multitrack creates the same band as the Backing page);
    without them, exactly as before."""
    y, _sr = synthesize_chords_to_numpy(
        chords,
        bpm=bpm,
        loops=1,
        style=style,
        level=level,
        time_signature=time_signature,
        **({"song_title": str(song_title)} if song_title else {}),
        **({"song_artist": str(song_artist)} if song_artist else {}),
        **({"strings": True} if strings else {}),
        **({"horns": tuple(horns)} if horns else {}),
        **({"instruments": str(instruments)} if instruments else {}),
    )
    return y


def wav_bytes_from_float(audio, sr=44100):

    return pcm16_wav_bytes_from_float(audio, sr)
