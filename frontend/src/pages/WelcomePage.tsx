import { useState } from 'react';
import {
  ArrowRight,
  BookOpen,
  Cpu,
  FileDown,
  FileText,
  Globe,
  PenTool,
  PlaySquare,
  Sparkles,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { BrandLogo } from '@/components/common/BrandLogo';
import { ThemeToggle } from '@/components/common/ThemeToggle';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent } from '@/components/ui/Card';
import { useInitializeDemoMutation, useStartDemoSessionMutation } from '@/hooks/useDemo';
import { ApiClientError } from '@/services/apiClient';
import { useAuthStore } from '@/stores/authStore';

const CAPABILITIES = [
  {
    icon: PlaySquare,
    title: 'YouTube lecture and playlist workflows',
    detail: 'Organize single lectures or full multi-video courses in sequence.',
  },
  {
    icon: FileText,
    title: 'Transcript processing',
    detail: 'Parse timestamped SRT/VTT captions or local authorized transcripts.',
  },
  {
    icon: Cpu,
    title: 'AI-powered lecture understanding',
    detail: 'Structured concepts, definitions, equations, comparisons, and timestamps.',
  },
  {
    icon: BookOpen,
    title: 'Topic-wise notes generation',
    detail: 'Professor-style, detailed, beginner, exam, and revision note modes.',
  },
  {
    icon: PenTool,
    title: 'Personalized handwriting',
    detail: 'Ready-made styles or custom TTF fonts synthesized from your handwriting.',
  },
  {
    icon: FileDown,
    title: 'Professional PDF exports',
    detail: 'Export PDF, Handwritten PDF, HTML, Markdown, TXT, PNG, and SVG.',
  },
  {
    icon: Globe,
    title: 'Multilingual support',
    detail: 'Study comfortably across English, Hindi (Devanagari), and Hinglish.',
  },
];

export function WelcomePage() {
  const navigate = useNavigate();
  const token = useAuthStore((state) => state.token);
  const startGuestDemo = useStartDemoSessionMutation();
  const initUserDemo = useInitializeDemoMutation();
  const [demoError, setDemoError] = useState<string | null>(null);

  const isLoadingDemo = startGuestDemo.isPending || initUserDemo.isPending;

  const handleGetStarted = () => {
    if (token) {
      navigate('/onboarding');
    } else {
      navigate('/register?next=onboarding');
    }
  };

  const handleExploreDemo = async () => {
    setDemoError(null);
    try {
      if (token) {
        const res = await initUserDemo.mutateAsync();
        if (res.project?.id) {
          navigate(`/projects/${res.project.id}`);
          return;
        }
        navigate('/dashboard');
      } else {
        const session = await startGuestDemo.mutateAsync();
        if (session.demo.project?.id) {
          navigate(`/projects/${session.demo.project.id}`);
          return;
        }
        navigate('/dashboard');
      }
    } catch (err) {
      setDemoError(
        err instanceof ApiClientError ? err.message : 'Unable to start offline demo workspace.',
      );
    }
  };

  const handleStartWalkthrough = async () => {
    setDemoError(null);
    try {
      if (token) {
        await initUserDemo.mutateAsync();
      } else {
        await startGuestDemo.mutateAsync();
      }
      navigate('/demo?start=1');
    } catch (err) {
      setDemoError(
        err instanceof ApiClientError ? err.message : 'Unable to start interactive walkthrough.',
      );
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <header className="border-b border-slate-200/80 bg-white/90 px-4 py-3 backdrop-blur sm:px-8 dark:border-slate-800 dark:bg-slate-950/90">
        <div className="mx-auto flex max-w-5xl items-center justify-between">
          <BrandLogo />
          <div className="flex items-center gap-2">
            <ThemeToggle />
            {token ? (
              <Button variant="ghost" size="sm" onClick={() => navigate('/dashboard')}>
                Dashboard
              </Button>
            ) : (
              <Button variant="ghost" size="sm" onClick={() => navigate('/login')}>
                Sign In
              </Button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-12 sm:px-8 sm:py-16">
        <div className="mx-auto max-w-3xl text-center">
          <Badge variant="indigo" className="mb-4">
            <Sparkles className="mr-1 inline h-3.5 w-3.5" aria-hidden="true" />
            Offline Ready &bull; Zero External Cost
          </Badge>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-5xl dark:text-white">
            Welcome to TakeNotes
          </h1>
          <p className="mt-4 text-base leading-relaxed text-slate-600 sm:text-lg dark:text-slate-300">
            Turn Every Lecture Into Better Notes &mdash; transform lectures into structured study
            notes, personalized handwritten notes and beautiful documents.
          </p>

          {demoError && (
            <Alert variant="error" className="mx-auto mt-6 max-w-xl text-left">
              {demoError}
            </Alert>
          )}

          <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
            <Button size="lg" className="w-full sm:w-auto" onClick={handleGetStarted}>
              Get Started
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Button>
            <Button
              variant="secondary"
              size="lg"
              className="w-full sm:w-auto"
              isLoading={isLoadingDemo}
              onClick={() => void handleStartWalkthrough()}
            >
              Start Interactive Walkthrough
            </Button>
            <Button
              variant="ghost"
              size="lg"
              className="w-full sm:w-auto"
              isLoading={isLoadingDemo}
              onClick={() => void handleExploreDemo()}
            >
              Explore Demo
            </Button>
          </div>
          <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">
            No API key required &mdash; Explore Demo loads a deterministic local Linear Algebra
            course immediately.
          </p>
        </div>

        <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {CAPABILITIES.map((cap) => {
            const Icon = cap.icon;
            return (
              <Card key={cap.title}>
                <CardContent className="pt-5">
                  <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600 dark:bg-indigo-950/60 dark:text-indigo-400">
                    <Icon className="h-5 w-5" aria-hidden="true" />
                  </div>
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                    {cap.title}
                  </h2>
                  <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                    {cap.detail}
                  </p>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </main>
    </div>
  );
}
