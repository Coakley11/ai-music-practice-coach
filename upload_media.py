"""Prepare uploaded audio/video files for the recording analysis pipeline."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

# Canonical Upload-compatible recording types (SSOT for pickers, chips, validation).
# Keep this list in sync with visible Upload format copy — do not fork a second list.
UPLOAD_AUDIO_FILE_TYPES: list[str] = [
    "wav",
    "mp3",
    "m4a",
    "mp4",
    "mov",
    "ogg",
    "flac",
]
UPLOAD_AUDIO_FILE_TYPES_SET = frozenset(UPLOAD_AUDIO_FILE_TYPES)
# Alias used by existing Streamlit call sites.
UPLOAD_ACCEPT_TYPES = list(UPLOAD_AUDIO_FILE_TYPES)

# Canonical recording Upload size limit (MB). Keep aligned with
# ``.streamlit/config.toml`` → ``server.maxUploadSize`` and any
# ``st.file_uploader(..., max_upload_size=...)`` call sites.
UPLOAD_MAX_SIZE_MB = 500
UPLOAD_MAX_SIZE_BYTES = UPLOAD_MAX_SIZE_MB * 1024 * 1024

# Practice reference documents (My Uploaded Melodies) - sheet music, licks, exercises and
# notes a musician keeps beside a song. A separate list from the recording types above:
# these go to a different store and are never fed to the analysis pipeline.
#: PDFs plus what a phone camera and a screenshot actually produce. HEIC/HEIF are included
#: because an iPhone photograph is HEIC by default, and asking a musician to convert a picture of
#: a page before they can keep it beside the song is work the app should be doing.
UPLOAD_DOCUMENT_FILE_TYPES: list[str] = ["pdf", "jpg", "jpeg", "png", "heic", "heif", "musicxml", "xml", "mxl"]
#: MusicXML (AMI phase 2, Stage D): structured notation AMI can actually read. Accepted only when the CONTENT is MusicXML.
UPLOAD_DOCUMENT_MUSICXML_TYPES_SET = frozenset({"musicxml", "xml", "mxl"})
UPLOAD_DOCUMENT_FILE_TYPES_SET = frozenset(UPLOAD_DOCUMENT_FILE_TYPES)
UPLOAD_DOCUMENT_IMAGE_TYPES_SET = frozenset({"jpg", "jpeg", "png", "heic", "heif"})

#: The first bytes of each accepted format. The type a file IS matters more than the type its
#: name claims: the private cloud store refuses an upload whose declared MIME type is not one it
#: allows, so a .png that is really a JPEG must be declared as a JPEG.
_DOCUMENT_MAGIC: tuple[tuple[bytes, str], ...] = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)
_DOCUMENT_MIME_BY_EXTENSION: dict[str, str] = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "heic": "image/heic",
    "heif": "image/heif",
}


def document_mime_type(data: Any = None, *, filename: str = "") -> str:
    """The MIME type of a reference, from its CONTENT first and its name second.

    Returns "" when neither the bytes nor the name identify an accepted format, so a caller can
    refuse the file rather than guess at it.
    """
    blob = bytes(data or b"")[:32]
    for prefix, mime in _DOCUMENT_MAGIC:
        if blob.startswith(prefix):
            return mime
    # HEIC/HEIF carry their brand inside an ISO-BMFF box rather than at byte 0.
    if len(blob) >= 12 and blob[4:8] == b"ftyp":
        brand = blob[8:12]
        if brand in (b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis"):
            return "image/heic"
        if brand in (b"mif1", b"msf1", b"heif"):
            return "image/heif"
    # MusicXML by content (a score-partwise XML, or a .mxl zip holding one) - never by its name alone.
    try:
        from music_coach_ami.musicxml_import import sniff_mime

        sniffed = sniff_mime(data)
        if sniffed:
            return sniffed
    except Exception:
        pass
    ext = file_extension(filename).lstrip(".")
    return _DOCUMENT_MIME_BY_EXTENSION.get(ext, "")


def is_document_musicxml_mime(mime_type: Any) -> bool:
    return str(mime_type or "").strip().lower() in ("application/vnd.recordare.musicxml+xml", "application/vnd.recordare.musicxml")


def is_document_image_mime(mime_type: Any) -> bool:
    return str(mime_type or "").strip().lower().startswith("image/")


#: A photographed page is one big image; a phone's 48 MP sensor is the largest a musician will
#: send. Above this a "photo" is a decompression bomb or a scan at a resolution nobody can read on a
#: screen anyway, and decoding it would hold hundreds of MB on the server.
DOCUMENT_MAX_IMAGE_PIXELS = 50_000_000

_HEIF_READY: bool | None = None


def heif_support() -> bool:
    """True when HEIC/HEIF photos can be decoded here (``pillow-heif`` installed and registered).

    Registered once. Without it a HEIC photo is still kept exactly as uploaded; it just cannot be
    drawn by the server, and the viewer says so and offers the file instead.
    """
    global _HEIF_READY
    if _HEIF_READY is None:
        try:
            import pillow_heif  # type: ignore[import-not-found]

            pillow_heif.register_heif_opener()
            _HEIF_READY = True
        except Exception:
            _HEIF_READY = False
    return bool(_HEIF_READY)


def document_mime_types_accepted() -> tuple[str, ...]:
    """Every MIME type a saved reference can legitimately carry.

    Named here so the one list serves the uploader, the cloud upload and anything that has to
    state which types the private store must allow.
    """
    return tuple(dict.fromkeys(list(_DOCUMENT_MIME_BY_EXTENSION.values())
                               + ["application/vnd.recordare.musicxml+xml", "application/vnd.recordare.musicxml"]))

# A page of sheet music is a fraction of a recording, and the limit is what a musician is
# told, so it is stated here with the rest rather than at a call site. It must stay at or
# below ``server.maxUploadSize`` (currently 500 MB) - Streamlit rejects anything larger
# before this code ever runs, and a limit above it could never be enforced.
# Override with MUSIC_DOCUMENT_MAX_SIZE_MB.
#
# Raised from 25 MB to 50 MB: a photographed page of sheet music is bigger than a generated one. A
# 26.5 MB scan was refused by a limit the musician was never shown - the pages that state a limit
# advertise the 500 MB RECORDING limit above, which belongs to audio and never applied here. 50 MB
# covers a multi-page phone scan while staying far below the server ceiling, and the work a document
# can cause stays bounded by DOCUMENT_MAX_PAGES and DOCUMENT_MAX_RENDER_PIXELS, because a byte limit
# never bounded rendering.
_DOCUMENT_MAX_SIZE_MB_DEFAULT = 50


def _document_max_size_mb() -> int:
    import os

    try:
        value = int(str(os.environ.get("MUSIC_DOCUMENT_MAX_SIZE_MB") or "").strip() or 0)
    except ValueError:
        value = 0
    if value <= 0:
        value = _DOCUMENT_MAX_SIZE_MB_DEFAULT
    return min(value, UPLOAD_MAX_SIZE_MB)


DOCUMENT_MAX_SIZE_MB = _document_max_size_mb()
DOCUMENT_MAX_SIZE_BYTES = DOCUMENT_MAX_SIZE_MB * 1024 * 1024

# A byte limit is not a work limit. A small PDF can declare thousands of pages, or one
# page metres across, and rendering either will exhaust memory on the server rather than
# in the browser that asked for it. These bound the work, not the file.
#
# 500 pages is far more than any practice reference and still cheap to page through;
# 4 megapixels is roughly A4 at 170 dpi, which reads comfortably on a laptop and is
# about 12 MB of uncompressed pixels before PNG encoding.
DOCUMENT_MAX_PAGES = 500
DOCUMENT_MAX_RENDER_PIXELS = 4_000_000


def _mb(num_bytes: Any) -> float:
    try:
        return max(0.0, float(num_bytes or 0)) / (1024 * 1024)
    except (TypeError, ValueError):
        return 0.0


def document_limit_caption() -> str:
    """The limit, stated before the musician picks a file.

    Said out loud because it was not: the panel showed no limit at all, so a refusal looked
    arbitrary, and the only figure visible anywhere was the 500 MB recording limit, which does not
    apply to documents. Reads the configured value, so an override changes this text too.
    """
    return (
        "Upload sheet music, photographs, screenshots or PDFs — PDF, JPG, PNG or HEIC, "
        f"maximum {DOCUMENT_MAX_SIZE_MB} MB per file. MusicXML (.musicxml, .xml, .mxl, up to 3 MB) "
        "can also be analyzed by AMI."
    )


def document_too_large_message(actual_bytes: Any, *, filename: str = "") -> str:
    """Both numbers, when a document is refused for its size.

    "That file is too large." told the musician nothing: not how large their file was, not what the
    limit is, and not whether they were close. This states both, from the same configured value the
    check uses, so the message can never disagree with the rule.
    """
    who = str(filename or "").strip()
    subject = f"**{who}** is" if who else "This file is"
    return (
        f"{subject} {_mb(actual_bytes):.1f} MB. The maximum allowed document size is "
        f"{DOCUMENT_MAX_SIZE_MB} MB."
    )

VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".m4v", ".avi"})
AUDIO_EXTENSIONS = frozenset({".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aac", ".webm"})

VIDEO_EXTRACTION_UNAVAILABLE_MSG = (
    "Could not extract audio from this video on the server. "
    "Try a shorter clip or a different MP4/MOV file."
)
UNSUPPORTED_UPLOAD_TYPE_MSG = (
    "Unsupported file type. Upload one of: "
    + ", ".join(t.upper() for t in UPLOAD_AUDIO_FILE_TYPES)
    + "."
)


class VideoExtractionError(Exception):
    """Video could not be converted to analysis audio — includes diagnostics."""

    def __init__(self, message: str, *, meta: dict[str, Any]) -> None:
        super().__init__(message)
        self.meta = meta


class UnsupportedUploadTypeError(ValueError):
    """Filename extension is outside the canonical Upload accept list."""

    def __init__(self, message: str, *, filename: str = "", extension: str = "") -> None:
        super().__init__(message)
        self.filename = filename
        self.extension = extension


def file_extension(filename: str) -> str:
    name = str(filename or "").strip().lower()
    if "." not in name:
        return ""
    return "." + name.rsplit(".", 1)[-1]


def upload_format_labels() -> tuple[str, ...]:
    """Human-facing format chips (WAV, MP3, …) from the canonical accept list."""
    return tuple(ext.upper() for ext in UPLOAD_AUDIO_FILE_TYPES)


def upload_max_size_caption() -> str:
    """Visible Upload size-limit copy — must match ``UPLOAD_MAX_SIZE_MB``."""
    return f"Maximum file size: {UPLOAD_MAX_SIZE_MB} MB"


def is_accepted_upload_filename(filename: str, *, allow_missing_extension: bool = True) -> bool:
    """True when the filename uses a canonical Upload type (or has no extension)."""
    ext = file_extension(filename).lstrip(".")
    if not ext:
        return bool(allow_missing_extension)
    return ext in UPLOAD_AUDIO_FILE_TYPES_SET


def validate_upload_filename(filename: str, *, allow_missing_extension: bool = True) -> str:
    """Return a normalized filename or raise UnsupportedUploadTypeError."""
    name = str(filename or "upload.wav").strip() or "upload.wav"
    if not is_accepted_upload_filename(name, allow_missing_extension=allow_missing_extension):
        ext = file_extension(name) or "(none)"
        raise UnsupportedUploadTypeError(
            UNSUPPORTED_UPLOAD_TYPE_MSG,
            filename=name,
            extension=ext,
        )
    return name


def is_video_filename(filename: str) -> bool:
    return file_extension(filename) in VIDEO_EXTENSIONS


def is_audio_filename(filename: str) -> bool:
    ext = file_extension(filename)
    return ext in AUDIO_EXTENSIONS or ext == ""


def _resolve_ffmpeg_exe() -> tuple[str, str]:
    """
    Resolve an ffmpeg executable for this deployment.

    Returns (path, backend) where backend is ``system`` or ``imageio-ffmpeg``.
    """
    system = shutil.which("ffmpeg")
    if system:
        return system, "system"
    try:
        import imageio_ffmpeg

        bundled = str(imageio_ffmpeg.get_ffmpeg_exe() or "").strip()
        if bundled and Path(bundled).is_file():
            return bundled, "imageio-ffmpeg"
    except Exception:
        pass
    return "", ""


def _ffmpeg_version_line(ffmpeg_exe: str) -> str:
    if not ffmpeg_exe:
        return ""
    try:
        proc = subprocess.run(
            [ffmpeg_exe, "-version"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        text = (proc.stdout or proc.stderr or "").strip()
        return text.splitlines()[0].strip() if text else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def ffmpeg_status() -> dict[str, Any]:
    ffmpeg_exe, backend = _resolve_ffmpeg_exe()
    ffprobe = shutil.which("ffprobe")
    return {
        "ffmpeg_detected": bool(ffmpeg_exe),
        "ffmpeg_path": ffmpeg_exe,
        "ffmpeg_backend": backend or "none",
        "ffmpeg_version": _ffmpeg_version_line(ffmpeg_exe),
        "ffprobe_detected": bool(ffprobe),
        "ffprobe_path": ffprobe or "",
    }


def _duration_from_ffmpeg_stderr(stderr: str) -> float | None:
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr or "")
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _probe_duration_seconds(path: str, ffmpeg_exe: str) -> float | None:
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            proc = subprocess.run(
                [
                    ffprobe,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    path,
                ],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            if proc.returncode == 0:
                return float(str(proc.stdout).strip())
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    if ffmpeg_exe:
        try:
            proc = subprocess.run(
                [ffmpeg_exe, "-hide_banner", "-i", path],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            return _duration_from_ffmpeg_stderr(proc.stderr or proc.stdout or "")
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None


def _extract_with_ffmpeg(video_path: str, wav_path: str, *, ffmpeg_exe: str) -> None:
    if not ffmpeg_exe:
        raise RuntimeError("ffmpeg_not_found")
    proc = subprocess.run(
        [
            ffmpeg_exe,
            "-y",
            "-i",
            video_path,
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "44100",
            "-ac",
            "1",
            wav_path,
        ],
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "ffmpeg failed").strip()
        raise RuntimeError(err[-500:] if len(err) > 500 else err)


def _extract_with_librosa(video_path: str, wav_path: str) -> tuple[float, int]:
    import librosa
    import soundfile as sf

    y, sr = librosa.load(video_path, sr=44100, mono=True)
    sf.write(wav_path, y, sr, subtype="PCM_16")
    return float(len(y) / max(1, sr)), int(sr)


def _base_video_meta(filename: str, video_bytes: bytes) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "was_video": True,
        "source_filename": filename,
        "ok": False,
        "file_type": file_extension(filename) or "unknown",
        "file_size_bytes": len(video_bytes),
    }
    meta.update(ffmpeg_status())
    return meta


def extract_audio_from_video(video_bytes: bytes, filename: str) -> tuple[bytes, dict[str, Any]]:
    """Extract mono WAV audio from a video container."""
    ext = file_extension(filename) or ".mp4"
    meta = _base_video_meta(filename, video_bytes)
    ffmpeg_exe, ffmpeg_backend = _resolve_ffmpeg_exe()
    meta["ffmpeg_backend"] = ffmpeg_backend or "none"
    video_path = ""
    wav_path = ""
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp.write(video_bytes)
            video_path = tmp.name
        meta["video_duration_sec"] = _probe_duration_seconds(video_path, ffmpeg_exe)

        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as wav_tmp:
            wav_path = wav_tmp.name

        audio_duration: float | None = None
        sample_rate = 44100
        extraction_errors: list[str] = []

        if ffmpeg_exe:
            try:
                meta["failed_step"] = "ffmpeg_extract"
                _extract_with_ffmpeg(video_path, wav_path, ffmpeg_exe=ffmpeg_exe)
                meta["extractor"] = f"ffmpeg ({ffmpeg_backend})"
                audio_duration = _probe_duration_seconds(wav_path, ffmpeg_exe)
            except RuntimeError as ffmpeg_exc:
                if str(ffmpeg_exc) == "ffmpeg_not_found":
                    extraction_errors.append("ffmpeg_not_found")
                else:
                    extraction_errors.append(str(ffmpeg_exc))
                    meta["ffmpeg_error"] = str(ffmpeg_exc)

        if meta.get("extractor") is None:
            try:
                meta["failed_step"] = "librosa_load"
                audio_duration, sample_rate = _extract_with_librosa(video_path, wav_path)
                meta["extractor"] = "librosa"
            except Exception as librosa_exc:
                extraction_errors.append(str(librosa_exc))
                meta["librosa_error"] = str(librosa_exc)

        if meta.get("extractor") is None:
            meta["failed_step"] = "ffmpeg_missing" if not ffmpeg_exe else "all_backends_failed"
            meta["extraction_errors"] = extraction_errors
            if not ffmpeg_exe:
                raise VideoExtractionError(VIDEO_EXTRACTION_UNAVAILABLE_MSG, meta=meta)
            raise VideoExtractionError(
                "Could not extract audio from this video file. "
                "The file may have no usable audio track — try a different MP4/MOV, "
                "or re-export with an audio track.",
                meta=meta,
            )

        wav_bytes = Path(wav_path).read_bytes()
        if not wav_bytes or len(wav_bytes) < 44:
            meta["failed_step"] = meta.get("failed_step") or "empty_output"
            raise VideoExtractionError(
                "Extracted audio was empty. Try a different video file.",
                meta=meta,
            )
        meta["ok"] = True
        meta["audio_duration_sec"] = audio_duration
        meta["sample_rate"] = sample_rate
        meta["extracted_wav_bytes"] = len(wav_bytes)
        meta["extraction_success"] = True
        return wav_bytes, meta
    except VideoExtractionError:
        meta["extraction_success"] = False
        raise
    except Exception as exc:
        meta.setdefault("failed_step", "unexpected")
        meta["error"] = str(exc)
        meta["extraction_success"] = False
        raise VideoExtractionError(
            "Could not extract audio from this video file.",
            meta=meta,
        ) from exc
    finally:
        for path in (video_path, wav_path):
            if path:
                try:
                    Path(path).unlink(missing_ok=True)
                except OSError:
                    pass


def prepare_upload_for_analysis(
    file_bytes: bytes,
    filename: str,
) -> tuple[bytes, str, dict[str, Any]]:
    """Return audio bytes, analysis filename, and metadata for UI messaging.

    Video containers (MP4/MOV/…) are decoded to mono WAV. Unsupported extensions
    raise ``UnsupportedUploadTypeError`` with a clear validation message.
    """
    name = validate_upload_filename(filename)
    if not is_video_filename(name):
        return file_bytes, name, {"was_video": False, "ok": True, "source_filename": name}

    wav_bytes, meta = extract_audio_from_video(file_bytes, name)
    stem = Path(name).stem or "upload"
    return wav_bytes, f"{stem}.wav", meta


def prepare_multitrack_track_payload(
    file_bytes: bytes,
    filename: str,
    *,
    instrument: str = "",
) -> dict[str, Any]:
    """Normalize one Multitrack upload (including MP4/MOV extraction) for analysis."""
    data, name, meta = prepare_upload_for_analysis(file_bytes, filename)
    return {
        "name": name,
        "filename": name,
        "bytes": data,
        "instrument": str(instrument or "").strip(),
        "source_filename": str(meta.get("source_filename") or filename),
        "upload_meta": meta,
    }


class PreparedUpload:
    """Minimal file-like object for Streamlit upload / analysis handlers."""

    def __init__(self, data: bytes, name: str, *, meta: dict[str, Any] | None = None) -> None:
        self._data = data
        self.name = name
        self.meta = meta or {}

    def getvalue(self) -> bytes:
        return self._data

    def read(self) -> bytes:
        return self._data

    @classmethod
    def from_uploaded(cls, uploaded: Any) -> "PreparedUpload":
        raw = uploaded.getvalue()
        raw_name = str(getattr(uploaded, "name", None) or "recording.wav")
        data, name, meta = prepare_upload_for_analysis(raw, raw_name)
        return cls(data, name, meta=meta)
