"""API request and response schemas for Phase 5 Handwriting Engine & Rendering."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.handwriting.renderer import HandwritingRenderConfig

HandwritingLanguage = Literal["en", "hi", "hinglish"]


class ReadyMadeFontResponse(BaseModel):
    """Public metadata for a license-verified ready-made handwriting font."""

    font_id: str
    font_name: str
    font_category: str
    license_name: str
    attribution: str
    supported_languages: list[str]
    supported_glyphs: int
    supports_devanagari: bool
    supports_math_symbols: bool
    preview_image: str
    is_active: bool


class HandwritingProfileCreateRequest(BaseModel):
    profile_name: str = Field(..., min_length=2, max_length=160)
    language: HandwritingLanguage = "en"


class HandwritingProfileUpdateRequest(BaseModel):
    profile_name: str | None = Field(default=None, min_length=2, max_length=160)
    is_approved: bool | None = None


class HandwritingGlyphUpdateRequest(BaseModel):
    character: str = Field(..., min_length=1, max_length=16)
    is_verified: bool = True


class HandwritingGlyphResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    profile_id: UUID
    character: str
    variant_index: int
    bbox: dict[str, Any]
    confidence: float
    is_verified: bool
    created_at: datetime


class HandwritingProfileVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    profile_id: UUID
    version_number: int
    glyph_coverage: dict[str, Any] | None
    created_at: datetime


class HandwritingProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    profile_name: str
    language: str
    generation_status: str
    glyph_coverage: dict[str, Any]
    current_version: int
    is_approved: bool
    created_at: datetime
    updated_at: datetime


class HandwritingJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    profile_id: UUID | None
    document_id: UUID | None
    render_id: UUID | None
    job_type: str
    status: str
    progress: int
    execution_mode: str
    error_code: str | None
    error_message: str | None
    result_metadata: dict[str, Any]
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ProfilePreviewRequest(BaseModel):
    sample_text: str | None = Field(default=None, max_length=600)


class ProfilePreviewResponse(BaseModel):
    preview_base64: str
    missing_characters: list[str]
    coverage_ratio: float
    warnings: list[str]


class HandwrittenRenderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    document_id: UUID
    profile_id: UUID | None
    font_id: str
    status: str
    page_count: int
    render_config: dict[str, Any]
    fallback_report: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class HandwrittenRenderStartResponse(BaseModel):
    render: HandwrittenRenderResponse
    job: HandwritingJobResponse


class GenerateFontStartResponse(BaseModel):
    profile: HandwritingProfileResponse
    job: HandwritingJobResponse


class SampleUploadResponse(BaseModel):
    profile: HandwritingProfileResponse
    glyphs: list[HandwritingGlyphResponse]
    sample_quality_score: float
    sharpness_score: float
    missing_characters: list[str]
    warnings: list[str]


class RenderRequest(BaseModel):
    config: HandwritingRenderConfig = Field(default_factory=HandwritingRenderConfig)
