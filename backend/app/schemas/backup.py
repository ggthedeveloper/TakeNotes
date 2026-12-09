"""Pydantic schemas for Phase 8.5 Local Backup & Recovery UX."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class BackupRecordItem(BaseModel):
    backup_id: str
    filename: str
    file_path: str
    directory: str
    created_at: datetime | str
    size_bytes: int
    sha256: str
    app_version: str
    alembic_revision: str | None = None
    integrity_status: Literal["verified", "invalid", "unverified"]
    db_integrity_ok: bool
    foreign_key_violations: int
    file_count: int
    table_counts: dict[str, int] = Field(default_factory=dict)
    is_safety_backup: bool = False
    is_managed_deletable: bool = True
    error_message: str | None = None


class BackupStatusResponse(BaseModel):
    default_backup_dir: str
    suggested_destinations: list[str]
    database_path: str
    database_size_bytes: int
    storage_file_count: int
    storage_size_bytes: int
    total_backups: int
    last_backup: BackupRecordItem | None = None
    included_scope: list[str]
    excluded_scope: list[str]
    keychain_note: str
    manual_backup_note: str


class BackupHistoryResponse(BaseModel):
    items: list[BackupRecordItem]
    total: int


class BackupCreateRequest(BaseModel):
    destination_dir: str | None = Field(default=None, max_length=500)


class BackupCreateResponse(BaseModel):
    backup: BackupRecordItem
    message: str


class BackupVerifyRequest(BaseModel):
    backup_id: str | None = Field(default=None, max_length=128)
    backup_path: str | None = Field(default=None, max_length=600)


class BackupVerifyResponse(BaseModel):
    valid: bool
    backup_id: str | None = None
    filename: str
    file_path: str
    archive_sha256: str | None = None
    created_at: str | None = None
    app_version: str | None = None
    alembic_revision: str | None = None
    schema_compatible: bool
    db_integrity_ok: bool
    foreign_key_violations: int
    checksums_verified: int
    total_manifest_files: int
    table_counts: dict[str, int] = Field(default_factory=dict)
    contents_summary: list[str] = Field(default_factory=list)
    excluded_secrets_confirmed: bool
    errors: list[str] = Field(default_factory=list)


class BackupRestoreRequest(BaseModel):
    backup_id: str | None = Field(default=None, max_length=128)
    backup_path: str | None = Field(default=None, max_length=600)
    confirm_restore: bool = False


class BackupRestoreResponse(BaseModel):
    restored: bool
    restored_from: str
    safety_backup_filename: str
    safety_backup_path: str
    db_integrity_ok: bool
    foreign_key_violations: int
    restored_file_count: int
    table_counts: dict[str, int] = Field(default_factory=dict)
    message: str


class BackupDeleteResponse(BaseModel):
    deleted: bool
    backup_id: str
    filename: str
    message: str


class BackupRevealResponse(BaseModel):
    backup_id: str
    directory: str
    file_path: str
    opened_in_finder: bool
    message: str
