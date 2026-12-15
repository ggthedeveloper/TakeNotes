"""Tests for Phase RAG-4 query intelligence, decomposition, diversity, reranking, and security."""

from __future__ import annotations

import uuid
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import AuthorizationError, NotFoundError
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.lecture import Lecture
from app.db.models.project import Project
from app.db.models.source import Source
from app.db.models.transcript import Transcript, TranscriptSegment
from app.db.models.user import User
from app.db.session import build_engine
from app.providers.contracts import (
    EmbeddingRequest,
    EmbeddingResponse,
    StructuredGenerationRequest,
    StructuredGenerationResponse,
)
from app.providers.exceptions import ProviderUnavailableError
from app.providers.interfaces.base import BaseEmbeddingProvider, BaseLLMProvider
from app.providers.mock import MockLLMProvider
from app.rag.indexer import RAGIndexService, ensure_rag_fts_schema
from app.rag.query_intelligence import (
    QueryIntelligenceConfig,
    QueryIntelligenceService,
    QueryRewriteLLMOutput,
    classify_query,
    decompose_query,
    expand_query_terms,
)
from app.rag.reranker import LocalONNXReranker, MockReranker, RerankDocument
from app.rag.retriever import RAGRetrievalService, RetrievedEvidenceItem, _apply_evidence_diversity


def _seed_user_course(
    db: Session,
    *,
    email: str,
    courses: list[tuple[str, str, str, str]],
) -> tuple[User, dict[str, uuid.UUID], dict[str, uuid.UUID]]:
    user = User(
        id=uuid.uuid4(),
        name=email.split("@")[0],
        email=email,
        hashed_password=hash_password("StrongPass123!"),
        is_active=True,
    )
    db.add(user)
    db.flush()
    proj_map: dict[str, uuid.UUID] = {}
    lec_map: dict[str, uuid.UUID] = {}

    for idx, (cname, ltitle, lang, text_val) in enumerate(courses):
        if cname not in proj_map:
            p = Project(id=uuid.uuid4(), user_id=user.id, title=cname, status="ready")
            db.add(p)
            db.flush()
            proj_map[cname] = p.id
        s = Source(
            id=uuid.uuid4(),
            user_id=user.id,
            project_id=proj_map[cname],
            source_type="manual",
            source_url=f"manual://{uuid.uuid4()}",
            original_url=f"manual://{uuid.uuid4()}",
            title=cname,
            total_videos=1,
        )
        db.add(s)
        db.flush()
        lec = Lecture(
            id=uuid.uuid4(),
            source_id=s.id,
            youtube_video_id=f"r4{idx:09d}",
            title=ltitle,
            original_url=f"manual://{uuid.uuid4()}",
            playlist_position=idx + 1,
            processing_status="completed",
        )
        db.add(lec)
        db.flush()
        lec_map[ltitle] = lec.id
        tr = Transcript(
            id=uuid.uuid4(),
            lecture_id=lec.id,
            language=lang,
            source_method="manual",
            full_text=text_val,
            status="completed",
        )
        db.add(tr)
        db.flush()
        db.add(
            TranscriptSegment(
                id=uuid.uuid4(),
                transcript_id=tr.id,
                sequence_number=1,
                start_time=0.0,
                end_time=20.0,
                text=text_val,
            )
        )
    db.commit()
    return user, proj_map, lec_map


class _ConceptEmbedder(BaseEmbeddingProvider):
    provider_name = "mock"
    dimensions = 4
    model_version = "r4-concept-v1"

    def __init__(self) -> None:
        super().__init__(default_model="r4-concept-v1")

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        vecs = []
        for t in request.texts:
            low = t.lower()
            v = [
                1.0 if ("deadlock" in low or "circular" in low or "os" in low) else 0.05,
                1.0 if ("mutex" in low or "semaphore" in low or "sync" in low) else 0.05,
                1.0 if ("eigen" in low or "सदिश" in t or "अभिलाक्षणिक" in t) else 0.05,
                0.1,
            ]
            n = float(np.linalg.norm(v))
            vecs.append([x / n for x in v])
        return EmbeddingResponse(
            provider="mock",
            model=self.default_model,
            embeddings=vecs,
            dimensions=4,
            model_version="r4-concept-v1",
            normalized=True,
        )


