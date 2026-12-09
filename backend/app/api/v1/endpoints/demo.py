"""Phase 8.2 Offline Demo & Isolation endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.db.models.user import User
from app.db.session import get_db
from app.middleware.rate_limit import enforce_auth_rate_limit
from app.schemas.demo import DemoSessionResponse, DemoWorkspaceResponse
from app.services.demo_service import DemoService

router = APIRouter(prefix="/demo", tags=["Offline Demo"])


@router.post(
    "/session",
    response_model=DemoSessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Start an isolated local demo workspace session",
)
def start_demo_session(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DemoSessionResponse:
    return DemoService(db, settings=settings).create_guest_demo_session()


@router.get(
    "",
    response_model=DemoWorkspaceResponse,
    summary="Inspect current user's demo workspace status",
)
def get_demo_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DemoWorkspaceResponse:
    return DemoService(db, settings=settings).get_demo_workspace(user_id=current_user.id)


@router.post(
    "/initialize",
    response_model=DemoWorkspaceResponse,
    summary="Idempotently seed the offline Linear Algebra demo project for the current user",
)
def initialize_demo(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DemoWorkspaceResponse:
    return DemoService(db, settings=settings).initialize_demo(
        user_id=current_user.id,
        preferred_language=current_user.preferred_language,
    )


@router.post(
    "/reset",
    response_model=DemoWorkspaceResponse,
    summary="Reset ONLY the current user's DEMO project back to clean offline fixtures",
)
def reset_demo(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DemoWorkspaceResponse:
    return DemoService(db, settings=settings).reset_demo(
        user_id=current_user.id,
        preferred_language=current_user.preferred_language,
    )
