"""An imported, musician-reviewed MusicXML melody as an AMI exercise (phase 2, Stage D).

The notes are the file's (as reviewed and, if needed, corrected by the musician) - AMI generated none of them. What AMI can do
with one now: show it, and explain it from its own notes (the notes bar by bar, the intervals between them, the range, the rhythm,
the key and time signatures, the transposition). Changing it (key, rhythm, harmony) is the next milestone; until then such a
request is refused in words and the melody is left exactly as it is.

Pitch spaces, stated once: the file's notes are WRITTEN pitch. A part with ``<transpose>`` (an alto sax part) sounds
``sounding_shift`` semitones away; a part without one is written at concert pitch. AMI states which, and never moves the notes.
"""

from __future__ import annotations

import hashlib
import json
import re
from fractions import Fraction
from typing import Any, Mapping

from music_coach_ami.exercise_model import ROUTE_LEGACY, ActiveContext, ExerciseIntent, GeneratedExercise
from music_coach_ami.musicxml_import import ImportedScore, key_name, sounding_notes, to_abc, transposition_text

ENGINE = "imported_notation"
ENGINE_DETAIL = "musicxml"
VOCABULARY = "imported_melody"

_LETTERS = "CDEFGAB"
_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_ORD = {1: "unison", 2: "2nd", 3: "3rd", 4: "4th", 5: "5th", 6: "6th", 7: "7th", 8: "octave"}
_DUR_NAMES = {Fraction(4): "whole", Fraction(3): "dotted half", Fraction(2): "half", Fraction(3, 2): "dotted quarter",
              Fraction(1): "quarter", Fraction(3, 4): "dotted eighth", Fraction(1, 2): "eighth", Fraction(3, 8): "dotted 16th",
              Fraction(1, 4): "16th", Fraction(1, 8): "32nd"}


def _clean(v: object) -> str:
    return str(v or "").strip()


def is_imported(exd: Any) -> bool:
    return isinstance(exd, Mapping) and exd.get("engine") == ENGINE


def duration_name(q: Fraction) -> str:
    return _DUR_NAMES.get(Fraction(q), f"{Fraction(q)} beat{'s' if Fraction(q) != 1 else ''}")


# ------------------------------------------------------------------------------------------------------------- intervals
def interval_name(a: Mapping[str, Any], b: Mapping[str, Any]) -> tuple[str, str]:
    """(name, direction) between two sounding notes as spelled: C->Eb 'minor 3rd', F#->E# 'diminished 2nd'... never guessed."""
    sa, sb = a["name"][0], b["name"][0]
    ia, ib = _LETTERS.index(sa) + 7 * int(a["octave"]), _LETTERS.index(sb) + 7 * int(b["octave"])
    # By sound; between enharmonic spellings of one pitch (E# -> F) by letter.
    direction = "up" if b["midi"] > a["midi"] else "down" if b["midi"] < a["midi"] else ("" if ib == ia else ("up" if ib > ia else "down"))
    steps = abs(ib - ia)
    semis = abs(int(b["midi"]) - int(a["midi"]))
    generic = steps + 1
    octaves, simple = divmod(steps, 7)
    simple += 1
    rem = semis - 12 * octaves
    if simple in (1, 4, 5):
        base = {1: 0, 4: 5, 5: 7}[simple]
        quality = {0: "perfect", 1: "augmented", -1: "diminished", 2: "doubly augmented", -2: "doubly diminished"}.get(rem - base, "")
    else:
        base = {2: 2, 3: 4, 6: 9, 7: 11}[simple]
        quality = {0: "major", -1: "minor", 1: "augmented", -2: "diminished"}.get(rem - base, "")
    if generic == 1:
        num = "unison"
    elif generic == 8:
        num = "octave"
    elif generic in _ORD:
        num = _ORD[generic]
    else:
        num = f"{generic}th"
    if generic == 8 and quality == "perfect":
        return "octave", direction
    if generic == 1 and quality == "perfect":
        return "repeated note", ""
    return (f"{quality} {num}".strip() if quality else f"{num} ({semis} semitones)"), direction


def _note_label(n: Mapping[str, Any]) -> str:
    return f"{n['name']}{n['octave']}"


