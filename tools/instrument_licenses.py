"""Write ``assets/instruments/instrument_licenses.json`` and ``assets/instruments/INSTRUMENT_LICENSES.md``.

usage: python -I tools/instrument_licenses.py

One record per pack folder in ``assets/instruments``. The licence facts come from each pack's own README / LICENSE /
CREDITS and, for the BE2 batch 2 packs, from the sample sourcing agent's ``licensing_manifest.json`` (2026-12-07; the
credit lines are copied from it verbatim). File counts and sizes are measured from disk each time this runs. Rights
answers are a plain reading of the licence texts, not legal advice.
"""

from __future__ import annotations

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1] / "assets" / "instruments"

VSCO = dict(
    library="VS Chamber Orchestra 2: Community Edition (Versilian Studios)",
    source_url="https://github.com/sgossner/VSCO-2-CE",
    source_commit="440300901dfe9275fd84e0b7763af1f8443ae62e",
    spdx="CC0-1.0",
    commercial_use=True, modification=True, redistribution=True, attribution_required=False,
    conditions=("None binding. VSCO's Readme.txt asks (not a licence condition) that the samples are not sold directly and "
                "that Versilian Studios / Sam Gossner be credited where applicable; the pack README gives that credit."),
)
VCSL = dict(
    library="Versilian Community Sample Library (VCSL)",
    source_url="https://github.com/sgossner/VCSL",
    spdx="CC0-1.0",
    commercial_use=True, modification=True, redistribution=True, attribution_required=False,
    conditions="None.",
)
CC0_FREE = dict(spdx="CC0-1.0", commercial_use=True, modification=True, redistribution=True, attribution_required=False,
                conditions="None.")
MTG_CONDITIONS = ("Keep the credit line, a link to each licence and to the source, and say the samples were modified "
                  "(CC BY 3.0 s4(b), CC BY 4.0 s3(a)). No added terms or technical measures that stop recipients exercising "
                  "the licence. No endorsement implied. The app should also show this credit where users can see it.")

