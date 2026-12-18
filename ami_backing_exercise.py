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
import re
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


def exercise_concert_key(exd: Mapping[str, Any] | None) -> str:
    """The concert (sounding) key the exercise itself is in now - after any transposition the player asked for."""
    if not isinstance(exd, Mapping):
        return ""
    prov = exd.get("provenance") or {}
    if is_adapted_import(exd):
        from music_coach_ami import imported_ops as ops

        state = dict(prov.get("state") or {})
        plan = state.get("adapt") or {}
        return _clean(ops.moved_song_key(plan, int(state.get("song_move") or 0))) or _clean(plan.get("song_key"))
    return _clean(prov.get("practice_concert_key")) or _clean((exd.get("context") or {}).get("concert_key"))


def _key_id(token: str) -> tuple[int, bool] | None:
    t = _clean(token)
    if not t:
        return None
    minor = t.endswith("m") and not t.endswith("maj") and len(t) > 1
    try:
        return _pc(t[:-1] if minor else t) % 12, minor
    except Exception:
        return None


def key_label(token: str) -> str:
    """'Bbm' -> 'B♭ minor', 'Eb' -> 'E♭ major' (the musician-facing name of a key token)."""
    t = _clean(token)
    minor = t.endswith("m") and not t.endswith("maj") and len(t) > 1
    tonic = t[:-1] if minor else t
    return (tonic[:1] + tonic[1:].replace("b", "♭").replace("#", "♯")) + (" minor" if minor else " major") if tonic else ""


def same_key(a: str, b: str) -> bool:
    """Enharmonic-aware key equality (A#m == Bbm; Am != C)."""
    ka, kb = _key_id(a), _key_id(b)
    return ka is not None and ka == kb


def live_practice_key(session: Mapping[str, Any]) -> str:
    """The saved / live Practice (concert) Key - never Key Cycling's temporary key."""
    try:
        from music_coach_ami.chart_context_reader import resolve_live_coach_practice_key

        key, _src = resolve_live_coach_practice_key(dict(session) if not isinstance(session, dict) else session)
        if _clean(key):
            return _clean(key)
    except Exception:
        pass
    return _clean(session.get("display_key"))


PK_QUEUE_KEY = "_ami_pending_practice_key"      # an AMI-requested Practice Key change, committed at the start of the next run
PK_RESULT_KEY = "_ami_practice_key_result"


def _song_identity(session: Mapping[str, Any]) -> str:
    try:
        from songs.music_source import resolve_active_song_identity

        return _clean(resolve_active_song_identity(session))
    except Exception:
        return ""


def queue_practice_key(session: MutableMapping[str, Any], token: str, *, reason: str) -> dict[str, Any]:
    """Ask for a Practice Key change. It cannot be written from inside a run that has already drawn the Practice Key controls
    (Streamlit refuses to change a widget's value after the widget exists - browser run 12-07: StreamlitAPIException), so it is
    committed by ``apply_queued_practice_key`` at the start of the next run, before any key control is drawn - the same moment a
    user's own change on a key control is committed."""
    rec = {"token": _clean(token), "from": live_practice_key(session), "reason": reason, "song_identity": _song_identity(session)}
    session[PK_QUEUE_KEY] = rec
    session.pop(PK_RESULT_KEY, None)
    return rec


_PK_MAX_DEFERRALS = 3
FIXED_KEY_REFUSAL = "Fixed Key is on"


def practice_key_locked(session: Mapping[str, Any]) -> bool:
    """Fixed Key decides the song's Practice Key: its key controls are read-only, so AMI does not change it either (Backing, 12-07:
    the key controls' callback would put the old key straight back)."""
    try:
        from creative_key_sync import resolve_practice_key_write_owner

        if resolve_practice_key_write_owner(session) in {"mission", "entry_jam"}:
            return False
    except Exception:
        pass
    try:
        from practice_key_mode import practice_key_edit_locked

        return bool(practice_key_edit_locked(session))
    except Exception:
        return False


def pk_waits_for_handoff(session: Mapping[str, Any]) -> bool:
    """A Practice-with-Backing key change waits until Backing has taken the hand-off: the hand-off re-opens the song on Backing
    (source choice + song rebuild), and a key committed before that is overwritten by the song's key (browser run 12-07)."""
    rec = session.get(PK_QUEUE_KEY)
    return (isinstance(rec, dict) and rec.get("reason") == "practice_with_backing" and PENDING_KEY in session
            and int(rec.get("deferred") or 0) < _PK_MAX_DEFERRALS)


