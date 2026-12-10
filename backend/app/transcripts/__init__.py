"""Transcript acquisition engine package."""

from app.transcripts.contracts import (
    TranscriptAvailability,
    TranscriptContract,
    TranscriptSegmentContract,
)
from app.transcripts.interfaces import BaseTranscriptSource
from app.transcripts.subtitle_parser import (
    format_transcript_srt,
    format_transcript_txt,
    format_transcript_vtt,
    parse_plain_text_transcript,
    parse_srt,
    parse_vtt,
)
from app.transcripts.upload_security import (
    StoredAudioFile,
    safe_delete_stored_file,
    sanitize_filename,
    validate_and_decode_manual_transcript,
    validate_and_decode_subtitle,
    validate_and_store_audio,
)
from app.transcripts.youtube_captions import OfficialYouTubeCaptionSource

__all__ = [
    "BaseTranscriptSource",
    "OfficialYouTubeCaptionSource",
    "StoredAudioFile",
    "TranscriptAvailability",
    "TranscriptContract",
    "TranscriptSegmentContract",
    "format_transcript_srt",
    "format_transcript_txt",
    "format_transcript_vtt",
    "parse_plain_text_transcript",
    "parse_srt",
    "parse_vtt",
    "safe_delete_stored_file",
    "sanitize_filename",
    "validate_and_decode_manual_transcript",
    "validate_and_decode_subtitle",
    "validate_and_store_audio",
]
