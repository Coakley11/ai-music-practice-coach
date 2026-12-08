"""Up to three suggested next questions after each AMI answer, each one a phrase AMI actually executes.

Three complementary directions, at most one each:

* ``modify``   - change the exercise that was just generated (rhythm, direction, difficulty, tempo, the plan).
* ``explore``  - a related idea (the same key in thirds, another interval, a read-only explanation of the notes).
* ``continue`` - the musician's next step (the next key in the sequence they are walking, the next chord of the
                 chart, the whole exercise through all keys).

Everything here is deterministic and local: no model call, no network. A suggestion is only produced from a template
whose exact wording is pinned by ``tests/test_ami_followup_suggestions.py``, which submits every generated suggestion
through the real pipeline and requires a routed, non-refused answer. Fewer than three is fine - nothing is invented
to fill a slot.

Suggestions are attached to the answer they belong to (the insight payload), together with a signature of the context
they were built for. If the musician changes song, instrument or level, or the working exercise is replaced, the
suggestions that depended on it are withheld when the card is drawn again rather than offered stale.

Click-to-submit reuses the ordinary submit path: a click only queues the exact text (``queue_question``); the Music
Coach entry that renders next pops it (``pop_queued_question``) and sends it through ``_execute_coach_question_submit``
exactly as if it had been typed. The queue lives under the ``_ami_conv_`` prefix, so an account or workspace change
purges it with the rest of the conversation (``session_scope``).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, MutableMapping
from typing import Any

FOLLOWUPS_KEY = "followup_suggestions"
SIGNATURE_KEY = "followup_signature"
QUEUE_KEY = "_ami_conv_followup_queue"
CLICKED_KEY = "_ami_conv_followup_clicked"
MAX_SUGGESTIONS = 3
MAX_CHARS = 64

MODIFY, EXPLORE, CONTINUE = "modify", "explore", "continue"
KIND_ORDER = (MODIFY, EXPLORE, CONTINUE)
NEEDS_WORKING, NEEDS_SONG, NEEDS_INSTRUMENT = "working", "song", "instrument"

_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_LETTERS = "CDEFGAB"
# Conventional key names (major / minor) for each pitch class: what a musician would type.
_MAJOR_NAME = ("C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
_MINOR_NAME = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "G#", "A", "Bb", "B")
_FLAT_NAME = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
_SHARP_NAME = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
_MAJOR_STEPS = (0, 2, 4, 5, 7, 9, 11)

_INTERVALS = ("thirds", "fourths", "sixths")
# Case matters for the tonic: in "Give me a B major scale" the article "a" is not a tonic and "B" is not a flat sign.
# Lowercase tonics are accepted only where no article can be mistaken for one (c-g).
_KEYED_REQUEST = re.compile(
    r"(?i:\b(?:give|show|write|make)\s+me\b).*?\b([A-G]|[c-g])(#|b|♯|♭|(?i:\s*-?\s*(?:sharp|flat)))?\s*(?i:(major|minor))\b"
)
_KIND_WORD = re.compile(r"\b(scale|arpeggio|thirds|fourths|sixths)\b", re.I)


# ---------------------------------------------------------------- pitch helpers


def pitch_class(name: str) -> int | None:
    text = str(name or "").strip()
    if not text or text[0].upper() not in _PC:
        return None
    pc = _PC[text[0].upper()]
    for ch in text[1:3]:
        if ch in "#♯":
            pc += 1
        elif ch in "b♭":
            pc -= 1
        else:
            break
    return pc % 12


def split_key(key: str) -> tuple[str, str]:
    """``"Cm"`` -> ``("C", "minor")``, ``"Bb"`` -> ``("Bb", "major")``, ``"F# minor"`` -> ``("F#", "minor")``."""
    text = str(key or "").strip()
    m = re.match(r"^([A-Ga-g](?:#|b|♯|♭)?)\s*(m(?!aj)|min(?:or)?|maj(?:or)?)?\b", text)
    if not m:
        return "", ""
    tonic = m.group(1)[0].upper() + m.group(1)[1:].replace("♯", "#").replace("♭", "b")
    quality = "minor" if (m.group(2) or "").lower().startswith("m") and not (m.group(2) or "").lower().startswith("maj") else "major"
    return tonic, quality


def key_name(pc: int, quality: str, *, prefer: str = "") -> str:
    pc %= 12
    if prefer == "flat":
        return _FLAT_NAME[pc]
    if prefer == "sharp":
        return _SHARP_NAME[pc]
    return (_MINOR_NAME if quality == "minor" else _MAJOR_NAME)[pc]


def _article(word: str) -> str:
    return "an" if word[:1].upper() in "AEF" else "a"


def _parse_keyed(question: str) -> tuple[int, str, str, str] | None:
    """``(pc, quality, kind, tonic_text)`` for a keyed exercise request like "Give me an E major scale"."""
    m = _KEYED_REQUEST.search(str(question or ""))
    if not m:
        return None
    acc = re.sub(r"[\s-]", "", (m.group(2) or "").lower())
    tonic = m.group(1).upper() + ("#" if acc in ("#", "sharp", "♯") else "b" if acc in ("b", "flat", "♭") else "")
    pc = pitch_class(tonic)
    kinds = _KIND_WORD.findall(str(question))
    kind = kinds[-1].lower() if kinds else ""
    if pc is None or not kind:
        return None
    return pc, m.group(3).lower(), kind, tonic


def detect_key_sequence(questions: list[str]) -> dict[str, Any] | None:
    """The key walk the musician is on, from their most recent keyed requests of one kind (newest last).

    Recognised, in this order: a walk up the major scale of the first key (C, D, E -> F), chromatic steps (C, Db, D),
    the circle of fourths (C, F, Bb), the circle of fifths (C, G, D), and any other constant step seen three times.
    Returns ``{"next_pc", "quality", "kind", "pattern", "prefer"}`` or ``None``.
    """
    run: list[tuple[int, str, str, str]] = []
    for q in reversed(questions):
        parsed = _parse_keyed(q)
        if parsed is None:
            break
        if run and (parsed[1], parsed[2]) != (run[0][1], run[0][2]):
            break
        run.insert(0, parsed)
    if len(run) < 2:
        return None
    pcs = [r[0] for r in run]
    quality, kind = run[-1][1], run[-1][2]
    steps = [(b - a) % 12 for a, b in zip(pcs, pcs[1:])]
    if any(s == 0 for s in steps):
        return None
    first = pcs[0]
    scale = [(first + s) % 12 for s in _MAJOR_STEPS]
    letters = [r[3][0] for r in run]
    if all(p in scale for p in pcs) and all(
        (_LETTERS.index(b) - _LETTERS.index(a)) % 7 == 1 for a, b in zip(letters, letters[1:])
    ):
        idx = scale.index(pcs[-1])
        nxt = scale[(idx + 1) % 7]
        nxt_letter = _LETTERS[(_LETTERS.index(letters[-1]) + 1) % 7]
        diff = (nxt - _PC[nxt_letter]) % 12
        name = nxt_letter + {0: "", 1: "#", 11: "b"}.get(diff, "")
        if diff in (0, 1, 11):
            return {"next_pc": nxt, "next_name": name, "quality": quality, "kind": kind, "pattern": "diatonic"}
    if len(set(steps)) != 1:
        return None
    step = steps[0]
    named = {1: ("chromatic", ""), 11: ("chromatic down", ""), 5: ("circle of fourths", "flat"), 7: ("circle of fifths", "sharp")}
    if step in named or len(run) >= 3:
        pattern, prefer = named.get(step, ("constant step", ""))
        nxt = (pcs[-1] + step) % 12
        return {"next_pc": nxt, "next_name": key_name(nxt, quality, prefer=prefer), "quality": quality, "kind": kind, "pattern": pattern}
    return None


# ---------------------------------------------------------------- context


def context_signature(session: Any) -> dict[str, str]:
    """What the suggestions were built for: song, instrument and level, read the same way at build and draw time."""
    get = session.get if isinstance(session, Mapping) else (lambda *_: "")
    instrument = str(get("instrument") or "").strip()
    try:  # "Tenor Saxophone", not just "Saxophone": an alto -> tenor switch changes every written note
        from practice_setup_globals import get_active_instrument_display_name

        instrument = str(get_active_instrument_display_name(session) or instrument).strip() if isinstance(session, Mapping) else instrument
    except Exception:
        pass
    return {
        "song": str(get("active_catalog_pick_key") or "").strip(),
        "instrument": instrument,
        "level": str(get("level") or "").strip(),
        "working": _working_token(session),
    }


def _working_token(session: Any) -> str:
    """Identity of the object a ``modify`` suggestion would change: the stored plan, or the conversation version."""
    if not isinstance(session, Mapping):
        return ""
    try:
        from music_coach_ami import warmup_plan as wp

        plan = wp.current(session)
        if isinstance(plan, dict) and plan.get("id"):
            return f"plan:{plan['id']}"
    except Exception:
        pass
    try:
        from music_coach_ami import conversation_state as conv

        ver = conv.current_version(session)
        if ver:
            return f"ex:{ver['exercise'].get('id')}"
    except Exception:
        pass
    return ""


def _recent_questions(session: Any) -> list[str]:
    try:
        from music_coach_ami import conversation_state as conv

        return [str(t.get("q") or "") for t in conv.history(session).get("turns", [])]
    except Exception:
        return []


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9#]+", " ", str(text or "").lower()).strip()


def _chart_chords(ctx: Mapping[str, Any] | None, section: str = "") -> list[str]:
    sections = (ctx or {}).get("chart_sections") if isinstance(ctx, Mapping) else None
    if not isinstance(sections, Mapping) or not sections:
        return []
    names = list(sections.keys())
    pick = section if section in sections else names[0]
    chords = sections.get(pick) or []
    return [str(c).strip() for c in chords if str(c).strip()]


def _all_chart_chords(ctx: Mapping[str, Any] | None) -> list[str]:
    sections = (ctx or {}).get("chart_sections") if isinstance(ctx, Mapping) else None
    out: list[str] = []
    if isinstance(sections, Mapping):
        for chords in sections.values():
            out.extend(str(c).strip() for c in (chords or []) if str(c).strip())
    return out


# ---------------------------------------------------------------- facts from the answer


def _spec_of_plan(plan: Any) -> dict[str, Any]:
    return dict(plan.get("spec") or {}) if isinstance(plan, Mapping) else {}


def _answer_facts(response: Any, session: Any) -> dict[str, Any]:
    """What kind of answer this was, read from the structured diagnostics the solvers already return."""
    diag = dict(getattr(response, "diagnostics", None) or {}) if response is not None else {}
    solver = str(getattr(response, "source_solver", "") or "") if response is not None else ""
    facts: dict[str, Any] = {"solver": solver, "failed": _failed(diag, response)}

    if diag.get("warmup_failed") and str(diag.get("warmup_failure_reason") or "") in ("no_player", "no_warmup", "too_long"):
        # The request itself could not be served (e.g. a voice warmup): chips about some OTHER stored warmup would mislead.
        facts["family"] = "text"
        return facts
    plan = diag.get("single_exercise_plan")
    if not isinstance(plan, Mapping) and (diag.get("single_exercise") or diag.get("warmup")):
        plan = _stored_plan(session)
    if diag.get("warmup") or diag.get("warmup_plan_id"):
        stored = _stored_plan(session)
        if isinstance(stored, Mapping) and not _spec_of_plan(stored).get("single"):
            spec = _spec_of_plan(stored)
            song_built = bool(spec.get("song") or spec.get("single_song"))
            facts.update(family="song_plan" if song_built else "warmup", plan=stored, spec=spec, view=diag.get("warmup_view") or {})
            return facts
    spec = _spec_of_plan(plan)
    if spec.get("single"):
        facts.update(plan=plan, spec=spec)
        if spec.get("adaptive_cell"):
            facts["family"] = "lick"
        elif isinstance(spec.get("sax"), Mapping) and spec["sax"].get("recipe") == "intervals":
            facts["family"] = "interval"
        elif spec.get("family") in ("scale", "arpeggio") and not spec.get("buster"):
            facts["family"] = spec["family"]
        else:
            facts["family"] = "single_other"
        return facts

    ex = diag.get("generated_exercise")
    if not isinstance(ex, Mapping) and solver in ("ExerciseRevision", "NoteNameDisplay"):
        try:
            from music_coach_ami import conversation_state as conv

            ver = conv.current_version(session)
            ex = ver["exercise"] if ver else None
        except Exception:
            ex = None
    if isinstance(ex, Mapping) and ex.get("engine_detail") == "song_improvisation":
        facts.update(family="song_improv_ex", exercise=dict(ex))      # Stage B: a stored, revisable song improvisation
        return facts
    if isinstance(ex, Mapping) and isinstance(ex.get("intent"), Mapping):
        facts.update(family="chord_idea", exercise=ex, intent=dict(ex["intent"]))
        return facts
    if diag.get("theory_concept") and isinstance(diag.get("theory_followups"), list):
        facts.update(family="theory", followups=list(diag["theory_followups"]))
        return facts
    if diag.get("song_exercise_menu"):
        facts.update(family="song_menu", song=str(diag.get("song") or ""), first_chord=str(diag.get("first_chord") or ""))
        return facts
    if diag.get("musical_object") == "improvisation":
        facts.update(family="song_improv", section=str(diag.get("display_song_section") or ""))
        return facts
    if response is None:
        facts["family"] = "text"
        return facts
    if diag.get("fingering_instruction") or "Fingering" in solver:
        facts["family"] = "fingering"
        return facts
    facts["family"] = "text"
    return facts


def _failed(diag: Mapping[str, Any], response: Any) -> bool:
    if response is None:
        return True
    if any(str(k).endswith("_failed") and diag.get(k) for k in diag):
        return True
    return False


def _stored_plan(session: Any) -> dict[str, Any] | None:
    try:
        from music_coach_ami import warmup_plan as wp

        plan = wp.current(session)
        return plan if isinstance(plan, dict) else None
    except Exception:
        return None


# ---------------------------------------------------------------- candidates per family


def _cand(text: str, kind: str, *needs: str) -> dict[str, Any]:
    return {"text": text, "kind": kind, "needs": sorted(set(needs))}


def _finer_rhythm(current: str, level: str) -> str:
    unit = current or {"Beginner": "quarter", "Intermediate": "eighth", "Advanced": "sixteenth"}.get(level, "eighth")
    return {"quarter": "eighth", "eighth": "sixteenth"}.get(unit, "")


def _next_key_default(pc: int, quality: str) -> tuple[int, str]:
    """No walk detected: the next key around the circle of fourths, the usual jazz practice order."""
    nxt = (pc + 5) % 12
    return nxt, key_name(nxt, quality, prefer="flat" if quality == "major" else "")


def _scale_cands(facts: dict[str, Any], recent: list[str]) -> list[dict[str, Any]]:
    spec = facts["spec"]
    tonic, quality = split_key(str(spec.get("concert_key") or ""))
    if not tonic:
        return []
    if str(spec.get("quality") or "") in ("minor", "m7"):
        quality = "minor"
    family = facts["family"]
    level = str(spec.get("level") or "")
    out: list[dict[str, Any]] = []
    finer = _finer_rhythm(str(spec.get("rhythm") or ""), level)
    if finer:
        out.append(_cand(f"Use {finer} notes", MODIFY, NEEDS_WORKING))
    direction = str(spec.get("direction") or "ascending")
    if direction == "ascending":
        out.append(_cand("Make it descending", MODIFY, NEEDS_WORKING))
    elif direction == "descending":
        out.append(_cand("Make it ascending and descending", MODIFY, NEEDS_WORKING))
    if level != "Advanced" and family == "scale" and quality == "major":
        out.append(_cand("Make it harder", MODIFY, NEEDS_WORKING))
    out.append(_cand("Make it slower", MODIFY, NEEDS_WORKING))
    if family == "scale":
        if quality == "major":
            out.append(_cand(f"Give me ascending thirds in {tonic} major", EXPLORE, NEEDS_INSTRUMENT))
        out.append(_cand(f"Give me {_article(tonic)} {tonic} {quality} arpeggio", EXPLORE, NEEDS_INSTRUMENT))
    else:
        out.append(_cand(f"Give me {_article(tonic)} {tonic} {quality} scale", EXPLORE, NEEDS_INSTRUMENT))
    out.append(_cand("Explain the notes in this exercise", EXPLORE, NEEDS_WORKING))
    noun = "scale" if family == "scale" else "arpeggio"
    seq = detect_key_sequence(recent)
    if seq and seq["kind"] == noun and seq["quality"] == quality:
        name = seq["next_name"]
    else:
        _, name = _next_key_default(pitch_class(tonic) or 0, quality)
    out.append(_cand(f"Give me {_article(name)} {name} {quality} {noun}", CONTINUE, NEEDS_INSTRUMENT))
    return out


def _interval_cands(facts: dict[str, Any], recent: list[str]) -> list[dict[str, Any]]:
    spec = facts["spec"]
    sax = dict(spec.get("sax") or {})
    tonic, quality = split_key(str(spec.get("concert_key") or ""))
    interval = str(sax.get("interval") or "")
    if not tonic or interval not in _INTERVALS:
        return []
    direction = str(sax.get("direction") or "ascending")
    level = str(spec.get("level") or "")
    out: list[dict[str, Any]] = []
    other_dir = "descending" if direction == "ascending" else "ascending"
    out.append(_cand(f"Make the {interval} {other_dir}", MODIFY, NEEDS_WORKING))
    if str(sax.get("rhythm") or "") != "sixteenth":
        out.append(_cand("Use sixteenth notes", MODIFY, NEEDS_WORKING))
    out.append(_cand("Make it harder" if level != "Advanced" else "Make it easier", MODIFY, NEEDS_WORKING))
    for other in _INTERVALS:
        if other != interval:
            out.append(_cand(f"Change the intervals to {other}", EXPLORE, NEEDS_WORKING))
            break
    seq = detect_key_sequence(recent)
    if seq and seq["kind"] == interval and seq["quality"] == quality:
        name = seq["next_name"]
    else:
        nxt = ((pitch_class(tonic) or 0) + 2) % 12
        name = key_name(nxt, quality)
    out.append(_cand(f"Give me {direction} {interval} in {name} {quality}", CONTINUE, NEEDS_INSTRUMENT))
    return out


def _lick_cands(facts: dict[str, Any], recent: list[str]) -> list[dict[str, Any]]:
    spec = facts["spec"]
    tonic, _ = split_key(str(spec.get("concert_key") or ""))
    out: list[dict[str, Any]] = []
    if str(spec.get("rhythm") or "eighth") == "eighth":
        out.append(_cand("Use sixteenth notes", MODIFY, NEEDS_WORKING))
    if str(spec.get("direction") or "ascending") == "ascending":
        out.append(_cand("Make it descending", MODIFY, NEEDS_WORKING))
    count = int(spec.get("count") or 0)
    out.append(_cand("Give me a six-note bebop lick" if count != 6 else "Give me a four-note jazz lick", EXPLORE, NEEDS_INSTRUMENT))
    out.append(_cand("Explain the notes in this exercise", EXPLORE, NEEDS_WORKING))
    if str(spec.get("step") or "single") == "single":
        out.append(_cand("Take it through all twelve keys", CONTINUE, NEEDS_WORKING))
    if tonic:
        nxt, name = _next_key_default(pitch_class(tonic) or 0, "major")
        out.append(_cand(f"Move it through {name} major", CONTINUE, NEEDS_WORKING))
    return out


_VOCAB_PHRASE = {"guide_tones": "a guide tone line"}


def _chord_idea_cands(facts: dict[str, Any], ctx: Mapping[str, Any] | None, recent: list[str]) -> list[dict[str, Any]]:
    intent = facts["intent"]
    ex = facts["exercise"]
    level = str(ex.get("level") or intent.get("level_override") or (ctx or {}).get("level") or "")
    # An exercise built for a song is refused once the song changes (exercise_revision.stale_song_response), so its
    # revision chips depend on the song too (browser 2026-12-01: two dead chips survived a Say -> Blue Bossa switch).
    song_built = bool(str((ex.get("context") or {}).get("song_title") or "").strip())
    w = (NEEDS_WORKING, NEEDS_SONG) if song_built else (NEEDS_WORKING,)
    out: list[dict[str, Any]] = [
        _cand("Make it easier" if level == "Advanced" else "Make it harder", MODIFY, *w),
        _cand("Give me a different rhythm", MODIFY, *w),
        _cand("Move it up", MODIFY, *w),
        _cand("Explain the notes in this exercise", EXPLORE, *w),
    ]
    phrase = _VOCAB_PHRASE.get(str(intent.get("vocabulary") or ""))
    chord = str(intent.get("explicit_chord") or intent.get("target_chord") or "").strip()
    chart = _all_chart_chords(ctx)
    if phrase and chord and chord in chart:
        idx = chart.index(chord)
        nxt = next((c for c in chart[idx + 1:] + chart[:idx] if c != chord), "")
        if nxt:
            out.append(_cand(f"Give me {phrase} over {nxt}", CONTINUE, NEEDS_SONG, NEEDS_INSTRUMENT))
    return out


_IMPROV_CHIPS = {
    "sixteenths": ("Use more sixteenth notes", MODIFY),
    "new_notes": ("Keep the rhythm but change the notes", MODIFY),
    "descending": ("Make it descending", MODIFY),
    "start_third": ("Start each phrase on the third", CONTINUE),
    "chromatic": ("Add chromatic approach notes", MODIFY),
    "easier": ("Make it easier", MODIFY),
}


def _song_improv_cands(facts: dict[str, Any]) -> list[dict[str, Any]]:
    """Only the operations that would actually change THIS stored line (each is tried first), plus the read-only explanation."""
    try:
        from music_coach_ami.exercise_model import GeneratedExercise
        from music_coach_ami.exercise_song_improv import applicable_ops

        ops = applicable_ops(GeneratedExercise.from_dict(dict(facts.get("exercise") or {})))
    except Exception:
        return []
    out = [_cand(_IMPROV_CHIPS[op][0], _IMPROV_CHIPS[op][1], NEEDS_WORKING, NEEDS_SONG) for op in _IMPROV_CHIPS if op in ops]
    out.append(_cand("Explain why these notes fit the chords", EXPLORE, NEEDS_WORKING, NEEDS_SONG))
    return out


def _warmup_cands(facts: dict[str, Any], ctx: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    plan = facts.get("plan") or {}
    spec = facts.get("spec") or {}
    items = list(plan.get("items") or [])
    families = {str(i.get("family") or "") for i in items}
    level = str(plan.get("level") or spec.get("level") or "")
    minutes = float(plan.get("minutes") or spec.get("minutes") or 0)
    out: list[dict[str, Any]] = []
    if spec.get("single_song") or not items:
        return out
    view = facts.get("view") if isinstance(facts.get("view"), Mapping) else {}
    if view.get("mode") == "item":
        focus = int(view.get("index") or 0) + 1          # the exercise the musician is looking at
        other = focus
    else:
        # Not the long tones: the first exercise with notes to speed up, and a different one to explain.
        playable = [i + 1 for i, it in enumerate(items) if it.get("family") != "long_tones"] or [1]
        focus = playable[min(1, len(playable) - 1)]
        other = next((i for i in range(1, len(items) + 1) if i != focus), focus)
    if level != "Advanced":
        out.append(_cand(f"Make exercise {focus} harder", MODIFY, NEEDS_WORKING))
    else:
        out.append(_cand(f"Make exercise {focus} slower", MODIFY, NEEDS_WORKING))
    out.append(_cand("Make it advanced" if level != "Advanced" else "Make it easier", MODIFY, NEEDS_WORKING))
    if "long_tones" in families and len(items) > 2:
        out.append(_cand("Remove the long tones", MODIFY, NEEDS_WORKING))
    if minutes > 6:
        out.append(_cand("Make it shorter", MODIFY, NEEDS_WORKING))
    out.append(_cand(f"What does exercise {other} develop?", EXPLORE, NEEDS_WORKING))
    out.append(_cand("Explain the notes", EXPLORE, NEEDS_WORKING))
    title = str(((ctx or {}).get("active_song") or {}).get("title") or "") if isinstance(ctx, Mapping) else ""
    if title and _chart_chords(ctx) and not plan.get("song_aware") and not spec.get("song"):
        out.append(_cand("Give me guide tones through the changes", CONTINUE, NEEDS_SONG))
    if "articulation" not in families:
        out.append(_cand("Add more articulation work", CONTINUE, NEEDS_WORKING))
    return out


def _song_plan_cands(facts: dict[str, Any]) -> list[dict[str, Any]]:
    """Every suggestion for a song-built plan depends on that song: withheld once the active song changes (browser 12-01)."""
    out = _song_plan_cands_raw(facts)
    for c in out:
        c["needs"] = sorted(set(c["needs"]) | {NEEDS_SONG})
    return out


def _song_plan_cands_raw(facts: dict[str, Any]) -> list[dict[str, Any]]:
    """A warmup or single exercise built from the song's own chart (guide tones, chord-tone permutations, bebop lines).

    Only phrasings the song engine executes are used; plan-wide changes ("make it advanced") are not offered for a
    jazz plan because that engine asks which exercise is meant.
    """
    plan = facts.get("plan") or {}
    items = list(plan.get("items") or [])
    if not items:
        return []
    fams = {str(i.get("family") or "") for i in items}
    titles = " ".join(str(i.get("title") or "") for i in items).lower()
    jazz = any(i.get("sax_snapshot") for i in items) or "jazz" in titles
    level = str(plan.get("level") or (facts.get("spec") or {}).get("level") or "")
    out: list[dict[str, Any]] = []
    if len(items) == 1:
        if jazz:   # the jazz engine owns rhythm rewrites; a bass song exercise does not (caught by the executability test)
            out.append(_cand("Keep the notes but alter the rhythm", MODIFY, NEEDS_WORKING))
        out.append(_cand("Make it slower", MODIFY, NEEDS_WORKING))
        out.append(_cand("Explain why those notes work", EXPLORE, NEEDS_WORKING))
        if "chord_tones" in fams and "third" not in titles:
            out.append(_cand("Start each arpeggio on the third", CONTINUE, NEEDS_WORKING))
        if jazz and not re.search(r"bebop|enclosure", titles):
            out.append(_cand("Make the exercise more bebop-oriented", CONTINUE, NEEDS_WORKING))
        if "guide_tones" not in fams:
            out.append(_cand("Give me guide tones through the changes", CONTINUE, NEEDS_SONG, NEEDS_INSTRUMENT))
        return out
    focus = 2 if len(items) >= 2 else 1
    if jazz:
        out.append(_cand(f"Make exercise {focus} harder", MODIFY, NEEDS_WORKING))
        out.append(_cand("What does exercise 1 develop?", EXPLORE, NEEDS_WORKING))
        if "guide_tones" not in fams:
            out.append(_cand("Give me guide tones through the changes", CONTINUE, NEEDS_SONG, NEEDS_INSTRUMENT))
        return out
    out.append(_cand("Make the movement smoother", MODIFY, NEEDS_WORKING))
    out.append(_cand(f"Make exercise {focus} slower", MODIFY, NEEDS_WORKING))
    out.append(_cand("Explain why those notes work", EXPLORE, NEEDS_WORKING))
    if level != "Advanced":
        out.append(_cand("Make it advanced", CONTINUE, NEEDS_WORKING))
    return out


def _song_menu_cands(facts: dict[str, Any], session: Any) -> list[dict[str, Any]]:
    """The options the song menu names, as exact requests. The arpeggio permutation engine is saxophone-only."""
    out: list[dict[str, Any]] = []
    if "sax" in context_signature(session)["instrument"].lower() and facts.get("song"):
        out.append(_cand(f"Give me an advanced arpeggio permutation over {facts['song']}", MODIFY, NEEDS_SONG, NEEDS_INSTRUMENT))
    if facts.get("first_chord"):
        out.append(_cand(f"Give me a guide tone line over {facts['first_chord']}", EXPLORE, NEEDS_SONG, NEEDS_INSTRUMENT))
    out.append(_cand("Give me guide tones through the changes", CONTINUE, NEEDS_SONG, NEEDS_INSTRUMENT))
    return out


def _song_cands(ctx: Mapping[str, Any] | None, section: str = "") -> list[dict[str, Any]]:
    chords = _chart_chords(ctx, section)
    title = str(((ctx or {}).get("active_song") or {}).get("title") or "") if isinstance(ctx, Mapping) else ""
    if not chords or not title:
        return []
    return [
        _cand(f"Give me a guide tone line over {chords[0]}", EXPLORE, NEEDS_SONG, NEEDS_INSTRUMENT),
        _cand("Give me guide tones through the changes", CONTINUE, NEEDS_SONG, NEEDS_INSTRUMENT),
    ]


# ---------------------------------------------------------------- public API


def song_context_from_request(req: Any) -> dict[str, Any]:
    """The song facts a suggestion may name, from the router's own chart snapshot.

    Only a VERIFIED chart is used, and its sections are the snapshot's - already transposed to the Practice Key and
    split-bar aware - so a suggested "guide tone line over Fm7" names a chord the musician actually sees.
    """
    ctx = getattr(req, "context", None)
    extra = getattr(ctx, "extra", None) or {}
    snap = extra.get("chart_snapshot") if isinstance(extra, Mapping) else None
    out: dict[str, Any] = {"level": str(getattr(ctx, "level", "") or "")}
    title = str(getattr(ctx, "active_song_title", "") or "")
    if isinstance(snap, Mapping) and snap.get("chart_verified") and isinstance(snap.get("chart_sections"), Mapping):
        sections = {str(k): [str(c) for c in (v or []) if str(c).strip()] for k, v in snap["chart_sections"].items()}
        sections = {k: v for k, v in sections.items() if v}
        if sections:
            out["chart_sections"] = sections
            out["active_section"] = str(snap.get("active_section") or "")
            title = title or str(snap.get("chart_title") or "")
    if title:
        out["active_song"] = {"title": title}
    return out


def build_suggestions(
    question: str,
    response: Any,
    session: Any,
    ami_ctx: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Up to three ``{"text", "kind", "needs"}`` suggestions for the answer just produced, one per direction."""
    try:
        facts = _answer_facts(response, session)
    except Exception:
        return []
    recent = _recent_questions(session)
    if not recent or _norm(recent[-1]) != _norm(question):
        recent = [*recent, str(question or "")]
    family = facts.get("family")
    cands: list[dict[str, Any]] = []
    if family in ("scale", "arpeggio"):
        cands = _scale_cands(facts, recent)
    elif family == "interval":
        cands = _interval_cands(facts, recent)
    elif family == "lick":
        cands = _lick_cands(facts, recent)
    elif family == "song_improv_ex":
        cands = _song_improv_cands(facts)
    elif family == "chord_idea":
        cands = _chord_idea_cands(facts, ami_ctx, recent)
    elif family == "warmup":
        cands = _warmup_cands(facts, ami_ctx)
    elif family == "song_plan":
        cands = _song_plan_cands(facts)
    elif family == "song_menu":
        cands = _song_menu_cands(facts, session)
    elif family == "theory":   # other concept questions - answered by the same verified explainer
        cands = [_cand(str(f.get("text") or ""), str(f.get("kind") or EXPLORE)) for f in facts.get("followups") or []
                 if f.get("text") and f.get("kind") in KIND_ORDER]
    elif family == "song_improv":
        cands = _song_cands(ami_ctx, str(facts.get("section") or ""))
    elif family == "text" and response is not None and not facts.get("failed"):
        cands = _song_cands(ami_ctx)
    asked = {_norm(q) for q in recent}
    chosen: list[dict[str, Any]] = []
    for kind in KIND_ORDER:
        for cand in cands:
            if cand["kind"] != kind or _norm(cand["text"]) in asked or len(cand["text"]) > MAX_CHARS:
                continue
            if any(_norm(cand["text"]) == _norm(c["text"]) for c in chosen):
                continue
            chosen.append(cand)
            break
    return chosen[:MAX_SUGGESTIONS]


