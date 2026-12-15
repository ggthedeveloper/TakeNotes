"""Regression tests for AUD-001: multi-turn RAG abstention and contextual follow-ups."""

from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import build_engine, get_db
from app.main import create_app
from app.providers.mock import MockEmbeddingProvider
from app.rag.indexer import RAGIndexService, ensure_rag_fts_schema


def _make_isolated_client():
    tmp_dir = tempfile.mkdtemp(prefix="takenotes_aud001_")
    db_path = os.path.join(tmp_dir, "aud001.db")
    db_url = f"sqlite:///{db_path}"
    eng = build_engine(db_url)
    SessionLocal = sessionmaker(bind=eng, autocommit=False, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=eng)
    with SessionLocal() as init_db:
        ensure_rag_fts_schema(init_db)
    cfg = Settings(
        DATABASE_URL=db_url,
        APP_ENV="test",
        REDIS_ENABLED=False,
        AI_DEFAULT_PROVIDER="mock",
        RAG_EMBEDDING_PROVIDER="mock",
        UPLOAD_STORAGE_DIR=os.path.join(tmp_dir, "uploads"),
        HANDWRITING_STORAGE_DIR=os.path.join(tmp_dir, "hw"),
        EXPORTS_STORAGE_DIR=os.path.join(tmp_dir, "exports"),
        BACKUP_STORAGE_DIR=os.path.join(tmp_dir, "backups"),
    )
    app = create_app(cfg)

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: cfg
    return TestClient(app), eng, tmp_dir, SessionLocal


def test_multiturn_abstention_contextual_followup_and_isolation() -> None:
    client, eng, tmp_dir, SessionLocal = _make_isolated_client()
    try:
        ra = client.post(
            "/api/v1/auth/register",
            json={"name": "User A", "email": "aud001_a@example.com", "password": "Password123!"},
        )
        rb = client.post(
            "/api/v1/auth/register",
            json={"name": "User B", "email": "aud001_b@example.com", "password": "Password123!"},
        )
        assert ra.status_code == 201 and rb.status_code == 201
        ha = {"Authorization": f"Bearer {ra.json()['access_token']}"}
        hb = {"Authorization": f"Bearer {rb.json()['access_token']}"}

        rp = client.post(
            "/api/v1/projects",
            headers=ha,
            json={"title": "DrainSenseAI Research", "description": "Flood risk modeling"},
        )
        assert rp.status_code == 201
        pid = rp.json()["id"]

        # Transcript deliberately includes common stopwords ("the", "for", "and", "with")
        # to verify stopwords never cause false sufficiency matches.
        rs = client.post(
            "/api/v1/sources/manual",
            headers=ha,
            json={
                "project_id": pid,
                "title": "DrainSenseAI Paper",
                "transcript_text": (
                    "1\n00:00:00,000 --> 00:00:15,000\n"
                    "The study area is Vijayawada, Andhra Pradesh, with 100 m grid cells.\n\n"
                    "2\n00:00:15,000 --> 00:00:30,000\n"
                    "For flood emulation, XGBoost achieved an F1-score of 0.946 and "
                    "average precision of 0.985, compared against Random Forest.\n"
                ),
            },
        )
        assert rs.status_code == 201

        with SessionLocal() as idx_db:
            asyncio.run(
                RAGIndexService().index_all_courses(
                    idx_db,
                    user_id=uuid.UUID(ra.json()["user"]["id"]),
                    embedding_provider=MockEmbeddingProvider(),
                )
            )

        # 1. Single-turn /rag/ask abstains on unrelated question even with stopwords
        ask_oos = client.post(
            "/api/v1/rag/ask",
            headers=ha,
            json={"query": "What is the recipe for chocolate cake?", "project_id": pid},
        )
        assert ask_oos.status_code == 200
        assert ask_oos.json()["insufficient_evidence"] is True
        assert ask_oos.json()["citations"] == []

        # 2. Multi-turn conversation: legitimate turn 1 retrieves citations
        conv = client.post(
            "/api/v1/rag/conversations",
            headers=ha,
            json={"title": "DrainSenseAI Q&A", "course_ids": [pid]},
        )
        assert conv.status_code == 201
        cid = conv.json()["id"]

        t1 = client.post(
            f"/api/v1/rag/conversations/{cid}/messages",
            headers=ha,
            json={"query": "What was the F1-score of XGBoost?"},
        )
        assert t1.status_code == 200
        assert t1.json()["assistant_message"]["insufficient_evidence"] is False
        assert len(t1.json()["assistant_message"]["citations"]) >= 1

        # 3. Legitimate contextual follow-up ("Explain it more simply") preserves context
        t2 = client.post(
            f"/api/v1/rag/conversations/{cid}/messages",
            headers=ha,
            json={"query": "Explain it more simply"},
        )
        assert t2.status_code == 200
        assert t2.json()["depends_on_history"] is True
        assert t2.json()["assistant_message"]["insufficient_evidence"] is False
        assert len(t2.json()["assistant_message"]["citations"]) >= 1

        # 4. Unrelated multi-turn follow-up ("What is the recipe for chocolate cake?") must abstain
        t3 = client.post(
            f"/api/v1/rag/conversations/{cid}/messages",
            headers=ha,
            json={"query": "What is the recipe for chocolate cake?"},
        )
        assert t3.status_code == 200
        assert t3.json()["assistant_message"]["insufficient_evidence"] is True
        assert t3.json()["assistant_message"]["citations"] == []

        # 5. Short <=4 word topic switch ("Chocolate cake recipe?") must abstain
        t4 = client.post(
            f"/api/v1/rag/conversations/{cid}/messages",
            headers=ha,
            json={"query": "Chocolate cake recipe?"},
        )
        assert t4.status_code == 200
        assert t4.json()["assistant_message"]["insufficient_evidence"] is True
        assert t4.json()["assistant_message"]["citations"] == []

        # 6. Pronoun follow-up introducing unsupported subject ("Compare it with chocolate cake")
        t5 = client.post(
            f"/api/v1/rag/conversations/{cid}/messages",
            headers=ha,
            json={"query": "Compare it with chocolate cake"},
        )
        assert t5.status_code == 200
        assert t5.json()["assistant_message"]["insufficient_evidence"] is True
        assert t5.json()["assistant_message"]["citations"] == []

        # 7. Cross-user isolation remains intact
        iso = client.post(
            f"/api/v1/rag/conversations/{cid}/messages",
            headers=hb,
            json={"query": "What was the F1-score of XGBoost?"},
        )
        assert iso.status_code == 404
    finally:
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)
