import { apiRequest } from '@/services/apiClient';
import type { PaginatedResponse, Project, ProjectCreatePayload } from '@/types/api';

export const projectService = {
  list(limit = 20, offset = 0): Promise<PaginatedResponse<Project>> {
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    });
    return apiRequest<PaginatedResponse<Project>>(`/projects?${params.toString()}`);
  },

  getById(projectId: string): Promise<Project> {
    return apiRequest<Project>(`/projects/${projectId}`);
  },

  create(payload: ProjectCreatePayload): Promise<Project> {
    return apiRequest<Project>('/projects', {
      method: 'POST',
      body: payload,
    });
  },

  remove(projectId: string): Promise<void> {
    return apiRequest<void>(`/projects/${projectId}`, {
      method: 'DELETE',
    });
  },
};
