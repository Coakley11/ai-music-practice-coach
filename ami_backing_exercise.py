"""AMI "Practice with Backing" (phase 2, Stage C): carry the EXACT stored AMI exercise to the Backing page.

Modelled on ``practice_melody_backing`` (pending hand-off bound to the song identity, consumed once on Backing, a stored base that
every key projection starts from) but rendered with AMI's own notation writer, because the Practice Melody writer rounds every
duration to eighths and would corrupt sixteenth-note lines.

First slice (deliberately narrow):
* only a stored song improvisation (``exercise_song_improv``) whose song IS the active song, over a verified chart section;
* Backing opens that section (existing ``begin_practice_loop_backing_handoff``, which never changes the song) and loops it;
* the exercise is shown with measure-level follow (``practice_melody_sync`` schema, Backing's own clock);
* Key Cycling / a changed Practice Key project the notes AND chord symbols from the stored concert base (no drift, no double
  transposition: written = projected concert + the instrument's verified offset, octave-corrected to the playable range).

Nothing here writes song, key, instrument, level or source state.
"""

from __future__ import annotations

import copy
from fractions import Fraction
from typing import Any, Mapping, MutableMapping

PENDING_KEY = "pending_backing_ami_exercise"
ACTIVE_KEY = "backing_ami_exercise"
_OWNED = (PENDING_KEY, ACTIVE_KEY)
_LETTERS = "CDEFGAB"


def _clean(v: object) -> str:
    return str(v or "").strip()


# ----------------------------------------------------------------------------------------------------------- eligibility
def is_adapted_import(exd: Any) -> bool:
    """An imported (MusicXML) melody adapted to the chords of a song section or passage (Stage E3) - the only imported versions
    that belong with a song's backing."""
    try:
        from music_coach_ami.exercise_imported import is_imported
    except ImportError:
        return False
    return is_imported(exd) and bool(((exd.get("provenance") or {}).get("state") or {}).get("adapt"))


def practice_target(exd: Any) -> bool:
    """Does the AMI card offer "Practice with Backing" for this exercise (re-checked against the active song on click)?"""
    from music_coach_ami.exercise_song_improv import is_song_improv

    return isinstance(exd, Mapping) and bool(exd.get("id")) and (is_song_improv(exd) or is_adapted_import(exd))


def eligibility(exd: Mapping[str, Any] | None, *, active_song_title: str) -> tuple[bool, str]:
    """(ok, reason). Only an exercise built for the ACTIVE song, over a verified section, of a supported type."""
    from music_coach_ami.exercise_song_improv import is_song_improv

    if not isinstance(exd, Mapping):
        return False, "There's no stored exercise to practice."
    if not (is_song_improv(exd) or is_adapted_import(exd)):
        return False, ("Practice with Backing supports song improvisation lines, and imported melodies once they are adapted to the "
                       "song (for example “adapt this lick to the ii–V–I in this song”).")
    built_for = _clean((exd.get("context") or {}).get("song_title"))
    section = _clean((exd.get("provenance") or {}).get("section"))
    if not built_for or not section:
        return False, "This exercise isn't tied to a section of a song."
    if built_for.lower() != _clean(active_song_title).lower():
        return False, (f"This exercise was built for **{built_for}**. Load {built_for} on Song Selection first — "
                       "Practice with Backing never changes your song.")
    return True, ""


# ----------------------------------------------------------------------------------------------------------- transposition
def _pc(name: str) -> int:
    from music_coach_ami.scale_pattern_harmony import pc_of

    return pc_of(name)


def _interval(from_tonic: str, to_tonic: str) -> tuple[int, int]:
    """(letter steps, semitones) from one key tonic to another, the nearer way (-6..+5 semitones), letter-consistent."""
    semis = (_pc(to_tonic) - _pc(from_tonic)) % 12
    if semis > 5:
        semis -= 12
    steps = (_LETTERS.index(to_tonic[0].upper()) - _LETTERS.index(from_tonic[0].upper())) % 7
    if semis < 0 and steps:
        steps -= 7
    return steps, semis


