"""Build the BE2 batch 2 wind packs: ``assets/instruments/{clarinet,flute,alto_sax,soprano_sax,baritone_sax}``.

usage: python -I tools/prepare_wind_packs.py {clarinet|flute|alto_sax|soprano_sax|baritone_sax} STAGING_DIR OUT_DIR

STAGING_DIR holds the untouched downloads (never committed; see ``assets/instruments/INSTRUMENT_LICENSES.md``):

* ``vsco2ce/Clarinet/{susLong,stac}`` and ``vsco2ce/Flute/{susNV,stac,susvib}`` - VS Chamber Orchestra 2 CE (CC0);
* ``karoryfer-weresax/Samples/alto/<note>_<p|f>_rr1_cnd.wav`` - Weresax (CC0);
* ``mtg-solosax/Samples/{sop,bar}_<p|m|f>_<NN>.flac`` and ``mtg-solosax/Data/*.txt`` - MTG Solo Saxophones
  (CC BY 4.0, from MTG's Freesound packs 20251 / 20253, CC BY 3.0).

Every library here names middle C "C3" (MIDI 60). Every file's pitch is checked twice before it is used, as the brass
packs' are (``tools/prepare_vsco_brass_pack.py``): within ``span`` semitones of its MIDI note (``measure_cents``) and not an
octave away (``octave_ok``).

The processing is the tenor sax's and the VSCO brass packs' (their helpers are imported, unchanged): one channel, resampled
to 44.1 kHz where the recording is 48 kHz, started 4 ms before the onset with a 3 ms fade-in, a sustain's attack held to at
most 3 dB over its body, sustains cut to 2.5 s from the onset (or the end of a shorter recording) with a 0.30 s fade-out,
short notes cut below -60 dB with a 25 ms fade-out, normalised to a 0.95 peak, mono 16-bit FLAC. ``gain`` brings each take
to its layer's median loudness; an articulation's layers are squeezed into ``MAX_LAYER_SPREAD_DB`` keeping their order.

What differs per library (``SPECS``):

* clarinet: VSCO's ``susLong`` file named ``F#5`` sounds F6 (MIDI 89; VSCO's own ``ClarinetSus.sfz`` maps it to
  ``pitch_keycenter=89``), so it is remapped (``remap``), not rejected. Staccato takes carry ``attack_cents``.
* flute: staccato was recorded from A4 (MIDI 69) up only; C4 and E4 (60, 64) get staccato zones that play the head of the
  non-vibrato sustain recording (the same FLAC, its own staccato ``gain``; ``derived_from: "sustain"``), so a low short note is
  not an A4 shifted down nine semitones. The ``v4`` staccato layer exists at one note only (C5) and is left out.
  The vibrato sustains (``susvib``: 10 notes C4-C7, one layer ``v1``, second takes at C5, E5 and E6 -- 13 files) become
  ``articulations.vibrato`` (``vib_<midi>_v1[_r2].flac``), processed as the sustains; their layer plays at the loudness
  of the straight sustain's soft layer (``match_level``), so a note that sings sits where a straight one would.
  ``backing_horns.choose_vibrato`` decides where it is used (long, soft pad / countermelody notes in ballads, bossa and
  slow tempi; user-approved 2026-12-07).
* alto_sax (Weresax): condenser mic only, rr1, p and f layers (genuine dynamics), every whole tone; no staccato recorded.
* soprano_sax / baritone_sax (MTG): recorded at A = 442 with large per-take offsets, so pitch is searched over 0.8 semitone
  and stored per take (``cents``), cross-checked against kinwie's SFZ ``tune=``; the p / m / f files are not dynamics (they
  differ by 1-2.5 dB and barely in tone) and become round-robin takes of ONE layer, each at the layer's median loudness.
  No staccato recorded.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from prepare_tenor_sax_pack import (  # noqa: E402  (the tenor's own processing, unchanged)
    FADE_IN_SEC,
    NOTE,
    PEAK,
    PRE_ROLL_SEC,
    STAC_FADE_SEC,
    SUSTAIN_FADE_SEC,
    SUSTAIN_SEC,
    body_rms,
    ease_attack,
    measure_cents,
    onset_of,
)
from prepare_vsco_brass_pack import MAX_LAYER_SPREAD_DB, octave_ok  # noqa: E402

SR = 44100
FLAT = {"db": "C#", "eb": "D#", "gb": "F#", "ab": "G#", "bb": "A#"}
PREFIX = {"sustain": "sus", "staccato": "stac", "vibrato": "vib"}

SPECS = {
    "clarinet": dict(
        kind="vsco",
        folders={"Clarinet/susLong": "sustain", "Clarinet/stac": "staccato"},
        name=re.compile(r"DCClar_(susLong|stac)_([A-G]#?)(\d)_v(\d)_rr(\d+)_sum\.wav$"),
        layers={("sustain", 1): 0.3, ("sustain", 2): 0.55, ("sustain", 3): 0.8,
                ("staccato", 1): 0.3, ("staccato", 2): 0.55, ("staccato", 3): 0.85},
        stand_in={},
        remap={("susLong", "F#5"): 89},  # sounds F6 (measured; VSCO's ClarinetSus.sfz: pitch_keycenter=89)
        channel=None,  # chosen by measurement (the left mic: 1.8 dB louder; the right one fails the octave check at D3)
        span=0.8,
        source="Clarinet, VSCO 2 Community Edition (Versilian Studios), CC0",
    ),
    "flute": dict(
        kind="vsco",
        folders={"Flute/susNV": "sustain", "Flute/stac": "staccato", "Flute/susvib": "vibrato"},
        name=re.compile(r"LDFlute_(susNV|stac|susvib)_([A-G]#?)(\d)_v(\d)_(?:rr)?(\d+)\.wav$"),
        layers={("sustain", 1): 0.45, ("sustain", 3): 0.8,
                ("staccato", 1): 0.3, ("staccato", 2): 0.55, ("staccato", 3): 0.85,
                ("vibrato", 1): 0.45},
        match_level={("vibrato", 1): ("sustain", 1)},  # a vibrato note as loud as the straight soft sustain
        stand_in={("sustain", 2): 3},  # C6 and E6 were recorded v1 + v2: v2 is their loud layer
        remap={},
        derive_staccato_below=69,  # no staccato recorded under A4: those zones play the sustain head
        derive_layers={1: 1, 3: 3},  # sustain layer -> staccato layer
        channel=None,  # chosen by measurement (choose_channel): the left mic, 2.5 dB louder over the set
        span=0.5,
        source="Flute, VSCO 2 Community Edition (Versilian Studios), CC0",
    ),
    "alto_sax": dict(
        kind="weresax",
        layers={("sustain", "p"): 0.45, ("sustain", "f"): 0.8},
        keys=range(49, 80, 2),  # Db3 .. G5, every whole tone; Ab5 (80) is played from G5
        check_also=(49, 80),  # the range's ends, measured to show the instrument is an alto
        span=0.5,
        range=(49, 80),
        source="Alto saxophone, Weresax by Karoryfer Lecolds (condenser mic), CC0",
    ),
    "soprano_sax": dict(
        kind="mtg",
        prefix="sop",
        first=56,  # sop_x_01 is MIDI 56
        keys=range(56, 89, 2),
        takes=("p", "f"),
        velocity=0.7,
        span=0.8,
        range=(56, 88),
        source=("Soprano saxophone, \"Sax Soprano single notes\" by MTG (freesound.org/people/MTG/packs/20251, CC BY 3.0), "
                "mapped by kinwie in MTG Solo Saxophones (CC BY 4.0); edited"),
    ),
    "baritone_sax": dict(
        kind="mtg",
        prefix="bar",
        first=36,  # bar_x_01 is MIDI 36
        keys=range(36, 69, 2),  # C2 .. G#4; A4 (69) is played from G#4
        takes=("p", "m", "f"),
        velocity=0.7,
        span=0.8,
        range=(36, 69),
        source=("Baritone saxophone, \"Sax Baritone single notes\" by MTG (freesound.org/people/MTG/packs/20253, CC BY 3.0), "
                "mapped by kinwie in MTG Solo Saxophones (CC BY 4.0); edited"),
    ),
}


def name_midi(note: str, octave: str) -> int:
    return NOTE[note] + 12 * (int(octave) + 2)  # middle C = "C3" = MIDI 60 in all three libraries


def load(path: pathlib.Path, channel: int) -> np.ndarray:
    raw, sr = sf.read(str(path), dtype="float64", always_2d=True)
    x = raw[:, min(channel, raw.shape[1] - 1)]
    if sr != SR:
        x = resample_poly(x, SR, sr)
    return x


def shape(x: np.ndarray, staccato: bool) -> tuple[np.ndarray, int]:
    """The tenor's / brass packs' cut and fades (``prepare_vsco_brass_pack.process`` after loading)."""
    on = onset_of(x)
    first = max(0, on - int(PRE_ROLL_SEC * SR))
    x = x[first:].copy()
    on -= first
    if staccato:
        env = np.abs(x)
        loud = np.nonzero(env > env.max() * 10 ** (-60 / 20))[0]
        x = x[: int(loud[-1]) + 1]
        fade = min(int(STAC_FADE_SEC * SR), len(x) // 2)
    else:
        x = x[: on + int(SUSTAIN_SEC * SR)]  # a shorter recording keeps what it has
        fade = min(int(SUSTAIN_FADE_SEC * SR), len(x) // 3)
        x = ease_attack(x, on)
    n_in = int(FADE_IN_SEC * SR)
    x[:n_in] *= 0.5 - 0.5 * np.cos(np.pi * np.arange(n_in) / n_in)
    x[-fade:] *= 0.5 + 0.5 * np.cos(np.pi * np.arange(1, fade + 1) / fade)
    x[0] = 0.0
    x[-1] = 0.0
    return x, on


def f0_cents(x: np.ndarray, midi: int, span: float = 1.5) -> float:
    """Pitch of one short window against ``midi`` (FFT autocorrelation, searched within ``span`` semitones)."""
    want = 440.0 * 2 ** ((midi - 69) / 12)
    x = x - x.mean()
    n = len(x)
    lo, hi = int(SR / (want * 2 ** (span / 12))), int(SR / (want / 2 ** (span / 12))) + 1
    spec = np.fft.rfft(x, 2 * n)
    ac = np.fft.irfft(spec * np.conj(spec))[:n]
    ac = ac / (ac[0] + 1e-12)
    k = lo + int(np.argmax(ac[lo:hi]))
    a, b, c = ac[k - 1], ac[k], ac[k + 1]
    d = 0.5 * (a - c) / (a - 2 * b + c + 1e-12)
    return float(1200 * np.log2(SR / (k + d) / want))


def attack_cents(x: np.ndarray, on: int, midi: int, cents: float) -> float:
    """The pitch of the first 20-80 ms against the note, after the take's own ``cents`` correction (as the trumpet's)."""
    return round(f0_cents(x[on + int(0.02 * SR) : on + int(0.08 * SR)], midi) - cents, 1)


def checked(x: np.ndarray, on: int, midi: int, short: bool, span: float, label: str) -> float:
    a, b = on + int(0.06 * SR), min(len(x), on + int((0.3 if short else 1.6) * SR))
    cents = measure_cents(x, SR, midi, a, b, span=span)
    # The octave check looks for the measured pitch's period (a take 50 cents flat is still its note, not an octave off).
    if abs(cents) > span * 100 - 5 or not octave_ok(x, SR, midi + cents / 100.0, a, b):
        raise SystemExit(f"{label}: not MIDI {midi} (measured {cents:+.1f} cents, octave check)")
    return cents


def choose_channel(paths: list[pathlib.Path]) -> int:
    """The louder microphone of a spaced pair, over the whole set (median body RMS)."""
    level = {0: [], 1: []}
    for p in paths:
        raw, _sr = sf.read(str(p), dtype="float64", always_2d=True)
        for ch in (0, 1):
            x = raw[:, min(ch, raw.shape[1] - 1)]
            level[ch].append(float(np.sqrt(np.mean(x**2))))
    med = {ch: float(np.median(v)) for ch, v in level.items()}
    print("channel median RMS dB:", {ch: round(20 * np.log10(v + 1e-12), 1) for ch, v in med.items()})
    return max(med, key=med.get)


# --- Collecting the notes of each library --------------------------------------------------------------


def vsco_notes(spec: dict, staging: pathlib.Path) -> list[dict]:
    found = []
    for sub, art in spec["folders"].items():
        for p in sorted((staging / "vsco2ce" / sub).glob("*.wav")):
            m = spec["name"].search(p.name)
            if not m:
                continue
            midi = spec["remap"].get((m.group(1), m.group(2) + m.group(3)), name_midi(m.group(2), m.group(3)))
            found.append((p, art, int(m.group(4)), int(m.group(5)), midi))
    channel = spec["channel"]
    if channel is None:
        channel = choose_channel([p for p, art, *_ in found if art == "sustain"])
    have = {(art, vl, midi) for _p, art, vl, _t, midi in found if (art, vl) in spec["layers"]}
    notes = []
    for p, art, vl, take, midi in found:
        group = vl
        if (art, vl) not in spec["layers"]:
            group = spec["stand_in"].get((art, vl))
            if group is None or (art, group, midi) in have:
                print(f"left out: {p.name}")
                continue
        short = art == "staccato"
        x, on = shape(load(p, channel), short)
        cents = checked(x, on, midi, short, spec["span"], p.name)
        n = dict(art=art, midi=midi, vl=vl, group=group, layer=spec["layers"][(art, group)], take=take, src=p.name, x=x,
                 on=on, rms=body_rms(x, SR, on, short), cents=cents)
        n["file"] = f"{PREFIX[art]}_{midi}_v{vl}" + (f"_r{take}" if take > 1 else "") + ".flac"
        if short:
            n["attack_cents"] = attack_cents(x, on, midi, cents)
        notes.append(n)
    below = spec.get("derive_staccato_below")
    if below:
        for s in [n for n in notes if n["art"] == "sustain" and n["midi"] < below]:
            group = spec["derive_layers"].get(s["group"])
            if group is None:
                continue
            notes.append(dict(s, art="staccato", group=group, layer=spec["layers"][("staccato", group)], derived=True,
                              rms=body_rms(s["x"], SR, s["on"], True), attack_cents=attack_cents(s["x"], s["on"], s["midi"], s["cents"])))
    return notes, channel


def weresax_notes(spec: dict, staging: pathlib.Path) -> list[dict]:
    folder = staging / "karoryfer-weresax" / "Samples" / "alto"
    pat = re.compile(r"^([a-g]b?)(\d)_([pf])_rr1_cnd\.wav$")
    by_midi = {}
    for p in sorted(folder.glob("*_rr1_cnd.wav")):
        m = pat.match(p.name)
        if not m:
            continue
        pc = FLAT.get(m.group(1), m.group(1).upper())
        by_midi.setdefault(name_midi(pc, m.group(2)), {})[m.group(3)] = p
    print("recorded (condenser rr1):", min(by_midi), "-", max(by_midi), f"({len(by_midi)} notes)")
    notes = []
    for midi in sorted(set(spec["keys"]) | set(spec["check_also"])):
        for dyn in ("p", "f"):
            p = by_midi[midi][dyn]
            x, on = shape(load(p, 0), False)
            cents = checked(x, on, midi, False, spec["span"], p.name)
            if midi not in spec["keys"]:
                print(f"range check (not packed) {p.name}: MIDI {midi} {cents:+.1f} c")
                continue
            notes.append(dict(art="sustain", midi=midi, vl=dyn, group=dyn, layer=spec["layers"][("sustain", dyn)], take=1,
                              src=p.name, x=x, on=on, rms=body_rms(x, SR, on, False), cents=cents, file=f"sus_{midi}_{dyn}.flac"))
    return notes, 0


def kinwie_tune(staging: pathlib.Path, prefix: str, dyn: str) -> dict[str, float]:
    """kinwie's SFZ ``tune=`` per sample file, where the sample sits on its own key (``Data/<prefix>_<dyn>_rr1.txt``)."""
    out = {}
    txt = (staging / "mtg-solosax" / "Data" / f"{prefix}_{dyn}_rr1.txt").read_text(encoding="utf-8")
    for line in txt.splitlines():
        m = re.search(r"sample=(\w+)\.\$EXT", line)
        t = re.search(r"tune=(-?\d+)", line)
        if m and abs(int(t.group(1)) if t else 0) < 100:
            out[m.group(1)] = float(t.group(1)) if t else 0.0
    return out


