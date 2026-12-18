"""Compose musician-facing musical ideas (patterns / licks / phrases) for AMI."""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from music_coach_ami.types import CoachRequest

_SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "intro": ("intro", "introduction"),
    "verse": ("verse",),
    "chorus": ("chorus", "refrain"),
    "pre-chorus": ("pre-chorus", "prechorus", "pre chorus"),
    "bridge": ("bridge",),
    "solo": ("solo", "instrumental"),
    "outro": ("outro", "ending", "coda"),
    "groove": ("groove",),
    # Jazz chart vocabulary (owner 2026-12-07: "over the Head" silently built over the Intro).
    "head": ("head",),
    "interlude": ("interlude",),
    "vamp": ("vamp",),
}
# Section words a request may name; one alternation shared by every pattern below.
_NAMED_SECTIONS = r"intro|verse|chorus|pre[- ]?chorus|bridge|solo|outro|groove|head|interlude|vamp"
# Lettered parts A–Z (and "part X" / "section X") — explicit requests must not silently fall back.
for _letter in "abcdefghijklmnopqrstuvwxyz":
    _SECTION_ALIASES[_letter] = (
        _letter,
        f"section {_letter}",
        f"part {_letter}",
    )


_GENERATION_VERBS = (
    "give me",
    "show me",
    "write",
    "make me",
    "generate",
    "create",
    "play me",
)


def is_musical_idea_content_request(normalized: str, low: str) -> bool:
    text = str(low or normalized or "").lower()
    try:  # AMI M3: "an exercise over the bridge", "... roots and fifths of every chord" = a chord-tone exercise over the chart
        from music_coach_ami.chord_tone_exercise import detect as _cte_detect

        if _cte_detect(str(normalized or low or "")) is not None:
            return True
    except ImportError:
        pass
    try:  # "another one", "make it easier", "move it up" ... carry no generation verb of their own
        from music_coach_ami.exercise_followup import is_exercise_followup

        if is_exercise_followup(str(normalized or low or "")):
            return True
    except ImportError:
        pass
    try:  # "Connect the thirds and sevenths", "voice leading through this ii-V-I" ...
        from music_coach_ami.exercise_intent import is_span_exercise_request, is_technique_exercise_request

        if is_span_exercise_request(str(normalized or low or "")) or is_technique_exercise_request(str(normalized or low or "")):
            return True
    except ImportError:
        pass
    if not any(w in text for w in _GENERATION_VERBS):
        return False
    if any(
        w in text
        for w in (
            "lick",
            "motif",   # "a motif for the bridge" = the lick engine's core motif + its development (was generic song advice)
            "phrase",
            "pattern",
            "riff",
            "sequence",
            "improvisation",
            "improv",
            "melody",
            "accompaniment",
            "voicing",
            "right-hand",
            "right hand",
            "left-hand",
            "left hand",
            "two-hand",
            "both hands",
            "solo over",
        )
    ):
        return True
    if "bars" in text and any(w in text for w in ("minor", "major", "dorian", "blues", "scale")):
        return True
    try:  # "blues line", "guide-tone exercise" ... name Mission vocabulary plus a musical object
        from music_coach_ami.exercise_intent import is_exercise_request

        if is_exercise_request(text):
            return True
    except ImportError:
        pass
    return False


def style_from_section_harmony(chords: list[str] | tuple[str, ...] | None) -> str:
    """Infer a generation-style hint from chart tokens — not a transcribed melody."""
    joined = " ".join(str(c) for c in (chords or [])).lower()
    if not joined.strip():
        return ""
    jazz_markers = ("maj7", "m7", "m9", "9", "13", "7b9", "alt", "|", "sus")
    if any(m in joined for m in jazz_markers):
        return "jazz"
    return ""


def format_section_display_label(section: str) -> str:
    """Musician-facing section name — keep Part A/B, never a bare letter that looks like a key."""
    text = str(section or "").strip()
    if not text:
        return ""
    low = re.sub(r"\s+", " ", text.lower()).strip()
    if len(low) == 1 and low.isalpha():
        return f"Part {text.upper()}"
    m = re.fullmatch(r"(?:part|section)\s+([a-z])", low)
    if m:
        return f"Part {m.group(1).upper()}"
    return text


def _chart_section_named_in(low: str, chart_sections: dict[str, Any] | None) -> str:
    """A section name of THIS chart said after "over / through / for / on / of / in (the)" ("over the Shout Chorus"), longest
    name first so "Chorus 2" beats "Chorus". Single letters are left to the lettered-part patterns."""
    names = sorted((str(k).strip() for k in (chart_sections or {}) if len(str(k).strip()) > 1), key=len, reverse=True)
    for name in names:
        if re.search(r"\b(?:over|through|for|on|of|in)\s+(?:the\s+)?" + re.escape(name.lower()) + r"\b", low):
            return name.lower()
    return ""


def extract_requested_section(question: str, chart_sections: dict[str, Any] | None = None) -> str:
    """Pull an explicit chart section from natural wording (part B, verse, the head, …). With ``chart_sections`` a section name
    of that chart counts too, so a request is never quietly answered over a different section."""
    low = str(question or "").lower()
    named = _NAMED_SECTIONS
    patterns = (
        r"\bover (?:the )?(?:part|section) ([a-z])\b",
        r"\b(?:for|on|practice) (?:the )?(?:part|section) ([a-z])\b",
        r"\b(?:part|section) ([a-z])\b",
        r"\b([a-z]) section\b",
        r"\bover (?:the )?([a-z])\b",
        rf"\b(?:practice|work on|loop) (?:the )?({named})\b",
        rf"\b(?:over|through) (?:the )?({named})\b",
        rf"\b(?:for|on|of) (?:the )?({named})\b",
        rf"\bthe ({named})\b",
    )
    chart_named = _chart_section_named_in(low, chart_sections)
    if chart_named:
        return chart_named
    for pat in patterns:
        m = re.search(pat, low)
        if not m:
            continue
        token = re.sub(r"\s+", "-", m.group(1).strip().lower())
        if token == "prechorus":
            token = "pre-chorus"
        # "Verse 2" names that numbered section exactly (never the bare label, which may be ambiguous).
        number = re.match(r"\s*(?:#|no\.?\s*)?(\d{1,2})\b", low[m.end(1) :]) if len(token) > 1 else None
        return f"{token} {number.group(1)}" if number else token
    return ""


def _join_labels(labels: list[str]) -> str:
    if len(labels) <= 1:
        return "".join(labels)
    return ", ".join(labels[:-1]) + " and " + labels[-1]


def _ambiguous_section(requested: str, candidates: list[str], names: list[str]) -> dict[str, Any]:
    """Several numbered sections match and their chords differ: never pick one silently."""
    labels = [format_section_display_label(n) or n for n in candidates]
    word = (format_section_display_label(requested) or requested).title()
    return {
        "ok": False,
        "section": "",
        "chords": [],
        "explicit": True,
        "ambiguous": True,
        "requested": requested,
        "candidates": list(candidates),
        "available": names,
        "message": (
            f"**{word}** matches {len(labels)} sections with different chords: {_join_labels(labels)}. "
            f"Which one do you want to practice?"
        ),
    }


