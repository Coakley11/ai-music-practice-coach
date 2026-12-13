"""Editable song improvisation (AMI phase 2, Stage B).

A song improvisation / lick / phrase line over the active chart used to be shown and then forgotten, so "make it harder", "use more
sixteenth notes", "undo" ... could only be answered with "that line isn't stored". This module stores the line the engine produced as a
versioned ``GeneratedExercise`` - the engine's OWN concert-pitch events (pitch, octave, duration, bar, beat, chord, tone role) and the
written events the player was shown - and answers revisions with deterministic operations on those events:

* ``sixteenths`` - "use more sixteenth notes" / "make it harder": eighth notes on the beat become two sixteenths, the second a scale
  passing tone or a chromatic approach into the next note; every other note, every duration total and every bar line is kept.
* ``start_third`` - "start each phrase on the third": the first note of each phrase becomes the 3rd of its chord (nearest octave).
* ``new_notes`` - "keep the rhythm but change the notes (to fit the harmony)": same onsets and durations, same up/down contour; strong
  beats land on chord tones, the rest on the chord's scale, and the pitches differ from the old ones wherever the harmony allows.
* ``descending`` - "make it descending": the contour is inverted (a rising line falls) and re-fitted to the same chords.
* ``explain`` - read-only: every note named against the chord it sounds over.

Nothing regenerates music: a revision that cannot be done is refused in words and the exercise is left exactly as it was. Undo / redo
are the conversation's version history (``conversation_state``), so they restore exact earlier versions.

The written part is always derived from concert pitch with the instrument's verified exact offset (octave included); version 1 is
stored only if the line the player was shown IS that projection and re-renders byte-for-byte to the same notation.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from dataclasses import replace
from fractions import Fraction
from typing import Any, Mapping

from music_coach_ami import scale_pattern_harmony as sph
from music_coach_ami.exercise_model import ROUTE_LEGACY, ExerciseIntent, GeneratedExercise

ENGINE = "musical_idea_engine"
ENGINE_DETAIL = "song_improvisation"
OBJECTS = frozenset({"improvisation", "lick", "phrase", "riff", "melody", "solo"})
_CORE = ("R", "3", "5", "7", "6")
_ROLE_LETTER_STEPS = {"R": 0, "9": 1, "3": 2, "11": 3, "5": 4, "6": 5, "13": 5, "7": 6}


def _clean(value: object) -> str:
    return str(value or "").strip()


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:12]


def is_song_improv(exd: Any) -> bool:
    d = exd.to_dict() if isinstance(exd, GeneratedExercise) else exd
    return isinstance(d, dict) and d.get("engine") == ENGINE and d.get("engine_detail") == ENGINE_DETAIL


# ------------------------------------------------------------------------------------------------------------------- events
def _is_rest(ev: Any) -> bool:
    return str(ev.duration or "").lower().startswith("rest") or not _clean(ev.spelled)


def _midi(ev: Any) -> int:
    return sph.midi_of(ev.spelled, int(ev.octave))


def _onset_frac(ev: Any) -> Fraction:
    return Fraction(float(ev.beat)).limit_denominator(12)


def _strong(ev: Any) -> bool:
    return _onset_frac(ev).denominator == 1


def _chord_roles(chord: str) -> dict[int, str]:
    try:
        return sph.chord_tone_roles(chord) if _clean(chord) else {}
    except Exception:
        return {}


def _chord_tones(chord: str) -> set[int]:
    return {pc for pc, role in _chord_roles(chord).items() if role in _CORE}


def _scale_names(chord: str, key: sph.KeyScale) -> list[str]:
    try:
        return list(sph.chord_scale_for(chord, key).notes)
    except Exception:
        return []


def _spell_in_chord(pc: int, chord: str, key: sph.KeyScale) -> str:
    """Spell a pitch class as the chord / its scale writes it (letter-correct), falling back to the chord-role letter."""
    for name in _scale_names(chord, key):
        if sph.pc_of(name) == pc:
            return name
    role = _chord_roles(chord).get(pc)
    root, _q = sph._split_chord(chord)
    if role in _ROLE_LETTER_STEPS and root:
        try:
            return sph._spell("CDEFGAB".index(root[0].upper()) + _ROLE_LETTER_STEPS[role], pc)
        except Exception:
            pass
    from music_theory import spell_note_in_key

    return spell_note_in_key(pc, key.token)


def _allowed(ev: Any, key: sph.KeyScale, *, strong: bool) -> set[int]:
    tones = _chord_tones(ev.chord)
    if strong or not tones:
        return tones
    scale = {sph.pc_of(n) for n in _scale_names(ev.chord, key)}
    return scale or tones


def _place(ev: Any, midi: int, chord: str, key: sph.KeyScale, *, role: str = "") -> Any:
    name = _spell_in_chord(midi % 12, chord, key)
    return replace(ev, spelled=name, octave=sph.octave_for(name, midi), pitch_class=midi % 12,
                   tone_role=role or ("chord_tone" if (midi % 12) in _chord_tones(chord) else "passing"))


def serialize(events: Any) -> list[dict[str, Any]]:
    from music_coach_ami.exercise_scale_pattern import serialize_events

    return serialize_events(events)


def events_from(rows: list[dict[str, Any]]) -> tuple[Any, ...]:
    from music_coach_ami.exercise_scale_pattern import _events_from

    return _events_from(rows)


# ----------------------------------------------------------------------------------------------------------------- render
def _composition(ex: GeneratedExercise, written_rows: list[dict[str, Any]]) -> Any:
    from music_coach_ami.musical_idea_engine import MusicalIdeaComposition
    from music_coach_ami.notation_profile import apply_register_override, notation_profile_for_instrument

    prov = ex.provenance
    profile = apply_register_override(notation_profile_for_instrument(ex.context.notation_instrument or ex.context.instrument),
                                      _clean(prov.get("register")))
    if _clean(prov.get("clef")) and _clean(prov.get("clef")) != _clean(profile.clef):
        profile = replace(profile, clef=_clean(prov.get("clef")))   # the clef the line was shown in (a piano right-hand lick: treble)
    return MusicalIdeaComposition(
        events=events_from(written_rows), reference_key=_clean(prov.get("written_reference_key")), meter=ex.meter, bars=ex.bars,
        object_type=_clean(prov.get("object_type")) or "improvisation", style=_clean(prov.get("style")), notation_profile=profile,
        strategy=_clean(prov.get("strategy")), tonic=_clean(prov.get("written_tonic")), tonality=_clean(prov.get("written_tonality")),
        scale_spelling=tuple(prov.get("written_scale_spelling") or ()), validation_errors=(), validation_ok=True,
        motif_meta=dict(prov.get("motif_meta") or {}),
    )


def render(ex: GeneratedExercise, *, bpm: int) -> str:
    """The same writer as the first answer, fed the stored WRITTEN events."""
    from music_coach_ami.musical_idea_engine import composition_to_abc

    abc, _diag = composition_to_abc(_composition(ex, ex.provenance["written_events"]), title=_clean(ex.provenance.get("title")),
                                    bpm=int(bpm or 96))
    return abc


def _written_from_concert(concert: Any, ex: GeneratedExercise) -> list[Any]:
    chord_map = dict(ex.provenance.get("chord_map") or {})
    return sph.exact_written_events(concert, int(ex.provenance["offset"]), chord_fn=lambda c: chord_map.get(c, c))


# ------------------------------------------------------------------------------------------------------------------ build
def _rhythm(events: Any, meter: str) -> list[dict[str, Any]]:
    from music_coach_ami.exercise_scale_pattern import _rhythm_events

    return _rhythm_events(events, meter)


def _fill_check(events: Any, meter: str, bars: int) -> tuple[bool, str]:
    from music_coach_ami.musical_idea_engine import _beats_per_bar

    total = sum(Fraction(r["dur"]) for r in _rhythm(events, meter))
    per_bar = Fraction(_beats_per_bar(meter)).limit_denominator(4)
    return total == per_bar * int(bars), f"{total} beats / {bars} bars"


def _core_fields(concert: Any, meter: str) -> dict[str, Any]:
    notes_ev = [e for e in concert if not _is_rest(e)]
    chords: list[str] = []
    assignment: list[int] = []
    roles: list[str] = []
    for e in notes_ev:
        if e.chord not in chords:
            chords.append(e.chord)
        assignment.append(chords.index(e.chord))
        roles.append(_chord_roles(e.chord).get(sph.pc_of(e.spelled), ""))
    return {"notes": [_clean(e.spelled) for e in notes_ev], "midi": [_midi(e) for e in notes_ev], "rhythm_events": _rhythm(concert, meter),
            "chords": chords, "chord_assignment": assignment, "chord_roles": roles, "n": len(notes_ev)}


def build_exercise(*, concert: Any, written: Any, abc_shown: str, ctx: Any, key: sph.KeyScale, question: str, title: str, bpm: int,
                   section: str, timeline: list[str], object_type: str, notation_instrument: str, level: str,
                   passage: dict[str, Any] | None = None) -> GeneratedExercise:
    """Version 1 from the engine's own result. Raises ``ValueError`` if it cannot be verified (the caller keeps the unstored answer)."""
    from music_coach_ami.exercise_scale_pattern import _verify_pair, projection_offset

    offset = projection_offset(notation_instrument, ctx)
    c_all, w_all = list(concert.events), list(written.events)
    if len(c_all) != len(w_all) or any(_is_rest(c) != _is_rest(w) for c, w in zip(c_all, w_all)):
        raise ValueError("written and concert lines differ in shape")
    # What the player READS is the truth: the written line can sit in a different octave from the engine's concert sketch (the written
    # projection re-registers it for the instrument). The stored sounding line is the written line minus the exact offset, spelled as the
    # engine spelled it - accepted only if every note differs from the engine's by whole octaves (same pitch classes).
    fixed = []
    for c, w in zip(c_all, w_all):
        if _is_rest(c):
            fixed.append(c)
            continue
        target = _midi(w) - offset
        if (target - _midi(c)) % 12:
            raise ValueError(f"written {w.spelled}{w.octave} is not a transposition of concert {c.spelled}{c.octave}")
        fixed.append(replace(c, octave=sph.octave_for(c.spelled, target)))
    c_all = fixed
    c_notes = [e for e in c_all if not _is_rest(e)]
    w_notes = [e for e in w_all if not _is_rest(e)]
    if not c_notes:
        raise ValueError("no notes")
    _verify_pair(w_notes, c_notes, offset, notation_instrument, written.notation_profile)
    meter = concert.meter or "4/4"
    ok_fill, fill_detail = _fill_check(c_all, meter, int(concert.bars))
    if not ok_fill:
        raise ValueError(f"durations do not fill the bars ({fill_detail})")
    chord_map = {c.chord: w.chord for c, w in zip(c_all, w_all) if c.chord}
    core = _core_fields(c_all, meter)
    intent = ExerciseIntent(raw_question=question, vocabulary="song_improvisation", form=object_type, scope="section",
                            length_bars=int(concert.bars), level_override=level, engine_route=ROUTE_LEGACY,
                            route_reason="song improvisation: AMI's own generator; stored by exercise_song_improv")
    prov = {
        "engine": ENGINE, "kind": ENGINE_DETAIL, "title": title, "object_type": object_type, "section": section,
        "timeline_concert": list(timeline), "offset": offset, "chord_map": chord_map, "practice_concert_key": key.token,
        "key": {"tonic": key.tonic, "tonality": key.tonality, "source": key.source},
        "concert_events": serialize(c_all), "written_events": serialize(w_all),
        "written_reference_key": written.reference_key, "written_tonic": written.tonic, "written_tonality": written.tonality,
        "written_scale_spelling": list(written.scale_spelling), "style": written.style, "strategy": written.strategy,
        "register": "", "clef": _clean(getattr(written.notation_profile, "clef", "")), "motif_meta": dict(getattr(written, "motif_meta", None) or {}), "ops": [],
        "passage": dict(passage) if passage else None,   # Stage C2: exact bars of the chart (section, first/last bar, chord beats)
    }
    n = core["n"]
    ex = GeneratedExercise(
        id="ex-" + _sha({"m": core["midi"], "r": [(r["on"], r["dur"]) for r in core["rhythm_events"]], "c": core["chords"], "k": ENGINE_DETAIL}),
        intent=intent, context=ctx, engine=ENGINE, engine_detail=ENGINE_DETAIL, vocabulary="song_improvisation",
        collection_label=f"{object_type} over {section or 'the section'}", chord=core["chords"][0] if core["chords"] else "",
        tonic=key.tonic, mode=key.tonality, notes=core["notes"], midi=core["midi"], rhythm_events=core["rhythm_events"], meter=meter,
        bars=int(concert.bars), chord_roles=core["chord_roles"], chord_assignment=core["chord_assignment"], chords=core["chords"],
        articulation=[""] * n, dynamics=[""] * n, accents=[False] * n, slur_groups=[0] * n,
        validation={"ok": True, "checks": [{"name": "written_equals_concert_plus_offset", "ok": True, "detail": f"+{offset}"},
                                          {"name": "durations_fill_bars", "ok": True, "detail": fill_detail}], "info": {"offset": offset}},
        provenance=prov, tempo_bpm=int(bpm or 96),
    )
    ex.written = {"applied": bool(ctx.written_transposition_applied), "key": ctx.written_key or ctx.concert_key,
                  "notes": [_clean(e.spelled) for e in w_notes], "midi": [_midi(e) for e in w_notes], "semitones": offset}
    if render(ex, bpm=bpm) != abc_shown:
        raise ValueError("re-rendering the stored line does not reproduce the notation shown")
    return ex


