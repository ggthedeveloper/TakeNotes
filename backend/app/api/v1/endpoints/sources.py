"""YouTube source preview, creation, listing, selection, and deletion endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status

from app.api.dependencies import get_current_user, get_ingestion_service
from app.db.models.user import User
from app.middleware.rate_limit import enforce_ingestion_rate_limit
from app.schemas.common import PaginatedResponse
from app.schemas.ingestion import (
    LectureSelectionUpdateRequest,
    ManualSourceCreateRequest,
    SourceCreateRequest,
    SourceDetailResponse,
    SourcePreviewRequest,
    SourcePreviewResponse,
    SourceSummaryResponse,
)
from app.services.ingestion_service import IngestionService, serialize_source_detail

router = APIRouter(prefix="/sources", tags=["Sources"])


@router.post(
    "/preview",
    response_model=SourcePreviewResponse,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Validate a YouTube URL and preview video or playlist metadata",
)
async def preview_source(
    payload: SourcePreviewRequest,
    _: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> SourcePreviewResponse:
    return await service.preview_url(
        url=payload.url,
        include_playlist=payload.include_playlist,
    )


@router.post(
    "/manual",
    response_model=SourceDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Create an offline lecture source directly from manual transcript text",
)
def create_manual_source(
    payload: ManualSourceCreateRequest,
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> SourceDetailResponse:
    source = service.create_manual_source(user_id=current_user.id, payload=payload)
    return serialize_source_detail(source)


@router.post(
    "/manual/upload",
    response_model=SourceDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Create an offline lecture source from an uploaded .srt, .vtt, or .txt transcript file",
)
async def create_manual_source_upload(
    title: str = Form(..., min_length=1, max_length=300),
    language: str = Form(default="en"),
    transcript_format: str = Form(default="auto"),
    description: str | None = Form(default=None),
    project_id: UUID | None = Form(default=None),
    new_project_title: str | None = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> SourceDetailResponse:
    raw_bytes = await file.read()
    source = service.create_manual_source_from_upload(
        user_id=current_user.id,
        title=title,
        description=description,
        project_id=project_id,
        new_project_title=new_project_title,
        language=language,
        transcript_format=transcript_format,
        raw_bytes=raw_bytes,
        filename=file.filename,
    )
    return serialize_source_detail(source)


@router.post(
    "",
    response_model=SourceDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Persist a validated YouTube video or playlist source",
)
async def create_source(
    payload: SourceCreateRequest,
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> SourceDetailResponse:
    source = await service.create_source(user_id=current_user.id, payload=payload)
    return serialize_source_detail(source)


@router.get(
    "",
    response_model=PaginatedResponse[SourceSummaryResponse],
    summary="List YouTube sources owned by the current user",
)
def list_sources(
    project_id: UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> PaginatedResponse[SourceSummaryResponse]:
    items, total = service.repo.list_sources_for_user(
        user_id=current_user.id,
        project_id=project_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[SourceSummaryResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{source_id}",
    response_model=SourceDetailResponse,
    summary="Get source details and ordered lectures",
)
def get_source(
    source_id: UUID,
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> SourceDetailResponse:
    source = service.get_owned_source(source_id=source_id, user_id=current_user.id)
    return serialize_source_detail(source)


@router.patch(
    "/{source_id}/selection",
    response_model=SourceDetailResponse,
    summary="Select or deselect lectures inside a source",
)
def update_source_selection(
    source_id: UUID,
    payload: LectureSelectionUpdateRequest,
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> SourceDetailResponse:
    source = service.update_selection(
        source_id=source_id,
        user_id=current_user.id,
        payload=payload,
    )
    return serialize_source_detail(source)


@router.delete(
    "/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an owned source, lectures, transcripts, and stored uploads",
)
def delete_source(
    source_id: UUID,
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
) -> Response:
    service.delete_owned_source(source_id=source_id, user_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
