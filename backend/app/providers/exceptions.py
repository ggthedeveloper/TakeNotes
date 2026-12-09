"""Standardized exceptions for AI provider adapters."""


class ProviderError(Exception):
    """Base exception raised by AI provider adapters."""

    def __init__(self, message: str, *, provider: str, model: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.model = model


class ProviderConfigurationError(ProviderError):
    """Raised when required provider credentials or configuration are missing/invalid."""


class ProviderTimeoutError(ProviderError):
    """Raised when an AI provider call exceeds its configured timeout."""


class ProviderTransientError(ProviderError):
    """Raised on retryable transient errors (network glitches, 5xx responses)."""


class ProviderRateLimitError(ProviderTransientError):
    """Raised when a provider rejects a request due to rate limiting."""


class ProviderUnavailableError(ProviderError):
    """Raised when a requested provider or adapter is not implemented or registered."""


class ProviderResponseError(ProviderError):
    """Raised when a provider returns malformed or unparseable output."""
