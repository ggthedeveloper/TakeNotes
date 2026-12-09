"""Tests for transcript interfaces, SRT/VTT parsing, and secure file uploads."""

import io
import wave
from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.core.exceptions import BadRequestError
from app.transcripts.subtitle_parser import (
    format_transcript_srt,
    format_transcript_vtt,
    parse_srt,
    parse_vtt,
)
from app.transcripts.upload_security import (
    safe_delete_stored_file,
    sanitize_filename,
    validate_and_decode_subtitle,
    validate_and_store_audio,
)
from app.transcripts.youtube_captions import OfficialYouTubeCaptionSource


def _make_valid_wav_bytes(duration_seconds: float = 0.2) -> bytes:
    buf = io.BytesIO()
    sample_rate = 8000
    frames = int(sample_rate * duration_seconds)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * frames)
    return buf.getvalue()


def test_parse_srt_and_vtt_with_formatting() -> None:
    srt = (
        "1\n"
        "00:00:01,000 --> 00:00:04,500\n"
        "Welcome to <i>Linear Algebra</i>.\n\n"
        "2\n"
        "00:00:05,000 --> 00:00:08,250\n"
        "Today we cover matrices.\n"
    )
    segs_srt = parse_srt(srt)
    assert len(segs_srt) == 2
    assert segs_srt[0].start_time == 1.0
    assert segs_srt[0].end_time == 4.5
    assert segs_srt[0].text == "Welcome to Linear Algebra."
    assert segs_srt[1].sequence_number == 2

    vtt = (
        "\ufeffWEBVTT\n\n"
        "NOTE comment block\n\n"
        "00:01.000 --> 00:04.500 align:start\n"
        "<c>Eigenvalues</c> and eigenvectors.\n"
    )
    segs_vtt = parse_vtt(vtt)
    assert len(segs_vtt) == 1
    assert segs_vtt[0].start_time == 1.0
    assert segs_vtt[0].text == "Eigenvalues and eigenvectors."

    assert "00:00:01,000 --> 00:00:04,500" in format_transcript_srt(segs_srt)
    assert format_transcript_vtt(segs_vtt).startswith("WEBVTT")


def test_subtitle_timestamp_and_content_validation() -> None:
    # End time before start time
    bad_ts = "1\n00:00:10,000 --> 00:00:05,000\nInvalid timing\n"
    with pytest.raises(BadRequestError, match="precedes start_time"):
        parse_srt(bad_ts)

    # Missing WEBVTT header
    with pytest.raises(BadRequestError, match="WEBVTT"):
        parse_vtt("00:00:01.000 --> 00:00:02.000\nMissing header\n")

    # Executable payload disguised with .srt extension
    with pytest.raises(BadRequestError, match="binary or executable"):
        validate_and_decode_subtitle(
            b"MZ\x90\x00\x03\x00\x00\x00",
            filename="../../evil.srt",
            max_bytes=1024 * 1024,
        )


def test_audio_upload_magic_bytes_sanitization_and_cleanup(tmp_path: Path) -> None:
    # Reject plain text disguised as .mp3
    with pytest.raises(BadRequestError, match="Unsupported or unrecognized audio"):
        validate_and_store_audio(
            b"not actually audio content at all",
            filename="../../fake.mp3",
            max_bytes=1024 * 1024,
            max_duration_seconds=3600,
            storage_dir=str(tmp_path),
        )

    # Accept genuine WAV bytes and store with UUID filename outside web root
    wav_bytes = _make_valid_wav_bytes(0.25)
    stored = validate_and_store_audio(
        wav_bytes,
        filename="../lecture recording (1).wav",
        max_bytes=1024 * 1024,
        max_duration_seconds=3600,
        storage_dir=str(tmp_path),
    )
    assert stored.detected_format == "wav"
    assert stored.duration_seconds == 0.25
    assert Path(stored.stored_path).is_file()
    assert Path(stored.stored_path).parent == (tmp_path / "audio").resolve()
    assert sanitize_filename("../evil/path?.wav") == "path_.wav"

    safe_delete_stored_file(stored.stored_path, storage_dir=str(tmp_path))
    assert not Path(stored.stored_path).exists()


@pytest.mark.asyncio
async def test_official_youtube_caption_source_honest_oauth_notice() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"items": [{"snippet": {"language": "en"}}]},
        )

    source = OfficialYouTubeCaptionSource(
        Settings(APP_ENV="test", YOUTUBE_API_KEY="AIzaTestKey1234567890"),
        transport=httpx.MockTransport(handler),
    )
    langs = await source.get_supported_languages("vid12345678")
    assert langs == ["en"]

    availability = await source.get_availability("vid12345678")
    assert availability.is_available is False
    assert "OAuth" in (availability.reason or "")

    transcript = await source.get_transcript("vid12345678", language="en")
    assert transcript.acquisition_status == "unavailable"
    assert transcript.segments == []
