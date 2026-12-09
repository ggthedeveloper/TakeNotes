import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ingestionKeys } from '@/hooks/useIngestion';
import { analysisService } from '@/services/analysisService';
import type { LectureAnalyzePayload, PlaylistAnalyzePayload } from '@/types/api';

const ACTIVE_ANALYSIS_STATUSES = new Set([
  'pending',
  'preprocessing',
  'analyzing_chunks',
  'reconciling',
  'validating',
]);

export const analysisKeys = {
  lectureLatest: (lectureId: string) => ['analyses', 'lecture', lectureId, 'latest'] as const,
  lectureHistory: (lectureId: string) => ['analyses', 'lecture', lectureId, 'history'] as const,
  playlistLatest: (sourceId: string) => ['analyses', 'playlist', sourceId, 'latest'] as const,
};

export function useLectureAnalysisQuery(lectureId: string | null) {
  return useQuery({
    queryKey: analysisKeys.lectureLatest(lectureId ?? ''),
    queryFn: () => analysisService.getLatestLectureAnalysis(lectureId!),
    enabled: Boolean(lectureId),
    retry: false,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && ACTIVE_ANALYSIS_STATUSES.has(status) ? 2000 : false;
    },
  });
}

export function useLectureAnalysisHistoryQuery(lectureId: string | null) {
  return useQuery({
    queryKey: analysisKeys.lectureHistory(lectureId ?? ''),
    queryFn: () => analysisService.listLectureAnalysisHistory(lectureId!, 20, 0),
    enabled: Boolean(lectureId),
    retry: false,
  });
}

export function usePlaylistAnalysisQuery(sourceId: string | undefined) {
  return useQuery({
    queryKey: analysisKeys.playlistLatest(sourceId ?? ''),
    queryFn: () => analysisService.getLatestPlaylistAnalysis(sourceId!),
    enabled: Boolean(sourceId),
    retry: false,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && ACTIVE_ANALYSIS_STATUSES.has(status) ? 2000 : false;
    },
  });
}

export function useStartLectureAnalysisMutation(sourceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ lectureId, payload }: { lectureId: string; payload: LectureAnalyzePayload }) =>
      analysisService.startLectureAnalysis(lectureId, payload),
    onSuccess: (_, vars) => {
      queryClient.invalidateQueries({ queryKey: analysisKeys.lectureLatest(vars.lectureId) });
      queryClient.invalidateQueries({ queryKey: analysisKeys.lectureHistory(vars.lectureId) });
      queryClient.invalidateQueries({ queryKey: ingestionKeys.jobs(sourceId) });
    },
  });
}

export function useRetryLectureAnalysisMutation(sourceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (lectureId: string) => analysisService.retryLectureAnalysis(lectureId),
    onSuccess: (_, lectureId) => {
      queryClient.invalidateQueries({ queryKey: analysisKeys.lectureLatest(lectureId) });
      queryClient.invalidateQueries({ queryKey: analysisKeys.lectureHistory(lectureId) });
      queryClient.invalidateQueries({ queryKey: ingestionKeys.jobs(sourceId) });
    },
  });
}

export function useStartPlaylistAnalysisMutation(sourceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: PlaylistAnalyzePayload) =>
      analysisService.startPlaylistAnalysis(sourceId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: analysisKeys.playlistLatest(sourceId) });
      queryClient.invalidateQueries({ queryKey: ingestionKeys.jobs(sourceId) });
    },
  });
}
