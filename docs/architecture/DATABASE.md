# Database Schema & Migrations

TakeNotes uses **SQLAlchemy 2.x** with **Alembic** migrations targeting **PostgreSQL 16+** (with compatible `Uuid` and `JSON` types that also run against SQLite for local testing).

## Entity Relationship Diagram

```text
users (1) ──────< (N) projects
  │
  └──────< (N) ai_provider_configurations
```

## Tables

### `users`
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `UUID` | Primary Key |
| `name` | `VARCHAR(120)` | Not Null |
| `email` | `VARCHAR(320)` | Not Null, Unique, Indexed |
| `hashed_password` | `VARCHAR(512)` | Not Null (Argon2id hash) |
| `is_active` | `BOOLEAN` | Not Null, Default `true` |
| `created_at` | `TIMESTAMPTZ` | Not Null |
| `updated_at` | `TIMESTAMPTZ` | Not Null |

### `projects`
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `UUID` | Primary Key |
| `user_id` | `UUID` | Foreign Key -> `users.id` (`ON DELETE CASCADE`), Indexed |
| `title` | `VARCHAR(200)` | Not Null |
| `description` | `TEXT` | Nullable |
| `status` | `VARCHAR(32)` | Not Null, Default `'draft'` |
| `source_type` | `VARCHAR(32)` | Nullable |
| `source_url` | `VARCHAR(1024)` | Nullable |
| `created_at` | `TIMESTAMPTZ` | Not Null |
| `updated_at` | `TIMESTAMPTZ` | Not Null |

Composite index: `ix_projects_user_id_created_at (user_id, created_at)`.

### `ai_provider_configurations`
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `UUID` | Primary Key |
| `user_id` | `UUID` | Foreign Key -> `users.id` (`ON DELETE CASCADE`), Indexed |
| `provider_name` | `VARCHAR(64)` | Not Null, Indexed |
| `default_model` | `VARCHAR(128)` | Not Null |
| `is_active` | `BOOLEAN` | Not Null, Default `true` |
| `configuration_metadata` | `JSONB` (PostgreSQL) / `JSON` | Not Null (non-secret preferences only) |
| `created_at` | `TIMESTAMPTZ` | Not Null |
| `updated_at` | `TIMESTAMPTZ` | Not Null |

Unique constraint: `uq_ai_provider_user_provider (user_id, provider_name)`.

> **Security Note:** Raw AI provider API keys are never stored in the database.

## Running Migrations

```bash
cd backend
# Apply all migrations
alembic upgrade head

# Verify schema matches ORM models
alembic check

# Create a new migration after editing ORM models
alembic revision --autogenerate -m "describe change"
```
