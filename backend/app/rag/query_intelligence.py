"""Modular query intelligence: classification, expansion, decomposition, and rewriting."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from app.providers.contracts import StructuredGenerationRequest
from app.providers.interfaces.base import BaseLLMProvider
from app.rag.consent import validate_rag_provider_consent
from app.rag.query import ProcessedQuery, process_retrieval_query

_DEFINITION_RE = re.compile(
    r"\b(what is|define|definition of|meaning of|kya hai|परिभाषा)\b", re.IGNORECASE
)
_COMPARISON_RE = re.compile(
    r"\b(compare|comparison|difference between|versus|vs\.?|distinguish|अंतर)\b",
    re.IGNORECASE,
)
_EXPLANATION_RE = re.compile(
    r"\b(explain|how does|why does|describe|samjhao|samjhe|कैसे)\b", re.IGNORECASE
)
_MATH_RE = re.compile(
    r"(=|\\frac|\\sum|\\int|\\det|\$\$|\$|eigenvalue|eigenvector|matrix|theorem|proof|"
    r"equation|formula|derivative|integral|समीकरण|मैट्रिक्स)",
    re.IGNORECASE,
)
_LECTURE_HINT_RE = re.compile(r"\b(lecture|session|class|video|timestamp)\b", re.IGNORECASE)
_COURSE_HINT_RE = re.compile(r"\b(course|subject|syllabus|module)\b", re.IGNORECASE)
_CROSS_COURSE_RE = re.compile(
    r"\b(across courses|all courses|between courses|other course|different courses)\b",
    re.IGNORECASE,
)
_COMPARE_SPLIT_RE = re.compile(
    r"(?:compare|difference between|distinguish between)\s+"
    r"(.+?)\s+(?:and|with|vs\.?|versus)\s+(.+)",
    re.IGNORECASE,
)

# Curated, domain-safe academic expansions (bidirectional / abbreviation-aware, bounded).
_ACADEMIC_EXPANSIONS: dict[str, tuple[str, ...]] = {
    "os": ("operating system",),
    "operating system": ("os",),
    "dbms": ("database management system",),
    "database": ("dbms", "sql"),
    "ml": ("machine learning",),
    "machine learning": ("ml",),
    "ai": ("artificial intelligence",),
    "tcp": ("transmission control protocol",),
    "bfs": ("breadth first search",),
    "dfs": ("depth first search",),
    "deadlock": ("circular wait", "resource contention"),
    "mutex": ("mutual exclusion",),
    "concurrency": ("parallel execution", "synchronization"),
    "eigenvalue": ("eigenvalues", "characteristic equation"),
    "eigenvector": ("eigenvectors",),
    "सदिश": ("vector", "eigenvector"),
    "अभिलाक्षणिक": ("eigenvalue", "characteristic"),
}


class QueryRewriteLLMOutput(BaseModel):
    """Structured LLM response for optional meaning-preserving query rewriting."""

    rewritten_queries: list[str] = Field(default_factory=list, max_length=3)


@dataclass(frozen=True)
class QueryIntelligenceConfig:
    """Configuration controlling query intelligence stages and variant bounds."""

    enabled: bool = True
    enable_expansion: bool = True
    enable_decomposition: bool = True
    enable_llm_rewrite: bool = False
    max_variants: int = 4
    max_subqueries: int = 4
    max_expansions: int = 2
    max_query_length: int = 1000


@dataclass(frozen=True)
class QueryIntelligenceResult:
    """Output of query understanding, normalization, expansion, and decomposition."""

    original_query: str
    processed_query: ProcessedQuery
    query_types: list[str]
    query_variants: list[ProcessedQuery]
    decomposed_subqueries: list[str]
    expanded_terms: list[str]
    used_llm_rewrite: bool
    processing_ms: float
    warnings: list[str] = field(default_factory=list)


def classify_query(
    normalized_query: str,
    *,
    has_course_filter: bool = False,
    has_lecture_filter: bool = False,
) -> list[str]:
    """Deterministically classify query intent/characteristics without an LLM call."""
    types: list[str] = []
    if _DEFINITION_RE.search(normalized_query):
        types.append("definition")
    if _COMPARISON_RE.search(normalized_query):
        types.append("comparison")
    if _EXPLANATION_RE.search(normalized_query):
        types.append("explanation")
    if _MATH_RE.search(normalized_query):
        types.append("mathematical")
    if has_lecture_filter or _LECTURE_HINT_RE.search(normalized_query):
        types.append("lecture_specific")
    if has_course_filter or _COURSE_HINT_RE.search(normalized_query):
        types.append("course_specific")
    if _CROSS_COURSE_RE.search(normalized_query):
        types.append("cross_course")
    if (
        "comparison" in types
        or " and " in normalized_query.lower()
        or ";" in normalized_query
        or normalized_query.count("?") > 1
    ):
        types.append("multi_part")
    if not types:
        types.append("conceptual")
    return types


def expand_query_terms(
    normalized_query: str,
    *,
    max_expansions: int = 2,
) -> tuple[list[str], str | None]:
    """Generate a single bounded query expansion string from curated academic synonyms."""
    if max_expansions <= 0:
        return [], None
    lowered = normalized_query.lower()
    added: list[str] = []
    for key, synonyms in _ACADEMIC_EXPANSIONS.items():
        if key in lowered:
            for syn in synonyms:
                if syn.lower() not in lowered and syn not in added:
                    added.append(syn)
                    if len(added) >= max_expansions:
                        break
        if len(added) >= max_expansions:
            break
    if not added:
        return [], None
    return added, f"{normalized_query} {' '.join(added)}"


def decompose_query(
    normalized_query: str,
    *,
    query_types: list[str],
    max_subqueries: int = 4,
) -> list[str]:
    """Deterministically decompose genuine multi-part or comparison questions."""
    if max_subqueries <= 1:
        return []
    if "multi_part" not in query_types and "comparison" not in query_types:
        return []

    candidates: list[str] = []
    cleaned = normalized_query.rstrip("?!. ").strip()

    comp_match = _COMPARE_SPLIT_RE.search(cleaned)
    if comp_match:
        left = comp_match.group(1).strip(" ,;.")
        right = comp_match.group(2).strip(" ,;.")
        if left and right:
            candidates.append(left)
            candidates.append(right)
            candidates.append(f"{left} {right}")

    if not candidates:
        parts = re.split(r"\s*(?:;|\band\b|\?)\s*", cleaned, flags=re.IGNORECASE)
        for part in parts:
            p = part.strip(" ,;.")
            if len(p) >= 4 and len(p.split()) >= 2:
                candidates.append(p)

    # Deduplicate while preserving order and avoiding identical copy of original query
    orig_lower = normalized_query.lower()
    seen: set[str] = {orig_lower}
    subqueries: list[str] = []
    for cand in candidates:
        key = cand.lower()
        if key not in seen:
            seen.add(key)
            subqueries.append(cand)
        if len(subqueries) >= max_subqueries:
            break

    return subqueries if len(subqueries) >= 2 else []


async def rewrite_query_with_llm(
    *,
    normalized_query: str,
    llm_provider: BaseLLMProvider,
    allow_external_transmission: bool = False,
    ollama_allow_remote: bool = False,
    max_rewrites: int = 2,
) -> list[str]:
    """Optional provider-independent query rewriting with strict safety validation."""
    validate_rag_provider_consent(
        provider_name=llm_provider.provider_name,
        allow_external_transmission=allow_external_transmission,
        ollama_allow_remote=ollama_allow_remote,
    )
    metadata: dict[str, object] = {}
    if llm_provider.provider_name == "mock":
        metadata["mock_output"] = {
            "rewritten_queries": [normalized_query],
        }

    req = StructuredGenerationRequest(
        prompt=(
            "Rewrite the academic search query into at most 2 concise alternative search "
            "formulations preserving all technical terms, math, and language. "
            f"Query: {normalized_query}"
        ),
        system_prompt="Return only meaning-preserving search queries. Never translate or invent.",
        output_schema=QueryRewriteLLMOutput,
        temperature=0.0,
        metadata=metadata,
    )
    resp = await llm_provider.generate_structured_with_usage(req)
    out = resp.output
    assert isinstance(out, QueryRewriteLLMOutput)

    seen = {normalized_query.lower()}
    valid: list[str] = []
    for item in out.rewritten_queries:
        cleaned = " ".join(item.split()).strip()
        if not cleaned or len(cleaned) > 500:
            continue
        if cleaned.lower() in seen:
            continue
        seen.add(cleaned.lower())
        valid.append(cleaned)
        if len(valid) >= max_rewrites:
            break
    return valid


class QueryIntelligenceService:
    """Coordinates query understanding, expansion, decomposition, and optional rewriting."""

    async def analyze(
        self,
        raw_query: str,
        *,
        config: QueryIntelligenceConfig | None = None,
        has_course_filter: bool = False,
        has_lecture_filter: bool = False,
        llm_provider: BaseLLMProvider | None = None,
        allow_external_transmission: bool = False,
        ollama_allow_remote: bool = False,
    ) -> QueryIntelligenceResult:
        t0 = time.perf_counter()
        cfg = config or QueryIntelligenceConfig()
        base_processed = process_retrieval_query(raw_query, max_length=cfg.max_query_length)
        query_types = classify_query(
            base_processed.normalized_query,
            has_course_filter=has_course_filter,
            has_lecture_filter=has_lecture_filter,
        )

        if not cfg.enabled:
            return QueryIntelligenceResult(
                original_query=raw_query,
                processed_query=base_processed,
                query_types=query_types,
                query_variants=[base_processed],
                decomposed_subqueries=[],
                expanded_terms=[],
                used_llm_rewrite=False,
                processing_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            )

        variant_strings: list[str] = [base_processed.normalized_query]
        seen_lower: set[str] = {base_processed.normalized_query.lower()}
        expanded_terms: list[str] = []
        subqueries: list[str] = []
        used_rewrite = False
        warnings: list[str] = []

        if cfg.enable_expansion:
            terms, expanded_str = expand_query_terms(
                base_processed.normalized_query,
                max_expansions=cfg.max_expansions,
            )
            expanded_terms = terms
            if expanded_str and expanded_str.lower() not in seen_lower:
                seen_lower.add(expanded_str.lower())
                variant_strings.append(expanded_str)

        if cfg.enable_decomposition:
            subqueries = decompose_query(
                base_processed.normalized_query,
                query_types=query_types,
                max_subqueries=cfg.max_subqueries,
            )
            for sub in subqueries:
                if sub.lower() not in seen_lower:
                    seen_lower.add(sub.lower())
                    variant_strings.append(sub)

        if cfg.enable_llm_rewrite and llm_provider is not None:
            try:
                rewrites = await rewrite_query_with_llm(
                    normalized_query=base_processed.normalized_query,
                    llm_provider=llm_provider,
                    allow_external_transmission=allow_external_transmission,
                    ollama_allow_remote=ollama_allow_remote,
                )
                used_rewrite = True
                for rw in rewrites:
                    if rw.lower() not in seen_lower:
                        seen_lower.add(rw.lower())
                        variant_strings.append(rw)
            except Exception as exc:
                warnings.append(f"Query rewrite skipped ({type(exc).__name__}); used original.")

        # Bound total variants and validate each via process_retrieval_query
        bounded = variant_strings[: max(1, cfg.max_variants)]
        processed_variants: list[ProcessedQuery] = [base_processed]
        for v in bounded[1:]:
            try:
                processed_variants.append(
                    process_retrieval_query(v, max_length=cfg.max_query_length)
                )
            except Exception:
                continue

        return QueryIntelligenceResult(
            original_query=raw_query,
            processed_query=base_processed,
            query_types=query_types,
            query_variants=processed_variants,
            decomposed_subqueries=subqueries,
            expanded_terms=expanded_terms,
            used_llm_rewrite=used_rewrite,
            processing_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            warnings=warnings,
        )
