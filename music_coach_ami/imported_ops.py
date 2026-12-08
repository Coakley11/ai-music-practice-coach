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
def parse_rhythm(low: str) -> dict[str, Any] | None:
    """E2: notated-rhythm changes. Tempo ("slower", "faster", "at 80 BPM") is NOT one of them - AMI's shared tempo change handles
    it and the notation stays the same."""
    if re.search(r"\b(?:slower|faster|tempo|bpm)\b", low) and not re.search(r"\bnote\s+values?\b|\blengths?\b|\bdurations?\b", low):
        return {"kind": "tempo"}
    if re.search(r"\b(?:triplets?|tuplets?|quintuplets?|sextuplets?)\b", low):
        return {"kind": "unsupported", "what": "triplets and other tuplets"}
    if re.search(r"\bswing\b", low):
        return {"kind": "unsupported", "what": "swing feel"}
    if re.search(r"\b(?:original|back to the)\s+rhythm\b", low):
        return {"kind": "rhythm", "rhythm": None, "label": "Back to the original rhythm"}
    m = re.search(r"\b(?:straight\s+)?(eighth|sixteenth|16th|quarter|half|whole|32nd|thirty-second)[\s-]*notes?\b", low)
    if m and re.search(r"\b(?:make|turn|change|use|into|in|as|all|rewrite|write|convert|play)\b", low):
        value = "sixteenth" if m.group(1) in ("sixteenth", "16th") else ("32nd" if m.group(1) in ("32nd", "thirty-second") else m.group(1))
        return {"kind": "rhythm", "rhythm": {"kind": "uniform", "value": value}, "label": f"Every note as {('an ' if value[0] in 'ae' else 'a ')}{value} note"}
    if re.search(r"\b(?:double|twice)\b.*\b(?:note\s+values|lengths?|durations?|as\s+long)\b|\baugment", low):
        return {"kind": "rhythm", "rhythm": {"kind": "scale", "factor": "2"}, "label": "Every note value doubled (augmentation)"}
    if re.search(r"\bhal(?:f|ve)\b.*\b(?:note\s+values|lengths?|durations?)\b|\bdiminution\b", low):
        return {"kind": "rhythm", "rhythm": {"kind": "scale", "factor": "1/2"}, "label": "Every note value halved (diminution)"}
    if re.search(r"\bkeep\b.*\brhythm\b.*\bchange\b.*\bnotes\b|\bsame\s+rhythm\b.*\b(?:different|new|other)\s+notes\b|\binvert\b|\binversion\b", low):
        return {"kind": "notes", "notes": "invert", "label": "Same rhythm, new notes: the contour turned upside down, in the key"}
    if re.search(r"\bkeep\b.*\bnotes\b.*\bchange\b.*\brhythm\b|\bsame\s+notes\b.*\b(?:different|new|other)\s+rhythm\b|\b(?:different|new)\s+rhythm\b", low):
        return {"kind": "rhythm", "rhythm": {"kind": "pattern", "name": "long-short"},
                "label": "Same notes, new rhythm: long-short pairs (a dotted eighth then a sixteenth)"}
    if re.search(r"\b(?:more\s+)?advanced\s+rhythm|\brhythmic(?:al)?\s+variation\b|\bsyncopat|\bmake\s+(?:the|this|it)\s+(?:pattern\s+|lick\s+|line\s+)?more\s+advanced\b", low):
        return {"kind": "rhythm", "rhythm": {"kind": "pattern", "name": "syncopated"},
                "label": "Same notes, a more advanced rhythm: syncopated, off the beat (an eighth then a quarter, starting on the and of 1)"}
    if re.search(r"\b(?:make\s+it|make\s+this|a\s+bit|more)?\s*harder\b", low) and not re.search(r"\bpattern\b", low) or re.search(r"\bmake\s+(?:it|this)\s+harder\b", low):
        return {"kind": "rhythm", "rhythm": {"kind": "pattern", "name": "syncopated"},
                "label": "Harder: the same notes in a syncopated rhythm (an eighth then a quarter, starting on the and of 1)"}
    if re.search(r"\b(?:make\s+(?:it|this)\s+)?(?:easier|simpler)\b", low):
        return {"kind": "rhythm", "rhythm": {"kind": "uniform", "value": "quarter"}, "label": "Easier: every note as a quarter note"}
    return None