def _derive(parent: GeneratedExercise, concert: list[Any], op: str, summary: str, extra: dict[str, Any]) -> GeneratedExercise:
    """A new version from new concert events: written derived with the verified offset, everything re-checked."""
    extra = dict(extra)
    bars = int(extra.pop("_bars", 0) or parent.bars)
    ok_fill, fill_detail = _fill_check(concert, parent.meter, bars)
    if not ok_fill:
        raise ValueError(f"durations do not fill the bars ({fill_detail})")
    prov_update = extra.pop("_prov", None) or {}
    new_context = extra.pop("_context", None)
    written_key = extra.pop("_written_key", None)
    prov = copy.deepcopy(parent.provenance)
    prov.update(prov_update)
    cmap = dict(prov.get("chord_map") or {})
    written = sph.exact_written_events(concert, int(prov["offset"]), chord_fn=lambda c: cmap.get(c, c))
    core = _core_fields(concert, parent.meter)
    prov["concert_events"], prov["written_events"] = serialize(concert), serialize(written)
    prov["ops"] = [*list(prov.get("ops") or []), op]
    n = core["n"]
    child = replace(
        parent, id="ex-" + _sha({"m": core["midi"], "r": [(r["on"], r["dur"]) for r in core["rhythm_events"]], "c": core["chords"],
                                 "ops": prov["ops"], "p": parent.id}),
        context=new_context or parent.context, bars=bars,
        tonic=(prov.get("key") or {}).get("tonic") or parent.tonic,
        notes=core["notes"], midi=core["midi"], rhythm_events=core["rhythm_events"], chords=core["chords"],
        chord_assignment=core["chord_assignment"], chord_roles=core["chord_roles"], articulation=[""] * n, dynamics=[""] * n,
        accents=[False] * n, slur_groups=[0] * n, provenance=prov, parent_id=parent.id,
        transform={"kind": op, "summary": summary, **extra},
        validation={"ok": True, "checks": [{"name": "durations_fill_bars", "ok": True, "detail": fill_detail},
                                           {"name": "written_equals_concert_plus_offset", "ok": True, "detail": f"+{prov['offset']}"}],
                    "info": {"offset": prov["offset"]}},
    )
    child.written = {**dict(parent.written), "notes": [_clean(e.spelled) for e in written if not _is_rest(e)],
                     "midi": [_midi(e) for e in written if not _is_rest(e)], **({"key": written_key} if written_key else {})}
    return child


