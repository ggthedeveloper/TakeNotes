"""Tests for preprocessing, chunking, multi-pass understanding, traceability, and LLM adapters."""

from uuid import uuid4

import httpx
import pytest
from pydantic import BaseModel

from app.core.exceptions import BadRequestError
from app.db.models.transcript import TranscriptSegment
from app.ingestion.cache import MetadataCache
from app.providers.contracts import StructuredGenerationRequest
from app.providers.exceptions import ProviderRateLimitError, ProviderResponseError
from app.providers.interfaces.base import RetryPolicy
from app.providers.llm_adapters import (
    AnthropicLLMProvider,
    GeminiLLMProvider,
    OllamaLLMProvider,
    OpenAICompatibleLLMProvider,
)
from app.providers.mock import MockLLMProvider
from app.understanding.chunker import chunk_transcript
from app.understanding.pipeline import (
    LectureUnderstandingPipeline,
    _extract_mock_equation,
    _safe_title_snippet,
)
from app.understanding.playlist_analyzer import aggregate_playlist_understanding
from app.understanding.preprocessor import preprocess_transcript_segments
from app.understanding.schemas import (
    Concept,
    Equation,
    LectureUnderstanding,
    QualityReport,
    SourceReference,
)
from app.understanding.validator import validate_and_score_understanding


def _seg(seq: int, start: float, end: float, text: str) -> TranscriptSegment:
    return TranscriptSegment(
        id=uuid4(),
        transcript_id=uuid4(),
        sequence_number=seq,
        start_time=start,
        end_time=end,
        text=text,
    )


def test_transcript_preprocessing_languages_and_validation() -> None:
    raw = [
        _seg(1, 0.0, 2.0, "   "),
        _seg(
            2,
            2.0,
            5.0,
            "Professor: Linear independence is defined as no non-trivial combination.",
        ),
        _seg(3, 5.0, 7.0, "Linear independence is defined as no non-trivial combination."),
        _seg(4, 7.0, 12.0, "For example, let A x = 0 where x = 0 is the only solution."),
        _seg(5, 13.0, 16.0, "Important: remember that rank plus nullity equals n."),
    ]
    pre = preprocess_transcript_segments(lecture_id="lec-1", raw_segments=raw)
    assert pre.removed_empty_count == 1
    assert pre.removed_duplicate_count == 0  # speaker-prefixed vs non-prefixed differ
    assert len(pre.segments) == 4
    assert pre.segments[0].speaker == "Professor"
    assert "A x = 0" in pre.segments[2].text
    assert pre.detected_language == "en"

    # Hinglish detection
    hinglish_raw = [
        _seg(1, 0.0, 4.0, "Aaj hum eigenvalues aur eigenvectors kaise nikalte hain dekho."),
        _seg(2, 4.0, 8.0, "Iska matlab hai A v = lambda v."),
    ]
    pre_hinglish = preprocess_transcript_segments(lecture_id="lec-2", raw_segments=hinglish_raw)
    assert pre_hinglish.detected_language == "hinglish"

    # Hindi Devanagari detection
    hindi_raw = [_seg(1, 0.0, 4.0, "आज हम रैखिक बीजगणित का अध्ययन करेंगे।")]
    pre_hindi = preprocess_transcript_segments(lecture_id="lec-3", raw_segments=hindi_raw)
    assert pre_hindi.detected_language == "hi"

    # Invalid timestamps rejected
    with pytest.raises(BadRequestError):
        preprocess_transcript_segments(
            lecture_id="lec-bad",
            raw_segments=[_seg(1, 10.0, 5.0, "Backwards time")],
        )


