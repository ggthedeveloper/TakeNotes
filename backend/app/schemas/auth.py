"""Authentication and user schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

OnboardingStatus = Literal["not_started", "in_progress", "skipped", "completed"]
LanguagePreference = Literal["en", "hi", "hinglish"]


class UserRegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    preferred_language: LanguagePreference | None = None


class OnboardingUpdateRequest(BaseModel):
    status: OnboardingStatus
    current_step: int = Field(default=0, ge=0, le=4)
    preferred_language: LanguagePreference | None = None


class OnboardingStateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: str
    current_step: int
    preferred_language: str
    completed_at: datetime | None
    has_projects: bool
    has_demo_project: bool


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    email: EmailStr
    is_active: bool
    preferred_language: str = "en"
    onboarding_status: str = "not_started"
    onboarding_step: int = 0
    onboarding_completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse
