# API Reference (`/api/v1`)

All endpoints return JSON. Errors follow a consistent envelope:

```json
{
  "error": {
    "code": "authentication_failed",
    "message": "Invalid email or password.",
    "details": null
  }
}
```

Interactive Swagger / OpenAPI documentation is served at `/docs` and `/openapi.json`.

---

## Health

### `GET /api/v1/health`
Returns application status and optional Redis status. Public.

**Response `200 OK`:**
```json
{
  "status": "ok",
  "app_name": "TakeNotes",
  "version": "0.1.0",
  "environment": "development",
  "redis": {
    "enabled": false,
    "status": "disabled",
    "detail": "Redis is disabled by configuration"
  }
}
```

### `GET /api/v1/health/database`
Executes `SELECT 1` against the configured database. Public.

**Response `200 OK`:**
```json
{
  "status": "ok",
  "database": "connected",
  "detail": "Connected (postgresql)"
}
```
Returns `503 Service Unavailable` if the database cannot be reached.

---

## Authentication

### `POST /api/v1/auth/register`
Creates a new user account with Argon2id password hashing and returns a JWT access token. Rate-limited.

**Request:**
```json
{
  "name": "Ada Lovelace",
  "email": "ada@example.com",
  "password": "StrongPassword123!"
}
```

**Response `201 Created`:**
```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": "uuid",
    "name": "Ada Lovelace",
    "email": "ada@example.com",
    "is_active": true,
    "created_at": "2026-12-07T09:00:00Z",
    "updated_at": "2026-12-07T09:00:00Z"
  }
}
```

### `POST /api/v1/auth/login`
Authenticates email/password credentials and returns a JWT access token. Rate-limited.

**Request:**
```json
{
  "email": "ada@example.com",
  "password": "StrongPassword123!"
}
```

**Response `200 OK`:** Same schema as `register`. Returns `401 Unauthorized` on invalid credentials.

### `GET /api/v1/auth/me`
Requires `Authorization: Bearer <token>`. Returns the authenticated user's profile (`200 OK`).

### `PATCH /api/v1/auth/me`
Requires `Authorization: Bearer <token>`. Updates the authenticated user's display `name`.

---

## Projects

All `/api/v1/projects` routes require `Authorization: Bearer <token>`.

### `GET /api/v1/projects?limit=20&offset=0`
Returns paginated projects owned by the authenticated user.

**Response `200 OK`:**
```json
{
  "items": [
    {
      "id": "uuid",
      "user_id": "uuid",
      "title": "Linear Algebra - MIT 18.06",
      "description": "Course workspace",
      "status": "draft",
      "source_type": null,
      "source_url": null,
      "created_at": "2026-12-07T09:00:00Z",
      "updated_at": "2026-12-07T09:00:00Z"
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

### `POST /api/v1/projects`
Creates a project owned by the authenticated user (`201 Created`).

**Request:**
```json
{
  "title": "Linear Algebra - MIT 18.06",
  "description": "Course workspace"
}
```

### `GET /api/v1/projects/{project_id}`
Returns the project if owned by the current user (`200 OK`). Returns `403 Forbidden` if owned by another user, or `404 Not Found` if it does not exist.

### `DELETE /api/v1/projects/{project_id}`
Deletes an owned project (`204 No Content`). Returns `403 Forbidden` if owned by another user, or `404 Not Found`.

---

## AI Providers

### `GET /api/v1/providers`
Returns supported provider types, capabilities, default models, and non-secret configuration flags (`is_implemented`, `is_configured`). Never exposes API keys.
