"""Optional, local-only reranking abstraction with safe RRF fallback."""

from __future__ import annotations

import gc
import importlib.util
import math
import os
import re
import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.providers.exceptions import ProviderUnavailableError

DEFAULT_LOCAL_RERANKER_MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
DEFAULT_RERANKER_CACHE_DIR = Path("./storage/models/rerankers")
_TOKEN_RE = re.compile(r"[0-9A-Za-z\u0900-\u097F]+")


@dataclass(frozen=True)
class RerankDocument:
    """Authorized retrieved chunk passed to an optional reranker."""

    chunk_id: uuid.UUID
    text: str
    base_score: float
    base_rank: int


@dataclass(frozen=True)
class RerankedItem:
    """Validated reranker output preserving original rank for deterministic ties."""

    chunk_id: uuid.UUID
    rerank_score: float
    original_rank: int


class BaseReranker(ABC):
    """Provider-independent interface for optional local rerankers."""

    reranker_name: str
    model_name: str

    @abstractmethod
    def rerank(
        self,
        *,
        query: str,
        documents: list[RerankDocument],
    ) -> list[RerankedItem]:
        """Score and sort authorized documents for a query."""

    def release(self) -> None:  # noqa: B027
        """Optional hook to release model resources from memory."""


class MockReranker(BaseReranker):
    """Deterministic offline reranker for tests (token overlap + base RRF prior)."""

    reranker_name = "mock"

    def __init__(self, *, model_name: str = "mock-reranker-v1") -> None:
        self.model_name = model_name

    def rerank(
        self,
        *,
        query: str,
        documents: list[RerankDocument],
    ) -> list[RerankedItem]:
        if not documents:
            return []
        q_tokens = {t.lower() for t in _TOKEN_RE.findall(query) if len(t) > 1}
        scored: list[RerankedItem] = []
        for doc in documents:
            d_tokens = {t.lower() for t in _TOKEN_RE.findall(doc.text) if len(t) > 1}
            overlap = len(q_tokens & d_tokens) / max(1, len(q_tokens))
            # Combine exact query-doc coverage with normalized RRF prior
            score = round(0.75 * overlap + 0.25 * min(1.0, doc.base_score * 20.0), 8)
            scored.append(
                RerankedItem(
                    chunk_id=doc.chunk_id,
                    rerank_score=score,
                    original_rank=doc.base_rank,
                )
            )
        scored.sort(key=lambda x: (-x.rerank_score, x.original_rank, x.chunk_id.hex))
        return scored


def get_reranker_cache_dir(cache_dir: str | Path | None = None) -> Path:
    if cache_dir is not None:
        return Path(cache_dir)
    env_dir = os.environ.get("RAG_RERANKER_CACHE_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    return DEFAULT_RERANKER_CACHE_DIR


class LocalONNXReranker(BaseReranker):
    """Lazy-loaded local ONNX cross-encoder reranker (Apache 2.0 candidate).

    Never downloads weights automatically during retrieval or startup.
    """

    reranker_name = "local_onnx"

    def __init__(
        self,
        *,
        model_name: str = DEFAULT_LOCAL_RERANKER_MODEL,
        cache_dir: str | Path | None = None,
        batch_size: int = 8,
        scorer_fn: Callable[[list[tuple[str, str]]], list[float]] | None = None,
    ) -> None:
        self.model_name = model_name
        self.cache_dir = get_reranker_cache_dir(cache_dir)
        self.batch_size = max(1, min(batch_size, 16))
        self._scorer_fn = scorer_fn
        self._model: Any = None

    @property
    def is_loaded(self) -> bool:
        return self._model is not None or self._scorer_fn is not None

    def _ensure_loaded(self) -> None:
        if self._scorer_fn is not None or self._model is not None:
            return
        if importlib.util.find_spec("fastembed") is None:
            raise ProviderUnavailableError(
                "Local ONNX reranker runtime is not installed.",
                provider=self.reranker_name,
                model=self.model_name,
            )
        if not self.cache_dir.exists() or not any(self.cache_dir.rglob("*.onnx")):
            raise ProviderUnavailableError(
                f"Local reranker model '{self.model_name}' is not installed in cache.",
                provider=self.reranker_name,
                model=self.model_name,
            )
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self._model = TextCrossEncoder(
            model_name=self.model_name,
            cache_dir=str(self.cache_dir),
            local_files_only=True,
        )

    def release(self) -> None:
        if self._model is not None:
            self._model = None
            gc.collect()

    def rerank(
        self,
        *,
        query: str,
        documents: list[RerankDocument],
    ) -> list[RerankedItem]:
        if not documents:
            return []
        self._ensure_loaded()

        raw_scores: list[float] = []
        for start in range(0, len(documents), self.batch_size):
            batch = documents[start : start + self.batch_size]
            pairs = [(query, d.text[:2000]) for d in batch]
            if self._scorer_fn is not None:
                batch_scores = self._scorer_fn(pairs)
            else:
                batch_scores = list(self._model.rerank(query, [d.text[:2000] for d in batch]))
            if len(batch_scores) != len(batch):
                raise ValueError(
                    f"Reranker score count mismatch: expected {len(batch)}, "
                    f"got {len(batch_scores)}."
                )
            for val in batch_scores:
                fval = float(val)
                if not math.isfinite(fval):
                    raise ValueError("Reranker returned non-finite score (NaN/Inf).")
                raw_scores.append(fval)

        scored = [
            RerankedItem(
                chunk_id=doc.chunk_id,
                rerank_score=score,
                original_rank=doc.base_rank,
            )
            for doc, score in zip(documents, raw_scores, strict=True)
        ]
        scored.sort(key=lambda x: (-x.rerank_score, x.original_rank, x.chunk_id.hex))
        return scored
