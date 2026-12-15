import { useEffect, useState } from 'react';
import { zodResolver } from '@hookform/resolvers/zod';
import { Check, Moon, PlaySquare, RotateCcw, Sparkles, Sun } from 'lucide-react';
import { useForm } from 'react-hook-form';
import { Link, useNavigate } from 'react-router-dom';
import { z } from 'zod';
import { AppShell } from '@/components/layout/AppShell';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Input } from '@/components/ui/Input';
import { AIProviderManagerCard } from '@/features/settings/AIProviderManagerCard';
import { BackupRecoveryCard } from '@/features/settings/BackupRecoveryCard';
import { useOnboardingQuery, useUpdateProfileMutation } from '@/hooks/useAuth';
import {
  useDemoWorkspaceQuery,
  useInitializeDemoMutation,
  useResetDemoMutation,
} from '@/hooks/useDemo';
import { ApiClientError } from '@/services/apiClient';
import { useAuthStore } from '@/stores/authStore';
import { useThemeStore } from '@/stores/themeStore';
import type { PreferredLanguage } from '@/types/api';

const profileSchema = z.object({
  name: z.string().trim().min(2, 'Name must be at least 2 characters.').max(120),
  preferred_language: z.enum(['en', 'hi', 'hinglish']),
});

type ProfileFormValues = z.infer<typeof profileSchema>;

