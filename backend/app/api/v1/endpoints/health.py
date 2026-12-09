"""Health and database connectivity endpoints."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.redis import check_redis_connection
from app.db.session import check_database_connection, get_db
from app.schemas.system import DatabaseHealthResponse, HealthResponse, ReadinessResponse

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("", response_model=HealthResponse, summary="Application health check")
def get_health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return application liveness metadata and optional Redis status."""
    redis_status = check_redis_connection(settings)
    return HealthResponse(
        status="ok",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        redis=redis_status,
    )


@router.get(
    "/database",
    response_model=DatabaseHealthResponse,
    summary="Database connectivity check",
)
def get_database_health(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DatabaseHealthResponse:
    """Verify PostgreSQL/database connectivity."""
    ok, detail = check_database_connection(db=db, settings=settings)
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return DatabaseHealthResponse(status="unhealthy", database="disconnected", detail=detail)
    return DatabaseHealthResponse(status="ok", database="connected", detail=detail)


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Production readiness probe (database + optional Redis)",
)
def get_readiness(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReadinessResponse:
    """Verify required backing services are ready to serve production traffic."""
    db_ok, db_detail = check_database_connection(db=db, settings=settings)
    redis_status = check_redis_connection(settings)
    redis_required_ok = (not settings.REDIS_ENABLED) or (redis_status.get("status") == "healthy")
    if not db_ok or not redis_required_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="not_ready",
            database="connected" if db_ok else "disconnected",
            redis=redis_status,
            detail=db_detail if db_ok else "Database readiness check failed",
        )
    return ReadinessResponse(
        status="ready",
        database="connected",
        redis=redis_status,
        detail=db_detail,
    )
