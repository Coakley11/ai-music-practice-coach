# -*- coding: utf-8 -*-
"""Batch E: Soul/R&B and Pop ballads.

Seven new records plus one genre membership added to an existing record
(Careless Whisper), which the brief explicitly asks for without duplicating
the song. ``v()`` gains an ``additional_genres`` keyword so the existing
verified-core rows can join a second genre without being rewritten.

Writes nothing until every anchor has matched.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "song_catalog" / "curated_songs.py"

src = TARGET.read_text(encoding="utf-8")
EOL = "\r\n" if "\r\n" in src else "\n"
body = src.replace("\r\n", "\n")

# ---------------------------------------------------------------- anchor 1
# v() learns additional_genres.
A1_OLD = """        section_order: list[str] | None = None,
        full_form_levels: list[str] | None = None,
    ) -> dict[str, Any]:
        ext = note(notes or "Practice-level verified form; one chord cell equals one bar.")
        if default_bpm:
            ext["default_bpm"] = int(default_bpm)
        if default_groove:
            ext["default_groove"] = default_groove
        if full_form_levels:
            ext["full_form_levels"] = list(full_form_levels)
"""
A1_NEW = """        section_order: list[str] | None = None,
        full_form_levels: list[str] | None = None,
        additional_genres: list[str] | None = None,
    ) -> dict[str, Any]:
        ext = note(notes or "Practice-level verified form; one chord cell equals one bar.")
        if default_bpm:
            ext["default_bpm"] = int(default_bpm)
        if default_groove:
            ext["default_groove"] = default_groove
        if full_form_levels:
            ext["full_form_levels"] = list(full_form_levels)
        if additional_genres:
            ext["additional_genres"] = list(additional_genres)
