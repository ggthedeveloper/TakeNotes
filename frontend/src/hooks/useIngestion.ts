import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ingestionService } from '@/services/ingestionService';
import type {
  ManualSourceCreatePayload,
  ManualSourceUploadPayload,
  SourceCreatePayload,
} from '@/types/api';

const ACTIVE_STATUSES = new Set([
  'pending',
  'fetching_metadata',
  'acquiring_transcript',
  'transcribing',
]);

export const ingestionKeys = {
  sources: ['sources'] as const,
  sourceList: (projectId?: string) => ['sources', 'list', projectId ?? 'all'] as const,
  sourceDetail: (sourceId: string) => ['sources', 'detail', sourceId] as const,
  transcript: (lectureId: string) => ['lectures', 'transcript', lectureId] as const,
  jobs: (sourceId?: string) => ['jobs', 'list', sourceId ?? 'all'] as const,
};

export function useSourcesQuery(projectId?: string, enabled = true) {
  return useQuery({
    queryKey: ingestionKeys.sourceList(projectId),
    queryFn: () => ingestionService.listSources(projectId, 20, 0),
    enabled,
  });
}

export function useSourceDetailQuery(sourceId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: ingestionKeys.sourceDetail(sourceId ?? ''),
    queryFn: () => ingestionService.getSource(sourceId!),
    enabled: Boolean(sourceId) && enabled,
    refetchInterval: (query) => {
      const lectures = query.state.data?.lectures ?? [];
      const hasActive = lectures.some((lec) => ACTIVE_STATUSES.has(lec.processing_status));
      return hasActive ? 2500 : false;
    },
  });
}

export function useJobsQuery(sourceId?: string, enabled = true) {
  return useQuery({
    queryKey: ingestionKeys.jobs(sourceId),
    queryFn: () => ingestionService.listJobs(sourceId, 50, 0),
    enabled: Boolean(sourceId) && enabled,
    refetchInterval: (query) => {
      const items = query.state.data?.items ?? [];
      const hasActive = items.some((job) => ACTIVE_STATUSES.has(job.status));
      return hasActive ? 2000 : false;
    },
  });
}

export function useTranscriptQuery(lectureId: string | null) {
  return useQuery({
    queryKey: ingestionKeys.transcript(lectureId ?? ''),
    queryFn: () => ingestionService.getTranscript(lectureId!),
    enabled: Boolean(lectureId),
    retry: false,
  });
}

export function usePreviewSourceMutation() {
  return useMutation({
    mutationFn: ({ url, includePlaylist }: { url: string; includePlaylist: boolean }) =>
      ingestionService.previewSource(url, includePlaylist),
  });
}

export function useCreateSourceMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: SourceCreatePayload) => ingestionService.createSource(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ingestionKeys.sources });
    },
  });
}

export function useCreateManualSourceMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ManualSourceCreatePayload) =>
      ingestionService.createManualSource(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ingestionKeys.sources });
      queryClient.invalidateQueries({ queryKey: ['projects'] });
    },
  });
}

export function useCreateManualSourceUploadMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ManualSourceUploadPayload) =>
      ingestionService.createManualSourceUpload(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ingestionKeys.sources });
      queryClient.invalidateQueries({ queryKey: ['projects'] });
    },
  });
}

export function useUpdateSelectionMutation(sourceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { selected_video_ids?: string[]; select_all?: boolean }) =>
      ingestionService.updateSelection(sourceId, payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(ingestionKeys.sourceDetail(sourceId), updated);
    },
  });
}

export function useDeleteSourceMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (sourceId: string) => ingestionService.deleteSource(sourceId),
    onSuccess: (_data, sourceId) => {
      queryClient.removeQueries({ queryKey: ingestionKeys.sourceDetail(sourceId) });
      queryClient.removeQueries({ queryKey: ingestionKeys.jobs(sourceId) });
      queryClient.invalidateQueries({ queryKey: ['sources', 'list'] });
      queryClient.invalidateQueries({ queryKey: ['projects', 'list'] });
    },
  });
}

export function useRequestTranscriptMutation(sourceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ lectureId, language }: { lectureId: string; language?: string }) =>
      ingestionService.requestTranscript(lectureId, language),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ingestionKeys.sourceDetail(sourceId) });
      queryClient.invalidateQueries({ queryKey: ingestionKeys.jobs(sourceId) });
    },
  });
}

export function useUploadSubtitleMutation(sourceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      lectureId,
      file,
      language,
    }: {
      lectureId: string;
      file: File;
      language: string;
    }) => ingestionService.uploadSubtitle(lectureId, file, language),
    onSuccess: (_, vars) => {
      queryClient.invalidateQueries({ queryKey: ingestionKeys.sourceDetail(sourceId) });
      queryClient.invalidateQueries({ queryKey: ingestionKeys.jobs(sourceId) });
      queryClient.invalidateQueries({ queryKey: ingestionKeys.transcript(vars.lectureId) });
    },
  });
}

export function useUploadAudioMutation(sourceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      lectureId,
      file,
      userAuthorized,
      language,
    }: {
      lectureId: string;
      file: File;
      userAuthorized: boolean;
      language?: string;
    }) => ingestionService.uploadAudio(lectureId, file, userAuthorized, language),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ingestionKeys.sourceDetail(sourceId) });
      queryClient.invalidateQueries({ queryKey: ingestionKeys.jobs(sourceId) });
    },
  });
}

export function useRetryJobMutation(sourceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) => ingestionService.retryJob(jobId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ingestionKeys.sourceDetail(sourceId) });
      queryClient.invalidateQueries({ queryKey: ingestionKeys.jobs(sourceId) });
    },
  });
}
