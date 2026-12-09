# -*- coding: utf-8 -*-
"""Insert Batch D (Funk, 4 songs) into song_catalog/curated_songs.py.

Writes only at the end, after every anchor has matched, so a failed run leaves
the file untouched. Written as a file rather than a heredoc because the
heredoc path silently collapses double backslashes.
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "song_catalog" / "curated_songs.py"

src = TARGET.read_text(encoding="utf-8")
EOL = "\r\n" if "\r\n" in src else "\n"
if EOL == "\r\n":
    src = src.replace("\r\n", "\n")

FUNK_FN = '''

def _funk_expansion_songs() -> list[dict[str, Any]]:
    """Batch D: four funk tunes that must not sound like one another.

    The owner's requirement was explicit - do not give four funk songs the same
    generic backing track. Only one funk grammar exists in the engine
    ("Funk groove"), so the differentiation has to come from the chart itself,
    and it does: four different keys, four tempos from 96 to 126, and four
    different harmonic rhythms - a two-bar vamp (Chameleon), four-bar modal
    blocks (Cantaloupe Island), a riff-and-bridge instrumental form
    (Pick Up the Pieces) and a full verse/pre-chorus/chorus song form
    (September).

    Confidence differs per song and the notes say so. The two Hancock vamps are
    among the best-documented progressions in the repertoire; the other two are
    independent arrangements built on a documented key and feel.
    """
    return [
        _s("Chameleon", "Herbie Hancock", "Funk", "Bbm", {
            "Head": ["Bbm7", "Bbm7", "Eb7", "Eb7", "Bbm7", "Bbm7", "Eb7", "Eb7"],
            "Vamp": ["Bbm7", "Bbm7", "Eb7", "Eb7", "Bbm7", "Bbm7", "Eb7", "Eb7"],
            "Breakdown": ["Bbm7", "Bbm7", "Bbm7", "Bbm7"],
            "Solo": [
                "Bbm7", "Bbm7", "Eb7", "Eb7", "Bbm7", "Bbm7", "Eb7", "Eb7",
                "Bbm7", "Bbm7", "Eb7", "Eb7", "Bbm7", "Bbm7", "Eb7", "Eb7",
            ],
        }, composer="Herbie Hancock, Paul Jackson, Harvey Mason & Bennie Maupin",
          section_order=["Head", "Vamp", "Breakdown", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Head": ["Bbm", "Bbm", "Eb", "Eb", "Bbm", "Bbm", "Eb", "Eb"],
                  "Vamp": ["Bbm", "Bbm", "Eb", "Eb", "Bbm", "Bbm", "Eb", "Eb"],
                  "Breakdown": ["Bbm", "Bbm", "Bbm", "Bbm"],
                  "Solo": [
                      "Bbm", "Bbm", "Eb", "Eb", "Bbm", "Bbm", "Eb", "Eb",
                      "Bbm", "Bbm", "Eb", "Eb", "Bbm", "Bbm", "Eb", "Eb",
                  ],
              },
              intermediate={
                  "Head": ["Bbm7", "Bbm7", "Eb7", "Eb7", "Bbm7", "Bbm7", "Eb7", "Eb7"],
                  "Vamp": ["Bbm7", "Bbm7", "Eb7", "Eb7", "Bbm7", "Bbm7", "Eb7", "Eb7"],
                  "Breakdown": ["Bbm7", "Bbm7", "Bbm7", "Bbm7"],
                  "Solo": [
                      "Bbm7", "Bbm7", "Eb7", "Eb7", "Bbm7", "Bbm7", "Eb7", "Eb7",
                      "Bbm7", "Bbm7", "Eb7", "Eb7", "Bbm7", "Bbm7", "Eb7", "Eb7",
                  ],
              },
              advanced={
                  "Head": ["Bbm9", "Bbm11", "Eb13", "Eb7#9", "Bbm9", "Bbm11", "Eb13", "Eb7#9"],
                  "Vamp": ["Bbm9", "Bbm11", "Eb13", "Eb7#9", "Bbm9", "Bbm11", "Eb13", "Eb7#9"],
                  "Breakdown": ["Bbm9", "Bbm11", "Bbm9", "Bbm11"],
                  "Solo": [
                      "Bbm9", "Bbm11", "Eb13", "Eb7#9", "Bbm9", "Bbm11", "Eb13", "Eb7#9",
                      "Bbm9", "Bbm11", "Eb13", "Eb9", "Bbm9", "Bbm11", "Eb13", "Eb7#9",
                  ],
              },
          ),
          lyric_cues={
              "Head": ["Instrumental - the bass riff is the tune; land on beat 1 of each two-bar cell"],
              "Vamp": ["Head repeats - start shaping the line, stay inside Bb dorian"],
              "Breakdown": ["Four bars of Bbm7 only - thins out before the solo"],
              "Solo": ["16 bars over the vamp - loop for longer choruses"],
          },
          extensions=_ext(
              additional_genres=["Jazz"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Harmonic anchor sourced and high confidence:** the tune is "
                  "built on a two-chord vamp of **Bbm7 for two bars to Eb7 for "
                  "two bars**, in **Bb dorian at about 96 BPM in 4/4** - one of "
                  "the most consistently documented progressions in the funk "
                  "repertoire. **Ours:** the section layout, the four-bar "
                  "breakdown, the 16-bar solo chorus and the tier colours. The "
                  "recording's later contrasting material is **not** reproduced; "
                  "what is here is the vamp the tune is known by, which is also "
                  "what makes it useful to practise over. Bb dorian throughout; "
                  "the Eb7 is the bVII that gives the vamp its lift."
              ),
              default_bpm=96,
              default_groove="Funk groove",
              time_signature="4/4",
              form="Two-bar vamp, 8-bar head, 16-bar solo (layout arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Funk", "Jazz Funk", "Modal", "Herbie Hancock", "Head Hunters"],
              groove_based=True,
          ),
        ),
        _s("Cantaloupe Island", "Herbie Hancock", "Funk", "Fm", {
            "Head": ["Fm7", "Fm7", "Fm7", "Fm7", "Db7", "Db7", "Db7", "Db7",
                     "Dm7", "Dm7", "Dm7", "Dm7", "Fm7", "Fm7", "Fm7", "Fm7"],
            "Solo": ["Fm7", "Fm7", "Fm7", "Fm7", "Db7", "Db7", "Db7", "Db7",
                     "Dm7", "Dm7", "Dm7", "Dm7", "Fm7", "Fm7", "Fm7", "Fm7"],
            "Out Head": ["Fm7", "Fm7", "Fm7", "Fm7", "Db7", "Db7", "Db7", "Db7",
                         "Dm7", "Dm7", "Dm7", "Dm7", "Fm7", "Fm7", "Fm7", "Fm7"],
        }, composer="Herbie Hancock",
          section_order=["Head", "Solo", "Out Head"],
          chart_versions=_levels(
              beginner={
                  "Head": ["Fm", "Fm", "Fm", "Fm", "Db", "Db", "Db", "Db",
                           "Dm", "Dm", "Dm", "Dm", "Fm", "Fm", "Fm", "Fm"],
                  "Solo": ["Fm", "Fm", "Fm", "Fm", "Db", "Db", "Db", "Db",
                           "Dm", "Dm", "Dm", "Dm", "Fm", "Fm", "Fm", "Fm"],
                  "Out Head": ["Fm", "Fm", "Fm", "Fm", "Db", "Db", "Db", "Db",
                               "Dm", "Dm", "Dm", "Dm", "Fm", "Fm", "Fm", "Fm"],
              },
              intermediate={
                  "Head": ["Fm7", "Fm7", "Fm7", "Fm7", "Db7", "Db7", "Db7", "Db7",
                           "Dm7", "Dm7", "Dm7", "Dm7", "Fm7", "Fm7", "Fm7", "Fm7"],
                  "Solo": ["Fm7", "Fm7", "Fm7", "Fm7", "Db7", "Db7", "Db7", "Db7",
                           "Dm7", "Dm7", "Dm7", "Dm7", "Fm7", "Fm7", "Fm7", "Fm7"],
                  "Out Head": ["Fm7", "Fm7", "Fm7", "Fm7", "Db7", "Db7", "Db7", "Db7",
                               "Dm7", "Dm7", "Dm7", "Dm7", "Fm7", "Fm7", "Fm7", "Fm7"],
              },
              advanced={
                  "Head": ["Fm9", "Fm11", "Fm9", "Fm7", "Db9#11", "Db9#11", "Db13", "Db9",
                           "Dm9", "Dm11", "Dm9", "Dm7", "Fm9", "Fm11", "Fm9", "Fm7"],
                  "Solo": ["Fm9", "Fm11", "Fm9", "Fm7", "Db9#11", "Db9#11", "Db13", "Db9",
                           "Dm9", "Dm11", "Dm9", "Dm7", "Fm9", "Fm11", "Fm9", "Fm7"],
                  "Out Head": ["Fm9", "Fm11", "Fm9", "Fm7", "Db9#11", "Db9#11", "Db13", "Db9",
                               "Dm9", "Dm11", "Dm9", "Dm7", "Fm9", "Fm11", "Fm9", "Fm7"],
              },
          ),
          lyric_cues={
              "Head": ["Instrumental - 16 bars in four-bar blocks; four bars per chord, no rush"],
              "Solo": ["Same 16 bars - F dorian, then Db lydian dominant, then D dorian"],
              "Out Head": ["Head returns to finish"],
          },
          extensions=_ext(
              additional_genres=["Jazz"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Harmonic anchor sourced and high confidence:** the 16-bar "
                  "modal form of **four bars Fm7, four bars Db7, four bars Dm7, "
                  "four bars Fm7**, in **F minor, 4/4**, is consistently "
                  "documented and is the whole tune. Tempo is taken at **112 "
                  "BPM**, within the range the recording and the common lead "
                  "sheets sit in. **Ours:** the head/solo/out-head layout, the "
                  "tier colours, and the Advanced reading of the Db7 as a "
                  "**lydian dominant (9#11)**, which is an interpretive choice - "
                  "a plain Db9 is equally defensible. Straight eighths, not "
                  "swung; see the limitation note on the groove."
              ),
              default_bpm=112,
              default_groove="Funk groove",
              time_signature="4/4",
              form="16-bar modal form, 4+4+4+4 (layout arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Funk", "Jazz Funk", "Modal", "Herbie Hancock", "Straight Eighths"],
              groove_based=True,
          ),
        ),
        _s("Pick Up the Pieces", "Average White Band", "Funk", "Bb", {
            "Intro": ["Bb7", "Bb7", "Bb7", "Bb7"],
            "Riff": ["Bb7", "Bb7", "Bb7", "Bb7", "Eb7", "Eb7", "Bb7", "Bb7"],
            "Bridge": ["Eb7", "Eb7", "F7", "F7", "Eb7", "Eb7", "Bb7", "Bb7"],
            "Solo": [
                "Bb7", "Bb7", "Bb7", "Bb7", "Eb7", "Eb7", "Bb7", "Bb7",
                "Eb7", "Eb7", "F7", "F7", "Eb7", "Eb7", "Bb7", "Bb7",
            ],
            "Out Riff": ["Bb7", "Bb7", "Bb7", "Bb7", "Eb7", "Eb7", "Bb7", "Bb7"],
        }, composer="Average White Band & Alan Gorrie",
          section_order=["Intro", "Riff", "Bridge", "Solo", "Out Riff"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["Bb", "Bb", "Bb", "Bb"],
                  "Riff": ["Bb", "Bb", "Bb", "Bb", "Eb", "Eb", "Bb", "Bb"],
                  "Bridge": ["Eb", "Eb", "F", "F", "Eb", "Eb", "Bb", "Bb"],
                  "Solo": [
                      "Bb", "Bb", "Bb", "Bb", "Eb", "Eb", "Bb", "Bb",
                      "Eb", "Eb", "F", "F", "Eb", "Eb", "Bb", "Bb",
                  ],
                  "Out Riff": ["Bb", "Bb", "Bb", "Bb", "Eb", "Eb", "Bb", "Bb"],
              },
              intermediate={
                  "Intro": ["Bb7", "Bb7", "Bb7", "Bb7"],
                  "Riff": ["Bb7", "Bb7", "Bb7", "Bb7", "Eb7", "Eb7", "Bb7", "Bb7"],
                  "Bridge": ["Eb7", "Eb7", "F7", "F7", "Eb7", "Eb7", "Bb7", "Bb7"],
                  "Solo": [
                      "Bb7", "Bb7", "Bb7", "Bb7", "Eb7", "Eb7", "Bb7", "Bb7",
                      "Eb7", "Eb7", "F7", "F7", "Eb7", "Eb7", "Bb7", "Bb7",
                  ],
                  "Out Riff": ["Bb7", "Bb7", "Bb7", "Bb7", "Eb7", "Eb7", "Bb7", "Bb7"],
              },
              advanced={
                  "Intro": ["Bb9", "Bb13", "Bb9", "Bb7#9"],
                  "Riff": ["Bb9", "Bb13", "Bb9", "Bb7#9", "Eb9", "Eb13", "Bb9", "Bb13"],
                  "Bridge": ["Eb9", "Eb13", "F9", "F13", "Eb9", "Eb13", "Bb9", "Bb7#9"],
                  "Solo": [
                      "Bb9", "Bb13", "Bb9", "Bb7#9", "Eb9", "Eb13", "Bb9", "Bb13",
                      "Eb9", "Eb13", "F9", "F13", "Eb9", "Eb13", "Bb9", "Bb7#9",
                  ],
                  "Out Riff": ["Bb9", "Bb13", "Bb9", "Bb7#9", "Eb9", "Eb13", "Bb9", "Bb13"],
              },
          ),
          lyric_cues={
              "Intro": ["Instrumental - drums and bass set the pocket, four bars"],
              "Riff": ["The horn riff section - play it tight, leave the sixteenths to the guitar"],
              "Bridge": ["Lifts to the subdominant and the V before dropping back"],
              "Solo": ["16 bars - Bb mixolydian over the Bb7, Bb blues scale works throughout"],
              "Out Riff": ["Riff returns to finish"],
          },
          extensions=_ext(
              additional_genres=["Jazz"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the key of **Bb** and the tune's character as a "
                  "riff-driven instrumental funk number at around **102 BPM in "
                  "4/4**, which the common listings agree on. **Ours, and the "
                  "larger part of this chart:** the bar-by-bar harmony, the "
                  "eight-bar riff section, the bridge, the solo chorus and all "
                  "tier colours. No bar-lined source was available, so the form "
                  "below is an independent arrangement on a Bb dominant centre "
                  "with a IV and V lift - idiomatic for the style and compatible "
                  "with the melody, but **it is not the record's form** and "
                  "should not be read as one. Confidence: key high, harmony "
                  "moderate, bar layout ours."
              ),
              default_bpm=102,
              default_groove="Funk groove",
              time_signature="4/4",
              form="Riff / bridge instrumental form (arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Funk", "Horn Riff", "Instrumental", "Average White Band", "Soul Jazz"],
              groove_based=True,
          ),
        ),
        _s("September", "Earth, Wind & Fire", "Funk", "A", {
            "Intro": ["Amaj7", "Dmaj7", "Amaj7", "Dmaj7"],
            "Verse": ["Amaj7", "Dmaj7", "Amaj7", "Dmaj7",
                      "Amaj7", "Dmaj7", "Amaj7", "Dmaj7"],
            "Pre-Chorus": ["F#m7", "Bm7", "E7", "E7"],
            "Chorus": ["A", "D", "A", "D", "A", "D", "E7", "E7"],
            "Solo": ["A", "D", "A", "D", "F#m7", "Bm7", "E7", "E7"],
            "Outro": ["A", "D", "A", "D"],
        }, composer="Maurice White, Al McKay & Allee Willis",
          section_order=["Intro", "Verse", "Pre-Chorus", "Chorus", "Solo", "Outro"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["A", "D", "A", "D"],
                  "Verse": ["A", "D", "A", "D", "A", "D", "A", "D"],
                  "Pre-Chorus": ["F#m", "Bm", "E", "E"],
                  "Chorus": ["A", "D", "A", "D", "A", "D", "E", "E"],
                  "Solo": ["A", "D", "A", "D", "F#m", "Bm", "E", "E"],
                  "Outro": ["A", "D", "A", "D"],
              },
              intermediate={
                  "Intro": ["Amaj7", "Dmaj7", "Amaj7", "Dmaj7"],
                  "Verse": ["Amaj7", "Dmaj7", "Amaj7", "Dmaj7",
                            "Amaj7", "Dmaj7", "Amaj7", "Dmaj7"],
                  "Pre-Chorus": ["F#m7", "Bm7", "E7", "E7"],
                  "Chorus": ["A", "D", "A", "D", "A", "D", "E7", "E7"],
                  "Solo": ["A", "D", "A", "D", "F#m7", "Bm7", "E7", "E7"],
                  "Outro": ["A", "D", "A", "D"],
              },
              advanced={
                  "Intro": ["Amaj9", "Dmaj9", "Amaj9", "Dmaj9"],
                  "Verse": ["Amaj9", "Dmaj9", "Amaj9", "Dmaj9",
                            "Amaj9", "Dmaj9", "Amaj9", "D6/9"],
                  "Pre-Chorus": ["F#m9", "Bm9", "E13", "E7#9"],
                  "Chorus": ["Amaj9", "D6/9", "Amaj9", "D6/9", "Amaj9", "D6/9", "E13", "E7#9"],
                  "Solo": ["Amaj9", "D6/9", "Amaj9", "D6/9", "F#m9", "Bm9", "E13", "E7#9"],
                  "Outro": ["Amaj9", "D6/9", "Amaj9", "D6/9"],
              },
          ),
          lyric_cues={
              "Intro": ["Guitar and horns set up the groove - no vocal"],
              "Verse": ["Vocal enters over the I-IV cycle; keep the sixteenths light"],
              "Pre-Chorus": ["Lifts through vi and ii to the V"],
              "Chorus": ["The hook - brightest point, horns on top"],
              "Solo": ["8 bars - A major pentatonic sits well; A mixolydian over the E7"],
              "Outro": ["Vamp out on the I-IV cycle"],
          },
          extensions=_ext(
              additional_genres=["Soul", "Pop"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the key of **A major** and an uptempo "
                  "disco-funk feel at about **126 BPM in 4/4**, which the "
                  "common listings agree on. **Ours:** the bar-by-bar chord "
                  "ordering, the section lengths, the pre-chorus and solo, and "
                  "all tier colours. The chart is built on the song's I-IV "
                  "orientation with a vi-ii-V lift into the hook - idiomatic "
                  "and compatible with the melody, but **an independent "
                  "arrangement, not the record's chart**. Confidence: key high, "
                  "tempo high, harmony moderate, bar layout ours. The groove is "
                  "written as Funk groove because the engine has no disco "
                  "grammar; see the limitation note."
              ),
              default_bpm=126,
              default_groove="Funk groove",
              time_signature="4/4",
              form="Verse / pre-chorus / chorus song form (arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Funk", "Disco", "Soul", "Earth Wind & Fire", "Horn Section"],
              groove_based=True,
          ),
        ),
    ]

'''

# 1. Insert the helper immediately before curated_song_records().
anchor_fn = "\ndef curated_song_records() -> list[dict[str, Any]]:"
if src.count(anchor_fn) != 1:
    sys.exit("anchor_fn matched %d times" % src.count(anchor_fn))

# 2. Splice the helper into the records list, beside the other expansions.
anchor_list = '        *_jewish_catalog_songs(),\n'
if src.count(anchor_list) != 1:
    sys.exit("anchor_list matched %d times" % src.count(anchor_list))

out = src.replace(anchor_fn, FUNK_FN + anchor_fn, 1)
out = out.replace(anchor_list, "        *_funk_expansion_songs(),\n" + anchor_list, 1)

if EOL == "\r\n":
    out = out.replace("\n", "\r\n")
TARGET.write_text(out, encoding="utf-8", newline="")
print("patched %s" % TARGET)
print("  helper inserted, list entry added")
