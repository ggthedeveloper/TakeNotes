import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { backupService } from '@/services/backupService';
import { useAuthStore } from '@/stores/authStore';

export const backupKeys = {
  status: ['backups', 'status'] as const,
  history: ['backups', 'history'] as const,
};

export function useBackupStatusQuery() {
  const token = useAuthStore((state) => state.token);
  return useQuery({
    queryKey: backupKeys.status,
    queryFn: () => backupService.getStatus(),
    enabled: Boolean(token),
    staleTime: 20_000,
  });
}

export function useBackupHistoryQuery() {
  const token = useAuthStore((state) => state.token);
  return useQuery({
    queryKey: backupKeys.history,
    queryFn: () => backupService.listHistory(),
    enabled: Boolean(token),
    staleTime: 20_000,
  });
}

export function useCreateBackupMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (destinationDir?: string) => backupService.createBackup(destinationDir),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: backupKeys.status });
      await queryClient.invalidateQueries({ queryKey: backupKeys.history });
    },
  });
}

export function useVerifyBackupMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { backupId?: string; backupPath?: string }) =>
      backupService.verifyBackup(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: backupKeys.history });
      await queryClient.invalidateQueries({ queryKey: backupKeys.status });
    },
  });
}

export function useRestoreBackupMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { backupId?: string; backupPath?: string; confirmRestore: boolean }) =>
      backupService.restoreBackup(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries();
    },
  });
}

export function useRevealBackupMutation() {
  return useMutation({
    mutationFn: (backupId: string) => backupService.revealBackup(backupId),
  });
}

export function useDeleteBackupMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ backupId, confirm }: { backupId: string; confirm: boolean }) =>
      backupService.deleteBackup(backupId, confirm),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: backupKeys.status });
      await queryClient.invalidateQueries({ queryKey: backupKeys.history });
    },
  });
}
