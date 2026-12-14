"""Multi-pass Lecture Understanding Engine preserving teaching sequence and traceability."""

import asyncio
import hashlib
import json
import re
from collections.abc import Callable
from typing import Any

from app.ingestion.cache import MetadataCache, get_metadata_cache
from app.providers.contracts import StructuredGenerationRequest
from app.providers.interfaces.base import BaseLLMProvider
from app.understanding.chunker import TranscriptChunk, chunk_transcript, estimate_tokens
from app.understanding.preprocessor import PreprocessedTranscript
from app.understanding.schemas import (
    Comparison,
    Concept,
    DefinitionItem,
    Equation,
    Example,
    ImportantPoint,
    LectureUnderstanding,
    Pass1OverviewOutput,
    Pass2TopicBoundary,
    Pass2TopicPlan,
    Pass3ChunkExtraction,
    QualityReport,
    SourceReference,
    TeachingSequenceStep,
    Topic,
)
from app.understanding.validator import validate_and_score_understanding

_LANGUAGE_GUIDANCE = {
    "en": "Write explanations in clear academic English.",
    "hi": (
        "Write explanations in clear Hindi (Devanagari script), while keeping core scientific "
        "and technical terms in English or alongside Hindi so terminology is never mistranslated."
    ),
    "hinglish": (
        "Write explanations in clear Hinglish (Romanized Hindi + English technical terminology), "
        "preserving exact technical and mathematical terms in English."
    ),
}

_DEPTH_GUIDANCE = {
    "concise": "Focus on essential concepts, key formulas, and primary examples concisely.",
    "standard": "Provide thorough academic explanations, definitions, examples, and equations.",
    "deep": "Provide exhaustive step-by-step explanations, derivations, nuances, and comparisons.",
}


def _merge_usage(acc: dict[str, int], delta: dict[str, int]) -> None:
    for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
        acc[k] = acc.get(k, 0) + int(delta.get(k, 0))


def _first_start_time(refs: list[SourceReference]) -> float:
    if not refs:
        return float("inf")
    return min(r.start_time for r in refs)


def _merge_refs(left: list[SourceReference], right: list[SourceReference]) -> list[SourceReference]:
    seen: set[tuple[str, ...]] = set()
    merged: list[SourceReference] = []
    for ref in [*left, *right]:
        key = tuple(ref.transcript_segment_ids)
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        merged.append(ref)
    return merged


_TITLE_MATH_REPLACEMENTS = (
    (r"\lambda", "λ"),
    (r"\alpha", "α"),
    (r"\beta", "β"),
    (r"\gamma", "γ"),
    (r"\delta", "δ"),
    (r"\theta", "θ"),
    (r"\sigma", "σ"),
    (r"\mu", "μ"),
    (r"\pi", "π"),
    (r"\infty", "∞"),
    (r"\cdot", "·"),
    (r"\times", "×"),
    (r"\leq", "≤"),
    (r"\geq", "≥"),
    (r"\neq", "≠"),
    (r"\approx", "≈"),
    (r"\det", "det"),
    (r"\sum", "Σ"),
    (r"\int", "∫"),
)


def _normalize_latex_for_title(inner: str) -> str:
    text = inner.strip()
    for src, dst in _TITLE_MATH_REPLACEMENTS:
        text = text.replace(src, dst)
    text = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"\1/\2", text)
    text = re.sub(r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)", text)
    text = re.sub(r"\\(?:mathbf|mathrm|mathit|text|vec|hat|bar)\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\([A-Za-z]+)", r"\1", text)
    return " ".join(text.split())