_NUM_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
              "twelve": 12, "sixteen": 16}
_NUM = r"(\d{1,2}|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|sixteen)"


def parse_develop(low: str) -> dict[str, Any] | None:
    """M2 (owner 2026-12-05): make a phrase LONGER over the song's chords - "extend this four-bar lick to eight bars", "develop this
    two-bar idea into a complete eight-bar improvisation", "make this phrase longer" - a different request from slower note values
    (E2) or a slower tempo. Also "another variation" and "make it descend / ascend"."""
    if re.search(r"\b(?:another|a\s+new|a\s+different|one\s+more)\s+variation\b|\bvary\s+(?:it|this|the\s+(?:lick|line|idea|phrase))\b"
                 r"|\bmake\s+a\s+variation\b", low):
        return {"kind": "variation"}
    m = re.search(r"\bmake\s+(?:it|this|the\s+(?:lick|line|idea|phrase|melody))\s+(descend|go\s+down|descending|ascend|go\s+up|ascending)\b"
                  r"|\b(descending|ascending)\s+version\b", low)
    if m:
        word = m.group(1) or m.group(2)
        return {"kind": "direction", "dir": "down" if re.match(r"desc|go\s+down", word) else "up"}
    verb = re.search(r"\b(?:extend|develop|expand|lengthen|grow|turn|make|stretch|build)\b", low)
    m = re.search(r"\b(?:to|into)\s+(?:an?\s+)?(?:(?:complete|full|whole|longer|new|proper)\s+)?" + _NUM + r"[\s-]*bars?\b", low)
    if verb and m:
        n = m.group(1)
        return {"kind": "develop", "bars": int(n) if n.isdigit() else _NUM_WORDS[n]}
    if re.search(r"\b(?:make|extend)\s+(?:it|this|the|my)\s*(?:phrase|lick|line|idea|melody|exercise)?\s*longer\b"
                 r"|\bextend\s+(?:it|this|the\s+(?:lick|line|idea|phrase|melody))\b|\b(?:a\s+)?longer\s+(?:phrase|version|line)\b", low):
        return {"kind": "develop", "bars": None}
    return None


def parse(question: str) -> dict[str, Any] | None:
    """The transformation asked for, or None. Never claims a request it does not understand."""
    q = _clean(question).replace("♯", "#").replace("♭", "b")
    low = q.lower()
    rhythm = parse_rhythm(low)
    if rhythm is not None:
        return rhythm
    grow = parse_develop(low)
    if grow is not None:
        return grow
    adapt = parse_adapt(q)
    if adapt is not None:
        return adapt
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
    # A frame word may sit before the key ("to concert B flat minor"), and the key letter must not be the start of a word: without the
    # guard "to concert ..." read as "to C" (unit test 12-08). "E-flat" with a hyphen is the same as "E flat".
    m = re.search(r"\b(?:to|into|in)\s+(?:the\s+key\s+of\s+)?(?:(?:concert|sounding|written)\s+(?:pitch\s+)?)?"
                  r"([A-Ga-g])[\s-]*(#|b|sharp|flat)?(?:\s*(major|minor|maj|min|m)\b)?(?![A-Za-z])", q, re.I)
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


