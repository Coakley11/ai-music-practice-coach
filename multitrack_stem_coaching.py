"""Package 4: from one recording's measurements to a few useful lines for the musician (2026-12-17).

Every limit here sits outside what real performances show (docs/ENSEMBLE_COACHING_CALIBRATION.md), so what
good players do - swing, rests, fills, playing behind the beat, soft and loud phrases - is never reported as a
mistake. The player level changes how much is said and how musical the exercise is, never how hard the English
is. When a recording does not show something clearly it is listed as not judged, never guessed.

numpy only, deterministic, no Streamlit.
"""

from __future__ import annotations

from typing import Any, Mapping

import numpy as np

from multitrack_stem_ensemble import HOP_SEC, clock

_WIND_FAMILIES = ("flute", "clarinet", "saxophone", "trumpet", "trombone", "voice")


def say(level: str, beginner: str, intermediate: str, advanced: str) -> str:
    return {"Beginner": beginner, "Advanced": advanced}.get(level, intermediate)


def _num(value: Any) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return 0.0
    return out if np.isfinite(out) else 0.0


def _family(instrument: str) -> str:
    try:
        from analysis_coach_quality import instrument_family

        return str(instrument_family(instrument))
    except Exception:
        return "general"


def _beats_per_bar(meter: str) -> float:
    try:
        top, bottom = str(meter or "4/4").split("/")
        n, d = int(top), int(bottom)
    except (ValueError, TypeError):
        return 4.0
    if n <= 0:
        return 4.0
    return n / 3.0 if d == 8 and n % 3 == 0 else float(n)


def _row(key: str, good: bool, weight: float, what: str, how: str = "") -> dict[str, Any]:
    return {"key": key, "good": good, "weight": weight, "what": what, "how": how}


# --------------------------------------------------------------------------- time (every instrument)
def time_rows(feel: Any, *, level: str, bpm: float | None, kind: str) -> list[dict[str, Any]]:
    from multitrack_time_feel import moment_of_change, time_verdict

    lead = kind == "lead"
    verdict = time_verdict(feel, lead=lead)
    at = f" at {int(round(bpm))} BPM" if bpm else ""
    moment = moment_of_change(feel, lead=lead)
    near = f" from about {clock(moment)}" if moment is not None else ""
    if verdict == "steady":
        if feel.swing is not None and feel.swing >= 0.6 and level != "Beginner":
            return [_row("time", True, 3.0, say(
                level, "", "Your time is steady, with a clear swing feel.",
                "Your time is steady, and the swing stays even from phrase to phrase."))]
        return [_row("time", True, 3.0, say(
            level, "You kept a steady beat.", "Your time is steady from start to finish.",
            "You hold the time well from start to finish."))]
    if verdict in ("speeds_up", "slows_down"):
        up = verdict == "speeds_up"
        return [_row("time", False, 3.0, say(
            level, f"You {'speed up' if up else 'slow down'} a little{near}.",
            f"The tempo {'picks up' if up else 'drops'}{near}.",
            f"The tempo {'climbs' if up else 'sinks'}{near}, about {abs(feel.end_pct - feel.start_pct):.0f}% by the end."),
            say(level, f"Play it again with the metronome{at}. Play softly, and listen for the click.",
                "Play that part with the click on beats 2 and 4 until it stays relaxed.",
                "Set the click to beat 1 of every second bar, and play through that spot without pushing."))]
    if verdict in ("fast", "slow"):
        fast = verdict == "fast"
        return [_row("time", False, 2.8, say(
            level, f"You played a little {'faster' if fast else 'slower'} than the recording's beat.",
            f"You run slightly {'ahead of' if fast else 'behind'} the recording's tempo all the way through.",
            f"Your tempo sits about {abs(feel.tempo_pct):.0f}% {'above' if fast else 'below'} the recording's, so you slowly "
            "move away from the other parts."),
            say(level, "Tap your foot with the recording for a few bars before you start to play.",
                "Count two bars with the recording before you enter, and check yourself at each new section.",
                "Find the first bar where you no longer meet the other parts, and loop the two bars before it."))]
    if verdict == "tempo_unsure":
        return []                       # said once for the report (unsure_tempo_line), never as a fault of this player
    if verdict == "moves":
        return [_row("time", False, 2.2, say(
            level, "Your beat moves around a little.", "Your tempo moves back and forth between phrases.",
            "Your tempo moves more than the other parts do."),
            say(level, "Clap the beat along with the recording, then play again.",
                "Loop four bars with the click, and count through the rests.",
                "Keep the freedom inside the phrase, and meet the beat again where the next one starts."))]
    if verdict == "loose":
        return [_row("time", False, 2.0, say(
            level, "Some notes come a little before or after the beat.", "Some notes on the beat land early or late.",
            "The notes on the beat are not all in the same place, so the groove feels a little loose."),
            say(level, "Play one note on every click for one minute.",
                "Play the rhythm of one phrase on a single note until it sits with the click.",
                "Record only the notes that fall on the beat, then add the others around them."))]
    return []


