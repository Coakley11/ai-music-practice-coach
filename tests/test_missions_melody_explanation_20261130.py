"""Missions — "How the line grows from a starting idea" (2026-11-30).

A Harder Mission example is a developed line: a starting idea (internally the "seed") whose notes
come back in order, plus new connecting notes. The explanation must say that in musician language
and every claim must hold against the finished melody and the chord sounding at each note:

- the starting idea's notes are named in order and are really in the line;
- each chord lists the notes in PLAYED order, new notes marked;
- every new note's function (chord tone / passing tone / neighbour tone / enclosure / chromatic
  approach / neutral wording) is true of the actual notes and chord;
- the resolution lines are true of the notes at each change;
- no unexplained internal words ("seed", "kept") reach the player.

Examples are made through the same path the Missions page uses: ``generate_mission_span_example``
(Harder → ``develop_span_motif``), ``span_example_projection`` and ``explain_span_motif`` with
``seed_motif=None``.
"""

from __future__ import annotations

import logging
import re
import unittest
from fractions import Fraction

from harmonic_span_analyzer import analyze_harmonic_spans
from melodic_pattern_engine import build_context
from melodic_rhythm_engine import events_from_json
from mission_span_engine import MISSIONS_BY_ID, generate_mission_span_example
from mission_span_ui import span_example_projection
from span_motif_explain import DEVELOPMENT_HEADING, explain_span_motif, explanation_markdown

logging.disable(logging.CRITICAL)

# (chords, key) — major ii–V–I and minor ii–V–i with m7♭5.
SPANS = [
    (["Dm7", "G7", "Cmaj7"], "C"),
    (["Gm7", "C7", "Fmaj7"], "F"),
    (["Cm7", "F7", "Bbmaj7"], "Bb"),
    (["Em7b5", "A7", "Dm7"], "Dm"),
    (["Dm7b5", "G7", "Cm7"], "Cm"),
    (["Bm7b5", "E7", "Am7"], "Am"),
]
LEVELS = ("Intermediate", "Advanced")
IDEAS = (0, 1, 2)

# Interval(s) above the chord root each named chord-tone degree may be.
DEGREE_SEMITONES = {
    "root": {0}, "3rd": {3, 4}, "major 3rd": {4}, "♭5": {6}, "5th": {7}, "♯5": {8},
    "6th": {9}, "7th": {9, 10, 11}, "♭7": {10}, "major 7th": {11},
}
JARGON = re.compile(r"\b(seed|kept)\b", re.IGNORECASE)


def pretty(n: str) -> str:
    return n[:1] + n[1:].replace("#", "♯").replace("b", "♭")


def _span(chords, key):
    rows = [("A", list(chords) + ["A7"], list(chords) + ["A7"])]
    found = analyze_harmonic_spans(rows, key_center=key, length=3, source_id="t")
    return next(s for s in found if list(s.chords) == list(chords))


_ALTO = {"Dm7": "Bm7", "G7": "E7", "Cmaj7": "Amaj7"}  # concert C → Alto Sax written A (+9 semitones)


def _alto(chord: str) -> str:
    return _ALTO.get(chord, chord)


def mission_examples():
    """(label, shown motif, chords, abc key) exactly as the Missions page explains them."""
    mission = MISSIONS_BY_ID["ii_v_i_resolution"]
    for chords, key in SPANS:
        sp = _span(chords, key)
        assert sp.relationship == "ii_V_I", (chords, sp.relationship)
        for level in LEVELS:
            for idea in IDEAS:
                ex = generate_mission_span_example(mission, sp, level=level, variant="harder", style="jazz",
                                                   idea=idea, instrument="Alto Sax")
                shown, shown_chords, abc_key, _ = span_example_projection(
                    ex, sp, concert_key=key, chart_key=key, project=lambda c: c)
                yield f"{key} {level} idea {idea}", shown, shown_chords, abc_key
    # One written-key (Alto Sax) projection: concert C → written A.
    sp = _span(["Dm7", "G7", "Cmaj7"], "C")
    ex = generate_mission_span_example(mission, sp, level="Advanced", variant="harder", style="jazz", idea=0,
                                       instrument="Alto Sax")
    shown, shown_chords, abc_key, _ = span_example_projection(ex, sp, concert_key="C", chart_key="A", project=_alto)
    yield "C→A alto", shown, shown_chords, abc_key


