"""Requests that change an imported melody, and the versions they produce (AMI phase 2, Stage E).

Every version is REALIZED FROM THE ORIGINAL reviewed score (``provenance.origin_score``) by a transform STATE - never from the
previous version - so a chain of requests cannot accumulate error, and the original upload is never touched:

    state = {"view": (letters, semis) | None,        # which instrument's page (written - concert); None = the file's own
             "transpose": (letters, semis) | None,   # total move from the original, concert-pitch interval
             "key_set": "fourths" | "fifths" | "chromatic" | None,
             "rhythm": {...} | None,                 # E2
             "adapt": {...} | None}                  # E3

Requested keys are CONCERT keys (AMI's Practice Key convention); the written key for the player's instrument is stated with it.
A melody keeps its mode: a minor line moved "to A major" goes to A minor, and the reply says why.
"""

from __future__ import annotations

import copy
import re
from typing import Any, Mapping

from music_coach_ami import imported_transform as tx
from music_coach_ami.musicxml_import import ImportedScore, key_name, to_abc

_INSTR_WORDS = {
    r"alto\s*sax(?:ophone)?": "alto saxophone", r"tenor\s*sax(?:ophone)?": "tenor saxophone",
    r"soprano\s*sax(?:ophone)?": "soprano saxophone", r"bari(?:tone)?\s*sax(?:ophone)?": "baritone saxophone",
    r"trumpet": "trumpet", r"(?:b\s*flat\s*|bb\s*)?clarinet": "clarinet", r"flute": "flute", r"piano": "piano", r"violin": "violin",
}


def _clean(v: object) -> str:
    return str(v or "").strip()


# ------------------------------------------------------------------------------------------------------------- parse
def parse(question: str) -> dict[str, Any] | None:
    """The transformation asked for, or None. Never claims a request it does not understand."""
    q = _clean(question).replace("♯", "#").replace("♭", "b")
    low = q.lower()
    verb = re.search(r"\b(?:transpose|move|shift|take|put|play|run|cycle|sequence|show|give|make|rewrite|write|convert|change)\b", low)
    if re.search(r"\b(?:back to|show|give me)\s+(?:me\s+)?the\s+original\b|\b(?:undo all|reset)\b.*\b(?:changes|original)\b", low):
        return {"kind": "reset"}
    if re.search(r"\bconcert[\s-]*pitch\b", low) and (verb or "version" in low or "view" in low):
        return {"kind": "view", "instrument": "concert pitch"}
    m = re.search(r"\b(?:suitable|playable|written)\s+for\s+(?:an?\s+|the\s+|my\s+)?(.+?)(?:[.?!]|$)|\bfor\s+(?:an?\s+|my\s+)?((?:alto|tenor|soprano|bari(?:tone)?)\s*sax(?:ophone)?|trumpet|clarinet|flute)\b", low)
    if m and verb:
        text = (m.group(1) or m.group(2) or "").strip()
        for pat, name in _INSTR_WORDS.items():
            if re.search(pat, text):
                return {"kind": "view", "instrument": name}
    if verb or re.search(r"\b(?:through|in|into)\b", low):
        if re.search(r"\bcircle\s+of\s+fourths\b|\bthrough\s+(?:the\s+)?fourths\b", low):
            return {"kind": "key_set", "order": "fourths"}
        if re.search(r"\bcircle\s+of\s+fifths\b", low):
            return {"kind": "key_set", "order": "fifths"}
        if re.search(r"\b(?:all|every)\s+(?:12|twelve)\s+keys\b|\ball\s+the\s+keys\b|\bevery\s+key\b", low):
            return {"kind": "key_set", "order": "chromatic" if "chromatic" in low else "fourths"}
        if re.search(r"\bchromatic(?:ally)?\b", low) and re.search(r"\btranspos|\bmove|\bkeys?\b|\bthrough\b|\bcycle\b", low):
            return {"kind": "key_set", "order": "chromatic"}
    if not re.search(r"\b(?:transpose|move|shift|take|put)\b|\bin(?:to)?\s+the\s+key\s+of\b", low):
        return None
    m = re.search(r"\b(up|down)\s+(?:an?\s+|one\s+)?(half[\s-]step|semitone|whole[\s-]step|whole\s+tone|tone|step|minor\s+(?:second|2nd|third|3rd|sixth|6th|seventh|7th)|major\s+(?:second|2nd|third|3rd|sixth|6th|seventh|7th)|(?:perfect\s+)?(?:fourth|4th|fifth|5th)|tritone|octave)\b", low)
    if m:
        name = re.sub(r"[\s-]+", " ", m.group(2))
        letters, semis = tx.INTERVALS[name]
        sign = 1 if m.group(1) == "up" else -1
        return {"kind": "interval", "letters": sign * letters, "semis": sign * semis, "label": f"{m.group(1)} a {name}"}
    m = re.search(r"\b(?:to|into|in)\s+(?:the\s+key\s+of\s+)?([A-Ga-g])\s*(#|b|sharp|flat)?(?:\s*(major|minor|maj|min|m)\b)?", q, re.I)
    if m:
        tonic = m.group(1).upper() + {"#": "#", "sharp": "#", "b": "b", "flat": "b"}.get((m.group(2) or "").lower(), "")
        mode = {"major": "major", "maj": "major", "minor": "minor", "min": "minor", "m": "minor"}.get((m.group(3) or "").lower(), "")
        return {"kind": "key", "tonic": tonic, "mode": mode}
    return None