export function SettingsPage() {
  const navigate = useNavigate();
  const user = useAuthStore((state) => state.user);
  const theme = useThemeStore((state) => state.theme);
  const setTheme = useThemeStore((state) => state.setTheme);
  const [confirmReset, setConfirmReset] = useState(false);
  const [demoMessage, setDemoMessage] = useState<string | null>(null);

  const updateProfile = useUpdateProfileMutation();
  const onboardingQuery = useOnboardingQuery();
  const demoQuery = useDemoWorkspaceQuery();
  const initDemo = useInitializeDemoMutation();
  const resetDemo = useResetDemoMutation();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<ProfileFormValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      name: user?.name ?? '',
      preferred_language: (user?.preferred_language as PreferredLanguage) ?? 'en',
    },
  });

  useEffect(() => {
    if (user?.name) {
      reset({
        name: user.name,
        preferred_language: (user.preferred_language as PreferredLanguage) ?? 'en',
      });
    }
  }, [user?.name, user?.preferred_language, reset]);

  const onSaveProfile = async (values: ProfileFormValues) => {
    await updateProfile.mutateAsync({
      name: values.name,
      preferred_language: values.preferred_language,
    });
  };

  const handleOpenDemo = async () => {
    setDemoMessage(null);
    const res = await initDemo.mutateAsync();
    if (res.project?.id) {
      navigate(`/projects/${res.project.id}`);
    }
  };

  const handleConfirmResetDemo = async () => {
    await resetDemo.mutateAsync();
    setConfirmReset(false);
    setDemoMessage('Offline demo workspace reset cleanly. Real user projects untouched.');
  };

  const profileError =
    updateProfile.error instanceof ApiClientError
      ? updateProfile.error.message
      : updateProfile.error
        ? 'Failed to update profile.'
        : null;

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl space-y-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Settings
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Manage your profile, theme appearance, and view server AI provider status.
          </p>
        </div>

        {/* Profile Settings */}
        <Card>
          <CardHeader>
            <CardTitle>Profile Settings</CardTitle>
            <CardDescription>Update your account display name.</CardDescription>
          </CardHeader>
          <CardContent>
            {profileError && (
              <Alert variant="error" className="mb-4">
                {profileError}
              </Alert>
            )}
            {updateProfile.isSuccess && (
              <Alert variant="success" className="mb-4">
                Profile updated successfully.
              </Alert>
            )}

            <form onSubmit={handleSubmit(onSaveProfile)} className="space-y-4" noValidate>
              <Input label="Full Name" error={errors.name?.message} {...register('name')} />

              <Input
                label="Email Address"
                value={user?.email ?? ''}
                disabled
                helperText="Email changes are not supported in local accounts."
              />

              <div>
                <label
                  htmlFor="preferred_language"
                  className="mb-1.5 block text-sm font-medium text-slate-700 dark:text-slate-200"
                >
                  Preferred Study Language
                </label>
                <select
                  id="preferred_language"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                  {...register('preferred_language')}
                >
                  <option value="en">English (en)</option>
                  <option value="hi">Hindi Devanagari (hi)</option>
                  <option value="hinglish">Hinglish (hinglish)</option>
                </select>
              </div>

              <Button type="submit" isLoading={updateProfile.isPending}>
                Save Profile
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Appearance Preferences */}
        <Card>
          <CardHeader>
            <CardTitle>Appearance</CardTitle>
            <CardDescription>Choose between light and dark workspace themes.</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid gap-3 sm:grid-cols-2">
              <button
                type="button"
                onClick={() => setTheme('light')}
                className={`flex items-center justify-between rounded-lg border px-4 py-3 text-left transition-colors ${
                  theme === 'light'
                    ? 'border-indigo-600 bg-indigo-50/70 text-indigo-900 dark:border-indigo-400 dark:bg-indigo-950/40 dark:text-indigo-200'
                    : 'border-slate-200 hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800/60'
                }`}
              >
                <div className="flex items-center gap-3">
                  <Sun className="h-4 w-4 text-amber-500" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-medium">Light Mode</p>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      Clean neutral paper aesthetic
                    </p>
                  </div>
                </div>
                {theme === 'light' && <Check className="h-4 w-4 text-indigo-600" />}
              </button>

              <button
                type="button"
                onClick={() => setTheme('dark')}
                className={`flex items-center justify-between rounded-lg border px-4 py-3 text-left transition-colors ${
                  theme === 'dark'
                    ? 'border-indigo-600 bg-indigo-50/70 text-indigo-900 dark:border-indigo-400 dark:bg-indigo-950/40 dark:text-indigo-200'
                    : 'border-slate-200 hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800/60'
                }`}
              >
                <div className="flex items-center gap-3">
                  <Moon className="h-4 w-4 text-indigo-400" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-medium">Dark Mode</p>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      Low-glare dark slate palette
                    </p>
                  </div>
                </div>
                {theme === 'dark' && <Check className="h-4 w-4 text-indigo-400" />}
              </button>
            </div>
          </CardContent>
        </Card>

        {/* Onboarding & Offline Demo Management */}
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Onboarding &amp; Offline Demo</CardTitle>
                <CardDescription>
                  Revisit first-time setup or manage your isolated Linear Algebra demo workspace.
                </CardDescription>
              </div>
              <Badge variant="indigo">
                Setup:{' '}
                {(onboardingQuery.data?.status ?? user?.onboarding_status ?? 'not_started')
                  .replace(/_/g, ' ')
                  .replace(/\b\w/g, (c) => c.toUpperCase())}
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {demoMessage && <Alert variant="success">{demoMessage}</Alert>}
            <div className="flex flex-wrap gap-2.5">
              <Link to="/onboarding">
                <Button size="sm" leftIcon={<Sparkles className="h-4 w-4" />}>
                  Open Setup Wizard
                </Button>
              </Link>
              <Link to="/welcome">
                <Button size="sm" variant="secondary">
                  View Welcome Screen
                </Button>
              </Link>
              <Button
                size="sm"
                variant="secondary"
                leftIcon={<PlaySquare className="h-4 w-4" />}
                isLoading={initDemo.isPending}
                onClick={() => void handleOpenDemo()}
              >
                {demoQuery.data?.initialized ? 'Open Demo Project' : 'Explore Demo'}
              </Button>
              {demoQuery.data?.initialized && !confirmReset && (
                <Button
                  size="sm"
                  variant="ghost"
                  leftIcon={<RotateCcw className="h-4 w-4" />}
                  onClick={() => setConfirmReset(true)}
                >
                  Reset Demo
                </Button>
              )}
              {demoQuery.data?.initialized && confirmReset && (
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="danger"
                    isLoading={resetDemo.isPending}
                    onClick={() => void handleConfirmResetDemo()}
                  >
                    Confirm Reset Demo
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setConfirmReset(false)}>
                    Cancel
                  </Button>
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        {/* AI Provider Configuration & macOS Keychain Manager */}
        <AIProviderManagerCard />

        {/* Local Backup & Recovery */}
        <BackupRecoveryCard />
      </div>
    </AppShell>
  );
}
