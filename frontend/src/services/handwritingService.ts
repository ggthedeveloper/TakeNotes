import { API_BASE_URL, apiRequest, ApiClientError } from '@/services/apiClient';
import { useAuthStore } from '@/stores/authStore';
import type {
  GenerateFontStartResponse,
  HandwritingGlyph,
  HandwritingJob,
  HandwritingLanguage,
  HandwritingProfile,
  HandwritingProfileVersion,
  HandwritingRenderConfig,
  HandwrittenRender,
  HandwrittenRenderStartResponse,
  PaginatedResponse,
  ProfilePreviewResponse,
  ReadyMadeFont,
  SampleUploadResponse,
} from '@/types/api';

export async function fetchAuthenticatedBlob(path: string): Promise<Blob> {
  const token = useAuthStore.getState().token;
  const normalized = path.startsWith('/api/v1') ? path.replace('/api/v1', '') : path;
  const response = await fetch(`${API_BASE_URL}${normalized}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) {
    throw new ApiClientError('Failed to fetch binary handwriting asset.', response.status);
  }
  return response.blob();
}

export const handwritingService = {
  listFonts(): Promise<ReadyMadeFont[]> {
    return apiRequest<ReadyMadeFont[]>('/handwriting/fonts');
  },

  createProfile(payload: {
    profile_name: string;
    language: HandwritingLanguage;
  }): Promise<HandwritingProfile> {
    return apiRequest<HandwritingProfile>('/handwriting/profiles', {
      method: 'POST',
      body: payload,
    });
  },

  listProfiles(): Promise<PaginatedResponse<HandwritingProfile>> {
    return apiRequest<PaginatedResponse<HandwritingProfile>>('/handwriting/profiles');
  },

  getProfile(profileId: string): Promise<HandwritingProfile> {
    return apiRequest<HandwritingProfile>(`/handwriting/profiles/${profileId}`);
  },

  updateProfile(
    profileId: string,
    payload: { profile_name?: string; is_approved?: boolean },
  ): Promise<HandwritingProfile> {
    return apiRequest<HandwritingProfile>(`/handwriting/profiles/${profileId}`, {
      method: 'PATCH',
      body: payload,
    });
  },

  deleteProfile(profileId: string): Promise<void> {
    return apiRequest<void>(`/handwriting/profiles/${profileId}`, {
      method: 'DELETE',
    });
  },

  uploadSamples(profileId: string, files: File[]): Promise<SampleUploadResponse> {
    const formData = new FormData();
    for (const file of files) {
      formData.append('files', file);
    }
    return apiRequest<SampleUploadResponse>(`/handwriting/profiles/${profileId}/samples`, {
      method: 'POST',
      body: formData,
    });
  },

  listGlyphs(profileId: string): Promise<HandwritingGlyph[]> {
    return apiRequest<HandwritingGlyph[]>(`/handwriting/profiles/${profileId}/glyphs`);
  },

  updateGlyph(
    glyphId: string,
    payload: { character: string; is_verified: boolean },
  ): Promise<HandwritingGlyph> {
    return apiRequest<HandwritingGlyph>(`/handwriting/glyphs/${glyphId}`, {
      method: 'PATCH',
      body: payload,
    });
  },

  generateFont(profileId: string): Promise<GenerateFontStartResponse> {
    return apiRequest<GenerateFontStartResponse>(
      `/handwriting/profiles/${profileId}/generate-font`,
      { method: 'POST' },
    );
  },

  previewProfile(profileId: string, sampleText?: string): Promise<ProfilePreviewResponse> {
    return apiRequest<ProfilePreviewResponse>(`/handwriting/profiles/${profileId}/preview`, {
      method: 'POST',
      body: { sample_text: sampleText ?? null },
    });
  },

  listProfileVersions(profileId: string): Promise<HandwritingProfileVersion[]> {
    return apiRequest<HandwritingProfileVersion[]>(`/handwriting/profiles/${profileId}/versions`);
  },

  renderNotes(
    documentId: string,
    config: HandwritingRenderConfig,
  ): Promise<HandwrittenRenderStartResponse> {
    return apiRequest<HandwrittenRenderStartResponse>(`/handwriting/notes/${documentId}/render`, {
      method: 'POST',
      body: { config },
    });
  },

  listDocumentRenders(documentId: string): Promise<HandwrittenRender[]> {
    return apiRequest<HandwrittenRender[]>(`/handwriting/notes/${documentId}/renders`);
  },

  getRender(renderId: string): Promise<HandwrittenRender> {
    return apiRequest<HandwrittenRender>(`/handwriting/renders/${renderId}`);
  },

  getJob(jobId: string): Promise<HandwritingJob> {
    return apiRequest<HandwritingJob>(`/handwriting/jobs/${jobId}`);
  },
};
