# -*- coding: utf-8 -*-
"""Owner-directed corrections to the four charts whose harmony was unsourced.

The owner located additional references for all four and asked for targeted
musical corrections, keeping every song. What changed, and why:

Donna Lee  - the old A section sat on Abmaj7 for four of eight bars, which is
             too static for a bebop head. jazzchanges.app gives a full
             bar-by-bar grid of the Indiana changes in Ab: bar 1 is ONE bar of
             Abmaj7, then F7, then two bars of Bb7, then Bbm7-Eb7 back to Ab.
             The chart is rebuilt on that structure. Tempo 220 -> 226, the
             figure that source gives for the 1947 Savoy recording.

Sway       - the old chart invented an Em7b5 ii-V and assumed AABA. GTR gives a
             Dm-A-A7 verse loop and a chorus that leaves the tonic entirely:
             C - F - A - Bb - A, i.e. bVII - bIII - V - bVI - V, which is the
             relative-major movement the owner asked me to investigate. Form is
             now verse/chorus/outro, not AABA. Dm6 retained.

One Love   - the Gm in the verse is confirmed, as a plain TRIAD, not Gm7, and
             Eb is a triad too. Musicnotes gives Bb major as the original
             published key at a notated quarter = 75. Beginner now carries the
             sourced triads exactly; the sevenths and ninths move up a tier,
             which is what the owner asked for.

Rude       - the tonal centre was wrong. All three references say **Db major**,
             and the four-chord loop is Gb - Ab - Db - Bbm (IV-V-I-vi) in the
             SAME order in every section. Bb minor is its relative minor, which
             is why sources split. Key Bbm -> Db, and the invented pre-chorus
             and chorus reorderings are removed. Tempo 144 -> 72: the sources
             call 144 the recording's pulse and 72 the half-time count, and at
             one chord per bar 72 is what produces the relaxed feel.

Each record is located first and only the lines inside its own bounds are
replaced. Writes nothing until all four have matched exactly once.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\tmp\catalog-expansion-20261208")
TARGET = ROOT / "song_catalog" / "curated_songs.py"

src = TARGET.read_text(encoding="utf-8")
EOL = "\r\n" if "\r\n" in src else "\n"
lines = src.replace("\r\n", "\n").split("\n")

RECORD_START = re.compile(r'^        _s\("([^"]+)"')
RECORD_END = "        ),"


def bounds(title: str) -> tuple[int, int]:
    """(start, end) line indices of one record, inclusive, by its own bounds."""
    starts = [i for i, l in enumerate(lines) if (RECORD_START.match(l) or [None]) and
              RECORD_START.match(l) and RECORD_START.match(l).group(1) == title]
    if len(starts) != 1:
        raise SystemExit(f"{title}: {len(starts)} record definitions")
    start = starts[0]
    nxt = next((i for i in range(start + 1, len(lines))
                if RECORD_START.match(lines[i]) or lines[i] == "    ]"), len(lines))
    ends = [i for i in range(start, nxt) if lines[i] == RECORD_END]
    if len(ends) != 1:
        raise SystemExit(f"{title}: expected 1 closing line in {start + 1}-{nxt}, got {len(ends)}")
    return start, ends[0]


DONNA_LEE = '''        _s("Donna Lee", "Charlie Parker", "Jazz", "Ab", {
            "A1": ["Abmaj7", "F7", "Bb7", "Bb7", "Bbm7", "Eb7", "Abmaj7", "Ebm7|Ab7"],
            "B": ["Dbmaj7", "Gb7", "Abmaj7", "F7", "Bb7", "Bb7", "Bbm7", "Eb7"],
            "A2": ["Abmaj7", "F7", "Bb7", "Bb7", "Gm7b5", "C7b9", "Fm", "C7b9"],
            "C": ["Fm", "C7b9", "Fm", "Bdim7", "Cm7|F7", "Bbm7|Eb7", "Abmaj7", "Bbm7|Eb7"],
            "Solo": [
                "Abmaj7", "F7", "Bb7", "Bb7", "Bbm7", "Eb7", "Abmaj7", "Ebm7|Ab7",
                "Dbmaj7", "Gb7", "Abmaj7", "F7", "Bb7", "Bb7", "Bbm7", "Eb7",
                "Abmaj7", "F7", "Bb7", "Bb7", "Gm7b5", "C7b9", "Fm", "C7b9",
                "Fm", "C7b9", "Fm", "Bdim7", "Cm7|F7", "Bbm7|Eb7", "Abmaj7", "Bbm7|Eb7",
            ],
        }, composer="Charlie Parker (authorship also claimed by Miles Davis)",
          section_order=["A1", "B", "A2", "C", "Solo"],
          chart_versions=_levels(
              beginner={
                  "A1": ["Ab", "F7", "Bb7", "Bb7", "Bbm", "Eb7", "Ab", "Eb7"],
                  "B": ["Db", "Gb7", "Ab", "F7", "Bb7", "Bb7", "Bbm", "Eb7"],
                  "A2": ["Ab", "F7", "Bb7", "Bb7", "Gm", "C7", "Fm", "C7"],
                  "C": ["Fm", "C7", "Fm", "Bdim", "F7", "Eb7", "Ab", "Eb7"],
                  "Solo": [
                      "Ab", "F7", "Bb7", "Bb7", "Bbm", "Eb7", "Ab", "Eb7",
                      "Db", "Gb7", "Ab", "F7", "Bb7", "Bb7", "Bbm", "Eb7",
                      "Ab", "F7", "Bb7", "Bb7", "Gm", "C7", "Fm", "C7",
                      "Fm", "C7", "Fm", "Bdim", "F7", "Eb7", "Ab", "Eb7",
                  ],
              },
              intermediate={
                  "A1": ["Abmaj7", "F7", "Bb7", "Bb7", "Bbm7", "Eb7", "Abmaj7", "Ebm7|Ab7"],
                  "B": ["Dbmaj7", "Gb7", "Abmaj7", "F7", "Bb7", "Bb7", "Bbm7", "Eb7"],
                  "A2": ["Abmaj7", "F7", "Bb7", "Bb7", "Gm7b5", "C7b9", "Fm", "C7b9"],
                  "C": ["Fm", "C7b9", "Fm", "Bdim7", "Cm7|F7", "Bbm7|Eb7", "Abmaj7", "Bbm7|Eb7"],
                  "Solo": [
                      "Abmaj7", "F7", "Bb7", "Bb7", "Bbm7", "Eb7", "Abmaj7", "Ebm7|Ab7",
                      "Dbmaj7", "Gb7", "Abmaj7", "F7", "Bb7", "Bb7", "Bbm7", "Eb7",
                      "Abmaj7", "F7", "Bb7", "Bb7", "Gm7b5", "C7b9", "Fm", "C7b9",
                      "Fm", "C7b9", "Fm", "Bdim7", "Cm7|F7", "Bbm7|Eb7", "Abmaj7", "Bbm7|Eb7",
                  ],
              },
              advanced={
                  "A1": ["Abmaj9", "F7b9", "Bb13", "Bb7#9", "Bbm9", "Eb13", "Abmaj9", "Ebm9|Ab7#9"],
                  "B": ["Dbmaj9", "Gb9", "Abmaj9", "F7b9", "Bb13", "Bb7#9", "Bbm9", "Eb13"],
                  "A2": ["Abmaj9", "F7b9", "Bb13", "Bb7#9", "Gm7b5", "C7b9", "Fm9", "C7#9"],
                  "C": ["Fm9", "C7b9", "Fm9", "Bdim7", "Cm7|F7b9", "Bbm7|Eb13", "Abmaj9", "Bbm7|Eb7#9"],
                  "Solo": [
                      "Abmaj9", "F7b9", "Bb13", "Bb7#9", "Bbm9", "Eb13", "Abmaj9", "Ebm9|Ab7#9",
                      "Dbmaj9", "Gb9", "Abmaj9", "F7b9", "Bb13", "Bb7#9", "Bbm9", "Eb13",
                      "Abmaj9", "F7b9", "Bb13", "Bb7#9", "Gm7b5", "C7b9", "Fm9", "C7#9",
                      "Fm9", "C7b9", "Fm9", "Bdim7", "Cm7|F7b9", "Bbm7|Eb13", "Abmaj9", "Bbm7|Eb7#9",
                  ],
              },
          ),
          lyric_cues={
              "A1": ["Instrumental - one bar of Ab, then it moves; F7 to two bars of Bb7 is the shape"],
              "B": ["Up to the IV area (Db) and straight back through the same ii-V"],
              "A2": ["A returns, then turns toward F minor through the half-diminished ii"],
              "C": ["Four bars around F minor, the diminished passing chord, then the cycle home"],
              "Solo": ["A full 32 bars at 226 - start at half tempo and stay there until it is clean"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** written in **A flat**, **32 bars**, **4/4**, a "
                  "contrafact over the changes of **(Back Home Again in) "
                  "Indiana** in **A B A C** form. The bar-by-bar harmony follows "
                  "a published grid: **1 Abmaj7, 2 F7, 3-4 Bb7, 5 Bbm7, 6 Eb7, "
                  "7 Abmaj7, 8 Ebm7-Ab7, 9 Dbmaj7, 10 Gb7**, then the A material "
                  "again, and a final section around **F minor** with a "
                  "diminished passing chord and a ii-V-I cycle home. Tempo "
                  "**226 BPM** is the figure given for the 1947 Savoy recording. "
                  "Authorship is contested: credited to **Charlie Parker**, with "
                  "**Miles Davis** also claimed as composer. **Ours:** the "
                  "section split into four clean eight-bar blocks, the 32-bar "
                  "solo chorus and the tier colours. **Where the sources "
                  "disagree, and this chart's choices:** bar 8 is given as "
                  "**Ab7** in one reading and **D7** (its tritone substitute) in "
                  "another - we take Ab7 and the D7 is a legitimate substitution "
                  "to try; bar 28 is given as **Bdim7** or **Ab diminished** - we "
                  "take Bdim7; and one source's own section labels contradict "
                  "themselves (A8-B8-A8-C8 in prose, A16-B16 in its chart "
                  "headers), so the four-block split here is a reading, not a "
                  "quotation. **Corrected 2026-12-08:** an earlier version of "
                  "this chart held Abmaj7 for four of the first eight bars, "
                  "which was far too static for a bebop head. The melody - which "
                  "is the whole difficulty of this tune - is not reproduced."
              ),
              default_bpm=226,
              default_groove="Jazz swing",
              time_signature="4/4",
              form="32-bar ABAC contrafact on Indiana, four 8-bar blocks",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Jazz", "Bebop", "Contrafact", "Up Tempo", "Advanced Harmony",
                               "Saxophone Friendly"],
              groove_based=True,
          ),
        ),'''

SWAY = '''        _s("Sway", "Dean Martin", "Latin", "Dm", {
            "Intro": ["Dm6", "A", "A7", "Dm6"],
            "Verse": ["Dm6", "A", "A7", "Dm6", "Dm6", "A", "A7", "Dm6"],
            "Chorus": ["C", "C", "F", "F", "A7", "Bb", "A7", "A7"],
            "Solo": [
                "Dm6", "A", "A7", "Dm6", "Dm6", "A", "A7", "Dm6",
                "C", "C", "F", "F", "A7", "Bb", "A7", "A7",
            ],
            "Outro": ["A", "A7", "Dm6", "Dm6"],
        }, composer="Pablo Beltran Ruiz & Luis Demetrio (English lyric by Norman Gimbel)",
          section_order=["Intro", "Verse", "Chorus", "Solo", "Outro"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["Dm", "A", "A", "Dm"],
                  "Verse": ["Dm", "A", "A", "Dm", "Dm", "A", "A", "Dm"],
                  "Chorus": ["C", "C", "F", "F", "A", "Bb", "A", "A"],
                  "Solo": [
                      "Dm", "A", "A", "Dm", "Dm", "A", "A", "Dm",
                      "C", "C", "F", "F", "A", "Bb", "A", "A",
                  ],
                  "Outro": ["A", "A", "Dm", "Dm"],
              },
              intermediate={
                  "Intro": ["Dm6", "A", "A7", "Dm6"],
                  "Verse": ["Dm6", "A", "A7", "Dm6", "Dm6", "A", "A7", "Dm6"],
                  "Chorus": ["C", "C", "F", "F", "A7", "Bb", "A7", "A7"],
                  "Solo": [
                      "Dm6", "A", "A7", "Dm6", "Dm6", "A", "A7", "Dm6",
                      "C", "C", "F", "F", "A7", "Bb", "A7", "A7",
                  ],
                  "Outro": ["A", "A7", "Dm6", "Dm6"],
              },
              advanced={
                  "Intro": ["Dm9", "A7", "A7b9", "Dm6"],
                  "Verse": ["Dm9", "A7", "A7b9", "Dm6", "Dm6", "A7", "A7b13", "Dm9"],
                  "Chorus": ["Cmaj9", "C6", "Fmaj9", "F6", "A7b9", "Bbmaj9", "A7b13", "A7#9"],
                  "Solo": [
                      "Dm9", "A7", "A7b9", "Dm6", "Dm6", "A7", "A7b13", "Dm9",
                      "Cmaj9", "C6", "Fmaj9", "F6", "A7b9", "Bbmaj9", "A7b13", "A7#9",
                  ],
              },
          ),
          lyric_cues={
              "Intro": ["Dance tempo, on the beat - four bars of the tonic-dominant rock"],
              "Verse": ["The whole verse is D minor to A7 and back; the interest is rhythmic"],
              "Chorus": ["Leaves the tonic completely - bVII, bIII, then V and bVI before coming home"],
              "Solo": ["16 bars: eight on the verse rock, eight on the chorus, which is where the harmony is"],
              "Outro": ["Dominant and home"],
          },
          extensions=_ext(
              additional_genres=["Pop", "Jazz"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the Spanish original is **Quien sera** by **Pablo "
                  "Beltran Ruiz and Luis Demetrio** (English lyric by Norman "
                  "Gimbel); the 1954 recording is listed in **D minor** at about "
                  "**120 BPM**. A chord source gives a verse that loops **Dm - A "
                  "- A7 - Dm** and a chorus that leaves the tonic entirely: "
                  "**C - F - A - Bb - A**, that is **bVII - bIII - V - bVI - V**, "
                  "which is the relative-major movement this chart now uses. The "
                  "outro is **A - A7 - Dm**. **Ours:** the bar durations inside "
                  "each section, the eight-bar chorus built on those five "
                  "chords, the 16-bar solo and the tier colours; the Dm6 is a "
                  "deliberate idiomatic colour rather than a sourced voicing. "
                  "**A source disagreement worth knowing:** a second reference "
                  "places the whole tune in **G minor** with a different chord "
                  "set (Gm, Am7b5, D7, Eb7, F7, Bb) and an A-B-A shape. The two "
                  "readings are not transpositions of each other, and this chart "
                  "follows the D minor one. **Corrected 2026-12-08:** an earlier "
                  "version invented an Em7b5 ii-V and assumed a 32-bar AABA; "
                  "both are gone. **Groove limitation, temporary:** the recording "
                  "is a **cha-cha** and the engine has neither cha-cha nor "
                  "mambo - writing either label resolves to **Pop groove** - so "
                  "this is set to **Bossa nova**, the nearest Latin grammar that "
                  "exists, and it needs an **explicit re-point** when a cha-cha "
                  "groove ships. Not the label 'Samba': that is a real groove "
                  "behind the MUSIC_LATIN_GROOVES switch and would become a "
                  "Brazilian samba, which is further from a cha-cha than bossa "
                  "nova is. No melody or lyric is reproduced."
              ),
              default_bpm=120,
              default_groove="Bossa nova",
              time_signature="4/4",
              form="Intro 4 / verse 8 / chorus 8 / 16-bar solo / outro 4 (bar durations arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Latin", "Cha-Cha", "Pop", "Jazz", "Minor Key",
                               "Saxophone Friendly", "Flute Friendly"],
              groove_based=True,
              groove_is_temporary_substitute=True,
          ),
        ),'''

ONE_LOVE = '''        _s("One Love / People Get Ready", "Bob Marley & The Wailers", "Reggae", "Bb", {
            "Intro": ["Bb", "F", "Ebmaj7", "Bb", "F", "Bb"],
            "Chorus": ["Bb", "F", "Ebmaj7", "Bb", "F", "Bb", "F", "Ebmaj7"],
            "Verse": ["Bb", "Gm7", "Ebmaj7", "Bb", "Gm7", "Ebmaj7", "Bb", "Gm7"],
            "Solo": [
                "Bb", "F", "Ebmaj7", "Bb", "F", "Bb", "F", "Ebmaj7",
                "Bb", "Gm7", "Ebmaj7", "Bb", "Gm7", "Ebmaj7", "Bb", "Gm7",
            ],
            "Outro": ["Bb", "Ebmaj7", "F", "Bb"],
        }, composer="Bob Marley; incorporates People Get Ready by Curtis Mayfield",
          section_order=["Intro", "Chorus", "Verse", "Solo", "Outro"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["Bb", "F", "Eb", "Bb", "F", "Bb"],
                  "Chorus": ["Bb", "F", "Eb", "Bb", "F", "Bb", "F", "Eb"],
                  "Verse": ["Bb", "Gm", "Eb", "Bb", "Gm", "Eb", "Bb", "Gm"],
                  "Solo": [
                      "Bb", "F", "Eb", "Bb", "F", "Bb", "F", "Eb",
                      "Bb", "Gm", "Eb", "Bb", "Gm", "Eb", "Bb", "Gm",
                  ],
                  "Outro": ["Bb", "Eb", "F", "Bb"],
              },
              intermediate={
                  "Intro": ["Bb", "F", "Ebmaj7", "Bb", "F", "Bb"],
                  "Chorus": ["Bb", "F", "Ebmaj7", "Bb", "F", "Bb", "F", "Ebmaj7"],
                  "Verse": ["Bb", "Gm7", "Ebmaj7", "Bb", "Gm7", "Ebmaj7", "Bb", "Gm7"],
                  "Solo": [
                      "Bb", "F", "Ebmaj7", "Bb", "F", "Bb", "F", "Ebmaj7",
                      "Bb", "Gm7", "Ebmaj7", "Bb", "Gm7", "Ebmaj7", "Bb", "Gm7",
                  ],
                  "Outro": ["Bb", "Ebmaj7", "F", "Bb"],
              },
              advanced={
                  "Intro": ["Bb6", "F13", "Ebmaj9", "Bb6", "F13", "Bb6"],
                  "Chorus": ["Bb6", "F13", "Ebmaj9", "Bb6", "F13", "Bb6", "F13", "Ebmaj9"],
                  "Verse": ["Bb6", "Gm9", "Ebmaj9", "Bb6", "Gm11", "Ebmaj9", "Bb6", "Gm9"],
                  "Solo": [
                      "Bb6", "F13", "Ebmaj9", "Bb6", "F13", "Bb6", "F13", "Ebmaj9",
                      "Bb6", "Gm9", "Ebmaj9", "Bb6", "Gm11", "Ebmaj9", "Bb6", "Gm9",
                  ],
              },
          ),
          lyric_cues={
              "Intro": ["Six bars to set the skank before the first vocal"],
              "Chorus": ["Title hook; the song is a medley, so this returns often"],
              "Verse": ["Drops to the vi - a plain G minor, which is what makes the verse darker"],
              "Solo": ["16 bars: eight on the chorus, eight on the verse"],
              "Outro": ["Four bars home"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the publisher gives the **original published key "
                  "as B flat major**, **4/4**, a **relaxed reggae** feel at a "
                  "notated **quarter note = 75**; a chord source puts the "
                  "recording at **77 BPM**, and this chart takes **76** between "
                  "them. The same chord source gives the sections as an intro and "
                  "chorus on **Bb - F - Eb** and a verse on **Bb - Gm - Eb**, "
                  "with seven chords in the song overall. The **G minor in the "
                  "verse is therefore confirmed**, and it is a plain **triad**, "
                  "not a Gm7 - as are the Eb and F. It is a **medley**: the song "
                  "incorporates **People Get Ready by Curtis Mayfield**, who is "
                  "credited alongside Marley. **Ours:** the bar durations, the "
                  "six-bar intro, the 16-bar solo and the tier colours. "
                  "**Corrected 2026-12-08:** the Beginner tier now carries the "
                  "sourced triads exactly as published, and the sevenths and "
                  "ninths that used to sit in the base chart have moved up a "
                  "tier. **Groove limitation, temporary:** the engine has **no "
                  "reggae grammar** - no offbeat skank, no one-drop pattern, no "
                  "melodic reggae bass - so the label 'Reggae' resolves to **Pop "
                  "groove**. That is a development stand-in, not authentic "
                  "reggae, and it corrects itself when a reggae groove ships. No "
                  "melody or lyric from either song in the medley is reproduced."
              ),
              default_bpm=76,
              default_groove="Reggae",
              time_signature="4/4",
              form="Medley; intro 6 / chorus 8 / verse 8 / 16-bar solo (bar durations arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Reggae", "Medley", "Beginner Friendly", "Saxophone Friendly",
                               "Flute Friendly", "Bob Marley", "Curtis Mayfield"],
              groove_based=True,
              groove_is_temporary_substitute=True,
          ),
        ),'''

RUDE = '''        _s("Rude", "MAGIC!", "Reggae", "Db", {
            "Intro": ["Gbmaj7", "Ab", "Dbmaj7", "Bbm7"],
            "Verse": ["Gbmaj7", "Ab", "Dbmaj7", "Bbm7", "Gbmaj7", "Ab", "Dbmaj7", "Bbm7"],
            "Pre-Chorus": ["Gbmaj7", "Ab", "Dbmaj7", "Bbm7", "Gbmaj7", "Ab", "Dbmaj7", "Bbm7"],
            "Chorus": ["Gbmaj7", "Ab", "Dbmaj7", "Bbm7", "Gbmaj7", "Ab", "Dbmaj7", "Bbm7"],
            "Solo": [
                "Gbmaj7", "Ab", "Dbmaj7", "Bbm7", "Gbmaj7", "Ab", "Dbmaj7", "Bbm7",
                "Gbmaj7", "Ab", "Dbmaj7", "Bbm7", "Gbmaj7", "Ab", "Dbmaj7", "Bbm7",
            ],
            "Outro": ["Gbmaj7", "Ab", "Dbmaj7", "Bbm7"],
        }, composer="MAGIC! (Nasri Atweh, Mark Pellizzer, Alex Tanas, Ben Spivak)",
          section_order=["Intro", "Verse", "Pre-Chorus", "Chorus", "Solo", "Outro"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["Gb", "Ab", "Db", "Bbm"],
                  "Verse": ["Gb", "Ab", "Db", "Bbm", "Gb", "Ab", "Db", "Bbm"],
                  "Pre-Chorus": ["Gb", "Ab", "Db", "Bbm", "Gb", "Ab", "Db", "Bbm"],
                  "Chorus": ["Gb", "Ab", "Db", "Bbm", "Gb", "Ab", "Db", "Bbm"],
                  "Solo": [
                      "Gb", "Ab", "Db", "Bbm", "Gb", "Ab", "Db", "Bbm",
                      "Gb", "Ab", "Db", "Bbm", "Gb", "Ab", "Db", "Bbm",
                  ],
                  "Outro": ["Gb", "Ab", "Db", "Bbm"],
              },
              intermediate={
                  "Intro": ["Gbmaj7", "Ab", "Dbmaj7", "Bbm7"],
                  "Verse": ["Gbmaj7", "Ab", "Dbmaj7", "Bbm7", "Gbmaj7", "Ab", "Dbmaj7", "Bbm7"],
                  "Pre-Chorus": ["Gbmaj7", "Ab", "Dbmaj7", "Bbm7", "Gbmaj7", "Ab", "Dbmaj7", "Bbm7"],
                  "Chorus": ["Gbmaj7", "Ab", "Dbmaj7", "Bbm7", "Gbmaj7", "Ab", "Dbmaj7", "Bbm7"],
                  "Solo": [
                      "Gbmaj7", "Ab", "Dbmaj7", "Bbm7", "Gbmaj7", "Ab", "Dbmaj7", "Bbm7",
                      "Gbmaj7", "Ab", "Dbmaj7", "Bbm7", "Gbmaj7", "Ab", "Dbmaj7", "Bbm7",
                  ],
                  "Outro": ["Gbmaj7", "Ab", "Dbmaj7", "Bbm7"],
              },
              advanced={
                  "Intro": ["Gbmaj9", "Ab13", "Dbmaj9", "Bbm9"],
                  "Verse": ["Gbmaj9", "Ab13", "Dbmaj9", "Bbm9", "Gbmaj9", "Ab13", "Db6", "Bbm11"],
                  "Pre-Chorus": ["Gbmaj9", "Ab13", "Dbmaj9", "Bbm9", "Gbmaj9", "Ab13", "Db6", "Bbm11"],
                  "Chorus": ["Gbmaj9", "Ab13", "Dbmaj9", "Bbm9", "Gbmaj9", "Ab13", "Db6", "Bbm11"],
                  "Solo": [
                      "Gbmaj9", "Ab13", "Dbmaj9", "Bbm9", "Gbmaj9", "Ab13", "Db6", "Bbm11",
                      "Gbmaj9", "Ab13", "Dbmaj9", "Bbm9", "Gbmaj9", "Ab13", "Db6", "Bbm11",
                  ],
                  "Outro": ["Gbmaj9", "Ab13", "Dbmaj9", "Bbm9"],
              },
          ),
          lyric_cues={
              "Intro": ["One chord per bar at a relaxed 72 - the loop starts on the IV, not the tonic"],
              "Verse": ["Same four chords. The harmony does not change anywhere in this song"],
              "Pre-Chorus": ["Still the same loop; on the record this section thins out instead"],
              "Chorus": ["Still the same loop; the hook sits over it"],
              "Solo": ["16 bars, four passes of the loop - a good place to work on sitting back"],
              "Outro": ["One last pass"],
          },
          extensions=_ext(
              additional_genres=["Pop"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the tonal centre is **D flat major**, agreed by "
                  "multiple references, and the song runs on one four-chord loop "
                  "in the **same order in every section**: **Gb - Ab - Db - Bbm**, "
                  "that is **IV - V - I - vi**, described as a rotation of the "
                  "so-called 50s progression and starting on the IV rather than "
                  "the tonic. Metre **4/4**. A theory text uses this song as its "
                  "example of sections differentiated by texture and articulation "
                  "while the harmony stays almost unchanged, which is why nothing "
                  "here varies between verse, pre-chorus and chorus. **Tempo:** "
                  "the recording's pulse is about **144 BPM** and **72** is the "
                  "half-time count; this chart holds **one chord per bar at 72**, "
                  "which is what produces the relaxed feel the record has - at "
                  "144 the loop would turn over twice as fast as it sounds. "
                  "**Corrected 2026-12-08:** an earlier version of this chart was "
                  "in **B flat minor** at 144 with invented section-by-section "
                  "reorderings. B flat minor is D flat major's **relative "
                  "minor**, which is why published sources split between them and "
                  "why others appear in C and D; the Db reading is the one the "
                  "references support and the relative-minor ambiguity is "
                  "recorded here rather than resolved silently. **Ours:** the "
                  "section lengths, the 16-bar solo and the tier colours. "
                  "**Groove limitation, temporary:** the engine has **no reggae "
                  "grammar**, so 'Reggae' resolves to **Pop groove** - a "
                  "development stand-in, not authentic reggae, which corrects "
                  "itself when a reggae groove ships. No melody or lyric is "
                  "reproduced."
              ),
              default_bpm=72,
              default_groove="Reggae",
              time_signature="4/4",
              form="One IV-V-I-vi loop throughout; 16-bar solo (section lengths arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Reggae", "Pop", "Four Chords", "Beginner Friendly",
                               "Saxophone Friendly", "Clarinet Friendly"],
              groove_based=True,
              groove_is_temporary_substitute=True,
          ),
        ),'''

REPLACEMENTS = [
    ("Donna Lee", DONNA_LEE),
    ("Sway", SWAY),
    ("One Love / People Get Ready", ONE_LOVE),
    ("Rude", RUDE),
]

# Resolve every record's bounds BEFORE editing, so nothing is written on a miss.
plan = []
for title, _new in REPLACEMENTS:
    start, end = bounds(title)
    plan.append((title, start, end))
    print(f"  {title:30} lines {start + 1}-{end + 1}")

# Apply from the bottom up so earlier indices stay valid.
for (title, start, end), (_t, new) in sorted(
        zip(plan, REPLACEMENTS), key=lambda p: -p[0][1]):
    lines[start:end + 1] = new.split("\n")

body = "\n".join(lines)
TARGET.write_text(body.replace("\n", EOL) if EOL == "\r\n" else body, encoding="utf-8")
print("patched", TARGET)
