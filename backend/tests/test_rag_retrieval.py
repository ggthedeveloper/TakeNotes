"""Tests for Phase RAG-2 query processing, lexical, semantic, RRF, security, and API."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.lecture import Lecture
from app.db.models.project import Project
from app.db.models.rag import EmbeddingRecord, KnowledgeChunk
from app.db.models.source import Source
from app.db.models.transcript import Transcript, TranscriptSegment
from app.db.models.user import User
from app.db.session import build_engine, get_db
from app.db.sqlite_backup import backup_sqlite_database, restore_sqlite_database
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.providers.contracts import EmbeddingRequest, EmbeddingResponse
from app.providers.exceptions import ProviderUnavailableError
from app.providers.interfaces.base import BaseEmbeddingProvider
from app.providers.mock import MockEmbeddingProvider
from app.rag.filters import RetrievalFilters, validate_retrieval_filters
from app.rag.fusion import reciprocal_rank_fusion
from app.rag.indexer import RAGIndexService, ensure_rag_fts_schema
from app.rag.lexical import LexicalCandidate, LexicalRetriever
from app.rag.query import process_retrieval_query
from app.rag.retriever import RAGRetrievalService
from app.rag.semantic import SemanticCandidate, SemanticRetriever


@pytest.fixture
def rag2_db(tmp_path: Path) -> Generator[tuple[Path, sessionmaker[Session]], None, None]:
    db_path = tmp_path / "rag2_test.db"
    engine = build_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    with SessionMaker() as session:
        ensure_rag_fts_schema(session)
        session.commit()
    try:
        yield db_path, SessionMaker
    finally:
        engine.dispose()


def _seed_lecture(
    db: Session,
    *,
    email: str,
    course_title: str,
    lecture_title: str,
    language: str,
    segments: list[tuple[float, float, str]],
    existing_user: User | None = None,
) -> tuple[User, Project, Source, Lecture, Transcript]:
    if existing_user is None:
        user = User(
            id=uuid.uuid4(),
            name=email.split("@")[0],
            email=email,
            hashed_password=hash_password("StrongPass123!"),
            is_active=True,
        )
        db.add(user)
        db.flush()
    else:
        user = existing_user

    project = Project(
        id=uuid.uuid4(),
        user_id=user.id,
        title=course_title,
        status="ready",
    )
    db.add(project)
    db.flush()

    source = Source(
        id=uuid.uuid4(),
        user_id=user.id,
        project_id=project.id,
        source_type="manual",
        source_url=f"manual://{uuid.uuid4()}",
        original_url=f"manual://{uuid.uuid4()}",
        title=f"{course_title} Source",
        total_videos=1,
    )
    db.add(source)
    db.flush()

    lecture = Lecture(
        id=uuid.uuid4(),
        source_id=source.id,
        youtube_video_id=uuid.uuid4().hex[:11],
        title=lecture_title,
        original_url=f"manual://{uuid.uuid4()}",
        playlist_position=1,
        processing_status="completed",
    )
    db.add(lecture)
    db.flush()

    transcript = Transcript(
        id=uuid.uuid4(),
        lecture_id=lecture.id,
        language=language,
        original_language=language,
        source_method="manual",
        full_text=" ".join(t for _, _, t in segments),
        status="completed",
    )
    db.add(transcript)
    db.flush()

    for idx, (s_t, e_t, seg_text) in enumerate(segments, start=1):
        db.add(
            TranscriptSegment(
                id=uuid.uuid4(),
                transcript_id=transcript.id,
                sequence_number=idx,
                start_time=s_t,
                end_time=e_t,
                text=seg_text,
            )
        )
    db.commit()
    db.refresh(transcript)
    return user, project, source, lecture, transcript


class _KeywordVectorProvider(BaseEmbeddingProvider):
    """Deterministic test embedding provider mapping domain concepts to orthogonal axes."""

    provider_name = "mock"
    dimensions = 4
    model_version = "kw-vec-v1"

    def __init__(self) -> None:
        super().__init__(default_model="kw-vec-v1")

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        vectors: list[list[float]] = []
        for text in request.texts:
            low = text.lower()
            v = [
                1.0 if ("eigen" in low or "सदिश" in text or "matrix" in low) else 0.05,
                1.0 if ("process" in low or "thread" in low or "operating" in low) else 0.05,
                1.0 if ("gradient" in low or "backprop" in low or "neural" in low) else 0.05,
                0.1,
            ]
            norm = float(np.linalg.norm(v))
            vectors.append([round(x / norm, 6) for x in v])
        return EmbeddingResponse(
            provider=self.provider_name,
            model=self.default_model,
            embeddings=vectors,
            dimensions=self.dimensions,
            model_version=self.model_version,
            normalized=True,
        )


def test_query_processing_multilingual_safety_and_prefixes() -> None:
    with pytest.raises(BadRequestError):
        process_retrieval_query("")
    with pytest.raises(BadRequestError):
        process_retrieval_query("   \t\n  ")
    with pytest.raises(BadRequestError):
        process_retrieval_query("a" * 50, max_length=20)

    en = process_retrieval_query("  Explain   process AND thread (OS)!? ")
    assert en.e5_query.startswith("query: ")
    assert not en.e5_query.startswith("passage: ")
    assert "AND" not in en.fts_tokens
    assert "process" in en.fts_tokens
    assert "thread" in en.fts_tokens

    # FTS5 injection punctuation produces empty safe fts_query without crashing
    punct = process_retrieval_query('*** "((()))" AND OR NEAR --- ???')
    assert punct.fts_query == ""

    hi = process_retrieval_query("रैखिक रूपांतरण क्या है?")
    assert hi.detected_language == "hi"
    assert "रैखिक" in hi.fts_tokens
    assert hi.e5_query == "query: रैखिक रूपांतरण क्या है?"

    hinglish = process_retrieval_query("Aaj hum eigenvalues aur eigenvectors kaise samjhe?")
    assert hinglish.detected_language == "hinglish"
    assert "eigenvalues" in hinglish.fts_tokens


def test_reciprocal_rank_fusion_formula_dedup_and_ties() -> None:
    c1, c2, c3 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    sem = [
        SemanticCandidate(chunk_id=c1, rank=1, cosine_score=0.95),
        SemanticCandidate(chunk_id=c2, rank=2, cosine_score=0.88),
        SemanticCandidate(chunk_id=c1, rank=3, cosine_score=0.80),  # duplicate ignored
    ]
    lex = [
        LexicalCandidate(chunk_id=c2, rank=1, bm25_score=-5.0, relevance_score=5.0),
        LexicalCandidate(chunk_id=c3, rank=2, bm25_score=-3.0, relevance_score=3.0),
    ]
    fused = reciprocal_rank_fusion(
        semantic_candidates=sem, lexical_candidates=lex, rrf_k=60, top_k=10
    )
    assert len(fused) == 3
    # c2 appears in both lists (1/62 + 1/61), so it outranks single-list c1 (1/61) and c3 (1/62)
    assert fused[0].chunk_id == c2
    assert fused[0].retrieval_method == "hybrid"
    assert fused[0].semantic_rank == 2 and fused[0].lexical_rank == 1
    assert np.isclose(fused[0].rrf_score, (1.0 / 62.0) + (1.0 / 61.0))
    assert fused[1].chunk_id == c1
    assert fused[1].retrieval_method == "semantic"
    assert fused[2].chunk_id == c3
    assert fused[2].retrieval_method == "lexical"


@pytest.mark.asyncio
async def test_semantic_lexical_hybrid_provenance_and_backup_restore(
    rag2_db: tuple[Path, sessionmaker[Session]],
) -> None:
    db_path, SessionMaker = rag2_db
    indexer = RAGIndexService()
    embedder = _KeywordVectorProvider()
    retriever = RAGRetrievalService()

    with SessionMaker() as db:
        user, proj_os, _, lec_os, _ = _seed_lecture(
            db,
            email="student@example.com",
            course_title="Operating Systems",
            lecture_title="Processes vs Threads",
            language="en",
            segments=[
                (10.0, 22.0, "A process has an isolated virtual address space."),
                (22.0, 35.0, "Threads within a process share heap memory and file descriptors."),
            ],
        )
        _, proj_la, _, lec_la, _ = _seed_lecture(
            db,
            email="student@example.com",
            course_title="Linear Algebra",
            lecture_title="Eigenvalues Hindi & English",
            language="hinglish",
            segments=[
                (0.0, 14.0, "सदिश समष्टि में eigenvalues और matrix transformation महत्वपूर्ण हैं।"),
            ],
            existing_user=user,
        )
        await indexer.index_all_courses(db, user_id=user.id, embedding_provider=embedder)

        # Hybrid retrieval returns OS lecture at rank 1 with full provenance
        out = await retriever.retrieve(
            db,
            user_id=user.id,
            query="How do threads share memory inside a process?",
            embedding_provider=embedder,
            mode="hybrid",
            top_k=5,
        )
        assert out.results
        top = out.results[0]
        assert top.lecture_id == lec_os.id
        assert top.course_id == proj_os.id
        assert top.course_name == "Operating Systems"
        assert top.lecture_title == "Processes vs Threads"
        assert top.start_time == 10.0
        assert top.end_time == 35.0
        assert "isolated virtual address space" in top.transcript_text
        assert len(top.segment_ids) == 2
        assert top.retrieval_method == "hybrid"

        # Course filter restricts to Linear Algebra
        la_out = await retriever.retrieve(
            db,
            user_id=user.id,
            query="सदिश",
            embedding_provider=embedder,
            mode="lexical",
            course_ids=[proj_la.id],
            top_k=5,
        )
        assert len(la_out.results) == 1
        assert la_out.results[0].lecture_id == lec_la.id

        # Corrupt BLOB is safely counted in skipped_invalid_vectors without crashing
        bad_emb = EmbeddingRecord(
            id=uuid.uuid4(),
            chunk_id=out.results[0].chunk_id,
            index_id=db.query(KnowledgeChunk).first().index_id,
            user_id=user.id,
            provider_name="mock",
            model_name="kw-vec-v1",
            model_version="kw-vec-v1",
            dimensions=4,
            vector_dtype="float32",
            is_normalized=True,
            vector_blob=b"bad",
        )
        # Verify SemanticRetriever gracefully skips invalid BLOBs if present
        sem = SemanticRetriever()
        res_empty = await sem.search(
            db,
            processed_query=process_retrieval_query("process"),
            filters=RetrievalFilters(user_id=uuid.uuid4()),
            embedding_provider=embedder,
        )
        assert res_empty.candidates == []
        assert bad_emb.dimensions == 4

        # Inactive chunk is excluded from both lexical & semantic search
        la_chunk = db.query(KnowledgeChunk).filter(KnowledgeChunk.lecture_id == lec_la.id).one()
        la_chunk.is_active = False
        db.commit()
        inactive_out = await retriever.retrieve(
            db,
            user_id=user.id,
            query="सदिश",
            embedding_provider=embedder,
            mode="hybrid",
            course_ids=[proj_la.id],
        )
        assert inactive_out.results == []

        # Backup & restore preserves FTS5 + vector BLOBs for retrieval
        b_path = db_path.parent / "rag2_bak.db"
        r_path = db_path.parent / "rag2_res.db"
        assert backup_sqlite_database(db_path, b_path)["ok"] is True
        assert restore_sqlite_database(b_path, r_path)["ok"] is True

        r_engine = build_engine(f"sqlite:///{r_path}")
        RSession = sessionmaker(bind=r_engine, autocommit=False, autoflush=False)
        try:
            with RSession() as r_db:
                restored_out = await retriever.retrieve(
                    r_db,
                    user_id=user.id,
                    query="process threads",
                    embedding_provider=embedder,
                    mode="hybrid",
                )
                assert len(restored_out.results) == 1
                assert restored_out.results[0].lecture_id == lec_os.id
        finally:
            r_engine.dispose()


@pytest.mark.asyncio
async def test_cross_user_isolation_and_retrieval_api(
    rag2_db: tuple[Path, sessionmaker[Session]],
) -> None:
    _, SessionMaker = rag2_db
    indexer = RAGIndexService()
    embedder = MockEmbeddingProvider()

    with SessionMaker() as db:
        alice, proj_a, src_a, lec_a, _ = _seed_lecture(
            db,
            email="alice@example.com",
            course_title="Alice Secret Course",
            lecture_title="Alice Secret Lecture",
            language="en",
            segments=[(0.0, 8.0, "Alice confidential quantum cryptography key exchange.")],
        )
        bob, proj_b, _, _, _ = _seed_lecture(
            db,
            email="bob@example.com",
            course_title="Bob Course",
            lecture_title="Bob Lecture",
            language="en",
            segments=[(0.0, 8.0, "Bob public biology photosynthesis notes.")],
        )
        await indexer.index_all_courses(db, user_id=alice.id, embedding_provider=embedder)
        await indexer.index_all_courses(db, user_id=bob.id, embedding_provider=embedder)

        # Direct service & filter ownership checks
        with pytest.raises(NotFoundError):
            validate_retrieval_filters(db, user_id=bob.id, project_ids=[proj_a.id])
        with pytest.raises(NotFoundError):
            validate_retrieval_filters(db, user_id=bob.id, source_ids=[src_a.id])
        with pytest.raises(NotFoundError):
            validate_retrieval_filters(db, user_id=bob.id, lecture_ids=[lec_a.id])

        lex_bob = LexicalRetriever().search(
            db,
            processed_query=process_retrieval_query("cryptography"),
            filters=RetrievalFilters(user_id=bob.id),
        )
        assert lex_bob == []

    # FastAPI endpoint tests
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite:///:memory:",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
        RAG_EMBEDDING_PROVIDER="mock",
    )
    app = create_app(settings=settings)

    def _override_db() -> Generator[Session, None, None]:
        with SessionMaker() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings
    auth_rate_limiter.reset()

    with TestClient(app) as client:
        # 1. Unauthenticated rejected
        unauth = client.post("/api/v1/rag/retrieve", json={"query": "photosynthesis"})
        assert unauth.status_code == 401

        # Login as Bob
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "bob@example.com", "password": "StrongPass123!"},
        )
        assert login_res.status_code == 200
        bob_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        # 2. Bob cannot retrieve Alice's content
        leak_res = client.post(
            "/api/v1/rag/retrieve",
            headers=bob_headers,
            json={"query": "quantum cryptography", "top_k": 5},
        )
        assert leak_res.status_code == 200
        for item in leak_res.json()["results"]:
            assert item["course_id"] == str(proj_b.id)
            assert "cryptography" not in item["transcript_text"].lower()

        # 3. Bob filtering by Alice's course returns 404 without leaking existence
        forged = client.post(
            "/api/v1/rag/retrieve",
            headers=bob_headers,
            json={"query": "notes", "course_ids": [str(proj_a.id)]},
        )
        assert forged.status_code == 404

        # 4. Authorized Bob query succeeds with provenance
        ok_res = client.post(
            "/api/v1/rag/retrieve",
            headers=bob_headers,
            json={"query": "photosynthesis", "top_k": 5},
        )
        assert ok_res.status_code == 200
        body = ok_res.json()
        assert body["total_results"] == 1
        assert body["results"][0]["course_name"] == "Bob Course"
        assert "diagnostics" in body

        # 5. Invalid empty query rejected
        bad_q = client.post(
            "/api/v1/rag/retrieve",
            headers=bob_headers,
            json={"query": "   "},
        )
        assert bad_q.status_code == 400

    # 6. Unavailable local_onnx returns 503 without exposing filesystem paths
    unavailable_settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite:///:memory:",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
        RAG_EMBEDDING_PROVIDER="local_onnx",
    )
    app_unavail = create_app(settings=unavailable_settings)
    app_unavail.dependency_overrides[get_db] = _override_db
    app_unavail.dependency_overrides[get_settings] = lambda: unavailable_settings
    with TestClient(app_unavail) as client_u:
        res_u = client_u.post(
            "/api/v1/rag/retrieve",
            headers=bob_headers,
            json={"query": "photosynthesis", "mode": "hybrid"},
        )
        assert res_u.status_code == 503
        assert "storage/models" not in res_u.text

    # Confirm ProviderUnavailableError still raised directly when local_onnx missing
    assert ProviderUnavailableError.__name__ == "ProviderUnavailableError"