def _shape(origin: ImportedScore, state: Mapping[str, Any], notes: list[str]) -> ImportedScore:
    """E2: the rhythm and note facets, applied to the original (before instrument view and transposition)."""
    from fractions import Fraction

    sc = origin
    rhythm = state.get("rhythm")
    if rhythm:
        if rhythm["kind"] == "uniform":
            sc = tx.uniform(sc, tx.VALUE_NAMES[rhythm["value"]])
        elif rhythm["kind"] == "scale":
            sc = tx.scaled(sc, Fraction(rhythm["factor"]))
        elif rhythm["kind"] == "pattern":
            sc = tx.patterned(sc, rhythm["name"])
        before, after = len(origin.measures), len(sc.measures)
        notes.append(f"Same notes in the same order, every rest its original length; ties now only where a note crosses a bar line. "
                     f"The line takes {after} bar"
                     f"{'s' if after != 1 else ''}" + (f" (the original took {before})." if after != before else ", as before."))
        if origin.harmonies:
            notes.append("The file's chord symbols are not carried over to the new rhythm (they belonged to the old beat positions).")
    if state.get("notes") in ("invert", "invert_retrograde"):
        sc = tx.inverted(sc)
        notes.append("Every note now sits in the key signature; chromatic notes of the original become the key's own notes.")
    if state.get("notes") in ("retrograde", "invert_retrograde"):
        sc = tx.retrograde(sc)
        notes.append("The pitches run in reverse order on the same rhythm.")
    return sc


def realize(origin: ImportedScore, state: Mapping[str, Any], player: Mapping[str, Any]) -> tuple[list[tuple[str, ImportedScore]], list[str]]:
    """[(label, score)] for the state (one entry, or twelve for a key set) and notes on what was done. Raises Untransposable."""
    notes: list[str] = []
    if state.get("adapt"):
        from music_coach_ami import imported_adapt as ad

        shaped = _shape(origin, state, notes)
        page = tuple(state["view"]) if state.get("view") else tx.file_offset(origin)
        # the page instrument's written range, as concert pitch, so every copy of the line is placed where it can be played
        page_name = state.get("view_name") or (_clean(player.get("notation_instrument")) if tx.file_offset(origin) == _player_offset(player)
                                               else "")
        rng = _player_range({"notation_instrument": page_name}) if page_name and page_name != "concert pitch" else None
        plan = dict(state["adapt"])
        if rng:
            plan["range"] = [rng[0] - page[1], rng[1] - page[1]]
        try:
            adapted, rep = ad.adapt(tx.for_instrument(shaped, (0, 0)), plan)
        except ad.NotAdaptable as exc:
            raise tx.Untransposable(str(exc)) from exc
        notes += rep["steps"] + rep["notes"]
        if rep["changes"]:
            notes.append("Changed: " + "; ".join(rep["changes"]) + ".")
        kc = int(state["kc_semis"] if "kc_semis" in state else (state.get("song_move") or 0))
        if kc:                       # Key Cycling on Backing / a requested key: the adapted line and its chords move together, from the original
            adapted = tx.transpose_score(adapted, *_readable_move(adapted, round(kc * 7 / 12), kc))
        sc = tx.for_instrument(adapted, page)
        sc = _place(sc, state, player, notes=notes)
        return [("", sc)], notes
    base = _view(_shape(origin, state, notes), state)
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
def apply(op: Mapping[str, Any], exd: Mapping[str, Any], player: Mapping[str, Any],
          chart: Mapping[str, Any] | None = None) -> tuple[dict[str, Any], str, list[str]]:
    """(new state, what was done, notes) for ``op`` on the current version. Raises Untransposable when it cannot be done exactly."""
    origin = origin_of(exd)
    state = state_of(exd)
    kind = op["kind"]
    base = _view(origin, state)
    if kind == "reset":
        return {}, "Back to the melody exactly as you imported it", []
    if kind == "unsupported":
        raise tx.Untransposable(f"{op['what']} aren't available yet, so I haven't written them - and I won't write ordinary eighth "
                                "notes and call them triplets" if "triplet" in op["what"] else f"{op['what']} isn't available yet")
    if kind == "adapt":
        plan, what, notes = adapt_plan(op, chart or {}, state.get("adapt"))
        state["adapt"] = plan
        state.pop("transpose", None)       # the song's chart decides the key now
        state.pop("key_set", None)
        return state, what + option_words(plan), notes
    if kind == "develop":
        plan, what, notes = develop_plan(op, chart or {}, state.get("adapt"), _lick_beats(origin, state))
        state["adapt"] = plan
        state.pop("transpose", None)
        state.pop("key_set", None)
        return state, what + option_words(plan), notes
    if kind == "variation":
        plan = dict(state.get("adapt") or {})
        if not plan or plan.get("mode") == "each_chord":
            raise tx.Untransposable("a variation is made over the song's chords - adapt it to a passage or develop it first (for example "
                                    "“adapt this lick to the ii–V–I in this song” or “extend it to eight bars”), then ask for another "
                                    "variation" if not plan else "the motif-on-every-chord version has no variations yet - ask to develop "
                                    "it into eight bars instead")
        plan["variant"] = int(plan.get("variant") or 0) + 1
        state["adapt"] = plan
        return state, f"Another variation ({variant_words(plan)}) over the same chords ({plan['label']})", []
    if kind == "direction":
        return _set_direction(op, origin, state)
    if kind == "adapt_option":
        if not state.get("adapt"):
            raise tx.Untransposable("adapt it to a passage or section of the song first (for example “adapt this lick to the ii–V–I in "
                                    "this song”) - then I can start each phrase on the third, add chromatic approaches or use guide tones")
        plan = dict(state["adapt"])
        for k in ("start", "approach", "guide"):
            if op.get(k):
                plan[k] = op[k]
        state["adapt"] = plan
        return state, f"Same adaptation ({plan['label']}){option_words(plan)}", []
    if kind == "rhythm":
        if op["rhythm"] is None:
            state.pop("rhythm", None)
        else:
            state["rhythm"] = op["rhythm"]
        return state, op["label"], []
    if kind == "notes":
        state["notes"] = op["notes"]
        return state, op["label"], []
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
    if kind in ("interval", "key") and state.get("adapt"):
        # 2026-12-05 (owner): an adapted version CAN be transposed - the line and the song's chords move together (Key Cycling's own
        # path, always from the original), so it never leaves the harmony. Before, this was refused (Stage F browser run 12-02).
        return _move_adapted(op, state)
    if kind == "key_set" and state.get("adapt"):
        plan = state["adapt"]
        raise tx.Untransposable(
            f"this version is fitted to {plan.get('song')}'s chords; to play it through all twelve keys with the backing, use Key Cycling "
            "on Backing (the line and the chords move together, key by key) - or ask for one key at a time, for example “transpose it "
            "to E flat”")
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


