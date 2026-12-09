# Structured Output Schema (`LectureUnderstanding` & `PlaylistUnderstanding`)

All Phase 3 outputs validate against strict Pydantic v2 models in `backend/app/understanding/schemas.py` and are stored in `lecture_analyses.structured_output` and `playlist_analyses.structured_output`.

## Core Entities

- **`LectureUnderstanding`**: `lecture_id`, `lecture_title`, `detected_language`, `output_language`, `subject`, `main_topic`, `overview`, `learning_objectives`, `topic_sequence`, `teaching_sequence`, `concepts`, `definitions`, `examples`, `equations`, `comparisons`, `important_points`, `conclusion`, `source_coverage`, `quality_report`.
- **`Topic`**: `topic_id`, `title`, `description`, `subtopics`, `sequence_number`, `start_time`, `end_time`, `concept_ids`, `source_references`.
- **`Concept`**: `concept_id`, `title`, `definition`, `detailed_explanation`, `importance`, `sequence_number`, `prerequisites`, `related_concepts`, `evidence_origin`, `source_references`.
- **`Example`**: `example_id`, `title`, `problem_statement`, `solution_steps`, `final_answer`, `example_type`, `is_professor_provided`, `sequence_number`, `evidence_origin`, `source_references`.
- **`Equation`**: `equation_id`, `description`, `latex_expression`, `variables`, `units`, `derivation_steps`, `numerical_substitutions`, `final_result`, `is_uncertain`, `uncertainty_note`, `sequence_number`, `evidence_origin`, `source_references`.
- **`SourceReference`**: `transcript_segment_ids`, `start_time`, `end_time`, `source_text`.
- **`QualityReport`**: `transcript_coverage`, `covered_segment_count`, `total_segment_count`, `unsupported_claims`, `missing_sections`, `uncertain_extractions`, `invalid_reference_count`, `schema_validation_status`.
- **`PlaylistUnderstanding`**: `source_id`, `playlist_title`, `output_language`, `subject_overview`, `lecture_summaries`, `combined_topic_sequence`, `repeated_concepts`, `cross_lecture_relationships`, `prerequisite_graph`.
