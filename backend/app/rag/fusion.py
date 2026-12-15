"""Reciprocal Rank Fusion (RRF) for combining ranked semantic and lexical results."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from app.rag.lexical import LexicalCandidate
from app.rag.semantic import SemanticCandidate


@dataclass(frozen=True)
class FusedCandidate:
    """Hybrid-ranked chunk candidate with per-branch rank/score diagnostics."""

    chunk_id: uuid.UUID
    rrf_score: float
    semantic_rank: int | None
    semantic_score: float | None
    lexical_rank: int | None
    lexical_score: float | None
    retrieval_method: str
    contributing_branches: list[str] = field(default_factory=list)


def reciprocal_rank_fusion(
    *,
    semantic_candidates: list[SemanticCandidate],
    lexical_candidates: list[LexicalCandidate],
    rrf_k: int = 60,
    top_k: int = 10,
) -> list[FusedCandidate]:
    """Combine semantic and lexical ranked lists using RRF(d) = sum(1 / (k + rank_i(d)))."""
    if rrf_k <= 0:
        raise ValueError("rrf_k must be positive.")
    if top_k <= 0:
        return []

    sem_by_id: dict[uuid.UUID, SemanticCandidate] = {}
    for cand in semantic_candidates:
        if cand.chunk_id not in sem_by_id:
            sem_by_id[cand.chunk_id] = cand

    lex_by_id: dict[uuid.UUID, LexicalCandidate] = {}
    for cand in lexical_candidates:
        if cand.chunk_id not in lex_by_id:
            lex_by_id[cand.chunk_id] = cand

    all_ids = set(sem_by_id.keys()) | set(lex_by_id.keys())
    fused: list[FusedCandidate] = []

    for cid in all_ids:
        sem = sem_by_id.get(cid)
        lex = lex_by_id.get(cid)
        score = 0.0
        branches: list[str] = []
        if sem is not None:
            score += 1.0 / (rrf_k + sem.rank)
            branches.append("semantic")
        if lex is not None:
            score += 1.0 / (rrf_k + lex.rank)
            branches.append("lexical")

        if sem is not None and lex is not None:
            method = "hybrid"
        elif sem is not None:
            method = "semantic"
        else:
            method = "lexical"

        fused.append(
            FusedCandidate(
                chunk_id=cid,
                rrf_score=score,
                semantic_rank=sem.rank if sem is not None else None,
                semantic_score=sem.cosine_score if sem is not None else None,
                lexical_rank=lex.rank if lex is not None else None,
                lexical_score=lex.relevance_score if lex is not None else None,
                retrieval_method=method,
                contributing_branches=branches,
            )
        )

    def _sort_key(item: FusedCandidate) -> tuple[float, int, str]:
        best_rank = min(
            item.semantic_rank if item.semantic_rank is not None else 10**9,
            item.lexical_rank if item.lexical_rank is not None else 10**9,
        )
        return (-round(item.rrf_score, 12), best_rank, item.chunk_id.hex)

    fused.sort(key=_sort_key)
    return fused[:top_k]


def fuse_multi_variant_rrf(
    *,
    semantic_lists: list[list[SemanticCandidate]],
    lexical_lists: list[list[LexicalCandidate]],
    rrf_k: int = 60,
    top_k: int = 25,
) -> list[FusedCandidate]:
    """Fuse ranked semantic and lexical candidate lists across multiple query variants."""
    if rrf_k <= 0:
        raise ValueError("rrf_k must be positive.")
    if top_k <= 0:
        return []

    scores: dict[uuid.UUID, float] = {}
    best_sem: dict[uuid.UUID, SemanticCandidate] = {}
    best_lex: dict[uuid.UUID, LexicalCandidate] = {}

    for sem_list in semantic_lists:
        seen_in_list: set[uuid.UUID] = set()
        for cand in sem_list:
            if cand.chunk_id in seen_in_list:
                continue
            seen_in_list.add(cand.chunk_id)
            scores[cand.chunk_id] = scores.get(cand.chunk_id, 0.0) + (1.0 / (rrf_k + cand.rank))
            prev = best_sem.get(cand.chunk_id)
            if prev is None or cand.rank < prev.rank:
                best_sem[cand.chunk_id] = cand

    for lex_list in lexical_lists:
        seen_in_list = set()
        for cand in lex_list:
            if cand.chunk_id in seen_in_list:
                continue
            seen_in_list.add(cand.chunk_id)
            scores[cand.chunk_id] = scores.get(cand.chunk_id, 0.0) + (1.0 / (rrf_k + cand.rank))
            prev = best_lex.get(cand.chunk_id)
            if prev is None or cand.rank < prev.rank:
                best_lex[cand.chunk_id] = cand

    fused: list[FusedCandidate] = []
    for cid, total_score in scores.items():
        sem = best_sem.get(cid)
        lex = best_lex.get(cid)
        branches: list[str] = []
        if sem is not None:
            branches.append("semantic")
        if lex is not None:
            branches.append("lexical")
        method = "hybrid" if (sem is not None and lex is not None) else (
            "semantic" if sem is not None else "lexical"
        )
        fused.append(
            FusedCandidate(
                chunk_id=cid,
                rrf_score=total_score,
                semantic_rank=sem.rank if sem is not None else None,
                semantic_score=sem.cosine_score if sem is not None else None,
                lexical_rank=lex.rank if lex is not None else None,
                lexical_score=lex.relevance_score if lex is not None else None,
                retrieval_method=method,
                contributing_branches=branches,
            )
        )

    def _sort_key(item: FusedCandidate) -> tuple[float, int, str]:
        best_rank = min(
            item.semantic_rank if item.semantic_rank is not None else 10**9,
            item.lexical_rank if item.lexical_rank is not None else 10**9,
        )
        return (-round(item.rrf_score, 12), best_rank, item.chunk_id.hex)

    fused.sort(key=_sort_key)
    return fused[:top_k]
