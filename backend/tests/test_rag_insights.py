"""Tests for Phase RAG-9 academic analytics, mastery, coverage, recommendations & security."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_secret_store
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.lecture import Lecture
from app.db.models.project import Project
from app.db.models.revision import FlashcardReviewLog, FlashcardReviewState
from app.db.models.source import Source
from app.db.models.study import (
    StudyFlashcard,
    StudyMaterial,
    StudyQuizQuestion,
    StudySession,
    StudySessionResponse,
)
from app.db.models.user import User
from app.db.session import build_engine, get_db
from app.db.sqlite_backup import backup_sqlite_database, restore_sqlite_database
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.providers.secret_store import InMemorySecretStore
from app.rag.analytics import (
    LearningRecommendationEngine,
    TopicActivityRecord,
    TopicMasteryAnalyzer,
)
from app.services.insights_service import AcademicAnalyticsService


def test_topic_mastery_thresholds_and_recommendation_dedup() -> None:
    now = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
    analyzer = TopicMasteryAnalyzer()

    # 1. Single correct answer must remain insufficient_evidence (never mastered)
    single = analyzer.assess(
        [
            TopicActivityRecord(
                topic="Eigenvalues",
                course_id="c1",
                course_name="Linear Algebra",
                source_kind="quiz",
                is_objective=True,
                is_correct=True,
                is_skipped=False,
                score=1.0,
                session_id="s1",
                observed_at=now,
            )
        ],
        min_observations=4,
    )
    assert single[0].mastery_level == "insufficient_evidence"

    # 2. Strong evidence requires >= 6 observations, >= 2 sessions, >= 88% weighted score
    strong_recs = [
        TopicActivityRecord(
            topic="Spectral Theorem",
            course_id="c1",
            course_name="Linear Algebra",
            source_kind="quiz",
            is_objective=True,
            is_correct=True,
            is_skipped=False,
            score=1.0,
            session_id="s1" if i < 3 else "s2",
            observed_at=now - timedelta(days=6 - i),
        )
        for i in range(6)
    ]
    strong = analyzer.assess(strong_recs, min_observations=4)
    assert strong[0].mastery_level == "strong_evidence"
    assert strong[0].objective_accuracy_percent == 100.0

    # 3. Recommendation deduplication and daily-limit respect
    rec_engine = LearningRecommendationEngine()
    recs_at_limit = rec_engine.recommend(
        assessments=single,
        course_coverages=[],
        due_flashcards_count=5,
        overdue_flashcards_count=2,
        reviews_completed_today=50,
        daily_review_limit=50,
    )
    assert all(r.category != "due_flashcards" for r in recs_at_limit)


def _seed_analytics_user(
    db: Session, *, email: str, with_activity: bool
) -> tuple[User, uuid.UUID, uuid.UUID]:
    user = User(
        id=uuid.uuid4(),
        name=email.split("@")[0],
        email=email,
        hashed_password=hash_password("StrongPass123!"),
        is_active=True,
    )
    db.add(user)
    db.flush()

    c1 = Project(id=uuid.uuid4(), user_id=user.id, title="Linear Algebra", status="ready")
    c2 = Project(id=uuid.uuid4(), user_id=user.id, title="Thermodynamics", status="ready")
    db.add_all([c1, c2])
    db.flush()

    s1 = Source(
        id=uuid.uuid4(),
        user_id=user.id,
        project_id=c1.id,
        source_type="manual",
        source_url=f"manual://{uuid.uuid4()}",
        original_url=f"manual://{uuid.uuid4()}",
        title="Linear Algebra",
        total_videos=1,
    )
    s2 = Source(
        id=uuid.uuid4(),
        user_id=user.id,
        project_id=c2.id,
        source_type="manual",
        source_url=f"manual://{uuid.uuid4()}",
        original_url=f"manual://{uuid.uuid4()}",
        title="Thermodynamics",
        total_videos=1,
    )
    db.add_all([s1, s2])
    db.flush()

    l1 = Lecture(
        id=uuid.uuid4(),
        source_id=s1.id,
        youtube_video_id=f"i9a{uuid.uuid4().hex[:8]}",
        title="Eigenvalues Lecture",
        original_url=f"manual://{uuid.uuid4()}",
        playlist_position=1,
        processing_status="completed",
    )
    l2 = Lecture(
        id=uuid.uuid4(),
        source_id=s2.id,
        youtube_video_id=f"i9b{uuid.uuid4().hex[:8]}",
        title="Carnot Cycle Lecture",
        original_url=f"manual://{uuid.uuid4()}",
        playlist_position=1,
        processing_status="completed",
    )
    db.add_all([l1, l2])
    db.flush()

    # Generated summary with ZERO interaction -> must NOT count as completed activity
    gen_mat = StudyMaterial(
        id=uuid.uuid4(),
        user_id=user.id,
        title="Unused Summary",
        material_type="summary",
        topic="Carnot Cycle",
        course_ids_json=f'["{c2.id}"]',
        language="en",
    )
    db.add(gen_mat)

    if with_activity:
        now = datetime.now(UTC)
        qz = StudyMaterial(
            id=uuid.uuid4(),
            user_id=user.id,
            title="LA Quiz",
            material_type="quiz",
            topic="Eigenvalues",
            course_ids_json=f'["{c1.id}"]',
            language="en",
        )
        db.add(qz)
        db.flush()

        for s_idx in range(2):
            sess = StudySession(
                id=uuid.uuid4(),
                user_id=user.id,
                material_id=qz.id,
                session_type="quiz",
                status="completed",
                started_at=now - timedelta(days=10 if s_idx == 0 else 1),
                ended_at=now - timedelta(days=10 if s_idx == 0 else 1),
                attempted_count=3,
                correct_count=1 if s_idx == 0 else 3,
                incorrect_count=2 if s_idx == 0 else 0,
                skipped_count=0,
                score_percent=33.3 if s_idx == 0 else 100.0,
            )
            db.add(sess)
            db.flush()

            for q_idx in range(3):
                q = StudyQuizQuestion(
                    id=uuid.uuid4(),
                    material_id=qz.id,
                    user_id=user.id,
                    question_type="mcq",
                    question_text=f"Q {s_idx}-{q_idx}",
                    options_json='[{"id":"A","text":"Yes"}]',
                    correct_answer_json='"A"',
                    topic="Eigenvalues",
                    citations_json=f'[{{"course_id":"{c1.id}","course_name":"Linear Algebra"}}]',
                    sequence_number=s_idx * 3 + q_idx + 1,
                )
                db.add(q)
                db.flush()
                ok = bool(s_idx == 1 or q_idx == 0)
                db.add(
                    StudySessionResponse(
                        id=uuid.uuid4(),
                        session_id=sess.id,
                        question_id=q.id,
                        user_id=user.id,
                        submitted_answer_json='"A"' if ok else '"B"',
                        is_correct=ok,
                        is_skipped=False,
                        score=1.0 if ok else 0.0,
                        feedback_text="OK" if ok else "No",
                        created_at=now - timedelta(days=10 if s_idx == 0 else 1),
                    )
                )

        # Add 1 due flashcard
        fc_mat = StudyMaterial(
            id=uuid.uuid4(),
            user_id=user.id,
            title="LA Deck",
            material_type="flashcards",
            topic="Eigenvalues",
            language="en",
        )
        db.add(fc_mat)
        db.flush()
        card = StudyFlashcard(
            id=uuid.uuid4(),
            material_id=fc_mat.id,
            user_id=user.id,
            card_type="qa",
            prompt="What is lambda?",
            answer="Eigenvalue",
            topic="Eigenvalues",
            course_name="Linear Algebra",
            sequence_number=1,
        )
        db.add(card)
        db.flush()
        db.add(
            FlashcardReviewState(
                user_id=user.id,
                flashcard_id=card.id,
                learning_state="review",
                review_count=1,
                consecutive_correct=1,
                ease_factor=2.5,
                interval_days=1.0,
                last_reviewed_at=now - timedelta(days=2),
                next_review_at=now - timedelta(days=1),
            )
        )
        db.add(
            FlashcardReviewLog(
                user_id=user.id,
                flashcard_id=card.id,
                rating="good",
                previous_state="new",
                new_state="learning",
                previous_interval_days=0.0,
                new_interval_days=1.0,
                previous_ease_factor=2.5,
                new_ease_factor=2.5,
                reviewed_at=now - timedelta(days=2),
            )
        )

    db.commit()
    return user, c1.id, c2.id


def test_insights_api_empty_history_isolation_and_backup(tmp_path: Path) -> None:
    db_path = tmp_path / "rag9_test.db"
    engine = build_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    secret_store = InMemorySecretStore()

    with SessionMaker() as db:
        alice, alice_c1, _ = _seed_analytics_user(
            db, email="alice9@example.com", with_activity=True
        )
        bob, _, _ = _seed_analytics_user(db, email="bob9@example.com", with_activity=False)

    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=f"sqlite:///{db_path}",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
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
        # 1. Unauthenticated rejected
        assert client.get("/api/v1/insights/overview").status_code == 401

        a_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "alice9@example.com", "password": "StrongPass123!"},
        ).json()["access_token"]
        b_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "bob9@example.com", "password": "StrongPass123!"},
        ).json()["access_token"]
        a_hdr = {"Authorization": f"Bearer {a_tok}"}
        b_hdr = {"Authorization": f"Bearer {b_tok}"}

        # 2. Alice overview distinguishes observed facts vs derived metrics
        ov = client.get("/api/v1/insights/overview?range=30d", headers=a_hdr)
        assert ov.status_code == 200, ov.text
        ov_data = ov.json()
        assert ov_data["observed_facts"]["total_courses"] == 2
        assert ov_data["observed_facts"]["courses_with_activity"] == 1
        assert ov_data["observed_facts"]["total_study_sessions"] == 2
        assert ov_data["observed_facts"]["total_quiz_questions_answered"] == 6
        assert ov_data["derived_metrics"]["objective_quiz_accuracy_percent"] == 66.7

        # 3. Course analytics & trends
        courses = client.get("/api/v1/insights/courses?range=30d", headers=a_hdr)
        assert courses.status_code == 200
        assert len(courses.json()["items"]) == 2

        trends = client.get("/api/v1/insights/trends?range=30d", headers=a_hdr)
        assert trends.status_code == 200
        assert len(trends.json()["points"]) >= 2

        # 4. Mastery & Coverage
        mast = client.get("/api/v1/insights/mastery?range=30d", headers=a_hdr)
        assert mast.status_code == 200
        assert mast.json()["items"][0]["topic"] == "Eigenvalues"
        assert mast.json()["items"][0]["mastery_level"] == "developing"

        cov = client.get("/api/v1/insights/coverage?range=30d", headers=a_hdr)
        assert cov.status_code == 200
        thermo = next(c for c in cov.json()["courses"] if c["course_name"] == "Thermodynamics")
        assert thermo["coverage_status"] == "no_activity"

        # 5. Recommendations & Insights feed
        recs = client.get("/api/v1/insights/recommendations?range=30d", headers=a_hdr)
        assert recs.status_code == 200
        assert len(recs.json()["items"]) >= 1

        feed = client.get("/api/v1/insights/feed?range=30d", headers=a_hdr)
        assert feed.status_code == 200
        assert len(feed.json()["items"]) >= 1

        # 6. Bob (empty activity, unused generated summary must NOT count as activity)
        bob_ov = client.get("/api/v1/insights/overview?range=30d", headers=b_hdr)
        assert bob_ov.status_code == 200
        assert bob_ov.json()["observed_facts"]["total_study_sessions"] == 0
        assert bob_ov.json()["derived_metrics"]["objective_quiz_accuracy_percent"] is None

        bob_feed = client.get("/api/v1/insights/feed?range=30d", headers=b_hdr)
        assert bob_feed.status_code == 200
        assert bob_feed.json()["items"][0]["kind"] == "empty_history"

        # 7. Cross-user isolation: Bob cannot query Alice's course_id
        assert (
            client.get(
                f"/api/v1/insights/overview?course_id={alice_c1}",
                headers=b_hdr,
            ).status_code
            == 404
        )

    # 8. Backup & restore regenerates identical analytics
    backup_file = tmp_path / "rag9_backup.sqlite"
    restored_file = tmp_path / "rag9_restored.sqlite"
    backup_sqlite_database(db_path, backup_file)
    restore_sqlite_database(backup_file, restored_file)

    restored_engine = build_engine(f"sqlite:///{restored_file}")
    RestoredSession = sessionmaker(bind=restored_engine)
    with RestoredSession() as rdb:
        restored_ov = AcademicAnalyticsService(rdb).get_overview(alice.id, range_key="30d")
        assert restored_ov["observed_facts"]["total_quiz_questions_answered"] == 6
        assert restored_ov["derived_metrics"]["objective_quiz_accuracy_percent"] == 66.7
