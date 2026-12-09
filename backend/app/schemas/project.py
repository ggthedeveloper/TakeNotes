"""Project request and response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProjectCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    source_type: str | None = Field(default=None, max_length=32)
    source_url: str | None = Field(default=None, max_length=1024)


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    description: str | None
    status: str
    source_type: str | None
    source_url: str | None
    is_demo: bool = False
    demo_key: str | None = None
    created_at: datetime
    updated_at: datetime
