"""Backing page: "How to Play Along" tips for Beginners.

Replaces the Backing page's "Quick coaching" expander for Beginners (user, 2026-11-30). Intermediate and Advanced
players see no coaching block on Backing at all; the Practice page's own coaching is unchanged.

The tips are one or two short, plain-English things to try right now, built from what is actually set on the page:

* the instrument (and, for B♭ / E♭ instruments, the **written** note names the player fingers),
* the Practice Focus (accompany / play chord notes / improvise / play the melody / sing),
* the groove and meter (how to count and where to land),
* the tempo (a slower tempo is suggested only when it is quick for a beginner),
* the playback scope and the chords actually inside it.

Every note named is a chord tone of the chord it is paired with (the root, or a checked third), so a tip can never
point at a note that clashes with the chord being played. Everything here is pure and deterministic: no session
state, no I/O, cheap enough to run on every rerun.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping, Sequence

__all__ = [
    "PLAY_ALONG_TITLE",
    "beginner_play_along_tips",
    "chords_in_scope",
    "is_beginner_level",
    "play_along_title",
    "project_chords",
    "scope_phrase",
]

PLAY_ALONG_TITLE = "How to Play Along"
SING_ALONG_TITLE = "How to Sing Along"

#: Most distinct chords a tip names (more than this is a list, not a tip).
MAX_CHORDS_NAMED = 4

_WINDS = ("sax", "brass", "flute", "clarinet")
_SKIP = {"N.C.", "NC", "%", "-", ""}


# --------------------------------------------------------------------------- small helpers


def is_beginner_level(level: Any) -> bool:
    return str(level or "").strip().lower().startswith("beg")


def _pretty(text: str) -> str:
    try:
        from song_card_guidance import pretty

        return pretty(text)
    except Exception:
        return str(text or "")


def _join(items: Sequence[str]) -> str:
    items = [str(i) for i in items if str(i)]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


def scope_phrase(scope_label: str) -> str:
    """How the playback scope reads inside a sentence ("Chorus" → "the chorus", "Full song" → "the song")."""
    raw = str(scope_label or "").strip()
    if not raw or raw.lower() in ("full song", "full form", "whole song"):
        return "the song"
    if "+" in raw:
        return "these sections"
    try:
        from song_card_guidance import section_phrase

        return section_phrase(raw)
    except Exception:
        return f"the {raw.lower()}"


def play_along_title(scope_label: str, *, voice_mode: bool = False) -> str:
    """Expander title: "🎯 How to Play Along — Chorus" (singers: "How to Sing Along")."""
    scope = str(scope_label or "").strip() or "Full song"
    return f"🎯 {SING_ALONG_TITLE if voice_mode else PLAY_ALONG_TITLE} — {scope}"


# --------------------------------------------------------------------------- chords


def chords_in_scope(
    sections: Mapping[str, Sequence[Any]] | None,
    selected: Sequence[str] | None,
    order: Sequence[str] | None = None,
) -> list[str]:
    """Distinct chords, in playing order, of the selected sections (none selected = every section).

    Chart-only syntax is removed with the app's own reader (``"C:2|G:2"`` → ``C``, ``G``; pushes and N.C. dropped).
    """
    from chord_subdivisions import chord_stream

    secs = dict(sections or {})
    names = [str(n) for n in (selected or []) if str(n) in secs]
    if not names:
        names = [str(n) for n in (order or []) if str(n) in secs] or [str(n) for n in secs]
    out: list[str] = []
    for name in names:
        for bar in secs.get(name) or []:
            for tok in chord_stream([bar]):
                text = str(tok or "").strip()
                if text and text.upper() not in _SKIP and text not in out:
                    out.append(text)
    return out


def project_chords(chords: Iterable[str], *, from_key: str, to_key: str) -> list[str]:
    """Respell chords from one key into another (concert → written for B♭ / E♭ instruments)."""
    src = [str(c) for c in (chords or [])]
    if not str(from_key or "").strip() or not str(to_key or "").strip():
        return src
    from effective_practice_context import musician_facing_chord

    out = []
    for ch in src:
        try:
            out.append(musician_facing_chord(ch, concert_key=from_key, chart_key=to_key))
        except Exception:
            out.append(ch)
    return out


def _root(chord: str, *, use_bass: bool = False) -> str:
    from music_theory import friendly_note_name, normalize_chord_for_theory, split_chord

    text = str(chord or "").strip()
    if use_bass and "/" in text:
        bass = text.split("/", 1)[1].strip()
        if re.match(r"^[A-G][#b♯♭]?$", bass):
            return _pretty(friendly_note_name(bass.replace("♯", "#").replace("♭", "b")))
    head = (normalize_chord_for_theory(text) or text).split("/", 1)[0]
    root, _ = split_chord(head)
    return _pretty(friendly_note_name(str(root or "")))


def _third(chord: str) -> str:
    """The chord's third, checked against the chord's quality; "" when the chord has no third (sus, power chord)."""
    from music_theory import (
        friendly_note_name,
        normalize_chord_for_theory,
        pitch_class_from_spelled_note,
        spell_chord_tones,
        split_chord,
    )

    head = (normalize_chord_for_theory(chord) or str(chord or "")).split("/", 1)[0].strip()
    root, suffix = split_chord(head)
    low = str(suffix or "").lower()
    if "sus" in low or low in ("5", "no3") or "no3" in low:
        return ""
    try:
        tones = spell_chord_tones(head)
    except Exception:
        return ""
    if len(tones) < 2 or not root:
        return ""
    minor_like = bool(re.match(r"^(m(?!aj)|min|-|dim|°|ø|o(?=\d|$))", low)) or "m7b5" in low
    want = 3 if minor_like else 4
    try:
        gap = (pitch_class_from_spelled_note(tones[1]) - pitch_class_from_spelled_note(root)) % 12
    except Exception:
        return ""
    if gap != want:
        return ""
    return _pretty(friendly_note_name(tones[1]))


def _note_for_each(chords: Sequence[str], pick) -> list[str]:
    """["C (for C7)", "A♭ (for Fm7)"]; a plain major chord whose name is its root reads as just the note."""
    out = []
    for ch in chords:
        note = pick(ch)
        if not note:
            continue
        shown = _pretty(ch)
        out.append(note if shown == note and pick is not _third else f"{note} (for {shown})")
    return out


# --------------------------------------------------------------------------- feel


def _meter_parts(meter: str) -> tuple[int, int]:
    try:
        num, den = (int(x) for x in str(meter or "4/4").split("/", 1))
        if num > 0 and den > 0:
            return num, den
    except ValueError:
        pass
    return 4, 4


def _is_compound(meter: str) -> bool:
    num, den = _meter_parts(meter)
    return den == 8 and num >= 6 and num % 3 == 0


def _feel(groove: str, meter: str) -> str:
    num, _den = _meter_parts(meter)
    if _is_compound(meter):
        return "compound"
    if num == 3:
        return "three"
    if num not in (2, 4):
        return "odd"
    low = str(groove or "").lower()
    for needles, feel in (
        (("swing", "shuffle", "blues", "jazz"), "swing"),
        (("bossa", "samba", "latin", "clave"), "latin"),
        (("funk", "r&b", "rnb", "neo soul"), "funk"),
        (("rock",), "rock"),
        (("ballad",), "ballad"),
    ):
        if any(n in low for n in needles):
            return feel
    return "pop"


def _count(meter: str) -> str:
    num, _den = _meter_parts(meter)
    return "-".join(str(i + 1) for i in range(num))


def _big_beats(meter: str) -> list[str]:
    num, _den = _meter_parts(meter)
    return [str(i + 1) for i in range(0, num, 3)]


def _count_tip(feel: str, meter: str) -> str:
    count = _count(meter)
    if feel == "compound":
        return f"Count {count} and feel the big beats on {_join(_big_beats(meter))}."
    if feel == "three":
        return f"Count {count}, with beat 1 the strongest."
    if feel == "odd":
        return f"Count {count} out loud so you always know where beat 1 is."
    return {
        "swing": f"Count {count} and let beats 2 and 4 feel a little stronger — swing has a relaxed, bouncy feel.",
        "latin": f"Count {count} softly and keep everything light and smooth.",
        "funk": f"Count {count} and keep your notes short and crisp.",
        "rock": f"Count {count} with the drums — the snare hits on 2 and 4.",
        "ballad": f"Count {count} slowly and let each note ring.",
    }.get(feel, f"Count {count} along with the drums.")


def _main_beats(feel: str, meter: str) -> str:
    """Where a beginner lands each bar."""
    if feel == "compound":
        return f"beats {_join(_big_beats(meter))}"
    if feel in ("three", "odd", "ballad", "latin", "funk"):
        return "beat 1"
    return "beats 1 and 3"


def _slow_tip(bpm: Any, meter: str) -> str:
    try:
        tempo = float(bpm)
    except (TypeError, ValueError):
        return ""
    # A compound-meter BPM counts the big (dotted-quarter) beat, so it is "fast" much sooner.
    limit, floor = (84, 40) if _is_compound(meter) else (120, 60)
    if tempo <= limit:
        return ""
    slow = max(floor, int(round(tempo * 0.7 / 5.0) * 5))
    return f"If it feels too fast, lower the tempo to about {slow} BPM first, then speed up."


# --------------------------------------------------------------------------- who is doing what


def _family(instrument: str) -> str:
    try:
        from song_card_guidance import instrument_family

        return instrument_family(instrument)
    except Exception:
        return "other"


def _focus_kind(focus: str) -> str:
    try:
        from song_card_guidance import focus_kind

        return focus_kind(focus)
    except Exception:
        return "general"


def _player_role(fam: str, kind: str, *, voice_mode: bool, has_practice_melody: bool) -> str:
    """sing / melody / improvise / chord_notes / accompany."""
    if voice_mode or fam == "voice":
        return "sing"
    if kind in ("improvisation", "pentatonics", "scales", "bebop"):
        return "improvise"
    if has_practice_melody and (fam in _WINDS or fam == "other" or kind in ("melody", "phrasing")):
        return "melody"
    if fam in ("piano", "guitar", "bass"):
        return "accompany"
    return "chord_notes"


def _instrument_words(instrument: str, transposing_type: str) -> str:
    low = f"{transposing_type} {instrument}".lower()
    for needle, words in (
        ("tenor", "tenor sax"), ("alto", "alto sax"), ("soprano", "soprano sax"), ("bari", "baritone sax"),
        ("trumpet", "trumpet"), ("clarinet", "clarinet"), ("sax", "sax"),
    ):
        if needle in low:
            return words
    return str(instrument or "instrument").strip().lower() or "instrument"


def _keys_differ(a: str, b: str) -> bool:
    a, b = str(a or "").strip(), str(b or "").strip()
    if not a or not b:
        return False
    try:
        from music_theory import semitone_distance

        return int(semitone_distance(a, b)) % 12 != 0
    except Exception:
        return a != b


# --------------------------------------------------------------------------- tips


def beginner_play_along_tips(
    *,
    instrument: str,
    transposing_type: str = "",
    focus: str = "",
    groove: str = "",
    concert_key: str = "",
    written_key: str = "",
    bpm: Any = 100,
    meter: str = "4/4",
    scope_label: str = "Full song",
    chords_written: Sequence[str] = (),
    voice_mode: bool = False,
    has_practice_melody: bool = False,
) -> list[str]:
    """One or two short Beginner tips for playing along with this backing.

    ``chords_written`` are the chords in the playback scope, spelled as the player reads them: the written key for
    a B♭ / E♭ instrument (see :func:`project_chords`), otherwise as the chart shows them.
    """
    fam = _family(instrument)
    kind = _focus_kind(focus)
    role = _player_role(fam, kind, voice_mode=voice_mode, has_practice_melody=has_practice_melody)
    feel = _feel(groove, meter)
    where = scope_phrase(scope_label)
    chords = [c for c in dict.fromkeys(str(c).strip() for c in (chords_written or ())) if c][:MAX_CHORDS_NAMED]
    shown_chords = _join([_pretty(c) for c in chords])
    slow = _slow_tip(bpm, meter)
    count = _count_tip(feel, meter)
    transposing = bool(str(transposing_type or "").strip()) and _keys_differ(concert_key, written_key)
    written_note = f" (written notes for your {_instrument_words(instrument, transposing_type)})" if transposing else ""
    listen_to = "the bass and drums" if feel != "swing" or fam in ("piano", "bass") else "the piano and bass"

    def _finish(*parts: str) -> str:
        return " ".join(p.strip() for p in parts if p and p.strip())

    roots = _note_for_each(chords, lambda c: _root(c, use_bass=(fam == "bass")))
    thirds = _note_for_each(chords, _third)

    if role == "sing":
        if has_practice_melody:
            first = (
                f"Listen to the Practice Melody once before you sing {where}. "
                "Then sing it slowly on “la”, and breathe at the end of each phrase."
            )
        elif kind == "harmony_singing" and roots:
            first = (
                f"In {where}, hold the root note of each chord on “oo”: {_join(roots)}. "
                "Change note when the chord changes, and keep your voice soft."
            )
        elif kind in ("pitch", "ear") and roots:
            first = (
                f"Before you start {where}, hum {roots[0].split(' ')[0]} — the note the first chord is built on. "
                "Then sing the melody slowly and try to match each note without forcing your voice."
            )
        else:
            first = (
                f"Listen to the first phrase of {where} before singing. Sing the melody slowly, "
                "breathe at the end of each phrase, and match the notes without forcing your voice."
            )
        second = "Let long notes ring and don't rush — take your time." if feel == "ballad" else count
        return [first, _finish(second, slow)]

    if role == "melody":
        how = {
            "piano": " with your right hand only",
            "guitar": " one note at a time",
            "bass": " one note at a time",
        }.get(fam, "")
        breath = " and use a steady breath" if fam in _WINDS else ""
        first = (
            f"Listen to the Practice Melody once. Then play the first two bars of {where}{how} slowly. "
            f"Keep the notes connected{breath}."
        )
        return [first, _finish("When those two bars feel easy, add the next two.", count, slow)]

    if role == "accompany":
        follow = f"Follow the chord changes in {where}: {shown_chords}." if shown_chords else ""
        if fam == "guitar":
            first = {
                "compound": f"Strum down on {_main_beats(feel, meter)} while you count {_count(meter)}.",
                "three": "Strum down on beat 1, then lighter strums on beats 2 and 3.",
                "odd": "Strum down once on beat 1 of each bar and let the chord ring.",
                "ballad": "Strum once, slowly, on beat 1 of each bar and let the chord ring.",
                "swing": "Play one short, light strum on every beat, a little stronger on 2 and 4.",
                "latin": "Play each chord softly on beat 1 and let it ring; leave space for the drums.",
                "funk": "Play one short, crisp strum on beat 1, then quiet the strings with your strumming hand.",
            }.get(feel, "Start by strumming down on beats 1 and 3.")
            then = {
                "rock": "Once you feel comfortable, add down strums on 2 and 4 with the snare drum.",
                "funk": "When that feels steady, add a second short strum on beat 3.",
                "latin": "When that feels steady, add a light strum on beat 3.",
                "swing": "If every beat is too much at first, strum just on 2 and 4.",
            }.get(feel, "Once you feel comfortable, try adding lighter strums between the main beats.")
            return [_finish(first, follow), _finish(then, slow)]
        if fam == "piano":
            rh = {
                "ballad": "hold each chord for the whole bar",
                "swing": "play the chord short on beats 2 and 4",
                "compound": f"play the chord on {_main_beats(feel, meter)}",
                "latin": "keep the chords soft and short",
            }.get(feel, "play the chord on beat 1 and hold it")
            first = (
                f"Start with simple chords in your right hand — {rh}. "
                "Play the root note with your left hand on beat 1."
            )
            return [
                _finish(first, follow),
                _finish(
                    "Once you're comfortable, keep following the chord changes without stopping — "
                    "if you miss one, just come in on the next chord.",
                    slow,
                ),
            ]
        # bass
        land = "every beat" if feel == "swing" else _main_beats(feel, meter)
        notes = f": {_join(roots)}" if roots else ""
        first = f"In {where}, play the root note of each chord on {land}{notes}. Hold each note until the next one."
        return [first, _finish(count, "Listen for the kick drum and land with it.", slow)]

    # chord_notes / improvise: winds, single-line players, and anyone improvising.
    tool = {"piano": " with your right hand", "guitar": ", one note at a time"}.get(fam, "")
    if roots:
        first = (
            f"In {where}, start by playing the root note of each chord{tool}{written_note}: {_join(roots)}. "
            f"Hold each note while the chord lasts, then move to the next chord. "
            f"Keep your notes relaxed and listen to {listen_to}."
        )
    else:
        first = (
            f"Listen to {where} once, then tap or clap beat 1 of each bar along with {listen_to}. "
            "Come in with long, relaxed notes once you can feel where each bar starts."
        )
    if role == "improvise":
        if thirds:
            second = (
                f"When you're comfortable, add the third of each chord: {_join(thirds)}. "
                "Make up short ideas from just those two notes, and leave a little space between them."
            )
        else:
            second = "When you're comfortable, make up short ideas from those notes and leave space between them."
    elif thirds:
        second = f"When you're comfortable, try adding the third of each chord: {_join(thirds)}."
    else:
        second = count
    return [first, _finish(second, slow)]
