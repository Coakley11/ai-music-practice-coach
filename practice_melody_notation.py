"""Renders a ``practice_melody_model.PracticeMelody`` as ABC notation.

This is deliberately a thin adapter onto the *existing* ABC pipeline
(``composition_melody_notation.build_abc_from_melody_events`` +
``streamlit_music_practice_app.render_abc``, the same abcjs renderer already
used for the Practice page's Notation/TAB tool) rather than a second
notation system: Composition's melody-event builder already accepts events
shaped as ``{pitch, is_rest, duration_beats}`` dicts with an optional chord
annotation list, which is effectively the event shape this app settled on
for Practice Melody too (see practice_melody_model.py's docstring on why).

The one bridging step needed is pitch spelling: Composition's builder wants
an octave-qualified pitch token (e.g. ``"F#4"``) and falls back to octave 4
if it doesn't find one, while ``MelodyEvent.pitch`` stores only the pitch
*class* spelling (e.g. ``"F#"``) alongside a separate ``midi`` field — so the
octave is derived from ``midi`` here rather than changing the accepted
Slice A event schema.
"""

from __future__ import annotations

import re

from chord_subdivisions import parse_subdivisions
from composition_melody_notation import _duration_to_abc_eighths, build_abc_from_melody_events
from practice_melody_model import MelodySection, PracticeMelody

# The stored MIDI is written pitch with scientific octaves (MIDI 60 = C4). ``build_abc_from_melody_events`` writes
# C4 as ABC "c", which abcjs draws as C5, so without a shift every Practice Melody note was DRAWN an octave above
# the pitch the generator chose (user, 2026-11-29: tenor saxophone melodies looked like altissimo -- a stored F5 at the
# top of the staff was drawn as F6). The Practice notation tool (PRACTICE_ABC_OCTAVE_SHIFT) and Composition
# (COMPOSITION_ABC_OCTAVE_SHIFT) already correct the same thing. Practice Melody has no audio of its own (its score
# follows the backing's playback), so only the drawing was wrong.
PRACTICE_MELODY_ABC_OCTAVE_SHIFT = -1


def _octave_qualified_pitch(pitch: str | None, midi: int | None) -> str:
    if pitch is None or midi is None:
        return "rest"
    octave = midi // 12 - 1
    return f"{pitch}{octave}"


def _section_to_event_dicts(section: MelodySection) -> list[dict[str, object]]:
    return [
        {
            "pitch": _octave_qualified_pitch(event.pitch, event.midi),
            "is_rest": event.is_rest,
            "duration_beats": event.duration_beats,
            # Notation markings (item 10): purely additive ABC decorations
            # (accent/staccato/tenuto, slur parens, dynamics) -- abcjs
            # attaches these to the same note token rather than creating a
            # separate one, so F2's measure/beat-keyed highlight mapping is
            # untouched by adding them here.
            "articulation": event.articulation,
            "slur": event.slur,
            "dynamic": event.dynamic,
        }
        for event in section.events
    ]


def _chords_on_their_own_beats(abc_text: str, sections: list[MelodySection], *, meter: str) -> str:
    """Every chord of a bar is drawn above the beat it starts on, also under a held note.

    The builder hangs a chord symbol on a melody event, so a chord that changes while a note is held had nowhere to
    go and was left out ("Db6|Gb7|Fm7b5|Bb7" was drawn without its Bb7 or its Gb7), and the staff could not light the
    chord Backing was playing. Such a bar keeps its notes and carries its chords on an invisible second voice
    (``& "Db6"x2"Gb7"x2...``). Every other bar is returned exactly as the builder wrote it.
    """
    head, sep, music = abc_text.rpartition("\n")
    bars = music.split("|")
    unit = _duration_to_abc_eighths(1.0, meter=meter)
    index = 0
    for section in sections:
        starts: dict[int, set[float]] = {}
        for event in section.events:
            starts.setdefault(int(event.measure), set()).add(round(float(event.beat), 3))
        beats = float(section.beats_per_measure or 4.0)
        for measure in range(section.measures):
            at, index = index, index + 1
            token = str(section.chords[measure]) if measure < len(section.chords) else ""
            subs = parse_subdivisions(token, beats_per_bar=beats) if token.strip() else []
            if len(subs) < 2 or at >= len(bars):
                continue
            onsets, cursor = [], 0.0
            for sub in subs:
                onsets.append(cursor)
                cursor += float(sub.weight)
            if all(round(o, 3) in starts.get(measure, set()) for o in onsets):
                continue
            # Whole eighths that always add up to the bar, also for three chords in four beats.
            edges = [int(round(o * unit)) for o in onsets] + [int(round(beats * unit))]
            cells = []
            for i, sub in enumerate(subs):
                length = edges[i + 1] - edges[i]
                if length > 0:
                    cells.append(f'"{sub.chord}"x{length if length != 1 else ""}')
            bars[at] = re.sub(r'"[^"]*"', "", bars[at]).rstrip() + " & " + " ".join(cells) + " "
    return head + sep + "|".join(bars)