def test_query_classification_expansion_and_decomposition() -> None:
    q_types = classify_query("Compare mutexes and semaphores across courses?")
    assert "comparison" in q_types
    assert "cross_course" in q_types
    assert "multi_part" in q_types

    simple_types = classify_query("What is a deadlock?")
    assert "definition" in simple_types
    assert decompose_query("What is a deadlock?", query_types=simple_types) == []

    subqs = decompose_query(
        "Compare mutexes and semaphores",
        query_types=["comparison", "multi_part"],
        max_subqueries=4,
    )
    assert len(subqs) >= 2
    assert "mutexes" in subqs and "semaphores" in subqs

    terms, expanded = expand_query_terms("Explain deadlock in OS", max_expansions=2)
    assert len(terms) <= 2
    assert expanded is not None
    assert "circular wait" in expanded or "operating system" in expanded


@pytest.mark.asyncio
async def test_query_rewriting_validation_and_consent() -> None:
    svc = QueryIntelligenceService()

    class BadRewriteLLM(BaseLLMProvider):
        provider_name = "mock"

        def __init__(self) -> None:
            super().__init__(default_model="bad-rw")

        async def generate(self, request):  # pragma: no cover
            raise NotImplementedError

        async def generate_structured(self, request: StructuredGenerationRequest):
            return (await self.generate_structured_with_usage(request)).output

        async def generate_structured_with_usage(self, request: StructuredGenerationRequest):
            return StructuredGenerationResponse(
                provider="mock",
                model="bad-rw",
                output=QueryRewriteLLMOutput(
                    rewritten_queries=["", "deadlock in os", "circular wait deadlock"]
                ),
                usage={},
            )

        def get_model_info(self, model=None):  # pragma: no cover
            raise NotImplementedError

    res = await svc.analyze(
        "deadlock in os",
        config=QueryIntelligenceConfig(enable_llm_rewrite=True),
        llm_provider=BadRewriteLLM(),
    )
    assert res.query_variants[0].normalized_query == "deadlock in os"
    assert "circular wait deadlock" in [v.normalized_query for v in res.query_variants]

    # Cloud rewrite blocked without explicit consent -> falls back safely to original query
    class CloudLLM(MockLLMProvider):
        provider_name = "gemini"

    fallback_res = await svc.analyze(
        "deadlock in os",
        config=QueryIntelligenceConfig(enable_llm_rewrite=True, enable_expansion=False),
        llm_provider=CloudLLM(),
        allow_external_transmission=False,
    )
    assert fallback_res.query_variants[0].normalized_query == "deadlock in os"
    assert fallback_res.warnings

    with pytest.raises(AuthorizationError):
        from app.rag.query_intelligence import rewrite_query_with_llm

        await rewrite_query_with_llm(
            normalized_query="deadlock",
            llm_provider=CloudLLM(),
            allow_external_transmission=False,
        )


