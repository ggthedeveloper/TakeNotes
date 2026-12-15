"""Deterministic tests for Phase RAG-8 spaced repetition, weak topics, calendar & security."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_secret_store
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.lecture import Lecture
from app.db.models.project import Project
from app.db.models.revision import FlashcardReviewLog, FlashcardReviewState, StudyPreference
from app.db.models.source import Source
from app.db.models.study import (
    StudyFlashcard,
    StudyMaterial,
    StudyQuizQuestion,
    StudySession,
    StudySessionResponse,
)
from app.db.models.transcript import Transcript, TranscriptSegment
from app.db.models.user import User
from app.db.session import build_engine, get_db
from app.db.sqlite_backup import backup_sqlite_database, restore_sqlite_database
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.providers.mock import MockEmbeddingProvider
from app.providers.secret_store import InMemorySecretStore
from app.rag.indexer import RAGIndexService, ensure_rag_fts_schema
from app.rag.spaced_repetition import (
    ReviewScheduleInput,
    compute_next_schedule,
    local_day_bounds,
)
from app.services.revision_service import RevisionService


def test_sm2_scheduler_progression_lapse_overdue_caps_and_timezones() -> None:
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)

    # New card rated Again -> learning, 10 min, EF drops
    r_again = compute_next_schedule(
        ReviewScheduleInput(
            learning_state="new",
            review_count=0,
            consecutive_correct=0,
            lapse_count=0,
            ease_factor=2.5,
            interval_days=0.0,
            next_review_at=None,
            rating="again",
            now=t0,
        )
    )
    assert r_again.learning_state == "learning"
    assert r_again.lapse_count == 0
    assert r_again.ease_factor < 2.5
    assert r_again.next_review_at == t0 + timedelta(minutes=10)

    # New card rated Hard -> learning, 12h
    r_hard = compute_next_schedule(
        ReviewScheduleInput(
            learning_state="new",
            review_count=0,
            consecutive_correct=0,
            lapse_count=0,
            ease_factor=2.5,
            interval_days=0.0,
            next_review_at=None,
            rating="hard",
            now=t0,
        )
    )
    assert r_hard.learning_state == "learning"
    assert r_hard.interval_days == 0.5

    # New card rated Good -> learning (1d), then Good -> review (3d), then Good -> 6d
    g1 = compute_next_schedule(
        ReviewScheduleInput(
            learning_state="new",
            review_count=0,
            consecutive_correct=0,
            lapse_count=0,
            ease_factor=2.5,
            interval_days=0.0,
            next_review_at=None,
            rating="good",
            now=t0,
        )
    )
    assert g1.learning_state == "learning"
    assert g1.interval_days == 1.0

    g2 = compute_next_schedule(
        ReviewScheduleInput(
            learning_state=g1.learning_state,
            review_count=g1.review_count,
            consecutive_correct=g1.consecutive_correct,
            lapse_count=g1.lapse_count,
            ease_factor=g1.ease_factor,
            interval_days=g1.interval_days,
            next_review_at=g1.next_review_at,
            rating="good",
            now=g1.next_review_at,
        )
    )
    assert g2.learning_state == "review"
    assert g2.interval_days == 3.0

    # Easy on new card -> graduates immediately with 4d & higher EF
    r_easy = compute_next_schedule(
        ReviewScheduleInput(
            learning_state="new",
            review_count=0,
            consecutive_correct=0,
            lapse_count=0,
            ease_factor=2.5,
            interval_days=0.0,
            next_review_at=None,
            rating="easy",
            now=t0,
        )
    )
    assert r_easy.learning_state == "review"
    assert r_easy.interval_days == 4.0
    assert r_easy.ease_factor > 2.5

    # Review card lapse -> relearning + lapse_count=1
    lapsed = compute_next_schedule(
        ReviewScheduleInput(
            learning_state="review",
            review_count=4,
            consecutive_correct=3,
            lapse_count=0,
            ease_factor=2.5,
            interval_days=10.0,
            next_review_at=t0,
            rating="again",
            now=t0,
        )
    )
    assert lapsed.learning_state == "relearning"
    assert lapsed.lapse_count == 1
    assert lapsed.consecutive_correct == 0

    # Overdue + long inactivity capped at max_interval_days
    capped = compute_next_schedule(
        ReviewScheduleInput(
            learning_state="review",
            review_count=10,
            consecutive_correct=8,
            lapse_count=0,
            ease_factor=2.8,
            interval_days=200.0,
            next_review_at=t0 - timedelta(days=120),
            rating="easy",
            now=t0,
            max_interval_days=365,
        )
    )
    assert capped.interval_days == 365.0
    assert capped.overdue_days == 120.0

    # Timezone boundary check (2026-12-01 20:00 UTC is 2026-12-02 01:30 IST)
    _, _, ist_date = local_day_bounds(datetime(2026, 12, 1, 20, 0, tzinfo=UTC), "Asia/Kolkata")
    assert ist_date == date(2026, 12, 2)


def _seed_user_with_flashcards(
    db: Session, *, email: str
) -> tuple[User, list[StudyFlashcard], StudyMaterial]:
    user = User(
        id=uuid.uuid4(),
        name=email.split("@")[0],
        email=email,
        hashed_password=hash_password("StrongPass123!"),
        is_active=True,
    )
    db.add(user)
    db.flush()

    proj = Project(id=uuid.uuid4(), user_id=user.id, title="Linear Algebra", status="ready")
    db.add(proj)
    db.flush()

    src = Source(
        id=uuid.uuid4(),
        user_id=user.id,
        project_id=proj.id,
        source_type="manual",
        source_url=f"manual://{uuid.uuid4()}",
        original_url=f"manual://{uuid.uuid4()}",
        title="Linear Algebra",
        total_videos=1,
    )
    db.add(src)
    db.flush()

    lec = Lecture(
        id=uuid.uuid4(),
        source_id=src.id,
        youtube_video_id=f"r8{uuid.uuid4().hex[:9]}",
        title="Eigenvalues & Diagonalization",
        original_url=f"manual://{uuid.uuid4()}",
        playlist_position=1,
        processing_status="completed",
    )
    db.add(lec)
    db.flush()

    txt = (
        "An eigenvector v satisfies A v = lambda v where lambda is the eigenvalue. "
        "The characteristic polynomial is det(A - lambda I) = 0."
    )
    tr = Transcript(
        id=uuid.uuid4(),
        lecture_id=lec.id,
        language="en",
        source_method="manual",
        full_text=txt,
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
            end_time=30.0,
            text=txt,
        )
    )

    mat = StudyMaterial(
        id=uuid.uuid4(),
        user_id=user.id,
        title="Eigenvalues Deck",
        material_type="flashcards",
        topic="Eigenvalues",
        language="en",
    )
    db.add(mat)
    db.flush()

    cards: list[StudyFlashcard] = []
    for idx in range(1, 5):
        c = StudyFlashcard(
            id=uuid.uuid4(),
            material_id=mat.id,
            user_id=user.id,
            card_type="qa",
            prompt=f"Eigenvalues card {idx}",
            answer=f"Answer {idx}",
            topic="Eigenvalues",
            course_name="Linear Algebra",
            lecture_title="Eigenvalues & Diagonalization",
            sequence_number=idx,
        )
        db.add(c)
        cards.append(c)

    # Seed a completed quiz: 3 wrong on "Eigenvalues", 1 wrong on "Matrices" (< min_obs)
    quiz_mat = StudyMaterial(
        id=uuid.uuid4(),
        user_id=user.id,
        title="LA Quiz",
        material_type="quiz",
        topic="Eigenvalues",
        language="en",
    )
    db.add(quiz_mat)
    db.flush()
    sess = StudySession(
        id=uuid.uuid4(),
        user_id=user.id,
        material_id=quiz_mat.id,
        session_type="quiz",
        status="completed",
        started_at=datetime.now(UTC) - timedelta(hours=1),
        ended_at=datetime.now(UTC),
        attempted_count=4,
        correct_count=0,
        incorrect_count=4,
        skipped_count=0,
        score_percent=0.0,
    )
    db.add(sess)
    db.flush()

    for idx in range(3):
        q = StudyQuizQuestion(
            id=uuid.uuid4(),
            material_id=quiz_mat.id,
            user_id=user.id,
            question_type="mcq",
            question_text=f"Eigen Q{idx}",
            options_json='[{"id":"A","text":"Yes"}]',
            correct_answer_json='"A"',
            topic="Eigenvalues",
            citations_json='[{"course_name":"Linear Algebra"}]',
            sequence_number=idx + 1,
        )
        db.add(q)
        db.flush()
        db.add(
            StudySessionResponse(
                id=uuid.uuid4(),
                session_id=sess.id,
                question_id=q.id,
                user_id=user.id,
                submitted_answer_json='"B"',
                is_correct=False,
                is_skipped=False,
                score=0.0,
                feedback_text="Incorrect",
            )
        )

    # Only 1 observation on "Matrices" -> must NOT be classified as weak
    q_mat = StudyQuizQuestion(
        id=uuid.uuid4(),
        material_id=quiz_mat.id,
        user_id=user.id,
        question_type="mcq",
        question_text="Matrix Q1",
        options_json='[{"id":"A","text":"Yes"}]',
        correct_answer_json='"A"',
        topic="Matrices",
        citations_json='[{"course_name":"Linear Algebra"}]',
        sequence_number=4,
    )
    db.add(q_mat)
    db.flush()
    db.add(
        StudySessionResponse(
            id=uuid.uuid4(),
            session_id=sess.id,
            question_id=q_mat.id,
            user_id=user.id,
            submitted_answer_json='"B"',
            is_correct=False,
            is_skipped=False,
            score=0.0,
            feedback_text="Incorrect",
        )
    )

    db.commit()
    return user, cards, mat


@pytest.mark.asyncio
async def test_revision_workflow_weak_topics_calendar_security_and_backup(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "rag8_test.db"
    engine = build_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    secret_store = InMemorySecretStore()

    with SessionMaker() as db:
        ensure_rag_fts_schema(db)
        alice, alice_cards, _ = _seed_user_with_flashcards(db, email="alice8@example.com")
        bob, _, _ = _seed_user_with_flashcards(db, email="bob8@example.com")

        # Mark card 0 as overdue so queue prioritization puts it first
        db.add(
            FlashcardReviewState(
                user_id=alice.id,
                flashcard_id=alice_cards[0].id,
                learning_state="review",
                review_count=2,
                consecutive_correct=2,
                lapse_count=0,
                ease_factor=2.5,
                interval_days=3.0,
                last_reviewed_at=datetime.now(UTC) - timedelta(days=5),
                next_review_at=datetime.now(UTC) - timedelta(days=2),
            )
        )
        db.commit()

        indexer = RAGIndexService()
        emb = MockEmbeddingProvider()
        await indexer.index_all_courses(db, user_id=alice.id, embedding_provider=emb)
        await indexer.index_all_courses(db, user_id=bob.id, embedding_provider=emb)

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
        # 1. Unauthenticated rejected
        assert client.get("/api/v1/revision/dashboard").status_code == 401

        a_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "alice8@example.com", "password": "StrongPass123!"},
        ).json()["access_token"]
        b_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "bob8@example.com", "password": "StrongPass123!"},
        ).json()["access_token"]
        a_hdr = {"Authorization": f"Bearer {a_tok}"}
        b_hdr = {"Authorization": f"Bearer {b_tok}"}

        # 2. Queue prioritizes overdue card first
        q_resp = client.get("/api/v1/revision/queue?queue_filter=due", headers=a_hdr)
        assert q_resp.status_code == 200, q_resp.text
        q_data = q_resp.json()
        assert q_data["counts"]["overdue"] == 1
        assert q_data["items"][0]["flashcard_id"] == str(alice_cards[0].id)
        assert q_data["items"][0]["is_overdue"] is True

        # 3. Submit review + duplicate prevention
        rev1 = client.post(
            "/api/v1/revision/reviews",
            headers=a_hdr,
            json={
                "flashcard_id": str(alice_cards[0].id),
                "rating": "good",
                "client_review_id": "click-001",
            },
        )
        assert rev1.status_code == 201, rev1.text
        assert rev1.json()["duplicate_prevented"] is False
        assert rev1.json()["state"]["review_count"] == 3

        rev_dup = client.post(
            "/api/v1/revision/reviews",
            headers=a_hdr,
            json={
                "flashcard_id": str(alice_cards[0].id),
                "rating": "good",
                "client_review_id": "click-001",
            },
        )
        assert rev_dup.status_code == 201
        assert rev_dup.json()["duplicate_prevented"] is True
        assert rev_dup.json()["state"]["review_count"] == 3

        # 4. Weak topics detection (Eigenvalues is weak >=3 obs; Matrices <3 obs is not weak)
        wt_resp = client.get("/api/v1/revision/weak-topics", headers=a_hdr)
        assert wt_resp.status_code == 200
        wt_items = wt_resp.json()["items"]
        eigen_wt = next(x for x in wt_items if x["topic"] == "Eigenvalues")
        mat_wt = next(x for x in wt_items if x["topic"] == "Matrices")
        assert eigen_wt["is_weak"] is True
        assert len(eigen_wt["reasons"]) >= 1
        assert mat_wt["is_weak"] is False

        # 5. Targeted practice generation (reusing RAG-7) + consent gate
        tp_resp = client.post(
            "/api/v1/revision/targeted-practice",
            headers=a_hdr,
            json={"topic": "eigenvalues", "mode": "quiz", "count": 2},
        )
        assert tp_resp.status_code == 201, tp_resp.text
        assert tp_resp.json()["material_type"] == "quiz"

        tp_consent = client.post(
            "/api/v1/revision/targeted-practice",
            headers=a_hdr,
            json={
                "topic": "eigenvalues",
                "mode": "quiz",
                "provider": "openai",
                "allow_external_transmission": False,
            },
        )
        assert tp_consent.status_code == 403

        # 6. Revision calendar (day, week, month)
        for view, expected_days in [("day", 1), ("week", 7)]:
            cal = client.get(f"/api/v1/revision/calendar?view={view}", headers=a_hdr)
            assert cal.status_code == 200
            assert len(cal.json()["days"]) == expected_days
        cal_month = client.get(
            "/api/v1/revision/calendar?view=month&anchor_date=2026-12-15",
            headers=a_hdr,
        )
        assert cal_month.status_code == 200
        assert len(cal_month.json()["days"]) == 31

        # 7. Preferences + streak hiding
        pref_upd = client.patch(
            "/api/v1/revision/preferences",
            headers=a_hdr,
            json={
                "daily_review_limit": 30,
                "daily_new_limit": 10,
                "timezone": "Asia/Kolkata",
                "show_streaks": False,
            },
        )
        assert pref_upd.status_code == 200
        assert pref_upd.json()["show_streaks"] is False

        dash = client.get("/api/v1/revision/dashboard", headers=a_hdr)
        assert dash.status_code == 200
        assert dash.json()["progress"]["show_streaks"] is False
        assert dash.json()["progress"]["consecutive_active_days"] is None
        assert dash.json()["reviews_completed_today"] == 1

        # 8. Cross-user isolation: Bob cannot review Alice's card
        cross_rev = client.post(
            "/api/v1/revision/reviews",
            headers=b_hdr,
            json={"flashcard_id": str(alice_cards[0].id), "rating": "good"},
        )
        assert cross_rev.status_code == 404

    # 9. Backup & restore verification
    backup_file = tmp_path / "rag8_backup.sqlite"
    restored_file = tmp_path / "rag8_restored.sqlite"
    backup_sqlite_database(db_path, backup_file)
    restore_sqlite_database(backup_file, restored_file)

    restored_engine = build_engine(f"sqlite:///{restored_file}")
    RestoredSession = sessionmaker(bind=restored_engine)
    with RestoredSession() as rdb:
        assert rdb.query(FlashcardReviewState).count() == 1
        assert rdb.query(FlashcardReviewLog).count() == 1
        assert rdb.query(StudyPreference).count() >= 1
        # Verify recalculated service dashboard works on restored DB
        restored_dash = RevisionService(rdb).get_dashboard(alice.id)
        assert restored_dash["progress"]["total_cards_reviewed"] == 1
