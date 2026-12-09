"""Background job execution, deduplication, retry policy, and recovery."""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from uuid import UUID

from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import AppException, ConflictError
from app.db.models.export import DocumentExport
from app.db.models.handwriting import HandwritingJob
from app.db.models.notes import NotesGenerationJob
from app.db.models.processing_job import ProcessingJob
from app.db.redis import create_redis_client
from app.providers.exceptions import ProviderError, ProviderTransientError

logger = logging.getLogger(__name__)

ACTIVE_JOB_STATUSES = (
    "pending",
    "fetching_metadata",
    "acquiring_transcript",
    "transcribing",
    "preprocessing",
    "analyzing_chunks",
    "reconciling",
    "validating",
    "preparing_outline",
    "processing_topics",
    "generating_explanations",
    "validating_coverage",
    "assembling_notes",
    "preprocessing_sample",
    "segmenting_glyphs",
    "generating_font",
    "validating_font",
    "rendering_handwriting",
    "rendering_export",
    "packaging_export",
)


def mark_interrupted_jobs_failed(db: Session) -> int:
    """Mark any active jobs left over from a prior process crash as failed."""
    stale_jobs = list(
        db.scalars(select(ProcessingJob).where(ProcessingJob.status.in_(ACTIVE_JOB_STATUSES))).all()
    )
    stale_notes_jobs = list(
        db.scalars(
            select(NotesGenerationJob).where(NotesGenerationJob.status.in_(ACTIVE_JOB_STATUSES))
        ).all()
    )
    stale_hw_jobs = list(
        db.scalars(
            select(HandwritingJob).where(HandwritingJob.status.in_(ACTIVE_JOB_STATUSES))
        ).all()
    )
    stale_exports = list(
        db.scalars(
            select(DocumentExport).where(DocumentExport.status.in_(ACTIVE_JOB_STATUSES))
        ).all()
    )
    now = datetime.now(UTC)
    for job in [*stale_jobs, *stale_notes_jobs, *stale_hw_jobs, *stale_exports]:
        job.status = "failed"
        if hasattr(job, "error_code"):
            job.error_code = "interrupted_by_restart"
        job.error_message = "Job was interrupted by server shutdown and can be retried."
        job.completed_at = now
        db.add(job)
    total = len(stale_jobs) + len(stale_notes_jobs) + len(stale_hw_jobs) + len(stale_exports)
    if total:
        db.commit()
    return total


class JobRunner:
    """Coordinates durable ProcessingJob records with optional Redis coordination."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        settings: Settings | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings or get_settings()

    def _execution_mode(self) -> str:
        if self._settings.REDIS_ENABLED:
            client = create_redis_client(self._settings)
            if client is not None:
                try:
                    if client.ping():
                        return "redis_assisted"
                except RedisError:
                    pass
                finally:
                    with contextlib.suppress(Exception):
                        client.close()
        return "in_process_fallback"

    def enqueue_or_reject_duplicate(
        self,
        db: Session,
        *,
        user_id: UUID,
        source_id: UUID | None,
        lecture_id: UUID | None,
        job_type: str,
        dedup_key: str,
        max_attempts: int = 3,
    ) -> ProcessingJob:
        """Create a persistent ProcessingJob unless an active job with dedup_key exists."""
        existing = db.scalar(
            select(ProcessingJob).where(
                ProcessingJob.dedup_key == dedup_key,
                ProcessingJob.status.in_(ACTIVE_JOB_STATUSES),
            )
        )
        if existing is not None:
            raise ConflictError(
                f"A '{job_type}' job is already in progress for this target.",
                details={"existing_job_id": str(existing.id)},
            )

        job = ProcessingJob(
            user_id=user_id,
            source_id=source_id,
            lecture_id=lecture_id,
            job_type=job_type,
            status="pending",
            progress=0,
            attempts=0,
            max_attempts=max_attempts,
            dedup_key=dedup_key,
            execution_mode=self._execution_mode(),
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    def update_job_state(
        self,
        job_id: UUID,
        *,
        status: str,
        progress: int,
        attempts: int | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
        completed: bool = False,
    ) -> None:
        with self._session_factory() as db:
            job = db.get(ProcessingJob, job_id)
            if job is None:
                return
            job.status = status
            job.progress = max(0, min(100, progress))
            if attempts is not None:
                job.attempts = attempts
            if error_code is not None:
                job.error_code = error_code
            if error_message is not None:
                job.error_message = error_message
            if completed:
                job.completed_at = datetime.now(UTC)
            db.add(job)
            db.commit()

    async def execute_job(
        self,
        job_id: UUID,
        work: Callable[[Session, UUID], Awaitable[None]],
        *,
        initial_status: str = "acquiring_transcript",
    ) -> None:
        """Execute a job with transient error retries; fail immediately on permanent errors."""
        with self._session_factory() as db:
            job = db.get(ProcessingJob, job_id)
            if job is None:
                return
            max_attempts = job.max_attempts

        attempt = 0
        while True:
            attempt += 1
            self.update_job_state(
                job_id,
                status=initial_status,
                progress=15,
                attempts=attempt,
            )
            try:
                with self._session_factory() as db:
                    await work(db, job_id)
                self.update_job_state(
                    job_id,
                    status="completed",
                    progress=100,
                    attempts=attempt,
                    completed=True,
                )
                return
            except ProviderTransientError as exc:
                if attempt >= max_attempts:
                    self.update_job_state(
                        job_id,
                        status="failed",
                        progress=100,
                        attempts=attempt,
                        error_code="transient_exhausted",
                        error_message=exc.message,
                        completed=True,
                    )
                    return
                await asyncio.sleep(0.2 * attempt)
            except (ProviderError, AppException) as exc:
                err_code = getattr(exc, "code", type(exc).__name__.lower())
                err_msg = getattr(exc, "message", str(exc))
                self.update_job_state(
                    job_id,
                    status="failed",
                    progress=100,
                    attempts=attempt,
                    error_code=err_code,
                    error_message=err_msg,
                    completed=True,
                )
                return
            except Exception as exc:
                logger.exception("Unexpected failure in background job %s", job_id)
                self.update_job_state(
                    job_id,
                    status="failed",
                    progress=100,
                    attempts=attempt,
                    error_code="unexpected_job_error",
                    error_message=f"Background processing failed ({type(exc).__name__}).",
                    completed=True,
                )
                return
