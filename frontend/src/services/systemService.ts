import { apiRequest } from '@/services/apiClient';
import type {
  HealthResponse,
  ProviderConfigurePayload,
  ProvidersResponse,
  ProviderTestResponse,
} from '@/types/api';

export const systemService = {
  getHealth(): Promise<HealthResponse> {
    return apiRequest<HealthResponse>('/health', { skipAuth: true });
  },

  getProviders(): Promise<ProvidersResponse> {
    return apiRequest<ProvidersResponse>('/providers', { skipAuth: true });
  },

  getMyProviders(): Promise<ProvidersResponse> {
    return apiRequest<ProvidersResponse>('/providers/me');
  },

  configureProvider(
    providerName: string,
    payload: ProviderConfigurePayload,
  ): Promise<ProvidersResponse> {
    return apiRequest<ProvidersResponse>(`/providers/${encodeURIComponent(providerName)}`, {
      method: 'PUT',
      body: payload,
    });
  },

  updateProviderModel(providerName: string, selectedModel: string): Promise<ProvidersResponse> {
    return apiRequest<ProvidersResponse>(`/providers/${encodeURIComponent(providerName)}/model`, {
      method: 'PATCH',
      body: { selected_model: selectedModel },
    });
  },

  deleteProviderCredential(providerName: string): Promise<ProvidersResponse> {
    return apiRequest<ProvidersResponse>(
      `/providers/${encodeURIComponent(providerName)}/credential`,
      {
        method: 'DELETE',
      },
    );
  },

  selectActiveProvider(providerName: string, selectedModel?: string): Promise<ProvidersResponse> {
    return apiRequest<ProvidersResponse>('/providers/active', {
      method: 'POST',
      body: {
        provider_name: providerName,
        selected_model: selectedModel,
      },
    });
  },

  testProviderConnection(
    providerName: string,
    confirmExternalRequest: boolean,
    model?: string,
  ): Promise<ProviderTestResponse> {
    return apiRequest<ProviderTestResponse>(`/providers/${encodeURIComponent(providerName)}/test`, {
      method: 'POST',
      body: {
        confirm_external_request: confirmExternalRequest,
        model,
      },
    });
  },
};
