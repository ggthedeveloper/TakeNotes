import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import {
  ArrowLeft,
  BrainCircuit,
  CheckSquare,
  Clock,
  FileText,
  FileUp,
  Mic,
  RefreshCw,
  Sparkles,
  Square,
  Trash2,
} from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { AppShell } from '@/components/layout/AppShell';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import { LectureAnalysisDashboard } from '@/features/analysis/LectureAnalysisDashboard';
import { PlaylistAnalysisPanel } from '@/features/analysis/PlaylistAnalysisPanel';
import { LectureUploadModal } from '@/features/ingestion/LectureUploadModal';
import { TranscriptViewer } from '@/features/ingestion/TranscriptViewer';
import { NotesGenerationPanel } from '@/features/notes/NotesGenerationPanel';
import {
  ingestionKeys,
  useDeleteSourceMutation,
  useJobsQuery,
  useRequestTranscriptMutation,
  useRetryJobMutation,
  useSourceDetailQuery,
  useUpdateSelectionMutation,
} from '@/hooks/useIngestion';
import { ApiClientError } from '@/services/apiClient';
import type { Lecture } from '@/types/api';
import { formatDate } from '@/utils/formatters';
import { formatDuration } from '@/utils/youtube';

const STATUS_BADGE_MAP: Record<
  string,
  { label: string; variant: 'neutral' | 'indigo' | 'violet' | 'emerald' | 'amber' }
> = {
  pending: { label: 'Pending', variant: 'neutral' },
  fetching_metadata: { label: 'Fetching metadata', variant: 'indigo' },
  acquiring_transcript: { label: 'Acquiring transcript', variant: 'indigo' },
  transcribing: { label: 'Transcribing', variant: 'violet' },
  completed: { label: 'Completed', variant: 'emerald' },
  failed: { label: 'Failed', variant: 'amber' },
};