def practice_key_mode_refusal(session: Mapping[str, Any], token: str) -> str:
    """The Practice Key controls offer only keys of the song's mode (``music_theory.display_key_options``: a major song shows major
    keys only), so a key of the other mode cannot be set - it is put back (browser run 12-07: "C minor" on Say, B♭ major, ended as C).
    The key on the control now is always one of its options, so its mode is the control's mode; with no key on the control there is
    nothing to compare (never a resolver's default "C"). "" = allowed."""
    try:
        from music_theory import key_mode

        live = _clean(session.get("display_key") or session.get("concert_key"))
        want = _clean(token)
        if live and want and key_mode(live) != key_mode(want):
            return f"this song's Practice Key can only be a {key_mode(live)} key"
    except Exception:
        pass
    return ""


def apply_queued_practice_key(session: MutableMapping[str, Any], **_ignored: Any) -> dict[str, Any] | None:
    """Commit a queued Practice Key change through Backing's own write, ``commit_backing_practice_key``, at the start of a run before
    any key control is drawn. Dropped if the song changed in between; refused under Fixed Key or for a key the song's control does
    not offer. Never writes the Original Key. (The key controls' change callback is NOT replayed: in the browser run 12-07 it made a
    stale song record authoritative and switched the song - a Backing defect, reported - while the commit alone holds.)"""
    if pk_waits_for_handoff(session):
        session[PK_QUEUE_KEY]["deferred"] = int(session[PK_QUEUE_KEY].get("deferred") or 0) + 1
        return None
    rec = session.pop(PK_QUEUE_KEY, None)
    if not isinstance(rec, dict) or not _clean(rec.get("token")):
        return None
    out = {"from": _clean(rec.get("from")), "to": _clean(rec.get("token")), "reason": rec.get("reason"), "changed": False}
    if rec.get("song_identity") and _song_identity(session) not in ("", rec["song_identity"]):
        out["dropped"] = "the song changed before the key could be set"
    elif practice_key_locked(session):
        out["refused"] = FIXED_KEY_REFUSAL
    elif practice_key_mode_refusal(session, out["to"]):
        out["refused"] = practice_key_mode_refusal(session, out["to"])
    else:
        try:
            from backing_practice_key_control import commit_backing_practice_key

            out["to"] = _clean(commit_backing_practice_key(session, out["to"])) or out["to"]
            out["changed"] = True
        except Exception as exc:
            out["error"] = f"{type(exc).__name__}: {exc}"[:200]
    session[PK_RESULT_KEY] = out
    for key in (PENDING_KEY, ACTIVE_KEY):        # the Backing badge says what was set
        if rec.get("reason") == "practice_with_backing" and isinstance(session.get(key), dict):
            session[key]["practice_key"] = out
    return out


def adopt_exercise_key(session: MutableMapping[str, Any], exd: Mapping[str, Any]) -> dict[str, Any]:
    """Practice with Backing (owner 2026-12-07): the session Practice Key becomes the exercise's sounding key, through Backing's own
    Practice Key control (the same write as choosing it on Backing), so the accompaniment, chords, lead sheet, Key Cycling and the
    exercise all agree. The song's Original Key is never written, and nothing restores the previous Practice Key afterwards.
    Queued here, committed at the start of the next run (see ``queue_practice_key``)."""
    want, live = exercise_concert_key(exd), live_practice_key(session)
    out = {"from": live, "to": want, "changed": False}
    if not want or same_key(want, live):
        return out
    if practice_key_locked(session):
        return {**out, "refused": FIXED_KEY_REFUSAL}
    if practice_key_mode_refusal(session, want):
        return {**out, "refused": practice_key_mode_refusal(session, want)}
    queue_practice_key(session, want, reason="practice_with_backing")
    return {**out, "changed": True, "queued": True}


def written_view_on(session: Mapping[str, Any]) -> bool:
    """Show the exercise as the instrument reads it? A transposing instrument with Written Key Charts OFF reads it in concert pitch -
    turning the charts off changes what is shown, never the sounding key."""
    try:
        from instrument_transposition import chart_in_instrument_key, is_transposing_instrument

        inst = _clean(session.get("instrument"))
        return not is_transposing_instrument(inst) or bool(chart_in_instrument_key(dict(session)))
    except Exception:
        return True


def card_view(data: Mapping[str, Any], session: Mapping[str, Any]) -> dict[str, Any] | None:
    """The AMI card's staff in the chart view now on screen (owner 2026-12-07): Written Key Charts off -> the SAME stored version shown
    at concert pitch, in its own sounding key (notes, chord symbols and key signature together). A display only: no new version, the
    stored written answer is untouched. None when the stored staff is already the right one."""
    action = data.get("practice_with_backing") if isinstance(data, Mapping) else None
    if not isinstance(action, Mapping) or not action.get("exercise_id") or written_view_on(session):
        return None
    from music_coach_ami import conversation_state as cs

    exd = cs.find_exercise(session, _clean(action.get("exercise_id")))
    if not isinstance(exd, Mapping) or not practice_target(exd):
        return None
    if not is_adapted_import(exd) and not int((exd.get("provenance") or {}).get("offset") or 0):
        return None                                   # a concert-pitch instrument: the stored staff is already concert
    key = exercise_concert_key(exd)
    view = project(exd, key, concert_view=True)
    return {"sections": [view["abc"]], "caption": f"Shown at concert pitch, sounding in **{key_label(key)}** (Written Key Charts are "
                                                 "off) - the notes, chords and Practice Key are unchanged."}