"""

# ---------------------------------------------------------------- anchor 2
# Careless Whisper joins Soul without a second record.
A2_OLD = """            notes="D minor pop-sax chart; keeps Bbmaj7 and A7 dominant tension for the signature loop. About 76 BPM.",
            default_bpm=76,
        ),"""
A2_NEW = """            notes=(
                "D minor pop-sax chart; keeps Bbmaj7 and A7 dominant tension for the "
                "signature loop. About 76 BPM. Also filed under **Soul** - the record is "
                "a soul-pop ballad and the sax hook is the reason saxophonists learn it. "
                "The chart itself is unchanged by that second genre membership."
            ),
            default_bpm=76,
            additional_genres=["Soul"],
        ),"""

# ---------------------------------------------------------------- anchor 3
HELPER = '''def _soul_pop_expansion_songs() -> list[dict[str, Any]]:
    """Batch E: soul/R&B and pop ballads, differentiated by key, tempo and feel.

    Seven new records. Six keys (B, A, C, A minor, D, B minor), seven tempos
    from 67 to 119 BPM, and four different supported grooves - Funk groove,
    Pop groove, Bossa nova and Ballad - so the batch does not arrive as one
    sound. Every song carries an instrumental/solo section long enough to be
    worth looping on tenor, alto or soprano saxophone, clarinet or flute.

    Key, tempo and metre were checked against published sheet music and
    multiple independent listings before anything was written; where those
    sources disagree, the note on the song says so and names the alternative.
    Bar-by-bar harmony is an independent practice arrangement in every case
    except Stand by Me, whose four-chord loop is documented everywhere.
    """
    return [
        _s("Sir Duke", "Stevie Wonder", "Soul", "B", {
            "Intro Horns": ["B", "B", "G#m7", "G#m7", "C#m7", "C#m7", "F#7", "F#7"],
            "Verse": ["B", "B", "G#m7", "C#m7", "F#7", "B", "G#m7", "F#7"],
            "Pre-Chorus": ["E", "E", "F#7", "F#7", "E", "F#7", "B", "B"],
            "Chorus": ["B", "E", "B", "E", "C#m7", "F#7", "B", "B"],
            "Horn Break": ["B", "A", "G#7", "C#m7", "F#7", "B", "F#7", "B"],
            "Solo": [
                "B", "B", "G#m7", "C#m7", "F#7", "B", "G#m7", "F#7",
                "B", "E", "B", "E", "C#m7", "F#7", "B", "B",
            ],
            "Out Horns": ["B", "E", "F#7", "B"],
        }, composer="Stevie Wonder",
          section_order=["Intro Horns", "Verse", "Pre-Chorus", "Chorus", "Horn Break", "Solo", "Out Horns"],
          chart_versions=_levels(
              beginner={
                  "Intro Horns": ["B", "B", "G#m", "G#m", "C#m", "C#m", "F#", "F#"],
                  "Verse": ["B", "B", "G#m", "C#m", "F#", "B", "G#m", "F#"],
                  "Pre-Chorus": ["E", "E", "F#", "F#", "E", "F#", "B", "B"],
                  "Chorus": ["B", "E", "B", "E", "C#m", "F#", "B", "B"],
                  "Horn Break": ["B", "A", "G#", "C#m", "F#", "B", "F#", "B"],
                  "Solo": [
                      "B", "B", "G#m", "C#m", "F#", "B", "G#m", "F#",
                      "B", "E", "B", "E", "C#m", "F#", "B", "B",
                  ],
                  "Out Horns": ["B", "E", "F#", "B"],
              },
              intermediate={
                  "Intro Horns": ["B", "B", "G#m7", "G#m7", "C#m7", "C#m7", "F#7", "F#7"],
                  "Verse": ["B", "B", "G#m7", "C#m7", "F#7", "B", "G#m7", "F#7"],
                  "Pre-Chorus": ["E", "E", "F#7", "F#7", "E", "F#7", "B", "B"],
                  "Chorus": ["B", "E", "B", "E", "C#m7", "F#7", "B", "B"],
                  "Horn Break": ["B", "A", "G#7", "C#m7", "F#7", "B", "F#7", "B"],
                  "Solo": [
                      "B", "B", "G#m7", "C#m7", "F#7", "B", "G#m7", "F#7",
                      "B", "E", "B", "E", "C#m7", "F#7", "B", "B",
                  ],
                  "Out Horns": ["B", "E", "F#7", "B"],
              },
              advanced={
                  "Intro Horns": ["Bmaj9", "B6", "G#m9", "G#m11", "C#m9", "C#m11", "F#13", "F#7#9"],
                  "Verse": ["Bmaj9", "B6", "G#m9", "C#m9", "F#13", "Bmaj9", "G#m9", "F#7#9"],
                  "Pre-Chorus": ["Emaj9", "E6", "F#13", "F#7#9", "Emaj9", "F#13", "Bmaj9", "B6"],
                  "Chorus": ["Bmaj9", "Emaj9", "Bmaj9", "Emaj9", "C#m9", "F#13", "Bmaj9", "B6"],
                  "Horn Break": ["Bmaj9", "Amaj9", "G#7#9", "C#m9", "F#13", "Bmaj9", "F#7#9", "B6"],
                  "Solo": [
                      "Bmaj9", "B6", "G#m9", "C#m9", "F#13", "Bmaj9", "G#m9", "F#7#9",
                      "Bmaj9", "Emaj9", "Bmaj9", "Emaj9", "C#m9", "F#13", "Bmaj9", "B6",
                  ],
                  "Out Horns": ["Bmaj9", "Emaj9", "F#13", "B6"],
              },
          ),
          lyric_cues={
              "Intro Horns": ["Horn section states the figure - count yourself in, the band is already moving"],
              "Verse": ["Vocal verse; horns answer at the end of each two-bar phrase"],
              "Pre-Chorus": ["Lift onto the IV chord before the hook lands"],
              "Chorus": ["Title hook, strong backbeat"],
              "Horn Break": ["The famous unison horn break sits here - practise articulation, not volume"],
              "Solo": ["16 bars over verse then chorus; B major is C# for tenor and G# for alto"],
              "Out Horns": ["Four-bar tag"],
          },
          extensions=_ext(
              additional_genres=["Funk", "Pop"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the original published key is **B major**, the metre "
                  "is **4/4**, and the tempo sits at about **104-108 BPM** across "
                  "published sheet music and independent listings; we take **108**. "
                  "Two automated analysers instead report G# minor, which is the "
                  "relative minor of the same key signature, not a different key. "
                  "**Ours:** every bar of harmony below, the section layout, the "
                  "16-bar solo chorus and the tier colours. The celebrated unison "
                  "horn line is **not** reproduced - the Horn Break is eight bars of "
                  "harmony to play over, not a transcription of the melody. B major "
                  "is a deliberately useful key here: it reads as C# major for tenor "
                  "and soprano and G# major for alto, which are the sharp keys most "
                  "players avoid."
              ),
              default_bpm=108,
              default_groove="Funk groove",
              time_signature="4/4",
              form="Intro / verse / pre-chorus / chorus / horn break / 16-bar solo (layout arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Soul", "Funk", "Motown", "Horn Section", "Stevie Wonder", "Saxophone Friendly"],
              groove_based=True,
          ),
        ),
        _s("Stand by Me", "Ben E. King", "Soul", "A", {
            "Intro": ["A", "A", "F#m", "F#m", "D", "E", "A", "A"],
            "Verse": ["A", "A", "F#m", "F#m", "D", "E", "A", "A"],
            "Chorus": ["A", "A", "F#m", "F#m", "D", "E", "A", "A"],
            "Solo": [
                "A", "A", "F#m", "F#m", "D", "E", "A", "A",
                "A", "A", "F#m", "F#m", "D", "E", "A", "A",
            ],
            "Outro": ["A", "F#m", "D", "E", "A"],
        }, composer="Ben E. King, Jerry Leiber & Mike Stoller",
          section_order=["Intro", "Verse", "Chorus", "Solo", "Outro"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["A", "A", "F#m", "F#m", "D", "E", "A", "A"],
                  "Verse": ["A", "A", "F#m", "F#m", "D", "E", "A", "A"],
                  "Chorus": ["A", "A", "F#m", "F#m", "D", "E", "A", "A"],
                  "Solo": [
                      "A", "A", "F#m", "F#m", "D", "E", "A", "A",
                      "A", "A", "F#m", "F#m", "D", "E", "A", "A",
                  ],
                  "Outro": ["A", "F#m", "D", "E", "A"],
              },
              intermediate={
                  "Intro": ["A", "A", "F#m7", "F#m7", "Dmaj7", "E7", "A", "A"],
                  "Verse": ["A", "A", "F#m7", "F#m7", "Dmaj7", "E7", "A", "A"],
                  "Chorus": ["A", "A", "F#m7", "F#m7", "Dmaj7", "E7", "A", "A"],
                  "Solo": [
                      "A", "A", "F#m7", "F#m7", "Dmaj7", "E7", "A", "A",
                      "A", "A", "F#m7", "F#m7", "Dmaj7", "E7", "A", "A",
                  ],
                  "Outro": ["A", "F#m7", "Dmaj7", "E7", "A"],
              },
              advanced={
                  "Intro": ["A6", "Aadd9", "F#m9", "F#m11", "Dmaj9", "E13", "A6", "Aadd9"],
                  "Verse": ["A6", "Aadd9", "F#m9", "F#m11", "Dmaj9", "E13", "A6", "Aadd9"],
                  "Chorus": ["A6", "Aadd9", "F#m9", "F#m11", "Dmaj9", "E13", "A6", "Aadd9"],
                  "Solo": [
                      "A6", "Aadd9", "F#m9", "F#m11", "Dmaj9", "E13", "A6", "Aadd9",
                      "A6", "Aadd9", "F#m9", "F#m11", "Dmaj9", "E7#9", "A6", "Aadd9",
                  ],
                  "Outro": ["A6", "F#m9", "Dmaj9", "E13", "A6"],
              },
          ),
          lyric_cues={
              "Intro": ["The bass states the eight-bar loop alone - learn it, it is the hook"],
              "Verse": ["Calm, low vocal; two bars per chord, no hurry"],
              "Chorus": ["Title phrase over the same eight bars"],
              "Solo": ["Two full passes - the slowest harmonic rhythm in this batch, ideal for long phrases"],
              "Outro": ["One chord per bar to close"],
          },
          extensions=_ext(
              additional_genres=["Pop"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced and high confidence:** the song sits in **A major** in "
                  "**4/4** at about **118 BPM**, and the whole tune runs on one "
                  "eight-bar loop of **A - F# minor - D - E**, two bars each except "
                  "the D and E which take one bar apiece. This is the so-called "
                  "'50s progression - a common chord sequence, not anyone's "
                  "property - and it is documented identically across published "
                  "sheet music, chord databases and analyses. **Ours:** the "
                  "intro/verse/chorus/solo/outro layout, the 16-bar solo, and the "
                  "seventh and ninth colours on the Intermediate and Advanced "
                  "tiers. No melody or lyric is reproduced."
              ),
              default_bpm=118,
              default_groove="Pop groove",
              time_signature="4/4",
              form="One repeating 8-bar loop; 16-bar solo (layout arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Soul", "Doo-Wop", "50s Progression", "Beginner Friendly", "Saxophone Friendly"],
              groove_based=True,
          ),
        ),
        _s("My Girl", "The Temptations", "Soul", "C", {
            "Intro Riff": ["C", "C", "F", "F"],
            "Verse": ["C", "C", "F", "F", "C", "C", "F", "F"],
            "Chorus": ["C", "C", "F", "F", "C", "F", "C", "C"],
            "Bridge": ["Dm", "G", "C", "C", "Dm", "G", "F", "G"],
            "Solo": [
                "C", "C", "F", "F", "C", "C", "F", "F",
                "C", "C", "F", "F", "C", "F", "C", "C",
            ],
            "Outro": ["C", "F", "C", "F"],
        }, composer="Smokey Robinson & Ronald White",
          section_order=["Intro Riff", "Verse", "Chorus", "Bridge", "Solo", "Outro"],
          chart_versions=_levels(
              beginner={
                  "Intro Riff": ["C", "C", "F", "F"],
                  "Verse": ["C", "C", "F", "F", "C", "C", "F", "F"],
                  "Chorus": ["C", "C", "F", "F", "C", "F", "C", "C"],
                  "Bridge": ["Dm", "G", "C", "C", "Dm", "G", "F", "G"],
                  "Solo": [
                      "C", "C", "F", "F", "C", "C", "F", "F",
                      "C", "C", "F", "F", "C", "F", "C", "C",
                  ],
                  "Outro": ["C", "F", "C", "F"],
              },
              intermediate={
                  "Intro Riff": ["C6", "C6", "F6", "F6"],
                  "Verse": ["C6", "C6", "F6", "F6", "C6", "C6", "F6", "F6"],
                  "Chorus": ["C6", "C6", "Fmaj7", "Fmaj7", "C6", "Fmaj7", "C6", "C6"],
                  "Bridge": ["Dm7", "G7", "C6", "C6", "Dm7", "G7", "Fmaj7", "G7"],
                  "Solo": [
                      "C6", "C6", "F6", "F6", "C6", "C6", "F6", "F6",
                      "C6", "C6", "Fmaj7", "Fmaj7", "C6", "Fmaj7", "C6", "C6",
                  ],
                  "Outro": ["C6", "Fmaj7", "C6", "F6"],
              },
              advanced={
                  "Intro Riff": ["Cmaj9", "Cadd9", "Fmaj9", "F6"],
                  "Verse": ["Cmaj9", "Cadd9", "Fmaj9", "F6", "Cmaj9", "Cadd9", "Fmaj9", "F6"],
                  "Chorus": ["Cmaj9", "Cadd9", "Fmaj9", "Fmaj9", "Cmaj9", "Fmaj9", "Cmaj9", "Cadd9"],
                  "Bridge": ["Dm9", "G13", "Cmaj9", "Cadd9", "Dm9", "G13", "Fmaj9", "G7#9"],
                  "Solo": [
                      "Cmaj9", "Cadd9", "Fmaj9", "F6", "Cmaj9", "Cadd9", "Fmaj9", "F6",
                      "Cmaj9", "Cadd9", "Fmaj9", "Fmaj9", "Cmaj9", "Fmaj9", "Cmaj9", "Cadd9",
                  ],
                  "Outro": ["Cmaj9", "Fmaj9", "Cmaj9", "F6"],
              },
          ),
          lyric_cues={
              "Intro Riff": ["Guitar states the four-bar figure; the band enters on the second C"],
              "Verse": ["Lead vocal, two bars per chord - a one-chord-pair tune, so phrasing is everything"],
              "Chorus": ["Title hook with the group answering"],
              "Bridge": ["The only section that leaves the C-to-F rock; takes the ii and V"],
              "Solo": ["16 bars over verse then chorus - deliberately plain changes, so play melodically"],
              "Outro": ["Riff tag and fade"],
          },
          extensions=_ext(
              additional_genres=["Pop"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** **C major**, **4/4**, about **104-105 BPM**, and a "
                  "harmonic vocabulary of **C, F, D minor and G** - all four agree "
                  "across published listings and chord databases. **Ours:** the "
                  "bar-by-bar placement, the layout, the bridge, the 16-bar solo and "
                  "the tier colours. **Deliberately omitted:** the recording's "
                  "late-song key change upward is widely remembered but we could "
                  "not confirm it in a citable source, so this chart stays in C "
                  "rather than assert a modulation we cannot evidence. The famous "
                  "guitar figure and string line are not reproduced; the Intro Riff "
                  "is four bars of harmony to play over."
              ),
              default_bpm=105,
              default_groove="Pop groove",
              time_signature="4/4",
              form="Intro / verse / chorus / bridge / 16-bar solo (layout arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Soul", "Motown", "Beginner Friendly", "Flute Friendly", "Clarinet Friendly"],
              groove_based=True,
          ),
        ),
        _s("Smooth Operator", "Sade", "Soul", "Am", {
            "Intro": ["Am7", "Am7", "Dm7", "Dm7"],
            "Verse": ["Am7", "Am7", "Dm7", "Dm7", "Am7", "Am7", "Bm7b5", "E7"],
            "Chorus": ["Fmaj7", "Em7", "Dm7", "E7", "Fmaj7", "Em7", "Am7", "Am7"],
            "Interlude": ["Cmaj7", "Bm7b5", "E7", "Am7"],
            "Solo": [
                "Am7", "Am7", "Dm7", "Dm7", "Am7", "Am7", "Bm7b5", "E7",
                "Fmaj7", "Em7", "Dm7", "E7", "Fmaj7", "Em7", "Am7", "Am7",
            ],
            "Outro Vamp": ["Am7", "Dm7", "Am7", "Dm7"],
        }, composer="Sade Adu & Ray St. John",
          section_order=["Intro", "Verse", "Chorus", "Interlude", "Solo", "Outro Vamp"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["Am", "Am", "Dm", "Dm"],
                  "Verse": ["Am", "Am", "Dm", "Dm", "Am", "Am", "Bdim", "E"],
                  "Chorus": ["F", "Em", "Dm", "E", "F", "Em", "Am", "Am"],
                  "Interlude": ["C", "Bdim", "E", "Am"],
                  "Solo": [
                      "Am", "Am", "Dm", "Dm", "Am", "Am", "Bdim", "E",
                      "F", "Em", "Dm", "E", "F", "Em", "Am", "Am",
                  ],
                  "Outro Vamp": ["Am", "Dm", "Am", "Dm"],
              },
              intermediate={
                  "Intro": ["Am7", "Am7", "Dm7", "Dm7"],
                  "Verse": ["Am7", "Am7", "Dm7", "Dm7", "Am7", "Am7", "Bm7b5", "E7"],
                  "Chorus": ["Fmaj7", "Em7", "Dm7", "E7", "Fmaj7", "Em7", "Am7", "Am7"],
                  "Interlude": ["Cmaj7", "Bm7b5", "E7", "Am7"],
                  "Solo": [
                      "Am7", "Am7", "Dm7", "Dm7", "Am7", "Am7", "Bm7b5", "E7",
                      "Fmaj7", "Em7", "Dm7", "E7", "Fmaj7", "Em7", "Am7", "Am7",
                  ],
                  "Outro Vamp": ["Am7", "Dm7", "Am7", "Dm7"],
              },
              advanced={
                  "Intro": ["Am9", "Am11", "Dm9", "Dm11"],
                  "Verse": ["Am9", "Am11", "Dm9", "Dm11", "Am9", "Am11", "Bm7b5", "E7b9"],
                  "Chorus": ["Fmaj9", "Em9", "Dm9", "E7b9", "Fmaj9", "Em9", "Am9", "Am11"],
                  "Interlude": ["Cmaj9", "Bm7b5", "E7b13", "Am9"],
                  "Solo": [
                      "Am9", "Am11", "Dm9", "Dm11", "Am9", "Am11", "Bm7b5", "E7b9",
                      "Fmaj9", "Em9", "Dm9", "E7b9", "Fmaj9", "Em9", "Am9", "Am11",
                  ],
                  "Outro Vamp": ["Am9", "Dm9", "Am11", "Dm11"],
              },
          ),
          lyric_cues={
              "Intro": ["Bass and hi-hat set the groove - unhurried, behind the beat"],
              "Verse": ["Low, conversational vocal; the half-diminished in bar 7 is the turn"],
              "Chorus": ["Title hook; the descent from the IV is the whole character of the song"],
              "Interlude": ["Four bars that set up the solo"],
              "Solo": ["16 bars - the sax feature on this record; stay inside A minor and breathe"],
              "Outro Vamp": ["Two-chord fade"],
          },
          extensions=_ext(
              additional_genres=["Pop", "Jazz"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the tempo is agreed at about **119 BPM** in **4/4** "
                  "across several independent listings. **The key is disputed in the "
                  "sources:** published sheet music and two listings give **A "
                  "minor**, which is what this chart uses, while one backing-track "
                  "publisher gives **D minor**. We chose A minor on the weight of "
                  "the published edition and flag the disagreement rather than hide "
                  "it; transpose down a fourth if you prefer the other reading. "
                  "**Ours:** every bar of harmony, the layout, the 16-bar solo and "
                  "the tier colours. **Groove note:** the record's feel is a "
                  "latin-inflected smooth soul that the engine has no exact grammar "
                  "for, so this song is set to **Bossa nova**, the nearest supported "
                  "feel - a Funk groove would be far wronger. Flagged to the Backing "
                  "owner as a gap."
              ),
              default_bpm=119,
              default_groove="Bossa nova",
              time_signature="4/4",
              form="Intro / verse / chorus / interlude / 16-bar solo (layout arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Soul", "Smooth Jazz", "Saxophone Friendly", "Sade", "Latin Feel"],
              groove_based=True,
          ),
        ),
        _s("I Will Always Love You", "Whitney Houston", "Pop", "A", {
            "Opening Verse": ["A", "A", "E", "E", "F#m", "F#m", "D", "A"],
            "Verse": ["A", "E", "F#m", "D", "A", "E", "D", "A"],
            "Chorus": ["D", "A", "E", "A", "D", "A", "E", "E"],
            "Sax Interlude": ["D", "A", "E", "A", "D", "A", "E", "E"],
            "Big Chorus": ["D", "A", "E", "A", "D", "A", "E", "A"],
            "Outro": ["D", "A", "E", "A"],
        }, composer="Dolly Parton",
          section_order=["Opening Verse", "Verse", "Chorus", "Sax Interlude", "Big Chorus", "Outro"],
          chart_versions=_levels(
              beginner={
                  "Opening Verse": ["A", "A", "E", "E", "F#m", "F#m", "D", "A"],
                  "Verse": ["A", "E", "F#m", "D", "A", "E", "D", "A"],
                  "Chorus": ["D", "A", "E", "A", "D", "A", "E", "E"],
                  "Sax Interlude": ["D", "A", "E", "A", "D", "A", "E", "E"],
                  "Big Chorus": ["D", "A", "E", "A", "D", "A", "E", "A"],
                  "Outro": ["D", "A", "E", "A"],
              },
              intermediate={
                  "Opening Verse": ["A", "A", "E", "E", "F#m7", "F#m7", "Dmaj7", "A"],
                  "Verse": ["A", "E", "F#m7", "Dmaj7", "A", "E", "Dmaj7", "A"],
                  "Chorus": ["Dmaj7", "A", "E7", "A", "Dmaj7", "A", "E7", "E7"],
                  "Sax Interlude": ["Dmaj7", "A", "E7", "A", "Dmaj7", "A", "E7", "E7"],
                  "Big Chorus": ["Dmaj7", "A", "E7", "A", "Dmaj7", "A", "E7", "A"],
                  "Outro": ["Dmaj7", "A", "E7", "A"],
              },
              advanced={
                  "Opening Verse": ["Amaj9", "A6", "E13", "Esus4", "F#m9", "F#m11", "Dmaj9", "Amaj9"],
                  "Verse": ["Amaj9", "E13", "F#m9", "Dmaj9", "Amaj9", "E13", "Dmaj9", "A6"],
                  "Chorus": ["Dmaj9", "Amaj9", "E13", "A6", "Dmaj9", "Amaj9", "E7#9", "E13"],
                  "Sax Interlude": ["Dmaj9", "Amaj9", "E13", "A6", "Dmaj9", "Amaj9", "E7#9", "E13"],
                  "Big Chorus": ["Dmaj9", "Amaj9", "E13", "A6", "Dmaj9", "Amaj9", "E13", "Amaj9"],
                  "Outro": ["Dmaj9", "Amaj9", "E13", "Amaj9"],
              },
          ),
          lyric_cues={
              "Opening Verse": ["Unaccompanied on the record - practise it with no backing first"],
              "Verse": ["Band enters quietly; one chord per bar"],
              "Chorus": ["The title line; do not push the tempo"],
              "Sax Interlude": ["The instrumental feature - eight bars over the chorus harmony"],
              "Big Chorus": ["Full arrangement; same harmony, more weight"],
              "Outro": ["Four bars to finish"],
          },
          extensions=_ext(
              additional_genres=["Soul"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the 1992 recording sits in **A major** in **4/4** at "
                  "about **67 BPM**; beat-trackers that report roughly 135 are "
                  "reading the same pulse doubled. The song was written by **Dolly "
                  "Parton**, whose 1973 original is a different arrangement "
                  "entirely. **Ours:** every bar of harmony, the layout, the "
                  "unaccompanied opening section, the eight-bar sax interlude and "
                  "the tier colours. **Deliberately omitted:** the recording's "
                  "final-chorus key lift is often described but we found no citable "
                  "source for it, so the chart stays in A throughout. The famous "
                  "saxophone solo is not reproduced - the Sax Interlude is the "
                  "harmony under it."
              ),
              default_bpm=67,
              default_groove="Ballad",
              time_signature="4/4",
              form="A cappella verse / verse / chorus / sax interlude / big chorus (layout arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Pop", "Soul", "Ballad", "Saxophone Friendly", "Flute Friendly", "Dolly Parton"],
              groove_based=True,
          ),
        ),
        _s("Human Nature", "Michael Jackson", "Pop", "D", {
            "Intro Vamp": ["D", "A", "Bm", "G"],
            "Verse": ["D", "A", "Bm", "G", "D", "A", "Bm", "G"],
            "Pre-Chorus": ["Em7", "A", "D", "D", "Em7", "A", "Bm", "A"],
            "Chorus": ["G", "A", "D", "Bm", "G", "A", "D", "D"],
            "Solo": [
                "D", "A", "Bm", "G", "D", "A", "Bm", "G",
                "G", "A", "D", "Bm", "G", "A", "D", "D",
            ],
            "Outro Vamp": ["D", "A", "Bm", "G"],
        }, composer="Steve Porcaro & John Bettis",
          section_order=["Intro Vamp", "Verse", "Pre-Chorus", "Chorus", "Solo", "Outro Vamp"],
          chart_versions=_levels(
              beginner={
                  "Intro Vamp": ["D", "A", "Bm", "G"],
                  "Verse": ["D", "A", "Bm", "G", "D", "A", "Bm", "G"],
                  "Pre-Chorus": ["Em", "A", "D", "D", "Em", "A", "Bm", "A"],
                  "Chorus": ["G", "A", "D", "Bm", "G", "A", "D", "D"],
                  "Solo": [
                      "D", "A", "Bm", "G", "D", "A", "Bm", "G",
                      "G", "A", "D", "Bm", "G", "A", "D", "D",
                  ],
                  "Outro Vamp": ["D", "A", "Bm", "G"],
              },
              intermediate={
                  "Intro Vamp": ["Dmaj7", "A", "Bm7", "Gmaj7"],
                  "Verse": ["Dmaj7", "A", "Bm7", "Gmaj7", "Dmaj7", "A", "Bm7", "Gmaj7"],
                  "Pre-Chorus": ["Em7", "A", "Dmaj7", "Dmaj7", "Em7", "A", "Bm7", "A"],
                  "Chorus": ["Gmaj7", "A", "Dmaj7", "Bm7", "Gmaj7", "A", "Dmaj7", "Dmaj7"],
                  "Solo": [
                      "Dmaj7", "A", "Bm7", "Gmaj7", "Dmaj7", "A", "Bm7", "Gmaj7",
                      "Gmaj7", "A", "Dmaj7", "Bm7", "Gmaj7", "A", "Dmaj7", "Dmaj7",
                  ],
                  "Outro Vamp": ["Dmaj7", "A", "Bm7", "Gmaj7"],
              },
              advanced={
                  "Intro Vamp": ["Dmaj9", "A13", "Bm9", "Gmaj9"],
                  "Verse": ["Dmaj9", "A13", "Bm9", "Gmaj9", "Dmaj9", "A13", "Bm11", "Gmaj9"],
                  "Pre-Chorus": ["Em9", "A13", "Dmaj9", "D6", "Em9", "A13", "Bm9", "A13"],
                  "Chorus": ["Gmaj9", "A13", "Dmaj9", "Bm9", "Gmaj9", "A13", "Dmaj9", "D6"],
                  "Solo": [
                      "Dmaj9", "A13", "Bm9", "Gmaj9", "Dmaj9", "A13", "Bm11", "Gmaj9",
                      "Gmaj9", "A13", "Dmaj9", "Bm9", "Gmaj9", "A13", "Dmaj9", "D6",
                  ],
                  "Outro Vamp": ["Dmaj9", "A13", "Bm9", "Gmaj9"],
              },
          ),
          lyric_cues={
              "Intro Vamp": ["Four-bar vamp; one chord per bar from the first beat"],
              "Verse": ["Soft, close vocal - the fastest harmonic rhythm in this batch"],
              "Pre-Chorus": ["Steps up through the ii before the hook"],
              "Chorus": ["Title hook; the IV-V-I is the lift"],
              "Solo": ["16 bars over verse then chorus - the reason instrumentalists took this song up"],
              "Outro Vamp": ["Vamp and fade"],
          },
          extensions=_ext(
              additional_genres=["Soul"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the original published key is **D major**, the metre "
                  "**4/4**, and the tempo about **92-93 BPM**; chord analyses of the "
                  "record describe a **I - V - vi - IV** core, which in D is "
                  "**D - A - B minor - G** and is what the vamp and verse use here. "
                  "One automated analyser reports A minor, an outlier. **Ours:** the "
                  "bar-by-bar placement, the pre-chorus and chorus harmony, the "
                  "layout, the 16-bar solo and the tier colours. No melody or lyric "
                  "is reproduced. The song has become standard instrumental "
                  "repertoire, which is why it gets a full solo chorus here."
              ),
              default_bpm=92,
              default_groove="Pop groove",
              time_signature="4/4",
              form="Vamp / verse / pre-chorus / chorus / 16-bar solo (layout arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Pop", "Soul", "Saxophone Friendly", "Flute Friendly", "Michael Jackson", "Thriller"],
              groove_based=True,
          ),
        ),
        _s("Un-Break My Heart", "Toni Braxton", "Pop", "Bm", {
            "Intro": ["Bm", "Bm", "G", "A"],
            "Verse": ["Bm", "F#m", "G", "A", "Bm", "F#m", "G", "A"],
            "Pre-Chorus": ["G", "A", "Bm", "Bm", "G", "A", "F#7", "F#7"],
            "Chorus": ["Em", "F#7", "Bm", "Bm", "G", "A", "D", "F#7"],
            "Solo": [
                "Bm", "F#m", "G", "A", "Bm", "F#m", "G", "A",
                "Em", "F#7", "Bm", "Bm", "G", "A", "D", "F#7",
            ],
            "Outro": ["Bm", "G", "A", "Bm"],
        }, composer="Diane Warren",
          section_order=["Intro", "Verse", "Pre-Chorus", "Chorus", "Solo", "Outro"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["Bm", "Bm", "G", "A"],
                  "Verse": ["Bm", "F#m", "G", "A", "Bm", "F#m", "G", "A"],
                  "Pre-Chorus": ["G", "A", "Bm", "Bm", "G", "A", "F#", "F#"],
                  "Chorus": ["Em", "F#", "Bm", "Bm", "G", "A", "D", "F#"],
                  "Solo": [
                      "Bm", "F#m", "G", "A", "Bm", "F#m", "G", "A",
                      "Em", "F#", "Bm", "Bm", "G", "A", "D", "F#",
                  ],
                  "Outro": ["Bm", "G", "A", "Bm"],
              },
              intermediate={
                  "Intro": ["Bm7", "Bm7", "Gmaj7", "A"],
                  "Verse": ["Bm7", "F#m7", "Gmaj7", "A", "Bm7", "F#m7", "Gmaj7", "A"],
                  "Pre-Chorus": ["Gmaj7", "A", "Bm7", "Bm7", "Gmaj7", "A", "F#7", "F#7"],
                  "Chorus": ["Em7", "F#7", "Bm7", "Bm7", "Gmaj7", "A", "Dmaj7", "F#7"],
                  "Solo": [
                      "Bm7", "F#m7", "Gmaj7", "A", "Bm7", "F#m7", "Gmaj7", "A",
                      "Em7", "F#7", "Bm7", "Bm7", "Gmaj7", "A", "Dmaj7", "F#7",
                  ],
                  "Outro": ["Bm7", "Gmaj7", "A", "Bm7"],
              },
              advanced={
                  "Intro": ["Bm9", "Bm11", "Gmaj9", "A13"],
                  "Verse": ["Bm9", "F#m9", "Gmaj9", "A13", "Bm9", "F#m11", "Gmaj9", "A13"],
                  "Pre-Chorus": ["Gmaj9", "A13", "Bm9", "Bm11", "Gmaj9", "A13", "F#7b9", "F#7#9"],
                  "Chorus": ["Em9", "F#7b9", "Bm9", "Bm11", "Gmaj9", "A13", "Dmaj9", "F#7b13"],
                  "Solo": [
                      "Bm9", "F#m9", "Gmaj9", "A13", "Bm9", "F#m11", "Gmaj9", "A13",
                      "Em9", "F#7b9", "Bm9", "Bm11", "Gmaj9", "A13", "Dmaj9", "F#7b13",
                  ],
                  "Outro": ["Bm9", "Gmaj9", "A13", "Bm9"],
              },
          ),
          lyric_cues={
              "Intro": ["Sparse four bars before the first vocal"],
              "Verse": ["Low and controlled; i - v - VI - VII in B minor, one chord per bar"],
              "Pre-Chorus": ["Builds onto the dominant - the F#7 is the only borrowed chord"],
              "Chorus": ["Full arrangement; the D major in bar 7 is the window of light"],
              "Solo": ["16 bars over verse then chorus; a good minor-key ballad vehicle"],
              "Outro": ["Four bars to close"],
          },
          extensions=_ext(
              additional_genres=["Soul"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Sourced:** the published sheet music gives **B minor**, and the "
                  "notated pulse is agreed at about **110 BPM** in **4/4**; the "
                  "'55 BPM' figures in DJ databases are the same pulse read in half "
                  "time. Automated key readings disagree (D major, A minor, F "
                  "major), so the published edition is what this chart follows. "
                  "**Ours:** every bar of harmony, the layout, the 16-bar solo and "
                  "the tier colours. **Feel limitation:** the record is heard in "
                  "half time against that 110 pulse, and the engine's Ballad groove "
                  "plays the written pulse - halve the tempo to about 55 if you want "
                  "the recorded feel. Written by **Diane Warren**; no melody or "
                  "lyric is reproduced."
              ),
              default_bpm=110,
              default_groove="Ballad",
              time_signature="4/4",
              form="Intro / verse / pre-chorus / chorus / 16-bar solo (layout arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              repertoire_tags=["Pop", "Soul", "Ballad", "Minor Key", "Saxophone Friendly", "Diane Warren"],
              groove_based=True,
          ),
        ),
    ]


'''

A3_ANCHOR = "def curated_song_records() -> list[dict[str, Any]]:"

A4_OLD = """        *_funk_expansion_songs(),
        *_jewish_catalog_songs(),"""
A4_NEW = """        *_funk_expansion_songs(),
        *_soul_pop_expansion_songs(),
        *_jewish_catalog_songs(),"""

for name, old in (("A1", A1_OLD), ("A2", A2_OLD), ("A4", A4_OLD)):
    if body.count(old) != 1:
        raise SystemExit(f"{name}: expected exactly 1 match, found {body.count(old)}")
if body.count(A3_ANCHOR) != 1:
    raise SystemExit(f"A3: expected exactly 1 match, found {body.count(A3_ANCHOR)}")
if "_soul_pop_expansion_songs" in body:
    raise SystemExit("already patched")

body = body.replace(A1_OLD, A1_NEW)
body = body.replace(A2_OLD, A2_NEW)
body = body.replace(A3_ANCHOR, HELPER + A3_ANCHOR)
body = body.replace(A4_OLD, A4_NEW)

TARGET.write_text(body.replace("\n", EOL) if EOL == "\r\n" else body, encoding="utf-8")
print("patched", TARGET)