export function SourceWorkspacePage() {
  const { sourceId = '' } = useParams<{ sourceId: string }>();
  const navigate = useNavigate();

  const [language, setLanguage] = useState('en');
  const [uploadState, setUploadState] = useState<{
    mode: 'subtitle' | 'audio' | null;
    lecture: Lecture | null;
  }>({ mode: null, lecture: null });
  const [activeTranscriptLecture, setActiveTranscriptLecture] = useState<Lecture | null>(null);
  const [activeAnalysisLecture, setActiveAnalysisLecture] = useState<Lecture | null>(null);
  const [highlightedSegmentIds, setHighlightedSegmentIds] = useState<string[]>([]);
  const [actionError, setActionError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const queryClient = useQueryClient();
  const deleteSource = useDeleteSourceMutation();
  const isDeletingSource = deleteSource.isPending || deleteSource.isSuccess;
  const sourceQuery = useSourceDetailQuery(sourceId, !isDeletingSource);
  const jobsQuery = useJobsQuery(sourceId, !isDeletingSource && sourceQuery.isSuccess);
  const updateSelection = useUpdateSelectionMutation(sourceId);
  const requestTranscript = useRequestTranscriptMutation(sourceId);
  const retryJob = useRetryJobMutation(sourceId);

  const source = sourceQuery.data;
  const jobs = jobsQuery.data?.items ?? [];

  const handleToggleLecture = (lecture: Lecture) => {
    if (!source) return;
    const currentSelected = new Set(
      source.lectures.filter((l) => l.is_selected).map((l) => l.youtube_video_id),
    );
    if (currentSelected.has(lecture.youtube_video_id)) {
      currentSelected.delete(lecture.youtube_video_id);
    } else {
      currentSelected.add(lecture.youtube_video_id);
    }
    updateSelection.mutate({ selected_video_ids: Array.from(currentSelected) });
  };

  const handleAcquireForLecture = async (lecture: Lecture) => {
    setActionError(null);
    try {
      await requestTranscript.mutateAsync({
        lectureId: lecture.id,
        language: language.trim() || undefined,
      });
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : 'Could not queue transcript acquisition.',
      );
    }
  };

  const handleProcessSelected = async () => {
    if (!source) return;
    setActionError(null);
    const targets = source.lectures.filter(
      (l) => l.is_selected && l.availability_status === 'available' && !l.has_transcript,
    );
    for (const lec of targets) {
      try {
        await requestTranscript.mutateAsync({
          lectureId: lec.id,
          language: language.trim() || undefined,
        });
      } catch (err) {
        if (err instanceof ApiClientError && err.status !== 409) {
          setActionError(err.message);
        }
      }
    }
  };

  const handleDeleteSource = async () => {
    setActionError(null);
    try {
      await deleteSource.mutateAsync(sourceId);
      navigate('/create', { replace: true });
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 404) {
        queryClient.removeQueries({ queryKey: ingestionKeys.sourceDetail(sourceId) });
        queryClient.invalidateQueries({ queryKey: ['sources', 'list'] });
        navigate('/create', { replace: true });
        return;
      }
      setConfirmDelete(false);
      setActionError(
        err instanceof ApiClientError ? err.message : 'Unable to delete this source right now.',
      );
    }
  };

  if (sourceQuery.isLoading) {
    return (
      <AppShell>
        <div className="py-16">
          <Spinner label="Loading lecture workspace..." />
        </div>
      </AppShell>
    );
  }

  if (sourceQuery.error || !source) {
    const errStatus = sourceQuery.error instanceof ApiClientError ? sourceQuery.error.status : null;
    const errTitle =
      errStatus === 403
        ? 'Access Denied'
        : errStatus === 404
          ? 'Source Not Found'
          : 'Unable to load lecture source';
    const msg =
      sourceQuery.error instanceof ApiClientError
        ? sourceQuery.error.message
        : 'Could not load this lecture source.';
    return (
      <AppShell>
        <div className="mx-auto max-w-4xl space-y-4">
          <Link
            to="/create"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-indigo-600 dark:text-slate-300"
          >
            <ArrowLeft className="h-4 w-4" /> Back to Ingestion
          </Link>
          <Alert variant="error" title={errTitle}>
            {msg}
          </Alert>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-5xl space-y-6">
        <div className="flex items-center justify-between">
          <Link
            to="/create"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-indigo-600 dark:text-slate-300 dark:hover:text-indigo-400"
          >
            <ArrowLeft className="h-4 w-4" /> Back to Source Ingestion
          </Link>
          {!confirmDelete ? (
            <Button
              variant="danger"
              size="sm"
              leftIcon={<Trash2 className="h-4 w-4" />}
              onClick={() => setConfirmDelete(true)}
            >
              Delete Source
            </Button>
          ) : (
            <div className="flex items-center gap-2">
              <Button
                variant="danger"
                size="sm"
                isLoading={deleteSource.isPending}
                onClick={handleDeleteSource}
              >
                Confirm Delete
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setConfirmDelete(false)}>
                Cancel
              </Button>
            </div>
          )}
        </div>

        {/* Source Header */}
        <Card>
          <CardHeader>
            <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <CardTitle className="text-xl">{source.title}</CardTitle>
                  <Badge variant="indigo">
                    {source.source_type === 'youtube_playlist'
                      ? 'Playlist'
                      : source.source_type === 'manual_transcript'
                        ? 'Manual Transcript'
                        : 'Single Video'}
                  </Badge>
                </div>
                <CardDescription className="mt-1">
                  {source.channel_name || 'YouTube'} &bull; {source.lectures.length} lecture
                  {source.lectures.length === 1 ? '' : 's'} &bull; Added{' '}
                  {formatDate(source.created_at)}
                </CardDescription>
              </div>
              {source.source_type !== 'manual_transcript' && (
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    value={language}
                    onChange={(e) => setLanguage(e.target.value)}
                    aria-label="Preferred transcript language"
                    placeholder="Lang (en)"
                    className="w-24 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                  />
                  <Button
                    size="sm"
                    leftIcon={<Sparkles className="h-3.5 w-3.5" />}
                    isLoading={requestTranscript.isPending}
                    onClick={handleProcessSelected}
                  >
                    Acquire Selected Transcripts
                  </Button>
                </div>
              )}
            </div>
          </CardHeader>

          <CardContent className="space-y-4">
            {actionError && <Alert variant="error">{actionError}</Alert>}

            {source.lectures.length > 1 && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs dark:border-slate-800 dark:bg-slate-900/60">
                <span className="font-medium text-slate-700 dark:text-slate-300">
                  {source.lectures.filter((l) => l.is_selected).length} of {source.lectures.length}{' '}
                  lectures selected
                </span>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="ghost"
                    leftIcon={<CheckSquare className="h-3.5 w-3.5" />}
                    onClick={() => updateSelection.mutate({ select_all: true })}
                  >
                    Select All
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    leftIcon={<Square className="h-3.5 w-3.5" />}
                    onClick={() => updateSelection.mutate({ select_all: false })}
                  >
                    Deselect All
                  </Button>
                </div>
              </div>
            )}

            <div className="divide-y divide-slate-200 rounded-lg border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
              {source.lectures.map((lecture) => {
                const statusMeta =
                  STATUS_BADGE_MAP[lecture.processing_status] || STATUS_BADGE_MAP.pending;
                const isAvailable = lecture.availability_status === 'available';

                return (
                  <div
                    key={lecture.id}
                    className="flex flex-col justify-between gap-4 p-4 lg:flex-row lg:items-center"
                  >
                    <div className="flex min-w-0 items-start gap-3">
                      <input
                        type="checkbox"
                        checked={lecture.is_selected}
                        disabled={!isAvailable}
                        aria-label={`Select ${lecture.title}`}
                        onChange={() => handleToggleLecture(lecture)}
                        className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                      />
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs text-slate-400">
                            #{lecture.playlist_position + 1}
                          </span>
                          <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">
                            {lecture.title}
                          </p>
                          <Badge variant={statusMeta.variant}>{statusMeta.label}</Badge>
                          {!isAvailable && (
                            <Badge variant="amber">{lecture.availability_status}</Badge>
                          )}
                        </div>
                        <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-500 dark:text-slate-400">
                          <span className="inline-flex items-center gap-1">
                            <Clock className="h-3 w-3" />
                            {formatDuration(lecture.duration_seconds)}
                          </span>
                          <span className="font-mono">{lecture.youtube_video_id}</span>
                        </div>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {isAvailable && source.source_type !== 'manual_transcript' && (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => handleAcquireForLecture(lecture)}
                        >
                          Acquire Captions
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="secondary"
                        leftIcon={<FileUp className="h-3.5 w-3.5" />}
                        onClick={() => setUploadState({ mode: 'subtitle', lecture })}
                      >
                        Upload SRT/VTT
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        leftIcon={<Mic className="h-3.5 w-3.5" />}
                        onClick={() => setUploadState({ mode: 'audio', lecture })}
                      >
                        Upload Audio
                      </Button>
                      {lecture.has_transcript && (
                        <>
                          <Button
                            size="sm"
                            variant="secondary"
                            leftIcon={<FileText className="h-3.5 w-3.5" />}
                            onClick={() => setActiveTranscriptLecture(lecture)}
                          >
                            View Transcript
                          </Button>
                          <Button
                            size="sm"
                            leftIcon={<BrainCircuit className="h-3.5 w-3.5" />}
                            onClick={() => setActiveAnalysisLecture(lecture)}
                          >
                            Understand Lecture
                          </Button>
                        </>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </CardContent>
        </Card>

        {/* Phase 3: Lecture Analysis Dashboard & Structured Viewer */}
        {activeAnalysisLecture && (
          <LectureAnalysisDashboard
            lecture={activeAnalysisLecture}
            sourceId={sourceId}
            onNavigateToSegment={(segmentIds) => {
              setActiveTranscriptLecture(activeAnalysisLecture);
              setHighlightedSegmentIds(segmentIds);
            }}
          />
        )}

        {/* Phase 3: Playlist-Level Knowledge Synthesis */}
        <PlaylistAnalysisPanel sourceId={sourceId} lectureCount={source.lectures.length} />

        {/* Phase 4: Intelligent Notes Generation & Studio Launcher */}
        <NotesGenerationPanel
          sourceId={sourceId}
          lectures={source.lectures}
          activeLecture={activeAnalysisLecture}
        />

        {/* Step 5: Transcript Viewer */}
        {activeTranscriptLecture && (
          <TranscriptViewer
            lectureId={activeTranscriptLecture.id}
            lectureTitle={activeTranscriptLecture.title}
            highlightedSegmentIds={highlightedSegmentIds}
          />
        )}

        {/* Step 4: Processing Dashboard */}
        <Card>
          <CardHeader>
            <CardTitle>Processing Dashboard</CardTitle>
            <CardDescription>
              Persistent background job status, progress, failure explanations, and retries.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {jobsQuery.isLoading && <Spinner label="Loading job history..." />}
            {!jobsQuery.isLoading && jobs.length === 0 && (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                Upload an SRT/VTT transcript or use an authorized transcript source above to start
                processing.
              </p>
            )}
            {jobs.length > 0 && (
              <div className="divide-y divide-slate-200 dark:divide-slate-800">
                {jobs.map((job) => {
                  const badge = STATUS_BADGE_MAP[job.status] || STATUS_BADGE_MAP.pending;
                  return (
                    <div key={job.id} className="space-y-2 py-3.5 first:pt-0 last:pb-0">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs font-semibold text-slate-700 dark:text-slate-200">
                            {job.job_type}
                          </span>
                          <Badge variant={badge.variant}>{badge.label}</Badge>
                          <span className="text-xs text-slate-500 dark:text-slate-400">
                            {job.progress}% &bull; Attempt {job.attempts}/{job.max_attempts} &bull;{' '}
                            {job.execution_mode}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="text-xs text-slate-400">
                            {formatDate(job.created_at)}
                          </span>
                          {job.status === 'failed' && (
                            <Button
                              size="sm"
                              variant="secondary"
                              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                              isLoading={retryJob.isPending}
                              onClick={() => retryJob.mutate(job.id)}
                            >
                              Retry
                            </Button>
                          )}
                        </div>
                      </div>

                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                        <div
                          className={`h-full transition-all ${
                            job.status === 'failed'
                              ? 'bg-amber-500'
                              : job.status === 'completed'
                                ? 'bg-emerald-500'
                                : 'bg-indigo-600'
                          }`}
                          style={{ width: `${job.progress}%` }}
                        />
                      </div>

                      {job.error_message && <Alert variant="warning">{job.error_message}</Alert>}
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <LectureUploadModal
        mode={uploadState.mode}
        lecture={uploadState.lecture}
        sourceId={sourceId}
        onClose={() => setUploadState({ mode: null, lecture: null })}
      />
    </AppShell>
  );
}
