"""Versioned, multilingual, math-safe knowledge chunking for Phase RAG-1."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field

from app.db.models.transcript import Transcript, TranscriptSegment
from app.understanding.chunker import estimate_tokens
from app.understanding.preprocessor import (
    CleanedSegment,
    detect_transcript_language,
    preprocess_transcript_segments,
)

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_EQUATION_HINT_RE = re.compile(
    r"(=|\\frac|\\sum|\\int|\\det|\\begin|\$\$|\$|equation|formula|equals)",
    re.IGNORECASE,
)
_SENTENCE_END_RE = re.compile(r"[.?!।]$")
_CONTINUATION_PREFIXES = (
    "therefore",
    "thus",
    "hence",
    "so ",
    "substituting",
    "where ",
    "isliye",
    "matlab",
    "अतः",
)


@dataclass(frozen=True)
class RAGChunkingConfig:
    """Versioned chunking configuration controlling token budgets and overlap."""

    version: str = "rag_chunk_v1"
    max_chunk_tokens: int = 240
    overlap_tokens: int = 40
    hard_max_tokens: int = 420


DEFAULT_RAG_CHUNKING_CONFIG = RAGChunkingConfig()


@dataclass(frozen=True)
class RAGChunk:
    """Immutable, timestamped knowledge chunk ready for FTS5 and embedding."""

    chunk_key: str
    chunking_config_version: str
    lecture_id: str
    transcript_id: str
    sequence_number: int
    start_segment_seq: int
    end_segment_seq: int
    start_char_offset: int
    end_char_offset: int
    start_time: float
    end_time: float
    language: str
    chunk_text: str
    segment_ids: list[str] = field(default_factory=list)
    overlap_segment_ids: list[str] = field(default_factory=list)
    token_count: int = 0
    content_sha256: str = ""
    transcript_sha256: str = ""


def count_rag_tokens(text: str) -> int:
    """Estimate subword token count safely across English, Hindi (Devanagari), and Hinglish."""
    stripped = text.strip()
    if not stripped:
        return 0
    base_est = estimate_tokens(stripped)
    devanagari_chars = len(_DEVANAGARI_RE.findall(stripped))
    if devanagari_chars == 0:
        return base_est
    non_devanagari = _DEVANAGARI_RE.sub(" ", stripped)
    non_dev_tokens = estimate_tokens(non_devanagari) if non_devanagari.strip() else 0
    dev_tokens = math.ceil(devanagari_chars * 0.7)
    return max(base_est, non_dev_tokens + dev_tokens)


def compute_transcript_sha256(transcript: Transcript) -> str:
    """Compute deterministic fingerprint of a transcript and its ordered segments."""
    hasher = hashlib.sha256()
    hasher.update((transcript.language or "").encode("utf-8"))
    hasher.update(b"\n")
    ordered = sorted(transcript.segments, key=lambda s: s.sequence_number)
    if ordered:
        for seg in ordered:
            line = f"{seg.sequence_number}|{seg.start_time:.3f}|{seg.end_time:.3f}|{seg.text}\n"
            hasher.update(line.encode("utf-8"))
    else:
        hasher.update((transcript.full_text or "").encode("utf-8"))
    return hasher.hexdigest()


@dataclass(frozen=True)
class _OffsetSegment:
    segment: CleanedSegment
    start_char: int
    end_char: int


def _split_oversized_text_preserving_math(text: str, max_tokens: int) -> list[str]:
    """Split an oversized segment into bounded parts without breaking math spans."""
    if count_rag_tokens(text) <= max_tokens:
        return [text]

    # Protect inline/display math ($...$, $$...$$) from internal splitting.
    tokens: list[str] = []
    pos = 0
    math_pattern = re.compile(r"\$\$.*?\$\$|\$[^$]+?\$", re.DOTALL)
    for match in math_pattern.finditer(text):
        if match.start() > pos:
            tokens.extend(text[pos : match.start()].split())
        tokens.append(match.group(0))
        pos = match.end()
    if pos < len(text):
        tokens.extend(text[pos:].split())

    if not tokens:
        return [text]

    parts: list[str] = []
    current: list[str] = []
    for tok in tokens:
        candidate = " ".join([*current, tok]) if current else tok
        if current and count_rag_tokens(candidate) > max_tokens:
            parts.append(" ".join(current))
            current = [tok]
        else:
            current.append(tok)
    if current:
        parts.append(" ".join(current))
    return parts


def _is_good_split_boundary(prev_seg: CleanedSegment, next_seg: CleanedSegment) -> bool:
    """Prefer splitting at sentence completion or pauses, avoiding mid-derivation breaks."""
    prev_text = prev_seg.text.strip()
    next_text = next_seg.text.strip()
    if (next_seg.start_time - prev_seg.end_time) >= 3.0:
        return True
    if not _SENTENCE_END_RE.search(prev_text):
        return False
    return not (
        _EQUATION_HINT_RE.search(prev_text)
        and next_text.lower().startswith(_CONTINUATION_PREFIXES)
    )


def _expand_oversized_segments(
    segments: list[CleanedSegment],
    max_tokens: int,
) -> list[_OffsetSegment]:
    """Ensure every segment fits under max_tokens without silent truncation, tracking offsets."""
    expanded: list[_OffsetSegment] = []
    cursor = 0
    for seg in segments:
        parts = _split_oversized_text_preserving_math(seg.text, max_tokens)
        for part in parts:
            part_clean = part.strip()
            if not part_clean:
                continue
            start_char = cursor
            end_char = start_char + len(part_clean)
            cursor = end_char + 1  # account for joining space/newline
            expanded.append(
                _OffsetSegment(
                    segment=CleanedSegment(
                        segment_id=seg.segment_id,
                        sequence_number=seg.sequence_number,
                        start_time=seg.start_time,
                        end_time=seg.end_time,
                        text=part_clean,
                        speaker=seg.speaker,
                    ),
                    start_char=start_char,
                    end_char=end_char,
                )
            )
    return expanded


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def build_rag_chunks(
    *,
    lecture_id: str,
    transcript: Transcript,
    config: RAGChunkingConfig = DEFAULT_RAG_CHUNKING_CONFIG,
) -> list[RAGChunk]:
    """Convert a Transcript and its segments into deterministic, timestamped RAGChunks."""
    raw_segments = list(transcript.segments or [])
    if not raw_segments:
        text = (transcript.full_text or "").strip()
        if not text:
            return []
        raw_segments = [
            TranscriptSegment(
                id=transcript.id,
                transcript_id=transcript.id,
                sequence_number=1,
                start_time=0.0,
                end_time=0.0,
                text=text,
            )
        ]

    preprocessed = preprocess_transcript_segments(
        lecture_id=lecture_id,
        raw_segments=raw_segments,
        declared_language=transcript.language,
    )
    if not preprocessed.segments:
        return []

    max_tokens = max(60, min(config.max_chunk_tokens, config.hard_max_tokens))
    overlap_budget = max(0, min(config.overlap_tokens, max_tokens // 2))
    transcript_hash = compute_transcript_sha256(transcript)

    items = _expand_oversized_segments(preprocessed.segments, max_tokens)
    if not items:
        return []

    chunks: list[RAGChunk] = []
    idx = 0
    n = len(items)
    previous_tail: list[_OffsetSegment] = []

    while idx < n:
        overlap_items: list[_OffsetSegment] = []
        if previous_tail and overlap_budget > 0:
            running_overlap = 0
            for candidate in reversed(previous_tail):
                cand_tokens = count_rag_tokens(candidate.segment.text)
                if running_overlap + cand_tokens > overlap_budget:
                    break
                overlap_items.insert(0, candidate)
                running_overlap += cand_tokens

        primary_items: list[_OffsetSegment] = []
        running_tokens = sum(count_rag_tokens(item.segment.text) for item in overlap_items)
        if (
            idx < n
            and running_tokens + count_rag_tokens(items[idx].segment.text) > config.hard_max_tokens
        ):
            overlap_items = []
            running_tokens = 0

        while idx < n:
            item = items[idx]
            seg_tokens = count_rag_tokens(item.segment.text)
            if primary_items and running_tokens + seg_tokens > max_tokens:
                if (
                    idx + 1 < n
                    and not _is_good_split_boundary(primary_items[-1].segment, item.segment)
                    and running_tokens + seg_tokens <= config.hard_max_tokens
                ):
                    primary_items.append(item)
                    running_tokens += seg_tokens
                    idx += 1
                break
            primary_items.append(item)
            running_tokens += seg_tokens
            idx += 1

        if not primary_items and idx < n:
            primary_items.append(items[idx])
            idx += 1

        combined = overlap_items + primary_items
        chunk_text = " ".join(item.segment.text for item in combined).strip()
        seq = len(chunks) + 1
        chunk_lang = detect_transcript_language(
            chunk_text,
            declared_language=preprocessed.detected_language,
        )
        start_time = combined[0].segment.start_time
        end_time = combined[-1].segment.end_time
        content_hash = hashlib.sha256(
            f"{config.version}|{start_time:.3f}|{end_time:.3f}|{chunk_text}".encode()
        ).hexdigest()

        chunks.append(
            RAGChunk(
                chunk_key=f"{lecture_id}:{config.version}:{seq}",
                chunking_config_version=config.version,
                lecture_id=lecture_id,
                transcript_id=str(transcript.id),
                sequence_number=seq,
                start_segment_seq=combined[0].segment.sequence_number,
                end_segment_seq=combined[-1].segment.sequence_number,
                start_char_offset=combined[0].start_char,
                end_char_offset=combined[-1].end_char,
                start_time=start_time,
                end_time=end_time,
                language=chunk_lang,
                chunk_text=chunk_text,
                segment_ids=_dedupe_preserve_order([item.segment.segment_id for item in combined]),
                overlap_segment_ids=_dedupe_preserve_order(
                    [item.segment.segment_id for item in overlap_items]
                ),
                token_count=count_rag_tokens(chunk_text),
                content_sha256=content_hash,
                transcript_sha256=transcript_hash,
            )
        )
        previous_tail = primary_items

    return chunks
