"""AMI phase 2, Stage F: saving and reopening imported melodies and their adapted versions.

What is saved: the WHOLE exercise as AMI holds it (GeneratedExercise dict - notes, rhythm, key, instrument, song context, the
original reviewed score and the transform state it was realized from), the exact notation it showed (ABC, every section), its
tempo, and a fingerprint of both. The original reviewed melody is always saved as its own record too, so it can be reopened on
its own whatever happens to the versions made from it.

Reopening never regenerates anything silently: the stored exercise is checked against its fingerprint and re-rendered from its
own stored score; only if that reproduces the saved notation exactly is it added back to AMI (as a new version - Undo returns to
what was there). Otherwise it is refused with the reason.

Where it is kept - and what the musician is told:
* ``cloud``  - the account's saved items (``suite_saved_items``, app scoped to the workspace), only when the cloud really holds it
  (``custom_song_library.cloud_storage_status``): "Saved to your account".
* ``local_only`` - a file in this workspace's folder on this server: "Saved on this server only" - it survives the app restarting
  on this server, not a redeploy, and does not follow the musician to another device. Never called durable cloud storage.

Isolation: every operation needs the session's AUTHORIZED workspace (``upload_workspace_guard``; fails closed), the cloud rows are
the account's own and are re-checked for their workspace, and the local file lives in that workspace's folder.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Mapping

APP_ID = "music"
ITEM_TYPE = "ami_exercise"
SCHEMA = 1
LOCAL_FILE = "ami_exercise_library.json"
STATUS_CLOUD, STATUS_LOCAL = "cloud", "local_only"


class LibraryError(RuntimeError):
    """Saving / opening could not be done honestly; nothing was changed."""


def _clean(v: object) -> str:
    return str(v or "").strip()


def _canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str, separators=(",", ":"))


def fingerprint(exercise: Mapping[str, Any], sections: list[str]) -> str:
    """The saved material: the exercise and the exact notation it showed. Tempo lives in both."""
    return hashlib.sha256(_canon({"exercise": exercise, "sections": list(sections)}).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------------------------------------------- where
def _workspace(session: Any) -> str:
    from upload_workspace_guard import WorkspaceUnavailable, authorized_workspace_id

    try:
        return authorized_workspace_id(session)
    except WorkspaceUnavailable as exc:
        raise LibraryError(f"your workspace could not be confirmed, so nothing was saved or opened ({exc})") from exc


def _local_path(ws: str) -> Path:
    from suite_workspace import workspace_dir

    return Path(workspace_dir(ws)) / LOCAL_FILE


ACCOUNT_SWITCH = "MUSIC_AMI_LIBRARY_ACCOUNT_SAVE"


def account_saving_enabled() -> bool:
    """Saving exercises to the ACCOUNT is off unless explicitly switched on (env var or a root-level Streamlit secret).

    The account path has only been exercised against a stand-in, never a real authorized backend, and there is no isolated
    staging project (one shared Supabase project, service-role key). Until it is verified for real it is not used at all - no
    reads, no writes - and every save says plainly that it is on this server only (owner decision 2026-12-02).
    """
    raw = os.environ.get(ACCOUNT_SWITCH)
    if raw is None:
        try:
            import streamlit as st

            raw = st.secrets.get(ACCOUNT_SWITCH)
        except Exception:
            raw = None
    return str(raw or "").strip().lower() in {"1", "true", "on", "yes"}


def cloud_status() -> dict[str, Any]:
    try:
        from custom_song_library import cloud_storage_status

        return cloud_storage_status()
    except Exception as exc:          # unknown is not durable
        return {"state": "unknown", "durable": False, "message": f"cloud status unavailable ({type(exc).__name__})"}


def _load_local(ws: str) -> dict[str, Any]:
    p = _local_path(ws)
    if not p.is_file():
        return {"workspace_id": ws, "items": {}}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        raise LibraryError(f"the saved exercises on this server could not be read ({type(exc).__name__}); nothing was changed") from exc
    if not isinstance(data, dict) or _clean(data.get("workspace_id")) != ws:
        raise LibraryError("the saved-exercise file on this server belongs to another workspace; nothing was changed")
    data.setdefault("items", {})
    return data


def _save_local(ws: str, data: dict[str, Any]) -> None:
    p = _local_path(ws)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".ami_lib_", suffix=".json", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, ensure_ascii=False, indent=1, default=str))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _cloud_app(ws: str) -> str:
    from suite_workspace import scoped_cloud_app_id

    return scoped_cloud_app_id(APP_ID, ws)


def _cloud_put(ws: str, key: str, title: str, payload: dict[str, Any]) -> str:
    """'' on a confirmed cloud write, else the reason it did not happen."""
    try:
        import suite_storage as storage

        result = storage.upsert_saved_item(_cloud_app(ws), ITEM_TYPE, key, title=title[:120], payload=payload)
        if isinstance(result, dict) and result.get("write_mode") == "skipped":
            return "the cloud skipped the write"
        return ""
    except Exception as exc:
        return f"{type(exc).__name__}: {exc}"[:200]


def _cloud_rows(ws: str) -> list[dict[str, Any]]:
    if not account_saving_enabled():
        return []
    try:
        import suite_storage as storage

        rows = storage.load_saved_items(app=_cloud_app(ws), item_type=ITEM_TYPE, limit=200) or []
    except Exception:
        return []
    out = []
    for row in rows:
        payload = row.get("payload") if isinstance(row, Mapping) else None
        if isinstance(payload, Mapping) and _clean(payload.get("workspace_id")) == ws and int(payload.get("schema") or 0) == SCHEMA:
            out.append({**dict(payload), "status": STATUS_CLOUD, "key": _clean(row.get("item_key") or payload.get("key"))})
    return out


def _cloud_delete(ws: str, key: str) -> str:
    try:
        import suite_storage as storage

        storage.invalidate_saved_item(_cloud_app(ws), ITEM_TYPE, key)
        return ""
    except Exception as exc:
        return f"{type(exc).__name__}: {exc}"[:200]


# ---------------------------------------------------------------------------------------------------------------- records
def summary(state: Mapping[str, Any]) -> str:
    """Everything a version was made with, in words (the version is realized from the original by exactly this)."""
    bits = []
    plan = state.get("adapt") or {}
    if plan:
        where = (f"the ii–V–I in {plan.get('section')}, bars {plan.get('first_bar')}–{plan.get('last_bar')}" if plan.get("scope") == "passage"
                 else f"every chord of the {plan.get('section')}" if plan.get("mode") == "each_chord" else f"the whole {plan.get('section')}")
        bits.append(f"adapted to {where} of {plan.get('song')}")
        bits += [w for w, on in (("phrases on the third", plan.get("start") == "third"), ("chromatic approaches", plan.get("approach")),
                                 ("guide tones", plan.get("guide"))) if on]
    rhythm = state.get("rhythm") or {}
    if rhythm:
        bits.append({"uniform": f"{rhythm.get('value')} notes", "scale": f"note values x{rhythm.get('factor')}",
                     "pattern": f"{rhythm.get('name')} rhythm"}.get(rhythm.get("kind"), "new rhythm"))
    if state.get("notes") == "invert":
        bits.append("contour inverted")
    if state.get("key_set"):
        bits.append(f"all twelve keys ({state['key_set']})")
    elif state.get("transpose"):
        bits.append(f"moved {state['transpose'][1]:+d} semitones")
    if state.get("view_name"):
        bits.append(f"written for {state['view_name']}")
    return ", ".join(bits)

def _record(exd: Mapping[str, Any], sections: list[str], *, ws: str, kind: str, title: str, origin_key: str, owner: str) -> dict[str, Any]:
    exercise = copy.deepcopy(dict(exd))
    prov = exercise.get("provenance") or {}
    ctx = exercise.get("context") or {}
    return {"schema": SCHEMA, "kind": kind, "title": title, "workspace_id": ws, "owner": owner, "origin_key": origin_key,
            "document_id": _clean(prov.get("document_id")), "filename": _clean(prov.get("filename")),
            "song_title": _clean(ctx.get("song_title")), "instrument": _clean(ctx.get("notation_instrument") or ctx.get("instrument")),
            "music_key": _clean(ctx.get("written_key") or ctx.get("concert_key")), "meter": _clean(exercise.get("meter")),
            "tempo_bpm": int(exercise.get("tempo_bpm") or 0), "derived": summary(prov.get("state") or {}),
            "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "saved_ns": time.time_ns(),
            "exercise": exercise, "sections": list(sections),
            "sha256": fingerprint(exercise, sections)}


def _origin_exercise(exd: Mapping[str, Any], session: Any) -> dict[str, Any]:
    """The original reviewed melody as its own exercise (no transform), rebuilt from the score every version carries."""
    from music_coach_ami import exercise_imported as ei
    from music_coach_ami.musicxml_import import ImportedScore

    prov = dict(exd.get("provenance") or {})
    origin = ImportedScore.from_dict(dict(prov.get("origin_score") or prov.get("score") or {}))
    source = {k: prov.get(k) for k in ("document_id", "filename", "sha256", "song_title", "source_type", "source_id", "title")}
    return ei.build_exercise(origin, source=source, session=session or {}, corrected=bool(prov.get("corrected")),
                             corrections=prov.get("corrections"), warnings=prov.get("warnings"), bpm=int(exd.get("tempo_bpm") or 96))


def _owner(session: Any) -> str:
    try:
        from music_coach_ami.session_scope import owner_token

        return owner_token(session)
    except Exception:
        return ""


def _put(ws: str, rec: dict[str, Any], key: str) -> str:
    """Store one record: the cloud when it really holds it, else this server's workspace file. Returns the status."""
    rec = {**rec, "key": key}
    status = cloud_status() if account_saving_enabled() else {"durable": False}
    if status.get("durable"):
        err = _cloud_put(ws, key, rec["title"], rec)
        if not err:
            return STATUS_CLOUD
        rec["cloud_error"] = err
    data = _load_local(ws)
    data["items"][key] = {**rec, "status": STATUS_LOCAL}
    _save_local(ws, data)
    return STATUS_LOCAL


