"""Shared pytest fixtures for backend API and database tests."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.models import AIProviderConfiguration, Project, User  # noqa: F401
from app.db.session import get_db
from app.main import create_app
from app.middleware.rate_limit import auth_rate_limiter


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        APP_ENV="test",
        DEBUG=False,
        DATABASE_URL="sqlite:///:memory:",
        REDIS_ENABLED=False,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
        JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30,
        AUTH_RATE_LIMIT_REQUESTS=50,
        AUTH_RATE_LIMIT_WINDOW_SECONDS=60,
        AI_DEFAULT_PROVIDER="mock",
        AI_DEFAULT_MODEL="mock-lecture-v1",
        GEMINI_API_KEY="AIzaTestFakeSecretValueShouldNeverAppear",
    )


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(
    db_session: Session,
    test_settings: Settings,
) -> Generator[TestClient, None, None]:
    auth_rate_limiter.reset()
    app = create_app(settings=test_settings)

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def _override_get_settings() -> Settings:
        return test_settings

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = _override_get_settings

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    auth_rate_limiter.reset()


def register_and_login(
    client: TestClient,
    *,
    name: str = "Ada Lovelace",
    email: str = "ada@example.com",
    password: str = "StrongPass123!",
) -> dict[str, object]:
    response = client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert response.status_code == 201, response.text
    return response.json()
