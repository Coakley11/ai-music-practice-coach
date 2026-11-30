"""Pre-widget Style Jam / Generator generation consumers."""

from __future__ import annotations

import uuid
from typing import Any, Literal

PENDING_GENERATED_PROGRESSION_KEY = "_music_pending_generated_progression"
PENDING_GENERATED_PROGRESSION_DIAG_KEY = "_music_pending_generated_progression_diag"
STYLE_JAM_GENERATED_SETTINGS_KEY = "improv_style_generated_settings"

GeneratedOwner = Literal["style_jam", "jam_session_generator"]


# Each jam's Concert Key control (the other settings: jam_control_ownership.CONTROL_KEYS).
def snapshot_generation_form(session: dict[str, Any], owner: str) -> dict[str, Any]:
    """The jam's settings exactly as its form shows them, read in the Generate button's own callback (the widget
    values are the browser's there). This -- not a pending hydrate, a staging copy or an older record -- is what the
    press generates (user, 2026-11-27: Latin / C major / Bright / Heavy generated as "in D major ... Mellow").

    The form has its own controls (jam_generation_form, user 2026-11-28 "Freeze all"): they define the next jam."""
    try:
        from jam_generation_form import generation_form_values

        form = dict(generation_form_values(session, owner))
    except Exception:
        form = {}
    return {k: v for k, v in form.items() if v not in (None, "", 0)}


def queue_generated_progression_intent(
    session: dict[str, Any],
    *,
    owner: GeneratedOwner,
    request_token: str | None = None,
    form: dict[str, Any] | None = None,
) -> None:
    session[PENDING_GENERATED_PROGRESSION_KEY] = {
        "owner": owner,
        "request_token": request_token or str(uuid.uuid4()),
        "form": dict(form or {}),
    }


def _settle_pending_jam_key(session: dict[str, Any], pending_key: str, generated: str) -> None:
    """A Concert Key queued before this press must not re-key the jam just generated on a later run."""
    if session.get(pending_key) is not None and str(session.get(pending_key) or "").strip() != generated:
        session[pending_key] = generated


def peek_pending_generated_progression(session: dict[str, Any]) -> dict[str, Any] | None:
    raw = session.get(PENDING_GENERATED_PROGRESSION_KEY)
    return dict(raw) if isinstance(raw, dict) else None


def _adopt(session: dict[str, Any], owner: str, values: dict[str, Any]) -> None:
    """The new jam's own keys describe it (the form's controls are the next jam's and already show these)."""
    try:
        from jam_generation_form import adopt_generated_settings

        adopt_generated_settings(session, owner, values)
    except ImportError:
        pass


