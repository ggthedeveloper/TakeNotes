# TakeNotes

**Turn Every Lecture Into Better Notes.**

TakeNotes is a full-stack study workspace built with FastAPI and React that transforms lecture videos, playlists, and transcripts into structured, teaching-faithful study notes, customizable handwritten pages, and multi-format study documents.

It runs completely offline on macOS using local SQLite storage and deterministic demo fixtures at zero API cost, while supporting optional user-supplied AI providers protected inside **macOS Keychain**.

---

## Project Overview

Generic video summarizers strip away derivations, skip intuitive explanations, and scramble a professor's teaching progression. **TakeNotes** solves this by preserving each lecture's exact pedagogical flow:

- **Single lectures & full playlists**: Maintains original lecture order while synthesizing cross-lecture concepts and a unified Table of Contents.
- **Faithful structured notes**: Organizes transcripts into prerequisite intuition, formal definitions, mathematical equations, worked examples, revision summaries, and diagrams.
- **Handwritten & studio output**: Compiles custom TrueType handwriting fonts from user ink samples or applies bundled styles alongside clean typographic exports.
- **Offline-first privacy**: Stores study projects, transcripts, notes, and exports locally without sending user data externally unless you explicitly trigger a configured AI provider test or generation.

---

## Key Features

1. **Authentication & Workspaces**: JWT authentication, per-user resource isolation, project management, theme preferences, and onboarding state persistence.
2. **YouTube & Source Ingestion**: URL validation, playlist structure handling via official interfaces, SRT/VTT subtitle parsing with timestamp navigation, and audio upload validation.
3. **Lecture Understanding Pipeline**: Structured extraction of topics, concepts, equations, timestamps, and cross-lecture references using Pydantic schema validation.
4. **Structured Study Notes & Versioning**: Detailed, exam-ready, and topic-wise notes generation with an interactive editor and immutable version history.
5. **Multilingual Support**: English, Hindi (Devanagari glyph shaping via HarfBuzz + FreeType), and Hinglish rendering across notes and exports.
6. **Handwriting Synthesis**: Bundled sample handwriting presets plus personalized `.ttf` font generation from uploaded glyph sheets, rendered onto lined, grid, cream, or clean notebook pages.
7. **Document Studio (7 Export Formats)**: Export notes as **Professional PDF**, **Handwritten PDF**, offline **HTML** (sanitized against XSS), **Markdown**, **TXT**, **PNG**, and **SVG**.
8. **Interactive Offline Demo Showcase**: Zero-cost guided walkthrough and full two-lecture *Linear Algebra* sample course isolated from user projects.
9. **Provider-Independent AI Architecture**: Supports Google Gemini, OpenAI, Anthropic, OpenRouter, Ollama (`localhost`), Whisper/OpenAI transcription, and the offline Mock adapter.
10. **macOS Keychain Credential Store**: Stores optional API keys strictly in macOS Keychain (`security` CLI via subprocess stdin)—never in SQLite, `.env` runtime dumps, `localStorage`, or API responses.
11. **Local Backup & Recovery**: User-initiated WAL-consistent ZIP snapshots (`sqlite3.Connection.backup()`), SHA-256 manifest verification, schema checks, and staged restoration with automatic pre-restore safety backups.
12. **One-Command Startup (`./start.sh`)**: Starts FastAPI, Vite, health verification, and Chrome on macOS with clean `Ctrl+C` shutdown.

---

## Architecture

```mermaid
flowchart LR
    UI["React 19 + TypeScript + Vite SPA"] -->|"REST API (/api/v1)"| API["FastAPI Backend"]
    API --> AUTH["JWT Auth & Ownership Guard"]
    API --> JOBS["Background Jobs & Recovery"]
    API --> DB["SQLAlchemy + Alembic (SQLite WAL / PostgreSQL 16)"]
    API --> AI["Provider Registry (Mock / Gemini / OpenAI / Anthropic / OpenRouter / Ollama)"]
    AI -.->|"macOS security stdin"| KC["macOS Keychain Secret Store"]
    API --> HW["Handwriting Engine (uharfbuzz + FT2Font)"]
    API --> EXP["Document Studio Renderers (PDF / HTML / MD / TXT / PNG / SVG)"]
    API --> BKP["BackupService (Online SQLite Backup + SHA-256 ZIP)"]
```

