"""API request and response schemas for Phase 3 Lecture & Playlist Analysis."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.ingestion import ProcessingJobResponse
from app.understanding.schemas import AnalysisDepth, OutputLanguage


class LectureAnalyzeRequest(BaseModel):
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=128)
    output_language: OutputLanguage = "en"
    analysis_depth: AnalysisDepth = "standard"
    max_chunk_tokens: int | None = Field(default=None, ge=200, le=16000)
    overlap_tokens: int | None = Field(default=None, ge=0, le=2000)
    max_retries: int | None = Field(default=None, ge=0, le=5)


class PlaylistAnalyzeRequest(BaseModel):
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=128)
    output_language: OutputLanguage = "en"


class AnalysisChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sequence_number: int
    start_time: float
    end_time: float
    estimated_tokens: int
    segment_ids: list[str]
    processing_status: str
    created_at: datetime


class LectureAnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    lecture_id: UUID
    user_id: UUID
    provider: str
    model: str
    output_language: str
    analysis_depth: str
    analysis_version: int
    status: str
    config_metadata: dict[str, Any]
    structured_output: dict[str, Any] | None
    token_usage: dict[str, Any]
    error_code: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
    chunks: list[AnalysisChunkResponse] = Field(default_factory=list)


class LectureAnalysisStartResponse(BaseModel):
    analysis: LectureAnalysisResponse
    job: ProcessingJobResponse


class PlaylistAnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_id: UUID
    user_id: UUID
    provider: str
    model: str
    output_language: str
    analysis_version: int
    status: str
    structured_output: dict[str, Any] | None
    token_usage: dict[str, Any]
    error_code: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class PlaylistAnalysisStartResponse(BaseModel):
    analysis: PlaylistAnalysisResponse
    job: ProcessingJobResponse