PACKS = [
    dict(pack="brazilian_percussion", instrument="Samba percussion stand-ins (bass drums, frame drums, tambourines, "
         "shakers, agogo)", **VCSL, source_commit="upstream revision not pinned at import (added to this repo in dd50b8ec, 2026-11-24); CC0 confirmed from the pack LICENSE",
         licence_file="LICENSE (VCSL's CC0 1.0 text)",
         credit_line="Optional (not required): Percussion samples from the Versilian Community Sample Library "
                     "(github.com/sgossner/VCSL), CC0 1.0.",
         files_kept="11 voices (see README table): VCSL recordings standing in for surdo, pandeiro, tamborim, ganza, agogo"),
    dict(pack="double_bass", instrument="Double bass, pizzicato (1958 Otto Rubner)", library="dsmolken.double-bass, played "
         "and mapped by D. Smolken", source_url="https://github.com/sfzinstruments/dsmolken.double-bass",
         source_commit="upstream revision not pinned at import (added to this repo in 6ec3ce9d, 2026-11-06); CC0 confirmed from the pack LICENSE", licence_file="LICENSE (CC0 1.0 text)", **CC0_FREE,
         credit_line="Optional (not required): Double bass samples by D. Smolken (github.com/sfzinstruments/dsmolken.double-bass), CC0 1.0.",
         files_kept="8 zones (MIDI 27-52), 3 layers x 3 takes, pizzicato"),
    dict(pack="electric_guitar", instrument="Electric guitar, direct (Epiphone Emily the Strange)", library="Karoryfer "
         "Emily guitar (karoryfer.emilyguitar), played and mapped by D. Smolken",
         source_url="https://github.com/sfzinstruments/karoryfer.emilyguitar", source_commit="upstream revision not pinned at import (added to this repo in 683066eb, 2026-11-06); CC0 confirmed from the pack LICENSE",
         licence_file="LICENSE (CC0 1.0 text)", **CC0_FREE,
         credit_line="Optional (not required): Electric guitar samples from Karoryfer Lecolds' Emily guitar, played by "
                     "D. Smolken (github.com/sfzinstruments/karoryfer.emilyguitar), CC0 1.0.",
         files_kept="12 zones (MIDI 37-69), 3 layers x 3 takes, plus 10 dead strokes and 6 release noises"),
    dict(pack="grand_piano", instrument="Grand piano (Steinway B, close mic, no pedal)", **VCSL,
         source_commit="upstream revision not pinned at import (added to this repo in 1948f1de, 2026-11-06); CC0 confirmed from the pack LICENSE", licence_file="LICENSE (VCSL's CC0 1.0 text)",
         credit_line="Optional (not required): Piano samples from the Versilian Community Sample Library "
                     "(github.com/sgossner/VCSL), CC0 1.0.",
         files_kept="12 zones (MIDI 40-84), 3 layers"),
    dict(pack="latin_percussion", instrument="Latin percussion (conga, tumba, bongos, claves, shaker, cowbell, agogo, "
         "tambourine, cabasa)", **VCSL, source_commit="upstream revision not pinned at import (added to this repo in f1ebc7cd, 2026-11-24); CC0 confirmed from the pack LICENSE",
         licence_file="LICENSE (VCSL's CC0 1.0 text)",
         credit_line="Optional (not required): Percussion samples from the Versilian Community Sample Library "
                     "(github.com/sgossner/VCSL), CC0 1.0.",
         files_kept="14 voices (see README table), one-shot hits"),
    dict(pack="samba_authentic", instrument="Samba percussion: surdos, pandeiro, tamborim (real instruments)",
         library="Freesound recordings by Vivabarca1899 (CC BY 3.0), MeanRaccoon (CC0), igorfiche01 (CC0)",
         source_url="https://freesound.org (per-file URLs in CREDITS.md and ATTRIBUTION.json)",
         source_commit="n/a (Freesound HQ previews, sound ids in ATTRIBUTION.json)",
         spdx="CC-BY-3.0 (surdo_low_open_* only) AND CC0-1.0 (all other files)",
         licence_file="LICENSE (per-file licences, CC BY 3.0 + CC0 1.0) + CREDITS.md + ATTRIBUTION.json",
         commercial_use=True, modification=True, redistribution=True, attribution_required=True,
         conditions="The four surdo_low_open files are CC BY 3.0: keep the credit, the licence link and the note that they "
                    "were changed (CREDITS.md). The other files are CC0.",
         credit_line="\"Surdo.wav\" by Vivabarca1899 (https://freesound.org/people/Vivabarca1899/sounds/144146/), licensed "
                     "under CC BY 3.0 (https://creativecommons.org/licenses/by/3.0/). Changed: see Modifications. Files: "
                     "surdo_low_open_v1_r1.flac, surdo_low_open_v1_r2.flac, surdo_low_open_v1_r3.flac, surdo_low_open_v1_r4.flac.",
         files_kept="5 voices: surdo low (4, CC BY 3.0), surdo high (8), pandeiro bass (5), pandeiro jingle (14), tamborim (10)"),
    dict(pack="tenor_sax", instrument="Tenor saxophone (concert Ab2-E5)", **VCSL,
         source_commit="c1ea7bcc3c7309650ab0da9d15c9cd1fbc4a4c7e", licence_file="LICENSE (VCSL's CC0 1.0 text)",
         credit_line="Optional (not required): Tenor saxophone samples from the Versilian Community Sample Library "
                     "(github.com/sgossner/VCSL), CC0 1.0.",
         files_kept="Non-Vibrato sustain every whole tone (17) + staccato 2 layers (31); MIDI 44-76"),
    dict(pack="trombone", instrument="Tenor trombone (1950s Olds Super, concert F2-G4)", **VSCO,
         licence_file="LICENSE (VSCO 2 CE's CC0 1.0 text)",
         credit_line="Trombone samples from VS Chamber Orchestra 2: Community Edition by Versilian Studios (recorded by Sam "
                     "Gossner & Simon Dalzell; sample cutting by Elan Hickler/Soundemote), "
                     "http://vis.versilstudios.net/vsco-community.html, CC0 1.0.",
         files_kept="Sustain 2 layers (16 notes) + short 2 layers x 2 round robins (15 notes); MIDI 41-67"),
    dict(pack="trumpet", instrument="Trumpet (concert F3-C6)", **VSCO, licence_file="LICENSE (VSCO 2 CE's CC0 1.0 text)",
         credit_line="Trumpet samples from VS Chamber Orchestra 2: Community Edition by Versilian Studios (recorded by Sam "
                     "Gossner & Simon Dalzell; sample cutting by Elan Hickler/Soundemote), "
                     "http://vis.versilstudios.net/vsco-community.html, CC0 1.0.",
         files_kept="Sustain 2 layers (10 notes) + staccato 3 layers x 2 round robins (11 notes); MIDI 53-84"),
    # --- BE2 batch 2 (2026-12-07): facts and credit lines from licensing_manifest.json ---------------------------
    dict(pack="clarinet", instrument="Clarinet (B-flat, concert D3-F6)", **{**VSCO, "library": VSCO["library"] + ", Woodwinds/Clarinet"},
         licence_file="LICENSE (VSCO 2 CE's CC0 1.0 text)",
         credit_line="Clarinet samples from VS Chamber Orchestra 2: Community Edition by Versilian Studios (recorded by Sam "
                     "Gossner & Simon Dalzell; sample cutting by Elan Hickler/Soundemote), "
                     "http://vis.versilstudios.net/vsco-community.html, CC0 1.0.",
         files_kept="susLong 11 notes x 3 layers (incl. the file named F#5, which sounds F6) + stac 11 notes x 3 layers x 2 "
                    "round robins (D6 has no soft layer); MIDI 50-89; one channel"),
    dict(pack="flute", instrument="Flute (concert C4-C7)", **{**VSCO, "library": VSCO["library"] + ", Woodwinds/Flute"},
         licence_file="LICENSE (VSCO 2 CE's CC0 1.0 text)",
         credit_line="Flute samples from VS Chamber Orchestra 2: Community Edition by Versilian Studios (recorded by Sam "
                     "Gossner & Simon Dalzell; sample cutting by Elan Hickler/Soundemote), "
                     "http://vis.versilstudios.net/vsco-community.html, CC0 1.0.",
         files_kept="susNV (non-vibrato) 10 notes, 1-2 layers + stac A4-C7 8 notes x 2-3 layers x 2 round robins (C4/E4 short "
                    "notes play the sustain head) + susvib (vibrato sustain) 10 notes, 1 layer, 13 files; MIDI 60-96; one "
                    "channel; expressive vibrato and the single v4 staccato layer left out"),
    dict(pack="alto_sax", instrument="Alto saxophone (concert Db3-Ab5)", library="Weresax by Karoryfer Lecolds",
         source_url="https://github.com/sfzinstruments/karoryfer.weresax",
         source_commit="a4d756b21d2a573aca0d840cce7e71ba5effd4c6 (licence commit 8cdbcf4f06, 2022-11-04)",
         licence_file="LICENSE (Weresax's CC0 1.0 text)", **CC0_FREE,
         credit_line="Optional (not required): Alto saxophone samples from Weresax by Karoryfer Lecolds "
                     "(github.com/sfzinstruments/karoryfer.weresax), CC0 1.0.",
         files_kept="Condenser mic, rr1, p and f layers, every whole tone MIDI 49-79 (Ab5 = 80 played from G5); sustain only"),
    dict(pack="soprano_sax", instrument="Soprano saxophone (concert Ab3-E6)",
         library="MTG Solo Saxophones (sfzinstruments/MTG.SoloSax, mapped by kinwie), from Freesound pack 20251 "
                 "\"Sax Soprano single notes\" by MTG",
         source_url="https://github.com/sfzinstruments/MTG.SoloSax ; upstream https://freesound.org/people/MTG/packs/20251/",
         source_commit="b494d256549b3d088fdec176ce82867f8a1f58b2",
         spdx="CC-BY-3.0 (upstream samples) AND CC-BY-4.0 (sfz packaging/edits)",
         licence_file="LICENSE (MTG.SoloSax's CC BY 4.0 text) + README.md (credit, CC BY 3.0 link)",
         commercial_use=True, modification=True, redistribution=True, attribution_required=True, conditions=MTG_CONDITIONS,
         credit_line="Soprano saxophone samples: \"Sax Soprano single notes\" by MTG (Music Technology Group, Universitat "
                     "Pompeu Fabra; good-sounds.org), https://freesound.org/people/MTG/packs/20251/, licensed CC BY 3.0 "
                     "(https://creativecommons.org/licenses/by/3.0/); trimmed and mapped by kinwie in \"MTG Solo "
                     "Saxophones\" (https://github.com/sfzinstruments/MTG.SoloSax), CC BY 4.0 "
                     "(https://creativecommons.org/licenses/by/4.0/). Edited for this app: cut, faded, converted to mono "
                     "16-bit FLAC, level and tuning offsets measured.",
         files_kept="sop_p and sop_f (two takes, one layer) every whole tone MIDI 56-88; sustain only"),
    dict(pack="baritone_sax", instrument="Baritone saxophone (concert C2-A4)",
         library="MTG Solo Saxophones (sfzinstruments/MTG.SoloSax, mapped by kinwie), from Freesound pack 20253 "
                 "\"Sax Baritone single notes\" by MTG",
         source_url="https://github.com/sfzinstruments/MTG.SoloSax ; upstream https://freesound.org/people/MTG/packs/20253/",
         source_commit="b494d256549b3d088fdec176ce82867f8a1f58b2",
         spdx="CC-BY-3.0 (upstream samples) AND CC-BY-4.0 (sfz packaging/edits)",
         licence_file="LICENSE (MTG.SoloSax's CC BY 4.0 text) + README.md (credit, CC BY 3.0 link)",
         commercial_use=True, modification=True, redistribution=True, attribution_required=True, conditions=MTG_CONDITIONS,
         credit_line="Baritone saxophone samples: \"Sax Baritone single notes\" by MTG (Music Technology Group, Universitat "
                     "Pompeu Fabra; good-sounds.org), https://freesound.org/people/MTG/packs/20253/, licensed CC BY 3.0 "
                     "(https://creativecommons.org/licenses/by/3.0/); trimmed and mapped by kinwie in \"MTG Solo "
                     "Saxophones\" (https://github.com/sfzinstruments/MTG.SoloSax), CC BY 4.0 "
                     "(https://creativecommons.org/licenses/by/4.0/). Edited for this app: cut, faded, converted to mono "
                     "16-bit FLAC, level and tuning offsets measured.",
         files_kept="bar_p, bar_m and bar_f (three takes, one layer; p missing at C2 and D2) every whole tone MIDI 36-68 "
                    "(A4 = 69 played from G#4); sustain only"),
    # --- BE2 guitars (2026-12-07, tools/prepare_guitar_packs.py): facts and credit lines from licensing_manifest.json.
    # A pack listed here but not built yet is skipped (it joins the table once its folder exists).
    dict(pack="acoustic_guitar_steel", instrument="Steel-string acoustic guitar (E2-C6)",
         library="Meta Steel Guitar (Meta Open Sound)",
         source_url="https://github.com/facebookincubator/Meta-open-sound/tree/main/systems/instruments/meta-steel-guitar",
         source_commit="514c926efecdb3c7812bf00eedf8e5c8d61dd681 (release meta-steel-guitar-v1.0.0, "
                       "asset meta-open-sound-meta-steel-guitar-wav.zip)",
         licence_file="LICENSE (Meta Steel Guitar's CC0 1.0 text)", **{**CC0_FREE, "conditions": (
             "None. CC0 grants no trademark rights: Meta's name and logo are not used in a way that suggests endorsement.")},
         credit_line="Optional (not required): Steel-string guitar samples from Meta Steel Guitar, Meta Open Sound "
                     "(github.com/facebookincubator/Meta-open-sound), CC0 1.0.",
         files_kept="23 zones every 2 semitones MIDI 40-84, one string per zone (first position: low E 40-44, A 46-48, "
                    "D 50-54, G 56-58, B 60-62, high E 64-84), all 3 layers, 1 take; L+R summed; cut 4.0 s / 3.0 s"),
    dict(pack="acoustic_guitar_nylon", instrument="Nylon-string (classical) guitar (E2-B5)",
         library="Meta Nylon Guitar (Meta Open Sound)",
         source_url="https://github.com/facebookincubator/Meta-open-sound/tree/main/systems/instruments/meta-nylon-guitar",
         source_commit="514c926efecdb3c7812bf00eedf8e5c8d61dd681 (release meta-nylon-guitar-v1.0.0, "
                       "asset meta-open-sound-meta-nylon-guitar-wav.zip)",
         licence_file="LICENSE (Meta Nylon Guitar's CC0 1.0 text)", **{**CC0_FREE, "conditions": (
             "None. CC0 grants no trademark rights: Meta's name and logo are not used in a way that suggests endorsement.")},
         credit_line="Optional (not required): Nylon-string guitar samples from Meta Nylon Guitar, Meta Open Sound "
                     "(github.com/facebookincubator/Meta-open-sound), CC0 1.0.",
         files_kept="22 zones every 2 semitones MIDI 40-82 (B5 = 83 played from A#5), one string per zone (first position), "
                    "layers Vel01Finger / Vel02Pick / Vel03Pick, 1 take; per-take tuning (high E string up to ~-37 cents)"),
    dict(pack="archtop_guitar", instrument="Archtop jazz guitar, magnetic pickup (Db2-C6)",
         library="Shinyguitar by Karoryfer Lecolds, played and mapped by D. Smolken",
         source_url="https://github.com/sfzinstruments/karoryfer.shinyguitar",
         source_commit="57243cca85277dbcc120ce17c6178032f93c80f3 (licence commit 2ccfc756c2, 2022-11-04)",
         licence_file="LICENSE (Shinyguitar's CC0 1.0 text)", **{**CC0_FREE, "conditions": (
             "None for the samples. The signature in Shinyguitar.bank.xml (not shipped) is a Sforzando GUI lock with no "
             "licence effect.")},
         credit_line="Optional (not required): Archtop guitar samples from Shinyguitar by Karoryfer Lecolds, played and "
                     "mapped by D. Smolken (github.com/sfzinstruments/karoryfer.shinyguitar), CC0 1.0.",
         files_kept="Pickup signal: 17 zones MIDI 37-84 (every 3 semitones), layers vl1/vl3/vl4 x rr1-rr2, plus 10 muted "
                    "strokes (dead) and 5 release noises; cut 3.0 s"),
]

