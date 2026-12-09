"""Pass 6: Source traceability validation and hallucination control."""

from app.understanding.preprocessor import PreprocessedTranscript
from app.understanding.schemas import LectureUnderstanding, QualityReport, SourceReference


def validate_source_references(
    refs: list[SourceReference],
    preprocessed: PreprocessedTranscript,
) -> tuple[list[SourceReference], int, set[str]]:
    """Verify every SourceReference maps to real transcript segments and valid timestamps.

    Returns (valid_refs, invalid_ref_count, covered_segment_ids).
    """
    valid_refs: list[SourceReference] = []
    invalid_count = 0
    covered_ids: set[str] = set()
    max_end = preprocessed.max_end_time + 1.0

    for ref in refs:
        matched_segs = [
            preprocessed.segment_map[sid]
            for sid in ref.transcript_segment_ids
            if sid in preprocessed.segment_map
        ]
        unknown_ids = len(ref.transcript_segment_ids) - len(matched_segs)
        if unknown_ids > 0:
            invalid_count += unknown_ids

        if matched_segs:
            min_start = min(s.start_time for s in matched_segs)
            max_seg_end = max(s.end_time for s in matched_segs)
            joined_text = " ".join(s.text for s in matched_segs)
            valid_refs.append(
                SourceReference(
                    transcript_segment_ids=[s.segment_id for s in matched_segs],
                    start_time=min_start,
                    end_time=max_seg_end,
                    source_text=ref.source_text.strip() or joined_text[:400],
                )
            )
            covered_ids.update(s.segment_id for s in matched_segs)
        else:
            # Reject references with out-of-range timestamps or zero valid segments
            if (
                not ref.transcript_segment_ids
                and ref.start_time >= 0.0
                and ref.end_time <= max_end
                and ref.source_text.strip()
            ):
                # Map by timestamp overlap only if exact timestamp window hits real segments
                by_time = [
                    s
                    for s in preprocessed.segments
                    if s.end_time >= ref.start_time and s.start_time <= ref.end_time
                ]
                if by_time:
                    valid_refs.append(
                        SourceReference(
                            transcript_segment_ids=[s.segment_id for s in by_time],
                            start_time=by_time[0].start_time,
                            end_time=by_time[-1].end_time,
                            source_text=ref.source_text.strip(),
                        )
                    )
                    covered_ids.update(s.segment_id for s in by_time)
                    continue
            invalid_count += 1

    return valid_refs, invalid_count, covered_ids


def validate_and_score_understanding(
    understanding: LectureUnderstanding,
    preprocessed: PreprocessedTranscript,
) -> LectureUnderstanding:
    """Audit all extracted entities for valid source references, coverage, and uncertainty."""
    invalid_total = 0
    covered_segments: set[str] = set()
    unsupported_claims: list[str] = []
    uncertain_extractions: list[str] = []
    missing_sections: list[str] = []

    def _check_refs(
        refs: list[SourceReference],
        label: str,
        origin: str,
    ) -> tuple[list[SourceReference], str]:
        nonlocal invalid_total
        valid, invalid, segs = validate_source_references(refs, preprocessed)
        invalid_total += invalid
        covered_segments.update(segs)
        if origin == "supplementary_ai":
            uncertain_extractions.append(f"Supplementary AI content: {label}")
            return valid, origin
        if origin == "uncertain":
            uncertain_extractions.append(f"Uncertain extraction: {label}")
            return valid, origin
        if not valid:
            unsupported_claims.append(f"Missing valid transcript reference for {label}")
            return valid, "uncertain"
        return valid, origin

    for topic in understanding.topic_sequence:
        valid_refs, invalid, segs = validate_source_references(
            topic.source_references, preprocessed
        )
        invalid_total += invalid
        covered_segments.update(segs)
        topic.source_references = valid_refs

    for concept in understanding.concepts:
        refs, origin = _check_refs(
            concept.source_references, f"concept '{concept.title}'", concept.evidence_origin
        )
        concept.source_references = refs
        concept.evidence_origin = origin  # type: ignore[assignment]

    for definition in understanding.definitions:
        refs, origin = _check_refs(
            definition.source_references,
            f"definition '{definition.term}'",
            definition.evidence_origin,
        )
        definition.source_references = refs
        definition.evidence_origin = origin  # type: ignore[assignment]

    for example in understanding.examples:
        refs, origin = _check_refs(
            example.source_references, f"example '{example.title}'", example.evidence_origin
        )
        example.source_references = refs
        example.evidence_origin = origin  # type: ignore[assignment]

    for eq in understanding.equations:
        refs, origin = _check_refs(
            eq.source_references, f"equation '{eq.description}'", eq.evidence_origin
        )
        eq.source_references = refs
        eq.evidence_origin = origin  # type: ignore[assignment]
        if eq.is_uncertain:
            note = eq.uncertainty_note or "Flagged for mathematical verification."
            uncertain_extractions.append(f"Equation '{eq.description}': {note}")

    for comp in understanding.comparisons:
        refs, origin = _check_refs(
            comp.source_references, f"comparison '{comp.title}'", comp.evidence_origin
        )
        comp.source_references = refs
        comp.evidence_origin = origin  # type: ignore[assignment]

    for pt in understanding.important_points:
        refs, origin = _check_refs(
            pt.source_references,
            f"important point #{pt.sequence_number}",
            pt.evidence_origin,
        )
        pt.source_references = refs
        pt.evidence_origin = origin  # type: ignore[assignment]

    for step in understanding.teaching_sequence:
        valid_refs, invalid, segs = validate_source_references(
            step.source_references, preprocessed
        )
        invalid_total += invalid
        covered_segments.update(segs)
        step.source_references = valid_refs

    if not understanding.topic_sequence:
        missing_sections.append("topic_sequence")
    if not understanding.concepts:
        missing_sections.append("concepts")

    total_segs = len(preprocessed.segments)
    covered_count = len(covered_segments)
    coverage = round(covered_count / total_segs, 4) if total_segs > 0 else 0.0

    status: str = "valid"
    if invalid_total > 0 or unsupported_claims or uncertain_extractions or missing_sections:
        status = "valid_with_warnings"

    understanding.source_coverage = coverage
    understanding.quality_report = QualityReport(
        transcript_coverage=coverage,
        covered_segment_count=covered_count,
        total_segment_count=total_segs,
        unsupported_claims=unsupported_claims,
        missing_sections=missing_sections,
        uncertain_extractions=uncertain_extractions,
        invalid_reference_count=invalid_total,
        schema_validation_status=status,  # type: ignore[arg-type]
    )
    return understanding
