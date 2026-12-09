"""Shared FastAPI dependencies for authentication and configuration."""

from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError
from app.core.security import decode_access_token
from app.db.models.user import User
from app.db.session import SessionLocal, get_db
from app.providers.secret_store import MacOSKeychainSecretStore, SecretStore
from app.services.analysis_service import AnalysisService
from app.services.auth_service import AuthService
from app.services.backup_service import BackupService
from app.services.export_service import ExportService
from app.services.handwriting_service import HandwritingService
from app.services.ingestion_service import IngestionService
from app.services.notes_service import NotesService
from app.services.provider_manager_service import ProviderManagerService

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """Resolve and validate the currently authenticated active user."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Authentication credentials were not provided.")

    payload = decode_access_token(credentials.credentials, settings=settings)
    try:
        user_id = UUID(str(payload["sub"]))
    except ValueError as exc:
        raise AuthenticationError("Invalid user identifier in token.") from exc

    return AuthService(db, settings=settings).get_active_user(user_id)


def get_secret_store() -> SecretStore:
    """Return macOS Keychain secret store (overridable cleanly in automated tests)."""
    return MacOSKeychainSecretStore()


def get_ingestion_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    secret_store: SecretStore = Depends(get_secret_store),
) -> IngestionService:
    """Build IngestionService with default session factory and settings."""
    return IngestionService(
        db,
        session_factory=SessionLocal,
        settings=settings,
        secret_store=secret_store,
    )


def get_analysis_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    secret_store: SecretStore = Depends(get_secret_store),
) -> AnalysisService:
    """Build AnalysisService with default session factory and settings."""
    return AnalysisService(
        db,
        session_factory=SessionLocal,
        settings=settings,
        secret_store=secret_store,
    )


def get_notes_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    secret_store: SecretStore = Depends(get_secret_store),
) -> NotesService:
    """Build NotesService with default session factory and settings."""
    return NotesService(
        db,
        session_factory=SessionLocal,
        settings=settings,
        secret_store=secret_store,
    )


def get_handwriting_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HandwritingService:
    """Build HandwritingService with default session factory and settings."""
    return HandwritingService(db, session_factory=SessionLocal, settings=settings)


def get_export_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExportService:
    """Build ExportService with default session factory and settings."""
    return ExportService(db, session_factory=SessionLocal, settings=settings)


def get_provider_manager_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    secret_store: SecretStore = Depends(get_secret_store),
) -> ProviderManagerService:
    """Build ProviderManagerService with Keychain-backed credential storage."""
    return ProviderManagerService(db, settings=settings, secret_store=secret_store)


def get_backup_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BackupService:
    """Build BackupService for local SQLite + persistent asset backup & safe restore."""
    return BackupService(db, settings=settings)
