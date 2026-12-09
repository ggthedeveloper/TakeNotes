"""Provider catalog and configuration resolution without exposing secrets."""

import importlib.util
import ipaddress
import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from app.core.config import Settings, get_settings
from app.providers.exceptions import ProviderConfigurationError

_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,120}$")
_MANUAL_MODEL_PROVIDERS = {"ollama", "openrouter"}
_LOCALHOST_HOSTNAMES = {"localhost", "127.0.0.1", "::1"}
_BLOCKED_METADATA_HOSTS = {"metadata.google.internal", "metadata", "169.254.169.254"}

ProviderKind = Literal["llm", "embedding", "transcription", "vision"]


@dataclass(frozen=True)
class ProviderDescriptor:
    """Describes a supported or planned AI provider and its configuration state."""

    name: str
    display_name: str
    capabilities: list[ProviderKind]
    requires_api_key: bool
    env_var_name: str | None
    is_implemented: bool
    is_configured: bool
    default_model: str
    supported_models: list[str]
    notes: str


def _has_secret(settings: Settings, attr_name: str | None) -> bool:
    if attr_name is None:
        return True
    secret = getattr(settings, attr_name, None)
    if secret is None:
        return False
    if hasattr(secret, "get_secret_value"):
        return bool(secret.get_secret_value().strip())
    return bool(str(secret).strip())


def validate_provider_credentials(provider_name: str, settings: Settings | None = None) -> None:
    """Raise ProviderConfigurationError if a provider requires an API key that is absent."""
    cfg = settings or get_settings()
    descriptors = {item.name: item for item in get_provider_catalog(cfg)}
    descriptor = descriptors.get(provider_name)
    if descriptor is None:
        raise ProviderConfigurationError(
            f"Unknown AI provider '{provider_name}'.",
            provider=provider_name,
        )
    if descriptor.requires_api_key and not descriptor.is_configured:
        raise ProviderConfigurationError(
            f"Missing required API key environment variable '{descriptor.env_var_name}' "
            f"for provider '{provider_name}'.",
            provider=provider_name,
        )


def validate_model_identifier(
    provider_name: str,
    model_name: str | None,
    settings: Settings | None = None,
) -> str:
    """Validate model identifier against provider catalog or safe manual format."""
    cfg = settings or get_settings()
    descriptors = {item.name: item for item in get_provider_catalog(cfg)}
    descriptor = descriptors.get(provider_name)
    if descriptor is None:
        raise ProviderConfigurationError(
            f"Unknown AI provider '{provider_name}'.",
            provider=provider_name,
        )
    if model_name is None or not model_name.strip():
        return descriptor.default_model

    candidate = model_name.strip()
    if provider_name in _MANUAL_MODEL_PROVIDERS:
        if not _MODEL_ID_RE.match(candidate):
            raise ProviderConfigurationError(
                f"Invalid model identifier '{candidate}' for provider '{provider_name}'.",
                provider=provider_name,
                model=candidate,
            )
        return candidate

    if candidate not in descriptor.supported_models:
        allowed = ", ".join(descriptor.supported_models)
        raise ProviderConfigurationError(
            f"Unsupported model '{candidate}' for provider '{provider_name}'. "
            f"Supported: {allowed}.",
            provider=provider_name,
            model=candidate,
        )
    return candidate


def validate_ollama_url(raw_url: str, *, allow_remote: bool = False) -> str:
    """Validate Ollama server URL with SSRF & localhost-default protections."""
    cleaned = raw_url.strip().rstrip("/")
    if not cleaned:
        raise ProviderConfigurationError(
            "Ollama server URL cannot be empty.",
            provider="ollama",
        )
    parsed = urlsplit(cleaned)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ProviderConfigurationError(
            "Ollama URL must use http:// or https://.",
            provider="ollama",
        )
    if parsed.username or parsed.password:
        raise ProviderConfigurationError(
            "Ollama URL must not embed credentials.",
            provider="ollama",
        )
    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise ProviderConfigurationError(
            "Ollama URL must include a valid hostname.",
            provider="ollama",
        )
    if hostname in _BLOCKED_METADATA_HOSTS or hostname == "0.0.0.0":
        raise ProviderConfigurationError(
            "Ollama URL targets a blocked address.",
            provider="ollama",
        )
    try:
        ip_obj = ipaddress.ip_address(hostname)
        if ip_obj.is_link_local or ip_obj.is_multicast or ip_obj.is_unspecified:
            raise ProviderConfigurationError(
                "Ollama URL cannot target link-local, multicast, or unspecified addresses.",
                provider="ollama",
            )
    except ValueError:
        pass

    if not allow_remote and hostname not in _LOCALHOST_HOSTNAMES:
        raise ProviderConfigurationError(
            "External Ollama URLs are disabled by default. Use localhost/127.0.0.1 "
            "or explicitly confirm remote URL access.",
            provider="ollama",
        )

    return f"{parsed.scheme.lower()}://{parsed.netloc}"


