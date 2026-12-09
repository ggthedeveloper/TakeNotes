import { API_BASE_URL, ApiClientError, apiRequest } from '@/services/apiClient';
import { useAuthStore } from '@/stores/authStore';
import type {
  DocumentExport,
  ExportConfiguration,
  ExportPreviewResponse,
  NotesDocument,
  PaginatedResponse,
} from '@/types/api';

export const exportService = {
  listAllNotes(limit = 50): Promise<PaginatedResponse<NotesDocument>> {
    return apiRequest<PaginatedResponse<NotesDocument>>(`/notes?limit=${limit}`);
  },

  createExport(config: ExportConfiguration): Promise<DocumentExport> {
    return apiRequest<DocumentExport>('/exports', {
      method: 'POST',
      body: config,
    });
  },

  listExports(documentId?: string): Promise<PaginatedResponse<DocumentExport>> {
    const query = documentId ? `?document_id=${encodeURIComponent(documentId)}` : '';
    return apiRequest<PaginatedResponse<DocumentExport>>(`/exports${query}`);
  },

  getExport(exportId: string): Promise<DocumentExport> {
    return apiRequest<DocumentExport>(`/exports/${exportId}`);
  },

  previewExport(config: ExportConfiguration): Promise<ExportPreviewResponse> {
    return apiRequest<ExportPreviewResponse>('/exports/preview', {
      method: 'POST',
      body: config,
    });
  },

  deleteExport(exportId: string): Promise<void> {
    return apiRequest<void>(`/exports/${exportId}`, {
      method: 'DELETE',
    });
  },

  cleanupExpired(): Promise<{ cleaned: number }> {
    return apiRequest<{ cleaned: number }>('/exports/cleanup', {
      method: 'POST',
    });
  },

  async downloadExport(exportId: string, fallbackFileName?: string): Promise<void> {
    const token = useAuthStore.getState().token;
    const response = await fetch(`${API_BASE_URL}/exports/${exportId}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!response.ok) {
      let detail = 'Failed to download export.';
      try {
        const data = (await response.json()) as { detail?: string };
        if (data?.detail) detail = data.detail;
      } catch {
        // Ignore parse error on non-JSON error responses
      }
      throw new ApiClientError(detail, response.status);
    }

    const blob = await response.blob();
    const disposition = response.headers.get('content-disposition') ?? '';
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const filename = match?.[1] || fallbackFileName || `lecturenote_export_${exportId}`;

    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  },
};