# ----------------------------------------------------------------------------------------------------------- key / context
def concert_key_of(sc: ImportedScore) -> str:
    """The sounding key of a transposing part: the written tonic moved by the file's own diatonic + chromatic transposition."""
    written = key_name(sc.key_fifths, sc.key_mode)
    shift = sc.sounding_shift
    if not shift:
        return written
    minor = written.endswith("m")
    tonic = written[:-1] if minor else written
    letter, acc = tonic[0], tonic[1:]
    alter = {"": 0, "#": 1, "b": -1}.get(acc, 0)
    pc = (_PC[letter] + alter) % 12
    target = (pc + shift) % 12
    if sc.transpose_diatonic:
        new_letter = _LETTERS[(_LETTERS.index(letter) + sc.transpose_diatonic) % 7]
    else:
        new_letter = min(_LETTERS, key=lambda L: min((target - _PC[L]) % 12, (_PC[L] - target) % 12))
    a = (target - _PC[new_letter]) % 12
    a = a - 12 if a > 6 else a
    if abs(a) > 1:
        return written + " (concert key unclear)"
    return new_letter + {0: "", 1: "#", -1: "b"}[a] + ("m" if minor else "")


def player_context(session: Mapping[str, Any] | None) -> dict[str, Any]:
    """The musician's instrument and its verified written-minus-sounding offset (None when not verified)."""
    session = session if isinstance(session, Mapping) else {}
    instrument = _clean(session.get("instrument")) or "your instrument"
    notation = instrument
    try:
        from music_coach_ami.instrument_realization import notation_instrument_name, realization_diagnostics

        real = realization_diagnostics(instrument, session_state=session)
        notation = notation_instrument_name(instrument, session_state=session,
                                            transposing_subtype=str(real.get("selected_transposing_subtype") or "")) or instrument
    except Exception:
        pass
    try:
        from music_coach_ami.scale_pattern_harmony import _OFFSETS

        offset = _OFFSETS.get(_clean(notation).lower())
    except Exception:
        offset = None
    return {"instrument": instrument, "notation_instrument": notation, "offset": offset}


def instrument_note(sc: ImportedScore, player: Mapping[str, Any]) -> str:
    """One sentence on whether the file's transposition matches the musician's instrument. Nothing is moved either way."""
    file_offset = -sc.sounding_shift
    offset = player.get("offset")
    who = _clean(player.get("notation_instrument")) or "your instrument"
    if offset is None:
        return f"I can't verify how {who} reads against concert pitch, so the notes are shown exactly as the file writes them."
    if offset == file_offset:
        return f"It is written for an instrument that reads like your {who}: what you see is what you play."
    if file_offset == 0:
        return (f"The file is written at concert pitch; your {who} reads {offset} semitones higher. The notes are shown as the file "
                "writes them - moving them into your instrument's key is the next step, not done here.")
    return (f"The file is written for an instrument {file_offset} semitones from concert pitch; your {who} reads {offset}. The notes "
            "are shown as the file writes them - adapting them to your instrument is the next step, not done here.")