def _chord_at_onsets(m):
    """The chord sounding at each note's onset, from the timeline's own start / end beats."""
    evs = [e for e in events_from_json(m["rhythm_events"]) if not e.rest]
    out = []
    for e in evs:
        ci = next(i for i, t in enumerate(m["chord_timeline"])
                  if Fraction(t["start"]) <= e.onset < Fraction(t["end"]))
        out.append(ci)
    return out


class _Checks:
    def __init__(self, tc: unittest.TestCase, label, m, chords, key):
        self.tc, self.label, self.m, self.key = tc, label, m, key
        self.chords = list(chords)
        self.midis = [int(x) for x in m["midi"]]
        self.names = [pretty(n) for n in m["notes"]]
        self.cis = [int(c) for c in m["note_chord_index"]]
        self.ctxs = [build_context(key, c) for c in self.chords]

    def ctx(self, k):
        return self.ctxs[self.cis[k]]

    def sym(self, k):
        return pretty(self.chords[self.cis[k]])

    def degree_holds(self, degree: str, chord_index: int, pc: int):
        ctx = self.ctxs[chord_index]
        self.tc.assertIn(degree, DEGREE_SEMITONES, (self.label, degree))
        self.tc.assertIn((pc - ctx.chord_pcs[0]) % 12, DEGREE_SEMITONES[degree], (self.label, degree, pc))
        self.tc.assertIn(pc, ctx.chord_pcs, (self.label, degree, pc))