def test_token_aware_chunking_with_context_overlap() -> None:
    raw = [
        _seg(
            i,
            float((i - 1) * 5),
            float(i * 5),
            f"Sentence {i}. Here we derive equation y = {i} * x + 1 in detail.",
        )
        for i in range(1, 25)
    ]
    pre = preprocess_transcript_segments(lecture_id="lec-chunk", raw_segments=raw)
    chunks = chunk_transcript(pre, max_chunk_tokens=150, overlap_tokens=45)

    assert len(chunks) >= 3
    assert [c.sequence_number for c in chunks] == list(range(1, len(chunks) + 1))
    # Subsequent chunks carry overlap segments from preceding chunk
    assert len(chunks[1].overlap_segment_ids) >= 1
    assert set(chunks[1].overlap_segment_ids).issubset(set(chunks[0].segment_ids))
    # All segments are covered as primary in order
    all_primary = [sid for ch in chunks for sid in ch.primary_segment_ids]
    assert all_primary == [s.segment_id for s in pre.segments]


@pytest.mark.asyncio
async def test_multipass_pipeline_reconciliation_and_teaching_order() -> None:
    raw = [
        _seg(1, 0.0, 5.0, "A vector space is defined as a set closed under addition."),
        _seg(2, 5.0, 10.0, "For example, R^2 is a vector space over the real numbers."),
        _seg(3, 10.0, 15.0, "Notice the equation A x = b for linear systems."),
        _seg(4, 15.0, 20.0, "Important: in conclusion, every basis has the same size."),
    ]
    pre = preprocess_transcript_segments(lecture_id="lec-pipe", raw_segments=raw)
    pipeline = LectureUnderstandingPipeline(
        llm=MockLLMProvider(),
        cache=MetadataCache(),
        max_chunk_tokens=160,
        overlap_tokens=30,
        cache_ttl_seconds=0,
    )
    understanding, chunks, usage = await pipeline.run(
        lecture_id="lec-pipe",
        lecture_title="Vector Spaces",
        preprocessed=pre,
        output_language="hinglish",
        analysis_depth="standard",
    )
    assert len(chunks) >= 1
    assert understanding.output_language == "hinglish"
    assert len(understanding.concepts) >= 1
    assert len(understanding.definitions) >= 1
    assert len(understanding.examples) >= 1
    assert len(understanding.equations) >= 1
    assert len(understanding.important_points) >= 1
    assert understanding.quality_report.invalid_reference_count == 0
    assert understanding.source_coverage > 0.0
    # Teaching sequence is chronologically ordered
    starts = [s.start_time for s in understanding.teaching_sequence]
    assert starts == sorted(starts)
    assert usage["total_tokens"] > 0


def test_source_reference_validation_rejects_hallucinated_refs() -> None:
    s1 = _seg(1, 0.0, 4.0, "Valid segment one.")
    pre = preprocess_transcript_segments(lecture_id="lec-val", raw_segments=[s1])

    understanding = LectureUnderstanding(
        lecture_id="lec-val",
        lecture_title="Traceability Test",
        detected_language="en",
        output_language="en",
        subject="Math",
        main_topic="Traceability",
        overview="Overview",
        concepts=[
            Concept(
                concept_id="c1",
                title="Grounded Concept",
                definition="Def",
                detailed_explanation="Explained in seg 1",
                sequence_number=1,
                source_references=[
                    SourceReference(
                        transcript_segment_ids=[str(s1.id)],
                        start_time=0.0,
                        end_time=4.0,
                        source_text="Valid segment one.",
                    )
                ],
            ),
            Concept(
                concept_id="c2",
                title="Hallucinated Concept",
                definition="Def",
                detailed_explanation="Claims fake segment",
                sequence_number=2,
                source_references=[
                    SourceReference(
                        transcript_segment_ids=["non-existent-seg-id"],
                        start_time=999.0,
                        end_time=1005.0,
                        source_text="Fake quote",
                    )
                ],
            ),
        ],
        equations=[
            Equation(
                equation_id="eq1",
                description="Uncertain Spoken Formula",
                latex_expression="E = mc^2",
                is_uncertain=True,
                uncertainty_note="Notation inferred from audio.",
                sequence_number=1,
                source_references=[
                    SourceReference(
                        transcript_segment_ids=[str(s1.id)],
                        start_time=0.0,
                        end_time=4.0,
                        source_text="Valid segment one.",
                    )
                ],
            )
        ],
        quality_report=QualityReport(
            transcript_coverage=0.0,
            covered_segment_count=0,
            total_segment_count=1,
        ),
    )

    audited = validate_and_score_understanding(understanding, pre)
    assert audited.quality_report.invalid_reference_count >= 1
    assert audited.concepts[1].evidence_origin == "uncertain"
    assert len(audited.quality_report.unsupported_claims) == 1
    assert len(audited.quality_report.uncertain_extractions) == 1
    assert audited.quality_report.schema_validation_status == "valid_with_warnings"


