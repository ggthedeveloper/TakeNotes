import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { authKeys } from '@/hooks/useAuth';
import { projectKeys } from '@/hooks/useProjects';
import { demoService } from '@/services/demoService';
import { useAuthStore } from '@/stores/authStore';

export const demoKeys = {
  workspace: ['demo', 'workspace'] as const,
};

export function useDemoWorkspaceQuery() {
  const token = useAuthStore((state) => state.token);
  return useQuery({
    queryKey: demoKeys.workspace,
    queryFn: () => demoService.getStatus(),
    enabled: Boolean(token),
    staleTime: 30_000,
  });
}

export function useStartDemoSessionMutation() {
  const setSession = useAuthStore((state) => state.setSession);
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => demoService.startGuestSession(),
    onSuccess: (data) => {
      setSession(data.access_token, data.user);
      queryClient.setQueryData(authKeys.me, data.user);
      queryClient.setQueryData(demoKeys.workspace, data.demo);
    },
  });
}

export function useInitializeDemoMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => demoService.initialize(),
    onSuccess: async (data) => {
      queryClient.setQueryData(demoKeys.workspace, data);
      await queryClient.invalidateQueries({ queryKey: projectKeys.all });
      await queryClient.invalidateQueries({ queryKey: authKeys.onboarding });
    },
  });
}

export function useResetDemoMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => demoService.reset(),
    onSuccess: async (data) => {
      queryClient.setQueryData(demoKeys.workspace, data);
      await queryClient.invalidateQueries({ queryKey: projectKeys.all });
    },
  });
}