def _song_tonic(plan: Mapping[str, Any]) -> tuple[str, str]:
    token = _clean(plan.get("song_key"))
    minor = token.endswith("m") and not token.endswith("maj")
    return (token[:-1] if minor else token), ("minor" if minor else "major")


def moved_song_key(plan: Mapping[str, Any], semis: int) -> str:
    """The song key the adapted passage is shown in after a move of ``semis`` (readable spelling), e.g. ("Am", 3) -> "Cm"."""
    tonic, mode = _song_tonic(plan)
    if not tonic:
        return ""
    pc = (tx.PC[tonic[0].upper()] + {"": 0, "#": 1, "b": -1}.get(tonic[1:], 0) + int(semis)) % 12
    name = tx.readable_tonic(pc, mode)
    return name + ("m" if mode == "minor" else "")


def _move_adapted(op: Mapping[str, Any], state: dict[str, Any]) -> tuple[dict[str, Any], str, list[str]]:
    plan = state["adapt"]
    tonic, mode = _song_tonic(plan)
    if not tonic:
        raise tx.Untransposable("I don't know which key this adaptation's chords are in, so I can't move them exactly")
    cur = int(state.get("song_move") or 0)
    notes: list[str] = []
    if op["kind"] == "interval":
        new = cur + int(op["semis"])
        what_move = f"Moved {op['label']}"
    else:
        target = tx.parse_tonic(op["tonic"])
        if op.get("mode") and op["mode"] != mode:
            notes.append(f"{plan.get('song') or 'The song'} is in a {mode} key here, so the passage goes to {target} {mode} — changing "
                         "major to minor (or back) is not a transposition.")
        src = (tx.PC[tonic[0].upper()] + {"": 0, "#": 1, "b": -1}.get(tonic[1:], 0)) % 12
        dst = (tx.PC[target[0].upper()] + {"": 0, "#": 1, "b": -1}.get(target[1:], 0)) % 12
        new = (dst - src) % 12
        new = new - 12 if new > 6 else new
        what_move = "Moved"
    new = max(-24, min(24, new))
    if new:
        state["song_move"] = new
    else:
        state.pop("song_move", None)
    shown = moved_song_key(plan, new)
    head = f"{what_move} — the line and {plan.get('song') or 'the song'}'s chords together, to {shown} (concert)"
    notes.append(f"Practice with Backing plays it in {shown}: it sets the Practice Key to {shown} for {plan.get('song') or 'the song'} "
                 "(the song's saved Original Key is never changed), and Key Cycling starts from there.")
    return state, head, notes


