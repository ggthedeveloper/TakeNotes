"""Standardized domain and HTTP exceptions."""

from typing import Any


class AppException(Exception):
    """Base application exception mapped to a standardized JSON error payload."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        code: str | None = None,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code
        self.details = details


class AuthenticationError(AppException):
    status_code = 401
    code = "authentication_failed"


class AuthorizationError(AppException):
    status_code = 403
    code = "forbidden"


class NotFoundError(AppException):
    status_code = 404
    code = "not_found"


class ConflictError(AppException):
    status_code = 409
    code = "conflict"


class RateLimitError(AppException):
    status_code = 429
    code = "rate_limit_exceeded"


class BadRequestError(AppException):
    status_code = 400
    code = "bad_request"
