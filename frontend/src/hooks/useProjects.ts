import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { projectService } from '@/services/projectService';
import type { ProjectCreatePayload } from '@/types/api';

export const projectKeys = {
  all: ['projects'] as const,
  list: (limit: number, offset: number) => ['projects', 'list', { limit, offset }] as const,
  detail: (id: string) => ['projects', 'detail', id] as const,
};

export function useProjectsQuery(limit = 20, offset = 0) {
  return useQuery({
    queryKey: projectKeys.list(limit, offset),
    queryFn: () => projectService.list(limit, offset),
  });
}

export function useProjectDetailQuery(projectId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: projectKeys.detail(projectId ?? ''),
    queryFn: () => projectService.getById(projectId!),
    enabled: Boolean(projectId) && enabled,
  });
}

export function useCreateProjectMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: ProjectCreatePayload) => projectService.create(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: projectKeys.all });
    },
  });
}

export function useDeleteProjectMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (projectId: string) => projectService.remove(projectId),
    onSuccess: (_data, projectId) => {
      queryClient.removeQueries({ queryKey: projectKeys.detail(projectId) });
      queryClient.invalidateQueries({ queryKey: ['projects', 'list'] });
    },
  });
}