def _shift_note(name: str, steps: int, semis: int) -> str:
    from music_coach_ami.scale_pattern_harmony import _spell

    return _spell((_LETTERS.index(name[0].upper()) + steps) % 7, (_pc(name) + semis) % 12)


def transpose_chord(chord: str, steps: int, semis: int) -> str:
    import re

    m = re.match(r"^([A-G](?:#|b)?)(.*?)(?:/([A-G](?:#|b)?))?$", _clean(chord))
    if not m:
        return chord
    def one(name: str) -> str:
        for st in (steps, steps - 1, steps + 1):
            try:
                out = _shift_note(name, st, semis)
                if len(out) <= 2:
                    return out
            except ValueError:
                continue
        raise ValueError(f"chord root {name} cannot be spelled after moving {semis} semitones")

    root = one(m.group(1))
    bass = ("/" + one(m.group(3))) if m.group(3) else ""
    return root + m.group(2) + bass


def _tonic(key: str) -> str:
    k = _clean(key)
    return k[:-1] if k.endswith("m") and len(k) > 1 else k


def project(exd: Mapping[str, Any], concert_key: str) -> dict[str, Any]:
    """The stored exercise in ``concert_key`` (the Backing's current sounding key): written events, chords, ABC. Always from the
    stored concert base; the written part is base + the instrument's verified offset, octave-shifted as a whole to stay playable."""
    if is_adapted_import(exd):        # Stage E4: realized from the imported ORIGINAL, adapted in the song's key, then moved
        from music_coach_ami.exercise_imported import project_for_backing

        return project_for_backing(exd, concert_key)
    from dataclasses import replace

    from music_coach_ami import scale_pattern_harmony as sph
    from music_coach_ami.exercise_model import GeneratedExercise
    from music_coach_ami.exercise_song_improv import _is_rest, events_from, render, serialize

    ex = GeneratedExercise.from_dict(copy.deepcopy(dict(exd)))
    prov = ex.provenance
    base_key = _clean(prov.get("practice_concert_key")) or ex.context.concert_key
    target = _clean(concert_key) or base_key
    steps, semis = _interval(_tonic(base_key), _tonic(target))
    # Concert AND written lines move by the same interval (letter-correct), so written - concert stays the verified offset and the
    # engine's own written spellings are kept (projecting written as concert + offset respelled notes the player had already seen).
    def note_ok(name: str, st: int) -> bool:
        try:
            return len(_shift_note(name, st, semis)) <= 2
        except ValueError:
            return False

    _MAJORS = {"C", "G", "D", "A", "E", "B", "F#", "C#", "F", "Bb", "Eb", "Ab", "Db", "Gb", "Cb"}
    _MINORS = {"A", "E", "B", "F#", "C#", "G#", "D#", "A#", "D", "G", "C", "F", "Bb", "Eb", "Ab"}
    _SEVEN_MAJORS, _SEVEN_MINORS = {"C#", "Cb"}, {"A#", "Ab"}

    def best_steps(rows: list[Any], key_label: str = "") -> int:
        """The key's interval: the one whose key signature exists (a written F# moved up a fourth reads Eb, not D#), then the one
        needing the fewest respelled notes (alto reads Ab, not G#), then the letter-correct one."""
        cands = (steps, steps - 1, steps + 1)
        tonic, minor = _tonic(key_label), _clean(key_label).endswith("m") and len(_clean(key_label)) > 1

        def key_rank(st: int) -> int:
            """0: a real key signature of up to six accidentals; 1: a seven-accidental one (A#m, C#, Cb, Abm), legal but harder to
            read than its enharmonic; 2: no such key signature."""
            if not tonic:
                return 0
            try:
                name = _shift_note(tonic, st, semis)
            except ValueError:
                return 2
            if name not in (_MINORS if minor else _MAJORS):
                return 2
            return 1 if name in (_SEVEN_MINORS if minor else _SEVEN_MAJORS) else 0

        bad = {st: sum(1 for e in rows if not _is_rest(e) and not note_ok(e.spelled, st)) for st in cands}
        return min(cands, key=lambda st: (key_rank(st), bad[st], cands.index(st)))

    def shift_one(name: str, st: int) -> str:
        """One note: the key's spelling, or - for a chromatic note that would need a double accidental - its plain enharmonic."""
        for cand in (st, st - 1, st + 1):
            if note_ok(name, cand):
                return _shift_note(name, cand, semis)
        raise ValueError(f"{name} cannot be spelled after moving {semis} semitones")

    def move(rows: list[Any], key_label: str = "") -> list[Any]:
        if semis == 0:
            return list(rows)      # the exercise's own key: exactly the stored events, spelling included
        st = best_steps(rows, key_label)
        out = []
        for e in rows:
            chord = transpose_chord(e.chord, st, semis) if e.chord else e.chord
            if _is_rest(e):
                out.append(replace(e, chord=chord))
                continue
            name = shift_one(e.spelled, st)
            midi = sph.midi_of(e.spelled, int(e.octave)) + semis
            out.append(replace(e, spelled=name, octave=sph.octave_for(name, midi), pitch_class=midi % 12, chord=chord))
        return out

    w_key_label = _clean(prov.get("written_reference_key") or prov.get("written_tonic"))
    if "minor" in _clean(prov.get("written_tonality")).lower() and w_key_label and not w_key_label.endswith("m"):
        w_key_label += "m"          # a minor line is judged against the minor key signatures (D#m exists; D# major does not)
    moved = move(list(events_from(prov["concert_events"])), base_key)
    written = move(list(events_from(prov["written_events"])), w_key_label)
    rng = sph.playable_written_range(ex.context.notation_instrument or ex.context.instrument)
    notes = [sph.midi_of(e.spelled, int(e.octave)) for e in written if not _is_rest(e)]
    shift = 0
    if rng and notes:
        for cand in (0, -12, 12, -24, 24):
            if rng[0] <= min(notes) + cand and max(notes) + cand <= rng[1]:
                shift = cand
                break
        else:
            raise ValueError(f"the exercise does not fit {ex.context.notation_instrument or 'the instrument'} in {target}")
    if shift:
        def octave(rows: list[Any]) -> list[Any]:
            return [e if _is_rest(e) else replace(e, octave=sph.octave_for(e.spelled, sph.midi_of(e.spelled, int(e.octave)) + shift))
                    for e in rows]
        moved, written = octave(moved), octave(written)
    c_steps = best_steps(list(events_from(prov["concert_events"])), base_key) if semis else 0
    w_steps = best_steps(list(events_from(prov["written_events"])), w_key_label) if semis else 0
    chord_map = {transpose_chord(c, c_steps, semis): transpose_chord(w, w_steps, semis) for c, w in (prov.get("chord_map") or {}).items()}

    def shift_key(k: str) -> str:
        t = _tonic(k)
        return (_shift_note(t, w_steps, semis) + _clean(k)[len(t):]) if t else _clean(k)

    prov2 = {**prov, "concert_events": serialize(moved), "written_events": serialize(written), "chord_map": chord_map,
             "written_tonic": shift_key(prov.get("written_tonic") or ""),
             "written_reference_key": shift_key(prov.get("written_reference_key") or ""),
             "practice_concert_key": target}
    view = replace(ex, provenance=prov2)
    abc = render(view, bpm=int(ex.tempo_bpm or 96))
    return {"abc": abc, "concert_key": target, "semitones": semis, "octave_shift": shift,
            "written_events": prov2["written_events"], "concert_events": prov2["concert_events"],
            "chords_concert": [transpose_chord(c, c_steps, semis) for c in ex.chords], "section": _clean(prov.get("section"))}


