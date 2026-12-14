import { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Cpu,
  ExternalLink,
  FileDown,
  FolderKanban,
  FolderPlus,
  Layers,
  PenTool,
  PlayCircle,
  RotateCcw,
  SkipForward,
  Sparkles,
} from 'lucide-react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { BrandLogo } from '@/components/common/BrandLogo';
import { ThemeToggle } from '@/components/common/ThemeToggle';
import { AppShell } from '@/components/layout/AppShell';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import { PlaylistAnalysisPanel } from '@/features/analysis/PlaylistAnalysisPanel';
import { StructuredAnalysisViewer } from '@/features/analysis/StructuredAnalysisViewer';
import { DemoExportShowcase } from '@/features/demo/DemoExportShowcase';
import { DemoHandwritingShowcase } from '@/features/demo/DemoHandwritingShowcase';
import { DemoSampleLectureExplorer } from '@/features/demo/DemoSampleLectureExplorer';
import {
  WALKTHROUGH_STEPS,
  buildDefaultWalkthroughState,
  loadWalkthroughState,
  resetWalkthroughState,
  saveWalkthroughState,
  type WalkthroughState,
} from '@/features/demo/walkthroughState';
import { CreateProjectModal } from '@/features/projects/CreateProjectModal';
import { useLectureAnalysisQuery } from '@/hooks/useAnalysis';
import {
  useDemoWorkspaceQuery,
  useInitializeDemoMutation,
  useStartDemoSessionMutation,
} from '@/hooks/useDemo';
import { ApiClientError } from '@/services/apiClient';
import { useAuthStore } from '@/stores/authStore';

type ExploreTab = 'transcript' | 'understanding' | 'compare' | 'handwriting' | 'exports';

const FORMAT_MATRIX = [
  {
    name: 'Professional PDF',
    ext: '.pdf',
    note: '6 academic themes, TOC, cover, glossary & LaTeX',
  },
  { name: 'Handwritten PDF', ext: '.pdf', note: 'Ruled / grid / dotted notebook ink layout' },
  { name: 'PNG Page Images', ext: '.png / .zip', note: 'Configurable DPI page renders' },
  { name: 'Interactive HTML', ext: '.html', note: 'Self-contained offline study page' },
  { name: 'Markdown', ext: '.md', note: 'Clean portable headings & equations' },
  { name: 'Plain Text', ext: '.txt', note: 'Fast universal plaintext reference' },
  { name: 'Vector SVG', ext: '.svg / .zip', note: 'Scalable concept graphs & diagrams' },
];

