"""Transcript preprocessing engine preserving technical terms and timestamps."""

import re
from dataclasses import dataclass, field

from app.core.exceptions import BadRequestError
from app.db.models.transcript import TranscriptSegment

_WHITESPACE_RE = re.compile(r"\s+")
_SPEAKER_RE = re.compile(
    r"^(?P<speaker>(?:Professor|Lecturer|Instructor|Speaker\s*\d+|Host|Dr\.?\s+[A-Z][a-z]+)\s*:)"
    r"\s*(?P<body>.+)$"
)
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_HINGLISH_HINTS = {
    "hai",
    "hain",
    "kya",
    "kaise",
    "samjhe",
    "samajh",
    "matlab",
    "dekho",
    "yahan",
    "isliye",
    "kyunki",
    "agar",
    "toh",
    "aur",
    "hum",
    "aaj",
    "padhenge",
    "batao",
}


@dataclass(frozen=True)
class CleanedSegment:
    """Preprocessed transcript segment retaining original ID and timestamps."""

    segment_id: str
    sequence_number: int
    start_time: float
    end_time: float
    text: str
    speaker: str | None = None


@dataclass(frozen=True)
class TranscriptParagraph:
    """Coherent sentence/paragraph group mapped back to constituent segment IDs."""

    paragraph_index: int
    start_time: float
    end_time: float
    text: str
    segment_ids: list[str]
    speaker: str | None = None


@dataclass
class PreprocessedTranscript:
    """Normalized lecture transcript ready for intelligent chunking."""

    lecture_id: str
    detected_language: str
    segments: list[CleanedSegment]
    paragraphs: list[TranscriptParagraph]
    segment_map: dict[str, CleanedSegment] = field(default_factory=dict)
    removed_empty_count: int = 0
    removed_duplicate_count: int = 0
    max_end_time: float = 0.0


def detect_transcript_language(text: str, declared_language: str | None = None) -> str:
    """Detect English, Hindi (Devanagari), or Hinglish (code-mixed Romanized Hindi + English)."""
    if _DEVANAGARI_RE.search(text):
        return "hi"
    words = re.findall(r"[a-zA-Z]+", text.lower())
    if words:
        hinglish_hits = sum(1 for w in words if w in _HINGLISH_HINTS)
        if hinglish_hits >= 2 or (len(words) >= 6 and hinglish_hits / len(words) >= 0.08):
            return "hinglish"
    if declared_language and declared_language.strip().lower() in {"en", "hi", "hinglish"}:
        return declared_language.strip().lower()
    return declared_language or "en"


def preprocess_transcript_segments(
    *,
    lecture_id: str,
    raw_segments: list[TranscriptSegment],
    declared_language: str | None = None,
) -> PreprocessedTranscript:
    """Clean whitespace, drop empty/exact-adjacent-duplicate segments, and preserve timestamps.

    Does NOT aggressively strip equations, numbers, or non-adjacent repetitions.
    """
    if not raw_segments:
        raise BadRequestError("Cannot analyze lecture without transcript segments.")

    ordered = sorted(raw_segments, key=lambda s: s.sequence_number)
    cleaned: list[CleanedSegment] = []
    removed_empty = 0
    removed_dup = 0
    prev_text_norm: str | None = None
    prev_speaker: str | None = None

    for seg in ordered:
        start_time = float(seg.start_time)
        end_time = float(seg.end_time)
        if start_time < 0 or end_time < start_time:
            raise BadRequestError(
                f"Invalid timestamp bounds in transcript segment {seg.sequence_number}: "
                f"{start_time}..{end_time}."
            )

        normalized_text = _WHITESPACE_RE.sub(" ", (seg.text or "").strip())
        if not normalized_text:
            removed_empty += 1
            continue

        speaker: str | None = None
        body = normalized_text
        speaker_match = _SPEAKER_RE.match(normalized_text)
        if speaker_match:
            speaker = speaker_match.group("speaker").rstrip(":").strip()
            body = speaker_match.group("body").strip()
            if not body:
                removed_empty += 1
                continue

        # Remove only exact adjacent duplicate captions (common in overlapping VTT/SRT)
        if prev_text_norm == body.lower() and prev_speaker == speaker:
            removed_dup += 1
            continue

        prev_text_norm = body.lower()
        prev_speaker = speaker
        cleaned.append(
            CleanedSegment(
                segment_id=str(seg.id),
                sequence_number=seg.sequence_number,
                start_time=start_time,
                end_time=end_time,
                text=f"{speaker}: {body}" if speaker else body,
                speaker=speaker,
            )
        )

    if not cleaned:
        raise BadRequestError("Transcript contains no usable non-empty text segments.")

    # Group into readable paragraphs at sentence boundaries or speaker changes
    paragraphs: list[TranscriptParagraph] = []
    buf_texts: list[str] = []
    buf_ids: list[str] = []
    buf_start = cleaned[0].start_time
    buf_end = cleaned[0].end_time
    buf_speaker = cleaned[0].speaker

    for item in cleaned:
        speaker_changed = bool(buf_ids) and item.speaker != buf_speaker and item.speaker is not None
        time_gap = bool(buf_ids) and (item.start_time - buf_end) > 4.0
        ends_sentence = bool(buf_texts) and buf_texts[-1].rstrip().endswith((".", "?", "!"))

        if buf_ids and (speaker_changed or time_gap or (ends_sentence and len(buf_ids) >= 4)):
            paragraphs.append(
                TranscriptParagraph(
                    paragraph_index=len(paragraphs) + 1,
                    start_time=buf_start,
                    end_time=buf_end,
                    text=" ".join(buf_texts),
                    segment_ids=list(buf_ids),
                    speaker=buf_speaker,
                )
            )
            buf_texts = []
            buf_ids = []
            buf_start = item.start_time
            buf_speaker = item.speaker

        if not buf_ids:
            buf_start = item.start_time
            buf_speaker = item.speaker
        buf_texts.append(item.text)
        buf_ids.append(item.segment_id)
        buf_end = max(buf_end, item.end_time)

    if buf_ids:
        paragraphs.append(
            TranscriptParagraph(
                paragraph_index=len(paragraphs) + 1,
                start_time=buf_start,
                end_time=buf_end,
                text=" ".join(buf_texts),
                segment_ids=list(buf_ids),
                speaker=buf_speaker,
            )
        )

    full_cleaned_text = " ".join(s.text for s in cleaned)
    detected_lang = detect_transcript_language(full_cleaned_text, declared_language)
    segment_map = {s.segment_id: s for s in cleaned}
    max_end = max(s.end_time for s in cleaned)

    return PreprocessedTranscript(
        lecture_id=lecture_id,
        detected_language=detected_lang,
        segments=cleaned,
        paragraphs=paragraphs,
        segment_map=segment_map,
        removed_empty_count=removed_empty,
        removed_duplicate_count=removed_dup,
        max_end_time=max_end,
    )
