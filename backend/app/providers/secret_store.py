"""Secure secret storage abstractions backed by macOS Keychain (/usr/bin/security)."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Protocol
from uuid import UUID

from pydantic import SecretStr

_SAFE_IDENT_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_ERR_SEC_ITEM_NOT_FOUND = 44
_ERR_SEC_INTERACTION_NOT_ALLOWED = 36


class SecretStoreError(Exception):
    """Raised when Keychain storage is unavailable or rejects access (never holds secrets)."""


class SecretStore(Protocol):
    """Backend credential storage interface (keys never touch SQLite, frontend, or .env)."""

    def save_secret(
        self, *, user_id: UUID | str, provider_name: str, secret_value: str
    ) -> None: ...

    def get_secret(self, *, user_id: UUID | str, provider_name: str) -> SecretStr | None: ...

    def delete_secret(self, *, user_id: UUID | str, provider_name: str) -> bool: ...

    def has_secret(self, *, user_id: UUID | str, provider_name: str) -> bool: ...


def _build_account(user_id: UUID | str, provider_name: str) -> str:
    account = f"user:{user_id}:provider:{provider_name}".strip()
    if not _SAFE_IDENT_RE.match(account):
        raise SecretStoreError("Invalid provider or user identifier for secret lookup.")
    return account


def _sanitize_key_input(secret_value: str) -> str:
    cleaned = secret_value.strip()
    if not cleaned:
        raise SecretStoreError("API key cannot be empty.")
    if any(ch in cleaned for ch in ("\r", "\n", "\x00")):
        raise SecretStoreError("API key contains invalid control characters.")
    if len(cleaned) > 512:
        raise SecretStoreError("API key exceeds maximum supported length (512 characters).")
    return cleaned


class MacOSKeychainSecretStore:
    """Stores AI provider credentials securely inside the native macOS Keychain."""

    DEFAULT_SERVICE = "com.lecturenote.ai.provider-credentials"

    def __init__(
        self,
        *,
        service_name: str = DEFAULT_SERVICE,
        keychain_path: str | Path | None = None,
        security_bin: str | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        if not _SAFE_IDENT_RE.match(service_name):
            raise ValueError("Invalid Keychain service identifier.")
        self._service = service_name
        self._keychain_path = str(keychain_path) if keychain_path is not None else None
        self._security_bin = security_bin
        self._timeout = timeout_seconds

    def _resolve_security_bin(self) -> str:
        if self._security_bin is not None:
            resolved = shutil.which(self._security_bin) or (
                self._security_bin if Path(self._security_bin).is_file() else None
            )
            if not resolved:
                raise SecretStoreError(
                    "macOS Keychain utility is unavailable. Credentials remain unconfigured."
                )
            return resolved
        if sys.platform != "darwin":
            raise SecretStoreError(
                "macOS Keychain is only supported on macOS hosts. Credentials remain unconfigured."
            )
        default_bin = shutil.which("/usr/bin/security") or shutil.which("security")
        if not default_bin:
            raise SecretStoreError(
                "macOS Keychain CLI (/usr/bin/security) was not found. "
                "Credentials remain unconfigured."
            )
        return default_bin

    def _keychain_args(self) -> list[str]:
        return [self._keychain_path] if self._keychain_path else []

    def _run_security(
        self,
        args: list[str],
        *,
        stdin_input: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        sec_bin = self._resolve_security_bin()
        try:
            return subprocess.run(
                [sec_bin, *args],
                input=stdin_input,
                text=True,
                capture_output=True,
                shell=False,
                timeout=self._timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise SecretStoreError(
                "macOS Keychain operation timed out. Ensure your login keychain is unlocked."
            ) from exc
        except OSError as exc:
            raise SecretStoreError("Failed to execute macOS Keychain helper safely.") from exc

    def _map_failure_message(self, rc: int, stderr_text: str) -> str:
        lower = stderr_text.lower()
        if rc == _ERR_SEC_INTERACTION_NOT_ALLOWED or "interaction is not allowed" in lower:
            return "macOS Keychain is locked or requires interactive unlock."
        if "permission" in lower or "denied" in lower or "not permitted" in lower:
            return "macOS Keychain access was denied."
        return "macOS Keychain returned an unexpected access error."

    def save_secret(self, *, user_id: UUID | str, provider_name: str, secret_value: str) -> None:
        account = _build_account(user_id, provider_name)
        cleaned = _sanitize_key_input(secret_value)
        hex_payload = cleaned.encode("utf-8").hex()

        # Pass credentials exclusively over stdin via `security -i` with hex `-X`
        # so secrets never appear in process argv or temporary files.
        kc_suffix = f' "{self._keychain_path}"' if self._keychain_path else ""
        cmd_line = (
            f'add-generic-password -U -s "{self._service}" -a "{account}" '
            f'-X "{hex_payload}"{kc_suffix}\n'
        )
        proc = self._run_security(["-i"], stdin_input=cmd_line)
        if proc.returncode != 0 or proc.stderr.strip():
            raise SecretStoreError(self._map_failure_message(proc.returncode, proc.stderr))

        if not self.has_secret(user_id=user_id, provider_name=provider_name):
            raise SecretStoreError("Failed to verify saved credential in macOS Keychain.")

    def has_secret(self, *, user_id: UUID | str, provider_name: str) -> bool:
        account = _build_account(user_id, provider_name)
        proc = self._run_security(
            ["find-generic-password", "-s", self._service, "-a", account, *self._keychain_args()]
        )
        if proc.returncode == 0:
            return True
        if proc.returncode == _ERR_SEC_ITEM_NOT_FOUND:
            return False
        raise SecretStoreError(self._map_failure_message(proc.returncode, proc.stderr))

    def get_secret(self, *, user_id: UUID | str, provider_name: str) -> SecretStr | None:
        account = _build_account(user_id, provider_name)
        proc = self._run_security(
            [
                "find-generic-password",
                "-s",
                self._service,
                "-a",
                account,
                "-w",
                *self._keychain_args(),
            ]
        )
        if proc.returncode == 0:
            val = proc.stdout.rstrip("\r\n")
            return SecretStr(val) if val else None
        if proc.returncode == _ERR_SEC_ITEM_NOT_FOUND:
            return None
        raise SecretStoreError(self._map_failure_message(proc.returncode, proc.stderr))

    def delete_secret(self, *, user_id: UUID | str, provider_name: str) -> bool:
        account = _build_account(user_id, provider_name)
        proc = self._run_security(
            ["delete-generic-password", "-s", self._service, "-a", account, *self._keychain_args()]
        )
        if proc.returncode == 0:
            return True
        if proc.returncode == _ERR_SEC_ITEM_NOT_FOUND:
            return False
        raise SecretStoreError(self._map_failure_message(proc.returncode, proc.stderr))


class InMemorySecretStore:
    """Ephemeral in-memory store for isolated unit/browser tests (never persisted)."""

    def __init__(self) -> None:
        self._items: dict[str, str] = {}

    def save_secret(self, *, user_id: UUID | str, provider_name: str, secret_value: str) -> None:
        account = _build_account(user_id, provider_name)
        cleaned = _sanitize_key_input(secret_value)
        self._items[account] = cleaned

    def has_secret(self, *, user_id: UUID | str, provider_name: str) -> bool:
        account = _build_account(user_id, provider_name)
        return account in self._items

    def get_secret(self, *, user_id: UUID | str, provider_name: str) -> SecretStr | None:
        account = _build_account(user_id, provider_name)
        val = self._items.get(account)
        return SecretStr(val) if val is not None else None

    def delete_secret(self, *, user_id: UUID | str, provider_name: str) -> bool:
        account = _build_account(user_id, provider_name)
        return self._items.pop(account, None) is not None
