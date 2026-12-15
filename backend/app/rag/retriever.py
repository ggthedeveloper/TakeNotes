"""End-to-end hybrid retrieval orchestrator with provenance hydration."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import BadRequestError
from app.db.models.lecture import Lecture
from app.db.models.project import Project
from app.db.models.rag import KnowledgeChunk
from app.db.models.source import Source
from app.providers.interfaces.base import BaseEmbeddingProvider
from app.rag.filters import validate_retrieval_filters
from app.rag.fusion import FusedCandidate, fuse_multi_variant_rrf, reciprocal_rank_fusion
from app.rag.lexical import LexicalCandidate, LexicalRetriever
from app.rag.query_intelligence import QueryIntelligenceConfig, QueryIntelligenceService
from app.rag.reranker import BaseReranker, LocalONNXReranker, MockReranker, RerankDocument
from app.rag.semantic import SemanticCandidate, SemanticRetriever

RetrievalMode = Literal["hybrid", "semantic", "lexical"]


@dataclass(frozen=True)
class RetrievedEvidenceItem:
    """Source-grounded retrieved chunk with full provenance and ranking diagnostics."""

    chunk_id: uuid.UUID
    chunk_key: str
    source_id: uuid.UUID
    course_id: uuid.UUID | None
    course_name: str | None
    lecture_id: uuid.UUID
    lecture_title: str
    transcript_text: str
    start_time: float
    end_time: float
    start_char_offset: int
    end_char_offset: int
    sequence_number: int
    segment_ids: list[str]
    language: str
    score: float
    retrieval_method: str
    semantic_rank: int | None
    semantic_score: float | None
    lexical_rank: int | None
    lexical_score: float | None
    contributing_branches: list[str]
    source_type: str = "youtube_video"
    document_filename: str | None = None
    page_start: int | None = None
    page_end: int | None = None


@dataclass(frozen=True)
class RetrievalDiagnostics:
    """Latency and candidate-count diagnostics for retrieval observability."""

    query_ms: float
    lexical_ms: float
    semantic_ms: float
    fusion_ms: float
    total_ms: float
    lexical_candidates: int
    semantic_candidates: int
    scanned_vectors: int
    skipped_invalid_vectors: int
    rrf_k: int
    provider: str | None
    model: str | None
    warnings: list[str] = field(default_factory=list)
    query_types: list[str] = field(default_factory=list)
    query_variants: list[str] = field(default_factory=list)
    decomposed_subqueries: list[str] = field(default_factory=list)
    rrf_candidates: int = 0
    reranking_enabled: bool = False
    reranking_applied: bool = False
    rerank_ms: float = 0.0
    diversity_filtered: int = 0


@dataclass(frozen=True)
class RetrievalOutput:
    """Complete retrieval result returned by RAGRetrievalService."""

    query: str
    normalized_query: str
    detected_language: str
    mode: RetrievalMode
    results: list[RetrievedEvidenceItem]
    diagnostics: RetrievalDiagnostics


class RAGRetrievalService:
    """Coordinates query processing, filter ownership, lexical/semantic search, and RRF."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        lexical_retriever: LexicalRetriever | None = None,
        semantic_retriever: SemanticRetriever | None = None,
        query_intelligence: QueryIntelligenceService | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._lexical = lexical_retriever or LexicalRetriever()
        self._semantic = semantic_retriever or SemanticRetriever()
        self._qi = query_intelligence or QueryIntelligenceService()

    def _resolve_reranker(self, explicit: BaseReranker | None) -> BaseReranker | None:
        if explicit is not None:
            return explicit
        name = self._settings.RAG_RERANKER_PROVIDER
        if name == "mock":
            return MockReranker()
        if name == "local_onnx":
            return LocalONNXReranker()
        return None

    async def retrieve(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        query: str,
        embedding_provider: BaseEmbeddingProvider | None = None,
        mode: RetrievalMode = "hybrid",
        top_k: int | None = None,
        course_ids: list[uuid.UUID] | None = None,
        source_ids: list[uuid.UUID] | None = None,
        lecture_ids: list[uuid.UUID] | None = None,
        semantic_candidates: int | None = None,
        lexical_candidates: int | None = None,
        rrf_k: int | None = None,
        enable_query_intelligence: bool | None = None,
        enable_expansion: bool | None = None,
        enable_decomposition: bool | None = None,
        enable_reranking: bool | None = None,
        reranker: BaseReranker | None = None,
        apply_diversity: bool = True,
    ) -> RetrievalOutput:
        total_start = time.perf_counter()

        resolved_top_k = top_k if top_k is not None else self._settings.RAG_DEFAULT_TOP_K
        if resolved_top_k < 1 or resolved_top_k > self._settings.RAG_MAX_TOP_K:
            raise BadRequestError(
                f"top_k must be between 1 and {self._settings.RAG_MAX_TOP_K}."
            )

        resolved_rrf_k = rrf_k if rrf_k is not None else self._settings.RAG_RRF_K
        if resolved_rrf_k < 1:
            raise BadRequestError("rrf_k must be positive.")

        sem_limit = (
            semantic_candidates
            if semantic_candidates is not None
            else self._settings.RAG_SEMANTIC_CANDIDATES
        )
        lex_limit = (
            lexical_candidates
            if lexical_candidates is not None
            else self._settings.RAG_LEXICAL_CANDIDATES
        )

        use_qi = (
            enable_query_intelligence
            if enable_query_intelligence is not None
            else self._settings.RAG_ENABLE_QUERY_INTELLIGENCE
        )
        use_exp = (
            enable_expansion
            if enable_expansion is not None
            else self._settings.RAG_ENABLE_QUERY_EXPANSION
        )
        use_decomp = (
            enable_decomposition
            if enable_decomposition is not None
            else self._settings.RAG_ENABLE_DECOMPOSITION
        )
        use_rerank = (
            enable_reranking
            if enable_reranking is not None
            else self._settings.RAG_RERANKER_ENABLED
        )

        q_start = time.perf_counter()
        qi_res = await self._qi.analyze(
            query,
            config=QueryIntelligenceConfig(
                enabled=use_qi,
                enable_expansion=use_exp,
                enable_decomposition=use_decomp,
                max_variants=self._settings.RAG_MAX_QUERY_VARIANTS,
                max_query_length=self._settings.RAG_MAX_QUERY_LENGTH,
            ),
            has_course_filter=bool(course_ids),
            has_lecture_filter=bool(lecture_ids),
        )
        processed = qi_res.processed_query
        filters = validate_retrieval_filters(
            db,
            user_id=user_id,
            project_ids=course_ids,
            source_ids=source_ids,
            lecture_ids=lecture_ids,
        )
        query_ms = (time.perf_counter() - q_start) * 1000.0

        lex_lists: list[list[LexicalCandidate]] = []
        sem_lists: list[list[SemanticCandidate]] = []
        lexical_ms = 0.0
        semantic_ms = 0.0
        scanned_vectors = 0
        skipped_invalid = 0
        provider_name: str | None = None
        model_name: str | None = None
        warnings: list[str] = list(qi_res.warnings)

        if mode in {"hybrid", "lexical"}:
            l_start = time.perf_counter()
            for variant in qi_res.query_variants:
                lex_lists.append(
                    self._lexical.search(
                        db,
                        processed_query=variant,
                        filters=filters,
                        limit=lex_limit if mode == "hybrid" else max(lex_limit, resolved_top_k),
                    )
                )
            lexical_ms = (time.perf_counter() - l_start) * 1000.0
            if not processed.fts_query:
                warnings.append("Query produced no indexable lexical tokens for FTS5.")

        if mode in {"hybrid", "semantic"}:
            if embedding_provider is None:
                raise BadRequestError("An embedding provider is required for semantic retrieval.")
            s_start = time.perf_counter()
            for variant in qi_res.query_variants:
                sem_out = await self._semantic.search(
                    db,
                    processed_query=variant,
                    filters=filters,
                    embedding_provider=embedding_provider,
                    limit=sem_limit if mode == "hybrid" else max(sem_limit, resolved_top_k),
                )
                sem_lists.append(sem_out.candidates)
                scanned_vectors += sem_out.scanned_vectors
                skipped_invalid += sem_out.skipped_invalid
                provider_name = sem_out.provider
                model_name = sem_out.model
            semantic_ms = (time.perf_counter() - s_start) * 1000.0

        candidate_pool_k = (
            max(resolved_top_k, self._settings.RAG_RERANKER_TOP_N)
            if use_rerank
            else max(resolved_top_k * 2, resolved_top_k)
        )

        f_start = time.perf_counter()
        if mode == "hybrid":
            if len(qi_res.query_variants) == 1:
                fused = reciprocal_rank_fusion(
                    semantic_candidates=sem_lists[0] if sem_lists else [],
                    lexical_candidates=lex_lists[0] if lex_lists else [],
                    rrf_k=resolved_rrf_k,
                    top_k=candidate_pool_k,
                )
            else:
                fused = fuse_multi_variant_rrf(
                    semantic_lists=sem_lists,
                    lexical_lists=lex_lists,
                    rrf_k=resolved_rrf_k,
                    top_k=candidate_pool_k,
                )
        elif mode == "semantic":
            if len(sem_lists) <= 1:
                base_sem = sem_lists[0] if sem_lists else []
                fused = [
                    FusedCandidate(
                        chunk_id=c.chunk_id,
                        rrf_score=c.cosine_score,
                        semantic_rank=c.rank,
                        semantic_score=c.cosine_score,
                        lexical_rank=None,
                        lexical_score=None,
                        retrieval_method="semantic",
                        contributing_branches=["semantic"],
                    )
                    for c in base_sem[:candidate_pool_k]
                ]
            else:
                fused = fuse_multi_variant_rrf(
                    semantic_lists=sem_lists,
                    lexical_lists=[],
                    rrf_k=resolved_rrf_k,
                    top_k=candidate_pool_k,
                )
        else:
            if len(lex_lists) <= 1:
                base_lex = lex_lists[0] if lex_lists else []
                fused = [
                    FusedCandidate(
                        chunk_id=c.chunk_id,
                        rrf_score=c.relevance_score,
                        semantic_rank=None,
                        semantic_score=None,
                        lexical_rank=c.rank,
                        lexical_score=c.relevance_score,
                        retrieval_method="lexical",
                        contributing_branches=["lexical"],
                    )
                    for c in base_lex[:candidate_pool_k]
                ]
            else:
                fused = fuse_multi_variant_rrf(
                    semantic_lists=[],
                    lexical_lists=lex_lists,
                    rrf_k=resolved_rrf_k,
                    top_k=candidate_pool_k,
                )
        fusion_ms = (time.perf_counter() - f_start) * 1000.0

        hydrated = self._hydrate_results(db, user_id=user_id, fused=fused)

        rerank_ms = 0.0
        reranking_applied = False
        if use_rerank and hydrated:
            active_reranker = self._resolve_reranker(reranker)
            if active_reranker is None:
                warnings.append("Reranking enabled but no reranker configured; used RRF ranking.")
            else:
                r_start = time.perf_counter()
                try:
                    rerank_pool = hydrated[: self._settings.RAG_RERANKER_TOP_N]
                    docs = [
                        RerankDocument(
                            chunk_id=item.chunk_id,
                            text=item.transcript_text,
                            base_score=item.score,
                            base_rank=idx,
                        )
                        for idx, item in enumerate(rerank_pool, start=1)
                    ]
                    reranked = active_reranker.rerank(
                        query=processed.normalized_query,
                        documents=docs,
                    )
                    by_cid = {item.chunk_id: item for item in rerank_pool}
                    reordered: list[RetrievedEvidenceItem] = []
                    for r_item in reranked:
                        orig = by_cid.get(r_item.chunk_id)
                        if orig is not None:
                            reordered.append(
                                RetrievedEvidenceItem(
                                    **{
                                        **orig.__dict__,
                                        "score": r_item.rerank_score,
                                        "retrieval_method": f"{orig.retrieval_method}+rerank",
                                    }
                                )
                            )
                    tail = hydrated[self._settings.RAG_RERANKER_TOP_N :]
                    hydrated = reordered + tail
                    reranking_applied = True
                except Exception as exc:
                    warnings.append(
                        f"Reranker unavailable ({type(exc).__name__}); fell back to RRF ranking."
                    )
                rerank_ms = (time.perf_counter() - r_start) * 1000.0

        diversity_filtered = 0
        if apply_diversity and hydrated:
            hydrated, diversity_filtered = _apply_evidence_diversity(
                hydrated,
                max_per_lecture=self._settings.RAG_DIVERSITY_MAX_PER_LECTURE,
                top_k=resolved_top_k,
            )
        else:
            hydrated = hydrated[:resolved_top_k]

        total_ms = (time.perf_counter() - total_start) * 1000.0
        total_lex_cands = sum(len(x) for x in lex_lists)
        total_sem_cands = sum(len(x) for x in sem_lists)

        return RetrievalOutput(
            query=processed.original_query,
            normalized_query=processed.normalized_query,
            detected_language=processed.detected_language,
            mode=mode,
            results=hydrated,
            diagnostics=RetrievalDiagnostics(
                query_ms=round(query_ms, 3),
                lexical_ms=round(lexical_ms, 3),
                semantic_ms=round(semantic_ms, 3),
                fusion_ms=round(fusion_ms, 3),
                total_ms=round(total_ms, 3),
                lexical_candidates=total_lex_cands,
                semantic_candidates=total_sem_cands,
                scanned_vectors=scanned_vectors,
                skipped_invalid_vectors=skipped_invalid,
                rrf_k=resolved_rrf_k,
                provider=provider_name,
                model=model_name,
                warnings=warnings,
                query_types=qi_res.query_types,
                query_variants=[v.normalized_query for v in qi_res.query_variants],
                decomposed_subqueries=qi_res.decomposed_subqueries,
                rrf_candidates=len(fused),
                reranking_enabled=use_rerank,
                reranking_applied=reranking_applied,
                rerank_ms=round(rerank_ms, 3),
                diversity_filtered=diversity_filtered,
            ),
        )

    def _hydrate_results(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        fused: list[FusedCandidate],
    ) -> list[RetrievedEvidenceItem]:
        if not fused:
            return []
        chunk_ids = [item.chunk_id for item in fused]
        rows = db.execute(
            select(
                KnowledgeChunk,
                Lecture.title.label("lecture_title"),
                Project.id.label("course_id"),
                Project.title.label("course_name"),
                Source.source_type.label("source_type"),
                Source.document_filename.label("document_filename"),
            )
            .join(Lecture, KnowledgeChunk.lecture_id == Lecture.id)
            .join(Source, KnowledgeChunk.source_id == Source.id)
            .outerjoin(Project, KnowledgeChunk.project_id == Project.id)
            .where(
                KnowledgeChunk.id.in_(chunk_ids),
                KnowledgeChunk.user_id == user_id,
                Source.user_id == user_id,
                KnowledgeChunk.is_active.is_(True),
            )
        ).all()

        by_id: dict[
            uuid.UUID,
            tuple[KnowledgeChunk, str, uuid.UUID | None, str | None, str, str | None],
        ] = {}
        for chunk, lecture_title, course_id, course_name, source_type, document_filename in rows:
            by_id[chunk.id] = (
                chunk,
                str(lecture_title),
                course_id,
                course_name,
                str(source_type or "youtube_video"),
                document_filename,
            )

        results: list[RetrievedEvidenceItem] = []
        for item in fused:
            found = by_id.get(item.chunk_id)
            if found is None:
                continue
            chunk, lecture_title, course_id, course_name, source_type, document_filename = found
            page_start = (
                max(1, int(round(chunk.start_time)))
                if source_type == "pdf_document"
                else None
            )
            page_end = (
                max(page_start, int(round(chunk.end_time)))
                if source_type == "pdf_document" and page_start is not None
                else None
            )
            try:
                seg_ids = json.loads(chunk.segment_ids_json)
                if not isinstance(seg_ids, list):
                    seg_ids = []
            except json.JSONDecodeError:
                seg_ids = []

            results.append(
                RetrievedEvidenceItem(
                    chunk_id=chunk.id,
                    chunk_key=chunk.chunk_key,
                    source_id=chunk.source_id,
                    course_id=course_id,
                    course_name=course_name,
                    lecture_id=chunk.lecture_id,
                    lecture_title=lecture_title,
                    transcript_text=chunk.chunk_text,
                    start_time=chunk.start_time,
                    end_time=chunk.end_time,
                    start_char_offset=chunk.start_char_offset,
                    end_char_offset=chunk.end_char_offset,
                    sequence_number=chunk.sequence_number,
                    segment_ids=[str(s) for s in seg_ids],
                    language=chunk.language,
                    score=round(item.rrf_score, 8),
                    retrieval_method=item.retrieval_method,
                    semantic_rank=item.semantic_rank,
                    semantic_score=(
                        round(item.semantic_score, 6)
                        if item.semantic_score is not None
                        else None
                    ),
                    lexical_rank=item.lexical_rank,
                    lexical_score=(
                        round(item.lexical_score, 6)
                        if item.lexical_score is not None
                        else None
                    ),
                    contributing_branches=list(item.contributing_branches),
                    source_type=source_type,
                    document_filename=document_filename,
                    page_start=page_start,
                    page_end=page_end,
                )
            )
        return results