def attach_to_insight(insight: MutableMapping[str, Any], *, question: str, response: Any, session: Any, ami_ctx: Mapping[str, Any] | None = None) -> None:
    """Store the suggestions on the answer they belong to, with the context they were built for."""
    suggestions = build_suggestions(question, response, session, ami_ctx)
    insight[FOLLOWUPS_KEY] = suggestions
    insight[SIGNATURE_KEY] = context_signature(session)


def usable_suggestions(insight: Mapping[str, Any], session: Any) -> list[dict[str, Any]]:
    """The stored suggestions that still apply now: drop the ones whose song, instrument or working exercise changed."""
    stored = insight.get(FOLLOWUPS_KEY) if isinstance(insight, Mapping) else None
    if not isinstance(stored, list) or not stored:
        return []
    then = insight.get(SIGNATURE_KEY) if isinstance(insight.get(SIGNATURE_KEY), Mapping) else {}
    now = context_signature(session)
    drift = {
        NEEDS_SONG: then.get("song") != now["song"],
        NEEDS_INSTRUMENT: then.get("instrument") != now["instrument"] or then.get("level") != now["level"],
        NEEDS_WORKING: then.get("working") != now["working"] or then.get("instrument") != now["instrument"],
    }
    out = []
    for s in stored:
        if not isinstance(s, Mapping) or not str(s.get("text") or "").strip():
            continue
        if any(drift.get(n) for n in (s.get("needs") or [])):
            continue
        out.append(dict(s))
    return out[:MAX_SUGGESTIONS]