- **Frontend (`frontend/`)**: React 19, TypeScript, Vite, Tailwind CSS, TanStack React Query, Zustand state stores.
- **Backend (`backend/`)**: FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic migrations, HarfBuzz (`uharfbuzz`), ReportLab/Matplotlib rendering, Python `zipfile` + `sqlite3` online backup.
- **Infrastructure Profiles**: Local single-user mode uses WAL-enabled SQLite and in-process background job execution; container profiles target PostgreSQL 16 and Redis 7 (`docker-compose.yml`, `docker-compose.prod.yml`).

---

## Tech Stack

- **Backend**: Python 3.13, FastAPI, Uvicorn, SQLAlchemy 2, Alembic, Pydantic v2, httpx, PyJWT, Passlib/bcrypt, ReportLab, uharfbuzz, FontTools
- **Frontend**: React 19, TypeScript, Vite 6, Tailwind CSS, React Router, TanStack Query, Zustand, Lucide React
- **Tooling & QA**: Pytest, Ruff, Vitest, Testing Library, ESLint, Prettier

---

## Screenshots

### Workspace Landing
![TakeNotes Landing Workspace](docs/screenshots/landing-workspace.png)

### Interactive Offline Demo Showcase
![TakeNotes Interactive Demo Showcase](docs/screenshots/interactive-demo.png)

### Local Backup & Integrity Verification
![TakeNotes Backup and Recovery](docs/screenshots/backup-and-recovery.png)

---

## Installation (macOS)

Prerequisites:
- macOS with **Python 3.11+** (tested on Python 3.13)
- **Node.js 20+** and `npm`
- Optional: Google Chrome (opened automatically by `./start.sh` if installed)

1. Clone the repository:
   ```bash
   git clone https://github.com/ggthedeveloper/TakeNotes.git
   cd TakeNotes
   ```

2. Create the backend virtual environment and install pinned dependencies:
   ```bash
   cd backend
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.lock
   .venv/bin/alembic upgrade head
   cd ..
   ```

3. Install frontend dependencies:
   ```bash
   cd frontend
   npm ci
   cd ..
   ```

4. Optionally copy the example environment template (defaults to local SQLite, `REDIS_ENABLED=false`, and offline `mock` mode without requiring external services; PostgreSQL/Redis settings remain available commented in `.env.example`):
   ```bash
   cp .env.example .env
   ```

---

## Running the Application

Start both the FastAPI backend and Vite frontend with one command from the repository root:

```bash
./start.sh
```

The launcher verifies dependencies and database readiness, waits for health checks, and opens `http://127.0.0.1:5173` in Chrome. Press `Ctrl+C` in the terminal to cleanly terminate both spawned processes.

See [Quick Start](docs/setup/QUICK_START.md), [Update & Restart](docs/setup/UPDATE_AND_RESTART.md), and [Troubleshooting](docs/setup/TROUBLESHOOTING.md) for details.

---

## AI Provider Configuration

By default, **TakeNotes runs in offline Mock / Demo mode (`mock`)** with no network calls or API charges.

To connect a live provider:
1. Open **Settings → AI Providers** in the app.
2. Select Google Gemini, OpenAI, Anthropic, OpenRouter, or a local Ollama server (`http://localhost:11434`).
3. Enter your API key — it is saved directly to **macOS Keychain** (`com.lecturenote.ai.provider-credentials`), never written to SQLite or frontend storage.
4. Saving a key never makes external requests automatically; clicking **Test Connection** asks for explicit confirmation first.

Read more in [AI Provider Setup](docs/setup/AI_PROVIDER_SETUP.md), [macOS Keychain Security](docs/user-guide/MACOS_KEYCHAIN_SECURITY.md), and [Provider Cost & Usage Guardrails](docs/user-guide/PROVIDER_COST_AND_USAGE.md).

