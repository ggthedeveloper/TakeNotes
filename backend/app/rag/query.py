"""Query processing, safe normalization, and FTS5 tokenization for Phase RAG-2."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.core.exceptions import BadRequestError
from app.providers.embedding_local import format_e5_input
from app.understanding.preprocessor import detect_transcript_language

_WHITESPACE_RE = re.compile(r"\s+")
# Extract Unicode word tokens (Latin, digits, Devanagari) safely without FTS5 operators.
_SAFE_TOKEN_RE = re.compile(r"[0-9A-Za-z\u0900-\u097F]+")
_FTS_RESERVED_UPPER = {"AND", "OR", "NOT", "NEAR"}


@dataclass(frozen=True)
class ProcessedQuery:
    """Normalized query representation for semantic and lexical retrieval."""

    original_query: str
    normalized_query: str
    e5_query: str
    fts_tokens: list[str]
    fts_query: str
    detected_language: str


def extract_safe_fts_tokens(text: str) -> list[str]:
    """Extract safe lexical tokens, stripping FTS5 syntax operators and punctuation."""
    raw_tokens = _SAFE_TOKEN_RE.findall(text)
    seen: set[str] = set()
    cleaned: list[str] = []
    for tok in raw_tokens:
        if tok.upper() in _FTS_RESERVED_UPPER:
            continue
        if len(tok) == 1 and tok.isascii() and not tok.isdigit():
            continue
        key = tok.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(tok)
    return cleaned


def build_safe_fts_query(tokens: list[str]) -> str:
    """Construct an injection-safe FTS5 OR-query from sanitized tokens."""
    if not tokens:
        return ""
    quoted = [f'"{tok}"' for tok in tokens[:32]]
    return " OR ".join(quoted)


def process_retrieval_query(
    raw_query: str,
    *,
    max_length: int = 1000,
) -> ProcessedQuery:
    """Validate and normalize a natural-language query without destructive rewriting."""
    if not isinstance(raw_query, str):
        raise BadRequestError("Query must be a string.")
    if len(raw_query) > max_length:
        raise BadRequestError(
            f"Query exceeds maximum length of {max_length} characters."
        )

    normalized = _WHITESPACE_RE.sub(" ", unicodedata.normalize("NFC", raw_query)).strip()
    if not normalized:
        raise BadRequestError("Query cannot be empty or whitespace-only.")

    # Strip an accidental passage/query prefix before applying the E5 query prefix cleanly.
    lowered = normalized.lower()
    if lowered.startswith("passage: "):
        clean_for_e5 = normalized[len("passage: ") :].strip()
    elif lowered.startswith("query: "):
        clean_for_e5 = normalized[len("query: ") :].strip()
    else:
        clean_for_e5 = normalized

    if not clean_for_e5:
        raise BadRequestError("Query cannot be empty after prefix normalization.")

    e5_query = format_e5_input(clean_for_e5, input_type="query")
    fts_tokens = extract_safe_fts_tokens(normalized)
    fts_query = build_safe_fts_query(fts_tokens)
    detected_language = detect_transcript_language(normalized)

    return ProcessedQuery(
        original_query=raw_query,
        normalized_query=normalized,
        e5_query=e5_query,
        fts_tokens=fts_tokens,
        fts_query=fts_query,
        detected_language=detected_language,
    )
