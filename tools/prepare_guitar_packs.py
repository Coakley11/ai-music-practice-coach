"""Build the BE2 guitar packs: ``assets/instruments/{acoustic_guitar_steel,acoustic_guitar_nylon,archtop_guitar}``.

usage::

    python -I tools/prepare_guitar_packs.py list  PACK                    # the source files PACK needs (reads nothing)
    python -I tools/prepare_guitar_packs.py build PACK SOURCE_DIR OUT_DIR [--license FILE] [--sums FILE] [--channel sum|0|1]
                                                [--octave-check refuse|warn]

PACK is ``acoustic_guitar_steel``, ``acoustic_guitar_nylon`` or ``archtop_guitar``. SOURCE_DIR holds the untouched
recordings (never committed; see the sample sourcing agent's ``PACK_PLAN.md`` / ``licensing_manifest.json`` of 2026-12-07
and ``assets/instruments/INSTRUMENT_LICENSES.md``):

* ``acoustic_guitar_steel`` -- Meta Steel Guitar (Meta Open Sound, CC0), the 48 kHz / 24-bit stereo WAVs of release
  ``meta-steel-guitar-v1.0.0`` (asset ``meta-open-sound-meta-steel-guitar-wav.zip``), as one flat folder of
  ``INSGuitarSteel_String<S>_Vel0<1|2|3>_<note>_01.wav``. ``list`` prints the 69 names and a regex for
  ``remote_zip.py get`` (single members by HTTP range request; the WAVs are only in the zip).
* ``acoustic_guitar_nylon`` -- Meta Nylon Guitar (CC0), release ``meta-nylon-guitar-v1.0.0``, the same layout:
  ``INSGuitarNylon_String<S>_Vel01Finger|Vel02Pick|Vel03Pick_<note>_01.wav`` (66 files).
* ``archtop_guitar`` -- Shinyguitar by Karoryfer Lecolds (``sfzinstruments/karoryfer.shinyguitar`` @ 57243cca, CC0), the
  magnetic PICKUP signal: ``SOURCE_DIR/Samples/electric/*_2.wav`` (or the same files flat in SOURCE_DIR), 44.1 kHz / 24-bit
  mono. ``list`` prints the 117 raw-file URLs.

The LICENSE copied into the pack is ``--license`` (default ``SOURCE_DIR/LICENSE``); it is copied unchanged and the build
refuses to run without it. ``--sums`` (default ``SOURCE_DIR/SHA256SUMS`` when present) checks every file used against
the library's own SHA-256 list.

What is kept (exactly PACK_PLAN.md sections 1, 2 and 8):

* steel: a zone every 2 semitones, MIDI 40-84 (23 zones), ONE string per zone by the first-position rule a player
  follows (``STRINGS``: low E 40-44, A 46-48, D 50-54, G 56-58, B 60-62, high E 64-84), all three recorded layers
  (Vel01 / Vel02 / Vel03 at velocity 0.35 / 0.6 / 0.85), one take each: 69 files, about 7.0 MB.
* nylon: the same rule, MIDI 40-82 (22 zones; B5 = 83 is played from A#5), layers Vel01Finger (fingerstyle) / Vel02Pick
  (light pick) / Vel03Pick (firm pick) -- techniques, not only levels: 66 files, about 5.9 MB. The high-E string reads
  progressively flat up the neck (E4 -8, C5 -14, B5 -36 cents measured): every take's own measured ``cents`` corrects it on
  playback.
* archtop: all 17 recorded notes (Db2-C6, MIDI 37-84, every 3 semitones; one step is 2), layers vl1 / vl3 / vl4 (velocity
  0.4 / 0.65 / 0.9, a three-layer ramp like ``electric_guitar``), round robins rr1 and rr2: 102 notes; plus ``dead`` (the
  muted strokes ``mute_strings1-4`` and ``mute_string1-6``, rr1: 10 files) and ``release`` (5 fret-hand release noises):
  about 6.1 MB.

Processing (the tenor sax / brass / wind packs' helpers, imported unchanged: ``onset_of``, ``measure_cents``,
``octave_ok``, the 4 ms pre-roll with a 3 ms fade-in, a 0.95 peak). What is the guitars' own:

* one signal: steel and nylon sum L+R (their channels correlate 0.98-1.00 / 0.80-0.99; ``--channel 0|1`` takes one
  channel instead, e.g. if the nylon's sum sounds hollow), the archtop is mono already; 48 kHz is resampled to 44.1 kHz;
* a plucked note keeps its attack (no ``ease_attack``: the pick IS the note); it is cut ``cut_sec`` after the onset
  (steel / nylon 4.0 s at or below MIDI 59 and 3.0 s above, archtop 3.0 s) -- or earlier where the string has already
  decayed under -75 dB -- with a natural-decay fade (an exponential curve over the last ``DECAY_FADE_SEC``);
* the pitch of every note is measured (searched over +-0.8 semitone) and the file is REFUSED when it is more than half a
  semitone from its mapped note or fails the octave check, as the brass tool does;
* ``gain`` brings each take to its layer's median pluck loudness (RMS of the first 0.3 s) across the zones, the layers
  squeezed into ``MAX_LAYER_SPREAD_DB`` keeping their order; dead strokes sit ``DEAD_LEVEL_DB`` and release noises
  ``RELEASE_LEVEL_DB`` under the loudest layer;
* mono 16-bit 44.1 kHz FLAC, ``manifest.json`` (``sr``, ``source``, ``range``, ``zones[key, layers[velocity, name,
  takes[file, cents, gain, onset_sec, seconds, source_file, string]]]``, ``dead``, ``release``), ``README.md`` and the
  library's ``LICENSE``. Sizes are printed per file and for the pack.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

SR = 44100
PITCH_SPAN = 0.8  # semitones searched around the mapped note
REJECT_CENTS = 50.0  # more than half a semitone away: the file is refused
MAX_LAYER_SPREAD_DB = 9.0  # guitar layers are genuine dynamics: kept wider than the horns' 8 dB
MIN_LAYER_STEP_DB = 2.0  # each velocity layer at least this much under the next firmer one
DECAY_FADE_SEC = 0.6
DECAY_FLOOR_DB = -75.0  # a note that has died under this (re its peak) is cut there (+50 ms)
PLUCK_SEC = 0.3  # the pluck's loudness window
NOISE_FADE_SEC = 0.010
DEAD_LEVEL_DB = -4.0  # a muted stroke, against the loudest layer's pluck
RELEASE_LEVEL_DB = -34.0  # a fret-hand release noise: barely there, as the electric guitar's
REF_RMS = 0.12  # the loudest layer's median pluck plays at this RMS (the horn packs' convention)

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
META_PC = ("C", "Cs", "D", "Ds", "E", "F", "Fs", "G", "Gs", "A", "As", "B")  # Meta's file names: sharps as "s"
META_NAME = re.compile(r"^INSGuitar(Steel|Nylon)_String(LowE|A|D|G|B|HighE)_Vel0([123])(Finger|Pick)?_([A-G]s?)(\d)_(\d+)\.wav$")
# First position (PACK_PLAN sections 1-2; Meta's own SFZ uses the same rule): the lowest string that reaches the
# note at fret 4 or below, the high E string from E4 up.
STRINGS = ((40, 44, "LowE"), (45, 49, "A"), (50, 54, "D"), (55, 58, "G"), (59, 63, "B"), (64, 88, "HighE"))
OPEN = {"LowE": 40, "A": 45, "D": 50, "G": 55, "B": 59, "HighE": 64}
META_RELEASE = "https://github.com/facebookincubator/Meta-open-sound/releases/download/{tag}/{asset}"
SHINY_RAW = "https://raw.githubusercontent.com/sfzinstruments/karoryfer.shinyguitar/57243cca85277dbcc120ce17c6178032f93c80f3/Samples/electric/{name}"
# Shinyguitar's notes (file stem -> MIDI): C4 = 60.
SHINY_NOTES = (("db2", 37), ("e2", 40), ("gb2", 42), ("a2", 45), ("c3", 48), ("eb3", 51), ("gb3", 54), ("a3", 57),
               ("c4", 60), ("eb4", 63), ("gb4", 66), ("a4", 69), ("c5", 72), ("eb5", 75), ("gb5", 78), ("a5", 81),
               ("c6", 84))

SPECS = {
    "acoustic_guitar_steel": dict(
        kind="meta", lib="Steel", keys=tuple(range(40, 85, 2)), range=(40, 84),
        layers={1: 0.35, 2: 0.6, 3: 0.85}, layer_names={1: "Vel01", 2: "Vel02", 3: "Vel03"}, suffix={1: "", 2: "", 3: ""},
        release_tag="meta-steel-guitar-v1.0.0", asset="meta-open-sound-meta-steel-guitar-wav.zip",
        source="Steel-string acoustic guitar, Meta Steel Guitar (Meta Open Sound), CC0",
        title="Steel-string acoustic guitar",
        library="Meta Steel Guitar, Meta Open Sound (`facebookincubator/Meta-open-sound`, "
                "`systems/instruments/meta-steel-guitar`)",
        commit="514c926efecdb3c7812bf00eedf8e5c8d61dd681",
        credit="Optional (not required): Steel-string guitar samples from Meta Steel Guitar, Meta Open Sound "
               "(github.com/facebookincubator/Meta-open-sound), CC0 1.0.",
        expected_mb=7.0,
    ),
    "acoustic_guitar_nylon": dict(
        kind="meta", lib="Nylon", keys=tuple(range(40, 83, 2)), range=(40, 83),
        layers={1: 0.35, 2: 0.6, 3: 0.85}, layer_names={1: "fingerstyle (Vel01Finger)", 2: "light pick (Vel02Pick)",
                                                       3: "firm pick (Vel03Pick)"},
        suffix={1: "Finger", 2: "Pick", 3: "Pick"},
        release_tag="meta-nylon-guitar-v1.0.0", asset="meta-open-sound-meta-nylon-guitar-wav.zip",
        source="Nylon-string guitar, Meta Nylon Guitar (Meta Open Sound), CC0",
        title="Nylon-string (classical) guitar",
        library="Meta Nylon Guitar, Meta Open Sound (`facebookincubator/Meta-open-sound`, "
                "`systems/instruments/meta-nylon-guitar`)",
        commit="514c926efecdb3c7812bf00eedf8e5c8d61dd681",
        credit="Optional (not required): Nylon-string guitar samples from Meta Nylon Guitar, Meta Open Sound "
               "(github.com/facebookincubator/Meta-open-sound), CC0 1.0.",
        expected_mb=5.9,
    ),
    "archtop_guitar": dict(
        kind="shiny", keys=tuple(m for _n, m in SHINY_NOTES), range=(37, 84),
        layers={1: 0.4, 3: 0.65, 4: 0.9}, layer_names={1: "vl1", 3: "vl3", 4: "vl4"}, takes=(1, 2), cut_sec=3.0,
        dead=tuple(f"mute_strings{i}_rr1_2.wav" for i in range(1, 5)) + tuple(f"mute_string{i}_rr1_2.wav" for i in range(1, 7)),
        release=("e2_release_rr1_2.wav", "a2_release_rr1_2.wav", "c3_release_rr1_2.wav", "gb3_release_rr1_2.wav",
                 "c4_release_rr1_2.wav"),
        source="Archtop jazz guitar (magnetic pickup), Shinyguitar by Karoryfer Lecolds, D. Smolken, CC0",
        title="Archtop jazz guitar (pickup)",
        library="Shinyguitar by Karoryfer Lecolds, played and mapped by D. Smolken "
                "(`sfzinstruments/karoryfer.shinyguitar`)",
        commit="57243cca85277dbcc120ce17c6178032f93c80f3",
        credit="Optional (not required): Archtop guitar samples from Shinyguitar by Karoryfer Lecolds, played and mapped "
               "by D. Smolken (github.com/sfzinstruments/karoryfer.shinyguitar), CC0 1.0.",
        expected_mb=6.1,
    ),
}


# --- Names ----------------------------------------------------------------------------------------------------------


def string_for(midi: int) -> str:
    for lo, hi, name in STRINGS:
        if lo <= midi <= hi:
            return name
    raise ValueError(f"no string plays MIDI {midi}")


def meta_note(midi: int) -> str:
    return f"{META_PC[midi % 12]}{midi // 12 - 1}"  # C4 = MIDI 60 (Meta's E2 is the open low E, 82.4 Hz)


def meta_file(spec: dict, midi: int, layer: int) -> str:
    return f"INSGuitar{spec['lib']}_String{string_for(midi)}_Vel0{layer}{spec['suffix'][layer]}_{meta_note(midi)}_01.wav"


def meta_midi(name: str) -> int | None:
    m = META_NAME.match(name)
    if not m:
        return None
    pc = m.group(5).replace("s", "#")
    return NOTE_NAMES.index(pc) + 12 * (int(m.group(6)) + 1)


def out_name(midi: int) -> str:
    return f"{NOTE_NAMES[midi % 12].replace('#', 's').lower()}{midi // 12 - 1}"


def needed(pack: str) -> list[str]:
    """Every source file ``pack`` uses (names only)."""
    spec = SPECS[pack]
    if spec["kind"] == "meta":
        return [meta_file(spec, k, la) for k in spec["keys"] for la in spec["layers"]]
    stems = dict(SHINY_NOTES)
    notes = [f"{n}_vl{la}_rr{t}_2.wav" for n in stems for la in spec["layers"] for t in spec["takes"]]
    return notes + list(spec["dead"]) + list(spec["release"])


def list_sources(pack: str) -> None:
    spec = SPECS[pack]
    names = needed(pack)
    for n in names:
        print(n)
    print(f"# {len(names)} files")
    if spec["kind"] == "meta":
        url = META_RELEASE.format(tag=spec["release_tag"], asset=spec["asset"])
        alts = "|".join(re.escape(n) for n in names)
        print(f"# release asset: {url}")
        print(f"# python -I remote_zip.py get {url} SOURCE_DIR '(^|/)({alts})$'")
    else:
        print("# raw files (pickup signal):")
        for n in names:
            print("# " + SHINY_RAW.format(name=n))


# --- Audio ----------------------------------------------------------------------------------------------------------


def _np():
    import numpy as np

    return np


def load(path: pathlib.Path, channel: str):
    import soundfile as sf
    from scipy.signal import resample_poly

    np = _np()
    raw, sr = sf.read(str(path), dtype="float64", always_2d=True)
    if channel == "sum" or raw.shape[1] == 1:
        x = raw.mean(axis=1)  # L+R summed (halved; normalised later)
    else:
        x = raw[:, min(int(channel), raw.shape[1] - 1)]
    if sr != SR:
        x = resample_poly(x, SR, sr)
    return np.ascontiguousarray(x, dtype=np.float64)


def shape_note(x, cut_sec: float):
    """The plucked note from 4 ms before its onset, cut ``cut_sec`` after it (or where it has decayed away) with a
    natural-decay fade. Returns ``(audio, onset sample)``."""
    from prepare_tenor_sax_pack import FADE_IN_SEC, PRE_ROLL_SEC, onset_of

    np = _np()
    on = onset_of(x)
    first = max(0, on - int(PRE_ROLL_SEC * SR))
    x = x[first:].copy()
    on -= first
    end = min(len(x), on + int(cut_sec * SR))
    peak = float(np.abs(x).max()) or 1.0
    alive = np.nonzero(np.abs(x[on:end]) > peak * 10 ** (DECAY_FLOOR_DB / 20))[0]
    if len(alive):
        end = min(end, on + int(alive[-1]) + int(0.05 * SR))
    x = x[:end]
    n_in = int(FADE_IN_SEC * SR)
    x[:n_in] *= 0.5 - 0.5 * np.cos(np.pi * np.arange(n_in) / n_in)
    fade = min(int(DECAY_FADE_SEC * SR), len(x) // 3)
    if fade > 1:
        k = 4.0
        t = np.arange(1, fade + 1) / fade
        x[-fade:] *= (np.exp(-k * t) - np.exp(-k)) / (1.0 - np.exp(-k))
    x[0] = 0.0
    x[-1] = 0.0
    return x, on


def shape_noise(x):
    """A dead stroke or release noise: from 4 ms before its onset to where it falls under -60 dB, 10 ms fade-out."""
    from prepare_tenor_sax_pack import FADE_IN_SEC, PRE_ROLL_SEC, onset_of

    np = _np()
    on = onset_of(x)
    first = max(0, on - int(PRE_ROLL_SEC * SR))
    x = x[first:].copy()
    on -= first
    env = np.abs(x)
    loud = np.nonzero(env > env.max() * 10 ** (-60 / 20))[0]
    x = x[: int(loud[-1]) + 1]
    n_in = min(int(FADE_IN_SEC * SR), len(x) // 4)
    if n_in > 1:
        x[:n_in] *= 0.5 - 0.5 * np.cos(np.pi * np.arange(n_in) / n_in)
    fade = min(int(NOISE_FADE_SEC * SR), len(x) // 2)
    if fade > 1:
        x[-fade:] *= 0.5 + 0.5 * np.cos(np.pi * np.arange(1, fade + 1) / fade)
    x[0] = 0.0
    x[-1] = 0.0
    return x, on


def spectrum_cents(x, midi: int, a: int, b: int) -> float | None:
    """The fundamental's offset from ``midi`` in cents from the magnitude spectrum of ``x[a:b]`` (Hann window, zero-padded,
    the strongest peak within +-0.8 semitone of the nominal pitch, refined by parabolic interpolation). None if silent."""
    np = _np()
    seg = np.asarray(x[a:b], dtype=np.float64)
    if seg.size < 1024 or not np.any(seg):
        return None
    n = 1 << int(np.ceil(np.log2(seg.size * 4)))
    mag = np.abs(np.fft.rfft(seg * np.hanning(seg.size), n))
    f_nom = 440.0 * 2.0 ** ((midi - 69) / 12.0)
    lo = int(f_nom * 2 ** (-0.8 / 12) * n / SR)
    hi = int(f_nom * 2 ** (0.8 / 12) * n / SR) + 1
    if hi - lo < 3:
        return None
    k = lo + int(np.argmax(mag[lo:hi]))
    if 0 < k < len(mag) - 1:
        y0, y1, y2 = np.log(mag[k - 1] + 1e-12), np.log(mag[k] + 1e-12), np.log(mag[k + 1] + 1e-12)
        den = y0 - 2 * y1 + y2
        k = k + (0.5 * (y0 - y2) / den if den else 0.0)
    return float(1200.0 * np.log2((k * SR / n) / f_nom))


def checked_cents(x, on: int, midi: int, label: str, octave_check: bool = True) -> float:
    """The note's pitch against ``midi`` in cents; the file is refused if it is more than half a semitone away or an
    octave off (``octave_ok``, the brass tool's YIN check, looking for the measured pitch's period). With
    ``octave_check=False`` (``--octave-check warn``) a failed octave check is only reported; the half-semitone rule
    always refuses."""
    from prepare_tenor_sax_pack import measure_cents
    from prepare_vsco_brass_pack import octave_ok

    a, b = on + int(0.08 * SR), min(len(x), on + int(1.2 * SR))
    if b - a < int(0.25 * SR):
        b = len(x)
    cents = measure_cents(x, SR, midi, a, b, span=PITCH_SPAN)
    # A second, independent reading (2026-12-08: Meta nylon A#5 fingerstyle read +54 c and G#5 +50 c by
    # autocorrelation; their spectra put the fundamentals at about -24 c, in line with the other layers). Playback
    # retunes every note by its measured cents, so a misreading is audible: when the two readings disagree by more than
    # 25 c the spectrum's is used, and a file is refused only when the reading used is more than half a semitone away.
    spec = spectrum_cents(x, midi, a, b)
    if spec is not None and abs(spec - cents) > 25.0:
        print(f"NOTE {label}: autocorrelation read {cents:+.1f} c, spectrum {spec:+.1f} c: the spectrum's reading is used")
        cents = spec
    if abs(cents) > REJECT_CENTS:
        raise SystemExit(f"REFUSED {label}: not MIDI {midi} (measured {cents:+.1f} cents, spectrum "
                         f"{'n/a' if spec is None else f'{spec:+.1f}'} cents)")
    if not octave_ok(x, SR, midi + cents / 100.0, a, b):
        if octave_check:
            raise SystemExit(f"REFUSED {label}: MIDI {midi} fails the octave check (measured {cents:+.1f} cents)")
        print(f"WARNING {label}: the octave check failed (kept: --octave-check warn); listen to it")
    return float(cents)


def window_rms(x, on: int, sec: float) -> float:
    np = _np()
    seg = x[on : on + max(1, int(sec * SR))]
    return float(np.sqrt(np.mean(seg**2))) if len(seg) else 0.0


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_sums(path: pathlib.Path | None) -> dict[str, str]:
    if path is None or not path.is_file():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and len(parts[0]) == 64:
            out[pathlib.PurePosixPath(parts[-1].lstrip("*")).name] = parts[0].lower()
    return out


# --- Building -------------------------------------------------------------------------------------------------------


def find(source: pathlib.Path, name: str) -> pathlib.Path:
    for folder in (source / "Samples" / "electric", source):
        p = folder / name
        if p.is_file():
            return p
    raise SystemExit(f"missing source file: {name} (run `list` for the files this pack needs)")


def build(pack: str, source_dir: str, out_dir: str, *, licence: str | None = None, sums: str | None = None,
          channel: str = "sum", octave_check: bool = True) -> None:
    import soundfile as sf

    from prepare_tenor_sax_pack import PEAK

    np = _np()
    spec = SPECS[pack]
    source, out = pathlib.Path(source_dir), pathlib.Path(out_dir)
    licence_path = pathlib.Path(licence) if licence else source / "LICENSE"
    if not licence_path.is_file():
        raise SystemExit(f"no LICENSE at {licence_path}: pass --license (the library's own licence text)")
    names = needed(pack)
    paths = {n: find(source, n) for n in names}  # every file present before anything is written
    sums_path = pathlib.Path(sums) if sums else (source / "SHA256SUMS")
    known = read_sums(sums_path)
    if known:
        bad = [n for n in names if n in known and sha256(paths[n]) != known[n]]
        if bad:
            raise SystemExit(f"SHA-256 mismatch: {bad}")
        unlisted = [n for n in names if n not in known]
        print(f"checksums: {len(names) - len(unlisted)} verified against {sums_path}" + (f", {len(unlisted)} not listed" if unlisted else ""))
    else:
        print("checksums: no SHA256SUMS given (verify the download separately)")
    out.mkdir(parents=True, exist_ok=True)
    notes = []
    if spec["kind"] == "meta":
        for key in spec["keys"]:
            for layer in spec["layers"]:
                n = meta_file(spec, key, layer)
                if meta_midi(n) != key:
                    raise SystemExit(f"{n}: the name does not say MIDI {key}")
                x, on = shape_note(load(paths[n], channel), 4.0 if key <= 59 else 3.0)
                notes.append(dict(midi=key, layer=layer, take=1, src=n, string=string_for(key), x=x, on=on,
                                  file=f"{out_name(key)}_v{layer}.flac"))
    else:
        for stem, key in SHINY_NOTES:
            for layer in spec["layers"]:
                for take in spec["takes"]:
                    n = f"{stem}_vl{layer}_rr{take}_2.wav"
                    x, on = shape_note(load(paths[n], "sum"), spec["cut_sec"])
                    notes.append(dict(midi=key, layer=layer, take=take, src=n, string="", x=x, on=on,
                                      file=f"{stem}_vl{layer}_{take}.flac"))
    for n in notes:
        n["cents"] = checked_cents(n["x"], n["on"], n["midi"], n["src"], octave_check)
        n["rms"] = window_rms(n["x"], n["on"], PLUCK_SEC)
    # Each layer's median pluck loudness across the zones; the layers squeezed into MAX_LAYER_SPREAD_DB (order kept).
    target = {la: float(np.median([n["rms"] for n in notes if n["layer"] == la])) for la in spec["layers"]}
    db = {la: 20 * np.log10(max(v, 1e-12)) for la, v in target.items()}
    top, spread = max(db.values()), max(db.values()) - min(db.values())
    squeeze = min(1.0, MAX_LAYER_SPREAD_DB / spread) if spread > 0 else 1.0
    target = {la: 10 ** ((top + (d - top) * squeeze) / 20) for la, d in db.items()}
    order = sorted(spec["layers"], key=lambda la: spec["layers"][la])
    if [target[la] for la in order] != sorted(target[la] for la in order):
        print(f"WARNING: layer loudness out of velocity order: { {la: round(20 * np.log10(target[la]), 1) for la in order} }")
        # 2026-12-08: a softer layer must never play louder than a firmer one (Meta's soft takes were recorded hotter
        # than the medium ones): each layer at least MIN_LAYER_STEP_DB under the next firmer one, within the spread.
        for i in range(len(order) - 2, -1, -1):
            cap = target[order[i + 1]] * 10 ** (-MIN_LAYER_STEP_DB / 20)
            target[order[i]] = min(target[order[i]], cap)
        floor = max(target.values()) * 10 ** (-MAX_LAYER_SPREAD_DB / 20)
        target = {la: max(v, floor) for la, v in target.items()}
        print(f"   velocity order restored: { {la: round(20 * np.log10(target[la]), 1) for la in order} }")
    ref = max(target.values())
    zones: dict[int, dict[int, list]] = {}
    for n in sorted(notes, key=lambda n: (n["midi"], n["layer"], n["take"])):
        peak = float(np.abs(n["x"]).max())
        y = n["x"] * (PEAK / peak)
        sf.write(str(out / n["file"]), y, SR, subtype="PCM_16", format="FLAC")
        g = (target[n["layer"]] / ref) * REF_RMS / max(n["rms"] * PEAK / peak, 1e-9)
        take = {"file": n["file"], "cents": round(n["cents"], 1), "gain": round(float(g), 4),
                "onset_sec": round(n["on"] / SR, 4), "seconds": round(len(y) / SR, 3), "source_file": n["src"]}
        if n["string"]:
            take["string"] = n["string"]
        zones.setdefault(n["midi"], {}).setdefault(n["layer"], []).append(take)
    manifest = {"sr": SR, "source": spec["source"], "range": list(spec["range"]), "zones": [], "dead": [], "release": []}
    for key in sorted(zones):
        manifest["zones"].append({"key": key, "layers": [
            {"velocity": spec["layers"][la], "name": spec["layer_names"][la], "takes": zones[key][la]} for la in order if la in zones[key]]})
    noise_lines = []
    for kind in ("dead", "release"):
        level_db = DEAD_LEVEL_DB if kind == "dead" else RELEASE_LEVEL_DB
        for i, n in enumerate(spec.get(kind, ())):
            x, on = shape_noise(load(paths[n], "sum"))
            peak = float(np.abs(x).max()) or 1.0
            y = x * (PEAK / peak)
            stem = n.replace("_rr1_2.wav", "")
            name = f"dead_{stem.replace('mute_', '')}.flac" if kind == "dead" else f"release_{stem.replace('_release', '')}.flac"
            sf.write(str(out / name), y, SR, subtype="PCM_16", format="FLAC")
            rms = window_rms(y, on, 0.1)
            g = REF_RMS * 10 ** (level_db / 20) / max(rms, 1e-9)
            manifest[kind].append({"file": name, "gain": round(float(g), 4), "seconds": round(len(y) / SR, 3), "source_file": n})
            noise_lines.append(f"{kind:7s} {name:28s} {len(y) / SR:5.2f} s  gain {g:.4f}  {n}")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    shutil.copyfile(licence_path, out / "LICENSE")
    cents = [n["cents"] for n in notes]
    (out / "README.md").write_text(readme(pack, spec, notes, manifest, channel, min(cents), max(cents)), encoding="utf-8")
    # Report.
    for n in sorted(notes, key=lambda n: (n["midi"], n["layer"], n["take"])):
        kb = (out / n["file"]).stat().st_size / 1024
        print(f"{n['midi']:3d} L{n['layer']} t{n['take']} {n['cents']:+6.1f} c  pluck {20 * np.log10(max(n['rms'], 1e-12)):6.1f} dB"
              f"  {len(n['x']) / SR:4.2f} s  {kb:6.1f} KB  {n['string'] or '-':5s}  {n['src']}")
    for line in noise_lines:
        print(line)
    print("layer targets (dB re loudest):", {spec["layer_names"][la]: round(float(20 * np.log10(target[la] / ref)), 1) for la in order})
    files = [p for p in out.iterdir() if p.is_file()]
    audio = [p for p in files if p.suffix == ".flac"]
    total = sum(p.stat().st_size for p in files)
    print(f"{pack}: {len(audio)} FLAC files, {total / 1e6:.2f} MB in all (plan: about {spec['expected_mb']} MB); "
          f"cents {min(cents):+.1f} .. {max(cents):+.1f}")


def readme(pack: str, spec: dict, notes: list, manifest: dict, channel: str, cmin: float, cmax: float) -> str:
    zones = len(manifest["zones"])
    lines = [f"# {spec['title']}", ""]
    lines += [f"{spec['library']}, commit `{spec['commit']}`. Released under CC0 1.0: see `LICENSE` (the library's own "
              "licence text, unchanged). Credit (a courtesy, not required):", "", f"> {spec['credit'].replace('Optional (not required): ', '')}", ""]
    if spec["kind"] == "meta":
        lines += [f"From the 48 kHz / 24-bit stereo WAVs of release `{spec['release_tag']}` (asset `{spec['asset']}`).",
                  "CC0 grants no trademark rights: Meta's name is used here only to say where the recordings came from.", ""]
        lines += [f"**Kept:** {zones} zones, MIDI {spec['keys'][0]}-{spec['keys'][-1]} every 2 semitones (range {spec['range'][0]}-"
                  f"{spec['range'][1]}), all three recorded layers, one take each ({len(notes)} files, `<note>_v<1|2|3>.flac`).",
                  "Layers (softest first): " + ", ".join(f"velocity {spec['layers'][la]} = {spec['layer_names'][la]}" for la in sorted(spec["layers"])) + ".",
                  "", "**One string per zone** (first position: the lowest string reaching the note at fret 4 or below, the high E",
                  "string from E4 up; each take's `string` and `source_file` say which):", ""]
        lines += ["| Zones (MIDI) | String |", "|---|---|"]
        for lo, hi, name in STRINGS:
            ks = [k for k in spec["keys"] if lo <= k <= hi]
            if ks:
                lines.append(f"| {', '.join(str(k) for k in ks)} | {name} |")
        lines += ["", "No dead strokes and no release noises were recorded (`dead` and `release` are empty)."]
        if pack == "acoustic_guitar_nylon":
            lines += ["The layer names are techniques, not only levels: fingerstyle is the bossa sound. The high E string reads",
                      "progressively flat up the neck; every take's measured `cents` corrects it on playback."]
    else:
        lines += ["The magnetic **pickup** signal (`Samples/electric/*_2.wav`, 44.1 kHz / 24-bit mono; the microphone set was",
                  "recorded at the same time and is not used). The amp and speaker are applied at render time, as for",
                  "`electric_guitar`.", "",
                  f"**Kept:** all {zones} recorded notes (MIDI 37-84, Db2-C6), layers vl1 / vl3 / vl4 (velocity 0.4 / 0.65 / 0.9), "
                  f"round robins rr1 and rr2 ({len(notes)} files, `<note>_vl<layer>_<take>.flac`); `dead`: the muted strokes "
                  "`mute_strings1-4` and `mute_string1-6` (rr1, 10 files); `release`: 5 fret-hand release noises (rr1 of e2, a2, "
                  "c3, gb3, c4)."]
    lines += ["", "**Processing** (`tools/prepare_guitar_packs.py build " + pack + "`): "
              + ("L+R summed" if channel == "sum" and spec["kind"] == "meta" else f"channel {channel}" if spec["kind"] == "meta" else "mono")
              + (", resampled 48 kHz -> 44.1 kHz" if spec["kind"] == "meta" else "")
              + "; started 4 ms before the onset with a 3 ms fade-in; the attack kept as played; cut "
              + ("4.0 s after the onset at or below MIDI 59 and 3.0 s above" if spec["kind"] == "meta" else "3.0 s after the onset")
              + f" (or where the note has died under {DECAY_FLOOR_DB:g} dB) with a {DECAY_FADE_SEC:g} s natural-decay fade; "
              "normalised to a 0.95 peak; mono 16-bit FLAC. Every note's pitch was measured against its mapped note (a file more "
              f"than half a semitone away is refused): `cents` runs {cmin:+.1f} to {cmax:+.1f} and is corrected on playback. "
              f"`gain` brings each take to its layer's median pluck loudness (first {PLUCK_SEC:g} s), the layers kept within "
              f"{MAX_LAYER_SPREAD_DB:g} dB of each other in their recorded order"
              + (f"; dead strokes sit {-DEAD_LEVEL_DB:g} dB and release noises {-RELEASE_LEVEL_DB:g} dB under the loudest layer." if spec["kind"] == "shiny" else "."),
              "", "Played by `backing_acoustic_guitar.py` when the song's instrumentation plan chooses this guitar and the "
              "section-by-section accompaniment is on.", ""]
    return "\n".join(lines)


def main(argv: list[str]) -> None:
    if len(argv) >= 2 and argv[0] == "list" and argv[1] in SPECS:
        list_sources(argv[1])
        return
    if len(argv) >= 4 and argv[0] == "build" and argv[1] in SPECS:
        opts = {"--license": None, "--sums": None, "--channel": "sum", "--octave-check": "refuse"}
        rest = argv[4:]
        for i in range(0, len(rest) - 1, 2):
            if rest[i] not in opts:
                raise SystemExit(f"unknown option {rest[i]}")
            opts[rest[i]] = rest[i + 1]
        if opts["--channel"] not in ("sum", "0", "1"):
            raise SystemExit("--channel is sum, 0 or 1")
        if opts["--octave-check"] not in ("refuse", "warn"):
            raise SystemExit("--octave-check is refuse or warn")
        build(argv[1], argv[2], argv[3], licence=opts["--license"], sums=opts["--sums"], channel=opts["--channel"],
              octave_check=opts["--octave-check"] == "refuse")
        return
    raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
