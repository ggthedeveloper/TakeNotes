"""Typed input/output contracts for provider-independent AI operations."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class ModelInfo(BaseModel):
    """Metadata describing a model exposed by a provider."""

    provider: str
    model: str
    capabilities: list[str]
    context_window: int | None = None
    supports_structured_output: bool = False
    is_mock: bool = False


class LLMGenerationRequest(BaseModel):
    """Input contract for text generation."""

    prompt: str = Field(..., min_length=1)
    system_prompt: str | None = None
    model: str | None = None
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=1, le=32768)
    metadata: dict[str, Any] = Field(default_factory=dict)


class LLMGenerationResponse(BaseModel):
    """Output contract for text generation."""

    provider: str
    model: str
    content: str
    usage: dict[str, int] = Field(default_factory=dict)
    finish_reason: str = "stop"


class StructuredGenerationRequest(BaseModel):
    """Input contract for schema-constrained structured generation."""

    prompt: str = Field(..., min_length=1)
    system_prompt: str | None = None
    model: str | None = None
    output_schema: type[BaseModel]
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    metadata: dict[str, Any] = Field(default_factory=dict)


class StructuredGenerationResponse(BaseModel):
    """Output contract wrapping a validated Pydantic model and token usage."""

    provider: str
    model: str
    output: BaseModel
    usage: dict[str, int] = Field(default_factory=dict)


class EmbeddingRequest(BaseModel):
    """Input contract for vector embeddings."""

    texts: list[str] = Field(..., min_length=1)
    model: str | None = None
    input_type: Literal["passage", "query"] = "passage"


class EmbeddingResponse(BaseModel):
    """Output contract for vector embeddings."""

    provider: str
    model: str
    embeddings: list[list[float]]
    dimensions: int
    model_version: str = "1"
    normalized: bool = True


class TranscriptionRequest(BaseModel):
    """Input contract for speech-to-text transcription."""

    audio_uri: str = Field(..., min_length=1)
    language: str | None = None
    model: str | None = None


class TranscriptionSegment(BaseModel):
    """Timestamped transcript segment."""

    start_seconds: float
    end_seconds: float
    text: str


class TranscriptionResponse(BaseModel):
    """Output contract for speech-to-text transcription."""

    provider: str
    model: str
    text: str
    language: str
    segments: list[TranscriptionSegment] = Field(default_factory=list)


class VisionAnalysisRequest(BaseModel):
    """Input contract for image/frame understanding."""

    image_uri: str = Field(..., min_length=1)
    prompt: str = Field(..., min_length=1)
    model: str | None = None


class VisionAnalysisResponse(BaseModel):
    """Output contract for image/frame understanding."""

    provider: str
    model: str
    summary: str
    detected_elements: list[str] = Field(default_factory=list)
