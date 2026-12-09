"""FastAPI application entrypoint and global exception handlers."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.core.logging import SecretRedactingFilter, configure_logging
from app.db.session import SessionLocal
from app.jobs.runner import mark_interrupted_jobs_failed
from app.providers.exceptions import (
    ProviderConfigurationError,
    ProviderError,
    ProviderRateLimitError,
    ProviderUnavailableError,
)
from app.schemas.common import ErrorDetail, ErrorResponse

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    redactor = SecretRedactingFilter(settings.configured_secret_values())
    for uvicorn_logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        for handler in logging.getLogger(uvicorn_logger_name).handlers:
            handler.addFilter(redactor)
    if settings.APP_ENV != "test":
        try:
            with SessionLocal() as db:
                recovered = mark_interrupted_jobs_failed(db)
                if recovered:
                    logger.warning("Marked %d interrupted background job(s) as failed.", recovered)
        except Exception:
            logger.debug("Skipping interrupted-job cleanup during startup.")
    logger.info(
        "Starting %s v%s (env=%s, provider=%s)",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.APP_ENV,
        settings.AI_DEFAULT_PROVIDER,
    )
    yield
    logger.info("Shutting down %s", settings.APP_NAME)


def _error_payload(code: str, message: str, details: object = None) -> dict[str, object]:
    return ErrorResponse(
        error=ErrorDetail(code=code, message=message, details=details)
    ).model_dump()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = settings or get_settings()
    configure_logging(cfg)

    app = FastAPI(
        title=cfg.APP_NAME,
        version=cfg.APP_VERSION,
        description="Backend API for TakeNotes.",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = cfg

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def enforce_security_headers_and_size_limit(request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                declared_bytes = int(content_length)
            except ValueError:
                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content=_error_payload("invalid_content_length", "Invalid Content-Length."),
                )
            if declared_bytes > cfg.MAX_REQUEST_BODY_BYTES:
                return JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content=_error_payload(
                        "payload_too_large",
                        f"Request exceeds maximum allowed size ({cfg.MAX_REQUEST_BODY_BYTES} B).",
                    ),
                )

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if request.url.path.startswith(f"{cfg.API_V1_PREFIX}/auth"):
            response.headers.setdefault("Cache-Control", "no-store")
        if cfg.APP_ENV == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    @app.exception_handler(AppException)
    async def handle_app_exception(_: Request, exc: AppException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(ProviderError)
    async def handle_provider_exception(_: Request, exc: ProviderError) -> JSONResponse:
        if isinstance(exc, (ProviderConfigurationError, ProviderUnavailableError)):
            code_status = status.HTTP_400_BAD_REQUEST
        elif isinstance(exc, ProviderRateLimitError):
            code_status = status.HTTP_429_TOO_MANY_REQUESTS
        else:
            code_status = status.HTTP_502_BAD_GATEWAY
        return JSONResponse(
            status_code=code_status,
            content=_error_payload(type(exc).__name__.lower(), exc.message),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        sanitized_errors = [
            {
                "loc": err.get("loc"),
                "msg": err.get("msg"),
                "type": err.get("type"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_payload(
                "validation_error",
                "Request validation failed.",
                sanitized_errors,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload("http_error", str(exc.detail)),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload("internal_server_error", "An unexpected error occurred."),
        )

    app.include_router(api_v1_router, prefix=cfg.API_V1_PREFIX)
    return app


app = create_app()
