"""Phase 6 Document Studio & Multi-Format Export endpoints."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response, status

from app.api.dependencies import get_current_user, get_export_service, get_notes_service
from app.core.exceptions import BadRequestError
from app.db.models.user import User
from app.exports.schemas import ExportConfiguration
from app.middleware.rate_limit import enforce_export_rate_limit
from app.schemas.common import PaginatedResponse
from app.schemas.export import (
    DocumentExportResponse,
    ExportPreviewResponse,
    PlaylistExportRequest,
)
from app.services.export_service import ExportService
from app.services.notes_service import NotesService

router = APIRouter(prefix="/exports", tags=["Document Studio & Exports"])
sources_export_router = APIRouter(tags=["Document Studio & Exports"])


@router.post(
    "",
    response_model=DocumentExportResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_export_rate_limit)],
    summary="Create a multi-format document export job",
)
def create_export_job(
    payload: ExportConfiguration,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    service: ExportService = Depends(get_export_service),
) -> DocumentExportResponse:
    row = service.start_export(
        user_id=current_user.id,
        config=payload,
        background_tasks=background_tasks,
    )
    return DocumentExportResponse.model_validate(row)


@router.get(
    "",
    response_model=PaginatedResponse[DocumentExportResponse],
    summary="List authenticated user's export history",
)
def list_exports(
    document_id: UUID | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: ExportService = Depends(get_export_service),
) -> PaginatedResponse[DocumentExportResponse]:
    items, total = service.list_exports(
        user_id=current_user.id,
        document_id=document_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[DocumentExportResponse.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/preview",
    response_model=ExportPreviewResponse,
    summary="Generate a lightweight preview for the chosen export format",
)
def preview_export(
    payload: ExportConfiguration,
    current_user: User = Depends(get_current_user),
    service: ExportService = Depends(get_export_service),
) -> ExportPreviewResponse:
    return service.generate_preview(user_id=current_user.id, config=payload)


@router.post(
    "/cleanup",
    summary="Purge expired export files for the authenticated user",
)
def cleanup_expired_exports(
    current_user: User = Depends(get_current_user),
    service: ExportService = Depends(get_export_service),
) -> dict[str, int]:
    cleaned = service.cleanup_expired_exports(user_id=current_user.id)
    return {"cleaned": cleaned}


@router.get(
    "/{export_id}",
    response_model=DocumentExportResponse,
    summary="Retrieve export job status and validation metadata",
)
def get_export_status(
    export_id: UUID,
    current_user: User = Depends(get_current_user),
    service: ExportService = Depends(get_export_service),
) -> DocumentExportResponse:
    row = service.get_owned_export(export_id=export_id, user_id=current_user.id)
    return DocumentExportResponse.model_validate(row)


@router.get(
    "/{export_id}/download",
    summary="Download a completed export file securely",
)
def download_export(
    export_id: UUID,
    current_user: User = Depends(get_current_user),
    service: ExportService = Depends(get_export_service),
) -> Response:
    raw, filename, mime = service.download_export(
        export_id=export_id,
        user_id=current_user.id,
    )
    safe_name = "".join(c if c.isalnum() or c in "._-" else "_" for c in filename)
    return Response(
        content=raw,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete(
    "/{export_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an export record and its private file on disk",
)
def delete_export(
    export_id: UUID,
    current_user: User = Depends(get_current_user),
    service: ExportService = Depends(get_export_service),
) -> None:
    service.delete_export(export_id=export_id, user_id=current_user.id)


@sources_export_router.post(
    "/sources/{source_id}/exports",
    response_model=DocumentExportResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_export_rate_limit)],
    summary="Export the latest combined playlist notes document for a source",
)
def export_playlist_notes(
    source_id: UUID,
    payload: PlaylistExportRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    notes_service: NotesService = Depends(get_notes_service),
    service: ExportService = Depends(get_export_service),
) -> DocumentExportResponse:
    items, _ = notes_service.list_source_notes(user_id=current_user.id, source_id=source_id)
    target = next(
        (d for d in items if d.status == "completed" and d.lecture_id is None),
        next((d for d in items if d.status == "completed"), None),
    )
    if target is None:
        raise BadRequestError("No completed playlist or lecture notes document found to export.")
    cfg = ExportConfiguration(
        document_id=target.id,
        format=payload.format,  # type: ignore[arg-type]
        theme=payload.theme,  # type: ignore[arg-type]
        page_size=payload.page_size,  # type: ignore[arg-type]
        orientation=payload.orientation,  # type: ignore[arg-type]
        playlist_separate_lectures=payload.playlist_separate_lectures,
    )
    row = service.start_export(
        user_id=current_user.id,
        config=cfg,
        background_tasks=background_tasks,
    )
    return DocumentExportResponse.model_validate(row)
