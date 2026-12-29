import { useState } from 'react';
import {
  ArrowRight,
  BookOpen,
  Code2,
  Cpu,
  FileCode,
  FileText,
  Layers,
  PenTool,
  PlaySquare,
  Sparkles,
} from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { Footer } from '@/components/layout/Footer';
import { PublicNavbar } from '@/components/layout/PublicNavbar';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent } from '@/components/ui/Card';
import { useInitializeDemoMutation, useStartDemoSessionMutation } from '@/hooks/useDemo';
import { ApiClientError } from '@/services/apiClient';
import { useAuthStore } from '@/stores/authStore';

const features = [
  {
    icon: PlaySquare,
    title: 'Single Videos & Full Playlists',
    description:
      'Ingest text-based academic PDFs, multilingual .srt/.vtt/.txt transcripts, and lecture videos or playlists in one workspace.',
  },
  {
    icon: Layers,
    title: 'Ask My Library (Hybrid RAG)',
    description:
      'Search across all indexed courses with FTS5 + vector retrieval, timestamp/page citations, and evidence-gated Q&A.',
  },
  {
    icon: Cpu,
    title: 'Flashcards, Quizzes & Insights',
    description:
      'Generate source-grounded summaries, SM-2 spaced-repetition flashcards, graded quizzes, and weak-topic analytics.',
  },
  {
    icon: Sparkles,
    title: 'Provider-Independent AI Core',
    description:
      'Runs offline at zero API cost by default, with optional Gemini, OpenAI, Anthropic, OpenRouter, and Ollama adapters.',
  },
];

const steps = [
  {
    step: '01',
    title: 'Ingest Any Course Material',
    description:
      'Upload academic PDFs, paste or upload transcripts, or link a YouTube lecture or playlist inside your project workspace.',
  },
  {
    step: '02',
    title: 'Analyze, Query & Practice',
    description:
      'Generate structured notes in 6 modes, ask citation-grounded questions across your library, and review with SM-2 flashcards.',
  },
  {
    step: '03',
    title: 'Export Study & Handwritten Pages',
    description:
      'Export clean study material across Professional PDF, Handwritten PDF, Markdown, interactive HTML, PNG, TXT, or SVG.',
  },
];

const formats = [
  {
    icon: PenTool,
    title: 'Realistic Handwritten Notes',
    tag: 'Planned',
    preview:
      'Natural ink strokes, margins, and underlined theorems styled like neat notebook pages.',
  },
  {
    icon: BookOpen,
    title: 'Personalized Handwriting',
    tag: 'Planned',
    preview:
      'Synthesized notes tailored to your own handwriting profile for familiar study review.',
  },
  {
    icon: FileText,
    title: 'Professional PDF',
    tag: 'Planned',
    preview:
      'Typeset academic handouts with table of contents, callout boxes, and clear sectioning.',
  },
  {
    icon: FileCode,
    title: 'TXT & Markdown',
    tag: 'Planned',
    preview: 'Portable plain-text and Obsidian/Notion-ready Markdown with LaTeX equation blocks.',
  },
  {
    icon: Code2,
    title: 'Interactive HTML/CSS',
    tag: 'Planned',
    preview: 'Collapsible concept checks, timestamp anchors, and responsive web study guides.',
  },
  {
    icon: Layers,
    title: 'Diagrams & Worked Examples',
    tag: 'Planned',
    preview:
      'Clean visual explanations paired directly beside the lecture concepts they illustrate.',
  },
];

