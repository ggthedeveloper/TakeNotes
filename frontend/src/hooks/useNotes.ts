import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { notesService } from '@/services/notesService';
import type { NotesGeneratePayload, NotesRegeneratePayload, NotesUpdatePayload } from '@/types/api';

const TERMINAL_STATES = new Set(['completed', 'failed']);

export const notesKeys = {
  lectureList: (lectureId: string) => ['notes', 'lecture', lectureId] as const,
  sourceList: (sourceId: string) => ['notes', 'source', sourceId] as const,
  document: (documentId: string) => ['notes', 'document', documentId] as const,
  versions: (documentId: string) => ['notes', 'versions', documentId] as const,
  coverage: (documentId: string) => ['notes', 'coverage', documentId] as const,
  job: (jobId: string) => ['notes', 'job', jobId] as const,
};

export function useLectureNotesQuery(lectureId: string | undefined) {
  return useQuery({
    queryKey: notesKeys.lectureList(lectureId ?? ''),
    queryFn: () => notesService.listLectureNotes(lectureId!),
    enabled: Boolean(lectureId),
    refetchInterval: (query) => {
      const items = query.state.data?.items ?? [];
      const hasActive = items.some((item) => !TERMINAL_STATES.has(item.status));
      return hasActive ? 1800 : false;
    },
  });
}

export function useSourceNotesQuery(sourceId: string | undefined) {
  return useQuery({
    queryKey: notesKeys.sourceList(sourceId ?? ''),
    queryFn: () => notesService.listSourceNotes(sourceId!),
    enabled: Boolean(sourceId),
    refetchInterval: (query) => {
      const items = query.state.data?.items ?? [];
      const hasActive = items.some((item) => !TERMINAL_STATES.has(item.status));
      return hasActive ? 1800 : false;
    },
  });
}

export function useNotesDocumentQuery(documentId: string | undefined) {
  return useQuery({
    queryKey: notesKeys.document(documentId ?? ''),
    queryFn: () => notesService.getDocument(documentId!),
    enabled: Boolean(documentId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (!status || TERMINAL_STATES.has(status)) return false;
      return 1500;
    },
  });
}

export function useNotesJobQuery(jobId: string | null) {
  return useQuery({
    queryKey: notesKeys.job(jobId ?? ''),
    queryFn: () => notesService.getJob(jobId!),
    enabled: Boolean(jobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status && TERMINAL_STATES.has(status)) return false;
      return 1200;
    },
  });
}

export function useNotesVersionsQuery(documentId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: notesKeys.versions(documentId ?? ''),
    queryFn: () => notesService.listVersions(documentId!),
    enabled: Boolean(documentId) && enabled,
  });
}

export function useNotesCoverageQuery(documentId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: notesKeys.coverage(documentId ?? ''),
    queryFn: () => notesService.getCoverage(documentId!),
    enabled: Boolean(documentId) && enabled,
  });
}

export function useGenerateLectureNotesMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ lectureId, payload }: { lectureId: string; payload: NotesGeneratePayload }) =>
      notesService.generateLectureNotes(lectureId, payload),
    onSuccess: (_data, vars) => {
      void queryClient.invalidateQueries({ queryKey: notesKeys.lectureList(vars.lectureId) });
    },
  });
}

export function useGeneratePlaylistNotesMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ sourceId, payload }: { sourceId: string; payload: NotesGeneratePayload }) =>
      notesService.generatePlaylistNotes(sourceId, payload),
    onSuccess: (_data, vars) => {
      void queryClient.invalidateQueries({ queryKey: notesKeys.sourceList(vars.sourceId) });
    },
  });
}

export function useUpdateNotesMutation(documentId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: NotesUpdatePayload) => notesService.updateDocument(documentId, payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(notesKeys.document(documentId), updated);
      void queryClient.invalidateQueries({ queryKey: notesKeys.versions(documentId) });
      void queryClient.invalidateQueries({ queryKey: notesKeys.coverage(documentId) });
    },
  });
}

export function useRegenerateNotesMutation(documentId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: NotesRegeneratePayload) =>
      notesService.regenerateDocument(documentId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: notesKeys.document(documentId) });
      void queryClient.invalidateQueries({ queryKey: notesKeys.versions(documentId) });
    },
  });
}

export function useRestoreNotesVersionMutation(documentId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (versionNumber: number) => notesService.restoreVersion(documentId, versionNumber),
    onSuccess: (restored) => {
      queryClient.setQueryData(notesKeys.document(documentId), restored);
      void queryClient.invalidateQueries({ queryKey: notesKeys.versions(documentId) });
      void queryClient.invalidateQueries({ queryKey: notesKeys.coverage(documentId) });
    },
  });
}
