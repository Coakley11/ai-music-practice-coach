"""Lossless, JSON-only musical-idea handoffs. Never changes the active song.

An immutable source payload is separate from derived music and hard rules. A
rhythm, concept or objective can be an idea without containing any pitches.
"""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import asdict, dataclass, field, is_dataclass
from typing import Any, Mapping

IDEA_VERSION = 1
MAX_IDEA_BYTES = 262144


@dataclass(frozen=True)
class MusicalIdea:
    source: str
    title: str
    original: dict[str, Any]
    key: str = ""
    instrument: str = ""
    song_identity: str = ""
    objective: str = ""
    constraints: dict[str, Any] = field(default_factory=dict)
    notation: dict[str, Any] = field(default_factory=dict)
    version: int = IDEA_VERSION

    @property
    def idea_id(self) -> str:
        return hashlib.sha256(json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]

    def to_dict(self) -> dict[str, Any]:
        return copy.deepcopy(self.__dict__)

    @classmethod
    def from_dict(cls, raw: Any) -> "MusicalIdea":
        if not isinstance(raw, Mapping) or raw.get("version", 1) != IDEA_VERSION:
            raise ValueError("This idea uses an unsupported format.")
        if not isinstance(raw.get("original"), dict) or not isinstance(raw.get("constraints", {}), dict) or not isinstance(raw.get("notation", {}), dict):
            raise ValueError("The source example or its constraints could not be read.")
        if not all(isinstance(raw.get(k, ""), str) for k in ("source", "title", "key", "instrument", "song_identity", "objective")):
            raise ValueError("The idea's source metadata could not be read.")
        if not raw.get("source") or not raw.get("title"):
            raise ValueError("An idea needs a source and a title.")
        encoded = json.dumps(dict(raw), allow_nan=False)
        if len(encoded.encode()) > MAX_IDEA_BYTES:
            raise ValueError("This source example is too large to transfer.")
        return cls(**{k: copy.deepcopy(v) for k, v in raw.items() if k in cls.__dataclass_fields__})


def capture_idea(source: str, original: Any, *, title: str, key: str = "",
                 instrument: str = "", song_identity: str = "", objective: str = "",
                 constraints: dict[str, Any] | None = None) -> MusicalIdea:
    # Single-chord Missions pass their real MissionExample dataclass; span
    # Missions and Motifs already pass dictionaries. Preserve the whole selected
    # example as a JSON snapshot rather than passing a live object or just notes.
    payload = asdict(original) if is_dataclass(original) and not isinstance(original, type) else original
    if isinstance(payload, Mapping):
        payload = copy.deepcopy(dict(payload))
    return MusicalIdea.from_dict(dict(source=source, original=payload or {}, title=title, key=key,
                                     instrument=instrument, song_identity=song_identity, objective=objective,
                                     constraints=constraints or {}, version=IDEA_VERSION))


def identity_features(idea: MusicalIdea) -> dict[str, Any]:
    motif = idea.original.get("motif", idea.original)
    pitches = [int(n) for n in motif.get("midi", [])]
    rhythm = motif.get("rhythm_events") or []
    return {
        "intervals": [b - a for a, b in zip(pitches, pitches[1:])],
        "contour": [(b > a) - (b < a) for a, b in zip(pitches, pitches[1:])],
        "rhythm": copy.deepcopy(rhythm),
        "articulation": copy.deepcopy(motif.get("articulation", [])),
        "objective": idea.objective,
        "hard_constraints": copy.deepcopy(idea.constraints),
    }


def request_idea_coaching(session: Any, idea: MusicalIdea) -> None:
    """Persist under the existing coaching record, then use the existing tab owner."""
    from song_coach_state import CoachState, SONG_COACH_STATE_KEY, commit
    state = CoachState.from_dict(session.get(SONG_COACH_STATE_KEY))
    if state is None:
        from song_coach_context import global_song_identity, source_owner
        owner = source_owner(session)
        state = CoachState(identity=global_song_identity(session, owner))
    if not state.identity:
        raise ValueError("Choose an active song before sending this idea to coaching.")
    from dataclasses import replace
    commit(session, replace(state, idea=idea.to_dict(), development={}), interaction="import_idea")
    from studio_page_state import request_song_aware_coaching
    request_song_aware_coaching(session, reason="import_idea")
    session["song_coach_development_open"] = True
    session["song_coach_lesson_mode"] = "Develop an idea through the song"


