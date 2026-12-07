"""BE2 batch 2 (2026-12-07): the recorded wind packs - clarinet, flute, alto, soprano and baritone saxophone.

Each pack is a folder of mono 16-bit 44.1 kHz FLAC notes with manifest.json, README.md and its library's LICENSE; the
central licence table lists every pack; the two MTG (CC BY) packs carry their credit line; a rendered note is finite and
in tune. Kept fast: one or two notes per pack.
"""

from __future__ import annotations

import json
import pathlib

import numpy as np
import pytest
import soundfile as sf

import backing_horns as bh
from backing_sampled_instrument import SampledInstrument

ROOT = pathlib.Path(__file__).resolve().parents[1] / "assets" / "instruments"
SR = 44100
PACKS = {"clarinet": "clarinet", "flute": "flute", "alto_sax": "alto", "soprano_sax": "soprano", "baritone_sax": "baritone"}
MTG = ("soprano_sax", "baritone_sax")
# A held note per pack: the middle of the range, and the soprano's top, where the recordings sit 30-45 cents sharp.
NOTES = {"clarinet": (66,), "flute": (79,), "alto_sax": (63,), "soprano_sax": (72, 86), "baritone_sax": (46,)}


@pytest.fixture
def horns_on(monkeypatch):
    monkeypatch.setenv("MUSIC_HORNS", "1")
    yield


def _manifest(pack):
    return json.loads((ROOT / pack / "manifest.json").read_text(encoding="utf-8"))


def _zone_lists(m):
    # The sustain zones and every articulation's (staccato; the flute's vibrato sustain once its pack has it).
    return [m["zones"]] + [zones for zones in (m.get("articulations") or {}).values() if zones]


def _takes(m):
    return [t for zones in _zone_lists(m) for z in zones for la in z["layers"] for t in la["takes"]]


def _licences():
    return json.loads((ROOT / "instrument_licenses.json").read_text(encoding="utf-8"))["packs"]


def _f0_cents(x, midi):
    want = 440.0 * 2 ** ((midi - 69) / 12)
    x = x - x.mean()
    n = len(x)
    lo, hi = int(SR / (want * 2 ** (1 / 12))), int(SR / (want / 2 ** (1 / 12))) + 1
    spec = np.fft.rfft(x, 2 * n)
    ac = np.fft.irfft(spec * np.conj(spec))[:n]
    ac = ac / (ac[0] + 1e-12)
    k = lo + int(np.argmax(ac[lo:hi]))
    a, b, c = ac[k - 1], ac[k], ac[k + 1]
    d = 0.5 * (a - c) / (a - 2 * b + c + 1e-12)
    return 1200 * np.log2(SR / (k + d) / want)


