"""Package 4: coaching each instrument from its own separate Multitrack recording.

When a Multitrack mix sent with **Send to AI Coaching** is analysed (the musician presses **Analyze
ensemble**), the finished mix is analysed exactly as before. In addition, each instrument that is
audible in that mix is read back from the session (``mt_tracks``), checked against the fingerprint
recorded at Send, and analysed as itself:

* **Drums** - rhythm only: pulse steadiness and drift, groove against the beat grid, dynamics (accents),
  and busier bars (fills) by bar number. No pitch, tuning or melodic findings and no pitch score.
* **Lead instruments** (flute, saxophones, trumpet, clarinet, trombone, voice, violin) -
  ``recording_analysis.analyze_recording`` with that instrument's own range, technique branch and
  Practice Focus: tuning (only with enough clearly detected notes), held-note steadiness, dynamics,
  phrasing (space between phrases) and its focus notes.
* **Piano, guitar, bass and others** - the same analysis, but tuning is not judged (chords and low
  notes are not measured reliably from one microphone).

Then the band together (``multitrack_stem_ensemble``): shared pulse, balance at the mixer gains, space
between lead parts, and the dynamic shape - said once.

Deterministic: no network, no paid AI, nothing uploaded or stored. The result is a small plain dict
(``stem_analysis``) that the dashboard renders; no audio is kept in it.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping

import numpy as np

from multitrack_stem_ensemble import (
    HOP_SEC,
    activity_mask,
    ensemble_measures,
    instrument_kind,
    stem_signal,
)
from multitrack_stem_manifest import (
    LAYER_UNAVAILABLE_LINE,
    STATUS_EXCLUDED,
    STATUS_OK,
    resolve_session_stems,
)

#: Same key media_multitrack_export_catalog.ANALYSIS_EXPORT_HANDOFF_ID_KEY names (read only here).
_HANDOFF_ID_KEY = "_analysis_export_handoff_id"
#: Same key as media_multitrack_export_catalog.ANALYSIS_EXPORT_IDENTITY_KEY (the handoff's tempo lives there).
_HANDOFF_IDENTITY_KEY = "analysis_multitrack_export_identity"

SECTION_INDIVIDUAL_TITLE = "Individual instruments (from your separate recordings)"
SECTION_BAND_TITLE = "The band together (finished mix)"

BLEED_NOTE_GENERAL = (
    "A separate recording can still pick up sound from speakers or other instruments in the room, so it is "
    "not perfectly isolated."
)

_WIND_FAMILIES = ("flute", "clarinet", "saxophone", "trumpet", "trombone", "voice")


# --------------------------------------------------------------------------- small helpers
def _num(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return default
    if out != out or out in (float("inf"), float("-inf")):
        return default
    return out


def _clamp_score(v: float) -> int:
    return int(max(12, min(96, round(v))))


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
    if d == 8 and n % 3 == 0:
        return n / 3.0
    return float(n)


def bleed_note(monitor_count: Any) -> str:
    """Never claim a separate recording is perfectly isolated."""
    n = int(_num(monitor_count, 0.0))
    if n > 0:
        return (
            f"Recorded while {n} other part{'s' if n != 1 else ''} played through the speakers, so this "
            f"separate recording may also contain some of {'their' if n != 1 else 'its'} sound."
        )
    return "A separate recording may still contain sound picked up from speakers or other instruments."


def focuses_for_instrument(ctx: Mapping[str, Any], instrument: str) -> list[str]:
    """This instrument's own Practice Focuses (the per-instrument mapping); never another instrument's."""
    try:
        from recording_analysis_context import coerce_focus_list
    except Exception:  # pragma: no cover - import-time safety only
        def coerce_focus_list(v: Any) -> list[str]:
            return [str(x).strip() for x in (v or []) if str(x).strip()] if isinstance(v, (list, tuple)) else (
                [str(v).strip()] if str(v or "").strip() else [])
    mapping = ctx.get("instrument_focuses")
    if isinstance(mapping, Mapping) and instrument in mapping:
        return list(coerce_focus_list(mapping.get(instrument)))
    return []


def stem_ctx(base_ctx: Mapping[str, Any] | None, instrument: str, focuses: list[str]) -> dict[str, Any]:
    """The analysis context for ONE separate recording: its own instrument and focus, not a mix."""
    ctx = {
        k: v
        for k, v in dict(base_ctx or {}).items()
        if not str(k).startswith("_") and not callable(v)
    }
    ctx.update(
        instrument=instrument,
        instruments=[instrument],
        target_layer=instrument,
        recording_type="Multitrack layer",
        multitrack_mode="layer",
        practice_focuses=list(focuses),
        focuses=list(focuses),
        focus=focuses[0] if focuses else "",
        instrument_focuses={instrument: list(focuses)},
        mission_ids=[],
        evaluating_criteria_ids=[],
        evaluating_criteria_labels=[],
        mission_evaluation_active=False,
        from_mission_handoff=False,
        backing_track_context=False,
        has_isolated_stems=True,
        uploaded_track_count=1,
    )
    return ctx


def _dynamics_line(env: np.ndarray, *, subject: str = "Your") -> tuple[str, float | None]:
    mask = activity_mask(env)
    if env.size == 0 or int(mask.sum()) < 40:
        return "", None
    db = 20.0 * np.log10(np.maximum(env[mask], 1e-9))
    spread = float(np.percentile(db, 90) - np.percentile(db, 10))
    if spread < 3.0:
        return (f"{subject} volume stays very even - shape the phrases: grow into long notes and soften the "
                "endings."), spread
    if spread > 6.0:
        return f"{subject} volume moves with the music - good dynamic shape.", spread
    return f"{subject} volume changes a little - there is room for more contrast between loud and soft.", spread


def _phrases(env: np.ndarray) -> tuple[int, float, float]:
    """(phrase count, active fraction over the played span, span seconds)."""
    mask = activity_mask(env, bridge_sec=0.3)
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return 0, 0.0, 0.0
    span = mask[idx[0]: idx[-1] + 1]
    min_len = int(0.25 / HOP_SEC)
    # Count only runs long enough to be a phrase.
    count = 0
    run = 0
    for v in span:
        if v:
            run += 1
        else:
            if run >= min_len:
                count += 1
            run = 0
    if run >= min_len:
        count += 1
    return count, float(span.mean()), float(span.size * HOP_SEC)


# --------------------------------------------------------------------------- drums (rhythm only)
def _rolling_median(x: np.ndarray, half: int = 4) -> np.ndarray:
    return np.asarray([float(np.median(x[max(0, i - half): i + half + 1])) for i in range(x.size)])


def _drum_focus_notes(focuses: list[str], lines: dict[str, str]) -> list[dict[str, str]]:
    notes: list[dict[str, str]] = []
    for focus in focuses:
        fl = focus.lower()
        if any(w in fl for w in ("rhythm", "time", "timing", "groove", "tempo", "pulse", "steady")):
            text = " ".join(x for x in (lines.get("pulse"), lines.get("groove")) if x)
        elif "dynamic" in fl:
            text = lines.get("dynamics", "")
        elif any(w in fl for w in ("fill", "improvis", "solo")):
            text = lines.get("fills", "")
        elif "technique" in fl:
            text = " ".join(x for x in (lines.get("pulse"), lines.get("dynamics")) if x)
        else:
            text = (f"{focus} is not judged from a drum recording; for Drums this report covers time, groove, "
                    "dynamics and fills.")
        notes.append({"focus": focus, "note": text or "Not enough clear hits to say."})
    return notes


def drum_coaching(sig: Mapping[str, Any], *, bpm: float | None, meter: str, focuses: list[str]) -> dict[str, Any]:
    """Rhythm-only coaching for a drum recording: no pitch, tuning or melody is ever measured here."""
    on = np.asarray(sig.get("onsets"), dtype=float)
    song_on = np.asarray(sig.get("song_onsets"), dtype=float)
    env = np.asarray(sig.get("env"), dtype=float)
    findings: list[str] = []
    measures: dict[str, Any] = {"hits": int(on.size)}
    scores: dict[str, int] = {}
    lines: dict[str, str] = {}
    if on.size < 8:
        findings.append("Too few clear hits to judge the time from this recording.")
        return {"findings": findings, "scores": scores, "measures": measures,
                "focus_notes": _drum_focus_notes(focuses, lines)}

    ioi = np.diff(on)
    ioi = ioi[ioi > 0.04]
    local = _rolling_median(ioi)
    k = np.maximum(1.0, np.round(ioi / np.maximum(local, 1e-6)))
    jitter = np.abs(ioi - k * local) / np.maximum(local, 1e-6)
    jitter_pct = float(np.median(jitter) * 100.0)
    mid = float(np.median(on))
    first = np.diff(on[on <= mid])
    second = np.diff(on[on > mid])
    drift_pct = 0.0
    if first.size >= 3 and second.size >= 3:
        f_unit, s_unit = float(np.median(first)), float(np.median(second))
        if f_unit > 0:
            drift_pct = (f_unit - s_unit) / f_unit * 100.0
    measures.update(drift_pct=round(drift_pct, 1), jitter_pct=round(jitter_pct, 1))

    if drift_pct >= 4.0:
        lines["pulse"] = (f"The drums speed up through the take (about {drift_pct:.0f}% faster by the end) - practise "
                          "with a click and keep fills from pushing the time.")
    elif drift_pct <= -4.0:
        lines["pulse"] = (f"The drums slow down through the take (about {abs(drift_pct):.0f}% slower by the end) - "
                          "keep the energy in the hands and feet to the last bar.")
    elif jitter_pct > 8.0:
        lines["pulse"] = "The space between hits is uneven - some beats rush or drag."
    else:
        lines["pulse"] = "The drum pulse holds steady from start to finish."
    findings.append(lines["pulse"])
    scores["pulse"] = _clamp_score(92 - jitter_pct * 2.0 - abs(drift_pct) * 3.0)

    # Groove against the beat grid at the recording's tempo (eighth notes), when the tempo fits.
    if bpm:
        step = 60.0 / float(bpm) / 2.0
        unit = float(np.median(ioi)) if ioi.size else 0.0
        ratio = unit / step if step else 0.0
        fits = any(abs(ratio - r) / r <= 0.08 for r in (0.5, 1.0, 2.0, 3.0, 4.0)) if ratio else False
        if fits:
            from multitrack_stem_ensemble import _fit_phase

            phase = _fit_phase(song_on, step)
            dev = np.abs(((song_on - phase + step / 2) % step) - step / 2)
            dev_ms = float(np.median(dev) * 1000.0)
            measures["grid_dev_ms"] = round(dev_ms, 1)
            if dev_ms <= 15.0:
                lines["groove"] = f"Your hits sit tightly on the beat at {int(round(bpm))} BPM."
            elif dev_ms >= 30.0:
                lines["groove"] = (f"Your hits wander off the {int(round(bpm))} BPM beat (typically {dev_ms:.0f} ms "
                                   "away) - lock the hi-hat or ride to the click first.")
            else:
                lines["groove"] = f"Your hits are mostly on the beat at {int(round(bpm))} BPM, with some looseness."
            findings.append(lines["groove"])
            scores["groove"] = _clamp_score(95 - dev_ms)

    # Dynamics: the level of each hit.
    hop = HOP_SEC
    levels = []
    for t in on:
        a = int(t / hop)
        seg = env[a: a + int(0.03 / hop) + 1]
        if seg.size:
            levels.append(20.0 * np.log10(max(float(seg.max()), 1e-9)))
    if len(levels) >= 8:
        spread = float(np.percentile(levels, 90) - np.percentile(levels, 10))
        measures["hit_level_spread_db"] = round(spread, 1)
        if spread < 3.0:
            lines["dynamics"] = ("Every hit is at almost the same volume - add accents (for example on 2 and 4) "
                                 "to give the groove shape.")
        else:
            lines["dynamics"] = "Good contrast between accented and softer hits."
        findings.append(lines["dynamics"])

    # Fills: bars that are clearly busier than the groove around them.
    if bpm:
        bar_len = _beats_per_bar(meter) * 60.0 / float(bpm)
        placed = song_on[song_on >= 0]
        if bar_len > 0 and placed.size:
            bars = np.floor(placed / bar_len).astype(int)
            counts = np.bincount(bars)
            played = counts[counts > 0]
            if played.size >= 4:
                med = float(np.median(played))
                busy = [int(i) + 1 for i, c in enumerate(counts) if c >= max(med * 1.5, med + 2)]
                measures["busy_bars"] = busy[:12]
                if busy:
                    shown = ", ".join(str(b) for b in busy[:6])
                    if all(b % 4 == 0 for b in busy):
                        lines["fills"] = (f"Busier bars - likely fills - land at bar {shown}, at the ends of 4-bar "
                                          "phrases, which is where fills help most.")
                    else:
                        lines["fills"] = (f"Busier bars - likely fills - at bar {shown}; check each one sets up the "
                                          "next phrase rather than interrupting it.")
                else:
                    lines["fills"] = "No bar stands out as a fill - the groove stays even throughout."
                findings.append(lines["fills"])

    return {"findings": findings, "scores": scores, "measures": measures,
            "focus_notes": _drum_focus_notes(focuses, lines)}


# --------------------------------------------------------------------------- pitched / other instruments
def recording_coaching(
    result: Mapping[str, Any],
    sig: Mapping[str, Any],
    *,
    instrument: str,
    kind: str,
) -> dict[str, Any]:
    """Distil ``analyze_recording`` on one separate recording into short, instrument-appropriate lines."""
    features = result.get("features")

    def feat(name: str, default: Any = None) -> Any:
        if isinstance(features, Mapping):
            return features.get(name, default)
        return getattr(features, name, default)

    findings: list[str] = []
    scores: dict[str, int] = {}
    measures: dict[str, Any] = {}
    env = np.asarray(sig.get("env"), dtype=float)

    if kind == "lead":
        evidence = str(feat("pitch_evidence", "low") or "low")
        events = int(_num(feat("pitch_event_count", 0)))
        bias = _num(feat("pitch_sharp_bias", 0.0))
        wobble = feat("pitch_cents_std", None)
        tail = _num(feat("pitch_tail_drop_cents", 0.0))
        measures["clear_notes"] = events
        if evidence == "low":
            findings.append("Not enough clearly detected notes to judge tuning from this recording.")
        else:
            few = " (from only a few clear notes)" if evidence == "limited" else ""
            measures["tuning_offset_cents"] = round(bias, 0)
            if bias > 15:
                findings.append(f"Your notes sit sharp - about {bias:.0f} cents above the note on average{few}. "
                                "Aim slightly lower and relax into the pitch.")
            elif bias < -15:
                findings.append(f"Your notes sit flat - about {abs(bias):.0f} cents below the note on average{few}. "
                                "Keep the air fast and aim slightly higher.")
            else:
                findings.append(f"Your tuning is centred - notes sit close to the pitch{few}.")
            if wobble is not None:
                w = _num(wobble)
                measures["held_note_wobble_cents"] = round(w, 0)
                if w >= 52:
                    findings.append("Pitch wavers inside held notes - steady the air through each note.")
                elif w < 28:
                    findings.append("Held notes are steady in pitch - a sign of a stable tone.")
            if tail < -12:
                findings.append("Long notes sag flat at the end - keep the support going through the release.")
            if evidence == "high":
                score = (result.get("scores") or {}).get("pitch")
                if score is not None:
                    scores["pitch"] = int(score)
    elif kind == "bass":
        findings.append("Tuning is not judged for bass from this recording (low notes are not measured reliably).")
    elif kind == "chordal":
        findings.append(f"Tuning is not judged for {instrument} from this recording (chords are not measured "
                        "note by note).")
    else:
        findings.append(f"Tuning is not judged for {instrument} from this recording.")

    dyn, spread = _dynamics_line(env)
    if dyn:
        findings.append(dyn)
        measures["volume_range_db"] = round(_num(spread), 1)

    if kind == "lead":
        count, active, span = _phrases(env)
        measures["phrases"] = count
        breath = " and for breaths" if _family(instrument) in _WIND_FAMILIES else ""
        if span >= 8.0 and active >= 0.92:
            findings.append(f"You play almost without a break - leave space between phrases{breath}.")
        elif count >= 2:
            findings.append(f"You shape the line in {count} phrases with space between them.")

    tip = ""
    tech = (result.get("categories") or {}).get("technique") if isinstance(result.get("categories"), Mapping) else None
    if isinstance(tech, Mapping):
        tips = [str(t).strip() for t in (tech.get("tips") or []) if str(t).strip()]
        tip = tips[0] if tips else ""

    focus_notes: list[dict[str, str]] = []
    for block in result.get("practice_focus_analysis") or []:
        if not isinstance(block, Mapping):
            continue
        focus = str(block.get("focus") or "").strip()
        if not focus:
            continue
        went = str(block.get("went_well") or "").strip()
        improve = str(block.get("improve_to") or "").strip()
        note = " ".join(x for x in (went, improve) if x) or str(block.get("assessment") or "").strip()
        focus_notes.append({"focus": focus, "note": note, "drill": str(block.get("drill") or "").strip()})

    return {"findings": findings, "scores": scores, "measures": measures, "focus_notes": focus_notes, "tip": tip}


# --------------------------------------------------------------------------- one stem / all stems
def analyze_one_stem(
    layer: Mapping[str, Any],
    sig: Mapping[str, Any],
    ctx: Mapping[str, Any],
    *,
    bpm: float | None,
    meter: str,
    analyze_fn: Callable[[bytes, str, dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    instrument = str(layer.get("instrument") or layer.get("slot") or "")
    kind = instrument_kind(instrument)
    focuses = focuses_for_instrument(ctx, instrument)
    entry: dict[str, Any] = {
        "slot": str(layer.get("slot") or ""),
        "name": str(layer.get("name") or instrument),
        "instrument": instrument,
        "kind": kind,
        "status": "analysed",
        "focuses": list(focuses),
        "bleed_note": bleed_note(layer.get("monitor_count")),
        "placement": str(layer.get("placement_mode") or ""),
    }
    if kind == "drums":
        entry.update(drum_coaching(sig, bpm=bpm, meter=meter, focuses=focuses))
        entry["tip"] = ""
        return entry
    if analyze_fn is None:
        from recording_analysis import analyze_recording as analyze_fn  # type: ignore[no-redef]
    result = analyze_fn(bytes(layer.get("audio_bytes") or b""), str(layer.get("filename") or "take.wav"),
                        stem_ctx(ctx, instrument, focuses))
    if not isinstance(result, Mapping) or not result.get("ok"):
        entry.update(status="unavailable", note=(
            "Could not be analysed from the separate recording; feedback for it comes from the finished mix only."),
            findings=[], scores={}, measures={}, focus_notes=[], tip="")
        return entry
    entry.update(recording_coaching(result, sig, instrument=instrument, kind=kind))
    return entry


def _jsonable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return [_jsonable(v) for v in value.tolist()]
    return value


def _resolve_bpm(resolved: Mapping[str, Any], session_state: Mapping[str, Any], ctx: Mapping[str, Any],
                 mix_result: Mapping[str, Any] | None) -> float | None:
    candidates: list[Any] = [resolved.get("bpm")]
    ident = session_state.get(_HANDOFF_IDENTITY_KEY)
    if isinstance(ident, Mapping):
        candidates.append(ident.get("bpm"))
    candidates += [ctx.get("reference_bpm"), ctx.get("practice_bpm"), (mix_result or {}).get("tempo")]
    for c in candidates:
        v = _num(c, 0.0)
        if 30.0 <= v <= 320.0:
            return v
    return None


def analyze_session_stems(
    session_state: Mapping[str, Any],
    ctx: Mapping[str, Any],
    *,
    export_id: str,
    mix_result: Mapping[str, Any] | None = None,
    analyze_fn: Callable[[bytes, str, dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """The ``stem_analysis`` block: per-instrument results plus the band together, or one honest reason."""
    resolved = resolve_session_stems(session_state, export_id=export_id)
    if not resolved.get("available"):
        return {"available": False, "reason": str(resolved.get("reason") or ""), "instruments": [], "ensemble": {}}

    bpm = _resolve_bpm(resolved, session_state, ctx, mix_result)
    meter = str(resolved.get("meter") or ctx.get("time_signature") or "4/4")
    instruments: list[dict[str, Any]] = []
    signals: list[dict[str, Any]] = []
    for layer in resolved.get("layers") or []:
        base = {"slot": str(layer.get("slot") or ""), "name": str(layer.get("name") or ""),
                "instrument": str(layer.get("instrument") or "")}
        status = layer.get("status")
        if status == STATUS_EXCLUDED:
            why = str(layer.get("excluded_reason") or "left out")
            instruments.append({**base, "status": "excluded",
                                "note": f"Not in your finished mix ({why}), so it was not analysed."})
            continue
        if status != STATUS_OK:
            instruments.append({**base, "status": "unavailable", "note": LAYER_UNAVAILABLE_LINE})
            continue
        try:
            sig = stem_signal(layer)
            signals.append(sig)
            instruments.append(analyze_one_stem(layer, sig, ctx, bpm=bpm, meter=meter, analyze_fn=analyze_fn))
        except Exception:
            instruments.append({**base, "status": "unavailable", "note": (
                "Could not be analysed from the separate recording; feedback for it comes from the finished mix "
                "only.")})

    if len(signals) >= 2:
        ens = ensemble_measures(signals, bpm=bpm)
        ensemble = {
            "findings": list(ens["findings"]),
            "shared_pulse": {"reference": ens["shared_pulse"]["reference"], "parts": ens["shared_pulse"]["parts"]},
            "balance_db": dict(ens["balance"]["levels_db"]),
            "overlap": list(ens["space"]["pairs"]),
            "dynamic_shape_db": list(ens["dynamic_shape"].get("quarters_db") or []),
        }
    else:
        ensemble = {"findings": ["Only one instrument could be read from its separate recording, so shared timing, "
                                 "balance and space are not measured this time."]}

    return _jsonable({
        "available": True,
        "reason": "",
        "source": "separate_recordings",
        "bpm": bpm,
        "meter": meter,
        "include_backing": bool(resolved.get("include_backing")),
        "instruments": instruments,
        "ensemble": ensemble,
    })


def attach_stem_analysis(
    result: dict[str, Any],
    session_state: Mapping[str, Any],
    ctx: Mapping[str, Any],
    *,
    analyze_fn: Callable[[bytes, str, dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Add ``stem_analysis`` to a finished-mix result. The mix analysis itself is left as it was."""
    out = dict(result or {})
    try:
        export_id = str(session_state.get(_HANDOFF_ID_KEY) or "").strip()
        out["stem_analysis"] = analyze_session_stems(
            session_state, ctx, export_id=export_id, mix_result=result, analyze_fn=analyze_fn
        )
    except Exception:
        from multitrack_stem_manifest import REASON_NOT_LOADED

        out["stem_analysis"] = {"available": False, "reason": REASON_NOT_LOADED, "instruments": [], "ensemble": {}}
    # The finished-mix summary says it cannot tell the instruments apart ("no isolated stems"). True of the
    # mix; when the separate recordings were analysed too, say where the per-instrument coaching is instead.
    if (out.get("stem_analysis") or {}).get("available"):
        summary = str(out.get("coach_summary") or "")
        out["coach_summary"] = summary.replace(
            "(no isolated stems).",
            "(this summary is about the finished mix; each instrument is coached from its own recording "
            "in \u201cIndividual instruments\u201d).",
        )
    return out


__all__ = [
    "BLEED_NOTE_GENERAL",
    "SECTION_BAND_TITLE",
    "SECTION_INDIVIDUAL_TITLE",
    "analyze_one_stem",
    "analyze_session_stems",
    "attach_stem_analysis",
    "bleed_note",
    "drum_coaching",
    "focuses_for_instrument",
    "recording_coaching",
    "stem_ctx",
]
