# AI Provider Setup — TakeNotes

TakeNotes uses a **provider-independent architecture** that keeps **Mock / Offline Demo Mode (`mock`)** as the zero-cost default while letting users optionally connect external or local AI engines whenever they choose.

---

## 1. Quick Overview of Supported Providers

Open **Settings → AI Providers** (`/settings#ai-providers`) in the web app to inspect, configure, test, or switch providers at any time.

### LLM & Note-Generation Providers

| Provider ID | Display Name | Default Model | Credential Required | Billing / Runtime Notes |
| --- | --- | --- | --- | --- |
| `mock` | Mock Provider (Development & Testing) | `mock-lecture-v1` | No API key | **Default.** Deterministic offline adapter (`₹0`, zero external calls). |
| `gemini` | Google Gemini | `gemini-2.5-flash` | Yes (`GEMINI_API_KEY` / Keychain) | Structured JSON generation & vision via Gemini REST API. |
| `openai` | OpenAI | `gpt-4.1-mini` | Yes (`OPENAI_API_KEY` / Keychain) | Structured JSON schema generation via Chat Completions API. |
| `anthropic` | Anthropic | `claude-sonnet-4-20250514` | Yes (`ANTHROPIC_API_KEY` / Keychain) | Structured tool-use output via Anthropic Messages API. |
| `openrouter` | OpenRouter | `google/gemini-2.5-flash` | Yes (`OPENROUTER_API_KEY` / Keychain) | OpenAI-compatible router; supports manual model slugs. |
| `ollama` | Ollama (Local Models) | `llama3.2` | No API key | Connects to local `OLLAMA_BASE_URL` (default `http://localhost:11434`). |

### Transcription Providers

| Provider ID | Display Name | Default Model | Credential Required | Notes |
| --- | --- | --- | --- | --- |
| `local_whisper` | Local Whisper (`faster-whisper`) | `base` | No API key | Local offline transcription only if `faster-whisper` is installed in the backend `.venv`. |
| `openai_whisper` | OpenAI Whisper (Speech-to-Text) | `whisper-1` | Yes (`OPENAI_API_KEY` / Keychain) | Reuses your configured OpenAI credential; external per-minute billing. |

---

## 2. How to Configure a Provider in Settings

1. Launch the app (`./start.sh`) and open **Settings → AI Providers**.
2. Locate the provider card (for example, **Google Gemini**, **OpenAI**, **Anthropic**, or **OpenRouter**).
3. Enter your API key into the masked password input and click **Save Key**.
   - Your key is stored directly in your **macOS login Keychain** (see [MACOS_KEYCHAIN_SECURITY.md](MACOS_KEYCHAIN_SECURITY.md)).
   - Saving a key **does not** send any outbound request and **does not** switch your active provider automatically.
4. Select your preferred model from the catalog dropdown (or type a manual model identifier for `ollama` / `openrouter`) and click **Save Model**.
5. Optional: Click **Test Connection**, read the billing/network notice, and explicitly confirm before TakeNotes sends a minimal probe request.
6. Click **Set Active** when you want lecture analysis and note generation to use that provider.
   - To return to offline ₹0 mode at any moment, click **Set Active** on **Mock Provider** — or click **Remove Key** on a configured provider (if it was active, TakeNotes reverts cleanly to `mock`).

---

## 3. Local Ollama & Server URL Safety

- By default, **Ollama** permits only local loopback addresses (`localhost`, `127.0.0.1`, `::1`).
- Non-local hosts (HTTP/HTTPS) require checking **Allow remote URL** explicitly; cloud metadata IPs (`169.254.169.254`, `metadata.google.internal`, `0.0.0.0`) and embedded URL credentials (`user:pass@host`) are always rejected for SSRF protection.
- TakeNotes never installs Ollama or downloads local models automatically.

---

## 4. Safe Failure Behavior (No Silent Substitutions)

- If you set an external provider (`gemini`, `openai`, `anthropic`, `openrouter`) or local server (`ollama`) as active without valid credentials or a reachable server, **TakeNotes will NOT silently fall back to Mock/Demo output**.
- Instead, the backend returns a structured error explaining why the selected provider could not run (HTTP `400` configuration/unavailability, `429` rate limit, or `502` upstream provider failure).
- Only the explicit **Mock Provider (`mock`)** and **Offline Demo Mode** run synthetic demo workflows locally.

---

## 5. Backend REST Endpoints (`/api/v1/providers`)

| Method & Path | Auth Required | Purpose |
| --- | --- | --- |
| `GET /api/v1/providers` | Public | Non-secret catalog & server environment status |
| `GET /api/v1/providers/me` | Bearer JWT | Authenticated user's provider status, active engine & Keychain availability |
| `PUT /api/v1/providers/{provider_name}` | Bearer JWT | Save non-secret model/URL config and/or store API key in macOS Keychain |
| `PATCH /api/v1/providers/{provider_name}/model` | Bearer JWT | Update selected model without touching credentials or sending requests |
| `DELETE /api/v1/providers/{provider_name}/credential` | Bearer JWT | Delete stored Keychain secret and revert active engine to `mock` if needed |
| `POST /api/v1/providers/active` | Bearer JWT | Set the active provider for the authenticated user |
| `POST /api/v1/providers/{provider_name}/test` | Bearer JWT | Test connectivity (requires `confirm_external_request: true` for network providers) |
