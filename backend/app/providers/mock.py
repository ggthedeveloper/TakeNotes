"""Deterministic mock AI providers for Phase 1 verification and automated tests."""

import asyncio
import hashlib
from types import UnionType
from typing import Any, Literal, Union, get_args, get_origin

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
    TranscriptionSegment,
    VisionAnalysisRequest,
    VisionAnalysisResponse,
)
from app.providers.exceptions import ProviderResponseError, ProviderTransientError
from app.providers.interfaces.base import (
    BaseEmbeddingProvider,
    BaseLLMProvider,
    BaseTranscriptionProvider,
    BaseVisionProvider,
    RetryPolicy,
    execute_with_resilience,
)


class _FaultSimulationMixin:
    """Optional delay and transient-error injection for resilience testing."""

    def __init__(
        self,
        *,
        simulated_delay_seconds: float = 0.0,
        transient_failures_before_success: int = 0,
    ) -> None:
        self.simulated_delay_seconds = simulated_delay_seconds
        self.remaining_transient_failures = transient_failures_before_success
        self.attempt_count = 0

    async def _simulate_work(self, *, provider_name: str, model: str) -> None:
        self.attempt_count += 1
        if self.simulated_delay_seconds > 0:
            await asyncio.sleep(self.simulated_delay_seconds)
        if self.remaining_transient_failures > 0:
            self.remaining_transient_failures -= 1
            raise ProviderTransientError(
                "Simulated transient provider failure.",
                provider=provider_name,
                model=model,
            )


class MockLLMProvider(_FaultSimulationMixin, BaseLLMProvider):
    """Mock LLM provider implementing text and structured generation."""

    provider_name = "mock"

    def __init__(
        self,
        *,
        default_model: str = "mock-lecture-v1",
        retry_policy: RetryPolicy | None = None,
        simulated_delay_seconds: float = 0.0,
        transient_failures_before_success: int = 0,
    ) -> None:
        BaseLLMProvider.__init__(self, default_model=default_model, retry_policy=retry_policy)
        _FaultSimulationMixin.__init__(
            self,
            simulated_delay_seconds=simulated_delay_seconds,
            transient_failures_before_success=transient_failures_before_success,
        )

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        model = self.resolve_model(request.model)

        async def _op() -> LLMGenerationResponse:
            await self._simulate_work(provider_name=self.provider_name, model=model)
            content = f"[mock:{model}] {request.prompt.strip()}"
            prompt_tokens = max(1, len(request.prompt.split()))
            completion_tokens = max(1, len(content.split()))
            return LLMGenerationResponse(
                provider=self.provider_name,
                model=model,
                content=content,
                usage={
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                },
                finish_reason="stop",
            )

        return await execute_with_resilience(
            _op,
            provider_name=self.provider_name,
            model=model,
            policy=self.retry_policy,
        )

    def _synthesize_value(self, annotation: Any, field_name: str, model: str) -> Any:
        origin = get_origin(annotation)
        args = get_args(annotation)

        if origin in (Union, UnionType):
            non_none = [a for a in args if a is not type(None)]
            if non_none:
                return self._synthesize_value(non_none[0], field_name, model)
            return None
        if origin is Literal and args:
            return args[0]
        if annotation is str:
            return f"mock-{field_name}"
        if annotation is int:
            return 1
        if annotation is float:
            return 1.0
        if annotation is bool:
            return True
        if origin is list:
            item_type = args[0] if args else str
            return [self._synthesize_value(item_type, field_name, model)]
        if origin is dict:
            return {"key": "value"}
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            return self._synthesize_model(annotation, model).model_dump()
        raise ProviderResponseError(
            f"Mock structured output cannot synthesize field '{field_name}'.",
            provider=self.provider_name,
            model=model,
        )

    def _synthesize_model(self, schema_cls: type[BaseModel], model: str) -> BaseModel:
        sample_payload: dict[str, Any] = {}
        for field_name, field_info in schema_cls.model_fields.items():
            if not field_info.is_required():
                if field_info.default_factory is not None:
                    sample_payload[field_name] = field_info.default_factory()  # type: ignore[call-arg]
                else:
                    sample_payload[field_name] = field_info.default
                continue
            sample_payload[field_name] = self._synthesize_value(
                field_info.annotation, field_name, model
            )
        return schema_cls.model_validate(sample_payload)

    async def generate_structured_with_usage(
        self,
        request: StructuredGenerationRequest,
    ) -> StructuredGenerationResponse:
        model = self.resolve_model(request.model)

        async def _op() -> StructuredGenerationResponse:
            await self._simulate_work(provider_name=self.provider_name, model=model)
            mock_payload = request.metadata.get("mock_output")
            if isinstance(mock_payload, dict):
                output = request.output_schema.model_validate(mock_payload)
            else:
                output = self._synthesize_model(request.output_schema, model)
            prompt_tokens = max(1, len(request.prompt.split()))
            completion_tokens = max(1, len(output.model_dump_json().split()))
            return StructuredGenerationResponse(
                provider=self.provider_name,
                model=model,
                output=output,
                usage={
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                },
            )

        return await execute_with_resilience(
            _op,
            provider_name=self.provider_name,
            model=model,
            policy=self.retry_policy,
        )

    async def generate_structured(self, request: StructuredGenerationRequest) -> BaseModel:
        return (await self.generate_structured_with_usage(request)).output

    def get_model_info(self, model: str | None = None) -> ModelInfo:
        resolved = self.resolve_model(model)
        return ModelInfo(
            provider=self.provider_name,
            model=resolved,
            capabilities=["llm", "structured_output"],
            context_window=32768,
            supports_structured_output=True,
            is_mock=True,
        )


