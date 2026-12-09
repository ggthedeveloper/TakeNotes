# AI Provider Cost & Usage Guardrails — TakeNotes

TakeNotes is designed so **running the application, onboarding, offline demos, and automated tests cost ₹0 by default**.

---

## 1. Zero-Cost Offline Default

- Fresh registrations and unconfigured workspaces start with **`mock` (`mock-lecture-v1`)** active.
- Offline Demo Mode (`Explore Demo` → `Linear Algebra — Complete Lecture Series`) uses seeded deterministic sample records and costs **₹0** with zero network requests.
- Local Ollama (`ollama`) and Local Whisper (`local_whisper`, if already installed by the user) do not charge per-token cloud API fees.

---

## 2. Safeguards Against Surprise API Charges

TakeNotes enforces explicit controls before any billed outbound API call can happen:

1. **No Auto-Test on Save, Load, or Provider Switch**:
   - Opening `/settings`, saving an API key into macOS Keychain (`PUT /api/v1/providers/{name}`), changing a model (`PATCH /api/v1/providers/{name}/model`), or setting a provider active (`POST /api/v1/providers/active`) makes **zero external AI requests**.
2. **Explicit Confirmation Before Connection Tests**:
   - Clicking **Test Connection** on any external/network provider opens a confirmation prompt displaying the provider-specific billing notice and requires `confirm_external_request: true` before sending a probe.
   - Canceling the prompt makes **zero network requests**.
   - Testing `mock` or `local_whisper` runs locally without billing.
3. **Minimal Probe Payloads**:
   - Confirmed connection tests use a minimal `max_tokens=16` single-sentence ping (for `gemini`, `openai`, `anthropic`, `openrouter`) or `GET /api/tags` metadata ping (for `ollama`, or `whisper` `GET /v1/models/whisper-1` lookup) — never full lecture transcriptions or multi-page note syntheses.
4. **Rate Limits, Timeouts & Explicit Provider Failure Handling**:
   - Requests respect `AI_REQUEST_TIMEOUT_SECONDS` (default `30.0s`) and retry bounds (`AI_MAX_RETRIES`, `ANALYSIS_MAX_CONCURRENCY`).
   - Upstream HTTP `429` quota/rate errors are returned clearly as HTTP `429` rather than retrying uncontrollably or substituting mock output.

---

## 3. Clear Billing Attribution by Provider

| Provider | Cost Model When Active | Confirmed Test Behavior |
| --- | --- | --- |
| `mock` | **₹0** (local deterministic engine) | Offline local verification (no prompt required) |
| `ollama` | Local compute only (user-managed server) | Explicit confirmation → `GET /api/tags` |
| `local_whisper` | Local compute only (if `faster-whisper` installed) | Offline package check |
| `gemini` | Google Gemini quota / per-token API plan | Explicit confirmation → minimal `max_tokens=16` prompt |
| `openai` | OpenAI per-token API plan | Explicit confirmation → minimal `max_tokens=16` prompt |
| `openai_whisper` | OpenAI per-minute audio transcription API | Explicit confirmation → `GET /v1/models/whisper-1` metadata check |
| `anthropic` | Anthropic per-token API plan | Explicit confirmation → minimal `max_tokens=16` prompt |
| `openrouter` | OpenRouter selected model pricing | Explicit confirmation → minimal `max_tokens=16` prompt |
