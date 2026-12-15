"""Float32 vector BLOB serialization and deserialization helpers."""

from __future__ import annotations

import numpy as np


def serialize_float32_vector(
    vector: list[float] | np.ndarray,
    *,
    expected_dimensions: int | None = None,
) -> bytes:
    """Serialize a 1D embedding vector into little-endian float32 bytes."""
    arr = np.asarray(vector, dtype="<f4")
    if arr.ndim != 1 or arr.size == 0:
        raise ValueError(f"Expected non-empty 1D vector, got shape {arr.shape}.")
    if expected_dimensions is not None and arr.size != expected_dimensions:
        raise ValueError(
            f"Vector dimension mismatch: expected {expected_dimensions}, got {arr.size}."
        )
    if not np.all(np.isfinite(arr)):
        raise ValueError("Vector contains NaN or Inf values.")
    return arr.tobytes()


def deserialize_float32_vector(
    blob: bytes,
    *,
    expected_dimensions: int | None = None,
) -> np.ndarray:
    """Deserialize little-endian float32 bytes back into a 1D numpy float32 array."""
    if not blob or len(blob) % 4 != 0:
        raise ValueError(f"Invalid float32 BLOB byte length: {len(blob)}.")
    arr = np.frombuffer(blob, dtype="<f4").astype(np.float32, copy=True)
    if expected_dimensions is not None and arr.size != expected_dimensions:
        raise ValueError(
            f"Deserialized dimension mismatch: expected {expected_dimensions}, got {arr.size}."
        )
    if not np.all(np.isfinite(arr)):
        raise ValueError("Deserialized vector contains NaN or Inf values.")
    return arr