def queue_question(session: MutableMapping[str, Any], text: str, insight_id: str) -> bool:
    """Click handler: queue the exact suggestion once per answer. A second click on the same card is ignored."""
    text = str(text or "").strip()
    if not text or not isinstance(session, MutableMapping):
        return False
    if session.get(CLICKED_KEY) == insight_id or session.get(QUEUE_KEY):
        return False
    try:
        from music_coach_ami.session_scope import ensure_owner, stamp

        ensure_owner(session)
        session[QUEUE_KEY] = stamp({"q": text, "insight_id": insight_id, "turns_at_queue": _turn_count(session)}, session)
    except Exception:
        return False
    session[CLICKED_KEY] = insight_id
    return True


MAX_SEND_ATTEMPTS = 2


def _turn_count(session: Any) -> int:
    try:
        from music_coach_ami import conversation_state as conv

        return len(conv.history(session).get("turns") or [])
    except Exception:
        return 0


def _pipeline_already_answered(session: Any, held: Mapping[str, Any]) -> bool:
    """A previous attempt got as far as AMI answering (its turn is recorded) but was interrupted before the card."""
    try:
        from music_coach_ami import conversation_state as conv

        turns = conv.history(session).get("turns") or []
        return int(held.get("attempts") or 0) >= 1 and len(turns) > int(held.get("turns_at_queue") or 0) and             turns[-1].get("q") == str(held.get("q") or "")
    except Exception:
        return False


