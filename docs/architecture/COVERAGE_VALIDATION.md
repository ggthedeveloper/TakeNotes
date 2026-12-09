# Coverage Validation & Math Grounding (`app/notes/coverage.py`, `app/notes/math_verifier.py`)

## Coverage Audit (`evaluate_notes_coverage`)

Compares the assembled `LectureNotesDocument` against source Phase 3 `LectureUnderstanding` item(s):

- **Concept, Definition, Example, and Equation Coverage:** Checks section coverage IDs (`covered_concept_ids`, `covered_definition_ids`, `covered_example_ids`, `covered_equation_ids`), `formula_sheet`, `glossary`, and normalized textual presence across section/subsection blocks.
- **Weighted `coverage_score`:** Computed as `covered_items / total_items` (defaults to `1.0` when a lecture has zero extracted items). Missing titles/terms/descriptions are listed explicitly in `missing_*` arrays and surfaced as `warnings`.
- **Source Reference Grounding:** When `PreprocessedTranscript` segments are present, every section and block `SourceReference` is verified with `validate_source_references`, incrementing `invalid_reference_count` on out-of-range timestamps or unknown segment IDs.
- **Duplicate Block Detection:** Counts repeated non-heading content blocks with identical `(block_type, title, text/latex)` signatures (`duplicate_block_count`).

## Deterministic Math & Derivation Verification (`verify_notes_document_math`)

- Parses arithmetic and cleaned LaTeX expressions safely via Python's `ast` module with strict node whitelisting (`eval`/`exec` are never used).
- Marks exact numeric equalities `verified`, numeric mismatches `conflict`, empty/single-step/omitted derivations `incomplete`, and symbolic expressions `unverified`.
- Never invents missing derivation steps; missing or conflicting mathematics are surfaced clearly in `NotesViewer` and the Coverage drawer.