def _safe_title_snippet(text: str, *, limit: int = 60, strip_dollars: bool = True) -> str:
    """Trim a snippet to word boundaries without slicing inside inline LaTeX delimiters."""
    cleaned = " ".join(text.strip().split())
    if strip_dollars:
        cleaned = re.sub(
            r"\$\$([^$\n]+)\$\$", lambda m: _normalize_latex_for_title(m.group(1)), cleaned
        )
        cleaned = re.sub(
            r"\$([^$\n]+)\$", lambda m: _normalize_latex_for_title(m.group(1)), cleaned
        )
        cleaned = cleaned.replace("$", "")
    if len(cleaned) <= limit:
        return cleaned.rstrip(".,:; ")
    candidate = cleaned[:limit]
    if " " in candidate:
        candidate = candidate.rsplit(" ", 1)[0]
    if candidate.count("$$") % 2 == 1:
        candidate = candidate.rsplit("$$", 1)[0].rstrip()
    if candidate.count("$") % 2 == 1:
        candidate = candidate.rsplit("$", 1)[0].rstrip()
    return candidate.rstrip(".,:; ") or cleaned[:limit].rstrip(".,:; ")


_LATEX_COMMAND_HINT_RE = re.compile(
    r"\\(?:frac|dfrac|tfrac|sum|int|prod|det|sqrt|begin|mathbf|mathrm|lambda|alpha|beta|theta|sigma|pi)\b"
)


def _extract_mock_equation(text: str) -> tuple[str, bool]:
    """Extract an explicit equation or valid LaTeX expression without mangling braces."""
    for pat in (
        r"\$\$([^$\n]*=[^$\n]*)\$\$",
        r"\$([^$\n]*=[^$\n]*)\$",
        r"\\\[(.+?=.*?)\\\]",
        r"\\\((.+?=.*?)\\\)",
    ):
        m = re.search(pat, text)
        if m:
            return m.group(1).strip(), True

    if "=" in text:
        tok = r"[A-Za-z0-9_\\^{}()+\-*/|]+"
        rhs_tok = r"[A-Za-z0-9_\\^{}()+\-*/|]+"
        plain_match = re.search(
            rf"({tok}(?:[ \t]+{tok}){{0,3}}[ \t]*=[ \t]*{rhs_tok}(?:[ \t]+{rhs_tok}){{0,4}})",
            text,
        )
        if plain_match and "=" in plain_match.group(1):
            return plain_match.group(1).strip().rstrip(".,:; "), True
        return text.strip(), True

    for pat in (
        r"\$\$([^$\n]+)\$\$",
        r"\$([^$\n]+)\$",
        r"\\\[(.+?)\\\]",
        r"\\\((.+?)\\\)",
    ):
        m = re.search(pat, text)
        if m and m.group(1).strip():
            return m.group(1).strip(), True

    if _LATEX_COMMAND_HINT_RE.search(text):
        cmd_match = re.search(r"(\\[A-Za-z]+[A-Za-z0-9_\\^{}()+\-*/|, \t]*)", text)
        if cmd_match:
            return cmd_match.group(1).strip().rstrip(".,:; "), True

    return text, False


def _build_deterministic_mock_pass1(
    lecture_title: str,
    preprocessed: PreprocessedTranscript,
    output_language: str,
) -> dict[str, Any]:
    first_para = preprocessed.paragraphs[0].text if preprocessed.paragraphs else lecture_title
    last_para = preprocessed.paragraphs[-1].text if preprocessed.paragraphs else ""
    overview_excerpt = _safe_title_snippet(first_para, limit=240, strip_dollars=False)
    conclusion_excerpt = _safe_title_snippet(last_para, limit=240, strip_dollars=False)
    return Pass1OverviewOutput(
        subject="Academic Lecture",
        main_topic=lecture_title,
        overview=(
            f"[{output_language}] Grounded overview based on lecture transcript: "
            f"{overview_excerpt}"
        ),
        learning_objectives=[f"Understand core concepts covered in {lecture_title}"],
        conclusion=conclusion_excerpt,
    ).model_dump()


