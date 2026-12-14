# TakeNotes

**Turn Every Lecture Into Better Notes.**

TakeNotes is a local-first full-stack study workspace built with **FastAPI** and **React 19** that converts lecture videos, playlists, and transcripts into structured, teaching-faithful study notes, customizable handwritten pages, and multi-format study documents.

It runs completely offline on macOS using SQLite (WAL mode) and deterministic demo/mock workflows at zero API cost, while isolating optional external AI provider keys inside **macOS Keychain**.

---

## Table of Contents

- [Problem Statement](#problem-statement)
- [Why TakeNotes](#why-takenotes)
- [Core Features](#core-features)
- [Application Screenshots](#application-screenshots)
- [User Workflow](#user-workflow)
- [Architecture Overview](#architecture-overview)
- [Technology Stack](#technology-stack)
- [Installation (macOS)](#installation-macos)
- [Running Locally](#running-locally)
- [Offline Demo Mode](#offline-demo-mode)
- [AI Provider Configuration](#ai-provider-configuration)
- [Exports, Backup & Recovery](#exports-backup--recovery)
- [Verification & Testing](#verification--testing)
- [Security & Privacy](#security--privacy)
- [Known Limitations](#known-limitations)
- [Roadmap & Portfolio Documentation](#roadmap--portfolio-documentation)
- [License](#license)

---

## Problem Statement

Generic video summarizers and prompt-based chatbots compress lectures into short, shallow bullet lists. In technical subjects—mathematics, engineering, computer science, or bilingual STEM classrooms—that compression introduces three concrete failures:

1. **Broken pedagogical sequence:** Intuitive motivations, prerequisites, and step-by-step derivations are stripped out or reordered.
2. **Broken math & multilingual text:** Raw LaTeX formulas leak into notes, and Devanagari / Hinglish terminology is dropped or distorted during PDF and handwriting export.
3. **Cloud lock-in & key exposure:** Many tools cannot function offline without paid LLM keys or risk writing credentials into plaintext config files and client storage.

---

## Why TakeNotes

TakeNotes approaches lecture note-taking as a structured, verifiable pipeline rather than a single prompt:

- **Preserves teaching flow:** Structures notes around the speaker's actual progression, linking concepts, definitions, worked examples, and equations back to timestamped transcript segments.
- **Works offline out of the box (₹0 default):** Includes an isolated two-lecture *Linear Algebra* demo workspace, manual `.srt`/`.vtt`/`.txt` transcript ingestion, and local deterministic adapters so every core UI and export workflow runs with zero internet or API billing.
- **Multilingual handwriting & print studio:** Shapes English, Hindi (Devanagari via HarfBuzz), and Hinglish text onto ruled, grid, plain, or dotted notebook pages—including compiling personalized `.ttf` fonts from user ink samples.
- **Defense-in-depth local security:** Stores optional AI keys only in **macOS Keychain** (`security` CLI via stdin), blocks script/link injection in KaTeX (`trust: false`), renders diagrams with declarative React `<svg>`, and protects user data with WAL-safe SHA-256 verified SQLite ZIP backups.

---

## Core Features

1. **Accounts & Project Workspaces:** Argon2 authentication (`argon2-cffi`), JWT access tokens, per-user data isolation, project/course organization, onboarding state persistence, and light/dark themes.
2. **YouTube & Offline Manual Ingestion:** SSRF-guarded YouTube URL/playlist validation (when `YOUTUBE_API_KEY` is provided server-side) plus one-click offline **Manual Transcript Ingestion** accepting pasted text or `.srt` / `.vtt` / `.txt` uploads in English, Hindi, and Hinglish.
3. **Lecture Understanding Pipeline:** Language detection (`en`, `hi`, `hinglish`), token-aware overlapping chunking, and Pydantic-validated topic/concept/equation extraction anchored to transcript timestamps.
4. **Structured Notes Studio & Versioning:** Six generation modes (`professor`, `detailed`, `beginner`, `exam`, `revision`, `custom`), inline/block KaTeX math rendering, declarative Mermaid flowchart SVGs with raw source toggle, coverage reports, optimistic conflict protection (`409`), and immutable version history.
5. **Multilingual Handwriting Engine:** Six bundled Open Font License / Apache 2.0 presets (`Neat Student`, `Natural Classroom`, `Clean Cursive`, `Compact Handwriting`, `Organized Academic (Kalam)` with 1,027 Devanagari/Latin glyphs, plus math layout presets) alongside OpenCV glyph extraction and FontTools `.ttf` font compilation.
6. **Document Studio (7 Export Formats):** Generates **Professional PDF** (ReportLab + TOC), **Handwritten PDF**, **PNG** page bundles, sanitized standalone offline **HTML**, **Markdown**, **TXT**, **SVG** diagrams, and playlist ZIP archives.
7. **Interactive Offline Demo Showcase:** Nine-step guided product tour built around *Linear Algebra — Complete Lecture Series*, isolated `[DEMO]` flagging, side-by-side Transcript vs. Study Notes comparison, and non-destructive `Reset Demo`.
8. **Provider-Independent AI & macOS Keychain:** Unified adapter registry supporting Mock (`mock-lecture-v1`, default), Google Gemini, OpenAI, Anthropic, OpenRouter, local Ollama (`http://localhost:11434`), and Whisper interfaces. Credentials stay in macOS Keychain; external tests require explicit confirmation.
9. **Local Backup & Staged Recovery:** Online WAL-consistent SQLite backups (`sqlite3.Connection.backup()`), SHA-256 `manifest.json` verification, `PRAGMA integrity_check` + `foreign_key_check`, automatic `safety_pre_restore_*.zip` creation, and rollback safety.
10. **One-Command Local Startup (`./start.sh`):** Validates environment/dependencies, applies Alembic migrations, starts FastAPI + Vite, waits for health endpoints, opens Chrome, and shuts down cleanly on `Ctrl+C`.

---

## Application Screenshots

All screenshots below were captured directly from the running local application (`1440×900` Light Mode) using synthetic demo data.

### Workspace Dashboard & Demo Isolation
![TakeNotes Dashboard](docs/screenshots/dashboard.png)

### Offline Manual Transcript Ingestion (Multilingual `.srt`/`.vtt`/`.txt`)
![Manual Transcript Ingestion](docs/screenshots/create-manual-transcript.png)

### Notes Studio — KaTeX Equations & Multilingual Support
![Notes Studio with KaTeX Math and Hindi Text](docs/screenshots/notes-katex-multilingual.png)

### Interactive Offline Demo — Transcript vs. Notes & SVG Flowchart
![Interactive Demo Comparison](docs/screenshots/interactive-demo.png)

### Document Studio — Ruled Handwritten Preview & 7 Export Formats
![Document Studio Preview](docs/screenshots/document-studio.png)

### Local Backup & Integrity Verification
![Backup and Recovery](docs/screenshots/backup-and-recovery.png)

Additional verified screenshots in [`docs/screenshots/`](docs/screenshots/):
- [`landing-workspace.png`](docs/screenshots/landing-workspace.png) — Public landing page
- [`source-analysis.png`](docs/screenshots/source-analysis.png) — Structured lecture analysis & teaching sequence
- [`handwriting-studio.png`](docs/screenshots/handwriting-studio.png) — License-verified font gallery (including Devanagari)
- [`settings-ai-providers.png`](docs/screenshots/settings-ai-providers.png) — Keychain-backed AI provider configuration cards

---

## User Workflow

1. **Launch:** Run `./start.sh` from the repository root and register or explore the offline demo at `http://localhost:5173`.
2. **Add Source (`/create`):** Paste a YouTube video/playlist URL (if configured) or switch to **Manual Transcript (Offline)** to create a course and upload `.srt`, `.vtt`, or `.txt` notes in English, Hindi, or Hinglish.
3. **Understand (`/sources/:id`):** Inspect timestamped transcript cues and run **Analyze Lecture** to extract topics, definitions, and formulas with segment traceability.
4. **Generate & Refine Notes (`/notes/:id`):** Generate structured study notes, view KaTeX equations and Mermaid diagrams in Read Mode, edit content safely in Edit Mode, and restore prior snapshots from version history.
5. **Customize Handwriting (`/handwriting`):** Preview bundled handwriting presets (including `Kalam` Devanagari support) or print sample sheets to compile your own `.ttf` font.
6. **Export (`/studio`):** Preview rendered pages and export Professional PDF, Handwritten PDF, offline HTML, Markdown, TXT, PNG, or SVG files.
7. **Protect Local Data (`/settings`):** Optionally add API credentials into macOS Keychain under **AI Providers**, and create/verify/restore local ZIP backups under **Backup & Recovery**.

---

## Architecture Overview

```mermaid
flowchart LR
    UI["React 19 + TypeScript + Vite SPA"] -->|"REST JSON (/api/v1) + Bearer JWT"| API["FastAPI Backend"]
    API --> AUTH["Argon2 + JWT Ownership Guard"]
    API --> INGEST["YouTube (Optional) & Manual Transcripts (.srt/.vtt/.txt)"]
    INGEST --> PRE["Preprocessing, Language Detection & Token Chunking"]
    PRE --> AI["ProviderRegistry (Default: Mock; Optional: Gemini/OpenAI/Anthropic/OpenRouter/Ollama)"]
    AI -.->|"macOS security stdin"| KC[("macOS Keychain")]
    AI --> NOTES["Notes Generator, Math Verifier & Grounded Diagrams"]
    NOTES --> HW["Handwriting Engine (uharfbuzz Deva/Latn + FT2Font + FontTools)"]
    NOTES --> EXP["Document Studio Exporters (PDF / HTML / MD / TXT / PNG / SVG)"]
    API --> DB[("SQLite WAL (Default)")]
    DB -.->|"Optional CI / Docker"| PG[("PostgreSQL 16 + Redis 7")]
    API --> BKP["BackupService (Online SQLite Backup + SHA-256 ZIP)"]
```

See the full component breakdown and data-flow diagram in [`docs/architecture/ARCHITECTURE.md`](docs/architecture/ARCHITECTURE.md).

---

## Technology Stack

Verified directly against [`backend/requirements.lock`](backend/requirements.lock) and [`frontend/package.json`](frontend/package.json):

### Frontend
- **UI & Routing:** React `^19.0.0`, React DOM `^19.0.0`, React Router `^7.2.0`, Tailwind CSS `^4.0.9`, Lucide React `^0.475.0`
- **Language & Bundling:** TypeScript `^5.7.3`, Vite `^6.1.1` (built with `6.4.6`)
- **State, Forms & Math:** TanStack React Query `^5.66.0`, Zustand `^5.0.3`, React Hook Form `^7.54.2`, Zod `^3.24.2`, KaTeX `^0.19.1` (bundled locally)
- **Testing & Linting:** Vitest `^3.0.7` (`3.2.7`), Testing Library React `^16.2.0`, jsdom `^26.0.0`, ESLint `^9.20.0`, Prettier `^3.5.2`

### Backend
- **Framework & Validation:** Python `3.11+` (tested on `3.13.3`), FastAPI `0.165.2`, Starlette `1.10.0`, Uvicorn `0.55.0`, Pydantic `2.14.4`, `pydantic-settings` `2.16.4`, `python-multipart` `0.0.34`, `httpx` `0.29.0`
- **Persistence & Security:** SQLAlchemy `2.1.10`, Alembic `1.20.1`, `PyJWT` `2.15.1`, `argon2-cffi` `25.1.0` (optional drivers present in lockfile: `psycopg` `3.3.9`, `redis` `5.3.1`)

### AI, Rendering & Processing
- **AI Adapters:** Unified interfaces (`BaseLLMProvider`, `BaseEmbeddingProvider`, `BaseTranscriptionProvider`, `BaseVisionProvider`) with default offline Mock adapters and optional Gemini, OpenAI, Anthropic, OpenRouter, Ollama, and Whisper adapters
- **Typography & Rendering:** `uharfbuzz` `0.57.0` (`Deva`/`Latn` shaping), `fonttools` `4.69.1`, `reportlab` `5.1.3`, `pillow` `13.0.0`, `numpy` `2.5.5`, `opencv-python-headless` `5.1.0.95`, `matplotlib` `3.11.2`, `pypdfium2` `5.15.2`

### Storage & Quality Tooling
- **Local Storage:** SQLite (WAL mode by default), **macOS Keychain** (`/usr/bin/security`), local `./storage/` directories (`uploads`, `handwriting`, `exports`, `backups`)
- **Backend QA:** `pytest` `8.4.2`, `pytest-asyncio` `0.26.0`, `ruff` `0.17.6`

---

## Installation (macOS)

Prerequisites:
- macOS with **Python 3.11+** (tested on `3.13.3`)
- **Node.js 20+** and `npm`
- Optional: Google Chrome (opened automatically by `./start.sh` when available)

1. Clone the repository:
   ```bash
   git clone https://github.com/ggthedeveloper/TakeNotes.git
   cd TakeNotes
   ```

2. Create the backend virtual environment, install pinned dependencies, and initialize the local SQLite database:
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

4. Optionally copy `.env.example` to `.env` (defaults to local SQLite `sqlite:///./lecturenote_dev.db`, `REDIS_ENABLED=false`, and offline `mock` mode with zero external dependencies; PostgreSQL and Redis settings remain commented for optional container use):
   ```bash
   cp .env.example .env
   ```

---

## Running Locally

Start both FastAPI and Vite cleanly with one command from the repository root:

```bash
./start.sh
```

The launcher checks local dependencies and SQLite readiness, runs any pending Alembic migrations, waits for `/api/v1/health`, and opens `http://127.0.0.1:5173` in Chrome. Press `Ctrl+C` to cleanly stop only the spawned Vite and FastAPI processes while preserving all local data.

More setup guides: [Quick Start](docs/setup/QUICK_START.md) · [First-Time Setup](docs/setup/FIRST_TIME_SETUP.md) · [Update & Restart](docs/setup/UPDATE_AND_RESTART.md) · [Troubleshooting](docs/setup/TROUBLESHOOTING.md)

---

## Offline Demo Mode

No API key or internet connection is required to test TakeNotes:

1. Open `http://localhost:5173/welcome` or click **Explore Demo** on the Dashboard (`/demo`).
2. Launch the **Linear Algebra — Complete Lecture Series** demo project covering *Vector Spaces, Subspaces & Basis* and *Eigenvalues, Eigenvectors & Matrix Transformations*.
3. Walk through all 9 guided tour steps including timestamped transcript lookup, Transcript vs. Study Notes comparison, KaTeX math formulas, SVG diagrams, Kalam ruled handwriting previews, and 7-format exports.
4. Demo data stays explicitly labeled (`[DEMO]`) and isolated from your personal courses, with an explicit **Reset Demo** control.

Follow [`docs/user-guide/DEMO_SCRIPT.md`](docs/user-guide/DEMO_SCRIPT.md) for a structured 3–5 minute live demonstration walkthrough.

---

## AI Provider Configuration

TakeNotes ships in **Mock / Demo (`mock`)** mode by default so startups and page loads never trigger external API calls or billing.

To connect a live provider later:
1. Open **Settings → AI Providers**.
2. Choose **Google Gemini**, **OpenAI**, **Anthropic**, **OpenRouter**, or local **Ollama** (`http://localhost:11434`).
3. Save an API key directly into **macOS Keychain** (`com.lecturenote.ai.provider-credentials`). Keys never touch SQLite, `.env` runtime dumps, or browser `localStorage`.
4. Saving or switching providers never triggers outbound traffic automatically; **Test Connection** asks for explicit confirmation first, and failed external calls never silently pretend to be real AI using mock output.

Details: [AI Provider Setup](docs/setup/AI_PROVIDER_SETUP.md) · [macOS Keychain Security](docs/user-guide/MACOS_KEYCHAIN_SECURITY.md) · [Provider Cost & Usage Guardrails](docs/user-guide/PROVIDER_COST_AND_USAGE.md)

---

## Exports, Backup & Recovery

- **Document Studio (`/studio`):** Preview and download **Professional PDF**, **Handwritten PDF**, offline **HTML**, **Markdown**, **TXT**, **PNG**, and **SVG** exports (plus playlist ZIP archives). Ownership checks guard every export download.
- **Backup & Recovery (`Settings → Backup & Recovery`):**
  - **Create Backup:** Builds `lecturenote_backup_YYYYMMDD_HHMMSS.zip` using `sqlite3.Connection.backup()` (WAL-safe) plus local assets, non-secret settings, and SHA-256 checksums inside `manifest.json`. Keychain keys and `.env` secrets are excluded.
  - **Verify:** Checks ZIP structure, SHA-256 digests, SQLite `PRAGMA integrity_check`, `foreign_key_check`, Alembic revision compatibility, and secret-file exclusion.
  - **Restore:** Creates an automatic `safety_pre_restore_*.zip` backup of current state before validating and swapping data in staging.

Details: [Backup & Recovery User Guide](docs/user-guide/BACKUP_AND_RECOVERY_USER_GUIDE.md) · [Backup Archive Format](docs/architecture/BACKUP_ARCHIVE_FORMAT.md) · [Restore Safety & Limitations](docs/user-guide/RESTORE_SAFETY_AND_LIMITATIONS.md)

---

## Verification & Testing

Run backend lint and test suites:
```bash
cd backend
.venv/bin/ruff check app tests
.venv/bin/pytest -v
```

Run frontend formatting, lint, Vitest, TypeScript, and Vite production build:
```bash
cd frontend
npm run format:check
npm run lint
npm test
npx tsc -b --noEmit
npm run build
```

> **Verification Scope Note:** Local verification runs against WAL-mode SQLite, in-memory fallback workers (`REDIS_ENABLED=false`), deterministic mock/fixture adapters, and Chrome browser QA. PostgreSQL 16 and Redis 7 integration tests (`test_phase7_1_postgres_and_redis.py`) are skipped automatically when those external services are unavailable, and no paid live LLM/YouTube API calls are executed by tests.

---

## Security & Privacy

- **Password & Session Security:** Argon2 password hashing (`argon2-cffi`) and HS256 JWT tokens with strict production secret/CORS validators (`config.py`).
- **Credential Isolation:** Optional API keys reside solely in **macOS Keychain** (`security` invoked with stdin) and are scrubbed from backend logs via `SecretRedactingFilter`.
- **Safe Rendering & Uploads:** Client-side KaTeX runs with `trust: false` and bundled local fonts (zero CDN); Mermaid diagrams use declarative React `<svg>` components rather than raw HTML/SVG string injection; standalone HTML exports are sanitized against scripts; manual transcript uploads enforce UTF-8, byte size, and binary/executable checks; YouTube and Ollama URLs undergo SSRF validation.
- **No Unsolicited Outbound Calls:** Offline demo mode and default startup perform zero external network requests.

---

## Known Limitations

- **Unverified external infrastructure locally:** Live PostgreSQL 16, Redis 7 workers, YouTube Data API v3, paid external LLMs/Whisper APIs, and remote GitHub Actions CI runs are implemented cleanly in code/configs but remain externally unverified in the ₹0 local-only environment.
- **Diagram subset in Read Mode:** The XSS-safe declarative React `<svg>` renderer supports Mermaid `flowchart` / `graph` syntax and falls back gracefully to formatted `<pre>` code for unsupported chart families (e.g., `pie` charts).
- **Handwriting font bounds:** Devanagari shaping is visually verified across standard Hindi conjuncts and matras using `Kalam-Regular.ttf`; specialized Vedic/archaic ligatures outside the bundled font's GSUB tables depend on font coverage.
- **Single-user local architecture:** Not intended for multi-tenant internet exposure without external database/object-storage/TLS provisioning.

See [`docs/FEATURE_MATRIX.md`](docs/FEATURE_MATRIX.md) for the complete module-by-module status table.

---

## Roadmap & Portfolio Documentation

- **System Architecture & Mermaid Diagram:** [`docs/architecture/ARCHITECTURE.md`](docs/architecture/ARCHITECTURE.md)
- **Feature Verification Matrix:** [`docs/FEATURE_MATRIX.md`](docs/FEATURE_MATRIX.md)
- **3–5 Minute Demo Script:** [`docs/user-guide/DEMO_SCRIPT.md`](docs/user-guide/DEMO_SCRIPT.md)
- **Interview Preparation & Design Trade-Offs:** [`docs/INTERVIEW_PREPARATION.md`](docs/INTERVIEW_PREPARATION.md)
- **Planned Future Work:** Run GitHub Actions CI against live PostgreSQL 16 & Redis 7 containers, split the production Vite chunk below 500 kB, expand declarative SVG rendering to sequence/state Mermaid diagrams, and support optional user-encrypted off-device backup sync.

---

## License

Released under the [MIT License](LICENSE).