# ---------------------------------------------------------------------------------------------------------------- context
def _key(ex: GeneratedExercise) -> sph.KeyScale:
    k = ex.provenance.get("key") or {}
    return sph.KeyScale(tonic=_clean(k.get("tonic")) or "C", tonality=_clean(k.get("tonality")) or "major", source=_clean(k.get("source")))


def _bounds(ex: GeneratedExercise) -> tuple[int, int]:
    from music_coach_ami.exercise_scale_pattern import _concert_bounds

    comp = _composition(ex, ex.provenance["written_events"])
    return _concert_bounds(ex.context.notation_instrument or ex.context.instrument, comp.notation_profile, int(ex.provenance["offset"]))


def _concert(ex: GeneratedExercise) -> list[Any]:
    return list(events_from(ex.provenance["concert_events"]))


def _nearest(target: int, pcs: set[int], lo: int, hi: int, *, avoid: int | None = None) -> int | None:
    cands = [m for m in range(lo, hi + 1) if m % 12 in pcs and m != avoid]
    return min(cands, key=lambda m: (abs(m - target), m)) if cands else None


# ------------------------------------------------------------------------------------------------------------------ ops
class Refused(ValueError):
    """The change cannot be made to this line; the exercise is left as it was."""


def op_sixteenths(ex: GeneratedExercise) -> tuple[list[Any], str, dict[str, Any]]:
    key, (lo, hi) = _key(ex), _bounds(ex)
    events = _concert(ex)
    eligible = [i for i, e in enumerate(events) if not _is_rest(e) and e.duration == "eighth" and _strong(e)
                and i + 1 < len(events) and not _is_rest(events[i + 1])]
    chosen = set(eligible[::2]) if len(eligible) > 1 else set(eligible)
    if not chosen:
        raise Refused("there are no on-beat eighth notes followed by another note to split into sixteenths")
    out: list[Any] = []
    added = 0
    for i, e in enumerate(events):
        if i not in chosen:
            out.append(e)
            continue
        a, b = _midi(e), _midi(events[i + 1])
        if abs(b - a) >= 3:
            between = {m for m in range(min(a, b) + 1, max(a, b)) if m % 12 in _allowed(e, key, strong=False)}
            mid = (a + b) / 2
            pick = min(between, key=lambda m: (abs(m - mid), m)) if between else b - (1 if b > a else -1)
            role = "passing" if between else "approach"
        elif b != a:
            pick, role = (b - 1 if b > a else b + 1), "approach"
            if pick == a:
                below = [m for m in range(a - 4, a) if m % 12 in _allowed(e, key, strong=False)]
                pick, role = (max(below) if below else a - 1), "neighbor"
        else:
            above = [m for m in range(a + 1, a + 4) if m % 12 in _allowed(e, key, strong=False)]
            pick, role = (min(above) if above else a + 1), "neighbor"
        if not lo <= pick <= hi:
            out.append(e)
            continue
        first = replace(e, duration="sixteenth")
        second = _place(replace(e, duration="sixteenth", beat=float(_onset_frac(e) + Fraction(1, 4)), articulation=""), pick, e.chord, key, role=role)
        out.extend([first, second])
        added += 1
    if not added:
        raise Refused("no sixteenth-note passing tone fits the instrument's range here")
    return out, f"{added} on-beat eighth note{'s' if added != 1 else ''} became two sixteenths (a passing or approach tone into the next note)", {"split": added}


def _phrase_starts(events: list[Any]) -> list[int]:
    starts, prev_rest = [], True
    for i, e in enumerate(events):
        if _is_rest(e):
            prev_rest = True
            continue
        if prev_rest:
            starts.append(i)
        prev_rest = False
    return starts


def op_start_third(ex: GeneratedExercise) -> tuple[list[Any], str, dict[str, Any]]:
    key, (lo, hi) = _key(ex), _bounds(ex)
    events = _concert(ex)
    changed = 0
    starts = _phrase_starts(events)
    for i in starts:
        e = events[i]
        third = [pc for pc, role in _chord_roles(e.chord).items() if role == "3"]
        if not third or sph.pc_of(e.spelled) == third[0]:
            continue
        m = _nearest(_midi(e), {third[0]}, lo, hi)
        if m is None:
            continue
        events[i] = _place(e, m, e.chord, key, role="chord_tone")
        changed += 1
    if not starts:
        raise Refused("this line has no phrase starts")
    if not changed:
        raise Refused("every phrase already starts on the 3rd of its chord")
    return events, f"{changed} of {len(starts)} phrase{'s' if len(starts) != 1 else ''} now start{'s' if changed == 1 else ''} on the 3rd of its chord", {"changed": changed}


def op_new_notes(ex: GeneratedExercise) -> tuple[list[Any], str, dict[str, Any]]:
    key, (lo, hi) = _key(ex), _bounds(ex)
    events = _concert(ex)
    orig = [(_midi(e) if not _is_rest(e) else None) for e in events]
    out: list[Any] = []
    prev_new = prev_orig = None
    changed = total = 0
    for e, om in zip(events, orig):
        if om is None:
            out.append(e)
            continue
        total += 1
        pcs = _allowed(e, key, strong=_strong(e))
        if prev_new is None:
            m = _nearest(om, pcs, lo, hi, avoid=om) or om
        else:
            direction = (om > prev_orig) - (om < prev_orig)
            cands = [x for x in range(lo, hi + 1) if x % 12 in pcs and ((x > prev_new) - (x < prev_new)) == direction]
            if direction == 0:
                cands = [prev_new] if prev_new % 12 in pcs else cands
            different = [x for x in cands if x != om]
            pool = different or cands
            m = min(pool, key=lambda x: (abs(x - prev_new) if direction else 0, abs(x - om), x)) if pool else (_nearest(om, pcs, lo, hi) or om)
        if m != om:
            changed += 1
        out.append(_place(e, m, e.chord, key) if m % 12 != om % 12 or m != om else e)
        prev_new, prev_orig = m, om
    if changed * 2 < total:
        raise Refused("the harmony leaves too few other notes to make a genuinely different line with this rhythm")
    return out, f"same rhythm and up/down shape; {changed} of {total} notes changed, strong beats on chord tones", {"changed": changed}


def op_descending(ex: GeneratedExercise) -> tuple[list[Any], str, dict[str, Any]]:
    key, (lo, hi) = _key(ex), _bounds(ex)
    events = _concert(ex)
    notes = [(_midi(e)) for e in events if not _is_rest(e)]
    if len(notes) < 2:
        raise Refused("the line is too short to change direction")
    if notes[-1] < notes[0]:
        raise Refused("the line already descends overall")
    top = max(notes)
    first = notes[0]
    out, prev = [], None
    for e in events:
        if _is_rest(e):
            out.append(e)
            continue
        target = (top + (top - first)) - _midi(e) if prev is None else None
        mirrored = 2 * first - _midi(e) + (top - first)     # inversion around the line's first note, started from its highest note
        pcs = _allowed(e, key, strong=_strong(e))
        m = _nearest(mirrored if target is None else top, pcs, lo, hi)
        if m is None:
            raise Refused("the inverted line does not fit the instrument's range")
        out.append(_place(e, m, e.chord, key))
        prev = m
    new = [_midi(e) for e in out if not _is_rest(e)]
    if not new[-1] < new[0]:
        raise Refused("inverting this line does not make it descend within the instrument's range")
    return out, f"the line now falls from {out[0].spelled}{out[0].octave} to {[e for e in out if not _is_rest(e)][-1].spelled}" \
                f"{[e for e in out if not _is_rest(e)][-1].octave} (contour inverted, re-fitted to the same chords)", {}


