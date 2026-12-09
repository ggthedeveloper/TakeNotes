"""Abstract provider interfaces, timeout handling, and transient retry policy."""

import asyncio
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypeVar

from pydantic import BaseModel

from app.providers.contracts import (
    EmbeddingRequest,
    EmbeddingResponse,
    LLMGenerationRequest,
    LLMGenerationResponse,
    ModelInfo,
    StructuredGenerationRequest,
    StructuredGenerationResponse,
    TranscriptionRequest,
    TranscriptionResponse,
    VisionAnalysisRequest,
    VisionAnalysisResponse,
)
from app.providers.exceptions import ProviderTimeoutError, ProviderTransientError

T = TypeVar("T")
SchemaT = TypeVar("SchemaT", bound=BaseModel)


@dataclass(frozen=True)
class RetryPolicy:
    """Retry and timeout settings applied consistently across provider calls."""

    timeout_seconds: float = 30.0
    max_retries: int = 2
    initial_backoff_seconds: float = 0.25
    backoff_multiplier: float = 2.0


async def execute_with_resilience[T](
    operation: Callable[[], Awaitable[T]],
    *,
    provider_name: str,
    model: str | None,
    policy: RetryPolicy,
) -> T:
    """Execute an async provider call with timeout and transient error retries.

    Never substitutes a different model or provider on failure.
    """
    attempt = 0
    backoff = policy.initial_backoff_seconds

    while True:
        try:
            return await asyncio.wait_for(operation(), timeout=policy.timeout_seconds)
        except TimeoutError as exc:
            raise ProviderTimeoutError(
                f"Provider '{provider_name}' timed out after {policy.timeout_seconds}s.",
                provider=provider_name,
                model=model,
            ) from exc
        except ProviderTransientError:
            if attempt >= policy.max_retries:
                raise
            attempt += 1
            await asyncio.sleep(backoff)
            backoff *= policy.backoff_multiplier


class BaseProvider(ABC):
    """Shared base contract for all AI providers."""

    provider_name: str

    def __init__(self, *, default_model: str, retry_policy: RetryPolicy | None = None) -> None:
        self.default_model = default_model
        self.retry_policy = retry_policy or RetryPolicy()

    def resolve_model(self, requested_model: str | None) -> str:
        """Select requested model or fall back to configured default model."""
        return requested_model or self.default_model


class BaseLLMProvider(BaseProvider, ABC):
    """Abstract interface for text and structured LLM generation."""

    @abstractmethod
    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        """Generate free-form text from a prompt."""

    @abstractmethod
    async def generate_structured(self, request: StructuredGenerationRequest) -> BaseModel:
        """Generate output conforming to a Pydantic schema."""

    async def generate_structured_with_usage(
        self,
        request: StructuredGenerationRequest,
    ) -> StructuredGenerationResponse:
        """Generate structured output along with token usage metadata."""
        output = await self.generate_structured(request)
        return StructuredGenerationResponse(
            provider=self.provider_name,
            model=self.resolve_model(request.model),
            output=output,
            usage={},
        )

    @abstractmethod
    def get_model_info(self, model: str | None = None) -> ModelInfo:
        """Return metadata for the specified or default model."""


class BaseEmbeddingProvider(BaseProvider, ABC):
    """Abstract interface for vector embedding generation."""

    @abstractmethod
    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Generate embedding vectors for input text chunks."""


class BaseTranscriptionProvider(BaseProvider, ABC):
    """Abstract interface for speech-to-text lecture transcription."""

    @abstractmethod
    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResponse:
        """Transcribe audio content into timestamped text."""


class BaseVisionProvider(BaseProvider, ABC):
    """Abstract interface for slide, chalkboard, and diagram understanding."""

    @abstractmethod
    async def analyze_image(self, request: VisionAnalysisRequest) -> VisionAnalysisResponse:
        """Analyze visual lecture content such as slides or diagrams."""