# ---------------------------------------------------------------------------------------------------------------- build
def build_exercise(sc: ImportedScore, *, source: Mapping[str, Any], session: Mapping[str, Any] | None, corrected: bool,
                   corrections: list[str] | None = None, warnings: list[dict[str, str]] | None = None, bpm: int = 96) -> dict[str, Any]:
    """Version 1 of an imported melody: the reviewed score stored whole, plus AMI's standard exercise fields (as heard)."""
    player = player_context(session)
    heard = [n for n in sounding_notes(sc) if not n["rest"]]
    if not heard:
        raise ValueError("the melody has no notes")
    shift = sc.sounding_shift
    concert_midi = [int(n["midi"]) + shift for n in heard]
    title = _clean(source.get("title")) or sc.title or _clean(source.get("filename")) or "Imported melody"
    abc = to_abc(sc, title=title, bpm=int(bpm or 96))
    score = sc.to_dict()
    digest = hashlib.sha256(json.dumps(score, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    ex_id = f"imp-{_clean(source.get('document_id'))[:12]}-{digest}"
    ctx = ActiveContext(
        concert_key=concert_key_of(sc), key_source="imported_file", written_key=sc.key_label,
        written_transposition_applied=bool(shift), transposition_semitones=-shift,
        instrument=_clean(player.get("instrument")), notation_instrument=_clean(player.get("notation_instrument")),
        song_title=_clean(source.get("song_title")), meter=sc.meter, tempo_bpm=int(bpm or 96),
    )
    intent = ExerciseIntent(raw_question=f"Imported {_clean(source.get('filename')) or title}", vocabulary=VOCABULARY, form="melody",
                            scope="imported", engine_route=ROUTE_LEGACY,
                            route_reason="imported MusicXML: notes read from the file and reviewed by the musician")
    ex = GeneratedExercise(
        id=ex_id, intent=intent, context=ctx, engine=ENGINE, engine_detail=ENGINE_DETAIL, vocabulary=VOCABULARY,
        collection_label=title, tonic=ctx.concert_key.rstrip("m"), mode="minor" if sc.key_mode == "minor" else "major",
        notes=[n["name"] for n in heard], midi=concert_midi, meter=sc.meter, bars=len(sc.measures),
        rhythm_events=_rhythm_events(sc),
        validation={"ok": True, "checks": [{"name": "read_from_file", "ok": True, "detail": _clean(source.get("filename"))},
                                          {"name": "reviewed_by_musician", "ok": True, "detail": "corrected" if corrected else "as read"}]},
        written={"applied": bool(shift), "key": sc.key_label, "notes": [n["name"] for n in heard], "midi": [int(n["midi"]) for n in heard],
                 "semitones": -shift},
        provenance={"engine": ENGINE, "kind": ENGINE_DETAIL, "title": title, "score": score, "abc": abc,
                    "written_events": written_events(sc),
                    "document_id": _clean(source.get("document_id")), "filename": _clean(source.get("filename")),
                    "sha256": _clean(source.get("sha256")), "song_title": _clean(source.get("song_title")),
                    "source_type": _clean(source.get("source_type")), "source_id": _clean(source.get("source_id")),
                    "corrected": bool(corrected), "corrections": list(corrections or []), "warnings": list(warnings or []),
                    "player": dict(player)},
        tempo_bpm=int(bpm or 96),
    )
    out = ex.to_dict()
    if render(out) != abc:
        raise ValueError("re-rendering the stored melody does not reproduce the notation shown")
    return out


def _rhythm_events(sc: ImportedScore) -> list[dict[str, Any]]:
    """AMI's standard rhythm schema (on / dur / rest / n), as heard: tied notes once, rests kept, onsets from the piece's start."""
    out, k = [], 0
    for n in sounding_notes(sc):
        out.append({"on": str(n["onset"]), "dur": str(n["duration"]), "w": str(n["duration"]), "rest": bool(n["rest"]), "tup": None,
                    "ts": False, "n": None if n["rest"] else k})
        if not n["rest"]:
            k += 1
    return out


def written_events(sc: ImportedScore) -> list[dict[str, Any]]:
    """Every notated note and rest in AMI's written-event shape (note_name_display reads these): bar, beat in quarters, spelling,
    octave, length name, the chord symbol in force, and the bar NUMBER the musician reads (a pickup is bar 0, "Pickup"; an adapted
    passage keeps the song's bar numbers - the measure labels)."""
    chords = sorted(((h["measure"], Fraction(h["beat"])), h["text"]) for h in sc.harmonies)
    out, current = [], ""
    pickup = bool(sc.measures and sc.measures[0].pickup)

    def number(m: int) -> int:
        label = sc.measures[m].label if m < len(sc.measures) else ""
        if label.isdigit() and not pickup:
            return int(label)
        return m if pickup else m + 1

    for n in sc.notes:
        for (m, b), text in chords:
            if (m, b) <= (n.measure, n.beat):
                current = text
        name = duration_name(n.duration)
        out.append({"bar_index": n.measure, "beat": float(n.beat), "spelled": "" if n.rest else n.name, "octave": n.octave,
                    "duration": ("rest_" + name) if n.rest else name, "dur_q": str(n.duration), "chord": current, "role": "",
                    "bar_number": number(n.measure), "bar_label": "Pickup" if pickup and n.measure == 0 else ""})
    return out


def derive(exd: Mapping[str, Any], state: dict[str, Any], session: Mapping[str, Any] | None, *, what: str,
           kind: str) -> tuple[dict[str, Any], list[tuple[str, ImportedScore]], list[str]]:
    """A new version realized FROM THE ORIGINAL by ``state`` (imported_ops.realize). Raises imported_transform.Untransposable."""
    from music_coach_ami import imported_ops as ops

    prov = dict(exd.get("provenance") or {})
    player = player_context(session)
    scores, notes = ops.realize(ops.origin_of(exd), state, player)
    source = {k: prov.get(k) for k in ("document_id", "filename", "sha256", "song_title", "source_type", "source_id")}
    source["title"] = prov.get("title")
    new = build_exercise(scores[0][1], source=source, session=session, corrected=bool(prov.get("corrected")),
                         corrections=prov.get("corrections"), warnings=prov.get("warnings"), bpm=int(exd.get("tempo_bpm") or 96))
    sections = ops.abc_sections(scores, _clean(prov.get("title")) or "Imported melody", bpm=int(exd.get("tempo_bpm") or 96))
    np = new["provenance"]
    np["origin_score"] = prov.get("origin_score") or prov.get("score")
    np["origin_id"] = prov.get("origin_id") or exd.get("id")
    np["state"] = state
    np["derived"] = what
    np["set"] = [{"label": label, "score": sc.to_dict()} for label, sc in scores] if len(scores) > 1 else []
    np["sections"] = sections
    np["abc"] = sections[0]
    digest = hashlib.sha256(json.dumps(state, sort_keys=True).encode("utf-8")).hexdigest()[:6]
    new["id"] = f"{new['id']}-{digest}"
    new["parent_id"] = str(exd.get("id") or "")
    new["transform"] = {"kind": kind, "what": what, "from_original": True}
    plan = state.get("adapt") or {}
    if plan:
        # Stage E4: adapted to a song - it belongs to THAT song (stale-song protection, Practice with Backing), its section, and for
        # a passage its exact bars (Backing loops just those)
        new["context"]["song_title"] = _clean(plan.get("song")) or new["context"]["song_title"]
        np["section"] = _clean(plan.get("section"))
        if plan.get("scope") == "passage":
            np["passage"] = {"section": plan["section"], "first_bar": int(plan["first_bar"]), "last_bar": int(plan["last_bar"]),
                             "tokens": list(plan["tokens"]), "label": _clean(plan.get("label"))}
    return new, scores, notes


def project_for_backing(exd: Mapping[str, Any], concert_key: str, *, concert_view: bool = False) -> dict[str, Any]:
    """Stage E4 / Key Cycling: the adapted melody in Backing's sounding key. Realized from the ORIGINAL every time - adapted in the
    song's key, then moved (chords with it, readable spelling) to ``concert_key``, then written for the page instrument and placed in
    range - so the exercise and the backing move from the same source. Same shape as ``ami_backing_exercise.project``."""
    from music_coach_ami import imported_ops as ops
    from music_coach_ami import imported_transform as tx

    prov = dict(exd.get("provenance") or {})
    state = dict(prov.get("state") or {})
    plan = state.get("adapt") or {}
    base_key = _clean(plan.get("song_key")) or _clean((exd.get("context") or {}).get("concert_key"))
    target = _clean(concert_key) or base_key

    def pc(token: str) -> int:
        t = token.rstrip("m") if token.endswith("m") and not token.endswith("maj") else token
        return (tx.PC[t[0].upper()] + {"": 0, "#": 1, "b": -1}.get(t[1:2], 0)) % 12

    semis = (pc(target) - pc(base_key)) % 12 if base_key and target else 0
    semis = semis - 12 if semis > 5 else semis
    player = dict(prov.get("player") or {})
    shown = {**state, "kc_semis": semis}
    if concert_view:      # Written Key Charts off: the same realization shown at concert pitch (the sounding key is unchanged)
        shown = {**shown, "view": [0, 0], "view_name": "concert pitch"}
    scores, _notes = ops.realize(ops.origin_of(exd), shown, player)
    sc = scores[0][1]
    title = _clean(prov.get("title")) or "Imported melody"
    abc = to_abc(sc, title=title, bpm=int(exd.get("tempo_bpm") or 96))
    # the page's chord symbols are written for its instrument; the concert chords are those moved back by the page's own offset
    letters, semis_page = tx.file_offset(sc)
    concert_chords = [tx._harmony_shift(str(h["text"]), -letters, -semis_page) for h in sc.harmonies]
    return {"abc": abc, "concert_key": target, "semitones": semis, "octave_shift": 0, "written_events": written_events(sc),
            "concert_events": [], "chords_concert": concert_chords, "chords_written": [h["text"] for h in sc.harmonies],
            "section": _clean(plan.get("section"))}


def score_of(exd: Mapping[str, Any]) -> ImportedScore:
    return ImportedScore.from_dict(dict((exd.get("provenance") or {}).get("score") or {}))


def render_sections(exd: Mapping[str, Any]) -> list[str]:
    """The staff (or one per key of a key set), always regenerated from the stored score(s) at the exercise's working tempo."""
    from music_coach_ami.imported_ops import abc_sections

    prov = exd.get("provenance") or {}
    title = _clean(prov.get("title")) or "Imported melody"
    scores = [(s["label"], ImportedScore.from_dict(s["score"])) for s in prov.get("set") or []] or [("", score_of(exd))]
    return abc_sections(scores, title, bpm=int(exd.get("tempo_bpm") or 0) or None)


def render(exd: Mapping[str, Any]) -> str:
    return render_sections(exd)[0]


# --------------------------------------------------------------------------------------------------------------- explain
def facts(exd: Mapping[str, Any]) -> dict[str, Any]:
    sc = score_of(exd)
    heard = sounding_notes(sc)
    notes = [n for n in heard if not n["rest"]]
    pairs = []
    prev, rest_between = None, False
    for n in heard:
        if n["rest"]:
            rest_between = prev is not None
            continue
        if prev is not None:
            name, direction = interval_name(prev, n)
            pairs.append({"from": _note_label(prev), "to": _note_label(n), "interval": name, "direction": direction,
                          "semitones": int(n["midi"]) - int(prev["midi"]), "after_rest": rest_between})
        prev, rest_between = n, False
    lo = min(notes, key=lambda n: n["midi"])
    hi = max(notes, key=lambda n: n["midi"])
    span_name, _ = interval_name(lo, hi) if lo["midi"] != hi["midi"] else ("a single pitch", "")
    largest = max(pairs, key=lambda p: abs(p["semitones"])) if pairs else None
    return {"score": sc, "heard": heard, "notes": notes, "pairs": pairs, "low": _note_label(lo), "high": _note_label(hi),
            "span": span_name, "largest": largest, "ties": sum(1 for n in sc.notes if n.tie_start and not n.rest),
            "rests": sum(1 for n in sc.notes if n.rest)}


def _bars_text(sc: ImportedScore) -> list[str]:
    out = []
    for m in sc.measures:
        cells = []
        for n in [x for x in sc.notes if x.measure == m.index]:
            label = "rest" if n.rest else f"{n.name}{n.octave}"
            tie = " (tied →)" if n.tie_start and not n.rest else ""
            cells.append(f"{label} {duration_name(n.duration)}{tie}")
        tag = "Pickup" if m.pickup else f"Bar {m.index + (0 if sc.measures[0].pickup else 1)}"
        out.append(f"{tag}: " + ", ".join(cells))
    return out


def explain_lines(exd: Mapping[str, Any], *, focus: str = "all") -> tuple[str, list[str]]:
    f = facts(exd)
    sc: ImportedScore = f["score"]
    prov = exd.get("provenance") or {}
    title = _clean(prov.get("title")) or "Imported melody"
    head = (f"**{title}** — imported from **{_clean(prov.get('filename')) or 'your file'}**"
            + (" (with your corrections)" if prov.get("corrected") else "") + ". These are the file's notes; I didn't write them.")
    lines = [f"**Key signature:** {sc.key_label} · **Time signature:** {sc.meter} · **Bars:** {len(sc.measures)}"
             + (" (starting with a pickup)" if sc.measures and sc.measures[0].pickup else "") + f" · **Clef:** {sc.clef}",
             transposition_text(sc) + (f" Concert key: **{concert_key_of(sc)}**." if sc.sounding_shift else "")]
    if focus in ("all", "notes"):
        lines.append("**The notes, bar by bar (written pitch):**")
        lines.extend(_bars_text(sc))
    if focus in ("all", "intervals"):
        lines.append("**Intervals from note to note (tied notes count once):**")
        for p in f["pairs"]:
            d = f" {p['direction']}" if p["direction"] else ""
            lines.append(f"{p['from']} → {p['to']}: {p['interval']}{d}" + (" (after a rest)" if p["after_rest"] else ""))
        if f["largest"]:
            L = f["largest"]
            lines.append(f"Largest leap: {L['from']} → {L['to']}, a {L['interval']} {L['direction']}.".replace(" a octave", " an octave"))
    if focus in ("all", "range"):
        lines.append(f"**Range:** {f['low']} to {f['high']} ({f['span']}).")
    if focus in ("all", "harmony"):
        lines.extend(harmony_lines(sc, prov))
    if focus in ("all", "rhythm"):
        durs = sorted({n.duration for n in sc.notes if not n.rest})
        art = lambda d: ("an " if duration_name(d)[0] in "aeiou8" else "a ") + duration_name(d)
        lines.append(f"**Rhythm:** shortest note {art(durs[0])}, longest {art(durs[-1])}; "
                     f"{f['rests']} rest{'s' if f['rests'] != 1 else ''}, {f['ties']} tie{'s' if f['ties'] != 1 else ''}.")
    warns = [w["message"] for w in (prov.get("warnings") or [])]
    if warns and focus == "all":
        lines.append("**From the review of the file:** " + " ".join(warns))
    return head, lines


def prose(exd: Mapping[str, Any]) -> dict[str, Any]:
    """What an Undo / Redo shows for an imported melody version: which version it is, and its notes - from the stored score."""
    from music_coach_ami.imported_ops import describe

    prov = exd.get("provenance") or {}
    sc = score_of(exd)
    derived = _clean(prov.get("derived"))
    head = (f"**{_clean(prov.get('title')) or 'Imported melody'}** — "
            + (f"{derived} (worked out from the original you imported)." if derived else "as you imported it."))
    scores = [(s["label"], ImportedScore.from_dict(s["score"])) for s in prov.get("set") or []] or [("", sc)]
    return {"direct_answer": head, "practice_steps": describe(scores, player_context({})),
            "what_to_listen_for": []}


def harmony_lines(sc: ImportedScore, prov: Mapping[str, Any]) -> list[str]:
    """Read-only: every chord of the (adapted) melody with the notes over it and what each note is to that chord."""
    from music_coach_ami import scale_pattern_harmony as sph

    if not sc.harmonies:
        return ["**Harmony:** this version has no chord symbols - adapt it to a song (for example “adapt this lick to the ii–V–I in "
                "this song”) and I'll show how every note sits on its chord."]
    plan = ((prov.get("state") or {}).get("adapt") or {})
    first = int(plan.get("first_bar") or 1) if plan else (0 if sc.measures and sc.measures[0].pickup else 1)
    shift = sc.sounding_shift
    out = [f"**Harmony** ({'the song chart, ' + str(plan.get('song')) + '; ' if plan else 'from the file; '}"
           + ("chords and notes as written for the instrument - the chord symbols move with the notes):" if shift
              else "concert pitch):")]
    marks = sorted(((h["measure"], Fraction(h["beat"])), h["text"]) for h in sc.harmonies)
    for k, ((m, b), chord) in enumerate(marks):
        end = marks[k + 1][0] if k + 1 < len(marks) else (10 ** 6, Fraction(0))
        names = []
        for n in sc.notes:
            if n.rest or not ((m, b) <= (n.measure, n.beat) < end) or n.tie_stop:
                continue
            try:
                role = sph.chord_tone_roles(chord).get(n.midi % 12, "")    # chord and note on the same page
            except Exception:
                role = ""
            names.append(f"{n.name}{n.octave}" + (f" ({'root' if role == 'R' else role})" if role else " (passing)"))
        beat = b + 1
        out.append(f"Bar {m + first}{'' if beat == 1 else ' beat ' + (str(int(beat)) if beat.denominator == 1 else f'{float(beat):g}')}"
                   f" — {chord}: " + (", ".join(names) or "rest"))
    return out


SUPPORTED_TEXT = ("explain its notes, intervals, range, rhythm or key; transpose it (to a key, by an interval, through all twelve "
                  "keys); show it at concert pitch or for another instrument")
_EXPLAIN_RE = re.compile(r"\b(?:explain|describe|analy[sz]e|tell me about|walk me through|what|which|how|show me|list|name)\b", re.I)
_FOCUS = (("harmony", re.compile(r"\bharmon\w*|\bchords?\b|\bchanges\b", re.I)),
          ("intervals", re.compile(r"\binterval|leap|skip|step(?:s|wise)?\b", re.I)),
          ("notes", re.compile(r"\bnotes?\b|\bpitch", re.I)),
          ("range", re.compile(r"\brange|lowest|highest\b", re.I)),
          ("rhythm", re.compile(r"\brhythm|duration|rests?\b|\bties?\b", re.I)))
_REFERS = re.compile(r"\b(?:this|the|my|imported|uploaded)\s+(?:melody|line|lick|exercise|tune|file|music|notes|phrase|piece)\b|\bit\b"
                     r"|\bthese notes\b|\bimported\b", re.I)
_CHANGE = re.compile(r"\b(?:make|transpose|move|change|turn|put|rewrite|swap|harder|easier|faster|slower|another|add|remove|"
                     r"simplif\w*|vary|variation|reharmon\w*|adapt\w*|in the key of|up a|down a)\b", re.I)


def _framed_key_op(op: Mapping[str, Any], question: str, session_ref: Any, exd: Mapping[str, Any]
                   ) -> tuple[Mapping[str, Any], str, dict[str, Any]]:
    """A key request read in the player's frame (owner 2026-12-07; see ``key_request_frame``): returns the op in CONCERT terms, the
    confirmation naming both keys, and the record kept with the version. Other ops pass through unchanged."""
    if op.get("kind") != "key":
        return op, "", {}
    from music_coach_ami import imported_ops as ops
    from music_coach_ami import key_request_frame as krf

    frame = krf.frame_for(question, session_ref if isinstance(session_ref, Mapping) else {})
    state = ops.state_of(exd)
    if state.get("adapt"):
        mode = ops._song_tonic(state["adapt"])[1]
    else:
        mode = "minor" if _clean(ops._view(ops.origin_of(exd), state).key_mode) == "minor" else "major"
    concert = krf.concert_tonic(frame, op["tonic"], mode)
    player = player_context(session_ref if isinstance(session_ref, Mapping) else {})
    note = krf.confirmation(frame, concert, mode, notation_instrument=_clean(player.get("notation_instrument") or player.get("instrument")))
    record = {**frame.to_dict(), "asked": op["tonic"], "asked_mode": op.get("mode") or mode, "concert_tonic": concert, "mode": mode}
    return {**op, "tonic": concert}, note, record


def handle(question: str, session_ref: Any, ami_ctx: Mapping[str, Any] | None = None) -> Any:
    """Answer about the current imported melody, refuse changes to it in words, or None (not about it)."""
    from music_coach_ami import conversation_state as cs
    from music_coach_ami.exercise_revision import _response

    ver = cs.current_version(session_ref)
    exd = (ver or {}).get("exercise")
    if not is_imported(exd):
        return None
    q = _clean(question)
    abc = render(exd)
    from music_coach_ami import imported_ops as ops
    from music_coach_ami import imported_transform as tx

    op = ops.parse(q)
    if op is not None and op["kind"] == "tempo":
        # Playback speed, not notation: AMI's shared tempo change (the notes and rhythm on the page stay exactly as they are)
        from music_coach_ami.exercise_revision import _apply_tempo, parse_revision

        rev = parse_revision(q, has_exercise=True)
        if rev is None or rev.kind != "tempo":
            rev = parse_revision("slower" if re.search(r"slow", q, re.I) else "faster", has_exercise=True)
        if rev is not None:
            return _apply_tempo(rev, session_ref)
        op = None
    if op is not None:
        player = player_context(session_ref if isinstance(session_ref, Mapping) else {})
        try:
            chart = ops.song_chart(session_ref, ami_ctx) if op["kind"] in ("adapt", "adapt_option", "develop", "variation") else None
            op, key_note, key_record = _framed_key_op(op, q, session_ref, exd)
            state, what, notes = ops.apply(op, exd, player, chart)
            if key_record:
                state = {**state, "key_request": key_record}
                notes = [key_note + "."] + list(notes)
            if state == ops.state_of(exd) and op["kind"] != "reset":
                current = [(s["label"], ImportedScore.from_dict(s["score"])) for s in (exd.get("provenance") or {}).get("set") or []]
                return _response(f"It's already like that ({what[0].lower() + what[1:]}), so nothing changed.",
                                 ops.describe(current or [("", score_of(exd))], player), abc=abc, sections=render_sections(exd),
                                 diag={"exercise_revision_kind": "imported_transform", "imported_op": op["kind"], "unchanged": True})
            new, scores, more = derive(exd, state, session_ref, what=what, kind=op["kind"])
        except tx.Untransposable as exc:
            return _response(f"I can't do that exactly: {exc}.", ["Your melody is unchanged."], abc=abc, sections=render_sections(exd),
                             next_action="Try another key or instrument, or ask me to explain the melody.",
                             diag={"exercise_revision_kind": "imported_transform", "exercise_revision_failed": True,
                                   "exercise_revision_failure_reason": "untransposable", "utterance": q})
        sections = render_sections(new)
        cs.push_version(session_ref, new, tempo_bpm=int(exd.get("tempo_bpm") or 96), abc=sections[0], sections=sections, label=what)
        from music_coach_ami.imported_ops import describe

        steps = list(dict.fromkeys(notes + more)) + describe(scores, player)
        kept = {"rhythm": "the notes are the same, the rhythm is new", "notes": "the rhythm is the same, the notes are new",
                "reset": "nothing of yours was lost - every version stays in the history",
                "develop": "the idea's own rhythm is kept in every piece; the phrase is longer and every note fits the chords at its beat",
                "variation": "the same chords and bars; the pieces of the idea are varied",
                "direction": "the rhythm is the same, the notes run the other way"}.get(
            op["kind"], "durations, rests, ties and bar lines are unchanged")
        diag_extra = {"generated_exercise": new} if (new.get("provenance") or {}).get("state", {}).get("adapt") else {}
        return _response(f"**{what}.** Worked out from the melody you imported — {kept}.",
                         steps, abc=sections[0], sections=sections, next_action="Ask me to explain it, or Undo to go back.",
                         diag={"exercise_revision_kind": "imported_transform", "imported_op": op["kind"],
                               "generated_exercise_id": str(new.get("id") or ""), **diag_extra})
    if _EXPLAIN_RE.search(q) and (_REFERS.search(q) or any(r.search(q) for _k, r in _FOCUS)):
        focus = next((k for k, r in _FOCUS if r.search(q)), "all")
        head, lines = explain_lines(exd, focus=focus)
        derived = _clean((exd.get("provenance") or {}).get("derived"))
        if derived:
            lines.insert(0, f"**This version:** {derived}, worked out from the original you imported (which is unchanged).")
        return _response(head, lines, abc=abc, sections=render_sections(exd), next_action=f"Ask me to {SUPPORTED_TEXT}.",
                         diag={"exercise_revision_kind": "imported_explain", "imported_focus": focus,
                               "generated_exercise_id": str(exd.get("id") or "")})
    if _CHANGE.search(q) and (_REFERS.search(q) or not re.search(r"\b(?:give|write|show|generate|create)\s+me\b", q, re.I)):
        return _response(
            "Changing an imported melody isn't available yet, so it is exactly as you imported it.",
            [f"What I can do with it now: {SUPPORTED_TEXT}.",
             "Adapting imported melodies to other keys, rhythms and your song's chords is the next step."],
            abc=abc, next_action="Ask me to explain its intervals.",
            diag={"exercise_revision_kind": "imported_melody", "exercise_revision_failed": True,
                  "exercise_revision_failure_reason": "imported_melody_changes_not_supported", "utterance": q})
    return None