def get_provider_catalog(settings: Settings | None = None) -> list[ProviderDescriptor]:
    """Return all known providers and their safe configuration status."""
    cfg = settings or get_settings()
    local_whisper_available = importlib.util.find_spec("faster_whisper") is not None
    return [
        ProviderDescriptor(
            name="mock",
            display_name="Mock Provider (Development & Testing)",
            capabilities=["llm", "embedding", "transcription", "vision"],
            requires_api_key=False,
            env_var_name=None,
            is_implemented=True,
            is_configured=True,
            default_model="mock-lecture-v1",
            supported_models=[
                "mock-lecture-v1",
                "mock-embed-v1",
                "mock-whisper-v1",
                "mock-vision-v1",
            ],
            notes="Deterministic mock adapter for architecture verification and automated tests.",
        ),
        ProviderDescriptor(
            name="openai_whisper",
            display_name="OpenAI Whisper (Speech-to-Text)",
            capabilities=["transcription"],
            requires_api_key=True,
            env_var_name="OPENAI_API_KEY",
            is_implemented=True,
            is_configured=_has_secret(cfg, "OPENAI_API_KEY"),
            default_model=cfg.WHISPER_MODEL,
            supported_models=["whisper-1"],
            notes="Transcribes user-authorized audio uploads with timestamped segments.",
        ),
        ProviderDescriptor(
            name="local_whisper",
            display_name="Local Whisper (faster-whisper)",
            capabilities=["transcription"],
            requires_api_key=False,
            env_var_name=None,
            is_implemented=True,
            is_configured=local_whisper_available,
            default_model=cfg.LOCAL_WHISPER_MODEL,
            supported_models=["tiny", "base", "small", "medium"],
            notes="Optional local transcription when faster-whisper is installed.",
        ),
        ProviderDescriptor(
            name="gemini",
            display_name="Google Gemini",
            capabilities=["llm", "embedding", "vision"],
            requires_api_key=True,
            env_var_name="GEMINI_API_KEY",
            is_implemented=True,
            is_configured=_has_secret(cfg, "GEMINI_API_KEY"),
            default_model="gemini-2.5-flash",
            supported_models=["gemini-2.5-pro", "gemini-2.5-flash", "text-embedding-004"],
            notes="Supports structured JSON generation via Gemini REST API.",
        ),
        ProviderDescriptor(
            name="openai",
            display_name="OpenAI",
            capabilities=["llm", "embedding", "transcription", "vision"],
            requires_api_key=True,
            env_var_name="OPENAI_API_KEY",
            is_implemented=True,
            is_configured=_has_secret(cfg, "OPENAI_API_KEY"),
            default_model="gpt-4.1-mini",
            supported_models=["gpt-4.1", "gpt-4.1-mini", "text-embedding-3-large", "whisper-1"],
            notes="Supports strict JSON schema structured generation via Chat Completions API.",
        ),
        ProviderDescriptor(
            name="anthropic",
            display_name="Anthropic",
            capabilities=["llm", "vision"],
            requires_api_key=True,
            env_var_name="ANTHROPIC_API_KEY",
            is_implemented=True,
            is_configured=_has_secret(cfg, "ANTHROPIC_API_KEY"),
            default_model="claude-sonnet-4-20250514",
            supported_models=["claude-sonnet-4-20250514", "claude-3-5-haiku-latest"],
            notes="Supports structured tool-use schema output via Anthropic Messages API.",
        ),
        ProviderDescriptor(
            name="openrouter",
            display_name="OpenRouter",
            capabilities=["llm", "vision"],
            requires_api_key=True,
            env_var_name="OPENROUTER_API_KEY",
            is_implemented=True,
            is_configured=_has_secret(cfg, "OPENROUTER_API_KEY"),
            default_model="google/gemini-2.5-flash",
            supported_models=["google/gemini-2.5-flash", "anthropic/claude-sonnet-4"],
            notes="Supports OpenAI-compatible structured JSON generation via OpenRouter.",
        ),
        ProviderDescriptor(
            name="ollama",
            display_name="Ollama (Local Models)",
            capabilities=["llm", "embedding", "vision"],
            requires_api_key=False,
            env_var_name=None,
            is_implemented=True,
            is_configured=bool(cfg.OLLAMA_BASE_URL.strip()),
            default_model="llama3.2",
            supported_models=["llama3.2", "qwen2.5", "nomic-embed-text"],
            notes="Supports local structured JSON generation via OLLAMA_BASE_URL.",
        ),
    ]
