"""Phase 8.5 Local Backup & Recovery REST API endpoints."""

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_backup_service, get_current_user
from app.db.models.user import User
from app.schemas.backup import (
    BackupCreateRequest,
    BackupCreateResponse,
    BackupDeleteResponse,
    BackupHistoryResponse,
    BackupRestoreRequest,
    BackupRestoreResponse,
    BackupRevealResponse,
    BackupStatusResponse,
    BackupVerifyRequest,
    BackupVerifyResponse,
)
from app.services.backup_service import BackupService

router = APIRouter(prefix="/backups", tags=["Local Backup & Recovery"])


@router.get(
    "/status",
    response_model=BackupStatusResponse,
    summary="Inspect backup scope, storage summary, last backup & excluded secrets",
)
def get_backup_status(
    current_user: User = Depends(get_current_user),
    service: BackupService = Depends(get_backup_service),
) -> BackupStatusResponse:
    _ = current_user
    return service.get_status()


@router.get(
    "",
    response_model=BackupHistoryResponse,
    summary="List local backup archives created or stored in managed backup directories",
)
def list_backups(
    current_user: User = Depends(get_current_user),
    service: BackupService = Depends(get_backup_service),
) -> BackupHistoryResponse:
    _ = current_user
    return service.list_history()


@router.post(
    "",
    response_model=BackupCreateResponse,
    summary="Create and verify a WAL-consistent local ZIP backup archive",
)
def create_backup(
    payload: BackupCreateRequest | None = None,
    current_user: User = Depends(get_current_user),
    service: BackupService = Depends(get_backup_service),
) -> BackupCreateResponse:
    _ = current_user
    dest = payload.destination_dir if payload else None
    return service.create_backup(destination_dir=dest)


@router.post(
    "/verify",
    response_model=BackupVerifyResponse,
    summary="Verify ZIP integrity, manifest, SHA-256 checksums, SQLite & FK checks",
)
def verify_backup(
    payload: BackupVerifyRequest,
    current_user: User = Depends(get_current_user),
    service: BackupService = Depends(get_backup_service),
) -> BackupVerifyResponse:
    _ = current_user
    return service.verify_backup(
        backup_id=payload.backup_id,
        backup_path=payload.backup_path,
    )


@router.post(
    "/restore",
    response_model=BackupRestoreResponse,
    summary="Stage, validate, safeguard, and restore a verified backup archive",
)
def restore_backup(
    payload: BackupRestoreRequest,
    current_user: User = Depends(get_current_user),
    service: BackupService = Depends(get_backup_service),
) -> BackupRestoreResponse:
    _ = current_user
    return service.restore_backup(
        backup_id=payload.backup_id,
        backup_path=payload.backup_path,
        confirm_restore=payload.confirm_restore,
    )


@router.post(
    "/{backup_id}/reveal",
    response_model=BackupRevealResponse,
    summary="Reveal backup folder cleanly on macOS Finder or return safe path",
)
def reveal_backup(
    backup_id: str,
    current_user: User = Depends(get_current_user),
    service: BackupService = Depends(get_backup_service),
) -> BackupRevealResponse:
    _ = current_user
    return service.reveal_backup(backup_id=backup_id)


@router.delete(
    "/{backup_id}",
    response_model=BackupDeleteResponse,
    summary="Delete a managed backup archive after explicit confirmation",
)
def delete_backup(
    backup_id: str,
    confirm: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    service: BackupService = Depends(get_backup_service),
) -> BackupDeleteResponse:
    _ = current_user
    return service.delete_backup(backup_id=backup_id, confirm=confirm)
