# Source Traceability & Hallucination Control

## Evidence Classification

Every substantive extracted item carries an `evidence_origin`:
- `transcript_supported` — Directly grounded in valid transcript segments.
- `ai_reconstructed` — Clarified wording grounded in cited transcript segments.
- `supplementary_ai` — Optional supplementary note explicitly separated from lecturer statements.
- `uncertain` — Incomplete speech, ambiguous notation, or missing valid segment citations.

## Automated Validation (`app/understanding/validator.py`)

Pass 6 (`validate_and_score_understanding`) enforces:
1. Every `transcript_segment_id` in `SourceReference` must exist in `preprocessed.segment_map`. Unknown IDs are stripped and counted in `quality_report.invalid_reference_count`.
2. Timestamps are verified against `[0, max_end_time]` and aligned to the actual referenced segments.
3. Non-supplementary items without valid references are downgraded to `evidence_origin="uncertain"` and recorded in `quality_report.unsupported_claims`.
4. Equations with `is_uncertain=True` and any `supplementary_ai` items are listed in `quality_report.uncertain_extractions`.
5. `transcript_coverage` measures the exact fraction of cleaned transcript segments covered by valid citations.
