"""Explicit user-invoked setup script to cache intfloat/multilingual-e5-small locally.

TakeNotes never downloads embedding models automatically during startup.
Run this script manually when you want to install offline ONNX model assets:

    cd backend && .venv/bin/python scripts/setup_rag_embeddings.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.providers.embedding_local import (
    DEFAULT_E5_MODEL,
    MultilingualE5EmbeddingProvider,
    get_embedding_cache_dir,
    is_local_e5_installed,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Explicitly install local ONNX assets for intfloat/multilingual-e5-small."
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=None,
        help="Optional model cache directory (defaults to ./storage/models/embeddings).",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Check whether model assets are already cached without downloading.",
    )
    args = parser.parse_args(argv)

    target = get_embedding_cache_dir(args.cache_dir)
    if args.check_only:
        installed = is_local_e5_installed(target)
        print(f"model={DEFAULT_E5_MODEL} cache_dir={target} installed={installed}")
        return 0 if installed else 1

    print(f"Installing {DEFAULT_E5_MODEL} ONNX assets into {target}...")
    resolved = MultilingualE5EmbeddingProvider.install_model(target)
    print(f"Successfully installed {DEFAULT_E5_MODEL} in {resolved}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
