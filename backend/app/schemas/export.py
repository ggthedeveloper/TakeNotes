"""API request and response schemas for Phase 6 Document Studio & Multi-Format Exports."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class DocumentExportResponse(BaseModel):
    """Public serialization of a DocumentExport (never exposes raw server paths)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    document_id: UUID
    format: str
    configuration: dict[str, Any]
    status: str
    progress: int
    execution_mode: str
    file_name: str | None
    mime_type: str | None
    file_size: int
    checksum: str | None
    page_count: int
    validation_report: dict[str, Any]
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
    expires_at: datetime | None


class ExportPreviewResponse(BaseModel):
    """Lightweight format preview returned before running a full archival export."""

    format: str
    mime_type: str
    content_text: str | None = None
    preview_base64: str | None = None
    page_count: int = 1
    warnings: list[str] = []


class PlaylistExportRequest(BaseModel):
    """Convenience playlist export request resolved against latest playlist notes document."""

    format: str = "pdf"
    theme: str = "academic"
    page_size: str = "A4"
    orientation: str = "portrait"
    playlist_separate_lectures: bool = False
