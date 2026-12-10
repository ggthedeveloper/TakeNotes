import { API_BASE_URL, ApiClientError, apiRequest } from '@/services/apiClient';
import { useAuthStore } from '@/stores/authStore';
import type {
  ManualSourceCreatePayload,
  ManualSourceUploadPayload,
  PaginatedResponse,
  ProcessingJob,
  SourceCreatePayload,
  SourceDetail,
  SourcePreviewResponse,
  SourceSummary,
  Transcript,
} from '@/types/api';

export const ingestionService = {
  previewSource(url: string, includePlaylist = true): Promise<SourcePreviewResponse> {
    return apiRequest<SourcePreviewResponse>('/sources/preview', {
      method: 'POST',
      body: { url, include_playlist: includePlaylist },
    });
  },

  createSource(payload: SourceCreatePayload): Promise<SourceDetail> {
    return apiRequest<SourceDetail>('/sources', {
      method: 'POST',
      body: payload,
    });
  },

  createManualSource(payload: ManualSourceCreatePayload): Promise<SourceDetail> {
    return apiRequest<SourceDetail>('/sources/manual', {
      method: 'POST',
      body: payload,
    });
  },

  createManualSourceUpload(payload: ManualSourceUploadPayload): Promise<SourceDetail> {
    const formData = new FormData();
    formData.append('title', payload.title);
    formData.append('language', payload.language);
    formData.append('transcript_format', payload.transcript_format);
    if (payload.description) formData.append('description', payload.description);
    if (payload.project_id) formData.append('project_id', payload.project_id);
    if (payload.new_project_title) formData.append('new_project_title', payload.new_project_title);
    formData.append('file', payload.file);
    return apiRequest<SourceDetail>('/sources/manual/upload', {
      method: 'POST',
      body: formData,
    });
  },

  listSources(
    projectId?: string,
    limit = 20,
    offset = 0,
  ): Promise<PaginatedResponse<SourceSummary>> {
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    });
    if (projectId) {
      params.set('project_id', projectId);
    }
    return apiRequest<PaginatedResponse<SourceSummary>>(`/sources?${params.toString()}`);
  },

  getSource(sourceId: string): Promise<SourceDetail> {
    return apiRequest<SourceDetail>(`/sources/${sourceId}`);
  },

  updateSelection(
    sourceId: string,
    payload: { selected_video_ids?: string[]; select_all?: boolean },
  ): Promise<SourceDetail> {
    return apiRequest<SourceDetail>(`/sources/${sourceId}/selection`, {
      method: 'PATCH',
      body: payload,
    });
  },

  deleteSource(sourceId: string): Promise<void> {
    return apiRequest<void>(`/sources/${sourceId}`, {
      method: 'DELETE',
    });
  },

  requestTranscript(lectureId: string, language?: string): Promise<ProcessingJob> {
    return apiRequest<ProcessingJob>(`/lectures/${lectureId}/transcript`, {
      method: 'POST',
      body: language ? { language } : {},
    });
  },

  uploadSubtitle(lectureId: string, file: File, language: string): Promise<Transcript> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('language', language);
    return apiRequest<Transcript>(`/lectures/${lectureId}/transcript/upload`, {
      method: 'POST',
      body: formData,
    });
  },

  uploadAudio(
    lectureId: string,
    file: File,
    userAuthorized: boolean,
    language?: string,
  ): Promise<ProcessingJob> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('user_authorized', String(userAuthorized));
    if (language && language.trim()) {
      formData.append('language', language.trim());
    }
    return apiRequest<ProcessingJob>(`/lectures/${lectureId}/audio`, {
      method: 'POST',
      body: formData,
    });
  },

  getTranscript(lectureId: string): Promise<Transcript> {
    return apiRequest<Transcript>(`/lectures/${lectureId}/transcript`);
  },

  async downloadTranscript(lectureId: string, format: 'txt' | 'srt' | 'vtt'): Promise<void> {
    const token = useAuthStore.getState().token;
    const response = await fetch(
      `${API_BASE_URL}/lectures/${lectureId}/transcript/download?format=${format}`,
      {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      },
    );
    if (!response.ok) {
      throw new ApiClientError('Failed to download transcript.', response.status);
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `lecture-${lectureId}.${format}`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },

  listJobs(sourceId?: string, limit = 30, offset = 0): Promise<PaginatedResponse<ProcessingJob>> {
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    });
    if (sourceId) {
      params.set('source_id', sourceId);
    }
    return apiRequest<PaginatedResponse<ProcessingJob>>(`/jobs?${params.toString()}`);
  },

  getJob(jobId: string): Promise<ProcessingJob> {
    return apiRequest<ProcessingJob>(`/jobs/${jobId}`);
  },

  retryJob(jobId: string): Promise<ProcessingJob> {
    return apiRequest<ProcessingJob>(`/jobs/${jobId}/retry`, {
      method: 'POST',
    });
  },
};
