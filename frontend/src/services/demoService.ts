import { apiRequest } from '@/services/apiClient';
import type { DemoSessionResponse, DemoWorkspaceResponse } from '@/types/api';

export const demoService = {
  startGuestSession(): Promise<DemoSessionResponse> {
    return apiRequest<DemoSessionResponse>('/demo/session', {
      method: 'POST',
      skipAuth: true,
    });
  },

  getStatus(): Promise<DemoWorkspaceResponse> {
    return apiRequest<DemoWorkspaceResponse>('/demo');
  },

  initialize(): Promise<DemoWorkspaceResponse> {
    return apiRequest<DemoWorkspaceResponse>('/demo/initialize', {
      method: 'POST',
    });
  },

  reset(): Promise<DemoWorkspaceResponse> {
    return apiRequest<DemoWorkspaceResponse>('/demo/reset', {
      method: 'POST',
    });
  },
};
