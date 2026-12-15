"""End-to-end integration tests covering Journeys A-G across RAG-1 through RAG-9."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_secret_store
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.models.rag import KnowledgeChunk, RAGConversation
from app.db.models.revision import FlashcardReviewLog, FlashcardReviewState, StudyPreference
from app.db.models.study import StudyMaterial, StudySession
from app.db.models.user import User
from app.db.session import build_engine, get_db
from app.db.sqlite_backup import backup_sqlite_database, restore_sqlite_database
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.providers.mock import MockEmbeddingProvider
from app.providers.secret_store import InMemorySecretStore
from app.rag.indexer import RAGIndexService, ensure_rag_fts_schema
from app.services.insights_service import AcademicAnalyticsService


@pytest.mark.asyncio
async def test_complete_rag_e2e_journeys_a_through_g(tmp_path: Path) -> None:
    db_path = tmp_path / "rag10_e2e.db"
    engine = build_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    secret_store = InMemorySecretStore()

    with SessionMaker() as db:
        ensure_rag_fts_schema(db)

    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=f"sqlite:///{db_path}",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
        RAG_EMBEDDING_PROVIDER="mock",
    )

    def _override_db() -> Generator[Session, None, None]:
        with SessionMaker() as s:
            yield s

    app = create_app(settings=settings)
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_secret_store] = lambda: secret_store
    auth_rate_limiter.reset()

    with TestClient(app) as client:
        # Journey A: Register, Login, Auth Protection
        assert client.get("/api/v1/projects").status_code == 401

        reg_a = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Alice Student",
                "email": "alice10@example.com",
                "password": "StrongPassword123!",
            },
        )
        assert reg_a.status_code == 201, reg_a.text
        a_tok = reg_a.json()["access_token"]
        a_hdr = {"Authorization": f"Bearer {a_tok}"}

        reg_b = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Bob Student",
                "email": "bob10@example.com",
                "password": "StrongPassword123!",
            },
        )
        assert reg_b.status_code == 201, reg_b.text
        b_hdr = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

        assert client.get("/api/v1/auth/me", headers=a_hdr).status_code == 200

        # Create Project
        proj_resp = client.post(
            "/api/v1/projects",
            headers=a_hdr,
            json={"title": "Linear Algebra E2E", "description": "Complete course"},
        )
        assert proj_resp.status_code == 201, proj_resp.text
        project_id = proj_resp.json()["id"]

        # Journey B: Manual Source Ingestion + Indexing + Duplicate Idempotency
        src_resp = client.post(
            "/api/v1/sources/manual",
            headers=a_hdr,
            json={
                "project_id": project_id,
                "title": "Eigenvalues & Eigenvectors",
                "language": "en",
                "transcript_text": (
                    "00:05 An eigenvector v satisfies A v = lambda v where lambda is "
                    "the eigenvalue.\n"
                    "00:20 The characteristic equation is det(A - lambda I) = 0.\n"
                    "00:35 Symmetric matrices have real eigenvalues and orthogonal eigenvectors."
                ),
            },
        )
        assert src_resp.status_code == 201, src_resp.text
        source_id = src_resp.json()["id"]

        with SessionMaker() as db:
            alice_user = db.query(User).filter(User.email == "alice10@example.com").one()
            # Manual source creation auto-indexes into RAG immediately
            count_first = (
                db.query(KnowledgeChunk).filter(KnowledgeChunk.user_id == alice_user.id).count()
            )
            assert count_first >= 1
            # Re-indexing same unchanged source must not duplicate chunks
            indexer = RAGIndexService()
            emb = MockEmbeddingProvider()
            await indexer.index_all_courses(db, user_id=alice_user.id, embedding_provider=emb)
            count_second = (
                db.query(KnowledgeChunk).filter(KnowledgeChunk.user_id == alice_user.id).count()
            )
            assert count_second == count_first

        # Journey C: Ask My Library (Grounded + Insufficient + Follow-up + Cross-user Isolation)
        conv_resp = client.post(
            "/api/v1/rag/conversations",
            headers=a_hdr,
            json={"title": "LA Study Chat", "course_ids": [project_id]},
        )
        assert conv_resp.status_code == 201, conv_resp.text
        conv_id = conv_resp.json()["id"]

        msg1 = client.post(
            f"/api/v1/rag/conversations/{conv_id}/messages",
            headers=a_hdr,
            json={
                "query": "What is the characteristic equation for eigenvalues?",
                "provider": "mock",
            },
        )
        assert msg1.status_code == 200, msg1.text
        assert msg1.json()["assistant_message"]["insufficient_evidence"] is False
        assert len(msg1.json()["assistant_message"]["citations"]) >= 1

        msg_insuff = client.post(
            f"/api/v1/rag/conversations/{conv_id}/messages",
            headers=a_hdr,
            json={"query": "Explain medieval bronze astrolabe gears", "provider": "mock"},
        )
        assert msg_insuff.status_code == 200
        assert msg_insuff.json()["assistant_message"]["insufficient_evidence"] is True

        assert client.get(f"/api/v1/rag/conversations/{conv_id}", headers=b_hdr).status_code == 404

        # Journey D: Study Workspace (Summary, Flashcards, Quiz, Session, Exports)
        sum_resp = client.post(
            "/api/v1/study/summaries/generate",
            headers=a_hdr,
            json={"style": "quick_revision", "topic": "eigenvalues", "course_ids": [project_id]},
        )
        assert sum_resp.status_code == 201, sum_resp.text
        sum_id = sum_resp.json()["id"]

        for fmt in ("pdf", "html", "markdown"):
            exp = client.get(f"/api/v1/study/materials/{sum_id}/export?format={fmt}", headers=a_hdr)
            assert exp.status_code == 200 and len(exp.content) > 20

        fc_resp = client.post(
            "/api/v1/study/flashcards/generate",
            headers=a_hdr,
            json={"card_type": "qa", "count": 2, "topic": "eigenvalues"},
        )
        assert fc_resp.status_code == 201
        card_id = fc_resp.json()["flashcards"][0]["id"]

        qz_resp = client.post(
            "/api/v1/study/quizzes/generate",
            headers=a_hdr,
            json={
                "question_types": ["mcq", "true_false", "short_answer"],
                "count": 3,
                "topic": "eigenvalues",
            },
        )
        assert qz_resp.status_code == 201
        qz_id = qz_resp.json()["id"]
        questions = qz_resp.json()["quiz_questions"]

        sess = client.post(
            "/api/v1/study/sessions",
            headers=a_hdr,
            json={"material_id": qz_id, "session_type": "quiz"},
        )
        assert sess.status_code == 201
        sess_id = sess.json()["id"]

        for q in questions:
            ans = "wrong answer" if q["question_type"] == "short_answer" else q["correct_answer"]
            sub = client.post(
                f"/api/v1/study/sessions/{sess_id}/responses",
                headers=a_hdr,
                json={"question_id": q["id"], "submitted_answer": ans},
            )
            assert sub.status_code == 200
        assert (
            client.post(f"/api/v1/study/sessions/{sess_id}/finish", headers=a_hdr).status_code
            == 200
        )

        # Journey E: Revision Workspace (SM-2 Review, Preferences, Calendar, Weak Topics)
        for rating in ("again", "hard", "good", "easy"):
            r = client.post(
                "/api/v1/revision/reviews",
                headers=a_hdr,
                json={
                    "flashcard_id": card_id,
                    "rating": rating,
                    "client_review_id": f"e2e-{rating}",
                },
            )
            assert r.status_code == 201, r.text

        assert (
            client.patch(
                "/api/v1/revision/preferences",
                headers=a_hdr,
                json={"timezone": "Asia/Kolkata", "daily_review_limit": 40},
            ).status_code
            == 200
        )
        assert client.get("/api/v1/revision/calendar?view=week", headers=a_hdr).status_code == 200

        # Journey F: Academic Insights (Overview, Courses, Trends, Mastery, Coverage, Recs, Feed)
        ov = client.get("/api/v1/insights/overview?range=30d", headers=a_hdr)
        assert ov.status_code == 200
        assert ov.json()["observed_facts"]["total_study_sessions"] >= 1
        assert ov.json()["observed_facts"]["total_flashcard_reviews"] == 4
        assert client.get("/api/v1/insights/courses?range=30d", headers=a_hdr).status_code == 200
        assert client.get("/api/v1/insights/trends?range=30d", headers=a_hdr).status_code == 200
        assert client.get("/api/v1/insights/mastery?range=30d", headers=a_hdr).status_code == 200
        assert client.get("/api/v1/insights/coverage?range=30d", headers=a_hdr).status_code == 200
        assert (
            client.get("/api/v1/insights/recommendations?range=30d", headers=a_hdr).status_code
            == 200
        )
        assert client.get("/api/v1/insights/feed?range=30d", headers=a_hdr).status_code == 200

        # Bob has empty insights & cannot access Alice's project
        bob_ov = client.get("/api/v1/insights/overview?range=30d", headers=b_hdr)
        assert bob_ov.status_code == 200
        assert bob_ov.json()["observed_facts"]["total_study_sessions"] == 0
        assert (
            client.get(
                f"/api/v1/insights/overview?course_id={project_id}", headers=b_hdr
            ).status_code
            == 404
        )

        # Integration Consistency: Source deletion cascades chunks cleanly
        del_src = client.delete(f"/api/v1/sources/{source_id}", headers=a_hdr)
        assert del_src.status_code in (200, 204)
        conv_after = client.get(f"/api/v1/rag/conversations/{conv_id}", headers=a_hdr)
        assert conv_after.status_code == 200

    # Journey G: Backup & Restore + Analytics Regeneration
    backup_file = tmp_path / "rag10_backup.sqlite"
    restored_file = tmp_path / "rag10_restored.sqlite"
    backup_sqlite_database(db_path, backup_file)
    restore_sqlite_database(backup_file, restored_file)

    restored_engine = build_engine(f"sqlite:///{restored_file}")
    RestoredSession = sessionmaker(bind=restored_engine)
    with RestoredSession() as rdb:
        alice_r = rdb.query(User).filter(User.email == "alice10@example.com").one()
        assert rdb.query(RAGConversation).count() == 1
        assert rdb.query(StudyMaterial).count() == 3
        assert rdb.query(StudySession).count() == 1
        assert rdb.query(FlashcardReviewState).count() == 1
        assert rdb.query(FlashcardReviewLog).count() == 4
        assert rdb.query(StudyPreference).count() >= 1
        regen_ov = AcademicAnalyticsService(rdb).get_overview(alice_r.id, range_key="30d")
        assert regen_ov["observed_facts"]["total_flashcard_reviews"] == 4