export function DemoShowcasePage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const token = useAuthStore((state) => state.token);
  const user = useAuthStore((state) => state.user);
  const scopeKey = user?.id ?? 'guest';

  const demoQuery = useDemoWorkspaceQuery();
  const initDemoMutation = useInitializeDemoMutation();
  const startGuestDemoMutation = useStartDemoSessionMutation();

  const [wtState, setWtState] = useState<WalkthroughState>(() => loadWalkthroughState(scopeKey));
  const [exploreMode, setExploreMode] = useState<boolean>(false);
  const [exploreTab, setExploreTab] = useState<ExploreTab>('transcript');
  const [docScopeForAssets, setDocScopeForAssets] = useState<'lecture' | 'combined'>('lecture');
  const [launchError, setLaunchError] = useState<string | null>(null);
  const [selectedSegmentNote, setSelectedSegmentNote] = useState<string | null>(null);
  const [createRealModalOpen, setCreateRealModalOpen] = useState(false);

  const stepHeadingRef = useRef<HTMLHeadingElement | null>(null);
  const didHandleQueryStart = useRef(false);

  useEffect(() => {
    const loaded = loadWalkthroughState(scopeKey);
    setWtState(loaded);
    if (loaded.status === 'skipped' && searchParams.get('start') !== '1') {
      setExploreMode(true);
    }
  }, [scopeKey, searchParams]);

  useEffect(() => {
    if (didHandleQueryStart.current) return;
    const wantsStart = searchParams.get('start') === '1';
    if (!wantsStart) return;
    didHandleQueryStart.current = true;
    const next: WalkthroughState = {
      step: wtState.status === 'in_progress' && wtState.step > 1 ? wtState.step : 1,
      status: 'in_progress',
      selectedLectureIndex: wtState.selectedLectureIndex,
    };
    setWtState(next);
    setExploreMode(false);
    saveWalkthroughState(scopeKey, next);
    setSearchParams({}, { replace: true });
  }, [
    scopeKey,
    searchParams,
    setSearchParams,
    wtState.selectedLectureIndex,
    wtState.status,
    wtState.step,
  ]);

  const demo = demoQuery.data;
  const lectures = demo?.lectures ?? [];
  const safeLectureIdx = Math.min(
    Math.max(0, wtState.selectedLectureIndex),
    Math.max(0, lectures.length - 1),
  );
  const activeLecture = lectures[safeLectureIdx] ?? null;

  const activeDocId =
    docScopeForAssets === 'combined' && demo?.combined_notes_document_id
      ? demo.combined_notes_document_id
      : (activeLecture?.notes_document_id ?? demo?.combined_notes_document_id ?? '');

  const activeDocTitle =
    docScopeForAssets === 'combined' && demo?.combined_notes_document_id
      ? 'Combined Linear Algebra Study Pack (Lectures 1 & 2)'
      : (activeLecture?.title ?? 'Linear Algebra Demo Notes');

  const analysisQuery = useLectureAnalysisQuery(activeLecture?.id ?? '');

  const currentStepDef = useMemo(
    () => WALKTHROUGH_STEPS.find((s) => s.step === wtState.step) ?? WALKTHROUGH_STEPS[0],
    [wtState.step],
  );

  const updateState = (
    updater: (prev: WalkthroughState) => WalkthroughState,
    focusHeading = false,
  ) => {
    setWtState((prev) => {
      const next = updater(prev);
      saveWalkthroughState(scopeKey, next);
      return next;
    });
    if (focusHeading) {
      window.setTimeout(() => {
        stepHeadingRef.current?.focus();
      }, 20);
    }
  };

  const goToStep = (stepNum: number, focusHeading = true) => {
    const clamped = Math.min(WALKTHROUGH_STEPS.length, Math.max(1, stepNum));
    setExploreMode(false);
    updateState(
      (prev) => ({
        ...prev,
        step: clamped,
        status: clamped === WALKTHROUGH_STEPS.length ? 'completed' : 'in_progress',
      }),
      focusHeading,
    );
  };

  const handleSkipWalkthrough = () => {
    setExploreMode(true);
    updateState((prev) => ({ ...prev, status: 'skipped' }), false);
  };

  const handleRestartWalkthrough = () => {
    setExploreMode(false);
    const reset = resetWalkthroughState(scopeKey);
    setWtState(reset);
    window.setTimeout(() => {
      stepHeadingRef.current?.focus();
    }, 20);
  };

  const handleResumeWalkthrough = () => {
    setExploreMode(false);
    updateState((prev) => ({
      ...prev,
      step: prev.step >= 1 && prev.step < WALKTHROUGH_STEPS.length ? prev.step : 1,
      status: 'in_progress',
    }));
  };

  const handleStartOfflineDemo = async () => {
    setLaunchError(null);
    try {
      if (!token) {
        await startGuestDemoMutation.mutateAsync();
      } else {
        await initDemoMutation.mutateAsync();
      }
      const next: WalkthroughState = {
        ...buildDefaultWalkthroughState(),
        step: 1,
        status: 'in_progress',
      };
      setWtState(next);
      setExploreMode(false);
      saveWalkthroughState(scopeKey, next);
    } catch (err) {
      setLaunchError(
        err instanceof ApiClientError ? err.message : 'Unable to initialize offline demo course.',
      );
    }
  };

  useEffect(() => {
    if (exploreMode || !demo?.initialized) return;
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.key === 'ArrowRight' && wtState.step < WALKTHROUGH_STEPS.length) {
        e.preventDefault();
        goToStep(wtState.step + 1, true);
      } else if (e.key === 'ArrowLeft' && wtState.step > 1) {
        e.preventDefault();
        goToStep(wtState.step - 1, true);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  // 1. Guest or uninitialized launcher view (never auto-loops)
  if (!token || (!demoQuery.isLoading && demo && !demo.initialized)) {
    const content = (
      <div className="mx-auto max-w-4xl space-y-6 py-6">
        <Card className="border-indigo-200 dark:border-indigo-900">
          <CardHeader>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="violet">DEMO • ₹0 Offline Product Showcase</Badge>
              <Badge variant="indigo">No API Key Required</Badge>
            </div>
            <CardTitle className="mt-2 text-2xl sm:text-3xl">Explore TakeNotes</CardTitle>
            <CardDescription className="text-sm sm:text-base">
              See how a lecture becomes structured study notes, personalized handwritten pages and
              exportable documents.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            {launchError && (
              <Alert variant="error" title="Could not launch interactive demo">
                {launchError}
              </Alert>
            )}
            <div className="grid gap-3 sm:grid-cols-3">
              {[
                {
                  title: '2 Linear Algebra Lectures',
                  detail: 'Timestamped offline transcripts + simulated lecture player.',
                },
                {
                  title: 'Transcript vs Study Notes',
                  detail: 'Compare raw speech alongside equations, examples & diagrams.',
                },
                {
                  title: 'Handwriting & 7 Exports',
                  detail:
                    'Ruled notebook previews plus PDF, Handwritten PDF, PNG, HTML, MD, TXT & SVG.',
                },
              ].map((item) => (
                <div
                  key={item.title}
                  className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 dark:border-slate-800 dark:bg-slate-900/60"
                >
                  <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                    {item.title}
                  </p>
                  <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">{item.detail}</p>
                </div>
              ))}
            </div>

            <div className="flex flex-wrap gap-3">
              <Button
                size="lg"
                leftIcon={<PlayCircle className="h-4 w-4" />}
                isLoading={startGuestDemoMutation.isPending || initDemoMutation.isPending}
                onClick={() => void handleStartOfflineDemo()}
              >
                Start Interactive Walkthrough
              </Button>
              <Button variant="secondary" size="lg" onClick={() => navigate('/welcome')}>
                Back to Welcome
              </Button>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Uses deterministic local Linear Algebra fixtures isolated from any real user
              workspace.
            </p>
          </CardContent>
        </Card>
      </div>
    );

    if (!token) {
      return (
        <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
          <header className="border-b border-slate-200 bg-white px-4 py-3 sm:px-8 dark:border-slate-800 dark:bg-slate-950">
            <div className="mx-auto flex max-w-5xl items-center justify-between">
              <BrandLogo to="/welcome" />
              <div className="flex items-center gap-2">
                <ThemeToggle />
                <Button variant="ghost" size="sm" onClick={() => navigate('/login')}>
                  Sign In
                </Button>
              </div>
            </div>
          </header>
          <main className="px-4 py-8 sm:px-8">{content}</main>
        </div>
      );
    }

    return <AppShell>{content}</AppShell>;
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-6">
        {/* Global Showcase Header & Navigation Controls */}
        <div className="flex flex-col justify-between gap-4 rounded-2xl border border-indigo-200 bg-white p-5 shadow-xs lg:flex-row lg:items-center dark:border-indigo-900/70 dark:bg-slate-900">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="violet">DEMO • OFFLINE PRODUCT SHOWCASE</Badge>
              <Badge variant="indigo">Deterministic Local Fixtures • ₹0</Badge>
              {!exploreMode && (
                <Badge variant="emerald">
                  Step {wtState.step} of {WALKTHROUGH_STEPS.length}
                </Badge>
              )}
            </div>
            <h1 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl dark:text-white">
              Explore TakeNotes
            </h1>
            <p className="text-xs leading-relaxed text-slate-600 sm:text-sm dark:text-slate-300">
              See how a lecture becomes structured study notes, personalized handwritten pages and
              exportable documents.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {exploreMode ? (
              <>
                {wtState.status === 'skipped' && wtState.step < WALKTHROUGH_STEPS.length && (
                  <Button
                    size="sm"
                    leftIcon={<PlayCircle className="h-3.5 w-3.5" />}
                    onClick={handleResumeWalkthrough}
                  >
                    Resume Walkthrough (Step {wtState.step})
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="secondary"
                  leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                  onClick={handleRestartWalkthrough}
                >
                  Restart Walkthrough
                </Button>
              </>
            ) : (
              <>
                <Button
                  size="sm"
                  variant="ghost"
                  leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                  onClick={handleRestartWalkthrough}
                >
                  Restart
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  leftIcon={<SkipForward className="h-3.5 w-3.5" />}
                  onClick={handleSkipWalkthrough}
                >
                  Skip Walkthrough
                </Button>
              </>
            )}

            {demo?.project?.id && (
              <Link to={`/projects/${demo.project.id}`}>
                <Button
                  size="sm"
                  variant="secondary"
                  leftIcon={<FolderKanban className="h-3.5 w-3.5" />}
                >
                  Demo Overview
                </Button>
              </Link>
            )}

            <Button
              size="sm"
              variant="primary"
              leftIcon={<FolderPlus className="h-3.5 w-3.5" />}
              onClick={() => setCreateRealModalOpen(true)}
            >
              Create Real Project
            </Button>
          </div>
        </div>

        {demoQuery.isLoading ? (
          <Card>
            <CardContent className="py-12">
              <Spinner label="Loading offline demo course showcase..." />
            </CardContent>
          </Card>
        ) : demoQuery.error ? (
          <Alert variant="error" title="Could not load demo showcase">
            {demoQuery.error instanceof ApiClientError
              ? demoQuery.error.message
              : 'Failed to retrieve demo course data.'}
          </Alert>
        ) : (
          <>
            {/* Interactive Step Indicator & Previous/Next Bar */}
            {!exploreMode ? (
              <Card>
                <CardContent className="space-y-4 pt-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600 dark:text-indigo-400">
                        Guided Walkthrough &bull; Step {wtState.step} of {WALKTHROUGH_STEPS.length}
                      </p>
                      <h2
                        ref={stepHeadingRef}
                        tabIndex={-1}
                        className="mt-0.5 text-lg font-bold text-slate-900 focus:outline-none dark:text-white"
                      >
                        {currentStepDef.title}
                      </h2>
                      <p className="text-xs text-slate-600 sm:text-sm dark:text-slate-300">
                        {currentStepDef.subtitle}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={wtState.step <= 1}
                        leftIcon={<ArrowLeft className="h-3.5 w-3.5" />}
                        onClick={() => goToStep(wtState.step - 1)}
                      >
                        Previous
                      </Button>
                      {wtState.step < WALKTHROUGH_STEPS.length ? (
                        <Button
                          size="sm"
                          variant="primary"
                          rightIcon={<ArrowRight className="h-3.5 w-3.5" />}
                          onClick={() => goToStep(wtState.step + 1)}
                        >
                          Next Step
                        </Button>
                      ) : (
                        <Button size="sm" variant="primary" onClick={() => setExploreMode(true)}>
                          Explore Independently
                        </Button>
                      )}
                    </div>
                  </div>

                  {/* Stepper Pills */}
                  <nav
                    aria-label="Walkthrough Steps"
                    className="grid grid-cols-2 gap-1.5 sm:grid-cols-3 xl:grid-cols-9"
                  >
                    {WALKTHROUGH_STEPS.map((s) => {
                      const active = s.step === wtState.step;
                      const done = s.step < wtState.step || wtState.status === 'completed';
                      return (
                        <button
                          key={s.id}
                          type="button"
                          onClick={() => goToStep(s.step)}
                          aria-current={active ? 'step' : undefined}
                          className={`truncate rounded-lg border px-2 py-1.5 text-left text-[11px] font-medium transition ${
                            active
                              ? 'border-indigo-600 bg-indigo-50 text-indigo-800 dark:border-indigo-400 dark:bg-indigo-950/60 dark:text-indigo-200'
                              : done
                                ? 'border-emerald-300 bg-emerald-50/70 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-300'
                                : 'border-slate-200 text-slate-600 hover:border-slate-300 dark:border-slate-800 dark:text-slate-400'
                          }`}
                        >
                          <span className="font-mono font-semibold">{s.step}.</span> {s.shortTitle}
                        </button>
                      );
                    })}
                  </nav>

                  {/* Active Lecture & Document Scope Control for Steps 3-8 */}
                  {wtState.step >= 4 && wtState.step <= 8 && (
                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-3 text-xs dark:border-slate-800">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-slate-600 dark:text-slate-300">
                          Active Sample Scope:
                        </span>
                        {lectures.map((lec, idx) => (
                          <button
                            key={lec.id}
                            type="button"
                            onClick={() => {
                              setDocScopeForAssets('lecture');
                              updateState((prev) => ({ ...prev, selectedLectureIndex: idx }));
                            }}
                            className={`rounded-md px-2.5 py-1 font-medium ${
                              docScopeForAssets === 'lecture' && safeLectureIdx === idx
                                ? 'bg-indigo-600 text-white'
                                : 'bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300'
                            }`}
                          >
                            Lecture {lec.playlist_position}
                          </button>
                        ))}
                        {demo?.combined_notes_document_id && (
                          <button
                            type="button"
                            onClick={() => setDocScopeForAssets('combined')}
                            className={`rounded-md px-2.5 py-1 font-medium ${
                              docScopeForAssets === 'combined'
                                ? 'bg-indigo-600 text-white'
                                : 'bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300'
                            }`}
                          >
                            Combined Course Pack
                          </button>
                        )}
                      </div>
                      <span className="text-[11px] text-slate-500 dark:text-slate-400">
                        Use Left / Right arrow keys or buttons to navigate steps
                      </span>
                    </div>
                  )}
                </CardContent>
              </Card>
            ) : (
              /* Free Independent Exploration Tabs (after Skip or Finish) */
              <Card>
                <CardContent className="flex flex-wrap items-center justify-between gap-3 pt-4">
                  <div
                    className="flex flex-wrap gap-1.5"
                    role="tablist"
                    aria-label="Independent Demo Exploration"
                  >
                    {(
                      [
                        ['transcript', 'Lecture Player & Transcript'],
                        ['understanding', 'Lecture Understanding'],
                        ['compare', 'Transcript vs Notes & Synthesis'],
                        ['handwriting', 'Handwriting Showcase'],
                        ['exports', '7-Format Exports'],
                      ] as const
                    ).map(([id, label]) => (
                      <button
                        key={id}
                        type="button"
                        role="tab"
                        aria-selected={exploreTab === id}
                        onClick={() => setExploreTab(id)}
                        className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                          exploreTab === id
                            ? 'bg-indigo-600 text-white'
                            : 'bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300'
                        }`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                  <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                    <span>Demo course remains isolated from real projects.</span>
                  </div>
                </CardContent>
              </Card>
            )}

            {/* Step / Independent Tab Content */}
            {!exploreMode && wtState.step === 1 && (
              <Card>
                <CardContent className="space-y-6 pt-6">
                  <Alert variant="info" title="100% Offline Deterministic Showcase">
                    {demo?.disclaimer}
                  </Alert>

                  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                    {[
                      {
                        icon: PlayCircle,
                        step: 'Steps 2–3',
                        title: 'Sample Lectures & Transcripts',
                        desc: 'Explore both Linear Algebra lectures, search segments, and jump timestamps.',
                      },
                      {
                        icon: Cpu,
                        step: 'Steps 4–5',
                        title: 'Understanding & Notes Compare',
                        desc: 'Compare raw speech directly with headings, LaTeX math, examples & diagrams.',
                      },
                      {
                        icon: PenTool,
                        step: 'Step 6',
                        title: 'Handwriting Styles',
                        desc: 'Compare digital formatting vs ruled handwritten notebook pages.',
                      },
                      {
                        icon: FileDown,
                        step: 'Steps 7–8',
                        title: '7 Export Formats',
                        desc: 'Preview and download PDF, Handwritten PDF, PNG, HTML, Markdown, TXT & SVG.',
                      },
                    ].map((card) => {
                      const Icon = card.icon;
                      return (
                        <div
                          key={card.title}
                          className="rounded-xl border border-slate-200 p-4 dark:border-slate-800"
                        >
                          <div className="flex items-center justify-between">
                            <Icon
                              className="h-5 w-5 text-indigo-600 dark:text-indigo-400"
                              aria-hidden="true"
                            />
                            <Badge variant="indigo">{card.step}</Badge>
                          </div>
                          <h3 className="mt-3 text-sm font-semibold text-slate-900 dark:text-white">
                            {card.title}
                          </h3>
                          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                            {card.desc}
                          </p>
                        </div>
                      );
                    })}
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4 dark:border-slate-800">
                    <Button variant="ghost" onClick={handleSkipWalkthrough}>
                      Explore Features Independently
                    </Button>
                    <Button
                      size="lg"
                      rightIcon={<ArrowRight className="h-4 w-4" />}
                      onClick={() => goToStep(2)}
                    >
                      Begin Step 2: Select Sample Lecture
                    </Button>
                  </div>
                </CardContent>
              </Card>
            )}

            {((!exploreMode && (wtState.step === 2 || wtState.step === 3)) ||
              (exploreMode && exploreTab === 'transcript')) && (
              <DemoSampleLectureExplorer
                lectures={lectures}
                selectedLectureIndex={safeLectureIdx}
                onSelectLectureIndex={(idx) =>
                  updateState((prev) => ({ ...prev, selectedLectureIndex: idx }))
                }
                combinedNotesDocumentId={demo?.combined_notes_document_id}
                mode="player_transcript"
              />
            )}

            {((!exploreMode && wtState.step === 4) ||
              (exploreMode && exploreTab === 'understanding')) && (
              <div className="space-y-5">
                <Alert variant="info" title="SAMPLE CONTENT • Deterministic Offline Analysis">
                  Topic sequence, definitions, worked examples, equations, and cross-lecture
                  relationships shown here are deterministic local fixtures from the Linear Algebra
                  demo course (no external AI billing).
                </Alert>

                {selectedSegmentNote && (
                  <Alert variant="success" title="Timestamp Highlight">
                    {selectedSegmentNote}
                  </Alert>
                )}

                {analysisQuery.isLoading ? (
                  <Spinner label="Loading lecture understanding..." />
                ) : analysisQuery.data?.structured_output ? (
                  <StructuredAnalysisViewer
                    understanding={analysisQuery.data.structured_output}
                    onNavigateToSegment={(segmentIds, startTime) => {
                      setSelectedSegmentNote(
                        `Linked to ${segmentIds.length} transcript segment(s) starting at ${Math.floor(startTime)}s.`,
                      );
                    }}
                  />
                ) : (
                  <Alert variant="warning">
                    Structured analysis is unavailable for this lecture.
                  </Alert>
                )}

                {demo?.source_id && (
                  <PlaylistAnalysisPanel sourceId={demo.source_id} lectureCount={lectures.length} />
                )}
              </div>
            )}

            {((!exploreMode && wtState.step === 5) ||
              (exploreMode && exploreTab === 'compare')) && (
              <DemoSampleLectureExplorer
                lectures={lectures}
                selectedLectureIndex={safeLectureIdx}
                onSelectLectureIndex={(idx) =>
                  updateState((prev) => ({ ...prev, selectedLectureIndex: idx }))
                }
                combinedNotesDocumentId={demo?.combined_notes_document_id}
                mode="comparison"
              />
            )}

            {((!exploreMode && wtState.step === 6) ||
              (exploreMode && exploreTab === 'handwriting')) && (
              <DemoHandwritingShowcase documentId={activeDocId} lectureTitle={activeDocTitle} />
            )}

            {!exploreMode && wtState.step === 7 && (
              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle className="flex items-center gap-2 text-lg">
                        <Sparkles className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
                        Document Studio Overview
                      </CardTitle>
                      <CardDescription>
                        Export {activeDocTitle} cleanly into 7 print, notebook, web, and vector
                        formats without rebuilding or duplicating your notes.
                      </CardDescription>
                    </div>
                    {activeDocId && (
                      <Link to={`/studio?documentId=${activeDocId}`}>
                        <Button
                          size="sm"
                          variant="secondary"
                          rightIcon={<ExternalLink className="h-3.5 w-3.5" />}
                        >
                          Open Document Studio
                        </Button>
                      </Link>
                    )}
                  </div>
                </CardHeader>
                <CardContent className="space-y-5">
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    {FORMAT_MATRIX.map((fmt) => (
                      <div
                        key={fmt.name}
                        className="rounded-xl border border-slate-200 p-3.5 dark:border-slate-800"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-slate-900 dark:text-white">
                            {fmt.name}
                          </span>
                          <Badge variant="indigo">{fmt.ext}</Badge>
                        </div>
                        <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-400">
                          {fmt.note}
                        </p>
                      </div>
                    ))}
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4 dark:border-slate-800">
                    <Link to={`/notes/${activeDocId}`}>
                      <Button
                        variant="secondary"
                        size="sm"
                        leftIcon={<BookOpen className="h-3.5 w-3.5" />}
                      >
                        Inspect Notes in Studio
                      </Button>
                    </Link>
                    <Button
                      rightIcon={<ArrowRight className="h-4 w-4" />}
                      onClick={() => goToStep(8)}
                    >
                      Continue to Live Previews &amp; Downloads
                    </Button>
                  </div>
                </CardContent>
              </Card>
            )}

            {((!exploreMode && wtState.step === 8) ||
              (exploreMode && exploreTab === 'exports')) && (
              <DemoExportShowcase documentId={activeDocId} documentTitle={activeDocTitle} />
            )}

            {!exploreMode && wtState.step === 9 && (
              <Card className="border-emerald-200 dark:border-emerald-900">
                <CardContent className="space-y-6 pt-6">
                  <div className="flex flex-wrap items-start gap-3">
                    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
                      <CheckCircle2 className="h-6 w-6" aria-hidden="true" />
                    </div>
                    <div>
                      <h3 className="text-xl font-bold text-slate-900 dark:text-white">
                        Walkthrough Complete — Ready to Study or Create
                      </h3>
                      <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                        You explored offline Linear Algebra lectures, transcripts, concept graphs,
                        transcript-to-notes comparisons, handwritten notebook styling, and all 7
                        export formats. Your real workspace remains untouched.
                      </p>
                    </div>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    <Button
                      variant="primary"
                      leftIcon={<FolderPlus className="h-4 w-4" />}
                      onClick={() => setCreateRealModalOpen(true)}
                    >
                      Create Real Project
                    </Button>
                    <Button
                      variant="secondary"
                      leftIcon={<Layers className="h-4 w-4" />}
                      onClick={() => setExploreMode(true)}
                    >
                      Explore Features Independently
                    </Button>
                    <Button
                      variant="secondary"
                      leftIcon={<RotateCcw className="h-4 w-4" />}
                      onClick={handleRestartWalkthrough}
                    >
                      Restart Walkthrough
                    </Button>
                    {demo?.project?.id && (
                      <Link to={`/projects/${demo.project.id}`} className="block">
                        <Button variant="secondary" className="w-full">
                          Return to Demo Overview
                        </Button>
                      </Link>
                    )}
                    {activeDocId && (
                      <Link to={`/studio?documentId=${activeDocId}`} className="block">
                        <Button variant="secondary" className="w-full">
                          Open Document Studio
                        </Button>
                      </Link>
                    )}
                    <Link to="/settings#ai-providers" className="block">
                      <Button variant="secondary" className="w-full">
                        Configure AI Providers
                      </Button>
                    </Link>
                  </div>
                </CardContent>
              </Card>
            )}
          </>
        )}
      </div>

      <CreateProjectModal
        isOpen={createRealModalOpen}
        onClose={() => setCreateRealModalOpen(false)}
      />
    </AppShell>
  );
}
