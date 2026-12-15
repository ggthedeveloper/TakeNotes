"""Calibrated evidence-sufficiency evaluation to reject incidental generic FTS matches."""

from __future__ import annotations

from dataclasses import dataclass

from app.rag.context import AssembledEvidenceItem
from app.rag.query import extract_safe_fts_tokens

_GENERIC_FILLER_TERMS = {
    "the",
    "for",
    "and",
    "are",
    "was",
    "were",
    "with",
    "from",
    "that",
    "this",
    "these",
    "those",
    "into",
    "onto",
    "than",
    "then",
    "also",
    "can",
    "could",
    "would",
    "should",
    "will",
    "have",
    "has",
    "had",
    "not",
    "but",
    "its",
    "you",
    "your",
    "there",
    "their",
    "they",
    "them",
    "been",
    "being",
    "such",
    "only",
    "very",
    "more",
    "most",
    "some",
    "much",
    "many",
    "each",
    "all",
    "any",
    "both",
    "few",
    "other",
    "same",
    "over",
    "under",
    "after",
    "before",
    "during",
    "through",
    "within",
    "without",
    "per",
    "via",
    "please",
    "tell",
    "simply",
    "simpler",
    "elaborate",
    "clarify",
    "continue",
    "previous",
    "earlier",
    "above",
    "what",
    "which",
    "where",
    "when",
    "how",
    "why",
    "who",
    "does",
    "explain",
    "define",
    "compare",
    "difference",
    "between",
    "give",
    "example",
    "examples",
    "about",
    "using",
    "used",
    "based",
    "work",
    "works",
    "law",
    "laws",
    "cycle",
    "cycles",
    "system",
    "systems",
    "theory",
    "model",
    "models",
    "method",
    "methods",
    "rule",
    "rules",
    "type",
    "types",
    "form",
    "state",
    "value",
    "values",
    "time",
    "data",
    "note",
    "notes",
    "lecture",
    "course",
    "courses",
    "concept",
    "concepts",
    "topic",
    "kya",
    "hai",
    "hain",
    "kaise",
    "aur",
    "mein",
}


_TARGET_MEASUREMENT_TOKENS = {
    "depth",
    "diameter",
    "thickness",
    "velocity",
    "volume",
    "width",
    "length",
    "height",
    "weight",
    "mass",
    "temperature",
    "pressure",
    "wavelength",
    "voltage",
    "current",
    "resistance",
    "latency",
    "throughput",
    "population",
    "budget",
    "cost",
    "price",
    "salary",
    "age",
    "radius",
    "circumference",
    "concentration",
    "viscosity",
    "humidity",
    "speed",
    "pipe",
}


@dataclass(frozen=True)
class SufficiencyResult:
    """Outcome of evidence-sufficiency verification."""

    is_sufficient: bool
    reason: str
    matched_substantive_tokens: int
    total_substantive_tokens: int
    missing_target_terms: tuple[str, ...] = ()