# --------------------------------------------------------------------------------------------------------------- follow
def measure_sync_entries(written_rows: list[Mapping[str, Any]], *, section: str, meter: str = "4/4", first_bar: int = 1) -> list[dict[str, Any]]:
    """One entry per bar in ``practice_melody_sync`` schema: notes numbered in the order abcjs draws them (rests excluded)."""
    from music_coach_ami.musical_idea_engine import _beats_per_bar, _dur_beats

    per_bar = float(_beats_per_bar(meter))
    bars: dict[int, list[tuple[float, float]]] = {}
    for r in written_rows:
        rest = str(r.get("duration") or "").lower().startswith("rest") or not _clean(r.get("spelled"))
        bars.setdefault(int(r.get("bar_index") or 0), [])
        if not rest:
            # an exact length when the row carries one (imported melodies: dotted values, 16ths, tied pieces), else the named value
            dur = float(Fraction(str(r["dur_q"]))) if r.get("dur_q") not in (None, "") else _dur_beats(r.get("duration"), meter)
            bars[int(r.get("bar_index") or 0)].append((float(r.get("beat") or 0.0) / per_bar, dur / per_bar))
    out, cursor = [], 0
    for bar in range(0, (max(bars) + 1) if bars else 0):
        notes = bars.get(bar, [])
        out.append({"section": section, "bar_in_section": int(first_bar) + bar, "note_start_index": cursor, "note_end_index": cursor + len(notes),
                    "note_offsets": [[round(a, 4), round(b, 4)] for a, b in notes]})
        cursor += len(notes)
    return out


