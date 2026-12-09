import { apiRequest } from '@/services/apiClient';
import type {
  NotesCoverageReport,
  NotesDocument,
  NotesDocumentVersion,
  NotesGeneratePayload,
  NotesGenerationJob,
  NotesRegeneratePayload,
  NotesStartResponse,
  NotesUpdatePayload,
  PaginatedResponse,
} from '@/types/api';

export const notesService = {
  generateLectureNotes(
    lectureId: string,
    payload: NotesGeneratePayload,
  ): Promise<NotesStartResponse> {
    return apiRequest<NotesStartResponse>(`/lectures/${lectureId}/notes`, {
      method: 'POST',
      body: payload,
    });
  },

  listLectureNotes(
    lectureId: string,
    limit = 20,
    offset = 0,
  ): Promise<PaginatedResponse<NotesDocument>> {
    return apiRequest<PaginatedResponse<NotesDocument>>(
      `/lectures/${lectureId}/notes?limit=${limit}&offset=${offset}`,
    );
  },

  generatePlaylistNotes(
    sourceId: string,
    payload: NotesGeneratePayload,
  ): Promise<NotesStartResponse> {
    return apiRequest<NotesStartResponse>(`/sources/${sourceId}/notes`, {
      method: 'POST',
      body: payload,
    });
  },

  listSourceNotes(
    sourceId: string,
    limit = 20,
    offset = 0,
  ): Promise<PaginatedResponse<NotesDocument>> {
    return apiRequest<PaginatedResponse<NotesDocument>>(
      `/sources/${sourceId}/notes?limit=${limit}&offset=${offset}`,
    );
  },

  getDocument(documentId: string): Promise<NotesDocument> {
    return apiRequest<NotesDocument>(`/notes/${documentId}`);
  },

  updateDocument(documentId: string, payload: NotesUpdatePayload): Promise<NotesDocument> {
    return apiRequest<NotesDocument>(`/notes/${documentId}`, {
      method: 'PATCH',
      body: payload,
    });
  },

  regenerateDocument(
    documentId: string,
    payload: NotesRegeneratePayload,
  ): Promise<NotesStartResponse> {
    return apiRequest<NotesStartResponse>(`/notes/${documentId}/regenerate`, {
      method: 'POST',
      body: payload,
    });
  },

  listVersions(documentId: string): Promise<NotesDocumentVersion[]> {
    return apiRequest<NotesDocumentVersion[]>(`/notes/${documentId}/versions`);
  },

  restoreVersion(documentId: string, versionNumber: number): Promise<NotesDocument> {
    return apiRequest<NotesDocument>(`/notes/${documentId}/restore`, {
      method: 'POST',
      body: { version_number: versionNumber },
    });
  },

  getCoverage(documentId: string): Promise<NotesCoverageReport> {
    return apiRequest<NotesCoverageReport>(`/notes/${documentId}/coverage`);
  },

  getJob(jobId: string): Promise<NotesGenerationJob> {
    return apiRequest<NotesGenerationJob>(`/notes/jobs/${jobId}`);
  },
};
