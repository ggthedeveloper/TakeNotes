"""SQLite FTS5 BM25 lexical retrieval with DB-level ownership filtering."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.rag.filters import RetrievalFilters
from app.rag.query import ProcessedQuery


@dataclass(frozen=True)
class LexicalCandidate:
    """Single ranked lexical match from SQLite FTS5."""

    chunk_id: uuid.UUID
    rank: int
    bm25_score: float
    relevance_score: float


class LexicalRetriever:
    """Queries knowledge_chunks_fts joined with knowledge_chunks under user ownership."""

    def search(
        self,
        db: Session,
        *,
        processed_query: ProcessedQuery,
        filters: RetrievalFilters,
        limit: int = 25,
    ) -> list[LexicalCandidate]:
        if not processed_query.fts_query or limit <= 0:
            return []
        if db.get_bind().dialect.name != "sqlite":
            return []

        where_clauses = [
            "knowledge_chunks_fts MATCH :fts_query",
            "kc.user_id = :user_id",
            "kc.is_active = 1",
        ]
        params: dict[str, object] = {
            "fts_query": processed_query.fts_query,
            "user_id": filters.user_id.hex,
            "limit": int(limit),
        }

        if filters.project_ids:
            placeholders = ", ".join(f":proj_{i}" for i in range(len(filters.project_ids)))
            where_clauses.append(f"kc.project_id IN ({placeholders})")
            for i, pid in enumerate(filters.project_ids):
                params[f"proj_{i}"] = pid.hex

        if filters.source_ids:
            placeholders = ", ".join(f":src_{i}" for i in range(len(filters.source_ids)))
            where_clauses.append(f"kc.source_id IN ({placeholders})")
            for i, sid in enumerate(filters.source_ids):
                params[f"src_{i}"] = sid.hex

        if filters.lecture_ids:
            placeholders = ", ".join(f":lec_{i}" for i in range(len(filters.lecture_ids)))
            where_clauses.append(f"kc.lecture_id IN ({placeholders})")
            for i, lid in enumerate(filters.lecture_ids):
                params[f"lec_{i}"] = lid.hex

        sql = text(
            f"""
            SELECT kc.id AS chunk_id, bm25(knowledge_chunks_fts) AS bm25_score
            FROM knowledge_chunks_fts
            JOIN knowledge_chunks AS kc ON kc.id = knowledge_chunks_fts.chunk_id
            WHERE {' AND '.join(where_clauses)}
            ORDER BY bm25_score ASC, kc.lecture_id ASC, kc.sequence_number ASC
            LIMIT :limit
            """
        )

        rows = db.execute(sql, params).all()
        candidates: list[LexicalCandidate] = []
        for rank_idx, row in enumerate(rows, start=1):
            raw_bm25 = float(row.bm25_score)
            chunk_uuid = (
                row.chunk_id
                if isinstance(row.chunk_id, uuid.UUID)
                else uuid.UUID(str(row.chunk_id))
            )
            candidates.append(
                LexicalCandidate(
                    chunk_id=chunk_uuid,
                    rank=rank_idx,
                    bm25_score=raw_bm25,
                    relevance_score=-raw_bm25,
                )
            )
        return candidates