# --------------------------------------------------------------------------- volume
def touch_rows(levels: np.ndarray, times: np.ndarray, *, level: str, offset: float) -> list[dict[str, Any]]:
    """Slow changes of volume are musical shape; single notes that jump out are something to even out."""
    if levels.size < 20:
        return []
    base = np.asarray([float(np.median(levels[np.abs(times - t) <= 2.0])) for t in times])
    jump = levels - base
    uneven = 1.4826 * float(np.median(np.abs(jump)))
    shape = float(np.percentile(base, 90) - np.percentile(base, 10))
    if uneven >= 6.5:
        worst = clock(float(times[int(np.argmax(np.abs(jump)))]) + offset)
        return [_row("touch", False, 1.8, say(
            level, "Some notes are much louder or softer than the notes around them.",
            f"Single notes jump out of the line, for example at {worst}.",
            f"The volume changes more from note to note than from phrase to phrase (listen at {worst})."),
            say(level, "Play five notes in a row and make them all equally loud.",
                "Play the phrase at one volume first, then add the shape back.",
                "Play the line with one even weight, then choose the two notes that deserve more."))]
    if shape >= 5.0:
        return [_row("touch", True, 1.6, say(
            level, "You used soft and loud playing.", "You shape the volume from phrase to phrase.",
            "The volume follows the phrases, which gives the line direction."))]
    if shape < 2.0 and level != "Beginner":
        return [_row("touch", False, 1.0, "The volume stays about the same from phrase to phrase.", say(
            level, "", "Choose one phrase to play softer and one to play fuller.",
            "Decide where the loudest moment of the chorus is, and lead up to it."))]
    return []


# --------------------------------------------------------------------------- one-line instruments
def _tuning_rows(tune: Mapping[str, Any], notes: list[dict[str, Any]], *, level: str, offset: float, voice: bool,
                 wind: bool) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    bias, wobble = _num(tune.get("pitch_sharp_bias")), _num(tune.get("pitch_cents_std"))
    tail = _num(tune.get("pitch_tail_drop_cents"))
    tool = "Sing one note with a piano or a tuner" if voice else "Play one long note with a tuner"
    if abs(bias) >= 15:
        sharp = bias > 0
        rows.append(_row("tuning", False, 2.6, say(
            level, f"Your notes are a little too {'high' if sharp else 'low'}.",
            f"You play a little {'sharp' if sharp else 'flat'} most of the time.",
            f"Overall you play about {abs(bias):.0f} cents {'sharp' if sharp else 'flat'}."),
            say(level, f"{tool} before you record, and listen until it matches.",
                f"{tool} before you record, then check the same note again after the song.",
                "Tune after you have warmed up, then check one low, one middle and one high note against a steady "
                "background note.")))
    elif wobble <= 22:
        rows.append(_row("tuning", True, 2.2, say(
            level, "Your notes are in tune.", "Your notes are in tune and held steady.",
            "You play in tune, and long notes stay where you place them.")))
    long_notes = [n for n in notes if n["dur"] >= 0.6]
    shaky = [n for n in long_notes if n["wobble"] >= 45.0]
    if len(long_notes) >= 4 and len(shaky) >= 0.4 * len(long_notes):
        where = clock(shaky[0]["t"] + offset)
        rows.append(_row("held", False, 2.0, say(
            level, "Some long notes move up and down.", f"Some long notes waver, for example at {where}.",
            f"The pitch of your long notes moves, for example at {where}. If that is vibrato, make it slower and more even."),
            say(level, "Hold one easy note for four slow beats and keep it still.",
                "Hold each long note of the phrase straight first, then add vibrato on purpose.",
                "Start the long notes straight, and let the vibrato begin halfway through.")))
    elif len(long_notes) >= 4 and tail <= -20:
        rows.append(_row("held", False, 1.6, say(
            level, "Long notes drop a little at the end.", "Long notes sink a little before you let them go.",
            "Long notes go flat just before the release."),
            say(level, "Keep the air moving until the note is finished." if wind else "Keep the note still until you let go.",
                "Keep the support going until after the note ends.",
                "Treat the end of the note as part of the note, and keep the support through it.")))
    return rows


