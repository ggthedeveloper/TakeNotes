# TakeNotes System Architecture

## Overview

TakeNotes is a local-first full-stack web application designed around **FastAPI** (Python 3.13), **React 19 + TypeScript + Vite**, and **SQLite (WAL mode)** by default, with optional container profiles targeting PostgreSQL 16 and Redis 7. External AI providers and YouTube APIs are strictly opt-in; out of the box, the entire application operates offline at ₹0 cost using local deterministic mock adapters, an isolated Linear Algebra demo course, and manual `.srt` / `.vtt` / `.txt` transcript ingestion.

---

## Architecture Diagram

```mermaid
flowchart TB
    User(["Student / Reviewer Browser (Chrome)"])

    subgraph Frontend["Frontend SPA (React 19 + TypeScript + Vite 6 + Tailwind v4)"]
        UI["Pages & Workspaces<br/>Dashboard · Create · Source · Notes Studio · Demo · Handwriting · Document Studio · Settings"]
        Render["Client Renderers<br/>KaTeX (trust: false) · Declarative React SVG Mermaid · Sandboxed HTML Preview"]
        State["State & Data Layer<br/>TanStack Query · Zustand (Auth & Theme) · Fetch ApiClient"]
        UI --> Render
        UI --> State
    end

    User --> UI
    State -->|"REST / JSON (/api/v1) + Bearer JWT"| API

    subgraph Backend["Backend Service (FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic)"]
        API["API Layer & Middleware<br/>Auth · CORS · Security Headers · Rate Limiting · SecretRedactingFilter"]
        Jobs["Processing & Recovery<br/>ProcessingJob State · In-Process Runner · Worker CLI"]

        subgraph Ingestion["Source & Transcript Pipeline (app/ingestion, app/transcripts)"]
            YT["YouTube Client & URL Guard<br/>(Optional: requires YOUTUBE_API_KEY)"]
            MT["Manual Transcript Ingestion<br/>(.srt / .vtt / plain text + Upload Validation)"]
            Pre["Transcript Preprocessor & Token-Aware Chunker<br/>(app/understanding)"]
            YT --> Pre
            MT --> Pre
        end

        subgraph AI["Provider-Independent AI Layer (app/providers)"]
            Reg["ProviderRegistry & Resilience Wrapper<br/>(Timeout · Retry · No Silent Model Fallback)"]
            Mock["Default: Mock Adapters (Offline, ₹0)"]
            OptAI["Optional External Adapters<br/>Gemini · OpenAI · Anthropic · OpenRouter · Whisper · Local Ollama"]
            Reg --> Mock
            Reg -.->|"Explicit User Selection & Key"| OptAI
        end

        subgraph Notes["Structured Notes & Verification (app/notes)"]
            Gen["Notes Generator & Playlist Synthesis<br/>(Preserves Teaching Order & Timestamp Refs)"]
            Ver["Math Verifier & Diagram Builder<br/>(Symbolic Checks & Grounded Mermaid Specs)"]
            Gen --> Ver
        end

        subgraph Studio["Handwriting & Document Export (app/handwriting, app/exports)"]
            HW["Handwriting Engine<br/>uharfbuzz Deva/Latn Shaping · FT2Font · FontTools Custom TTF"]
            Exp["Multi-Format Exporters<br/>ReportLab PDF · Handwritten PDF · PNG · Sanitized HTML · MD · TXT · SVG"]
        end

        subgraph Safety["Local Persistence & Backup (app/db, app/services/backup_service.py)"]
            DB[("SQLite WAL Database<br/>(Default Local Store)")]
            FS[("Local Filesystem Storage<br/>Uploads · Fonts · Exports · Backups")]
            Bkp["BackupService<br/>sqlite3 Online Backup · SHA-256 ZIP Manifest · Staged Restore"]
        end

        API --> Jobs
        API --> Ingestion
        Pre --> Reg
        Reg --> Notes
        Notes --> Studio
        API --> DB
        API --> FS
        API --> Bkp
        Bkp --> DB
        Bkp --> FS
    end

    KC[("macOS Keychain (/usr/bin/security)<br/>API Keys via stdin Only")]
    Reg -.->|"MacOSKeychainSecretStore"| KC
    OptDB[("Optional: PostgreSQL 16 + Redis 7<br/>(CI / Docker Compose Only)")]
    DB -.->|"Configured via DATABASE_URL / REDIS_ENABLED=true"| OptDB
```

---

## Core Architectural Principles

### 1. Local-First Default vs. Optional Infrastructure
- **Default local execution (`₹0` / offline):** `Settings` (`backend/app/core/config.py`) defaults to `DATABASE_URL=sqlite:///./lecturenote_dev.db`, `REDIS_ENABLED=false`, and `AI_DEFAULT_PROVIDER=mock`. SQLite runs with Write-Ahead Logging (WAL) enabled for reliable concurrent local reads.
- **Optional external services (dashed lines in diagram):** PostgreSQL 16, Redis 7 (`REDIS_ENABLED=true`), YouTube Data API v3 (`YOUTUBE_API_KEY`), external LLM providers, and local Ollama (`http://localhost:11434`) activate only when explicitly configured.

