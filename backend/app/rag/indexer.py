"""Transactional RAG-1 index lifecycle manager (SQLite FTS5 + float32 BLOBs)."""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import BadRequestError, NotFoundError
from app.db.models.lecture import Lecture
from app.db.models.project import Project
from app.db.models.rag import EmbeddingRecord, KnowledgeChunk, RetrievalIndex
from app.db.models.source import Source
from app.db.models.transcript import Transcript
from app.providers.contracts import EmbeddingRequest
from app.providers.interfaces.base import BaseEmbeddingProvider
from app.rag.chunking import (
    DEFAULT_RAG_CHUNKING_CONFIG,
    RAGChunk,
    RAGChunkingConfig,
    build_rag_chunks,
    compute_transcript_sha256,
)
from app.rag.vector_codec import serialize_float32_vector

_USER_INDEX_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def _get_user_lock(user_id: uuid.UUID) -> threading.Lock:
    key = user_id.hex
    with _LOCKS_GUARD:
        lock = _USER_INDEX_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _USER_INDEX_LOCKS[key] = lock
        return lock


def ensure_rag_fts_schema(db: Session) -> None:
    """Ensure SQLite FTS5 virtual table and delete/deactivate triggers exist."""
    bind = db.get_bind()
    if bind.dialect.name != "sqlite":
        return
    db.execute(
        text(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_chunks_fts USING fts5(
                chunk_id UNINDEXED,
                index_id UNINDEXED,
                user_id UNINDEXED,
                project_id UNINDEXED,
                lecture_id UNINDEXED,
                language UNINDEXED,
                content,
                tokenize='unicode61 remove_diacritics 0'
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TRIGGER IF NOT EXISTS trg_knowledge_chunks_ad
            AFTER DELETE ON knowledge_chunks
            BEGIN
                DELETE FROM knowledge_chunks_fts WHERE chunk_id = old.id;
            END
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TRIGGER IF NOT EXISTS trg_knowledge_chunks_au
            AFTER UPDATE OF is_active ON knowledge_chunks
            WHEN new.is_active = 0
            BEGIN
                DELETE FROM knowledge_chunks_fts WHERE chunk_id = old.id;
            END
            """
        )
    )


@dataclass(frozen=True)
class LectureIndexResult:
    """Outcome of indexing a single lecture."""

    index_id: uuid.UUID
    lecture_id: uuid.UUID
    chunk_count: int
    skipped_unchanged: bool
    transcript_sha256: str


@dataclass(frozen=True)
class BatchIndexResult:
    """Outcome of indexing a course or a user's full library."""

    index_id: uuid.UUID
    indexed_lectures: int
    skipped_lectures: int
    failed_lectures: int
    removed_stale_lectures: int
    total_active_chunks: int
    errors: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class StaleIndexReport:
    """Report of unindexed, stale, or orphaned lectures for a user index."""

    index_id: uuid.UUID | None
    unindexed_lecture_ids: list[uuid.UUID]
    stale_lecture_ids: list[uuid.UUID]
    orphaned_lecture_ids: list[uuid.UUID]

    @property
    def is_stale(self) -> bool:
        return bool(
            self.unindexed_lecture_ids or self.stale_lecture_ids or self.orphaned_lecture_ids
        )


class RAGIndexService:
    """Manages knowledge chunking, embedding, FTS5 indexing, invalidation, and deletion."""

    def __init__(self, *, embed_batch_size: int = 16) -> None:
        self.embed_batch_size = max(1, min(embed_batch_size, 64))

    def _get_or_create_index(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        provider_name: str,
        model_name: str,
        model_version: str,
        dimensions: int,
        config: RAGChunkingConfig,
    ) -> RetrievalIndex:
        index = db.scalar(
            select(RetrievalIndex).where(
                RetrievalIndex.user_id == user_id,
                RetrievalIndex.embedding_provider == provider_name,
                RetrievalIndex.embedding_model == model_name,
                RetrievalIndex.chunking_config_version == config.version,
            )
        )
        if index is None:
            index = RetrievalIndex(
                user_id=user_id,
                index_version=1,
                chunking_config_version=config.version,
                embedding_provider=provider_name,
                embedding_model=model_name,
                model_version=model_version,
                dimensions=dimensions,
                status="pending",
                chunk_count=0,
            )
            db.add(index)
            db.flush()
        return index

    def _delete_fts_for_lecture(
        self,
        db: Session,
        *,
        index_id: uuid.UUID,
        lecture_id: uuid.UUID,
    ) -> None:
        bind = db.get_bind()
        if bind.dialect.name != "sqlite":
            return
        db.execute(
            text(
                "DELETE FROM knowledge_chunks_fts "
                "WHERE index_id = :index_id AND lecture_id = :lecture_id"
            ),
            {"index_id": index_id.hex, "lecture_id": lecture_id.hex},
        )

    def _insert_fts_rows(
        self,
        db: Session,
        *,
        chunks: list[KnowledgeChunk],
    ) -> None:
        bind = db.get_bind()
        if bind.dialect.name != "sqlite" or not chunks:
            return
        params = [
            {
                "chunk_id": chunk.id.hex,
                "index_id": chunk.index_id.hex,
                "user_id": chunk.user_id.hex,
                "project_id": chunk.project_id.hex if chunk.project_id else "",
                "lecture_id": chunk.lecture_id.hex,
                "language": chunk.language,
                "content": chunk.chunk_text,
            }
            for chunk in chunks
        ]
        db.execute(
            text(
                """
                INSERT INTO knowledge_chunks_fts (
                    chunk_id, index_id, user_id, project_id, lecture_id, language, content
                ) VALUES (
                    :chunk_id, :index_id, :user_id, :project_id, :lecture_id, :language, :content
                )
                """
            ),
            params,
        )

    def _refresh_index_count(self, db: Session, index: RetrievalIndex) -> int:
        active_count = db.scalar(
            select(func.count(KnowledgeChunk.id)).where(
                KnowledgeChunk.index_id == index.id,
                KnowledgeChunk.is_active.is_(True),
            )
        )
        index.chunk_count = int(active_count or 0)
        return index.chunk_count

    async def _embed_chunks_bounded(
        self,
        *,
        chunks: list[RAGChunk],
        embedding_provider: BaseEmbeddingProvider,
    ) -> tuple[list[bytes], str, str, int]:
        """Generate float32 vector BLOBs in bounded batches."""
        blobs: list[bytes] = []
        resolved_model = embedding_provider.default_model
        resolved_version = getattr(embedding_provider, "model_version", "1")
        resolved_dims = 0

        for start in range(0, len(chunks), self.embed_batch_size):
            batch = chunks[start : start + self.embed_batch_size]
            resp = await embedding_provider.embed(
                EmbeddingRequest(
                    texts=[c.chunk_text for c in batch],
                    model=resolved_model,
                    input_type="passage",
                )
            )
            resolved_model = resp.model
            resolved_version = resp.model_version
            resolved_dims = resp.dimensions
            if len(resp.embeddings) != len(batch):
                raise RuntimeError(
                    f"Embedding count mismatch: expected {len(batch)}, got {len(resp.embeddings)}."
                )
            for vec in resp.embeddings:
                blobs.append(
                    serialize_float32_vector(vec, expected_dimensions=resp.dimensions)
                )
        return blobs, resolved_model, resolved_version, resolved_dims

    def _load_owned_lecture(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        lecture_id: uuid.UUID,
    ) -> Lecture:
        lecture = db.scalar(
            select(Lecture)
            .join(Source, Lecture.source_id == Source.id)
            .options(
                selectinload(Lecture.source),
                selectinload(Lecture.transcript).selectinload(Transcript.segments),
            )
            .where(Lecture.id == lecture_id, Source.user_id == user_id)
        )
        if lecture is None:
            raise NotFoundError("Lecture not found or access denied.")
        return lecture

    async def index_lecture(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        lecture_id: uuid.UUID,
        embedding_provider: BaseEmbeddingProvider,
        config: RAGChunkingConfig = DEFAULT_RAG_CHUNKING_CONFIG,
        force_rebuild: bool = False,
    ) -> LectureIndexResult:
        """Idempotently chunk, embed, and index one owned lecture into SQLite FTS5 + BLOBs."""
        lecture = self._load_owned_lecture(db, user_id=user_id, lecture_id=lecture_id)
        transcript = lecture.transcript
        if transcript is None or (
            not transcript.segments and not (transcript.full_text or "").strip()
        ):
            raise BadRequestError("Lecture does not have an indexable transcript yet.")

        rag_chunks = build_rag_chunks(
            lecture_id=str(lecture.id),
            transcript=transcript,
            config=config,
        )
        if not rag_chunks:
            raise BadRequestError("Transcript produced no indexable text chunks.")

        provider_name = embedding_provider.provider_name
        model_name = embedding_provider.default_model
        model_version = getattr(embedding_provider, "model_version", "1")
        dimensions = getattr(embedding_provider, "dimensions", 8)
        transcript_hash = rag_chunks[0].transcript_sha256

        with _get_user_lock(user_id):
            ensure_rag_fts_schema(db)
            index = self._get_or_create_index(
                db,
                user_id=user_id,
                provider_name=provider_name,
                model_name=model_name,
                model_version=model_version,
                dimensions=dimensions,
                config=config,
            )

            if not force_rebuild:
                existing_chunks = list(
                    db.scalars(
                        select(KnowledgeChunk)
                        .options(selectinload(KnowledgeChunk.embedding))
                        .where(
                            KnowledgeChunk.index_id == index.id,
                            KnowledgeChunk.lecture_id == lecture.id,
                            KnowledgeChunk.chunking_config_version == config.version,
                            KnowledgeChunk.is_active.is_(True),
                        )
                        .order_by(KnowledgeChunk.sequence_number)
                    )
                )
                if (
                    existing_chunks
                    and len(existing_chunks) == len(rag_chunks)
                    and all(
                        c.transcript_sha256 == transcript_hash
                        and c.embedding is not None
                        and c.embedding.model_name == model_name
                        and c.embedding.model_version == model_version
                        for c in existing_chunks
                    )
                ):
                    index.status = "ready"
                    self._refresh_index_count(db, index)
                    db.commit()
                    return LectureIndexResult(
                        index_id=index.id,
                        lecture_id=lecture.id,
                        chunk_count=len(existing_chunks),
                        skipped_unchanged=True,
                        transcript_sha256=transcript_hash,
                    )

            index.status = "indexing"
            index.error_message = None
            db.flush()

            try:
                blobs, resolved_model, resolved_version, resolved_dims = (
                    await self._embed_chunks_bounded(
                        chunks=rag_chunks,
                        embedding_provider=embedding_provider,
                    )
                )
                index.embedding_model = resolved_model
                index.model_version = resolved_version
                index.dimensions = resolved_dims

                # Remove any prior chunks/embeddings/FTS rows for this lecture in this index
                self._delete_fts_for_lecture(db, index_id=index.id, lecture_id=lecture.id)
                db.execute(
                    delete(KnowledgeChunk).where(
                        KnowledgeChunk.index_id == index.id,
                        KnowledgeChunk.lecture_id == lecture.id,
                    )
                )
                db.flush()

                orm_chunks: list[KnowledgeChunk] = []
                for chunk, blob in zip(rag_chunks, blobs, strict=True):
                    chunk_row = KnowledgeChunk(
                        id=uuid.uuid4(),
                        index_id=index.id,
                        user_id=user_id,
                        project_id=lecture.source.project_id,
                        source_id=lecture.source_id,
                        lecture_id=lecture.id,
                        transcript_id=transcript.id,
                        chunk_key=chunk.chunk_key,
                        chunking_config_version=chunk.chunking_config_version,
                        sequence_number=chunk.sequence_number,
                        start_segment_seq=chunk.start_segment_seq,
                        end_segment_seq=chunk.end_segment_seq,
                        start_char_offset=chunk.start_char_offset,
                        end_char_offset=chunk.end_char_offset,
                        segment_ids_json=json.dumps(chunk.segment_ids),
                        start_time=chunk.start_time,
                        end_time=chunk.end_time,
                        language=chunk.language,
                        chunk_text=chunk.chunk_text,
                        content_sha256=chunk.content_sha256,
                        transcript_sha256=chunk.transcript_sha256,
                        token_count=chunk.token_count,
                        is_active=True,
                    )
                    db.add(chunk_row)
                    db.add(
                        EmbeddingRecord(
                            id=uuid.uuid4(),
                            chunk_id=chunk_row.id,
                            index_id=index.id,
                            user_id=user_id,
                            provider_name=provider_name,
                            model_name=resolved_model,
                            model_version=resolved_version,
                            dimensions=resolved_dims,
                            vector_dtype="float32",
                            is_normalized=True,
                            vector_blob=blob,
                        )
                    )
                    orm_chunks.append(chunk_row)

                db.flush()
                self._insert_fts_rows(db, chunks=orm_chunks)

                index.status = "ready"
                index.last_indexed_at = datetime.now(UTC)
                index.error_message = None
                self._refresh_index_count(db, index)
                db.commit()
                return LectureIndexResult(
                    index_id=index.id,
                    lecture_id=lecture.id,
                    chunk_count=len(orm_chunks),
                    skipped_unchanged=False,
                    transcript_sha256=transcript_hash,
                )
            except Exception as exc:
                db.rollback()
                # Record failure status cleanly without leaving partial chunks
                try:
                    failed_index = db.scalar(
                        select(RetrievalIndex).where(
                            RetrievalIndex.user_id == user_id,
                            RetrievalIndex.embedding_provider == provider_name,
                            RetrievalIndex.embedding_model == model_name,
                            RetrievalIndex.chunking_config_version == config.version,
                        )
                    )
                    if failed_index is not None:
                        failed_index.status = "failed"
                        failed_index.error_message = str(exc)[:500]
                        self._refresh_index_count(db, failed_index)
                        db.commit()
                except Exception:
                    db.rollback()
                raise

    async def _index_lecture_list(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        lectures: list[Lecture],
        embedding_provider: BaseEmbeddingProvider,
        config: RAGChunkingConfig,
        force_rebuild: bool,
        project_id_scope: uuid.UUID | None = None,
    ) -> BatchIndexResult:
        indexed = 0
        skipped = 0
        failed = 0
        removed_stale = 0
        errors: dict[str, str] = {}

        provider_name = embedding_provider.provider_name
        model_name = embedding_provider.default_model
        model_version = getattr(embedding_provider, "model_version", "1")
        dimensions = getattr(embedding_provider, "dimensions", 8)

        ensure_rag_fts_schema(db)
        index = self._get_or_create_index(
            db,
            user_id=user_id,
            provider_name=provider_name,
            model_name=model_name,
            model_version=model_version,
            dimensions=dimensions,
            config=config,
        )
        db.commit()

        valid_lecture_ids: set[uuid.UUID] = set()
        for lecture in lectures:
            transcript = lecture.transcript
            has_content = transcript is not None and (
                bool(transcript.segments) or bool((transcript.full_text or "").strip())
            )
            if not has_content:
                continue
            valid_lecture_ids.add(lecture.id)
            try:
                res = await self.index_lecture(
                    db,
                    user_id=user_id,
                    lecture_id=lecture.id,
                    embedding_provider=embedding_provider,
                    config=config,
                    force_rebuild=force_rebuild,
                )
                if res.skipped_unchanged:
                    skipped += 1
                else:
                    indexed += 1
            except Exception as exc:
                failed += 1
                errors[str(lecture.id)] = str(exc)[:300]

        # Clean up stale chunks for lectures in scope that no longer have transcripts
        stale_query = select(KnowledgeChunk.lecture_id).where(
            KnowledgeChunk.index_id == index.id,
            KnowledgeChunk.user_id == user_id,
        )
        if project_id_scope is not None:
            stale_query = stale_query.where(KnowledgeChunk.project_id == project_id_scope)
        existing_lecture_ids = set(db.scalars(stale_query.distinct()))
        for orphan_lecture_id in existing_lecture_ids - valid_lecture_ids:
            self._delete_fts_for_lecture(db, index_id=index.id, lecture_id=orphan_lecture_id)
            db.execute(
                delete(KnowledgeChunk).where(
                    KnowledgeChunk.index_id == index.id,
                    KnowledgeChunk.lecture_id == orphan_lecture_id,
                )
            )
            removed_stale += 1

        refreshed_index = db.get(RetrievalIndex, index.id)
        assert refreshed_index is not None
        if failed == 0:
            refreshed_index.status = "ready"
            refreshed_index.last_indexed_at = datetime.now(UTC)
            refreshed_index.error_message = None
        else:
            refreshed_index.status = "failed"
            refreshed_index.error_message = f"{failed} lecture(s) failed during indexing."
        total_active = self._refresh_index_count(db, refreshed_index)
        db.commit()

        return BatchIndexResult(
            index_id=index.id,
            indexed_lectures=indexed,
            skipped_lectures=skipped,
            failed_lectures=failed,
            removed_stale_lectures=removed_stale,
            total_active_chunks=total_active,
            errors=errors,
        )

    async def index_course(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        project_id: uuid.UUID,
        embedding_provider: BaseEmbeddingProvider,
        config: RAGChunkingConfig = DEFAULT_RAG_CHUNKING_CONFIG,
        force_rebuild: bool = False,
    ) -> BatchIndexResult:
        """Index all lectures belonging to one owned Project (course)."""
        project = db.scalar(
            select(Project).where(Project.id == project_id, Project.user_id == user_id)
        )
        if project is None:
            raise NotFoundError("Project not found or access denied.")

        lectures = list(
            db.scalars(
                select(Lecture)
                .join(Source, Lecture.source_id == Source.id)
                .options(
                    selectinload(Lecture.source),
                    selectinload(Lecture.transcript).selectinload(Transcript.segments),
                )
                .where(Source.user_id == user_id, Source.project_id == project_id)
                .order_by(Source.created_at, Lecture.playlist_position)
            )
        )
        return await self._index_lecture_list(
            db,
            user_id=user_id,
            lectures=lectures,
            embedding_provider=embedding_provider,
            config=config,
            force_rebuild=force_rebuild,
            project_id_scope=project_id,
        )

    async def index_all_courses(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        embedding_provider: BaseEmbeddingProvider,
        config: RAGChunkingConfig = DEFAULT_RAG_CHUNKING_CONFIG,
        force_rebuild: bool = False,
    ) -> BatchIndexResult:
        """Index all lectures across all courses owned by the authenticated user."""
        lectures = list(
            db.scalars(
                select(Lecture)
                .join(Source, Lecture.source_id == Source.id)
                .options(
                    selectinload(Lecture.source),
                    selectinload(Lecture.transcript).selectinload(Transcript.segments),
                )
                .where(Source.user_id == user_id)
                .order_by(Source.created_at, Lecture.playlist_position)
            )
        )
        return await self._index_lecture_list(
            db,
            user_id=user_id,
            lectures=lectures,
            embedding_provider=embedding_provider,
            config=config,
            force_rebuild=force_rebuild,
            project_id_scope=None,
        )

    async def rebuild_user_index(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        embedding_provider: BaseEmbeddingProvider,
        config: RAGChunkingConfig = DEFAULT_RAG_CHUNKING_CONFIG,
    ) -> BatchIndexResult:
        """Increment index_version and perform a clean full rebuild for user_id."""
        ensure_rag_fts_schema(db)
        index = db.scalar(
            select(RetrievalIndex).where(
                RetrievalIndex.user_id == user_id,
                RetrievalIndex.embedding_provider == embedding_provider.provider_name,
                RetrievalIndex.embedding_model == embedding_provider.default_model,
                RetrievalIndex.chunking_config_version == config.version,
            )
        )
        if index is not None:
            index.index_version += 1
            if db.get_bind().dialect.name == "sqlite":
                db.execute(
                    text("DELETE FROM knowledge_chunks_fts WHERE index_id = :index_id"),
                    {"index_id": index.id.hex},
                )
            db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.index_id == index.id))
            index.chunk_count = 0
            db.commit()

        return await self.index_all_courses(
            db,
            user_id=user_id,
            embedding_provider=embedding_provider,
            config=config,
            force_rebuild=True,
        )

    def delete_lecture_index(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        lecture_id: uuid.UUID,
    ) -> int:
        """Delete indexed chunks, embeddings, and FTS5 rows for an owned lecture."""
        owned = db.scalar(
            select(Lecture.id)
            .join(Source, Lecture.source_id == Source.id)
            .where(Lecture.id == lecture_id, Source.user_id == user_id)
        )
        if owned is None:
            raise NotFoundError("Lecture not found or access denied.")

        ensure_rag_fts_schema(db)
        if db.get_bind().dialect.name == "sqlite":
            db.execute(
                text(
                    "DELETE FROM knowledge_chunks_fts "
                    "WHERE user_id = :user_id AND lecture_id = :lecture_id"
                ),
                {"user_id": user_id.hex, "lecture_id": lecture_id.hex},
            )
        result = db.execute(
            delete(KnowledgeChunk).where(
                KnowledgeChunk.user_id == user_id,
                KnowledgeChunk.lecture_id == lecture_id,
            )
        )
        for index in db.scalars(select(RetrievalIndex).where(RetrievalIndex.user_id == user_id)):
            self._refresh_index_count(db, index)
        db.commit()
        return int(result.rowcount or 0)

    def delete_course_index(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        project_id: uuid.UUID,
    ) -> int:
        """Delete indexed chunks, embeddings, and FTS5 rows for an owned project."""
        project = db.scalar(
            select(Project.id).where(Project.id == project_id, Project.user_id == user_id)
        )
        if project is None:
            raise NotFoundError("Project not found or access denied.")

        ensure_rag_fts_schema(db)
        if db.get_bind().dialect.name == "sqlite":
            db.execute(
                text(
                    "DELETE FROM knowledge_chunks_fts "
                    "WHERE user_id = :user_id AND project_id = :project_id"
                ),
                {"user_id": user_id.hex, "project_id": project_id.hex},
            )
        result = db.execute(
            delete(KnowledgeChunk).where(
                KnowledgeChunk.user_id == user_id,
                KnowledgeChunk.project_id == project_id,
            )
        )
        for index in db.scalars(select(RetrievalIndex).where(RetrievalIndex.user_id == user_id)):
            self._refresh_index_count(db, index)
        db.commit()
        return int(result.rowcount or 0)

    def detect_stale_lectures(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        embedding_provider_name: str,
        embedding_model: str,
        config: RAGChunkingConfig = DEFAULT_RAG_CHUNKING_CONFIG,
    ) -> StaleIndexReport:
        """Detect unindexed, modified, or orphaned lectures for a user index."""
        index = db.scalar(
            select(RetrievalIndex).where(
                RetrievalIndex.user_id == user_id,
                RetrievalIndex.embedding_provider == embedding_provider_name,
                RetrievalIndex.embedding_model == embedding_model,
                RetrievalIndex.chunking_config_version == config.version,
            )
        )
        lectures = list(
            db.scalars(
                select(Lecture)
                .join(Source, Lecture.source_id == Source.id)
                .options(selectinload(Lecture.transcript).selectinload(Transcript.segments))
                .where(Source.user_id == user_id)
            )
        )
        valid_hashes: dict[uuid.UUID, str] = {}
        for lecture in lectures:
            tr = lecture.transcript
            if tr is not None and (tr.segments or (tr.full_text or "").strip()):
                valid_hashes[lecture.id] = compute_transcript_sha256(tr)

        if index is None:
            return StaleIndexReport(
                index_id=None,
                unindexed_lecture_ids=sorted(valid_hashes.keys(), key=str),
                stale_lecture_ids=[],
                orphaned_lecture_ids=[],
            )

        indexed_rows = db.execute(
            select(KnowledgeChunk.lecture_id, KnowledgeChunk.transcript_sha256)
            .where(
                KnowledgeChunk.index_id == index.id,
                KnowledgeChunk.user_id == user_id,
                KnowledgeChunk.is_active.is_(True),
            )
            .distinct()
        ).all()
        indexed_hashes: dict[uuid.UUID, set[str]] = {}
        for lec_id, t_hash in indexed_rows:
            indexed_hashes.setdefault(lec_id, set()).add(t_hash)

        unindexed: list[uuid.UUID] = []
        stale: list[uuid.UUID] = []
        orphaned: list[uuid.UUID] = []

        for lec_id, current_hash in valid_hashes.items():
            if lec_id not in indexed_hashes:
                unindexed.append(lec_id)
            elif indexed_hashes[lec_id] != {current_hash}:
                stale.append(lec_id)

        for lec_id in indexed_hashes:
            if lec_id not in valid_hashes:
                orphaned.append(lec_id)

        if unindexed or stale or orphaned:
            index.status = "stale"
            db.commit()

        return StaleIndexReport(
            index_id=index.id,
            unindexed_lecture_ids=sorted(unindexed, key=str),
            stale_lecture_ids=sorted(stale, key=str),
            orphaned_lecture_ids=sorted(orphaned, key=str),
        )