def resolve_chart_section(
    requested: str,
    *,
    chart_sections: dict[str, Any] | None,
    fallback_section: str = "",
    fallback_chords: list[str] | None = None,
) -> dict[str, Any]:
    """Honor explicit section names; never silently substitute another section."""
    sections = chart_sections if isinstance(chart_sections, dict) else {}
    names = [str(k) for k in sections.keys() if str(k).strip()]
    if not requested:
        chords = list(fallback_chords or [])
        if not chords and fallback_section and fallback_section in sections:
            chords = list(sections.get(fallback_section) or [])
        return {
            "ok": True,
            "section": fallback_section or "",
            "chords": chords,
            "explicit": False,
            "available": names,
        }

    req = requested.lower().strip()
    aliases = _SECTION_ALIASES.get(req, (req,))

    def _exact(name: str) -> bool:
        nlow = name.lower().strip()
        return nlow == req or nlow in aliases

    def _variant(name: str) -> bool:
        """'Chorus 1' / 'Verse 2' / 'Chorus (final)' count as the requested part; 'Chorus Prep / Bridge' does not."""
        nlow = name.lower().strip()
        # Single-letter sections: exact token only (never "bridge" via "b").
        if len(req) == 1 and req.isalpha():
            return nlow.startswith(f"{req} ") or nlow.endswith(f" {req}")
        for alias in aliases:
            if len(alias) > 1 and nlow.startswith(alias):
                rest = nlow[len(alias) :].strip()
                if re.fullmatch(r"\d+[a-z]?|[a-z]|\(.*\)|\d+\s*\(.*\)", rest):
                    return True
        return False

    # Exact names beat numbered variants; a longer, different section name never stands in for a shorter one.
    for tier in (_exact, _variant):
        hits = [name for name in names if tier(name)]
        if not hits:
            continue
        strict = [name for name in hits if name.lower().strip() == req]
        if strict:
            hits = strict[:1]
        if len(hits) > 1:
            progressions = {tuple(str(c).strip() for c in (sections.get(name) or [])) for name in hits}
            if len(progressions) > 1:
                return _ambiguous_section(requested, hits, names)
        chosen = hits[0]
        result = {
            "ok": True,
            "section": chosen,
            "chords": list(sections.get(chosen) or []),
            "explicit": True,
            "available": names,
            "alternates": hits[1:],
        }
        if hits[1:]:
            result["same_progression_alternates"] = True
            others = [format_section_display_label(n) or n for n in hits[1:]]
            result["resolution_note"] = (
                f"Using **{format_section_display_label(chosen) or chosen}**. "
                f"{_join_labels(others)} {'has' if len(others) == 1 else 'have'} the same chords, so the practice applies to "
                f"{'it' if len(others) == 1 else 'them'} too."
            )
        return result
    return {
        "ok": False,
        "section": "",
        "chords": [],
        "explicit": True,
        "requested": requested,
        "available": names,
        "message": (
            f"This chart doesn't have a section labeled **{format_section_display_label(requested) or requested.title()}**. "
            + (
                f"Available sections: {', '.join(format_section_display_label(n) or n for n in names)}."
                if names
                else "No section map is available in the current chart context."
            )
        ),
    }


_FULL_SONG_LABELS = frozenset({"full song", "full", "all", "song", "entire song", "whole song"})


def _chart_sections_from_request(req: CoachRequest) -> dict[str, Any]:
    extra = req.context.extra if isinstance(req.context.extra, dict) else {}
    snap = extra.get("chart_snapshot") if isinstance(extra.get("chart_snapshot"), dict) else {}
    for key in ("chart_sections", "sections"):
        raw = snap.get(key) if snap else None
        if isinstance(raw, dict) and raw:
            return raw
    raw = extra.get("chart_sections")
    return raw if isinstance(raw, dict) else {}


def resolve_practice_section_target(
    question: str,
    *,
    chart_sections: dict[str, Any] | None = None,
    active_section: str = "",
) -> dict[str, Any]:
    """Explicit named section beats Full Song default, then active-section fallback."""
    sections = chart_sections if isinstance(chart_sections, dict) else {}
    requested = extract_requested_section(question, sections)
    if requested:
        res = resolve_chart_section(
            requested,
            chart_sections=sections,
            fallback_section="",
        )
        if res.get("ok") and str(res.get("section") or "").strip():
            return {**res, "source": "explicit_question"}
        # Explicit missing section — never invent ok=True with a display label.
        return {
            **res,
            "ok": False,
            "section": "",
            "chords": [],
            "explicit": True,
            "requested": requested,
            "source": "explicit_question",
            "message": str(res.get("message") or "").strip()
            or (
                f"This chart doesn't have a section labeled "
                f"**{format_section_display_label(requested) or requested.title()}**."
            ),
        }
    active = str(active_section or "").strip()
    if active.lower() not in _FULL_SONG_LABELS and active:
        res = resolve_chart_section(
            "",
            chart_sections=sections,
            fallback_section=active,
        )
        return {**res, "source": "active_section"}
    return {
        "ok": True,
        "section": active or "",
        "chords": [],
        "explicit": False,
        "source": "full_song_default",
        "available": list(sections.keys()) if sections else [],
    }


def _transpose_composition_preserving_degrees(
    composition: Any,
    written_key: str,
    steps: int,
    profile: Any,
    *,
    concert_key: str = "",
    notation_instrument: str = "",
) -> Any:
    """Transpose event pitches AND chord labels into the written domain once."""
    from music_coach_ami.musical_idea_engine import (
        MusicalEvent,
        MusicalIdeaComposition,
        _place_spelled_note,
        authoritative_scale_degrees,
    )
    from improvisation_motif import chord_tone_names
    from music_theory import pitch_class_from_spelled_note, spell_note_in_key, transpose_chord

    tonality = composition.tonality
    written_tonic = written_key.rstrip("m")
    concert_ref = (concert_key or composition.reference_key or written_tonic).rstrip("m")
    # Build written-domain scale spelling when tonality is known.
    written_scale: list[str] = []
    if tonality:
        written_scale = authoritative_scale_degrees(written_tonic, tonality)

    low = int(getattr(profile, "midi_low", 60) or 60)
    high = int(getattr(profile, "midi_high", 84) or 84)
    # The profile window is each horn's EMPHASIS; the instrument's physical written range is the floor and ceiling (every
    # saxophone reads Bb3 and up). Tenor's G3-D5 emphasis let an improvisation write A3, a note no tenor has (2026-12-01).
    try:
        from music_coach_ami.scale_pattern_harmony import playable_written_range

        rng = playable_written_range(notation_instrument) if notation_instrument else None
    except Exception:
        rng = None
    if rng:
        low, high = max(low, int(rng[0])), min(high, int(rng[1]))
        if high - low < 12:
            high = min(int(rng[1]), low + 12)
    def _place_all(low: int, high: int) -> list[MusicalEvent]:
        # The concert line's own intervals are kept: every note moves by the same transposition, and only whole segments (between
        # rests or phrase boundaries) are moved by octaves to fit the written window. The previous placement put every note at the
        # nearest pitch AT OR ABOVE the one before, so each falling step became a leap of almost an octave (owner 2026-12-13: a
        # descending bridge line read A4 Ab4 F4 E5 D4 C5 B3; 47 of 99 intervals were a fifth or more).
        from music_coach_ami.musical_line_placement import place_line_by_intervals

        placed = place_line_by_intervals(composition.events, steps=steps, low=low, high=high)
        prefer = (low + high) // 2
        prev_midi: int | None = None
        new_events: list[MusicalEvent] = []
        for _ev_i, ev in enumerate(composition.events):
            written_chord = ""
            if ev.chord:
                # Spelled by the instrument's interval (letters + semitones), not by the written key signature - see
                # written_chord_spelling (alto in A-flat: concert F#m7b5 reads D#m7b5, not Ebm7b5).
                from music_coach_ami.written_chord_spelling import written_chord_name

                written_chord = written_chord_name(
                    ev.chord, steps,
                    fallback=lambda c: transpose_chord(c, steps, reference_key=written_key or concert_ref),
                )
            rest = str(ev.duration or "").lower().startswith("rest") or not str(ev.spelled or "").strip()
            if rest:
                new_events.append(
                    MusicalEvent(
                        spelled="",
                        octave=ev.octave,
                        duration=ev.duration,
                        bar_index=ev.bar_index,
                        beat=ev.beat,
                        articulation=ev.articulation,
                        scale_degree=ev.scale_degree,
                        pitch_class=None,
                        chord=written_chord,
                        role=ev.role,
                        cell_index=ev.cell_index,
                        domain="written",
                        tone_role=ev.tone_role,
                        slur_group=int(getattr(ev, "slur_group", 0) or 0),
                    )
                )
                continue
            if written_scale and ev.scale_degree:
                idx = (int(ev.scale_degree) - 1) % len(written_scale)
                spelled = written_scale[idx]
            else:
                pc = (pitch_class_from_spelled_note(ev.spelled) + steps) % 12
                spelled = spell_note_in_key(pc, written_chord or written_key)
                if written_chord:
                    tones = chord_tone_names(written_chord) or []
                    match = next((t for t in tones if pitch_class_from_spelled_note(t) % 12 == pc), None)
                    if match:
                        spelled = match
            _target = placed.get(_ev_i)
            if _target is not None:
                from music_coach_ami.musical_line_placement import octave_for_midi

                from music_coach_ami.musical_idea_engine import _midi as _eng_midi

                spelled2 = spelled
                octv = octave_for_midi(spelled, _target)
                midi = _eng_midi(spelled, octv)
            else:
                spelled2, octv, midi = _place_spelled_note(
                    spelled,
                    prefer_midi=prefer,
                    low=low,
                    high=high,
                    direction="ascending",
                    previous_midi=prev_midi,
                )
            new_events.append(
                MusicalEvent(
                    spelled=spelled2,
                    octave=octv,
                    duration=ev.duration,
                    bar_index=ev.bar_index,
                    beat=ev.beat,
                    articulation=ev.articulation,
                    scale_degree=ev.scale_degree,
                    pitch_class=pitch_class_from_spelled_note(spelled2),
                    chord=written_chord,
                    role=ev.role,
                    cell_index=ev.cell_index,
                    domain="written",
                    tone_role=ev.tone_role,
                    slur_group=int(getattr(ev, "slur_group", 0) or 0),
                )
            )
            prev_midi = midi
            prefer = midi + 1
        return new_events

    def _midi_of_event(e: MusicalEvent) -> int | None:
        from music_coach_ami.musical_idea_engine import _midi

        return _midi(e.spelled, int(e.octave)) if str(e.spelled or "").strip() else None

    new_events = _place_all(low, high)
    # Key Cycling on Backing moves a stored line as one block by whole octaves, so a line wider than the playable range less 11
    # semitones cannot be shown in every key (an alto line of 21 semitones had no playable octave in B minor, 2026-12-01). Only
    # such a line is placed again in a narrower window; every other line is placed exactly as before.
    if rng:
        _limit = int(rng[1]) - int(rng[0]) - 11
        while high - 1 >= low + 12:
            _midis = [_m for _m in (_midi_of_event(e) for e in new_events) if _m is not None]
            if not _midis or max(_midis) - min(_midis) <= _limit:
                break
            high -= 1
            new_events = _place_all(low, high)
    written_tonality = tonality
    return MusicalIdeaComposition(
        events=tuple(new_events),
        reference_key=written_tonic,
        meter=composition.meter,
        bars=composition.bars,
        object_type=composition.object_type,
        style=composition.style,
        notation_profile=profile,
        strategy=composition.strategy + "+written",
        tonic=written_tonic,
        tonality=written_tonality,
        scale_spelling=tuple(written_scale) if written_scale else composition.scale_spelling,
        motif_meta=dict(getattr(composition, "motif_meta", None) or {}),
    )


