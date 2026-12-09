"""Token-aware, timestamp-aware transcript segmentation with context overlap."""

import math
import re
from dataclasses import dataclass, field

from app.understanding.preprocessor import CleanedSegment, PreprocessedTranscript

_EQUATION_HINT_RE = re.compile(r"(=|\\frac|\\sum|\\int|\^|equation|formula|equals)", re.IGNORECASE)


@dataclass(frozen=True)
class TranscriptChunk:
    """Bounded, timestamped chunk preserving segment IDs and context overlap."""

    chunk_id: str
    lecture_id: str
    sequence_number: int
    start_time: float
    end_time: float
    transcript_text: str
    segment_ids: list[str]
    primary_segment_ids: list[str]
    overlap_segment_ids: list[str] = field(default_factory=list)
    estimated_tokens: int = 0


def estimate_tokens(text: str) -> int:
    """Deterministic token estimator suitable for chunk budgeting across providers."""
    if not text.strip():
        return 0
    char_est = math.ceil(len(text) / 4)
    word_est = math.ceil(len(text.split()) * 1.3)
    return max(1, (char_est + word_est) // 2)


def _format_segments_for_prompt(segments: list[CleanedSegment]) -> str:
    return "\n".join(
        f"[seg:{seg.segment_id}|{seg.start_time:.2f}-{seg.end_time:.2f}] {seg.text}"
        for seg in segments
    )


def _is_good_boundary(prev_seg: CleanedSegment, next_seg: CleanedSegment) -> bool:
    """Prefer splitting at sentence completion or pauses, avoiding mid-equation breaks."""
    prev_text = prev_seg.text.strip()
    next_text = next_seg.text.strip()
    if (next_seg.start_time - prev_seg.end_time) >= 3.0:
        return True
    ends_cleanly = prev_text.endswith((".", "?", "!"))
    if not ends_cleanly:
        return False
    # Avoid breaking immediately before a continuation of a derivation or equation step
    return not (
        _EQUATION_HINT_RE.search(prev_text)
        and next_text.lower().startswith(
            ("therefore", "thus", "hence", "so ", "substituting", "where ")
        )
    )


def chunk_transcript(
    preprocessed: PreprocessedTranscript,
    *,
    max_chunk_tokens: int = 1800,
    overlap_tokens: int = 200,
) -> list[TranscriptChunk]:
    """Split preprocessed segments into ordered chunks with context overlap."""
    segments = preprocessed.segments
    if not segments:
        return []

    max_tokens = max(120, max_chunk_tokens)
    overlap_budget = max(0, min(overlap_tokens, max_tokens // 2))

    chunks: list[TranscriptChunk] = []
    idx = 0
    n = len(segments)
    previous_tail: list[CleanedSegment] = []

    while idx < n:
        # Include trailing overlap segments from the preceding chunk
        overlap_segs: list[CleanedSegment] = []
        if previous_tail and overlap_budget > 0:
            running_overlap = 0
            for candidate in reversed(previous_tail):
                cand_tokens = estimate_tokens(candidate.text) + 12
                if overlap_segs and running_overlap + cand_tokens > overlap_budget:
                    break
                overlap_segs.insert(0, candidate)
                running_overlap += cand_tokens

        primary_segs: list[CleanedSegment] = []
        running_tokens = sum(estimate_tokens(s.text) + 12 for s in overlap_segs)

        while idx < n:
            seg = segments[idx]
            seg_tokens = estimate_tokens(seg.text) + 12
            if primary_segs and running_tokens + seg_tokens > max_tokens:
                # Look ahead up to 1 segment for a clean sentence/equation boundary if small
                if (
                    idx + 1 < n
                    and not _is_good_boundary(primary_segs[-1], seg)
                    and running_tokens + seg_tokens <= int(max_tokens * 1.15)
                ):
                    primary_segs.append(seg)
                    running_tokens += seg_tokens
                    idx += 1
                break
            primary_segs.append(seg)
            running_tokens += seg_tokens
            idx += 1

        # Guarantee forward progress even if a single segment exceeds max_tokens
        if not primary_segs and idx < n:
            primary_segs.append(segments[idx])
            idx += 1

        combined = overlap_segs + primary_segs
        prompt_text = _format_segments_for_prompt(combined)
        seq = len(chunks) + 1
        chunks.append(
            TranscriptChunk(
                chunk_id=f"{preprocessed.lecture_id}:chunk:{seq}",
                lecture_id=preprocessed.lecture_id,
                sequence_number=seq,
                start_time=combined[0].start_time,
                end_time=combined[-1].end_time,
                transcript_text=prompt_text,
                segment_ids=[s.segment_id for s in combined],
                primary_segment_ids=[s.segment_id for s in primary_segs],
                overlap_segment_ids=[s.segment_id for s in overlap_segs],
                estimated_tokens=estimate_tokens(prompt_text),
            )
        )
        previous_tail = primary_segs

    return chunks