def test_reranker_mock_onnx_fallback_and_diversity() -> None:
    c1, c2 = uuid.uuid4(), uuid.uuid4()
    docs = [
        RerankDocument(
            chunk_id=c1, text="operating system scheduling", base_score=0.03, base_rank=1
        ),
        RerankDocument(
            chunk_id=c2, text="deadlock circular wait condition", base_score=0.02, base_rank=2
        ),
    ]
    mock_rr = MockReranker()
    ranked = mock_rr.rerank(query="deadlock circular wait", documents=docs)
    assert ranked[0].chunk_id == c2

    # Missing ONNX cache raises ProviderUnavailableError without downloading
    missing_onnx = LocalONNXReranker(cache_dir=Path("/tmp/nonexistent_reranker_dir"))
    assert missing_onnx.is_loaded is False
    with pytest.raises(ProviderUnavailableError):
        missing_onnx.rerank(query="test", documents=docs)

    # Non-finite score rejected cleanly
    bad_onnx = LocalONNXReranker(scorer_fn=lambda pairs: [float("nan")] * len(pairs))
    with pytest.raises(ValueError, match="non-finite"):
        bad_onnx.rerank(query="test", documents=docs)

    # Diversity preserves recall for single-lecture while prioritizing distinct lectures
    lec_a, lec_b = uuid.uuid4(), uuid.uuid4()
    items = [
        RetrievedEvidenceItem(
            chunk_id=uuid.uuid4(),
            chunk_key=f"a:{i}",
            source_id=uuid.uuid4(),
            course_id=uuid.uuid4(),
            course_name="OS",
            lecture_id=lec_a,
            lecture_title="Lec A",
            transcript_text=f"Chunk {i}",
            start_time=float(i),
            end_time=float(i + 1),
            start_char_offset=0,
            end_char_offset=10,
            sequence_number=i,
            segment_ids=[f"seg-{i}"],
            language="en",
            score=0.9 - i * 0.01,
            retrieval_method="hybrid",
            semantic_rank=i,
            semantic_score=0.9,
            lexical_rank=i,
            lexical_score=2.0,
            contributing_branches=["semantic", "lexical"],
        )
        for i in range(1, 5)
    ] + [
        RetrievedEvidenceItem(
            chunk_id=uuid.uuid4(),
            chunk_key="b:1",
            source_id=uuid.uuid4(),
            course_id=uuid.uuid4(),
            course_name="OS",
            lecture_id=lec_b,
            lecture_title="Lec B",
            transcript_text="Other lecture",
            start_time=0.0,
            end_time=5.0,
            start_char_offset=0,
            end_char_offset=10,
            sequence_number=1,
            segment_ids=["seg-b1"],
            language="en",
            score=0.5,
            retrieval_method="hybrid",
            semantic_rank=5,
            semantic_score=0.5,
            lexical_rank=5,
            lexical_score=1.0,
            contributing_branches=["semantic", "lexical"],
        )
    ]
    diversified, _ = _apply_evidence_diversity(items, max_per_lecture=2, top_k=4)
    assert len(diversified) == 4
    assert any(d.lecture_id == lec_b for d in diversified)


@pytest.mark.asyncio
async def test_advanced_hybrid_rerank_fallback_and_cross_user_security(tmp_path: Path) -> None:
    db_path = tmp_path / "rag4_test.db"
    engine = build_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
    )

    with SessionMaker() as db:
        ensure_rag_fts_schema(db)
        alice, proj_a, _ = _seed_user_course(
            db,
            email="alice4@example.com",
            courses=[
                (
                    "Operating Systems",
                    "Deadlock & Sync",
                    "en",
                    (
                        "Deadlock occurs with circular wait. "
                        "Mutexes and semaphores coordinate threads."
                    ),
                ),
                (
                    "Linear Algebra",
                    "Hindi Eigenvalues",
                    "hi",
                    "सदिश समष्टि में अभिलाक्षणिक मान महत्वपूर्ण हैं।",
                ),
            ],
        )
        bob, proj_b, _ = _seed_user_course(
            db,
            email="bob4@example.com",
            courses=[
                (
                    "Bob OS",
                    "Bob Secret Sync",
                    "en",
                    "Bob private mutexes and circular wait notes.",
                )
            ],
        )
        indexer = RAGIndexService()
        emb = _ConceptEmbedder()
        await indexer.index_all_courses(db, user_id=alice.id, embedding_provider=emb)
        await indexer.index_all_courses(db, user_id=bob.id, embedding_provider=emb)

        retriever = RAGRetrievalService()

        # Multi-part query with MockReranker
        out = await retriever.retrieve(
            db,
            user_id=alice.id,
            query="Compare mutexes and semaphores in operating system",
            embedding_provider=emb,
            enable_reranking=True,
            reranker=MockReranker(),
        )
        assert out.diagnostics.reranking_applied is True
        assert len(out.diagnostics.query_variants) >= 2
        assert all(r.course_id in proj_a.values() for r in out.results)

        # Unavailable local reranker safely falls back to RRF without failing
        fallback_out = await retriever.retrieve(
            db,
            user_id=alice.id,
            query="deadlock",
            embedding_provider=emb,
            enable_reranking=True,
            reranker=LocalONNXReranker(cache_dir=Path("/tmp/missing_rag4_rr")),
        )
        assert fallback_out.diagnostics.reranking_applied is False
        assert fallback_out.results
        assert any("fell back to RRF" in w for w in fallback_out.diagnostics.warnings)

        # Cross-user filter isolation preserved even with decomposition & expansion
        with pytest.raises(NotFoundError):
            await retriever.retrieve(
                db,
                user_id=alice.id,
                query="Compare mutexes and circular wait",
                embedding_provider=emb,
                course_ids=[proj_b["Bob OS"]],
            )

    engine.dispose()
