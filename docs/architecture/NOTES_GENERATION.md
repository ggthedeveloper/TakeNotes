# Phase 4: Intelligent Notes Generation Architecture

TakeNotes Phase 4 transforms completed Phase 3 `LectureUnderstanding` and `PlaylistUnderstanding` artifacts into structured, editable, version-controlled `LectureNotesDocument` outputs.

## End-to-End Pipeline (`app/notes/generator.py`)

1. **Topic Slicing (`slice_understanding_by_topics`)**
   - Partitions Phase 3 `concepts`, `definitions`, `examples`, `equations`, `comparisons`, and `important_points` across `topic_sequence` in original lecture order.
   - Prevents orphaned elements by attaching boundary or unreferenced knowledge slices to the nearest topic without dropping items.
2. **Concurrent Topic-Wise Generation (`NotesGenerationPipeline.generate_for_lecture`)**
   - Generates each `NotesSection` independently via `BaseLLMProvider.generate_structured_with_usage` targeting `TopicSectionDraft`.
   - Enforces concurrency limits via `asyncio.Semaphore(ANALYSIS_MAX_CONCURRENCY)` and caches topic drafts in `MetadataCache`.
   - Propagates `ProviderError` exceptions cleanly without silently substituting another provider or model.
3. **Deterministic Math & Derivation Verification (`app/notes/math_verifier.py`)**
   - Uses strict AST arithmetic whitelisting (`ast.parse` with numeric constants, binary/unary operators, and whitelisted `math` functions).
   - Verifies pure numeric equalities (`verified` vs `conflict`), flags incomplete derivations (`incomplete`), and leaves symbolic equations marked `unverified` without fabricating missing derivation steps.
4. **Grounded Diagram Specification (`app/notes/diagrams.py`)**
   - Builds Mermaid flowchart specifications (`build_topic_diagram`) solely from Phase 3 concept prerequisites, related concepts, and topic subtopics.
   - Validates syntax headers and node labels via `validate_diagram_spec`.
5. **Coverage Auditing (`app/notes/coverage.py`)**
   - Evaluates concept, definition, example, and equation coverage, validates transcript `SourceReference` entries when transcript segments are available, counts duplicate blocks, and outputs `NotesCoverageReport`.
6. **Playlist Combined Notes (`app/notes/playlist_notes.py`)**
   - Synthesizes multiple analyzed lectures strictly in `playlist_position` order (`scope="playlist"`), attributing every section to its source lecture and collapsing verbatim repeated definitions across later lectures into reference callouts.

## Background Jobs & Recovery

- `NotesGenerationJob` tracks stages: `pending` -> `preparing_outline` -> `processing_topics` -> `generating_explanations` -> `validating_coverage` -> `assembling_notes` -> `completed` / `failed`.
- Transient provider errors (`ProviderTransientError`) are retried up to `max_attempts`; startup calls `mark_interrupted_jobs_failed` in `app/jobs/runner.py` to fail orphaned active jobs cleanly.
