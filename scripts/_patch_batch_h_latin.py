# -*- coding: utf-8 -*-
"""Batch H: Latin.

Four songs already in the catalog gain Latin membership without a second
record (Corcovado, Desafinado, Agua de Beber, Blue Bossa - Blue Bossa keeps
its Jazz membership and its Bossa nova groove, as the brief requires). Two are
new: Besame Mucho and Sway.

Groove reality check, measured not assumed:
    normalize_groove_label("Bolero")  -> "Pop groove"
    normalize_groove_label("Cha-Cha") -> "Pop groove"
    normalize_groove_label("Mambo")   -> "Pop groove"
Writing the honest style name would therefore give ordinary pop backing, which
the owner specifically said must not be presented as authentic Latin
accompaniment. So:
    Besame Mucho -> "Bossa nova"  (the expressive Latin grammar that exists)
    Sway         -> "Samba"       (resolves to Bossa nova today; becomes a real
                                   Samba the moment MUSIC_LATIN_GROOVES is on,
                                   which is rhythmically far closer to a
                                   cha-cha than bossa is)
Both are documented as temporary stand-ins in the record itself.

The three Jobim records keep their own extensions, so the Latin membership is
inserted into each record's existing ``_ext(...)`` call by locating the record
first - that one-line call text appears many times in the file.

Writes nothing until every anchor has matched.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "song_catalog" / "curated_songs.py"

src = TARGET.read_text(encoding="utf-8")
EOL = "\r\n" if "\r\n" in src else "\n"
lines = src.replace("\r\n", "\n").split("\n")

if "_latin_expansion_songs" in "\n".join(lines):
    raise SystemExit("already patched")

# ---- 1. Latin membership on the three Jobim records, by record, not by text.
# These three carry no extensions at all, and each ends with the same line,
# `}, composer="Antonio Carlos Jobim"),`, which occurs many times in the file.
# So each record is located first and only the closing line inside its OWN
# bounds is rewritten. An earlier version of this script searched forward for
# the next `extensions=_ext(` instead and found Meditation's, 25 lines below
# Corcovado - bounding the search by the next record is the whole point.
CLOSER = '        }, composer="Antonio Carlos Jobim"),'
NEW_CLOSER = (
    '        }, composer="Antonio Carlos Jobim",\n'
    '          extensions=_ext(additional_genres=["Latin"])),'
)

for title in ("Desafinado", "Corcovado", "Agua de Beber"):
    starts = [i for i, l in enumerate(lines)
              if re.search(r'_s\("%s", "Antonio Carlos Jobim"' % re.escape(title), l)]
    if len(starts) != 1:
        raise SystemExit(f"{title}: {len(starts)} record definitions found")
    start = starts[0]
    end = next((i for i in range(start + 1, len(lines))
                if re.match(r"^        _s\(", lines[i])), len(lines))
    hits = [i for i in range(start, end) if lines[i] == CLOSER]
    if len(hits) != 1:
        raise SystemExit(
            f"{title}: expected 1 closing line in record lines "
            f"{start + 1}-{end}, found {len(hits)}")
    if any("additional_genres" in lines[i] for i in range(start, end)):
        raise SystemExit(f"{title}: already has additional_genres")
    lines[hits[0]] = NEW_CLOSER
    print(f"  {title}: record lines {start + 1}-{end}, closer rewritten at {hits[0] + 1}")

body = "\n".join(lines)

# ---- 2. Blue Bossa keeps Jazz and Bossa nova, and gains Latin.
BB_OLD = """            extensions=_ext(
                default_bpm=135,
                default_groove="Bossa nova",
                jazz_standard_flagship=True,"""
BB_NEW = """            extensions=_ext(
                additional_genres=["Latin"],
                default_bpm=135,
                default_groove="Bossa nova",
                jazz_standard_flagship=True,"""
if body.count(BB_OLD) != 1:
    raise SystemExit(f"Blue Bossa anchor: {body.count(BB_OLD)} matches")
body = body.replace(BB_OLD, BB_NEW)

# ---- 3. Two new records.
HELPER = '''def _latin_expansion_songs() -> list[dict[str, Any]]:
    """Batch H: Besame Mucho and Sway.

    Both are in D minor because every source consulted says so; the keys were
    not spread apart to manufacture variety. What separates them is the
    harmony and the feel - Besame Mucho turns on its minor iv (Gm6) and lifts
    to a major-key bridge, Sway stays minor throughout and moves on the
    half-diminished ii, and the two sit on different grooves at different
    tempos.

    Neither bolero nor cha-cha exists in the engine, and writing those names
    would silently produce Pop groove. The grooves stored here are deliberate
    stand-ins and every record says so in its own notes.
    """
    return [
        _s("Besame Mucho", "Consuelo Velazquez", "Latin", "Dm", {
            "A1": ["Dm7", "Dm7", "Gm6", "A7", "Dm7", "Dm7", "A7", "Dm7"],
            "A2": ["Dm7", "Dm7", "Gm6", "A7", "Dm7", "D7", "Gm7", "C7"],
            "Bridge": ["Fmaj7", "Fmaj7", "Bbmaj7", "Bbmaj7", "Gm7", "A7", "Dm7", "A7"],
            "A3": ["Dm7", "Dm7", "Gm6", "A7", "Dm7", "Dm7", "A7", "Dm7"],
            "Solo": [
                "Dm7", "Dm7", "Gm6", "A7", "Dm7", "Dm7", "A7", "Dm7",
                "Dm7", "Dm7", "Gm6", "A7", "Dm7", "D7", "Gm7", "C7",
                "Fmaj7", "Fmaj7", "Bbmaj7", "Bbmaj7", "Gm7", "A7", "Dm7", "A7",
                "Dm7", "Dm7", "Gm6", "A7", "Dm7", "Dm7", "A7", "Dm7",
            ],
        }, composer="Consuelo Velazquez",
          section_order=["A1", "A2", "Bridge", "A3", "Solo"],
          chart_versions=_levels(
              beginner={
                  "A1": ["Dm", "Dm", "Gm", "A", "Dm", "Dm", "A", "Dm"],
                  "A2": ["Dm", "Dm", "Gm", "A", "Dm", "D", "Gm", "C"],
                  "Bridge": ["F", "F", "Bb", "Bb", "Gm", "A", "Dm", "A"],
                  "A3": ["Dm", "Dm", "Gm", "A", "Dm", "Dm", "A", "Dm"],
                  "Solo": [
                      "Dm", "Dm", "Gm", "A", "Dm", "Dm", "A", "Dm",
                      "Dm", "Dm", "Gm", "A", "Dm", "D", "Gm", "C",
                      "F", "F", "Bb", "Bb", "Gm", "A", "Dm", "A",
                      "Dm", "Dm", "Gm", "A", "Dm", "Dm", "A", "Dm",
                  ],
              },
              intermediate={
                  "A1": ["Dm7", "Dm7", "Gm6", "A7", "Dm7", "Dm7", "A7", "Dm7"],
                  "A2": ["Dm7", "Dm7", "Gm6", "A7", "Dm7", "D7", "Gm7", "C7"],
                  "Bridge": ["Fmaj7", "Fmaj7", "Bbmaj7", "Bbmaj7", "Gm7", "A7", "Dm7", "A7"],
                  "A3": ["Dm7", "Dm7", "Gm6", "A7", "Dm7", "Dm7", "A7", "Dm7"],
                  "Solo": [
                      "Dm7", "Dm7", "Gm6", "A7", "Dm7", "Dm7", "A7", "Dm7",
                      "Dm7", "Dm7", "Gm6", "A7", "Dm7", "D7", "Gm7", "C7",
                      "Fmaj7", "Fmaj7", "Bbmaj7", "Bbmaj7", "Gm7", "A7", "Dm7", "A7",
                      "Dm7", "Dm7", "Gm6", "A7", "Dm7", "Dm7", "A7", "Dm7",
                  ],
              },
              advanced={
                  "A1": ["Dm9", "Dm6", "Gm9", "A7b9", "Dm9", "Dm6", "A7b13", "Dm9"],
                  "A2": ["Dm9", "Dm6", "Gm9", "A7b9", "Dm9", "D7#9", "Gm9", "C13"],
                  "Bridge": ["Fmaj9", "F6", "Bbmaj9", "Bb6", "Gm9", "A7b13", "Dm9", "A7b9"],
                  "A3": ["Dm9", "Dm6", "Gm9", "A7b9", "Dm9", "Dm6", "A7b13", "Dm9"],
                  "Solo": [
                      "Dm9", "Dm6", "Gm9", "A7b9", "Dm9", "Dm6", "A7b13", "Dm9",
                      "Dm9", "Dm6", "Gm9", "A7b9", "Dm9", "D7#9", "Gm9", "C13",
                      "Fmaj9", "F6", "Bbmaj9", "Bb6", "Gm9", "A7b13", "Dm9", "A7b9",
                      "Dm9", "Dm6", "Gm9", "A7b9", "Dm9", "Dm6", "A7b13", "Dm9",
                  ],
              },
          ),
          lyric_cues={
              "A1": ["Slow and declamatory - a bolero, so let the line breathe over the bar"],
              "A2": ["Same eight bars, then the Gm7-C7 turns the music toward the bridge"],
              "Bridge": ["Lifts into the relative major - the brightest eight bars in the song"],
              "A3": ["Final A; the minor iv in bar 3 is the sound the song is known for"],
              "Solo": ["A full 32-bar AABA chorus - the obvious place for a saxophone to sing"],
          },
          extensions=_ext(
              additional_genres=["Jazz"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** written by **Consuelo Velazquez**, a **bolero** "
                  "in **4/4**, and published most often in **D minor** (one "
                  "edition gives C minor, which is named here rather than "
                  "hidden). **The form is not settled in the sources:** they give "
                  "**ABA**, **32-bar AABA** and a **44-bar AABC**; this chart "
                  "uses 32-bar AABA. Published tempo markings also disagree - one "
                  "edition marks a half note at 72, another a quarter note at "
                  "112 - and we take **112** while naming the other. **Ours:** "
                  "every bar of harmony, the 32-bar solo chorus and the tier "
                  "colours. **Groove limitation, temporary:** the engine has **no "
                  "bolero grammar**, and writing the label 'Bolero' would "
                  "silently resolve to **Pop groove**, so this song is set to "
                  "**Bossa nova** - the expressive Latin feel that does exist. "
                  "That is a stand-in, not an authentic bolero, and it should be "
                  "re-pointed when a bolero groove ships. No melody or lyric is "
                  "reproduced."
              ),
              default_bpm=112,
              default_groove="Bossa nova",
              time_signature="4/4",
              form="32-bar AABA bolero (harmony arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Latin", "Bolero", "Jazz", "Ballad", "Minor Key",
                               "Saxophone Friendly", "Clarinet Friendly", "Flute Friendly"],
              groove_based=True,
              groove_is_temporary_substitute=True,
          ),
        ),
        _s("Sway", "Dean Martin", "Latin", "Dm", {
            "A1": ["Dm6", "Dm6", "Em7b5", "A7", "Dm6", "Dm6", "A7", "Dm6"],
            "A2": ["Dm6", "Dm6", "Em7b5", "A7", "Dm6", "D7", "Gm6", "A7"],
            "Bridge": ["Gm6", "Gm6", "Dm6", "Dm6", "Em7b5", "A7", "Dm6", "A7"],
            "A3": ["Dm6", "Dm6", "Em7b5", "A7", "Dm6", "Dm6", "A7", "Dm6"],
            "Solo": [
                "Dm6", "Dm6", "Em7b5", "A7", "Dm6", "Dm6", "A7", "Dm6",
                "Dm6", "Dm6", "Em7b5", "A7", "Dm6", "D7", "Gm6", "A7",
                "Gm6", "Gm6", "Dm6", "Dm6", "Em7b5", "A7", "Dm6", "A7",
                "Dm6", "Dm6", "Em7b5", "A7", "Dm6", "Dm6", "A7", "Dm6",
            ],
        }, composer="Pablo Beltran Ruiz & Luis Demetrio (English lyric by Norman Gimbel)",
          section_order=["A1", "A2", "Bridge", "A3", "Solo"],
          chart_versions=_levels(
              beginner={
                  "A1": ["Dm", "Dm", "Edim", "A", "Dm", "Dm", "A", "Dm"],
                  "A2": ["Dm", "Dm", "Edim", "A", "Dm", "D", "Gm", "A"],
                  "Bridge": ["Gm", "Gm", "Dm", "Dm", "Edim", "A", "Dm", "A"],
                  "A3": ["Dm", "Dm", "Edim", "A", "Dm", "Dm", "A", "Dm"],
                  "Solo": [
                      "Dm", "Dm", "Edim", "A", "Dm", "Dm", "A", "Dm",
                      "Dm", "Dm", "Edim", "A", "Dm", "D", "Gm", "A",
                      "Gm", "Gm", "Dm", "Dm", "Edim", "A", "Dm", "A",
                      "Dm", "Dm", "Edim", "A", "Dm", "Dm", "A", "Dm",
                  ],
              },
              intermediate={
                  "A1": ["Dm6", "Dm6", "Em7b5", "A7", "Dm6", "Dm6", "A7", "Dm6"],
                  "A2": ["Dm6", "Dm6", "Em7b5", "A7", "Dm6", "D7", "Gm6", "A7"],
                  "Bridge": ["Gm6", "Gm6", "Dm6", "Dm6", "Em7b5", "A7", "Dm6", "A7"],
                  "A3": ["Dm6", "Dm6", "Em7b5", "A7", "Dm6", "Dm6", "A7", "Dm6"],
                  "Solo": [
                      "Dm6", "Dm6", "Em7b5", "A7", "Dm6", "Dm6", "A7", "Dm6",
                      "Dm6", "Dm6", "Em7b5", "A7", "Dm6", "D7", "Gm6", "A7",
                      "Gm6", "Gm6", "Dm6", "Dm6", "Em7b5", "A7", "Dm6", "A7",
                      "Dm6", "Dm6", "Em7b5", "A7", "Dm6", "Dm6", "A7", "Dm6",
                  ],
              },
              advanced={
                  "A1": ["Dm9", "Dm6", "Em7b5", "A7b9", "Dm9", "Dm6", "A7b13", "Dm6"],
                  "A2": ["Dm9", "Dm6", "Em7b5", "A7b9", "Dm9", "D7#9", "Gm9", "A7b13"],
                  "Bridge": ["Gm9", "Gm6", "Dm9", "Dm6", "Em7b5", "A7b9", "Dm9", "A7b13"],
                  "A3": ["Dm9", "Dm6", "Em7b5", "A7b9", "Dm9", "Dm6", "A7b13", "Dm6"],
                  "Solo": [
                      "Dm9", "Dm6", "Em7b5", "A7b9", "Dm9", "Dm6", "A7b13", "Dm6",
                      "Dm9", "Dm6", "Em7b5", "A7b9", "Dm9", "D7#9", "Gm9", "A7b13",
                      "Gm9", "Gm6", "Dm9", "Dm6", "Em7b5", "A7b9", "Dm9", "A7b13",
                      "Dm9", "Dm6", "Em7b5", "A7b9", "Dm9", "Dm6", "A7b13", "Dm6",
                  ],
              },
          ),
          lyric_cues={
              "A1": ["Dance tempo, on the beat - this one does not rubato"],
              "A2": ["Same eight bars; the D7 in bar 6 pushes to the minor iv"],
              "Bridge": ["Sits on the minor iv before coming back"],
              "A3": ["Final A; land cleanly on the tonic"],
              "Solo": ["A full 32 bars - stays in D minor throughout, so work on rhythm, not keys"],
          },
          extensions=_ext(
              additional_genres=["Pop", "Jazz"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the Spanish original is **Quien sera** by **Pablo "
                  "Beltran Ruiz and Luis Demetrio** (the English lyric is Norman "
                  "Gimbel's); the 1954 recording is listed in **D minor** at "
                  "about **120 BPM** in **4/4**. **Ours, and the sourcing here is "
                  "weak:** no reliable transcription of the original chords could "
                  "be found, so **every bar of harmony below is our own "
                  "arrangement** - a half-diminished ii to V in a minor key, "
                  "which is idiomatic but is not anyone's edition. The 32-bar "
                  "AABA layout and the solo chorus are ours too. **Groove "
                  "limitation, temporary:** the recording is a **cha-cha**, and "
                  "the engine has neither cha-cha nor mambo; writing either label "
                  "would silently resolve to **Pop groove**. This song is "
                  "therefore set to **Samba**, which plays as Bossa nova today "
                  "and becomes a genuine samba as soon as the Latin grooves are "
                  "switched on - rhythmically much closer to a cha-cha than bossa "
                  "is. It is a stand-in and should be re-pointed when a cha-cha "
                  "groove ships. **Note the key coincidence:** this and Besame "
                  "Mucho are both in D minor because the sources say so, not "
                  "because they were made to match. No melody or lyric is "
                  "reproduced."
              ),
              default_bpm=120,
              default_groove="Samba",
              time_signature="4/4",
              form="32-bar AABA (harmony arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Latin", "Cha-Cha", "Pop", "Jazz", "Minor Key",
                               "Saxophone Friendly", "Flute Friendly"],
              groove_based=True,
              groove_is_temporary_substitute=True,
          ),
        ),
    ]


'''

A_ANCHOR = "def curated_song_records() -> list[dict[str, Any]]:"
A_OLD = """        *_jazz_standards_expansion_songs(),
        *_jewish_catalog_songs(),"""
A_NEW = """        *_jazz_standards_expansion_songs(),
        *_latin_expansion_songs(),
        *_jewish_catalog_songs(),"""

if body.count(A_ANCHOR) != 1:
    raise SystemExit(f"anchor: {body.count(A_ANCHOR)} matches")
if body.count(A_OLD) != 1:
    raise SystemExit(f"list anchor: {body.count(A_OLD)} matches")

body = body.replace(A_ANCHOR, HELPER + A_ANCHOR)
body = body.replace(A_OLD, A_NEW)

TARGET.write_text(body.replace("\n", EOL) if EOL == "\r\n" else body, encoding="utf-8")
print("patched", TARGET)
