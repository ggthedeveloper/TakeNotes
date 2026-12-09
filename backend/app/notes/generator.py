"""Topic-wise Intelligent Notes Generation Pipeline (Phase 4)."""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from app.core.config import Settings, get_settings
from app.ingestion.cache import MetadataCache, get_metadata_cache
from app.notes.coverage import evaluate_notes_coverage
from app.notes.diagrams import build_topic_diagram
from app.notes.math_verifier import verify_notes_document_math
from app.notes.schemas import (
    ContentBlock,
    CustomGenerationOptions,
    FormulaSheetEntry,
    GlossaryEntry,
    LectureNotesDocument,
    NotesGenerationMode,
    NotesSection,
    NotesSubsection,
    SolvedProblemData,
    TableOfContentsItem,
    TopicSectionDraft,
)
from app.providers.contracts import StructuredGenerationRequest
from app.providers.interfaces.base import BaseLLMProvider
from app.understanding.preprocessor import PreprocessedTranscript
from app.understanding.schemas import (
    Comparison,
    Concept,
    DefinitionItem,
    Equation,
    Example,
    ImportantPoint,
    LectureUnderstanding,
    OutputLanguage,
    Topic,
)

ProgressCallback = Callable[[str, int], Awaitable[None]]

MODE_INSTRUCTIONS: dict[NotesGenerationMode, str] = {
    "professor": (
        "Preserve the exact teaching flow and professor explanations, worked examples, "
        "derivations, and emphasized observations without textbook-style reorganization."
    ),
    "detailed": (
        "Produce thorough academic notes covering definitions, step-by-step explanations, "
        "worked examples, equations, derivations, comparisons, and grounded diagrams."
    ),
    "beginner": (
        "Explain every technical term clearly in accessible language with step-by-step "
        "breakdowns and simple grounded analogies while keeping all math strictly accurate."
    ),
    "exam": (
        "Prioritize exam readiness: crisp definitions, formula blocks, common pitfalls, "
        "key comparisons, solved problems, and high-yield bullet takeaways."
    ),
    "revision": (
        "Condense into ultra-scannable summary boxes, compact formula highlights, rapid "
        "flashcards, and essential concept bullets for last-minute review."
    ),
    "custom": (
        "Follow the user's supplied customization options (tone, depth, toggles, focus topics) "
        "strictly while grounding every claim in the Phase 3 lecture understanding."
    ),
}

LANGUAGE_INSTRUCTIONS: dict[OutputLanguage, str] = {
    "en": "Write clear academic English throughout.",
    "hi": (
        "Write clear Hindi (Devanagari script) explanations while keeping equations, symbols, "
        "and established technical terminology intact where needed."
    ),
    "hinglish": (
        "Write natural Hinglish (Romanized Hindi conversational explanations mixed with exact "
        "English technical terms, definitions, and mathematical notation)."
    ),
}


@dataclass
class TopicKnowledgeSlice:
    """All Phase 3 artifacts aligned with a single Topic in lecture order."""

    topic: Topic
    concepts: list[Concept] = field(default_factory=list)
    definitions: list[DefinitionItem] = field(default_factory=list)
    examples: list[Example] = field(default_factory=list)
    equations: list[Equation] = field(default_factory=list)
    comparisons: list[Comparison] = field(default_factory=list)
    important_points: list[ImportantPoint] = field(default_factory=list)


