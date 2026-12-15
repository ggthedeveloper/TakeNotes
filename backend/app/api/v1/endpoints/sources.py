"""YouTube source preview, creation, listing, selection, and deletion endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_ingestion_service
from app.core.config import Settings, get_settings
from app.db.models.user import User
from app.middleware.rate_limit import enforce_ingestion_rate_limit
from app.providers.registry import ProviderRegistry
from app.rag.indexer import RAGIndexService, ensure_rag_fts_schema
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


async def _auto_index_manual_source(
    db: Session,
    settings: Settings,
    user_id: UUID,
    source,
) -> None:
    try:
        ensure_rag_fts_schema(db)
        emb = ProviderRegistry(settings).get_embedding(settings.RAG_EMBEDDING_PROVIDER)
        indexer = RAGIndexService()
        for lec in source.lectures:
            await indexer.index_lecture(
                db,
                user_id=user_id,
                lecture_id=lec.id,
                embedding_provider=emb,
            )
    except Exception:
        # Manual ingestion must still succeed even if optional embedding provider is unavailable.
        pass


@router.post(
    "/manual",
    response_model=SourceDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Create an offline lecture source directly from manual transcript text",
)
async def create_manual_source(
    payload: ManualSourceCreateRequest,
    current_user: User = Depends(get_current_user),
    service: IngestionService = Depends(get_ingestion_service),
    settings: Settings = Depends(get_settings),
) -> SourceDetailResponse:
    source = service.create_manual_source(user_id=current_user.id, payload=payload)
    await _auto_index_manual_source(service.db, settings, current_user.id, source)
    return serialize_source_detail(source)


@router.post(
    "/manual/upload",
    response_model=SourceDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Create an offline source from an uploaded .pdf, .srt, .vtt, or .txt file",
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
    settings: Settings = Depends(get_settings),
) -> SourceDetailResponse:
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    is_pdf_upload = (
        transcript_format.strip().lower() == "pdf"
        or (file.filename or "").strip().lower().endswith(".pdf")
        or content_type in {"application/pdf", "application/x-pdf"}
    )
    if is_pdf_upload and content_type and content_type not in {
        "application/pdf",
        "application/x-pdf",
        "application/octet-stream",
    }:
        from app.core.exceptions import BadRequestError

        raise BadRequestError(
            f"Unsupported MIME type '{content_type}' for PDF upload."
        )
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
    await _auto_index_manual_source(service.db, settings, current_user.id, source)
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
