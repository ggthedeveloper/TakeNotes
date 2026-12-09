import { apiRequest } from '@/services/apiClient';
import type {
  AuthResponse,
  LoginPayload,
  OnboardingState,
  OnboardingUpdatePayload,
  RegisterPayload,
  UpdateProfilePayload,
  User,
} from '@/types/api';

export const authService = {
  register(payload: RegisterPayload): Promise<AuthResponse> {
    return apiRequest<AuthResponse>('/auth/register', {
      method: 'POST',
      body: payload,
      skipAuth: true,
    });
  },

  login(payload: LoginPayload): Promise<AuthResponse> {
    return apiRequest<AuthResponse>('/auth/login', {
      method: 'POST',
      body: payload,
      skipAuth: true,
    });
  },

  getMe(): Promise<User> {
    return apiRequest<User>('/auth/me');
  },

  updateMe(payload: UpdateProfilePayload): Promise<User> {
    return apiRequest<User>('/auth/me', {
      method: 'PATCH',
      body: payload,
    });
  },

  getOnboarding(): Promise<OnboardingState> {
    return apiRequest<OnboardingState>('/auth/onboarding');
  },

  updateOnboarding(payload: OnboardingUpdatePayload): Promise<OnboardingState> {
    return apiRequest<OnboardingState>('/auth/onboarding', {
      method: 'PUT',
      body: payload,
    });
  },
};
