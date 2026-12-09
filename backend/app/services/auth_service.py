"""Authentication business service."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import create_access_token, hash_password, verify_password
from app.db.base import utc_now
from app.db.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    AuthResponse,
    OnboardingStateResponse,
    OnboardingUpdateRequest,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)


class AuthService:
    """Handles user registration, authentication, and profile updates."""

    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.users = UserRepository(db)
        self.settings = settings or get_settings()

    def register(self, payload: UserRegisterRequest) -> AuthResponse:
        normalized_email = payload.email.strip().lower()
        existing = self.users.get_by_email(normalized_email)
        if existing is not None:
            raise ConflictError("An account with this email already exists.")

        user = self.users.create(
            name=payload.name,
            email=normalized_email,
            hashed_password=hash_password(payload.password),
        )
        token, expires_in = create_access_token(user.id, settings=self.settings)
        return AuthResponse(
            access_token=token,
            expires_in=expires_in,
            user=UserResponse.model_validate(user),
        )

    def login(self, payload: UserLoginRequest) -> AuthResponse:
        normalized_email = payload.email.strip().lower()
        user = self.users.get_by_email(normalized_email)
        if user is None or not verify_password(payload.password, user.hashed_password):
            raise AuthenticationError("Invalid email or password.")
        if not user.is_active:
            raise AuthenticationError("User account is inactive.")

        token, expires_in = create_access_token(user.id, settings=self.settings)
        return AuthResponse(
            access_token=token,
            expires_in=expires_in,
            user=UserResponse.model_validate(user),
        )

    def get_active_user(self, user_id: UUID) -> User:
        user = self.users.get_by_id(user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("Authenticated user not found or inactive.")
        return user

    def update_profile(
        self,
        user: User,
        *,
        name: str | None = None,
        preferred_language: str | None = None,
    ) -> User:
        return self.users.update_profile(
            user,
            name=name,
            preferred_language=preferred_language,
        )

    def get_onboarding_state(self, user: User) -> OnboardingStateResponse:
        project_count, has_demo = self.users.count_user_projects(user.id)
        return OnboardingStateResponse(
            status=user.onboarding_status,
            current_step=user.onboarding_step,
            preferred_language=user.preferred_language,
            completed_at=user.onboarding_completed_at,
            has_projects=project_count > 0,
            has_demo_project=has_demo,
        )

    def update_onboarding(
        self,
        user: User,
        payload: OnboardingUpdateRequest,
    ) -> OnboardingStateResponse:
        completed_at = utc_now() if payload.status == "completed" else None
        updated = self.users.update_onboarding(
            user,
            status=payload.status,
            step=payload.current_step,
            preferred_language=payload.preferred_language,
            completed_at=completed_at,
        )
        return self.get_onboarding_state(updated)