# ------------------------------------------------------------------------------------------------------------- hand-off
def begin_handoff(session: MutableMapping[str, Any], *, exercise: Mapping[str, Any], song_identity: str, tempo_bpm: int) -> None:
    """Stamp the pending hand-off (the exact stored exercise) and ask Backing to open its section, looping."""
    section = _clean((exercise.get("provenance") or {}).get("section"))
    passage = (exercise.get("provenance") or {}).get("passage") or None
    try:   # Stage C2: an exact passage loops just its bars; anything else plays whole sections as before
        import backing_bar_range as _bbr

        if isinstance(passage, dict) and passage.get("first_bar"):
            section = _clean(passage.get("section")) or section
            _bbr.begin(session, song_identity=song_identity, section=section, first_bar=int(passage["first_bar"]),
                       last_bar=int(passage["last_bar"]), exercise_id=_clean(exercise.get("id")))
        else:
            _bbr.clear(session)
    except Exception:
        passage = None
    session[PENDING_KEY] = {"exercise": copy.deepcopy(dict(exercise)), "song_identity": _clean(song_identity), "section": section,
                            "tempo_bpm": int(tempo_bpm or 0), "exercise_id": _clean(exercise.get("id"))}
    try:
        from backing_source_navigation import begin_practice_loop_backing_handoff

        begin_practice_loop_backing_handoff(session, section_key=section or None, loops=4)
    except Exception as exc:   # the exercise still travels; Backing then shows it over whatever scope is selected
        session[PENDING_KEY]["section_handoff_error"] = f"{type(exc).__name__}: {exc}"[:200]


def consume(session: MutableMapping[str, Any], *, current_song_identity: str) -> dict[str, Any] | None:
    """Once per Backing render: promote a pending hand-off for THIS song (a different song drops it), else keep the active one while
    the song is unchanged."""
    if PENDING_KEY in session:
        pending = session.pop(PENDING_KEY, None)
        if isinstance(pending, dict) and pending.get("song_identity") == _clean(current_song_identity):
            session[ACTIVE_KEY] = pending
        else:
            session.pop(ACTIVE_KEY, None)
            return None
    active = session.get(ACTIVE_KEY)
    if not isinstance(active, dict):
        return None
    if active.get("song_identity") != _clean(current_song_identity):
        session.pop(ACTIVE_KEY, None)
        return None
    return active


def clear(session: MutableMapping[str, Any]) -> None:
    for k in _OWNED:
        session.pop(k, None)
    try:
        import backing_bar_range as _bbr

        _bbr.clear(session)
    except Exception:
        pass


