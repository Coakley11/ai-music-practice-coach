"""Lyrical improvisation over a chord timeline (AMI M3 A2, owner 2026-12-13).

A singable line, not a drill. The line is planned phrase by phrase (four bars: statement, answer, development, cadence; two-bar
phrases for short passages):

* every phrase has an arch - it rises towards a peak about two thirds of the way through and falls to a resolution;
* the answer bar repeats the statement's rhythm and melodic shape, moved to fit its own chord (a sequence), so the line develops a
  motif instead of choosing unrelated notes for every chord;
* strong arrivals (a new bar, a chord change, a long note) land on chord tones - the third or seventh when the chord changes, the
  third or root at a cadence - chosen as the nearest such note to the line, so guide tones connect smoothly from chord to chord;
* notes between arrivals move by step through the chord's scale towards the next arrival, with a neighbour turn when there is time
  to spare and (above beginner) a half-step approach into the arrival;
* each phrase ends with a held note and a breath.

Events use the same dict form as ``melodic_motion.generate_horizontal_line`` so every later stage (written projection, ABC,
storing, revisions) is shared.
"""

from __future__ import annotations

import math
from typing import Any, Sequence

Slot = tuple[float, str]

# One bar of (beat, duration) per role and level. Only durations the engine supports (no dots or ties).
_RHYTHMS: dict[str, dict[str, list[list[Slot]]]] = {
    "beginner": {
        "statement": [[(0.0, "quarter"), (1.0, "quarter"), (2.0, "half")],
                      [(0.0, "rest_quarter"), (1.0, "quarter"), (2.0, "quarter"), (3.0, "quarter")]],
        "develop": [[(0.0, "quarter"), (1.0, "quarter"), (2.0, "quarter"), (3.0, "quarter")]],
        "cadence": [[(0.0, "half"), (2.0, "quarter"), (3.0, "rest_quarter")],
                    [(0.0, "quarter"), (1.0, "quarter"), (2.0, "quarter"), (3.0, "rest_quarter")]],
    },
    "intermediate": {
        "statement": [[(0.0, "rest_eighth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "quarter"), (3.0, "quarter")],
                      [(0.0, "quarter"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "half")],
                      [(0.0, "rest_quarter"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "eighth"), (2.5, "eighth"), (3.0, "quarter")]],
        "develop": [[(0.0, "eighth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "eighth"), (2.5, "eighth"),
                     (3.0, "quarter")],
                    [(0.0, "quarter"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "eighth"), (2.5, "eighth"), (3.0, "eighth"),
                     (3.5, "eighth")]],
        "cadence": [[(0.0, "eighth"), (0.5, "eighth"), (1.0, "quarter"), (2.0, "quarter"), (3.0, "rest_quarter")],
                    [(0.0, "half"), (2.0, "quarter"), (3.0, "rest_quarter")],
                    [(0.0, "quarter"), (1.0, "quarter"), (2.0, "quarter"), (3.0, "rest_quarter")]],
    },
    "advanced": {
        "statement": [[(0.0, "rest_eighth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "eighth"), (2.5, "eighth"),
                       (3.0, "quarter")],
                      [(0.0, "eighth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "quarter"), (3.0, "eighth"),
                       (3.5, "eighth")]],
        "develop": [[(0.0, "eighth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "eighth"), (2.5, "eighth"),
                     (3.0, "eighth"), (3.5, "eighth")],
                    [(0.0, "sixteenth"), (0.25, "sixteenth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "eighth"),
                     (2.5, "eighth"), (3.0, "quarter")]],
        "cadence": [[(0.0, "eighth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "quarter"), (3.0, "rest_quarter")],
                    [(0.0, "eighth"), (0.5, "eighth"), (1.0, "quarter"), (2.0, "quarter"), (3.0, "rest_quarter")]],
    },
}

# Swing / angular / scalar bars (4/4, every bar sums to four beats; syncopation by off-beat quarters, no ties).
_EXTRA: dict[str, dict[str, list[list[Slot]]]] = {
    "swing": {
        "statement": [[(0.0, "rest_eighth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "quarter"), (2.5, "eighth"), (3.0, "quarter")],
                      [(0.0, "eighth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "quarter"), (3.0, "rest_quarter")],
                      [(0.0, "rest_quarter"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "eighth"), (2.5, "quarter"), (3.5, "eighth")]],
        "develop": [[(0.0, "eighth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "eighth"), (2.5, "eighth"),
                     (3.0, "eighth"), (3.5, "eighth")],
                    [(0.0, "quarter"), (1.0, "eighth"), (1.5, "quarter"), (2.5, "eighth"), (3.0, "eighth"), (3.5, "eighth")]],
        "cadence": [[(0.0, "eighth"), (0.5, "quarter"), (1.5, "eighth"), (2.0, "quarter"), (3.0, "rest_quarter")],
                    [(0.0, "eighth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "half")]],
    },
    "angular": {
        "statement": [[(0.0, "quarter"), (1.0, "eighth"), (1.5, "quarter"), (2.5, "eighth"), (3.0, "rest_quarter")],
                      [(0.0, "rest_eighth"), (0.5, "quarter"), (1.5, "eighth"), (2.0, "quarter"), (3.0, "quarter")]],
        "develop": [[(0.0, "eighth"), (0.5, "eighth"), (1.0, "quarter"), (2.0, "eighth"), (2.5, "eighth"), (3.0, "quarter")],
                    [(0.0, "quarter"), (1.0, "quarter"), (2.0, "eighth"), (2.5, "quarter"), (3.5, "eighth")]],
        "cadence": [[(0.0, "eighth"), (0.5, "quarter"), (1.5, "eighth"), (2.0, "half")],
                    [(0.0, "quarter"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "quarter"), (3.0, "rest_quarter")]],
    },
    "scalar": {
        "statement": [[(0.0, "rest_eighth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "eighth"), (2.5, "eighth"),
                       (3.0, "eighth"), (3.5, "eighth")]],
        "develop": [[(0.0, "eighth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "eighth"), (2.5, "eighth"),
                     (3.0, "eighth"), (3.5, "eighth")]],
        "cadence": [[(0.0, "eighth"), (0.5, "eighth"), (1.0, "eighth"), (1.5, "eighth"), (2.0, "quarter"), (3.0, "rest_quarter")]],
    },
}


def _style_rhythms(style: str, level: str) -> dict[str, list[list[Slot]]]:
    """The bar rhythms for a style; beginners keep their simple bars in every style."""
    if level == "beginner" or style not in _EXTRA:
        return _RHYTHMS[level]
    return _EXTRA[style]


_DUR = {"whole": 4.0, "half": 2.0, "quarter": 1.0, "eighth": 0.5, "sixteenth": 0.25, "triplet_eighth": 1.0 / 3.0}


def _beats(dur: str) -> float:
    return _DUR.get(str(dur).replace("rest_", ""), 1.0)


def _level(level: str) -> str:
    low = str(level or "").lower()
    return "beginner" if "begin" in low or "easy" in low else "advanced" if "adv" in low or "hard" in low else "intermediate"


def _pc(name: str) -> int:
    from music_theory import pitch_class_from_spelled_note

    return int(pitch_class_from_spelled_note(name)) % 12


# Owner 2026-12-13 (2nd brief): do not force every line into steps - each style has its own interval habits. Costs are for a
# move of 1-2, 3-4, 5-7 and 8-9 semitones between notes that are not chord arrivals; "steps" is the share of steps the style aims at.
STYLES: dict[str, dict[str, Any]] = {
    "lyrical": {"move": (0.0, 0.35, 1.8, 4.5), "arrival": (0.0, 0.5, 2.0, 5.0), "leap_every": 2, "steps": (0.5, 0.72), "reach": 5},
    "swing": {"move": (0.25, 0.0, 0.9, 3.0), "arrival": (0.0, 0.3, 1.4, 4.0), "leap_every": 1, "steps": (0.4, 0.65), "reach": 7},
    "angular": {"move": (1.4, 0.4, 0.0, 0.6), "arrival": (0.8, 0.2, 0.0, 1.0), "leap_every": 1, "steps": (0.15, 0.4), "reach": 10},
    "scalar": {"move": (0.0, 3.0, 8.0, 12.0), "arrival": (0.0, 1.5, 6.0, 12.0), "leap_every": 0, "steps": (0.85, 1.0), "reach": 2},
}
STYLE_WORDS = (("scalar", ("scalar", "scale-wise", "scalewise", "stepwise", "scale run")),
               ("angular", ("angular", "wide interval", "wide-interval", "intervallic", "leapy", "modern", "fourths")),
               ("lyrical", ("lyrical", "ballad", "singable", "melodic", "song-like", "vocal")))

# Phrase plans (four bars). The statement's motif returns as a sequence ("answer") in different places, so phrases differ.
_PLANS = (["statement", "answer", "develop", "cadence"], ["statement", "develop", "answer", "cadence"],
          ["statement", "answer", "answer", "cadence"])
# Arch per phrase: where the peak falls (fraction of the phrase), or a falling-then-rising shape.
_SHAPES = ((0.6, False), (0.35, False), (0.8, False), (0.5, True))


def style_for(words: str, default: str = "swing") -> str:
    low = str(words or "").lower()
    for name, keys in STYLE_WORDS:
        if any(k in low for k in keys):
            return name
    return default


def phrase_roles(bars: int, seed: int = 0) -> list[tuple[int, str]]:
    """(phrase index, role) per bar: four-bar phrases (their plan varies with the phrase), a shorter phrase for a remainder."""
    roles: list[tuple[int, str]] = []
    b = 0
    p = 0
    while b < bars:
        left = bars - b
        if left >= 4:
            plan = list(_PLANS[(seed + p * (1 + seed % 2)) % len(_PLANS)]) if p % 4 != 0 else list(_PLANS[0])
        elif left == 3:
            plan = ["statement", "answer", "cadence"]
        elif left == 2:
            plan = ["statement", "cadence"]
        else:
            plan = ["cadence"]
        roles.extend((p, r) for r in plan)
        b += len(plan)
        p += 1
    return roles


class _Vocab:
    def __init__(self, chord: str, reference_key: str):
        from music_coach_ami.melodic_motion import chord_vocabulary

        v = chord_vocabulary(chord, reference_key=reference_key)
        self.chord = chord
        self.tones = [t for t in (v.get("chord_tones") or []) if t] or [v.get("root") or "C"]
        self.scale = [n for n in (v.get("scale") or []) if n] or list(self.tones)
        self.names = {_pc(n): n for n in self.scale}
        self.names.update({_pc(t): t for t in self.tones})
        self.tone_pcs = [_pc(t) for t in self.tones]
        self.scale_pcs = {_pc(n) for n in self.scale} | set(self.tone_pcs)
        self.root = self.tone_pcs[0]
        self.third = self.tone_pcs[1] if len(self.tone_pcs) > 1 else self.root
        self.fifth = self.tone_pcs[2] if len(self.tone_pcs) > 2 else self.root
        self.seventh = self.tone_pcs[3] if len(self.tone_pcs) > 3 else None

    def role_of(self, pc: int) -> str:
        if pc in self.tone_pcs:
            return "chord_tone"
        return "passing" if pc in self.scale_pcs else "approach"


def _chord_at(token: str, beat: float, bpb: float) -> str:
    from music_coach_ami.melodic_motion import _active_chord_at_beat

    return _active_chord_at_beat(str(token), beat, beats_per_bar=bpb)


def _arc(t: float, peak: float = 0.6, invert: bool = False) -> float:
    """0 at the phrase start, 1 at the peak, back to about 0.15 at the end; ``invert`` starts high, dips and rises again."""
    t = min(1.0, max(0.0, t))
    peak = min(0.9, max(0.2, peak))
    v = math.sin(math.pi * 0.5 * t / peak) if t <= peak else 0.15 + 0.85 * math.cos(math.pi * 0.5 * (t - peak) / (1 - peak))
    return 1.0 - 0.8 * v if invert else v


def _spell(pc: int, vocab: _Vocab, *, toward: str = "", below: bool = True) -> str:
    if pc in vocab.names:
        return vocab.names[pc]
    if toward:
        from music_coach_ami.melodic_motion import _chromatic_approach

        name = _chromatic_approach(toward, below=below)
        if name and _pc(name) == pc:
            return name
    from music_theory import spell_note_in_key

    return str(spell_note_in_key(pc, vocab.chord) or "C")


class LyricalLine:
    def __init__(self, timeline: Sequence[str], *, reference_key: str, level: str, low: int, high: int, seed: int = 0,
                 meter: str = "4/4", style: str = "lyrical", guide_tones: bool = False):
        self.style = style if style in STYLES else "lyrical"
        self.guide_tones = bool(guide_tones)   # "an improvisation emphasising guide tones": thirds and sevenths on every anchor
        self.cfg = STYLES[self.style]
        self.timeline = [str(t) for t in timeline]
        self.ref = reference_key
        self.lvl = _level(level)
        self.low, self.high = int(low), int(high)
        self.seed = int(seed)
        self.bpb = 4.0 if str(meter or "4/4") == "4/4" else 3.0
        self._vocab: dict[str, _Vocab] = {}

    def vocab(self, chord: str) -> _Vocab:
        if chord not in self._vocab:
            self._vocab[chord] = _Vocab(chord, self.ref)
        return self._vocab[chord]

    # ---- rhythm -------------------------------------------------------------------------------------------------------------
    def rhythm(self) -> list[dict[str, Any]]:
        lib = _style_rhythms(self.style, self.lvl)
        roles = phrase_roles(len(self.timeline), self.seed)
        motif_choice: dict[int, int] = {}
        slots: list[dict[str, Any]] = []
        statement_of: dict[int, list[Slot]] = {}
        for bar, (p, role) in enumerate(roles):
            # A A' B A: phrases 0, 1 and 3 share their motif rhythm, phrase 2 contrasts.
            family = 0 if p % 4 in (0, 1, 3) else 1
            pick = motif_choice.setdefault(family, (self.seed + family) % len(lib["statement"]))
            if family == 1 and len(lib["statement"]) > 1 and pick == motif_choice.get(0):
                pick = (pick + 1) % len(lib["statement"])
                motif_choice[1] = pick
            if role == "statement":
                bar_slots = lib["statement"][pick]
                statement_of[p] = bar_slots
            elif role == "answer":
                bar_slots = statement_of.get(p) or lib["statement"][pick]
            elif role == "develop":
                bar_slots = lib["develop"][(self.seed + p) % len(lib["develop"])]
            else:
                bar_slots = lib["cadence"][(self.seed + p) % len(lib["cadence"])]
            for beat, dur in bar_slots:
                slots.append({"bar": bar, "beat": float(beat), "dur": dur, "phrase": p, "role": role,
                              "rest": dur.startswith("rest"), "chord": _chord_at(self.timeline[bar], beat, self.bpb)})
        by_phrase: dict[int, list[int]] = {}
        for i, s in enumerate(slots):
            by_phrase.setdefault(s["phrase"], []).append(i)
        for idx in by_phrase.values():
            first_bar = slots[idx[0]]["bar"]
            span = (slots[idx[-1]]["bar"] - first_bar + 1) * self.bpb
            for i in idx:
                slots[i]["t"] = ((slots[i]["bar"] - first_bar) * self.bpb + slots[i]["beat"]) / span
        return slots

    # ---- pitch --------------------------------------------------------------------------------------------------------------
    def _range(self, pcs: Any) -> list[int]:
        want = {int(p) for p in pcs if p is not None}
        return [m for m in range(self.low, self.high + 1) if m % 12 in want]

    def _desired(self, slot: dict[str, Any], phrase_base: dict[int, int]) -> float:
        span = self.high - self.low
        lift = {"beginner": 0.45, "intermediate": 0.62, "advanced": 0.7}[self.lvl] * span
        peak, invert = _SHAPES[(self.seed + slot["phrase"] * 3) % len(_SHAPES)] if slot["phrase"] else _SHAPES[0]
        if self.style == "scalar":
            peak, invert = (0.95, False) if (slot["phrase"] + self.seed) % 2 == 0 else (0.5, True)
        return phrase_base[slot["phrase"]] + lift * _arc(slot.get("t", 0.0), peak, invert)

    def _anchor(self, slot: dict[str, Any], prev: int | None, gap: int, desired: float, *, phrase_end: bool,
                chord_changed: bool) -> int:
        v = self.vocab(slot["chord"])
        if phrase_end:
            pcs = [v.third, v.root] if self.lvl != "advanced" else [v.third, v.root, v.fifth]
        elif self.lvl == "beginner":
            pcs = [v.root, v.third, v.fifth]
        else:
            pcs = [v.third, v.seventh, v.root, v.fifth]
        best = None
        for m in self._range(pcs):
            pc = m % 12
            score = abs(m - desired) * 0.6
            if prev is not None:
                move = abs(m - prev)
                reach = 2 * (gap + 1) + 1
                if gap == 0:
                    a12, a34, a57, a89 = self.cfg["arrival"]
                    score += a12 if move <= 2 else a34 if move <= 4 else a57 if move <= 7 else a89 if move <= 9 else 12
                elif move > reach:
                    score += 3 + (move - reach)
                if move == 0:
                    score += 4.0
            if chord_changed and pc in (v.third, v.seventh):
                score -= 3.0 if self.guide_tones else 1.5
            elif self.guide_tones and pc in (v.third, v.seventh):
                score -= 1.5
            if phrase_end and pc == v.third:
                score -= 1.0
            if best is None or score < best[0]:
                best = (score, m)
        if best is None:
            return max(self.low, min(self.high, int(round(desired))))
        return best[1]

    def _fill(self, prev: int, target: int, slots: list[dict[str, Any]], desired: list[float], prev2: int | None,
              *, leap_first: bool = False) -> list[int]:
        out: list[int] = []
        p, pp = prev, prev2
        n = len(slots)
        for i, s in enumerate(slots):
            remaining = n - i
            v = self.vocab(s["chord"])
            if leap_first and i == 0 and remaining >= 3:
                # The phrase's one expressive leap: a fourth to a sixth to a chord tone, then the line turns back by step to the
                # next arrival (a singer's gap-fill). Only when the arrival lies the other way and is reachable by step.
                ups = [m for m in self._range(v.tone_pcs) if 5 <= abs(m - p) <= 9 and (target - m) * (m - p) < 0
                       and 1 <= abs(m - target) <= 2 * (remaining - 1) + 1]
                if ups:
                    m = min(ups, key=lambda x: (abs(x - desired[i]), -x))
                    out.append(m)
                    pp, p = p, m
                    continue
            reach = int(self.cfg["reach"])
            cands = [m for m in range(max(self.low, p - reach), min(self.high, p + reach) + 1) if m != p]
            pool = [m for m in cands if m % 12 in v.scale_pcs]
            short_offbeat = _beats(s["dur"]) <= 0.5 and float(s["beat"]) % 1.0 != 0.0
            if remaining == 1 and self.lvl != "beginner" and short_offbeat:
                approach = [m for m in (target - 1, target + 1) if self.low <= m <= self.high and m != p and abs(m - p) <= 3]
                pool = pool + [m for m in approach if m not in pool]
            if not pool:
                pool = cands or [p]
            best = None
            for m in pool:
                step = abs(m - p)
                c12, c34, c57, c89 = self.cfg["move"]
                score = c12 if step <= 2 else c34 if step <= 4 else c57 if step <= 7 else c89
                if float(s["beat"]) in (0.0, 2.0) and m % 12 not in v.tone_pcs:
                    score += 1.5                                       # beats 1 and 3 belong to the chord, even inside a run
                if self.style == "angular" and m % 12 not in v.tone_pcs and step > 2:
                    score += 0.8                                       # wide intervals between chord tones, not random notes
                if self.style == "scalar" and (target - p) * (m - p) < 0 and abs(target - p) > 0:
                    score += 2.5                                       # a run keeps its direction
                dist = abs(target - m)
                if dist > 2 * remaining + 1:
                    score += 3.0 + (dist - 2 * remaining)
                if remaining == 1:
                    score += 4.0 if dist == 0 else 0.0 if dist <= 2 else 2.0 if dist <= 4 else 5.0
                    if m % 12 not in v.scale_pcs:
                        score += 0.3                                   # an approach note only when it earns its place
                elif abs(target - p) > remaining and (target - p) * (m - p) < 0:
                    score += 2.0                                       # turning away when there is no time to spare
                if pp is not None and m == pp and step <= 2:
                    score += 1.6                                       # no trill-like back and forth
                score += abs(m - desired[i]) * 0.15
                if best is None or score < best[0]:
                    best = (score, m)
            m = best[1] if best else p
            out.append(m)
            pp, p = p, m
        return out

    def _sequence(self, statement: list[int], start: int, slots: list[dict[str, Any]]) -> list[int] | None:
        """The statement's interval shape from ``start``, each note nudged (at most a semitone, two for the first) onto its chord."""
        out: list[int] = []
        cur = start
        for i, s in enumerate(slots):
            want = start if i == 0 else cur + (statement[i] - statement[i - 1])
            v = self.vocab(s["chord"])
            allowed = v.tone_pcs if i == 0 or s["beat"] in (0.0, 2.0) else sorted(v.scale_pcs)
            near_all = sorted((abs(m - want), m) for m in self._range(allowed) if abs(m - want) <= 2)
            tight = [x for x in near_all if x[0] <= (2 if i == 0 else 1)]
            choice = ([x for x in tight if not out or x[1] != out[-1]] or [x for x in near_all if not out or x[1] != out[-1]]
                      or tight)
            if not choice:
                return None
            cur = choice[0][1]
            out.append(cur)
        return out

    def generate(self) -> list[dict[str, Any]]:
        slots = self.rhythm()
        span = self.high - self.low
        phrase_base: dict[int, int] = {}
        for s in slots:
            p = s["phrase"]
            if p not in phrase_base:
                # A A' B A: the repeat starts a little higher so it is a variation, the contrasting phrase higher still.
                lift = (0, 3, 4, 1)[p % 4] + (self.seed % 3) - 1
                phrase_base[p] = int(self.low + span * 0.18 + lift)
        notes = [i for i, s in enumerate(slots) if not s["rest"]]

        def is_phrase_end(k: int) -> bool:
            return k + 1 >= len(notes) or slots[notes[k + 1]]["phrase"] != slots[notes[k]]["phrase"]

        def is_anchor(k: int) -> bool:
            s = slots[notes[k]]
            prev = slots[notes[k - 1]] if k else None
            return (prev is None or prev["bar"] != s["bar"] or prev["chord"] != s["chord"] or is_phrase_end(k)
                    or (_beats(s["dur"]) >= 1.0 and s["beat"] in (0.0, 2.0)))

        def anchor_at(k: int, last: int | None, gap: int) -> int:
            s = slots[notes[k]]
            prev = slots[notes[k - 1]] if k else None
            return self._anchor(s, last, gap, self._desired(s, phrase_base), phrase_end=is_phrase_end(k),
                                chord_changed=prev is None or prev["chord"] != s["chord"])

        pitches: dict[int, int] = {}
        last: int | None = None
        last2: int | None = None
        k = 0
        while k < len(notes):
            s = slots[notes[k]]
            new_bar = k == 0 or slots[notes[k - 1]]["bar"] != s["bar"]
            if s["role"] == "answer" and new_bar:
                bar_notes = [j for j in notes[k:] if slots[j]["bar"] == s["bar"]]
                stmt_bar = next((x["bar"] for x in slots if x["phrase"] == s["phrase"] and x["role"] == "statement"), None)
                stmt = [pitches[j] for j in notes if slots[j]["bar"] == stmt_bar and j in pitches]
                if stmt and len(stmt) == len(bar_notes):
                    start = anchor_at(k, last, 0)
                    seq = self._sequence(stmt, start, [slots[j] for j in bar_notes])
                    if seq and (last is None or abs(seq[0] - last) <= 5):
                        for j, m in zip(bar_notes, seq):
                            pitches[j] = m
                        last2, last = (seq[-2] if len(seq) > 1 else last), seq[-1]
                        k += len(bar_notes)
                        continue
            if is_anchor(k):
                m = anchor_at(k, last, 0)
                pitches[notes[k]] = m
                last2, last = last, m
                k += 1
                continue
            # A run of passing notes up to the next arrival: choose that arrival first, then walk to it.
            kk = k
            while kk < len(notes) and not is_anchor(kk):
                kk += 1
            run = notes[k:kk]
            if kk < len(notes):
                target = anchor_at(kk, last, len(run))
            else:
                target = last if last is not None else int(self.low + span * 0.4)
            prev_note = slots[notes[k - 1]] if k else None
            every = int(self.cfg["leap_every"])
            leap_first = (self.lvl != "beginner" and every > 0 and prev_note is not None and slots[run[0]]["role"] == "develop"
                          and prev_note["bar"] == slots[run[0]]["bar"] and prev_note["beat"] == 0.0
                          and (slots[run[0]]["phrase"] + self.seed) % every == 0)
            filled = self._fill(last if last is not None else target, target, [slots[j] for j in run],
                                [self._desired(slots[j], phrase_base) for j in run], last2, leap_first=leap_first)
            for j, m in zip(run, filled):
                pitches[j] = m
            if filled:
                last2, last = (filled[-2] if len(filled) > 1 else last), filled[-1]
            if kk < len(notes):
                pitches[notes[kk]] = target
                last2, last = last, target
                kk += 1
            k = kk
        return self._events(slots, pitches)

    def _events(self, slots: list[dict[str, Any]], pitches: dict[int, int]) -> list[dict[str, Any]]:
        from music_coach_ami.musical_line_placement import octave_for_midi

        events: list[dict[str, Any]] = []
        sounding = [i for i in range(len(slots)) if i in pitches]
        where = {i: n for n, i in enumerate(sounding)}
        for i, s in enumerate(slots):
            base = {"duration": s["dur"], "bar_index": s["bar"], "beat": s["beat"], "chord": s["chord"]}
            if s["rest"] or i not in pitches:
                events.append({**base, "spelled": "", "octave": 0, "midi": 0, "pitch_class": None, "tone_role": "rest"})
                continue
            m = pitches[i]
            v = self.vocab(s["chord"])
            pos = where[i]
            nxt = pitches[sounding[pos + 1]] if pos + 1 < len(sounding) else None
            prv = pitches[sounding[pos - 1]] if pos else None
            role = v.role_of(m % 12)
            toward = ""
            if role == "approach" and nxt is not None:
                toward = _spell(nxt % 12, self.vocab(slots[sounding[pos + 1]]["chord"]))
            elif role == "passing" and prv is not None and nxt is not None and (m - prv) * (nxt - m) < 0:
                role = "neighbor"
            name = _spell(m % 12, v, toward=toward, below=nxt is not None and nxt > m)
            events.append({**base, "spelled": name, "octave": octave_for_midi(name, m), "midi": m, "pitch_class": m % 12,
                           "tone_role": role})
        return events


def generate_lyrical_line(timeline: Sequence[str], *, reference_key: str, level: str, low: int, high: int, seed: int = 0,
                          meter: str = "4/4", style: str = "lyrical", guide_tones: bool = False) -> list[dict[str, Any]]:
    """Several candidate lines (different motif and phrase choices) are built and the one that best fits the STYLE is kept - see
    ``line_quality.style_score`` (a lyrical line aims at mostly steps, an angular one at mostly skips; neither just minimises)."""
    from music_coach_ami.line_quality import style_score

    best = None
    for k in range(4):
        line = LyricalLine(timeline, reference_key=reference_key, level=level, low=low, high=high, seed=seed + k * 7,
                           meter=meter, style=style, guide_tones=guide_tones).generate()
        score = style_score(line, STYLES.get(style, STYLES["lyrical"])["steps"])
        if best is None or score > best[0]:
            best = (score, line)
    assert best is not None
    return best[1]
