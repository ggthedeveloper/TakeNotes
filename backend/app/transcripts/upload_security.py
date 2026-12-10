"""Content-based file validation and secure non-public upload storage."""

import contextlib
import io
import os
import re
import wave
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from app.core.exceptions import BadRequestError
from app.transcripts.contracts import TranscriptSegmentContract
from app.transcripts.subtitle_parser import parse_plain_text_transcript, parse_srt, parse_vtt

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_EXECUTABLE_PREFIXES = (b"MZ", b"\x7fELF", b"#!", b"%PDF-", b"PK\x03\x04")

_ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".mp4", ".ogg", ".webm", ".flac"}


@dataclass(frozen=True)
class StoredAudioFile:
    """Metadata describing a validated, securely stored audio upload."""

    stored_path: str
    sanitized_filename: str
    detected_format: str
    size_bytes: int
    duration_seconds: float | None = None


def sanitize_filename(filename: str | None) -> str:
    """Strip directory traversal components and unsafe characters from a filename."""
    base = Path(filename or "upload").name.strip()
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned[:120] or "upload"


def _detect_audio_format(raw_bytes: bytes) -> str | None:
    if len(raw_bytes) < 12:
        return None
    if raw_bytes.startswith(b"ID3") or (
        raw_bytes[0] == 0xFF and (raw_bytes[1] & 0xE0) == 0xE0
    ):
        return "mp3"
    if raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE":
        return "wav"
    if raw_bytes[4:8] == b"ftyp":
        return "m4a"
    if raw_bytes.startswith(b"OggS"):
        return "ogg"
    if raw_bytes.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    if raw_bytes.startswith(b"fLaC"):
        return "flac"
    return None


def _inspect_wav_duration(raw_bytes: bytes) -> float | None:
    try:
        with wave.open(io.BytesIO(raw_bytes), "rb") as wav_file:
            frames = wav_file.getnframes()
            rate = wav_file.getframerate()
            if rate > 0:
                return round(frames / float(rate), 2)
    except wave.Error as exc:
        raise BadRequestError("Corrupted or invalid WAV audio file.") from exc
    return None


def validate_and_decode_subtitle(
    raw_bytes: bytes,
    *,
    filename: str | None,
    max_bytes: int,
) -> tuple[str, list[TranscriptSegmentContract], str]:
    """Validate subtitle file content (not just extension) and parse segments.

    Returns (source_method, segments, decoded_text).
    """
    if not raw_bytes:
        raise BadRequestError("Uploaded subtitle file is empty.")
    if len(raw_bytes) > max_bytes:
        raise BadRequestError(
            f"Subtitle file exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB."
        )
    if b"\x00" in raw_bytes or any(raw_bytes.startswith(sig) for sig in _EXECUTABLE_PREFIXES):
        raise BadRequestError("Uploaded subtitle file appears to be binary or executable.")

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise BadRequestError("Subtitle file must be valid UTF-8 text.") from exc

    stripped = text.lstrip()
    ext = Path(sanitize_filename(filename)).suffix.lower()

    if stripped.startswith("WEBVTT"):
        segments = parse_vtt(text)
        return "subtitle_upload_vtt", segments, text

    if ext == ".vtt":
        # Will raise clear missing WEBVTT header error
        segments = parse_vtt(text)
        return "subtitle_upload_vtt", segments, text

    # Default content check for SRT
    segments = parse_srt(text)
    return "subtitle_upload_srt", segments, text


def validate_and_decode_manual_transcript(
    raw_bytes: bytes,
    *,
    filename: str | None,
    max_bytes: int,
    format_hint: str = "auto",
) -> tuple[str, list[TranscriptSegmentContract], str]:
    """Validate and parse manual SRT, WebVTT, or plain-text transcripts safely."""
    if not raw_bytes:
        raise BadRequestError("Transcript content cannot be empty.")
    if len(raw_bytes) > max_bytes:
        raise BadRequestError(
            f"Transcript exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB."
        )
    if b"\x00" in raw_bytes or any(raw_bytes.startswith(sig) for sig in _EXECUTABLE_PREFIXES):
        raise BadRequestError("Transcript input appears to be binary or executable.")

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise BadRequestError("Transcript content must be valid UTF-8 text.") from exc

    stripped = text.lstrip()
    ext = Path(sanitize_filename(filename)).suffix.lower() if filename else ""
    hint = (format_hint or "auto").strip().lower()

    if hint == "vtt" or (hint == "auto" and (stripped.startswith("WEBVTT") or ext == ".vtt")):
        segments = parse_vtt(text)
        return "manual_transcript_vtt", segments, text

    if hint == "srt" or (hint == "auto" and (ext == ".srt" or "-->" in text)):
        segments = parse_srt(text)
        return "manual_transcript_srt", segments, text

    segments = parse_plain_text_transcript(text)
    return "manual_transcript_text", segments, text


def validate_and_store_audio(
    raw_bytes: bytes,
    *,
    filename: str | None,
    max_bytes: int,
    max_duration_seconds: int,
    storage_dir: str,
) -> StoredAudioFile:
    """Validate audio magic bytes, size, and duration; persist outside web root."""
    if not raw_bytes:
        raise BadRequestError("Uploaded audio file is empty.")
    if len(raw_bytes) > max_bytes:
        raise BadRequestError(
            f"Audio file exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB."
        )
    if any(raw_bytes.startswith(sig) for sig in _EXECUTABLE_PREFIXES):
        raise BadRequestError("Executable or archive files are not permitted.")

    detected_fmt = _detect_audio_format(raw_bytes)
    if detected_fmt is None:
        raise BadRequestError(
            "Unsupported or unrecognized audio file content. "
            "Supported formats: MP3, WAV, M4A, OGG, WEBM, FLAC."
        )

    duration_seconds: float | None = None
    if detected_fmt == "wav":
        duration_seconds = _inspect_wav_duration(raw_bytes)
        if duration_seconds is not None and duration_seconds > max_duration_seconds:
            raise BadRequestError(
                f"Audio duration ({duration_seconds:.0f}s) exceeds maximum allowed "
                f"limit ({max_duration_seconds}s)."
            )

    clean_name = sanitize_filename(filename)
    ext = Path(clean_name).suffix.lower()
    if ext not in _ALLOWED_AUDIO_EXTENSIONS:
        ext = f".{detected_fmt}"

    root_dir = Path(storage_dir).resolve()
    audio_dir = (root_dir / "audio").resolve()
    if root_dir not in audio_dir.parents:
        raise BadRequestError("Invalid upload storage directory configuration.")
    audio_dir.mkdir(parents=True, exist_ok=True)

    target_name = f"{uuid4().hex}{ext}"
    target_path = (audio_dir / target_name).resolve()
    if audio_dir not in target_path.parents:
        raise BadRequestError("Invalid target upload path.")

    target_path.write_bytes(raw_bytes)
    with contextlib.suppress(OSError):
        os.chmod(target_path, 0o600)

    return StoredAudioFile(
        stored_path=str(target_path),
        sanitized_filename=clean_name,
        detected_format=detected_fmt,
        size_bytes=len(raw_bytes),
        duration_seconds=duration_seconds,
    )


def safe_delete_stored_file(file_path: str | None, *, storage_dir: str) -> None:
    """Safely delete a stored upload file only if it resides inside storage_dir."""
    if not file_path:
        return
    try:
        root_dir = Path(storage_dir).resolve()
        candidate = Path(file_path).resolve()
        if root_dir in candidate.parents and candidate.is_file():
            candidate.unlink()
    except OSError:
        pass
