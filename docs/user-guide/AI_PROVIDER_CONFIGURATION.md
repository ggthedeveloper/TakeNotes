# TakeNotes — AI Provider Configuration & Offline Capability Matrix

TakeNotes is architected to work locally offline at ₹0 without requiring an API key, while supporting server-configured external AI providers when desired.

## 1. Feature Capability Matrix (Offline vs. External Providers)

| Capability | Works Completely Offline (₹0) | Requires External Provider / Internet |
| :--- | :---: | :---: |
| Authentication, Profiles, Projects & Settings | **Yes** | No |
| First-Time Welcome & 4-Step Setup Wizard | **Yes** | No |
| Offline **Linear Algebra** 2-Lecture Demo Workspace | **Yes** (deterministic fixtures) | No |
| Uploaded `.srt` / `.vtt` Subtitle Parsing | **Yes** | No |
| Notes Viewing, Editing, Versioning & Flashcards | **Yes** | No |
| Handwritten Note Fonts (Ready-made + Custom `.ttf` Compiler) | **Yes** | No |
| Exports: Professional PDF, Handwritten PDF, HTML, MD, TXT, PNG, SVG | **Yes** | No |
| Live LLM Lecture Understanding (`gemini`, `openai`, `anthropic`, `openrouter`) | Mock fallback only | **Yes** (valid API key + network) |
| Live YouTube Data API v3 Metadata Fetch | Offline fixtures/preview regex only | **Yes** (`YOUTUBE_API_KEY` + network) |
| OpenAI Whisper Cloud Audio Transcription (`openai_whisper`) | Mock fallback only | **Yes** (`OPENAI_API_KEY` + network) |
| Local Whisper (`faster-whisper`) or Local Ollama (`ollama`) | Local runtime if user installs them separately | Optional local model runtime (not downloaded by default) |

## 2. Security & Secret Handling

- **Backend-Only Secrets:** Provider API keys live exclusively in backend environment variables (`.env`), never in frontend code, browser `localStorage`, URLs, or API responses.
- **Safe Status Reporting:** `GET /api/v1/providers` returns only non-secret flags (`is_configured`, `has_api_key`, `connection_tested`, `is_live_ai`, `env_var_name`).
- **Honest Provider Notices:** When no external LLM key is active (`has_live_ai_provider = false`), the UI states: *"You're currently using local demo capabilities. Configure an AI provider to enable live AI generation."* Connection tests are reported honestly (`Not Tested` unless explicitly verified).

## 3. Enabling an Optional External AI Provider

To switch from local `mock` mode to a live provider, edit `.env` in the repository root and restart `./start.sh`:

```env
AI_DEFAULT_PROVIDER=gemini
AI_DEFAULT_MODEL=gemini-2.5-flash
GEMINI_API_KEY=<your-server-side-api-key>
```

Supported providers in `backend/app/providers/config.py`:
- `mock` (default, ₹0 deterministic local mode)
- `gemini` (`GEMINI_API_KEY`)
- `openai` (`OPENAI_API_KEY`)
- `anthropic` (`ANTHROPIC_API_KEY`)
- `openrouter` (`OPENROUTER_API_KEY`)
- `ollama` (`OLLAMA_BASE_URL`, default `http://localhost:11434`)
- Transcription: `mock`, `openai_whisper`, `local_whisper` (`TRANSCRIPTION_PROVIDER`)
