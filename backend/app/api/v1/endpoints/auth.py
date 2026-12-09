"""Authentication endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.db.models.user import User
from app.db.session import get_db
from app.middleware.rate_limit import enforce_auth_rate_limit
from app.schemas.auth import (
    AuthResponse,
    OnboardingStateResponse,
    OnboardingUpdateRequest,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
    UserUpdateRequest,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Register a new user account",
)
def register(
    payload: UserRegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    return AuthService(db, settings=settings).register(payload)


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Authenticate user and issue JWT",
)
def login(
    payload: UserLoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    return AuthService(db, settings=settings).login(payload)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get authenticated user profile",
)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.patch(
    "/me",
    response_model=UserResponse,
    summary="Update authenticated user profile",
)
def update_me(
    payload: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserResponse:
    updated = AuthService(db, settings=settings).update_profile(
        current_user,
        name=payload.name,
        preferred_language=payload.preferred_language,
    )
    return UserResponse.model_validate(updated)


@router.get(
    "/onboarding",
    response_model=OnboardingStateResponse,
    summary="Get onboarding progress and language preference for the current user",
)
def get_onboarding_state(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OnboardingStateResponse:
    return AuthService(db, settings=settings).get_onboarding_state(current_user)


@router.put(
    "/onboarding",
    response_model=OnboardingStateResponse,
    summary="Update onboarding wizard state and preferred study language",
)
def update_onboarding_state(
    payload: OnboardingUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OnboardingStateResponse:
    return AuthService(db, settings=settings).update_onboarding(current_user, payload)