class TestMissionsDevelopmentExplanation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.examples = []
        for label, m, chords, key in mission_examples():
            expl = explain_span_motif(m, key=key, chords=chords, seed_motif=None)
            cls.examples.append((label, m, chords, key, expl, explanation_markdown(expl)))

    def test_every_harder_example_is_explained_under_the_new_heading_without_jargon(self) -> None:
        self.assertGreaterEqual(len(self.examples), len(SPANS) * len(LEVELS) * len(IDEAS))
        for label, m, _chords, _key, expl, md in self.examples:
            self.assertTrue(m.get("seed_note_indices"), label)
            self.assertTrue(expl["development"], label)
            text = "\n".join(md)
            self.assertIn(DEVELOPMENT_HEADING, text)
            self.assertEqual(DEVELOPMENT_HEADING, "**How the line grows from a starting idea**")
            self.assertNotIn("Where the seed is", text)
            self.assertIsNone(JARGON.search(text), (label, JARGON.search(text)))
            dev = next(b for b in md if b.startswith(DEVELOPMENT_HEADING))
            self.assertIn("Starting idea:", dev)
            self.assertIn("New notes are in brackets", dev)

    def test_the_starting_idea_is_named_in_order_and_is_in_the_line(self) -> None:
        for label, m, chords, key, expl, _md in self.examples:
            c = _Checks(self, label, m, chords, key)
            intro = expl["development"][0]
            self.assertEqual(intro["kind"], "intro")
            idx = intro["starting_idea_indices"]
            self.assertEqual(idx, sorted(m["seed_note_indices"]), label)  # in played order, every one
            self.assertEqual(idx, sorted(set(idx)))
            self.assertEqual(intro["starting_idea"], [c.names[k] for k in idx], label)
            self.assertIn("Starting idea: " + " – ".join(intro["starting_idea"]) + ".", intro["text"])

    def test_each_chord_lists_the_played_notes_in_order_with_new_notes_marked(self) -> None:
        for label, m, chords, key, expl, _md in self.examples:
            c = _Checks(self, label, m, chords, key)
            seed = set(m["seed_note_indices"])
            blocks = [d for d in expl["development"] if d["kind"] == "chord"]
            self.assertEqual([b["chord_index"] for b in blocks], list(range(len(m["chord_timeline"]))))
            played = [n["index"] for b in blocks for n in b["notes"]]
            self.assertEqual(played, list(range(len(c.midis))), label)  # every note, in played order
            self.assertEqual(c.cis, _chord_at_onsets(m), label)  # each note's chord is the chord at its beat
            for b in blocks:
                expect = " – ".join(c.names[n["index"]] if n["index"] in seed else f"({c.names[n['index']]})"
                                    for n in b["notes"])
                self.assertIn(expect, b["text"], label)
                self.assertTrue(b["text"].startswith(pretty(chords[b["chord_index"]]) + " ("), b["text"])
                for n in b["notes"]:
                    self.assertEqual(n["name"], c.names[n["index"]])
                    self.assertEqual(n["new"], n["index"] not in seed)
                self.assertEqual([x["index"] for x in b["new_notes"]], [n["index"] for n in b["notes"] if n["new"]])

    def test_every_new_note_function_is_true_of_the_melody_and_chord(self) -> None:
        seen = set()
        for label, m, chords, key, expl, _md in self.examples:
            c = _Checks(self, label, m, chords, key)
            for b in (d for d in expl["development"] if d["kind"] == "chord"):
                self.assertEqual(len(b["lines"]), len(b["new_notes"]))
                for nn, line in zip(b["new_notes"], b["lines"]):
                    k, text = nn["index"], nn["text"]
                    self.assertEqual(line, f"{c.names[k]} (new): {text}")
                    self._check_note(c, k, nn["function"], text)
                    seen.add(nn["function"])
        # The examples exercise the main musical functions, not one easy case.
        self.assertTrue({"chord_tone", "passing", "neighbour", "enclosure"} <= seen, seen)

    def _check_note(self, c: _Checks, k: int, code: str, text: str) -> None:
        x, pc, ctx = c.midis[k], c.midis[k] % 12, c.ctx(k)
        prev = c.midis[k - 1] if k > 0 else None
        nxt = c.midis[k + 1] if k + 1 < len(c.midis) else None
        where = (c.label, k, c.names[k], c.sym(k), text)
        # The words the player reads are checked, whatever code produced them.
        mt = re.match(r"chord tone \((\S+(?: \S+)?) of (\S+)\)", text)
        if text.startswith("chord tone"):
            self.assertEqual(code, "chord_tone", where)
            self.assertIsNotNone(mt, where)
            self.assertEqual(mt.group(2), c.sym(k), where)
            c.degree_holds(mt.group(1), c.cis[k], pc)
        else:
            self.assertNotIn(pc, ctx.chord_pcs, where)
        if "passing tone" in text:
            self.assertEqual(code, "passing", where)
            self.assertNotIn(pc, ctx.chord_pcs, where)
            self.assertTrue(1 <= abs(x - prev) <= 2 and 1 <= abs(nxt - x) <= 2, where)
            self.assertGreater((x - prev) * (nxt - x), 0, where)  # same direction
            self.assertIn(f"connects {c.names[k - 1]} and {c.names[k + 1]}", text)
            self.assertEqual("chromatic passing" in text, pc not in ctx.scale_pcs, where)
            self.assertIn("moving up" if x > prev else "moving down", text)
        if "neighbour tone" in text:
            self.assertEqual(code, "neighbour", where)
            self.assertEqual(prev, nxt, where)  # away and straight back to the same pitch
            self.assertTrue(1 <= abs(x - prev) <= 2, where)
            self.assertIn("upper" if x > prev else "lower", text)
        if "surrounds" in text:
            me = re.search(r"with (\S+) it surrounds (\S+) \((\S+(?: \S+)?) of (\S+)\)", text)
            self.assertIsNotNone(me, where)
            # The named partner sits right beside this note and the named target right after the pair;
            # the two notes are a step above and a step below it.
            pairs = []
            for partner in (k - 1, k + 1):
                target = max(k, partner) + 1
                if partner < 0 or target >= len(c.midis):
                    continue
                if c.names[partner] != me.group(1) or c.names[target] != me.group(2):
                    continue
                t = c.midis[target]
                a, b = c.midis[min(k, partner)], c.midis[max(k, partner)]
                if 1 <= abs(a - t) <= 2 and 1 <= abs(b - t) <= 2 and (a - t) * (b - t) < 0:
                    pairs.append(target)
            self.assertTrue(pairs, where)
            target = pairs[0]
            self.assertEqual(me.group(4), pretty(c.chords[c.cis[target]]), where)
            c.degree_holds(me.group(3), c.cis[target], c.midis[target] % 12)
        if code == "enclosure":
            self.assertIn("enclosure", text)
            self.assertIn("surrounds", text)
        if "chromatic approach" in text:
            self.assertEqual(code, "chromatic_approach", where)
            self.assertNotIn(pc, ctx.scale_pcs, where)
            self.assertEqual(abs(nxt - x), 1, where)
            self.assertIn(nxt % 12, c.ctxs[c.cis[k + 1]].chord_pcs, where)
            self.assertIn("below" if x < nxt else "above", text)
        if code == "other":
            for word in ("passing", "neighbour", "enclosure", "chord tone (", "approach"):
                self.assertNotIn(word, text, where)
            self.assertTrue("not a chord tone" in text or text.startswith("a chromatic note"), where)
            if text.startswith("a chromatic note"):
                self.assertNotIn(pc, ctx.scale_pcs, where)
            elif "an altered tension" not in text:
                self.assertIn(pc, ctx.scale_pcs, where)
            if prev is not None:
                self._check_motion(text, prev, x, f"from {c.names[k - 1]}", where)
            if nxt is not None:
                self._check_motion(text, x, nxt, f"to {c.names[k + 1]}", where)

    def _check_motion(self, text, a, b, tail, where):
        sizes = {"a half step": 1, "a whole step": 2, "a minor 3rd": 3, "a major 3rd": 4, "a 4th": 5, "a tritone": 6,
                 "a 5th": 7, "a minor 6th": 8, "a major 6th": 9, "a minor 7th": 10, "a major 7th": 11, "an octave": 12}
        mm = re.search(r"(steps|leaps) (up|down) (a [a-z0-9 ]+?|an octave) " + re.escape(tail), text)
        if a == b:
            self.assertIn("repeats " + tail, text, where)
            return
        self.assertIsNotNone(mm, (where, tail))
        self.assertEqual(mm.group(2), "up" if b > a else "down", where)
        self.assertEqual(sizes[mm.group(3)], abs(b - a), where)
        self.assertEqual(mm.group(1), "steps" if abs(b - a) <= 2 else "leaps", where)

    def test_resolution_lines_hold_at_each_change(self) -> None:
        for label, m, chords, key, expl, _md in self.examples:
            c = _Checks(self, label, m, chords, key)
            changes = [d for d in expl["development"] if d["kind"] == "change"]
            tl = m["chord_timeline"]
            self.assertEqual([d["chord_index"] for d in changes], list(range(1, len(tl))))
            for d in changes:
                i = d["chord_index"]
                p_idx, t_idx = int(tl[i - 1]["last_note"]), int(tl[i]["first_note"])
                self.assertEqual((d["from_index"], d["to_index"]), (p_idx, t_idx))
                text = d["text"]
                b_sym, a_sym = pretty(chords[i]), pretty(chords[i - 1])
                head = f"Resolution into {b_sym}: " if i == len(tl) - 1 else f"Into {b_sym}: "
                self.assertTrue(text.startswith(head), text)
                p, t = c.midis[p_idx], c.midis[t_idx]
                self.assertIn(f"{c.names[p_idx]} (", text)
                where = (label, text)
                if p != t:
                    self._check_motion(text, p, t, f"to {c.names[t_idx]}", where)
                mt = re.search(re.escape(f"to {c.names[t_idx]} (") + r"(\S+(?: \S+)?) of (\S+)\)", text)
                if mt and t % 12 in c.ctxs[i].chord_pcs:
                    self.assertEqual(mt.group(2), b_sym)
                    c.degree_holds(mt.group(1), i, t % 12)
                mp = re.search(re.escape(f"{c.names[p_idx]} (") + r"(\S+(?: \S+)?) of (\S+)\)", text)
                if mp and p % 12 in c.ctxs[i - 1].chord_pcs:
                    self.assertEqual(mp.group(2), a_sym)
                    c.degree_holds(mp.group(1), i - 1, p % 12)
                if "guide-tone resolution" in text:
                    a_ctx = c.ctxs[i - 1]
                    prev_notes = list(range(int(tl[i - 1]["first_note"]), p_idx + 1))[-3:]
                    sevenths = [k for k in prev_notes if c.midis[k] % 12 in a_ctx.chord_pcs
                                and (c.midis[k] - a_ctx.chord_pcs[0]) % 12 in (9, 10, 11)]
                    self.assertTrue(sevenths, where)
                    self.assertLessEqual(abs(c.midis[sevenths[-1]] - t), 2, where)
                    self.assertIn((t - c.ctxs[i].chord_pcs[0]) % 12, (3, 4), where)
                if "encloses" in text:
                    a, b = c.midis[p_idx - 1], p
                    self.assertTrue(1 <= abs(a - t) <= 2 and 1 <= abs(b - t) <= 2 and (a - t) * (b - t) < 0, where)
                if "chromatic approach" in text:
                    self.assertEqual(abs(t - p), 1, where)
                    self.assertNotIn(p % 12, c.ctxs[i - 1].scale_pcs, where)
                if "leading tone" in text:
                    self.assertEqual(t - p, 1, where)
                if "is the dominant (V) of" in text:
                    self.assertEqual(c.ctxs[i - 1].quality, "dom", where)
                    self.assertEqual((c.ctxs[i].chord_pcs[0] - c.ctxs[i - 1].chord_pcs[0]) % 12, 5, where)
                if i == len(tl) - 1:
                    end = len(c.midis) - 1
                    me = re.search(r"The line ends on (\S+), (?:the (\S+(?: \S+)?) of|a chromatic note against) (\S+)\.$", text)
                    self.assertIsNotNone(me, text)
                    self.assertEqual(me.group(1), c.names[end])
                    self.assertEqual(me.group(3), pretty(chords[c.cis[end]]))
                    if me.group(2) is None:
                        self.assertNotIn(c.midis[end] % 12, c.ctxs[c.cis[end]].scale_pcs)
                    elif c.midis[end] % 12 in c.ctxs[c.cis[end]].chord_pcs:
                        c.degree_holds(me.group(2), c.cis[end], c.midis[end] % 12)

    def test_added_chromatic_notes_are_spelled_by_their_direction(self) -> None:
        from span_motif_engine import _ctx

        for label, m, chords, key, _expl, _md in self.examples:
            c = _Checks(self, label, m, chords, key)
            coloured = {int(x["chord_index"]) for x in m.get("advanced_colors") or []}
            for k in range(len(c.midis) - 1):
                if c.cis[k] in coloured:  # a colour scale keeps its own spelling
                    continue
                ctx = _ctx(key, chords[c.cis[k]])
                if ctx.name_for_pc(c.midis[k] % 12):
                    continue  # a scale note keeps the chord-scale spelling
                step = c.midis[k + 1] - c.midis[k]
                if step == 1:
                    self.assertNotIn("♭", c.names[k], (label, k, c.names))
                if step == -1:
                    self.assertNotIn("♯", c.names[k], (label, k, c.names))


