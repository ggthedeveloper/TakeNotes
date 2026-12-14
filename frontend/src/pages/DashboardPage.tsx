import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import {
  ArrowRight,
  Cpu,
  FilePlus2,
  FolderKanban,
  FolderPlus,
  Layers,
  PlayCircle,
  PlaySquare,
  RotateCcw,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { EmptyState } from '@/components/common/EmptyState';
import { AppShell } from '@/components/layout/AppShell';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import { CreateProjectModal } from '@/features/projects/CreateProjectModal';
import { useUpdateOnboardingMutation } from '@/hooks/useAuth';
import { useInitializeDemoMutation, useResetDemoMutation } from '@/hooks/useDemo';
import { projectKeys, useDeleteProjectMutation, useProjectsQuery } from '@/hooks/useProjects';
import { useProvidersQuery } from '@/hooks/useSystem';
import { ApiClientError } from '@/services/apiClient';
import { useAuthStore } from '@/stores/authStore';
import { formatDate, formatRelativeLabel } from '@/utils/formatters';

export function DashboardPage() {
  const [modalOpen, setModalOpen] = useState(false);
  const [confirmResetDemo, setConfirmResetDemo] = useState(false);
  const [demoFeedback, setDemoFeedback] = useState<string | null>(null);
  const [deletingProjectId, setDeletingProjectId] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const user = useAuthStore((state) => state.user);
  const projectsQuery = useProjectsQuery(20, 0);
  const providersQuery = useProvidersQuery();
  const deleteMutation = useDeleteProjectMutation();
  const initDemo = useInitializeDemoMutation();
  const resetDemo = useResetDemoMutation();
  const updateOnboarding = useUpdateOnboardingMutation();

  const handleDeleteProject = async (projectId: string) => {
    if (deletingProjectId) return;
    setDeleteError(null);
    setDeletingProjectId(projectId);
    try {
      await deleteMutation.mutateAsync(projectId);
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 404) {
        queryClient.removeQueries({ queryKey: projectKeys.detail(projectId) });
        queryClient.invalidateQueries({ queryKey: ['projects', 'list'] });
        return;
      }
      setDeleteError(
        err instanceof ApiClientError ? err.message : 'Unable to delete project right now.',
      );
    } finally {
      setDeletingProjectId(null);
    }
  };

  const projects = projectsQuery.data?.items ?? [];
  const totalProjects = projectsQuery.data?.total ?? 0;
  const draftCount = projects.filter((project) => project.status === 'draft').length;
  const hasDemoProject = projects.some((project) => Boolean(project.is_demo));
  const showFirstTimePrompt =
    user?.onboarding_status === 'not_started' && !projectsQuery.isLoading && totalProjects === 0;

  const handleExploreDemo = async () => {
    setDemoFeedback(null);
    const res = await initDemo.mutateAsync();
    if (res.project?.id) {
      navigate(`/projects/${res.project.id}`);
    }
  };

  const handleConfirmResetDemo = async () => {
    await resetDemo.mutateAsync();
    setConfirmResetDemo(false);
    setDemoFeedback('Offline demo project reset to clean local fixtures. Real projects untouched.');
  };

  const projectsError =
    projectsQuery.error instanceof ApiClientError
      ? projectsQuery.error.message
      : projectsQuery.error
        ? 'Could not load your projects.'
        : null;

  return (
    <AppShell>
      <div className="space-y-8">
        {/* Welcome Header */}
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
              Welcome back{user?.name ? `, ${user.name}` : ''}
            </h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Manage your lecture workspaces and prepare upcoming study note pipelines.
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5">
            <Button
              variant="secondary"
              leftIcon={<FolderPlus className="h-4 w-4" />}
              onClick={() => setModalOpen(true)}
            >
              New Project
            </Button>
            <Link to="/create">
              <Button leftIcon={<FilePlus2 className="h-4 w-4" />}>Create New Notes</Button>
            </Link>
          </div>
        </div>

        {/* Provider Guidance & First-Time Prompt */}
        {providersQuery.data && providersQuery.data.has_live_ai_provider === false && (
          <Alert variant="info" title="Local Offline Capabilities Active">
            You&apos;re currently using local demo capabilities. Configure an AI provider in{' '}
            <Link to="/settings" className="font-semibold underline">
              Settings
            </Link>{' '}
            to enable live AI generation.
          </Alert>
        )}

        {showFirstTimePrompt && (
          <Card className="border-indigo-200 bg-indigo-50/40 dark:border-indigo-900 dark:bg-indigo-950/20">
            <CardContent className="flex flex-col justify-between gap-4 pt-5 sm:flex-row sm:items-center">
              <div className="space-y-1">
                <div className="flex items-center gap-2 text-sm font-semibold text-indigo-900 dark:text-indigo-200">
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                  First-Time Setup
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-300">
                  Complete the quick setup wizard (no API key required) or jump directly into the
                  Linear Algebra offline demo.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Link to="/onboarding">
                  <Button size="sm">Launch Setup Wizard</Button>
                </Link>
                <Button
                  size="sm"
                  variant="secondary"
                  isLoading={initDemo.isPending}
                  onClick={() => void handleExploreDemo()}
                >
                  Explore Demo
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  isLoading={updateOnboarding.isPending}
                  onClick={() =>
                    void updateOnboarding.mutateAsync({
                      status: 'skipped',
                      current_step: 1,
                    })
                  }
                >
                  Dismiss
                </Button>
              </div>
            </CardContent>
          </Card>
        )}

        {demoFeedback && <Alert variant="success">{demoFeedback}</Alert>}

        {/* Interactive Product Showcase Card */}
        <Card className="border-indigo-200/80 dark:border-indigo-900/60">
          <CardContent className="flex flex-col justify-between gap-4 pt-5 sm:flex-row sm:items-center">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <PlayCircle
                  className="h-4 w-4 text-indigo-600 dark:text-indigo-400"
                  aria-hidden="true"
                />
                <span className="text-sm font-semibold text-slate-900 dark:text-white">
                  Explore TakeNotes — Offline Product Showcase
                </span>
                <Badge variant="violet">No API Key Required</Badge>
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-400">
                Walk through timestamped transcripts, transcript-to-notes comparisons, handwritten
                notebook pages, and all 7 export formats using isolated Linear Algebra demo
                fixtures.
              </p>
            </div>
            <div className="flex shrink-0 flex-wrap gap-2">
              <Button
                size="sm"
                isLoading={initDemo.isPending}
                onClick={async () => {
                  await initDemo.mutateAsync();
                  navigate('/demo?start=1');
                }}
              >
                Start Interactive Walkthrough
              </Button>
              <Button
                size="sm"
                variant="secondary"
                isLoading={initDemo.isPending}
                onClick={() => void handleExploreDemo()}
              >
                Open Demo Course
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* Project Statistics */}
        <div className="grid gap-4 sm:grid-cols-3">
          <Card>
            <CardContent className="flex items-center gap-4 pt-5">
              <div className="flex h-11 w-11 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600 dark:bg-indigo-950/60 dark:text-indigo-400">
                <FolderKanban className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <p className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Total Projects
                </p>
                <p className="text-2xl font-bold text-slate-900 dark:text-white">
                  {projectsQuery.isLoading ? '—' : totalProjects}
                </p>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="flex items-center gap-4 pt-5">
              <div className="flex h-11 w-11 items-center justify-center rounded-lg bg-violet-50 text-violet-600 dark:bg-violet-950/60 dark:text-violet-400">
                <Layers className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <p className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Draft Workspaces
                </p>
                <p className="text-2xl font-bold text-slate-900 dark:text-white">
                  {projectsQuery.isLoading ? '—' : draftCount}
                </p>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="flex items-center gap-4 pt-5">
              <div className="flex h-11 w-11 items-center justify-center rounded-lg bg-sky-50 text-sky-600 dark:bg-sky-950/60 dark:text-sky-400">
                <Cpu className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <p className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Configured AI Engine
                </p>
                <p className="text-lg font-semibold text-slate-900 dark:text-white">
                  {providersQuery.data
                    ? `${providersQuery.data.default_provider} (${providersQuery.data.default_model})`
                    : 'Loading...'}
                </p>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Recent Projects */}
        <Card>
          <CardHeader className="flex flex-wrap flex-row items-center justify-between gap-2">
            <CardTitle>Recent Projects</CardTitle>
            <div className="flex flex-wrap items-center gap-2">
              {hasDemoProject && !confirmResetDemo && (
                <Button
                  size="sm"
                  variant="ghost"
                  leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                  onClick={() => setConfirmResetDemo(true)}
                >
                  Reset Demo
                </Button>
              )}
              {hasDemoProject && confirmResetDemo && (
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="danger"
                    isLoading={resetDemo.isPending}
                    onClick={() => void handleConfirmResetDemo()}
                  >
                    Confirm Reset Demo
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setConfirmResetDemo(false)}>
                    Cancel
                  </Button>
                </div>
              )}
              {projects.length > 0 && (
                <Button size="sm" variant="ghost" onClick={() => setModalOpen(true)}>
                  + Add Project
                </Button>
              )}
            </div>
          </CardHeader>
          <CardContent>
            {projectsQuery.isLoading && (
              <div className="py-10">
                <Spinner label="Loading your projects..." />
              </div>
            )}

            {projectsError && (
              <Alert variant="error" title="Unable to load projects">
                {projectsError}
              </Alert>
            )}

            {deleteError && (
              <Alert variant="error" title="Could not delete project" className="mb-4">
                {deleteError}
              </Alert>
            )}

            {!projectsQuery.isLoading && !projectsError && projects.length === 0 && (
              <EmptyState
                icon={<FolderKanban className="h-6 w-6" />}
                title="No lecture projects yet"
                description="Your study workspace is ready. Create your first project or explore the demo."
                action={
                  <div className="flex flex-wrap justify-center gap-2.5">
                    <Button
                      leftIcon={<FolderPlus className="h-4 w-4" />}
                      onClick={() => setModalOpen(true)}
                    >
                      Create First Project
                    </Button>
                    <Button
                      variant="secondary"
                      leftIcon={<PlaySquare className="h-4 w-4" />}
                      isLoading={initDemo.isPending}
                      onClick={() => void handleExploreDemo()}
                    >
                      Explore Demo
                    </Button>
                  </div>
                }
              />
            )}

            {!projectsQuery.isLoading && !projectsError && projects.length > 0 && (
              <div className="divide-y divide-slate-200 dark:divide-slate-800">
                {projects.map((project) => (
                  <div
                    key={project.id}
                    className="flex flex-col justify-between gap-4 py-4 first:pt-0 last:pb-0 sm:flex-row sm:items-center"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2.5">
                        <Link
                          to={`/projects/${project.id}`}
                          className="truncate text-sm font-semibold text-slate-900 hover:text-indigo-600 dark:text-slate-100 dark:hover:text-indigo-400"
                        >
                          {project.title}
                        </Link>
                        {project.is_demo && <Badge variant="violet">DEMO</Badge>}
                        <Badge variant="indigo">{formatRelativeLabel(project.status)}</Badge>
                      </div>
                      {project.description && (
                        <p className="mt-1 line-clamp-1 text-sm text-slate-600 dark:text-slate-400">
                          {project.description}
                        </p>
                      )}
                      <p className="mt-1 text-xs text-slate-500 dark:text-slate-500">
                        Created {formatDate(project.created_at)}
                      </p>
                    </div>

                    <div className="flex shrink-0 items-center gap-2">
                      <Link to={`/projects/${project.id}`}>
                        <Button variant="secondary" size="sm">
                          Open
                          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                        </Button>
                      </Link>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Delete ${project.title}`}
                        isLoading={deletingProjectId === project.id}
                        disabled={deletingProjectId !== null}
                        onClick={() => void handleDeleteProject(project.id)}
                      >
                        <Trash2 className="h-4 w-4 text-rose-500" aria-hidden="true" />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <CreateProjectModal isOpen={modalOpen} onClose={() => setModalOpen(false)} />
    </AppShell>
  );
}