def project(exd: Mapping[str, Any], concert_key: str, *, concert_view: bool = False) -> dict[str, Any]:
    """The stored exercise in ``concert_key`` (the Backing's current sounding key): written events, chords, ABC. Always from the
    stored concert base; the written part is base + the instrument's verified offset, octave-shifted as a whole to stay playable.
    ``concert_view``: the page shows the SOUNDING line (Written Key Charts off) - same notes, rhythm and bars, concert chord names."""
    if is_adapted_import(exd):        # Stage E4: realized from the imported ORIGINAL, adapted in the song's key, then moved
        from music_coach_ami.exercise_imported import project_for_backing

        return project_for_backing(exd, concert_key, concert_view=concert_view)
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
    if concert_view and int(prov.get("offset") or 0):
        # The sounding line on the page: concert notes and chord names, the concert key signature, the clef its register needs.
        c_rows = serialize(moved)
        c_midis = [sph.midi_of(e.spelled, int(e.octave)) for e in moved if not _is_rest(e)]
        tonic = _tonic(target)
        prov2 = {**prov2, "written_events": c_rows, "chord_map": {c: c for c in chord_map},
                 "written_tonic": tonic, "written_reference_key": target,
                 "written_tonality": prov.get("written_tonality") or (prov.get("key") or {}).get("tonality") or "",
                 "written_scale_spelling": [], "clef": "bass" if c_midis and sorted(c_midis)[len(c_midis) // 2] < 57 else "treble",
                 "title": re.sub(r"\s+—\s+Written in .*$", "", _clean(prov.get("title"))) + f" — concert pitch, {key_label(target)}"}
        written = list(moved)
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


def follow_current_version(session: MutableMapping[str, Any], active: Mapping[str, Any]) -> dict[str, Any] | None:
    """AMI M3 (owner 2026-12-13): a revision made while practising on Backing updates the exercise shown here, in place.

    AMI's current version replaces the shown one only when it is a version of the SAME exercise (same lineage: a revision, undo or
    redo of it), over the same section and bar passage, and still belongs to the active song. A new, separate AMI request does not
    replace what is being practised (its card offers Practice with Backing). Backing's song, loop, section, key and tempo are not
    touched - only the notation is redrawn, whole, on this run."""
    from music_coach_ami import conversation_state as cs

    ver = cs.current_version(session)
    exd = (ver or {}).get("exercise")
    shown = (active or {}).get("exercise") or {}
    cur_id, shown_id = _clean((exd or {}).get("id")), _clean(shown.get("id"))
    if not isinstance(exd, dict) or not cur_id or not shown_id:
        return None
    if cur_id == shown_id:
        # Same exercise, new tempo marking (a tempo change keeps the notes): the shown marking must agree with the current version
        # (cloud browser run 12-13: Backing kept drawing Q:160 after "Slow it down" made it 144).
        if int(exd.get("tempo_bpm") or 0) and int(exd.get("tempo_bpm") or 0) != int(shown.get("tempo_bpm") or 0):
            updated = {**dict(active), "exercise": copy.deepcopy(dict(exd))}
            session[ACTIVE_KEY] = updated
            return updated
        return None
    if not cs.same_lineage(session, cur_id, shown_id):
        return None
    old_p, new_p = shown.get("provenance") or {}, exd.get("provenance") or {}
    if _clean(old_p.get("section")) != _clean(new_p.get("section")) or (old_p.get("passage") or None) != (new_p.get("passage") or None):
        return None
    ok, _why = eligibility(exd, active_song_title=_active_song_title(session))
    if not ok:
        return None
    h = cs.history(session)
    label = _clean((ver or {}).get("label"))
    updated = {**dict(active), "exercise": copy.deepcopy(dict(exd)), "exercise_id": cur_id,
               "version_note": f"AMI version {h['cursor'] + 1} of {h['versions']}" + (f" ({label})" if label else "")}
    session[ACTIVE_KEY] = updated
    return updated


def align_revision_target(session: MutableMapping[str, Any]) -> bool:
    """A revision asked FROM Backing ("make those notes simpler", "slow it down") means the exercise shown on Backing (owner
    2026-12-13: "resolve 'this exercise' to the active AMI exercise currently displayed on Backing"). If AMI's current version is a
    different one - another version of it, or a newer separate request the player has not chosen to practise - AMI is pointed at the
    shown one first. Nothing in the history is dropped. Returns True when it re-pointed."""
    try:
        from music_coach_context import resolve_coach_source_page

        if resolve_coach_source_page(session) != "backing":
            return False
    except Exception:
        return False
    from music_coach_ami import conversation_state as cs

    active = session.get(ACTIVE_KEY)
    shown_id = _clean(((active or {}).get("exercise") or {}).get("id")) if isinstance(active, dict) else ""
    cur = cs.current_version(session)
    cur_id = _clean(((cur or {}).get("exercise") or {}).get("id"))
    if not shown_id or not cur_id or shown_id == cur_id:
        return False
    return cs.point_at(session, shown_id) is not None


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
    """The key Backing is sounding now: Key Cycling's temporary key while it runs, else the live Practice (concert) Key. Read first
    from Backing's own musical state (``progression_key_audio`` - the key its audio, card and banner use): the coach resolver can
    lag a Practice Key just committed (cloud browser run 12-07: banner B♭m, exercise drawn for Am)."""
    try:
        from backing_musical_state import resolve_current_backing_musical_state

        k = _clean(getattr(resolve_current_backing_musical_state(session), "progression_key_audio", ""))
        if k:
            return k
    except Exception:
        pass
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


def render_on_backing(st: Any, *, song_identity: str, follow_timeline: Any, render_abc_fn: Any, loops: Any = 1) -> bool:
    """Show the handed-over AMI exercise on Backing (rendered with AMI's own writer, measure-level follow on Backing's clock).
    Returns True when something was shown. Never raises into the page."""
    session = st.session_state
    try:
        active = consume(session, current_song_identity=song_identity)
    except Exception:
        return False
    if not active:
        return False
    try:
        active = follow_current_version(session, active) or active
    except Exception:
        pass
    if isinstance(session.get(PK_QUEUE_KEY), dict) and session[PK_QUEUE_KEY].get("reason") == "practice_with_backing":
        st.rerun()   # Backing has taken the hand-off: the exercise's key is committed at the start of the next run
    exd = active.get("exercise") or {}
    key = sounding_key(session)
    concert_view = not written_view_on(session)
    try:
        view = project(exd, key, concert_view=concert_view)
    except Exception as exc:
        st.info(f"Your AMI exercise can't be shown in {key or 'this key'} ({exc}).")
        return False
    title = _clean((exd.get("provenance") or {}).get("title")) or "AMI exercise"
    passage = (exd.get("provenance") or {}).get("passage") or None
    where = (f"bar{'s' if passage['last_bar'] > passage['first_bar'] else ''} {passage['first_bar']}"
             f"{'–' + str(passage['last_bar']) if passage['last_bar'] > passage['first_bar'] else ''} of {passage['section']}"
             if isinstance(passage, dict) and passage.get("first_bar") else (active.get("section") or view["section"]))
    note = f"**AMI exercise — {title}** · looping **{where}**"
    if active.get("version_note"):
        note += f" · showing {active['version_note']}"
    own = exercise_concert_key(exd)
    if own and not same_key(own, view["concert_key"]):
        note += f" · moved to **{view['concert_key']}** (concert) with the backing"
    adopted = active.get("practice_key") or {}
    if adopted.get("refused"):
        note += (f"  \nPractice Key stays **{adopted.get('from') or view['concert_key']}** ({adopted['refused']}), so the exercise "
                 "is shown in that key")
    elif adopted.get("changed"):
        note += (f"  \nPractice Key set to **{adopted.get('to')}** for this exercise (was {adopted.get('from') or 'not set'}) · "
                 "the song's Original Key is unchanged")
    if concert_view:
        note += f"  \nShown at concert pitch, sounding in **{key_label(view['concert_key'])}** (Written Key Charts are off)"
    # A panel like the other melodies': Close folds it (the exercise stays); "Stop showing" below takes it off Backing.
    from melody_panel_visibility import melody_expander

    with melody_expander(st, f"AMI exercise — {title}", "ami", f"{song_identity}::{_clean(exd.get('id')) or title}"):
        from panel_transport import render_panel_transport

        render_panel_transport(st, "AMI exercise", slot="ami", timeline=follow_timeline, loops=loops)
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
    try:
        adopted = adopt_exercise_key(session, exd)
    except Exception as exc:
        return False, f"Couldn't set the Practice Key to {exercise_concert_key(exd) or 'the exercise key'} ({type(exc).__name__})."
    begin_handoff(session, exercise=exd, song_identity=identity, tempo_bpm=int((ver or {}).get("tempo_bpm") or 0))
    if isinstance(session.get(PENDING_KEY), dict):
        session[PENDING_KEY]["practice_key"] = adopted
    try:
        from app_ui import navigate_studio_page

        navigate_studio_page(session, "backing")
    except Exception as exc:
        return False, f"Couldn't open Backing ({type(exc).__name__})."
    return True, ""