def op_easier(ex: GeneratedExercise) -> tuple[list[Any], str, dict[str, Any]]:
    """M2 (owner 2026-12-05) "make it easier": fewer, longer notes - two eighths that fill a beat become one quarter, two sixteenths
    that fill half a beat become one eighth - keeping the note that falls ON the beat (a chord tone) and every bar line."""
    events = _concert(ex)
    out: list[Any] = []
    merged = i = 0
    while i < len(events):
        e = events[i]
        nxt = events[i + 1] if i + 1 < len(events) else None
        if nxt is not None and not _is_rest(e) and not _is_rest(nxt):
            on, on2 = _onset_frac(e), _onset_frac(nxt)
            if e.duration == "eighth" and nxt.duration == "eighth" and on.denominator == 1 and on2 == on + Fraction(1, 2):
                out.append(replace(e, duration="quarter"))
                merged += 1
                i += 2
                continue
            if e.duration == "sixteenth" and nxt.duration == "sixteenth" and (on * 2).denominator == 1 and on2 == on + Fraction(1, 4):
                out.append(replace(e, duration="eighth"))
                merged += 1
                i += 2
                continue
        out.append(e)
        i += 1
    if not merged:
        raise Refused("it is already in long notes - there are no pairs of short notes inside a beat to join")
    return out, (f"{merged} pair{'s' if merged != 1 else ''} of short notes became one longer note each (the note on the beat kept), "
                 "so there is less to play"), {"merged": merged}


def op_chromatic(ex: GeneratedExercise) -> tuple[list[Any], str, dict[str, Any]]:
    """M2 "add chromatic approach notes": the note just BEFORE each chord change (an off-beat note) becomes a half step below - or
    above, if below is already taken - the first note of the new chord, so the line leans into each change. Rhythm unchanged."""
    key, (lo, hi) = _key(ex), _bounds(ex)
    events = _concert(ex)
    idx = [i for i, e in enumerate(events) if not _is_rest(e)]
    added = 0
    first_of_chord = {i for k, i in enumerate(idx) if k == 0 or events[idx[k - 1]].chord != events[i].chord}
    for a, b in zip(idx, idx[1:]):
        before, target = events[a], events[b]
        if b != a + 1 or before.chord == target.chord or a in first_of_chord:
            continue
        t = _midi(target)
        for m in (t - 1, t + 1):
            if lo <= m <= hi and m != _midi(before) and m % 12 not in _chord_tones(target.chord) | {t % 12}:
                events[a] = _place(before, m, before.chord, key, role="approach")
                added += 1
                break
    if not added:
        raise Refused("every chord change is reached from that chord's own first note or a rest, so there is no note free to become a "
                      "chromatic approach without losing a chord's arrival")
    return events, (f"{added} chromatic approach note{'s' if added != 1 else ''}: the note before each chord change is now a half step "
                    "from the first note of the new chord"), {"approaches": added}


def _chord_at(token: str, beat: float, bpb: int) -> str:
    parts = [p for p in _clean(token).split("|") if p]
    return parts[min(len(parts) - 1, int(float(beat) * len(parts) / bpb))] if parts else ""


def op_extend(ex: GeneratedExercise, want: int | None, chart: dict[str, Any]) -> tuple[list[Any], str, dict[str, Any]]:
    """M2 (owner 2026-12-05): "extend this four-bar improvisation to eight bars", "turn this lick into a sixteen-bar solo".

    MORE BARS of the song's real chart - not slower notes and not a slower tempo. The line stays inside its section (Backing loops one
    section, or one exact passage). New bars reuse the line's own bars in turn, each moved so it sits on its new chord the way it sat on
    its old one (a harmonic sequence), every note then fitted to the chord at its beat, each new bar voice-led from the last note
    before it. A passage lick grows BACKWARDS so its own resolution stays last; a section line grows forwards and ends on a chord
    tone of its last chord."""
    from music_coach_ami.musical_idea_engine import _beats_per_bar

    key, (lo, hi) = _key(ex), _bounds(ex)
    meter = ex.meter or "4/4"
    bpb = int(round(float(_beats_per_bar(meter))))
    section = _clean(ex.provenance.get("section"))
    tokens = list((chart.get("sections") or {}).get(section) or [])
    if not tokens:
        raise Refused(f"I need the song's verified chart for the {section or 'section'} to add bars over its chords, and it isn't loaded")
    k = int(ex.bars)
    passage = ex.provenance.get("passage") or None
    first = int(passage["first_bar"]) if isinstance(passage, dict) and passage.get("first_bar") else 1
    last = first + k - 1
    want = int(want or min(len(tokens), max(2 * k, k + 2)))
    if want <= k:
        raise Refused(f"it already has {k} bar{'s' if k != 1 else ''}; ask for more than that (for example “extend it to {min(len(tokens), 2 * k)} bars”)")
    note = ""
    if passage:
        start, end = max(1, last - want + 1), last
        if last - want + 1 < 1:
            note = f" (the {section} has only {last} bars up to the resolution, so it is {last} bars)"
    else:
        start, end = first, min(len(tokens), first + want - 1)
        if first + want - 1 > len(tokens):
            note = f" (the {section} has {len(tokens)} bars, so it stops there - a line stays inside one section so Backing loops it exactly)"
    if end - start + 1 <= k:
        raise Refused(f"the {section} has no more bars around this line to grow into")
    events = _concert(ex)
    by_bar: dict[int, list[Any]] = {}
    for e in events:
        by_bar.setdefault(int(e.bar_index), []).append(e)
    out: list[Any] = []
    prev_last = None
    new_bars = [b for b in range(start, end + 1) if not first <= b <= last]

    def build(bar: int, src_bar: int) -> list[Any]:
        nonlocal prev_last
        src = by_bar.get(src_bar - first, [])
        token = tokens[bar - 1]
        notes_in = [e for e in src if not _is_rest(e)]
        if not notes_in:
            return [replace(e, bar_index=bar - start, chord=_chord_at(token, e.beat, bpb)) for e in src]
        src_chord = notes_in[0].chord
        new_chord = _chord_at(token, notes_in[0].beat, bpb)
        shift = (sph.pc_of(new_chord[:2] if new_chord[1:2] in ("#", "b") else new_chord[:1])
                 - sph.pc_of(src_chord[:2] if src_chord[1:2] in ("#", "b") else src_chord[:1])) % 12
        shift = shift - 12 if shift > 6 else shift
        first_m = _midi(notes_in[0]) + shift
        octave = 0
        if prev_last is not None:
            octave = min((-12, 0, 12), key=lambda o: abs(first_m + o - prev_last))
        res, p = [], prev_last
        for e in src:
            chord = _chord_at(token, e.beat, bpb)
            if _is_rest(e):
                res.append(replace(e, bar_index=bar - start, chord=chord))
                continue
            m0 = _midi(e) + shift + octave
            pcs = _allowed(replace(e, chord=chord), key, strong=_strong(e))
            m = m0 if m0 % 12 in pcs and lo <= m0 <= hi else (_nearest(m0, pcs, lo, hi) or m0)
            if not lo <= m <= hi:
                m = _nearest(m0 - 12 if m0 > hi else m0 + 12, pcs, lo, hi) or max(lo, min(hi, m))
            res.append(_place(replace(e, bar_index=bar - start, chord=chord), m, chord, key, role=_clean(e.tone_role)))
            p = m
        prev_last = p
        return res

    cycle = list(range(first, last + 1))
    for i, bar in enumerate(range(start, end + 1)):
        if first <= bar <= last:
            for e in by_bar.get(bar - first, []):
                out.append(replace(e, bar_index=bar - start))
            ns = [e for e in by_bar.get(bar - first, []) if not _is_rest(e)]
            prev_last = _midi(ns[-1]) if ns else prev_last
        else:
            if passage and bar < first:     # before the original: voice-lead INTO it - reuse its bars from the end backwards
                src_bar = cycle[(len(cycle) - 1 - (first - 1 - bar)) % len(cycle)]
            else:
                src_bar = cycle[(bar - start - (0 if bar < first else first - start)) % len(cycle)]
            out.extend(build(bar, src_bar))
    if not passage:                         # forward growth: the last note settles on its chord's root or 3rd
        idx = [i for i, e in enumerate(out) if not _is_rest(e)]
        if idx:
            e = out[idx[-1]]
            roles = _chord_roles(e.chord)
            targets = {pc for pc, r in roles.items() if r in ("1", "3")} or set(roles)
            m = _nearest(_midi(e), targets, lo, hi)
            if m is not None:
                out[idx[-1]] = _place(e, m, e.chord, key, role="chord_tone")
    n = end - start + 1
    cmap = dict(ex.provenance.get("chord_map") or {})
    for e in out:                           # chords the line never had before: the player's written name, spelled fresh
        if _clean(e.chord) and e.chord not in cmap:
            cmap[e.chord] = _written_chord(e.chord, int(ex.provenance["offset"]))
    upd: dict[str, Any] = {"chord_map": cmap, "timeline_concert": [_chord_at(tokens[b - 1], 0, bpb) for b in range(start, end + 1)],
                           "title": re.sub(r"^\s*\d+-Bar\b", f"{n}-Bar", _clean(ex.provenance.get("title")))}
    if passage:
        upd["passage"] = {**dict(passage), "first_bar": start, "last_bar": end, "tokens": tokens[start - 1:end],
                          "label": f"{section} bars {start}–{end}"}
    what = (f"{k} bars became {n} over {section}, bars {start}–{end} ({' | '.join(tokens[start - 1:end])}): the line's own bars, each moved "
            f"onto its new chord and fitted beat by beat" + (", ending on the original resolution" if passage else
                                                            ", ending on a chord tone") + note)
    return out, what, {"bars_from": k, "bars_to": n, "_bars": n, "_prov": upd}


