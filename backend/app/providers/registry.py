"""Central registry for provider-independent AI adapters."""

from collections.abc import Callable
from functools import lru_cache

from app.core.config import Settings, get_settings
from app.providers.config import validate_provider_credentials
from app.providers.embedding_local import DEFAULT_E5_MODEL, MultilingualE5EmbeddingProvider
from app.providers.exceptions import ProviderUnavailableError
from app.providers.interfaces.base import (
    BaseEmbeddingProvider,
    BaseLLMProvider,
    BaseTranscriptionProvider,
    BaseVisionProvider,
    RetryPolicy,
)
from app.providers.llm_adapters import (
    AnthropicLLMProvider,
    GeminiLLMProvider,
    OllamaLLMProvider,
    OpenAICompatibleLLMProvider,
)
from app.providers.mock import (
    MockEmbeddingProvider,
    MockLLMProvider,
    MockTranscriptionProvider,
    MockVisionProvider,
)
from app.providers.whisper_local import LocalWhisperProvider
from app.providers.whisper_openai import OpenAIWhisperProvider

LLMFactory = Callable[[str, RetryPolicy], BaseLLMProvider]
EmbeddingFactory = Callable[[str, RetryPolicy], BaseEmbeddingProvider]
TranscriptionFactory = Callable[[str, RetryPolicy], BaseTranscriptionProvider]
VisionFactory = Callable[[str, RetryPolicy], BaseVisionProvider]