def _section_bar_slots(chart: Any, chart_sections: Any, section: str, chord_stream_list: list[Any]) -> list[str]:
    """The section's bar slots as charted when they are exactly the given chord list with split bars kept; else the list itself."""
    from chord_subdivisions import chord_stream

    flat = [str(c) for c in chord_stream_list]
    for src in ((chart or {}).get("chart_sections_raw"), chart_sections):
        raw = (src or {}).get(section) if isinstance(src, dict) else None
        slots = [str(c) for c in (raw or []) if str(c).strip()]
        if slots and len(slots) != len(flat) and chord_stream(slots) == flat:
            return slots
    return list(chord_stream_list)


def compose_musical_idea_suggestion(req: CoachRequest) -> dict[str, Any]:
    from music_coach_ami.instrument_realization import (
        notation_instrument_name,
        realization_diagnostics,
    )
    from music_coach_ami.musical_idea_engine import (
        composition_diagnostics,
        composition_to_abc,
        expand_harmony_timeline,
        generate_idea_over_chords,
        generate_lick,
        generate_lick_through_section,
        generate_piano_section_improvisation,
        generate_scale_pattern,
        generate_sequence,
        infer_piano_role,
        play_summary,
    )
    from music_coach_ami.musical_idea_request import (
        musical_idea_to_diagnostics,
        resolve_musical_idea_request,
    )
    from music_coach_ami.coach_instrument import resolve_coach_instrument
    from music_coach_ami.request_resolution import display_coach_instrument
    from music_coach_ami.written_music_context import build_written_music_context

    extra = req.context.extra if isinstance(req.context.extra, dict) else {}
    session_ref = extra.get("session_ref")
    if session_ref is not None:
        try:
            from music_coach_ami.session_access import as_mutable_session

            session_ref = as_mutable_session(session_ref)
        except ImportError:
            session_ref = session_ref if isinstance(session_ref, dict) else {}
    else:
        session_ref = {}

    resolved_inst = resolve_coach_instrument(
        session_ref if isinstance(session_ref, dict) else {},
        question_entity=str(req.entities.instrument or ""),
        ctx_instrument=str(req.context.instrument or ""),
    )
    display_inst = display_coach_instrument(resolved_inst)
    # Notation needs a concrete profile; musician-facing copy keeps "your instrument"
    # when none was selected (no silent Piano in guidance).
    instrument = resolved_inst or "Piano"

    real = realization_diagnostics(instrument, session_state=session_ref)
    notation_inst = notation_instrument_name(
        instrument,
        session_state=session_ref,
        transposing_subtype=str(real.get("selected_transposing_subtype") or ""),
    )

    level = str(req.context.level or "Intermediate").strip()
    focus = str(req.context.practice_focus or "").strip()
    chart = extra.get("chart_snapshot") if isinstance(extra.get("chart_snapshot"), dict) else {}
    meter = str(chart.get("chart_meter") or "4/4")
    bpm = int(chart.get("bpm") or req.context.tempo_bpm or 96)
    active_section = str(chart.get("active_section") or req.context.active_section or "").strip()
    chart_sections = None
    for key in ("chart_sections", "sections"):
        raw = chart.get(key)
        if isinstance(raw, dict) and raw:
            chart_sections = raw
            break
    if chart_sections is None and isinstance(extra.get("chart_sections"), dict):
        chart_sections = extra.get("chart_sections")

    q_text = req.raw_question or req.normalized_question
    requested_section = extract_requested_section(q_text, chart_sections)
    section_resolve = resolve_chart_section(
        requested_section,
        chart_sections=chart_sections,
        fallback_section=active_section,
        fallback_chords=list(chart.get("active_section_chords") or []),
    )

    # Stage C2: "a lick over the ii-V-I in this song" is an exact passage of the verified chart - whole measures, found by root
    # motion and chord quality (song_passages) - not a whole section and not an assumed progression. Span-engine vocabulary
    # (guide / chord tones, pentatonic, approaches ...) keeps its own route.
    ami_passage, ami_passage_others = None, []
    from music_coach_ami import song_passages as _passages

    def _passage_claims(text: str) -> bool:
        # The span Mission engine keeps what it already answered ("Show me voice leading through this ii-V-I", "a bebop-style
        # phrase through this ii-V-I"); a passage is claimed only for a lick / solo / improvisation, or when the request points
        # into the song ("in this song", "in bar 12").
        try:
            from music_coach_ami.exercise_intent import is_span_exercise_request, is_technique_exercise_request, mission_vocabulary
        except ImportError:
            return True
        if mission_vocabulary(text):
            return False
        if not (is_span_exercise_request(text) or is_technique_exercise_request(text)):
            return True
        return bool(re.search(r"\b(?:licks?|solos?|improvis\w*)\b|\bin\s+(?:this|the)\s+(?:song|tune|chart)\b|\bin\s+bar\s*\d+",
                              text, re.I))

    if (isinstance(chart_sections, dict) and chart_sections and _passages.II_V_I.search(q_text or "")
            and not re.search(r"guide[\s-]*tones?|chord[\s-]*tones?|pentatonic|blues|approach|enclos|target|resolv|arpeggio|3rds? and 7ths?",
                              q_text or "", re.I)
            and _passage_claims(q_text or "")):
        # The BAR grid as charted (split bars kept: "Cm7|F7"), not the chord stream, or a half-bar change counts as a bar.
        _raw_bars = chart.get("chart_sections_raw") if isinstance(chart.get("chart_sections_raw"), dict) and chart.get("chart_sections_raw") else chart_sections
        _occ = _passages.find_ii_v_i(_raw_bars)
        if not _occ:
            return {
                "direct_answer": (f"I can't find a ii–V–I in {req.context.active_song_title or 'this chart'}'s verified chords, so I haven't "
                                  "built anything over one."),
                "practice_steps": ["Ask for a lick over a named section or chord instead — for example “over the A section”."],
                "what_to_listen_for": [], "suggested_next_action": "Ask over a section or chord.",
                "notation_abc": "", "notation_abc_sections": [],
                "diagnostics": {"musical_idea_content": True, "passage_not_found": "ii-V-I", "song_relative": True},
            }
        ami_passage, _how = _passages.choose(_occ, q_text, section=str(section_resolve.get("section") or "") if requested_section else "")
        seen_labels = {ami_passage.label}
        for p in _occ:
            if p.label not in seen_labels and not any(o.tokens == p.tokens and o.first_bar == p.first_bar for o in ami_passage_others):
                ami_passage_others.append(p)
                seen_labels.add(p.label)
        section_resolve = {**section_resolve, "section": ami_passage.section,
                           "chords": [_passages.main_chord(t) for t in ami_passage.tokens], "ok": True,
                           "explicit": True, "passage": ami_passage.to_dict(), "passage_choice": _how}

    # AMI M3 (owner 2026-12-13): a LICK is a short idea - about 2 to 4 bars with a beginning, development and resolution - not a
    # 16-bar solo. Without a bar count it takes the section's first ii-V-I (2-4 bars), else the section's first four bars, as an
    # exact passage so Practice with Backing loops just those bars.
    if (ami_passage is None and isinstance(chart_sections, dict) and chart_sections and re.search(r"\blicks?\b", q_text or "", re.I)
            and not re.search(r"\b(?:\d{1,2}|two|three|four|five|six|seven|eight|twelve|sixteen)[\s-]*bars?\b|\bwhole\b|\bentire\b|"
                              r"\bthrough(?:out)?\s+the\b|\bsolo\b|\bimprovis|\bnext\b|\bchords?\b|\bbars?\b|\bthis\b|\btarget\w*|"
                              r"\bover\s+(?:an?\s+)?[A-G][#b]?(?:m(?:aj)?|dim|aug|sus|\d)", q_text or "", re.I)):
        _sec = str(section_resolve.get("section") or "")
        _raw_src = chart.get("chart_sections_raw") if isinstance(chart.get("chart_sections_raw"), dict) and chart.get("chart_sections_raw") else chart_sections
        _slots = [str(t) for t in ((_raw_src or {}).get(_sec) or []) if str(t).strip()]
        if _sec and len(_slots) > 4:
            _short = [p for p in _passages.find_ii_v_i({_sec: _slots}) if 2 <= p.last_bar - p.first_bar + 1 <= 4]
            ami_passage = _short[0] if _short else _passages.Passage(_sec, 1, 4, _slots[:4], [], False, label=f"{_sec}, bars 1–4")
            section_resolve = {**section_resolve, "section": ami_passage.section,
                               "chords": [_passages.main_chord(t) for t in ami_passage.tokens], "ok": True,
                               "explicit": True, "passage": ami_passage.to_dict(), "passage_choice": "short lick"}

    idea = resolve_musical_idea_request(
        q_text,
        default_object="lick",
        instrument=instrument,
        level=level,
        practice_focus=focus,
        meter=meter,
        tempo_bpm=bpm,
        section=str(section_resolve.get("section") or active_section),
        duration_minutes=req.constraints.requested_duration_minutes,
    )
    concert_chords_preview = list(section_resolve.get("chords") or [])
    bars_requested = bool(idea.bars)
    if not idea.bars:
        # Count BARS, not chords: a split bar ("Dm7b5|G7b9") is one bar (owner 2026-12-13: Blue Bossa's 8-bar B section became a
        # "9-bar improvisation" whose ninth bar repeated the first chord).
        n_ch = len(_section_bar_slots(chart, chart_sections, str(section_resolve.get("section") or active_section or ""),
                                      [c for c in concert_chords_preview if str(c).strip()]))
        idea = replace(idea, bars=4 if n_ch <= 1 else min(16, n_ch))
    if requested_section or ami_passage is not None:
        idea = replace(idea, section=str(section_resolve.get("section") or ""), song_relative=True)
    if ami_passage is not None:
        idea = replace(idea, bars=len(ami_passage.tokens))   # exactly the passage's bars, never padded to a 4-bar default

    if section_resolve.get("explicit") and not section_resolve.get("ok"):
        msg = str(section_resolve.get("message") or "That section is not on this chart.")
        return {
            "direct_answer": msg,
            "practice_steps": [
                "Name the exact section in your question, for example one of the numbered ones listed above."
                if section_resolve.get("ambiguous")
                else "Open the active song chart and pick a listed section, or name one of the available sections in your question."
            ],
            "what_to_listen_for": [],
            "suggested_next_action": "Ask again with one of the available section names.",
            "notation_abc": "",
            "notation_abc_sections": [],
            "diagnostics": {
                "musical_idea_content": True,
                "section_resolution": section_resolve,
                "fallback_reason": "section_ambiguous" if section_resolve.get("ambiguous") else "section_not_found",
                "resolved_section": "",
                "song_relative": True,
                **{
                    k: v
                    for k, v in musical_idea_to_diagnostics(idea).items()
                    if k not in {"resolved_section", "section"}
                },
            },
        }

    # Follow-ups ("another one", "make it easier", "move it up" ...) transform the last canonical exercise.
    followup = None
    try:
        from music_coach_ami.exercise_followup import parse_followup

        followup = parse_followup(q_text)
    except Exception:
        followup = None
    if followup is not None:
        from music_coach_ami.exercise_followup import compose_followup_payload

        return compose_followup_payload(
            req,
            idea,
            followup,
            session_ref=session_ref,
            instrument=instrument,
            notation_instrument=notation_inst,
            display_instrument=display_inst,
            bpm=int(idea.tempo_bpm or bpm or 96),
            meter=str(idea.meter or meter),
            chart=chart,
            section_label=str(section_resolve.get("section") or active_section),
            section_chords=list(section_resolve.get("chords") or []),
        )

    # Exercise vocabulary (pentatonic / blues / chord-tone / guide-tone lines) is generated by the
    # Mission/Motif engines through the bridge. Everything else falls through to AMI's own generators.
    exercise_intent = None
    try:
        from music_coach_ami.exercise_intent import parse_exercise_intent

        exercise_intent = parse_exercise_intent(q_text, idea, requested_section=requested_section)
    except Exception:
        exercise_intent = None
    if ami_passage is not None:
        exercise_intent = None   # Stage C2: the passage line is the improvisation engine's (stored, any verified instrument)
    if exercise_intent is not None and exercise_intent.engine_route == "mission_bridge":
        from music_coach_ami.chord_tone_exercise import detect as _cte0
        from music_coach_ami.exercise_scope import exercise_scope_guard as _guard0

        # AMI M3: a whole section - the chord-tone exercise generator covers it, and "an improvisation emphasising guide tones over the
        # bridge" is the improvisation generator's lyrical line (owner 2026-12-13); short spans stay here
        if (_cte0(q_text) is not None or re.search(r"\bimprovis\w*\b|\bsolo\b", q_text or "", re.I)) \
                and _guard0(q_text, exercise_intent, chart, section_resolve, session_ref) is not None:
            exercise_intent = None
    if exercise_intent is not None and exercise_intent.engine_route == "mission_bridge":
        from music_coach_ami.exercise_bridge import compose_exercise_payload
        from music_coach_ami.exercise_context import resolve_active_context
        from music_coach_ami.exercise_scope import exercise_scope_guard

        guarded = exercise_scope_guard(q_text, exercise_intent, chart, section_resolve, session_ref)
        if guarded is not None:
            return guarded

        try:
            ex_ctx, ex_written = resolve_active_context(
                req,
                idea,
                exercise_intent,
                session_ref=session_ref,
                chart=chart,
                instrument=instrument,
                notation_instrument=notation_inst,
                section_label=str(section_resolve.get("section") or active_section),
                section_chords=list(section_resolve.get("chords") or []),
                bpm=bpm,
                meter=str(idea.meter or meter),
            )
            return compose_exercise_payload(
                req,
                idea,
                exercise_intent,
                ex_ctx,
                ex_written,
                session_ref=session_ref,
                display_instrument=display_inst,
                bpm=int(idea.tempo_bpm or bpm or 96),
            )
        except Exception as exc:  # never fall back silently to a generator that cannot express the request
            return {
                "direct_answer": "I couldn't build that exercise right now.",
                "practice_steps": ["Try again, naming a chord or key (for example \"over Am7\")."],
                "what_to_listen_for": [],
                "suggested_next_action": "Ask again with a chord or key named.",
                "notation_abc": "",
                "notation_abc_sections": [],
                "diagnostics": {
                    "musical_idea_content": True,
                    "exercise_bridge": True,
                    "exercise_failed": True,
                    "exercise_failure_reason": f"{type(exc).__name__}: {exc}",
                    "exercise_intent": exercise_intent.to_dict(),
                },
            }

    # AMI's own generators produce a new idea: the last bridge exercise is no longer "the last exercise",
    # so a later "another one" cannot silently vary something older than what the user just got.
    try:
        from music_coach_ami.exercise_bridge import AMI_LAST_EXERCISE_KEY
        from music_coach_ami.session_access import as_mutable_session

        _sess = as_mutable_session(session_ref)
        if _sess is not None and AMI_LAST_EXERCISE_KEY in _sess:
            _sess.pop(AMI_LAST_EXERCISE_KEY, None)
    except Exception:
        pass

    concert_key = str(
        idea.explicit_key
        or chart.get("practice_key")
        or req.context.current_practice_key
        or "C"
    ).strip()
    concert_chords_raw = list(section_resolve.get("chords") or [])
    section_label = str(section_resolve.get("section") or active_section or "").strip()
    # The section's BAR slots as charted ("Am7|D7" is one bar with two chords). The coach's chord list names a split bar's chords one
    # after another, so using it as one chord per bar dropped the second chord and shifted every later bar (owner 2026-12-13: the I'll
    # Remember April bridge ended on Am7 for the whole last bar while the band plays D7 on beat 3).
    bar_slots = (list(ami_passage.tokens) if ami_passage is not None
                 else _section_bar_slots(chart, chart_sections, section_label, concert_chords_raw))
    obj = str(idea.object_type or "lick").strip() or "lick"
    from music_coach_ami import chord_tone_exercise as _cte

    cte_request = _cte.detect(q_text) if concert_chords_raw else None
    if cte_request is not None:
        obj = "exercise"     # AMI M3: an exercise is a systematic chord-tone pattern, not a lick or a warm-up
    song_title = str(req.context.active_song_title or "").strip()
    song_style = str(idea.style or req.entities.style_genre or "").strip()
    if not song_style:
        song_style = style_from_section_harmony(concert_chords_raw)
    piano_role = infer_piano_role(idea, q_text)
    inst_low = str(notation_inst or instrument or "").strip().lower()
    piano_section = (
        ("piano" in inst_low or inst_low == "keyboard")
        and concert_chords_raw
        and (
            piano_role
            or obj in {"improvisation", "melody", "accompaniment", "solo"}
            or idea.song_relative
            and obj in {"improvisation", "melody", "accompaniment", "phrase", "lick"}
            and piano_role
        )
    )
    if piano_role and ("piano" in inst_low or inst_low == "keyboard") and concert_chords_raw:
        piano_section = True
    elif (
        ("piano" in inst_low or inst_low == "keyboard")
        and concert_chords_raw
        and obj in {"improvisation", "melody", "accompaniment", "solo"}
    ):
        piano_section = True
        if not piano_role:
            piano_role = "left_hand" if obj == "accompaniment" else "right_hand"

    pattern_kind, pattern_note, pattern_limit = "", "", ""
    pattern_offset: int | None = None
    chord_following = None
    key_scale = None
    engine_idea = idea
    cf_slots: list[str] = []
    # Choose generator — song-relative status does not override musical object.
    if obj == "pattern" or (
        obj in {"", "general"}
        and idea.tonality
        and "pattern" in (req.normalized_question or "").lower()
    ):
        # M1d: the pattern lives in the Practice Key's own mode (a minor key is not given a major scale) and, when asked, follows the
        # chords. An explicit key or scale in the question still wins, exactly as before.
        from music_coach_ami import scale_pattern_chords as _spc
        from music_coach_ami import scale_pattern_harmony as _sph

        _explicit_scale = bool(idea.explicit_key and idea.tonality) or bool(idea.explicit_key and not chart.get("practice_key"))
        if idea.explicit_key:
            key_scale = _sph.KeyScale(
                _sph.practice_key_scale(idea.explicit_key).tonic, idea.tonality or "major", "explicit_request")
        else:
            _ks = _sph.practice_key_scale(chart.get("practice_key") or req.context.current_practice_key, req.context.song_original_key)
            key_scale = replace(_ks, tonality=idea.tonality) if idea.tonality else _ks
        engine_idea = idea if idea.explicit_key else replace(idea, explicit_key=key_scale.tonic, tonality=idea.tonality or key_scale.tonality)
        key_scale_defaulted = not idea.explicit_key and key_scale.source == "default"
        if not idea.explicit_key and not idea.tonality and key_scale.source == "default" and not concert_chords_raw:
            engine_idea = idea           # no key anywhere: the legacy default, unchanged
        _w_early = build_written_music_context(
            instrument=instrument, practice_concert_key=concert_key, original_song_key=str(req.context.song_original_key or concert_key),
            concert_chords=[], session_state=session_ref, register=idea.register,
            chart_already_in_practice_key=bool(chart.get("sections_in_practice_key")), chart_source=str(chart.get("chart_source") or ""),
        )
        pattern_offset = _sph.exact_offset(notation_inst, int(_w_early.transposition_semitones or 0))   # None: pitch projection unverifiable
        if pattern_offset:
            from music_coach_ami.notation_profile import notation_profile_for_instrument as _profile_for

            _prof = _profile_for(notation_inst)
            _lo, _hi = _sph.written_window(notation_inst, int(_prof.midi_low), int(_prof.midi_high))
            if _hi - _lo < 12:   # the app's window and the horn's real written range barely overlap: no honest line fits
                pattern_offset = None
        want_chords = _sph.wants_chord_following(q_text)
        if want_chords:
            try:
                if not concert_chords_raw:
                    raise _spc.ChordFollowingUnavailable("I don't have this song's chords for that section")
                _offset = pattern_offset
                if _offset is None:
                    raise _spc.ChordFollowingUnavailable(f"I can't verify the written pitch for {notation_inst} yet")
                # The coach's chord list names split-bar chords one after another; the charted bar slots keep their beats.
                _raw_slots = list((chart.get("chart_sections_raw") or {}).get(str(section_resolve.get("section") or active_section)) or [])
                from chord_subdivisions import chord_stream as _chord_stream

                cf_slots = _raw_slots if (_raw_slots and _chord_stream(_raw_slots) == [str(c) for c in concert_chords_raw]) else list(concert_chords_raw)
                cf_bars = int(idea.bars) if bars_requested else min(16, len(cf_slots))
                chord_following = _spc.generate(
                    engine_idea, cf_slots, key_scale, notation_instrument=notation_inst, offset=_offset, bars=cf_bars)
                composition = chord_following.composition
                pattern_kind = "chord_following"
                idea = replace(idea, bars=int(composition.bars))
                engine_idea = replace(engine_idea, bars=int(composition.bars))
                label = f"{idea.bars}-bar chord-following scale pattern"
            except _spc.ChordFollowingUnavailable as exc:
                pattern_limit = f"I couldn't follow the chords: {exc}. Here is a key-based pattern instead."
        if not pattern_kind:
            from music_coach_ami.exercise_scale_pattern import window_args as _window_args

            composition = generate_scale_pattern(
                engine_idea, notation_instrument=notation_inst, **(_window_args(notation_inst, pattern_offset) if pattern_offset else {}))
            pattern_kind = "key_based"
            label = f"{idea.bars}-bar {idea.tonality or idea.style or 'scale'} pattern"
            if not _explicit_scale and not idea.explicit_key and (concert_chords_raw or song_title) and not key_scale_defaulted:
                pattern_note = (
                    f"_This is a key-based pattern in {key_scale.tonic} {key_scale.tonality} (your Practice Key's own mode). It does not follow the "
                    "chord changes — ask for “… over the chord changes” for a pattern that does._"
                )
    elif obj == "exercise" and cte_request is not None:
        from music_coach_ami.musical_idea_engine import generate_chord_tone_exercise

        composition = generate_chord_tone_exercise(idea, bar_slots, notation_instrument=notation_inst, reference_key=concert_key,
                                                   pattern=cte_request["pattern"])
        where = format_section_display_label(section_label) or section_label or "the active section"
        label = f"{idea.bars}-bar exercise in {cte_request['label']} over {where}"
    elif obj == "sequence":
        composition = generate_sequence(idea, notation_instrument=notation_inst)
        label = f"{idea.bars}-bar sequence"
    elif obj == "lick" and concert_chords_raw:
        composition = generate_lick_through_section(
            idea,
            bar_slots,
            notation_instrument=notation_inst,
            reference_key=concert_key,
            piano_role=piano_role if ("piano" in inst_low or inst_low == "keyboard") else "",
            song_title=song_title,
            song_style=song_style,
        )
        where = format_section_display_label(section_label) or section_label or "the active section"
        label = f"{idea.bars}-bar lick over {where}"
    elif piano_section:
        composition = generate_piano_section_improvisation(
            idea,
            bar_slots,
            reference_key=concert_key,
            piano_role=piano_role,
            question=q_text,
        )
        where = format_section_display_label(section_label) or section_label or "the active section"
        role_bit = {
            "right_hand": "right-hand",
            "left_hand": "left-hand",
            "both_hands": "two-hand",
        }.get(piano_role, "piano")
        label = f"{idea.bars}-bar {role_bit} {obj} over {where}"
    elif idea.song_relative or (obj in {"phrase", "lick", "riff", "improvisation", "melody"} and concert_chords_raw and not idea.explicit_key):
        if not concert_chords_raw:
            composition = generate_lick(idea, notation_instrument=notation_inst)
            label = f"{idea.bars}-bar {obj}"
        else:
            song_obj = obj if obj in {"lick", "phrase", "riff", "improvisation", "melody", "solo", "accompaniment"} else "phrase"
            composition = generate_idea_over_chords(
                idea,
                bar_slots,
                notation_instrument=notation_inst,
                reference_key=concert_key,
                object_type=song_obj,
                song_title=song_title,
                song_style=song_style,
                question=q_text,
            )
            where = format_section_display_label(section_label) or section_label or "the active section"
            label = f"{idea.bars}-bar {song_obj} over {where}"
    else:
        composition = generate_lick(idea, notation_instrument=notation_inst)
        key_bit = f" in {idea.explicit_key}" if idea.explicit_key else ""
        ton_bit = f" {idea.tonality}" if idea.tonality else ""
        label = f"{idea.bars}-bar {obj}{ton_bit}{key_bit}".strip()

    timeline_concert = expand_harmony_timeline(concert_chords_raw, int(composition.bars or idea.bars or 4))
    if bar_slots != list(concert_chords_raw):
        from music_coach_ami.melodic_motion import _active_chord_at_beat as _first_chord

        timeline_concert = [_first_chord(t, 0.0) for t in expand_harmony_timeline(bar_slots, int(composition.bars or idea.bars or 4))]
    written_ctx = build_written_music_context(
        instrument=instrument,
        practice_concert_key=concert_key if not idea.explicit_key else (
            idea.explicit_key if not str(idea.tonality).endswith("minor") else idea.explicit_key
        ),
        original_song_key=str(req.context.song_original_key or concert_key),
        concert_chords=timeline_concert,
        session_state=session_ref,
        register=idea.register,
        chart_already_in_practice_key=bool(chart.get("sections_in_practice_key")),
        chart_source=str(chart.get("chart_source") or ""),
    )

    if ami_passage is not None:
        # Stage C2: the generator works a chord per bar; every note is now labelled with the chord sounding at its exact beat (split
        # bars included) and refitted where that chord differs - rhythm and contour unchanged - so the line matches what Backing plays.
        try:
            from music_coach_ami import scale_pattern_harmony as _sph_c2

            _fitted, _refit = _passages.fit_line_to_passage(
                composition.events, list(ami_passage.tokens),
                _sph_c2.practice_key_scale(concert_key, str(req.context.song_original_key or "")))
            composition = replace(composition, events=tuple(_fitted))
        except Exception:
            pass
    concert_composition = composition   # M1d: the scale-pattern adapter structures the concert-pitch result
    concert_tonic = composition.tonic or idea.explicit_key or concert_key
    concert_tonality = composition.tonality or idea.tonality or ""
    # A line built over a song's chords has no scale of its own (tonality ""), so the ABC writer fell back to the parallel MAJOR
    # signature: every minor song was notated in its parallel major (A minor as K:A, C minor as K:C, alto F# major for A minor) -
    # pre-existing, found 2026-12-01. Such a line takes the Practice Key's own mode for its signature and key text; pitches and
    # their spelling are unchanged (the writer marks whatever accidentals the right signature needs).
    sig_tonality = ""
    if not composition.tonality and not idea.tonality:
        try:
            from music_coach_ami import scale_pattern_harmony as _sph_sig

            _pks = _sph_sig.practice_key_scale(concert_key, str(req.context.song_original_key or ""))
            if _pks.source != "default" and "minor" in str(_pks.tonality) and _pks.tonic == str(concert_tonic).rstrip("m"):
                sig_tonality = "natural minor"
                concert_tonality = sig_tonality
                concert_tonic = _pks.tonic          # "A natural minor", not "Am natural minor"
        except Exception:
            sig_tonality = ""
    concert_event_chords = [e.chord for e in composition.events if e.chord]
    written_note = ""
    if pattern_kind == "chord_following":
        from music_coach_ami import scale_pattern_chords as _spc2
        from music_coach_ami import scale_pattern_harmony as _sph2

        _off = _sph2.exact_offset(notation_inst, int(written_ctx.transposition_semitones or 0)) or 0
        composition = _spc2.written_composition(
            chord_following, _off, written_key=str(written_ctx.written_key or ""), semitones_mod12=int(written_ctx.transposition_semitones or 0))
        if _off:
            written_note = (
                f"**Concert key:** {concert_tonic}"
                + (f" {concert_tonality}" if concert_tonality else "")
                + f"  \n**Written key:** {composition.tonic}"
                + (f" {composition.tonality or concert_tonality}" if (composition.tonality or concert_tonality) else "")
                + f" for **{notation_inst}**"
            ).strip()
    elif pattern_kind == "key_based" and pattern_offset:
        from music_coach_ami import scale_pattern_chords as _spc3

        composition = _spc3.key_based_written(composition, pattern_offset, written_key=str(written_ctx.written_key or ""))
        written_note = (
            f"**Concert key:** {concert_tonic}"
            + (f" {concert_tonality}" if concert_tonality else "")
            + f"  \n**Written key:** {composition.tonic}"
            + (f" {composition.tonality or concert_tonality}" if (composition.tonality or concert_tonality) else "")
            + f" for **{notation_inst}**"
        ).strip()
    elif (
        written_ctx.written_transposition_applied
        and written_ctx.written_key
        and written_ctx.written_key.rstrip("m") != str(concert_tonic).rstrip("m")
    ):
        composition = _transpose_composition_preserving_degrees(
            composition,
            written_ctx.written_key,
            int(written_ctx.transposition_semitones),
            written_ctx.notation_profile,
            concert_key=str(written_ctx.practice_concert_key or concert_key),
            notation_instrument=notation_inst,
        )
        written_note = (
            f"**Concert key:** {concert_tonic}"
            + (f" {concert_tonality}" if concert_tonality else "")
            + f"  \n**Written key:** {composition.tonic}"
            + (f" {composition.tonality or concert_tonality}" if (composition.tonality or concert_tonality) else "")
            + f" for **{notation_inst}**"
        ).strip()

    if sig_tonality and not composition.tonality:
        composition = replace(composition, tonality=sig_tonality)
    bpm_out = int(idea.tempo_bpm or bpm or 96)
    object_words = str(composition.object_type or obj or "idea").replace("_", " ")
    if object_words == "lick" and re.search(r"\bmotif", str(req.raw_question or req.normalized_question or ""), re.I):
        object_words = "motif"   # built by the lick engine, named the way the musician asked
    object_title = object_words.title()
    section_display = format_section_display_label(section_label) or section_label
    if idea.song_relative and section_display:
        title = f"{idea.bars}-Bar {object_title} Over {section_display}"
        if written_note:
            title = (
                f"{title} — Written in {composition.tonic}{' minor' if sig_tonality else ''} for {notation_inst}"
            )
    elif written_note and composition.tonic and composition.object_type != "pattern":
        # An improvisation / lick / phrase is named for what it is and where it goes, never for the scale under it (owner
        # 2026-12-07: "Natural Minor In F# (written)" for a 4-bar improvisation over a section was confusing).
        minor = "minor" in str(composition.tonality or concert_tonality or "").lower()
        title = (f"{idea.bars}-Bar {object_title}" + (f" Over {section_display}" if section_display else "")
                 + f" — Written in {composition.tonic}{' minor' if minor else ''} for {notation_inst}")
    elif written_note and composition.tonic:
        ton_title = (composition.tonality or concert_tonality or label).replace("_", " ").title()
        title = f"{ton_title} In {composition.tonic} (written)"
    else:
        title = label.title()
    if pattern_kind == "chord_following":
        title = f"{idea.bars}-Bar Chord-Following Scale Pattern" + (f" — Written in {composition.tonic} for {notation_inst}" if written_note else "")
    abc, abc_diag = composition_to_abc(composition, title=title, bpm=bpm_out)

    scale_pattern_diag: dict[str, Any] = {}
    sp_ex = None
    # Only 7-note scales (and chord-following lines) become exercises: pentatonic / blues patterns stay on the legacy path that dev's own
    # tests pin (no stored exercise, so "another one" after one says there is nothing to build on).
    _structurable = pattern_kind == "chord_following" or (
        len(tuple(concert_composition.scale_spelling or ())) == 7 and not re.search(r"pentatonic|blues", q_text, re.I)
    )
    if pattern_kind and abc and composition.object_type == "pattern" and not _structurable:
        scale_pattern_diag = {"scale_pattern_exercise_skipped": "not a 7-note scale: pentatonic and blues patterns are not structured"}
    if pattern_kind and abc and composition.object_type == "pattern" and _structurable:
        try:  # structured, revisable exercise; the answer the player sees is exactly the one built above
            from music_coach_ami.exercise_bridge import store_last_exercise
            from music_coach_ami.exercise_scale_pattern import build_exercise, context_for

            sp_ctx = context_for(
                written_ctx=written_ctx, concert_key=concert_key, instrument=instrument, notation_instrument=notation_inst,
                song_title=song_title, section=str(section_label or ""), level=str(idea.difficulty or idea.level or ""),
                practice_focus=str(getattr(req.context, "practice_focus", "") or ""), meter=str(composition.meter or "4/4"),
                bpm=bpm_out, key=key_scale, original_key=str(req.context.song_original_key or ""),
            )
            sp_ex = build_exercise(
                kind=pattern_kind, written=composition, concert=concert_composition, idea=engine_idea, ctx=sp_ctx, question=q_text,
                title=title, written_note=written_note, key=key_scale, notation_instrument=notation_inst,
                chord_following=chord_following, section_slots=list(cf_slots) if chord_following is not None else list(concert_chords_raw),
            )
            sp_ex.tempo_bpm = int(bpm_out)
            if not sp_ex.validation.get("ok"):
                bad = next((c for c in sp_ex.validation["checks"] if not c["ok"]), {})
                raise ValueError(f"validation failed: {bad.get('name')}: {bad.get('detail')}")
            sp_stored = store_last_exercise(session_ref, sp_ex)
            scale_pattern_diag = {
                "generated_exercise_id": sp_ex.id, "generated_exercise": sp_ex.to_dict(), "exercise_validation": sp_ex.validation,
                "last_exercise_stored": sp_stored, "scale_pattern_exercise": True, "scale_pattern_kind": pattern_kind,
            }
        except Exception as exc:  # the legacy answer is returned unchanged if it cannot be structured safely
            sp_ex = None
            scale_pattern_diag = {"scale_pattern_exercise_failed": f"{type(exc).__name__}: {exc}"}
    # Stage B: a song improvisation / lick / phrase over the chart's real chords becomes a stored, revisable exercise - exactly the line
    # shown (verified to re-render byte for byte), so "make it harder", "undo" ... act on it instead of on nothing.
    if (not pattern_kind and abc and obj in ("improvisation", "lick", "phrase", "riff", "melody", "solo", "exercise") and concert_chords_raw
            and not piano_section and (idea.song_relative or not idea.explicit_key)):
        try:
            from music_coach_ami import scale_pattern_harmony as _sph_b
            from music_coach_ami.exercise_scale_pattern import context_for as _ctx_for
            from music_coach_ami.exercise_song_improv import build_exercise as _build_improv

            _key = _sph_b.practice_key_scale(concert_key, str(req.context.song_original_key or ""))
            _lvl = str(idea.difficulty or idea.level or "")
            _ctx = _ctx_for(written_ctx=written_ctx, concert_key=concert_key, instrument=instrument, notation_instrument=notation_inst,
                            song_title=song_title, section=str(section_label or ""), level=_lvl,
                            practice_focus=str(getattr(req.context, "practice_focus", "") or ""), meter=str(composition.meter or "4/4"),
                            bpm=bpm_out, key=_key, original_key=str(req.context.song_original_key or ""))
            imp_ex = _build_improv(concert=concert_composition, written=composition, abc_shown=abc, ctx=_ctx, key=_key, question=q_text,
                                   title=title, bpm=bpm_out, section=str(section_label or ""), timeline=list(timeline_concert),
                                   object_type=str(composition.object_type or obj), notation_instrument=notation_inst, level=_lvl,
                                   passage=ami_passage.to_dict() if ami_passage is not None else None)
            scale_pattern_diag = {"generated_exercise_id": imp_ex.id, "generated_exercise": imp_ex.to_dict(), "last_exercise_stored": True,
                                  "song_improv_exercise": True, "exercise_validation": imp_ex.validation}
        except Exception as exc:   # unverifiable: the line is shown unstored, exactly as before
            scale_pattern_diag = {"song_improv_exercise_failed": f"{type(exc).__name__}: {exc}"}
    if pattern_kind:
        scale_pattern_diag.setdefault("scale_pattern_kind", pattern_kind)
        if key_scale is not None:
            scale_pattern_diag["scale_key"] = {"tonic": key_scale.tonic, "tonality": key_scale.tonality, "source": key_scale.source}
        if pattern_limit:
            scale_pattern_diag["chord_following_unavailable"] = pattern_limit

    ton = idea.tonality or composition.tonality or composition.style
    lick_meta = dict(getattr(composition, "motif_meta", None) or {})
    motif_bars = int(lick_meta.get("motif_bars") or 0)
    core_word = "motif" if re.search(r"\bmotif", q_text, re.I) else "lick"
    # A short lick (2-4 bars, owner 2026-12-13) is ONE phrase: say its real length and where it sits, not the core motif's length.
    lick_bars = int(composition.bars or idea.bars or 0)
    short_lick = obj == "lick" and ami_passage is not None and 0 < lick_bars <= 4   # a passage of a longer section, not a whole short one
    short_where = (f"{section_display}, bars {ami_passage.first_bar}–{ami_passage.last_bar}"
                   if short_lick and ami_passage is not None and ami_passage.last_bar - ami_passage.first_bar + 1 == lick_bars else section_display)
    if short_lick and idea.song_relative and section_display:
        direct = f"**{lick_bars}-bar {core_word} over {short_where}**"
        if motif_bars and motif_bars < lick_bars:
            direct += (f"\n\nIt opens with a {motif_bars}-bar idea, then develops it and resolves in bar {lick_bars}.")
        if written_note:
            direct = f"{direct}\n\n{written_note}"
    elif obj == "lick" and motif_bars and idea.song_relative and section_display:
        core_label = f"{motif_bars} bar{'s' if motif_bars != 1 else ''}"
        direct = (
            f"**Core {core_word} — {core_label}**\n\n"
            f"Then the same idea moves through **{section_display}**."
        )
        if written_note:
            direct = f"{direct}\n\n{written_note}"
    elif written_note and idea.explicit_key:
        direct = f"**Try this {idea.bars}-bar {ton} idea**\n\n{written_note}"
    elif idea.song_relative and section_display:
        direct = f"**Try this {idea.bars}-bar {object_words} over {section_display}:**"
        if written_note:
            direct = f"{direct}\n\n{written_note}"
    elif idea.explicit_key and ton:
        direct = f"**Try this {idea.bars}-bar {ton} pattern in {idea.explicit_key}:**"
    else:
        direct = f"**Try this {label.strip()}:**"

    if pattern_limit:
        direct = f"{direct}\n\n{pattern_limit}"
    if sp_ex is not None and pattern_kind == "key_based" and pattern_note:
        direct = f"{direct}\n\n{pattern_note}"
    if sp_ex is not None and re.search(r"chromatic|approach|syncopat|off-?beats?|anticipat|displac|enclosure|bebop", q_text, re.I):
        direct = (f"{direct}\n\n_I built the plain pattern first. Say “add chromatic approaches”, “make the rhythm more syncopated” or "
                  "“add anticipations of the next chord” and I'll revise this same exercise._")
    if pattern_kind and sp_ex is None and "scale_pattern_exercise_failed" in scale_pattern_diag and "scale_pattern_exercise_skipped" not in scale_pattern_diag:
        direct = (
            f"{direct}\n\n_I can't verify the written pitch and range for {notation_inst} yet, so this pattern is shown as it is but I can't "
            "revise it in conversation (slower, harder, undo ...) — ask for a new one any time._"
        )
    steps = [
        f"**{object_title}** — read the staff notation below.",
        f"Use a comfortable register on **{display_inst}**.",
        "**How to play it**",
        *play_summary(composition),
    ]
    if obj == "lick" and motif_bars and section_display:
        adaptations = list(lick_meta.get("adaptations") or [])
        move_lines: list[str] = []
        last_i = len(adaptations) - 1
        for i, ad in enumerate(adaptations):
            bars = list(ad.get("bars") or [])
            if len(bars) >= 2 and bars[0] != bars[1]:
                span = f"Bars {bars[0]}–{bars[1]}"
            elif bars:
                span = f"Bar {bars[0]}"
            else:
                continue
            if i == 0:
                kind = "original motif"
            elif i == last_i:
                kind = "adapted/resolving motif"
            else:
                kind = "adapted motif"
            move_lines.append(f"{span}: {kind}")
        head = (f"**{lick_bars}-bar {core_word} over {short_where}** — learn it as one phrase, beginning to resolution."
                if short_lick else
                f"**Core {core_word} — {motif_bars} bar{'s' if motif_bars != 1 else ''}** — learn this compact idea first.")
        steps = [
            head,
            f"**How it moves through {short_where if short_lick else section_display}**",
            *move_lines,
            f"Use a comfortable register on **{display_inst}**.",
            "**How to play it**",
            *play_summary(composition),
        ]
    if sp_ex is not None and pattern_kind == "chord_following":
        from music_coach_ami.exercise_scale_pattern import describe_harmony

        steps = [*steps, *describe_harmony(sp_ex)]
    if written_note:
        steps.insert(1, written_note)
    if ami_passage is not None:
        # Stage C2: say exactly which bars and beats the line is built over (concert, the song's own chart), and where else it occurs.
        steps.insert(0, f"**Passage:** {ami_passage.label} — {ami_passage.describe()} (concert).")
        if ami_passage_others:
            where = "; ".join(f"{p.section} bar{'s' if p.last_bar > p.first_bar else ''} {p.first_bar}"
                              f"{'–' + str(p.last_bar) if p.last_bar > p.first_bar else ''}" for p in ami_passage_others[:6])
            steps.insert(1, f"Other ii–V–Is in this chart: {where}. Ask for one by bar — for example “over the ii–V–I in bar "
                            f"{ami_passage_others[0].first_bar}”.")
    listen = [
        "Even rhythm across the bar line",
        "Clean direction changes" if idea.direction else "Clear phrase shape",
        "Target notes land with intention",
        "Tone and articulation match your practice focus",
    ]

    bars_with_events = sorted({e.bar_index for e in composition.events})
    written_event_chords = [e.chord for e in composition.events if e.chord]
    idea = replace(idea, piano_role=piano_role or idea.piano_role)
    from music_coach_ami.note_name_display import rows_from_events
    diag = {
        "musical_idea_content": True,
        **realization_diagnostics(instrument, session_state=session_ref),
        **musical_idea_to_diagnostics(idea),
        **composition_diagnostics(composition),
        "note_name_rows": rows_from_events(composition.events),
        **abc_diag,
        **scale_pattern_diag,
        "resolved_instrument": instrument,
        "notation_instrument": notation_inst,
        "practice_concert_key": concert_key,
        "written_key": written_ctx.written_key,
        "notation_abc_present": bool(abc),
        "bars_generated": composition.bars,
        "bars_with_events": bars_with_events,
        "bars_with_events_count": len(bars_with_events),
        "harmonic_timeline_concert": list(timeline_concert),
        "harmonic_timeline_written": list(written_ctx.written_chords),
        "concert_event_chords_preview": concert_event_chords[:8],
        "written_event_chords_preview": written_event_chords[:8],
        "notation_clef": composition.notation_profile.clef,
        "requested_object": obj,
        "resolved_object": composition.object_type,
        "requested_section": requested_section,
        "resolved_section": section_label,
        "piano_role": piano_role or idea.piano_role or None,
        "staff_assignment": composition.notation_profile.clef,
        "generation_strategy": composition.strategy,
        "difficulty_level": str(idea.difficulty or idea.level or ""),
        "written_music_context": written_ctx.to_diagnostics(),
        "section_resolution": section_resolve,
        "melody_source": str((getattr(composition, "motif_meta", None) or {}).get("melody_source") or "none"),
        "chart_in_instrument_key": bool(session_ref.get("show_chart_in_instrument_key"))
        if isinstance(session_ref, dict)
        else None,
    }
    return {
        "direct_answer": direct,
        "practice_steps": steps,
        "what_to_listen_for": listen,
        "suggested_next_action": (
            "Loop the line at a slower tempo, then raise BPM by 4–8 once it is clean three times."
        ),
        "notation_abc": abc,
        "notation_abc_sections": [abc] if abc else [],
        "diagnostics": diag,
    }