def mtg_notes(spec: dict, staging: pathlib.Path) -> list[dict]:
    folder = staging / "mtg-solosax" / "Samples"
    notes = []
    diffs = []
    for dyn in spec["takes"]:
        tune = kinwie_tune(staging, spec["prefix"], dyn)
        for midi in spec["keys"]:
            stem = f"{spec['prefix']}_{dyn}_{midi - spec['first'] + 1:02d}"
            p = folder / f"{stem}.flac"
            if not p.is_file():
                print(f"not recorded: {p.name}")
                continue
            x, on = shape(load(p, 0), False)
            cents = checked(x, on, midi, False, spec["span"], p.name)
            if stem in tune:
                diffs.append(abs(cents + tune[stem]))
            notes.append(dict(art="sustain", midi=midi, vl=dyn, group="one", layer=spec["velocity"], take=1, src=p.name, x=x,
                              on=on, rms=body_rms(x, SR, on, False), cents=cents, file=f"sus_{midi}_{dyn}.flac",
                              kinwie=-tune.get(stem, float("nan"))))
    print(f"measured cents vs kinwie's tune=: median |diff| {np.median(diffs):.1f} c, max {max(diffs):.1f} c over {len(diffs)} files")
    return notes, 0


def spec_layer(spec: dict, art: str, group) -> float:
    if spec["kind"] == "mtg":
        return spec["velocity"]
    return spec["layers"][(art, group)]