_LETTERS = "CDEFGAB"


def _written_chord(concert_chord: str, offset: int) -> str:
    """The chord as the player reads it, spelled fresh from concert pitch (a major sixth up for alto: concert Em7 -> C#m7)."""
    from ami_backing_exercise import transpose_chord

    semis = offset % 12
    return transpose_chord(concert_chord, round(semis * 7 / 12) % 7, semis) if _clean(concert_chord) else concert_chord


def op_transpose(ex: GeneratedExercise, op: dict[str, Any]) -> tuple[list[Any], str, dict[str, Any]]:
    """M2 "transpose this exercise to E flat": the line AND its chords move together - the song played in another key. Spelled for
    the new key, kept in the instrument's range (whole octaves only), written part derived from the new concert line."""
    from ami_backing_exercise import _shift_note, transpose_chord
    from music_coach_ami import imported_transform as tx

    key, (lo, hi) = _key(ex), _bounds(ex)
    src = key.tonic
    src_pc = sph.pc_of(src)
    minor = "minor" in key.tonality
    if op["kind"] == "key":
        target = tx.parse_tonic(op["tonic"])
        semis = (sph.pc_of(target) - src_pc) % 12
        semis = semis - 12 if semis > 6 else semis
    else:
        semis = int(op["semis"])
    if semis % 12 == 0 and op["kind"] == "key":
        raise Refused(f"it already sounds in {src} {'minor' if minor else 'major'} (concert)")   # never a bare "C" for C minor
    mode_note = ""
    if op["kind"] == "key" and op.get("mode") and (op["mode"] == "minor") != minor:
        mode_note = (f" (this line is in a {'minor' if minor else 'major'} key, so it went to {tx.parse_tonic(op['tonic'])} "
                     f"{'minor' if minor else 'major'} - changing major to minor is not a transposition)")
    new_tonic = tx.readable_tonic((src_pc + semis) % 12, "minor" if minor else "major")
    letters = (_LETTERS.index(new_tonic[0]) - _LETTERS.index(src[0])) % 7
    new_key = sph.KeyScale(tonic=new_tonic, tonality=key.tonality, source=key.source)

    def mv_chord(c: str) -> str:
        return transpose_chord(c, letters, semis) if _clean(c) else c

    events = _concert(ex)
    ms = [_midi(e) + semis for e in events if not _is_rest(e)]
    other = -12 if semis > 0 else 12              # the same key the other way round (down a fourth -> up a fifth) before octaves
    playable = sph.playable_written_range(ex.context.notation_instrument or ex.context.instrument)
    off = int(ex.provenance["offset"])
    windows = [((lo, hi), "")] + ([((playable[0] - off, playable[1] - off), "full")] if playable else [])
    octave, wide = None, ""
    for (wl, wh), label in windows:
        fits = [o for o in (0, other, -other, -24, 24) if ms and wl <= min(ms) + o and max(ms) + o <= wh]
        if fits:
            octave, wide = fits[0], label
            break
    if octave is None:
        raise Refused(f"in {new_tonic} this line no longer fits the instrument's written range, moved up or down")
    out = []
    for e in events:
        nc = mv_chord(e.chord)
        if _is_rest(e):
            out.append(replace(e, chord=nc))
            continue
        out.append(_place(replace(e, chord=nc), _midi(e) + semis + octave, nc, new_key, role=_clean(getattr(e, "tone_role", ""))))
    prov = ex.provenance
    shift = lambda n: _shift_note(n, letters, semis) if _clean(n) else n   # noqa: E731
    token = new_tonic + ("m" if minor else "")
    upd = {"key": {"tonic": new_tonic, "tonality": key.tonality, "source": key.source}, "practice_concert_key": token,
           "chord_map": {mv_chord(c): _written_chord(mv_chord(c), int(prov["offset"])) for c in dict(prov.get("chord_map") or {})},
           "title": re.sub(r"Written in [A-G][#b]?", "Written in " + shift(_clean(prov.get("written_tonic"))), _clean(prov.get("title")))
           if _clean(prov.get("written_tonic")) else _clean(prov.get("title")),
           "timeline_concert": [mv_chord(c) for c in prov.get("timeline_concert") or []],
           "written_tonic": shift(_clean(prov.get("written_tonic"))),
           "written_reference_key": (shift(_clean(prov.get("written_reference_key"))[:2].rstrip("m"))
                                     + ("m" if _clean(prov.get("written_reference_key")).endswith("m") else ""))
           if _clean(prov.get("written_reference_key")) else "",
           "written_scale_spelling": [shift(n) for n in prov.get("written_scale_spelling") or []]}
    wk = _clean(getattr(ex.context, "written_key", "") or "")
    new_wk = (shift(wk.rstrip("m")) + ("m" if wk.endswith("m") else "")) if wk else ""
    ctx = replace(ex.context, concert_key=token, written_key=new_wk or getattr(ex.context, "written_key", ""))
    what = (f"the line and its chords moved together to {new_tonic} {'minor' if minor else 'major'} (concert)"
            + f", {'up' if semis + octave > 0 else 'down'} {abs(semis + octave)} semitone{'' if abs(semis + octave) == 1 else 's'}" 
            + (" - it now uses the instrument's full range, beyond the comfortable register it was written in" if wide else "")
            + mode_note)
    return out, what, {"semitones": semis, "_prov": upd, "_context": ctx, "_written_key": new_wk or None}