def describe(scores: list[tuple[str, ImportedScore]], player: Mapping[str, Any]) -> list[str]:
    from music_coach_ami.exercise_imported import concert_key_of

    lines = []
    for label, sc in scores:
        written = key_name(sc.key_fifths, sc.key_mode)
        head = f"**{label}** — " if label else ""
        lines.append(f"{head}written in **{written}**" + (f", concert **{concert_key_of(sc)}**" if sc.sounding_shift else "")
                     + " · " + " | ".join(tx.notes_text(sc)))
    return lines


def abc_sections(scores: list[tuple[str, ImportedScore]], title: str, bpm: int | None = None) -> list[str]:
    return [to_abc(sc, title=f"{title} — {label}" if label else title, bpm=bpm) for label, sc in scores]


# ================================================================================================================ E3 adapt
_SECTION_WORDS = r"(?:verse|chorus|bridge|intro|outro|head|solo(?:\s+form)?|section\s+[a-d]|[a-d]\s+section|pre[\s-]?chorus|interlude|coda|tag)"


def song_chart(session: Any, ami_ctx: Mapping[str, Any] | None) -> dict[str, Any]:
    """The ACTIVE song's verified chart, exactly as AMI's other song answers read it (chart_context_reader)."""
    try:
        from music_coach_ami.exercise_adapt import _chart_for

        chart = _chart_for(session, dict(ami_ctx or {}))
    except Exception:
        chart = {}
    raw = chart.get("chart_sections_raw") if isinstance(chart.get("chart_sections_raw"), dict) and chart.get("chart_sections_raw") \
        else (chart.get("chart_sections") or {})
    meter = _clean(chart.get("chart_meter")) or "4/4"
    bpb = int(meter.split("/")[0]) if re.fullmatch(r"\d+/4", meter) else 0
    from music_coach_ami import scale_pattern_harmony as sph

    title = _clean(((ami_ctx or {}).get("active_song") or {}).get("title")) or _clean(chart.get("chart_title"))
    return {"title": title, "sections": dict(raw), "order": list(chart.get("section_names") or list(raw)),
            "active": _clean(chart.get("active_section")), "meter": meter, "bpb": bpb,
            "key": sph.practice_key_scale(chart.get("practice_key"), chart.get("original_key"))}


def parse_adapt(q: str) -> dict[str, Any] | None:
    low = q.lower()
    opts: dict[str, Any] = {}
    if re.search(r"\bstart\w*\b.*\bon\s+the\s+(?:third|3rd)\b", low):
        opts["start"] = "third"
    if re.search(r"\bchromatic\s+approach", low):
        opts["approach"] = True
    if re.search(r"\bguide[\s-]*tones?\b", low):
        opts["guide"] = True
    verb = re.search(r"\b(?:adapt|fit|apply|put|use|play|take|move|set|run|carry)\b", low)
    from music_coach_ami import song_passages as sp

    if sp.II_V_I.search(q) and verb:
        return {"kind": "adapt", "mode": "fit", "scope": "passage", "q": q, **opts}
    if re.search(r"\b(?:every|each)\s+chord\b", low) and verb:
        return {"kind": "adapt", "mode": "each_chord", "scope": "section", "q": q, **opts}
    if verb and (re.search(r"\b(?:through|across|over)\s+(?:the\s+)?(?:whole|entire|full|current)\b", low)
                 or re.search(r"\b(?:through|across)\s+(?:the\s+)?" + _SECTION_WORDS, low)
                 or re.search(r"\bfit\b.*\b(?:the\s+)?(?:notes?\s+)?to\s+the\s+(?:changing\s+)?(?:harmony|chords|changes)\b", low)
                 or re.search(r"\b(?:to|over)\s+(?:the\s+)?(?:current|this)\s+(?:song|section|tune)\b", low)
                 or re.search(r"\b(?i:fit|adapt)\b.*\bto\s+[A-Z]", q)):
        return {"kind": "adapt", "mode": "through", "scope": "section", "q": q, **opts}
    if opts and not verb or (opts and re.search(r"\b(?:give|make|use|start)\b", low)):
        return {"kind": "adapt_option", "q": q, **opts}
    return None


