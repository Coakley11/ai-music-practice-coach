"""Fitting a developed phrase to the song's chords without losing its shape (2026-12-17).

The note-by-note fitting moved every note to the nearest safe pitch, so a rising run became three repeated notes.
Here the whole phrase is chosen at once: each note may only be something that sounds right where it stands (a chord
tone, a colour that can be held, or a short scale step between two such notes), and among all those possibilities the
line that keeps the planned shape best is taken. Bass parts are fitted by their job: the root arrives with the chord,
and the last note leads into the next one.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Sequence

from practice_melody_model import MelodyEvent
from song_coach_harmony import HOLDABLE, chord_facts, key_facts, note_use
from song_coach_scope import harmony_events


def _pieces(events: Sequence[MelodyEvent], tokens: list[str], meter: str) -> list[dict[str, Any]]:
    """Every sounding or silent stretch with its chord; notes are cut where the chord changes under them."""
    bpb = float(harmony_events(["C"], meter=meter)[0].beats)
    timeline = harmony_events(tokens, meter=meter)
    out: list[dict[str, Any]] = []
    for event in events:
        start = event.measure * bpb + event.beat
        stop = start + event.duration_beats
        cuts = sorted({start, stop, *(h.start_beat for h in timeline if start + 1e-7 < h.start_beat < stop - 1e-7)})
        for k, (a, b) in enumerate(zip(cuts, cuts[1:])):
            h = next((x for x in timeline if x.start_beat <= a + 1e-7 < x.start_beat + x.beats), None)
            if h is None:
                raise ValueError("A generated event falls outside the harmonic timeline.")
            facts = chord_facts(h.chord) if h.chord else None
            if h.chord and facts is None:
                raise ValueError(f"The chord {h.chord} is not readable yet.")
            out.append({"event": event, "a": a, "b": b, "chord": h.chord, "facts": facts, "held": k > 0,
                        "rest": event.is_rest or facts is None, "change": abs(a - h.start_beat) < 1e-7, "bpb": bpb})
    return out


def _emit(pieces: list[dict[str, Any]], pitches: dict[int, tuple[int, str]], key: str) -> list[MelodyEvent]:
    from music_theory import spell_note_in_key

    out = []
    for i, p in enumerate(pieces):
        midi, role = pitches.get(i, (None, "rest"))
        rest = p["rest"] or midi is None
        out.append(replace(p["event"], measure=int((p["a"] + 1e-8) // p["bpb"]), beat=round(p["a"] % p["bpb"], 8),
                           duration_beats=round(p["b"] - p["a"], 8), is_rest=rest, midi=None if rest else midi,
                           pitch=None if rest else spell_note_in_key(midi % 12, key), chord=p["chord"],
                           tone_role="rest" if rest else role))
    return out


def _settle(shape: list[int], window: tuple[int, int], near: int | None) -> list[int]:
    """Move the whole shape (never single notes) to where it lies best in the comfortable register."""
    low, high = window
    home = near if near is not None else shape[0]

    def cost(by: int) -> float:
        out = sum(max(0, low - (m + by)) + max(0, (m + by) - high) for m in shape)
        return out * 3.0 + abs(shape[0] + by - home) * 0.6 + abs(by) * 0.05
    by = min(range(-24, 25), key=lambda b: (cost(b), abs(b)))
    return [max(low, min(high, m + by)) for m in shape]


def fit_line(events: Sequence[MelodyEvent], tokens: list[str], *, meter: str, key: str, window: tuple[int, int],
             level: str, near: int | None = None) -> list[MelodyEvent]:
    """The best line of allowed notes for the planned shape."""
    pieces = _pieces(events, tokens, meter)
    live = [i for i, p in enumerate(pieces) if not p["rest"]]
    if not live:
        return _emit(pieces, {}, key)
    shape = _settle([int(pieces[i]["event"].midi) for i in live], window, near)
    scale = set(key_facts(key).in_key_pcs)
    options: list[list[tuple[int, str, float]]] = []
    for n, i in enumerate(live):
        p, want = pieces[i], shape[n]
        strong = p["change"] or abs(p["a"] % p["bpb"]) < 1e-7
        short_off = p["b"] - p["a"] <= 0.5 + 1e-7 and abs(p["a"] % 1) > 1e-7
        row = []
        for reach in (6, 9, 14):
            row = []
            for m in range(max(window[0], want - reach), min(window[1], want + reach) + 1):
                tone = next((t for t in p["facts"].stable if t.pc == m % 12), None)
                if tone is not None:
                    row.append((m, "chord_tone", (-0.9 if tone.engine_role in ("3", "7") else 0.0) if strong else 0.1))
                elif note_use(p["facts"], m % 12, key=key).category in HOLDABLE:
                    row.append((m, "chord_tone", 2.2 if strong else (-0.1 if level == "Advanced" else 0.2)))
                elif short_off and m % 12 in scale:
                    row.append((m, "passing", 0.3))
            if any(r[1] == "chord_tone" for r in row):
                break
        if not any(r[1] == "chord_tone" for r in row):
            raise ValueError("No permitted note fits the selected instrument register.")
        options.append(row)

    def joined(n: int) -> bool:
        return n > 0 and live[n] == live[n - 1] + 1

    def move(n: int, before: int, now: int) -> float:
        want, real = shape[n] - shape[n - 1], now - before
        if pieces[live[n]]["held"]:
            return abs(real) * 3.0
        c = 0.4 * abs(real - want) + max(0, abs(real) - 7) * 1.0 + (0.6 if abs(real) == 6 else 0.0)
        if want and not real:
            c += 3.0
        elif want * real < 0:
            c += 4.0
        elif not want and real:
            c += 0.8
        return c
    # Best path over pairs of notes: a passing step is judged with the notes on both sides of it.
    best: dict[tuple[int, int], tuple[float, tuple[int, int] | None]] = {}
    for b, (m, role, base) in enumerate(options[0]):
        if role != "passing":
            best[(-1, b)] = (base + 0.7 * abs(m - shape[0]), None)
    history = [best]
    for n in range(1, len(live)):
        now: dict[tuple[int, int], tuple[float, tuple[int, int] | None]] = {}
        for (a, b), (cost, _) in best.items():
            mb, rb, _cb = options[n - 1][b]
            for c, (mc, rc, base) in enumerate(options[n]):
                if rc == "passing" and (not joined(n) or rb == "passing" or not 1 <= abs(mc - mb) <= 2):
                    continue
                if rb == "passing":
                    ma = options[n - 2][a][0]
                    if not joined(n) or rc == "passing" or (mc - mb) * (mb - ma) <= 0 or not 1 <= abs(mc - mb) <= 2:
                        continue
                total = cost + base + 0.7 * abs(mc - shape[n]) + move(n, mb, mc)
                if total < now.get((b, c), (1e18, None))[0]:
                    now[(b, c)] = (total, (a, b))
        if not now:
            raise ValueError("No permitted line fits these chords in the selected register.")
        best = now
        history.append(best)
    ending = [k for k in best if options[-1][k[1]][1] != "passing"] or list(best)
    state = min(ending, key=lambda k: best[k][0])
    chosen: dict[int, tuple[int, str]] = {}
    for n in range(len(live) - 1, -1, -1):
        m, role, _ = options[n][state[1]]
        chosen[live[n]] = (m, role)
        state = history[n][state][1] or state
    return _emit(pieces, chosen, key)


def fit_bass(events: Sequence[MelodyEvent], tokens: list[str], *, meter: str, key: str, window: tuple[int, int],
             anchor: int, near: int | None = None) -> list[MelodyEvent]:
    """``event.midi - anchor`` is a place above the root: 0 root, 4 third, 7 fifth, 9/10 sixth or seventh, 12 octave."""
    pieces = _pieces(events, tokens, meter)
    live = [i for i, p in enumerate(pieces) if not p["rest"]]
    chosen: dict[int, tuple[int, str]] = {}
    low, high = window
    last = near if near is not None else low + (high - low) // 3

    def at(pc: int, around: int) -> int:
        return min((m for m in range(low, high + 1) if m % 12 == pc % 12), key=lambda m: (abs(m - around), m))
    for n, i in enumerate(live):
        p, facts = pieces[i], pieces[i]["facts"]
        place = int(p["event"].midi) - anchor
        root = facts.root_pc
        roles = {t.engine_role: t.pc for t in facts.stable}
        following = pieces[live[n + 1]] if n + 1 < len(live) else None
        leads = following is not None and following["change"] and following["chord"] != p["chord"] and abs(following["a"] - p["b"]) < 1e-6
        if p["change"]:
            from song_coach_harmony import chord_facts as _facts  # noqa: F401  (slash chords keep their own bass)

            pc = _bass_pc(facts)
            m = at(pc, last if abs(at(pc, last) - last) <= 7 else low + (high - low) // 3)
        elif p["held"]:
            m = last if note_use(facts, last % 12, key=key).category in HOLDABLE else at(root, last)
        elif leads:
            target = at(_bass_pc(following["facts"]), last)
            near_by = [m for m in range(max(low, target - 2), min(high, target + 2) + 1)
                       if m != target and note_use(facts, m % 12, key=key).category in HOLDABLE]
            if p["b"] - p["a"] <= 0.5 + 1e-7 and abs(p["a"] % 1) > 1e-7 and target - 1 >= low:
                chosen[i] = (target - 1, "approach")
                last = target - 1
                continue
            m = min(near_by, key=lambda x: (abs(x - target), abs(x - last))) if near_by else at(roles.get("5", root), last)
        else:
            wanted = {4: "3", 7: "5", 9: "6", 10: "7", 11: "7"}.get(place % 12)
            pc = roles.get(wanted or "", None)
            if place % 12 in (2, 5, 9) and pc is None:
                cand = (root + place) % 12
                pc = cand if note_use(facts, cand, key=key).category in HOLDABLE else roles.get("5", root)
            pc = root if place % 12 == 0 or pc is None else pc
            base = at(root, low + (high - low) // 3)
            m = at(pc, min(high, base + max(0, place)) if place >= 0 else last)
        chosen[i] = (m, "chord_tone")
        last = m
    return _emit(pieces, chosen, key)


def _bass_pc(facts: Any) -> int:
    """The charted bass of a slash chord when it is a chord tone, else the root."""
    name = str(getattr(facts, "bass", "") or "")
    if name:
        try:
            from music_theory import note_to_pc

            pc = int(note_to_pc(name)) % 12
            if facts.tone_for_pc(pc) is not None:
                return pc
        except Exception:
            pass
    return int(facts.root_pc)


__all__ = ["fit_bass", "fit_line"]
