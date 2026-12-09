import { apiRequest } from '@/services/apiClient';
import type {
  LectureAnalysis,
  LectureAnalysisStartResponse,
  LectureAnalyzePayload,
  PaginatedResponse,
  PlaylistAnalysis,
  PlaylistAnalysisStartResponse,
  PlaylistAnalyzePayload,
} from '@/types/api';

export const analysisService = {
  startLectureAnalysis(
    lectureId: string,
    payload: LectureAnalyzePayload,
  ): Promise<LectureAnalysisStartResponse> {
    return apiRequest<LectureAnalysisStartResponse>(`/lectures/${lectureId}/analyze`, {
      method: 'POST',
      body: payload,
    });
  },

  getLatestLectureAnalysis(lectureId: string): Promise<LectureAnalysis> {
    return apiRequest<LectureAnalysis>(`/lectures/${lectureId}/analysis`);
  },

  listLectureAnalysisHistory(
    lectureId: string,
    limit = 20,
    offset = 0,
  ): Promise<PaginatedResponse<LectureAnalysis>> {
    return apiRequest<PaginatedResponse<LectureAnalysis>>(
      `/lectures/${lectureId}/analysis/history?limit=${limit}&offset=${offset}`,
    );
  },

  retryLectureAnalysis(lectureId: string): Promise<LectureAnalysisStartResponse> {
    return apiRequest<LectureAnalysisStartResponse>(`/lectures/${lectureId}/analysis/retry`, {
      method: 'POST',
    });
  },

  getAnalysisById(analysisId: string): Promise<LectureAnalysis> {
    return apiRequest<LectureAnalysis>(`/analyses/${analysisId}`);
  },

  startPlaylistAnalysis(
    sourceId: string,
    payload: PlaylistAnalyzePayload,
  ): Promise<PlaylistAnalysisStartResponse> {
    return apiRequest<PlaylistAnalysisStartResponse>(`/sources/${sourceId}/analyze`, {
      method: 'POST',
      body: payload,
    });
  },

  getLatestPlaylistAnalysis(sourceId: string): Promise<PlaylistAnalysis> {
    return apiRequest<PlaylistAnalysis>(`/sources/${sourceId}/analysis`);
  },
};