def evaluate_evidence_sufficiency(
    *,
    query: str,
    selected_evidence: list[AssembledEvidenceItem],
    semantic_pass_threshold: float = 0.78,
    allow_semantic_override: bool = False,
) -> SufficiencyResult:
    """Reject incidental generic-word FTS matches without substantive or semantic hits."""
    if not selected_evidence:
        return SufficiencyResult(
            is_sufficient=False,
            reason="no_retrieved_evidence",
            matched_substantive_tokens=0,
            total_substantive_tokens=0,
        )

    tokens = extract_safe_fts_tokens(query)
    substantive = [
        tok.lower()
        for tok in tokens
        if tok.lower() not in _GENERIC_FILLER_TERMS and len(tok) > 2
    ]
    if not substantive:
        return SufficiencyResult(
            is_sufficient=True,
            reason="no_substantive_filter_needed",
            matched_substantive_tokens=0,
            total_substantive_tokens=0,
        )

    haystack_tokens = {
        t.lower()
        for item in selected_evidence
        for t in extract_safe_fts_tokens(
            f"{item.evidence.course_name or ''} {item.evidence.lecture_title} "
            f"{item.evidence.transcript_text}"
        )
    }

    matched = sum(1 for tok in substantive if tok in haystack_tokens)
    requested_targets = [tok for tok in substantive if tok in _TARGET_MEASUREMENT_TOKENS]
    missing_targets = tuple(tok for tok in requested_targets if tok not in haystack_tokens)
    if missing_targets:
        return SufficiencyResult(
            is_sufficient=False,
            reason="missing_requested_target_detail",
            matched_substantive_tokens=matched,
            total_substantive_tokens=len(substantive),
            missing_target_terms=missing_targets,
        )

    # Also verify sentence-level co-occurrence and modifier adjacency:
    # if a target measurement token (e.g. "depth" in "flood depth" vs unrelated "tree depth")
    # appears in the library, at least one sentence must pair it with >= 2 other substantive
    # query tokens AND preserve any direct modifier-target bigram (e.g. "flood depth").
    if requested_targets:
        import re

        query_words = [w.lower() for w in re.findall(r"[a-zA-Z0-9]+", query)]
        modifier_pairs: list[tuple[str, str]] = []
        for idx in range(1, len(query_words)):
            w_prev, w_cur = query_words[idx - 1], query_words[idx]
            if (
                w_cur in requested_targets
                and w_prev not in _GENERIC_FILLER_TERMS
                and len(w_prev) > 2
            ):
                modifier_pairs.append((w_prev, w_cur))

        other_substantive = [tok for tok in substantive if tok not in _TARGET_MEASUREMENT_TOKENS]
        if other_substantive or modifier_pairs:
            needed_co = min(2, len(other_substantive))
            has_cooccurrence = False
            for item in selected_evidence:
                for sent in re.split(r"(?<=[.?!।])\s+", item.evidence.transcript_text):
                    sent_words = [w.lower() for w in re.findall(r"[a-zA-Z0-9]+", sent)]
                    sent_toks = {t.lower() for t in extract_safe_fts_tokens(sent)}
                    if any(rt in sent_toks for rt in requested_targets):
                        co_hits = sum(1 for ot in other_substantive if ot in sent_toks)
                        pair_ok = True
                        if modifier_pairs:
                            pair_ok = any(
                                any(
                                    sent_words[i] == mod
                                    and tgt in sent_words[i + 1 : i + 4]
                                    for i in range(len(sent_words))
                                )
                                for mod, tgt in modifier_pairs
                            )
                        if co_hits >= needed_co and pair_ok:
                            has_cooccurrence = True
                            break
                if has_cooccurrence:
                    break
            if not has_cooccurrence:
                return SufficiencyResult(
                    is_sufficient=False,
                    reason="missing_requested_target_detail",
                    matched_substantive_tokens=matched,
                    total_substantive_tokens=len(substantive),
                    missing_target_terms=tuple(requested_targets),
                )

    if matched > 0 and len(substantive) >= 4 and (matched / len(substantive)) < 0.25:
        return SufficiencyResult(
            is_sufficient=False,
            reason="low_substantive_coverage",
            matched_substantive_tokens=matched,
            total_substantive_tokens=len(substantive),
        )

    if matched > 0:
        return SufficiencyResult(
            is_sufficient=True,
            reason="substantive_token_match",
            matched_substantive_tokens=matched,
            total_substantive_tokens=len(substantive),
        )

    if allow_semantic_override:
        max_sem = max(
            (
                item.evidence.semantic_score
                for item in selected_evidence
                if item.evidence.semantic_score is not None
            ),
            default=None,
        )
        if max_sem is not None and max_sem >= semantic_pass_threshold:
            return SufficiencyResult(
                is_sufficient=True,
                reason="strong_semantic_match",
                matched_substantive_tokens=0,
                total_substantive_tokens=len(substantive),
            )

    return SufficiencyResult(
        is_sufficient=False,
        reason="incidental_generic_overlap_only",
        matched_substantive_tokens=0,
        total_substantive_tokens=len(substantive),
    )
