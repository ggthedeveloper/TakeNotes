"""Explicit external AI provider consent policy for Phase RAG-3 & RAG-4."""

from __future__ import annotations

from app.core.exceptions import AuthorizationError

_EXTERNAL_CLOUD_PROVIDERS = {"gemini", "openai", "anthropic", "openrouter"}


def is_external_rag_provider(
    provider_name: str,
    *,
    ollama_allow_remote: bool = False,
) -> bool:
    """Return True if the selected provider transmits academic data outside localhost."""
    normalized = provider_name.strip().lower()
    if normalized in _EXTERNAL_CLOUD_PROVIDERS:
        return True
    return normalized == "ollama" and ollama_allow_remote


def validate_rag_provider_consent(
    *,
    provider_name: str,
    allow_external_transmission: bool,
    ollama_allow_remote: bool = False,
) -> bool:
    """Enforce explicit user consent before transmitting transcripts to external LLMs."""
    external = is_external_rag_provider(
        provider_name,
        ollama_allow_remote=ollama_allow_remote,
    )
    if external and not allow_external_transmission:
        raise AuthorizationError(
            f"External provider '{provider_name}' requires explicit consent before "
            "transmitting your lecture transcripts externally.",
            code="external_transmission_consent_required",
        )
    return external
