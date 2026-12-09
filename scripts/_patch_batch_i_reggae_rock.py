# -*- coding: utf-8 -*-
"""Batch I: three reggae songs and one rock song. The last batch of the 35.

Groove reality: ``normalize_groove_label("Reggae")`` resolves to **Pop
groove** today, because there is no reggae grammar in the engine. The owner
authorised shipping these three on a temporary pop groove provided it is
clearly documented as temporary, and said explicitly that ordinary pop backing
must not be permanently presented as authentic reggae.

So the three store the label **"Reggae"** rather than the literal "Pop
groove". It renders identically today - measured, not assumed - but it carries
the intent in the data, so the songs correct themselves the moment a reggae
groove exists instead of needing a catalog edit nobody remembers to make. Each
record flags the substitution in data and explains it in words.

Writes nothing until every anchor has matched.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "song_catalog" / "curated_songs.py"

src = TARGET.read_text(encoding="utf-8")
EOL = "\r\n" if "\r\n" in src else "\n"
body = src.replace("\r\n", "\n")

HELPER = '''def _reggae_rock_expansion_songs() -> list[dict[str, Any]]:
    """Batch I: No Woman No Cry, One Love, Rude, and Oh Pretty Woman.

    The three reggae songs create the catalog's **Reggae** genre. All three
    sit on a documented temporary groove: the engine has no offbeat skank, no
    one-drop drum pattern and no melodic reggae bass, so "Reggae" currently
    plays as Pop groove. That is a development stand-in, said plainly in every
    record, and the Backing owner has the gap.

    Oh, Pretty Woman is the batch's one rock song and the only one of the four
    whose groove is a genuine match.
    """
    return [
        _s("No Woman, No Cry", "Bob Marley & The Wailers", "Reggae", "C", {
            "Intro": ["C", "G", "Am", "F"],
            "Chorus": ["C", "G", "F", "C", "C", "G", "F", "C"],
            "Verse": ["C", "G/B", "Am7", "Fmaj7", "C", "G", "Fmaj7", "C"],
            "Solo": [
                "C", "G", "F", "C", "C", "G", "F", "C",
                "C", "G/B", "Am7", "Fmaj7", "C", "G", "Fmaj7", "C",
            ],
            "Outro": ["C", "G", "F", "C"],
        }, composer="Vincent Ford (credited) / Bob Marley",
          section_order=["Intro", "Chorus", "Verse", "Solo", "Outro"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["C", "G", "Am", "F"],
                  "Chorus": ["C", "G", "F", "C", "C", "G", "F", "C"],
                  "Verse": ["C", "G", "Am", "F", "C", "G", "F", "C"],
                  "Solo": [
                      "C", "G", "F", "C", "C", "G", "F", "C",
                      "C", "G", "Am", "F", "C", "G", "F", "C",
                  ],
                  "Outro": ["C", "G", "F", "C"],
              },
              intermediate={
                  "Intro": ["C", "G", "Am", "F"],
                  "Chorus": ["C", "G", "F", "C", "C", "G", "F", "C"],
                  "Verse": ["C", "G/B", "Am7", "Fmaj7", "C", "G", "Fmaj7", "C"],
                  "Solo": [
                      "C", "G", "F", "C", "C", "G", "F", "C",
                      "C", "G/B", "Am7", "Fmaj7", "C", "G", "Fmaj7", "C",
                  ],
                  "Outro": ["C", "G", "F", "C"],
              },
              advanced={
                  "Intro": ["Cadd9", "G6", "Am9", "Fmaj9"],
                  "Chorus": ["Cadd9", "G6", "Fmaj9", "C6", "Cadd9", "G6", "Fmaj9", "C6"],
                  "Verse": ["Cadd9", "G/B", "Am9", "Fmaj9", "Cadd9", "G6", "Fmaj9", "C6"],
                  "Solo": [
                      "Cadd9", "G6", "Fmaj9", "C6", "Cadd9", "G6", "Fmaj9", "C6",
                      "Cadd9", "G/B", "Am9", "Fmaj9", "Cadd9", "G6", "Fmaj9", "C6",
                  ],
                  "Outro": ["Cadd9", "G6", "Fmaj9", "C6"],
              },
          ),
          lyric_cues={
              "Intro": ["Organ and guitar set the four-bar loop - the offbeat is the whole feel"],
              "Chorus": ["Title phrase; the song opens on the chorus, not a verse"],
              "Verse": ["Narrative verse over the same loop; the G/B keeps the bass walking down"],
              "Solo": ["16 bars at 78 BPM - the slowest groove in this batch, so play behind the beat"],
              "Outro": ["Four-bar tag and fade"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced and high confidence:** **C major**, **4/4**, about "
                  "**78 BPM**, running on a four-chord loop of **C - G - A minor "
                  "- F**; tab sites, learning apps and automated analyses all "
                  "agree, and the roughly 155 BPM figures some tools report are "
                  "the same pulse counted double. **Ours:** the bar-by-bar "
                  "placement, the intro/chorus/verse/solo/outro layout, the "
                  "16-bar solo and the tier colours - the record is played in "
                  "triads, so the sevenths and ninths above are an addition, not "
                  "a correction. **Groove limitation, temporary:** the engine has "
                  "**no reggae grammar** - no offbeat skank, no one-drop pattern, "
                  "no melodic reggae bass - and the label 'Reggae' currently "
                  "resolves to **Pop groove**. That is a development stand-in, "
                  "not authentic reggae accompaniment, and it will correct itself "
                  "when a reggae groove ships. Authorship note: the song is "
                  "**credited to Vincent Ford**, Marley's friend, which is "
                  "widely discussed; both names are on the record here. No melody "
                  "or lyric is reproduced."
              ),
              default_bpm=78,
              default_groove="Reggae",
              time_signature="4/4",
              form="Four-chord loop; chorus-first layout; 16-bar solo (layout arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Reggae", "Beginner Friendly", "Four Chords",
                               "Saxophone Friendly", "Flute Friendly", "Bob Marley"],
              groove_based=True,
              groove_is_temporary_substitute=True,
          ),
        ),
        _s("One Love / People Get Ready", "Bob Marley & The Wailers", "Reggae", "Bb", {
            "Intro": ["Bb", "F", "Eb", "Bb"],
            "Chorus": ["Bb", "F", "Eb", "Bb", "Bb", "F", "Eb", "F"],
            "Verse": ["Bb", "Gm7", "Ebmaj7", "F", "Bb", "Gm7", "Ebmaj7", "F"],
            "Solo": [
                "Bb", "F", "Eb", "Bb", "Bb", "F", "Eb", "F",
                "Bb", "Gm7", "Ebmaj7", "F", "Bb", "Gm7", "Ebmaj7", "F",
            ],
            "Outro": ["Bb", "Eb", "F", "Bb"],
        }, composer="Bob Marley; incorporates People Get Ready by Curtis Mayfield",
          section_order=["Intro", "Chorus", "Verse", "Solo", "Outro"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["Bb", "F", "Eb", "Bb"],
                  "Chorus": ["Bb", "F", "Eb", "Bb", "Bb", "F", "Eb", "F"],
                  "Verse": ["Bb", "Gm", "Eb", "F", "Bb", "Gm", "Eb", "F"],
                  "Solo": [
                      "Bb", "F", "Eb", "Bb", "Bb", "F", "Eb", "F",
                      "Bb", "Gm", "Eb", "F", "Bb", "Gm", "Eb", "F",
                  ],
                  "Outro": ["Bb", "Eb", "F", "Bb"],
              },
              intermediate={
                  "Intro": ["Bb", "F", "Eb", "Bb"],
                  "Chorus": ["Bb", "F", "Eb", "Bb", "Bb", "F", "Eb", "F"],
                  "Verse": ["Bb", "Gm7", "Ebmaj7", "F", "Bb", "Gm7", "Ebmaj7", "F"],
                  "Solo": [
                      "Bb", "F", "Eb", "Bb", "Bb", "F", "Eb", "F",
                      "Bb", "Gm7", "Ebmaj7", "F", "Bb", "Gm7", "Ebmaj7", "F",
                  ],
                  "Outro": ["Bb", "Eb", "F", "Bb"],
              },
              advanced={
                  "Intro": ["Bb6", "F13", "Ebmaj9", "Bb6"],
                  "Chorus": ["Bb6", "F13", "Ebmaj9", "Bb6", "Bb6", "F13", "Ebmaj9", "F13"],
                  "Verse": ["Bb6", "Gm9", "Ebmaj9", "F13", "Bb6", "Gm9", "Ebmaj9", "F13"],
                  "Solo": [
                      "Bb6", "F13", "Ebmaj9", "Bb6", "Bb6", "F13", "Ebmaj9", "F13",
                      "Bb6", "Gm9", "Ebmaj9", "F13", "Bb6", "Gm9", "Ebmaj9", "F13",
                  ],
                  "Outro": ["Bb6", "Ebmaj9", "F13", "Bb6"],
              },
          ),
          lyric_cues={
              "Intro": ["Four bars to set the skank before the first vocal"],
              "Chorus": ["Title hook; the song is a medley, so this returns often"],
              "Verse": ["Verse drops to the vi before the dominant"],
              "Solo": ["16 bars at 76 BPM - the slowest thing in the batch"],
              "Outro": ["Four-bar tag"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the 1977 recording runs at about **76 BPM** in "
                  "**4/4** (analysers reporting roughly 153 are counting the same "
                  "pulse double), and it is a **medley** - the song incorporates "
                  "**People Get Ready by Curtis Mayfield**, who is credited "
                  "alongside Marley. **The key is disputed:** a backing-track "
                  "publisher and an automated analysis both give **B flat**, "
                  "which this chart uses, while one chord sheet gives **A**. "
                  "**Ours, and the harmonic sourcing is weak:** the fan "
                  "transcriptions available disagree with each other, so **every "
                  "bar of harmony below is our own arrangement** on the B flat "
                  "tonic. **Groove limitation, temporary:** the engine has **no "
                  "reggae grammar**, so the label 'Reggae' resolves to **Pop "
                  "groove** - a development stand-in, not authentic reggae, and "
                  "it corrects itself when a reggae groove ships. No melody or "
                  "lyric from either song in the medley is reproduced."
              ),
              default_bpm=76,
              default_groove="Reggae",
              time_signature="4/4",
              form="Medley; chorus-first loop; 16-bar solo (harmony arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Reggae", "Medley", "Saxophone Friendly", "Flute Friendly",
                               "Bob Marley", "Curtis Mayfield"],
              groove_based=True,
              groove_is_temporary_substitute=True,
          ),
        ),
        _s("Rude", "MAGIC!", "Reggae", "Bbm", {
            "Intro": ["Bbm", "Gb", "Db", "Ab"],
            "Verse": ["Bbm7", "Gbmaj7", "Db", "Ab", "Bbm7", "Gbmaj7", "Db", "Ab"],
            "Pre-Chorus": ["Gbmaj7", "Ab", "Bbm7", "Bbm7", "Gbmaj7", "Ab", "Db", "Ab"],
            "Chorus": ["Db", "Ab", "Bbm7", "Gbmaj7", "Db", "Ab", "Gbmaj7", "Ab"],
            "Solo": [
                "Bbm7", "Gbmaj7", "Db", "Ab", "Bbm7", "Gbmaj7", "Db", "Ab",
                "Db", "Ab", "Bbm7", "Gbmaj7", "Db", "Ab", "Gbmaj7", "Ab",
            ],
            "Outro": ["Bbm7", "Gbmaj7", "Db", "Ab"],
        }, composer="MAGIC! (Nasri Atweh, Mark Pellizzer, Alex Tanas, Ben Spivak)",
          section_order=["Intro", "Verse", "Pre-Chorus", "Chorus", "Solo", "Outro"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["Bbm", "Gb", "Db", "Ab"],
                  "Verse": ["Bbm", "Gb", "Db", "Ab", "Bbm", "Gb", "Db", "Ab"],
                  "Pre-Chorus": ["Gb", "Ab", "Bbm", "Bbm", "Gb", "Ab", "Db", "Ab"],
                  "Chorus": ["Db", "Ab", "Bbm", "Gb", "Db", "Ab", "Gb", "Ab"],
                  "Solo": [
                      "Bbm", "Gb", "Db", "Ab", "Bbm", "Gb", "Db", "Ab",
                      "Db", "Ab", "Bbm", "Gb", "Db", "Ab", "Gb", "Ab",
                  ],
                  "Outro": ["Bbm", "Gb", "Db", "Ab"],
              },
              intermediate={
                  "Intro": ["Bbm", "Gb", "Db", "Ab"],
                  "Verse": ["Bbm7", "Gbmaj7", "Db", "Ab", "Bbm7", "Gbmaj7", "Db", "Ab"],
                  "Pre-Chorus": ["Gbmaj7", "Ab", "Bbm7", "Bbm7", "Gbmaj7", "Ab", "Db", "Ab"],
                  "Chorus": ["Db", "Ab", "Bbm7", "Gbmaj7", "Db", "Ab", "Gbmaj7", "Ab"],
                  "Solo": [
                      "Bbm7", "Gbmaj7", "Db", "Ab", "Bbm7", "Gbmaj7", "Db", "Ab",
                      "Db", "Ab", "Bbm7", "Gbmaj7", "Db", "Ab", "Gbmaj7", "Ab",
                  ],
                  "Outro": ["Bbm7", "Gbmaj7", "Db", "Ab"],
              },
              advanced={
                  "Intro": ["Bbm9", "Gbmaj9", "Dbmaj9", "Ab13"],
                  "Verse": ["Bbm9", "Gbmaj9", "Dbmaj9", "Ab13", "Bbm11", "Gbmaj9", "Dbmaj9", "Ab13"],
                  "Pre-Chorus": ["Gbmaj9", "Ab13", "Bbm9", "Bbm11", "Gbmaj9", "Ab13", "Dbmaj9", "Ab13"],
                  "Chorus": ["Dbmaj9", "Ab13", "Bbm9", "Gbmaj9", "Dbmaj9", "Ab13", "Gbmaj9", "Ab13"],
                  "Solo": [
                      "Bbm9", "Gbmaj9", "Dbmaj9", "Ab13", "Bbm11", "Gbmaj9", "Dbmaj9", "Ab13",
                      "Dbmaj9", "Ab13", "Bbm9", "Gbmaj9", "Dbmaj9", "Ab13", "Gbmaj9", "Ab13",
                  ],
                  "Outro": ["Bbm9", "Gbmaj9", "Dbmaj9", "Ab13"],
              },
          ),
          lyric_cues={
              "Intro": ["Four bars of the loop at a brisk 144 - the quickest reggae feel here"],
              "Verse": ["Conversational verse over i - VI - III - VII"],
              "Pre-Chorus": ["Starts on the VI and climbs to the dominant"],
              "Chorus": ["Opens on the relative major, which is the lift the hook needs"],
              "Solo": ["16 bars; five flats, so this is the reading workout of the batch"],
              "Outro": ["Loop tag"],
          },
          extensions=_ext(
              additional_genres=["Pop"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** **4/4**, described by its publisher as a **reggae "
                  "pop** feel, at about **144 BPM** (the 72 figure some editions "
                  "print is the same pulse in half time). **The key is disputed:** "
                  "the publisher's original-key edition gives **B flat minor**, "
                  "which this chart uses, while a second analysis gives **B "
                  "minor** - a semitone apart, the classic transposition "
                  "disagreement - and other published editions appear in C and D. "
                  "The alternatives are named rather than hidden. **Ours, and the "
                  "harmonic sourcing is weak:** no verified progression for the "
                  "recording was available, so **every bar below is our own "
                  "arrangement** - a i - VI - III - VII minor loop with a chorus "
                  "that opens on the relative major. **Groove limitation, "
                  "temporary:** the engine has **no reggae grammar**, so 'Reggae' "
                  "resolves to **Pop groove** - a development stand-in, not "
                  "authentic reggae, which corrects itself when a reggae groove "
                  "ships. No melody or lyric is reproduced."
              ),
              default_bpm=144,
              default_groove="Reggae",
              time_signature="4/4",
              form="Verse / pre-chorus / chorus loop; 16-bar solo (harmony arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Reggae", "Pop", "Minor Key", "Five Flats",
                               "Saxophone Friendly", "Clarinet Friendly"],
              groove_based=True,
              groove_is_temporary_substitute=True,
          ),
        ),
        _s("Oh, Pretty Woman", "Roy Orbison", "Rock", "A", {
            "Intro Riff": ["A", "A", "A", "A"],
            "Verse": ["A", "F#m", "A", "F#m", "Dmaj7", "E7", "A", "A"],
            "Bridge": ["Dm7", "G7", "Cmaj7", "Am7", "Dm7", "G7", "Cmaj7", "E7"],
            "Chorus": ["A", "F#m", "Dmaj7", "E7", "A", "F#m", "Dmaj7", "E7"],
            "Solo": [
                "A", "F#m", "A", "F#m", "Dmaj7", "E7", "A", "A",
                "A", "F#m", "Dmaj7", "E7", "A", "F#m", "Dmaj7", "E7",
            ],
            "Outro": ["A", "A", "A", "A"],
        }, composer="Roy Orbison & Bill Dees",
          section_order=["Intro Riff", "Verse", "Bridge", "Chorus", "Solo", "Outro"],
          chart_versions=_levels(
              beginner={
                  "Intro Riff": ["A", "A", "A", "A"],
                  "Verse": ["A", "F#m", "A", "F#m", "D", "E", "A", "A"],
                  "Bridge": ["Dm", "G", "C", "Am", "Dm", "G", "C", "E"],
                  "Chorus": ["A", "F#m", "D", "E", "A", "F#m", "D", "E"],
                  "Solo": [
                      "A", "F#m", "A", "F#m", "D", "E", "A", "A",
                      "A", "F#m", "D", "E", "A", "F#m", "D", "E",
                  ],
                  "Outro": ["A", "A", "A", "A"],
              },
              intermediate={
                  "Intro Riff": ["A", "A", "A", "A"],
                  "Verse": ["A", "F#m", "A", "F#m", "Dmaj7", "E7", "A", "A"],
                  "Bridge": ["Dm7", "G7", "Cmaj7", "Am7", "Dm7", "G7", "Cmaj7", "E7"],
                  "Chorus": ["A", "F#m", "Dmaj7", "E7", "A", "F#m", "Dmaj7", "E7"],
                  "Solo": [
                      "A", "F#m", "A", "F#m", "Dmaj7", "E7", "A", "A",
                      "A", "F#m", "Dmaj7", "E7", "A", "F#m", "Dmaj7", "E7",
                  ],
                  "Outro": ["A", "A", "A", "A"],
              },
              advanced={
                  "Intro Riff": ["A6", "A6", "A7", "A7"],
                  "Verse": ["A6", "F#m9", "A6", "F#m9", "Dmaj9", "E13", "A6", "A7"],
                  "Bridge": ["Dm9", "G13", "Cmaj9", "Am9", "Dm9", "G13", "Cmaj9", "E7#9"],
                  "Chorus": ["A6", "F#m9", "Dmaj9", "E13", "A6", "F#m9", "Dmaj9", "E13"],
                  "Solo": [
                      "A6", "F#m9", "A6", "F#m9", "Dmaj9", "E13", "A6", "A7",
                      "A6", "F#m9", "Dmaj9", "E13", "A6", "F#m9", "Dmaj9", "E13",
                  ],
                  "Outro": ["A6", "A6", "A7", "A7"],
              },
          ),
          lyric_cues={
              "Intro Riff": ["The guitar-and-drum figure everyone knows - four bars on the tonic"],
              "Verse": ["Verse rocks between I and vi, two bars each"],
              "Bridge": ["The one section that leaves A major - a flat-key detour through D minor"],
              "Chorus": ["Title hook over I-vi-IV-V"],
              "Solo": ["16 bars at 127 - the only groove in this batch the engine plays properly"],
              "Outro": ["Riff tag to finish"],
          },
          extensions=_ext(
              additional_genres=["Pop"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the published key is **A major** across several "
                  "editions, the metre is **4/4**, and the recording runs at about "
                  "**127 BPM** (printed editions mark 125 and 132, which are "
                  "arrangement markings rather than the record). Published "
                  "descriptions put the song on a **I-IV-V framework in A with "
                  "the vi**, i.e. A, D, E and F# minor, which is what the verse "
                  "and chorus use. **Ours:** the bar-by-bar placement, the "
                  "flat-key bridge through D minor, the layout, the 16-bar solo "
                  "and the tier colours; no verified transcription of the "
                  "original's full progression was available. The famous guitar "
                  "riff is **not** reproduced - the Intro Riff is four bars of "
                  "harmony to play over. **Groove:** Rock groove, and unlike the "
                  "three reggae songs in this batch that is a genuine match, not "
                  "a stand-in."
              ),
              default_bpm=127,
              default_groove="Rock groove",
              time_signature="4/4",
              form="Riff / verse / bridge / chorus; 16-bar solo (layout arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Rock", "Pop", "Riff Song", "Beginner Friendly",
                               "Saxophone Friendly", "Roy Orbison"],
              groove_based=True,
          ),
        ),
    ]


'''

A_ANCHOR = "def curated_song_records() -> list[dict[str, Any]]:"
A_OLD = """        *_latin_expansion_songs(),
        *_jewish_catalog_songs(),"""
A_NEW = """        *_latin_expansion_songs(),
        *_reggae_rock_expansion_songs(),
        *_jewish_catalog_songs(),"""

if body.count(A_ANCHOR) != 1:
    raise SystemExit(f"anchor: {body.count(A_ANCHOR)} matches")
if body.count(A_OLD) != 1:
    raise SystemExit(f"list anchor: {body.count(A_OLD)} matches")
if "_reggae_rock_expansion_songs" in body:
    raise SystemExit("already patched")

body = body.replace(A_ANCHOR, HELPER + A_ANCHOR)
body = body.replace(A_OLD, A_NEW)

TARGET.write_text(body.replace("\n", EOL) if EOL == "\r\n" else body, encoding="utf-8")
print("patched", TARGET)