# ------------------------------------------------------------------------------------------------------------- Backing UI
def sounding_key(session: Mapping[str, Any]) -> str:
    """The key Backing is sounding now: Key Cycling's temporary key while it runs, else the live Practice (concert) Key."""
    try:
        from backing_key_cycle import is_cycle_active, temporary_playback_key

        if is_cycle_active(session):
            k = temporary_playback_key(session)
            if k:
                return k
    except Exception:
        pass
    try:
        from music_coach_ami.chart_context_reader import resolve_live_coach_practice_key

        key, _src = resolve_live_coach_practice_key(dict(session) if not isinstance(session, dict) else session)
        if key:
            return key
    except Exception:
        pass
    return _clean(session.get("display_key"))


def render_on_backing(st: Any, *, song_identity: str, follow_timeline: Any, render_abc_fn: Any) -> bool:
    """Show the handed-over AMI exercise on Backing (rendered with AMI's own writer, measure-level follow on Backing's clock).
    Returns True when something was shown. Never raises into the page."""
    session = st.session_state
    try:
        active = consume(session, current_song_identity=song_identity)
    except Exception:
        return False
    if not active:
        return False
    exd = active.get("exercise") or {}
    key = sounding_key(session)
    try:
        view = project(exd, key)
    except Exception as exc:
        st.info(f"Your AMI exercise can't be shown in {key or 'this key'} ({exc}).")
        return False
    title = _clean((exd.get("provenance") or {}).get("title")) or "AMI exercise"
    passage = (exd.get("provenance") or {}).get("passage") or None
    where = (f"bar{'s' if passage['last_bar'] > passage['first_bar'] else ''} {passage['first_bar']}"
             f"{'–' + str(passage['last_bar']) if passage['last_bar'] > passage['first_bar'] else ''} of {passage['section']}"
             if isinstance(passage, dict) and passage.get("first_bar") else (active.get("section") or view["section"]))
    note = f"**AMI exercise — {title}** · looping **{where}**"
    if view["semitones"]:
        note += f" · moved to **{view['concert_key']}** (concert) with the backing"
    st.markdown(note)
    sync = None
    try:
        from practice_melody_sync import resolve_melody_measure_timing

        if follow_timeline:
            entries = measure_sync_entries(view["written_events"], section=active.get("section") or view["section"],
                                           meter=str(exd.get("meter") or "4/4"),
                                           first_bar=int(passage["first_bar"]) if isinstance(passage, dict) and passage.get("first_bar") else 1)
            sync = resolve_melody_measure_timing(entries, follow_timeline)
    except Exception:
        sync = None
    render_abc_fn(view["abc"], measure_sync=sync, follow_role="practice-melody")
    if st.button("Stop showing the AMI exercise", key="backing_ami_exercise_close"):
        clear(session)
        st.rerun()
    return True


def _active_song_title(session: Mapping[str, Any]) -> str:
    try:
        from music_coach_ami.context_reader import read_coach_context

        return _clean(getattr(read_coach_context(session), "active_song_title", ""))
    except Exception:
        return ""


def start_from_card(session: MutableMapping[str, Any], action: Mapping[str, Any]) -> tuple[bool, str]:
    """The AMI card's "Practice with Backing" click: the version on screen must still be the stored one, and its song the active
    song (never replaced). Then the exact exercise is handed over and Backing opens on its section."""
    from music_coach_ami import conversation_state as cs

    ver = cs.current_version(session)
    exd = (ver or {}).get("exercise")
    if not isinstance(exd, dict) or _clean(exd.get("id")) != _clean(action.get("exercise_id")):
        return False, "This exercise has changed since this card was shown — use the newest AMI answer."
    ok, why = eligibility(exd, active_song_title=_active_song_title(session))
    if not ok:
        return False, why
    try:
        from songs.music_source import resolve_active_song_identity

        identity = resolve_active_song_identity(session)
    except Exception as exc:
        return False, f"Couldn't identify the active song ({type(exc).__name__})."
    begin_handoff(session, exercise=exd, song_identity=identity, tempo_bpm=int((ver or {}).get("tempo_bpm") or 0))
    try:
        from app_ui import navigate_studio_page

        navigate_studio_page(session, "backing")
    except Exception as exc:
        return False, f"Couldn't open Backing ({type(exc).__name__})."
    return True, ""