class ProviderRegistry:
    """Registry decoupling business services from concrete AI provider adapters."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._llm_factories: dict[str, LLMFactory] = {}
        self._embedding_factories: dict[str, EmbeddingFactory] = {}
        self._transcription_factories: dict[str, TranscriptionFactory] = {}
        self._vision_factories: dict[str, VisionFactory] = {}
        self._register_builtin_adapters()

    def _default_retry_policy(self) -> RetryPolicy:
        return RetryPolicy(
            timeout_seconds=self._settings.AI_REQUEST_TIMEOUT_SECONDS,
            max_retries=self._settings.AI_MAX_RETRIES,
        )

    def _register_builtin_adapters(self) -> None:
        self.register_llm(
            "mock",
            lambda model, policy: MockLLMProvider(default_model=model, retry_policy=policy),
        )
        self.register_llm(
            "gemini",
            lambda model, policy: GeminiLLMProvider(
                api_key=self._settings.GEMINI_API_KEY,
                default_model=model,
                retry_policy=policy,
            ),
        )
        self.register_llm(
            "openai",
            lambda model, policy: OpenAICompatibleLLMProvider(
                provider_name="openai",
                api_key=self._settings.OPENAI_API_KEY,
                default_model=model,
                base_url="https://api.openai.com/v1",
                supports_json_schema=True,
                retry_policy=policy,
            ),
        )
        self.register_llm(
            "openrouter",
            lambda model, policy: OpenAICompatibleLLMProvider(
                provider_name="openrouter",
                api_key=self._settings.OPENROUTER_API_KEY,
                default_model=model,
                base_url="https://openrouter.ai/api/v1",
                supports_json_schema=False,
                retry_policy=policy,
            ),
        )
        self.register_llm(
            "anthropic",
            lambda model, policy: AnthropicLLMProvider(
                api_key=self._settings.ANTHROPIC_API_KEY,
                default_model=model,
                retry_policy=policy,
            ),
        )
        self.register_llm(
            "ollama",
            lambda model, policy: OllamaLLMProvider(
                base_url=self._settings.OLLAMA_BASE_URL,
                default_model=model,
                retry_policy=policy,
            ),
        )
        self.register_embedding(
            "mock",
            lambda model, policy: MockEmbeddingProvider(default_model=model, retry_policy=policy),
        )
        self.register_embedding(
            "local_onnx",
            lambda model, policy: MultilingualE5EmbeddingProvider(
                default_model=model,
                retry_policy=policy,
            ),
        )
        self.register_transcription(
            "mock",
            lambda model, policy: MockTranscriptionProvider(
                default_model=model, retry_policy=policy
            ),
        )
        self.register_transcription(
            "openai_whisper",
            lambda model, policy: OpenAIWhisperProvider(
                api_key=self._settings.OPENAI_API_KEY,
                default_model=model,
                retry_policy=policy,
            ),
        )
        self.register_transcription(
            "local_whisper",
            lambda model, policy: LocalWhisperProvider(
                default_model=model,
                retry_policy=policy,
            ),
        )
        self.register_vision(
            "mock",
            lambda model, policy: MockVisionProvider(default_model=model, retry_policy=policy),
        )

    def register_llm(self, provider_name: str, factory: LLMFactory) -> None:
        self._llm_factories[provider_name] = factory

    def register_embedding(self, provider_name: str, factory: EmbeddingFactory) -> None:
        self._embedding_factories[provider_name] = factory

    def register_transcription(self, provider_name: str, factory: TranscriptionFactory) -> None:
        self._transcription_factories[provider_name] = factory

    def register_vision(self, provider_name: str, factory: VisionFactory) -> None:
        self._vision_factories[provider_name] = factory

    def list_registered_providers(self) -> dict[str, list[str]]:
        return {
            "llm": sorted(self._llm_factories.keys()),
            "embedding": sorted(self._embedding_factories.keys()),
            "transcription": sorted(self._transcription_factories.keys()),
            "vision": sorted(self._vision_factories.keys()),
        }

    def get_llm(
        self,
        provider_name: str | None = None,
        model: str | None = None,
    ) -> BaseLLMProvider:
        target = provider_name or self._settings.AI_DEFAULT_PROVIDER
        default_models = {
            "mock": self._settings.AI_DEFAULT_MODEL,
            "gemini": "gemini-2.5-flash",
            "openai": "gpt-4.1-mini",
            "anthropic": "claude-sonnet-4-20250514",
            "openrouter": "google/gemini-2.5-flash",
            "ollama": "llama3.2",
        }
        target_model = model or default_models.get(target, self._settings.AI_DEFAULT_MODEL)
        validate_provider_credentials(target, self._settings)
        factory = self._llm_factories.get(target)
        if factory is None:
            raise ProviderUnavailableError(
                f"LLM adapter for provider '{target}' is not registered yet.",
                provider=target,
                model=target_model,
            )
        return factory(target_model, self._default_retry_policy())

    def get_embedding(
        self,
        provider_name: str | None = None,
        model: str | None = None,
    ) -> BaseEmbeddingProvider:
        target = provider_name or self._settings.AI_DEFAULT_PROVIDER
        if target == "local_onnx":
            target_model = model or DEFAULT_E5_MODEL
        else:
            target_model = model or "mock-embed-v1"
            validate_provider_credentials(target, self._settings)
        factory = self._embedding_factories.get(target)
        if factory is None:
            raise ProviderUnavailableError(
                f"Embedding adapter for provider '{target}' is not registered yet.",
                provider=target,
                model=target_model,
            )
        return factory(target_model, self._default_retry_policy())

    def get_transcription(
        self,
        provider_name: str | None = None,
        model: str | None = None,
    ) -> BaseTranscriptionProvider:
        target = provider_name or self._settings.AI_DEFAULT_PROVIDER
        target_model = model or "mock-whisper-v1"
        validate_provider_credentials(target, self._settings)
        factory = self._transcription_factories.get(target)
        if factory is None:
            raise ProviderUnavailableError(
                f"Transcription adapter for provider '{target}' is not registered yet.",
                provider=target,
                model=target_model,
            )
        return factory(target_model, self._default_retry_policy())

    def get_vision(
        self,
        provider_name: str | None = None,
        model: str | None = None,
    ) -> BaseVisionProvider:
        target = provider_name or self._settings.AI_DEFAULT_PROVIDER
        target_model = model or "mock-vision-v1"
        validate_provider_credentials(target, self._settings)
        factory = self._vision_factories.get(target)
        if factory is None:
            raise ProviderUnavailableError(
                f"Vision adapter for provider '{target}' is not registered yet.",
                provider=target,
                model=target_model,
            )
        return factory(target_model, self._default_retry_policy())


@lru_cache
def get_provider_registry() -> ProviderRegistry:
    """Return cached provider registry instance."""
    return ProviderRegistry(get_settings())