def _named_section(q: str, chart: Mapping[str, Any]) -> tuple[str, str]:
    """(section name in the chart, the word the musician used) - a word for a section the chart lacks gives ("", word)."""
    low = q.lower()
    for name in chart["sections"]:
        if re.search(r"\b" + re.escape(name.lower()) + r"\b", low):
            return name, name
    m = re.search(r"\b" + _SECTION_WORDS + r"\b", low)
    if m:
        word = m.group(0)
        for name in chart["sections"]:
            if name.lower().startswith(word.split()[0]):
                return name, word
        return "", word
    return "", ""


def adapt_plan(op: Mapping[str, Any], chart: Mapping[str, Any], prior: Mapping[str, Any] | None) -> tuple[dict[str, Any], str, list[str]]:
    """(plan, what, notes) for an adaptation request against the active song's chart. Raises tx.Untransposable when it can't be done."""
    from music_coach_ami import song_passages as sp

    q = str(op.get("q") or "")
    if not chart.get("sections"):
        raise tx.Untransposable("I don't have a verified chart for the active song, so I can't adapt the melody to its harmony")
    if not chart.get("bpb"):
        raise tx.Untransposable(f"the song is in {chart.get('meter')}, and adapting is only supported for songs in x/4 time so far")
    m = re.search(r"\b(?i:fit|adapt|apply|put)\b.*?\bto\s+([A-Z][\w'’]+(?:\s+[A-Z][\w'’]+)*)", q)
    if m and chart.get("title"):
        named = m.group(1).strip()
        known = {n.lower() for n in chart["sections"]}
        if named.lower() not in known and not named.lower().startswith(("the ", "this ")) and named.lower() not in chart["title"].lower():
            raise tx.Untransposable(f"the song loaded now is {chart['title']}, not {named} - load {named} first, then ask again (I only use "
                                    "the chart of the song that's loaded)")
    notes: list[str] = []
    key = chart["key"]
    base = {"song": chart.get("title"), "song_key": key.token, "beats_per_bar": chart["bpb"],
            "start": op.get("start") or (prior or {}).get("start"),
            "approach": bool(op.get("approach") or (prior or {}).get("approach")), "guide": bool(op.get("guide") or (prior or {}).get("guide"))}
    if op.get("scope") == "passage":
        section, _w = _named_section(q, chart)
        occ = sp.find_ii_v_i(chart["sections"], chart.get("order") or None, beats_per_bar=chart["bpb"])
        if not occ:
            raise tx.Untransposable(f"I can't find a ii–V–I in {chart.get('title') or 'this song'}'s verified chords")
        chosen, _why = sp.choose(occ, q, section=section)
        if chosen is None:
            raise tx.Untransposable("I couldn't tell which ii–V–I you meant")
        others = [f"{o.section} bars {o.first_bar}–{o.last_bar}" for o in occ if o is not chosen]
        if others:
            notes.append("Other ii–V–Is in this chart: " + "; ".join(others) + ". Ask for one by bar - for example “the ii–V–I in bar "
                         f"{occ[1].first_bar if len(occ) > 1 and occ[0] is chosen else occ[0].first_bar}”.")
        last = chosen.progression[-1]["chord"]
        from music_coach_ami.imported_adapt import _root_pc

        plan = {**base, "mode": "fit", "scope": "passage", "section": chosen.section, "first_bar": chosen.first_bar,
                "last_bar": chosen.last_bar, "tokens": list(chosen.tokens), "key_pc": _root_pc(last),
                "key_mode": "minor" if chosen.minor else "major", "label": chosen.label, "describe": chosen.describe()}
        chords = " – ".join(x["chord"] for x in chosen.progression)
        return plan, f"Adapted to the ii–V–I in {chosen.section}, bars {chosen.first_bar}–{chosen.last_bar} ({chords})", notes
    section, word = _named_section(q, chart)
    if word and not section:
        raise tx.Untransposable(f"{chart.get('title') or 'this song'}'s chart has no {word}; its sections are "
                                + ", ".join(chart["sections"]))
    if not section:
        section = (prior or {}).get("section") or chart.get("active") or next(iter(chart["sections"]))
    tokens = list(chart["sections"].get(section) or [])
    if not tokens:
        raise tx.Untransposable(f"the {section} has no chords in the chart")
    key_pc = (tx.PC[key.tonic[0]] + {"": 0, "#": 1, "b": -1}.get(key.tonic[1:], 0)) % 12
    plan = {**base, "mode": op.get("mode") or "through", "scope": "section", "section": section, "first_bar": 1,
            "last_bar": len(tokens), "tokens": tokens, "key_pc": key_pc, "key_mode": "minor" if "minor" in key.tonality else "major",
            "label": section}
    what = {"through": f"Taken through the whole {section} ({len(tokens)} bars), fitted to every chord",
            "each_chord": f"The motif on every chord of the {section}"}[plan["mode"]]
    return plan, what, notes


