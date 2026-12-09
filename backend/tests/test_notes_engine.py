"""Unit tests for Phase 4 Notes Generation Engine, Math Verifier, Diagrams, and Coverage."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.db.base import Base
from app.db.models.notes import NotesDocument, NotesGenerationJob
from app.db.models.user import User
from app.ingestion.cache import MetadataCache
from app.jobs.runner import mark_interrupted_jobs_failed
from app.notes.coverage import evaluate_notes_coverage
from app.notes.diagrams import build_topic_diagram, validate_diagram_spec
from app.notes.generator import NotesGenerationPipeline
from app.notes.math_verifier import (
    verify_derivation_steps,
    verify_equation_expression,
    verify_solved_problem,
)
from app.notes.playlist_notes import generate_playlist_notes
from app.notes.schemas import (
    CustomGenerationOptions,
    DiagramSpec,
    SolvedProblemData,
)
from app.providers.exceptions import ProviderUnavailableError
from app.providers.interfaces.base import BaseLLMProvider
from app.providers.mock import MockLLMProvider
from app.understanding.preprocessor import preprocess_transcript_segments
from app.understanding.schemas import (
    Comparison,
    Concept,
    DefinitionItem,
    Equation,
    Example,
    ImportantPoint,
    LectureUnderstanding,
    QualityReport,
    SourceReference,
    Topic,
)


def _sample_understanding(
    lecture_id: str = "lec-1", title: str = "Eigenvalues"
) -> LectureUnderstanding:
    ref1 = SourceReference(
        transcript_segment_ids=["seg-1"],
        start_time=0.0,
        end_time=12.0,
        source_text="An eigenvector v satisfies A v = lambda v.",
    )
    ref2 = SourceReference(
        transcript_segment_ids=["seg-2"],
        start_time=20.0,
        end_time=30.0,
        source_text="Let us solve det(A - lambda I) = 0 with a 2x2 numeric example.",
    )
    return LectureUnderstanding(
        lecture_id=lecture_id,
        lecture_title=title,
        detected_language="en",
        output_language="en",
        subject="Linear Algebra",
        main_topic="Eigenvalues and Eigenvectors",
        overview="Introduces characteristic equations and diagonalization.",
        learning_objectives=["Define eigenvalues", "Solve characteristic equations"],
        topic_sequence=[
            Topic(
                topic_id="t1",
                title="Eigenvector Definition",
                description="Introduces Ax = lambda x and geometric scaling.",
                subtopics=["Geometric intuition", "Characteristic polynomial"],
                sequence_number=1,
                start_time=0.0,
                end_time=15.0,
                concept_ids=["c1", "c2"],
                source_references=[ref1],
            ),
            Topic(
                topic_id="t2",
                title="Computing Eigenvalues",
                description="Solves the determinant equation step by step.",
                subtopics=["Trace and determinant"],
                sequence_number=2,
                start_time=15.0,
                end_time=35.0,
                concept_ids=["c3"],
                source_references=[ref2],
            ),
        ],
        concepts=[
            Concept(
                concept_id="c1",
                title="Eigenvector",
                definition="Nonzero vector scaled by matrix A.",
                detailed_explanation="When A multiplies v, direction stays invariant.",
                importance="Fundamental for modal decomposition.",
                sequence_number=1,
                related_concepts=["c2"],
                source_references=[ref1],
            ),
            Concept(
                concept_id="c2",
                title="Eigenvalue",
                definition="Scalar factor lambda associated with an eigenvector.",
                detailed_explanation="Measures stretching factor along eigenvector direction.",
                importance="Determines system stability.",
                sequence_number=2,
                prerequisites=["c1"],
                source_references=[ref1],
            ),
            Concept(
                concept_id="c3",
                title="Characteristic Equation",
                definition="det(A - lambda I) = 0.",
                detailed_explanation="Roots of this polynomial yield all eigenvalues.",
                importance="Standard algorithm for small matrices.",
                sequence_number=3,
                prerequisites=["c2"],
                source_references=[ref2],
            ),
        ],
        definitions=[
            DefinitionItem(
                definition_id="d1",
                term="Spectrum",
                definition="The multiset of all eigenvalues of a matrix.",
                context="Introduced alongside eigenvalues",
                sequence_number=1,
                source_references=[ref1],
            )
        ],
        examples=[
            Example(
                example_id="ex1",
                title="2x2 Diagonal Example",
                problem_statement="Find eigenvalues of diag(2, 5).",
                solution_steps=["(2 - lambda)(5 - lambda) = 0", "2 + 3 = 5"],
                final_answer="lambda = 2, 5",
                sequence_number=1,
                source_references=[ref2],
            )
        ],
        equations=[
            Equation(
                equation_id="eq1",
                description="Eigenvalue Equation",
                latex_expression="A v = \\lambda v",
                variables={"A": "Square matrix", "v": "Eigenvector"},
                derivation_steps=["Start with A v = lambda v", "(A - lambda I) v = 0"],
                sequence_number=1,
                source_references=[ref1],
            ),
            Equation(
                equation_id="eq2",
                description="Numeric Determinant Identity",
                latex_expression="2 * 5 - 1 = 9",
                sequence_number=2,
                source_references=[ref2],
            ),
        ],
        comparisons=[
            Comparison(
                comparison_id="cmp1",
                title="Symmetric vs General Matrices",
                compared_items=["Symmetric", "General"],
                criteria=[{"criterion": "Eigenvalues", "Symmetric": "Real", "General": "Complex"}],
                summary="Symmetric matrices guarantee real eigenvalues.",
                sequence_number=1,
                source_references=[ref2],
            )
        ],
        important_points=[
            ImportantPoint(
                point_id="p1",
                category="lecturer_emphasis",
                statement="The zero vector is never counted as an eigenvector.",
                sequence_number=1,
                source_references=[ref1],
            )
        ],
        conclusion="Eigenvalues reveal invariant directions of linear operators.",
        source_coverage=1.0,
        quality_report=QualityReport(
            transcript_coverage=1.0,
            covered_segment_count=2,
            total_segment_count=2,
        ),
    )


@pytest.mark.parametrize(
    "mode",
    ["professor", "detailed", "beginner", "exam", "revision", "custom"],
)
def test_all_notes_generation_modes_preserve_coverage(mode: str) -> None:
    understanding = _sample_understanding()
    pipeline = NotesGenerationPipeline(
        llm=MockLLMProvider(default_model="mock-lecture-v1"),
        settings=Settings(APP_ENV="test"),
        cache=MetadataCache(settings=Settings(APP_ENV="test", YOUTUBE_CACHE_TTL_SECONDS=60)),
    )
    custom_opts = (
        CustomGenerationOptions(
            tone="academic",
            depth="comprehensive",
            include_analogies=True,
            include_flashcards=True,
        )
        if mode == "custom"
        else None
    )

    result = asyncio.run(
        pipeline.generate_for_lecture(
            understanding=understanding,
            mode=mode,  # type: ignore[arg-type]
            language="en",
            custom_options=custom_opts,
        )
    )
    doc = result.document
    assert doc.generation_mode == mode
    assert [s.sequence_number for s in doc.sections] == [1, 2]
    assert doc.coverage_report.covered_concepts == 3
    assert doc.coverage_report.covered_definitions == 1
    assert doc.coverage_report.covered_equations == 2
    assert doc.coverage_report.coverage_score == 1.0


def test_multilingual_hinglish_and_hindi_generation() -> None:
    understanding = _sample_understanding()
    pipeline = NotesGenerationPipeline(
        llm=MockLLMProvider(default_model="mock-lecture-v1"),
        settings=Settings(APP_ENV="test"),
        cache=MetadataCache(settings=Settings(APP_ENV="test", YOUTUBE_CACHE_TTL_SECONDS=60)),
    )

    hinglish = asyncio.run(
        pipeline.generate_for_lecture(
            understanding=understanding,
            mode="beginner",
            language="hinglish",
        )
    )
    assert hinglish.document.language == "hinglish"
    assert "Eigenvector" in hinglish.document.sections[0].subsections[0].title

    hindi = asyncio.run(
        pipeline.generate_for_lecture(
            understanding=understanding,
            mode="revision",
            language="hi",
        )
    )
    assert hindi.document.language == "hi"
    assert hindi.document.sections[0].blocks[0].block_type == "summary_box"


def test_math_verifier_detects_conflicts_and_incomplete_without_fabrication() -> None:
    assert verify_equation_expression("2 + 3 * 4 = 14").status == "verified"
    assert verify_equation_expression("2 + 3 = 6").status == "conflict"
    assert verify_equation_expression("A v = \\lambda v").status == "unverified"
    assert verify_equation_expression("x = ").status == "incomplete"

    incomplete_deriv = verify_derivation_steps(["Start here ... left as an exercise"])
    assert incomplete_deriv.status == "incomplete"

    conflict_problem = verify_solved_problem(
        SolvedProblemData(
            problem_statement="Compute 2 + 2",
            steps=["2 + 2 = 5"],
            final_answer="5",
        )
    )
    assert conflict_problem.verification_status == "conflict"


def test_diagram_builder_and_validator_grounding() -> None:
    understanding = _sample_understanding()
    diagram = build_topic_diagram(
        topic=understanding.topic_sequence[0],
        understanding=understanding,
    )
    assert diagram is not None
    assert diagram.is_grounded is True
    assert diagram.mermaid_code.startswith("flowchart TD")

    bad_diagram = DiagramSpec(
        diagram_id="bad",
        title="Bad",
        mermaid_code="not-valid-mermaid",
        concept_labels=["Quantum Teleportation"],
    )
    checked = validate_diagram_spec(bad_diagram, {"Eigenvector", "Eigenvalue"})
    assert checked.is_grounded is False

    ungrounded_label = DiagramSpec(
        diagram_id="ungrounded",
        title="Hallucinated",
        mermaid_code='flowchart TD\n    A["Hallucinated Topic"]',
        concept_labels=["Hallucinated Topic"],
    )
    assert validate_diagram_spec(ungrounded_label, {"Eigenvector"}).is_grounded is False


def test_coverage_validator_detects_missing_concepts_and_bad_refs() -> None:
    understanding = _sample_understanding()
    pipeline = NotesGenerationPipeline(
        llm=MockLLMProvider(default_model="mock-lecture-v1"),
        settings=Settings(APP_ENV="test"),
        cache=MetadataCache(settings=Settings(APP_ENV="test", YOUTUBE_CACHE_TTL_SECONDS=60)),
    )
    doc = asyncio.run(
        pipeline.generate_for_lecture(understanding=understanding, mode="detailed")
    ).document

    # Drop section 2 and drop formula sheet / glossary to verify omitted detection
    trimmed = doc.model_copy(
        update={
            "sections": [doc.sections[0]],
            "formula_sheet": [],
            "glossary": [],
        }
    )
    preprocessed = preprocess_transcript_segments(
        lecture_id="lec-1",
        raw_segments=[
            SimpleNamespace(
                id="seg-1",
                sequence_number=1,
                start_time=0.0,
                end_time=12.0,
                text="Eigenvector",
            ),
            SimpleNamespace(
                id="seg-2",
                sequence_number=2,
                start_time=12.0,
                end_time=30.0,
                text="Equation",
            ),
        ],
        declared_language="en",
    )
    report = evaluate_notes_coverage(
        trimmed,
        [understanding],
        preprocessed_by_lecture={"lec-1": preprocessed},
    )
    assert report.coverage_score < 1.0
    assert "Characteristic Equation" in report.missing_concept_titles
    assert "Numeric Determinant Identity" in report.missing_equation_descriptions


def test_playlist_notes_preserves_order_and_deduplicates_definitions() -> None:
    u1 = _sample_understanding(lecture_id="lec-1", title="Lecture 1")
    u2 = _sample_understanding(lecture_id="lec-2", title="Lecture 2")
    pipeline = NotesGenerationPipeline(
        llm=MockLLMProvider(default_model="mock-lecture-v1"),
        settings=Settings(APP_ENV="test"),
        cache=MetadataCache(settings=Settings(APP_ENV="test", YOUTUBE_CACHE_TTL_SECONDS=60)),
    )

    res = asyncio.run(
        generate_playlist_notes(
            pipeline=pipeline,
            source_id="src-1",
            playlist_title="Linear Algebra",
            ordered_understandings=[(2, u2), (1, u1)],
            mode="detailed",
            language="en",
        )
    )
    doc = res.document
    assert doc.scope == "playlist"
    assert doc.sections[0].lecture_id == "lec-1"
    assert doc.sections[-1].lecture_id == "lec-2"
    # Second lecture's repeated "Spectrum" definition block should be collapsed to a reference note
    lec2_blocks = doc.sections[2].blocks
    assert any(
        b.block_type == "callout" and "Previously defined in Lecture 1" in b.text
        for b in lec2_blocks
    )


def test_provider_failure_raises_without_silent_fallback() -> None:
    class FailingLLM(BaseLLMProvider):
        provider_name = "openai"

        async def generate(self, request):  # type: ignore[override]
            raise ProviderUnavailableError("Provider offline", provider="openai", model="gpt-4o")

        async def generate_structured(self, request):  # type: ignore[override]
            raise ProviderUnavailableError("Provider offline", provider="openai", model="gpt-4o")

        def get_model_info(self, model=None):  # type: ignore[override]
            raise NotImplementedError

    pipeline = NotesGenerationPipeline(
        llm=FailingLLM(default_model="gpt-4o"),
        settings=Settings(APP_ENV="test"),
        cache=MetadataCache(settings=Settings(APP_ENV="test", YOUTUBE_CACHE_TTL_SECONDS=60)),
    )
    with pytest.raises(ProviderUnavailableError):
        asyncio.run(
            pipeline.generate_for_lecture(understanding=_sample_understanding(), mode="detailed")
        )


def test_startup_recovers_interrupted_notes_generation_jobs() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        user = User(name="Tester", email="t@example.com", hashed_password="x", is_active=True)
        db.add(user)
        db.flush()
        doc = NotesDocument(
            user_id=user.id,
            title="Test",
            generation_mode="detailed",
            language="en",
            status="processing_topics",
            version=1,
        )
        db.add(doc)
        db.flush()
        job = NotesGenerationJob(
            user_id=user.id,
            document_id=doc.id,
            provider="mock",
            model="mock-v1",
            status="processing_topics",
            progress=40,
            created_at=datetime.now(UTC),
        )
        db.add(job)
        db.commit()

        recovered = mark_interrupted_jobs_failed(db)
        assert recovered == 1
        db.refresh(job)
        assert job.status == "failed"
        assert job.error_code == "interrupted_by_restart"
