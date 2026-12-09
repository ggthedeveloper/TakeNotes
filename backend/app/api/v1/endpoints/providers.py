"""AI provider status and secure Keychain configuration endpoints."""

from fastapi import APIRouter, Depends

from app.api.dependencies import get_current_user, get_provider_manager_service
from app.core.config import Settings, get_settings
from app.db.models.user import User
from app.providers.config import get_provider_catalog
from app.schemas.system import (
    ProviderConfigureRequest,
    ProviderModelUpdateRequest,
    ProviderSelectRequest,
    ProvidersResponse,
    ProviderStatusItem,
    ProviderTestRequest,
    ProviderTestResponse,
)
from app.services.provider_manager_service import ProviderManagerService

router = APIRouter(prefix="/providers", tags=["AI Providers"])


@router.get(
    "",
    response_model=ProvidersResponse,
    summary="List supported AI providers and non-secret server environment status",
)
def list_providers(settings: Settings = Depends(get_settings)) -> ProvidersResponse:
    catalog = get_provider_catalog(settings)
    items = []
    for item in catalog:
        has_api_key = bool(item.requires_api_key and item.is_configured)
        is_live_ai = bool(
            item.name != "mock"
            and (has_api_key or item.name == settings.AI_DEFAULT_PROVIDER)
        )
        items.append(
            ProviderStatusItem(
                name=item.name,
                display_name=item.display_name,
                capabilities=list(item.capabilities),
                requires_api_key=item.requires_api_key,
                env_var_name=item.env_var_name,
                is_implemented=item.is_implemented,
                is_configured=item.is_configured,
                has_api_key=has_api_key,
                connection_tested=False,
                is_live_ai=is_live_ai,
                default_model=item.default_model,
                selected_model=item.default_model,
                supported_models=list(item.supported_models),
                supports_manual_model=(item.name in {"ollama", "openrouter"}),
                credential_source=(
                    "environment"
                    if has_api_key
                    else ("not_required" if not item.requires_api_key else "none")
                ),
                notes=item.notes,
            )
        )
    has_live_ai_provider = any(item.is_live_ai and "llm" in item.capabilities for item in items)
    return ProvidersResponse(
        default_provider=settings.AI_DEFAULT_PROVIDER,
        default_model=settings.AI_DEFAULT_MODEL,
        active_provider=settings.AI_DEFAULT_PROVIDER,
        active_model=settings.AI_DEFAULT_MODEL,
        has_live_ai_provider=has_live_ai_provider,
        providers=items,
    )


@router.get(
    "/me",
    response_model=ProvidersResponse,
    summary="List authenticated user's AI provider configuration and Keychain status",
)
def list_my_providers(
    current_user: User = Depends(get_current_user),
    service: ProviderManagerService = Depends(get_provider_manager_service),
) -> ProvidersResponse:
    return service.list_providers_for_user(user_id=current_user.id)


@router.put(
    "/{provider_name}",
    response_model=ProvidersResponse,
    summary="Save non-secret provider config and optional Keychain API credential",
)
def configure_provider(
    provider_name: str,
    payload: ProviderConfigureRequest,
    current_user: User = Depends(get_current_user),
    service: ProviderManagerService = Depends(get_provider_manager_service),
) -> ProvidersResponse:
    return service.configure_provider(
        user_id=current_user.id,
        provider_name=provider_name,
        payload=payload,
    )


@router.patch(
    "/{provider_name}/model",
    response_model=ProvidersResponse,
    summary="Update selected model for a provider without storing or calling credentials",
)
def update_provider_model(
    provider_name: str,
    payload: ProviderModelUpdateRequest,
    current_user: User = Depends(get_current_user),
    service: ProviderManagerService = Depends(get_provider_manager_service),
) -> ProvidersResponse:
    return service.update_provider_model(
        user_id=current_user.id,
        provider_name=provider_name,
        payload=payload,
    )


@router.delete(
    "/{provider_name}/credential",
    response_model=ProvidersResponse,
    summary="Remove a stored API key from macOS Keychain for the authenticated user",
)
def delete_provider_credential(
    provider_name: str,
    current_user: User = Depends(get_current_user),
    service: ProviderManagerService = Depends(get_provider_manager_service),
) -> ProvidersResponse:
    return service.delete_provider_credential(
        user_id=current_user.id,
        provider_name=provider_name,
    )


@router.post(
    "/active",
    response_model=ProvidersResponse,
    summary="Select the active AI provider for this user's workspace",
)
def select_active_provider(
    payload: ProviderSelectRequest,
    current_user: User = Depends(get_current_user),
    service: ProviderManagerService = Depends(get_provider_manager_service),
) -> ProvidersResponse:
    return service.select_active_provider(user_id=current_user.id, payload=payload)


@router.post(
    "/{provider_name}/test",
    response_model=ProviderTestResponse,
    summary="Explicitly test provider connectivity after user cost/network confirmation",
)
async def test_provider_connection(
    provider_name: str,
    payload: ProviderTestRequest,
    current_user: User = Depends(get_current_user),
    service: ProviderManagerService = Depends(get_provider_manager_service),
) -> ProviderTestResponse:
    return await service.test_provider_connection(
        user_id=current_user.id,
        provider_name=provider_name,
        payload=payload,
    )
