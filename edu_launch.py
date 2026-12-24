"""Assignment launch links — the student's own workspace, never the teacher's.

Why this module exists rather than a direct call to ``suite_deep_links.build_music_continue_url``:
that builder always writes a ``suite_workspace`` parameter, twice (once into the query string and
once through ``append_suite_workspace_param``), taken from the payload or from the *calling* session.
That is right for a Continue card, which a person builds for themselves. It is wrong for an
assignment, which a teacher builds for somebody else: storing the teacher's workspace in an
assignment, and then handing that link to a student, is a cross-account vector. The access policy
would refuse the foreign key today, but the correct fix is for the link never to carry one.

So:

* what an assignment STORES is a workspace-free launch payload (:func:`sanitize_launch_payload`);
* the workspace is resolved at launch time, on the student's own session, and is the student's own;
* a payload that still carries a workspace, or a launch asked for with somebody else's workspace, is
  refused — it returns no URL rather than a wrong one.

Nothing here reads or writes the database; it only shapes payloads and URLs.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote, urlencode

#: Keys that must never survive into a stored assignment payload.
WORKSPACE_KEYS: tuple[str, ...] = ("workspace_id", "suite_workspace", "workspace")

#: Query parameters an assignment link may never carry, whatever the payload says.
FORBIDDEN_PARAMS: frozenset[str] = frozenset({"suite_workspace", "suite_sid"})

#: Activity kinds P1 can launch. Deliberately only those with an addressable object today; see the
#: plan's §1.5 inventory. Warmups/technique are absent because the app has no exercise object yet.
LAUNCHABLE_ACTIVITY_KINDS: tuple[str, ...] = (
    "song_practice",
    "song_section",
    "song_coaching",
    "key_cycling",
    "practice_melody",
    "lead_sheet",
    "backing_track",
    "custom_progression",
)

#: Studio page each launchable kind opens on.
_ACTIVITY_PAGE: dict[str, str] = {
    "song_practice": "practice",
    "song_section": "practice",
    "song_coaching": "practice",
    "key_cycling": "backing",
    "practice_melody": "practice",
    "lead_sheet": "practice",
    "backing_track": "backing",
    "custom_progression": "custom",
}


class LaunchRefused(ValueError):
    """Raised when a launch would be wrong rather than merely empty."""


def sanitize_launch_payload(payload: Any) -> dict[str, Any]:
    """The payload as it may be STORED on an assignment step: no workspace, no session identity.

    Accepts anything; returns a plain dict. Unknown keys are preserved (the resume envelope grows),
    but every workspace-bearing key is dropped, at the top level and one level down, because the
    envelope nests its own sub-dicts.
    """
    if not isinstance(payload, dict):
        return {}
    out: dict[str, Any] = {}
    for key, value in payload.items():
        if str(key) in WORKSPACE_KEYS:
            continue
        if isinstance(value, dict):
            out[str(key)] = {k: v for k, v in value.items() if str(k) not in WORKSPACE_KEYS}
        else:
            out[str(key)] = value
    return out


def payload_is_workspace_free(payload: Any) -> bool:
    """True when nothing in the payload names a workspace. Checked before a URL is ever built."""
    if not isinstance(payload, dict):
        return True
    for key, value in payload.items():
        if str(key) in WORKSPACE_KEYS and str(value or "").strip():
            return False
        if isinstance(value, dict):
            for k, v in value.items():
                if str(k) in WORKSPACE_KEYS and str(v or "").strip():
                    return False
    return True


def _registry_kind(activity_kind: str):
    """The registry entry for a kind, or None. The registry is the single source of truth now;
    _ACTIVITY_PAGE survives only so assignments stored before it existed still launch."""
    try:
        import edu_activity_registry as registry

        return registry.BY_KEY.get(str(activity_kind or "").strip().lower())
    except Exception:
        return None


def activity_page(activity_kind: str) -> str:
    """Studio page for an activity kind; empty string when the kind is not launchable."""
    activity = _registry_kind(activity_kind)
    if activity is not None:
        return activity.studio_page
    return _ACTIVITY_PAGE.get(str(activity_kind or "").strip().lower(), "")


def is_launchable(activity_kind: str) -> bool:
    kind = str(activity_kind or "").strip().lower()
    return kind in LAUNCHABLE_ACTIVITY_KINDS or _registry_kind(kind) is not None


def _scalar_params(settings: dict[str, Any]) -> dict[str, str]:
    """Teacher-prescribed settings as the deep-link scalars the app already understands.

    Only known parameters are emitted. An unrecognised setting is dropped rather than passed
    through, so a malformed assignment cannot inject arbitrary query parameters.
    """
    # The registry names a teacher-facing setting once ("key", "tempo_bpm", "section"); the app's
    # deep link has always used its own names. Translating here keeps both vocabularies intact and
    # means a registry field cannot be silently dropped on the way to a launch -- which it was,
    # until a launch built from registry field names came back without the key or the tempo.
    settings = dict(settings or {})
    for registry_name, legacy_name in (
        ("key", "display_key"),
        ("tempo_bpm", "bpm"),
        ("section", "section_focus"),
        ("feel", "groove"),
    ):
        if settings.get(registry_name) is not None and settings.get(legacy_name) is None:
            settings[legacy_name] = settings[registry_name]

    mapping: tuple[tuple[str, str], ...] = (
        ("pick_key", "suite_pick_key"),
        ("song", "suite_song"),
        ("display_key", "suite_display_key"),
        ("instrument", "suite_instrument"),
        ("section_focus", "suite_section_focus"),
        ("bpm", "suite_bpm"),
        ("backing_scope", "suite_backing_scope"),
        ("backing_sections", "suite_backing_sections"),
        ("groove", "suite_groove"),
        ("mood", "suite_mood"),
        ("intensity", "suite_intensity"),
        ("creative_mode", "suite_creative_mode"),
    )
    out: dict[str, str] = {}
    for src, param in mapping:
        raw = settings.get(src)
        if raw is None:
            continue
        text = str(raw).strip()
        if text:
            out[param] = text
    return out


def build_assignment_launch_url(
    *,
    activity_kind: str,
    launch_payload: dict[str, Any] | None = None,
    settings: dict[str, Any] | None = None,
    student_workspace_id: str,
    expected_workspace_id: str = "",
    assignment_id: str = "",
    step_id: str = "",
    base_url: str = "",
    params_only: bool = False,
) -> Any:
    """Build the URL that opens an assigned exercise with the teacher's prescribed settings.

    ``student_workspace_id`` is the workspace resolved from the STUDENT's own signed-in session.
    ``expected_workspace_id``, when given, is what the caller believes that session owns; a mismatch
    refuses the launch instead of guessing. Returns "" when the activity kind is not launchable.

    Raises :class:`LaunchRefused` when a launch would be actively wrong: a stored payload that still
    names a workspace, or a workspace that is not the student's own.
    """
    kind = str(activity_kind or "").strip().lower()
    if not is_launchable(kind):
        return {} if params_only else ""

    payload = dict(launch_payload or {})
    if not payload_is_workspace_free(payload):
        raise LaunchRefused(
            "stored assignment payload names a workspace; it must be sanitized before storage"
        )

    workspace = str(student_workspace_id or "").strip().lower()
    if not workspace:
        raise LaunchRefused("no student workspace resolved; refusing to build a launch URL")
    expected = str(expected_workspace_id or "").strip().lower()
    if expected and expected != workspace:
        raise LaunchRefused("workspace mismatch; refusing to launch into another account's workspace")

    page = activity_page(kind)
    params: dict[str, str] = {"suite_entry_mode": "assignment", "suite_page": page}
    params.update(_scalar_params(dict(settings or {})))

    if assignment_id:
        params["edu_assignment"] = str(assignment_id)
    if step_id:
        params["edu_step"] = str(step_id)

    encoded = _encode_payload(payload)
    if encoded:
        params["suite_resume_payload"] = encoded
        params["suite_resume_kind"] = _resume_kind_for(kind)

    for forbidden in FORBIDDEN_PARAMS:
        params.pop(forbidden, None)

    if params_only:
        return params

    base = (base_url or _default_base_url()).strip().rstrip("/")
    if not base:
        return ""
    return f"{base}/?{urlencode(params, quote_via=quote)}"


def build_launch_params(**kwargs: Any) -> dict[str, str]:
    """The deep-link parameters for an assigned activity, without assembling a URL.

    The in-app launcher applies exactly these, so the settings a student gets from a button inside
    the app and from an emailed link cannot drift apart. It also means the in-app path never
    serialises an identity or a workspace: there is no URL to put one in, and FORBIDDEN_PARAMS is
    stripped here either way.
    """
    result = build_assignment_launch_url(params_only=True, **kwargs)
    return result if isinstance(result, dict) else {}


def _resume_kind_for(activity_kind: str) -> str:
    """Map an activity kind onto the app's existing resume kinds (music_resume_payload)."""
    activity = _registry_kind(activity_kind)
    if activity is not None:
        return activity.resume_kind
    if activity_kind in ("key_cycling", "backing_track"):
        return "backing"
    if activity_kind == "custom_progression":
        return "creative"
    return "practice"


def _encode_payload(payload: dict[str, Any]) -> str:
    if not payload:
        return ""
    try:
        from music_resume_payload import encode_payload_b64

        return str(encode_payload_b64(payload) or "")
    except Exception:
        return ""


def _default_base_url() -> str:
    try:
        from suite_deep_links import app_base_url

        return str(app_base_url("music") or "")
    except Exception:
        return ""


__all__ = [
    "FORBIDDEN_PARAMS",
    "build_launch_params",
    "LAUNCHABLE_ACTIVITY_KINDS",
    "LaunchRefused",
    "WORKSPACE_KEYS",
    "activity_page",
    "build_assignment_launch_url",
    "is_launchable",
    "payload_is_workspace_free",
    "sanitize_launch_payload",
]
