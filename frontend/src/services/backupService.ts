import { apiRequest } from '@/services/apiClient';
import type {
  BackupCreateResponse,
  BackupDeleteResponse,
  BackupHistoryResponse,
  BackupRestoreResponse,
  BackupRevealResponse,
  BackupStatusResponse,
  BackupVerifyResponse,
} from '@/types/api';

export const backupService = {
  getStatus(): Promise<BackupStatusResponse> {
    return apiRequest<BackupStatusResponse>('/backups/status');
  },

  listHistory(): Promise<BackupHistoryResponse> {
    return apiRequest<BackupHistoryResponse>('/backups');
  },

  createBackup(destinationDir?: string): Promise<BackupCreateResponse> {
    return apiRequest<BackupCreateResponse>('/backups', {
      method: 'POST',
      body: {
        destination_dir: destinationDir?.trim() || null,
      },
    });
  },

  verifyBackup(payload: { backupId?: string; backupPath?: string }): Promise<BackupVerifyResponse> {
    return apiRequest<BackupVerifyResponse>('/backups/verify', {
      method: 'POST',
      body: {
        backup_id: payload.backupId ?? null,
        backup_path: payload.backupPath ?? null,
      },
    });
  },

  restoreBackup(payload: {
    backupId?: string;
    backupPath?: string;
    confirmRestore: boolean;
  }): Promise<BackupRestoreResponse> {
    return apiRequest<BackupRestoreResponse>('/backups/restore', {
      method: 'POST',
      body: {
        backup_id: payload.backupId ?? null,
        backup_path: payload.backupPath ?? null,
        confirm_restore: payload.confirmRestore,
      },
    });
  },

  revealBackup(backupId: string): Promise<BackupRevealResponse> {
    return apiRequest<BackupRevealResponse>(`/backups/${encodeURIComponent(backupId)}/reveal`, {
      method: 'POST',
    });
  },

  deleteBackup(backupId: string, confirm: boolean): Promise<BackupDeleteResponse> {
    return apiRequest<BackupDeleteResponse>(
      `/backups/${encodeURIComponent(backupId)}?confirm=${confirm ? 'true' : 'false'}`,
      {
        method: 'DELETE',
      },
    );
  },
};
