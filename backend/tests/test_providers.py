"""Tests for AI provider abstraction, registry, mock provider, and API."""

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import Settings
from app.providers.contracts import (
    EmbeddingRequest,
    LLMGenerationRequest,
    StructuredGenerationRequest,
    TranscriptionRequest,
    VisionAnalysisRequest,
)
from app.providers.exceptions import (
    ProviderConfigurationError,
    ProviderTimeoutError,
    ProviderTransientError,
    ProviderUnavailableError,
)
from app.providers.interfaces.base import RetryPolicy
from app.providers.mock import MockLLMProvider
from app.providers.registry import ProviderRegistry


class _NoteOutline(BaseModel):
    title: str
    concepts: list[str]


def test_providers_endpoint_never_exposes_secrets(client: TestClient) -> None:
    response = client.get("/api/v1/providers")
    assert response.status_code == 200
    payload_text = response.text
    assert "AIzaTestFakeSecretValueShouldNeverAppear" not in payload_text

    data = response.json()
    assert data["default_provider"] == "mock"
    assert data["default_model"] == "mock-lecture-v1"
    names = {item["name"]: item for item in data["providers"]}
    assert set(names.keys()) == {
        "mock",
        "openai_whisper",
        "local_whisper",
        "gemini",
        "openai",
        "anthropic",
        "openrouter",
        "ollama",
    }
    assert names["mock"]["is_implemented"] is True
    assert names["mock"]["is_configured"] is True
    assert names["gemini"]["is_configured"] is True
    assert names["gemini"]["is_implemented"] is True
    assert names["openai"]["is_configured"] is False


def test_provider_registry_resolution_and_validation(test_settings: Settings) -> None:
    registry = ProviderRegistry(test_settings)
    registered = registry.list_registered_providers()
    assert "mock" in registered["llm"]
    assert "gemini" in registered["llm"]
    assert "openai" in registered["llm"]
    assert "anthropic" in registered["llm"]
    assert "openrouter" in registered["llm"]
    assert "ollama" in registered["llm"]
    assert "mock" in registered["embedding"]
    assert "mock" in registered["transcription"]
    assert "mock" in registered["vision"]

    llm = registry.get_llm("mock", "custom-mock-model")
    assert llm.get_model_info().model == "custom-mock-model"
    assert llm.get_model_info().is_mock is True

    # Configured key resolves Gemini adapter
    gemini = registry.get_llm("gemini")
    assert gemini.provider_name == "gemini"
    assert gemini.get_model_info().supports_structured_output is True

    # Missing API key raises ProviderConfigurationError
    with pytest.raises(ProviderConfigurationError):
        registry.get_llm("openai")

    # Unregistered embedding adapter raises ProviderUnavailableError
    with pytest.raises(ProviderUnavailableError):
        registry.get_embedding("gemini")


@pytest.mark.asyncio
async def test_mock_provider_capabilities() -> None:
    registry = ProviderRegistry(Settings(APP_ENV="test"))

    llm = registry.get_llm("mock")
    llm_resp = await llm.generate(LLMGenerationRequest(prompt="Explain eigenvalues"))
    assert llm_resp.provider == "mock"
    assert llm_resp.model == "mock-lecture-v1"
    assert "Explain eigenvalues" in llm_resp.content

    structured = await llm.generate_structured(
        StructuredGenerationRequest(prompt="Outline", output_schema=_NoteOutline)
    )
    assert isinstance(structured, _NoteOutline)
    assert structured.title == "mock-title"

    embedder = registry.get_embedding("mock")
    emb_resp = await embedder.embed(EmbeddingRequest(texts=["hello", "world"]))
    assert len(emb_resp.embeddings) == 2
    assert len(emb_resp.embeddings[0]) == emb_resp.dimensions

    transcriber = registry.get_transcription("mock")
    tr_resp = await transcriber.transcribe(
        TranscriptionRequest(audio_uri="s3://mock/lecture.mp3", language="en")
    )
    assert tr_resp.provider == "mock"
    assert len(tr_resp.segments) == 1

    vision = registry.get_vision("mock")
    vis_resp = await vision.analyze_image(
        VisionAnalysisRequest(image_uri="frame_001.png", prompt="Read equation")
    )
    assert vis_resp.provider == "mock"
    assert "frame_001.png" in vis_resp.summary


@pytest.mark.asyncio
async def test_provider_retry_and_timeout_without_model_substitution() -> None:
    # Transient failures recover within retry budget and preserve requested model
    flaky_llm = MockLLMProvider(
        default_model="pinned-model-v1",
        retry_policy=RetryPolicy(
            timeout_seconds=1.0,
            max_retries=2,
            initial_backoff_seconds=0.01,
        ),
        transient_failures_before_success=2,
    )
    resp = await flaky_llm.generate(LLMGenerationRequest(prompt="Test retry"))
    assert flaky_llm.attempt_count == 3
    assert resp.model == "pinned-model-v1"

    # Exhausting retries raises ProviderTransientError rather than substituting model
    failing_llm = MockLLMProvider(
        default_model="pinned-model-v1",
        retry_policy=RetryPolicy(
            timeout_seconds=1.0,
            max_retries=1,
            initial_backoff_seconds=0.01,
        ),
        transient_failures_before_success=5,
    )
    with pytest.raises(ProviderTransientError):
        await failing_llm.generate(LLMGenerationRequest(prompt="Fail cleanly"))

    # Exceeding timeout raises ProviderTimeoutError
    slow_llm = MockLLMProvider(
        default_model="pinned-model-v1",
        retry_policy=RetryPolicy(timeout_seconds=0.02, max_retries=0),
        simulated_delay_seconds=0.2,
    )
    with pytest.raises(ProviderTimeoutError):
        await slow_llm.generate(LLMGenerationRequest(prompt="Timeout"))