# ------------------------------------------------------------------------------------------------------------- realize
def origin_of(exd: Mapping[str, Any]) -> ImportedScore:
    prov = exd.get("provenance") or {}
    return ImportedScore.from_dict(dict(prov.get("origin_score") or prov.get("score") or {}))


def state_of(exd: Mapping[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(dict((exd.get("provenance") or {}).get("state") or {}))


def _player_offset(player: Mapping[str, Any]) -> tuple[int, int] | None:
    return tx.instrument_offset(_clean(player.get("notation_instrument")))


def _player_range(player: Mapping[str, Any]) -> tuple[int, int] | None:
    try:
        from music_coach_ami.scale_pattern_harmony import playable_written_range

        return playable_written_range(_clean(player.get("notation_instrument")))
    except Exception:
        return None


def concert_tonic(sc: ImportedScore) -> str:
    step, alter = tx.tonic_of(sc)
    letters, semis = tx.file_offset(sc)
    s, a, _o = tx.shift_pitch(step, alter, 4, -letters, -semis)
    return tx.tonic_text(s, a)


def _view(sc: ImportedScore, state: Mapping[str, Any]) -> ImportedScore:
    view = state.get("view")
    return tx.for_instrument(sc, tuple(view)) if view else sc


def _place(sc: ImportedScore, state: Mapping[str, Any], player: Mapping[str, Any], *, notes: list[str]) -> ImportedScore:
    """Fit a realized score into the player's written range by whole octaves (said in ``notes``), or refuse."""
    who = _clean(player.get("notation_instrument"))
    if state.get("view_name") and state["view_name"] != "concert pitch":
        who = str(state["view_name"]).title()             # the page is written for that instrument: its range is the one that counts
        rng = _player_range({"notation_instrument": state["view_name"]})
    elif _player_offset(player) is not None and tx.file_offset(sc) == _player_offset(player):
        rng = _player_range(player)
    else:
        rng = None
    player = {**dict(player), "notation_instrument": who}
    octave = tx.fit_octave(sc, rng, 0)
    if octave is None:
        lo, hi = tx.written_range(sc)
        raise tx.Untransposable(
            f"in this key the line runs from {_name(lo)} to {_name(hi)} as written, and no whole-octave placement fits your "
            f"{_clean(player.get('notation_instrument'))}'s written range ({_name(rng[0])}–{_name(rng[1])}), so I haven't written it")
    if octave:
        notes.append(f"Placed an octave {'lower' if octave < 0 else 'higher'} to stay in your "
                     f"{_clean(player.get('notation_instrument'))}'s range — every note moves together, so the line is unchanged.")
        sc = tx.move_octaves(sc, octave // 12)
    return sc


def _name(midi: int) -> str:
    return ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"][midi % 12] + str(midi // 12 - 1)


def realize(origin: ImportedScore, state: Mapping[str, Any], player: Mapping[str, Any]) -> tuple[list[tuple[str, ImportedScore]], list[str]]:
    """[(label, score)] for the state (one entry, or twelve for a key set) and notes on what was done. Raises Untransposable."""
    notes: list[str] = []
    base = _view(origin, state)
    move = tuple(state.get("transpose") or (0, 0))
    if state.get("key_set"):
        out = []
        start = tx.transpose_score(base, *_readable_move(base, *move)) if move != (0, 0) else base
        start_tonic = concert_tonic(start)
        for tonic in tx.key_order(start_tonic, start.key_mode, str(state["key_set"])):
            sc = _to_concert_tonic(base, tonic)
            sc = _place(sc, state, player, notes=notes)
            out.append((f"{tonic}{'m' if sc.key_mode == 'minor' else ''} (concert)", sc))
        notes[:] = list(dict.fromkeys(notes))
        return out, notes
    sc = tx.transpose_score(base, *_readable_move(base, *move)) if move != (0, 0) else base
    sc = _place(sc, state, player, notes=notes)
    return [("", sc)], notes


def _concert_move(base: ImportedScore, tonic: str) -> tuple[int, int]:
    """(letters, semitones) that put ``base``'s CONCERT tonic on ``tonic``, the nearer way; the written key follows the page's
    instrument, and a written key that would need more than seven accidentals (G# minor concert for an alto = E# minor) is
    written as its enharmonic (F minor)."""
    letters, semis = tx.file_offset(base)
    t_step, t_alter, _o = tx.shift_pitch(tonic[0], {"": 0, "#": 1, "b": -1}[tonic[1:]], 4, letters, semis)
    written_target = tx.tonic_text(t_step, t_alter)
    fifths = tx.key_fifths(written_target, base.key_mode)
    if fifths is None or abs(fifths) == 7:          # E# minor / A# minor on the page: the readable twin (F minor / Bb minor)
        written_target = tx.readable_tonic((tx.PC[t_step] + t_alter) % 12, base.key_mode)
    return tx.interval_to_tonic(base, written_target)


def _readable_move(base: ImportedScore, letters: int, semis: int) -> tuple[int, int]:
    """The exact semitone move with the letter distance whose key signature reads best: up two half steps from F# minor is
    G# minor (five sharps), not Ab minor (seven flats); twelve half steps is an octave of F# minor, not D####."""
    step, alter = tx.tonic_of(base)
    best = None
    near = round(semis * 7 / 12)
    for d in dict.fromkeys([letters, near, near - 1, near + 1]):
        try:
            t_step, t_alter, _o = tx.shift_pitch(step, alter, 4, d, semis)
        except tx.Untransposable:
            continue
        f = tx.key_fifths(tx.tonic_text(t_step, t_alter), base.key_mode)
        if f is None:
            continue
        rank = (abs(f), 0 if d == letters else 1)
        if best is None or rank < best[0]:
            best = (rank, d)
    if best is None:
        raise tx.Untransposable("that move has no readable key signature")
    return best[1], semis


def _to_concert_tonic(base: ImportedScore, tonic: str) -> ImportedScore:
    return tx.transpose_score(base, *_concert_move(base, tonic))


# ------------------------------------------------------------------------------------------------------------- apply
def apply(op: Mapping[str, Any], exd: Mapping[str, Any], player: Mapping[str, Any]) -> tuple[dict[str, Any], str, list[str]]:
    """(new state, what was done, notes) for ``op`` on the current version. Raises Untransposable when it cannot be done exactly."""
    origin = origin_of(exd)
    state = state_of(exd)
    kind = op["kind"]
    base = _view(origin, state)
    if kind == "reset":
        return {}, "Back to the melody exactly as you imported it", []
    if kind == "view":
        inst = str(op["instrument"])
        offset = tx.instrument_offset(inst)
        if offset is None:
            raise tx.Untransposable(f"I can't verify how {inst} reads against concert pitch")
        state["view"] = list(offset)
        state["view_name"] = inst
        what = ("Shown at concert pitch (as it sounds)" if offset == (0, 0)
                else f"Written for {inst.title()} (it reads {offset[1]} semitones above concert pitch)")
        return state, what, []
    if kind == "key_set":
        state["key_set"] = op["order"]
        label = {"fourths": "through the circle of fourths", "fifths": "through the circle of fifths",
                 "chromatic": "chromatically, up a half step each time"}[op["order"]]
        return state, f"All twelve keys, {label}", []
    state.pop("key_set", None)
    if kind == "interval":
        cur = tuple(state.get("transpose") or (0, 0))
        state["transpose"] = [cur[0] + int(op["letters"]), cur[1] + int(op["semis"])]
        return state, f"Moved {op['label']}", []
    if kind == "key":
        notes: list[str] = []
        tonic = tx.parse_tonic(op["tonic"])
        mode = base.key_mode
        if op.get("mode") and op["mode"] != mode:
            notes.append(f"This melody is in a {mode} key, so it goes to {tonic} {mode} — changing major to minor (or back) "
                         "is not a transposition.")
        state["transpose"] = list(_concert_move(base, tonic))
        return state, f"Moved to {tonic} {mode} (concert)", notes
    raise tx.Untransposable("that change isn't supported")


def describe(scores: list[tuple[str, ImportedScore]], player: Mapping[str, Any]) -> list[str]:
    from music_coach_ami.exercise_imported import concert_key_of

    lines = []
    for label, sc in scores:
        written = key_name(sc.key_fifths, sc.key_mode)
        head = f"**{label}** — " if label else ""
        lines.append(f"{head}written in **{written}**" + (f", concert **{concert_key_of(sc)}**" if sc.sounding_shift else "")
                     + " · " + " | ".join(tx.notes_text(sc)))
    return lines


def abc_sections(scores: list[tuple[str, ImportedScore]], title: str) -> list[str]:
    return [to_abc(sc, title=f"{title} — {label}" if label else title) for label, sc in scores]
