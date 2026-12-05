"""E3: song-aware harmonic adaptation of an imported melody (AMI phase 2, Stage E).

The chords are ALWAYS the active song's verified chart - its bar grid, split bars kept at their exact beats ("Cm7|F7" = two beats
each) - never an assumed progression, and the bars used are stored with the version so Undo/Redo reproduce it exactly.

Adaptation is two named steps, so it is never mistaken for transposition:

1. **Transpose** the line (concert pitch) so its tonic is the passage's key centre - for a ii-V-I the I chord's root (major) or the
   i chord's (minor); for a section, the song's key. A lick written over a ii-V-I in its own key often fits after this step alone.
2. **Fit** every note to the chord sounding at ITS beat: a note on the beat must be a chord tone of that chord; a note between
   beats must be in the chord's scale - or be a chromatic approach that resolves by a half step to the next note, which is kept
   as such. A note that does not fit moves to the nearest allowed pitch WITHOUT reversing the direction the line moved in there
   (idea credited to Grok's Adaptive Harmonic Licks slice 2, 36e4e20b ``harmonic_cells._fit``; reimplemented per note at exact
   beats, not per chord cell, and with none of its routing). Rhythm, note count, rests and ties never change. Every changed note
   is listed with its reason, and the result is VERIFIED against the same rules before it is used.

Scopes: a ii-V-I passage (the occurrence the musician named - by bar, section or "second" - or the first, with the others listed);
a whole section ("take this lick through the verse": the line repeats through it, each copy fitted to its own chords); every chord
of a section ("adapt this motif to every chord": the motif placed on each chord's span, moved to that chord's root). Options:
start each phrase on the third; chromatic approaches into every chord change; guide tones (3rd/7th) where the chord changes.
"""

from __future__ import annotations

import copy
from fractions import Fraction
from typing import Any, Mapping

from music_coach_ami import imported_transform as tx
from music_coach_ami import scale_pattern_harmony as sph
from music_coach_ami import song_passages as sp
from music_coach_ami.musicxml_import import ImportedMeasure, ImportedNote, ImportedScore

_GUIDE = {"3", "7"}


class NotAdaptable(ValueError):
    """The adaptation cannot be done honestly (no such section, a lick longer than the passage, a chord AMI cannot read ...)."""


# --------------------------------------------------------------------------------------------------------------- chords
def _cells(tokens: list[str], bpb: int) -> list[tuple[Fraction, Fraction, str]]:
    """(absolute start beat, length, chord) for every chord of the bar grid, split bars at their exact beats."""
    out: list[tuple[Fraction, Fraction, str]] = []
    prev = ""
    for i, tok in enumerate(tokens):
        cells = sp.parse_bar(tok, bpb)
        if not cells and prev:
            cells = [(prev, Fraction(0), Fraction(bpb))]
        for chord, at, beats in cells:
            out.append((Fraction(bpb * i) + Fraction(at), Fraction(beats), chord))
            prev = chord
    return out


def chord_at_beat(cells: list[tuple[Fraction, Fraction, str]], t: Fraction) -> str:
    current = ""
    for start, _len, chord in cells:
        if start <= t:
            current = chord
    return current


def _tones(chord: str) -> dict[int, str]:
    try:
        roles = sph.chord_tone_roles(chord)
    except Exception as exc:
        raise NotAdaptable(f"I can't read the chord {chord} yet") from exc
    return {pc: r for pc, r in roles.items() if r in ("R", "3", "5", "7", "6", "9", "11", "13")}


def _core(chord: str) -> set[int]:
    return {pc for pc, r in _tones(chord).items() if r in ("R", "3", "5", "7", "6")}


def _scale(chord: str, key: sph.KeyScale) -> set[int]:
    try:
        return {sph.pc_of(n) for n in sph.chord_scale_for(chord, key).notes}
    except Exception:
        return set(_tones(chord))


