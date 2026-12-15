import { useEffect, useState, type FormEvent } from 'react';
import {
  ArrowRight,
  CheckSquare,
  ClipboardPaste,
  Clock,
  ExternalLink,
  FileText,
  FileUp,
  ListVideo,
  PlaySquare,
  Search,
  Square,
  Youtube,
} from 'lucide-react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { AppShell } from '@/components/layout/AppShell';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Input } from '@/components/ui/Input';
import { Spinner } from '@/components/ui/Spinner';
import {
  useCreateManualSourceMutation,
  useCreateManualSourceUploadMutation,
  useCreateSourceMutation,
  usePreviewSourceMutation,
  useSourcesQuery,
} from '@/hooks/useIngestion';
import { useProjectsQuery } from '@/hooks/useProjects';
import { ApiClientError } from '@/services/apiClient';
import type { SourcePreviewResponse } from '@/types/api';
import { formatDate } from '@/utils/formatters';
import { detectYouTubeUrl, formatDuration } from '@/utils/youtube';

export function CreateNotesPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const initialProjectId = searchParams.get('projectId') ?? '';

  const [ingestMode, setIngestMode] = useState<'youtube' | 'manual'>('youtube');
  const [urlInput, setUrlInput] = useState('');
  const [projectId, setProjectId] = useState(initialProjectId);
  const [includePlaylist, setIncludePlaylist] = useState(true);
  const [preview, setPreview] = useState<SourcePreviewResponse | null>(null);
  const [selectedVideoIds, setSelectedVideoIds] = useState<Set<string>>(new Set());
  const [urlValidationError, setUrlValidationError] = useState<string | null>(null);
  const [duplicateSourceId, setDuplicateSourceId] = useState<string | null>(null);

  // Manual transcript-only ingestion state (offline, no YouTube API key required)
  const [manualTitle, setManualTitle] = useState('');
  const [manualNewProject, setManualNewProject] = useState('');
  const [manualLanguage, setManualLanguage] = useState('en');
  const [manualFormat, setManualFormat] = useState<'auto' | 'text' | 'srt' | 'vtt' | 'pdf'>('auto');
  const [manualText, setManualText] = useState('');
  const [manualFile, setManualFile] = useState<File | null>(null);
  const [manualValidationError, setManualValidationError] = useState<string | null>(null);

  const projectsQuery = useProjectsQuery(50, 0);
  const sourcesQuery = useSourcesQuery();
  const previewMutation = usePreviewSourceMutation();
  const createSourceMutation = useCreateSourceMutation();
  const createManualMutation = useCreateManualSourceMutation();
  const createManualUploadMutation = useCreateManualSourceUploadMutation();

  const clientDetection = urlInput.trim() ? detectYouTubeUrl(urlInput) : null;

  useEffect(() => {
    if (preview) {
      const availableIds = preview.videos
        .filter((v) => v.availability_status === 'available')
        .map((v) => v.youtube_video_id);
      setSelectedVideoIds(new Set(availableIds));
    }
  }, [preview]);

  const handlePasteUrl = async () => {
    setUrlValidationError(null);
    if (typeof navigator !== 'undefined' && navigator.clipboard?.readText) {
      try {
        const text = await navigator.clipboard.readText();
        if (text) {
          setUrlInput(text.trim());
        }
      } catch {
        // Clipboard permission denied — ignore gracefully
      }
    }
  };

  const handlePreviewSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setUrlValidationError(null);
    setDuplicateSourceId(null);

    const check = detectYouTubeUrl(urlInput);
    if (!check.valid) {
      setUrlValidationError(check.error || 'Invalid YouTube URL.');
      return;
    }

    try {
      const result = await previewMutation.mutateAsync({
        url: urlInput.trim(),
        includePlaylist,
      });
      setPreview(result);
    } catch {
      setPreview(null);
    }
  };

  const toggleVideoSelection = (videoId: string) => {
    setSelectedVideoIds((prev) => {
      const next = new Set(prev);
      if (next.has(videoId)) {
        next.delete(videoId);
      } else {
        next.add(videoId);
      }
      return next;
    });
  };

  const handleSelectAll = () => {
    if (!preview) return;
    setSelectedVideoIds(
      new Set(
        preview.videos
          .filter((v) => v.availability_status === 'available')
          .map((v) => v.youtube_video_id),
      ),
    );
  };

  const handleDeselectAll = () => {
    setSelectedVideoIds(new Set());
  };

  const handleSaveSource = async () => {
    if (!preview) return;
    setDuplicateSourceId(null);
    try {
      const created = await createSourceMutation.mutateAsync({
        url: urlInput.trim(),
        project_id: projectId || undefined,
        include_playlist: includePlaylist,
        selected_video_ids: Array.from(selectedVideoIds),
      });
      navigate(`/sources/${created.id}`);
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 409 && err.details) {
        const details = err.details as { existing_source_id?: string };
        if (details.existing_source_id) {
          setDuplicateSourceId(details.existing_source_id);
        }
      }
    }
  };

  const previewError =
    previewMutation.error instanceof ApiClientError
      ? previewMutation.error.message
      : previewMutation.error
        ? 'Failed to fetch YouTube metadata.'
        : null;

  const createError =
    createSourceMutation.error instanceof ApiClientError
      ? createSourceMutation.error.message
      : createSourceMutation.error
        ? 'Failed to save lecture source.'
        : null;

  const manualError =
    createManualMutation.error instanceof ApiClientError
      ? createManualMutation.error.message
      : createManualUploadMutation.error instanceof ApiClientError
        ? createManualUploadMutation.error.message
        : createManualMutation.error || createManualUploadMutation.error
          ? 'Failed to create manual transcript source.'
          : null;

  const handleManualSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (createManualMutation.isPending || createManualUploadMutation.isPending) {
      return;
    }
    setManualValidationError(null);

    if (!manualTitle.trim()) {
      setManualValidationError('Please enter a lecture or document title.');
      return;
    }
    if (!manualFile && !manualText.trim()) {
      setManualValidationError(
        'Paste transcript content or upload a .pdf, .srt, .vtt, or .txt file.',
      );
      return;
    }

    try {
      const created = manualFile
        ? await createManualUploadMutation.mutateAsync({
            title: manualTitle.trim(),
            project_id: projectId || undefined,
            new_project_title:
              !projectId && manualNewProject.trim() ? manualNewProject.trim() : undefined,
            language: manualLanguage,
            transcript_format: manualFormat,
            file: manualFile,
          })
        : await createManualMutation.mutateAsync({
            title: manualTitle.trim(),
            project_id: projectId || undefined,
            new_project_title:
              !projectId && manualNewProject.trim() ? manualNewProject.trim() : undefined,
            language: manualLanguage,
            transcript_format: manualFormat === 'pdf' ? 'auto' : manualFormat,
            transcript_text: manualText,
          });
      navigate(`/sources/${created.id}`);
    } catch {
      // Handled by manualError alert
    }
  };

  const recentSources = sourcesQuery.data?.items ?? [];

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl space-y-6">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
              Add Lecture Source
            </h1>
            <Badge variant="indigo">YouTube or Offline Transcript</Badge>
          </div>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Ingest a YouTube video/playlist or create a lecture directly from a pasted or uploaded
            transcript without needing a YouTube API key.
          </p>
        </div>

        {/* Source Ingestion Mode Switcher */}
        <div
          role="tablist"
          aria-label="Lecture ingestion mode"
          className="inline-flex flex-wrap gap-2 rounded-xl border border-slate-200 bg-white p-1.5 dark:border-slate-800 dark:bg-slate-900"
        >
          <button
            type="button"
            role="tab"
            aria-selected={ingestMode === 'youtube'}
            onClick={() => setIngestMode('youtube')}
            className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors ${
              ingestMode === 'youtube'
                ? 'bg-indigo-600 text-white shadow-xs'
                : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
            }`}
          >
            <Youtube className="h-4 w-4" />
            YouTube Video / Playlist
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={ingestMode === 'manual'}
            onClick={() => setIngestMode('manual')}
            className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors ${
              ingestMode === 'manual'
                ? 'bg-indigo-600 text-white shadow-xs'
                : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
            }`}
          >
            <FileText className="h-4 w-4" />
            Manual Transcript (Offline)
          </button>
        </div>

        {ingestMode === 'youtube' ? (
          <>
            {/* Step 1: URL Input */}
            <Card>
              <CardHeader>
                <CardTitle>Step 1: YouTube Source URL</CardTitle>
                <CardDescription>
                  Supports youtube.com/watch, youtu.be, youtube.com/playlist, and watch URLs with
                  playlists.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form onSubmit={handlePreviewSubmit} className="space-y-4" noValidate>
                  {(urlValidationError || previewError) && (
                    <Alert variant="error">
                      <div className="space-y-2">
                        <p>{urlValidationError || previewError}</p>
                        {previewError && previewError.toLowerCase().includes('youtube_api_key') && (
                          <Button
                            type="button"
                            size="sm"
                            variant="secondary"
                            onClick={() => setIngestMode('manual')}
                          >
                            Switch to Manual Transcript Ingestion (Offline)
                          </Button>
                        )}
                      </div>
                    </Alert>
                  )}

                  <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
                    <div className="flex-1">
                      <Input
                        label="YouTube Video or Playlist URL"
                        placeholder="https://www.youtube.com/watch?v=... or https://www.youtube.com/playlist?list=..."
                        value={urlInput}
                        onChange={(e) => {
                          setUrlInput(e.target.value);
                          setUrlValidationError(null);
                        }}
                      />
                    </div>
                    <div className="flex gap-2">
                      <Button
                        type="button"
                        variant="secondary"
                        leftIcon={<ClipboardPaste className="h-4 w-4" />}
                        onClick={handlePasteUrl}
                      >
                        Paste
                      </Button>
                      <Button
                        type="submit"
                        leftIcon={<Search className="h-4 w-4" />}
                        isLoading={previewMutation.isPending}
                      >
                        Preview
                      </Button>
                    </div>
                  </div>

                  {clientDetection && (
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      {clientDetection.valid ? (
                        <>
                          <Badge variant="emerald">
                            Detected:{' '}
                            {clientDetection.detectedType === 'playlist'
                              ? 'Playlist'
                              : clientDetection.detectedType === 'video_and_playlist'
                                ? 'Video + Playlist'
                                : 'Single Video'}
                          </Badge>
                          {clientDetection.detectedType === 'video_and_playlist' && (
                            <label className="inline-flex items-center gap-2 text-slate-700 dark:text-slate-300">
                              <input
                                type="checkbox"
                                checked={includePlaylist}
                                onChange={(e) => setIncludePlaylist(e.target.checked)}
                                className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                              />
                              <span>Ingest entire playlist (uncheck for single video only)</span>
                            </label>
                          )}
                        </>
                      ) : (
                        <span className="text-rose-600 dark:text-rose-400">
                          {clientDetection.error}
                        </span>
                      )}
                    </div>
                  )}

                  <div className="space-y-1.5">
                    <label
                      htmlFor="source-project-select"
                      className="block text-sm font-medium text-slate-700 dark:text-slate-200"
                    >
                      Associate with Project (optional)
                    </label>
                    <select
                      id="source-project-select"
                      value={projectId}
                      onChange={(e) => setProjectId(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                    >
                      <option value="">No specific project (Personal Library)</option>
                      {(projectsQuery.data?.items ?? []).map((proj) => (
                        <option key={proj.id} value={proj.id}>
                          {proj.title}
                        </option>
                      ))}
                    </select>
                  </div>
                </form>
              </CardContent>
            </Card>

            {/* Step 2: Preview & Selection */}
            {preview && (
              <Card>
                <CardHeader>
                  <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        {preview.youtube_playlist_id ? (
                          <ListVideo className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                        ) : (
                          <PlaySquare className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                        )}
                        <CardTitle>{preview.title}</CardTitle>
                        <Badge variant="violet">
                          {preview.youtube_playlist_id
                            ? `Playlist (${preview.total_videos} accessible)`
                            : 'Single Video'}
                        </Badge>
                      </div>
                      <CardDescription>
                        {preview.channel_name || 'Unknown Channel'} &bull; {preview.videos.length}{' '}
                        item
                        {preview.videos.length === 1 ? '' : 's'}
                      </CardDescription>
                    </div>

                    <Button
                      onClick={handleSaveSource}
                      isLoading={createSourceMutation.isPending}
                      disabled={preview.total_videos === 0 || selectedVideoIds.size === 0}
                      rightIcon={<ArrowRight className="h-4 w-4" />}
                    >
                      Save &amp; Open Workspace
                    </Button>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  {createError && (
                    <Alert variant="error">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span>{createError}</span>
                        {duplicateSourceId && (
                          <Link to={`/sources/${duplicateSourceId}`}>
                            <Button size="sm" variant="secondary">
                              Open Existing Workspace
                            </Button>
                          </Link>
                        )}
                      </div>
                    </Alert>
                  )}

                  {preview.videos.length === 0 ? (
                    <Alert variant="warning">
                      This playlist currently has no accessible videos.
                    </Alert>
                  ) : (
                    <>
                      {preview.videos.length > 1 && (
                        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs dark:border-slate-800 dark:bg-slate-900/60">
                          <span className="font-medium text-slate-700 dark:text-slate-300">
                            {selectedVideoIds.size} of {preview.videos.length} lectures selected
                          </span>
                          <div className="flex gap-2">
                            <Button
                              type="button"
                              size="sm"
                              variant="ghost"
                              leftIcon={<CheckSquare className="h-3.5 w-3.5" />}
                              onClick={handleSelectAll}
                            >
                              Select All
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant="ghost"
                              leftIcon={<Square className="h-3.5 w-3.5" />}
                              onClick={handleDeselectAll}
                            >
                              Deselect All
                            </Button>
                          </div>
                        </div>
                      )}

                      <div className="divide-y divide-slate-200 rounded-lg border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
                        {preview.videos.map((video, idx) => {
                          const isAvailable = video.availability_status === 'available';
                          const checked = selectedVideoIds.has(video.youtube_video_id);
                          return (
                            <div
                              key={video.youtube_video_id}
                              className="flex flex-col gap-3 p-3.5 sm:flex-row sm:items-center"
                            >
                              <div className="flex items-center gap-3">
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  disabled={!isAvailable}
                                  aria-label={`Select ${video.title}`}
                                  onChange={() => toggleVideoSelection(video.youtube_video_id)}
                                  className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500 disabled:opacity-40"
                                />
                                <span className="w-6 text-center font-mono text-xs text-slate-400">
                                  #{video.playlist_position + 1 || idx + 1}
                                </span>
                                {video.thumbnail_url ? (
                                  <img
                                    src={video.thumbnail_url}
                                    alt=""
                                    className="h-14 w-24 shrink-0 rounded-md object-cover bg-slate-200 dark:bg-slate-800"
                                  />
                                ) : (
                                  <div className="flex h-14 w-24 shrink-0 items-center justify-center rounded-md bg-slate-100 text-slate-400 dark:bg-slate-800">
                                    <PlaySquare className="h-5 w-5" />
                                  </div>
                                )}
                              </div>

                              <div className="min-w-0 flex-1">
                                <p className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                                  {video.title}
                                </p>
                                <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                                  <span>{video.channel_name || 'YouTube'}</span>
                                  <span className="inline-flex items-center gap-1">
                                    <Clock className="h-3 w-3" />
                                    {formatDuration(video.duration_seconds)}
                                  </span>
                                  <Badge variant={isAvailable ? 'emerald' : 'amber'}>
                                    {video.availability_status}
                                  </Badge>
                                </div>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </>
                  )}
                </CardContent>
              </Card>
            )}
          </>
        ) : (
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle>Manual Transcript Ingestion</CardTitle>
                <Badge variant="emerald">Offline &bull; No API Key Required</Badge>
              </div>
              <CardDescription>
                Create a lecture source directly from pasted transcript notes or an authorized .srt,
                .vtt, or .txt file in English, Hindi, or Hinglish.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleManualSubmit} className="space-y-4" noValidate>
                {(manualValidationError || manualError) && (
                  <Alert variant="error">{manualValidationError || manualError}</Alert>
                )}

                <Input
                  label="Lecture Title"
                  placeholder="e.g., Eigenvalues & Characteristic Equation"
                  value={manualTitle}
                  onChange={(e) => {
                    setManualTitle(e.target.value);
                    setManualValidationError(null);
                  }}
                />

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <label
                      htmlFor="manual-project-select"
                      className="block text-sm font-medium text-slate-700 dark:text-slate-200"
                    >
                      Course / Project (optional)
                    </label>
                    <select
                      id="manual-project-select"
                      value={projectId}
                      onChange={(e) => setProjectId(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                    >
                      <option value="">Create new or Personal Library</option>
                      {(projectsQuery.data?.items ?? []).map((proj) => (
                        <option key={proj.id} value={proj.id}>
                          {proj.title}
                        </option>
                      ))}
                    </select>
                  </div>

                  {!projectId ? (
                    <Input
                      label="Or New Course / Project Name (optional)"
                      placeholder="e.g., Applied Linear Algebra"
                      value={manualNewProject}
                      onChange={(e) => setManualNewProject(e.target.value)}
                    />
                  ) : (
                    <div className="space-y-1.5">
                      <label
                        htmlFor="manual-lang-select"
                        className="block text-sm font-medium text-slate-700 dark:text-slate-200"
                      >
                        Lecture Language
                      </label>
                      <select
                        id="manual-lang-select"
                        value={manualLanguage}
                        onChange={(e) => setManualLanguage(e.target.value)}
                        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                      >
                        <option value="en">English (en)</option>
                        <option value="hi">Hindi / Devanagari (hi)</option>
                        <option value="hinglish">Hinglish (hinglish)</option>
                      </select>
                    </div>
                  )}
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  {!projectId && (
                    <div className="space-y-1.5">
                      <label
                        htmlFor="manual-lang-select"
                        className="block text-sm font-medium text-slate-700 dark:text-slate-200"
                      >
                        Lecture Language
                      </label>
                      <select
                        id="manual-lang-select"
                        value={manualLanguage}
                        onChange={(e) => setManualLanguage(e.target.value)}
                        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                      >
                        <option value="en">English (en)</option>
                        <option value="hi">Hindi / Devanagari (hi)</option>
                        <option value="hinglish">Hinglish (hinglish)</option>
                      </select>
                    </div>
                  )}

                  <div className="space-y-1.5">
                    <label
                      htmlFor="manual-format-select"
                      className="block text-sm font-medium text-slate-700 dark:text-slate-200"
                    >
                      Transcript Format
                    </label>
                    <select
                      id="manual-format-select"
                      value={manualFormat}
                      onChange={(e) =>
                        setManualFormat(e.target.value as 'auto' | 'text' | 'srt' | 'vtt' | 'pdf')
                      }
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                    >
                      <option value="auto">Auto-detect (PDF, SRT, VTT, or Plain Text)</option>
                      <option value="pdf">Academic PDF (.pdf)</option>
                      <option value="text">Plain Lecture Text</option>
                      <option value="srt">SubRip (.srt)</option>
                      <option value="vtt">WebVTT (.vtt)</option>
                    </select>
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label
                    htmlFor="manual-file-upload"
                    className="block text-sm font-medium text-slate-700 dark:text-slate-200"
                  >
                    Upload Document or Transcript (.pdf, .srt, .vtt, .txt) — optional
                  </label>
                  <div className="flex flex-wrap items-center gap-3 rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3.5 py-2.5 dark:border-slate-700 dark:bg-slate-900/50">
                    <FileUp className="h-4 w-4 text-slate-500" />
                    <input
                      id="manual-file-upload"
                      type="file"
                      accept=".pdf,.srt,.vtt,.txt,application/pdf"
                      onChange={(e) => {
                        const selected = e.target.files?.[0] ?? null;
                        setManualFile(selected);
                        setManualValidationError(null);
                        if (selected && !manualTitle.trim()) {
                          setManualTitle(selected.name.replace(/\.[^.]+$/, ''));
                        }
                      }}
                      className="text-xs text-slate-700 file:mr-3 file:rounded-md file:border-0 file:bg-indigo-50 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-indigo-700 dark:text-slate-300 dark:file:bg-indigo-950/60 dark:file:text-indigo-300"
                    />
                    {manualFile && (
                      <>
                        <span className="text-xs text-slate-600 dark:text-slate-300">
                          {manualFile.name} ({Math.max(1, Math.round(manualFile.size / 1024))} KB)
                        </span>
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          onClick={() => setManualFile(null)}
                        >
                          Clear file
                        </Button>
                      </>
                    )}
                  </div>
                </div>

                {!manualFile && (
                  <div className="space-y-1.5">
                    <label
                      htmlFor="manual-transcript-textarea"
                      className="block text-sm font-medium text-slate-700 dark:text-slate-200"
                    >
                      Paste Transcript Content (English, Hindi, Hinglish, SRT, or VTT)
                    </label>
                    <textarea
                      id="manual-transcript-textarea"
                      rows={7}
                      placeholder="Paste lecture transcript paragraphs, SRT cues, or WEBVTT lines..."
                      value={manualText}
                      onChange={(e) => {
                        setManualText(e.target.value);
                        setManualValidationError(null);
                      }}
                      className="w-full rounded-lg border border-slate-300 bg-white p-3 font-mono text-xs text-slate-900 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                    />
                  </div>
                )}

                <div className="flex justify-end">
                  <Button
                    type="submit"
                    isLoading={
                      createManualMutation.isPending || createManualUploadMutation.isPending
                    }
                    rightIcon={<ArrowRight className="h-4 w-4" />}
                  >
                    Create Lecture &amp; Open Workspace
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        )}

        {/* Recent Ingested Sources */}
        <Card>
          <CardHeader>
            <CardTitle>Saved Lecture Sources</CardTitle>
            <CardDescription>
              Resume transcript acquisition, upload subtitles, or inspect jobs for saved sources.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {sourcesQuery.isLoading && <Spinner label="Loading saved sources..." />}
            {!sourcesQuery.isLoading && recentSources.length === 0 && (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                No YouTube sources saved yet. Preview a URL above to begin.
              </p>
            )}
            {recentSources.length > 0 && (
              <div className="divide-y divide-slate-200 dark:divide-slate-800">
                {recentSources.map((src) => (
                  <div
                    key={src.id}
                    className="flex flex-col justify-between gap-3 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-center"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <Link
                          to={`/sources/${src.id}`}
                          className="truncate text-sm font-semibold text-slate-900 hover:text-indigo-600 dark:text-slate-100 dark:hover:text-indigo-400"
                        >
                          {src.title}
                        </Link>
                        <Badge variant="indigo">
                          {src.source_type === 'youtube_playlist'
                            ? 'Playlist'
                            : src.source_type === 'manual_transcript'
                              ? 'Manual Transcript'
                              : 'Video'}
                        </Badge>
                      </div>
                      <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                        {src.channel_name || 'YouTube'} &bull; {src.total_videos} video
                        {src.total_videos === 1 ? '' : 's'} &bull; Saved{' '}
                        {formatDate(src.created_at)}
                      </p>
                    </div>
                    <Link to={`/sources/${src.id}`}>
                      <Button
                        size="sm"
                        variant="secondary"
                        rightIcon={<ExternalLink className="h-3.5 w-3.5" />}
                      >
                        Open Workspace
                      </Button>
                    </Link>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
