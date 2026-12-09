"""Tests for project CRUD endpoints and strict ownership enforcement."""

from uuid import uuid4

from fastapi.testclient import TestClient
from tests.conftest import register_and_login


def test_project_crud_and_ownership(client: TestClient) -> None:
    user_a = register_and_login(client, name="Alice", email="alice@example.com")
    user_b = register_and_login(client, name="Bob", email="bob@example.com")

    headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    # Unauthenticated access is rejected
    assert client.get("/api/v1/projects").status_code == 401
    assert client.post("/api/v1/projects", json={"title": "No Auth"}).status_code == 401

    # User A creates two projects
    create_1 = client.post(
        "/api/v1/projects",
        headers=headers_a,
        json={
            "title": "Linear Algebra - MIT 18.06",
            "description": "Foundational lecture notes workspace",
            "source_type": "youtube_playlist",
        },
    )
    assert create_1.status_code == 201
    project_1 = create_1.json()
    assert project_1["title"] == "Linear Algebra - MIT 18.06"
    assert project_1["status"] == "draft"

    create_2 = client.post(
        "/api/v1/projects",
        headers=headers_a,
        json={"title": "Algorithms Lecture 1"},
    )
    assert create_2.status_code == 201

    # List returns only User A's projects with pagination metadata
    list_a = client.get("/api/v1/projects?limit=1&offset=0", headers=headers_a)
    assert list_a.status_code == 200
    assert list_a.json()["total"] == 2
    assert len(list_a.json()["items"]) == 1

    list_b = client.get("/api/v1/projects", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.json()["total"] == 0
    assert list_b.json()["items"] == []

    # User A can fetch owned project
    get_a = client.get(f"/api/v1/projects/{project_1['id']}", headers=headers_a)
    assert get_a.status_code == 200
    assert get_a.json()["id"] == project_1["id"]

    # User B cannot view or delete User A's project
    forbidden_get = client.get(f"/api/v1/projects/{project_1['id']}", headers=headers_b)
    assert forbidden_get.status_code == 403

    forbidden_del = client.delete(f"/api/v1/projects/{project_1['id']}", headers=headers_b)
    assert forbidden_del.status_code == 403

    # Non-existent project returns 404
    missing = client.get(f"/api/v1/projects/{uuid4()}", headers=headers_a)
    assert missing.status_code == 404

    # User A deletes owned project
    deleted = client.delete(f"/api/v1/projects/{project_1['id']}", headers=headers_a)
    assert deleted.status_code == 204

    after_delete = client.get(f"/api/v1/projects/{project_1['id']}", headers=headers_a)
    assert after_delete.status_code == 404