_OP_WORDS = {"sixteenths": "more sixteenths", "harder": "harder", "start_third": "phrases on the third", "new_notes": "new notes",
             "descending": "descending", "easier": "easier", "chromatic": "chromatic approaches", "transpose": "transposed"}


def _is_generated(exd: Mapping[str, Any]) -> bool:
    try:
        from music_coach_ami.exercise_song_improv import is_song_improv

        return bool(is_song_improv(dict(exd)))
    except Exception:
        return False


def _save_generated(session: Any, exd: dict[str, Any], sections: list[str], title: str) -> dict[str, Any]:
    """M2 (owner 2026-12-05 "save it for later"): an AMI-generated improvisation over a song, saved exactly as shown (it is its own
    original - every earlier version stays in the conversation history)."""
    ws, owner = _workspace(session), _owner(session)
    prov = exd.get("provenance") or {}
    ops = [o for o in prov.get("ops") or [] if o]
    what = ", ".join(dict.fromkeys(_OP_WORDS.get(o, o) for o in ops))
    base = _clean(prov.get("title")) or "AMI improvisation"
    label = title or (f"{base} — {what}" if what else base)
    key = f"gen-{hashlib.sha256((_clean(exd.get('id')) + fingerprint(exd, sections)).encode('utf-8')).hexdigest()[:16]}"
    rec = _record(exd, sections, ws=ws, kind="generated", title=label, origin_key="", owner=owner)
    rec["derived"] = what
    return {"key": key, "status": _put(ws, rec, key), "title": label, "original_key": "", "kind": "generated"}


def save(session: Any, version: Mapping[str, Any], *, title: str = "") -> dict[str, Any]:
    """Save the current imported-melody version (and its original, once), or an AMI-generated improvisation over a song.
    Returns {key, status, title, original_key, ...}."""
    from music_coach_ami import exercise_imported as ei

    exd = dict((version or {}).get("exercise") or {})
    if _is_generated(exd):
        return _save_generated(session, exd, list(version.get("sections") or [version.get("abc") or ""]), title)
    if not ei.is_imported(exd):
        raise LibraryError("saving is available for imported melodies (and the versions made from them) and for improvisations AMI "
                           "made over a song")
    ws = _workspace(session)
    owner = _owner(session)
    sections = list(version.get("sections") or [version.get("abc") or ""])
    prov = exd.get("provenance") or {}
    origin_digest = hashlib.sha256(_canon(prov.get("origin_score") or prov.get("score") or {}).encode("utf-8")).hexdigest()[:16]
    origin_key = f"orig-{origin_digest}"
    existing = {r["key"]: r for r in list_items(session)}
    base_title = _clean(prov.get("title")) or "Imported melody"
    results: dict[str, Any] = {}
    if origin_key not in existing:
        orig = _origin_exercise(exd, session)
        osec = ei.render_sections(orig)
        results["original_status"] = _put(ws, _record(orig, osec, ws=ws, kind="original", title=f"{base_title} (original)",
                                                       origin_key=origin_key, owner=owner), origin_key)
    is_original = not (prov.get("state") or {})
    if is_original:
        key = origin_key
        status = existing.get(origin_key, {}).get("status") or results.get("original_status")
        if title and title != existing.get(origin_key, {}).get("title"):
            rec = _record(exd, sections, ws=ws, kind="original", title=title, origin_key=origin_key, owner=owner)
            status = _put(ws, rec, origin_key)
        return {"key": key, "status": status, "title": title or f"{base_title} (original)", "original_key": origin_key, "kind": "original"}
    key = f"ver-{hashlib.sha256((_clean(exd.get('id')) + fingerprint(exd, sections)).encode('utf-8')).hexdigest()[:16]}"
    what = summary(prov.get("state") or {})
    label = title or (f"{base_title} — {what}" if what else base_title)
    status = _put(ws, _record(exd, sections, ws=ws, kind="version", title=label, origin_key=origin_key, owner=owner), key)
    return {"key": key, "status": status, "title": label, "original_key": origin_key, "kind": "version", **results}