def _build_deterministic_mock_pass2(
    preprocessed: PreprocessedTranscript,
    chunks: list[TranscriptChunk],
) -> dict[str, Any]:
    topics = []
    for idx, chunk in enumerate(chunks, start=1):
        first_seg = preprocessed.segment_map.get(chunk.primary_segment_ids[0])
        snippet = _safe_title_snippet(first_seg.text, limit=60) if first_seg else f"Section {idx}"
        topics.append(
            Pass2TopicBoundary(
                title=f"Part {idx}: {snippet}",
                description=(
                    f"Concepts introduced between {chunk.start_time:.1f}s "
                    f"and {chunk.end_time:.1f}s."
                ),
                subtopics=[],
                start_time=chunk.start_time,
                end_time=chunk.end_time,
                segment_ids=chunk.primary_segment_ids[:4],
            )
        )
    return Pass2TopicPlan(topics=topics).model_dump()


def _build_deterministic_mock_pass3(
    chunk: TranscriptChunk,
    preprocessed: PreprocessedTranscript,
) -> dict[str, Any]:
    """Synthesize deterministic transcript-grounded extraction from chunk segments."""
    primary = [
        preprocessed.segment_map[sid]
        for sid in chunk.primary_segment_ids
        if sid in preprocessed.segment_map
    ]
    if not primary:
        return Pass3ChunkExtraction().model_dump()

    lead = primary[0]
    lead_ref = SourceReference(
        transcript_segment_ids=[lead.segment_id],
        start_time=lead.start_time,
        end_time=lead.end_time,
        source_text=lead.text,
    )

    concepts: list[Concept] = [
        Concept(
            concept_id=f"c_{chunk.sequence_number}_1",
            title=_safe_title_snippet(lead.text, limit=64),
            definition=lead.text,
            detailed_explanation=" ".join(s.text for s in primary[:2]),
            importance="Introduced in lecture sequence.",
            sequence_number=1,
            prerequisites=[],
            related_concepts=[],
            evidence_origin="transcript_supported",
            source_references=[lead_ref],
        )
    ]

    definitions: list[DefinitionItem] = []
    examples: list[Example] = []
    equations: list[Equation] = []
    comparisons: list[Comparison] = []
    important_points: list[ImportantPoint] = []

    for seg in primary:
        lower = seg.text.lower()
        seg_ref = SourceReference(
            transcript_segment_ids=[seg.segment_id],
            start_time=seg.start_time,
            end_time=seg.end_time,
            source_text=seg.text,
        )
        if "defined as" in lower or "means" in lower or "definition" in lower:
            raw_term = seg.text.split(" is ")[0] if " is " in seg.text else "Key Term"
            definitions.append(
                DefinitionItem(
                    definition_id=f"d_{chunk.sequence_number}_{len(definitions) + 1}",
                    term=_safe_title_snippet(raw_term, limit=50) or "Key Term",
                    definition=seg.text,
                    context="Derived from lecture explanation.",
                    sequence_number=len(definitions) + 1,
                    evidence_origin="transcript_supported",
                    source_references=[seg_ref],
                )
            )
        if "example" in lower or "suppose" in lower or "problem" in lower:
            examples.append(
                Example(
                    example_id=f"ex_{chunk.sequence_number}_{len(examples) + 1}",
                    title=f"Lecture Example ({seg.start_time:.0f}s)",
                    problem_statement=seg.text,
                    solution_steps=[seg.text],
                    final_answer=None,
                    example_type="professor_example",
                    is_professor_provided=True,
                    sequence_number=len(examples) + 1,
                    evidence_origin="transcript_supported",
                    source_references=[seg_ref],
                )
            )
        if (
            "=" in seg.text
            or "$" in seg.text
            or re.search(r"\b(?:equation|formula)\b", lower)
            or _LATEX_COMMAND_HINT_RE.search(seg.text)
        ):
            expr, has_valid_math = _extract_mock_equation(seg.text)
            equations.append(
                Equation(
                    equation_id=f"eq_{chunk.sequence_number}_{len(equations) + 1}",
                    description=f"Equation at {seg.start_time:.1f}s",
                    latex_expression=expr,
                    variables={},
                    units={},
                    derivation_steps=[seg.text],
                    numerical_substitutions=[],
                    final_result=None,
                    is_uncertain=not has_valid_math,
                    uncertainty_note=(
                        "Spoken formula without explicit '=' or LaTeX notation; verify notation."
                        if not has_valid_math
                        else None
                    ),
                    sequence_number=len(equations) + 1,
                    evidence_origin="transcript_supported",
                    source_references=[seg_ref],
                )
            )
        if "whereas" in lower or "compared to" in lower or "difference between" in lower:
            comparisons.append(
                Comparison(
                    comparison_id=f"cmp_{chunk.sequence_number}_{len(comparisons) + 1}",
                    title="Concept Comparison",
                    compared_items=["Concept A", "Concept B"],
                    criteria=[],
                    summary=seg.text,
                    sequence_number=len(comparisons) + 1,
                    evidence_origin="transcript_supported",
                    source_references=[seg_ref],
                )
            )
        if any(
            kw in lower
            for kw in ("important", "note that", "remember", "conclusion")
        ):
            category = "conclusion" if "conclusion" in lower else "lecturer_emphasis"
            important_points.append(
                ImportantPoint(
                    point_id=f"pt_{chunk.sequence_number}_{len(important_points) + 1}",
                    category=category,
                    statement=seg.text,
                    sequence_number=len(important_points) + 1,
                    evidence_origin="transcript_supported",
                    source_references=[seg_ref],
                )
            )

    # Ensure every primary segment is traceable in the mock pass so coverage reflects real grounding
    if len(primary) > 1 and not important_points:
        tail = primary[-1]
        important_points.append(
            ImportantPoint(
                point_id=f"pt_{chunk.sequence_number}_1",
                category="observation",
                statement=tail.text,
                sequence_number=1,
                evidence_origin="transcript_supported",
                source_references=[
                    SourceReference(
                        transcript_segment_ids=[tail.segment_id],
                        start_time=tail.start_time,
                        end_time=tail.end_time,
                        source_text=tail.text,
                    )
                ],
            )
        )

    return Pass3ChunkExtraction(
        concepts=concepts,
        definitions=definitions,
        examples=examples,
        equations=equations,
        comparisons=comparisons,
        important_points=important_points,
    ).model_dump()


