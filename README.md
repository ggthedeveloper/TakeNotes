# TakeNotes

**Local-First Academic Knowledge, Study & Notes Workspace.**

TakeNotes is a local-first full-stack academic workspace built with **FastAPI**, **React 19**, **TypeScript**, and **SQLite**. It converts lecture videos, transcripts, and academic PDFs into structured study notes, a searchable cross-course RAG knowledge library, spaced-repetition flashcards, quizzes, customizable handwritten notebook pages, and multi-format study exports.

By default, TakeNotes runs offline on SQLite (WAL mode) with deterministic local adapters at zero API cost. Optional external AI providers can be connected later with credentials isolated in **macOS Keychain**.

## Table of Contents

- [Problem Statement](#problem-statement)
- [Key Features](#key-features)
- [Application Screenshots](#application-screenshots)
- [Architecture Overview](#architecture-overview)
- [Local Hybrid RAG Pipeline](#local-hybrid-rag-pipeline)
- [Project Structure](#project-structure)
- [API Overview](#api-overview)
- [Technology Stack](#technology-stack)
- [Prerequisites & Installation](#prerequisites--installation)
- [Environment Configuration](#environment-configuration)
- [Running Locally](#running-locally)
- [Main Workflows](#main-workflows)
- [Testing & Verification](#testing--verification)
- [Security & Privacy](#security--privacy)
- [Current Limitations](#current-limitations)
- [Author](#author)
- [License](#license)

## Problem Statement

Generic video summarizers and single-prompt chatbots flatten technical lectures into short bullet lists. For STEM and quantitative coursework, that creates three recurring issues:

1. **Loss of pedagogical structure:** Derivations, prerequisites, and step-by-step worked examples are stripped or reordered without links back to the source material.
2. **Broken math and multilingual rendering:** Inline and display LaTeX formulas break during export, and Devanagari or Hinglish terminology is often dropped or misshaped in PDFs.
3. **Cloud lock-in and credential risk:** Many study tools stop working offline without paid API keys or store secrets in plaintext config files and browser storage.

## Key Features

- **Accounts & Course Workspaces:** Argon2id password hashing (`argon2-cffi`), HS256 JWT authentication, per-user ownership enforcement across all resources, and light/dark themes.
- **Native PDF, Transcript & YouTube Ingestion:** Upload text-based academic PDFs (`pypdfium2`, page-numbered chunking, SHA-256 duplicate awareness), paste or upload `.srt`/`.vtt`/`.txt` transcripts in English, Hindi, or Hinglish, or validate YouTube video/playlist URLs when a server-side `YOUTUBE_API_KEY` is configured.
- **Structured Lecture Analysis & Notes Studio:** Language detection, overlapping token-aware chunking, six note-generation modes (`professor`, `detailed`, `beginner`, `exam`, `revision`, `custom`), KaTeX math rendering (`trust: false` with bundled local fonts), declarative React `<svg>` flowchart rendering, optimistic concurrency (`409`), and immutable version history.
- **Ask My Library (Local Hybrid RAG):** Combines SQLite FTS5 lexical search and NumPy vector similarity via Reciprocal Rank Fusion across all indexed courses, supporting multi-turn conversation history, timestamp/page citations, and evidence-sufficiency abstention when source support is missing.
- **Study Workspace, Spaced Repetition & Academic Insights:** Generates source-grounded summaries, flashcards, and quizzes with deterministic grading, SM-2 spaced-repetition scheduling, weak-topic detection, and course-level learning analytics.
- **Multilingual Handwriting Engine & 7-Format Exports:** Shapes English, Hindi (Devanagari via `uharfbuzz`), and Hinglish text onto ruled, grid, plain, or dotted notebook pages—including custom `.ttf` font compilation from user samples—and exports Professional PDF, Handwritten PDF, PNG, sanitized offline HTML, Markdown, TXT, and SVG.
- **Offline Demo & Local Backup/Recovery:** Ships with an isolated *Linear Algebra* demo workspace and online WAL-consistent SQLite ZIP backups (`sqlite3.Connection.backup()`), SHA-256 `manifest.json` verification, and staged restore with automatic pre-restore safety snapshots.

## Application Screenshots

All screenshots below were captured from the running local application in **Dark Mode** (`Obsidian Inkwell` theme).

![TakeNotes Landing Page (Dark Mode)](docs/screenshots/landing-workspace.png)

![TakeNotes Dashboard (Dark Mode)](docs/screenshots/dashboard-workspace.png)

![Interactive Demo Showcase (Dark Mode)](docs/screenshots/interactive-demo.png)

Additional screenshots in [`docs/screenshots/`](docs/screenshots/): [`create-manual-transcript.png`](docs/screenshots/create-manual-transcript.png), [`notes-katex-multilingual.png`](docs/screenshots/notes-katex-multilingual.png), [`document-studio.png`](docs/screenshots/document-studio.png), [`backup-and-recovery.png`](docs/screenshots/backup-and-recovery.png), [`source-analysis.png`](docs/screenshots/source-analysis.png), [`handwriting-studio.png`](docs/screenshots/handwriting-studio.png), [`settings-ai-providers.png`](docs/screenshots/settings-ai-providers.png).

## Architecture Overview

```mermaid
flowchart LR
    UI["React 19 + TypeScript + Vite SPA"] -->|"REST JSON (/api/v1) + Bearer JWT"| API["FastAPI Backend"]
    API --> AUTH["Argon2id + JWT Ownership Guard"]
    API --> INGEST["PDF (pypdfium2), Transcripts (.srt/.vtt/.txt) & YouTube"]
    INGEST --> INDEX["Chunking, FTS5 Index & NumPy Embeddings"]
    INDEX --> RAG["Hybrid RRF Retrieval + Sufficiency Gate"]
    RAG --> AI["ProviderRegistry (Default: Mock; Optional: Gemini/OpenAI/Anthropic/OpenRouter/Ollama)"]
    AI -.->|"macOS security stdin"| KC[("macOS Keychain")]
    AI --> STUDY["Notes Studio, Study Workspace & Handwriting Engine"]
    API --> DB[("SQLite WAL (Default)")]
    DB -.->|"Optional"| PG[("PostgreSQL 16 + Redis 7")]
    API --> BKP["BackupService (Online SQLite Backup + SHA-256 ZIP)"]
```

## Local Hybrid RAG Pipeline

TakeNotes implements an end-to-end, local-first Retrieval-Augmented Generation (RAG) pipeline (`backend/app/rag/`) without requiring a separate vector database server:

1. **Chunking & Storage:** Uploaded PDFs (`pypdfium2`) and lecture transcripts are split into overlapping, math-safe chunks (`chunking.py`) with course, lecture, timestamp, and PDF page metadata. Lexical text is indexed in **SQLite FTS5** (`knowledge_chunks_fts`), while dense embeddings are stored as `float32` BLOBs (`embedding_records`) and queried in-process with **NumPy** (`MockEmbeddingProvider` by default, or optional local `MultilingualE5EmbeddingProvider` for `intfloat/multilingual-e5-small`).
2. **Query Intelligence & Hybrid Retrieval:** `RAGRetrievalService` runs query normalization, optional query expansion/decomposition, **SQLite FTS5** keyword search, **NumPy** cosine similarity search, and **Reciprocal Rank Fusion (RRF)** (`k = 60`), with optional local ONNX reranking (`RAG_RERANKER_ENABLED=false` by default) and per-lecture diversity filtering.
3. **Context Assembly & Sufficiency Gate:** `ContextAssemblyService` enforces token budgets and per-source chunk caps. Before answering, `evaluate_evidence_sufficiency()` checks substantive non-stopword token overlap and requested target terms; when evidence is missing or off-topic, both single-turn (`/api/v1/rag/ask`) and multi-turn (`/api/v1/rag/conversations`) endpoints abstain (`insufficient_evidence=true`) with zero citations instead of fabricating claims.
4. **Citation-Grounded Synthesis & Conversation Memory:** `RAGAnswerGenerator` maps `[E#]` citations back to exact source chunks and timestamps/pages, while `RAGConversationService` maintains bounded conversation history and follow-up resolution (`conversation_context.py`).

## Project Structure

```text
TakeNotes/
├── backend/
│   ├── alembic/                  # Database migrations and target resolution
│   ├── app/
│   │   ├── api/v1/endpoints/     # FastAPI routers (auth, sources, rag, study, revision, insights, backups)
│   │   ├── core/                 # Settings, security (Argon2id/JWT), exceptions, log redaction
│   │   ├── db/models/            # SQLAlchemy ORM models and WAL session configuration
│   │   ├── exports/              # PDF, handwritten PDF, PNG, HTML, MD, TXT, SVG exporters
│   │   ├── handwriting/          # HarfBuzz shaping, glyph extraction, TTF font builder
│   │   ├── providers/            # Mock, Gemini, OpenAI, Anthropic, OpenRouter, Ollama, Whisper, Keychain
│   │   ├── rag/                  # Chunking, FTS5/NumPy retrieval, RRF, sufficiency gate, study generator
│   │   ├── services/             # Application business logic and ownership guards
│   │   └── transcripts/          # Subtitle parsers (.srt/.vtt/.txt) and PDF extractor (pypdfium2)
│   └── tests/                    # Backend pytest suite
├── frontend/
│   └── src/
│       ├── components/           # Layout shell, UI primitives, theme toggle, route guards
│       ├── features/             # Analysis, demo walkthrough, handwriting, notes, settings
│       ├── pages/                # Route views (Dashboard, Library, Study, Revision, Insights, Studio)
│       ├── services/             # Typed API client and resource modules
│       └── test/                 # Vitest + Testing Library suite
├── docs/                         # Setup guides, architecture notes, screenshots, feature matrix
└── start.sh                      # One-command local macOS launcher
```

## API Overview

All backend routes are versioned under `/api/v1` and documented via Swagger UI at `http://127.0.0.1:8000/docs`:

- **Health & Auth:** `/health`, `/auth/register`, `/auth/login`, `/auth/me`
- **Courses & Sources:** `/projects`, `/sources`, `/sources/manual`, `/sources/manual/upload`, `/sources/{id}/analyze`
- **Notes, Handwriting & Exports:** `/notes`, `/handwriting`, `/exports`, `/sources/{id}/exports`
- **RAG & Learning:** `/rag/retrieve`, `/rag/ask`, `/rag/conversations`, `/study/*`, `/revision/*`, `/insights/*`
- **System:** `/demo/*`, `/providers`, `/backups`, `/backups/verify`, `/backups/restore`

## Technology Stack

- **Frontend:** React 19, TypeScript 5.7, Vite 6, Tailwind CSS 4, React Router 7, TanStack React Query 5, Zustand 5, React Hook Form, Zod, KaTeX (bundled locally), Lucide React.
- **Backend:** Python 3.11+ (tested on 3.13.3), FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PyJWT, `argon2-cffi`, `httpx`.
- **Processing & Rendering:** `pypdfium2`, `numpy`, `uharfbuzz`, `fonttools`, `reportlab`, `pillow`, `opencv-python-headless`, `matplotlib`.
- **Storage & Tooling:** SQLite 3 (WAL mode + FTS5), macOS Keychain (`/usr/bin/security`), Ruff, pytest, Vitest, ESLint, Prettier.

## Prerequisites & Installation

Prerequisites:
- macOS with **Python 3.11+** and **Node.js 20+** (`npm`)
- Optional: Google Chrome (opened automatically by `./start.sh`)

1. Clone the repository:
   ```bash
   git clone https://github.com/ggthedeveloper/TakeNotes.git
   cd TakeNotes
   ```

2. Set up the backend environment and initialize the local SQLite schema:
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

4. Optionally copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```

## Environment Configuration

The default `.env.example` requires zero external services:

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./lecturenote_dev.db` | Local SQLite WAL database (PostgreSQL 16 supported via URL) |
| `REDIS_ENABLED` | `false` | Uses in-process worker fallback when disabled |
| `AI_DEFAULT_PROVIDER` | `mock` | Deterministic offline provider (`gemini`, `openai`, `anthropic`, `openrouter`, `ollama` optional) |
| `RAG_EMBEDDING_PROVIDER` | `mock` | Deterministic local vectors (`local_onnx` optional) |
| `YOUTUBE_API_KEY` | unset | Optional server-side key for YouTube Data API v3 metadata |

## Running Locally

Start both FastAPI and Vite with one command from the repository root:

```bash
./start.sh
```

The launcher checks local dependencies, runs pending Alembic migrations, waits for `/api/v1/health`, and opens the frontend in Chrome. Press `Ctrl+C` to stop only the processes started by the launcher.

## Main Workflows

1. **Sign In or Explore Demo:** Register an account at `/register` or launch the isolated *Linear Algebra* offline demo from `/welcome` or `/demo`.
2. **Add Course Sources (`/create`):** Create a course project and upload a text-based PDF, paste/upload a `.srt`/`.vtt`/`.txt` transcript, or submit a YouTube URL.
3. **Analyze & Generate Notes (`/sources/:id`, `/notes/:id`):** Extract structured topics and equations anchored to transcript/page references, edit notes in Notes Studio, and review version history.
4. **Ask My Library & Study (`/library`, `/study`, `/revision`, `/insights`):** Query across indexed courses with citations, generate summaries/flashcards/quizzes, review due flashcards with spaced repetition, and inspect learning analytics.
5. **Handwriting & Exports (`/handwriting`, `/studio`):** Preview notebook layouts or compile custom handwriting fonts, and export Professional PDF, Handwritten PDF, HTML, Markdown, TXT, PNG, or SVG files.
6. **Providers & Backups (`/settings`):** Optionally store external AI provider keys in macOS Keychain and create, verify, or restore local ZIP backups.

## Testing & Verification

Run backend linting and tests:
```bash
cd backend
.venv/bin/ruff check app tests
.venv/bin/pytest -v
```

Run frontend formatting, linting, type checking, build, and Vitest tests:
```bash
cd frontend
npm run format:check
npm run lint
npx tsc -b --noEmit
npm run build
npm test
```

> Local verification runs against SQLite (WAL mode), in-memory worker fallbacks (`REDIS_ENABLED=false`), and deterministic mock adapters. PostgreSQL 16 and Redis 7 integration tests (`test_phase7_1_postgres_and_redis.py`) are skipped automatically when those services are not configured.

## Security & Privacy

- Passwords are hashed with Argon2id; JWT secrets and CORS origins are validated on startup in staging/production (`backend/app/core/config.py`).
- Optional AI provider credentials are stored in **macOS Keychain** rather than SQLite, `.env` exports, or browser `localStorage`, and `SecretRedactingFilter` scrubs secret patterns from backend logs.
- KaTeX runs with `trust: false` using local fonts, Mermaid flowcharts render via declarative React `<svg>` rather than raw HTML injection, HTML exports are sanitized, and YouTube/Ollama URLs undergo SSRF checks.
- Default `mock` mode performs zero outbound AI requests.

## Current Limitations

- **Mock/extractive default mode:** Without an explicitly configured external or local LLM provider, Ask My Library and Study generation run in deterministic extractive `mock` mode (`mock-lecture-v1`) rather than generative LLM reasoning.
- **Unverified external infrastructure locally:** Live PostgreSQL 16, Redis 7 workers, YouTube Data API v3, paid external LLMs, and local ONNX/Whisper model downloads (`MultilingualE5EmbeddingProvider`) are implemented in code but not verified in the offline local environment.
- **PDF extraction nuances:** Some multi-column academic PDFs may retain minor ligature or soft-hyphen artifacts, and source cards on `/create` display generic video-count labels for PDF sources.
- **Diagram subset in Read Mode:** The declarative `<svg>` renderer supports Mermaid `flowchart` / `graph` syntax and falls back to formatted `<pre>` blocks for other chart types.
- **Single-user local architecture:** Intended for local personal study rather than multi-tenant internet hosting without external database, object-storage, and TLS provisioning.

## Author

**Gaurav Gautam** — [GitHub (@ggthedeveloper)](https://github.com/ggthedeveloper)

## License

Released under the [MIT License](LICENSE).