@dataclass
class TokenUsage:
    """Normalized token usage accumulator."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class NotesGenerationResult:
    """Complete output of NotesGenerationPipeline including accumulated token usage."""

    document: LectureNotesDocument
    token_usage: TokenUsage


def _item_in_topic(topic: Topic, refs_start_times: list[float]) -> bool:
    if not refs_start_times:
        return False
    t = refs_start_times[0]
    return topic.start_time <= t <= topic.end_time


def slice_understanding_by_topics(
    understanding: LectureUnderstanding,
) -> list[TopicKnowledgeSlice]:
    """Partition Phase 3 concepts, definitions, examples, and equations into ordered topics."""
    topics = sorted(understanding.topic_sequence, key=lambda t: t.sequence_number)
    if not topics:
        max_end = max(
            [0.0]
            + [
                ref.end_time
                for item in (
                    *understanding.concepts,
                    *understanding.definitions,
                    *understanding.examples,
                    *understanding.equations,
                )
                for ref in item.source_references
            ]
        )
        topics = [
            Topic(
                topic_id="topic-1",
                title=understanding.main_topic or understanding.lecture_title,
                description=understanding.overview,
                subtopics=[c.title for c in understanding.concepts[:4]],
                sequence_number=1,
                start_time=0.0,
                end_time=max_end,
                concept_ids=[c.concept_id for c in understanding.concepts],
            )
        ]

    slices = [TopicKnowledgeSlice(topic=t) for t in topics]
    assigned_concepts: set[str] = set()
    assigned_defs: set[str] = set()
    assigned_examples: set[str] = set()
    assigned_equations: set[str] = set()
    assigned_comparisons: set[str] = set()
    assigned_points: set[str] = set()

    for slc in slices:
        explicit_cids = set(slc.topic.concept_ids)
        for c in understanding.concepts:
            if c.concept_id in assigned_concepts:
                continue
            starts = [r.start_time for r in c.source_references]
            if c.concept_id in explicit_cids or _item_in_topic(slc.topic, starts):
                slc.concepts.append(c)
                assigned_concepts.add(c.concept_id)

        for d in understanding.definitions:
            if d.definition_id in assigned_defs:
                continue
            if _item_in_topic(slc.topic, [r.start_time for r in d.source_references]):
                slc.definitions.append(d)
                assigned_defs.add(d.definition_id)

        for ex in understanding.examples:
            if ex.example_id in assigned_examples:
                continue
            if _item_in_topic(slc.topic, [r.start_time for r in ex.source_references]):
                slc.examples.append(ex)
                assigned_examples.add(ex.example_id)

        for eq in understanding.equations:
            if eq.equation_id in assigned_equations:
                continue
            if _item_in_topic(slc.topic, [r.start_time for r in eq.source_references]):
                slc.equations.append(eq)
                assigned_equations.add(eq.equation_id)

        for cmp in understanding.comparisons:
            if cmp.comparison_id in assigned_comparisons:
                continue
            if _item_in_topic(slc.topic, [r.start_time for r in cmp.source_references]):
                slc.comparisons.append(cmp)
                assigned_comparisons.add(cmp.comparison_id)

        for pt in understanding.important_points:
            if pt.point_id in assigned_points:
                continue
            if _item_in_topic(slc.topic, [r.start_time for r in pt.source_references]):
                slc.important_points.append(pt)
                assigned_points.add(pt.point_id)

    # Ensure zero orphan concepts/examples/equations/definitions get dropped by attaching
    # unreferenced or boundary-spanning items to the nearest topic slice.
    def _fallback_slice(refs_start_times: list[float]) -> TopicKnowledgeSlice:
        if not refs_start_times:
            return slices[0]
        target = refs_start_times[0]
        return min(
            slices,
            key=lambda s: abs(((s.topic.start_time + s.topic.end_time) / 2.0) - target),
        )

    for c in understanding.concepts:
        if c.concept_id not in assigned_concepts:
            _fallback_slice([r.start_time for r in c.source_references]).concepts.append(c)
    for d in understanding.definitions:
        if d.definition_id not in assigned_defs:
            _fallback_slice([r.start_time for r in d.source_references]).definitions.append(d)
    for ex in understanding.examples:
        if ex.example_id not in assigned_examples:
            _fallback_slice([r.start_time for r in ex.source_references]).examples.append(ex)
    for eq in understanding.equations:
        if eq.equation_id not in assigned_equations:
            _fallback_slice([r.start_time for r in eq.source_references]).equations.append(eq)
    for cmp in understanding.comparisons:
        if cmp.comparison_id not in assigned_comparisons:
            _fallback_slice([r.start_time for r in cmp.source_references]).comparisons.append(cmp)
    for pt in understanding.important_points:
        if pt.point_id not in assigned_points:
            _fallback_slice([r.start_time for r in pt.source_references]).important_points.append(
                pt
            )

    return slices


def _localize_prefix(language: OutputLanguage, english_text: str, category: str) -> str:
    if language == "en":
        return english_text
    if language == "hinglish":
        prefixes = {
            "summary": f"Samjhiye (Overview): {english_text}",
            "analogy": f"Simple Analogy: {english_text}",
            "exam": f"Exam Focus: {english_text}",
            "revision": f"Quick Revision: {english_text}",
            "intro": f"Lecture mein yeh topic aise cover kiya gaya hai: {english_text}",
        }
        return prefixes.get(category, english_text)
    # Hindi with preserved technical terms
    prefixes = {
        "summary": f"मुख्य सारांश: {english_text}",
        "analogy": f"सरल उदाहरण (Analogy): {english_text}",
        "exam": f"परीक्षा के लिए महत्वपूर्ण: {english_text}",
        "revision": f"त्वरित पुनरावृत्ति (Quick Revision): {english_text}",
        "intro": f"व्याख्यान में इस विषय का विवरण: {english_text}",
    }
    return prefixes.get(category, english_text)


def _localize_mode_title(
    title: str, mode: NotesGenerationMode, language: OutputLanguage
) -> str:
    if language == "hinglish" and mode == "beginner":
        return f"{title} — Easy Step-by-Step"
    if language == "hi" and mode == "revision":
        return f"{title} — त्वरित सारांश"
    return title


def _build_grounded_topic_draft(
    *,
    slc: TopicKnowledgeSlice,
    understanding: LectureUnderstanding,
    mode: NotesGenerationMode,
    language: OutputLanguage,
    custom_options: CustomGenerationOptions | None,
) -> TopicSectionDraft:
    """Build a strictly grounded, mode-aware TopicSectionDraft from Phase 3 data."""
    opts = custom_options or CustomGenerationOptions()
    topic = slc.topic
    blocks: list[ContentBlock] = []
    subsections: list[NotesSubsection] = []
    block_idx = 0

    def _next_id(prefix: str) -> str:
        nonlocal block_idx
        block_idx += 1
        return f"{topic.topic_id}-{prefix}-{block_idx}"

    # Opening topic paragraph tailored by mode and language
    if mode == "revision":
        blocks.append(
            ContentBlock(
                block_id=_next_id("sum"),
                block_type="summary_box",
                title=f"Rapid Summary: {topic.title}",
                text=_localize_prefix(language, topic.description, "revision"),
                items=[c.title for c in slc.concepts],
                source_references=topic.source_references,
            )
        )
    elif mode == "professor":
        blocks.append(
            ContentBlock(
                block_id=_next_id("para"),
                block_type="paragraph",
                title="Teaching Sequence Context",
                text=_localize_prefix(language, topic.description, "intro"),
                source_references=topic.source_references,
            )
        )
    elif mode == "beginner":
        blocks.append(
            ContentBlock(
                block_id=_next_id("callout"),
                block_type="callout",
                title="Beginner Intuition",
                callout_kind="tip",
                text=_localize_prefix(
                    language,
                    f"Let's break down {topic.title} step by step. {topic.description}",
                    "analogy",
                ),
                source_references=topic.source_references,
            )
        )
    elif mode == "exam":
        blocks.append(
            ContentBlock(
                block_id=_next_id("callout"),
                block_type="callout",
                title="High-Yield Exam Focus",
                callout_kind="exam_tip",
                text=_localize_prefix(language, topic.description, "exam"),
                items=[
                    f"Key concept: {c.title}" for c in slc.concepts[:5]
                ],
                source_references=topic.source_references,
            )
        )
    else:
        blocks.append(
            ContentBlock(
                block_id=_next_id("para"),
                block_type="paragraph",
                title="Section Overview",
                text=_localize_prefix(language, topic.description, "summary"),
                source_references=topic.source_references,
            )
        )

    # Definitions subsection / blocks
    for d in sorted(slc.definitions, key=lambda x: x.sequence_number):
        blocks.append(
            ContentBlock(
                block_id=_next_id("def"),
                block_type="definition",
                title=d.term,
                text=(
                    f"{d.definition}"
                    + (f" ({d.context})" if d.context and mode in {"detailed", "beginner"} else "")
                ),
                evidence_origin=d.evidence_origin,
                source_references=d.source_references,
            )
        )

    # Concept subsections preserving exact sequence
    for sub_seq, c in enumerate(
        sorted(slc.concepts, key=lambda x: x.sequence_number), start=1
    ):
        sub_blocks: list[ContentBlock] = []
        if mode == "revision":
            sub_blocks.append(
                ContentBlock(
                    block_id=_next_id("rev"),
                    block_type="bullet_list",
                    title="Key Takeaways",
                    items=[
                        c.definition or c.detailed_explanation,
                        *( [f"Why it matters: {c.importance}"] if c.importance else [] ),
                    ],
                    evidence_origin=c.evidence_origin,
                    source_references=c.source_references,
                )
            )
            sub_blocks.append(
                ContentBlock(
                    block_id=_next_id("card"),
                    block_type="revision_flashcard",
                    title=f"What is {c.title}?",
                    text=f"Recall the core rule or definition of {c.title}.",
                    answer=c.definition or c.detailed_explanation,
                    evidence_origin=c.evidence_origin,
                    source_references=c.source_references,
                )
            )
        else:
            if c.definition:
                sub_blocks.append(
                    ContentBlock(
                        block_id=_next_id("cdef"),
                        block_type="definition",
                        title=f"Definition: {c.title}",
                        text=c.definition,
                        evidence_origin=c.evidence_origin,
                        source_references=c.source_references,
                    )
                )
            explanation = c.detailed_explanation
            if mode == "beginner" or (mode == "custom" and opts.include_analogies):
                explanation = (
                    f"{explanation} Think of {c.title} step-by-step from its basic building blocks "
                    f"before combining it with later concepts."
                )
            sub_blocks.append(
                ContentBlock(
                    block_id=_next_id("cexp"),
                    block_type="paragraph",
                    title="Detailed Explanation" if mode != "professor" else "Lecturer Explanation",
                    text=_localize_prefix(language, explanation, "summary")
                    if language != "en"
                    else explanation,
                    evidence_origin=c.evidence_origin,
                    source_references=c.source_references,
                )
            )
            if c.importance and mode in {"detailed", "exam", "professor", "custom"}:
                sub_blocks.append(
                    ContentBlock(
                        block_id=_next_id("cimp"),
                        block_type="callout",
                        title="Why This Matters",
                        callout_kind="exam_tip" if mode == "exam" else "note",
                        text=c.importance,
                        evidence_origin=c.evidence_origin,
                        source_references=c.source_references,
                    )
                )

        if mode == "custom" and opts.include_flashcards:
            sub_blocks.append(
                ContentBlock(
                    block_id=_next_id("cfcard"),
                    block_type="revision_flashcard",
                    title=f"Review: {c.title}",
                    text=f"Explain {c.title} concisely.",
                    answer=c.definition or c.detailed_explanation,
                    source_references=c.source_references,
                )
            )

        sub_start = (
            min((r.start_time for r in c.source_references), default=topic.start_time)
        )
        sub_end = max((r.end_time for r in c.source_references), default=topic.end_time)
        subsections.append(
            NotesSubsection(
                subsection_id=f"{topic.topic_id}-sub-{sub_seq}",
                title=c.title,
                sequence_number=sub_seq,
                start_time=sub_start,
                end_time=max(sub_start, sub_end),
                blocks=sub_blocks,
                source_references=c.source_references,
            )
        )

    # Equations & derivations
    include_derivations = mode != "revision" and (
        mode != "custom" or opts.include_derivations
    )
    for eq in sorted(slc.equations, key=lambda x: x.sequence_number):
        blocks.append(
            ContentBlock(
                block_id=_next_id("eq"),
                block_type="equation",
                title=eq.description,
                text=eq.description,
                latex=eq.latex_expression,
                variables=eq.variables,
                evidence_origin=eq.evidence_origin,
                source_references=eq.source_references,
            )
        )
        if include_derivations and eq.derivation_steps:
            blocks.append(
                ContentBlock(
                    block_id=_next_id("deriv"),
                    block_type="derivation",
                    title=f"Derivation: {eq.description}",
                    text=eq.final_result or "",
                    steps=eq.derivation_steps,
                    evidence_origin=eq.evidence_origin,
                    source_references=eq.source_references,
                )
            )

    # Worked examples and solved problems
    include_examples = mode != "revision" and (mode != "custom" or opts.include_examples)
    include_solved = mode != "revision" and (mode != "custom" or opts.include_solved_problems)
    for ex in sorted(slc.examples, key=lambda x: x.sequence_number):
        if ex.solution_steps and include_solved:
            blocks.append(
                ContentBlock(
                    block_id=_next_id("sol"),
                    block_type="solved_problem",
                    title=ex.title,
                    text=ex.problem_statement,
                    solved_problem=SolvedProblemData(
                        problem_statement=ex.problem_statement,
                        steps=ex.solution_steps,
                        final_answer=ex.final_answer,
                        is_professor_provided=ex.is_professor_provided,
                    ),
                    evidence_origin=ex.evidence_origin,
                    source_references=ex.source_references,
                )
            )
        elif include_examples:
            blocks.append(
                ContentBlock(
                    block_id=_next_id("ex"),
                    block_type="example",
                    title=ex.title,
                    text=ex.problem_statement,
                    steps=ex.solution_steps,
                    answer=ex.final_answer,
                    evidence_origin=ex.evidence_origin,
                    source_references=ex.source_references,
                )
            )

    # Comparisons as structured comparison_table
    for cmp in sorted(slc.comparisons, key=lambda x: x.sequence_number):
        headers = (
            ["Criterion", *cmp.compared_items]
            if cmp.compared_items
            else ["Aspect", "Details"]
        )
        rows: list[list[str]] = []
        for row_dict in cmp.criteria:
            if not row_dict:
                continue
            if cmp.compared_items:
                criterion_name = row_dict.get("criterion") or row_dict.get("aspect") or next(
                    iter(row_dict.keys())
                )
                row = [str(criterion_name)]
                for item in cmp.compared_items:
                    row.append(str(row_dict.get(item, row_dict.get(item.lower(), "—"))))
                rows.append(row)
            else:
                for k, v in row_dict.items():
                    rows.append([str(k), str(v)])
        blocks.append(
            ContentBlock(
                block_id=_next_id("cmp"),
                block_type="comparison_table",
                title=cmp.title,
                text=cmp.summary,
                table_headers=headers,
                table_rows=rows,
                evidence_origin=cmp.evidence_origin,
                source_references=cmp.source_references,
            )
        )

    # Professor observations & warnings
    for pt in sorted(slc.important_points, key=lambda x: x.sequence_number):
        if pt.category in {"observation", "lecturer_emphasis", "conclusion"}:
            blocks.append(
                ContentBlock(
                    block_id=_next_id("obs"),
                    block_type="professor_observation",
                    title=f"Professor {pt.category.replace('_', ' ').title()}",
                    text=pt.statement,
                    evidence_origin=pt.evidence_origin,
                    source_references=pt.source_references,
                )
            )
        else:
            blocks.append(
                ContentBlock(
                    block_id=_next_id("pt"),
                    block_type="callout",
                    title=pt.category.replace("_", " ").title(),
                    callout_kind="warning" if pt.category == "warning" else "note",
                    text=pt.statement,
                    evidence_origin=pt.evidence_origin,
                    source_references=pt.source_references,
                )
            )

    # Grounded Mermaid Diagram
    include_diagrams = mode in {"detailed", "professor", "beginner"} or (
        mode == "custom" and opts.include_diagrams
    )
    if include_diagrams:
        diagram = build_topic_diagram(topic=topic, understanding=understanding)
        if diagram is not None:
            blocks.append(
                ContentBlock(
                    block_id=_next_id("diag"),
                    block_type="diagram_spec",
                    title=diagram.title,
                    text=diagram.caption,
                    diagram=diagram,
                    source_references=diagram.source_references,
                )
            )

    return TopicSectionDraft(
        title=_localize_mode_title(topic.title, mode, language),
        summary=topic.description,
        blocks=blocks,
        subsections=subsections,
    )


class NotesGenerationPipeline:
    """Topic-wise LLM + deterministic verification pipeline turning Phase 3 into Phase 4 notes."""

    def __init__(
        self,
        *,
        llm: BaseLLMProvider,
        settings: Settings | None = None,
        cache: MetadataCache | None = None,
    ) -> None:
        self._llm = llm
        self._settings = settings or get_settings()
        self._cache = cache or get_metadata_cache()

    async def generate_for_lecture(
        self,
        *,
        understanding: LectureUnderstanding,
        mode: NotesGenerationMode = "detailed",
        language: OutputLanguage = "en",
        custom_options: CustomGenerationOptions | None = None,
        analysis_id: str | None = None,
        preprocessed: PreprocessedTranscript | None = None,
        progress_cb: ProgressCallback | None = None,
    ) -> NotesGenerationResult:
        """Generate complete structured notes for one lecture using topic-wise calls."""
        if progress_cb:
            await progress_cb("preparing_outline", 15)

        slices = slice_understanding_by_topics(understanding)
        if mode == "custom" and custom_options and custom_options.focus_topics:
            focus_lower = {f.strip().lower() for f in custom_options.focus_topics if f.strip()}
            filtered = [
                s
                for s in slices
                if any(f in s.topic.title.lower() for f in focus_lower)
            ]
            if filtered:
                slices = filtered

        if progress_cb:
            await progress_cb("processing_topics", 35)

        semaphore = asyncio.Semaphore(max(1, self._settings.ANALYSIS_MAX_CONCURRENCY))
        total_usage = TokenUsage()

        async def _generate_topic_section(
            slc: TopicKnowledgeSlice,
        ) -> tuple[NotesSection, TokenUsage]:
            async with semaphore:
                section_draft, usage = await self._generate_single_topic(
                    slc=slc,
                    understanding=understanding,
                    mode=mode,
                    language=language,
                    custom_options=custom_options,
                    analysis_id=analysis_id,
                )
                section = NotesSection(
                    section_id=f"sec-{slc.topic.topic_id}",
                    title=section_draft.title,
                    sequence_number=slc.topic.sequence_number,
                    lecture_id=understanding.lecture_id,
                    lecture_title=understanding.lecture_title,
                    topic_id=slc.topic.topic_id,
                    summary=section_draft.summary or slc.topic.description,
                    start_time=slc.topic.start_time,
                    end_time=max(slc.topic.start_time, slc.topic.end_time),
                    covered_concept_ids=[c.concept_id for c in slc.concepts],
                    covered_definition_ids=[d.definition_id for d in slc.definitions],
                    covered_example_ids=[e.example_id for e in slc.examples],
                    covered_equation_ids=[eq.equation_id for eq in slc.equations],
                    blocks=section_draft.blocks,
                    subsections=section_draft.subsections,
                    source_references=slc.topic.source_references,
                )
                return section, usage

        if progress_cb:
            await progress_cb("generating_explanations", 55)

        results = await asyncio.gather(*[_generate_topic_section(s) for s in slices])
        sections: list[NotesSection] = []
        for section, usage in results:
            sections.append(section)
            total_usage.prompt_tokens += usage.prompt_tokens
            total_usage.completion_tokens += usage.completion_tokens
            total_usage.total_tokens += usage.total_tokens

        sections.sort(key=lambda s: s.sequence_number)

        toc = [
            TableOfContentsItem(
                section_id=sec.section_id,
                title=sec.title,
                sequence_number=sec.sequence_number,
                start_time=sec.start_time,
                end_time=sec.end_time,
                lecture_title=sec.lecture_title,
            )
            for sec in sections
        ]

        formula_sheet = [
            FormulaSheetEntry(
                equation_id=eq.equation_id,
                name=eq.description,
                latex=eq.latex_expression,
                variables=eq.variables,
                conditions=eq.uncertainty_note,
                source_references=eq.source_references,
            )
            for eq in understanding.equations
        ]

        glossary = [
            GlossaryEntry(
                definition_id=d.definition_id,
                term=d.term,
                definition=d.definition,
                context=d.context,
                source_references=d.source_references,
            )
            for d in understanding.definitions
        ]

        exam_checklist = [
            f"Define and explain {c.title}" for c in understanding.concepts[:10]
        ] + [
            f"Apply formula: {eq.description} ({eq.latex_expression})"
            for eq in understanding.equations[:8]
        ]

        quick_revision_summary = [
            pt.statement for pt in understanding.important_points[:10]
        ]
        if understanding.conclusion:
            quick_revision_summary.append(understanding.conclusion)

        doc = LectureNotesDocument(
            title=f"{understanding.lecture_title} — {mode.title()} Notes",
            subtitle=f"{understanding.subject} · {understanding.main_topic}",
            generation_mode=mode,
            language=language,
            scope="lecture",
            lecture_id=understanding.lecture_id,
            analysis_id=analysis_id,
            overview=_localize_prefix(language, understanding.overview, "summary")
            if language != "en"
            else understanding.overview,
            learning_objectives=understanding.learning_objectives,
            table_of_contents=toc,
            sections=sections,
            formula_sheet=formula_sheet,
            glossary=glossary,
            exam_checklist=exam_checklist,
            quick_revision_summary=quick_revision_summary,
            provider=self._llm.provider_name,
            model=self._llm.default_model,
            custom_options=custom_options if mode == "custom" else None,
        )

        if progress_cb:
            await progress_cb("validating_coverage", 80)

        doc, unverified_math = verify_notes_document_math(doc)
        preprocessed_map = (
            {understanding.lecture_id: preprocessed} if preprocessed is not None else None
        )
        coverage = evaluate_notes_coverage(
            doc,
            [understanding],
            preprocessed_by_lecture=preprocessed_map,
            unverified_math_count=unverified_math,
        )
        doc = doc.model_copy(update={"coverage_report": coverage})

        if progress_cb:
            await progress_cb("assembling_notes", 95)

        return NotesGenerationResult(document=doc, token_usage=total_usage)

    async def _generate_single_topic(
        self,
        *,
        slc: TopicKnowledgeSlice,
        understanding: LectureUnderstanding,
        mode: NotesGenerationMode,
        language: OutputLanguage,
        custom_options: CustomGenerationOptions | None,
        analysis_id: str | None,
    ) -> tuple[TopicSectionDraft, TokenUsage]:
        opts_hash = hashlib.sha256(
            json.dumps(
                custom_options.model_dump() if custom_options else {},
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()[:12]
        cache_key = (
            f"notes_topic:{understanding.lecture_id}:{analysis_id or 'latest'}:"
            f"{slc.topic.topic_id}:{mode}:{language}:{self._llm.provider_name}:"
            f"{self._llm.default_model}:{opts_hash}"
        )
        cached = self._cache.get_json(cache_key)
        if isinstance(cached, dict):
            return TopicSectionDraft.model_validate(cached), TokenUsage()

        grounded_fallback = _build_grounded_topic_draft(
            slc=slc,
            understanding=understanding,
            mode=mode,
            language=language,
            custom_options=custom_options,
        )

        system_prompt = (
            "You are an expert educational notes architect. Transform the supplied Phase 3 "
            "structured lecture topic knowledge into structured educational notes.\n"
            f"MODE ({mode}): {MODE_INSTRUCTIONS[mode]}\n"
            f"LANGUAGE ({language}): {LANGUAGE_INSTRUCTIONS[language]}\n"
            "CRITICAL RULES:\n"
            "- Never invent concepts, equations, or facts absent from the Phase 3 data.\n"
            "- Preserve source_references timestamps and segment IDs.\n"
            "- Include all supplied concepts, definitions, examples, and equations."
        )
        topic_payload = {
            "topic": slc.topic.model_dump(),
            "concepts": [c.model_dump() for c in slc.concepts],
            "definitions": [d.model_dump() for d in slc.definitions],
            "examples": [e.model_dump() for e in slc.examples],
            "equations": [eq.model_dump() for eq in slc.equations],
            "comparisons": [cmp.model_dump() for cmp in slc.comparisons],
            "important_points": [pt.model_dump() for pt in slc.important_points],
            "custom_options": custom_options.model_dump() if custom_options else None,
        }
        metadata: dict[str, object] = {}
        if self._llm.provider_name == "mock":
            metadata["mock_output"] = grounded_fallback.model_dump()

        response = await self._llm.generate_structured_with_usage(
            StructuredGenerationRequest(
                prompt=json.dumps(topic_payload),
                system_prompt=system_prompt,
                model=self._llm.default_model,
                output_schema=TopicSectionDraft,
                temperature=0.2,
                metadata=metadata,
            )
        )
        draft = (
            response.output
            if isinstance(response.output, TopicSectionDraft)
            else grounded_fallback
        )
        self._cache.set_json(cache_key, draft.model_dump(mode="json"))
        raw_usage = response.usage or {}
        prompt_toks = int(raw_usage.get("prompt_tokens", raw_usage.get("input_tokens", 0)) or 0)
        comp_toks = int(
            raw_usage.get("completion_tokens", raw_usage.get("output_tokens", 0)) or 0
        )
        total_toks = int(raw_usage.get("total_tokens", prompt_toks + comp_toks) or 0)
        return draft, TokenUsage(
            prompt_tokens=prompt_toks,
            completion_tokens=comp_toks,
            total_tokens=total_toks,
        )