class LectureUnderstandingPipeline:
    """Controlled 6-pass lecture understanding pipeline."""

    def __init__(
        self,
        *,
        llm: BaseLLMProvider,
        cache: MetadataCache | None = None,
        max_chunk_tokens: int = 1800,
        overlap_tokens: int = 200,
        max_concurrency: int = 3,
        cache_ttl_seconds: int = 1800,
    ) -> None:
        self.llm = llm
        self.cache = cache or get_metadata_cache()
        self.max_chunk_tokens = max_chunk_tokens
        self.overlap_tokens = overlap_tokens
        self.max_concurrency = max(1, max_concurrency)
        self.cache_ttl_seconds = cache_ttl_seconds

    def _lang_prompt(self, output_language: str, depth: str) -> str:
        lang_note = _LANGUAGE_GUIDANCE.get(output_language, _LANGUAGE_GUIDANCE["en"])
        depth_note = _DEPTH_GUIDANCE.get(depth, _DEPTH_GUIDANCE["standard"])
        return (
            f"{lang_note} {depth_note} "
            "Preserve the professor's exact teaching sequence. "
            "Never fabricate facts, examples, equations, or segment IDs. "
            "Every extracted item must cite valid [seg:<id>|...] segment IDs from the prompt."
        )

    async def run(
        self,
        *,
        lecture_id: str,
        lecture_title: str,
        preprocessed: PreprocessedTranscript,
        output_language: str = "en",
        analysis_depth: str = "standard",
        on_stage: Callable[[str, int], None] | None = None,
        on_chunk_complete: Callable[[TranscriptChunk, Pass3ChunkExtraction], None] | None = None,
    ) -> tuple[LectureUnderstanding, list[TranscriptChunk], dict[str, int]]:
        token_usage: dict[str, int] = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "estimated_input_tokens": sum(estimate_tokens(s.text) for s in preprocessed.segments),
        }

        # Chunking
        chunks = chunk_transcript(
            preprocessed,
            max_chunk_tokens=self.max_chunk_tokens,
            overlap_tokens=self.overlap_tokens,
        )

        # PASS 1 — Transcript Analysis (Overview & Broad Arc)
        if on_stage:
            on_stage("preprocessing", 20)
        outline_sample = "\n".join(
            f"[{p.start_time:.1f}s-{p.end_time:.1f}s] {p.text[:300]}"
            for p in preprocessed.paragraphs[:20]
        )
        p1_meta = (
            {
                "mock_output": _build_deterministic_mock_pass1(
                    lecture_title, preprocessed, output_language
                )
            }
            if self.llm.provider_name == "mock"
            else {}
        )
        p1_resp = await self.llm.generate_structured_with_usage(
            StructuredGenerationRequest(
                system_prompt=self._lang_prompt(output_language, analysis_depth),
                prompt=(
                    f"Lecture Title: {lecture_title}\n"
                    f"Detected Language: {preprocessed.detected_language}\n"
                    f"Paragraphs:\n{outline_sample}\n\n"
                    "Identify subject, main_topic, overview, learning_objectives, and conclusion."
                ),
                output_schema=Pass1OverviewOutput,
                metadata=p1_meta,
            )
        )
        _merge_usage(token_usage, p1_resp.usage)
        pass1: Pass1OverviewOutput = p1_resp.output  # type: ignore[assignment]

        # PASS 2 — Topic Segmentation
        if on_stage:
            on_stage("analyzing_chunks", 35)
        para_index = "\n".join(
            f"[{p.start_time:.1f}s-{p.end_time:.1f}s | segs={','.join(p.segment_ids[:4])}] "
            f"{p.text[:220]}"
            for p in preprocessed.paragraphs
        )
        p2_meta = (
            {"mock_output": _build_deterministic_mock_pass2(preprocessed, chunks)}
            if self.llm.provider_name == "mock"
            else {}
        )
        p2_resp = await self.llm.generate_structured_with_usage(
            StructuredGenerationRequest(
                system_prompt=self._lang_prompt(output_language, analysis_depth),
                prompt=(
                    f"Lecture Title: {lecture_title}\n"
                    f"Identify ordered topic boundaries preserving the professor's sequence:\n"
                    f"{para_index}"
                ),
                output_schema=Pass2TopicPlan,
                metadata=p2_meta,
            )
        )
        _merge_usage(token_usage, p2_resp.usage)
        pass2: Pass2TopicPlan = p2_resp.output  # type: ignore[assignment]

        # PASS 3 — Detailed Concept Extraction per Chunk (cached + bounded concurrency)
        semaphore = asyncio.Semaphore(self.max_concurrency)

        async def _extract_chunk(chunk: TranscriptChunk) -> Pass3ChunkExtraction:
            cache_digest = hashlib.sha256(
                f"{self.llm.provider_name}:{self.llm.default_model}:{output_language}:{analysis_depth}:{chunk.transcript_text}".encode()
            ).hexdigest()
            cached = (
                self.cache.get_json(f"chunk:{cache_digest}") if self.cache_ttl_seconds > 0 else None
            )
            if cached is not None:
                extraction = Pass3ChunkExtraction.model_validate(cached)
            else:
                async with semaphore:
                    p3_meta = (
                        {"mock_output": _build_deterministic_mock_pass3(chunk, preprocessed)}
                        if self.llm.provider_name == "mock"
                        else {}
                    )
                    resp = await self.llm.generate_structured_with_usage(
                        StructuredGenerationRequest(
                            system_prompt=self._lang_prompt(output_language, analysis_depth),
                            prompt=(
                                f"Chunk {chunk.sequence_number} "
                                f"({chunk.start_time:.1f}s - {chunk.end_time:.1f}s).\n"
                                "Extract concepts, definitions, professor examples, "
                                "LaTeX equations, comparisons, and important points "
                                "with exact [seg:<id>|...] citations.\n\n"
                                f"{chunk.transcript_text}"
                            ),
                            output_schema=Pass3ChunkExtraction,
                            metadata=p3_meta,
                        )
                    )
                    _merge_usage(token_usage, resp.usage)
                    extraction = resp.output  # type: ignore[assignment]
                    if self.cache_ttl_seconds > 0:
                        self.cache.set_json(
                            f"chunk:{cache_digest}",
                            json.loads(extraction.model_dump_json()),
                        )

            if on_chunk_complete:
                on_chunk_complete(chunk, extraction)
            return extraction

        chunk_results = await asyncio.gather(*[_extract_chunk(ch) for ch in chunks])

        # PASS 4 — Cross-Chunk Reconciliation (preserve first-appearance teaching order)
        if on_stage:
            on_stage("reconciling", 75)

        merged_concepts: dict[str, Concept] = {}
        ordered_concept_keys: list[str] = []
        definitions: list[DefinitionItem] = []
        examples: list[Example] = []
        equations: list[Equation] = []
        comparisons: list[Comparison] = []
        important_points: list[ImportantPoint] = []

        for extraction in chunk_results:
            for concept in extraction.concepts:
                key = concept.title.strip().lower()
                if key in merged_concepts:
                    existing = merged_concepts[key]
                    if (
                        concept.detailed_explanation
                        and concept.detailed_explanation not in existing.detailed_explanation
                    ):
                        existing.detailed_explanation = (
                            f"{existing.detailed_explanation} {concept.detailed_explanation}"
                        ).strip()
                    existing.source_references = _merge_refs(
                        existing.source_references, concept.source_references
                    )
                    existing.related_concepts = list(
                        dict.fromkeys([*existing.related_concepts, *concept.related_concepts])
                    )
                    existing.prerequisites = list(
                        dict.fromkeys([*existing.prerequisites, *concept.prerequisites])
                    )
                else:
                    merged_concepts[key] = concept.model_copy()
                    ordered_concept_keys.append(key)

            definitions.extend(extraction.definitions)
            examples.extend(extraction.examples)
            equations.extend(extraction.equations)
            comparisons.extend(extraction.comparisons)
            important_points.extend(extraction.important_points)

        concepts = [merged_concepts[k] for k in ordered_concept_keys]
        concepts.sort(key=lambda c: _first_start_time(c.source_references))
        for idx, c in enumerate(concepts, start=1):
            c.sequence_number = idx
            c.concept_id = f"concept_{idx}"

        for collection, prefix in (
            (definitions, "def"),
            (examples, "ex"),
            (equations, "eq"),
            (comparisons, "cmp"),
            (important_points, "pt"),
        ):
            collection.sort(key=lambda item: _first_start_time(item.source_references))
            for idx, item in enumerate(collection, start=1):
                item.sequence_number = idx
                id_attr = {
                    "def": "definition_id",
                    "ex": "example_id",
                    "eq": "equation_id",
                    "cmp": "comparison_id",
                    "pt": "point_id",
                }[prefix]
                setattr(item, id_attr, f"{prefix}_{idx}")

        # PASS 5 — Structured Output & Teaching Sequence Assembly
        topics: list[Topic] = []
        for idx, t in enumerate(pass2.topics, start=1):
            valid_seg_ids = [sid for sid in t.segment_ids if sid in preprocessed.segment_map]
            topic_refs = (
                [
                    SourceReference(
                        transcript_segment_ids=valid_seg_ids,
                        start_time=min(
                            preprocessed.segment_map[sid].start_time for sid in valid_seg_ids
                        ),
                        end_time=max(
                            preprocessed.segment_map[sid].end_time for sid in valid_seg_ids
                        ),
                        source_text=preprocessed.segment_map[valid_seg_ids[0]].text[:240],
                    )
                ]
                if valid_seg_ids
                else []
            )
            matching_concept_ids = [
                c.concept_id
                for c in concepts
                if c.source_references
                and c.source_references[0].start_time >= t.start_time
                and c.source_references[0].start_time <= max(t.end_time, t.start_time)
            ]
            topics.append(
                Topic(
                    topic_id=f"topic_{idx}",
                    title=t.title,
                    description=t.description,
                    subtopics=t.subtopics,
                    sequence_number=idx,
                    start_time=t.start_time,
                    end_time=max(t.start_time, t.end_time),
                    concept_ids=matching_concept_ids,
                    source_references=topic_refs,
                )
            )

        # Build chronological teaching sequence from transcript evidence
        raw_steps: list[tuple[float, str, str, str, str, list[SourceReference]]] = []
        for topic in topics:
            raw_steps.append(
                (
                    topic.start_time,
                    "topic",
                    topic.title,
                    topic.description,
                    topic.topic_id,
                    topic.source_references,
                )
            )
        for d in definitions:
            raw_steps.append(
                (
                    _first_start_time(d.source_references),
                    "definition",
                    d.term,
                    d.definition,
                    d.definition_id,
                    d.source_references,
                )
            )
        for c in concepts:
            raw_steps.append(
                (
                    _first_start_time(c.source_references),
                    "explanation",
                    c.title,
                    c.detailed_explanation,
                    c.concept_id,
                    c.source_references,
                )
            )
        for ex in examples:
            raw_steps.append(
                (
                    _first_start_time(ex.source_references),
                    "example",
                    ex.title,
                    ex.problem_statement,
                    ex.example_id,
                    ex.source_references,
                )
            )
        for eq in equations:
            raw_steps.append(
                (
                    _first_start_time(eq.source_references),
                    "derivation",
                    eq.description,
                    eq.latex_expression,
                    eq.equation_id,
                    eq.source_references,
                )
            )
        for cmp_item in comparisons:
            raw_steps.append(
                (
                    _first_start_time(cmp_item.source_references),
                    "comparison",
                    cmp_item.title,
                    cmp_item.summary,
                    cmp_item.comparison_id,
                    cmp_item.source_references,
                )
            )

        raw_steps.sort(key=lambda item: item[0])
        teaching_sequence: list[TeachingSequenceStep] = []
        for idx, (ts, stage_type, title, summary, ref_id, refs) in enumerate(raw_steps, start=1):
            start_t = 0.0 if ts == float("inf") else ts
            end_t = max([r.end_time for r in refs], default=start_t)
            teaching_sequence.append(
                TeachingSequenceStep(
                    step_number=idx,
                    stage_type=stage_type,  # type: ignore[arg-type]
                    title=title,
                    summary=summary,
                    start_time=start_t,
                    end_time=end_t,
                    referenced_ids=[ref_id],
                    source_references=refs,
                )
            )

        understanding = LectureUnderstanding(
            lecture_id=lecture_id,
            lecture_title=lecture_title,
            detected_language=preprocessed.detected_language,
            output_language=output_language,
            subject=pass1.subject,
            main_topic=pass1.main_topic,
            overview=pass1.overview,
            learning_objectives=pass1.learning_objectives,
            topic_sequence=topics,
            teaching_sequence=teaching_sequence,
            concepts=concepts,
            definitions=definitions,
            examples=examples,
            equations=equations,
            comparisons=comparisons,
            important_points=important_points,
            conclusion=pass1.conclusion,
            source_coverage=0.0,
            quality_report=QualityReport(
                transcript_coverage=0.0,
                covered_segment_count=0,
                total_segment_count=len(preprocessed.segments),
            ),
        )

        # PASS 6 — Quality Validation & Hallucination Control
        if on_stage:
            on_stage("validating", 90)
        validated = validate_and_score_understanding(understanding, preprocessed)
        return validated, chunks, token_usage
