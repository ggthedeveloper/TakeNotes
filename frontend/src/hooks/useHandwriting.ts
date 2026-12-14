import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchAuthenticatedBlob, handwritingService } from '@/services/handwritingService';
import type { HandwritingLanguage, HandwritingRenderConfig } from '@/types/api';

const TERMINAL_STATES = new Set(['completed', 'failed']);

export const handwritingKeys = {
  fonts: ['handwriting', 'fonts'] as const,
  profiles: ['handwriting', 'profiles'] as const,
  profile: (id: string) => ['handwriting', 'profile', id] as const,
  glyphs: (id: string) => ['handwriting', 'glyphs', id] as const,
  versions: (id: string) => ['handwriting', 'versions', id] as const,
  renders: (docId: string) => ['handwriting', 'renders', docId] as const,
  render: (id: string) => ['handwriting', 'render', id] as const,
  job: (id: string) => ['handwriting', 'job', id] as const,
};

export function useAuthImageUrl(path: string | null | undefined) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!path) {
      setUrl(null);
      return;
    }
    let cancelled = false;
    let objectUrl: string | null = null;
    void fetchAuthenticatedBlob(path)
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => {
        if (!cancelled) setUrl(null);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [path]);
  return url;
}

export function useReadyMadeFontsQuery() {
  return useQuery({
    queryKey: handwritingKeys.fonts,
    queryFn: () => handwritingService.listFonts(),
  });
}

export function useHandwritingProfilesQuery() {
  return useQuery({
    queryKey: handwritingKeys.profiles,
    queryFn: () => handwritingService.listProfiles(),
  });
}

export function useHandwritingProfileQuery(profileId: string | undefined) {
  return useQuery({
    queryKey: handwritingKeys.profile(profileId ?? ''),
    queryFn: () => handwritingService.getProfile(profileId!),
    enabled: Boolean(profileId),
  });
}

export function useProfileGlyphsQuery(profileId: string | undefined) {
  return useQuery({
    queryKey: handwritingKeys.glyphs(profileId ?? ''),
    queryFn: () => handwritingService.listGlyphs(profileId!),
    enabled: Boolean(profileId),
  });
}

export function useProfileVersionsQuery(profileId: string | undefined) {
  return useQuery({
    queryKey: handwritingKeys.versions(profileId ?? ''),
    queryFn: () => handwritingService.listProfileVersions(profileId!),
    enabled: Boolean(profileId),
  });
}

export function useHandwritingJobQuery(jobId: string | null) {
  return useQuery({
    queryKey: handwritingKeys.job(jobId ?? ''),
    queryFn: () => handwritingService.getJob(jobId!),
    enabled: Boolean(jobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status && TERMINAL_STATES.has(status)) return false;
      return 1200;
    },
  });
}

export function useDocumentRendersQuery(documentId: string | undefined) {
  return useQuery({
    queryKey: handwritingKeys.renders(documentId ?? ''),
    queryFn: () => handwritingService.listDocumentRenders(documentId!),
    enabled: Boolean(documentId),
    refetchInterval: (query) => {
      const list = query.state.data ?? [];
      const active = list.some((r) => !TERMINAL_STATES.has(r.status));
      return active ? 1500 : false;
    },
  });
}

export function useCreateProfileMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { profile_name: string; language: HandwritingLanguage }) =>
      handwritingService.createProfile(payload),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: handwritingKeys.profiles });
    },
  });
}

export function useUpdateProfileMutation(profileId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { profile_name?: string; is_approved?: boolean }) =>
      handwritingService.updateProfile(profileId, payload),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: handwritingKeys.profiles });
      void qc.invalidateQueries({ queryKey: handwritingKeys.profile(profileId) });
    },
  });
}

export function useDeleteProfileMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (profileId: string) => handwritingService.deleteProfile(profileId),
    onSuccess: (_data, profileId) => {
      qc.removeQueries({ queryKey: handwritingKeys.profile(profileId) });
      qc.removeQueries({ queryKey: handwritingKeys.glyphs(profileId) });
      qc.removeQueries({ queryKey: handwritingKeys.versions(profileId) });
      void qc.invalidateQueries({ queryKey: handwritingKeys.profiles });
    },
  });
}

export function useUploadSamplesMutation(profileId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (files: File[]) => handwritingService.uploadSamples(profileId, files),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: handwritingKeys.profile(profileId) });
      void qc.invalidateQueries({ queryKey: handwritingKeys.glyphs(profileId) });
      void qc.invalidateQueries({ queryKey: handwritingKeys.profiles });
    },
  });
}

export function useUpdateGlyphMutation(profileId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      glyphId,
      character,
      is_verified,
    }: {
      glyphId: string;
      character: string;
      is_verified: boolean;
    }) => handwritingService.updateGlyph(glyphId, { character, is_verified }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: handwritingKeys.glyphs(profileId) });
    },
  });
}

export function useGenerateFontMutation(profileId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => handwritingService.generateFont(profileId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: handwritingKeys.profile(profileId) });
      void qc.invalidateQueries({ queryKey: handwritingKeys.versions(profileId) });
      void qc.invalidateQueries({ queryKey: handwritingKeys.profiles });
    },
  });
}

export function useRenderNotesMutation(documentId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (config: HandwritingRenderConfig) =>
      handwritingService.renderNotes(documentId, config),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: handwritingKeys.renders(documentId) });
    },
  });
}
