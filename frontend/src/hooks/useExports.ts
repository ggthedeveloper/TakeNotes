import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { exportService } from '@/services/exportService';
import type { DocumentExport, ExportConfiguration } from '@/types/api';

const ACTIVE_EXPORT_STATUSES = new Set([
  'pending',
  'queued',
  'rendering_export',
  'packaging_export',
]);

export const exportKeys = {
  allNotes: ['exports', 'all-notes'] as const,
  list: (documentId?: string) => ['exports', 'list', documentId ?? 'all'] as const,
  detail: (exportId: string) => ['exports', 'detail', exportId] as const,
};

export function useAllNotesForStudio() {
  return useQuery({
    queryKey: exportKeys.allNotes,
    queryFn: () => exportService.listAllNotes(50),
  });
}

export function useExportsList(documentId?: string) {
  return useQuery({
    queryKey: exportKeys.list(documentId),
    queryFn: () => exportService.listExports(documentId),
    refetchInterval: (query) => {
      const items: DocumentExport[] = query.state.data?.items ?? [];
      const hasActive = items.some((item) => ACTIVE_EXPORT_STATUSES.has(item.status));
      return hasActive ? 1200 : false;
    },
  });
}

export function useCreateExportMutation(documentId?: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (config: ExportConfiguration) => exportService.createExport(config),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: exportKeys.list(documentId) });
      queryClient.invalidateQueries({ queryKey: exportKeys.list(undefined) });
    },
  });
}

export function usePreviewExportMutation() {
  return useMutation({
    mutationFn: (config: ExportConfiguration) => exportService.previewExport(config),
  });
}

export function useDeleteExportMutation(documentId?: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (exportId: string) => exportService.deleteExport(exportId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: exportKeys.list(documentId) });
      queryClient.invalidateQueries({ queryKey: exportKeys.list(undefined) });
    },
  });
}

export function useCleanupExportsMutation(documentId?: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => exportService.cleanupExpired(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: exportKeys.list(documentId) });
      queryClient.invalidateQueries({ queryKey: exportKeys.list(undefined) });
    },
  });
}
