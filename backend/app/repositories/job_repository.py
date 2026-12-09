"""Persistence repository for ProcessingJob records."""

from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.db.models.processing_job import ProcessingJob


class JobRepository:
    """Encapsulates SQLAlchemy queries for ProcessingJob records."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, job_id: UUID) -> ProcessingJob | None:
        return self.db.get(ProcessingJob, job_id)

    def list_for_user(
        self,
        *,
        user_id: UUID,
        source_id: UUID | None = None,
        status: str | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> tuple[list[ProcessingJob], int]:
        count_stmt = (
            select(func.count()).select_from(ProcessingJob).where(ProcessingJob.user_id == user_id)
        )
        stmt = select(ProcessingJob).where(ProcessingJob.user_id == user_id)

        if source_id is not None:
            count_stmt = count_stmt.where(ProcessingJob.source_id == source_id)
            stmt = stmt.where(ProcessingJob.source_id == source_id)
        if status is not None:
            count_stmt = count_stmt.where(ProcessingJob.status == status)
            stmt = stmt.where(ProcessingJob.status == status)

        total = int(self.db.scalar(count_stmt) or 0)
        stmt = stmt.order_by(desc(ProcessingJob.created_at)).limit(limit).offset(offset)
        return list(self.db.scalars(stmt).all()), total