### 2. Clean Backend Layering
1. **API Endpoints (`backend/app/api/v1/endpoints/`):** Typed HTTP routing, JWT dependency injection (`get_current_user`), Pydantic v2 request/response validation, and OpenAPI schema generation.
2. **Services (`backend/app/services/`):** Domain orchestration covering auth, projects, YouTube + manual ingestion, understanding, notes versioning, handwriting, exports, demo isolation, AI provider configuration, and backup/restore.
3. **Repositories & Models (`backend/app/repositories/`, `backend/app/db/models/`):** SQLAlchemy 2 ORM queries with strict user-ownership filtering (`user_id`) and Alembic migrations across all tables (`users`, `projects`, `sources`, `lectures`, `transcripts`, `transcript_segments`, `lecture_analyses`, `playlist_analyses`, `notes_documents`, `notes_document_versions`, `handwriting_profiles`, `document_exports`, `processing_jobs`, `ai_provider_configurations`).

### 3. Provider-Independent AI & Keychain Security
- **Adapter Contract (`app/providers/interfaces/base.py`):** Business pipelines depend only on `BaseLLMProvider`, `BaseEmbeddingProvider`, `BaseTranscriptionProvider`, and `BaseVisionProvider`, never importing vendor SDKs directly.
- **Credential Isolation (`app/providers/secret_store.py`):** Optional API keys are stored via `/usr/bin/security` in **macOS Keychain** (`com.lecturenote.ai.provider-credentials`) passed over stdin rather than CLI arguments. Keys never enter SQLite, `.env` runtime dumps, frontend `localStorage`, API responses, or logs (`SecretRedactingFilter`).
- **Explicit Consent & No Silent Fallback:** Selecting or saving a provider never triggers automatic network calls; connection tests require user confirmation. Failed external providers raise typed errors rather than silently substituting Mock output.

### 4. Ingestion, Understanding & Math/Diagram Grounding
- **YouTube & Manual Transcripts:** `app/ingestion/` validates YouTube URLs against SSRF patterns while `app/transcripts/` provides SRT, VTT, and plain-text parsing (`parse_srt`, `parse_vtt`, `parse_plain_text_transcript`) with binary/UTF-8 upload screening. Missing `YOUTUBE_API_KEY` returns `HTTP 503`, and the UI offers a one-click fallback to **Manual Transcript (Offline)**.
- **Understanding (`app/understanding/`):** `preprocessor.py` detects English, Hindi, and Hinglish script patterns and cleans filler noise; `chunker.py` builds token-aware overlapping windows preserving teaching sequence and segment IDs; `validator.py` verifies `SourceReference` grounding against actual transcript timestamps.
- **Notes Generation (`app/notes/`):** Generates mode-specific sections (`professor`, `detailed`, `beginner`, `exam`, `revision`, `custom`) with symbolic checks (`math_verifier.py`), grounded Mermaid flowcharts (`diagrams.py`), coverage audits (`coverage.py`), and immutable version history (`notes_document_versions`).

### 5. Multilingual Handwriting, Safe Exports & Backup
- **Handwriting Engine (`app/handwriting/`):** `registry.py` separates Latin and Devanagari (`Deva`) runs for **HarfBuzz (`uharfbuzz`)** shaping so Indic reordering (`ि`) and conjuncts (`क्ष`, `त्र`, `ज्ञ`) shape properly inside fonts like `Kalam-Regular.ttf`. `renderer.py` composites FreeType (`FT2Font`) glyph bitmaps with cluster-locked organic baseline variation onto A4/Letter/custom ruled/grid/plain/dotted pages and compiles personalized `.ttf` files via `fonttools`.
- **Exports & Viewer Security (`app/exports/`, `frontend/src/features/notes/NotesViewer.tsx`):** Produces Professional PDF (ReportLab), Handwritten PDF, PNG, sanitized standalone HTML (CSP/XSS hardened), Markdown, TXT, and SVG. On the client, `NotesViewer.tsx` renders math via locally bundled KaTeX (`trust: false`) and renders Mermaid graphs strictly using declarative React `<svg>` JSX (no raw HTML/SVG script injection).
- **Backup & Recovery (`backend/app/services/backup_service.py`, `backend/app/db/sqlite_backup.py`):** Captures WAL-consistent SQLite snapshots via `sqlite3.Connection.backup()` plus storage assets and SHA-256 `manifest.json` inside `lecturenote_backup_*.zip`. Keychain credentials and `.env` secrets are explicitly excluded. Restore validates integrity/FKs/schema in temporary staging after creating a `safety_pre_restore_*.zip` snapshot.

---

## Related Deep-Dive Documents

- [API Contract Summary](API.md)
- [Database Schema & Migrations](DATABASE.md)
- [AI Provider Integration](AI_PROVIDER_INTEGRATION.md)
- [Notes Generation & Math Verification](NOTES_GENERATION.md)
- [Handwriting Engine & Devanagari Support](HANDWRITING_ENGINE.md)
- [Export Security](EXPORT_SECURITY.md)
- [Backup Archive Format](BACKUP_ARCHIVE_FORMAT.md)