OPS = {"sixteenths": op_sixteenths, "start_third": op_start_third, "new_notes": op_new_notes, "descending": op_descending,
       "easier": op_easier, "chromatic": op_chromatic}


def explain(ex: GeneratedExercise) -> list[str]:
    """Read-only: every note against the chord it sounds over."""
    key = _key(ex)
    lines, strong_total, strong_ct = [], 0, 0
    by_bar: dict[int, list[str]] = {}
    chords_in_bar: dict[int, list[str]] = {}
    for e in _concert(ex):
        if _is_rest(e):
            continue
        roles = _chord_roles(e.chord)
        pc = sph.pc_of(e.spelled)
        role = roles.get(pc, "")
        if role in _CORE:
            what = {"R": "root", "3": "3rd", "5": "5th", "7": "7th", "6": "6th"}[role]
        elif role:
            what = f"{role}th (tension)" if role != "9" else "9th (tension)"
        elif pc in {sph.pc_of(n) for n in _scale_names(e.chord, key)}:
            what = "scale tone (passing)"
        else:
            what = "chromatic " + (e.tone_role if e.tone_role in ("approach", "neighbor") else "passing tone")
        if _strong(e):
            strong_total += 1
            strong_ct += role in _CORE
        by_bar.setdefault(int(e.bar_index), []).append(f"{e.spelled} = {what}")
        if e.chord and e.chord not in chords_in_bar.setdefault(int(e.bar_index), []):
            chords_in_bar[int(e.bar_index)].append(e.chord)
    for bar in sorted(by_bar):
        lines.append(f"**Bar {bar + 1} ({' / '.join(chords_in_bar.get(bar) or ['—'])}, concert):** " + ", ".join(by_bar[bar]))
    lines.insert(0, f"{strong_ct} of {strong_total} notes on the beat are chord tones (root, 3rd, 5th, 7th or 6th); the others connect them.")
    return lines


def prose(ex: GeneratedExercise) -> dict[str, Any]:
    """Short text for a restored (undo / redo) version: what the line is and which changes it carries."""
    prov = ex.provenance
    names = {"harder": "harder (busier rhythm)", "sixteenths": "more sixteenth notes", "start_third": "phrases start on the 3rd",
             "new_notes": "same rhythm, new notes", "descending": "descending"}
    ops = [names.get(o, o) for o in prov.get("ops") or []]
    steps = [f"Over {prov.get('section') or 'the section'}: " + " – ".join(ex.chords[:12]) + " (concert).",
             "Changes in this version: " + (", ".join(ops) if ops else "none — the original line") + "."]
    return {"direct_answer": f"**{prov.get('title') or 'Song improvisation'}**", "practice_steps": steps,
            "what_to_listen_for": ["Chord tones land on the beat", "Even sixteenths where the rhythm gets busier"]}


# ----------------------------------------------------------------------------------------------------------------- parsing
_GENERATE = re.compile(r"\b(?:give|write|show|generate|create|build|make)\s+(?:me\s+)?(?:a|an|another|some|new)\b", re.I)
_ASK_OP = [
    ("explain", re.compile(r"^\s*(?:explain|why|what|how)\b.*\b(?:notes?|fit|chords?|harmony|work|this|it|line|improvisation)\b", re.I)),
    ("new_notes", re.compile(r"\bkeep\s+(?:the\s+)?rhythm\b|\bsame\s+rhythm\b.*\b(?:different|new|other)\s+notes\b|\b(?:change|new|different)\s+notes\b.*\bsame\s+rhythm\b", re.I)),
    ("start_third", re.compile(r"\b(?:start|begin)\w*\b.*\b(?:phrases?|each|every)\b.*\bthird\b|\bthird\b.*\bstart\w*\b.*\bphrases?\b", re.I)),
    ("sixteenths", re.compile(r"\b(?:more|use|add|with)\b.*\bsixteenths?(?:\s+notes?)?\b|\bsixteenth[- ]notes?\b", re.I)),
    ("harder", re.compile(r"\b(?:harder|more\s+(?:difficult|challenging|advanced)|make\s+(?:it|this)\s+(?:more\s+)?(?:difficult|advanced|challenging))\b", re.I)),
    ("descending", re.compile(r"\bdescend(?:ing)?\b|\bgo(?:es)?\s+down\b|\bdownward\b", re.I)),
    ("easier", re.compile(r"\b(?:easier|simpler|less\s+(?:difficult|busy)|simplify)\b", re.I)),
    ("chromatic", re.compile(r"\bchromatic\s+approach\w*\b|\b(?:add|use|with)\s+(?:some\s+)?chromatic(?:ism|\s+notes?)?\b", re.I)),
    ("new_notes", re.compile(r"\b(?:another|a\s+new|a\s+different|one\s+more)\s+variation\b|\bvary\s+(?:it|this)\b", re.I)),
]
_UNSUPPORTED = [
    ("swap in a different motif", re.compile(r"\b(?:different|another|new)\s+motif\b", re.I)),
    ("carry it into the next section", re.compile(r"\bnext\s+section\b|\bthrough\s+the\s+next\b", re.I)),
    ("use triplets", re.compile(r"\btriplets?\b", re.I)),
    ("add enclosures", re.compile(r"\benclosures?\b", re.I)),
    ("change its rhythm that way", re.compile(r"\bdifferent\s+rhythm\b|\bchange\s+the\s+rhythm\b|\bsyncopat\w*\b", re.I)),
    ("move it to another register", re.compile(r"\bhigher\b|\blower\b|\boctave\b", re.I)),
    ("make this line longer", re.compile(r"\b(?:extend|lengthen|stretch)\b|\blonger\b|\b(?:to|into)\s+(?:an?\s+)?(?:\d{1,2}|two|three|four|"
                                         r"five|six|seven|eight|nine|ten|twelve|sixteen)[\s-]*bars?\b", re.I)),
]
SUPPORTED_TEXT = ("make it smoother (better voice leading), start every chord on its third / fifth / seventh / root, use thirds and "
                  "sevenths (or only chord tones), make it more scalar or ascend / descend through the chords, add some outside tension, "
                  "make it harder (busier rhythm) or easier (fewer, longer, simpler notes), use more sixteenth notes, add chromatic approach notes, "
                  "start each phrase on the third, keep the rhythm and change the notes (another variation), make it descending, "
                  "transpose it to another key (the chords move with it), extend it into more bars of its section, explain why the notes "
                  "fit, undo, redo")


def parse(question: str) -> tuple[str, str]:
    """(op, unsupported_what). op '' and what '' when the sentence is not about the line (a fresh request, undo/redo, tempo ...)."""
    q = _clean(question)
    if not q or re.match(r"^\s*(?:undo|redo)\b", q, re.I):
        return "", ""
    for what, rx in _UNSUPPORTED[:1]:
        if rx.search(q):
            return "", what
    if re.search(r"\b(?:another|a\s+new|a\s+different|one\s+more)\s+variation\b|\bvary\s+(?:it|this)\b", q, re.I):
        return "new_notes", ""
    if _GENERATE.search(q) and not re.search(r"\bmake\s+(?:it|this)\b", q, re.I):
        return "", ""
    if re.search(r"\b(?:slower|faster|tempo|bpm)\b", q, re.I):
        return "", ""
    from music_coach_ami import musical_revisions as _mr

    if _mr.parse(q) is not None and not re.search(r"\bphrases?\b", q, re.I):
        return "m3", ""
    for op, rx in _ASK_OP:
        if rx.search(q):
            return op, ""
    for what, rx in _UNSUPPORTED[1:]:
        if rx.search(q):
            return "", what
    return "", ""


