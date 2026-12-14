import { useAuthStore } from '@/stores/authStore';
import type { ApiErrorEnvelope } from '@/types/api';

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1';

export class ApiClientError extends Error {
  status: number;
  code: string;
  details?: unknown;

  constructor(message: string, status: number, code = 'api_error', details?: unknown) {
    super(message);
    this.name = 'ApiClientError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown;
  skipAuth?: boolean;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, headers: customHeaders, skipAuth = false, ...rest } = options;
  const token = useAuthStore.getState().token;

  const headers = new Headers(customHeaders);
  const isFormData = typeof FormData !== 'undefined' && body instanceof FormData;
  if (body !== undefined && !isFormData && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (!skipAuth && token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...rest,
      headers,
      body: body === undefined ? undefined : isFormData ? (body as FormData) : JSON.stringify(body),
    });
  } catch {
    throw new ApiClientError(
      'Unable to reach the server. Please verify the backend is running.',
      0,
      'network_error',
    );
  }

  if (response.status === 204) {
    await response.body?.cancel().catch(() => {});
    return undefined as T;
  }

  const contentType = response.headers.get('content-type') || '';
  const isJson = contentType.includes('application/json');
  const parsed = isJson ? ((await response.json()) as ApiErrorEnvelope | T) : null;

  if (!response.ok) {
    if (response.status === 401 && !skipAuth) {
      useAuthStore.getState().clearSession();
    }
    const errBody = parsed as ApiErrorEnvelope | null;
    const message = errBody?.error?.message || `Request failed with status ${response.status}.`;
    const code = errBody?.error?.code || 'http_error';
    throw new ApiClientError(message, response.status, code, errBody?.error?.details);
  }

  return parsed as T;
}
