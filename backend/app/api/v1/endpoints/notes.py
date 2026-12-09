"""Phase 4 Intelligent Notes Generation, Editing, Versioning, and Coverage endpoints."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status

from app.api.dependencies import get_current_user, get_notes_service
from app.db.models.user import User
from app.middleware.rate_limit import enforce_ingestion_rate_limit
from app.notes.schemas import NotesCoverageReport
from app.schemas.common import PaginatedResponse
from app.schemas.notes import (
    NotesDocumentResponse,
    NotesDocumentVersionResponse,
    NotesGenerateRequest,
    NotesGenerationJobResponse,
    NotesRegenerateRequest,
    NotesRestoreVersionRequest,
    NotesStartResponse,
    NotesUpdateRequest,
)
from app.services.notes_service import NotesService

router = APIRouter(tags=["Intelligent Notes Generation"])


@router.get(
    "/notes",
    response_model=PaginatedResponse[NotesDocumentResponse],
    summary="List all generated notes documents for the authenticated user",
)
def list_all_user_notes(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: NotesService = Depends(get_notes_service),
) -> PaginatedResponse[NotesDocumentResponse]:
    items, total = service.list_user_notes(
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[NotesDocumentResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/lectures/{lecture_id}/notes",
    response_model=NotesStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Generate structured notes for an analyzed lecture",
)
def start_lecture_notes_generation(
    lecture_id: UUID,
    background_tasks: BackgroundTasks,
    payload: NotesGenerateRequest | None = None,
    current_user: User = Depends(get_current_user),
    service: NotesService = Depends(get_notes_service),
) -> NotesStartResponse:
    document, job = service.start_lecture_notes(
        user_id=current_user.id,
        lecture_id=lecture_id,
        payload=payload or NotesGenerateRequest(),
        background_tasks=background_tasks,
    )
    return NotesStartResponse(
        document=NotesDocumentResponse.model_validate(document),
        job=NotesGenerationJobResponse.model_validate(job),
    )


@router.get(
    "/lectures/{lecture_id}/notes",
    response_model=PaginatedResponse[NotesDocumentResponse],
    summary="List generated notes documents for a lecture",
)
def list_lecture_notes(
    lecture_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: NotesService = Depends(get_notes_service),
) -> PaginatedResponse[NotesDocumentResponse]:
    items, total = service.list_lecture_notes(
        user_id=current_user.id,
        lecture_id=lecture_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[NotesDocumentResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/sources/{source_id}/notes",
    response_model=NotesStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Generate combined playlist notes preserving teaching sequence",
)
def start_playlist_notes_generation(
    source_id: UUID,
    background_tasks: BackgroundTasks,
    payload: NotesGenerateRequest | None = None,
    current_user: User = Depends(get_current_user),
    service: NotesService = Depends(get_notes_service),
) -> NotesStartResponse:
    document, job = service.start_playlist_notes(
        user_id=current_user.id,
        source_id=source_id,
        payload=payload or NotesGenerateRequest(),
        background_tasks=background_tasks,
    )
    return NotesStartResponse(
        document=NotesDocumentResponse.model_validate(document),
        job=NotesGenerationJobResponse.model_validate(job),
    )


@router.get(
    "/sources/{source_id}/notes",
    response_model=PaginatedResponse[NotesDocumentResponse],
    summary="List generated notes documents for a source or playlist",
)
def list_source_notes(
    source_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: NotesService = Depends(get_notes_service),
) -> PaginatedResponse[NotesDocumentResponse]:
    items, total = service.list_source_notes(
        user_id=current_user.id,
        source_id=source_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[NotesDocumentResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/notes/jobs/{job_id}",
    response_model=NotesGenerationJobResponse,
    summary="Inspect progress and token usage for a notes generation job",
)
def get_notes_generation_job(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    service: NotesService = Depends(get_notes_service),
) -> NotesGenerationJobResponse:
    job = service.get_owned_job(job_id=job_id, user_id=current_user.id)
    return NotesGenerationJobResponse.model_validate(job)


@router.get(
    "/notes/{document_id}",
    response_model=NotesDocumentResponse,
    summary="Retrieve a structured notes document",
)
def get_notes_document(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    service: NotesService = Depends(get_notes_service),
) -> NotesDocumentResponse:
    doc = service.get_owned_document(document_id=document_id, user_id=current_user.id)
    return NotesDocumentResponse.model_validate(doc)


@router.patch(
    "/notes/{document_id}",
    response_model=NotesDocumentResponse,
    summary="Save structured edits to a notes document with optimistic locking",
)
def update_notes_document(
    document_id: UUID,
    payload: NotesUpdateRequest,
    current_user: User = Depends(get_current_user),
    service: NotesService = Depends(get_notes_service),
) -> NotesDocumentResponse:
    doc = service.update_document(
        user_id=current_user.id,
        document_id=document_id,
        payload=payload,
    )
    return NotesDocumentResponse.model_validate(doc)


@router.post(
    "/notes/{document_id}/regenerate",
    response_model=NotesStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Regenerate notes for an existing document with updated mode or language",
)
def regenerate_notes_document(
    document_id: UUID,
    background_tasks: BackgroundTasks,
    payload: NotesRegenerateRequest | None = None,
    current_user: User = Depends(get_current_user),
    service: NotesService = Depends(get_notes_service),
) -> NotesStartResponse:
    document, job = service.regenerate_notes(
        user_id=current_user.id,
        document_id=document_id,
        payload=payload or NotesRegenerateRequest(),
        background_tasks=background_tasks,
    )
    return NotesStartResponse(
        document=NotesDocumentResponse.model_validate(document),
        job=NotesGenerationJobResponse.model_validate(job),
    )


@router.get(
    "/notes/{document_id}/versions",
    response_model=list[NotesDocumentVersionResponse],
    summary="List immutable version snapshots for a notes document",
)
def list_notes_document_versions(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    service: NotesService = Depends(get_notes_service),
) -> list[NotesDocumentVersionResponse]:
    versions = service.list_versions(user_id=current_user.id, document_id=document_id)
    return [NotesDocumentVersionResponse.model_validate(v) for v in versions]


@router.post(
    "/notes/{document_id}/restore",
    response_model=NotesDocumentResponse,
    summary="Restore a notes document to an earlier immutable version",
)
def restore_notes_document_version(
    document_id: UUID,
    payload: NotesRestoreVersionRequest,
    current_user: User = Depends(get_current_user),
    service: NotesService = Depends(get_notes_service),
) -> NotesDocumentResponse:
    doc = service.restore_version(
        user_id=current_user.id,
        document_id=document_id,
        version_number=payload.version_number,
    )
    return NotesDocumentResponse.model_validate(doc)


@router.get(
    "/notes/{document_id}/coverage",
    response_model=NotesCoverageReport,
    summary="Retrieve the Phase 3 coverage and grounding validation report",
)
def get_notes_document_coverage(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    service: NotesService = Depends(get_notes_service),
) -> NotesCoverageReport:
    return service.get_coverage_report(user_id=current_user.id, document_id=document_id)