def mission_constraints(objective: str, *, mission_id: str = "") -> dict[str, Any]:
    """Explicit supported rules; unknown Mission rules are retained and refused.

    The legacy validator's default is permissive, so it must not be interpreted
    as proof that an arbitrary new Mission is enforced across an entire song.
    """
    low = objective.lower().replace("_", " ")
    if low.strip() == "resolve every phrase on beat 1":
        return {"resolve_phrase_beat_one": True}
    if low.strip() == "improvise using a pentatonic scale that fits the chord":
        return {"pentatonic_per_chord": True}
    if mission_id == "one_common_scale":
        return {"one_common_scale":True,"target_each_change":True}
    if mission_id == "syncopated_phrase":
        return {"rhythm_focus":True,"target_each_change":True,"require_syncopation":True}
    if mission_id in {"guide_tone_voice_leading", "resolve_to_third"}:
        # These span briefs require more than the corresponding single-chord
        # label: specific change resolutions or a recurring syncopated cell.
        return {"mission_objective": objective, "span_objective": mission_id}
    if low.strip() == "focus on rhythm over note choice":
        return {"rhythm_focus": True, "target_each_change": True}
    if low.strip() == "use only 5 notes in one register":
        return {"five_notes_one_register": True}
    if low.strip() == "create a phrase using a syncopated rhythm":
        return {"require_syncopation": True}
    if low.strip() == "resolve convincingly to the chord's 3rd":
        return {"resolve_to_third": True}
    if low.strip() == "approach a chord tone chromatically":
        return {"require_chromatic_approach": True}
    if low.strip() == "enclose a target chord tone before resolving":
        return {"require_enclosure": True}
    if "quarter" in low and "only" in low:
        return {"quarter_notes_only": True}
    if "chord tone" in low and ("only" in low or "each chord" in low):
        return {"chord_tones_only": True}
    if "guide tone" in low:
        return {"guide_tones_only": True, **({"max_leap": 2, "target_each_change": True} if "voice" in low else {})}
    if "common tone" in low or "nearest" in low:
        return {"nearest_common": True, "target_each_change": True}
    if "target each" in low and "change" in low:
        return {"target_each_change": True}
    if "voice lead" in low or "smooth" in low:
        return {"max_leap": 5}
    if "silence" in low or "rest" in low:
        if "every" in low:
            if "2 bars" in low or "two bars" in low:
                return {"rest_every_bars": 2}
            return {"mission_objective": objective}  # periodic rests need a song-wide validator
        return {"require_rests": True}
    return {"mission_objective": objective}


def source_mission_constraints(objective, original):
    payload=asdict(original) if is_dataclass(original) else original
    payload=payload if isinstance(payload,Mapping) else {}
    rules=mission_constraints(objective,mission_id=str(payload.get("mission_id") or ""))
    variant=str(payload.get("variant") or payload.get("difficulty") or "normal").lower()
    if variant not in {"normal","new"}:
        rules["mission_variant"]=variant
    return rules


def render_send_button(st: Any, session: Any, original: Any, *, source: str,
                       title: str, key: str, instrument: str, widget_key: str,
                       objective: str = "", notation_abc: str = "") -> None:
    """Transfer the selected example itself, not a regenerated approximation."""
    if not original or not str(notation_abc or "").strip():
        return
    # Freeze exactly the example associated with the displayed score. Concepts
    # without playable material cannot enter through the notation transfer UI.
    from song_coach_development import source_events
    try:
        probe=capture_idea(source,original,title=title,key=key,instrument=instrument)
        if not any(not e.is_rest for e in source_events(probe,4)):
            return
    except (ValueError,KeyError,TypeError):
        return
    original=copy.deepcopy(original)
    def send() -> None:
        try:
            from song_coach_context import global_song_identity, source_owner
            identity = global_song_identity(session, source_owner(session))
            if not identity:
                raise ValueError("Choose an active song before sending this idea.")
            idea = capture_idea(source, original, title=title, key=key, instrument=instrument,
                                song_identity=identity, objective=objective,
                                constraints=source_mission_constraints(objective,original) if source == "mission" else {})
            from dataclasses import replace
            idea=replace(idea,notation={"abc":notation_abc,"concert_key":key,"instrument":instrument})
            request_idea_coaching(session, idea)
        except ValueError as exc:
            session["_song_coach_import_error"] = str(exc)
    # Navigation is a callback, before the outer tab radio is instantiated on
    # the next run. An inline assignment after that radio would be illegal.
    from studio_page_state import CREATIVE_TOOL_ICONS
    st.button("Send to Song-Aware Coaching", icon=CREATIVE_TOOL_ICONS["Song-Aware Coaching"], key=widget_key, width="content", on_click=send)
    if session.get("_song_coach_import_error"):
        st.warning(session.pop("_song_coach_import_error"))


def motif_notation_receipt(original,session,*,key,instrument,level):
    """A generated score's material/settings identity; never a tempo authority."""
    watched=('focus','improv_motif_pattern_type_widget','improv_motif_pattern_dir_widget',
             'improv_motif_pattern_length','_pending_motif_dir','style')
    payload={'original':original,'key':key,'instrument':instrument,'level':level,
             'settings':{k:session.get(k) for k in watched}}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,default=str).encode()).hexdigest()