def _seg_jaccard(a: list[str], b: list[str]) -> float:
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    return len(sa & sb) / max(1, len(sa | sb))


def _apply_evidence_diversity(
    items: list[RetrievedEvidenceItem],
    *,
    max_per_lecture: int,
    top_k: int,
) -> tuple[list[RetrievedEvidenceItem], int]:
    """Deduplicate overlapping chunks and prioritize lecture/course diversity safely."""
    selected: list[RetrievedEvidenceItem] = []
    overflow: list[RetrievedEvidenceItem] = []
    seen_ids: set[uuid.UUID] = set()
    lecture_counts: dict[uuid.UUID, int] = {}
    filtered_count = 0

    for item in items:
        if item.chunk_id in seen_ids:
            filtered_count += 1
            continue
        seen_ids.add(item.chunk_id)

        overlaps = any(
            s.lecture_id == item.lecture_id and _seg_jaccard(s.segment_ids, item.segment_ids) >= 0.7
            for s in selected
        )
        if overlaps:
            filtered_count += 1
            continue

        if lecture_counts.get(item.lecture_id, 0) >= max_per_lecture:
            overflow.append(item)
            continue

        selected.append(item)
        lecture_counts[item.lecture_id] = lecture_counts.get(item.lecture_id, 0) + 1
        if len(selected) >= top_k:
            return selected, filtered_count

    for item in overflow:
        if len(selected) >= top_k:
            break
        selected.append(item)

    return selected, filtered_count