def _spell(pc: int, chord: str, key: sph.KeyScale) -> str:
    from music_coach_ami.exercise_song_improv import _spell_in_chord

    return _spell_in_chord(pc % 12, chord, key)


def _root_pc(chord: str) -> int:
    root, _q = sph._split_chord(chord)
    return sph.pc_of(root)


# --------------------------------------------------------------------------------------------------------------- the line
def line_of(sc: ImportedScore) -> tuple[list[dict[str, Any]], str]:
    """The line as heard - [{midi | None, dur, onset}] from beat 0 - and a note on how a pickup was placed. A pickup that the last bar
    balances goes to the END, so in a loop it leads back into bar 1 each time round."""
    ev = tx.sounding_events(sc)
    note = ""
    pickup = sc.measures[0].filled if sc.measures and sc.measures[0].pickup else Fraction(0)
    if pickup:
        last = sc.measures[-1]
        acc, k = Fraction(0), 0
        while k < len(ev) and acc < pickup:
            acc += ev[k][1]
            k += 1
        if acc == pickup and last.filled + pickup == last.expected:
            ev = ev[k:] + ev[:k]
            note = "The pickup is placed at the end of the passage, so each time the loop repeats it leads into the first bar."
        else:
            note = "The pickup now starts on beat 1 of the passage."
    out, t = [], Fraction(0)
    for pitch, dur in ev:
        out.append({"midi": tx.midi_of(*pitch) if pitch else None, "pitch": pitch, "dur": dur, "onset": t})
        t += dur
    return out, note


# --------------------------------------------------------------------------------------------------------------- fitting
def _nearest(m0: int, prev: int | None, step_sign: int, allowed: set[int], rng: Any = None) -> int:
    cands = [m for m in range(m0 - 7, m0 + 8) if m % 12 in allowed and (not rng or rng[0] <= m <= rng[1])] \
        or [m for m in range(m0 - 7, m0 + 8) if m % 12 in allowed]
    if not cands:
        return m0

    def rank(m: int) -> tuple:
        keeps = 0 if prev is None or step_sign == 0 or (m - prev) * step_sign > 0 else 1
        return (keeps, abs(m - m0), abs(m - prev) if prev is not None else 0)

    return min(cands, key=rank)