export function LandingPage() {
  const navigate = useNavigate();
  const token = useAuthStore((state) => state.token);
  const startDemoSession = useStartDemoSessionMutation();
  const initUserDemo = useInitializeDemoMutation();
  const [demoError, setDemoError] = useState<string | null>(null);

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
        const session = await startDemoSession.mutateAsync();
        if (session.demo.project?.id) {
          navigate(`/projects/${session.demo.project.id}`);
          return;
        }
        navigate('/dashboard');
      }
    } catch (err) {
      setDemoError(err instanceof ApiClientError ? err.message : 'Could not open offline demo.');
    }
  };

  return (
    <div className="min-h-screen bg-[#F7F4EC] text-slate-900 dark:bg-[#11100D] dark:text-slate-100">
      <PublicNavbar />

      {/* Hero Section */}
      <section className="tn-paper-grid relative overflow-hidden border-b border-slate-200/80 py-16 sm:py-24 dark:border-slate-800">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-80 bg-[radial-gradient(ellipse_at_top,rgba(15,92,70,0.09),transparent_65%)] dark:bg-[radial-gradient(ellipse_at_top,rgba(46,196,146,0.12),transparent_65%)]"
        />
        <div className="relative mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-3xl text-center">
            <Badge variant="indigo" className="mb-5">
              Local-First Academic Workspace &bull; Hybrid RAG &amp; Study Studio
            </Badge>
            <h1 className="font-display text-4xl font-normal leading-[1.08] tracking-tight text-slate-900 sm:text-5xl lg:text-6xl dark:text-white">
              Turn Lectures, PDFs &amp; Transcripts into{' '}
              <span className="italic text-indigo-600 dark:text-indigo-400">
                Searchable Knowledge &amp; Study Notes
              </span>
            </h1>
            <p className="mx-auto mt-6 max-w-2xl text-base leading-relaxed text-slate-600 sm:text-lg dark:text-slate-300">
              A local-first academic workspace &mdash; transform lecture videos, academic PDFs, and
              multilingual transcripts into structured notes, citation-grounded Q&amp;A across your
              library, SM-2 flashcards, quizzes, and handwritten or typeset study exports.
            </p>
            {demoError && (
              <Alert variant="error" className="mx-auto mt-5 max-w-xl text-left">
                {demoError}
              </Alert>
            )}
            <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row sm:flex-wrap">
              <Link to="/register?next=onboarding" className="w-full sm:w-auto">
                <Button size="lg" className="w-full sm:w-auto">
                  Create Free Account
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Button>
              </Link>
              <Button
                variant="secondary"
                size="lg"
                className="w-full sm:w-auto"
                isLoading={startDemoSession.isPending || initUserDemo.isPending}
                onClick={() => void handleExploreDemo()}
              >
                Explore Demo
              </Button>
              <Link to="/welcome" className="w-full sm:w-auto">
                <Button variant="ghost" size="lg" className="w-full sm:w-auto">
                  Tour &amp; Capabilities
                </Button>
              </Link>
              <Link to="/login" className="w-full sm:w-auto">
                <Button variant="ghost" size="lg" className="w-full sm:w-auto">
                  Sign in to Workspace
                </Button>
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Feature Highlights */}
      <section id="features" className="py-16 sm:py-20">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl">

          {/* Editorial Notebook Specimen Preview */}
          <div className="mx-auto mt-12 max-w-4xl rounded-2xl border border-slate-200/90 bg-[#FFFDF9] p-5 shadow-[0_14px_40px_-16px_rgba(28,25,21,0.12)] sm:p-6 dark:border-slate-800 dark:bg-[#1A1813] dark:shadow-[0_18px_44px_-16px_rgba(0,0,0,0.5)]">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/75 pb-3 dark:border-slate-800">
              <div className="flex items-center gap-2 font-mono text-xs text-slate-600 dark:text-slate-300">
                <span className="h-2 w-2 rounded-full bg-indigo-600 dark:bg-indigo-400" />
                <span>Linear_Algebra_Lec04.mp4</span>
                <span className="text-slate-400">/</span>
                <span className="text-indigo-700 dark:text-indigo-300">04:12 – 18:45</span>
              </div>
              <div className="flex items-center gap-1.5">
                <Badge variant="emerald">Cited Passage</Badge>
                <Badge variant="violet">Handwritten PDF</Badge>
              </div>
            </div>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <div className="rounded-xl border border-slate-200/80 bg-slate-50/75 p-4 dark:border-slate-800 dark:bg-[#14120E]">
                <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Structured Concept Note
                </p>
                <p className="font-display mt-1.5 text-xl text-slate-900 dark:text-white">
                  2.1 Spectral Theorem for Symmetric Matrices
                </p>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                  Every real symmetric matrix admits orthonormal eigenvectors and strictly real
                  eigenvalues, decomposing A = Q Lambda Q^T cleanly.
                </p>
              </div>
              <div className="rounded-xl border border-indigo-200/70 bg-indigo-50/45 p-4 dark:border-indigo-900/50 dark:bg-indigo-950/25">
                <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-indigo-700 dark:text-indigo-300">
                  Worked Proof Anchor
                </p>
                <p className="mt-2 font-mono text-xs text-slate-800 dark:text-slate-200">
                  Ax = lambda * x =&gt; conj(x)^T A x in R
                </p>
                <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
                  Preserves board derivation order with KaTeX math blocks &amp; timestamp jump link.
                </p>
              </div>
            </div>
          </div>
            <h2 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl dark:text-white">
              Built for Serious Coursework
            </h2>
            <p className="mt-3 text-base text-slate-600 dark:text-slate-400">
              Instead of shallow summaries that lose nuance, TakeNotes is architected to keep every
              conceptual bridge intact.
            </p>
          </div>

          <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {features.map((feature) => {
              const Icon = feature.icon;
              return (
                <Card
                  key={feature.title}
                  className="transition-colors hover:border-indigo-300 dark:hover:border-indigo-700"
                >
                  <CardContent className="pt-6">
                    <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600 dark:bg-indigo-950/70 dark:text-indigo-400">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                      {feature.title}
                    </h3>
                    <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
                      {feature.description}
                    </p>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section
        id="how-it-works"
        className="border-y border-slate-200/80 bg-[#EFEAE0]/55 py-16 sm:py-20 dark:border-slate-800 dark:bg-[#171510]"
      >
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl">
            <h2 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl dark:text-white">
              How TakeNotes Works
            </h2>
            <p className="mt-3 text-base text-slate-600 dark:text-slate-400">
              A structured workflow from lecture source to study-ready deliverables.
            </p>
          </div>

          <div className="mt-10 grid gap-6 md:grid-cols-3">
            {steps.map((item) => (
              <Card key={item.step}>
                <CardContent className="pt-6">
                  <span className="inline-block font-mono text-xs font-semibold text-violet-600 dark:text-violet-400">
                    STEP {item.step}
                  </span>
                  <h3 className="mt-2 text-base font-semibold text-slate-900 dark:text-slate-100">
                    {item.title}
                  </h3>
                  <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
                    {item.description}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      </section>

      {/* Output Format Previews */}
      <section id="formats" className="py-16 sm:py-20">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl">
            <h2 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl dark:text-white">
              Output Formats Roadmap
            </h2>
            <p className="mt-3 text-base text-slate-600 dark:text-slate-400">
              Designed to export across the study formats students and educators rely on most.
            </p>
          </div>

          <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {formats.map((format) => {
              const Icon = format.icon;
              return (
                <Card key={format.title}>
                  <CardContent className="pt-6">
                    <div className="flex items-center justify-between">
                      <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-sky-50 text-sky-600 dark:bg-sky-950/60 dark:text-sky-400">
                        <Icon className="h-4 w-4" aria-hidden="true" />
                      </div>
                      <Badge variant="violet">{format.tag}</Badge>
                    </div>
                    <h3 className="mt-4 text-base font-semibold text-slate-900 dark:text-slate-100">
                      {format.title}
                    </h3>
                    <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
                      {format.preview}
                    </p>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </div>
      </section>

      {/* CTA Banner */}
      <section className="border-t border-slate-200/80 bg-indigo-600 py-14 text-white dark:border-slate-800 dark:bg-indigo-950">
        <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-6 px-4 sm:flex-row sm:items-center sm:px-6 lg:px-8">
          <div>
            <h2 className="font-display text-3xl font-normal tracking-tight">
              Build Your Academic Knowledge Workspace
            </h2>
            <p className="mt-1.5 text-sm text-indigo-100">
              Create your account to organize courses, query your library with Hybrid RAG, practice
              with flashcards, and export study materials.
            </p>
          </div>
          <Link to="/register">
            <Button
              size="lg"
              className="!border-transparent !bg-[#FFFDF9] !text-indigo-800 shadow-md hover:!bg-indigo-50 dark:!bg-indigo-500 dark:!text-white dark:hover:!bg-indigo-400"
            >
              Get Started Now
            </Button>
          </Link>
        </div>
      </section>

      <Footer />
    </div>
  );
}
              variant="secondary"
