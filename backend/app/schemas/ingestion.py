"""Pydantic v2 schemas for YouTube ingestion, transcripts, and processing jobs."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SourcePreviewRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=1024)
    include_playlist: bool = True


class LecturePreviewItem(BaseModel):
    youtube_video_id: str
    title: str
    description: str | None = None
    channel_name: str | None = None
    channel_id: str | None = None
    thumbnail_url: str | None = None
    duration_seconds: int | None = None
    published_at: datetime | None = None
    original_url: str
    playlist_position: int = 0
    availability_status: str = "available"


class SourcePreviewResponse(BaseModel):
    detected_type: Literal["video", "playlist", "video_and_playlist"]
    canonical_url: str
    youtube_video_id: str | None = None
    youtube_playlist_id: str | None = None
    title: str
    description: str | None = None
    channel_name: str | None = None
    channel_id: str | None = None
    thumbnail_url: str | None = None
    total_videos: int
    videos: list[LecturePreviewItem]


class SourceCreateRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=1024)
    project_id: UUID | None = None
    include_playlist: bool = True
    selected_video_ids: list[str] | None = None


class ManualSourceCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=2000)
    project_id: UUID | None = None
    new_project_title: str | None = Field(default=None, min_length=1, max_length=200)
    language: str = Field(default="en", min_length=2, max_length=32)
    transcript_text: str = Field(..., min_length=1)
    transcript_format: Literal["auto", "srt", "vtt", "text"] = "auto"


class LectureSelectionUpdateRequest(BaseModel):
    selected_video_ids: list[str] | None = None
    select_all: bool | None = None


class LectureResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_id: UUID
    youtube_video_id: str
    title: str
    description: str | None
    channel_name: str | None
    channel_id: str | None
    duration_seconds: int | None
    published_at: datetime | None
    original_url: str
    playlist_position: int
    thumbnail_url: str | None
    availability_status: str
    processing_status: str
    is_selected: bool
    has_transcript: bool = False
    has_uploaded_audio: bool = False
    created_at: datetime
    updated_at: datetime


class SourceSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID | None
    user_id: UUID
    source_type: str
    source_url: str
    original_url: str
    youtube_video_id: str | None
    youtube_playlist_id: str | None
    title: str
    description: str | None
    channel_name: str | None
    channel_id: str | None
    thumbnail_url: str | None
    total_videos: int
    file_sha256: str | None = None
    document_filename: str | None = None
    page_count: int | None = None
    duplicate_status: str | None = None
    duplicate_source_ids: list[UUID] = Field(default_factory=list)
    near_duplicate_source_ids: list[UUID] = Field(default_factory=list)
    ingestion_warnings: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class SourceDetailResponse(SourceSummaryResponse):
    lectures: list[LectureResponse]


class TranscriptAcquireRequest(BaseModel):
    language: str | None = Field(default=None, max_length=32)


class TranscriptSegmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sequence_number: int
    start_time: float
    end_time: float
    text: str


class TranscriptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    lecture_id: UUID
    language: str
    original_language: str | None
    source_method: str
    full_text: str
    status: str
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime
    segments: list[TranscriptSegmentResponse]


class ProcessingJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    source_id: UUID | None
    lecture_id: UUID | None
    job_type: str
    status: str
    progress: int
    attempts: int
    max_attempts: int
    execution_mode: str
    error_code: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