# ---------------------------------------------------------------------------------------------------------------- handling
def _parse_move(question: str) -> dict[str, Any] | None:
    """A transposition of the working improvisation ("transpose this exercise to E-flat major", "move it up a whole step"), or None."""
    q = _clean(question)
    if not re.search(r"\b(?:transpose|move|shift|put|take)\b|\bin(?:to)?\s+the\s+key\s+of\b", q, re.I):
        return None
    from music_coach_ami import imported_ops as ops

    try:
        op = ops.parse(re.sub(r"\b([A-Ga-g])[\s-]flat\b", r"\1b", re.sub(r"\b([A-Ga-g])[\s-]sharp\b", r"\1#", q)))
    except Exception:
        return None
    return op if op and op.get("kind") in ("key", "interval", "key_set") else None


_FOR_INSTRUMENT = re.compile(r"\bfor\s+(?:the\s+|my\s+|an?\s+)?(piano|keys|guitar|bass|flute|trumpet|clarinet|violin|"
                             r"(?:alto|tenor|soprano|bari(?:tone)?)\s*sax(?:ophone)?)\b", re.I)


def _live_instrument(question: str, session_ref: Any, ami_ctx: Any) -> tuple[str, str]:
    """(instrument, notation instrument) the player has now: named in the request ("for piano"), else the selected one."""
    from music_coach_ami.coach_instrument import resolve_coach_instrument
    from music_coach_ami.instrument_realization import notation_instrument_name

    # The app's session is Streamlit's SessionStateProxy (a Mapping, not a dict); reading it as {} picked the default saxophone (alto) for
    # a tenor exercise - browser run 2026-12-07 "pitch relationship for Alto Saxophone can't be verified".
    s = session_ref if isinstance(session_ref, Mapping) else {}
    m = _FOR_INSTRUMENT.search(_clean(question))
    ctx_inst = _clean((ami_ctx or {}).get("instrument")) if isinstance(ami_ctx, Mapping) else ""
    inst = _clean(resolve_coach_instrument(s, question_entity=m.group(1) if m else "", ctx_instrument=ctx_inst))
    if not inst:
        return "", ""
    notation = _clean(notation_instrument_name(inst, session_state=s))
    return (inst.title() if inst.islower() else inst), (notation.title() if notation.islower() else notation)


def _reinstrument(ex: GeneratedExercise, question: str, session_ref: Any, ami_ctx: Any) -> tuple[GeneratedExercise, str]:
    """The same sounding line notated for the player's CURRENT instrument (owner 2026-12-07: tenor -> piano, then "B-flat minor for
    piano" is a piano version; the tenor version stays in the history). Returns (exercise, note); the exercise unchanged and '' when
    the instrument is the same."""
    inst, notation = _live_instrument(question, session_ref, ami_ctx)
    old = _clean(ex.context.notation_instrument or ex.context.instrument)
    if not notation or notation.lower() == old.lower():
        return ex, ""
    from music_coach_ami import key_request_frame as krf
    from music_coach_ami.exercise_followup import _rebound_context
    from music_coach_ami.exercise_scale_pattern import projection_offset

    prov = copy.deepcopy(ex.provenance)
    concert_key = _clean(prov.get("practice_concert_key")) or _clean(ex.context.concert_key)
    ctx = _rebound_context(ex.context, {"session_ref": session_ref, "instrument": inst, "notation_inst": notation}, concert_key=concert_key)
    offset = projection_offset(notation, ctx)
    key = _key(ex)
    minor = "minor" in key.tonality
    w_tonic = krf.readable(sph.pc_of(key.tonic) + offset, "minor" if minor else "major")
    title = re.sub(r"\s+—\s+(?:Written in .*|for .*)$", "", _clean(prov.get("title")))
    title += (f" — Written in {w_tonic}{' minor' if minor else ''} for {notation}" if offset % 12 else f" — for {notation}")
    prov.update({"offset": offset, "chord_map": {c: _written_chord(c, offset) for c in dict(prov.get("chord_map") or {})},
                 "written_tonic": w_tonic, "written_reference_key": w_tonic + ("m" if minor else ""),
                 "written_scale_spelling": [], "clef": "", "register": "", "title": title,
                 "written_events": serialize(sph.exact_written_events(_concert(ex), offset, chord_fn=lambda c: _written_chord(c, offset)))})
    ctx = replace(ctx, written_key=(w_tonic + ("m" if minor else "")) if offset % 12 else "")
    moved = replace(ex, context=ctx, provenance=prov)
    moved.written = {**dict(ex.written), "semitones": offset, "key": ctx.written_key or concert_key}
    return moved, f"Notated for {notation} now (it was {old}); the {old} version stays in the history"


def _framed_move(move: dict[str, Any], question: str, session_ref: Any, ex: GeneratedExercise) -> tuple[dict[str, Any], str]:
    """A key request read in the player's frame (owner 2026-12-07): with tenor Written Key Charts on, "C minor" is C minor WRITTEN, so
    the line moves to B-flat minor concert. Returns the move in concert terms and the confirmation naming both keys ('' for an
    interval move, which needs no frame)."""
    if move.get("kind") != "key":
        return move, ""
    from music_coach_ami import key_request_frame as krf

    frame = krf.frame_for(question, session_ref if isinstance(session_ref, Mapping) else {})
    mode = "minor" if "minor" in _key(ex).tonality else "major"
    concert = krf.concert_tonic(frame, move["tonic"], mode)
    record = {**frame.to_dict(), "asked": move["tonic"], "asked_mode": move.get("mode") or mode, "concert_tonic": concert, "mode": mode}
    note = krf.confirmation(frame, concert, mode, notation_instrument=_clean(ex.context.notation_instrument or ex.context.instrument))
    return {**move, "tonic": concert, "frame": record}, note


def applicable_ops(ex: GeneratedExercise) -> list[str]:
    """Ops that would actually change THIS line (used to offer only executable suggestions)."""
    out = []
    for name, fn in OPS.items():
        try:
            fn(ex)
            out.append(name)
        except Exception:
            continue
    return out


