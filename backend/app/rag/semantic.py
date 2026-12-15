"""Bounded NumPy semantic vector retrieval over SQLite float32 BLOBs."""

from __future__ import annotations

import heapq
import uuid
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.rag import EmbeddingRecord, KnowledgeChunk
from app.providers.contracts import EmbeddingRequest
from app.providers.embedding_local import l2_normalize_vectors
from app.providers.interfaces.base import BaseEmbeddingProvider
from app.rag.filters import RetrievalFilters
from app.rag.query import ProcessedQuery


@dataclass(frozen=True)
class SemanticCandidate:
    """Single ranked semantic match from float32 cosine similarity."""

    chunk_id: uuid.UUID
    rank: int
    cosine_score: float


@dataclass(frozen=True)
class SemanticSearchResult:
    """Semantic retrieval output plus diagnostics."""

    candidates: list[SemanticCandidate]
    provider: str
    model: str
    dimensions: int
    scanned_vectors: int
    skipped_invalid: int


class SemanticRetriever:
    """Streams user-owned float32 BLOBs in bounded batches and computes cosine similarity."""

    def __init__(self, *, scan_batch_size: int = 512) -> None:
        self.scan_batch_size = max(32, min(scan_batch_size, 2048))

    async def search(
        self,
        db: Session,
        *,
        processed_query: ProcessedQuery,
        filters: RetrievalFilters,
        embedding_provider: BaseEmbeddingProvider,
        limit: int = 25,
    ) -> SemanticSearchResult:
        if limit <= 0:
            return SemanticSearchResult(
                candidates=[],
                provider=embedding_provider.provider_name,
                model=embedding_provider.default_model,
                dimensions=getattr(embedding_provider, "dimensions", 0),
                scanned_vectors=0,
                skipped_invalid=0,
            )

        embed_resp = await embedding_provider.embed(
            EmbeddingRequest(
                texts=[processed_query.normalized_query],
                model=embedding_provider.default_model,
                input_type="query",
            )
        )
        if not embed_resp.embeddings:
            raise ValueError("Embedding provider returned no query vector.")

        raw_q = np.asarray(embed_resp.embeddings[0], dtype=np.float32)
        if raw_q.ndim != 1 or raw_q.size != embed_resp.dimensions or not np.all(np.isfinite(raw_q)):
            raise ValueError("Invalid query embedding vector dimensions or non-finite values.")
        q_vec = l2_normalize_vectors(raw_q).reshape(-1)
        query_dims = int(q_vec.size)

        base_stmt = (
            select(
                EmbeddingRecord.id,
                EmbeddingRecord.chunk_id,
                EmbeddingRecord.vector_blob,
                EmbeddingRecord.is_normalized,
            )
            .join(KnowledgeChunk, EmbeddingRecord.chunk_id == KnowledgeChunk.id)
            .where(
                KnowledgeChunk.user_id == filters.user_id,
                EmbeddingRecord.user_id == filters.user_id,
                KnowledgeChunk.is_active.is_(True),
                EmbeddingRecord.model_name == embed_resp.model,
                EmbeddingRecord.dimensions == query_dims,
            )
        )

        if filters.project_ids:
            base_stmt = base_stmt.where(KnowledgeChunk.project_id.in_(filters.project_ids))
        if filters.source_ids:
            base_stmt = base_stmt.where(KnowledgeChunk.source_id.in_(filters.source_ids))
        if filters.lecture_ids:
            base_stmt = base_stmt.where(KnowledgeChunk.lecture_id.in_(filters.lecture_ids))

        base_stmt = base_stmt.order_by(EmbeddingRecord.id.asc())

        # Bounded min-heap storing (cosine_score, inverse_tie_key, chunk_id) of size <= limit
        top_heap: list[tuple[float, str, uuid.UUID]] = []
        scanned = 0
        skipped_invalid = 0
        last_record_id: uuid.UUID | None = None
        expected_blob_bytes = query_dims * 4

        while True:
            page_stmt = base_stmt
            if last_record_id is not None:
                page_stmt = page_stmt.where(EmbeddingRecord.id > last_record_id)
            rows = db.execute(page_stmt.limit(self.scan_batch_size)).all()
            if not rows:
                break
            last_record_id = rows[-1][0]

            valid_blobs: list[bytes] = []
            valid_chunk_ids: list[uuid.UUID] = []
            all_normalized = True

            for _, chunk_id, blob, is_norm in rows:
                if not blob or len(blob) != expected_blob_bytes:
                    skipped_invalid += 1
                    continue
                valid_blobs.append(blob)
                valid_chunk_ids.append(chunk_id)
                if not is_norm:
                    all_normalized = False

            if valid_blobs:
                mat = np.frombuffer(b"".join(valid_blobs), dtype="<f4").reshape(
                    len(valid_blobs), query_dims
                )
                finite_mask = np.all(np.isfinite(mat), axis=1)
                if not np.all(finite_mask):
                    bad_count = int(np.sum(~finite_mask))
                    skipped_invalid += bad_count
                    mat = mat[finite_mask]
                    valid_chunk_ids = [
                        cid
                        for cid, ok in zip(valid_chunk_ids, finite_mask.tolist(), strict=True)
                        if ok
                    ]
                if mat.shape[0] > 0:
                    if not all_normalized:
                        mat = l2_normalize_vectors(mat)
                    scores = mat @ q_vec
                    scanned += len(valid_chunk_ids)

                    for cid, score_val in zip(valid_chunk_ids, scores.tolist(), strict=True):
                        score = float(score_val)
                        if score > 1.0:
                            score = 1.0
                        elif score < -1.0:
                            score = -1.0
                        entry = (score, cid.hex, cid)
                        if len(top_heap) < limit:
                            heapq.heappush(top_heap, entry)
                        elif entry > top_heap[0]:
                            heapq.heapreplace(top_heap, entry)

        ranked_desc = sorted(top_heap, key=lambda item: (-item[0], item[1]))
        candidates = [
            SemanticCandidate(
                chunk_id=cid,
                rank=idx,
                cosine_score=score,
            )
            for idx, (score, _, cid) in enumerate(ranked_desc, start=1)
        ]
        return SemanticSearchResult(
            candidates=candidates,
            provider=embed_resp.provider,
            model=embed_resp.model,
            dimensions=query_dims,
            scanned_vectors=scanned,
            skipped_invalid=skipped_invalid,
        )
