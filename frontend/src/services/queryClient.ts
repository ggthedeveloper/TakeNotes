import { QueryClient } from '@tanstack/react-query';
import { ApiClientError } from '@/services/apiClient';

const NON_RETRYABLE_STATUS = new Set([400, 401, 403, 404, 409, 422]);

export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: (failureCount, error) => {
          if (error instanceof ApiClientError && NON_RETRYABLE_STATUS.has(error.status)) {
            return false;
          }
          return failureCount < 1;
        },
        refetchOnWindowFocus: false,
      },
    },
  });
}