---

## Demo Mode

No API key is required to explore TakeNotes:
- Open `/welcome` or `/demo` (or click **Explore Demo**) to launch the **Linear Algebra — Complete Lecture Series** demo workspace.
- Includes two lectures (*Vector Spaces, Subspaces & Basis* and *Eigenvalues, Eigenvectors & Transformations*) with timestamped transcripts, transcript-to-notes comparisons, sample handwriting sheets, and live 7-format exports.
- Demo records are explicitly flagged and isolated from user projects and support safe **Reset Demo** without touching personal workspaces.

See [Interactive Demo Guide](docs/user-guide/INTERACTIVE_DEMO_GUIDE.md) and [Demo Mode](docs/user-guide/DEMO_MODE.md).

---

## Backup & Recovery

Manage local backups under **Settings → Backup & Recovery**:
- **Create Backup**: Produces `lecturenote_backup_YYYYMMDD_HHMMSS.zip` containing an online WAL-consistent SQLite snapshot, uploads/handwriting/exports assets, non-secret settings, and SHA-256 `manifest.json`.
- **Verify Backup**: Validates ZIP structure, per-file SHA-256 digests, `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, Alembic schema compatibility, and exclusion of secret artifacts.
- **Staged Restore**: Creates a mandatory `safety_pre_restore_*.zip` archive first, validates the candidate in temporary staging, and rolls back automatically if replacement fails.

See [Backup & Recovery User Guide](docs/user-guide/BACKUP_AND_RECOVERY_USER_GUIDE.md), [Backup Archive Format](docs/architecture/BACKUP_ARCHIVE_FORMAT.md), and [Restore Safety & Limitations](docs/user-guide/RESTORE_SAFETY_AND_LIMITATIONS.md).

---

## Documentation Index

- **Setup & Operations**: [docs/setup/](docs/setup/QUICK_START.md) — `QUICK_START.md`, `FIRST_TIME_SETUP.md`, `INSTALLATION.md`, `AI_PROVIDER_SETUP.md`, `ENVIRONMENT_VARIABLES.md`, `DATABASE_SETUP.md`, `PRODUCTION_DEPLOYMENT.md`, `TROUBLESHOOTING.md`
- **User Guides**: [docs/user-guide/](docs/user-guide/DEMO_MODE.md) — `DEMO_MODE.md`, `INTERACTIVE_DEMO_GUIDE.md`, `DEMO_WALKTHROUGH.md`, `BACKUP_AND_RECOVERY_USER_GUIDE.md`, `RESTORE_SAFETY_AND_LIMITATIONS.md`, `MACOS_KEYCHAIN_SECURITY.md`, `PROVIDER_COST_AND_USAGE.md`
- **Architecture & Internals**: [docs/architecture/](docs/architecture/ARCHITECTURE.md) — `ARCHITECTURE.md`, `API.md`, `DATABASE.md`, `AI_PROVIDER_INTEGRATION.md`, `NOTES_GENERATION.md`, `HANDWRITING_ENGINE.md`, `PDF_RENDERING.md`, `EXPORT_SECURITY.md`, `BACKUP_ARCHIVE_FORMAT.md`

---

## Verification & Testing

Run backend checks:
```bash
cd backend
.venv/bin/ruff check app tests
.venv/bin/pytest -v
```

Run frontend checks:
```bash
cd frontend
npm run format:check
npm run lint
npm test
npx tsc -b --noEmit
npm run build
```

> **Environment Scope Note**: Local macOS verification uses WAL-mode SQLite, deterministic mock AI fixtures, and browser automation in Chrome. PostgreSQL 16 and Redis 7 integration tests are designed for CI/container environments (`POSTGRES_INTEGRATION_URL` / `REDIS_URL`) and are skipped when those services are not running locally; live paid AI API calls are never executed automatically during tests.

---

## License

Released under the [MIT License](LICENSE).