def _wrap_abc_music_line(abc_text: str, *, bars_per_line: int = 4) -> str:
    """Break the single long music line abcjs would otherwise render as one
    illegibly compressed row into several bars per staff line. Headers
    (X:/T:/M:/L:/Q:/K:) are left untouched; only the trailing music line is
    reflowed, so this is purely a display concern, not a data-model change.
    """
    lines = abc_text.split("\n")
    if len(lines) < 2:
        return abc_text
    *header_lines, music = lines
    bars = [b.strip() for b in music.strip().split("|") if b.strip()]
    if len(bars) <= bars_per_line:
        return abc_text
    wrapped = [
        " | ".join(bars[i : i + bars_per_line]) + " |"
        for i in range(0, len(bars), bars_per_line)
    ]
    return "\n".join(header_lines + wrapped)


def practice_melody_section_abc(
    melody: PracticeMelody,
    section: MelodySection,
    *,
    title: str | None = None,
    clef: str = "treble",
) -> str:
    """ABC text for a single section of a Practice Melody."""
    abc = build_abc_from_melody_events(
        _section_to_event_dicts(section),
        key=melody.key_center,
        meter=f"{melody.meter[0]}/{melody.meter[1]}",
        bpm=int(round(melody.tempo_bpm)),
        title=title or f"{melody.song_title} - {section.section_id}",
        chords=list(section.chords),
        clef=clef,
        octave_shift=PRACTICE_MELODY_ABC_OCTAVE_SHIFT,
    )
    abc = _chords_on_their_own_beats(abc, [section], meter=f"{melody.meter[0]}/{melody.meter[1]}")
    return _wrap_abc_music_line(abc)


def practice_melody_sections_abc(
    melody: PracticeMelody,
    sections: list[MelodySection],
    *,
    title: str | None = None,
    clef: str = "treble",
) -> str:
    """ABC text spanning an arbitrary, ordered subset of a Practice
    Melody's sections -- the Section-Focus-scoped counterpart to
    ``practice_melody_full_song_abc`` (Slice F1). Passing all of
    ``melody.sections`` is equivalent to the full-song render.
    """
    events: list[dict[str, object]] = []
    chords: list[str] = []
    for section in sections:
        events.extend(_section_to_event_dicts(section))
        chords.extend(section.chords)
    section_label = " / ".join(s.section_id for s in sections) if len(sections) <= 2 else "Selected sections"
    abc = build_abc_from_melody_events(
        events,
        key=melody.key_center,
        meter=f"{melody.meter[0]}/{melody.meter[1]}",
        bpm=int(round(melody.tempo_bpm)),
        title=title or f"{melody.song_title} - {section_label}" if sections != list(melody.sections) else (title or melody.song_title),
        chords=chords,
        clef=clef,
        octave_shift=PRACTICE_MELODY_ABC_OCTAVE_SHIFT,
    )
    abc = _chords_on_their_own_beats(abc, list(sections), meter=f"{melody.meter[0]}/{melody.meter[1]}")
    return _wrap_abc_music_line(abc)


def practice_melody_full_song_abc(melody: PracticeMelody, *, title: str | None = None, clef: str = "treble") -> str:
    """ABC text spanning every section of a Practice Melody, in order."""
    return practice_melody_sections_abc(melody, list(melody.sections), title=title, clef=clef)
