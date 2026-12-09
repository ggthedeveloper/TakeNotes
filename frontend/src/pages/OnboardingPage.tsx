import { useEffect, useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Cpu,
  Globe,
  PlaySquare,
  Settings,
  Sparkles,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { AppShell } from '@/components/layout/AppShell';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import { useOnboardingQuery, useUpdateOnboardingMutation } from '@/hooks/useAuth';
import { useInitializeDemoMutation } from '@/hooks/useDemo';
import { useProvidersQuery } from '@/hooks/useSystem';
import { ApiClientError } from '@/services/apiClient';
import type { PreferredLanguage } from '@/types/api';

const STEP_LABELS = ['Introduction', 'AI Provider', 'Language', 'Complete'];

const LANGUAGE_CHOICES: {
  id: PreferredLanguage;
  name: string;
  description: string;
}[] = [
  {
    id: 'en',
    name: 'English',
    description: 'Academic English terminology, formulas, and structured explanations.',
  },
  {
    id: 'hi',
    name: 'Hindi (हिंदी)',
    description: 'Devanagari notes with shaped PDF and handwritten glyph support.',
  },
  {
    id: 'hinglish',
    name: 'Hinglish',
    description: 'Conversational bilingual technical explanations mixing English terms and Hindi.',
  },
];

export function OnboardingPage() {
  const navigate = useNavigate();
  const onboardingQuery = useOnboardingQuery();
  const updateOnboarding = useUpdateOnboardingMutation();
  const providersQuery = useProvidersQuery();
  const initDemo = useInitializeDemoMutation();

  const [step, setStep] = useState(1);
  const [selectedLanguage, setSelectedLanguage] = useState<PreferredLanguage>('en');
  const [hydrated, setHydrated] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!hydrated && onboardingQuery.data) {
      const savedStep = onboardingQuery.data.current_step;
      if (savedStep >= 2 && savedStep <= 3 && onboardingQuery.data.status !== 'completed') {
        setStep(savedStep);
      } else {
        setStep(1);
      }
      setSelectedLanguage(onboardingQuery.data.preferred_language || 'en');
      setHydrated(true);
    }
  }, [hydrated, onboardingQuery.data]);

  const handleSaveStep = async (nextStep: number) => {
    setErrorMsg(null);
    try {
      await updateOnboarding.mutateAsync({
        status: nextStep >= 4 ? 'completed' : 'in_progress',
        current_step: nextStep,
        preferred_language: selectedLanguage,
      });
      setStep(nextStep);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : 'Unable to save setup progress.');
    }
  };

  const handleSkipForNow = async () => {
    setErrorMsg(null);
    try {
      await updateOnboarding.mutateAsync({
        status: 'skipped',
        current_step: step,
        preferred_language: selectedLanguage,
      });
      navigate('/dashboard');
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : 'Unable to skip onboarding.');
    }
  };

  const handleExploreDemo = async () => {
    setErrorMsg(null);
    try {
      await updateOnboarding.mutateAsync({
        status: 'completed',
        current_step: 4,
        preferred_language: selectedLanguage,
      });
      const res = await initDemo.mutateAsync();
      if (res.project?.id) {
        navigate(`/projects/${res.project.id}`);
        return;
      }
      navigate('/dashboard');
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : 'Could not open demo project.');
    }
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl space-y-6">
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
                First-Time Setup
              </h1>
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
                Configure your workspace preferences or explore offline demo capabilities without an
                API key.
              </p>
            </div>
            <Badge variant="indigo">
              Step {step} of {STEP_LABELS.length}
            </Badge>
          </div>

          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {STEP_LABELS.map((label, idx) => {
              const stepNum = idx + 1;
              const isActive = stepNum === step;
              const isDone = stepNum < step || step === 4;
              return (
                <div
                  key={label}
                  className={`rounded-lg border px-3 py-2 text-xs font-medium ${
                    isActive
                      ? 'border-indigo-600 bg-indigo-50 text-indigo-800 dark:border-indigo-400 dark:bg-indigo-950/50 dark:text-indigo-200'
                      : isDone
                        ? 'border-emerald-300 bg-emerald-50/60 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-300'
                        : 'border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400'
                  }`}
                >
                  {stepNum}. {label}
                </div>
              );
            })}
          </div>
        </div>

        {errorMsg && <Alert variant="error">{errorMsg}</Alert>}

        {onboardingQuery.isLoading ? (
          <Card>
            <CardContent className="py-12">
              <Spinner label="Loading setup preferences..." />
            </CardContent>
          </Card>
        ) : (
          <Card>
            {step === 1 && (
              <>
                <CardHeader>
                  <div className="flex items-center gap-2 text-indigo-600 dark:text-indigo-400">
                    <Sparkles className="h-5 w-5" aria-hidden="true" />
                    <CardTitle>Welcome to Your Local Study Studio</CardTitle>
                  </div>
                  <CardDescription>
                    How TakeNotes works offline and with optional AI providers.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
                    TakeNotes helps you process lecture transcripts, explore structured
                    explanations, equations, and diagrams, synthesize personalized handwritten
                    notes, and export PDF, HTML, Markdown, PNG, or SVG study materials.
                  </p>
                  <Alert variant="info" title="Works Immediately at ₹0">
                    You do not need a paid API key to finish setup. You can explore the complete
                    offline <strong>Linear Algebra</strong> demo course or inspect local rendering
                    engines right away.
                  </Alert>
                  <div className="flex flex-wrap justify-between gap-3 pt-2">
                    <Button
                      variant="ghost"
                      onClick={() => void handleSkipForNow()}
                      isLoading={updateOnboarding.isPending}
                    >
                      Skip for Now
                    </Button>
                    <Button
                      rightIcon={<ArrowRight className="h-4 w-4" />}
                      onClick={() => void handleSaveStep(2)}
                      isLoading={updateOnboarding.isPending}
                    >
                      Continue to AI Provider Status
                    </Button>
                  </div>
                </CardContent>
              </>
            )}

            {step === 2 && (
              <>
                <CardHeader>
                  <div className="flex items-center gap-2 text-indigo-600 dark:text-indigo-400">
                    <Cpu className="h-5 w-5" aria-hidden="true" />
                    <CardTitle>AI Provider Configuration Status</CardTitle>
                  </div>
                  <CardDescription>
                    Live external AI generation requires a configured backend provider key. Local
                    demo capabilities stay available without an API key.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  {providersQuery.isLoading && <Spinner label="Checking backend providers..." />}

                  {providersQuery.data && (
                    <>
                      {!providersQuery.data.has_live_ai_provider && (
                        <Alert variant="info" title="Local Demo Mode Active">
                          You&apos;re currently using local demo capabilities. Configure an AI
                          provider to enable live AI generation.
                        </Alert>
                      )}

                      <div className="divide-y divide-slate-200 rounded-lg border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
                        {providersQuery.data.providers.map((prov) => (
                          <div
                            key={prov.name}
                            className="flex flex-col justify-between gap-2 px-4 py-3 sm:flex-row sm:items-center"
                          >
                            <div>
                              <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                                {prov.display_name}
                              </p>
                              <p className="text-xs text-slate-500 dark:text-slate-400">
                                API key:{' '}
                                {prov.requires_api_key
                                  ? prov.has_api_key
                                    ? 'Configured on server (hidden)'
                                    : `Missing (${prov.env_var_name})`
                                  : 'Not required'}
                              </p>
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              <Badge variant={prov.is_configured ? 'emerald' : 'amber'}>
                                {prov.is_configured ? 'Configured' : 'Key Missing'}
                              </Badge>
                              <Badge variant={prov.connection_tested ? 'indigo' : 'neutral'}>
                                {prov.connection_tested ? 'Connection Tested' : 'Not Tested'}
                              </Badge>
                            </div>
                          </div>
                        ))}
                      </div>
                    </>
                  )}

                  <div className="flex flex-wrap justify-between gap-3 pt-2">
                    <div className="flex gap-2">
                      <Button
                        variant="secondary"
                        leftIcon={<ArrowLeft className="h-4 w-4" />}
                        onClick={() => setStep(1)}
                      >
                        Back
                      </Button>
                      <Button
                        variant="ghost"
                        onClick={() => void handleSkipForNow()}
                        isLoading={updateOnboarding.isPending}
                      >
                        Skip for Now
                      </Button>
                    </div>
                    <Button
                      rightIcon={<ArrowRight className="h-4 w-4" />}
                      onClick={() => void handleSaveStep(3)}
                      isLoading={updateOnboarding.isPending}
                    >
                      Continue to Language
                    </Button>
                  </div>
                </CardContent>
              </>
            )}

            {step === 3 && (
              <>
                <CardHeader>
                  <div className="flex items-center gap-2 text-indigo-600 dark:text-indigo-400">
                    <Globe className="h-5 w-5" aria-hidden="true" />
                    <CardTitle>Language Preferences</CardTitle>
                  </div>
                  <CardDescription>
                    Choose your default study language for notes, demo previews, and exports.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid gap-3">
                    {LANGUAGE_CHOICES.map((lang) => {
                      const active = selectedLanguage === lang.id;
                      return (
                        <button
                          key={lang.id}
                          type="button"
                          onClick={() => setSelectedLanguage(lang.id)}
                          className={`rounded-xl border px-4 py-3 text-left transition ${
                            active
                              ? 'border-indigo-600 bg-indigo-50/70 dark:border-indigo-400 dark:bg-indigo-950/40'
                              : 'border-slate-200 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-900'
                          }`}
                        >
                          <div className="flex items-center justify-between">
                            <span className="text-sm font-semibold text-slate-900 dark:text-white">
                              {lang.name}
                            </span>
                            {active && <Badge variant="indigo">Selected</Badge>}
                          </div>
                          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                            {lang.description}
                          </p>
                        </button>
                      );
                    })}
                  </div>

                  <div className="flex flex-wrap justify-between gap-3 pt-2">
                    <div className="flex gap-2">
                      <Button
                        variant="secondary"
                        leftIcon={<ArrowLeft className="h-4 w-4" />}
                        onClick={() => setStep(2)}
                      >
                        Back
                      </Button>
                      <Button
                        variant="ghost"
                        onClick={() => void handleSkipForNow()}
                        isLoading={updateOnboarding.isPending}
                      >
                        Skip for Now
                      </Button>
                    </div>
                    <Button
                      rightIcon={<CheckCircle2 className="h-4 w-4" />}
                      onClick={() => void handleSaveStep(4)}
                      isLoading={updateOnboarding.isPending}
                    >
                      Complete Setup
                    </Button>
                  </div>
                </CardContent>
              </>
            )}

            {step === 4 && (
              <>
                <CardHeader>
                  <div className="flex items-center gap-2 text-emerald-600 dark:text-emerald-400">
                    <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
                    <CardTitle>Setup Complete</CardTitle>
                  </div>
                  <CardDescription>
                    Your preferences ({selectedLanguage.toUpperCase()}) have been saved. You can
                    reopen this wizard anytime from Settings.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="flex flex-wrap gap-3">
                    <Button onClick={() => navigate('/dashboard')}>Open Dashboard</Button>
                    <Button
                      variant="secondary"
                      leftIcon={<PlaySquare className="h-4 w-4" />}
                      isLoading={initDemo.isPending}
                      onClick={() => void handleExploreDemo()}
                    >
                      Explore Demo Project
                    </Button>
                    <Button
                      variant="ghost"
                      leftIcon={<Settings className="h-4 w-4" />}
                      onClick={() => navigate('/settings')}
                    >
                      Configure AI Later
                    </Button>
                  </div>
                </CardContent>
              </>
            )}
          </Card>
        )}
      </div>
    </AppShell>
  );
}