def _lick_beats(origin: ImportedScore, state: Mapping[str, Any]):
    from music_coach_ami import imported_adapt as ad

    line, _n = ad.line_of(_shape(origin, {k: v for k, v in state.items() if k in ("rhythm", "notes")}, []))
    return sum((e["dur"] for e in line), 0)


def develop_plan(op: Mapping[str, Any], chart: Mapping[str, Any], prior: Mapping[str, Any] | None, lick_beats: Any) -> tuple[dict[str, Any], str, list[str]]:
    """M2: the melody developed into a longer phrase over consecutive bars of ONE section of the active song's verified chart. The
    phrase ENDS where the earlier adaptation ended (or the section's last bar), so it still resolves where the song resolves; the
    earlier bars are developed from the idea (see imported_adapt "develop")."""
    import math

    if not chart.get("sections"):
        raise tx.Untransposable("I need the active song's verified chart to make the phrase longer over its chords, and there isn't one")
    if not chart.get("bpb"):
        raise tx.Untransposable(f"the song is in {chart.get('meter')}, and developing a phrase is only supported in x/4 time so far")
    bpb = int(chart["bpb"])
    lick_bars = max(1, math.ceil(float(lick_beats) / bpb))
    want = int(op.get("bars") or 0) or min(16, max(2 * lick_bars, lick_bars + 2))
    if want * bpb < lick_beats:
        raise tx.Untransposable(f"the melody already takes {lick_bars} bar{'s' if lick_bars != 1 else ''}, so {want} bars would cut it "
                                "short - ask for more bars")
    if want > 32:
        raise tx.Untransposable("that is longer than I build in one go - ask for up to 32 bars")
    notes: list[str] = []
    key = chart["key"]
    if prior and prior.get("section") in chart["sections"]:
        section, end = prior["section"], int(prior.get("last_bar") or len(chart["sections"][prior["section"]]))
        key_pc, key_mode = int(prior["key_pc"]), prior.get("key_mode") or "major"
    else:
        section, word = _named_section(str(op.get("q") or ""), chart)
        if not section:
            section = chart.get("active") or next(iter(chart["sections"]))
        end = len(chart["sections"].get(section) or [])
        key_pc = (tx.PC[key.tonic[0]] + {"": 0, "#": 1, "b": -1}.get(key.tonic[1:], 0)) % 12
        key_mode = "minor" if "minor" in key.tonality else "major"
    all_tokens = list(chart["sections"].get(section) or [])
    if not all_tokens or end < 1:
        raise tx.Untransposable(f"the {section} has no chords in the chart")
    start = end - want + 1
    if start < 1:
        start = 1
        if end * bpb < lick_beats:
            raise tx.Untransposable(f"the {section} has only {end} bars up to there - not enough for the melody")
        notes.append(f"The {section} has only {end} bar{'s' if end != 1 else ''} up to bar {end}, so the phrase is {end} bars long, "
                     f"not {want} (a phrase stays inside one section so Backing can loop it exactly).")
    tokens = all_tokens[start - 1:end]
    base = {"song": chart.get("title"), "song_key": key.token, "beats_per_bar": bpb,
            "start": (prior or {}).get("start"), "approach": bool((prior or {}).get("approach")), "guide": bool((prior or {}).get("guide"))}
    plan = {**base, "mode": "develop", "scope": "passage", "section": section, "first_bar": start, "last_bar": end, "tokens": tokens,
            "key_pc": key_pc, "key_mode": key_mode, "label": f"{section}, bars {start}–{end}", "variant": 0, "lick_bars": lick_bars}
    what = (f"Developed into {len(tokens)} bars over {section}, bars {start}–{end} of {chart.get('title') or 'the song'} "
            f"({' | '.join(tokens)}): the idea, a sequence onto the next chord and its mirror image, ending where "
            + ("the earlier adaptation resolved" if prior else "the section ends"))
    return plan, what, notes


