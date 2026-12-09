"""Lecture transcript acquisition, subtitle upload, audio upload, and viewer endpoints."""

from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Query,
    Response,
    UploadFile,
    status,
)

from app.api.dependencies import get_current_user, get_ingestion_service
from app.db.models.user import User
from app.middleware.rate_limit import enforce_ingestion_rate_limit
from app.schemas.ingestion import (
    ProcessingJobResponse,
    TranscriptAcquireRequest,
    TranscriptResponse,
)
from app.services.ingestion_service import IngestionService

router = APIRouter(prefix="/lectures", tags=["Lectures & Transcripts"])


@router.post(
    "/{lecture_id}/transcript",
    response_model=ProcessingJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Request permitted transcript acquisition for a lecture",
)
def request_transcript(
    lecture_id: UUID,
    background_tasks: BackgroundTasks,
    payload: TranscriptAcquireRequest | None = None,
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> ProcessingJobResponse:
    job = service.request_transcript_acquisition(
        user_id=current_user.id,
        lecture_id=lecture_id,
        language=payload.language if payload else None,
        background_tasks=background_tasks,
    )
    return ProcessingJobResponse.model_validate(job)


@router.post(
    "/{lecture_id}/transcript/upload",
    response_model=TranscriptResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Upload and parse an SRT or VTT subtitle file",
)
async def upload_subtitle_file(
    lecture_id: UUID,
    file: UploadFile = File(...),
    language: str = Form(default="en"),
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> TranscriptResponse:
    raw_bytes = await file.read()
    transcript = service.upload_subtitle_transcript(
        user_id=current_user.id,
        lecture_id=lecture_id,
        raw_bytes=raw_bytes,
        filename=file.filename,
        language=language,
    )
    return TranscriptResponse.model_validate(transcript)


@router.post(
    "/{lecture_id}/audio",
    response_model=ProcessingJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Upload user-authorized audio for transcription",
)
async def upload_authorized_audio(
    lecture_id: UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    language: str | None = Form(default=None),
    user_authorized: bool = Form(default=False),
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> ProcessingJobResponse:
    raw_bytes = await file.read()
    job = service.upload_authorized_audio(
        user_id=current_user.id,
        lecture_id=lecture_id,
        raw_bytes=raw_bytes,
        filename=file.filename,
        language=language,
        user_authorized=user_authorized,
        background_tasks=background_tasks,
    )
    return ProcessingJobResponse.model_validate(job)


@router.get(
    "/{lecture_id}/transcript",
    response_model=TranscriptResponse,
    summary="Retrieve transcript and timestamped segments for a lecture",
)
def get_transcript(
    lecture_id: UUID,
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> TranscriptResponse:
    transcript = service.get_owned_transcript(lecture_id=lecture_id, user_id=current_user.id)
    return TranscriptResponse.model_validate(transcript)


@router.get(
    "/{lecture_id}/transcript/download",
    summary="Download transcript as TXT, SRT, or VTT",
)
def download_transcript(
    lecture_id: UUID,
    format: str = Query(default="txt", pattern="^(txt|srt|vtt)$"),
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> Response:
    content, media_type, filename = service.export_transcript(
        lecture_id=lecture_id,
        user_id=current_user.id,
        fmt=format,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
