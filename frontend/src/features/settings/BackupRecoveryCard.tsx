import { useState } from 'react';
import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  FolderOpen,
  HardDrive,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Trash2,
} from 'lucide-react';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import {
  useBackupHistoryQuery,
  useBackupStatusQuery,
  useCreateBackupMutation,
  useDeleteBackupMutation,
  useRestoreBackupMutation,
  useRevealBackupMutation,
  useVerifyBackupMutation,
} from '@/hooks/useBackups';
import { ApiClientError } from '@/services/apiClient';
import type { BackupRecordItem, BackupRestoreResponse, BackupVerifyResponse } from '@/types/api';
import { formatDate } from '@/utils/formatters';

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function shortHash(sha256: string): string {
  if (!sha256) return '—';
  return sha256.length > 16 ? `${sha256.slice(0, 12)}…${sha256.slice(-6)}` : sha256;
}

export function BackupRecoveryCard() {
  const statusQuery = useBackupStatusQuery();
  const historyQuery = useBackupHistoryQuery();
  const createMutation = useCreateBackupMutation();
  const verifyMutation = useVerifyBackupMutation();
  const restoreMutation = useRestoreBackupMutation();
  const revealMutation = useRevealBackupMutation();
  const deleteMutation = useDeleteBackupMutation();

  const [createPanelOpen, setCreatePanelOpen] = useState(false);
  const [destinationDir, setDestinationDir] = useState('');
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [createdResult, setCreatedResult] = useState<BackupRecordItem | null>(null);
  const [verifyReport, setVerifyReport] = useState<BackupVerifyResponse | null>(null);
  const [restorePreview, setRestorePreview] = useState<{
    record: BackupRecordItem;
    verification: BackupVerifyResponse;
  } | null>(null);
  const [restoreResult, setRestoreResult] = useState<BackupRestoreResponse | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const statusData =
    statusQuery.data && Array.isArray(statusQuery.data.included_scope) ? statusQuery.data : null;
  const backups = Array.isArray(historyQuery.data?.items) ? historyQuery.data.items : [];

  const handleOpenCreatePanel = () => {
    setActionError(null);
    setCreatedResult(null);
    if (!statusData) {
      setActionError(
        statusQuery.error instanceof ApiClientError
          ? statusQuery.error.message
          : 'Backup status is unavailable right now.',
      );
      return;
    }
    if (!destinationDir && statusData.default_backup_dir) {
      setDestinationDir(statusData.default_backup_dir);
    }
    setCreatePanelOpen(true);
  };

  const handleCreateBackup = async () => {
    setActionError(null);
    setActionMessage(null);
    setCreatedResult(null);
    try {
      const res = await createMutation.mutateAsync(
        destinationDir.trim() || statusData?.default_backup_dir,
      );
      setCreatedResult(res.backup);
      setActionMessage(res.message);
      setCreatePanelOpen(false);
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : 'Failed to create local backup.',
      );
    }
  };

  const handleVerifyBackup = async (record: BackupRecordItem) => {
    setActionError(null);
    setActionMessage(null);
    try {
      const report = await verifyMutation.mutateAsync({ backupId: record.backup_id });
      setVerifyReport(report);
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : 'Failed to verify backup.');
    }
  };

  const handlePrepareRestore = async (record: BackupRecordItem) => {
    setActionError(null);
    setActionMessage(null);
    setRestoreResult(null);
    try {
      const verification = await verifyMutation.mutateAsync({ backupId: record.backup_id });
      setRestorePreview({ record, verification });
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : 'Could not inspect backup for restore.',
      );
    }
  };

  const handleConfirmRestore = async () => {
    if (!restorePreview) return;
    setActionError(null);
    try {
      const res = await restoreMutation.mutateAsync({
        backupId: restorePreview.record.backup_id,
        confirmRestore: true,
      });
      setRestoreResult(res);
      setRestorePreview(null);
      setActionMessage(res.message);
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : 'Restore failed cleanly.');
    }
  };

  const handleRevealLocation = async (record: BackupRecordItem) => {
    setActionError(null);
    try {
      const res = await revealMutation.mutateAsync(record.backup_id);
      setActionMessage(res.message);
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : 'Could not open backup location.',
      );
    }
  };

  const handleDeleteBackup = async (record: BackupRecordItem) => {
    setActionError(null);
    setActionMessage(null);
    try {
      const res = await deleteMutation.mutateAsync({ backupId: record.backup_id, confirm: true });
      setConfirmDeleteId(null);
      setActionMessage(res.message);
      if (verifyReport?.backup_id === record.backup_id) setVerifyReport(null);
      if (restorePreview?.record.backup_id === record.backup_id) setRestorePreview(null);
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : 'Could not delete backup.');
    }
  };

  return (
    <Card id="backup-recovery">
      <CardHeader>
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Archive
                className="h-5 w-5 text-indigo-600 dark:text-indigo-400"
                aria-hidden="true"
              />
              <CardTitle>Backup &amp; Recovery</CardTitle>
              <Badge variant="indigo">Local SQLite + Assets</Badge>
            </div>
            <CardDescription className="mt-1">
              Create verified local ZIP backups of your database, transcripts, notes, handwriting,
              and exports. Credentials stay in macOS Keychain.
            </CardDescription>
          </div>
          <Button
            size="sm"
            leftIcon={<Archive className="h-4 w-4" />}
            onClick={handleOpenCreatePanel}
          >
            Create Backup
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-5">
        {actionError && (
          <Alert variant="error" title="Backup & Recovery Error">
            {actionError}
          </Alert>
        )}

        {actionMessage && (
          <Alert variant="success" title="Backup & Recovery Update">
            {actionMessage}
          </Alert>
        )}

        {statusQuery.isLoading ? (
          <Spinner label="Loading backup status..." />
        ) : statusQuery.isError ? (
          <Alert variant="error" title="Backup Status Unavailable">
            {statusQuery.error instanceof ApiClientError
              ? statusQuery.error.message
              : 'Could not load local backup status.'}
          </Alert>
        ) : statusData ? (
          <>
            {/* Status Metrics Strip */}
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-slate-200 p-3.5 dark:border-slate-800">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Last Successful Backup
                </p>
                <p className="mt-1 truncate text-xs font-semibold text-slate-900 dark:text-slate-100">
                  {statusData.last_backup ? statusData.last_backup.filename : 'None yet'}
                </p>
                <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                  {statusData.last_backup
                    ? `${formatDate(statusData.last_backup.created_at)} • ${formatBytes(
                        statusData.last_backup.size_bytes,
                      )}`
                    : 'Click Create Backup to protect local data'}
                </p>
              </div>

              <div className="rounded-xl border border-slate-200 p-3.5 dark:border-slate-800">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Backup Integrity
                </p>
                <div className="mt-1 flex items-center gap-1.5">
                  <Badge
                    variant={
                      statusData.last_backup?.integrity_status === 'verified'
                        ? 'emerald'
                        : 'neutral'
                    }
                  >
                    {statusData.last_backup
                      ? statusData.last_backup.integrity_status.toUpperCase()
                      : 'NO BACKUP'}
                  </Badge>
                </div>
                <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                  {statusData.last_backup
                    ? `SHA-256: ${shortHash(statusData.last_backup.sha256)}`
                    : 'SQLite WAL-consistent snapshot'}
                </p>
              </div>

              <div className="rounded-xl border border-slate-200 p-3.5 dark:border-slate-800">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Backups Available
                </p>
                <p className="mt-1 text-xl font-bold text-slate-900 dark:text-white">
                  {statusData.total_backups}
                </p>
                <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                  DB: {formatBytes(statusData.database_size_bytes)} &bull;{' '}
                  {statusData.storage_file_count} asset(s) (
                  {formatBytes(statusData.storage_size_bytes)})
                </p>
              </div>

              <div className="rounded-xl border border-slate-200 p-3.5 dark:border-slate-800">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Backup Location
                </p>
                <p
                  className="mt-1 break-all font-mono text-[11px] text-slate-700 dark:text-slate-300"
                  title={statusData.last_backup?.directory || statusData.default_backup_dir}
                >
                  {statusData.last_backup?.directory || statusData.default_backup_dir}
                </p>
                <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                  User-initiated only (₹0 local)
                </p>
              </div>
            </div>

            <Alert variant="info" title="Keychain Isolation & External Copy Tip">
              <p>{statusData.keychain_note}</p>
              <p className="mt-1">{statusData.manual_backup_note}</p>
            </Alert>
          </>
        ) : null}

        {/* Create Backup Confirmation & Destination Picker Panel */}
        {createPanelOpen && statusData && (
          <div className="space-y-4 rounded-xl border border-indigo-200 bg-indigo-50/40 p-4 dark:border-indigo-900 dark:bg-indigo-950/20">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                Confirm Local Backup Scope &amp; Destination
              </h3>
              <Badge variant="emerald">API Keys Excluded</Badge>
            </div>

            <div className="grid gap-4 text-xs sm:grid-cols-2">
              <div className="rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
                <p className="font-semibold text-emerald-700 dark:text-emerald-300">
                  Included Persistent Data
                </p>
                <ul className="mt-1.5 list-disc space-y-1 pl-4 text-slate-600 dark:text-slate-300">
                  {statusData.included_scope.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
              <div className="rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
                <p className="font-semibold text-amber-700 dark:text-amber-300">
                  Strictly Excluded (Never Backed Up)
                </p>
                <ul className="mt-1.5 list-disc space-y-1 pl-4 text-slate-600 dark:text-slate-300">
                  {statusData.excluded_scope.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            </div>

            <div className="space-y-2">
              <label
                htmlFor="backup-destination-input"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
              >
                Local Destination Folder
              </label>
              <input
                id="backup-destination-input"
                type="text"
                value={destinationDir}
                onChange={(e) => setDestinationDir(e.target.value)}
                placeholder={statusData.default_backup_dir}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 font-mono text-xs text-slate-900 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              />
              <div className="flex flex-wrap gap-2">
                {statusData.suggested_destinations.map((dest) => (
                  <button
                    key={dest}
                    type="button"
                    onClick={() => setDestinationDir(dest)}
                    className="rounded-md border border-slate-200 bg-white px-2.5 py-1 font-mono text-[11px] text-slate-600 hover:border-indigo-400 hover:text-indigo-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
                  >
                    Use: {dest}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap justify-end gap-2">
              <Button variant="ghost" size="sm" onClick={() => setCreatePanelOpen(false)}>
                Cancel
              </Button>
              <Button
                size="sm"
                leftIcon={<HardDrive className="h-4 w-4" />}
                isLoading={createMutation.isPending}
                onClick={() => void handleCreateBackup()}
              >
                Confirm &amp; Create Backup
              </Button>
            </div>
          </div>
        )}

        {/* Completion Details Card */}
        {createdResult && (
          <div className="space-y-2 rounded-xl border border-emerald-300 bg-emerald-50/50 p-4 dark:border-emerald-800 dark:bg-emerald-950/30">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-emerald-900 dark:text-emerald-200">
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                Backup Completed &amp; Validated
              </div>
              <Badge variant="emerald">Integrity Verified</Badge>
            </div>
            <p className="text-xs text-slate-700 dark:text-slate-300">
              File: <strong className="font-mono">{createdResult.filename}</strong> (
              {formatBytes(createdResult.size_bytes)})
            </p>
            <p className="break-all font-mono text-[11px] text-slate-600 dark:text-slate-400">
              Path: {createdResult.file_path}
            </p>
            <p className="break-all font-mono text-[11px] text-slate-600 dark:text-slate-400">
              SHA-256: {createdResult.sha256}
            </p>
          </div>
        )}

        {/* Detailed Verification Result */}
        {verifyReport && (
          <div
            className={`space-y-2 rounded-xl border p-4 ${
              verifyReport.valid
                ? 'border-emerald-300 bg-emerald-50/40 dark:border-emerald-800 dark:bg-emerald-950/20'
                : 'border-amber-300 bg-amber-50/50 dark:border-amber-800 dark:bg-amber-950/20'
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                <ShieldCheck className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                Verification Report: {verifyReport.filename}
              </div>
              <Badge variant={verifyReport.valid ? 'emerald' : 'amber'}>
                {verifyReport.valid ? 'PASSED ALL CHECKS' : 'INVALID / FAILED'}
              </Badge>
            </div>
            <div className="grid gap-2 text-xs sm:grid-cols-2">
              <div>
                ZIP &amp; Checksums:{' '}
                <strong>
                  {verifyReport.checksums_verified}/{verifyReport.total_manifest_files} files
                  verified
                </strong>
              </div>
              <div>
                SQLite &amp; FK Checks:{' '}
                <strong>
                  {verifyReport.db_integrity_ok ? 'OK' : 'Failed'} (
                  {verifyReport.foreign_key_violations} FK violations)
                </strong>
              </div>
              <div>
                Schema Compatible:{' '}
                <strong>
                  {verifyReport.schema_compatible
                    ? `Yes (${verifyReport.alembic_revision || 'core schema'})`
                    : 'Incompatible'}
                </strong>
              </div>
              <div>
                Secrets Excluded:{' '}
                <strong>
                  {verifyReport.excluded_secrets_confirmed ? 'Confirmed' : 'Violation'}
                </strong>
              </div>
            </div>
            {verifyReport.errors.length > 0 && (
              <ul className="list-disc pl-4 text-xs text-rose-600 dark:text-rose-400">
                {verifyReport.errors.map((e) => (
                  <li key={e}>{e}</li>
                ))}
              </ul>
            )}
          </div>
        )}

        {/* Restore Inspection & Confirmation Warning Panel */}
        {restorePreview && (
          <div className="space-y-4 rounded-xl border-2 border-amber-400 bg-amber-50/60 p-4 dark:border-amber-700 dark:bg-amber-950/30">
            <div className="flex flex-wrap items-start gap-2.5">
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" aria-hidden="true" />
              <div className="space-y-1">
                <h3 className="text-sm font-bold text-slate-900 dark:text-white">
                  Confirm Backup Restoration — Current Data Will Be Replaced
                </h3>
                <p className="text-xs leading-relaxed text-slate-700 dark:text-slate-300">
                  Restoring <strong>{restorePreview.record.filename}</strong> replaces your current
                  active SQLite database and uploaded/generated storage files. TakeNotes first
                  stages validation in a temporary directory and automatically creates a{' '}
                  <strong>pre-restore safety backup</strong> of your current data before swapping.
                </p>
              </div>
            </div>

            <div className="grid gap-2 rounded-lg border border-amber-200 bg-white p-3 text-xs sm:grid-cols-2 dark:border-amber-900 dark:bg-slate-900">
              <div>
                Backup File: <strong>{restorePreview.record.filename}</strong>
              </div>
              <div>
                Created:{' '}
                <strong>
                  {formatDate(
                    restorePreview.verification.created_at || restorePreview.record.created_at,
                  )}
                </strong>
              </div>
              <div>
                App Version: <strong>{restorePreview.verification.app_version || '0.1.0'}</strong>
              </div>
              <div>
                Archive &amp; DB Integrity:{' '}
                <strong>
                  {restorePreview.verification.valid ? 'Verified & Compatible' : 'Invalid'}
                </strong>
              </div>
            </div>

            {restorePreview.verification.contents_summary.length > 0 && (
              <div className="text-xs text-slate-700 dark:text-slate-300">
                <p className="font-semibold">Archive Contents:</p>
                <ul className="mt-1 list-disc space-y-0.5 pl-4">
                  {restorePreview.verification.contents_summary.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              </div>
            )}

            <div className="flex flex-wrap justify-end gap-2">
              <Button variant="secondary" size="sm" onClick={() => setRestorePreview(null)}>
                Cancel Restoration
              </Button>
              <Button
                variant="danger"
                size="sm"
                disabled={!restorePreview.verification.valid}
                isLoading={restoreMutation.isPending}
                leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                onClick={() => void handleConfirmRestore()}
              >
                Confirm &amp; Restore Backup
              </Button>
            </div>
          </div>
        )}

        {restoreResult && (
          <Alert variant="success" title="Safe Staged Restoration Complete">
            <p>{restoreResult.message}</p>
            <p className="mt-1 font-mono text-[11px]">
              Safety pre-restore backup: {restoreResult.safety_backup_filename} (
              {restoreResult.restored_file_count} storage asset(s) restored,{' '}
              {restoreResult.foreign_key_violations} FK violations).
            </p>
          </Alert>
        )}

        {/* Local Backup History */}
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
              Local Backup History ({backups.length})
            </h3>
            <span className="text-xs text-slate-500 dark:text-slate-400">
              Old backups are never deleted automatically.
            </span>
          </div>

          {historyQuery.isLoading ? (
            <Spinner label="Loading backup history..." />
          ) : backups.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 p-6 text-center text-xs text-slate-500 dark:border-slate-700 dark:text-slate-400">
              No local backups recorded yet. Click <strong>Create Backup</strong> above to create
              your first verified archive.
            </div>
          ) : (
            <div className="space-y-2.5">
              {backups.map((b) => {
                const isConfirmDelete = confirmDeleteId === b.backup_id;
                return (
                  <div
                    key={b.backup_id}
                    className="flex flex-col justify-between gap-3 rounded-xl border border-slate-200 p-3.5 sm:flex-row sm:items-center dark:border-slate-800"
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="break-all font-mono text-xs font-semibold text-slate-900 sm:text-sm dark:text-slate-100">
                          {b.filename}
                        </span>
                        <Badge variant={b.integrity_status === 'verified' ? 'emerald' : 'amber'}>
                          {b.integrity_status}
                        </Badge>
                        {b.is_safety_backup && <Badge variant="violet">Safety Pre-Restore</Badge>}
                      </div>
                      <p className="text-xs text-slate-600 dark:text-slate-400">
                        {formatDate(b.created_at)} &bull; {formatBytes(b.size_bytes)} &bull;{' '}
                        {b.file_count} files &bull; SHA-256{' '}
                        <span className="font-mono">{shortHash(b.sha256)}</span>
                      </p>
                      {b.error_message && (
                        <p className="inline-flex items-center gap-1 text-xs text-rose-600 dark:text-rose-400">
                          <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                          {b.error_message}
                        </p>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <Button
                        size="sm"
                        variant="secondary"
                        isLoading={verifyMutation.isPending}
                        onClick={() => void handleVerifyBackup(b)}
                      >
                        Verify
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        leftIcon={<FolderOpen className="h-3.5 w-3.5" />}
                        onClick={() => void handleRevealLocation(b)}
                      >
                        Open Location
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                        onClick={() => void handlePrepareRestore(b)}
                      >
                        Restore
                      </Button>
                      {!isConfirmDelete ? (
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-label={`Delete ${b.filename}`}
                          onClick={() => setConfirmDeleteId(b.backup_id)}
                        >
                          <Trash2 className="h-3.5 w-3.5 text-rose-500" aria-hidden="true" />
                        </Button>
                      ) : (
                        <div className="flex items-center gap-1">
                          <Button
                            size="sm"
                            variant="danger"
                            isLoading={deleteMutation.isPending}
                            onClick={() => void handleDeleteBackup(b)}
                          >
                            Confirm Delete
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setConfirmDeleteId(null)}
                          >
                            Cancel
                          </Button>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
