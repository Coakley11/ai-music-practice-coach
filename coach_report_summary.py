"""The musician's coaching report: short, musical, honest (owner brief 2026-12-13, Package 3).

The analysis behind it is unchanged (recording_analysis / multitrack_upload_analysis measure everything they
did before). This module decides what a musician READS first:

  Overall performance -> What you did well -> What to improve -> each instrument -> the band together ->
  your next practice session

and leaves every measurement, score and timeline to the Detailed Analysis section below it.

Rules it keeps:
- The player level changes the musical depth, never the difficulty of the English (short, plain sentences
  at every level).
- Only what the recording supports is said as a finding; practice ideas that are not measured are labelled
  as ideas. A blended recording never gets per-instrument verdicts, and its limitation is said once.
- Nothing is invented to fill a section: no weakness without evidence, no sophisticated claim because the
  level is Advanced.
- The tempo the musician actually played to is the reference; the song's original tempo is information,
  and a tempo change is suggested only for a musical reason.
- No psychological judgements (a quieter ending is not "low confidence").
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Mapping, Sequence

LEVELS = ("Beginner", "Intermediate", "Advanced")


def normalize_level(level: Any) -> str:
    text = str(level or "").strip().lower()
    for lv in LEVELS:
        if text.startswith(lv.lower()[:4]):
            return lv
    return "Intermediate"


def _num(x: Any) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def _feat(f: Any, name: str, default: Any = None) -> Any:
    if f is None:
        return default
    if isinstance(f, Mapping):
        return f.get(name, default)
    return getattr(f, name, default)


# --------------------------------------------------------------------------------------------- tempo
@dataclass(frozen=True)
class TempoFacts:
    practice: int | None      # what the musician recorded / practiced at -- the reference
    detected: int | None      # what the audio says
    original: int | None      # the song's own tempo (information only)
    delta: int | None         # detected - practice, when they share a beat unit
    meter: str


def tempo_facts(result: Mapping[str, Any]) -> TempoFacts:
    song_ctx = result.get("selected_song_analysis_context") or {}
    practice = _num(result.get("reference_bpm"))
    detected = _num(result.get("detected_tempo") or result.get("tempo"))
    original = _num((song_ctx or {}).get("bpm"))
    meter = str((song_ctx or {}).get("meter") or result.get("time_signature") or "")
    delta = None
    if practice and detected:
        try:
            from recording_analysis import _meter_aware_tempo_delta

            _note, delta = _meter_aware_tempo_delta(int(round(detected)), int(round(practice)), meter, label="practice tempo")
        except Exception:
            delta = int(round(detected - practice))
    as_int = lambda v: int(round(v)) if v else None  # noqa: E731
    return TempoFacts(as_int(practice), as_int(detected), as_int(original), delta, meter)


# --------------------------------------------------------------------------------------------- evidence
@dataclass
class Observation:
    key: str
    positive: bool
    weight: float
    says: dict[str, str]            # level -> what we heard
    practice: dict[str, str]        # level -> how to practice it (improvements only)
    scope: str = "player"           # "player" or "ensemble"


def _say(beg: str, inter: str, adv: str) -> dict[str, str]:
    return {"Beginner": beg, "Intermediate": inter, "Advanced": adv}


def is_blended_mix(result: Mapping[str, Any]) -> bool:
    rtype = str(result.get("recording_type") or "").lower()
    mix = bool(result.get("multitrack")) or "mix" in rtype
    return mix and not bool(result.get("has_isolated_stems"))


def report_instruments(result: Mapping[str, Any]) -> list[str]:
    insts = [str(x).strip() for x in (result.get("instruments") or []) if str(x).strip()]
    if not insts and str(result.get("instrument") or "").strip():
        insts = [str(result.get("instrument")).strip()]
    out: list[str] = []
    for i in insts:
        if i not in out and i.lower() not in ("multitrack mix", "ensemble"):
            out.append(i)
    return out


def _has_drums(instruments: Sequence[str]) -> bool:
    return any("drum" in i.lower() or "percussion" in i.lower() for i in instruments)


def observations(result: Mapping[str, Any]) -> list[Observation]:
    """What the recording reliably shows, as musical observations (never raw measurements)."""
    f = result.get("features")
    out: list[Observation] = []
    duration = _num(_feat(f, "duration")) or _num(result.get("duration")) or 0.0
    if f is None or duration < 6.0:
        return out
    insts = report_instruments(result)
    blended = is_blended_mix(result)
    ensemble = len(insts) > 1
    scope = "ensemble" if ensemble else "player"
    t = tempo_facts(result)
    we = "the band" if ensemble else "you"
    We = "The band" if ensemble else "You"

    # Time. The notes are compared with the player's own beat at the recorded tempo, never with a rigid grid:
    # swing, syncopation, rests and fills are not mistakes (multitrack_time_feel; calibrated on real players).
    # When the beat cannot be followed clearly in this recording, nothing is said about it.
    from multitrack_time_feel import moment_of_change, time_feel, time_verdict

    onsets: list[float] = []
    for x in sorted(float(v) for v in (_feat(f, "onset_times", None) if _feat(f, "onset_times", None) is not None else [])):
        # In a blended mix one chord or drum hit is often heard as two attacks: the first one counts.
        if not onsets or x - onsets[-1] >= (0.1 if ensemble else 0.045):
            onsets.append(x)
    feel = time_feel(onsets, t.practice or t.detected)
    single_line = not ensemble and not _has_drums(insts)
    verdict = time_verdict(feel, lead=single_line)
    moment = moment_of_change(feel, lead=single_line)
    near = f" from about {int(moment) // 60}:{int(moment) % 60:02d}" if moment is not None else ""
    if verdict == "steady":
        out.append(Observation("steady", True, 3.0, _say(
            f"{We} kept a steady beat.",
            f"{We} kept a steady pulse from start to finish.",
            f"{We} held the time steady from start to finish.",
        ), {}, scope))
    elif verdict in ("speeds_up", "slows_down"):
        up = verdict == "speeds_up"
        out.append(Observation("rushing" if up else "dragging", False, 3.0, _say(
            f"{We} {'got a little faster' if up else 'got a little slower'}{near}.",
            f"The tempo {'picks up' if up else 'drops'}{near}.",
            f"The tempo {'climbs' if up else 'sinks'}{near}, about {abs(feel.end_pct - feel.start_pct):.0f}% by the end.",
        ), _say(
            "Play that part again with the metronome. Play softly, and listen for the click.",
            "Loop that part with the click on beats 2 and 4 until it stays relaxed.",
            "Set the click to beat 1 of every second bar, and play through that spot without pushing.",
        ), scope))
    elif verdict in ("fast", "slow") and t.practice:
        fast = verdict == "fast"
        out.append(Observation("rushing" if fast else "dragging", False, 2.8, _say(
            f"{We} played a little {'faster' if fast else 'slower'} than the beat you set.",
            f"{We} played slightly {'faster' if fast else 'slower'} than {t.practice} BPM all the way through.",
            f"The tempo settled about {abs(feel.tempo_pct):.0f}% {'above' if fast else 'below'} the {t.practice} BPM you set.",
        ), _say(
            f"Turn on the metronome at {t.practice} BPM and play the first part of the song with it.",
            f"Play the first eight bars with the click at {t.practice} BPM, then once without it, and compare.",
            "Count two bars in your head before you start, and check the tempo again at each new section.",
        ), scope))
    elif verdict == "tempo_unsure":
        out.append(Observation("tempo_unsure", False, 1.5, _say(
            f"{We} did not sit exactly on the speed you set, so the timing is not judged.",
            f"{We} sat a little off the {t.practice} BPM you set. That cannot be told from a different tempo, so timing is not judged.",
            f"The pulse sits off the {t.practice} BPM you set by a margin that fits a different tempo as well as rushing or "
            "dragging, so none is claimed.",
        ), _say(
            "Play along with the metronome once more. If you chose another speed, set it and send again.",
            f"Check the take against the click at {t.practice} BPM, or set the tempo you played and send again.",
            f"Record against the click at {t.practice} BPM, or set your actual tempo, and send again.",
        ), scope))
    elif verdict == "moves":
        out.append(Observation("unsteady", False, 2.4, _say(
            "The beat moved around a little.",
            "The tempo moved back and forth between phrases.",
            "The tempo moved back and forth, so the groove lost some stability.",
        ), _say(
            "Clap the beat with the metronome, then play four bars at a time.",
            "Loop four bars with the click on beats 2 and 4, and count through the rests.",
            "Record four bars with the click only on beat 1 of each bar, then check where the time moves.",
        ), scope))
    elif verdict == "loose":
        out.append(Observation("loose", False, 2.0, _say(
            "Some notes came a little early or late.",
            "Some notes on the beat landed early or late.",
            "The notes on the beat were not all in the same place, so the groove felt a little loose.",
        ), _say(
            "Clap the rhythm with the backing first, then play it.",
            "Play the rhythm of one phrase on a single note until it locks with the click.",
            "Play only the notes that fall on the beat, then add the others around them.",
        ), scope))

    # Dynamics: contrast is good; an even level is a suggestion, never a fault in itself.
    dyn_range = _num(_feat(f, "dyn_range")) or 0.0
    flat = _num(_feat(f, "dyn_flatness")) or 0.0
    if dyn_range >= 0.05:
        out.append(Observation("dynamics", True, 1.5, _say(
            f"{'The band' if ensemble else 'Your playing'} had loud and soft moments.",
            "There was real contrast between softer and stronger moments.",
            "The dynamic shape gave the performance a sense of direction.",
        ), {}, scope))
    elif flat >= 0.8 and dyn_range < 0.02:
        out.append(Observation("even_dynamics", False, 1.0, _say(
            "Most notes were about the same loudness.",
            "The volume stayed about the same for most of the take.",
            "The dynamics stayed in a narrow band, so phrases did not build or release much.",
        ), _say(
            "Play one phrase softly, then the same phrase a little louder.",
            "Shape one four-bar phrase: start soft, grow to the middle, relax at the end.",
            "Plan a dynamic arc over eight bars and keep it while the harmony moves.",
        ), scope))

    # Space between ideas: only for one melodic player (drums and full bands are busy by nature).
    density = _num(_feat(f, "onset_density")) or 0.0
    if not ensemble and not _has_drums(insts) and density >= 6.0:
        out.append(Observation("crowded", False, 1.2, _say(
            "Some phrases had many notes close together.",
            "Some phrases may feel crowded. Try leaving more space between ideas.",
            "The lines were dense; more space would let each idea land.",
        ), _say(
            "Play a short idea, then rest for the same length of time.",
            "Play a two-bar phrase, leave one bar of space, then answer it.",
            "Build a chorus from short motifs separated by rests, and develop one motif at a time.",
        )))

    # Pitch: only from one player's clearly detected notes (never from a blended mix).
    cents = _num(_feat(f, "pitch_cents_std"))
    if not blended and not ensemble and cents is not None and str(_feat(f, "pitch_evidence", "")) == "high":
        if cents <= 15.0:
            out.append(Observation("in_tune", True, 2.0, _say(
                "Your notes sounded steady and in tune.",
                "Held notes stayed centred in pitch.",
                "Intonation stayed centred, including on sustained notes.",
            ), {}))
        elif cents >= 30.0:
            out.append(Observation("pitch_drift", False, 2.0, _say(
                "Some long notes moved off pitch.",
                "Some held notes may become less steady. Practice sustaining a note without letting its pitch drift.",
                "Sustained notes wandered in pitch; check the ends of long notes and the larger leaps.",
            ), _say(
                "Hold one note for four slow beats and keep it steady. Then try the next note.",
                "Play long tones with a tuner or a drone for five minutes before the song.",
                "Slur slowly between chord tones over a drone and centre each arrival before moving on.",
            )))
    return out


# --------------------------------------------------------------------------------------------- song-aware ideas
@lru_cache(maxsize=1)
def _catalog_index() -> dict[str, Mapping[str, Any]]:
    try:
        from song_catalog.catalog import bulk_song_records, curated_song_records

        idx: dict[str, Mapping[str, Any]] = {}
        for r in list(curated_song_records()) + list(bulk_song_records()):
            idx.setdefault(str(r.get("title") or "").strip().lower(), r)
        return idx
    except Exception:
        return {}


def _song_record(result: Mapping[str, Any]) -> Mapping[str, Any] | None:
    src = str(result.get("song_source_type") or "").lower()
    if src and "catalog" not in src:
        return None
    title = str(result.get("song_source_name") or result.get("song") or "").strip().lower()
    return _catalog_index().get(title) if title else None


def focus_idea(result: Mapping[str, Any], instrument: str, focus: str, level: str) -> tuple[str, str]:
    """``(what to work on, a concrete challenge)`` for this song, instrument, focus and level."""
    rec = _song_record(result)
    t = tempo_facts(result)
    from multitrack_focus_ideas import _idea_kind, _is_drums, focus_exercise

    level = normalize_level(level)
    if level == "Beginner" or _is_drums(instrument) or (level == "Advanced" and _idea_kind(focus) == "bebop"):
        return focus_exercise(instrument, focus, level, bpm=t.practice)
    if rec is not None:
        try:
            from practice_focus_policy import canonical_instrument_label
            from song_card_guidance import build_song_card_guidance

            ext = rec.get("extensions") or {}
            key = str(result.get("display_key") or rec.get("key") or "")
            card = build_song_card_guidance(
                rec, level=level, instrument=canonical_instrument_label(instrument) or instrument, focus=focus,
                practice_key=key, chart_key=key, bpm=t.practice or ext.get("default_bpm"),
                time_signature=t.meter or ext.get("time_signature") or "4/4", groove=ext.get("default_groove") or "",
            )
            if card.get("focus") or card.get("challenge"):
                return str(card.get("focus") or ""), str(card.get("challenge") or "")
        except Exception:
            pass
    return focus_exercise(instrument, focus, level, bpm=t.practice)


# --------------------------------------------------------------------------------------------- the report
def _focuses_for(result: Mapping[str, Any], inst: str) -> list[str]:
    mapping = result.get("instrument_focuses") or {}
    if isinstance(mapping, Mapping) and inst in mapping:
        vals = mapping.get(inst) or []
        vals = [vals] if isinstance(vals, str) else list(vals)
        return [str(v).strip() for v in vals if str(v).strip()]
    vals = result.get("practice_focuses") or ([result.get("focus")] if result.get("focus") else [])
    return [str(v).strip() for v in vals if str(v).strip()]


def build_musician_report(result: Mapping[str, Any], *, level: Any = None) -> dict[str, Any]:
    level = normalize_level(level or result.get("level"))
    obs = observations(result)
    insts = report_instruments(result)
    ensemble = len(insts) > 1
    blended = is_blended_mix(result)
    t = tempo_facts(result)
    limit_good = 2 if level == "Beginner" else 3
    limit_bad = 2 if level == "Beginner" else 3

    goods = sorted((o for o in obs if o.positive), key=lambda o: -o.weight)[:limit_good]
    bads = sorted((o for o in obs if not o.positive), key=lambda o: -o.weight)[:limit_bad]

    did_well = [o.says[level] for o in goods]
    improve = [{"what": o.says[level], "how": o.practice.get(level, "")} for o in bads]

    # Overall: one short paragraph.
    who = " + ".join(insts) if insts else "your recording"
    tempo_bit = ""
    if t.practice and level != "Beginner":
        tempo_bit = f"Recorded at {t.practice} BPM."
    opening = {
        "Beginner": "Nice work getting this recording done.",
        "Intermediate": "A solid take to learn from.",
        "Advanced": "Here is what stood out musically.",
    }[level]
    if goods and bads:
        # What to improve is listed below with its exercise: the overall points to it instead of saying it twice.
        middle = f"{goods[0].says[level]} The most important thing to work on is listed below."
    elif goods:
        middle = f"{goods[0].says[level]} Nothing big stood out as a problem in this take."
    elif bads:
        middle = f"The main thing to work on next: {bads[0].says[level][0].lower()}{bads[0].says[level][1:]}"
    else:
        middle = "This recording did not give enough clear evidence for detailed feedback, so the ideas below are general."
    overall = " ".join(p for p in (opening, middle, tempo_bit) if p)
    del who
    if goods and (middle.startswith(goods[0].says[level])):
        did_well = did_well[1:]          # said in the overall; not said again in the list

    # Each instrument: its own Practice Focus ideas (labelled as ideas on a blended recording).
    instruments: list[dict[str, Any]] = []
    for inst in insts:
        focs = _focuses_for(result, inst) or []
        lines: list[str] = []
        for foc in focs[: (1 if level == "Beginner" else 2)]:
            what, challenge = focus_idea(result, inst, foc, level)
            if level == "Beginner" and challenge:
                lines += [f"General exercise for your {foc} focus: {what}", f"Try this: {challenge}"]
                continue
            if what:
                lines.append(f"General exercise for your {foc} focus: {what}")
            if challenge:
                lines.append(f"Try this: {challenge}")
        if not focs:
            lines.append("No Practice Focus was chosen for this instrument.")
        instruments.append({"name": inst, "focuses": focs, "lines": lines, "measured": not blended})

    # The band together: said once.
    ensemble_lines: list[str] = []
    if ensemble:
        # Said once: what is already listed above is not repeated here.
        shown = set(did_well) | {i["what"] for i in improve}
        ens = [o for o in obs if o.scope == "ensemble" and o.says[level] not in shown]
        ensemble_lines = [o.says[level] for o in sorted(ens, key=lambda o: -o.weight)[:2]]
        if not ensemble_lines:
            ensemble_lines = ["The points above are about how the instruments played together."]

    # Next practice session: a few concrete steps. An exercise already written above is pointed to, not repeated.
    nxt: list[str] = [i["how"] for i in improve if i.get("how")][:2]
    with_ideas = [i["name"] for i in instruments if i.get("focuses")]
    if with_ideas:
        nxt.append(("Do the \u201cTry this\u201d exercise for your instrument" if len(with_ideas) == 1 else
                    "Each player: do your own \u201cTry this\u201d exercise") + " for five minutes.")
    if not improve:
        nxt.append("Record the song again and listen for one thing that got better." if level == "Beginner" else
                   "Record the same section again and compare the two takes.")
    steady = any(o.key == "steady" for o in goods) and not any(o.key in ("unsteady", "rushing", "dragging", "loose") for o in bads)
    if steady and t.practice and level != "Beginner":
        nxt.append(f"When this feels easy at {t.practice} BPM, try it 5 to 10 BPM faster.")
    nxt = nxt[: (2 if level == "Beginner" else 3)]

    notes: list[str] = []
    if blended and ensemble:
        notes.append("This is one recording of the whole band, so the comments above are about the band. The "
                     "instrument sections are practice ideas.")
    if not obs:
        notes.append("The recording was short or quiet, so there was little to measure.")
    if t.original and t.practice and t.original != t.practice and level != "Beginner":
        notes.append(f"The song's original tempo is {t.original} BPM. This recording is coached at your {t.practice} BPM.")

    return {
        "level": level,
        "overall": overall,
        "did_well": did_well,
        "improve": improve,
        "instruments": instruments,
        "ensemble": ensemble_lines,
        "next_session": nxt,
        "notes": notes,
        "tempo": {"practice": t.practice, "detected": t.detected, "original": t.original},
    }


def _stem_rows(stem: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return [e for e in (stem.get("instruments") or []) if isinstance(e, Mapping) and e.get("status") == "analysed"]


_EXERCISE_NAMES = {
    "time": "the metronome exercise", "tuning": "the tuner exercise", "held": "the long-note exercise",
    "space": "the breathing places", "touch": "the even-volume exercise", "accents": "the accent exercise",
    "chords": "the long notes that do not fit", "phrases": "the phrase that crosses the chord change",
    "rhythm": "the rhythm exercise",
}


def build_stem_report(result: Mapping[str, Any], stem: Mapping[str, Any]) -> dict[str, Any]:
    """The report when every instrument was heard on its own: who did what is known, so nothing is guessed.

    Overall (the best thing, the first thing to work on) -> each instrument -> the band together -> next session.
    """
    level = normalize_level(stem.get("level") or result.get("level"))
    t = tempo_facts(result)
    band = stem.get("ensemble") if isinstance(stem.get("ensemble"), Mapping) else {}
    rows = _stem_rows(stem)
    opening = {"Beginner": "Nice work getting this recording done.", "Intermediate": "A solid take to learn from.",
               "Advanced": "Here is what stood out musically."}[level]
    best = next(iter(band.get("well") or []), "")
    todo = [(str(e.get("name") or ""), dict(i)) for e in rows for i in list(e.get("improve") or []) + list(e.get("song_improve") or [])]
    together = next(iter(band.get("improve") or []), "")
    if together and (stem.get("other_tempo") or stem.get("tempo_unsure")):
        main = together                                  # what could not be compared, and what to do about it
    elif together:
        main = f"Work on this together first: {together}"
    elif any(not i.get("idea") for _, i in todo):
        todo = [x for x in todo if not x[1].get("idea")] + [x for x in todo if x[1].get("idea")]
        what = str(todo[0][1].get("what") or "")
        main = f"The first thing to work on is for {todo[0][0]}: {what[:1].lower()}{what[1:]}"
    else:
        main = "Nothing big stood out as a problem in this take."
    tempo = f"Recorded at {t.practice} BPM." if t.practice and level != "Beginner" and not stem.get("other_tempo") and not stem.get("tempo_unsure") else ""
    # The next session points to the exercises above instead of writing them out again.
    nxt: list[str] = []
    if together and re.search(r"\d:\d\d", together):
        nxt.append("Listen to your mix together, and play the place named at the top of this report until it fits.")
    named: list[str] = []
    for name, i in todo:
        if i.get("idea"):
            continue
        kind = _EXERCISE_NAMES.get(str(i.get("key") or ""), "the exercise above")
        if name not in [n.split(":")[0] for n in named]:
            named.append(f"{name}: start with {kind}.")
    nxt += named[: 1 if level == "Beginner" else 2]
    # Owner 12-17: three useful lines at most, never filler. The re-record line closes the list only when
    # there is room (a report with two specific exercises does not also need it).
    if len(nxt) < 2 and any(n.get("drill") for e in rows for n in (e.get("focus_notes") or [])):
        nxt.append("Each player: five minutes on the practice exercise above.")
    if len(nxt) < 2:
        nxt.append("Record the song again and listen for one thing that got better." if level == "Beginner" else
                   "Record the same section again and compare the two takes.")
    return {
        "level": level, "overall": " ".join(x for x in (opening, best, main, tempo) if x),
        "did_well": [], "improve": [], "instruments": [], "ensemble": [], "stems": True,
        "band_said": [x for x in (best, together) if x],
        "next_session": nxt[: 2 if level == "Beginner" else 3], "notes": [],
        "tempo": {"practice": t.practice, "detected": t.detected, "original": t.original},
    }


def attach_musician_report(result: dict[str, Any]) -> dict[str, Any]:
    """Keep the report with a fresh analysis (plain text only, so it is saved and restored with it)."""
    if isinstance(result, dict) and result.get("ok"):
        stem = result.get("stem_analysis")
        usable = isinstance(stem, Mapping) and stem.get("available") and _stem_rows(stem)
        result["musician_report"] = build_stem_report(result, stem) if usable else build_musician_report(result)
    return result


def musician_report_for(result: Mapping[str, Any]) -> dict[str, Any] | None:
    """The report kept with the result; written now for a fresh one; None for an older saved analysis whose
    measurements are gone (its detailed sections are shown instead of a report with nothing in it)."""
    kept = result.get("musician_report")
    if isinstance(kept, Mapping) and kept.get("overall"):
        return dict(kept)
    if _feat(result.get("features"), "onset_times") is None:
        return None
    return build_musician_report(result)


# --------------------------------------------------------------------------------------------- HTML
REPORT_CSS = """
<style>
.ra-mr { margin-bottom: 14px; }
.ra-mr h3 { margin: 14px 0 6px; font-size: 1.02rem; }
.ra-mr ul { margin: 4px 0 0 0; padding-left: 1.2em; }
.ra-mr li { margin: 3px 0; line-height: 1.45; }
.ra-mr .ra-mr-how { color: #334155; }
.ra-mr .ra-mr-inst { margin: 8px 0; padding: 8px 10px; border-radius: 10px; background: rgba(241,245,249,.7); }
.ra-mr .ra-mr-note { color: #475569; font-size: .88rem; margin-top: 8px; }
details.ra-detail { margin-top: 10px; }
details.ra-detail > summary { cursor: pointer; font-weight: 800; padding: 10px 12px; border-radius: 10px;
  background: rgba(226,232,240,.6); }
</style>
"""


def _e(x: Any) -> str:
    return html.escape(str(x or ""))


def render_musician_report_html(report: Mapping[str, Any], *, stems_html: str = "") -> str:
    """``stems_html``: the instrument and band sections measured from the separate recordings (Package 4)."""
    parts = [REPORT_CSS, '<div class="ra-card ra-mr">']
    parts.append(f'<h3>Overall performance</h3><p>{_e(report.get("overall"))}</p>')
    if report.get("did_well"):
        parts.append("<h3>What you did well</h3><ul>" + "".join(f"<li>{_e(x)}</li>" for x in report["did_well"]) + "</ul>")
    if report.get("improve"):
        items = "".join(
            f'<li>{_e(i.get("what"))}' + (f' <span class="ra-mr-how">{_e(i.get("how"))}</span>' if i.get("how") else "") + "</li>"
            for i in report["improve"])
        parts.append(f"<h3>What to improve</h3><ul>{items}</ul>")
    if report.get("instruments"):
        title = "Individual instrument coaching" if len(report["instruments"]) > 1 else "Your instrument"
        parts.append(f"<h3>{title}</h3>")
        for inst in report["instruments"]:
            lines = "".join(f"<li>{_e(x)}</li>" for x in inst.get("lines") or [])
            parts.append(f'<div class="ra-mr-inst"><strong>{_e(inst.get("name"))}</strong><ul>{lines}</ul></div>')
    if report.get("ensemble"):
        parts.append("<h3>Multitrack ensemble coaching</h3><ul>" + "".join(f"<li>{_e(x)}</li>" for x in report["ensemble"]) + "</ul>")
    if report.get("stems") and stems_html:
        parts.append(stems_html)
    if report.get("next_session"):
        parts.append("<h3>Your next practice session</h3><ol>" + "".join(f"<li>{_e(x)}</li>" for x in report["next_session"]) + "</ol>")
    for n in report.get("notes") or []:
        parts.append(f'<p class="ra-mr-note">{_e(n)}</p>')
    parts.append("</div>")
    return "".join(parts)


def report_as_text(report: Mapping[str, Any]) -> str:
    """Plain-text version (sample reports, logs)."""
    out = [f"[{report.get('level')}]", "Overall performance", f"  {report.get('overall')}"]
    if report.get("did_well"):
        out += ["What you did well"] + [f"  - {x}" for x in report["did_well"]]
    if report.get("improve"):
        out += ["What to improve"] + [f"  - {i['what']} {i.get('how') or ''}".rstrip() for i in report["improve"]]
    for inst in report.get("instruments") or []:
        out += [f"{inst['name']}"] + [f"  - {x}" for x in inst.get("lines") or []]
    if report.get("ensemble"):
        out += ["Multitrack ensemble coaching"] + [f"  - {x}" for x in report["ensemble"]]
    if report.get("next_session"):
        out += ["Your next practice session"] + [f"  {i + 1}. {x}" for i, x in enumerate(report["next_session"])]
    out += [f"  ({n})" for n in report.get("notes") or []]
    return "\n".join(out)


__all__ = [
    "attach_musician_report",
    "build_stem_report",
    "musician_report_for",
    "build_musician_report",
    "normalize_level",
    "observations",
    "render_musician_report_html",
    "report_as_text",
    "tempo_facts",
]
