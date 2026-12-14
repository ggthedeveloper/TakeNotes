# TakeNotes Feature Verification Matrix

This matrix classifies every major capability honestly based on direct source inspection and testing across Releases 1.0, 1.0.1, and 1.1 under the **₹0 local-first macOS SQLite environment**.  
An integration whose code and unit/mock tests exist, but whose live external service has not been called under this policy, is explicitly marked **Implemented (Externally Unverified)**.

---

## Classification Key

| Status | Meaning |
| :--- | :--- |
| **Implemented & Locally Verified** | Exercised end to end on local macOS SQLite/Mock runtime with passing automated tests and Chrome browser verification. |
| **Implemented (Externally Unverified)** | Adapter/driver/UI/migrations implemented and verified against mocks or schemas, but not tested against a live external service or paid API. |
| **Partially Supported** | Works cleanly across tested primary inputs with documented font, syntax, or offline-scope bounds. |
| **Planned** | Not implemented in Release 1.x; scoped for future development. |

---

## Feature Matrix

| Capability | Status | Verification Evidence & Notes |
| :--- | :--- | :--- |
| **User Auth, JWT & User Isolation** | Implemented & Locally Verified | Argon2 password hashing (`argon2-cffi`), JWT HS256 auth, `/register` + `/login`, per-user ownership enforcement verified in `test_auth.py` and Chrome QA. |
| **Project & Course Workspaces** | Implemented & Locally Verified | Project CRUD, dashboard metrics, inline project creation in `/create`, per-user isolation verified in `test_projects.py`. |
| **Offline Manual Transcript Ingestion (`.srt`, `.vtt`, `.txt`, Paste)** | Implemented & Locally Verified | `POST /sources/manual` & `/sources/manual/upload`, UTF-8/binary upload screening, English/Hindi/Hinglish cue parsing verified in `test_ingestion_api.py` & Chrome QA. |
| **YouTube URL Validation & SSRF Protection** | Implemented & Locally Verified | Strict domain/scheme validation and private IP/localhost rejection verified in `test_youtube_url.py`. |
| **YouTube Data API v3 Metadata & Playlist Pagination** | Implemented (Externally Unverified) | Verified via `httpx.MockTransport` and quota/missing-key tests (`test_youtube_client.py`); live Google API calls blocked without paid/user API key (`503` graceful fallback verified in Chrome). |
| **Whisper Audio Transcription (OpenAI & Local Whisper)** | Implemented (Externally Unverified) | `upload_security.py` audio magic-byte validation & adapter contracts tested with mocks (`test_transcripts.py`); live OpenAI Whisper API and local Whisper model weights intentionally unused. |
| **AI Provider Registry (Gemini, OpenAI, Anthropic, OpenRouter, Ollama)** | Implemented (Externally Unverified) | Adapters, `SecretStr` handling, timeouts, exponential retries, SSRF guards on Ollama URLs, and schema checks tested via `MockTransport` (`test_providers.py`, `test_understanding_pipeline.py`); live endpoints uncalled. |
| **Offline Mock Adapter (`mock-lecture-v1`)** | Implemented & Locally Verified | Deterministic offline analysis and structured notes generation exercised across all backend/frontend tests and Chrome walkthroughs. |
| **macOS Keychain Secret Store (`MacOSKeychainSecretStore`)** | Partially Supported | Unit-tested subprocess stdin invocation (`test_provider_manager.py`) and verified zero-key-exposure in Chrome (`Settings → AI Providers`); interactive macOS Keychain ACL prompts/storage depend on host Keychain permissions and are tested via mock store in automated suites. |
| **Transcript Preprocessing & Token-Aware Chunking** | Implemented & Locally Verified | Filler cleanup, English/Hindi/Hinglish script detection, overlapping chunks, and teaching order verified in `test_understanding_pipeline.py`. |
| **Structured Notes Generation & Versioning** | Implemented & Locally Verified | 6 modes (`professor`, `detailed`, `beginner`, `exam`, `revision`, `custom`), coverage reports, editing, conflict check (`409`), and immutable version restore verified in `test_notes_api.py` & Chrome. |
| **Notes Read Mode Math Rendering (KaTeX)** | Implemented & Locally Verified | Local Vite-bundled KaTeX (`trust: false`) renders block/inline `$...$` / `$$...$$` / `\(...\)` equations cleanly in Read Mode while keeping currency safe and falling back to `<pre>` (`notes.test.tsx`, Chrome E2E `14` formulas verified). |
| **Notes Read Mode Mermaid Diagrams** | Partially Supported | Declarative React `<svg>` renderer (`NotesViewer.tsx`) + `View Source` toggle verified for `flowchart` / `graph` syntax (`notes.test.tsx`, Chrome `/demo`); unsupported diagram families (e.g., `pie`) intentionally fall back cleanly to formatted Mermaid source `<pre>`. |
| **Hindi / Devanagari & Multilingual Exports** | Partially Supported | `uharfbuzz` `Deva` script segmentation + `FT2Font` offset fixes visually verified at 200 DPI on `Kalam-Regular.ttf` (`कि, की, कु, कू, कृ, क्र, क्ष, त्र, ज्ञ, अभिलक्षणिक समीकरण`) and heading dedup tested; specialized Vedic/rare conjunct glyphs depend on `Kalam` font coverage. |
| **Custom Personal Handwriting Font Compilation** | Implemented & Locally Verified | Glyph extraction via OpenCV (`extractor.py`) and TTF compilation via `fonttools` (`font_builder.py`) verified in `test_handwriting_engine.py` and `test_handwriting_api.py`. |
| **Document Studio (7 Export Formats + Playlist ZIP)** | Implemented & Locally Verified | Professional PDF, Handwritten PDF, PNG, sanitized offline HTML, Markdown, TXT, SVG, and playlist ZIPs verified in `test_exports_engine.py`, `test_exports_api.py`, and Chrome `/studio`. |
| **Interactive Offline Demo & Guided Onboarding** | Implemented & Locally Verified | `/welcome`, 4-step `/onboarding`, `/demo` 9-step walkthrough, Transcript vs. Notes compare, isolated `[DEMO]` flag, and `Reset Demo` verified in Chrome and automated tests. |
| **SQLite WAL Online Backup, Verification & Staged Recovery** | Implemented & Locally Verified | `sqlite3.Connection.backup()`, SHA-256 ZIP manifest validation, FK/integrity checks, path-traversal/secret archive rejection, and pre-restore safety backup tested on isolated DBs (`test_backups.py` & Chrome `/settings`). |
| **PostgreSQL 16 + Alembic Migration Profile** | Implemented (Externally Unverified) | All 7 migrations apply cleanly to SQLite locally; PostgreSQL 16 test (`test_phase7_1_postgres_and_redis.py`) and `.github/workflows/ci.yml` PG16 jobs await external PG16 execution. |
| **Redis 7 Job Queue / Rate Limiting Profile** | Implemented (Externally Unverified) | Dual-mode fallback works in-memory locally (`REDIS_ENABLED=false`); Redis 7 test (`test_phase7_1_postgres_and_redis.py`) skipped without a running Redis server. |
| **Multi-User Cloud Hosting / Real-Time Collaboration** | Planned | Not included in Release 1.x; current architecture targets single-machine local privacy first. |
| **GitHub Actions CI Remote Verification Run** | Planned | Local `.github/workflows/ci.yml` exists locally (currently gitignored) and has not been run on GitHub Actions runners. |
