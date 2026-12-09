"""Standardized transcript contracts."""

from datetime import UTC, datetime
from uuid import uuid4

from pydantic import BaseModel, Field


class TranscriptSegmentContract(BaseModel):
    """Timestamped transcript segment."""

    segment_id: str = Field(default_factory=lambda: str(uuid4()))
    sequence_number: int = Field(..., ge=1)
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., ge=0.0)
    text: str = Field(..., min_length=1)


class TranscriptContract(BaseModel):
    """Unified transcript output contract across all acquisition methods."""

    video_id: str
    language: str = "en"
    original_language: str | None = None
    transcript_text: str = ""
    segments: list[TranscriptSegmentContract] = Field(default_factory=list)
    source_method: str
    acquisition_status: str = "completed"
    failure_reason: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class TranscriptAvailability(BaseModel):
    """Describes whether a transcript source can supply captions for a video."""

    is_available: bool
    available_languages: list[str] = Field(default_factory=list)
    source_method: str
    reason: str | None = None
