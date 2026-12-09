"""Data access layer for Phase 4 notes documents, immutable versions, and generation jobs."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.db.models.notes import NotesDocument, NotesDocumentVersion, NotesGenerationJob
from app.jobs.runner import ACTIVE_JOB_STATUSES


class NotesRepository:
    """Repository encapsulating NotesDocument, NotesDocumentVersion, and NotesGenerationJob."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_document(self, document_id: UUID) -> NotesDocument | None:
        return self.db.get(NotesDocument, document_id)

    def list_for_user(
        self,
        user_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[NotesDocument], int]:
        total = int(
            self.db.scalar(
                select(func.count())
                .select_from(NotesDocument)
                .where(NotesDocument.user_id == user_id)
            )
            or 0
        )
        items = list(
            self.db.scalars(
                select(NotesDocument)
                .where(NotesDocument.user_id == user_id)
                .order_by(NotesDocument.updated_at.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return items, total

    def get_job(self, job_id: UUID) -> NotesGenerationJob | None:
        return self.db.get(NotesGenerationJob, job_id)

    def list_for_lecture(
        self,
        lecture_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[NotesDocument], int]:
        total = int(
            self.db.scalar(
                select(func.count())
                .select_from(NotesDocument)
                .where(NotesDocument.lecture_id == lecture_id)
            )
            or 0
        )
        items = list(
            self.db.scalars(
                select(NotesDocument)
                .where(NotesDocument.lecture_id == lecture_id)
                .order_by(NotesDocument.created_at.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return items, total

    def list_for_source(
        self,
        source_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[NotesDocument], int]:
        total = int(
            self.db.scalar(
                select(func.count())
                .select_from(NotesDocument)
                .where(NotesDocument.source_id == source_id)
            )
            or 0
        )
        items = list(
            self.db.scalars(
                select(NotesDocument)
                .where(NotesDocument.source_id == source_id)
                .order_by(NotesDocument.created_at.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return items, total

    def create_document(
        self,
        *,
        user_id: UUID,
        lecture_id: UUID | None = None,
        source_id: UUID | None = None,
        analysis_id: UUID | None = None,
        title: str,
        generation_mode: str,
        language: str,
    ) -> NotesDocument:
        doc = NotesDocument(
            user_id=user_id,
            lecture_id=lecture_id,
            source_id=source_id,
            analysis_id=analysis_id,
            title=title[:300],
            generation_mode=generation_mode,
            language=language,
            status="pending",
            version=1,
        )
        self.db.add(doc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def create_job(
        self,
        *,
        user_id: UUID,
        document_id: UUID,
        provider: str,
        model: str,
        dedup_key: str,
        execution_mode: str,
        max_attempts: int = 3,
    ) -> NotesGenerationJob:
        existing = self.db.scalar(
            select(NotesGenerationJob).where(
                NotesGenerationJob.dedup_key == dedup_key,
                NotesGenerationJob.status.in_(ACTIVE_JOB_STATUSES),
            )
        )
        if existing is not None:
            raise ConflictError(
                "A notes generation job is already in progress for this target.",
                details={"existing_job_id": str(existing.id)},
            )

        job = NotesGenerationJob(
            user_id=user_id,
            document_id=document_id,
            provider=provider,
            model=model,
            status="pending",
            progress=0,
            attempts=0,
            max_attempts=max_attempts,
            dedup_key=dedup_key,
            execution_mode=execution_mode,
            token_usage={},
        )
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def update_job_state(
        self,
        job: NotesGenerationJob,
        *,
        status: str,
        progress: int,
        attempts: int | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
        token_usage: dict[str, Any] | None = None,
        completed: bool = False,
    ) -> NotesGenerationJob:
        job.status = status
        job.progress = max(0, min(100, progress))
        if attempts is not None:
            job.attempts = attempts
        if error_code is not None:
            job.error_code = error_code
        if error_message is not None:
            job.error_message = error_message
        if token_usage is not None:
            job.token_usage = token_usage
        if completed:
            job.completed_at = datetime.now(UTC)
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def list_versions(self, document_id: UUID) -> list[NotesDocumentVersion]:
        return list(
            self.db.scalars(
                select(NotesDocumentVersion)
                .where(NotesDocumentVersion.document_id == document_id)
                .order_by(NotesDocumentVersion.version_number.desc())
            ).all()
        )

    def get_version(
        self, document_id: UUID, version_number: int
    ) -> NotesDocumentVersion | None:
        return self.db.scalar(
            select(NotesDocumentVersion).where(
                NotesDocumentVersion.document_id == document_id,
                NotesDocumentVersion.version_number == version_number,
            )
        )

    def save_generated_content(
        self,
        document: NotesDocument,
        *,
        title: str,
        document_content: dict[str, Any],
        coverage_report: dict[str, Any],
        generation_mode: str | None = None,
        language: str | None = None,
        change_summary: str = "Initial generated notes",
    ) -> NotesDocument:
        existing_versions = self.list_versions(document.id)
        if existing_versions:
            next_version = max(v.version_number for v in existing_versions) + 1
        else:
            next_version = 1

        document.title = title[:300]
        document.document_content = document_content
        document.coverage_report = coverage_report
        document.status = "completed"
        document.version = next_version
        if generation_mode is not None:
            document.generation_mode = generation_mode
        if language is not None:
            document.language = language

        snapshot = NotesDocumentVersion(
            document_id=document.id,
            version_number=next_version,
            change_summary=change_summary[:200],
            document_content=document_content,
            coverage_report=coverage_report,
        )
        self.db.add(document)
        self.db.add(snapshot)
        self.db.commit()
        self.db.refresh(document)
        return document

    def update_with_optimistic_lock(
        self,
        document: NotesDocument,
        *,
        expected_version: int,
        title: str | None,
        document_content: dict[str, Any],
        coverage_report: dict[str, Any] | None,
        change_summary: str,
    ) -> NotesDocument:
        if document.version != expected_version:
            raise ConflictError(
                "Document version conflict detected; another edit was saved first.",
                details={
                    "current_version": document.version,
                    "expected_version": expected_version,
                },
            )

        next_version = document.version + 1
        if title:
            document.title = title[:300]
        document.document_content = document_content
        if coverage_report is not None:
            document.coverage_report = coverage_report
        document.status = "completed"
        document.version = next_version

        snapshot = NotesDocumentVersion(
            document_id=document.id,
            version_number=next_version,
            change_summary=change_summary[:200],
            document_content=document_content,
            coverage_report=document.coverage_report,
        )
        self.db.add(document)
        self.db.add(snapshot)
        self.db.commit()
        self.db.refresh(document)
        return document

    def restore_version(
        self,
        document: NotesDocument,
        *,
        target_version: int,
    ) -> NotesDocument:
        snapshot = self.get_version(document.id, target_version)
        if snapshot is None:
            raise NotFoundError(f"Notes version {target_version} was not found.")

        next_version = document.version + 1
        restored_content = dict(snapshot.document_content)
        restored_title = restored_content.get("title")
        if isinstance(restored_title, str) and restored_title.strip():
            document.title = restored_title.strip()[:300]
        document.document_content = restored_content
        document.coverage_report = snapshot.coverage_report
        document.status = "completed"
        document.version = next_version

        new_snapshot = NotesDocumentVersion(
            document_id=document.id,
            version_number=next_version,
            change_summary=f"Restored from version {target_version}",
            document_content=restored_content,
            coverage_report=snapshot.coverage_report,
        )
        self.db.add(document)
        self.db.add(new_snapshot)
        self.db.commit()
        self.db.refresh(document)
        return document
