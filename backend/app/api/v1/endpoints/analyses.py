"""Phase 3 Lecture Understanding and Playlist Analysis endpoints."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status

from app.api.dependencies import get_analysis_service, get_current_user
from app.db.models.user import User
from app.middleware.rate_limit import enforce_ingestion_rate_limit
from app.schemas.analysis import (
    LectureAnalysisResponse,
    LectureAnalysisStartResponse,
    LectureAnalyzeRequest,
    PlaylistAnalysisResponse,
    PlaylistAnalysisStartResponse,
    PlaylistAnalyzeRequest,
)
from app.schemas.common import PaginatedResponse
from app.schemas.ingestion import ProcessingJobResponse
from app.services.analysis_service import AnalysisService

router = APIRouter(tags=["Lecture Understanding & Analysis"])


@router.post(
    "/lectures/{lecture_id}/analyze",
    response_model=LectureAnalysisStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Start multi-pass Lecture Understanding analysis",
)
def start_lecture_analysis(
    lecture_id: UUID,
    background_tasks: BackgroundTasks,
    payload: LectureAnalyzeRequest | None = None,
    current_user: User = Depends(get_current_user),
    service: AnalysisService = Depends(get_analysis_service),
) -> LectureAnalysisStartResponse:
    analysis, job = service.start_lecture_analysis(
        user_id=current_user.id,
        lecture_id=lecture_id,
        payload=payload or LectureAnalyzeRequest(),
        background_tasks=background_tasks,
    )
    return LectureAnalysisStartResponse(
        analysis=LectureAnalysisResponse.model_validate(analysis),
        job=ProcessingJobResponse.model_validate(job),
    )


@router.get(
    "/lectures/{lecture_id}/analysis",
    response_model=LectureAnalysisResponse,
    summary="Retrieve the latest Lecture Understanding analysis",
)
def get_latest_lecture_analysis(
    lecture_id: UUID,
    current_user: User = Depends(get_current_user),
    service: AnalysisService = Depends(get_analysis_service),
) -> LectureAnalysisResponse:
    analysis = service.get_latest_lecture_analysis(
        user_id=current_user.id,
        lecture_id=lecture_id,
    )
    return LectureAnalysisResponse.model_validate(analysis)


@router.get(
    "/lectures/{lecture_id}/analysis/history",
    response_model=PaginatedResponse[LectureAnalysisResponse],
    summary="Retrieve paginated analysis versions for a lecture",
)
def list_lecture_analysis_history(
    lecture_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: AnalysisService = Depends(get_analysis_service),
) -> PaginatedResponse[LectureAnalysisResponse]:
    items, total = service.get_lecture_analysis_history(
        user_id=current_user.id,
        lecture_id=lecture_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[LectureAnalysisResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/lectures/{lecture_id}/analysis/retry",
    response_model=LectureAnalysisStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Retry a failed lecture analysis",
)
def retry_lecture_analysis(
    lecture_id: UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    service: AnalysisService = Depends(get_analysis_service),
) -> LectureAnalysisStartResponse:
    analysis, job = service.retry_lecture_analysis(
        user_id=current_user.id,
        lecture_id=lecture_id,
        background_tasks=background_tasks,
    )
    return LectureAnalysisStartResponse(
        analysis=LectureAnalysisResponse.model_validate(analysis),
        job=ProcessingJobResponse.model_validate(job),
    )


@router.get(
    "/analyses/{analysis_id}",
    response_model=LectureAnalysisResponse,
    summary="Retrieve specific lecture analysis by ID",
)
def get_analysis_by_id(
    analysis_id: UUID,
    current_user: User = Depends(get_current_user),
    service: AnalysisService = Depends(get_analysis_service),
) -> LectureAnalysisResponse:
    analysis = service.get_owned_analysis(user_id=current_user.id, analysis_id=analysis_id)
    return LectureAnalysisResponse.model_validate(analysis)


@router.post(
    "/sources/{source_id}/analyze",
    response_model=PlaylistAnalysisStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Start playlist-level cross-lecture analysis",
)
def start_playlist_analysis(
    source_id: UUID,
    background_tasks: BackgroundTasks,
    payload: PlaylistAnalyzeRequest | None = None,
    current_user: User = Depends(get_current_user),
    service: AnalysisService = Depends(get_analysis_service),
) -> PlaylistAnalysisStartResponse:
    analysis, job = service.start_playlist_analysis(
        user_id=current_user.id,
        source_id=source_id,
        payload=payload or PlaylistAnalyzeRequest(),
        background_tasks=background_tasks,
    )
    return PlaylistAnalysisStartResponse(
        analysis=PlaylistAnalysisResponse.model_validate(analysis),
        job=ProcessingJobResponse.model_validate(job),
    )


@router.get(
    "/sources/{source_id}/analysis",
    response_model=PlaylistAnalysisResponse,
    summary="Retrieve latest playlist-level analysis",
)
def get_playlist_analysis(
    source_id: UUID,
    current_user: User = Depends(get_current_user),
    service: AnalysisService = Depends(get_analysis_service),
) -> PlaylistAnalysisResponse:
    analysis = service.get_latest_playlist_analysis(
        user_id=current_user.id,
        source_id=source_id,
    )
    return PlaylistAnalysisResponse.model_validate(analysis)
