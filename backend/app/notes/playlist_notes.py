"""Playlist-level combined notes generator preserving original teaching sequence."""

from __future__ import annotations

from app.notes.coverage import evaluate_notes_coverage
from app.notes.generator import (
    NotesGenerationPipeline,
    NotesGenerationResult,
    ProgressCallback,
    TokenUsage,
)
from app.notes.math_verifier import verify_notes_document_math
from app.notes.schemas import (
    ContentBlock,
    CustomGenerationOptions,
    FormulaSheetEntry,
    GlossaryEntry,
    LectureNotesDocument,
    NotesGenerationMode,
    NotesSection,
    TableOfContentsItem,
)
from app.understanding.preprocessor import PreprocessedTranscript
from app.understanding.schemas import (
    LectureUnderstanding,
    OutputLanguage,
    PlaylistUnderstanding,
)


async def generate_playlist_notes(
    *,
    pipeline: NotesGenerationPipeline,
    source_id: str,
    playlist_title: str,
    ordered_understandings: list[tuple[int, LectureUnderstanding]],
    playlist_understanding: PlaylistUnderstanding | None = None,
    mode: NotesGenerationMode = "detailed",
    language: OutputLanguage = "en",
    custom_options: CustomGenerationOptions | None = None,
    preprocessed_by_lecture: dict[str, PreprocessedTranscript] | None = None,
    progress_cb: ProgressCallback | None = None,
) -> NotesGenerationResult:
    """Aggregate per-lecture notes in original playlist order without duplicate definitions."""
    ordered = sorted(ordered_understandings, key=lambda pair: pair[0])
    total_usage = TokenUsage()
    combined_sections: list[NotesSection] = []
    combined_toc: list[TableOfContentsItem] = []
    formula_by_key: dict[str, FormulaSheetEntry] = {}
    glossary_by_term: dict[str, GlossaryEntry] = {}
    all_objectives: list[str] = []
    exam_checklist: list[str] = []
    revision_summary: list[str] = []

    seen_def_terms: dict[str, str] = {}
    global_seq = 0
    total_lectures = max(1, len(ordered))

    for idx, (position, understanding) in enumerate(ordered):
        if progress_cb:
            pct = 15 + int((idx / total_lectures) * 65)
            await progress_cb("processing_topics", pct)

        lecture_res = await pipeline.generate_for_lecture(
            understanding=understanding,
            mode=mode,
            language=language,
            custom_options=custom_options,
            preprocessed=(
                preprocessed_by_lecture.get(understanding.lecture_id)
                if preprocessed_by_lecture
                else None
            ),
        )
        total_usage.prompt_tokens += lecture_res.token_usage.prompt_tokens
        total_usage.completion_tokens += lecture_res.token_usage.completion_tokens
        total_usage.total_tokens += lecture_res.token_usage.total_tokens

        doc = lecture_res.document
        all_objectives.extend(doc.learning_objectives)
        exam_checklist.extend(doc.exam_checklist)
        revision_summary.extend(doc.quick_revision_summary)

        for formula in doc.formula_sheet:
            key = formula.latex.strip().lower()
            if key not in formula_by_key:
                formula_by_key[key] = formula

        for entry in doc.glossary:
            key = entry.term.strip().lower()
            if key not in glossary_by_term:
                glossary_by_term[key] = entry.model_copy(
                    update={
                        "context": entry.context
                        or f"Introduced in {understanding.lecture_title}"
                    }
                )

        # Deduplicate verbatim repeated definition blocks across later lectures while
        # preserving cross-reference pointer and original lecture attribution.
        for section in doc.sections:
            global_seq += 1
            deduped_blocks: list[ContentBlock] = []
            for blk in section.blocks:
                if blk.block_type == "definition" and blk.title:
                    term_key = blk.title.strip().lower()
                    if term_key in seen_def_terms:
                        deduped_blocks.append(
                            blk.model_copy(
                                update={
                                    "block_type": "callout",
                                    "callout_kind": "note",
                                    "text": (
                                        f"Previously defined in {seen_def_terms[term_key]}. "
                                        "Applied here in the next lecture context."
                                    ),
                                }
                            )
                        )
                        continue
                    seen_def_terms[term_key] = f"Lecture {position}: {understanding.lecture_title}"
                deduped_blocks.append(blk)

            new_section = section.model_copy(
                update={
                    "section_id": f"pl-sec-{global_seq}-{section.section_id}",
                    "sequence_number": global_seq,
                    "lecture_id": understanding.lecture_id,
                    "lecture_title": f"Lecture {position}: {understanding.lecture_title}",
                    "blocks": deduped_blocks,
                }
            )
            combined_sections.append(new_section)
            combined_toc.append(
                TableOfContentsItem(
                    section_id=new_section.section_id,
                    title=new_section.title,
                    sequence_number=global_seq,
                    start_time=new_section.start_time,
                    end_time=new_section.end_time,
                    lecture_title=new_section.lecture_title,
                )
            )

    # Deduplicate objectives and checklists preserving order
    unique_objectives = list(dict.fromkeys(all_objectives))[:15]
    unique_checklist = list(dict.fromkeys(exam_checklist))[:20]
    unique_revision = list(dict.fromkeys(revision_summary))[:15]

    overview = (
        playlist_understanding.subject_overview
        if playlist_understanding and playlist_understanding.subject_overview
        else f"Combined {mode} notes across {len(ordered)} lectures in playlist order."
    )

    combined_doc = LectureNotesDocument(
        title=f"{playlist_title} — Playlist {mode.title()} Notes",
        subtitle=f"Ordered synthesis of {len(ordered)} lecture(s)",
        generation_mode=mode,
        language=language,
        scope="playlist",
        source_id=source_id,
        overview=overview,
        learning_objectives=unique_objectives,
        table_of_contents=combined_toc,
        sections=combined_sections,
        formula_sheet=list(formula_by_key.values()),
        glossary=list(glossary_by_term.values()),
        exam_checklist=unique_checklist,
        quick_revision_summary=unique_revision,
        custom_options=custom_options if mode == "custom" else None,
    )

    if progress_cb:
        await progress_cb("validating_coverage", 85)

    combined_doc, unverified_math = verify_notes_document_math(combined_doc)
    coverage = evaluate_notes_coverage(
        combined_doc,
        [u for _, u in ordered],
        preprocessed_by_lecture=preprocessed_by_lecture,
        unverified_math_count=unverified_math,
    )
    combined_doc = combined_doc.model_copy(
        update={
            "coverage_report": coverage,
            "provider": pipeline._llm.provider_name,
            "model": pipeline._llm.default_model,
        }
    )

    if progress_cb:
        await progress_cb("assembling_notes", 96)

    return NotesGenerationResult(document=combined_doc, token_usage=total_usage)
