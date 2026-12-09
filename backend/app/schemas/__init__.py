"""Pydantic schemas package."""

from app.schemas.auth import (
    AuthResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
    UserUpdateRequest,
)
from app.schemas.common import ErrorDetail, ErrorResponse, PaginatedResponse
from app.schemas.project import ProjectCreateRequest, ProjectResponse
from app.schemas.system import (
    DatabaseHealthResponse,
    HealthResponse,
    ProvidersResponse,
    ProviderStatusItem,
)

__all__ = [
    "AuthResponse",
    "UserLoginRequest",
    "UserRegisterRequest",
    "UserResponse",
    "UserUpdateRequest",
    "ErrorDetail",
    "ErrorResponse",
    "PaginatedResponse",
    "ProjectCreateRequest",
    "ProjectResponse",
    "DatabaseHealthResponse",
    "HealthResponse",
    "ProvidersResponse",
    "ProviderStatusItem",
]