def list_items(session: Any) -> list[dict[str, Any]]:
    """This workspace's saved exercises (cloud and this server), newest first; the original of each melody before its versions."""
    ws = _workspace(session)
    rows = {r["key"]: r for r in _cloud_rows(ws) if r.get("key")}
    for key, rec in (_load_local(ws).get("items") or {}).items():
        if isinstance(rec, Mapping) and _clean(rec.get("workspace_id")) == ws and key not in rows:
            rows[key] = {**dict(rec), "key": key, "status": STATUS_LOCAL}
    items = sorted(rows.values(), key=lambda r: (int(r.get("saved_ns") or 0), _clean(r.get("saved_at"))), reverse=True)
    return items


def get(session: Any, key: str) -> dict[str, Any]:
    for r in list_items(session):
        if r.get("key") == key:
            return r
    raise LibraryError("that saved exercise isn't in this workspace")


def verify(rec: Mapping[str, Any]) -> list[str]:
    """Why a saved record cannot be reopened exactly ([] when it can): its fingerprint, and a re-render from its own score."""
    from music_coach_ami import exercise_imported as ei

    problems = []
    exercise, sections = rec.get("exercise") or {}, list(rec.get("sections") or [])
    if fingerprint(exercise, sections) != _clean(rec.get("sha256")):
        problems.append("its contents no longer match the fingerprint taken when it was saved")
    try:
        if _is_generated(exercise):
            from music_coach_ami.exercise_model import GeneratedExercise
            from music_coach_ami.exercise_song_improv import render

            drawn = [render(GeneratedExercise.from_dict(copy.deepcopy(dict(exercise))), bpm=int(exercise.get("tempo_bpm") or 96))]
        else:
            drawn = ei.render_sections(exercise)
        if drawn != sections:
            problems.append("re-drawing it from its stored notes does not give the notation that was saved")
    except Exception as exc:
        problems.append(f"its stored notes could not be drawn ({type(exc).__name__})")
    return problems