def test_playlist_aggregation_preserves_order_and_detects_repeated_concepts() -> None:
    u1 = LectureUnderstanding(
        lecture_id="l1",
        lecture_title="Lecture 1: Matrices",
        detected_language="en",
        subject="Linear Algebra",
        main_topic="Matrices",
        overview="Intro",
        concepts=[
            Concept(
                concept_id="c1",
                title="Matrix Multiplication",
                detailed_explanation="Row by column.",
                sequence_number=1,
            )
        ],
        quality_report=QualityReport(
            transcript_coverage=1.0, covered_segment_count=1, total_segment_count=1
        ),
    )
    u2 = LectureUnderstanding(
        lecture_id="l2",
        lecture_title="Lecture 2: Determinants",
        detected_language="en",
        subject="Linear Algebra",
        main_topic="Determinants",
        overview="Det",
        concepts=[
            Concept(
                concept_id="c1",
                title="Matrix Multiplication",
                detailed_explanation="det(AB) = det(A)det(B).",
                prerequisites=["Matrix Multiplication"],
                sequence_number=1,
            )
        ],
        quality_report=QualityReport(
            transcript_coverage=1.0, covered_segment_count=1, total_segment_count=1
        ),
    )

    pl = aggregate_playlist_understanding(
        source_id="src-1",
        playlist_title="MIT 18.06",
        output_language="en",
        ordered_lectures=[(1, u2), (0, u1)],
    )
    assert [s.lecture_id for s in pl.lecture_summaries] == ["l1", "l2"]
    assert len(pl.repeated_concepts) == 1
    assert pl.repeated_concepts[0].concept_title == "Matrix Multiplication"
    assert pl.repeated_concepts[0].occurrence_count == 2
    assert len(pl.cross_lecture_relationships) == 1
    assert pl.cross_lecture_relationships[0].relationship_type == "prerequisite"


class _TinySchema(BaseModel):
    topic: str
    count: int


