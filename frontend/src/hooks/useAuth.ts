import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { authService } from '@/services/authService';
import { useAuthStore } from '@/stores/authStore';
import type {
  LoginPayload,
  OnboardingUpdatePayload,
  RegisterPayload,
  UpdateProfilePayload,
} from '@/types/api';

export const authKeys = {
  me: ['auth', 'me'] as const,
  onboarding: ['auth', 'onboarding'] as const,
};

export function useCurrentUser() {
  const token = useAuthStore((state) => state.token);
  const setUser = useAuthStore((state) => state.setUser);

  return useQuery({
    queryKey: authKeys.me,
    queryFn: async () => {
      const user = await authService.getMe();
      setUser(user);
      return user;
    },
    enabled: Boolean(token),
    staleTime: 60_000,
    retry: false,
  });
}

export function useOnboardingQuery() {
  const token = useAuthStore((state) => state.token);
  return useQuery({
    queryKey: authKeys.onboarding,
    queryFn: () => authService.getOnboarding(),
    enabled: Boolean(token),
    staleTime: 30_000,
  });
}

export function useUpdateOnboardingMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: OnboardingUpdatePayload) => authService.updateOnboarding(payload),
    onSuccess: async (state) => {
      queryClient.setQueryData(authKeys.onboarding, state);
      await queryClient.invalidateQueries({ queryKey: authKeys.me });
    },
  });
}

export function useLoginMutation() {
  const setSession = useAuthStore((state) => state.setSession);
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: LoginPayload) => authService.login(payload),
    onSuccess: (data) => {
      setSession(data.access_token, data.user);
      queryClient.setQueryData(authKeys.me, data.user);
    },
  });
}

export function useRegisterMutation() {
  const setSession = useAuthStore((state) => state.setSession);
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: RegisterPayload) => authService.register(payload),
    onSuccess: (data) => {
      setSession(data.access_token, data.user);
      queryClient.setQueryData(authKeys.me, data.user);
    },
  });
}

export function useUpdateProfileMutation() {
  const setUser = useAuthStore((state) => state.setUser);
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: UpdateProfilePayload) => authService.updateMe(payload),
    onSuccess: (user) => {
      setUser(user);
      queryClient.setQueryData(authKeys.me, user);
    },
  });
}
