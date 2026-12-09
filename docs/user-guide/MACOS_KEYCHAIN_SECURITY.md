# macOS Keychain Security Architecture — TakeNotes

TakeNotes isolates AI provider secrets from the database, frontend browser storage, configuration files, process arguments, and logs by storing API credentials in the native **macOS Keychain**.

---

## 1. Where Secrets Are (and Are Not) Stored

| Storage Surface | What Is Stored | Secrets Stored? |
| --- | --- | --- |
| **macOS Keychain** (`MacOSKeychainSecretStore`) | API credentials under service `com.lecturenote.ai.provider-credentials`, scoped per user & provider (`user:<user_id>:provider:<provider_name>`) | **Yes (encrypted by macOS Keychain)** |
| **SQLite (`lecturenote_dev.db` → `ai_provider_configurations`)** | Non-secret preferences: `provider_name`, `default_model`, `is_active`, `configuration_metadata` (`credential_configured` boolean, test status/message/timestamp, `ollama_base_url`, `allow_remote_url`) | **Never** |
| **Frontend (`React`, `localStorage`, `sessionStorage`)** | JWT access token (`authStore`), theme preference (`themeStore`), and non-secret boolean flags (`has_api_key`, `credential_source`) | **Never** |
| **`.env` Files** | Optional developer environment variables (read-only server defaults if explicitly set by a user); UI saves never modify `.env` | Never written by UI |
| **Logs & API Responses** | Masked indicators (`API key configured (Keychain)`) + `SecretRedactingFilter` / `_scrub_secret()` scrubbing | **Redacted (`[REDACTED]`)** |

---

## 2. How `/usr/bin/security` Is Invoked Safely

`MacOSKeychainSecretStore` (`backend/app/providers/secret_store.py`) interacts with macOS Keychain using strict subprocess guards:

1. **No Secrets in `argv` or Temp Files**:
   - `save_secret()` passes commands via **stdin** to `/usr/bin/security -i` using hex-encoded `-X "<hex_payload>"` (`add-generic-password -U -s ... -a ... -X ...`), preventing credentials from appearing in `ps` output, shell history, or temporary files.
2. **`shell=False` & Identifier Allowlisting**:
   - Every `/usr/bin/security` call executes with `shell=False` and `timeout=10.0` seconds.
   - Keychain service and account identifiers must match `^[A-Za-z0-9._:-]{1,128}$`.
   - API keys reject empty strings, `\r`, `\n`, `\x00` control characters, and lengths above 512 characters.
3. **Non-Secret Existence Checks (`has_secret`)**:
   - Status listing (`GET /api/v1/providers/me`) invokes `find-generic-password` **without `-w`**, checking only exit status (`0` vs `44` `errSecItemNotFound`) without reading secret bytes into application memory.
   - Secret bytes are read (`find-generic-password -w`) **only** when executing an explicit confirmed connection test or a user-triggered LLM/transcription request.
4. **Post-Save Verification**:
   - Every `save_secret()` call checks return code, `stderr`, and runs `has_secret()` immediately afterward before returning success.
5. **No Silent Plaintext Fallback**:
   - If the macOS Keychain is locked (`rc == 36` / interaction not allowed), access is denied, `/usr/bin/security` times out, or the host is non-macOS, `MacOSKeychainSecretStore` raises `SecretStoreError` with a safe diagnostic message and **never falls back to SQLite or `.env` plaintext storage**.

---

## 3. Shared OpenAI Key Handling & Cross-User Isolation

- Both `openai` and `openai_whisper` share the logical credential identifier `"openai"` inside Keychain (`_secret_provider_key`), scoped strictly to each authenticated `user.id`.
- User A cannot read, activate, test, overwrite, or delete User B's stored Keychain credentials.
- Deleting a stored Keychain credential calls `delete-generic-password`, updates SQLite metadata, and if `provider_name` (or `openai_whisper`) was active, automatically reverts the user's active engine to `mock`.

---

## 4. Verification Summary

- Real `/usr/bin/security` save / `has_secret` / `get_secret` / `delete_secret` roundtrip verified against an isolated temporary macOS `.keychain-db` without polluting the user's personal login keychain.
- Mocked locked/timed-out/missing Keychain error paths verified to fail safely without plaintext fallback.
- Automated SQLite column scanning and log capture confirmed zero leaked key substrings.
