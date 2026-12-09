"""Pydantic schemas for Offline Demo initialization, reset, and status."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas.auth import UserResponse
from app.schemas.project import ProjectResponse


class DemoLectureSummary(BaseModel):
    id: UUID
    title: str
    playlist_position: int
    duration_seconds: int | None
    analysis_id: UUID | None
    notes_document_id: UUID | None


class DemoWorkspaceResponse(BaseModel):
    initialized: bool
    is_demo_fixture: bool = True
    disclaimer: str = (
        "Offline Demo Mode uses deterministic local fixtures. "
        "Sample lectures, analyses, and notes were not processed by a live external AI model."
    )
    project: ProjectResponse | None = None
    source_id: UUID | None = None
    playlist_analysis_id: UUID | None = None
    combined_notes_document_id: UUID | None = None
    lectures: list[DemoLectureSummary] = []
    seeded_at: datetime | None = None


class DemoSessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse
    demo: DemoWorkspaceResponse