@pytest.mark.asyncio
async def test_real_llm_adapters_structured_json_and_errors_via_mock_transport() -> None:
    from pydantic import SecretStr

    # Gemini adapter
    gemini = GeminiLLMProvider(
        api_key=SecretStr("fake-gemini-key"),
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                json={
                    "candidates": [
                        {"content": {"parts": [{"text": '{"topic": "Calculus", "count": 3}'}]}}
                    ],
                    "usageMetadata": {
                        "promptTokenCount": 10,
                        "candidatesTokenCount": 5,
                        "totalTokenCount": 15,
                    },
                },
            )
        ),
    )
    g_resp = await gemini.generate_structured_with_usage(
        StructuredGenerationRequest(prompt="Test", output_schema=_TinySchema)
    )
    assert isinstance(g_resp.output, _TinySchema)
    assert g_resp.output.topic == "Calculus"
    assert g_resp.usage["total_tokens"] == 15

    # OpenAI adapter
    openai_llm = OpenAICompatibleLLMProvider(
        provider_name="openai",
        api_key=SecretStr("sk-fake"),
        default_model="gpt-4.1-mini",
        base_url="https://api.openai.com/v1",
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": '{"topic": "Physics", "count": 2}'}}],
                    "usage": {"prompt_tokens": 8, "completion_tokens": 4, "total_tokens": 12},
                },
            )
        ),
    )
    o_resp = await openai_llm.generate_structured_with_usage(
        StructuredGenerationRequest(prompt="Test", output_schema=_TinySchema)
    )
    assert o_resp.output.topic == "Physics"  # type: ignore[attr-defined]

    # Anthropic tool_use adapter
    anthropic_llm = AnthropicLLMProvider(
        api_key=SecretStr("sk-ant-fake"),
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                json={
                    "content": [
                        {
                            "type": "tool_use",
                            "name": "emit_structured_output",
                            "input": {"topic": "Biology", "count": 4},
                        }
                    ],
                    "usage": {"input_tokens": 9, "output_tokens": 6},
                },
            )
        ),
    )
    a_resp = await anthropic_llm.generate_structured_with_usage(
        StructuredGenerationRequest(prompt="Test", output_schema=_TinySchema)
    )
    assert a_resp.output.topic == "Biology"  # type: ignore[attr-defined]

    # Ollama rate-limit / invalid JSON handling
    ollama_bad = OllamaLLMProvider(
        retry_policy=RetryPolicy(timeout_seconds=1.0, max_retries=0),
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json={"message": {"content": "not json"}})
        ),
    )
    with pytest.raises(ProviderResponseError):
        await ollama_bad.generate_structured(
            StructuredGenerationRequest(prompt="Test", output_schema=_TinySchema)
        )

    gemini_429 = GeminiLLMProvider(
        api_key=SecretStr("fake-gemini-key"),
        retry_policy=RetryPolicy(timeout_seconds=1.0, max_retries=0),
        transport=httpx.MockTransport(lambda _: httpx.Response(429, json={})),
    )
    with pytest.raises(ProviderRateLimitError):
        await gemini_429.generate_structured(
            StructuredGenerationRequest(prompt="Test", output_schema=_TinySchema)
        )


def test_mock_snippet_and_equation_extraction_preserve_latex() -> None:
    text = (
        r"1. Introduction to Eigenvalues: An eigenvector v satisfies "
        r"$A\mathbf{v} = \lambda\mathbf{v}$ and $\det(A - \lambda I) = 0$."
    )
    snip = _safe_title_snippet(text, limit=64)
    assert "$" not in snip
    assert r"\ma" not in snip

    ov = _safe_title_snippet(text, limit=75, strip_dollars=False)
    assert ov.count("$") % 2 == 0

    expr, has_eq = _extract_mock_equation(text)
    assert has_eq is True
    assert expr == r"A\mathbf{v} = \lambda\mathbf{v}"

    spoken_only, has_spoken_eq = _extract_mock_equation(
        "The characteristic polynomial equation vanishes at eigenvalues."
    )
    assert has_spoken_eq is False
    assert "characteristic polynomial equation" in spoken_only

    mixed_title = _safe_title_snippet(
        r"Vector Equation $A\mathbf{v} = \lambda\mathbf{v}$ in $\det(A - \lambda I) = 0$",
        limit=64,
    )
    assert "mathbf" not in mixed_title
    assert "Av = λv" in mixed_title

    det_eq, has_det_eq = _extract_mock_equation(r"Solve \det(A - \lambda I) = 0 for lambda.")
    assert has_det_eq is True
    assert r"\det(A - \lambda I) = 0" in det_eq

    valid_latex_only, has_latex_math = _extract_mock_equation(
        r"The formula uses $\frac{n(n+1)}{2}$ over natural numbers."
    )
    assert has_latex_math is True
    assert r"\frac{n(n+1)}{2}" in valid_latex_only

    cmd_only, has_cmd_math = _extract_mock_equation(
        r"The formula involves \sum_{k=1}^n k^2 for partial sums."
    )
    assert has_cmd_math is True
    assert r"\sum_{k=1}^n" in cmd_only

    bounded_eq, has_bounded_eq = _extract_mock_equation(
        "Definition: A basis is defined as a linearly independent spanning set where dimension = n."
    )
    assert has_bounded_eq is True
    assert "Definition:" not in bounded_eq
    assert len(bounded_eq) <= 40
    assert "dimension = n" in bounded_eq
