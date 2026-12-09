# -*- coding: utf-8 -*-
"""Batch G: four further jazz standards.

Four different forms on purpose - a 32-bar AABA ballad, a 32-bar ABAC bebop
contrafact, a 12-bar form that is *not* a blues, and a 24-bar AAB latin-jazz
tune. Song for My Father is the first record to carry the new **Latin** genre
membership; ``genre_visual_style`` already has a Latin palette, so the genre
renders without new artwork, and Batch H adds the rest.

Confidence differs sharply inside this batch and the notes say so. Solar and
Song for My Father have well-documented harmony. Georgia on My Mind has a
documented form but no citable original key. Donna Lee has a documented key
and parentage but no bar-by-bar chart we could cite, so its harmony is openly
ours.

Writes nothing until every anchor has matched.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "song_catalog" / "curated_songs.py"

src = TARGET.read_text(encoding="utf-8")
EOL = "\r\n" if "\r\n" in src else "\n"
body = src.replace("\r\n", "\n")

HELPER = '''def _jazz_standards_expansion_songs() -> list[dict[str, Any]]:
    """Batch G: Georgia on My Mind, Donna Lee, Solar, Song for My Father.

    Four forms, four tempos, three grooves. None of them is twelve bars of
    blues, which is the point of putting them next to Batch F: Solar is twelve
    bars and deliberately *not* a blues, and it is filed under Jazz only for
    that reason.
    """
    return [
        _s("Georgia on My Mind", "Hoagy Carmichael", "Jazz", "F", {
            "A1": ["Fmaj7", "A7", "Dm7", "Dm7|G7", "Gm7", "C7", "Fmaj7", "Gm7|C7"],
            "A2": ["Fmaj7", "A7", "Dm7", "Dm7|G7", "Gm7", "C7", "Fmaj7", "Fmaj7"],
            "Bridge": ["Bbmaj7", "Bbmaj7", "Fmaj7", "Fmaj7", "Am7|D7", "Gm7", "C7", "C7"],
            "A3": ["Fmaj7", "A7", "Dm7", "Dm7|G7", "Gm7", "C7", "Fmaj7", "Fmaj7"],
            "Solo": [
                "Fmaj7", "A7", "Dm7", "Dm7|G7", "Gm7", "C7", "Fmaj7", "Gm7|C7",
                "Fmaj7", "A7", "Dm7", "Dm7|G7", "Gm7", "C7", "Fmaj7", "Fmaj7",
                "Bbmaj7", "Bbmaj7", "Fmaj7", "Fmaj7", "Am7|D7", "Gm7", "C7", "C7",
                "Fmaj7", "A7", "Dm7", "Dm7|G7", "Gm7", "C7", "Fmaj7", "Fmaj7",
            ],
        }, composer="Hoagy Carmichael & Stuart Gorrell",
          section_order=["A1", "A2", "Bridge", "A3", "Solo"],
          chart_versions=_levels(
              beginner={
                  "A1": ["F", "A", "Dm", "G", "Gm", "C", "F", "C"],
                  "A2": ["F", "A", "Dm", "G", "Gm", "C", "F", "F"],
                  "Bridge": ["Bb", "Bb", "F", "F", "D", "Gm", "C", "C"],
                  "A3": ["F", "A", "Dm", "G", "Gm", "C", "F", "F"],
                  "Solo": [
                      "F", "A", "Dm", "G", "Gm", "C", "F", "C",
                      "F", "A", "Dm", "G", "Gm", "C", "F", "F",
                      "Bb", "Bb", "F", "F", "D", "Gm", "C", "C",
                      "F", "A", "Dm", "G", "Gm", "C", "F", "F",
                  ],
              },
              intermediate={
                  "A1": ["Fmaj7", "A7", "Dm7", "Dm7|G7", "Gm7", "C7", "Fmaj7", "Gm7|C7"],
                  "A2": ["Fmaj7", "A7", "Dm7", "Dm7|G7", "Gm7", "C7", "Fmaj7", "Fmaj7"],
                  "Bridge": ["Bbmaj7", "Bbmaj7", "Fmaj7", "Fmaj7", "Am7|D7", "Gm7", "C7", "C7"],
                  "A3": ["Fmaj7", "A7", "Dm7", "Dm7|G7", "Gm7", "C7", "Fmaj7", "Fmaj7"],
                  "Solo": [
                      "Fmaj7", "A7", "Dm7", "Dm7|G7", "Gm7", "C7", "Fmaj7", "Gm7|C7",
                      "Fmaj7", "A7", "Dm7", "Dm7|G7", "Gm7", "C7", "Fmaj7", "Fmaj7",
                      "Bbmaj7", "Bbmaj7", "Fmaj7", "Fmaj7", "Am7|D7", "Gm7", "C7", "C7",
                      "Fmaj7", "A7", "Dm7", "Dm7|G7", "Gm7", "C7", "Fmaj7", "Fmaj7",
                  ],
              },
              advanced={
                  "A1": ["Fmaj9", "A7b9", "Dm9", "Dm7|G13", "Gm9", "C13", "Fmaj9", "Gm7|C7#9"],
                  "A2": ["Fmaj9", "A7b9", "Dm9", "Dm7|G13", "Gm9", "C13", "Fmaj9", "F6"],
                  "Bridge": ["Bbmaj9", "Bb6", "Fmaj9", "F6", "Am7|D7b9", "Gm9", "C13", "C7#9"],
                  "A3": ["Fmaj9", "A7b9", "Dm9", "Dm7|G13", "Gm9", "C13", "Fmaj9", "F6"],
                  "Solo": [
                      "Fmaj9", "A7b9", "Dm9", "Dm7|G13", "Gm9", "C13", "Fmaj9", "Gm7|C7#9",
                      "Fmaj9", "A7b9", "Dm9", "Dm7|G13", "Gm9", "C13", "Fmaj9", "F6",
                      "Bbmaj9", "Bb6", "Fmaj9", "F6", "Am7|D7b9", "Gm9", "C13", "C7#9",
                      "Fmaj9", "A7b9", "Dm9", "Dm7|G13", "Gm9", "C13", "Fmaj9", "F6",
                  ],
              },
          ),
          lyric_cues={
              "A1": ["Slow, swung eighths - a ballad that still swings"],
              "A2": ["Same eight bars; the A7 in bar 2 is the colour to lean on"],
              "Bridge": ["Lifts to the IV before the last A"],
              "A3": ["Final A; take it even slower"],
              "Solo": ["A full 32-bar AABA chorus - the standard place to play it straight first"],
          },
          extensions=_ext(
              additional_genres=["Soul", "Blues"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the refrain is **32 bars in AABA form** in "
                  "**4/4**, taken as a ballad with swung eighths; the published "
                  "verse that sits outside the refrain is not included here. "
                  "**The key is not settled in the sources:** published "
                  "arrangements appear in **F, D and G**, and we found no citable "
                  "key for Carmichael's 1930 recording. This chart uses **F**, "
                  "the usual jazz-session key, and names the alternatives rather "
                  "than implying certainty. **Ours:** every bar of harmony, the "
                  "32-bar solo chorus, the tier colours, and the practice tempo "
                  "of **80 BPM** - the only published figure we found was about "
                  "104 for a piano arrangement in a different key, and there was "
                  "no citable tempo for the 1960 Ray Charles recording, so we did "
                  "not claim one. Filed under **Jazz, Soul and Blues** because "
                  "all three communities play it. No melody or lyric is "
                  "reproduced."
              ),
              default_bpm=80,
              default_groove="Ballad",
              time_signature="4/4",
              form="32-bar AABA refrain; 32-bar solo chorus (harmony arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Jazz", "Soul", "Blues", "Ballad", "Great American Songbook",
                               "Saxophone Friendly", "Clarinet Friendly", "Flute Friendly"],
              groove_based=True,
          ),
        ),
        _s("Donna Lee", "Charlie Parker", "Jazz", "Ab", {
            "A": ["Abmaj7", "Abmaj7", "Bbm7|Eb7", "Abmaj7", "Db7", "Db7", "Abmaj7", "Bbm7|Eb7"],
            "B": ["Abmaj7", "Abmaj7", "Fm7|Bb7", "Ebmaj7", "Fm7|Bb7", "Ebmaj7", "Bbm7|Eb7", "Abmaj7"],
            "A2": ["Abmaj7", "Abmaj7", "Bbm7|Eb7", "Abmaj7", "Db7", "Db7", "Abmaj7", "Gm7b5|C7"],
            "C": ["Fm7", "Fm7", "Bbm7|Eb7", "Abmaj7", "Bbm7|Eb7", "Abmaj7", "Bbm7|Eb7", "Abmaj7"],
            "Solo": [
                "Abmaj7", "Abmaj7", "Bbm7|Eb7", "Abmaj7", "Db7", "Db7", "Abmaj7", "Bbm7|Eb7",
                "Abmaj7", "Abmaj7", "Fm7|Bb7", "Ebmaj7", "Fm7|Bb7", "Ebmaj7", "Bbm7|Eb7", "Abmaj7",
                "Abmaj7", "Abmaj7", "Bbm7|Eb7", "Abmaj7", "Db7", "Db7", "Abmaj7", "Gm7b5|C7",
                "Fm7", "Fm7", "Bbm7|Eb7", "Abmaj7", "Bbm7|Eb7", "Abmaj7", "Bbm7|Eb7", "Abmaj7",
            ],
        }, composer="Charlie Parker (authorship also claimed by Miles Davis)",
          section_order=["A", "B", "A2", "C", "Solo"],
          chart_versions=_levels(
              beginner={
                  "A": ["Ab", "Ab", "Eb", "Ab", "Db", "Db", "Ab", "Eb"],
                  "B": ["Ab", "Ab", "Bb", "Eb", "Bb", "Eb", "Eb", "Ab"],
                  "A2": ["Ab", "Ab", "Eb", "Ab", "Db", "Db", "Ab", "C"],
                  "C": ["Fm", "Fm", "Eb", "Ab", "Eb", "Ab", "Eb", "Ab"],
                  "Solo": [
                      "Ab", "Ab", "Eb", "Ab", "Db", "Db", "Ab", "Eb",
                      "Ab", "Ab", "Bb", "Eb", "Bb", "Eb", "Eb", "Ab",
                      "Ab", "Ab", "Eb", "Ab", "Db", "Db", "Ab", "C",
                      "Fm", "Fm", "Eb", "Ab", "Eb", "Ab", "Eb", "Ab",
                  ],
              },
              intermediate={
                  "A": ["Abmaj7", "Abmaj7", "Bbm7|Eb7", "Abmaj7", "Db7", "Db7", "Abmaj7", "Bbm7|Eb7"],
                  "B": ["Abmaj7", "Abmaj7", "Fm7|Bb7", "Ebmaj7", "Fm7|Bb7", "Ebmaj7", "Bbm7|Eb7", "Abmaj7"],
                  "A2": ["Abmaj7", "Abmaj7", "Bbm7|Eb7", "Abmaj7", "Db7", "Db7", "Abmaj7", "Gm7b5|C7"],
                  "C": ["Fm7", "Fm7", "Bbm7|Eb7", "Abmaj7", "Bbm7|Eb7", "Abmaj7", "Bbm7|Eb7", "Abmaj7"],
                  "Solo": [
                      "Abmaj7", "Abmaj7", "Bbm7|Eb7", "Abmaj7", "Db7", "Db7", "Abmaj7", "Bbm7|Eb7",
                      "Abmaj7", "Abmaj7", "Fm7|Bb7", "Ebmaj7", "Fm7|Bb7", "Ebmaj7", "Bbm7|Eb7", "Abmaj7",
                      "Abmaj7", "Abmaj7", "Bbm7|Eb7", "Abmaj7", "Db7", "Db7", "Abmaj7", "Gm7b5|C7",
                      "Fm7", "Fm7", "Bbm7|Eb7", "Abmaj7", "Bbm7|Eb7", "Abmaj7", "Bbm7|Eb7", "Abmaj7",
                  ],
              },
              advanced={
                  "A": ["Abmaj9", "Ab6", "Bbm7|Eb13", "Abmaj9", "Db9", "Db13", "Abmaj9", "Bbm7|Eb7#9"],
                  "B": ["Abmaj9", "Ab6", "Fm7|Bb13", "Ebmaj9", "Fm7|Bb7#9", "Ebmaj9", "Bbm7|Eb13", "Abmaj9"],
                  "A2": ["Abmaj9", "Ab6", "Bbm7|Eb13", "Abmaj9", "Db9", "Db13", "Abmaj9", "Gm7b5|C7b9"],
                  "C": ["Fm9", "Fm11", "Bbm7|Eb13", "Abmaj9", "Bbm7|Eb7#9", "Abmaj9", "Bbm7|Eb13", "Ab6"],
                  "Solo": [
                      "Abmaj9", "Ab6", "Bbm7|Eb13", "Abmaj9", "Db9", "Db13", "Abmaj9", "Bbm7|Eb7#9",
                      "Abmaj9", "Ab6", "Fm7|Bb13", "Ebmaj9", "Fm7|Bb7#9", "Ebmaj9", "Bbm7|Eb13", "Abmaj9",
                      "Abmaj9", "Ab6", "Bbm7|Eb13", "Abmaj9", "Db9", "Db13", "Abmaj9", "Gm7b5|C7b9",
                      "Fm9", "Fm11", "Bbm7|Eb13", "Abmaj9", "Bbm7|Eb7#9", "Abmaj9", "Bbm7|Eb13", "Ab6",
                  ],
              },
          ),
          lyric_cues={
              "A": ["Instrumental - continuous eighth notes from bar 1, no breathing room built in"],
              "B": ["Moves to the IV area; the ii-Vs come every two bars"],
              "A2": ["A returns and turns around through the III7"],
              "C": ["Final eight; lands on the tonic rather than turning around"],
              "Solo": ["A full 32 bars at 220 - start at half tempo and stay there until it is clean"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the tune is written in **A flat**, is **32 bars** "
                  "in **4/4**, and is a contrafact - it lays a new melody over the "
                  "chord changes of **(Back Home Again in) Indiana**, whose "
                  "published form is **A1-B-A2-C**, which is the layout used "
                  "here. Authorship is contested in the sources: credited to "
                  "**Charlie Parker**, with **Miles Davis** also claimed as the "
                  "composer. **Ours, and this is the weakest sourcing in the "
                  "batch:** we could not obtain a citable bar-by-bar chart, so "
                  "**every bar of harmony below is our own arrangement** over the "
                  "documented Ab tonic and ABAC shape - a ii-V-driven reading "
                  "that is idiomatic for the tune but is not a transcription of "
                  "anyone's edition. Treat the changes as a usable practice "
                  "vehicle, not as authoritative. The practice tempo of **220 "
                  "BPM** is ours. The melody - which is the whole difficulty of "
                  "this tune - is not reproduced."
              ),
              default_bpm=220,
              default_groove="Jazz swing",
              time_signature="4/4",
              form="32-bar ABAC contrafact on Indiana (harmony arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Jazz", "Bebop", "Contrafact", "Up Tempo", "Advanced Harmony",
                               "Saxophone Friendly"],
              groove_based=True,
          ),
        ),
        _s("Solar", "Miles Davis", "Jazz", "Cm", {
            "Head": ["Cm7", "Cm7", "Gm7", "C7", "Fmaj7", "Fmaj7", "Fm7", "Bb7",
                     "Ebmaj7", "Ebmaj7", "Dm7b5", "G7"],
            "Solo": ["Cm7", "Cm7", "Gm7", "C7", "Fmaj7", "Fmaj7", "Fm7", "Bb7",
                     "Ebmaj7", "Ebmaj7", "Dm7b5", "G7",
                     "Cm7", "Cm7", "Gm7", "C7", "Fmaj7", "Fmaj7", "Fm7", "Bb7",
                     "Ebmaj7", "Ebmaj7", "Dm7b5", "G7"],
            "Out Head": ["Cm7", "Cm7", "Gm7", "C7", "Fmaj7", "Fmaj7", "Fm7", "Bb7",
                         "Ebmaj7", "Ebmaj7", "Dm7b5", "G7"],
        }, composer="Miles Davis (widely attributed to Chuck Wayne; Davis holds the copyright)",
          section_order=["Head", "Solo", "Out Head"],
          chart_versions=_levels(
              beginner={
                  "Head": ["Cm", "Cm", "Gm", "C7", "F", "F", "Fm", "Bb7", "Eb", "Eb", "Dm", "G7"],
                  "Solo": ["Cm", "Cm", "Gm", "C7", "F", "F", "Fm", "Bb7", "Eb", "Eb", "Dm", "G7",
                           "Cm", "Cm", "Gm", "C7", "F", "F", "Fm", "Bb7", "Eb", "Eb", "Dm", "G7"],
                  "Out Head": ["Cm", "Cm", "Gm", "C7", "F", "F", "Fm", "Bb7", "Eb", "Eb", "Dm", "G7"],
              },
              intermediate={
                  "Head": ["Cm7", "Cm7", "Gm7", "C7", "Fmaj7", "Fmaj7", "Fm7", "Bb7",
                           "Ebmaj7", "Ebmaj7", "Dm7b5", "G7"],
                  "Solo": ["Cm7", "Cm7", "Gm7", "C7", "Fmaj7", "Fmaj7", "Fm7", "Bb7",
                           "Ebmaj7", "Ebmaj7", "Dm7b5", "G7",
                           "Cm7", "Cm7", "Gm7", "C7", "Fmaj7", "Fmaj7", "Fm7", "Bb7",
                           "Ebmaj7", "Ebmaj7", "Dm7b5", "G7"],
                  "Out Head": ["Cm7", "Cm7", "Gm7", "C7", "Fmaj7", "Fmaj7", "Fm7", "Bb7",
                               "Ebmaj7", "Ebmaj7", "Dm7b5", "G7"],
              },
              advanced={
                  "Head": ["Cm9", "Cm6", "Gm9", "C13", "Fmaj9", "F6", "Fm9", "Bb13",
                           "Ebmaj9", "Eb6", "Dm7b5", "G7b9"],
                  "Solo": ["Cm9", "Cm6", "Gm9", "C13", "Fmaj9", "F6", "Fm9", "Bb13",
                           "Ebmaj9", "Eb6", "Dm7b5", "G7b9",
                           "Cm9", "Cm11", "Gm9", "C7#9", "Fmaj9", "F6", "Fm9", "Bb13",
                           "Ebmaj9", "Eb6", "Dm7b5", "G7#9"],
                  "Out Head": ["Cm9", "Cm6", "Gm9", "C13", "Fmaj9", "F6", "Fm9", "Bb13",
                               "Ebmaj9", "Eb6", "Dm7b5", "G7b9"],
              },
          ),
          lyric_cues={
              "Head": ["Instrumental - twelve bars, but do not play it like a blues"],
              "Solo": ["Two choruses; the tune walks down through C minor, F major and E flat major"],
              "Out Head": ["Head returns to finish"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced and high confidence:** **twelve bars** in **4/4**, "
                  "commonly played in **C minor**, moving **Cm7 (two bars) - Gm7 "
                  "- C7 - Fmaj7 (two bars) - Fm7 - Bb7 - Ebmaj7 (two bars)** and "
                  "turning around through a **ii-V in D/G**. Sources confirm the "
                  "twelve-bar length, the C minor tonic and the Fm7-Bb7-Ebmaj7 "
                  "stretch; the closing Dm7b5-G7 is the standard reading rather "
                  "than a separately cited fact. Authorship is contested: most "
                  "sources credit **Chuck Wayne** (as 'Sonny', 1946), with Miles "
                  "Davis recording and copyrighting a version that made the "
                  "opening chord minor. Both names are on the record here. "
                  "**Ours:** the head/solo/out-head layout, the 24-bar solo, the "
                  "tier colours and the practice tempo of **152 BPM**. "
                  "**Deliberately filed under Jazz only, not Blues:** it is "
                  "twelve bars and it is not a blues - that is the single most "
                  "useful thing to know about it, and giving it a Blues "
                  "membership would file it next to Batch F and teach the wrong "
                  "thing. The melody is not reproduced."
              ),
              default_bpm=152,
              default_groove="Jazz swing",
              time_signature="4/4",
              form="12-bar non-blues form; 24-bar solo (layout arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Jazz", "Modal Era", "12-Bar Non-Blues", "Minor Key",
                               "Saxophone Friendly", "Flute Friendly"],
              groove_based=True,
          ),
        ),
        _s("Song for My Father", "Horace Silver", "Jazz", "Fm", {
            "A1": ["Fm7", "Fm7", "Fm7", "Fm7", "Eb7", "Eb7", "Db7", "C7"],
            "A2": ["Fm7", "Fm7", "Fm7", "Fm7", "Eb7", "Eb7", "Db7", "C7"],
            "B": ["Eb7", "Eb7", "Db7", "Db7", "C7", "C7", "Fm7", "Fm7"],
            "Solo": [
                "Fm7", "Fm7", "Fm7", "Fm7", "Eb7", "Eb7", "Db7", "C7",
                "Fm7", "Fm7", "Fm7", "Fm7", "Eb7", "Eb7", "Db7", "C7",
                "Eb7", "Eb7", "Db7", "Db7", "C7", "C7", "Fm7", "Fm7",
            ],
        }, composer="Horace Silver",
          section_order=["A1", "A2", "B", "Solo"],
          chart_versions=_levels(
              beginner={
                  "A1": ["Fm", "Fm", "Fm", "Fm", "Eb", "Eb", "Db", "C"],
                  "A2": ["Fm", "Fm", "Fm", "Fm", "Eb", "Eb", "Db", "C"],
                  "B": ["Eb", "Eb", "Db", "Db", "C", "C", "Fm", "Fm"],
                  "Solo": [
                      "Fm", "Fm", "Fm", "Fm", "Eb", "Eb", "Db", "C",
                      "Fm", "Fm", "Fm", "Fm", "Eb", "Eb", "Db", "C",
                      "Eb", "Eb", "Db", "Db", "C", "C", "Fm", "Fm",
                  ],
              },
              intermediate={
                  "A1": ["Fm7", "Fm7", "Fm7", "Fm7", "Eb7", "Eb7", "Db7", "C7"],
                  "A2": ["Fm7", "Fm7", "Fm7", "Fm7", "Eb7", "Eb7", "Db7", "C7"],
                  "B": ["Eb7", "Eb7", "Db7", "Db7", "C7", "C7", "Fm7", "Fm7"],
                  "Solo": [
                      "Fm7", "Fm7", "Fm7", "Fm7", "Eb7", "Eb7", "Db7", "C7",
                      "Fm7", "Fm7", "Fm7", "Fm7", "Eb7", "Eb7", "Db7", "C7",
                      "Eb7", "Eb7", "Db7", "Db7", "C7", "C7", "Fm7", "Fm7",
                  ],
              },
              advanced={
                  "A1": ["Fm9", "Fm11", "Fm9", "Fm7", "Eb9", "Eb13", "Db9", "C7#9"],
                  "A2": ["Fm9", "Fm11", "Fm9", "Fm7", "Eb9", "Eb13", "Db9", "C7b9"],
                  "B": ["Eb9", "Eb13", "Db9", "Db13", "C7#9", "C7b9", "Fm9", "Fm11"],
                  "Solo": [
                      "Fm9", "Fm11", "Fm9", "Fm7", "Eb9", "Eb13", "Db9", "C7#9",
                      "Fm9", "Fm11", "Fm9", "Fm7", "Eb9", "Eb13", "Db9", "C7b9",
                      "Eb9", "Eb13", "Db9", "Db13", "C7#9", "C7b9", "Fm9", "Fm11",
                  ],
              },
          ),
          lyric_cues={
              "A1": ["Instrumental - the bass ostinato is the tune's foundation; four bars of Fm7 first"],
              "A2": ["Repeat; the descent Eb7 - Db7 - C7 is the whole harmonic story"],
              "B": ["Final eight of the 24; the descent again, stretched out"],
              "Solo": ["A full 24-bar chorus - four chords, so the interest has to come from you"],
          },
          extensions=_ext(
              additional_genres=["Latin"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced and high confidence:** **24 bars in AAB form**, "
                  "**4/4**, composed in **F minor**, in a **bossa nova** style "
                  "over a bass ostinato, and built on a very small chord "
                  "vocabulary - published descriptions give just **Fm, Eb, Db and "
                  "C** (as ninth chords), which is exactly the vocabulary used "
                  "here. **Ours:** the bar-by-bar placement, in particular the "
                  "eight-bar B section, which stretches the same descent rather "
                  "than introducing new harmony; the 24-bar solo chorus; the tier "
                  "colours; and the practice tempo of **140 BPM**, chosen inside "
                  "the 138-145 range the listings cluster in. **Not reproduced:** "
                  "the second-chorus reharmonisation in fourths that the "
                  "recording introduces, and the melody. Filed under **Jazz and "
                  "Latin** - the first record in the catalog to carry the Latin "
                  "genre."
              ),
              default_bpm=140,
              default_groove="Bossa nova",
              time_signature="4/4",
              form="24-bar AAB; 24-bar solo chorus (B section arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Jazz", "Latin", "Hard Bop", "Bossa Nova", "Modal",
                               "Saxophone Friendly", "Flute Friendly"],
              groove_based=True,
          ),
        ),
    ]


'''

A_ANCHOR = "def curated_song_records() -> list[dict[str, Any]]:"
A_OLD = """        *_jazz_blues_expansion_songs(),
        *_jewish_catalog_songs(),"""
A_NEW = """        *_jazz_blues_expansion_songs(),
        *_jazz_standards_expansion_songs(),
        *_jewish_catalog_songs(),"""

if body.count(A_ANCHOR) != 1:
    raise SystemExit(f"anchor: {body.count(A_ANCHOR)} matches")
if body.count(A_OLD) != 1:
    raise SystemExit(f"list anchor: {body.count(A_OLD)} matches")
if "_jazz_standards_expansion_songs" in body:
    raise SystemExit("already patched")

body = body.replace(A_ANCHOR, HELPER + A_ANCHOR)
body = body.replace(A_OLD, A_NEW)

TARGET.write_text(body.replace("\n", EOL) if EOL == "\r\n" else body, encoding="utf-8")
print("patched", TARGET)
