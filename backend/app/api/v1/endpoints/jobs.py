"""Processing job inspection and retry endpoints."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status

from app.api.dependencies import get_current_user, get_ingestion_service
from app.db.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.ingestion import ProcessingJobResponse
from app.services.ingestion_service import IngestionService

router = APIRouter(prefix="/jobs", tags=["Processing Jobs"])


@router.get(
    "",
    response_model=PaginatedResponse[ProcessingJobResponse],
    summary="List processing jobs for the current user",
)
def list_jobs(
    source_id: UUID | None = Query(default=None),
    job_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> PaginatedResponse[ProcessingJobResponse]:
    items, total = service.job_repo.list_for_user(
        user_id=current_user.id,
        source_id=source_id,
        status=job_status,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[ProcessingJobResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{job_id}",
    response_model=ProcessingJobResponse,
    summary="Get status and progress for a specific processing job",
)
def get_job(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> ProcessingJobResponse:
    job = service.get_owned_job(job_id=job_id, user_id=current_user.id)
    return ProcessingJobResponse.model_validate(job)


@router.post(
    "/{job_id}/retry",
    response_model=ProcessingJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Retry a failed processing job",
)
def retry_job(
    job_id: UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> ProcessingJobResponse:
    job = service.retry_owned_job(
        job_id=job_id,
        user_id=current_user.id,
        background_tasks=background_tasks,
    )
    return ProcessingJobResponse.model_validate(job)