class TestChromaticRespelling(unittest.TestCase):
    def test_rising_chromatic_added_note_is_a_sharp_and_falling_a_flat(self) -> None:
        from melodic_rhythm_engine import RhythmEvent
        from span_motif_engine import _ctx, _Item, _Note, _respell_added_chromatics

        ctx = _ctx("C", "Cmaj7")

        def items(midis, names):
            return [_Item(_Note(mi, nm, "scale", 0, "cell"), RhythmEvent(Fraction(j), Fraction(1), Fraction(1)),
                          None if j == 1 else j, "passing") for j, (mi, nm) in enumerate(zip(midis, names))]

        up = _respell_added_chromatics(items([60, 61, 62], ["C", "Db", "D"]), [ctx], {}, 1)
        self.assertEqual([x.note.name for x in up], ["C", "C#", "D"])
        down = _respell_added_chromatics(items([62, 61, 60], ["D", "C#", "C"]), [ctx], {}, 1)
        self.assertEqual([x.note.name for x in down], ["D", "Db", "C"])
        # Scale notes keep the chord-scale spelling.
        same = _respell_added_chromatics(items([62, 64, 65], ["D", "E", "F"]), [ctx], {}, 1)
        self.assertEqual([x.note.name for x in same], ["D", "E", "F"])


