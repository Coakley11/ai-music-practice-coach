"""Timed musical applications of ideas, distinct from the immutable source.

Reuses Practice Melody's composer, event schema, registers and expression marks.
Each phrase has its own deterministic seed: extending a passage keeps all earlier
events byte-for-byte. No audio or global caches, no canonical-context writes.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from typing import Any

from practice_melody_model import MelodyEvent
from song_coach_form import Passage, development_path, form_bars
from song_coach_harmony import HOLDABLE, chord_facts, note_use
from song_coach_idea import MusicalIdea
from song_coach_scope import harmony_events

VERSION = "idea-development-14"
MAX_DEVELOPMENT_BARS = 256  # bounds persisted events and browser score size, not an audio allocation


@dataclass(frozen=True)
class DevelopedPhrase:
    start: int
    end: int
    role: str
    boundary_reason: str
    events: tuple[MelodyEvent, ...]  # measure offsets relative to this phrase
    decisions: tuple[str, ...]
    challenge: str
    rhythmic_events: tuple[MelodyEvent, ...] = ()  # audible intermediate, before chord fitting

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Development:
    signature: str
    phrases: tuple[DevelopedPhrase, ...]
    start: int
    end: int
    level: str
    focus: str
    groove: str
    instrument: str
    written_offset: int
    limitations: tuple[str, ...] = ()
    direction: str = "Develop"

    @property
    def content_signature(self) -> str:
        """Audio identity includes written versus deliberately unwritten music.

        The generation signature intentionally excludes the end bar and content
        so continuation can retain its opening. It alone cannot key audio.
        """
        return _digest([(p.start, p.end, p.role, [e.to_dict() for e in p.events]) for p in self.phrases])

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Development":
        if not isinstance(raw, dict) or len(json.dumps(raw, allow_nan=False)) > 2000000:
            raise ValueError("Saved development could not be read.")
        if not 1 <= int(raw["start"]) <= int(raw["end"]) or int(raw["end"]) - int(raw["start"]) >= MAX_DEVELOPMENT_BARS:
            raise ValueError("Saved passage is outside the supported range.")
        if not isinstance(raw.get("phrases"), (list, tuple)) or not 1 <= len(raw["phrases"]) <= MAX_DEVELOPMENT_BARS:
            raise ValueError("Saved phrases could not be read.")
        if not all(isinstance(p, dict) for p in raw["phrases"]):
            raise ValueError("Saved phrases could not be read.")
        if sum(len(p.get("events", ())) + len(p.get("rhythmic_events", ())) for p in raw["phrases"]) > 16384:
            raise ValueError("Saved music exceeds the event limit.")
        phrases = tuple(DevelopedPhrase(int(p["start"]), int(p["end"]), str(p["role"]), str(p["boundary_reason"]),
                          tuple(MelodyEvent.from_dict(e) for e in p["events"]), tuple(p["decisions"]), p["challenge"],
                          tuple(MelodyEvent.from_dict(e) for e in p.get("rhythmic_events", ())))
                        for p in raw["phrases"])
        return cls(**{**raw, "start": int(raw["start"]), "end": int(raw["end"]),
                      "phrases": phrases, "limitations": tuple(raw.get("limitations", ()))})


METHODOLOGY = {
    "Beginner": ("Learn to improvise", "Start with four bars or a longer phrase. Keep a recognizable idea, leave space, and connect its ending to the next chord."),
    "Intermediate": ("Connect musical phrases", "Shape a question and an answer. Retain a rhythm or contour while changing the ending to follow the harmony."),
    "Advanced": ("Compose an improvisational arc", "Choose a section or the song form. Develop, contrast and recall material at harmonic and structural boundaries; density alone is not development."),
}


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()[:24]


def generation_signature(ctx: Any, *, level: str, focus: str, groove: str, instrument: str,
                         written_offset: int, idea: MusicalIdea | None, nonce: int = 0, direction: str = "Develop") -> str:
    # Excludes the selected end bar: extension preserves earlier phrases. Playback
    # tempo is an active-song practice setting; changing it preserves the phrase.
    return _digest([VERSION, ctx.fingerprint, getattr(ctx, "form_sections", ()), level, focus, groove,
                    instrument, written_offset, idea.idea_id if idea else "", nonce, direction])


def _concert_pitches(motif: Any, projected: str, key: str) -> list[int] | None:
    """Sounding pitches of an example that is shown in a written or capo key.

    The example keeps its concert note names next to the projected ones. The pitches are brought back by the
    distance between the two keys only when every single note then agrees with its stored concert name; otherwise
    None, and the source is refused as before instead of being guessed.
    """
    from improvisation_motif import _midi_from_note
    from music_theory import semitone_distance

    midi, names = list(motif.get("midi") or []), list(motif.get("_concert_notes") or [])
    if not midi or len(names) != len(midi):
        return None
    steps = int(semitone_distance(key, projected) or 0)
    wanted = [_midi_from_note(str(n), 4) % 12 for n in names]
    for shift in dict.fromkeys((-steps, 12 - steps, 0)):
        moved = [int(m) + shift for m in midi]
        if all(m % 12 == w for m, w in zip(moved, wanted)):
            return moved
    return None


def source_events(idea: MusicalIdea, beats_per_bar: float) -> tuple[MelodyEvent, ...]:
    """Decode explicit events or registered legacy symbols, without guessed timing."""
    motif = idea.original.get("motif", idea.original)
    projected = motif.get("_projected_display_key") or motif.get("projected_chart_key")
    concert = _concert_pitches(motif, str(projected), idea.key) if projected and projected != idea.key and idea.key else None
    if projected and projected != idea.key and concert is None:
        raise ValueError("This imported source contains written/shape pitches without a verified concert-register snapshot. Switch the source to concert charts and send it again. Its original remains preserved.")
    midi = concert or motif.get("midi") or []
    rhythm = motif.get("rhythm_events") or []
    # Motifs and Missions count quarter notes; coaching counts the bar's own pulses (eighths in 6/8).
    source_meter = str(motif.get("meter") or (motif.get("rhythm_meta") or {}).get("meter") or "")
    per_quarter = 2.0 if source_meter.endswith("/8") else 1.0
    if midi and not rhythm and motif.get("rhythm_symbols"):
        # Normal single-chord Motifs still use the shared legacy symbol format.
        # Match its notation's bar-padding policy, retaining the original payload.
        from improvisation_motif import _RHYTHM_BEATS
        symbols = motif["rhythm_symbols"]
        if len(symbols) != len(midi) or any(str(s) not in _RHYTHM_BEATS for s in symbols):
            raise ValueError("The source's rhythm symbols and pitches cannot be decoded without guessing.")
        onset = 0.
        for index, symbol in enumerate(symbols):
            duration = float(_RHYTHM_BEATS[str(symbol)]) * per_quarter
            within = onset % beats_per_bar
            if within > 1e-7 and within + duration > beats_per_bar + 1e-7:
                padding = beats_per_bar - within
                rhythm.append({"on": onset, "dur": padding, "rest": True})
                onset += padding
            rhythm.append({"on": onset, "dur": duration, "n": index, "rest": str(symbol) in {"z", "Z"}})
            onset += duration
        if onset % beats_per_bar > 1e-7:
            rhythm.append({"on": onset, "dur": beats_per_bar - onset % beats_per_bar, "rest": True})
        per_quarter = 1.0                               # already in pulses
    if not midi or not rhythm:
        return ()
    out: list[MelodyEvent] = []
    note_index = 0
    from music_theory import spell_note_in_key
    for row in rhythm:
        onset, duration = float(Fraction(str(row["on"]))) * per_quarter, float(Fraction(str(row["dur"]))) * per_quarter
        if not math.isfinite(onset + duration) or onset < 0 or duration <= 0:
            raise ValueError("The imported idea contains invalid timing.")
        if onset + duration > MAX_DEVELOPMENT_BARS * beats_per_bar:
            raise ValueError("The imported idea exceeds the supported musical span.")
        rest = bool(row.get("rest"))
        index = row.get("n")
        if not rest:
            index = note_index if index is None else int(index)
            if not 0 <= index < len(midi) or not 0 <= int(midi[index]) <= 127:
                raise ValueError("The imported pitches and rhythm disagree.")
            pitch = int(midi[index])
            note_index += 1
        else:
            pitch = None
        # Split at measure boundaries for notation; no pitch or duration is lost.
        while duration > 1e-8:
            measure = int((onset + 1e-8) // beats_per_bar)
            beat = onset - measure * beats_per_bar
            length = min(duration, beats_per_bar - beat)
            out.append(MelodyEvent(measure, round(beat, 8), round(length, 8), rest,
                       None if rest else spell_note_in_key(pitch % 12, idea.key or "C"), pitch,
                       tone_role="rest" if rest else "chord_tone"))
            duration -= length
            onset += length
    return tuple(out)


def _constraints(idea: MusicalIdea | None) -> dict[str, Any]:
    if idea is None:
        return {}
    rules = dict(idea.constraints)
    if idea.source == "mission":
        from song_coach_idea import source_mission_constraints
        # Recheck immutable source metadata, including old saved transfers.
        # A legacy label-only mapping must not relax a stricter span or variant.
        source_rules=source_mission_constraints(idea.objective,idea.original)
        if idea.original.get("mission_id") or source_rules.get("mission_variant"):
            rules.update(source_rules)
    allowed = {"quarter_notes_only", "chord_tones_only", "guide_tones_only", "max_leap", "require_rests", "rest_every_bars", "nearest_common", "target_each_change", "require_chromatic_approach", "require_enclosure", "require_syncopation", "resolve_to_third"}
    unsupported = set(rules) - allowed
    unsupported.discard("five_notes_one_register")
    unsupported.discard("rhythm_focus")
    unsupported.discard("one_common_scale")
    unsupported.discard("pentatonic_per_chord")
    unsupported.discard("resolve_phrase_beat_one")
    if unsupported:
        raise ValueError("This Mission's rules are preserved, but development cannot enforce them yet: " + ", ".join(sorted(unsupported)))
    if rules.get("one_common_scale") and set(rules)-{"one_common_scale","target_each_change"}:
        raise ValueError("Common-scale Mission combinations are not verified; no additional requirements were discarded.")
    if rules.get("resolve_phrase_beat_one") and set(rules)-{"resolve_phrase_beat_one"}:
        raise ValueError("Downbeat-resolution Mission combinations are not verified yet; no other rules were discarded.")
    if rules.get("pentatonic_per_chord") and set(rules)-{"pentatonic_per_chord"}:
        raise ValueError("Pentatonic Mission combinations are not verified yet; no additional rules were discarded.")
    if rules.get("five_notes_one_register") and set(rules)-{"five_notes_one_register"}:
        raise ValueError("The five-note palette Mission cannot yet be combined with other hard rules; none have been discarded.")
    if rules.get("rhythm_focus") and set(rules)-{"rhythm_focus","target_each_change","require_syncopation"}:
        raise ValueError("Rhythm-first Mission development cannot yet preserve these additional hard rules; none have been discarded.")
    if (rules.get("require_chromatic_approach") or rules.get("require_enclosure")) and set(rules) - {"require_chromatic_approach", "require_enclosure"}:
        raise ValueError("Chromatic/enclosure Missions cannot yet be combined with other hard development rules.")
    for name, value in rules.items():
        if name == "rest_every_bars":
            if type(value) is not int or value != 2:
                raise ValueError("Periodic rests currently support every two song bars.")
        elif name == "max_leap":
            if type(value) is not int or not 1 <= value <= 12:
                raise ValueError("The maximum leap must be a whole number between 1 and 12 semitones.")
        elif type(value) is not bool:
            raise ValueError(f"The {name} rule must be true or false.")
    if idea.source == "mission" and idea.objective and not rules:
        raise ValueError("This Mission has no verified development rules yet. Its original example remains available; no unconstrained replacement was generated.")
    return rules


def _nearest(facts: Any, wanted: int, low: int, high: int, *, guides: bool = False) -> int:
    pcs = {t.pc for t in facts.stable if not guides or t.engine_role in ("3", "7")}
    if not pcs:
        raise ValueError(f"{facts.symbol} has no permitted guide tones for this exercise.")
    options = [n for n in range(low, high + 1) if n % 12 in pcs]
    if not options:
        raise ValueError("No permitted note fits the selected instrument register.")
    return min(options, key=lambda n: (abs(n - wanted), n))


def _fit_timeline(events: list[MelodyEvent], tokens: list[str], ctx: Any, window: tuple[int, int],
                  rules: dict[str, Any], previous_midi: int | None = None) -> list[MelodyEvent]:
    """Re-read exact sounding harmony, splitting sustained events at chord changes."""
    from music_theory import spell_note_in_key
    bpb = float(harmony_events(["C"], meter=ctx.meter)[0].beats)
    timeline = harmony_events(tokens, meter=ctx.meter)
    result: list[MelodyEvent] = []
    for event in events:
        start = event.measure * bpb + event.beat
        stop = start + event.duration_beats
        cuts = sorted({start, stop, *(e.start_beat for e in timeline if start < e.start_beat < stop)})
        for a, b in zip(cuts, cuts[1:]):
            harmony = next((e for e in timeline if e.start_beat <= a + 1e-7 < e.start_beat + e.beats), None)
            if harmony is None:
                raise ValueError("A generated event falls outside the harmonic timeline.")
            facts = chord_facts(harmony.chord) if harmony.chord else None
            if harmony.chord and facts is None:
                raise ValueError(f"The chord {harmony.chord} is not readable yet.")
            rest = event.is_rest or facts is None
            midi = event.midi
            strong = abs(a - harmony.start_beat) < 1e-7
            if facts and strong and rules.get("target_each_change"):
                rest = False
                midi = midi if midi is not None else previous_midi if previous_midi is not None else sum(window) // 2
            if facts and strong and rules.get("nearest_common") and previous_midi is not None:
                midi = _nearest(facts, previous_midi, *window)
            if not rest:
                use = note_use(facts, midi % 12, key=ctx.concert_key)
                strict = rules.get("chord_tones_only") or rules.get("guide_tones_only")
                wanted = min(max(midi, window[0]), window[1])
                strong = abs(a - harmony.start_beat) < 1e-7 or abs(a % bpb) < 1e-7
                allowed = use.category in HOLDABLE and window[0] <= midi <= window[1]
                low, high = window
                if rules.get("max_leap") and previous_midi is not None:
                    low, high = max(low, previous_midi - rules["max_leap"]), min(high, previous_midi + rules["max_leap"])
                if strict or strong or not allowed or not low <= midi <= high:
                    midi = _nearest(facts, wanted, low, high, guides=bool(rules.get("guide_tones_only")))
                previous_midi = midi
            result.append(replace(event, measure=int((a + 1e-8) // bpb), beat=round(a % bpb, 8),
                         duration_beats=round(b - a, 8), is_rest=rest, midi=None if rest else midi,
                         pitch=None if rest else spell_note_in_key(midi % 12, ctx.concert_key),
                         chord=harmony.chord, tone_role="rest" if rest else "chord_tone"))
    return result


def validate_development(phrases: tuple[DevelopedPhrase, ...], ctx: Any, rules: dict[str, Any],
                         window: tuple[int, int], *, level="Intermediate", groove="", idea=None) -> list[str]:
    problems: list[str] = []
    bars = form_bars(ctx)
    bpb = float(harmony_events(["C"], meter=ctx.meter)[0].beats)
    common_pcs=None
    if rules.get("one_common_scale") and phrases:
        from song_coach_mission_common_scale import collection
        try: common_pcs=collection(idea,ctx,phrases[0].start,phrases[-1].end)
        except ValueError as exc: problems.append(str(exc))
    previous_midi = None
    chromatic_count = 0
    enclosure_count = 0
    previous_end = phrases[0].start - 1 if phrases else 0
    for phrase in phrases:
        if not 1 <= phrase.start <= phrase.end <= len(bars) or phrase.start != previous_end + 1:
            problems.append("Phrase ranges must be consecutive and inside the active song.")
            continue
        previous_end = phrase.end
        timeline = harmony_events([b.chord for b in bars[phrase.start - 1:phrase.end]], meter=ctx.meter)
        if phrase.role == "independent":
            # Deliberately unwritten music is not a generated Mission example.
            # Check its silent timeline rather than claiming played constraints.
            expected = _silent_timeline(timeline, bpb)
            if phrase.events != expected or phrase.rhythmic_events:
                problems.append("An independent passage must contain only the exact silent chord timeline.")
            continue
        if rules.get("resolve_phrase_beat_one"):
            last=next((e for e in reversed(phrase.events) if not e.is_rest),None)
            if last is None or last.measure!=phrase.end-phrase.start or abs(last.beat)>1e-7:
                problems.append("Each phrase must finish with a played resolution on beat 1 of its final bar.")
            else:
                at=last.measure*bpb+last.beat
                harmony=next((h for h in timeline if h.start_beat<=at<h.start_beat+h.beats),None)
                facts=chord_facts(harmony.chord) if harmony and harmony.chord else None
                if not facts or last.midi is None or last.midi%12 not in facts.charted_pcs:
                    problems.append("The beat-one resolution must land on a chord tone.")
        if rules.get("require_syncopation") and not any(
                not e.is_rest and abs(e.beat - round(e.beat)) > 1e-7
                and e.beat + e.duration_beats > math.ceil(e.beat) + 1e-7 for e in phrase.events):
            problems.append("Every phrase needs an offbeat attack held across the next beat for this syncopation Mission.")
        if rules.get("resolve_to_third"):
            landing = next((e for e in reversed(phrase.events) if not e.is_rest), None)
            facts = chord_facts(landing.chord) if landing else None
            thirds = {t.pc for t in facts.stable if t.engine_role == "3"} if facts else set()
            if landing is None or landing.midi % 12 not in thirds:
                problems.append("Every phrase must finish its sounding line on the chord's third.")
        if rules.get("target_each_change"):
            for h in timeline:
                if not h.chord:
                    continue
                landing = next((e for e in phrase.events if abs(e.measure * bpb + e.beat - h.start_beat) < 1e-6), None)
                facts = chord_facts(h.chord)
                if (landing is None or landing.is_rest or facts is None
                        or landing.midi % 12 not in facts.charted_pcs):
                    problems.append("Every chord change needs a played chord-tone arrival.")
        cursor = 0.0
        for event_index, e in enumerate(phrase.events):
            at = e.measure * bpb + e.beat
            if (rules.get("rest_every_bars") and (phrase.start + e.measure) % 2 == 0
                    and e.beat + e.duration_beats > bpb - 1 + 1e-7 and not e.is_rest):
                problems.append("Leave the final beat of every second song bar silent.")
            if not math.isfinite(at) or not math.isfinite(e.duration_beats):
                problems.append("Note timing must be finite.")
                continue
            if abs(at - cursor) > 1e-6 or e.duration_beats <= 0:
                problems.append("Notes and rests must cover the passage exactly, without gaps or overlap.")
            cursor = at + e.duration_beats
            if rules.get("quarter_notes_only") and abs(e.duration_beats - 1) > 1e-7:
                problems.append("The quarter-note rule conflicts with a chord change or the meter.")
            if e.is_rest:
                continue
            if e.midi is None or not window[0] <= e.midi <= window[1]:
                problems.append("A note is outside the comfortable instrument register.")
                continue
            harmony = next((h for h in timeline if h.start_beat <= at + 1e-7 < h.start_beat + h.beats), None)
            facts = chord_facts(harmony.chord) if harmony and harmony.chord else None
            if facts is None:
                problems.append("A note sounds without readable harmony.")
                continue
            if common_pcs is not None and e.midi%12 not in common_pcs:
                problems.append("A note is outside the original Mission common scale.")
            if rules.get("pentatonic_per_chord"):
                from song_coach_mission_pentatonic import collection
                try:
                    if e.midi%12 not in collection(harmony.chord,ctx.concert_key):
                        problems.append("A note is outside the Mission's five-note pentatonic for the sounding chord.")
                except ValueError as exc:
                    problems.append(str(exc))
            if cursor > harmony.start_beat + harmony.beats + 1e-6:
                problems.append("A note crosses an unchecked harmonic change.")
            if (rules.get("nearest_common") and previous_midi is not None
                    and abs(at - harmony.start_beat) < 1e-6):
                nearest = _nearest(facts, previous_midi, *window)
                if abs(e.midi - previous_midi) != abs(nearest - previous_midi):
                    problems.append("Hold the common tone or choose a nearest chord tone at the change.")
            from song_coach_ornaments import licensed
            def stable(target):
                if target.is_rest or target.midi is None:
                    return False
                t = target.measure * bpb + target.beat
                h = next((h for h in timeline if h.start_beat <= t + 1e-7 < h.start_beat + h.beats), None)
                f = chord_facts(h.chord) if h and h.chord else None
                if f is None:
                    return False
                if (rules.get("require_chromatic_approach") or rules.get("require_enclosure")) and e.tone_role in {"approach", "neighbor"}:
                    return target.midi % 12 in f.charted_pcs
                return note_use(f, target.midi % 12, key=ctx.concert_key).category in HOLDABLE
            ornament = e.tone_role in {"approach", "neighbor", "passing"}
            verified = ornament and licensed(phrase.events, event_index, bpb, stable)
            if ornament and not verified:
                problems.append("An ornament lacks its checked stepwise resolution.")
            if note_use(facts, e.midi % 12, key=ctx.concert_key).category not in HOLDABLE and not verified:
                problems.append("A sustained note does not fit the sounding chord.")
            if verified and e.tone_role == "neighbor":
                enclosure_count += 1
            if verified and e.tone_role == "approach" and abs(e.midi - phrase.events[event_index + 1].midi) == 1:
                chromatic_count += 1
            if rules.get("chord_tones_only") and e.midi % 12 not in facts.charted_pcs:
                problems.append("A note violates chord tones only.")
            guides = {t.pc for t in facts.stable if t.engine_role in ("3", "7")}
            if rules.get("guide_tones_only") and e.midi % 12 not in guides:
                problems.append("A note violates guide tones only.")
            if rules.get("max_leap") and previous_midi is not None and abs(e.midi - previous_midi) > rules["max_leap"]:
                problems.append("An interval violates the Mission's maximum leap.")
            previous_midi = e.midi
        if abs(cursor - (phrase.end - phrase.start + 1) * bpb) > 1e-6:
            problems.append("The generated phrase does not fill its selected bars.")
        if rules.get("require_rests") and not any(e.is_rest for e in phrase.events):
            problems.append("The Mission requires space in every phrase.")
    if rules.get("require_chromatic_approach") and not chromatic_count:
        problems.append("The Mission needs at least one resolving chromatic approach; this passage did not provide one.")
    if rules.get("require_enclosure") and not enclosure_count:
        problems.append("The Mission needs at least one resolving enclosure; this passage did not provide one.")
    if rules.get("five_notes_one_register"):
        notes={e.midi for p in phrases for e in p.events if not e.is_rest and e.midi is not None}
        if len(notes)>5 or (notes and max(notes)-min(notes)>11):
            problems.append("The five-note Mission must retain at most five sounding notes in one octave across all passages.")
    if rules.get("rhythm_focus") and phrases:
        from song_coach_mission_rhythm import validate
        events=[replace(e,measure=e.measure+p.start-phrases[0].start) for p in phrases if p.role!='independent' for e in p.events]
        timeline=harmony_events([b.chord for b in bars[phrases[0].start-1:phrases[-1].end]],meter=ctx.meter)
        problems.extend(validate(events,timeline,bpb,level,groove))
    return sorted(set(problems))


def _silent_timeline(timeline: Any, beats: float) -> tuple[MelodyEvent, ...]:
    events = []
    for harmony in timeline:
        at, stop = harmony.start_beat, harmony.start_beat + harmony.beats
        while at < stop - 1e-7:
            edge = min(stop, (math.floor((at + 1e-7) / beats) + 1) * beats)
            events.append(MelodyEvent(int((at + 1e-7) // beats), at % beats,
                                      edge - at, True, chord=harmony.chord))
            at = edge
    return tuple(events)


def independent_continuation(ctx: Any, previous: Development, *, end: int,
                             idea: MusicalIdea | None = None) -> Development:
    """Keep the written opening, append real form chords with no supplied melody."""
    from song_coach_form import require_passage
    check_saved_development(previous, ctx, idea)
    start = previous.end + 1
    require_passage(start, end, previous.level, ctx)
    if end > len(form_bars(ctx)) or end - previous.start >= MAX_DEVELOPMENT_BARS:
        raise ValueError("Choose a continuation inside the active song form.")
    tokens = [b.chord for b in form_bars(ctx)[start - 1:end]]
    beats = float(harmony_events(["C"], meter=ctx.meter)[0].beats)
    silent = _silent_timeline(harmony_events(tokens, meter=ctx.meter), beats)
    source = next((p for p in reversed(previous.phrases) if p.role != "independent"), None)
    challenge = (f"Bars {start}-{end}: improvise your own continuation over {tokens[0]} through {tokens[-1]}. "
                 f"Recall the opening rhythm from bars {previous.start}-{source.end if source else previous.end}; "
                 "change the contour, leave an answering space, and plan your final arrival. "
                 "The empty measures are your space to improvise while the backing continues.")
    if idea and idea.constraints:
        labels = {"one_common_scale":"use the original common scale throughout, landing on chord tones at every change", "resolve_phrase_beat_one":"resolve each phrase on beat 1 of its final bar", "pentatonic_per_chord":"use only the verified five-note pentatonic of each sounding chord", "quarter_notes_only": "use quarter notes only", "chord_tones_only": "use chord tones only",
                  "guide_tones_only": "use thirds and sevenths only", "require_rests": "leave space in each phrase",
                  "rest_every_bars": "leave the final beat of every second song bar silent",
                  "nearest_common": "hold common tones or move to the nearest chord tone",
                  "target_each_change": "land on a chord tone at every chord change",
                  "require_chromatic_approach": "resolve a chromatic approach into a chord tone",
                  "require_enclosure": "enclose a target before resolving",
                  "require_syncopation": "hold an offbeat attack across the next beat",
                  "five_notes_one_register": "retain the original five-note palette in one octave",
                  "rhythm_focus": "repeat your rhythmic cell with simple chord-tone pitches",
                  "resolve_to_third": "finish each phrase on the chord's third"}
        requirements = [f"limit leaps to {value} semitones" if key == "max_leap" else labels[key]
                        for key, value in idea.constraints.items() if value]
        challenge += " Keep the imported Mission requirements: " + "; ".join(requirements) + ". Use these as a self-check; the app does not assess your playing."
    phrase = DevelopedPhrase(start, end, "independent", "Your continuation — chords without a supplied melody",
                             silent, ("No melody is generated for this passage. The backing follows the actual next song bars.",), challenge)
    result = replace(previous, end=end, phrases=previous.phrases + (phrase,))
    check_saved_development(result, ctx, idea)
    return result


def development_register(instrument: str, level: str, written_offset: int):
    from practice_melody_generator import composition_shape, register_window
    from practice_melody_register_profiles import level_register
    window = register_window(level, instrument, written_offset)
    shape = composition_shape(level, instrument, written_offset)
    if shape is None:
        shape = level_register(instrument, level, written_offset)
        if shape:
            window = (shape.floor, shape.comfortable_top)
    return window, shape


def check_saved_development(result: Development, ctx: Any, idea: MusicalIdea | None) -> None:
    from song_coach_form import require_passage
    require_passage(result.start, result.end, result.level, ctx)
    for phrase in result.phrases:
        require_passage(phrase.start, phrase.end, result.level, ctx)
    window, _ = development_register(result.instrument, result.level, result.written_offset)
    rules=_constraints(idea)
    issues = validate_development(result.phrases, ctx, rules, window,level=result.level,groove=result.groove,idea=idea)
    if rules.get("rhythm_focus") and idea:
        from song_coach_mission_rhythm import signature
        beats=float(harmony_events(["C"],meter=ctx.meter)[0].beats)
        reference=source_events(idea,beats)
        if reference:
            source_patterns={signature([e for e in reference if e.measure==bar]) for bar in {e.measure for e in reference}}
            if any(signature([e for e in p.events if e.measure==bar]) not in source_patterns
                   for p in result.phrases if p.role!='independent' for bar in {e.measure for e in p.events}):
                issues.append("The rhythm-first Mission replaced the imported rhythmic cell.")
    if idea and idea.constraints.get("five_notes_one_register"):
        from song_coach_mission_palette import source_palette
        palette=set(source_palette(idea,ctx,window))
        if any(e.midi not in palette for p in result.phrases for e in p.events if not e.is_rest):
            issues.append("The generated music changed the original Mission's five-note palette.")
    for p in result.phrases:
        cursor = 0.
        beats = float(harmony_events(["C"], meter=ctx.meter)[0].beats)
        for e in p.rhythmic_events:
            at = e.measure * beats + e.beat
            if (not math.isfinite(at) or not math.isfinite(e.duration_beats)
                    or e.duration_beats <= 0 or abs(at - cursor) > 1e-6
                    or (not e.is_rest and (e.midi is None or not 0 <= e.midi <= 127))):
                issues.append("The saved teaching rhythm needs rebuilding.")
                break
            cursor = at + e.duration_beats
        if p.rhythmic_events and abs(cursor - (p.end - p.start + 1) * beats) > 1e-6:
            issues.append("The saved teaching rhythm does not fill the passage.")
    if not result.phrases or result.phrases[0].start != result.start or result.phrases[-1].end != result.end:
        issues.append("The saved phrases do not cover the selected passage.")
    if issues:
        raise ValueError("The saved music needs rebuilding: " + " ".join(issues))


def _decisions(events: list[MelodyEvent], role: str, reference: tuple[MelodyEvent, ...], key: str) -> tuple[str, ...]:
    sounding = [e for e in events if not e.is_rest]
    if not sounding:
        return ("This passage leaves space while the chart has no harmony.",)
    first = sounding[0]
    facts = chord_facts(first.chord)
    use = note_use(facts, first.midi % 12, key=key) if facts else None
    lines = [f"The phrase begins on {first.pitch} over {first.chord}" + (f", the {use.role}." if use else ".")]
    from music_theory import spell_note_in_key
    low, high = min(e.midi for e in sounding), max(e.midi for e in sounding)
    low_name, high_name = (f"{spell_note_in_key(n % 12, key)}{n // 12 - 1}" for n in (low, high))
    lines.append(f"Its sounding range is {low_name}–{high_name}; it leaves {sum(e.is_rest for e in events)} written rests for space.")
    changes = 0
    for a, b in zip(sounding, sounding[1:]):
        if a.chord == b.chord or changes >= 3:
            continue
        af, bf = chord_facts(a.chord), chord_facts(b.chord)
        if af and bf:
            au, bu = note_use(af, a.midi % 12, key=key), note_use(bf, b.midi % 12, key=key)
            distance = b.midi - a.midi
            movement = "hold the same pitch" if distance == 0 else f"move {'up' if distance > 0 else 'down'} {abs(distance)} semitone{'s' if abs(distance) != 1 else ''}"
            lines.append(f"{a.pitch} over {a.chord} ({au.role}) connects to {b.pitch} over {b.chord} ({bu.role}): {movement} as the harmony changes.")
            changes += 1
    if reference:
        before = [e.midi for e in reference if not e.is_rest]
        after = [e.midi for e in sounding[:len(before)]]
        count = min(len(before), len(after))
        if count > 1:
            original_contour = [(b > a) - (b < a) for a, b in zip(before[:count], before[1:count])]
            current_contour = [(b > a) - (b < a) for a, b in zip(after[:count], after[1:count])]
            matches = sum(a == b for a, b in zip(original_contour, current_contour))
            lines.append(f"Of the first {count - 1} moves, {matches} keep the opening idea's up/down shape. Listen to how the new ending fits the chords.")
    return tuple(lines)


def build_development(ctx: Any, *, start: int, end: int, level: str, focus: str, groove: str,
                      instrument: str = "Piano", written_offset: int = 0, idea: MusicalIdea | None = None,
                      nonce: int = 0, previous: Development | None = None, direction: str = "Develop") -> Development:
    from practice_melody_composer import compose_section, mark_events, note_intent
    from practice_melody_generator import _chord_at_factory
    from practice_focus_policy import resolve_focus_profile
    if not ctx.available or level not in METHODOLOGY:
        raise ValueError("Choose an available song and a valid practice level.")
    if direction not in {"Develop", "Answer", "Contrast", "More space", "Return to the opening"}:
        raise ValueError("Choose a supported musical direction.")
    bars = form_bars(ctx)
    if not 1 <= start <= end <= len(bars) or end - start >= MAX_DEVELOPMENT_BARS:
        raise ValueError(f"Select between 1 and {MAX_DEVELOPMENT_BARS} song bars.")
    from song_coach_form import require_passage
    require_passage(start, end, level, ctx)
    signature = generation_signature(ctx, level=level, focus=focus, groove=groove, instrument=instrument,
                                     written_offset=written_offset, idea=idea, nonce=nonce, direction=direction)
    composition_signature = generation_signature(ctx, level=level, focus=focus, groove=groove, instrument=instrument,
                                                 written_offset=written_offset, idea=idea, nonce=nonce)
    rules = _constraints(idea)
    from song_coach_relationships import relationship_focus, develop_relationships
    relationship = relationship_focus(focus)
    if relationship and rules:
        raise ValueError("Interval/Pattern Development cannot yet preserve imported hard Mission constraints. Choose the Mission's original practice focus or clear the import; no requirements have been discarded.")
    if rules.get("require_chromatic_approach") or rules.get("require_enclosure"):
        jazzy = any(s in groove.lower() for s in ("jazz", "swing", "blues"))
        if not jazzy or level == "Beginner" or (rules.get("require_enclosure") and level != "Advanced"):
            raise ValueError("This chromatic Mission currently requires a swing/blues groove and Intermediate or Advanced level; enclosure development requires Advanced. The original remains available.")
    profile = resolve_focus_profile(instrument, focus)
    intent = "phrasing" if focus == "Melodic Development" else note_intent(focus)
    if "chord-tone" in focus.lower() or "chord tone" in focus.lower():
        intent = "arpeggios" if level == "Beginner" else "guide_tones"
    if not intent:
        intent = {"timing": "rhythm", "rhythm_groove": "rhythm", "harmony": "guide_tones",
                  "phrasing": "phrasing", "tone": "tone", "technique": "scales"}.get(profile.category, "")
    bpb = float(harmony_events(["C"], meter=ctx.meter)[0].beats)
    reference = source_events(idea, bpb) if idea else ()
    has_timed_source = bool(reference)
    window, shape = development_register(instrument, level, written_offset)
    prior = previous.phrases if previous and previous.signature == signature and previous.start == start and previous.end <= end else ()
    out = list(prior)
    next_bar = prior[-1].end + 1 if prior else start
    # Preserve completed phrases exactly; partition only the appended passage.
    # The appended material must independently meet this level's minimum.
    if next_bar <= end:
        require_passage(next_bar, end, level, ctx)
    for phrase in development_path(ctx, next_bar, end, level) if next_bar <= end else ():
        if phrase.end < next_bar or phrase.start > end:
            continue
        first, last = max(phrase.start, next_bar), min(phrase.end, end)
        tokens = [b.chord for b in bars[first - 1:last]]
        role = phrase.role
        if out and direction in {"Answer", "Contrast", "Return to the opening"}:
            role = {"Answer": "answer", "Contrast": "contrast", "Return to the opening": "return"}[direction]
        if out and first == next_bar and role == "statement":
            prior_tokens = [b.chord for b in bars[out[0].start-1:out[0].end]]
            if tokens == prior_tokens:
                role = "return"
            elif level == "Advanced" and bars[first-1].section != bars[out[-1].start-1].section:
                role = "contrast"
            else:
                role = "answer"
        seed = int(_digest([composition_signature, first, role])[:8], 16)
        prev_midi = next((e.midi for p in reversed(out) for e in reversed(p.events) if not e.is_rest), (window[0] + window[1]) // 2)
        events, _ = compose_section(chords=tokens, key_center=ctx.concert_key, level=level, tempo_bpm=ctx.bpm or 100,
                    beats_per_measure=bpb, rng=random.Random(seed), start_midi=prev_midi, style=groove,
                    intent=intent, register=window, compound=ctx.meter.endswith("/8"),
                    chord_at=_chord_at_factory(bpb), shape=shape, climax=False)
        if rules.get("quarter_notes_only"):
            if abs(bpb - round(bpb)) > 1e-7:
                raise ValueError("Quarter notes only cannot fill this meter exactly.")
            # Keep the composer's contour and spaces while quantizing the exercise
            # to quarter-note attacks. A restriction is not a license to repeat
            # one nearest pitch through the entire song.
            composed = events
            events = []
            for m in range(len(tokens)):
                pool = [e for e in composed if e.measure == m]
                for beat in range(int(bpb)):
                    chosen = min(pool, key=lambda e: abs(e.beat - beat))
                    events.append(replace(chosen, measure=m, beat=float(beat), duration_beats=1.0))
        if not reference and out:
            reference = out[0].events
        if not reference and any(name in focus.lower() for name in ("motif development","melodic development","melodic phrasing")):
            reference=tuple(e for e in events if e.measure < (2 if "motif" in focus.lower() else 4))
        if not reference and level == "Advanced" and "ballad" in groove.lower():
            reference = tuple(e for e in events if e.measure < 2)
        if role == "return" and out:
            prev_midi = next((e.midi for e in out[0].events if not e.is_rest), prev_midi)
        # An idea need not stay literal: statements/returns recall its rhythmic
        # fragment; answers reverse its contour; contrasts use fresh composition.
        if reference and role in {"statement", "return", "answer", "connect"} and not rules.get("quarter_notes_only"):
            fragment_bars = min(len(tokens), 1 if level == "Beginner" else 4,
                                max(e.measure for e in reference) + 1)
            fragment = [e for e in reference if e.measure < fragment_bars]
            if fragment:
                anchor = next((e.midi for e in fragment if not e.is_rest), prev_midi)
                new_first = []
                for e in fragment:
                    delta = 0 if e.midi is None else e.midi - anchor
                    target = prev_midi + (-delta if role == "answer" and level != "Beginner" else delta)
                    new_first.append(replace(e, midi=None if e.is_rest else target))
                events = new_first + [e for e in events if e.measure >= fragment_bars]
        transformation_notes = ()
        if reference and not rules.get("quarter_notes_only"):
            from song_coach_variation import develop_reference
            transformed, transformation_notes = develop_reference(
                reference, bars=len(tokens), beats=bpb, role=role, level=level,
                groove=groove, tempo=ctx.bpm or 100, anchor=prev_midi,
                instrument=instrument, ordinal=len(out), focus=focus, seed=seed)
            if transformed is not None:
                events = transformed
        if direction == "More space":
            spaced = []
            cutoff = float(math.ceil(bpb / 2)) if rules.get("quarter_notes_only") else bpb / 2
            for event in events:
                stop = event.beat + event.duration_beats
                if event.measure % 2 == 1 and stop > cutoff:
                    if event.beat < cutoff:
                        spaced.append(replace(event, duration_beats=cutoff - event.beat))
                    at = max(event.beat, cutoff)
                    spaced.append(replace(event, beat=at, duration_beats=stop - at,
                                          is_rest=True, midi=None, pitch=None, tone_role="rest"))
                else:
                    spaced.append(event)
            events = spaced
        if rules.get("rest_every_bars"):
            spaced = []
            for event in events:
                cutoff = bpb - 1
                stop = event.beat + event.duration_beats
                if (first + event.measure) % 2 == 0 and stop > cutoff:
                    if event.beat < cutoff:
                        spaced.append(replace(event, duration_beats=cutoff - event.beat))
                    at = max(cutoff, event.beat)
                    spaced.append(replace(event, beat=at, duration_beats=stop - at,
                                          midi=None, pitch=None, is_rest=True, tone_role="rest"))
                else:
                    spaced.append(event)
            events = spaced
            transformation_notes += ("Leave the final beat of each even-numbered song bar silent: this enforces the rest-every-two-bars Mission across phrase boundaries.",)
        if rules.get("resolve_phrase_beat_one"):
            from song_coach_mission_downbeat import ending
            events=ending(events,len(tokens),bpb)
            transformation_notes += (f"Keep the connected phrase through bars {first}-{last-1}; resolve on beat 1 of bar {last}, then leave space. Try a different route to the same downbeat landing.",)
        rhythmic_events = tuple(events)
        if rules.get("require_syncopation") and not any(
                not e.is_rest and abs(e.beat - round(e.beat)) > 1e-7
                and e.beat + e.duration_beats > math.ceil(e.beat) + 1e-7 for e in events):
            for i, event in enumerate(events):
                if not event.is_rest and event.duration_beats >= 1.5 and abs(event.beat - round(event.beat)) < 1e-7:
                    events = events[:i] + [replace(event, duration_beats=.5, is_rest=True, midi=None, pitch=None, tone_role="rest"),
                        replace(event, beat=event.beat + .5, duration_beats=event.duration_beats - .5)] + events[i+1:]
                    break
            rhythmic_events = tuple(events)
        developed = bool(reference) and level != "Beginner" and not rules and not relationship and transformation_notes
        if developed:
            # A developed phrase is fitted as a whole, so a run stays a run and the bass keeps its job.
            from song_coach_line_fit import fit_bass, fit_line

            low_part = "bass" in instrument.lower() and not any(w in instrument.lower() for w in ("bassoon", "bass clarinet"))
            near = prev_midi if out else None
            if low_part and not any(w in focus.lower() for w in ("melodic", "melody")):
                events = fit_bass(events, tokens, meter=ctx.meter, key=ctx.concert_key, window=window, anchor=prev_midi, near=near)
            else:
                events = fit_line(events, tokens, meter=ctx.meter, key=ctx.concert_key, window=window, level=level, near=near)
        else:
            events = _fit_timeline(events, tokens, ctx, window, rules, prev_midi if out else None)
        if rules.get("rhythm_focus"):
            from song_coach_mission_rhythm import realize
            rhythm_reference=reference if has_timed_source else out[0].events if out else ()
            events=realize(rhythm_reference,events,tokens,ctx,window,level,groove,force_sync=bool(rules.get("require_syncopation")))
            rhythmic_events=tuple(events)
            transformation_notes += ("Keep one recurring rhythmic cell while limiting each harmony to three chord-tone pitch classes. Played chord arrivals clarify the changes; the rhythm remains the subject of the exercise.",)
        if rules.get("resolve_to_third"):
            for i in range(len(events)-1, -1, -1):
                event = events[i]
                if event.is_rest:
                    continue
                facts = chord_facts(event.chord)
                thirds = {t.pc for t in facts.stable if t.engine_role == "3"} if facts else set()
                options = [n for n in range(window[0], window[1]+1) if n % 12 in thirds]
                if not options:
                    raise ValueError("This final chord has no readable third in the selected register; the Mission cannot be demonstrated here.")
                from music_theory import spell_note_in_key
                target = min(options, key=lambda n: (abs(n-event.midi), n))
                events[i] = replace(event, midi=target, pitch=spell_note_in_key(target % 12, ctx.concert_key))
                transformation_notes += (f"The final sounding note of bars {first}-{last} is {events[i].pitch}, the third of {event.chord}. Leave the following space intact, then invent another route to that arrival.",)
                break
        if not relationship and (not rules or set(rules) <= {"require_chromatic_approach", "require_enclosure"}):
            from song_coach_ornaments import add_approaches, add_passing_notes
            events, passing = add_passing_notes(events, level=level, groove=groove)
            events, ornaments = add_approaches(events, level=level, groove=groove, window=window, beats=bpb)
            from music_theory import spell_note_in_key
            events = [replace(e, pitch=spell_note_in_key(e.midi % 12, ctx.concert_key))
                      if not e.is_rest else e for e in events]
            transformation_notes += passing + ornaments
        if relationship:
            events, relationship_notes = develop_relationships(events, focus=focus, key=ctx.concert_key,
                                                               window=window, role=role,level=level,start_bar=first)
            transformation_notes += relationship_notes
            if relationship[0] == "interval":
                from song_coach_ornaments import add_passing_notes, add_approaches
                events, passing = add_passing_notes(events,level=level,groove=groove)
                events, approaches = add_approaches(events,level=level,groove=groove,window=window,beats=bpb)
                from music_theory import spell_note_in_key
                events=[replace(e,pitch=spell_note_in_key(e.midi%12,ctx.concert_key)) if not e.is_rest else e for e in events]
                transformation_notes += passing + approaches
        if rules.get("one_common_scale"):
            from song_coach_mission_common_scale import collection,fit
            pcs=collection(idea,ctx,start,end)
            events=fit(events,pcs,ctx,window)
            transformation_notes += ("Keep the original seven-note scale through these changes. Let each chord-tone arrival reveal a new color inside the same collection.",)
        if rules.get("five_notes_one_register"):
            from song_coach_mission_palette import source_palette, fit_palette
            palette=source_palette(idea,ctx,window)
            events=fit_palette(events,palette,ctx)
            transformation_notes += ("The original five-note pitch-class palette is retained in one sounding octave throughout the song. Develop its rhythm, contour and space without adding pitches.",)
        if rules.get("pentatonic_per_chord"):
            from song_coach_mission_pentatonic import fit
            events=fit(events,ctx,window,bpb)
            transformation_notes += ("Use the five-note pentatonic for each sounding chord. Keep the rhythmic idea connected as the collection changes; invent a different ending using the same five-note choices.",)
        events = mark_events(events, level=level, style=groove, focus=focus, bars=len(tokens))
        from song_coach_variation import instrument_expression
        events = instrument_expression(events, instrument)
        challenge = {
            "Beginner": "Play this slowly, then make a different ending using a note from the last chord.",
            "Intermediate": "Create another answer: retain either the opening rhythm or its contour, and change the other.",
            "Advanced": "Propose another musical direction here. Decide what to retain, what to contrast, and where the earlier idea should return.",
        }[level]
        from music_theory import spell_note_in_key
        sounding = [e for e in events if not e.is_rest]
        if sounding:
            opening = "-".join(spell_note_in_key(e.midi % 12, ctx.concert_key) for e in sounding[:4])
            ending = spell_note_in_key(sounding[-1].midi % 12, ctx.concert_key)
            challenge += f" In bars {first}-{last}, keep the {opening} opening recognizable; try a different route to {ending} over {tokens[-1]}."
        out.append(DevelopedPhrase(first, last, role, phrase.reason, tuple(events), transformation_notes + _decisions(events, role, reference, ctx.concert_key), challenge, rhythmic_events))
        next_bar = last + 1
    issues = validate_development(tuple(out), ctx, rules, window,level=level,groove=groove,idea=idea)
    if issues:
        raise ValueError("No example was shown because: " + " ".join(issues))
    limitations = () if not idea or has_timed_source else ("The source has no explicit timed-note data. Its objective is retained, but no literal rhythmic adaptation is claimed.",)
    return Development(signature, tuple(out), start, end, level, focus, groove, instrument, written_offset, limitations, direction)
