"""Per-user non-secret AI provider configuration, Keychain binding & connection testing."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

import httpx
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import BadRequestError
from app.db.base import utc_now
from app.db.models.ai_provider_configuration import AIProviderConfiguration
from app.providers.config import (
    get_provider_catalog,
    validate_model_identifier,
    validate_ollama_url,
)
from app.providers.contracts import LLMGenerationRequest
from app.providers.exceptions import (
    ProviderConfigurationError,
    ProviderError,
)
from app.providers.llm_adapters import (
    AnthropicLLMProvider,
    GeminiLLMProvider,
    OpenAICompatibleLLMProvider,
)
from app.providers.registry import ProviderRegistry
from app.providers.secret_store import MacOSKeychainSecretStore, SecretStore, SecretStoreError
from app.providers.whisper_local import LocalWhisperProvider
from app.schemas.system import (
    ProviderConfigureRequest,
    ProviderModelUpdateRequest,
    ProviderSelectRequest,
    ProvidersResponse,
    ProviderStatusItem,
    ProviderTestRequest,
    ProviderTestResponse,
)

_MANUAL_MODEL_PROVIDERS = {"ollama", "openrouter"}
_EXTERNAL_COST_WARNINGS: dict[str, str] = {
    "gemini": (
        "External API calls may incur charges based on your Google Gemini quota or billing plan."
    ),
    "openai": (
        "External OpenAI API calls are billed per token according to your OpenAI account plan."
    ),
    "anthropic": (
        "External Anthropic API calls are billed per token according to your Anthropic plan."
    ),
    "openrouter": (
        "External OpenRouter API calls are billed according to the selected model pricing."
    ),
    "openai_whisper": "External OpenAI Whisper transcription incurs per-minute API charges.",
    "ollama": (
        "Connects to your local (or explicitly confirmed) Ollama server; no external cloud fee."
    ),
    "local_whisper": "Uses local faster-whisper package if installed; zero external API fees.",
    "mock": "Offline deterministic mock/demo adapter with zero external requests or fees.",
}


def _scrub_secret(message: str, secret_value: str | None) -> str:
    cleaned = message
    if secret_value and secret_value.strip():
        cleaned = cleaned.replace(secret_value.strip(), "[REDACTED]")
    return cleaned


class ProviderManagerService:
    """Manages per-user provider preferences (SQLite) and credentials (macOS Keychain)."""

    def __init__(
        self,
        db: Session,
        *,
        settings: Settings | None = None,
        secret_store: SecretStore | None = None,
        http_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.secret_store: SecretStore = secret_store or MacOSKeychainSecretStore()
        self._transport = http_transport

    def _get_user_rows(self, user_id: UUID) -> dict[str, AIProviderConfiguration]:
        stmt = select(AIProviderConfiguration).where(AIProviderConfiguration.user_id == user_id)
        rows = list(self.db.scalars(stmt).all())
        return {row.provider_name: row for row in rows}

    def _get_or_create_row(
        self,
        user_id: UUID,
        provider_name: str,
        default_model: str,
    ) -> AIProviderConfiguration:
        row = self.db.scalar(
            select(AIProviderConfiguration).where(
                AIProviderConfiguration.user_id == user_id,
                AIProviderConfiguration.provider_name == provider_name,
            )
        )
        if row is None:
            row = AIProviderConfiguration(
                user_id=user_id,
                provider_name=provider_name,
                default_model=default_model,
                is_active=False,
                configuration_metadata={},
            )
            self.db.add(row)
            self.db.flush()
        return row

    def _has_env_secret(self, env_var_name: str | None) -> bool:
        if not env_var_name:
            return False
        secret = getattr(self.settings, env_var_name, None)
        if secret is None:
            return False
        if hasattr(secret, "get_secret_value"):
            return bool(secret.get_secret_value().strip())
        return bool(str(secret).strip())

    def _resolve_secret(
        self, user_id: UUID, provider_name: str, env_var_name: str | None
    ) -> tuple[SecretStr | None, str]:
        """Return (secret, source) from Keychain first, then server env if unset."""
        kc_secret = self.secret_store.get_secret(user_id=user_id, provider_name=provider_name)
        if kc_secret is not None:
            return kc_secret, "keychain"
        if provider_name == "openai_whisper":
            openai_kc = self.secret_store.get_secret(user_id=user_id, provider_name="openai")
            if openai_kc is not None:
                return openai_kc, "keychain"
        if env_var_name:
            env_val = getattr(self.settings, env_var_name, None)
            if env_val is not None:
                raw = (
                    env_val.get_secret_value().strip()
                    if hasattr(env_val, "get_secret_value")
                    else str(env_val).strip()
                )
                if raw:
                    return SecretStr(raw), "environment"
        return None, "none"

    def _check_keychain_has(
        self, user_id: UUID, provider_name: str
    ) -> tuple[bool, str | None]:
        try:
            exists = self.secret_store.has_secret(user_id=user_id, provider_name=provider_name)
            if not exists and provider_name == "openai_whisper":
                exists = self.secret_store.has_secret(user_id=user_id, provider_name="openai")
            return exists, None
        except SecretStoreError as exc:
            return False, str(exc)

    def _parse_iso_dt(self, raw: Any) -> datetime | None:
        if isinstance(raw, str) and raw.strip():
            try:
                return datetime.fromisoformat(raw)
            except ValueError:
                return None
        return None

    def list_providers_for_user(self, *, user_id: UUID) -> ProvidersResponse:
        rows = self._get_user_rows(user_id)
        catalog = get_provider_catalog(self.settings)

        # Determine active provider (Mock/Demo remains default unless user activated another)
        active_row = next((r for r in rows.values() if r.is_active), None)
        active_provider = (
            active_row.provider_name if active_row else self.settings.AI_DEFAULT_PROVIDER
        )
        active_model = active_row.default_model if active_row else self.settings.AI_DEFAULT_MODEL

        items: list[ProviderStatusItem] = []
        keychain_available = True
        keychain_message: str | None = None

        for desc in catalog:
            row = rows.get(desc.name)
            meta = dict(row.configuration_metadata or {}) if row else {}
            selected_model = (row.default_model if row else None) or desc.default_model

            kc_has = False
            kc_err: str | None = None
            env_has = self._has_env_secret(desc.env_var_name)

            if desc.requires_api_key:
                kc_has, kc_err = self._check_keychain_has(user_id, desc.name)
                if kc_err:
                    keychain_available = False
                    keychain_message = kc_err

            if not desc.requires_api_key:
                if desc.name == "ollama":
                    ollama_url = str(meta.get("ollama_base_url") or self.settings.OLLAMA_BASE_URL)
                    is_configured = bool(ollama_url.strip())
                    cred_source = "not_required"
                elif desc.name == "local_whisper":
                    is_configured = LocalWhisperProvider.is_available()
                    cred_source = "not_required"
                else:
                    is_configured = True
                    cred_source = "not_required"
                has_key = False
            else:
                if kc_err is not None:
                    # Keychain failure must leave provider unconfigured and explain why.
                    has_key = False
                    is_configured = False
                    cred_source = "none"
                elif kc_has:
                    has_key = True
                    is_configured = True
                    cred_source = "keychain"
                elif env_has:
                    has_key = True
                    is_configured = True
                    cred_source = "environment"
                else:
                    has_key = False
                    is_configured = False
                    cred_source = "none"

            test_status = str(meta.get("last_test_status") or "not_tested")
            test_msg = meta.get("last_test_message")
            tested_at = self._parse_iso_dt(meta.get("last_tested_at"))

            is_active_here = desc.name == active_provider
            if is_active_here:
                active_model = selected_model

            ollama_url_out = (
                str(meta.get("ollama_base_url") or self.settings.OLLAMA_BASE_URL)
                if desc.name == "ollama"
                else None
            )

            items.append(
                ProviderStatusItem(
                    name=desc.name,
                    display_name=desc.display_name,
                    capabilities=list(desc.capabilities),
                    requires_api_key=desc.requires_api_key,
                    env_var_name=desc.env_var_name,
                    is_implemented=desc.is_implemented,
                    is_configured=is_configured,
                    has_api_key=has_key,
                    connection_tested=(test_status == "passed"),
                    is_live_ai=(desc.name not in {"mock", "local_whisper"} and is_configured),
                    is_active_for_user=is_active_here,
                    default_model=desc.default_model,
                    selected_model=selected_model,
                    supported_models=list(desc.supported_models),
                    supports_manual_model=(desc.name in _MANUAL_MODEL_PROVIDERS),
                    credential_source=cred_source,
                    last_test_status=test_status,
                    last_test_message=str(test_msg) if test_msg else None,
                    last_tested_at=tested_at,
                    ollama_base_url=ollama_url_out,
                    allow_remote_url=bool(meta.get("allow_remote_url", False)),
                    keychain_status_error=kc_err,
                    cost_warning=_EXTERNAL_COST_WARNINGS.get(desc.name),
                    notes=desc.notes,
                )
            )

        has_live_ai_provider = any(item.is_live_ai and "llm" in item.capabilities for item in items)
        return ProvidersResponse(
            default_provider=self.settings.AI_DEFAULT_PROVIDER,
            default_model=self.settings.AI_DEFAULT_MODEL,
            active_provider=active_provider,
            active_model=active_model,
            has_live_ai_provider=has_live_ai_provider,
            keychain_available=keychain_available,
            keychain_message=keychain_message,
            providers=items,
        )

    def configure_provider(
        self,
        *,
        user_id: UUID,
        provider_name: str,
        payload: ProviderConfigureRequest,
    ) -> ProvidersResponse:
        catalog = {item.name: item for item in get_provider_catalog(self.settings)}
        desc = catalog.get(provider_name)
        if desc is None:
            raise BadRequestError(f"Unknown AI provider '{provider_name}'.")

        model_to_save = validate_model_identifier(
            provider_name,
            payload.selected_model,
            self.settings,
        )

        if payload.api_key is not None:
            if not desc.requires_api_key:
                raise BadRequestError(
                    f"Provider '{desc.display_name}' does not accept API keys."
                )
            try:
                self.secret_store.save_secret(
                    user_id=user_id,
                    provider_name=provider_name,
                    secret_value=payload.api_key.get_secret_value(),
                )
            except SecretStoreError as exc:
                raise BadRequestError(str(exc)) from exc

        validated_ollama_url: str | None = None
        if provider_name == "ollama" and payload.ollama_base_url is not None:
            validated_ollama_url = validate_ollama_url(
                payload.ollama_base_url,
                allow_remote=payload.allow_remote_url,
            )

        row = self._get_or_create_row(user_id, provider_name, desc.default_model)
        row.default_model = model_to_save
        meta = dict(row.configuration_metadata or {})
        if validated_ollama_url is not None:
            meta["ollama_base_url"] = validated_ollama_url
            meta["allow_remote_url"] = bool(payload.allow_remote_url)
        if payload.api_key is not None or validated_ollama_url is not None:
            meta["last_test_status"] = "not_tested"
            meta["last_test_message"] = "Credential updated; connection not tested yet."
            meta["last_tested_at"] = None
        row.configuration_metadata = meta
        self.db.add(row)
        self.db.commit()

        return self.list_providers_for_user(user_id=user_id)

    def update_provider_model(
        self,
        *,
        user_id: UUID,
        provider_name: str,
        payload: ProviderModelUpdateRequest,
    ) -> ProvidersResponse:
        catalog = {item.name: item for item in get_provider_catalog(self.settings)}
        desc = catalog.get(provider_name)
        if desc is None:
            raise BadRequestError(f"Unknown AI provider '{provider_name}'.")

        validated_model = validate_model_identifier(
            provider_name, payload.selected_model, self.settings
        )
        row = self._get_or_create_row(user_id, provider_name, desc.default_model)
        row.default_model = validated_model
        self.db.add(row)
        self.db.commit()
        return self.list_providers_for_user(user_id=user_id)

    def delete_provider_credential(
        self,
        *,
        user_id: UUID,
        provider_name: str,
    ) -> ProvidersResponse:
        catalog = {item.name: item for item in get_provider_catalog(self.settings)}
        desc = catalog.get(provider_name)
        if desc is None:
            raise BadRequestError(f"Unknown AI provider '{provider_name}'.")
        if not desc.requires_api_key:
            raise BadRequestError(
                f"Provider '{desc.display_name}' does not store credentials."
            )

        try:
            self.secret_store.delete_secret(user_id=user_id, provider_name=provider_name)
        except SecretStoreError as exc:
            raise BadRequestError(str(exc)) from exc

        row = self.db.scalar(
            select(AIProviderConfiguration).where(
                AIProviderConfiguration.user_id == user_id,
                AIProviderConfiguration.provider_name == provider_name,
            )
        )
        if row is not None:
            meta = dict(row.configuration_metadata or {})
            meta["last_test_status"] = "not_tested"
            meta["last_test_message"] = "Credential removed."
            meta["last_tested_at"] = None
            row.configuration_metadata = meta
            if not self._has_env_secret(desc.env_var_name):
                row.is_active = False
            self.db.add(row)
            self.db.commit()

        return self.list_providers_for_user(user_id=user_id)

    def select_active_provider(
        self,
        *,
        user_id: UUID,
        payload: ProviderSelectRequest,
    ) -> ProvidersResponse:
        catalog = {item.name: item for item in get_provider_catalog(self.settings)}
        desc = catalog.get(payload.provider_name)
        if desc is None:
            raise BadRequestError(f"Unknown AI provider '{payload.provider_name}'.")
        if "llm" not in desc.capabilities:
            raise BadRequestError(
                f"Provider '{desc.display_name}' handles transcription only and cannot be "
                "selected as the active LLM generator."
            )

        selected_model = validate_model_identifier(
            payload.provider_name,
            payload.selected_model,
            self.settings,
        )

        # Ensure required credential is available without hitting external network.
        if desc.requires_api_key:
            try:
                secret, _src = self._resolve_secret(user_id, desc.name, desc.env_var_name)
            except SecretStoreError as exc:
                raise BadRequestError(str(exc)) from exc
            if secret is None:
                raise BadRequestError(
                    f"Provider '{desc.display_name}' is not configured. Save an API key in "
                    "Settings -> AI Providers before activating it, or keep Mock/Demo active."
                )

        rows = self._get_user_rows(user_id)
        for existing in rows.values():
            existing.is_active = False
            self.db.add(existing)

        target_row = self._get_or_create_row(user_id, desc.name, desc.default_model)
        if payload.selected_model:
            target_row.default_model = selected_model
        target_row.is_active = True
        self.db.add(target_row)
        self.db.commit()

        return self.list_providers_for_user(user_id=user_id)

    async def test_provider_connection(
        self,
        *,
        user_id: UUID,
        provider_name: str,
        payload: ProviderTestRequest,
    ) -> ProviderTestResponse:
        catalog = {item.name: item for item in get_provider_catalog(self.settings)}
        desc = catalog.get(provider_name)
        if desc is None:
            raise BadRequestError(f"Unknown AI provider '{provider_name}'.")

        rows = self._get_user_rows(user_id)
        existing_row = rows.get(provider_name)
        target_model = validate_model_identifier(
            provider_name,
            payload.model or (existing_row.default_model if existing_row else None),
            self.settings,
        )
        tested_at = utc_now()

        if provider_name == "mock":
            row = self._get_or_create_row(user_id, "mock", desc.default_model)
            msg = (
                "Local deterministic Mock/Demo engine verified offline (no external request made)."
            )
            meta = dict(row.configuration_metadata or {})
            meta["last_test_status"] = "passed"
            meta["last_test_message"] = msg
            meta["last_tested_at"] = tested_at.isoformat()
            row.configuration_metadata = meta
            self.db.add(row)
            self.db.commit()
            return ProviderTestResponse(
                provider="mock",
                model=target_model,
                status="passed",
                tested_at=tested_at,
                message=msg,
                is_external_request=False,
            )

        if provider_name == "local_whisper":
            available = LocalWhisperProvider.is_available()
            status_str = "passed" if available else "failed"
            msg = (
                "Local faster-whisper package is available on this machine."
                if available
                else "Local faster-whisper package is not installed; use SRT/VTT uploads or Mock."
            )
            row = self._get_or_create_row(user_id, "local_whisper", desc.default_model)
            meta = dict(row.configuration_metadata or {})
            meta["last_test_status"] = status_str
            meta["last_test_message"] = msg
            meta["last_tested_at"] = tested_at.isoformat()
            row.configuration_metadata = meta
            self.db.add(row)
            self.db.commit()
            return ProviderTestResponse(
                provider="local_whisper",
                model=target_model,
                status=status_str,
                tested_at=tested_at,
                message=msg,
                is_external_request=False,
            )

        if not payload.confirm_external_request:
            raise BadRequestError(
                "Explicit confirmation required: testing this provider sends a network request "
                "and may incur provider API usage charges."
            )

        secret: SecretStr | None = None
        if desc.requires_api_key:
            try:
                secret, _ = self._resolve_secret(user_id, provider_name, desc.env_var_name)
            except SecretStoreError as exc:
                raise BadRequestError(str(exc)) from exc
            if secret is None:
                raise BadRequestError(
                    f"No credential stored for {desc.display_name}. Save an API key in Keychain "
                    "before running a connection test."
                )

        row = self._get_or_create_row(user_id, provider_name, desc.default_model)
        meta = dict(row.configuration_metadata or {})
        raw_secret_str = secret.get_secret_value() if secret is not None else None

        test_status = "failed"
        test_message = "Connection test did not succeed."
        try:
            if provider_name == "gemini":
                adapter = GeminiLLMProvider(
                    api_key=secret,
                    default_model=target_model,
                    transport=self._transport,
                )
                await adapter.generate(
                    LLMGenerationRequest(prompt="Reply with OK.", max_tokens=16, temperature=0.0)
                )
                test_status = "passed"
                test_message = f"Verified Gemini connectivity with model '{target_model}'."
            elif provider_name == "openai":
                adapter = OpenAICompatibleLLMProvider(
                    provider_name="openai",
                    api_key=secret,
                    default_model=target_model,
                    base_url="https://api.openai.com/v1",
                    supports_json_schema=True,
                    transport=self._transport,
                )
                await adapter.generate(
                    LLMGenerationRequest(prompt="Reply with OK.", max_tokens=16, temperature=0.0)
                )
                test_status = "passed"
                test_message = f"Verified OpenAI connectivity with model '{target_model}'."
            elif provider_name == "openrouter":
                adapter = OpenAICompatibleLLMProvider(
                    provider_name="openrouter",
                    api_key=secret,
                    default_model=target_model,
                    base_url="https://openrouter.ai/api/v1",
                    supports_json_schema=False,
                    transport=self._transport,
                )
                await adapter.generate(
                    LLMGenerationRequest(prompt="Reply with OK.", max_tokens=16, temperature=0.0)
                )
                test_status = "passed"
                test_message = f"Verified OpenRouter connectivity with model '{target_model}'."
            elif provider_name == "anthropic":
                adapter = AnthropicLLMProvider(
                    api_key=secret,
                    default_model=target_model,
                    transport=self._transport,
                )
                await adapter.generate(
                    LLMGenerationRequest(prompt="Reply with OK.", max_tokens=16, temperature=0.0)
                )
                test_status = "passed"
                test_message = f"Verified Anthropic connectivity with model '{target_model}'."
            elif provider_name == "openai_whisper":
                key_val = secret.get_secret_value().strip() if secret else ""
                async with httpx.AsyncClient(
                    timeout=self.settings.AI_REQUEST_TIMEOUT_SECONDS,
                    transport=self._transport,
                ) as client:
                    resp = await client.get(
                        "https://api.openai.com/v1/models",
                        headers={"Authorization": f"Bearer {key_val}"},
                    )
                if resp.status_code == 200:
                    test_status = "passed"
                    test_message = "Verified OpenAI Whisper API credentials (no audio billed)."
                elif resp.status_code in {401, 403}:
                    test_status = "failed"
                    test_message = f"OpenAI authentication failed ({resp.status_code})."
                elif resp.status_code == 429:
                    test_status = "failed"
                    test_message = "OpenAI API rate limit reached during connection test."
                else:
                    test_status = "failed"
                    test_message = f"OpenAI API returned status {resp.status_code}."
            elif provider_name == "ollama":
                allow_remote = bool(meta.get("allow_remote_url", False))
                ollama_url = validate_ollama_url(
                    str(meta.get("ollama_base_url") or self.settings.OLLAMA_BASE_URL),
                    allow_remote=allow_remote,
                )
                # Lightweight check without pulling or downloading models
                async with httpx.AsyncClient(
                    timeout=min(10.0, self.settings.AI_REQUEST_TIMEOUT_SECONDS),
                    transport=self._transport,
                ) as client:
                    resp = await client.get(f"{ollama_url}/api/tags")
                if resp.status_code == 200:
                    test_status = "passed"
                    test_message = f"Connected to Ollama server at {ollama_url}."
                else:
                    test_status = "failed"
                    test_message = (
                        f"Ollama server at {ollama_url} returned status {resp.status_code}."
                    )
        except ProviderError as exc:
            test_status = "failed"
            test_message = _scrub_secret(exc.message, raw_secret_str)
        except httpx.TimeoutException:
            test_status = "failed"
            test_message = f"Connection test to '{provider_name}' timed out."
        except httpx.HTTPError:
            test_status = "failed"
            test_message = (
                "Could not connect to Ollama server (ensure Ollama is installed and running)."
                if provider_name == "ollama"
                else f"Network error connecting to '{provider_name}'."
            )

        meta["last_test_status"] = test_status
        meta["last_test_message"] = _scrub_secret(test_message, raw_secret_str)
        meta["last_tested_at"] = tested_at.isoformat()
        row.configuration_metadata = meta
        self.db.add(row)
        self.db.commit()

        return ProviderTestResponse(
            provider=provider_name,
            model=target_model,
            status=test_status,
            tested_at=tested_at,
            message=meta["last_test_message"],
            is_external_request=True,
        )

    def resolve_runtime_for_user(
        self,
        *,
        user_id: UUID,
        requested_provider: str | None = None,
        requested_model: str | None = None,
    ) -> tuple[str, str, ProviderRegistry]:
        """Build an ephemeral request-scoped ProviderRegistry using user Keychain secrets."""
        rows = self._get_user_rows(user_id)
        active_row = next((r for r in rows.values() if r.is_active), None)

        provider_name = (
            requested_provider
            or (active_row.provider_name if active_row else None)
            or self.settings.AI_DEFAULT_PROVIDER
        )
        catalog = {item.name: item for item in get_provider_catalog(self.settings)}
        desc = catalog.get(provider_name)
        if desc is None:
            raise ProviderConfigurationError(
                f"Unknown AI provider '{provider_name}'. Configure a supported provider in "
                "Settings -> AI Providers.",
                provider=provider_name,
            )

        row = rows.get(provider_name)
        model_name = validate_model_identifier(
            provider_name,
            requested_model or (row.default_model if row else None) or desc.default_model,
            self.settings,
        )

        updates: dict[str, Any] = {}
        if desc.requires_api_key:
            try:
                secret, _ = self._resolve_secret(user_id, provider_name, desc.env_var_name)
            except SecretStoreError as exc:
                raise ProviderConfigurationError(
                    str(exc),
                    provider=provider_name,
                    model=model_name,
                ) from exc
            if secret is None:
                raise ProviderConfigurationError(
                    f"Provider '{desc.display_name}' is not configured. Add its API key in "
                    "Settings -> AI Providers or switch back to Mock/Demo.",
                    provider=provider_name,
                    model=model_name,
                )
            if desc.env_var_name:
                updates[desc.env_var_name] = secret
        elif provider_name == "ollama" and row is not None:
            meta = dict(row.configuration_metadata or {})
            raw_url = str(meta.get("ollama_base_url") or self.settings.OLLAMA_BASE_URL)
            updates["OLLAMA_BASE_URL"] = validate_ollama_url(
                raw_url,
                allow_remote=bool(meta.get("allow_remote_url", False)),
            )

        runtime_settings = self.settings.model_copy(update=updates) if updates else self.settings
        registry = ProviderRegistry(runtime_settings)
        return provider_name, model_name, registry
