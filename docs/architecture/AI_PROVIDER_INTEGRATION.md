# AI Provider Integration (Phase 3)

## Overview

Phase 3 extends `BaseLLMProvider` and `ProviderRegistry` (`backend/app/providers/`) with real HTTPX adapters and structured JSON output support (`generate_structured_with_usage()`):

| Provider | Adapter Class | Structured Output Mechanism | Required Config |
| --- | --- | --- | --- |
| `mock` | `MockLLMProvider` | Deterministic schema synthesis | None |
| `gemini` | `GeminiLLMProvider` | `responseMimeType: application/json` + Pydantic validation | `GEMINI_API_KEY` |
| `openai` | `OpenAICompatibleLLMProvider` | `response_format: json_schema` | `OPENAI_API_KEY` |
| `openrouter` | `OpenAICompatibleLLMProvider` | `response_format: json_object` + schema validation | `OPENROUTER_API_KEY` |
| `anthropic` | `AnthropicLLMProvider` | Forced `tool_use` JSON schema | `ANTHROPIC_API_KEY` |
| `ollama` | `OllamaLLMProvider` | Local `/api/chat` JSON schema `format` | `OLLAMA_BASE_URL` |

## Safety & Resilience

- All requests pass through `execute_with_resilience()` for timeouts and exponential backoff retries on `ProviderTransientError` / `ProviderRateLimitError`.
- Providers and models are never silently substituted on failure.
- API keys remain server-side only (`SecretStr`) and are scrubbed from logs via `SecretRedactingFilter`.
