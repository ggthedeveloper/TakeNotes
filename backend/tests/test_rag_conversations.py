"""Tests for Phase RAG-6 multi-turn conversations, citations, sufficiency, backup, and security."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_secret_store
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.ai_provider_configuration import AIProviderConfiguration
from app.db.models.lecture import Lecture
from app.db.models.project import Project
from app.db.models.source import Source
from app.db.models.transcript import Transcript, TranscriptSegment
from app.db.models.user import User
from app.db.session import build_engine, get_db
from app.db.sqlite_backup import backup_sqlite_database, restore_sqlite_database
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter
from app.providers.mock import MockEmbeddingProvider
from app.providers.secret_store import InMemorySecretStore
from app.rag.context import ContextAssemblyService
from app.rag.indexer import RAGIndexService, ensure_rag_fts_schema
from app.rag.retriever import RAGRetrievalService
from app.rag.sufficiency import evaluate_evidence_sufficiency


def _seed_library(
    db: Session,
    *,
    email: str,
    courses: list[tuple[str, str, str]],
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
    src_map: dict[str, uuid.UUID] = {}
    for idx, (cname, ltitle, txt) in enumerate(courses):
        p = Project(id=uuid.uuid4(), user_id=user.id, title=cname, status="ready")
        db.add(p)
        db.flush()
        proj_map[cname] = p.id
        s = Source(
            id=uuid.uuid4(),
            user_id=user.id,
            project_id=p.id,
            source_type="manual",
            source_url=f"manual://{uuid.uuid4()}",
            original_url=f"manual://{uuid.uuid4()}",
            title=cname,
            total_videos=1,
        )
        db.add(s)
        db.flush()
        src_map[ltitle] = s.id
        lec = Lecture(
            id=uuid.uuid4(),
            source_id=s.id,
            youtube_video_id=f"c6{idx:09d}",
            title=ltitle,
            original_url=f"manual://{uuid.uuid4()}",
            playlist_position=idx + 1,
            processing_status="completed",
        )
        db.add(lec)
        db.flush()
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
                start_time=5.0,
                end_time=25.0,
                text=txt,
            )
        )
    db.commit()
    return user, proj_map, src_map


@pytest.mark.asyncio
async def test_multiturn_conversations_followup_sufficiency_backup_and_security(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "rag6_test.db"
    engine = build_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    secret_store = InMemorySecretStore()

    with SessionMaker() as db:
        ensure_rag_fts_schema(db)
        alice, alice_projs, alice_srcs = _seed_library(
            db,
            email="alice6@example.com",
            courses=[
                (
                    "Operating Systems",
                    "Deadlock Conditions",
                    (
                        "Deadlock requires four conditions: mutual exclusion, hold and wait, "
                        "no preemption, and circular wait."
                    ),
                ),
                (
                    "Thermodynamics",
                    "Carnot Cycle & Laws",
                    "First law of thermodynamics and Carnot cycle heat engine efficiency.",
                ),
            ],
        )
        bob, _, _ = _seed_library(
            db,
            email="bob6@example.com",
            courses=[("Bob Secret", "Bob Lecture", "Bob private lecture content.")],
        )

        indexer = RAGIndexService()
        emb = MockEmbeddingProvider()
        await indexer.index_all_courses(db, user_id=alice.id, embedding_provider=emb)
        await indexer.index_all_courses(db, user_id=bob.id, embedding_provider=emb)

        # Verify improved sufficiency gate rejects generic FTS collisions ("laws", "cycle")
        ret = await RAGRetrievalService().retrieve(
            db,
            user_id=alice.id,
            query="Byzantine silk trade taxation laws",
            embedding_provider=emb,
        )
        assembled = ContextAssemblyService().assemble(ret.results)
        suff = evaluate_evidence_sufficiency(
            query="Byzantine silk trade taxation laws",
            selected_evidence=assembled.selected_evidence,
        )
        assert suff.is_sufficient is False
        assert suff.reason == "incidental_generic_overlap_only"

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
    app.dependency_overrides[get_secret_store] = lambda: secret_store
    auth_rate_limiter.reset()

    with TestClient(app) as client:
        # 1. Unauthenticated rejected
        assert client.get("/api/v1/rag/conversations").status_code == 401

        alice_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "alice6@example.com", "password": "StrongPass123!"},
        ).json()["access_token"]
        bob_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "bob6@example.com", "password": "StrongPass123!"},
        ).json()["access_token"]
        a_hdr = {"Authorization": f"Bearer {alice_tok}"}
        b_hdr = {"Authorization": f"Bearer {bob_tok}"}

        # 2. Create conversation scoped to Operating Systems
        c_res = client.post(
            "/api/v1/rag/conversations",
            headers=a_hdr,
            json={
                "title": "OS Study",
                "course_ids": [str(alice_projs["Operating Systems"])],
            },
        )
        assert c_res.status_code == 201
        conv_id = c_res.json()["id"]

        # 3. Turn 1: initial question
        t1 = client.post(
            f"/api/v1/rag/conversations/{conv_id}/messages",
            headers=a_hdr,
            json={"query": "Explain deadlock.", "provider": "mock"},
        )
        assert t1.status_code == 200
        assert t1.json()["assistant_message"]["insufficient_evidence"] is False
        assert len(t1.json()["assistant_message"]["citations"]) >= 1

        # 4. Turn 2: pronoun follow-up resolves topic & preserves course scope
        t2 = client.post(
            f"/api/v1/rag/conversations/{conv_id}/messages",
            headers=a_hdr,
            json={"query": "What are its four conditions?", "provider": "mock"},
        )
        assert t2.status_code == 200
        t2_data = t2.json()
        assert t2_data["depends_on_history"] is True
        assert "deadlock" in t2_data["standalone_query"].lower()
        assert t2_data["assistant_message"]["citations"][0]["course_name"] == "Operating Systems"

        # 5. Ambiguous reference in a fresh empty conversation requests clarification
        c2 = client.post(
            "/api/v1/rag/conversations", headers=a_hdr, json={"title": "Fresh"}
        ).json()["id"]
        amb = client.post(
            f"/api/v1/rag/conversations/{c2}/messages",
            headers=a_hdr,
            json={"query": "Explain that", "provider": "mock"},
        )
        assert amb.status_code == 200
        assert amb.json()["needs_clarification"] is True

        # 6. Long conversation (>= 8 messages) triggers deterministic AI-marked summary
        for step in range(3):
            client.post(
                f"/api/v1/rag/conversations/{conv_id}/messages",
                headers=a_hdr,
                json={"query": f"Explain circular wait step {step}", "provider": "mock"},
            )
        detail = client.get(f"/api/v1/rag/conversations/{conv_id}", headers=a_hdr)
        assert detail.status_code == 200
        assert detail.json()["total_messages"] == 10
        summary = detail.json()["conversation"]["summary_text"]
        assert summary is not None
        assert "NOT authoritative lecture evidence" in summary

        # 7. Cross-user isolation: Bob cannot read, rename, message, or delete Alice's conversation
        assert client.get(f"/api/v1/rag/conversations/{conv_id}", headers=b_hdr).status_code == 404
        assert (
            client.patch(
                f"/api/v1/rag/conversations/{conv_id}",
                headers=b_hdr,
                json={"title": "Hacked"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/v1/rag/conversations/{conv_id}/messages",
                headers=b_hdr,
                json={"query": "deadlock"},
            ).status_code
            == 404
        )
        assert (
            client.delete(f"/api/v1/rag/conversations/{conv_id}", headers=b_hdr).status_code == 404
        )

        # 8. Cloud consent gate on multi-turn send_message
        with SessionMaker() as db:
            secret_store.save_secret(
                user_id=alice.id,
                provider_name="gemini",
                secret_value="AIzaConvConsentKey",
            )
            db.add(
                AIProviderConfiguration(
                    id=uuid.uuid4(),
                    user_id=alice.id,
                    provider_name="gemini",
                    default_model="gemini-2.5-flash",
                    is_active=True,
                )
            )
            db.commit()
        blocked = client.post(
            f"/api/v1/rag/conversations/{conv_id}/messages",
            headers=a_hdr,
            json={"query": "Summarize deadlock", "allow_external_transmission": False},
        )
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == "external_transmission_consent_required"

        # 9. Deleted source handling: deleting Source marks citation source_available=False
        with SessionMaker() as db:
            src_obj = db.get(Source, alice_srcs["Deadlock Conditions"])
            assert src_obj is not None
            db.delete(src_obj)
            db.commit()
        after_del = client.get(f"/api/v1/rag/conversations/{conv_id}", headers=a_hdr)
        assert after_del.status_code == 200
        first_cits = after_del.json()["messages"][1]["citations"]
        assert first_cits[0]["source_available"] is False

        # 10. Backup & restore preserves conversations, messages, and citations
        bak = tmp_path / "rag6_bak.db"
        res_db = tmp_path / "rag6_res.db"
        assert backup_sqlite_database(db_path, bak)["ok"] is True
        assert restore_sqlite_database(bak, res_db)["ok"] is True

        # 11. Rename, archive/unarchive, clear messages, delete conversation
        ren = client.patch(
            f"/api/v1/rag/conversations/{conv_id}",
            headers=a_hdr,
            json={"title": "OS Renamed", "status": "archived"},
        )
        assert ren.status_code == 200 and ren.json()["status"] == "archived"
        assert (
            client.post(
                f"/api/v1/rag/conversations/{conv_id}/messages",
                headers=a_hdr,
                json={"query": "hello", "provider": "mock"},
            ).status_code
            == 400
        )
        assert (
            client.delete(f"/api/v1/rag/conversations/{conv_id}", headers=a_hdr).status_code == 204
        )
        assert client.get(f"/api/v1/rag/conversations/{conv_id}", headers=a_hdr).status_code == 404

    engine.dispose()