def lead_rows(sig: Mapping[str, Any], *, level: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    tune = sig.get("tuning") or {}
    notes = list(sig.get("notes") or [])
    offset = float(sig.get("placement_sec") or 0.0)
    family = _family(str(sig.get("instrument") or ""))
    wind = family in _WIND_FAMILIES
    measures: dict[str, Any] = {"clear_notes": len(notes)}
    rows: list[dict[str, Any]] = []
    if str(tune.get("pitch_evidence") or "low") == "high":
        measures.update(tuning_offset_cents=round(_num(tune.get("pitch_sharp_bias"))),
                        held_note_wobble_cents=round(_num(tune.get("pitch_cents_std"))))
        rows += _tuning_rows(tune, notes, level=level, offset=offset, voice=family == "voice", wind=wind)
    if len(notes) < 12:
        return rows, measures
    start = np.asarray([n["t"] for n in notes])
    end = start + np.asarray([n["dur"] for n in notes])
    breaks = np.flatnonzero(start[1:] - end[:-1] >= 0.25)
    first = np.concatenate([[start[0]], start[breaks + 1]])
    lengths = np.concatenate([end[breaks], [end[-1]]]) - first
    measures["phrases"] = int(lengths.size)
    k = int(np.argmax(lengths))
    if wind and lengths[k] >= 18.0:
        where = clock(first[k] + offset)
        rows.append(_row("space", False, 1.9, say(
            level, f"One part has no place to breathe. It starts at {where}.",
            f"From {where} you play for {lengths[k]:.0f} seconds without a rest.",
            f"From {where} the line runs {lengths[k]:.0f} seconds without a breath, so the ideas run together."),
            say(level, "Choose where you will breathe, and leave out a note there.",
                "Mark two breathing places, and let the phrase end before each one.",
                "Leave out the last notes of one idea, so the next one can be heard arriving.")))
    elif lengths.size >= 3:
        rows.append(_row("space", True, 1.8, say(
            level, "You leave space between your phrases.", "Your phrases have clear endings, with space between them.",
            "You play complete ideas and let them breathe.")))
    rows += touch_rows(np.asarray([n["level_db"] for n in notes]), start, level=level, offset=offset)
    return rows, measures


# --------------------------------------------------------------------------- drums
def drum_rows(sig: Mapping[str, Any], *, level: str, bpm: float | None,
              meter: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Accents and fills; the drummer's time comes from ``time_rows`` like everyone else's."""
    on = np.asarray(sig.get("onsets"), dtype=float)
    song_on = np.asarray(sig.get("song_onsets"), dtype=float)
    env = np.asarray(sig.get("env"), dtype=float)
    feel = sig["feel"]
    from multitrack_time_feel import time_verdict
    rows: list[dict[str, Any]] = []
    measures: dict[str, Any] = {"hits": int(on.size)}
    unsure = time_verdict(feel, lead=False) == "tempo_unsure"
    if on.size >= 60 and feel.ok and not feel.confident and not feel.other_tempo:
        rows.append(_row("time", False, 2.4, say(
            level, "It is hard to hear one steady beat in the drums.", "The hits do not settle on one clear beat.",
            "The hits land in so many different places that no clear pulse forms."),
            say(level, "Play a very simple beat with the metronome. Add nothing until it feels easy.",
                "Play only bass drum and snare with the click, then add the cymbal.",
                "Play only the ride and the hi-hat foot. Bring the other drums back one at a time.")))
    hits = []
    for t in on:
        i = int(t / HOP_SEC)
        seg = env[i: i + int(0.03 / HOP_SEC) + 1]
        if seg.size:
            hits.append(20.0 * np.log10(max(float(seg.max()), 1e-9)))
    if len(hits) >= 16:
        spread = float(np.percentile(hits, 90) - np.percentile(hits, 10))
        measures["hit_level_spread_db"] = round(spread, 1)
        if spread < 5.0:
            rows.append(_row("accents", False, 1.5, say(
                level, "Every hit is about equally loud.", "All the hits have the same volume, so the groove sounds flat.",
                "There is little difference between your accents and the notes in between."),
                say(level, "Make beats 2 and 4 a little louder than the rest.",
                    "Accent beats 2 and 4, and play the notes between them softly.",
                    "Keep the accents where they are, and play the notes in between at half the volume.")))
        elif spread >= 10.0:
            rows.append(_row("accents", True, 1.7, say(
                level, "Your strong hits stand out clearly.", "Good contrast between accents and lighter hits.",
                "Accents and softer notes are clearly apart, which gives the groove depth.")))
    if bpm and level != "Beginner" and not feel.other_tempo and not unsure:   # bar numbers only mean something in tempo
        bar_len = _beats_per_bar(meter) * 60.0 / float(bpm)
        bars = np.floor(song_on[song_on >= 0] / bar_len).astype(int)
        counts = np.bincount(bars) if bars.size else np.zeros(0, int)
        played = counts[counts > 0]
        if played.size >= 8:
            usual = float(np.median(played))
            busy = [i + 1 for i, c in enumerate(counts) if c >= max(usual * 1.6, usual + 4)]
            measures["busy_bars"] = busy[:12]
            if 1 <= len(busy) <= played.size // 4:
                where = ", ".join(f"bar {b} ({clock((b - 1) * bar_len)})" for b in busy[:3])
                if sum(1 for b in busy if b % 4 == 0) >= 0.7 * len(busy):
                    rows.append(_row("fills", True, 1.4, f"Your fills lead into the next phrase, for example at {where}."))
                else:
                    rows.append(_row("fills", True, 0.6, f"The busiest bars, probably fills: {where}. Check that each one "
                                                         "leads into what comes next."))
    return rows, measures


# --------------------------------------------------------------------------- Practice Focus
#: Which finding speaks to which focus (first match wins).
_FOCUS_KEYS = (
    (("rhythm", "time", "timing", "groove", "tempo", "pocket", "syncop", "pulse", "strum", "comping", "walking"), ("time",)),
    (("intonation", "pitch"), ("tuning", "held")),
    (("guide tone",), ()),
    (("tone", "vibrato"), ("held",)),
    (("breath", "phras", "endurance", "emotional"), ("space",)),
    (("dynamic",), ("touch", "accents")),
    (("fill",), ("fills",)),
)
_NOT_FOR_DRUMS = ("melody", "harmony", "tone", "intonation", "pitch", "scale", "chord", "pentatonic")


def focus_notes(focuses: list[str], rows: list[dict[str, Any]], *, level: str, instrument: str, kind: str,
                bpm: float | None) -> list[dict[str, str]]:
    """Each chosen focus: what this recording shows about it (when it does), and one exercise for it."""
    from multitrack_focus_ideas import focus_exercise

    by_key = {r["key"]: r for r in sorted(rows, key=lambda r: r["weight"])}
    out: list[dict[str, str]] = []
    for focus in focuses[: 1 if level == "Beginner" else 2]:
        low = focus.lower()
        if kind == "drums" and any(w in low for w in _NOT_FOR_DRUMS):
            out.append({"focus": focus, "note": f"{focus} is not judged from a drum recording.", "drill": ""})
            continue
        keys = next((k for words, k in _FOCUS_KEYS if any(w in low for w in words)), ())
        hit = next((by_key[k] for k in keys if k in by_key), None)
        if hit is not None and not hit["good"] and hit["how"]:
            out.append({"focus": focus, "note": hit["what"], "drill": hit["how"]})   # it leads; not said twice (below)
            continue
        idea, exercise = focus_exercise(instrument, focus, level, bpm=bpm)
        out.append({"focus": focus, "note": idea, "drill": exercise})
    return out


# --------------------------------------------------------------------------- one recording
def coach_signal(sig: dict[str, Any], *, level: str, bpm: float | None, meter: str, focuses: list[str]) -> dict[str, Any]:
    """Turn one recording's measurements into a few useful, level-appropriate lines."""
    from multitrack_time_feel import time_feel, time_verdict

    kind = str(sig.get("kind") or "other")
    sig.setdefault("feel", time_feel(sig["song_onsets"], bpm))
    feel = sig["feel"]
    clear_time = bool(feel.ok and feel.confident)
    other_tempo = bool(feel.other_tempo)
    rows = time_rows(feel, level=level, bpm=bpm, kind=kind)
    measures: dict[str, Any] = {}
    not_judged: list[str] = []
    if kind == "drums":
        more, measures = drum_rows(sig, level=level, bpm=bpm, meter=meter)
        rows += more
        if not other_tempo and not any(r["key"] == "time" for r in rows):
            not_judged.append("time (too few clear hits)")
    elif kind == "lead":
        more, measures = lead_rows(sig, level=level)
        rows += more
        if str((sig.get("tuning") or {}).get("pitch_evidence") or "low") != "high":
            not_judged.append("tuning (too few clear notes)")
        if not clear_time and not other_tempo:
            not_judged.append("time (this part is played freely, or has too few notes)")
    else:
        on = np.asarray(sig.get("onsets"), float)
        env = np.asarray(sig.get("env"), float)
        index = (on / HOP_SEC).astype(int)
        index = index[index < env.size]
        peaks = np.asarray([float(env[i: i + 20].max()) for i in index])
        rows += touch_rows(20.0 * np.log10(np.maximum(peaks, 1e-9)), on[: index.size], level=level,
                           offset=float(sig.get("placement_sec") or 0.0))
        not_judged.append("tuning (low notes are not measured well)" if kind == "bass" else
                          "tuning and single notes (several notes sound at once)")
        if not clear_time and not other_tempo:
            not_judged.append("time (too few clear notes)")
    if other_tempo:
        not_judged.append("time (this recording follows another tempo than the project)")
    elif time_verdict(feel, lead=kind == "lead") == "tempo_unsure":
        not_judged.append("time (this recording's tempo is close to the project's but not on it: a different tempo cannot "
                          "be told from rushing or dragging)")
    if clear_time:
        measures.update(tempo_difference_pct=feel.tempo_pct, tempo_change_pct=round(feel.end_pct - feel.start_pct, 1),
                        on_beat_spread_ms=feel.beat_spread_ms)
    ranked = sorted(rows, key=lambda r: -r["weight"])
    notes = focus_notes(focuses, rows, level=level, instrument=str(sig.get("instrument") or ""), kind=kind, bpm=bpm)
    in_focus = {n["note"] for n in notes}
    good_n, work_n = {"Beginner": (1, 1), "Advanced": (2, 2)}.get(level, (2, 1))
    good_rows = [r for r in ranked if r["good"]][:good_n]
    well = [r["what"] for r in good_rows]
    work = [r for r in ranked if not r["good"] and r["what"] not in in_focus]
    # An even volume is an idea for next time, not a problem: only when nothing else needs work.
    work = [r for r in work if r["weight"] > 1.0 or len(work) == 1][:work_n]
    improve = [{"key": r["key"], "what": r["what"], "how": r["how"], "idea": r["weight"] <= 1.0} for r in work]
    if not well and not improve and not any(n["note"] in {r["what"] for r in rows} for n in notes):
        well = ["Nothing stood out as a problem in this recording."] if rows or clear_time else []
    return {
        "well": well,
        "well_keys": [r["key"] for r in good_rows],
        "improve": improve,
        "findings": well + [i["what"] for i in improve] + [n["note"] for n in notes if n["note"] in {r["what"] for r in rows}],
        "measures": measures,
        "not_judged": not_judged,
        "focus_notes": notes,
    }


def other_tempo_line(names: list[str], *, level: str, bpm: float | None, everyone: bool) -> str:
    """One sentence for the whole report when recordings do not follow the project's tempo. Never a criticism."""
    if not names or not bpm:
        return ""
    who = ("These recordings do" if len(names) > 1 else "This recording does") if everyone else (
        f"{', '.join(names[:-1])} and {names[-1]} do" if len(names) > 1 else f"{names[0]} does")
    speed = f"{int(round(bpm))} BPM"
    return say(level,
               f"{who} not match the speed of this project ({speed}), so your timing is not judged. Set the project to "
               "the speed you played, then send it again.",
               f"{who} not follow the project's tempo ({speed}), so timing is not judged. Set the project to the "
               "tempo you played at, then send it again.",
               f"{who} not follow the project's tempo ({speed}), so nothing is compared with its beat, bars or chords. Set "
               "the project to the tempo you played at, then send it again.")


def unsure_tempo_line(names: list[str], *, level: str, bpm: float | None, everyone: bool) -> str:
    """One honest sentence when a take's tempo cannot be told apart from the project's: neither blame nor praise."""
    if not names or not bpm:
        return ""
    who = ("These recordings do" if len(names) > 1 else "This recording does") if everyone else (
        f"{', '.join(names[:-1])} and {names[-1]} do" if len(names) > 1 else f"{names[0]} does")
    speed = f"{int(round(bpm))} BPM"
    return say(level,
               f"{who} not sit exactly on the speed of this project ({speed}). It cannot be heard whether you played at a "
               "different speed or ran a little ahead or behind, so your timing is not judged. Play along with the project "
               "once more to check. If you chose another speed, set the project to it and send it again.",
               f"{who} not sit exactly on the project's tempo ({speed}). A take at a slightly different tempo cannot be told "
               "from rushing or dragging, so timing is not judged. Check it against the click at "
               f"{speed}, or set the project to the tempo you played and send it again.",
               f"{who} sit off the project's beat ({speed}) by a margin that fits a different tempo setting as well as a "
               "timing habit, so no rush or drag is claimed, and bars and chords are not compared. Record against the click, "
               "or set the project to your tempo, and send it again.")


__all__ = ["coach_signal", "drum_rows", "focus_notes", "lead_rows", "other_tempo_line", "say", "time_rows", "touch_rows",
           "unsure_tempo_line"]
