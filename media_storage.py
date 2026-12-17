"""Durable upload recording storage — local workspace files + Supabase Storage."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from media_state import migrate_uploaded_recording

DEFAULT_BUCKET = "music-media"
MAX_RECORDING_BYTES = 50 * 1024 * 1024
PLAYBACK_PLAYABLE = "playable"
PLAYBACK_METADATA_ONLY = "metadata_only"
PLAYBACK_MISSING_FILE = "missing_file"
PLAYBACK_UPLOAD_FAILED = "upload_failed"
_MEDIA_EGRESS_KEY = "_media_storage_egress"


def _egress_bucket(st: Any | None) -> dict[str, Any]:
    if st is None:
        return {}
    try:
        ss = st.session_state if hasattr(st, "session_state") else st
        if not isinstance(ss, dict):
            return {}
        raw = ss.get(_MEDIA_EGRESS_KEY)
        if isinstance(raw, dict):
            return raw
        bucket: dict[str, Any] = {
            "cloud_downloads": 0,
            "downloaded_bytes": 0,
            "cache_hits": 0,
        }
        ss[_MEDIA_EGRESS_KEY] = bucket
        return bucket
    except Exception:
        return {}


def record_cache_hit(*, st: Any | None = None, bytes_count: int = 0) -> None:
    bucket = _egress_bucket(st)
    if bucket:
        bucket["cache_hits"] = int(bucket.get("cache_hits") or 0) + 1


def record_cloud_download(*, st: Any | None = None, bytes_count: int = 0) -> None:
    bucket = _egress_bucket(st)
    if bucket:
        bucket["cloud_downloads"] = int(bucket.get("cloud_downloads") or 0) + 1
        bucket["downloaded_bytes"] = int(bucket.get("downloaded_bytes") or 0) + max(0, int(bytes_count))


def get_media_egress_stats(*, st: Any | None = None) -> dict[str, Any]:
    bucket = _egress_bucket(st)
    return {
        "cloud_downloads": int(bucket.get("cloud_downloads") or 0),
        "downloaded_bytes": int(bucket.get("downloaded_bytes") or 0),
        "cache_hits": int(bucket.get("cache_hits") or 0),
    }


def _resolve_workspace_id(*, st: Any | None = None) -> str:
    try:
        from suite_workspace import resolve_workspace_id

        return resolve_workspace_id(st=st)
    except Exception:
        return "daniel"


def _resolve_user_id() -> str:
    try:
        from suite_user import get_account_user_id

        uid = str(get_account_user_id() or "").strip()
        return uid or "local"
    except Exception:
        return "local"


def _media_bucket() -> str:
    try:
        import streamlit as st  # noqa: WPS433

        block = st.secrets.get("suite_activity") if hasattr(st, "secrets") else None
        if block is not None:
            name = str(getattr(block, "media_storage_bucket", None) or block.get("media_storage_bucket") or "").strip()
            if name:
                return name
    except Exception:
        pass
    return os.environ.get("MUSIC_MEDIA_STORAGE_BUCKET", DEFAULT_BUCKET).strip() or DEFAULT_BUCKET


def _recording_extension(filename: str, mime_type: str = "") -> str:
    name = str(filename or "").strip().lower()
    for ext in (".wav", ".mp3", ".m4a", ".ogg", ".webm", ".mp4"):
        if name.endswith(ext):
            return ext
    mime = str(mime_type or "").strip().lower()
    if "mpeg" in mime or mime == "audio/mp3":
        return ".mp3"
    if "mp4" in mime or "m4a" in mime:
        return ".m4a"
    if "ogg" in mime:
        return ".ogg"
    return ".wav"


def recording_media_relpath(recording_id: str, *, filename: str = "", mime_type: str = "") -> str:
    ext = _recording_extension(filename, mime_type)
    rid = str(recording_id or "").strip()
    return f"media/recordings/{rid}{ext}"


def tone_take_media_relpath(tone_take_id: str, *, filename: str = "", mime_type: str = "") -> str:
    ext = _recording_extension(filename, mime_type)
    tid = str(tone_take_id or "").strip()
    return f"media/tone_takes/{tid}{ext}"


def build_tone_take_object_key(
    user_id: str,
    workspace_id: str,
    tone_take_id: str,
    *,
    filename: str = "",
    mime_type: str = "",
) -> str:
    ext = _recording_extension(filename, mime_type)
    uid = str(user_id or "local").strip() or "local"
    ws = str(workspace_id or "daniel").strip() or "daniel"
    tid = str(tone_take_id or "").strip()
    return f"{uid}/{ws}/tone_takes/{tid}{ext}"


def mix_export_media_relpath(export_id: str, *, filename: str = "", mime_type: str = "") -> str:
    ext = _recording_extension(filename, mime_type)
    eid = str(export_id or "").strip()
    return f"media/multitrack_exports/{eid}{ext}"


def build_mix_export_object_key(
    user_id: str,
    workspace_id: str,
    export_id: str,
    *,
    filename: str = "",
    mime_type: str = "",
) -> str:
    ext = _recording_extension(filename, mime_type)
    uid = str(user_id or "local").strip() or "local"
    ws = str(workspace_id or "daniel").strip() or "daniel"
    eid = str(export_id or "").strip()
    return f"{uid}/{ws}/multitrack_exports/{eid}{ext}"


def _song_document_ext(mime_type: str = "") -> str:
    """The extension comes from the validated CONTENT, never from the name the browser sent. ``.pdf`` for PDFs and photos (as
    before); MusicXML keeps a MusicXML extension so the stored original opens as what it is."""
    return {"application/vnd.recordare.musicxml+xml": ".musicxml",
            "application/vnd.recordare.musicxml": ".mxl"}.get(str(mime_type or "").strip().lower(), ".pdf")


def song_document_relpath(document_id: str, mime_type: str = "") -> str:
    """Where a document's bytes live inside the workspace folder.

    The extension comes from the validated content, never from the name the browser sent, so an uploaded "lick.pdf.exe"
    cannot choose its own path.
    """
    return f"media/song_documents/{str(document_id or '').strip()}{_song_document_ext(mime_type)}"


def song_document_local_path(workspace_id: str, rel_path: str) -> Path | None:
    """The document's file, or ``None`` if the row points outside the workspace.

    ``recording_local_abs_path`` only strips a leading slash, so a relative path holding
    ``..`` resolves outside the workspace folder entirely. Nothing the app writes ever
    contains one - the name is built from a generated id - but a catalog row is data,
    and data that has been edited, synced from elsewhere or corrupted must not be able
    to name an arbitrary file on disk. Resolved and checked, every read.
    """
    return workspace_contained_path(workspace_id, rel_path)


def build_song_document_object_key(user_id: str, workspace_id: str, document_id: str, mime_type: str = "") -> str:
    """The private object key, scoped by user and workspace exactly like recordings."""
    uid = str(user_id or "local").strip() or "local"
    ws = str(workspace_id or "").strip()
    if not ws:                    # never the shared default workspace as a stand-in (2026-12-02)
        raise ValueError("a song document needs its workspace")
    did = str(document_id or "").strip()
    return f"{uid}/{ws}/song_documents/{did}{_song_document_ext(mime_type)}"


def song_document_key_belongs_to(storage_ref: str, user_id: str, workspace_id: str) -> bool:
    """Does this reference live under *this* user's and workspace's prefix?

    Checked before any download. The bucket is private and reached through a service
    client, so a row is the only way to name an object - and a row from another
    workspace, or a hand-edited one, must not be able to point this session at someone
    else's bytes.
    """
    _bucket, object_key = parse_storage_ref(storage_ref)
    if not object_key:
        return False
    uid = str(user_id or "local").strip() or "local"
    ws = str(workspace_id or "").strip()
    if not ws:
        return False
    return object_key.startswith(f"{uid}/{ws}/song_documents/")


def workspace_root(workspace_id: str) -> Path:
    from suite_workspace import workspace_dir

    ws = str(workspace_id or "daniel").strip() or "daniel"
    return workspace_dir(ws)


def _contained_parts(rel_path: str) -> list[str]:
    """The components of *rel_path* that can only ever go downwards.

    Drops "", ".", ".." and anything carrying a drive letter, so the result cannot
    climb out of the directory it is joined to however the input was spelled:
    "../x", "..\\x", "/etc/x", "C:/x" and "a/../../x" all collapse to something inside.
    """
    text = str(rel_path or "").strip().replace("\\", "/")
    parts: list[str] = []
    for part in text.split("/"):
        part = part.strip()
        if not part or part in (".", "..") or ":" in part:
            continue
        parts.append(part)
    return parts


def recording_local_abs_path(workspace_id: str, rel_path: str) -> Path:
    """A path inside the workspace folder, whatever ``rel_path`` tried to say.

    This used only to strip a leading slash, so a stored path containing ".." resolved
    outside the workspace entirely - and the catalog rows that supply it are *data*:
    synced from the cloud, editable on disk, and not necessarily written by this
    version of the app. Among the callers is ``delete_recording_local``, which unlinks
    what it is given, so a traversal path there meant arbitrary file deletion rather
    than merely reading the wrong file.

    Containment is by construction - traversal components are dropped rather than
    resolved - so every existing caller becomes safe without being changed. Code that
    needs to *know* a path pointed outside, rather than quietly be handed a safe one,
    should use ``workspace_contained_path``.
    """
    return workspace_root(workspace_id).joinpath(*_contained_parts(rel_path))


def _local_media_file_present(workspace_id: str, rel_path: str) -> bool:
    """False too for a row of a workspace this session does not own (an old row without one names the default)."""
    try:
        path = recording_local_abs_path(workspace_id, rel_path)
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def workspace_contained_path(workspace_id: str, rel_path: str) -> Path | None:
    """The real file for *rel_path*, or ``None`` if it is not inside the workspace.

    Stricter than ``recording_local_abs_path`` in three ways. It judges the value as
    given, so a path that *tried* to climb out is refused rather than quietly corrected
    into a different file inside the workspace - which for a delete would mean removing
    something real instead of nothing. It refuses absolute and drive-qualified paths for
    the same reason. And it compares *canonical* paths, so a symlink planted inside the
    workspace and pointing elsewhere is refused too; lexical cleaning cannot see through
    a link.
    """
    raw = str(rel_path or "").strip().replace("\\", "/")
    if not raw:
        return None
    if raw.startswith("/") or ":" in raw.split("/")[0]:
        return None
    if any(part.strip() == ".." for part in raw.split("/")):
        return None
    if not _contained_parts(raw):
        return None
    # Built through ``recording_local_abs_path`` rather than from the root directly, so
    # the one place the rest of the app (and its tests) substitutes to redirect storage
    # stays the single seam for both. Doing the join here instead would silently bypass
    # every caller that relies on that.
    root = recording_local_abs_path(workspace_id, "")
    candidate = recording_local_abs_path(workspace_id, raw)
    try:
        resolved = candidate.resolve()
        resolved_root = root.resolve()
    except Exception:
        return None
    if resolved != resolved_root and resolved_root not in resolved.parents:
        return None
    return resolved


def build_supabase_object_key(
    user_id: str,
    workspace_id: str,
    recording_id: str,
    *,
    filename: str = "",
    mime_type: str = "",
) -> str:
    ext = _recording_extension(filename, mime_type)
    uid = str(user_id or "local").strip() or "local"
    ws = str(workspace_id or "daniel").strip() or "daniel"
    rid = str(recording_id or "").strip()
    return f"{uid}/{ws}/recordings/{rid}{ext}"


def build_storage_ref(bucket: str, object_key: str) -> str:
    b = str(bucket or DEFAULT_BUCKET).strip()
    key = str(object_key or "").strip().lstrip("/")
    return f"supabase://{b}/{key}"


def parse_storage_ref(storage_ref: str) -> tuple[str, str]:
    text = str(storage_ref or "").strip()
    if not text.startswith("supabase://"):
        return "", ""
    rest = text[len("supabase://") :]
    if "/" not in rest:
        return rest, ""
    bucket, object_key = rest.split("/", 1)
    return bucket, object_key


def _cloud_storage_enabled() -> bool:
    try:
        from studio_history_cloud import cloud_enabled

        return bool(cloud_enabled())
    except Exception:
        return False


def _service_storage_client() -> Any | None:
    try:
        from suite_storage_config import get_cloud_config

        cfg = get_cloud_config()
        if cfg is None:
            return None
        from supabase import create_client

        return create_client(cfg.url, cfg.key)
    except Exception:
        return None


def _validate_audio_bytes(audio: Any) -> tuple[bytes | None, str]:
    if not audio:
        return None, "missing_audio"
    if isinstance(audio, bytearray):
        data = bytes(audio)
    elif isinstance(audio, bytes):
        data = audio
    else:
        return None, "invalid_audio_type"
    if not data:
        return None, "empty_audio"
    if len(data) > MAX_RECORDING_BYTES:
        return None, "audio_too_large"
    return data, ""


def validate_document_bytes(data: Any) -> tuple[bytes | None, str, str]:
    """``(bytes, mime_type, error)`` for any reference a musician may keep: a PDF or a photo.

    The type comes from the CONTENT, never the name: PDFs get the full PDF check below,
    JPEG / PNG / HEIC / HEIF photos are identified by their signature and size-checked.
    """
    from upload_media import DOCUMENT_MAX_SIZE_BYTES, document_mime_type

    if data is None or data == b"":
        return None, "", "missing_document"
    if isinstance(data, bytearray):
        data = bytes(data)
    if not isinstance(data, bytes):
        return None, "", "invalid_document_type"
    mime = document_mime_type(data)  # content only: a renamed file is not trusted
    if mime in ("application/vnd.recordare.musicxml+xml", "application/vnd.recordare.musicxml"):
        # Structured notation: kept exactly as uploaded, but only if it is safe, size-limited, readable MusicXML. A file that
        # reads but holds something AMI cannot use yet (chords, a second voice ...) is still kept; the review says why.
        from music_coach_ami.musicxml_import import parse_musicxml

        result = parse_musicxml(data)
        if not result.ok:
            return None, "", f"musicxml_{result.error}"
        return data, mime, ""
    if mime == "application/pdf":
        raw, err = validate_pdf_bytes(data)
        return raw, (mime if raw is not None else ""), err
    if mime.startswith("image/"):
        if len(data) > DOCUMENT_MAX_SIZE_BYTES:
            return None, "", "document_too_large"
        err = _image_decode_error(data, mime)
        if err:
            return None, "", err
        return data, mime, ""
    return None, "", "unsupported_document_type"


def _image_decode_error(data: bytes, mime: str) -> str:
    """"" when the photo really decodes, else why not (2026-11-22, Slice 1).

    A signature alone accepted a JPEG cut off halfway through an upload. The pixel count is read
    from the header before anything is decoded, so an oversized image is refused without the work.
    A HEIC photo is accepted unchecked where ``pillow-heif`` is missing: it is kept as uploaded and
    the viewer offers it for download rather than drawing it.
    """
    import io

    from upload_media import DOCUMENT_MAX_IMAGE_PIXELS, heif_support

    try:
        from PIL import Image
    except ImportError:
        return ""
    if mime in ("image/heic", "image/heif") and not heif_support():
        return ""
    try:
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
            if w <= 0 or h <= 0:
                return "image_unreadable"
            if w * h > DOCUMENT_MAX_IMAGE_PIXELS:
                return "image_too_many_pixels"
            if im.format == "JPEG":
                im.draft("RGB", (min(w, 1024), min(h, 1024)))   # every byte is still read, at low cost
            im.load()
    except Image.DecompressionBombError:
        return "image_too_many_pixels"
    except Exception:
        return "image_unreadable"
    return ""


def validate_pdf_bytes(data: Any) -> tuple[bytes | None, str]:
    """Is this really a PDF, and is it a sane size?

    The filename is not evidence - a browser will happily send "exercise.pdf" for
    anything - so the content is checked instead: the ``%PDF-`` signature every PDF
    opens with, and an ``%%EOF`` marker near the end, which a truncated or interrupted
    upload will not have. Both are cheap and neither needs a PDF library.
    """
    from upload_media import DOCUMENT_MAX_PAGES, DOCUMENT_MAX_SIZE_BYTES

    if data is None or data == b"":
        return None, "missing_document"
    if isinstance(data, bytearray):
        raw = bytes(data)
    elif isinstance(data, bytes):
        raw = data
    else:
        return None, "invalid_document_type"
    if not raw:
        return None, "empty_document"
    if len(raw) > DOCUMENT_MAX_SIZE_BYTES:
        return None, "document_too_large"
    if not raw.startswith(b"%PDF-"):
        return None, "not_a_pdf"
    # A byte limit does not bound the work: a small file can declare thousands of pages,
    # and every one of them is something the server may later be asked to render.
    pages = pdf_page_count(raw)
    if pages and pages > DOCUMENT_MAX_PAGES:
        return None, "too_many_pages"
    # The trailer is the last thing a writer emits, so its absence is the signature of a
    # file that never finished arriving. Some writers pad after it, hence the window.
    if b"%%EOF" not in raw[-2048:]:
        return None, "pdf_truncated"
    return raw, ""


def pdf_page_count(data: bytes) -> int | None:
    """A best-effort page count for the list, never a reason to reject a file.

    PyMuPDF when it is installed, because it reads the page tree rather than guessing;
    a ``/Type /Page`` scan otherwise, which is close enough for a caption and wrong for
    a document that stores its pages in an object stream.
    """
    try:
        import pymupdf

        with pymupdf.open(stream=data, filetype="pdf") as doc:
            count = int(doc.page_count)
            if count > 0:
                return count
    except Exception:
        pass
    try:
        import re

        hits = len(re.findall(rb"/Type\s*/Page[^s]", data or b""))
        return hits or None
    except Exception:
        return None


def save_song_document_local(
    workspace_id: str,
    document_id: str,
    data: bytes,
    mime_type: str = "",
) -> tuple[str, str]:
    """Write the document, exactly as uploaded, into the workspace folder. ``(relpath, error)``."""
    rel = song_document_relpath(document_id, mime_type)
    path = recording_local_abs_path(workspace_id, rel)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        try:
            with path.open("r+b") as handle:
                handle.flush()
                os.fsync(handle.fileno())
        except Exception:
            pass
        if not path.is_file() or path.stat().st_size <= 0:
            return "", "local_write_empty"
        if path.stat().st_size != len(data):
            return "", "local_write_short"
        return rel, ""
    except Exception as exc:
        return "", str(exc)


#: A refusal of the TYPE, as the storage API words it, rather than any other upload failure.
#: Measured on a phone: "415 invalid_mime_type: application/pdf is not supported".
_MIME_REFUSED_MARKERS = ("invalid_mime_type", "mime type", "mime_type", "415")

#: A transitional bridge, OFF by default, for the window before the private bucket allows the
#: reference types. A file should keep the content type it really has: storing a PDF as an opaque
#: blob loses the type in the one place that is supposed to know it, and leaning on it would turn
#: a storage misconfiguration into a permanent app behaviour. The fix is the bucket's allowed-type
#: list; this only exists so a musician can get their references off one device in the meantime,
#: and only when switched on deliberately with MUSIC_DOCUMENT_CLOUD_TYPE_BRIDGE=1.
DOCUMENT_FALLBACK_CONTENT_TYPE = "application/octet-stream"


def _type_bridge_enabled() -> bool:
    return str(os.environ.get("MUSIC_DOCUMENT_CLOUD_TYPE_BRIDGE") or "").strip().lower() in (
        "1", "true", "yes", "on")


def _mime_was_refused(error: Any) -> bool:
    text = str(error or "").lower()
    return any(marker in text for marker in _MIME_REFUSED_MARKERS)


def document_mime_rejected_message(mime_type: Any, error: Any) -> str:
    """Why the cloud copy was refused, and what would let it through.

    A musician seeing only "cloud save failed" cannot act, and neither can whoever configures
    the bucket. This names the type that was refused and the types the private store needs to
    allow for references to follow a musician between devices.
    """
    from upload_media import document_mime_types_accepted

    want = ", ".join(document_mime_types_accepted())
    return (
        f"the private storage refused the file type {str(mime_type or '').strip() or 'unknown'} "
        f"({str(error or '').strip()}). Your file is saved on this device. To let references "
        f"sync between devices, the private media bucket has to allow: {want}"
    )


def upload_song_document_cloud(
    workspace_id: str,
    document_id: str,
    data: bytes,
    *,
    user_id: str | None = None,
    mime_type: str = "",
) -> tuple[str, str]:
    """Upload to the private media bucket. ``(storage_ref, error)``.

    The declared content type is the type the file really is. It used to be hardcoded to
    ``application/pdf`` for every reference, which is wrong for a photograph and is what the
    store refused with ``415 invalid_mime_type``.
    """
    if not _cloud_storage_enabled():
        return "", "cloud_disabled"
    client = _service_storage_client()
    if client is None:
        return "", "cloud_client_unavailable"
    bucket = _media_bucket()
    uid = user_id or _resolve_user_id()
    try:
        object_key = build_song_document_object_key(uid, workspace_id, document_id, mime_type)
    except ValueError:
        return "", "workspace_unavailable"
    declared = str(mime_type or "").strip()
    if not declared:
        try:
            from upload_media import document_mime_type

            declared = document_mime_type(data) or "application/pdf"
        except ImportError:
            declared = "application/pdf"
    attempts = [declared]
    if _type_bridge_enabled() and declared != DOCUMENT_FALLBACK_CONTENT_TYPE:
        attempts.append(DOCUMENT_FALLBACK_CONTENT_TYPE)
    last = ""
    for content_type in attempts:
        try:
            storage = client.storage.from_(bucket)
            storage.upload(
                object_key,
                data,
                file_options={"content-type": content_type, "upsert": "true"},
            )
            return build_storage_ref(bucket, object_key), ""
        except Exception as exc:
            last = str(exc)
            if not _mime_was_refused(last):
                return "", last
    return "", document_mime_rejected_message(declared, last)


def download_song_document_cloud(
    storage_ref: str,
    *,
    workspace_id: str,
    user_id: str | None = None,
    st: Any | None = None,
) -> tuple[bytes | None, str]:
    """Fetch a document's bytes, but only from this user's own prefix."""
    uid = user_id or _resolve_user_id()
    if not song_document_key_belongs_to(storage_ref, uid, workspace_id):
        return None, "storage_ref_not_owned"
    return download_recording_cloud(storage_ref, st=st)


def delete_song_document_files(
    workspace_id: str,
    *,
    local_path: str = "",
    storage_ref: str = "",
    user_id: str | None = None,
) -> dict[str, str]:
    """Remove both copies. Errors are reported, never raised."""
    out: dict[str, str] = {}
    if local_path:
        out["local"] = delete_recording_local(workspace_id, local_path)
    if storage_ref:
        uid = user_id or _resolve_user_id()
        if not song_document_key_belongs_to(storage_ref, uid, workspace_id):
            out["cloud"] = "storage_ref_not_owned"
        else:
            out["cloud"] = delete_recording_cloud(storage_ref)
    return out


def persist_song_document(
    workspace_id: str,
    document_id: str,
    data: bytes,
    *,
    user_id: str | None = None,
    reuse_storage_ref: str = "",
    reuse_local_path: str = "",
    mime_type: str = "",
) -> dict[str, Any]:
    """Store one document and say honestly where it ended up.

    ``storage_status`` is the answer to "is this really saved": ``cloud`` only once the
    upload returned, ``local_only`` when the workspace file is written but the cloud is
    off or refused, ``save_failed`` when not even that worked. The caller shows what this
    says rather than assuming success.

    ``reuse_*`` short-circuits the whole thing when an identical file (same SHA-256) is
    already stored for this workspace, so uploading the same exercise sheet to a second
    song does not write a second blob.
    """
    from media_state import (
        DOCUMENT_STORAGE_CLOUD,
        DOCUMENT_STORAGE_FAILED,
        DOCUMENT_STORAGE_LOCAL_ONLY,
    )

    if reuse_storage_ref or reuse_local_path:
        return {
            "local_path": reuse_local_path or None,
            "storage_ref": reuse_storage_ref or None,
            "storage_status": (
                DOCUMENT_STORAGE_CLOUD if reuse_storage_ref else DOCUMENT_STORAGE_LOCAL_ONLY
            ),
            "storage_error": "",
            "reused": True,
        }

    rel, local_err = save_song_document_local(workspace_id, document_id, data, mime_type)
    ref, cloud_err = upload_song_document_cloud(
        workspace_id, document_id, data, user_id=user_id, mime_type=mime_type
    )
    if ref:
        status, error = DOCUMENT_STORAGE_CLOUD, ""
    elif rel:
        status, error = DOCUMENT_STORAGE_LOCAL_ONLY, cloud_err
    else:
        status, error = DOCUMENT_STORAGE_FAILED, local_err or cloud_err or "save_failed"
    return {
        "local_path": rel or None,
        "storage_ref": ref or None,
        "storage_status": status,
        "storage_error": error,
        "reused": False,
    }


def save_recording_local(
    workspace_id: str,
    recording_id: str,
    audio: bytes,
    *,
    filename: str = "",
    mime_type: str = "",
) -> tuple[str, str]:
    rel = recording_media_relpath(recording_id, filename=filename, mime_type=mime_type)
    path = recording_local_abs_path(workspace_id, rel)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
        try:
            with path.open("r+b") as handle:
                handle.flush()
                os.fsync(handle.fileno())
        except Exception:
            pass
        if not path.is_file() or path.stat().st_size <= 0:
            return "", "local_write_empty"
        return rel, ""
    except Exception as exc:
        return "", str(exc)


def upload_recording_cloud(
    workspace_id: str,
    recording_id: str,
    audio: bytes,
    *,
    filename: str = "",
    mime_type: str = "audio/wav",
    user_id: str | None = None,
) -> tuple[str, str]:
    if not _cloud_storage_enabled():
        return "", "cloud_disabled"
    client = _service_storage_client()
    if client is None:
        return "", "cloud_client_unavailable"
    bucket = _media_bucket()
    uid = user_id or _resolve_user_id()
    object_key = build_supabase_object_key(uid, workspace_id, recording_id, filename=filename, mime_type=mime_type)
    content_type = str(mime_type or "audio/wav").strip() or "audio/wav"
    try:
        storage = client.storage.from_(bucket)
        storage.upload(
            object_key,
            audio,
            file_options={"content-type": content_type, "upsert": "true"},
        )
        return build_storage_ref(bucket, object_key), ""
    except Exception as exc:
        return "", str(exc)


def download_recording_cloud(storage_ref: str, *, st: Any | None = None) -> tuple[bytes | None, str]:
    bucket, object_key = parse_storage_ref(storage_ref)
    if not bucket or not object_key:
        return None, "invalid_storage_ref"
    client = _service_storage_client()
    if client is None:
        return None, "cloud_client_unavailable"
    try:
        data = client.storage.from_(bucket).download(object_key)
        if not data:
            return None, "cloud_download_empty"
        raw = bytes(data)
        record_cloud_download(st=st, bytes_count=len(raw))
        return raw, ""
    except Exception as exc:
        return None, str(exc)


def is_shared_workspace_audio(object_key: str) -> bool:
    """A content-addressed workspace audio object (``<uid>/<ws>/audio/<sha256>.<ext>``, see ``music_audio_refs``).
    Any number of layers, mixes, page snapshots and devices may refer to one such object, so no deletion of a single
    saved item may remove it."""
    parts = str(object_key or "").strip().lstrip("/").split("/")
    if len(parts) != 4 or parts[2] != "audio":
        return False
    stem = parts[3].split(".", 1)[0]
    return len(stem) == 64 and all(c in "0123456789abcdef" for c in stem)


def delete_recording_cloud(storage_ref: str) -> str:
    bucket, object_key = parse_storage_ref(storage_ref)
    if not bucket or not object_key:
        return ""
    if is_shared_workspace_audio(object_key):
        return ""  # shared by reference: an unused object does no harm, a missing one cannot be brought back
    client = _service_storage_client()
    if client is None:
        return "cloud_client_unavailable"
    try:
        client.storage.from_(bucket).remove([object_key])
        return ""
    except Exception as exc:
        return str(exc)


def delete_recording_local(workspace_id: str, rel_path: str) -> str:
    rel = str(rel_path or "").strip()
    if not rel:
        return ""
    # Deletion is the one operation that cannot be taken back, so it refuses a path it
    # cannot prove is inside the workspace instead of being handed a corrected one.
    path = workspace_contained_path(workspace_id, rel)
    if path is None:
        return "path_outside_workspace"
    try:
        if path.is_file():
            path.unlink()
        return ""
    except Exception as exc:
        return str(exc)


def persist_recording_audio(
    st: Any | None,
    recording_id: str,
    audio: Any,
    *,
    filename: str = "",
    mime_type: str = "audio/wav",
    workspace_id: str | None = None,
) -> dict[str, Any]:
    """Save audio locally and to Supabase Storage when cloud is enabled."""
    rid = str(recording_id or "").strip()
    ws = str(workspace_id or _resolve_workspace_id(st=st)).strip() or "daniel"
    data, audio_err = _validate_audio_bytes(audio)
    if not rid:
        return {"ok": False, "error": "missing_recording_id", "playback_status": PLAYBACK_UPLOAD_FAILED}
    if audio_err or data is None:
        return {
            "ok": False,
            "error": audio_err or "missing_audio",
            "playback_status": PLAYBACK_METADATA_ONLY,
        }

    local_path, local_err = save_recording_local(ws, rid, data, filename=filename, mime_type=mime_type)
    storage_ref, cloud_err = upload_recording_cloud(
        ws,
        rid,
        data,
        filename=filename,
        mime_type=mime_type,
    )

    local_ok = bool(local_path) and not local_err
    cloud_ok = bool(storage_ref) and not cloud_err

    if local_ok or cloud_ok:
        status = PLAYBACK_PLAYABLE
        ok = True
        err = cloud_err if not cloud_ok and _cloud_storage_enabled() else ""
    else:
        status = PLAYBACK_UPLOAD_FAILED
        ok = False
        err = local_err or cloud_err or "persist_failed"

    return {
        "ok": ok,
        "local_path": local_path or None,
        "storage_ref": storage_ref or None,
        "local_ok": local_ok,
        "cloud_ok": cloud_ok,
        "local_error": local_err or None,
        "cloud_error": cloud_err or None,
        "storage_error": err or None,
        "playback_status": status,
    }


def save_tone_take_local(
    workspace_id: str,
    tone_take_id: str,
    audio: bytes,
    *,
    filename: str = "",
    mime_type: str = "",
) -> tuple[str, str]:
    rel = tone_take_media_relpath(tone_take_id, filename=filename, mime_type=mime_type)
    path = recording_local_abs_path(workspace_id, rel)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
        try:
            with path.open("r+b") as handle:
                handle.flush()
                os.fsync(handle.fileno())
        except Exception:
            pass
        if not path.is_file() or path.stat().st_size <= 0:
            return "", "local_write_empty"
        return rel, ""
    except Exception as exc:
        return "", str(exc)


def upload_tone_take_cloud(
    workspace_id: str,
    tone_take_id: str,
    audio: bytes,
    *,
    filename: str = "",
    mime_type: str = "audio/wav",
    user_id: str | None = None,
) -> tuple[str, str]:
    if not _cloud_storage_enabled():
        return "", "cloud_disabled"
    client = _service_storage_client()
    if client is None:
        return "", "cloud_client_unavailable"
    bucket = _media_bucket()
    uid = user_id or _resolve_user_id()
    object_key = build_tone_take_object_key(uid, workspace_id, tone_take_id, filename=filename, mime_type=mime_type)
    content_type = str(mime_type or "audio/wav").strip() or "audio/wav"
    try:
        storage = client.storage.from_(bucket)
        storage.upload(
            object_key,
            audio,
            file_options={"content-type": content_type, "upsert": "true"},
        )
        return build_storage_ref(bucket, object_key), ""
    except Exception as exc:
        return "", str(exc)


def persist_tone_take_audio(
    st: Any | None,
    tone_take_id: str,
    audio: Any,
    *,
    filename: str = "",
    mime_type: str = "audio/wav",
    workspace_id: str | None = None,
) -> dict[str, Any]:
    """Save tone take audio locally and to Supabase Storage when cloud is enabled."""
    tid = str(tone_take_id or "").strip()
    ws = str(workspace_id or _resolve_workspace_id(st=st)).strip() or "daniel"
    data, audio_err = _validate_audio_bytes(audio)
    if not tid:
        return {"ok": False, "error": "missing_tone_take_id", "playback_status": PLAYBACK_UPLOAD_FAILED}
    if audio_err or data is None:
        return {
            "ok": False,
            "error": audio_err or "missing_audio",
            "playback_status": PLAYBACK_METADATA_ONLY,
        }

    local_path, local_err = save_tone_take_local(ws, tid, data, filename=filename, mime_type=mime_type)
    storage_ref, cloud_err = upload_tone_take_cloud(
        ws,
        tid,
        data,
        filename=filename,
        mime_type=mime_type,
    )

    local_ok = bool(local_path) and not local_err
    cloud_ok = bool(storage_ref) and not cloud_err

    if local_ok or cloud_ok:
        status = PLAYBACK_PLAYABLE
        ok = True
        err = cloud_err if not cloud_ok and _cloud_storage_enabled() else ""
    else:
        status = PLAYBACK_UPLOAD_FAILED
        ok = False
        err = local_err or cloud_err or "persist_failed"

    return {
        "ok": ok,
        "local_path": local_path or None,
        "storage_ref": storage_ref or None,
        "local_ok": local_ok,
        "cloud_ok": cloud_ok,
        "local_error": local_err or None,
        "cloud_error": cloud_err or None,
        "storage_error": err or None,
        "playback_status": status,
    }


def _tone_take_workspace(tone_take: dict[str, Any]) -> str:
    from media_state import migrate_tone_take

    row = migrate_tone_take(tone_take)
    return str(row.get("workspace_id") or "daniel").strip() or "daniel"


def load_tone_take_audio(tone_take: dict[str, Any], *, st: Any | None = None) -> tuple[bytes | None, str]:
    """Resolve playable bytes for a tone take (lazy load — local first, then cloud)."""
    from media_state import migrate_tone_take

    row = migrate_tone_take(tone_take)
    current_ws = _resolve_workspace_id(st=st)
    take_ws = _tone_take_workspace(row)
    if take_ws != current_ws:
        return None, "workspace_mismatch"

    local_path = str(row.get("local_path") or "").strip()
    if local_path:
        path = recording_local_abs_path(take_ws, local_path)
        if path.is_file() and path.stat().st_size > 0:
            try:
                data = path.read_bytes()
                record_cache_hit(st=st, bytes_count=len(data))
                return data, ""
            except Exception:
                pass

    storage_ref = str(row.get("storage_ref") or "").strip()
    if storage_ref:
        data, err = download_recording_cloud(storage_ref, st=st)
        if data:
            if local_path and not recording_local_abs_path(take_ws, local_path).is_file():
                save_tone_take_local(
                    take_ws,
                    str(row.get("tone_take_id") or ""),
                    data,
                    filename="",
                    mime_type=str(row.get("mime_type") or ""),
                )
            return data, ""
        if not local_path:
            return None, err or "missing_file"

    if local_path or storage_ref:
        return None, "missing_file"
    return None, "metadata_only"


def delete_tone_take_files(tone_take: dict[str, Any], *, st: Any | None = None) -> dict[str, str]:
    from media_state import migrate_tone_take

    row = migrate_tone_take(tone_take)
    ws = _tone_take_workspace(row)
    local_path = str(row.get("local_path") or "").strip()
    storage_ref = str(row.get("storage_ref") or "").strip()
    return {
        "local_error": delete_recording_local(ws, local_path) if local_path else "",
        "cloud_error": delete_recording_cloud(storage_ref) if storage_ref else "",
    }


def save_mix_export_local(
    workspace_id: str,
    export_id: str,
    audio: bytes,
    *,
    filename: str = "",
    mime_type: str = "",
) -> tuple[str, str]:
    rel = mix_export_media_relpath(export_id, filename=filename, mime_type=mime_type)
    path = recording_local_abs_path(workspace_id, rel)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
        try:
            with path.open("r+b") as handle:
                handle.flush()
                os.fsync(handle.fileno())
        except Exception:
            pass
        if not path.is_file() or path.stat().st_size <= 0:
            return "", "local_write_empty"
        return rel, ""
    except Exception as exc:
        return "", str(exc)


def upload_mix_export_cloud(
    workspace_id: str,
    export_id: str,
    audio: bytes,
    *,
    filename: str = "",
    mime_type: str = "audio/wav",
    user_id: str | None = None,
) -> tuple[str, str]:
    if not _cloud_storage_enabled():
        return "", "cloud_disabled"
    client = _service_storage_client()
    if client is None:
        return "", "cloud_client_unavailable"
    bucket = _media_bucket()
    uid = user_id or _resolve_user_id()
    object_key = build_mix_export_object_key(uid, workspace_id, export_id, filename=filename, mime_type=mime_type)
    content_type = str(mime_type or "audio/wav").strip() or "audio/wav"
    try:
        storage = client.storage.from_(bucket)
        storage.upload(
            object_key,
            audio,
            file_options={"content-type": content_type, "upsert": "true"},
        )
        ref = build_storage_ref(bucket, object_key)
    except Exception as exc:
        return "", str(exc)
    # MT-1: an accepted upload is not yet a stored one. As for project layers (persist_track_audio),
    # the export is in the account only once the bucket lists it at the size that was sent.
    if not verify_uploaded_object(client, bucket, object_key, len(audio)):
        return ref, "upload_not_verified"
    return ref, ""


def persist_mix_export_audio(
    st: Any | None,
    export_id: str,
    audio: Any,
    *,
    filename: str = "",
    mime_type: str = "audio/wav",
    workspace_id: str | None = None,
) -> dict[str, Any]:
    eid = str(export_id or "").strip()
    ws = str(workspace_id or _resolve_workspace_id(st=st)).strip() or "daniel"
    data, audio_err = _validate_audio_bytes(audio)
    if not eid:
        return {"ok": False, "error": "missing_export_id", "playback_status": PLAYBACK_UPLOAD_FAILED}
    if audio_err or data is None:
        return {
            "ok": False,
            "error": audio_err or "missing_audio",
            "playback_status": PLAYBACK_METADATA_ONLY,
        }

    local_path, local_err = save_mix_export_local(ws, eid, data, filename=filename, mime_type=mime_type)
    storage_ref, cloud_err = upload_mix_export_cloud(
        ws,
        eid,
        data,
        filename=filename,
        mime_type=mime_type,
    )

    local_ok = bool(local_path) and not local_err
    # cloud_ok is a VERIFIED account copy: upload_mix_export_cloud reports upload_not_verified otherwise.
    cloud_ok = bool(storage_ref) and not cloud_err
    if local_ok or cloud_ok:
        status = PLAYBACK_PLAYABLE
        ok = True
        err = cloud_err if not cloud_ok and _cloud_storage_enabled() else ""
    else:
        status = PLAYBACK_UPLOAD_FAILED
        ok = False
        err = local_err or cloud_err or "persist_failed"

    return {
        "ok": ok,
        "local_path": local_path or None,
        "storage_ref": storage_ref or None,
        "local_ok": local_ok,
        "cloud_ok": cloud_ok,
        "local_error": local_err or None,
        "cloud_error": cloud_err or None,
        "storage_error": err or None,
        "playback_status": status,
    }


def _mix_export_workspace(export_row: dict[str, Any]) -> str:
    from media_state import migrate_multitrack_export

    row = migrate_multitrack_export(export_row)
    return str(row.get("workspace_id") or "daniel").strip() or "daniel"


def load_mix_export_audio(export_row: dict[str, Any], *, st: Any | None = None) -> tuple[bytes | None, str]:
    from media_state import migrate_multitrack_export

    row = migrate_multitrack_export(export_row)
    current_ws = _resolve_workspace_id(st=st)
    export_ws = _mix_export_workspace(row)
    if export_ws != current_ws:
        return None, "workspace_mismatch"

    local_path = str(row.get("local_path") or "").strip()
    if local_path:
        path = recording_local_abs_path(export_ws, local_path)
        if path.is_file() and path.stat().st_size > 0:
            try:
                data = path.read_bytes()
                record_cache_hit(st=st, bytes_count=len(data))
                return data, ""
            except Exception:
                pass

    storage_ref = str(row.get("storage_ref") or "").strip()
    if storage_ref:
        data, err = download_recording_cloud(storage_ref, st=st)
        if data:
            if local_path and not recording_local_abs_path(export_ws, local_path).is_file():
                save_mix_export_local(
                    export_ws,
                    str(row.get("export_id") or ""),
                    data,
                    filename=f"{row.get('export_name') or 'export'}.wav",
                    mime_type="audio/wav",
                )
            return data, ""
        if not local_path:
            return None, err or "missing_file"

    if local_path or storage_ref:
        return None, "missing_file"
    return None, "metadata_only"


def mix_export_playback_status(export_row: dict[str, Any], *, st: Any | None = None) -> str:
    from media_state import migrate_multitrack_export

    row = migrate_multitrack_export(export_row)
    if row.get("deleted"):
        return PLAYBACK_METADATA_ONLY
    local_path = str(row.get("local_path") or "").strip()
    storage_ref = str(row.get("storage_ref") or "").strip()
    if not local_path and not storage_ref:
        cached = str(row.get("playback_status") or "").strip()
        if cached == PLAYBACK_UPLOAD_FAILED:
            return PLAYBACK_UPLOAD_FAILED
        return PLAYBACK_METADATA_ONLY

    ws = _mix_export_workspace(row)
    if local_path and _local_media_file_present(ws, local_path):
        return PLAYBACK_PLAYABLE
    if storage_ref and _cloud_storage_enabled():
        return PLAYBACK_PLAYABLE
    if storage_ref or local_path:
        return PLAYBACK_METADATA_ONLY
    return PLAYBACK_METADATA_ONLY


def delete_mix_export_files(export_row: dict[str, Any], *, st: Any | None = None) -> dict[str, str]:
    from media_state import migrate_multitrack_export

    row = migrate_multitrack_export(export_row)
    ws = _mix_export_workspace(row)
    local_path = str(row.get("local_path") or "").strip()
    storage_ref = str(row.get("storage_ref") or "").strip()
    return {
        "local_error": delete_recording_local(ws, local_path) if local_path else "",
        "cloud_error": delete_recording_cloud(storage_ref) if storage_ref else "",
    }


def tone_take_playback_status(tone_take: dict[str, Any], *, st: Any | None = None) -> str:
    from media_state import migrate_tone_take

    row = migrate_tone_take(tone_take)
    if row.get("deleted"):
        return PLAYBACK_METADATA_ONLY
    local_path = str(row.get("local_path") or "").strip()
    storage_ref = str(row.get("storage_ref") or "").strip()
    if not local_path and not storage_ref:
        cached = str(row.get("playback_status") or "").strip()
        if cached == PLAYBACK_UPLOAD_FAILED:
            return PLAYBACK_UPLOAD_FAILED
        return PLAYBACK_METADATA_ONLY

    ws = _tone_take_workspace(row)
    if local_path and _local_media_file_present(ws, local_path):
        return PLAYBACK_PLAYABLE
    if storage_ref and _cloud_storage_enabled():
        return PLAYBACK_PLAYABLE
    if storage_ref or local_path:
        return PLAYBACK_METADATA_ONLY
    return PLAYBACK_METADATA_ONLY


def _recording_workspace(recording: dict[str, Any]) -> str:
    row = migrate_uploaded_recording(recording)
    return str(row.get("workspace_id") or "daniel").strip() or "daniel"


def load_recording_audio(recording: dict[str, Any], *, st: Any | None = None) -> tuple[bytes | None, str]:
    """Resolve playable bytes from local_path and/or storage_ref (workspace-scoped)."""
    row = migrate_uploaded_recording(recording)
    current_ws = _resolve_workspace_id(st=st)
    rec_ws = _recording_workspace(row)
    if rec_ws != current_ws:
        return None, "workspace_mismatch"

    local_path = str(row.get("local_path") or "").strip()
    if local_path:
        path = recording_local_abs_path(rec_ws, local_path)
        if path.is_file() and path.stat().st_size > 0:
            try:
                data = path.read_bytes()
                record_cache_hit(st=st, bytes_count=len(data))
                return data, ""
            except Exception:
                pass

    storage_ref = str(row.get("storage_ref") or "").strip()
    if storage_ref:
        data, err = download_recording_cloud(storage_ref, st=st)
        if data:
            if local_path and not recording_local_abs_path(rec_ws, local_path).is_file():
                save_recording_local(
                    rec_ws,
                    str(row.get("recording_id") or ""),
                    data,
                    filename=str(row.get("filename") or ""),
                    mime_type=str(row.get("mime_type") or ""),
                )
            return data, ""
        if not local_path:
            return None, err or "missing_file"

    if local_path or storage_ref:
        return None, "missing_file"
    return None, "metadata_only"


def recording_playback_status(recording: dict[str, Any], *, st: Any | None = None) -> str:
    row = migrate_uploaded_recording(recording)
    if row.get("deleted"):
        return PLAYBACK_METADATA_ONLY
    local_path = str(row.get("local_path") or "").strip()
    storage_ref = str(row.get("storage_ref") or "").strip()
    if not local_path and not storage_ref:
        cached = str(row.get("playback_status") or "").strip()
        if cached == PLAYBACK_UPLOAD_FAILED:
            return PLAYBACK_UPLOAD_FAILED
        return PLAYBACK_METADATA_ONLY

    current_ws = _resolve_workspace_id(st=st)
    if _recording_workspace(row) != current_ws:
        return PLAYBACK_MISSING_FILE

    if local_path:
        path = recording_local_abs_path(_recording_workspace(row), local_path)
        if path.is_file() and path.stat().st_size > 0:
            return PLAYBACK_PLAYABLE

    if storage_ref:
        return PLAYBACK_PLAYABLE if _cloud_storage_enabled() else PLAYBACK_MISSING_FILE

    return PLAYBACK_MISSING_FILE


def track_media_relpath(
    multitrack_id: str,
    track_id: str,
    *,
    filename: str = "",
    mime_type: str = "",
) -> str:
    ext = _recording_extension(filename, mime_type)
    mid = str(multitrack_id or "").strip()
    tid = str(track_id or "").strip()
    return f"media/multitrack/{mid}/{tid}{ext}"


def _backing_version_name(version_fp: str = "") -> str:
    """``backing.wav`` (before MT-2) or ``backing-<fp>.wav`` - one file per distinct backing (MT-2).

    Only a plain hex fingerprint is accepted, so the name can never leave the project's folder.
    """
    fp = str(version_fp or "").strip().lower()
    if fp and 8 <= len(fp) <= 40 and all(ch in "0123456789abcdef" for ch in fp):
        return f"backing-{fp}.wav"
    return "backing.wav"


def backing_media_relpath(multitrack_id: str, version_fp: str = "") -> str:
    mid = str(multitrack_id or "").strip()
    return f"media/multitrack/{mid}/{_backing_version_name(version_fp)}"


def build_backing_supabase_object_key(
    user_id: str,
    workspace_id: str,
    multitrack_id: str,
    version_fp: str = "",
) -> str:
    uid = str(user_id or "local").strip() or "local"
    ws = str(workspace_id or "daniel").strip() or "daniel"
    mid = str(multitrack_id or "").strip()
    return f"{uid}/{ws}/multitrack/{mid}/{_backing_version_name(version_fp)}"


def build_track_supabase_object_key(
    user_id: str,
    workspace_id: str,
    multitrack_id: str,
    track_id: str,
    *,
    filename: str = "",
    mime_type: str = "",
) -> str:
    ext = _recording_extension(filename, mime_type)
    uid = str(user_id or "local").strip() or "local"
    ws = str(workspace_id or "daniel").strip() or "daniel"
    mid = str(multitrack_id or "").strip()
    tid = str(track_id or "").strip()
    return f"{uid}/{ws}/multitrack/{mid}/{tid}{ext}"


def verify_uploaded_object(client: Any, bucket: str, object_key: str, size: int) -> bool:
    """True only when the bucket lists this object at exactly ``size`` bytes."""
    folder, _, name = str(object_key).rpartition("/")
    try:
        items = client.storage.from_(bucket).list(folder, {"search": name, "limit": 20})
    except Exception:
        return False
    for item in items or []:
        if not isinstance(item, dict) or str(item.get("name") or "") != name:
            continue
        meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        try:
            return int(meta.get("size")) == int(size)
        except (TypeError, ValueError):
            return False
    return False


def persist_track_audio(
    st: Any | None,
    multitrack_id: str,
    track_id: str,
    audio: Any,
    *,
    filename: str = "",
    mime_type: str = "audio/wav",
    workspace_id: str | None = None,
) -> dict[str, Any]:
    """Save multitrack layer audio locally + cloud (same bucket as uploads)."""
    mid = str(multitrack_id or "").strip()
    tid = str(track_id or "").strip()
    ws = str(workspace_id or _resolve_workspace_id(st=st)).strip() or "daniel"
    data, audio_err = _validate_audio_bytes(audio)
    if not mid or not tid:
        return {"ok": False, "error": "missing_ids", "playback_status": PLAYBACK_UPLOAD_FAILED}
    if audio_err or data is None:
        return {
            "ok": False,
            "error": audio_err or "missing_audio",
            "playback_status": PLAYBACK_METADATA_ONLY,
        }

    rel = track_media_relpath(mid, tid, filename=filename, mime_type=mime_type)
    path = recording_local_abs_path(ws, rel)
    local_err = ""
    local_ok = False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        local_ok = path.is_file() and path.stat().st_size > 0
    except Exception as exc:
        local_err = str(exc)

    storage_ref = ""
    cloud_err = ""
    cloud_verified = False
    if _cloud_storage_enabled():
        client = _service_storage_client()
        if client is None:
            cloud_err = "cloud_client_unavailable"
        else:
            bucket = _media_bucket()
            object_key = build_track_supabase_object_key(
                _resolve_user_id(),
                ws,
                mid,
                tid,
                filename=filename,
                mime_type=mime_type,
            )
            try:
                client.storage.from_(bucket).upload(
                    object_key,
                    data,
                    file_options={"content-type": mime_type or "audio/wav", "upsert": "true"},
                )
                storage_ref = build_storage_ref(bucket, object_key)
            except Exception as exc:
                cloud_err = str(exc)
            if storage_ref:
                # An accepted upload is not yet a verified one: the object must be listed at the
                # size that was sent before the project may say it is saved to the account.
                cloud_verified = verify_uploaded_object(client, bucket, object_key, len(data))
                if not cloud_verified:
                    cloud_err = cloud_err or "upload_not_verified"

    if local_ok or storage_ref:
        return {
            "ok": True,
            "local_path": rel if local_ok else None,
            "storage_ref": storage_ref or None,
            "local_ok": local_ok,
            "cloud_ok": bool(storage_ref) and cloud_verified,
            "cloud_verified": bool(storage_ref) and cloud_verified,
            "local_error": local_err or None,
            "cloud_error": cloud_err or None,
            "playback_status": PLAYBACK_PLAYABLE,
        }
    return {
        "ok": False,
        "error": local_err or cloud_err or "persist_failed",
        "playback_status": PLAYBACK_UPLOAD_FAILED,
        "storage_error": local_err or cloud_err,
    }


def persist_backing_audio(
    st: Any | None,
    multitrack_id: str,
    audio: Any,
    *,
    workspace_id: str | None = None,
    version_fp: str = "",
) -> dict[str, Any]:
    """Save prepared monitor backing locally + cloud (same bucket as track layers).

    MT-2: with ``version_fp`` each distinct backing gets its own file (``backing-<fp>.wav``), so
    preparing a new backing never overwrites the audio an earlier take was recorded against.
    """
    mid = str(multitrack_id or "").strip()
    ws = str(workspace_id or _resolve_workspace_id(st=st)).strip() or "daniel"
    data, audio_err = _validate_audio_bytes(audio)
    if not mid:
        return {"ok": False, "error": "missing_multitrack_id", "playback_status": PLAYBACK_UPLOAD_FAILED}
    if audio_err or data is None:
        return {
            "ok": False,
            "error": audio_err or "missing_audio",
            "playback_status": PLAYBACK_METADATA_ONLY,
        }

    rel = backing_media_relpath(mid, version_fp)
    path = recording_local_abs_path(ws, rel)
    local_err = ""
    local_ok = False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        local_ok = path.is_file() and path.stat().st_size > 0
    except Exception as exc:
        local_err = str(exc)

    backing_verified = False
    storage_ref = ""
    cloud_err = ""
    if _cloud_storage_enabled():
        client = _service_storage_client()
        if client is None:
            cloud_err = "cloud_client_unavailable"
        else:
            bucket = _media_bucket()
            object_key = build_backing_supabase_object_key(_resolve_user_id(), ws, mid, version_fp)
            try:
                client.storage.from_(bucket).upload(
                    object_key,
                    data,
                    file_options={"content-type": "audio/wav", "upsert": "true"},
                )
                storage_ref = build_storage_ref(bucket, object_key)
            except Exception as exc:
                cloud_err = str(exc)
            if storage_ref:
                backing_verified = verify_uploaded_object(client, bucket, object_key, len(data))
                if not backing_verified:
                    cloud_err = cloud_err or "upload_not_verified"

    if local_ok or storage_ref:
        return {
            "ok": True,
            "local_path": rel if local_ok else None,
            "storage_ref": storage_ref or None,
            "local_ok": local_ok,
            "cloud_ok": bool(storage_ref) and backing_verified,
            "cloud_verified": bool(storage_ref) and backing_verified,
            "local_error": local_err or None,
            "cloud_error": cloud_err or None,
            "playback_status": PLAYBACK_PLAYABLE,
        }
    return {
        "ok": False,
        "error": local_err or cloud_err or "persist_failed",
        "playback_status": PLAYBACK_UPLOAD_FAILED,
        "storage_error": local_err or cloud_err,
    }


def backing_playback_status(
    session: dict[str, Any],
    *,
    session_workspace: str = "",
    st: Any | None = None,
) -> str:
    ws = str(session_workspace or session.get("workspace_id") or _resolve_workspace_id(st=st)).strip() or "daniel"
    local_path = str(session.get("backing_local_path") or "").strip()
    storage_ref = str(session.get("backing_storage_ref") or "").strip()
    if local_path and _track_local_exists(ws, local_path):
        return PLAYBACK_PLAYABLE
    if storage_ref:
        return PLAYBACK_PLAYABLE
    if local_path or storage_ref or session.get("backing_prepared_at"):
        return PLAYBACK_METADATA_ONLY
    return ""


def load_backing_audio(
    session: dict[str, Any],
    *,
    st: Any | None = None,
) -> tuple[bytes | None, str]:
    ws = str(session.get("workspace_id") or _resolve_workspace_id(st=st)).strip() or "daniel"
    local_path = str(session.get("backing_local_path") or "").strip()
    storage_ref = str(session.get("backing_storage_ref") or "").strip()

    if local_path:
        path = recording_local_abs_path(ws, local_path)
        if path.is_file() and path.stat().st_size > 0:
            record_cache_hit(st=st, bytes_count=path.stat().st_size)
            return path.read_bytes(), ""

    if storage_ref:
        data, err = download_recording_cloud(storage_ref, st=st)
        if data:
            if local_path:
                try:
                    path = recording_local_abs_path(ws, local_path)
                    if not path.is_file():
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(data)
                except Exception:
                    pass
            elif session.get("multitrack_id"):
                rel = backing_media_relpath(str(session.get("multitrack_id")))
                try:
                    path = recording_local_abs_path(ws, rel)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                except Exception:
                    pass
            return data, ""
        return None, err or "missing_file"

    if local_path or storage_ref:
        return None, "missing_file"
    return None, "metadata_only"


def _track_local_exists(workspace_id: str, local_path: str) -> bool:
    rel = str(local_path or "").strip()
    if not rel:
        return False
    path = recording_local_abs_path(workspace_id, rel)
    return path.is_file() and path.stat().st_size > 0


def track_playback_status(
    track: dict[str, Any],
    *,
    session_workspace: str = "",
    st: Any | None = None,
) -> str:
    """Status check without cloud download (egress-safe)."""
    if track.get("deleted"):
        return PLAYBACK_METADATA_ONLY
    local_path = str(track.get("local_path") or "").strip()
    storage_ref = str(track.get("storage_ref") or "").strip()
    if not local_path and not storage_ref:
        cached = str(track.get("playback_status") or "").strip()
        if cached == PLAYBACK_UPLOAD_FAILED:
            return PLAYBACK_UPLOAD_FAILED
        summary = track.get("analysis_summary") if isinstance(track.get("analysis_summary"), dict) else {}
        if summary.get("has_audio"):
            return PLAYBACK_METADATA_ONLY
        return ""

    ws = str(session_workspace or _resolve_workspace_id(st=st)).strip() or "daniel"
    current_ws = _resolve_workspace_id(st=st)
    if ws != current_ws:
        return PLAYBACK_MISSING_FILE

    if _track_local_exists(ws, local_path):
        return PLAYBACK_PLAYABLE
    if storage_ref:
        return PLAYBACK_PLAYABLE if _cloud_storage_enabled() else PLAYBACK_MISSING_FILE
    return PLAYBACK_MISSING_FILE


def load_track_audio(
    track: dict[str, Any],
    *,
    session: dict[str, Any] | None = None,
    st: Any | None = None,
) -> tuple[bytes | None, str]:
    """Lazy resolve track bytes — local first, then cloud download + cache."""
    sess = session if isinstance(session, dict) else {}
    ws = str(sess.get("workspace_id") or _resolve_workspace_id(st=st)).strip() or "daniel"
    current_ws = _resolve_workspace_id(st=st)
    if ws != current_ws:
        return None, "workspace_mismatch"

    local_path = str(track.get("local_path") or "").strip()
    if local_path:
        path = recording_local_abs_path(ws, local_path)
        if path.is_file() and path.stat().st_size > 0:
            try:
                data = path.read_bytes()
                record_cache_hit(st=st, bytes_count=len(data))
                return data, ""
            except Exception:
                pass

    storage_ref = str(track.get("storage_ref") or "").strip()
    if storage_ref:
        data, err = download_recording_cloud(storage_ref, st=st)
        if data:
            if local_path:
                try:
                    path = recording_local_abs_path(ws, local_path)
                    if not path.is_file():
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(data)
                except Exception:
                    pass
            elif sess.get("multitrack_id") and track.get("track_id"):
                rel = track_media_relpath(
                    str(sess.get("multitrack_id")),
                    str(track.get("track_id")),
                    filename=str(track.get("name") or ""),
                )
                try:
                    path = recording_local_abs_path(ws, rel)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                except Exception:
                    pass
            return data, ""
        return None, err or "missing_file"

    if local_path or storage_ref:
        return None, "missing_file"
    return None, "metadata_only"


def delete_track_files(
    track: dict[str, Any],
    *,
    session_workspace: str = "",
    st: Any | None = None,
) -> dict[str, str]:
    ws = str(session_workspace or _resolve_workspace_id(st=st)).strip() or "daniel"
    local_err = delete_recording_local(ws, str(track.get("local_path") or ""))
    cloud_err = delete_recording_cloud(str(track.get("storage_ref") or ""))
    return {"local_error": local_err, "cloud_error": cloud_err}


def multitrack_session_file_refs(session: dict[str, Any]) -> set[str]:
    """Every stored file a project row points at (tracks, mix, backing and its versions)."""
    refs: set[str] = set()
    if not isinstance(session, dict) or session.get("deleted"):
        return refs
    for track in session.get("tracks") or []:
        if isinstance(track, dict):
            for key in ("local_path", "storage_ref"):
                if str(track.get(key) or "").strip():
                    refs.add(str(track.get(key)).strip())
    for key in ("mix_storage_ref", "mix_local_path", "backing_storage_ref", "backing_local_path"):
        if str(session.get(key) or "").strip():
            refs.add(str(session.get(key)).strip())
    versions = session.get("backing_versions") if isinstance(session.get("backing_versions"), dict) else {}
    for v in versions.values():
        if isinstance(v, dict):
            for key in ("storage_ref", "local_path"):
                if str(v.get(key) or "").strip():
                    refs.add(str(v.get(key)).strip())
    return refs


def delete_multitrack_session_files(
    session: dict[str, Any], *, st: Any | None = None, keep_refs: frozenset[str] = frozenset()
) -> None:
    """Delete a project's stored files - except any in ``keep_refs`` (another project uses them)."""
    from media_state import migrate_multitrack_session

    row = migrate_multitrack_session(session)
    ws = str(row.get("workspace_id") or "daniel").strip()
    keep = {str(r).strip() for r in (keep_refs or ()) if str(r).strip()}
    for track in row.get("tracks") or []:
        if isinstance(track, dict):
            mine = dict(track)
            for key in ("local_path", "storage_ref"):
                if str(mine.get(key) or "").strip() in keep:
                    mine[key] = ""
            delete_track_files(mine, session_workspace=ws, st=st)
    mix_ref = str(row.get("mix_storage_ref") or "").strip()
    if mix_ref and mix_ref not in keep:
        delete_recording_cloud(mix_ref)
    mix_local = str(row.get("mix_local_path") or "").strip()
    if mix_local and mix_local not in keep:
        delete_recording_local(ws, mix_local)
    backing_ref = str(row.get("backing_storage_ref") or "").strip()
    if backing_ref and backing_ref not in keep:
        delete_recording_cloud(backing_ref)
    backing_local = str(row.get("backing_local_path") or "").strip()
    if backing_local and backing_local not in keep:
        delete_recording_local(ws, backing_local)
    # MT-2: the project's other stored backing versions - only files in THIS project's own folder,
    # so an explicit Delete project can never remove audio another project refers to.
    mid = str(row.get("multitrack_id") or "").strip()
    versions = row.get("backing_versions") if isinstance(row.get("backing_versions"), dict) else {}
    own_prefix = f"/multitrack/{mid}/" if mid else ""
    for refs in versions.values():
        if not isinstance(refs, dict) or not own_prefix:
            continue
        ref = str(refs.get("storage_ref") or "").strip()
        if ref and ref != backing_ref and own_prefix in ref and ref not in keep:
            delete_recording_cloud(ref)
        local = str(refs.get("local_path") or "").strip()
        if local and local != backing_local and local.startswith(f"media{own_prefix}") and local not in keep:
            delete_recording_local(ws, local)


def delete_recording_files(recording: dict[str, Any], *, st: Any | None = None) -> dict[str, str]:
    row = migrate_uploaded_recording(recording)
    ws = _recording_workspace(row)
    local_err = delete_recording_local(ws, str(row.get("local_path") or ""))
    cloud_err = delete_recording_cloud(str(row.get("storage_ref") or ""))
    return {"local_error": local_err, "cloud_error": cloud_err}


def playback_status_label(status: str) -> str:
    mapping = {
        PLAYBACK_PLAYABLE: "Playable",
        PLAYBACK_METADATA_ONLY: "Metadata only",
        PLAYBACK_MISSING_FILE: "Missing file",
        PLAYBACK_UPLOAD_FAILED: "Upload failed",
    }
    return mapping.get(str(status or "").strip(), str(status or "Unknown"))
