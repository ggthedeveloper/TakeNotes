"""API request and response schemas for Phase 4 Intelligent Notes Generation."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.notes.schemas import (
    CustomGenerationOptions,
    LectureNotesDocument,
    NotesGenerationMode,
)
from app.understanding.schemas import OutputLanguage


class NotesGenerateRequest(BaseModel):
    """Trigger notes generation for an analyzed lecture or playlist."""

    generation_mode: NotesGenerationMode = "detailed"
    language: OutputLanguage = "en"
    provider: str | None = None
    model: str | None = None
    custom_options: CustomGenerationOptions | None = None
    title: str | None = Field(default=None, min_length=1, max_length=300)


class NotesRegenerateRequest(BaseModel):
    """Regenerate an existing notes document with optional mode/language overrides."""

    generation_mode: NotesGenerationMode | None = None
    language: OutputLanguage | None = None
    provider: str | None = None
    model: str | None = None
    custom_options: CustomGenerationOptions | None = None


class NotesUpdateRequest(BaseModel):
    """Persist structured edits to a notes document with optimistic concurrency check."""

    expected_version: int = Field(..., ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=300)
    document_content: LectureNotesDocument
    change_summary: str = Field(default="Manual edit", min_length=1, max_length=200)


class NotesRestoreVersionRequest(BaseModel):
    """Restore a notes document to an earlier immutable version."""

    version_number: int = Field(..., ge=1)


class NotesDocumentResponse(BaseModel):
    """Public serialization of a NotesDocument record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    lecture_id: UUID | None
    source_id: UUID | None
    analysis_id: UUID | None
    title: str
    generation_mode: str
    language: str
    status: str
    document_content: dict[str, Any] | None
    coverage_report: dict[str, Any] | None
    version: int
    created_at: datetime
    updated_at: datetime


class NotesDocumentVersionResponse(BaseModel):
    """Public serialization of an immutable version snapshot."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    version_number: int
    change_summary: str
    document_content: dict[str, Any]
    coverage_report: dict[str, Any] | None
    created_at: datetime


class NotesGenerationJobResponse(BaseModel):
    """Public serialization of a NotesGenerationJob record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    document_id: UUID
    provider: str
    model: str
    status: str
    progress: int
    attempts: int
    max_attempts: int
    execution_mode: str
    error_code: str | None
    error_message: str | None
    token_usage: dict[str, Any]
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class NotesStartResponse(BaseModel):
    """Response returned when asynchronous notes generation starts."""

    document: NotesDocumentResponse
    job: NotesGenerationJobResponse
