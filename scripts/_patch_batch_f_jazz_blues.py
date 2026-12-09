# -*- coding: utf-8 -*-
"""Batch F: nine jazz blues that are nine different tunes.

The brief's hard requirement: do not give all nine the same generic 12-bar
progression, and preserve each composition's distinctive harmonic identity.
That is possible because these nine really are different - the Bird blues
descending ii-V chain, Freddie Freeloader's Ab7 in place of a turnaround,
Equinox's minor blues, Au Privave's extra ii-V in bar 11, Billie's Bounce's
bare VI7 in bar 8 - and the charts below keep those differences rather than
flattening them into one grid.

Two-chords-per-bar cells use the engine's existing subdivision token
("Am7|D7"), so a bebop turnaround plays as two half-bar chords instead of
being rounded to one.

Bags' Groove is deliberately absent; the brief says not to add it.

Writes nothing until every anchor has matched.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "song_catalog" / "curated_songs.py"

src = TARGET.read_text(encoding="utf-8")
EOL = "\r\n" if "\r\n" in src else "\n"
body = src.replace("\r\n", "\n")

HELPER = '''def _jazz_blues_expansion_songs() -> list[dict[str, Any]]:
    """Batch F: nine jazz blues, each with its own harmony.

    All nine are twelve bars long. Nothing else about them is shared. Reading
    the Intermediate tier down the list you get: the plainest possible blues
    (C Jam Blues), the archetypal bebop F blues (Now's the Time), the same key
    with a bare VI7 in bar 8 (Billie's Bounce), the same key again with an
    extra ii-V in bar 11 (Au Privave), the descending ii-V chain that is the
    Bird blues (Blues for Alice), a medium Bb blues with a minor iv in bar 6
    (Blue Monk), a bright Bb blues without it (Straight, No Chaser), a Bb
    blues whose eleventh bar is Ab7 instead of a turnaround (Freddie
    Freeloader), and a slow minor blues (Equinox).

    Nine distinct tempos from 64 to 200 BPM, split across two supported
    grooves - Jazz swing for the bebop heads, Blues groove for the three that
    sit on a blues feel rather than a bebop one.

    The Advanced tier adds substitutions; it never removes a tune's
    identifying harmony. Freddie Freeloader's Ab7 is still Ab7 at Advanced,
    and the Bird blues chain survives all three tiers - at Beginner each ii-V
    is reduced to its V so that one bar holds one chord, which keeps the
    chain audible instead of deleting it.
    """
    swing_tags = ["Jazz Blues", "Bebop", "12-Bar", "Saxophone Friendly"]

    def blues(
        title: str,
        artist: str,
        key: str,
        *,
        composer: str,
        bpm: int,
        groove: str,
        beginner: list[str],
        intermediate: list[str],
        advanced: list[str],
        identity: str,
        notes: str,
        tags: list[str] | None = None,
        head_cue: str,
        solo_cue: str,
    ) -> dict[str, Any]:
        """One 12-bar blues as head / 24-bar solo / out head."""
        for name, grid in (("beginner", beginner), ("intermediate", intermediate), ("advanced", advanced)):
            if len(grid) != 12:
                raise ValueError(f"{title}/{name}: {len(grid)} bars, expected 12")

        def layout(grid: list[str]) -> dict[str, list[str]]:
            return {
                "Head": list(grid),
                "Solo": list(grid) + list(grid),
                "Out Head": list(grid),
            }

        return _s(title, artist, "Jazz", key, layout(intermediate),
                  composer=composer,
                  section_order=["Head", "Solo", "Out Head"],
                  chart_versions=_levels(
                      beginner=layout(beginner),
                      intermediate=layout(intermediate),
                      advanced=layout(advanced),
                  ),
                  lyric_cues={
                      "Head": [head_cue],
                      "Solo": [solo_cue],
                      "Out Head": ["Head returns to finish"],
                  },
                  extensions=_ext(
                      additional_genres=["Blues"],
                      arrangement_notes=notes,
                      default_bpm=bpm,
                      default_groove=groove,
                      time_signature="4/4",
                      form="12-bar blues; 24-bar (two-chorus) solo. " + identity,
                      full_form_levels=["Beginner", "Intermediate", "Advanced"],
                      repertoire_tags=list(tags or swing_tags),
                      groove_based=True,
                  ),
        )

    return [
        blues(
            "C Jam Blues", "Duke Ellington", "C",
            composer="Duke Ellington (also credited to Barney Bigard)",
            bpm=168, groove="Jazz swing",
            beginner=["C", "C", "C", "C", "F", "F", "C", "C", "G", "F", "C", "G"],
            intermediate=["C7", "C7", "C7", "C7", "F7", "F7", "C7", "C7", "G7", "F7", "C7", "G7"],
            advanced=["C13", "C13", "C13", "Gm7|C7#9", "F9", "F9", "C13", "A7b9",
                      "Dm9", "G13", "C13", "Dm7|G13"],
            identity="The plainest blues in the batch - that plainness is the tune.",
            tags=["Jazz Blues", "Riff Blues", "12-Bar", "Beginner Friendly", "Saxophone Friendly"],
            head_cue="A riff head on two notes - the whole tune is rhythm, so play it with the ride cymbal",
            solo_cue="Two choruses of a plain C blues; nothing to decode, everything to phrase",
            notes=(
                "**A practice arrangement, not a transcription.** "
                "**Sourced and high confidence:** the tune is a **12-bar blues in "
                "C**, in **4/4**, and the harmony is the unadorned I-IV-V blues "
                "that every published edition shows. **Ours:** the practice tempo "
                "of **168 BPM** (these tunes are played across a very wide range, "
                "so no tempo here is a sourced fact), the head/solo/out-head "
                "layout, the 24-bar solo and the Advanced substitutions - the "
                "ii-V in bar 4, the III7 in bar 8 and the ii-V turnaround in bars "
                "9-12. **Kept deliberately plain at Beginner and Intermediate:** "
                "this is the one tune in the batch whose identity is its "
                "simplicity, so the lower tiers are not dressed up. The melody is "
                "not reproduced."
            ),
        ),
        blues(
            "Now's the Time", "Charlie Parker", "F",
            composer="Charlie Parker",
            bpm=144, groove="Jazz swing",
            beginner=["F", "Bb", "F", "F", "Bb", "Bb", "F", "F", "Gm", "C", "F", "C"],
            intermediate=["F7", "Bb7", "F7", "F7", "Bb7", "Bb7", "F7", "F7",
                          "Gm7", "C7", "F7", "Gm7|C7"],
            advanced=["F13", "Bb9", "F13", "Cm7|F7#9", "Bb9", "Bb9", "F13", "A7b9",
                      "Gm9", "C13", "F13", "Gm7|C7#9"],
            identity="The archetypal bebop F blues: no chromatic detours, just the ii-V turnaround.",
            head_cue="Blues-riff head; the figure answers itself every two bars",
            solo_cue="Two choruses - the reference F blues, and the one to learn first",
            notes=(
                "**A practice arrangement, not a transcription.** "
                "**Sourced and high confidence:** a **12-bar blues in F**, "
                "**4/4**, with the standard bebop reading - **F7 / Bb7 / F7 / F7 / "
                "Bb7 / Bb7 / F7 / F7 / Gm7 / C7 / F7 / ii-V** - as published "
                "editions show it. **Ours:** the practice tempo of **144 BPM**, "
                "the layout, the 24-bar solo and the Advanced colours (the bar-4 "
                "ii-V into Bb7 and the III7 in bar 8). This tune is kept "
                "deliberately free of the chromatic bar-8 and bar-11 motion that "
                "makes Billie's Bounce and Au Privave distinct, because that is "
                "the actual difference between them. The melody is not reproduced."
            ),
        ),
        blues(
            "Billie's Bounce", "Charlie Parker", "F",
            composer="Charlie Parker",
            bpm=176, groove="Jazz swing",
            beginner=["F", "Bb", "F", "F", "Bb", "Bb", "F", "D", "Gm", "C", "F", "C"],
            intermediate=["F7", "Bb7", "F7", "F7", "Bb7", "Bb7", "F7", "D7",
                          "Gm7", "C7", "F7|D7", "Gm7|C7"],
            advanced=["F13", "Bb9", "F13", "F7#9", "Bb9", "Bdim7", "F13", "D7b9",
                      "Gm9", "C13", "F13|D7b9", "Gm7|C7#9"],
            identity="Its own: a bare VI7 in bar 8 and F7-D7 in bar 11.",
            head_cue="Long-lined bebop head over a blues - the head is the hard part, not the changes",
            solo_cue="Two choruses; the D7 in bar 8 wants a B natural, which is what marks this tune",
            notes=(
                "**A practice arrangement, not a transcription.** "
                "**Sourced and high confidence:** a **12-bar blues in F**, "
                "**4/4**, whose identifying features are the **bare D7 (VI7) in "
                "bar 8** rather than a ii-V, and **F7 to D7 across bar 11** into "
                "the Gm7-C7 turnaround. Both are consistent across published "
                "editions and are what distinguish this head from Now's the Time, "
                "which is otherwise the same key and form. **Ours:** the practice "
                "tempo of **176 BPM**, the layout, the 24-bar solo and the "
                "Advanced colours - the #IV diminished in bar 6 is an "
                "interpretive addition, not part of the tune. The melody is not "
                "reproduced."
            ),
        ),
        blues(
            "Au Privave", "Charlie Parker", "F",
            composer="Charlie Parker",
            bpm=184, groove="Jazz swing",
            beginner=["F", "Bb", "F", "F", "Bb", "Bb", "F", "D", "Gm", "C", "D", "C"],
            intermediate=["F7", "Bb7", "F7", "Cm7|F7", "Bb7", "Bb7", "F7", "Am7|D7",
                          "Gm7", "C7", "Am7|D7", "Gm7|C7"],
            advanced=["F13", "Bb9", "F13", "Cm7|F7#9", "Bb9", "Bb9", "F13", "Am7|D7b9",
                      "Gm9", "C13", "Am7|D7b9", "Gm7|C7#9"],
            identity="Its own: ii-V into bar 5, and a second ii-V in bar 11 where most blues sit still.",
            head_cue="Compact bebop head; the pickup lands on the and of four",
            solo_cue="Two choruses - more ii-V motion than any other blues here except Blues for Alice",
            notes=(
                "**A practice arrangement, not a transcription.** "
                "**Sourced and high confidence:** a **12-bar blues in F**, "
                "**4/4**, identified by **Cm7-F7 in bar 4** setting up the IV, "
                "**Am7-D7 in bar 8**, and **a second Am7-D7 in bar 11** before "
                "the Gm7-C7 turnaround. That bar-11 ii-V is the feature that "
                "separates this tune from Billie's Bounce, and published editions "
                "agree on it. **Ours:** the practice tempo of **184 BPM**, the "
                "layout, the 24-bar solo and the Advanced extensions. The melody "
                "is not reproduced."
            ),
        ),
        blues(
            "Blues for Alice", "Charlie Parker", "F",
            composer="Charlie Parker",
            bpm=200, groove="Jazz swing",
            beginner=["F", "A7", "G7", "F7", "Bb7", "Eb7", "D7", "Db7", "Gm", "C7", "F", "C7"],
            intermediate=["Fmaj7", "Em7b5|A7", "Dm7|G7", "Cm7|F7", "Bb7", "Bbm7|Eb7",
                          "Am7|D7", "Abm7|Db7", "Gm7", "C7", "Fmaj7", "Gm7|C7"],
            advanced=["Fmaj9", "Em7b5|A7b9", "Dm9|G13", "Cm9|F7#9", "Bb9", "Bbm7|Eb13",
                      "Am7|D7b9", "Abm7|Db13", "Gm9", "C13", "Fmaj9|D7b9", "Gm7|C7#9"],
            identity="The Bird blues: a major tonic and a descending chain of ii-Vs, two chords to the bar.",
            tags=["Jazz Blues", "Bird Blues", "Bebop", "12-Bar", "Advanced Harmony", "Saxophone Friendly"],
            head_cue="Fast eighth-note head - the changes move twice as often as any other blues here",
            solo_cue="Two choruses of descending ii-Vs; think in two-bar keys, not in F",
            notes=(
                "**A practice arrangement, not a transcription.** "
                "**Sourced and high confidence:** the so-called **Bird blues** - a "
                "**12-bar blues in F** that opens on a **major** tonic and "
                "descends through a chain of ii-V pairs: **Fmaj7 / Em7b5-A7 / "
                "Dm7-G7 / Cm7-F7 / Bb7 / Bbm7-Eb7 / Am7-D7 / Abm7-Db7 / Gm7 / C7 "
                "/ Fmaj7 / ii-V**. Published editions agree on this; it is the "
                "single most recognisable set of blues changes in the repertoire "
                "and the reason the tune exists as a study. **Ours:** the practice "
                "tempo of **200 BPM**, the layout, the 24-bar solo and the "
                "Advanced extensions. **A deliberate tier decision:** the "
                "Beginner grid keeps the chain and reduces each ii-V to its "
                "dominant (A7, G7, F7, Eb7, D7, Db7), one chord per bar - "
                "simplifying it to a plain F blues instead would have deleted the "
                "only thing that makes this tune itself. The melody is not "
                "reproduced."
            ),
        ),
        blues(
            "Blue Monk", "Thelonious Monk", "Bb",
            composer="Thelonious Monk",
            bpm=108, groove="Blues groove",
            beginner=["Bb", "Eb", "Bb", "Bb", "Eb", "Eb", "Bb", "G", "Cm", "F", "Bb", "F"],
            intermediate=["Bb7", "Eb7", "Bb7", "Bb7", "Eb7", "Ebm7", "Bb7", "G7",
                          "Cm7", "F7", "Bb7", "Cm7|F7"],
            advanced=["Bb13", "Eb9", "Bb13", "Fm7|Bb7#9", "Eb9", "Ebm7", "Bb13", "G7#9",
                      "Cm9", "F13", "Bb13|G7#9", "Cm7|F7#9"],
            identity="Its own: a minor iv in bar 6 and a VI7 in bar 8, at a walking tempo.",
            tags=["Jazz Blues", "Monk", "12-Bar", "Medium Swing", "Clarinet Friendly", "Saxophone Friendly"],
            head_cue="Chromatic triplet head taken at a walk - resist speeding up",
            solo_cue="Two choruses; the Ebm7 in bar 6 is the colour the tune is known for",
            notes=(
                "**A practice arrangement, not a transcription.** "
                "**Sourced and high confidence:** a **12-bar blues in Bb**, "
                "**4/4**, at a medium walking tempo. Published editions commonly "
                "show the **minor iv (Ebm7) in bar 6** and a **G7 (VI7) in bar "
                "8**, and both are kept here - they are what separate this tune "
                "from Straight, No Chaser, which is the same key and form. "
                "**Ours:** the practice tempo of **108 BPM**, the layout, the "
                "24-bar solo and the Advanced colours. **Groove note:** set to "
                "**Blues groove** rather than Jazz swing because the tune sits on "
                "a blues feel; the engine has no brushed-shuffle grammar, which "
                "is the closest thing to what the recordings do. The melody is "
                "not reproduced."
            ),
        ),
        blues(
            "Straight, No Chaser", "Thelonious Monk", "Bb",
            composer="Thelonious Monk",
            bpm=152, groove="Jazz swing",
            beginner=["Bb", "Eb", "Bb", "Bb", "Eb", "Eb", "Bb", "Bb", "Cm", "F", "Bb", "F"],
            intermediate=["Bb7", "Eb7", "Bb7", "Bb7", "Eb7", "Eb7", "Bb7", "Bb7",
                          "Cm7", "F7", "Bb7", "Cm7|F7"],
            advanced=["Bb13", "Eb9", "Bb13", "Fm7|Bb7", "Eb9", "Edim7", "Bb13", "D7b9|G7b9",
                      "Cm9", "F13", "Bb13|G7b9", "Cm7|F7#9"],
            identity="A straight Bb blues - the displacement is in the head, not the harmony.",
            tags=["Jazz Blues", "Monk", "12-Bar", "Rhythmic Displacement", "Saxophone Friendly"],
            head_cue="The head enters off the barline and keeps moving - count, do not listen for a landing",
            solo_cue="Two choruses over plain Bb blues changes; the difficulty is rhythmic",
            notes=(
                "**A practice arrangement, not a transcription.** "
                "**Sourced and high confidence:** a **12-bar blues in Bb**, "
                "**4/4**. Unlike Blue Monk the harmony is the plain blues - what "
                "makes the tune hard is that the head is rhythmically displaced "
                "against it, and published editions show the changes "
                "unornamented. **Ours:** the practice tempo of **152 BPM**, the "
                "layout, the 24-bar solo and the Advanced substitutions (the #IV "
                "diminished in bar 6, the III7-VI7 in bar 8). **Why it differs "
                "from Blue Monk:** same key and form, but no minor iv, no VI7 in "
                "bar 8, and a brighter tempo on Jazz swing rather than Blues "
                "groove. The melody is not reproduced."
            ),
        ),
        blues(
            "Freddie Freeloader", "Miles Davis", "Bb",
            composer="Miles Davis",
            bpm=132, groove="Blues groove",
            beginner=["Bb", "Bb", "Bb", "Bb", "Eb", "Eb", "Bb", "Bb", "F", "Eb", "Ab", "Bb"],
            intermediate=["Bb7", "Bb7", "Bb7", "Bb7", "Eb7", "Eb7", "Bb7", "Bb7",
                          "F7", "Eb7", "Ab7", "Bb7"],
            advanced=["Bb9", "Bb13", "Bb9", "Fm7|Bb7", "Eb9", "Eb13", "Bb9", "Bb13",
                      "F9", "Eb9", "Ab9", "Bb13"],
            identity="Its own: bar 11 is Ab7, not a turnaround - the whole point of the tune.",
            tags=["Jazz Blues", "Modal Era", "12-Bar", "Flute Friendly", "Saxophone Friendly"],
            head_cue="Relaxed riff head; the band lands together on the Ab7 near the end",
            solo_cue="Two choruses - let the Ab7 in bar 11 surprise you each time, do not resolve early",
            notes=(
                "**A practice arrangement, not a transcription.** "
                "**Sourced and high confidence:** a **12-bar blues in Bb**, "
                "**4/4**, whose identifying feature is that the expected "
                "turnaround is replaced - **bar 11 is Ab7 (bVII7)**, resolving to "
                "Bb7 in bar 12. This is the most frequently cited fact about the "
                "tune and every published edition shows it. **Ours:** the "
                "practice tempo of **132 BPM**, the layout, the 24-bar solo and "
                "the Advanced extensions. **A deliberate tier decision:** the "
                "Advanced grid does **not** replace the Ab7 with a ii-V, even "
                "though that is the reflex substitution - normalising it would "
                "delete the tune. **Groove note:** Blues groove rather than Jazz "
                "swing, because the feel is a blues shuffle rather than a bebop "
                "ride pattern. The melody is not reproduced."
            ),
        ),
        blues(
            "Equinox", "John Coltrane", "C#m",
            composer="John Coltrane",
            bpm=64, groove="Blues groove",
            beginner=["C#m", "C#m", "C#m", "C#m", "F#m", "F#m", "C#m", "C#m",
                      "A", "G#", "C#m", "C#m"],
            intermediate=["C#m7", "C#m7", "C#m7", "C#m7", "F#m7", "F#m7", "C#m7", "C#m7",
                          "A7", "G#7", "C#m7", "C#m7"],
            advanced=["C#m9", "C#m11", "C#m9", "C#m7", "F#m9", "F#m11", "C#m9", "C#m7",
                      "A7#11", "G#7b9", "C#m9", "G#7b9"],
            identity="A minor blues - the only one in the batch, and the slowest thing here.",
            tags=["Jazz Blues", "Minor Blues", "12-Bar", "Slow", "Coltrane", "Saxophone Friendly"],
            head_cue="Slow and heavy; four bars of one chord before anything moves",
            solo_cue="Two choruses at 64 BPM - the slowest tempo in the catalog's blues, so every note shows",
            notes=(
                "**A practice arrangement, not a transcription.** "
                "**Sourced and high confidence:** a **12-bar minor blues in C# "
                "minor**, **4/4**, taken slowly: **four bars of i, two of iv, two "
                "of i, then bVI7 and V7 before the last two bars of i**. "
                "Published editions agree, and the unusual key - five sharps - is "
                "part of the tune's identity, not a transposition choice. "
                "**Ours:** the practice tempo of **64 BPM**, the layout, the "
                "24-bar solo and the Advanced colours (the lydian-dominant A7#11 "
                "in bar 9, the altered G#7 in bars 10 and 12). **Why it matters "
                "for wind players:** C# minor reads as **D# minor for tenor and "
                "soprano** and **A# minor for alto**, which is as far into the "
                "sharps as this repertoire goes. **Groove note:** Blues groove, "
                "because a bebop swing pattern at this tempo would be wrong; the "
                "engine has no slow 12/8 blues grammar. The melody is not "
                "reproduced."
            ),
        ),
    ]


'''

A_ANCHOR = "def curated_song_records() -> list[dict[str, Any]]:"
A_OLD = """        *_soul_pop_expansion_songs(),
        *_jewish_catalog_songs(),"""
A_NEW = """        *_soul_pop_expansion_songs(),
        *_jazz_blues_expansion_songs(),
        *_jewish_catalog_songs(),"""

if body.count(A_ANCHOR) != 1:
    raise SystemExit(f"anchor: {body.count(A_ANCHOR)} matches")
if body.count(A_OLD) != 1:
    raise SystemExit(f"list anchor: {body.count(A_OLD)} matches")
if "_jazz_blues_expansion_songs" in body:
    raise SystemExit("already patched")

body = body.replace(A_ANCHOR, HELPER + A_ANCHOR)
body = body.replace(A_OLD, A_NEW)

TARGET.write_text(body.replace("\n", EOL) if EOL == "\r\n" else body, encoding="utf-8")
print("patched", TARGET)
