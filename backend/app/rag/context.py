"""Token-budgeted, provenance-preserving context assembly for Phase RAG-3."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from app.rag.chunking import count_rag_tokens
from app.rag.retriever import RetrievedEvidenceItem


def format_timestamp_hms(seconds: float) -> str:
    """Format non-negative seconds as HH:MM:SS."""
    total = max(0, int(round(seconds)))
    hours = total // 3600
    minutes = (total % 3600) // 60
    secs = total % 60
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def format_timestamp_range(start_time: float, end_time: float) -> str:
    """Format start/end timestamps as HH:MM:SS-HH:MM:SS."""
    return f"{format_timestamp_hms(start_time)}-{format_timestamp_hms(end_time)}"


@dataclass(frozen=True)
class ContextAssemblyConfig:
    """Configurable context budget and per-source/lecture diversity limits."""

    max_context_tokens: int = 1800
    reserved_output_tokens: int = 512
    max_evidence_chunks: int = 8
    max_chunks_per_lecture: int = 3
    max_chunks_per_source: int = 4
    min_retrieval_score: float = 0.0
    overlap_jaccard_threshold: float = 0.7


@dataclass(frozen=True)
class AssembledEvidenceItem:
    """Selected evidence chunk bound to a stable citation ID (e.g., E1)."""

    citation_id: str
    evidence: RetrievedEvidenceItem
    timestamp_label: str
    estimated_tokens: int
    formatted_block: str


@dataclass(frozen=True)
class ExcludedEvidenceItem:
    """Diagnostic record explaining why a retrieved chunk was excluded."""

    chunk_id: uuid.UUID
    lecture_id: uuid.UUID
    reason: str


@dataclass(frozen=True)
class AssembledContext:
    """Structured context payload and citation lookup map for grounded generation."""

    selected_evidence: list[AssembledEvidenceItem]
    excluded_evidence: list[ExcludedEvidenceItem]
    citation_map: dict[str, AssembledEvidenceItem]
    formatted_context: str
    total_tokens: int
    budget_tokens: int
    reserved_output_tokens: int
    course_names: list[str] = field(default_factory=list)


def _segment_jaccard(a: list[str], b: list[str]) -> float:
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    union = sa | sb
    if not union:
        return 0.0
    return len(sa & sb) / len(union)


def _has_substantial_overlap(
    candidate: RetrievedEvidenceItem,
    accepted: list[RetrievedEvidenceItem],
    threshold: float,
) -> bool:
    for item in accepted:
        if item.lecture_id != candidate.lecture_id:
            continue
        if _segment_jaccard(candidate.segment_ids, item.segment_ids) >= threshold:
            return True
        if candidate.end_char_offset > candidate.start_char_offset and (
            item.end_char_offset > item.start_char_offset
        ):
            overlap = min(candidate.end_char_offset, item.end_char_offset) - max(
                candidate.start_char_offset, item.start_char_offset
            )
            if overlap > 0:
                min_span = min(
                    candidate.end_char_offset - candidate.start_char_offset,
                    item.end_char_offset - item.start_char_offset,
                )
                if min_span > 0 and (overlap / min_span) >= threshold:
                    return True
    return False


def _format_evidence_block(
    citation_id: str,
    item: RetrievedEvidenceItem,
    timestamp_label: str,
) -> str:
    course_label = item.course_name or "Uncategorized Course"
    is_pdf = getattr(item, "source_type", None) == "pdf_document"
    loc_label = "Page(s)" if is_pdf else "Timestamp"
    source_kind = "pdf_document" if is_pdf else "transcript"
    return (
        f"[{citation_id}]\n"
        f"Course: {course_label}\n"
        f"Lecture: {item.lecture_title}\n"
        f"{loc_label}: {timestamp_label}\n"
        f"Language: {item.language}\n"
        f"Source: {source_kind}\n"
        f"Content:\n{item.transcript_text.strip()}"
    )


class ContextAssemblyService:
    """Selects, deduplicates, groups, and token-budgets RAG-2 evidence."""

    def __init__(self, config: ContextAssemblyConfig | None = None) -> None:
        self.config = config or ContextAssemblyConfig()

    def assemble(
        self,
        retrieved: list[RetrievedEvidenceItem],
        *,
        config: ContextAssemblyConfig | None = None,
    ) -> AssembledContext:
        cfg = config or self.config
        accepted_raw: list[RetrievedEvidenceItem] = []
        excluded: list[ExcludedEvidenceItem] = []
        seen_chunk_ids: set[uuid.UUID] = set()
        lecture_counts: dict[uuid.UUID, int] = {}
        source_counts: dict[uuid.UUID, int] = {}

        for item in retrieved:
            if item.chunk_id in seen_chunk_ids:
                excluded.append(
                    ExcludedEvidenceItem(item.chunk_id, item.lecture_id, "duplicate_chunk")
                )
                continue
            seen_chunk_ids.add(item.chunk_id)

            if not item.transcript_text or not item.transcript_text.strip():
                excluded.append(
                    ExcludedEvidenceItem(item.chunk_id, item.lecture_id, "empty_text")
                )
                continue

            if item.score < cfg.min_retrieval_score:
                excluded.append(
                    ExcludedEvidenceItem(item.chunk_id, item.lecture_id, "below_min_score")
                )
                continue

            if len(accepted_raw) >= cfg.max_evidence_chunks:
                excluded.append(
                    ExcludedEvidenceItem(item.chunk_id, item.lecture_id, "max_chunks_reached")
                )
                continue

            if lecture_counts.get(item.lecture_id, 0) >= cfg.max_chunks_per_lecture:
                excluded.append(
                    ExcludedEvidenceItem(item.chunk_id, item.lecture_id, "lecture_cap_reached")
                )
                continue

            if source_counts.get(item.source_id, 0) >= cfg.max_chunks_per_source:
                excluded.append(
                    ExcludedEvidenceItem(item.chunk_id, item.lecture_id, "source_cap_reached")
                )
                continue

            if _has_substantial_overlap(item, accepted_raw, cfg.overlap_jaccard_threshold):
                excluded.append(
                    ExcludedEvidenceItem(item.chunk_id, item.lecture_id, "overlapping_evidence")
                )
                continue

            accepted_raw.append(item)
            lecture_counts[item.lecture_id] = lecture_counts.get(item.lecture_id, 0) + 1
            source_counts[item.source_id] = source_counts.get(item.source_id, 0) + 1

        # Group by course and lecture order while keeping deterministic citation numbering.
        grouped = sorted(
            accepted_raw,
            key=lambda x: (
                (x.course_name or "").lower(),
                x.lecture_title.lower(),
                x.sequence_number,
                x.chunk_id.hex,
            ),
        )

        selected: list[AssembledEvidenceItem] = []
        citation_map: dict[str, AssembledEvidenceItem] = {}
        running_tokens = 0
        course_names_seen: list[str] = []

        for item in grouped:
            cid = f"E{len(selected) + 1}"
            if getattr(item, "source_type", None) == "pdf_document":
                p_start = item.page_start or max(1, int(round(item.start_time)))
                p_end = item.page_end or max(p_start, int(round(item.end_time)))
                ts_label = f"p. {p_start}" if p_start == p_end else f"pp. {p_start}-{p_end}"
            else:
                ts_label = format_timestamp_range(item.start_time, item.end_time)
            block = _format_evidence_block(cid, item, ts_label)
            block_tokens = count_rag_tokens(block)

            if running_tokens + block_tokens > cfg.max_context_tokens:
                excluded.append(
                    ExcludedEvidenceItem(item.chunk_id, item.lecture_id, "token_budget_exceeded")
                )
                continue

            assembled = AssembledEvidenceItem(
                citation_id=cid,
                evidence=item,
                timestamp_label=ts_label,
                estimated_tokens=block_tokens,
                formatted_block=block,
            )
            selected.append(assembled)
            citation_map[cid] = assembled
            running_tokens += block_tokens
            c_name = item.course_name or "Uncategorized Course"
            if c_name not in course_names_seen:
                course_names_seen.append(c_name)

        formatted_context = "\n\n---\n\n".join(item.formatted_block for item in selected)
        return AssembledContext(
            selected_evidence=selected,
            excluded_evidence=excluded,
            citation_map=citation_map,
            formatted_context=formatted_context,
            total_tokens=running_tokens,
            budget_tokens=cfg.max_context_tokens,
            reserved_output_tokens=cfg.reserved_output_tokens,
            course_names=course_names_seen,
        )