def next_queued_send(session: Any, pending: Any) -> tuple[str, bool]:
    """(question, replay): what to send on THIS run. ``replay`` means AMI already answered it in an interrupted run -
    show that answer again (``pipeline.cached_result``) instead of running the change a second time."""
    held = session.get(QUEUE_KEY) if isinstance(session, MutableMapping) else None
    replay = isinstance(held, Mapping) and _pipeline_already_answered(session, held)
    q = next_queued_question(session, pending)
    return q, bool(q and replay)


def next_queued_question(session: Any, pending: Any) -> str:
    """The queued suggestion to send on THIS run, or ''. The queue is kept until its answer is on the card.

    Found at 390 px in the browser (2026-12-01): a second tap arrived while the first tap's submit was running; Streamlit
    interrupted that run after AMI had answered but before the answer was staged, and because the question had already
    been popped the tap was lost - the old card just greyed out. Now the queued question stays until the pending answer
    card shows it (or a second attempt has been made), so an interrupted attempt is simply sent again on the next run.
    """
    if not isinstance(session, MutableMapping):
        return ""
    held = session.get(QUEUE_KEY)
    if not isinstance(held, Mapping):
        return ""
    try:
        from music_coach_ami.session_scope import is_owned

        owned = is_owned(held, session)
    except Exception:
        owned = False
    q = str(held.get("q") or "").strip()
    answered = isinstance(pending, Mapping) and str(pending.get("question") or "").strip() == q and \
        str(pending.get("insight_id") or "")[:12] != str(held.get("insight_id") or "")
    attempts = int(held.get("attempts") or 0)
    if not owned or not q or answered or attempts >= MAX_SEND_ATTEMPTS:
        session.pop(QUEUE_KEY, None)
        return ""
    if attempts + 1 >= MAX_SEND_ATTEMPTS:
        session.pop(QUEUE_KEY, None)           # the last try: never a third send, whatever happens to this run
    else:
        session[QUEUE_KEY] = {**dict(held), "attempts": attempts + 1}
    return q


def pop_queued_question(session: Any) -> str:
    """Take the queued suggestion (once). Refuses a queue written for another account or workspace."""
    if not isinstance(session, MutableMapping):
        return ""
    held = session.pop(QUEUE_KEY, None)
    if not isinstance(held, Mapping):
        return ""
    try:
        from music_coach_ami.session_scope import is_owned

        if not is_owned(held, session):
            return ""
    except Exception:
        return ""
    return str(held.get("q") or "").strip()


def has_queued_question(session: Any) -> bool:
    return isinstance(session, Mapping) and isinstance(session.get(QUEUE_KEY), Mapping)