def reopen(session: Any, key: str) -> dict[str, Any]:
    """Put a saved exercise back into AMI EXACTLY as saved (a new version; Undo returns to what was there). Raises LibraryError."""
    from music_coach_ami import conversation_state as cs

    rec = get(session, key)
    problems = verify(rec)
    if problems:
        raise LibraryError("it can't be reopened exactly - " + "; ".join(problems) + " - so it was not opened")
    exercise = copy.deepcopy(dict(rec["exercise"]))
    sections = list(rec["sections"])
    cs.push_version(session, exercise, tempo_bpm=int(exercise.get("tempo_bpm") or rec.get("tempo_bpm") or 96), abc=sections[0],
                    sections=sections, label=f"Reopened: {rec.get('title')}")
    return rec


def delete(session: Any, key: str) -> str:
    ws = _workspace(session)
    rec = get(session, key)
    if rec.get("kind") == "original" and any(r.get("origin_key") == key and r.get("key") != key for r in list_items(session)):
        raise LibraryError("this is the original of saved versions - delete those versions first, so none is left without it")
    if rec.get("status") == STATUS_CLOUD:
        err = _cloud_delete(ws, key)
        if err:
            raise LibraryError(f"the saved copy in your account could not be deleted ({err})")
    data = _load_local(ws)
    if key in data["items"]:
        data["items"].pop(key)
        _save_local(ws, data)
    return _clean(rec.get("title"))


def status_text(status: str) -> str:
    if status == STATUS_CLOUD:
        return "Saved to your account."
    from suite_workspace_access import visitor_mode

    if visitor_mode():
        return "Kept in this tab only - it is lost when you refresh or close the tab, or when the app restarts."
    return ("Saved on this server only - saving to your account isn't available yet, so it won't follow you to another device, "
            "and a redeploy or reboot of the hosted app can erase it.")


# ---------------------------------------------------------------------------------------------------------------- AMI words
_SAVE = re.compile(r"^\s*(?:please\s+)?save\s+(?:this|it|the\s+current|my)?\s*(?:exercise|version|lick|melody|line|one)?"
                   r"(?:\s+(?:as|called|named)\s+[\"“']?(?P<name>.+?)[\"”']?)?\s*[.!]?\s*$", re.I)
_SAVE_ORIG = re.compile(r"^\s*(?:please\s+)?save\s+the\s+original\b", re.I)
_LIST = re.compile(r"\b(?:show|list|see|what\s+are)\b.*\b(?:my\s+)?saved\s+(?:exercises|versions|melodies|licks)\b|\bmy\s+saved\s+(?:exercises|versions|melodies)\b", re.I)
_OPEN = re.compile(r"^\s*(?:please\s+)?(?:re)?open\s+(?:my\s+)?saved\s+(?:exercise|version|melody|lick)\s+(?P<ref>.+?)\s*[.!]?\s*$", re.I)
_DELETE = re.compile(r"^\s*(?:please\s+)?delete\s+(?:my\s+)?saved\s+(?:exercise|version|melody|lick)\s+(?P<ref>.+?)\s*[.!]?\s*$", re.I)


def _resolve(session: Any, ref: str) -> dict[str, Any]:
    items = list_items(session)
    ref = _clean(ref).strip("\"“”'")
    if ref.isdigit() and 1 <= int(ref) <= len(items):
        return items[int(ref) - 1]
    for r in items:
        if r.get("key") == ref:
            return r
    matches = [r for r in items if ref.lower() and ref.lower() in _clean(r.get("title")).lower()]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise LibraryError(f"more than one saved exercise matches “{ref}” - use its number from your saved list")
    raise LibraryError(f"there's no saved exercise “{ref}” in this workspace")


