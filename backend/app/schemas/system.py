"""Health and provider status schemas."""

from datetime import datetime

from pydantic import BaseModel, Field, SecretStr


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str
    redis: dict[str, object]


class DatabaseHealthResponse(BaseModel):
    status: str
    database: str
    detail: str


class ReadinessResponse(BaseModel):
    status: str
    database: str
    redis: dict[str, object]
    detail: str


class ProviderStatusItem(BaseModel):
    name: str
    display_name: str
    capabilities: list[str]
    requires_api_key: bool
    env_var_name: str | None
    is_implemented: bool
    is_configured: bool
    has_api_key: bool = False
    connection_tested: bool = False
    is_live_ai: bool = False
    is_active_for_user: bool = False
    default_model: str
    selected_model: str | None = None
    supported_models: list[str]
    supports_manual_model: bool = False
    credential_source: str = "none"
    last_test_status: str = "not_tested"
    last_test_message: str | None = None
    last_tested_at: datetime | None = None
    ollama_base_url: str | None = None
    allow_remote_url: bool = False
    keychain_status_error: str | None = None
    cost_warning: str | None = None
    notes: str


class ProvidersResponse(BaseModel):
    default_provider: str
    default_model: str
    active_provider: str = "mock"
    active_model: str = "mock-lecture-v1"
    has_live_ai_provider: bool = False
    keychain_available: bool = True
    keychain_message: str | None = None
    providers: list[ProviderStatusItem]


class ProviderConfigureRequest(BaseModel):
    api_key: SecretStr | None = None
    selected_model: str | None = Field(default=None, max_length=120)
    ollama_base_url: str | None = Field(default=None, max_length=512)
    allow_remote_url: bool = False


class ProviderModelUpdateRequest(BaseModel):
    selected_model: str = Field(..., min_length=1, max_length=120)


class ProviderSelectRequest(BaseModel):
    provider_name: str = Field(..., min_length=1, max_length=64)
    selected_model: str | None = Field(default=None, max_length=120)


class ProviderTestRequest(BaseModel):
    confirm_external_request: bool = False
    model: str | None = Field(default=None, max_length=120)


class ProviderTestResponse(BaseModel):
    provider: str
    model: str
    status: str
    tested_at: datetime
    message: str
    is_external_request: bool
