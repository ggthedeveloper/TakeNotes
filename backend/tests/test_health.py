"""Tests for startup, health, and database connectivity endpoints."""

from fastapi.testclient import TestClient


def test_app_health(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app_name"] == "TakeNotes"
    assert data["environment"] == "test"
    assert data["redis"]["enabled"] is False
    assert data["redis"]["status"] == "disabled"


def test_database_health(client: TestClient) -> None:
    response = client.get("/api/v1/health/database")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"


def test_openapi_schema_generated(client: TestClient) -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "TakeNotes"
    assert "/api/v1/health" in schema["paths"]
    assert "/api/v1/auth/register" in schema["paths"]
    assert "/api/v1/projects" in schema["paths"]
    assert "/api/v1/providers" in schema["paths"]
