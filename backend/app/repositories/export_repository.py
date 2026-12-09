"""Persistence repository for Phase 6 DocumentExport records."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.db.models.export import DocumentExport
from app.jobs.runner import ACTIVE_JOB_STATUSES


class ExportRepository:
    """Repository encapsulating DocumentExport persistence and cleanup queries."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_export(
        self,
        *,
        user_id: UUID,
        document_id: UUID,
        export_format: str,
        configuration: dict[str, Any],
        dedup_key: str,
        execution_mode: str,
    ) -> DocumentExport:
        existing = self.db.scalar(
            select(DocumentExport).where(
                DocumentExport.dedup_key == dedup_key,
                DocumentExport.status.in_(ACTIVE_JOB_STATUSES),
            )
        )
        if existing is not None:
            raise ConflictError(
                "An identical export job is already in progress.",
                details={"existing_export_id": str(existing.id)},
            )

        row = DocumentExport(
            user_id=user_id,
            document_id=document_id,
            format=export_format,
            configuration=configuration,
            status="pending",
            progress=0,
            dedup_key=dedup_key,
            execution_mode=execution_mode,
            validation_report={},
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def get_export(self, export_id: UUID) -> DocumentExport | None:
        return self.db.scalars(
            select(DocumentExport)
            .where(DocumentExport.id == export_id)
            .execution_options(populate_existing=True)
        ).first()

    def list_for_user(
        self,
        user_id: UUID,
        *,
        document_id: UUID | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> tuple[list[DocumentExport], int]:
        count_stmt = (
            select(func.count())
            .select_from(DocumentExport)
            .where(DocumentExport.user_id == user_id)
        )
        list_stmt = select(DocumentExport).where(DocumentExport.user_id == user_id)
        if document_id is not None:
            count_stmt = count_stmt.where(DocumentExport.document_id == document_id)
            list_stmt = list_stmt.where(DocumentExport.document_id == document_id)

        total = int(self.db.scalar(count_stmt) or 0)
        items = list(
            self.db.scalars(
                list_stmt.order_by(DocumentExport.created_at.desc())
                .limit(limit)
                .offset(offset)
                .execution_options(populate_existing=True)
            ).all()
        )
        return items, total

    def list_expired(self, *, user_id: UUID | None = None) -> list[DocumentExport]:
        now = datetime.now(UTC)
        stmt = select(DocumentExport).where(
            DocumentExport.expires_at.is_not(None),
            DocumentExport.expires_at <= now,
        )
        if user_id is not None:
            stmt = stmt.where(DocumentExport.user_id == user_id)
        return list(self.db.scalars(stmt).all())

    def delete_export(self, row: DocumentExport) -> None:
        self.db.delete(row)
        self.db.commit()