def handle(question: str, session_ref: Any, ami_ctx: Any = None) -> Any:
    """A revision / explanation of the working song improvisation, or None (not one / the working exercise is something else)."""
    from music_coach_ami import conversation_state as cs
    from music_coach_ami.exercise_revision import _response

    op, unsupported = parse(question)
    if (op or unsupported) and isinstance(session_ref, Mapping):
        try:   # asked on Backing: "this exercise" is the one shown there (AMI M3, owner 2026-12-13)
            from ami_backing_exercise import align_revision_target

            align_revision_target(session_ref)
        except Exception:
            pass
    ver = cs.current_version(session_ref)
    if ver is None or not is_song_improv(ver.get("exercise")):
        return None
    move = grow = None
    key_note = ""
    if unsupported == "make this line longer" or not op and not unsupported:
        from music_coach_ami import imported_ops as _ops

        grow = _ops.parse_develop(_clean(question).lower())
        if grow is not None and grow.get("kind") == "develop":
            op, unsupported = "extend", ""
    if not op and not unsupported:
        move = _parse_move(question)
        if move is None:
            return None
        op = "transpose"
    parent = GeneratedExercise.from_dict(copy.deepcopy(ver["exercise"]))
    tempo = int(ver.get("tempo_bpm") or parent.tempo_bpm or 96)
    base = {"exercise_revision_kind": "song_improvisation", "utterance": question, "song_improv_op": op}
    section = _clean(parent.provenance.get("section")) or "the section"
    if unsupported:
        longer = unsupported == "make this line longer"
        how = ([f"For a longer line, ask for a new one over more bars - for example “Create a sixteen-bar improvisation over the {section}”.",
                "Your own imported lick CAN be developed into more bars over the song's chords (“extend it to sixteen bars”)."]
               if longer else [])
        return _response(f"I can't {unsupported} on this improvisation yet, so it is unchanged.",
                         how + [f"What I can change on it now: {SUPPORTED_TEXT}."], next_action="Try one of those, or ask for a new improvisation.",
                         diag={**base, "exercise_revision_failed": True, "exercise_revision_failure_reason": f"unsupported:{unsupported}"})
    if op == "explain":
        return _response(f"**Why these notes fit — {parent.provenance.get('title') or 'your improvisation'}** (over {section}, concert pitch)",
                         explain(parent), next_action="Ask for a change, or undo / redo.",
                         diag={**base, "exercise_explanation": True, "generated_exercise_id": parent.id})
    try:
        if op == "extend":
            from music_coach_ami import imported_ops as _ops

            concert, summary, extra = op_extend(parent, grow.get("bars"), _ops.song_chart(session_ref, ami_ctx))
        elif op == "transpose":
            if move.get("kind") == "key_set":
                raise Refused("twelve keys at once is Key Cycling's job on Backing - open this exercise there with Practice with Backing "
                              "and turn Key Cycling on (the line and the chords move together, key by key)")
            parent, inst_note = _reinstrument(parent, question, session_ref, ami_ctx)
            move, key_note = _framed_move(move, question, session_ref, parent)
            try:
                concert, summary, extra = op_transpose(parent, move)
            except Refused as exc:
                if not inst_note or not str(exc).startswith("it already sounds in"):
                    raise
                concert, summary, extra = _concert(parent), f"the key stays {_key(parent).tonic} {_key(parent).tonality}", {
                    "semitones": 0, "_context": parent.context}
            if inst_note:
                summary = summary + "; " + inst_note[0].lower() + inst_note[1:]
            if key_note:
                extra = {**extra, "_prov": {**dict(extra.get("_prov") or {}), "key_request": move.get("frame")}}
        elif op == "m3":
            from music_coach_ami import musical_revisions as _mr

            want = _mr.parse(question) or {}
            op = "m3_" + str(want.get("op"))
            # A chord-tone EXERCISE (guide tones, roots and fifths, arpeggios) is systematic: "smoother" keeps its pattern's degrees on
            # every note, and "use roots and fifths instead" re-patterns every note - neither turns it into a free line.
            cte_pattern = _mr.exercise_pattern(parent)
            if want.get("op") == "smoother" and cte_pattern:
                from music_coach_ami.chord_tone_exercise import PATTERNS as _CTE_PATTERNS

                degs = tuple(parent.provenance.get("exercise_degrees") or _CTE_PATTERNS.get(cte_pattern, (("3", "7"),))[0])
                try:
                    concert, summary, extra = _mr.op_exercise_smoother(parent, degs)
                except Refused:
                    if tuple(sorted(degs)) != ("3", "7"):
                        raise
                    # already as smooth as two guide tones per chord allow: the classic one-guide-tone-per-chord line
                    concert, summary, extra = _mr.op_one_tone_per_chord(parent, degs)
            elif want.get("op") == "smoother":
                concert, summary, extra = _mr.op_smoother(parent)
            elif want.get("op") == "chord_start":
                concert, summary, extra = _mr.op_chord_start(parent, want["degree"])
            elif want.get("op") == "chord_tones":
                concert, summary, extra = _mr.op_chord_tones(parent, want.get("degrees"),
                                                             every_note=bool(want.get("every_note")) or bool(cte_pattern))
                if cte_pattern:   # the new version IS that exercise now, so a later "smoother" keeps ITS degrees
                    degs = tuple(want.get("degrees") or ("R", "3", "5", "7"))
                    new_pat = {("R", "5"): "root_fifth", ("5", "R"): "root_fifth", ("3", "7"): "guide_tones", ("7", "3"): "guide_tones",
                               ("R",): "roots", ("3",): "thirds", ("R", "3", "5", "7"): "arpeggio"}.get(degs, cte_pattern)
                    extra = {**extra, "_prov": {**dict(extra.get("_prov") or {}), "style": f"chord_tone_exercise:{new_pat}",
                                                "exercise_degrees": list(degs)}}
            elif want.get("op") == "scalar":
                concert, summary, extra = _mr.op_scalar(parent, want.get("direction") or "")
            elif want.get("op") == "outside":
                concert, summary, extra = _mr.op_outside(parent)
            else:
                raise Refused("I could not tell which change you meant")
        elif op == "easier":
            from music_coach_ami import musical_revisions as _mr

            concert, summary, extra = op_easier(parent)
            concert = _mr.op_simplify_pitches(parent, list(concert))
            summary += "; strong beats are on chord tones, chromatic notes are gone and the line was reconnected by step"
        else:
            concert, summary, extra = OPS["sixteenths" if op == "harder" else op](parent)
        child = _derive(parent, concert, op, summary, extra)
        abc = render(child, bpm=tempo)
    except Exception as exc:
        reason = str(exc) if isinstance(exc, Refused) else "the result could not be verified"
        more = ([f"For a longer line over more of the song, ask for a new one - for example “Create a sixteen-bar improvisation over the "
                 f"{section}”."] if op == "extend" else [])
        return _response(f"I can't make that change to this {_clean(parent.provenance.get('object_type')) or 'improvisation'}: {reason}. It is unchanged.",
                         more + [f"What I can change on it now: {SUPPORTED_TEXT}."], next_action="Try another change, or undo / redo.",
                         diag={**base, "exercise_revision_failed": True, "exercise_revision_failure_reason": f"{type(exc).__name__}: {exc}"})
    cs.push_version(session_ref, child.to_dict(), tempo_bpm=tempo, abc=abc, sections=[abc], label=question, action=None, context=ver.get("context"))
    h = cs.history(session_ref)
    lead = {"harder": "**A harder version** — busier rhythm", "sixteenths": "**More sixteenth notes**",
            "start_third": "**Each phrase now starts on the third**", "new_notes": "**Same rhythm, new notes**",
            "descending": "**Descending version**", "easier": "**An easier version** — fewer, longer notes",
            "chromatic": "**With chromatic approach notes**", "transpose": "**Transposed**", "extend": "**Longer phrase**",
            "m3_smoother": "**Smoother**", "m3_chord_start": "**Every chord starts on the note you asked for**",
            "m3_chord_tones": "**Chord-tone version**", "m3_scalar": "**Scalar version**",
            "m3_outside": "**With outside tension that resolves**"}[op]
    steps = [f"Changed: {summary}.", f"Kept: the section ({section}), " + ("the chord progression (moved with the line), " if op == "transpose"
                                                                          else "the chords, ") + "the bar lines" +
             ("" if op in ("sixteenths", "harder", "easier") else ", every note's rhythm") + "."
             if op != "extend" else "Kept: every original note and rhythm (spelling may be re-chosen for the key); the new bars use the line's own rhythms.",
             f"Version {h['cursor'] + 1} of {h['versions']} — say “undo” to go back exactly."]
    if key_note:
        steps.insert(1, key_note + ".")
    try:   # AMI M3: asked on Backing while the exercise is shown there - it updates in place
        from ami_backing_exercise import ACTIVE_KEY as _ACTIVE
        from music_coach_context import resolve_coach_source_page as _page

        if _page(session_ref) == "backing" and isinstance(session_ref.get(_ACTIVE), dict):
            steps.insert(1, "Backing shows this version now - same song, section, loop, key and tempo; the backing is not restarted.")
    except Exception:
        pass
    diag = {**base, "generated_exercise_id": child.id, "generated_exercise": child.to_dict(), "last_exercise_stored": True,
            "version_index": h["cursor"] + 1, "version_count": h["versions"], "can_undo": h["can_undo"], "can_redo": h["can_redo"]}
    return _response(f"{lead} — built from the {_clean(parent.provenance.get('object_type')) or 'improvisation'} over {section}.", steps, next_action="Undo, redo, or ask for another change.",
                     abc=abc, sections=[abc], diag=diag)