# --- Writing the pack -----------------------------------------------------------------------------------


def main(instrument: str, staging_dir: str, out_dir: str) -> None:
    spec = SPECS[instrument]
    staging, out = pathlib.Path(staging_dir), pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    notes, channel = {"vsco": vsco_notes, "weresax": weresax_notes, "mtg": mtg_notes}[spec["kind"]](spec, staging)
    # Each layer's median loudness, measured before normalising, over the notes recorded in every layer of the
    # articulation (a layer missing at the loud top notes would otherwise read louder than the one above it); an
    # articulation's layers are then squeezed into MAX_LAYER_SPREAD_DB.
    target = {}
    real = [n for n in notes if not n.get("derived")]
    for art in {n["art"] for n in real}:
        groups = {n["group"] for n in real if n["art"] == art}
        full = {m for m in {n["midi"] for n in real if n["art"] == art}
                if groups <= {n["group"] for n in real if n["art"] == art and n["midi"] == m}}
        for g in groups:
            sel = [n["rms"] for n in real if n["art"] == art and n["group"] == g and (n["midi"] in full or not full)]
            target[(art, g)] = float(np.median(sel))
    for art in {k[0] for k in target}:
        db = {k: 20 * np.log10(v) for k, v in target.items() if k[0] == art}
        top, spread = max(db.values()), max(db.values()) - min(db.values())
        squeeze = min(1.0, MAX_LAYER_SPREAD_DB / spread) if spread > 0 else 1.0
        for k, d in db.items():
            target[k] = 10 ** ((top + (d - top) * squeeze) / 20)
    for k, like in (spec.get("match_level") or {}).items():
        if k in target and like in target:
            target[k] = target[like]  # e.g. the flute's vibrato layer at the straight soft sustain's loudness
    for art in {k[0] for k in target}:
        by_velocity = sorted((spec_layer(spec, art, k[1]), v) for k, v in target.items() if k[0] == art)
        if [v for _vel, v in by_velocity] != sorted(v for _vel, v in by_velocity):
            raise SystemExit(f"{art}: layer loudness out of velocity order {by_velocity}")
    ref = max(target.values())
    rng = spec.get("range") or (min(n["midi"] for n in notes), max(n["midi"] for n in notes))
    manifest = {"sr": SR, "source": spec["source"], "range": [int(rng[0]), int(rng[1])], "zones": []}
    zones = {"sustain": {}, "staccato": {}, "vibrato": {}}
    order = sorted(notes, key=lambda n: (n["art"], n["midi"], str(n["vl"]), n["take"], bool(n.get("derived"))))
    for n in order:
        peak = float(np.abs(n["x"]).max())
        if not n.get("derived"):
            sf.write(str(out / n["file"]), n["x"] * (PEAK / peak), SR, subtype="PCM_16", format="FLAC")
        g = (target[(n["art"], n["group"])] / ref) * 0.12 / (n["rms"] * PEAK / peak)
        take = {"file": n["file"], "cents": round(n["cents"], 1), "gain": round(g, 4), "onset_sec": round(n["on"] / SR, 4),
                "seconds": round(len(n["x"]) / SR, 3), "source_file": n["src"]}
        if "attack_cents" in n:
            take["attack_cents"] = n["attack_cents"]
        if n.get("derived"):
            take["derived_from"] = "sustain"
        zones[n["art"]].setdefault(n["midi"], {}).setdefault(n["layer"], []).append(take)
    for key in sorted(zones["sustain"]):
        manifest["zones"].append({"key": key, "layers": [{"velocity": v, "takes": zones["sustain"][key][v]} for v in sorted(zones["sustain"][key])]})
    for art in ("staccato", "vibrato"):
        if zones[art]:
            manifest.setdefault("articulations", {})[art] = [
                {"key": key, "layers": [{"velocity": v, "takes": zones[art][key][v]} for v in sorted(zones[art][key])]}
                for key in sorted(zones[art])]
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print(f"channel {channel}")
    for n in order:
        extra = f"  attack {n['attack_cents']:+6.1f} c" if "attack_cents" in n else ""
        if "kinwie" in n:
            extra += f"  kinwie {n['kinwie']:+6.1f} c"
        print(f"{n['art']:8s} {n['midi']:3d} {str(n['vl']):2s} t{n['take']} {n['cents']:+6.1f} c  rms {20 * np.log10(n['rms']):6.1f} dB"
              f"  {len(n['x']) / SR:5.2f} s{extra}  {n['src']}{'  (derived staccato)' if n.get('derived') else ''}")
    print({f"{k[0]}/{k[1]}": float(round(20 * np.log10(v / ref), 1)) for k, v in sorted(target.items(), key=str)})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
