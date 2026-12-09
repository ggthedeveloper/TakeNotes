import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { systemService } from '@/services/systemService';
import { useAuthStore } from '@/stores/authStore';
import type { ProviderConfigurePayload } from '@/types/api';

export const systemKeys = {
  providers: ['system', 'providers'] as const,
  myProviders: ['system', 'myProviders'] as const,
  health: ['system', 'health'] as const,
};

export function useProvidersQuery() {
  return useQuery({
    queryKey: systemKeys.providers,
    queryFn: () => systemService.getProviders(),
    staleTime: 60_000,
  });
}

export function useMyProvidersQuery() {
  const token = useAuthStore((state) => state.token);
  return useQuery({
    queryKey: systemKeys.myProviders,
    queryFn: () => systemService.getMyProviders(),
    enabled: Boolean(token),
    staleTime: 30_000,
  });
}

export function useConfigureProviderMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      providerName,
      payload,
    }: {
      providerName: string;
      payload: ProviderConfigurePayload;
    }) => systemService.configureProvider(providerName, payload),
    onSuccess: (data) => {
      queryClient.setQueryData(systemKeys.myProviders, data);
      void queryClient.invalidateQueries({ queryKey: systemKeys.providers });
    },
  });
}

export function useUpdateProviderModelMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      providerName,
      selectedModel,
    }: {
      providerName: string;
      selectedModel: string;
    }) => systemService.updateProviderModel(providerName, selectedModel),
    onSuccess: (data) => {
      queryClient.setQueryData(systemKeys.myProviders, data);
    },
  });
}

export function useDeleteProviderCredentialMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (providerName: string) => systemService.deleteProviderCredential(providerName),
    onSuccess: (data) => {
      queryClient.setQueryData(systemKeys.myProviders, data);
      void queryClient.invalidateQueries({ queryKey: systemKeys.providers });
    },
  });
}

export function useSelectActiveProviderMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      providerName,
      selectedModel,
    }: {
      providerName: string;
      selectedModel?: string;
    }) => systemService.selectActiveProvider(providerName, selectedModel),
    onSuccess: (data) => {
      queryClient.setQueryData(systemKeys.myProviders, data);
      void queryClient.invalidateQueries({ queryKey: systemKeys.providers });
    },
  });
}

export function useTestProviderMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      providerName,
      confirmExternalRequest,
      model,
    }: {
      providerName: string;
      confirmExternalRequest: boolean;
      model?: string;
    }) => systemService.testProviderConnection(providerName, confirmExternalRequest, model),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: systemKeys.myProviders });
    },
  });
}

export function useHealthQuery() {
  return useQuery({
    queryKey: systemKeys.health,
    queryFn: () => systemService.getHealth(),
    staleTime: 30_000,
  });
}
