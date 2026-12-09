"""Coverage and grounding validation against Phase 3 LectureUnderstanding."""

from __future__ import annotations

import re

from app.notes.schemas import (
    ContentBlock,
    LectureNotesDocument,
    NotesCoverageReport,
    NotesSection,
)
from app.understanding.preprocessor import PreprocessedTranscript
from app.understanding.schemas import LectureUnderstanding
from app.understanding.validator import validate_source_references


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _collect_section_text(section: NotesSection) -> str:
    parts = [section.title, section.summary]
    all_blocks: list[ContentBlock] = [*section.blocks]
    for sub in section.subsections:
        parts.append(sub.title)
        all_blocks.extend(sub.blocks)
    for blk in all_blocks:
        if blk.title:
            parts.append(blk.title)
        if blk.text:
            parts.append(blk.text)
        if blk.latex:
            parts.append(blk.latex)
        parts.extend(blk.items)
        parts.extend(blk.steps)
        if blk.solved_problem is not None:
            parts.append(blk.solved_problem.problem_statement)
            parts.extend(blk.solved_problem.steps)
            if blk.solved_problem.final_answer:
                parts.append(blk.solved_problem.final_answer)
    return _norm(" ".join(parts))


def _count_duplicate_blocks(document: LectureNotesDocument) -> int:
    seen: set[tuple[str, str, str]] = set()
    duplicates = 0
    for section in document.sections:
        all_blocks = [*section.blocks, *(b for s in section.subsections for b in s.blocks)]
        for blk in all_blocks:
            if blk.block_type == "heading":
                continue
            signature = (
                blk.block_type,
                _norm(blk.title or ""),
                _norm(blk.text or blk.latex or " | ".join(blk.items)),
            )
            if not signature[1] and not signature[2]:
                continue
            if signature in seen:
                duplicates += 1
            else:
                seen.add(signature)
    return duplicates


def evaluate_notes_coverage(
    document: LectureNotesDocument,
    understandings: list[LectureUnderstanding],
    preprocessed_by_lecture: dict[str, PreprocessedTranscript] | None = None,
    unverified_math_count: int = 0,
) -> NotesCoverageReport:
    """Validate that generated notes cover Phase 3 concepts, definitions, examples, equations."""
    covered_concept_ids: set[str] = set()
    covered_definition_ids: set[str] = set()
    covered_example_ids: set[str] = set()
    covered_equation_ids: set[str] = set()
    section_texts: list[str] = []

    for section in document.sections:
        covered_concept_ids.update(section.covered_concept_ids)
        covered_definition_ids.update(section.covered_definition_ids)
        covered_example_ids.update(section.covered_example_ids)
        covered_equation_ids.update(section.covered_equation_ids)
        section_texts.append(_collect_section_text(section))

    covered_definition_ids.update(g.definition_id for g in document.glossary)
    covered_equation_ids.update(f.equation_id for f in document.formula_sheet)
    combined_doc_text = " ".join(section_texts)

    all_concepts = [c for u in understandings for c in u.concepts]
    all_definitions = [d for u in understandings for d in u.definitions]
    all_examples = [e for u in understandings for e in u.examples]
    all_equations = [eq for u in understandings for eq in u.equations]

    missing_concepts: list[str] = []
    for concept in all_concepts:
        if (
            concept.concept_id not in covered_concept_ids
            and _norm(concept.title) not in combined_doc_text
        ):
            missing_concepts.append(concept.title)

    missing_definitions: list[str] = []
    for definition in all_definitions:
        if (
            definition.definition_id not in covered_definition_ids
            and _norm(definition.term) not in combined_doc_text
        ):
            missing_definitions.append(definition.term)

    missing_examples: list[str] = []
    for example in all_examples:
        if (
            example.example_id not in covered_example_ids
            and _norm(example.title) not in combined_doc_text
        ):
            missing_examples.append(example.title)

    missing_equations: list[str] = []
    for eq in all_equations:
        if (
            eq.equation_id not in covered_equation_ids
            and _norm(eq.latex_expression) not in combined_doc_text
            and _norm(eq.description) not in combined_doc_text
        ):
            missing_equations.append(eq.description)

    invalid_ref_count = 0
    if preprocessed_by_lecture:
        for section in document.sections:
            prep = preprocessed_by_lecture.get(section.lecture_id or document.lecture_id or "")
            if prep is None:
                continue
            if section.source_references:
                _, invalid, _ = validate_source_references(section.source_references, prep)
                invalid_ref_count += invalid
            all_blocks = [*section.blocks, *(b for s in section.subsections for b in s.blocks)]
            for blk in all_blocks:
                if blk.source_references:
                    _, invalid, _ = validate_source_references(blk.source_references, prep)
                    invalid_ref_count += invalid

    duplicate_block_count = _count_duplicate_blocks(document)

    total_items = (
        len(all_concepts) + len(all_definitions) + len(all_examples) + len(all_equations)
    )
    covered_items = (
        (len(all_concepts) - len(missing_concepts))
        + (len(all_definitions) - len(missing_definitions))
        + (len(all_examples) - len(missing_examples))
        + (len(all_equations) - len(missing_equations))
    )
    coverage_score = round(covered_items / total_items, 4) if total_items > 0 else 1.0

    warnings: list[str] = []
    if missing_concepts:
        warnings.append(f"Omitted concepts detected: {', '.join(missing_concepts[:5])}")
    if missing_examples:
        warnings.append(f"Omitted examples detected: {', '.join(missing_examples[:5])}")
    if missing_equations:
        warnings.append(f"Omitted equations detected: {', '.join(missing_equations[:5])}")
    if invalid_ref_count > 0:
        warnings.append(f"Found {invalid_ref_count} ungrounded or out-of-range source references.")
    if duplicate_block_count > 0:
        warnings.append(f"Detected {duplicate_block_count} duplicate content block(s).")
    if unverified_math_count > 0:
        warnings.append(
            f"Flagged {unverified_math_count} mathematical block(s) as incomplete or conflicting."
        )

    return NotesCoverageReport(
        total_concepts=len(all_concepts),
        covered_concepts=len(all_concepts) - len(missing_concepts),
        total_definitions=len(all_definitions),
        covered_definitions=len(all_definitions) - len(missing_definitions),
        total_examples=len(all_examples),
        covered_examples=len(all_examples) - len(missing_examples),
        total_equations=len(all_equations),
        covered_equations=len(all_equations) - len(missing_equations),
        coverage_score=coverage_score,
        missing_concept_titles=missing_concepts,
        missing_definition_terms=missing_definitions,
        missing_example_titles=missing_examples,
        missing_equation_descriptions=missing_equations,
        invalid_reference_count=invalid_ref_count,
        duplicate_block_count=duplicate_block_count,
        unverified_math_count=unverified_math_count,
        warnings=warnings,
    )