def consume_pending_generated_progression(session: dict[str, Any], *, st: Any | None = None) -> str:
    pending = peek_pending_generated_progression(session)
    if not pending:
        return "idle"
    owner = str(pending.get("owner") or "").strip()
    token = str(pending.get("request_token") or "")
    form = dict(pending.get("form") or {}) if isinstance(pending.get("form"), dict) else {}
    session.pop(PENDING_GENERATED_PROGRESSION_KEY, None)
    try:
        if owner == "style_jam":
            from improvisation_intelligence import generate_style_progression
            from music_workflow_generated_session import (
                commit_style_jam_generation,
                finalize_generated_style_jam_key_seal,
                resolve_generated_concert_key_for_owner,
            )

            style = str(form.get("style") or session.get("improv_style") or "Jazz Swing")
            k = str(form.get("key") or "") or resolve_generated_concert_key_for_owner(session, "style_jam")
            sj_level = str(form.get("level") or session.get("improv_difficulty") or "Intermediate")
            sj_mood = str(form.get("mood") or session.get("improv_mood") or "")
            sj_intensity = str(form.get("intensity") or session.get("improv_groove") or "")
            sj_bpm = int(form.get("bpm") or session.get("improv_style_bpm") or 0)
            # Horn section: On only where the style takes horns and both recorded horns can play (else Off).
            try:
                from backing_catalog_horns import style_jam_ensemble

                sj_horns = "On" if style_jam_ensemble(form.get("horns") or session.get("improv_style_horns"), style) else "Off"
            except ImportError:
                sj_horns = "Off"
            # The new jam's own keys describe it from here on (its record is written from them below).
            _adopt(session, "style_jam", {"style": style, "key": k, "level": sj_level, "mood": sj_mood,
                                          "intensity": sj_intensity, "bpm": sj_bpm, "horns": sj_horns})
            sections = generate_style_progression(
                style=style,
                key_center=k,
                difficulty=sj_level,
                mood=sj_mood or "Mellow",
            )
            session["improv_generated_sections"] = sections
            commit_style_jam_generation(
                session,
                key_center=k,
                style=style,
                section_map=dict(sections or {}),
                mood=sj_mood,
                groove=sj_intensity,
                tempo_bpm=sj_bpm,
                new_session=True,
            )
            # What this press generated, for the result heading (a later form change must not relabel it).
            session[STYLE_JAM_GENERATED_SETTINGS_KEY] = {
                "style": style, "key": k, "level": sj_level, "mood": sj_mood, "intensity": sj_intensity,
                "bpm": sj_bpm, "horns": sj_horns, "token": token,
            }
            _adopt(session, "style_jam", {"style": style, "key": k, "level": sj_level, "mood": sj_mood,
                                          "intensity": sj_intensity, "bpm": sj_bpm, "horns": sj_horns})
            try:
                from creative_key_sync import PENDING_IMPROV_STYLE_KEY as _psk
            except ImportError:
                _psk = "_pending_improv_style_key"
            _settle_pending_jam_key(session, _psk, k)
            try:
                from generated_workflow_artifact import commit_generated_artifact_revision

                commit_generated_artifact_revision(session, owner="style_jam", generation_request_token=token)
            except ImportError:
                pass
            try:
                from creative_key_sync import apply_creative_concert_key

                finalize_generated_style_jam_key_seal(session, k)
                apply_creative_concert_key(session, k, st_like=st)
            except ImportError:
                pass
        elif owner == "jam_session_generator":
            from improvisation_intelligence import generate_jam_session
            from music_workflow_generated_session import (
                commit_jam_session_generation,
                finalize_generated_jam_session_key_seal,
                resolve_generated_concert_key_for_owner,
            )

            ensemble = str(
                form.get("ensemble") or session.get("improv_ensemble") or session.get("improv_jam_ensemble")
                or "Jazz trio"
            )
            style = str(form.get("style") or session.get("improv_jam_style") or "Jazz Swing")
            try:
                from jam_generator_live_runtime_trace import record_jam_pre_generate_trace

                record_jam_pre_generate_trace(session, token=token)
            except ImportError:
                pass
            key_c = str(form.get("key") or "") or resolve_generated_concert_key_for_owner(
                session, "jam_session_generator"
            )
            jam_mood = str(form.get("mood") or session.get("improv_jam_mood") or "Mellow")
            requested_tempo = int(form.get("bpm") or session.get("improv_jam_bpm") or 110)
            jam_level = str(form.get("level") or session.get("improv_jam_difficulty") or "Intermediate")
            jam_intensity = str(form.get("intensity") or session.get("improv_jam_intensity") or "")
            _gen_values = {
                "style": style, "key": key_c, "level": jam_level, "bpm": requested_tempo, "mood": jam_mood,
                "intensity": jam_intensity, "ensemble": ensemble,
            }
            # The new jam's own keys describe it from here on (its record is written from them below).
            _adopt(session, "jam_session_generator", _gen_values)
            jam = generate_jam_session(
                ensemble=ensemble,
                style=style,
                key_center=key_c,
                tempo=requested_tempo,
                mood=jam_mood,
                # The Generator's own Difficulty, as Style Jam passes its own.
                difficulty=jam_level,
            )
            if isinstance(jam, dict):
                jam["bpm"] = requested_tempo
                # The choices themselves, beside the generated description: Atmosphere and Groove intensity are
                # two different settings and the result names both.
                jam["mood"], jam["intensity"], jam["difficulty"] = jam_mood, jam_intensity, jam_level
            try:
                from session_widget_safe import PENDING_IMPROV_JAM_KEY as _pjk
            except ImportError:
                _pjk = "_pending_improv_jam_key"
            _settle_pending_jam_key(session, _pjk, key_c)
            session["improv_jam_session"] = jam
            session["improv_jam_bpm"] = requested_tempo
            commit_jam_session_generation(
                session,
                jam if isinstance(jam, dict) else {},
                key_center=key_c,
                style=style,
                new_session=True,
            )
            _adopt(session, "jam_session_generator", _gen_values)
            try:
                from generated_workflow_artifact import commit_generated_artifact_revision

                commit_generated_artifact_revision(session, owner="jam_session_generator", generation_request_token=token)
            except ImportError:
                pass
            try:
                from creative_key_sync import apply_creative_concert_key

                finalize_generated_jam_session_key_seal(session, key_c)
                apply_creative_concert_key(session, key_c, st_like=st)
            except ImportError:
                pass
            try:
                from improv_jam_session_projection import sync_improv_jam_session_from_active_blob

                sync_improv_jam_session_from_active_blob(
                    session, writer="post_generate_consume", phase="jam_session_generator"
                )
            except ImportError:
                pass
            _jam_now = session.get("improv_jam_session")
            if isinstance(_jam_now, dict):
                # The projection rebuilds the record from the active blob; this press's own settings stay on it.
                _jam_now.update({
                    "ensemble": ensemble, "style": style, "bpm": requested_tempo, "mood": jam_mood,
                    "intensity": jam_intensity, "difficulty": jam_level, "generation_token": token,
                })
                if str(_jam_now.get("key") or "").strip() != str(key_c).strip():
                    session[PENDING_GENERATED_PROGRESSION_DIAG_KEY + "_key_mismatch"] = {
                        "generated": key_c, "record": _jam_now.get("key"), "token": token,
                    }
            try:
                from creative_session_state import sync_creative_session_from_session

                sync_creative_session_from_session(session)
            except ImportError:
                pass
            try:
                from jam_generator_live_runtime_trace import record_jam_post_generate_trace

                record_jam_post_generate_trace(session, key_c=key_c, owner=owner, token=token)
            except ImportError:
                pass
        else:
            session[PENDING_GENERATED_PROGRESSION_DIAG_KEY] = {"status": "unknown_owner", "owner": owner}
            return "unknown_owner"
    except Exception as exc:
        session[PENDING_GENERATED_PROGRESSION_DIAG_KEY] = {"status": "fail", "owner": owner, "error": str(exc)}
        return f"fail:{exc}"
    session[PENDING_GENERATED_PROGRESSION_DIAG_KEY] = {"status": "done", "owner": owner, "token": token}
    return "done"


__all__ = [
    "STYLE_JAM_GENERATED_SETTINGS_KEY",
    "snapshot_generation_form",
    "PENDING_GENERATED_PROGRESSION_DIAG_KEY",
    "PENDING_GENERATED_PROGRESSION_KEY",
    "consume_pending_generated_progression",
    "peek_pending_generated_progression",
    "queue_generated_progression_intent",
]