def fit(line: list[dict[str, Any]], cells: list[tuple[Fraction, Fraction, str]], key: sph.KeyScale, *, guide: bool = False,
        approach: bool = False, base: tuple[int, int] = (4, 1), rng: Any = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Each note fitted to the chord at its beat (see the module docstring). Returns (line, changes in words)."""
    notes = [i for i, e in enumerate(line) if e["midi"] is not None]
    orig = {i: line[i]["midi"] for i in notes}
    out = copy.deepcopy(line)
    changes: list[str] = []
    change_beats = {start for start, _l, _c in cells}
    # chromatic approaches in the original: a note between beats a half step from the next note
    appr = set()
    for a, b in zip(notes, notes[1:]):
        on_beat = line[a]["onset"].denominator == 1
        if not on_beat and abs(orig[b] - orig[a]) == 1 and line[a]["onset"] + line[a]["dur"] == line[b]["onset"]:
            appr.add(a)
    prev = None
    prev_orig = None
    for i in notes:
        e = out[i]
        chord = chord_at_beat(cells, e["onset"])
        e["chord"] = chord
        if i in appr:
            prev, prev_orig = None, orig[i]          # placed after its target, below
            continue
        strong = e["onset"].denominator == 1
        allowed = set(_core(chord)) if strong else _scale(chord, key)
        if guide and e["onset"] in change_beats:
            allowed = {pc for pc, r in _tones(chord).items() if r in _GUIDE} or allowed
        sign = 0 if prev_orig is None else (orig[i] > prev_orig) - (orig[i] < prev_orig)
        m = orig[i] if (orig[i] % 12) in allowed else _nearest(orig[i], prev, sign, allowed, rng)
        e["midi"] = m
        prev, prev_orig = m, orig[i]
    # approaches: half a step from the (fitted) note they lead to, on the same side as in the original
    for a in sorted(appr):
        b = next(j for j in notes if j > a)
        side = -1 if orig[a] < orig[b] else 1
        out[a]["midi"] = out[b]["midi"] + side
        out[a]["approach"] = True
    if approach:
        # into every chord change: the note just before it becomes a half step below the note that lands on the change
        for start in sorted(change_beats):
            target = next((j for j in notes if out[j]["onset"] == start), None)
            before = next((j for j in reversed(notes) if out[j]["onset"] + out[j]["dur"] == start and out[j]["onset"].denominator != 1), None)
            if target is not None and before is not None:
                out[before]["midi"] = out[target]["midi"] - 1
                out[before]["approach"] = True
    for i in notes:
        if out[i]["midi"] != orig[i]:
            changes.append(f"{_label(out[i]['onset'], base)}: {_mname(orig[i])} → {_mname(out[i]['midi'])} over {out[i]['chord']}"
                           + (" (a half-step approach into the next note)" if out[i].get("approach") else
                              " (a chord tone on the beat)" if out[i]["onset"].denominator == 1 else " (in the chord's scale)"))
    return out, changes


def verify(line: list[dict[str, Any]], cells: list[tuple[Fraction, Fraction, str]], key: sph.KeyScale,
           base: tuple[int, int] = (4, 1)) -> list[str]:
    """Every rule the result must meet; [] when it does."""
    bad = []
    notes = [e for e in line if e["midi"] is not None]
    for k, e in enumerate(notes):
        chord = chord_at_beat(cells, e["onset"])
        pc = e["midi"] % 12
        nxt = notes[k + 1] if k + 1 < len(notes) else None
        if e.get("approach") and nxt is not None and abs(nxt["midi"] - e["midi"]) == 1:
            continue
        if e["onset"].denominator == 1:
            if pc not in _core(chord) and not (pc in _tones(chord)):
                bad.append(f"{_label(e['onset'], base)} {_mname(e['midi'])} is not a chord tone of {chord}")
        elif pc not in _scale(chord, key):
            bad.append(f"{_label(e['onset'], base)} {_mname(e['midi'])} is not in {chord}'s scale")
    return bad


def _mname(m: int) -> str:
    return ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"][m % 12] + str(m // 12 - 1)


def _label(onset: Fraction, base: tuple[int, int] = (4, 1)) -> str:
    """'bar 12 beat 3' in the SONG's bar numbers (base = beats per bar, first bar of the passage)."""
    bpb, first = base
    bar, beat = divmod(onset, bpb)
    b = beat + 1
    beat_txt = str(int(b)) if b.denominator == 1 else f"{float(b):g}"
    return f"bar {int(bar) + first} beat {beat_txt}"


# --------------------------------------------------------------------------------------------------------------- build
def _key_scale(tonic_pc: int, mode: str) -> sph.KeyScale:
    name = tx.readable_tonic(tonic_pc, "minor" if mode == "minor" else "major")
    return sph.KeyScale(name, "natural minor" if mode == "minor" else "major", "passage")


def _shift_to(line: list[dict[str, Any]], semis: int) -> list[dict[str, Any]]:
    out = copy.deepcopy(line)
    for e in out:
        if e["midi"] is not None:
            e["midi"] += semis
    return out


def _nearer(semis: int) -> int:
    semis %= 12
    return semis - 12 if semis > 5 else semis


def adapt(sc: ImportedScore, plan: Mapping[str, Any]) -> tuple[ImportedScore, dict[str, Any]]:
    """The concert-pitch line ``sc`` adapted to ``plan`` (see imported_ops): (score with the passage's bars and chord symbols, report).
    Raises NotAdaptable."""
    tokens = list(plan["tokens"])
    bpb = int(plan.get("beats_per_bar") or 4)
    if Fraction(sc.beats * 4, sc.beat_type) != bpb:
        raise NotAdaptable(f"the melody is in {sc.meter} and the song is in {bpb}/4, so its bars can't line up with the chords")
    cells = _cells(tokens, bpb)
    if not cells:
        raise NotAdaptable("that part of the chart has no chords")
    for _s, _l, chord in cells:
        _tones(chord)                                   # every chord must be readable before anything is built
    total = Fraction(bpb * len(tokens))
    line, pickup_note = line_of(sc)
    L = sum((e["dur"] for e in line), Fraction(0))
    key = _key_scale(int(plan["key_pc"]), plan.get("key_mode") or "major")
    tonic_pc = (tx.PC[tx.tonic_of(sc)[0]] + tx.tonic_of(sc)[1]) % 12
    mode = plan.get("mode") or "fit"
    report: dict[str, Any] = {"notes": [pickup_note] if pickup_note else [], "changes": []}
    base = (bpb, int(plan.get("first_bar") or 1))
    if mode == "fit":
        if L > total:
            raise NotAdaptable(f"the melody is {_beats(L)} long and the passage is {_beats(total)}; ask for a longer passage, or "
                               "shorten the melody first")
        shift = _nearer(int(plan["key_pc"]) - tonic_pc)
        # a lick shorter than the passage ENDS where the passage ends, so it resolves where the song resolves (on the I / i chord)
        copies = [(total - L, _variant(_shift_to(line, shift), int(plan.get("variant") or 0) % 3, cells, total - L))]
        report["steps"] = [f"Step 1 — transposed {'up' if shift > 0 else 'down'} {abs(shift)} semitone{'s' if abs(shift) != 1 else ''} "
                           f"so the melody's key centre is {key.tonic} ({'the i chord' if plan.get('key_mode') == 'minor' else 'the I chord'})."
                           if shift else f"Step 1 — the melody is already centred on {key.tonic}; no transposition needed."]
        if L < total:
            report["notes"].append(f"The melody is {_beats(L)} long and the passage {_beats(total)}: it is placed to finish where the passage "
                                   f"finishes, so it resolves where the song resolves; the first {_beats(total - L)} are rest.")
    elif mode == "through":
        shift = _nearer(int(plan["key_pc"]) - tonic_pc)
        copies, t, k, v = [], Fraction(0), 0, int(plan.get("variant") or 0)
        while t < total:
            copies.append((t, _variant(_shift_to(line, shift), (k + v) % 3 if v else 0, cells, t)))
            t += L
            k += 1
        report["steps"] = [f"Step 1 — the melody, centred on the song's key ({key.tonic}), repeats every {_beats(L)} through the "
                           f"section ({len(copies)} time{'s' if len(copies) != 1 else ''})."]
        if t > total:
            report["notes"].append("The last repeat is cut off where the section ends.")
    elif mode == "develop":
        # M2 (2026-12-05): a longer phrase built BACKWARDS from where the passage ends, so it resolves where the song resolves:
        # the idea itself last, before it a sequence onto the chord it starts on, before that its mirror image, and so on; the first
        # piece is cut at the start of the passage when the lengths don't divide. Every note is then fitted to the chords (step 2).
        shift = _nearer(int(plan["key_pc"]) - tonic_pc)
        core = _shift_to(line, shift)
        copies, t, k = [], total - L, 0
        while t > -L:
            cp = _variant(core, (k + int(plan.get("variant") or 0)) % 3, cells, max(t, Fraction(0)))
            if t < 0:
                cp = [{**e, "onset": e["onset"] + t, "dur": e["dur"] + min(Fraction(0), e["onset"] + t)} for e in cp
                      if e["onset"] + e["dur"] + t > 0]
                cp = [{**e, "onset": max(Fraction(0), e["onset"])} for e in cp]
            copies.append((max(t, Fraction(0)), cp))
            t -= L
            k += 1
        copies.reverse()
        bars = len(tokens)
        report["steps"] = [f"Step 1 — the {_beats(L)} idea, centred on {key.tonic}, developed into {bars} bars: "
                           f"{len(copies)} pieces (the idea, a sequence onto the chord it starts on, its mirror image), ending with "
                           "the idea where the passage resolves."]
        if total % L:
            report["notes"].append(f"The first piece is shortened to {_beats(total % L)} so the phrase starts on bar {base[1]}.")
    else:                                               # each chord: the motif on every chord, moved to that chord's root
        copies = []
        for start, length, chord in cells:
            seg = [e for e in line if e["onset"] < length]
            shift = _nearer(_root_pc(chord) - tonic_pc)
            copies.append((start, _shift_to(_clip(seg, length), shift)))
        report["steps"] = [f"Step 1 — the motif is placed on each of the {len(cells)} chords, moved to that chord's root."]
        if L > min(length for _s, length, _c in cells):
            report["notes"].append("Where a chord lasts less than the motif, the motif is cut off at the chord change.")
    # place copies, voice-led: each copy at the octave closest to where the previous one ended
    full: list[dict[str, Any]] = []
    last = None
    src = [e["midi"] for e in line if e["midi"] is not None]
    anchor = sum(src) / len(src) if src else 60
    for start, cp in copies:
        notes_in = [e for e in cp if e["midi"] is not None]
        if plan.get("start") == "third" and notes_in:
            chord = chord_at_beat(cells, start + notes_in[0]["onset"])
            third = next((pc for pc, r in _tones(chord).items() if r == "3"), None)
            if third is not None:
                cp = _shift_to(cp, _nearer(third - notes_in[0]["midi"] % 12))
                notes_in = [e for e in cp if e["midi"] is not None]
        if notes_in:
            first = notes_in[0]["midi"]
            mean = sum(e["midi"] for e in notes_in) / len(notes_in)
            # stay within half an octave of the original register; inside that, the octave closest to where the line just was
            lo_c, hi_c = min(e["midi"] for e in notes_in), max(e["midi"] for e in notes_in)
            rng = plan.get("range")
            fits = [o for o in (-24, -12, 0, 12, 24) if not rng or (rng[0] <= lo_c + o and hi_c + o <= rng[1])]
            octaves = [o for o in fits if abs(mean + o - anchor) <= 7] or fits or [min((-24, -12, 0, 12, 24),
                                                                                         key=lambda o: abs(mean + o - anchor))]
            octave = min(octaves, key=lambda o: (abs(first + o - last) if last is not None else abs(mean + o - anchor)))
            cp = _shift_to(cp, octave)
        for e in cp:
            if start + e["onset"] < total:
                full.append({**e, "onset": start + e["onset"], "dur": min(e["dur"], total - start - e["onset"])})
        ns = [e for e in cp if e["midi"] is not None]
        last = ns[-1]["midi"] if ns else last
    fitted, changes = fit(full, cells, key, guide=bool(plan.get("guide")), approach=bool(plan.get("approach")), base=base,
                          rng=plan.get("range"))
    problems = verify(fitted, cells, key, base)
    if problems:
        raise NotAdaptable("the result did not pass its own check (" + "; ".join(problems[:3]) + ")")
    report["changes"] = changes
    n = sum(1 for e in fitted if e["midi"] is not None)
    report["steps"].append(f"Step 2 — fitted to the chords at their exact beats: {len(changes)} of {n} notes changed"
                           + ("." if changes else " - every note already fits."))
    return _score(sc, fitted, tokens, cells, bpb, key, plan), report


def _variant(seg: list[dict[str, Any]], v: int, cells: list[tuple[Fraction, Fraction, str]], at: Fraction) -> list[dict[str, Any]]:
    """0: the idea as it is; 1: moved so its first note is the root of the chord sounding where it starts (a sequence);
    2: its contour turned upside down around its first note (same rhythm). Step 2 then fits every note to the chords."""
    notes_in = [e for e in seg if e["midi"] is not None]
    if v == 0 or not notes_in:
        return seg
    first = notes_in[0]["midi"]
    if v == 1:
        chord = chord_at_beat(cells, at + notes_in[0]["onset"])
        return _shift_to(seg, _nearer(_root_pc(chord) - first % 12))
    return [{**e, "midi": (2 * first - e["midi"]) if e["midi"] is not None else None} for e in seg]


def _clip(seg: list[dict[str, Any]], length: Fraction) -> list[dict[str, Any]]:
    out = []
    for e in seg:
        if e["onset"] >= length:
            break
        out.append({**e, "dur": min(e["dur"], length - e["onset"])})
    return out


def _beats(q: Fraction) -> str:
    return f"{q:g} beats" if not isinstance(q, Fraction) else (f"{q.numerator} beat{'s' if q != 1 else ''}" if q.denominator == 1
                                                              else f"{float(q):g} beats")


def _score(src: ImportedScore, line: list[dict[str, Any]], tokens: list[str], cells: list[tuple[Fraction, Fraction, str]], bpb: int,
           key: sph.KeyScale, plan: Mapping[str, Any]) -> ImportedScore:
    """The adapted line as a concert-pitch score over the passage's bars: chord symbols at their exact beats, notes split and tied at
    bar lines and at chord changes so every chord symbol has a note (or rest) under it."""
    total = Fraction(bpb * len(tokens))
    cuts = sorted({s for s, _l, _c in cells} | {Fraction(bpb * i) for i in range(len(tokens) + 1)})
    events: list[tuple[Fraction, Fraction, Any, Any]] = []       # onset, dur, pitch, chord
    t = Fraction(0)
    for e in sorted(line, key=lambda x: x["onset"]):
        if e["onset"] > t:
            events.append((t, e["onset"] - t, None, None))
        if e["midi"] is None:
            events.append((e["onset"], e["dur"], None, None))
        else:
            chord = chord_at_beat(cells, e["onset"])
            name = _spell(e["midi"] % 12, chord, key)
            events.append((e["onset"], e["dur"], (name, e["midi"]), chord))
        t = e["onset"] + e["dur"]
    if t < total:
        events.append((t, total - t, None, None))
    new = copy.deepcopy(src)
    fifths = tx.key_fifths(key.tonic, "minor" if "minor" in key.tonality else "major")
    new.key_fifths = fifths if fifths is not None else 0
    new.key_mode = "minor" if "minor" in key.tonality else "major"
    new.transpose_chromatic = new.transpose_diatonic = new.transpose_octave = 0
    notes: list[ImportedNote] = []
    for onset, dur, pitch, _chord in events:
        start, end = onset, onset + dur
        pieces = []
        bounds = [c for c in cuts if start < c < end] + [end]
        s = start
        for b in bounds:
            for v in tx._pieces(b - s):
                pieces.append((s, v))
                s += v
        for k, (ps, pv) in enumerate(pieces):
            m = int(ps // bpb)
            n = ImportedNote(len(notes), m, ps - bpb * m, pv, pitch is None)
            if pitch is not None:
                name, midi = pitch
                step, acc = name[0], name[1:]
                alter = {"": 0, "#": 1, "b": -1, "##": 2, "bb": -2}.get(acc, 0)
                n.step, n.alter, n.octave = step, alter, sph.octave_for(name, midi)
                n.tie_start = k < len(pieces) - 1
                n.tie_stop = k > 0
            notes.append(n)
    new.notes = notes
    first = int(plan.get("first_bar") or 1)
    new.measures = [ImportedMeasure(i, str(first + i), Fraction(bpb), Fraction(bpb)) for i in range(len(tokens))]
    new.harmonies = [{"measure": int(s // bpb), "beat": s - bpb * int(s // bpb), "text": c} for s, _l, c in cells]
    return new