# Packs whose prep tool exists but which a server may not have built yet (tools/prepare_guitar_packs.py).
NOT_BUILT_OK = frozenset({"acoustic_guitar_steel", "acoustic_guitar_nylon", "archtop_guitar"})


def measured(pack: str) -> dict:
    folder = ROOT / pack
    audio = [p for p in folder.iterdir() if p.suffix.lower() in (".flac", ".wav")]
    return {"audio_files": len(audio), "size_mb": round(sum(p.stat().st_size for p in folder.iterdir() if p.is_file()) / 1e6, 2)}


def yes(v: bool) -> str:
    return "yes" if v else "no"


def main() -> None:
    folders = sorted(p.name for p in ROOT.iterdir() if p.is_dir())
    known = [p["pack"] for p in PACKS]
    missing = sorted(set(folders) - set(known))
    if missing:
        raise SystemExit(f"no licence record for {missing}")
    records = []
    for p in sorted(PACKS, key=lambda r: r["pack"]):
        if p["pack"] not in folders:
            if p["pack"] in NOT_BUILT_OK:
                print(f"{p['pack']}: not built yet, left out of the table")
                continue
            raise SystemExit(f"{p['pack']}: no such folder")
        records.append({**p, **measured(p["pack"])})
    doc = {"generated_by": "tools/instrument_licenses.py", "note": "Rights answers are a plain reading of the licence "
           "texts, not legal advice. attribution_required packs must show credit_line wherever the samples are distributed.",
           "packs": records}
    (ROOT / "instrument_licenses.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    lines = [
        "# Instrument sample licences",
        "",
        "Every recorded instrument pack in `assets/instruments`, its source and what its licence allows. Generated by",
        "`tools/instrument_licenses.py` (the same data, machine-readable: `instrument_licenses.json`). Each pack folder also",
        "has its own README (provenance, processing) and its library's licence text. Rights answers are a plain reading of",
        "the licence texts, not legal advice.",
        "",
        "**Credit required:** `baritone_sax`, `soprano_sax` (MTG, CC BY 3.0 + CC BY 4.0) and the four `surdo_low_open` files",
        "of `samba_authentic` (CC BY 3.0). Their credit lines below must ship with the samples and should be shown in the",
        "app's credits. Every other pack is CC0; its credit line is given as a courtesy.",
        "",
        "| Pack | Instrument | Source (library, URL, commit) | Licence (SPDX) | Commercial use | Modification | Redistribution | Attribution required | Files kept | Audio files | Size (MB) |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in records:
        lines.append(f"| `{r['pack']}` | {r['instrument']} | {r['library']}; {r['source_url']}; commit {r['source_commit']} | "
                     f"{r['spdx']} | {yes(r['commercial_use'])} | {yes(r['modification'])} | {yes(r['redistribution'])} | "
                     f"{yes(r['attribution_required'])} | {r['files_kept']} | {r['audio_files']} | {r['size_mb']} |")
    lines += ["", "## Credit lines and conditions", ""]
    for r in records:
        lines += [f"### `{r['pack']}`", "", f"* Licence file: {r['licence_file']}", f"* Conditions: {r['conditions']}",
                  f"* Credit{' (required)' if r['attribution_required'] else ''}:", "", f"  > {r['credit_line']}", ""]
    (ROOT / "INSTRUMENT_LICENSES.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"{len(records)} packs: {', '.join(r['pack'] for r in records)}")


if __name__ == "__main__":
    main()