class MockEmbeddingProvider(_FaultSimulationMixin, BaseEmbeddingProvider):
    """Mock embedding provider producing deterministic normalized vectors."""

    provider_name = "mock"
    dimensions = 8
    model_version = "mock-v1"

    def __init__(
        self,
        *,
        default_model: str = "mock-embed-v1",
        retry_policy: RetryPolicy | None = None,
        simulated_delay_seconds: float = 0.0,
        transient_failures_before_success: int = 0,
    ) -> None:
        BaseEmbeddingProvider.__init__(
            self, default_model=default_model, retry_policy=retry_policy
        )
        _FaultSimulationMixin.__init__(
            self,
            simulated_delay_seconds=simulated_delay_seconds,
            transient_failures_before_success=transient_failures_before_success,
        )

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        model = self.resolve_model(request.model)

        async def _op() -> EmbeddingResponse:
            await self._simulate_work(provider_name=self.provider_name, model=model)
            vectors: list[list[float]] = []
            for text in request.texts:
                payload = f"{request.input_type}:{text}".encode()
                digest = hashlib.sha256(payload).digest()
                raw = [digest[i] / 255.0 + 1e-6 for i in range(self.dimensions)]
                norm = sum(v * v for v in raw) ** 0.5
                normalized = [round(v / norm, 6) for v in raw]
                vectors.append(normalized)
            return EmbeddingResponse(
                provider=self.provider_name,
                model=model,
                embeddings=vectors,
                dimensions=self.dimensions,
                model_version="mock-v1",
                normalized=True,
            )

        return await execute_with_resilience(
            _op,
            provider_name=self.provider_name,
            model=model,
            policy=self.retry_policy,
        )


class MockTranscriptionProvider(_FaultSimulationMixin, BaseTranscriptionProvider):
    """Mock speech-to-text provider for Phase 1 testing."""

    provider_name = "mock"

    def __init__(
        self,
        *,
        default_model: str = "mock-whisper-v1",
        retry_policy: RetryPolicy | None = None,
        simulated_delay_seconds: float = 0.0,
        transient_failures_before_success: int = 0,
    ) -> None:
        BaseTranscriptionProvider.__init__(
            self, default_model=default_model, retry_policy=retry_policy
        )
        _FaultSimulationMixin.__init__(
            self,
            simulated_delay_seconds=simulated_delay_seconds,
            transient_failures_before_success=transient_failures_before_success,
        )

    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResponse:
        model = self.resolve_model(request.model)
        language = request.language or "en"

        async def _op() -> TranscriptionResponse:
            await self._simulate_work(provider_name=self.provider_name, model=model)
            segment_text = f"Mock transcription segment for {request.audio_uri}"
            return TranscriptionResponse(
                provider=self.provider_name,
                model=model,
                text=segment_text,
                language=language,
                segments=[
                    TranscriptionSegment(
                        start_seconds=0.0,
                        end_seconds=5.0,
                        text=segment_text,
                    )
                ],
            )

        return await execute_with_resilience(
            _op,
            provider_name=self.provider_name,
            model=model,
            policy=self.retry_policy,
        )


class MockVisionProvider(_FaultSimulationMixin, BaseVisionProvider):
    """Mock vision provider for slide and diagram analysis testing."""

    provider_name = "mock"

    def __init__(
        self,
        *,
        default_model: str = "mock-vision-v1",
        retry_policy: RetryPolicy | None = None,
        simulated_delay_seconds: float = 0.0,
        transient_failures_before_success: int = 0,
    ) -> None:
        BaseVisionProvider.__init__(self, default_model=default_model, retry_policy=retry_policy)
        _FaultSimulationMixin.__init__(
            self,
            simulated_delay_seconds=simulated_delay_seconds,
            transient_failures_before_success=transient_failures_before_success,
        )

    async def analyze_image(self, request: VisionAnalysisRequest) -> VisionAnalysisResponse:
        model = self.resolve_model(request.model)

        async def _op() -> VisionAnalysisResponse:
            await self._simulate_work(provider_name=self.provider_name, model=model)
            return VisionAnalysisResponse(
                provider=self.provider_name,
                model=model,
                summary=f"Mock vision analysis of {request.image_uri} for prompt: {request.prompt}",
                detected_elements=["slide_title", "bullet_list"],
            )

        return await execute_with_resilience(
            _op,
            provider_name=self.provider_name,
            model=model,
            policy=self.retry_policy,
        )
