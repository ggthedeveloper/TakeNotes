"""Local ONNX embedding provider for intfloat/multilingual-e5-small.

Offline inference requires model assets to have been explicitly installed ahead
of time via ``backend/scripts/setup_rag_embeddings.py``. Normal application
startup and ``embed()`` calls never trigger automatic model downloads.
"""

from __future__ import annotations

import asyncio
import gc
import importlib.util
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from app.providers.contracts import EmbeddingRequest, EmbeddingResponse
from app.providers.exceptions import ProviderUnavailableError
from app.providers.interfaces.base import (
    BaseEmbeddingProvider,
    RetryPolicy,
    execute_with_resilience,
)

DEFAULT_E5_MODEL = "intfloat/multilingual-e5-small"
DEFAULT_E5_DIMENSIONS = 384
DEFAULT_E5_VERSION = "multilingual-e5-small-onnx-v1"
DEFAULT_EMBEDDING_CACHE_DIR = Path("./storage/models/embeddings")


def get_embedding_cache_dir(cache_dir: str | Path | None = None) -> Path:
    """Return the local directory where offline embedding model assets are cached."""
    if cache_dir is not None:
        return Path(cache_dir)
    env_dir = os.environ.get("RAG_EMBEDDING_CACHE_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    return DEFAULT_EMBEDDING_CACHE_DIR


def format_e5_input(text: str, *, input_type: str = "passage") -> str:
    """Apply E5 'passage: ' or 'query: ' prefix without double-prefixing."""
    cleaned = text.strip()
    prefix = "query: " if input_type == "query" else "passage: "
    lowered = cleaned.lower()
    if lowered.startswith("query: ") or lowered.startswith("passage: "):
        return cleaned
    return f"{prefix}{cleaned}"


def l2_normalize_vectors(vectors: np.ndarray) -> np.ndarray:
    """L2-normalize a 2D float32 array safely (zero vectors remain zero)."""
    arr = np.asarray(vectors, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    safe_norms = np.where(norms > 1e-12, norms, 1.0)
    normalized = arr / safe_norms
    return normalized.astype(np.float32, copy=False)


def is_local_e5_installed(cache_dir: str | Path | None = None) -> bool:
    """Return True if fastembed is installed and local E5 model files exist in cache."""
    if importlib.util.find_spec("fastembed") is None:
        return False
    target_dir = get_embedding_cache_dir(cache_dir)
    if not target_dir.exists():
        return False
    return any(target_dir.rglob("*.onnx"))


class MultilingualE5EmbeddingProvider(BaseEmbeddingProvider):
    """Lazy-loaded local ONNX embedding provider using intfloat/multilingual-e5-small."""

    provider_name = "local_onnx"
    dimensions = DEFAULT_E5_DIMENSIONS
    model_version = DEFAULT_E5_VERSION

    def __init__(
        self,
        *,
        default_model: str = DEFAULT_E5_MODEL,
        retry_policy: RetryPolicy | None = None,
        cache_dir: str | Path | None = None,
        batch_size: int = 16,
        max_batch_chars: int = 32768,
        encoder_fn: Callable[[list[str]], np.ndarray | list[list[float]]] | None = None,
    ) -> None:
        super().__init__(default_model=default_model, retry_policy=retry_policy)
        self.cache_dir = get_embedding_cache_dir(cache_dir)
        self.batch_size = max(1, min(batch_size, 64))
        self.max_batch_chars = max(1024, max_batch_chars)
        self._encoder_fn = encoder_fn
        self._model: Any = None

    @property
    def is_loaded(self) -> bool:
        """Whether the ONNX runtime model is currently loaded in memory."""
        return self._model is not None or self._encoder_fn is not None

    def _ensure_loaded(self) -> None:
        if self._encoder_fn is not None or self._model is not None:
            return
        if importlib.util.find_spec("fastembed") is None:
            raise ProviderUnavailableError(
                "Local ONNX embedding runtime (fastembed) is not installed. "
                "Install optional embedding dependencies and run "
                "`python scripts/setup_rag_embeddings.py` explicitly to enable "
                "offline E5 embeddings.",
                provider=self.provider_name,
                model=self.default_model,
            )
        if not is_local_e5_installed(self.cache_dir):
            raise ProviderUnavailableError(
                f"Local embedding model '{self.default_model}' is not installed in "
                f"'{self.cache_dir}'. Automatic downloads are disabled; run "
                "`python scripts/setup_rag_embeddings.py` to download model assets explicitly.",
                provider=self.provider_name,
                model=self.default_model,
            )
        from fastembed import TextEmbedding

        self._model = TextEmbedding(
            model_name=self.default_model,
            cache_dir=str(self.cache_dir),
            local_files_only=True,
        )

    def release(self) -> None:
        """Release the loaded ONNX model from memory."""
        if self._model is not None:
            self._model = None
            gc.collect()

    def _iter_bounded_batches(self, prefixed_texts: list[str]) -> list[list[str]]:
        batches: list[list[str]] = []
        current: list[str] = []
        current_chars = 0
        for item in prefixed_texts:
            item_chars = len(item)
            if current and (
                len(current) >= self.batch_size or current_chars + item_chars > self.max_batch_chars
            ):
                batches.append(current)
                current = []
                current_chars = 0
            current.append(item)
            current_chars += item_chars
        if current:
            batches.append(current)
        return batches

    def _encode_sync(self, prefixed_texts: list[str]) -> list[list[float]]:
        self._ensure_loaded()
        all_rows: list[list[float]] = []
        for batch in self._iter_bounded_batches(prefixed_texts):
            if self._encoder_fn is not None:
                raw_batch = self._encoder_fn(batch)
            else:
                raw_batch = list(self._model.embed(batch, batch_size=len(batch)))
            arr = np.asarray(raw_batch, dtype=np.float32)
            if arr.ndim != 2 or arr.shape[1] != self.dimensions:
                raise ProviderUnavailableError(
                    f"Unexpected embedding shape {arr.shape}; expected (*, {self.dimensions}).",
                    provider=self.provider_name,
                    model=self.default_model,
                )
            normed = l2_normalize_vectors(arr)
            all_rows.extend(normed.tolist())
        return all_rows

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        model = self.resolve_model(request.model)
        if model != DEFAULT_E5_MODEL:
            raise ProviderUnavailableError(
                f"Unsupported local ONNX model '{model}'. Expected '{DEFAULT_E5_MODEL}'.",
                provider=self.provider_name,
                model=model,
            )
        prefixed = [
            format_e5_input(text, input_type=request.input_type)
            for text in request.texts
        ]

        async def _op() -> EmbeddingResponse:
            vectors = await asyncio.to_thread(self._encode_sync, prefixed)
            return EmbeddingResponse(
                provider=self.provider_name,
                model=model,
                embeddings=vectors,
                dimensions=self.dimensions,
                model_version=self.model_version,
                normalized=True,
            )

        return await execute_with_resilience(
            _op,
            provider_name=self.provider_name,
            model=model,
            policy=self.retry_policy,
        )

    @staticmethod
    def install_model(cache_dir: str | Path | None = None) -> Path:
        """Explicitly download and cache intfloat/multilingual-e5-small ONNX assets."""
        if importlib.util.find_spec("fastembed") is None:
            raise ProviderUnavailableError(
                "fastembed is not installed. Install fastembed before downloading model assets.",
                provider="local_onnx",
                model=DEFAULT_E5_MODEL,
            )
        target_dir = get_embedding_cache_dir(cache_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        from fastembed import TextEmbedding

        model = TextEmbedding(
            model_name=DEFAULT_E5_MODEL,
            cache_dir=str(target_dir),
            local_files_only=False,
        )
        # Run a tiny warm-up check to confirm local ONNX assets are complete
        _ = list(model.embed(["passage: verification check"]))
        del model
        gc.collect()
        return target_dir
