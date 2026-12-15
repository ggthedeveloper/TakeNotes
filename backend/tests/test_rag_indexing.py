"""Comprehensive tests for Phase RAG-1 chunking, embeddings, FTS5, BLOBs, and index lifecycle."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import Generator
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.lecture import Lecture
from app.db.models.project import Project
from app.db.models.rag import EmbeddingRecord, KnowledgeChunk, RetrievalIndex
from app.db.models.source import Source
from app.db.models.transcript import Transcript, TranscriptSegment
from app.db.models.user import User
from app.db.session import build_engine
from app.db.sqlite_backup import backup_sqlite_database, restore_sqlite_database
from app.providers.contracts import EmbeddingRequest
from app.providers.embedding_local import (
    DEFAULT_E5_DIMENSIONS,
    DEFAULT_E5_MODEL,
    MultilingualE5EmbeddingProvider,
    format_e5_input,
)
from app.providers.exceptions import ProviderUnavailableError
from app.providers.mock import MockEmbeddingProvider
from app.providers.registry import ProviderRegistry
from app.rag.chunking import RAGChunkingConfig, build_rag_chunks, count_rag_tokens
from app.rag.indexer import RAGIndexService, ensure_rag_fts_schema
from app.rag.vector_codec import deserialize_float32_vector, serialize_float32_vector


@pytest.fixture
def rag_file_db(tmp_path: Path) -> Generator[tuple[Path, sessionmaker[Session]], None, None]:
    """Isolated temporary file-backed SQLite DB with WAL + foreign_keys=ON."""
    db_path = tmp_path / "rag1_test.db"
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


def _create_user_course_lecture(
    db: Session,
    *,
    email: str,
    project_title: str,
    lecture_title: str,
    language: str,
    segments_data: list[tuple[float, float, str]],
) -> tuple[User, Project, Source, Lecture, Transcript]:
    user = User(
        id=uuid.uuid4(),
        name=email.split("@")[0],
        email=email,
        hashed_password=hash_password("StrongPass123!"),
        is_active=True,
    )
    db.add(user)
    db.flush()

    project = Project(
        id=uuid.uuid4(),
        user_id=user.id,
        title=project_title,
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
        title=f"{project_title} Source",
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
        full_text=" ".join(text_val for _, _, text_val in segments_data),
        status="completed",
    )
    db.add(transcript)
    db.flush()

    for idx, (start_t, end_t, seg_text) in enumerate(segments_data, start=1):
        db.add(
            TranscriptSegment(
                id=uuid.uuid4(),
                transcript_id=transcript.id,
                sequence_number=idx,
                start_time=start_t,
                end_time=end_t,
                text=seg_text,
            )
        )
    db.commit()
    db.refresh(transcript)
    return user, project, source, lecture, transcript


def test_chunking_multilingual_math_timestamps_and_no_truncation(
    rag_file_db: tuple[Path, sessionmaker[Session]],
) -> None:
    _, SessionMaker = rag_file_db
    with SessionMaker() as db:
        long_math_seg = (
            "Consider the characteristic polynomial $\\det(A - \\lambda I) = 0$ where "
            + " ".join(f"term_{i}" for i in range(95))
            + " and therefore $$A v = \\lambda v$$ holds for every eigenvector."
        )
        _, _, _, lecture, transcript = _create_user_course_lecture(
            db,
            email="student1@example.com",
            project_title="Linear Algebra",
            lecture_title="Eigenvalues & Hindi",
            language="hinglish",
            segments_data=[
                (0.0, 12.5, "Aaj hum eigenvalues aur eigenvectors samjhenge."),
                (12.5, 30.0, "रैखिक रूपांतरण में मैट्रिक्स का अभिलाक्षणिक समीकरण बहुत महत्वपूर्ण है।"),
                (30.0, 75.0, long_math_seg),
            ],
        )

        cfg = RAGChunkingConfig(
            version="rag_chunk_v1",
            max_chunk_tokens=90,
            overlap_tokens=20,
            hard_max_tokens=160,
        )
        chunks = build_rag_chunks(lecture_id=str(lecture.id), transcript=transcript, config=cfg)

        assert len(chunks) >= 2
        assert all(c.chunking_config_version == "rag_chunk_v1" for c in chunks)
        assert all(c.token_count <= cfg.hard_max_tokens for c in chunks)
        assert chunks[0].start_time == 0.0
        assert chunks[-1].end_time == 75.0

        # No silent truncation: every term and both math blocks survive in chunk text
        combined = " ".join(c.chunk_text for c in chunks)
        assert "$\\det(A - \\lambda I) = 0$" in combined
        assert "$$A v = \\lambda v$$" in combined
        assert "रैखिक रूपांतरण" in combined
        assert "term_94" in combined
        assert all(len(c.segment_ids) >= 1 for c in chunks)
        assert all(c.end_char_offset > c.start_char_offset for c in chunks)
        assert count_rag_tokens("रैखिक रूपांतरण") > count_rag_tokens("abc")


@pytest.mark.asyncio
async def test_mock_and_local_e5_embedding_providers_and_blob_codec() -> None:
    mock = MockEmbeddingProvider()
    resp1 = await mock.embed(EmbeddingRequest(texts=["eigenvalues"], input_type="passage"))
    resp2 = await mock.embed(EmbeddingRequest(texts=["eigenvalues"], input_type="passage"))
    assert resp1.dimensions == 8
    assert resp1.normalized is True
    assert resp1.embeddings == resp2.embeddings
    assert np.isclose(np.linalg.norm(resp1.embeddings[0]), 1.0, atol=1e-4)

    # Local E5 provider is lazy-loaded, never auto-downloads when missing
    missing = MultilingualE5EmbeddingProvider(cache_dir=Path("/tmp/nonexistent_rag_e5_cache_dir"))
    assert missing.is_loaded is False
    with pytest.raises(ProviderUnavailableError, match="setup_rag_embeddings.py"):
        await missing.embed(EmbeddingRequest(texts=["test"], input_type="query"))

    # Prefix formatting avoids double-prefixing
    assert format_e5_input("hello", input_type="passage") == "passage: hello"
    assert format_e5_input("passage: hello", input_type="passage") == "passage: hello"
    assert format_e5_input("hello", input_type="query") == "query: hello"

    # Simulated ONNX backend tests batching, 384 dims, L2 normalization, and release()
    seen_batches: list[list[str]] = []

    def fake_onnx_encoder(batch: list[str]) -> np.ndarray:
        seen_batches.append(batch)
        out = np.ones((len(batch), DEFAULT_E5_DIMENSIONS), dtype=np.float32)
        for idx in range(len(batch)):
            out[idx, 0] = float(idx + 2)
        return out

    e5 = MultilingualE5EmbeddingProvider(batch_size=2, encoder_fn=fake_onnx_encoder)
    e5_resp = await e5.embed(
        EmbeddingRequest(
            texts=["chunk one", "chunk two", "chunk three"],
            model=DEFAULT_E5_MODEL,
            input_type="passage",
        )
    )
    assert len(seen_batches) == 2
    assert all(item.startswith("passage: ") for batch in seen_batches for item in batch)
    assert e5_resp.dimensions == DEFAULT_E5_DIMENSIONS
    assert e5_resp.normalized is True
    for vec in e5_resp.embeddings:
        assert np.isclose(np.linalg.norm(vec), 1.0, atol=1e-5)

    blob = serialize_float32_vector(
        e5_resp.embeddings[0], expected_dimensions=DEFAULT_E5_DIMENSIONS
    )
    assert len(blob) == DEFAULT_E5_DIMENSIONS * 4
    roundtrip = deserialize_float32_vector(blob, expected_dimensions=DEFAULT_E5_DIMENSIONS)
    assert np.allclose(roundtrip, np.array(e5_resp.embeddings[0], dtype=np.float32), atol=1e-6)

    with pytest.raises(ValueError, match="dimension mismatch"):
        deserialize_float32_vector(blob, expected_dimensions=8)
    with pytest.raises(ValueError, match="NaN or Inf"):
        serialize_float32_vector([1.0, float("nan")])

    e5.release()

    # ProviderRegistry resolves local_onnx without API keys
    registry = ProviderRegistry(Settings(APP_ENV="test"))
    resolved = registry.get_embedding("local_onnx")
    assert resolved.provider_name == "local_onnx"


@pytest.mark.asyncio
async def test_index_lifecycle_idempotency_fts5_deletion_and_rollback(
    rag_file_db: tuple[Path, sessionmaker[Session]],
) -> None:
    db_path, SessionMaker = rag_file_db
    service = RAGIndexService(embed_batch_size=2)
    embedder = MockEmbeddingProvider()

    with SessionMaker() as db:
        user, project, _, lecture, transcript = _create_user_course_lecture(
            db,
            email="ada@example.com",
            project_title="Course A",
            lecture_title="Lecture 1",
            language="hi",
            segments_data=[
                (0.0, 5.0, "सदिश समष्टि और रैखिक स्वतंत्रता की परिभाषा।"),
                (5.0, 12.0, "Basis and dimension theorem for finite spaces."),
            ],
        )

        # 1. Initial index
        res1 = await service.index_lecture(
            db, user_id=user.id, lecture_id=lecture.id, embedding_provider=embedder
        )
        assert res1.skipped_unchanged is False
        assert res1.chunk_count >= 1

        # 2. Idempotent second run skips unchanged transcript
        res2 = await service.index_lecture(
            db, user_id=user.id, lecture_id=lecture.id, embedding_provider=embedder
        )
        assert res2.skipped_unchanged is True
        assert db.scalar(select(func.count(KnowledgeChunk.id))) == res1.chunk_count
        assert db.scalar(select(func.count(EmbeddingRecord.id))) == res1.chunk_count

        # 3. Verify FTS5 preserves Hindi matras (remove_diacritics 0) & English tokens
        hi_hits = db.execute(
            text(
                "SELECT chunk_id FROM knowledge_chunks_fts "
                "WHERE user_id = :uid AND knowledge_chunks_fts MATCH 'सदिश'"
            ),
            {"uid": user.id.hex},
        ).all()
        assert len(hi_hits) >= 1
        en_hits = db.execute(
            text(
                "SELECT chunk_id FROM knowledge_chunks_fts "
                "WHERE user_id = :uid AND knowledge_chunks_fts MATCH 'dimension'"
            ),
            {"uid": user.id.hex},
        ).all()
        assert len(en_hits) >= 1

        # 4. Stale detection after transcript edit
        seg = transcript.segments[0]
        seg.text = "अभिलाक्षणिक मान और सदिश की नई परिभाषा।"
        db.commit()
        stale_report = service.detect_stale_lectures(
            db,
            user_id=user.id,
            embedding_provider_name=embedder.provider_name,
            embedding_model=embedder.default_model,
        )
        assert stale_report.is_stale is True
        assert lecture.id in stale_report.stale_lecture_ids

        # Re-index replaces stale chunks cleanly
        res3 = await service.index_lecture(
            db, user_id=user.id, lecture_id=lecture.id, embedding_provider=embedder
        )
        assert res3.skipped_unchanged is False
        old_hits = db.execute(
            text(
                "SELECT chunk_id FROM knowledge_chunks_fts "
                "WHERE user_id = :uid AND knowledge_chunks_fts MATCH 'स्वतंत्रता'"
            ),
            {"uid": user.id.hex},
        ).all()
        assert old_hits == []

        # 5. Interrupted / failed embedding rolls back cleanly without partial chunks
        class FailingEmbedder(MockEmbeddingProvider):
            async def embed(self, request: EmbeddingRequest):
                raise RuntimeError("Simulated interruption")

        with pytest.raises(RuntimeError, match="Simulated interruption"):
            await service.index_lecture(
                db,
                user_id=user.id,
                lecture_id=lecture.id,
                embedding_provider=FailingEmbedder(),
                force_rebuild=True,
            )
        idx_row = db.get(RetrievalIndex, res3.index_id)
        assert idx_row is not None
        assert idx_row.status == "failed"
        assert db.scalar(select(func.count(KnowledgeChunk.id))) == res3.chunk_count

        # 6. Rebuild user index increments index_version and restores ready status
        rebuild_res = await service.rebuild_user_index(
            db, user_id=user.id, embedding_provider=embedder
        )
        assert rebuild_res.indexed_lectures == 1
        db.refresh(idx_row)
        assert idx_row.status == "ready"
        assert idx_row.index_version == 2

        # 7. Backup and restore preserves chunks, BLOBs, and FTS5
        backup_path = db_path.parent / "rag_backup.db"
        restored_path = db_path.parent / "rag_restored.db"
        backup_res = backup_sqlite_database(db_path, backup_path)
        assert backup_res["ok"] is True
        restore_res = restore_sqlite_database(backup_path, restored_path)
        assert restore_res["ok"] is True

        restored_engine = build_engine(f"sqlite:///{restored_path}")
        try:
            with restored_engine.connect() as conn:
                fts_count = conn.execute(
                    text("SELECT COUNT(*) FROM knowledge_chunks_fts")
                ).scalar_one()
                assert fts_count == rebuild_res.total_active_chunks
        finally:
            restored_engine.dispose()

        # 8. SQL ON DELETE CASCADE + FTS5 trigger cleanup on Project deletion
        db.delete(project)
        db.commit()
        assert db.scalar(select(func.count(KnowledgeChunk.id))) == 0
        assert db.scalar(select(func.count(EmbeddingRecord.id))) == 0
        assert db.execute(text("SELECT COUNT(*) FROM knowledge_chunks_fts")).scalar_one() == 0


@pytest.mark.asyncio
async def test_cross_user_isolation_and_concurrent_indexing(
    rag_file_db: tuple[Path, sessionmaker[Session]],
) -> None:
    _, SessionMaker = rag_file_db
    service = RAGIndexService()
    embedder = MockEmbeddingProvider()

    with SessionMaker() as db:
        user_a, proj_a, _, lec_a, _ = _create_user_course_lecture(
            db,
            email="alice@example.com",
            project_title="Alice Course",
            lecture_title="Alice Lecture",
            language="en",
            segments_data=[(0.0, 5.0, "Alice confidential linear algebra notes.")],
        )
        user_b, proj_b, _, lec_b, _ = _create_user_course_lecture(
            db,
            email="bob@example.com",
            project_title="Bob Course",
            lecture_title="Bob Lecture",
            language="en",
            segments_data=[(0.0, 5.0, "Bob quantum mechanics notes.")],
        )

        # User B cannot index or delete User A's lecture or course
        with pytest.raises(NotFoundError):
            await service.index_lecture(
                db, user_id=user_b.id, lecture_id=lec_a.id, embedding_provider=embedder
            )
        with pytest.raises(NotFoundError):
            await service.index_course(
                db, user_id=user_b.id, project_id=proj_a.id, embedding_provider=embedder
            )
        with pytest.raises(NotFoundError):
            service.delete_lecture_index(db, user_id=user_b.id, lecture_id=lec_a.id)
        with pytest.raises(NotFoundError):
            service.delete_course_index(db, user_id=user_b.id, project_id=proj_a.id)

        # index_all_courses for User B only indexes User B's lectures
        bob_batch = await service.index_all_courses(
            db, user_id=user_b.id, embedding_provider=embedder
        )
        assert bob_batch.indexed_lectures == 1
        bob_chunks = list(
            db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.user_id == user_b.id))
        )
        assert len(bob_chunks) >= 1
        assert all(c.lecture_id == lec_b.id for c in bob_chunks)
        assert db.scalar(
            select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.user_id == user_a.id)
        ) == 0

        # Concurrent indexing of the same lecture must not create duplicates
        def run_in_thread() -> None:
            with SessionMaker() as thread_db:
                asyncio.run(
                    service.index_lecture(
                        thread_db,
                        user_id=user_a.id,
                        lecture_id=lec_a.id,
                        embedding_provider=embedder,
                    )
                )

        await asyncio.gather(
            asyncio.to_thread(run_in_thread),
            asyncio.to_thread(run_in_thread),
        )
        alice_chunks = list(
            db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.user_id == user_a.id))
        )
        assert len(alice_chunks) == 1
        # Verify segment_ids_json is valid JSON pointing to original segment
        seg_ids = json.loads(alice_chunks[0].segment_ids_json)
        assert len(seg_ids) == 1