class TestMissionCardSaysWhatBoldMeans(unittest.TestCase):
    def test_developed_mission_card_explains_bold_notes_and_uses_the_new_heading(self) -> None:
        from improvisation_intelligence_ui import _render_span_motif_card

        class _St:
            def __init__(self):
                self.text = []

            def markdown(self, body, **_kw):
                self.text.append(str(body))

            def caption(self, body, **_kw):
                self.text.append(str(body))

        sp = _span(["Em7b5", "A7", "Dm7"], "Dm")
        ex = generate_mission_span_example(MISSIONS_BY_ID["ii_v_i_resolution"], sp, level="Intermediate",
                                           variant="harder", style="jazz", idea=0, instrument="Alto Sax")
        shown, chords, abc_key, _ = span_example_projection(ex, sp, concert_key="Dm", chart_key="Dm",
                                                            project=lambda c: c)
        st = _St()
        _render_span_motif_card(st, shown, key=abc_key, chords=chords, seed_motif=None, concert=ex["motif"])
        text = "\n".join(st.text)
        self.assertIn("Bold notes are the line's starting idea", text)
        self.assertIn(DEVELOPMENT_HEADING, text)
        self.assertNotIn("Where the seed is", text)
        first = pretty(shown["notes"][shown["seed_note_indices"][0]])
        self.assertIn(f"**{first}**", text)


if __name__ == "__main__":
    unittest.main()
