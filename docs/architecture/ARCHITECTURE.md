# System Architecture

## Overview

TakeNotes follows a strict separation between presentation (React 19 SPA), API & business orchestration (FastAPI services + repositories), persistence (PostgreSQL via SQLAlchemy 2.x + Alembic), and AI execution (provider-independent abstraction layer).

```text
+---------------------------+        HTTPS / JSON        +-------------------------------+
|   React 19 Frontend       | -------------------------> |   FastAPI Backend (/api/v1)   |
|   - React Router          |   Authorization: Bearer    |   - Pydantic v2 validation    |
|   - TanStack Query        |                            |   - Rate Limit Middleware     |
|   - Zustand (Auth/Theme)  | <------------------------- |   - Auth & Project Services   |
+---------------------------+     Standardized JSON      +---------------+---------------+
                                                                         |
                          +----------------------------------------------+
                          |                                              |
                          v                                              v
         +----------------------------------+          +----------------------------------+
         |  Persistence & Cache             |          |  AI Provider Abstraction Layer   |
         |  - Repositories -> SQLAlchemy 2  |          |  - ProviderRegistry              |
         |  - PostgreSQL (Primary DB)       |          |  - BaseLLMProvider               |
         |  - Redis (Optional Rate Limit)   |          |  - BaseEmbeddingProvider         |
         +----------------------------------+          |  - BaseTranscriptionProvider     |
                                                       |  - BaseVisionProvider            |
                                                       |  - Mock Adapter (Phase 1)        |
                                                       +----------------------------------+
```

## Backend Layering

1. **API Layer (`app/api/v1/endpoints/`)**: Handles HTTP routing, query/path parsing, dependency injection (`get_db`, `get_current_user`), and OpenAPI schema generation.
2. **Service Layer (`app/services/`)**: Enforces business rules (uniqueness checks, Argon2 password verification, JWT issuance, project ownership verification).
3. **Repository Layer (`app/repositories/`)**: Encapsulates SQLAlchemy 2.x queries and transactions.
4. **Database Layer (`app/db/`)**: Declarative models, engine/session management, and Redis connectivity helpers.
5. **Core & Middleware (`app/core/`, `app/middleware/`)**: Settings validation, secret-redacting log filters, standardized exception mapping, and sliding-window auth rate limiting.

## Provider-Independent AI Architecture

Business logic never imports or calls vendor SDKs directly. Instead, services resolve capabilities through `ProviderRegistry` (`app/providers/registry.py`) against four abstract contracts (`app/providers/interfaces/base.py`):

- `BaseLLMProvider`: `generate()`, `generate_structured()`, `get_model_info()`
- `BaseEmbeddingProvider`: `embed()`
- `BaseTranscriptionProvider`: `transcribe()`
- `BaseVisionProvider`: `analyze_image()`

### Resilience & Safety Guarantees

- **Missing API key validation**: `validate_provider_credentials()` checks server-side `Settings` (`SecretStr`) and raises `ProviderConfigurationError` before calling an adapter.
- **Timeout & Retry**: `execute_with_resilience()` wraps every async call with `asyncio.wait_for` and exponential backoff retries strictly for `ProviderTransientError`.
- **No silent model substitution**: If a configured provider or model fails or times out, the adapter raises a typed `ProviderError` rather than switching to another model.
- **Secret isolation**: API keys live exclusively in server environment variables, are wrapped in Pydantic `SecretStr`, and are scrubbed from logs via `SecretRedactingFilter`. The `/api/v1/providers` endpoint exposes only boolean `is_configured` flags.

## Frontend Architecture

- **Centralized API Client (`src/services/apiClient.ts`)**: Injects `Authorization` bearer tokens, normalizes backend error envelopes into `ApiClientError`, and clears invalid sessions on `401`.
- **Service & Hook Separation**: API calls live in `src/services/*` and TanStack Query hooks in `src/hooks/*`. Components remain declarative and free of fetch/business logic.
- **Global State (`src/stores/`)**: Zustand stores persist JWT session metadata and light/dark theme preferences.