def describe_items(items: list[dict[str, Any]]) -> list[str]:
    out = []
    for i, r in enumerate(items, 1):
        where = "in your account" if r.get("status") == STATUS_CLOUD else "on this server only"
        kind = {"original": "original", "generated": "AMI improvisation"}.get(r.get("kind"), "version")
        out.append(f"{i}. **{r.get('title')}** — {kind}"
                   + (f", for {r['song_title']}" if r.get("song_title") else "") + (f", {r['instrument']}" if r.get("instrument") else "")
                   + (f", {r['music_key']}" if r.get("music_key") else "") + f" · {where}")
    return out


def handle(question: str, session_ref: Any) -> Any:
    """AMI's library words: save / save the original / list / open N / delete N. None when the question is not one of them."""
    from music_coach_ami import conversation_state as cs
    from music_coach_ami.exercise_revision import _response

    q = _clean(question)
    try:
        if _SAVE_ORIG.match(q) or _SAVE.match(q):
            ver = cs.current_version(session_ref)
            if ver is None:
                raise LibraryError("there's no exercise in this conversation to save yet")
            m = _SAVE.match(q)
            name = _clean(m.group("name")) if m and m.group("name") else ""
            if _SAVE_ORIG.match(q):
                from music_coach_ami import exercise_imported as ei

                if not ei.is_imported(ver.get("exercise")):
                    raise LibraryError("only an imported melody has a separate original to save - say “save this exercise” to save "
                                       "this one as it is")
                orig = _origin_exercise(ver["exercise"], session_ref)
                ver = {"exercise": orig, "sections": ei.render_sections(orig)}
            res = save(session_ref, ver, title=name)
            lines = [status_text(res["status"])]
            if res.get("original_status"):
                lines.append("The original melody was saved too, on its own" + (" in your account." if res["original_status"] == STATUS_CLOUD
                                                                                else " on this server."))
            return _response(f"**Saved:** {res['title']}.", lines + ["Say “show my saved exercises” to see them, or “open saved "
                                                                     "exercise 1” to bring one back."],
                             diag={"ami_library": "save", "ami_library_status": res["status"], "ami_library_key": res["key"]})
        if _LIST.search(q):
            items = list_items(session_ref)
            if not items:
                return _response("You haven't saved any exercises in this workspace yet.",
                                 ["Import a melody, make a version you like, and say “save this exercise”."],
                                 diag={"ami_library": "list", "ami_library_count": 0})
            return _response(f"**Your saved exercises** ({len(items)}):", describe_items(items) +
                             ["Say “open saved exercise 2” to bring one back exactly as it was saved."],
                             diag={"ami_library": "list", "ami_library_count": len(items)})
        m = _OPEN.match(q)
        if m:
            rec = reopen(session_ref, _resolve(session_ref, m.group("ref"))["key"])
            sections = list(rec["sections"])
            from activity_time import format_display_date

            # The account's calendar day of the stored UTC saved_at (time standard 2026-12-07).
            saved_day = format_display_date(rec.get("saved_at"), fallback=str(rec.get("saved_at") or "")[:10])
            return _response(f"**Reopened:** {rec.get('title')} — exactly as saved.",
                             [f"Saved {saved_day}" + (f" for {rec['song_title']}" if rec.get("song_title") else "")
                              + (f", {rec['instrument']}" if rec.get("instrument") else "") + ".",
                              "Nothing was regenerated: these are the saved notes, rhythm and notation. Undo goes back to what you had."],
                             abc=sections[0], sections=sections,
                             diag={"ami_library": "open", "ami_library_key": rec["key"],
                                   "generated_exercise": rec["exercise"], "generated_exercise_id": _clean(rec["exercise"].get("id"))})
        m = _DELETE.match(q)
        if m:
            rec = _resolve(session_ref, m.group("ref"))
            title = delete(session_ref, rec["key"])
            return _response(f"**Deleted:** {title}.", ["It's no longer in your saved exercises. The exercise on screen (if any) is unchanged."],
                             diag={"ami_library": "delete"})
    except LibraryError as exc:
        return _response(f"I couldn't do that: {exc}.", ["Nothing was changed."], diag={"ami_library": "refused", "ami_library_reason": str(exc)})
    return None