def variant_words(plan: Mapping[str, Any]) -> str:
    v = int(plan.get("variant") or 0)
    if plan.get("mode") == "fit":
        return ["the idea as it is", "the idea moved onto the chord's root", "the idea's contour turned upside down"][v % 3]
    return f"variation {v}: the same pieces in a new order" if v else "the original order"


def _set_direction(op: Mapping[str, Any], origin: ImportedScore, state: dict[str, Any]) -> tuple[dict[str, Any], str, list[str]]:
    """"Make it descend / ascend": the orientation (as is, reversed, mirrored, both) whose line runs the asked way - same rhythm."""
    from music_coach_ami import imported_adapt as ad

    want_down = op["dir"] == "down"
    order = [None, "retrograde", "invert", "invert_retrograde"]
    cur = state.get("notes") if state.get("notes") in order else None
    for o in order[order.index(cur):] + order[:order.index(cur)]:
        trial = {k: v for k, v in state.items() if k == "rhythm"}
        if o:
            trial["notes"] = o
        line, _n = ad.line_of(_shape(origin, trial, []))
        ms = [e["midi"] for e in line if e["midi"] is not None]
        if len(ms) < 2:
            raise tx.Untransposable("the melody has fewer than two notes, so it can't rise or fall")
        if (ms[-1] < ms[0]) == want_down and ms[-1] != ms[0]:
            if o == cur:
                raise tx.Untransposable(f"it already {'descends' if want_down else 'rises'} (it starts on {_name(ms[0])} and ends on "
                                        f"{_name(ms[-1])}), so nothing needed changing")
            if o:
                state["notes"] = o
            else:
                state.pop("notes", None)
            how = {None: "the original order", "retrograde": "the pitches in reverse order", "invert": "the contour turned upside down",
                   "invert_retrograde": "the contour upside down and reversed"}[o]
            return state, (f"{'Descending' if want_down else 'Ascending'}: {how}, on the same rhythm "
                           f"({_name(ms[0])} → {_name(ms[-1])})"), []
    raise tx.Untransposable("this melody starts and ends on the same note every way round, so I can't make it simply rise or fall")


def option_words(plan: Mapping[str, Any]) -> str:
    bits = []
    if plan.get("start") == "third":
        bits.append("each phrase starting on the third")
    if plan.get("approach"):
        bits.append("chromatic approaches into every chord change")
    if plan.get("guide"):
        bits.append("guide tones where the chord changes")
    return (" — " + ", ".join(bits)) if bits else ""
