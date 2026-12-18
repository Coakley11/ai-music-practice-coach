"""Hand-curated songs with practice-level harmony (priority accuracy for listed artists)."""

from __future__ import annotations

from typing import Any

from .verified_core_refs import (
    chart_versions_for_reference,
    lyric_cues_for_reference,
    reference_for,
)


def _ext(**kwargs) -> dict[str, Any]:
    """Reserved slots for MIDI / MusicXML / analysis / improvisation metadata."""
    base = {
        "midi_path": None,
        "musicxml_path": None,
        "harmonic_analysis": None,
        "arrangement_notes": None,
    }
    base.update({k: v for k, v in kwargs.items() if v is not None})
    return base


def _s(
    title: str,
    artist: str,
    genre: str,
    key: str,
    sections: dict[str, list[str]],
    *,
    guitar_tabs: dict[str, str] | None = None,
    composer: str | None = None,
    lyric_cues: dict[str, list[str]] | None = None,
    extensions: dict[str, Any] | None = None,
    chart_status: str = "practice_simplified",
    chart_versions: dict[str, dict[str, list[str]]] | None = None,
    section_order: list[str] | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "title": title,
        "artist": artist,
        "genre": genre,
        "key": key,
        "sections": sections,
        "chart_versions": chart_versions or {},
        "chart_status": chart_status,
        "guitar_tabs": guitar_tabs or {},
        "composer": composer,
        "lyric_cues": lyric_cues or {},
        "extensions": extensions or _ext(),
    }
    if section_order:
        row["section_order"] = list(section_order)
    return row


def _levels(
    *,
    beginner: dict[str, list[str]],
    intermediate: dict[str, list[str]],
    advanced: dict[str, list[str]] | None = None,
) -> dict[str, dict[str, list[str]]]:
    return {
        "Beginner": beginner,
        "Intermediate": intermediate,
        "Advanced": advanced or intermediate,
    }


_WMGGW_VERSE = [
    "Am", "Am/G", "D/F#", "F", "Am", "G", "D", "E",
    "Am", "Am/G", "D/F#", "F", "Am", "G", "C", "E",
]
_WMGGW_BRIDGE = ["A", "C#m", "F#m", "C#m", "Bm", "E", "A", "E"] * 2


def _wmggw_sections() -> dict[str, list[str]]:
    """Fresh 136-bar form (W3-16): one list per section, no shared lists."""
    return {
        "Intro": list(_WMGGW_VERSE[:8]),
        "Verse 1": list(_WMGGW_VERSE),
        "Bridge 1": list(_WMGGW_BRIDGE),
        "Verse 2": list(_WMGGW_VERSE),
        "Guitar Solo (Verse Form)": list(_WMGGW_VERSE),
        "Bridge 2": list(_WMGGW_BRIDGE),
        "Verse 3": list(_WMGGW_VERSE),
        "Outro (Fade)": list(_WMGGW_VERSE) * 2,
    }


def _wmggw_beginner() -> dict[str, list[str]]:
    return {
        name: [c.split("/")[0] for c in bars] for name, bars in _wmggw_sections().items()
    }



def _perfect_chart_pack() -> dict[str, Any]:
    """Perfect — Ed Sheeran (concert Ab major, acoustic pop ballad)."""
    # Concert (sounding) chords. Sheeran plays G shapes with a capo on fret 1,
    # so the shapes a guitarist grips are a semitone BELOW these symbols. Capo
    # mode (shape key G, which is the auto-default for Ab) and Practice Key G
    # both reproduce the old G chart exactly.
    walk = ["Ab", "Eb/G", "Fm7", "Eb", "Dbadd9", "Eb", "Ab"]
    chorus = ["Fm7", "Dbadd9", "Ab", "Eb/G", "Fm7", "Dbadd9", "Ab", "Eb/G"]

    def _hold_two_bars(chords: list[str]) -> list[str]:
        out: list[str] = []
        for ch in chords:
            out.extend([ch, ch])
        return out

    def _verse_bars(cycle: list[str]) -> list[str]:
        return _hold_two_bars(cycle) * 2

    verse_cycle = ["Ab", "Fm7", "Dbadd9", "Eb/G"]
    verse = _verse_bars(verse_cycle)
    base = {
        "Intro": list(walk),
        "Verse 1": list(verse),
        "Verse 2": list(verse),
        "Chorus 1": list(chorus),
        "Verse 3": list(verse),
        "Verse 4": list(verse),
        "Chorus 2": list(chorus),
        "Chorus 3": list(chorus),
        "Outro": list(walk),
    }
    intermediate = dict(base)
    verse_adv_cycle = ["Ab6", "Fm9", "Dbmaj9", "Eb13sus4"]
    chorus_adv = ["Fm9", "Db6/9", "Abmaj9/C", "Eb13sus4"] * 2
    advanced = {
        "Intro": ["Abmaj9", "Eb/G", "Fm9", "Eb13sus4", "Db6/9", "Ebadd9", "Abmaj9"],
        "Verse 1": _verse_bars(verse_adv_cycle),
        "Verse 2": _verse_bars(verse_adv_cycle),
        "Chorus 1": list(chorus_adv),
        "Verse 3": _verse_bars(verse_adv_cycle),
        "Verse 4": _verse_bars(verse_adv_cycle),
        "Chorus 2": list(chorus_adv),
        "Chorus 3": list(chorus_adv),
        "Outro": ["Abmaj9", "Eb/G", "Fm9", "Eb13sus4", "Db6/9", "Ebadd9", "Abmaj9"],
    }
    section_order = [
        "Intro",
        "Verse 1",
        "Verse 2",
        "Chorus 1",
        "Verse 3",
        "Verse 4",
        "Chorus 2",
        "Chorus 3",
        "Outro",
    ]
    return {
        "key": "Ab",
        "sections": intermediate,
        "chart_versions": _levels(beginner=base, intermediate=intermediate, advanced=advanced),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "lyric_cues": {
            "Intro": ["Instrumental — Ab · Eb/G · Fm7 · Eb · Dbadd9 · Eb · Ab"],
            "Verse 1": ["I found a love for me…", "Darling just dive right in…"],
            "Verse 2": ["Well I found a girl, beautiful and sweet…"],
            "Chorus 1": ["Baby, I'm dancing in the dark…"],
            "Verse 3": ["Cause we were just kids when we fell in love…"],
            "Verse 4": ["Barefoot on the grass, listening to our favourite song…"],
            "Chorus 2": ["Baby, I'm dancing in the dark…"],
            "Chorus 3": ["Final chorus — same lift as Chorus 2"],
            "Outro": ["Tag — walkdown Ab · Eb/G · Fm7 · Eb · Dbadd9 · Eb · Ab"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "Acoustic ballad in **6/8**, **dotted quarter = 63** (published piano "
                "editions notate the same music in **12/8** - one of their bars is two "
                "of ours). The stored BPM is the **dotted-quarter pulse rate**, which is "
                "what the engine's compound-meter grid expects (bar = 2 x 60/63 = "
                "1.905 s). The previous value of 95 was the *quarter-note* rate, so the "
                "backing played the whole song **1.5x too fast**; a teaching handout "
                "independently marks the song 12/8 at 64 BPM. "
                "**These symbols are CONCERT (sounding) chords in Ab major, not guitar "
                "shapes.** Sheeran plays **G shapes with a capo on fret 1**, so a "
                "guitarist grips shapes a semitone lower than these names; the chart used "
                "to store those shapes as if they were sounding chords, which put the "
                "whole song a semitone below the record. Sources: Wikipedia (\"written in "
                "the key of Ab major\", though also \"G major in live performances\"), a "
                "Musicnotes edition (\"Original Published Key: Ab Major\"), a guitar "
                "lesson (\"capo on fret 1, sounding in Ab major; chords are written in G "
                "major\") and a chart giving the concert chords as Ab/Fm7/Db/Eb. "
                "**Nothing in G is lost:** Capo mode auto-picks shape key **G at fret 1** "
                "for Ab (lowest-fret shape), and **Practice Key G reproduces the previous "
                "chart exactly**, at all three levels. "
                "Intro/Outro walk: **Ab-Eb/G-Fm7-Eb-Dbadd9-Eb-Ab**. Verses hold each "
                "chord **two full 6/8 bars** (**Ab-Fm7-Dbadd9-Eb/G**, twice per verse); "
                "choruses **Fm7-Dbadd9-Ab-Eb/G** **one bar each** (x2 per chorus). That "
                "split harmonic rhythm is corroborated by a published teaching chart "
                "(\"the timing is in 6/8\"; chorus \"chords 1 measure each\") and measured "
                "in the rendered audio. Advanced adds maj9, 6/9 and sus extensions. "
                "**OPEN - the form is NOT a verified complete studio arrangement.** The "
                "released single runs **4:23**; these 102 bars run **3:14**. A guitar "
                "lesson gives the form as Verse / Pre-Chorus / Chorus / Instrumental link "
                "/ Verse / Pre-Chorus / Chorus / **guitar solo (once around the verse "
                "progression)** / Chorus / Outro (chorus progression) / Ending (link "
                "progression) - so the gap is probably a solo plus a repeated link and a "
                "longer tag. **No published source gives bar counts**, so none of it has "
                "been invented here. "
                "**OPEN:** 'Verse 2' and 'Verse 4' are really the two **pre-choruses** "
                "(two independent lesson sources name them so, and one says the "
                "pre-chorus harmony differs - it returns to the tonic in its 4th bar). "
                "The names are left alone because renaming changes the chart fingerprint "
                "and the section intensities section-aware backing keys off. "
                "Not checked by ear."
            ),
            default_bpm=63,
            default_groove="Ballad",
            time_signature="6/8",
            # Every level plays the whole song. Beginner previously dropped
            # Verse 3, Verse 4 AND Chorus 3 (62 of 102 bars) and Intermediate
            # dropped Chorus 3 - i.e. a verse, a pre-chorus and the final
            # chorus vanished. Simpler harmony must not mean a shorter song.
            full_form_levels=["Beginner", "Intermediate"],
            chart_confidence={"chords": "high", "timing": "high",
                              "tempo": "high", "form": "medium"},
        ),
    }


def _champions_chart_pack() -> dict[str, Any]:
    from song_catalog.we_are_the_champions import (
        CHAMPIONS_ARRANGEMENT_NOTES,
        CHAMPIONS_BEGINNER,
        CHAMPIONS_GUITAR_TABS,
        CHAMPIONS_LYRIC_CHART,
        CHAMPIONS_SECTIONS,
    )

    inter = dict(CHAMPIONS_SECTIONS)
    beg = dict(CHAMPIONS_BEGINNER)
    section_order = list(inter.keys())
    scale_hints = {
        "Cm": ["C Natural Minor", "C Minor Pentatonic"],
        "F7": ["F Mixolydian"],
        "Bb7": ["Bb Mixolydian"],
        "C7": ["C Mixolydian"],
        "Dm": ["D Dorian"],
        "Ab6": ["Ab Major"],
    }
    return {
        "key": "Cm",
        "sections": inter,
        "chart_versions": _levels(beginner=beg, intermediate=inter, advanced=inter),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "guitar_tabs": CHAMPIONS_GUITAR_TABS,
        "composer": "Freddie Mercury",
        "lyric_cues": {
            "Verse 1": ["Piano-driven verse — Cm · Gm7/C vamp"],
            "Chorus 1": ["Anthem lift — F major center, Bb|C7 push"],
            "Ending Tag": ["Fm · Gm7 tag before verse 2"],
            "Verse 2": ["Second verse — same Cm harmony"],
            "Chorus 2": ["Chorus return — layered vocals"],
            "Final Chorus": ["Biggest stadium singalong chorus - closes the song (ends on 'Champions')"],
        },
        "extensions": _ext(
            arrangement_notes=CHAMPIONS_ARRANGEMENT_NOTES,
            default_bpm=65,
            full_form_levels=["Beginner"],
            default_groove="Rock groove",
            time_signature="6/8",
            vocal_showcase=True,
            queen_arena_anthem=True,
            repertoire_tags=[
                "Queen",
                "Freddie Mercury",
                "Arena Rock",
                "Power Ballad",
                "Anthem",
                "Karaoke Friendly",
                "Vocal Showcase",
            ],
            harmonic_analysis={
                "progression_summary": (
                    "Cm verse with slash bass motion; F-centered chorus "
                    "with diminished passing chords and Fm tag"
                ),
                "scale_suggestions": scale_hints,
            },
            lyric_chord_chart=CHAMPIONS_LYRIC_CHART,
        ),
    }


def _thinking_out_loud_chart_pack() -> dict[str, Any]:
    """Thinking Out Loud — Ed Sheeran (stored in the recording's concert key, D major; guitarists play it as C shapes with a capo on fret 2; 4/4)."""
    from music_theory import transpose_sections_dict
    verse = ["C", "C/E", "F", "G"] * 4
    turnaround = ["C", "C/E", "F", "G", "C", "C/E", "F", "G"]
    pre_chorus = (
        ["Dm", "G", "C"]
        + ["Dm", "G"]
        + ["Dm", "G", "Am"]
        + ["Dm", "G"]
        + ["C", "C/E"]
    )
    chorus = ["F", "G", "C", "C/E"] * 3 + ["F", "G"]
    # The seven-chord tag is deliberately BOTH a mid-song turnaround and the
    # ending. Guitarcoachmag's lesson on the recording describes these seven
    # chords (Bm, A, G, D/F#, Em, A7, D in concert D) played quickly with a dead
    # hit "before the song returns to the verse", and says the figure repeats
    # three times at the very end. So "Ending Tag" sitting before Verse 2 is
    # correct, not a misplaced ending - do not move or delete it.
    # Two details from that source are NOT applied here, each resting on that
    # single secondary source: it gives A7 where this chart has a plain A in the
    # sixth cell, and three repeats at the end where "Outro" has two.
    ending_tag = ["Am", "G", "F", "C/E", "Dm", "G", "C"]

    intermediate = {
        "Verse 1": list(verse),
        "Turnaround": list(turnaround),
        "Pre-Chorus 1": list(pre_chorus),
        "Chorus 1": list(chorus),
        "Ending Tag": list(ending_tag),
        "Verse 2": list(verse),
        "Pre-Chorus 2": list(pre_chorus),
        "Chorus 2": list(chorus),
        "Instrumental": list(verse),
        "Final Chorus": list(chorus),
        "Outro": list(ending_tag) * 2,
    }

    def _beg(ch: str) -> str:
        return ch.replace("C/E", "C").replace("Dm", "Dm").replace("Am", "Am")

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }
    advanced = dict(intermediate)
    intermediate = transpose_sections_dict(intermediate, "C", "D")
    beginner = transpose_sections_dict(beginner, "C", "D")
    advanced = transpose_sections_dict(advanced, "C", "D")
    section_order = list(intermediate.keys())
    scale_hints = {
        "D": ["D Major", "D Pentatonic"],
        "D/F#": ["D Major"],
        "G": ["G Lydian", "G Major Pentatonic"],
        "A": ["A Mixolydian"],
        "Em": ["E Dorian"],
        "Bm": ["B Aeolian", "B Minor Pentatonic"],
    }
    return {
        "key": "D",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Ed Sheeran",
        "lyric_cues": {
            "Verse 1": ["Intimate acoustic — D · D/F# · G · A"],
            "Turnaround": ["Turnaround — hold the D/F# bass line"],
            "Pre-Chorus 1": ["Gradual build into chorus"],
            "Chorus 1": ["Romantic lift — G · A · D · D/F#"],
            "Ending Tag": ["Tag — Bm · A · G · D/F# · Em · A · D"],
            "Verse 2": ["Second verse — same loop"],
            "Pre-Chorus 2": ["Pre-chorus 2 — fuller feel"],
            "Chorus 2": ["Chorus return"],
            "Instrumental": ["Instrumental — maintain groove"],
            "Final Chorus": ["Final chorus — warmest dynamics"],
            "Outro": ["Outro — let chords breathe"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**D major** concert (the recording's key); guitarists play **C shapes** "
                "with a capo on fret **2**. **4/4**, ~79 BPM soul-pop ballad. Preserve "
                "**D/F#** for smooth bass movement — do not drop the slash. "
                "Verse: intimate acoustic; pre-chorus: gradual build; chorus: "
                "fuller rhythm. Backing: acoustic guitar, light percussion, "
                "bass, subtle electric piano, warm pads — no heavy rock or "
                "jazz reharm. Wedding / singer-songwriter practice friendly."
            ),
            default_bpm=79,
            default_groove="Ballad",
            time_signature="4/4",
            capo_note="Capo 2 (C shapes) · concert key D major",
            concert_key="D",
            guitar_friendly_key="C",
            vocal_showcase=True,
            ed_sheeran_acoustic=True,
            repertoire_tags=[
                "Ed Sheeran",
                "Acoustic Pop",
                "Wedding Song",
                "Romantic Ballad",
                "Karaoke Friendly",
                "Guitar/Vocal Performance",
            ],
            harmonic_analysis={
                "progression_summary": "I–I/3–IV–V verse (D · D/F# · G · A); Em–A–D pre-chorus; G–A–I chorus (C shapes with capo 2)",
                "scale_suggestions": scale_hints,
                "concert_key": "D",
            },
        ),
    }


def _piano_man_chart_pack() -> dict[str, Any]:
    """Piano Man — Billy Joel (C major, 3/4 waltz feel, ~178 BPM quarter note).

    Section-by-section chart. One list item = one bar.

    Where the original chart had a single bar of **G11**, the harmonica
    passages substitute the passing motion **Fmaj7 -> Am7 -> C/D** *inside the
    same one bar*. This is encoded as the subdivided-bar token
    ``"Fmaj7|Am7|C/D"`` (see :mod:`chord_subdivisions`):

    * Backing audio plays Fmaj7 / Am7 / C/D on consecutive beats inside the
      same measure (one chord per beat in 3/4).
    * Chord-follow highlighting moves beat-by-beat across the three sub-chords
      while the cell stays lit as one bar.
    * The lead sheet renders the cell as a single bar with three sub-chord
      pills - the quick walk-up turnaround the chart calls for.
    """

    # --- Shared building blocks (intermediate level / canonical) ---
    HARM_INTRO_LINE_1 = ["C", "C/B", "Am", "C/G", "F", "C/E", "D7", "G"]
    # Subdivided passing bar: three chords inside one measure.
    PASSING_BAR = "Fmaj7|Am7|C/D"

    VERSE_LINE_1 = ["C", "C/B", "Am", "C/G", "F", "C/E", "D7", "G"]
    VERSE_LINE_2_BASE = ["C", "C/B", "Am", "C/G", "F", "G11"]  # 6 bars, then ending
    VERSE_MEMORY_LINE_2_BASE = ["C", "Em/B", "Am", "C/G", "F", "G11"]
    CHORUS_LINE_1 = ["C", "Em/B", "Am", "C/G", "F", "C/E", "D7", "G"]
    CHORUS_LINE_2_BASE = ["C", "Em/B", "Am", "C/G", "F", "G11"]

    BRIDGE = (
        ["Am", "Am/G", "D7/F#", "F"]
        + ["Am", "Am/G", "D7/F#", "D7"]
        + ["G", "G/F", "C/E", "G7/D"]
    )  # 12 bars - single G7/D resolution, no extra held bar

    INSTRUMENTAL = (
        ["Am", "Am/G", "D7/F#", "F"]
        + ["Am", "Am/G", "D7/F#", "F"]
        + ["Am", "Am/G", "D7/F#", "D7"]
        + ["G", "G/F", "C/E", "G/D"]
    )  # 16 bars

    # Section assemblers (each PASSING_BAR is ONE bar containing 3 sub-chords).
    harmonica_intro = (
        list(HARM_INTRO_LINE_1)                                   # 8 bars
        + ["C", "C/B", "Am", "C/G", "F", PASSING_BAR]             # 6 bars
        + ["C", "F/C", "Cmaj7", PASSING_BAR]                      # 4 bars
        + ["C", "F/C", "Cmaj7", PASSING_BAR]                      # 4 bars
    )  # 22 bars total

    verse_1 = list(VERSE_LINE_1) + list(VERSE_LINE_2_BASE) + ["C", "C"]
    # 8 + 6 + 2 = 16 bars

    harmonica_turnaround = (
        ["C", "C/B", "Am", "C/G", "F", "G11", "C", "F/C"]
    )  # 8 bars

    verse_2 = list(VERSE_LINE_1) + list(VERSE_MEMORY_LINE_2_BASE) + ["C", "C"]
    # 8 + 6 + 2 = 16 bars (Verse 2 uses Em/B walk-down in line 2)

    chorus_1 = list(CHORUS_LINE_1) + list(CHORUS_LINE_2_BASE) + ["C", "C"]
    # 8 + 6 + 2 = 16 bars (Bar 16 holds C - matches Chorus 2/3 resolution)
    chorus_2 = list(CHORUS_LINE_1) + list(CHORUS_LINE_2_BASE) + ["C", "C"]
    chorus_3 = list(chorus_2)
    # All three choruses now end on two bars of C => 16 bars each

    harmonica_2 = (
        ["C", "Em/B", "Am", "C/G", "F", PASSING_BAR]              # 6 bars
        + ["C", "F/C", "Cmaj7", PASSING_BAR]                      # 4 bars
        + ["C", "F/C", "Cmaj7", PASSING_BAR]                      # 4 bars
    )  # 14 bars total

    # Verse 3A ends with C | F/C (different tag)
    verse_3a = list(VERSE_LINE_1) + list(VERSE_LINE_2_BASE) + ["C", "F/C"]
    # 8 + 6 + 2 = 16 bars
    verse_3b = list(verse_1)  # ends with C C
    verse_4 = list(verse_1)   # standard
    verse_5 = list(verse_1)   # standard

    harmonica_3 = (
        ["C", "Em/B", "Am", "C/G", "F", PASSING_BAR]              # 6 bars
        + ["C", "F/C"]                                            # 2 bars
    )  # 8 bars total

    harmonica_4 = (
        ["C", "C/B", "Am", "C/G", "F", "G11", "C", "F/C"]      # bars 1-8
        + ["C", "F/C", "Cmaj7", PASSING_BAR]                    # bars 9-12 (Bar 12 = Fmaj7 -> Am7 -> C/D inside ONE bar)
    )  # 12 bars total

    verse_6a = list(verse_3a)  # ends C F/C
    verse_6b = list(verse_1)   # ends C C

    final_outro = (
        ["C", "C/B", "Am", "C/G", "F", PASSING_BAR]               # 6 bars
        + ["C", "F/C", "Cmaj7", PASSING_BAR]                      # 4 bars
        + ["G/F", "C/E", "G/D", "C"]                              # 4 bars (final C = 1 bar)
    )  # 14 bars total

    intermediate: dict[str, list[str]] = {
        "Harmonica Intro": harmonica_intro,
        "Verse 1": verse_1,
        "Harmonica Turnaround": harmonica_turnaround,
        "Verse 2": verse_2,
        "Bridge 1": list(BRIDGE),
        "Chorus 1": chorus_1,
        "Harmonica Section 2": harmonica_2,
        "Verse 3A": verse_3a,
        "Verse 3B": verse_3b,
        "Bridge 2": list(BRIDGE),
        "Verse 4": verse_4,
        "Harmonica Section 3": harmonica_3,
        "Verse 5": verse_5,
        "Instrumental": list(INSTRUMENTAL),
        "Chorus 2": chorus_2,
        "Harmonica Section 4": harmonica_4,
        "Verse 6A": verse_6a,
        "Verse 6B": verse_6b,
        "Bridge 3": list(BRIDGE),
        "Chorus 3": chorus_3,
        "Final Harmonica Outro": final_outro,
    }

    section_order: list[str] = [
        "Harmonica Intro",
        "Verse 1",
        "Harmonica Turnaround",
        "Verse 2",
        "Bridge 1",
        "Chorus 1",
        "Harmonica Section 2",
        "Verse 3A",
        "Verse 3B",
        "Bridge 2",
        "Verse 4",
        "Harmonica Section 3",
        "Verse 5",
        "Instrumental",
        "Chorus 2",
        "Harmonica Section 4",
        "Verse 6A",
        "Verse 6B",
        "Bridge 3",
        "Chorus 3",
        "Final Harmonica Outro",
    ]

    def _map_subdivided(token: str, mapper) -> str:
        """Apply ``mapper`` to each sub-chord inside a subdivided bar; preserve the ``|`` form."""
        if "|" not in token:
            return mapper(token)
        parts = [p.strip() for p in token.split("|") if p.strip()]
        return "|".join(mapper(p) for p in parts)

    # --- Beginner: simpler open voicings, no jazz extensions ---
    def _simplify_single(chord: str) -> str:
        mapping = {
            "Cmaj7": "C",
            "Fmaj7": "F",
            "Am7": "Am",
            "Am/G": "Am",
            "G7/D": "G",
            "G7/F": "G",
            "G11": "G",
            "C/D": "G",  # closest beginner-friendly substitution
        }
        return mapping.get(chord, chord)

    def _simplify(chord: str) -> str:
        return _map_subdivided(chord, _simplify_single)

    beginner: dict[str, list[str]] = {
        name: [_simplify(c) for c in chords]
        for name, chords in intermediate.items()
    }

    # --- Advanced: tasteful extensions, richer voice leading ---
    def _enrich_single(chord: str) -> str:
        mapping = {
            "C": "Cmaj7",
            "F": "Fmaj7",
            "Am": "Am7",
            "Am/G": "Am7/G",
            "G": "G7",
            "G7/D": "G13/D",
            "G7/F": "G13/F",
            "G11": "G13sus",
            "D7": "D9",
            "D7/F#": "D9/F#",
            "C/B": "Cmaj7/B",
            "C/G": "Cmaj7/G",
            "C/E": "Cmaj7/E",
            "F/C": "Fmaj7/C",
            "F/A": "Fmaj7/A",
            "Em/B": "Em9/B",
        }
        return mapping.get(chord, chord)

    def _enrich(chord: str) -> str:
        return _map_subdivided(chord, _enrich_single)

    advanced: dict[str, list[str]] = {
        name: [_enrich(c) for c in chords]
        for name, chords in intermediate.items()
    }

    lyric_cues: dict[str, list[str]] = {
        "Harmonica Intro": [
            "Solo harmonica establishes the C major waltz",
            "Descending bass walk: C → B → A → G → F → E → D → G",
            "Setup of the rolling 3/4 piano-ballad groove",
        ],
        "Verse 1": [
            "Story setup — 'It's nine o'clock on a Saturday'",
            "Voice enters on the same descending walk",
            "Resolves to C with G11 → C cadence",
        ],
        "Harmonica Turnaround": [
            "Short harmonica fill bridging Verse 1 → Verse 2",
            "Same C → C/B → Am → C/G walk-down",
        ],
        "Verse 2": [
            "Second verse — 'He says, son can you play me a memory?'",
            "Line 2 uses Em/B for darker color over the walk-down",
        ],
        "Bridge 1": [
            "Am → Am/G → D7/F# → F descending phrase",
            "Repeats then lifts via G → G/F → C/E → G7/D (single G7/D resolution)",
            "Sets up the title-hook chorus",
        ],
        "Chorus 1": [
            "Title hook — 'Sing us a song you're the piano man'",
            "Em/B walk-down through the chorus phrase",
            "Resolves with two bars of C before the harmonica break",
        ],
        "Harmonica Section 2": [
            "Featured harmonica solo over the Em/B walk-down",
            "Passing motion Fmaj7 → Am7 → C/D in place of G11",
        ],
        "Verse 3A": [
            "Third verse part A — 'Now John at the bar is a friend of mine'",
            "Ends with C → F/C tag heading into Verse 3B",
        ],
        "Verse 3B": [
            "Third verse part B — completes the John portrait",
            "Standard verse ending: two bars of C",
        ],
        "Bridge 2": [
            "Same harmonic arc as Bridge 1 — Am descent + lift",
        ],
        "Verse 4": [
            "Fourth verse — 'Now Paul is a real estate novelist'",
            "Standard verse ending: two bars of C",
        ],
        "Harmonica Section 3": [
            "Short harmonica interlude before Verse 5",
            "Em/B walk-down + Fmaj7 → Am7 → C/D passing",
        ],
        "Verse 5": [
            "Fifth verse — 'It's a pretty good crowd for a Saturday'",
        ],
        "Instrumental": [
            "Full-band instrumental on the bridge progression",
            "Two passes of Am → Am/G → D7/F# descents",
        ],
        "Chorus 2": [
            "Title-hook chorus returns",
            "Ends with two bars of C",
        ],
        "Harmonica Section 4": [
            "Harmonica feature reinforces the rolling groove",
            "Bar 12 ends on the passing motion Fmaj7 -> Am7 -> C/D (one bar, one chord per beat)",
        ],
        "Verse 6A": [
            "Sixth verse part A — 'And the piano sounds like a carnival'",
            "Ends with C → F/C tag",
        ],
        "Verse 6B": [
            "Sixth verse part B — 'And the microphone smells like a beer'",
            "Standard verse ending: two bars of C",
        ],
        "Bridge 3": [
            "Final bridge — same Am descent + lift",
        ],
        "Chorus 3": [
            "Final chorus — full title hook",
            "Ends with two bars of C heading into the outro",
        ],
        "Final Harmonica Outro": [
            "Final harmonica statement over the walk-down",
            "Two passes of Fmaj7 → Am7 → C/D passing motion",
            "Coda cadence: G/F → C/E → G/D → C (final C = 1 bar)",
        ],
    }

    arrangement_notes = (
        "**C major, 3/4 waltz (~178 BPM, quarter note; about 59 bars a minute).** "
        "Piano-ballad with rolling left-hand "
        "arpeggios and a descending bass walk: **C → C/B → Am → C/G → F → C/E "
        "→ D7 → G**. Form (21 sections): Harmonica Intro → Verse 1 → Harmonica "
        "Turnaround → Verse 2 → Bridge 1 → Chorus 1 → Harmonica Section 2 → "
        "Verse 3A → Verse 3B → Bridge 2 → Verse 4 → Harmonica Section 3 → Verse "
        "5 → Instrumental → Chorus 2 → Harmonica Section 4 → Verse 6A → Verse "
        "6B → Bridge 3 → Chorus 3 → Final Harmonica Outro. "
        "Most G11 bars in the harmonica sections are replaced with the passing "
        "motion **Fmaj7 → Am7 → C/D** — three chords played **inside one single "
        "bar** (one per beat in 3/4). The chart, backing audio, and chord-follow "
        "all treat this as one measure with three quick sub-chords, not three "
        "separate bars: the lead-sheet cell shows the trio of pills side-by-side "
        "and the highlight moves beat-by-beat across them as the bar plays. "
        "Bridges share an identical 12-bar form (Am → Am/G → D7/F# → F twice, "
        "then G → G/F → C/E → G7/D - single resolution, no extra held bar). "
        "Verse 2 swaps Em/B for C/B in line 2 for the darker memory color. "
        "All three choruses end with two bars of C (16 bars each). "
        "Harmonica Section 4 closes Bar 12 on the Fmaj7 -> Am7 -> C/D passing "
        "bar instead of the held G11. Final Outro coda: "
        "**G/F → C/E → G/D → C** (final C = 1 bar). "
        "Beginner replaces extensions with open triads; Advanced enriches with "
        "maj7 / 9 / 13sus colors and slash-chord voice leading. One chart bar "
        "= one playback bar."
    )

    return {
        "key": "C",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "lyric_cues": lyric_cues,
        "extensions": _ext(
            arrangement_notes=arrangement_notes,
            default_bpm=178,
            default_groove="Ballad",
            time_signature="3/4",
        ),
    }


def _chord_root(chord: str) -> str:
    text = str(chord or "").strip()
    if not text or not text[0].isalpha():
        return ""
    return text[:2] if len(text) > 1 and text[1] in "#b" else text[:1]


def _halve_bar_durations(
    bars: list[str],
    *,
    beats_per_bar: int = 4,
    push_arrivals: tuple[tuple[str, str], ...] = (),
) -> list[str]:
    """Play every chord for half as long, repacked into whole bars.

    Each list item is one ``beats_per_bar`` bar (weighted tokens such as
    ``"D:3|G:1"`` allowed). Every chord keeps its order and loses half its
    beats; consecutive holds of one chord merge (``C | C`` becomes one bar
    of C). The result is again one token per bar, so audio, the follow
    timeline and the lead sheet read the new durations as authoritative.
    A section that halves to a partial final bar holds its last chord to
    the barline, so the next section still starts on a downbeat.

    ``push_arrivals`` lists ``(from_root, to_root)`` changes whose arriving
    chord is written as a push (an 8th-note anticipation, ``"Bm:2|Em:2p"``).
    """
    from chord_subdivisions import join_weighted_subdivisions, parse_subdivisions

    segments: list[list[Any]] = []
    for token in bars:
        for sub in parse_subdivisions(token, beats_per_bar=float(beats_per_bar)):
            half = sub.weight / 2.0
            if segments and segments[-1][0] == sub.chord and not sub.push:
                segments[-1][1] += half
            else:
                segments.append([sub.chord, half, bool(sub.push)])

    out: list[str] = []
    current: list[list[Any]] = []
    room = float(beats_per_bar)

    def _flush() -> None:
        if len(current) == 1 and not current[0][2]:
            out.append(str(current[0][0]))
        else:
            out.append(join_weighted_subdivisions([tuple(part) for part in current]))

    for chord, beats, push in segments:
        remaining = float(beats)
        first_piece = True
        while remaining > 1e-9:
            take = min(remaining, room)
            arrives_pushed = bool(push) and first_piece
            if (
                first_piece
                and current
                and (_chord_root(current[-1][0]), _chord_root(chord)) in push_arrivals
            ):
                arrives_pushed = True
            current.append([chord, take, arrives_pushed])
            remaining -= take
            room -= take
            first_piece = False
            if room <= 1e-9:
                _flush()
                current, room = [], float(beats_per_bar)
    if current:
        current[-1][1] += room
        _flush()
    return out


# Shape of You's Bm -> Em and G -> A changes land an 8th early.
_SHAPE_OF_YOU_PUSHES: tuple[tuple[str, str], ...] = (("B", "E"), ("G", "A"))


def _shape_of_you_timing(row: dict[str, Any]) -> dict[str, Any]:
    """Shape of You at its real harmonic rhythm: two chords per bar, pushed.

    The record is written one chord per bar; every chord plays half as long
    (``Bm:2|Em:2p``, ``G:2|A:2p``), with Em and A arriving on the & of 2.
    Applied to every level of both catalog copies so they cannot drift apart.
    """

    def _halved(sections: dict[str, list[str]]) -> dict[str, list[str]]:
        return {
            name: _halve_bar_durations(list(bars), push_arrivals=_SHAPE_OF_YOU_PUSHES)
            for name, bars in sections.items()
        }

    row["sections"] = _halved(row["sections"])
    versions = row.get("chart_versions") or {}
    row["chart_versions"] = {
        level: _halved(sections) if isinstance(sections, dict) else sections
        for level, sections in versions.items()
    }
    # Beginner and Intermediate play the whole form (Pre-Chorus 2, Bridge and Final Chorus are not trimmed).
    row["extensions"] = {**(row.get("extensions") or {}), "full_form_levels": ["Beginner", "Intermediate"]}
    return row


def _shallow_chart_pack() -> dict[str, Any]:
    """Shallow - Lady Gaga / Bradley Cooper (G major, 4/4 cinematic ballad).

    One list item is one bar.  Beat-four chord changes are authoritative
    weighted subdivisions (``"D:3|G:1"``), consumed unchanged by backing
    synthesis, the chord-follow timeline, and the lead sheet.

    Every chord plays for half of its written length (``_halve_bar_durations``):
    the sections below are written at the original harmonic rhythm and
    halved once, before the levels are derived.
    """

    pattern_a = ["Em", "D:3|G:1", "G", "G"]
    pattern_b = ["C", "C", "G:3|D:1", "D"]
    pattern_c = ["G", "D:3|Em:1", "Em", "Em"]
    verse = pattern_a + pattern_b + pattern_a + pattern_b
    chorus_half = ["Am", "Am", "D", "D"] + pattern_c
    chorus = chorus_half * 2

    intro = pattern_a + pattern_b + pattern_a
    refrain_2 = pattern_a + pattern_b + pattern_a + pattern_b + ["D"]
    gaga_build_up = (
        ["Em", "Em", "Bm", "Bm", "D", "D", "A", "A"] * 2
        + ["A", "A"]
    )
    # The stated final ending is the final four bars of this 16-bar section.
    outro = chorus_half + ["Am", "Am", "D", "D"] + pattern_c

    base_sections: dict[str, list[str]] = {
        "Intro": intro,
        "Verse 1": list(verse),
        "Refrain 1": list(verse),
        "Verse 2": list(verse),
        "Refrain 2": refrain_2,
        "Chorus 1": list(chorus),
        "Bridge": list(chorus),
        "Gaga build-up": gaga_build_up,
        "Chorus 2": list(chorus),
        "Outro": outro,
    }
    base_sections = {name: _halve_bar_durations(bars) for name, bars in base_sections.items()}

    section_order: list[str] = [
        "Intro",
        "Verse 1",
        "Refrain 1",
        "Verse 2",
        "Refrain 2",
        "Chorus 1",
        "Bridge",
        "Gaga build-up",
        "Chorus 2",
        "Outro",
    ]

    def _map_token(token: str, mapper) -> str:
        """Project harmony while keeping beat weights byte-for-byte intact."""
        parts = []
        for part in token.split("|"):
            chord, separator, timing = part.partition(":")
            parts.append(f"{mapper(chord)}{separator}{timing}")
        return "|".join(parts)

    def _simplify(chord: str) -> str:
        return _map_token(chord, lambda value: value)

    beginner = {name: [_simplify(c) for c in chords] for name, chords in base_sections.items()}

    intermediate = {name: list(chords) for name, chords in base_sections.items()}

    def _enrich_single(chord: str) -> str:
        mapping = {
            "G": "Gadd9",
            "C": "Cmaj9",
            "Am": "Am9",
            "Em": "Em9",
            "Bm": "Bm9",
            "A": "Aadd9",
            "D": "Dsus4",
        }
        if "/" in chord:
            return chord
        return mapping.get(chord, chord)

    def _enrich(chord: str) -> str:
        return _map_token(chord, _enrich_single)

    advanced = {name: [_enrich(c) for c in chords] for name, chords in base_sections.items()}

    lyric_cues: dict[str, list[str]] = {
        "Intro": [
            "Quiet fingerpicked guitar opens the cinematic ballad",
            "Em (two beats) -> D (a beat and a half) -> G on the last 8th establishes the emotional center",
            "Sparse and intimate before any vocal",
        ],
        "Verse 1": [
            "First vocal entry - 'Tell me something, girl...'",
            "Each chord lasts half a bar; let the held G and C bars breathe",
            "G moves to D on the & of 2 in the second phrase",
        ],
        "Refrain 1": [
            "Pre-chorus lift building toward the chorus",
            "Late 8th-note arrivals keep the repeated form moving",
            "Closing C -> G -> D phrase sets up the next section",
        ],
        "Verse 2": [
            "Second vocal entry - 'Tell me something, boy...'",
            "Same intimate pacing as Verse 1",
        ],
        "Refrain 2": [
            "Shortened refrain lifts back into the second chorus",
            "The final D holds to the barline before Chorus 1",
        ],
        "Chorus 1": [
            "Title hook - 'In the shallow, shallow...'",
            "Am -> D pair holds the emotional core",
            "D moves to Em on the last 8th of each turnaround",
        ],
        "Bridge": [
            "The chorus structure continues under the bridge vocal",
            "Each G -> D -> Em turnaround keeps its late Em arrival",
            "Dynamics swell into the Gaga build-up",
        ],
        "Gaga build-up": [
            "Climax build through Em / Bm / D / A",
            "The final A lasts two full measures",
            "Sets up Chorus 2 on Am",
        ],
        "Chorus 2": [
            "Full anthem chorus - same timing as Chorus 1",
            "Biggest dynamic moment of the form",
        ],
        "Outro": [
            "Quiet wind-down using the chorus pattern",
            "The final two bars are G (two beats) -> D (a beat and a half) -> Em",
            "Em then holds for one complete measure",
        ],
    }

    arrangement_notes = (
        "**G major, 4/4 cinematic pop ballad / acoustic anthem (~96 BPM).** "
        "All chords are written in the song's actual key. The chart honors "
        "the **exact chord durations** - every chord at half its original "
        "length, with the late 8th-note arrivals - so the audio and Lead "
        "Sheet share one timeline. "
        "Form (10 sections): Intro -> Verse 1 -> Refrain 1 -> Verse 2 -> "
        "Refrain 2 -> Chorus 1 -> Bridge -> Gaga build-up -> Chorus 2 -> Outro. "
        "The **Gaga build-up** moves through **Em / Bm / D / A** and holds "
        "A for two full measures before Chorus 2. Intermediate is canonical. "
        "Advanced layers Em9 / Cmaj9 / Am9 / Bm9 / Aadd9 / Gadd9 / sus4 "
        "colors while preserving every beat weight. **One chart bar = one "
        "playback bar**; subdivided bars are real beat-level audio events."
    )

    return {
        "key": "G",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "lyric_cues": lyric_cues,
        "extensions": _ext(
            arrangement_notes=arrangement_notes,
            default_bpm=96,
            default_groove="Ballad",
            time_signature="4/4",
            # Intermediate plays all 10 sections: Chorus 1 / 2 are not
            # trimmed as excess choruses after the two Refrains.
            full_form_levels=["Intermediate"],
        ),
    }


def _hotel_california_chart_pack() -> dict[str, Any]:
    """Hotel California - Eagles (B minor, 4/4 laid-back rock).

    The user-supplied reference is in A minor; the chart below is the
    transposition into the song's actual recorded key (B minor):

        Am -> Bm      E7 -> F#7
        G  -> A       D  -> E
        F  -> G       C  -> D
        Dm -> Em

    Harmonic rhythm is **one chord per bar** (about 3.2 s at 75 BPM). One
    list item = one bar, so the 8-chord cycle is eight cells and the whole
    chart is 120 bars, which is the recording's ~6:30 in a single pass. An
    earlier version of this pack held every chord for four bars (480 bars,
    25:36 per pass); the published form (15 eight-chord cycles) and the
    recording length do not support that.
    """

    # Cells per cycle: the 8-chord cycle, one bar per chord.
    CYCLE_BARS = 8

    # The iconic 8-chord descending Hotel California cycle (one chord = 1 bar).
    VERSE_CYCLE = ["Bm", "F#7", "A", "E", "G", "D", "Em", "F#7"]  # 8 bars

    # Chorus has the same harmonic palette but its own 8-bar voice-leading
    # phrase: G -> D -> F#7 -> Bm, then G -> D -> Em -> F#7 to set up the next
    # verse.
    CHORUS_CYCLE = ["G", "D", "F#7", "Bm", "G", "D", "Em", "F#7"]  # 8 bars

    # Outro Solo = the iconic Hotel California guitar-solo jam over the same
    # descending 8-chord cycle as the Intro / Verses, repeated FIVE TIMES
    # TOTAL (5 x 8 bars = 40 bars). This is the long extended outro.
    OUTRO_SOLO = (
        list(VERSE_CYCLE)  # cycle 1
        + list(VERSE_CYCLE)  # cycle 2
        + list(VERSE_CYCLE)  # cycle 3
        + list(VERSE_CYCLE)  # cycle 4
        + list(VERSE_CYCLE)  # cycle 5
    )  # 40 bars

    base_sections: dict[str, list[str]] = {
        "Intro": list(VERSE_CYCLE) + list(VERSE_CYCLE),  # 16 bars - two cycles
        "Verse 1A": list(VERSE_CYCLE),                   # 8 bars
        "Verse 1B": list(VERSE_CYCLE),                   # 8 bars
        "Chorus 1": list(CHORUS_CYCLE),                  # 8 bars
        "Verse 2A": list(VERSE_CYCLE),                   # 8 bars
        "Verse 2B": list(VERSE_CYCLE),                   # 8 bars
        "Chorus 2": list(CHORUS_CYCLE),                  # 8 bars
        "Verse 3A": list(VERSE_CYCLE),                   # 8 bars
        "Verse 3B": list(VERSE_CYCLE),                   # 8 bars
        "Outro Solo": list(OUTRO_SOLO),                  # 40 bars - 5 cycles
    }

    section_order: list[str] = [
        "Intro",
        "Verse 1A",
        "Verse 1B",
        "Chorus 1",
        "Verse 2A",
        "Verse 2B",
        "Chorus 2",
        "Verse 3A",
        "Verse 3B",
        "Outro Solo",
    ]

    def _retune(source: dict[str, list[str]], mapper) -> dict[str, list[str]]:
        return {name: [mapper(c) for c in chords] for name, chords in source.items()}

    beginner = {name: list(chords) for name, chords in base_sections.items()}

    # Intermediate: classic Eagles voicings - bass inversions over the
    # descending walk so the line is audible under the long sustains.
    inter_map = {
        "Bm": "Bm",
        "F#7": "F#7/A#",
        "A": "A",
        "E": "E/G#",
        "G": "G",
        "D": "D/F#",
        "Em": "Em",
    }
    intermediate = _retune(base_sections, lambda c: inter_map.get(c, c))
    # The F#7 cadential cell at the end of every verse cycle should resolve
    # straight to Bm - keep it as a plain F#7 (root in the bass) so the V-i
    # punch is audible. Only the descending walk F#7 cells inside the cycle
    # use the F#7/A# inversion.
    for sec_name, chords in intermediate.items():
        # Last chord of each 8-bar cycle is the cadential F#7 -
        # restore it to plain F#7 (the inversion is only useful when
        # descending from Bm into A, not when resolving back to Bm/G).
        for cycle_start in range(0, len(chords), CYCLE_BARS):
            tail_index = cycle_start + CYCLE_BARS - 1
            if tail_index < len(chords) and chords[tail_index] == "F#7/A#":
                chords[tail_index] = "F#7"

    # Advanced: maj9 / m9 / 7b9 colors on top of the same Eagles inversions.
    adv_map = {
        "Bm": "Bm9",
        "F#7": "F#7/A#",
        "A": "Aadd9",
        "E": "E/G#",
        "G": "Gmaj9",
        "D": "D/F#",
        "Em": "Em9",
    }
    advanced = _retune(base_sections, lambda c: adv_map.get(c, c))
    # Same cadential treatment - the resolving F#7 at the end of each cycle
    # gets the b9 tension (the iconic Hotel California "altered V" sound).
    for sec_name, chords in advanced.items():
        for cycle_start in range(0, len(chords), CYCLE_BARS):
            tail_index = cycle_start + CYCLE_BARS - 1
            if tail_index < len(chords) and chords[tail_index] == "F#7/A#":
                chords[tail_index] = "F#7b9"

    lyric_cues: dict[str, list[str]] = {
        "Intro": [
            "Solo nylon-string guitar arpeggio over the full 8-chord cycle",
            "Twice through the cycle - unhurried, one chord per bar",
            "Bass walks Bm -> F#/A# -> A -> E/G# -> G -> D/F# -> Em -> F#",
        ],
        "Verse 1A": [
            "'On a dark desert highway...' - narrative entry",
            "Voice rides the same descending 8-chord arc",
            "One chord per bar - keep the storytelling spacious",
        ],
        "Verse 1B": [
            "'There she stood in the doorway...' - second half of verse 1",
            "Same descending cycle, builds toward the chorus",
        ],
        "Chorus 1": [
            "Title hook - 'Welcome to the Hotel California'",
            "Phrase 1 lands on Bm (the 'such a lovely place' settling)",
            "Phrase 2 lifts back to F#7 to launch verse 2",
        ],
        "Verse 2A": [
            "'Her mind is Tiffany twisted...' - third verse part A",
            "Returns to the spacious 8-chord cycle",
        ],
        "Verse 2B": [
            "'So I called up the captain...' - third verse part B",
            "Same form; sets up the second chorus / solo section that follows",
        ],
        "Chorus 2": [
            "Second title-hook chorus - 'Welcome to the Hotel California'",
            "Same G -> D -> F#7 -> Bm voice-leading as Chorus 1",
            "Lifts back to F#7 to launch the final verses",
        ],
        "Verse 3A": [
            "'Mirrors on the ceiling...' - final verse part A",
            "Returns to the spacious descending 8-chord cycle",
        ],
        "Verse 3B": [
            "'Last thing I remember...' - final verse part B",
            "Closing lyrical phrase - sustained build into the extended solo",
        ],
        "Outro Solo": [
            "The iconic dual-guitar solo - twin harmonized leads",
            "Cycles the descending Bm -> F#7 -> A -> E -> G -> D -> Em -> F#7 progression FIVE times",
            "Long-form solo territory: tension/release over the repeating cycle",
            "Improvise with B natural minor / B harmonic minor (F# major over the F#7 cadences)",
            "Melodic-minor color on the F#7b9 cadential bars (Advanced tier)",
        ],
    }

    arrangement_notes = (
        "**B minor, 4/4 laid-back rock (~75 BPM).** Transposed from the "
        "A-minor reference: **Am->Bm, E7->F#7, G->A, D->E, F->G, C->D, Dm->Em**. "
        "The iconic descending 8-chord verse cycle gives **each chord one "
        "bar**: Bm -> F#7 -> A -> E -> G -> D -> Em -> F#7 (8 bars). "
        "The chorus uses the same palette in a new voice-leading shape: "
        "G -> D -> F#7 -> Bm -> G -> D -> Em -> F#7 (also 8 bars / one bar per "
        "chord). Full form (10 sections, 120 bars, about 6:24 in one pass at "
        "75 BPM against the recording's ~6:30): Intro -> Verse 1A -> Verse 1B "
        "-> Chorus 1 -> Verse 2A -> Verse 2B -> Chorus 2 -> Verse 3A -> Verse 3B "
        "-> Outro Solo. The Intro plays the verse cycle **twice** (16 bars of "
        "nylon-guitar arpeggios) before the vocal enters. The **Outro Solo** "
        "repeats the same descending 8-chord cycle **five times total** (40 "
        "bars) - the famous dual-guitar harmonized lead section. Beginner "
        "uses pure triads / dominant sevenths (Bm / F#7 / A / E / G / D / "
        "Em). Intermediate adds the Eagles bass-inversion voice leading - "
        "F#7/A#, E/G#, D/F# - keeping a plain F#7 at the cadential "
        "resolution bars (V -> i / V -> IV). Advanced layers maj9 / m9 "
        "colors and the **F#7b9** altered V for the iconic Hotel California "
        "modal-minor sound. Solo territory: B natural minor + B harmonic "
        "minor (F# major over the F#7 cadences); the Advanced F#7b9 bars "
        "invite F# Phrygian-dominant / melodic-minor lines for the long "
        "outro jam. **One chart bar = one playback bar**; chord-follow "
        "advances one chord per bar."
    )

    return {
        "key": "Bm",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "lyric_cues": lyric_cues,
        "extensions": _ext(
            arrangement_notes=arrangement_notes,
            default_bpm=75,
            default_groove="Rock groove",
            time_signature="4/4",
        ),
    }


def _california_dreamin_chart_pack() -> dict[str, Any]:
    """California Dreamin' — The Mamas & the Papas (C# minor, 4/4 pop, ~112 BPM).

    Transposed from the Am reference chart:

        Am -> C#m     E  -> G#
        G  -> B       Esus4 -> G#sus4
        F  -> A       E7sus4 -> G#7sus4
        C  -> E       Fmaj7 -> Amaj7
        E7 -> G#7

    One list item = one bar. Half-bar changes use ``|`` splits (two beats each
    in 4/4); longer sustains repeat the cell; odd lengths use beat weights
    (e.g. ``C#m:2|A:2`` for half-bar splits inside one bar).
    """

    def _hold(chord: str, bars: int) -> list[str]:
        return [chord] * bars

    def _hb(a: str, b: str) -> str:
        return f"{a}|{b}"

    def _verse_open() -> list[str]:
        return [
            _hb("C#m", "B"),
            _hb("A", "B"),
            "G#sus4",
            "G#sus4",
            _hb("G#", "A"),
            _hb("E", "G#"),
            _hb("C#m", "A"),
            "G#sus4",
            "G#sus4",
            "G#",
            "G#",
        ]

    def _verse_mid() -> list[str]:
        return [
            _hb("C#m", "B"),
            _hb("A", "B"),
            "G#sus4",
            "G#sus4",
            "G#",
            "G#",
        ]

    def _verse_close_v12() -> list[str]:
        return [
            _hb("C#m", "B"),
            _hb("A", "B"),
            *_hold("G#sus4", 4),
        ]

    def _verse_close_v3() -> list[str]:
        return [
            _hb("C#m", "B"),
            _hb("A", "B"),
            "C#m:2",
        ]

    verse_12 = _verse_open() + _verse_mid() + _verse_close_v12()
    verse_3 = _verse_open() + _verse_mid() + _verse_close_v3()

    intro = _hold("C#m", 3) + ["G#sus4"]

    instrumental = [
        *_hold("C#m", 11),
        _hb("C#m", "A"),
        _hb("E", "G#7"),
        _hb("C#m", "A"),
        "G#7sus4",
        "G#7sus4",
        "G#7",
        "G#7",
        _hb("C#m", "B"),
        _hb("A", "B"),
        "G#sus4",
        "G#sus4",
        "G#7",
        "G#7",
        _hb("C#m", "B"),
        _hb("A", "B"),
        "G#sus4",
        "G#sus4",
        "G#",
        "G#",
    ]

    outro = [
        _hb("B", "A"),
        _hb("B", "C#m"),
        _hb("B", "A"),
        "B:2",
        *_hold("G#sus4", 4),
        *_hold("C#m", 2),
    ]

    base_sections: dict[str, list[str]] = {
        "Intro": intro,
        "Verse 1": list(verse_12),
        "Verse 2": list(verse_12),
        "Instrumental": instrumental,
        "Verse 3": list(verse_3),
        "Outro": outro,
    }

    section_order = [
        "Intro",
        "Verse 1",
        "Verse 2",
        "Instrumental",
        "Verse 3",
        "Outro",
    ]

    def _map_token(token: str, mapper: dict[str, str]) -> str:
        if "|" in token:
            return "|".join(_map_token(part, mapper) for part in token.split("|"))
        if ":" in token:
            chord, weight = token.split(":", 1)
            return f"{mapper.get(chord, chord)}:{weight}"
        return mapper.get(token, token)

    def _retune(source: dict[str, list[str]], mapper: dict[str, str]) -> dict[str, list[str]]:
        return {
            name: [_map_token(c, mapper) for c in chords]
            for name, chords in source.items()
        }

    beginner = {name: list(chords) for name, chords in base_sections.items()}

    inter_map = {
        "C#m": "C#m7",
        "B": "B",
        "A": "A",
        "E": "E",
        "G#": "G#",
        "G#sus4": "G#sus4",
        "G#7": "G#7",
        "G#7sus4": "G#7sus4",
        "Amaj7": "Amaj7",
    }
    intermediate = _retune(base_sections, inter_map)

    adv_map = {
        "C#m": "C#m9",
        "B": "Badd9",
        "A": "A6",
        "E": "E/G#",
        "G#": "G#7sus4",
        "G#sus4": "G#sus4",
        "G#7": "G#7",
        "G#7sus4": "G#7sus4",
        "Amaj7": "Amaj7",
    }
    advanced = _retune(base_sections, adv_map)

    lyric_cues = {
        "Intro": ["windy minor arpeggio — C#m sus lift into Verse 1"],
        "Verse 1": ["All the leaves are brown… — half-bar bass walk C#m–B–A–B"],
        "Verse 2": ["Second verse — same harmonic rhythm as Verse 1"],
        "Instrumental": ["flute / break — G#7sus4–G#7 turn before final verse"],
        "Verse 3": ["Final verse — short tag on C#m into Outro"],
        "Outro": ["B–A–B cadence — long G#sus4 fade on C#m"],
    }

    arrangement_notes = (
        "**C# minor (concert), 4/4, ~112 BPM.** Transposed from the Am "
        "reference: **Am→C#m, G→B, F→A, C→E, E→G#, E7→G#7, Esus4→G#sus4, "
        "E7sus4→G#7sus4, Fmaj7→Amaj7**. Verses use quick **half-bar** root motion "
        "(``C#m|B``, ``A|B``) with **2-bar G#sus4** pads and **G#** sustains. "
        "Verse 3 ends on a **half-bar C#m** tag (``C#m:2``) then moves straight "
        "into the Outro (**B|A**, **B|C#m**, **B|A**, half-bar **B**, **4 bars "
        "G#sus4**, **2 bars C#m**). Full form: Intro → Verse 1 → Verse 2 → "
        "Instrumental → Verse 3 → Outro. **One chart bar = one playback bar**; "
        "pipe tokens are in-bar half-bar splits."
    )

    return {
        "key": "C#m",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "lyric_cues": lyric_cues,
        "extensions": _ext(
            arrangement_notes=arrangement_notes,
            default_bpm=112,
            default_groove="Pop groove",
            time_signature="4/4",
            harmonic_analysis={
                "progression_summary": (
                    "C#m folk-pop minor; B–A bass walk; G#sus4 / G#7 color "
                    "in instrumental and outro"
                ),
                "scale_suggestions": {
                    "C#m": ["C# natural minor", "C# harmonic minor over G#7"],
                },
                "concert_key": "C#m",
            },
        ),
    }


def _journey_believin_chart_pack() -> dict[str, Any]:
    """Don't Stop Believin' - Journey (E major, 4/4 arena rock).

    Section-by-section chart. **One list item = one bar.**

    Most chords hold for **1 bar**; the anthem choruses hold the A/E pedal
    for **2 bars** per chord, with the climactic tag using 1-bar / 3-bar
    mixes. The classic Journey 8-bar piano pattern is two halves:

        E(1) -> B(1) -> C#m(1) -> A(1)        (the iconic first half)
        E(1) -> B(1) -> G#m(1) -> A(1)        (the iconic second half)

    Verses, Interlude 1, Verse 3, Guitar Solo and the Outro all use this
    8-bar cycle. At ~119 BPM a bar is ~2 s, so the piano intro is eight
    chords in ~16 s and one pass is 125 bars (~4:12 against the 4:11
    recording). Earlier packs held every chord twice as long (239 bars,
    ~8:00 per pass).
    """

    def _hold(chord: str, bars: int) -> list[str]:
        return [chord] * bars

    # --- Shared engines ---
    JOURNEY_HALF_A = (
        _hold("E", 1) + _hold("B", 1) + _hold("C#m", 1) + _hold("A", 1)
    )  # 4 bars - the iconic first half
    JOURNEY_HALF_B = (
        _hold("E", 1) + _hold("B", 1) + _hold("G#m", 1) + _hold("A", 1)
    )  # 4 bars - second half swaps G#m for C#m
    JOURNEY_CYCLE = list(JOURNEY_HALF_A) + list(JOURNEY_HALF_B)  # 8 bars

    # --- Sections ---
    intro = list(JOURNEY_CYCLE)                            # 8 bars
    verse_1 = list(JOURNEY_CYCLE) + list(JOURNEY_CYCLE)    # 16 bars (2x)
    interlude_1 = list(JOURNEY_CYCLE)                      # 8 bars
    verse_2 = list(JOURNEY_CYCLE)                          # 8 bars

    # Chorus 1 - long-sustain A/E pedal anthem ending with a 6-bar tag
    chorus_1 = (
        _hold("A", 2) + _hold("E", 2)                       # 4
        + _hold("A", 2) + _hold("E", 2)                     # 4
        + _hold("A", 2) + _hold("E", 2)                     # 4
        + _hold("A", 2)                                     # 2
        + _hold("B", 1) + _hold("E", 1) + _hold("B", 1) + _hold("A", 3)  # 6
    )  # 20 bars

    interlude_2 = list(JOURNEY_HALF_A)                     # 4 bars (single half)
    verse_3 = list(JOURNEY_CYCLE) + list(JOURNEY_CYCLE)    # 16 bars (2x)

    # Chorus 2 - same anthem body, ends on a 5-bar tag that sets up the solo
    chorus_2 = (
        _hold("A", 2) + _hold("E", 2)                       # 4
        + _hold("A", 2) + _hold("E", 2)                     # 4
        + _hold("A", 2) + _hold("E", 2)                     # 4
        + _hold("A", 2)                                     # 2
        + _hold("B", 1) + _hold("E", 1) + _hold("B", 3)     # 5
    )  # 19 bars

    guitar_solo = list(JOURNEY_CYCLE)                      # 8 bars (1 cycle)

    outro = (
        list(JOURNEY_CYCLE)                                 # 8
        + list(JOURNEY_CYCLE)                               # 8
        + _hold("E", 1) + _hold("B", 1)                     # 2 (final tag)
    )  # 18 bars

    # Beginner = pure open triads (E, B, C#m, A, G#m) - the user's reference.
    base_sections: dict[str, list[str]] = {
        "Intro": intro,
        "Verse 1": verse_1,
        "Interlude 1": interlude_1,
        "Verse 2": verse_2,
        "Chorus 1": chorus_1,
        "Interlude 2": interlude_2,
        "Verse 3": verse_3,
        "Chorus 2": chorus_2,
        "Guitar Solo / Interlude": guitar_solo,
        "Outro": outro,
    }

    section_order: list[str] = [
        "Intro",
        "Verse 1",
        "Interlude 1",
        "Verse 2",
        "Chorus 1",
        "Interlude 2",
        "Verse 3",
        "Chorus 2",
        "Guitar Solo / Interlude",
        "Outro",
    ]

    def _retune(source: dict[str, list[str]], mapper) -> dict[str, list[str]]:
        return {name: [mapper(c) for c in chords] for name, chords in source.items()}

    beginner = {name: list(chords) for name, chords in base_sections.items()}

    # Intermediate canonical Journey voicings: arena open shapes with bass
    # inversions on B (B/D#) and E (E/G#) that give the rolling piano feel.
    inter_map = {
        "E": "E",
        "B": "B/D#",
        "C#m": "C#m7",
        "A": "Aadd9",
        "G#m": "G#m7",
    }
    intermediate = _retune(base_sections, lambda c: inter_map.get(c, c))
    # The 1-bar B cadential tag bars should punch as a plain B (not the
    # inversion). Restore them to the pure triad after the map pass.
    for chorus_name in ("Chorus 1", "Chorus 2"):
        seq = intermediate[chorus_name]
        for i, ch in enumerate(seq):
            if i >= 14 and ch == "B/D#":
                seq[i] = "B"

    # Advanced: extension-rich anthem voicings - mapped from the pure triads.
    adv_map = {
        "E": "Eadd9",
        "B": "B/D#",
        "C#m": "C#m9",
        "A": "Amaj9",
        "G#m": "G#m9",
    }
    advanced = _retune(base_sections, lambda c: adv_map.get(c, c))
    # Cadential tag uses B13sus for the big anthem lift.
    for chorus_name in ("Chorus 1", "Chorus 2"):
        seq = advanced[chorus_name]
        for i, ch in enumerate(seq):
            if i >= 14 and ch == "B/D#":
                seq[i] = "B13sus"

    lyric_cues: dict[str, list[str]] = {
        "Intro": [
            "Iconic piano intro - 8 bars, one chord per bar (about 16 s)",
            "Bass walks E -> B (D#) -> C#m -> A under the right-hand chord pattern",
        ],
        "Verse 1": [
            "'Just a small-town girl, livin' in a lonely world...'",
            "Vocals enter on the same 8-bar cycle, then repeat the cycle once more",
        ],
        "Interlude 1": [
            "Instrumental link - bass and piano hold the groove for one cycle",
        ],
        "Verse 2": [
            "'A singer in a smoky room...'",
            "Single 8-bar cycle this time; tension builds toward the chorus",
        ],
        "Chorus 1": [
            "Anthem chorus - 'Don't stop believin'...'",
            "A/E pedal pattern with 2-bar holds; lift on the final B / E / B / A tag",
        ],
        "Interlude 2": [
            "Short 4-bar interlude - just the first half of the Journey cycle",
            "Resets the groove before the big finish builds",
        ],
        "Verse 3": [
            "'Working hard to get my fill...' - two full cycles",
            "Crowd-singalong territory: keep the dynamics broad",
        ],
        "Chorus 2": [
            "Second anthem chorus",
            "Tag ends on B (1) / E (1) / B (3) to launch the guitar solo",
        ],
        "Guitar Solo / Interlude": [
            "Neal Schon-style arena solo over one 8-bar cycle",
            "Stay on E mixolydian / E major pentatonic; phrase across the bar lines",
        ],
        "Outro": [
            "Final repeated chorus tag - two full Journey cycles",
            "Tag fade on E (1) / B (1) - the song never truly cadences",
        ],
    }

    arrangement_notes = (
        "**E major, 4/4 arena rock (~119 BPM).** Driving piano + drums groove "
        "built on the classic Journey 8-bar cycle, **one chord per bar**: "
        "E -> B -> C#m -> A || E -> B -> G#m -> A. The choruses break into the "
        "**A/E pedal anthem** with **2-bar holds** plus a climactic tag. One "
        "pass is **125 bars (about 4:12 at 119 BPM)**, matching the 4:11 "
        "recording; the piano intro is eight chords in about 16 s. "
        "Form (10 sections): Intro (8) -> Verse 1 (16) -> Interlude 1 (8) -> "
        "Verse 2 (8) -> Chorus 1 (20) -> Interlude 2 (4) -> Verse 3 (16) -> "
        "Chorus 2 (19) -> Guitar Solo / Interlude (8) -> Outro (18). "
        "**Chorus 1** ends with B(1) / E(1) / B(1) / A(3); "
        "**Chorus 2** ends with B(1) / E(1) / B(3) to set up the solo (the "
        "1-bar tag cells are unchanged from the earlier chart; their exact "
        "placement is not source-verified). The "
        "**Outro** is two full Journey cycles plus an E(1) / B(1) fade tag - "
        "the song never truly resolves, which is part of why it works. "
        "Beginner uses pure open triads (E / B / C#m / A / G#m). Intermediate "
        "adds the canonical arena voicings: B/D# bass inversion, C#m7, Aadd9, "
        "G#m7 - with plain B for the cadential 1-bar tags. Advanced opens up "
        "to maj9 / m9 colors (Eadd9, C#m9, Amaj9, G#m9) and B13sus on the "
        "chorus tag for the big anthem lift. **One chart bar = one playback "
        "bar.**"
    )

    return {
        "key": "E",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "lyric_cues": lyric_cues,
        "extensions": _ext(
            arrangement_notes=arrangement_notes,
            default_bpm=119,
            default_groove="Rock groove",
            time_signature="4/4",
        ),
    }


def _photograph_chart_pack() -> dict[str, Any]:
    """Photograph — Ed Sheeran (E major, 4/4 modern acoustic pop ballad).

    Transposed from the C-major reference: **C → E, Am → C#m, G → B, F → A**.

    Harmonic rhythm (one list item = one bar):
      * Intro / Verse / Chorus / Bridge / Outro: each chord = **2 bars**.
      * Pre-Chorus: each chord = **1 bar**.

    At 108 BPM this plays 116 bars (about 4:18) against the 4:19 recording;
    holding every chord twice as long (232 bars) ran 8:36 per pass.
    """

    def _hold(chord: str, bars: int) -> list[str]:
        return [chord] * bars

    def _build(tonic: str, sub_med: str, dom: str, sub: str) -> dict[str, list[str]]:
        """Assemble all sections from the four functional roles.

        Roles (E major):
            tonic   = E  (I)
            sub_med = C#m (vi)
            dom     = B  (V)
            sub     = A  (IV)
        """
        intro = (
            _hold(tonic, 2) + _hold(sub_med, 2) + _hold(dom, 2) + _hold(sub, 2)
        )  # 8 bars

        verse_line = (
            _hold(tonic, 2) + _hold(sub_med, 2) + _hold(dom, 2) + _hold(sub, 2)
        )
        verse = verse_line * 2  # 16 bars

        pre_chorus_line = (
            _hold(sub_med, 1) + _hold(sub, 1) + _hold(tonic, 1) + _hold(dom, 1)
        )
        pre_chorus = pre_chorus_line * 2  # 8 bars

        chorus_line = (
            _hold(tonic, 2) + _hold(dom, 2) + _hold(sub_med, 2) + _hold(sub, 2)
        )
        chorus_1 = chorus_line + _hold(tonic, 2)  # 10 bars (single tag)
        chorus_2 = chorus_line * 2  # 16 bars
        chorus_3 = chorus_line * 3  # 24 bars

        bridge = (
            _hold(sub_med, 2) + _hold(sub, 2) + _hold(tonic, 2) + _hold(dom, 2)
        )  # 8 bars

        outro = _hold(tonic, 2)  # 2 bars

        return {
            "Intro": intro,
            "Verse 1": list(verse),
            "Pre-Chorus 1": list(pre_chorus),
            "Chorus 1": list(chorus_1),
            "Verse 2": list(verse),
            "Pre-Chorus 2": list(pre_chorus),
            "Chorus 2": list(chorus_2),
            "Bridge": bridge,
            "Chorus 3": list(chorus_3),
            "Outro": outro,
        }

    # Three tiers — same shape, different voicings.
    beginner = _build("E", "C#m", "B", "A")
    intermediate = _build("Eadd9", "C#m7", "Bsus4", "Aadd9")
    advanced = _build("Emaj9", "C#m11", "B11sus", "Amaj9")

    section_order = [
        "Intro",
        "Verse 1",
        "Pre-Chorus 1",
        "Chorus 1",
        "Verse 2",
        "Pre-Chorus 2",
        "Chorus 2",
        "Bridge",
        "Chorus 3",
        "Outro",
    ]

    lyric_cues: dict[str, list[str]] = {
        "Intro": [
            "Instrumental — solo acoustic + percussion swell",
            "Establish the E → C#m → B → A loop with long sustained chords",
        ],
        "Verse 1": [
            "Story opener — 'Loving can hurt…'",
            "Each chord rings for 2 bars; let the lyric breathe",
        ],
        "Pre-Chorus 1": [
            "Tension lift — 'So you can keep me…'",
            "Faster harmonic rhythm (1-bar changes) builds toward the chorus",
        ],
        "Chorus 1": [
            "Title hook — 'We keep this love in a photograph'",
            "First chorus ends on a single 2-bar tonic to settle",
        ],
        "Verse 2": [
            "Reflective verse — 'Loving can heal…'",
            "Same 2-bar-per-chord pattern as Verse 1",
        ],
        "Pre-Chorus 2": [
            "Second tension lift — pre-chorus mirrors the first",
            "Builds into a longer, more emotional Chorus 2",
        ],
        "Chorus 2": [
            "Repeated title hook with a full second pass — no early tag",
        ],
        "Bridge": [
            "Quiet pull-back — 'And if you hurt me…'",
            "Starts on C#m for emotional darkness, lifts through A → E → B",
        ],
        "Chorus 3": [
            "Final triple chorus — biggest emotional peak",
            "Three full passes of the E → B → C#m → A cycle",
        ],
        "Outro": [
            "Two-bar E to close — 'When I'm away, I will remember…'",
        ],
    }

    arrangement_notes = (
        "**E major, 4/4 modern acoustic pop ballad (~108 BPM).** Transposed "
        "from the C-major reference: **C → E, Am → C#m, G → B, F → A**. "
        "Unhurried harmonic rhythm: every chord rings for **2 bars** in "
        "Intro / Verses / Choruses / Bridge / Outro; only the **Pre-Choruses** "
        "change chord **every bar** to lift the energy. One pass is "
        "**116 bars** (about 4:18 at 108 BPM, matching the 4:19 recording). "
        "Form (10 sections): Intro (8) → "
        "Verse 1 (16) → Pre-Chorus 1 (8) → Chorus 1 (10) → Verse 2 (16) → "
        "Pre-Chorus 2 (8) → Chorus 2 (16) → Bridge (8) → Chorus 3 (24) → "
        "Outro (2). Chorus 1 ends on a single 2-bar tonic; Chorus 2 is a full "
        "double pass; Chorus 3 is a triple-chorus climax. Bridge starts on the vi (C#m) "
        "for emotional darkness before returning to the tonic. "
        "Beginner uses open triads (E / C#m / B / A); Intermediate adds the "
        "Ed Sheeran signature add9 / sus / m7 colors (Eadd9, C#m7, Bsus4, "
        "Aadd9); Advanced opens up to maj9 / m11 / 11sus for sustained-pad "
        "voicings. Guitar players should think strum-and-let-ring; piano "
        "should sustain LH voicings beneath floating RH dyads; horns work "
        "best with long vocal-style phrases that float across the bar lines."
    )

    return {
        "key": "E",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "lyric_cues": lyric_cues,
        "extensions": _ext(
            arrangement_notes=arrangement_notes,
            default_bpm=108,
            default_groove="Modern Acoustic Pop Ballad",
            time_signature="4/4",
        ),
    }


def _say_chart_pack() -> dict[str, Any]:
    """Say — John Mayer (B♭ major original key, pop ballad, 4/4; the G-shape chart is played with a capo on fret 3).

    One list item = one bar, and the record puts **two chords in a bar**. Intro
    **B♭ | B♭sus4 | B♭ | B♭sus4/C** (one chord per bar, twice). Main loop is the
    two bars **B♭ E♭ | Gm F** with **E♭** and **F** pushed an eighth early;
    bridge **Cm | E♭ F** with pushed **F**; final chorus **Gm B♭ | E♭7** (×8)
    with pushed **B♭**.

    Bar grid corrected in W21 — see the note on SAY_MAIN_LOOP in
    song_catalog/lyric_chord_charts.py for the source and the arithmetic.
    """
    from song_catalog.lyric_chord_charts import (
        SAY_BRIDGE_BARS,
        SAY_CHART,
        SAY_FINAL_CHORUS_LOOP,
        SAY_INTRO_BARS,
        SAY_INTRO_PATTERN_BARS,
        SAY_MAIN_LOOP,
    )

    # Beginner keeps the record's harmonic rhythm (two chords to a bar) but
    # drops the pushes and the added colours, so the bar grid still lines up
    # with the backing and the chord-follow display.
    main_loop_simple = ["Bb|Eb", "Gm|F"]
    intro = list(SAY_INTRO_BARS)                  # 8 bars
    verse8 = list(SAY_MAIN_LOOP) * 4              # 8 bars - the source's "Verse (8 bars), 4x"
    chorus8 = list(SAY_MAIN_LOOP) * 4             # 8 bars
    turnaround = list(SAY_MAIN_LOOP)              # 2 bars
    bridge = list(SAY_BRIDGE_BARS)                # 8 bars
    final_chorus = list(SAY_FINAL_CHORUS_LOOP) * 8  # 16 bars

    intermediate = {
        "Intro": intro,
        "Verse 1": list(verse8),
        "Chorus 1": list(chorus8),
        "Turnaround 1": list(turnaround),
        "Verse 2": list(verse8),
        "Chorus 2": list(chorus8),
        "Turnaround 2": list(turnaround),
        "Bridge": bridge,
        "Turnaround 3": list(turnaround),
        "Verse 3": list(verse8),
        "Final Chorus": list(final_chorus),
    }
    # Beginner carries the SAME bar counts as the other tiers, so switching
    # level never changes the song's form and the backing, lead sheet and
    # chord-follow stay in step. Only the chords are made easier: no pushes,
    # no added colours. (Before W21 the Beginner verse was a single loop pass
    # against the Intermediate verse's four, which made Beginner a different
    # song rather than an easier one.)
    beginner = {
        "Intro": list(SAY_INTRO_BARS),
        "Verse 1": list(main_loop_simple) * 4,
        "Chorus 1": list(main_loop_simple) * 4,
        "Turnaround 1": list(main_loop_simple),
        "Verse 2": list(main_loop_simple) * 4,
        "Chorus 2": list(main_loop_simple) * 4,
        "Turnaround 2": list(main_loop_simple),
        "Bridge": ["Cm", "Eb|F"] * 3 + ["Eb", "Eb|F"],
        "Turnaround 3": list(main_loop_simple),
        "Verse 3": list(main_loop_simple) * 4,
        "Final Chorus": ["Gm|Bb", "Eb7"] * 8,
    }
    section_order = list(intermediate.keys())
    guitar_tabs = {
        "Bb": "x13331",
        "Bbsus4": "x13341",
        "Bbsus4/C": "x33341",
        "Eb": "x68886",
        "Gm": "355333",
        "F": "133211",
        "Cm": "x35543",
        "Eb7": "x68686",
    }
    return {
        "key": "Bb",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=intermediate,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "guitar_tabs": guitar_tabs,
        "lyric_cues": {
            "Intro": ["Instrumental — B♭ · E♭ · Gm · F"],
            "Verse 1": [
                "Take all of your wasted honor",
                "Every little past frustration",
                "Take all of your so-called problems",
                "Better put 'em in quotations",
            ],
            "Chorus 1": [
                "Even if your hands are shaking",
                "And your faith is broken",
                "Even if your eyes are closing",
                "Say it anyway",
            ],
            "Verse 2": ["Second verse — same B♭ · E♭ · Gm · F loop"],
            "Chorus 2": ["Chorus lift — same loop, more energy"],
            "Bridge": [
                "Walking like a one man army",
                "Fighting with the shadows in your head",
                "Living out the same old moment",
                "Knowing that it's all a waste of time",
            ],
            "Verse 3": ["Third verse — return to main loop"],
            "Final Chorus": ["Say what you need to say — Gm · B♭ · E♭7 hold"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**B♭ major** pop ballad (**4/4**, mid-tempo, straight 8ths); published "
                "original key B♭ (Hooktheory, Musicnotes) — guitar charts read it in "
                "**G shapes with a capo on fret 3**. "
                "Intro **B♭ | B♭sus4 | B♭ | B♭sus4/C** (one chord per bar, twice). "
                "The record puts **two chords in a bar**: the main loop is the two "
                "bars **B♭ E♭ | Gm F**, with **E♭** and **F** pushed an eighth "
                "early (`:2|:2p`). Form: **Intro** → **Verse 1** → **Chorus 1** "
                "→ **Turnaround** → **Verse 2** → **Chorus 2** → **Turnaround** "
                "→ **Bridge** (**Cm–Cm–E♭–F** ×3 with pushed **F**, then "
                "**E♭–E♭–E♭–F**) → **Turnaround** → **Verse 3** → **Final Chorus** "
                "(**Gm–B♭ / E♭7**, eight times, **B♭** pushed early). Backing "
                "intensity builds on successive choruses; final chorus is the peak. "
                "BAR GRID CORRECTED (W21): the chart was written at half-bar "
                "granularity, so one pass ran 156 bars = 7:36 at 82 BPM against a "
                "3:49 single. The lyric-and-chord sheet this song is charted from "
                "writes the verse as `|Bb Eb | Gm F |` repeated 4x and labels it a "
                "**8-bar verse** - two chords to a bar. Regridded to that: 78 bars "
                "= 3:48. Tempo (82, matching the Musicnotes metronome mark; "
                "Hooktheory reads 89), key, chord identities and the pushes are "
                "unchanged; the pushes are re-expressed on the halved grid. "
                "Section repeat counts themselves remain unverified beyond the "
                "verse and chorus the sheet labels."
            ),
            default_bpm=82,
            default_groove="Ballad",
            time_signature="4/4",
            capo_note="Capo 3 (G-shape chart) · concert key B♭ major",
            lyric_chord_chart=SAY_CHART,
        ),
    }


def _scientist_chart_pack() -> dict[str, Any]:
    """The Scientist — Coldplay (F major concert, piano ballad, 4/4).

    The chart is built in the capo-3 guitar shapes (Bm7 · G · D · Dsus2) that
    most tab sites print, then transposed up a minor third to the key the
    record actually sounds in, **F major**: Dm7 · Bb · F · Fsus2 (vi–IV–I).
    Dm7 opens the loop, which is why the song is often mislabelled D minor,
    but the tonic is F and the only V chord, C, arrives at the end.

    One list item = one bar unless token uses ``|`` for an in-bar split
    (e.g. ``F|Fmaj7`` = two beats each). **N.C.** bars are true tacet.
    Preserve slash colors: **C/F · F6/9 · C/G · Csus4 · Fsus2/E**.
    """
    from music_theory import transpose_sections_dict

    verse_loop = ["Bm7", "G", "D", "Dsus2"]
    chorus = [
        "G",
        "D",
        "Dsus2",
        "A/D",
        "D6/9",
        "A/E",
        "Asus4",
        "A",
    ]
    ending_loop = ["Bm7", "G", "D", "D"]

    intermediate = {
        "Intro": verse_loop * 2,
        "Verse 1": verse_loop * 4,
        "Chorus 1": list(chorus),
        "N.C. 1": ["N.C."],
        "Instrumental 1": [
            "D",
            "G",
            "D",
            "D|Dmaj7",
            "Bm7",
            "G",
            "D",
            "Dsus2",
        ],
        "Verse 2": verse_loop * 3 + ["Bm7", "G", "D", "Dsus2/C#"],
        "Chorus 2": list(chorus),
        "N.C. 2": ["N.C."],
        "Instrumental 2": ["D", "G", "D", "D"],
        "Ending": ending_loop * 4,
        "Final Tag": ["Bm7", "G", "D"],
    }

    def _beg(ch: str) -> str:
        return (
            ch.replace("Dsus2/C#", "Dsus2")
            .replace("D6/9", "D")
            .replace("Dsus2", "D")
            .replace("A/D", "A")
            .replace("A/E", "A")
            .replace("Asus4", "A")
            .replace("D|Dmaj7", "D")
            .replace("Bm7", "Bm")
        )

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }
    # Capo-3 shapes -> sounding key. Guitar reading stays in the capo note.
    intermediate = transpose_sections_dict(intermediate, "D", "F")
    beginner = transpose_sections_dict(beginner, "D", "F")
    section_order = list(intermediate.keys())
    scale_hints = {
        "Dm7": ["D Aeolian", "D Minor Pentatonic"],
        "Bb": ["Bb Major", "Bb Lydian"],
        "F": ["F Major"],
        "Fsus2": ["F Major"],
        "Fsus2/E": ["F Major"],
        "C/F": ["C Mixolydian"],
        "F6/9": ["F Major"],
        "C/G": ["C Mixolydian"],
        "Csus4": ["C Mixolydian"],
        "C": ["C Mixolydian"],
        "Fmaj7": ["F Ionian", "F Lydian"],
    }
    return {
        "key": "F",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=intermediate,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Coldplay",
        "lyric_cues": {
            "Intro": ["Piano intro — Dm7 · Bb · F · Fsus2"],
            "Verse 1": ["Come up to meet you, tell you I'm sorry…"],
            "Chorus 1": ["Nobody said it was easy…"],
            "N.C. 1": ['N.C. — "Take me back to the start"'],
            "Instrumental 1": ["Instrumental — F · Bb · F · F/Fmaj7"],
            "Verse 2": ["Second verse — walk down to Fsus2/E"],
            "Chorus 2": ["Chorus lift — wider strings, gentle drums"],
            "N.C. 2": ['N.C. — "I\'m going back to the start"'],
            "Instrumental 2": ["Short instrumental — emotional piano focus"],
            "Ending": ["Outro loop — gradually thin instrumentation"],
            "Final Tag": ["Final Dm7 · Bb · F — let the chord ring"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**F major** (concert, the recording's key) piano ballad "
                "(**4/4**, ~73 BPM). Guitarists read it as **Bm7 · G · D · "
                "Dsus2** shapes with a **capo on fret 3**; the chart stores the "
                "sounding chords. Preserve **Dm7 · Bb · F · Fsus2 · C/F · F6/9 · "
                "C/G · Csus4 · C · Fmaj7 · Fsus2/E** — do not simplify slash "
                "colors. The loop starts on **Dm7** (vi), not the tonic. "
                "Verse: sparse piano; chorus: gentle lift with soft strings; "
                "ending fades to a **Dm7–Bb–F** tag. Backing: piano primary, "
                "soft strings, bass, light brushes, ambient pads — avoid "
                "heavy rock guitars. Karaoke- and lyric-focused practice "
                "friendly; emotional dynamic shaping for performance mode."
            ),
            default_bpm=73,
            default_groove="Ballad",
            time_signature="4/4",
            concert_key="F",
            guitar_friendly_key="D",
            capo_note="Capo 3 (Bm7-G-D-Dsus2 shapes) · concert key F major",
            vocal_showcase=True,
            coldplay_piano_ballad=True,
            repertoire_tags=[
                "Coldplay",
                "Piano Ballad",
                "Alternative Rock",
                "Emotional Ballad",
                "Karaoke Friendly",
                "Vocal Showcase",
            ],
            harmonic_analysis={
                "progression_summary": (
                    "F major: Dm7–Bb–F–Fsus2 verse loop (vi–IV–I); chorus "
                    "slash walk C/F → F6/9 → C/G → Csus4 → C (V arrives last). "
                    "Guitar reads it as Bm7–G–D–Dsus2 with capo 3"
                ),
                "scale_suggestions": scale_hints,
            },
        ),
    }


def _blue_bossa_chart_pack() -> dict[str, Any]:
    """Blue Bossa — Kenny Dorham (C minor, bossa nova, 4/4, 16-bar).

    Classic A/B: **Cm7–Fm7–Dm7b5–G7(♯5)–Cm7** then
    **Ebm7–Ab7–Dbmaj7–Dm7b5–G7–Cm7**. One list item = one bar.
    """
    section_a = ["Cm7", "Cm7", "Fm7", "Fm7", "Dm7b5", "G7#5", "Cm7", "Cm7"]
    section_b = ["Ebm7", "Ab7", "Dbmaj7", "Dbmaj7", "Dm7b5", "G7", "Cm7", "Cm7"]
    head = list(section_a) + list(section_b)

    intermediate = {
        "Section A": list(section_a),
        "Section B": list(section_b),
        "Head": list(head),
        "Solo": list(head) * 2,
        "Outro": ["Dm7b5", "G7", "Cm7", "Cm7"],
    }

    def _beg(ch: str) -> str:
        return (
            ch.replace("G7#5", "G7")
            .replace("Dm7b5", "Dm")
            .replace("Dbmaj7", "Db")
            .replace("Ebm7", "Ebm")
            .replace("Fm7", "Fm")
            .replace("Cm7", "Cm")
            .replace("Ab7", "Ab")
        )

    beginner = {name: [_beg(c) for c in chords] for name, chords in intermediate.items()}

    def _adv(ch: str) -> str:
        mapping = {
            "Cm7": "Cm9",
            "Fm7": "Fm9",
            "Dm7b5": "Dm7b5",
            "G7#5": "G7#5",
            "G7": "G7b9",
            "Ebm7": "Ebm9",
            "Ab7": "Ab13",
            "Dbmaj7": "Dbmaj9",
        }
        return mapping.get(ch, ch)

    advanced = {name: [_adv(c) for c in chords] for name, chords in intermediate.items()}
    section_order = list(intermediate.keys())
    scale_hints = {
        "Cm7": ["C Dorian", "C Minor Pentatonic", "C Blues Scale"],
        "Fm7": ["F Dorian"],
        "Dm7b5": ["D Locrian", "D Locrian ♮2"],
        "G7#5": ["G Whole Tone", "G Altered"],
        "G7": ["G Mixolydian", "G Altered", "G Half-Whole Diminished"],
        "Ebm7": ["Eb Dorian"],
        "Ab7": ["Ab Mixolydian"],
        "Dbmaj7": ["Db Ionian", "Db Lydian"],
    }
    return {
        "key": "Cm",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Kenny Dorham",
        "lyric_cues": {
            "Section A": ["Head — lighter comping, melody space"],
            "Section B": ["Bridge — major ii–V–I to Dbmaj7"],
            "Head": ["Full 16-bar head — bossa ~135 BPM"],
            "Solo": ["Solo — stronger rhythm section, active bass"],
            "Outro": ["ii–V–i turnaround tag on Cm7"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**C minor** jazz standard (**4/4**). Bossa feel **130–140 BPM** "
                "(default **135**); **Jazz swing** groove for **160–180** readings. "
                "Preserve **Cm7 · Dm7b5 · G7 · G7#5 · Fm7 · Ebm7 · Ab7 · Dbmaj7**. "
                "Recognize **Dm7b5–G7–Cm7** as minor **ii–V–i** and "
                "**Ebm7–Ab7–Dbmaj7** as major **ii–V–I**. Backing styles: "
                "bossa (nylon guitar, shaker, piano comp), jazz trio, or "
                "Latin combo. Core repertoire alongside Autumn Leaves, "
                "Satin Doll, ATTYA, Fly Me to the Moon, Take the A Train."
            ),
            # The chart pack's extensions REPLACE the base record's, so the
            # Latin membership has to be here as well as on the base record -
            # setting it only there is silently dropped.
            additional_genres=["Latin"],
            default_bpm=135,
            default_groove="Bossa nova",
            time_signature="4/4",
            form="16-bar AABA-style (8 + 8)",
            jazz_standard_flagship=True,
            repertoire_tags=[
                "Jazz Standard",
                "Bossa Nova",
                "Latin Jazz",
                "Saxophone Friendly",
                "Piano Friendly",
                "Guitar Friendly",
                "Improvisation Study",
                "Essential Jazz Repertoire",
            ],
            harmonic_analysis={
                "progression_summary": (
                    "Minor ii–V–i (Dm7b5–G7–Cm7); major ii–V–I "
                    "(Ebm7–Ab7–Dbmaj7)"
                ),
                "scale_suggestions": scale_hints,
                "turnarounds": ["Dm7b5–G7–Cm7", "Ebm7–Ab7–Dbmaj7"],
            },
        ),
    }


def _nysom_chart_pack() -> dict[str, Any]:
    """New York State of Mind — Billy Joel (C major, jazz piano ballad, 4/4).

    One list item = one bar. Tokens with ``|`` (e.g. ``Gm7|C7``) are in-bar
    half-bar splits (two beats each in 4/4).
    """
    intro_head = ["Dm9", "Abmaj7/Bb", "Dm9", "Em7", "F", "Dm9", "F/G"]
    intro_tail = [
        "C",
        "E7",
        "Am7",
        "Gm7|C7",
        "F",
        "A7",
        "Dm",
        "Bb9",
        "C",
        "E7/B",
        "Am7",
        "C/G",
        "F",
        "C/E",
        "D9",
        "C/F",
        "F/G",
        "Am7",
        "D9",
        "Am",
        "G",
        "F/G",
    ]
    verse1 = [
        "C",
        "E7",
        "Am7",
        "Gm7|C7",
        "F",
        "A7",
        "Dm",
        "Bb9",
        "C",
        "E7/B",
        "Am7",
        "C/G",
        "F",
        "C/E",
        "D7",
        "C/F",
        "F/G",
        "Am",
        "D7",
        "Am",
        "G",
        "F/G",
    ]
    verse2 = [
        "C",
        "E7",
        "Am7",
        "Gm7|C7",
        "F",
        "A7",
        "Dm",
        "Bb9",
        "C",
        "E7/B",
        "Am7",
        "C/G",
        "F",
        "C/E",
        "D7",
        "C/F",
        "F/G",
        "Am",
        "D9",
        "Am",
        "G",
        "E7",
    ]
    chorus = [
        "Am7",
        "D7",
        "Gmaj7",
        "G",
        "Gm7",
        "C7",
        "Fmaj7",
        "Bm7",
        "E7",
        "Amaj7",
        "Am7",
        "D7",
        "Gmaj7",
        "Dm7",
        "F/G|G7",
    ]
    verse4 = list(verse1) + [
        "C",
        "E7",
        "Am7",
        "C/G",
        "F",
        "C/E",
        "D7",
        "C/F",
        "F/G",
        "C",
        "E7",
        "Am7",
        "Bb9",
    ]
    solo = [
        "C",
        "E7",
        "Am7",
        "Gm7|C7",
        "F",
        "A7",
        "Dm",
        "Bb9",
        "C",
        "E7/B",
        "Am7",
        "C/G",
        "F",
        "C/E",
        "D9",
        "C/F",
        "F/G",
        "Am",
        "D7",
        "Am",
        "G",
        "E7",
    ]
    outro = ["Eb6", "Ab", "Dm7", "Dbmaj13", "Cmaj9"]

    intermediate = {
        "Intro": intro_head + intro_tail,
        "Verse 1": list(verse1),
        "Verse 2": list(verse2),
        "Chorus 1": list(chorus),
        "Verse 3": list(verse1),
        "Solo": list(solo),
        "Chorus 2": list(chorus),
        "Verse 4 (Extended)": list(verse4),
        "Outro": list(outro),
    }

    def _beg_token(ch: str) -> str:
        if "|" in ch:
            return "|".join(_beg_token(p.strip()) for p in ch.split("|") if p.strip())
        head = ch.split("/")[0].strip()
        repl = (
            ("Abmaj7", "Ab"),
            ("Dbmaj13", "Db"),
            ("Cmaj9", "C"),
            ("Gmaj7", "G"),
            ("Fmaj7", "F"),
            ("Amaj7", "A"),
            ("Bb9", "Bb"),
            ("Dm9", "Dm"),
            ("Eb6", "Eb"),
            ("Em7", "Em"),
            ("Am7", "Am"),
            ("Gm7", "Gm"),
            ("Bm7", "Bm"),
            ("Dm7", "Dm"),
            ("C7", "C"),
            ("D9", "D"),
            ("D7", "D"),
            ("E7", "E"),
            ("A7", "A"),
            ("G7", "G"),
        )
        for old, new in repl:
            head = head.replace(old, new)
        if "/" in ch:
            bass = ch.split("/", 1)[1].strip()
            bass_root = bass[0] if bass and bass[0].isalpha() else ""
            if bass_root and bass_root not in head:
                return f"{head}/{bass}"
        return head

    beginner = {
        name: [_beg_token(c) for c in chords]
        for name, chords in intermediate.items()
    }
    section_order = list(intermediate.keys())
    return {
        "key": "C",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=intermediate,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Billy Joel",
        "lyric_cues": {
            "Intro": ["Piano intro — Dm9 · Abmaj7/Bb · jazz turnaround"],
            "Verse 1": ["Some folks like to get away…"],
            "Verse 2": ["Second verse — same changes, tag to E7"],
            "Chorus 1": ["New York State of Mind — chorus lift"],
            "Verse 3": ["Third verse"],
            "Solo": ["Sax-style solo section — verse changes with D9"],
            "Chorus 2": ["Chorus return — fuller lounge band"],
            "Verse 4 (Extended)": ["Extended ending verse — final cadence setup"],
            "Outro": ["Outro: Eb6 · Ab · Dm7 · Dbmaj13 · Cmaj9"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**C major** jazz piano ballad (**4/4**, ~74 BPM, straight 8ths). "
                "Preserve slash chords (**Abmaj7/Bb**, **F/G**, **E7/B**, **C/G**, "
                "**C/E**, **C/F**) and color tones (**Dm9**, **Bb9**, **D9**, "
                "**Gmaj7**, **Fmaj7**, **Amaj7**, **Dbmaj13**, **Cmaj9**). "
                "Half-bar splits: **Gm7|C7**, **F/G|G7**. Piano-led lounge "
                "feel; brushed drums; walking bass; solo section suits sax lead; "
                "outro is a final jazz cadence. **Advanced** chart tier."
            ),
            default_bpm=74,
            default_groove="Ballad",
            time_signature="4/4",
        ),
    }


def _jtway_chart_pack() -> dict[str, Any]:
    """Just the Way You Are — Billy Joel (D major, smooth pop/jazz ballad, 4/4).

    One list item = one bar. ``|`` marks in-bar half-bar splits (e.g. ``Bm|D7``).
    """
    turn = ["Gm6/D", "G/D", "Dsus4"]
    intro = turn * 2

    verse1 = [
        "D",
        "Bm6",
        "Gmaj7",
        "Bm|D7",
        "Gmaj7",
        "Gm7",
        "D/F#",
        "Am7|D7",
        "Gmaj7",
        "Gm7",
        "D/F#",
        "Bm7",
        "E9sus4",
        "E9",
        "G/A",
    ]
    refrain1 = [
        "D",
        "Bm6",
        "Gmaj7",
        "Bm|D9",
        "Gmaj7",
        "Gm7",
        "D/F#",
        "Am7|D7",
        "Gmaj7",
        "Gm",
        "D/F#",
        "Bm7",
        "Em7",
        "G/A",
        *turn,
        *turn,
    ]
    verse2 = [
        "D",
        "Bm6",
        "Gmaj7",
        "Bm|D9",
        "Gmaj7",
        "Gm",
        "D/F#",
        "Am7|D7",
        "Gmaj7",
        "Gm",
        "D/F#",
        "Bm7",
        "E9sus4",
        "E9",
        "G/A",
    ]
    refrain2 = [
        "D",
        "Bm6",
        "Gmaj7",
        "Bm|D9",
        "Gmaj7",
        "Gm",
        "D/F#",
        "Am7|D7",
        "Gmaj7",
        "Gm",
        "D/F#",
        "Bm7",
        "Em7",
        "G/A",
        *turn,
        "Gm6/D",
        "G/D",
        "Dmaj7",
        "D7",
    ]
    bridge = [
        "Gmaj7",
        "A6",
        "F#m7",
        "B7",
        "Em7",
        "A7sus",
        "D",
        "D/C",
        "Bb",
        "C",
        "Am7",
        "D9",
        "Gm",
        "C/G",
        "G/A",
    ]
    sax_solo = [
        "D",
        "Bm6",
        "Gmaj7",
        "Bm|D7",
        "Gmaj7",
        "Gm",
        "D/F#",
        "Am7|D7",
        "Gmaj7",
        "Gm",
        "D/F#",
        "Bm7",
        "E9sus4",
        "E9",
        "G/A",
    ]
    refrain4 = [
        "D",
        "Bm6",
        "Gmaj7",
        "Bm|D9",
        "Gmaj7",
        "Gm",
        "D/F#",
        "Am7|D7",
        "Gmaj7",
        "Gm",
        "D/F#",
        "Bm7",
        "Em",
        "A7sus4",
        "Bb",
        "C",
        "Am7",
        "D9",
        "Gm",
        "A7sus4|A7",
    ]
    outro = [
        "D",
        "Bm6",
        "Gmaj7",
        "Bm|D7",
        "Gmaj7",
        "Gm",
        "D/F#",
        "Am7|D7",
        "Gmaj7",
        "Gm",
        "D/F#",
        "Bm7",
        "E9sus4",
        "E9",
        "G/A",
    ]
    outro_fade = [
        "D",
        "Bm6",
        "Gmaj7",
        "Bm|D7",
        "Gmaj7",
        "Gm",
        "D/F#",
        "Am7|D7",
    ]

    intermediate = {
        "Intro": list(intro),
        "Verse 1": list(verse1),
        "Refrain 1": list(refrain1),
        "Verse 2": list(verse2),
        "Refrain 2": list(refrain2),
        "Bridge": list(bridge),
        "Refrain 3": list(refrain1),
        "Sax Solo": list(sax_solo),
        "Refrain 4": list(refrain4),
        "Outro": list(outro),
        "Outro (Fade)": list(outro_fade),
    }

    def _beg_token(ch: str) -> str:
        if "|" in ch:
            return "|".join(_beg_token(p.strip()) for p in ch.split("|") if p.strip())
        head = ch.split("/")[0].strip()
        repl = (
            ("E9sus4", "E"),
            ("A7sus4", "A"),
            ("A7sus", "A"),
            ("Gmaj7", "G"),
            ("Bm6", "Bm"),
            ("Gm6", "Gm"),
            ("Dsus4", "D"),
            ("Dmaj7", "D"),
            ("F#m7", "F#m"),
            ("Em7", "Em"),
            ("Am7", "Am"),
            ("Bm7", "Bm"),
            ("Gm7", "Gm"),
            ("D9", "D"),
            ("D7", "D"),
            ("B7", "B"),
            ("A6", "A"),
        )
        for old, new in repl:
            head = head.replace(old, new)
        if "/" in ch:
            return ch.split("/")[0].replace("maj7", "").replace("m7", "m") or head
        return head

    beginner = {
        name: [_beg_token(c) for c in chords]
        for name, chords in intermediate.items()
    }
    section_order = list(intermediate.keys())
    return {
        "key": "D",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=intermediate,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Billy Joel",
        "lyric_cues": {
            "Intro": ["Electric piano — Gm6/D · G/D · Dsus4 turnaround"],
            "Verse 1": ["Don't go changing…"],
            "Refrain 1": ["I love you just the way you are"],
            "Verse 2": ["Second verse — Gm color on line 2"],
            "Refrain 2": ["Refrain — tag Dmaj7 · D7 before bridge"],
            "Bridge": ["Bridge lift — Bb · C · Am7 · D9"],
            "Refrain 3": ["Refrain return"],
            "Sax Solo": ["Sax / solo — verse-style changes"],
            "Refrain 4": ["Final refrain — extended tag"],
            "Outro": ["Outro vamp"],
            "Outro (Fade)": ["Fade on refrain changes"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**D major** smooth pop/jazz ballad (**4/4**, ~138 BPM quarter-note; Musicnotes prints 2/2 at half-note 69). Preserve "
                "slash chords (**Gm6/D**, **G/D**, **D/F#**, **G/A**, **D/C**, "
                "**C/G**) and color tones (**Bm6**, **Gmaj7**, **D9**, **E9sus4**, "
                "**A6**, **A7sus**, **A7sus4**). Half-bar splits: **Bm|D7**, "
                "**Am7|D7**, **Bm|D9**, **A7sus4|A7**. Piano/Rhodes-led; bass "
                "follows slash basses; refrains warmer than verses; sax solo "
                "section; outro supports fade. **Advanced** tier."
            ),
            default_bpm=138,
            default_groove="Ballad",
            time_signature="4/4",
        ),
    }


def _come_together_chart_pack() -> dict[str, Any]:
    """Come Together — The Beatles (D minor, blues-rock / swamp groove, 4/4).

    Riff-driven form: intro/instrumental **Dm7** vamp, verses with **N.C.**
  stop-time bars, chorus lift on **Bm** / **Bm/A**.
    """
    riff4 = ["Dm7"] * 4
    riff2 = ["Dm7"] * 2
    # Wave 2 (W2-06): verse is 8 bars (Dm x4, A x2, G, N.C.); the refrain is 2
    # bars (Bm|Bm/A, G|A) - see tests/test_come_together_chart.py for sources.
    verse = ["Dm", "Dm", "Dm", "Dm", "A", "A", "G", "N.C."]
    chorus = ["Bm|Bm/A", "G|A"]
    solo = ["Dm"] * 4 + ["A"] * 4
    outro_fade = ["Dm"] * 4

    intermediate = {
        "Intro": list(riff4),
        "Verse 1": list(verse),
        "Instrumental 1": list(riff4),
        "Verse 2": list(verse),
        "Chorus 1": list(chorus),
        "Instrumental 2": list(riff4),
        "Verse 3": list(verse),
        "Chorus 2": list(chorus),
        "Instrumental 3": list(riff2),
        "Solo": list(solo),
        "Instrumental 4": list(riff2),
        "Verse 4": list(verse),
        "Final Chorus": list(chorus),
        "Instrumental 5": list(riff4),
        "Outro (Fade)": list(outro_fade),
    }

    def _beg(ch: str) -> str:
        if ch == "N.C.":
            return "N.C."
        if "|" in ch:
            # Beginner: simplify each half-bar chord, collapse identical halves.
            parts = [_beg(x) for x in ch.split("|")]
            return parts[0] if len(set(parts)) == 1 else "|".join(parts)
        head = ch.split("/")[0].strip()
        return (
            head.replace("Dm7", "Dm")
            .replace("Bm/A", "Bm")
            .replace("maj7", "")
            .replace("m7", "m")
        )

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }
    section_order = list(intermediate.keys())
    return {
        "key": "Dm",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=intermediate,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Lennon–McCartney",
        "lyric_cues": {
            "Intro": ["Iconic Dm7 riff — bass and guitar groove"],
            "Verse 1": ["Here come old flat-top…"],
            "Chorus 1": ["Come together, right now, over me"],
            "Verse 2": ["He wear no shoeshine…"],
            "Instrumental 1": ["Intro riff ×4 (tag)"],
            "Instrumental 2": ["Intro riff ×4 (tag) after the first chorus"],
            "Verse 3": ["Third verse — same 8-bar Dm · A · G · N.C. form"],
            "Chorus 2": ["Come together, right now, over me"],
            "Instrumental 3": ["Intro riff ×2 (tag) after the second chorus"],
            "Instrumental 4": ["Intro riff ×2 (tag) after the solo"],
            "Verse 4": ["Fourth verse — same form; leads into the final chorus"],
            "Instrumental 5": ["Intro riff ×4 (tag) before the coda"],
            "Solo": ["Keyboard + lead-guitar solo — Dm then A vamp"],
            "Final Chorus": ["Final chorus lift"],
            "Outro (Fade)": ["Fade on Dm riff"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**D minor** blues-rock / swamp groove (**4/4**, ~82 BPM). "
                "**Riff-driven** — bass riff and guitar riff carry the feel; "
                "avoid piano-ballad comping. **N.C.** bars are intentional "
                "stop-time pockets. Intro/instrumentals vamp **Dm7**; verses "
                "are **8 bars: Dm×4 · A×2 · G · N.C.**; the short refrain is "
                "**2 bars: Bm|Bm/A · G|A**; Dm7 tags (4 bars) follow verse 1 and choruses 1 and 3 (2 bars after chorus 2). Brushed "
                "drums, prominent bass, chorus slightly fuller than verses."
            ),
            default_bpm=82,
            # Beginner/Intermediate play all 15 sections (Beginner = simplified chords); the
            # global trim dropped the tags, Solo and Final Chorus (Beginner) / tags and Solo (Intermediate).
            full_form_levels=["Beginner", "Intermediate"],
            default_groove="Rock groove",
            time_signature="4/4",
            riff_driven=True,
            backing_character="blues_rock_riff",
        ),
    }


def _day_tripper_chart_pack() -> dict[str, Any]:
    """Day Tripper — The Beatles (E major, driving blues-rock, 4/4).

    Riff-driven British Invasion rock. **One list item = one bar**, 94 bars
    (~2:44 at 138 BPM against the ~2:50 recording). Form per Alan W. Pollack's
    analysis: 10-bar riff intro, 16-bar verse (E7 x4 | A7 A7 E7 E7 | F#7 x4 |
    A7 G#7 C#7 B7), 12-bar bridge prolonging B7 (V), then verse and coda.
    Riff-only sections keep the E7 / E per-bar alternation of the earlier
    chart (harmonically one E dominant chord).
    """
    riff_cell = ["E7", "E", "E7", "E"]
    verse = (
        ["E7"] * 4
        + ["A7", "A7", "E7", "E7"]
        + ["F#7"] * 4
        + ["A7", "G#7", "C#7", "B7"]
    )  # 16 bars
    outro = riff_cell * 2  # 8 bars

    intermediate = {
        "Intro Riff": riff_cell * 2 + ["E7", "E"],  # 10 bars (five 2-bar riffs)
        "Verse 1": list(verse),
        "Riff Return": list(riff_cell),  # 4 bars (two riffs)
        "Verse 2": list(verse),
        "Guitar Break": ["B7"] * 12,  # bridge prolongs B (V)
        "Riff Return 2": list(riff_cell),  # 4 bars
        "Verse 3": list(verse),
        "Riff Return 3": riff_cell * 2,  # 8 bars
        "Outro": list(outro),  # 8 bars
    }

    _signature = {"E7", "A7", "F#7", "G#7", "C#7", "B7", "E"}

    def _beg(ch: str) -> str:
        if ch in _signature:
            return ch
        return ch.replace("7", "").replace("m7", "m")

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }
    section_order = list(intermediate.keys())
    scale_hints = {
        "E7": ["E Mixolydian", "E Blues Scale"],
        "A7": ["A Mixolydian"],
        "F#7": ["F# Mixolydian"],
        "G#7": ["G# Mixolydian"],
        "C#7": ["C# Mixolydian"],
        "B7": ["B Mixolydian"],
        "E": ["E Major"],
    }

    return {
        "key": "E",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=intermediate,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Lennon–McCartney",
        "guitar_tabs": {
            "E7": "020100",
            "E": "022100",
            "A7": "x02020",
            "F#": "244322",
            "A": "x02220",
            "G#": "466544",
            "C#": "x46664",
            "B": "x24442",
            "F#7": "242322",
            "G#7": "464544",
            "C#7": "x46464",
            "B7": "x21202",
        },
        "lyric_cues": {
            "Intro Riff": [
                "Iconic Day Tripper riff — two-bar guitar hook ×5 (10 bars) before vocal",
                "Drums lock to the riff; bass doubles the figure",
            ],
            "Verse 1": [
                "'Got a good reason…' — 16-bar verse: E7 ×4, A7 A7 E7 E7, F#7 ×4",
                "Last four bars change every bar: A7 · G#7 · C#7 · B7 into the riff",
            ],
            "Riff Return": ["Main riff ×2 (4 bars) — instrumental hook"],
            "Guitar Break": [
                "12-bar bridge prolonging B7 (V) — riff and wordless harmony, then guitar solo",
            ],
            "Outro": ["Classic Beatles fade on E7 · E riff"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**E major** driving blues-rock / British Invasion (**4/4**, ~138 BPM). "
                "**Riff-driven** — the famous Day Tripper guitar riff is the core hook; "
                "preserve **E7 · A7 · F#7 · G#7 · C#7 · B7**. 94 bars "
                "(about 2:44 at 138 BPM, vs the ~2:50 recording). Form: 10-bar riff intro; "
                "16-bar verse (E7 x4 | A7 A7 E7 E7 | F#7 x4 | A7 G#7 C#7 B7), "
                "4-bar riff, verse, 12-bar bridge held on B7 (V), 4-bar riff, verse, "
                "then a riff coda that fades (coda length is approximate). The verse "
                "already contains the rising F#7-A7-G#7-C#7-B7 lift, so there is no "
                "separate pre-chorus. Riff sections dominate. Electric guitar, bass, rock drums — **not** "
                "acoustic campfire or jazz reharmonization. Supports riff practice mode, "
                "isolated riff looping, and guitar/bass/full-band backing."
            ),
            default_bpm=138,
            # Beginner plays the whole 94-bar form (guitar break, riff returns, coda):
            # its chart is authored per section; the global trim dropped them.
            full_form_levels=["Beginner"],
            default_groove="Rock groove",
            time_signature="4/4",
            riff_driven=True,
            riff_practice_mode=True,
            loop_riff_mode=True,
            backing_character="blues_rock_riff",
            repertoire_tags=[
                "The Beatles",
                "British Invasion",
                "Classic Rock",
                "Guitar Riff Song",
                "Karaoke Friendly",
            ],
            guitar_showcase=True,
            harmonic_analysis={
                "progression_summary": (
                    "E major riff rock; E7–A7 verse colors; F#7–A7–G#7–C#7–B7 lift; bridge on B7"
                ),
                "improvisation_notes": (
                    "E Mixolydian / blues over E7; A Mixolydian on A7; Mixolydian "
                    "colors on F#7, G#7, C#7, B7; sparse fills in riff gaps."
                ),
                "scale_suggestions": scale_hints,
            },
        ),
    }


def _autumn_leaves_chart_pack() -> dict[str, Any]:
    """Autumn Leaves -- 32-bar AABC head in B minor (4/4).

    Published form (Kosma/Mercer; Real Book + printed G-minor lead sheets,
    transposed here from G minor to the catalog key Bm, +4 semitones):
    A  = ii-V-I-IV then iiø-V-i   (Em7 A7 Dmaj7 Gmaj7 | C#m7b5 F#7 Bm Bm)
    A2 = repeat of A
    B  = minor ii-V-i then ii-V-I-IV (C#m7b5 F#7 Bm Bm | Em7 A7 Dmaj7 Gmaj7)
    C  = iiø-V-i with the chromatic walk-down
         (C#m7b5 F#7 | Bm7|Bb7 Am7|G#7 | Gmaj7 F#7 | Bm Bm).
    The earlier chart invented an Intro/Verse/Pre-Chorus/Chorus layout, ended
    B at Dmaj7 Dmaj7 and replaced C by a second iiø-V-i; one list item = one
    bar in 4/4.  Both catalog entries (Jazz Standard, Eric Clapton) share it.
    """
    a = ["Em7", "A7", "Dmaj7", "Gmaj7", "C#m7b5", "F#7", "Bm", "Bm"]
    b = ["C#m7b5", "F#7", "Bm", "Bm", "Em7", "A7", "Dmaj7", "Gmaj7"]
    c = ["C#m7b5", "F#7", "Bm7|Bb7", "Am7|G#7", "Gmaj7", "F#7", "Bm", "Bm"]
    intermediate = {
        "A Section": list(a),
        "A2": list(a),
        "B Section": list(b),
        "C Section": list(c),
    }
    beginner = {
        # Triads/dyads but the dominants stay dominants (F#7, A7, Bb7, G#7) and
        # the iiø bars read as C#dim like the previous Beginner chart.
        "A Section": ["Em", "A7", "D", "G", "C#dim", "F#7", "Bm", "Bm"],
        "A2": ["Em", "A7", "D", "G", "C#dim", "F#7", "Bm", "Bm"],
        "B Section": ["C#dim", "F#7", "Bm", "Bm", "Em", "A7", "D", "G"],
        "C Section": ["C#dim", "F#7", "Bm|Bb7", "Am|G#7", "G", "F#7", "Bm", "Bm"],
    }
    adv_a = ["Em9", "A13", "Dmaj9", "Gmaj9", "C#m7b5", "F#7b9", "Bm9", "Bm9"]
    advanced = {
        "A Section": list(adv_a),
        "A2": list(adv_a),
        "B Section": ["C#m7b5", "F#7b9", "Bm9", "Bm9", "Em9", "A13", "Dmaj9", "Gmaj9"],
        "C Section": ["C#m7b5", "F#7b9", "Bm7|Bb7", "Am7|G#7", "Gmaj9", "F#7b9", "Bm9", "Bm9"],
    }
    section_order = list(intermediate.keys())
    scale_hints = {
        "Em7": ["E Dorian"],
        "A7": ["A Mixolydian", "A altered (advanced)"],
        "Dmaj7": ["D Ionian"],
        "Gmaj7": ["G Lydian"],
        "C#m7b5": ["C# Locrian"],
        "F#7": ["F# Mixolydian", "F# altered (advanced)"],
        "Bm": ["B melodic minor", "B natural minor"],
    }
    return {
        "key": "Bm",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Joseph Kosma · Johnny Mercer",
        "lyric_cues": {
            "A Section": ["The falling leaves drift by the window…", "ii-V-I-IV then iiø-V-i"],
            "A2": ["Second A — same harmony (the A section repeats)"],
            "B Section": ["Bridge starts in the minor: iiø-V-i, then ii-V-I-IV"],
            "C Section": ["Last 8 — chromatic walk-down Bm7 Bb7 Am7 G#7 to Gmaj7, then F#7 to Bm"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**B minor** jazz ballad (**4/4**, ~80–85 BPM). The **32-bar "
                "AABC** head (A, A2, B, C; 8 bars each), transposed from the "
                "usual G minor. A: **Em7 · A7 · Dmaj7 · Gmaj7 · C#m7b5 · F#7 · "
                "Bm**. B: minor ii–V–i then ii–V–I–IV. C: **C#m7b5 · F#7 · "
                "Bm7|Bb7 · Am7|G#7 · Gmaj7 · F#7 · Bm** (the Real Book "
                "chromatic walk-down; some charts use Bm7|E7 Am7|D7 or open the "
                "last bars differently). Default feel is a straight **jazz "
                "ballad**; **Jazz swing** is in the groove picker. All three "
                "levels play the complete form. Both the Jazz Standard and "
                "Eric Clapton entries use this chart. Tags: Jazz Standard · "
                "Improvisation Standard · Essential Jazz Repertoire."
            ),
            default_bpm=82,
            default_groove="Ballad",
            time_signature="4/4",
            repertoire_tags=[
                "Jazz Standard",
                "Improvisation Standard",
                "Essential Jazz Repertoire",
            ],
            harmonic_analysis={
                "progression_summary": (
                    "ii–V–I–IV (Em7–A7–Dmaj7–Gmaj7) then "
                    "iiø–V7–i (C#m7b5–F#7–Bm); chromatic walk-down "
                    "Bm7–Bb7–Am7–G#7–Gmaj7 in the last section"
                ),
                "scale_suggestions": scale_hints,
            },
            jazz_ballad=True,
            full_form_levels=["Beginner", "Intermediate"],
        ),
    }


def _attention_chart_pack() -> dict[str, Any]:
    """Attention — Charlie Puth (D minor, pop-funk, 4/4).

    The entire song rides the **Dm · C · Am · Bb** loop (one chord per bar).
    Groove-driven production — not singer-songwriter strumming.
    """
    loop = ["Dm", "C", "Am", "Bb"]

    intermediate = {
        "Intro": list(loop),
        "Verse 1": list(loop) * 2,
        "Pre-Chorus": list(loop) * 2,
        "Chorus": list(loop) * 2,
        "Verse 2": list(loop) * 2,
        "Pre-Chorus 2": list(loop) * 2,
        "Chorus 2": list(loop) * 2,
        "Bridge": list(loop) * 2,
        "Pre-Chorus 3": list(loop) * 2,
        "Final Chorus": list(loop) * 3,
        "Outro": list(loop) * 2,
    }

    beginner = dict(intermediate)
    advanced = {
        name: [
            c.replace("Dm", "Dm7")
            .replace("Am", "Am7")
            .replace("Bb", "Bbmaj7")
            .replace("C", "Cmaj7")
            for c in chords
        ]
        for name, chords in intermediate.items()
    }

    section_order = list(intermediate.keys())
    scale_hints = {
        "Dm": ["D natural minor", "D minor pentatonic"],
        "C": ["C major"],
        "Am": ["A minor pentatonic"],
        "Bb": ["Bb major"],
    }
    return {
        "key": "Dm",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Charlie Puth & Jacob Kasher",
        "lyric_cues": {
            "Intro": ["Tight bass-pocket intro — Dm · C · Am · Bb"],
            "Verse 1": ["You've been runnin' round…"],
            "Pre-Chorus": ["Lift before the hook — groove builds"],
            "Chorus": ["'Cause you know that I need that attention"],
            "Bridge": ["Bridge — slight breakdown, same loop"],
            "Final Chorus": ["Final chorus — highest energy"],
            "Outro": ["Outro vamp — fade on the loop"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**D minor** pop-funk (**4/4**, ~100 BPM). The whole tune is "
                "**Dm · C · Am · Bb** (one chord per bar). **Not** campfire "
                "strumming — bass-led, syncopated guitar, crisp drums. Verse: "
                "lighter; pre-chorus: builds; chorus: full pocket; bridge: "
                "slight breakdown; final chorus: peak energy. Keys stay light "
                "in the mix. Tags: Pop · Funk · Modern Pop · Groove-Based · "
                "Bass Driven."
            ),
            default_bpm=100,
            default_groove="Funk groove",
            time_signature="4/4",
            repertoire_tags=[
                "Pop",
                "Funk",
                "Modern Pop",
                "Charlie Puth",
                "Groove-Based",
                "Bass Driven",
            ],
            harmonic_analysis={
                "progression_summary": "Dm · C · Am · Bb (repeating pop-funk loop)",
                "scale_suggestions": scale_hints,
            },
            groove_based=True,
            backing_character="pop_funk",
        ),
    }


def _dance_monkey_chart_pack() -> dict[str, Any]:
    """Dance Monkey — Tones and I (F# minor, dance/electro-pop, 4/4).

    Main loop **F#m · D · E · C#m** (one chord per bar). Production groove —
    not campfire strumming. Preserve **N.C.** stops and **E.hit** in Verse 1.
    """
    loop = ["F#m", "D", "E", "C#m"]
    pre_chorus_tail = ["F#m", "D", "E", "N.C."]

    intermediate = {
        "Intro": list(loop),
        "Verse 1": list(loop) + ["F#m", "D", "E.hit", "C#m"],
        "Pre-Chorus 1": list(loop) + list(pre_chorus_tail),
        "Chorus 1": list(loop) * 2,
        "Verse 2": list(loop) * 2,
        "Pre-Chorus 2": list(loop) + list(pre_chorus_tail),
        "Chorus 2": list(loop) * 2,
        "Chorus 3": list(loop) * 2,
        "Bridge": list(loop) + list(pre_chorus_tail),
        "Final Chorus": list(loop) * 2,
        "Final Chorus Repeat": list(loop) * 2,
        "Outro": ["N.C."],
    }

    beginner = {
        "Intro": list(loop),
        "Verse 1": list(loop) + ["F#m", "D", "E.hit", "C#m"],
        "Pre-Chorus 1": list(loop) + ["N.C."],
        "Chorus 1": list(loop),
        "Verse 2": list(loop),
        "Pre-Chorus 2": list(loop) + ["N.C."],
        "Chorus 2": list(loop),
        "Chorus 3": list(loop),
        "Bridge": list(loop) + ["N.C."],
        "Final Chorus": list(loop),
        "Final Chorus Repeat": list(loop),
        "Outro": ["N.C."],
    }

    advanced = {
        name: [
            c.replace("F#m", "F#m7")
            .replace("C#m", "C#m7")
            .replace("D", "Dmaj7")
            .replace("E", "Emaj7")
            for c in chords
        ]
        for name, chords in intermediate.items()
    }

    section_order = list(intermediate.keys())
    scale_hints = {
        "F#m": ["F# natural minor", "F# minor pentatonic"],
        "D": ["D major"],
        "E": ["E major / Mixolydian color"],
        "C#m": ["C# natural minor"],
    }
    return {
        "key": "F#m",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Toni Watson",
        "lyric_cues": {
            "Intro": ["Synth hook — F#m · D · E · C#m pocket"],
            "Verse 1": ["They say oh my god I see the way you shine…", "E.hit = single strum on E"],
            "Pre-Chorus 1": ["Build — last bar N.C. stop before chorus"],
            "Chorus 1": ["Dance for me, dance for me…", "full dance-pop groove"],
            "Verse 2": ["Second verse — same loop, fuller percussion"],
            "Pre-Chorus 2": ["Second lift — N.C. break into chorus"],
            "Chorus 2": ["Second chorus — lock the loop"],
            "Chorus 3": ["Third chorus pass"],
            "Bridge": ["Breakdown — N.C. before final chorus"],
            "Final Chorus": ["Biggest energy — full bass pulse"],
            "Final Chorus Repeat": ["Repeat/fade on the loop"],
            "Outro": ["N.C. — tacet outro"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**F# minor**, **4/4**. Main loop **F#m · D · E · C#m** (one chord/bar). "
                "~98 BPM half-time (~196 double-time). Dance/electro-pop production — "
                "electronic drums, synth bass, claps, rhythmic keys; **not** campfire or "
                "piano ballad. Verse: lighter; pre-chorus/bridge: **N.C.** dramatic stops; "
                "chorus: full pulse. **E.hit** = hold/single strum on E in Verse 1."
            ),
            default_bpm=98,
            # Every level plays all 12 sections (Beginner: one loop pass per repeat);
            # the global trim dropped Pre-Chorus 2, Chorus 3, the Bridge and both final choruses.
            full_form_levels=["Beginner", "Intermediate"],
            default_groove="Pop groove",
            time_signature="4/4",
            repertoire_tags=[
                "Pop",
                "Dance Pop",
                "Electro Pop",
                "Groove-Based",
                "Karaoke Friendly",
                "Vocal Style Practice",
                "Tones and I",
            ],
            harmonic_analysis={
                "progression_summary": "F#m · D · E · C#m (i–VI–VII–iv in F# minor)",
                "scale_suggestions": scale_hints,
            },
            groove_based=True,
            backing_character="pop_funk",
        ),
    }


def _im_yours_chart_pack() -> dict[str, Any]:
    """I'm Yours — Jason Mraz (stored in the recording's concert key, B major; guitarists play it as G shapes with a capo on fret 4; reggae-pop, 4/4).

    The loop is written in concert **B–F#–G#m–E** with **F#sus4**, **F#/A#**, **C#7**,
    half-bar splits, and **N.C.** outro pickup (the same progression as the G–D–Em–C capo-4
    shapes, up four semitones). Acoustic island groove — not rock or piano ballad.
    """
    from music_theory import transpose_sections_dict

    def concert(levels: dict[str, list[str]]) -> dict[str, list[str]]:
        return transpose_sections_dict(levels, "G", "B")

    loop = ["G", "D", "Em", "C"]
    verse = list(loop) * 2

    intermediate = {
        "Intro": list(loop),
        "Verse 1": list(verse),
        "Chorus 1": list(loop) * 2,
        "Verse 2": list(loop) + ["G", "D", "Em", "C", "A7"],
        "Chorus 2": ["G", "D|Dsus4", "Em", "C", "G", "D", "Em", "C"],
        "Bridge": [
            "G",
            "D",
            "Em",
            "D",
            "C",
            "A7",
            "G|D/F#",
            "Em|D",
            "C",
            "A7",
        ],
        "Verse 3": list(verse),
        "Final Chorus / Outro Build": [
            "G",
            "D|Dsus4",
            "Em",
            "C",
            "G",
            "D",
            "Em",
            "C",
            "A7",
        ],
        "Outro": ["N.C."] + list(loop) * 2,
    }

    beginner = {
        "Intro": list(loop),
        "Verse 1": list(loop),
        "Chorus 1": list(loop),
        "Verse 2": list(loop) + ["A7"],
        "Chorus 2": ["G", "D|Dsus4", "Em", "C"],
        "Bridge": ["G", "D", "Em", "C", "A7", "G|D/F#", "Em|D", "C", "A7"],
        "Verse 3": list(loop),
        "Final Chorus / Outro Build": ["G", "D|Dsus4", "Em", "C", "A7"],
        "Outro": ["N.C."] + list(loop),
    }

    advanced = {
        name: [
            c.replace("|Dsus4", "|Dsus2")
            .replace("G", "Gmaj7")
            .replace("Em", "Em7")
            .replace("C", "Cadd9")
            .replace("A7", "A7sus4")
            for c in chords
        ]
        for name, chords in intermediate.items()
    }

    intermediate, beginner, advanced = concert(intermediate), concert(beginner), concert(advanced)
    section_order = list(intermediate.keys())
    scale_hints = {
        "B": ["B major", "B major pentatonic"],
        "F#": ["F# major"],
        "G#m": ["G# natural minor / relative minor"],
        "E": ["E major"],
        "C#7": ["C# mixolydian / blues pentatonic over V"],
    }
    return {
        "key": "B",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Jason Mraz",
        # Concert-key (sounding) barre/open voicings; the G-shape / capo-4 view comes from the capo mode.
        "guitar_tabs": {
            "B": "x24442",
            "F#": "244322",
            "G#m": "466444",
            "E": "022100",
            "C#7": "x46464",
        },
        "lyric_cues": {
            "Intro": ["Acoustic island vamp — B · F# · G#m · E"],
            "Verse 1": ["Well you done done me and you bet I felt it…"],
            "Chorus 1": ["But I won't hesitate no more, no more…"],
            "Verse 2": ["Come on and open up your plans…", "C#7 lift into chorus 2"],
            "Chorus 2": ["Open up your plans and damn you're free…", "F#|F#sus4 color"],
            "Bridge": ["And it's our God-forsaken right to be loved…", "B|F#/A# walkdown"],
            "Verse 3": ["Third verse — same relaxed groove"],
            "Final Chorus / Outro Build": ["I've been spendin' way too long…", "C#7 turn"],
            "Outro": ["N.C. pickup — fade on B · F# · G#m · E"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**B major** concert (the recording's key); guitarists play **G shapes** with a "
                "capo on fret **4**. **4/4**, ~75 BPM. "
                "Reggae-pop / island groove — acoustic guitar, light hand percussion, soft "
                "bass, relaxed drums. **Not** rock kit or piano ballad. Preserve **F#sus4**, "
                "**F#/A#**, **C#7**, half-bar splits (**F#|F#sus4**, **B|F#/A#**, **G#m|F#**), "
                "and **N.C.** outro pickup."
            ),
            default_bpm=75,
            # Beginner plays all 9 sections (one loop pass per repeat); the global trim
            # dropped the Bridge, Verse 3 and the Final Chorus / Outro Build.
            full_form_levels=["Beginner"],
            default_groove="Pop groove",
            time_signature="4/4",
            capo_note="Capo 4 (G shapes) · concert key B major",
            repertoire_tags=[
                "Reggae Pop",
                "Acoustic Pop",
                "Island Groove",
                "Singer-Songwriter",
                "Karaoke Friendly",
                "Jason Mraz",
            ],
            harmonic_analysis={
                "progression_summary": "B–F#–G#m–E (I–V–vi–IV; G–D–Em–C shapes with capo 4); C#7 dominant color; bridge walkdown",
                "scale_suggestions": scale_hints,
            },
            acoustic_unplugged=True,
            backing_character="mtv_unplugged_acoustic",
        ),
    }


def _take_on_me_unplugged_chart_pack() -> dict[str, Any]:
    """Take On Me (MTV Unplugged) — a-ha (G major center, acoustic, 4/4).

    MTV Unplugged Summer Solstice 2017 arrangement. One list item = one bar;
    ``|`` marks in-bar half-bar splits (e.g. ``C|G/B``). **Not** the 1980s
    synth-pop production — acoustic guitar, light piano, soft percussion.
    """
    intro = [
        "Am",
        "D/F#",
        "G",
        "C|G/B",
        "Am",
        "D/F#",
        "G",
        "C|Gmaj7/B",
    ]

    def _verse() -> list[str]:
        return [
            "Am",
            "D/F#",
            "Em",
            "Am",
            "D/F#",
            "Em",
            "Am",
            "D/F#",
            "Em",
            "C",
        ]

    def _chorus(*, final: bool = False) -> list[str]:
        tail = ["G", "Bm", "Em", "C"] if final else ["G", "D/F#", "C", "D"]
        return [
            "G",
            "D",
            "Em",
            "D/F#",
            "G",
            "Bm",
            "Em",
            "C",
            "G",
            "B7",
            "Em",
            "C",
            *tail,
        ]

    bridge = [
        "Am",
        "D",
        "G",
        "C|G/B",
        "Am",
        "D",
        "G",
        "C|Gmaj7/B",
        "Am",
        "D",
        "Am",
        "D",
    ]

    outro = [
        "G",
        "B7",
        "Em",
        "C",
        "G",
        "D/F#",
        "Em",
        "C",
        "G",
        "D/F#",
        "C",
    ]

    intermediate = {
        "Intro": list(intro),
        "Verse 1": _verse(),
        "Chorus": _chorus(),
        "Verse 2": _verse(),
        "Chorus 2": _chorus(),
        "Bridge": list(bridge),
        "Verse 3": _verse(),
        "Final Chorus": _chorus(final=True),
        "Outro": list(outro),
    }

    def _beg(ch: str) -> str:
        if "|" in ch:
            return "|".join(_beg(p.strip()) for p in ch.split("|") if p.strip())
        head = ch.split("/")[0].strip()
        return (
            head.replace("Gmaj7", "G")
            .replace("maj7", "")
            .replace("m7", "m")
        )

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }

    advanced = {name: list(chords) for name, chords in intermediate.items()}

    section_order = list(intermediate.keys())
    scale_hints = {
        "Am": ["A natural minor", "A minor pentatonic"],
        "D/F#": ["D major"],
        "G": ["G major"],
        "Em": ["E natural minor"],
        "C": ["C major"],
        "Bm": ["B natural minor"],
        "B7": ["B mixolydian", "B harmonic minor (dominant color)"],
        "C|G/B": ["G major"],
        "C|Gmaj7/B": ["G major", "G lydian"],
    }
    return {
        "key": "G",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Magne Furuholmen, Morten Harket & Pål Waaktaar",
        "lyric_cues": {
            "Intro": ["Acoustic fingerpicked intro — Am · D/F# · G · C|G/B"],
            "Verse 1": ["Talking away…"],
            "Chorus": ["Take on me — fuller acoustic strum + piano"],
            "Bridge": ["Dynamic lift — wider acoustic texture"],
            "Final Chorus": ["Biggest unplugged chorus — peak vocal support"],
            "Outro": ["Gradual thinning — fade on G · D/F# · C"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**MTV Unplugged Summer Solstice 2017** (a-ha). **G major** "
                "center with **Am** verse color (**4/4**, ~64 BPM). **Acoustic "
                "pop ballad** — **not** the synth-pop record: use acoustic "
                "guitar, light piano, soft percussion, warm bass. Preserve "
                "slashes **D/F#**, **G/B**, **Gmaj7/B** and colors **B7**, "
                "**Bm**, **Em**. Half-bar splits: **C|G/B**, **C|Gmaj7/B**. "
                "Verse: sparse guitar; chorus: fuller strum; bridge: lift; "
                "outro: reduce instrumentation. Tags: Acoustic · MTV "
                "Unplugged · Pop · Ballad · Folk Pop · Vocal Performance."
            ),
            default_bpm=64,
            default_groove="Ballad",
            time_signature="4/4",
            repertoire_tags=[
                "Acoustic",
                "MTV Unplugged",
                "Pop",
                "Ballad",
                "Folk Pop",
                "Vocal Performance",
                "Singer-Songwriter",
            ],
            harmonic_analysis={
                "progression_summary": (
                    "Am–D/F#–G–C (G major); chorus on G with Bm and B7 color"
                ),
                "scale_suggestions": scale_hints,
            },
            acoustic_unplugged=True,
            backing_character="mtv_unplugged_acoustic",
        ),
    }


def _iwantit_chart_pack() -> dict[str, Any]:
    """I Want It That Way — Backstreet Boys (Em → F#m, 90s pop ballad, 4/4).

    One list item = one bar. Signature **modulation** to **F# minor** at the
    final chorus; preserve slash **G/D**. Vocal-harmony ballad — backing stays
    light for singers.
    """
    intro = ["Em", "C", "G"] * 2

    def _verse() -> list[str]:
        return ["Em", "C", "G"] * 3 + ["Em", "D", "G"]

    def _chorus(*, tag_end: str = "G") -> list[str]:
        tail = ["Em", "D", tag_end] if tag_end == "G" else ["Em", tag_end]
        return [
            "C",
            "D",
            "Em",
            "C",
            "D",
            "Em",
            "C",
            "D",
            "G",
            *tail,
        ]

    bridge = [
        "Em",
        "G/D",
        "C",
        "Am",
        "D",
        "Em",
        "G/D",
        "C",
        "D",
    ]

    pre_final = [
        "C",
        "D",
        "Em",
        "C",
        "D",
        "Em",
        "C",
        "D",
        "G",
        "Em",
        "D",
    ]

    def _final_chorus() -> list[str]:
        return [
            "D",
            "E",
            "F#m",
            "D",
            "E",
            "F#m",
            "D",
            "E",
            "A",
            "F#m",
            "E",
            "A",
        ]

    intermediate = {
        "Intro": list(intro),
        "Verse 1": _verse(),
        "Chorus 1": _chorus(),
        "Verse 2": _verse(),
        "Chorus 2": _chorus(tag_end="B"),
        "Bridge": list(bridge),
        "Verse 3": _verse(),
        "Pre-Final Chorus": list(pre_final),
        "Key Change": ["N.C."],
        "Final Chorus": _final_chorus(),
        "Final Chorus Repeat": _final_chorus(),
        "Outro": _final_chorus(),
    }

    beginner = dict(intermediate)

    def _adv(ch: str) -> str:
        if ch in ("N.C.", "G/D"):
            return ch
        return {
            "Em": "Em7",
            "C": "Cmaj7",
            "G": "Gmaj7",
            "D": "Dmaj7",
            "B": "B7",
            "E": "E7",
            "F#m": "F#m7",
            "A": "Amaj7",
            "Am": "Am7",
        }.get(ch, ch)

    advanced = {
        name: [_adv(c) for c in chords] for name, chords in intermediate.items()
    }

    section_order = list(intermediate.keys())
    return {
        "key": "Em",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Max Martin & Andreas Carlsson",
        "lyric_cues": {
            "Intro": ["Soft pad + guitar — (breath) before verse entrance"],
            "Verse 1": [
                "You are my fire — (breath)",
                "The one desire — (breath)",
                "Believe when I say — (breath)",
                "I want it that way",
            ],
            "Chorus 1": [
                "Tell me why… — (breath before lift)",
                "Ain't nothin' but a heartache — harmony stack",
                "I want it that way — (breath) title hook",
            ],
            "Verse 2": ["Second verse — same breath map as Verse 1"],
            "Chorus 2": ["Chorus 2 — land **B** major color on last bar"],
            "Bridge": [
                "Emotional build — (breath) low support",
                "G/D bass line — widen tone toward pre-chorus",
            ],
            "Verse 3": ["Third verse — conserve energy for final lift"],
            "Pre-Final Chorus": [
                "Rise into modulation — (breath) before key change",
                "Stronger support each pass",
            ],
            "Key Change": [
                "★ Modulate to F# minor — energy step up",
                "(breath) then attack Final Chorus downbeat",
            ],
            "Final Chorus": [
                "F#m chorus — biggest drums & pads",
                "Harmony on 'that way' — (breath) between phrases",
            ],
            "Final Chorus Repeat": ["Hold blend — sustain through repeat"],
            "Outro": ["Gradual release — (breath) on last 'that way'"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**E minor** 90s pop ballad (**4/4**, ~99 BPM) modulating to "
                "**F# minor** at the final chorus (signature moment). Preserve "
                "**G/D** slash. **Vocal harmony ballad** — not a busy "
                "instrumental track: light verse, fuller chorus, bridge build, "
                "noticeable lift at key change. Tags: Vocal Showcase · Harmony "
                "Singing · 90s Pop · Boy Band · Ballad."
            ),
            default_bpm=99,
            default_groove="Ballad",
            time_signature="4/4",
            repertoire_tags=[
                "Vocal Showcase",
                "Harmony Singing",
                "90s Pop",
                "Boy Band",
                "Ballad",
            ],
            vocal_showcase=True,
            modulation={
                "from_key": "Em",
                "to_key": "F#m",
                "section": "Key Change",
            },
            vocal_harmony_hints={
                "Chorus": "Boy-band stacks: melody + upper harmony on title hook.",
                "Final Chorus": "Same stacks a whole step up in F#m — brighter, more open vowels.",
            },
            harmonic_analysis={
                "progression_summary": "Em–C–G verse; chorus C–D–Em; modulates to F#m",
                "scale_suggestions": {
                    "Em": ["E natural minor", "E minor pentatonic"],
                    "C": ["C major"],
                    "G": ["G major"],
                    "D": ["D major"],
                    "F#m": ["F# natural minor", "F# minor pentatonic"],
                },
            },
            backing_character="vocal_ballad_90s",
        ),
    }


def _baby_one_more_time_chart_pack() -> dict[str, Any]:
    """Baby One More Time — Britney Spears (C minor, pop, 4/4, 93 BPM).

    Simplified practice catalog version stored in **C minor** (concert key).
    Omits Vocal Break, Interlude, and Bridge. One list item = one bar;
    ``|`` marks in-bar half-bar splits (e.g. ``Ab|Bb``).
    """
    def _hold(chord: str, bars: int) -> list[str]:
        return [chord] * bars

    def _verse_block() -> list[str]:
        pattern = (
            _hold("Cm", 2)
            + _hold("G", 2)
            + _hold("Eb", 2)
            + _hold("Fm", 1)
            + _hold("G", 1)
        )
        return pattern * 2

    def _pre_chorus() -> list[str]:
        return (
            _hold("Cm", 2)
            + _hold("G", 2)
            + _hold("Eb", 2)
            + _hold("Fm", 1)
            + _hold("G", 1)
        )

    def _chorus() -> list[str]:
        phrase_1 = (
            _hold("Cm", 2)
            + _hold("G", 2)
            + _hold("Eb", 2)
            + _hold("Fm", 1)
            + _hold("G", 1)
        )
        phrase_2 = (
            _hold("Cm", 2)
            + _hold("G", 2)
            + ["Ab|Bb"]
            + _hold("Eb", 1)
            + _hold("Fm", 1)
            + _hold("G", 1)
        )
        return phrase_1 + phrase_2

    intro = _hold("Cm", 8)
    ending = _hold("Cm", 8)

    intermediate = {
        "Intro": list(intro),
        "Verse 1": _verse_block(),
        "Pre-Chorus 1": _pre_chorus(),
        "Chorus 1": _chorus(),
        "Verse 2": _verse_block(),
        "Pre-Chorus 2": _pre_chorus(),
        "Chorus 2": _chorus(),
        "Final Chorus": _chorus(),
        "Ending": list(ending),
    }

    beginner = dict(intermediate)

    def _adv(ch: str) -> str:
        if "|" in ch:
            return "|".join(_adv(p.strip()) for p in ch.split("|") if p.strip())
        return {
            "Cm": "Cm7",
            "G": "G7",
            "Eb": "Ebmaj7",
            "Fm": "Fm7",
            "Ab": "Abmaj7",
            "Bb": "Bb7",
        }.get(ch, ch)

    advanced = {
        name: [_adv(c) for c in chords] for name, chords in intermediate.items()
    }

    section_order = list(intermediate.keys())
    return {
        "key": "Cm",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Max Martin",
        "lyric_cues": {
            "Intro": ["Iconic Cm vamp — synth/piano pickup before verse"],
            "Verse 1": [
                "Oh baby, baby — (breath) intimate verse delivery",
                "Cm · G · Eb · Fm · G loop — steady pop groove",
            ],
            "Pre-Chorus 1": ["Build into chorus — conserve energy for lift"],
            "Chorus 1": [
                "Hit me baby one more time — title hook",
                "Ab|Bb half-bar lift into Eb turnaround",
            ],
            "Verse 2": ["Second verse — same groove as Verse 1"],
            "Pre-Chorus 2": ["Pre-chorus 2 — push toward final lifts"],
            "Chorus 2": ["Chorus 2 — fuller production feel"],
            "Final Chorus": ["Final chorus — biggest energy, hold title hook"],
            "Ending": ["Cm fade — 8-bar outro vamp"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**C minor** simplified practice chart (**4/4**, 93 BPM). "
                "Stored and displayed in concert key **Cm**; no capo transpose. "
                "Omits Vocal Break, Interlude, and Bridge for a consistent "
                "practice-mode form. Tags: Pop · 90s Pop · Vocal Showcase."
            ),
            default_bpm=93,
            default_groove="Pop",
            time_signature="4/4",
            repertoire_tags=["Pop", "90s Pop", "Vocal Showcase"],
            vocal_showcase=True,
            harmonic_analysis={
                "progression_summary": "Cm–G–Eb–Fm–G verse/pre-chorus; chorus adds Ab–Bb lift",
                "scale_suggestions": {
                    "Cm": ["C natural minor", "C minor pentatonic"],
                    "G": ["G major", "G mixolydian"],
                    "Eb": ["Eb major"],
                    "Fm": ["F natural minor"],
                    "Ab": ["Ab major"],
                    "Bb": ["Bb major"],
                },
            },
            backing_character="pop_ballad_90s",
        ),
    }


def _iwont_say_in_love_chart_pack() -> dict[str, Any]:
    """I Won't Say (I'm in Love) — Disney's Hercules (C, Broadway/gospel, 4/4).

    Susan Egan & the Muses. Slash harmony drives the Broadway sound — preserve
    **C/G**, **G/C**, **G/B**, **G/A**, **Am/G**, **C/E**, **C/D**, **Fmaj7/G**,
    etc. Vocal call-and-response; piano/gospel backing, not guitar strumming.
    """
    verse1 = [
        "C/G",
        "Fmaj7/G",
        "F6/G",
        "C/G",
        "F/G",
        "G7",
        "Am",
        "C/D",
        "D7",
        "G",
        "F/G",
        "G",
        "F/G",
        "G",
    ]

    pre1 = [
        "C",
        "F",
        "G",
        "C",
        "Am",
        "Am/G",
        "F",
        "C/E",
        "Dm7",
        "Gsus",
        "G",
    ]

    chorus1 = [
        "C",
        "G/C",
        "C",
        "G/B",
        "Am",
        "G/A",
        "Am",
        "Am/G",
        "Fmaj7",
        "G/F",
        "Fmaj7/G",
        "G",
        "C",
    ]

    verse2 = [
        "C",
        "Fmaj7/G",
        "F6",
        "C/E",
        "G7",
        "Am",
        "C/D",
        "D",
        "G",
        "F/G",
        "G",
        "F/G",
        "G",
    ]

    pre2 = [
        "C",
        "F",
        "G",
        "C",
        "Am",
        "F",
        "C/E",
        "Dm7",
        "F/G",
    ]

    chorus2 = [
        "C",
        "G/C",
        "C",
        "G/B",
        "Am",
        "G/A",
        "Am/G",
        "Fmaj7",
        "G/F",
        "Fmaj7",
        "F/G",
    ]

    ensemble = [
        "G",
        "Fmaj7/G",
        "G",
        "C",
        "G/C",
        "C",
        "G/B",
        "Am",
        "G/A",
        "Am",
        "Am/G",
        "Fmaj7",
        "G/F",
        "Fmaj7",
        "G",
        "C",
    ]

    tag = ["Am", "F", "G/F", "Fmaj7/G", "G", "C"]

    intermediate = {
        "Verse 1": list(verse1),
        "Pre-Chorus 1": list(pre1),
        "Chorus 1": list(chorus1),
        "Verse 2": list(verse2),
        "Pre-Chorus 2": list(pre2),
        "Chorus 2": list(chorus2),
        "Ensemble Chorus": list(ensemble),
        "Tag": list(tag),
    }

    def _beg(ch: str) -> str:
        head = ch.split("/")[0].strip()
        return (
            head.replace("Fmaj7", "F")
            .replace("F6", "F")
            .replace("Dm7", "Dm")
            .replace("Gsus", "G")
            .replace("G7", "G")
            .replace("D7", "D")
            .replace("maj7", "")
            .replace("sus", "")
            .replace("m7", "m")
        )

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }
    advanced = {name: list(chords) for name, chords in intermediate.items()}

    section_order = list(intermediate.keys())
    return {
        "key": "C",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Alan Menken & David Zippel",
        "lyric_cues": {
            "Verse 1": [
                "Meg — conversational storytelling; (breath) before Muses enter",
                "If there's a prize — light, not belting yet",
            ],
            "Pre-Chorus 1": [
                "(Call) Muses: 'Honey, you mean the ones who…'",
                "(Response) gospel push on **Gsus → G**",
            ],
            "Chorus 1": [
                "Title hook — 'I won't say I'm in love' (breath)",
                "Slash bass walk **G/B · G/A · Am/G** — keep vowels forward",
            ],
            "Verse 2": ["Second verse — same intimacy as Verse 1"],
            "Pre-Chorus 2": ["Muses tighter — answer phrases shorter"],
            "Chorus 2": ["Chorus lift — brighter, still controlled"],
            "Ensemble Chorus": [
                "(Call-and-response) full Muses gospel stack",
                "Biggest energy — Broadway finale; blend over volume",
                "Shout responses on **G** pickups",
            ],
            "Tag": ["Final tag — (breath) resolve on **C**"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**Disney's Hercules** — Meg & the Muses (**C major**, **4/4**, "
                "~92 BPM). **Broadway / gospel pop** ballad: preserve slash "
                "voicings (**C/G**, **G/C**, **G/B**, **G/A**, **Am/G**, "
                "**C/E**, **C/D**, **Fmaj7/G**, **F6/G**, **F/G**, **Gsus**). "
                "Vocal phrasing, call-and-response, and ensemble harmony drive "
                "the chart — backing uses piano/gospel pads, brushed drums, "
                "light bass (not rock guitar strumming). Verse sparse; "
                "pre-chorus tension; chorus fuller; **Ensemble Chorus** = finale. "
                "Tags: Disney · Broadway · Musical Theatre · Female Vocal "
                "Showcase · Ensemble Vocal · Gospel Pop."
            ),
            default_bpm=92,
            default_groove="Ballad",
            time_signature="4/4",
            repertoire_tags=[
                "Disney",
                "Broadway",
                "Musical Theatre",
                "Female Vocal Showcase",
                "Ensemble Vocal",
                "Gospel Pop",
            ],
            vocal_showcase=True,
            broadway_disney=True,
            call_and_response={
                "Pre-Chorus 1": "Muses interrupt Meg — short call phrases, gospel answers.",
                "Pre-Chorus 2": "Tighter banter — leave space for ensemble punches.",
                "Ensemble Chorus": "Full Muses choir — call-and-response gospel stack.",
            },
            vocal_harmony_hints={
                "Chorus 1": "Gospel-tinged thirds above melody on slash walks.",
                "Ensemble Chorus": "Ensemble stacks + shout responses on G pickups.",
            },
            harmonic_analysis={
                "progression_summary": "C major Broadway slashes; gospel sus + maj7 color",
                "scale_suggestions": {
                    "C": ["C major", "C mixolydian (gospel color)"],
                    "Am": ["A natural minor", "A minor pentatonic"],
                    "Fmaj7": ["F major", "F lydian"],
                    "G7": ["G mixolydian"],
                    "D7": ["D mixolydian"],
                },
            },
            backing_character="broadway_gospel",
        ),
    }


def _how_far_ill_go_chart_pack() -> dict[str, Any]:
    """How Far I'll Go — Disney's Moana (E → F, inspirational ballad, 4/4).

    Auli'i Cravalho. Preserve slash bass **B/D#**, **E/G#**, **Dm/C**, **Ab/G**,
    **Dm7b5** and the full **Ending Descent**. Piano/strings Disney soundtrack
    feel — not rock guitar strumming.
    """
    verse = ["E", "F#m", "C#m", "A"] * 2

    def _pre() -> list[str]:
        return ["C#m", "B/D#", "E", "Am"]

    chorus_a = [
        "E",
        "B",
        "C#m",
        "A",
        "E",
        "B",
        "C#m",
        "Am",
        "E",
    ]

    verse2 = ["E", "F#m", "C#m", "A", "E", "F#m", "C#m", "A", "E/G#"]

    chorus_b = [
        "E",
        "B",
        "C#m",
        "A",
        "E",
        "B",
        "C#m",
        "A",
    ]

    final_chorus = [
        "F",
        "C",
        "Dm",
        "Bb",
        "F",
        "C",
        "Dm",
        "Dm/C",
    ]

    ending_descent = ["Ab", "Ab/G", "Fm", "Dm7b5", "C"]

    intermediate = {
        "Verse 1": list(verse),
        "Pre-Chorus 1": _pre(),
        "Chorus A": list(chorus_a),
        "Verse 2": list(verse2),
        "Pre-Chorus 2": _pre(),
        "Chorus B": list(chorus_b),
        "Key Change": ["N.C."],
        "Final Chorus": list(final_chorus),
        "Ending Descent": list(ending_descent),
    }

    def _beg(ch: str) -> str:
        if ch == "N.C.":
            return "N.C."
        # Drop the slash bass and simplify the half-diminished chord; every other
        # minor chord KEEPS its minor quality.  (This used to strip every "m",
        # turning Dm -> D, Fm -> F, F#m -> F# and Dm7b5 -> "Ddi" - wrong chords that
        # only stayed hidden while Beginner dropped the Final Chorus / Ending Descent.)
        head = ch.split("/")[0].strip()
        return head.replace("m7b5", "dim")

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }
    advanced = {name: list(chords) for name, chords in intermediate.items()}

    section_order = list(intermediate.keys())
    return {
        "key": "E",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Lin-Manuel Miranda & Mark Mancina",
        "lyric_cues": {
            "Verse 1": [
                "Moana — intimate storytelling; (breath) on 'I've been staring at the edge'",
                "Piano-led — keep vowels warm, not pushed",
            ],
            "Pre-Chorus 1": [
                "Build — 'I know everybody has a calling' (breath)",
                "B/D# bass walk lifts into chorus",
            ],
            "Chorus A": [
                "Title — 'How far I'll go' (breath) emotional peak",
                "See the line where the sky meets the sea — open vowels",
            ],
            "Verse 2": [
                "Second verse — E/G# color on last bar",
                "Deeper commitment in delivery",
            ],
            "Pre-Chorus 2": ["Stronger arc than Pre-Chorus 1"],
            "Chorus B": ["Chorus lift — fuller strings, same heart"],
            "Key Change": [
                "★ Modulate **E major → F major** — energy step up",
                "(breath) then Final Chorus downbeat",
            ],
            "Final Chorus": [
                "F major — biggest orchestral support",
                "Dm/C bass descent — don't rush the slash",
            ],
            "Ending Descent": [
                "Dramatic Disney resolution — Ab · Ab/G · Fm · Dm7b5 · C",
                "Hold each change; (breath) before final C",
            ],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**Disney's Moana** — How Far I'll Go (**E major** → **F major**, "
                "**4/4**, ~84 BPM). Inspirational Disney ballad: preserve "
                "**B/D#**, **E/G#**, **Dm/C**, **Ab/G**, **Dm7b5** and the full "
                "**Ending Descent** (do not simplify). Piano/strings/cinematic "
                "pads — not rock guitar. Verse sparse; pre-chorus build; chorus "
                "wider; key change lifts energy; final chorus + ending = emotional "
                "payoff. Tags: Disney · Musical Theatre · Female Vocal Showcase · "
                "Broadway · Inspirational Ballad · Karaoke Friendly."
            ),
            default_bpm=84,
            default_groove="Ballad",
            time_signature="4/4",
            repertoire_tags=[
                "Disney",
                "Musical Theatre",
                "Female Vocal Showcase",
                "Broadway",
                "Inspirational Ballad",
                "Karaoke Friendly",
            ],
            vocal_showcase=True,
            broadway_disney=True,
            disney_ballad=True,
            modulation={
                "from_key": "E",
                "to_key": "F",
                "section": "Key Change",
            },
            vocal_harmony_hints={
                "Chorus A": "Melody forward — strings pad; save biggest tone for Final Chorus.",
                "Final Chorus": "Brighter vowels in F; let Dm/C bass lead the line down.",
                "Ending Descent": "Storytelling resolution — each slash is a new emotional color.",
            },
            harmonic_analysis={
                "progression_summary": "E major verse/chorus; modulates to F; dramatic ending descent",
                "scale_suggestions": {
                    "E": ["E major", "E major pentatonic"],
                    "F#m": ["F# natural minor"],
                    "C#m": ["C# natural minor"],
                    "A": ["A major"],
                    "F": ["F major"],
                    "Dm": ["D natural minor"],
                },
            },
            backing_character="disney_cinematic",
        ),
    }


def _viva_la_vida_chart_pack() -> dict[str, Any]:
    """Viva La Vida — Coldplay (stored in the recording's concert key, Ab major; guitarists play C-D-G-Em shapes, tonic G, with a capo on fret 1; 4/4, ~138 BPM).

    Main loop **Db · Ebadd11 · Ab · Fm** (the C · Dadd11 · G · Em capo-1 shapes, up a semitone) —
    preserve **Ebadd11** (do not simplify to Eb except beginner charts). Orchestral arena-pop backing — strings ostinato,
    cinematic percussion, not acoustic strumming.
    """

    from music_theory import transpose_sections_dict

    def _four() -> list[str]:
        return ["C", "Dadd11", "G", "Em"]

    def _chorus_with_bm() -> list[str]:
        return _four() * 3 + ["C", "Dadd11", "Bm", "Em"]

    oh_section = (
        ["C", "Em", "C", "Em", "C", "Em", "Dadd11", "Dadd11"]
        + _four()
        + _four()
    )

    intermediate = {
        "Intro": _four() + _four(),
        "Verse 1": _four() + _four(),
        "Interlude": _four() + _four(),
        "Verse 2": _four() * 4,
        "Chorus 1": _chorus_with_bm(),
        "Interlude 2": _four() + _four(),
        "Verse 3": _four() * 4,
        "Chorus 2": _chorus_with_bm(),
        "Bridge / Oh Section": oh_section,
        "Final Chorus": _chorus_with_bm(),
        "Outro": ["C", "Dadd11", "Bm", "Em"] * 2,
    }

    def _beg_line(chords: list[str]) -> list[str]:
        return [c.replace("Dadd11", "D") for c in chords]

    beginner = {name: _beg_line(chords) for name, chords in intermediate.items()}
    advanced = {name: list(chords) for name, chords in intermediate.items()}
    intermediate = transpose_sections_dict(intermediate, "G", "Ab")
    beginner = transpose_sections_dict(beginner, "G", "Ab")
    advanced = transpose_sections_dict(advanced, "G", "Ab")

    section_order = list(intermediate.keys())
    return {
        "key": "Ab",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Coldplay",
        "lyric_cues": {
            "Intro": [
                "Strings establish the pulse — (breath) before the vocal enters",
                "Orchestral pop — keep time with the ostinato, not a folk strum",
            ],
            "Verse 1": [
                "I used to rule the world — narrative, restrained drums",
                "Steady string movement under the vocal",
            ],
            "Chorus 1": [
                "Arena lift — fuller percussion and bigger strings",
                "Cm → Fm tag at the end — don't rush the handoff",
            ],
            "Bridge / Oh Section": [
                "Dynamic contrast — expansive 'oh' moment",
                "Ebadd11 hold bars — let the harmony ring",
            ],
            "Final Chorus": [
                "Biggest arrangement — anthem climax",
                "Open vowels; ride the orchestral build",
            ],
            "Outro": [
                "Resolve with anthem feel — gradual release",
            ],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**Viva La Vida** — Coldplay (**Ab major** concert, the recording's key; "
                "guitarists play **C-D-G-Em** shapes with a capo on fret **1**; **4/4**, ~**138 BPM**). "
                "Core loop: **Db · Ebadd11 · Ab · Fm** "
                "(preserve **Ebadd11** on intermediate/advanced). **Cm** appears at "
                "chorus/outro tags. Backing: orchestral strings, pizzicato/driving "
                "ostinato, cinematic percussion, bass, light piano, arena drums — "
                "not plain acoustic strumming or jazz reharm. Intro sets pulse; "
                "verses restrained; choruses widen; bridge/oh expands; final chorus "
                "is the climax. Tags: Coldplay · Orchestral Pop · Arena Pop · "
                "Britpop · Karaoke Friendly · Vocal Showcase."
            ),
            default_bpm=138,
            default_groove="Pop groove",
            time_signature="4/4",
            repertoire_tags=[
                "Coldplay",
                "Orchestral Pop",
                "Baroque Pop",
                "Arena Pop",
                "Britpop",
                "Karaoke Friendly",
                "Vocal Showcase",
            ],
            vocal_showcase=True,
            concert_key="Ab",
            guitar_friendly_key="G",
            capo_note="Capo 1 (G shapes: C-D-G-Em) · concert key Ab major",
            vocal_harmony_hints={
                "Verse 1": "Storytelling tone — let strings carry momentum; stay inside the pulse.",
                "Chorus 1": "Brighter, declarative — save peak energy for Final Chorus.",
                "Bridge / Oh Section": "Widest dynamic — long vowels on the 'oh' lifts.",
                "Final Chorus": "Full arena delivery — commit to the Cm → Fm cadence.",
            },
            harmonic_analysis={
                "progression_summary": (
                    "Ab major loop Db–Ebadd11–Ab–Fm (IV–V–I–vi) with Cm color in "
                    "chorus/outro tags; guitarists read it as C–Dadd11–G–Em shapes with capo 1"
                ),
                "scale_suggestions": {
                    "Db": ["Db major", "Db major pentatonic"],
                    "Ebadd11": ["Eb mixolydian", "Ab major"],
                    "Ab": ["Ab major"],
                    "Fm": ["F natural minor", "Ab major"],
                    "Cm": ["C natural minor"],
                },
            },
            backing_character="disney_cinematic",
        ),
    }


def _vienna_chart_pack() -> dict[str, Any]:
    """Vienna — Billy Joel (G major, piano ballad, 4/4).

    Capo-3 guitar chart reads in **G**; preserve Joel color tones (**G6**,
    **Faug**, **B9sus**, **Eb7**, **B5/F#**, slash walks). Piano-centric
    arrangement — not guitar-strumming logic.
    """
    intro = [
        "G6",
        "Faug",
        "F7",
        "B7sus4",
        "C/G",
        "Am7b5",
        "Bm7",
        "G",
    ]

    def _verse_a() -> list[str]:
        return ["Em", "G", "D", "F", "C", "G", "A", "B9sus", "B"]

    def _verse_b() -> list[str]:
        return ["Em", "G", "D", "F", "C", "G", "F#m", "B9sus", "B"]

    def _chorus(*, with_b5: bool = False) -> list[str]:
        tail = ["D", "G", "B5/F#"] if with_b5 else ["D", "G"]
        return [
            "C",
            "D",
            "G",
            "D/F#",
            "Em",
            "G/D",
            "C",
            "F#m",
            "B7",
            "Em7",
            "A7",
            "Eb7",
            *tail,
        ]

    instrumental = ["Em", "G", "D", "F", "C", "G", "F#m", "B9sus", "B"]

    outro = ["E7", "A7", "N.C.", "D", "G"]

    intermediate = {
        "Intro": list(intro),
        "Verse 1": _verse_a() + _verse_b(),
        "Chorus 1": _chorus(with_b5=True),
        "Verse 2": _verse_a() + _verse_b(),
        "Chorus 2": _chorus(),
        "Instrumental": list(instrumental),
        "Chorus 3": _chorus(),
        "Final Chorus": _chorus(),
        "Outro": list(outro),
    }

    def _beg(ch: str) -> str:
        if ch == "N.C.":
            return "N.C."
        head = ch.split("/")[0].strip()
        return (
            head.replace("G6", "G")
            .replace("Faug", "F")
            .replace("B7sus4", "B7")
            .replace("B9sus", "B7")
            .replace("Am7b5", "Am")
            .replace("Bm7", "Bm")
            .replace("Em7", "Em")
            .replace("Eb7", "Eb")
            .replace("B5", "B")
            .replace("aug", "")
            .replace("sus4", "")
            .replace("sus", "")
            .replace("m7b5", "dim")
            .replace("maj7", "")
            .replace("m7", "m")
        )

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }
    advanced = {name: list(chords) for name, chords in intermediate.items()}

    section_order = list(intermediate.keys())
    return {
        "key": "G",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Billy Joel",
        "lyric_cues": {
            "Intro": ["Iconic Joel intro — G6 · Faug · chromatic color"],
            "Verse 1": [
                "Slow down, you crazy child — (breath) storytelling",
                "Intimate piano; let lyrics lead",
            ],
            "Chorus 1": [
                "Vienna waits for you — (breath) emotional lift",
                "Eb7 borrowed color — don't rush the slash walks",
            ],
            "Verse 2": ["Second verse — deepen the narrative"],
            "Instrumental": ["Melodic piano fill — same harmony as verse tail"],
            "Final Chorus": ["Biggest peak — richest voicings, still reflective"],
            "Outro": ["E7 · A7 · N.C. — gradual release into D · G"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**G major** piano ballad (**4/4**, ~126 BPM quarter-note, slowly with a slight lilt). Guitar chart "
                "often played with **capo 3** (Em shapes). Preserve Joel "
                "colors: **G6**, **Faug**, **F7**, **B7sus4**, **C/G**, "
                "**Am7b5**, **B9sus**, **D/F#**, **G/D**, **Em7**, **Eb7**, "
                "**B5/F#**. Piano-centric — not rock guitar strumming. Verse "
                "intimate; chorus fuller; instrumental piano fills; final "
                "chorus = emotional peak; outro relaxes. Advanced study: "
                "secondary dominants & modal interchange. Tags: Billy Joel · "
                "Piano Ballad · Singer-Songwriter · Storytelling · Vocal "
                "Showcase."
            ),
            default_bpm=126,
            default_groove="Ballad",
            time_signature="4/4",
            capo_note="Capo 3 (Em-shape chart) · sounding key G major",
            repertoire_tags=[
                "Billy Joel",
                "Piano Ballad",
                "Singer-Songwriter",
                "Storytelling Song",
                "Vocal Showcase",
            ],
            vocal_showcase=True,
            piano_centric=True,
            harmonic_analysis={
                "progression_summary": (
                    "G major with chromatic passing (Faug, Eb7) and "
                    "secondary dominants (A7, E7); slash bass voice-leading"
                ),
                "scale_suggestions": {
                    "G": ["G major", "G mixolydian (passing F7)"],
                    "Em": ["E natural minor", "E dorian (Em7–A7)"],
                    "Eb7": ["Ab major / borrowed bVII color (modal interchange)"],
                    "F#m": ["F# natural minor (ii in G)"],
                },
                "study_topics": [
                    "Secondary dominant analysis",
                    "Modal interchange awareness",
                    "Slash-chord voice leading",
                ],
            },
            backing_character="piano_ballad_joel",
        ),
    }


def _attya_chart_pack() -> dict[str, Any]:
    """All the Things You Are — Jerome Kern (AABA, 36 bars, 4/4).

    Flagship jazz standard: **Ab** opening, key centres **Ab**, **C**, **Eb**,
    **G**, **E**, ending in **Ab**. One list item = one bar; preserve
    **maj7**, **m7**, **dim7**, and dominant **7** qualities exactly.
    """
    section_a = [
        "Fm7",
        "Bbm7",
        "Eb7",
        "Abmaj7",
        "Dbmaj7",
        "G7",
        "Cmaj7",
        "Cmaj7",
    ]
    # A2 is A down a fourth (Cm7 Fm7 Bb7 Ebmaj7 / Abmaj7 ... Gmaj7), the
    # bridge is the G / E key-centre pair, and the last A is 12 bars (the
    # standard 4-bar tag). Chords follow the Real Book style chart.
    section_a2 = [
        "Cm7",
        "Fm7",
        "Bb7",
        "Ebmaj7",
        "Abmaj7",
        "Am7|D7",
        "Gmaj7",
        "Gmaj7",
    ]
    section_bridge = [
        "Am7",
        "D7",
        "Gmaj7",
        "Gmaj7",
        "F#m7",
        "B7",
        "Emaj7",
        "C7#5",
    ]
    section_a3 = [
        "Fm7",
        "Bbm7",
        "Eb7",
        "Abmaj7",
        "Dbmaj7",
        "Dbm7",
        "Cm7",
        "Bdim7",
        "Bbm7",
        "Eb7",
        "Abmaj7",
        "Abmaj7",
    ]

    intermediate = {
        "A": list(section_a),
        "A2": list(section_a2),
        "Bridge": list(section_bridge),
        "A3": list(section_a3),
    }

    def _beg(ch: str) -> str:
        if "|" in ch:
            return "|".join(_beg(p.strip()) for p in ch.split("|") if p.strip())
        head = ch.split("/")[0].strip()
        return (
            head.replace("maj7", "")
            .replace("m7b5", "dim")
            .replace("dim7", "dim")
            .replace("m7", "m")
            .replace("#5", "")
            .replace("b5", "")
        )

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }
    advanced = {name: list(chords) for name, chords in intermediate.items()}

    scale_hints = {
        "Fm7": ["F Dorian"],
        "Bbm7": ["Bb Dorian"],
        "Eb7": ["Eb Mixolydian"],
        "Abmaj7": ["Ab Ionian"],
        "Dbmaj7": ["Db Lydian"],
        "G7": ["G Mixolydian", "G altered (advanced)"],
        "Cmaj7": ["C Ionian"],
        "Bdim7": ["Whole-half diminished"],
        "Dbm7": ["Db Dorian"],
        "Cm7": ["C Dorian"],
        "Bb7": ["Bb Mixolydian"],
        "Ebmaj7": ["Eb Ionian"],
        "F#m7": ["F# Dorian"],
        "B7": ["B Mixolydian"],
        "Emaj7": ["E Ionian"],
        "C7#5": ["C whole-tone", "C altered"],
        "Am7": ["A Dorian"],
        "D7": ["D Mixolydian", "D altered (advanced)"],
        "Gmaj7": ["G Ionian"],
    }

    section_order = list(intermediate.keys())
    return {
        "key": "Ab",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Jerome Kern · Oscar Hammerstein II",
        "lyric_cues": {
            "A": ["Ab major — ii–V–I opening (Fm7 · Bbm7 · Eb7 · Abmaj7), then Db and C"],
            "A2": ["A down a fourth: Eb major (Cm7 · Fm7 · Bb7 · Ebmaj7), then Ab, then G"],
            "Bridge": ["G major (Am7 · D7 · Gmaj7), then E major (F#m7 · B7 · Emaj7) and an altered C7#5 back to F minor"],
            "A3": ["Return to Ab; Dbm7 · Cm7 · Bdim7 · Bbm7 · Eb7 lead to a final Abmaj7 (12-bar last section)"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**AABA** (36 bars, **4/4**). Opens in **Ab major** (medium "
                "swing default — flagship bebop/improvisation vehicle, not "
                "a ballad treatment). Preserve all qualities: **maj7**, "
                "**m7**, **dim7**, dominant **7** — do not simplify. "
                "Form: **A** (1–8), **A2** (9–16, down a fourth), **Bridge** "
                "(17–24, G then E, ending on **C7#5**) and **A3** (25–36), "
                "which ends in Ab with a 4-bar tag. Flagship chart for ii–V–I, modulations, "
                "and bebop vocabulary. Tags: Jazz Standard · Essential "
                "Repertoire · Improvisation · Bebop."
            ),
            default_bpm=72,
            # This is this song's one authoritative default_groove field --
            # infer_groove_style() only falls back to genre/title heuristics
            # when this is falsy, so a wrong value here silently overrides
            # everything else. Was "Ballad", which conflicted with this
            # song's own jazz_standard_flagship/Bebop repertoire tags below;
            # a bebop-repertoire flagship standard is swung.
            default_groove="Jazz swing",
            time_signature="4/4",
            # Beginner would otherwise keep only A and A2 and stop mid-form in G.
            full_form_levels=["Beginner"],
            form="AABA (36 bars)",
            repertoire_tags=[
                "Jazz Standard",
                "Essential Repertoire",
                "Improvisation",
                "Bebop",
                "ii-V-I Progressions",
                "Advanced Harmony",
                "Great American Songbook",
            ],
            jazz_standard_flagship=True,
            harmonic_analysis={
                "progression_summary": (
                    "Modulating AABA through Ab, Db, C, Eb, G, E, and back to Ab"
                ),
                "key_centers": [
                    {
                        "section": "A (bars 1–8)",
                        "center": "Ab major → C major",
                        "progression": "Fm7 → Bbm7 → Eb7 → Abmaj7 → Dbmaj7 → G7 → Cmaj7",
                    },
                    {
                        "section": "A2 (bars 9–16)",
                        "center": "Eb major → Ab major → G major",
                        "progression": "Cm7 → Fm7 → Bb7 → Ebmaj7 → Abmaj7 → Am7|D7 → Gmaj7",
                    },
                    {
                        "section": "Bridge (bars 17–24)",
                        "center": "G major → E major",
                        "progression": "Am7 → D7 → Gmaj7 → F#m7 → B7 → Emaj7 → C7#5",
                    },
                    {
                        "section": "A3 (bars 25–36)",
                        "center": "Ab major",
                        "progression": "Fm7 → Bbm7 → Eb7 → Abmaj7 → Dbmaj7 → Dbm7 → Cm7 → Bdim7 → Bbm7 → Eb7 → Abmaj7",
                    },
                ],
                "ii_v_i_groupings": [
                    "Bars 1–3: Fm7–Bbm7–Eb7 (ii–V–I in Ab)",
                    "Bars 5–7: Dbmaj7–G7–Cmaj7 (IV–V7–I toward C)",
                    "Bars 9–12: Cm7–Fm7–Bb7–Ebmaj7 (ii–V–I in Eb)",
                    "Bars 14–15: Am7|D7–Gmaj7 (ii–V–I in G)",
                    "Bars 17–19: Am7–D7–Gmaj7 (ii–V–I in G)",
                    "Bars 21–23: F#m7–B7–Emaj7 (ii–V–I in E)",
                    "Bars 29–33: Dbm7–Cm7–Bdim7–Bbm7–Eb7 (chromatic descent to Ab)",
                ],
                "guide_tone_notes": (
                    "Follow 3rds/7ths through each ii–V: e.g. Abmaj7 3rd→7th "
                    "voice-leading into Dbmaj7; G7 tritone resolves to Cmaj7."
                ),
                "improvisation_notes": (
                    "Outline guide tones on changes, then use mode per chord "
                    "from scale_suggestions; target chord tones on beats 1 "
                    "and 3 in swing. Reharmonization-friendly on every ii–V."
                ),
                "scale_suggestions": scale_hints,
            },
            jazz_ballad=False,
            backing_character="jazz_standard_flagship",
        ),
    }


def _satin_doll_chart_pack() -> dict[str, Any]:
    """Satin Doll — Duke Ellington / Strayhorn (AABA + turnaround, 4/4).

    **C major** swing standard. Each **ii–V** cell is one bar with in-bar
  splits (``Dm7|G7``). AABA = 32 bars; optional 4-bar **Turnaround** tag.
    """
    def _a_tail(*, ending: str = "turn") -> list[str]:
        # Bar 6 is the chromatic Abm7|Db7 (ii-V in Gb) in every opened chart.
        # Bar 7 is a plain C bar; bar 8 is Em7b5|A7b9 only on the first A
        # (the turnaround into the second A) and a held C elsewhere.
        tail = ["Cmaj7", "Em7b5|A7b9"] if ending == "turn" else ["Cmaj7", "Cmaj7"]
        return [
            "Dm7|G7",
            "Dm7|G7",
            "Em7|A7",
            "Em7|A7",
            "Am7|D7",
            "Abm7|Db7",
            *tail,
        ]

    section_b = [
        "Gm7|C7",
        "Gm7|C7",
        "Fmaj7",
        "Fmaj7",
        "Am7|D7",
        "Am7|D7",
        "Dm7|G7",
        "Dm7|G7",
    ]

    turnaround = ["Dm7|G7", "Em7|A7", "Am7|D7", "G7"]

    intermediate = {
        "A": _a_tail(),
        "A2": _a_tail(ending="hold"),
        "B (Bridge)": list(section_b),
        "A3": _a_tail(ending="hold"),
        "Turnaround": list(turnaround),
    }

    def _beg(ch: str) -> str:
        if "|" in ch:
            return "|".join(_beg(p.strip()) for p in ch.split("|") if p.strip())
        head = ch.split("/")[0].strip()
        head = head.replace("m7b5", "m").replace("7b9", "")
        return head.replace("maj7", "").replace("m7", "m").replace("7", "")

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }
    advanced = {name: list(chords) for name, chords in intermediate.items()}

    scale_hints = {
        "Dm7": ["D Dorian"],
        "G7": ["G Mixolydian", "G altered (advanced)"],
        "Em7": ["E Dorian"],
        "A7": ["A Mixolydian", "A altered (advanced)"],
        "Am7": ["A Dorian"],
        "D7": ["D Mixolydian", "D altered (advanced)"],
        "Cmaj7": ["C Ionian"],
        "B7": ["B Mixolydian", "B altered (advanced)"],
        "Bb7": ["Bb Mixolydian"],
        "Gm7": ["G Dorian"],
        "C7": ["C Mixolydian", "C altered (advanced)"],
        "Fmaj7": ["F Ionian", "F Lydian"],
        "Abm7": ["Ab Dorian"],
        "Db7": ["Db Mixolydian", "Db Lydian dominant"],
        "Em7b5": ["E Locrian"],
        "A7b9": ["A Phrygian dominant", "A altered"],
    }

    section_order = list(intermediate.keys())
    return {
        "key": "C",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Duke Ellington · Billy Strayhorn · Johnny Mercer",
        "lyric_cues": {
            "A": ["Chain of ii–V's in C — Dm7|G7 pickup feel; Abm7|Db7 chromatic ii–V in bar 6"],
            "A2": ["Second A — hold on Cmaj7 (bar 8 stays on C into the bridge)"],
            "B (Bridge)": ["Bridge to F — Gm7|C7 · Fmaj7 · Am7|D7 · Dm7|G7"],
            "A3": ["Return of A — same as first A"],
            "Turnaround": ["Tag: Dm7|G7 · Em7|A7 · Am7|D7 · G7 back to top"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**C major** AABA swing standard (**4/4**, ~128 BPM medium "
                "swing; **110–130** bossa in groove picker). **32-bar** head "
                "(A–A2–B–A3) plus optional **4-bar turnaround**. Preserve "
                "**m7**, **maj7**, and dominant **7** — use **Dm7|G7** "
                "half-bar splits for each ii–V bar; bar 6 of each A is the chromatic "
                "**Abm7|Db7** ii–V. Core jazz repertoire "
                "alongside Autumn Leaves, ATTYA, Blue Bossa. Piano: shell "
                "voicings on 2 and 4; guitar: Freddie Green-style comp; bass: "
                "walking quarter notes in swing. Tags: Jazz Standard · Swing · "
                "Duke Ellington · Big Band · ii-V-I · Essential Standards."
            ),
            default_bpm=128,
            default_groove="Jazz swing",
            time_signature="4/4",
            # Beginner would otherwise keep only A and A2 and drop the bridge.
            full_form_levels=["Beginner"],
            form="AABA (32 bars) + Turnaround (4 bars)",
            repertoire_tags=[
                "Jazz Standard",
                "Swing",
                "Duke Ellington",
                "Big Band",
                "Jazz Repertoire",
                "ii-V-I Progressions",
                "Improvisation",
                "Essential Standards",
            ],
            jazz_standard_flagship=True,
            harmonic_analysis={
                "progression_summary": "Chain of ii–V progressions in C and brief F major bridge",
                "key_centers": [
                    {
                        "section": "A / A3 (bar 8 held on Cmaj7 in A3)",
                        "center": "C major",
                        "progression": "Dm7|G7 · Em7|A7 · Am7|D7 · Abm7|Db7 · Cmaj7 · Em7b5|A7b9 (first A only)",
                    },
                    {
                        "section": "A2",
                        "center": "C major",
                        "progression": "Same chain; resolves to Cmaj7",
                    },
                    {
                        "section": "B (Bridge)",
                        "center": "F major",
                        "progression": "Gm7|C7 · Fmaj7 · Am7|D7 · Dm7|G7 · return to C via ii–V chain",
                    },
                ],
                "ii_v_i_groupings": [
                    "Dm7|G7 (ii–V in C)",
                    "Em7|A7 (ii–V in D / secondary)",
                    "Am7|D7 (ii–V in G / secondary)",
                    "Gm7|C7 (ii–V in F)",
                    "Abm7|Db7 (chromatic ii–V in Gb, bar 6 of each A)",
                    "Turnaround: Dm7|G7 · Em7|A7 · Am7|D7 · G7",
                ],
                "guide_tone_notes": (
                    "Connect 3rds and 7ths across each ii–V: e.g. Dm7 (F,C) → G7 (B,F) "
                    "→ Cmaj7; keep guide tones on beats 1 and 3 when walking or comping."
                ),
                "improvisation_notes": (
                    "Use Dorian on minors, Mixolydian or altered on dominants; "
                    "target chord tones through each ii–V in swing eighths."
                ),
                "comping_notes": {
                    "Piano": "Shell voicings (rootless 3–7) on beats 2 and 4; Charleston rhythm optional.",
                    "Guitar": "Muted quarter-note Freddie Green comp; highlight ii–V pairs.",
                    "Bass": "Walking quarters: root–chord tone–scale–approach on each bar.",
                },
                "scale_suggestions": scale_hints,
            },
            jazz_ballad=False,
            backing_character="jazz_swing_standard",
        ),
    }


def _wave_chart_pack() -> dict[str, Any]:
    """Wave — Antônio Carlos Jobim (D major, bossa nova, 4/4).

    Published AABA form: a 12-bar A (10 bars of changes plus a two-bar
    **Dm7 | G7** vamp) and an 8-bar bridge, played as a 4-bar **Dm7 | G7**
    intro, three A passes around a bridge, an instrumental chorus and a
    final A with the same bridge, and a 4-bar vamp outro. Preserve
    **Bbdim7**, **D7b9**, **Gm6**, **F#7**, **B7b9** and the split bars.
    """
    # Published form (AABA, 44 bars: A = 12, bridge = 8). Sources: Guitar
    # Composer's Toolbox "Wave in D" (bar grid), guitartabs.cc Wave chords (10-bar
    # A + Dm7|G7 vamp, 8-bar bridge), standardrepertoire.com (44 bars, AABA),
    # PianoGroove (Real Book bar 24 beat 3 = B7b9).  One item = one bar; the
    # Dm7|G7 vamp bars and bar 10 Bb7|A7 are split bars.
    intro_outro_int = ["Dm7|G7"] * 4
    intro_outro_beg = ["Dm|G7"] * 4

    verse_adv = [
        "Dmaj7", "Bbdim7", "Am7", "D7b9",
        "Gmaj7", "Gm6", "F#13|F#7b13", "B9|B7b9",
        "E9", "Bb7|A7", "Dm7|G7", "Dm7|G7",
    ]
    verse = [
        "Dmaj7", "Bbdim7", "Am7", "D7b9",
        "Gmaj7", "Gm6", "F#7", "B7b9",
        "E7", "Bb7|A7", "Dm7|G7", "Dm7|G7",
    ]
    verse_beg = [
        "D", "Bbdim", "Am", "D7",
        "G", "Gm", "F#7", "B7",
        "E7", "Bb7|A7", "Dm|G7", "Dm|G7",
    ]

    # Bridge: bars 1-6 agree in two charts (Gm7 C7 Fmaj7 Fmaj7 Fm7 Bb7, with the
    # descending bass Bb-A-Ab in the Toolbox slash voicings); bars 7-8 Gm7 A7 per
    # the Real Book-style chart (guitartabs prints Ebmaj7 for bar 7: MED, held).
    bridge = ["Gm7", "C7", "Fmaj7", "Fmaj7", "Fm7", "Bb7", "Gm7", "A7"]
    bridge_adv = [
        "Gm7/Bb", "C7/Bb", "Fmaj7/A", "Fmaj7/A",
        "Fm7/Ab", "Bb7/Ab", "Gm7", "A7",
    ]
    bridge_beg = ["Gm", "C7", "F", "F", "Fm", "Bb7", "Gm", "A7"]

    order = [
        "Intro", "Verse 1", "Verse 2", "Bridge", "Verse 3",
        "Instrumental", "Bridge 2", "Final Verse", "Outro",
    ]

    def _form(intro_outro, v, br):
        return {
            "Intro": list(intro_outro),
            "Verse 1": list(v),
            "Verse 2": list(v),
            "Bridge": list(br),
            "Verse 3": list(v),
            "Instrumental": list(v),
            "Bridge 2": list(br),
            "Final Verse": list(v),
            "Outro": list(intro_outro),
        }

    intermediate = _form(intro_outro_int, verse, bridge)
    beginner = _form(intro_outro_beg, verse_beg, bridge_beg)
    advanced = _form(intro_outro_int, verse_adv, bridge_adv)

    scale_hints = {
        "Dm7": ["D Dorian"],
        "G7": ["G Mixolydian", "G Altered"],
        "F#13": ["F# Mixolydian"],
        "F#7b13": ["F# Altered"],
        "B9": ["B Mixolydian"],
        "E9": ["E Mixolydian"],
        "Fmaj7": ["F Ionian", "F Lydian"],
        "Fm7": ["F Dorian"],
        "Fmaj7/A": ["F Ionian", "F Lydian"],
        "Gm7/Bb": ["G Dorian"],
        "C7/Bb": ["C Mixolydian"],
        "Fm7/Ab": ["F Dorian"],
        "Bb7/Ab": ["Bb Mixolydian"],
        "Dmaj7": ["D Ionian", "D Lydian"],
        "Bbdim7": ["Whole-Half Diminished"],
        "Am7": ["A Dorian"],
        "D7b9": ["D Half-Whole Diminished", "D Altered"],
        "Gmaj7": ["G Ionian", "G Lydian"],
        "Gm6": ["G Melodic Minor"],
        "F#7": ["F# Mixolydian", "F# Altered"],
        "B7b9": ["B Phrygian Dominant", "B Half-Whole Diminished"],
        "Bm7": ["B Dorian"],
        "E7": ["E Mixolydian"],
        "Bb7": ["Bb Mixolydian"],
        "A7": ["A Mixolydian", "A Altered"],
        "Gm7": ["G Dorian"],
        "C7": ["C Mixolydian", "C Altered"],
    }

    section_order = list(intermediate.keys())
    return {
        "key": "D",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Antônio Carlos Jobim",
        "lyric_cues": {
            "Intro": ["Bossa turnaround — Dm7 | G7 vamp, one bar each (nylon guitar + brushes)"],
            "Verse 1": ["So close your eyes for that's a lovely way to be…"],
            "Verse 2": ["Second verse — same harmonic story, fuller bass movement"],
            "Bridge": ["Richer harmony — Fmaj7 · Fm7 · Bb7 against a descending bass"],
            "Verse 3": ["Third verse before instrumental"],
            "Instrumental": ["Solo section — ideal for jazz improvisation over the form"],
            "Bridge 2": ["Second bridge — Gm7 · A7 lift back toward D"],
            "Final Verse": ["Last vocal pass — gentle dynamic peak"],
            "Outro": ["Dm7 | G7 fade — classic bossa ending"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**D major** bossa nova standard (**4/4**, ~120 BPM bossa default; "
                "**Ballad** or **Jazz swing** in groove picker for alternate feel). "
                "Authentic Jobim production: nylon-string guitar, acoustic bass, "
                "brushes, light percussion, piano, soft strings — **not** rock drums "
                "or heavy strumming. Verse: light bossa groove; bridge: richer "
                "harmony and tension; instrumental: solo-friendly; outro: gentle "
                "fade on **Dm7 | G7**. Preserve all listed chord colors exactly. "
                "Core Brazilian jazz repertoire alongside Girl from Ipanema, "
                "Corcovado, One Note Samba, Desafinado."
            ),
            default_bpm=120,
            default_groove="Bossa nova",
            time_signature="4/4",
            form="Intro · Verse ×3 · Bridge ×2 · Instrumental · Outro",
            full_form_levels=["Beginner", "Intermediate"],
            repertoire_tags=[
                "Jazz Standard",
                "Bossa Nova",
                "Antônio Carlos Jobim",
                "Brazilian Jazz",
                "Advanced Harmony",
                "Improvisation",
                "Essential Repertoire",
            ],
            jazz_standard_flagship=True,
            harmonic_analysis={
                "progression_summary": (
                    "D major bossa with chromatic diminished approach, "
                    "Gm6/F#7 color, and Dm7–G7 turnaround bookends"
                ),
                "key_centers": [
                    {
                        "section": "Intro / Outro",
                        "center": "D major (turnaround)",
                        "progression": "Dm7 | G7 (ii–V in D, one bar)",
                    },
                    {
                        "section": "Verse",
                        "center": "D major → G major",
                        "progression": (
                            "Dmaj7 → Bbdim7 → Am7 → D7b9 → Gmaj7 → Gm6 → F#7 → "
                            "B7b9 → E7 → Bb7|A7 → Dm7|G7 → Dm7|G7"
                        ),
                    },
                    {
                        "section": "Bridge",
                        "center": "F / D major approach",
                        "progression": "Gm7 → C7 → Fmaj7 → Fmaj7 → Fm7 → Bb7 → Gm7 → A7",
                    },
                    {
                        "section": "Instrumental",
                        "center": "D major (solo form)",
                        "progression": "Same 12-bar A changes; ends on the Dm7 | G7 vamp into the outro",
                    },
                ],
                "ii_v_i_groupings": [
                    "Intro/Outro: Dm7 | G7 (ii–V in D, one bar)",
                    "Verse bars 3–5: Am7 → D7b9 → Gmaj7 (ii–V–I in G)",
                    "Verse bars 11–12: Dm7 | G7 (ii–V in D, one bar each)",
                    "Bridge bars 1–3: Gm7 → C7 → Fmaj7 (ii–V–I in F)",
                    "Bridge bars 7–8: Gm7 → A7 (back toward D)",
                ],
                "substitute_dominants": [
                    "D7b9: altered dominant resolving to Gmaj7",
                    "Bb7: tritone-sub color approaching A7 / D area",
                    "B7b9: Phrygian-dominant tension before E7",
                    "Bb7|A7: chromatic approach into the Dm7 | G7 vamp",
                ],
                "guide_tone_notes": (
                    "Follow 3rds and 7ths through each Jobim change — e.g. "
                    "Am7 (C,G) → D7b9 (F#,C) → Gmaj7 (B,F#); keep voice-leading "
                    "smooth on nylon comp and walking bass."
                ),
                "improvisation_notes": (
                    "Instrumental section is the primary solo canvas — outline "
                    "guide tones, then use scale_suggestions per chord. Bossa "
                    "eighths stay relaxed; save peak intensity for the bridge "
                    "and final verse. Section-focus practice loops any verse or "
                    "bridge for isolated improvisation work."
                ),
                "comping_notes": {
                    "Guitar": "Nylon-string bossa comp — thumb bass notes, finger syncopation.",
                    "Piano": "Shell voicings and rootless clusters; light left-hand bass.",
                    "Bass": "Acoustic walking/quarter-note movement — light in verse, fuller in bridge.",
                },
                "scale_suggestions": scale_hints,
            },
            jazz_ballad=True,
            backing_character="bossa_nova_jobim",
        ),
    }


def _recorda_me_chart_pack() -> dict[str, Any]:
    """Recorda Me — Joe Henderson (concert A minor, 4/4, Latin / bossa).

    **A 10-bar intro, then a 16-bar head.** Both are taken bar by bar from the
    Learn Jazz Standards bar-lined chord chart for C instruments, with each
    chord symbol mapped to a bar and beat from the engraving's own rhythm-slash
    positions. The Eb-instrument edition was decoded separately and transposed
    back (Eb written pitch sounds a major sixth lower, so written ``F#m7`` is
    concert ``Am7``); it agrees slot for slot, which checks the extraction.

    Three further sources agree on the harmony without being bar-lined:
    Jazzadvice ("Bb major moves to Bb minor... Ab Major moves to Ab minor", a
    ii-V whose ii sits "a half step above the previous chord", and "an altered
    E7 sound" at the end), TrueFire's path through Bb, Ab, Gb then Gm, C, F and
    E7 altered, and Peter Spitzer's note that the tune opens on two extended
    minor chords a minor third apart, "4 bars of each chord".

    **One list item = one bar.** ``|`` is an in-bar half-bar split (two beats
    each in 4/4). All three tiers carry the **same bar grid** and differ only in
    chord colour, so nothing resyncs between levels.

    **OPEN, documented rather than guessed - bar 8 of the head.** The chart
    holds ``Cm7`` from bar 5 beat 1 and prints ``F7`` at **bar 8 beat 3**: the
    dominant gets only the last two beats of the A section. Both editions place
    it identically, and Jazz Video Lessons describes the A section's second half
    as a "C minor Dorian" area rather than a ii-V, which fits a long modal Cm
    with a short dominant push. Other published versions instead give Cm7 and F7
    two bars each. This chart follows the only bar-lined source available and
    leaves the slot marked unresolved in the accuracy tracker.

    **The tempo is a practice default, not a claim about the recording.** No
    source read states a BPM for the Page One recording, so ``default_bpm`` is a
    medium Latin practice tempo and ``chart_confidence['tempo']`` says exactly
    that. Do not cite it as the original tempo.

    **One feel throughout - no Latin-to-swing change.** No source documents a
    feel change anywhere in this tune: Jazzadvice calls it a "Latin swing feel"
    and Learn Jazz Standards says it "is performed as a bossa", both describing
    the whole tune. Jazzadvice also notes that no section repeats anything, so
    the A/B labels are a teaching convenience rather than a repeat structure a
    groove change could align to. A switch would have to be evidenced first.

    The intro is a separate section from the head so that it can be played once
    while improvisation choruses repeat the head alone. Making playback actually
    behave that way is the engine's job, not the catalog's.
    """
    # ---- 10-bar intro (bars 1-10 of the chart) -------------------------
    # Am7 | Bm7 | Am7 | Bm7 | Am7 | C7/G | Fmaj7 | Bbmaj7 | Am7(2) G(2) | Am7
    intro = [
        "Am7", "Bm7", "Am7", "Bm7",
        "Am7", "C7/G", "Fmaj7", "Bbmaj7",
        "Am7|G", "Am7",
    ]
    intro_beg = [
        "Am", "Bm", "Am", "Bm",
        "Am", "C7/G", "F", "Bb",
        "Am|G", "Am",
    ]
    # Bm7 is deliberately NOT extended at Advanced: the vamp sits in A Dorian
    # and Bm9 would add C#, which is outside it.  Added colour has to belong to
    # the mode, or it is a different chord rather than a richer one.
    intro_adv = [
        "Am9", "Bm7", "Am9", "Bm7",
        "Am9", "C13/G", "Fmaj9", "Bbmaj9",
        "Am9|G", "Am9",
    ]

    # ---- 16-bar head (bars 11-26, between the chart's repeat signs) ----
    # Am7 x4 | Cm7 x3 | Cm7(2) F7(2) | then the descending chain, where each
    # major seventh becomes the ii of the next key via its own parallel minor.
    head = [
        "Am7", "Am7", "Am7", "Am7",
        "Cm7", "Cm7", "Cm7", "Cm7|F7",
        "Bbmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7",
        "Gbmaj7", "Gm7|C7", "Fmaj7", "E7#9",
    ]
    head_beg = [
        "Am", "Am", "Am", "Am",
        "Cm", "Cm", "Cm", "Cm|F7",
        "Bb", "Bbm|Eb7", "Ab", "Abm|Db7",
        "Gb", "Gm|C7", "F", "E7",
    ]
    head_adv = [
        "Am9", "Am9", "Am9", "Am9",
        "Cm9", "Cm9", "Cm9", "Cm9|F13",
        "Bbmaj9", "Bbm9|Eb13", "Abmaj9", "Abm9|Db13",
        "Gbmaj9", "Gm9|C13", "Fmaj9", "E7#9",
    ]

    order = ["Intro", "Head", "Solo Form", "Head Out"]

    def _form(intro_cells: list[str], head_cells: list[str]) -> dict[str, list[str]]:
        return {
            "Intro": list(intro_cells),
            "Head": list(head_cells),
            "Solo Form": list(head_cells),
            "Head Out": list(head_cells),
        }

    beginner = _form(intro_beg, head_beg)
    intermediate = _form(intro, head)
    advanced = _form(intro_adv, head_adv)

    scale_hints = {
        "Am7": ["A Dorian", "A natural minor"],
        "Am9": ["A Dorian"],
        "Bm7": ["B Dorian"],
        "C7/G": ["C Mixolydian"],
        "C13/G": ["C Mixolydian"],
        "Cm7": ["C Dorian"],
        "Cm9": ["C Dorian"],
        "F7": ["F Mixolydian"],
        "F13": ["F Mixolydian"],
        "Bbmaj7": ["Bb Ionian", "Bb Lydian"],
        "Bbmaj9": ["Bb Ionian"],
        "Bbm7": ["Bb Dorian"],
        "Eb7": ["Eb Mixolydian"],
        "Abmaj7": ["Ab Ionian"],
        "Abm7": ["Ab Dorian"],
        "Db7": ["Db Mixolydian"],
        "Gbmaj7": ["Gb Ionian"],
        "Gm7": ["G Dorian"],
        "C7": ["C Mixolydian"],
        "Fmaj7": ["F Ionian", "F Lydian"],
        "E7#9": ["E Altered", "A harmonic minor"],
        "E7": ["E Altered", "A harmonic minor"],
    }

    arrangement_notes = (
        "**Concert A minor, 4/4, Latin / bossa.** A **10-bar intro** then a "
        "**16-bar head**; the intro is a separate section so improvisation "
        "choruses can repeat the head without it. Intro: **Am7 | Bm7 | Am7 | "
        "Bm7 | Am7 | C7/G | Fmaj7 | Bbmaj7 | Am7(2) G(2) | Am7**. Head: "
        "**Am7 x4**, then **Cm7** as a modal area, then the tune's signature "
        "descent - **Bbmaj7 | Bbm7(2) Eb7(2) | Abmaj7 | Abm7(2) Db7(2) | "
        "Gbmaj7 | Gm7(2) C7(2) | Fmaj7 | E7(#9)** - where each major seventh "
        "turns into the ii of the next key through its own parallel minor, "
        "resolving by an altered E7 back to the top. **One chart bar = one "
        "playback bar**; pipe tokens are in-bar half-bar splits, and all three "
        "levels share the same bar grid. "
        "**UNRESOLVED:** the bar-lined source gives the A section's dominant "
        "only the last two beats of bar 8 (**Cm7|F7**); other published "
        "versions give Cm7 and F7 two bars each. "
        "**TEMPO IS A PRACTICE DEFAULT:** no source read states the original "
        "recording's tempo, so 140 is a practice setting and not a claim about "
        "Page One. "
        "**NO GROOVE CHANGE:** no source documents a Latin-to-swing move in "
        "this tune; two describe a single whole-tune feel. Do not add one "
        "without evidence."
    )

    return {
        "key": "Am",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": order,
        "extensions": _ext(
            default_bpm=140,
            default_groove="Bossa nova",
            time_signature="4/4",
            # Nothing here is worth trimming: dropping "Head Out" or the solo
            # chorus would shorten the practice form arbitrarily, and the bar
            # grids are identical across levels.
            full_form_levels=["Beginner", "Intermediate"],
            arrangement_notes=arrangement_notes,
            chart_confidence={
                "chords": "high",
                "timing": "medium",
                "tempo": "practice-default",
                "form": "high",
            },
            repertoire_tags=[
                "Jazz Standard",
                "Bossa Nova",
                "Joe Henderson",
                "Improvisation",
                "Hard Bop",
            ],
            harmonic_analysis={
                "progression_summary": (
                    "A minor modal opening a minor third apart (Am7 / Cm7), "
                    "then major sevenths descending by whole step, each becoming "
                    "the ii of the next key, and an altered E7 back to the top"
                ),
                "concert_key": "Am",
                "scale_suggestions": scale_hints,
                "key_centers": [
                    {
                        "section": "Intro",
                        "center": "A Dorian (modal vamp)",
                        "progression": (
                            "Am7 | Bm7 | Am7 | Bm7 | Am7 | C7/G | Fmaj7 | "
                            "Bbmaj7 | Am7|G | Am7"
                        ),
                    },
                    {
                        "section": "Head, bars 1-8",
                        "center": "A minor then C minor (Dorian areas)",
                        "progression": "Am7 x4 | Cm7 x3 | Cm7|F7",
                    },
                    {
                        "section": "Head, bars 9-16",
                        "center": "Bb -> Ab -> Gb -> F, back to A minor",
                        "progression": (
                            "Bbmaj7 | Bbm7|Eb7 | Abmaj7 | Abm7|Db7 | Gbmaj7 | "
                            "Gm7|C7 | Fmaj7 | E7#9"
                        ),
                    },
                ],
            },
        ),
    }


def _tenor_madness_chart_pack() -> dict[str, Any]:
    """Tenor Madness — Sonny Rollins (concert B♭, 12-bar jazz blues, 4/4, swing).

    Bar by bar from the Learn Jazz Standards bar-lined chord chart for C
    instruments, each symbol mapped to a bar and beat from the engraving's own
    rhythm-slash positions. **The B♭-instrument edition was decoded separately
    and transposed back** (B♭ written pitch sounds a major second lower, so
    written ``C7`` is concert ``B♭7``) and it agrees on **every one of the twelve
    bars**, which checks the extraction rather than the publisher:

        written  C7 | F7 | C7 | C7 | F7 | F#dim7 | C7 | A7 | Dm7 | G7 | C7 A7 | Dm7 G7
        concert Bb7 | Eb7| Bb7| Bb7| Eb7| Edim7  | Bb7| G7 | Cm7 | F7 | Bb7 G7| Cm7 F7

    **One list item = one bar.** ``|`` splits a bar into equal parts, so
    ``"Bb7|G7"`` is two beats each in 4/4.

    Features the owner asked to be verified, and where each one is:

    * **Quick change** - IV in bar 2 (``Eb7``), back to I in bar 3.
    * **The #IV diminished passing chord** in bar 6 (``Edim7``), between the IV
      of bar 5 and the I of bar 7.
    * **VI7 in bar 8** (``G7``), the secondary dominant into the ii.
    * **ii-V in bars 9-10** (``Cm7`` then ``F7``), one bar each.
    * **A I-VI7-ii-V turnaround across bars 11-12**, in **half-bar changes**:
      ``Bb7 G7 | Cm7 F7``. This is the only place the harmonic rhythm doubles,
      and it is preserved at all three levels rather than flattened.

    **No introduction and no ending exist in this source.** The chart is exactly
    twelve bars over three four-bar systems, numbered 1, 5 and 9, with nothing
    before or after. So none is invented here: the arrangement is the head plus
    one repeatable solo chorus, and the app's loop count supplies further
    choruses.

    **Tempo: the recording is fast and the default is not it.** Three sources
    put the 1956 performance at roughly **175 BPM** - Allsolos lists the solo
    sections at about 174-180, and a published play-along track states 176; a
    fourth figure of 160 is AI-derived and weighted less. ``default_bpm`` is
    deliberately a **slower practice tempo**, because this is a play-along for
    improvisation, and ``chart_confidence['tempo']`` marks it as such. Do not
    cite 140 as the recording's tempo, and do not "correct" it to 176 without
    the owner's say-so.
    """
    head = [
        "Bb7", "Eb7", "Bb7", "Bb7",
        "Eb7", "Edim7", "Bb7", "G7",
        "Cm7", "F7", "Bb7|G7", "Cm7|F7",
    ]
    # Beginner: triads where a triad carries the chord, but the DOMINANT
    # SEVENTHS stay - they are the sound of a blues, not an embellishment, and
    # the catalog's own "12-Bar Blues in F" keeps them at every level.
    head_beg = [
        "Bb7", "Eb7", "Bb7", "Bb7",
        "Eb7", "Edim", "Bb7", "G7",
        "Cm", "F7", "Bb7|G7", "Cm|F7",
    ]
    # Advanced: every added note is in the blues idiom. Bb13 only in bar 4,
    # where the 13th leans into the IV of bar 5. G7b9 is the altered VI7 into
    # the ii; Edim7 is already a colour chord and is left alone.
    head_adv = [
        "Bb9", "Eb9", "Bb9", "Bb13",
        "Eb9", "Edim7", "Bb9", "G7b9",
        "Cm9", "F13", "Bb9|G7b9", "Cm9|F13",
    ]

    intermediate = {"Head": list(head), "Solo": list(head)}
    beginner = {"Head": list(head_beg), "Solo": list(head_beg)}
    advanced = {"Head": list(head_adv), "Solo": list(head_adv)}
    order = ["Head", "Solo"]

    arrangement_notes = (
        "**Concert B♭, 4/4, jazz swing — a 12-bar blues.** Bar by bar from a "
        "bar-lined chord chart and cross-checked against the B♭-instrument "
        "edition, which agrees on all twelve bars. Form: **quick change** to "
        "``Eb7`` in bar 2; ``Eb7`` in bar 5 with the **#IV diminished** "
        "``Edim7`` passing through bar 6; **VI7** ``G7`` in bar 8; **ii–V** "
        "``Cm7``–``F7`` in bars 9–10; and a **I–VI7–ii–V turnaround in half-bar "
        "changes** across bars 11–12 (``Bb7 G7 | Cm7 F7``), which is the only "
        "doubling of the harmonic rhythm and is kept at every level. "
        "**There is no intro and no ending in the source**, so none was "
        "invented: Head plus one repeatable Solo chorus, with the loop count "
        "supplying further choruses. "
        "**The 1956 recording runs near 176 BPM; the default here is a slower "
        "practice tempo, not the record.** Beginner keeps the dominant sevenths "
        "because they are the blues itself, simplifying only ``Edim7`` and the "
        "ii; Advanced opens to 9ths and 13ths with an altered VI7. Good for "
        "tenor and alto sax, flute and trumpet: B♭ blues sits well for winds, "
        "and the single 12-bar cycle makes it a strong first blues to improvise "
        "over."
    )

    scale_hints = {
        "Bb7": ["Bb Mixolydian", "Bb Blues Scale", "Bb Minor Pentatonic"],
        "Bb9": ["Bb Mixolydian", "Bb Blues Scale"],
        "Bb13": ["Bb Mixolydian"],
        "Eb7": ["Eb Mixolydian", "Bb Blues Scale"],
        "Eb9": ["Eb Mixolydian"],
        "Edim7": ["E Whole-Half Diminished"],
        "Edim": ["E Whole-Half Diminished"],
        "G7": ["G Altered", "G Half-Whole Diminished"],
        "G7b9": ["G Half-Whole Diminished", "G Altered"],
        "Cm7": ["C Dorian"],
        "Cm9": ["C Dorian"],
        "Cm": ["C Dorian"],
        "F7": ["F Mixolydian", "F Altered"],
        "F13": ["F Mixolydian"],
    }

    return {
        "key": "Bb",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": order,
        "composer": "Sonny Rollins",
        "lyric_cues": {
            "Head": ["Riff head — stated in unison, then straight into solos"],
            "Solo": ["One 12-bar chorus — loop it for as many choruses as you want"],
        },
        "scale_hints": scale_hints,
        "extensions": _ext(
            arrangement_notes=arrangement_notes,
            default_bpm=140,
            default_groove="Jazz swing",
            time_signature="4/4",
            form="12-bar jazz blues",
            jazz_standard_flagship=True,
            # Both levels keep the whole twelve bars: a blues with a section
            # missing is not a blues.
            full_form_levels=["Beginner", "Intermediate"],
            chart_confidence={
                "chords": "high",
                "timing": "high",
                "tempo": "practice-default",
                "form": "high",
            },
            repertoire_tags=[
                "Jazz Standard",
                "Jazz Blues",
                "Blues",
                "Saxophone Friendly",
                "Improvisation",
                "Hard Bop",
            ],
            harmonic_analysis={
                "concert_key": "Bb",
                "form": "12-bar jazz blues",
                "quick_change": "Eb7 in bar 2",
                "passing_diminished": "Edim7 in bar 6 (#IV dim)",
                "secondary_dominant": "G7 in bar 8 (VI7 into the ii)",
                "ii_v": "Cm7 - F7 in bars 9-10",
                "turnaround": "Bb7 G7 | Cm7 F7 across bars 11-12, half-bar changes",
                "recording_tempo_bpm": "~176 (sourced; NOT the default)",
            },
        ),
    }


def _sunny_side_chart_pack() -> dict[str, Any]:
    """On the Sunny Side of the Street — McHugh / Fields (concert C, 32-bar AABA).

    Bar by bar from the Learn Jazz Standards bar-lined chord chart for C
    instruments (engraved in Finale, 8 systems of 4 bars, measure numbers
    printed at 5, 9, 13, 17, 21, 25 and 29), each symbol mapped to a bar and
    beat from the engraving's rhythm-slash positions. The chart's own notation
    is normalised to this catalog's vocabulary: ``CMaj7`` -> ``Cmaj7``,
    ``B-7`` -> ``Bm7``, ``G#o7`` -> ``G#dim7``.

    **Concert key C major is confirmed by the source itself** - this is the
    C-instruments edition and it is written in C - rather than assumed.

    **One list item = one bar.** ``|`` splits a bar into equal parts: two
    chords are two beats each, and **four chords are one beat each**, which bar
    8 needs.

    Form, 32 bars, **A A B A** with eight-bar sections:

        A1  1-4   Cmaj7 | Bm7 E7 | Fmaj7 | G7 G#dim7
            5-8   Am7 | D7 | Dm7 G7 | Em7 A7 Dm7 G7
        A2  9-12  (as bars 1-4)
            13-16 Am7 | D7 | Dm7 G7 | Cmaj7
        B   17-20 C7 | C7 | Fmaj7 | Fmaj7
            21-24 Am7 | D7 | Dm7 | G7
        A3  25-28 (as bars 1-4)
            29-32 Am7 | D7 | Dm7 G7 | Cmaj7

    Features the owner asked to be verified:

    * **Secondary dominants** - ``E7`` in bar 2 (V7/vi), ``D7`` in bar 6
      (V7/V), ``A7`` in bar 8 (V7/ii), ``C7`` opening the bridge (V7/IV).
    * **A passing diminished** - ``G#dim7`` on beats 3-4 of bar 4, carrying a
      chromatic bass from the ``G7`` before it to the ``Am7`` of bar 5
      (G - G# - A).
    * **Turnarounds** - bar 8 compresses **iii-VI7-ii-V** into four single
      beats, and bars 15 and 31 run ``Dm7 G7`` as a half-bar ii-V home.
    * **Chord durations** - every half-bar and beat-level change above is the
      engraving's, not an editorial smoothing.

    **The second A: an engraving slip, caught by a second source.** The Learn
    Jazz Standards chart prints ``D7`` at bar 13 and nothing at bar 14, which
    would hold the II7 for two bars and make A2 disagree with A1 and A3 for no
    musical reason. An **independent concert chord chart** (Jazz Guitar
    Comprehensive, separately engraved, with rehearsal letters at bars 1, 9, 17
    and 25) prints **``Am7`` at bar 13 and ``D7`` at bar 14**, matching its own
    A1 and A3 - and a published analysis of Sonny Stitt's solo on the tune
    describes "the D7 in bar 6 and the Am7 before it" as the ii-V of the V,
    i.e. the same ``Am7 | D7`` pair. Two independent supports against one
    engraving, so **``Am7 | D7`` is used** and all three A sections now agree
    through their first seven bars. The LJS reading is recorded here rather
    than discarded; if someone later reads that chart and finds a two-bar D7,
    this paragraph is why it was not followed.

    A1 still ends differently from A2 and A3 on purpose: A1 runs the fast
    turnaround in bar 8, while A2 and A3 land on ``Cmaj7``.

    **Where the two charts simply disagree, this one follows the bar-lined LJS
    source**, because its rhythm-slash positions give beat-level placement that
    the other chart's spacing only implies. Those differences, recorded so the
    choice is visible rather than silent:

    * bar 2 - LJS ``Bm7 | E7`` (half bars); the other chart gives ``E7`` for
      the whole bar, which matches its page's "I - III7" description.
    * bar 8 of A1 - LJS ``Em7 A7 Dm7 G7`` on single beats; the other chart
      gives ``C6 | G7``, a plainer turnaround.
    * tonic and subdominant colour - LJS ``Cmaj7`` / ``Fmaj7``; the other
      chart ``C6`` / ``F6``. A voicing choice, not a different harmony.

    **Independently confirmed by the second source:** concert **C major**
    ("most commonly played in C Major"), **32-bar AABA in 8-bar sections**, the
    **slow-to-medium swing** feel, and bar 4's **V7 then flat-VI diminished** -
    that page says the fourth bar "is usually played with a V7 followed by
    bVIdim7", and in C, flat-VI diminished is A-flat diminished, the same four
    pitches as the ``G#dim7`` used here. ``G#`` is the spelling kept because
    the bass walks up G - G# - A into bar 5.

    **A 16-bar verse exists and is deliberately not charted.** The tune was
    introduced in Lew Leslie's *International Revue* and the second source
    describes a separate **A-B, 8+8 verse** heard on the 1930 Harry Richman
    recording. That is a verse, not an introduction, and this release charts
    the 32-bar chorus that players actually blow on. Adding the verse later is
    a decision about scope, not a correction of this chart.

    **No introduction and no ending exist in this source.** Eight systems carry
    exactly 32 bars with nothing before or after, so none is invented. The
    arrangement is the four form sections plus one repeatable solo chorus.

    **No original-recording tempo is claimed.** The tune dates from 1930 and has
    many recordings; no single one was specified, and nothing read states a BPM
    for a particular take. ``default_bpm`` is a medium-swing **practice**
    tempo and ``chart_confidence['tempo']`` says so.
    """
    a_front = ["Cmaj7", "Bm7|E7", "Fmaj7", "G7|G#dim7"]
    a1 = a_front + ["Am7", "D7", "Dm7|G7", "Em7|A7|Dm7|G7"]
    # Bars 13-14 are Am7 | D7, NOT a two-bar D7 - see "the second A" in the
    # docstring. Two sources and the standard analysis outvote one engraving.
    a2 = a_front + ["Am7", "D7", "Dm7|G7", "Cmaj7"]
    bridge = ["C7", "C7", "Fmaj7", "Fmaj7", "Am7", "D7", "Dm7", "G7"]
    a3 = a_front + ["Am7", "D7", "Dm7|G7", "Cmaj7"]
    chorus = a1 + a2 + bridge + a3  # 32 bars

    # Beginner: triads where a triad carries the chord, dominants kept because
    # they carry the function. Same rule as Tenor Madness.
    BEG = {
        "Cmaj7": "C", "Bm7": "Bm", "Fmaj7": "F", "G#dim7": "G#dim",
        "Am7": "Am", "Dm7": "Dm", "Em7": "Em",
    }
    # Advanced: additions are diatonic to C major, or idiomatic alterations of
    # a secondary dominant. Bm7 and Em7 are deliberately NOT extended - Bm9
    # and Em9 would add C# and F#, outside C major.
    ADV = {
        "Cmaj7": "Cmaj9", "Fmaj7": "Fmaj9", "G7": "G13", "Am7": "Am9",
        "Dm7": "Dm9", "D7": "D9", "C7": "C9", "E7": "E7b9", "A7": "A7b9",
    }

    def _map(cells, table):
        out = []
        for cell in cells:
            parts = [table.get(p, p) for p in cell.split("|")]
            out.append("|".join(parts))
        return out

    sections_for = lambda table: {
        "A1": _map(a1, table),
        "A2": _map(a2, table),
        "Bridge": _map(bridge, table),
        "A3": _map(a3, table),
        "Solo": _map(chorus, table),
    }

    intermediate = sections_for({})
    beginner = sections_for(BEG)
    advanced = sections_for(ADV)
    order = ["A1", "A2", "Bridge", "A3", "Solo"]

    arrangement_notes = (
        "**Concert C major, 4/4, medium swing — a 32-bar AABA.** Bar by bar "
        "from a bar-lined chord chart; the C-instruments edition is written in "
        "C, which is what confirms the concert key. **Secondary dominants:** "
        "``E7`` in bar 2 (V7/vi), ``D7`` in bar 6 (V7/V), ``A7`` in bar 8 "
        "(V7/ii) and ``C7`` opening the bridge (V7/IV). **A passing "
        "diminished** ``G#dim7`` takes beats 3–4 of bar 4, walking the bass "
        "G → G♯ → A into the ``Am7``. **Turnarounds:** bar 8 compresses "
        "iii–VI7–ii–V into four single beats, and bars 15 and 31 run "
        "``Dm7 G7`` as a half-bar ii–V home. **All three A sections agree through "
        "their first seven bars;** A1 alone ends on the fast turnaround while "
        "A2 and A3 land on ``Cmaj7``. (One chart prints a two-bar ``D7`` at "
        "bars 13–14; an independent chart and the standard analysis both give "
        "``Am7 | D7``, which is what is used.) **There is no intro and "
        "no ending in the source**, so none was invented: the four form "
        "sections plus one repeatable Solo chorus. **No original-recording "
        "tempo is claimed** — the tune is from 1930 with many recordings, and "
        "the default is a medium-swing practice tempo. Beginner uses triads "
        "with the dominants kept; Advanced adds 9ths and 13ths, leaving "
        "``Bm7`` and ``Em7`` plain because their ninths fall outside C major. "
        "Sits well for alto and tenor sax, flute and trumpet."
    )

    scale_hints = {
        "Cmaj7": ["C Ionian", "C Major Pentatonic"],
        "Cmaj9": ["C Ionian", "C Major Pentatonic"],
        "Bm7": ["B Dorian", "B Phrygian"],
        "E7": ["E Altered", "E Half-Whole Diminished"],
        "E7b9": ["E Half-Whole Diminished", "E Altered"],
        "Fmaj7": ["F Ionian", "F Lydian"],
        "Fmaj9": ["F Ionian", "F Lydian"],
        "G7": ["G Mixolydian", "G Altered"],
        "G13": ["G Mixolydian"],
        "G#dim7": ["G# Whole-Half Diminished"],
        "G#dim": ["G# Whole-Half Diminished"],
        "Am7": ["A Aeolian", "A Dorian", "A Minor Pentatonic"],
        "Am9": ["A Aeolian", "A Dorian"],
        "D7": ["D Mixolydian", "D Lydian Dominant"],
        "D9": ["D Mixolydian"],
        "Dm7": ["D Dorian"],
        "Dm9": ["D Dorian"],
        "Em7": ["E Dorian", "E Phrygian"],
        "A7": ["A Altered", "A Half-Whole Diminished"],
        "A7b9": ["A Half-Whole Diminished", "A Altered"],
        "C7": ["C Mixolydian", "F Major Pentatonic"],
        "C9": ["C Mixolydian"],
    }

    return {
        "key": "C",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": order,
        "composer": "Jimmy McHugh",
        "lyric_cues": {
            "A1": ["First A — 'Grab your coat and get your hat…'"],
            "A2": ["Second A — same front four bars, then two bars of D7"],
            "Bridge": ["B — C7 into Fmaj7, the one place the tune leaves the tonic"],
            "A3": ["Final A — lands on Cmaj7"],
            "Solo": ["One 32-bar chorus — loop it for further choruses"],
        },
        "scale_hints": scale_hints,
        "extensions": _ext(
            arrangement_notes=arrangement_notes,
            default_bpm=132,
            default_groove="Jazz swing",
            time_signature="4/4",
            form="32-bar AABA (8 + 8 + 8 + 8)",
            jazz_standard_flagship=True,
            full_form_levels=["Beginner", "Intermediate"],
            chart_confidence={
                "chords": "high",
                "timing": "high",
                "tempo": "practice-default",
                "form": "high",
            },
            repertoire_tags=[
                "Jazz Standard",
                "Medium Swing",
                "Saxophone Friendly",
                "Improvisation",
                "Great American Songbook",
            ],
            harmonic_analysis={
                "concert_key": "C",
                "form": "32-bar AABA",
                "secondary_dominants": "E7 (V7/vi) b2, D7 (V7/V) b6, A7 (V7/ii) b8, C7 (V7/IV) b17",
                "passing_diminished": "G#dim7 on beats 3-4 of bar 4 (G - G# - A bass)",
                "turnarounds": "bar 8 iii-VI7-ii-V on single beats; bars 15 and 31 Dm7 G7",
                "a2_bars_13_14": (
                    "Am7 | D7, from an independent chart plus the standard "
                    "ii-V-of-V analysis; one engraving prints a two-bar D7 and "
                    "was not followed"
                ),
                "verse": "a separate 16-bar A-B verse exists and is not charted here",
                "recording_tempo_bpm": "not claimed - no single original specified",
            },
        ),
    }


def _shadow_of_your_smile_chart_pack() -> dict[str, Any]:
    """The Shadow of Your Smile — Johnny Mandel (concert G, 32-bar ABAC, 4/4).

    Also known as the **Love Theme from *The Sandpiper*** (1965); music Johnny
    Mandel, lyric Paul Francis Webster.

    Bar by bar from the Learn Jazz Standards bar-lined chord chart for C
    instruments, every symbol mapped to a bar and beat from the engraving's own
    rhythm-slash positions. **The Bb-instrument edition was decoded separately
    and transposed back** (Bb written pitch sounds a major second lower, so
    written ``G#m7`` is concert ``F#m7``) and it agrees on **every chord**,
    including the two stacked pairs described below.

    **Concert G major**, confirmed three ways: the chart prints a one-sharp key
    signature on all eight systems; it ends on ``Gmaj7``; and G major is the
    key of the **original published editions** (the *Sandpiper* sheet and a
    1965 Alfred piano solo are both in G). Jazz sites variously list this tune
    in F# minor, C, E minor and D minor - those are performance and
    transcription choices, so one coherent published version is followed here
    rather than a blend.

    **One list item = one bar.** ``|`` splits a bar into equal parts.

    Form, 32 bars, **A B A C** in eight-bar sections (not AABA - the second A
    keeps the first four bars and changes its last two):

        A1   1-4   F#m7 | B7 | Em7 | A7
             5-8   Am7 | D7 | Gmaj7 | Cmaj7
        B    9-12  F#m7b5 | B7 | Em7 | Em7/D
             13-16 C#m7b5 | F#7b9 | F#m7b5 B7 | B7
        A2  17-20  (as bars 1-4)
            21-24  Am7 | D7 | Bm7b5 | E7b9
        C   25-28  Am7 | Cm7 F7 | Gmaj7 Bm7 | E7
            29-32  A7 | D7 | Gmaj7 | Gmaj7

    Features the owner asked to be verified:

    * **Chains of ii-V.** Bars 1-7 are a descending sequence - ``F#m7 B7`` into
      ``Em7``, ``Em7 A7`` into ``Am7``, ``Am7 D7`` into ``Gmaj7``. Bars 28-31
      run the other way, ``E7 A7 D7`` to ``Gmaj7``: a chain of dominants, not
      ii-Vs, which is why the ending lands so firmly.
    * **The A sections are NOT identical to the B section's opening.** Bars 1
      and 17 are ``F#m7``; bar 9 is ``F#m7b5``. That half-diminished is the
      chart's, and the difference is preserved.
    * **An inversion** - ``Em7/D`` in bar 12, the chart's own slash chord,
      walking the bass down from ``Em7``.
    * **Altered dominants** printed in the source, not added here: ``F#7b9``
      (bar 14) and ``E7b9`` (bar 24).
    * **Half-bar changes** in bars 15, 26 and 27. Bar 26 is unambiguous: the
      engraving places ``F7`` on the third rhythm slash.

    **Bars 15 and 27 carry two stacked symbols, and the beat split is
    inferred.** At those two places the engraver prints the second chord about
    ten points ABOVE the first rather than spacing them across the bar
    (``F#m7b5`` over ``B7`` in bar 15; ``Gmaj7`` over ``Bm7`` in bar 27), and
    the Bb edition stacks the same pairs identically, so the pairing is
    certainly real. What the engraving does **not** state is how the bar
    divides, so an even half-bar split is used, left symbol first. Both read
    musically: bar 15 prolongs the ``B7`` that bar 16 holds, and bar 27's
    ``Gmaj7 Bm7`` begins the descending-dominant run home. **Marked as
    inferred rather than sourced** - if a spaced edition turns up, this is the
    detail to check.

    **No introduction, ending or repeat marking exists in this source.** Eight
    systems carry exactly 32 bars, numbered 1, 5, 9 ... 29, with nothing before
    or after and no repeat signs. None is invented: the arrangement is the four
    form sections plus one repeatable solo chorus. A chart's silence is not
    proof that no recording has an intro, so this is a scope decision rather
    than a claim about the tune.

    **Jazz ballad feel, and an honest note about how that is delivered.** The
    groove is set to ``Jazz swing`` at a slow **80 BPM**, which is what a jazz
    ballad is: swung eighths, a walking bass and rootless piano comping, taken
    slowly. The engine's ``Ballad`` profile is a *straight*-eighth, half-time
    pop ballad with whole-note roots and arpeggiated piano, so selecting it
    would lose both the swing and the walking bass. **There is no separate
    jazz-ballad groove profile**, and brushes are not a selectable drum sound
    anywhere in the engine - so the brush character lives in the arrangement
    notes for the player to read, not in the rendered audio. Changing that
    would be an engine change and is not attempted here.

    **Tempo: published markings are known, an original-recording tempo is
    not.** The 1965 Alfred piano solo is marked to be played freely at about
    quarter = 100, and a *Sandpiper* easy-piano edition is marked moderately
    slow near 116 - but that edition is in **2/2**, so its number is a
    half-note rate and is not comparable with a quarter-note marking. No
    verified tempo for a specific original recording was found. ``default_bpm``
    is therefore a **practice** tempo chosen for expressive melody work, and
    ``chart_confidence['tempo']`` says so.

    **Latin and bossa readings are alternates, not the default.** Astrud
    Gilberto's 1965 Verve album of this title is a bossa-nova record, and the
    tune is widely played that way. The owner asked for jazz ballad as the
    default; bossa is recorded here as a documented alternative so nobody
    mistakes it for an error.
    """
    a_front = ["F#m7", "B7", "Em7", "A7"]
    a1 = a_front + ["Am7", "D7", "Gmaj7", "Cmaj7"]
    b = [
        "F#m7b5", "B7", "Em7", "Em7/D",
        "C#m7b5", "F#7b9", "F#m7b5|B7", "B7",
    ]
    a2 = a_front + ["Am7", "D7", "Bm7b5", "E7b9"]
    c = [
        "Am7", "Cm7|F7", "Gmaj7|Bm7", "E7",
        "A7", "D7", "Gmaj7", "Gmaj7",
    ]
    chorus = a1 + b + a2 + c  # 32 bars

    # Beginner: triads where a triad carries the chord; dominants keep their
    # sevenths because they carry the function. A half-diminished becomes a
    # DIMINISHED TRIAD, not a minor one - dropping to F#m would raise the fifth
    # and change the harmony, which is the defect class this catalog audits for.
    BEG = {
        "F#m7": "F#m", "Em7": "Em", "Am7": "Am", "Gmaj7": "G", "Cmaj7": "C",
        "F#m7b5": "F#dim", "C#m7b5": "C#dim", "Bm7b5": "Bdim",
        "Em7/D": "Em/D", "F#7b9": "F#7", "E7b9": "E7", "Cm7": "Cm", "Bm7": "Bm",
    }
    # Advanced: extensions that stay inside G major, plus one altered dominant.
    # B7 -> B7b9 because every B7 here resolves to Em7. Left alone on purpose:
    # F#m7 and Bm7 (their ninths, G# and C#, are outside G major), the three
    # m7b5 chords, and F#7b9 / E7b9, which the source already alters.
    ADV = {
        "Gmaj7": "Gmaj9", "Cmaj7": "Cmaj9", "Em7": "Em9", "Am7": "Am9",
        "D7": "D13", "A7": "A13", "Cm7": "Cm9", "F7": "F13", "B7": "B7b9",
    }

    def _map(cells, table):
        out = []
        for cell in cells:
            out.append("|".join(table.get(p, p) for p in cell.split("|")))
        return out

    def _sections(table):
        return {
            "A1": _map(a1, table),
            "B": _map(b, table),
            "A2": _map(a2, table),
            "C": _map(c, table),
            "Solo": _map(chorus, table),
        }

    intermediate = _sections({})
    beginner = _sections(BEG)
    advanced = _sections(ADV)
    order = ["A1", "B", "A2", "C", "Solo"]

    arrangement_notes = (
        "**Concert G major, 4/4, jazz ballad — a 32-bar ABAC.** Also known as "
        "the *Love Theme from The Sandpiper* (1965), music Johnny Mandel, "
        "lyric Paul Francis Webster. Bar by bar from a bar-lined chord chart "
        "and cross-checked against the B♭-instrument edition, which agrees on "
        "every chord. G major is confirmed by the chart's one-sharp key "
        "signature, its final ``Gmaj7``, and the original published editions. "
        "**Chains of ii–V:** bars 1–7 descend — ``F#m7 B7`` to ``Em7``, "
        "``Em7 A7`` to ``Am7``, ``Am7 D7`` to ``Gmaj7`` — while bars 28–31 run "
        "a chain of *dominants* (``E7 A7 D7``) home to ``Gmaj7``. Bars 1 and 17 "
        "are ``F#m7`` where bar 9 is ``F#m7b5``; that difference is the "
        "chart's. ``Em7/D`` in bar 12 is the source's own inversion, and "
        "``F#7b9`` and ``E7b9`` are its own altered dominants. **Half-bar "
        "changes in bars 15, 26 and 27.** "
        "**Play it as a jazz ballad:** slow swung eighths, upright bass walking "
        "in quarters but leaving space, rootless piano shells, and drums with "
        "brushes on the ride and a soft 2-and-4 — brushes are a player "
        "instruction here, not a rendered sound. Let the melody breathe across "
        "the bar lines; this is a tune for long, expressive phrasing on "
        "saxophone or flute rather than for fast lines. **Bossa nova and other "
        "Latin readings are common alternatives** (Astrud Gilberto's 1965 "
        "album of this title is a bossa record) — switch the groove to Bossa "
        "nova to practise it that way. Published editions mark about "
        "quarter = 100; the default here is slower for melody practice and is "
        "**not** a claim about any recording."
    )

    scale_hints = {
        "F#m7": ["F# Aeolian", "F# Dorian"],
        "F#m7b5": ["F# Locrian", "F# Locrian natural 2"],
        "B7": ["B Altered", "B Half-Whole Diminished", "B Mixolydian"],
        "B7b9": ["B Half-Whole Diminished", "B Altered"],
        "Em7": ["E Dorian", "E Aeolian", "E Minor Pentatonic"],
        "Em9": ["E Dorian", "E Aeolian"],
        "Em7/D": ["E Dorian"],
        "A7": ["A Mixolydian", "A Lydian Dominant"],
        "A13": ["A Mixolydian"],
        "Am7": ["A Dorian", "A Aeolian"],
        "Am9": ["A Dorian"],
        "D7": ["D Mixolydian"],
        "D13": ["D Mixolydian"],
        "Gmaj7": ["G Ionian", "G Major Pentatonic"],
        "Gmaj9": ["G Ionian", "G Major Pentatonic"],
        "Cmaj7": ["C Ionian", "C Lydian"],
        "Cmaj9": ["C Ionian", "C Lydian"],
        "C#m7b5": ["C# Locrian"],
        "F#7b9": ["F# Half-Whole Diminished", "F# Altered"],
        "Bm7b5": ["B Locrian"],
        "E7b9": ["E Half-Whole Diminished", "E Altered"],
        "Cm7": ["C Dorian"],
        "Cm9": ["C Dorian"],
        "F7": ["F Mixolydian", "F Lydian Dominant"],
        "F13": ["F Mixolydian"],
        "Bm7": ["B Aeolian", "B Dorian"],
    }

    return {
        "key": "G",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": order,
        "composer": "Johnny Mandel",
        "lyric_cues": {
            "A1": ["First A — 'The shadow of your smile…' long, sustained phrases"],
            "B": ["B — the half-diminished opening darkens it; Em7/D walks the bass down"],
            "A2": ["Second A — same first four bars, then turns to Bm7b5 E7b9"],
            "C": ["Final section — E7 A7 D7 walk home to Gmaj7"],
            "Solo": ["One 32-bar chorus — loop it for further choruses"],
        },
        "scale_hints": scale_hints,
        "extensions": _ext(
            arrangement_notes=arrangement_notes,
            default_bpm=80,
            # A jazz ballad IS a slow swing: swung eighths, walking bass,
            # rootless comping. The engine's "Ballad" profile is a
            # straight-eighth pop ballad and would lose both.
            default_groove="Jazz swing",
            time_signature="4/4",
            form="32-bar ABAC (8 + 8 + 8 + 8)",
            jazz_standard_flagship=True,
            full_form_levels=["Beginner", "Intermediate"],
            chart_confidence={
                "chords": "high",
                "timing": "medium",
                "tempo": "practice-default",
                "form": "high",
            },
            repertoire_tags=[
                "Jazz Standard",
                "Jazz Ballad",
                "Ballad",
                "Saxophone Friendly",
                "Flute Friendly",
                "Improvisation",
                "Love Theme from The Sandpiper",
                "Great American Songbook",
            ],
            harmonic_analysis={
                "concert_key": "G",
                "form": "32-bar ABAC",
                "alternate_title": "Love Theme from The Sandpiper",
                "descending_ii_vs": "bars 1-7: F#m7 B7 -> Em7, Em7 A7 -> Am7, Am7 D7 -> Gmaj7",
                "dominant_chain": "bars 28-31: E7 A7 D7 -> Gmaj7",
                "inversion": "Em7/D in bar 12",
                "altered_dominants": "F#7b9 bar 14, E7b9 bar 24 (both printed in the source)",
                "half_bar_changes": "bars 15, 26 and 27",
                "inferred_split": (
                    "bars 15 and 27 print two stacked symbols; the even "
                    "half-bar split is INFERRED, not stated by the engraving"
                ),
                "recording_tempo_bpm": (
                    "not claimed; published editions mark about quarter = 100, "
                    "and a 2/2 edition's 116 is a half-note rate"
                ),
                "alternate_feel": "bossa nova / Latin is a common reading; jazz ballad is our default",
            },
        ),
    }


def _iris_chart_pack() -> dict[str, Any]:
    """Iris — Goo Goo Dolls (B minor, alt-rock ballad, 4/4).

    Soaring 90s pop-rock ballad with gradual build. Preserve **Bsus2**,
    **Gmaj7**, **Bm/A**, **F#m**; one list item = one bar.
    """
    intro = ["Bm", "Bsus2", "G", "Gmaj7", "G"]

    def _verse() -> list[str]:
        return ["D", "Em", "G", "Bm", "A", "G"] * 2

    chorus = ["Bm", "A", "G"] * 4

    instrumental_head = (
        ["Bm", "Bm/A", "D", "D", "Bm", "Bm/A", "G", "G"] * 2
        + ["Bm", "Bsus2", "G", "G"] * 3
        + ["Bm", "Bsus2"]
    )

    build = (
        ["G", "F#m", "G", "Bm"]
        + ["G", "F#m", "Bm", "Bm"]
        + ["G", "F#m", "Bm", "Bm"]
    )

    ending_build = ["Bm", "Bm/A", "G", "G"] * 4

    outro = ["Bm", "A", "G"] * 2 + ["Bm", "A", "Bm"]

    coda = ["Bm", "Bm/A", "G", "G"] * 4

    intermediate = {
        "Intro": list(intro),
        "Verse 1": _verse(),
        "Verse 2": _verse(),
        "Chorus 1": list(chorus),
        "Interlude": list(intro),
        "Verse 3": _verse(),
        "Chorus 2": list(chorus),
        "Instrumental": list(instrumental_head),
        "Build": list(build),
        "Ending Build": list(ending_build),
        "Final Chorus": list(chorus) * 2,
        "Outro": list(outro),
        "Coda": list(coda),
    }

    def _beg(ch: str) -> str:
        head = ch.split("/")[0].strip()
        return (
            head.replace("Bsus2", "Bm")
            .replace("Gmaj7", "G")
            .replace("m7", "m")
            .replace("sus2", "")
            .replace("maj7", "")
        )

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }
    advanced = {name: list(chords) for name, chords in intermediate.items()}

    section_order = list(intermediate.keys())
    scale_hints = {
        "Bm": ["B natural minor", "B minor pentatonic"],
        "A": ["A major"],
        "G": ["G major"],
        "Em": ["E natural minor"],
        "D": ["D major"],
        "F#m": ["F# Dorian", "F# natural minor"],
    }
    return {
        "key": "Bm",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "John Rzeznik",
        "lyric_cues": {
            "Intro": ["Atmospheric Bm · Bsus2 · G — (breath) before vocal"],
            "Verse 1": ["And I'd give up forever… — intimate, conversational"],
            "Chorus 1": ["I don't want the world to see me — (breath) open vowels"],
            "Interlude": ["Guitar interlude — same as intro colors"],
            "Instrumental": ["Dynamic lift — Bm/A slash bass movement"],
            "Build": ["F#m color — push energy toward climax"],
            "Final Chorus": ["Fullest arrangement — repeat for impact"],
            "Outro": ["And I just want you to know who I am — release"],
            "Coda": ["Fade on Bm/A · G vamp"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**B minor** alt-rock ballad (**4/4**, ~154 BPM). **Not** "
                "piano-ballad or jazz comping — layered acoustic/electric "
                "guitars, pads, rock drums, melodic bass. Preserve **Bsus2**, "
                "**Gmaj7**, **Bm/A**, **F#m**. Verse: lighter acoustic; chorus: "
                "bigger drums/guitars; instrumental/build: gradual emotional "
                "swell; final chorus: peak. Karaoke-friendly vocal showcase."
            ),
            default_bpm=154,
            # Beginner/Intermediate play all 13 sections (Beginner = triad-simplified chords);
            # the global trim dropped the Interlude, Instrumental, Ending Build, Final Chorus,
            # Outro and Coda.
            full_form_levels=["Beginner", "Intermediate"],
            default_groove="Rock groove",
            time_signature="4/4",
            repertoire_tags=[
                "90s Rock",
                "Alternative Rock",
                "Pop Rock Ballad",
                "Vocal Showcase",
                "Acoustic Rock",
            ],
            vocal_showcase=True,
            vocal_range_notes=(
                "Melody mostly mid–high chest in verses; chorus soars to "
                "head-mix on 'I don't want the world to see me'. Plan breaths "
                "before each chorus entrance and the final chorus repeat."
            ),
            harmonic_analysis={
                "progression_summary": "Bm-centric with G major and D major verse color",
                "scale_suggestions": scale_hints,
            },
            alt_rock_ballad=True,
            backing_character="alt_rock_ballad",
        ),
    }


def _shalom_aleichem_chart_pack() -> dict[str, Any]:
    """Shalom Aleichem — Traditional Jewish Sabbath Song (Dm, 4/4).

    Warm Friday-night Shabbat welcome; one list item = one bar.
    Simple Dm · Gm · A · F · C harmony — no jazz reharmonization.
    """
    def _verse_full() -> list[str]:
        return (
            ["Dm", "A", "Dm", "A"]
            + ["Dm", "A", "Gm", "A"]
            + ["Dm", "F", "C", "Dm", "A"]
            + ["Gm", "A", "Dm", "A", "Dm"]
        )

    def _verse_short() -> list[str]:
        return ["Dm", "A", "Dm", "A"] + ["Dm", "A", "Gm", "A"]

    instrumental = [
        "Dm",
        "F",
        "C",
        "C",
        "Dm",
        "Dm",
        "A",
        "A",
        "Gm",
        "Gm",
        "A",
        "Dm",
        "Dm",
        "A",
        "Dm",
        "Dm",
    ]

    intermediate = {
        "Verse 1": _verse_full(),
        "Verse 2": _verse_full(),
        "Verse 3": _verse_short(),
        "Instrumental": instrumental,
        "Verse 4": _verse_full(),
        "Outro": ["Dm", "A", "Dm"],
    }
    beginner = {name: list(chords) for name, chords in intermediate.items()}
    advanced = {name: list(chords) for name, chords in intermediate.items()}
    section_order = list(intermediate.keys())

    hebrew_lyrics = {
        "Verse 1": "שלום עליכם מלאכי השלום",
        "Verse 2": "באוכם לשלום מלאכי השלום",
        "Verse 3": "ברכוני לשלום מלאכי השלום",
        "Verse 4": "צאתכם לשלום מלאכי השלום",
    }
    transliteration = {
        "Verse 1": "Shalom aleichem, mal'achei hashalom",
        "Verse 2": "Bo'achem leshalom, mal'achei hashalom",
        "Verse 3": "Barchuni leshalom, mal'achei hashalom",
        "Verse 4": "Tzeitchem leshalom, mal'achei hashalom",
    }
    scale_hints = {
        "Dm": ["D natural minor", "D minor pentatonic"],
        "Gm": ["G natural minor"],
        "A": ["A major", "A Mixolydian"],
        "F": ["F major"],
        "C": ["C major"],
    }

    return {
        "key": "Dm",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "guitar_tabs": {
            "Dm": "xx0231",
            "Gm": "355333",
            "A": "x02220",
            "F": "133211",
            "C": "x32010",
        },
        "lyric_cues": {
            "Verse 1": [
                "Shalom aleichem — soft congregational welcome",
                "breath before each four-bar phrase",
            ],
            "Verse 2": [
                "Bo'achem leshalom — answer phrase, same warmth",
                "keep vowels open and unhurried",
            ],
            "Verse 3": [
                "Barchuni leshalom — shorter verse before interlude",
                "gentle lift into instrumental",
            ],
            "Instrumental": [
                "simple melodic interlude — let the Dm cadence breathe",
                "strings / clarinet color optional",
            ],
            "Verse 4": [
                "Tzeitchem leshalom — slightly fuller than earlier verses",
                "farewell blessing tone",
            ],
            "Outro": [
                "gentle cadence on Dm — let the final minor chord ring",
                "Shabbat-table hush on the last Dm",
            ],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**D minor** Shabbat welcome (**4/4**, slow congregational pulse). "
                "Warm Friday-night table or synagogue singalong — acoustic guitar, "
                "piano, strings pad, light percussion; optional clarinet and violin. "
                "**Not** heavy drums, rock guitar, jazz reharmonization, or pop "
                "production. Verse: soft accompaniment; instrumental: simple "
                "melodic interlude; Verse 4: slightly fuller; outro: gentle Dm cadence."
            ),
            default_bpm=72,
            # Beginner/Intermediate play all 6 sections; the global trim dropped Verse 3,
            # the Instrumental and the Outro.
            full_form_levels=["Beginner", "Intermediate"],
            default_groove="Jewish ballad",
            time_signature="4/4",
            repertoire_tags=[
                "Jewish",
                "Shabbat",
                "Hebrew",
                "Traditional",
                "Congregational",
                "Family Singing",
            ],
            hebrew_lyrics=hebrew_lyrics,
            transliteration=transliteration,
            jewish_traditional=True,
            backing_character="jewish_traditional_congregational",
            harmonic_analysis={
                "progression_summary": "Dm-centered Shabbat welcome — Gm subdominant, A major dominant",
                "scale_suggestions": scale_hints,
            },
        ),
    }


def _all_of_me_chart_pack() -> dict[str, Any]:
    """All of Me — John Legend (stored in the recording's key, A-flat major; the verse loop starts on vi, Fm, but the chorus, cadences and published key are Ab; piano ballad, 4/4).

    Contemporary wedding/love ballad. The chart is the common Em-C-G-D capo shapes
    moved up one semitone to the recording's key (Fm-Db-Ab-Eb; capo 1 gives the shapes).
    Preserve **Db/Eb** (do not replace with plain Eb); one list item = one bar.
    """
    from music_theory import transpose_sections_dict

    intro = ["Em", "C", "G", "D"] * 2

    def _verse() -> list[str]:
        return (
            ["Em", "C", "G", "D"] * 2
            + ["Em", "C", "G", "D", "Em"]
            + ["C", "G", "D", "Am"]
        )

    def _pre_chorus() -> list[str]:
        return ["Am", "G", "D", "Am", "Am", "G", "D"]

    def _chorus_core() -> list[str]:
        return ["G", "Em", "Am", "C/D", "D", "G", "Em", "Am", "C/D", "D"]

    def _chorus() -> list[str]:
        return _chorus_core() + ["Em", "C", "G", "D"] * 2

    bridge = ["Am", "Am", "G", "D", "Am", "Am", "G", "D"]

    final_chorus = _chorus_core() + ["Em", "C", "G", "D"] * 4

    outro = ["Em", "C", "G", "D"] * 4

    intermediate = {
        "Intro": list(intro),
        "Verse 1": _verse(),
        "Pre-Chorus": _pre_chorus(),
        "Chorus 1": _chorus(),
        "Verse 2": _verse(),
        "Pre-Chorus 2": _pre_chorus(),
        "Chorus 2": _chorus(),
        "Bridge": list(bridge),
        "Final Chorus": list(final_chorus),
        "Outro": list(outro),
    }

    def _beg(ch: str) -> str:
        head = ch.split("/")[0].strip()
        if ch == "C/D":
            return "C/D"
        return head.replace("maj7", "").replace("m7", "m")

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }

    def _adv(ch: str) -> str:
        if ch == "C/D":
            return "C/D"
        return {
            "Em": "Em7",
            "C": "Cmaj7",
            "G": "Gmaj7",
            "D": "Dmaj7",
            "Am": "Am7",
        }.get(ch, ch)

    advanced = {name: [_adv(c) for c in chords] for name, chords in intermediate.items()}
    intermediate = transpose_sections_dict(intermediate, "G", "Ab")
    beginner = transpose_sections_dict(beginner, "G", "Ab")
    advanced = transpose_sections_dict(advanced, "G", "Ab")
    section_order = list(intermediate.keys())
    scale_hints = {
        "Fm": ["F natural minor", "F minor pentatonic"],
        "Db": ["Db major"],
        "Ab": ["Ab major"],
        "Eb": ["Eb major"],
        "Bbm": ["Bb natural minor"],
    }

    return {
        "key": "Ab",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "John Legend & Toby Gad",
        # Concert-key (sounding) voicings; the Em-shape / capo-1 view comes from the capo mode.
        "guitar_tabs": {
            "Fm": "133111",
            "Db": "x46664",
            "Ab": "466544",
            "Eb": "x68886",
            "Bbm": "x13321",
        },
        "lyric_cues": {
            "Intro": ["Piano vamp — (breath) before 'What would I do without your smart mouth'"],
            "Verse 1": [
                "Intimate verse — (breath) conversational tone",
                "Smart mouth / crazy — light, playful delivery",
                "Land Bbm color on last line before pre-chorus",
            ],
            "Pre-Chorus": [
                "Gentle build — (breath) before chorus lift",
                "Love your curves and all your edges — open vowels",
            ],
            "Chorus 1": [
                "'Cause all of me loves all of you — (breath) title hook",
                "Preserve **Db/Eb** → Eb resolution — don't rush the dominant",
                "Fuller piano + bass — wedding-song declaration",
            ],
            "Verse 2": ["Second verse — same breath map; deepen intimacy"],
            "Pre-Chorus 2": ["Build again — save energy for bridge lift"],
            "Chorus 2": ["Repeat chorus energy — blend on sustained vowels"],
            "Bridge": [
                "Emotional lift — (breath) 'How many times do I have to tell you'",
                "Strongest story moment before final chorus",
            ],
            "Final Chorus": [
                "Biggest dynamic peak — fullest piano and vocal support",
                "Extra Fm–Db–Ab–Eb passes — sustain through the climax",
            ],
            "Outro": [
                "Vamp Fm–Db–Ab–Eb — gradually release; let final Fm ring",
                "(breath) between passes as instrumentation thins",
            ],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**A-flat major** concert (the published key; the loop starts on **Fm**), "
                "**4/4**, ~126 BPM. Guitarists play the common **Em-C-G-D** shapes with a "
                "capo on fret **1**. **Piano-led** love ballad: preserve "
                "**Db/Eb** (suspended dominant — do not simplify to plain Eb). "
                "Verse intimate; pre-chorus gentle build; chorus fuller piano/"
                "bass; bridge emotional lift; final chorus = peak; outro fades. "
                "**Not** rock drums or distorted guitar. Core vocal-showcase "
                "wedding repertoire."
            ),
            default_bpm=126,
            default_groove="Ballad",
            time_signature="4/4",
            capo_note="Capo 1 (Em shapes) · concert key Ab major",
            repertoire_tags=[
                "Wedding Song",
                "Love Song",
                "Piano Ballad",
                "Vocal Showcase",
                "Contemporary Pop",
                "Karaoke Friendly",
            ],
            vocal_showcase=True,
            piano_centric=True,
            vocal_range_notes=(
                "Verse sits in comfortable mid chest; pre-chorus and chorus "
                "ask for mixed voice on sustained vowels ('all of me'). Plan "
                "breaths before each chorus and the bridge; final chorus is the "
                "highest sustained belt — warm up the top mix beforehand."
            ),
            vocal_harmony_hints=(
                "Piano ballad: let the lyric lead; soften consonants in verses "
                "and open the chorus on 'all of me'. C/D → D is the emotional "
                "punctuation — don't clip the dominant."
            ),
            harmonic_analysis={
                "progression_summary": "Ab major pop ballad on vi-IV-I-V (Fm-Db-Ab-Eb) with Bbm pre-chorus and Db/Eb dominant color",
                "scale_suggestions": scale_hints,
            },
            backing_character="piano_vocal_ballad_wedding",
        ),
    }


def _heal_the_world_chart_pack() -> dict[str, Any]:
    """Heal The World — Michael Jackson (G major, inspirational ballad, 4/4).

    Humanitarian singalong anthem. Preserve **G · Am · Bm · C · D · Em** exactly;
    one list item = one bar.
    """
    intro = ["G", "Am", "Bm", "Am"] * 2

    def _verse() -> list[str]:
        return ["G", "Am", "Bm", "Am"] * 4

    def _bridge() -> list[str]:
        return ["C", "Bm", "Am", "G", "Am", "D"]

    def _chorus() -> list[str]:
        return [
            "G",
            "C",
            "D",
            "Am",
            "G",
            "Em",
            "Bm",
            "C",
            "G",
            "D",
            "C",
            "G",
        ]

    turnaround = ["Am", "Bm", "Am"]
    ending = ["G", "Am", "Bm", "Am"] * 4

    intermediate = {
        "Intro": list(intro),
        "Verse 1": _verse(),
        "Bridge 1": _bridge(),
        "Chorus 1": _chorus(),
        "Turnaround": list(turnaround),
        "Verse 2": _verse(),
        "Bridge 2": _bridge(),
        "Chorus 2": _chorus(),
        "Bridge 3": _bridge(),
        "Final Chorus": _chorus(),
        "Ending": list(ending),
    }
    beginner = {name: list(chords) for name, chords in intermediate.items()}
    advanced = {name: list(chords) for name, chords in intermediate.items()}
    section_order = list(intermediate.keys())
    scale_hints = {
        "G": ["G major", "G major pentatonic"],
        "Am": ["A Dorian", "A minor pentatonic"],
        "Bm": ["B Phrygian", "B minor pentatonic"],
        "C": ["C Lydian", "C major pentatonic"],
        "D": ["D Mixolydian"],
        "Em": ["E natural minor", "E minor pentatonic"],
    }
    return {
        "key": "G",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Michael Jackson",
        "guitar_tabs": {
            "G": "320003",
            "Am": "x02210",
            "Bm": "x24432",
            "C": "x32010",
            "D": "xx0232",
            "Em": "022000",
        },
        "lyric_cues": {
            "Intro": ["Gentle piano/pads — (breath) before 'Think about the babies'"],
            "Verse 1": ["Intimate, warm delivery — light accompaniment"],
            "Bridge 1": ["Gradual emotional lift into the chorus"],
            "Chorus 1": [
                "Heal the world — (breath) inspirational singalong",
                "Open vowels; choir-style blend on title line",
            ],
            "Verse 2": ["Deepen the message — same warmth as Verse 1"],
            "Bridge 3": ["Final lift before the peak chorus"],
            "Final Chorus": [
                "Biggest arrangement — fullest strings and vocal support",
                "Anthem energy; audience singalong",
            ],
            "Ending": ["Peaceful fade — hopeful resolution on G · Am · Bm · Am"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**G major** inspirational pop/gospel ballad (**4/4**, ~82 BPM). "
                "Piano-led with warm strings, soft bass, inspirational drums, and "
                "choir-style backing. Verse intimate; bridge lifts; chorus anthemic; "
                "final chorus = peak. **Not** rock distortion or jazz reharm. Core "
                "Michael Jackson vocal-showcase humanitarian repertoire."
            ),
            default_bpm=82,
            default_groove="Ballad",
            time_signature="4/4",
            repertoire_tags=[
                "Michael Jackson",
                "Inspirational Ballad",
                "Pop Ballad",
                "Humanitarian Anthem",
                "Karaoke Friendly",
                "Vocal Showcase",
            ],
            vocal_showcase=True,
            vocal_range_notes=(
                "Verse in comfortable mid chest; chorus asks for mixed/head blend "
                "on sustained 'heal the world'. Plan breaths before each chorus and "
                "the final anthem pass."
            ),
            harmonic_analysis={
                "progression_summary": "G major humanitarian anthem with Am/Bm color and D lift",
                "scale_suggestions": scale_hints,
            },
            backing_character="inspirational_pop_anthem",
        ),
    }


def _beat_it_chart_pack() -> dict[str, Any]:
    """Beat It — Michael Jackson (Ebm, pop-rock groove, 4/4).

    Iconic 80s arena-rock groove. Preserve **Ebm · Db · B** exactly;
    one list item = one bar. Groove-driven, not chord-complexity driven.
    """
    intro = ["Ebm", "Ebm", "Db", "Ebm", "Db", "Ebm", "Db", "Ebm"]

    def _verse() -> list[str]:
        return ["Ebm", "Db", "Ebm", "Db", "B", "Db", "Ebm", "Db"]

    chorus = ["Ebm", "Db"] * 8
    interlude = ["Ebm"]
    solo = _verse() * 2
    fade_out = ["Ebm", "Db"] * 4

    intermediate = {
        "Intro": list(intro),
        "Verse 1": _verse(),
        "Chorus 1": list(chorus),
        "Verse 2": _verse(),
        "Chorus 2": list(chorus),
        "Interlude": list(interlude),
        "Solo": list(solo),
        "Outro Chorus": list(chorus),
        "Fade Out": list(fade_out),
    }
    beginner = {name: list(chords) for name, chords in intermediate.items()}
    advanced = {name: list(chords) for name, chords in intermediate.items()}
    section_order = list(intermediate.keys())
    scale_hints = {
        "Ebm": ["Eb minor pentatonic", "Eb natural minor", "Eb blues scale"],
        "Db": ["Db major pentatonic"],
        "B": ["B major pentatonic"],
    }
    return {
        "key": "Ebm",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Michael Jackson",
        "guitar_tabs": {
            "Ebm": "x68876",
            "Db": "x46664",
            "B": "x24442",
        },
        "lyric_cues": {
            "Intro": ["Groove hits immediately — tight Ebm · Db vamp"],
            "Verse 1": ["They told him don't you ever come around here — punchy delivery"],
            "Chorus 1": ["Beat it, beat it — (breath) stadium hook"],
            "Solo": ["Lead guitar spotlight — EVH-style energy"],
            "Outro Chorus": ["Maintain intensity — increasing energy"],
            "Fade Out": ["Chorus vamp fade — keep the pocket locked"],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**Eb minor** 80s pop-rock anthem (**4/4**, ~139 BPM). "
                "Harmonically simple (**Ebm · Db · B**) but groove-iconic: "
                "driving bass, punchy drums, rock rhythm guitar, synth support. "
                "**Not** acoustic strumming or ballad treatment. Intro establishes "
                "groove; chorus bigger; solo = peak guitar; outro stadium intensity."
            ),
            default_bpm=139,
            default_groove="Rock groove",
            time_signature="4/4",
            repertoire_tags=[
                "Michael Jackson",
                "Pop Rock",
                "Arena Rock",
                "80s Pop",
                "Groove",
            ],
            groove_based=True,
            harmonic_analysis={
                "progression_summary": "Ebm-centric three-chord pop-rock loop",
                "scale_suggestions": scale_hints,
            },
            backing_character="mj_pop_rock_groove",
        ),
    }


def _love_story_chart_pack() -> dict[str, Any]:
    """Love Story — Taylor Swift (C guitar shapes / capo 2, D concert, 4/4).

    Country-pop ballad built on **C · G · Am · F** with a signature whole-step
    key change to **D · A · Bm · G** at the final chorus. One list item = one bar.
    Preserve **Am**, **Bm**, **F**, and **G** exactly.
    """
    intro = ["C", "G", "Am", "F"]

    verse_1 = ["C", "F", "Am", "F", "C", "F", "Am", "G"]
    verse_2 = ["C", "F", "Am", "G"]

    def _pre_chorus() -> list[str]:
        return ["F", "G", "Am", "C", "F", "G", "Am", "F", "G"]

    chorus = ["C", "G", "Am", "F", "G", "C"]
    chorus_2 = ["C", "G", "Am", "F", "G", "C", "G", "Am", "F", "G"]

    solo = ["C", "C", "G", "G", "Am", "Am", "F", "G"]
    bridge = ["Am", "F", "C", "G", "Am", "F", "C", "G"]

    final_chorus = ["D", "A", "Bm", "G", "A", "D"]
    outro = ["A", "Bm", "G", "D"]

    intermediate = {
        "Intro": list(intro),
        "Verse 1": list(verse_1),
        "Pre-Chorus": _pre_chorus(),
        "Chorus": list(chorus),
        "Verse 2": list(verse_2),
        "Pre-Chorus 2": _pre_chorus(),
        "Chorus 2": list(chorus_2),
        "Solo": list(solo),
        "Bridge": list(bridge),
        "Final Chorus (Key Change)": list(final_chorus),
        "Outro": list(outro),
    }

    beginner = {name: list(chords) for name, chords in intermediate.items()}

    def _adv(ch: str) -> str:
        if ch in {"Am", "Bm", "F", "G"}:
            return ch
        return {"C": "Cadd9", "D": "Dadd9", "A": "Asus2"}.get(ch, ch)

    advanced = {
        name: [_adv(c) for c in chords]
        for name, chords in intermediate.items()
    }

    section_order = list(intermediate.keys())
    scale_hints = {
        "C": ["C Major", "C Major Pentatonic"],
        "G": ["G Major"],
        "Am": ["A Natural Minor", "A Minor Pentatonic"],
        "F": ["F Major"],
        "D": ["D Major"],
        "A": ["A Major"],
        "Bm": ["B Natural Minor"],
    }

    return {
        "key": "C",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Taylor Swift",
        "guitar_tabs": {
            "C": "x32010",
            "G": "320003",
            "Am": "x02210",
            "F": "133211",
            "D": "xx0232",
            "A": "x02220",
            "Bm": "x24432",
        },
        "lyric_cues": {
            "Intro": [
                "Acoustic storybook pickup — (breath) before 'We were both young…'",
                "C · G · Am · F sets the fairytale frame",
            ],
            "Verse 1": [
                "Intimate verse — conversational, light country-pop tone",
                "(breath) after long lines; let the guitar carry the rhythm",
            ],
            "Pre-Chorus": [
                "Gradual build — (breath) before 'That you were Romeo…'",
                "Tension climbs on F · G · Am · C",
            ],
            "Chorus": [
                "Title hook — 'Love Story' — open vowels, fuller drums enter",
                "(breath) before 'Romeo take me somewhere we can be alone'",
                "Land the F · G · C tag cleanly",
            ],
            "Verse 2": [
                "Shorter second verse — stay intimate, don't rush to pre-chorus",
            ],
            "Pre-Chorus 2": [
                "Same lift as first pre-chorus — save energy for double chorus",
            ],
            "Chorus 2": [
                "Double chorus pass — stronger bass and wider arrangement",
                "Second half repeats the hook with full band energy",
            ],
            "Solo": [
                "Fiddle/guitar solo section — support improvisation over C · G · Am · F",
            ],
            "Bridge": [
                "Emotional lift — (breath) 'Marry me, Juliet…'",
                "Quiet plea before the famous key change",
            ],
            "Final Chorus (Key Change)": [
                "Whole-step lift C → D — biggest energy of the song",
                "(breath) then commit to the brighter D · A · Bm · G hook",
                "Open up tone for the proposal moment",
            ],
            "Outro": [
                "Warm fade — reduce instrumentation on A · Bm · G · D",
                "Let the final D ring; soft ending",
            ],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**D major** concert; chart in **C shapes** (capo **2**). **4/4**, "
                "~119 BPM country-pop / acoustic ballad. Core loop **C · G · Am · F** "
                "with pre-chorus build and double chorus before solo/bridge. "
                "Signature **modulation to D · A · Bm · G** at the final chorus — "
                "do not flatten the key change. Backing: acoustic guitar, light "
                "drums, bass, optional fiddle, piano support — **not** rock/EDM/jazz "
                "reharm. Verse intimate; pre-chorus builds; chorus fullest; bridge "
                "lifts; final chorus = peak; outro thins warmly. Core beginner "
                "vocal-showcase repertoire alongside All of Me, Shallow, Friend in Me."
            ),
            default_bpm=119,
            default_groove="Ballad",
            time_signature="4/4",
            capo_note="Capo 2 (C-shape chart) · concert key D major",
            repertoire_tags=[
                "Taylor Swift",
                "Country Pop",
                "Pop Ballad",
                "Love Song",
                "Karaoke Friendly",
                "Vocal Showcase",
                "Beginner Friendly",
            ],
            vocal_showcase=True,
            modulation={
                "from_key": "C",
                "to_key": "D",
                "section": "Final Chorus (Key Change)",
            },
            vocal_range_notes=(
                "Verse and pre-chorus sit in comfortable chest/mix; chorus opens "
                "slightly. Plan breaths before each chorus and the bridge plea. "
                "Final chorus (key change up a whole step) is the highest sustained "
                "moment — warm up mix voice before the D-major lift."
            ),
            vocal_harmony_hints=(
                "Country-pop storytelling: soften consonants in verses, open the "
                "title hook on 'Love Story', and breathe before the pre-chorus "
                "lift. The C → D key change is the emotional peak — brighten tone "
                "and don't rush the Bm · G landing."
            ),
            harmonic_analysis={
                "progression_summary": "I–V–vi–IV in C; whole-step modulation to D for final chorus",
                "key_centers": [
                    {
                        "section": "Intro through Bridge",
                        "center": "C major",
                        "progression": "C · G · Am · F with pre-chorus F · G · Am · C",
                    },
                    {
                        "section": "Final Chorus / Outro",
                        "center": "D major",
                        "progression": "D · A · Bm · G · A · D (modulation up whole step)",
                    },
                ],
                "improvisation_notes": (
                    "Solo section repeats C · G · Am · F pairs — use major pentatonic "
                    "on C and A minor pentatonic on Am for beginner-friendly fills."
                ),
                "scale_suggestions": scale_hints,
            },
            acoustic_unplugged=True,
            backing_character="country_pop_acoustic_vocal",
        ),
    }


def _imagine_chart_pack() -> dict[str, Any]:
    """Imagine — John Lennon (C major, piano ballad, 4/4).

    Piano-centric ballad with **C · Cmaj7 · F** verses, descending-bass
    bridges (**Am/E · Dm7 · F/C · C/G**), and anthem chorus with **E7**.
    Preserve all slash chords and color tones exactly.

    **One list item = one bar**; ``A|B`` shares a bar (two beats each).
    Intro 4 / Verse 8 / Bridge 4 / Chorus 8 / Outro 4 = 60 bars, about 3:10
    at 76 BPM against the 3:03 recording. The earlier pack gave every chord
    its own bar (109 bars, 5:44).
    """
    intro = ["C|Cmaj7", "F", "C|Cmaj7", "F"]

    def _verse() -> list[str]:
        return ["C|Cmaj7", "F"] * 4

    def _bridge() -> list[str]:
        return ["F|Am/E", "Dm7|F/C", "G|C/G", "G7"]

    def _chorus() -> list[str]:
        return ["F|G", "C|E7"] * 3 + ["F|G", "C|Cmaj7"]

    outro = ["C|Cmaj7", "F", "C|Cmaj7", "C"]

    intermediate = {
        "Intro": list(intro),
        "Verse 1": _verse(),
        "Bridge 1": _bridge(),
        "Verse 2": _verse(),
        "Bridge 2": _bridge(),
        "Chorus": _chorus(),
        "Verse 3": _verse(),
        "Bridge 3": _bridge(),
        "Final Chorus": _chorus(),
        "Outro": list(outro),
    }

    _preserve = {"Cmaj7", "Am/E", "Dm7", "F/C", "C/G", "G7", "E7"}

    def _beg1(ch: str) -> str:
        if ch in _preserve or "/" in ch:
            return ch
        return ch.replace("maj7", "").replace("m7", "m")

    def _per_part(fn):
        return lambda cell: "|".join(fn(part) for part in cell.split("|"))

    _beg = _per_part(_beg1)

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }

    def _adv1(ch: str) -> str:
        if ch in _preserve or "/" in ch or ch in {"E", "F", "G"}:
            return ch
        if ch == "C":
            return "Cadd9"
        return ch

    _adv = _per_part(_adv1)

    advanced = {
        name: [_adv(c) for c in chords]
        for name, chords in intermediate.items()
    }

    section_order = list(intermediate.keys())
    scale_hints = {
        "C": ["C Major", "C Major Pentatonic"],
        "Cmaj7": ["C Ionian", "C Lydian"],
        "Cadd9": ["C Major", "C Major Pentatonic"],
        "F": ["F Major"],
        "G": ["G Mixolydian"],
        "Am/E": ["A Natural Minor"],
        "Dm7": ["D Dorian"],
        "F/C": ["F Major"],
        "C/G": ["C Major"],
        "G7": ["G Mixolydian", "G Altered (advanced)"],
        "E": ["E Mixolydian"],
        "E7": ["E Mixolydian", "E Altered (advanced)"],
    }

    return {
        "key": "C",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "John Lennon",
        "guitar_tabs": {
            "C": "x32010",
            "Cadd9": "x32030",
            "Cmaj7": "x32000",
            "F": "133211",
            "G": "320003",
            "Am/E": "002210",
            "Dm7": "xx0211",
            "F/C": "x33211",
            "C/G": "332010",
            "G7": "320001",
            "E": "022100",
            "E7": "020100",
        },
        "lyric_cues": {
            "Intro": [
                "Intimate piano — (breath) before 'Imagine there's no heaven…'",
                "C · Cmaj7 · F sets the reflective tone",
            ],
            "Verse 1": [
                "Sparse verse — C · Cmaj7 share a bar, then F; let each two-bar phrase breathe",
                "(breath) between phrases; conversational delivery",
            ],
            "Bridge 1": [
                "Gradual build — follow descending bass F → Am/E → Dm7 → F/C",
                "Land C/G · G7 turnaround cleanly",
            ],
            "Verse 2": ["Second verse — same intimate pacing as Verse 1"],
            "Bridge 2": ["Second bridge lift — slightly fuller than Bridge 1"],
            "Chorus": [
                "'Imagine all the people…' — open vowels, gentle dynamic lift",
                "(breath) before each F · G pickup",
                "The C → E7 turn is the emotional punctuation — don't rush it",
            ],
            "Verse 3": ["Third verse — stay intimate before final bridge"],
            "Bridge 3": ["Last bridge — build toward richest final chorus"],
            "Final Chorus": [
                "Emotional peak — widest arrangement, warmest vocal tone",
                "Same harmony as chorus; save your fullest sound here",
            ],
            "Outro": [
                "Reduce instrumentation — let final C ring",
                "Gentle fade on C · Cmaj7 · F · C (outro placement is approximate)",
            ],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**C major** piano ballad (**4/4**, ~76 BPM). **Piano-led** "
                "singer-songwriter arrangement — intimate verses on **C · Cmaj7 · F**, "
                "bridges with descending bass (**Am/E · Dm7 · F/C · C/G · G7**), "
                "chorus lift on **F · G · C · E7** (two chords per bar). One pass is "
                "**60 bars** (about 3:10 at 76 BPM, vs the 3:03 recording): intro 4, "
                "verse 8, bridge 4, chorus 8, outro 4; split bars share the bar "
                "evenly (2 beats each). Preserve **Cadd9** "
                "(optional voicing on open C bars), **Cmaj7**, all slash chords, "
                "**Dm7**, **G7**, and **E7** — do not simplify. Backing: piano primary, "
                "light bass, subtle strings, soft brushes — **not** rock drums or "
                "distorted guitar. Verse sparse; bridge builds; chorus wider; final "
                "chorus = peak; outro thins to ringing C."
            ),
            default_bpm=76,
            default_groove="Ballad",
            time_signature="4/4",
            repertoire_tags=[
                "John Lennon",
                "Piano Ballad",
                "Singer-Songwriter",
                "Classic Rock",
                "Karaoke Friendly",
                "Vocal Showcase",
            ],
            vocal_showcase=True,
            piano_centric=True,
            optional_voicings={"C": "Cadd9"},
            vocal_range_notes=(
                "Verse sits in comfortable mid chest; chorus asks for a gentle mix "
                "lift without forcing. Plan breaths before each chorus entrance and "
                "the E7 lifts; final chorus is the warmest sustained peak."
            ),
            vocal_harmony_hints=(
                "Reflective piano ballad: soften consonants in verses, open vowels on "
                "'Imagine', and breathe before each bridge descent. Follow the "
                "descending bass in the bridges with your phrasing — don't rush "
                "Am/E → Dm7 → F/C."
            ),
            harmonic_analysis={
                "progression_summary": (
                    "C major piano ballad; verse I–maj7–IV; bridge descending bass "
                    "to V; chorus F–G–I with E7 color"
                ),
                "descending_bass_line": (
                    "Bridge signature: F → Am/E → Dm7 → F/C → G → C/G → G7"
                ),
                "voice_leading_notes": (
                    "Piano comping follows slash basses: Am/E keeps E in the bass "
                    "under A minor color; F/C and C/G maintain stepwise descent; "
                    "E7 resolves toward Am in the next verse cycle."
                ),
                "piano_voicing_notes": (
                    "Use rootless left-hand shells on slashes; optional **Cadd9** "
                    "right-hand color on open C bars in intro/verse/outro."
                ),
                "improvisation_notes": (
                    "C major pentatonic over verses; Dorian on Dm7 in bridges; "
                    "Mixolydian or altered on E7 at chorus peaks."
                ),
                "scale_suggestions": scale_hints,
            },
            backing_character="piano_ballad_lennon",
        ),
    }


def _wonderwall_chart_pack() -> dict[str, Any]:
    """Wonderwall — Oasis (stored in the recording's concert key, F# minor; guitarists play Em shapes with a capo on fret 2; 4/4).

    Britpop acoustic anthem on **F#m7 · A · Esus4 · B7sus4** with **Dadd9**
    and **A/G#** in bridge/chorus (the Em7 · G · Dsus4 · A7sus4 capo-2 shapes,
    up a whole step). Preserve all sus/add9 voicings exactly.
    """
    from music_theory import transpose_sections_dict
    loop = ["Em7", "G", "Dsus4", "A7sus4"]
    intro = list(loop) * 4

    def _verse_12() -> list[str]:
        return list(loop) * 3 + ["Cadd9", "Dsus4", "A7sus4"]

    verse_3 = list(loop) * 4

    def _bridge() -> list[str]:
        return [
            "Cadd9",
            "Dsus4",
            "Em7",
            "Cadd9",
            "Dsus4",
            "Em7",
            "Cadd9",
            "Dsus4",
            "G",
            "G/F#",
            "Em7",
            "G",
            "A7sus4",
        ]

    def _chorus() -> list[str]:
        return (
            ["Cadd9", "Em7", "G"]
            + ["Em7", "Cadd9", "Em7", "G"]
            + ["Em7", "Cadd9", "Em7", "G"]
            + ["Em7"]
        )

    outro = ["Cadd9", "Em7", "G", "Em7"] * 4

    intermediate = {
        "Intro": list(intro),
        "Verse 1": _verse_12(),
        "Verse 2": _verse_12(),
        "Chorus Prep / Bridge": _bridge(),
        "Chorus": _chorus(),
        "Verse 3": list(verse_3),
        "Bridge 2": _bridge(),
        "Final Chorus": _chorus(),
        "Outro": list(outro),
    }

    beginner = {name: list(chords) for name, chords in intermediate.items()}
    advanced = {name: list(chords) for name, chords in intermediate.items()}

    intermediate = transpose_sections_dict(intermediate, "E", "F#")
    beginner = transpose_sections_dict(beginner, "E", "F#")
    advanced = transpose_sections_dict(advanced, "E", "F#")
    section_order = list(intermediate.keys())
    scale_hints = {
        "F#m7": ["F# Minor Pentatonic", "F# Natural Minor"],
        "A": ["A Major"],
        "Esus4": ["E Major"],
        "B7sus4": ["B Mixolydian"],
        "Dadd9": ["D Major"],
        "A/G#": ["A Major"],
    }

    return {
        "key": "F#m",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Noel Gallagher",
        # Concert-key (sounding) voicings; the Em-shape / capo-2 view comes from the capo mode.
        "guitar_tabs": {
            "F#m7": "242222",
            "A": "x02220",
            "Esus4": "002200",
            "B7sus4": "x24252",
            "Dadd9": "xx0230",
        },
        "lyric_cues": {
            "Intro": [
                "Iconic F#m7 · A · Esus4 · B7sus4 vamp — let chords ring",
                "(breath) before 'Today is gonna be the day…'",
            ],
            "Verse 1": [
                "Steady acoustic strumming — intimate, singalong delivery",
                "Land Dadd9 · Esus4 · B7sus4 tag at end of verse",
            ],
            "Verse 2": ["Second verse — same groove, slightly fuller feel"],
            "Chorus Prep / Bridge": [
                "Gradual build — Dadd9 · Esus4 · F#m7 lifts",
                "A · A/G# · F#m7 walkdown is the signature Oasis moment",
            ],
            "Chorus": [
                "'Maybe you're gonna be the one…' — open vowels, full strum",
                "(breath) before title hook 'Wonderwall'",
                "Fuller drums and wider guitars",
            ],
            "Verse 3": ["Third verse — four full loops, no Dadd9 tag"],
            "Bridge 2": ["Second bridge — stronger bass, build to final chorus"],
            "Final Chorus": [
                "Biggest energy — strongest singalong pass",
                "Repeat feel; belt the title hook with ringing open chords",
            ],
            "Outro": [
                "Dadd9 · F#m7 · A · F#m7 repeat and fade",
                "Gradually release strumming intensity",
            ],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**F# minor** concert (the recording's key); guitarists play **Em shapes** "
                "with a capo on fret **2**. "
                "**4/4**, ~88 BPM britpop / acoustic rock. Core vamp "
                "**F#m7 · A · Esus4 · B7sus4** — preserve **F#m7**, **Esus4**, "
                "**B7sus4**, **Dadd9**, and **A/G#** exactly (no plain E or B7 "
                "substitutions). Verse: steady acoustic strum; bridge: gradual "
                "build with G/F# bass; chorus: fuller drums and guitars; outro "
                "repeats and fades. **Not** piano ballad or jazz reharm. "
                "Classic singalong karaoke repertoire."
            ),
            default_bpm=88,
            default_groove="Pop groove",
            time_signature="4/4",
            capo_note="Capo 2 (Em shapes) · concert key F# minor",
            strumming_pattern=(
                "Typical feel: down-strokes on beats 1–3, lighter ups on 2 & 4; "
                "or D · DU · UDU per bar — keep open strings ringing."
            ),
            repertoire_tags=[
                "Britpop",
                "Oasis",
                "Acoustic Rock",
                "90s Rock",
                "Karaoke Friendly",
                "Vocal Showcase",
            ],
            vocal_showcase=True,
            vocal_range_notes=(
                "Verse sits in comfortable chest/mix; chorus opens slightly on "
                "the title hook. Plan breaths before each chorus and the bridge "
                "A/G# walk — don't rush the suspended chords."
            ),
            vocal_harmony_hints=(
                "Britpop singalong: conversational verses, open vowels on "
                "'Wonderwall', and let Esus4 · B7sus4 ring between phrases."
            ),
            harmonic_analysis={
                "progression_summary": (
                    "F#m-centric britpop loop with sus/add9 colors (Em-shape chart with capo 2); bridge "
                    "Dadd9–Esus4–F#m7 and A/G# bass walk"
                ),
                "improvisation_notes": (
                    "F# minor pentatonic over the main loop; D major over "
                    "Dadd9 bridge figures; keep fills sparse and ringing."
                ),
                "scale_suggestions": scale_hints,
            },
            acoustic_unplugged=True,
            backing_character="britpop_acoustic_oasis",
        ),
    }


def _why_georgia_chart_pack() -> dict[str, Any]:
    """Why Georgia — John Mayer (G major, acoustic rock, 4/4).

    Fingerstyle acoustic showcase: **Gsus2 · D · Dsus · D** riff, **C6/9**
    holds, Mayer color pre-chorus (**Em7 · D/F# · Cadd9 · A7sus**), atmospheric
    bridge (**Bbsus2 · Csus2 · Gm/C**). Preserve all sus/add9 voicings exactly.
    """
    def _riff(bars: int = 1) -> list[str]:
        cell = ["Gsus2", "D", "Dsus", "D"]
        return cell * bars

    def _verse() -> list[str]:
        return _riff(2) + ["C6/9", "C6/9"] + _riff(1)

    def _pre_chorus() -> list[str]:
        return ["Em7", "D/F#", "G", "Cadd9", "Em7", "D/F#", "G", "A7sus"]

    def _chorus() -> list[str]:
        return ["D", "A", "G", "D", "A", "Em7", "D", "A", "G", "Fsus2", "Cadd9"]

    def _bridge() -> list[str]:
        return (
            ["Fsus2", "Bbsus2", "Csus2", "Bbsus2"] * 2
            + ["G", "Cadd9", "Dadd4", "Cadd9"] * 2
            + ["Em7", "Dsus2", "Gm/C", "Fsus2"]
        )

    intermediate = {
        "Intro": _riff(4),
        "Verse 1": _verse(),
        "Verse Build": _pre_chorus(),
        "Chorus": _chorus(),
        "Intro Riff Return": _riff(1),
        "Verse 2": _verse(),
        "Pre-Chorus": _pre_chorus(),
        "Chorus 2": _chorus() + ["G", "Gmaj7"],
        "Bridge": _bridge(),
        "Verse 3": _verse(),
        "Final Build": ["Em7", "D/F#", "G", "A7sus"],
        "Final Chorus": _chorus() + ["G"],
        "Outro": _riff(2),
    }

    _signature = {
        "Gsus2",
        "Dsus",
        "C6/9",
        "Em7",
        "D/F#",
        "Cadd9",
        "A7sus",
        "Fsus2",
        "Gmaj7",
        "Bbsus2",
        "Csus2",
        "Dsus2",
        "Gm/C",
        "Dadd4",
    }

    def _beg(ch: str) -> str:
        if ch in _signature or "/" in ch or "sus" in ch or "6/9" in ch:
            return ch
        return ch.replace("maj7", "").replace("m7", "m")

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }
    advanced = {name: list(chords) for name, chords in intermediate.items()}

    section_order = list(intermediate.keys())
    scale_hints = {
        "G": ["G Major", "G Major Pentatonic"],
        "Gsus2": ["G Major", "G Major Pentatonic"],
        "Em7": ["E Dorian", "E Minor Pentatonic"],
        "A7sus": ["A Mixolydian"],
        "Cadd9": ["C Major"],
        "D/F#": ["D Major"],
        "Gm/C": ["C Mixolydian", "modal color"],
        "C6/9": ["C Major"],
        "Fsus2": ["F Major"],
    }

    return {
        "key": "G",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "John Mayer",
        "guitar_tabs": {
            "Gsus2": "300033",
            "D": "xx0232",
            "Dsus": "xx0230",
            "C6/9": "x32030",
            "Em7": "022030",
            "D/F#": "2x0232",
            "G": "320003",
            "Cadd9": "x32030",
            "A7sus": "x02030",
            "A": "x02220",
            "Fsus2": "133011",
            "Gmaj7": "3x443x",
            "Bbsus2": "x13311",
            "Csus2": "x35533",
            "Dadd4": "xx0233",
            "Dsus2": "xx0230",
            "Gm/C": "x30333",
        },
        "lyric_cues": {
            "Intro": [
                "Fingerpicked Gsus2 · D · Dsus · D — (breath) before vocal",
                "Let each sus chord ring; thumb on bass notes",
            ],
            "Verse 1": [
                "'I am driving up 85…' — intimate, conversational",
                "Hold C6/9 for two bars; don't rush the return riff",
            ],
            "Verse Build": [
                "Gradual lift — Em7 · D/F# bass walk",
                "Land A7sus cleanly before chorus",
            ],
            "Chorus": [
                "'I am living in the eye of the hurricane…' — open vowels",
                "Fuller band enters; Fsus2 · Cadd9 tags each chorus",
            ],
            "Intro Riff Return": ["Instrumental riff — reset before Verse 2"],
            "Verse 2": ["Second verse — same fingerstyle feel as Verse 1"],
            "Pre-Chorus": ["Build again — save peak for Chorus 2 tag"],
            "Chorus 2": [
                "Chorus + G · Gmaj7 lift — widest verse-chorus energy so far",
            ],
            "Bridge": [
                "Atmospheric Bbsus2 · Csus2 tension",
                "Gm/C modal color — emotional bridge peak",
            ],
            "Verse 3": ["Third verse — pull back to intimate riff"],
            "Final Build": [
                "Single-bar build Em7 → D/F# → G → A7sus — (breath) before final chorus",
            ],
            "Final Chorus": [
                "Biggest dynamic peak — fullest drums and guitars",
                "Land on ringing G",
            ],
            "Outro": [
                "Return to Gsus2 · D · Dsus · D — fade out reflectively",
            ],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**G major** acoustic rock / singer-songwriter (**4/4**, ~84 BPM). "
                "Signature Mayer fingerstyle riff **Gsus2 · D · Dsus · D**; preserve "
                "all sus/add9/slash colors exactly (**C6/9**, **A7sus**, **Fsus2**, "
                "**Bbsus2**, **Csus2**, **Dsus2**, **Gm/C**, **Gmaj7**). Verse: "
                "intimate fingerpick; pre-chorus builds; chorus fuller band; bridge "
                "atmospheric; final chorus = peak; outro fades on intro riff. "
                "**Not** heavy distortion, EDM, or piano ballad. Advanced acoustic "
                "guitar showcase — character comes from voicings and rhythm."
            ),
            default_bpm=84,
            default_groove="Ballad",
            time_signature="4/4",
            fingerstyle_notes=(
                "Thumb–finger pattern on Gsus2–D–Dsus–D: bass note on beat 1, "
                "syncopated pluck on 2 and 4; let sus chords ring. Pre-chorus "
                "Em7–D/F#: walk bass under arpeggios."
            ),
            rhythm_guitar_notes=(
                "Chorus: light strum or arpeggiated A and D triads; keep Fsus2 "
                "and Cadd9 as open ringing voicings, not power chords."
            ),
            repertoire_tags=[
                "John Mayer",
                "Acoustic Rock",
                "Singer-Songwriter",
                "Reflective",
                "Guitar Showcase",
                "Karaoke Friendly",
            ],
            vocal_showcase=True,
            guitar_showcase=True,
            vocal_range_notes=(
                "Verse in comfortable chest; chorus opens into mix without forcing. "
                "Plan breaths before each chorus and the final build; bridge is "
                "the most atmospheric vocal moment."
            ),
            vocal_harmony_hints=(
                "Reflective Mayer delivery: conversational verses, slightly brighter "
                "tone on chorus hooks, and let the guitar voicings breathe between "
                "lines — don't compete with the sus chord ringing."
            ),
            harmonic_analysis={
                "progression_summary": (
                    "G major riff-based song; pre-chorus Em7–D/F#–Cadd9; "
                    "chorus D–A–G with Fsus2 color; modal bridge"
                ),
                "improvisation_notes": (
                    "G major pentatonic over riff; E Dorian on Em7; sparse "
                    "fills in gaps — the voicings carry the song."
                ),
                "scale_suggestions": scale_hints,
            },
            acoustic_unplugged=True,
            backing_character="mayer_acoustic_guitar_showcase",
        ),
    }


def _daughters_chart_pack() -> dict[str, Any]:
    """Daughters — John Mayer (D major, acoustic ballad, 4/4).

    Fingerpicked Mayer ballad: preserve **Bm7 · Em7 · A7sus4 · D** cycle,
    chorus **E7** lift, and bridge colors (**D9 · Gm/D · Dmaj7 · Dsus2 ·
    Gm11 · D/F#**) exactly — no simplification of sus/add9/slash voicings.
    """
    intro_cell = ["Bm7", "Em7", "A7sus4", "D"]

    def _verse() -> list[str]:
        stanza = ["Bm7", "Em7", "A7sus4", "D"]
        return stanza * 4

    def _chorus() -> list[str]:
        stanza = ["Bm7", "E7", "A7sus4", "D"]
        return stanza * 4

    def _bridge() -> list[str]:
        return [
            "D9",
            "Gm/D",
            "D",
            "Dmaj7",
            "Dsus2",
            "Bm7",
            "Em7",
            "D/F#",
            "Gm11",
            "A7sus4",
            "Bm7",
        ]

    def _instrumental_tag() -> list[str]:
        return ["Bm7", "E7", "A7sus4", "D", "Bm7", "E7", "A7sus4"]

    def _interlude() -> list[str]:
        return [
            "D",
            "Bm7",
            "E7",
            "A7sus4",
            "D",
            "Bm7",
            "E7",
            "A7sus4",
            "D",
        ]

    intermediate = {
        "Intro": intro_cell * 2,
        "Verse 1": _verse(),
        "Chorus": _chorus(),
        "Instrumental": intro_cell * 2,
        "Verse 2": _verse(),
        "Chorus 2": _chorus(),
        "Bridge": _bridge(),
        "Instrumental Tag": _instrumental_tag(),
        "Interlude": _interlude(),
        "Final Chorus": _chorus(),
        "Outro": _chorus()[:4],
    }

    _signature = {
        "Bm7",
        "Em7",
        "A7sus4",
        "D9",
        "Gm/D",
        "Dmaj7",
        "Dsus2",
        "D/F#",
        "Gm11",
        "E7",
    }

    def _beg(ch: str) -> str:
        if ch in _signature or "/" in ch or "sus" in ch or "11" in ch:
            return ch
        return ch.replace("maj7", "").replace("m7", "m")

    beginner = {
        name: [_beg(c) for c in chords]
        for name, chords in intermediate.items()
    }
    advanced = {name: list(chords) for name, chords in intermediate.items()}

    section_order = list(intermediate.keys())
    scale_hints = {
        "Bm7": ["B Dorian", "B Minor Pentatonic"],
        "Em7": ["E Dorian"],
        "A7sus4": ["A Mixolydian"],
        "D": ["D Major"],
        "E7": ["E Mixolydian", "E Altered (advanced)"],
        "Dmaj7": ["D Ionian", "D Lydian"],
        "Gm11": ["G Dorian"],
        "D9": ["D Major"],
        "Gm/D": ["D Major", "modal color"],
        "Dsus2": ["D Major"],
        "D/F#": ["D Major"],
    }

    return {
        "key": "D",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "John Mayer",
        "guitar_tabs": {
            "Bm7": "x24232",
            "Em7": "022030",
            "A7sus4": "x02030",
            "D": "xx0232",
            "E7": "020100",
            "D9": "x54530",
            "Gm/D": "xx0331",
            "Dmaj7": "xx0222",
            "Dsus2": "xx0230",
            "D/F#": "2x0232",
            "Gm11": "353533",
        },
        "lyric_cues": {
            "Intro": [
                "Bm7 · Em7 · A7sus4 · D — fingerpicked intro, (breath) before vocal",
                "Intimate acoustic; let each sus voicing ring",
            ],
            "Verse 1": [
                "'Fathers be good to your daughters…' — conversational, reflective",
                "Hold the A7sus4 → D resolution; don't rush the cycle",
            ],
            "Chorus": [
                "Slightly fuller — E7 lift before A7sus4 · D",
                "Open vowels; stronger bass under the chorus",
            ],
            "Instrumental": [
                "Same intro cycle — reset energy before Verse 2",
            ],
            "Verse 2": [
                "Second verse — same intimate fingerstyle as Verse 1",
            ],
            "Chorus 2": [
                "Chorus again — maintain Mayer phrasing, not pushed",
            ],
            "Bridge": [
                "Emotional peak — D9 · Gm/D · Dmaj7 colors",
                "Gm11 · A7sus4 · Bm7 — richest harmony in the song",
            ],
            "Instrumental Tag": [
                "Short tag — hang on final A7sus4",
            ],
            "Interlude": [
                "D · Bm7 · E7 · A7sus4 turnaround — (breath) before final chorus",
            ],
            "Final Chorus": [
                "Widest dynamic — fullest arrangement, still acoustic",
            ],
            "Outro": [
                "Pull instrumentation back — let chords breathe and fade",
            ],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**D major** singer-songwriter acoustic ballad (**4/4**, ~125 BPM). "
                "Preserve Mayer color voicings exactly: **Bm7 · Em7 · A7sus4 · D** "
                "verse cycle; chorus **E7** lift; bridge **D9 · Gm/D · Dmaj7 · "
                "**Dsus2 · Gm11 · D/F#**. Verse: intimate fingerpick; chorus slightly "
                "fuller with stronger bass; bridge = emotional peak; outro pulls back. "
                "Backing: acoustic fingerpicked guitar, light percussion, bass, subtle "
                "electric texture — **not** heavy drums or rock distortion. Group with "
                "core Mayer repertoire (Why Georgia, Gravity, Slow Dancing, Stop This "
                "Train)."
            ),
            default_bpm=125,
            default_groove="Ballad",
            time_signature="4/4",
            fingerstyle_notes=(
                "Thumb–finger arpeggio on Bm7–Em7–A7sus4–D: bass on 1, syncopated "
                "pluck on 2 and 4; let sus chords ring through the bar."
            ),
            rhythm_guitar_notes=(
                "Chorus: light strum or arpeggiated D and A triads; keep A7sus4 and "
                "E7 as open ringing voicings. Bridge: richer voicings — no power chords."
            ),
            repertoire_tags=[
                "John Mayer",
                "Acoustic Ballad",
                "Singer-Songwriter",
                "Reflective",
                "Guitar Showcase",
                "Karaoke Friendly",
            ],
            vocal_showcase=True,
            guitar_showcase=True,
            vocal_range_notes=(
                "Comfortable chest voice in verses; chorus opens slightly without "
                "forcing. Plan breaths before each chorus and the bridge peak."
            ),
            vocal_harmony_hints=(
                "Reflective Mayer delivery: intimate verses, warm tone on chorus hooks, "
                "and let fingerpicked voicings breathe between lines."
            ),
            harmonic_analysis={
                "progression_summary": (
                    "D major ballad; Bm7–Em7–A7sus4–D verse; chorus E7 color; "
                    "bridge with D9, Gm/D, Dmaj7, Gm11 peak"
                ),
                "improvisation_notes": (
                    "B Dorian / B minor pentatonic over Bm7; E Dorian on Em7; "
                    "A Mixolydian on A7sus4; sparse fills — voicings carry the song."
                ),
                "scale_suggestions": scale_hints,
            },
            acoustic_unplugged=True,
            backing_character="mayer_acoustic_guitar_showcase",
        ),
    }


def _breakaway_chart_pack() -> dict[str, Any]:
    """Breakaway — Kelly Clarkson (C major, inspirational pop ballad, 4/4).

    Uplifting **Am · G · C · F** loop with **D** in build sections. One list
    item = one bar. Preserve **Am**, **G**, **C**, **F**, and **D** exactly.
    """
    loop = ["Am", "G", "C", "F"]
    intro_cell = list(loop) + ["Am", "G", "F"]

    def _verse_stanza() -> list[str]:
        return ["Am", "G", "C", "F", "Am", "G", "F"]

    def _build_tail() -> list[str]:
        return ["Am", "G", "D", "F", "G"]

    def _chorus() -> list[str]:
        half = ["C", "G", "Am", "F", "C", "G", "Am", "G", "F"]
        return half * 2

    def _bridge() -> list[str]:
        return ["G", "C", "F", "G", "C", "F", "G", "C", "F", "D", "F", "G"]

    intermediate = {
        "Intro": intro_cell * 2,
        "Verse 1": _verse_stanza() * 3 + _build_tail(),
        "Chorus": _chorus(),
        "Instrumental": list(intro_cell),
        "Verse 2": _verse_stanza() * 2 + _build_tail(),
        "Chorus 2": _chorus(),
        "Bridge": _bridge(),
        "Final Chorus": _chorus(),
        "Ending": ["Am", "G", "F", "Am", "G", "F"],
        "Outro": ["C"],
    }

    beginner = {name: list(chords) for name, chords in intermediate.items()}

    def _adv(ch: str) -> str:
        if ch in {"Am", "G", "C", "F", "D"}:
            return ch
        return ch

    advanced = {
        name: [_adv(c) for c in chords]
        for name, chords in intermediate.items()
    }

    section_order = list(intermediate.keys())
    scale_hints = {
        "Am": ["A Natural Minor", "A Minor Pentatonic"],
        "G": ["G Major"],
        "C": ["C Major"],
        "F": ["F Major"],
        "D": ["D Major"],
    }

    return {
        "key": "C",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Avril Lavigne · Kara DioGuardi · Matthew Gerrard",
        "guitar_tabs": {
            "Am": "x02210",
            "G": "320003",
            "C": "x32010",
            "F": "133211",
            "D": "xx0232",
        },
        "lyric_cues": {
            "Intro": [
                "Am · G · C · F pickup — (breath) before 'Grew up in a small town…'",
                "Lighter instrumentation; set the inspirational story",
            ],
            "Verse 1": [
                "Intimate storytelling — conversational delivery",
                "(breath) between phrases; land **D** on the fourth stanza build",
            ],
            "Chorus": [
                "'Breakaway' title hook — open vowels, fuller drums and piano",
                "(breath) before 'I'll spread my wings and I'll learn how to fly'",
                "Uplifting anthem energy",
            ],
            "Instrumental": ["Short instrumental — same Am · G · C · F feel"],
            "Verse 2": [
                "Second verse — deepen the journey narrative",
                "D major lift on final stanza before Chorus 2",
            ],
            "Chorus 2": ["Repeat chorus lift — stronger band support"],
            "Bridge": [
                "Strongest build — (breath) 'Out of the darkness and into the sun'",
                "Three G · C · F climbs then **D** · F · G peak",
            ],
            "Final Chorus": [
                "Biggest emotional peak — graduation-anthem delivery",
                "Fullest strings and drums; sustain through both halves",
            ],
            "Ending": [
                "Wind down on Am · G · F — release intensity gradually",
            ],
            "Outro": [
                "Single **C** — warm landing; let the chord ring",
            ],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**C major** inspirational pop ballad (**4/4**, ~160 BPM). "
                "Core loop **Am · G · C · F** drives verses; preserve **D** in "
                "build/transition stanzas (Verse 1 tail, Verse 2 tail, Bridge). "
                "Chorus: **C · G · Am · F** with extended **G · Am · G · F** tags. "
                "Verse intimate; chorus bigger drums and piano; bridge strongest "
                "build; final chorus = emotional peak; outro thins to **C**. "
                "**Not** rock distortion, jazz reharm, or EDM. Graduation / "
                "empowerment karaoke repertoire."
            ),
            default_bpm=160,
            default_groove="Ballad",
            time_signature="4/4",
            repertoire_tags=[
                "Kelly Clarkson",
                "Inspirational Pop",
                "Pop Ballad",
                "Female Vocal Showcase",
                "Karaoke Friendly",
                "Graduation Song",
                "Inspirational",
                "Empowerment",
                "Life Journey",
                "Vocal Showcase",
            ],
            vocal_showcase=True,
            inspirational_ballad=True,
            vocal_range_notes=(
                "Verse in comfortable chest; chorus opens into mix on the title "
                "hook and high notes on 'fly'. Plan breaths before each chorus "
                "and the bridge; final chorus is the sustained peak."
            ),
            vocal_harmony_hints=(
                "Inspirational delivery: tell the story in verses, then open up "
                "on 'Breakaway' — don't rush the **D** build bars; let the "
                "emotion climb through the bridge into the final chorus."
            ),
            harmonic_analysis={
                "progression_summary": (
                    "Am–G–C–F verse loop (vi–V–I–IV in C); D major in builds; "
                    "chorus I–V–vi–IV anthem"
                ),
                "improvisation_notes": (
                    "A minor pentatonic over verse loop; C major over chorus; "
                    "keep fills sparse and uplifting."
                ),
                "scale_suggestions": scale_hints,
            },
            backing_character="inspirational_pop_anthem",
        ),
    }


def _complicated_chart_pack() -> dict[str, Any]:
    """Complicated — Avril Lavigne (D minor, pop-rock, 4/4).

    Early-2000s hook **Dm · Bb · F · C** with **Gm** color in the chorus tail.
    One list item = one bar. Preserve **Gm** — do not substitute G major.
    """
    hook = ["Dm", "Bb", "F", "C"]

    def _verse() -> list[str]:
        return ["F", "Dm", "Bb", "C"] * 2

    def _pre_chorus() -> list[str]:
        return ["Bb", "Dm", "Bb", "C"]

    def _chorus() -> list[str]:
        return (
            list(hook) * 2
            + ["Dm", "Bb", "F", "C", "Gm", "Bb", "F"]
        )

    intermediate = {
        "Intro": list(hook) * 4,
        "Verse 1": _verse(),
        "Pre-Chorus": _pre_chorus(),
        "Chorus": _chorus(),
        "Verse 2": _verse(),
        "Pre-Chorus 2": _pre_chorus(),
        "Chorus 2": _chorus(),
        "Interlude": ["F", "Dm", "Bb", "C"],
        "Verse 3": _verse()[:4],
        "Pre-Chorus 3": _pre_chorus(),
        "Final Chorus": _chorus(),
        "Repeat Final Chorus": _chorus(),
        "Outro": list(hook) * 2,
    }

    beginner = {name: list(chords) for name, chords in intermediate.items()}

    def _adv(ch: str) -> str:
        if ch in {"Dm", "Bb", "F", "C", "Gm"}:
            return ch
        return ch

    advanced = {
        name: [_adv(c) for c in chords]
        for name, chords in intermediate.items()
    }

    section_order = list(intermediate.keys())
    scale_hints = {
        "Dm": ["D Natural Minor", "D Minor Pentatonic"],
        "Bb": ["Bb Major"],
        "F": ["F Major"],
        "C": ["C Major"],
        "Gm": ["G Dorian", "G Natural Minor"],
    }

    return {
        "key": "Dm",
        "sections": intermediate,
        "chart_versions": _levels(
            beginner=beginner,
            intermediate=intermediate,
            advanced=advanced,
        ),
        "chart_status": "practice_level_verified",
        "section_order": section_order,
        "composer": "Avril Lavigne · The Matrix (Lauren Christy · Scott Spock · Graham Edwards)",
        "guitar_tabs": {
            "Dm": "xx0231",
            "Bb": "x13331",
            "F": "133211",
            "C": "x32010",
            "Gm": "355333",
        },
        "lyric_cues": {
            "Intro": [
                "Dm · Bb · F · C hook — (breath) before 'Uh huh, life's like this…'",
                "Acoustic strum driving the early-2000s feel",
            ],
            "Verse 1": [
                "Verse: F · Dm · Bb · C — conversational, vocal-focused",
                "(breath) between lines; lighter drums",
            ],
            "Pre-Chorus": [
                "Build energy — Bb · Dm · Bb · C lift into chorus",
            ],
            "Chorus": [
                "'Why'd you have to go and make things complicated?' — title hook",
                "Full pop-rock band; land **Gm** color — not G major",
                "Open vowels on the chorus peak",
            ],
            "Verse 2": ["Second verse — same F · Dm · Bb · C pattern"],
            "Pre-Chorus 2": ["Second build — push into Chorus 2"],
            "Chorus 2": ["Repeat chorus energy — wider guitars"],
            "Interlude": ["Instrumental F · Dm · Bb · C breather"],
            "Verse 3": ["Third verse — one pass before final lifts"],
            "Pre-Chorus 3": ["Last pre-chorus — save peak for final choruses"],
            "Final Chorus": [
                "Biggest energy — fullest drums and backing vocals",
            ],
            "Repeat Final Chorus": [
                "Second final pass — anthem singalong; repeat hook",
            ],
            "Outro": [
                "Dm · Bb · F · C fade — natural hook outro",
            ],
        },
        "extensions": _ext(
            arrangement_notes=(
                "**D minor** early-2000s pop-rock (**4/4**, ~78 BPM). Primary hook "
                "**Dm · Bb · F · C** (vi–IV–I–V in F major / D minor feel). "
                "Preserve **Gm** in chorus tail — **not** G major. Verse lighter "
                "and vocal-focused; pre-chorus builds; chorus full band; final "
                "chorus ×2 = peak. **Acoustic** default: guitar-driven strum; "
                "switch groove to **Rock groove** in picker for full-band feel. "
                "**Not** jazz reharm, piano ballad, or metal. Beginner-friendly "
                "open-chord strumming alongside Sk8er Boi / I'm With You category."
            ),
            default_bpm=78,
            default_groove="Pop groove",
            time_signature="4/4",
            strumming_pattern=(
                "Verse: down-strum on beats 1 and 3, light ups on 2 and 4. "
                "Chorus: fuller eighth-note strum on Dm · Bb · F · C."
            ),
            repertoire_tags=[
                "Avril Lavigne",
                "Pop Rock",
                "Pop Punk",
                "2000s Pop",
                "Female Vocal Showcase",
                "Karaoke Friendly",
                "Acoustic Pop Rock",
            ],
            vocal_showcase=True,
            acoustic_unplugged=True,
            vocal_range_notes=(
                "Verse in mid chest; chorus opens with attitude on the title "
                "line. Plan breaths before each chorus; final chorus passes "
                "are the loudest sustained belts."
            ),
            vocal_harmony_hints=(
                "Pop-punk attitude: bite the consonants lightly in verses, "
                "then lean into the 'complicated' hook. The **Gm** bar is the "
                "emotional color — don't flatten it to G major."
            ),
            harmonic_analysis={
                "progression_summary": (
                    "Dm–Bb–F–C main hook; verse F–Dm–Bb–C; chorus Gm color tag"
                ),
                "improvisation_notes": (
                    "D minor pentatonic over hook; sparse fills in verse gaps."
                ),
                "scale_suggestions": scale_hints,
            },
            backing_character="pop_punk_acoustic_2000s",
        ),
    }


def _say_waiting_lyric_pack(title: str) -> dict[str, Any]:
    """UG-style lyric charts for John Mayer Say / Waiting (main catalog versions)."""
    from song_catalog.lyric_chord_charts import LYRIC_CHORD_CHARTS

    row = LYRIC_CHORD_CHARTS.get((title, "John Mayer"))
    if not row:
        raise ValueError(f"Missing lyric chord chart: {title}")
    inter = dict(row["sections"])
    beg = {k: [c.replace("Em7", "Em").replace("Dm7", "Dm") for c in v] for k, v in inter.items()}
    return {
        "key": row["key"],
        "sections": inter,
        "chart_versions": _levels(beginner=beg, intermediate=inter, advanced=inter),
        "chart_status": "practice_level_verified",
        "guitar_tabs": row.get("guitar_tabs"),
        "extensions": _ext(
            arrangement_notes=row.get("arrangement_notes"),
            default_bpm=row.get("default_bpm"),
            default_groove=row.get("default_groove"),
            lyric_chord_chart=row["chart"],
        ),
    }


def _hey_jude_pack(pack):
    """Hey Jude, full one-pass form at 74 BPM (~7:11 recording).

    Form (Alan W. Pollack, "Notes on Hey Jude"; Wikipedia agrees: four verses,
    two bridges, then a ~4 minute coda of nineteen rounds): Verse 1 (8 bars),
    Verse 2 (9), Bridge (11.5), Verse 3 (9), Bridge (11.5), Verse 4 (8), Coda
    (19 x 4 bars F | Eb | Bb | F).  Round count and cycle length come from
    the analyses, not from the recording length: Pollack's form line "19X",
    "no less than nineteen repetitions" of "a four measure phrase" (his
    walkthrough also says "eighteen and a half"), and Everett via Wikipedia
    "nineteen rounds of the double plagal cadence".  Pollack: the fade starts
    as early as the 10th repetition.  The song has NO intro (the
    old "Intro" bars were the first half of the verse).  Verses that lead into
    a bridge carry one extra bar of F7 (V of IV).  The bridge is Bb Gm C F F7
    (5 bars) + Bb Gm C F (4) + a half bar of F7 + a 2-bar C7 "na-na" tag; the
    half bar cannot be a bar in this grid, so it is the split bar
    ``F7:2|C7:2`` followed by two C7 bars (12 bars, 0.5 bar over).
    """
    f_verse_b = ["F", "C", "C", "F", "Bb", "F", "C", "F"]
    f_verse_i = ["F", "C/E", "C7", "F", "Bb", "F/A", "C7", "F"]
    bridge_b = ["Bb", "Gm", "C", "F", "F", "Bb", "Gm", "C", "F", "F:2|C:2", "C", "C"]
    bridge_i = ["Bb", "Gm", "C", "F", "F7", "Bb", "Gm", "C", "F", "F7:2|C7:2", "C7", "C7"]
    coda_cell = ["F", "Eb", "Bb", "F"]

    def levels(verse, bridge, extra):
        sec = {
            "Verse 1": list(verse),
            "Verse 2": list(verse) + [extra],
            "Bridge 1": list(bridge),
            "Verse 3": list(verse) + [extra],
            "Bridge 2": list(bridge),
            "Verse 4": list(verse),
        }
        for n, reps in (("Coda 1", 5), ("Coda 2", 5), ("Coda 3", 5), ("Coda 4", 4)):
            sec[n] = coda_cell * reps
        return sec

    order = ["Verse 1", "Verse 2", "Bridge 1", "Verse 3", "Bridge 2", "Verse 4",
             "Coda 1", "Coda 2", "Coda 3", "Coda 4"]
    return pack(
        "F",
        levels(f_verse_b, bridge_b, "F"),
        levels(f_verse_i, bridge_i, "F7"),
        levels(f_verse_i, bridge_i, "F7"),
        lyric_cues={
            "Verse 1": ["Hey Jude, don't make it bad - no intro, the voice and piano start the song"],
            "Verse 2": ["Hey Jude, don't be afraid - 9 bars, the extra F7 bar leads into the bridge"],
            "Bridge 1": ["And anytime you feel the pain - Bb Gm C F, 12 bars with the na-na tag"],
            "Verse 3": ["Hey Jude, don't let me down - 9 bars again"],
            "Bridge 2": ["So let it out and let it in - same bridge, drums and bass in"],
            "Verse 4": ["Hey Jude, you'll do - 8 bars, closes on F"],
            "Coda 1": ["Na na na na-na-na-na - F Eb Bb F, 5 rounds, then keep looping"],
            "Coda 2": ["Hey Jude ad-libs over the loop - 5 rounds"],
            "Coda 3": ["Keep the F-Eb-Bb-F cycle steady - 5 rounds"],
            "Coda 4": ["Final 4 rounds: the recording fades out from about the 10th round"],
        },
        extensions=_ext(
            default_bpm=74,
            default_groove="Ballad",
            time_signature="4/4",
            full_form_levels=["Beginner", "Intermediate"],
            arrangement_notes=(
                "Hey Jude at 74 BPM (Hooktheory 74/75, Love-version listings 74; "
                "2009/2015 remaster analyzers report ~147 = double time). Full form: "
                "Verse 1 (8) - Verse 2 (9) - Bridge 1 (12) - Verse 3 (9) - Bridge 2 (12) - "
                "Verse 4 (8) - Coda (19 rounds x 4 bars of F | Eb | Bb | F = 76 bars): "
                "134 bars = 434 s at 74 BPM against the 7:11 (431 s) recording. "
                "No intro. The bridge is 11.5 bars in the recording (Pollack); here it "
                "is 12 bars with F7:2|C7:2 for the shortened F7 bar. Coda: the "
                "recording fades from about the 10th round (Pollack), so the last rounds are "
                "barely audible; 19 rounds x 4 bars are the documented count "
                "(Pollack '19X', Everett), 18.5 in Pollack's walkthrough. Stop earlier if you prefer."
            ),
        ),
        section_order=order,
    )


def _yesterday_pack(pack):
    """Yesterday, full one-pass form at 97 BPM (~2:05 recording).

    Alan W. Pollack, "Notes on Yesterday": Intro (2 bars guitar open-fifth F
    drone), Verse (7 bars: F | Em7b5 A7 | Dm | Bb C7 | F | Dm G | Bb F) x2,
    Bridge (8 bars = |Em7b5 A7|Dm Bb|Gm C|F| played twice), Verse, Bridge,
    Verse, Outro (a single reprise of the last phrase, 2 bars).
    """
    verse_b = ["F", "Em|A", "Dm", "Bb|C", "F", "Dm|G", "Bb|F"]
    verse_i = ["F", "Em7b5|A7", "Dm", "Bb|C7", "F", "Dm|G7", "Bb|F"]
    verse_a = ["Fmaj7", "Em7b5|A7b9", "Dm9", "Bbmaj7|C7", "Fmaj7", "Dm9|G7", "Bbmaj7|F6"]
    bridge_b = ["Em|A", "Dm|Bb", "Gm|C", "F"]
    bridge_i = ["Em7b5|A7", "Dm|Bb", "Gm|C7", "F"]
    bridge_a = ["Em7b5|A7b9", "Dm9|Bbmaj7", "Gm7|C7", "Fmaj7"]
    outro_b = ["Dm|G", "Bb|F"]
    outro_i = ["Dm|G7", "Bb|F"]
    outro_a = ["Dm9|G7", "Bbmaj7|F6"]

    def levels(intro, verse, bridge, outro):
        return {
            "Intro": list(intro),
            "Verse 1": list(verse),
            "Verse 2": list(verse),
            "Bridge 1": list(bridge) * 2,
            "Verse 3": list(verse),
            "Bridge 2": list(bridge) * 2,
            "Verse 4": list(verse),
            "Outro": list(outro),
        }

    return pack(
        "F",
        levels(["F", "F"], verse_b, bridge_b, outro_b),
        levels(["F", "F"], verse_i, bridge_i, outro_i),
        levels(["F", "F"], verse_a, bridge_a, outro_a),
        lyric_cues={
            "Intro": ["two bars of guitar on an open F - no third yet"],
            "Verse 1": ["Yesterday, all my troubles seemed so far away - 7 bars (3+2+2)"],
            "Verse 2": ["Suddenly, I'm not half the man I used to be - 7 bars"],
            "Bridge 1": ["Why she had to go - 8 bars, each phrase starts on bar 2"],
            "Verse 3": ["Yesterday, love was such an easy game to play - 7 bars"],
            "Bridge 2": ["Why she had to go - same 8 bars, melody varied at the end"],
            "Verse 4": ["Yesterday, love was such an easy game - 7 bars"],
            "Outro": ["hummed last phrase, 2 bars (Dm G | Bb F)"],
        },
        extensions=_ext(
            default_bpm=97,
            default_groove="Ballad",
            time_signature="4/4",
            full_form_levels=["Beginner", "Intermediate"],
            arrangement_notes=(
                "Yesterday at 97 BPM (Hooktheory 97/98, Tunebat 97, SongBPM 97). "
                "Form: Intro 2 - Verse 7 - Verse 7 - Bridge 8 - Verse 7 - Bridge 8 - "
                "Verse 7 - Outro 2 = 48 bars = 119 s vs the 2:03-2:06 recording. "
                "The verse is a 7-bar form (3+2+2) in Pollack's notes, not 8 bars. "
                "Beat placement of the two-chord bars is an even 2+2 split "
                "(UNVERIFIED against a score)."
            ),
        ),
        section_order=["Intro", "Verse 1", "Verse 2", "Bridge 1", "Verse 3", "Bridge 2", "Verse 4", "Outro"],
    )


def _core_chart_overrides() -> dict[tuple[str, str], dict[str, Any]]:
    """Explicit musician-practice charts for the trusted core library.

    One list item equals one bar. Repeated chords intentionally represent
    repeated measures so the chart renderer and backing track share the same
    harmonic rhythm.
    """

    def pack(
        key,
        beginner,
        intermediate,
        advanced=None,
        status="practice_simplified",
        *,
        lyric_cues: dict[str, list[str]] | None = None,
        extensions: dict[str, Any] | None = None,
        section_order: list[str] | None = None,
    ):
        row = {
            "key": key,
            "sections": intermediate,
            "chart_versions": _levels(
                beginner=beginner,
                intermediate=intermediate,
                advanced=advanced or intermediate,
            ),
            "chart_status": status,
        }
        if lyric_cues:
            row["lyric_cues"] = lyric_cues
        if extensions:
            row["extensions"] = extensions
        if section_order:
            row["section_order"] = list(section_order)
        return row

    return {
        ("Say", "John Mayer"): _say_chart_pack(),
        ("Why Georgia", "John Mayer"): _why_georgia_chart_pack(),
        ("Daughters", "John Mayer"): _daughters_chart_pack(),
        ("The Scientist", "Coldplay"): _scientist_chart_pack(),
        ("New York State of Mind", "Billy Joel"): _nysom_chart_pack(),
        ("Just the Way You Are", "Billy Joel"): _jtway_chart_pack(),
        ("Come Together", "The Beatles"): _come_together_chart_pack(),
        ("Day Tripper", "The Beatles"): _day_tripper_chart_pack(),
        ("Autumn Leaves", "Jazz Standard"): _autumn_leaves_chart_pack(),
        ("Autumn Leaves", "Eric Clapton"): _autumn_leaves_chart_pack(),
        ("Attention", "Charlie Puth"): _attention_chart_pack(),
        ("Dance Monkey", "Tones and I"): _dance_monkey_chart_pack(),
        ("I'm Yours", "Jason Mraz"): _im_yours_chart_pack(),
        ("Take On Me (MTV Unplugged Version)", "a-ha"): _take_on_me_unplugged_chart_pack(),
        ("I Want It That Way", "Backstreet Boys"): _iwantit_chart_pack(),
        ("Baby One More Time", "Britney Spears"): _baby_one_more_time_chart_pack(),
        (
            "I Won't Say (I'm in Love)",
            "Disney · Hercules",
        ): _iwont_say_in_love_chart_pack(),
        ("How Far I'll Go", "Disney · Moana"): _how_far_ill_go_chart_pack(),
        ("Vienna", "Billy Joel"): _vienna_chart_pack(),
        ("All the Things You Are", "Jazz Standard"): _attya_chart_pack(),
        ("All the Things You Are", "Jerome Kern"): _attya_chart_pack(),
        ("Satin Doll", "Duke Ellington"): _satin_doll_chart_pack(),
        ("Iris", "Goo Goo Dolls"): _iris_chart_pack(),
        ("All of Me", "John Legend"): _all_of_me_chart_pack(),
        ("Heal The World", "Michael Jackson"): _heal_the_world_chart_pack(),
        ("Beat It", "Michael Jackson"): _beat_it_chart_pack(),
        ("Love Story", "Taylor Swift"): _love_story_chart_pack(),
        ("Imagine", "John Lennon"): _imagine_chart_pack(),
        ("Wonderwall", "Oasis"): _wonderwall_chart_pack(),
        ("Breakaway", "Kelly Clarkson"): _breakaway_chart_pack(),
        ("Complicated", "Avril Lavigne"): _complicated_chart_pack(),
        (
            "Shalom Aleichem",
            "Traditional Jewish Sabbath Song",
        ): _shalom_aleichem_chart_pack(),
        ("Waiting on the World to Change", "John Mayer"): _say_waiting_lyric_pack(
            "Waiting on the World to Change"
        ),
        ("We Are the Champions", "Queen"): _champions_chart_pack(),
        ("Gravity", "John Mayer"): pack("G",
            {
                "Intro / Verse Groove": ["G", "C", "G", "C"],
                "Verse": ["G", "C", "G", "C", "G", "C", "G", "C"],
                "Lift / Turnaround": ["Am", "D7", "Gm/Bb", "Eb", "Am", "D7", "G", "C"],
                "Solo": ["G", "C", "G", "C", "G", "C", "G", "C"],
                "Outro": ["G", "C", "G", "C"],
            },
            {
                "Intro / Verse Groove": ["G", "C/G", "G", "C/G"],
                "Verse": ["G", "C/G", "G", "C/G", "G", "C/G", "G", "C/G"],
                "Lift / Turnaround": ["Am7", "D7", "Gm/Bb", "Ebmaj7", "Am7", "D7", "G", "C/G"],
                "Solo": ["G", "C/G", "G", "C/G", "G", "C/G", "G", "C/G"],
                "Outro": ["G", "C/G", "G", "C/G"],
            },
            {
                "Intro / Verse Groove": ["G6", "Cmaj9/G", "G6", "Cmaj9/G"],
                "Verse": ["G6", "Cmaj9/G", "G6", "Cmaj9/G", "G6", "Cmaj9/G", "G6", "Cmaj9/G"],
                "Chorus": ["Em9", "Cmaj9", "G/D", "D13sus", "Em9", "Cmaj9", "G6", "D13"],
                "Solo": ["G13", "C13", "G13", "G13", "C13", "C13", "G13", "D13"],
                "Outro": ["G6", "Cmaj9/G", "G6", "Cmaj9/G"],
            },
            extensions=_ext(
                default_bpm=42,
                default_groove="Ballad",
                time_signature="6/8",
                arrangement_notes=(
                    "Gravity: written in 6/8, slowly 'in 2' (two dotted-quarter beats per bar), "
                    "dotted-quarter = ~42 BPM (Musicnotes Piano/Vocal/Chords MN0109828 marks 6/8 "
                    "dotted-quarter = 40, Musicnotes Easy Guitar TAB MN0100066 marks 6/8 = 42, "
                    "Hooktheory 6/8 at 125 eighth-note pulses = 41.7 dotted-quarters). "
                    "Chart is a rehearsal skeleton (16/16/32 bars, one chord per 6/8 bar); the 4:05 "
                    "album form is longer and its bar counts are not verified, so the form is unchanged. "
                    "**default_groove added 2026-12-17** (catalog audit found it missing, which was "
                    "silently falling back to Pop groove for this slow blues-rock soul ballad); Ballad fits."
                ),
            ),
        ),
        # ``Shape of You`` — Ed Sheeran. Form as written (one chord = one bar in 4/4;
        # ``_shape_of_you_timing`` halves every chord and pushes Em and A):
        #   Verse x4 -> Pre-Chorus x4 -> Chorus x8 -> Verse x4 ->
        #   Pre-Chorus x4 -> Chorus x8 -> Bridge (16 bars N.C. breakdown
        #   + 2 loops) -> Final Chorus x8.
        # Repeats are written out so the karaoke cue clock, backing
        # bar timeline, and section-focus practice loop all see the
        # exact bar count without inferring repeats. The 16-bar
        # ``N.C.`` block in the bridge tells the backing engine to
        # drop harmony instruments (bass + comp lay out) so only
        # drums/percussion carry the breakdown.
        ("Shape of You", "Ed Sheeran"): _shape_of_you_timing(pack(
            "Bm",
            # --- Beginner: one main-loop pass per section so newcomers
            # can lock the groove without losing their place in the
            # form. The bridge keeps the tacet bars so the breakdown
            # cue still surfaces in Karaoke/Practice. ---
            {
                "Verse 1": ["Bm", "Em", "G", "A"],
                "Pre-Chorus 1": ["Bm", "Em", "G", "A"],
                "Chorus 1": ["Bm", "Em", "G", "A"],
                "Verse 2": ["Bm", "Em", "G", "A"],
                "Pre-Chorus 2": ["Bm", "Em", "G", "A"],
                "Chorus 2": ["Bm", "Em", "G", "A"],
                "Bridge": ["N.C."] * 4 + ["Bm", "Em", "G", "A"],
                "Final Chorus": ["Bm", "Em", "G", "A"],
            },
            # --- Intermediate / Authoritative: full per-bar form. ---
            {
                "Verse 1": ["Bm", "Em", "G", "A"] * 4,
                "Pre-Chorus 1": ["Bm", "Em", "G", "A"] * 4,
                "Chorus 1": ["Bm", "Em", "G", "A"] * 8,
                "Verse 2": ["Bm", "Em", "G", "A"] * 4,
                "Pre-Chorus 2": ["Bm", "Em", "G", "A"] * 4,
                "Chorus 2": ["Bm", "Em", "G", "A"] * 8,
                "Bridge": ["N.C."] * 16 + ["Bm", "Em", "G", "A"] * 2,
                "Final Chorus": ["Bm", "Em", "G", "A"] * 8,
            },
            # --- Advanced: extension-rich voicings over the same form
            # (Bm7 / Em7 / Gmaj7 / Aadd9) so the per-bar timing is
            # identical to Intermediate but the comping is jazzier. ---
            {
                "Verse 1": ["Bm7", "Em7", "Gmaj7", "Asus2"] * 4,
                "Pre-Chorus 1": ["Bm7", "Em7", "Gmaj7", "Asus2"] * 4,
                "Chorus 1": ["Bm7", "Em7", "Gmaj7", "Aadd9"] * 8,
                "Verse 2": ["Bm7", "Em7", "Gmaj7", "Asus2"] * 4,
                "Pre-Chorus 2": ["Bm7", "Em7", "Gmaj7", "Asus2"] * 4,
                "Chorus 2": ["Bm7", "Em7", "Gmaj7", "Aadd9"] * 8,
                "Bridge": ["N.C."] * 16 + ["Bm7", "Em7", "Gmaj7", "Aadd9"] * 2,
                "Final Chorus": ["Bm7", "Em7", "Gmaj7", "Aadd9"] * 8,
            },
            status="practice_level_verified",
            lyric_cues={
                "Verse 1": [
                    "The club isn't the best place to find a lover…",
                    "syncopated pickup over the Bm–Em–G–A loop",
                ],
                "Pre-Chorus 1": [
                    "Girl, you know I want your love…",
                    "lift before the hook — hold the A into the chorus",
                ],
                "Chorus 1": [
                    "I'm in love with the shape of you…",
                    "title-hook rhythm — lock the loop for 8 cycles",
                ],
                "Verse 2": [
                    "One week in, we let the story begin…",
                    "same loop, fuller percussion underneath",
                ],
                "Pre-Chorus 2": [
                    "Come on, be my baby, come on…",
                    "second lift — match Pre-Chorus 1 exactly",
                ],
                "Chorus 2": [
                    "I'm in love with the shape of you…",
                    "second chorus — same 8-cycle loop",
                ],
                "Bridge": [
                    "Come on, be my baby, come on… (vocal over N.C.)",
                    "16 bars tacet — drums/percussion only, no chords",
                    "loop returns: Bm–Em–G–A x2 lifts back into the final chorus",
                ],
                "Final Chorus": [
                    "I'm in love with the shape of you…",
                    "final 8-cycle hook — fade on the loop",
                ],
            },
            extensions=_ext(
                arrangement_notes=(
                    "Radio-accurate **Bm–Em–G–A** loop (one chord per bar, 4/4). "
                    "Form: Verse x4 -> Pre-Chorus x4 -> Chorus x8, twice, then a "
                    "bridge that opens with **16 bars of N.C.** (drums/percussion "
                    "only — harmony lays out) before the loop returns x2 and the "
                    "Final Chorus rides x8. Recording key is C#m; transpose with "
                    "Display Key as needed. Default groove: pop syncopation ~96 BPM."
                ),
                default_bpm=96,
                default_groove="Pop groove",
            ),
            section_order=[
                "Verse 1",
                "Pre-Chorus 1",
                "Chorus 1",
                "Verse 2",
                "Pre-Chorus 2",
                "Chorus 2",
                "Bridge",
                "Final Chorus",
            ],
        )),
        ("Perfect", "Ed Sheeran"): _perfect_chart_pack(),
        ("Thinking Out Loud", "Ed Sheeran"): _thinking_out_loud_chart_pack(),
        ("Viva La Vida", "Coldplay"): _viva_la_vida_chart_pack(),
        ("Piano Man", "Billy Joel"): _piano_man_chart_pack(),
        ("Photograph", "Ed Sheeran"): _photograph_chart_pack(),
        ("Turn the Lights Back On", "Billy Joel"): pack("C",
            {
                "Intro": ["C", "F/C", "C", "F/C"],
                "Verse": ["C", "F/C", "C", "E7", "Am", "D/F#", "F", "G"],
                "Pre-Chorus": ["F", "G", "Em", "Am", "D/F#", "D7", "G", "G"],
                "Chorus": ["C", "E7", "Am", "D/F#", "F", "G", "C", "G"],
                "Bridge": ["F", "G", "E7/G#", "Am", "D/F#", "D7", "G", "G7"],
            },
            {
                "Intro": ["C", "F/C", "C", "F/C"],
                "Verse": ["C", "F/C", "C", "E7", "Am7", "D/F#", "Fmaj7", "G"],
                "Pre-Chorus": ["Fmaj7", "G", "Em7", "Am7", "D/F#", "D7", "G", "G7"],
                "Chorus": ["C", "E7/G#", "Am7", "D/F#", "Fmaj7", "G", "C", "G"],
                "Bridge": ["Fmaj7", "G", "E7/G#", "Am7", "D/F#", "D7", "G", "G7"],
            },
            {
                "Intro": ["Cmaj9", "Fmaj9/C", "Cmaj9", "Fmaj9/C"],
                "Verse": ["Cmaj9", "Fmaj9/C", "Cmaj9", "E7b9", "Am9", "D13/F#", "Fmaj9", "G13sus"],
                "Pre-Chorus": ["Fmaj9", "G13sus", "Em9", "Am9", "D13/F#", "D13", "G13sus", "G13"],
                "Chorus": ["Cmaj9", "E7b9/G#", "Am9", "D13/F#", "Fmaj9", "G13sus", "Cmaj9", "G13"],
                "Bridge": ["Fmaj9", "G13sus", "E7b9/G#", "Am9", "D13/F#", "D13", "G13sus", "G13"],
            },
        ),
        ("Let It Be", "The Beatles"): pack("C",
            {
                "Intro": ["C", "G", "Am", "F"],
                "Verse": ["C", "G", "Am", "F", "C", "G", "F", "C"],
                "Chorus": ["Am", "G", "F", "C", "C", "G", "F", "C"],
                "Solo": ["C", "G", "Am", "F", "C", "G", "F", "C"],
                "Outro": ["C", "G", "F", "C", "F", "C", "G", "C"],
            },
            {
                "Intro": ["C", "G/B", "Am7", "Fmaj7"],
                "Verse": ["C", "G/B", "Am7", "Fmaj7", "C/G", "G", "F", "C/E"],
                "Chorus": ["Am7", "G", "F", "C/E", "C", "G", "F", "C"],
                "Solo": ["C", "G/B", "Am7", "Fmaj7", "C/G", "G", "F", "C/E"],
                "Outro": ["C", "G", "F", "C", "F", "C/E", "G", "C"],
            },
            {
                "Intro": ["Cadd9", "G/B", "Am9", "Fmaj9"],
                "Verse": ["Cadd9", "G/B", "Am9", "Fmaj9", "C/G", "G13sus", "Fmaj9", "C/E"],
                "Chorus": ["Am9", "G13sus", "Fmaj9", "C/E", "Cadd9", "G13sus", "Fmaj9", "Cadd9"],
                "Solo": ["Cadd9", "G/B", "Am9", "Fmaj9", "C/G", "G13sus", "Fmaj9", "C/E"],
                "Outro": ["Cadd9", "G13sus", "Fmaj9", "Cadd9", "Fmaj9", "C/E", "G13sus", "Cadd9"],
            },
        ),
        ("Hey Jude", "The Beatles"): _hey_jude_pack(pack),
        ("Yesterday", "The Beatles"): _yesterday_pack(pack),
        ("Here Comes the Sun", "The Beatles"): pack("A",
            {
                "Intro": ["A", "D", "E7", "A"],
                "Verse": ["A", "D", "E7", "A", "A", "D", "E7", "A"],
                "Chorus": ["D", "B7", "E7", "A", "D", "B7", "E7", "A"],
                "Bridge": ["C", "G", "D", "A", "C", "G", "D", "E7"],
                "Outro": ["A", "D", "E7", "A"],
            },
            {
                "Intro": ["A", "D/A", "E7/A", "A"],
                "Verse": ["A", "D/F#", "E7", "A", "A", "D/F#", "E7", "A"],
                "Chorus": ["Dmaj7", "B7", "E7", "A", "Dmaj7", "B7", "E7", "A"],
                "Bridge": ["C", "G/B", "D", "A", "C", "G/B", "D", "E7"],
                "Outro": ["A", "D/F#", "E7", "A"],
            },
            {
                "Intro": ["Aadd9", "Dmaj9/A", "E13/A", "Aadd9"],
                "Verse": ["Aadd9", "Dmaj9/F#", "E13", "Aadd9", "Aadd9", "Dmaj9/F#", "E13", "Aadd9"],
                "Chorus": ["Dmaj9", "B13", "E13", "Aadd9", "Dmaj9", "B13", "E13", "Aadd9"],
                "Bridge": ["Cadd9", "G/B", "Dadd9", "Aadd9", "Cadd9", "G/B", "Dadd9", "E13"],
                "Outro": ["Aadd9", "Dmaj9/F#", "E13", "Aadd9"],
            },
            extensions=_ext(
                default_bpm=129,
                default_groove="Pop groove",
                time_signature="4/4",
                arrangement_notes=(
                    "A major, ~129 BPM (quarter-note pulse). Form HELD (W3-13): the original "
                    "bridge alternates 11/8, 4/4 and 7/8 bars (three-bar phrase, five times, "
                    "then a 4/4 V ending) and the last refrain bar before it is 7/8, which the "
                    "fixed 4/4 bar grid cannot represent; the chart below is the verse/refrain "
                    "skeleton with the bridge approximated in 4/4. **default_groove added "
                    "2026-12-17** (catalog audit found it missing, silently falling back to Pop "
                    "groove anyway, but undocumented); Pop groove matches this bright acoustic "
                    "track better than a heavy Rock groove would."
                ),
            ),
        ),
        ("Don't Stop Believin'", "Journey"): _journey_believin_chart_pack(),
        ("Hotel California", "Eagles"): _hotel_california_chart_pack(),
        ("California Dreamin'", "The Mamas & the Papas"): _california_dreamin_chart_pack(),
        ("Shallow", "Lady Gaga / Bradley Cooper"): _shallow_chart_pack(),
        # The Girl from Ipanema: the complete 40-bar A-A-Bridge-A form.
        #
        # The chart was 24 bars - a 4-bar intro, ONE 8-bar A, an 8-bar "B
        # Section" and a 4-bar "Final A / Outro" - and all three levels were
        # equally short, so there was no complete Advanced form anywhere. The
        # shortening was undocumented: arrangement_notes was empty and
        # chart_confidence unset.
        #
        # What was missing, bar by bar. The bridge is SIXTEEN bars. The old one
        # had bars 17-21 right (Gbmaj7 x2, B7 x2, F#m7) and then collapsed: it
        # put B7 where the second F#m7 belongs and jumped straight to Gm7-C7, a
        # ii-V back to F. Absent entirely were the D7 pair that turns F#m7
        # toward G minor, the second Gm7, the Eb7 pair, and the closing
        # Am7 - D7#5 - Gm7 - C7#5 walk home. So the bridge never made its
        # journey: the reference marks the key centres F -> Db (bar 17) ->
        # E (bar 21) -> F (bar 25), and the old chart reached Db and E but
        # short-circuited the return.
        #
        # Reference, named and used throughout: the bar-by-bar text list at
        # jazzchanges.app/the-girl-from-ipanema. That page carries three
        # presentations which disagree on spellings - its text list gives G7,
        # Gb7, D7#5 and C7#5; its iReal Pro chart graphic gives G7#11, Gb7#11,
        # F#maj7 (the same pitches as Gbmaj7) and D7b9b5 / C7b9b5; a Learn Jazz
        # Standards analysis it summarises gives G7#11 / Gb7#11 and allows 7#5.
        # The TEXT LIST is used for placement and quality, and nothing is taken
        # from the other two.
        #
        # The A section was already correct and is untouched - its roots and
        # functions match the reference bar for bar. A2 differs from A1 only in
        # bar 16, where the reference holds Fmaj7 instead of turning on Gb7.
        # Nothing is duplicated to pad the count: every added bar is the
        # reference's own content.
        #
        # Section NAMES are kept (and "A2" added) because other suites address
        # this song's sections by name - tests/test_ami_warmup_songs.py asks for
        # its "B Section" specifically. "Final A / Outro" is now the complete
        # 8-bar A3; the 4-bar ii-V-I tag it used to end on (Gm C7 F F6add9) is
        # gone, because the reference's bar 40 is Gb7, the turnaround that makes
        # the chorus loop. A resolving tag would have to be its own section.
        #
        # Advanced keeps this song's existing house style for extensions -
        # 13ths on dominants, 9ths on minors and majors, which its A section
        # already used - so placement is the reference's and voicing is the
        # chart's own. The reference's two named altered dominants (D7#5, C7#5)
        # are kept as it spells them.
        ("The Girl from Ipanema", "Antonio Carlos Jobim"): pack("F",
            {
                "Intro": ["Gm", "C7", "Gm", "C7"],
                "A Section": ["F", "F", "G7", "G7", "Gm", "Gb7", "F", "Gb7"],
                "A2": ["F", "F", "G7", "G7", "Gm", "Gb7", "F", "F"],
                "B Section": ["Gb", "Gb", "B7", "B7", "F#m", "F#m", "D7", "D7",
                              "Gm", "Gm", "Eb7", "Eb7", "Am", "D7", "Gm", "C7"],
                "Final A / Outro": ["F", "F", "G7", "G7", "Gm", "Gb7", "F", "Gb7"],
            },
            {
                "Intro": ["Gm7", "C7", "Gm7", "C7"],
                "A Section": ["Fmaj7", "Fmaj7", "G7", "G7", "Gm7", "Gb7", "Fmaj7", "Gb7"],
                "A2": ["Fmaj7", "Fmaj7", "G7", "G7", "Gm7", "Gb7", "Fmaj7", "Fmaj7"],
                "B Section": ["Gbmaj7", "Gbmaj7", "B7", "B7", "F#m7", "F#m7", "D7", "D7",
                              "Gm7", "Gm7", "Eb7", "Eb7", "Am7", "D7", "Gm7", "C7"],
                "Final A / Outro": ["Fmaj7", "Fmaj7", "G7", "G7", "Gm7", "Gb7", "Fmaj7", "Gb7"],
            },
            {
                "Intro": ["Gm9", "C13", "Gm9", "C13"],
                "A Section": ["Fmaj9", "Fmaj9", "G13", "G13", "Gm9", "Gb13", "Fmaj9", "Gb13"],
                "A2": ["Fmaj9", "Fmaj9", "G13", "G13", "Gm9", "Gb13", "Fmaj9", "Fmaj9"],
                "B Section": ["Gbmaj9", "Gbmaj9", "B13", "B13", "F#m9", "F#m9", "D13", "D13",
                              "Gm9", "Gm9", "Eb13", "Eb13", "Am9", "D7#5", "Gm9", "C7#5"],
                "Final A / Outro": ["Fmaj9", "Fmaj9", "G13", "G13", "Gm9", "Gb13", "Fmaj9", "Gb13"],
            },
            section_order=["Intro", "A Section", "A2", "B Section", "Final A / Outro"],
            extensions=_ext(
                # Keep all 40 form bars at every level. The levels differ by
                # chord quality only, so a shorter Beginner would be a different
                # song rather than an easier one.
                full_form_levels=["Beginner", "Intermediate"],
                arrangement_notes=(
                    "**The Girl from Ipanema** - Antonio Carlos Jobim, 1962. "
                    "**F major** (Brazilian players often take the whole tune in "
                    "Db; the Getz/Gilberto record is in Db, so following it means "
                    "transposing). **40-bar A-A-Bridge-A**: A1 bars 1-8, A2 bars "
                    "9-16, **Bridge bars 17-32 (sixteen bars)**, A3 bars 33-40, "
                    "plus a 4-bar intro vamp that is a practice lead-in and not "
                    "part of the 40. The intro is PRE-EXISTING (it was in the "
                    "24-bar chart) and its **source provenance is unverified** - "
                    "the reference's 40 bars contain no intro, so it is kept as a "
                    "lead-in rather than claimed as the arrangement. "
                    "FORM CORRECTED (W22): the chart was 24 bars with a "
                    "**half-length 8-bar bridge** and only one A section. The "
                    "bridge was missing the D7 pair that turns F#m7 toward G "
                    "minor, the second Gm7, the Eb7 pair and the closing "
                    "Am7-D7#5-Gm7-C7#5, so it reached the Db and E key areas but "
                    "short-circuited the return to F. The reference marks the "
                    "path **F - Db (bar 17) - E (bar 21) - F (bar 25)**. "
                    "Reference: the bar-by-bar text list at "
                    "jazzchanges.app/the-girl-from-ipanema, used throughout. That "
                    "page shows three presentations which disagree on spellings "
                    "(its iReal chart graphic prints G7#11 / Gb7#11 and "
                    "D7b9b5 / C7b9b5); **nothing is taken from the other two**. "
                    "The A section was already correct and is unchanged. "
                    "No melody is reproduced; not checked by ear. "
                    "**default_bpm/default_groove added 2026-12-17** (catalog-wide "
                    "audit found this record was silently falling back to a "
                    "neutral 100 BPM Pop groove): bossa nova tempo sources for "
                    "this tune disagree sharply (120-151 BPM depending on "
                    "recording and half/double-time reading); 126 is a practice "
                    "tempo within that range, still unverified against a single "
                    "specific recording."
                ),
                default_bpm=126,
                default_groove="Bossa nova",
                chart_confidence={"chords": "medium-high", "timing": "medium",
                                  "tempo": "practice-default"},
            ),
        ),
        ("Wave", "Antonio Carlos Jobim"): _wave_chart_pack(),
        ("Recorda Me", "Joe Henderson"): _recorda_me_chart_pack(),
        ("Blue Bossa", "Kenny Dorham"): _blue_bossa_chart_pack(),
        ("The Shadow of Your Smile", "Jazz Standard"): _shadow_of_your_smile_chart_pack(),
        ("Tenor Madness", "Sonny Rollins"): _tenor_madness_chart_pack(),
        ("On the Sunny Side of the Street", "Jazz Standard"): _sunny_side_chart_pack(),
        ("Fly Me to the Moon", "Bart Howard"): pack("C",
            # 32-bar form A (1-8), B (9-16), A' (17-24), B' (25-32): lead sheet
            # (Cleary/UVM, C major) + 8notes + Learn Jazz Standards. The old
            # chart invented A2 (A7 Dm7 G7 Cmaj7 E7 Am7 A7 Dm7) and a Final A
            # that repeated A1; the real second half is B (Dm7 G7 Cmaj7 Am7 |
            # Dm7 G7 Cmaj7 Bm7|E7) and B' (Dm7 G7 Em7b5 A7 | Dm7 G7 C6 Bm7|E7).
            {
                "A1": ["Am", "Dm", "G7", "C", "F", "Bm7b5", "E7", "Am"],
                "B1": ["Dm", "G7", "C", "Am", "Dm", "G7", "C", "Bm|E7"],
                "A2": ["Am", "Dm", "G7", "C", "F", "Bm7b5", "E7", "Am"],
                "B2": ["Dm", "G7", "Em7b5", "A7", "Dm", "G7", "C", "Bm|E7"],
            },
            {
                "A1": ["Am7", "Dm7", "G7", "Cmaj7", "Fmaj7", "Bm7b5", "E7", "Am7"],
                "B1": ["Dm7", "G7", "Cmaj7", "Am7", "Dm7", "G7", "Cmaj7", "Bm7|E7"],
                "A2": ["Am7", "Dm7", "G7", "Cmaj7", "Fmaj7", "Bm7b5", "E7", "Am7"],
                "B2": ["Dm7", "G7", "Em7b5", "A7", "Dm7", "G7", "C6", "Bm7|E7"],
            },
            {
                "A1": ["Am9", "Dm9", "G13", "Cmaj9", "Fmaj9", "Bm7b5", "E7b9", "Am9"],
                "B1": ["Dm9", "G13", "Cmaj9", "Am9", "Dm9", "G13", "Cmaj9", "Bm7|E7"],
                "A2": ["Am9", "Dm9", "G13", "Cmaj9", "Fmaj9", "Bm7b5", "E7b9", "Am9"],
                "B2": ["Dm9", "G13", "Em7b5", "A7b9", "Dm9", "G7b9", "C6", "Bm7|E7"],
            },
            extensions=_ext(
                arrangement_notes=(
                    "**32-bar AB-A'B'** in C. A: **Am7 - Dm7 - G7 - Cmaj7 - "
                    "Fmaj7 - Bm7b5 - E7 - Am7**. B: Dm7 - G7 - Cmaj7 - Am7 - "
                    "Dm7 - G7 - Cmaj7 - Bm7|E7. A repeats; the last 8 swap the "
                    "B turn for **Em7b5 - A7** then Dm7 - G7 - C6 - Bm7|E7. "
                    "All levels play the complete form. Charts also print "
                    "A7b9 on the last beat of bars 8/24, Fdim7 in bar 15, "
                    "and a coda (Fm7 - Bb7 - B7 - C6/9 Basie tag); those are "
                    "single-source or beat-placement-uncertain and are not "
                    "encoded. **default_bpm/default_groove added 2026-12-17** "
                    "(catalog audit found both missing, silently falling back to "
                    "a neutral 100 BPM Pop groove): the Sinatra/Basie big-band "
                    "reading commonly used in jazz education runs 120-128 BPM "
                    "swing; 126 is a practice tempo in that range."
                ),
                full_form_levels=["Beginner", "Intermediate"],
                default_bpm=126,
                default_groove="Jazz swing",
            ),
        ),
        ("So Nice (Summer Samba)", "Marcos Valle"): pack(
            "F",
            # Published 32-bar form (Guitar Composer's Toolbox "So Nice (Summer
            # Samba)" in F, 32 bars; its Real Book variant agrees on the A
            # changes and on the ending C7b9 Fmaj7 Bb7 F).  Bars 1-16 = "Chorus";
            # bars 17-32 repeat 1-11 and then take the closing ending.  The
            # Intro is the catalog's existing 8-bar F vamp (no source found).
            {
                "Intro": ["F", "F", "F", "F", "F", "F", "F", "F"],
                "Chorus": [
                    "F", "F", "Bdim", "E7",
                    "Bb", "Bb", "Eb7", "Eb7",
                    "Am", "D7", "Gm", "Edim|A7",
                    "Dm", "G7", "Gm", "C7",
                ],
                "Chorus (alternate)": [
                    "F", "F", "Bdim", "E7",
                    "Bb", "Bb", "Eb7", "Eb7",
                    "Am", "D7", "Gm", "C7",
                    "F", "Bb7", "F", "Gm|C7",
                ],
            },
            {
                "Intro": ["Fmaj7", "F6", "Fmaj7", "F6", "Fmaj7", "F6", "Fmaj7", "F6"],
                "Chorus": [
                    "Fmaj7", "Fmaj7", "Bm7b5", "E7",
                    "Bbmaj7", "Bbmaj7", "Eb7", "Eb7",
                    "Am7", "D7b9", "Gm7", "Em7b5|A7",
                    "Dm7", "G7", "Gm7", "C#7|C7",
                ],
                "Chorus (alternate)": [
                    "Fmaj7", "Fmaj7", "Bm7b5", "E7",
                    "Bbmaj7", "Bbmaj7", "Eb7", "Eb7",
                    "Am7", "D7b9", "Gm7", "C7b9",
                    "Fmaj7", "Bb7", "F6", "Gm7|C7",
                ],
            },
            {
                "Intro": ["Fmaj7", "F6", "Fmaj7", "F6", "Fmaj7", "F6", "Fmaj7", "F6"],
                "Chorus": [
                    "Fmaj7", "Fmaj7", "Bm7b5", "E7b13",
                    "Bbmaj7", "Bbmaj7", "Eb7", "Eb7",
                    "Am7", "D7b9", "Gm7", "Em7b5|A7b13",
                    "Dm9", "G7", "Gm7", "C#7|C7",
                ],
                "Chorus (alternate)": [
                    "Fmaj7", "Fmaj7", "Bm7b5", "E7b13",
                    "Bbmaj7", "Bbmaj7", "Eb7", "Eb7",
                    "Am7", "D7b9", "Gm7", "C7b9",
                    "Fmaj7", "Bb7", "F6", "Gm7|C7",
                ],
            },
            status="practice_level_verified",
            lyric_cues={
                "Intro": ["samba pickup — keep Fmaj7/F6 bounce light"],
                "Chorus": ["first 16 bars — Bm7b5 · E7 and Eb7 color, then ii–V turnaround"],
                "Chorus (alternate)": ["second 16 bars — same first 11 bars, then C7b9 · Fmaj7 · Bb7 · F6 ending"],
            },
            extensions=_ext(
                default_bpm=135,
                default_groove="Bossa nova",
                full_form_levels=["Beginner", "Intermediate"],
                arrangement_notes=(
                    "Bossa/samba form in **F** — published 32 bars: **Chorus** (16) then "
                    "**Chorus (alternate)** (16) with the closing ending; two-bar chords "
                    "are listed once per bar and the turnaround bars split "
                    "(**Em7b5|A7**, **C#7|C7**). Default groove ~135 BPM."
                ),
            ),
        ),
        ("One Note Samba", "Antonio Carlos Jobim"): pack(
            "Db",
            {
                "Verse": [
                    "Dbm", "C7", "B7", "Bb7",
                    "Dbm", "C7", "B7", "Bb7",
                    "Em", "A7", "D", "Dm", "G7",
                    "Dbm", "C7", "B7", "Bb7", "A",
                ],
                "Chorus": [
                    "Dm", "G7", "C",
                    "Cm", "F7", "Bb",
                    "Bdim", "Bb7",
                ],
                "Ending / Tag": [
                    "Dbm", "C7", "B7", "Bb7",
                    "Dbm", "C7", "B7", "Bb7",
                    "Em", "A7", "D", "Dm", "G7",
                    "C6", "B7", "Bb", "A7",
                ],
            },
            {
                "Verse": [
                    "Dbm7", "C7", "B7sus4", "Bb7b5",
                    "Dbm7", "C7", "B7sus4", "Bb7b5",
                    "Em9", "A7#5", "Dmaj7", "Dm7", "G7",
                    "Dbm7", "C7", "B7sus4", "Bb7b5", "A6/9",
                ],
                "Chorus": [
                    "Dm7", "G7", "Cmaj7",
                    "Cm7", "F7", "Bbmaj7",
                    "Bdim", "Bb7b5",
                ],
                "Ending / Tag": [
                    "Dbm7", "C7", "B7sus4", "Bb7b5",
                    "Dbm7", "C7", "B7sus4", "Bb7b5",
                    "Em9", "A7#5", "Dmaj7", "Dm7", "G7",
                    "C6", "B7", "Bbmaj7", "A7",
                ],
            },
            status="practice_level_verified",
            lyric_cues={
                "Verse": ["single-note melody over shifting dominants"],
                "Chorus": ["opens in C major — sing the guide tone through Dm7–G7–Cmaj7"],
                "Ending / Tag": ["repeat verse colors then tag on C6–B7–Bbmaj7–A7"],
            },
            extensions=_ext(
                default_bpm=130,
                default_groove="Bossa nova",
                arrangement_notes=(
                    "Classic Jobim bossa — verse in **Db** minor area, chorus in **C** major. "
                    "One chord cell = one bar for backing and section practice."
                ),
            ),
        ),
        **__import__(
            "song_catalog.pop_extensions_2026",
            fromlist=["pop_extension_chart_overrides"],
        ).pop_extension_chart_overrides(),
    }


def _requested_verified_song_records() -> list[dict[str, Any]]:
    """Practice-level verified additions requested for the core picker.

    Charts use one list item per bar so chart display, section bar counts,
    and synthesized backing tracks share the same harmonic timeline.
    """

    status = "practice_level_verified"

    def note(text: str) -> dict[str, Any]:
        return _ext(arrangement_notes=text)

    def v(
        title: str,
        artist: str,
        genre: str,
        key: str,
        beginner: dict[str, list[str]],
        intermediate: dict[str, list[str]],
        *,
        advanced: dict[str, list[str]] | None = None,
        composer: str | None = None,
        lyric_cues: dict[str, list[str]] | None = None,
        guitar_tabs: dict[str, str] | None = None,
        notes: str | None = None,
        chart_status: str | None = None,
        default_bpm: int | None = None,
        default_groove: str | None = None,
        section_order: list[str] | None = None,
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
        return _s(
            title,
            artist,
            genre,
            key,
            intermediate,
            composer=composer,
            lyric_cues=lyric_cues,
            guitar_tabs=guitar_tabs,
            chart_status=chart_status or status,
            chart_versions=_levels(
                beginner=beginner,
                intermediate=intermediate,
                advanced=advanced or intermediate,
            ),
            extensions=ext,
            section_order=section_order,
        )

    def core_ref(
        title: str,
        artist: str,
        *,
        composer: str | None = None,
    ) -> dict[str, Any]:
        ref = reference_for(title, artist)
        if not ref:
            raise ValueError(f"Missing verified core reference: {title} — {artist}")
        inter = ref["sections"]
        beg = ref.get("beginner") or inter
        adv = ref.get("advanced") or inter
        row = v(
            title,
            artist,
            ref["genre"],
            ref["key"],
            beg,
            inter,
            advanced=adv,
            composer=composer,
            lyric_cues=lyric_cues_for_reference(title, artist),
            guitar_tabs=ref.get("guitar_tabs"),
            notes=ref.get("arrangement_notes"),
            chart_status=status,
        )
        ext_patch: dict[str, Any] = dict(row.get("extensions") or {})
        if ref.get("default_bpm"):
            ext_patch["default_bpm"] = int(ref["default_bpm"])
        if ref.get("default_groove"):
            ext_patch["default_groove"] = str(ref["default_groove"])
        if ref.get("time_signature"):
            ext_patch["time_signature"] = str(ref["time_signature"])
        # Capo-corrected references carry the sounding key and the shape set it is
        # usually read in, so consumers can tell one from the other.
        for _field in ("concert_key", "guitar_friendly_key", "capo_note"):
            if ref.get(_field):
                ext_patch[_field] = str(ref[_field])
        # A reference may declare which levels keep the whole form.  Without
        # this the field would be dropped here and the level trim would still
        # drop the song's final chorus.
        if ref.get("full_form_levels"):
            ext_patch["full_form_levels"] = [str(x) for x in ref["full_form_levels"]]
        if ext_patch:
            row["extensions"] = ext_patch
        if ref.get("section_order"):
            row["section_order"] = list(ref["section_order"])
        return row

    return [
        v(
            "Shallow",
            "Lady Gaga / Bradley Cooper",
            "Pop",
            "G",
            {
                "Intro (6/8)": ["Em", "D/F#", "G", "C"],
                "Verse": ["Em", "D/F#", "G", "C", "Em", "D/F#", "G", "C"],
                "Pre-Chorus": ["Am", "D", "G", "C", "Am", "D", "G", "D"],
                "Chorus": ["G", "D/F#", "Em", "D", "C", "G/B", "Am", "D"],
                "Bridge / Vocal Climb": ["Em", "D/F#", "G", "C", "Am", "D", "G", "D"],
                "Final Chorus / Outro": ["G", "D/F#", "Em", "D", "C", "G/B", "Am", "D", "G", "G"],
            },
            {
                "Intro (6/8)": ["Em7", "D/F#", "G", "Cadd9"],
                "Verse": ["Em7", "D/F#", "G", "Cadd9", "Em7", "D/F#", "G", "Cadd9"],
                "Pre-Chorus": ["Am7", "D", "G/B", "Cadd9", "Am7", "D", "G", "D/F#"],
                "Chorus": ["G", "D/F#", "Em7", "D", "Cadd9", "G/B", "Am7", "D"],
                "Bridge / Vocal Climb": ["Em7", "D/F#", "G", "Cadd9", "Am7", "D", "G", "D"],
                "Final Chorus / Outro": ["G", "D/F#", "Em7", "D", "Cadd9", "G/B", "Am7", "D", "G", "G"],
            },
            advanced={
                "Intro (6/8)": ["Em9", "D/F#", "Gadd9", "Cmaj9"],
                "Verse": ["Em9", "D/F#", "Gadd9", "Cmaj9", "Em9", "D/F#", "Gadd9", "Cmaj9"],
                "Pre-Chorus": ["Am9", "D13sus", "G/B", "Cmaj9", "Am9", "D13sus", "Gadd9", "D/F#"],
                "Chorus": ["Gadd9", "D/F#", "Em9", "D", "Cmaj9", "G/B", "Am9", "D13sus"],
                "Bridge / Vocal Climb": ["Em9", "D/F#", "Gadd9", "Cmaj9", "Am9", "D13sus", "Gadd9", "D13sus"],
                "Final Chorus / Outro": ["Gadd9", "D/F#", "Em9", "D", "Cmaj9", "G/B", "Am9", "D13sus", "Gadd9", "Gadd9"],
            },
            composer="Lady Gaga, Mark Ronson, Anthony Rossomando & Andrew Wyatt",
            lyric_cues={
                "Verse": ["quiet character setup", "question-answer duet entrance"],
                "Chorus": ["title-hook lift", "open vowel sustain"],
                "Bridge / Vocal Climb": ["build toward the high register", "keep breath low before the peak"],
            },
            guitar_tabs={"G": "320003", "D/F#": "2x0232", "Em7": "022030", "Cadd9": "x32030", "Am7": "x02010"},
            notes="Original-feel 6/8 ballad chart; chorus includes the G/B-Am-D lift before each resolution.",
        ),
        v(
            "All of Me",
            "John Legend",
            "Pop",
            "Ab",
            {
                "Intro": ["Fm", "Db", "Ab", "Eb"] * 2,
                "Verse": ["Fm", "Db", "Ab", "Eb"] * 4,
                "Chorus": ["Ab", "Fm", "Bbm", "Db/Eb", "Eb", "Fm", "Db", "Ab", "Eb"],
            },
            {
                "Intro": ["Fm7", "Dbmaj7", "Ab", "Eb"] * 2,
                "Verse": ["Fm7", "Dbmaj7", "Ab", "Eb"] * 4,
                "Chorus": ["Ab", "Fm7", "Bbm7", "Db/Eb", "Eb", "Fm7", "Dbmaj7", "Ab", "Eb"],
            },
            composer="John Legend & Toby Gad",
            lyric_cues={
                "Intro": ["piano vamp — full chart in override"],
                "Chorus": ["title hook — preserve Db/Eb color"],
            },
            notes="Ab major concert (Em shapes with capo 1, ~126 BPM); full form with Db/Eb in chart override.",
            default_bpm=126,
            default_groove="Ballad",
        ),
        v(
            "Attention",
            "Charlie Puth",
            "Pop",
            "Dm",
            {
                "Intro": ["Dm", "C", "Am", "Bb"],
                "Verse 1": ["Dm", "C", "Am", "Bb"] * 2,
            },
            {
                "Intro": ["Dm", "C", "Am", "Bb"],
                "Verse 1": ["Dm", "C", "Am", "Bb"] * 2,
            },
            composer="Charlie Puth & Jacob Kasher",
            lyric_cues={"Intro": ["Dm · C · Am · Bb pocket"]},
            notes="D minor pop-funk loop; full form in chart override.",
            default_bpm=100,
            default_groove="Funk groove",
        ),
        v(
            "Dance Monkey",
            "Tones and I",
            "Pop",
            "F#m",
            {
                "Intro": ["F#m", "D", "E", "C#m"],
                "Verse 1": ["F#m", "D", "E", "C#m"],
            },
            {
                "Intro": ["F#m", "D", "E", "C#m"],
                "Verse 1": ["F#m", "D", "E", "C#m"],
            },
            composer="Toni Watson",
            lyric_cues={"Intro": ["F#m · D · E · C#m dance-pop loop"]},
            notes="F# minor electro-pop loop; full form in chart override.",
            default_bpm=98,
            default_groove="Pop groove",
        ),
        v(
            "I'm Yours",
            "Jason Mraz",
            "Pop",
            "B",
            {
                "Intro": ["B", "F#", "G#m", "E"],
                "Verse 1": ["B", "F#", "G#m", "E"],
            },
            {
                "Intro": ["B", "F#", "G#m", "E"],
                "Verse 1": ["B", "F#", "G#m", "E"],
            },
            composer="Jason Mraz",
            lyric_cues={"Intro": ["B · F# · G#m · E island groove"]},
            notes="B concert (G shapes with capo 4); full form in chart override.",
            default_bpm=75,
            default_groove="Pop groove",
        ),
        v(
            "Hotel California",
            "Eagles",
            "Rock",
            "Bm",
            {
                "Intro / Verse": ["Bm", "F#", "A", "E", "G", "D", "Em", "F#"] * 2,
                "Chorus": ["G", "D", "F#", "Bm", "G", "D", "Em", "F#"],
                "Guitar Solo": ["Bm", "F#", "A", "E", "G", "D", "Em", "F#"] * 2,
                "Outro Solo Vamp": ["Bm", "F#", "A", "E", "G", "D", "Em", "F#"],
            },
            {
                "Intro / Verse": ["Bm", "F#7/A#", "A", "E/G#", "G", "D/F#", "Em", "F#7"] * 2,
                "Chorus": ["G", "D/F#", "F#7", "Bm", "G", "D/F#", "Em", "F#7"],
                "Guitar Solo": ["Bm", "F#7/A#", "A", "E/G#", "G", "D/F#", "Em", "F#7"] * 2,
                "Outro Solo Vamp": ["Bm", "F#7/A#", "A", "E/G#", "G", "D/F#", "Em", "F#7"],
            },
            advanced={
                "Intro / Verse": ["Bm9", "F#7/A#", "Aadd9", "E/G#", "Gmaj9", "D/F#", "Em9", "F#7b9"] * 2,
                "Chorus": ["Gmaj9", "D/F#", "F#7b9", "Bm9", "Gmaj9", "D/F#", "Em9", "F#7b9"],
                "Guitar Solo": ["Bm9", "F#7/A#", "Aadd9", "E/G#", "Gmaj9", "D/F#", "Em9", "F#7b9"] * 2,
                "Outro Solo Vamp": ["Bm9", "F#7/A#", "Aadd9", "E/G#", "Gmaj9", "D/F#", "Em9", "F#7b9"],
            },
            composer="Don Felder, Don Henley & Glenn Frey",
            lyric_cues={"Intro / Verse": ["narrative desert arrival"], "Chorus": ["title-hotel refrain"], "Guitar Solo": ["dual-guitar lead form"]},
            guitar_tabs={"Bm": "x24432", "F#7": "242322", "A": "x02220", "E/G#": "4x245x", "G": "320003", "D/F#": "2x0232", "Em": "022000"},
            notes="Classic 8-bar descending verse cycle; solo uses the same harmonic form for accurate practice looping.",
        ),
        v(
            "California Dreamin'",
            "The Mamas & the Papas",
            "Pop",
            "C#m",
            {
                "Intro": ["C#m", "C#m", "C#m", "G#sus4"],
                "Verse 1": ["C#m|B", "A|B", "G#sus4", "G#sus4"],
                "Verse 2": ["C#m|B", "A|B", "G#sus4", "G#sus4"],
                "Instrumental": ["C#m", "C#m", "C#m|A", "E|G#7"],
                "Verse 3": ["C#m|B", "A|B", "C#m:2"],
                "Outro": ["B|A", "B|C#m", "B|A", "B:2"],
            },
            {
                "Intro": ["C#m7", "C#m7", "C#m7", "G#sus4"],
                "Verse 1": ["C#m7|B", "A|B", "G#sus4", "G#sus4"],
                "Verse 2": ["C#m7|B", "A|B", "G#sus4", "G#sus4"],
                "Instrumental": ["C#m7", "C#m7", "C#m7|A", "E|G#7"],
                "Verse 3": ["C#m7|B", "A|B", "C#m7:2"],
                "Outro": ["B|A", "B|C#m7", "B|A", "B:2"],
            },
            composer="John Phillips & Michelle Phillips",
            lyric_cues={
                "Verse 1": ["winter longing — half-bar bass walk"],
                "Instrumental": ["break before final verse"],
                "Outro": ["G#sus4 fade on C#m"],
            },
            notes="C# minor concert; full per-bar form in chart override.",
            default_bpm=112,
            default_groove="Pop groove",
        ),
        v(
            "Californication",
            "Red Hot Chili Peppers",
            "Rock",
            "Am",
            {
                "Intro / Verse Riff": ["Am", "F", "Am", "F", "Am", "F", "Am", "F"],
                "Pre-Chorus": ["C", "G", "F", "Dm", "C", "G", "F", "Dm"],
                "Chorus": ["C", "G", "Dm", "Am", "C", "G", "Dm", "Am"],
                "Guitar Solo": ["F#m", "D", "F#m", "D", "Bm", "D", "A", "E"],
                "Outro": ["C", "G", "Dm", "Am"],
            },
            {
                "Intro / Verse Riff": ["Am", "Fmaj7", "Am", "Fmaj7", "Am", "Fmaj7", "Am", "Fmaj7"],
                "Pre-Chorus": ["C", "G", "Fmaj7", "Dm", "C", "G", "Fmaj7", "Dm"],
                "Chorus": ["C", "Gmaj7", "Dm9", "Am", "C", "G", "Dm9", "Am"],
                "Guitar Solo": ["F#m", "D", "F#m", "D", "Bm", "D", "A", "E"],
                "Outro": ["C", "Gmaj7", "Dm9", "Am"],
            },
            composer="Red Hot Chili Peppers",
            lyric_cues={"Intro / Verse Riff": ["low conversational riff entry"], "Chorus": ["wide melodic hook over C-G-Dm-Am"], "Guitar Solo": ["relative minor solo color"]},
            guitar_tabs={"Am": "x02210", "Fmaj7": "1x2210", "C": "x32010", "G": "320003", "Dm": "xx0231", "Gmaj7": "320002", "Dm9": "x5355x"},
            default_bpm=96,
            default_groove="Rock groove",
            notes=(
                "Chorus and Outro follow C-Gmaj7-Dm9-Am then C-G-Dm9-Am (Wikipedia; Dm9 on the 2nd line, final Am kept to hold the "
                "8-bar grid). The catalog Pre-Chorus (C G Fmaj7 Dm x2) is really the second half of the verse and keeps its name. "
                "One chord cell equals one bar. **Added 2026-12-17:** this record had no default_bpm/default_groove despite its "
                "practice_level_verified status, so it was silently falling back to a neutral 100 BPM Pop groove. Two independent "
                "tempo-analysis sites agree on 96-97 BPM; 96 is stored with a Rock groove, matching the recording's laid-back rock feel."
            ),
        ),
        v(
            "Iris",
            "Goo Goo Dolls",
            "Rock",
            "Bm",
            {
                "Intro": ["Bm", "G", "D", "A"] * 2,
                "Verse": ["Bm", "G", "D", "A", "Bm", "G", "D", "A"],
                "Pre-Chorus": ["Em", "G", "Bm", "A", "Em", "G", "A", "A"],
                "Chorus": ["D", "A", "Em", "G", "D", "A", "G", "G"],
                "Bridge": ["Bm", "A", "G", "G", "Bm", "A", "G", "A"],
                "Outro": ["D", "A", "Em", "G", "D", "D"],
            },
            {
                "Intro": ["Bm7", "Gadd9", "D", "Asus4"] * 2,
                "Verse": ["Bm7", "Gadd9", "D", "Asus4", "Bm7", "Gadd9", "D", "Asus4"],
                "Pre-Chorus": ["Em7", "Gadd9", "Bm7", "A", "Em7", "Gadd9", "Asus4", "A"],
                "Chorus": ["D", "A/C#", "Em7", "Gadd9", "D", "A/C#", "Gadd9", "Gadd9"],
                "Bridge": ["Bm7", "A", "Gadd9", "Gadd9", "Bm7", "A", "Gadd9", "A"],
                "Outro": ["D", "A/C#", "Em7", "Gadd9", "D", "D"],
            },
            composer="John Rzeznik",
            lyric_cues={"Verse": ["introspective low entry"], "Pre-Chorus": ["confessional lift"], "Chorus": ["big open hook"]},
            notes="Practice chart in B minor; full form in chart override.",
            default_bpm=154,
            default_groove="Rock groove",
        ),
        v(
            "Take Me Home, Country Roads",
            "John Denver",
            "Country",
            "A",
            # BEGINNER - plain triads, but the borrowed G and the full form stay:
            # they are what makes the song recognisable, not decoration.
            {
                "Intro": ["A", "A", "A", "A"],
                "Verse": ["A", "A", "F#m", "F#m", "E", "E", "D", "A",
                          "A",
                          "A", "A", "F#m", "F#m", "E", "E", "D", "A"],
                "Chorus": ["A", "A", "E", "E", "F#m", "F#m", "D", "D",
                           "A", "A", "E", "E", "D", "D", "A", "A"],
                "Bridge": ["F#m", "E", "A", "A", "D", "A", "E", "E",
                           "F#m", "G", "D", "A", "E", "E", "E", "N.C."],
                "Final Chorus": ["A", "A", "E", "E", "F#m", "F#m", "D", "D",
                                 "A", "A", "E", "E", "D", "D", "A", "A"],
                "Outro": ["E", "E", "A", "A", "E", "E", "A", "A"],
            },
            # INTERMEDIATE - the sourced chart, one cell per bar at 164 BPM.
            {
                "Intro": ["A", "A", "A", "A"],
                "Verse": ["A", "A", "F#m", "F#m", "E", "E", "D", "A",
                          "A",
                          "A", "A", "F#m", "F#m", "E", "E", "D", "A"],
                "Chorus": ["A", "A", "E", "E", "F#m", "F#m", "D", "D",
                           "A", "A", "E", "E", "D", "D", "A", "A"],
                "Bridge": ["F#m", "E", "A", "A", "D", "A", "E", "E",
                           "F#m", "G", "D", "A", "E", "E", "E7", "N.C."],
                "Final Chorus": ["A", "A", "E", "E", "F#m", "F#m", "D", "D",
                                 "A", "A", "E", "E", "D", "D", "A", "A"],
                "Outro": ["E", "E", "A", "A", "E", "E", "A", "A"],
            },
            # ADVANCED - the bass motion the sources describe, and the dominant
            # seventh. No jazz substitutions: this is a country song.
            advanced={
                "Intro": ["A", "A", "A", "A"],
                "Verse": ["A", "A", "F#m", "F#m", "E", "E", "D", "A",
                          "A",
                          "A", "A", "F#m", "F#m", "E", "E", "D", "A"],
                "Chorus": ["A", "A", "E/G#", "E/G#", "F#m", "F#m", "D", "D",
                           "A", "A", "E", "E", "D", "D", "A", "A"],
                "Bridge": ["F#m", "E/G#", "A", "A", "D", "A", "E", "E",
                           "F#m", "G", "D/F#", "A", "E", "E", "E7", "N.C."],
                "Final Chorus": ["A", "A", "E/G#", "E/G#", "F#m", "F#m", "D", "D",
                                 "A", "A", "E", "E", "D", "D", "A", "A"],
                "Outro": ["E", "E", "A", "A", "E", "E", "A", "A"],
            },
            composer="John Denver, Bill Danoff & Taffy Nivert",
            lyric_cues={"Intro": ["acoustic pickup / establish tempo"], "Verse": ["place-name storytelling"], "Chorus": ["homeward title hook"], "Bridge": ["memory swell before final chorus"], "Final Chorus": ["repeated hook, as on the record"], "Outro": ["final home cadence"]},
            guitar_tabs={"A": "x02220", "F#m": "244222", "E/G#": "4x2400", "D": "xx0232", "D/F#": "2x0232", "E": "022100", "E7": "020100", "G": "320003"},
            chart_status="sourced_harmony_verified_timing",
            default_bpm=164,
            default_groove="Pop groove",
            section_order=["Intro", "Verse", "Chorus", "Verse", "Chorus",
                           "Bridge", "Chorus", "Final Chorus", "Outro"],
            full_form_levels=["Beginner", "Intermediate", "Advanced"],
            notes=(
                "**Sourced harmony, verified timing - not yet listened to.** Concert **A major**, "
                "**4/4**, **164 BPM**, 126 bars (~3:04). **Sourced:** the bar-lined chart from two "
                "independent references that agree on key, meter, the 17-bar verse with its extra "
                "tonic bar, 16-bar choruses, the 16-bar bridge and its borrowed **G** (bVII of A, "
                "also analysable as IV/IV), and the 8-bar dominant-to-tonic outro. A third reference "
                "supplies the bridge's closing **E7 | N.C.** break. **The 164/82 question:** the "
                "sounding pulse is ~82 BPM; 164 is the same music counted in a quick two, which is "
                "how the sheet music marks it. 164 is stored because a 17-bar verse at 164 is 8.5 "
                "bars at 82, and a half-bar is not expressible. **Ours:** nothing in the harmony. "
                "**Corrected 2026-12-17** from a chart that had an 8-bar verse ending A-A-E-E (no IV, "
                "no resolution), an 8-bar bridge with **no G at all**, and a non-tonic intro. "
                "**Groove:** the engine has no country/folk groove; **Pop groove is a temporary "
                "substitute** pending one from Backing - the Country genre is unchanged."
            ),
        ),
        v(
            "How Deep Is Your Love",
            "Bee Gees",
            "Pop",
            "Eb",
            {
                "Intro": ["Eb", "Gm", "Fm", "Bb"] * 2,
                "Verse": ["Eb", "Gm", "Fm", "Bb", "Eb", "Gm", "Ab", "Bb"],
                "Pre-Chorus": ["Ab", "Gm", "Fm", "Eb", "Ab", "Gm", "Fm", "Bb"],
                "Chorus": ["Eb", "Gm", "Ab", "Bb", "Eb", "Gm", "Ab", "Bb"],
                "Bridge": ["Cm", "Gm", "Ab", "Eb", "Fm", "Gm", "Ab", "Bb"],
                "Outro": ["Eb", "Gm", "Ab", "Bb", "Eb", "Eb"],
            },
            {
                "Intro": ["Ebmaj7", "Gm7", "Fm7", "Bb7"] * 2,
                "Verse": ["Ebmaj7", "Gm7", "Fm7", "Bb7", "Ebmaj7", "Gm7", "Abmaj7", "Bb7"],
                "Pre-Chorus": ["Abmaj7", "Gm7", "Fm7", "Eb/G", "Abmaj7", "Gm7", "Fm7", "Bb7"],
                "Chorus": ["Ebmaj7", "Gm7", "Abmaj7", "Bb7", "Ebmaj7", "Gm7", "Abmaj7", "Bb7"],
                "Bridge": ["Cm7", "Gm7", "Abmaj7", "Eb/G", "Fm7", "Gm7", "Abmaj7", "Bb7"],
                "Outro": ["Ebmaj7", "Gm7", "Abmaj7", "Bb7", "Ebmaj7", "Ebmaj7"],
            },
            advanced={
                "Intro": ["Ebmaj9", "Gm9", "Fm9", "Bb13"] * 2,
                "Verse": ["Ebmaj9", "Gm9", "Fm9", "Bb13", "Ebmaj9", "Gm9", "Abmaj9", "Bb13"],
                "Pre-Chorus": ["Abmaj9", "Gm9", "Fm9", "Eb/G", "Abmaj9", "Gm9", "Fm9", "Bb13"],
                "Chorus": ["Ebmaj9", "Gm9", "Abmaj9", "Bb13", "Ebmaj9", "Gm9", "Abmaj9", "Bb13"],
                "Bridge": ["Cm9", "Gm9", "Abmaj9", "Eb/G", "Fm9", "Gm9", "Abmaj9", "Bb13"],
                "Outro": ["Ebmaj9", "Gm9", "Abmaj9", "Bb13", "Ebmaj9", "Ebmaj9"],
            },
            composer="Barry Gibb, Robin Gibb & Maurice Gibb",
            lyric_cues={"Intro": ["soft electric-piano color"], "Verse": ["soft falsetto setup"], "Pre-Chorus": ["gentle lift into question hook"], "Chorus": ["question-hook phrase"], "Bridge": ["tender dynamic dip"], "Outro": ["fade with warm maj7 color"]},
            default_bpm=105,
            default_groove="Ballad",
            notes=(
                "Practice-level Bee Gees ballad chart in Eb; maj7 and slash-bass colors preserve the soft harmonic motion. "
                "**Added 2026-12-17:** had no default_bpm/default_groove despite practice_level_verified status, so it was "
                "silently falling back to a neutral 100 BPM Pop groove. A tempo-analysis source gives about 105 BPM; stored "
                "with a Ballad groove to match the soft, unhurried feel (this is not a disco-era Bee Gees track)."
            ),
        ),
        v(
            "Isn't She Lovely",
            "Stevie Wonder",
            "Funk",
            "E",
            {
                "Intro / Harmonica Vamp": ["C#m", "F#7", "B", "E"] * 2,
                "Verse": ["C#m", "F#7", "B", "E", "A", "G#7", "C#m", "F#7"],
                "Chorus": ["B", "E", "A", "G#7", "C#m", "F#7", "B", "E"],
                "Solo Vamp": ["C#m", "F#7", "B", "E"] * 2,
                "Outro": ["C#m", "F#7", "B", "E"],
            },
            {
                "Intro / Harmonica Vamp": ["C#m7", "F#9", "B13", "Emaj7"] * 2,
                "Verse": ["C#m7", "F#9", "B13", "Emaj7", "Amaj7", "G#7", "C#m7", "F#9"],
                "Chorus": ["B13", "Emaj7", "Amaj7", "G#7", "C#m7", "F#9", "B13", "Emaj7"],
                "Solo Vamp": ["C#m7", "F#9", "B13", "Emaj7"] * 2,
                "Outro": ["C#m7", "F#9", "B13", "Emaj7"],
            },
            advanced={
                "Intro / Harmonica Vamp": ["C#m9", "F#13", "B13", "Emaj9"] * 2,
                "Verse": ["C#m9", "F#13", "B13", "Emaj9", "Amaj9", "G#7b9", "C#m9", "F#13"],
                "Chorus": ["B13", "Emaj9", "Amaj9", "G#7b9", "C#m9", "F#13", "B13", "Emaj9"],
                "Solo Vamp": ["C#m9", "F#13", "B13", "Emaj9"] * 2,
                "Outro": ["C#m9", "F#13", "B13", "Emaj9"],
            },
            composer="Stevie Wonder",
            lyric_cues={"Intro / Harmonica Vamp": ["harmonica pickup over main cycle"], "Verse": ["joyful newborn celebration"], "Chorus": ["title-hook smile"], "Solo Vamp": ["harmonica / vocal ad-lib space"], "Outro": ["repeat groove with ad-lib feel"]},
            default_bpm=118,
            default_groove="Funk groove",
            notes=(
                "Soul-funk cycle with ii-V motion into E; advanced chart keeps dominant colors for comping. "
                "**Added 2026-12-17:** had no default_bpm/default_groove despite practice_level_verified status, so it was "
                "silently falling back to a neutral 100 BPM Pop groove - a real misrepresentation of this tune's harmonica-"
                "led funk character. Tempo-analysis sources cluster around 118-119 BPM; 118 is stored with a Funk groove."
            ),
        ),
        v(
            "Just the Two of Us",
            "Grover Washington Jr. / Bill Withers",
            "Soul",
            "Db",
            {
                # The turnaround is four bars, the ii and the V sharing the fourth:
                # Db | C7 | Fm | Ebm Ab7. A bar each made it five, so the eight-bar
                # section stopped three bars into its second pass.
                "Intro / Groove": ["Db", "C7", "Fm", "Ebm:2|Ab7:2", "Db", "C7", "Fm", "Ebm:2|Ab7:2"],
                "Verse": ["Db", "C7", "Fm", "Ebm:2|Ab7:2", "Db", "C7", "Fm", "Ebm:2|Ab7:2"],
                "Chorus": ["Db", "C7", "Fm", "Ebm:2|Ab7:2", "Db", "C7", "Fm", "Ebm:2|Ab7:2"],
                "Bridge": ["Bbm", "Eb7", "Ab", "Db", "Gb", "C7", "Fm", "Ab7"],
                "Solo": ["Db", "C7", "Fm", "Ebm:2|Ab7:2", "Db", "C7", "Fm", "Ebm:2|Ab7:2"],
                # Seven bars still: the turnaround, then the fade on the tonic.
                "Outro": ["Db", "C7", "Fm", "Ebm:2|Ab7:2", "Db", "Db", "Db"],
            },
            {
                "Intro / Groove": ["Dbmaj7", "C7", "Fm7", "Ebm7:2|Ab7:2", "Dbmaj7", "C7", "Fm7", "Ebm7:2|Ab7:2"],
                "Verse": ["Dbmaj7", "C7", "Fm7", "Ebm7:2|Ab7:2", "Dbmaj7", "C7", "Fm7", "Ebm7:2|Ab7:2"],
                "Chorus": ["Dbmaj7", "C7", "Fm7", "Ebm7:2|Ab7:2", "Dbmaj7", "C7", "Fm7", "Ebm7:2|Ab7:2"],
                "Bridge": ["Bbm7", "Eb9", "Abmaj7", "Dbmaj7", "Gbmaj7", "C7", "Fm7", "Ab7"],
                "Solo": ["Dbmaj7", "C7", "Fm7", "Ebm7:2|Ab7:2", "Dbmaj7", "C7", "Fm7", "Ebm7:2|Ab7:2"],
                "Outro": ["Dbmaj7", "C7", "Fm7", "Ebm7:2|Ab7:2", "Dbmaj7", "Dbmaj7", "Dbmaj7"],
            },
            advanced={
                "Intro / Groove": ["Dbmaj9", "C7b9", "Fm9", "Ebm9:2|Ab13:2", "Dbmaj9", "C7b9", "Fm9", "Ebm9:2|Ab13:2"],
                "Verse": ["Dbmaj9", "C7b9", "Fm9", "Ebm9:2|Ab13:2", "Dbmaj9", "C7b9", "Fm9", "Ebm9:2|Ab13:2"],
                "Chorus": ["Dbmaj9", "C7b9", "Fm9", "Ebm9:2|Ab13:2", "Dbmaj9", "C7b9", "Fm9", "Ebm9:2|Ab13:2"],
                "Bridge": ["Bbm9", "Eb13", "Abmaj9", "Dbmaj9", "Gbmaj9", "C7b9", "Fm9", "Ab13"],
                "Solo": ["Dbmaj9", "C7b9", "Fm9", "Ebm9:2|Ab13:2", "Dbmaj9", "C7b9", "Fm9", "Ebm9:2|Ab13:2"],
                "Outro": ["Dbmaj9", "C7b9", "Fm9", "Ebm9:2|Ab13:2", "Dbmaj9", "Dbmaj9", "Dbmaj9"],
            },
            composer="Bill Withers, William Salter & Ralph MacDonald",
            lyric_cues={"Intro / Groove": ["electric piano and sax texture"], "Verse": ["smooth conversational phrase"], "Chorus": ["two-person hook"], "Bridge": ["brighter harmonic lift"], "Solo": ["sax lead over main groove"], "Outro": ["fade on main groove"]},
            default_bpm=96,
            default_groove="Funk groove",
            notes=(
                "Soul-jazz practice chart in Db; keeps the Dbmaj7-C7-Fm7 color and ii-V movement "
                "into Db. The turnaround is four bars with Ebm7 and Ab7 sharing the fourth "
                "(two beats each), so each section holds whole passes of it. "
                "**Added 2026-12-17:** had no default_bpm/default_groove despite practice_level_verified status, so it was "
                "silently falling back to a neutral 100 BPM Pop groove. A tempo-analysis source gives 95.8 BPM; stored as "
                "96 with a Funk groove to match the Rhodes-and-sax soul-funk feel (the engine has no dedicated smooth-jazz groove)."
            ),
        ),
        v(
            "Rocket Man",
            "Elton John",
            "Pop",
            "Bb",
            {
                "Intro": ["Gm", "C", "F", "Bb"] * 2,
                "Verse": [
                    "Gm", "C", "Gm", "C",
                    "Eb", "Bb/D", "Cm", "Cm/Bb", "F/A", "F/C", "F",
                ],
                "Chorus": [
                    "Bb", "Eb", "Bb", "Eb", "Bb/D", "C", "Eb", "Bb", "Eb",
                ],
                "Verse 2": [
                    "Gm", "C11", "Gm", "C11",
                    "Eb", "Bb/D", "Cm", "Cm/Bb", "F/A", "F/C", "F",
                ],
                "Outro": ["Eb", "Bb", "Eb", "Bb", "Eb", "Bb", "Eb", "Bb"],
            },
            {
                "Intro": ["Gm7", "C9", "F", "Bb"] * 2,
                "Verse": [
                    "Gm7", "C9", "Gm7", "C9",
                    "Eb", "Bb/D", "Cm7", "Cm7/Bb", "F/A", "F/C", "F",
                ],
                "Chorus": [
                    "Bb", "Eb", "Bb", "Eb", "Bb/D", "C9", "Eb", "Bb", "Eb",
                ],
                "Verse 2": [
                    "Gm7", "C11", "Gm7", "C11",
                    "Eb", "Bb/D", "Cm7", "Cm7/Bb", "F/A", "F/C", "F",
                ],
                "Outro": ["Eb", "Bb", "Eb", "Bb", "Eb", "Bb", "Eb", "Bb"],
            },
            advanced={
                "Intro": ["Gm9", "C13sus4", "Fadd9", "Bbmaj7"] * 2,
                "Verse": [
                    "Gm9", "C13sus4", "Gm11", "C9",
                    "Ebmaj7", "Bb/D", "Cm9", "Cm7/Bb", "F/A", "F/C", "Fmaj7",
                ],
                "Chorus": [
                    "Bbmaj7", "Ebmaj9", "Bb6", "Ebadd9",
                    "Bb/D", "C13sus4", "C9", "Ebmaj9", "Bbadd9",
                ],
                "Verse 2": [
                    "Gm9", "C11", "Gm11", "C9",
                    "Ebmaj7", "Bb/D", "Cm9", "Cm7/Bb", "F/A", "F/C", "F6",
                ],
                "Outro": ["Ebmaj9", "Bbadd9", "Eb6", "Bbmaj7", "Ebmaj9", "Bbadd9", "Ebmaj9", "Bbmaj7"],
            },
            composer="Elton John & Bernie Taupin",
            lyric_cues={
                "Intro": ["piano intro — no vocal"],
                "Verse": [
                    "She packed my bags last night pre-flight",
                    "Gm7–C9 then Eb–Bb/D–Cm–Cm/Bb–F/A–F/C–F walkdown",
                ],
                "Chorus": [
                    "And I think it's gonna be a long long time",
                    "Till touchdown brings me 'round again to find",
                    "I'm not the man they think I am at home",
                    "Oh no no no I'm a rocket man",
                    "Rocket man burnin' out his fuse up here alone",
                ],
                "Verse 2": [
                    "Mars ain't the kind of place to raise your kids",
                    "same verse shape — C11 color on second Gm–C pass",
                ],
                "Outro": ["fade — Eb and Bb alternating"],
            },
            notes=(
                "Key Bb (concert). Reference chart: verse opens Gm7–C9 twice, then "
                "Eb–Bb/D–Cm–Cm/Bb–F/A–F/C–F bass walkdown (slash chords retained). "
                "Chorus: Bb↔Eb with Bb/D–C9 tag. Advanced adds 9/11/13 colors and "
                "C13sus4→C9 while keeping all slash bass motion. Not AI-verified. "
                "**default_bpm/default_groove added 2026-12-17** (catalog audit found "
                "both missing, silently falling back to a neutral 100 BPM Pop groove); "
                "tempo-analysis sources cluster around 137 BPM, with a 91.9 reading set "
                "aside as a half-time artifact; Pop groove fits this piano-driven ballad-pop."
            ),
            chart_status="user_corrected_reference",
            default_bpm=137,
            default_groove="Pop groove",
        ),
        v(
            "In My Life",
            "The Beatles",
            "Rock",
            "A",
            {
                "Intro": ["A", "E", "A", "E"],
                "Verse 1": ["A", "E", "F#m", "A7", "D", "Dm", "A", "A"],
                "Bridge 1": ["F#m", "D", "G", "A", "F#m", "B7", "Dm", "A"],
                "Transition 1": ["A", "E"],
                "Verse 2": ["A", "E", "F#m", "A7", "D", "Dm", "A", "A"],
                "Bridge 2": ["F#m", "D", "G", "A", "F#m", "B7", "Dm", "A"],
                "Piano Solo": ["A", "E", "F#m", "A7", "D", "Dm", "A", "A"],
                "Bridge 3": ["F#m", "D", "G", "A", "F#m", "B7", "Dm", "A"],
                "Transition 2": ["A", "E"],
                "Coda": ["F#m", "B7", "Dm", "A", "A", "A"],
            },
            {
                "Intro": ["A", "E/G#", "A", "E/G#"],
                "Verse 1": ["A", "E/G#", "F#m7", "A7", "D", "Dm6", "A/E", "A"],
                "Bridge 1": ["F#m7", "D", "G", "A", "F#m7", "B7", "Dm", "A"],
                "Transition 1": ["A", "E/G#"],
                "Verse 2": ["A", "E/G#", "F#m7", "A7", "D", "Dm6", "A/E", "A"],
                "Bridge 2": ["F#m7", "D", "G", "A", "F#m7", "B7", "Dm", "A"],
                "Piano Solo": ["A", "E/G#", "F#m7", "A7", "D", "Dm6", "A/E", "A"],
                "Bridge 3": ["F#m7", "D", "G", "A", "F#m7", "B7", "Dm", "A"],
                "Transition 2": ["A", "E/G#"],
                "Coda": ["F#m7", "B7", "Dm", "A", "A", "A"],
            },
            composer="Lennon-McCartney",
            lyric_cues={
                "Intro": ["guitar arpeggio setup"],
                "Verse 1": ["memory list phrase"],
                "Bridge 1": ["affection reflection"],
                "Transition 1": ["intro motif, halved"],
                "Verse 2": ["memory list phrase"],
                "Bridge 2": ["affection reflection"],
                "Piano Solo": ["baroque keyboard break (verse harmony)"],
                "Bridge 3": ["affection reflection, final pass"],
                "Transition 2": ["intro motif, halved"],
                "Coda": ["last four bridge bars, then the closing A"],
            },
            notes=(
                "Beatles practice chart in A, ~102 BPM, 4/4; 62 bars in one pass "
                "(~2:26): Intro 4, Verse 8, Bridge 8, Transition 2, Verse 8, Bridge 8, "
                "Piano Solo 8 (verse harmony), Bridge 8, Transition 2, Coda 6. "
                "The bridge is F#m-D-G-A | F#m-B7-Dm-A (Dm, not E, in bar 7); "
                "verse keeps the A7-to-D and Dm6 modal-mixture color. "
                "**default_groove added 2026-12-17** (catalog audit found it missing, "
                "silently falling back to Pop groove); Ballad fits this reflective, "
                "mid-tempo nostalgic song better than a driving rock feel."
            ),
            default_bpm=102,
            default_groove="Ballad",
            section_order=[
                "Intro", "Verse 1", "Bridge 1", "Transition 1", "Verse 2", "Bridge 2",
                "Piano Solo", "Bridge 3", "Transition 2", "Coda",
            ],
            full_form_levels=["Beginner", "Intermediate"],
        ),
        core_ref(
            "Across the Universe",
            "The Beatles",
            composer="Lennon-McCartney",
        ),
        core_ref(
            "Uptown Girl",
            "Billy Joel",
            composer="Billy Joel",
        ),
        core_ref(
            "Kiss Me",
            "Sixpence None the Richer",
            composer="Matt Slocum",
        ),
        v(
            "Girls Just Want to Have Fun",
            "Cyndi Lauper",
            "Pop",
            "F#",
            {
                "Intro": ["F#", "C#", "D#m", "B"] * 2,
                "Verse": ["F#", "C#", "D#m", "B", "F#", "C#", "D#m", "B"],
                "Pre-Chorus": ["B", "C#", "F#", "D#m", "B", "C#", "F#", "F#"],
                "Chorus": ["F#", "C#", "D#m", "B", "F#", "C#", "B", "B"],
                "Bridge": ["D#m", "B", "F#", "C#", "D#m", "B", "C#", "C#"],
                "Outro": ["F#", "C#", "D#m", "B"],
            },
            {
                "Intro": ["F#add9", "C#", "D#m7", "Badd9"] * 2,
                "Verse": ["F#add9", "C#", "D#m7", "Badd9", "F#add9", "C#", "D#m7", "Badd9"],
                "Pre-Chorus": ["Badd9", "C#", "F#/A#", "D#m7", "Badd9", "C#", "F#add9", "F#add9"],
                "Chorus": ["F#add9", "C#", "D#m7", "Badd9", "F#add9", "C#", "Badd9", "Badd9"],
                "Bridge": ["D#m7", "Badd9", "F#add9", "C#", "D#m7", "Badd9", "C#", "C#"],
                "Outro": ["F#add9", "C#", "D#m7", "Badd9"],
            },
            composer="Robert Hazard",
            lyric_cues={"Intro": ["bright synth/guitar pickup"], "Verse": ["phone-call story setup"], "Pre-Chorus": ["parent-response lift"], "Chorus": ["big title hook"], "Bridge": ["dance-break contrast"], "Outro": ["repeat hook vamp"]},
            default_bpm=120,
            default_groove="Pop groove",
            notes=(
                "Synth-pop chart in F#; add9 colors and F#/A# slash bass keep the bright chorus lift playable. "
                "**Added 2026-12-17:** had no default_bpm/default_groove despite practice_level_verified status, so it was "
                "silently falling back to a neutral 100 BPM - too slow for this upbeat track. Two tempo-analysis sources "
                "agree on about 120 BPM; stored as 120 with a Pop groove."
            ),
        ),
        v(
            "Every Breath You Take",
            "The Police",
            "Rock",
            "Ab",
            {
                "Intro / Verse Arpeggio": ["Ab", "Ab", "Fm", "Fm", "Db", "Eb", "Ab", "Ab"],
                "Pre-Chorus": ["Db", "Db", "Ab", "Ab", "Bb", "Bb", "Eb", "Eb"],
                "Chorus": ["Ab", "Fm", "Db", "Eb", "Ab", "Ab"],
                "Bridge": ["Gb", "Gb", "Ab", "Ab", "Gb", "Gb", "Eb", "Eb"],
                "Outro Vamp": ["Ab", "Fm", "Db", "Eb"],
            },
            {
                "Intro / Verse Arpeggio": ["Abadd9", "Abadd9", "Fmadd9", "Fmadd9", "Dbadd9", "Ebadd9", "Abadd9", "Abadd9"],
                "Pre-Chorus": ["Dbadd9", "Dbadd9", "Abadd9", "Abadd9", "Bbadd9", "Bbadd9", "Ebadd9", "Ebadd9"],
                "Chorus": ["Abadd9", "Fmadd9", "Dbadd9", "Ebadd9", "Abadd9", "Abadd9"],
                "Bridge": ["Gbadd9", "Gbadd9", "Abadd9", "Abadd9", "Gbadd9", "Gbadd9", "Ebadd9", "Ebadd9"],
                "Outro Vamp": ["Abadd9", "Fmadd9", "Dbadd9", "Ebadd9"],
            },
            composer="Sting",
            lyric_cues={"Intro / Verse Arpeggio": ["fingerpicked/arpeggio entry"], "Pre-Chorus": ["minor-to-major tension"], "Chorus": ["title observation hook"], "Bridge": ["darker harmonic contrast"], "Outro Vamp": ["repeat arpeggio fade"]},
            default_bpm=117,
            default_groove="Rock groove",
            notes=(
                "Arpeggio song reduced to harmonic bars; add9 colors preserve the recorded guitar texture. "
                "**Added 2026-12-17:** had no default_bpm/default_groove despite practice_level_verified status, so it was "
                "silently falling back to a neutral 100 BPM Pop groove. A tempo-analysis source gives 117.4 BPM; stored as "
                "117 with a Rock groove."
            ),
        ),
        v(
            "Careless Whisper",
            "George Michael",
            "Pop",
            "Dm",
            {
                "Sax Intro": ["Dm", "Gm", "Bb", "A"] * 2,
                "Verse": ["Dm", "Gm", "Bb", "A", "Dm", "Gm", "Bb", "A"],
                "Pre-Chorus": ["Gm", "A", "Dm", "Dm", "Gm", "A", "Dm", "A"],
                "Chorus": ["Dm", "Gm", "Bb", "A", "Dm", "Gm", "Bb", "A"],
                "Bridge": ["Bb", "C", "Dm", "Dm", "Bb", "C", "A", "A"],
                "Outro Sax": ["Dm", "Gm", "Bb", "A"],
            },
            {
                "Sax Intro": ["Dm7", "Gm7", "Bbmaj7", "A7"] * 2,
                "Verse": ["Dm7", "Gm7", "Bbmaj7", "A7", "Dm7", "Gm7", "Bbmaj7", "A7"],
                "Pre-Chorus": ["Gm7", "A7", "Dm7", "Dm7", "Gm7", "A7", "Dm7", "A7"],
                "Chorus": ["Dm7", "Gm7", "Bbmaj7", "A7", "Dm7", "Gm7", "Bbmaj7", "A7"],
                "Bridge": ["Bbmaj7", "C", "Dm7", "Dm7", "Bbmaj7", "C", "A7", "A7"],
                "Outro Sax": ["Dm7", "Gm7", "Bbmaj7", "A7"],
            },
            advanced={
                "Sax Intro": ["Dm9", "Gm9", "Bbmaj9", "A7b9"] * 2,
                "Verse": ["Dm9", "Gm9", "Bbmaj9", "A7b9", "Dm9", "Gm9", "Bbmaj9", "A7b9"],
                "Pre-Chorus": ["Gm9", "A7b9", "Dm9", "Dm9", "Gm9", "A7b9", "Dm9", "A7b9"],
                "Chorus": ["Dm9", "Gm9", "Bbmaj9", "A7b9", "Dm9", "Gm9", "Bbmaj9", "A7b9"],
                "Bridge": ["Bbmaj9", "C13sus", "Dm9", "Dm9", "Bbmaj9", "C13sus", "A7b9", "A7b9"],
                "Outro Sax": ["Dm9", "Gm9", "Bbmaj9", "A7b9"],
            },
            composer="George Michael & Andrew Ridgeley",
            lyric_cues={"Sax Intro": ["signature sax pickup"], "Verse": ["regretful low vocal"], "Pre-Chorus": ["dominant pull back to Dm"], "Chorus": ["dance-floor hook"], "Bridge": ["brief lift before sax return"], "Outro Sax": ["repeat sax color"]},
            notes=(
                "D minor pop-sax chart; keeps Bbmaj7 and A7 dominant tension for the "
                "signature loop. About 76 BPM. Also filed under **Soul** - the record is "
                "a soul-pop ballad and the sax hook is the reason saxophonists learn it. "
                "The chart itself is unchanged by that second genre membership. "
                "**Checked 2026-12-17:** no explicit default_groove is needed - genre "
                "inference (default_groove_for_song) already resolves this to Pop groove, "
                "which a prior batch-E review certified and a regression test protects; "
                "left as-is rather than overriding with a personal judgment call."
            ),
            default_bpm=76,
            additional_genres=["Soul"],
        ),
        v(
            "Take On Me",
            "a-ha",
            "Pop",
            "A",
            {
                "Synth Intro": ["A", "E/G#", "F#m", "D"] * 2,
                "Verse": ["Bm", "E", "A", "D", "C#m", "F#m", "E", "E"],
                "Pre-Chorus": ["D", "E", "F#m", "D", "D", "E", "F#m", "E"],
                "Chorus": ["A", "E/G#", "F#m", "D", "A", "E/G#", "D", "E"],
                "Bridge": ["F#m", "D", "A", "E", "F#m", "D", "E", "E"],
                "Outro": ["A", "E/G#", "F#m", "D"],
            },
            {
                "Synth Intro": ["Aadd9", "E/G#", "F#m7", "Dadd9"] * 2,
                "Verse": ["Bm7", "E", "Aadd9", "Dadd9", "C#m7", "F#m7", "E", "E"],
                "Pre-Chorus": ["Dadd9", "E", "F#m7", "Dadd9", "Dadd9", "E", "F#m7", "E"],
                "Chorus": ["Aadd9", "E/G#", "F#m7", "Dadd9", "Aadd9", "E/G#", "Dadd9", "E"],
                "Bridge": ["F#m7", "Dadd9", "Aadd9", "E", "F#m7", "Dadd9", "E", "E"],
                "Outro": ["Aadd9", "E/G#", "F#m7", "Dadd9"],
            },
            composer="Magne Furuholmen, Morten Harket & Pal Waaktaar",
            lyric_cues={"Synth Intro": ["iconic synth-riff entry"], "Verse": ["quick synth-pop verse"], "Pre-Chorus": ["rising pickup"], "Chorus": ["high title hook"], "Bridge": ["brief breakdown before return"], "Outro": ["riff tag"]},
            default_bpm=169,
            default_groove="Pop groove",
            notes=(
                "Original-key A synth-pop chart; slash bass and add9 colors support the bright keyboard riff movement. "
                "**Added 2026-12-17:** had no default_bpm/default_groove despite practice_level_verified status, so it was "
                "silently falling back to a neutral 100 BPM - far too slow for this famously driving track. Tempo-analysis "
                "sources measure 84 BPM, which is the well-known half-time reading of this song's actual 168-169 BPM pulse "
                "(the same double-time ambiguity already handled for Silhouette/The Moment); 169 is stored to match the "
                "fast, driving feel everyone knows this song by."
            ),
        ),
        v(
            "Take On Me (MTV Unplugged Version)",
            "a-ha",
            "Pop",
            "G",
            {
                "Intro": ["Am", "D/F#", "G", "C|G/B"],
                "Verse 1": ["Am", "D/F#", "Em"],
            },
            {
                "Intro": ["Am", "D/F#", "G", "C|G/B"],
                "Verse 1": ["Am", "D/F#", "Em"],
            },
            composer="Magne Furuholmen, Morten Harket & Pål Waaktaar",
            lyric_cues={"Intro": ["Acoustic unplugged — not synth-pop"]},
            notes="MTV Unplugged 2017; full chart in override.",
            default_bpm=64,
            default_groove="Ballad",
        ),
        v(
            "I Want It That Way",
            "Backstreet Boys",
            "Pop",
            "Em",
            {
                "Intro": ["Em", "C", "G"],
                "Verse 1": ["Em", "C", "G"],
            },
            {
                "Intro": ["Em", "C", "G"],
                "Verse 1": ["Em", "C", "G"],
            },
            composer="Max Martin & Andreas Carlsson",
            lyric_cues={"Intro": ["90s ballad — vocal-forward"]},
            notes="Em → F#m modulation; full chart in override.",
            default_bpm=99,
            default_groove="Ballad",
        ),
        v(
            "Baby One More Time",
            "Britney Spears",
            "Pop",
            "Cm",
            {
                "Intro": ["Cm"] * 4,
                "Verse 1": ["Cm", "G", "Eb", "Fm"],
            },
            {
                "Intro": ["Cm"] * 4,
                "Verse 1": ["Cm", "G", "Eb", "Fm"],
            },
            composer="Max Martin",
            lyric_cues={"Intro": ["C minor synth vamp — simplified practice chart"]},
            notes="C minor simplified practice form; full chart in override.",
            default_bpm=93,
            default_groove="Pop",
        ),
        v(
            "I Won't Say (I'm in Love)",
            "Disney · Hercules",
            "Pop",
            "C",
            {
                "Verse 1": ["C/G", "Fmaj7/G", "F6/G"],
                "Chorus 1": ["C", "G/C", "C"],
            },
            {
                "Verse 1": ["C/G", "Fmaj7/G", "F6/G"],
                "Chorus 1": ["C", "G/C", "C"],
            },
            composer="Alan Menken & David Zippel",
            lyric_cues={"Verse 1": ["Meg — Broadway storytelling"]},
            notes="Hercules Muses chart; full slashes in override.",
            default_bpm=92,
            default_groove="Ballad",
        ),
        v(
            "How Far I'll Go",
            "Disney · Moana",
            "Pop",
            "E",
            {
                "Verse 1": ["E", "F#m", "C#m", "A"],
                "Chorus A": ["E", "B", "C#m", "A"],
            },
            {
                "Verse 1": ["E", "F#m", "C#m", "A"],
                "Chorus A": ["E", "B", "C#m", "A"],
            },
            composer="Lin-Manuel Miranda & Mark Mancina",
            lyric_cues={"Verse 1": ["Moana — storytelling ballad"]},
            notes="E→F modulation; full ending descent in override.",
            default_bpm=84,
            default_groove="Ballad",
        ),
        v(
            "Billie Jean",
            "Michael Jackson",
            "Funk",
            "F#m",
            {
                "Intro": ["F#m", "G#m", "A", "G#m"] * 2,
                "Verse": [
                    "F#m", "G#m", "A", "G#m",
                    "F#m", "G#m", "A", "G#m", "Bm",
                    "Bm", "F#m", "G#m", "A", "G#m", "Bm",
                    "Bm", "F#m", "G#m", "A", "G#m",
                ],
                "Bridge": ["D", "F#m", "D", "F#m", "D", "F#m", "D", "C#"],
                "Chorus": [
                    "F#m", "G#m", "A", "G#m", "F#m", "G#m", "A", "G#m", "B5",
                    "B5", "F#m", "G#m", "A", "G#m",
                ],
                "Chorus (Extension)": ["Bm", "Bm", "F#m", "G#m", "A", "G#m"],
                "Instrumental": ["F#m", "G#m", "A", "G#m"] * 4
                + ["Bm", "Bm", "F#m", "G#m", "A", "G#m"],
                "Outro": ["F#m", "G#m", "A", "G#m"] * 2,
            },
            {
                "Intro": ["F#m7", "G#m7", "A", "G#m7"] * 2,
                "Verse": [
                    "F#m7", "G#m7", "A", "G#m7",
                    "F#m7", "G#m7", "A", "G#m7", "Bm7",
                    "Bm7", "F#m7", "G#m7", "A", "G#m7", "Bm7",
                    "Bm7", "F#m7", "G#m7", "A", "G#m7",
                ],
                "Bridge": ["D", "F#m7", "D", "F#m7", "D", "F#m7", "D", "C#7"],
                "Chorus": [
                    "F#m7", "G#m7", "A", "G#m7", "F#m7", "G#m7", "A", "G#m7", "B5",
                    "B5", "F#m7", "G#m7", "A", "G#m7",
                ],
                "Chorus (Extension)": ["Bm7", "Bm7", "F#m7", "G#m7", "A", "G#m7"],
                "Instrumental": ["F#m7", "G#m7", "A", "G#m7"] * 4
                + ["Bm7", "Bm7", "F#m7", "G#m7", "A", "G#m7"],
                "Outro": ["F#m7", "G#m7", "A", "G#m7"] * 2,
            },
            advanced={
                "Intro": ["F#m9", "G#m7", "Amaj7", "G#m7"] * 2,
                "Verse": [
                    "F#m9", "G#m7", "Amaj7", "G#m7",
                    "F#m9", "G#m7", "Amaj7", "G#m7", "Bm9",
                    "Bm9", "F#m9", "G#m7", "Amaj7", "G#m7", "Bm9",
                    "Bm9", "F#m9", "G#m7", "A6", "G#m7",
                ],
                "Bridge": ["Dmaj9", "F#m9", "D6", "F#m9", "Dmaj7", "F#m9", "Dmaj9", "C#9"],
                "Chorus": [
                    "F#m9", "G#m7", "Amaj7", "G#m7", "F#m9", "G#m7", "A6", "G#m7", "B5",
                    "B5", "F#m9", "G#m7", "Amaj7", "G#m7",
                ],
                "Chorus (Extension)": ["Bm9", "Bm11", "F#m9", "G#m7", "Amaj7", "G#m7"],
                "Instrumental": ["F#m9", "G#m7", "Amaj7", "G#m7"] * 4
                + ["Bm9", "Bm9", "F#m9", "G#m7", "Amaj7", "G#m7"],
                "Outro": ["F#m9", "G#m7", "Amaj7", "G#m7"] * 2,
            },
            composer="Michael Jackson",
            lyric_cues={
                "Intro": ["bass riff — ||: F#m G#m | A G#m :|| groove (no vocal)"],
                "Verse": [
                    "She was more like a beauty queen from a movie scene",
                    "verse cells: F#m G#m | A G#m, then Bm turns — not a flat F#m loop",
                ],
                "Bridge": [
                    "People always told me be careful of what you do",
                    "||: D | F#m :|| then D | C#7",
                ],
                "Chorus": [
                    "Billie Jean is not my lover",
                    "F#m G#m | A G#m … B5 power — She's just a girl who claims that I am the one",
                ],
                "Chorus (Extension)": ["Bm | Bm | F#m G#m | A G#m — later chorus tag"],
                "Instrumental": [
                    "dance break — F#m G#m | A G#m ×4, then Bm | Bm | F#m G#m | A G#m",
                ],
                "Outro": ["fade on main groove vamp"],
            },
            notes=(
                "Key F#m; 4/4 groove — one chord = one bar. F#m→G#m→A→G#m vamp is the "
                "core feel. Verse uses phased Bm bars; chorus adds B5. Advanced uses "
                "F#m9/G#m7/Amaj7/Bm9 colors without changing the tight loop. Not AI-verified. "
                "Tempo ~117 BPM: that is the figure the tempo listings agree on (118 and 125 "
                "are outliers), and Musicnotes prints the original published key as F# minor. "
                "The chart is a rehearsal skeleton — Advanced is 86 bars, about 2:56 at 117, "
                "against a 4:54 recording — so the form is shorter than the record and is "
                "left as it stands, because the chords are user-corrected. "
                "**default_groove added 2026-12-17** (catalog audit found it missing, "
                "silently falling back to Pop groove for this song's iconic bassline funk "
                "feel); Funk groove is the clear fit."
            ),
            default_bpm=117,
            default_groove="Funk groove",
            chart_status="user_corrected_reference",
        ),
        v(
            "Heal The World",
            "Michael Jackson",
            "Pop",
            "A",
            {
                "Intro": ["A", "Bm7", "C#m7", "Bm7"],
                "Verse 1": ["A", "Bm7", "C#m7", "D/E"] * 3,
            },
            {
                "Intro": ["A", "Bm7", "C#m7", "Bm7"],
                "Verse 1": ["A", "Bm7", "C#m7", "D/E"] * 3,
            },
            composer="Michael Jackson",
            lyric_cues={"Intro": ["inspirational ballad — full chart in override"]},
            notes="A major humanitarian anthem; full form with modulations in chart override.",
            default_bpm=80,
            default_groove="Ballad",
        ),
        v(
            "Beat It",
            "Michael Jackson",
            "Rock",
            "Ebm",
            {
                "Intro": ["Ebm", "Ebm", "Db", "Ebm", "Db", "Ebm", "Db", "Ebm"],
                "Verse": ["Ebm", "Db", "Ebm", "Db", "B", "Db", "Ebm", "Db"],
                "Chorus": ["Ebm", "Db"] * 8,
            },
            {
                "Intro": ["Ebm", "Ebm", "Db", "Ebm", "Db", "Ebm", "Db", "Ebm"],
                "Verse": ["Ebm", "Db", "Ebm", "Db", "B", "Db", "Ebm", "Db"],
                "Chorus": ["Ebm", "Db"] * 8,
            },
            composer="Michael Jackson",
            lyric_cues={"Intro": ["groove-driven — full chart in override"]},
            notes="Ebm pop-rock groove chart; full form in chart override.",
            default_bpm=139,
            default_groove="Rock groove",
        ),
        v(
            "Complicated",
            "Avril Lavigne",
            "Pop",
            "Dm",
            {
                "Intro": ["Dm", "Bb", "F", "C"],
                "Verse 1": ["F", "Dm", "Bb", "C"],
            },
            {
                "Intro": ["Dm", "Bb", "F", "C"],
                "Verse 1": ["F", "Dm", "Bb", "C"],
            },
            composer="Avril Lavigne · The Matrix",
            lyric_cues={"Intro": ["Dm · Bb · F · C pop-rock hook"]},
            notes="D minor hook progression; full form with Gm chorus color in override.",
            chart_status=status,
            default_bpm=78,
            default_groove="Pop groove",
        ),
        v(
            "Breakaway",
            "Kelly Clarkson",
            "Pop",
            "C",
            {
                "Intro": ["Am", "G", "C", "F"],
                "Verse 1": ["Am", "G", "C", "F"],
            },
            {
                "Intro": ["Am", "G", "C", "F"],
                "Verse 1": ["Am", "G", "C", "F"],
            },
            composer="Avril Lavigne · Kara DioGuardi · Matthew Gerrard",
            lyric_cues={"Intro": ["Am · G · C · F inspirational pickup"]},
            notes="C major pop ballad; full form with D builds in override.",
            chart_status=status,
            default_bpm=160,
            default_groove="Ballad",
        ),
        v(
            "Why Georgia",
            "John Mayer",
            "Pop",
            "G",
            {
                "Intro": ["Gsus2", "D", "Dsus", "D"],
                "Verse 1": ["Gsus2", "D", "Dsus", "D"],
            },
            {
                "Intro": ["Gsus2", "D", "Dsus", "D"],
                "Verse 1": ["Gsus2", "D", "Dsus", "D"],
            },
            composer="John Mayer",
            lyric_cues={"Intro": ["Gsus2 · D · Dsus · D fingerpick riff"]},
            notes="G major Mayer acoustic showcase; full form in chart override.",
            chart_status=status,
            default_bpm=84,
            default_groove="Ballad",
        ),
        v(
            "Daughters",
            "John Mayer",
            "Pop",
            "D",
            {
                "Intro": ["Bm7", "Em7", "A7sus4", "D"],
                "Verse 1": ["Bm7", "Em7", "A7sus4", "D"],
            },
            {
                "Intro": ["Bm7", "Em7", "A7sus4", "D", "Bm7", "Em7", "A7sus4", "D"],
                "Verse 1": ["Bm7", "Em7", "A7sus4", "D"] * 4,
            },
            composer="John Mayer",
            lyric_cues={"Intro": ["Bm7 · Em7 · A7sus4 · D fingerpicked intro"]},
            notes=(
                "D major Mayer acoustic ballad; preserve Bm7, Em7, A7sus4, D9, "
                "Gm/D, Dmaj7, Dsus2, D/F#, Gm11, E7 — full form in chart override."
            ),
            chart_status=status,
            default_bpm=125,
            default_groove="Ballad",
        ),
        v(
            "Love Story",
            "Taylor Swift",
            "Country",
            "C",
            {
                "Intro": ["C", "G", "Am", "F"],
                "Verse 1": ["C", "F", "Am", "F"],
            },
            {
                "Intro": ["C", "G", "Am", "F"],
                "Verse 1": ["C", "F", "Am", "F"],
            },
            composer="Taylor Swift",
            lyric_cues={"Intro": ["C · G · Am · F storybook pickup"]},
            notes="C-shape chart (capo 2 = D concert); full form with key change in override.",
            chart_status=status,
            default_bpm=119,
            default_groove="Ballad",
        ),
        v(
            "Marry You",
            "Bruno Mars",
            "Pop",
            "F",
            {"Intro": ["F", "F", "Gm", "Gm", "Bb", "Bb", "F", "F"]},
            {"Intro": ["F", "F", "Gm", "Gm", "Bb", "Bb", "F", "F"]},
            composer="Bruno Mars",
            notes="F-major doo-wop pop — full 16-bar sections in chart override.",
            chart_status=status,
            default_bpm=144,
            default_groove="Pop",
        ),
        v(
            "Man in the Mirror",
            "Michael Jackson",
            "Pop",
            "G",
            {"Intro": ["G", "D/F#", "Em7", "D/F#", "Csus2", "Csus2"]},
            {"Intro": ["G", "D/F#", "Em7", "D/F#", "Csus2", "Csus2"]},
            composer="Michael Jackson",
            notes="Gospel-pop soul ballad — full form in chart override.",
            chart_status=status,
            default_bpm=100,
            default_groove="Gospel Pop",
        ),
        v(
            "You Belong With Me",
            "Taylor Swift",
            "Pop",
            "F#",
            {"Verse 1": ["F#", "C#", "G#m", "B"]},
            {"Verse 1": ["F#", "C#", "G#m", "B"]},
            composer="Taylor Swift",
            notes="Country-pop in F# — 130 BPM; full form in chart override.",
            chart_status=status,
            default_bpm=130,
            default_groove="Country Pop",
        ),
        v(
            "Imagine",
            "John Lennon",
            "Rock",
            "C",
            {
                "Intro": ["C", "Cmaj7", "F"],
                "Verse 1": ["C", "Cmaj7", "F"],
            },
            {
                "Intro": ["C", "Cmaj7", "F"],
                "Verse 1": ["C", "Cmaj7", "F"],
            },
            composer="John Lennon",
            lyric_cues={"Intro": ["C · Cmaj7 · F piano pickup"]},
            notes="C major piano ballad; full form with slash-bridge in override.",
            chart_status=status,
            default_bpm=76,
            default_groove="Ballad",
        ),
        v(
            "Wonderwall",
            "Oasis",
            "Rock",
            "F#m",
            {
                "Intro": ["F#m7", "A", "Esus4", "B7sus4"],
                "Verse 1": ["F#m7", "A", "Esus4", "B7sus4"],
            },
            {
                "Intro": ["F#m7", "A", "Esus4", "B7sus4"],
                "Verse 1": ["F#m7", "A", "Esus4", "B7sus4"],
            },
            composer="Noel Gallagher",
            lyric_cues={"Intro": ["F#m7 · A · Esus4 · B7sus4 britpop vamp"]},
            notes="F#m concert (Em shapes with capo 2); full form in override.",
            chart_status=status,
            default_bpm=88,
            default_groove="Pop groove",
        ),
        v(
            "You've Got a Friend in Me",
            "Randy Newman",
            "Jazz",
            "C",
            {
                "Intro": ["C", "E7", "Am", "C7", "F", "F#dim7", "C/G", "G7"],
                "Verse": ["C", "E7", "Am", "C7", "F", "F#dim7", "C/G", "A7"],
                "Chorus": ["Dm", "G7", "C", "A7", "Dm", "G7", "C", "G7"],
                "Bridge": ["F", "F#dim7", "C/G", "A7", "D7", "D7", "G7", "G7"],
                "Final Tag": ["C", "E7", "Am", "C7", "F", "G7", "C", "C"],
            },
            {
                "Intro": ["C6", "E7", "Am7", "C7", "F6", "F#dim7", "C/G", "G7"],
                "Verse": ["C6", "E7", "Am7", "C7", "F6", "F#dim7", "C/G", "A7"],
                "Chorus": ["Dm7", "G7", "C6", "A7", "Dm7", "G7", "C6", "G7"],
                "Bridge": ["F6", "F#dim7", "C/G", "A7", "D7", "D7", "G7", "G7"],
                "Final Tag": ["C6", "E7", "Am7", "C7", "F6", "G7", "C6", "C6"],
            },
            advanced={
                "Intro": ["Cmaj9", "E7b9", "Am9", "C13", "Fmaj9", "F#dim7", "C/G", "G13"],
                "Verse": ["Cmaj9", "E7b9", "Am9", "C13", "Fmaj9", "F#dim7", "C/G", "A7b9"],
                "Chorus": ["Dm9", "G13", "Cmaj9", "A7b9", "Dm9", "G13", "Cmaj9", "G13"],
                "Bridge": ["Fmaj9", "F#dim7", "C/G", "A7b9", "D13", "D13", "G13", "G13"],
                "Final Tag": ["Cmaj9", "E7b9", "Am9", "C13", "Fmaj9", "G13", "Cmaj9", "Cmaj9"],
            },
            composer="Randy Newman",
            lyric_cues={"Verse": ["friendly conversational entry"], "Chorus": ["loyalty hook"], "Bridge": ["ragtime-style contrast"]},
            guitar_tabs={"C": "x32010", "E7": "020100", "Am7": "x02010", "C7": "x32310", "F": "133211", "G7": "320001", "Dm7": "xx0211"},
            default_bpm=116,
            default_groove="Jazz swing",
            notes=(
                "Swing-pop/jazz practice chart with secondary dominants and diminished passing harmony retained. "
                "**Added 2026-12-17:** had no default_bpm/default_groove despite practice_level_verified status, so it was "
                "silently falling back to a neutral 100 BPM Pop groove. Sources disagree more than usual here - readings "
                "range from 96 to 116 BPM depending on recording/arrangement - so this is flagged as a practice default, "
                "not a settled fact; 116 (the published sheet-music tempo marking) is stored with a Jazz swing groove to "
                "match the ragtime-tinged bridge."
            ),
        ),
        v(
            "So Nice (Summer Samba)",
            "Marcos Valle",
            "Jazz",
            "F",
            {
                "Intro": ["F", "F", "F", "F", "F", "F", "F", "F"],
                "Verse": [
                    "F", "F", "F", "F",
                    "Bm", "E7", "Bm", "E7",
                    "Bb", "Bb", "Bb", "Bb",
                    "Bbm", "Bbm", "Bbm", "Bbm",
                ],
                "Chorus": [
                    "Am", "D7", "Gm", "C7",
                    "Em", "A7", "Dm",
                    "G7", "Gm", "C7", "C7",
                ],
                "Chorus (alternate)": [
                    "Am", "D7", "Gm", "C7",
                    "F", "Bb", "F",
                ],
            },
            {
                "Intro": ["Fmaj7", "F6", "Fmaj7", "F6", "Fmaj7", "F6", "Fmaj7", "F6"],
                "Verse": [
                    "Fmaj7", "F6", "Fmaj7", "F6",
                    "Bm7", "E9", "Bm7", "E9",
                    "Bbmaj7", "Bb6", "Bbmaj7", "Bb6",
                    "Bbm7", "Bbm6", "Bbm7", "Bbm6",
                ],
                "Chorus": [
                    "Am7", "D7b9", "Gm7", "C7b9",
                    "Em7b5", "A7#5", "Dm9",
                    "G13", "Gm7", "C#9", "C9",
                ],
                "Chorus (alternate)": [
                    "Am7", "D7b9", "Gm7", "C7b9",
                    "Fmaj7", "Bb7", "Fmaj7",
                ],
            },
            composer="Marcos Valle · Norman Gimbel",
            lyric_cues={
                "Intro": ["samba bounce on Fmaj7/F6"],
                "Verse": ["Brazilian pop-jazz verse — watch Bbm6 color"],
                "Chorus": ["full turnarounds — build energy on G13–C9"],
                "Chorus (alternate)": ["shorter ending chorus on Fmaj7"],
            },
            notes="So Nice (Summer Samba) — F major bossa/samba; alternate chorus for later form.",
            chart_status=status,
            default_bpm=135,
            default_groove="Bossa nova",
        ),
        v(
            "One Note Samba",
            "Antonio Carlos Jobim",
            "Jazz",
            "Db",
            {
                "Verse": [
                    "Dbm", "C7", "B7", "Bb7",
                    "Dbm", "C7", "B7", "Bb7",
                    "Em", "A7", "D", "Dm", "G7",
                    "Dbm", "C7", "B7", "Bb7", "A",
                ],
                "Chorus": [
                    "Dm", "G7", "C",
                    "Cm", "F7", "Bb",
                    "Bdim", "Bb7",
                ],
                "Ending / Tag": [
                    "Dbm", "C7", "B7", "Bb7",
                    "Dbm", "C7", "B7", "Bb7",
                    "Em", "A7", "D", "Dm", "G7",
                    "C6", "B7", "Bb", "A7",
                ],
            },
            {
                "Verse": [
                    "Dbm7", "C7", "B7sus4", "Bb7b5",
                    "Dbm7", "C7", "B7sus4", "Bb7b5",
                    "Em9", "A7#5", "Dmaj7", "Dm7", "G7",
                    "Dbm7", "C7", "B7sus4", "Bb7b5", "A6/9",
                ],
                "Chorus": [
                    "Dm7", "G7", "Cmaj7",
                    "Cm7", "F7", "Bbmaj7",
                    "Bdim", "Bb7b5",
                ],
                "Ending / Tag": [
                    "Dbm7", "C7", "B7sus4", "Bb7b5",
                    "Dbm7", "C7", "B7sus4", "Bb7b5",
                    "Em9", "A7#5", "Dmaj7", "Dm7", "G7",
                    "C6", "B7", "Bbmaj7", "A7",
                ],
            },
            composer="Antonio Carlos Jobim · Newton Mendonça",
            lyric_cues={
                "Verse": ["melodic focus on one pitch — hear the bass roots move"],
                "Chorus": ["modulates to C major center"],
                "Ending / Tag": ["full reprise then C6–B7–Bbmaj7–A7 tag"],
            },
            notes="One Note Samba — advanced bossa harmony; Db verse area resolving through C major chorus.",
            chart_status=status,
            default_bpm=130,
            default_groove="Bossa nova",
        ),
    ]


def _apply_requested_verified_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    requested = _requested_verified_song_records()
    requested_by_key = {(row["title"], row["artist"]): row for row in requested}
    out: list[dict[str, Any]] = []
    used: set[tuple[str, str]] = set()

    for row in records:
        key = (row["title"], row["artist"])
        if key in requested_by_key:
            out.append(requested_by_key[key])
            used.add(key)
        else:
            out.append(row)

    out.extend(row for row in requested if (row["title"], row["artist"]) not in used)
    return out


def _apply_core_chart_overrides(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    overrides = _core_chart_overrides()
    out = []
    for row in records:
        patch = overrides.get((row["title"], row["artist"]))
        if patch:
            row = {**row, **patch}
            if row.get("genre") in ["Pop", "Rock"]:
                versions = dict(row.get("chart_versions") or {})
                inter = versions.get("Intermediate") or {}
                adv = versions.get("Advanced") or {}
                # Keep explicit three-tier charts (e.g. Piano Man); only fill Advanced when missing.
                if inter and (not adv or adv == inter):
                    versions["Advanced"] = inter
                    row["chart_versions"] = versions
        out.append(row)
    return out


def _jewish_traditional_catalog_songs() -> list[dict[str, Any]]:
    """Shabbat / congregational Jewish repertoire — warm acoustic singalong."""

    def _jt(
        title: str,
        key: str,
        sections: dict[str, list[str]],
        *,
        bpm: int,
        groove: str = "Jewish ballad",
        meter: str = "4/4",
        lyric_cues: dict[str, list[str]] | None = None,
        section_order: list[str] | None = None,
        guitar_tabs: dict[str, str] | None = None,
        beginner: dict[str, list[str]] | None = None,
        advanced: dict[str, list[str]] | None = None,
        artist: str = "Traditional Jewish Sabbath Song",
        hebrew_lyrics: dict[str, str] | None = None,
        transliteration: dict[str, str] | None = None,
        repertoire_tags: list[str] | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        inter = sections
        beg = beginner or sections
        adv = advanced or sections
        tags = repertoire_tags or [
            "Jewish",
            "Shabbat",
            "Hebrew",
            "Traditional",
            "Congregational",
        ]
        ext = _ext(
            default_bpm=bpm,
            default_groove=groove,
            time_signature=meter,
            arrangement_notes=notes
            or (
                f"{title}: Jewish Traditional Shabbat chart; Hebrew + transliteration "
                "supported; congregational acoustic backing."
            ),
            repertoire_tags=tags,
            hebrew_lyrics=hebrew_lyrics,
            transliteration=transliteration,
            jewish_traditional=True,
            backing_character="jewish_traditional_congregational",
        )
        row = _s(
            title,
            artist,
            "Jewish",
            key,
            inter,
            lyric_cues=lyric_cues or {},
            guitar_tabs=guitar_tabs or {},
            chart_status="practice_level_verified",
            chart_versions=_levels(beginner=beg, intermediate=inter, advanced=adv),
            extensions=ext,
        )
        row["section_order"] = section_order or list(sections.keys())
        return row

    _dm_tabs = {"Dm": "xx0231", "Gm": "355333", "A": "x02220", "F": "133211", "C": "x32010"}

    return [
        _jt(
            "Shalom Aleichem",
            "Dm",
            {
                "Verse 1": ["Dm", "A", "Dm", "A"],
                "Verse 2": ["Dm", "A", "Dm", "A"],
            },
            bpm=72,
            lyric_cues={
                "Verse 1": ["Shabbat welcome — full chart in override"],
                "Verse 2": ["congregational answer phrase"],
            },
            guitar_tabs=_dm_tabs,
            notes="Full Shabbat form (Verses 1–4, instrumental, outro) in chart override.",
        ),
    ]


def _jewish_catalog_songs() -> list[dict[str, Any]]:
    """Traditional Jewish repertoire — hora/klezmer dance tunes and prayer ballads."""

    def _j(
        title: str,
        key: str,
        sections: dict[str, list[str]],
        *,
        bpm: int,
        groove: str,
        meter: str = "4/4",
        lyric_cues: dict[str, list[str]] | None = None,
        section_order: list[str] | None = None,
        guitar_tabs: dict[str, str] | None = None,
        beginner: dict[str, list[str]] | None = None,
        advanced: dict[str, list[str]] | None = None,
        composer: str | None = None,
        artist: str = "Traditional",
        full_form_levels: list[str] | None = None,
    ) -> dict[str, Any]:
        inter = sections
        beg = beginner or sections
        adv = advanced or sections
        ext = _ext(
            default_bpm=bpm,
            default_groove=groove,
            time_signature=meter,
            arrangement_notes=(
                f"{title}: practice-level Jewish folk chart; one chord cell = one bar."
            ),
            full_form_levels=full_form_levels,
        )
        row = _s(
            title,
            artist,
            "Jewish",
            key,
            inter,
            composer=composer,
            lyric_cues=lyric_cues or {},
            guitar_tabs=guitar_tabs or {},
            chart_status="practice_level_verified",
            chart_versions=_levels(beginner=beg, intermediate=inter, advanced=adv),
            extensions=ext,
        )
        row["section_order"] = section_order or list(sections.keys())
        return row

    _em_tabs = {"Em": "022000", "B7": "x21202", "C": "x32010", "G": "320003", "Am": "x02210"}
    _dm_tabs = {"Dm": "xx0231", "Gm": "355333", "A7": "x02020", "Bb": "x13331"}
    _am_tabs = {"Am": "x02210", "G": "320003", "F": "133211", "E7": "020100", "C": "x32010"}
    _d_tabs = {"D": "xx0232", "G": "320003", "A": "x02220", "Bm": "x24432"}
    _f_tabs = {"F": "133211", "Bb": "x13331", "C": "x32010", "Dm": "xx0231", "Gm": "355333"}

    _hora_8 = ["Em", "B7", "Em", "B7", "Em", "C", "B7", "Em"]
    _hora_beg = ["Em", "Em", "Em", "B7", "Em", "Em", "B7", "Em"]

    return [
        _j(
            "Hava Nagila",
            "Em",
            {
                "Hora A": list(_hora_8),
                "Hora B (lift)": list(_hora_8),
                "Outro": ["Em", "B7", "Em", "Em", "B7", "Em", "Em", "Em"],
            },
            bpm=120,
            groove="Jewish hora",
            meter="6/8",
            beginner={"Hora A": _hora_beg, "Hora B (lift)": _hora_beg, "Outro": _hora_beg},
            advanced={
                "Hora A": ["Em", "B7", "Em7", "B7", "Em", "Cmaj7", "B7", "Em"],
                "Hora B (lift)": ["Em", "B7", "Em7", "B7", "Em", "Cmaj7", "B7", "Em"],
                "Outro": ["Em", "B7", "Em7", "Em", "B7", "Em", "Em", "Em"],
            },
            lyric_cues={
                "Hora A": ["hora circle entrance", "build the dance pulse"],
                "Hora B (lift)": ["acceleration — brighter energy", "hands up on the lift"],
                "Outro": ["final hora pass", "hold the last Em"],
            },
            guitar_tabs=_em_tabs,
            section_order=["Hora A", "Hora B (lift)", "Outro"],
        ),
        _j(
            "Hevenu Shalom Aleichem",
            "Dm",
            {
                "Melody A": ["Dm", "Gm", "A7", "Dm", "Bb", "A7", "Dm", "Dm"],
                "Melody B": ["Dm", "Gm", "A7", "Dm", "Bb", "A7", "Dm", "Dm"],
            },
            bpm=72,
            groove="Jewish ballad",
            lyric_cues={
                "Melody A": ["gentle welcome phrase", "soft consonants on A7"],
                "Melody B": ["repeat with warmth", "let the final Dm ring"],
            },
            guitar_tabs=_dm_tabs,
            beginner={
                "Melody A": ["Dm", "Dm", "A7", "Dm", "Bb", "A7", "Dm", "Dm"],
                "Melody B": ["Dm", "Dm", "A7", "Dm", "Bb", "A7", "Dm", "Dm"],
            },
        ),
        _j(
            "Oseh Shalom",
            "Am",
            {
                "Prayer": ["Am", "G", "F", "E7", "Am", "G", "F", "E7"],
                "Refrain": ["Am", "G", "F", "E7", "Am", "G", "F", "E7"],
            },
            bpm=80,
            groove="Jewish ballad",
            lyric_cues={
                "Prayer": ["calm prayer tone", "smooth vowels through E7"],
                "Refrain": ["peace refrain lift", "sustain on the final Am"],
            },
            guitar_tabs=_am_tabs,
            beginner={
                "Prayer": ["Am", "Am", "F", "E7", "Am", "Am", "F", "E7"],
                "Refrain": ["Am", "Am", "F", "E7", "Am", "Am", "F", "E7"],
            },
        ),
        _j(
            "Am Yisrael Chai",
            "Am",
            {
                "Chorus": ["Am", "F", "G", "Am", "C", "G", "Am", "Am"],
                "Refrain": ["Am", "F", "G", "Am", "C", "G", "Am", "Am"],
            },
            bpm=118,
            groove="Klezmer groove",
            lyric_cues={
                "Chorus": ["anthem entrance — strong downbeat", "build through G to Am"],
                "Refrain": ["repeat with more energy", "celebratory lift on final Am"],
            },
            guitar_tabs={**_am_tabs, "F": "133211"},
            beginner={
                "Chorus": ["Am", "Am", "G", "Am", "C", "G", "Am", "Am"],
                "Refrain": ["Am", "Am", "G", "Am", "C", "G", "Am", "Am"],
            },
        ),
        _j(
            "Siman Tov U'Mazal Tov",
            "D",
            {
                "Hora A": ["D", "G", "A", "D", "D", "G", "A", "D"],
                "Hora B": ["D", "G", "A", "D", "D", "G", "A", "D"],
            },
            bpm=130,
            groove="Jewish hora",
            meter="6/8",
            lyric_cues={
                "Hora A": ["wedding hora — bright pulse", "short punchy chord changes"],
                "Hora B": ["repeat with more drive", "keep the triple lilt steady"],
            },
            guitar_tabs=_d_tabs,
            beginner={
                "Hora A": ["D", "D", "A", "D", "D", "D", "A", "D"],
                "Hora B": ["D", "D", "A", "D", "D", "D", "A", "D"],
            },
        ),
        _j(
            "Yerushalayim Shel Zahav",
            "Am",
            {
                "Verse 1": ["Am", "Em", "Am", "Em", "F", "C", "G", "Am"],
                "Verse 2": ["Am", "Em", "Am", "Em", "F", "C", "G", "Am"],
                "Bridge": ["F", "C", "G", "Am", "F", "C", "G", "Am"],
            },
            bpm=76,
            groove="Jewish ballad",
            composer="Naomi Shemer",
            lyric_cues={
                "Verse 1": ["tender opening — golden city imagery", "soft pick or arpeggio"],
                "Verse 2": ["deepen the lyric line", "gentle swell into F"],
                "Bridge": ["emotional peak", "sustain through G to Am"],
            },
            guitar_tabs={**_am_tabs, "Em": "022000"},
            beginner={
                "Verse 1": ["Am", "Am", "Am", "Em", "F", "C", "G", "Am"],
                "Verse 2": ["Am", "Am", "Am", "Em", "F", "C", "G", "Am"],
                "Bridge": ["F", "C", "G", "Am", "F", "C", "G", "Am"],
            },
            # Beginner plays all three sections; the global trim dropped the Bridge.
            full_form_levels=["Beginner"],
        ),
        _j(
            "Hinei Ma Tov",
            "D",
            {
                "Round A": ["D", "G", "A", "D", "Bm", "G", "A", "D"],
                "Round B": ["D", "G", "A", "D", "Bm", "G", "A", "D"],
            },
            bpm=88,
            groove="Klezmer groove",
            lyric_cues={
                "Round A": ["freylekh entrance", "brotherhood / unity phrase"],
                "Round B": ["repeat — keep the bounce", "clean landing on D"],
            },
            guitar_tabs=_d_tabs,
            beginner={
                "Round A": ["D", "D", "A", "D", "Bm", "G", "A", "D"],
                "Round B": ["D", "D", "A", "D", "Bm", "G", "A", "D"],
            },
        ),
        _j(
            "Adon Olam",
            "F",
            {
                "Strophe A": ["F", "Bb", "C", "F", "Dm", "Gm", "C", "F"],
                "Strophe B": ["Bb", "F", "C", "F", "Dm", "Gm", "C", "F"],
            },
            bpm=88,
            groove="Jewish ballad",
            lyric_cues={
                "Strophe A": ["stately prayer march", "clear downbeats on F and C"],
                "Strophe B": ["second strophe — steady confidence", "hold the final F"],
            },
            guitar_tabs=_f_tabs,
            beginner={
                "Strophe A": ["F", "Bb", "C", "F", "Dm", "Dm", "C", "F"],
                "Strophe B": ["Bb", "F", "C", "F", "Dm", "Dm", "C", "F"],
            },
            advanced={
                "Strophe A": ["F", "Bb", "C7", "F", "Dm7", "Gm7", "C7", "F"],
                "Strophe B": ["Bb", "F/A", "C7", "F", "Dm7", "Gm7", "C7", "F"],
            },
        ),
    ]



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
                  "4/4**, which the common listings agree on. **Ours:** the "
                  "bar-by-bar harmony, the "
                  "eight-bar riff section, the bridge, the solo chorus and all "
                  "tier colours - the larger part of this chart. No bar-lined "
                  "source was available, so the form "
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


def _soul_pop_expansion_songs() -> list[dict[str, Any]]:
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


def _jazz_blues_expansion_songs() -> list[dict[str, Any]]:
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
            # Bar 6 is the minor iv, the colour this tune is known for. An
            # earlier version wrote a plain Eb here, which turned the minor iv
            # major at the Beginner tier - caught by
            # test_beginner_never_turns_minor_into_major.
            beginner=["Bb", "Eb", "Bb", "Bb", "Eb", "Ebm", "Bb", "G", "Cm", "F", "Bb", "F"],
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


def _jazz_standards_expansion_songs() -> list[dict[str, Any]]:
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
                  "A1": ["Ab", "F7", "Bb7", "Bb7", "Bbm", "Eb7", "Ab", "Ab7"],
                  "B": ["Db", "Gb7", "Ab", "F7", "Bb7", "Bb7", "Bbm", "Eb7"],
                  "A2": ["Ab", "F7", "Bb7", "Bb7", "Gm", "C7", "Fm", "C7"],
                  "C": ["Fm", "C7", "Fm", "Bdim", "F7", "Eb7", "Ab", "Eb7"],
                  "Solo": [
                      "Ab", "F7", "Bb7", "Bb7", "Bbm", "Eb7", "Ab", "Ab7",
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
          chart_status="sourced_harmony_verified_timing",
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
                  "**Sourced and high confidence, cross-verified 2026-12-17 "
                  "against two independent published sources (Wikipedia's "
                  "article on the composition, citing Owens 1996, and "
                  "standardrepertoire.com), which agree with each other and "
                  "with this chart:** **24 bars in AAB form (8+8+8)**, **4/4**, "
                  "composed in **F minor**, in a **bossa nova** style over a "
                  "bass ostinato, and built on a very small chord vocabulary - "
                  "both sources give just **Fm, Eb, Db and C** (Wikipedia "
                  "specifies these as ninth chords: Fm9-Eb9-Db9-C9), which is "
                  "exactly the vocabulary used here. **Ours:** the bar-by-bar "
                  "placement, in particular the eight-bar B section, which "
                  "stretches the same descent rather than introducing new "
                  "harmony; the 24-bar solo chorus; the tier colours; and the "
                  "practice tempo of **140 BPM**, chosen inside the 138-145 "
                  "range the listings cluster in (neither source states a "
                  "tempo). **Not reproduced, confirmed from Wikipedia:** the "
                  "second-chorus reharmonisation in fourths that the recording "
                  "introduces starting at bar 25 of the solo chorus; a rhythm-"
                  "section break at measure 6 of every section; and the melody. "
                  "Filed under **Jazz and Latin** - the first record in the "
                  "catalog to carry the Latin genre."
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


def _latin_expansion_songs() -> list[dict[str, Any]]:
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
                  "Outro": ["A7b9", "A7b13", "Dm9", "Dm6"],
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
                  "groove ships, and it will not fix itself. It is a **stand-in**. "
                  "**Why not the label 'Samba':** that is a real groove "
                  "behind the MUSIC_LATIN_GROOVES switch and would become a "
                  "Brazilian samba, which is further from a cha-cha than bossa "
                  "nova is. **Note the key coincidence:** this and Besame Mucho are "
                  "both in D minor because the sources say so, not because they "
                  "were made to match. No melody or lyric is reproduced."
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
        ),
    ]


def _reggae_rock_expansion_songs() -> list[dict[str, Any]]:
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
                  "Outro": ["Bb6", "Ebmaj9", "F13", "Bb6"],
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
        ),
        _s("Rude", "MAGIC!", "Reggae", "Db", {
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


def curated_song_records() -> list[dict[str, Any]]:
    records = [
        # --- John Mayer / Pop foundations ---
        _s(
            "Say",
            "John Mayer",
            "Pop",
            "Bb",
            {
                "Intro": ["Bb", "Eb", "Gm", "F"],
                "Verse 1": ["Bb", "Eb", "Gm", "F"] * 4,
                "Chorus 1": ["Bb", "Eb", "Gm", "F"] * 4,
                "Turnaround 1": ["Bb", "Eb", "Gm", "F"],
                "Verse 2": ["Bb", "Eb", "Gm", "F"] * 4,
                "Chorus 2": ["Bb", "Eb", "Gm", "F"] * 4,
                "Bridge": ["Cm", "Eb", "F", "Cm", "Eb", "F", "Eb", "F"],
                "Final Chorus": ["Gm", "Bb", "Eb7", "Eb7", "Gm", "Bb", "Eb7", "Eb7"],
            },
            guitar_tabs={
                "Bb": "x13331",
                "Eb": "x68886",
                "Gm": "355333",
                "F": "133211",
                "Cm": "x35543",
                "Eb7": "x68686",
            },
            chart_status="practice_level_verified",
            section_order=[
                "Intro",
                "Verse 1",
                "Chorus 1",
                "Turnaround 1",
                "Verse 2",
                "Chorus 2",
                "Turnaround 2",
                "Bridge",
                "Turnaround 3",
                "Verse 3",
                "Final Chorus",
            ],
            extensions=_ext(default_bpm=82, default_groove="Ballad", time_signature="4/4"),
        ),
        _s("Gravity", "John Mayer", "Pop", "G", {
            "Intro / Verse Groove": ["G", "C/G", "G", "C/G"],
            "Verse": ["G", "C/G", "G", "C/G", "G", "C/G", "G", "C/G"],
            "Chorus / Lift": ["Em7", "Cadd9", "G/D", "D", "Em7", "Cadd9", "G", "D"],
            "Solo Section": ["G7", "C7", "G7", "G7", "C7", "C7", "G7", "D7"],
            "Outro Vamp": ["G", "C/G", "G", "C/G"],
        }, guitar_tabs={"G": "320003", "C": "x32010", "Em": "022000", "D": "xx0232", "G7": "320001", "C7": "x32310", "D7": "xx0212"}),
        _s("Waiting on the World to Change", "John Mayer", "Pop", "D", {
            "Verse 1": ["D", "Bm", "G", "D", "A", "Bm", "G", "D"] * 4,
            "Chorus": ["D", "Bm", "G", "D", "A", "Bm", "G", "D", "D", "Em", "Bm", "Em7", "A", "Bm", "G", "D"],
            "Verse 2": ["D", "Bm", "G", "D", "A", "Bm", "G", "D"] * 4,
            "Bridge": ["Dm7"] * 4 + ["D", "Bm", "G", "D", "A", "Bm", "G", "D"],
            "Final Chorus": ["D", "Bm", "G", "D", "A", "Bm", "G", "D", "D", "Em", "Bm", "Em7", "A", "Bm", "G", "D"],
        }),
        _s("Daughters", "John Mayer", "Pop", "D", {
            "Intro": ["Bm7", "Em7", "A7sus4", "D"],
            "Verse 1": ["Bm7", "Em7", "A7sus4", "D"],
        }),
        _s("Slow Dancing in a Burning Room", "John Mayer", "Pop", "C#m", {
            "Verse": ["C#m", "A", "E", "B"],
            "Chorus": ["A", "E", "B", "C#m"],
            "Solo": ["C#m", "A", "E", "B"],
        }, extensions=_ext(
            default_bpm=67,
            default_groove="Ballad",
            arrangement_notes=(
                "default_bpm/default_groove added 2026-12-17 (catalog audit found both "
                "missing, silently falling back to a neutral 100 BPM Pop groove). Sources "
                "disagree sharply here: two tools give 134 BPM (one claims a 5/4 meter, "
                "which does not match this chart's 4/4 and is not trusted), while another "
                "gives 80 as an 'unhurried mid-tempo' read. This is a slow, dragging "
                "blues-rock ballad by ear and by title; 67 (roughly half of 134, treating "
                "134 as a double-time count) is used as a practice default, not a "
                "verified source figure."
            ),
        )),

        # --- Ed Sheeran ---
        _s(
            "Perfect",
            "Ed Sheeran",
            "Pop",
            "G",
            {
                "Intro": ["G", "D/F#", "Em7", "D", "Cadd9", "D", "G"],
                "Verse 1": ["G", "G", "Em7", "Em7", "Cadd9", "Cadd9", "D/F#", "D/F#"] * 2,
                "Verse 2": ["G", "G", "Em7", "Em7", "Cadd9", "Cadd9", "D/F#", "D/F#"] * 2,
                "Chorus 1": ["Em7", "Cadd9", "G", "D/F#"] * 2,
                "Verse 3": ["G", "G", "Em7", "Em7", "Cadd9", "Cadd9", "D/F#", "D/F#"] * 2,
                "Verse 4": ["G", "G", "Em7", "Em7", "Cadd9", "Cadd9", "D/F#", "D/F#"] * 2,
                "Chorus 2": ["Em7", "Cadd9", "G", "D/F#"] * 2,
                "Chorus 3": ["Em7", "Cadd9", "G", "D/F#"] * 2,
                "Outro": ["G", "D/F#", "Em7", "D", "Cadd9", "D", "G"],
            },
            chart_status="practice_level_verified",
            section_order=[
                "Intro",
                "Verse 1",
                "Verse 2",
                "Chorus 1",
                "Verse 3",
                "Verse 4",
                "Chorus 2",
                "Chorus 3",
                "Outro",
            ],
        ),
        # Shape of You — Ed Sheeran. Authoritative form mirrors the
        # ``_core_chart_overrides`` entry above so Practice / Karaoke /
        # Backing all see the same per-bar structure (written one chord
        # per bar, halved by ``_shape_of_you_timing``). The bridge opens with 16 bars of ``N.C.``
        # (percussion-only breakdown) before the loop returns.
        _shape_of_you_timing(_s(
            "Shape of You",
            "Ed Sheeran",
            "Pop",
            "Bm",
            {
                # Verse 1 — main loop x4 (16 bars).
                "Verse 1": ["Bm", "Em", "G", "A"] * 4,
                # Pre-Chorus 1 — main loop x4 (16 bars), holds A into the chorus.
                "Pre-Chorus 1": ["Bm", "Em", "G", "A"] * 4,
                # Chorus 1 — main loop x8 (32 bars).
                "Chorus 1": ["Bm", "Em", "G", "A"] * 8,
                # Verse 2 — same shape as Verse 1.
                "Verse 2": ["Bm", "Em", "G", "A"] * 4,
                # Pre-Chorus 2 — same shape as Pre-Chorus 1.
                "Pre-Chorus 2": ["Bm", "Em", "G", "A"] * 4,
                # Chorus 2 — same shape as Chorus 1.
                "Chorus 2": ["Bm", "Em", "G", "A"] * 8,
                # Bridge — 16 bars tacet (N.C.) breakdown, then 8 bars
                # of the main loop x2 to lift back into the final chorus.
                "Bridge": ["N.C."] * 16 + ["Bm", "Em", "G", "A"] * 2,
                # Final Chorus — same shape as the prior choruses.
                "Final Chorus": ["Bm", "Em", "G", "A"] * 8,
            },
            section_order=[
                "Verse 1",
                "Pre-Chorus 1",
                "Chorus 1",
                "Verse 2",
                "Pre-Chorus 2",
                "Chorus 2",
                "Bridge",
                "Final Chorus",
            ],
        )),
        _s(
            "Thinking Out Loud",
            "Ed Sheeran",
            "Pop",
            "D",
            {
                "Verse 1": ["D", "D/F#", "G", "A"] * 4,
                "Turnaround": ["D", "D/F#", "G", "A", "D", "D/F#", "G", "A"],
                "Pre-Chorus 1": ["Em", "A", "D", "Em", "A", "Em", "A", "Bm", "Em", "A", "D", "D/F#"],
                "Chorus 1": ["G", "A", "D", "D/F#"] * 3 + ["G", "A"],
                "Verse 2": ["D", "D/F#", "G", "A"] * 4,
                "Chorus 2": ["G", "A", "D", "D/F#"] * 3 + ["G", "A"],
                "Outro": ["Bm", "A", "G", "D/F#", "Em", "A", "D"],
            },
            extensions=_ext(
                default_bpm=75,
                default_groove="Ballad",
                time_signature="4/4",
                vocal_showcase=True,
                ed_sheeran_acoustic=True,
                repertoire_tags=[
                    "Ed Sheeran",
                    "Acoustic Pop",
                    "Wedding Song",
                    "Romantic Ballad",
                    "Karaoke Friendly",
                ],
            ),
            chart_status="practice_level_verified",
        ),
        _s("Photograph", "Ed Sheeran", "Pop", "E", {
            "Verse": ["E", "C#m", "B", "A"],
            "Chorus": ["E", "B", "C#m", "A"],
            "Bridge": ["C#m", "A", "E", "B"],
        }),
        _s("Bad Habits", "Ed Sheeran", "Pop", "Bm", {
            "Verse": ["Bm", "G", "D", "A"],
            "Pre-Chorus": ["Bm", "G", "D", "A"],
            "Chorus": ["Bm", "G", "D", "A"],
            "Bridge": ["G", "A", "Bm", "D"],
        }, extensions=_ext(
            default_bpm=126,
            default_groove="Pop groove",
            time_signature="4/4",
            arrangement_notes=(
                'Bad Habits: ~126 BPM, 4/4 (Hooktheory 126, Wikipedia citing the published sheet music 126). Chart is a rehearsal skeleton (Advanced 16 bars); the 3:51 single form is longer and its bar counts are not verified, so the form is unchanged. default_groove added 2026-12-17 (catalog audit found it missing, silently falling back to Pop groove anyway, but undocumented).'
            ),
        )),
        _s("Castle on the Hill", "Ed Sheeran", "Pop", "D", {
            "Verse": ["D", "G", "Bm", "A"],
            "Pre-Chorus": ["G", "A", "Bm", "D"],
            "Chorus": ["D", "G", "Bm", "A"],
            "Bridge": ["G", "D", "A", "Bm"],
        }, extensions=_ext(
            default_bpm=135,
            default_groove="Rock groove",
            time_signature="4/4",
            arrangement_notes=(
                'Castle on the Hill: ~135 BPM, 4/4 (Hooktheory 135, Karaoke-Version 135, Musicnotes TutorialsByHugo 135, piano-lesson site 135, klang.io 136). Chart is a rehearsal skeleton (Advanced 16 bars); the 4:21 album form is longer and its bar counts are not verified, so the form is unchanged. default_groove added 2026-12-17 (catalog audit found it missing, silently falling back to Pop groove); Rock groove matches this anthemic, driving track better.'
            ),
        )),
        _s("Shivers", "Ed Sheeran", "Pop", "Bm", {
            "Verse": ["Bm", "G", "D", "A"],
            "Pre-Chorus": ["Bm", "G", "D", "A"],
            "Chorus": ["Bm", "G", "D", "A"],
        }, extensions=_ext(
            default_bpm=141,
            default_groove="Pop groove",
            time_signature="4/4",
            arrangement_notes=(
                "Shivers: ~141 BPM, 4/4 (Hooktheory 141, Musicnotes official Ed Sheeran edition MN0241810 'fast driving beat' 141, several other Musicnotes arrangements 141). Chart is a rehearsal skeleton (Advanced 12 bars); the 3:27 single form is longer and its bar counts are not verified, so the form is unchanged. default_groove added 2026-12-17 (catalog audit found it missing, silently falling back to Pop groove anyway, but undocumented)."
            ),
        )),
        _s("The A Team", "Ed Sheeran", "Pop", "A", {
            "Verse": ["A", "E", "F#m", "D"],
            "Chorus": ["A", "E", "F#m", "D"],
            "Bridge": ["D", "A", "E", "E"],
        }, extensions=_ext(
            default_bpm=85,
            default_groove="Ballad",
            time_signature="4/4",
            arrangement_notes=(
                "The A Team: ~85-90 BPM (sources cluster there; one outlier of 168 is roughly "
                "double, a double-time reading of the same pulse). **default_bpm/"
                "default_groove added 2026-12-17** (catalog audit found both missing, "
                "silently falling back to a neutral 100 BPM Pop groove); Ballad fits this "
                "fingerstyle acoustic song better than a driving Pop groove."
            ),
        )),

        # --- Coldplay (guitar-friendly, rehearsal-level form) ---
        _s("Viva La Vida", "Coldplay", "Pop", "Ab", {
            "Placeholder": ["Ab"],
        }),
        _s("Yellow", "Coldplay", "Pop", "B", {
            "Intro": ["B", "B", "F#", "E"],
            "Verse": ["B", "F#/A#", "E", "B"],
            "Pre-Chorus": ["E", "G#m7", "F#sus4", "F#"],
            "Chorus": ["E", "B", "F#sus4", "F#", "E", "B", "F#", "E"],
            "Bridge": ["G#m7", "F#/A#", "E", "B"],
            "Outro": ["E", "B", "F#sus4", "B"],
        }, extensions=_ext(
            default_bpm=87,
            default_groove="Ballad",
            time_signature="4/4",
            arrangement_notes=(
                'Yellow: ~87 BPM, 4/4 (Hooktheory 87, Wikipedia 88, tab sites 86). Chart is a rehearsal skeleton (24/28/28 bars); the 4:29 album form is longer and its bar counts are not verified, so the form is unchanged. default_groove added 2026-12-17 (catalog audit found it missing, silently falling back to Pop groove); Ballad fits this slow-building, atmospheric track better.'
            ),
        )),
        _s("Fix You", "Coldplay", "Pop", "Eb", {
            "Intro (Organ)": ["Eb", "Gm", "Cm", "Bb"],
            "Verse": ["Eb", "Gm", "Cm", "Bb"],
            "Pre-Chorus": ["Ab", "Bb", "Gm", "Cm"],
            "Chorus": ["Ab", "Eb", "Bb", "Cm"],
            "Bridge (Build)": ["Ab", "Eb", "Bb", "Cm"],
            "Outro / Resolution": ["Ab", "Eb", "Bb", "Eb"],
        }, extensions=_ext(
            default_groove="Ballad",
            default_bpm=69,
            time_signature="4/4",
            arrangement_notes=(
                "Fix You: ~69 BPM, 4/4 (quarter-note pulse; the 138 some analyzers print is the "
                "double-time count of the same slow ballad). Chart is a rehearsal skeleton "
                "(24 bars); the 4:54 album form is longer and its bar counts are not yet "
                "verified, so the form is intentionally unchanged."
            ),
        )),
        # Every chart field below is replaced by _scientist_chart_pack() via
        # _core_chart_overrides(); this placeholder only exists so the override
        # has a (title, artist) row to patch. It used to carry a second, full
        # copy of the chart in the capo-3 D shapes, which would now contradict
        # the F-major pack, so it is reduced to a stub like the other packs.
        _s("The Scientist", "Coldplay", "Pop", "F", {
            "Placeholder": ["F"],
        }),
        _s("Clocks", "Coldplay", "Pop", "Eb", {
            "Intro / Piano Riff": ["Eb", "Bbm", "Fm", "Fm"],
            "Verse (Riff)": ["Eb", "Bbm", "Fm", "Fm"],
            "Chorus": ["Ab", "Eb", "Bbm", "Fm"],
            "Bridge": ["Db", "Ab", "Eb", "Bbm"],
            "Solo / Outro Riff": ["Eb", "Bbm", "Fm", "Fm"],
        }, extensions=_ext(
            default_bpm=131,
            default_groove="Rock groove",
            time_signature="4/4",
            arrangement_notes=(
                'Clocks: ~131 BPM, 4/4 (Hooktheory 131, songbpm 131, Waterloo audio-feature DB 131.0). Chart is a rehearsal skeleton (12/16/20 bars); the 5:07 album form is longer and its bar counts are not verified, so the form is unchanged. default_groove added 2026-12-17 (catalog audit found it missing, silently falling back to Pop groove); Rock groove matches this driving piano-rock anthem better.'
            ),
        )),
        _s("A Sky Full of Stars", "Coldplay", "Pop", "F", {
            "Intro": ["F", "Am", "Dm", "Bb"],
            "Verse": ["F", "Am", "Dm", "Bb"],
            "Pre-Chorus": ["Bb", "C", "Dm", "Am"],
            "Chorus": ["F", "Am", "Dm", "Bb"],
            "Bridge": ["Bb", "C", "Dm", "F"],
            "Outro": ["F", "Am", "Dm", "Bb"],
        }, extensions=_ext(
            default_bpm=125,
            default_groove="Pop groove",
            time_signature="4/4",
            arrangement_notes=(
                "A Sky Full of Stars: ~125 BPM, 4/4 (most tempo-analysis sources agree; one "
                "outlier gives 123). **default_bpm/default_groove added 2026-12-17** (catalog "
                "audit found both missing, silently falling back to a neutral 100 BPM Pop "
                "groove); Pop groove is the closest fit for this euphoric dance-pop anthem "
                "(the engine has no dedicated EDM/four-on-the-floor groove)."
            ),
        )),
        _s("Paradise", "Coldplay", "Pop", "F", {
            "Intro (Synth Theme)": ["F", "Gm", "Bb", "Dm"],
            "Verse": ["F", "Gm", "Bb", "Dm"],
            "Pre-Chorus": ["Gm", "Bb", "F", "C"],
            "Chorus": ["Bb", "F", "C", "Dm"],
            "Bridge": ["Gm", "Bb", "F", "C"],
            "Outro": ["Bb", "F", "C", "Dm"],
        }, extensions=_ext(
            default_bpm=140,
            default_groove="Rock groove",
            time_signature="4/4",
            arrangement_notes=(
                'Paradise: ~140 BPM, 4/4 (Hooktheory 140, UBC audio-feature DB 139.7). Chart is a rehearsal skeleton (20/24/24 bars); the 4:37 album form is longer and its bar counts are not verified, so the form is unchanged. default_groove added 2026-12-17 (catalog audit found it missing, silently falling back to Pop groove); Rock groove matches this anthemic, epic pop-rock track better.'
            ),
        )),

        # --- Billy Joel (composer = self where applicable) ---
        _s(
            "Piano Man",
            "Billy Joel",
            "Pop",
            "C",
            {
                "Intro (Harmonica)": [
                    "C", "C/B", "Am", "C/G", "F", "C/E", "D7", "G7",
                    "C", "C/B", "Am", "C/G", "F", "C/E", "D7", "G7",
                    "C", "C/B", "Am", "C/G", "F", "G11", "C",
                    "C", "F/C", "Cmaj7", "G11",
                    "C", "F/C", "Cmaj7", "G11",
                ],
                "Verse": [
                    "C", "G/B", "F/A", "C/G", "F", "C/E", "D7", "G7",
                    "C", "G/B", "F/A", "C/G", "F", "G11", "C",
                ],
                "Verse (Memory)": [
                    "C", "C/B", "Am", "C/G", "F", "C/E", "D7", "G7",
                    "C", "Em/B", "Am", "C/G", "F", "G11", "C",
                ],
                "Verse (Extended Tag)": [
                    "C", "G/B", "F/A", "C/G", "F", "G11", "C",
                    "F/C", "Cmaj7", "G11",
                ],
                "Harmonica Interlude": [
                    "C", "Em/B", "Am", "C/G", "F", "G11", "C",
                    "C", "F/C", "Cmaj7", "G11",
                ],
                "Bridge": [
                    "Am", "Am/G", "D7/F#", "F",
                    "Am", "Am/G", "D7/F#", "D7", "G", "G/F", "C/E", "G7/D",
                ],
                "Chorus": [
                    "C", "G/B", "F/A", "C/G", "F", "C/E", "D7", "G7",
                    "C", "G/B", "F/A", "C/G", "F", "G11", "C",
                ],
                "Instrumental": [
                    "Am", "Am/G", "D7/F#", "F",
                    "Am", "Am/G", "D7/F#", "F",
                    "Am", "Am/G", "D7/F#", "D7", "G", "G/F", "C/E", "G/D",
                ],
                "Outro": [
                    "C", "G/B", "F/A", "C/G", "F", "G11", "C",
                    "C", "F/C", "Cmaj7", "G11",
                    "C", "F/C", "Cmaj7", "G11",
                    "G/F", "C/E", "G/D", "C",
                ],
            },
            composer="Billy Joel",
            chart_status="practice_needs_review",
            lyric_cues={
                "Intro (Harmonica)": [
                    "harmonica pickup (no vocal) — C C/B Am C/G; played twice, then G11 tag",
                ],
                "Verse": [
                    "It's nine o'clock on a Saturday / The regular crowd shuffles in",
                    "line 2 ends F → G11 → C (not a full D7–G turnaround)",
                ],
                "Verse (Memory)": [
                    "He says, Son, can you play me a memory — uses Am (not F/A) on bar 3",
                    "second line: Em/B Am C/G → F → G11 → C",
                ],
                "Verse (Extended Tag)": [
                    "used after verses like John at the bar — adds F/C Cmaj7 G11 tag",
                ],
                "Harmonica Interlude": [
                    "between vocal sections — often Em/B Am C/G then F/C Cmaj7 G11",
                ],
                "Bridge": [
                    "la la, di dee da / la la, di dee da, da dum",
                    "12-bar walkdown: Am → … → G7/D",
                ],
                "Chorus": [
                    "Sing us a song, you're the piano man / Sing us a song tonight",
                    "We're all in the mood for a melody … feeling alright",
                ],
                "Instrumental": [
                    "harmonica solo — bridge figure twice, then D7 G walkdown to G/D",
                ],
                "Outro": [
                    "final harmonica reprise + F/C Cmaj7 G11 tags + G/F C/E G/D → C",
                ],
            },
            extensions=_ext(
                arrangement_notes=(
                    "Key C, 3/4 waltz; one chord = one bar. Manually checked against "
                    "pianochordcharts.net (2020). Status: practice approximation — needs review. "
                    "Standard verse/chorus: 8-bar walkdown (C G/B F/A C/G F C/E D7 G) + "
                    "7-bar lyric close (… F G11 C). Memory verse swaps F/A for Am and uses Em/B."
                ),
            ),
        ),
        _s("Turn the Lights Back On", "Billy Joel", "Pop", "C", {
            "Intro": ["C", "Am7", "Fmaj7", "G"],
            "Verse": ["C", "Am7", "Fmaj7", "G", "C/E", "Am7", "Fmaj7", "G"],
            "Pre-Chorus": ["Dm7", "G", "Em7", "Am7", "Fmaj7", "G", "C", "G"],
            "Chorus": ["C", "Am7", "Fmaj7", "G", "C/E", "Am7", "Fmaj7", "G"],
            "Bridge": ["Fmaj7", "G", "Em7", "Am7", "Dm7", "G", "C", "G"],
        }, composer="Billy Joel", extensions=_ext(
            default_bpm=72,
            default_groove="Ballad",
            arrangement_notes=(
                "**default_bpm/default_groove added 2026-12-17** (catalog audit found both "
                "missing, silently falling back to a neutral 100 BPM Pop groove). The only "
                "tempo source found (a community chord-analysis site) gives 165 BPM but also "
                "mixes 6/8 and 3/4 sections, which makes that figure unreliable for this "
                "record's fixed 4/4 grid; 72/Ballad is a practice default matching this slow "
                "contemplative piano ballad's real character, not a verified source figure."
            ),
        )),
        _s(
            "Just the Way You Are",
            "Billy Joel",
            "Pop",
            "D",
            {
                "Intro": ["Gm6/D", "G/D", "Dsus4"] * 2,
                "Verse 1": ["D", "Bm6", "Gmaj7", "Bm|D7", "Gmaj7", "Gm7", "D/F#"],
                "Refrain 1": ["D", "Bm6", "Gmaj7", "Bm|D9", "Gmaj7", "Gm7", "D/F#"],
                "Bridge": ["Gmaj7", "A6", "F#m7", "B7", "Em7", "A7sus", "D", "D/C"],
                "Outro": ["D", "Bm6", "Gmaj7", "Bm|D7", "Gmaj7", "Gm", "D/F#"],
            },
            composer="Billy Joel",
            chart_status="practice_level_verified",
            section_order=[
                "Intro",
                "Verse 1",
                "Refrain 1",
                "Verse 2",
                "Refrain 2",
                "Bridge",
                "Refrain 3",
                "Sax Solo",
                "Refrain 4",
                "Outro",
                "Outro (Fade)",
            ],
            extensions=_ext(default_bpm=138, default_groove="Ballad", time_signature="4/4"),
        ),
        _s("Vienna", "Billy Joel", "Pop", "G", {
            "Intro": ["G6", "Faug", "F7", "B7sus4"],
            "Verse 1": ["Em", "G", "D", "F"],
            "Chorus 1": ["C", "D", "G", "D/F#"],
        }, composer="Billy Joel",
          extensions=_ext(
              default_bpm=126,
              default_groove="Ballad",
              piano_centric=True,
              vocal_showcase=True,
              capo_note="Capo 3 (Em-shape chart)",
              repertoire_tags=["Billy Joel", "Piano Ballad", "Vocal Showcase"],
          ),
          chart_status="practice_level_verified"),
        _s(
            "New York State of Mind",
            "Billy Joel",
            "Jazz",
            "C",
            {
                "Intro": [
                    "Dm9",
                    "Abmaj7/Bb",
                    "Dm9",
                    "Em7",
                    "F",
                    "Dm9",
                    "F/G",
                    "C",
                    "E7",
                    "Am7",
                    "Gm7|C7",
                    "F",
                    "A7",
                    "Dm",
                    "Bb9",
                ],
                "Verse 1": ["C", "E7", "Am7", "Gm7|C7", "F", "A7", "Dm", "Bb9"],
                "Chorus 1": ["Am7", "D7", "Gmaj7", "G", "Gm7", "C7", "Fmaj7"],
                "Outro": ["Eb6", "Ab", "Dm7", "Dbmaj13", "Cmaj9"],
            },
            composer="Billy Joel",
            chart_status="practice_level_verified",
            section_order=[
                "Intro",
                "Verse 1",
                "Verse 2",
                "Chorus 1",
                "Verse 3",
                "Solo",
                "Chorus 2",
                "Verse 4 (Extended)",
                "Outro",
            ],
            extensions=_ext(default_bpm=74, default_groove="Ballad", time_signature="4/4"),
        ),
        _s("Scenes from an Italian Restaurant", "Billy Joel", "Rock", "F", {
            "Ballad Intro": ["F", "Dm7", "Bb", "C", "F", "Dm7", "Gm7", "C7"],
            "Groove Section": ["F7", "Bb7", "Eb7", "Ab7"],
            "Outro Vamp": ["F", "Bb", "F", "C7"],
        }, composer="Billy Joel", extensions=_ext(
            default_bpm=98,
            default_groove="Rock groove",
            arrangement_notes=(
                "**default_bpm/default_groove added 2026-12-17** (catalog audit found both "
                "missing, silently falling back to a neutral 100 BPM Pop groove). This is a "
                "multi-movement ~7-minute suite with several distinct sections at different "
                "tempos and feels (slow piano ballad intro, uptempo rock groove, waltz-like "
                "'Brenda and Eddie' section, etc.); this simplified 3-section practice chart "
                "cannot and does not represent all of that. 98 BPM (a tempo-analysis measurement) "
                "and Rock groove are used as a single practice default for the 'Groove Section', "
                "not a claim covering the whole suite."
            ),
        )),
        _s("Uptown Girl", "Billy Joel", "Pop", "D", {
            "Intro": ["D", "Em", "D/F#", "G", "A"],
            "Verse": ["D", "Em", "D/F#", "G", "A", "D", "Em", "D/F#", "G", "A"],
            "Chorus": ["D", "Em", "D/F#", "G", "A", "D", "Em", "D/F#", "G", "A"],
            "Interlude": ["F", "G", "E", "Am", "G"],
            "Bridge": ["Bb", "Gm", "Cm", "F", "Bb", "Gm", "Am7b5", "D7", "G", "Em", "Am", "A"],
            "Outro": ["D", "Em", "D/F#", "G", "A", "D"],
        }, composer="Billy Joel"),
        _s("She's Always a Woman", "Billy Joel", "Pop", "Eb", {
            "Verse": ["Eb", "Gm7", "Cm7", "Ab", "Eb", "Gm7", "Cm7", "Bb"],
            "Chorus": ["Ab", "Bb", "Gm7", "Cm7", "Ab", "Bb", "Eb", "Bb"],
        }, composer="Billy Joel", extensions=_ext(
            default_bpm=102,
            default_groove="Ballad",
            arrangement_notes=(
                "**default_bpm/default_groove added 2026-12-17** (catalog audit found both "
                "missing, silently falling back to a neutral 100 BPM Pop groove); a "
                "tempo-analysis source gives 101.6 BPM, rounded to 102, with Ballad matching "
                "this classic Billy Joel piano ballad."
            ),
        )),

        # --- The Beatles ---
        _s("Let It Be", "The Beatles", "Rock", "C", {
            "Intro": ["C", "G/B", "Am7", "Fmaj7"],
            "Verse": ["C", "G/B", "Am7", "Fmaj7", "C/G", "G", "F", "C/E"],
            "Chorus": ["Am7", "G", "F", "C/E", "C", "G", "F", "C"],
            "Bridge": ["F", "C/E", "Dm7", "C", "Bb", "F/A", "G", "G7"],
            "Guitar Solo (Over Verse)": ["C", "G/B", "Am7", "Fmaj7", "C/G", "G", "F", "C/E"],
            "Final Chorus / Outro": ["C", "G", "F", "C", "F", "C/E", "Dm7", "C"],
        }, composer="John Lennon & Paul McCartney", extensions=_ext(
            default_groove="Ballad",
            default_bpm=72,
            arrangement_notes=(
                "**default_bpm added 2026-12-17** (catalog audit found it missing, silently "
                "falling back to a neutral 100 BPM); 72 matches this slow piano ballad's "
                "well-known tempo."
            ),
        )),
        _s("Hey Jude", "The Beatles", "Rock", "F", {
            "Intro": ["F", "C", "C7", "F"],
            "Verse": ["F", "C", "C7", "F"],
            "Pre-Chorus (Build)": ["Bb", "Bb", "F", "F"],
            "Chorus (Take a Sad Song)": ["Bb", "F", "C", "F"],
            "Bridge / Middle (Instrumental)": ["Bb", "F", "C", "F"],
            "Outro Vamp (Na-Na)": ["F", "Eb", "Bb", "F", "C", "F", "C", "F"],
        }, composer="Lennon–McCartney"),
        _s("Yesterday", "The Beatles", "Rock", "F", {
            "Intro": ["F", "F", "F", "F"],
            "Verse": ["F", "Em7", "A7", "Dm"],
            "Middle Eight": ["Bb", "C7", "F", "Dm7"],
            "Return / Tag": ["Gm7", "C7", "Fmaj7", "F6"],
        }, composer="Lennon–McCartney", extensions=_ext(default_groove="Ballad")),
        _s("Here Comes the Sun", "The Beatles", "Rock", "A", {
            "Intro": ["A", "D/A", "E7/A", "A"],
            "Verse": ["A", "D/F#", "E7", "A", "A", "D/F#", "E7", "A"],
            "Chorus": ["Dmaj7", "B7", "E7", "A", "Dmaj7", "B7", "E7", "A"],
            "Bridge (Sun Sun Sun)": ["C", "G/B", "D", "A", "C", "G/B", "D", "E7"],
        }, composer="George Harrison"),
        _s("Something", "The Beatles", "Rock", "F", {
            "Intro": ["F", "Eb", "G", "C"],
            "Verse": ["F", "Eb", "G", "C", "F", "G", "F", "Eb"],
            "Bridge (I Don't Want to Leave)": ["A", "A/G", "F#m7", "F", "D", "G", "C", "C"],
            "Guitar Solo (Verse Form)": ["F", "Eb", "G", "C"],
            "Final Verse / Outro": ["F", "Eb", "G", "C"],
        }, composer="George Harrison", extensions=_ext(
            default_bpm=66,
            default_groove="Ballad",
            arrangement_notes=(
                "**default_bpm/default_groove added 2026-12-17** (catalog audit found both "
                "missing, silently falling back to a neutral 100 BPM Pop groove); 66 and "
                "Ballad match this slow, romantic song."
            ),
        )),
        _s("Blackbird", "The Beatles", "Rock", "G", {
            "Intro / Verse": ["G", "Am7", "G/B", "C", "G", "Am7", "G/B", "C"],
            "Middle": ["C", "Cm/Eb", "G/D", "A7/C#"],
            "Return": ["G", "Am7", "G/B", "C", "G/D", "D7", "G", "G"],
        }, composer="Lennon–McCartney", extensions=_ext(
            default_groove="Ballad",
            default_bpm=96,
            arrangement_notes=(
                "**default_bpm added 2026-12-17** (catalog audit found it missing, silently "
                "falling back to a neutral 100 BPM); 96 matches the commonly-cited tempo of "
                "this fingerstyle acoustic solo piece, which has no steady drum pulse of its own."
            ),
        )),
        _s("In My Life", "The Beatles", "Rock", "A", {
            "Verse": ["A", "E", "F#m", "A7", "D", "Dm", "A", "A"],
            "Chorus": ["F#m", "D", "E", "A", "F#m", "B7", "E", "E"],
        }, composer="Lennon–McCartney"),
        _s(
            "We Are the Champions",
            "Queen",
            "Rock",
            "Cm",
            {
                "Verse 1": [
                    "Cm", "Gm7/C", "Cm", "Gm7/C", "Cm", "Gm7/C", "Cm", "Gm7/C",
                    "Eb", "Ab/Eb", "Eb", "Ab/Eb", "Eb", "Bb/D", "Cm", "F7", "Bb",
                    "Ab/Bb", "Bbm7b5", "Bb7", "C7",
                ],
                "Chorus 1": [
                    "F", "Am", "Dm", "Bb|C7", "F", "Am", "Bb", "F#dim7",
                    "Gm7", "C7/G", "Bbm6", "Bbm6/Db", "Edim7", "Gdim7",
                    "F", "Ebadd9/G", "Ab6", "Bb", "Cm7add4",
                ],
                "Ending Tag": ["Fm", "Gm7", "Fm", "Gm7/F", "Fm", "Gm7/C"],
                "Verse 2": [
                    "Cm", "Gm7/C", "Cm", "Gm7/C", "Cm", "Gm7/C", "Cm", "Gm7/C",
                    "Eb", "Ab/Eb", "Eb", "Ab/Eb", "Eb", "Bb/D", "Cm", "F7", "Bb",
                    "Ab/Bb", "Bbm7b5", "Bb7", "C7",
                ],
                "Chorus 2": [
                    "F", "Am", "Dm", "Bb|C7", "F", "Am", "Bb", "F#dim7",
                    "Gm7", "C7/G", "Bbm6", "Bbm6/Db", "Edim7", "Gdim7",
                    "F", "Ebadd9/G", "Ab6", "Bb", "Cm7add4",
                ],
                "Final Chorus": [
                    "F", "Am", "Dm", "Bb|C7", "F", "Am", "Bb", "F#dim7",
                    "Gm7", "C7/G", "Bbm6", "Bbm6/Db", "Edim7", "Gdim7",
                    "F", "Ebadd9/G", "Ab6", "Bb", "Cm7add4",
                ],
            },
            composer="Freddie Mercury",
            chart_status="practice_level_verified",
            section_order=[
                "Verse 1",
                "Chorus 1",
                "Ending Tag",
                "Verse 2",
                "Chorus 2",
                "Final Chorus",
            ],
            extensions=_ext(
                default_bpm=65,
                default_groove="Rock groove",
                time_signature="6/8",
                vocal_showcase=True,
                queen_arena_anthem=True,
                repertoire_tags=[
                    "Queen",
                    "Freddie Mercury",
                    "Arena Rock",
                    "Power Ballad",
                    "Anthem",
                    "Karaoke Friendly",
                    "Vocal Showcase",
                ],
            ),
        ),
        _s(
            "Come Together",
            "The Beatles",
            "Rock",
            "Dm",
            {
                "Intro": ["Dm7"] * 4,
                "Verse 1": ["Dm", "Dm", "A", "G", "N.C."],
                "Chorus 1": ["Bm", "Bm/A", "G", "A", "N.C."],
                "Instrumental 1": ["Dm7"] * 4,
                "Solo": ["Dm"] * 4 + ["A"] * 4,
                "Outro (Fade)": ["Dm"] * 4,
            },
            composer="Lennon–McCartney",
            chart_status="practice_level_verified",
            section_order=[
                "Intro",
                "Verse 1",
                "Verse 2",
                "Chorus 1",
                "Instrumental 1",
                "Verse 3",
                "Chorus 2",
                "Instrumental 2",
                "Solo",
                "Instrumental 3",
                "Verse 4",
                "Final Chorus",
                "Outro (Fade)",
            ],
            extensions=_ext(
                default_bpm=82,
                default_groove="Rock groove",
                time_signature="4/4",
                riff_driven=True,
            ),
        ),
        _s(
            "Day Tripper",
            "The Beatles",
            "Rock",
            "E",
            {
                "Intro Riff": ["E7", "E", "E7", "E"],
                "Verse 1": ["E7", "E", "E7", "A7", "E", "E7"],
                "Pre-Chorus": ["F#", "A", "G#", "C#", "B"],
            },
            composer="Lennon–McCartney",
            chart_status="practice_level_verified",
            section_order=["Intro Riff", "Verse 1", "Pre-Chorus"],
            extensions=_ext(
                default_bpm=138,
                default_groove="Rock groove",
                time_signature="4/4",
                riff_driven=True,
            ),
        ),
        _s("While My Guitar Gently Weeps", "The Beatles", "Rock", "Am", _wmggw_sections(), composer="George Harrison",
            chart_status="practice_level_verified",
            chart_versions=_levels(
                beginner=_wmggw_beginner(),
                intermediate=_wmggw_sections(),
                advanced=_wmggw_sections(),
            ),
            lyric_cues={
                "Intro": ["eight-bar guitar and piano intro, ends on E"],
                "Verse 1": ["I look at you all..."],
                "Bridge 1": ["A major lift (16 bars)"],
                "Guitar Solo (Verse Form)": ["lead guitar plays the verse (16 bars)"],
                "Outro (Fade)": ["two verse cycles, fade"],
            },
            section_order=list(_wmggw_sections()),
            extensions=_ext(
                default_bpm=114,
                default_groove="Rock groove",
                time_signature="4/4",
                full_form_levels=["Beginner", "Intermediate"],
                arrangement_notes=(
                    "A minor, ~114 BPM, 4/4, 136 bars in one pass (~4:46): Intro 8, "
                    "Verse 16, Bridge 16 (A major, 8-bar phrase twice), Verse 16, "
                    "Guitar Solo 16 (verse form), Bridge 16, Verse 16, Outro ~32 fade "
                    "(two verse cycles). Verse = Am Am/G D/F# F | Am G D E | "
                    "Am Am/G D/F# F | Am G C E. **default_groove added 2026-12-17** "
                    "(catalog audit found it missing, silently falling back to Pop groove); "
                    "Rock groove matches the clear backbeat and Clapton guitar solo."
                ),
            ),
        ),
        _s("Eleanor Rigby", "The Beatles", "Rock", "Em", {
            "Verse": ["Em", "Em", "C", "Em"],
            "Chorus": ["Em", "C", "Em", "C"],
            "Bridge": ["Am", "Em", "C", "Em"],
        }, composer="Lennon–McCartney", extensions=_ext(
            default_groove="Ballad",
            default_bpm=137,
            arrangement_notes=(
                "**default_bpm added 2026-12-17** (catalog audit found it missing, silently "
                "falling back to a neutral 100 BPM); 137 matches a tempo-analysis measurement "
                "of the recording (string octet, no drum kit, so Ballad groove already set here "
                "fits better than a driving beat)."
            ),
        )),
        _s("Twist and Shout", "The Beatles", "Rock", "D", {
            "Verse": ["D", "G", "A", "G"],
            "Chorus": ["D", "G", "A", "G"],
            "Break": ["D", "D", "A", "A"],
        }, composer="Bert Russell & Phil Medley", extensions=_ext(
            default_bpm=124,
            default_groove="Rock groove",
            arrangement_notes=(
                "**default_bpm/default_groove added 2026-12-17** (catalog audit found both "
                "missing, silently falling back to a neutral 100 BPM Pop groove); 124 and "
                "Rock groove match this fast, driving early rock-and-roll cover."
            ),
        )),
        _s("A Day in the Life", "The Beatles", "Rock", "G", {
            "Verse": ["G", "Bm", "Em", "Em7"],
            "Orchestral Bridge": ["E", "E", "E", "E"],
            "Final": ["G", "Bm", "Em", "C"],
        }, composer="Lennon–McCartney", extensions=_ext(
            full_form_levels=["Beginner"],
            default_bpm=85,
            default_groove="Ballad",
            arrangement_notes=(
                "**default_bpm/default_groove added 2026-12-17** (catalog audit found both "
                "missing, silently falling back to a neutral 100 BPM Pop groove). This song's "
                "verses sit around 85 BPM, but the full recording moves through a famous "
                "freeform orchestral crescendo and a final sustained chord with no fixed pulse "
                "at all - this simplified practice chart cannot and does not represent that; "
                "85/Ballad only covers the verse sections."
            ),
        )),
        _s("Help!", "The Beatles", "Rock", "A", {
            "Verse": ["A", "C#m", "F#m", "D"],
            "Chorus": ["E", "A", "D", "D"],
            "Bridge": ["Bm", "G", "A", "A"],
        }, composer="Lennon–McCartney", extensions=_ext(
            default_bpm=95,
            default_groove="Rock groove",
            arrangement_notes=(
                "**default_bpm/default_groove added 2026-12-17** (catalog audit found both "
                "missing, silently falling back to a neutral 100 BPM Pop groove). One hobbyist "
                "measurement gives 190 BPM, which is almost exactly double 95 - treated here as "
                "a double-time reading of the same pulse, consistent with this catalog's "
                "handling of similar cases (e.g. Take On Me); 95 matches the song's actual felt "
                "tempo better."
            ),
        )),
        _s("All You Need Is Love", "The Beatles", "Rock", "G", {
            "Verse": ["G", "D", "Em", "D"],
            "Chorus": ["C", "D", "G", "G"],
            "Bridge": ["Em", "A7", "D", "D"],
        }, composer="Lennon–McCartney", extensions=_ext(
            default_bpm=97,
            default_groove="Pop groove",
            arrangement_notes=(
                "**default_bpm/default_groove added 2026-12-17** (catalog audit found both "
                "missing, silently falling back to a neutral 100 BPM Pop groove). The verses "
                "are famously in 7/4 before the chorus settles into 4/4; this chart's fixed "
                "4/4 grid cannot represent that meter change, so 97/Pop groove is a practice "
                "approximation of the chorus feel, not a claim about the verse's true meter."
            ),
        )),

        # --- Jobim & bossa ---
        _s("The Girl from Ipanema", "Antonio Carlos Jobim", "Jazz", "F", {
            "Intro (Turnaround)": ["Gm7", "C7", "Gm7", "C7"],
            "Verse / A Section": ["Fmaj7", "G7", "Gm7", "C7", "Fmaj7", "G7", "Gm7", "C7"],
            "Bridge / B Section": ["Dbmaj7", "B7", "F#m7", "B7", "Gm7", "Eb7", "Am7", "D7"],
            "Last A (Recap)": ["Gm7", "C7", "Fmaj7", "Fmaj7"],
        }, composer="Antonio Carlos Jobim"),
        _s("Wave", "Antonio Carlos Jobim", "Jazz", "D", {
            "Intro": ["Dm7", "G13", "Dm7", "G13"],
            "Verse 1": ["Dmaj9", "Bbdim7", "Am7", "D7b9"],
        }, composer="Antônio Carlos Jobim",
          extensions=_ext(
              default_bpm=120,
              default_groove="Bossa nova",
              jazz_standard_flagship=True,
              repertoire_tags=[
                  "Jazz Standard",
                  "Bossa Nova",
                  "Antônio Carlos Jobim",
                  "Brazilian Jazz",
                  "Improvisation",
                  "Essential Repertoire",
              ],
          ),
          chart_status="practice_level_verified"),
        # The full chart, its sources and every caveat live in
        # _recorda_me_chart_pack(), applied through _core_chart_overrides().
        # This row only has to exist so the override has something to patch -
        # and so the hidden bulk_songs placeholder, which carries a generic
        # ii-V template shared with about twenty other tunes, is superseded.
        _s("Recorda Me", "Joe Henderson", "Jazz", "Am", {
            "Intro": ["Am7", "Bm7", "Am7", "Bm7"],
            "Head": ["Am7", "Am7", "Am7", "Am7"],
        }, composer="Joe Henderson",
          extensions=_ext(
              default_bpm=140,
              default_groove="Bossa nova",
              time_signature="4/4",
          ),
          chart_status="practice_level_verified"),
        # Tenor Madness and On the Sunny Side of the Street: the real charts
        # live in _core_chart_overrides(); these rows exist so the songs reach
        # the catalog at all. Tenor Madness also supersedes a hidden
        # bulk_songs placeholder that carried a 16-bar "bird blues" template in
        # F - the wrong key, the wrong length and the wrong changes for a
        # B-flat 12-bar blues.
        _s("Tenor Madness", "Sonny Rollins", "Jazz", "Bb", {
            "Head": ["Bb7", "Eb7", "Bb7", "Bb7"],
            "Solo": ["Bb7", "Eb7", "Bb7", "Bb7"],
        }, composer="Sonny Rollins",
          extensions=_ext(
              default_bpm=140,
              default_groove="Jazz swing",
              time_signature="4/4",
          ),
          chart_status="practice_level_verified"),
        _s("On the Sunny Side of the Street", "Jazz Standard", "Jazz", "C", {
            "A1": ["Cmaj7", "Bm7|E7", "Fmaj7", "G7|G#dim7"],
            "Solo": ["Cmaj7", "Bm7|E7", "Fmaj7", "G7|G#dim7"],
        }, composer="Jimmy McHugh",
          extensions=_ext(
              default_bpm=132,
              default_groove="Jazz swing",
              time_signature="4/4",
          ),
          chart_status="practice_level_verified"),
        # The Shadow of Your Smile: the real chart lives in
        # _core_chart_overrides(); this row exists so the song reaches the
        # catalog. Also known as the Love Theme from The Sandpiper.
        _s("The Shadow of Your Smile", "Jazz Standard", "Jazz", "G", {
            "A1": ["F#m7", "B7", "Em7", "A7"],
            "Solo": ["F#m7", "B7", "Em7", "A7"],
        }, composer="Johnny Mandel",
          extensions=_ext(
              default_bpm=80,
              default_groove="Jazz swing",
              time_signature="4/4",
          ),
          chart_status="practice_level_verified"),
        # ------------------------------------------------------------------
        # BATCH C - romantic ballads, as ORIGINAL PRACTICE ARRANGEMENTS.
        #
        # What is sourced, per song, from an independent harmonic analysis:
        # the tonal centre, the meter, a tempo figure, the section names, and
        # the roman-numeral shape of each section. What is OURS: every bar
        # length, every section length, the turnarounds, the voicings and the
        # tier colours. Nothing here is a transcription of a recording or of
        # any published arrangement, and `chart_status` is left at the default
        # `practice_simplified` to say so.
        # ------------------------------------------------------------------
        _s("If I Ain't Got You", "Alicia Keys", "Pop", "G", {
            "Intro": ["Cmaj7", "Bm7", "Am7", "Gmaj7"],
            "Verse": ["Gmaj7", "Em7", "Am7", "D7", "Gmaj7", "Em7", "Am7", "D7"],
            "Pre-Chorus": ["Gmaj7", "Am7", "Bm7", "Am7"],
            "Chorus": ["Cmaj7", "Bm7", "Am7", "Gmaj7", "Cmaj7", "Bm7", "Am7", "D7"],
            "Solo": [
                "Gmaj7", "Em7", "Am7", "D7", "Gmaj7", "Em7", "Am7", "D7",
                "Cmaj7", "Bm7", "Am7", "Gmaj7", "Cmaj7", "Bm7", "Am7", "D7",
            ],
        }, composer="Alicia Keys",
          section_order=["Intro", "Verse", "Pre-Chorus", "Chorus", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["C", "Bm", "Am", "G"],
                  "Verse": ["G", "Em", "Am", "D7", "G", "Em", "Am", "D7"],
                  "Pre-Chorus": ["G", "Am", "Bm", "Am"],
                  "Chorus": ["C", "Bm", "Am", "G", "C", "Bm", "Am", "D7"],
                  "Solo": [
                      "G", "Em", "Am", "D7", "G", "Em", "Am", "D7",
                      "C", "Bm", "Am", "G", "C", "Bm", "Am", "D7",
                  ],
              },
              intermediate={
                  "Intro": ["Cmaj7", "Bm7", "Am7", "Gmaj7"],
                  "Verse": ["Gmaj7", "Em7", "Am7", "D7", "Gmaj7", "Em7", "Am7", "D7"],
                  "Pre-Chorus": ["Gmaj7", "Am7", "Bm7", "Am7"],
                  "Chorus": ["Cmaj7", "Bm7", "Am7", "Gmaj7", "Cmaj7", "Bm7", "Am7", "D7"],
                  "Solo": [
                      "Gmaj7", "Em7", "Am7", "D7", "Gmaj7", "Em7", "Am7", "D7",
                      "Cmaj7", "Bm7", "Am7", "Gmaj7", "Cmaj7", "Bm7", "Am7", "D7",
                  ],
              },
              advanced={
                  # Bm7 stays plain: Bm9 would add C#, outside G major.
                  "Intro": ["Cmaj9", "Bm7", "Am9", "Gmaj9"],
                  "Verse": ["Gmaj9", "Em9", "Am9", "D13", "Gmaj9", "Em9", "Am9", "D13"],
                  "Pre-Chorus": ["Gmaj9", "Am9", "Bm7", "Am9"],
                  "Chorus": ["Cmaj9", "Bm7", "Am9", "Gmaj9", "Cmaj9", "Bm7", "Am9", "D13"],
                  "Solo": [
                      "Gmaj9", "Em9", "Am9", "D13", "Gmaj9", "Em9", "Am9", "D13",
                      "Cmaj9", "Bm7", "Am9", "Gmaj9", "Cmaj9", "Bm7", "Am9", "D13",
                  ],
              },
          ),
          lyric_cues={
              "Intro": ["Instrumental - the descending Cmaj7 to Gmaj7 figure sets the mood"],
              "Verse": ["Vocal entrance - one chord per bar, let the line breathe"],
              "Pre-Chorus": ["Lift - the harmony rises stepwise toward the chorus"],
              "Chorus": ["Chorus entrance - the descending figure returns, fuller"],
              "Solo": ["One 16-bar chorus to improvise over - loop for more"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**An original practice arrangement, not a transcription.** "
                  "Sourced independently: concert **G major**, **3/4**, and the "
                  "descending seventh-chord shape that gives the song its "
                  "character (IV-iii-ii-I in the intro and chorus, I-vi-ii-V in "
                  "the verse). **Ours:** the bar lengths, the 4/8/4/8-bar "
                  "sections, the turnarounds and the tier colours. **Checked "
                  "2026-12-17 against a second, community-maintained chord-"
                  "analysis site:** it independently confirms G major, 3/4, and "
                  "the exact intro chords (Cmaj7-Bm7-Am7-Gmaj7); it also claims "
                  "the chorus repeats the intro's progression note-for-note "
                  "(including a borrowed Bbm7 passing chord we do not use), "
                  "where our stored chorus instead echoes the shape but ends on "
                  "D7. That site is user-editable, so this is treated as a "
                  "lead worth another look, not an instruction to rewrite the "
                  "chorus from a single unverified source. "
                  "**Meter note:** the source notates 3/4; the record is felt "
                  "in a compound 6/8 or 12/8 lilt, and the app supports 6/8 "
                  "with a dotted-quarter pulse if that reads better - 3/4 was "
                  "kept because it is what the source states. "
                  "The engine has no gospel or triplet-soul groove, so "
                  "**Ballad** is the closest fit; a player should supply the "
                  "triplet feel. Lovely for alto or tenor sax over the "
                  "descending changes."
              ),
              default_bpm=119,
              default_groove="Ballad",
              time_signature="3/4",
              form="Intro 4 + Verse 8 + Pre-Chorus 4 + Chorus 8 (arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "approximate-arrangement",
                  "timing": "arrangement",
                  "tempo": "source-figure",
                  "form": "arrangement",
              },
              repertoire_tags=[
                  "Soul", "Ballad", "Saxophone Friendly", "Flute Friendly",
                  "Practice Arrangement",
              ],
          )),
        _s("Because You Loved Me", "Celine Dion", "Pop", "Db", {
            "Verse": ["Db", "Gb", "Bbm", "Absus4", "Db", "Gb", "Fm7", "Ab"],
            "Pre-Chorus": ["Bbm", "Gb", "Ab", "Absus4"],
            "Chorus": ["Gb", "Ab", "Db", "Bbm", "Gb", "Ab", "Db", "Ab"],
            "Bridge": ["Bbm", "Gb", "F7", "Bbm"],
            "Solo": [
                "Db", "Gb", "Bbm", "Absus4", "Db", "Gb", "Fm7", "Ab",
                "Gb", "Ab", "Db", "Bbm", "Gb", "Ab", "Db", "Ab",
            ],
        }, composer="Diane Warren",
          section_order=["Verse", "Pre-Chorus", "Chorus", "Bridge", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Verse": ["Db", "Gb", "Bbm", "Ab", "Db", "Gb", "Fm", "Ab"],
                  "Pre-Chorus": ["Bbm", "Gb", "Ab", "Ab"],
                  "Chorus": ["Gb", "Ab", "Db", "Bbm", "Gb", "Ab", "Db", "Ab"],
                  "Bridge": ["Bbm", "Gb", "F7", "Bbm"],
                  "Solo": [
                      "Db", "Gb", "Bbm", "Ab", "Db", "Gb", "Fm", "Ab",
                      "Gb", "Ab", "Db", "Bbm", "Gb", "Ab", "Db", "Ab",
                  ],
              },
              intermediate={
                  "Verse": ["Db", "Gb", "Bbm", "Absus4", "Db", "Gb", "Fm7", "Ab"],
                  "Pre-Chorus": ["Bbm", "Gb", "Ab", "Absus4"],
                  "Chorus": ["Gb", "Ab", "Db", "Bbm", "Gb", "Ab", "Db", "Ab"],
                  "Bridge": ["Bbm", "Gb", "F7", "Bbm"],
                  "Solo": [
                      "Db", "Gb", "Bbm", "Absus4", "Db", "Gb", "Fm7", "Ab",
                      "Gb", "Ab", "Db", "Bbm", "Gb", "Ab", "Db", "Ab",
                  ],
              },
              advanced={
                  "Verse": ["Dbmaj7", "Gbmaj7", "Bbm9", "Absus4", "Dbmaj7", "Gbmaj7", "Fm7", "Ab13"],
                  "Pre-Chorus": ["Bbm9", "Gbmaj7", "Ab13", "Absus4"],
                  "Chorus": ["Gbmaj7", "Ab13", "Dbmaj7", "Bbm9", "Gbmaj7", "Ab13", "Dbmaj7", "Ab13"],
                  # F7b9 is the altered dominant into the relative minor.
                  "Bridge": ["Bbm9", "Gbmaj7", "F7b9", "Bbm9"],
                  "Solo": [
                      "Dbmaj7", "Gbmaj7", "Bbm9", "Absus4", "Dbmaj7", "Gbmaj7", "Fm7", "Ab13",
                      "Gbmaj7", "Ab13", "Dbmaj7", "Bbm9", "Gbmaj7", "Ab13", "Dbmaj7", "Ab13",
                  ],
              },
          ),
          lyric_cues={
              "Verse": ["Vocal entrance - sparse, piano and voice feel"],
              "Pre-Chorus": ["Lift - relative minor opens the build"],
              "Chorus": ["Chorus entrance - full band, IV-V-I shape"],
              "Bridge": ["Bridge - turns to the relative minor, then the dominant pulls back"],
              "Solo": ["One 16-bar chorus to improvise over - loop for more"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**An original practice arrangement, not a transcription.** "
                  "Sourced independently: concert **D flat major** with a "
                  "**B flat minor** bridge, **4/4**, and the verse shape "
                  "I-IV-vi-Vsus. **Ours:** all bar and section lengths, the "
                  "chorus and bridge progressions, the turnarounds and the tier "
                  "colours. The source's chorus string decoded ambiguously, so "
                  "the chorus here is built from the song's own diatonic "
                  "material rather than guessed at - that is an arrangement "
                  "decision, not a reading of the record. **Checked 2026-12-17 "
                  "against a second, community-maintained chord-analysis site:** "
                  "it corroborates our verse opening (Db-Gb-Bbm-Absus4) exactly, "
                  "and corroborates the bridge's function (a dominant pulling "
                  "back to the relative minor), but gives a pre-chorus/chorus "
                  "with chromatic chords (including a bVI7) not present here. "
                  "That site is user-editable and one of its own chord symbols "
                  "did not parse cleanly, so it is treated as corroborating, "
                  "not correcting - the stored chorus is not rewritten from it. "
                  "D flat suits both saxes (alto reads B flat, tenor reads "
                  "E flat) and sits well for flute."
              ),
              default_bpm=120,
              default_groove="Ballad",
              time_signature="4/4",
              form="Verse 8 + Pre-Chorus 4 + Chorus 8 + Bridge 4 (arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "approximate-arrangement",
                  "timing": "arrangement",
                  "tempo": "source-figure",
                  "form": "arrangement",
              },
              repertoire_tags=[
                  "Pop", "Romantic Ballad", "Saxophone Friendly",
                  "Flute Friendly", "Practice Arrangement",
              ],
          )),
        _s("Endless Love", "Diana Ross & Lionel Richie", "Pop", "Bb", {
            "Intro": ["Bb", "F"],
            "Verse": ["Bb", "Gm", "Eb", "F", "Bb", "Gm", "Eb", "F"],
            "Chorus": ["Eb", "F", "Bb", "Bb", "Eb", "F", "Gm", "F"],
            "Bridge": ["Gm", "Cm", "F", "Bb"],
            "Solo": [
                "Bb", "Gm", "Eb", "F", "Bb", "Gm", "Eb", "F",
                "Eb", "F", "Bb", "Bb", "Eb", "F", "Gm", "F",
            ],
        }, composer="Lionel Richie",
          section_order=["Intro", "Verse", "Chorus", "Bridge", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["Bb", "F"],
                  "Verse": ["Bb", "Gm", "Eb", "F", "Bb", "Gm", "Eb", "F"],
                  "Chorus": ["Eb", "F", "Bb", "Bb", "Eb", "F", "Gm", "F"],
                  "Bridge": ["Gm", "Cm", "F", "Bb"],
                  "Solo": [
                      "Bb", "Gm", "Eb", "F", "Bb", "Gm", "Eb", "F",
                      "Eb", "F", "Bb", "Bb", "Eb", "F", "Gm", "F",
                  ],
              },
              intermediate={
                  "Intro": ["Bb", "F"],
                  "Verse": ["Bb", "Gm7", "Eb", "F", "Bb", "Gm7", "Eb", "F"],
                  "Chorus": ["Eb", "F", "Bb", "Bb", "Eb", "F", "Gm7", "F"],
                  "Bridge": ["Gm7", "Cm7", "F", "Bb"],
                  "Solo": [
                      "Bb", "Gm7", "Eb", "F", "Bb", "Gm7", "Eb", "F",
                      "Eb", "F", "Bb", "Bb", "Eb", "F", "Gm7", "F",
                  ],
              },
              advanced={
                  "Intro": ["Bbmaj9", "F13"],
                  "Verse": ["Bbmaj9", "Gm9", "Ebmaj9", "F13", "Bbmaj9", "Gm9", "Ebmaj9", "F13"],
                  "Chorus": ["Ebmaj9", "F13", "Bbmaj9", "Bbmaj9", "Ebmaj9", "F13", "Gm9", "F13"],
                  "Bridge": ["Gm9", "Cm9", "F13", "Bbmaj9"],
                  "Solo": [
                      "Bbmaj9", "Gm9", "Ebmaj9", "F13", "Bbmaj9", "Gm9", "Ebmaj9", "F13",
                      "Ebmaj9", "F13", "Bbmaj9", "Bbmaj9", "Ebmaj9", "F13", "Gm9", "F13",
                  ],
              },
          ),
          lyric_cues={
              "Intro": ["Instrumental - two bars to settle the key"],
              "Verse": ["First vocal entrance - one chord per bar"],
              "Chorus": ["Chorus entrance - IV-V-I, the big singalong shape"],
              "Bridge": ["Bridge - relative minor through ii before the tonic returns"],
              "Solo": ["One 16-bar chorus to improvise over - loop for more"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**An original practice arrangement, not a transcription.** "
                  "Sourced independently: concert **B flat major**, **4/4**, "
                  "and the chorus shape IV-V-I-V-vi. **Ours:** the verse, the "
                  "bridge, every bar and section length, and the tier colours. "
                  "**Checked 2026-12-17:** a second source independently "
                  "confirms B flat major and 120 BPM, and user-submitted chord "
                  "tabs give a set (Bb, F, Eb, Cm, plus a Dm we do not use) "
                  "that largely overlaps ours - no source contradicts the key "
                  "or the overall chord vocabulary. "
                  "**Tempo flag:** the source states 120 BPM, but this is a "
                  "slow ballad and 120 looks like a double-time notation, so "
                  "the default here is a slower **practice** tempo. Treat "
                  "neither number as the record's. B flat is comfortable for "
                  "tenor sax (reads C) and alto (reads G), and the slow "
                  "harmonic rhythm leaves room for long phrases."
              ),
              default_bpm=76,
              default_groove="Ballad",
              time_signature="4/4",
              form="Intro 2 + Verse 8 + Chorus 8 + Bridge 4 (arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "approximate-arrangement",
                  "timing": "arrangement",
                  "tempo": "practice-default",
                  "form": "arrangement",
              },
              repertoire_tags=[
                  "Soul", "Romantic Ballad", "Duet", "Saxophone Friendly",
                  "Flute Friendly", "Practice Arrangement",
              ],
          )),
        # ------------------------------------------------------------------
        # Practice arrangements with a sourced HARMONIC anchor. Each song's
        # notes name the source of its chords and say what is ours. Status
        # stays practice_simplified; nothing here claims to be a transcription.
        # ------------------------------------------------------------------
        _s("Let It Snow! Let It Snow! Let It Snow!", "Jule Styne & Sammy Cahn", "Jazz", "F", {
            "Intro": ["F", "C7"],
            "A1": ["F", "F/A|Abdim", "Gm7|C7", "F", "Gm|D7", "Gm|Abdim", "Am7|D7", "Gm7|C7"],
            "A2": ["F", "F/A|Abdim", "Gm7|C7", "F", "Gm|D7", "Gm|Abdim", "Am7|D7", "Gm7|C7"],
            "Bridge": ["C", "C|F", "Em7|Dbdim", "Dm7|G7", "C|F", "Em7|Am7", "D7|G7", "C|C7"],
            "A3": ["F", "F/A|Abdim", "Gm7|C7", "F", "Gm|D7", "Gm|Abdim", "Am7|D7", "F"],
            "Solo": [
                "F", "F/A|Abdim", "Gm7|C7", "F", "Gm|D7", "Gm|Abdim", "Am7|D7", "Gm7|C7",
                "C", "C|F", "Em7|Dbdim", "Dm7|G7", "C|F", "Em7|Am7", "D7|G7", "C|C7",
            ],
        }, composer="Jule Styne & Sammy Cahn",
          section_order=["Intro", "A1", "A2", "Bridge", "A3", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["F", "C7"],
                  "A1": ["F", "F|Abdim", "Gm|C7", "F", "Gm|D7", "Gm|Abdim", "Am|D7", "Gm|C7"],
                  "A2": ["F", "F|Abdim", "Gm|C7", "F", "Gm|D7", "Gm|Abdim", "Am|D7", "Gm|C7"],
                  "Bridge": ["C", "C|F", "Em|Dbdim", "Dm|G7", "C|F", "Em|Am", "D7|G7", "C|C7"],
                  "A3": ["F", "F|Abdim", "Gm|C7", "F", "Gm|D7", "Gm|Abdim", "Am|D7", "F"],
                  "Solo": [
                      "F", "F|Abdim", "Gm|C7", "F", "Gm|D7", "Gm|Abdim", "Am|D7", "Gm|C7",
                      "C", "C|F", "Em|Dbdim", "Dm|G7", "C|F", "Em|Am", "D7|G7", "C|C7",
                  ],
              },
              intermediate={
                  "Intro": ["F", "C7"],
                  "A1": ["F", "F/A|Abdim", "Gm7|C7", "F", "Gm|D7", "Gm|Abdim", "Am7|D7", "Gm7|C7"],
                  "A2": ["F", "F/A|Abdim", "Gm7|C7", "F", "Gm|D7", "Gm|Abdim", "Am7|D7", "Gm7|C7"],
                  "Bridge": ["C", "C|F", "Em7|Dbdim", "Dm7|G7", "C|F", "Em7|Am7", "D7|G7", "C|C7"],
                  "A3": ["F", "F/A|Abdim", "Gm7|C7", "F", "Gm|D7", "Gm|Abdim", "Am7|D7", "F"],
                  "Solo": [
                      "F", "F/A|Abdim", "Gm7|C7", "F", "Gm|D7", "Gm|Abdim", "Am7|D7", "Gm7|C7",
                      "C", "C|F", "Em7|Dbdim", "Dm7|G7", "C|F", "Em7|Am7", "D7|G7", "C|C7",
                  ],
              },
              advanced={
                  "Intro": ["Fmaj9", "C13"],
                  "A1": ["Fmaj9", "F/A|Abdim", "Gm9|C13", "Fmaj9", "Gm9|D7b9", "Gm9|Abdim", "Am7|D7b9", "Gm9|C13"],
                  "A2": ["Fmaj9", "F/A|Abdim", "Gm9|C13", "Fmaj9", "Gm9|D7b9", "Gm9|Abdim", "Am7|D7b9", "Gm9|C13"],
                  "Bridge": ["Cmaj9", "Cmaj9|Fmaj9", "Em7|Dbdim", "Dm9|G13", "Cmaj9|Fmaj9", "Em7|Am9", "D7b9|G13", "Cmaj9|C13"],
                  "A3": ["Fmaj9", "F/A|Abdim", "Gm9|C13", "Fmaj9", "Gm9|D7b9", "Gm9|Abdim", "Am7|D7b9", "Fmaj9"],
                  "Solo": [
                      "Fmaj9", "F/A|Abdim", "Gm9|C13", "Fmaj9", "Gm9|D7b9", "Gm9|Abdim", "Am7|D7b9", "Gm9|C13",
                      "Cmaj9", "Cmaj9|Fmaj9", "Em7|Dbdim", "Dm9|G13", "Cmaj9|Fmaj9", "Em7|Am9", "D7b9|G13", "Cmaj9|C13",
                  ],
              },
          ),
          lyric_cues={
              "Intro": ["Two bars to set the swing"],
              "A1": ["Vocal entrance - A section"],
              "A2": ["A section repeats"],
              "Bridge": ["Bridge - the harmony moves to the dominant key area"],
              "A3": ["Final A - lands on the tonic"],
              "Solo": ["16-bar solo chorus (A + Bridge) - loop for more"],
          },
          extensions=_ext(
              additional_genres=["Holiday"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Chords sourced** from a freely published jazz-standard "
                  "chord chart in **F major at 140 BPM**, including its passing "
                  "diminished chords (``Abdim``, ``Dbdim``) and the "
                  "``F/A`` inversion. **Ours:** the grouping into 8-bar "
                  "sections, the AABA ordering, the intro and the tier "
                  "colours - the source listed chords without bar lines, so "
                  "every bar length here is an arrangement decision. The "
                  "bridge sits in the dominant key area, which is what makes "
                  "the tune recognisable; keep it. Swing eighths throughout. "
                  "**Credited to its writers** - Jule Styne (music) and "
                  "Sammy Cahn (lyrics), 1945 - because no single recording "
                  "was referenced for this chart, so naming a performer "
                  "would imply a reading it was not taken from."
              ),
              default_bpm=140,
              default_groove="Jazz swing",
              time_signature="4/4",
              form="Intro 2 + AABA 8+8+8+8 (bar grouping arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "sourced-chart",
                  "timing": "arrangement",
                  "tempo": "source-figure",
                  "form": "arrangement",
              },
              repertoire_tags=["Christmas", "Jazz Standard", "Medium Swing",
                               "Saxophone Friendly", "Practice Arrangement"],
          )),
        _s("Winter Wonderland", "Dean Martin", "Jazz", "C", {
            "Verse 1": ["C", "G7", "G", "F", "Em", "Dm", "Am", "G7"],
            "Verse 2": ["C", "G7", "G", "F", "Em", "Dm", "Am", "G7"],
            "Bridge": ["E7", "A7", "E7", "A7", "E7", "G7", "C", "G7"],
            "Verse 3": ["C", "G7", "G", "F", "Em", "Dm", "G7", "C"],
            "Solo": [
                "C", "G7", "G", "F", "Em", "Dm", "Am", "G7",
                "E7", "A7", "E7", "A7", "E7", "G7", "C", "G7",
            ],
        }, composer="Felix Bernard & Richard B. Smith",
          section_order=["Verse 1", "Verse 2", "Bridge", "Verse 3", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Verse 1": ["C", "G7", "G", "F", "Em", "Dm", "Am", "G7"],
                  "Verse 2": ["C", "G7", "G", "F", "Em", "Dm", "Am", "G7"],
                  "Bridge": ["E7", "A7", "E7", "A7", "E7", "G7", "C", "G7"],
                  "Verse 3": ["C", "G7", "G", "F", "Em", "Dm", "G7", "C"],
                  "Solo": [
                      "C", "G7", "G", "F", "Em", "Dm", "Am", "G7",
                      "E7", "A7", "E7", "A7", "E7", "G7", "C", "G7",
                  ],
              },
              intermediate={
                  "Verse 1": ["C6", "G7", "G", "F", "Em7", "Dm7", "Am7", "G7"],
                  "Verse 2": ["C6", "G7", "G", "F", "Em7", "Dm7", "Am7", "G7"],
                  "Bridge": ["E7", "A7", "E7", "A7", "E7", "G7", "C6", "G7"],
                  "Verse 3": ["C6", "G7", "G", "F", "Em7", "Dm7", "G7", "C6"],
                  "Solo": [
                      "C6", "G7", "G", "F", "Em7", "Dm7", "Am7", "G7",
                      "E7", "A7", "E7", "A7", "E7", "G7", "C6", "G7",
                  ],
              },
              advanced={
                  "Verse 1": ["Cmaj9", "G13", "G", "Fmaj9", "Em7", "Dm9", "Am9", "G13"],
                  "Verse 2": ["Cmaj9", "G13", "G", "Fmaj9", "Em7", "Dm9", "Am9", "G13"],
                  "Bridge": ["E7b9", "A7b9", "E7b9", "A7b9", "E7b9", "G13", "Cmaj9", "G13"],
                  "Verse 3": ["Cmaj9", "G13", "G", "Fmaj9", "Em7", "Dm9", "G13", "Cmaj9"],
                  "Solo": [
                      "Cmaj9", "G13", "G", "Fmaj9", "Em7", "Dm9", "Am9", "G13",
                      "E7b9", "A7b9", "E7b9", "A7b9", "E7b9", "G13", "Cmaj9", "G13",
                  ],
              },
          ),
          lyric_cues={
              "Verse 1": ["Vocal entrance - verse"],
              "Verse 2": ["Verse repeats"],
              "Bridge": ["Bridge - secondary dominants lift it away from the tonic"],
              "Verse 3": ["Final verse - resolves home"],
              "Solo": ["16-bar solo chorus (verse + bridge) - loop for more"],
          },
          extensions=_ext(
              additional_genres=["Holiday"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Chords sourced** from a freely published chord page for "
                  "the Dean Martin reading: **C major**, verse "
                  "``C G7 G F Em Dm Am G7`` and a bridge built on the "
                  "**E and A secondary dominants** - that bridge is the "
                  "song's signature lift and is what makes the melody fit. "
                  "The same page gives the original recording as **129 BPM**. "
                  "**Ours:** one chord per bar, the 8-bar sections, the AABA "
                  "ordering, the sevenths added to the bridge dominants "
                  "(``E7``/``A7``) and the tier colours. The source listed no "
                  "bar lines. The verse's ``G7`` then ``G`` is the source's "
                  "own reading and was kept rather than smoothed. "
                  "**Credited to Dean Martin** because his reading is the "
                  "one this chart was sourced from; the song was written "
                  "in 1934 by Felix Bernard (music) and Richard B. Smith "
                  "(lyrics)."
              ),
              default_bpm=130,
              default_groove="Jazz swing",
              time_signature="4/4",
              form="AABA 8+8+8+8 (bar grouping arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "sourced-chart",
                  "timing": "arrangement",
                  "tempo": "source-figure",
                  "form": "arrangement",
              },
              repertoire_tags=["Christmas", "Jazz Standard", "Medium Swing",
                               "Saxophone Friendly", "Practice Arrangement"],
          )),
        _s("Jingle Bell Rock", "Bobby Helms", "Rock", "D", {
            "Verse": ["D", "Bm7/D", "D6", "D#dim7", "Em7", "A7", "D", "A7"],
            "Pre-Chorus": ["Em7", "E7", "D", "A7"],
            "Chorus": ["D", "Bm7/D", "D", "D7", "G", "G", "A7", "D"],
            "Solo": [
                "D", "Bm7/D", "D6", "D#dim7", "Em7", "A7", "D", "A7",
                "D", "Bm7/D", "D", "D7", "G", "G", "A7", "D",
            ],
        }, composer="Joe Beal",
          section_order=["Verse", "Pre-Chorus", "Chorus", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Verse": ["D", "Bm", "D", "D#dim", "Em", "A7", "D", "A7"],
                  "Pre-Chorus": ["Em", "E7", "D", "A7"],
                  "Chorus": ["D", "Bm", "D", "D7", "G", "G", "A7", "D"],
                  "Solo": [
                      "D", "Bm", "D", "D#dim", "Em", "A7", "D", "A7",
                      "D", "Bm", "D", "D7", "G", "G", "A7", "D",
                  ],
              },
              intermediate={
                  "Verse": ["D", "Bm7/D", "D6", "D#dim7", "Em7", "A7", "D", "A7"],
                  "Pre-Chorus": ["Em7", "E7", "D", "A7"],
                  "Chorus": ["D", "Bm7/D", "D", "D7", "G", "G", "A7", "D"],
                  "Solo": [
                      "D", "Bm7/D", "D6", "D#dim7", "Em7", "A7", "D", "A7",
                      "D", "Bm7/D", "D", "D7", "G", "G", "A7", "D",
                  ],
              },
              advanced={
                  "Verse": ["Dmaj9", "Bm7/D", "D6", "D#dim7", "Em9", "A13", "Dmaj9", "A13"],
                  "Pre-Chorus": ["Em9", "E7b9", "Dmaj9", "A13"],
                  "Chorus": ["Dmaj9", "Bm7/D", "Dmaj9", "D7", "Gmaj9", "Gmaj9", "A13", "Dmaj9"],
                  "Solo": [
                      "Dmaj9", "Bm7/D", "D6", "D#dim7", "Em9", "A13", "Dmaj9", "A13",
                      "Dmaj9", "Bm7/D", "Dmaj9", "D7", "Gmaj9", "Gmaj9", "A13", "Dmaj9",
                  ],
              },
          ),
          lyric_cues={
              "Verse": ["Vocal entrance - verse"],
              "Pre-Chorus": ["Lift into the chorus"],
              "Chorus": ["Chorus entrance - the hook"],
              "Solo": ["16-bar solo chorus - loop for more"],
          },
          extensions=_ext(
              additional_genres=["Holiday"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Harmonic shape sourced** from an independent analysis of "
                  "the Bobby Helms recording in **D major at 121 BPM**: verse "
                  "I - vi(1st inv) - I(add6) - passing diminished - ii7, "
                  "pre-chorus ii7 - II7 - I - V/V, chorus I - vi - I - V7/IV - "
                  "IV. **Ours:** all bar lengths, the 8/4/8-bar sections and "
                  "the tier colours. Note a published fake-book chart puts this "
                  "tune in **C**; **D** is used here because that is the "
                  "recording's key, which is what a player will expect. The "
                  "engine has no rock-shuffle groove, so **Jazz swing** is the "
                  "closest fit for its shuffle feel."
              ),
              default_bpm=121,
              default_groove="Jazz swing",
              time_signature="4/4",
              form="Verse 8 + Pre-Chorus 4 + Chorus 8 (arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "sourced-shape",
                  "timing": "arrangement",
                  "tempo": "source-figure",
                  "form": "arrangement",
              },
              repertoire_tags=["Christmas", "Rock and Roll", "Shuffle",
                               "Saxophone Friendly", "Practice Arrangement"],
          )),
        _s("Santa Claus Is Comin' to Town", "Frank Sinatra", "Jazz", "Bb", {
            "Verse": ["Bb", "Ebmaj7", "Edim7", "Bb", "Ebmaj7", "Ab7", "Gm7", "Cm7|F7"],
            "Verse 2": ["Bb", "Ebmaj7", "Edim7", "Bb", "Ebmaj7", "Ab7", "Gm7", "Cm7|F7"],
            "Bridge": ["Bb7", "Ebmaj7", "Edim7", "Bb7", "Ebmaj7", "C7", "Gm7", "C7|F7"],
            "Final Verse": ["Bb", "Ebmaj7", "Edim7", "Bb", "Ebmaj7", "Ab7", "Gm7", "Cm7|F7"],
            "Solo": [
                "Bb", "Ebmaj7", "Edim7", "Bb", "Ebmaj7", "Ab7", "Gm7", "Cm7|F7",
                "Bb7", "Ebmaj7", "Edim7", "Bb7", "Ebmaj7", "C7", "Gm7", "C7|F7",
            ],
        }, composer="J. Fred Coots & Haven Gillespie",
          section_order=["Verse", "Verse 2", "Bridge", "Final Verse", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Verse": ["Bb", "Eb", "Eb", "Bb", "Eb", "Ab", "Gm", "Cm|F7"],
                  "Verse 2": ["Bb", "Eb", "Eb", "Bb", "Eb", "Ab", "Gm", "Cm|F7"],
                  "Bridge": ["Bb7", "Eb", "Eb", "Bb7", "Eb", "C7", "Gm", "C7|F7"],
                  "Final Verse": ["Bb", "Eb", "Eb", "Bb", "Eb", "Ab", "Gm", "Cm|F7"],
                  "Solo": [
                      "Bb", "Eb", "Eb", "Bb", "Eb", "Ab", "Gm", "Cm|F7",
                      "Bb7", "Eb", "Eb", "Bb7", "Eb", "C7", "Gm", "C7|F7",
                  ],
              },
              intermediate={
                  "Verse": ["Bb", "Ebmaj7", "Edim7", "Bb", "Ebmaj7", "Ab7", "Gm7", "Cm7|F7"],
                  "Verse 2": ["Bb", "Ebmaj7", "Edim7", "Bb", "Ebmaj7", "Ab7", "Gm7", "Cm7|F7"],
                  "Bridge": ["Bb7", "Ebmaj7", "Edim7", "Bb7", "Ebmaj7", "C7", "Gm7", "C7|F7"],
                  "Final Verse": ["Bb", "Ebmaj7", "Edim7", "Bb", "Ebmaj7", "Ab7", "Gm7", "Cm7|F7"],
                  "Solo": [
                      "Bb", "Ebmaj7", "Edim7", "Bb", "Ebmaj7", "Ab7", "Gm7", "Cm7|F7",
                      "Bb7", "Ebmaj7", "Edim7", "Bb7", "Ebmaj7", "C7", "Gm7", "C7|F7",
                  ],
              },
              advanced={
                  "Verse": ["Bb6", "Eb6", "Edim7", "Bb6", "Eb6", "Ab7", "Gm7", "Cm9|F13"],
                  "Verse 2": ["Bb6", "Eb6", "Edim7", "Bb6", "Eb6", "Ab7", "Gm7", "Cm9|F13"],
                  "Bridge": ["Bb7", "Eb6", "Edim7", "Bb7", "Eb6", "C13", "Gm7", "C13|F13"],
                  "Final Verse": ["Bb6", "Eb6", "Edim7", "Bb6", "Eb6", "Ab7", "Gm7", "Cm9|F13"],
                  "Solo": [
                      "Bb6", "Eb6", "Edim7", "Bb6", "Eb6", "Ab7", "Gm7", "Cm9|F13",
                      "Bb7", "Eb6", "Edim7", "Bb7", "Eb6", "C13", "Gm7", "C13|F13",
                  ],
              },
          ),
          lyric_cues={
              "Verse": ["Vocal entrance - 'You better watch out...', ending on the title hook"],
              "Verse 2": ["'He's making a list...' - same shape as the first verse"],
              "Bridge": ["'He sees you when you're sleeping...' - the color lifts to the dominant"],
              "Final Verse": ["Reprise of the verse to close"],
              "Solo": ["16-bar solo chorus (Verse + Bridge shape) - loop for more"],
          },
          extensions=_ext(
              additional_genres=["Holiday"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Chord shape sourced** from two independent chord-analysis "
                  "sites covering different recordings: the **Sinatra** "
                  "arrangement (**B flat major**, **120 BPM**, 4/4) gives a "
                  "verse built on **I - IV - #ivdim (passing) - I - IV - "
                  "bVII7 (backdoor dominant) - ii - V**, and a bridge that "
                  "moves the same I-IV-#ivdim shape onto the dominant before "
                  "resolving; a second analysis (the **Burl Ives** recording) "
                  "independently confirms a borrowed **minor iv** color "
                  "appears somewhere in this song's bridge/chorus passage, "
                  "though its own chart places it in a different-sounding "
                  "section than Sinatra's bridge - the two recordings clearly "
                  "reharmonize this spot differently, and nothing here claims "
                  "one is more correct than the other. **Ours:** the exact "
                  "chord-to-bar placement - the Sinatra source's verse runs "
                  "longer than 8 bars with denser harmonic rhythm (two chords "
                  "per bar in places) for a full lyric verse, which is "
                  "condensed to a standard 8-bar practice phrase here, keeping "
                  "the distinctive passing-diminished and backdoor-dominant "
                  "color rather than the exact beat-by-beat voicings. The "
                  "recording also modulates up a half step for its final "
                  "chorus; that modulation is not reproduced. **Credited to "
                  "Frank Sinatra** because his reading is the one this chart's "
                  "structure is sourced from; the song was written in 1934 by "
                  "J. Fred Coots (music) and Haven Gillespie (lyrics)."
              ),
              default_bpm=120,
              default_groove="Jazz swing",
              time_signature="4/4",
              form="AABA 8+8+8+8 (verse condensed from a longer source phrase; bar grouping arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              chart_confidence={
                  "chords": "sourced-shape",
                  "timing": "arrangement",
                  "tempo": "source-figure",
                  "form": "arrangement",
              },
              repertoire_tags=["Christmas", "Jazz Standard", "Medium Swing",
                               "Saxophone Friendly", "Practice Arrangement"],
          )),
        _s("It's Beginning to Look a Lot Like Christmas", "Perry Como", "Jazz", "G", {
            "Verse": [
                "D", "G", "C", "G", "B7", "C", "E7", "Am7",
                "D7", "Bm7", "Em", "D", "D#dim7", "A7", "Am7", "D7",
            ],
            "Verse 2": [
                "D", "G", "C", "G", "B7", "C", "E7", "Am7",
                "D7", "Bm7", "Em", "D", "D#dim7", "A7", "Am7", "D7",
            ],
            "Outro": ["G", "Em", "Am7", "D7", "G"],
            "Solo": [
                "D", "G", "C", "G", "B7", "C", "E7", "Am7",
                "D7", "Bm7", "Em", "D", "D#dim7", "A7", "Am7", "D7",
            ],
        }, composer="Meredith Willson",
          section_order=["Verse", "Verse 2", "Outro", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Verse": [
                      "D", "G", "C", "G", "B7", "C", "E7", "Am",
                      "D7", "Bm", "Em", "D", "D#dim", "A7", "Am", "D7",
                  ],
                  "Verse 2": [
                      "D", "G", "C", "G", "B7", "C", "E7", "Am",
                      "D7", "Bm", "Em", "D", "D#dim", "A7", "Am", "D7",
                  ],
                  "Outro": ["G", "Em", "Am", "D7", "G"],
                  "Solo": [
                      "D", "G", "C", "G", "B7", "C", "E7", "Am",
                      "D7", "Bm", "Em", "D", "D#dim", "A7", "Am", "D7",
                  ],
              },
              intermediate={
                  "Verse": [
                      "D", "G", "C", "G", "B7", "C", "E7", "Am7",
                      "D7", "Bm7", "Em", "D", "D#dim7", "A7", "Am7", "D7",
                  ],
                  "Verse 2": [
                      "D", "G", "C", "G", "B7", "C", "E7", "Am7",
                      "D7", "Bm7", "Em", "D", "D#dim7", "A7", "Am7", "D7",
                  ],
                  "Outro": ["G", "Em", "Am7", "D7", "G"],
                  "Solo": [
                      "D", "G", "C", "G", "B7", "C", "E7", "Am7",
                      "D7", "Bm7", "Em", "D", "D#dim7", "A7", "Am7", "D7",
                  ],
              },
              advanced={
                  "Verse": [
                      "D9", "Gmaj9", "Cmaj9", "Gmaj9", "B7b9", "Cmaj9", "E7b9", "Am9",
                      "D13", "Bm9", "Em9", "D9", "D#dim7", "A13", "Am9", "D13",
                  ],
                  "Verse 2": [
                      "D9", "Gmaj9", "Cmaj9", "Gmaj9", "B7b9", "Cmaj9", "E7b9", "Am9",
                      "D13", "Bm9", "Em9", "D9", "D#dim7", "A13", "Am9", "D13",
                  ],
                  "Outro": ["Gmaj9", "Em9", "Am9", "D13", "Gmaj9"],
                  "Solo": [
                      "D9", "Gmaj9", "Cmaj9", "Gmaj9", "B7b9", "Cmaj9", "E7b9", "Am9",
                      "D13", "Bm9", "Em9", "D9", "D#dim7", "A13", "Am9", "D13",
                  ],
              },
          ),
          lyric_cues={
              "Verse": ["Vocal entrance - 'It's beginning to look a lot like Christmas...'"],
              "Verse 2": ["'A pair of hop-a-long boots...' - same shape as the first verse"],
              "Outro": ["Closing turnaround and cadence"],
              "Solo": ["16-bar solo chorus (verse shape) - loop for more"],
          },
          extensions=_ext(
              additional_genres=["Holiday"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Chord shape sourced** from an independent chord-analysis "
                  "of the **Perry Como** recording: **G major**, **112 BPM**, "
                  "4/4, a 16-chord verse walking **V - I - IV - I - V7/vi - IV "
                  "- V7/ii - ii7 - V7 - iii7 - vi - V - passing #ivdim - V7/V "
                  "- ii7 - V7**. A second analysis (the Michael Buble "
                  "recording) gives a short, differently-harmonized fragment "
                  "in a different key (E) for what it labels a 'chorus lead-"
                  "out' - the two readings do not share a comparable section, "
                  "so nothing from that second source is used here; it is "
                  "recorded as a disagreement, not resolved. **Ours:** the "
                  "repeat of the sourced 16-bar verse for 'Verse 2' (the real "
                  "second verse's lyric follows the same pattern), the 5-bar "
                  "outro turnaround, and the tier colours. **No bridge is "
                  "charted:** this song may have a distinct middle section in "
                  "the original sheet music, but no reliable source for its "
                  "harmony was found, and inventing one was avoided rather "
                  "than risk a section that does not fit the real tune - the "
                  "sourced verse is repeated instead."
              ),
              default_bpm=112,
              default_groove="Jazz swing",
              time_signature="4/4",
              form="Verse 16 + Verse 2 16 + Outro 5 (repeat and outro arranged)",
              full_form_levels=["Beginner", "Intermediate", "Advanced"],
              chart_confidence={
                  "chords": "sourced-shape",
                  "timing": "arrangement",
                  "tempo": "source-figure",
                  "form": "partial-sourced-no-bridge",
              },
              repertoire_tags=["Christmas", "Jazz Standard", "Medium Swing",
                               "Saxophone Friendly", "Flute Friendly", "Practice Arrangement"],
          )),
        _s("White Christmas", "Bing Crosby", "Jazz", "A", {
            "A1": ["Amaj7", "D/A", "Amaj7", "Bm7", "D#dim7", "E7", "Amaj7", "E7"],
            "A2": ["Amaj7", "D/A", "Amaj7", "Bm7", "D#dim7", "E7", "Amaj7", "E7"],
            "Bridge": ["D", "D#dim7", "Amaj7/E", "F#7", "Bm7", "E7", "Amaj7", "E7"],
            "A3": ["Amaj7", "D/A", "Amaj7", "Bm7", "D#dim7", "E7", "Amaj7", "Amaj7"],
            "Solo": [
                "Amaj7", "D/A", "Amaj7", "Bm7", "D#dim7", "E7", "Amaj7", "E7",
                "D", "D#dim7", "Amaj7/E", "F#7", "Bm7", "E7", "Amaj7", "E7",
            ],
        }, composer="Irving Berlin",
          section_order=["A1", "A2", "Bridge", "A3", "Solo"],
          chart_versions=_levels(
              beginner={
                  "A1": ["A", "D", "A", "Bm", "D#dim", "E7", "A", "E7"],
                  "A2": ["A", "D", "A", "Bm", "D#dim", "E7", "A", "E7"],
                  "Bridge": ["D", "D#dim", "A", "F#7", "Bm", "E7", "A", "E7"],
                  "A3": ["A", "D", "A", "Bm", "D#dim", "E7", "A", "A"],
                  "Solo": [
                      "A", "D", "A", "Bm", "D#dim", "E7", "A", "E7",
                      "D", "D#dim", "A", "F#7", "Bm", "E7", "A", "E7",
                  ],
              },
              intermediate={
                  "A1": ["Amaj7", "D/A", "Amaj7", "Bm7", "D#dim7", "E7", "Amaj7", "E7"],
                  "A2": ["Amaj7", "D/A", "Amaj7", "Bm7", "D#dim7", "E7", "Amaj7", "E7"],
                  "Bridge": ["D", "D#dim7", "Amaj7/E", "F#7", "Bm7", "E7", "Amaj7", "E7"],
                  "A3": ["Amaj7", "D/A", "Amaj7", "Bm7", "D#dim7", "E7", "Amaj7", "Amaj7"],
                  "Solo": [
                      "Amaj7", "D/A", "Amaj7", "Bm7", "D#dim7", "E7", "Amaj7", "E7",
                      "D", "D#dim7", "Amaj7/E", "F#7", "Bm7", "E7", "Amaj7", "E7",
                  ],
              },
              advanced={
                  "A1": ["Amaj9", "D/A", "Amaj9", "Bm9", "D#dim7", "E13", "Amaj9", "E7b9"],
                  "A2": ["Amaj9", "D/A", "Amaj9", "Bm9", "D#dim7", "E13", "Amaj9", "E7b9"],
                  "Bridge": ["Dmaj9", "D#dim7", "Amaj7/E", "F#7b9", "Bm9", "E13", "Amaj9", "E7b9"],
                  "A3": ["Amaj9", "D/A", "Amaj9", "Bm9", "D#dim7", "E13", "Amaj9", "Amaj9"],
                  "Solo": [
                      "Amaj9", "D/A", "Amaj9", "Bm9", "D#dim7", "E13", "Amaj9", "E7b9",
                      "Dmaj9", "D#dim7", "Amaj7/E", "F#7b9", "Bm9", "E13", "Amaj9", "E7b9",
                  ],
              },
          ),
          lyric_cues={
              "A1": ["Vocal entrance - A section, long sustained lines"],
              "A2": ["A section repeats"],
              "Bridge": ["Bridge - moves to the subdominant"],
              "A3": ["Final A - settles on the tonic"],
              "Solo": ["16-bar solo chorus (A + Bridge) - loop for more"],
          },
          extensions=_ext(
              additional_genres=["Holiday"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Harmonic shape sourced** from an independent analysis of "
                  "the Crosby recording in **A major at 90 BPM**: the A "
                  "section's I(maj7) - IV(2nd inv) - I - ii7 motion with a "
                  "**passing diminished leading to the dominant**, which is "
                  "the figure that makes the melody sit. **Ours:** the bridge, "
                  "all bar lengths, the AABA grouping and the tier colours - "
                  "no source gave the bridge, so it is built from the song's "
                  "own diatonic material and is an arrangement decision, not a "
                  "reading of the record. **Open question, checked 2026-12-17 "
                  "and not yet resolved:** more than one description of the "
                  "song calls its form ABAC rather than AABA - i.e. the "
                  "second 8 bars may carry its own melody rather than repeat "
                  "the first, and the third 8 bars may return to the OPENING "
                  "melody rather than introduce new material. No accessible "
                  "source gives bar-by-bar chords for those middle sections "
                  "either way, so this arrangement's AABA grouping (identical "
                  "A1/A2, then an invented Bridge at bars 17-24) is not "
                  "confirmed against the real form, and the invented Bridge "
                  "could sit under the wrong part of the tune if the third "
                  "phrase really does return to the opening melody. A "
                  "verified bar-by-bar transcription of the published lead "
                  "sheet would resolve this. Play it as a slow ballad with "
                  "room for long phrases."
              ),
              default_bpm=90,
              default_groove="Ballad",
              time_signature="4/4",
              form="AABA 8+8+8+8 (bridge and bar grouping arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "sourced-shape-A-section-only",
                  "timing": "arrangement",
                  "tempo": "source-figure",
                  "form": "arrangement",
              },
              repertoire_tags=["Christmas", "Ballad", "Jazz Standard",
                               "Saxophone Friendly", "Flute Friendly",
                               "Practice Arrangement"],
          )),
        _s("Rockin' Around the Christmas Tree", "Brenda Lee", "Rock", "Ab", {
            "Verse": ["Ab", "Ab", "Db", "Ab", "Ab", "Eb7", "Ab", "Eb7"],
            "Chorus": ["Db", "Cm", "Fm", "Bb7", "Db", "Cm", "Fm", "Eb7"],
            "Solo": [
                "Ab", "Ab", "Db", "Ab", "Ab", "Eb7", "Ab", "Eb7",
                "Db", "Cm", "Fm", "Bb7", "Db", "Cm", "Fm", "Eb7",
            ],
        }, composer="Johnny Marks",
          section_order=["Verse", "Chorus", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Verse": ["Ab", "Ab", "Db", "Ab", "Ab", "Eb7", "Ab", "Eb7"],
                  "Chorus": ["Db", "Cm", "Fm", "Bb7", "Db", "Cm", "Fm", "Eb7"],
                  "Solo": [
                      "Ab", "Ab", "Db", "Ab", "Ab", "Eb7", "Ab", "Eb7",
                      "Db", "Cm", "Fm", "Bb7", "Db", "Cm", "Fm", "Eb7",
                  ],
              },
              intermediate={
                  "Verse": ["Ab6", "Ab6", "Db", "Ab6", "Ab6", "Eb7", "Ab6", "Eb7"],
                  "Chorus": ["Db", "Cm7", "Fm7", "Bb7", "Db", "Cm7", "Fm7", "Eb7"],
                  "Solo": [
                      "Ab6", "Ab6", "Db", "Ab6", "Ab6", "Eb7", "Ab6", "Eb7",
                      "Db", "Cm7", "Fm7", "Bb7", "Db", "Cm7", "Fm7", "Eb7",
                  ],
              },
              advanced={
                  "Verse": ["Abmaj9", "Abmaj9", "Dbmaj9", "Abmaj9", "Abmaj9", "Eb13", "Abmaj9", "Eb13"],
                  "Chorus": ["Dbmaj9", "Cm9", "Fm9", "Bb13", "Dbmaj9", "Cm9", "Fm9", "Eb13"],
                  "Solo": [
                      "Abmaj9", "Abmaj9", "Dbmaj9", "Abmaj9", "Abmaj9", "Eb13", "Abmaj9", "Eb13",
                      "Dbmaj9", "Cm9", "Fm9", "Bb13", "Dbmaj9", "Cm9", "Fm9", "Eb13",
                  ],
              },
          ),
          lyric_cues={
              "Verse": ["Vocal entrance - verse, driving shuffle"],
              "Chorus": ["Chorus entrance - the IV-iii-vi lift"],
              "Solo": ["16-bar solo chorus - loop for more"],
          },
          extensions=_ext(
              additional_genres=["Holiday"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Chorus shape sourced** from an independent analysis of the "
                  "Brenda Lee recording in **A flat major at 141 BPM**: "
                  "IV - iii - vi with a **V/V** pushing back. **Ours:** the "
                  "whole verse (no source documented one), all bar lengths, "
                  "the 8-bar sections and the tier colours. Note a published "
                  "fake-book chart puts this tune in **C**; **A flat** is used "
                  "here because that is the recording's key. The engine has no "
                  "rock-shuffle groove - **Rock groove** is the closest fit for "
                  "the driving feel; swap to Jazz swing for a shuffled reading."
              ),
              default_bpm=141,
              default_groove="Rock groove",
              time_signature="4/4",
              form="Verse 8 + Chorus 8 (verse and bar grouping arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "sourced-shape-chorus-only",
                  "timing": "arrangement",
                  "tempo": "source-figure",
                  "form": "arrangement",
              },
              repertoire_tags=["Christmas", "Rock and Roll", "Shuffle",
                               "Saxophone Friendly", "Practice Arrangement"],
          )),
        _s("Forever in Love", "Kenny G", "Pop", "F", {
            "Intro": ["F", "Am", "Bb", "C"],
            "Theme": ["F", "Am", "Bb", "C", "F", "Am", "Bb", "C"],
            "Bridge": ["Bb", "C", "Dm", "Am", "Bb", "C", "F", "C"],
            "Solo": [
                "F", "Am", "Bb", "C", "F", "Am", "Bb", "C",
                "Bb", "C", "Dm", "Am", "Bb", "C", "F", "C",
            ],
        }, composer="Kenny G",
          section_order=["Intro", "Theme", "Bridge", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["F", "Am", "Bb", "C"],
                  "Theme": ["F", "Am", "Bb", "C", "F", "Am", "Bb", "C"],
                  "Bridge": ["Bb", "C", "Dm", "Am", "Bb", "C", "F", "C"],
                  "Solo": [
                      "F", "Am", "Bb", "C", "F", "Am", "Bb", "C",
                      "Bb", "C", "Dm", "Am", "Bb", "C", "F", "C",
                  ],
              },
              intermediate={
                  "Intro": ["Fmaj7", "Am7", "Bbmaj7", "C"],
                  "Theme": ["Fmaj7", "Am7", "Bbmaj7", "C", "Fmaj7", "Am7", "Bbmaj7", "C"],
                  "Bridge": ["Bbmaj7", "C", "Dm7", "Am7", "Bbmaj7", "C", "Fmaj7", "C"],
                  "Solo": [
                      "Fmaj7", "Am7", "Bbmaj7", "C", "Fmaj7", "Am7", "Bbmaj7", "C",
                      "Bbmaj7", "C", "Dm7", "Am7", "Bbmaj7", "C", "Fmaj7", "C",
                  ],
              },
              advanced={
                  "Intro": ["Fmaj9", "Am9", "Bbmaj9", "Csus4"],
                  "Theme": ["Fmaj9", "Am9", "Bbmaj9", "Csus4", "Fmaj9", "Am9", "Bbmaj9", "C13"],
                  "Bridge": ["Bbmaj9", "C13", "Dm9", "Am9", "Bbmaj9", "C13", "Fmaj9", "Csus4"],
                  "Solo": [
                      "Fmaj9", "Am9", "Bbmaj9", "Csus4", "Fmaj9", "Am9", "Bbmaj9", "C13",
                      "Bbmaj9", "C13", "Dm9", "Am9", "Bbmaj9", "C13", "Fmaj9", "Csus4",
                  ],
              },
          ),
          lyric_cues={
              "Intro": ["Instrumental - the four-chord loop establishes the mood"],
              "Theme": ["Saxophone melody enters - long, singing phrases"],
              "Bridge": ["Bridge - rises through IV and V before settling"],
              "Solo": ["16-bar solo chorus - loop for more"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Chord loop sourced** from two independent chord pages that "
                  "agree on **F major**: ``F - Am - Bb - C`` (I - iii - IV - V) "
                  "with a ``Bb - C - Dm - Am`` turn, at about **82 BPM**. "
                  "**Ours:** the bar lengths, the 4/8/8-bar sections and the "
                  "tier colours. **A key caution:** a third chord site labels "
                  "this tune C major rather than F - F is used here because two "
                  "sources agree on it and the loop resolves to F. "
                  "Smooth-jazz character: the engine has no smooth-jazz groove, "
                  "so **Ballad** gives the unhurried feel - tasteful piano, "
                  "sustained bass, soft kit. This is a soprano-sax tune; the "
                  "slow harmonic rhythm is deliberate so a wind player can "
                  "shape long phrases."
              ),
              default_bpm=82,
              default_groove="Ballad",
              time_signature="4/4",
              form="Intro 4 + Theme 8 + Bridge 8 (arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "sourced-loop",
                  "timing": "arrangement",
                  "tempo": "source-figure",
                  "form": "arrangement",
              },
              repertoire_tags=["Smooth Jazz", "Instrumental", "Saxophone Friendly",
                               "Flute Friendly", "Practice Arrangement"],
          )),
        # ------------------------------------------------------------------
        # The final six. Confidence differs per song and is recorded in
        # chart_confidence: two had a complete free chord chart (transposed
        # here), four had a chord SET agreed by two independent audio analyses
        # but no trustworthy order, so their order is ours.
        # ------------------------------------------------------------------
        _s("Have Yourself a Merry Little Christmas", "Judy Garland", "Jazz", "Gb", {
            "A1": ["Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Bb7|Eb7", "Ab7|Db7"],
            "A2": ["Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Bb7|Eb7", "Ab7|Db7"],
            "Bridge": ["B", "Bbm", "Abm|Db7", "Gbmaj7", "Ebm|F7", "Bbm", "Db|Ebm", "Abm|Db7"],
            "A3": ["Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Bb7", "Abm|Db7", "Gb"],
            "Solo": [
                "Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Bb7|Eb7", "Ab7|Db7",
                "B", "Bbm", "Abm|Db7", "Gbmaj7", "Ebm|F7", "Bbm", "Db|Ebm", "Abm|Db7",
            ],
        }, composer="Hugh Martin",
          section_order=["A1", "A2", "Bridge", "A3", "Solo"],
          chart_versions=_levels(
              beginner={
                  "A1": ["Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Bb7|Eb7", "Ab7|Db7"],
                  "A2": ["Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Bb7|Eb7", "Ab7|Db7"],
                  "Bridge": ["B", "Bbm", "Abm|Db7", "Gb", "Ebm|F7", "Bbm", "Db|Ebm", "Abm|Db7"],
                  "A3": ["Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Bb7", "Abm|Db7", "Gb"],
                  "Solo": [
                      "Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Gb|Ebm", "Abm|Db7", "Bb7|Eb7", "Ab7|Db7",
                      "B", "Bbm", "Abm|Db7", "Gb", "Ebm|F7", "Bbm", "Db|Ebm", "Abm|Db7",
                  ],
              },
              intermediate={
                  "A1": ["Gb|Ebm7", "Abm7|Db7", "Gb|Ebm7", "Abm7|Db7", "Gb|Ebm7", "Abm7|Db7", "Bb7|Eb7", "Ab7|Db7"],
                  "A2": ["Gb|Ebm7", "Abm7|Db7", "Gb|Ebm7", "Abm7|Db7", "Gb|Ebm7", "Abm7|Db7", "Bb7|Eb7", "Ab7|Db7"],
                  "Bridge": ["B", "Bbm7", "Abm7|Db7", "Gbmaj7", "Ebm7|F7", "Bbm7", "Db|Ebm7", "Abm7|Db7"],
                  "A3": ["Gb|Ebm7", "Abm7|Db7", "Gb|Ebm7", "Abm7|Db7", "Gb|Ebm7", "Abm7|Bb7", "Abm7|Db7", "Gb"],
                  "Solo": [
                      "Gb|Ebm7", "Abm7|Db7", "Gb|Ebm7", "Abm7|Db7", "Gb|Ebm7", "Abm7|Db7", "Bb7|Eb7", "Ab7|Db7",
                      "B", "Bbm7", "Abm7|Db7", "Gbmaj7", "Ebm7|F7", "Bbm7", "Db|Ebm7", "Abm7|Db7",
                  ],
              },
              advanced={
                  "A1": ["Gbmaj9|Ebm9", "Abm9|Db13", "Gbmaj9|Ebm9", "Abm9|Db13", "Gbmaj9|Ebm9", "Abm9|Db13", "Bb7b9|Eb7b9", "Ab7|Db13"],
                  "A2": ["Gbmaj9|Ebm9", "Abm9|Db13", "Gbmaj9|Ebm9", "Abm9|Db13", "Gbmaj9|Ebm9", "Abm9|Db13", "Bb7b9|Eb7b9", "Ab7|Db13"],
                  "Bridge": ["B", "Bbm9", "Abm9|Db13", "Gbmaj9", "Ebm9|F7b9", "Bbm9", "Db|Ebm9", "Abm9|Db13"],
                  "A3": ["Gbmaj9|Ebm9", "Abm9|Db13", "Gbmaj9|Ebm9", "Abm9|Db13", "Gbmaj9|Ebm9", "Abm9|Bb7b9", "Abm9|Db13", "Gbmaj9"],
                  "Solo": [
                      "Gbmaj9|Ebm9", "Abm9|Db13", "Gbmaj9|Ebm9", "Abm9|Db13", "Gbmaj9|Ebm9", "Abm9|Db13", "Bb7b9|Eb7b9", "Ab7|Db13",
                      "B", "Bbm9", "Abm9|Db13", "Gbmaj9", "Ebm9|F7b9", "Bbm9", "Db|Ebm9", "Abm9|Db13",
                  ],
              },
          ),
          lyric_cues={
              "A1": ["Vocal entrance - A section, two chords per bar"],
              "A2": ["A section repeats"],
              "Bridge": ["Bridge - moves to the subdominant area"],
              "A3": ["Final A - resolves home"],
              "Solo": ["16-bar solo chorus (A + Bridge) - loop for more"],
          },
          extensions=_ext(
              additional_genres=["Holiday"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Chords sourced** from a complete free chord chart of this "
                  "song (I - vi - ii - V7 with a III7 - VI7 - II7 - V7 turn, "
                  "and a bridge through IV and iii), **transposed** here. "
                  "**Key:** Judy Garland's original recording was in **G flat "
                  "major**, confirmed by an independent analysis of the song's "
                  "history, and that is the key stored. Be aware most lead "
                  "sheets use **C** - Key Cycling reaches it instantly, and "
                  "say the word to restore C as the default. One spelling "
                  "compromise: the IV chord is written **B** rather than its "
                  "strictly correct **Cb**, because the parser and the voicing "
                  "engine handle B; the pitch is identical. **Ours:** all bar "
                  "lengths, the AABA grouping and the tier colours. Swing feel."
              ),
              default_bpm=82,
              default_groove="Ballad",
              time_signature="4/4",
              form="AABA 8+8+8+8 (bar grouping arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "sourced-chart-transposed",
                  "timing": "arrangement",
                  "tempo": "source-figure",
                  "form": "arrangement",
              },
              repertoire_tags=["Christmas", "Ballad", "Jazz Standard",
                               "Saxophone Friendly", "Practice Arrangement"],
          )),
        _s("The Christmas Song", "Nat King Cole", "Jazz", "Db", {
            "A1": ["Db6", "Ebm7|Fm7", "Gbmaj7", "Fm7|Ebm7", "Db6", "Ebm7|Fm7", "Abm7|Db7", "Gbmaj7"],
            "A2": ["Db6", "Ebm7|Fm7", "Gbmaj7", "Fm7|Ebm7", "Db6", "Ebm7|Fm7", "Abm7|Db7", "Db6"],
            "Bridge": ["Abm7|Db7", "Gbmaj7", "Abm7|Db7", "Gbmaj7", "Bbm7|Eb7", "Abm7|Db7", "Db6", "Ab7"],
            "A3": ["Db6", "Ebm7|Fm7", "Gbmaj7", "Fm7|Ebm7", "Db6", "Ebm7|Fm7", "Abm7|Db7", "Db6"],
            "Solo": [
                "Db6", "Ebm7|Fm7", "Gbmaj7", "Fm7|Ebm7", "Db6", "Ebm7|Fm7", "Abm7|Db7", "Gbmaj7",
                "Abm7|Db7", "Gbmaj7", "Abm7|Db7", "Gbmaj7", "Bbm7|Eb7", "Abm7|Db7", "Db6", "Ab7",
            ],
        }, composer="Mel Torme",
          section_order=["A1", "A2", "Bridge", "A3", "Solo"],
          chart_versions=_levels(
              beginner={
                  "A1": ["Db", "Ebm|Fm", "Gb", "Fm|Ebm", "Db", "Ebm|Fm", "Abm|Db7", "Gb"],
                  "A2": ["Db", "Ebm|Fm", "Gb", "Fm|Ebm", "Db", "Ebm|Fm", "Abm|Db7", "Db"],
                  "Bridge": ["Abm|Db7", "Gb", "Abm|Db7", "Gb", "Bbm|Eb7", "Abm|Db7", "Db", "Ab7"],
                  "A3": ["Db", "Ebm|Fm", "Gb", "Fm|Ebm", "Db", "Ebm|Fm", "Abm|Db7", "Db"],
                  "Solo": [
                      "Db", "Ebm|Fm", "Gb", "Fm|Ebm", "Db", "Ebm|Fm", "Abm|Db7", "Gb",
                      "Abm|Db7", "Gb", "Abm|Db7", "Gb", "Bbm|Eb7", "Abm|Db7", "Db", "Ab7",
                  ],
              },
              intermediate={
                  "A1": ["Db6", "Ebm7|Fm7", "Gbmaj7", "Fm7|Ebm7", "Db6", "Ebm7|Fm7", "Abm7|Db7", "Gbmaj7"],
                  "A2": ["Db6", "Ebm7|Fm7", "Gbmaj7", "Fm7|Ebm7", "Db6", "Ebm7|Fm7", "Abm7|Db7", "Db6"],
                  "Bridge": ["Abm7|Db7", "Gbmaj7", "Abm7|Db7", "Gbmaj7", "Bbm7|Eb7", "Abm7|Db7", "Db6", "Ab7"],
                  "A3": ["Db6", "Ebm7|Fm7", "Gbmaj7", "Fm7|Ebm7", "Db6", "Ebm7|Fm7", "Abm7|Db7", "Db6"],
                  "Solo": [
                      "Db6", "Ebm7|Fm7", "Gbmaj7", "Fm7|Ebm7", "Db6", "Ebm7|Fm7", "Abm7|Db7", "Gbmaj7",
                      "Abm7|Db7", "Gbmaj7", "Abm7|Db7", "Gbmaj7", "Bbm7|Eb7", "Abm7|Db7", "Db6", "Ab7",
                  ],
              },
              advanced={
                  "A1": ["Dbmaj9", "Ebm9|Fm9", "Gbmaj9", "Fm9|Ebm9", "Dbmaj9", "Ebm9|Fm9", "Abm9|Db13", "Gbmaj9"],
                  "A2": ["Dbmaj9", "Ebm9|Fm9", "Gbmaj9", "Fm9|Ebm9", "Dbmaj9", "Ebm9|Fm9", "Abm9|Db13", "Dbmaj9"],
                  "Bridge": ["Abm9|Db13", "Gbmaj9", "Abm9|Db13", "Gbmaj9", "Bbm9|Eb13", "Abm9|Db13", "Dbmaj9", "Ab13"],
                  "A3": ["Dbmaj9", "Ebm9|Fm9", "Gbmaj9", "Fm9|Ebm9", "Dbmaj9", "Ebm9|Fm9", "Abm9|Db13", "Dbmaj9"],
                  "Solo": [
                      "Dbmaj9", "Ebm9|Fm9", "Gbmaj9", "Fm9|Ebm9", "Dbmaj9", "Ebm9|Fm9", "Abm9|Db13", "Gbmaj9",
                      "Abm9|Db13", "Gbmaj9", "Abm9|Db13", "Gbmaj9", "Bbm9|Eb13", "Abm9|Db13", "Dbmaj9", "Ab13",
                  ],
              },
          ),
          lyric_cues={
              "A1": ["Vocal entrance - the harmony walks up the scale"],
              "A2": ["A section repeats"],
              "Bridge": ["Bridge - ii-V into the subdominant"],
              "A3": ["Final A - settles home"],
              "Solo": ["16-bar solo chorus (A + Bridge) - loop for more"],
          },
          extensions=_ext(
              additional_genres=["Holiday"],
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Chord shape sourced and triangulated three ways** - a free "
                  "chord chart, a published chart site, and a separately "
                  "decoded fake-book reading in E flat - all agree that the A "
                  "section **walks up the first four diatonic seventh chords "
                  "of the key** (I6 - ii7 - iii7 - IVmaj7) and back down. That "
                  "ascending walk is what the melody sits on, so it is the one "
                  "thing to preserve. **Concert D flat** is confirmed as the "
                  "original key by two sources. **Ours:** all bar lengths, the "
                  "AABA grouping, the bridge's ii-V treatment and the tier "
                  "colours. Slow ballad; lovely on tenor or flute."
              ),
              default_bpm=68,
              default_groove="Ballad",
              time_signature="4/4",
              form="AABA 8+8+8+8 (bar grouping arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "sourced-chart-transposed",
                  "timing": "arrangement",
                  "tempo": "source-figure",
                  "form": "arrangement",
              },
              repertoire_tags=["Christmas", "Ballad", "Jazz Standard",
                               "Saxophone Friendly", "Flute Friendly",
                               "Practice Arrangement"],
          )),
        _s("Songbird", "Kenny G", "Pop", "G", {
            "Intro": ["G", "Bm", "C", "Am"],
            "Theme": ["G", "Bm", "C", "Am", "G", "Bm", "E", "Am"],
            "Bridge": ["C", "Bm", "Am", "E", "Am", "C", "G", "G"],
            "Solo": [
                "G", "Bm", "C", "Am", "G", "Bm", "E", "Am",
                "C", "Bm", "Am", "E", "Am", "C", "G", "G",
            ],
        }, composer="Kenny G",
          section_order=["Intro", "Theme", "Bridge", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["G", "Bm", "C", "Am"],
                  "Theme": ["G", "Bm", "C", "Am", "G", "Bm", "E", "Am"],
                  "Bridge": ["C", "Bm", "Am", "E", "Am", "C", "G", "G"],
                  "Solo": ["G", "Bm", "C", "Am", "G", "Bm", "E", "Am",
                           "C", "Bm", "Am", "E", "Am", "C", "G", "G"],
              },
              intermediate={
                  "Intro": ["Gmaj7", "Bm7", "Cmaj7", "Am7"],
                  "Theme": ["Gmaj7", "Bm7", "Cmaj7", "Am7", "Gmaj7", "Bm7", "E7", "Am7"],
                  "Bridge": ["Cmaj7", "Bm7", "Am7", "E7", "Am7", "Cmaj7", "Gmaj7", "Gmaj7"],
                  "Solo": ["Gmaj7", "Bm7", "Cmaj7", "Am7", "Gmaj7", "Bm7", "E7", "Am7",
                           "Cmaj7", "Bm7", "Am7", "E7", "Am7", "Cmaj7", "Gmaj7", "Gmaj7"],
              },
              advanced={
                  # Bm7 stays plain: Bm9 would add C#, outside G major.
                  "Intro": ["Gmaj9", "Bm7", "Cmaj9", "Am9"],
                  "Theme": ["Gmaj9", "Bm7", "Cmaj9", "Am9", "Gmaj9", "Bm7", "E7b9", "Am9"],
                  "Bridge": ["Cmaj9", "Bm7", "Am9", "E7b9", "Am9", "Cmaj9", "Gmaj9", "Gmaj9"],
                  "Solo": ["Gmaj9", "Bm7", "Cmaj9", "Am9", "Gmaj9", "Bm7", "E7b9", "Am9",
                           "Cmaj9", "Bm7", "Am9", "E7b9", "Am9", "Cmaj9", "Gmaj9", "Gmaj9"],
              },
          ),
          lyric_cues={
              "Intro": ["Instrumental - establishes the key"],
              "Theme": ["Saxophone melody enters - long singing phrases"],
              "Bridge": ["Bridge - the E7 leans toward the ii"],
              "Solo": ["16-bar solo chorus - loop for more"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Key and chord set sourced; the ORDER is ours.** The "
                  "publisher's own sheet-music metadata gives **G major** at "
                  "about **66 BPM** in 4/4, and two independent audio analyses "
                  "agree on the chord set **G, Am, Bm, C, E** - entirely "
                  "diatonic to G with the **E acting as the dominant of the "
                  "ii**. One of those analyses labels the key C major; that is "
                  "rejected because the set fits G and the publisher says G. "
                  "Their chord ORDER is not trusted: each page's own practice "
                  "note contradicted its own chord sheet, and the site is "
                  "marked Beta. **Ours:** the chord sequence, all bar lengths, "
                  "the sections and the tier colours. **Verify by ear that the melody "
                  "sits on it** - that is the one thing no source could settle. "
                  "Soprano-sax tune; the engine has no smooth-jazz groove, so "
                  "Ballad gives the unhurried feel."
              ),
              default_bpm=66,
              default_groove="Ballad",
              time_signature="4/4",
              form="Intro 4 + Theme 8 + Bridge 8 (arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "sourced-set-order-ours",
                  "timing": "arrangement",
                  "tempo": "publisher-metadata",
                  "form": "arrangement",
              },
              repertoire_tags=["Smooth Jazz", "Instrumental", "Saxophone Friendly",
                               "Flute Friendly", "Practice Arrangement"],
          )),
        _s("Silhouette", "Kenny G", "Pop", "F", {
            "Intro": ["F", "Gm7", "Bb", "C"],
            "Theme": ["F", "Gm7", "Bb", "Am7", "F", "Gm7", "C", "F"],
            "Bridge": ["Bb", "Am7", "Gm7", "C", "Bb", "Am7", "Gm7", "C"],
            "Solo": [
                "F", "Gm7", "Bb", "Am7", "F", "Gm7", "C", "F",
                "Bb", "Am7", "Gm7", "C", "Bb", "Am7", "Gm7", "C",
            ],
        }, composer="Kenny G",
          section_order=["Intro", "Theme", "Bridge", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["F", "Gm", "Bb", "C"],
                  "Theme": ["F", "Gm", "Bb", "Am", "F", "Gm", "C", "F"],
                  "Bridge": ["Bb", "Am", "Gm", "C", "Bb", "Am", "Gm", "C"],
                  "Solo": ["F", "Gm", "Bb", "Am", "F", "Gm", "C", "F",
                           "Bb", "Am", "Gm", "C", "Bb", "Am", "Gm", "C"],
              },
              intermediate={
                  "Intro": ["Fmaj7", "Gm7", "Bbmaj7", "C"],
                  "Theme": ["Fmaj7", "Gm7", "Bbmaj7", "Am7", "Fmaj7", "Gm7", "C", "Fmaj7"],
                  "Bridge": ["Bbmaj7", "Am7", "Gm7", "C", "Bbmaj7", "Am7", "Gm7", "C"],
                  "Solo": ["Fmaj7", "Gm7", "Bbmaj7", "Am7", "Fmaj7", "Gm7", "C", "Fmaj7",
                           "Bbmaj7", "Am7", "Gm7", "C", "Bbmaj7", "Am7", "Gm7", "C"],
              },
              advanced={
                  "Intro": ["Fmaj9", "Gm9", "Bbmaj9", "Csus4"],
                  "Theme": ["Fmaj9", "Gm9", "Bbmaj9", "Am7", "Fmaj9", "Gm9", "C13", "Fmaj9"],
                  "Bridge": ["Bbmaj9", "Am7", "Gm9", "C13", "Bbmaj9", "Am7", "Gm9", "Csus4"],
                  "Solo": ["Fmaj9", "Gm9", "Bbmaj9", "Am7", "Fmaj9", "Gm9", "C13", "Fmaj9",
                           "Bbmaj9", "Am7", "Gm9", "C13", "Bbmaj9", "Am7", "Gm9", "Csus4"],
              },
          ),
          lyric_cues={
              "Intro": ["Instrumental - sets the slow two feel"],
              "Theme": ["Saxophone melody enters"],
              "Bridge": ["Bridge - rises to the subdominant"],
              "Solo": ["16-bar solo chorus - loop for more"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Key and chord set sourced; the ORDER is ours.** Three "
                  "sources agree on **F major**, and two audio analyses agree "
                  "on the diatonic set **F, Gm, Bb, Am, C** (I - ii - IV - iii "
                  "- V). "
                  "**Beat unit resolved:** the publisher prints this in **2/2 "
                  "cut time at half-note = 60**, and an audio analysis "
                  "independently measured 58.4 - the HALF-note rate. Stored "
                  "here as **4/4 at 118**, which gives the same bar length "
                  "(about 2.03 s) while keeping the app's usual 4/4 grid. "
                  "Entering 60 in 4/4 would play it at half speed. **Ours:** "
                  "the order, bar lengths, sections and tier colours. Verify by "
                  "ear that the melody fits."
              ),
              default_bpm=118,
              default_groove="Ballad",
              time_signature="4/4",
              form="Intro 4 + Theme 8 + Bridge 8 (arranged; 2/2 cut time at half=59 in the original print)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "sourced-set-order-ours",
                  "timing": "arrangement",
                  "tempo": "publisher-metadata-beat-unit-converted",
                  "form": "arrangement",
              },
              repertoire_tags=["Smooth Jazz", "Instrumental", "Saxophone Friendly",
                               "Practice Arrangement"],
          )),
        _s("The Moment", "Kenny G", "Pop", "Bb", {
            "Intro": ["Bb", "Gm", "Eb", "F"],
            "Theme": ["Bb", "Gm", "Eb", "F", "Bb", "Gm", "Eb", "F"],
            "Bridge": ["Eb", "Dm", "Gm", "F", "Eb", "Dm", "Gm", "F"],
            "Solo": [
                "Bb", "Gm", "Eb", "F", "Bb", "Gm", "Eb", "F",
                "Eb", "Dm", "Gm", "F", "Eb", "Dm", "Gm", "F",
            ],
        }, composer="Kenny G",
          section_order=["Intro", "Theme", "Bridge", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["Bb", "Gm", "Eb", "F"],
                  "Theme": ["Bb", "Gm", "Eb", "F", "Bb", "Gm", "Eb", "F"],
                  "Bridge": ["Eb", "Dm", "Gm", "F", "Eb", "Dm", "Gm", "F"],
                  "Solo": ["Bb", "Gm", "Eb", "F", "Bb", "Gm", "Eb", "F",
                           "Eb", "Dm", "Gm", "F", "Eb", "Dm", "Gm", "F"],
              },
              intermediate={
                  "Intro": ["Bbmaj7", "Gm7", "Ebmaj7", "F"],
                  "Theme": ["Bbmaj7", "Gm7", "Ebmaj7", "F", "Bbmaj7", "Gm7", "Ebmaj7", "F"],
                  "Bridge": ["Ebmaj7", "Dm7", "Gm7", "F", "Ebmaj7", "Dm7", "Gm7", "F"],
                  "Solo": ["Bbmaj7", "Gm7", "Ebmaj7", "F", "Bbmaj7", "Gm7", "Ebmaj7", "F",
                           "Ebmaj7", "Dm7", "Gm7", "F", "Ebmaj7", "Dm7", "Gm7", "F"],
              },
              advanced={
                  "Intro": ["Bbmaj9", "Gm9", "Ebmaj9", "F13"],
                  "Theme": ["Bbmaj9", "Gm9", "Ebmaj9", "F13", "Bbmaj9", "Gm9", "Ebmaj9", "F13"],
                  "Bridge": ["Ebmaj9", "Dm7", "Gm9", "F13", "Ebmaj9", "Dm7", "Gm9", "Fsus4"],
                  "Solo": ["Bbmaj9", "Gm9", "Ebmaj9", "F13", "Bbmaj9", "Gm9", "Ebmaj9", "F13",
                           "Ebmaj9", "Dm7", "Gm9", "F13", "Ebmaj9", "Dm7", "Gm9", "Fsus4"],
              },
          ),
          lyric_cues={
              "Intro": ["Instrumental - the four-chord loop opens"],
              "Theme": ["Saxophone melody enters"],
              "Bridge": ["Bridge - the iii chord darkens it briefly"],
              "Solo": ["16-bar solo chorus - loop for more"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Key and chord set sourced; the ORDER is ours.** The "
                  "publisher gives **B flat major**, and two audio analyses "
                  "agree on the diatonic set **Bb, Gm, Eb, F, Dm** "
                  "(I - vi - IV - V - iii). "
                  "**Tempo triangulated:** one analysis measured 182 BPM, which "
                  "is double-time - half of it is 91, and a second analysis "
                  "gives 91, so **92** is used. The publisher's printed "
                  "quarter = 120 disagrees with both and is not followed; the "
                  "print is marked \"slowly, tenderly\", which 120 does not "
                  "describe. **Ours:** the order, bar lengths, sections and "
                  "tier colours. Verify by ear that the melody fits."
              ),
              default_bpm=92,
              default_groove="Ballad",
              time_signature="4/4",
              form="Intro 4 + Theme 8 + Bridge 8 (arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "sourced-set-order-ours",
                  "timing": "arrangement",
                  "tempo": "triangulated-two-analyses",
                  "form": "arrangement",
              },
              repertoire_tags=["Smooth Jazz", "Instrumental", "Saxophone Friendly",
                               "Practice Arrangement"],
          )),
        _s("The Wedding Song", "Kenny G", "Pop", "Eb", {
            "Intro": ["Eb", "Bb", "Ab", "Bb"],
            "Theme": ["Eb", "Bb", "Ab", "Fm", "Cm", "Eb", "Bb", "Ab"],
            "Bridge": ["Ab", "Eb", "Fm", "Bb", "Ab", "Cm", "Fm", "Bb"],
            "Solo": [
                "Eb", "Bb", "Ab", "Fm", "Cm", "Eb", "Bb", "Ab",
                "Ab", "Eb", "Fm", "Bb", "Ab", "Cm", "Fm", "Bb",
            ],
        }, composer="Kenny G",
          section_order=["Intro", "Theme", "Bridge", "Solo"],
          chart_versions=_levels(
              beginner={
                  "Intro": ["Eb", "Bb", "Ab", "Bb"],
                  "Theme": ["Eb", "Bb", "Ab", "Fm", "Cm", "Eb", "Bb", "Ab"],
                  "Bridge": ["Ab", "Eb", "Fm", "Bb", "Ab", "Cm", "Fm", "Bb"],
                  "Solo": ["Eb", "Bb", "Ab", "Fm", "Cm", "Eb", "Bb", "Ab",
                           "Ab", "Eb", "Fm", "Bb", "Ab", "Cm", "Fm", "Bb"],
              },
              intermediate={
                  "Intro": ["Ebmaj7", "Bb", "Abmaj7", "Bb"],
                  "Theme": ["Ebmaj7", "Bb", "Abmaj7", "Fm7", "Cm7", "Ebmaj7", "Bb", "Abmaj7"],
                  "Bridge": ["Abmaj7", "Ebmaj7", "Fm7", "Bb", "Abmaj7", "Cm7", "Fm7", "Bb"],
                  "Solo": ["Ebmaj7", "Bb", "Abmaj7", "Fm7", "Cm7", "Ebmaj7", "Bb", "Abmaj7",
                           "Abmaj7", "Ebmaj7", "Fm7", "Bb", "Abmaj7", "Cm7", "Fm7", "Bb"],
              },
              advanced={
                  "Intro": ["Ebmaj9", "Bb13", "Abmaj9", "Bbsus4"],
                  "Theme": ["Ebmaj9", "Bb13", "Abmaj9", "Fm9", "Cm9", "Ebmaj9", "Bb13", "Abmaj9"],
                  "Bridge": ["Abmaj9", "Ebmaj9", "Fm9", "Bb13", "Abmaj9", "Cm9", "Fm9", "Bbsus4"],
                  "Solo": ["Ebmaj9", "Bb13", "Abmaj9", "Fm9", "Cm9", "Ebmaj9", "Bb13", "Abmaj9",
                           "Abmaj9", "Ebmaj9", "Fm9", "Bb13", "Abmaj9", "Cm9", "Fm9", "Bbsus4"],
              },
          ),
          lyric_cues={
              "Intro": ["Instrumental - four bars in waltz time"],
              "Theme": ["Saxophone melody enters - three beats to the bar"],
              "Bridge": ["Bridge - moves through the subdominant"],
              "Solo": ["16-bar solo chorus - loop for more"],
          },
          extensions=_ext(
              arrangement_notes=(
                  "**A practice arrangement, not a transcription.** "
                  "**Key, meter and chord set sourced; the ORDER is ours.** The "
                  "publisher's lead-sheet metadata gives **E flat major** in "
                  "**3/4** - a waltz, which is the single most important fact "
                  "here, since a 4/4 backing would not fit the melody at all. "
                  "An audio analysis gives the same key and the diatonic set "
                  "**Eb, Bb, Ab, Fm, Cm** (I - V - IV - ii - vi) at about 82 "
                  "BPM. That page's own notes contradicted its chord sheet, so "
                  "only the set and key are relied on. The publisher prints "
                  "quarter = 62; **84** is used as a practice tempo between the "
                  "two readings. **Ours:** the order, bar lengths, sections and "
                  "tier colours. Verify by ear that the melody fits the waltz "
                  "phrasing."
              ),
              default_bpm=84,
              default_groove="Ballad",
              time_signature="3/4",
              form="Intro 4 + Theme 8 + Bridge 8, in 3/4 (arranged)",
              full_form_levels=["Beginner", "Intermediate"],
              chart_confidence={
                  "chords": "sourced-set-order-ours",
                  "timing": "arrangement",
                  "tempo": "between-two-sources",
                  "form": "arrangement",
              },
              repertoire_tags=["Smooth Jazz", "Instrumental", "Wedding", "Waltz",
                               "Saxophone Friendly", "Practice Arrangement"],
          )),
        _s("One Note Samba", "Antonio Carlos Jobim", "Jazz", "Db", {
            "Verse": [
                "Dbm7", "C7", "B7sus4", "Bb7b5",
                "Dbm7", "C7", "B7sus4", "Bb7b5",
                "Em9", "A7#5", "Dmaj7", "Dm7", "G7",
                "Dbm7", "C7", "B7sus4", "Bb7b5", "A6/9",
            ],
            "Chorus": [
                "Dm7", "G7", "Cmaj7",
                "Cm7", "F7", "Bbmaj7",
                "Bdim", "Bb7b5",
            ],
            "Ending / Tag": [
                "Dbm7", "C7", "B7sus4", "Bb7b5",
                "Dbm7", "C7", "B7sus4", "Bb7b5",
                "Em9", "A7#5", "Dmaj7", "Dm7", "G7",
                "C6", "B7", "Bbmaj7", "A7",
            ],
        }, composer="Antonio Carlos Jobim · Newton Mendonça",
          extensions=_ext(default_bpm=130, default_groove="Bossa nova"),
          chart_status="practice_level_verified"),
        _s("Desafinado", "Antonio Carlos Jobim", "Jazz", "F", {
            "A Section": ["Fmaj7", "G7", "Gm7", "C7", "Am7", "D7", "Gm7", "C7"],
            "B Section": ["Fmaj7", "F#dim7", "Gm7", "C7", "Fmaj7", "D7", "Gm7", "C7"],
        }, composer="Antonio Carlos Jobim",
          extensions=_ext(
              additional_genres=["Latin"],
              default_bpm=128,
              default_groove="Bossa nova",
              arrangement_notes=(
                  "Added 2026-12-17: had no default_bpm/default_groove, so it was silently falling back "
                  "to a neutral 100 BPM Pop groove. Sources disagree sharply here (75-144 BPM, a mix of "
                  "half-time and double-time readings of the same recording); 128 is a practice tempo "
                  "within the commonly-cited moderate-bossa range for this tune."
              ),
          )),
        _s("Corcovado", "Antonio Carlos Jobim", "Jazz", "C", {
            "Intro": ["Cmaj9", "D9", "Dm9", "G13"],
            "A Section": ["Cmaj9", "D9", "Dm9", "G13", "Cmaj9", "D9", "Dm9", "G13"],
            "B Section": ["Em9", "A7b9", "Dm9", "G13", "Cmaj9", "Cmaj9"],
        }, composer="Antonio Carlos Jobim",
          extensions=_ext(
              additional_genres=["Latin"],
              default_bpm=104,
              default_groove="Bossa nova",
              arrangement_notes=(
                  "Added 2026-12-17: had no default_bpm/default_groove, so it was silently falling back "
                  "to a neutral 100 BPM Pop groove. Also known as 'Quiet Nights of Quiet Stars'; it is "
                  "one of the more introspective, slower-feeling Jobim bossa novas, so 104 is used as a "
                  "practice tempo rather than the brisker tempo of 'The Girl from Ipanema' or 'Wave'."
              ),
          )),
        _s("Meditation", "Antonio Carlos Jobim", "Jazz", "C", {
            # Published form (Learn Jazz Standards / Guitar Composer's Toolbox /
            # standardrepertoire.com): A A B A, D.C. al Coda, 56 bars. One list
            # item = one bar; the Coda's split bars share the bar evenly.
            "A Section": [
                "Cmaj7", "Cmaj7", "B7", "B7", "Cmaj7", "Cmaj7", "Em7", "A7",
                "Dm7", "Dm7", "Fm6", "Fm6", "Em7", "A7", "Dm7", "G7",
            ],
            "A Section (Repeat)": [
                "Cmaj7", "Cmaj7", "B7", "B7", "Cmaj7", "Cmaj7", "Em7", "A7",
                "Dm7", "Dm7", "Fm6", "Fm6", "Em7", "A7", "Dm7", "G7",
            ],
            "B Section": ["Fmaj7", "Fmaj7", "Fm6", "Fm6", "Em7", "Ebdim7", "Dm7", "G7"],
            "A Section (to Coda)": [
                "Cmaj7", "Cmaj7", "B7", "B7", "Cmaj7", "Cmaj7", "Em7", "A7",
                "Dm7", "Dm7", "Fm6", "Fm6",
            ],
            "Coda": ["Em7|A7", "Dm7|G7", "Cmaj7", "Dm7|G7"],
        }, composer="Antonio Carlos Jobim",
          # Whole 56-bar form at every level: trimming would drop the B or the Coda.
          extensions=_ext(
              full_form_levels=["Beginner", "Intermediate"],
              default_bpm=120,
              default_groove="Bossa nova",
              arrangement_notes=(
                  "Added 2026-12-17: had no default_bpm/default_groove, so it was silently falling back "
                  "to a neutral 100 BPM Pop groove. 120 matches the practice tempo already used for this "
                  "catalog's other Jobim bossa nova, 'Wave', pending a more specific source."
              ),
          ),
          chart_versions={
              "Beginner": {
                  "A Section": [
                      "C", "C", "B7", "B7", "C", "C", "Em", "A7",
                      "Dm", "Dm", "Fm", "Fm", "Em", "A7", "Dm", "G7",
                  ],
                  "A Section (Repeat)": [
                      "C", "C", "B7", "B7", "C", "C", "Em", "A7",
                      "Dm", "Dm", "Fm", "Fm", "Em", "A7", "Dm", "G7",
                  ],
                  "B Section": ["F", "F", "Fm", "Fm", "Em", "Ebdim", "Dm", "G7"],
                  "A Section (to Coda)": [
                      "C", "C", "B7", "B7", "C", "C", "Em", "A7",
                      "Dm", "Dm", "Fm", "Fm",
                  ],
                  "Coda": ["Em|A7", "Dm|G7", "C", "Dm|G7"],
              },
              "Intermediate": {
                  "A Section": [
                      "Cmaj7", "Cmaj7", "B7", "B7", "Cmaj7", "Cmaj7", "Em7", "A7",
                      "Dm7", "Dm7", "Fm6", "Fm6", "Em7", "A7", "Dm7", "G7",
                  ],
                  "A Section (Repeat)": [
                      "Cmaj7", "Cmaj7", "B7", "B7", "Cmaj7", "Cmaj7", "Em7", "A7",
                      "Dm7", "Dm7", "Fm6", "Fm6", "Em7", "A7", "Dm7", "G7",
                  ],
                  "B Section": ["Fmaj7", "Fmaj7", "Fm6", "Fm6", "Em7", "Ebdim7", "Dm7", "G7"],
                  "A Section (to Coda)": [
                      "Cmaj7", "Cmaj7", "B7", "B7", "Cmaj7", "Cmaj7", "Em7", "A7",
                      "Dm7", "Dm7", "Fm6", "Fm6",
                  ],
                  "Coda": ["Em7|A7", "Dm7|G7", "Cmaj7", "Dm7|G7"],
              },
              "Advanced": {
                  "A Section": [
                      "Cmaj9", "Cmaj9", "B7", "B7", "Cmaj9", "Cmaj9", "Em7", "A7b13",
                      "Dm9", "Dm9", "Fm6", "Fm6", "Em7", "A7b13", "Dm9", "G7#5",
                  ],
                  "A Section (Repeat)": [
                      "Cmaj9", "Cmaj9", "B7", "B7", "Cmaj9", "Cmaj9", "Em7", "A7b13",
                      "Dm9", "Dm9", "Fm6", "Fm6", "Em7", "A7b13", "Dm9", "G7#5",
                  ],
                  "B Section": ["Fmaj9", "Fmaj9", "Fm6", "Fm6", "Em7", "Ebdim7", "Dm9", "G7#5"],
                  "A Section (to Coda)": [
                      "Cmaj9", "Cmaj9", "B7", "B7", "Cmaj9", "Cmaj9", "Em7", "A7b13",
                      "Dm9", "Dm9", "Fm6", "Fm6",
                  ],
                  "Coda": ["Em7|A7b13", "Dm9|G7#5", "Cmaj9", "Dm9|G7"],
              },
          }),
        _s("Agua de Beber", "Antonio Carlos Jobim", "Jazz", "Am", {
            "A Section": ["Am7", "D7", "Am7", "D7", "Am7", "D7", "Gmaj7", "Gmaj7"],
            "B Section": ["Bm7b5", "E7", "Am7", "Am7", "Dm7", "G7", "Cmaj7", "E7"],
        }, composer="Antonio Carlos Jobim",
          extensions=_ext(
              additional_genres=["Latin"],
              default_bpm=130,
              default_groove="Bossa nova",
              arrangement_notes=(
                  "Added 2026-12-17: had no default_bpm/default_groove, so it was silently falling back "
                  "to a neutral 100 BPM Pop groove. This is one of the brisker, more upbeat Jobim bossa "
                  "novas; 130 is a practice tempo within the commonly-cited range."
              ),
          )),
        _s("How Insensitive", "Antonio Carlos Jobim", "Jazz", "Dm", {
            # Published 32-bar AB form (standardrepertoire.com: 32 bars; Guitar
            # Composer's Toolbox "How Insensitive" in D, two charts agree on the
            # A section; jazzguitar.be player chart Dm9 C#dim7 Cm6 G/B Bbmaj7).
            # The descending bass D-C#-C-B-Bb moves in two-bar chords; one list
            # item = one bar, so each two-bar chord is listed twice.
            "A Section": [
                "Dm7", "Dm7", "C#dim7", "C#dim7", "Cm6", "Cm6", "G7/B", "G7/B",
                "Bbmaj7", "Bbmaj7", "Ebmaj7", "Ebmaj7", "Em7b5", "A7b9", "Dm7", "C#7",
            ],
            "B Section": [
                "Cm6", "Cm6", "Bdim7", "Bdim7", "Bbmaj7", "Em7b5|A7b9", "Dm7", "C#7",
                "Cm7", "F7", "Bm7", "E7b9", "Bbmaj7", "A7b9", "Dm7", "Dm7",
            ],
        }, composer="Antonio Carlos Jobim",
          extensions=_ext(
              full_form_levels=["Beginner", "Intermediate"],
              default_bpm=84,
              default_groove="Bossa nova",
              arrangement_notes=(
                  "Added 2026-12-17: had no default_bpm/default_groove, so it was silently falling back "
                  "to a neutral 100 BPM Pop groove - a real mismatch for this tune's famously slow, "
                  "melancholic character (also known as 'Insensatez'). 84 is used as a practice tempo "
                  "to reflect that, rather than the brisker tempo of this catalog's other Jobim bossa novas."
              ),
          ),
          chart_versions={
              "Beginner": {
                  "A Section": [
                      "Dm", "Dm", "C#dim", "C#dim", "Cm", "Cm", "G7", "G7",
                      "Bb", "Bb", "Eb", "Eb", "Em", "A7", "Dm", "C#7",
                  ],
                  "B Section": [
                      "Cm", "Cm", "Bdim", "Bdim", "Bb", "Em|A7", "Dm", "C#7",
                      "Cm", "F7", "Bm", "E7", "Bb", "A7", "Dm", "Dm",
                  ],
              },
              "Intermediate": {
                  "A Section": [
                      "Dm7", "Dm7", "C#dim7", "C#dim7", "Cm6", "Cm6", "G7/B", "G7/B",
                      "Bbmaj7", "Bbmaj7", "Ebmaj7", "Ebmaj7", "Em7b5", "A7b9", "Dm7", "C#7",
                  ],
                  "B Section": [
                      "Cm6", "Cm6", "Bdim7", "Bdim7", "Bbmaj7", "Em7b5|A7b9", "Dm7", "C#7",
                      "Cm7", "F7", "Bm7", "E7b9", "Bbmaj7", "A7b9", "Dm7", "Dm7",
                  ],
              },
              "Advanced": {
                  "A Section": [
                      "Dm9", "Dm9", "C#dim7", "C#dim7", "Cm6", "Cm6", "G7/B", "G7/B",
                      "Bbmaj7", "Bbmaj7", "Ebmaj7#11", "Ebmaj7#11", "Em7b5", "A7b9", "Dm9", "C#7",
                  ],
                  "B Section": [
                      "Cm6", "Cm6", "Bdim7", "Bdim7", "Bbmaj7", "Em7b5|A7b9", "Dm9", "C#7",
                      "Cm7", "F7", "Bm7", "E7b9", "Bbmaj7", "A7b9", "Dm9", "Dm9",
                  ],
              },
          }),
        _s("So Nice (Summer Samba)", "Marcos Valle", "Jazz", "F", {
            "Intro": ["Fmaj7", "F6", "Fmaj7", "F6", "Fmaj7", "F6", "Fmaj7", "F6"],
            "Verse": [
                "Fmaj7", "F6", "Fmaj7", "F6",
                "Bm7", "E9", "Bm7", "E9",
                "Bbmaj7", "Bb6", "Bbmaj7", "Bb6",
                "Bbm7", "Bbm6", "Bbm7", "Bbm6",
            ],
            "Chorus": [
                "Am7", "D7b9", "Gm7", "C7b9",
                "Em7b5", "A7#5", "Dm9",
                "G13", "Gm7", "C#9", "C9",
            ],
            "Chorus (alternate)": [
                "Am7", "D7b9", "Gm7", "C7b9",
                "Fmaj7", "Bb7", "Fmaj7",
            ],
        }, composer="Marcos Valle · Norman Gimbel",
          extensions=_ext(default_bpm=135, default_groove="Bossa nova"),
          chart_status="practice_level_verified"),

        # --- Jazz standards (practice forms) ---
        _s("Autumn Leaves", "Jazz Standard", "Jazz", "Bm", {
            "Intro": ["Bm", "Bm"],
            "Verse 1": ["Em7", "A7", "Dmaj7", "Gmaj7", "C#m7b5", "F#7", "Bm", "Bm"],
        }, composer="Joseph Kosma · Johnny Mercer",
          extensions=_ext(
              default_bpm=82,
              default_groove="Ballad",
              repertoire_tags=[
                  "Jazz Standard",
                  "Improvisation Standard",
                  "Essential Jazz Repertoire",
              ],
          ),
          chart_status="practice_level_verified"),
        _s("Autumn Leaves", "Eric Clapton", "Jazz", "Bm", {
            "Intro": ["Bm", "Bm"],
            "Verse 1": ["Em7", "A7", "Dmaj7", "Gmaj7", "C#m7b5", "F#7", "Bm", "Bm"],
        }, composer="Joseph Kosma · Johnny Mercer",
          extensions=_ext(
              default_bpm=82,
              default_groove="Ballad",
              arrangement_notes="Eric Clapton jazz-ballad reading in B minor.",
              repertoire_tags=[
                  "Jazz Standard",
                  "Improvisation Standard",
                  "Essential Jazz Repertoire",
              ],
          ),
            chart_status="practice_level_verified"),
        _s(
            "Take On Me (MTV Unplugged Version)",
            "a-ha",
            "Pop",
            "G",
            {
                "Intro": ["Am", "D/F#", "G", "C|G/B"],
                "Verse 1": ["Am", "D/F#", "Em"],
                "Chorus": ["G", "D", "Em", "D/F#"],
            },
            composer="Magne Furuholmen, Morten Harket & Pål Waaktaar",
            extensions=_ext(
                default_bpm=64,
                default_groove="Ballad",
                repertoire_tags=[
                    "Acoustic",
                    "MTV Unplugged",
                    "Pop",
                    "Ballad",
                    "Folk Pop",
                ],
                acoustic_unplugged=True,
            ),
            chart_status="practice_level_verified",
        ),
        _s(
            "I Want It That Way",
            "Backstreet Boys",
            "Pop",
            "Em",
            {
                "Intro": ["Em", "C", "G"],
                "Verse 1": ["Em", "C", "G"],
                "Chorus 1": ["C", "D", "Em"],
            },
            composer="Max Martin & Andreas Carlsson",
            extensions=_ext(
                default_bpm=99,
                default_groove="Ballad",
                vocal_showcase=True,
                repertoire_tags=["Vocal Showcase", "Boy Band", "90s Pop"],
            ),
            chart_status="practice_level_verified",
        ),
        _s(
            "Baby One More Time",
            "Britney Spears",
            "Pop",
            "Cm",
            {
                "Intro": ["Cm"],
                "Verse 1": ["Cm", "G", "Eb", "Fm"],
            },
            composer="Max Martin",
            extensions=_ext(
                default_bpm=93,
                default_groove="Pop",
                time_signature="4/4",
                repertoire_tags=["Pop", "90s Pop", "Vocal Showcase"],
            ),
            chart_status="practice_level_verified",
        ),
        _s(
            "I Won't Say (I'm in Love)",
            "Disney · Hercules",
            "Pop",
            "C",
            {
                "Verse 1": ["C/G", "Fmaj7/G", "F6/G"],
                "Chorus 1": ["C", "G/C", "C"],
            },
            composer="Alan Menken & David Zippel",
            extensions=_ext(
                default_bpm=92,
                default_groove="Ballad",
                vocal_showcase=True,
                broadway_disney=True,
                repertoire_tags=["Disney", "Broadway", "Musical Theatre"],
            ),
            chart_status="practice_level_verified",
        ),
        _s(
            "How Far I'll Go",
            "Disney · Moana",
            "Pop",
            "E",
            {
                "Verse 1": ["E", "F#m", "C#m", "A"],
                "Chorus A": ["E", "B", "C#m", "A"],
            },
            composer="Lin-Manuel Miranda & Mark Mancina",
            extensions=_ext(
                default_bpm=84,
                default_groove="Ballad",
                vocal_showcase=True,
                broadway_disney=True,
                disney_ballad=True,
                repertoire_tags=["Disney", "Musical Theatre", "Inspirational Ballad"],
            ),
            chart_status="practice_level_verified",
        ),
        _s(
            "Blue Bossa",
            "Kenny Dorham",
            "Jazz",
            "Cm",
            {
                "Section A": ["Cm7", "Cm7", "Fm7", "Fm7", "Dm7b5", "G7#5", "Cm7", "Cm7"],
                "Section B": ["Ebm7", "Ab7", "Dbmaj7", "Dbmaj7", "Dm7b5", "G7", "Cm7", "Cm7"],
            },
            composer="Kenny Dorham",
            extensions=_ext(
                additional_genres=["Latin"],
                default_bpm=135,
                default_groove="Bossa nova",
                jazz_standard_flagship=True,
                repertoire_tags=[
                    "Jazz Standard",
                    "Bossa Nova",
                    "Latin Jazz",
                    "Improvisation Study",
                    "Essential Jazz Repertoire",
                ],
            ),
            chart_status="practice_level_verified",
        ),
        _s("All of Me", "Jazz Standard", "Jazz", "C", {
            # ABAC, 8 bars each, two bars per chord in A and B (the old chart
            # held one bar per chord, i.e. half-speed, and mixed A2 into B).
            "A": ["Cmaj7", "Cmaj7", "E7", "E7", "A7", "A7", "Dm7", "Dm7"],
            "B": ["E7", "E7", "Am7", "Am7", "D7", "D7", "Dm7", "G7"],
            "A2": ["Cmaj7", "Cmaj7", "E7", "E7", "A7", "A7", "Dm7", "Dm7"],
            "C": ["F6", "Fm6", "Em7", "A7", "Dm7", "G7", "C6|Ebdim7", "Dm7|G7"],
        }, composer="Gerald Marks & Seymour Simons",
          section_order=["A", "B", "A2", "C"],
          chart_versions={
              # Explicit Beginner keeps the secondary dominants (E7 A7 D7) and
              # the passing Ebdim that the derived triad chart would flatten.
              "Beginner": {
                  "A": ["C", "C", "E7", "E7", "A7", "A7", "Dm", "Dm"],
                  "B": ["E7", "E7", "Am", "Am", "D7", "D7", "Dm", "G7"],
                  "A2": ["C", "C", "E7", "E7", "A7", "A7", "Dm", "Dm"],
                  "C": ["F", "Fm", "Em", "A7", "Dm", "G7", "C|Ebdim", "Dm|G7"],
              },
              "Intermediate": {
                  "A": ["Cmaj7", "Cmaj7", "E7", "E7", "A7", "A7", "Dm7", "Dm7"],
                  "B": ["E7", "E7", "Am7", "Am7", "D7", "D7", "Dm7", "G7"],
                  "A2": ["Cmaj7", "Cmaj7", "E7", "E7", "A7", "A7", "Dm7", "Dm7"],
                  "C": ["F6", "Fm6", "Em7", "A7", "Dm7", "G7", "C6|Ebdim7", "Dm7|G7"],
              },
              "Advanced": {
                  "A": ["Cmaj7", "Cmaj7", "E7", "E7", "A7", "A7", "Dm7", "Dm7"],
                  "B": ["E7", "E7", "Am7", "Am7", "D7", "D7", "Dm7", "G7"],
                  "A2": ["Cmaj7", "Cmaj7", "E7", "E7", "A7", "A7", "Dm7", "Dm7"],
                  "C": ["F6", "Fm6", "Em7", "A7", "Dm7", "G7", "C6|Ebdim7", "Dm7|G7"],
              },
          },
          extensions=_ext(
              arrangement_notes=(
                  "**ABAC**, 32 bars, two bars per chord in A and B. A: "
                  "**Cmaj7 - E7 - A7 - Dm7** (E7 and A7 are secondary "
                  "dominants); B: **E7 - Am7 - D7 - Dm7 | G7**; C: **F6 - Fm6 - "
                  "Em7 - A7 - Dm7 - G7 - C6|Ebdim7 - Dm7|G7**. Bar 27 "
                  "(Em7) and the bar 31-32 turnaround vary by edition. "
                  "default_bpm/default_groove added 2026-12-17 (catalog audit found both "
                  "missing, silently falling back to a neutral 100 BPM Pop groove); 126 and "
                  "Jazz swing are a practice default for this standard."
              ),
              # Beginner would otherwise keep only A and B and stop on a
              # dominant; the C section carries the Fm6 and resolution.
              full_form_levels=["Beginner"],
              default_bpm=126,
              default_groove="Jazz swing",
          ),
          chart_status="practice_level_verified"),
        _s("Fly Me to the Moon", "Bart Howard", "Jazz", "C", {
            "A Section": ["Am7", "Dm7", "G7", "Cmaj7", "Fmaj7", "Bm7b5", "E7", "Am7"],
            "B Section": ["Dm7", "G7", "Cmaj7", "A7", "Dm7", "G7", "Cmaj7", "E7"],
        }, composer="Bart Howard"),
        _s("So What", "Miles Davis", "Jazz", "Dm", {
            # AABA, 8 bars each (Dm7 / Ebm7): the second A was missing.
            "A Section": ["Dm7"] * 8,
            "A2": ["Dm7"] * 8,
            "Bridge": ["Ebm7"] * 8,
            "Final A": ["Dm7"] * 8,
        }, composer="Miles Davis",
          section_order=["A Section", "A2", "Bridge", "Final A"],
          extensions=_ext(
              arrangement_notes=(
                  "**AABA**, 32 bars: A Section and A2 on **Dm7**, Bridge on "
                  "**Ebm7** (the whole chorus shifts up a half step), Final A "
                  "back on **Dm7**. Each chord holds the full 8 bars. The "
                  "rubato piano/bass introduction is not charted. "
                  "default_bpm/default_groove added 2026-12-17 (catalog audit found both "
                  "missing, silently falling back to a neutral 100 BPM Pop groove); the "
                  "Kind of Blue recording's medium-up swing feel is commonly cited around "
                  "136-140, 136 is used here."
              ),
              # Beginner would otherwise keep only the first two A sections and
              # lose the Ebm7 bridge, the defining harmonic move.
              full_form_levels=["Beginner"],
              default_bpm=136,
              default_groove="Jazz swing",
          )),
        _s("Take the A Train", "Duke Ellington", "Jazz", "C", {
            # AABA, 32 bars. A (first ending) turns around on G7; A2 (second
            # ending) goes Cmaj7 | C7 into the F bridge; A3 closes on Cmaj7.
            "A Section": ["Cmaj7", "Cmaj7", "D7", "D7", "Dm7", "G7", "Cmaj7", "G7"],
            "A2": ["Cmaj7", "Cmaj7", "D7", "D7", "Dm7", "G7", "Cmaj7", "C7"],
            "B Section": ["Fmaj7", "Fmaj7", "D7", "D7", "Dm7", "G7", "Cmaj7", "G7"],
            "A3": ["Cmaj7", "Cmaj7", "D7", "D7", "Dm7", "G7", "Cmaj7", "Cmaj7"],
        }, composer="Billy Strayhorn",
          section_order=["A Section", "A2", "B Section", "A3"],
          chart_versions={
              # Explicit Beginner keeps the D7 (II7) and C7 dominants that the
              # derived triad version would flatten to plain D / C.
              "Beginner": {
                  "A Section": ["C", "C", "D7", "D7", "Dm", "G7", "C", "G7"],
                  "A2": ["C", "C", "D7", "D7", "Dm", "G7", "C", "C7"],
                  "B Section": ["F", "F", "D7", "D7", "Dm", "G7", "C", "G7"],
                  "A3": ["C", "C", "D7", "D7", "Dm", "G7", "C", "C"],
              },
              "Intermediate": {
                  "A Section": ["Cmaj7", "Cmaj7", "D7", "D7", "Dm7", "G7", "Cmaj7", "G7"],
                  "A2": ["Cmaj7", "Cmaj7", "D7", "D7", "Dm7", "G7", "Cmaj7", "C7"],
                  "B Section": ["Fmaj7", "Fmaj7", "D7", "D7", "Dm7", "G7", "Cmaj7", "G7"],
                  "A3": ["Cmaj7", "Cmaj7", "D7", "D7", "Dm7", "G7", "Cmaj7", "Cmaj7"],
              },
              "Advanced": {
                  "A Section": ["Cmaj7", "Cmaj7", "D7", "D7", "Dm7", "G7", "Cmaj7", "G7"],
                  "A2": ["Cmaj7", "Cmaj7", "D7", "D7", "Dm7", "G7", "Cmaj7", "C7"],
                  "B Section": ["Fmaj7", "Fmaj7", "D7", "D7", "Dm7", "G7", "Cmaj7", "G7"],
                  "A3": ["Cmaj7", "Cmaj7", "D7", "D7", "Dm7", "G7", "Cmaj7", "Cmaj7"],
              },
          },
          extensions=_ext(
              arrangement_notes=(
                  "**AABA**, 32 bars: A (first-ending turnaround on G7), A2 "
                  "(second ending **Cmaj7 | C7** into the bridge), Bridge on "
                  "**Fmaj7** then the **D7 - Dm7 - G7** return, and a final A "
                  "that resolves to **Cmaj7**. D7 is often colored #11 or b5. "
                  "default_bpm/default_groove added 2026-12-17 (catalog audit found both "
                  "missing, silently falling back to a neutral 100 BPM Pop groove). This "
                  "tune is played across a very wide tempo range depending on the band "
                  "(big-band readings often 160-190+); 160 is used here as a moderate "
                  "combo/practice tempo, not a claim about any single recording."
              ),
              full_form_levels=["Beginner"],
              default_bpm=160,
              default_groove="Jazz swing",
          )),
        _s("There Will Never Be Another You", "Harry Warren", "Jazz", "Eb", {
            # 32-bar ABAC. The old chart was 16 bars whose "A Section" ran
            # Ebmaj7 Cm7 Fm7 Bb7 Gm7 C7 Fm7 Bb7 - a I-vi-ii-V turnaround, not
            # this tune. The real A holds the tonic two bars and goes to the
            # ii7b5-V of the relative minor in bars 3-4.
            "A1": ["Ebmaj7", "Ebmaj7", "Dm7b5", "G7b9",
                   "Cm7", "Cm7", "Bbm7", "Eb7"],
            "B": ["Abmaj7", "Db7#11", "Ebmaj7", "Cm7",
                  "F7", "F7", "Fm7", "Bb7"],
            # Identical to A1. The reference states the two A sections are the
            # same, and both of its presentations give the same changes for
            # bars 1-8 and 17-24.
            "A2": ["Ebmaj7", "Ebmaj7", "Dm7b5", "G7b9",
                   "Cm7", "Cm7", "Bbm7", "Eb7"],
            # C turns the B material into the final cadence: from bar 28 the
            # harmonic rhythm doubles to two chords a bar, which is the point
            # of the C section and the reason it is not a second B.
            "C": ["Abmaj7", "Db7#11", "Ebmaj7", "Am7b5|D7",
                  "Ebmaj7|Ab7", "Gm7|C7", "Fm7|Bb7", "Eb6|Bb7"],
        }, composer="Harry Warren",
          section_order=["A1", "B", "A2", "C"],
          chart_versions={
              # Every level keeps all 32 bars and every chord change: the form
              # IS the tune, and the C section's doubled harmonic rhythm is what
              # distinguishes it from B. Only chord QUALITIES are simplified -
              # maj7 and 6 to major, m7 to minor, m7b5 to minor, the altered
              # dominants to plain sevenths.
              "Beginner": {
                  "A1": ["Eb", "Eb", "Dm", "G7", "Cm", "Cm", "Bbm", "Eb7"],
                  "B": ["Ab", "Db7", "Eb", "Cm", "F7", "F7", "Fm", "Bb7"],
                  "A2": ["Eb", "Eb", "Dm", "G7", "Cm", "Cm", "Bbm", "Eb7"],
                  "C": ["Ab", "Db7", "Eb", "Am|D7",
                        "Eb|Ab7", "Gm|C7", "Fm|Bb7", "Eb|Bb7"],
              },
              # Intermediate keeps the sevenths and the half-diminished chords,
              # and reduces only the stacked alterations (b9, #11).
              "Intermediate": {
                  "A1": ["Ebmaj7", "Ebmaj7", "Dm7b5", "G7",
                         "Cm7", "Cm7", "Bbm7", "Eb7"],
                  "B": ["Abmaj7", "Db7", "Ebmaj7", "Cm7",
                        "F7", "F7", "Fm7", "Bb7"],
                  "A2": ["Ebmaj7", "Ebmaj7", "Dm7b5", "G7",
                         "Cm7", "Cm7", "Bbm7", "Eb7"],
                  "C": ["Abmaj7", "Db7", "Ebmaj7", "Am7b5|D7",
                        "Ebmaj7|Ab7", "Gm7|C7", "Fm7|Bb7", "Eb6|Bb7"],
              },
              "Advanced": {
                  "A1": ["Ebmaj7", "Ebmaj7", "Dm7b5", "G7b9",
                         "Cm7", "Cm7", "Bbm7", "Eb7"],
                  "B": ["Abmaj7", "Db7#11", "Ebmaj7", "Cm7",
                        "F7", "F7", "Fm7", "Bb7"],
                  "A2": ["Ebmaj7", "Ebmaj7", "Dm7b5", "G7b9",
                         "Cm7", "Cm7", "Bbm7", "Eb7"],
                  "C": ["Abmaj7", "Db7#11", "Ebmaj7", "Am7b5|D7",
                        "Ebmaj7|Ab7", "Gm7|C7", "Fm7|Bb7", "Eb6|Bb7"],
              },
          },
          extensions=_ext(
              time_signature="4/4",
              # Without this the level resolver abridges the shorter levels by
              # dropping sections, which misrepresents a tune whose shape is
              # ABAC - B and C share an opening and differ at the cadence, so
              # dropping either loses the point.
              full_form_levels=["Beginner", "Intermediate"],
              arrangement_notes=(
                  "**There Will Never Be Another You** - Harry Warren, 1942. "
                  "**Eb major**, **32-bar ABAC** (8+8+8+8). Reference "
                  "arrangement: the iReal Pro chart catalogued at "
                  "jazzchanges.app/there-will-never-be-another-you, which that "
                  "page derives from Chet Baker's 1954 opening chorus (Weimar "
                  "Jazz Database) moved from the record's F to Eb. Kept "
                  "consistent rather than blended with fake-book variants, which "
                  "that page notes differ in the last four bars. "
                  "HARMONY CORRECTED (W22): the old 16-bar chart opened "
                  "**Ebmaj7 Cm7 Fm7 Bb7** - a I-vi-ii-V turnaround belonging to "
                  "no part of this tune. The A section holds the **tonic for two "
                  "bars** and moves to **Dm7b5-G7**, the ii7b5-V of the relative "
                  "minor, in bars 3-4, then Cm7 for two bars and Bbm7-Eb7 into "
                  "the IV. B and C both open **Abmaj7 Db7#11 Ebmaj7**; they part "
                  "company at bar 28, where C doubles to **two chords a bar** for "
                  "the final cadence. "
                  "SOURCE CONSISTENCY: the reference page renders that one iReal "
                  "chart **two ways**, and they disagree - the chart graphic "
                  "gives **G7b9** (bars 4 and 20) and **Db7#11** (bars 10 and "
                  "26), while its bar-by-bar text list gives G7 and Db9#11. The "
                  "**chart graphic is used throughout**, so the two A sections "
                  "are identical, as that page states they are. The Chet Baker "
                  "transcription named above supplies the page's harmonic "
                  "basis but **no chord labels of its own**, so it is not a "
                  "second source for these chords and nothing is taken from it. "
                  "**Tempo and groove are still unset** and are not "
                  "source-verified here. No melody is reproduced; not checked by "
                  "ear. **default_bpm/default_groove added 2026-12-17** (catalog audit "
                  "found both missing, which was silently falling back to a neutral "
                  "100 BPM Pop groove): a medium swing of 152 is used as a practice "
                  "tempo, still not source-verified."
              ),
              chart_confidence={"chords": "medium-high", "timing": "medium",
                                "tempo": "practice-default"},
              default_bpm=152,
              default_groove="Jazz swing",
          )),
        _s("All the Things You Are", "Jazz Standard", "Jazz", "Ab", {
            "A": ["Fm7", "Bbm7", "Eb7", "Abmaj7"],
            "B": ["Fm7", "Bbm7", "Eb7", "Abmaj7"],
            "A2": ["Dbm7", "Gb7", "Bmaj7", "Emaj7"],
            "C": ["Fm7", "Dm7", "G7", "Cmaj7"],
        }, composer="Jerome Kern · Oscar Hammerstein II",
          extensions=_ext(
              default_bpm=72,
              # A bebop-repertoire flagship jazz standard is swung, not a
              # ballad -- "Ballad" here was a metadata error (likely a
              # copy/paste default) that conflicted with this song's own
              # jazz_standard_flagship/Bebop tags below.
              default_groove="Jazz swing",
              jazz_standard_flagship=True,
              repertoire_tags=[
                  "Jazz Standard",
                  "Essential Repertoire",
                  "Improvisation",
                  "Bebop",
              ],
          ),
          chart_status="practice_level_verified"),
        _s("All the Things You Are", "Jerome Kern", "Jazz", "Ab", {
            "A": ["Fm7", "Bbm7", "Eb7", "Abmaj7"],
            "C": ["Fm7", "Dm7", "G7", "Cmaj7"],
        }, composer="Jerome Kern · Oscar Hammerstein II",
          extensions=_ext(default_groove="Jazz swing"),
          chart_status="practice_level_verified"),
        # Body and Soul - Johnny Green, 1930. Db major, 32-bar AABA, 8+8+8+8.
        # Reference arrangement: the iReal Pro chart (Jazz 1460 playlist) as
        # catalogued at jazzchanges.app/body-and-soul, chosen as ONE consistent
        # source. The same page carries a Coleman Hawkins 1939 transcription
        # (Weimar Jazz Database) which reharmonises heavily and has one garbled
        # bar; its substitutions are deliberately NOT mixed in here.
        #
        # The A section opens on Ebm7 - ii of Db, not the tonic - with the
        # ii-V-I landing in bars 2-3 and again in bars 7-8. The bridge modulates
        # to D major, then through C, and the last bridge bar turns back to Db.
        # The Library of Congress National Recording Preservation Board essay on
        # the tune independently describes the same Eb-minor opening in a
        # Db-major setting with the bridge in D.
        #
        # One chord cell = one bar. The source gives chords per bar but NOT beat
        # positions, so: two-chord bars split the bar equally (2+2) and four-chord
        # bars take a beat each, both of which are the standard readings; the
        # three-chord bars use the conventional 2+1+1 and are the only places
        # where a beat division is inferred rather than given.
        #
        # Bar 8 is the first ending, leading back to the second A; bar 16 is the
        # second ending, which sets up D major for the bridge. Bar 32 is the
        # tonic resolution - the source does not give a turnaround for the final
        # bar, so none is added.
        _s("Body and Soul", "Jazz Standard", "Jazz", "Db", {
            "A1": ["Ebm7|Bb7b13", "Ebm7|Ab7", "Dbmaj7|Gb7", "Fm7|Edim7",
                   "Ebm7|Ebm7/Db", "Cm7b5|F7b9", "Bbm7:2|Ebm7:1|Ab7:1",
                   "Db6|Gb7|Fm7b5|Bb7"],
            "A2": ["Ebm7|Bb7b13", "Ebm7|Ab7", "Dbmaj7|Gb7", "Fm7|Edim7",
                   "Ebm7|Ebm7/Db", "Cm7b5|F7b9", "Bbm7:2|Ebm7:1|Ab7:1",
                   "Db6:2|Em7:1|A7:1"],
            "Bridge": ["Dmaj7|Em7", "Dmaj7/F#:2|Gm7:1|C7:1",
                       "F#m7|Bm7|Em7|A7", "Dmaj7",
                       "Dm7|G7", "Em7|Ebdim7", "Dm7|G7", "C7:2|B7:1|Bb7:1"],
            "A3": ["Ebm7|Bb7b13", "Ebm7|Ab7", "Dbmaj7|Gb7", "Fm7|Edim7",
                   "Ebm7|Ebm7/Db", "Cm7b5|F7b9", "Bbm7:2|Ebm7:1|Ab7:1", "Db6"],
        }, composer="Johnny Green",
          section_order=["A1", "A2", "Bridge", "A3"],
          chart_versions={
              # Beginner keeps the complete 32-bar chorus - dropping an A section
              # would misrepresent a tune whose whole shape is AABA - and
              # simplifies the chord QUALITIES instead: maj7 and 6 to major, m7
              # to minor, m7b5 to minor, the altered dominants to plain sevenths,
              # and the slash bass dropped. Every chord change is kept, because
              # the harmonic rhythm is the tune.
              "Beginner": {
                  "A1": ["Ebm|Bb7", "Ebm|Ab7", "Db|Gb7", "Fm|Edim",
                         "Ebm|Ebm", "Cm|F7", "Bbm:2|Ebm:1|Ab7:1",
                         "Db|Gb7|Fm|Bb7"],
                  "A2": ["Ebm|Bb7", "Ebm|Ab7", "Db|Gb7", "Fm|Edim",
                         "Ebm|Ebm", "Cm|F7", "Bbm:2|Ebm:1|Ab7:1",
                         "Db:2|Em:1|A7:1"],
                  "Bridge": ["D|Em", "D:2|Gm:1|C7:1", "F#m|Bm|Em|A7", "D",
                             "Dm|G7", "Em|Ebdim", "Dm|G7", "C7:2|B7:1|Bb7:1"],
                  "A3": ["Ebm|Bb7", "Ebm|Ab7", "Db|Gb7", "Fm|Edim",
                         "Ebm|Ebm", "Cm|F7", "Bbm:2|Ebm:1|Ab7:1", "Db"],
              },
              # Intermediate keeps the full structure and the sevenths, and
              # reduces only the stacked alterations (b13, b9) and the inversion.
              "Intermediate": {
                  "A1": ["Ebm7|Bb7", "Ebm7|Ab7", "Dbmaj7|Gb7", "Fm7|Edim7",
                         "Ebm7|Ebm7", "Cm7b5|F7", "Bbm7:2|Ebm7:1|Ab7:1",
                         "Db6|Gb7|Fm7b5|Bb7"],
                  "A2": ["Ebm7|Bb7", "Ebm7|Ab7", "Dbmaj7|Gb7", "Fm7|Edim7",
                         "Ebm7|Ebm7", "Cm7b5|F7", "Bbm7:2|Ebm7:1|Ab7:1",
                         "Db6:2|Em7:1|A7:1"],
                  "Bridge": ["Dmaj7|Em7", "Dmaj7:2|Gm7:1|C7:1",
                             "F#m7|Bm7|Em7|A7", "Dmaj7",
                             "Dm7|G7", "Em7|Ebdim7", "Dm7|G7",
                             "C7:2|B7:1|Bb7:1"],
                  "A3": ["Ebm7|Bb7", "Ebm7|Ab7", "Dbmaj7|Gb7", "Fm7|Edim7",
                         "Ebm7|Ebm7", "Cm7b5|F7", "Bbm7:2|Ebm7:1|Ab7:1", "Db6"],
              },
              "Advanced": {
                  "A1": ["Ebm7|Bb7b13", "Ebm7|Ab7", "Dbmaj7|Gb7", "Fm7|Edim7",
                         "Ebm7|Ebm7/Db", "Cm7b5|F7b9", "Bbm7:2|Ebm7:1|Ab7:1",
                         "Db6|Gb7|Fm7b5|Bb7"],
                  "A2": ["Ebm7|Bb7b13", "Ebm7|Ab7", "Dbmaj7|Gb7", "Fm7|Edim7",
                         "Ebm7|Ebm7/Db", "Cm7b5|F7b9", "Bbm7:2|Ebm7:1|Ab7:1",
                         "Db6:2|Em7:1|A7:1"],
                  "Bridge": ["Dmaj7|Em7", "Dmaj7/F#:2|Gm7:1|C7:1",
                             "F#m7|Bm7|Em7|A7", "Dmaj7",
                             "Dm7|G7", "Em7|Ebdim7", "Dm7|G7",
                             "C7:2|B7:1|Bb7:1"],
                  "A3": ["Ebm7|Bb7b13", "Ebm7|Ab7", "Dbmaj7|Gb7", "Fm7|Edim7",
                         "Ebm7|Ebm7/Db", "Cm7b5|F7b9", "Bbm7:2|Ebm7:1|Ab7:1",
                         "Db6"],
              },
          },
          extensions=_ext(
              default_bpm=76,
              default_groove="Ballad",
              time_signature="4/4",
              # Keep the complete 32-bar chorus at every level. Without this the
              # level resolver abridges Beginner to 16 bars by dropping two A
              # sections, which misrepresents a tune whose shape IS AABA; the
              # Beginner chart simplifies chord qualities instead.
              full_form_levels=["Beginner"],
              arrangement_notes=(
                  "**Body and Soul** - Johnny Green, 1930. **Db major**, "
                  "**32-bar AABA** (8+8+8+8), ballad. Reference arrangement: the "
                  "iReal Pro chart catalogued at jazzchanges.app, kept consistent "
                  "rather than blended with the Coleman Hawkins 1939 "
                  "reharmonisation on the same page. The A section opens on "
                  "**Ebm7** (ii), not the tonic, with the ii-V-I in bars 2-3 and "
                  "7-8; the **bridge modulates to D major**, passes through C, and "
                  "turns back to Db in its last bar. Most bars carry two chords, "
                  "bars 8 and 19 carry four, and bars 7, 16, 18 and 24 carry "
                  "three. The source gives chords per bar but not beat positions: "
                  "two-chord bars split 2+2 and four-chord bars a beat each (both "
                  "standard), while the three-chord bars use the conventional "
                  "2+1+1 and are the only inferred divisions. Tempo is not "
                  "source-verified. No melody is reproduced; not checked by ear."
              ),
              chart_confidence={"chords": "medium-high", "timing": "medium",
                                "form": "high", "groove": "low"},
              chart_sources=(
                  "jazzchanges.app/body-and-soul (iReal Pro chart from the Jazz "
                  "1460 playlist, bar by bar; the same page's Coleman Hawkins "
                  "1939 transcription was read but deliberately not merged); "
                  "Library of Congress National Recording Preservation Board "
                  "essay on the tune for the Db-major setting, the Eb-minor "
                  "opening and the D-major bridge; jazzstandards.com for the "
                  "32-bar AABA form. No score was copied and no melody is "
                  "reproduced; not checked by ear."
              ),
          )),
        _s("Confirmation", "Charlie Parker", "Jazz", "F", {
            # AABA, 32 bars, F major, bebop.  The first four bars of each A walk down ii-V pairs (Em7b5|A7 a half step
            # under the tonic, Dm7|G7, Cm7|F7); bars 5-6 repeat the idea from the IV (Fm7|Bb7, Am7b5|D7); bar 7 is G7
            # (II7) in the FIRST A and Gm7|C7 in the second and last A; bar 8 is C7 (first A, turnaround) or Fmaj7.  The bridge
            # moves by ii-V-I to Bb (Cm7, F7, Bbmaj7 x2) and to Db (Ebm7, Ab7, Dbmaj7), then Gm7|C7 back to F.
            "A": ["Fmaj7", "Em7b5|A7", "Dm7|G7", "Cm7|F7", "Fm7|Bb7", "Am7b5|D7", "G7", "C7"],
            "A2": ["Fmaj7", "Em7b5|A7", "Dm7|G7", "Cm7|F7", "Fm7|Bb7", "Am7b5|D7", "Gm7|C7", "Fmaj7"],
            "Bridge": ["Cm7", "F7", "Bbmaj7", "Bbmaj7", "Ebm7", "Ab7", "Dbmaj7", "Gm7|C7"],
            "A3": ["Fmaj7", "Em7b5|A7", "Dm7|G7", "Cm7|F7", "Fm7|Bb7", "Am7b5|D7", "Gm7|C7", "Fmaj7"],
        }, composer="Charlie Parker",
          section_order=["A", "A2", "Bridge", "A3"],
          chart_versions={
              # Beginner: one complete chorus with triads/dominant sevenths (half-diminished -> minor triad, maj7 -> major).
              "Beginner": {
                  "A": ["F", "Em|A7", "Dm|G7", "Cm|F7", "Fm|Bb7", "Am|D7", "G7", "C7"],
                  "A2": ["F", "Em|A7", "Dm|G7", "Cm|F7", "Fm|Bb7", "Am|D7", "Gm|C7", "F"],
                  "Bridge": ["Cm", "F7", "Bb", "Bb", "Ebm", "Ab7", "Db", "Gm|C7"],
                  "A3": ["F", "Em|A7", "Dm|G7", "Cm|F7", "Fm|Bb7", "Am|D7", "Gm|C7", "F"],
              },
              # Intermediate keeps the full harmonic structure (the chart carries no stacked alterations to reduce).
              "Intermediate": {
                  "A": ["Fmaj7", "Em7b5|A7", "Dm7|G7", "Cm7|F7", "Fm7|Bb7", "Am7b5|D7", "G7", "C7"],
                  "A2": ["Fmaj7", "Em7b5|A7", "Dm7|G7", "Cm7|F7", "Fm7|Bb7", "Am7b5|D7", "Gm7|C7", "Fmaj7"],
                  "Bridge": ["Cm7", "F7", "Bbmaj7", "Bbmaj7", "Ebm7", "Ab7", "Dbmaj7", "Gm7|C7"],
                  "A3": ["Fmaj7", "Em7b5|A7", "Dm7|G7", "Cm7|F7", "Fm7|Bb7", "Am7b5|D7", "Gm7|C7", "Fmaj7"],
              },
              "Advanced": {
                  "A": ["Fmaj7", "Em7b5|A7", "Dm7|G7", "Cm7|F7", "Fm7|Bb7", "Am7b5|D7", "G7", "C7"],
                  "A2": ["Fmaj7", "Em7b5|A7", "Dm7|G7", "Cm7|F7", "Fm7|Bb7", "Am7b5|D7", "Gm7|C7", "Fmaj7"],
                  "Bridge": ["Cm7", "F7", "Bbmaj7", "Bbmaj7", "Ebm7", "Ab7", "Dbmaj7", "Gm7|C7"],
                  "A3": ["Fmaj7", "Em7b5|A7", "Dm7|G7", "Cm7|F7", "Fm7|Bb7", "Am7b5|D7", "Gm7|C7", "Fmaj7"],
              },
          },
          extensions=_ext(
              arrangement_notes=(
                  "**AABA**, 32 bars, **4/4**, **F major**, bebop (recordings run about 209 bpm and up; the default tempo "
                  "here is a practice tempo). A: **Fmaj7 - Em7b5|A7 - Dm7|G7 - Cm7|F7 - Fm7|Bb7 - Am7b5|D7** then **G7 - C7** "
                  "(first A) or **Gm7|C7 - Fmaj7** (second and last A). Bridge: ii-V-I to **Bb** (Cm7 F7 Bbmaj7) and to **Db** "
                  "(Ebm7 Ab7 Dbmaj7), then **Gm7|C7**. Sources agree on the structure; published sheets differ in A bars 5, 6 "
                  "and 8 and some versions add C7b9 / Gm7 C7alt turnarounds, which are not used here. Chart is one complete "
                  "chorus; playback repeats it for practice."
              ),
              default_bpm=176,
              default_groove="Jazz swing",
              time_signature="4/4",
              form="AABA (32 bars)",
              full_form_levels=["Beginner"],
              jazz_standard_flagship=True,
              repertoire_tags=["Jazz Standard", "Bebop", "Charlie Parker", "ii-V-I Progressions", "Essential Repertoire", "Improvisation"],
              chart_confidence={"chords": "medium-high", "timing": "medium", "form": "high", "groove": "low"},
              chart_sources=(
                  "jazzchanges.app (changes taken from Michael Brecker's solo on Chick Corea's Three Quartets); a guitar "
                  "transcription of the head; Jazzadvice's measure-by-measure analysis (ii-V walk-down, IV7 at bar 5, II7 "
                  "at bar 7 of the first A, bridge ii-V-Is to Bb and Db). No score was used or copied; not checked by ear."
              ),
          )),
        _s("I'll Remember April", "Gene de Paul", "Jazz", "G", {
            # ABA, 48 bars (three 16-bar sections), G major.  Each A: Gmaj7 x4, Gm7 x4 (major to parallel minor), then
            # Am7 D7 Bm7b5 E7b9 Am7 D7 Gmaj7 Gmaj7.  The bridge starts a false key change to Bb major (Cm7 F7 Bbmaj7 x2, twice),
            # returns to G (Am7 D7 Gmaj7 x2) and touches E major (F#m7 B7 Emaj7) before Am7|D7 leads back to the last A.
            "A": ["Gmaj7", "Gmaj7", "Gmaj7", "Gmaj7", "Gm7", "Gm7", "Gm7", "Gm7", "Am7", "D7", "Bm7b5", "E7b9", "Am7", "D7", "Gmaj7", "Gmaj7"],
            "Bridge": ["Cm7", "F7", "Bbmaj7", "Bbmaj7", "Cm7", "F7", "Bbmaj7", "Bbmaj7", "Am7", "D7", "Gmaj7", "Gmaj7", "F#m7", "B7", "Emaj7", "Am7|D7"],
            "A2": ["Gmaj7", "Gmaj7", "Gmaj7", "Gmaj7", "Gm7", "Gm7", "Gm7", "Gm7", "Am7", "D7", "Bm7b5", "E7b9", "Am7", "D7", "Gmaj7", "Gmaj7"],
        }, composer="Gene de Paul · Patricia Johnston · Don Raye",
          section_order=["A", "Bridge", "A2"],
          chart_versions={
              # Beginner: ONE complete 48-bar chorus (all three sections) with triads and dominant sevenths.
              "Beginner": {"A": ["G", "G", "G", "G", "Gm", "Gm", "Gm", "Gm", "Am", "D7", "Bm", "E7", "Am", "D7", "G", "G"], "Bridge": ["Cm", "F7", "Bb", "Bb", "Cm", "F7", "Bb", "Bb", "Am", "D7", "G", "G", "F#m", "B7", "E", "Am|D7"], "A2": ["G", "G", "G", "G", "Gm", "Gm", "Gm", "Gm", "Am", "D7", "Bm", "E7", "Am", "D7", "G", "G"]},
              # Intermediate: full structure, E7b9 reduced to E7.
              "Intermediate": {"A": ["Gmaj7", "Gmaj7", "Gmaj7", "Gmaj7", "Gm7", "Gm7", "Gm7", "Gm7", "Am7", "D7", "Bm7b5", "E7", "Am7", "D7", "Gmaj7", "Gmaj7"], "Bridge": ["Cm7", "F7", "Bbmaj7", "Bbmaj7", "Cm7", "F7", "Bbmaj7", "Bbmaj7", "Am7", "D7", "Gmaj7", "Gmaj7", "F#m7", "B7", "Emaj7", "Am7|D7"], "A2": ["Gmaj7", "Gmaj7", "Gmaj7", "Gmaj7", "Gm7", "Gm7", "Gm7", "Gm7", "Am7", "D7", "Bm7b5", "E7", "Am7", "D7", "Gmaj7", "Gmaj7"]},
              "Advanced": {"A": ["Gmaj7", "Gmaj7", "Gmaj7", "Gmaj7", "Gm7", "Gm7", "Gm7", "Gm7", "Am7", "D7", "Bm7b5", "E7b9", "Am7", "D7", "Gmaj7", "Gmaj7"], "Bridge": ["Cm7", "F7", "Bbmaj7", "Bbmaj7", "Cm7", "F7", "Bbmaj7", "Bbmaj7", "Am7", "D7", "Gmaj7", "Gmaj7", "F#m7", "B7", "Emaj7", "Am7|D7"], "A2": ["Gmaj7", "Gmaj7", "Gmaj7", "Gmaj7", "Gm7", "Gm7", "Gm7", "Gm7", "Am7", "D7", "Bm7b5", "E7b9", "Am7", "D7", "Gmaj7", "Gmaj7"]},
          },
          extensions=_ext(
              arrangement_notes=(
                  "**ABA**, **48 bars** (16 + 16 + 16), **4/4**, **G major**. Some online charts show only 32 bars; this chart "
                  "is the complete form. A: **Gmaj7** x4, **Gm7** x4, **Am7 - D7 - Bm7b5 - E7b9 - Am7 - D7 - Gmaj7 - Gmaj7**. "
                  "Bridge: **Cm7 - F7 - Bbmaj7** x2 (false key change to Bb), **Am7 - D7 - Gmaj7**, **F#m7 - B7 - Emaj7** "
                  "(a visit to E major), then **Am7|D7**. Variants not used: G6 in place of some Gmaj7 bars, Gm6 in the "
                  "Gm7 bars, Am7b5 at bar 9. Modern performances often play a Latin-feel vamp as an introduction and ending and "
                  "for the first eight bars of each A, then swing; that feel change is arrangement-dependent and is NOT "
                  "charted or switched here (the backing is straight swing; no intro or ending is invented)."
              ),
              default_bpm=160,
              default_groove="Jazz swing",
              time_signature="4/4",
              form="ABA (48 bars)",
              full_form_levels=["Beginner"],
              jazz_standard_flagship=True,
              repertoire_tags=["Jazz Standard", "Swing", "Great American Songbook", "ii-V-I Progressions", "Essential Repertoire", "Improvisation"],
              chart_confidence={"chords": "medium-high", "timing": "medium", "form": "high", "groove": "low"},
              chart_sources=(
                  "Jazzomat Weimar transcriptions of Clifford Brown's and Sonny Rollins's solos (chord changes per bar, 48-bar "
                  "A-B-A); jazzstandards.com harmonic analysis (false key change to Bb, apparent E major, return via Am7-D7); "
                  "Jazzadvice (ABA, 48 bars, four bars of Gmaj7 opening). No score was used or copied; not checked by ear."
              ),
          )),
        _s("Misty", "Erroll Garner", "Jazz", "Eb", {
            # AABA, 32 bars. The A section has the signature Abmaj7 and the
            # Abm7|Db7 backdoor ii-V; first ending (Gm7|C7, Fm7|Bb7) leads back
            # to the repeat, second ending (Eb6) closes. The earlier 16-bar
            # chart omitted both and the first four bridge bars.
            "A": ["Ebmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Ebmaj7|Cm7", "Fm7|Bb7", "Gm7|C7", "Fm7|Bb7"],
            "A2": ["Ebmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Ebmaj7|Cm7", "Fm7|Bb7", "Eb6", "Eb6"],
            "Bridge": ["Bbm7", "Eb7", "Abmaj7", "Abmaj7", "Am7", "D7", "Gm7|C7", "Fm7|Bb7"],
            "A3": ["Ebmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Ebmaj7|Cm7", "Fm7|Bb7", "Eb6", "Eb6"],
        }, composer="Erroll Garner",
          section_order=["A", "A2", "Bridge", "A3"],
          chart_versions={
              # Explicit Beginner keeps Eb7, Db7, Bb7, C7 and D7 as dominants
              # instead of the derived plain triads.
              "Beginner": {
                  "A": ["Eb", "Bbm|Eb7", "Ab", "Abm|Db7", "Eb|Cm", "Fm|Bb7", "Gm|C7", "Fm|Bb7"],
                  "A2": ["Eb", "Bbm|Eb7", "Ab", "Abm|Db7", "Eb|Cm", "Fm|Bb7", "Eb", "Eb"],
                  "Bridge": ["Bbm", "Eb7", "Ab", "Ab", "Am", "D7", "Gm|C7", "Fm|Bb7"],
                  "A3": ["Eb", "Bbm|Eb7", "Ab", "Abm|Db7", "Eb|Cm", "Fm|Bb7", "Eb", "Eb"],
              },
              "Intermediate": {
                  "A": ["Ebmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Ebmaj7|Cm7", "Fm7|Bb7", "Gm7|C7", "Fm7|Bb7"],
                  "A2": ["Ebmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Ebmaj7|Cm7", "Fm7|Bb7", "Eb6", "Eb6"],
                  "Bridge": ["Bbm7", "Eb7", "Abmaj7", "Abmaj7", "Am7", "D7", "Gm7|C7", "Fm7|Bb7"],
                  "A3": ["Ebmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Ebmaj7|Cm7", "Fm7|Bb7", "Eb6", "Eb6"],
              },
              "Advanced": {
                  "A": ["Ebmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Ebmaj7|Cm7", "Fm7|Bb7", "Gm7|C7", "Fm7|Bb7"],
                  "A2": ["Ebmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Ebmaj7|Cm7", "Fm7|Bb7", "Eb6", "Eb6"],
                  "Bridge": ["Bbm7", "Eb7", "Abmaj7", "Abmaj7", "Am7", "D7", "Gm7|C7", "Fm7|Bb7"],
                  "A3": ["Ebmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Ebmaj7|Cm7", "Fm7|Bb7", "Eb6", "Eb6"],
              },
          },
          extensions=_ext(
              arrangement_notes=(
                  "**AABA**, 32 bars in Eb. A: **Ebmaj7 - Bbm7|Eb7 - Abmaj7 - "
                  "Abm7|Db7 - Ebmaj7|Cm7 - Fm7|Bb7**, then Gm7|C7 - Fm7|Bb7 "
                  "(first ending) or Eb6 (second ending). Bridge: **Bbm7 - "
                  "Eb7 - Abmaj7 - Am7 - D7 - Gm7|C7 - Fm7|Bb7**. The bridge "
                  "bars 6-7 have richer printed variants (D7|F7, Gm7b5|C7b9) "
                  "that are not used here. default_bpm/default_groove added "
                  "2026-12-17 (catalog audit found both missing, silently falling "
                  "back to a neutral 100 BPM Pop groove); this is a slow jazz "
                  "ballad, commonly cited around 60-66 BPM, 63 is used here."
              ),
              # Beginner would otherwise keep only A and A2 and drop the bridge.
              full_form_levels=["Beginner"],
              default_bpm=63,
              default_groove="Ballad",
          ),
          chart_status="practice_level_verified"),
        _s("Satin Doll", "Duke Ellington", "Jazz", "C", {
            "A": ["Dm7|G7", "Dm7|G7", "Em7|A7", "Em7|A7"],
            "B (Bridge)": ["Gm7|C7", "Gm7|C7", "Fmaj7", "Fmaj7"],
            "Turnaround": ["Dm7|G7", "Em7|A7", "Am7|D7", "G7"],
        }, composer="Duke Ellington · Billy Strayhorn · Johnny Mercer",
          extensions=_ext(
              default_bpm=128,
              default_groove="Jazz swing",
              jazz_standard_flagship=True,
              repertoire_tags=["Jazz Standard", "Swing", "Duke Ellington", "Essential Standards"],
          ),
          chart_status="practice_level_verified"),
        # Blue in Green - Davis / Evans, Kind of Blue, 1959. D minor, and a
        # single TEN-bar strain that repeats with no break. Bill Evans's own
        # liner note calls it "a 10-measure circular form"; the chart it
        # replaced was an eight-bar Gm7 / A7#9 vamp, which is neither the right
        # length nor the right harmony.
        #
        # Reference: Henry Martin's lead sheet, Example 1 in his analysis of the
        # tune in the Journal of Jazz Studies vol. 11 no. 1 (2016) roundtable
        # "Circular Thinking", as catalogued at jazzchanges.app/blue-in-green.
        # Martin uses the published version deliberately, because Davis plays
        # the tune freely. The iReal Pro chart on the same page is a 14-bar
        # version with codas and differs at several chords (Dm7 for Dm9, Cm7 for
        # Cm9, E7b13 for E7b9, Dm6 for Dm(maj7), Am7 for Am(maj7)); it is a
        # later reharmonisation and is deliberately NOT merged in here.
        #
        # Key areas move D minor -> Bb -> D minor -> A minor -> D minor. One
        # chord cell = one bar. Only bars 3 and 4 carry two chords, and the
        # source states they share the bar equally, so the division is given
        # rather than inferred. Bar 10 leads straight back to bar 1 with no
        # cadence - that is the "circular" part, so no turnaround is added.
        #
        # The four-bar piano introduction on Kind of Blue is NOT charted: the
        # source says only that it follows bars 3-10 of the head in reduced
        # form, without giving its chords, so writing one would be invention.
        #
        # Opening-chord variants, recorded rather than resolved: Martin gives
        # Gm13; other charts and players use Gm7, Gm6 or Bbmaj7#11, and Evans's
        # trio versions differ from Davis's on this chord.
        _s("Blue in Green", "Miles Davis", "Jazz", "Dm", {
            "Head (10-bar circular form)": [
                "Gm13", "A7#5#9", "Dm9|Db7#5#9", "Cm9|F7b9", "Bbmaj7",
                "A7#5#9", "Dmmaj7", "E7b9", "Ammaj7", "Dm7",
            ],
        }, composer="Miles Davis / Bill Evans",
          section_order=["Head (10-bar circular form)"],
          chart_versions={
              # Beginner keeps all ten bars and both half-bar changes - the form
              # is the piece - and reduces the chord qualities to triads and
              # plain sevenths.
              "Beginner": {
                  "Head (10-bar circular form)": [
                      "Gm", "A7", "Dm|Db7", "Cm|F7", "Bb",
                      "A7", "Dm", "E7", "Am", "Dm",
                  ],
              },
              # Intermediate keeps Martin's chords and reduces only the stacked
              # alterations (#5#9, b9). It does not borrow the iReal variants.
              "Intermediate": {
                  "Head (10-bar circular form)": [
                      "Gm9", "A7", "Dm9|Db7", "Cm9|F7", "Bbmaj7",
                      "A7", "Dmmaj7", "E7", "Ammaj7", "Dm7",
                  ],
              },
              "Advanced": {
                  "Head (10-bar circular form)": [
                      "Gm13", "A7#5#9", "Dm9|Db7#5#9", "Cm9|F7b9", "Bbmaj7",
                      "A7#5#9", "Dmmaj7", "E7b9", "Ammaj7", "Dm7",
                  ],
              },
          },
          extensions=_ext(
              default_bpm=66,
              default_groove="Ballad",
              time_signature="4/4",
              # Ten bars at every level: the circular form is the composition.
              full_form_levels=["Beginner", "Intermediate"],
              arrangement_notes=(
                  "**Blue in Green** - Davis / Evans, *Kind of Blue*, 1959. "
                  "**D minor**, and one **ten-bar circular strain** that repeats "
                  "with no break - Bill Evans's liner note calls it \"a 10-measure "
                  "circular form\". Key areas move D minor - Bb - D minor - A "
                  "minor - D minor. Reference: **Henry Martin's lead sheet** "
                  "(Journal of Jazz Studies 11/1, 2016), not the 14-bar iReal Pro "
                  "reharmonisation. Only bars 3 and 4 carry two chords and the "
                  "source states they split the bar equally. **Bar 10 leads "
                  "straight back to bar 1 with no cadence** - the loop is the "
                  "point, so no turnaround is written. The four-bar piano "
                  "introduction is not charted: the source describes it only as "
                  "bars 3-10 in reduced form and gives no chords. Opening chord "
                  "is contested - Martin gives Gm13, others use Gm7, Gm6 or "
                  "Bbmaj7#11. Tempo is not source-verified. No melody is "
                  "reproduced; not checked by ear."
              ),
              chart_confidence={"chords": "medium-high", "timing": "high",
                                "form": "high", "groove": "low"},
              chart_sources=(
                  "jazzchanges.app/blue-in-green, carrying Henry Martin's lead "
                  "sheet (Example 1, Journal of Jazz Studies vol. 11 no. 1, 2016, "
                  "roundtable 'Circular Thinking') bar by bar, which is the "
                  "reference used here; Bill Evans's Kind of Blue liner note for "
                  "the ten-measure circular form; Larson for the four-bar piano "
                  "introduction following bars 3-10 in reduced form. The iReal "
                  "Pro chart on the same page was read and deliberately not "
                  "merged. No score was copied and no melody is reproduced; not "
                  "checked by ear."
              ),
          )),

        # --- Rock / Funk / Blues anchors ---
        # Minimal shell - the real 10-section arena-rock chart is supplied by
        # _journey_believin_chart_pack() via _core_chart_overrides(). This
        # placeholder only exists so the override has a (title, artist) row
        # to patch; every chart-related field below is fully replaced.
        _s("Don't Stop Believin'", "Journey", "Rock", "E", {
            "Placeholder": ["E"],
        }),
        _s("Superstition", "Stevie Wonder", "Funk", "Eb", {
            "Main Groove": ["Ebm7", "Ebm7", "Ebm7", "Ebm7"],
            "Chorus": ["Ab7", "Gb7", "Ebm7", "Ebm7"],
            "Final Groove": ["Ebm7", "Ebm7", "Ebm7", "Ebm7"],
        }, extensions=_ext(
            full_form_levels=["Beginner"],
            default_bpm=100,
            default_groove="Funk groove",
            arrangement_notes=(
                "default_bpm/default_groove added 2026-12-17 (catalog audit found both "
                "missing, silently falling back to a neutral 100 BPM Pop groove for this "
                "song's iconic clavinet funk riff); 100 BPM and Funk groove are the "
                "commonly-cited practice tempo and obvious groove fit."
            ),
        )),
        _s("Cissy Strut", "The Meters", "Funk", "C", {
            "Main Funk Vamp": ["C7", "C7", "C7", "C7"],
            "Turnaround": ["F7", "Eb7", "C7", "C7"],
        }, extensions=_ext(
            default_bpm=100,
            default_groove="Funk groove",
            arrangement_notes=(
                "default_bpm/default_groove added 2026-12-17 (catalog audit found both "
                "missing, silently falling back to a neutral 100 BPM Pop groove); this "
                "New Orleans funk instrumental's moderate groove is captured by 100 BPM "
                "and Funk groove."
            ),
        )),
        _s("12-Bar Blues in F", "Traditional", "Blues", "F", {
            "Bars 1-4": ["F7", "Bb7", "F7", "F7"],
            "Bars 5-8": ["Bb7", "Bb7", "F7", "F7"],
            "Bars 9-12": ["C7", "Bb7", "F7", "C7"],
        }, extensions=_ext(
            full_form_levels=["Beginner", "Intermediate"],
            default_bpm=96,
            default_groove="Blues groove",
            arrangement_notes=(
                "default_bpm/default_groove added 2026-12-17 (catalog audit found both "
                "missing, silently falling back to a neutral 100 BPM Pop groove). This is "
                "a generic pedagogical 12-bar blues exercise, not tied to any specific "
                "recording, so 96 BPM is simply a sensible medium-shuffle practice tempo "
                "rather than a sourced figure; Blues groove is the obvious fit, already "
                "available in the engine."
            ),
        )),
        *_funk_expansion_songs(),
        *_soul_pop_expansion_songs(),
        *_jazz_blues_expansion_songs(),
        *_jazz_standards_expansion_songs(),
        *_latin_expansion_songs(),
        *_reggae_rock_expansion_songs(),
        *_jewish_catalog_songs(),
        *_jewish_traditional_catalog_songs(),
        _s("Ode to Joy", "Beethoven", "Classical", "D", {
            "Main Theme": ["D", "A", "D", "G", "D", "A", "D"],
            "Practice Variation": ["D", "G", "A", "D"],
        }, composer="Ludwig van Beethoven", extensions=_ext(
            default_bpm=108,
            default_groove="Ballad",
            arrangement_notes=(
                "default_bpm/default_groove added 2026-12-17 (catalog audit found both "
                "missing, silently falling back to a neutral 100 BPM Pop groove). This is "
                "a simplified beginner practice arrangement of the famous melody, not a "
                "performance of the full Ninth Symphony movement (whose own tempo marking, "
                "Presto, applies to a different passage); 108 is a sensible moderate "
                "practice tempo for this melody-only arrangement, and Ballad (a steady, "
                "unhurried feel) is the closest available groove for a piece with no beat "
                "or drum pattern of its own."
            ),
        )),
    ]
    # Apply verified-record replacements FIRST, then core chart overrides LAST so
    # the override always wins. Previously the order was reversed, which caused
    # _apply_requested_verified_records() to silently clobber freshly-overridden
    # rows (e.g. Shallow) with their older verified-record snapshots.
    return _apply_core_chart_overrides(_apply_requested_verified_records(records))