@pytest.mark.parametrize("pack", list(PACKS))
def test_manifest_schema_and_files(pack):
    m = _manifest(pack)
    h = bh.HORNS[PACKS[pack]]
    assert h.pack == ROOT / pack
    assert m["sr"] == SR and m["source"]
    low, high = m["range"]
    assert h.low <= low < high <= h.high, (m["range"], h.low, h.high)
    for zones in _zone_lists(m):
        keys = [z["key"] for z in zones]
        assert keys == sorted(set(keys)) and keys
        assert low <= keys[0] and keys[-1] <= high
        for z in zones:
            vels = [la["velocity"] for la in z["layers"]]
            assert vels == sorted(set(vels)) and vels
            for la in z["layers"]:
                assert la["takes"]
                for t in la["takes"]:
                    assert {"file", "cents", "gain"} <= set(t) and t["gain"] > 0 and abs(t["cents"]) < 75
    listed = {t["file"] for t in _takes(m)}
    on_disk = {p.name for p in (ROOT / pack).glob("*.flac")}
    assert listed == on_disk  # nothing listed is missing, nothing on disk is unlisted
    for f in sorted(listed)[:: max(1, len(listed) // 6)]:  # a sample of the files: mono 16-bit 44.1 kHz FLAC
        info = sf.info(str(ROOT / pack / f))
        assert (info.samplerate, info.channels, info.format, info.subtype) == (SR, 1, "FLAC", "PCM_16")


@pytest.mark.parametrize("pack", list(PACKS))
def test_licence_and_readme_ship_with_the_pack(pack):
    licence = (ROOT / pack / "LICENSE").read_text(encoding="utf-8")
    readme = (ROOT / pack / "README.md").read_text(encoding="utf-8")
    if pack in MTG:
        assert "Attribution 4.0 International" in licence
    else:
        assert "CC0 1.0 Universal" in licence
    record = next(r for r in _licences() if r["pack"] == pack)
    assert record["source_commit"].split()[0] in readme


def test_central_licence_table_lists_every_pack():
    folders = {p.name for p in ROOT.iterdir() if p.is_dir()}
    records = _licences()
    assert {r["pack"] for r in records} == folders
    table = (ROOT / "INSTRUMENT_LICENSES.md").read_text(encoding="utf-8")
    for r in records:
        assert f"`{r['pack']}`" in table and r["credit_line"] in table
        assert {"spdx", "commercial_use", "modification", "redistribution", "attribution_required", "files_kept"} <= set(r)


@pytest.mark.parametrize("pack", MTG)
def test_mtg_packs_carry_the_attribution_line(pack):
    record = next(r for r in _licences() if r["pack"] == pack)
    line = record["credit_line"]
    assert record["attribution_required"] and "CC-BY-3.0" in record["spdx"] and "CC-BY-4.0" in record["spdx"]
    for must in ("by MTG", "freesound.org/people/MTG/packs/", "creativecommons.org/licenses/by/3.0/",
                 "creativecommons.org/licenses/by/4.0/", "kinwie", "github.com/sfzinstruments/MTG.SoloSax", "Edited"):
        assert must in line, must
    assert line in (ROOT / pack / "README.md").read_text(encoding="utf-8")


def test_mtg_takes_are_round_robins_with_their_own_tuning():
    for pack in MTG:
        m = _manifest(pack)
        assert "articulations" not in m  # sustain only: a short note plays the sustain head
        for z in m["zones"]:
            assert len(z["layers"]) == 1 and len(z["layers"][0]["takes"]) >= 2
        assert max(abs(t["cents"]) for t in _takes(m)) > 15  # recorded at A = 442 and drifting: corrected per take


def test_clarinet_short_notes_know_their_attack_and_avoid_scoops(horns_on):
    m = _manifest("clarinet")
    stac = [t for z in m["articulations"]["staccato"] for la in z["layers"] for t in la["takes"]]
    assert stac and all("attack_cents" in t for t in stac)
    assert bh.HORNS["clarinet"].steady_attacks
    for z in bh._pack("clarinet")["staccato"].zones:
        steady = bh._steady_attack_zone(z)
        for la, la2 in zip(z["layers"], steady["layers"]):
            if any(abs(t["attack_cents"]) <= bh.ATTACK_CENTS_MAX for t in la["takes"]):
                assert all(abs(t["attack_cents"]) <= bh.ATTACK_CENTS_MAX for t in la2["takes"])


def test_flute_low_short_notes_play_a_low_recording():
    m = _manifest("flute")
    keys = [z["key"] for z in m["articulations"]["staccato"]]
    assert keys[0] <= 64  # a low short note is not an A4 shifted down nine semitones
    derived = [t for z in m["articulations"]["staccato"] for la in z["layers"] for t in la["takes"] if t.get("derived_from")]
    assert derived and all(t["file"].startswith("sus_") for t in derived)


@pytest.mark.parametrize("pack", list(PACKS))
def test_a_rendered_note_is_finite_and_in_tune(horns_on, pack):
    name = PACKS[pack]
    assert bh.available(name)
    inst = SampledInstrument(ROOT / pack)
    assert inst.sr == SR and inst.zones
    for midi in NOTES[pack]:
        y = bh.render_line([bh.HornNote(0.0, 1.2, midi, 0.6, "sustain")], SR, gain=1.0, seconds=1.6, instrument=name)
        assert y is not None and np.all(np.isfinite(y)) and 0.01 < float(np.abs(y).max()) < 1.0
        cents = _f0_cents(y[int(0.3 * SR): int(0.9 * SR)].astype(np.float64), midi)
        assert abs(cents) < 15, (pack, midi, cents)
    hit = bh.render_line([bh.HornNote(0.0, 0.2, NOTES[pack][0], 0.85, "staccato")], SR, gain=1.0, instrument=name)
    assert np.all(np.isfinite(hit)) and 0.0 < float(np.abs(hit).max()) < 1.0


@pytest.mark.parametrize("part", ["pads", "hits"])
def test_wind_backgrounds_sound_as_loud_as_the_tenors(horns_on, part):
    """Horn.level (or none, where the pack is already there): each wind's background is within 1.5 dB of the tenor's."""

    def sounding_db(y):
        w = int(0.05 * SR)
        env = np.array([np.sqrt(np.mean(y[k: k + w] ** 2)) for k in range(0, len(y) - w, w)])
        on = env[env > env.max() * 0.1]
        return 20 * np.log10(np.sqrt(np.mean(on ** 2)))

    chords = ["Dm7", "G7", "Cmaj7", "A7", "Dm7", "G7", "Cmaj7", "Cmaj7"]
    tenor = sounding_db(bh.render_horn_background(chords, 8, 120, part=part, gain=1.0))
    for name in PACKS.values():
        other = sounding_db(bh.render_horn_background(chords, 8, 120, part=part, gain=1.0, instrument=name))
        assert abs(other - tenor) < 1.5, (name, part, other, tenor)
